"""Modelos dos vales (Portal de Clientes) — o cadastro (170) e a emissão (171)."""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator, model_validator


def _limpo(v):
    """Espaços de sobra fora; só espaços vira vazio (e vazio opcional vira nulo, na classe)."""
    return " ".join(v.split()) if isinstance(v, str) else v


# 🔑 03/12/2026 (pedido do dono): EMISSAO = a data em que o pagamento foi aprovado; TEXTO1…TEXTO9 = textos livres
# (o "Usar até:" que saiu da validade, por exemplo, vira um texto posicionado onde a arte quiser).
TEXTOS_LIVRES = tuple(f"TEXTO{n}" for n in range(1, 10))
CampoDoVale = Literal["VALOR", "CODIGO", "VALIDADE", "EMISSAO", "NOME", "PARA",
                      "TEXTO1", "TEXTO2", "TEXTO3", "TEXTO4", "TEXTO5", "TEXTO6", "TEXTO7", "TEXTO8", "TEXTO9"]


class CampoNaArte(BaseModel):
    """Onde uma variável aparece na arte. ⚠️ Tudo em % da imagem, nunca em pixel."""
    campo: CampoDoVale
    # Só nos TEXTO1…TEXTO9: o que sai escrito, igual em todo vale do modelo.
    texto: str | None = Field(default=None, max_length=120)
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
        if self.campo in TEXTOS_LIVRES:
            self.texto = " ".join((self.texto or "").split()) or None
            if not self.texto:
                raise ValueError("Escreva o texto livre (ou tire-o da arte).")
        else:
            self.texto = None
        return self


class ValeModeloGravar(BaseModel):
    nome: str = Field(min_length=2, max_length=120)
    vigencia_de: date
    vigencia_ate: date | None = None
    ativo: bool = True
    largura_mm: Decimal = Field(default=Decimal("148"), ge=40, le=400, decimal_places=2)
    campos: list[CampoNaArte] = Field(default_factory=list, max_length=15)
    # 🔑 183: a máscara do código (X = letra ou número, 9 = número; o resto sai como está), de 6 a 20 sorteados.
    codigo_mascara: str = Field(default="XXXX-XXXX-XXXX", min_length=6, max_length=40)
    # 171: os valores que se pode emitir, e quantos meses cada vale dura.
    valores: list[Annotated[Decimal, Field(gt=0, le=100000, decimal_places=2)]] = Field(
        default_factory=list, max_length=12)
    validade_meses: int = Field(default=6, ge=1, le=60)
    # 173: aparece para venda no site (com a venda pelo site ligada na loja).
    no_site: bool = False
    # 177: desconto para todos os valores (pedido do dono: "100 reais, mas pague 90,00, ou percentual").
    desconto_tipo: Literal["PERCENTUAL", "VALOR"] | None = None
    desconto: Decimal | None = Field(default=None, gt=0, le=100000, decimal_places=2)

    @field_validator("valores")
    @classmethod
    def _valores(cls, v):
        if len(v) != len(set(v)):
            raise ValueError("Há valores repetidos na lista.")
        return sorted(v)

    @field_validator("nome", mode="before")
    @classmethod
    def _nome(cls, v):
        return " ".join(v.split()) if isinstance(v, str) else v

    @field_validator("codigo_mascara", mode="before")
    @classmethod
    def _mascara(cls, v):
        if not isinstance(v, str):
            return v
        m = v.strip().upper()
        import re
        if not re.fullmatch(r"[A-Z0-9 .\-/]+", m):
            raise ValueError("A máscara do código usa X (letra ou número), 9 (número), letras fixas, traço, "
                             "ponto, barra e espaço.")
        sorteados = sum(1 for ch in m if ch in "X9")
        if not 6 <= sorteados <= 20:
            raise ValueError(f"A máscara tem {sorteados} posições sorteadas (X ou 9): use de 6 a 20.")
        return m

    @model_validator(mode="after")
    def _coerente(self):
        if self.vigencia_ate and self.vigencia_ate < self.vigencia_de:
            raise ValueError("O fim da vigência não pode ser antes do início.")
        nomes = [c.campo for c in self.campos]
        if len(nomes) != len(set(nomes)):
            raise ValueError("Cada informação aparece uma vez só na arte.")
        return self


