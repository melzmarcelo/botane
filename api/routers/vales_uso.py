"""Vales, o USO no caixa: consultar pelo código, dar baixa (com o cupom) e estornar. Ver `services/vales_uso.py`.

⚠️ O código vai no CORPO (POST), nunca na URL: vale dinheiro e a URL fica em log.
⚠️ `/consultar` e `/baixas/...` vêm ANTES de `/{id_vale}`.
"""

from fastapi import APIRouter, Depends, Response

import auditoria
from database import get_cursor
from models.vales import ValeBaixar, ValeConsultar, ValeEstornar, ValeNovaValidade
from routers.reservas import _unidade
from seguranca import Contexto, requer_permissao
from services import vales_uso as servico

router = APIRouter(prefix="/vales/uso", tags=["Vales"])
_VER = requer_permissao("vales.baixar", "vales.estornar", "vales.prorrogar")
_BAIXAR = requer_permissao("vales.baixar")
_ESTORNAR = requer_permissao("vales.estornar")
_PRORROGAR = requer_permissao("vales.prorrogar")


def _sem_cache(resposta: Response) -> None:
    resposta.headers["Cache-Control"] = "no-store"


@router.post("/consultar")
def consultar(body: ValeConsultar, resposta: Response, ctx: Contexto = Depends(_VER)) -> dict:
    """O vale do código: saldo, se pode usar e o histórico."""
    with get_cursor() as cur:
        _unidade(cur, ctx)
        ficha = servico.ficha(cur, servico.por_codigo(cur, body.codigo))
    _sem_cache(resposta)
    return ficha


@router.post("/baixas/{id_baixa}/estornar")
def estornar(id_baixa: int, body: ValeEstornar, resposta: Response, ctx: Contexto = Depends(_ESTORNAR)) -> dict:
    with get_cursor() as cur:
        id_unidade = _unidade(cur, ctx)
        id_vale, e = servico.estornar(cur, id_unidade, id_baixa, body.motivo, ctx.id_usuario)
        ficha = servico.ficha(cur, id_vale)
        auditoria.registrar(cur, ctx.id_usuario, "vale", id_vale, "estornar_baixa",
                            depois={"baixa": id_baixa, "valor": float(e["valor"]), "cupom": e["cupom"],
                                    "motivo": body.motivo, "saldo": ficha["saldo"]}, id_unidade=id_unidade)
    _sem_cache(resposta)
    return ficha


@router.get("/{id_vale}")
def obter(id_vale: int, resposta: Response, ctx: Contexto = Depends(_VER)) -> dict:
    """A mesma ficha, pelo id (para recarregar depois de uma baixa). Sem o código inteiro."""
    with get_cursor() as cur:
        _unidade(cur, ctx)
        ficha = servico.ficha(cur, id_vale)
    _sem_cache(resposta)
    return ficha


@router.post("/{id_vale}/baixas", status_code=201)
def baixar(id_vale: int, body: ValeBaixar, resposta: Response, ctx: Contexto = Depends(_BAIXAR)) -> dict:
    """A baixa do que foi usado no caixa, total ou parcial, com o cupom do PDV."""
    with get_cursor() as cur:
        id_unidade = _unidade(cur, ctx)
        b, nova = servico.baixar(cur, id_unidade, id_vale, body.valor, body.cupom, body.chave, ctx.id_usuario)
        ficha = servico.ficha(cur, id_vale)
        if nova:
            auditoria.registrar(cur, ctx.id_usuario, "vale", id_vale, "baixar",
                                depois={"valor": float(b["valor"]), "cupom": b["cupom"], "saldo": ficha["saldo"]},
                                id_unidade=id_unidade)
    _sem_cache(resposta)
    return ficha


@router.post("/{id_vale}/validade")
def ajustar_validade(id_vale: int, body: ValeNovaValidade, resposta: Response,
                     ctx: Contexto = Depends(_PRORROGAR)) -> dict:
    """Ajusta a data de vencimento (prorrogar, ou reativar um vencido). Com motivo, e fica registrado."""
    with get_cursor() as cur:
        id_unidade = _unidade(cur, ctx)
        antes = servico.ajustar_validade(cur, id_unidade, id_vale, body.validade, body.motivo, ctx.id_usuario)
        auditoria.registrar(cur, ctx.id_usuario, "vale", id_vale, "ajustar_validade",
                            antes={"validade": str(antes)},
                            depois={"validade": str(body.validade), "motivo": body.motivo}, id_unidade=id_unidade)
        ficha = servico.ficha(cur, id_vale)
    _sem_cache(resposta)
    return ficha
