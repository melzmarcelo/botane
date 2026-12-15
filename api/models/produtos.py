"""Modelos do produto — o cadastro central do sistema."""

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

# ⚠️ A ordem é a que aparece nas telas, e os três últimos ficam juntos de
# propósito: são os tipos que entram no custo pela porta dos insumos sem serem
# comida. É o que os grupos do CMV separam.
#
# ⚠️ `UTENSILIO` não é só mais um "não comida": é o único que não é CONSUMIDO.
# Marmita sai com o pedido, detergente acaba — uma taça vive meses e some num
# sábado. Por isso tem grupo próprio no CMV (migração 037) e não entra no de
# limpeza.
#
# ⚠️ Esta tupla é a fonte única: `cmv_grupos`, `inventario_selecao` e o router do
# CMV a importam. Não há CHECK no banco — tipo novo se adiciona aqui.
#
# 🔑 **Reestruturação de 23/10/2026** (documento "Tabelas tipo, categoria, setor" da
# casa, migração 131): `MATERIAL_LIMPEZA` virou `MATERIAL_OPERACIONAL` — o consumível
# da rotina, não só limpeza (descartável, escritório, a copa) — e entraram
# `PATRIMONIO` (bem durável: processador, batedeira; controle patrimonial, fora do
# CMV) e `SERVICO` (não físico: taxa de entrega; NUNCA controla estoque).
TIPOS = (
    "INSUMO",
    "REVENDA",
    "PRODUZIDO",
    "KIT",
    "EMBALAGEM",
    "MATERIAL_OPERACIONAL",
    "UTENSILIO",
    "PATRIMONIO",
    "SERVICO",
)
# Os que não movimentam estoque físico, nunca: o cadastro sai com
# `controla_estoque = false` qualquer que seja o pedido.
TIPOS_SEM_ESTOQUE = ("SERVICO",)
STATUS = ("RASCUNHO", "ATIVO", "ARQUIVADO")


class FornecedorDoProduto(BaseModel):
    id_fornecedor: int
    codigo_no_fornecedor: str | None = None
    embalagem: str | None = None
    fator: float = Field(default=1, gt=0)
    ultimo_preco: float | None = None
    preferencial: bool = False


