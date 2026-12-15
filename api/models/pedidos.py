"""Modelos dos pedidos pelo catálogo do site (migração 101)."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

Modo = Literal["RETIRADA", "ENTREGA"]
Pagamento = Literal["RETIRADA", "ENTREGA", "WHATSAPP", "PIX"]


class ConfigPedidos(BaseModel):
    """O cartão "Pedidos pelo site" de um catálogo do tipo Produtos."""
    aceita: bool = False
    retirada: bool = True
    entrega: bool = False
    taxa_entrega: float = Field(default=0, ge=0, le=9999)
    pedido_minimo: float = Field(default=0, ge=0, le=99999)
    antecedencia_min: int = Field(default=30, ge=0, le=10080)
    antecedencia_max_dias: int = Field(default=7, ge=0, le=60)
    pagamentos: list[Pagamento] = Field(default_factory=lambda: ["RETIRADA"])
    texto_pagamento: str | None = Field(default=None, max_length=500)
    # 🔑 188: em que modos o "Pix pelo app" vale (retirada e/ou entrega).
    pix_modos: list[Modo] = Field(default_factory=list)
    # 🔑 198: a taxa pela tabela do produto de entrega (cidade e bairro, por loja); nulo = a taxa fixa acima.
    id_produto_entrega: int | None = None
    # 🔑 198: entrega grátis a partir deste subtotal; nulo = nunca.
    entrega_gratis_acima: float | None = Field(default=None, ge=0, le=99999)

    @model_validator(mode="after")
    def _coerente(self):
        if self.aceita and not (self.retirada or self.entrega):
            raise ValueError("Marque retirada, entrega ou os dois.")
        if self.aceita and not self.pagamentos:
            raise ValueError("Marque ao menos uma forma de pagamento.")
        self.pagamentos = sorted(set(self.pagamentos))
        return self


class ItemDoCarrinho(BaseModel):
    # O ITEM do catálogo (catalogo_itens.id) — o produto e o preço o servidor descobre.
    id_item: int
    quantidade: float = Field(gt=0, le=999)
    observacao: str | None = Field(default=None, max_length=200)
    # 🔑 142: a OPÇÃO escolhida no item de escolha (o id dela, não o do produto), e os adicionais (id repetido = a mesma
    # opção mais de uma vez, nos grupos que deixam). A regra é a mesma da mesa.
    escolha: int | None = None
    adicionais: list[int] = Field(default_factory=list, max_length=60)


class EnderecoDoSite(BaseModel):
    """🔑 198: um endereço digitado no app. Com CEP, rua/bairro/cidade vêm da consulta do SERVIDOR (o que vier aqui
    nesses campos só vale quando o CEP não traz — o CEP geral de uma cidade pequena, por exemplo)."""
    cep: str | None = Field(default=None, max_length=12)
    numero: str = Field(min_length=1, max_length=20)
    complemento: str | None = Field(default=None, max_length=80)
    referencia: str | None = Field(default=None, max_length=150)
    apelido: str | None = Field(default=None, max_length=40)
    logradouro: str | None = Field(default=None, max_length=150)
    id_cidade: int | None = None
    id_bairro: int | None = None
    bairro: str | None = Field(default=None, max_length=100)
    # Guardar na lista do cliente para os próximos pedidos (padrão: sim).
    salvar: bool = True


class PedidoDoSite(BaseModel):
    """O carrinho enviado. ⚠️ Nenhum preço vem daqui: quem calcula é o servidor."""
    telefone: str = Field(max_length=30)
    nome: str | None = Field(default=None, max_length=120)
    chave: str = Field(min_length=8, max_length=60)
    modo: Modo
    endereco: str | None = Field(default=None, max_length=300)
    # 🔑 198: com a taxa por cidade/bairro, o endereço é um dos guardados OU um novo (em campos).
    id_endereco: int | None = None
    endereco_novo: EnderecoDoSite | None = None
    # Nulo = "o quanto antes" (agora + antecedência mínima).
    para_quando: datetime | None = None
    forma_pagamento: Pagamento
    observacao: str | None = Field(default=None, max_length=500)
    itens: list[ItemDoCarrinho] = Field(min_length=1, max_length=60)

    @field_validator("endereco", "observacao", "nome")
    @classmethod
    def _limpo(cls, v):
        return (v or "").strip() or None


class PedidoDeTeste(BaseModel):
    """O carrinho da PRÉ-VISUALIZAÇÃO (30/10/2026): o servidor confere e não grava."""
    itens: list[ItemDoCarrinho] = Field(min_length=1, max_length=60)
    modo: Modo | None = None
    # 198: a taxa da prévia pela cidade/bairro escolhidos (sem eles, o padrão da primeira cidade).
    id_cidade: int | None = None
    id_bairro: int | None = None


class PedidoDoCliente(BaseModel):
    """ "Meus pedidos" e o cancelar pelo site: telefone (e nome, se vier) no corpo."""
    telefone: str = Field(max_length=30)
    nome: str | None = Field(default=None, max_length=120)


class EnderecoNovoDoCliente(BaseModel):
    """🔑 198: guardar um endereço na lista do cliente (pelo app, com o telefone, como o resto do site)."""
    telefone: str = Field(max_length=30)
    nome: str | None = Field(default=None, max_length=120)
    endereco: EnderecoDoSite


class ConsultaDeCep(BaseModel):
    cep: str = Field(max_length=12)


class CidadeDaTabela(BaseModel):
    id_cidade: int
    valor: float = Field(ge=0, le=9999)
    bairros: list["BairroDaTabela"] = Field(default_factory=list, max_length=300)


class BairroDaTabela(BaseModel):
    # O bairro da lista (id) OU um nome novo (vira bairro da cidade, origem CASA).
    id_bairro: int | None = None
    nome: str | None = Field(default=None, max_length=100)
    valor: float = Field(ge=0, le=9999)

    @model_validator(mode="after")
    def _um_dos_dois(self):
        if not self.id_bairro and not (self.nome or "").strip():
            raise ValueError("Diga o bairro.")
        return self


class TabelaDeEntrega(BaseModel):
    """🔑 198: a tabela do produto de taxa de entrega na LOJA do seletor: cidades atendidas, padrão e bairros."""
    cidades: list[CidadeDaTabela] = Field(default_factory=list, max_length=60)


CidadeDaTabela.model_rebuild()


class ValorDaCidade(BaseModel):
    """🔑 Por partes (conector e tela): o valor padrão de UMA cidade na tabela da loja."""
    valor: float = Field(ge=0, le=9999)


class BairrosEmGrupo(BaseModel):
    """🔑 O MESMO valor para vários bairros da cidade de uma vez (pedido do dono, 07/12/2026)."""
    valor: float = Field(ge=0, le=9999)
    id_bairros: list[int] = Field(default_factory=list, max_length=500)
    # Nomes que não estão na lista oficial (viram bairro da cidade, origem CASA).
    nomes: list[str] = Field(default_factory=list, max_length=50)


class BairrosParaTirar(BaseModel):
    id_bairros: list[int] = Field(min_length=1, max_length=500)


class ItemTrocado(BaseModel):
    """Na confirmação, a casa manda a lista como ficou: o id do item do CATÁLOGO para item
    novo, ou o do produto que já estava no pedido."""
    id_produto: int | None = None
    id_item_catalogo: int | None = None
    quantidade: float = Field(gt=0, le=999)
    observacao: str | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def _um_dos_dois(self):
        if not (self.id_produto or self.id_item_catalogo):
            raise ValueError("Diga o produto do item.")
        return self


class Confirmacao(BaseModel):
    # Vazio = confirma como o cliente pediu.
    itens: list[ItemTrocado] | None = Field(default=None, max_length=60)
    observacao: str | None = Field(default=None, max_length=300)


class Motivo(BaseModel):
    motivo: str = Field(min_length=3, max_length=300)


class NovaData(BaseModel):
    """🔑 (15/12/2026, dono) A data de entrega/retirada trocada no pedido. Obrigatória: pedido sem data não existe."""
    para_quando: datetime


class LancadoNoPdv(BaseModel):
    cupom: str | None = Field(default=None, max_length=40)


class PagamentoFeito(BaseModel):
    como: Literal["DINHEIRO", "CARTAO", "PIX", "OUTRO"]


# 🔑 217: o pagamento do pedido pelos títulos do contas a receber.
FormaRecebida = Literal["PIX", "CARTAO", "DINHEIRO", "TRANSFERENCIA", "LINK", "BOLETO", "OUTRO"]


class RecebimentoDoPedido(BaseModel):
    forma: FormaRecebida
    # Vazio = o próximo em aberto (o sinal antes do restante).
    id_titulo: int | None = None
    data: date | None = None
    observacao: str | None = Field(default=None, max_length=300)


class Saida(BaseModel):
    """219: o pedido de entrega saiu da loja — quem leva (opcional)."""
    entregador: str | None = Field(default=None, max_length=80)


class Entrega(BaseModel):
    # Com saldo em aberto, a forma dá a baixa e entrega no mesmo gesto.
    forma: FormaRecebida | None = None
    data: date | None = None


class CreditoDevolvido(BaseModel):
    """220: baixa do crédito do cliente (a casa devolveu o dinheiro, ou corrige um engano)."""
    telefone: str = Field(min_length=10, max_length=30)
    # ⚠️ Decimal: é dinheiro (regra 2).
    valor: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    motivo: str = Field(min_length=3, max_length=300)
