"""As ferramentas que o Claude enxerga no conector MCP — e como cada uma vira um GET.

🔑 **Cada ferramenta é uma rota que JÁ EXISTE, chamada por dentro.** O `/mcp`
não lê banco nem decide permissão: ele repassa a pergunta à própria API, com a
credencial de quem perguntou (`chamar`). Por isso permissão, loja e setor são
os mesmos da tela, e uma regra nova no Botané vale aqui sem mudar esta tabela.

⚠️ **A maioria é GET, e a escrita é a exceção declarada.** Ferramenta com
`metodo` diferente de GET só aparece — e só funciona — para chave marcada como
"permite alterar" na tela de Usuários. Quem barra é o servidor, em
`contexto_da_credencial`: a lista escondida é conforto, não segurança.

Para acrescentar uma ferramenta: uma entrada em `FERRAMENTAS`. O nome dos
parâmetros é o da ROTA (vão direto para a query string), exceto os que aparecem
entre chaves no caminho.
"""

import json
import uuid
import re
from dataclasses import dataclass, field
from typing import Any

import httpx

# A lista viva dos tipos — o conector a repetia em seis lugares, e a reestruturação de
# 23/10/2026 (131) teria deixado o Claude oferecendo um tipo que o servidor recusa.
from models.produtos import TIPOS

# ⚠️ Resposta grande demais enche o contexto do Claude e empurra a conversa
# para fora. O corte é aqui, com aviso: o modelo sabe que faltou e pede com
# filtro, em vez de concluir sobre metade da lista achando que é tudo.
LIMITE_CARACTERES = 60_000

ANOTACOES_LEITURA = {"readOnlyHint": True, "destructiveHint": False,
                     "idempotentHint": True, "openWorldHint": False}
# ⚠️ `destructiveHint` LIGADO em tudo que grava, inclusive no que "só corrige um
# campo": é o que faz o Claude perguntar antes de fazer. Nenhuma gravação daqui
# é idempotente — chamar duas vezes é gravar duas vezes.
ANOTACOES_ESCRITA = {"readOnlyHint": False, "destructiveHint": True,
                     "idempotentHint": False, "openWorldHint": False}


@dataclass
class Param:
    tipo: str                       # tipo JSON Schema: string, integer, boolean
    descricao: str = ""
    obrigatorio: bool = False
    padrao: Any = None
    enum: list[str] | None = None
    minimo: int | None = None
    maximo: int | None = None
    # Vai no CORPO em JSON, e não na query. Só nas ferramentas que gravam.
    no_corpo: bool = False
    # O esquema de cada item, quando `tipo` é "array" (os fornecedores do produto).
    itens: dict | None = None


@dataclass
class Ferramenta:
    nome: str
    titulo: str
    descricao: str
    caminho: str
    params: dict[str, Param] = field(default_factory=dict)
    # Vão sempre na query, sem o modelo escolher (ex.: `agrupar=true`).
    fixos: dict[str, Any] = field(default_factory=dict)
    metodo: str = "GET"
    # 🔑 Rota cujo corpo é uma LISTA (adicionais do produto, ordem dos itens): o nome do
    # parâmetro (array, `no_corpo`) cujo valor vai INTEIRO como corpo, sem embrulho.
    corpo_lista: str | None = None
    # 🔑 (09/12/2026) Rota com chave de idempotência obrigatória (`chave: UUID`, a da solicitação entre lojas): o
    # nome do campo. Sem ela nos argumentos, o conector gera uma — e quem repete a MESMA tentativa reenvia a chave
    # devolvida, e o servidor não duplica.
    chave_unica: str | None = None

    @property
    def grava(self) -> bool:
        return self.metodo != "GET"

    def esquema(self) -> dict:
        props: dict[str, dict] = {}
        for nome, p in {**self.params, "id_loja": _ID_LOJA}.items():
            d: dict[str, Any] = {"type": p.tipo}
            if p.descricao:
                d["description"] = p.descricao
            if p.padrao is not None:
                d["default"] = p.padrao
            if p.enum:
                d["enum"] = p.enum
            if p.minimo is not None:
                d["minimum"] = p.minimo
            if p.maximo is not None:
                d["maximum"] = p.maximo
            if p.itens is not None:
                d["items"] = p.itens
            props[nome] = d
        obrig = [n for n, p in self.params.items() if p.obrigatorio]
        return {"type": "object", "properties": props, "required": obrig,
                "additionalProperties": False}

    def descritor(self) -> dict:
        anotacoes = ANOTACOES_ESCRITA if self.grava else ANOTACOES_LEITURA
        return {"name": self.nome, "title": self.titulo, "description": self.descricao,
                "inputSchema": self.esquema(),
                "annotations": {"title": self.titulo, **anotacoes}}


# 🔑 **Uma linha da receita**, com o mesmo contrato de `models.fichas.ItemFicha`.
# ⚠️ `id_insumo` OU `id_subficha`, nunca os dois — a rota recusa com 400.
_ITEM_DA_FICHA = {
    "type": "object",
    "properties": {
        "id_insumo": {"type": "integer",
                      "description": "O ingrediente (de `buscar_produtos`)."},
        "id_subficha": {"type": "integer",
                        "description": "Ou uma preparação com ficha própria "
                                       "(de `fichas_tecnicas`)."},
        "qtd_bruta": {"type": "number", "description": "Quantidade usada, maior que zero."},
        "qtd_liquida": {"type": "number",
                        "description": "Depois de limpar/descascar, se o arquivo disser. "
                                       "Com as duas, o fator de correção é calculado."},
        "um": {"type": "string", "description": "Unidade da quantidade (G, KG, ML, UN…)."},
        "fator_correcao": {"type": "number", "description": "Bruta ÷ líquida. Padrão 1."},
        "fator_coccao": {"type": "number", "description": "Perda no cozimento. Padrão 1."},
        "observacao": {"type": "string"}},
    "required": ["qtd_bruta"],
}


# 🔑 **Como uma foto chega pelo conector** (03/12/2026: produto, seção e item de escolha;
# a da ficha tem o mesmo texto). ⚠️ O modelo NÃO consegue reescrever os bytes de uma imagem
# que só viu: precisa da execução de código para ler o arquivo anexado.
_COMO_BASE64 = (
    "Como obter o `imagem_base64`: com a execução de código, abra a imagem que a pessoa "
    "anexou (ou extraia do PDF com PyMuPDF `extract_image`), reduza para no máximo 1200 px "
    "no lado maior, JPEG qualidade ~80, e codifique em base64. ⚠️ NUNCA escreva um base64 "
    "de memória ou de uma imagem que você só viu — ele sai corrompido. Sem execução de "
    "código, diga à pessoa para anexar a foto na tela.")
_IMAGEM_BASE64 = Param("string", "A imagem em base64 (PNG, JPG ou WEBP, até 2 MB). Aceita o "
                                 "prefixo data:image/...;base64,.",
                       obrigatorio=True, no_corpo=True)
_NOME_ARQUIVO = Param("string", "Nome do arquivo, como aparece na tela (opcional).",
                      no_corpo=True)

# Um arquivo do lote de fotos ligado na mão a um produto (`models.produtos.EscolhaDoLote`).
_ESCOLHA_DO_LOTE = {
    "type": "object",
    "properties": {"arquivo": {"type": "string", "description": "Nome do arquivo, como na prévia."},
                   "id_produto": {"type": "integer"}},
    "required": ["arquivo", "id_produto"],
}

# Um grupo de adicionais do produto, com o contrato de `models.cardapio_vivo.GrupoAdicional`.
_GRUPO_ADICIONAL = {
    "type": "object",
    "properties": {
        "nome": {"type": "string", "description": "Nome do grupo (\"Escolha o pão\")."},
        "minimo": {"type": "integer", "description": "Mínimo de escolhas (0 = opcional)."},
        "maximo": {"type": "integer", "description": "Máximo de escolhas (1 a 30)."},
        "permite_repetir": {"type": "boolean",
                            "description": "A mesma opção mais de uma vez (\"2 geleias\")."},
        "opcoes": {"type": "array", "items": {
            "type": "object",
            "properties": {
                "nome": {"type": "string"},
                "preco": {"type": "number",
                          "description": "Acréscimo em reais; ignorado com `id_produto_ref`."},
                "id_produto_ref": {"type": "integer",
                                   "description": "Produto da casa (o preço é o dele)."},
                "ativo": {"type": "boolean"},
                "incluso": {"type": "boolean", "description": "Já vem no prato."}},
            "required": ["nome"]}}},
    "required": ["nome", "opcoes"],
}

_ID_LOJA = Param("integer", "Loja a consultar (id, de `quem_sou`). Sem ele, a loja "
                            "padrão do usuário.")
_DATA = "Data AAAA-MM-DD."


def _lim(padrao: int, maximo: int, minimo: int = 1) -> Param:
    return Param("integer", "Quantos itens trazer.", padrao=padrao, minimo=minimo, maximo=maximo)


_OFFSET = Param("integer", "Quantos pular (paginação).", padrao=0, minimo=0)
_PERIODO = {"inicio": Param("string", _DATA + " Sem ele, o início do período atual da casa."),
            "fim": Param("string", _DATA + " Sem ele, hoje.")}
_ESCOPO = Param("string", "`loja` (a atual) ou `empresa` (todas as lojas).",
                padrao="loja", enum=["loja", "empresa"])
# 🔑 (09/12/2026) Outra loja (o id) ou a rede (`todas`) — manda sobre o `escopo`.
_LOJAS_CMV = Param("string", "Outra loja (o id, de `lojas`) ou `todas` (a rede). Manda sobre `escopo`.")

