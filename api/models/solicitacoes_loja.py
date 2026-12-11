"""Solicitação entre lojas por item (209)."""

from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

Urgencia = Literal["HOJE", "SEMANA", "PODE_ESPERAR"]


class ItemPedir(BaseModel):
    """🔑 `chave` é criada pela tela e repetida se o envio for tentado de novo (toque duplo não duplica)."""
    id_produto: int
    quantidade: Decimal = Field(gt=0)
    urgencia: Urgencia = "SEMANA"
    observacao: str | None = Field(None, max_length=300)
    id_unidade_fornecedora: int | None = None
    somar_em: int | None = None
    chave: UUID | None = None


class ItemCorrigir(BaseModel):
    quantidade: Decimal | None = Field(None, gt=0)
    urgencia: Urgencia | None = None
    observacao: str | None = Field(None, max_length=300)


class Ids(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=300)


class Cancelamento(Ids):
    motivo: str | None = Field(None, max_length=300)


class ItemDaRemessa(BaseModel):
    id: int
    quantidade: Decimal = Field(gt=0)
    id_local_origem: int
    # Quantidade menor que a pedida: o restante vai para a ordem de compra (destino 3) ou fica solicitado.
    restante: Literal["COMPRAR", "PENDENTE"] = "COMPRAR"


class GerarRemessa(BaseModel):
    itens: list[ItemDaRemessa] = Field(min_length=1, max_length=300)
    data_envio: date | None = None
    observacao: str | None = Field(None, max_length=300)
    # Juntar numa remessa PROGRAMADA que já existe (mesma loja de destino).
    id_remessa: int | None = None


class DataEnvio(BaseModel):
    data_envio: date | None = None
