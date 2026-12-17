"""Ordem de compra — pedir, marcar como comprado e voltar à lista.

🔑 **Pedir, aprovar e comprar são três chaves**, e ver os pedidos de todos é uma quarta (166):
sem ela, quem só pede vê os próprios. Toda a equipe avisa o que falta; o pedido de
quem não aprova espera aprovação (migração 165); quem marca é quem compra. Nada aqui toca o
estoque: ver `services/ordens_compra.py`.
"""

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Query, Response

import auditoria
from database import get_cursor
from models.ordens_compra import (
    OrdemAprovarRequest,
    OrdemComprarRequest,
    OrdemInterpretar,
    OrdemItemCreate,
    OrdemItemUpdate,
    OrdemLoteRequest,
    OrdemRecusarRequest,
    OrdemVincular,
    OrdemVoltarRequest,
)
from paginacao import pagina
from seguranca import Contexto, requer_permissao, unidade_atual
from services import ordens_compra as servico
from services import ordens_compra_lista as lista

router = APIRouter(prefix="/ordens-compra", tags=["ordem de compra"])

SOLICITAR, COMPRAR = "compras.ordem_solicitar", "compras.ordem_comprar"
APROVAR = "compras.ordem_aprovar"
_ver = requer_permissao(SOLICITAR, COMPRAR, APROVAR)
_aprovar = requer_permissao(APROVAR)
_solicitar = requer_permissao(SOLICITAR)
_comprar = requer_permissao(COMPRAR)


@router.get("")
def listar(resposta: Response,
           status: Literal["AGUARDANDO", "A_COMPRAR", "COMPRADO", "RECUSADO"] = "A_COMPRAR",
           de: date | None = None, ate: date | None = None,
           busca: str | None = Query(None, max_length=80),
           agrupar_fornecedor: bool = False,
           pedido_por: int | None = None,
           ordem: str | None = Query(None, max_length=20),
           limite: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
           ctx: Contexto = Depends(_ver)) -> list[dict]:
    with get_cursor() as cur:
        sql, params = servico.consulta_da_lista(unidade_atual(cur, ctx), [status], de, ate, busca,
                                                servico.so_de(ctx.pode, ctx.id_usuario),
                                                agrupar_fornecedor, pedido_por, ordem)
        return pagina(cur, sql, params, limite=limite, offset=offset, resposta=resposta)


@router.get("/resumo")
def resumo(ctx: Contexto = Depends(_ver)) -> dict:
    with get_cursor() as cur:
        return servico.resumo(cur, unidade_atual(cur, ctx), servico.so_de(ctx.pode, ctx.id_usuario))


@router.get("/solicitantes")
def solicitantes(ctx: Contexto = Depends(_ver)) -> list[dict]:
    """Para o filtro "Pedido por". Quem só vê os próprios pedidos recebe só a si mesmo."""
    with get_cursor() as cur:
        lista = servico.solicitantes(cur, unidade_atual(cur, ctx))
        so = servico.so_de(ctx.pode, ctx.id_usuario)
        return [x for x in lista if so is None or x["id"] == so]


@router.get("/produto/{id_produto}")
def opcoes_do_produto(id_produto: int, ctx: Contexto = Depends(_ver)) -> dict:
    with get_cursor() as cur:
        return servico.opcoes_do_produto(cur, unidade_atual(cur, ctx), id_produto,
                                         servico.so_de(ctx.pode, ctx.id_usuario))


@router.get("/frequentes")
def frequentes(ctx: Contexto = Depends(_ver)) -> list[dict]:
    """O que a própria pessoa mais pede nesta loja — atalhos do pedido no celular."""
    with get_cursor() as cur:
        return servico.frequentes(cur, unidade_atual(cur, ctx), ctx.id_usuario)


@router.get("/sugestoes")
def sugestoes(ctx: Contexto = Depends(_ver)) -> list[dict]:
    """O que está abaixo do mínimo e se compra, já na unidade de pedir (etapa 2)."""
    with get_cursor() as cur:
        return servico.sugestoes(cur, unidade_atual(cur, ctx))


@router.post("/lote", status_code=201)
def adicionar_lote(body: OrdemLoteRequest, ctx: Contexto = Depends(_solicitar)) -> dict:
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        r = servico.adicionar_lote(cur, id_unidade, ctx.id_usuario,
                                   [i.model_dump() for i in body.itens], ctx.pode(APROVAR))
        for item, pedido in zip(r.pop("itens"), body.itens):
            auditoria.registrar(
                cur, ctx.id_usuario, "ordem_compra", item["id"],
                "somar" if item["somado"] else "pedir",
                depois={"item": item["item"], "quantidade": str(pedido.quantidade),
                        "um": pedido.um, "origem": body.origem, "status": item["status"]},
                id_unidade=id_unidade)
        # 🔑 Na mesma transação do pedido: se o lote não grava, a pessoa não "ensinou" nada.
        r["aprendidos"] = sum(lista.aprender(cur, ctx.id_usuario, a.termo, a.id_produto)
                              for a in body.apelidos)
    return r


@router.post("/interpretar")
def interpretar(body: OrdemInterpretar, ctx: Contexto = Depends(_solicitar)) -> dict:
    """A lista em texto → a conferência, linha a linha. Não grava nada (pedido do dono, 10/12/2026)."""
    with get_cursor() as cur:
        return lista.interpretar(cur, unidade_atual(cur, ctx), ctx.id_usuario, body.texto,
                                 body.usar_ia)


