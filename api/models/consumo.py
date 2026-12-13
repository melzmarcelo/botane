"""Modelos das contas a receber do consumo (lotes de cobrança)."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, model_validator

FormaPagamento = Literal["PIX", "DINHEIRO", "CARTAO", "TRANSFERENCIA", "FOLHA", "PERMUTA",
                         "OUTRO"]


class LotesGerar(BaseModel):
    """Gerar lotes: um por pessoa, com o que está em aberto até `ate`.

    ⚠️ Sem `ids_pessoa`, são todas as pessoas com algo em aberto no recorte.
    `ids_venda` escolhe documentos a dedo e só vale com UMA pessoa.
    """

    ate: date
    de: date | None = None
    ids_pessoa: list[int] | None = Field(default=None, max_length=500)
    ids_venda: list[int] | None = Field(default=None, max_length=2000)
    observacao: str | None = Field(default=None, max_length=500)
    # 🔑 212 (13/12/2026): a forma combinada já na geração; com Pix, a chave (começa com a do
    # cadastro da pessoa e pode ser trocada). Fora do Pix, a chave é descartada.
    forma_prevista: FormaPagamento | None = None
    chave_pix: str | None = Field(default=None, max_length=140)

    @model_validator(mode="after")
    def _chave_so_no_pix(self):
        chave = (self.chave_pix or "").strip()
        self.chave_pix = chave if self.forma_prevista == "PIX" and chave else None
        return self


class LoteReceber(BaseModel):
    """A baixa do lote inteiro (decisão do dono: não há baixa parcial)."""

    recebido_em: date
    forma_pagamento: FormaPagamento
    observacao: str | None = Field(default=None, max_length=500)
