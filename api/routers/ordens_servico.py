"""As ordens de serviço dos pedidos — cronograma por calendário e por produto, checklist e impressão (218).

🔑 Etapa 3 do estudo de pedidos (decisões 2, 4, 5 e 11 do dono). A regra mora em `services/ordens_servico.py`.
⚠️ Como as rotas de pedidos, exigem o Portal ligado na loja do seletor. Ver pode ser de outra loja ou da rede;
marcar e alterar, só a OS da loja do seletor.
"""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Response

import auditoria
from database import get_cursor
from models.ordens_servico import Capacidade, Marcacao, OsAlterada
from routers.reservas import _unidade
from seguranca import Contexto, lojas_da_consulta, requer_permissao
from services import ordens_servico as servico

router = APIRouter(prefix="/ordens-servico", tags=["Ordens de serviço"])

_VER = requer_permissao("pedidos.producao", "pedidos.operar")
_MARCAR = requer_permissao("pedidos.producao")


@router.get("")
def listar(de: date | None = None, ate: date | None = None, situacao: str = "ativas",
           busca: str | None = Query(None, max_length=80), lojas: str | None = Query(None, max_length=200),
           ctx: Contexto = Depends(_VER)) -> list[dict]:
    with get_cursor() as cur:
        _unidade(cur, ctx)
        return servico.listar(cur, lojas_da_consulta(cur, ctx, lojas), de, ate, situacao, busca)


@router.get("/por-produto")
def por_produto(de: date | None = None, ate: date | None = None, id_setor: int | None = None,
                lojas: str | None = Query(None, max_length=200), ctx: Contexto = Depends(_VER)) -> list[dict]:
    with get_cursor() as cur:
        _unidade(cur, ctx)
        return servico.por_produto(cur, lojas_da_consulta(cur, ctx, lojas), de, ate, id_setor)


@router.get("/capacidade")
def capacidades(ctx: Contexto = Depends(_VER)) -> list[dict]:
    """219: a capacidade por dia de cada produto, na loja do seletor."""
    with get_cursor() as cur:
        return servico.capacidades(cur, _unidade(cur, ctx))


@router.put("/capacidade")
def definir_capacidade(body: Capacidade, ctx: Contexto = Depends(_MARCAR)) -> dict:
    with get_cursor() as cur:
        u = _unidade(cur, ctx)
        r = servico.definir_capacidade(cur, u, ctx.id_usuario, body.id_produto, body.quantidade)
        auditoria.registrar(cur, ctx.id_usuario, "capacidade_producao", body.id_produto, "definir",
                            depois={"quantidade": body.quantidade}, id_unidade=u)
        return r


def _loja_da_os(cur, ctx: Contexto, id_os: int) -> int:
    """A loja vem da OS (o PDF abre sem X-Unidade), conferida com o que a pessoa enxerga."""
    _unidade(cur, ctx)
    cur.execute("SELECT id_unidade FROM ordens_servico WHERE id = %s", (id_os,))
    r = cur.fetchone()
    if not r or not ctx.ve_unidade(r["id_unidade"]):
        raise HTTPException(status_code=404, detail="Ordem de serviço não encontrada.")
    return r["id_unidade"]


@router.get("/{id_os}")
def obter(id_os: int, ctx: Contexto = Depends(_VER)) -> dict:
    with get_cursor() as cur:
        return servico.obter(cur, _loja_da_os(cur, ctx, id_os), id_os)


@router.get("/{id_os}/pdf")
def imprimir(id_os: int, id_setor: int | None = None, ctx: Contexto = Depends(_VER)) -> Response:
    """🔑 Decisão 11 do dono: sem valores monetários. Com `id_setor`, só a parte daquele setor."""
    with get_cursor() as cur:
        conteudo, nome = servico.pdf(cur, _loja_da_os(cur, ctx, id_os), id_os, id_setor)
    return Response(conteudo, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="{nome}"'})


@router.put("/{id_os}")
def alterar(id_os: int, body: OsAlterada, ctx: Contexto = Depends(_MARCAR)) -> dict:
    with get_cursor() as cur:
        u = _loja_da_os(cur, ctx, id_os)
        o = servico.alterar(cur, u, id_os, body.produzir_em, body.observacao)
        auditoria.registrar(cur, ctx.id_usuario, "ordem_servico", id_os, "alterar",
                            depois={"produzir_em": str(body.produzir_em)}, id_unidade=u)
        return o | {"message": f"OS {o['numero']} salva."}


@router.post("/marcar")
def marcar(body: Marcacao, ctx: Contexto = Depends(_MARCAR)) -> dict:
    """O checklist: uma linha, várias, ou a linha do "por produto" (todas as OS dela)."""
    with get_cursor() as cur:
        u = _unidade(cur, ctx)
        r = servico.marcar(cur, u, ctx.id_usuario, body.ids, body.feito)
        auditoria.registrar(cur, ctx.id_usuario, "ordem_servico", None, "marcar" if body.feito else "desmarcar",
                            depois={"linhas": body.ids}, id_unidade=u)
        return r
