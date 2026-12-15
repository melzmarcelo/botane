"""Melhorias (15/12/2026, migração 223, pedido do dono). Regra em `services/melhorias.py`.

🔑 `melhorias.abrir`: ver, abrir, comentar e anexar. `melhorias.gerir`: situação e prioridade (quem abriu ainda pode
cancelar o próprio pedido aberto e confirmar/devolver o que foi entregue). Pelo conector (MCP), o comentário fica
marcado `pelo_conector` — a tela mostra "pelo Claude".
"""
from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile

import arquivos
import auditoria
from database import get_cursor
from models.melhorias import (MelhoriaAnexoBase64, MelhoriaComentario, MelhoriaCorrecao, MelhoriaMudanca,
                              MelhoriaNova)
from seguranca import Contexto, requer_permissao, unidade_atual
from services import fotos_por_link
from services import melhorias as servico

router = APIRouter(prefix="/melhorias", tags=["melhorias"])
_abrir = requer_permissao("melhorias.abrir", "melhorias.gerir")
LIMITE_FOTO = 8 * 1024 * 1024


def _conector(ctx: Contexto) -> bool:
    return ctx.id_token is not None


@router.get("")
def listar(filtro: str = "abertas", busca: str | None = None, tipo: str | None = None,
           ctx: Contexto = Depends(_abrir)) -> dict:
    with get_cursor() as cur:
        return {"itens": servico.listar(cur, filtro, busca, tipo), "contagem": servico.contagem(cur)}


@router.post("", status_code=201)
def criar(body: MelhoriaNova, ctx: Contexto = Depends(_abrir)) -> dict:
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        r = servico.criar(cur, ctx.id_usuario, id_unidade, body.model_dump())
        auditoria.registrar(cur, ctx.id_usuario, "melhoria", r["id"], "criar",
                            depois={"tipo": body.tipo, "titulo": body.titulo, "conector": _conector(ctx)},
                            id_unidade=id_unidade)
    return r


# ⚠️ Antes de "/{id_melhoria}": senão "anexo" casa como id e a rota responde 422.
@router.get("/anexo/{id_anexo}")
def baixar(id_anexo: int, ctx: Contexto = Depends(_abrir)) -> Response:
    with get_cursor() as cur:
        a = servico.achar_anexo(cur, id_anexo)
    achado = arquivos.ler(f"{arquivos.PREFIXO_URL}/{a['arquivo']}")
    if not achado:
        raise HTTPException(status_code=404, detail="O arquivo não foi encontrado.")
    conteudo, tipo = achado
    return Response(content=conteudo, media_type=tipo, headers={"Cache-Control": "private, max-age=3600"})


@router.get("/anexo/{id_anexo}/para-o-claude")
def anexo_para_o_claude(id_anexo: int, ctx: Contexto = Depends(_abrir)) -> dict:
    """🔑 O conector devolve a FOTO ao Claude como imagem (`routers/mcp.py` lê `_imagem_mcp`). PDF vai como aviso."""
    import base64
    with get_cursor() as cur:
        a = servico.achar_anexo(cur, id_anexo)
    achado = arquivos.ler(f"{arquivos.PREFIXO_URL}/{a['arquivo']}")
    if not achado:
        raise HTTPException(status_code=404, detail="O arquivo não foi encontrado.")
    conteudo, tipo = achado
    if not tipo.startswith("image/"):
        return {"id": id_anexo, "nome": a["nome_original"], "tipo": tipo,
                "aviso": "Não é imagem: abra no sistema (Administração ▸ Melhorias) para ver."}
    return {"_imagem_mcp": {"data": base64.b64encode(conteudo).decode(), "mimeType": tipo},
            "id": id_anexo, "nome": a["nome_original"], "id_melhoria": a["id_melhoria"]}


@router.get("/{id_melhoria}")
def detalhe(id_melhoria: int, ctx: Contexto = Depends(_abrir)) -> dict:
    with get_cursor() as cur:
        return servico.detalhe(cur, id_melhoria)


