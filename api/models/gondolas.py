"""Gôndolas (176): os locais de exposição, o planograma, a reposição e o fim do dia."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field


class LocalDaGondola(BaseModel):
    exposicao: bool
    id_local_abastece: int | None = None
    # Menor = primeiro (produto em duas gôndolas no mesmo dia baixa desta).
    prioridade: int = Field(default=100, ge=1, le=999)


class ItemDoPlanograma(BaseModel):
    id_produto: int
    tipo: Literal["FIXO", "SEMANA", "PERIODO"]
    # 1 = segunda … 7 = domingo (só na camada SEMANA).
    dias: list[int] | None = Field(default=None, max_length=7)
    data_de: date | None = None
    data_ate: date | None = None
    quantidade_alvo: float = Field(gt=0, le=1_000_000)
    ponto_reposicao: float | None = Field(default=None, ge=0, le=1_000_000)


class LinhaDeReposicao(BaseModel):
    id_local: int
    id_produto: int
    id_local_origem: int
    quantidade: float = Field(ge=0, le=1_000_000)


class Reposicao(BaseModel):
    data: date
    chave: str = Field(min_length=16, max_length=60, pattern=r"^[A-Za-z0-9-]+$")
    itens: list[LinhaDeReposicao] = Field(min_length=1, max_length=500)


class LinhaDeProducao(BaseModel):
    id_produto: int
    quantidade: float = Field(gt=0, le=1_000_000)
    id_local: int | None = None


class ProduzirParaGondola(BaseModel):
    data: date
    itens: list[LinhaDeProducao] = Field(min_length=1, max_length=500)


class LinhaDoFimDoDia(BaseModel):
    id_local: int
    id_produto: int
    acao: Literal["FICA", "VOLTA", "SAI"]
    quantidade: float | None = Field(default=None, ge=0, le=1_000_000)
    # Para onde volta, quando não é o abastecimento da gôndola.
    id_local_destino: int | None = None


class FimDoDia(BaseModel):
    data: date
    chave: str = Field(min_length=16, max_length=60, pattern=r"^[A-Za-z0-9-]+$")
    itens: list[LinhaDoFimDoDia] = Field(min_length=1, max_length=500)


class LinhaDaConferencia(BaseModel):
    id_produto: int
    # Nulo = não conferi este (não mexe).
    contado: float | None = Field(default=None, ge=0, le=1_000_000)


class ConferenciaDaGondola(BaseModel):
    data: date
    chave: str = Field(min_length=16, max_length=60, pattern=r"^[A-Za-z0-9-]+$")
    itens: list[LinhaDaConferencia] = Field(min_length=1, max_length=500)
