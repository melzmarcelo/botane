"""A ajuda do sistema (o manual), para o conector do Claude e para quem mais precisar ler por texto.

🔑 Só login: o manual é o mesmo para todos (é público na web, em `/ajuda.html`); a regra mora em `services/ajuda.py`.
"""

from fastapi import APIRouter, Depends, Query

from seguranca import Contexto, contexto_atual
from services import ajuda

router = APIRouter(prefix="/ajuda", tags=["Ajuda"])


@router.get("")
def ler(secao: str | None = Query(None, max_length=40), busca: str | None = Query(None, max_length=200),
        limite: int = Query(5, ge=1, le=15), _ctx: Contexto = Depends(contexto_atual)) -> dict:
    """Sem nada: o sumário. Com `secao`: a seção inteira. Com `busca`: as seções que falam disso, com os trechos."""
    if secao:
        return ajuda.secao(secao)
    if busca and busca.strip():
        return ajuda.buscar(busca, limite)
    return ajuda.sumario()
