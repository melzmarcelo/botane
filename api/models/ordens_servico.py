"""A ordem de serviço do pedido (218)."""
from datetime import date

from pydantic import BaseModel, Field


class Marcacao(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=300)
    feito: bool = True


class OsAlterada(BaseModel):
    produzir_em: date
    observacao: str | None = Field(default=None, max_length=500)


class Capacidade(BaseModel):
    """219: quanto a casa dá conta de produzir por dia, para os pedidos. Vazio = sem limite."""
    id_produto: int
    quantidade: float | None = Field(default=None, ge=0, le=1_000_000)
