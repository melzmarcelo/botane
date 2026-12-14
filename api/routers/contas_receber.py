"""Contas a receber GERAL — os títulos dos pedidos e os lançados à mão (migração 217).

🔑 Etapa 2 do estudo de pedidos (decisão 1 do dono, 14/12/2026). Duas chaves: ver e baixar (lançar, receber,
estornar, cancelar). A regra mora em `services/contas_receber.py`.
⚠️ Ver pode ser de outra loja ou da rede (`lojas`); mexer, só na loja do seletor — título de outra loja responde
"não encontrado", como no contas a pagar.
"""

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response

import auditoria
from database import get_cursor
from models.contas_receber import Cancelamento, Ids, Recebimento, TituloManual
from paginacao import pagina
from seguranca import Contexto, lojas_da_consulta, requer_permissao, unidade_atual
from services import contas_receber as servico

router = APIRouter(prefix="/contas-receber", tags=["contas a receber"])

VER, BAIXAR = "financeiro.receber_ver", "financeiro.receber_baixar"
_ver = requer_permissao(VER, BAIXAR)
_baixar = requer_permissao(BAIXAR)
Situacao = Literal["abertos", "vencidos", "hoje", "recebidos", "cancelados", "todos"]


def _auditar(cur, ctx, ids, acao, id_unidade, **depois):
    for i in ids:
        auditoria.registrar(cur, ctx.id_usuario, "conta_receber", i, acao, depois=depois or None,
                            id_unidade=id_unidade)


@router.get("")
def listar(resposta: Response, situacao: Situacao = "abertos", de: date | None = None, ate: date | None = None,
           busca: str | None = Query(None, max_length=80), origem: Literal["PEDIDO", "MANUAL"] | None = None,
           limite: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0),
           lojas: str | None = Query(None, max_length=200), ctx: Contexto = Depends(_ver)) -> dict:
    """A lista e os totais do MESMO recorte (a soma é do recorte inteiro, não da página)."""
    with get_cursor() as cur:
        sql, p = servico.consulta(lojas_da_consulta(cur, ctx, lojas), situacao, de, ate, busca, origem)
        itens = [servico._linha(dict(r)) for r in pagina(cur, sql, p, limite=limite, offset=offset,
                                                          resposta=resposta)]
        return {"itens": itens, "totais": servico.totais(cur, sql, p)}


@router.get("/resumo")
def resumo(lojas: str | None = Query(None, max_length=200), ctx: Contexto = Depends(_ver)) -> dict:
    with get_cursor() as cur:
        return servico.resumo(cur, lojas_da_consulta(cur, ctx, lojas))


@router.post("", status_code=201)
def lancar(body: TituloManual, ctx: Contexto = Depends(_baixar)) -> dict:
    if not body.descricao.strip():
        raise HTTPException(status_code=422, detail="Informe a descrição.")
    with get_cursor() as cur:
        u = unidade_atual(cur, ctx)
        r = servico.lancar(cur, u, ctx.id_usuario, body.model_dump())
        _auditar(cur, ctx, [r["id"]], "lancar", u, valor=str(body.valor), vencimento=str(body.vencimento))
        return r


@router.put("/{id_titulo}")
def corrigir(id_titulo: int, body: TituloManual, ctx: Contexto = Depends(_baixar)) -> dict:
    with get_cursor() as cur:
        u = unidade_atual(cur, ctx)
        r = servico.corrigir(cur, u, id_titulo, body.model_dump())
        _auditar(cur, ctx, [id_titulo], "corrigir", u, vencimento=str(body.vencimento))
        return r


@router.post("/receber")
def receber(body: Recebimento, ctx: Contexto = Depends(_baixar)) -> dict:
    with get_cursor() as cur:
        u = unidade_atual(cur, ctx)
        r = servico.receber(cur, u, ctx.id_usuario, body.ids, body.forma, body.data, body.observacao)
        _auditar(cur, ctx, r["ids"], "receber", u, forma=body.forma)
        return r


@router.post("/estornar")
def estornar(body: Ids, ctx: Contexto = Depends(_baixar)) -> dict:
    with get_cursor() as cur:
        u = unidade_atual(cur, ctx)
        r = servico.estornar(cur, u, ctx.id_usuario, body.ids)
        _auditar(cur, ctx, r["ids"], "estornar", u)
        return r


@router.post("/cancelar")
def cancelar(body: Cancelamento, ctx: Contexto = Depends(_baixar)) -> dict:
    with get_cursor() as cur:
        u = unidade_atual(cur, ctx)
        r = servico.cancelar(cur, u, ctx.id_usuario, body.ids, body.motivo)
        _auditar(cur, ctx, r["ids"], "cancelar", u, motivo=body.motivo)
        return r