class ProdutoBase(BaseModel):
    nome: str = Field(min_length=2, max_length=160)
    nome_curto: str | None = Field(default=None, max_length=60)
    tipo: str = "INSUMO"
    id_categoria: int | None = None
    # 🔑 224 (15/12/2026): o grupo do cardápio do PDV — não é a categoria daqui. Ver `services/pdv/categorias.py`.
    id_pdv_categoria: int | None = None
    # 🔑 226 (15/12/2026): o perfil tributário (CFOP, CSOSN, CST…) puxado do PDV.
    id_perfil_tributario: int | None = None
    id_setor: int | None = None
    producao_propria: bool = False
    controla_estoque: bool = True
    um_estoque: str | None = Field(default=None, max_length=6)
    um_compra: str | None = Field(default=None, max_length=6)
    fator_compra: float = Field(default=1, gt=0)
    # Onde este produto entra quando chega numa nota. O congelado e o seco vêm
    # na mesma folha: um local por NOTA obrigaria a lançar duas vezes.
    id_local_padrao: int | None = None
    # 🔑 **De onde a VENDA baixa** (migração 066, pedido do dono). Nulo = usa o
    # `id_local_padrao`, que continua sendo o destino da produção e o fallback do
    # consumo de insumo. Separar os papéis é o que permite a mesma massa estar na
    # câmara como insumo e na vitrine para vender.
    id_local_venda: int | None = None
    # 🔑 **Quem PRODUZ** (migração 137, pedido do dono: a Confeitaria faz a bolacha que
    # mora na Cafeteria). Nulo = o próprio `id_setor`. Decide a agenda de quem vê e
    # de onde saem os insumos; o produto continua pertencendo ao `id_setor`.
    id_setor_producao: int | None = None
    # PARA_ESTOQUE: produz, guarda, sai depois (a massa de pizza).
    # NA_HORA: a venda produz e baixa junto (o café passado).
    modo_producao: str = "PARA_ESTOQUE"
    perecivel: bool = False
    validade_dias: int | None = Field(default=None, ge=0, le=3650)
    controla_lote: bool = False
    controla_validade: bool = False
    estoque_minimo: float | None = Field(default=None, ge=0)
    estoque_maximo: float | None = Field(default=None, ge=0)
    ncm: str | None = Field(default=None, max_length=10)
    # ⚠️ Vêm do cadastro do Omie e são COMPLETADOS na sincronização — nunca
    # sobrescritos. Quem corrigiu à mão corrigiu porque o dado de lá estava
    # errado; reimportar não pode desfazer conserto.
    cest: str | None = Field(default=None, max_length=10)
    marca: str | None = Field(default=None, max_length=60)
    # O líquido é o que interessa: o bruto inclui a embalagem, e ninguém cozinha
    # o papelão. É ele que resolve "o pacote entra por UN e a ficha pede KG".
    peso_liquido: float | None = Field(default=None, ge=0)
    peso_bruto: float | None = Field(default=None, ge=0)
    codigo_barras: str | None = Field(default=None, max_length=20)
    codigo_omie: str | None = Field(default=None, max_length=40)
    # ⚠️ Espelho do `codigo_omie` para o PDV Legal. Com os DOIS preenchidos, o
    # cadastro é o mesmo produto nas duas integrações — e isso se lê na tela.
    codigo_pdv: str | None = Field(default=None, max_length=40)
    integrado_pdv: bool = False
    # 🔑 194: o caixa digita o valor na hora (entrega, vale-presente). Não tem preço a conferir.
    preco_no_caixa: bool = False
    # 🔑 198: serviço que é a taxa de entrega (ganha a aba Entrega: cidades e bairros por loja).
    taxa_entrega: bool = False
    observacao: str | None = None
    # 🔑 **O que o CLIENTE lê sobre este produto** (migração 083, pedido do dono:
    # *"criar uma nova aba chamada Catálogo. Nesta aba teremos Foto e um campo
    # para Informação Adicional"*).
    # ⚠️ **Não confundir com `observacao` logo acima, e a diferença é quem lê.**
    # Observação é recado interno, escrito para quem trabalha na casa; esta é
    # para quem vai comer. Misturá-las publicaria "conferir com o fornecedor,
    # veio errado da última vez" no site.
    # 🔑 **O nome como o CLIENTE lê** (migração 085, pedido do dono). Nulo = use
    # o nome do cadastro. ⚠️ O cadastro normaliza em CAIXA ALTA, e isso é certo
    # lá dentro; a vitrine é que precisa de "Batata Rústica".
    nome_catalogo: str | None = Field(default=None, max_length=120)
    informacao_adicional: str | None = Field(default=None, max_length=500)

    # ⚠️ **Código único em branco vira NULO** (23/10/2026, erro 500 no ar desde a
    # 1.1.108). Os três têm índice único que só poupa o NULO: o primeiro "" gravado
    # passava, e o segundo produto salvo com o campo vazio — pelo conector, que
    # manda "" — estourava `ux_produto_barras`. `_recusar_codigo_de_outro` pula o
    # vazio de propósito, então a porta tinha de ser aqui.
    @field_validator("codigo_barras", "codigo_omie", "codigo_pdv", mode="before")
    @classmethod
    def _vazio_vira_nulo(cls, v):
        if isinstance(v, str):
            return v.strip() or None
        return v


class UnidadeCompra(BaseModel):
    um: str = Field(min_length=1, max_length=6)
    # Quantas unidades de ESTOQUE vêm em uma desta.
    fator: float = Field(gt=0)
    padrao: bool = False
    observacao: str | None = Field(default=None, max_length=120)


