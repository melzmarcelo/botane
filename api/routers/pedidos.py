"""Pedidos pelo catálogo — o lado da CASA: lista, painel, confirmar, lançar no PDV, entregar.

🔑 **Pedido do dono (28/09/2026):** *"uma tela com pedidos, um painel para acompanhar e aviso na
tela inicial."* A regra mora em `services/pedidos.py`; o site fala com `routers/publico.py`.

⚠️ **As rotas exigem o Portal ligado na loja atual** — a mesma trava de Reservas.
"""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Response

import auditoria
from database import get_cursor
from models.orcamentos import PedidoDigitado
from models.pedidos import (Confirmacao, ConfigPedidos, CreditoDevolvido, Entrega, LancadoNoPdv, Motivo, NovaData,
                            PagamentoFeito,
                            RecebimentoDoPedido, Saida)
from routers.reservas import _unidade
from seguranca import Contexto, lojas_da_consulta, requer_permissao
from services import pedidos as servico
from services import pedidos_casa

router = APIRouter(prefix="/pedidos", tags=["Pedidos"])

_VER = requer_permissao("pedidos.ver", "pedidos.operar")
_OPERAR = requer_permissao("pedidos.operar")
# 🔑 217, decisão 7 do dono: liberar sem pagamento é só do gerente.
_LIBERAR = requer_permissao("pedidos.liberar")
# 🔑 215: digitar o pedido na tela (e montar orçamentos).
_DIGITAR = requer_permissao("pedidos.orcamentos")
# A configuração é do CATÁLOGO: quem edita o catálogo decide se ele aceita pedido.
_CAT_VER = requer_permissao("catalogos.ver", "catalogos.editar")
_CAT_EDITAR = requer_permissao("catalogos.editar")


# ---------------------------------------------------------------- configuração (catálogo)

@router.get("/config/{id_catalogo}")
def obter_config(id_catalogo: int, ctx: Contexto = Depends(_CAT_VER)) -> dict:
    with get_cursor() as cur:
        id_unidade = _unidade(cur, ctx)
        # 188: a tela avisa quando a loja ainda não tem a chave Pix (sem ela, o Pix pelo app não aparece no site).
        # 189: a chave é do cadastro da loja; `id_unidade` vai junto para a tela levar direto a ela.
        return servico.config(cur, id_catalogo) | {"chave_pix_loja": bool(servico.chave_pix_da_loja(cur, id_unidade)),
                                                   "id_unidade": id_unidade}


@router.put("/config/{id_catalogo}")
def salvar_config(id_catalogo: int, body: ConfigPedidos,
                  ctx: Contexto = Depends(_CAT_EDITAR)) -> dict:
    with get_cursor() as cur:
        id_unidade = _unidade(cur, ctx)
        antes = servico.config(cur, id_catalogo)
        cfg = servico.salvar_config(cur, id_catalogo, body.model_dump())
        auditoria.registrar(cur, ctx.id_usuario, "catalogo_pedidos", id_catalogo, "salvar",
                            antes=antes, depois=body.model_dump(), id_unidade=id_unidade)
        return cfg | {"message": ("Pedidos pelo site ligados neste catálogo." if cfg["aceita"]
                                  else "Configuração de pedidos salva.")}


# ---------------------------------------------------------------- consulta

# ---------------------------------------------------------------- crédito do cliente (220)

@router.get("/creditos")
def creditos(todos: bool = False, busca: str | None = Query(None, max_length=80),
             lojas: str | None = Query(None, max_length=200), ctx: Contexto = Depends(_VER)) -> list[dict]:
    """🔑 220 (decisão do dono, 14/12/2026): quem tem crédito de pedido cancelado, com os movimentos."""
    from services import creditos_cliente
    with get_cursor() as cur:
        _unidade(cur, ctx)
        return creditos_cliente.lista(cur, lojas_da_consulta(cur, ctx, lojas), todos, busca)


@router.get("/creditos/saldo")
def credito_saldo(telefone: str = Query(..., max_length=30), ctx: Contexto = Depends(_VER)) -> dict:
    """O saldo de um telefone na loja do seletor — o Novo pedido avisa que vai abater."""
    from services import creditos_cliente
    with get_cursor() as cur:
        return {"saldo": float(creditos_cliente.saldo(cur, _unidade(cur, ctx), telefone))}


