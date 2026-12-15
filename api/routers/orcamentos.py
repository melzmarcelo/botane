"""Orçamentos — a proposta antes do pedido (215, pedido do dono de 14/12/2026).

A regra mora em `services/orcamentos.py`; o pedido digitado e o aprovado nascem por `services/pedidos_casa.py`.
⚠️ Como os pedidos, exige o Portal de Clientes ligado na loja atual.
"""
from fastapi import APIRouter, Depends, HTTPException, Query, Response

import auditoria
from database import get_cursor
from models.solicitacoes_loja import Apelido, ListaInterpretar
from models.orcamentos import (Aprovacao, OrcamentoAlterado, OrcamentoNovo, PreviaDeTotais, Recusa,
                               RegraDescontoQuantidade)
from routers.reservas import _unidade
from seguranca import Contexto, requer_permissao
from services import orcamentos as servico
from services import pedidos_casa

router = APIRouter(prefix="/orcamentos", tags=["Orçamentos"])

_ORC = requer_permissao("pedidos.orcamentos")


@router.get("/produtos")
def produtos(busca: str | None = Query(None, max_length=80), ctx: Contexto = Depends(_ORC)) -> list[dict]:
    """O que se pode pôr num orçamento ou pedido digitado, com o preço da loja."""
    with get_cursor() as cur:
        return pedidos_casa.produtos(cur, _unidade(cur, ctx), busca)


@router.post("/previa-totais")
def previa_totais(body: PreviaDeTotais, ctx: Contexto = Depends(_ORC)) -> dict:
    """🔑 221: os totais do orçamento/pedido digitado antes de salvar — o MESMO cálculo de quem grava (a tela só mostra).
    Serve também ao pedido digitado (mesma chave)."""
    with get_cursor() as cur:
        _linhas, tot, dq = pedidos_casa.calcular(cur, _unidade(cur, ctx), body.model_dump())
    r = dq["regra"]
    return {**{k: float(v) for k, v in tot.items()},
            "desconto_quantidade_itens": [{**i, "quantidade": float(i["quantidade"]),
                                           "com_desconto": float(i["com_desconto"]), "valor": float(i["valor"])}
                                          for i in dq["itens"]],
            "regra": {"ativo": r["ativo"], "a_partir_de": float(r["a_partir_de"]),
                      "percentual": float(r["percentual"])}}


@router.post("/interpretar")
def interpretar_lista(body: ListaInterpretar, ctx: Contexto = Depends(_ORC)) -> dict:
    """🔑 (15/12/2026, dono) Os itens POR LISTA no orçamento e no pedido digitado: a mesma leitura da ordem de compra,
    sobre os produtos que se vendem. Não grava nada — os itens vão para a tela, que soma ao orçamento."""
    from services import ordens_compra_lista as lista
    with get_cursor() as cur:
        return lista.interpretar(cur, _unidade(cur, ctx), ctx.id_usuario, body.texto, body.usar_ia, para="venda")


@router.post("/apelidos")
def aprender_lista(body: list[Apelido], ctx: Contexto = Depends(_ORC)) -> dict:
    from services import ordens_compra_lista as lista
    with get_cursor() as cur:
        n = sum(lista.aprender(cur, ctx.id_usuario, a.termo, a.id_produto) for a in body[:200])
    return {"aprendidos": n}


@router.get("/produto/{id_produto}")
def produto_da_lista(id_produto: int, ctx: Contexto = Depends(_ORC)) -> dict:
    """Nome do cardápio, preço da loja e unidade — para a linha da lista virar item do orçamento."""
    with get_cursor() as cur:
        u = _unidade(cur, ctx)
        cur.execute(f"""SELECT p.id, {pedidos_casa._NOME} AS nome, {pedidos_casa._PRECO} AS preco, p.um_estoque
                          FROM produtos p WHERE p.id = %(id)s""", {"u": u, "id": id_produto})
        p = cur.fetchone()
    if not p:
        raise HTTPException(status_code=404, detail="Produto não encontrado.")
    return {"id": p["id"], "nome": p["nome"], "preco": float(p["preco"]) if p["preco"] is not None else None,
            "um": p["um_estoque"] or "UN"}


@router.get("/clientes")
def clientes(busca: str = Query("", max_length=80), ctx: Contexto = Depends(_ORC)) -> list[dict]:
    """A base de clientes para o campo Cliente do orçamento e do pedido digitado (15/12/2026): das lojas que a
    pessoa enxerga."""
    with get_cursor() as cur:
        return pedidos_casa.buscar_clientes(cur, None if ctx.todas_unidades else sorted(ctx.unidades), busca)


@router.get("/regra-desconto")
def ver_regra(ctx: Contexto = Depends(_ORC)) -> dict:
    """🔑 221: o desconto por quantidade da loja do seletor."""
    with get_cursor() as cur:
        r = pedidos_casa.regra_desconto(cur, _unidade(cur, ctx))
    return {**r, "a_partir_de": float(r["a_partir_de"]), "percentual": float(r["percentual"])}


