"""Orçamentos e o pedido digitado pela casa (215)."""
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

Condicao = Literal["TUDO_NO_PEDIDO", "SINAL", "NA_ENTREGA", "FATURADO"]
Meio = Literal["PIX", "CARTAO", "DINHEIRO", "TRANSFERENCIA", "LINK", "BOLETO", "OUTRO"]
Canal = Literal["WHATSAPP", "TELEFONE", "EMAIL", "BALCAO", "OUTRO"]


class ItemDaCasa(BaseModel):
    # Sem produto = item LIVRE (decisão 10 do dono): aí nome e preço são obrigatórios.
    id_produto: int | None = None
    nome: str | None = Field(default=None, max_length=160)
    quantidade: Decimal = Field(gt=0, le=100000)
    # Vazio = o preço vigente da loja (do servidor). Preenchido = o combinado com o cliente.
    preco_unitario: Decimal | None = Field(default=None, ge=0, le=1000000)
    observacao: str | None = Field(default=None, max_length=200)


class Valores(BaseModel):
    itens: list[ItemDaCasa] = Field(min_length=1, max_length=80)
    taxa_entrega: Decimal = Field(default=Decimal(0), ge=0, le=100000)
    desconto: Decimal = Field(default=Decimal(0), ge=0, le=1000000)
    # 🔑 221: a montagem do espaço (não entra em desconto) e a caixinha do desconto por quantidade da loja.
    taxa_montagem: Decimal = Field(default=Decimal(0), ge=0, le=100000)
    aplicar_desconto_quantidade: bool = True
    condicao_pagamento: Condicao = "TUDO_NO_PEDIDO"
    sinal_valor: Decimal | None = Field(default=None, gt=0)
    meio_pagamento: Meio | None = None
    # 222: o "Outro" com uma descrição opcional.
    meio_pagamento_descricao: str | None = Field(default=None, max_length=80)
    faturado_vencimento: date | None = None
    observacao: str | None = Field(default=None, max_length=1000)


class VersaoDoOrcamento(Valores):
    # 🔑 Decisão 8 do dono: validade configurável e NÃO obrigatória.
    validade: date | None = None
    # O que mudou em relação à versão anterior.
    nota: str | None = Field(default=None, max_length=300)


class Cliente(BaseModel):
    id_cliente: int | None = None
    nome: str = Field(min_length=1, max_length=120)
    telefone: str | None = Field(default=None, max_length=30)
    canal: Canal = "WHATSAPP"
    modo: Literal["RETIRADA", "ENTREGA"] = "RETIRADA"
    endereco: str | None = Field(default=None, max_length=300)


class OrcamentoNovo(Cliente):
    chave: str = Field(min_length=8, max_length=60)
    ocasiao: str | None = Field(default=None, max_length=160)
    # A data PRETENDIDA: no orçamento pode ficar em aberto; para aprovar, não.
    para_quando: datetime | None = None
    versao: VersaoDoOrcamento


class OrcamentoAlterado(Cliente):
    ocasiao: str | None = Field(default=None, max_length=160)
    para_quando: datetime | None = None
    versao: VersaoDoOrcamento


class Aprovacao(BaseModel):
    observacao: str | None = Field(default=None, max_length=300)
    # 🔑 217: o sinal (ou o tudo-no-pedido) já foi recebido — dá baixa no título ao virar pedido.
    recebido_agora: bool = False
    # A forma do que já foi recebido (vazio = a prevista na versão).
    forma: Meio | None = None
    # 🔑 (15/12/2026, dono) A data de entrega, vista e trocável na aprovação (vazio = a do orçamento; nunca sem data).
    para_quando: datetime | None = None


class Recusa(BaseModel):
    motivo: str = Field(min_length=3, max_length=300)


class PedidoDigitado(Cliente, Valores):
    chave: str = Field(min_length=8, max_length=60)
    para_quando: datetime
    # 🔑 217: o sinal (ou o tudo-no-pedido) já foi recebido — o título nasce baixado, com a forma escolhida.
    recebido_agora: bool = False


class PreviaDeTotais(BaseModel):
    """221: o que a tela manda para ver os totais antes de salvar (o mesmo cálculo de quem grava)."""
    itens: list[ItemDaCasa] = Field(min_length=1, max_length=80)
    taxa_entrega: Decimal = Field(default=Decimal(0), ge=0, le=100000)
    taxa_montagem: Decimal = Field(default=Decimal(0), ge=0, le=100000)
    desconto: Decimal = Field(default=Decimal(0), ge=0, le=1000000)
    aplicar_desconto_quantidade: bool = True


class RegraDescontoQuantidade(BaseModel):
    """221: a regra da loja — acima de `a_partir_de` unidades do mesmo produto, `percentual` nas que passam."""
    ativo: bool
    a_partir_de: Decimal = Field(ge=0, le=100000)
    percentual: Decimal = Field(gt=0, le=100)
    categorias_excluidas: list[int] = Field(default_factory=list, max_length=200)
