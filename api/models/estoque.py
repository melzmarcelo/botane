"""Modelos do estoque."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field


class SaldoResponse(BaseModel):
    id_produto: int
    codigo: str
    produto: str
    um_estoque: str | None = None
    id_local: int
    local: str
    quantidade: float
    custo_medio: float
    valor: float
    estoque_minimo: float | None = None
    abaixo_do_minimo: bool = False
    # 🔑 **Já despachado desta prateleira e ainda não recebido do outro lado.**
    # Continua dentro de `quantidade` — é isso que mantém o valor com dono
    # enquanto a mercadoria está no caminho —, mas quem olha o saldo para
    # despachar de novo precisa saber que parte dele já está na estrada.
    em_transito: float = 0
    atualizado_em: datetime | None = None


class SaldoDoLocal(BaseModel):
    id_local: int
    local: str
    setor: str | None = None
    quantidade: float
    valor: float
    # Parte deste saldo já está no carro, a caminho de outra loja. Continua
    # contando aqui de propósito — é o que mantém o valor com dono enquanto a
    # mercadoria viaja —, mas sem dizer, quem despacha de novo manda o que já
    # saiu.
    em_transito: float = 0


class SaldoAgrupadoResponse(BaseModel):
    """O saldo de um produto somando os LOCAIS de uma loja.

    🔑 **O processo da casa põe o mesmo produto em vários locais**: o açúcar
    entra no Estoque Central e de manhã cada setor leva um pacote para o seu
    canto. A lista por prateleira responde "onde está"; esta responde "quanto a
    loja tem", que é a pergunta de quem vai comprar.
    """

    id_produto: int
    codigo: str
    produto: str
    um_estoque: str | None = None
    quantidade: float
    valor: float
    # Ponderado, nunca a média dos médios — o mesmo da visão de empresa.
    # ⚠️ Sem prateleira com saldo, vale o maior custo CONHECIDO: produto
    # esgotado tem custo, e mostrar traço joga fora o que o sistema sabe. Nulo
    # só quando ninguém sabe mesmo.
    custo_medio: float | None = None
    # A soma do que está em trânsito em todas as prateleiras deste produto.
    em_transito: float = 0
    estoque_minimo: float | None = None
    abaixo_do_minimo: bool = False
    # Onde ele está, com o setor de cada prateleira quando ela tem um.
    por_local: list[SaldoDoLocal] = []


class SaldoDaLoja(BaseModel):
    id_unidade: int
    loja: str
    quantidade: float
    valor: float


class SaldoRedeResponse(BaseModel):
    """O saldo de um produto somando as lojas — a visão de EMPRESA.

    🔑 **Uma linha por produto, não por prateleira.** A tela da rede já dizia
    quanto vale o estoque da empresa; não dizia **de quê**. Para conferir um
    item era preciso trocar de loja e somar de cabeça — que é exatamente a conta
    que a visão consolidada existe para evitar.
    """

    id_produto: int
    codigo: str
    produto: str
    um_estoque: str | None = None
    quantidade: float
    valor: float
    # ⚠️ **Ponderado, nunca a média dos médios.** A matriz com 10 kg a R$ 40 e a
    # filial com 1 kg a R$ 52 dão R$ 41,09 na rede — não R$ 46. A média simples
    # daria o mesmo peso ao estoque grande e ao pequeno.
    # ⚠️ **E ele é NULO quando a rede tem zero daquele item**, porque é uma
    # divisão pela quantidade. Não é detalhe de tipagem: com "só com saldo"
    # desmarcado a lista traz esses produtos, e um `float` obrigatório fazia a
    # resposta INTEIRA morrer em 500 — a tela ficava vazia sem dizer por quê.
    # Zero também não serve: "não custa nada" e "não há nada para custar" se
    # leem igual, e só o primeiro é um custo. A tela mostra traço.
    custo_medio: float | None = None
    estoque_minimo: float | None = None
    abaixo_do_minimo: bool = False
    # Onde ele está. Só as lojas que a pessoa enxerga entram na soma.
    por_loja: list[SaldoDaLoja] = []


class SaldoRedeForaResponse(BaseModel):
    """Quanto a lista consolidada deixou de fora por o produto estar INATIVO.

    🔑 **Sem isto os dois números da empresa não fecham, e nada diz por quê.**
    O painel da rede conta `estoque_saldos` inteiro — é o que o CMV precisa:
    tirar o inativo do estoque final inflaria o custo. A lista de saldos filtra
    por ativo desde sempre, aqui e na visão de uma loja só. As duas regras estão
    certas, mas agora existe uma tela que promete EXPLICAR aquele total, e quem
    soma a coluna e compara com o painel conclui que um dos dois mente.

    ⚠️ **Segue os MESMOS filtros da lista.** Um número que responde por outro
    recorte é pior que número nenhum: diria "e mais R$ 24 mil" enquanto a tela
    mostra um produto só.
    """

    produtos: int
    valor: float


class MovimentoResponse(BaseModel):
    id: int
    data_movimento: datetime
    tipo: str
    rotulo: str
    id_produto: int
    produto: str
    codigo: str
    local: str
    quantidade: float
    # 🔑 **A unidade DAQUELA linha** (migração 076, 19/09/2026). Trocar a unidade
    # de um produto com histórico passou a ser possível justamente porque cada
    # linha diz em que unidade foi gravada: sem isto, uma quantidade lançada em
    # CX seria lida na unidade de hoje, e o razão mentiria sobre o passado.
    # ⚠️ Nula em linha antiga de produto que nunca teve unidade — a consulta cai
    # na do produto, e ali também pode não haver.
    um: str | None = None
    custo_unitario: float
    custo_total: float
    # NOTA, PRODUCAO, VENDA, AJUSTE_LOTE… — o que originou o movimento.
    origem_tipo: str | None = None
    origem_id: int | None = None
    saldo_apos: float
    custo_medio_apos: float
    custo_provisorio: bool
    documento: str | None = None
    motivo: str | None = None
    observacao: str | None = None
    usuario: str | None = None
    estornado: bool = False
    id_estorno_de: int | None = None


class EntradaRequest(BaseModel):
    id_produto: int
    quantidade: float = Field(gt=0)
    custo_unitario: float = Field(ge=0)
    id_local: int | None = None
    data_movimento: datetime | None = None
    documento: str | None = Field(default=None, max_length=60)
    observacao: str | None = None
    lote: str | None = Field(default=None, max_length=40)
    validade: date | None = None


class SaidaRequest(BaseModel):
    id_produto: int
    quantidade: float = Field(gt=0)
    tipo: str = "SAIDA_CONSUMO_INTERNO"   # ou SAIDA_PERDA, SAIDA_VENDA
    id_local: int | None = None
    id_motivo_perda: int | None = None
    data_movimento: datetime | None = None
    observacao: str | None = None
    lote: str | None = None
    validade: date | None = None


class TransferenciaRequest(BaseModel):
    id_produto: int
    quantidade: float = Field(gt=0)
    id_local_origem: int
    id_local_destino: int
    observacao: str | None = None


class EstornoRequest(BaseModel):
    motivo: str | None = None


class ConsumoReal(BaseModel):
    """O que REALMENTE saiu de uma linha da receita.

    🔑 **Pedido do dono (16/09/2026):** *"na lista de insumos, ter uma nova
    coluna com o que realmente foi usado — por padrão a mesma quantidade, mas o
    usuário pode alterar, inclusive a unidade; na receita vão 5 ovos, mas por um
    acaso usei 6."*

    ⚠️ **`id_item` é a linha da FICHA, não o produto.** A mesma receita pode
    listar o mesmo insumo duas vezes (a manteiga da massa e a de untar), e
    corrigir "a manteiga" mexeria nas duas.

    ⚠️ **Zero é aceito**: "não usei" é resposta legítima, e ela não vira
    movimento. ⚠️ `um` vazio quer dizer "na unidade de estoque do insumo".
    """

    id_item: int
    quantidade: float = Field(ge=0)
    um: str | None = Field(default=None, max_length=6)


class ProducaoRequest(BaseModel):
    id_produto: int
    quantidade: float = Field(gt=0)
    id_local: int | None = None
    observacao: str | None = None
    # 🔑 **Em que a quantidade foi digitada** (pedido do dono, 15/09/2026:
    # *"na produção podemos ter como informar se vamos produzir X porções ou X
    # rendimentos"*). `PORCOES` é a unidade de estoque do produto — 130 cookies
    # — e `RECEITAS` são voltas inteiras da ficha — 2 receitas de 65. O padrão
    # é `PORCOES`, que é como sempre foi, e o razão continua gravando só a
    # unidade de estoque. Ver `services.estoque._quanto_produzir`.
    # `RENDIMENTO` (08/10/2026) é a unidade em que a receita rende — 5 KG de uma
    # receita de 10 KG.
    medida: Literal["PORCOES", "RECEITAS", "RENDIMENTO"] = "PORCOES"
    # 🔑 **Qual MODO de rendimento** (16/09/2026). Nulo é o Modo padrão — ou o
    # modo que a prateleira/o setor de destino herdam, que é o comportamento da
    # migração 066. Ver `services.estoque.modo_da_producao`.
    id_modo: int | None = None
    # O que realmente saiu, quando não foi o que a ficha pedia. Vazio = a receita.
    consumos: list[ConsumoReal] = Field(default_factory=list)


class InventarioCreate(BaseModel):
    """Os quatro filtros combinam com E, e vazio quer dizer "todos"."""

    nome: str | None = Field(default=None, max_length=80)
    data: date | None = None
    observacao: str | None = None
    # ⚠️ **Cega por padrão.** Ver o saldo esperado transforma a contagem em
    # conferência: a pessoa lê 12, olha a prateleira e escreve 12. O padrão
    # antigo era o contrário, e a opção certa ficava dependendo de alguém
    # lembrar de marcá-la.
    cega: bool = True

    # ⚠️ `id_local` continua aceito e é o caminho de sempre: um local só. Quando
    # vem, vale como `locais = [ele]` — nada do que já chamava esta API mudou.
    id_local: int | None = None
    locais: list[int] = Field(default_factory=list)
    setores: list[int] = Field(default_factory=list)
    categorias: list[int] = Field(default_factory=list)
    tipos: list[str] = Field(default_factory=list)
    # Lista explícita: entra mesmo sem saldo, porque quem nomeou sabe o que quer.
    produtos: list[int] = Field(default_factory=list)
    # 🔑 **Quem foi ESCALADO para contar esta contagem.** Vazio quer dizer
    # "qualquer um que tenha a permissão de contar" — que é o comportamento de
    # sempre, e o que faz as contagens antigas continuarem valendo.
    # ⚠️ Não é permissão, é escala: a permissão diz o que a pessoa sabe fazer;
    # isto diz quem está no turno de hoje. Misturar as duas obrigaria a mexer em
    # papel toda vez que a equipe mudasse.
    contadores: list[int] = Field(default_factory=list)


class InventarioRenomear(BaseModel):
    nome: str = Field(min_length=2, max_length=80)


class ParcelaContagem(BaseModel):
    """Um pedaço da contagem numa unidade: as 3 UN fechadas, ou os 948 ML da aberta."""
    qtd: float = Field(ge=0)
    um: str | None = Field(default=None, max_length=6)


class ContagemItem(BaseModel):
    id_produto: int
    # ⚠️ O local da linha. Só é obrigatório quando a contagem cobre mais de um
    # local E o produto aparece em dois — aí "o item do café" é ambíguo. Nas
    # contagens de um local só, continua desnecessário.
    id_local: int | None = None
    qtd_contada: float | None = Field(default=None, ge=0)
    # A unidade em que a pessoa CONTOU. Vazio = a de estoque, que é o padrão da
    # tela. Contar em caixa e deixar a conversão para a cabeça de quem conta é
    # onde o erro do inventário entra.
    um: str | None = Field(default=None, max_length=6)
    # 🔑 **Ou em PARCELAS** (migração 135, 27/10/2026): "3 UN + 948 ML" — as
    # garrafas fechadas e a aberta. Quando vem, manda: cada parcela converte para a
    # unidade de estoque e a soma vira `qtd_contada`; `qtd_contada`/`um` são ignorados.
    # Lista vazia é "não contei" (o mesmo que `qtd_contada` nulo).
    parcelas: list[ParcelaContagem] | None = Field(default=None, max_length=8)
    observacao: str | None = None
    # 🔑 (172) O que a tela mostrava como contado quando a pessoa digitou. Com `conferir`, se
    # OUTRA pessoa contou nesse meio-tempo, o servidor pergunta (409) em vez de trocar calado.
    visto: float | None = None
    conferir: bool = False


class ContagemRequest(BaseModel):
    itens: list[ContagemItem]


class IncluirItemRequest(BaseModel):
    """Um produto achado na prateleira que não estava na lista da contagem (096)."""
    id_produto: int
    # Onde foi achado. Opcional só quando a contagem tem UMA prateleira.
    id_local: int | None = None


class PedirNaContagem(BaseModel):
    """Pedir para compra durante a contagem (174). Vira item da ordem de compra ao fechar.

    `quantidade` nula ou zero = desfaz o pedido desta linha.
    """
    id_produto: int
    # A linha é o par produto × local, como a contagem.
    id_local: int
    quantidade: float | None = Field(default=None, ge=0, le=1_000_000)
    um: str | None = Field(default=None, max_length=6)


class ItemSemCadastro(BaseModel):
    """Um item achado na contagem que NÃO está no cadastro (175): só a descrição, para cadastrar depois.

    ⚠️ Não mexe no estoque. A contagem e o pedido ficam guardados; vincular a um produto (com a contagem
    aberta) o transforma numa linha normal.
    """
    descricao: str = Field(min_length=2, max_length=160)
    id_local: int | None = None
    qtd_contada: float | None = Field(default=None, ge=0, le=1_000_000)
    um: str | None = Field(default=None, max_length=6)
    qtd_pedir: float | None = Field(default=None, ge=0, le=1_000_000)
    um_pedir: str | None = Field(default=None, max_length=6)
    observacao: str | None = Field(default=None, max_length=300)


class VincularSemCadastro(BaseModel):
    id_produto: int


class InventarioResponse(BaseModel):
    id: int
    nome: str | None = None
    # ⚠️ Nulo quando a contagem cobre mais de um local — e aí `local` traz a
    # frase que descreve o recorte, não um nome de prateleira.
    id_local: int | None = None
    local: str
    data: date
    status: str
    cega: bool = False
    observacao: str | None = None
    criado_em: datetime | None = None
    fechado_em: datetime | None = None
    itens: list[dict] = []
    contados: int = 0
    total_itens: int = 0
    diferenca_valor: float | None = None
    # O que gerou a lista, para quem abrir a contagem meses depois entender por
    # que são aqueles produtos e não outros.
    filtros: dict | None = None
    # Quem foi escalado para contar. Vazio = qualquer um com a permissão.
    contadores: list[dict] = []
    # 🔑 As prateleiras em que se pode INCLUIR um produto achado fora da lista (096).
    # ⚠️ Campo novo em resposta com `response_model` precisa estar AQUI, senão sai
    # recortado (a armadilha do `reservas_ligado` e do `porcao_qtd`).
    locais_da_contagem: list[dict] = []
    # Quem avisou que terminou de contar (172).
    terminos: list[dict] = []
    # 🔑 (175) Os itens achados que não estão no cadastro. ⚠️ Precisa estar aqui (response_model).
    avulsos: list[dict] = []


# ---------------------------------------------------------------------------
# Remessa entre lojas
# ---------------------------------------------------------------------------
class RemessaItem(BaseModel):
    # 232 (melhoria #8): sem produto, o item vai FORA DO CADASTRO pelo nome (`descricao_livre`) e sai sem baixa.
    id_produto: int | None = None
    descricao_livre: str | None = Field(default=None, max_length=160)
    um_livre: str | None = Field(default=None, max_length=20)
    quantidade: float = Field(gt=0)
    observacao: str | None = None
    # 🔑 (16/12/2026) Cada item pode dizer de onde sai e onde entra: uma remessa só leva produtos de vários
    # locais para vários locais da outra loja. Sem eles, valem os do cabeçalho.
    id_local_origem: int | None = None
    id_local_destino: int | None = None


class RemessaCreate(BaseModel):
    id_local_origem: int | None = None
    id_local_destino: int | None = None
    # Para a outra loja sem local no cabeçalho (cada item diz o dele, ou a loja escolhe ao receber).
    id_unidade_destino: int | None = None
    itens: list[RemessaItem]
    observacao: str | None = None


class RemessaInclusao(BaseModel):
    """Melhoria #6: itens a mais numa remessa ainda não recebida."""
    itens: list[RemessaItem] = Field(min_length=1)


