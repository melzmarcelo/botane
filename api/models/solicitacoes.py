"""Solicitação entre lojas — a filial pede, a matriz atende (migração 178)."""

from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field

# ⚠️ Decimal e não float: quantidade é `numeric` (regra 2 do CLAUDE.md).
Quantidade = Field(gt=0, max_digits=18, decimal_places=4)


class ItemSolicitado(BaseModel):
    id_produto: int
    quantidade: Decimal = Quantidade
    observacao: str | None = Field(default=None, max_length=240)


class SolicitacaoCreate(BaseModel):
    """🔑 `chave` é criada pela tela e repetida se o envio for tentado de novo."""

    chave: UUID
    id_local_destino: int
    # Sem ela, a matriz.
    id_unidade_fornecedora: int | None = None
    itens: list[ItemSolicitado] = Field(min_length=1, max_length=200)
    observacao: str | None = Field(default=None, max_length=500)


class ItemAtendido(BaseModel):
    id_produto: int
    id_local_origem: int
    quantidade: Decimal = Quantidade


class Atendimento(BaseModel):
    """O que vai na remessa. O que foi pedido e não está aqui (ou foi a menos) vira a solicitação das pendências."""

    chave: UUID
    itens: list[ItemAtendido] = Field(min_length=1, max_length=200)
    observacao: str | None = Field(default=None, max_length=500)