@router.post("/creditos/devolver")
def credito_devolver(body: CreditoDevolvido, ctx: Contexto = Depends(_LIBERAR)) -> dict:
    """A casa devolveu o dinheiro (ou corrige um engano): só gerente, com motivo. Nunca além do saldo."""
    from services import creditos_cliente
    with get_cursor() as cur:
        u = _unidade(cur, ctx)
        r = creditos_cliente.devolver(cur, u, ctx.id_usuario, body.telefone, body.valor, body.motivo)
        auditoria.registrar(cur, ctx.id_usuario, "credito_cliente", r["id"], "devolver",
                            depois={"telefone": body.telefone, "valor": str(body.valor), "motivo": body.motivo},
                            id_unidade=u)
        return r


@router.get("/painel")
def painel(ctx: Contexto = Depends(_VER)) -> dict:
    with get_cursor() as cur:
        return servico.painel(cur, _unidade(cur, ctx))


def _loja_do_pedido(cur, ctx: Contexto, id_pedido: int) -> int:
    """🔑 (09/12/2026) Abrir, imprimir e agir num pedido acontece na loja DO PEDIDO, conferida com o que a pessoa
    enxerga — não na do seletor. Com a lista mostrando outra loja ou a rede, confirmar o pedido da Raiz estando na
    Matriz grava na Raiz (mensagem ao cliente, PDV e auditoria da loja certa)."""
    _unidade(cur, ctx)  # ⚠️ a loja do seletor continua tendo de ter o Portal ligado (o 409 de sempre)
    cur.execute("SELECT id_unidade FROM pedidos WHERE id = %s", (id_pedido,))
    dono = cur.fetchone()
    if not dono or not ctx.ve_unidade(dono["id_unidade"]):
        raise HTTPException(status_code=404, detail="Pedido não encontrado.")
    return dono["id_unidade"]


@router.get("")
def listar(situacao: str = "abertos", dia: date | None = None, busca: str | None = None,
           limite: int = Query(default=50, ge=1, le=200),
           offset: int = Query(default=0, ge=0),
           resposta: Response = None,
           # 🔑 (09/12/2026, pedido do dono) Outra loja ou a rede, sem trocar o seletor.
           lojas: str | None = Query(None, max_length=200),
           ctx: Contexto = Depends(_VER)) -> list[dict]:
    with get_cursor() as cur:
        _unidade(cur, ctx)  # ⚠️ a loja do seletor continua tendo de ter o Portal ligado
        return servico.listar(cur, lojas_da_consulta(cur, ctx, lojas), situacao, dia, busca,
                              limite, offset, resposta)


@router.post("")
def digitar(body: PedidoDigitado, ctx: Contexto = Depends(_DIGITAR)) -> dict:
    """🔑 215 (14/12/2026, pedido do dono): o pedido que a casa digita — WhatsApp, telefone, balcão. Nasce
    CONFIRMADO, com a condição de pagamento combinada. Idempotente pela chave."""
    with get_cursor() as cur:
        id_unidade = _unidade(cur, ctx)
        id_pedido = pedidos_casa.digitar(cur, id_unidade, ctx.id_usuario, body.model_dump())
        p = servico.obter(cur, id_unidade, id_pedido)
        auditoria.registrar(cur, ctx.id_usuario, "pedido", id_pedido, "digitar",
                            depois={"numero": p["numero"], "total": p["total"]}, id_unidade=id_unidade)
        return p | {"message": f"Pedido {p['numero']} salvo."}


@router.get("/{id_pedido}")
def obter(id_pedido: int, ctx: Contexto = Depends(_VER)) -> dict:
    with get_cursor() as cur:
        return servico.obter(cur, _loja_do_pedido(cur, ctx, id_pedido), id_pedido)


@router.get("/{id_pedido}/catalogo")
def catalogo_para_troca(id_pedido: int, ctx: Contexto = Depends(_OPERAR)) -> list[dict]:
    """Os itens do mesmo catálogo que podem entrar no pedido, com o preço vigente."""
    with get_cursor() as cur:
        return servico.catalogo_para_troca(cur, _loja_do_pedido(cur, ctx, id_pedido), id_pedido)