class RemessasJuntar(BaseModel):
    """Melhoria #6: várias remessas não recebidas viram a de número mais baixo."""
    ids: list[int] = Field(min_length=2)


class ItemConferido(BaseModel):
    id_item: int
    # ⚠️ Nulo quer dizer "chegou o que foi mandado" — o caso comum não precisa
    # ser digitado. Zero é uma afirmação diferente: conferi e não veio nada.
    qtd_recebida: float | None = Field(default=None, ge=0)
    id_motivo_perda: int | None = None
    observacao: str | None = None
    # 🔑 182: onde o item ENTRA na loja que recebe (local dela). Nulo = o da remessa, ou o sugerido.
    id_local_destino: int | None = None
    # 232: item fora do cadastro — o produto apontado na chegada, ou receber só o registro, sem estoque.
    id_produto: int | None = None
    sem_estoque: bool = False


class ApontarProduto(BaseModel):
    """232: qual produto do cadastro é o item que foi fora do cadastro (nulo desfaz)."""
    id_produto: int | None = None


class RecebimentoRequest(BaseModel):
    itens: list[ItemConferido] = []
    observacao: str | None = None


class ReprocessarRequest(BaseModel):
    """Reprocessar o estoque de UM produto — ver `services.estoque.reprocessar`.

    ⚠️ **`aplicar` nasce FALSO de propósito.** A prévia é o padrão porque isto
    reescreve número que alguém já leu: o custo de uma saída, o saldo de uma
    data. Quem confirma tem de ver antes o que muda.
    """
    id_produto: int
    aplicar: bool = False
