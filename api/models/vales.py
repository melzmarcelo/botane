"""Modelos dos vales (Portal de Clientes) — parte 1, o cadastro (migração 170)."""

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

CampoDoVale = Literal["VALOR", "CODIGO", "VALIDADE", "NOME", "PARA"]


class CampoNaArte(BaseModel):
    """Onde uma variável aparece na arte. ⚠️ Tudo em % da imagem, nunca em pixel."""
    campo: CampoDoVale
    # O canto de cima, à esquerda, da caixa do texto.
    x: float = Field(ge=0, le=100, allow_inf_nan=False)
    y: float = Field(ge=0, le=100, allow_inf_nan=False)
    # A caixa: o texto se alinha nela e encolhe para caber.
    largura: float = Field(ge=5, le=100, allow_inf_nan=False)
    # A letra, em % da ALTURA da imagem.
    tamanho: float = Field(ge=1, le=40, allow_inf_nan=False)
    cor: str = Field(default="#2F2A22", pattern=r"^#[0-9A-Fa-f]{6}$")
    fonte: Literal["SERIFA", "SEM_SERIFA"] = "SERIFA"
    negrito: bool = False
    alinhamento: Literal["ESQUERDA", "CENTRO", "DIREITA"] = "CENTRO"

    @model_validator(mode="after")
    def _dentro_da_arte(self):
        # ⚠️ A folga cobre o arredondamento de quem arrasta até a borda.
        if self.x + self.largura > 100.05:
            raise ValueError("Uma informação passa da borda da imagem. Mova-a ou diminua a largura.")
        return self


class ValeModeloGravar(BaseModel):
    nome: str = Field(min_length=2, max_length=120)
    vigencia_de: date
    vigencia_ate: date | None = None
    ativo: bool = True
    largura_mm: Decimal = Field(default=Decimal("148"), ge=40, le=400, decimal_places=2)
    campos: list[CampoNaArte] = Field(default_factory=list, max_length=5)

    @field_validator("nome", mode="before")
    @classmethod
    def _nome(cls, v):
        return " ".join(v.split()) if isinstance(v, str) else v

    @model_validator(mode="after")
    def _coerente(self):
        if self.vigencia_ate and self.vigencia_ate < self.vigencia_de:
            raise ValueError("O fim da vigência não pode ser antes do início.")
        nomes = [c.campo for c in self.campos]
        if len(nomes) != len(set(nomes)):
            raise ValueError("Cada informação aparece uma vez só na arte.")
        return self