class UnidadesCompraRequest(BaseModel):
    itens: list[UnidadeCompra] = Field(default_factory=list)


class CustoInformadoRequest(BaseModel):
    """O custo de uma unidade de estoque, digitado por quem conhece o produto."""
    # ⚠️ Maior que zero: zero não é um custo, é "ninguém sabe" — e gravá-lo faria
    # a ficha calcular com um número inventado e o aviso de "sem custo" sumir.
    custo: float = Field(gt=0, le=9999999)


class VincularRequest(BaseModel):
    """Qual cadastro SAI. O que fica é o da tela, no caminho da rota.

    ⚠️ O que sai é o que não tem história — movimento, ficha, nota, contagem. O
    servidor confere e recusa nomeando o que trava, porque escolher errado a
    direção é o engano natural: quem olha dois nomes parecidos não tem como
    saber qual dos dois carrega o passado.
    """

    id_sai: int
    # ⚠️ **Fecha o buraco do estoque, e por isso vem LIGADO.** O item do cardápio
    # vendia sem baixar; sem esta saída o resultado seria "comprou 15, vendeu 10,
    # saldo 15", e as 10 faltando apareceriam na primeira contagem como ajuste de
    # inventário — onde a diferença some sem nome. Desligar é para quem prefere
    # deixar a contagem resolver, sabendo disso.
    baixar_vendas: bool = True


class KitItem(BaseModel):
    id_componente: int
    quantidade: float = Field(default=1, gt=0)
    observacao: str | None = Field(default=None, max_length=120)


class KitRequest(BaseModel):
    itens: list[KitItem] = Field(default_factory=list)


class ProdutoCreate(ProdutoBase):
    # Em branco, o sistema gera um sequencial — ninguém precisa inventar código.
    codigo: str | None = Field(default=None, max_length=40)
    status: str = "ATIVO"
    preco_venda: float | None = Field(default=None, ge=0)
    fornecedores: list[FornecedorDoProduto] = []


class ProdutoUpdate(ProdutoBase):
    """
    ⚠️ **`confirmar_troca_de_unidade` nao e um campo do produto** — e a
    resposta a uma pergunta. Trocar a unidade CONVERTE o custo, e quando a
    conversao o deixa abaixo de um centavo o servidor recusa e devolve os dois
    numeros; reenviar com este campo em `true` e dizer "sim, e isso mesmo".
    Ele e retirado antes do UPDATE.
    """

    confirmar_troca_de_unidade: bool = False
    # 🔑 **A resposta a "este cadastro foi absorvido numa fusão"** (migração 063 +
    # 13/09/2026). Reativar um absorvido cria um segundo cadastro do mesmo produto;
    # o servidor recusa com 409 e reenviar com isto em `true` é dizer "sim, é isso
    # mesmo". Retirado antes do UPDATE, como o de cima.
    confirmar_reativacao: bool = False
    # 🔑 **Quantos da unidade NOVA vale 1 da ANTIGA** (19/09/2026, pedido do
    # dono: *"caso tenhamos 10 UN e queremos utilizar para KG, abrir uma tela
    # para conversao, exemplo: cada UN vale 2 KG"*). So chega quando o sistema
    # nao sabe a relacao sozinho: KG->G ele resolve pela grandeza.
    # ⚠️ Tambem nao e campo do produto — e retirado antes do UPDATE, como os
    # dois acima. Maior que zero: fator zero faria a mercadoria desaparecer.
    fator_troca_unidade: float | None = Field(default=None, gt=0)
    nome: str | None = Field(default=None, min_length=2, max_length=160)
    codigo: str | None = Field(default=None, max_length=40)
    tipo: str | None = None
    fator_compra: float | None = Field(default=None, gt=0)
    id_local_padrao: int | None = None
    # De onde a VENDA baixa, como em `ProdutoBase`.
    id_local_venda: int | None = None
    # Quem produz (137), como em `ProdutoBase`.
    id_setor_producao: int | None = None
    modo_producao: str | None = None
    producao_propria: bool | None = None
    controla_estoque: bool | None = None
    perecivel: bool | None = None
    controla_lote: bool | None = None
    controla_validade: bool | None = None
    status: str | None = None
    ativo: bool | None = None
    preco_venda: float | None = Field(default=None, ge=0)
    fornecedores: list[FornecedorDoProduto] | None = None


