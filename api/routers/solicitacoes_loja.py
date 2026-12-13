"""Solicitação entre lojas por item, e a remessa como status dela (209, 11/12/2026).

🔑 Pedir é `estoque.solicitar`; dar destino (remessa, ordem de compra) e mexer na remessa programada é
`estoque.transferencias` — sempre com a loja que ATENDE no seletor do topo. Cancelar: quem pediu ou quem atende.
"""

from fastapi import APIRouter, Depends, HTTPException, Query, Response

import auditoria
from database import get_cursor
from models.solicitacoes_loja import (Cancelamento, DataEnvio, GerarRemessa, Ids, ItemCorrigir, ItemPedir,
                                      ListaInterpretar, LoteSolicitado)
from paginacao import pagina
from seguranca import Contexto, requer_permissao, unidade_atual
from services import solicitacoes_loja as servico

router = APIRouter(prefix="/solicitados", tags=["solicitação entre lojas"])

_ver = requer_permissao("estoque.solicitar", "estoque.transferencias", "estoque.transferencia_receber")
_pedir = requer_permissao("estoque.solicitar")
_atender = requer_permissao("estoque.transferencias")

_STATUS = "^(SOLICITADO|AGUARDANDO_COMPRA|EM_REMESSA|RECEBIDO|CANCELADO)$"


@router.get("/opcoes")
def opcoes(ctx: Contexto = Depends(_ver)) -> dict:
    with get_cursor() as cur:
        return servico.opcoes(cur, unidade_atual(cur, ctx))


@router.get("/produto/{id_produto}")
def opcoes_do_produto(id_produto: int, ctx: Contexto = Depends(_pedir)) -> dict:
    with get_cursor() as cur:
        return servico.opcoes_do_produto(cur, unidade_atual(cur, ctx), id_produto)


@router.get("/resumo")
def resumo(ctx: Contexto = Depends(_ver)) -> dict:
    with get_cursor() as cur:
        return servico.resumo(cur, unidade_atual(cur, ctx))


@router.get("")
def listar(resposta: Response, status: list[str] = Query([servico.SOLICITADO]),
           busca: str | None = Query(None, max_length=80), outra_loja: int | None = None,
           pedido_por: int | None = None,
           limite: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0),
           ctx: Contexto = Depends(_ver)) -> list[dict]:
    if any(s not in servico.SITUACOES for s in status):
        raise HTTPException(status_code=422, detail="Situação que não existe.")
    with get_cursor() as cur:
        sql, params = servico.consulta_da_lista(id_unidade=unidade_atual(cur, ctx), status=status, busca=busca,
                                                outra_loja=outra_loja, pedido_por=pedido_por)
        return pagina(cur, sql, params, limite=limite, offset=offset, resposta=resposta)


@router.post("", status_code=201)
def pedir(body: ItemPedir, ctx: Contexto = Depends(_pedir)) -> dict:
    with get_cursor() as cur:
        u = unidade_atual(cur, ctx)
        item, novo = servico.pedir(cur, u, ctx.id_usuario, body.model_dump())
        if novo:
            auditoria.registrar(cur, ctx.id_usuario, "solicitacao_item", item["id"], "pedir",
                                depois={"produto": item["id_produto"], "quantidade": str(item["quantidade"]),
                                        "para": item["id_unidade_fornecedora"]}, id_unidade=u)
    # 🔴 (13/12/2026) A `chave` volta na resposta: o conector a gera e só consegue repetir a tentativa (sem
    # duplicar o pedido) se souber qual foi. Achado pelo `smoke_mcp_remessas`, que não tinha rodado desde a 1.3.98.
    return {**item, "chave": str(body.chave) if body.chave else None, "repetido": not novo,
            "message": f"{item['item']} solicitado a {item['loja_fornecedora']}."}


@router.post("/interpretar")
def interpretar(body: ListaInterpretar, ctx: Contexto = Depends(_pedir)) -> dict:
    """🔑 (11/12/2026, pedido do dono) "No padrão da ordem de compra, permitir o lançamento Por lista": a MESMA leitura
    (regras, o jeito da pessoa e a IA só no que sobrou), sobre os produtos que controlam estoque. Não grava nada."""
    from services import ordens_compra_lista as lista
    with get_cursor() as cur:
        return lista.interpretar(cur, unidade_atual(cur, ctx), ctx.id_usuario, body.texto, body.usar_ia,
                                 para="solicitacao")


@router.post("/lote", status_code=201)
def pedir_lote(body: LoteSolicitado, ctx: Contexto = Depends(_pedir)) -> dict:
    """A lista conferida, de uma vez — tudo ou nada. O apelido só nasce aqui, na mesma transação (como na ordem)."""
    from services import ordens_compra_lista as lista
    with get_cursor() as cur:
        u = unidade_atual(cur, ctx)
        ids = []
        for i in body.itens:
            item, _ = servico.pedir(cur, u, ctx.id_usuario, {**i.model_dump(),
                                                              "id_unidade_fornecedora": body.id_unidade_fornecedora})
            ids.append(item["id"])
            auditoria.registrar(cur, ctx.id_usuario, "solicitacao_item", item["id"], "pedir",
                                depois={"produto": item["id_produto"], "quantidade": str(item["quantidade"]),
                                        "para": item["id_unidade_fornecedora"], "origem": "lista"}, id_unidade=u)
        aprendidos = sum(lista.aprender(cur, ctx.id_usuario, a.termo, a.id_produto) for a in body.apelidos)
    n = len(ids)
    return {"ids": ids, "aprendidos": aprendidos,
            "message": ("1 produto solicitado." if n == 1 else f"{n} produtos solicitados.")}


