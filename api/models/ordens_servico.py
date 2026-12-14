"""A ordem de serviço do pedido (218)."""
from datetime import date

from pydantic import BaseModel, Field


class Marcacao(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=300)
    feito: bool = True


class OsAlterada(BaseModel):
    produzir_em: date
    observacao: str | None = Field(default=None, max_length=500)