class PrecoDaLoja(BaseModel):
    """O preço desta loja. Nulo APAGA o dela e devolve o da casa.

    ⚠️ Nulo não é zero: zero é um preço (de graça), e apagar é outra coisa —
    é dizer "aqui vale o da casa".
    """

    preco_venda: float | None = Field(default=None, ge=0)


class FundirGrupoRequest(BaseModel):
    """Juntar num só os cadastros que a pessoa acabou de ver na lista.

    ⚠️ Os IDS, e não o nome do grupo: entre ver a lista e confirmar, uma
    importação pode ter criado mais um cadastro com aquele nome — e fundir o que
    ninguém olhou é o oposto do que a tela de duplicados existe para fazer.
    """

    id_principal: int
    ids_que_saem: list[int]
    baixar_vendas: bool = True


class DesvincularCodigoRequest(BaseModel):
    """Qual código de fora deixa de apontar para este produto.

    ⚠️ `id_fornecedor` faz parte da identidade da linha: o mesmo código pode
    existir uma vez por fornecedor (migração 067).
    """
    sistema: str = Field(min_length=1, max_length=20)
    codigo: str = Field(min_length=1, max_length=60)
    id_fornecedor: int | None = None
    # Quando o código veio de uma fusão e o cadastro absorvido ainda existe:
    # devolver o código a ele e reativá-lo. Desligado, a linha só é removida.
    devolver: bool = True


class CodigoAMover(BaseModel):
    """Um código da origem que passa a cair no destino."""

    sistema: str = Field(min_length=1, max_length=20)
    codigo: str = Field(min_length=1, max_length=60)
    id_fornecedor: int | None = None
    # Unidades de estoque do DESTINO em 1 unidade deste código. Obrigatório para o
    # código do Omie e o do fornecedor — são eles que decidem a quantidade da nota.
    fator: float | None = Field(default=None, gt=0, le=100000)


class MoverCodigosRequest(BaseModel):
    """Mover códigos de um produto para outro — quando a fusão não pode (os dois
    têm movimento no razão). Ver `produtos_vinculo.mover_codigos`."""

    id_destino: int
    codigos: list[CodigoAMover] = Field(min_length=1, max_length=200)


class ConversaoDoCodigoRequest(BaseModel):
    """Quantas unidades de ESTOQUE vêm em uma unidade daquele código de fora.

    🔑 **O caso do açúcar de confeiteiro** (pedido do dono, 04/09/2026): o
    fornecedor manda o pacote de 1 kg e o de 500 g como produtos diferentes, e
    aqui os dois são o mesmo. Depois da fusão, o código do de 500 g vira apelido
    do sobrevivente e a nota dele entrava como 1 kg por unidade — o estoque
    dobrava, calado.
    """

    sistema: str = Field(min_length=1, max_length=20)
    codigo: str = Field(min_length=1, max_length=60)
    # ⚠️ Maior que zero: fator zero faria a nota inteira entrar como nada, e é
    # um erro de digitação plausível (a vírgula no lugar errado).
    fator: float = Field(gt=0, le=100000)


