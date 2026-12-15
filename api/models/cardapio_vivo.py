"""O que entra e sai do Cardápio Vivo (113). Nada de `body: dict` — regra da casa."""

from datetime import date, time
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

_COR = r"^#[0-9a-fA-F]{6}$"


class ConfigCardapio(BaseModel):
    """O que é da CASA (117): aparência do site inteiro, Hub, esgotado e retenção.

    ⚠️ O catálogo, o modo, a confirmação, o horário do pedido e o garçom saíram daqui: são
    de cada Cardápio Vivo (`VivoCardapio`). Campo antigo que chegar é ignorado.
    """
    esconder_esgotado: bool = False
    cor_principal: str | None = Field(None, pattern=_COR)
    cor_fundo: str | None = Field(None, pattern=_COR)
    fonte: str = "FRAUNCES"
    retencao_meses: int = Field(13, ge=1, le=60)
    # O Hub (114): cada botão se liga à parte; o dado (link, rede) mora no cadastro da loja.
    hub_avaliacao: bool = False
    hub_wifi: bool = False


class VivoCardapio(BaseModel):
    """Um Cardápio Vivo (117): o nome no link, se é o da mesa, e como ele se comporta."""
    # Vazio = sugerido pelo nome do catálogo ("Catering" → "catering").
    slug: str | None = Field(None, max_length=40)
    principal: bool = False
    modo: str = Field("VITRINE", pattern="^(VITRINE|PEDIDO)$")
    exige_confirmacao: bool = True
    pedido_hora_de: time | None = None
    pedido_hora_ate: time | None = None
    chamar_garcom: bool = False
    # 119: na vitrine, False = só consulta, sem a "minha seleção".
    selecao: bool = True
    # 121: quais seções abrem com tela própria no feed.
    aberturas: str = Field("AUTOMATICA", pattern="^(AUTOMATICA|SO_VIDEO|NUNCA)$")

    @model_validator(mode="after")
    def _faixa(self):
        if (self.pedido_hora_de is None) != (self.pedido_hora_ate is None):
            raise ValueError("Informe as duas pontas do horário do pedido, ou nenhuma.")
        return self


class ExcecaoCardapio(BaseModel):
    id_salao: int | None = None
    id_mesa: int | None = None
    # Nulo = herda da loja (ou do salão, para a mesa).
    modo: str | None = Field(None, pattern="^(VITRINE|PEDIDO)$")
    exige_confirmacao: bool | None = None
    pedido_hora_de: time | None = None
    pedido_hora_ate: time | None = None

    @model_validator(mode="after")
    def _faixa(self):
        if (self.pedido_hora_de is None) != (self.pedido_hora_ate is None):
            raise ValueError("Informe as duas pontas do horário do pedido, ou nenhuma.")
        return self


class Evento(BaseModel):
    tipo: str = Field(pattern="^(abriu_cardapio|viu_item|tocou_categoria|abriu_detalhe|"
                              "adicionou|removeu|enviou_pedido|chamou_garcom|pediu_conta|saiu|"
                              # 🔑 Os do complemento (114).
                              "deslizou_frente|deslizou_tras|favoritou|desfavoritou|"
                              "abriu_personalizacao|escolheu_opcao|abriu_hub|clicou_avaliacao|"
                              "clicou_wifi|"
                              # 🔑 Os cartões de conteúdo (120).
                              "viu_cartao|viu_secao|clicou_cartao|"
                              # 🔑 Os anúncios (121).
                              "viu_anuncio|clicou_anuncio)$")
    item: int | None = None
    categoria: int | None = None
    subcategoria: int | None = None
    cartao: int | None = None
    anuncio: int | None = None
    # 125: a variação do texto do anúncio que esta visita viu (nulo = a original).
    variante: int | None = None
    midia: str | None = Field(None, pattern="^(VIDEO|FOTO|NENHUMA)$")
    duracao_ms: int | None = Field(None, ge=0)
    # Há quanto tempo aconteceu, no relógio do navegador — o servidor recua a PRÓPRIA hora.
    idade_ms: int | None = Field(None, ge=0)


class LoteEventos(BaseModel):
    """O que o `sendBeacon` manda. ⚠️ Chega como `text/plain` (ver a rota)."""

    sessao: UUID
    loja: int
    mesa: str | None = Field(None, max_length=24)
    modo: str = Field(pattern="^(VITRINE|PEDIDO)$")
    dispositivo: str = Field("OUTRO", pattern="^(CELULAR|TABLET|DESKTOP|OUTRO)$")
    idioma: str | None = Field(None, pattern="^(pt|en|de)$")
    # De qual Cardápio Vivo (117). Ausente = o principal (o feed de antes da 117).
    catalogo: int | None = None
    # 125: o grupo da visita nos anúncios, como o feed o deu. Nulo = sem anúncio para ver.
    grupo_anuncio: str | None = Field(None, pattern="^(CONTROLE|EXPOSTO)$")
    eventos: list[Evento] = Field(max_length=200)


