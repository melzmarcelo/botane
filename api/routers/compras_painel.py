"""Painel de compras (10/12/2026, pedido do dono) — começa pelas variações de preço de compra.

A conta está em `services/compras_painel.py`. A chave é a de quem vê as notas (`compras.notas`), e o dono do CMV
(`cmv.relatorios`) também, porque é a mesma informação que ele já via no "O que subiu de preço".
"""
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Query

from database import get_cursor
from seguranca import Contexto, requer_permissao, unidade_atual
from services import compras_painel as servico

router = APIRouter(prefix="/compras-painel", tags=["painel de compras"])
_ver = requer_permissao("compras.notas", "cmv.relatorios")


@router.get("/precos")
def precos(
    inicio: date | None = None,
    fim: date | None = None,
    agrupar: Literal["produto", "fornecedor", "categoria"] = "produto",
    categoria: int | None = Query(None, ge=0),
    fornecedor: str | None = Query(None, max_length=200),
    busca: str | None = Query(None, max_length=120),
    sentido: Literal["todos", "subiram", "cairam"] = "todos",
    ordem: Literal["impacto", "alta", "queda", "variacao", "valor", "nome"] = "impacto",
    limite: int = Query(200, ge=10, le=2000),
    ctx: Contexto = Depends(_ver),
) -> dict:
    """As variações de preço de compra do período, por produto, fornecedor ou categoria. Sem datas, desde sempre."""
    with get_cursor() as cur:
        return servico.painel(cur, unidade_atual(cur, ctx), inicio, fim, agrupar=agrupar, id_categoria=categoria,
                              fornecedor=fornecedor or None, busca=busca, sentido=sentido, ordem=ordem,
                              limite=limite)


@router.get("/precos/{id_produto}")
def compras_do_produto(
    id_produto: int,
    inicio: date | None = None,
    fim: date | None = None,
    fornecedor: str | None = Query(None, max_length=200),
    ctx: Contexto = Depends(_ver),
) -> list[dict]:
    """Cada compra do produto no período, mais a de antes (a base da comparação)."""
    with get_cursor() as cur:
        return servico.compras_do_produto(cur, unidade_atual(cur, ctx), id_produto, inicio, fim,
                                          fornecedor or None)