class DescricaoDoCodigoRequest(BaseModel):
    """O texto do "O que é lá" de um código de fora — só o rótulo, nada da cascata."""

    # ⚠️ Apara ANTES de medir: "  " passava no min_length e gravava rótulo vazio.
    model_config = ConfigDict(str_strip_whitespace=True)

    sistema: str = Field(min_length=1, max_length=20)
    codigo: str = Field(min_length=1, max_length=60)
    # ⚠️ Parte da identidade da linha (migração 067): o mesmo código existe por fornecedor.
    id_fornecedor: int | None = None
    descricao: str = Field(min_length=1, max_length=200)


class LocalDoProdutoRequest(BaseModel):
    id_local: int


class LocalDoProduto(BaseModel):
    """Uma prateleira onde este produto mora, com o que há nela AGORA.

    🔑 **Não há tabela nova: `estoque_saldos` já é a relação (loja, local,
    produto).** Uma linha com quantidade ZERO diz "o produto mora aqui, vazio no
    momento" — que é exatamente o que faltava poder declarar antes da primeira
    transferência. Criar uma segunda tabela para dizer a mesma coisa daria duas
    versões da mesma verdade, e elas divergiriam no primeiro movimento.
    """

    id_local: int
    local: str
    setor: str | None = None
    principal: bool = False
    quantidade: float
    # ⚠️ **Nulos para quem não pode ver custo.** Estas duas são dinheiro e pedem
    # `estoque.saldos`, a mesma chave da tela de Saldos; a quantidade fica,
    # porque "onde o produto está" é pergunta de cadastro. Nulo e não zero: zero
    # é uma afirmação sobre o valor, e a afirmação certa aqui é "não vejo".
    custo_medio: float | None = None
    valor: float | None = None
    atualizado_em: datetime | None = None


class CodigoExterno(BaseModel):
    """Um código de fora que aponta para um produto daqui.

    ⚠️ `sistema` é o ESPAÇO DE NOME, e ele importa: o código que vem na linha
    da nota (o do fornecedor) e o identificador do produto no Omie são coisas
    diferentes que podem ter o mesmo valor. Misturá-los é a família do erro que
    ligou REDBULL a LIMÃO TAITY.
    """

    sistema: str
    codigo: str
    descricao_externa: str | None = None
    fator: float | None = None
    # 🔑 **A marca que faz o 1 valer** (migração 054). `fator` nasce 1 e a
    # cascata ignora esse 1 de propósito — senão o apelido criado pela fusão
    # encobriria o fator de compra do produto. Digitada por gente na tela, a
    # conversão vale seja qual for o número, inclusive 1.
    fator_confirmado: bool = False
    # Parte da identidade da linha (o mesmo código pode existir por fornecedor):
    # é o que a tela manda de volta para desvincular a linha certa.
    id_fornecedor: int | None = None
    origem_vinculo: str | None = None
    confirmado_em: datetime | None = None
    fornecedor: str | None = None
    confirmado_por: str | None = None
    # O que a nota mais nova chamou este código (só OMIE com fornecedor) — ao lado
    # da descrição gravada no vínculo, que congela na nota em que se vinculou.
    descricao_recente: str | None = None
    descricao_recente_em: date | None = None


