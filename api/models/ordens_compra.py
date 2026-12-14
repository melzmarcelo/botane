"""Ordem de compra — o que entra pelas rotas de `routers/ordens_compra.py`."""

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, model_validator

# ⚠️ Decimal e não float: quantidade é `numeric` (regra 2 do CLAUDE.md).
Quantidade = Field(gt=0, max_digits=18, decimal_places=4)

# Para quando o item precisa chegar (migração 159).
Urgencia = Literal["PODE_ESPERAR", "SEMANA", "HOJE"]


class OrdemItemCreate(BaseModel):
    """Um item pedido: do cadastro OU em texto livre, nunca os dois."""

    id_produto: int | None = None
    descricao_livre: str | None = Field(default=None, max_length=160)
    quantidade: Decimal = Quantidade
    um: str = Field(min_length=1, max_length=6)
    observacao: str | None = Field(default=None, max_length=300)
    urgencia: Urgencia = "SEMANA"
    # Já havia um pedido aberto do mesmo item e a pessoa escolheu somar nele.
    somar_em: int | None = None

    @model_validator(mode="after")
    def _um_ou_outro(self) -> "OrdemItemCreate":
        livre = (self.descricao_livre or "").strip()
        if bool(self.id_produto) == bool(livre):
            raise ValueError("Escolha um produto do cadastro ou escreva o item, um dos dois.")
        return self


class OrdemApelido(BaseModel):
    """Como a pessoa escreveu e o produto que ela confirmou ou corrigiu na conferência (202)."""
    termo: str = Field(min_length=1, max_length=80)
    id_produto: int


class OrdemLoteRequest(BaseModel):
    """As sugestões marcadas, ou as linhas conferidas da lista, de uma vez."""

    itens: list[OrdemItemCreate] = Field(min_length=1, max_length=200)
    # De onde veio o lote: só muda a auditoria.
    origem: Literal["sugestao", "lista"] = "sugestao"
    # Só a lista manda: o que a pessoa confirmou ou corrigiu vira apelido dela.
    apelidos: list[OrdemApelido] = Field(default_factory=list, max_length=200)


class OrdemInterpretar(BaseModel):
    """O texto da lista, como a pessoa escreveu ou colou do WhatsApp."""
    texto: str = Field(min_length=1, max_length=20000)
    usar_ia: bool = True


class OrdemItemUpdate(BaseModel):
    quantidade: Decimal = Quantidade
    um: str = Field(min_length=1, max_length=6)
    observacao: str | None = Field(default=None, max_length=300)
    # Nula = não mexi: quem chamava antes da migração 159 não perde a urgência ao corrigir.
    urgencia: Urgencia | None = None
    # 🔑 216 (14/12/2026, dono): trocar o ITEM e o FORNECEDOR. Só valem se vierem no corpo (ausente = não mexi);
    # `id_fornecedor: null` enviado = tirar o fornecedor escolhido (volta o principal do produto).
    id_produto: int | None = None
    id_fornecedor: int | None = None
    # Obrigatório quando o produto ou o fornecedor mudam; nas demais correções, se vier, fica registrado também.
    motivo: str | None = Field(default=None, max_length=300)


class OrdemVincular(BaseModel):
    """O item em texto livre passa a ser um produto do cadastro (175). A unidade só se a de hoje não servir."""
    id_produto: int
    um: str | None = Field(default=None, max_length=6)


class OrdemCompraLinha(BaseModel):
    id: int
    # Vazia = comprou tudo o que foi pedido.
    quantidade: Decimal | None = Field(default=None, gt=0, max_digits=18, decimal_places=4)


class OrdemComprarRequest(BaseModel):
    itens: list[OrdemCompraLinha] = Field(min_length=1, max_length=200)
    id_fornecedor: int | None = None


class OrdemVoltarRequest(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=200)


class OrdemAprovarRequest(BaseModel):
    """Os pedidos aguardando que quem aprova marcou (migração 165)."""

    ids: list[int] = Field(min_length=1, max_length=200)


class OrdemRecusarRequest(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=200)
    # 🔑 10/12/2026, pedido do dono: o motivo é ESCOLHIDO entre os pré-listados (`MOTIVOS_RECUSA`), obrigatório.
    # Sem código e com texto (página antiga em cache) vale como "Outro".
    motivo_codigo: str | None = Field(default=None, max_length=20)
    # O complemento (obrigatório só em "Outro"). É o que quem pediu lê na aba Recusados, junto do motivo.
    motivo: str | None = Field(default=None, max_length=300)
