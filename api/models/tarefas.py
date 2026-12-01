"""Tarefas da equipe — o que entra por `routers/tarefas.py` (migração 172)."""

from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from models.ordens_compra import OrdemItemCreate

# ⚠️ Decimal e não float: quantidade é `numeric` (regra 2 do CLAUDE.md).
Quantidade = Field(gt=0, max_digits=18, decimal_places=4)


class Envio(BaseModel):
    """🔑 `chave` é criada pela tela e repetida se o envio for tentado de novo."""

    chave: UUID


class TarefaProduzir(Envio):
    id_produto: int
    quantidade: Decimal = Quantidade
    medida: Literal["PORCOES", "RECEITAS", "RENDIMENTO"] = "RECEITAS"
    id_modo: int | None = None
    id_local: int | None = None
    # A linha da agenda que esta produção cumpre.
    id_agenda: int | None = None
    observacao: str | None = Field(default=None, max_length=240)


class ItemTransferir(BaseModel):
    id_produto: int
    id_local_origem: int
    quantidade: Decimal = Quantidade


class TarefaTransferir(Envio):
    id_local_destino: int
    itens: list[ItemTransferir] = Field(min_length=1, max_length=60)
    observacao: str | None = Field(default=None, max_length=240)


class TarefaPerda(Envio):
    id_produto: int
    # 🔴 Obrigatório: o local da perda nunca é adivinhado.
    id_local: int
    quantidade: Decimal = Quantidade
    id_motivo_perda: int
    # A regra de 20/10/2026 vale aqui também: a perda diz o que aconteceu.
    observacao: str = Field(min_length=1, max_length=240)


class TarefaPedir(Envio):
    itens: list[OrdemItemCreate] = Field(min_length=1, max_length=60)