class ProdutoResponse(BaseModel):
    id: int
    codigo: str
    nome: str
    nome_curto: str | None = None
    tipo: str
    id_categoria: int | None = None
    categoria: str | None = None
    id_pdv_categoria: int | None = None
    pdv_categoria: str | None = None
    id_perfil_tributario: int | None = None
    perfil_tributario: str | None = None
    id_setor: int | None = None
    setor: str | None = None
    producao_propria: bool
    controla_estoque: bool
    um_estoque: str | None = None
    um_compra: str | None = None
    fator_compra: float
    id_local_padrao: int | None = None
    # De onde a VENDA baixa, como em `ProdutoBase`.
    id_local_venda: int | None = None
    local_padrao: str | None = None
    # Quem produz (137). Nulo = o setor do produto.
    id_setor_producao: int | None = None
    setor_producao: str | None = None
    modo_producao: str = "PARA_ESTOQUE"
    perecivel: bool
    validade_dias: int | None = None
    controla_lote: bool
    controla_validade: bool
    estoque_minimo: float | None = None
    estoque_maximo: float | None = None
    ncm: str | None = None
    cest: str | None = None
    marca: str | None = None
    peso_liquido: float | None = None
    peso_bruto: float | None = None
    codigo_barras: str | None = None
    # ⚠️ **O código interno do Omie** — o id de lá, que a casa não escolhe. É
    # por ele que o vínculo sobrevive quando alguém troca o `codigo` da casa, e
    # é o nível 2 da cascata de conciliação, antes do EAN. A tela mostra sem
    # deixar editar; a API aceita alteração porque consertar um de-para errado é
    # trabalho de quem administra.
    codigo_omie: str | None = None
    codigo_pdv: str | None = None
    integrado_pdv: bool | None = None
    preco_no_caixa: bool = False
    taxa_entrega: bool = False
    # Os códigos EXTRAS do cardápio que apontam para este produto: "ENTREGA" tem
    # quatro na conta real, e um campo só perderia três.
    apelidos_pdv: list[str] = []
    # 🔑 **Todos os códigos de fora que apontam para este produto.** É o que
    # responde ao caso do ABACATE: o catálogo do Omie cria um cadastro por
    # fornecedor, e juntá-los só é confiável se dá para VER que aquele cadastro
    # já responde por cinco códigos de lá.
    codigos_externos: list[CodigoExterno] = []
    # 🔑 Onde este produto fica, com o saldo e o custo do momento. O açúcar mora
    # no Estoque Central e nos cantos do Bar, da Confeitaria e da Cozinha.
    locais: list[LocalDoProduto] = []
    # 🔑 **O último degrau da cascata de custo** (migração 049): quanto vale uma
    # unidade quando não há médio no razão nem preço de fornecedor. Não é saldo
    # nem movimento — só destrava a ficha e o CMV teórico de quem entraria na
    # conta valendo zero. `origem` diz de onde veio; sem ela, daqui a seis meses
    # ninguém sabe se o número foi importado ou digitado.
    custo_referencia: float | None = None
    custo_referencia_em: datetime | None = None
    custo_referencia_origem: str | None = None
    sincronizado_em: datetime | None = None
    origem: str
    status: str
    observacao: str | None = None
    # 🔑 **A aba Catálogo** (migração 083): a foto e o que contar ao cliente.
    # ⚠️ **Campo novo numa resposta com `response_model` precisa dos DOIS
    # lugares** — a consulta e o modelo. Faltando aqui, o `SELECT p.*` traz o
    # dado e o FastAPI o RECORTA fora, em silêncio: a tela recebe nulo num campo
    # que o banco tem preenchido. Foi assim com `reservas_ligado` no /auth/me e
    # com o `porcao_qtd` da ficha; esta suíte pegou de primeira.
    foto_url: str | None = None
    foto_nome: str | None = None
    foto_bytes: int | None = None
    foto_em: datetime | None = None
    nome_catalogo: str | None = None
    informacao_adicional: str | None = None
    ativo: bool
    # 🔑 **Quem absorveu este cadastro numa fusão** (migração 063). Chega à tela
    # para ela poder avisar ANTES — reativar um absorvido cria um segundo cadastro
    # do mesmo produto, e sem este ponteiro a tela só descobre isso pelo 409 do
    # servidor, depois de a pessoa ter tentado.
    fundido_em: int | None = None
    fundido_em_nome: str | None = None
    fundido_em_codigo: str | None = None
    criado_em: datetime | None = None
    preco_venda: float | None = None
    preco_desde: date | None = None
    fornecedores: list[dict] = []
    # 🔑 Os DOIS, para a tela dizer de quem é o número. "R$ 12,00" sem dono não
    # responde se esta loja cobra isso ou se herdou da casa.
    preco_casa: float | None = None
    preco_loja: float | None = None


