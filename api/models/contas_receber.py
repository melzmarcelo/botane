"""Contas a receber geral — o que entra pelas rotas de `routers/contas_receber.py` (migração 217)."""

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

Forma = Literal["PIX", "CARTAO", "DINHEIRO", "TRANSFERENCIA", "LINK", "BOLETO", "OUTRO"]


class TituloManual(BaseModel):
    """O título lançado à mão. ⚠️ No título de PEDIDO, a correção só usa vencimento, forma prevista e observação."""
    cliente: str | None = Field(default=None, max_length=120)
    id_cliente: int | None = None
    descricao: str = Field(default="", max_length=200)
    # ⚠️ Decimal: é dinheiro (regra 2 do CLAUDE.md).
    valor: Decimal = Field(default=Decimal("0.01"), gt=0, max_digits=14, decimal_places=2)
    vencimento: date
    forma_prevista: Forma | None = None
    observacao: str | None = Field(default=None, max_length=300)


class Recebimento(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=200)
    forma: Forma
    data: date | None = None
    observacao: str | None = Field(default=None, max_length=300)


class Ids(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=200)


class Cancelamento(Ids):
    motivo: str = Field(min_length=3, max_length=300)