FERRAMENTAS: list[Ferramenta] = [
    Ferramenta(
        "quem_sou", "Quem sou eu no sistema",
        "Quem é o usuário conectado: nome, papéis, permissões e as LOJAS que ele enxerga. "
        "Chame primeiro: as lojas daqui são os valores aceitos em `id_loja`.",
        "/auth/me"),
    # 🔑 04/12/2026 (pedido do dono): o manual do sistema, para orientar a dúvida do usuário ("onde faço…",
    # "o que quer dizer…", "por que o sistema…"). O MESMO texto da tela de Ajuda.
    Ferramenta(
        "ajuda", "Manual do sistema",
        "O manual do Botané (a mesma Ajuda da tela). Use para orientar dúvidas de USO: onde fica uma tela, "
        "como fazer uma tarefa, o que significa um número, qual regra o sistema segue. Sem parâmetros: o "
        "sumário das seções. `busca`: as seções que falam do assunto, com trechos. `secao`: a seção inteira. "
        "Responda com as palavras do manual e o caminho no menu; não invente tela que o manual não cita.",
        "/ajuda",
        {"busca": Param("string", "Palavras da dúvida (ex.: 'transferir para a filial', 'baixa automática')."),
         "secao": Param("string", "O id de uma seção do sumário (ex.: 'financeiro', 'gondolas')."),
         "limite": _lim(5, 15)}),
    Ferramenta(
        "painel_inicio", "Painel inicial",
        "O painel da tela inicial: indicadores do período atual da casa (vendas, CMV, "
        "compras) e o que está pendente.",
        "/inicio"),
    Ferramenta(
        "alertas", "Alertas",
        "O que está pedindo atenção agora (estoque negativo ou abaixo do mínimo, notas "
        "não lançadas, fichas faltando, CMV). Já vem filtrado pelas permissões.",
        "/alertas"),
    Ferramenta(
        "buscar_produtos", "Buscar produtos",
        "Procura produtos por nome, código ou EAN. Devolve o resumo e o total.",
        "/produtos",
        {"busca": Param("string", "Texto: nome, código ou EAN."),
         "tipo": Param("string", "Tipo do produto.",
                       enum=list(TIPOS)),
         "ativo": Param("boolean", "true = só ativos, false = só inativos; omita para todos.",
                        padrao=True),
         "limite": _lim(25, 200), "offset": _OFFSET}),
    Ferramenta(
        "detalhe_produto", "Cadastro de um produto",
        "O cadastro completo de um produto: unidades, conversões, setor, categoria, "
        "fornecedores, códigos.",
        "/produtos/{id_produto}",
        {"id_produto": Param("integer", "Id do produto.", obrigatorio=True)}),
    Ferramenta(
        "custo_produto", "Custo de um produto",
        "Quanto um produto custa hoje e o que formou esse custo (última compra, média, "
        "ficha, referência).",
        "/produtos/{id_produto}/custo",
        {"id_produto": Param("integer", "Id do produto.", obrigatorio=True)}),
    Ferramenta(
        "custos_de_referencia_suspeitos", "Custos de referência suspeitos",
        "Produtos custeados pela referência (a que veio do Omie) cujo número não bate com "
        "o custo registrado no estoque ou passa do preço de venda — com o custo sugerido.",
        "/ajustes/custo-referencia/previa", {}),
    Ferramenta(
        "fichas_tecnicas", "Fichas técnicas",
        "Lista as fichas técnicas — uma linha por produto, a versão que vale.",
        "/fichas",
        {"busca": Param("string", "Nome ou código do produto."),
         "id_produto": Param("integer", "Só a ficha deste produto."),
         "limite": _lim(25, 200), "offset": _OFFSET},
        fixos={"agrupar": "true"}),
    Ferramenta(
        "ficha_tecnica", "Uma ficha técnica",
        "Uma ficha técnica inteira: insumos, quantidades, rendimento e custo. O custo só "
        "vem se o usuário puder ver custos de ficha.",
        "/fichas/{id_ficha}",
        {"id_ficha": Param("integer", "Id da ficha (de `fichas_tecnicas`).", obrigatorio=True)}),
    Ferramenta(
        "saldos_estoque", "Saldos de estoque",
        "Saldo em estoque por produto e local, com custo médio.",
        "/estoque/saldos",
        {"busca": Param("string", "Nome ou código do produto."),
         "id_produto": Param("integer", "Só este produto."),
         "apenas_com_saldo": Param("boolean", "Só o que tem saldo.", padrao=False),
         "abaixo_do_minimo": Param("boolean", "Só o que está abaixo do mínimo.", padrao=False),
         "limite": _lim(50, 500), "offset": _OFFSET}),
    Ferramenta(
        "movimentos_estoque", "Movimentos de estoque",
        "O razão do estoque — entradas, saídas, ajustes, produções —, do mais recente. "
        "O razão nunca é editado: correção aparece como estorno.",
        "/estoque/movimentos",
        {"id_produto": Param("integer", "Só este produto."),
         "busca": Param("string", "Nome ou código do produto."),
         "tipo": Param("string", "Tipo do movimento."),
         **_PERIODO, "limite": _lim(50, 500), "offset": _OFFSET}),
    Ferramenta(
        "vencimentos", "Lotes vencendo",
        "Lotes que vencem nos próximos `dias` (sem `dias`, a janela dos parâmetros da loja).",
        "/alertas/vencimentos",
        {"dias": Param("integer", "Janela em dias.", minimo=0, maximo=365)}),
    Ferramenta(
        "notas_entrada", "Notas de compra",
        "Notas de compra (vindas do Omie), da mais recente. Busca por número ou fornecedor.",
        "/notas",
        {"busca": Param("string", "Número da NF ou nome do fornecedor."),
         "status": Param("string", "Situação da nota.",
                         enum=["PENDENTE", "IMPORTADA", "CONCILIADA", "RECEBIDA", "LANCADA", "CANCELADA",
                               "NAO_ENCONTRADA"]),
         **_PERIODO, "limite": _lim(25, 200), "offset": _OFFSET}),
    Ferramenta(
        "nota_entrada", "Uma nota de compra",
        "Uma nota de compra com os itens e o produto a que cada item foi ligado.",
        "/notas/{id_nota}",
        {"id_nota": Param("integer", "Id da nota.", obrigatorio=True)}),
    Ferramenta(
        "itens_sem_produto", "Itens de nota sem produto",
        "Itens de nota que ainda não acharam produto — a fila da conciliação.",
        "/notas/pendencias"),
    Ferramenta(
        "vendas", "Vendas",
        "Vendas da loja, da mais recente.",
        "/vendas",
        {**_PERIODO, "busca": Param("string", "Documento ou texto da venda."),
         "limite": _lim(50, 500), "offset": _OFFSET}),
    Ferramenta(
        "cmv_periodos", "Períodos de CMV",
        "Os últimos períodos de CMV da casa (no ritmo dela: semana ou mês) e quais já "
        "estão fechados. Use as datas daqui nas outras ferramentas de CMV.",
        "/cmv/periodos",
        {"quantos": Param("integer", "Quantos períodos.", padrao=12, minimo=1, maximo=60)}),
    Ferramenta(
        "cmv_apuracao", "Apuração do CMV",
        "A apuração do CMV: estoque inicial + compras − estoque final, receita e food "
        "cost. Sem datas, o período atual da casa.",
        "/cmv/apuracao",
        {**_PERIODO, "escopo": _ESCOPO, "lojas": _LOJAS_CMV}),
    Ferramenta(
        "cmv_por_grupo", "CMV por grupo",
        "O CMV aberto por setor, categoria, grupo, local, produto ou loja. Linha com "
        "fora_do_cmv=true (utensílio, patrimônio) NÃO está no CMV real: a soma das "
        "outras é o CMV do período.",
        "/cmv/por-grupo",
        {"agrupar": Param("string", "Como abrir o CMV.", padrao="setor",
                          enum=["setor", "categoria", "grupo", "local", "produto", "loja"]),
         **_PERIODO, "escopo": _ESCOPO, "lojas": _LOJAS_CMV}),
    Ferramenta(
        "curva_abc", "Curva ABC",
        "Curva ABC do consumo no período: os insumos que mais pesam no custo.",
        "/cmv/abc",
        {**_PERIODO, "limite": _lim(50, 200, minimo=5)}),
    Ferramenta(
        "margem_pratos", "Margem dos pratos",
        "Margem dos itens vendidos no período: receita, custo e margem por prato.",
        "/cmv/margem",
        {**_PERIODO, "limite": _lim(50, 200, minimo=5)}),

    # ------------------------------------------------------------- produção
    Ferramenta(
        "agenda_producao", "Agenda de produção",
        "O que está planejado, em andamento e feito na produção, por período.",
        "/producao-agenda",
        {**_PERIODO, "status": Param("string", "Situação da linha da agenda.")}),
    Ferramenta(
        "item_da_agenda", "Uma linha da agenda",
        "Uma linha da agenda de produção, com a ficha e o que ela consome.",
        "/producao-agenda/{id_agenda}",
        {"id_agenda": Param("integer", "Id da linha.", obrigatorio=True)}),
    Ferramenta(
        "necessario_para_produzir", "O que falta para produzir",
        "Quanto de cada insumo uma produção consumiria, e o que falta em estoque.",
        "/producao-agenda/necessario",
        {"id_produto": Param("integer", "Produto a produzir.", obrigatorio=True),
         "quantidade": Param("number", "Quanto produzir.", obrigatorio=True),
         # ⚠️ O enum dizia `PORCOES`/`RENDIMENTO` e a rota só entendia
         # `PORCOES`/`RECEITAS`: `RENDIMENTO` caía calado no ramo de porções.
         "medida": Param("string", "A quantidade está em quê: PORCOES é a unidade de "
                                   "estoque do produto, RECEITAS são voltas inteiras da "
                                   "ficha, RENDIMENTO é a unidade em que a receita rende "
                                   "(5 KG de uma receita de 10 KG).", padrao="PORCOES",
                         enum=["PORCOES", "RECEITAS", "RENDIMENTO"]),
         "id_local": Param("integer", "Prateleira de onde sairiam os insumos."),
         "id_modo": Param("integer", "Modo de rendimento da ficha, se houver mais de um.")}),
    Ferramenta(
        "producoes_feitas", "Produções feitas",
        "As produções já lançadas, da mais recente — com o que saiu e o custo do produzido.",
        "/estoque/producoes",
        {"limite": _lim(50, 200), "offset": _OFFSET}),

    # ------------------------------------------------------------- inventário
    Ferramenta(
        "inventarios", "Inventários",
        "As contagens de estoque da loja, da mais recente.",
        "/inventarios",
        {"limite": _lim(25, 500), "offset": _OFFSET}),
    Ferramenta(
        "inventario", "Um inventário",
        "Uma contagem inteira: o que foi contado, o que divergiu e em que pé está.",
        "/inventarios/{id_inventario}",
        {"id_inventario": Param("integer", "Id da contagem.", obrigatorio=True)}),

    # ------------------------------------------------------------- remessas e ajustes
    Ferramenta(
        "transferencias", "Transferências entre lojas",
        "As remessas entre lojas, da mais recente.",
        "/transferencias",
        {"status": Param("string", "Situação da remessa."),
         "limite": _lim(25, 200), "offset": _OFFSET}),
    Ferramenta(
        "transferencia", "Uma transferência",
        "Uma remessa com os itens, quem enviou e quem recebeu.",
        "/transferencias/{id_transferencia}",
        {"id_transferencia": Param("integer", "Id da remessa.", obrigatorio=True)}),
    Ferramenta(
        "lotes_de_ajuste", "Ajustes em lote",
        "Os ajustes feitos em lote — de saldo (ESTOQUE) ou de custo (CUSTO).",
        "/ajustes/lotes",
        {"natureza": Param("string", "Tipo do lote.", enum=["ESTOQUE", "CUSTO"]),
         "limite": _lim(25, 200), "offset": _OFFSET}),

    # ------------------------------------------------------------- consumo
    # 🔑 Contas a receber (22/10/2026): o período de consumo deu lugar aos lotes de
    # cobrança — em aberto (sem lote) → em cobrança (lote ABERTO) → recebido.
    Ferramenta(
        "contas_a_receber", "Consumo em aberto (contas a receber)",
        "O que cada pessoa da casa consumiu e ainda não foi cobrado, com o que já está em "
        "cobrança. Recorte opcional pelas datas dos documentos.",
        "/receber/em-aberto",
        {"de": Param("string", _DATA + " Sem ele, desde o começo."),
         "ate": Param("string", _DATA + " Sem ele, até hoje."),
         "id_pessoa": Param("integer", "Só esta pessoa.")}),
    Ferramenta(
        "lotes_de_cobranca", "Lotes de cobrança",
        "Os lotes de cobrança do consumo (um por pessoa): em cobrança, recebidos e cancelados.",
        "/receber/lotes",
        {"status": Param("string", "Só esta situação (ABERTO = em cobrança).",
                         enum=["ABERTO", "RECEBIDO", "CANCELADO"]),
         "id_pessoa": Param("integer", "Só esta pessoa."),
         "limite": _lim(50, 1000)}),
    Ferramenta(
        "lote_de_cobranca", "Um lote de cobrança",
        "Um lote: valor, situação, baixa e os documentos com os itens.",
        "/receber/lotes/{id_lote}",
        {"id_lote": Param("integer", "Id do lote.", obrigatorio=True)}),

    # ----------------------------------------------------- contas a pagar (03/12/2026)
    # 🔑 Pedido do dono: "disponibiliza o lançamento no contas a pagar no mcp também", com a
    # pessoa OU só o nome (179). ⚠️ Pagar, estornar e anexar comprovante ficam na tela: mexer em
    # "pago" é conferir o banco, e o comprovante é arquivo.
    Ferramenta(
        "contas_a_pagar", "Contas a pagar",
        "As contas a pagar da loja, com os totais do recorte. O período é pelo vencimento nas "
        "em aberto e pela data do pagamento nas pagas.",
        "/contas-pagar",
        {"status": Param("array", "Situações (padrão: A_PAGAR).",
                         itens={"type": "string",
                                "enum": ["A_PAGAR", "AGENDADO", "PAGO", "CANCELADO"]}),
         "de": Param("string", _DATA), "ate": Param("string", _DATA),
         "id_pessoa": Param("integer", "Só esta pessoa do cadastro."),
         "id_categoria": Param("integer", "Só esta categoria (de `categorias_financeiras`)."),
         "atrasadas": Param("boolean", "Só as atrasadas."),
         "busca": Param("string", "Descrição, nome de quem recebe ou função."),
         "limite": _lim(100, 500), "offset": _OFFSET}),
    Ferramenta(
        "resumo_contas_a_pagar", "Resumo das contas a pagar",
        "Atrasado, vence hoje, na semana, a pagar, agendado e o que foi baixado sozinho hoje.",
        "/contas-pagar/resumo"),
    Ferramenta(
        "categorias_financeiras", "Categorias do contas a pagar",
        "As categorias das contas (Freelancer, Aluguel, Manutenção…).",
        "/contas-pagar/categorias"),
    Ferramenta(
        "lancar_conta_a_pagar", "Lançar uma conta a pagar",
        "Lança uma conta a pagar. Quem recebe: `id_pessoa` (de `buscar_pessoas`) OU, quando a "
        "pessoa não está cadastrada (e não precisa estar), só `pessoa_nome`. Procure no cadastro "
        "antes; se não achar, pergunte se pode ir só com o nome. Com `parcelas` ≥ 2, `valor` é o "
        "TOTAL e `vencimento` o da primeira (as outras, um mês depois cada).",
        "/contas-pagar",
        {"id_pessoa": Param("integer", "Pessoa do cadastro (de `buscar_pessoas`).", no_corpo=True),
         "pessoa_nome": Param("string", "Só o nome de quem recebe, sem cadastro.", no_corpo=True),
         "descricao": Param("string", "O que é (\"conserto da coifa\").", obrigatorio=True,
                            no_corpo=True),
         "valor": Param("number", "Valor em reais (o total, se parcelado).", obrigatorio=True,
                        no_corpo=True),
         "vencimento": Param("string", _DATA + " Quando vence.", obrigatorio=True, no_corpo=True),
         "competencia": Param("string", _DATA + " O dia do trabalho ou do serviço.",
                              obrigatorio=True, no_corpo=True),
         "id_categoria": Param("integer", "Categoria (de `categorias_financeiras`).",
                               no_corpo=True),
         "funcao": Param("string", "Função (garçom, cozinha), para freelancer.", no_corpo=True),
         "observacao": Param("string", "Observação.", no_corpo=True),
         "parcelas": Param("integer", "Em quantas vezes (1 = à vista).", no_corpo=True,
                           minimo=1, maximo=60),
         "forma": Param("string", "Forma de pagamento prevista.", no_corpo=True,
                        enum=["PIX", "TRANSFERENCIA", "BOLETO", "DINHEIRO", "CARTAO", "OUTRO"]),
         "chave_pix": Param("string", "Chave Pix desta conta (só com forma PIX; sem ela, vale a do "
                            "cadastro da pessoa).", no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "corrigir_conta_a_pagar", "Corrigir uma conta a pagar",
        "Regrava uma conta ainda não paga (a pagar ou agendada). ⚠️ Manda a conta INTEIRA: leia "
        "em `contas_a_pagar` e repita o que não muda. Quem recebe: `id_pessoa` OU `pessoa_nome`.",
        "/contas-pagar/{id_conta}",
        {"id_conta": Param("integer", "Id da conta.", obrigatorio=True),
         "id_pessoa": Param("integer", "Pessoa do cadastro.", no_corpo=True),
         "pessoa_nome": Param("string", "Só o nome, sem cadastro.", no_corpo=True),
         "descricao": Param("string", "O que é.", obrigatorio=True, no_corpo=True),
         "valor": Param("number", "Valor em reais.", obrigatorio=True, no_corpo=True),
         "vencimento": Param("string", _DATA, obrigatorio=True, no_corpo=True),
         "competencia": Param("string", _DATA, obrigatorio=True, no_corpo=True),
         "id_categoria": Param("integer", "Categoria.", no_corpo=True),
         "funcao": Param("string", "Função.", no_corpo=True),
         "observacao": Param("string", "Observação.", no_corpo=True),
         "forma": Param("string", "Forma de pagamento (sem ela, fica a que já estava).", no_corpo=True,
                        enum=["PIX", "TRANSFERENCIA", "BOLETO", "DINHEIRO", "CARTAO", "OUTRO"]),
         "chave_pix": Param("string", "Chave Pix desta conta (só com forma PIX).", no_corpo=True)},
        metodo="PUT"),
    Ferramenta(
        "agendar_contas_a_pagar", "Agendar o pagamento de contas",
        "Marca contas como agendadas para uma data e forma. Com `baixa_automatica`, a conta vira "
        "paga sozinha na data (sem conferir o banco).",
        "/contas-pagar/agendar",
        {"ids": Param("array", "As contas.", obrigatorio=True, no_corpo=True,
                      itens={"type": "integer"}),
         "data": Param("string", _DATA + " Dia do pagamento.", obrigatorio=True, no_corpo=True),
         "forma": Param("string", "Forma de pagamento.", obrigatorio=True, no_corpo=True,
                        enum=["PIX", "TRANSFERENCIA", "BOLETO", "DINHEIRO", "CARTAO", "OUTRO"]),
         "baixa_automatica": Param("boolean", "Baixar sozinha na data.", padrao=True,
                                   no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "cancelar_contas_a_pagar", "Cancelar contas a pagar",
        "Cancela contas ainda não pagas. Elas ficam na lista de canceladas.",
        "/contas-pagar/cancelar",
        {"ids": Param("array", "As contas.", obrigatorio=True, no_corpo=True,
                      itens={"type": "integer"})},
        metodo="POST"),
    Ferramenta(
        "meu_consumo", "O meu consumo",
        "O consumo da própria pessoa conectada: em aberto, em cobrança e o que já pagou.",
        "/consumo/meu"),
    Ferramenta(
        "consumo_por_pessoa", "Consumo por pessoa",
        "O que cada pessoa consumiu: sintético (totais) ou analítico (item a item), pela "
        "situação nas contas a receber e, se quiser, pelas datas.",
        "/vendas/por-pessoa",
        {"situacao": Param("string", "Situação do documento.", padrao="aberto",
                           enum=["aberto", "cobranca", "recebido", "todos"]),
         "de": Param("string", _DATA),
         "ate": Param("string", _DATA),
         "id_lote": Param("integer", "Só os documentos deste lote."),
         "id_pessoa": Param("integer", "Só esta pessoa."),
         "detalhe": Param("string", "Nível do detalhe.", padrao="sintetico",
                          enum=["sintetico", "analitico"])}),

    # ------------------------------------------------------------- pessoas
    Ferramenta(
        "buscar_pessoas", "Buscar pessoas e fornecedores",
        "Procura no cadastro de pessoas — quem fornece, quem trabalha e quem consome.",
        "/fornecedores",
        {"busca": Param("string", "Nome, apelido, CNPJ ou CPF."),
         "so_fornecedores": Param("boolean", "true = só fornecedores; false = só os demais."),
         "incluir_inativos": Param("boolean", "Trazer também os inativos.", padrao=False),
         "limite": _lim(25, 200), "offset": _OFFSET}),
    Ferramenta(
        "detalhe_pessoa", "Uma pessoa",
        "O cadastro completo de uma pessoa ou fornecedor.",
        "/fornecedores/{id_fornecedor}",
        {"id_fornecedor": Param("integer", "Id da pessoa.", obrigatorio=True)}),
    Ferramenta(
        "produtos_da_pessoa", "O que a pessoa fornece",
        "Os produtos ligados a esta pessoa, e por quanto da última vez.",
        "/fornecedores/{id_fornecedor}/produtos",
        {"id_fornecedor": Param("integer", "Id da pessoa.", obrigatorio=True)}),

    # ------------------------------------------------------------- tabelas de apoio
    Ferramenta(
        "setores", "Setores",
        "Os setores da casa (cozinha, bar, vitrine…) — o recorte de quem produz e conta.",
        "/setores",
        {"incluir_inativos": Param("boolean", "Trazer também os inativos.", padrao=False)}),
    Ferramenta(
        "locais", "Locais de estoque",
        "As prateleiras e câmaras onde o estoque mora.",
        "/locais",
        {"incluir_inativos": Param("boolean", "Trazer também os inativos.", padrao=False),
         "todas_lojas": Param("boolean", "De todas as lojas, não só da atual.", padrao=False)}),
    Ferramenta(
        "categorias", "Categorias",
        "A árvore de categorias dos produtos.",
        "/categorias",
        {"incluir_inativas": Param("boolean", "Trazer também as inativas.", padrao=False)}),
    Ferramenta(
        "unidades_medida", "Unidades de medida",
        "As unidades de medida cadastradas e como convertem entre si.",
        "/unidades-medida",
        {"incluir_inativas": Param("boolean", "Trazer também as inativas.", padrao=False)}),

    # ------------------------------------------------------------- estoque, segunda camada
    Ferramenta(
        "saldos_agrupados", "Saldos somados por produto",
        "O saldo de cada produto somando as prateleiras da loja — uma linha por produto.",
        "/estoque/saldos-agrupados",
        {"busca": Param("string", "Nome ou código do produto."),
         "id_produto": Param("integer", "Só este produto."),
         "id_setor": Param("integer", "Só os produtos deste setor."),
         "apenas_com_saldo": Param("boolean", "Só o que tem saldo.", padrao=False),
         "abaixo_do_minimo": Param("boolean", "Só o que está abaixo do mínimo.", padrao=False),
         "limite": _lim(50, 500), "offset": _OFFSET}),
    Ferramenta(
        "saldos_na_rede", "Saldos em todas as lojas",
        "O saldo de cada produto loja a loja — a visão da rede, não só da loja atual.",
        "/estoque/saldos-rede",
        {"busca": Param("string", "Nome ou código do produto."),
         "id_produto": Param("integer", "Só este produto."),
         "apenas_com_saldo": Param("boolean", "Só o que tem saldo.", padrao=False),
         "abaixo_do_minimo": Param("boolean", "Só o que está abaixo do mínimo.", padrao=False),
         "limite": _lim(50, 500), "offset": _OFFSET}),
    Ferramenta(
        "lotes_de_estoque", "Lotes",
        "Os lotes em estoque, com validade e quantidade.",
        "/estoque/lotes",
        {"id_produto": Param("integer", "Só este produto."),
         "incluir_zerados": Param("boolean", "Trazer os já consumidos.", padrao=False),
         "incluir_inativos": Param("boolean", "Trazer produtos inativos.", padrao=False)}),

    # ------------------------------------------------------------- CMV, segunda camada
    Ferramenta(
        "cmv_memoria", "Memória de cálculo do CMV",
        "Linha a linha, como o CMV do período foi formado — de onde veio cada valor.",
        "/cmv/memoria",
        {**_PERIODO, "limite": _lim(200, 2000, minimo=10)}),
    Ferramenta(
        "cmv_movimentacao", "Movimentação do período",
        "Por produto: o que tinha, o que entrou, o que saiu e o que sobrou. Diz se o "
        "período está congelado (fechado) ou calculado na hora (aberto).",
        "/cmv/movimentacao",
        _PERIODO),
    Ferramenta(
        "o_que_subiu_de_preco", "O que subiu de preço",
        "Os insumos que mudaram de preço no período, do que mais pesou para o que menos.",
        "/cmv/precos",
        {**_PERIODO, "limite": _lim(40, 200, minimo=5)}),
    Ferramenta(
        "preco_do_produto", "Histórico de preço de um produto",
        "Como o preço de compra de um produto andou ao longo do tempo.",
        "/cmv/precos/{id_produto}",
        {"id_produto": Param("integer", "Id do produto.", obrigatorio=True)}),
    Ferramenta(
        "grupos_de_cmv", "Grupos de CMV",
        "Os grupos com que a casa lê o CMV (o recorte próprio dela).",
        "/cmv/grupos"),
    Ferramenta(
        "fechamentos_de_cmv", "Fechamentos",
        "Os períodos de CMV já fechados, com quem fechou e quando.",
        "/cmv/fechamentos"),

    # ------------------------------------------------------------- vendas e notas
    Ferramenta(
        "venda", "Uma venda",
        "Uma venda com os itens, o documento e o que cada item baixou do estoque.",
        "/vendas/{id_venda}",
        {"id_venda": Param("integer", "Id da venda.", obrigatorio=True)}),
    Ferramenta(
        "vendas_sem_vinculo", "Itens vendidos sem produto",
        "Itens que o PDV vendeu e que não estão ligados a nenhum produto — furo no CMV.",
        "/vendas/sem-vinculo",
        {"busca": Param("string", "Texto do item.")}),
    Ferramenta(
        "vinculos_de_notas", "De-para dos fornecedores",
        "Os vínculos entre o que o fornecedor chama e o produto da casa.",
        "/notas/vinculos"),

    # ------------------------------------------------------------- a casa
    Ferramenta(
        "empresa", "A empresa",
        "Os dados da empresa (razão social, CNPJ, endereço).",
        "/empresa"),
    Ferramenta(
        "lojas", "As lojas",
        "As lojas da casa, com apelido e qual é a matriz.",
        "/unidades",
        {"incluir_inativas": Param("boolean", "Trazer também as inativas.", padrao=False)}),
    Ferramenta(
        "parametros_da_loja", "Parâmetros de uma loja",
        "Como a loja trabalha: ciclo do CMV, alerta de validade, casas decimais e afins.",
        "/unidades/{id_unidade}/parametros",
        {"id_unidade": Param("integer", "Id da loja.", obrigatorio=True)}),
    Ferramenta(
        "auditoria", "Histórico de alterações",
        "Quem mudou o quê no sistema, do mais recente.",
        "/auditoria",
        {"entidade": Param("string", "Só desta entidade (ex.: produto, venda, usuario)."),
         "limite": _lim(50, 500), "offset": _OFFSET}),
    # 🔑 **O erro do ar, sem o log da nuvem** (migração 112, 14/10/2026). No
    # incidente de 09 a 11/10 a mensagem que fechou o diagnóstico só existia na
    # tela de Integrações e precisou ser colada por quem a viu.
    Ferramenta(
        "erros_do_sistema", "Erros do sistema",
        "Os erros que estouraram sem tratamento — na API e nos agendadores do PDV, do Omie "
        "e do WhatsApp —, do mais recente, com rota, mensagem e traceback. É o primeiro "
        "lugar para olhar quando algo parou de funcionar.",
        "/erros",
        {"origem": Param("string", "Só desta origem: api, agenda_pdv, agenda_omie ou whatsapp."),
         "limite": _lim(20, 500)}),

    # ------------------------------------------------------------- reservas
    Ferramenta(
        "agenda_de_reservas", "Reservas do dia",
        "O dia inteiro de reservas, como a recepção olha.",
        "/reservas/agenda",
        {"data": Param("string", _DATA, obrigatorio=True)}),
    Ferramenta(
        "disponibilidade_de_reserva", "Horários livres",
        "Os horários com mesa livre num dia, para um número de pessoas.",
        "/reservas/disponibilidade",
        {"data": Param("string", _DATA, obrigatorio=True),
         "pessoas": Param("integer", "Quantas pessoas.", obrigatorio=True,
                          minimo=1, maximo=99)}),
    Ferramenta(
        "saloes_e_mesas", "Salões e mesas",
        "Os salões da casa e as mesas de cada um, com a lotação.",
        "/reservas/salao"),
    Ferramenta(
        "bloqueios_de_reserva", "Bloqueios",
        "Os dias e horários em que a casa não aceita reserva.",
        "/reservas/bloqueios"),

    Ferramenta(
        "produtos_duplicados", "Cadastros repetidos",
        "Cadastros ATIVOS com exatamente o mesmo nome — os candidatos a fusão. Isto "
        "DETECTA; quem decide é gente: o mesmo nome pode ser coisa diferente (três "
        "\"VALE-PRESENTE\" de valores diferentes), e nomes longos saem aparados do Omie. "
        "Para pares que o nome não pega (grafia diferente, abreviação), use "
        "`buscar_produtos` e compare.",
        "/produtos/duplicados",
        {"so_do_omie": Param("boolean", "Só os que vieram do Omie.", padrao=False),
         "limite": _lim(300, 1000)}),
    Ferramenta(
        "previa_de_fusao", "O que a fusão faria",
        "Mostra, ANTES de fundir: com que nome o produto fica, que campos são completados, "
        "quantos itens de venda mudam de dono e — quando não dá — o que exatamente trava. "
        "Chame sempre antes de `fundir_produtos`: fusão não tem desfazer.",
        "/produtos/{id_produto}/vincular/previa",
        {"id_produto": Param("integer", "O cadastro que FICA.", obrigatorio=True),
         "id_sai": Param("integer", "O cadastro que SAI (o sem história).",
                         obrigatorio=True)}),

    # ================================================================ GRAVAÇÃO
    # ⚠️ Daqui para baixo, tudo ALTERA o sistema. Só aparece para chave marcada
    # como "permite alterar", e cada uma passa pela mesma rota da tela: as regras
    # de negócio, as recusas e a auditoria são as mesmas.
    Ferramenta(
        "vincular_item_de_nota", "Ligar item de nota a um produto",
        "Diz de que produto é uma linha da nota — serve para ligar o pendente e para "
        "TROCAR o que está ligado errado. Com `aprender`, o fornecedor passa a cair "
        "sozinho nesse produto nas próximas notas.",
        "/notas/itens/{id_item}/vincular",
        {"id_item": Param("integer", "Id do item da nota (de `itens_sem_produto` ou "
                                     "`nota_entrada`).", obrigatorio=True),
         "id_produto": Param("integer", "Produto da casa.", obrigatorio=True, no_corpo=True),
         "fator": Param("number", "Quantos da unidade de estoque cabem em 1 da nota "
                                  "(ex.: caixa com 12 → 12).", no_corpo=True),
         "aprender": Param("boolean", "Gravar o de-para deste fornecedor.", padrao=True,
                           no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "ignorar_item_de_nota", "Marcar item como fora do estoque",
        "Item que a casa não controla em estoque (serviço, descartável avulso). Sai da "
        "fila de conciliação e não entra no razão.",
        "/notas/itens/{id_item}/ignorar",
        {"id_item": Param("integer", "Id do item da nota.", obrigatorio=True)},
        metodo="POST"),
    Ferramenta(
        "criar_produto_do_item", "Criar produto a partir do item da nota",
        "Cria o cadastro que falta usando o que a nota já diz, e liga o item a ele. "
        "⚠️ Confira antes se o produto não existe com outro nome: `buscar_produtos`.",
        "/notas/itens/{id_item}/criar-produto",
        {"id_item": Param("integer", "Id do item da nota.", obrigatorio=True),
         "nome": Param("string", "Nome do produto; sem ele, o da nota.", no_corpo=True),
         "tipo": Param("string", "Tipo do produto.", padrao="INSUMO", no_corpo=True,
                       enum=list(TIPOS)),
         "um_estoque": Param("string", "Unidade de estoque; sem ela, a da nota.",
                             no_corpo=True),
         "fator": Param("number", "Quantos da unidade de estoque cabem em 1 da nota.",
                        no_corpo=True),
         "substituir": Param("boolean", "Criar mesmo o item já estando ligado a outro "
                                        "produto (diga que é de propósito).",
                             padrao=False, no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "criar_produto", "Criar produto",
        "Cria um produto no cadastro. ⚠️ Procure antes (`buscar_produtos`): dois cadastros "
        "do mesmo insumo partem o custo médio em dois, e produto criado não se apaga — "
        "só se desativa.",
        "/produtos",
        {"nome": Param("string", "Nome do produto.", obrigatorio=True, no_corpo=True),
         "tipo": Param("string", "Tipo do produto.", padrao="INSUMO", no_corpo=True,
                       enum=list(TIPOS)),
         "um_estoque": Param("string", "Unidade de estoque (de `unidades_medida`).",
                             no_corpo=True),
         "id_categoria": Param("integer", "Categoria (de `categorias`).", no_corpo=True),
         "id_setor": Param("integer", "Setor (de `setores`).", no_corpo=True),
         "controla_estoque": Param("boolean", "Controla saldo.", padrao=True, no_corpo=True),
         "estoque_minimo": Param("number", "Mínimo para o alerta.", no_corpo=True),
         "estoque_maximo": Param("number", "Máximo de referência.", no_corpo=True),
         "codigo_barras": Param("string", "EAN.", no_corpo=True),
         "marca": Param("string", "Marca.", no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "atualizar_produto", "Corrigir o cadastro de um produto",
        # 🔑 **Todos os campos que a tela edita** (pedido do dono, 23/09/2026: *"permitir
        # a marcação de Controla Estoque. Pode liberar ajuste em todos os campos
        # editáveis do produto."*). A unidade de estoque e o fator de compra estavam
        # fora desde 20/09 porque convertem custo e saldo; entram agora porque a ROTA
        # já não deixa a conversão passar calada — o salto de custo volta 409 com os
        # dois números, e só um `confirmar_troca_de_unidade` explícito grava. É a mesma
        # porta da tela, que é o princípio das ferramentas de escrita.
        # ⚠️ A FOTO continua fora: é multipart, e o conector só fala JSON.
        "Altera só os campos informados — todos os que a tela de produto edita. Leia "
        "`detalhe_produto` antes. ⚠️ Trocar a UNIDADE de estoque (`um_estoque`) CONVERTE "
        "custo, mínimo, máximo e fatores: quando o custo dá um salto, o servidor recusa com "
        "os dois números — mostre-os à pessoa e só reenvie com `confirmar_troca_de_unidade` "
        "se ela disser sim. Quando ele não souber a relação entre as unidades, pede "
        "`fator_troca_unidade`. ⚠️ `fornecedores` SUBSTITUI a lista inteira. ⚠️ Desligar "
        "`controla_estoque` tira o produto do razão: as entradas e baixas seguintes deixam "
        "de mexer no saldo.",
        "/produtos/{id_produto}",
        {"id_produto": Param("integer", "Id do produto.", obrigatorio=True),
         # --- identificação
         "codigo": Param("string", "Código interno (único).", no_corpo=True),
         "nome": Param("string", "Nome.", no_corpo=True),
         "nome_curto": Param("string", "Nome curto (cupom, etiqueta).", no_corpo=True),
         "tipo": Param("string", "Tipo do produto.", no_corpo=True,
                       enum=list(TIPOS)),
         "id_categoria": Param("integer", "Categoria (de `categorias`).", no_corpo=True),
         "id_setor": Param("integer", "Setor (de `setores`).", no_corpo=True),
         "status": Param("string", "Situação do cadastro.", no_corpo=True,
                         enum=["RASCUNHO", "ATIVO", "ARQUIVADO"]),
         "ativo": Param("boolean", "Ativo nas buscas e telas. Produto não se exclui: "
                                   "se desativa.", no_corpo=True),
         "confirmar_reativacao": Param("boolean", "Resposta ao 409 de reativar um cadastro "
                                                  "absorvido numa fusão. Só com o sim da "
                                                  "pessoa.", no_corpo=True),
         # --- estoque
         "controla_estoque": Param("boolean", "Controla saldo no estoque.", no_corpo=True),
         "um_estoque": Param("string", "Unidade de estoque (de `unidades_medida`). "
                                       "Converte custo e saldo — ver a descrição.",
                             no_corpo=True),
         "fator_troca_unidade": Param("number", "Quantos da unidade NOVA vale 1 da antiga, "
                                                "quando o servidor pedir.", no_corpo=True),
         "confirmar_troca_de_unidade": Param("boolean", "Resposta ao 409 do salto de custo "
                                                        "na troca de unidade. Só com o sim "
                                                        "da pessoa.", no_corpo=True),
         "um_compra": Param("string", "Unidade em que se compra.", no_corpo=True),
         "fator_compra": Param("number", "Quantos da unidade de estoque vêm em 1 da de "
                                         "compra.", no_corpo=True),
         "id_local_padrao": Param("integer", "Prateleira padrão (de `locais`).",
                                  no_corpo=True),
         "id_local_venda": Param("integer", "De onde a venda baixa (de `locais`).",
                                 no_corpo=True),
         "id_setor_producao": Param("integer", "Setor que PRODUZ, quando não é o do produto "
                                               "(de `setores`): a agenda e os insumos são "
                                               "dele; o pronto entra no local do produto.",
                                    no_corpo=True),
         "estoque_minimo": Param("number", "Mínimo para o alerta.", no_corpo=True),
         "estoque_maximo": Param("number", "Máximo de referência.", no_corpo=True),
         "perecivel": Param("boolean", "É perecível.", no_corpo=True),
         "validade_dias": Param("integer", "Validade em dias.", no_corpo=True,
                                minimo=0, maximo=3650),
         "controla_lote": Param("boolean", "Controla lote.", no_corpo=True),
         "controla_validade": Param("boolean", "Controla validade.", no_corpo=True),
         # --- produção
         "producao_propria": Param("boolean", "A casa produz este item.", no_corpo=True),
         "modo_producao": Param("string", "PARA_ESTOQUE produz e guarda; NA_HORA a venda "
                                          "produz e baixa junto.", no_corpo=True,
                                enum=["PARA_ESTOQUE", "NA_HORA"]),
         # --- venda e catálogo
         "preco_venda": Param("number", "Preço de venda da casa.", no_corpo=True),
         "nome_catalogo": Param("string", "Nome como o CLIENTE lê no cardápio do site.",
                                no_corpo=True),
         "informacao_adicional": Param("string", "Texto para o cliente no cardápio (não é "
                                                 "a observação interna).", no_corpo=True),
         # --- fiscal e integrações
         "codigo_barras": Param("string", "EAN.", no_corpo=True),
         "marca": Param("string", "Marca.", no_corpo=True),
         "ncm": Param("string", "NCM.", no_corpo=True),
         "cest": Param("string", "CEST.", no_corpo=True),
         "peso_liquido": Param("number", "Peso líquido.", no_corpo=True),
         "peso_bruto": Param("number", "Peso bruto.", no_corpo=True),
         "codigo_omie": Param("string", "Código no Omie.", no_corpo=True),
         "codigo_pdv": Param("string", "Código no PDV Legal.", no_corpo=True),
         "integrado_pdv": Param("boolean", "Integrado ao PDV Legal.", no_corpo=True),
         # 194/198 (07/12/2026).
         "preco_no_caixa": Param("boolean", "O caixa digita o valor na hora (entrega, vale-presente): "
                                            "fica fora da conferência de preços com o PDV.", no_corpo=True),
         "taxa_entrega": Param("boolean", "Este SERVIÇO é a taxa de entrega dos pedidos pelo app (ganha a "
                                          "tabela de cidades e bairros — `tabela_de_entrega`).", no_corpo=True),
         "observacao": Param("string", "Recado interno, para quem trabalha na casa.",
                             no_corpo=True),
         "fornecedores": Param(
             "array", "De quem se compra. SUBSTITUI a lista inteira: mande os que ficam "
                      "junto com o novo.", no_corpo=True,
             itens={"type": "object",
                    "properties": {
                        "id_fornecedor": {"type": "integer",
                                          "description": "Id (de `buscar_pessoas`)."},
                        "codigo_no_fornecedor": {"type": "string"},
                        "embalagem": {"type": "string"},
                        "fator": {"type": "number",
                                  "description": "Unidades de estoque por embalagem."},
                        "ultimo_preco": {"type": "number"},
                        "preferencial": {"type": "boolean"}},
                    "required": ["id_fornecedor"]})},
        metodo="PUT"),
    # -----------------------------------------------------------------------
    # As tabelas em volta do produto
    # -----------------------------------------------------------------------
    # 🔑 **Pedido do dono (26/09/2026):** *"liberar as opções do produto em tabelas
    # periféricas, como onde o produto está, para vincular mais de uma prateleira,
    # unidades de conversão quando há produtos vinculados, permitir desativar o
    # produto."* Cada uma é a MESMA rota que a tela de produto usa — regra, trava e
    # auditoria vêm junto.
    Ferramenta(
        "locais_do_produto", "Onde o produto está",
        "As prateleiras onde o produto mora NA LOJA, com o saldo de cada uma (e o custo, "
        "para quem pode ver). Um produto pode morar em várias.",
        "/produtos/{id_produto}/locais",
        {"id_produto": Param("integer", "Id do produto.", obrigatorio=True)}),
    # 🔑 **Pedido do dono (05/10/2026):** *"adicionar reprocessar e transferência ao
    # conector"*. Depois da nota 6947 lançada com data retroativa, o acerto era
    # reprocessar quatro produtos e devolver 6 KG a uma prateleira — e o conector
    # só sabia LER as duas coisas.
    # ⚠️ **São as rotas da tela, com as travas dela**: permissão
    # (`estoque.transferencias`, `estoque.custo`), período fechado e o razão
    # append-only continuam sendo decididos pelo servidor.
    Ferramenta(
        "transferir_estoque", "Transferir entre prateleiras",
        "Move uma quantidade de um produto de uma prateleira para outra (de `locais`). "
        "Na MESMA loja entra na hora: dois movimentos no razão, saída e entrada pelo mesmo "
        "custo, sem mudar o valor do estoque. Entre LOJAS vira remessa, que o destino "
        "precisa receber. ⚠️ O razão não se apaga: desfazer é outra transferência no "
        "sentido contrário. Confira o saldo antes em `saldos_estoque`.",
        "/estoque/transferencias",
        {"id_produto": Param("integer", "Id do produto.", obrigatorio=True, no_corpo=True),
         "quantidade": Param("number", "Quanto mover, na unidade de estoque do produto. "
                                       "Maior que zero.", obrigatorio=True, no_corpo=True),
         "id_local_origem": Param("integer", "De onde sai (de `locais`).",
                                  obrigatorio=True, no_corpo=True),
         "id_local_destino": Param("integer", "Para onde vai (de `locais`).",
                                   obrigatorio=True, no_corpo=True),
         "observacao": Param("string", "Por que está sendo movido.", no_corpo=True)},
        metodo="POST"),
    # ------------------------------------------- lote 3: vendas, preços e CMV
    # 🔑 Terceiro lote do pedido de 09/10/2026.
    Ferramenta(
        "lancar_vendas", "Lançar vendas",
        "Lança uma ou mais vendas (cupons): cada item baixa o estoque e congela o custo do "
        "dia; produto feito NA HORA é produzido junto. ⚠️ Venda que vem do PDV entra "
        "sozinha pela integração — lançar aqui a mesma venda duplica a baixa. O "
        "`documento` é o que impede a repetição: a mesma loja e origem não aceitam o "
        "mesmo documento duas vezes. Confirme os itens com a pessoa antes.",
        "/vendas/importar",
        {"vendas": Param(
            "array", "As vendas a lançar.", obrigatorio=True, no_corpo=True,
            itens={"type": "object",
                   "properties": {
                       "data": {"type": "string", "description": "Dia AAAA-MM-DD."},
                       "hora": {"type": "string", "description": "HH:MM:SS, se souber."},
                       "documento": {"type": "string",
                                     "description": "Número do cupom ou da comanda."},
                       "canal": {"type": "string",
                                 "description": "SALAO, BALCAO, DELIVERY ou EVENTO."},
                       "origem": {"type": "string", "description": "Use MANUAL."},
                       "desconto": {"type": "number", "description": "Desconto do cupom."},
                       "id_pessoa": {"type": "integer",
                                     "description": "Quem consumiu (de `buscar_pessoas`), "
                                                    "quando é consumo de pessoa da casa."},
                       "consumo_interno": {"type": "boolean",
                                           "description": "Consumo da casa, não venda."},
                       "motivo": {"type": "string",
                                  "enum": ["CONSUMO_INTERNO", "PERDA", "PREMIO", "BRINDE",
                                           "OUTROS"],
                                  "description": "Quando NÃO é venda: fica fora da receita "
                                                 "e sai pelo custo. PERDA sai como perda "
                                                 "(pede id_motivo_perda); CONSUMO_INTERNO "
                                                 "pede id_pessoa; OUTROS pede observação; "
                                                 "PREMIO pede codigo_premio."},
                       "codigo_premio": {"type": "string",
                                         "description": "Com motivo PREMIO (obrigatório): o "
                                                        "código de 6 letras do prêmio da "
                                                        "fidelidade (de `premios_da_fidelidade`"
                                                        "). Liga o prêmio ao documento e, se "
                                                        "ainda não foi entregue, entrega."},
                       "motivo_observacao": {"type": "string",
                                             "description": "Por quê, em palavras."},
                       "id_motivo_perda": {"type": "integer",
                                           "description": "De `motivos_de_perda`, com "
                                                          "motivo PERDA."},
                       "itens": {"type": "array", "items": {
                           "type": "object",
                           "properties": {
                               "id_produto": {"type": "integer"},
                               "quantidade": {"type": "number"},
                               "valor_unitario": {"type": "number",
                                                  "description": "Preço cobrado."}},
                           "required": ["id_produto", "quantidade"]}}},
                   "required": ["data", "itens"]})},
        metodo="POST"),
    Ferramenta(
        "cancelar_venda", "Cancelar uma venda",
        "Cancela a venda: a baixa de estoque volta como estorno e, se ela produziu na hora, "
        "a produção é desfeita junto. A venda continua no histórico, marcada como "
        "cancelada. ⚠️ Não se desfaz.",
        "/vendas/{id_venda}",
        {"id_venda": Param("integer", "Id da venda (de `vendas`).", obrigatorio=True)},
        metodo="DELETE"),
    Ferramenta(
        "previa_vendas_sem_baixa", "Vendas que não saíram do estoque",
        "As vendas de produto que controla estoque e que nunca foram baixadas (o item "
        "entrou antes de o código estar vinculado), com o saldo que ficaria depois.",
        "/vendas/sem-baixa/previa"),
    Ferramenta(
        "baixar_vendas_sem_baixa", "Baixar do estoque as vendas atrasadas",
        "Lança a saída que ficou para trás, na data de cada venda. ⚠️ Mostre antes a "
        "`previa_vendas_sem_baixa`. Com `id_produto`, só as daquele produto.",
        "/vendas/sem-baixa/baixar",
        {"id_produto": Param("integer", "Só este produto.")},
        metodo="POST"),

    Ferramenta(
        "configuracao_de_precificacao", "Configuração da precificação",
        "Os impostos, taxas, custos por unidade e a margem que formam o preço sugerido "
        "nesta loja.",
        "/precificacao/config"),
    Ferramenta(
        "analise_de_precos", "Análise de preços",
        "Os produtos vendidos no período comparados com o menor preço que entrega a "
        "margem: custo, preço atual, sugerido, diferença e impacto no mês. O sugerido é o "
        "PISO — produto acima dele tem folga, e ninguém manda baixar.",
        "/precificacao/analise",
        {"dias": Param("integer", "Janela de vendas, em dias.", padrao=30, minimo=1,
                       maximo=365),
         "id_produto": Param("integer", "Só este produto (mesmo que venda pouco)."),
         "limite": _lim(200, 500)}),
    Ferramenta(
        "simular_preco", "Simular um preço",
        "A conta de UM produto num preço à escolha: para onde vai cada real (imposto, "
        "taxa, custo, margem). Não grava nada.",
        "/precificacao/simular",
        {"id_produto": Param("integer", "Id do produto.", obrigatorio=True, no_corpo=True),
         "preco": Param("number", "Preço a testar, em reais.", obrigatorio=True,
                        no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "aplicar_precos", "Aplicar preços de venda",
        "Grava o preço de venda de um ou mais produtos. Vale NA HORA aqui; o PDV só recebe "
        "se o envio estiver ligado — a resposta diz. ⚠️ Mostre antes a lista com o preço "
        "atual e o novo (`analise_de_precos`) e espere o sim.",
        "/precificacao/aplicar",
        {"itens": Param(
            "array", "Um item por produto.", obrigatorio=True, no_corpo=True,
            itens={"type": "object",
                   "properties": {"id_produto": {"type": "integer"},
                                  "preco": {"type": "number",
                                            "description": "Preço novo, em reais."}},
                   "required": ["id_produto", "preco"]})},
        metodo="POST"),

    Ferramenta(
        "criar_grupo_de_cmv", "Criar grupo de CMV",
        "Cria um grupo da apuração do CMV (quais tipos de produto ele soma).",
        "/cmv/grupos",
        {"nome": Param("string", "Nome do grupo.", obrigatorio=True, no_corpo=True),
         "tipos": Param("array", "Tipos de produto do grupo.", no_corpo=True,
                        itens={"type": "string"}),
         "considerar_no_cmv": Param("boolean", "Entra na conta do CMV.", no_corpo=True),
         "ordem": Param("integer", "Posição na lista.", no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "atualizar_grupo_de_cmv", "Corrigir um grupo de CMV",
        "Regrava um grupo de CMV. ⚠️ Mande o grupo INTEIRO (nome e tipos): veja antes em "
        "`grupos_de_cmv`. Muda a apuração dos períodos ainda abertos.",
        "/cmv/grupos/{id_grupo}",
        {"id_grupo": Param("integer", "Id (de `grupos_de_cmv`).", obrigatorio=True),
         "nome": Param("string", "Nome do grupo.", obrigatorio=True, no_corpo=True),
         "tipos": Param("array", "Tipos de produto do grupo.", no_corpo=True,
                        itens={"type": "string"}),
         "considerar_no_cmv": Param("boolean", "Entra na conta do CMV.", no_corpo=True),
         "ativo": Param("boolean", "Em uso.", no_corpo=True),
         "ordem": Param("integer", "Posição na lista.", no_corpo=True)},
        metodo="PUT"),
    Ferramenta(
        "remover_grupo_de_cmv", "Remover um grupo de CMV",
        "Tira um grupo da apuração do CMV.",
        "/cmv/grupos/{id_grupo}",
        {"id_grupo": Param("integer", "Id (de `grupos_de_cmv`).", obrigatorio=True)},
        metodo="DELETE"),
    Ferramenta(
        "fechar_cmv", "Fechar um período do CMV",
        "Fecha a apuração de um período: congela os números e TRAVA o período para "
        "lançamento retroativo. ⚠️ Mostre antes a apuração (`cmv_apuracao`) e as "
        "pendências, e espere o sim — reabrir é outra decisão.",
        "/cmv/fechamentos",
        {"competencia": Param("string", "O período a fechar: a data de início dele, "
                                        "AAAA-MM-DD (de `cmv_periodos`).",
                              obrigatorio=True, no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "reabrir_cmv", "Reabrir um período fechado do CMV",
        "Reabre um fechamento: o período volta a aceitar lançamento e os números deixam de "
        "estar congelados. ⚠️ O que já foi mandado para a contabilidade deixa de valer.",
        "/cmv/fechamentos/{id_fechamento}/reabrir",
        {"id_fechamento": Param("integer", "Id (de `fechamentos_de_cmv`).",
                                obrigatorio=True)},
        metodo="POST"),
    Ferramenta(
        "gerar_lotes_de_cobranca", "Gerar lotes de cobrança do consumo",
        "Gera um lote por pessoa com o que ela tem em aberto até a data `ate`. Sem "
        "`ids_pessoa`, de todas as pessoas com algo em aberto. ⚠️ Mostre antes o "
        "`contas_a_receber` do mesmo recorte.",
        "/receber/lotes",
        {"ate": Param("string", "Data de corte, AAAA-MM-DD.", obrigatorio=True, no_corpo=True),
         "de": Param("string", "Só documentos desde esta data.", no_corpo=True),
         "ids_pessoa": Param("array", "As pessoas (de `contas_a_receber`).", no_corpo=True,
                             itens={"type": "integer"}),
         "observacao": Param("string", "Recado do lote.", no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "receber_lote", "Dar baixa num lote de cobrança",
        "O lote INTEIRO foi pago: data e forma do pagamento. Não há baixa parcial — o que "
        "não foi pago sai antes com `tirar_documento_do_lote`.",
        "/receber/lotes/{id_lote}/receber",
        {"id_lote": Param("integer", "Id (de `lotes_de_cobranca`).", obrigatorio=True),
         "recebido_em": Param("string", "Data do pagamento, AAAA-MM-DD.", obrigatorio=True,
                              no_corpo=True),
         "forma_pagamento": Param("string", "Como foi pago.", obrigatorio=True, no_corpo=True,
                                  enum=["PIX", "DINHEIRO", "CARTAO", "TRANSFERENCIA", "FOLHA",
                                        "PERMUTA", "OUTRO"]),
         "observacao": Param("string", "Recado da baixa.", no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "estornar_baixa_do_lote", "Estornar a baixa de um lote",
        "Desfaz a baixa: o lote volta a estar em cobrança.",
        "/receber/lotes/{id_lote}/estornar-baixa",
        {"id_lote": Param("integer", "Id (de `lotes_de_cobranca`).", obrigatorio=True)},
        metodo="POST"),
    Ferramenta(
        "cancelar_lote_de_cobranca", "Cancelar um lote de cobrança",
        "Desfaz um lote em cobrança: os documentos voltam a ficar em aberto.",
        "/receber/lotes/{id_lote}/cancelar",
        {"id_lote": Param("integer", "Id (de `lotes_de_cobranca`).", obrigatorio=True)},
        metodo="POST"),
    Ferramenta(
        "tirar_documento_do_lote", "Tirar um documento de um lote",
        "Tira um documento do lote em cobrança; ele volta a ficar em aberto e o valor do lote "
        "é refeito.",
        "/receber/lotes/{id_lote}/documentos/{id_venda}",
        {"id_lote": Param("integer", "Id do lote.", obrigatorio=True),
         "id_venda": Param("integer", "Id do documento (de `lote_de_cobranca`).",
                           obrigatorio=True)},
        metodo="DELETE"),

    # ------------------------------------------- lote 4: portal de clientes
    # 🔑 Quarto lote. O que se OPERA no dia: reservas, pedidos do cardápio, selos e o
    # conteúdo do catálogo. ⚠️ Fora, de propósito: as CONFIGURAÇÕES (reserva,
    # fidelidade, pedidos), QR codes, arquivo e foto do catálogo, e a planta do salão.
    Ferramenta(
        "calendario_de_reservas", "Calendário de reservas",
        "O mês dia a dia: se a casa abre, o horário e quantas reservas há.",
        "/reservas/calendario",
        {"mes": Param("string", "O mês, AAAA-MM.", obrigatorio=True)}),
    Ferramenta(
        "clientes_das_reservas", "Clientes do site",
        "Quem se cadastrou pelo site ou já reservou, com telefone e histórico.",
        "/reservas/clientes",
        {"busca": Param("string", "Nome ou telefone."),
         "limite": _lim(50, 200), "offset": _OFFSET}),
    Ferramenta(
        "onde_um_grupo_sentaria", "Onde um grupo sentaria",
        "Simula a alocação: para tantas pessoas, em que mesa ou conjunto a casa sentaria.",
        "/reservas/salao/simular",
        {"pessoas": Param("integer", "Tamanho do grupo.", obrigatorio=True, minimo=1),
         "dia_semana": Param("integer", "Dia da semana (0 = segunda … 6 = domingo)."),
         "site": Param("boolean", "Como se fosse uma reserva do site.")}),
    Ferramenta(
        "criar_reserva", "Criar uma reserva",
        "Marca uma reserva de mesa. ⚠️ Confira antes o horário em "
        "`disponibilidade_de_reserva` e confirme nome, dia, hora e pessoas com quem pediu.",
        "/reservas",
        {"data": Param("string", "Dia AAAA-MM-DD.", obrigatorio=True, no_corpo=True),
         "hora": Param("string", "Hora HH:MM.", obrigatorio=True, no_corpo=True),
         "pessoas": Param("integer", "Quantas pessoas.", obrigatorio=True, no_corpo=True,
                          minimo=1),
         "nome": Param("string", "Em nome de quem.", obrigatorio=True, no_corpo=True),
         "telefone": Param("string", "Telefone de contato.", no_corpo=True),
         "objetivo": Param("string", "Ocasião (aniversário, reunião).", no_corpo=True),
         "observacao_cliente": Param("string", "Pedido do cliente.", no_corpo=True),
         "observacao_interna": Param("string", "Recado para a equipe.", no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "alterar_reserva", "Alterar uma reserva",
        "Muda o dia, a hora, o número de pessoas, o nome, o telefone, a ocasião ou as observações "
        "de uma reserva. Só o que for mandado muda; dia, hora e pessoas escolhem a mesa de novo "
        "(recusado, a reserva fica como estava). Texto vazio apaga a observação.",
        "/reservas/{id_reserva}",
        {"id_reserva": Param("integer", "Id (de `agenda_de_reservas`).", obrigatorio=True),
         "data": Param("string", "Novo dia AAAA-MM-DD.", no_corpo=True),
         "hora": Param("string", "Nova hora HH:MM.", no_corpo=True),
         "pessoas": Param("integer", "Novo número de pessoas.", no_corpo=True, minimo=1),
         "nome": Param("string", "Nome de quem reserva.", no_corpo=True),
         "telefone": Param("string", "Telefone de quem reserva.", no_corpo=True),
         "objetivo": Param("string", "Ocasião (aniversário, reunião...).", no_corpo=True),
         "observacao_cliente": Param("string", "Observação do cliente.", no_corpo=True),
         "observacao_interna": Param("string", "Observação interna da casa.", no_corpo=True)},
        metodo="PUT"),
    Ferramenta(
        "mudar_status_da_reserva", "Confirmar, encerrar ou cancelar uma reserva",
        "Muda a situação da reserva: confirmar, marcar que o cliente chegou, encerrar, "
        "cancelar ou registrar que não compareceu.",
        "/reservas/{id_reserva}/status",
        {"id_reserva": Param("integer", "Id (de `agenda_de_reservas`).", obrigatorio=True),
         "status": Param("string", "A nova situação.", obrigatorio=True, no_corpo=True,
                         enum=["CONFIRMADA", "CHEGOU", "ENCERRADA", "CANCELADA",
                               "NAO_COMPARECEU"])},
        metodo="PUT"),
    Ferramenta(
        "bloquear_reservas", "Bloquear dias para reservas",
        "Fecha um ou mais DIAS inteiros para novas reservas (evento, férias, manutenção). "
        "Para fechar só um horário, use `definir_dia_de_reserva` no modo ESPECIAL.",
        "/reservas/bloqueios",
        {"de": Param("string", "Primeiro dia, AAAA-MM-DD.", obrigatorio=True, no_corpo=True),
         "ate": Param("string", "Último dia, AAAA-MM-DD.", obrigatorio=True, no_corpo=True),
         "motivo": Param("string", "Por quê.", obrigatorio=True, no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "desbloquear_reservas", "Tirar um bloqueio de reservas",
        "Remove um bloqueio: os dias voltam a aceitar reservas.",
        "/reservas/bloqueios/{id_bloqueio}",
        {"id_bloqueio": Param("integer", "Id (de `bloqueios_de_reserva`).",
                              obrigatorio=True)},
        metodo="DELETE"),
    Ferramenta(
        "definir_dia_de_reserva", "Definir o horário de um dia",
        "Diz como a casa atende reservas num dia específico: PADRAO (o horário de sempre), "
        "ESPECIAL (outro horário) ou FECHADO (feriado, folga).",
        "/reservas/dias/{data}",
        {"data": Param("string", "O dia, AAAA-MM-DD.", obrigatorio=True),
         "modo": Param("string", "Como atende.", obrigatorio=True, no_corpo=True,
                       enum=["PADRAO", "ESPECIAL", "FECHADO"]),
         "abre": Param("string", "Abre às HH:MM (modo ESPECIAL).", no_corpo=True),
         "fecha": Param("string", "Fecha às HH:MM (modo ESPECIAL).", no_corpo=True),
         "ultima_reserva": Param("string", "Última reserva às HH:MM.", no_corpo=True),
         "motivo": Param("string", "Por quê.", no_corpo=True)},
        metodo="PUT"),
    Ferramenta(
        "criar_salao", "Criar um salão",
        "Cria um salão (ambiente) para as mesas.",
        "/reservas/saloes",
        {"nome": Param("string", "Nome do salão.", obrigatorio=True, no_corpo=True),
         "ordem": Param("integer", "Posição na lista.", no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "atualizar_salao", "Corrigir um salão",
        "Corrige um salão: nome, se atende, em que dias da semana e se aceita reserva pelo "
        "site. Só o que for mandado muda.",
        "/reservas/saloes/{id_salao}",
        {"id_salao": Param("integer", "Id (de `saloes_e_mesas`).", obrigatorio=True),
         "nome": Param("string", "Nome.", no_corpo=True),
         "ativo": Param("boolean", "Atende.", no_corpo=True),
         "dias_semana": Param("array", "Dias em que atende (0 = segunda … 6 = domingo).",
                              no_corpo=True, itens={"type": "integer"}),
         "aceita_site": Param("boolean", "Aceita reserva pelo site.", no_corpo=True),
         "ordem": Param("integer", "Posição na lista.", no_corpo=True)},
        metodo="PUT"),
    Ferramenta(
        "criar_mesa", "Criar uma mesa",
        "Cria uma mesa num salão.",
        "/reservas/mesas",
        {"id_salao": Param("integer", "Salão (de `saloes_e_mesas`).", obrigatorio=True,
                           no_corpo=True),
         "nome": Param("string", "Nome ou número da mesa.", obrigatorio=True, no_corpo=True),
         "lugares": Param("integer", "Lugares confortáveis.", no_corpo=True, minimo=1),
         "capacidade_max": Param("integer", "Máximo, com cadeira extra.", no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "criar_mesas_em_lote", "Criar várias mesas iguais",
        "Cria várias mesas iguais num salão, numeradas em sequência.",
        "/reservas/mesas/em-lote",
        {"id_salao": Param("integer", "Salão.", obrigatorio=True, no_corpo=True),
         "quantidade": Param("integer", "Quantas mesas.", obrigatorio=True, no_corpo=True,
                             minimo=1),
         "lugares": Param("integer", "Lugares confortáveis de cada uma.", no_corpo=True),
         "capacidade_max": Param("integer", "Máximo de cada uma.", no_corpo=True),
         "prefixo": Param("string", "Prefixo do nome (M → M01, M02…).", no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "atualizar_mesa", "Corrigir uma mesa",
        "Corrige uma mesa: nome, lugares, salão ou se está em uso. Só o que for mandado "
        "muda.",
        "/reservas/mesas/{id_mesa}",
        {"id_mesa": Param("integer", "Id (de `saloes_e_mesas`).", obrigatorio=True),
         "nome": Param("string", "Nome.", no_corpo=True),
         "lugares": Param("integer", "Lugares confortáveis.", no_corpo=True),
         "capacidade_max": Param("integer", "Máximo, com cadeira extra.", no_corpo=True),
         "id_salao": Param("integer", "Mudar de salão.", no_corpo=True),
         "ativo": Param("boolean", "Em uso.", no_corpo=True)},
        metodo="PUT"),
    Ferramenta(
        "remover_mesa", "Remover uma mesa",
        "Tira uma mesa do salão.",
        "/reservas/mesas/{id_mesa}",
        {"id_mesa": Param("integer", "Id (de `saloes_e_mesas`).", obrigatorio=True)},
        metodo="DELETE"),

    Ferramenta(
        "painel_de_pedidos", "Painel dos pedidos do cardápio",
        "Quantos pedidos estão esperando resposta, confirmados e para hoje.",
        "/pedidos/painel"),
    Ferramenta(
        "pedidos", "Pedidos",
        "Os pedidos (do site, do WhatsApp, digitados na tela e os orçamentos aprovados), com a fase de cada um.",
        "/pedidos",
        {"situacao": Param("string", "Situação ou fase do pedido.", padrao="abertos",
                           enum=["abertos", "novos", "confirmados", "aguardando_pagamento", "em_producao",
                                 "aguardando_entrega", "saiu", "a_receber", "sem_pdv", "entregues", "recusados",
                                 "todos"]),
         "dia": Param("string", "Dia de entrega/retirada, AAAA-MM-DD."),
         "busca": Param("string", "Nome ou telefone do cliente."),
         "limite": _lim(50, 200), "offset": _OFFSET}),
    Ferramenta(
        "pedido", "Um pedido",
        "Um pedido inteiro: itens, cliente, entrega e pagamento.",
        "/pedidos/{id_pedido}",
        {"id_pedido": Param("integer", "Id do pedido.", obrigatorio=True)}),
    Ferramenta(
        "confirmar_pedido", "Confirmar um pedido",
        "Aceita o pedido do cliente. Ele é avisado.",
        "/pedidos/{id_pedido}/confirmar",
        {"id_pedido": Param("integer", "Id do pedido.", obrigatorio=True),
         "observacao": Param("string", "Recado para o cliente.", no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "recusar_pedido", "Recusar um pedido",
        "Recusa o pedido, com o motivo que o cliente vai ler.",
        "/pedidos/{id_pedido}/recusar",
        {"id_pedido": Param("integer", "Id do pedido.", obrigatorio=True),
         "motivo": Param("string", "Por quê.", obrigatorio=True, no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "cancelar_pedido", "Cancelar um pedido",
        "Cancela um pedido já confirmado, com o motivo.",
        "/pedidos/{id_pedido}/cancelar",
        {"id_pedido": Param("integer", "Id do pedido.", obrigatorio=True),
         "motivo": Param("string", "Por quê.", obrigatorio=True, no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "pedido_lancado_no_pdv", "Marcar o pedido como lançado no PDV",
        "Registra que o pedido foi digitado no caixa, com o número do cupom.",
        "/pedidos/{id_pedido}/lancado-pdv",
        {"id_pedido": Param("integer", "Id do pedido.", obrigatorio=True),
         "cupom": Param("string", "Número do cupom do PDV.", no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "pedido_pago", "Marcar o pedido como pago",
        "Registra o pagamento do pedido.",
        "/pedidos/{id_pedido}/pago",
        {"id_pedido": Param("integer", "Id do pedido.", obrigatorio=True),
         "como": Param("string", "Forma de pagamento.", obrigatorio=True, no_corpo=True,
                       enum=["DINHEIRO", "CARTAO", "PIX", "OUTRO"])},
        metodo="POST"),
    Ferramenta(
        "entregar_pedido", "Marcar o pedido como entregue",
        "Registra que o pedido foi entregue ou retirado. Com saldo em aberto (fora o faturado e o liberado pelo "
        "gerente), só entrega RECEBENDO: informe a forma, e o restante é dado como recebido hoje.",
        "/pedidos/{id_pedido}/entregar",
        {"id_pedido": Param("integer", "Id do pedido.", obrigatorio=True),
         "forma": Param("string", "Forma do pagamento do restante, quando falta receber.", no_corpo=True,
                        enum=["PIX", "CARTAO", "DINHEIRO", "TRANSFERENCIA", "LINK", "BOLETO", "OUTRO"])},
        metodo="POST"),

    # 🔑 **Pedidos → pagamento → OS → entrega pelo conector** (14/12/2026, o que ficou de fora das etapas 2 a 4 do
    # estudo `docs/pedidos-os-estudo.md`; o dono mandou seguir). As mesmas rotas e permissões da tela.
    Ferramenta(
        "receber_do_pedido", "Receber um pagamento do pedido",
        "Dá como recebida uma parte do pedido (sem `id_titulo`, a próxima em aberto: o sinal antes do restante). "
        "Recebido o sinal, a ordem de serviço nasce sozinha.",
        "/pedidos/{id_pedido}/receber",
        {"id_pedido": Param("integer", "Id do pedido.", obrigatorio=True),
         "forma": Param("string", "Forma do pagamento.", obrigatorio=True, no_corpo=True, enum=["PIX", "CARTAO", "DINHEIRO", "TRANSFERENCIA", "LINK", "BOLETO", "OUTRO"]),
         "id_titulo": Param("integer", "A parte (de `pedido`, em `titulos`). Vazio = a próxima.", no_corpo=True),
         "data": Param("string", _DATA + " Dia em que se recebeu (sem ele, hoje; nunca no futuro).", no_corpo=True),
         "observacao": Param("string", "Observação.", no_corpo=True)},
        metodo="POST"),
    # 🔑 220: o crédito do cliente (de pedido cancelado). Devolver fica na tela (é dinheiro saindo; só gerente).
    Ferramenta(
        "creditos_de_clientes", "Créditos de clientes",
        "Quem tem crédito de pedido cancelado (o que pagou virou crédito para o próximo pedido), com os movimentos.",
        "/pedidos/creditos",
        {"busca": Param("string", "Nome ou telefone."),
         "todos": Param("boolean", "Também quem já usou todo o crédito.", padrao=False)}),
    Ferramenta(
        "abater_credito_no_pedido", "Abater o crédito do cliente num pedido",
        "Abate o crédito do cliente nos valores em aberto do pedido (o normal é abater sozinho quando o pedido nasce; "
        "use para pedido que já existia quando o crédito surgiu).",
        "/pedidos/{id_pedido}/usar-credito",
        {"id_pedido": Param("integer", "Id do pedido.", obrigatorio=True)},
        metodo="POST"),
    Ferramenta(
        "liberar_pedido", "Liberar o pedido sem pagamento",
        "Deixa o pedido seguir para a produção sem o sinal, com a justificativa (só gerente). O que falta continua "
        "a receber.",
        "/pedidos/{id_pedido}/liberar",
        {"id_pedido": Param("integer", "Id do pedido.", obrigatorio=True),
         "motivo": Param("string", "Por quê.", obrigatorio=True, no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "pedido_saiu_para_entrega", "Marcar que o pedido saiu para entrega",
        "Registra a saída do pedido de entrega (hora e quem leva). O Entregue continua cobrando o que faltar.",
        "/pedidos/{id_pedido}/saiu",
        {"id_pedido": Param("integer", "Id do pedido.", obrigatorio=True),
         "entregador": Param("string", "Quem leva.", no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "desfazer_saida_do_pedido", "Desfazer a saída para entrega",
        "Volta o pedido de \"saiu para entrega\" (marcado por engano, ou a entrega voltou).",
        "/pedidos/{id_pedido}/voltou",
        {"id_pedido": Param("integer", "Id do pedido.", obrigatorio=True)},
        metodo="POST"),
    Ferramenta(
        "gerar_ordem_de_servico", "Gerar a ordem de serviço do pedido",
        "Gera a OS do pedido que ficou sem (o normal é ela nascer sozinha com o pagamento). Recusa o pedido que "
        "ainda aguarda pagamento.",
        "/pedidos/{id_pedido}/os",
        {"id_pedido": Param("integer", "Id do pedido.", obrigatorio=True)},
        metodo="POST"),
    Ferramenta(
        "ordens_de_servico", "Ordens de serviço",
        "As OS dos pedidos pelo dia de produzir, com o checklist de cada uma (itens por setor e a separação).",
        "/ordens-servico",
        {"de": Param("string", _DATA + " Dia de produzir, a partir de."),
         "ate": Param("string", _DATA + " Dia de produzir, até."),
         "situacao": Param("string", "Quais.", padrao="ativas", enum=["ativas", "abertas", "prontas", "todas"]),
         "busca": Param("string", "Número do pedido ou nome do cliente.")}),
    Ferramenta(
        "ordem_de_servico", "Uma ordem de serviço",
        "Uma OS inteira: o pedido, os itens por setor com o que já foi feito, a separação e a situação do "
        "pagamento (sem valores).",
        "/ordens-servico/{id_os}",
        {"id_os": Param("integer", "Id da OS (de `ordens_de_servico`).", obrigatorio=True)}),
    Ferramenta(
        "producao_dos_pedidos_por_produto", "Produção dos pedidos por produto",
        "O mesmo produto de várias OS numa linha só (produz uma vez), com a capacidade do dia quando cadastrada.",
        "/ordens-servico/por-produto",
        {"de": Param("string", _DATA + " Dia de produzir, a partir de."),
         "ate": Param("string", _DATA + " Dia de produzir, até."),
         "id_setor": Param("integer", "Só este setor (de `setores`).")}),
    Ferramenta(
        "marcar_ordem_de_servico", "Marcar linhas do checklist da OS",
        "Marca (ou desmarca) linhas do checklist. Com tudo marcado a OS fica pronta e o pedido passa a aguardar a "
        "entrega. Os ids são das linhas (em `ordem_de_servico`, ou os `ids` de uma linha de "
        "`producao_dos_pedidos_por_produto`, que marcam todas as OS daquele produto).",
        "/ordens-servico/marcar",
        {"ids": Param("array", "As linhas.", obrigatorio=True, no_corpo=True, itens={"type": "integer"}),
         "feito": Param("boolean", "true marca, false desmarca.", padrao=True, no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "alterar_ordem_de_servico", "Mudar o dia de produzir da OS",
        "Troca o dia de produzir e a observação da OS.",
        "/ordens-servico/{id_os}",
        {"id_os": Param("integer", "Id da OS.", obrigatorio=True),
         "produzir_em": Param("string", _DATA + " Dia de produzir.", obrigatorio=True, no_corpo=True),
         "observacao": Param("string", "Observação da OS.", no_corpo=True)},
        metodo="PUT"),
    Ferramenta(
        "capacidade_de_producao", "Capacidade de produção por dia",
        "Quanto a casa dá conta de produzir por dia de cada produto, para os pedidos (só avisa, não trava).",
        "/ordens-servico/capacidade"),
    Ferramenta(
        "definir_capacidade_de_producao", "Definir a capacidade de um produto",
        "Grava quanto a casa dá conta de produzir por dia deste produto. Sem quantidade, tira o limite.",
        "/ordens-servico/capacidade",
        {"id_produto": Param("integer", "O produto.", obrigatorio=True, no_corpo=True),
         "quantidade": Param("number", "Quanto por dia, na unidade do produto. Vazio = sem limite.", no_corpo=True)},
        metodo="PUT"),
    Ferramenta(
        "titulos_a_receber", "Títulos a receber",
        "O contas a receber geral: as partes dos pedidos (sinal, restante, total, faturado) e os lançados à mão. "
        "⚠️ Não é o consumo da equipe (esse é `contas_a_receber`).",
        "/contas-receber",
        {"situacao": Param("string", "Quais.", padrao="abertos",
                           enum=["abertos", "vencidos", "hoje", "recebidos", "cancelados", "todos"]),
         "de": Param("string", _DATA + " Vencimento (em recebidos, o dia do recebimento) a partir de."),
         "ate": Param("string", _DATA + " Até."),
         "busca": Param("string", "Descrição, cliente, telefone ou número do pedido."),
         "origem": Param("string", "Só os de pedido ou só os lançados à mão.", enum=["PEDIDO", "MANUAL"]),
         "limite": _lim(50, 500), "offset": _OFFSET}),
    Ferramenta(
        "resumo_titulos_a_receber", "Resumo dos títulos a receber",
        "Quanto há a receber: vencido, vencendo hoje, nos próximos 7 dias, tudo em aberto e o recebido no mês.",
        "/contas-receber/resumo"),
    Ferramenta(
        "lancar_titulo_a_receber", "Lançar um título a receber",
        "Lança à mão um valor a receber (fora de pedido): aluguel do salão, evento, empresa que paga depois.",
        "/contas-receber",
        {"cliente": Param("string", "Quem paga.", no_corpo=True),
         "descricao": Param("string", "O que é.", obrigatorio=True, no_corpo=True),
         "valor": Param("number", "Valor, em reais.", obrigatorio=True, no_corpo=True),
         "vencimento": Param("string", _DATA, obrigatorio=True, no_corpo=True),
         "forma_prevista": Param("string", "Como deve pagar.", no_corpo=True, enum=["PIX", "CARTAO", "DINHEIRO", "TRANSFERENCIA", "LINK", "BOLETO", "OUTRO"]),
         "observacao": Param("string", "Observação.", no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "receber_titulos", "Receber títulos",
        "Dá títulos como recebidos (forma e dia). Título de pedido recebido conta no pedido (e pode fazer nascer "
        "a OS).",
        "/contas-receber/receber",
        {"ids": Param("array", "Os títulos.", obrigatorio=True, no_corpo=True, itens={"type": "integer"}),
         "forma": Param("string", "Forma do pagamento.", obrigatorio=True, no_corpo=True, enum=["PIX", "CARTAO", "DINHEIRO", "TRANSFERENCIA", "LINK", "BOLETO", "OUTRO"]),
         "data": Param("string", _DATA + " Sem ele, hoje; nunca no futuro.", no_corpo=True),
         "observacao": Param("string", "Observação.", no_corpo=True)},
        metodo="POST"),

    Ferramenta(
        "painel_de_fidelidade", "Painel da fidelidade",
        "Quantos participantes, selos dados e prêmios ganhos e entregues.",
        "/fidelidade/painel/resumo"),
    Ferramenta(
        "participantes_da_fidelidade", "Participantes da fidelidade",
        "Quem tem cartão de fidelidade, com os selos de cada um.",
        "/fidelidade/participantes",
        {"busca": Param("string", "Nome ou telefone."),
         "limite": _lim(50, 200), "offset": _OFFSET}),
    Ferramenta(
        "participante_da_fidelidade", "Um participante da fidelidade",
        "O cartão de uma pessoa: selos, visitas e prêmios.",
        "/fidelidade/participantes/{id_cliente}",
        {"id_cliente": Param("integer", "Id do cliente.", obrigatorio=True)}),
    Ferramenta(
        "premios_da_fidelidade", "Prêmios da fidelidade",
        "Os prêmios ganhos: a entregar, entregues e vencidos.",
        "/fidelidade/premios",
        {"status": Param("string", "Situação do prêmio."),
         "busca": Param("string", "Nome, telefone ou código."),
         "limite": _lim(50, 200), "offset": _OFFSET}),
    Ferramenta(
        "dar_selos", "Dar ou tirar selos de um participante",
        "Acerta os selos do cartão de alguém à mão (positivo dá, negativo tira), com o "
        "motivo — fica registrado quem fez.",
        "/fidelidade/participantes/{id_cliente}/selos",
        {"id_cliente": Param("integer", "Id do cliente.", obrigatorio=True),
         "selos": Param("integer", "Quantos selos (negativo tira).", obrigatorio=True,
                        no_corpo=True),
         "motivo": Param("string", "Por quê.", obrigatorio=True, no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "entregar_premio", "Entregar um prêmio da fidelidade",
        "Dá baixa no prêmio pelo código que o cliente mostra.",
        "/fidelidade/premios/entregar",
        {"codigo": Param("string", "O código do prêmio.", obrigatorio=True, no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "prorrogar_premio", "Mudar o vencimento de um prêmio",
        "Altera a data até quando o prêmio pode ser retirado.",
        "/fidelidade/premios/{id_premio}/vencimento",
        {"id_premio": Param("integer", "Id (de `premios_da_fidelidade`).", obrigatorio=True),
         "vence_em": Param("string", "Nova data, AAAA-MM-DD.", obrigatorio=True,
                           no_corpo=True)},
        metodo="PUT"),

    Ferramenta(
        "catalogos", "Catálogos do site",
        "Os cardápios e catálogos que o site do cliente apresenta.",
        "/catalogos",
        {"situacao": Param("string", "RASCUNHO, ATIVO ou INATIVO.")}),
    Ferramenta(
        "catalogo", "Um catálogo",
        "O cadastro de um catálogo: nome, período de publicação e lojas.",
        "/catalogos/{id_catalogo}",
        {"id_catalogo": Param("integer", "Id (de `catalogos`).", obrigatorio=True)}),
    Ferramenta(
        "conteudo_do_catalogo", "O que um catálogo mostra",
        "As seções (categorias e subcategorias) de um catálogo e os produtos de cada uma.",
        "/catalogos/{id_catalogo}/conteudo",
        {"id_catalogo": Param("integer", "Id (de `catalogos`).", obrigatorio=True)}),
    Ferramenta(
        "produtos_para_o_catalogo", "Produtos que podem ir ao catálogo",
        "Os produtos que podem ser postos num catálogo.",
        "/catalogos/produtos-disponiveis",
        {"busca": Param("string", "Nome do produto.")}),
    Ferramenta(
        "criar_catalogo", "Criar um catálogo",
        "Cria um catálogo, em RASCUNHO. Ele só aparece no site quando a situação vira "
        "ATIVO (`atualizar_catalogo`).",
        "/catalogos",
        {"nome": Param("string", "Nome do catálogo.", obrigatorio=True, no_corpo=True),
         # ⚠️ OBRIGATÓRIO, e não "padrão PRODUTOS": o padrão do esquema é só um aviso
         # ao modelo, não vai no corpo — e a rota, sem o campo, cria o catálogo como
         # PDF, que não aceita seção nem produto. Pelo conector o arquivo nem sobe.
         "origem": Param("string", "PRODUTOS = montado aqui, com seções e produtos (é o "
                                   "que o conector consegue montar). PDF = um arquivo, "
                                   "que só se envia pela tela.", obrigatorio=True,
                         no_corpo=True, enum=["PRODUTOS", "PDF"]),
         "publica_de": Param("string", "Entra no ar em AAAA-MM-DD.", no_corpo=True),
         "publica_ate": Param("string", "Sai do ar em AAAA-MM-DD.", no_corpo=True),
         "observacao": Param("string", "Recado interno.", no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "atualizar_catalogo", "Corrigir ou publicar um catálogo",
        "Corrige um catálogo: nome, período e situação. ⚠️ `situacao: ATIVO` põe o "
        "catálogo NO SITE, à vista do cliente — confirme antes.",
        "/catalogos/{id_catalogo}",
        {"id_catalogo": Param("integer", "Id (de `catalogos`).", obrigatorio=True),
         "nome": Param("string", "Nome.", no_corpo=True),
         "situacao": Param("string", "Situação.", no_corpo=True,
                           enum=["RASCUNHO", "ATIVO", "INATIVO"]),
         "publica_de": Param("string", "Entra no ar em AAAA-MM-DD.", no_corpo=True),
         "publica_ate": Param("string", "Sai do ar em AAAA-MM-DD.", no_corpo=True),
         "observacao": Param("string", "Recado interno.", no_corpo=True)},
        metodo="PUT"),
    Ferramenta(
        "remover_catalogo", "Remover um catálogo",
        "Apaga um catálogo. Só rascunho sai; o que já foi ao ar se inativa.",
        "/catalogos/{id_catalogo}",
        {"id_catalogo": Param("integer", "Id (de `catalogos`).", obrigatorio=True)},
        metodo="DELETE"),
    Ferramenta(
        "criar_secao_do_catalogo", "Criar uma seção do catálogo",
        "Cria uma seção (categoria) dentro de um catálogo: Entradas, Bebidas.",
        "/catalogos/{id_catalogo}/categorias",
        {"id_catalogo": Param("integer", "Id do catálogo.", obrigatorio=True),
         "nome": Param("string", "Nome da seção.", obrigatorio=True, no_corpo=True),
         "descricao": Param("string", "Texto que aparece abaixo do nome.", no_corpo=True),
         "ordem": Param("integer", "Posição.", no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "atualizar_secao_do_catalogo", "Corrigir uma seção do catálogo",
        "Regrava o nome, o texto e a posição de uma seção.",
        "/catalogos/categorias/{id_categoria}",
        {"id_categoria": Param("integer", "Id da seção (de `conteudo_do_catalogo`).",
                               obrigatorio=True),
         "nome": Param("string", "Nome da seção.", obrigatorio=True, no_corpo=True),
         "descricao": Param("string", "Texto abaixo do nome.", no_corpo=True),
         "ordem": Param("integer", "Posição.", no_corpo=True)},
        metodo="PUT"),
    Ferramenta(
        "remover_secao_do_catalogo", "Remover uma seção do catálogo",
        "Tira uma seção do catálogo, com os itens dela.",
        "/catalogos/categorias/{id_categoria}",
        {"id_categoria": Param("integer", "Id da seção.", obrigatorio=True)},
        metodo="DELETE"),
    Ferramenta(
        "criar_subsecao_do_catalogo", "Criar uma subseção do catálogo",
        "Cria uma subseção dentro de uma seção do catálogo.",
        "/catalogos/categorias/{id_categoria}/subcategorias",
        {"id_categoria": Param("integer", "Id da seção.", obrigatorio=True),
         "nome": Param("string", "Nome da subseção.", obrigatorio=True, no_corpo=True),
         "descricao": Param("string", "Texto abaixo do nome.", no_corpo=True),
         "ordem": Param("integer", "Posição.", no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "por_produto_no_catalogo", "Pôr um produto no catálogo",
        "Põe um produto numa seção do catálogo (de `produtos_para_o_catalogo`).",
        "/catalogos/categorias/{id_categoria}/itens",
        {"id_categoria": Param("integer", "Id da seção.", obrigatorio=True),
         "id_produto": Param("integer", "Produto.", obrigatorio=True, no_corpo=True),
         "id_subcategoria": Param("integer", "Subseção, se houver.", no_corpo=True),
         "ordem": Param("integer", "Posição.", no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "tirar_produto_do_catalogo", "Tirar um produto do catálogo",
        "Tira um item do catálogo. O produto continua no cadastro.",
        "/catalogos/itens/{id_item}",
        {"id_item": Param("integer", "Id do item (de `conteudo_do_catalogo`).",
                          obrigatorio=True)},
        metodo="DELETE"),

    # ------------------------------------- fotos e informações do catálogo (03/12/2026)
    # 🔑 Pedido do dono: "liberar o cadastro de fotos e outras informações do catálogo de
    # produtos via mcp". O que o cliente vê de um prato mora no PRODUTO (foto, nome no
    # cardápio, texto, restrições, adicionais — o mesmo em todos os catálogos); o que é do
    # catálogo (destaque, esgotado, seção, ordem, foto da seção) mora no item ou na seção.
    # ⚠️ Vídeo fica FORA: a conversão (ffmpeg, até 15 s) é da tela.
    Ferramenta(
        "enviar_foto_do_produto", "Gravar a foto do produto (a do cardápio)",
        "Grava a foto do produto — a que o cliente vê no cardápio do site e no Cardápio Vivo, "
        "em todos os catálogos (substitui a que houver). 🔑 PREFIRA `imagem_url`: um link "
        "https da imagem (link de compartilhamento do Google Drive \"qualquer pessoa com o "
        "link\" serve); o servidor baixa, confere e reduz para 1200 px. Devolve a `foto_url` "
        "gravada. Use `imagem_base64` só se não houver link. " + _COMO_BASE64 +
        " Para muitas fotos de uma vez, use `previa_fotos_em_lote`. "
        "Na tela: Produtos → o produto → aba Catálogo.",
        "/produtos/{id_produto}/foto-base64",
        {"id_produto": Param("integer", "Id do produto (de `buscar_produtos`).",
                             obrigatorio=True),
         "imagem_url": Param("string", "Link https da imagem (JPG, PNG ou WEBP, até 15 MB; "
                                       "acima de 1200 px ou 2 MB é reduzida). Aceita link do "
                                       "Google Drive. Use este OU `imagem_base64`.",
                             no_corpo=True),
         "imagem_base64": Param("string", "A imagem em base64 (PNG, JPG ou WEBP, até 2 MB), "
                                          "se não houver link. Aceita o prefixo "
                                          "data:image/...;base64,.", no_corpo=True),
         "nome_arquivo": _NOME_ARQUIVO},
        metodo="PUT"),
    # 🔑 (04/12/2026) Fotos em lote pelo nome do arquivo: prévia e gravação separadas.
    Ferramenta(
        "previa_fotos_em_lote", "Prévia: fotos de produto em lote, pelo nome do arquivo",
        "Lê uma pasta do Google Drive (compartilhada como \"qualquer pessoa com o link\") ou "
        "um ZIP e liga cada foto ao produto de mesmo nome (ignora acentos, maiúsculas e a "
        "extensão: `CROISSANT CREAM.jpg` → produto CROISSANT CREAM; vale também o nome no "
        "cardápio e o código). Não grava nada. Situação de cada arquivo: `nova` (produto sem "
        "foto), `substitui` (já tem foto), `sem_produto`, `varios` (mais de um — veja "
        "`candidatos`) e `repetido` (dois arquivos no mesmo produto). Mostre o resumo à "
        "pessoa, resolva `varios`/`sem_produto` com `escolhas` se ela souber qual é, e grave "
        "com `importar_fotos_em_lote` depois do ok.",
        "/produtos/fotos-em-lote/previa",
        {"link": Param("string", "Link da pasta do Google Drive ou do arquivo ZIP (https).",
                       obrigatorio=True, no_corpo=True),
         "id_catalogo": Param("integer", "Opcional: desempata nomes repetidos pelo produto "
                                         "que está neste catálogo (de `catalogos`).",
                              no_corpo=True),
         "escolhas": Param("array", "Opcional: decide na mão o produto de um arquivo.",
                           no_corpo=True, itens=_ESCOLHA_DO_LOTE)},
        metodo="POST"),
    Ferramenta(
        "importar_fotos_em_lote", "Gravar fotos de produto em lote, pelo nome do arquivo",
        "Grava as fotos que a `previa_fotos_em_lote` ligou a um produto só. ⚠️ Mostre a "
        "prévia e tenha o ok da pessoa ANTES. Com `pular_com_foto` (padrão true) não troca "
        "foto que o produto já tem. `varios`, `sem_produto` e `repetido` nunca gravam, a não "
        "ser pelas `escolhas`. Para no limite de tempo: se vier `restantes`, chame de novo com "
        "`arquivos` = essa lista. Devolve a `foto_url` de cada gravada.",
        "/produtos/fotos-em-lote/gravar",
        {"link": Param("string", "O mesmo link da prévia.", obrigatorio=True, no_corpo=True),
         "pular_com_foto": Param("boolean", "Pular os produtos que já têm foto.", padrao=True,
                                 no_corpo=True),
         "arquivos": Param("array", "Opcional: só estes arquivos (os `restantes`).",
                           no_corpo=True, itens={"type": "string"}),
         "id_catalogo": Param("integer", "O mesmo da prévia, se usou.", no_corpo=True),
         "escolhas": Param("array", "As mesmas da prévia, se usou.", no_corpo=True,
                           itens=_ESCOLHA_DO_LOTE)},
        metodo="POST"),
    Ferramenta(
        "remover_foto_do_produto", "Tirar a foto do produto",
        "Apaga a foto do produto; o cardápio passa a mostrá-lo sem imagem.",
        "/produtos/{id_produto}/foto",
        {"id_produto": Param("integer", "Id do produto.", obrigatorio=True)},
        metodo="DELETE"),
    Ferramenta(
        "cardapio_do_produto", "O que o cardápio mostra de um produto",
        "Restrições (vegano, sem glúten, sem lactose), adicionais e vídeo do produto. A foto, "
        "o nome no cardápio e a informação adicional vêm em `detalhe_produto`.",
        "/produtos/{id_produto}/cardapio",
        {"id_produto": Param("integer", "Id do produto.", obrigatorio=True)}),
    Ferramenta(
        "gravar_restricoes_do_produto", "Marcar vegano, sem glúten, sem lactose",
        "Grava as restrições alimentares do produto, que o cardápio mostra como selo. "
        "⚠️ Substitui a lista: mande TODAS as que valem (lista vazia tira todas).",
        "/produtos/{id_produto}/restricoes",
        {"id_produto": Param("integer", "Id do produto.", obrigatorio=True),
         "restricoes": Param("array", "As que valem.", obrigatorio=True, no_corpo=True,
                             itens={"type": "string",
                                    "enum": ["VEGANO", "SEM_GLUTEN", "SEM_LACTOSE"]})},
        metodo="PUT"),
    Ferramenta(
        "gravar_adicionais_do_produto", "Gravar os adicionais do produto",
        "Grava os grupos de adicionais que o cliente escolhe no pedido pelo cardápio "
        "(\"Escolha o pão\", \"Extras\"). ⚠️ Substitui TODOS os grupos, na ordem enviada: "
        "leia `cardapio_do_produto` antes e mande os que ficam. Opção ligada a um produto "
        "da casa usa o preço dele. Até 15 grupos, 40 opções por grupo.",
        "/produtos/{id_produto}/adicionais",
        {"id_produto": Param("integer", "Id do produto.", obrigatorio=True),
         "grupos": Param("array", "Os grupos, na ordem.", obrigatorio=True, no_corpo=True,
                         itens=_GRUPO_ADICIONAL)},
        metodo="PUT", corpo_lista="grupos"),
    Ferramenta(
        "enviar_foto_da_secao", "Gravar a foto de uma seção do catálogo",
        "Grava a foto de uma seção (categoria) ou subseção do catálogo (substitui a que "
        "houver). " + _COMO_BASE64,
        "/catalogos/secoes/{tipo}/{id_secao}/foto-base64",
        {"tipo": Param("string", "categoria (seção) ou subcategoria (subseção).",
                       obrigatorio=True, enum=["categoria", "subcategoria"]),
         "id_secao": Param("integer", "Id (de `conteudo_do_catalogo`).", obrigatorio=True),
         "imagem_base64": _IMAGEM_BASE64, "nome_arquivo": _NOME_ARQUIVO},
        metodo="PUT"),
    Ferramenta(
        "remover_foto_da_secao", "Tirar a foto de uma seção do catálogo",
        "Apaga a foto da seção ou subseção.",
        "/catalogos/secoes/{tipo}/{id_secao}/foto",
        {"tipo": Param("string", "categoria ou subcategoria.", obrigatorio=True,
                       enum=["categoria", "subcategoria"]),
         "id_secao": Param("integer", "Id da seção.", obrigatorio=True)},
        metodo="DELETE"),
    Ferramenta(
        "atualizar_subsecao_do_catalogo", "Corrigir uma subseção do catálogo",
        "Regrava o nome, o texto e a posição de uma subseção.",
        "/catalogos/subcategorias/{id_sub}",
        {"id_sub": Param("integer", "Id da subseção (de `conteudo_do_catalogo`).",
                         obrigatorio=True),
         "nome": Param("string", "Nome da subseção.", obrigatorio=True, no_corpo=True),
         "descricao": Param("string", "Texto abaixo do nome.", no_corpo=True),
         "ordem": Param("integer", "Posição.", no_corpo=True)},
        metodo="PUT"),
    Ferramenta(
        "remover_subsecao_do_catalogo", "Remover uma subseção do catálogo",
        "Tira uma subseção do catálogo, com os itens dela.",
        "/catalogos/subcategorias/{id_sub}",
        {"id_sub": Param("integer", "Id da subseção.", obrigatorio=True)},
        metodo="DELETE"),
    Ferramenta(
        "marcar_item_do_catalogo", "Destaque e esgotado de um item do catálogo",
        "Marca um item NESTE catálogo: destaque, esgotado (e quando volta), objetivo e "
        "nível de margem. Só o que for mandado muda. ⚠️ Num catálogo ativo, aparece no site "
        "na hora.",
        "/catalogos/itens/{id_item}/marcas",
        {"id_item": Param("integer", "Id do item (de `conteudo_do_catalogo`).",
                          obrigatorio=True),
         "destaque": Param("boolean", "Em destaque.", no_corpo=True),
         "esgotado": Param("boolean", "Esgotado.", no_corpo=True),
         "esgotado_volta": Param("string", "Ao marcar esgotado: AMANHA (volta às 4h do dia "
                                           "seguinte) ou MANUAL (até alguém tirar).",
                                 no_corpo=True, enum=["AMANHA", "MANUAL"]),
         "objetivo": Param("string", "Objetivo do item; vazio limpa.", no_corpo=True,
                           enum=["AUMENTAR_VENDA", "GIRAR_ESTOQUE", "LANCAMENTO", "MANTER",
                                 ""]),
         "margem_nivel": Param("string", "Nível de margem; vazio volta ao calculado.",
                               no_corpo=True, enum=["ALTA", "MEDIA", "BAIXA", ""])},
        metodo="PUT"),
    Ferramenta(
        "mover_item_do_catalogo", "Levar um item para outra seção",
        "Leva o item para outra seção ou subseção do MESMO catálogo, com destaque, esgotado "
        "e objetivo junto.",
        "/catalogos/itens/{id_item}/lugar",
        {"id_item": Param("integer", "Id do item.", obrigatorio=True),
         "id_categoria": Param("integer", "Seção de destino.", obrigatorio=True,
                               no_corpo=True),
         "id_subcategoria": Param("integer", "Subseção de destino (sem ela, direto na "
                                             "seção).", no_corpo=True)},
        metodo="PUT"),
    Ferramenta(
        "reordenar_itens_do_catalogo", "Mudar a ordem dos itens do catálogo",
        "Grava a posição de cada item mandado (os outros não mudam).",
        "/catalogos/itens/ordem",
        {"itens": Param("array", "Pares id do item + nova posição (0 a 999).",
                        obrigatorio=True, no_corpo=True,
                        itens={"type": "object",
                               "properties": {"id": {"type": "integer"},
                                              "ordem": {"type": "integer"}},
                               "required": ["id", "ordem"]})},
        metodo="PUT", corpo_lista="itens"),
    Ferramenta(
        "horario_da_secao", "Em que dias e horário uma seção aparece",
        "Define quando a seção aparece no Cardápio Vivo (\"Café da manhã: 7h às 11h\"). "
        "Tudo vazio = sempre.",
        "/catalogos/secoes/{tipo}/{id_secao}/exibicao",
        {"tipo": Param("string", "categoria ou subcategoria.", obrigatorio=True,
                       enum=["categoria", "subcategoria"]),
         "id_secao": Param("integer", "Id da seção.", obrigatorio=True),
         "dias": Param("array", "Dias da semana, 1 (segunda) a 7 (domingo).", no_corpo=True,
                       itens={"type": "integer", "minimum": 1, "maximum": 7}),
         "hora_de": Param("string", "Começa às HH:MM.", no_corpo=True),
         "hora_ate": Param("string", "Termina às HH:MM.", no_corpo=True),
         "horario_especial": Param("boolean", "Marca de horário especial.", no_corpo=True)},
        metodo="PUT"),
    Ferramenta(
        "criar_item_de_escolha", "Criar um item de escolha no catálogo",
        "Cria um item em que o cliente escolhe UMA das opções (\"Chocolate quente → preto "
        "ou branco\"). Cada opção é um produto da casa (de `produtos_para_o_catalogo`).",
        "/catalogos/categorias/{id_categoria}/escolhas",
        {"id_categoria": Param("integer", "Id da seção.", obrigatorio=True),
         "nome": Param("string", "Nome do item.", obrigatorio=True, no_corpo=True),
         "descricao": Param("string", "Texto para o cliente.", no_corpo=True),
         "id_subcategoria": Param("integer", "Subseção, se houver.", no_corpo=True),
         "opcoes": Param("array", "De 2 a 30 opções, na ordem.", obrigatorio=True,
                         no_corpo=True, itens={
                             "type": "object",
                             "properties": {"id_produto": {"type": "integer"},
                                            "rotulo": {"type": "string",
                                                       "description": "Rótulo curto."}},
                             "required": ["id_produto"]}),
         "nao_cobrar": Param("boolean", "A opção escolhida sai de graça.", no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "atualizar_item_de_escolha", "Corrigir um item de escolha",
        "Regrava nome, texto e opções de um item de escolha. ⚠️ `opcoes` substitui a lista "
        "inteira. Não muda de seção (isso é `mover_item_do_catalogo`).",
        "/catalogos/itens/{id_item}/escolha",
        {"id_item": Param("integer", "Id do item.", obrigatorio=True),
         "nome": Param("string", "Nome do item.", obrigatorio=True, no_corpo=True),
         "descricao": Param("string", "Texto para o cliente.", no_corpo=True),
         "id_subcategoria": Param("integer", "Subseção.", no_corpo=True),
         "opcoes": Param("array", "TODAS as opções (2 a 30).", obrigatorio=True,
                         no_corpo=True, itens={
                             "type": "object",
                             "properties": {"id_produto": {"type": "integer"},
                                            "rotulo": {"type": "string"}},
                             "required": ["id_produto"]}),
         "nao_cobrar": Param("boolean", "A opção escolhida sai de graça.", no_corpo=True)},
        metodo="PUT"),
    Ferramenta(
        "enviar_foto_do_item_de_escolha", "Gravar a foto de um item de escolha",
        "Grava a foto de um item de ESCOLHA do catálogo. ⚠️ Prato comum usa a foto do "
        "produto (`enviar_foto_do_produto`). " + _COMO_BASE64,
        "/catalogos/itens/{id_item}/foto-base64",
        {"id_item": Param("integer", "Id do item de escolha.", obrigatorio=True),
         "imagem_base64": _IMAGEM_BASE64, "nome_arquivo": _NOME_ARQUIVO},
        metodo="PUT"),

    # ------------------------------------------- lote 2: cadastros de apoio
    # 🔑 Segundo lote do pedido de 09/10/2026. As tabelas que o produto usa — categoria,
    # setor, prateleira, fornecedor, unidade — e três campos do próprio produto que
    # tinham rota e não tinham ferramenta.
    # ⚠️ `integrado_pdv` fica FORA de categorias e setores: marcar ali cria pendência
    # de envio ao PDV, e o que vai ao caixa continua sendo decidido na tela.
    Ferramenta(
        "criar_categoria", "Criar categoria",
        "Cria uma categoria de produtos. ⚠️ Confira antes em `categorias` se ela já "
        "existe com outro nome.",
        "/categorias",
        {"nome": Param("string", "Nome da categoria.", obrigatorio=True, no_corpo=True),
         "tipo": Param("string", "De que tipo de produto ela é (opcional: a categoria "
                       "pode servir a vários tipos).", no_corpo=True, enum=list(TIPOS)),
         "id_pai": Param("integer", "Categoria-mãe, para criar uma subcategoria.",
                         no_corpo=True),
         "ordem": Param("integer", "Posição na lista.", no_corpo=True),
         "descricao": Param("string", "Exemplos / abrangência: a dica que aparece no cadastro do produto.", no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "atualizar_categoria", "Corrigir uma categoria",
        "Corrige uma categoria: só o que for mandado muda. `ativo: false` desativa.",
        "/categorias/{id_categoria}",
        {"id_categoria": Param("integer", "Id (de `categorias`).", obrigatorio=True),
         "nome": Param("string", "Nome.", no_corpo=True),
         "tipo": Param("string", "Tipo de produto.", no_corpo=True, enum=list(TIPOS)),
         "id_pai": Param("integer", "Categoria-mãe.", no_corpo=True),
         "ordem": Param("integer", "Posição na lista.", no_corpo=True),
         "ativo": Param("boolean", "Em uso.", no_corpo=True),
         "descricao": Param("string", "Exemplos / abrangência: a dica que aparece no cadastro do produto.", no_corpo=True)},
        metodo="PUT"),
    Ferramenta(
        "remover_categoria", "Remover uma categoria",
        "Tira a categoria: a que tem produto é só DESATIVADA, a vazia é apagada. Recusa "
        "quando há subcategorias.",
        "/categorias/{id_categoria}",
        {"id_categoria": Param("integer", "Id (de `categorias`).", obrigatorio=True)},
        metodo="DELETE"),
    Ferramenta(
        "criar_setor", "Criar setor",
        "Cria um setor da casa (Cozinha, Bar, Confeitaria).",
        "/setores",
        {"nome": Param("string", "Nome do setor.", obrigatorio=True, no_corpo=True),
         "cor": Param("string", "Cor em hexadecimal (#2f6b4f).", no_corpo=True),
         "ordem": Param("integer", "Posição na lista.", no_corpo=True),
         "descricao": Param("string", "Uso previsto: a dica que aparece no cadastro do produto.", no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "atualizar_setor", "Corrigir um setor",
        "Corrige um setor: só o que for mandado muda. `ativo: false` desativa.",
        "/setores/{id_setor}",
        {"id_setor": Param("integer", "Id (de `setores`).", obrigatorio=True),
         "nome": Param("string", "Nome.", no_corpo=True),
         "cor": Param("string", "Cor em hexadecimal.", no_corpo=True),
         "ordem": Param("integer", "Posição na lista.", no_corpo=True),
         "ativo": Param("boolean", "Em uso.", no_corpo=True),
         "descricao": Param("string", "Uso previsto: a dica que aparece no cadastro do produto.", no_corpo=True)},
        metodo="PUT"),
    Ferramenta(
        "remover_setor", "Remover um setor",
        "Tira o setor: o que está em uso é só DESATIVADO, o vazio é apagado.",
        "/setores/{id_setor}",
        {"id_setor": Param("integer", "Id (de `setores`).", obrigatorio=True)},
        metodo="DELETE"),
    Ferramenta(
        "criar_local", "Criar prateleira de estoque",
        "Cria um local de estoque (prateleira, câmara, canto de um setor) na loja.",
        "/locais",
        {"nome": Param("string", "Nome do local.", obrigatorio=True, no_corpo=True),
         "tipo": Param("string", "Como conserva.", padrao="SECO", no_corpo=True,
                       enum=["SECO", "RESFRIADO", "CONGELADO", "BAR"]),
         "id_setor": Param("integer", "Setor a que pertence (de `setores`); sem ele, é "
                                      "estoque geral.", no_corpo=True),
         "principal": Param("boolean", "É o local padrão da loja.", no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "atualizar_local", "Corrigir uma prateleira",
        "Corrige um local de estoque: só o que for mandado muda. `ativo: false` desativa.",
        "/locais/{id_local}",
        {"id_local": Param("integer", "Id (de `locais`).", obrigatorio=True),
         "nome": Param("string", "Nome.", no_corpo=True),
         "tipo": Param("string", "Como conserva.", no_corpo=True,
                       enum=["SECO", "RESFRIADO", "CONGELADO", "BAR"]),
         "id_setor": Param("integer", "Setor a que pertence.", no_corpo=True),
         "principal": Param("boolean", "É o local padrão da loja.", no_corpo=True),
         "ativo": Param("boolean", "Em uso.", no_corpo=True)},
        metodo="PUT"),
    Ferramenta(
        "desativar_local", "Desativar uma prateleira",
        "Desativa um local de estoque. O saldo e o histórico dele continuam existindo.",
        "/locais/{id_local}",
        {"id_local": Param("integer", "Id (de `locais`).", obrigatorio=True)},
        metodo="DELETE"),
    Ferramenta(
        "criar_fornecedor", "Cadastrar fornecedor ou pessoa",
        "Cadastra um fornecedor (ou uma pessoa da casa, com `fornecedor: false`). "
        "⚠️ Procure antes em `buscar_pessoas`, pelo nome e pelo CNPJ.",
        "/fornecedores",
        {"nome": Param("string", "Razão social ou nome.", obrigatorio=True, no_corpo=True),
         "nome_fantasia": Param("string", "Nome fantasia.", no_corpo=True),
         "cnpj": Param("string", "CNPJ ou CPF.", no_corpo=True),
         "email": Param("string", "E-mail.", no_corpo=True),
         "telefone": Param("string", "Telefone.", no_corpo=True),
         "whatsapp": Param("string", "WhatsApp.", no_corpo=True),
         "contato": Param("string", "Com quem falar.", no_corpo=True),
         "cidade": Param("string", "Cidade.", no_corpo=True),
         "uf": Param("string", "UF, duas letras.", no_corpo=True),
         "prazo_entrega_dias": Param("integer", "Dias entre pedir e receber.", no_corpo=True),
         "dias_entrega": Param("string", "Dias em que entrega (seg,qui).", no_corpo=True),
         "pedido_minimo": Param("number", "Pedido mínimo, em reais.", no_corpo=True),
         "observacao": Param("string", "Recado interno.", no_corpo=True),
         "fornecedor": Param("boolean", "É fornecedor (true) ou só pessoa da casa.",
                             padrao=True, no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "atualizar_fornecedor", "Corrigir fornecedor ou pessoa",
        "Corrige o cadastro: só o que for mandado muda. `ativo: false` desativa.",
        "/fornecedores/{id_fornecedor}",
        {"id_fornecedor": Param("integer", "Id (de `buscar_pessoas`).", obrigatorio=True),
         "nome": Param("string", "Razão social ou nome.", no_corpo=True),
         "nome_fantasia": Param("string", "Nome fantasia.", no_corpo=True),
         "cnpj": Param("string", "CNPJ ou CPF.", no_corpo=True),
         "email": Param("string", "E-mail.", no_corpo=True),
         "telefone": Param("string", "Telefone.", no_corpo=True),
         "whatsapp": Param("string", "WhatsApp.", no_corpo=True),
         "contato": Param("string", "Com quem falar.", no_corpo=True),
         "cidade": Param("string", "Cidade.", no_corpo=True),
         "uf": Param("string", "UF, duas letras.", no_corpo=True),
         "prazo_entrega_dias": Param("integer", "Dias entre pedir e receber.", no_corpo=True),
         "dias_entrega": Param("string", "Dias em que entrega (seg,qui).", no_corpo=True),
         "pedido_minimo": Param("number", "Pedido mínimo, em reais.", no_corpo=True),
         "observacao": Param("string", "Recado interno.", no_corpo=True),
         "ativo": Param("boolean", "Em uso.", no_corpo=True)},
        metodo="PUT"),
    Ferramenta(
        "desativar_fornecedor", "Desativar fornecedor ou pessoa",
        "Desativa o cadastro. As notas e o histórico dele continuam existindo.",
        "/fornecedores/{id_fornecedor}",
        {"id_fornecedor": Param("integer", "Id (de `buscar_pessoas`).", obrigatorio=True)},
        metodo="DELETE"),
    Ferramenta(
        "criar_unidade_de_medida", "Criar unidade de medida",
        "Cria uma unidade (sigla e nome). ⚠️ `fator_base` é quanto ela vale na unidade-base "
        "da grandeza: G vale 0,001 (a base da massa é KG), ML vale 0,001 (a base do volume "
        "é L). Para embalagem (caixa, fardo) use grandeza UNIDADE com fator 1 — quantas "
        "cabem na caixa é do PRODUTO (`gravar_unidades_de_compra`), não da unidade.",
        "/unidades-medida",
        {"sigla": Param("string", "Sigla, até 6 letras.", obrigatorio=True, no_corpo=True),
         "nome": Param("string", "Nome por extenso.", obrigatorio=True, no_corpo=True),
         "grandeza": Param("string", "O que ela mede.", padrao="UNIDADE", no_corpo=True,
                           enum=["MASSA", "VOLUME", "UNIDADE"]),
         "fator_base": Param("number", "Quanto vale na unidade-base da grandeza.",
                             padrao=1, no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "atualizar_unidade_de_medida", "Corrigir uma unidade de medida",
        "Corrige uma unidade: só o que for mandado muda. ⚠️ Mudar `fator_base` ou "
        "`grandeza` muda a CONVERSÃO de toda ficha e nota que usa a sigla — confirme com a "
        "pessoa antes.",
        "/unidades-medida/{sigla}",
        {"sigla": Param("string", "A sigla (de `unidades_medida`).", obrigatorio=True),
         "nome": Param("string", "Nome por extenso.", no_corpo=True),
         "grandeza": Param("string", "O que ela mede.", no_corpo=True,
                           enum=["MASSA", "VOLUME", "UNIDADE"]),
         "fator_base": Param("number", "Quanto vale na unidade-base.", no_corpo=True),
         "ativo": Param("boolean", "Em uso.", no_corpo=True)},
        metodo="PUT"),
    Ferramenta(
        "apelidar_unidade_de_medida", "Dar apelido a uma unidade",
        "Ensina que uma sigla que vem de fora é uma unidade da casa: \"UND\" e \"UNID\" "
        "são UN, \"BJ\" é BANDEJA. É o que faz a nota do fornecedor casar sozinha.",
        "/unidades-medida/apelidos",
        {"apelido": Param("string", "A sigla como vem na nota.", obrigatorio=True,
                          no_corpo=True),
         "sigla": Param("string", "A unidade da casa a que ela corresponde.",
                        obrigatorio=True, no_corpo=True)},
        metodo="POST"),

    Ferramenta(
        "informar_custo_do_produto", "Informar o custo de um produto",
        "Grava o custo de UMA unidade de estoque digitado por quem conhece o produto. "
        "Serve para o que tem custo e não entra por nota (água encanada, gás). ⚠️ É o "
        "ÚLTIMO degrau: só vale quando não há custo médio no estoque nem preço de "
        "fornecedor — a resposta diz (`responde`). Para corrigir custo médio é "
        "`ajustar_custo`.",
        "/produtos/{id_produto}/custo-informado",
        {"id_produto": Param("integer", "Id do produto.", obrigatorio=True),
         "custo": Param("number", "Custo de uma unidade de estoque, em reais. Maior que "
                                  "zero.", obrigatorio=True, no_corpo=True)},
        metodo="PUT"),
    Ferramenta(
        "definir_preco_da_loja", "Definir o preço de venda nesta loja",
        "Grava o preço de venda do produto NESTA loja, que sobrepõe o da casa. Sem valor "
        "(nulo), a loja volta a usar o preço da casa. ⚠️ Vale na hora aqui; o PDV só "
        "recebe se o envio estiver ligado. Para o preço da casa é `atualizar_produto`.",
        "/produtos/{id_produto}/preco-loja",
        {"id_produto": Param("integer", "Id do produto.", obrigatorio=True),
         "preco_venda": Param("number", "Preço nesta loja, em reais.", no_corpo=True)},
        metodo="PUT"),
    # -----------------------------------------------------------------------
    # 🔑 A taxa de entrega por cidade e bairro (198; pedido do dono, 07/12/2026: "liberar isto para o cadastro de
    # produtos no MCP"). A tabela é do produto marcado `taxa_entrega` e da LOJA (`id_loja`). Por partes: nada aqui
    # troca a tabela inteira — um bairro esquecido não some.
    # -----------------------------------------------------------------------
    Ferramenta(
        "buscar_cidades", "Buscar cidades (lista oficial)",
        "Cidades da lista oficial do IBGE pelo nome (sem acento; SC primeiro). Devolve o `id` (código IBGE) que as "
        "ferramentas de entrega pedem.",
        "/entrega/cidades",
        {"busca": Param("string", "Parte do nome (2 letras ou mais).", obrigatorio=True)}),
    Ferramenta(
        "bairros_da_cidade", "Bairros de uma cidade",
        "Os bairros de uma cidade: os oficiais do Censo 2022 (SC) e os que a casa ou os CEPs acrescentaram. "
        "Use os `id` em `definir_bairros_da_entrega`.",
        "/entrega/cidades/{id_cidade}/bairros",
        {"id_cidade": Param("integer", "Id da cidade (de `buscar_cidades`).", obrigatorio=True)}),
    Ferramenta(
        "produtos_de_entrega", "Produtos de taxa de entrega",
        "Os produtos (serviços) marcados como Taxa de entrega.",
        "/entrega/produtos"),
    Ferramenta(
        "tabela_de_entrega", "Tabela de entrega de uma loja",
        "As cidades atendidas pela LOJA (`id_loja`) com este produto de entrega, o valor padrão de cada uma e os "
        "bairros com valor próprio. Bairro fora da lista paga o padrão da cidade; cidade fora não recebe entrega.",
        "/entrega/produtos/{id_produto}/tabela",
        {"id_produto": Param("integer", "Id do produto de taxa de entrega.", obrigatorio=True)}),
    Ferramenta(
        "definir_cidade_da_entrega", "Pôr cidade (ou trocar o valor padrão) na entrega",
        "Acrescenta a cidade à tabela de entrega da LOJA (`id_loja`) com o valor padrão, ou troca o valor de uma que "
        "já está. Os bairros dela ficam como estão. O produto precisa estar marcado `taxa_entrega`.",
        "/entrega/produtos/{id_produto}/cidades/{id_cidade}",
        {"id_produto": Param("integer", "Id do produto de taxa de entrega.", obrigatorio=True),
         "id_cidade": Param("integer", "Id da cidade (de `buscar_cidades`).", obrigatorio=True),
         "valor": Param("number", "Valor padrão da cidade, em reais.", obrigatorio=True, no_corpo=True)},
        metodo="PUT"),
    Ferramenta(
        "tirar_cidade_da_entrega", "Tirar cidade da entrega",
        "Tira a cidade (com os bairros dela) da tabela da LOJA: ela deixa de receber entrega.",
        "/entrega/produtos/{id_produto}/cidades/{id_cidade}",
        {"id_produto": Param("integer", "Id do produto de taxa de entrega.", obrigatorio=True),
         "id_cidade": Param("integer", "Id da cidade.", obrigatorio=True)},
        metodo="DELETE"),
    Ferramenta(
        "definir_bairros_da_entrega", "Valor para um grupo de bairros",
        "Grava o MESMO valor para vários bairros de uma cidade de uma vez (a cidade precisa já estar na tabela da "
        "loja). Bairros que já tinham valor próprio ficam com o novo. Bairro que não está na lista vai por `nomes` "
        "(vira bairro da cidade). Para valores diferentes, uma chamada por valor.",
        "/entrega/produtos/{id_produto}/cidades/{id_cidade}/bairros",
        {"id_produto": Param("integer", "Id do produto de taxa de entrega.", obrigatorio=True),
         "id_cidade": Param("integer", "Id da cidade.", obrigatorio=True),
         "valor": Param("number", "Valor para todos estes bairros, em reais.", obrigatorio=True, no_corpo=True),
         "id_bairros": Param("array", "Os bairros (de `bairros_da_cidade`).", no_corpo=True,
                             itens={"type": "integer"}),
         "nomes": Param("array", "Bairros que NÃO estão na lista (nome).", no_corpo=True,
                        itens={"type": "string"})},
        metodo="POST"),
    Ferramenta(
        "tirar_bairros_da_entrega", "Bairros de volta ao padrão",
        "Tira o valor próprio destes bairros: eles voltam a pagar o valor padrão da cidade.",
        "/entrega/produtos/{id_produto}/cidades/{id_cidade}/bairros/tirar",
        {"id_produto": Param("integer", "Id do produto de taxa de entrega.", obrigatorio=True),
         "id_cidade": Param("integer", "Id da cidade.", obrigatorio=True),
         "id_bairros": Param("array", "Os bairros.", obrigatorio=True, no_corpo=True, itens={"type": "integer"})},
        metodo="POST"),
    Ferramenta(
        "kit_do_produto", "Composição de um combo",
        "Os componentes de um produto do tipo KIT e quanto ele custa hoje.",
        "/produtos/{id_produto}/kit",
        {"id_produto": Param("integer", "Id do produto (tipo KIT).", obrigatorio=True)}),
    Ferramenta(
        "gravar_kit", "Gravar a composição de um combo",
        "Define os componentes de um produto do tipo KIT. ⚠️ SUBSTITUI a composição "
        "inteira: mande todos os que ficam (veja antes em `kit_do_produto`).",
        "/produtos/{id_produto}/kit",
        {"id_produto": Param("integer", "Id do produto (tipo KIT).", obrigatorio=True),
         "itens": Param(
             "array", "Os componentes do combo.", obrigatorio=True, no_corpo=True,
             itens={"type": "object",
                    "properties": {
                        "id_componente": {"type": "integer",
                                          "description": "Produto que entra no combo."},
                        "quantidade": {"type": "number",
                                       "description": "Quantos, na unidade de estoque dele."},
                        "observacao": {"type": "string"}},
                    "required": ["id_componente"]})},
        metodo="PUT"),

    # ------------------------------------------- lote 1: estoque e produção
    # 🔑 **"Disponibilizar as maiores opções possíveis para o conector, pois o cliente
    # está utilizando muito por lá"** (pedido do dono, 09/10/2026). Cada ferramenta é
    # a MESMA rota da tela — a permissão, a trava de período fechado e o razão
    # append-only continuam sendo decididos pelo servidor. Ficaram de fora, de
    # propósito: usuários, papéis, credenciais de integração e envio ao PDV.
    Ferramenta(
        "motivos_de_perda", "Motivos de perda",
        "Os motivos cadastrados para lançar uma perda ou descartar uma etiqueta.",
        "/estoque/motivos-perda"),
    Ferramenta(
        "etiquetas", "Etiquetas de validade",
        "As etiquetas de validade da loja: ativas, a vencer, vencidas ou já baixadas.",
        "/etiquetas",
        {"situacao": Param("string", "Quais trazer.", padrao="ativas",
                           enum=["ativas", "vencendo", "vencidas", "baixadas"]),
         "busca": Param("string", "Nome do produto, código da etiqueta ou lote."),
         "id_local": Param("integer", "Só desta prateleira."),
         "limite": _lim(50, 200), "offset": _OFFSET}),
    Ferramenta(
        "painel_de_etiquetas", "Painel das etiquetas",
        "Quantas etiquetas estão ativas, vencendo e vencidas, e quanto foi descartado.",
        "/etiquetas/painel"),

    # 🔑 O patrimônio (139, 27/10/2026): os bens da loja, um por item físico, e a manutenção.
    Ferramenta(
        "patrimonio", "Patrimônio",
        "Os bens da loja (equipamentos, móveis), um por item físico: código da plaqueta, "
        "setor, local, criticidade, situação e a preventiva (próxima data e status). "
        "Sem `situacao`, os baixados ficam de fora.",
        "/patrimonio",
        {"busca": Param("string", "Nome do equipamento, código, marca, modelo ou série."),
         "situacao": Param("string", "Só esta situação.",
                           enum=["A_CONFIRMAR", "EM_USO", "EM_MANUTENCAO", "PARADO",
                                 "DESATIVADO", "BAIXADO"]),
         "preventiva": Param("string", "Só este status da preventiva.",
                             enum=["VENCIDA", "VENCE_30", "SEM_REGISTRO", "EM_DIA",
                                   "SEM_PLANO", "FORA"]),
         "criticidade": Param("string", "Só esta criticidade.", enum=["ALTA", "MEDIA", "BAIXA"]),
         "id_produto": Param("integer", "Só os bens deste produto do tipo Patrimônio."),
         "limite": _lim(50, 500), "offset": _OFFSET}),
    Ferramenta(
        "patrimonio_a_cadastrar", "Patrimônio a cadastrar como bem",
        "Os produtos do tipo Patrimônio que entraram no estoque e ainda não viraram bem: "
        "saldo, quantos bens já existem, quantos faltam e onde estão.",
        "/patrimonio/a-cadastrar"),
    Ferramenta(
        "resumo_do_patrimonio", "Resumo do patrimônio",
        "Por setor: quantos bens, de criticidade alta, parados, com preventiva vencida, "
        "vencendo em 30 dias, sem plano e a confirmar.",
        "/patrimonio/resumo"),
    Ferramenta(
        "valor_do_patrimonio", "Valor e depreciação do patrimônio",
        "O valor dos bens numa data: valor de compra, depreciação acumulada (linear, pela "
        "vida útil de cada bem — 10 anos se vazia) e valor atual, por setor e bem a bem. "
        "Os \"A confirmar\" não contam; o baixado conta até a data da baixa; bem sem data de "
        "compra entra pelo valor de compra, sem depreciar.",
        "/patrimonio/valor",
        {"data": Param("string", _DATA + " A data da posição (hoje, se vazia)."),
         "setores": Param("integer", "Só este setor (id, de `setores`).")}),
    Ferramenta(
        "conferencias_do_patrimonio", "Conferências do patrimônio",
        "As conferências do patrimônio pelas plaquetas (a aberta primeiro): setor, situação, "
        "quantos bens eram esperados, quantos foram lidos, quantos faltam e quantos foram "
        "achados vindos de outro setor.",
        "/patrimonio/conferencias"),
    Ferramenta(
        "conferencia_do_patrimonio", "Uma conferência do patrimônio",
        "Uma conferência inteira: cada bem, se foi lido, por quem, e o que o fechamento fez "
        "(conferido, transferido, baixado ou não encontrado).",
        "/patrimonio/conferencias/{id_conferencia}",
        {"id_conferencia": Param("integer", "Id da conferência (de "
                                 "`conferencias_do_patrimonio`).", obrigatorio=True)}),
    Ferramenta(
        "bem_patrimonial", "Um bem do patrimônio",
        "Um bem inteiro: cadastro, garantia, assistência, o histórico de manutenção (com o "
        "custo) e quanto estoque está guardado no local dele.",
        "/patrimonio/{id_bem}",
        {"id_bem": Param("integer", "Id do bem (de `patrimonio`).", obrigatorio=True)}),
    Ferramenta(
        "registrar_manutencao", "Registrar manutenção de um bem",
        "Registra uma preventiva ou corretiva FEITA (data de hoje ou passada). A preventiva "
        "mais nova anda o plano (a próxima é recalculada). Confirme com a pessoa antes.",
        "/patrimonio/{id_bem}/manutencoes",
        {"id_bem": Param("integer", "Id do bem (de `patrimonio`).", obrigatorio=True),
         "tipo": Param("string", "Preventiva ou corretiva.", obrigatorio=True,
                       enum=["PREVENTIVA", "CORRETIVA"], no_corpo=True),
         "data": Param("string", _DATA + " Quando foi feito.", obrigatorio=True, no_corpo=True),
         "executado_por": Param("string", "Técnico ou empresa.", no_corpo=True),
         "custo": Param("number", "Quanto custou, em reais.", no_corpo=True),
         "descricao": Param("string", "O que foi feito.", no_corpo=True),
         "causa": Param("string", "O que gerou a visita (ex.: preventiva programada, parou "
                                  "de gelar).", no_corpo=True),
         "coberta_garantia": Param("boolean", "A garantia cobriu esta visita.", no_corpo=True),
         "nota_fiscal": Param("string", "Número da nota fiscal da visita (é por ela que a "
                                        "ficha acha a conta a pagar no Omie).", no_corpo=True),
         "situacao_depois": Param("string", "A situação do bem depois da visita (ex.: EM_USO "
                                            "quando a corretiva consertou).",
                                  enum=["EM_USO", "EM_MANUTENCAO", "PARADO", "DESATIVADO"],
                                  no_corpo=True)},
        metodo="POST"),

    Ferramenta(
        "previa_ajuste_de_saldo", "Prévia do acerto de saldo",
        "O que o acerto de saldo faria, SEM fazer: o saldo de hoje, a diferença e o valor. "
        "Chame antes de `ajustar_saldo` e mostre à pessoa.",
        "/ajustes/estoque/previa",
        {"id_produto": Param("integer", "Id do produto.", obrigatorio=True, no_corpo=True),
         "quantidade_certa": Param("number", "Quanto a prateleira TEM (a contagem), não a "
                                             "diferença.", obrigatorio=True, no_corpo=True),
         "id_local": Param("integer", "Prateleira (de `locais`). Sem ela, a padrão.",
                           no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "ajustar_saldo", "Acertar o saldo de um produto",
        "Acerta o saldo de UM produto numa prateleira para a quantidade contada: a diferença "
        "vira um movimento de ajuste no razão. ⚠️ O razão não se apaga — desfazer é outro "
        "ajuste. Mostre antes a `previa_ajuste_de_saldo` e espere o sim. Para contar vários "
        "produtos de uma vez, o caminho é o inventário (`abrir_inventario`).",
        "/ajustes/estoque",
        {"id_produto": Param("integer", "Id do produto.", obrigatorio=True, no_corpo=True),
         "quantidade_certa": Param("number", "Quanto a prateleira TEM (a contagem), não a "
                                             "diferença.", obrigatorio=True, no_corpo=True),
         "id_local": Param("integer", "Prateleira (de `locais`). Sem ela, a padrão.",
                           no_corpo=True),
         "observacao": Param("string", "Por que está sendo acertado.", no_corpo=True),
         "documento": Param("string", "Documento de referência, se houver.", no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "previa_ajuste_de_custo", "Prévia do ajuste de custo",
        "O que o ajuste de custo médio faria, SEM fazer: o custo de hoje, o novo e quanto "
        "muda o valor do estoque. Chame antes de `ajustar_custo`.",
        "/ajustes/custo/previa",
        {"linhas": Param(
            "array", "Um item por produto.", obrigatorio=True, no_corpo=True,
            itens={"type": "object",
                   "properties": {
                       "id_produto": {"type": "integer"},
                       "custo_novo": {"type": "number",
                                      "description": "O custo CERTO por unidade de estoque, "
                                                     "não a diferença."},
                       "id_local": {"type": "integer",
                                    "description": "Só nesta prateleira; sem ela, em todas."}},
                   "required": ["id_produto", "custo_novo"]})},
        metodo="POST"),
    Ferramenta(
        "ajustar_custo", "Ajustar o custo médio",
        "Corrige o custo médio do estoque de um ou mais produtos. Não move mercadoria: muda "
        "o VALOR do estoque, e com ele o custo de toda ficha que usa o insumo. ⚠️ Mostre "
        "antes a `previa_ajuste_de_custo` e espere o sim. Produto SEM estoque não tem custo "
        "médio — para ele, o custo se informa no cadastro.",
        "/ajustes/custo",
        {"linhas": Param(
            "array", "Um item por produto.", obrigatorio=True, no_corpo=True,
            itens={"type": "object",
                   "properties": {
                       "id_produto": {"type": "integer"},
                       "custo_novo": {"type": "number",
                                      "description": "O custo CERTO por unidade de estoque."},
                       "id_local": {"type": "integer"},
                       "observacao": {"type": "string"}},
                   "required": ["id_produto", "custo_novo"]}),
         "observacao": Param("string", "Por que o custo está sendo corrigido.", no_corpo=True),
         "documento": Param("string", "Documento de referência, se houver.", no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "entrada_de_estoque", "Entrada avulsa no estoque",
        "Dá entrada de um produto SEM nota: bonificação, sobra, acerto de implantação. "
        "⚠️ Compra com nota NÃO é aqui — é `lancar_nota`, senão a mercadoria entra duas "
        "vezes. O custo informado entra no custo médio.",
        "/estoque/entradas",
        {"id_produto": Param("integer", "Id do produto.", obrigatorio=True, no_corpo=True),
         "quantidade": Param("number", "Quanto entra, na unidade de estoque. Maior que zero.",
                             obrigatorio=True, no_corpo=True),
         "custo_unitario": Param("number", "Custo de UMA unidade de estoque, em reais.",
                                 obrigatorio=True, no_corpo=True),
         "id_local": Param("integer", "Prateleira (de `locais`). Sem ela, a do produto.",
                           no_corpo=True),
         "documento": Param("string", "Documento de referência.", no_corpo=True),
         "observacao": Param("string", "De onde veio.", no_corpo=True),
         "lote": Param("string", "Lote, para produto que controla lote.", no_corpo=True),
         "validade": Param("string", "Validade AAAA-MM-DD.", no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "saida_de_estoque", "Saída do estoque: perda ou consumo",
        "Baixa uma quantidade do estoque fora de venda e de produção: PERDA (quebra, "
        "vencimento — peça o motivo, de `motivos_de_perda`) ou CONSUMO INTERNO (uso da "
        "casa). ⚠️ Venda entra por Vendas e ingrediente de receita sai por `produzir`; "
        "lançar aqui também baixaria em dobro.",
        "/estoque/saidas",
        {"id_produto": Param("integer", "Id do produto.", obrigatorio=True, no_corpo=True),
         "quantidade": Param("number", "Quanto sai, na unidade de estoque. Maior que zero.",
                             obrigatorio=True, no_corpo=True),
         "tipo": Param("string", "O que foi.", padrao="SAIDA_CONSUMO_INTERNO", no_corpo=True,
                       enum=["SAIDA_PERDA", "SAIDA_CONSUMO_INTERNO"]),
         "id_motivo_perda": Param("integer", "Motivo, quando é perda.", no_corpo=True),
         "id_local": Param("integer", "De que prateleira sai. Sem ela, a do produto.",
                           no_corpo=True),
         "observacao": Param("string", "O que aconteceu. Obrigatória na PERDA.",
                             no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "estornar_movimento", "Estornar um movimento do estoque",
        "Desfaz UM movimento do razão criando o contrário dele (o original continua lá). "
        "O id vem de `movimentos_estoque`. ⚠️ Produção inteira é `estornar_producao`; nota "
        "lançada e venda têm o próprio cancelamento, que desfaz tudo junto.",
        "/estoque/movimentos/{id_movimento}/estornar",
        {"id_movimento": Param("integer", "Id do movimento.", obrigatorio=True),
         "motivo": Param("string", "Por que está sendo estornado.", no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "estornar_producao", "Estornar uma produção",
        "Desfaz uma produção inteira: o produzido sai da prateleira e os insumos voltam. O "
        "id vem de `producoes_feitas`. Recusa quando o produzido já foi usado ou vendido "
        "(acerte por `ajustar_saldo`) e quando a produção nasceu de uma venda ainda de pé.",
        "/estoque/producoes/{id_producao}/estornar",
        {"id_producao": Param("integer", "Id da produção.", obrigatorio=True),
         "motivo": Param("string", "Por que está sendo estornada.", no_corpo=True)},
        metodo="POST"),

    Ferramenta(
        "agendar_producao", "Agendar uma produção",
        "Põe uma produção na agenda de um dia. NÃO mexe no estoque — isso acontece quando "
        "a linha é cumprida (`produzir_da_agenda`). O mesmo produto no mesmo dia soma na "
        "mesma linha.",
        "/producao-agenda",
        {"id_produto": Param("integer", "Produto a produzir.", obrigatorio=True, no_corpo=True),
         "quantidade": Param("number", "Quanto, na `medida` escolhida.", obrigatorio=True,
                             no_corpo=True),
         "medida": Param("string", "PORCOES = unidade de estoque do produto; RECEITAS = "
                                   "voltas inteiras da ficha; RENDIMENTO = unidade em que a "
                                   "receita rende.", padrao="PORCOES", no_corpo=True,
                         enum=["PORCOES", "RECEITAS", "RENDIMENTO"]),
         "data_prevista": Param("string", "Dia AAAA-MM-DD. Sem ele, amanhã.", no_corpo=True),
         "id_local": Param("integer", "Prateleira de quem produz.", no_corpo=True),
         "id_modo": Param("integer", "Modo de rendimento da ficha.", no_corpo=True),
         "observacao": Param("string", "Recado para a cozinha.", no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "produzir_da_agenda", "Cumprir uma linha da agenda",
        "Produz o que estava agendado: baixa os insumos e dá entrada no produzido. O id vem "
        "de `agenda_producao`. ⚠️ Mexe no estoque — mostre `item_da_agenda` antes.",
        "/producao-agenda/{id_agenda}/produzir",
        {"id_agenda": Param("integer", "Id da linha da agenda.", obrigatorio=True),
         "quantidade": Param("number", "Quanto saiu de fato, na unidade de estoque. Sem "
                                       "ela, o planejado.", no_corpo=True),
         "id_local": Param("integer", "Prateleira de quem produziu.", no_corpo=True),
         "consumos": Param(
             "array", "Só quando o que SAIU foi diferente da receita.", no_corpo=True,
             itens={"type": "object",
                    "properties": {"id_item": {"type": "integer",
                                               "description": "A linha da receita."},
                                   "quantidade": {"type": "number"},
                                   "um": {"type": "string"}},
                    "required": ["id_item", "quantidade"]})},
        metodo="POST"),
    Ferramenta(
        "cancelar_agenda", "Tirar uma linha da agenda",
        "Cancela uma produção agendada que ainda não foi feita. Não mexe no estoque.",
        "/producao-agenda/{id_agenda}",
        {"id_agenda": Param("integer", "Id da linha da agenda.", obrigatorio=True)},
        metodo="DELETE"),
    # 🔑 **Homologar pelo conector — liberado pelo dono em 09/10/2026** (*"pode liberar
    # a homologação"*). Até aqui a homologação ficava só na TELA, de propósito: a
    # ficha lida de arquivo nasce RASCUNHO, e era com o custo do lado que alguém
    # conferia antes de liberar a produção — numa leva de dezenas de fichas, um "10"
    # que era "100" só aparece quando alguém olha.
    # ⚠️ **A conferência não sumiu: mudou de lugar.** A descrição manda MOSTRAR a
    # ficha (ingredientes, quantidades, rendimento e custo) e esperar o sim, UMA por
    # vez. A permissão continua sendo `fichas.homologar`, da rota.
    Ferramenta(
        "homologar_ficha", "Homologar uma ficha técnica",
        "Aprova a ficha: ela passa a valer para PRODUZIR, a receita fica congelada e a "
        "versão anterior sai de linha. ⚠️ **Uma ficha por vez, e só depois de a pessoa "
        "conferir.** Antes de chamar: leia `ficha_tecnica` e mostre os ingredientes com as "
        "quantidades e unidades, o rendimento, as porções e o custo — avisando se há "
        "`itens_sem_custo` ou custo provisório. Erro de quantidade aqui vira estoque "
        "baixado errado em toda produção. Ficha homologada não se edita: correção é "
        "`nova_versao_da_ficha`.",
        "/fichas/{id_ficha}/homologar",
        {"id_ficha": Param("integer", "Id da ficha em rascunho (de `fichas_tecnicas`).",
                           obrigatorio=True)},
        metodo="POST"),
    Ferramenta(
        "duplicar_ficha", "Copiar uma ficha para outro produto",
        "Cria, em RASCUNHO, uma ficha para outro produto com a mesma receita desta.",
        "/fichas/{id_ficha}/duplicar",
        {"id_ficha": Param("integer", "A ficha a copiar.", obrigatorio=True),
         "id_produto": Param("integer", "O produto que recebe a cópia.", obrigatorio=True,
                             no_corpo=True)},
        metodo="POST"),

    Ferramenta(
        "abrir_inventario", "Abrir uma contagem de estoque",
        "Abre um inventário congelando o saldo de agora. Os filtros combinam com E, e vazio "
        "quer dizer todos. Nada muda no estoque até `fechar_inventario`.",
        "/inventarios",
        {"nome": Param("string", "Nome da contagem.", no_corpo=True),
         "cega": Param("boolean", "Contagem cega: quem conta não vê o saldo do sistema.",
                       padrao=False, no_corpo=True),
         "locais": Param("array", "Ids das prateleiras.", no_corpo=True,
                         itens={"type": "integer"}),
         "setores": Param("array", "Ids dos setores.", no_corpo=True,
                          itens={"type": "integer"}),
         "categorias": Param("array", "Ids das categorias.", no_corpo=True,
                             itens={"type": "integer"}),
         "produtos": Param("array", "Ids dos produtos, para contar só alguns.", no_corpo=True,
                           itens={"type": "integer"}),
         "observacao": Param("string", "Recado sobre esta contagem.", no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "contar_inventario", "Lançar a contagem",
        "Grava o que foi contado em um inventário aberto. Pode ser chamado várias vezes; "
        "ainda não mexe no razão.",
        "/inventarios/{id_inventario}/contagem",
        {"id_inventario": Param("integer", "Id da contagem.", obrigatorio=True),
         "itens": Param(
             "array", "O que foi contado.", obrigatorio=True, no_corpo=True,
             itens={"type": "object",
                    "properties": {
                        "id_produto": {"type": "integer"},
                        "id_local": {"type": "integer",
                                     "description": "Prateleira da linha (de `inventario`)."},
                        "qtd_contada": {"type": "number"},
                        "um": {"type": "string",
                               "description": "Unidade do que foi contado; sem ela, a de "
                                              "estoque."},
                        "parcelas": {
                            "type": "array",
                            "description": "Contagem em mais de uma unidade (3 UN + 948 ML, "
                                           "a garrafa aberta): substitui qtd_contada/um; o "
                                           "sistema converte e soma.",
                            "items": {"type": "object",
                                      "properties": {"qtd": {"type": "number"},
                                                     "um": {"type": "string"}},
                                      "required": ["qtd"]}},
                        "observacao": {"type": "string"}},
                    "required": ["id_produto"]})},
        metodo="PUT"),
    Ferramenta(
        "incluir_no_inventario", "Incluir um produto na contagem",
        "Acrescenta à contagem um produto achado na prateleira que não estava na lista.",
        "/inventarios/{id_inventario}/incluir",
        {"id_inventario": Param("integer", "Id da contagem.", obrigatorio=True),
         "id_produto": Param("integer", "Produto achado.", obrigatorio=True, no_corpo=True),
         "id_local": Param("integer", "Em que prateleira.", no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "fechar_inventario", "Fechar a contagem",
        "Fecha o inventário e ACERTA O ESTOQUE: cada diferença vira um movimento de ajuste. "
        "⚠️ Não se desfaz. Mostre antes as divergências (`inventario`) e espere o sim.",
        "/inventarios/{id_inventario}/fechar",
        {"id_inventario": Param("integer", "Id da contagem.", obrigatorio=True)},
        metodo="POST"),
    Ferramenta(
        "cancelar_inventario", "Cancelar a contagem",
        "Cancela um inventário aberto, sem acertar nada no estoque.",
        "/inventarios/{id_inventario}",
        {"id_inventario": Param("integer", "Id da contagem.", obrigatorio=True)},
        metodo="DELETE"),

    Ferramenta(
        "emitir_etiquetas", "Emitir etiquetas de validade",
        "Gera etiquetas de validade: do que foi PRODUZIDO, do que foi ABERTO ou do que foi "
        "posto para DESCONGELAR. A validade sai da regra do produto. Reetiquetar um pote "
        "(abrir, descongelar, dividir) é passar `id_origem`.",
        "/etiquetas",
        {"evento": Param("string", "O que aconteceu com o produto.", obrigatorio=True,
                         no_corpo=True, enum=["PRODUCAO", "ABERTURA", "DESCONGELAMENTO"]),
         "id_produto": Param("integer", "Produto (dispensado com `id_origem`).", no_corpo=True),
         "id_origem": Param("integer", "Etiqueta que está sendo reetiquetada.", no_corpo=True),
         "id_producao": Param("integer", "Produção de onde saiu (de `producoes_feitas`).",
                              no_corpo=True),
         "copias": Param("integer", "Quantas etiquetas.", padrao=1, no_corpo=True, minimo=1),
         "quantidade": Param("number", "Quanto há em cada pote, na unidade de estoque.",
                             no_corpo=True),
         "conservacao": Param("string", "Como vai ser guardado (a regra do produto diz as "
                                        "que existem).", no_corpo=True),
         "id_local": Param("integer", "Onde fica guardado.", no_corpo=True),
         "validade_fabricante": Param("string", "Validade da embalagem, AAAA-MM-DD.",
                                      no_corpo=True),
         "observacao": Param("string", "Recado na etiqueta.", no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "usar_etiqueta", "Dar baixa em uma etiqueta: usei tudo",
        "Marca o pote como usado por inteiro. A etiqueta sai da lista das ativas.",
        "/etiquetas/{id_etiqueta}/usar",
        {"id_etiqueta": Param("integer", "Id da etiqueta (de `etiquetas`).", obrigatorio=True),
         "observacao": Param("string", "Recado.", no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "usar_parte_da_etiqueta", "Usar uma parte do pote",
        "Tira uma parte do pote: a etiqueta continua ativa com o que sobrou.",
        "/etiquetas/{id_etiqueta}/usar-parte",
        {"id_etiqueta": Param("integer", "Id da etiqueta.", obrigatorio=True),
         "quantidade": Param("number", "Quanto foi usado, na unidade da etiqueta.",
                             obrigatorio=True, no_corpo=True),
         "observacao": Param("string", "Recado.", no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "descartar_etiqueta", "Descartar um pote",
        "Descarta o que resta no pote. Com `lancar_perda`, a quantidade sai do estoque como "
        "perda, pelo motivo informado.",
        "/etiquetas/{id_etiqueta}/descartar",
        {"id_etiqueta": Param("integer", "Id da etiqueta.", obrigatorio=True),
         "lancar_perda": Param("boolean", "Baixar do estoque como perda.", no_corpo=True),
         "id_motivo_perda": Param("integer", "Motivo (de `motivos_de_perda`).", no_corpo=True),
         "motivo": Param("string", "O que aconteceu.", no_corpo=True),
         "quantidade": Param("number", "Quanto descartar; sem ela, o que resta no pote.",
                             no_corpo=True)},
        metodo="POST"),

    Ferramenta(
        "receber_transferencia", "Receber uma remessa de outra loja",
        "Confirma o recebimento de uma remessa: o estoque entra na loja de destino. Sem "
        "`itens`, recebe tudo como foi enviado. Item FORA DO CADASTRO (`fora_do_cadastro` em `transferencia`): sem "
        "produto apontado, fica só registrado; com `id_produto`, entra no destino como esse produto (nada sai da "
        "origem). Pergunte à pessoa qual produto é antes de receber.",
        "/transferencias/{id_transferencia}/receber",
        {"id_transferencia": Param("integer", "Id da remessa (de `transferencias`).",
                                   obrigatorio=True),
         "itens": Param(
             "array", "Só quando chegou diferente do enviado.", no_corpo=True,
             itens={"type": "object",
                    "properties": {
                        "id_item": {"type": "integer",
                                    "description": "A linha da remessa (de `transferencia`)."},
                        "qtd_recebida": {"type": "number"},
                        "id_motivo_perda": {"type": "integer"},
                        "observacao": {"type": "string"},
                        "id_produto": {"type": "integer", "description": "Item fora do cadastro: o produto que ele é "
                                                                         "(entra no estoque como esse produto)."},
                        "sem_estoque": {"type": "boolean", "description": "Item fora do cadastro: receber só o "
                                                                          "registro, sem entrar no estoque."}},
                    "required": ["id_item"]}),
         "observacao": Param("string", "Recado sobre o recebimento.", no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "cancelar_transferencia", "Cancelar uma remessa",
        "Cancela uma remessa que ainda não foi recebida: a mercadoria volta para a origem.",
        "/transferencias/{id_transferencia}/cancelar",
        {"id_transferencia": Param("integer", "Id da remessa.", obrigatorio=True)},
        metodo="POST"),
    # 🔑 (16/12/2026, melhoria #6) Acrescentar a uma remessa e juntar remessas — enquanto ninguém recebeu.
    Ferramenta(
        "incluir_na_remessa", "Acrescentar itens a uma remessa já criada",
        "A loja que MANDA (`id_loja`) acrescenta produtos a uma remessa PROGRAMADA ou EM TRÂNSITO que ainda não foi "
        "recebida. O mesmo produto saindo do mesmo local soma na linha que já existe. Use quando a pessoa lembrar de "
        "mais coisa depois de a remessa ter sido criada, em vez de criar outra. Não mexe no estoque (só o "
        "recebimento mexe). Tirar ou diminuir não existe: é `cancelar_transferencia`. Mostre a lista antes.",
        "/transferencias/{id_transferencia}/itens",
        {"id_transferencia": Param("integer", "Número da remessa (de `transferencias`).", obrigatorio=True),
         "itens": Param("array", "Os produtos a mais.", obrigatorio=True, no_corpo=True,
                        itens={"type": "object",
                               "properties": {
                                   "id_produto": {"type": "integer", "description": "Id do produto."},
                                   "descricao_livre": {"type": "string",
                                                       "description": "Item FORA DO CADASTRO: o nome, sem id_produto."},
                                   "um_livre": {"type": "string"},
                                   "quantidade": {"type": "number",
                                                  "description": "Quanto, na unidade de estoque do produto."},
                                   "id_local_origem": {"type": "integer",
                                                       "description": "De onde sai (local desta loja); sem ele, o "
                                                                      "do cabeçalho da remessa."},
                                   "id_local_destino": {"type": "integer",
                                                        "description": "Onde entra (local da outra loja)."},
                                   "observacao": {"type": "string"}},
                               "required": ["quantidade"]})},
        metodo="POST"),
    # 232 (17/12/2026, melhoria #8): o item que foi fora do cadastro — dizer qual produto ele é.
    Ferramenta(
        "apontar_produto_na_remessa", "Dizer qual produto é um item fora do cadastro",
        "Numa remessa ainda não recebida, aponta o produto do cadastro para um item que foi FORA DO CADASTRO "
        "(`fora_do_cadastro` em `transferencia`). Na chegada ele entra no destino como esse produto; nada sai da "
        "origem. `id_produto` vazio desfaz. Busque o produto em `buscar_produtos` e confirme com a pessoa.",
        "/transferencias/{id_transferencia}/itens/{id_item}/produto",
        {"id_transferencia": Param("integer", "Número da remessa.", obrigatorio=True),
         "id_item": Param("integer", "A linha da remessa (de `transferencia`).", obrigatorio=True),
         "id_produto": Param("integer", "O produto do cadastro (vazio desfaz).", no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "juntar_remessas", "Juntar várias remessas numa só",
        "A loja que MANDA (`id_loja`) junta remessas ainda não recebidas — da mesma loja para a mesma loja, todas "
        "programadas ou todas em trânsito — na de número MAIS BAIXO. Os itens passam para ela (o mesmo produto do "
        "mesmo local soma); as outras somem do cadastro (a que fica anota quais juntou); as solicitações vão "
        "junto. Não mexe no estoque. Avise a pessoa que quem recebe passa a procurar o número que ficou (reimprimir "
        "a folha) e confirme antes.",
        "/transferencias/juntar",
        {"ids": Param("array", "Os números das remessas (duas ou mais).", obrigatorio=True, no_corpo=True,
                      itens={"type": "integer"})},
        metodo="POST"),

    # 🔑 **Remessa com vários itens e as solicitações entre lojas** (pedido do dono, 09/12/2026: "acrescenta a remessa
    # com vários itens e as solicitações no mcp"). As rotas da tela, com as travas dela: `estoque.transferencias`
    # para enviar e atender, `estoque.solicitar` para pedir, as duas lojas visíveis, período fechado.
    Ferramenta(
        "enviar_remessa", "Enviar uma remessa para outra loja (vários itens)",
        "Manda VÁRIOS produtos para OUTRA loja numa remessa SÓ, em trânsito, que o destino confirma em "
        "`receber_transferencia`. 🔑 **Junte tudo numa chamada**: cada item pode sair de um local diferente desta "
        "loja (`id_local_origem` do item) e entrar num local diferente da outra (`id_local_destino` do item) — "
        "câmara, geladeira e mercearia para a estante, o congelador e o DML da filial são UMA remessa, com uma folha. "
        "Se a pessoa for pedindo aos poucos, acumule a lista na conversa e só envie quando ela disser que acabou; "
        "não mande uma remessa por local. Os locais saem de `locais` (os de destino com o `id_loja` da outra loja); "
        "sem local de destino em nenhum lugar, basta `id_unidade_destino` (o id da loja) e a filial escolhe ao receber. O estoque só "
        "sai da origem quando o destino recebe; até lá aparece como em trânsito. Desfazer é "
        "`cancelar_transferencia` enquanto não foi recebida; esqueceu algo, `incluir_na_remessa`. Confira os saldos em `saldos_estoque` e mostre a lista "
        "à pessoa antes de enviar. Para um produto só, `transferir_estoque` também serve.",
        "/transferencias",
        {"id_local_origem": Param("integer", "De onde sai, para os itens que não dizem o deles (local desta loja).",
                                  no_corpo=True),
         "id_local_destino": Param("integer", "Para onde vai, para os itens que não dizem o deles (local da "
                                              "OUTRA loja).", no_corpo=True),
         "id_unidade_destino": Param("integer", "A loja que recebe (id, de `lojas`), quando nenhum local de destino "
                                                "é dado: ela escolhe o local ao receber.", no_corpo=True),
         "itens": Param("array", "Os produtos, as quantidades e, por item, de onde sai e para onde vai.",
                        obrigatorio=True, no_corpo=True,
                        itens={"type": "object",
                    "properties": {
                        "id_produto": {"type": "integer", "description": "Id do produto."},
                        "descricao_livre": {"type": "string", "description": "Item FORA DO CADASTRO: o nome, no lugar de "
                                           "`id_produto`. Vai sem baixa na origem; quem recebe aponta o produto."},
                        "um_livre": {"type": "string", "description": "Unidade do item fora do cadastro (ex.: UN)."},
                        "quantidade": {"type": "number",
                                       "description": "Quanto, na unidade de estoque do produto."},
                        "id_local_origem": {"type": "integer",
                                            "description": "De onde ESTE item sai (local desta loja)."},
                        "id_local_destino": {"type": "integer",
                                             "description": "Onde ESTE item entra (local da outra loja)."},
                        "observacao": {"type": "string"}},
                    "required": ["quantidade"]}),
         "observacao": Param("string", "Recado para quem recebe.", no_corpo=True)},
        metodo="POST"),
    # 🔑 (209, 11/12/2026) Solicitação entre lojas POR ITEM — a mesma tela única: a loja pede produtos, a que atende
    # dá o destino (remessa programada, ordem de compra, ou remessa a menos com o restante comprado) e envia.
    Ferramenta(
        "opcoes_de_solicitacao", "De quem pedir",
        "As lojas de quem esta loja (`id_loja`) pode pedir produtos — a matriz primeiro.",
        "/solicitados/opcoes"),
    Ferramenta(
        "solicitacoes", "Produtos solicitados entre lojas",
        "Os itens pedidos entre lojas que envolvem esta loja — os que ela pediu e os que pediram a ela —, os "
        "urgentes primeiro. Cada um diz a situação, a anotação (ex.: aguardando compra), a remessa em que foi e o "
        "saldo na loja que atende.",
        "/solicitados",
        {"status": Param("string", "Situação (padrão: SOLICITADO).",
                         enum=["SOLICITADO", "AGUARDANDO_COMPRA", "EM_REMESSA", "RECEBIDO", "CANCELADO"]),
         "busca": Param("string", "Parte do nome ou do código do produto."),
         "outra_loja": Param("integer", "Só os que envolvem esta outra loja."),
         "limite": _lim(50, 500), "offset": _OFFSET}),
    Ferramenta(
        "solicitar_produtos", "Pedir um produto a outra loja",
        "A loja (`id_loja`, a que PEDE) pede UM produto a outra — sem `id_unidade_fornecedora`, à matriz. Entra na "
        "lista de solicitados; não mexe no estoque. Para vários produtos, chame uma vez por produto. Mostre o "
        "pedido à pessoa antes. 🔑 `chave`: deixe vazia (o sistema gera e devolve); só ao REPETIR a mesma "
        "tentativa que falhou mande a mesma chave, e o pedido não duplica.",
        "/solicitados",
        {"id_produto": Param("integer", "Id do produto (de `buscar_produtos`).", obrigatorio=True, no_corpo=True),
         "quantidade": Param("number", "Quanto, na unidade de ESTOQUE do produto.", obrigatorio=True, no_corpo=True),
         "urgencia": Param("string", "Para quando.", enum=["HOJE", "SEMANA", "PODE_ESPERAR"], no_corpo=True),
         "observacao": Param("string", "Recado para quem atende.", no_corpo=True),
         "id_unidade_fornecedora": Param("integer", "De quem pedir; sem ela, a matriz.", no_corpo=True),
         "chave": Param("string", "Só ao repetir uma tentativa: a chave dela.", no_corpo=True)},
        metodo="POST", chave_unica="chave"),
    Ferramenta(
        "gerar_remessa_de_solicitados", "Gerar remessa com itens solicitados",
        "A loja que ATENDE (`id_loja`) põe itens solicitados numa remessa PROGRAMADA (uma por loja de destino), com "
        "a data para envio. Cada item: de que local sai (`locais`, `saldos_estoque`) e quanto vai — igual ou mais "
        "que o pedido vai inteiro; MENOS, o restante vira um item novo: `restante=COMPRAR` (padrão) abre a ordem "
        "de compra e fica aguardando compra; `PENDENTE` fica só solicitado. `id_remessa`: juntar numa programada "
        "que já existe. Não mexe no estoque; enviar é `enviar_remessa_programada`. Mostre à pessoa antes.",
        "/solicitados/remessa",
        {"itens": Param("array", "Os itens solicitados que vão.", obrigatorio=True, no_corpo=True,
                        itens={"type": "object",
                               "properties": {
                                   "id": {"type": "integer", "description": "Id do item solicitado (de `solicitacoes`)."},
                                   "quantidade": {"type": "number"},
                                   "id_local_origem": {"type": "integer", "description": "De onde sai, nesta loja."},
                                   "restante": {"type": "string", "enum": ["COMPRAR", "PENDENTE"]}},
                               "required": ["id", "quantidade", "id_local_origem"]}),
         "data_envio": Param("string", "Data para envio (AAAA-MM-DD).", no_corpo=True),
         "observacao": Param("string", "Recado para quem recebe.", no_corpo=True),
         "id_remessa": Param("integer", "Juntar nesta remessa (programada ou a caminho, ainda não recebida).",
                             no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "solicitados_para_ordem_de_compra", "Mandar itens solicitados para a ordem de compra",
        "A loja que ATENDE (`id_loja`) manda itens SOLICITADOS para a ordem de compra dela; eles ficam aguardando "
        "compra e, comprados lá, voltam para solicitados, prontos para a remessa. Produto produzido pela casa não "
        "entra na ordem de compra. Mostre à pessoa antes.",
        "/solicitados/ordem-de-compra",
        {"ids": Param("array", "Ids dos itens solicitados.", obrigatorio=True, no_corpo=True,
                      itens={"type": "integer"})},
        metodo="POST"),
    Ferramenta(
        "enviar_remessa_programada", "Enviar uma remessa programada",
        "A loja que manda (`id_loja`) envia a remessa PROGRAMADA: ela vai a caminho, a loja de destino é avisada e "
        "pode receber (`receber_transferencia`). Depois de enviada, ainda dá para acrescentar (`incluir_na_remessa`) "
        "ou cancelar (`cancelar_transferencia`) até ser recebida.",
        "/solicitados/remessa/{id_transferencia}/enviar",
        {"id_transferencia": Param("integer", "Número da remessa.", obrigatorio=True)},
        metodo="POST"),
    Ferramenta(
        "cancelar_solicitacao", "Cancelar itens solicitados",
        "Quem pediu desiste, ou quem atende recusa — só itens solicitados ou aguardando compra (`id_loja` = uma das "
        "duas lojas). Aguardando compra: a linha da ordem de compra é cancelada junto. Não mexe no estoque.",
        "/solicitados/cancelar",
        {"ids": Param("array", "Ids dos itens solicitados.", obrigatorio=True, no_corpo=True, itens={"type": "integer"}),
         "motivo": Param("string", "Por quê.", no_corpo=True)},
        metodo="POST"),

    # 🔑 **Produzir pelo conector** (pedido do dono, 08/10/2026). É a mesma rota da
    # tela: exige ficha homologada e a permissão `producao.registrar`.
    Ferramenta(
        "produzir", "Lançar uma produção",
        "Produz pela ficha técnica HOMOLOGADA do produto: baixa os insumos do estoque e dá "
        "entrada no produzido, pelo custo do que realmente saiu. ⚠️ **Mexe no estoque e o "
        "razão não se apaga** — desfazer é estornar movimento por movimento. Antes de "
        "chamar: mostre à pessoa a prévia de `necessario_para_produzir` (o que vai sair e o "
        "que falta) com a MESMA quantidade e medida, e só produza depois do sim.",
        "/estoque/producoes",
        {"id_produto": Param("integer", "Produto a produzir (precisa ter ficha homologada).",
                             obrigatorio=True, no_corpo=True),
         "quantidade": Param("number", "Quanto produzir, na `medida` escolhida. Maior que "
                                       "zero.", obrigatorio=True, no_corpo=True),
         "medida": Param("string", "A quantidade está em quê: PORCOES é a unidade de estoque "
                                   "do produto, RECEITAS são voltas inteiras da ficha, "
                                   "RENDIMENTO é a unidade em que a receita rende (5 KG de "
                                   "uma receita de 10 KG). ⚠️ Pergunte quando a pessoa não "
                                   "disser: \"2\" pode ser dois cookies ou duas receitas "
                                   "de 65.", padrao="PORCOES", no_corpo=True,
                         enum=["PORCOES", "RECEITAS", "RENDIMENTO"]),
         "id_local": Param("integer", "Prateleira de quem produz (de `locais`): os insumos "
                                      "saem dela primeiro. Sem ele, a padrão da loja.",
                           no_corpo=True),
         "id_modo": Param("integer", "Modo de rendimento da ficha, se houver mais de um.",
                          no_corpo=True),
         "observacao": Param("string", "Recado sobre esta produção.", no_corpo=True),
         "consumos": Param(
             "array", "Só quando o que SAIU foi diferente da receita (usou 6 ovos em vez "
                      "de 5). Uma linha por item corrigido; o resto segue a ficha.",
             no_corpo=True,
             itens={"type": "object",
                    "properties": {
                        "id_item": {"type": "integer",
                                    "description": "A LINHA da receita (`id_item` em "
                                                   "`necessario_para_produzir`), não o "
                                                   "produto."},
                        "quantidade": {"type": "number",
                                       "description": "Quanto realmente saiu. Zero = não "
                                                      "usei."},
                        "um": {"type": "string",
                               "description": "Unidade do que foi digitado; sem ela, a de "
                                              "estoque do insumo."}},
                    "required": ["id_item", "quantidade"]})},
        metodo="POST"),
    Ferramenta(
        "reprocessar_estoque", "Reprocessar o estoque de um produto",
        "Relê o razão de UM produto em ordem de data e refaz o que é derivado: saldo e "
        "custo médio de cada prateleira e o custo das saídas. É o acerto para lançamento "
        "retroativo (a nota do dia 9 que entrou depois da venda do dia 12). "
        "⚠️ **Sempre em dois passos**: chame primeiro SEM `aplicar` — é a prévia, não grava "
        "nada e mostra o que mudaria —, apresente à pessoa e só então chame com "
        "`aplicar: true`. Reescreve número que alguém já leu.",
        "/estoque/reprocessar",
        {"id_produto": Param("integer", "Id do produto.", obrigatorio=True, no_corpo=True),
         "aplicar": Param("boolean", "false (padrão) = só a prévia. true = grava.",
                          padrao=False, no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "incluir_local_do_produto", "Pôr o produto em mais uma prateleira",
        "Diz que o produto também mora nesta prateleira (de `locais`), na loja. Não lança "
        "nada no estoque: a prateleira entra com saldo zero e passa a aparecer na contagem. "
        "Repetir não duplica. Para várias prateleiras, chame uma vez para cada.",
        "/produtos/{id_produto}/locais",
        {"id_produto": Param("integer", "Id do produto.", obrigatorio=True),
         "id_local": Param("integer", "A prateleira (de `locais`).", obrigatorio=True,
                           no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "tirar_local_do_produto", "Tirar o produto de uma prateleira",
        "O produto deixa de morar nesta prateleira. ⚠️ Só com ela VAZIA: com saldo, o "
        "servidor recusa — transferir ou lançar a saída é na tela.",
        "/produtos/{id_produto}/locais/{id_local}",
        {"id_produto": Param("integer", "Id do produto.", obrigatorio=True),
         "id_local": Param("integer", "A prateleira (de `locais_do_produto`).",
                           obrigatorio=True)},
        metodo="DELETE"),
    Ferramenta(
        "unidades_de_compra", "Unidades de compra do produto",
        "A tabela de conversão: em que unidades o produto é comprado (caixa, fardo, pacote) "
        "e quantas unidades de ESTOQUE vêm em cada.",
        "/produtos/{id_produto}/unidades",
        {"id_produto": Param("integer", "Id do produto.", obrigatorio=True)}),
    Ferramenta(
        "gravar_unidades_de_compra", "Gravar as unidades de compra do produto",
        "⚠️ SUBSTITUI a tabela inteira: leia `unidades_de_compra` e mande todas as que "
        "ficam, junto com a nova. `fator` = quantas unidades de ESTOQUE vêm em 1 desta (a "
        "caixa com 12 → 12). A unidade de estoque, se entrar, tem fator 1. Só uma pode ser "
        "a padrão, e ela vira a unidade de compra do cadastro. Vale para as próximas notas.",
        "/produtos/{id_produto}/unidades",
        {"id_produto": Param("integer", "Id do produto.", obrigatorio=True),
         "itens": Param("array", "TODAS as unidades de compra (substitui a lista).",
                        obrigatorio=True, no_corpo=True,
                        itens={"type": "object",
                               "properties": {
                                   "um": {"type": "string",
                                          "description": "Sigla (de `unidades_medida`)."},
                                   "fator": {"type": "number",
                                             "description": "Unidades de estoque em 1 desta."},
                                   "padrao": {"type": "boolean"},
                                   "observacao": {"type": "string"}},
                               "required": ["um", "fator"]})},
        metodo="PUT"),
    Ferramenta(
        "converter_codigo_vinculado", "Conversão do código de um produto vinculado",
        "Quando dois cadastros foram juntados (`fundir_produtos`), os códigos do que saiu "
        "viram apelidos do que ficou — e a nota daquele código passa a entrar como 1 "
        "unidade de estoque. Se o produto que saiu era outra embalagem (o pacote de 500 g "
        "de um produto em KG), diga quantas unidades de estoque vêm em 1 daquele código "
        "(0,5). Os códigos estão em `detalhe_produto` → `codigos_externos` (`sistema` e "
        "`codigo`). ⚠️ Vale da próxima nota em diante; não corrige nota já lançada.",
        "/produtos/{id_produto}/codigos/conversao",
        {"id_produto": Param("integer", "O produto que FICOU.", obrigatorio=True),
         "sistema": Param("string", "O espaço do código (ex.: FORNECEDOR, OMIE), como "
                                    "está em `codigos_externos`.", obrigatorio=True,
                          no_corpo=True),
         "codigo": Param("string", "O código, como está em `codigos_externos`.",
                         obrigatorio=True, no_corpo=True),
         "fator": Param("number", "Unidades de estoque em 1 unidade daquele código.",
                        obrigatorio=True, no_corpo=True)},
        metodo="PUT"),
    # 🔑 **Desvincular pelo conector** (pedido do dono, 20/10/2026, depois do código da
    # sêmola que caiu no tomate cereja e só a tela conseguia tirar). A MESMA rota da aba
    # Vinculados; a prévia antes, como na tela.
    Ferramenta(
        "previa_desvinculo_de_codigo", "O que desvincular um código faria",
        "Antes de `desvincular_codigo`: mostra o código, o fornecedor, se há um cadastro "
        "absorvido que volta a existir com ele (`devolve_para`) e quantos itens de nota "
        "ainda não lançada apontam para este produto. Não muda nada.",
        "/produtos/{id_produto}/codigos/desvinculo/previa",
        {"id_produto": Param("integer", "O produto que tem o código.", obrigatorio=True),
         "sistema": Param("string", "Como está em `detalhe_produto` → `codigos_externos`.",
                          obrigatorio=True),
         "codigo": Param("string", "O código, como está em `codigos_externos`.",
                         obrigatorio=True),
         "id_fornecedor": Param("integer", "O fornecedor da linha, quando ela tiver um.")}),
    Ferramenta(
        "desvincular_codigo", "Tirar um código de um produto",
        "Tira um código de fora (de nota, do Omie, EAN) de um produto — o vínculo errado, "
        "como a nota de um insumo que cai em outro. ⚠️ Rode `previa_desvinculo_de_codigo` e "
        "mostre à pessoa antes. Vale daqui para a frente: o que já entrou no estoque por "
        "aquele código fica onde está (corrigir é estorno ou ajuste). Com `devolver`, o "
        "código volta ao cadastro absorvido indicado na prévia, em vez de ficar sem dono.",
        "/produtos/{id_produto}/codigos/desvincular",
        {"id_produto": Param("integer", "O produto que tem o código.", obrigatorio=True),
         "sistema": Param("string", "Como está em `codigos_externos`.", obrigatorio=True,
                          no_corpo=True),
         "codigo": Param("string", "O código, como está em `codigos_externos`.",
                         obrigatorio=True, no_corpo=True),
         "id_fornecedor": Param("integer", "O fornecedor da linha, quando ela tiver um.",
                                no_corpo=True),
         "devolver": Param("boolean", "Devolver o código ao cadastro absorvido da prévia.",
                           padrao=False, no_corpo=True)},
        metodo="POST"),
    # 🔑 **Mover códigos** (pedido do dono, 10/11/2026, CATCHUP × KETCHUP): quando a
    # fusão recusa porque os dois têm movimento, os códigos ainda podem mudar de dono.
    Ferramenta(
        "previa_mudanca_de_codigos", "O que mover os códigos de um produto para outro faria",
        "Antes de `mover_codigos`: lista TODOS os códigos pelos quais a origem é achada "
        "(principais da coluna, vinculados e código no fornecedor), quais pedem conversão "
        "(`pede_fator`), a conversão sugerida pela última nota (`fator_sugerido`, só com a "
        "mesma unidade de estoque) e o que impede. Não muda nada.",
        "/produtos/{id_produto}/codigos/mudanca/previa",
        {"id_produto": Param("integer", "O produto de ORIGEM (o que tem os códigos).",
                             obrigatorio=True),
         "id_destino": Param("integer", "O produto que passa a receber os códigos.",
                             obrigatorio=True)}),
    Ferramenta(
        "mover_codigos", "Mover códigos de um produto para outro",
        "Para quando dois cadastros são o mesmo produto e `fundir_produtos` recusa (os dois "
        "têm movimento). Os códigos escolhidos passam a cair no destino; as próximas notas "
        "entram nele. ⚠️ Rode `previa_mudanca_de_codigos` e confirme com a pessoa — "
        "principalmente o `fator` (unidades de estoque do DESTINO em 1 unidade do código), "
        "obrigatório onde `pede_fator`: errado, a nota entra com a quantidade errada. Vale "
        "daqui para a frente; o saldo da origem não se move (é saída num, entrada no outro).",
        "/produtos/{id_produto}/codigos/mover",
        {"id_produto": Param("integer", "O produto de ORIGEM.", obrigatorio=True),
         "id_destino": Param("integer", "O produto de destino (ativo).", obrigatorio=True,
                             no_corpo=True),
         "codigos": Param("array", "Os códigos a mover, como vieram na prévia.",
                          obrigatorio=True, no_corpo=True,
                          itens={"type": "object",
                                 "properties": {
                                     "sistema": {"type": "string"},
                                     "codigo": {"type": "string"},
                                     "id_fornecedor": {"type": "integer"},
                                     "fator": {"type": "number",
                                               "description": "Unidades de estoque do destino "
                                                              "em 1 unidade do código."}},
                                 "required": ["sistema", "codigo"]})},
        metodo="POST"),
    Ferramenta(
        "desativar_produto", "Desativar um produto",
        "Tira o produto das buscas e das telas. Produto não se exclui — o histórico dele "
        "(notas, estoque, fichas) continua. Para reativar, `atualizar_produto` com "
        "`ativo: true`. Confirme com a pessoa antes.",
        "/produtos/{id_produto}",
        {"id_produto": Param("integer", "Id do produto.", obrigatorio=True)},
        metodo="DELETE"),
    # -----------------------------------------------------------------------
    # Fichas técnicas pelo Claude
    # -----------------------------------------------------------------------
    # 🔑 **Pedido do dono (24/09/2026):** *"disponibilizar a criação de Fichas
    # Técnicas pelo Claude, pois ela tem muitas fichas em outros arquivos, e isto
    # facilitaria muito a importação/criação destas fichas."* O arquivo (planilha,
    # PDF, foto do caderno) é lido pelo Claude; aqui chega só a receita já
    # traduzida para os ids da casa, pela MESMA rota da tela.
    # ⚠️ **Nasce RASCUNHO.** Rascunho já custeia o prato no CMV (é o degrau reserva
    # da cascata), então a importação serve na hora; mas é a homologação que libera
    # PRODUZIR e congela a receita. Numa leva de dezenas de fichas lidas de arquivo,
    # um "10" que era "100" só aparece quando alguém olha — por isso homologar é um
    # passo SEPARADO (`homologar_ficha`, liberado em 09/10/2026), uma ficha por vez
    # e depois de mostrada à pessoa.
    Ferramenta(
        "criar_ficha_tecnica", "Criar ficha técnica",
        "Cria a ficha técnica (receita) de um produto, como RASCUNHO. Roteiro: "
        "(1) `buscar_produtos` pelo prato — ele tem de ser tipo PRODUZIDO ou KIT; se não "
        "existir, `criar_produto` com tipo PRODUZIDO; (2) `fichas_tecnicas` com o "
        "`id_produto` — se já houver ficha, NÃO crie outra: corrija o rascunho "
        "(`atualizar_ficha_tecnica`) ou abra `nova_versao_da_ficha`; (3) cada ingrediente "
        "vira `id_insumo` via `buscar_produtos` (procure por partes do nome: o cadastro "
        "costuma estar em CAIXA ALTA e abreviado); o que não existir, `criar_produto` — "
        "pergunte à pessoa antes de criar insumo; uma preparação que já tem ficha entra "
        "como `id_subficha`; (4) `um` do item na unidade da receita (`unidades_medida`); "
        "(5) depois de criar, leia `ficha_tecnica` e avise os `itens_sem_custo`; "
        "(6) se o arquivo tem a foto do prato, `enviar_foto_da_ficha`. "
        "⚠️ A ficha nasce em rascunho: homologar é um passo separado (`homologar_ficha`), "
        "só depois de a pessoa conferir.",
        "/fichas",
        {"id_produto": Param("integer", "O prato (produto PRODUZIDO ou KIT).",
                             obrigatorio=True, no_corpo=True),
         "rendimento_qtd": Param("number", "Quanto a receita rende.", padrao=1,
                                 no_corpo=True),
         "rendimento_um": Param("string", "Unidade do rendimento (KG, L, UN…).",
                                no_corpo=True),
         "porcoes": Param("number", "Em quantas porções o rendimento se divide.",
                          padrao=1, no_corpo=True),
         "porcao_qtd": Param("number", "Tamanho de UMA porção, na unidade do rendimento.",
                             no_corpo=True),
         "tempo_preparo_min": Param("integer", "Tempo de preparo, em minutos.",
                                    no_corpo=True, minimo=0, maximo=6000),
         "modo_preparo": Param("string", "Modo de preparo, como veio do arquivo.",
                               no_corpo=True),
         "alergenos": Param("string", "Alergênicos.", no_corpo=True),
         "observacao": Param("string", "Observação interna.", no_corpo=True),
         "itens": Param("array", "Os ingredientes, na ordem da receita.", no_corpo=True,
                        itens=_ITEM_DA_FICHA)},
        metodo="POST"),
    Ferramenta(
        "atualizar_ficha_tecnica", "Corrigir uma ficha técnica em rascunho",
        "Altera só os campos informados de uma ficha em RASCUNHO. ⚠️ `itens` SUBSTITUI a "
        "lista inteira: leia `ficha_tecnica` e mande todos os que ficam. Ficha "
        "homologada não se edita — use `nova_versao_da_ficha`.",
        "/fichas/{id_ficha}",
        {"id_ficha": Param("integer", "Id da ficha.", obrigatorio=True),
         "rendimento_qtd": Param("number", "Quanto a receita rende.", no_corpo=True),
         "rendimento_um": Param("string", "Unidade do rendimento.", no_corpo=True),
         "porcoes": Param("number", "Número de porções.", no_corpo=True),
         "porcao_qtd": Param("number", "Tamanho de UMA porção.", no_corpo=True),
         "tempo_preparo_min": Param("integer", "Tempo de preparo, em minutos.",
                                    no_corpo=True, minimo=0, maximo=6000),
         "modo_preparo": Param("string", "Modo de preparo.", no_corpo=True),
         "alergenos": Param("string", "Alergênicos.", no_corpo=True),
         "observacao": Param("string", "Observação interna.", no_corpo=True),
         "itens": Param("array", "TODOS os ingredientes (substitui a lista).",
                        no_corpo=True, itens=_ITEM_DA_FICHA)},
        metodo="PUT"),
    Ferramenta(
        "nova_versao_da_ficha", "Abrir nova versão de uma ficha",
        "Copia uma ficha (itens, modos e foto) para uma versão NOVA em rascunho, para "
        "mudar a receita de um prato que já tem ficha homologada. A vigente continua "
        "valendo até a nova ser homologada (`homologar_ficha`, ou na tela). Depois, "
        "corrija a nova com `atualizar_ficha_tecnica`.",
        "/fichas/{id_ficha}/nova-versao",
        {"id_ficha": Param("integer", "A ficha de origem.", obrigatorio=True)},
        metodo="POST"),
    Ferramenta(
        "enviar_foto_da_ficha", "Gravar a foto do prato na ficha",
        # 🔑 **Pedido do dono (26/09/2026):** *"ao importar um PDF no Claude de uma ficha
        # técnica, e esta tem foto, permitir gravar esta imagem na ficha."*
        # ⚠️ O modelo NÃO consegue reescrever os bytes de uma imagem que só viu: ele
        # precisa da execução de código do claude.ai para recortá-la do arquivo. Sem
        # ela, a saída é a tela da ficha — e a descrição diz isso, para ele não
        # inventar um base64.
        "Grava a foto do prato pronto na ficha (substitui a que houver). Use quando o "
        "arquivo da ficha (PDF, foto) traz a imagem do prato. Como obter o `imagem_base64`: "
        "com a execução de código, extraia a imagem do arquivo (ex.: PyMuPDF "
        "`page.get_images()`/`extract_image`, ou recorte a página), reduza para no máximo "
        "800 px no lado maior e JPEG qualidade ~75 (fica em poucas dezenas de KB), e "
        "codifique em base64. ⚠️ NUNCA escreva um base64 de memória ou de uma imagem que "
        "você só viu — ele sai corrompido. Sem execução de código, diga à pessoa para "
        "anexar a foto na tela da ficha (Fichas técnicas → a ficha → Foto).",
        "/fichas/{id_ficha}/foto-base64",
        {"id_ficha": Param("integer", "A ficha (a que acabou de ser criada, por exemplo).",
                           obrigatorio=True),
         "imagem_base64": Param("string", "A imagem em base64 (PNG, JPG ou WEBP, até 2 MB). "
                                          "Aceita o prefixo data:image/...;base64,.",
                                obrigatorio=True, no_corpo=True)},
        metodo="PUT"),
    Ferramenta(
        "fundir_produtos", "Juntar dois cadastros do mesmo produto",
        "Funde dois cadastros: o que SAI é absorvido pelo que FICA, e o histórico, os "
        "códigos e os vínculos passam para ele. ⚠️ **Não tem desfazer** — rode "
        "`previa_de_fusao` antes e confirme com a pessoa. Quem sai tem de ser o cadastro "
        "SEM história (sem movimento, ficha, nota ou contagem); o servidor recusa e diz o "
        "que trava quando a direção está invertida.",
        "/produtos/{id_produto}/vincular",
        {"id_produto": Param("integer", "O cadastro que FICA.", obrigatorio=True),
         "id_sai": Param("integer", "O cadastro que SAI.", obrigatorio=True, no_corpo=True),
         "baixar_vendas": Param("boolean", "Baixar do estoque as vendas que o cadastro "
                                           "que sai já tinha feito sem baixar. Deixe "
                                           "ligado: senão a falta aparece depois, sem nome, "
                                           "na primeira contagem.",
                                padrao=True, no_corpo=True)},
        metodo="POST"),
    # 🔑 Pedido do dono (23/10/2026): o PÃO BOTANE rotulado "COSTELA PONTA DESOSSADA KG"
    # pelo Omie — corrigir pelo conector o que a tela corrige em Vinculados.
    Ferramenta(
        "corrigir_descricao_do_codigo", "Corrigir o nome de um código vinculado",
        "Troca o texto que diz o que um código de fora é (o \"O que é lá\" da aba "
        "Vinculados) — para quando a nota veio com o nome errado. Só o rótulo: o vínculo, o "
        "fator e o estoque não mudam. Pegue `sistema`, `codigo` e `id_fornecedor` em "
        "`codigos_externos` de `detalhe_produto`.",
        "/produtos/{id_produto}/codigos/descricao",
        {"id_produto": Param("integer", "Produto a que o código aponta.", obrigatorio=True),
         "sistema": Param("string", "Sistema do código (ex.: OMIE).", obrigatorio=True,
                          no_corpo=True),
         "codigo": Param("string", "O código, como está em `codigos_externos`.",
                         obrigatorio=True, no_corpo=True),
         "id_fornecedor": Param("integer", "Fornecedor da linha, quando houver — o mesmo "
                                           "código existe por fornecedor.", no_corpo=True),
         "descricao": Param("string", "O nome certo.", obrigatorio=True, no_corpo=True)},
        metodo="PUT"),
    # 🔑 O "atualizar do Omie" pelo conector (09/10/2026): o da nota e o de todas.
    Ferramenta(
        "atualizar_nota_do_omie", "Atualizar uma nota do Omie",
        "Relê do Omie UMA nota ainda não lançada: traz valor corrigido, item trocado e "
        "nota cancelada lá. Os produtos já vinculados são mantidos.",
        "/notas/{id_nota}/atualizar-do-omie",
        {"id_nota": Param("integer", "Id da nota (de `notas_entrada`).", obrigatorio=True)},
        metodo="POST"),
    Ferramenta(
        "atualizar_notas_abertas_do_omie", "Atualizar do Omie as notas não lançadas",
        "Relê do Omie as notas que ainda NÃO foram lançadas, em LEVAS de até 50: valor "
        "corrigido, item trocado e nota cancelada lá. ⚠️ Cada nota é uma consulta ao Omie, "
        "com espera entre elas. A resposta traz `proximo`: chame de novo passando-o em "
        "`antes_de` até ele vir nulo. Se vier `parou_por_falhas`, PARE — o Omie está "
        "recusando, e insistir prolonga o bloqueio.",
        "/notas/atualizar-do-omie",
        {"antes_de": Param("integer", "O `proximo` da leva anterior. Sem ele, começa da "
                                      "nota mais recente.", no_corpo=True),
         "limite": Param("integer", "Quantas notas nesta leva.", padrao=30, no_corpo=True,
                         minimo=1, maximo=50)},
        metodo="POST"),
    Ferramenta(
        "lancar_nota", "Lançar a nota no estoque",
        "Dá entrada da nota no razão: cada item vira movimento, e o custo médio muda. "
        "⚠️ É o que MAIS pesa desta lista: o razão é append-only, então desfazer é "
        "estornar pela tela, não editar. Confira a conciliação (`nota_entrada`) antes.",
        "/notas/{id_nota}/lancar",
        {"id_nota": Param("integer", "Id da nota.", obrigatorio=True),
         "id_local": Param("integer", "Prateleira de entrada; sem ela, a padrão de cada "
                                      "produto.", no_corpo=True),
         "parcial": Param("boolean", "Lançar só os itens que já têm produto (233). Os sem produto ficam "
                                     "na fila e entram sozinhos, com a data da nota, quando forem vinculados. "
                                     "Numa nota já lançada em parte, lança os vinculados depois.",
                          no_corpo=True)},
        metodo="POST"),

    # ------------------------------------- melhorias (15/12/2026, migração 223)
    # 🔑 Pedido do dono: o cliente abre pedidos de ajuste/erro/processo novo dentro do sistema (Administração ▸
    # Melhorias), e o Claude lê dali — texto, tela e FOTOS — para analisar e responder no próprio pedido.
    Ferramenta(
        "melhorias", "Pedidos de melhoria (lista)",
        "Lista os pedidos de melhoria, ajuste, erro e processo novo que a equipe abriu em Administração ▸ "
        "Melhorias. Cada um traz tipo, título, tela (`tela` é o endereço no sistema, ex. /pedidos), prioridade, "
        "situação, quem abriu e quantos comentários/anexos tem. Para ler um inteiro (texto, histórico e a lista "
        "de anexos), use `melhoria`.",
        "/melhorias",
        {"filtro": Param("string", "abertas (padrão: tudo que não foi concluído nem cancelado), comigo "
                                   "(aguardando quem abriu ou já no ar para conferir), fechadas ou todas.",
                         padrao="abertas", enum=["abertas", "comigo", "fechadas", "todas"]),
         "busca": Param("string", "Texto no título/descrição/tela, ou o número (ex.: 12)."),
         "tipo": Param("string", "Só um tipo.", enum=["ERRO", "AJUSTE", "MELHORIA", "PROCESSO"])}),
    Ferramenta(
        "melhoria", "Tarefa de melhoria (detalhe)",
        "Um pedido inteiro: a descrição, a tela, o histórico (`eventos`: comentários e trocas de situação, "
        "`pelo_conector` = escrito pelo Claude) e os `anexos` (id, nome, tipo). Para VER uma foto anexada, chame "
        "`anexo_da_melhoria` com o id do anexo — ela volta como imagem.",
        "/melhorias/{id_melhoria}",
        {"id_melhoria": Param("integer", "Número do pedido.", obrigatorio=True)}),
    Ferramenta(
        "anexo_da_melhoria", "Ver a foto anexada a uma tarefa de melhoria",
        "Devolve a FOTO anexada (como imagem, para você olhar a tela que a pessoa mostrou). PDF não volta como "
        "imagem: avise que precisa ser aberto no sistema.",
        "/melhorias/anexo/{id_anexo}/para-o-claude",
        {"id_anexo": Param("integer", "Id do anexo (de `melhoria`).", obrigatorio=True)}),
    Ferramenta(
        "abrir_melhoria", "Abrir uma tarefa de melhoria",
        "Abre um pedido em Administração ▸ Melhorias. Tipo: ERRO (algo quebrado), AJUSTE (mudar algo que existe), "
        "MELHORIA (algo novo numa tela) ou PROCESSO (um processo novo). Escreva a descrição como a pessoa contou: "
        "o que fez, o que esperava, o que aconteceu.",
        "/melhorias",
        {"tipo": Param("string", "Tipo do pedido.", obrigatorio=True, no_corpo=True,
                       enum=["ERRO", "AJUSTE", "MELHORIA", "PROCESSO"]),
         "titulo": Param("string", "Uma linha que diga o pedido.", obrigatorio=True, no_corpo=True),
         "descricao": Param("string", "O texto completo.", obrigatorio=True, no_corpo=True),
         "tela": Param("string", "Endereço da tela no sistema (ex.: /pedidos), se for de uma tela.", no_corpo=True),
         "tela_nome": Param("string", "Nome da tela como aparece no menu.", no_corpo=True),
         "prioridade": Param("string", "Padrão NORMAL.", no_corpo=True, enum=["BAIXA", "NORMAL", "ALTA", "URGENTE"])},
        metodo="POST"),
    Ferramenta(
        "comentar_melhoria", "Comentar uma tarefa de melhoria",
        "Escreve no histórico do pedido (fica marcado como escrito pelo Claude): análise, pergunta à pessoa, o "
        "que foi feito. Para também mudar a situação, use `mudar_situacao_da_melhoria` com `texto`.",
        "/melhorias/{id_melhoria}/comentarios",
        {"id_melhoria": Param("integer", "Número do pedido.", obrigatorio=True),
         "texto": Param("string", "O comentário.", obrigatorio=True, no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "mudar_situacao_da_melhoria", "Mudar a situação de uma tarefa de melhoria",
        "Situações: ABERTA, EM_ANALISE, FAZENDO, AGUARDANDO (esperando resposta de quem abriu), NO_AR (entregue; "
        "quem abriu confere), CONCLUIDA, CANCELADA. Pede a permissão de gerir as melhorias. `versao` = a versão "
        "do sistema em que foi ao ar. `texto` vai junto no histórico.",
        "/melhorias/{id_melhoria}/situacao",
        {"id_melhoria": Param("integer", "Número do pedido.", obrigatorio=True),
         "situacao": Param("string", "Nova situação.", no_corpo=True,
                           enum=["ABERTA", "EM_ANALISE", "FAZENDO", "AGUARDANDO", "NO_AR", "CONCLUIDA", "CANCELADA"]),
         "prioridade": Param("string", "Nova prioridade.", no_corpo=True, enum=["BAIXA", "NORMAL", "ALTA", "URGENTE"]),
         "versao": Param("string", "Versão em que foi ao ar (ex.: 1.3.136).", no_corpo=True),
         "texto": Param("string", "Comentário que acompanha a mudança.", no_corpo=True)},
        metodo="POST"),
    Ferramenta(
        "anexar_na_melhoria", "Anexar uma imagem a uma tarefa de melhoria",
        "Anexa uma imagem ao pedido (ex.: um esboço, a captura de uma tela). PREFIRA `imagem_url` (link https). "
        + _COMO_BASE64,
        "/melhorias/{id_melhoria}/anexos-base64",
        {"id_melhoria": Param("integer", "Número do pedido.", obrigatorio=True),
         "imagem_url": Param("string", "Link https da imagem.", no_corpo=True),
         "imagem_base64": _IMAGEM_BASE64, "nome_arquivo": _NOME_ARQUIVO},
        metodo="POST"),
]

POR_NOME = {f.nome: f for f in FERRAMENTAS}

# ⚠️ `{casa}` é preenchido em `routers/mcp.py` com o nome do cadastro da empresa.
INSTRUCOES = (
    "Sistema de gestão de {casa}: produtos, fichas técnicas, estoque, compras "
    "(notas do Omie), vendas e CMV. Com as permissões do usuário conectado: consulta "
    "sempre; grava (cadastros, fichas, notas, estoque, produção, inventário, etiquetas, "
    "vendas, preços, CMV, reservas, pedidos, fidelidade, catálogos e pedidos de melhoria) só "
    "com chave que permite alterar — e toda gravação deve ser confirmada com a pessoa antes. "
    "O que mexe no estoque não se apaga: desfazer é estornar. Onde houver ferramenta de "
    "prévia, mostre a prévia antes de gravar. Dinheiro em reais; quantidades na unidade de estoque do produto; datas "
    "AAAA-MM-DD. Comece por `quem_sou` para saber lojas e permissões. Um erro 403 quer "
    "dizer que o usuário não tem aquela permissão, não que o dado não existe. O CMV "
    "trabalha no PERÍODO da casa: use `cmv_periodos` antes de escolher datas. Para dúvida "
    "de USO do sistema (onde fica, como faz, o que significa), consulte `ajuda` — o manual."
)


class ErroFerramenta(Exception):
    """Vira `isError: true` no resultado — o modelo lê a frase e se corrige."""


def _caminho(f: Ferramenta, args: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    resto = dict(args)
    faltando = [n for n, p in f.params.items() if p.obrigatorio and resto.get(n) is None]
    if faltando:
        raise ErroFerramenta(f"Falta o argumento obrigatório: {', '.join(faltando)}.")
    desconhecidos = set(resto) - set(f.params) - {"id_loja"}
    if desconhecidos:
        raise ErroFerramenta(f"Argumento desconhecido: {', '.join(sorted(desconhecidos))}.")

    def trocar(m: re.Match) -> str:
        nome = m.group(1)
        valor = resto.pop(nome)
        # 🔑 **A SIGLA também é chave de caminho** (09/10/2026): a unidade de medida
        # não tem id, e `atualizar_unidade_de_medida` era recusada aqui antes de
        # chegar à rota. ⚠️ Só para parâmetro DECLARADO como texto, e só letra e
        # número: é a mesma guarda de baixo, por outro caminho — barra, ponto ou
        # espaço abririam `../` para outra rota.
        if f.params[nome].tipo == "string":
            # ⚠️ O hífen entra por causa da DATA (`/reservas/dias/2026-10-09`). Ele
            # não monta `../`: o que abre outra rota é barra e ponto, e esses ficam fora.
            if not isinstance(valor, str) or not re.fullmatch(r"[A-Za-z0-9-]{1,20}", valor):
                raise ErroFerramenta(f"`{nome}` precisa ser só letras e números.")
            return valor
        # ⚠️ Só inteiro entra no caminho: string ali abriria `../` para outra rota.
        if not isinstance(valor, int) or isinstance(valor, bool):
            raise ErroFerramenta(f"`{nome}` precisa ser um número inteiro.")
        return str(valor)

    caminho = re.sub(r"\{(\w+)\}", trocar, f.caminho)
    return caminho, resto


def _query(valores: dict[str, Any]) -> dict[str, str | list[str]]:
    q: dict[str, str | list[str]] = {}
    for k, v in valores.items():
        if v is None or v == "":
            continue
        if isinstance(v, (list, tuple)):
            # 03/12/2026: filtro de vários valores (`?status=A_PAGAR&status=AGENDADO`).
            if v:
                q[k] = [str(x) for x in v]
            continue
        q[k] = ("true" if v else "false") if isinstance(v, bool) else str(v)
    return q


async def chamar(app, credencial: str, nome: str, args: dict[str, Any] | None,
                 cabecalhos_extra: dict[str, str] | None = None) -> str:
    """Executa a ferramenta na própria API, com a credencial de quem pediu.

    🔑 **Por dentro, sem rede**: `httpx.ASGITransport` entrega o pedido ao app no
    mesmo processo. Passa pelos mesmos middlewares e dependências que um pedido
    da tela — `contexto_atual` confere a chave de novo, e é ali que a chave só de
    leitura leva 403 ao tentar gravar. Nenhuma regra de negócio é reescrita aqui.
    """
    f = POR_NOME.get(nome)
    if not f:
        raise ErroFerramenta(f"Ferramenta desconhecida: {nome}")
    caminho, resto = _caminho(f, args or {})
    id_loja = resto.pop("id_loja", None)
    cabecalhos = {"Authorization": f"Bearer {credencial}", "Accept": "application/json",
                  **(cabecalhos_extra or {})}
    if id_loja is not None:
        cabecalhos["X-Unidade"] = str(id_loja)

    # ⚠️ **Só o que o modelo MANDOU vai no corpo.** O `PUT` de produto grava com
    # `exclude_unset`: mandar os não informados como nulo apagaria campo que
    # ninguém pediu para apagar.
    corpo = {k: resto.pop(k) for k in list(resto)
             if f.params.get(k) and f.params[k].no_corpo}
    corpo = {k: v for k, v in corpo.items() if v is not None}
    if f.chave_unica and not corpo.get(f.chave_unica):
        corpo[f.chave_unica] = str(uuid.uuid4())
    if f.corpo_lista:
        corpo = corpo.get(f.corpo_lista) or []

    transporte = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transporte, base_url="http://botane.interno",
                                 timeout=120) as cliente:
        r = await cliente.request(f.metodo, caminho, params=_query({**f.fixos, **resto}),
                                  headers=cabecalhos,
                                  json=corpo if f.grava else None)

    try:
        dados = r.json()
    except ValueError:
        raise ErroFerramenta(f"A API respondeu {r.status_code} sem JSON.")
    if r.status_code >= 400:
        detalhe = dados.get("detail") if isinstance(dados, dict) else dados
        if isinstance(detalhe, list):   # 422 do FastAPI: diga QUAL argumento
            detalhe = "; ".join(f"{'.'.join(map(str, d.get('loc', [])[1:]))}: {d.get('msg')}"
                                for d in detalhe)
        raise ErroFerramenta(f"{r.status_code}: {detalhe}")

    total = r.headers.get("X-Total")
    if total is not None and isinstance(dados, list):
        dados = {"total": int(total), "nesta_pagina": len(dados), "itens": dados}

    texto = json.dumps(dados, ensure_ascii=False, default=str, separators=(",", ":"))
    # ⚠️ A foto da melhoria (`_imagem_mcp`) não passa pelo corte: o base64 cortado é imagem quebrada, e ela vira bloco
    # de imagem em `routers/mcp.py`, não texto no contexto.
    if len(texto) > LIMITE_CARACTERES and not (isinstance(dados, dict) and "_imagem_mcp" in dados):
        texto = (texto[:LIMITE_CARACTERES] + f"\n…[CORTADO: a resposta tinha {len(texto)} "
                 "caracteres. Refaça com filtro, período menor ou limite menor.]")
    return texto