@router.get("/apelidos")
def apelidos(ctx: Contexto = Depends(_solicitar)) -> list[dict]:
    """O que o sistema aprendeu do jeito de escrever de QUEM chama (202)."""
    with get_cursor() as cur:
        return lista.listar_apelidos(cur, ctx.id_usuario)


@router.delete("/apelidos/{id_apelido}")
def esquecer_apelido(id_apelido: int, ctx: Contexto = Depends(_solicitar)) -> dict:
    with get_cursor() as cur:
        return lista.remover_apelido(cur, ctx.id_usuario, id_apelido)


@router.post("", status_code=201)
def adicionar(body: OrdemItemCreate, ctx: Contexto = Depends(_solicitar)) -> dict:
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        r = servico.adicionar(cur, id_unidade, ctx.id_usuario, body.model_dump(),
                             ctx.pode(APROVAR))
        auditoria.registrar(
            cur, ctx.id_usuario, "ordem_compra", r["id"], "somar" if r["somado"] else "pedir",
            depois={"item": r["item"], "quantidade": str(body.quantidade), "um": body.um,
                    "status": r["status"]},
            id_unidade=id_unidade)
    return r


@router.post("/comprar", status_code=201)
def comprar(body: OrdemComprarRequest, ctx: Contexto = Depends(_comprar)) -> dict:
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        r = servico.comprar(cur, id_unidade, ctx.id_usuario,
                            [i.model_dump() for i in body.itens], body.id_fornecedor)
        for id_item in r["ids"]:
            auditoria.registrar(cur, ctx.id_usuario, "ordem_compra", id_item, "comprar",
                                depois={"id_fornecedor": body.id_fornecedor},
                                id_unidade=id_unidade)
    return r


@router.post("/voltar", status_code=201)
def voltar(body: OrdemVoltarRequest, ctx: Contexto = Depends(_comprar)) -> dict:
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        r = servico.voltar(cur, id_unidade, body.ids)
        for id_item in r["ids"]:
            auditoria.registrar(cur, ctx.id_usuario, "ordem_compra", id_item, "voltar",
                                id_unidade=id_unidade)
    return r


@router.post("/aprovar", status_code=201)
def aprovar(body: OrdemAprovarRequest, ctx: Contexto = Depends(_aprovar)) -> dict:
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        r = servico.aprovar(cur, id_unidade, ctx.id_usuario, body.ids)
        for id_item in r["ids"]:
            auditoria.registrar(cur, ctx.id_usuario, "ordem_compra", id_item, "aprovar",
                                id_unidade=id_unidade)
    return r


@router.post("/recusar", status_code=201)
def recusar(body: OrdemRecusarRequest, ctx: Contexto = Depends(_aprovar)) -> dict:
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        motivo = servico.texto_do_motivo(body.motivo_codigo, body.motivo)
        r = servico.recusar(cur, id_unidade, ctx.id_usuario, body.ids, motivo)
        for id_item in r["ids"]:
            auditoria.registrar(cur, ctx.id_usuario, "ordem_compra", id_item, "recusar",
                                depois={"motivo": motivo, "motivo_codigo": body.motivo_codigo},
                                id_unidade=id_unidade)
    return r


@router.get("/motivos-recusa")
def motivos_recusa(ctx: Contexto = Depends(_ver)) -> list[dict]:
    """Os motivos pré-listados da recusa (10/12/2026), na ordem da tela."""
    return [{"codigo": k, "nome": v} for k, v in servico.MOTIVOS_RECUSA.items()]


@router.put("/{id_item}")
def corrigir(id_item: int, body: OrdemItemUpdate, ctx: Contexto = Depends(_ver)) -> dict:
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        # 216: produto e fornecedor só contam se vieram no corpo (ausente = não mexi).
        dados = body.model_dump()
        dados["_enviados"] = body.model_fields_set
        r = servico.corrigir(cur, id_unidade, id_item, ctx.id_usuario, ctx.pode(COMPRAR),
                             dados, ctx.pode(APROVAR))
        antes, depois = r.pop("antes"), r.pop("depois")
        auditoria.registrar(cur, ctx.id_usuario, "ordem_compra", id_item, "corrigir",
                            antes=antes, depois=depois, id_unidade=id_unidade)
    return r


@router.post("/{id_item}/vincular")
def vincular(id_item: int, body: OrdemVincular, ctx: Contexto = Depends(_ver)) -> dict:
    """O item em texto livre passa a ser um produto do cadastro (175)."""
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        r = servico.vincular(cur, id_unidade, id_item, ctx.id_usuario, ctx.pode(COMPRAR), ctx.pode(APROVAR),
                             body.id_produto, body.um)
        auditoria.registrar(cur, ctx.id_usuario, "ordem_compra", id_item, "vincular",
                            antes={"descricao": r["descricao"]},
                            depois={"id_produto": body.id_produto, "um": r["um"]}, id_unidade=id_unidade)
    return r


@router.post("/{id_item}/cancelar", status_code=201)
def cancelar(id_item: int, ctx: Contexto = Depends(_ver)) -> dict:
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        r = servico.cancelar(cur, id_unidade, id_item, ctx.id_usuario, ctx.pode(COMPRAR),
                             ctx.pode(APROVAR))
        auditoria.registrar(cur, ctx.id_usuario, "ordem_compra", id_item, "cancelar",
                            depois={"item": r["item"]}, id_unidade=id_unidade)
    return r