@router.put("/{id_item}")
def corrigir(id_item: int, body: ItemCorrigir, ctx: Contexto = Depends(_ver)) -> dict:
    with get_cursor() as cur:
        u = unidade_atual(cur, ctx)
        antes = servico.obter(cur, id_item)
        item = servico.corrigir(cur, u, ctx.id_usuario, id_item, body.model_dump(exclude_unset=True))
        auditoria.registrar(cur, ctx.id_usuario, "solicitacao_item", id_item, "corrigir",
                            antes={"quantidade": str(antes["quantidade"]), "urgencia": antes["urgencia"]},
                            depois={"quantidade": str(item["quantidade"]), "urgencia": item["urgencia"]},
                            id_unidade=u)
    return {**item, "message": "Pedido corrigido."}


@router.post("/cancelar")
def cancelar(body: Cancelamento, ctx: Contexto = Depends(_ver)) -> dict:
    with get_cursor() as cur:
        u = unidade_atual(cur, ctx)
        r = servico.cancelar(cur, u, ctx.id_usuario, body.ids, body.motivo)
        for i in r["ids"]:
            auditoria.registrar(cur, ctx.id_usuario, "solicitacao_item", i, "cancelar",
                                depois={"motivo": body.motivo}, id_unidade=u)
    return r


@router.post("/ordem-de-compra")
def gerar_ordem(body: Ids, ctx: Contexto = Depends(_atender)) -> dict:
    with get_cursor() as cur:
        u = unidade_atual(cur, ctx)
        r = servico.gerar_ordem(cur, u, ctx.id_usuario, body.ids, ctx.pode("compras.ordem_aprovar"))
        for i, o in zip(r["ids"], r["ordens"]):
            auditoria.registrar(cur, ctx.id_usuario, "solicitacao_item", i, "ordem_de_compra",
                                depois={"ordem_item": o}, id_unidade=u)
    return r


@router.post("/locais")
def locais(body: Ids, ctx: Contexto = Depends(_atender)) -> dict:
    """Para a janela da remessa (POST só para levar a lista de ids sem esbarrar no tamanho da URL)."""
    with get_cursor() as cur:
        return servico.locais_de_saida(cur, unidade_atual(cur, ctx), body.ids)


@router.post("/remessa", status_code=201)
def gerar_remessa(body: GerarRemessa, ctx: Contexto = Depends(_atender)) -> dict:
    with get_cursor() as cur:
        u = unidade_atual(cur, ctx)
        r = servico.gerar_remessa(cur, u, ctx.id_usuario, [i.model_dump() for i in body.itens], body.data_envio,
                                  body.observacao, body.id_remessa, ctx.pode("compras.ordem_aprovar"))
        for t in r["remessas"]:
            auditoria.registrar(cur, ctx.id_usuario, "transferencia", t, "programar",
                                depois={"itens": [i.id for i in body.itens],
                                        "data_envio": str(body.data_envio) if body.data_envio else None,
                                        "restantes": [x["id"] for x in r["restantes"]]}, id_unidade=u)
    return r


@router.post("/remessa/{id_transferencia}/enviar")
def enviar_remessa(id_transferencia: int, ctx: Contexto = Depends(_atender)) -> dict:
    with get_cursor() as cur:
        u = unidade_atual(cur, ctx)
        r = servico.enviar_remessa(cur, id_transferencia, u, ctx.id_usuario)
        auditoria.registrar(cur, ctx.id_usuario, "transferencia", id_transferencia, "enviar", id_unidade=u)
    return r


@router.put("/remessa/{id_transferencia}/data")
def alterar_data(id_transferencia: int, body: DataEnvio, ctx: Contexto = Depends(_atender)) -> dict:
    with get_cursor() as cur:
        u = unidade_atual(cur, ctx)
        r = servico.alterar_data(cur, id_transferencia, u, body.data_envio)
        auditoria.registrar(cur, ctx.id_usuario, "transferencia", id_transferencia, "data_envio",
                            depois={"data_envio": str(body.data_envio) if body.data_envio else None}, id_unidade=u)
    return r


@router.post("/remessa/{id_transferencia}/tirar")
def tirar(id_transferencia: int, body: Ids, ctx: Contexto = Depends(_atender)) -> dict:
    with get_cursor() as cur:
        u = unidade_atual(cur, ctx)
        r = servico.tirar_da_remessa(cur, id_transferencia, u, body.ids)
        auditoria.registrar(cur, ctx.id_usuario, "transferencia", id_transferencia, "tirar_itens",
                            depois={"itens": body.ids, "cancelada": r["remessa_cancelada"]}, id_unidade=u)
    return r