class ProdutoResumo(BaseModel):
    """O que a lista precisa — sem carregar fornecedor e histórico de preço."""

    id: int
    codigo: str
    nome: str
    tipo: str
    categoria: str | None = None
    setor: str | None = None
    um_estoque: str | None = None
    producao_propria: bool
    controla_estoque: bool
    status: str
    ativo: bool
    preco_venda: float | None = None
    # 194: o caixa digita o valor na hora.
    preco_no_caixa: bool = False
    # 🔑 O nome do PDV: a venda lançada à mão mostra o produto por ele (22/10/2026).
    nome_curto: str | None = None


class ContagemProdutos(BaseModel):
    total: int
    por_tipo: dict[str, int]
    rascunhos: int
    inativos: int


class ColherEanRequest(BaseModel):
    """Quais produtos recebem o código de barras que a nota trouxe.

    ⚠️ **Só os ids.** O CÓDIGO de cada um é recalculado no servidor: aceitar o
    par (produto, código) do cliente deixaria qualquer chamador plantar um
    código em qualquer produto — e `codigo_barras` é único, então o plantado
    bloquearia para sempre o produto legítimo daquele número.
    """

    ids_produto: list[int]


class AlteracaoMultiplaRequest(BaseModel):
    """Mudar o mesmo campo em varios produtos.

    ⚠️ **`simular` e o padrao VERDADEIRO.** Quem marcou 300 linhas nao tem como
    conferir uma a uma depois; a previa vem antes por decisao, e um chamador que
    esqueca o campo recebe a previa -- nao uma escrita em 300 cadastros.

    ⚠️ Campo ausente = nao mexer. `None` e "deixe como esta", nao "limpe" --
    limpar categoria em lote e uma acao diferente, e sem esta distincao um
    formulario que nao preencheu tudo apagaria o que nao pediu.
    """

    ids: list[int]
    simular: bool = True
    tipo: str | None = None
    id_categoria: int | None = None
    id_setor: int | None = None
    ativo: bool | None = None


# ---------------------------------------------------------------------------
# Foto do produto por link e em lote (04/12/2026)
# ---------------------------------------------------------------------------

class FotoDoProduto(BaseModel):
    """A foto pelo conector: em base64 (como sempre) OU por link (`imagem_url`).

    🔑 O link existe porque o base64 de uma foto reduzida tem 70 a 110 mil caracteres, que o
    modelo precisaria repetir sem um erro. ⚠️ Exatamente um dos dois — a rota recusa os dois
    juntos e nenhum.
    """
    imagem_base64: str | None = Field(default=None, min_length=16, max_length=2_900_000)
    imagem_url: str | None = Field(default=None, min_length=10, max_length=2000)
    nome_arquivo: str | None = Field(default=None, max_length=255)


class EscolhaDoLote(BaseModel):
    arquivo: str = Field(min_length=1, max_length=255)
    id_produto: int


class FotosEmLotePrevia(BaseModel):
    link: str = Field(min_length=10, max_length=2000)
    # Desempata nomes repetidos pelo produto que está neste catálogo.
    id_catalogo: int | None = None
    escolhas: list[EscolhaDoLote] = Field(default_factory=list, max_length=2000)


class FotosEmLoteGravar(FotosEmLotePrevia):
    # 🔑 Padrão LIGADO: o lote completa o que falta e não troca a foto que alguém já escolheu.
    pular_com_foto: bool = True
    # Só estes arquivos (os `restantes` de uma chamada que esgotou o tempo).
    arquivos: list[str] | None = Field(default=None, max_length=5000)


class FotosEmLoteCasar(BaseModel):
    """A tela manda só os NOMES dos arquivos escolhidos; as fotos sobem uma a uma depois."""
    nomes: list[str] = Field(min_length=1, max_length=2000)
    id_catalogo: int | None = None
    escolhas: list[EscolhaDoLote] = Field(default_factory=list, max_length=2000)
