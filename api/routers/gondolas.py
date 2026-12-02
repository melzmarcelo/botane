"""Gôndolas (176): planograma, reposição e fim do dia. Ver `services/gondolas.py`.

⚠️ `/locais`, `/reposicao` e `/encerramento` vêm antes de `/{id_local}/...`.
"""

from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query, Response

import auditoria
import relogio
from database import get_cursor
from models.gondolas import (ConferenciaDaGondola, FimDoDia, ItemDoPlanograma, LocalDaGondola,
                             ProduzirParaGondola, Reposicao)
from seguranca import Contexto, requer_permissao, unidade_atual
from services import exportacao, gondolas as servico
from services import exportacao_catalogo

router = APIRouter(prefix="/gondolas", tags=["Gôndolas"])
_VER = requer_permissao("gondolas.configurar", "gondolas.repor")
_CONFIGURAR = requer_permissao("gondolas.configurar")
_REPOR = requer_permissao("gondolas.repor")
_CONFERIR = requer_permissao("gondolas.conferir")


def _dia(data: date | None) -> date:
    return data or relogio.hoje_da_casa()


@router.get("/locais")
def locais(ctx: Contexto = Depends(_VER)) -> list[dict]:
    with get_cursor() as cur:
        return servico.locais(cur, unidade_atual(cur, ctx))


@router.put("/locais/{id_local}")
def configurar_local(id_local: int, body: LocalDaGondola, ctx: Contexto = Depends(_CONFIGURAR)) -> dict:
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        r = servico.configurar_local(cur, id_unidade, id_local, body.exposicao, body.id_local_abastece, body.prioridade)
        auditoria.registrar(cur, ctx.id_usuario, "gondola", id_local, "configurar", depois=body.model_dump(),
                            id_unidade=id_unidade)
        return r


@router.get("/reposicao")
def reposicao(data: date | None = None, ctx: Contexto = Depends(_REPOR)) -> dict:
    with get_cursor() as cur:
        return servico.reposicao(cur, unidade_atual(cur, ctx), _dia(data))


@router.post("/reposicao", status_code=201)
def lancar_reposicao(body: Reposicao, ctx: Contexto = Depends(_REPOR)) -> dict:
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        r = servico.lancar_reposicao(cur, id_unidade, body.data, [i.model_dump() for i in body.itens], body.chave,
                                     ctx.id_usuario)
        if not r["repetida"]:
            auditoria.registrar(cur, ctx.id_usuario, "gondola_rodada", r["id"], "repor",
                                depois={"data": str(body.data), "transferencias": r["transferencias"]},
                                id_unidade=id_unidade)
        return r


@router.post("/reposicao/produzir", status_code=201)
def produzir(body: ProduzirParaGondola, ctx: Contexto = Depends(_REPOR)) -> dict:
    """O que falta e é produzido vai para a agenda de produção do dia."""
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        r = servico.agendar_producao(cur, id_unidade, body.data, [i.model_dump() for i in body.itens], ctx.id_usuario)
        auditoria.registrar(cur, ctx.id_usuario, "gondola", 0, "agendar_producao",
                            depois={"data": str(body.data), "agendados": r["agendados"]}, id_unidade=id_unidade)
        return r


@router.get("/reposicao.pdf")
def reposicao_pdf(data: date | None = None, ctx: Contexto = Depends(_REPOR)) -> Response:
    """A lista de reposição do dia, para quem repõe: onde pegar, para onde levar, quanto; e o que falta."""
    dia = _dia(data)
    with get_cursor() as cur:
        r = servico.reposicao(cur, unidade_atual(cur, ctx), dia)
        timbre = exportacao_catalogo.papel_timbrado(cur)
    linhas = sorted([l for l in r["linhas"] if l["repor"] > 0],
                    key=lambda l: (l["origem"] or "zzz", l["gondola"], l["produto"]))
    for l in linhas:
        l["o_que_fazer"] = ({"PRODUZIR": f"produzir {exportacao.quantidade_br(l['falta'], l['um'])}",
                             "COMPRAR": f"comprar {exportacao.quantidade_br(l['falta'], l['um'])}"}.get(l["acao_falta"])
                            or "")
        l["origem"] = l["origem"] or "—"
    colunas = [("origem", "Pegar em"), ("gondola", "Levar para"), ("produto", "Produto"), ("um", "Unid."),
               ("na_gondola", "Na gôndola"), ("alvo", "Alvo"), ("transferir", "Levar"), ("o_que_fazer", "Falta")]
    resumo = [("Dia", f"{dia:%d/%m/%Y}"), ("Itens a repor", r["resumo"]["repor"]),
              ("Transferir", r["resumo"]["transferir"]), ("Produzir", r["resumo"]["produzir"]),
              ("Comprar", r["resumo"]["comprar"]), ("Em ruptura agora", r["resumo"]["ruptura"])]
    pdf = exportacao.pdf_de(linhas, colunas, titulo=f"Reposição das gôndolas — {dia:%d/%m/%Y}", resumo=resumo,
                            empresa=timbre, emitido_por=ctx.nome, vazio="Nada a repor neste dia.")
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="reposicao-{dia:%Y-%m-%d}.pdf"'})


