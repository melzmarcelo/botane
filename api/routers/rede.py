"""Rede ▸ Estoque e Rede ▸ Vendas (04/12/2026, pedido do dono). Ver `services/rede.py`.

⚠️ As mesmas chaves das telas de uma loja: estoque pede `estoque.saldos` (o valor, só com custo à vista); vendas pede
`cmv.painel` ou `cmv.relatorios`, como o painel de vendas.
"""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query

import relogio
from database import get_cursor
from seguranca import Contexto, requer_permissao
from services import rede as servico

router = APIRouter(prefix="/rede", tags=["rede"])


@router.get("/estoque/resumo")
def resumo_do_estoque(ctx: Contexto = Depends(requer_permissao("estoque.saldos"))) -> dict:
    """O estoque de cada loja e da rede. O produto por loja é o `GET /estoque/saldos-rede` (a mesma tela)."""
    with get_cursor() as cur:
        lojas = servico.lojas_que_ve(cur, ctx)
        return servico.resumo_do_estoque(cur, lojas, ve_custo=ctx.ve_custo)


@router.get("/vendas")
def vendas(inicio: date | None = None, fim: date | None = None,
           ctx: Contexto = Depends(requer_permissao("cmv.painel", "cmv.relatorios"))) -> dict:
    """As vendas de cada loja e da rede no período (sem datas: do dia 1º do mês até hoje)."""
    hoje = relogio.hoje_da_casa()
    inicio = inicio or hoje.replace(day=1)
    fim = fim or hoje
    if fim < inicio:
        raise HTTPException(status_code=400, detail="O fim do período vem antes do início.")
    if (fim - inicio).days > 366:
        raise HTTPException(status_code=400, detail="Escolha um período de até um ano.")
    with get_cursor() as cur:
        return servico.vendas(cur, servico.lojas_que_ve(cur, ctx), inicio, fim)
