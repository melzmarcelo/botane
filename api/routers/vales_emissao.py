"""Vales, parte 2: a emissão. Ver `services/vales_emissao.py`.

⚠️ `/modelos` vem ANTES de `/{id_vale}`. O prefixo é `/vales/emissoes`, e o do cadastro
(`/vales/modelos`) é outro router: um não engole o outro.
"""

from fastapi import APIRouter, Depends, HTTPException, Query, Response

import arquivos
import auditoria
from database import get_cursor
from models.vales import CartoesImprimir, ValeAntigo, ValeCancelar, ValeConfirmar, ValeEmitir, ValeEnviado
from paginacao import pagina
from routers.reservas import _unidade
from seguranca import Contexto, lojas_da_consulta, requer_permissao
from services import vales, vales_emissao as servico

router = APIRouter(prefix="/vales/emissoes", tags=["Vales"])
_VER = requer_permissao("vales.emitir", "vales.confirmar")
_EMITIR = requer_permissao("vales.emitir")
_CONFIRMAR = requer_permissao("vales.confirmar")
# 173: chave à parte, configurável em Permissões (pedido do dono, 02/12/2026).
_VER_CODIGO = requer_permissao("vales.ver_codigo")
# 177: cadastrar os vales vendidos antes do sistema (Administrador e Gerente).
_ANTIGOS = requer_permissao("vales.antigos")


def _loja_do_vale(cur, ctx: Contexto, id_vale: int) -> int:
    """🔑 (09/12/2026) A ação num vale acontece na loja DO VALE, conferida com o que a pessoa enxerga — não na do
    seletor. Com a lista mostrando outra loja ou a rede, confirmar/cobrar/cancelar o vale da Raiz estando na
    Matriz grava na Raiz (e a auditoria leva a loja certa). Antes, dava "não encontrado nesta loja"."""
    _unidade(cur, ctx)  # ⚠️ a loja do seletor continua tendo de ter o Portal ligado (o 409 de sempre)
    cur.execute("SELECT id_unidade FROM vales WHERE id = %s", (id_vale,))
    dono = cur.fetchone()
    if not dono or not ctx.ve_unidade(dono["id_unidade"]):
        raise HTTPException(status_code=404, detail="Vale não encontrado.")
    return dono["id_unidade"]


@router.get("")
def listar(resposta: Response,
           situacao: str | None = Query(None, pattern="^(AGUARDANDO|ATIVO|CANCELADO)$"),
           busca: str | None = Query(None, max_length=120),
           origem: str | None = Query(None, pattern="^(BALCAO|SITE|ANTIGO)$"),
           # 🔑 (09/12/2026, pedido do dono) Quem quer o cartão físico ou online; NENHUM = não informado (199).
           cartao: str | None = Query(None, pattern="^(FISICO|ONLINE|NENHUM)$"),
           limite: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0),
           # 🔑 (09/12/2026, pedido do dono) Outra loja ou a rede, sem trocar o seletor.
           lojas: str | None = Query(None, max_length=200),
           ctx: Contexto = Depends(_VER)) -> list[dict]:
    with get_cursor() as cur:
        _unidade(cur, ctx)  # ⚠️ a loja do seletor continua tendo de ter o Portal ligado
        sql, params = servico.consulta(lojas_da_consulta(cur, ctx, lojas), situacao, busca, origem, cartao)
        linhas = pagina(cur, sql, params, limite=limite, offset=offset, resposta=resposta)
    return [servico.saida(dict(x)) for x in linhas]


@router.get("/modelos")
def modelos(ctx: Contexto = Depends(_EMITIR)) -> list[dict]:
    """Só os modelos prontos para emitir."""
    with get_cursor() as cur:
        return servico.modelos_para_emitir(cur, _unidade(cur, ctx))


@router.post("", status_code=201)
def emitir(body: ValeEmitir, ctx: Contexto = Depends(_EMITIR)) -> dict:
    with get_cursor() as cur:
        id_unidade = _unidade(cur, ctx)
        v, novo = servico.emitir(cur, id_unidade, body.model_dump(), ctx.id_usuario)
        if novo:
            auditoria.registrar(cur, ctx.id_usuario, "vale", v["id"], "emitir",
                                depois={"modelo": v["modelo"], "valor": float(v["valor"])},
                                id_unidade=id_unidade)
        return servico.saida(v)


@router.get("/modelos-antigos")
def modelos_para_antigos(ctx: Contexto = Depends(_ANTIGOS)) -> list[dict]:
    """Todos os modelos da loja (o antigo pode ser de um modelo já encerrado ou sem a arte pronta)."""
    with get_cursor() as cur:
        return [{"id": m["id"], "nome": m["nome"], "validade_meses": m["validade_meses"], "situacao": m["situacao"]}
                for m in vales.listar(cur, _unidade(cur, ctx))]