@router.get("/encerramento")
def encerramento(data: date | None = None, ctx: Contexto = Depends(_REPOR)) -> dict:
    with get_cursor() as cur:
        return servico.encerramento(cur, unidade_atual(cur, ctx), _dia(data))


@router.post("/encerramento", status_code=201)
def lancar_encerramento(body: FimDoDia, ctx: Contexto = Depends(_REPOR)) -> dict:
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        r = servico.lancar_encerramento(cur, id_unidade, body.data, [i.model_dump() for i in body.itens], body.chave,
                                        ctx.id_usuario)
        if not r["repetida"]:
            auditoria.registrar(cur, ctx.id_usuario, "gondola_rodada", r["id"], "encerrar_dia",
                                depois={"data": str(body.data), "fica": r.get("fica"), "volta": r.get("volta"),
                                        "sai": r.get("sai")}, id_unidade=id_unidade)
        return r


@router.get("/indicadores")
def indicadores(de: date | None = None, ate: date | None = None, ctx: Contexto = Depends(_VER)) -> dict:
    """A ruptura no período (padrão: os últimos 7 dias), os produtos que mais faltam e a sobra de vitrine."""
    fim = ate or relogio.hoje_da_casa()
    with get_cursor() as cur:
        return servico.indicadores(cur, unidade_atual(cur, ctx), de or fim - timedelta(days=6), fim)


@router.get("/{id_local}/conferencia")
def conferencia(id_local: int, data: date | None = None, ctx: Contexto = Depends(_CONFERIR)) -> dict:
    """O que conferir na gôndola (cega: sem o saldo do sistema)."""
    with get_cursor() as cur:
        return servico.conferencia(cur, unidade_atual(cur, ctx), id_local, _dia(data))


@router.post("/{id_local}/conferencia", status_code=201)
def lancar_conferencia(id_local: int, body: ConferenciaDaGondola, ctx: Contexto = Depends(_CONFERIR)) -> dict:
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        r = servico.lancar_conferencia(cur, id_unidade, id_local, body.data, [i.model_dump() for i in body.itens],
                                       body.chave, ctx.id_usuario)
        if not r["repetida"]:
            auditoria.registrar(cur, ctx.id_usuario, "gondola_rodada", r["id"], "conferir",
                                depois={"gondola": id_local, "conferidos": r["conferidos"], "ajustes": r["ajustes"]},
                                id_unidade=id_unidade)
        return r


@router.get("/{id_local}/itens")
def itens(id_local: int, ctx: Contexto = Depends(_VER)) -> list[dict]:
    with get_cursor() as cur:
        return servico.itens(cur, unidade_atual(cur, ctx), id_local)


@router.post("/{id_local}/itens", status_code=201)
def incluir_item(id_local: int, body: ItemDoPlanograma, ctx: Contexto = Depends(_CONFIGURAR)) -> dict:
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        r = servico.gravar_item(cur, id_unidade, id_local, body.model_dump(), ctx.id_usuario)
        auditoria.registrar(cur, ctx.id_usuario, "gondola", id_local, "incluir_item",
                            depois={"id_produto": body.id_produto, "tipo": body.tipo,
                                    "alvo": body.quantidade_alvo}, id_unidade=id_unidade)
        return r


@router.put("/{id_local}/itens/{id_item}")
def corrigir_item(id_local: int, id_item: int, body: ItemDoPlanograma, ctx: Contexto = Depends(_CONFIGURAR)) -> dict:
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        r = servico.gravar_item(cur, id_unidade, id_local, body.model_dump(), ctx.id_usuario, id_item)
        auditoria.registrar(cur, ctx.id_usuario, "gondola", id_local, "corrigir_item",
                            depois={"item": id_item, "tipo": body.tipo, "alvo": body.quantidade_alvo},
                            id_unidade=id_unidade)
        return r


@router.delete("/{id_local}/itens/{id_item}")
def remover_item(id_local: int, id_item: int, ctx: Contexto = Depends(_CONFIGURAR)) -> dict:
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        servico.remover_item(cur, id_unidade, id_local, id_item)
        auditoria.registrar(cur, ctx.id_usuario, "gondola", id_local, "remover_item", antes={"item": id_item},
                            id_unidade=id_unidade)
    return {"message": "Item tirado do planograma."}
