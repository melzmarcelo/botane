"""O que precisa de atenção, e as listas por trás de cada alerta."""

from fastapi import APIRouter, Depends, HTTPException, Query

from database import get_cursor
from seguranca import Contexto, contexto_atual, frase_sem_permissao, unidade_atual
from services import alertas as motor

router = APIRouter(prefix="/alertas", tags=["alertas"])


@router.get("")
def listar(ctx: Contexto = Depends(contexto_atual)) -> list[dict]:
    with get_cursor() as cur:
        todos = motor.levantar(cur, unidade_atual(cur, ctx))
    return motor.visiveis(ctx, todos)


@router.get("/vencimentos")
def vencimentos(dias: int | None = Query(default=None, ge=0, le=365),
                ctx: Contexto = Depends(contexto_atual)) -> list[dict]:
    if not ctx.pode("estoque.saldos"):
        raise HTTPException(status_code=403, detail=frase_sem_permissao("estoque.saldos"))
    with get_cursor() as cur:
        return motor.vencimentos(cur, unidade_atual(cur, ctx), dias)


@router.get("/abaixo-do-minimo")
def abaixo_do_minimo(ctx: Contexto = Depends(contexto_atual)) -> list[dict]:
    if not ctx.pode("estoque.saldos"):
        raise HTTPException(status_code=403, detail=frase_sem_permissao("estoque.saldos"))
    with get_cursor() as cur:
        return motor.abaixo_do_minimo(cur, unidade_atual(cur, ctx))
