"""NCM e CEST com descrição (migração 229, 15/12/2026). `services/tabelas_fiscais.py`."""
from fastapi import APIRouter, Depends, Query

from database import get_cursor
from seguranca import Contexto, requer_permissao
from services import tabelas_fiscais as servico

router = APIRouter(prefix="/fiscal", tags=["fiscal"])
_VER = requer_permissao("cadastros.produtos", "pdv.consultar", "integracao.pdv")


@router.get("/ncm")
def buscar_ncm(busca: str = Query("", max_length=80), ctx: Contexto = Depends(_VER)) -> dict:
    with get_cursor() as cur:
        return {"itens": servico.buscar_ncm(cur, busca)}


@router.get("/conferir")
def conferir(ncm: str = Query("", max_length=12), cest: str = Query("", max_length=12),
             ctx: Contexto = Depends(_VER)) -> dict:
    with get_cursor() as cur:
        return servico.conferir(cur, ncm, cest)
