"""A liberação de telas da instalação (migração 180) — só o programador.

🔑 Ver `services/licenca.py`. ⚠️ A trava é o campo `usuarios.programador`, e não uma chave de
papel: se fosse chave, o administrador da casa poderia se dar a liberação pela tela de Papéis — e
é justamente o que esta tela existe para decidir por ele.
"""

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

import auditoria
from database import get_cursor
from seguranca import Contexto, contexto_atual
from services import licenca as servico

router = APIRouter(prefix="/licenca", tags=["liberação de telas"])


class LiberacaoRequest(BaseModel):
    """O que fica DESLIGADO, inteiro: as telas e as chaves que ficaram sem tela ligada."""

    telas_desligadas: list[str] = Field(default_factory=list, max_length=500)
    chaves_desligadas: list[str] = Field(default_factory=list, max_length=500)


@router.get("")
def obter(ctx: Contexto = Depends(contexto_atual)) -> dict:
    with get_cursor() as cur:
        servico.exigir_programador(cur, ctx.id_usuario)
        return servico.situacao(cur)


@router.put("")
def gravar(body: LiberacaoRequest, ctx: Contexto = Depends(contexto_atual)) -> dict:
    with get_cursor() as cur:
        servico.exigir_programador(cur, ctx.id_usuario)
        r = servico.gravar(cur, ctx.id_usuario, body.telas_desligadas, body.chaves_desligadas)
        auditoria.registrar(cur, ctx.id_usuario, "licenca", 0, "gravar", antes=r.pop("antes"),
                            depois={"telas": r["telas_desligadas"], "chaves": r["chaves_desligadas"]})
    n = len(r["telas_desligadas"])
    return {**r, "message": ("Liberação salva: todas as telas liberadas." if not n
                             else f"Liberação salva: {n} tela(s) desligada(s).")}
