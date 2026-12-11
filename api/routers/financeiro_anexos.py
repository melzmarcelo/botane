"""Anexos das contas a pagar e a receber (11/12/2026, migração 205). Conta em `services/financeiro_anexos.py`.

🔑 A chave depende da ORIGEM: pagar → ver com `financeiro.pagar_ver|lancar|baixar`, anexar/excluir com
`financeiro.pagar_lancar|baixar`; receber → ver com `consumo.periodos|cmv.relatorios`, anexar/excluir com
`consumo.periodos`. A rota declara a união (regra 4) e confere a da origem dentro.
"""
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile

import arquivos
import auditoria
from database import get_cursor
from seguranca import Contexto, requer_permissao, unidade_atual
from services import financeiro_anexos as servico

router = APIRouter(prefix="/financeiro-anexos", tags=["anexos do financeiro"])

_VER = {"PAGAR": ("financeiro.pagar_ver", "financeiro.pagar_lancar", "financeiro.pagar_baixar"),
        "RECEBER": ("consumo.periodos", "cmv.relatorios")}
_MEXER = {"PAGAR": ("financeiro.pagar_lancar", "financeiro.pagar_baixar"), "RECEBER": ("consumo.periodos",)}
_qualquer = requer_permissao(*{c for t in _VER.values() for c in t})
_mexer_algum = requer_permissao(*{c for t in _MEXER.values() for c in t})
LIMITE_FOTO = 8 * 1024 * 1024


def _exigir(ctx: Contexto, chaves: tuple[str, ...]) -> None:
    if not any(ctx.pode(c) for c in chaves):
        raise HTTPException(status_code=403, detail="Sem permissão para os anexos deste lançamento.")


# ⚠️ Antes de "/{origem}/{id_registro}": senão "arquivo" casa como origem e a rota responde 422.
@router.get("/arquivo/{id_anexo}")
def baixar(id_anexo: int, ctx: Contexto = Depends(_qualquer)) -> Response:
    with get_cursor() as cur:
        a = servico.achar(cur, unidade_atual(cur, ctx), id_anexo)
    _exigir(ctx, _VER[a["origem"]])
    achado = arquivos.ler(f"{arquivos.PREFIXO_URL}/{a['arquivo']}")
    if not achado:
        raise HTTPException(status_code=404, detail="O arquivo não foi encontrado.")
    conteudo, tipo = achado
    return Response(content=conteudo, media_type=tipo, headers={"Cache-Control": "private, max-age=3600"})


@router.get("/{origem}/{id_registro}")
def listar(origem: Literal["pagar", "receber"], id_registro: int, ctx: Contexto = Depends(_qualquer)) -> list[dict]:
    o = servico.ORIGENS[origem]
    _exigir(ctx, _VER[o])
    with get_cursor() as cur:
        return servico.listar(cur, unidade_atual(cur, ctx), o, id_registro)


@router.post("/{origem}/{id_registro}", status_code=201)
async def anexar(origem: Literal["pagar", "receber"], id_registro: int,
                 arquivo: UploadFile = File(...),
                 descricao: str | None = Form(None, max_length=200),
                 ctx: Contexto = Depends(_mexer_algum)) -> dict:
    """Foto (PNG, JPG, WEBP) ou PDF. ⚠️ Lido antes da transação (não prender conexão durante o envio)."""
    o = servico.ORIGENS[origem]
    _exigir(ctx, _MEXER[o])
    if (arquivo.content_type or "") == arquivos.PDF_TIPO:
        conteudo, tipo, extensao = await arquivos.ler_pdf(arquivo)
    else:
        conteudo, tipo, extensao = await arquivos.ler_enviada(arquivo, limite=LIMITE_FOTO)
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        r = servico.anexar(cur, id_unidade, o, id_registro, ctx.id_usuario, conteudo, tipo, extensao,
                           arquivo.filename, descricao)
        auditoria.registrar(cur, ctx.id_usuario, "conta_pagar" if o == "PAGAR" else "lote_cobranca", id_registro,
                            "anexar", depois={"anexo": r["id"], "arquivo": arquivo.filename, "tipo": tipo},
                            id_unidade=id_unidade)
    return r


@router.delete("/{id_anexo}")
def excluir(id_anexo: int, ctx: Contexto = Depends(_mexer_algum)) -> dict:
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        a = servico.achar(cur, id_unidade, id_anexo)
        _exigir(ctx, _MEXER[a["origem"]])
        servico.excluir(cur, id_unidade, id_anexo)
        auditoria.registrar(cur, ctx.id_usuario, "conta_pagar" if a["origem"] == "PAGAR" else "lote_cobranca",
                            a["id_registro"], "excluir_anexo",
                            antes={"anexo": id_anexo, "arquivo": a["nome_original"]}, id_unidade=id_unidade)
    return {"id": id_anexo, "message": "Anexo excluído."}