class ValeEmitir(BaseModel):
    """O pedido do vale. ⚠️ `chave` é uma por janela aberta: o toque duplo não cria outro."""
    id_modelo: int
    valor: Decimal = Field(gt=0, le=100000, decimal_places=2)
    # 173: opcional (pedido do dono, 02/12/2026); no balcão, nem sempre se pergunta.
    presenteia: str | None = Field(default=None, max_length=80)
    recebe: str | None = Field(default=None, max_length=80)
    # 173: o WhatsApp do cliente, opcional (venda pelo WhatsApp; o envio pode ser depois).
    telefone: str | None = Field(default=None, max_length=30)
    # 🔑 199 (08/12/2026): o cartão que o cliente quer — FISICO (a casa imprime) ou ONLINE (WhatsApp).
    cartao: Literal["FISICO", "ONLINE"] | None = None
    chave: str = Field(min_length=16, max_length=60, pattern=r"^[A-Za-z0-9-]+$")

    @field_validator("presenteia", "recebe", "telefone", mode="before")
    @classmethod
    def _nomes(cls, v):
        return _limpo(v) or None


class ValeConfirmar(BaseModel):
    # 173: PDV = vendido no PDV como o produto VALE-PRESENTE (o balcão).
    forma_pagamento: Literal["PIX", "DINHEIRO", "CREDITO", "DEBITO", "PDV"]
    # Nulo = pagou o valor do vale. Menor, na promoção; maior, nunca.
    valor_pago: Decimal | None = Field(default=None, gt=0, le=100000, decimal_places=2)
    # O número do cupom do PDV, opcional. Só vale com a forma PDV; nas outras, some.
    cupom: str | None = Field(default=None, max_length=30)

    @field_validator("cupom", mode="before")
    @classmethod
    def _cupom(cls, v):
        return _limpo(v) or None

    @model_validator(mode="after")
    def _cupom_so_no_pdv(self):
        if self.forma_pagamento != "PDV":
            self.cupom = None
        return self


class ValeEnviado(BaseModel):
    """O vale compartilhado pelo WhatsApp do celular da loja. O telefone, se veio, fica no vale."""
    telefone: str | None = Field(default=None, max_length=30)

    @field_validator("telefone", mode="before")
    @classmethod
    def _telefone(cls, v):
        return _limpo(v) or None


class CartoesImprimir(BaseModel):
    """Cartões para preencher à mão: sem código, sem data, sem nomes.

    🔑 Pedido do dono (02/12/2026): o caixa imprime vários do modelo e escreve depois o valor e o
    código de cada vale emitido. Com `valor`, o valor já sai impresso (da lista do modelo).
    """
    quantidade: int = Field(default=10, ge=1, le=100)
    valor: Decimal | None = Field(default=None, gt=0, le=100000, decimal_places=2)
    # CARTAO: um por página, no tamanho do cadastro. A4: quantos couberem na folha, com a linha de corte.
    folha: Literal["CARTAO", "A4"] = "CARTAO"
    # Uma linha fina onde cada informação vai ser escrita.
    linhas: bool = True


class ValeCancelar(BaseModel):
    motivo: str = Field(min_length=3, max_length=300)

    _m = field_validator("motivo", mode="before")(_limpo)


TipoDeChavePix = Literal["CPF", "CNPJ", "TELEFONE", "EMAIL", "ALEATORIA"]


class ValeSiteConfig(BaseModel):
    """A venda pelo site, por loja (173): liga/desliga e o recado ao cliente.

    🔑 189: a chave Pix saiu daqui e foi para o cadastro da loja (`UnidadeCreate.pix_*`). Um corpo antigo que ainda
    mande `chave_pix` & cia. não quebra: o Pydantic ignora o campo a mais.
    """
    ligado: bool = False
    instrucoes: str | None = Field(default=None, max_length=500)

    @field_validator("instrucoes", mode="before")
    @classmethod
    def _textos(cls, v):
        return _limpo(v) or None


