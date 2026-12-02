"""Vales do Portal de Clientes — parte 1, o cadastro. Ver `services/vales.py`.

⚠️ A porta do Portal: sem ele ligado na loja, recusa com 409 (`_unidade`).
⚠️ `/campos` vem ANTES de `/{id_modelo}`: com o id inteiro, "campos" viraria 422.
"""

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from starlette.concurrency import run_in_threadpool

import arquivos
import auditoria
from database import get_cursor
from models.vales import ValeModeloGravar
from routers.reservas import _unidade
from seguranca import Contexto, requer_permissao
from services import vales as servico

router = APIRouter(prefix="/vales/modelos", tags=["Vales"])
# ⚠️ Quem edita também vê: o menu abre com qualquer uma das duas chaves.
_VER = requer_permissao("vales.ver", "vales.editar")
_EDITAR = requer_permissao("vales.editar")


def _resumo(m: dict) -> dict:
    """O que vai para a auditoria: o bastante para saber o que mudou."""
    return {"nome": m["nome"], "vigencia_de": str(m["vigencia_de"]),
            "vigencia_ate": str(m["vigencia_ate"]) if m["vigencia_ate"] else None,
            "ativo": m["ativo"], "largura_mm": float(m["largura_mm"]), "campos": m["campos"],
            "valores": m["valores"], "validade_meses": m["validade_meses"], "no_site": m["no_site"],
            "desconto_tipo": m.get("desconto_tipo"), "desconto": m.get("desconto")}


@router.get("")
def listar(ctx: Contexto = Depends(_VER)) -> list[dict]:
    with get_cursor() as cur:
        return servico.listar(cur, _unidade(cur, ctx))


@router.get("/campos")
def campos(ctx: Contexto = Depends(_VER)) -> list[dict]:
    """As variáveis que a arte aceita, com o exemplo de cada uma."""
    return servico.CAMPOS


@router.post("", status_code=201)
def criar(body: ValeModeloGravar, ctx: Contexto = Depends(_EDITAR)) -> dict:
    with get_cursor() as cur:
        id_unidade = _unidade(cur, ctx)
        novo = servico.criar(cur, id_unidade, body.model_dump(), ctx.id_usuario)
        auditoria.registrar(cur, ctx.id_usuario, "vale_modelo", novo["id"], "criar",
                            depois=_resumo(novo), id_unidade=id_unidade)
        return novo


@router.get("/{id_modelo}")
def obter(id_modelo: int, ctx: Contexto = Depends(_VER)) -> dict:
    with get_cursor() as cur:
        return servico.obter(cur, _unidade(cur, ctx), id_modelo)


@router.put("/{id_modelo}")
def atualizar(id_modelo: int, body: ValeModeloGravar, ctx: Contexto = Depends(_EDITAR)) -> dict:
    with get_cursor() as cur:
        id_unidade = _unidade(cur, ctx)
        antes = servico.obter(cur, id_unidade, id_modelo, travar=True)
        depois = servico.atualizar(cur, id_unidade, id_modelo, body.model_dump())
        auditoria.registrar(cur, ctx.id_usuario, "vale_modelo", id_modelo, "atualizar",
                            antes=_resumo(antes), depois=_resumo(depois), id_unidade=id_unidade)
        return depois


@router.delete("/{id_modelo}")
def remover(id_modelo: int, ctx: Contexto = Depends(_EDITAR)) -> dict:
    with get_cursor() as cur:
        id_unidade = _unidade(cur, ctx)
        antes = servico.obter(cur, id_unidade, id_modelo, travar=True)
        fora = servico.remover(cur, id_unidade, id_modelo)
        auditoria.registrar(cur, ctx.id_usuario, "vale_modelo", id_modelo, "excluir",
                            antes=_resumo(antes), id_unidade=id_unidade)
        return fora


@router.post("/{id_modelo}/imagem")
async def enviar_imagem(id_modelo: int, arquivo: UploadFile = File(...),
                        ctx: Contexto = Depends(_EDITAR)) -> dict:
    dados, mime, extensao = await arquivos.ler_enviada(arquivo, servico.LIMITE_BYTES)
    medidas = await run_in_threadpool(servico.medir, dados)
    with get_cursor() as cur:
        id_unidade = _unidade(cur, ctx)
        posto = servico.guardar_imagem(cur, id_unidade, id_modelo, dados, mime, extensao, medidas)
        auditoria.registrar(cur, ctx.id_usuario, "vale_modelo", id_modelo, "enviar_imagem",
                            depois={"nome": arquivo.filename, "medidas": list(medidas)},
                            id_unidade=id_unidade)
        return posto


@router.get("/{id_modelo}/prova.pdf")
def prova(id_modelo: int, ctx: Contexto = Depends(_VER)) -> Response:
    """A prova de impressão, com dados de exemplo e o carimbo "sem valor".

    ⚠️ A loja vem do MODELO, conferida com o que a pessoa enxerga: o `api.abrir` da web não manda
    `X-Unidade`, e pela loja padrão a prova de uma filial responderia 404.
    """
    with get_cursor() as cur:
        cur.execute("SELECT id_unidade FROM vale_modelos WHERE id = %s", (id_modelo,))
        dono = cur.fetchone()
        if not dono or not ctx.ve_unidade(dono["id_unidade"]):
            raise HTTPException(status_code=404, detail="Vale não encontrado.")
        m = servico.obter(cur, dono["id_unidade"], id_modelo)
    arte = arquivos.ler(m["imagem_url"])
    if not arte:
        raise HTTPException(status_code=409, detail="Envie a imagem de fundo antes de imprimir a prova.")
    return Response(servico.pdf(m, arte[0], servico.EXEMPLOS, prova=True),
                    media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="prova-vale-{id_modelo}.pdf"'})