class MarcasDoItem(BaseModel):
    destaque: bool | None = None
    esgotado: bool | None = None
    # 123: ao marcar esgotado, quando volta. AMANHA = às 4h do próximo dia; MANUAL ou nulo =
    # até alguém tirar (como era).
    esgotado_volta: str | None = Field(None, pattern="^(AMANHA|MANUAL)$")
    # Fase 2 (115). Nulo = não mexe; "" = limpa (volta ao calculado / sem objetivo).
    objetivo: str | None = Field(None, pattern="^(AUMENTAR_VENDA|GIRAR_ESTOQUE|LANCAMENTO|MANTER|)$")
    margem_nivel: str | None = Field(None, pattern="^(ALTA|MEDIA|BAIXA|)$")


class ExibicaoDaSecao(BaseModel):
    """Quando a seção aparece. Tudo nulo = sempre."""

    dias: list[int] | None = Field(None, min_length=1, max_length=7)
    hora_de: time | None = None
    hora_ate: time | None = None
    horario_especial: bool = False

    @model_validator(mode="after")
    def _coerente(self):
        if self.dias is not None:
            if any(d < 1 or d > 7 for d in self.dias):
                raise ValueError("Dia da semana vai de 1 (segunda) a 7 (domingo).")
            self.dias = sorted(set(self.dias))
            if len(self.dias) == 7:
                self.dias = None  # todos os dias é o mesmo que nenhum filtro
        if (self.hora_de is None) != (self.hora_ate is None):
            raise ValueError("Informe as duas pontas do horário, ou nenhuma.")
        if self.hora_de is not None and self.hora_de == self.hora_ate:
            raise ValueError("O horário de início e de fim não podem ser iguais.")
        return self


class RestricoesDoProduto(BaseModel):
    restricoes: list[str] = Field(default_factory=list)


class OpcaoAdicional(BaseModel):
    id: int | None = None
    nome: str = Field(min_length=1, max_length=80)
    preco: float | None = Field(None, ge=0)
    id_produto_ref: int | None = None
    ativo: bool = True
    # 🔑 142: entra por R$ 0 — o item que já vem no preço (a embalagem da cesta).
    incluso: bool = False
    # 🔑 229: o código do modificador no PDV (importado de lá). A tela o devolve como recebeu.
    codigo_pdv: str | None = Field(None, max_length=20)


class GrupoAdicional(BaseModel):
    nome: str = Field(min_length=1, max_length=80)
    minimo: int = Field(0, ge=0, le=30)
    maximo: int = Field(1, ge=1, le=30)
    # 🔑 142: a mesma opção mais de uma vez ("2 geleias"); mínimo e máximo contam unidades.
    permite_repetir: bool = False
    # 🔑 188: SÓ DA CASA — o cliente não vê; todos os itens entram sozinhos no pedido (R$ 0), para o PDV (a palha, o
    # papel e o laço da cesta). Mínimo e máximo não se aplicam.
    interno: bool = False
    # 🔑 229: só no caixa do PDV (o cliente não vê no site nem na mesa); observação (texto na comanda, sem preço);
    # e o código do grupo de modificadores no PDV.
    so_pdv: bool = False
    observacao: bool = False
    codigo_pdv: str | None = Field(None, max_length=20)
    opcoes: list[OpcaoAdicional] = Field(min_length=1, max_length=40)

    @model_validator(mode="after")
    def _faixa(self):
        if self.interno:
            self.minimo, self.maximo, self.permite_repetir = 0, 1, False
            return self
        if self.minimo > self.maximo:
            raise ValueError("O mínimo de escolhas não pode passar do máximo.")
        ativas = len([o for o in self.opcoes if o.ativo])
        # Repetindo, uma opção ativa basta para qualquer mínimo.
        if (self.minimo > ativas and not self.permite_repetir) or (self.minimo and not ativas):
            raise ValueError("O mínimo pede mais escolhas do que há opções ativas.")
        return self


# ------------------------------------------------------------------ fase 2 (115)