class ValeDoSite(BaseModel):
    """O vale que o cliente monta no site. ⚠️ Telefone no CORPO (dado pessoal fora da URL).

    `chave`: uma por montagem, como no carrinho; o toque duplo devolve a mesma compra.
    """
    telefone: str = Field(max_length=30)
    nome: str | None = Field(default=None, min_length=2, max_length=120)
    id_modelo: int
    valor: Decimal = Field(gt=0, le=100000, decimal_places=2)
    presenteia: str | None = Field(default=None, max_length=80)
    recebe: str | None = Field(default=None, max_length=80)
    # 🔑 199 (08/12/2026): o cartão que o cliente quer — FISICO (a casa imprime) ou ONLINE (WhatsApp).
    cartao: Literal["FISICO", "ONLINE"] | None = None
    chave: str = Field(min_length=16, max_length=60, pattern=r"^[A-Za-z0-9-]+$")

    @field_validator("presenteia", "recebe", mode="before")
    @classmethod
    def _nomes(cls, v):
        return _limpo(v) or None


class ClienteDosVales(BaseModel):
    """ "Meus vales" no site: telefone (e nome, se vier) no corpo."""
    telefone: str = Field(max_length=30)
    nome: str | None = Field(default=None, max_length=120)


class ValeConsultar(BaseModel):
    """O código que o cliente apresentou. ⚠️ No CORPO: código vale dinheiro e não vai para a URL (log)."""
    codigo: str = Field(max_length=40)


class ValeBaixar(BaseModel):
    """A baixa do que foi usado no caixa (173). O cupom do PDV é OPCIONAL desde a 214 (14/12/2026, pedido do dono:
    "no usar o vale, o número do cupom tornar opcional") — quando vem, é a referência para conferir com o PDV."""
    valor: Decimal = Field(gt=0, le=100000, decimal_places=2)
    cupom: str | None = Field(default=None, max_length=30)
    chave: str = Field(min_length=16, max_length=60, pattern=r"^[A-Za-z0-9-]+$")

    @field_validator("cupom", mode="before")
    @classmethod
    def _cupom(cls, v):
        return _limpo(v) or None


class ValeAntigo(BaseModel):
    """O vale vendido ANTES do sistema (177), com o código que o cliente já tem.

    🔑 Pedido do dono (02/12/2026): "opção para cadastrar os códigos já gerados anteriormente". Nasce pago.
    `usado` é quanto já foi gasto antes do cadastro (vira uma baixa "antes do sistema", e o saldo fecha).
    """
    id_modelo: int
    codigo: str = Field(min_length=4, max_length=40)
    valor: Decimal = Field(gt=0, le=100000, decimal_places=2)
    valor_pago: Decimal | None = Field(default=None, gt=0, le=100000, decimal_places=2)
    usado: Decimal | None = Field(default=None, ge=0, le=100000, decimal_places=2)
    vendido_em: date
    validade: date
    presenteia: str | None = Field(default=None, max_length=80)
    recebe: str | None = Field(default=None, max_length=80)
    telefone: str | None = Field(default=None, max_length=30)
    observacao: str | None = Field(default=None, max_length=300)
    chave: str = Field(min_length=16, max_length=60, pattern=r"^[A-Za-z0-9-]+$")

    @field_validator("presenteia", "recebe", "telefone", "observacao", mode="before")
    @classmethod
    def _textos(cls, v):
        return _limpo(v) or None

    @model_validator(mode="after")
    def _coerente(self):
        if self.valor_pago is not None and self.valor_pago > self.valor:
            raise ValueError("O valor pago não pode ser maior que o valor do vale.")
        if self.usado is not None and self.usado > self.valor:
            raise ValueError("O já usado não pode ser maior que o valor do vale.")
        if self.validade < self.vendido_em:
            raise ValueError("O vencimento não pode ser antes da venda.")
        return self


class ValeEstornar(BaseModel):
    motivo: str = Field(min_length=3, max_length=300)

    _m = field_validator("motivo", mode="before")(_limpo)


class ValeNovaValidade(BaseModel):
    """O ajuste do vencimento (173): a nova data e o porquê."""
    validade: date
    motivo: str = Field(min_length=3, max_length=300)

    _m = field_validator("motivo", mode="before")(_limpo)