@router.get("/{id_pedido}/pdf")
def imprimir(id_pedido: int, ctx: Contexto = Depends(_VER)) -> Response:
    with get_cursor() as cur:
        conteudo = servico.pdf(cur, _loja_do_pedido(cur, ctx, id_pedido), id_pedido)
    return Response(conteudo, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="pedido-{id_pedido}.pdf"'})


@router.get("/{id_pedido}/comprovante")
def comprovante(id_pedido: int, ctx: Contexto = Depends(_VER)) -> Response:
    """🔑 188: o comprovante do Pix que o cliente anexou pelo site. ⚠️ Só por aqui, com login.

    A loja vem do PEDIDO (o `api.abrir` não manda `X-Unidade`), conferida com o que a pessoa enxerga.
    """
    import arquivos
    with get_cursor() as cur:
        cur.execute("SELECT id_unidade, comprovante_url FROM pedidos WHERE id = %s", (id_pedido,))
        p = cur.fetchone()
    if not p or not ctx.ve_unidade(p["id_unidade"]):
        raise HTTPException(status_code=404, detail="Pedido não encontrado.")
    achado = arquivos.ler(p["comprovante_url"]) if p["comprovante_url"] else None
    if not achado:
        raise HTTPException(status_code=404, detail="Este pedido não tem comprovante.")
    conteudo, tipo = achado
    return Response(conteudo, media_type=tipo, headers={
        "Cache-Control": "private, no-store",
        "Content-Disposition": f'inline; filename="comprovante-pedido-{id_pedido}"'})


# ---------------------------------------------------------------- as ações

def _acao(ctx: Contexto, id_pedido: int, nome: str, fazer, depois: dict | None = None) -> dict:
    with get_cursor() as cur:
        id_unidade = _loja_do_pedido(cur, ctx, id_pedido)
        p = fazer(cur, id_unidade)
        auditoria.registrar(cur, ctx.id_usuario, "pedido", id_pedido, nome,
                            depois={"numero": p["numero"], **(depois or {})},
                            id_unidade=id_unidade)
        return p


@router.post("/{id_pedido}/confirmar")
def confirmar(id_pedido: int, body: Confirmacao, ctx: Contexto = Depends(_OPERAR)) -> dict:
    dados = body.model_dump()
    p = _acao(ctx, id_pedido, "confirmar",
              lambda cur, u: servico.confirmar(cur, u, id_pedido, ctx.id_usuario, dados),
              {"trocado": bool(dados.get("itens"))})
    return p | {"message": (f"Pedido {p['numero']} confirmado"
                            + (" com os produtos trocados." if p["alterado"] else "."))}


@router.post("/{id_pedido}/data")
def trocar_data(id_pedido: int, body: NovaData, ctx: Contexto = Depends(_OPERAR)) -> dict:
    """A data de entrega/retirada (15/12/2026, pedido do dono). Leva junto a OS e o vencimento do que se paga na
    entrega."""
    from services import pedidos_casa
    p = _acao(ctx, id_pedido, "trocar_data",
              lambda cur, u: pedidos_casa.trocar_data(cur, u, id_pedido, ctx.id_usuario, body.para_quando),
              {"para_quando": body.para_quando.isoformat()})
    return p | {"message": f"Pedido {p['numero']}: data trocada."}


@router.post("/{id_pedido}/recusar")
def recusar(id_pedido: int, body: Motivo, ctx: Contexto = Depends(_OPERAR)) -> dict:
    p = _acao(ctx, id_pedido, "recusar",
              lambda cur, u: servico.recusar(cur, u, id_pedido, ctx.id_usuario, body.motivo),
              {"motivo": body.motivo})
    return p | {"message": f"Pedido {p['numero']} recusado."}


@router.post("/{id_pedido}/cancelar")
def cancelar(id_pedido: int, body: Motivo, ctx: Contexto = Depends(_OPERAR)) -> dict:
    p = _acao(ctx, id_pedido, "cancelar",
              lambda cur, u: servico.cancelar(cur, u, id_pedido, ctx.id_usuario, body.motivo),
              {"motivo": body.motivo})
    extra = ""
    if p.get("credito"):
        extra = f" R$ {p['credito']:.2f} já recebidos viraram crédito do cliente para o próximo pedido."
    elif p.get("credito_sem_telefone"):
        extra = " O pedido não tem telefone: o que foi recebido não virou crédito (resolva com o cliente)."
    return p | {"message": f"Pedido {p['numero']} cancelado.{extra}"}


@router.post("/{id_pedido}/lancado-pdv")
def lancado_pdv(id_pedido: int, body: LancadoNoPdv, ctx: Contexto = Depends(_OPERAR)) -> dict:
    p = _acao(ctx, id_pedido, "lancado_pdv",
              lambda cur, u: servico.lancado_no_pdv(cur, u, id_pedido, ctx.id_usuario, body.cupom),
              {"cupom": body.cupom})
    return p | {"message": f"Pedido {p['numero']} marcado como lançado no PDV."}


@router.post("/{id_pedido}/pago")
def pago(id_pedido: int, body: PagamentoFeito, ctx: Contexto = Depends(_OPERAR)) -> dict:
    p = _acao(ctx, id_pedido, "pago",
              lambda cur, u: servico.pago(cur, u, id_pedido, ctx.id_usuario, body.como),
              {"como": body.como})
    return p | {"message": f"Pagamento do pedido {p['numero']} registrado."}


@router.post("/{id_pedido}/receber")
def receber(id_pedido: int, body: RecebimentoDoPedido, ctx: Contexto = Depends(_OPERAR)) -> dict:
    p = _acao(ctx, id_pedido, "receber",
              lambda cur, u: servico.receber(cur, u, id_pedido, ctx.id_usuario, body.forma, body.id_titulo,
                                             body.data, body.observacao), {"forma": body.forma})
    return p | {"message": f"Pagamento do pedido {p['numero']} registrado."}


@router.post("/{id_pedido}/usar-credito")
def usar_credito(id_pedido: int, ctx: Contexto = Depends(_OPERAR)) -> dict:
    """🔑 220: abate o crédito do cliente num pedido que já existia quando o crédito nasceu (o normal é abater
    sozinho, quando os títulos do pedido nascem)."""
    from services import creditos_cliente

    def fazer(cur, u):
        v = creditos_cliente.aplicar(cur, u, id_pedido, ctx.id_usuario)
        if not v:
            raise HTTPException(status_code=409, detail="Nada a abater: o cliente não tem crédito, ou o pedido não "
                                                        "tem nada em aberto (ou já usou crédito).")
        return servico.obter(cur, u, id_pedido) | {"abatido": v}
    p = _acao(ctx, id_pedido, "usar_credito", fazer, {})
    return p | {"message": f"R$ {p['abatido']:.2f} do crédito abatidos no pedido {p['numero']}."}


@router.post("/{id_pedido}/saiu")
def saiu(id_pedido: int, body: Saida, ctx: Contexto = Depends(_OPERAR)) -> dict:
    """🔑 219: saiu para entrega (quem leva e a hora). Avisa o cliente se o aviso PEDIDO_SAIU estiver ligado."""
    p = _acao(ctx, id_pedido, "saiu", lambda cur, u: servico.saiu(cur, u, id_pedido, ctx.id_usuario, body.entregador),
              {"entregador": body.entregador})
    return p | {"message": f"Pedido {p['numero']} saiu para entrega."}


@router.post("/{id_pedido}/voltou")
def voltou(id_pedido: int, ctx: Contexto = Depends(_OPERAR)) -> dict:
    p = _acao(ctx, id_pedido, "voltou", lambda cur, u: servico.voltou(cur, u, id_pedido, ctx.id_usuario), {})
    return p | {"message": f"Pedido {p['numero']}: saída desfeita."}


@router.post("/{id_pedido}/liberar")
def liberar(id_pedido: int, body: Motivo, ctx: Contexto = Depends(_LIBERAR)) -> dict:
    p = _acao(ctx, id_pedido, "liberar",
              lambda cur, u: servico.liberar(cur, u, id_pedido, ctx.id_usuario, body.motivo),
              {"motivo": body.motivo})
    return p | {"message": f"Pedido {p['numero']} liberado sem pagamento."}


@router.post("/{id_pedido}/os")
def gerar_os(id_pedido: int, ctx: Contexto = Depends(requer_permissao("pedidos.operar", "pedidos.producao"))) -> dict:
    """🔑 218: gerar a OS à mão — o pedido aberto de antes da migração, ou o que ficou sem (o normal é nascer sozinha
    com o pagamento). Recusa o pedido aguardando pagamento."""
    from services import ordens_servico
    with get_cursor() as cur:
        u = _loja_do_pedido(cur, ctx, id_pedido)
        o = ordens_servico.gerar(cur, u, id_pedido, ctx.id_usuario)
        auditoria.registrar(cur, ctx.id_usuario, "pedido", id_pedido, "gerar_os", depois={"os": o["id"]},
                            id_unidade=u)
        return o | {"message": f"OS {o['numero']} gerada."}


@router.post("/{id_pedido}/entregar")
def entregar(id_pedido: int, body: Entrega | None = None, ctx: Contexto = Depends(_OPERAR)) -> dict:
    body = body or Entrega()
    p = _acao(ctx, id_pedido, "entregar",
              lambda cur, u: servico.entregar(cur, u, id_pedido, ctx.id_usuario, body.forma, body.data),
              {"forma": body.forma} if body.forma else None)
    if not p["lancado_pdv_em"]:
        return p | {"message": f"Pedido {p['numero']} entregue — falta marcar o lançamento no PDV."}
    return p | {"message": f"Pedido {p['numero']} entregue."}