@router.put("/{id_melhoria}")
def corrigir(id_melhoria: int, body: MelhoriaCorrecao, ctx: Contexto = Depends(_abrir)) -> dict:
    with get_cursor() as cur:
        r = servico.editar(cur, id_melhoria, ctx.id_usuario, ctx.pode("melhorias.gerir"),
                           body.model_dump(exclude_unset=True))
        auditoria.registrar(cur, ctx.id_usuario, "melhoria", id_melhoria, "corrigir",
                            depois=body.model_dump(exclude_unset=True))
    return r


@router.post("/{id_melhoria}/comentarios", status_code=201)
def comentar(id_melhoria: int, body: MelhoriaComentario, ctx: Contexto = Depends(_abrir)) -> dict:
    with get_cursor() as cur:
        return servico.comentar(cur, id_melhoria, ctx.id_usuario, body.texto, _conector(ctx))


@router.post("/{id_melhoria}/situacao")
def mudar(id_melhoria: int, body: MelhoriaMudanca, ctx: Contexto = Depends(_abrir)) -> dict:
    with get_cursor() as cur:
        r = servico.mudar(cur, id_melhoria, ctx.id_usuario, ctx.pode("melhorias.gerir"), _conector(ctx),
                          body.situacao, body.prioridade, body.versao, body.texto)
        auditoria.registrar(cur, ctx.id_usuario, "melhoria", id_melhoria, "mudar",
                            depois=body.model_dump(exclude_unset=True, exclude={"texto"}))
    return r


@router.post("/{id_melhoria}/anexos", status_code=201)
async def anexar(id_melhoria: int, arquivo: UploadFile = File(...), id_evento: int | None = Form(None),
                 ctx: Contexto = Depends(_abrir)) -> dict:
    """Foto (PNG, JPG, WEBP) ou PDF. ⚠️ Lido antes da transação (não prender conexão durante o envio)."""
    if (arquivo.content_type or "") == arquivos.PDF_TIPO:
        conteudo, tipo, extensao = await arquivos.ler_pdf(arquivo)
    else:
        conteudo, tipo, extensao = await arquivos.ler_enviada(arquivo, limite=LIMITE_FOTO)
    with get_cursor() as cur:
        return servico.anexar(cur, id_melhoria, ctx.id_usuario, conteudo, tipo, extensao, arquivo.filename,
                              id_evento)


@router.post("/{id_melhoria}/anexos-base64", status_code=201)
def anexar_base64(id_melhoria: int, body: MelhoriaAnexoBase64, ctx: Contexto = Depends(_abrir)) -> dict:
    """Pelo conector: a imagem por link (preferido) ou base64."""
    if bool(body.imagem_base64) == bool(body.imagem_url):
        raise HTTPException(status_code=422, detail="Mande a imagem em `imagem_url` (link) OU em `imagem_base64`.")
    if body.imagem_url:
        conteudo, tipo, extensao, _ = fotos_por_link.imagem_do_link(body.imagem_url)
    else:
        conteudo, tipo, extensao = arquivos.ler_base64(body.imagem_base64)
    with get_cursor() as cur:
        return servico.anexar(cur, id_melhoria, ctx.id_usuario, conteudo, tipo, extensao,
                              body.nome_arquivo or f"imagem{extensao}", body.id_evento)


@router.delete("/anexo/{id_anexo}")
def excluir_anexo(id_anexo: int, ctx: Contexto = Depends(_abrir)) -> dict:
    with get_cursor() as cur:
        a = servico.excluir_anexo(cur, id_anexo, ctx.id_usuario, ctx.pode("melhorias.gerir"))
        auditoria.registrar(cur, ctx.id_usuario, "melhoria", a["id_melhoria"], "excluir_anexo",
                            antes={"anexo": id_anexo, "arquivo": a["nome_original"]})
    return {"id": id_anexo, "message": "Anexo excluído."}