@router.post("/antigos", status_code=201)
def cadastrar_antigo(body: ValeAntigo, ctx: Contexto = Depends(_ANTIGOS)) -> dict:
    """🔑 (177) O vale vendido antes do sistema, com o código que o cliente já tem. Nasce pago."""
    with get_cursor() as cur:
        id_unidade = _unidade(cur, ctx)
        v, novo = servico.cadastrar_antigo(cur, id_unidade, body.model_dump(), ctx.id_usuario)
        if novo:
            # ⚠️ Sem o código (só o fim): quem lê a auditoria não pode gastar o vale.
            auditoria.registrar(cur, ctx.id_usuario, "vale", v["id"], "cadastrar_antigo",
                                depois={"modelo": v["modelo"], "valor": float(v["valor"]),
                                        "valor_pago": float(v["valor_pago"]), "usado": float(body.usado or 0),
                                        "vendido_em": str(v["vendido_em"]), "validade": str(v["validade"]),
                                        "codigo_final": v["codigo"][-4:]},
                                id_unidade=id_unidade)
        return servico.saida(v)


@router.post("/{id_vale}/confirmar")
def confirmar(id_vale: int, body: ValeConfirmar, ctx: Contexto = Depends(_CONFIRMAR)) -> dict:
    with get_cursor() as cur:
        id_unidade = _loja_do_vale(cur, ctx, id_vale)
        v, agora = servico.confirmar(cur, id_unidade, id_vale, body.valor_pago, body.forma_pagamento,
                                     ctx.id_usuario, body.cupom)
        if agora:
            # ⚠️ Sem o código: quem lê a auditoria não pode gastar o vale.
            auditoria.registrar(cur, ctx.id_usuario, "vale", id_vale, "confirmar_pagamento",
                                depois={"valor": float(v["valor"]), "valor_pago": float(v["valor_pago"]),
                                        "forma": v["forma_pagamento"], "cupom": v["cupom"],
                                        "validade": str(v["validade"])},
                                id_unidade=id_unidade)
        return servico.saida(v)


@router.post("/{id_vale}/whatsapp")
def enviado_pelo_whatsapp(id_vale: int, body: ValeEnviado, ctx: Contexto = Depends(_EMITIR)) -> dict:
    """Registra o vale compartilhado pelo WhatsApp do celular da loja. O PDF sai por `vale.pdf`."""
    with get_cursor() as cur:
        id_unidade = _loja_do_vale(cur, ctx, id_vale)
        v = servico.registrar_envio(cur, id_unidade, id_vale, body.telefone, ctx.id_usuario)
        auditoria.registrar(cur, ctx.id_usuario, "vale", id_vale, "enviar_whatsapp",
                            depois={"telefone": v["telefone"]}, id_unidade=id_unidade)
        return servico.saida(v)


@router.get("/{id_vale}/cobranca")
def cobranca(id_vale: int, ctx: Contexto = Depends(_EMITIR)) -> dict:
    """O texto do lembrete de pagamento (vale AGUARDANDO), para a loja mandar do celular dela."""
    with get_cursor() as cur:
        return servico.cobranca(cur, _loja_do_vale(cur, ctx, id_vale), id_vale)


@router.post("/{id_vale}/cobranca")
def cobrado(id_vale: int, ctx: Contexto = Depends(_EMITIR)) -> dict:
    """Registra na auditoria que a loja abriu a conversa de cobrança (o sistema não vê o envio)."""
    with get_cursor() as cur:
        id_unidade = _loja_do_vale(cur, ctx, id_vale)
        c = servico.cobranca(cur, id_unidade, id_vale)
        auditoria.registrar(cur, ctx.id_usuario, "vale", id_vale, "cobrar_pagamento",
                            depois={"telefone": c["telefone"]}, id_unidade=id_unidade)
    return {"message": "Cobrança registrada."}


@router.post("/{id_vale}/codigo")
def ver_codigo(id_vale: int, resposta: Response, ctx: Contexto = Depends(_VER_CODIGO)) -> dict:
    """O código inteiro, para escrever no cartão à mão. POST de propósito: nada guarda em cache.

    ⚠️ Cada consulta fica na auditoria (sem o código), como a impressão.
    """
    with get_cursor() as cur:
        id_unidade = _loja_do_vale(cur, ctx, id_vale)
        codigo = servico.codigo_completo(cur, id_unidade, id_vale)
        auditoria.registrar(cur, ctx.id_usuario, "vale", id_vale, "ver_codigo", id_unidade=id_unidade)
    resposta.headers["Cache-Control"] = "no-store"
    return {"codigo": codigo}