class ItemDoPedidoDaMesa(BaseModel):
    item: int
    quantidade: int = Field(ge=1, le=50)
    # 🔑 142: a OPÇÃO escolhida (`catalogo_item_escolhas.id`), quando o item é de escolha.
    escolha: int | None = None
    # Id repetido = a mesma opção mais de uma vez, nos grupos que deixam repetir (142).
    adicionais: list[int] = Field(default_factory=list, max_length=60)
    observacao: str | None = Field(None, max_length=200)


class PedidoDaMesa(BaseModel):
    """O carrinho da mesa. ⚠️ O preço NÃO vem daqui: o servidor o tira do cardápio."""

    sessao: UUID
    # Gerada no aparelho e trocada a cada mudança no carrinho (como o pedido do site, 101).
    chave: str = Field(min_length=8, max_length=60)
    itens: list[ItemDoPedidoDaMesa] = Field(min_length=1, max_length=40)
    observacao: str | None = Field(None, max_length=500)
    # Só de quem se identificou: liga o pedido ao cadastro. Nunca vai para os eventos.
    telefone: str | None = Field(None, max_length=30)


class ChamadoDaMesa(BaseModel):
    tipo: str = Field(pattern="^(GARCOM|CONTA)$")
    sessao: UUID | None = None


class CartaoCreate(BaseModel):
    """Um cartão de conteúdo do Cardápio Vivo (120).

    `id_categoria` nulo = abertura do cardápio. `antes_do_item` nulo = no fim da lista.
    A mídia (foto OU vídeo) sobe depois, pelas rotas próprias.
    """
    id_categoria: int | None = None
    id_subcategoria: int | None = None
    antes_do_item: int | None = None
    titulo: str | None = Field(None, max_length=120)
    texto: str | None = Field(None, max_length=700)
    id_item_link: int | None = None
    ativo: bool = True


class AnuncioCreate(BaseModel):
    """Um anúncio do Cardápio Vivo (121). A mídia (foto OU vídeo) sobe depois, por rota própria.

    `cardapios` nulo = em todos os Cardápios Vivos da loja; `dias` 1=seg … 7=dom.
    """
    nome: str = Field(min_length=2, max_length=120)
    origem: str = Field("CASA", pattern="^(CASA|EXTERNO)$")
    anunciante: str | None = Field(None, max_length=120)
    titulo: str | None = Field(None, max_length=120)
    texto: str | None = Field(None, max_length=500)
    acao: str = Field("NENHUMA", pattern="^(NENHUMA|CATALOGO|PRATO|LINK)$")
    acao_catalogo: int | None = None
    acao_item: int | None = None
    acao_url: str | None = Field(None, max_length=500)
    acao_rotulo: str | None = Field(None, max_length=40)
    inicio: date | None = None
    fim: date | None = None
    dias: list[int] | None = None
    hora_de: time | None = None
    hora_ate: time | None = None
    horario_especial: bool = False
    cardapios: list[int] | None = None
    canal: str = Field("AMBOS", pattern="^(AMBOS|MESA|LINK)$")
    peso: int = Field(1, ge=1, le=10)
    ativo: bool = True
    # 125: as seções em que combina (nulo = todas) — ali o anúncio pesa mais no sorteio.
    secoes: list[int] | None = Field(None, max_length=60)

    @model_validator(mode="after")
    def _dias(self):
        if self.dias and any(d < 1 or d > 7 for d in self.dias):
            raise ValueError("Dia da semana vai de 1 (segunda) a 7 (domingo).")
        return self


class RegrasAnuncio(BaseModel):
    """O ritmo dos anúncios no feed, da casa (121): o 1º depois de N pratos, N pratos entre um e
    outro, e o máximo por visita — menor na mesa."""
    anuncio_depois_de: int = Field(5, ge=1, le=50)
    anuncio_intervalo: int = Field(8, ge=2, le=50)
    anuncio_maximo: int = Field(2, ge=0, le=10)
    anuncio_maximo_mesa: int = Field(1, ge=0, le=10)
    # 125: a fatia das visitas sem anúncio (o grupo de controle) e o ritmo que aprende.
    anuncio_controle: int = Field(10, ge=0, le=50)
    anuncio_recuo: bool = True


class VarianteAnuncio(BaseModel):
    """Uma variação do TEXTO de um anúncio (125). A mídia e o destino são os do anúncio."""
    titulo: str | None = Field(None, max_length=120)
    texto: str | None = Field(None, max_length=500)
    acao_rotulo: str | None = Field(None, max_length=40)
    ativo: bool = True


class AplicarVariante(BaseModel):
    """Qual texto fica: o id da variação, ou nulo para a original."""
    id_variante: int | None = None
