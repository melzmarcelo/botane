# Compras

> Notas de entrada: XML, digitação, conciliação e lançamento no razão.
> Leia antes de mexer neste módulo.

## O que já existe

- 🔑 **Ordem de compra POR LISTA, o padrão da tela** (1.3.83, migração 202, 10/12/2026, pedido
  do cliente via dono, protótipo aprovado: *"uma lista, um memo, onde ele digita ou copia do
  whatsapp assim, batatinha 10kg lavada… podemos ate ter o uso da ia… e ter um botão de
  conferencia"* e *"pode implementar assim. e deixa padrão por lista"*).
  - Tela `compras/ordens/por-lista.tsx`; o seletor "Por lista | Um item por vez" fica na URL
    (`?modo=item` volta ao formulário de antes, que os roteiros antigos usam).
  - 🔑 **Quem lê é a API**, `POST /ordens-compra/interpretar` (`services/ordens_compra_lista.py`),
    e NÃO grava nada. Ordem: código do produto escrito na linha → apelido da pessoa → raízes das
    palavras ("batatinha"/"batata" → "batat", plural e grau saem) → IA só no que sobrou.
  - Situações: `CADASTRO` (um só candidato, ou nome exato), `CONFIRA` (vários: escolhe começando
    pela palavra escrita, menos sobra no nome, mais usado em ordens e notas; oferece até 4
    alternativas), `LIVRE` (vai como item escrito). Sem quantidade a tela trava o Gerar.
  - 🔑 **Gerar é o `POST /lote` de sempre** (soma no aberto, aprovação de sempre), com `origem:
    "lista"` (auditoria) e `apelidos`. ⚠️ O apelido só nasce da linha que a pessoa CONFIRMOU,
    trocou pela alternativa ou corrigiu na busca, e grava na mesma transação do lote; termo igual
    ao nome do produto não vira apelido. Tabela `ordem_compra_apelidos` (por usuário, entra em
    `_REAPONTAVEIS` da fusão e no `limpar_dados`). `GET/DELETE /ordens-compra/apelidos`: a pessoa
    vê e manda esquecer embaixo da lista.
  - 🔑 **IA = a chave da Tradução** (`traducao._config`, modelo dela). Vai só a linha pendente,
    com até 10 CANDIDATOS do cadastro (das raízes, ou parecidos por `difflib`); id fora dos
    candidatos é ignorado e o que ela escolhe volta `CONFIRA` com "sugerido pela IA". Sem chave =
    `desligada`, erro = `falhou`: a tela avisa e fica o que as regras acharam. Até 40 linhas à IA.
  - ⚠️ A unidade escrita só vale se o produto é pedido nela; senão fica a de pedir e a linha avisa
    ("Você escreveu dz; este produto se pede em UN"). Item escrito: só as unidades de verdade
    (as do mapa + as que algum produto comprado usa), não as 600 siglas do Omie.
  - ⚠️ Na observação só sai o "de" de ligação: "para o pão" e "pra sábado" SÃO observação.
  - ⚠️ Número no meio de palavra não é quantidade (código "OCO123"); a primeira quantidade da
    linha manda — nome de produto com número ("leite 1l") pode confundir: a conferência mostra.
  - O rascunho da lista fica no `localStorage` (`botane.ordem-por-lista`). Ctrl+Enter confere.
  - ⚠️ Conferência numa coluna só (etiqueta em cima, campos embaixo): ao lado da lista ela tem
    ~570px num notebook, e com a etiqueta numa coluna à parte a observação sumia.
  - Cobertura: `smoke_ordem_lista.py` (IA trocada por resposta fixa) e
    `verificar-ordens-compra.mjs` seção 11 (⚠️ trocar para celular RECARREGA a página).


- 🔑 **Ordem de compra: lista suspensa, fornecedor principal e agrupar** (1.3.29, 26/11/2026, sem
  migração, pedido do dono: *"ao ir digitando o produto, já ir apresentando os produtos em uma
  lista suspensa… sem abrir a tela de pesquisa. Ao marcar como comprado, sugerir o fornecedor
  principal. Listar o fornecedor principal no grid, e ter uma opção para agrupar… No grid de
  comprados, apresentar o fornecedor da compra"*).
  - **Lista suspensa**: `BuscaCadastro` ganhou `sugerirAoDigitar` (opcional; ver
    `_transversais/padroes-de-ui.md`). Ligada no produto do pedido e no fornecedor da janela de
    comprar. ⚠️ Com ela, **sair do campo com vários resultados NÃO abre a janela de pesquisa**
    (só escolhe quando há um): era a janela pulando ao clicar noutro campo que o dono não queria.
  - 🔑 **Fornecedor principal** = o preferencial de `produto_fornecedor`, senão o primeiro pelo
    nome, **só ativos** (inativo daria 400 no comprar). Mesma regra das sugestões do mínimo. Vem
    em `consulta_da_lista` (LATERAL), logo na tela e no relatório (coluna nova "Fornecedor
    principal"): `id_fornecedor_principal`, `fornecedor_principal`.
  - **Coluna "Fornecedor"**: nas abas abertas, o principal; em Comprados, "Comprado de" (o
    `id_fornecedor` gravado ao marcar), que antes ficava escondido no rodapé da situação.
  - **Agrupar** (`?agrupar=true` na URL, `agrupar_fornecedor=true` na API): ordena NO BANCO pelo
    fornecedor (principal; em Comprados, o da compra), sem fornecedor no fim. ⚠️ No banco porque
    a lista é paginada. Cabeçalho por grupo com "Selecionar o grupo".
  - 🔑 **A janela de comprar sugere** o fornecedor quando TODOS os itens têm o mesmo principal;
    com principais diferentes, fica vazia e avisa (sugerir um gravaria errado nos outros).
  - ⚠️ **Recarregar a lista mantém marcado o que continua nela** (antes zerava): o agrupar
    recarrega mais de uma vez, e o "Selecionar o grupo" clicado entre uma e outra sumia. E
    ligar o agrupar limpa a lista, como a troca de aba: os cabeçalhos apareciam sobre a velha.
  - ⚠️ A grade passou a 8 colunas (o roteiro confere o número). O nome de fornecedor sai em
    MAIÚSCULAS: a suíte compara com `.upper()`.
  - Cobertura: `smoke_ordens_compra.py` seção 12 e `verificar-ordens-compra.mjs` seção 10.

- 🔑 **Aprovação da ordem de compra** (1.3.26, migração 165, 25/11/2026, pedido do dono: *"quando
  o usuario sem permissão realiza a ordem de compra este vai para a aprovação de um usuario que tem
  permissão. quando aprovado ele vai para ser comprado"*).
  - Chave nova **`compras.ordem_aprovar`** (Administrador e Gerente; os outros papéis o dono dá na
    tela de papéis). Caminho: **AGUARDANDO → A_COMPRAR → COMPRADO**, e **RECUSADO** (com motivo
    opcional) como situação própria, não CANCELADO: quem pediu precisa ver a recusa e o porquê.
  - 🔑 **Quem aprova pede direto em A comprar** (`aprovado_por` = ele mesmo). Quem só compra
    (Conferente) também passa por aprovação: a chave é a de aprovar, não a de comprar.
  - Rotas `POST /ordens-compra/aprovar` e `/recusar` (`{ids}`, tudo ou nada, travando em ordem de
    id; o segundo aprovador recebe 409 com o nome de quem aprovou). Comprar o que aguarda: 409.
  - ⚠️ **Somar só na linha da MESMA situação.** Quem não aprova somando num aprovado aumentaria a
    compra sem aprovação: vira linha nova aguardando. Quem aprova somando no que aguarda aprovaria
    a linha inteira sem querer: vira linha nova, aprovada. A tela só oferece "Somar" na linha da
    situação de quem pede; o lote das sugestões segue a mesma regra.
  - ⚠️ **Aprovado pelo gestor, quem só pediu não corrige NEM cancela** (409; 166, pedido do dono:
    *"sem realizar alteração após a aprovação do gestor"*). Quem compra ou aprova continua podendo.
    Linha de antes da 165 (`aprovado_por` nulo) segue a regra antiga. `_exigir_nao_aprovado`.
  - 🔑 **Cada um vê os próprios pedidos** (1.3.26, migração 166, 25/11/2026, pedido do dono:
    *"usuários sem permissão pudessem visualizar somente os seus itens pedidos"*). Chave nova
    **`compras.ordem_ver_todos`** (Administrador, Gerente, Conferente). 🔑 Quem compra ou aprova
    vê tudo de qualquer jeito (`ordens_compra.VER_TODOS` / `so_de`): não se compra o que não se
    vê. O filtro vale na lista, nas contagens das abas, nos pedidos abertos ao escolher o produto
    e no RELATÓRIO (`_ordem_so_de`, interno, posto por `_com_as_lojas`). A tela diz "Você vê só
    os seus pedidos". ⚠️ As sugestões do mínimo continuam descontando o aberto de TODOS (é soma,
    não mostra de quem).
  - As sugestões do mínimo descontam também o que aguarda aprovação; a troca de unidade converte
    os dois abertos.
  - Alerta `compras.ordem_aguardando` (só para quem tem `compras.ordem_aprovar`), que abre a aba.
  - Tela: quatro abas (Aguardando aprovação · A comprar · Comprados · Recusados), com contagem
    nas duas abertas; caixinhas e "Aprovar N"/"Recusar N" para quem aprova; o botão do pedido diz
    "Enviar para aprovação" para quem não aprova, e a tela vai para a aba onde o pedido ficou.
    Relatório ganhou a coluna "Aprovação" (quem aprovou, ou quem recusou e o motivo).
  - ⚠️ O roteiro do navegador deixa duas linhas em Recusados na base local (recusado não se
    cancela pela API); a suíte da API apaga as dela direto no banco.
  - Cobertura: `smoke_ordens_compra.py` seções 5b e 5c e `verificar-ordens-compra.mjs` seção 9.
  - ⚠️ O nome do produto é gravado em MAIÚSCULAS: checagem de texto em relatório compara com
    `.upper()`, senão a negativa ("não contém") passa sem testar nada.

- 🔑 **Recebimento de notas** (1.3.22, migração 162, 24/11/2026, pedido do dono: *"o usuário
  pode informar que recebeu a nota X do fornecedor Y da data Z e anexar uma foto, como opcional.
  Pois um usuário recebe a nota e produtos e acaba perdendo e quem repassa ela para o sistema
  acaba não recebendo, seria somente para registro"*). Tela `compras/recebimentos/`,
  `routers/recebimentos.py`, `services/recebimentos.py`, tabela `recebimentos`, relatório
  `recebimentos`, permissão nova `compras.receber` (a equipe da ordem de compra).
  🔴 (02/12/2026) `recebimentos.foto` guarda só o nome do arquivo: a varredura de órfãos não a via
  (agora em `arquivos_orfaos._SO_O_NOME`), e a rota pública `/arquivos` entregava a foto da nota
  (prefixo `recebimento-` em `arquivos.PRIVADOS`). Ver `financeiro.md`, o mesmo caso do comprovante.
  - 🔑 **Só registro**: não mexe em estoque, custo nem na nota de entrada.
  - 🔑 **A situação é CONTA na leitura**, não coluna: LATERAL em `notas_entrada` pelo número
    normalizado (sem pontuação e zeros à esquerda, maiúsculas) e pelo fornecedor (sem cadastro,
    pelo nome do emitente). FALTA / NO_SISTEMA (importada ou conciliada) / LANCADA — muda
    sozinha quando a nota chega do Omie.
  - 🔑 **A foto mora em `arquivos` (banco)** e sai SÓ por `GET /recebimentos/{id}/foto`
    (autenticada, `api.imagem` no front com a loja). ⚠️ `/arquivos/{nome}` é pública (feita para
    a logo) e o nome da foto nunca vai ao cliente.
  - ⚠️ **A tela reduz a foto antes de enviar** (`lib/imagem.ts`, JPEG até 1600 px): a do celular
    passa dos 2 MB do servidor. Medido: 13,7 MB de ruído viraram 618 KB.
  - Mesma nota duas vezes: 409 com quem registrou; passa com `mesmo_assim` (outra entrega).
    Apagar: quem registrou, ou quem tem `compras.notas`.
  - Cobertura: `smoke_recebimentos.py` e `verificar-recebimentos.mjs`.

- 🔑 **Ordem de compra, etapa 1** (1.3.16, migração 158, 23/11/2026, pedido do dono: *"o usuario
  adiciona itens que precisam ser comprar, informa a quantidade e um observação opcional. E
  conforme estes pedidos vão sendo compras estes podem ir saindo da lista e entram em outra como
  comprado"*). Estudo e etapas seguintes em `docs/ordem-de-compra-estudo.md`.
  - Tela `compras/ordens/` (A comprar e Comprados), `routers/ordens_compra.py`,
    `services/ordens_compra.py`, tabela `ordem_compra_itens`, relatório `ordens-compra`.
  - 🔑 **Comprado NÃO é recebido**: nada toca razão, custo ou nota. Por isso sem valor na linha.
  - 🔑 **Lista contínua, uma linha por item**, sem documento numerado. Aceita item fora do cadastro.
  - **Duas chaves:** `compras.ordem_solicitar` (toda a equipe menos Contador; mexe só no próprio
    pedido) e `compras.ordem_comprar` (Administrador, Gerente, Conferente).
  - **Compra parcial divide a linha** (`id_item_origem`). Voltar à lista junta de novo com a origem
    aberta, e a linha da parte fica `CANCELADO`: nada se apaga. Comprar A MAIS guarda o pedido em
    `quantidade_pedida`, que é o que o voltar restaura.
  - ⚠️ Marcar trava as linhas **em ordem de id** e é tudo ou nada; a segunda pessoa recebe 409
    dizendo quem comprou.
  - ⚠️ A tabela entrou em `_REAPONTAVEIS` (fusão), e `troca_de_unidade.aplicar` converte o pedido
    aberto na unidade antiga. Pedido em embalagem não muda.
  - ⚠️ **Na troca de aba, a lista velha aparecia sob os botões da aba nova** ("Voltar à lista" em
    item ainda aberto). A tela limpa a lista ao trocar e ignora resposta atrasada.
  - Cobertura: `smoke_ordens_compra.py` e `verificar-ordens-compra.mjs`.

- 🔑 **Ordem de compra, etapa 2: ligada ao estoque, e só o que se compra** (1.3.18, 24/11/2026,
  pedido do dono: *"pode listar somente os produtos que são comprados e pode deixar de fora da
  lista os produtos produzido"*). Sem migração.
  - 🔑 **"Comprado" = tipo fora de `PRODUZIDO` e `KIT`** (`ordens_compra.TIPOS_PRODUZIDOS`). É o
    TIPO e não `producao_propria`: há PRODUZIDO sem essa marca (pratos do PDV) e nenhum se compra.
    A busca da tela usa `/produtos?comprado=true` (filtro novo), e a API recusa produzido e kit
    com 409 apontando a agenda de produção, também nas opções e no lote. O aviso antigo
    "a casa produz este item" saiu: o caso não chega mais à tela.
  - **Sugestões** (`GET /ordens-compra/sugestoes`, janela "Abaixo do mínimo" na tela, que abre
    por `?sugestoes=1`): comprado, ativo, controla estoque, com mínimo e saldo abaixo dele.
    🔑 **Parte do produto, com LEFT JOIN no saldo**: o painel e o alerta partem de
    `estoque_saldos` e escondem quem nunca teve saldo na loja, o que mais falta.
    🔑 Repõe **até o máximo** quando há máximo, senão até o mínimo; na primeira unidade de pedir
    (embalagem padrão, senão a de compra), **arredondando para cima**; desconta o que já está em
    A comprar, convertido pela embalagem. Coberto vem com zero, desmarcado e "já na lista".
    ⚠️ Saldo negativo conta como zero (é erro de lançamento, não mercadoria a comprar).
  - **`POST /ordens-compra/lote`**, tudo ou nada: o que já tem linha aberta no mesmo produto e
    unidade SOMA nela, sem perguntar (a sugestão já descontou o aberto).
  - Atalhos "pôr na ordem de compra" no painel de estoque (cartão Abaixo do mínimo) e nos alertas,
    só para quem tem `compras.ordem_solicitar`.
  - ⚠️ **Sem mínimo cadastrado não há sugestão**: em 24/11/2026 a base local tinha ZERO produto
    comprado com `estoque_minimo`. A etapa só rende quando o cadastro tiver mínimo.
  - ⚠️ O mínimo continua sendo do produto, não da loja: com duas lojas, as duas usam o mesmo.
  - ⚠️ `smoke_ordens_compra` desativa no fim os produtos com mínimo que cria: senão eles ficam
    para sempre nas sugestões da base local.

- 🔑 **Ordem de compra no layout do dono, com "Para quando?"** (1.3.19, migração 159,
  24/11/2026, modelo "Ordem de compra — versão didática"). Título "Pedir insumo para compra",
  texto à vista, quatro passos, pedido em perguntas numeradas com resumo e "Enviar pedido", lista
  em colunas (Produto · Quantidade · Urgência · Pedido por · Situação).
  - 🔑 **`urgencia`** (`PODE_ESPERAR`, `SEMANA` padrão, `HOJE`): A comprar ordena pelo mais
    urgente e, dentro dele, pelo que espera há mais tempo. Somar fica com a MAIOR das duas; a parte
    de uma compra parcial leva a urgência; corrigir sem mandar urgência mantém a que estava.
    Relatório ganhou "Para quando". Sugestões do mínimo entram com uma urgência para o lote todo.
  - 🔑 **"Pedido por" é o SETOR** de quem pediu (`usuario_setores`), e sem setor o nome. O nome
    fica no `title` da célula.
  - ⚠️ **Três desvios do modelo, de propósito**: sem asterisco de obrigatório (o padrão da casa
    marca o opcional, ver `Campo`); as cores dos selos são as da casa (sem azul); e a frase de
    explicação fica À VISTA só nesta tela, contra o "saber mais" de 15/09, porque é a tela que a
    equipe inteira usa.
  - ⚠️ Colunas só do `md` para cima; no celular cada linha é cartão e os passos viram duas
    colunas só com o título. Na observação (agora `textarea`), Enter envia e Shift+Enter quebra
    a linha: o pedido pelo teclado continua inteiro.

- 🔑 **Os filtros da lista de notas** (1.1.117, 21/10/2026, pedido do dono: *"nas notas de
  entrada poderia ter mais filtros: período, situação..."*). A rota já aceitava situação, origem
  e período; a tela só oferecia a busca.
  - **Tela** (`compras/filtros-notas.tsx`): situação (com **"a lançar"** = importada + conciliada,
    uma escolha e duas situações), origem (Omie, XML, digitada), período de/até e "só com item sem
    produto". Tudo na URL (`situacao`, `origem`, `de`, `ate`, `pendentes`), e entra nos `filtros`
    da paginação (filtrar volta à página 1).
  - **API:** `status` e `origem` viraram LISTA (`?status=IMPORTADA&status=CONCILIADA`); um valor
    só continua valendo, em qualquer caixa — o conector manda um só. `pendentes=true` = item com
    `id_produto` nulo e não ignorado, a regra da fila de conciliação. ⚠️ O período é pela data de
    ENTRADA, e pela de emissão quando não há entrada (`coalesce`).
  - **`GET /notas/resumo`**: quantas e quanto, no MESMO filtro (`FiltroNotas`, uma classe só para a
    lista e o resumo — cópia do `WHERE` diverge). ⚠️ Rota própria e não cabeçalho: a lista só conta
    na primeira página. ⚠️ O `valor` é o que é COMPRA — sem CANCELADA e NAO_ENCONTRADA —, e vai
    também `por_status`. O título do cartão mostra "N nota(s) · R$ X" só quando o resumo e o
    `X-Total` concordam.
  - `paginacao.pagina` passou a aceitar parâmetros NOMEADOS (dict): o corte usa `%(_limite)s`.
  - Cobertura: `smoke_notas_filtros.py` (num trecho dos anos 80 sem nota, situação e origem por SQL)
    e `verificar.mjs` 11zz3.

- 🔑 **A lista de notas e a fila de conciliação são da LOJA do seletor** (06/10/2026, bateria
  de duas lojas). `GET /notas` e `GET /notas/pendencias` não filtravam `id_unidade`: quem
  enxerga as duas lojas via as notas das duas misturadas, enquanto o alerta e o Início já
  contavam por loja — a tela dizia "3 notas a lançar" e listava sete.
  ⚠️ **Pelo NÚMERO a regra continua a de 29/09/2026**: abre quem ENXERGA a loja da nota
  (`_conferir_loja_da_nota`, 404 para os outros). O administrador das duas abre a nota da
  filial estando na matriz, e o lançamento acontece na loja DA NOTA — com o local tendo de
  ser dela (a trava de `estoque.lancar`).

- **Cada nota tem endereço** (25/08/2026): `/compras` é só a LISTA, `/compras/nova` digita e
  `/compras/[id]` mostra — com **cabeçalho, itens e total**, no mesmo modelo do formulário de
  digitação. Antes as três coisas dividiam a mesma tela: o formulário empurrava as notas para
  fora do campo de visão, e a conferência mostrava os itens espremidos e **nunca somava o
  total** — quem conferia via as linhas e não via o número que se bate contra o papel do
  fornecedor. `/compras/[id]/editar` corrige a digitada (a correção também é longa demais para
  caber num cartão).

- **`services/nfe_xml.py`** + `routers/notas.py`: a casa opera **sem integração nenhuma**. A
  nota entra por três portas — XML da NF-e, digitação e Omie — e da gravação em diante o
  caminho é um só (conciliação → conversão → rateio → razão). Por isso o ciclo da nota
  (conferir, vincular, lançar, estornar) mora em `notas.py`, e `omie.py` ficou só com
  credencial, sincronização e catálogo. Nota digitada não tem chave da NF-e: a repetição se
  reconhece por fornecedor + número + série (índice único `ux_nota_manual`).
  ⚠️ **Só a nota MANUAL se edita** (`PUT /notas/{id}`), e só antes de lançar: a que veio do
  XML/Omie é o documento do fornecedor, e mudar valor ali faria o sistema divergir da nota
  fiscal sem rastro. Os itens são reescritos inteiros — nada virou movimento ainda, e casar
  linha a linha só abriria caminho para item órfão.

- **`POST /notas/reconciliar`** passa a cascata de novo nos itens pendentes. Existe porque a
  ordem real é: chegam as notas, e só depois o cadastro fica pronto. Sem isso, item que não
  achou dono no dia da importação só sairia da fila na mão. Nota **lançada** não se mexe (os
  movimentos já estão no razão) e item ignorado fica ignorado.

- 🔑 **O `vTotalItem` do Omie JÁ TRAZ frete, IPI/ST e desconto rateados pelo emitente**
  (25/08/2026). Tratar isso como mercadoria e ratear as acessórias da nota por cima cobrava
  tudo DUAS vezes: numa conta real, R$ 74,44 a mais no razão e um queijo entrando 13,5% acima
  da nota. `mapeadores._acessorias_do_emitente` reconhece a sobra (`vTotalItem` − mercadoria
  líquida) e a transforma em acessória INFORMADA — a mesma regra que o XML já seguia: quando o
  emitente rateou, o rateio é dele e ninguém soma nada por cima. A mercadoria passou a ser
  **quantidade × preço**, nunca `vTotalItem`, e o desconto da NOTA guarda só o que não está
  nos itens (`vTotalDescontos` é a soma dos `vDesconto`). Migrações 024 e 025 consertam o que
  entrou antes; nota já lançada precisa de estorno + novo lançamento.

- 🔑 **Nota com produto INATIVO: achar, avisar e entrar só confirmado** (1.3.3, 06/11/2026,
  pedido do dono: *"quando vem um produto desativado em alguma nota ele não encontra … o
  usuário não entende por que o produto não foi criado … caso quiser, pode dar entrada mesmo
  inativado"*). A cascata continua sem casar nota nova com inativo (degraus 2 a 4 filtram
  `AND ativo`), mas `vinculo.inativo_que_casa` procura o mesmo item SEM o filtro (código do
  Omie, EAN, código no fornecedor) e o `GET /notas/{id}` devolve `inativo_encontrado` na linha
  pendente. A tela mostra *"Encontrado no cadastro, mas inativo"* e **usar mesmo inativo**
  (vincula com `aprender=false`: o código do fornecedor NÃO passa a apontar para o inativo, a
  próxima nota avisa de novo). Linha ligada a inativo ganha a etiqueta "produto inativo".
  - **Lançar recusa (409) nomeando os inativos** sem `aceitar_inativos`; a tela abre a
    confirmação listando-os e manda a marca. `estoque.lancar(aceita_inativo=True)` deixa
    passar ENTRADA_NF em inativo — o cadastro continua inativo.
  - ⚠️ **Absorvido de FUSÃO nunca**, nem confirmado (`fundido_em`): nem é oferecido, e a trava
    de `estoque.lancar` segue recusando e apontando o principal.
  - ⚠️ O lote (`notas_lote`) não passa a marca: nota com inativo fica recusada lá e se lança
    pela tela, com a confirmação.
  - ⚠️ O degrau 1 (de-para confirmado em `codigos_externos`) não filtra `ativo`: item assim já
    chega LIGADO ao inativo — antes morria no lançamento com 400, agora pede confirmação.
  - Cobertura: `smoke_nota_produto_inativo.py` (14) e `verificar-nota-produto-inativo.mjs` (7).
    ⚠️ No teste de tela, o clique na última linha da tabela cai na barra fixa do rodapé —
    clicar pelo elemento depois de `scrollIntoView`.

- 🔑 **Nota apontando para cadastro ARQUIVADO: trava, prévia e botão único** (migração 063,
  10/09/2026, relatado pelo dono). Depois de uma fusão sobram notas apontando para o absorvido.
  🔑 **A linha que parte o problema é o RAZÃO, e o dono confirmou de que lado o caso dele
  estava**: as notas eram **CONCILIADAS**, não lançadas.
  - **Nota já LANÇADA** → não se mexe. O razão tem movimento sob o absorvido, e a nota e o razão
    CONCORDAM; repontar só a nota faria o documento discordar do lançamento, que é append-only e
    não teria como acompanhar. História de cadastro absorvido é normal.
  - **Nota ainda ABERTA** → reponta. Nada entrou no razão, e lançar assim poria o estoque num
    cadastro morto, fora da ficha e fora do custo do sobrevivente.
  🔑 **E nada impedia de lançar.** `estoque.lancar` **lia** a coluna `ativo` na consulta do
  produto e **nunca a perguntava**. A cascata de conciliação recusa CASAR nota nova com produto
  arquivado; nada recusava LANÇAR quando o item já estava apontado de antes da fusão.
  ⚠️ **A trava é só `ENTRADA_NF`, e a mira estreita é deliberada.** `ENTRADAS` tem seis tipos e
  quase todos descrevem mercadoria que se MOVEU: receber transferência, contar a mais no
  inventário, aceitar devolução. Barrar isso prenderia a remessa e a contagem. Saída e estorno
  idem — é assim que se esvazia o saldo de um absorvido. Um `AND ativo` genérico teria fechado a
  única porta de saída daquele saldo.
  ⚠️ **`fundido_em` existe porque o rastro era TEXTO.** A fusão escrevia "Fundido em ACU1-… — …"
  na observação: serve para uma pessoa ler, não para o sistema decidir. A migração 063 cria a
  coluna e a preenche a partir da própria frase (756 na base local), e `fundir` passa a gravá-la.
  ⚠️ **A corrente é real: 360 dos 756 apontam para outro ARQUIVADO.** `sobrevivente_de` segue
  até o ativo do fim — parar no primeiro salto devolveria um cadastro morto, o mesmo problema
  com outro nome. Corrente que morre em arquivado devolve `None`, e isso é uma RESPOSTA: ninguém
  herdou, e escolher por conta seria adivinhar. Esses saem numa lista à parte na prévia.
  ⚠️ **O repontar recalcula a prévia no servidor em vez de receber a lista da tela.** Entre ver
  e clicar, uma importação pode ter trazido item novo e outra pessoa pode ter lançado uma
  daquelas notas — repontar o que a tela viu escreveria em nota que já virou razão.
  ⚠️ **E recalcula as notas tocadas** (`calcular_nota`): a conversão e o custo de aquisição saem
  do CADASTRO, e o sobrevivente pode ter outro fator.

- 🔑 **A NOTA declara a conversão, e o sistema jogava fora** (migração 062, 10/09/2026, pedido
  do dono). A NF-e traz a unidade COMERCIAL (`uCom`/`qCom`) e a TRIBUTÁVEL (`uTrib`/`qTrib`):
  numa caixa de 24 isso sai como `uCom=CX, qCom=1, uTrib=UN, qTrib=24`, e **`qTrib/qCom` É o
  fator**, dito pelo fornecedor no documento fiscal. `nfe_xml` lia os dois campos apenas como
  reserva um do outro, nunca para comparar.
  🔑 **Sem isso, cadastro "CX = 12" fazia uma nota de CX de 24 entrar pela METADE, calada.**
  `custos.fator_de_embalagem` casa só pela SIGLA (`upper(um) = upper(%s)`) — não há pergunta
  sobre quantas vêm nesta caixa. E o estrago não para no saldo: o dinheiro da nota é o mesmo,
  então o custo unitário sai pelo DOBRO e contamina custo médio, ficha e CMV.
  ⚠️ **É conferência, NÃO decisão.** Quem manda no razão continua sendo o cadastro; a
  divergência acende na linha e uma pessoa resolve. Deixar a nota mandar sozinha trocaria um
  erro silencioso por outro — o fornecedor às vezes erra a unidade tributável.
  ⚠️ **Tolerância de meio por cento na comparação**: `qTrib/qCom` é divisão e volta com dízima
  ("12,000001"). Igualdade exata acusaria divergência em nota certa, e alarme que sempre toca
  ninguém escuta.
  ⚠️ **Nulo e 1 são coisas diferentes**: nulo é "a nota não declarou" (digitada, ou XML com
  `uCom = uTrib`), 1 é "declarou que é um para um". Só o segundo pede conferência.
  ⚠️ **A tela pergunta pela MESMA cascata do lançamento** (`fator_do_item_para_tela` delega a
  `_fator_do_item`). Uma segunda versão da cascata na tela divergiria da de verdade no primeiro
  degrau novo, e ela passaria a conferir uma coisa enquanto o razão faz outra.
  ⚠️ **`atualizar_nota` APAGA e reinsere os itens**, e o campo novo ficou de fora dela na
  primeira versão: nove checagens de `smoke_nota_atualizada` caíram com 500. São TRÊS INSERT de
  `nota_itens` no importador — quem mexer na lista de colunas tem de achar os três.

- 🔑 **A conversão se resolve DENTRO da nota** (`compras/[id]/conversao-do-item.tsx`, mesmo
  pedido). Clicar no produto na linha abre a janela das unidades daquele produto, já com a
  unidade da nota. Antes era preciso sair da conferência, abrir o produto, acrescentar a
  unidade e voltar — e quem confere trinta linhas não ia.
  🔑 **A janela PERGUNTA em vez de sobrescrever**, e é isso que a faz existir. Com a unidade já
  cadastrada e um número diferente, os dois caminhos são legítimos e só quem conferiu a
  mercadoria sabe qual é: *o fornecedor mudou de embalagem* (corrige o fator) ou *ele manda as
  duas caixas* (não se mexe no fator — o certo é o de-para por CÓDIGO do fornecedor, que ganha
  do fator de embalagem na cascata). Escolher sozinho seria o sistema apostar e errar calado.
  ⚠️ **Corrigir o fator não reescreve nota já lançada** — o razão é append-only, e as compras
  antigas seguem com o número antigo. A janela diz isso antes do botão; sem essa frase, quem
  corrige acha que arrumou o passado.
  ⚠️ O `PUT /produtos/{id}/unidades` substitui a tabela INTEIRA: manda-se a lista completa com
  a linha nova no meio. Mandar só a que mudou apagaria as outras, e o palete de 480 sumiria
  porque alguém mexeu no fardo.

- ⚠️ **"Criar produto" com EAN de cadastro ARQUIVADO dava 500** (23/10/2026, no ar: óleo de
  soja cujo EAN um rascunho arquivado na limpeza ainda segurava). `vinculo.por_ean` não olha
  arquivado (certo: não ressuscitar cadastro), mas `ux_produto_barras` olha TODOS — o INSERT
  estourava. Agora: arquivado **absorvido de fusão** com principal ativo → vincula ao principal
  (é o mesmo produto); qualquer outro arquivado → **409 nomeando-o**, mandando reativar
  (reativado, o mesmo botão vincula a ele) ou corrigir o EAN daquele cadastro. Reativar é
  decisão de gente, não do botão. Cobertura: bloco 2 do `smoke_codigos_do_produto.py`.

- 🔑 **O EAN do absorvido ficava VIVO num cadastro arquivado** (10/09/2026, relatado pelo dono:
  dois açúcares orgânicos fundidos, o bom sobrevive com local e prateleira, e a nota seguinte
  aparece amarrada ao OUTRO, *"sem local no cadastro"*).
  🔑 **É o MESMO buraco do `codigo_omie`, na mesma função e a três linhas dele** — só que para
  o `codigo_barras`, que ficou de fora quando aquele foi tapado. O laço de `fundir` só tratava
  dois casos: código no absorvido e vazio no principal (move) ou os dois preenchidos **e a
  coluna sendo `codigo_pdv`** (vira apelido). Com os dois EANs preenchidos, nada acontecia.
  ⚠️ **Duas portas em série, e nenhuma sozinha bastava.** A cascata de conciliação filtra
  `AND ativo`, então a nota com aquele EAN não achava ninguém e o item caía em pendente. Aí o
  botão **"criar produto"** (`routers/notas.py`) fazia a busca por EAN **sem filtrar `ativo`** —
  a única das quatro consultas de EAN do sistema que não filtrava — e amarrava a nota no
  cadastro ARQUIVADO. Daí "o produto aparece, e sem local".
  ⚠️ O EAN do absorvido vira **apelido** (`SISTEMA_EAN`), não some: ele é chave natural do
  fabricante, e jogá-lo fora faria a mesma nota voltar a não casar — só que sem sobrar rastro.
  A cascata do EAN passou a ser `vinculo.por_ean`: a coluna e depois os apelidos, a mesma forma
  do `por_codigo_omie`.
  ⚠️ **`estoque_saldos` também entrou em `_REAPONTAVEIS`** na mesma investigação: prateleira
  declarada é ponteiro ("este produto mora aqui"), não fato, e ficava presa ao arquivado. Quem
  tem saldo de verdade não chega lá — ter mercadoria exige movimento, e movimento já impede a
  absorção.
  ⚠️ **Diagnóstico que custou três hipóteses erradas.** A primeira foi a direção da fusão
  (`direcao()` inverte sozinha quando só um lado tem história — real, reproduzido, mas não era
  o caso); a segunda foi o nome (o sobrevivente adota o nome do lado do Omie, então a linha da
  nota mostra o nome do absorvido — real, e é o que faz parecer que casou errado: **o código na
  linha é que diz a verdade**); a terceira foi `id_local_padrao` vs. prateleira declarada, que
  são campos diferentes. Só a quarta era esta. Vale registrar as três: cada uma continua sendo
  uma armadilha de leitura da tela.

- 🔑 **O mesmo código em dois fornecedores eram dois produtos, e o sistema só via um**
  (migração 067, 14/09/2026, relatado pelo dono). *"No Omie temos produto ABACATE com o código 1,
  aí vem uma nota de outro fornecedor com o produto MORANGO, com o código 1 também. Por ter o
  mesmo código, este produto acaba vinculando com o ABACATE."*

  🔑 **A causa era NOSSA, não do Omie.** `codigos_externos` tinha `PRIMARY KEY (sistema, codigo)`
  e o degrau 1 de `conciliar_item` perguntava só pelo código. Mas o `cCodigo` que vem na linha da
  nota é o código do produto **no fornecedor** — só é único dentro dele. ⚠️ **A coluna
  `id_fornecedor` já existia nessa tabela e já era gravada** por `vincular_item` desde sempre: o
  dado que separava os dois casos estava guardado e era ignorado. Note que o degrau 4
  (`produto_fornecedor`) sempre filtrou por fornecedor — o degrau 1 ganhava antes e errava.

  ⚠️ **E a correção manual PIORAVA o quadro, que é o que fazia disto uma armadilha e não só um
  defeito.** O `ON CONFLICT (sistema, codigo) DO UPDATE` de `vincular_item` fazia corrigir o
  MORANGO **sobrescrever** o vínculo do ABACATE do outro fornecedor. A próxima nota dele entrava
  como MORANGO, alguém corrigia, e o MORANGO quebrava de volta — um vai-e-vem em que cada rodada
  é mercadoria errada num razão que é append-only, ou seja, cada uma vira estorno.

  ⚠️ **O mesmo buraco estava na cascata do FATOR** (`_fator_do_item`), três degraus adiante e na
  mesma tabela: a caixa de 12 que um fornecedor manda no código 1 decidia a conversão do produto
  que OUTRO manda no código 1. O produto até podia estar certo; a quantidade não estava, e o
  custo unitário saía dividido pelo fator do estranho.

  ⚠️ **`coalesce(id_fornecedor, 0)` na chave, e não coluna NOT NULL**: `id_fornecedor` é chave
  estrangeira e 0 não é fornecedor nenhum. O nulo segue querendo dizer "código global de
  verdade" — é o caso de `OMIE_PRODUTO` (o id do Omie), `EAN` (do fabricante) e `PDV_LEGAL`, que
  continuam valendo uma vez só. ⚠️ Os **quatro** `ON CONFLICT (sistema, codigo)` do sistema
  tiveram de citar a mesma expressão do índice novo, senão o Postgres recusa o upsert: dois em
  `omie/vinculo.py`, um em `pdv/vinculo.py` e o de `vincular_item`.

  ⚠️ **Não há o que deduplicar na migração**: a chave antiga era MAIS restritiva, então só existe
  uma linha por (sistema, código) e toda linha de hoje cabe na chave nova. A 067 só afrouxa.

  ⚠️ **O efeito em base COM dado**: item que antes casava sozinho pelo código de outro fornecedor
  passa a cair em PENDENTE. É a troca certa, e foi escolha — pendente aparece na conferência,
  casamento errado não aparece em lugar nenhum até o CMV do mês. **Sem recorrer à linha de
  fornecedor nulo** quando se sabe quem é: aceitá-la como reserva traria de volta a mesma colisão
  com outro nome.

- 🔑 **Trocar o produto de um item JÁ vinculado, na conferência** (mesmo pedido, 14/09/2026:
  *"uma opção para alterar o produto na nota na hora do recebimento, isto já deixaria tudo certo
  os produtos e estoque na nossa base"*). Até aqui só item **pendente** aceitava escolha de
  produto; item casado só abria a janela da conversão. Quando a nota chega casada no produto
  ERRADO, não havia o que fazer antes de lançar — e lançar é o que torna o erro caro.
  - O botão na linha é **"não é este produto"**, e abre a mesma busca do pendente sob o nome do
    produto atual ("hoje está em X — escolha o certo").
  - Com **"aprender"**, a troca **corrige** o de-para daquele fornecedor em vez de duplicá-lo;
    sem ele, a troca vale só para esta nota — é o caso do item que veio errado uma vez sem o
    código ter mudado de dono.
  - 🔑 **"Só nesta nota" ganhou botão** (23/10/2026, pedido do dono: *"gostaria de ter a opção
    de alterar o produto somente para esta nota, e não vincular os produtos"*). O servidor já
    aceitava `aprender=false`, mas a tela mandava sempre `true`. Agora a linha oferece
    **"vincular"/"trocar e vincular"** (aprende) e **"só nesta nota"** (não aprende). O item
    guarda `nota_itens.so_nesta_nota` (migração 132), que: aparece como etiqueta na linha;
    sobrevive à releitura do Omie (`atualizar_nota` guarda e devolve junto com o produto); e
    tira o código desse item do `vincular_fornecedores` — sem isso o botão "vincular
    fornecedores" gravaria `codigo_no_fornecedor`, o degrau 4 da conciliação, e a troca de
    uma nota só viraria vínculo pela porta dos fundos. Vincular de novo COM aprender limpa a
    marca. Suíte: `smoke_codigo_por_fornecedor` passo 4.
  - ⚠️ **Nota LANÇADA não se reponta** (`_item_de_nota_aberta`, 409): os movimentos estão no
    razão, que é append-only, e mudar só a linha da nota faria o documento discordar do
    lançamento. O caminho é estornar — a mensagem diz isso. Mesma disciplina de
    `arquivados/repontar`.

- 🔑 **Pré-cadastro sobre item já vinculado, quando é de propósito** (mesmo pedido: *"caso o
  produto não seja encontrado, podemos realizar um pré-cadastro nesta nota e apontamos que este
  precisa ser completado"*). `criar-produto` já criava o produto **RASCUNHO** com `origem='NOTA'`
  desde antes; o que faltava era a porta para o item que chegou **casado no errado** e cujo
  produto certo ainda não existe — sem ela, era preciso primeiro vinculá-lo a um produto qualquer
  para depois poder criá-lo.
  ⚠️ **Exige `substituir: true`, e a tela pergunta antes.** Sem a marca, um clique distraído
  criaria um segundo cadastro para um insumo que já tem o seu — e custo médio partido em dois é
  dos estragos mais caros de desfazer. A recusa virou **409** (era 400): conflito de estado, não
  pedido malformado — e `smoke_omie` afirmava o 400.
  ⚠️ **O rascunho se anuncia NA LINHA da nota** (`produto_status` no GET, etiqueta na célula). O
  alerta "completar cadastro" do início já existia, mas ele avisa a casa, não esta nota — e quem
  sabe a unidade e o fator é justamente quem está com a nota na mão.

- 🔑 **Lançar as conciliadas de uma vez, com prévia** (`services/notas_lote.py`,
  `compras/lote.tsx`, 05/10/2026). No ar havia 94 notas prontas esperando um clique cada,
  R$ 50 mil de compra fora do estoque — e enquanto esperam, a venda sai sem saldo (negativo,
  custo provisório) e o CMV fica sem a compra.
  🔑 **A prévia É o lançamento, ensaiado e desfeito**: cada nota passa pela MESMA
  `importador.lancar_nota` dentro de um `SAVEPOINT` que volta atrás. Reescrever as recusas na
  prévia seria a segunda cópia da regra, e ela divergiria na primeira recusa nova.
  ⚠️ **Três destinos, e o lote só lança o primeiro**: *pronta*; *conferir* (a nota declara
  conversão diferente da do cadastro, `fator_diverge` — nem a pedido o lote lança, é na tela da
  nota que alguém decide); *travada* (a frase é a do lançamento).
  ⚠️ **`ids` só RESTRINGE.** O servidor reclassifica na hora do clique; nota de outra loja, já
  lançada ou que deixou de estar pronta volta em `fora` com o motivo. Uma recusada não desfaz
  as outras (ponto de retorno por nota).
  ⚠️ **Da mais antiga para a mais nova**: o custo médio é calculado na ordem de lançamento.
  🔑 **A trava quase nunca é da nota, é do CADASTRO** — medido na base local: 594 notas
  travadas por produto sem unidade de estoque, o mesmo produto em várias. Por isso a prévia traz
  `destrava`: os cadastros que seguram notas, do que solta mais para o que solta menos. ⚠️ Isso
  ORIENTA, não decide — quem diz se a nota lança continua sendo o ensaio.
  ⚠️ **A suíte SEMPRE passa `ids`**: a base local tem notas conciliadas de verdade, e um lote
  sem `ids` lançaria todas. Cobertura: `tests/smoke_notas_lote.py` (27 checagens).

- 🔑 **Pedido vindo do inventário** (174, 02/12/2026): ao fechar a contagem, o que se pediu nela entra
  pela `adicionar_lote` (soma no aberto, observação "Inventário #N"). A regra e as armadilhas moram em
  `docs/memoria/estoque.md` (o módulo dono).

- 🔑 **"Vincular ao cadastro"** (175, 02/12/2026): o item pedido em texto livre passa a ser o produto
  (`POST /ordens-compra/{id}/vincular`, `vinculado_em/por`), guardando a descrição. Vale até depois de
  comprado (a nota ainda vem); cancelado ou recusado não. A unidade do pedido fica se o produto a usa; senão
  400 pedindo a unidade (a janela mostra as dele). ⚠️ Mesma regra do corrigir: aprovado, quem só pediu não
  vincula (tela e API). Do inventário, ver `estoque.md` (o pedido sem cadastro chega aqui em texto livre).

## Armadilhas já pagas

- 🔴 **Rota por número conferia a permissão e NÃO a loja** (validação de 29/09/2026). Ver,
  editar, lançar, atualizar do Omie, estornar e descartar nota — e vincular, criar produto e
  ignorar item — buscavam só pelo `id`: quem trabalha só na filial abria e LANÇAVA nota da
  matriz trocando o número (sequencial) na URL. Agora `_conferir_loja_da_nota` /
  `_conferir_loja_do_item` respondem **404** (403 confirmaria que existe). Rota nova por número
  começa por uma delas. Cobertura: `smoke_lojas_do_usuario` §2b.

- ⚠️ **E contagem somada da PÁGINA é a mesma mentira.** A tela de Compras somava `pendentes`
  das notas que tinham vindo na página carregada e chamava aquilo de "a fila da casa inteira" —
  verdade com 37 notas, mentira com 3.670: a pendente cai na página 4 e o botão "Reconciliar"
  simplesmente some, com a pendência continuando lá. A fila vem de `GET /notas/pendencias`, que
  é da casa inteira. Vale para todo número que resume uma lista paginada.

- ⚠️ **Lista sem total é lista mentirosa.** A tela de compras mostrava as 50 notas mais
  recentes de 3.670 e nada dizia que havia mais — a nota do mês passado simplesmente não
  existia. Toda listagem que pode crescer devolve o total em `X-Total` (helper único em
  `api/paginacao.py`) e ganha busca no SERVIDOR.

- ⚠️ **A prévia de custo da nota digitada divide pela quantidade EM ESTOQUE**, não pela da
  nota: mostrava R$ 20,60 por caixa onde o custo real era R$ 1,72 por unidade. A tela busca
  o fator em `/produtos/{id}/unidades` e diz "por UN" no número.

- **O local de estoque é do PRODUTO** (`produtos.id_local_padrao`, migração 017): uma nota traz
  congelado e seco na mesma folha, e um local por NOTA obrigaria a lançar duas vezes ou a
  aceitar o sorvete no estoque seco. O local da nota virou **reserva** — vale para o produto
  que ainda não tem um definido, e a tela da nota mostra o destino item a item antes de lançar
  (`local_destino`). Ordem no lançamento: local do produto → local passado no lançar → local da
  nota.

- Item de nota sem produto **não entra no estoque**. ⚠️ Barrava a nota inteira até a 1.4.09 — agora ela pode ser
  lançada EM PARTE (ver "Nota lançada em parte", no fim deste arquivo).

- ⚠️ No XML da NF-e, `vFrete` **ausente** e `vFrete` igual a **zero** são coisas diferentes:
  zero é o emitente dizendo "neste item não há frete". Tratar zero como ausente joga o item no
  rateio por valor e cobra dele um frete que a nota não pôs. Se **algum** item traz o campo, o
  rateio é do emitente e os outros recebem zero — senão o frete entraria duas vezes.

- 🔑 **As unidades que vêm nas notas agora têm de-para** (09/09/2026, decisão do dono: *"conforme
  as unidades vão chegando pelas notas podemos ir vinculando ou cadastrando"*).

  ⚠️ **O silêncio que isto conserta.** Item de nota com unidade desconhecida **não parava** o
  lançamento — e continua não parando, o que é certo: recusar a nota inteira por falta de uma
  linha de cadastro seria pior. O que acontecia é que a conversão não achava caminho e a
  quantidade entrava **1:1**. Dez BJ de um produto contado em KG viravam dez quilos no razão, e o
  custo unitário saía dividido por dez. Nada avisava, e a diferença só aparecia no CMV do mês.

  ⚠️ **Mas o 1:1 só morde quem NÃO tem embalagem cadastrada.** `PUT /produtos/{id}/unidades`
  copia a unidade padrão para `um_compra`/`fator_compra`, e esse é o ÚLTIMO degrau de
  `_fator_do_item` — que não olha a unidade da nota. Tendo embalagem, o fator dela responde para
  qualquer texto. O caso real são os **607 produtos que vieram do Omie sem unidade nenhuma**,
  porque o importador descarta a unidade que não existe aqui (deixá-la entrar rebentava a chave
  estrangeira e derrubava a carga dos 2.198 por causa de um).
  ⚠️ A primeira versão da suíte montou um produto COM embalagem e "provou" um defeito que não
  existia naquele cenário — a conta já vinha certa sem de-para nenhum.

  🔑 **Por que de-para e não importar as unidades do Omie.** O cadastro de lá tem **603
  unidades** (`geral/unidade/ListarUnidades`, que só aceita `{"codigo": ""}` — as formas de
  paginar ele recusa), e é uma tabela **global e compartilhada**: `%`, `01`, `1/4`, `12X4`,
  `18x4x4`. Mesmo restrito às que os produtos da casa usam sobram **57 siglas para uns doze
  conceitos** — `PC` (194 produtos), `UNID` (74), `UND`, `UN1`, `1 UNID`, `UM` e `1` são todas
  "unidade"; `PT` (55), `PAC`, `PK` e `SC` são todas "pacote". Criá-las como unidades faria o
  combo do cadastro oferecer sete coisas com o mesmo significado — e **unidade diferente não
  converte**, então o custo pararia de fluir do jeito mais silencioso possível.

  ⚠️ **Apelido não é unidade**: sem grandeza, sem fator, fora de todo combo. Quem tem grandeza e
  fator continua sendo `unidades_medida`, e é lá que nasce a unidade que realmente falta (metro).
  A tela diz isso com todas as letras — traduzir para "a mais parecida" é como o custo para de
  fluir.

- 🔑 **Juntar unidades repetidas** (23/10/2026, pedido do dono: *"1UNID/UN/UN1 é tudo UN …
  considerar somente uma"*). O receio acima aconteceu: no ar `1UNID`, `UN1` e `UNID` foram
  CADASTRADAS como unidades (e `PAC`, `PCT`, `PT` são três "PACOTE"), e o de-para não as alcança
  — ele recusa traduzir unidade cadastrada. `unidade_apelidos.juntar` (rotas
  `GET|POST /unidades-medida/{sigla}/juntar`, tela "Unidades repetidas" em Tabelas de apoio):
  - só junta a MESMA medida (grandeza e `fator_base` iguais; CX12×DZ e KG×G recusados, 409);
  - reescreve as cinco colunas com FK (`produtos.um_estoque/um_compra`, `fichas_tecnicas.
    rendimento_um`, `ficha_itens.um`, `produto_unidades.um`) e duas sem FK que descrevem o
    presente (`inventario_itens.um_informada`, `etiquetas.um`); compra repetida com o MESMO fator
    sai (a padrão passa para a que fica, em dois passos por causa do índice "uma padrão");
    fatores diferentes = 409 listando os produtos;
  - reaponta os apelidos que apontavam para a absorvida, APAGA a unidade e a grava como apelido
    da principal — nota e catálogo do Omie com a sigla velha entram na principal sozinhos;
  - ⚠️ **NÃO reescreve** `estoque_movimentos.um` (append-only), `nota_itens.um_nota`,
    `produtos.um_omie` nem `cmv_movimentacao.um_estoque`. Quem compara esses com o cadastro passa
    pelo de-para: `sql_resolvida('m.um')` em `estoque._ultimo_medio_conhecido` e `custo_referencia`;
    `resolver` no catálogo do Omie (a unidade que chega) e em `_cmc_na_unidade_daqui`.
  Suíte: `smoke_unidade_apelidos` seção 5b; roteiro no `verificar.mjs` junto da fila.

  ⚠️ **A fila é uma CONSULTA, não uma tabela** (`unidade_apelidos.pendentes`): o que apareceu em
  `nota_itens`, menos o que já é unidade, menos o que já foi traduzido. Mesma decisão da fila de
  envio ao PDV — uma fila mantida à mão precisaria ser alimentada em todo lugar que grava um item
  de nota, e o próximo lugar nasceria sem ela. Ela traz **exemplos** de produto junto: "BJ"
  sozinho não diz nada, "BJ em CHAMPIGNON FATIADO" é bandeja.

  ⚠️ **A tradução é resolvida UMA vez e usada nos três lugares** do cálculo (o fator do item, a
  comparação com a unidade de estoque e a conversão por grandeza). Traduzir em um só faria a nota
  casar a embalagem e errar a comparação. O texto CRU continua gravado em `nota_itens.um_nota` —
  é o que o fornecedor mandou, e é por ele que a fila reconhece o caso.

  ⚠️ **Vale para as PRÓXIMAS notas.** O razão é append-only: o que já entrou se corrige por
  estorno, e a tela avisa. `calcular_nota` roda na criação, na correção e no vínculo do item —
  **não no GET**.

- ⚠️ **`GET /usuarios` traz 100 por padrão, e isso derrubou ONZE suítes** (09/09/2026). O usuário
  de teste fica inativo entre as rodadas (`smoke_fundacao` o exclui no fim, e exclusão de usuário
  é lógica); com a base acumulando **148 inativos** de rodadas anteriores e a ordem sendo
  `ativo DESC, nome`, ele caiu para fora da primeira página. A busca não o achava, o POST batia em
  409 "já existe", o login falhava — e onze suítes passaram a **comparar 401 com 403**, cada uma
  acusando um defeito de permissão que não existia. As buscas de fixture passam `limite=500`.
  🔑 **O sintoma aparecia longe da causa e crescia sozinho com o tempo**, que é o pior tipo: a
  bateria passou 42/42 duas vezes seguidas hoje antes de começar a falhar, sem ninguém mexer em
  permissão nenhuma.

- 🔑 **A nota cancelada no Omie vira CANCELADA aqui** (09/10/2026). Relato do dono: a NF 87313
  (VALLE-BLU) foi cancelada no Omie e seguia IMPORTADA, com o item na fila. O status
  `CANCELADA` existia no schema desde a 009 e as filas já o excluíam — mas nada o aplicava.
  - `mapeadores.situacao_no_omie(bruto)` lê a marca pelo SENTIDO do nome do campo (qualquer
    chave com "canc" nos blocos de cadastro e cabeçalho: valor S, ou data preenchida), e
    devolve as marcas lidas. ✅ **Confirmado no ar em 09/10/2026, na NF 87313** — o Omie manda, em `infoCadastro`: `cCancelada: "S"`, `dCanc: "08/10/2026"`, `hCanc`, `cUsuarioCanc: "WEBSERVICE"` (e `cFaturado`, `cRecebido`, `cBloqueado`, `cDevolvido`; a etapa seguiu 40). ⚠️ Ela foi cancelada às 11:19 e importada às 19:00 do mesmo dia: JÁ CHEGOU cancelada, que é o caminho do `gravar_nota`. Antes disso valia o aviso: ⚠️ **O nome real do campo NÃO foi confirmado**: as fixtures não
    trazem nota cancelada, e a da suíte usa `infoCadastro.cCancelada` por suposição. Por isso
    `GET /notas/{id}` devolve `situacao_no_omie` (etapa e marcas, tiradas do `bruto` guardado)
    — é por ali que se confere no ar.
  - Onde é aplicada: `gravar_nota` (nota que já chega cancelada nasce CANCELADA),
    `atualizar_nota` (o botão "atualizar do Omie" cancela, e DESFAZ se o cancelamento sumir
    de lá) e `mudou_no_omie` (a busca automática, pelo cabeçalho da LISTA — só se a lista
    trouxer a marca; senão, só o botão resolve).
  - ⚠️ **`calcular_nota` ressuscitava a cancelada**: ele regrava IMPORTADA/CONCILIADA a cada
    religação. Agora poupa `CANCELADA` como já poupava `LANCADA`. `reconciliar` também não
    procura produto para item de nota cancelada, e `lancar_nota` recusa com 409.
  - ⚠️ **Nota LANÇADA e cancelada no Omie NÃO é estornada sozinha.** Ela entra em `travadas`
    com o campo `cancelada`, e a frase da busca manda estornar. A mercadoria já está no razão.
  - ⚠️ **Efeito observado na 87313 e não explicado**: depois de cancelada, o Omie devolveu o
    item com "ignorar item" ligado e sem o id do produto. A regra antiga (item ignorado no
    Omie entra ignorado aqui, e some da fila) segue valendo; propus ao dono não ignorar sozinho
    quando o item vem sem produto, e ele ainda não respondeu.
  - Tela: etiqueta `cancelada`, aviso no topo da nota e sem o botão de lançar. O conector
    aceita `CANCELADA` no filtro de `notas_entrada`.
  - Cobertura: `tests/smoke_nota_cancelada.py` (23), em transação desfeita, com Omie de mentira.

- 🔑 **"Atualizar do Omie" para TODAS as notas não lançadas** (`POST /notas/atualizar-do-omie`,
  `importador.atualizar_abertas`, botão na listagem de notas, 09/10/2026). Pedido do dono:
  *"hoje temos o Atualizar do Omie somente quando estamos na nota."* É o botão da nota
  repetido para cada IMPORTADA/CONCILIADA de origem Omie — o mesmo `atualizar_nota`, então os
  vínculos são mantidos e a cancelada lá vira cancelada aqui.
  - 🔑 **Em LEVAS, e quem pede a próxima é a tela.** Cada nota é uma chamada ao Omie, com
    0,6 s entre elas (`INTERVALO_MINIMO` do cliente). A rota faz até 50 por requisição (30 por
    padrão) e devolve `proximo`; o laço da tela segue até ele vir nulo, mostrando o andamento
    no próprio botão. Uma requisição só para centenas morreria no tempo limite com metade
    feita. ⚠️ O laço da tela tem teto de 40 voltas.
  - ⚠️ **Ponto de retorno por nota** (`SAVEPOINT`): uma que falha é contada em `falhas`, com
    o motivo, e as outras seguem. ⚠️ **Cinco falhas SEGUIDAS param a leva**
    (`parou_por_falhas`), e a tela mostra isso como ERRO — conta bloqueada só piora insistindo.
  - ⚠️ "Com valor diferente" é o que a resposta consegue dizer: item trocado pelo mesmo preço
    é reescrito e conta como "igual".
  - ⚠️ Permissão `compras.notas`, a do botão de dentro da nota — NÃO `integracao.omie`.
  - ⚠️ Nota LANÇADA e nota CANCELADA ficam de fora da leva; a lançada nem é consultada.
  - No conector: `atualizar_nota_do_omie` e `atualizar_notas_abertas_do_omie`.
  - Cobertura: `smoke_nota_cancelada.py`, seção 6 (36 no total), e o botão no `verificar.mjs`.
    ⚠️ O navegador NÃO confirma a releitura: a base local tem centenas de notas abertas.
- 🔑 **A nota EXCLUÍDA no Omie fica `NAO_ENCONTRADA`** (1.1.114, migração 126, pedido do dono:
  *"notas … excluídas [no Omie]; caso já tenham sido importadas, ao atualizar, devem ficar com um
  status de não encontrada no Omie. E ficar igual a cancelada, sem poder lançar"*).
  - `cliente.nao_existe(texto)`: as frases do Omie para "não achei" (não cadastrado/encontrado,
    não existem registros, Client-5113, excluído) — e o `ErroOmie.nao_existe`. ⚠️ **Credencial e
    bloqueio NÃO contam** (`NAO_E_REGISTRO`: chave, aplicação, token, bloqueio, consumo
    redundante, aguarde): confundir marcaria TODAS as abertas no dia em que a chave vencesse.
  - Essa recusa não é mais repetida 4 vezes (era o caminho do HTTP 500) — insistir não traz a nota.
  - `importador.marcar_nao_encontrada` (nunca a LANÇADA: o estoque dela está no razão). O botão da
    nota responde 200 com `nao_encontrada`; a releitura em levas a põe em `nao_encontradas` e NÃO
    conta como falha seguida. `atualizar_nota` a devolve a IMPORTADA se o Omie voltar a responder.
  - Todo `<> 'CANCELADA'` das filas virou `NOT IN ('CANCELADA', 'NAO_ENCONTRADA')` (pendências,
    início, alertas, reconciliar, vincular fornecedores, `calcular_nota`); o `lancar` recusa com 409.
  - ⚠️ `status` era varchar(12); a 126 alarga para 20.
  - Fixture: o recebimento `990000126` responde a falta (`_fixture` levanta o `faultstring`).
  - Cobertura: `smoke_nota_atualizada.py` seção 5b.
- 🔑 **Um botão só: "Sincronizar com o Omie"** (1.1.114, pedido do dono: *"unindo o buscar no Omie e
  o atualizar do Omie"*). Busca as NOVAS (`integracao.omie`) e relê as abertas (`compras.notas`);
  cada metade com a chave dela, e a frase junta as duas. ⚠️ Pergunta antes (é uma consulta por nota).
- 🔑 **"Lançar as conciliadas" relê do Omie antes de abrir** (pedido do dono: *"para garantir a
  igualdade"*). Sem `compras.notas` abre direto; releitura que falha abre o lote COM o aviso de que a
  prévia pode estar velha.
- ⚠️ O `verificar.mjs` agora CONFIRMA a sincronização (traz as novas e relê as abertas da base local).
- 🔑 **Duas opções de notas na integração do Omie** (migração 130, pedido do dono, 23/10/2026: *"1-Lançar
  notas recebidas (ao puxar uma nota recebida, já fazer o lançamento no estoque) 2-Somente recebidas
  (irá buscar somente as notas recebidas)"*). Colunas em `integracoes`: `so_recebidas`,
  `lancar_recebidas`, `lancar_recebidas_desde`, `aguardando_recebimento_desde`. Nascem desligadas.
  - **"Recebida" é a marca `infoCadastro.cRecebido = "S"`**, não o número da etapa (`cEtapa`): o de-para
    das etapas não está documentado. No ar, em 23/10/2026: NF 30018 com etapa 40, `cFaturado S`,
    `cRecebido N`; NF 3040633 com etapa 80, `cRecebido S`. `situacao_no_omie` devolve `recebida`
    True/False/**None** — sem a marca é "não sei", e "não sei" ENTRA (perder compra por falta de campo
    é pior). ⚠️ Não se sabe se a LISTA (`ListarRecebimentos`) traz `infoCadastro`: quando traz, a não
    recebida é pulada sem pedir o detalhe; quando não, o detalhe decide (uma chamada por nota
    pendente a cada busca).
  - **Somente recebidas**: a não recebida NÃO é gravada. Como nada aqui lembra dela, a busca guarda a
    data da mais antiga em `aguardando_recebimento_desde` e a `janela` automática recua até ela (teto
    `JANELA_PADRAO`, 60 dias). Busca de janela curta que não a alcançou não a apaga
    (`_lembrar_aguardando`). Notas já importadas antes de ligar continuam na fila.
  - **Lançar notas recebidas** (`importador.lancar_as_recebidas`): é o `notas_lote.lancar` (mesmas
    recusas, e a de conversão divergente fica para conferir), no fim de `sincronizar_completo` (botão e
    agenda, depois da religação) e da releitura das abertas (`POST /notas/atualizar-do-omie`).
    ⚠️ **Só nota importada DEPOIS de ligar** (`lancar_recebidas_desde`): no ar havia 29 conciliadas
    esperando — ligar não pode despejá-las no razão. ⚠️ **Assina quem ligou** (`agenda_id_usuario`, o
    último a salvar a integração), não quem clicou. ⚠️ Nunca retroativo a período fechado. Auditoria
    `lancar` com `automatico: true`.
  - Recebida no Omie DEPOIS de importada: `mudou_no_omie` a relê quando a lista traz a marca; senão a
    releitura das abertas resolve.
  - Cobertura: `smoke_notas_recebidas.py` (transação desfeita, Omie de mentira; a parte 5 pela API).
- 🔑 **"Lançar notas recebidas" cobre as antigas, as ajustadas e o caminho de VOLTA** (1.1.139,
  27/10/2026, pedido do dono: *"notas que vieram e estão com algum problema … quando ajustar ao rodar
  a sincronização devem realizar o processo automaticamente e caso tenha nota presa de antes de
  marcar … também … foi recebida, depois voltada para conferência, no sistema deve estornar e voltar
  para conferência, e depois quando recebida novamente no Omie, atualizar sozinha"*). Sem migração.
  - `lancar_as_recebidas` não filtra mais por `lancar_recebidas_desde` (a coluna fica, só informa):
    TODA nota aberta cuja marca guardada diz recebida. A travada por item/conversão entra na busca
    seguinte ao ajuste (a seleção é refeita a cada rodada). ⚠️ A antiga só vale depois de RELIDA
    (marca velha no `bruto`): a releitura das abertas do botão, ou a etapa que muda na lista.
  - 🔑 **A ETAPA é o gatilho** (`mudou_no_omie`, campo `etapa`): a lista traz `cEtapa` (a marca
    `cRecebido`, talvez não), comparado com o `cEtapa` do `bruto` guardado. Mudou → o detalhe decide.
    Vale para a aberta (relê, e a marca nova lança) e para a LANÇADA (`_lancada_mudou_de_etapa`).
  - LANÇADA: **estorna só quando ERA recebida (no `bruto`) e o detalhe diz que não é mais** (e não
    cancelada). Estorno NA DATA ORIGINAL de cada movimento (`estornar_lancamento(na_data_original=True)`,
    a mesma função do botão de estorno), depois `atualizar_nota` (vínculos preservados) → a nota volta
    a CONCILIADA/IMPORTADA. Recebida de novo, a etapa muda outra vez e ela é lançada sozinha.
    Ainda recebida (etapa andou entre etapas de recebida) ou lançada à mão nunca recebida: só o
    `bruto` é trocado, para não pedir o detalhe a cada busca. Assina `agenda_id_usuario`; auditoria
    `estornar` com `automatico: true`.
  - ⚠️ **Período fechado NÃO estorna**: a recusa do `_travar_periodo_fechado` vira `travadas` com
    `campos: ["recebimento_desfeito"]` e `motivo` (a tela de integração mostra). Sem a opção ligada,
    etapa sozinha na lançada nem pede o detalhe.
  - 🔑 **A vigia** (`VIGIA_DIAS = 30`, `_com_vigia`): com a opção ligada a lista é varrida pelo menos
    30 dias para trás (janela automática E a de `dias`; o `desde` manda sozinho) — senão o recebimento
    desfeito de uma nota de duas semanas ficaria fora da janela. Lista é barata; detalhe só com etapa
    mudada.
  - 🔑 **O CORTE de data** (migração 136, `integracoes.lancar_recebidas_corte`): só nota com
    `coalesce(data_entrada, data_emissao)` a partir dele é lançada sozinha. O dono escolheu
    **01/10/2026** (a 136 grava na linha do Omie que existe, só onde está nulo): no ar havia 17
    IMPORTADA de setembro e outubro, várias de equipamento e obra (ARTICO refrigeração R$ 17.971,
    AM Vidros, a NF 23 de R$ 20.000 sem emitente) que ninguém lançou de propósito. Campo de data na
    tela da integração; o PUT só mexe nele quando o campo VEM (`model_fields_set`), nulo limpa.
    ⚠️ O estorno do recebimento desfeito NÃO olha o corte.
  - Resposta: `desfeitas` (botão, agenda e a tela de integração listam). Cobertura:
    `smoke_notas_recebidas.py` 4–4i (55) e `verificar-opcoes-notas-omie.mjs` (5).
- 🔑 **Recebida de novo no Omie → LANÇADA aqui, também pelo botão da nota** (1.3.10, 06/11/2026,
  pedido do dono: *"quando uma nota … é lançada, e estornada no Omie, ela retorna para conciliada no
  botane. Mas quando é recebida novamente no Omie, deve ser atualizado o status dela no botane"*).
  Visto no ar: a NF 11739 (#797) relida pelo "Atualizar do Omie" às 15:16 com `cRecebido S` ficou
  CONCILIADA e foi lançada à mão sete segundos depois — o botão da nota só relia, e quem lançava era a
  busca completa, que no ar roda UMA vez por dia (19h).
  - `POST /notas/{id}/atualizar-do-omie` chama `lancar_as_recebidas_seguro(cur, id_unidade, [id])`
    depois da releitura: com "lançar notas recebidas" ligado, a recebida é lançada na hora pelas
    MESMAS regras (assina `agenda_id_usuario`, período fechado recusa, conversão a conferir fica).
    A resposta ganha `lancada: true` e a frase diz; presa, `nao_lancada` com o motivo. Desligada, nada.
  - ⚠️ **A nota que já foi lançada aqui não olha o CORTE** (`EXISTS` movimento `origem_tipo='NOTA'`
    dela): o estorno do recebimento desfeito nunca olhou, e sem isso a nota de antes do corte
    estornada sozinha nunca mais voltava sozinha.
  - Cobertura: `smoke_notas_recebidas.py` 4j e 4k (61 no total). A prova de que a 4j pega: tirando a
    exceção do corte, ela cai.
  - ⚠️ A #777 (NF 358317, estornada sozinha em 27/10, 80→40) ainda respondia `cRecebido N`, etapa 40
    ao ser relida em 06/11 15:17 — e foi lançada à mão. Se lá ela estava recebida, o Omie não estava
    dizendo; vale conferir no Omie.

- 🔑 **A situação RECEBIDA** (1.3.30, migração 168, 26/11/2026). Pedido do dono: *"quando no Omie
  estiver desmarcada a opção Somente recebidos, vamos criar uma nova situação na nota, a situação
  Recebido … a nota vem do Omie como Conciliada, aí o usuário vai ter a opção de marcar ela como
  Recebida, onde depois outro usuário pode verificar as recebidas e no Omie fazer o recebimento dela,
  aí ela vem para o sistema como Lançada. Ao marcar … abrir uma tela para o usuário informar o nome de
  quem recebeu, informação obrigatória."*
  - Colunas `recebido_por` (TEXTO digitado: quem recebe na porta nem sempre tem usuário),
    `recebido_em`, `recebido_id_usuario` (quem marcou). Status `RECEBIDA`.
  - `POST /notas/{id}/receber` (`compras.notas`): só **CONCILIADA**, só **origem OMIE** e só com
    **"Somente recebidas" desligado** (com ela ligada a não recebida nem é importada). 409 em cada
    recusa, com a frase. `GET /notas/{id}` devolve `pode_receber` com a MESMA regra (é o que mostra o
    botão) e `recebido_marcado_por`. `DELETE /notas/{id}/receber` desfaz (só a RECEBIDA → CONCILIADA,
    apaga o nome). Auditoria `receber` / `desfazer_recebimento`.
  - ⚠️ **Não mexe no estoque.** Quem lança continua sendo o lançamento: a sincronização com "Lançar
    notas recebidas" ligado (a nota recebida no Omie é lançada sozinha) ou o botão. A RECEBIDA entra
    em tudo que é "aberta": releitura das abertas, `lancar_as_recebidas`, lote "lançar as
    conciliadas", "a lançar" da lista, Início, alerta de não lançadas, conferência do CMV, produtos em
    uso, relatório de compras.
  - 🔑 **O nome FICA na nota depois de lançada**, e é por ele (`recebido_por IS NOT NULL`) que:
    `calcular_nota` devolve a nota a RECEBIDA e não a CONCILIADA (com item pendente ela é IMPORTADA, e
    volta RECEBIDA quando o item é resolvido); `estornar_lancamento` (botão e recebimento desfeito no
    Omie) a devolve a RECEBIDA — a mercadoria chegou, só o Omie voltou atrás.
  - Tela: botão "Marcar como recebida" (janela com "Quem recebeu", obrigatório), "Desfazer
    recebimento", linha "Recebida por X em data · marcada por Y"; filtro "recebida" na lista, com o
    nome na linha. Relatório de compras: coluna "Recebido por" e a situação "recebidas".
  - Cobertura: `smoke_nota_recebida.py` (28) e `verificar-entradas-nota.mjs` (partes 1 e 2). ⚠️ A
    limpeza da suíte deixa CANCELADA a nota lançada e estornada (tem movimento, não se apaga): recebida,
    ela entrava no "a lançar" e o `verificar.mjs` contava uma nota a mais por rodada.
  - ⚠️ O "a lançar" do `verificar.mjs` passou a somar `status=RECEBIDA` também.

## Alerta da ordem de compra para quem compra, e a contagem no sino (03/12/2026, sem migração)

🔑 Pedido do dono: *"criar a notificação/alerta quando tem ordem de compra pendente de compra e aprovação
pelas pessoas competentes"*. O alerta de aguardar aprovação já existia (165), mas o sino do topo era só um link.
- `compras.ordem_a_comprar` (novo, chave `compras.ordem_comprar`): "Pedido de compra esperando ser
  comprado", abre `/compras/ordens?aba=A_COMPRAR`. `compras.ordem_aguardando` (quem aprova) igual.
- Os dois ficam CRÍTICOS com pedido "Urgente — hoje" esperando, e o detalhe diz quantos são.
- 🔑 **O sino conta** (`barra-superior.tsx`, `#sino-contagem`): quantos alertas a pessoa tem (o
  `/alertas` já filtra pela permissão), vermelho com crítico, título com os nomes. Busca ao abrir, a cada
  3 min e ao trocar de tela (no máximo 1×/min). No celular, onde o sino não aparece, um ponto no avatar
  (`#avatar-ponto`) e a contagem ao lado de "Alertas" no menu do usuário.
- ⚠️ É dentro do sistema (sem WhatsApp/e-mail): mensagem para fora pediria modelo aprovado na Meta.
- `smoke_inventario_pedir` deixava uma linha A comprar por rodada ("PEDIR COMPRADO NNNNNN"; a 2ª
  contagem soma e a observação vira "Inventário #A · Inventário #B") — 17 abertas empurravam o roteiro
  de navegador para fora da página. A limpeza passou a casar cada pedaço da observação.
- Cobertura: `smoke_ordens_compra.py` (5b) e `verificar-sino-e-janela.mjs` seção 1.

## Filtro "Pedido por" e pelo item pedido (10/12/2026, 1.3.85, sem migração)

Pedido do dono: *"incluir um filtro na tela de ordem de compra para filtrar por quem pediu ou por item pedido"*.
- O **item** já era a busca (`busca`, nome/descrição/código); ganhou o rótulo "Item pedido ou código…".
- **Pedido por**: `GET /ordens-compra?pedido_por=<id>` e `GET /ordens-compra/solicitantes` (quem já pediu na
  loja, com o setor). 🔑 Soma-se ao `so_de` (166): quem só vê os próprios e manda outro id recebe lista vazia,
  e `/solicitantes` devolve só ele mesmo; a tela nem mostra a lista suspensa para quem não vê todos.
- Relatório: filtro `pedido_ordem` (escolha) e o Imprimir lista leva a busca e o Pedido por da tela.
- URL: `?pedido_por=`. Cobertura: `smoke_ordens_compra` 5c e `verificar-ordens-compra` seção 12.

## Relatório "Ordem de compra — lista simples" (10/12/2026, 1.3.87, sem migração)

Pedido do dono: *"gerar um relatório da Ordem de compra apenas com Nome do produto, quantidade e observação e filtro
por categoria"*.
- `ordens-compra-simples` em `exportacao_catalogo.py` (`_ordens_compra_simples`): a MESMA `consulta_da_lista`, três
  colunas (Produto, Quantidade com a unidade — "10 KG" —, Observação), ordem alfabética. Filtros `situacao_ordem` e
  `categorias` (o de sempre). Respeita o `_ordem_so_de` (quem só vê os seus imprime os seus).
- `consulta_da_lista` passou a trazer `p.id_categoria`. ⚠️ Item fora do cadastro não tem categoria: com filtro de
  categoria, fica de fora.
- Botão "Lista simples" na tela, ao lado do "Imprimir lista", com a aba atual como situação.
- Cobertura: `smoke_ordens_compra` seção 9.

## Notas de entrada: só Sincronizar e Relatório à vista (10/12/2026, 1.3.89, sem migração)

Pedido do dono: *"ajustar a tela da NF mantendo somente o botão do sincronizar no omie e relatorio de compras. os
demais botões colocar dentro do botão Mais"*. "Sincronizar com o Omie" virou o botão principal (verde) e o "Relatório
de compras" saiu do Mais; Importar XML, Digitar nota, Lançar as conciliadas, itens em cadastro arquivado, Reconciliar
e Vincular fornecedores foram para o Mais. ⚠️ Isso desfaz a decisão antiga "o lote fica sempre à vista para quem
lança" — por pedido do dono. O `<input type=file>` do XML continua fora do menu (o botão do menu só o aciona).

## Recusar com motivo PRÉ-LISTADO (10/12/2026, 1.3.90, sem migração)

Pedido do dono: *"quando rejeitar uma ordem de compra - solicitar motivo já pre listados ex: já tem em estoque, adiar
pedido (necessário solicitar novamente), pedido incorreto"*.
- `ordens_compra.MOTIVOS_RECUSA` (TEM_ESTOQUE, ADIAR, INCORRETO, OUTRO) é a fonte única; a tela lê de
  `GET /ordens-compra/motivos-recusa`. `POST /recusar` recebe `motivo_codigo` (obrigatório) + `motivo` (complemento;
  obrigatório só em OUTRO). `texto_do_motivo` monta o que se grava em `motivo_recusa`: "Já tem em estoque: no freezer
  2" — sem coluna nova, a aba Recusados e o relatório leem como sempre.
- ⚠️ Recusar SEM motivo deixou de valer (era opcional): 422. Página antiga em cache que mande só `motivo` (texto) vale
  como Outro.
- Auditoria grava o texto e o código. Tela: rádios `[data-motivo-recusa]` + "Complemento"/"Qual motivo".
- Cobertura: `smoke_ordens_compra` 5b, `verificar-ordens-compra` (motivos na janela).
- **Selecionar todos** (10/12/2026, 1.3.90, pedido do dono: *"incluir um checkbox pra aprovar em lote"*): caixinha
  `#ordem-selecionar-todos` na barra da lista, onde há caixinhas (Aguardando para quem aprova, A comprar para quem
  compra). Marca a PÁGINA (a lista é paginada), fica no meio-termo com parte marcada. Os botões "Aprovar N"/"Recusar
  N"/"Marcar N como comprado" já existiam. Coberto em `verificar-ordens-compra`.
- **Saber mais + quadro fixo** (10/12/2026, 1.3.91, pedido do dono): a frase da ordem de compra foi para o
  `explica` do CabecalhoTela (atrás do "saber mais"; antes era aberta de propósito, desde 23/11). E o quadro de incluir
  produtos aparece em TODAS as abas (era só nas abertas): ao escolher Comprados/Recusados o quadro sumia e a lista
  subia — a tela pulava. Medido: as abas ficam na mesma altura nas quatro.

## Painel de compras — variações de preço de compra (10/12/2026, 1.3.92, sem migração)

Pedido do dono: *"hoje so temos o que o custo subiu dentro do CMV, que acompanha a configuração de periodo, podemos ter
um painel dentro do compras e podemos inicar com esta informação. um filtro de periodo, conforme o padrão. por produto,
fornecedor, categoria. e apresentar as variações de preço de compra"*.
- Tela `compras/painel/` (menu Compras › Painel, chave `compras.notas` ou `cmv.relatorios`); rota
  `GET /compras-painel/precos` (+ `/precos/{id_produto}`, a série); conta em `services/compras_painel.py`.
- 🔑 **"Antes" = a última compra ANTERIOR ao período** (ou a primeira dentro dele, sem anterior — `antes_no_periodo`).
  O "O que subiu de preço" do CMV (`relatorios.evolucao_de_preco`) compara primeiro × último DENTRO do período e exige
  2 compras: o insumo de compra mensal nunca aparecia lá. Os dois convivem; o do CMV ficou como estava.
- 🔑 Impacto = (último − antes) × qtd do período; grupos com variação ponderada = Σimpacto / Σ(antes × qtd).
- ⚠️ Por FORNECEDOR, a comparação é do par produto×fornecedor (trocar de fornecedor não vira aumento de ninguém);
  com filtro de fornecedor, o "antes" é o daquele fornecedor. Por categoria, soma das linhas de produto.
- Período pelo padrão (AtalhosDeData): sem data na URL, o mês corrente; "Todos" = `de=2000-01-01` (o par vazio já é o
  mês). As opções de categoria/fornecedor saem do período ANTES dos filtros (senão escolher um esvaziaria a lista).
- Só loja atual (sem Ver loja/rede por ora). Sem relatório/impressão ainda — se pedirem, sai da mesma conta.
- Cobertura: `smoke_compras_painel.py` (35, cenário próprio no ano 2031, apaga ao fim) e `verificar-compras-painel.mjs` (12).

## Receber a nota com produto não reconhecido + observação do recebimento (11/12/2026, 1.3.93, migração 204)

Pedido do dono: *"MOSTRAR O BOTÃO DE RECEBER NOTA MESMO EM CASOS DE NOTAS COM PRODUTO NÃO RECONHECIDO. Quando pedir o
nome de quem recebeu, na mesma tela, colocar um campo observação, não obrigatorio"*.
- `pode_receber` e `POST /notas/{id}/receber` aceitam **IMPORTADA** além de CONCILIADA (ainda: só Omie, só com
  "Somente recebidas" desligado, e só se ninguém marcou — `recebido_por` nulo).
- 🔑 **A IMPORTADA marcada CONTINUA IMPORTADA** (não se lança com item pendente): o recebimento fica nas colunas e o
  `calcular_nota` já existente a leva a RECEBIDA quando o último item é resolvido (a regra `recebido_por IS NOT NULL`
  da 168). Desfazer nela apaga nome/observação e a deixa IMPORTADA.
- ⚠️ Por isso o filtro "recebida" (status RECEBIDA) da lista e do relatório NÃO traz a importada já marcada — ela
  aparece entre as importadas, com o nome na linha. A tela da nota diz "fica recebida quando os itens sem produto forem
  resolvidos".
- Migração 204: `notas_entrada.recebido_observacao text` (só ADD COLUMN IF NOT EXISTS). Corpo do POST: `observacao`
  (opcional, até 500, aparada; vazia = nula). Aparece na linha "Recebida por…" da nota e no relatório de compras (por
  nota), coluna "Obs. do recebimento".
- Cobertura: `smoke_nota_recebida.py` (seção 2b e o relatório).

## Ordem de compra: "maço", unidade pelo nome e solicitante na lista simples (11/12/2026, 1.3.96)
🔑 Relatado pelo dono: *"foi digitado 1 maco de salsinha, e o sistema interpretou como 1 MAÇA … temos esta unidade,
que é o MAÇO. no relatório, a unidade pode ser apresentada pelo nome completo. MC -> MAÇO … No relatório simples da
ordem de compra, colocar o filtro de solicitante"*.
- Causa: "maco" não estava no mapa de `ordens_compra_lista._UNIDADES`, ficou entre as palavras do produto, e a raiz
  dele ("mac") é a de maçã. Agora `"MC": ("mc", "maco", "macos")` e, quando o mapa não conhece, `_unidade_pelo_nome`
  procura o NOME da unidade no cadastro (sem acento, singular/plural: "garrafas" → GF, "quilogramas" → KG).
  ⚠️ "molho" NÃO entrou: "2 molho de tomate" é produto.
- Relatórios da ordem de compra (completo e lista simples): a unidade sai pelo nome do cadastro
  (`_nomes_das_unidades`: MC → MAÇO, UN → UNIDADE); sigla fora do cadastro fica como veio.
- Lista simples ganhou o filtro `pedido_ordem`, rotulado agora "Solicitante (pedido por)" nos dois; a tela passa o
  solicitante filtrado para os dois botões.
- Cobertura: `smoke_ordem_lista` seção 6, `smoke_ordens_compra` (solicitante e unidade na simples).
- 🔴 **(13/12/2026, de novo, relatado pelo dono)** *"ao digitar MAÇO, unidade, está encontrando MAÇA, produto"* —
  na lista da ordem de compra E da nova solicitação (o mesmo leitor). Causa: a palavra depois do número era
  `[a-zA-Zçã]+`, sem o **Ç maiúsculo**: "1 MAÇO" parava em "MA", e o "MAÇO" inteiro ia para o nome. Agora
  `[^\W\d_]+` (qualquer letra, acento e caixa). E **sem número**, a unidade na FRENTE vale ("maço de salsinha",
  "caixa de leite"): só palavra inteira (3+ letras) e com produto depois — a sigla curta não ("l" na frente não é
  litro). ⚠️ "2 MAÇÃ" e "pão de queijo" continuam produto (teste).
- 🔑 **Falar a lista** (13/12/2026, pedido do dono: *"opção de microfone? onde o usuario pode falar e o sistema vai
  preenchendo … separar os itens, pode ser a palavra, proximo"*). `components/ditado.tsx` (`BotaoDitado`, botão
  "Falar a lista" sob o campo de `por-lista.tsx` — vale para a ordem de compra e para a solicitação). Web Speech API
  do NAVEGADOR (`webkitSpeechRecognition`, pt-BR, contínuo): nenhum áudio passa pela API, custo zero. **"próximo"/
  "próxima" vira linha nova**; pausa NÃO separa (o navegador fecha frase a cada respiro). O Chrome para sozinho no
  silêncio — o componente religa até a pessoa clicar em Parar. Firefox não tem: o botão não aparece. Precisa de
  HTTPS (no ar tem) e permissão do microfone (a frase de erro diz onde liberar).
  - Junto, `ler_linha` entende **número por extenso no começo** ("dois maços de salsinha", "meia dúzia de ovos" =
    0,5 DZ), que é como o ditado costuma escrever. Só a 1ª palavra e só sem algarismo na linha ("um" no meio é
    artigo); o `original` da linha continua o que foi escrito.
  - ⚠️ O ditado não tem teste de navegador (headless não fala); `falaParaTexto`/`juntarFala` foram conferidas à
    parte. Cobertura do leitor: `smoke_ordem_lista` seção 6 (49).

## A ordem de compra recebe itens da solicitação entre lojas (11/12/2026, 1.3.98)
Ver `estoque.md` ("Solicitação POR ITEM"). A loja que atende manda itens solicitados para a ordem de compra DELA
(observação "Para <loja> (solicitação N)"). `comprar`, `voltar`, `cancelar` e `recusar` chamam
`solicitacoes_loja.sincronizar_ordem`: comprado, o item volta para Solicitados, pronto para a remessa.
- 🔴 **(13/12/2026) Dois defeitos da 1.3.98 achados pela bateria** (as suítes não tinham rodado na promoção dela):
  o relatório "Produtos solicitados entre lojas" declarava os filtros `situacao_solicitado` e `outra_loja`, mas
  `routers/exportacoes.py` não os recebia — a janela mandava e a rota descartava (`smoke_exportacao_filtros`). E
  `POST /solicitados` não devolvia a `chave`: o conector a gera e, sem saber qual foi, não conseguia repetir a
  tentativa sem duplicar o pedido (`smoke_mcp_remessas`). Os dois corrigidos.

## "+ Incluir um item" na conferência da lista (14/12/2026, 1.3.108)
🔑 Pedido do dono: *"na ordem de compra e solicitação, na lista, eu só consigo gerar ordem de compra após conferir, eu
gostaria de ter a opção de add algum item direto nesta lista"*. `por-lista.tsx` (serve às duas): botão
`#ordem-lista-incluir` embaixo das linhas e `#ordem-lista-incluir-vazia` no quadro vazio — `linhaEmBranco` (situação
CONFIRA, sem produto, "incluído à mão" no lugar de "você escreveu"), que trava o Gerar até ter produto e quantidade.
Sem lista conferida, começa a conferência só com ela (`conferido = texto`, para não acusar "o texto mudou").
Não ensina apelido (sem termo). Cobertura: `verificar-ordens-compra.mjs` seção 11.

## Corrigir o item e o fornecedor, com motivo (migração 216, 1.3.112, 14/12/2026)

Pedido do dono: *"na ordem de compra, ao corrigir um item, permitir alterar o item e o fornecedor; neste ajuste
solicitar o motivo e gravar a informação que este item foi alterado por tal pessoa"*.

- `PUT /ordens-compra/{id}` aceita `id_produto`, `id_fornecedor` e `motivo`. ⚠️ Produto e fornecedor só contam se
  VIERAM no corpo (`model_fields_set`): quem chamava sem eles (gôndolas, conector, tela antiga) não apaga nada.
  `id_fornecedor: null` enviado = tirar o escolhido.
- Motivo **obrigatório** quando produto ou fornecedor mudam (400); nas outras correções é opcional na API, mas a
  janela da tela pede sempre. Com motivo, grava `alterado_em/por/motivo` no item e uma linha em
  `ordem_compra_alteracoes` (antes/depois com nomes). Auditoria também leva antes/depois.
- 🔑 O fornecedor ESCOLHIDO de um item em aberto mora no próprio `id_fornecedor` (antes só nascia na compra) e
  **substitui o principal** em `id_fornecedor_principal`/`fornecedor_principal` (flag `fornecedor_escolhido`): a
  coluna, o agrupar e a sugestão da janela de comprar seguem sem mudar de código. "Voltar à lista" zera, como antes.
- Produto novo passa pelas mesmas travas do vincular (ativo, só o que se compra, unidade aceita). ⚠️ Item ligado a
  solicitação de outra loja (`solicitacao_itens.id_ordem_item`, 209) não troca de produto: 409.
- Lista: "alterado por … · data" com o motivo; relatório da ordem de compra: coluna "Alterado por".
- Suítes: `smoke_ordens_compra.py` (seção 216) e `verificar-ordem-corrigir.mjs` (6).

## Ordem de compra por PESSOA, aviso de repetido, conferência A-Z e grid ordenável (15/12/2026, 1.3.125, sem migração)
🔑 Pedido do dono: *"se uma pessoa pede 10 limões e outra 5, a compra vai de 15 e perdemos o histórico de quem pediu
quanto. Manter isto e imprimir no relatório … Não agrupar se for usuário diferente"*.
- **Somar só na linha da MESMA pessoa** (`ordens_compra.adicionar` e `adicionar_lote`): além da mesma situação
  (regra de 165), agora o mesmo `criado_por`. `somar_em` apontando para a linha de outro vira linha nova, sem erro.
  `opcoes_do_produto` devolve `criado_por` em `abertos`, e o "Somar ao pedido" do Um item por vez só aparece para a
  linha da própria pessoa ("Você já pediu…"); o "Já na lista" continua mostrando a de todos.
  ⚠️ O inventário (`smoke_inventario_pedir`) e as tarefas somam sempre com a mesma pessoa — não mudaram.
- **Lista simples** (relatório): ~~Pedido por/Setor~~ — revertido na 1.3.126 (15/12, dono: *"a lista simples não
  precisa mostrar quem pediu, pois esta vai para o fornecedor. Quem pediu fica na lista normal e na tela"*). Ela
  agora SOMA o mesmo produto na mesma unidade (as linhas por pessoa voltam a ser uma, com as observações juntas).
  O relatório completo mostra "nome · setor" em Pedido por, e a tela mostra o NOME (antes, com setor, só o setor).
- 🔎 **Histórico antes da 1.3.125**: a soma entre pessoas aconteceu UMA vez no ar — item 31 LIMÃO TAITI, Angélica
  2 kg (10/12 19:07) + Estela 8 kg somados (10/12 20:22) = 10 kg, comprado 10/12 20:35. As outras "somar" da
  auditoria (57 mussarela, 40 tônica rosé) foram da mesma pessoa, na mesma lista. A divisão fica na AUDITORIA
  (`acao = 'somar'`, com usuário e quantidade); a linha não foi desmembrada.
- **Conferência da lista em ordem alfabética** (`por-lista.tsx`, ao ler) — vale também para a solicitação e a
  transferência, que usam o mesmo componente.
- **Item repetido ao gerar**: `repetidosDa(linhas)` (mesmo produto, ou mesmo texto do item escrito) abre a
  `Confirmacao` "Há item repetido na lista" com "Gerar assim mesmo" / "Voltar e ajustar" (`#ordem-lista-repetidos`).
  Avisa, não bloqueia.
- **Grid ordenável**: `GET /ordens-compra?ordem=produto|-produto|quantidade|urgencia|pedido_por|fornecedor|situacao|data`.
  ⚠️ No BANCO (a lista é paginada) e só por chave de `_ORDENS` — o texto do usuário nunca entra no SQL. O agrupar por
  fornecedor continua antes. ⚠️ O corte é no `ORDER BY (i.status NOT IN` principal: colunas e junções têm outros
  ORDER BY em subconsultas. Na tela, `Ordenavel` no cabeçalho (só no largo): 1º clique ▲, 2º ▼, 3º volta à ordem
  de sempre; fica na URL (`?ordem=`). A coluna Situação ordena por data nas abas Comprado/Recusado.
- Cobertura: `tests/smoke_ordem_por_pessoa.py` (em processo, transação desfeita no fim; 13 checagens).

## O exemplo da observação na lista = o do "Um item por vez" (15/12/2026, 1.3.129)
🔑 Pedido do dono: *"em todos onde utiliza o padrão por lista, ao adicionar um item, no campo observação, colocar o
mesmo exemplo que temos no campo observação de Um item por vez"*. `DestinoDaLista.exemploObservacao` (padrão
`EXEMPLO_OBSERVACAO_COMPRA`, o de `form-pedido.tsx`, que agora usa a mesma constante); solicitação usa
`EXEMPLO_OBSERVACAO_SOLICITACAO` (de `form-solicitar.tsx`); orçamento/pedido `EXEMPLO_OBSERVACAO_ITEM`.
⚠️ A transferência por lista ficou SEM o campo (`semObservacao`): o envio não guarda observação por item, e o
"Um item por vez" dela também não tem — o campo enganava.

## Notas de entrada sem o total em reais no cabeçalho (15/12/2026, 1.3.132)
🔑 Pedido do dono: *"na tela de nota de entrada, retirar o totalizador no cabeçalho"*. O título do quadro mostra só
a contagem ("N notas"). O `resumoNotas` continua sendo pedido: alimenta o aviso de canceladas/não encontradas.

## Recebida na nota + nome fantasia (15/12/2026, 1.3.141)

- 🔑 Pedido do dono: ordem COMPRADA do produto X com o fornecedor Y; entrando nota posterior desse fornecedor com esse
  produto, mostrar "recebida na nota K". **Calculado na leitura** (LATERAL em `ordens_compra._JUNTAS`, nada gravado):
  a primeira nota não cancelada do `id_fornecedor` do item, mesma loja, com o produto em `nota_itens`, e emissão
  (ou entrada) **≥ a data do pedido** (`criado_em::date`). Item sem fornecedor informado na compra ou fora do
  cadastro não casa. Uma nota pode responder a mais de uma ordem (não há "consumo"). Coluna só na aba Comprado
  (`TRILHOS_COMPRADO`) e no relatório completo ("Recebida na nota").
- Notas de entrada: `fornecedor_fantasia` na lista, no resumo e no detalhe; a tela mostra "FANTASIA (razão social)"
  (`nomeDoFornecedor` em `compras/tipos.ts`); a busca também acha pelo fantasia.

## Marca preferida na OBSERVAÇÃO do item (melhoria #2, 1.3.153, 16/12/2026, sem migração)

🔑 Pedido da Raiz (Amanda, urgente) e decisão do dono: *"Podemos adicionar no campo Observação. Marca: HHHHH — assim
utilizamos o mesmo campo."* Sem coluna nova.
- `ordens_compra.marca_da_observacao` lê "Marca: X" (até `·`, `;`, `,` ou fim de linha; sem caixa). Pedido do mesmo
  produto/pessoa só SOMA na linha da MESMA marca (sem marca = sem marca), em `adicionar` e em `adicionar_lote`.
- Tela: "+ Marca preferida" abaixo da observação no "Um item por vez" (`compras/ordens/marca.tsx`), exemplo da
  observação começa com "Marca: Tirol", e a lista destaca o trecho (`ObservacaoDoItem`). Relatórios/PDF já levam a
  observação inteira.
- Cobertura: `smoke_ordem_por_pessoa.py` (17).

## Ordem de compra no celular — Lote 1 da análise de agilidade (17/12/2026, 1.4.08)
- 🔑 O produto escolhido aparece INTEIRO num cartão abaixo da busca, com "Na loja agora" (saldo
  somado dos locais da loja, na unidade de estoque — `opcoes_do_produto` devolve `saldo`/`um_estoque`).
  O campo de uma linha cortava o fim do nome, e era aí que se pedia o produto errado.
- 🔑 "Você costuma pedir": `GET /ordens-compra/frequentes` — os 8 produtos que A PRÓPRIA pessoa mais
  pediu nesta loja em 90 dias, com a última quantidade e unidade dela; um toque escolhe e preenche.
  Só ativo e comprado (produzido fica fora, mesma regra de `_exigir_comprado`).
- No celular o resumo com Enviar fica `sticky` acima da barra de baixo (48px + rodapé 32px).
- No cartão da lista (abaixo de 60rem de contêiner), Corrigir e Cancelar ficam atrás do "⋯";
  Comprei/Aprovar ocupam a largura. ⚠️ Os roteiros clicam `data-acao="corrigir"` a 1366px, onde
  os botões continuam à vista — quem testar no celular precisa abrir o "⋯" antes.
- Nas sugestões da busca (`BuscaCadastro`, todas as telas) o NOME vem antes do código.

## Nota lançada em parte (17/12/2026, 1.4.09, migração 233 — Lote 2 da análise de agilidade)
Pedido do dono: *"destravar a operação mantendo a constância e a validação de dados"*. No ar em 17/12 havia 64 notas paradas
por UM item sem produto, com a mercadoria toda fora do estoque (saldos negativos, custo provisório).
- 🔑 **A marca é POR ITEM**: `nota_itens.lancado_em`. A nota continua `LANCADA`; LANCADA com item não ignorado e sem
  `lancado_em` = lançada em parte (`importador.falta_lancar` → `pendentes` sem produto, `prontos` vinculados e não lançados).
  A migração preencheu os itens das notas já lançadas com `lancada_em` (a trava antiga garantia que todos tinham produto).
- `lancar_nota(..., parcial=True)` / `POST /notas/{id}/lancar {parcial:true}`: lança só o vinculado e sem marca. Numa
  LANCADA, lança os `prontos`. ⚠️ **Sem `parcial` nada muda**: sincronização, "lançar as recebidas" e o lote continuam
  exigindo tudo conciliado — nada entra pela metade sem alguém pedir.
- 🔑 **Vincular (ou criar o produto) num item pendente de nota lançada já lança** (`routers/notas._lancar_o_que_entrou`),
  com a DATA DA NOTA, num SAVEPOINT: recusa (sem unidade, inativo, período fechado) não desfaz o vínculo — vira frase, e o
  item fica "pronto" para o botão "Lançar N itens que faltam". Sem `compras.lancar`, só vincula.
- Item com `lancado_em` não se reponta nem se ignora (`_item_de_nota_aberta`, agora também no ignorar — antes o ignorar não
  olhava o status e podia tirar da nota um item já no razão).
- Estorno: estorna TODOS os movimentos NOTA da nota (o tardio também), limpa `lancado_em` e chama `calcular_nota` — com
  pendente, volta a IMPORTADA.
- ⚠️ A cascata de `reconciliar` e o repontar de arquivados/mover códigos seguem fora de nota LANCADA: item pendente de nota
  lançada em parte só se resolve pela linha (vincular/criar), que é o caminho que lança.
- Tela: "Lançar o que já está vinculado (N de M)" com confirmação listando o que fica de fora; etiqueta "em parte"; aviso
  próprio. Conector: `lancar_nota` ganhou `parcial`. Alerta "Nota parada esperando conciliação" com o texto novo.
- Cobertura: `smoke_nota_lancada_em_parte.py` (22, transação desfeita).

## Lote 4 da análise de agilidade (17/12/2026, 1.4.11, migração 234)
- 🔑 **Aprovado, quem pediu ainda corrige a QUANTIDADE** (`ordens_compra.corrigir`): diminuir, urgência e
  observação seguem aprovados; AUMENTAR volta a linha para AGUARDANDO (limpa `aprovado_por/em`); trocar
  produto, unidade ou fornecedor = 409 ("é com quem aprova"). Cancelar continua só com quem compra/aprova.
  Tela: Corrigir aparece para o dono do pedido aprovado, com produto/unidade/fornecedor travados e o aviso.
- Quem pediu também APONTA o produto do item fora do cadastro depois de aprovado (antes só quem compra/aprova).
- 🔑 Opção da loja `ordem_aprovar_recorrentes` (234, DESLIGADA): pedido de produto já aprovado nesta loja em 90
  dias, mesma unidade, até a MAIOR quantidade aprovada, nasce A_COMPRAR (`de_sempre`; `aprovado_sozinho` na
  resposta). ⚠️ Só conta aprovação de OUTRA pessoa (`aprovado_por <> criado_por`) — senão o pedido do próprio
  aprovador e os aprovados sozinhos virariam precedente de si mesmos. O de sempre NÃO soma em linha aberta.
- 🔑 Opção da loja `lancar_nota_ao_conciliar` (234, DESLIGADA): vincular/criar/ignorar o ÚLTIMO item, por quem
  pode lançar, lança a nota (`routers/notas._lancar_ao_conciliar`, SAVEPOINT; recusa vira frase).
- Os dois interruptores ficam na tela da loja (Lojas ▸ a loja), junto dos outros.
- ⚠️ "Produzir com ficha provisória" NÃO foi feito: mexe em custo e CMV, depende de decisão do dono.

- 🔑 **1.5.05 (17/12/2026, dono): Ordem de compra em DUAS ABAS** — *Cadastro* (passos + Por lista/Um item por vez) e
  *Ordens* (o quadro com Aguardando/A comprar/Comprados/Recusados). Aba na URL (`?tela=cadastro|ordens`); sem ela,
  abre em Cadastro, a não ser que o endereço traga `aba=` (sino, alertas, links) — aí abre em Ordens. ⚠️ O `aba=` é
  lido UMA vez, ao abrir: pedir troca a `aba` na URL e isso não pode jogar a pessoa para Ordens no meio do pedido.
  Quem não tem `compras.ordem_solicitar` não vê as abas, só Ordens. Abas SUBLINHADAS de propósito: o "Por lista /
  Um item por vez" logo abaixo é alternador, e os dois não podiam parecer a mesma coisa.
  ⚠️ `verificar-ordens-compra.mjs` ganhou `ordens(p)`/`cadastro(p)` (trocam só se preciso; `linhaCom`/`esperarLinha`
  vão para Ordens sozinhos). Ele tinha **14 falhas ANTES desta mudança** (lista suspensa do Óleo, conferência da
  lista, filtro) — mesmas 14 com e sem as abas; não investigadas.