@router.get("/modelos/{id_modelo}/cartoes.pdf")
def imprimir_cartoes(id_modelo: int, filtro: CartoesImprimir = Depends(),
                     ctx: Contexto = Depends(_EMITIR)) -> Response:
    """Cartões do modelo para preencher à mão: sem código, sem data e sem nomes.

    ⚠️ A loja vem do MODELO, conferida com o que a pessoa enxerga (o `api.abrir` não manda
    `X-Unidade`), como na prova.
    """
    with get_cursor() as cur:
        cur.execute("SELECT id_unidade FROM vale_modelos WHERE id = %s", (id_modelo,))
        dono = cur.fetchone()
        if not dono or not ctx.ve_unidade(dono["id_unidade"]):
            raise HTTPException(status_code=404, detail="Vale não encontrado.")
        id_unidade = dono["id_unidade"]
        m = vales.obter(cur, id_unidade, id_modelo)
        textos = servico.valores_do_cartao(m, filtro.valor)
    arte = arquivos.ler(m["imagem_url"])
    if not arte:
        raise HTTPException(status_code=409, detail="Envie a imagem de fundo deste modelo antes de imprimir.")
    pdf = vales.cartoes_pdf(m, arte[0], textos, filtro.quantidade, filtro.folha, filtro.linhas)
    with get_cursor() as cur:
        auditoria.registrar(cur, ctx.id_usuario, "vale_modelo", id_modelo, "imprimir_cartoes",
                            depois={"quantidade": filtro.quantidade, "folha": filtro.folha,
                                    "valor": float(filtro.valor) if filtro.valor else None},
                            id_unidade=id_unidade)
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="cartoes-vale-{id_modelo}.pdf"'})


@router.get("/{id_vale}/comprovante")
def comprovante(id_vale: int, ctx: Contexto = Depends(_VER)) -> Response:
    """O comprovante do Pix que o cliente enviou pelo site (173). ⚠️ Só por aqui, com login.

    A loja vem do VALE (o `api.abrir` não manda `X-Unidade`), conferida com o que a pessoa enxerga.
    """
    with get_cursor() as cur:
        cur.execute("SELECT id_unidade, comprovante_url FROM vales WHERE id = %s", (id_vale,))
        v = cur.fetchone()
    if not v or not ctx.ve_unidade(v["id_unidade"]):
        raise HTTPException(status_code=404, detail="Vale não encontrado.")
    achado = arquivos.ler(v["comprovante_url"]) if v["comprovante_url"] else None
    if not achado:
        raise HTTPException(status_code=404, detail="Este vale não tem comprovante.")
    conteudo, tipo = achado
    return Response(conteudo, media_type=tipo, headers={"Cache-Control": "private, no-store",
                                                        "Content-Disposition": f'inline; filename="comprovante-vale-{id_vale}"'})


@router.post("/{id_vale}/cancelar")
def cancelar(id_vale: int, body: ValeCancelar, ctx: Contexto = Depends(_EMITIR)) -> dict:
    with get_cursor() as cur:
        id_unidade = _loja_do_vale(cur, ctx, id_vale)
        v = servico.cancelar(cur, id_unidade, id_vale, body.motivo, ctx.id_usuario)
        auditoria.registrar(cur, ctx.id_usuario, "vale", id_vale, "cancelar",
                            depois={"motivo": body.motivo}, id_unidade=id_unidade)
        return servico.saida(v)


@router.get("/{id_vale}/vale.pdf")
def imprimir(id_vale: int, ctx: Contexto = Depends(_EMITIR)) -> Response:
    """O vale pronto, com o código. ⚠️ Nunca gravado em `/arquivos` nem em cache: vale dinheiro.

    ⚠️ A loja vem do VALE, conferida com o que a pessoa enxerga (ver a prova, em `routers/vales.py`).
    """
    with get_cursor() as cur:
        cur.execute("SELECT id_unidade FROM vales WHERE id = %s", (id_vale,))
        dono = cur.fetchone()
        if not dono or not ctx.ve_unidade(dono["id_unidade"]):
            raise HTTPException(status_code=404, detail="Vale não encontrado.")
        id_unidade = dono["id_unidade"]
        v = servico.obter(cur, id_unidade, id_vale)
        textos = servico.valores_da_arte(v)
        m = vales.obter(cur, id_unidade, v["id_modelo"])
    arte = arquivos.ler(m["imagem_url"])
    if not arte or not any(c["campo"] == "CODIGO" for c in m["campos"]):
        raise HTTPException(status_code=409,
                            detail="O modelo deste vale está sem a imagem ou sem o Código na arte. Corrija o cadastro.")
    pdf = vales.pdf(m, arte[0], textos, prova=False)
    with get_cursor() as cur:
        auditoria.registrar(cur, ctx.id_usuario, "vale", id_vale, "imprimir", id_unidade=id_unidade)
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="vale-{id_vale}.pdf"',
                             "Cache-Control": "no-store"})