@router.put("/regra-desconto")
def salvar_regra(body: RegraDescontoQuantidade,
                 ctx: Contexto = Depends(requer_permissao("pedidos.regras"))) -> dict:
    with get_cursor() as cur:
        id_unidade = _unidade(cur, ctx)
        antes = pedidos_casa.regra_desconto(cur, id_unidade)
        exc = sorted(set(body.categorias_excluidas))
        if exc:
            cur.execute("SELECT id FROM categorias WHERE id = ANY(%s)", (exc,))
            if len(cur.fetchall()) != len(exc):
                raise HTTPException(status_code=400, detail="Uma categoria escolhida não existe.")
        cur.execute(
            """INSERT INTO regra_desconto_quantidade (id_unidade, ativo, a_partir_de, percentual,
                                                     categorias_excluidas, atualizado_por, atualizado_em)
               VALUES (%s, %s, %s, %s, %s, %s, now())
               ON CONFLICT (id_unidade) DO UPDATE SET ativo = EXCLUDED.ativo, a_partir_de = EXCLUDED.a_partir_de,
                   percentual = EXCLUDED.percentual, categorias_excluidas = EXCLUDED.categorias_excluidas,
                   atualizado_por = EXCLUDED.atualizado_por, atualizado_em = now()""",
            (id_unidade, body.ativo, body.a_partir_de, body.percentual, exc, ctx.id_usuario))
        auditoria.registrar(cur, ctx.id_usuario, "regra_desconto_quantidade", id_unidade, "atualizar",
                            antes={**antes, "a_partir_de": str(antes["a_partir_de"]),
                                   "percentual": str(antes["percentual"])},
                            depois={**body.model_dump(mode="json"), "categorias_excluidas": exc},
                            id_unidade=id_unidade)
        r = pedidos_casa.regra_desconto(cur, id_unidade)
    return {**r, "a_partir_de": float(r["a_partir_de"]), "percentual": float(r["percentual"])}


@router.get("")
def listar(situacao: str = "abertos", busca: str | None = Query(None, max_length=80),
           limite: int = Query(default=50, ge=1, le=200), offset: int = Query(default=0, ge=0),
           resposta: Response = None, ctx: Contexto = Depends(_ORC)) -> list[dict]:
    with get_cursor() as cur:
        return servico.listar(cur, _unidade(cur, ctx), situacao, busca, limite, offset, resposta)


@router.post("")
def criar(body: OrcamentoNovo, ctx: Contexto = Depends(_ORC)) -> dict:
    with get_cursor() as cur:
        id_unidade = _unidade(cur, ctx)
        o = servico.criar(cur, id_unidade, ctx.id_usuario, body.model_dump())
        auditoria.registrar(cur, ctx.id_usuario, "orcamento", o["id"], "criar",
                            depois={"numero": o["numero"], "total": o["atual"]["total"]}, id_unidade=id_unidade)
        return o


def _loja_do_orc(cur, ctx: Contexto, id_orc: int) -> int:
    """Como nos pedidos: abrir, imprimir e agir acontece na loja DO ORÇAMENTO, conferida com o que a pessoa enxerga
    (o PDF baixado não manda a loja do seletor)."""
    cur.execute("SELECT id_unidade FROM orcamentos WHERE id = %s", (id_orc,))
    dono = cur.fetchone()
    if not dono or not ctx.ve_unidade(dono["id_unidade"]):
        raise HTTPException(status_code=404, detail="Orçamento não encontrado.")
    return dono["id_unidade"]


@router.get("/{id_orc}")
def obter(id_orc: int, ctx: Contexto = Depends(_ORC)) -> dict:
    with get_cursor() as cur:
        return servico.obter(cur, _loja_do_orc(cur, ctx, id_orc), id_orc)


@router.get("/{id_orc}/pdf")
def imprimir(id_orc: int, versao: int | None = Query(None, ge=1), ctx: Contexto = Depends(_ORC)) -> Response:
    with get_cursor() as cur:
        conteudo, nome = servico.pdf(cur, _loja_do_orc(cur, ctx, id_orc), id_orc, versao)
    return Response(conteudo, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="{nome}"'})


def _acao(ctx: Contexto, id_orc: int, nome: str, fazer) -> dict:
    with get_cursor() as cur:
        id_unidade = _loja_do_orc(cur, ctx, id_orc)
        o = fazer(cur, id_unidade)
        auditoria.registrar(cur, ctx.id_usuario, "orcamento", id_orc, nome,
                            depois={"numero": o["numero"], "versao": o["versao_atual"], "situacao": o["situacao"],
                                    "total": o["atual"]["total"],
                                    **({"pedido": o["pedido"]["numero"]} if o.get("pedido") else {})},
                            id_unidade=id_unidade)
        return o


@router.put("/{id_orc}")
def alterar(id_orc: int, body: OrcamentoAlterado, ctx: Contexto = Depends(_ORC)) -> dict:
    return _acao(ctx, id_orc, "alterar",
                 lambda cur, u: servico.alterar(cur, u, id_orc, ctx.id_usuario, body.model_dump()))


@router.post("/{id_orc}/enviado")
def enviado(id_orc: int, ctx: Contexto = Depends(_ORC)) -> dict:
    return _acao(ctx, id_orc, "enviado", lambda cur, u: servico.enviado(cur, u, id_orc, ctx.id_usuario))


@router.post("/{id_orc}/aprovar")
def aprovar(id_orc: int, body: Aprovacao, ctx: Contexto = Depends(_ORC)) -> dict:
    return _acao(ctx, id_orc, "aprovar",
                 lambda cur, u: servico.aprovar(cur, u, id_orc, ctx.id_usuario, body.observacao,
                                                 body.recebido_agora, body.forma, body.para_quando))


@router.post("/{id_orc}/recusar")
def recusar(id_orc: int, body: Recusa, ctx: Contexto = Depends(_ORC)) -> dict:
    return _acao(ctx, id_orc, "recusar",
                 lambda cur, u: servico.recusar(cur, u, id_orc, ctx.id_usuario, body.motivo))


@router.post("/{id_orc}/reabrir")
def reabrir(id_orc: int, ctx: Contexto = Depends(_ORC)) -> dict:
    return _acao(ctx, id_orc, "reabrir", lambda cur, u: servico.reabrir(cur, u, id_orc, ctx.id_usuario))
