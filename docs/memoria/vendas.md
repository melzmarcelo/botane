# Vendas

> Vendas, PDV e as contas a receber do consumo (ex-períodos de consumo).
> Leia antes de mexer neste módulo.

## O que já existe

- 🔑 **Conferência com o PDV, taxa de entrega e "Total como o PDV"** (migração 191, 05/12/2026,
  pedido do dono). Novembro: PDV R$ 181.788,45 (o painel "Vendas PDV" do admin.pdvlegal.com.br soma o
  que foi PAGO) × Botané R$ 182.581,95. Explicado no centavo: +R$ 1.118,50 de 3 vendas MANUAIS que não
  existem no PDV e −R$ 325,00 de taxa de entrega de 10 cupons DELIVERY (R$ 20 a 45), que não é item.
  - `vendas.taxa_entrega` e `vendas.acrescimo` (do `valorentrega`/`valoracrescimo` do cabeçalho). **FORA
    da receita** (`valor_total` segue itens − desconto, base do food cost). A 191 estimou o histórico pela
    sobra do pago sobre a venda (entrega no DELIVERY, acréscimo nos outros); a releitura (documento
    repetido com pagamentos, `pagamentos/completar`, revisão de cancelados) grava o valor exato.
    ⚠️ O nome do campo da taxa não foi visto no bruto real (só na fixture); se a releitura zerar a taxa
    de um cupom de delivery, conferir o bruto antes de culpar a migração.
  - Identidade (`services/conferencia_pdv.py`): PDV − taxa − acréscimo − reclassificadas (cupom do PDV
    com motivo aqui) + só no Botané = receita. Fecha por construção com o gravado; quem confere de
    verdade é `POST /pdv/conferencia` (relê o PDV, só leitura, até 62 dias): falta, a mais, valor diferente.
  - Telas: Vendas ▸ Conferência com o PDV (`/vendas/conferencia-pdv`, relatório `conferencia-pdv`),
    quadro no painel de vendas e a taxa no detalhe da venda. A diferença das formas de pagamento no
    painel desconta as taxas.
  - Cobertura: `smoke_conferencia_pdv.py` (27) e `verificar-conferencia-pdv.mjs` (10).
  - 🔴 **06/12/2026, 193: o `valoracrescimo` JÁ CONTÉM a `valorentrega`.** Dois delivery (03 e 04/12)
    contavam a taxa duas vezes. O mapeador grava como acréscimo só o que passa da entrega.
  - 🔑 **06/12/2026: "Trazer do PDV este período"** na Conferência (`POST /pdv/sincronizar?desde&ate`,
    até 60 dias; acima disso 422, nunca corte calado). Agosto (20–29/08) tinha 29 cupons nunca
    importados (até 03/09 o cupom com item cancelado era descartado) e agosto/setembro 9 cupons com o
    desconto do PDV perdido (até 03/09 o desconto não era gravado; o ar só teve a correção ~10/09).
    O cupom REPETIDO do PDV agora corrige o desconto (e o líquido = itens − desconto); o MANUAL não.
  - 🔴 **07/12/2026: desconto NO ITEM.** O PDV separa "Desc. Conta" (`valordesconto` do cabeçalho) de
    "Desc. Itens" (`valordesconto` de cada linha) e o `valortotal` da linha vem CHEIO. O importador
    descartava o do item: cupom 2978 (28/08, +R$ 40) e 4182 (08/09, +R$ 15) — vistos na tela "Vendas
    efetivadas" do admin do PDV. Agora o desconto da venda = cabeçalho + itens não cancelados.

- 🔑 **Conferência do caixa e taxa por forma** (1.3.21, migração 161, 24/11/2026; etapas 3 e 4
  de `docs/pdv-finalizadoras-estudo.md`). `routers/caixa.py`, `services/caixa.py`.
  - **Vendas ▸ Caixa** (`vendas/caixa/`, permissão nova `vendas.caixa`, Administrador e
    Gerente): por dia, recebido, troco, **esperado = recebido − troco** e o contado digitado,
    com a diferença ao digitar (sobra positiva, falta negativa). Relatório `caixa`.
  - 🔑 **O esperado é conta, não registro**: sai de `venda_pagamentos`; só o CONTADO é gravado
    (`caixa_conferencias`, um por loja e dia, corrigir substitui). Dia com venda sem forma
    mostra "esperado incompleto".
  - **Taxas** (`forma_pagamento_taxas`, por loja e grupo; nulo = "não sei", diferente de zero),
    editadas na configuração da Precificação (`precificacao.configurar`). Dão o custo estimado
    das taxas no quadro de pagamento do painel e a **taxa média real** dos últimos 90 dias pelo
    peso de cada forma — referência para a linha de cartão da Precificação, que NÃO é
    alterada sozinha.
  - Cobertura: `smoke_caixa.py` e `verificar-venda-itens-pagamentos.mjs` (seções 6 a 8).
  - 🔑 **O relatório do painel ("Estudo de vendas") traz as finalizadoras** (pedido do dono,
    24/11/2026): anexos "Por forma de pagamento" (com troco, não informado, taxa e custo) e,
    em mais de um dia, "Formas de pagamento dia a dia" (o de `vendas-pagamentos`). Só sem
    recorte. ⚠️ A rota `/exportar/{rel}/dados` (prévia) não traz anexos: o teste chama
    `_vendas` direto, e o PDF foi conferido.
  - 🔑 **"O que listar"** (filtro `secoes_vendas`, 1.3.24, pedido do dono de 25/11/2026: *"hoje
    ele imprime sempre tudo… quero listar somente as formas de pagamento"*). Chaves: `resumo`
    (os totais do topo), `produtos`, `evolucao`, `semana`, `hora`, `categoria`, `setor`,
    `pagamento`, `pagamento_dia`. Sem escolha sai tudo, como antes. O PRIMEIRO escolhido vira o
    quadro da frente (o título ganha o nome dele) e o resto vai atrás na ordem de sempre. Sem
    `resumo`, os totais saem (fica só o custo das taxas, se as formas foram escolhidas).
    Escolha que não existe no recorte (formas com categoria escolhida) cai nos produtos: o
    arquivo nunca sai vazio. Cobertura: `smoke_exportacao_filtros.py`.

- 🔑 **Editar a quantidade e excluir item de documento lançado à mão e em aberto** (1.3.20,
  24/11/2026, pedido do dono). `PUT`/`DELETE /vendas/{id}/itens/{id_item}`; botões
  "Quantidade" e "Excluir" na linha (`vendas/[id]/acoes-do-item.tsx`), só com
  `pode_mudar_itens` do detalhe.
  - Regra em `_por_que_nao_muda_itens`: **só MANUAL** (planilha e PDV não), não cancelada,
    fora de lote de cobrança (qualquer situação) e com o período do CMV aberto — a régua do
    "acrescentar" (`_por_que_nao_edita`).
  - 🔑 **Estoque por estorno** (`_refazer_baixa`): a saída viva daquele produto na venda volta
    como estorno, na data dela, e nasce a saída do total que sobrou das linhas do produto.
    A produção NA HORA que a venda disparou (`producoes.id_venda` + produto) volta e é
    refeita junto. A baixa em si é `_baixar`, a mesma do item que entra.
  - Preço unitário e custo congelado da linha não mudam; o total da linha e o da venda sim.
  - ⚠️ **A última linha não sai** (409 mandando cancelar a venda). Quantidade zero: 422.
  - Cobertura: `smoke_venda_itens.py` e `verificar-venda-itens-pagamentos.mjs`.

- 🔑 **As finalizadoras do PDV: como cada venda foi paga** (1.3.20, migração 160, 24/11/2026,
  pedido do dono: *"conseguimos a finalizadora da compra, se foi dinheiro, debito, credito,
  pix ..."*). Estudo em `docs/pdv-finalizadoras-estudo.md`.
  - O cupom sempre trouxe `formaPgtos`; `mapeadores.cupom` agora lê (`pagamento`), o
    `importador.preparar` passa adiante e `/vendas/importar` grava em `venda_pagamentos`
    (`services/venda_pagamentos.py`). Tela da venda, quadro "Por forma de pagamento" no painel
    e relatório `vendas-pagamentos`.
  - 🔑 **O grupo sai de `codClassificacao`, não do nome** (1 dinheiro, 3 crédito, 4 débito,
    12 vale, 20/21/22 Pix). ⚠️ **O TROCO tem a classificação do dinheiro** e
    `codformarecebimentopdv = -1`: testado antes, senão somaria como dinheiro recebido.
    Classificação desconhecida tenta o nome e cai em OUTRO, sem sumir.
  - 🔑 **Troco guardado como veio** (linha positiva); toda soma mostra o dinheiro LÍQUIDO
    (recebido − troco) e o troco à parte: são os dois números da conferência de caixa.
  - 🔑 **Documento repetido com pagamentos REGRAVA os pagamentos** da venda existente (apaga e
    insere, não acumula). É o que completa o histórico: `POST /pdv/pagamentos/completar` relê o
    PDV dia a dia, começando na primeira venda ainda sem forma, até 120 dias por vez, sem criar
    venda nem mexer em item, custo ou estoque. Botão em Integrações ▸ PDV Legal.
  - ⚠️ O quadro do painel só existe SEM recorte (o pagamento é do cupom inteiro). O que não tem
    forma (planilha, à mão, PDV não relido) aparece como "não informado", para fechar com o
    faturado. Cupom cancelado guarda os pagamentos e fica fora de toda soma.
  - ⚠️ **Não vem do PDV**: bandeira, parcelas, NSU e taxa. A maquininha não é integrada
    (`tef = false`, `taxacartao = 0`). Etapas 3 (caixa) e 4 (taxas) do estudo seguem por fazer.

- 🔑 **Painel de vendas, modo Dia: o cartão "Média por dia" vira "Mesmo dia, semana passada"**
  (1.1.152, auditoria de 29/10/2026 — num dia só a média repetia o faturado). Usa a
  `comparacao` que o servidor já manda (`_anterior` compara um dia com o mesmo dia da semana
  anterior); nada mudou na API.
- ⚠️ **Os quadros Por categoria e Por setor são BRUTOS** (valor dos itens, antes do desconto do
  cupom) e o subtítulo diz isso: a soma deles passa do Faturado. Repartir o desconto do cupom
  entre categorias seria inventar — a mesma regra da lista de produtos.
- ⚠️ **"Itens vendidos sem produto" demorou 12 s na auditoria**: medido de novo (rota 0,2 s,
  tela 0,05 s); era a primeira compilação da tela no `next dev`. A consulta usa o índice
  `ix_venda_item_produto` e corta em 100 — não mexer sem medir no ar.

- 🔑 **Contas a receber procura pela pessoa** (`#receber-busca`, 1.1.151, auditoria de
  29/10/2026; eram 214 pessoas só com filtro de data). Filtra na tela, sem acento.
  ⚠️ Com a busca ativa e ninguém marcado, o lote é dos que a BUSCA mostra, e o botão diz isso
  ("Gerar lotes dos N da busca") — nunca o de todos sem ver.
- 🔑 **Lançar venda**: a dica do Motivo diz quando trocar (consumo interno, perda, prêmio,
  brinde) — dizia "em branco, é venda" sem campo em branco à vista; o exemplo do Documento não
  é mais uma data de agosto.

- 🔑 **CONTAS A RECEBER substituiu o período de consumo** (1.1.125, migração 129, 22/10/2026,
  pedido do dono: *"tirar esta questão de períodos [...] o usuário possa lançar os documentos
  para a data que for necessário. Ai ter uma espécie de contas a receber [...] gerar um lote, e
  quando receber, fazer a baixa destes documentos"*). Decidido com ele: **um lote por pessoa**
  (gerados de várias de uma vez), **baixa só do lote inteiro**, **permuta** entre as formas,
  relatório **baixado e mandado por fora**.
  - **Ciclo do documento:** em aberto (`vendas.id_consumo_lote` nulo) → em cobrança (lote
    ABERTO) → recebido (lote RECEBIDO). `services/receber.py`, `routers/receber.py` (`/receber`),
    telas `/receber` e `/receber/lotes/[id]`; `/consumo` só redireciona.
  - ⚠️ **Quem impede cobrar duas vezes é o UPDATE** (`... AND id_consumo_lote IS NULL`), não
    uma checagem antes: dois cliques simultâneos disputam as mesmas linhas e o segundo não acha
    nada. Lote que ficou vazio é apagado ali mesmo. A suíte cobra com três threads.
  - ⚠️ **Documento em lote não muda**: `_por_que_esta_em_lote` (routers/vendas.py) recusa
    acrescentar item e CANCELAR a venda — o lote é o que foi mandado à pessoa. Para mexer, tira-se
    o documento do lote (`DELETE /receber/lotes/{id}/documentos/{id_venda}`), que é também o
    caminho do "pagou só uma parte". Tirar o último cancela o lote.
  - O valor do lote é congelado no lote (`cupons`, `total`…) e só se recalcula ao criar e ao
    tirar documento — nos dois casos o lote ainda não foi pago.
  - 🔑 **PDF de todos os em cobrança** (23/10/2026, pedido do dono): `GET
    /exportar/lotes-consumo-abertos.pdf` (`?ids=` restringe), botão na aba *Em cobrança* da lista.
    Cada lote é o MESMO documento de `/lote-consumo/{id}.pdf`, em ordem de nome, montado por
    `exportacao.pdf_de_varios` (o `pdf_de` virou um embrulho dele). ⚠️ **Numeração e título do
    rodapé são POR LOTE**: o flowable `_Secao` marca no canvas de que documento é a página, e o
    `_CanvasNumerado` conta por seção — a folha vai para uma pessoa e não pode dizer "3 de 7".
    Só PDF: a planilha de vários é o Consumo por pessoa com situação "em cobrança".
  - 🔑 **Data e número do documento À MÃO** (23/10/2026, pedido do dono: *"Para documentos
    lançados a mão, que ainda não estão em algum lote baixado, permitir alterar a data e numero
    do documento. Para documentos em lotes em qualquer situação, não permitir adicionar mais
    itens"*). `PUT /vendas/{id}` (`VendaAlterar`), regra em `_por_que_nao_altera`; o detalhe
    devolve `pode_alterar`/`por_que_nao_altera`; tela `vendas/[id]/alterar-cabecalho.tsx`.
    - Lote EM COBRANÇA não impede (recalcula o `desde` do lote; o valor não muda); RECEBIDO
      impede. Item novo continua barrado em lote de qualquer situação (`_por_que_esta_em_lote`).
    - ⚠️ **Só MANUAL, não PLANILHA**: a planilha se reimporta pelo número (`ux_venda_documento`),
      e trocá-lo faria a reimportação lançar o documento de novo.
    - ⚠️ **A data leva a baixa junto, por estorno**: cada saída viva de origem VENDA é estornada
      NA DATA ORIGINAL (`estoque.estornar(..., data_movimento=)`, parâmetro novo) e relançada na
      data nova. ⚠️ No razão a saída tem SINAL — o relançamento usa `abs()`, senão `lancar`
      recusa "quantidade precisa ser maior que zero". A produção NA_HORA não se mexe: ela é
      datada no lançamento, não na data da venda.
    - Período do CMV fechado trava as DUAS datas; data no futuro é 422.
  - Qualquer lote estorna a baixa (não há a cadeia do "só o último" do período); cancelado fica
    no histórico, e a auditoria guarda os documentos que estavam nele.
  - 🔑 **O que estava no ar foi preservado**: cada (período FECHADO, pessoa) virou um lote
    RECEBIDO com o valor do recibo (`consumo_periodo_pessoas`), forma OUTRO, baixa na data do
    fechamento, `id_consumo_periodo` apontando a origem (índice único parcial = idempotente).
    O período ABERTO não carimbava nada: os documentos dele só passaram a ficar em aberto.
    `consumo_periodos`, `consumo_periodo_pessoas` e `vendas.id_consumo_periodo` ficaram como
    histórico; o serviço `consumo_periodo.py` saiu. Ensaio da conversão feito numa transação
    desfeita (rodada duas vezes: mesmos lotes).
  - Mesma chave: `consumo.periodos` gera lote e dá baixa; `cmv.relatorios` vê.
  - **Relatório Consumo por pessoa:** o filtro `ciclo` virou `situacao` (aberto/cobranca/
    recebido/todos) + datas (`de`/`ate` na tela, `inicio`/`fim` no arquivo) e `id_lote`. Sem
    datas no arquivo são TODAS (não o mês corrente). O documento de um lote sai em
    `/exportar/lote-consumo/{id}.pdf|.csv` (o mesmo `_consumo_pessoa`, recortado pelo `_lote`).
  - Conector: as quatro ferramentas de período viraram `contas_a_receber`, `lotes_de_cobranca`,
    `lote_de_cobranca`, `gerar_lotes_de_cobranca`, `receber_lote`, `estornar_baixa_do_lote`,
    `cancelar_lote_de_cobranca`, `tirar_documento_do_lote`.
  - Cobertura: `smoke_receber.py` (ex-`smoke_consumo_periodo`), `smoke_consumo_pessoa.py`,
    `verificar.mjs` (lote e baixa pela tela, logo após o cupom da pessoa).
  - ⚠️ **As entradas abaixo sobre período/ciclo de consumo são HISTÓRIA** — a regra que vale é
    esta. O "consumo exige ciclo aberto" (08/09) caiu junto.

- 🔑 **O PAINEL de vendas** (`/vendas/painel`, 1.1.116, 21/10/2026, pedido do dono: *"uma página
  de dashboard [...] ao clicar sobre os registros das vendas na tela de início, iria para esta
  nova tela, com o filtro por dia [...] semana, mês, período, produtos mais vendidos, valores e
  gráficos, e com base nesta estrutura de filtros, montar um relatório que pode ser baixado"*).
  - **Uma conta, duas saídas:** `services/painel_vendas.painel` alimenta `GET /vendas/painel` E o
    relatório `vendas` do catálogo de exportação. O arquivo bate com a tela número a número.
  - **Os quadros:** totais (faturado, cupons, ticket, itens, média por dia) com a variação sobre
    o anterior; evolução por dia/semana/mês; dia da semana (MÉDIA por dia que teve venda — um mês
    com cinco sábados não faz o sábado melhor); hora do cupom (digitada sem hora vai a
    `sem_hora`, nunca à meia-noite); categoria e setor (clicar filtra o painel); mais vendidos
    por faturado ou quantidade, com o total de produtos.
  - **Comparação:** um DIA contra o mesmo dia da semana anterior (como a faixa da tela inicial);
    um período contra o de MESMO TAMANHO logo antes.
  - ⚠️ **Sem recorte, todo quadro de tempo é LÍQUIDO** (evolução, dia da semana, hora): o desconto
    sai de consulta própria sobre o cabeçalho, agrupada do mesmo jeito, e a soma das barras dá
    o cabeçalho. **Com recorte** (categoria, setor, produto) a receita é a BRUTA dos itens
    escolhidos, `desconto` vem nulo e `bruta` verdadeiro — o desconto é do cupom, repartir seria
    inventar. Produtos, categorias e setores são SEMPRE brutos (mesma regra do CMV).
  - ⚠️ **Item sem vínculo agrupa pelo CÓDIGO do PDV**, não num "Sem vínculo" só.
  - ⚠️ **A rota fica ANTES de `/{id_venda}`** (senão "painel" vira 422), e sem datas abre no dia
    da última venda. Recusa período invertido e mais de dois anos.
  - **A faixa da tela inicial** (Vendas, Faturado, Ticket) leva a
    `/vendas/painel?modo=dia&de=D&ate=D`; "ver as vendas" continua indo aos documentos.
  - **A tela guarda tudo na URL** (`modo`, `de`, `ate`, `agrupar`, `ordem`, `limite`,
    `categoria`, `setor`); as setas andam um passo do tamanho do recorte (dia, semana de
    SEGUNDA a domingo, mês, ou o tamanho do período). Gráficos em SVG à mão (`graficos.tsx`),
    como Preços e a cascata do CMV.
  - Cobertura: `smoke_painel_vendas.py` (num trecho dos anos 80 sem venda, conferido vazio antes)
    e `verificar.mjs` 11zz2.

- ⚠️ **A busca da integração vive na tela do ASSUNTO, não só em Integrações.** `/vendas` ganhou
  **Buscar no PDV** (27/08/2026), gêmeo do "Buscar no Omie" de `/compras`, mais o
  **Reconciliar N pendente(s)** quando há item de venda sem produto. Quem abre Vendas para ver as
  vendas não vai lembrar que a busca mora noutra tela — e venda não buscada é receita faltando no
  CMV do período, sem nada denunciando.
  ⚠️ **O `modo` viaja na resposta de `/pdv/sincronizar`**, como já viajava na do Omie: sem ele,
  quem está em simulado importa venda de demonstração e não tem como saber — os números aparecem
  no CMV como se fossem da casa. A tela escreve "(modo simulado — dados de demonstração)".

- **PDV Legal: as vendas entram sozinhas** (`services/pdv/`, `routers/pdv.py`, 26/08/2026).
  🔑 **CREDENCIAL DE INTEGRAÇÃO NÃO DIZ DE QUEM ELA É — conferir o CNPJ ANTES de importar.**
  O primeiro par de chaves (`client_id: 31121`) autenticava, respondia tudo e apontava para
  **outra empresa**: `CAFE DA CLINICA LTDA`, CNPJ 59.938.158/0001-50. Nada na resposta gritava —
  `/pdv/testar` dizia "autenticou", o cardápio veio, as vendas vieram. Foram 46 vendas e 165
  pratos de terceiro dentro da base antes de alguém reparar no nome. O par certo é
  `client_id: 25527`, filial **30638**, `BOTANE DELI E CAFE LTDA`, CNPJ 45.304.800/0001-34,
  Blumenau/SC. Primeira chamada de conta nova é sempre `GET /filial/get`, e o que ela devolver
  se compara com o CNPJ que o cliente informou. ⚠️ O CNPJ vem **sem pontuação** nesta conta e
  **com** pontuação na outra — comparar só os dígitos.
  🔑 **Segunda filial no PDV (03/12/2026): `BOTANE RAIZ`, código 41748**, CNPJ 45.304.800/0002-15,
  na mesma conta (25527). Botão **"Ver filiais da conta"** em Integrações ▸ PDV Legal
  (`GET /pdv/filiais`) lista código, nome e CNPJ, a loja daqui com o mesmo CNPJ e as lojas que já
  têm aquele código no campo Filiais. ⚠️ Loja **sem** credencial consulta com a da matriz: a
  filial nova nasce sem integração, e é nela que se precisa do código. Cada loja leva só o
  próprio código.
  🔴 **06/12/2026 — a filial perdia todo cupom com produto que controla estoque.** A baixa da venda
  usava `coalesce(id_local_venda, id_local_padrao)` do cadastro, que é local da MATRIZ; o motor recusa
  ("Este local de estoque é de outra loja") e o SAVEPOINT tirava o cupom inteiro. Só entravam cupons
  sem nada estocável (10 de 26 no dia). A recusa ia para `falhas` da auditoria `vendas/importar`, e a
  auditoria da integração só mostrava `importadas` + `repetidas` menores que `cupons`. Agora, fora da
  loja dona do local, a baixa vai para `transferencias.local_sugerido` (onde há saldo aqui, senão o
  principal) e a produção na hora para o principal da loja. Coberto em `smoke_duas_lojas` 13b.
  🔑 **O catálogo de endpoints não é público, mas apareceu em `GET /help`** — a página de ajuda
  do ASP.NET Web API, que **só responde com o Bearer token** (sem token dá 500). São 173 rotas
  com parâmetros e tipos. O que interessa está em **`docs/pdv-legal-api.md`**, e o HTML cru em
  `docs/pdv-legal-help.html`. Antes de pedir documentação a suporte de API fechada, vale tentar
  `/help`, `/swagger*`, `/openapi.json` — **com o token**.
  ⚠️ **A busca é DIA A DIA, e isso decide se o número está certo.** O `cupom/get` devolve no
  máximo 100 registros num intervalo de até 10 dias — *exceto quando data inicial = data final,
  que não tem teto*. A conta do cliente faz **48 cupons num dia comum**: pedir "os últimos 10
  dias" traria 100 e calaria o resto, e ninguém veria falta nenhuma porque 100 é um número
  plausível. O CMV do período sairia com receita a menos.
  ⚠️ **A gravação NÃO acontece no router do PDV.** Ele busca, traduz e chama o mesmo
  `/vendas/importar` da planilha — mesmo de-para, mesmo custo congelado da ficha, mesma baixa de
  estoque. Era o que o mapeamento previa: *"muda a fonte e não o resto"*. Duas gravações seriam
  duas contas de CMV conforme a origem.
  ⚠️ **Cancelamento em DOIS níveis**: `iscancelado`/`isestornado` no cupom e `iscancelado` no
  item. O segundo é o que passa despercebido — um cupom válido com uma linha cancelada dentro
  infla receita e CMV teórico. Cupom que fica sem item nenhum some.
  🔴 Mas o `iscancelado` do CUPOM sozinho não cancela: o PDV o liga quando um item é cancelado
  (03/12/2026). Ver "`iscancelado` no CABEÇALHO" mais abaixo e `mapeadores.cupom_cancelado`.
  ⚠️ **`valortotal` do item é o total da LINHA**, não o unitário — e quantidade zero existe em
  cupom cancelado, então a divisão precisa de guarda.
  ⚠️ **`valorcusto` é o custo que o PDV acha, e NÃO vira o nosso.** O CMV teórico é
  `quantidade × custo da ficha daqui`; trocar um pelo outro seria conferir a casa contra o
  cadastro do PDV.
  ⚠️ **`0001-01-01` é o vazio do .NET**, não uma data: vem em `dtestorno` de tudo o que não foi
  estornado, e tratá-lo como data poria venda no ano 1.
  ⚠️ **`expires_in` veio 43.199 s (12 h)**, não as ~6 h da documentação pública. O código usa o
  que o servidor manda, com 5 min de folga.
  ⚠️ **Fixture com id REAL bloqueia a venda de verdade.** A primeira versão da fixture copiou os
  `venda_id` que eu tinha lido: a venda de demonstração entrou primeiro e a real foi descartada
  como "repetida" — sem nada denunciando, porque repetida é o caso normal. Número de
  demonstração tem de ser **impossível de existir** na conta.
  🔑 **O cardápio e o de-para** (`services/pdv/cardapio.py`): a fonte é **`produtos/get`**,
  que devolve uma LISTA. O vínculo mora em `codigos_externos` com `sistema = 'PDV_LEGAL'`, e a
  chave é o `codigo` do PDV, que chega no item da venda como `codproduto`.
  ⚠️ **`getlistaresumida` traz MENOS itens e não avisa** — 570 de 630 na conta real, sessenta
  pratos a menos, calada. E só tem quatro campos, então o rascunho nasceria vazio. Ficou como
  reserva; quando ela é usada, lembrar que a resposta é um **ENVELOPE** `{total_count, total,
  pagina, data}` e não uma lista — tratá-lo como lista daria "4 itens" para as quatro CHAVES.
  🔑 **A impressora do PDV vira SETOR e o grupo vira CATEGORIA** (26/08/2026). `nomeImpressora`
  (VITRINE 183, BAR 132, COZINHA 66) diz onde o item é preparado, que é o que setor significa
  aqui; `nomeGrupo` dá as 30 categorias do cardápio. Vêm junto `codigoNCM` (463 de 464) e
  `unidade`. É o que transforma 464 rascunhos vazios em 464 já classificados — de outro jeito
  alguém digitaria isso 630 vezes. ⚠️ **"Nenhum" não é setor**: é o texto do PDV para "não
  imprime em estação nenhuma". ⚠️ A categoria nasce com `tipo = 'PRODUZIDO'`, não `INSUMO` —
  senão a tela ofereceria "Sanduíches" para classificar um quilo de farinha.
  ⚠️ **O grupo NÃO diz se o item é revenda ou produção própria**: "PRODUTOS MERCEARIA" e
  "CATERING" caem os dois em "Nenhum", e um é comprado pronto e o outro é feito na casa. `tipo`,
  `modo_producao` e `id_local_padrao` ficam de fora do que o cardápio ensina — chutar poria o
  prato na fila errada, a de "falta ficha" em vez da de "falta compra".
  ⚠️ **EAN que já pertence a OUTRO produto é PULADO, não gravado.** `codigo_barras` tem índice
  único (`ux_produto_barras`), e a gravação batia nele — **derrubando a importação INTEIRA**, não
  só aquele item, porque a transação é uma só e nada entrava. O cenário tem três tempos, e nenhum
  deles é estranho: o item entra sem EAN e vira rascunho; depois o catálogo do Omie traz o produto
  de verdade, com o EAN; depois alguém preenche o EAN no PDV. Na reimportação **o item já está
  vinculado — o primeiro passo da cascata responde antes do EAN** —, e a colisão acontece.
  ⚠️ **O conflito é INFORMAÇÃO, não erro**: dois cadastros disputando o mesmo EAN são o mesmo
  produto. Ele vira `ean_de_outro` no resumo e uma frase que manda abrir o produto e usar
  **Vincular** — que sabe mover os códigos, os itens de venda e o custo junto. **Repontar o vínculo ali seria
  errado**: as vendas passadas ficariam presas no rascunho.
  ⚠️ **Corolário que vale para toda a cascata: o passo do EAN só decide na PRIMEIRA vez que o
  item aparece.** Depois de vinculado, o vínculo manda — inclusive quando o EAN chega depois.
  ⚠️ **Reimportar o cardápio COMPLETA o que está em branco, nunca sobrescreve** (`_completar`).
  Sem isso a reimportação não fazia nada (o item já vinculado caía num `continue`) e os
  rascunhos de uma versão anterior ficariam vazios para sempre; sobrescrevendo, ela desfaria a
  correção de quem arrumou a categoria à mão. Mesma regra do importador de fornecedores do Omie.
  ⚠️ **Item fora do cardápio nasce INATIVO, não deixa de nascer.** São 166 dos 630 na conta
  real. Venda antiga aponta para eles: sem cadastro, seria uma venda sem vínculo que ninguém
  consegue resolver depois. Inativo fecha os dois lados — o de-para existe, o histórico fecha, e
  a fila de "falta ficha" continua mostrando só os 464 que ainda se vendem.
  ⚠️ **O EAN é passo EXATO da cascata**, antes do nome (`ux_produto_barras` é único, então não
  há ambiguidade). É ele que impede o mesmo pacote de virar dois cadastros — um pelo Omie, outro
  pelo cardápio.
  🔑 **Mas o PDV desta conta NÃO tem código de barras em lugar nenhum — conferido nos três
  lugares possíveis (27/08/2026), para ninguém repetir a investigação:**
  1. `produtos/get` → `codigoEAN`: existe no modelo, **vazio em 630 de 630**
  2. `produtos/getlistaresumida` → `listaUnidadeCompra[].codEAN` (com `unidade` e
     `fatorconversao` junto — é o único lugar da API com fator de embalagem): a **lista inteira
     vem vazia em 570 de 570**
  3. item do cupom: **não existe** campo de código de barras no modelo
  ⚠️ **O contraste explica o porquê**: NCM está preenchido em 463 de 464, EAN em zero. O NCM é
  obrigatório para emitir o cupom fiscal; o EAN é opcional, e num café ninguém bipa nada — o
  operador toca um botão numa tela agrupada por VITRINE/BAR/COZINHA. O campo nunca teve a quem
  servir.
  ⚠️ **Consequência prática: nesta conta o passo do EAN NÃO dispara**, por mais cheio que esteja
  o nosso lado (1.150 dos 2.190 produtos do Omie têm EAN, e o XML da NF-e traz `cEAN` por item).
  Quem defende contra duplicado aqui é o botão **Vincular**, não o EAN. `por_ean` viaja no
  resumo justamente para esse zero ficar visível em vez de parecer uma trava funcionando.
  ⚠️ Existe saída, e ela é um **write no PDV do cliente** (`produtos/update`/`produtos/save`,
  ainda não usados — até aqui só lemos de lá): mandar o EAN daqui para os itens de mercearia,
  que são os que têm código impresso na embalagem. Decisão de quem opera, não efeito colateral.
  ⚠️ **NUNCA case código de cardápio com código da casa — são espaços de nome diferentes.** A
  primeira versão fazia isso e, numa base com 2.189 insumos do Omie, **os 78 vínculos criados
  assim estavam TODOS errados**: REDBULL virou LIMÃO TAITY, PÃO COM MANTEIGA virou MANJERICÃO,
  BOLO virou ADESIVO VINIL PRETO. Nenhum daria erro em lugar nenhum — só o CMV teórico sairia
  com o custo do insumo errado, para sempre.
  🔑 **A cascata por NOME também saiu** (27/08/2026): nem semelhança, nem nome idêntico. Restam
  duas portas, e nenhuma é palpite — o **código do PDV** e o **EAN**, que é identificador global.
  Não achou? Nasce rascunho, e quem reconhece o produto usa o botão Vincular na tela dele.
  🔑 **O PREÇO DE VENDA vem junto, e de OUTRA rota**: `tabelapreco/get/{filial}`, não o cadastro
  do produto. `valor` preenchido em **629 de 630** na conta real. Durante toda a primeira versão
  os 630 pratos nasceram sem preço nenhum, com o número a uma chamada de distância. Grava em
  `produto_precos` e **só quando muda** — uma linha por importação transformaria "quando o preço
  subiu" em ruído, que é a pergunta que a tabela existe para responder.
  ⚠️ Preço é **por filial**: sem filial, nenhum preço. Melhor prato sem preço do que prato com o
  preço de outra loja.
  ⚠️ **O item do cardápio que não existe aqui nasce PRODUZIDO/RASCUNHO com `producao_propria`**,
  código `PDV-<codigo>`: é isso que o põe na fila de "produzido sem ficha", que é a lista que
  alguém precisa percorrer. Na conta real foram **627 pratos**, 463 deles ativos.
  ⚠️ `cardapio.reconciliar` passa o de-para nos itens de venda pendentes e **recalcula o custo
  AGORA** — item que entrou sem produto entrou sem custo, e ao ganhar produto precisa do custo
  de hoje. Existe separado porque o de-para também se arruma à mão na tela de Vendas.
  ⚠️ Os itens sem de-para caem na fila que já existia (`GET /vendas/sem-vinculo`), mostrada na
  tela de Vendas. **Enquanto ela não for resolvida, o CMV teórico é zero**: 100 itens de 57
  produtos distintos entraram sem vínculo na primeira importação real.
  ⚠️ **Nada volta em claro — nem o usuário.** Os quatro campos saem mascarados; campo em branco
  MANTÉM o guardado, e exigir redigitar a senha para mudar o modo é o caminho mais curto para
  alguém anotar a credencial num bloco de notas.
  ⚠️ **Modo real exige os quatro.** Sem isso a primeira chamada devolve "não autorizado", e quem
  configurou vai procurar a credencial errada.
  ⚠️ O Bearer token vale ~6 h e fica **só na memória**, num cache de CLASSE protegido por lock:
  cada requisição HTTP monta um cliente novo, e sem o cache duas telas abertas pediriam dois
  tokens. Renova com 5 min de folga — usar até o último segundo faz a requisição da virada
  falhar com 401, que parece credencial errada. Um 401 tenta UMA vez com token novo; mais que
  isso é queimar tentativa de login.
  ⚠️ `POST /token` é **formulário**, não JSON — é o `password grant` do OAuth 2. A exceção leva a
  mensagem do servidor, **nunca o que foi enviado**: o corpo tem a senha, e exceção vira log.
  ⚠️ A suíte **nunca põe em modo real**: a credencial de teste é de mentira, e serviço de
  autenticação conta tentativa falha.
  ⚠️ **Mas ela DEVOLVE o modo que encontrou** (`devolver_o_modo_original`, no `atexit`). Antes
  ela terminava sempre em `simulado` — e, agora que a casa tem credencial de verdade, rodar a
  bateria desligaria a integração do cliente sem dizer nada: a busca de vendas pararia de trazer
  cupom e nada explicaria por quê. Mesma lição do Omie. ⚠️ O registro vem **antes** do
  `preservar_credenciais`, porque o `atexit` roda na ordem inversa: a credencial verdadeira volta
  primeiro e o modo real só depois — ao contrário, a integração ficaria "real" apontando por um
  instante para a credencial de mentira.
  ✅ **Exercitado contra a conta REAL em 26/08/2026**: 630 itens de cardápio (627 criados, 164
  inativos), e **1.375 vendas de 1.451 cupons** em 30 dias (28/07 a 26/08), 6.356 itens,
  R$ 187.348,50 de receita, **zero item sem vínculo**. Todos os 6.356 sem custo — porque não há
  ficha técnica nenhuma ainda, que é o item que falta para a variância existir.

- **Cada venda tem endereço** (27/08/2026): `/vendas` é só a LISTA, `/vendas/lancar` lança
  (à mão ou colando a planilha, em abas) e `/vendas/[id]` mostra — cabeçalho, itens com o custo
  congelado de cada um, e os movimentos que a venda causou no estoque. Mesmo corte de Compras, e
  pela mesma razão: os dois formulários ocupavam a primeira dobra e as vendas — o assunto da
  página — começavam abaixo do campo de colar texto. Com 1.375 vendas num mês isso é a tela
  errada. A fila de de-para virou `/vendas/sem-vinculo`, que é uma **fila de trabalho** e não um
  aviso: alguém percorre, cadastra ou vincula, e volta.
  ⚠️ **O detalhe mostra o custo CONGELADO, não o de hoje.** Recalcular na hora de mostrar faria a
  tela discordar do relatório, e a diferença apareceria como variância sem causa.
  ⚠️ **Item sem ficha é CONTADO, e o aviso vem ANTES dos números.** Com um item sem custo a
  margem sai alta demais; quem lê o número primeiro já formou a impressão errada. Os cartões
  dizem "(parcial)" e o aviso nomeia quantos itens estão sem ficha.
  ⚠️ **O estorno NÃO se acha pela origem da venda.** Ele nasce com `origem_tipo = 'ESTORNO'` e
  `origem_id` apontando para o movimento que desfaz, não para a venda — procurar só por
  `origem_tipo = 'VENDA'` mostrava a saída e escondia a devolução, e a tela de uma venda
  cancelada dizia que o produto saiu e nunca voltou.
  ⚠️ **`GET /vendas/{id}` é declarado DEPOIS de `/vendas/sem-vinculo`.** O FastAPI casa rotas na
  ordem de declaração: com o parâmetro na frente, "sem-vinculo" viraria um id e o pedido morreria
  em 422 antes de chegar à fila.
  ⚠️ **A listagem não filtrava por `id_unidade`** — somava as vendas de todas as lojas. Idem
  `/vendas/sem-vinculo` e o cancelamento. Corrigido; a busca por documento vai ao servidor.

- **A busca das vendas no PDV pode rodar sozinha** (`services/pdv/agenda.py`, 27/08/2026):
  `MANUAL` (o padrão), `HORARIA` ou `DIARIA` numa hora escolhida, com janela opcional em dias.
  Venda de sábado que ninguém importa é receita que falta no CMV do fim de semana — e a variância
  sai boa demais, porque o teórico não conta o que foi vendido.
  ⚠️ **Não precisou de migração**: as colunas `agenda_*` de `integracoes` nunca tiveram nada de
  específico do Omie, e a linha do PDV mora na mesma tabela.
  ⚠️ **A regra "chegou a hora?" mora em `services/agenda_integracao.py`**, um lugar só. Ela
  estava dentro do agendador do Omie; copiá-la faria os dois divergirem na primeira correção, e o
  sintoma seria uma integração buscando na hora certa e a outra não, sem nada explicando.
  ⚠️ **Locks DIFERENTES** (`8_120_331` no Omie, `8_120_332` no PDV): com o mesmo número, a busca
  de vendas ficaria esperando a de notas sem ter nada a ver com ela. A suíte cobra isso.
  ⚠️ **Dois laços no `lifespan`, não um.** As integrações falham por motivos diferentes; um laço
  só faria a busca de notas esperar a de vendas, e um erro no meio derrubaria as duas.
  🔑 **A agenda do PDV GRAVA VENDA — e venda tem dono.** Ao contrário da do Omie, que só puxa
  para uma tabela de integração, esta baixa estoque, entra no razão e vai para a auditoria; toda
  escrita dessas carrega `id_usuario`, e o agendador não tem sessão. Quem SALVA a agenda passa a
  assiná-la (`integracoes.agenda_id_usuario`, migração 034); sem assinatura o agendador **recusa
  rodar e diz por quê**, em vez de gravar venda sem dono. Inventar um "usuário do sistema" seria
  pior: uma conta real, com senha e permissões, que ninguém vigia e que aparece como autor de mil
  vendas.
  ⚠️ **Cada DIA da janela é uma requisição** (é o único jeito sem teto de 100 cupons): a horária
  com janela de 30 dias são 720 chamadas por dia para reler o mesmo mês. A tela diz a conta,
  porque "a cada hora" não parece caro até alguém multiplicar.

- 🔑 **Enviar ao PDV — passo 1: o interruptor e a marca** (migração 040, 29/08/2026). A
  integração com o PDV Legal sempre foi de mão única: lemos cardápio, preços e vendas.
  Escrever de volta mexe no sistema que a casa usa para VENDER, no meio do expediente de
  alguém — então o caminho começa por duas coisas que **não enviam nada**.
  **`integracoes.enviar_ao_pdv`** (por loja, nasce FALSO) e **`produtos.integrado_pdv`**.
  ⚠️ **`integrado_pdv` NÃO é `codigo_pdv is not null`, e a diferença É a fila**: marcado sem
  código = deve existir lá e não existe (criar); marcado com código = existe (atualizar se
  mudou); **desmarcado com código = veio de lá e não queremos que o Botané mexa** — estado
  legítimo, e é ele que impede o campo de ser derivado.
  🔑 **Quem ganha o código do PDV é marcado por um GATILHO**, pela mesma razão do 036: o
  `codigo_pdv` é escrito em QUATRO lugares — o formulário, a importação do cardápio e as duas
  rotas do Vincular. Marcar na aplicação exigiria lembrar nos quatro, e o quinto nasceria sem
  a marca: o produto passaria a existir no PDV e **nunca apareceria na fila de envio**.
  ⚠️ **Só na transição de vazio para preenchido.** Um gatilho que forçasse `true` sempre que
  houvesse código destruiria o desmarque no primeiro save.
  ⚠️ A carga marcou **744** produtos (533 ativos) por FATO — código principal ou apelido em
  `codigos_externos` —, nunca por semelhança de nome. E `AND NOT integrado_pdv` deixa o
  script barato ao repetir e **não desfaz o desmarque de ninguém** no próximo deploy.
  ⚠️ **Setor e categoria também têm a marca** (migração 041): o produto no cardápio do PDV
  carrega grupo (`nomeGrupo`) e impressora (`nomeImpressora`), que são a categoria e o setor
  daqui — mandar produto cujo grupo não existe lá tende a falhar, então a fila é por tipo e em
  ordem. A carga marcou **29 categorias** e **3 setores**, e os três são exatamente VITRINE,
  BAR e COZINHA. ⚠️ Por FATO — "classifica ao menos um produto que já existe no PDV" —, nunca
  casando o nome com os grupos do cardápio: é o palpite que este projeto já removeu uma vez,
  quando a semelhança ligou REDBULL a LIMÃO TAITY.
  ⚠️ **Sem gatilho na 041, e a ausência tem razão**: categoria e setor não têm coluna de código
  do PDV — o de-para com `grupoprodutos` e `impressoras` ainda não existe. Quando nascer, esta
  marca vai precisar do mesmo cuidado da 040.
  ⚠️ **A marca só APARECE com o envio ligado** — controle para recurso desligado é ruído. Mas
  desligar **não desmarca ninguém**: o valor gravado fica e volta a aparecer quando religarem.
  🔑 **O portão vem no `/auth/me`, não do `/pdv/config`.** Quem cadastra produto não tem
  `integracao.pdv` para perguntar à configuração — e `/auth/me` é o que toda tela já carrega
  uma vez, então a dica não custa uma requisição por tela. É dica de INTERFACE, não permissão:
  quem barra continua sendo o servidor. ⚠️ Ele resolve a loja ATUAL (`unidade_atual`), porque
  o envio é configurado por loja. ⚠️ E a tela de Integrações chama `recarregar()` depois de
  salvar: sem isso, quem acabou de ligar o envio não veria a marca em lugar nenhum até dar F5
  e concluiria que o interruptor não fez nada.
  ⚠️ **O `SELECT` do "antes" da auditoria precisou do campo novo** nos dois routers — sem ele,
  marcar ou desmarcar entraria na auditoria como se nada tivesse mudado. Mesma lição do
  `um_estoque` que faltava no PUT do produto.

- 🔑 **A fila de envio ao PDV** (migração 042, `services/pdv/envio.py`, tela
  **Cadastros ▸ Exportação para o PDV**, 29/08/2026). Três abas: **pendentes** (com o botão
  de enviar), **integrados** e **erros** — este com a mensagem do PDV **ao lado do corpo
  mandado**, porque "erro 400" sozinho não diz o que ajustar.
  🔑 **A pendência mora numa TABELA INTERMEDIÁRIA (`pdv_pendencias`, migração 043), e quem a
  alimenta é o BANCO.** Alterar um cadastro aqui **não escreve no PDV**: gera pendência, que
  espera alguém abrir a tela, conferir e mandar. Escrever no cardápio de quem está vendendo não
  pode ser efeito colateral de salvar um formulário.
  ⚠️ **Gatilho, não código.** Um `INSERT` de pendência escrito na aplicação teria de existir em
  todo lugar que salva um cadastro — e o próximo lugar, que vai existir, nasceria sem ele. É a
  mesma razão da maiúscula (036) e da marca de integrado (040).
  ⚠️ **Uma pendência ABERTA por registro** (índice único parcial): dez correções seguidas dão
  uma linha, não dez. E **o motivo mais recente manda** — quem alterou e depois desmarcou quer
  sair, não atualizar.
  ⚠️ **São DOIS gatilhos por tabela**, e não um: `AFTER UPDATE OF nome` dispara quando a coluna
  é ESCRITA, mesmo com o mesmo valor — abrir um cadastro e salvar criava pendência do nada. O
  `WHEN (OLD.x IS DISTINCT FROM NEW.x)` filtra, e não convive com `INSERT` no mesmo gatilho
  porque ali não existe `OLD`. (`IS DISTINCT FROM`, não `<>`: com nulo dos dois lados, `<>` é
  nulo e o gatilho não dispararia nem quando deveria.)
  ⚠️ **`ativo` NÃO gera pendência** — é a decisão mais importante da 043, e vem do achado de
  que o campo tem donos diferentes dos dois lados: PASCOA e DIA DOS NAMORADOS entrariam na fila
  a cada virada de estação, e o envio as reativaria no cardápio.
  ⚠️ **A pendência só fecha com envio que deu CERTO** — no erro ela fica aberta, e é isso que
  faz o registro voltar para Pendentes depois de corrigido, sem precisar mexer no cadastro só
  para reenfileirar.
  ⚠️ **Pendência sem o que fazer também fecha**, sem `id_envio`: tirar do PDV uma categoria que
  já está desativada lá pede uma ação que não existe, e a pendência ficaria aberta para sempre.
  Fila com linha que ninguém resolve é fila que ninguém mais lê.
  ⚠️ **Produto: a função do gatilho já o trata, o `CREATE TRIGGER` está escrito e comentado.**
  Ligar hoje faria 533 produtos gerarem pendência que ninguém consegue enviar — não há montador
  de corpo nem rota. Vira uma linha descomentada quando o envio de produto existir.
  ⚠️ **A pendência manda, mas a REALIDADE tem voto**: a fila ainda entra em Pendentes quando o
  que está lá difere do que temos, mesmo sem pendência registrada. É a rede que pega o que
  mudou por fora (uma carga, um `UPDATE` na mão) e o que o gatilho não viu porque nasceu depois.
  ⚠️ **A impressão é do CORPO**, não de uma lista de campos: quando o corpo ganhar um campo
  novo, a fila passa a notar mudanças nele sozinha.
  🔑 **E a fila PERGUNTA AO PDV o que já existe lá — sem isso ela é perigosa.** `pdv_envios` só
  sabe o que este sistema mandou, e numa casa que usa o PDV há anos ele nunca mandou nada: a
  fila concluiria "nunca enviado, logo CRIAR" para os **30 grupos que já estão no cardápio**, e
  apertar Enviar duplicaria o cardápio do cliente. Foi o primeiro estado da fila, e o teste
  mostrou. Agora a ação é **ADOTAR** — 29 categorias e 3 setores, nenhum como criar.
  ⚠️ **Adotar é um update que só toca no de-para**: `{**o_que_esta_lá, codRefExterna: nosso_id}`
  — medido, o nome, a cor e o `ativo` ficam intactos. Mandar os NOSSOS campos numa adoção
  reescreveria a cor que alguém escolheu lá. Adotar é reconhecer, não impor.
  ⚠️ **Falhar a leitura do PDV NÃO vira "então crie tudo"**: sobe 502 e a tela diz que não deu
  para ler o cardápio. O padrão seguro é não agir.
  ⚠️ **O casamento por NOME só decide a ADOÇÃO, e uma vez** — dali em diante manda o
  `codRefExterna` (categoria) ou o `codigo_pdv` guardado (setor). Não é a cascata por
  semelhança que este projeto removeu: é igualdade exata, e a pessoa confirma na tela.
  ⚠️ **No modo simulado o envio RECUSA, não finge.** Um "gravado com sucesso" de mentira
  encheria a aba de integrados com registros que o PDV não tem — e a próxima leitura do
  cardápio não os acharia, num estado que ninguém explica olhando a tela.
  ⚠️ **200 com `erro: true` existe** na Tablet Cloud: tratar o status HTTP como resposta faria
  uma recusa dela virar sucesso. E o `delete` responde uma STRING pura, não um objeto.
  ⚠️ **A conta é conferida por lote** (`conferir_a_conta`), comparando só os DÍGITOS do CNPJ
  contra `filial/get`. Sem CNPJ na tela de Empresa, o envio recusa e explica.
  🔑 **UMA TRANSAÇÃO POR ITEM — o PDV não volta atrás e o banco daqui volta.** O primeiro
  envio real rodou o laço inteiro dentro de um `with get_cursor()`: um item levantou no fim, a
  transação foi desfeita, e os **29 registros das categorias já adotadas no PDV sumiram
  daqui**. Ficou o cardápio alterado do outro lado e nenhum registro deste — o pior dos dois
  mundos, porque a fila não sabia mais o que tinha mandado. Cada item agora grava a sua linha,
  comitada, antes do próximo. ⚠️ Sobra uma janela de UM item (processo morto entre a chamada e
  o commit), e ela é aceitável porque se conserta sozinha — a fila relê o cardápio e vê que
  aquele registro já está adotado. **Foi o que aconteceu**: as 29 voltaram como "integradas"
  sem nenhum registro local, e é a prova de que a fila derivada aguenta perder o histórico.
  🔑 **`ativo` NÃO se sincroniza, e o campo tem DONOS DIFERENTES dos dois lados.** Aqui quer
  dizer "uso este cadastro"; lá quer dizer "aparece no cardápio para vender AGORA". Quatro
  categorias estavam ativas aqui e inativas lá — **PASCOA, DIA DOS NAMORADOS**, FOODBY e
  MERCEARIA PRESENTES: sazonais, ligadas e desligadas lá conforme a época. Mandar o nosso
  `ativo` **reativaria a Páscoa em agosto** no cardápio de quem está vendendo. Quem existe lá
  fica com o `ativo` DE LÁ; só o que nasce daqui nasce visível; e `ativo` ficou fora da
  comparação, senão as quatro apareceriam como pendentes para sempre.
  🔑 **Adotar um SETOR não escreve no PDV — não há onde.** A impressora não tem campo de
  código externo, então reconhecê-la é guardar o `codigo_pdv` deste lado e mais nada. A
  primeira versão mandava um `impressoras/update`: escrita sem propósito no cardápio de quem
  está vendendo, que ainda por cima falhou e derrubou o lote.
  🔑 **Um PUT que NÃO manda o campo MANTÉM o valor** (`coalesce`). `PUT /pdv/config`
  substitui a linha inteira, e com `False` de padrão qualquer chamada que omitisse
  `enviar_ao_pdv` **desligava o envio em silêncio** — um cliente antigo, uma tela que só salva
  a agenda, um script de restauro. Foi o que o restaurador da agenda na suíte de navegador
  fez, e o sintoma é o pior possível: a tela de Exportação some do menu e nada explica.
  ⚠️ **`EXCLUDED` não serve nesse `coalesce`**: ele carrega a linha já montada para inserir,
  onde o nulo virou `false`. Quem responde "veio ou não veio?" é o parâmetro CRU, e por isso
  ele entra duas vezes no comando.
  ⚠️ **Desmarcado que JÁ SAIU daqui não some da tela**: vai para **Integrados** dizendo o que
  virou ("desativada" / "fora da integração"). Antes ele desaparecia das três abas no instante
  do envio — quem tinha acabado de desativar uma categoria não via nem que deu certo, nem que
  ela continua vinculada lá. No SETOR esse é o estado FINAL: a impressora não tem campo
  `ativo`, então não há como desativá-la pela API.
  🔑 **Três checagens caíram por descreverem O ESTADO DO DIA, não uma propriedade** — "BAR está
  pendente como ADOTAR", "o interruptor está desligado", "ele nasce desligado". Todas passaram
  a falhar no instante em que a casa usou o sistema de verdade (adotou os setores, ligou o
  envio), acusando de defeito uma decisão do dono. Viraram afirmações sobre invariantes:
  *nunca propor CRIAR para o que já existe lá*, *a caixinha reflete o servidor*, *o campo é
  booleano*. **Teste que descreve o estado do dia envelhece no primeiro uso real.**
  ⚠️ **A suíte devolve o `enviar_ao_pdv` que ACHOU**, nunca `False` fixo — ela rodou depois de
  o dono ligar o envio e o deixou desligado, e a tela de Exportação sumiu do menu sem nada
  explicar. Mesma lição do `devolver_o_modo_original`. O teste de navegador também **desliga
  para testar o portão** em vez de supor que já estava desligado.
  ⚠️ **O estudo do envio está em [`docs/pdv-envio.md`](docs/pdv-envio.md)**, com o que ainda
  não está decidido: o que a ficha envia (não há rota de receita no PDV, nem campo de custo no
  produto), se o preço entra (e aí quem passa a ser o dono dele), e se setor/impressora vai
  junto. ⚠️ E `docs/pdv-legal-api.md` documenta a conta ERRADA — lendo, isso já custou 46
  vendas de terceiro na base; escrevendo, cadastraria produto do Botané no PDV de outra
  empresa. A guarda de CNPJ por lote é pré-requisito de qualquer rota de escrita.

- ⚠️ **Três checagens caíram no dia 31, e duas pela MESMA causa: corte no topo** (31/08/2026).
  1. O rótulo da apuração exigia as duas pontas ("01/08 a 31/08") porque o mês estaria em
     curso — mas **no último dia do mês o recorte É o mês inteiro**, e o nome curto está certo.
     O teste envelhecia todo fim de mês, longe de qualquer commit.
  2. e 3. `/vendas/sem-vinculo` devolve **os 100 de maior receita**, e o item fantasma de R$ 10
     das suítes saiu do topo assim que a base ganhou venda de verdade. É a lição do ranking de
     margem outra vez: **relatório cortado no topo esconde o registro que se procura**, e "não
     achei" lê como "já foi resolvido". A fila ganhou **busca** por código ou descrição — não
     para o teste: com 100 pendências, achar a que se quer resolver é o que uma pessoa faz.

- 🔑 **O botão "Importar cardápio" virou o momento de ALINHAR com o PDV** (30/08/2026,
  decisão do dono). Ele sobrescreve nome curto, categoria, setor, unidade, NCM, CEST, EAN,
  **situação** e **preço**. Antes só preenchia o que estava em branco, com a regra "reimportar
  não desfaz correção de quem cadastrou aqui" — e o efeito era que nome, situação e preço
  alterados no PDV **nunca** chegavam.
  ⚠️ **"O que o PDV TEM", não "o que o PDV mandou".** Campo vazio de lá NÃO apaga o daqui: o
  cardápio real tem produto com NCM e CEST em branco, e sobrescrever com vazio destruiria dado
  que alguém preencheu. É a condição que o dono pôs na própria frase: *"com todas as
  informações presentes no PDV, caso contrário não"*.
  ⚠️ **`ativo` é a exceção e entra SEMPRE** — booleano nunca é "vazio", e o falso ali É a
  informação. É por aqui que a desativação feita no PDV finalmente volta.
  🔑 **O `nome` respeita o DONO.** Produto que também veio do Omie mantém o `nome` fiscal (o da
  nota do fornecedor, o que se procura ao conferir uma compra); o do PDV vai para o
  `nome_curto`, que é onde ele já morava. Só quem NÃO tem `codigo_omie` recebe o
  `descricaoDetalhada` como nome. Sem isso, uma importação apagaria o nome fiscal de 2.189
  cadastros — sem volta a não ser reimportando o catálogo do Omie inteiro.
  🔑 **E o preço voltou a ser lido, mesmo com o Botané dono dele.** Houve uma versão que parava
  de lê-lo quando `enviar_ao_pdv` estava ligado, para evitar o ping-pong; o remédio era pior
  que a doença, porque o valor alterado lá simplesmente se perdia. **O que evita o ping-pong é
  isto ser MANUAL**: esta função só roda pelo botão, e a busca de vendas — que roda por agenda
  — chama a `reconciliar`, nunca a importação. "Ser dono do preço" quer dizer *o preço daqui é
  o que SAI*; alinhar os dois é um clique de alguém.
  ⚠️ **Isto mudou em 09/09/2026 — leia o item abaixo antes de confiar no parágrafo acima.**

- 🔑 **A venda à mão pelo NOME CURTO** (1.1.120, 22/10/2026, pedido do dono: *"ao lançar um
  documento de venda a mão, considerar o nome como o nome curto, que é o igual ao do PDV, aí fica
  mais fácil da visualização e manter a compatibilidade"*).
  - A linha escolhida na tela chegava só com `id_produto`, e `venda_itens.descricao_pdv`/`codigo_pdv`
    ficavam NULOS — diferente do cupom do PDV. Agora `_preparar_itens` (MANUAL e PLANILHA, inclusive
    o "acrescentar itens") preenche o que veio EM BRANCO: descrição = `nome_curto`, senão `nome`;
    código = `produtos.codigo_pdv`. ⚠️ A descrição colada da planilha fica — é o que o relatório dizia.
  - ⚠️ Preencher `codigo_pdv` numa linha JÁ vinculada é inofensivo: reconciliação, fila de de-para e
    alertas só olham `id_produto IS NULL`.
  - A tela usa `fonteProdutos("", { nomeCurto: true })` (lançar e acrescentar): o rótulo é o nome
    curto e o detalhe diz "cadastro: <nome>". As outras telas seguem pelo nome de cadastro.
  - `/produtos` devolve `nome_curto` e a `busca` também casa por ele.
  - Cobertura: `smoke_vendas` seção 5 (sem nome curto cai no nome; com ele, grava o curto; a busca acha).

- 🔑 **Trazer ou não as categorias do PDV** (1.1.119, migração 127, 21/10/2026, pedido do dono:
  *"cria uma opção se vamos ou não integrar as categorias do PDV para o Botané; caso desmarcado,
  para de sincronizar elas"*). `integracoes.trazer_categorias`, nasce VERDADEIRO (o comportamento
  de antes). Desligada, `cardapio.importar` não chama `_Apoio.categoria` — então nada CRIA categoria
  a partir do `nomeGrupo` — e o `id_categoria` vai nulo, que o `_atualizar` já pula ("o que o PDV não
  tem não apaga o daqui"); o prato novo nasce sem categoria. Vale para os DOIS caminhos (botão e
  busca de vendas), por isso a pergunta mora numa função só, `_traz_categorias`, como
  `_preco_e_do_pdv`.
  - ⚠️ Desligar não apaga nada; e é só a mão PDV → Botané — o envio da categoria daqui para o PDV
    (`enviar_ao_pdv`) é outro interruptor.
  - `PUT /pdv/config` com o campo ausente MANTÉM (mesmo `coalesce` do `enviar_ao_pdv`). As respostas
    levam `categorias_do_pdv`, e a frase do Importar cardápio diz que elas estão desligadas.
  - A tela (`#categorias-pdv`) também corrigiu o texto da busca automática, que ainda dizia
    "categoria, setor e nome só por Importar cardápio" — falso desde 20/10 com o envio desligado.
  - Cobertura: `smoke_pdv_legal` 8g2b (renomeia por um instante a categoria do grupo, para provar
    que nenhuma nasce) e `verificar.mjs` 10z (só marca e desmarca na tela, sem salvar).
  - 🔑 **Desde 1.1.133 (25/10/2026) a opção vale também para o SETOR** (impressora do PDV →
    `_Apoio.setor`). Motivo: a reestruturação dos cadastros renomeou o setor VITRINE (id 7) para
    "SALÃO / ATENDIMENTO / MERCEARIA"; a busca de vendas seguinte não achou "VITRINE" pelo nome,
    **criou um setor VITRINE novo (id 18)** e tirou dele os pratos que a planilha tinha posto no
    SALÃO. O dono não usa setor como impressora. Desligada, `id_setor` vai nulo (nada cria setor,
    nada muda no produto). Ligada, volta o de antes. `smoke_pdv_legal` 8g2b cobre os dois lados.

- 🔑 **O PREÇO passou a vir na busca automática de vendas** (09/09/2026, pedido do dono: *"ao
  rodar a integração com o PDV, antes das vendas busca os novos produtos, pode rodar a
  atualização de preço também?"*). Ele é o **único campo do alinhamento que muda sozinho do
  outro lado**: sobe no caixa, hoje. Categoria, setor e nome são o contrário — mudam AQUI, à
  mão — e por isso continuam manuais, exatamente como a decisão de 01/09/2026 estabeleceu.
  Antes disto, a margem daqui seguia calculada sobre o valor velho até alguém lembrar de
  clicar em "Importar cardápio", e nada denunciava a diferença fora da fila de exportação.

  🔑 **O que evita o ping-pong deixou de ser "ser manual" e passou a ser o DONO do preço.**
  `cardapio._preco_e_do_pdv` lê `enviar_ao_pdv`: **desligado** (o padrão, e a configuração real
  do cliente) o dono é o PDV e o preço vem sozinho — não há o que desfazer, ninguém edita preço
  aqui; **ligado**, o dono é o Botané, e puxar o de lá de hora em hora apagaria calado o valor
  que alguém acabou de digitar, então a busca não toca em preço. A `smoke_pdv_legal` (seção
  8g3) cobra os dois lados.

  ⚠️ **A pergunta mora numa função só, e não em quem chama.** São dois caminhos até
  `sincronizar_cadastros` — o botão "Buscar no PDV" e o agendador —, e a regra copiada nos dois
  divergiria no primeiro ajuste, aparecendo como "pelo botão o preço vem, pela agenda não".

  ⚠️ **`precos_tambem` é um eixo SEPARADO de `alinhar` em `cardapio.importar`.** Preço é uma
  chamada a mais (`tabelapreco/get`); sem os dois separados, a única forma de trazer o preço
  seria ligar o alinhamento inteiro junto — que é o que a decisão anterior proibia.

  ⚠️ **Só o que MUDOU é contado e dito.** `precos.gravar` não grava valor repetido, e um "629
  preços" a cada passada horária seria ruído que esconde o dia em que o número importa. A
  resposta traz `precos` (quantos mudaram) e `precos_do_pdv` (se a regra permitia trazê-los) —
  o segundo existe para que um zero por REGRA não se leia como "está quebrado".

  ⚠️ **A tela conta a consequência**, nas duas caixas de Integrações: o interruptor "Enviar
  informações ao PDV" agora diz de quem é o preço, e o bloco "Buscar vendas sozinho" diz o que
  a busca faz além de trazer venda. Sem isso, quem liga o envio para mandar cadastros daqui
  perderia, sem saber, a atualização de preço que vinha do caixa.
  ⚠️ **Venda de produto que só existe no PDV NÃO cria cadastro.** A importação de venda liga
  por id, código e, em último recurso, nome exato de produto ativo; não achando, o item fica
  **sem vínculo** (e o CMV teórico dele é zero) até alguém importar o cardápio. Cadastro não
  nasce de efeito colateral de uma venda.
  ⚠️ **Decidido NÃO construir o "trazer do PDV" por linha** na fila de exportação: com o botão
  alinhando em lote, um segundo caminho para a mesma coisa seria duas regras para o mesmo
  dado. A fila fica só com a VISÃO da divergência.

- 🔑 **O preço divergente era INVISÍVEL dos dois lados** (30/08/2026). Com o Botané dono do
  preço, `cardapio.importar` parou de lê-lo — e a fila comparava só nome, grupo e impressora.
  Preço alterado no PDV não constava em lugar nenhum aqui, e o envio seguinte o sobrescrevia
  calado. Agora `_o_que_existe_la` lê `tabelapreco` e a fila mostra **os dois valores na
  linha**. Não é o preço "voltando": é ele deixando de sumir sem ninguém ver.
  ⚠️ **Comparado em CENTAVOS**: `19,90 != 19,9000000001` poria todo produto como eternamente
  pendente — a doença que a cor e o `ativo` já tiveram nesta mesma comparação.
  ⚠️ **Sem preço de um dos lados não é divergência**: forçar isso jogaria o cadastro inteiro
  na fila no primeiro dia.
  ⚠️ **Exige a FILIAL configurada** (`_filial`, agora num lugar só): preço é POR filial, e
  comparar com a loja errada é pior que não comparar. Sem ela o preço também não é enviado, e
  a busca de vendas nem roda.

- 🔑 **O código do PDV não voltava para o produto** (30/08/2026). O router gravava `codigo_pdv`
  só para SETOR. O primeiro cadastro real foi criado lá (10735980) e ficou com o campo nulo
  aqui; o que segurou a fila foi o `codRefExterna` gravado do outro lado — mas ele é a REDE,
  não o vínculo: `codigo_pdv` é o que a tela mostra, o que o `enviar_preco` usa e o que
  sobrevive a alguém limpar o campo externo lá.

- 🔑 **"Poucos por natureza" era suposição, e a base real desmentiu** (30/08/2026): 184
  locais, 86 categorias, 52 setores. **Tabelas de apoio** e **Exportação para o PDV** ganharam
  rodapé de página.
  ⚠️ **Nas duas o corte é do NAVEGADOR, e não é a mentira que a regra da casa proíbe.** A
  regra existe para lista que cresce sem teto. Aqui as tabelas de apoio vêm inteiras porque a
  própria tela as usa para EDITAR, e a fila do PDV é DERIVADA da comparação com o cardápio
  inteiro — não há `LIMIT` no servidor que a barateie, e o botão Enviar precisa saber de
  TODOS os pendentes, não dos vinte à vista. O total exibido é o total de verdade.
  ⚠️ **A aba entra como filtro**: trocar de aba volta à primeira página, senão quem estava na
  página 5 dos locais cairia numa tela vazia nas unidades de medida.
  ⚠️ **A caixinha do cabeçalho marca a PÁGINA**, não a fila inteira: uma caixinha que
  selecionasse 600 linhas invisíveis é armadilha — e quem quer mandar tudo já tem o botão,
  que sem seleção vale por todos. ⚠️ O rodapé fica FORA do `overflow-x-auto`: dentro dele,
  numa tabela larga, sairia da vista junto com as colunas da direita.

- 🔑 **A HORA do cupom estava sendo jogada fora** (30/08/2026). A coluna `vendas.hora` existe
  desde o começo e `mapeadores.cupom` já lia `dtrecebimento` — o `INSERT` da importação é que
  não incluía o campo. Agora ela atravessa da busca no PDV até a tela, e a lista ordena pelo
  relógio dentro do dia.
  ⚠️ **Data e hora vêm de campos DIFERENTES, de propósito**: a data é `dtmovimento` (a do
  negócio), a hora é `dtrecebimento` (a do caixa). Numa casa que fecha depois da meia-noite os
  dois discordam — e quem decide o dia do CMV é a data.
  ⚠️ **Venda digitada continua sem hora**: `horaBr` devolve vazio, nunca "00:00". Meia-noite é
  um horário, e quem lesse concluiria que a casa vendeu na virada do dia.

- ⚠️ **A limpeza da base derrubou SEIS checagens, e nenhuma por defeito** (30/08/2026) — todas
  supunham a precondição em vez de garanti-la. É a lição do "teste que descreve o estado do
  dia", agora com a lista completa dos disfarces:
  1. `smoke_utensilios` contava com o grupo semeado pela migração 037 — e **migração não
     reexecuta**: quem limpa as tabelas de apoio leva o grupo junto. Cria se faltar.
  2. `smoke_alertas` só AJUSTAVA o usuário de cozinha `if existente:` — depois de uma limpeza
     que leva os usuários de teste, o login voltava 401 e a checagem iterava a MENSAGEM de
     erro como se fosse a lista de alertas, com traceback longe da causa.
     ⚠️ **`smoke_kits` tinha a mesma doença e ficou de fora daquela correção**, e apareceu em
     01/09/2026 com o usuário deixado INATIVO por outra rodada: a falha dizia "usuário de
     cozinha disponível: falso", que não fala do sistema. Ao corrigir uma armadilha destas,
     **procurar todos os chamadores** — não só o que está vermelho naquele dia.
     ⚠️ **E `smoke_pdv_legal` tinha a versão dela pela ponta da CONFIGURAÇÃO** (01/09/2026):
     o restauro do `enviar_ao_pdv` era feito EM LINHA, no meio da suíte, devolvendo o
     interruptor para o que a casa tinha — e o bloco seguinte, escrito depois, precisa dele
     LIGADO. A suíte passava só quando a casa por acaso estava com o envio ligado, e quebrou
     com 409 no dia em que ele estava desligado. Restauro de configuração vai no **`atexit`**,
     como `preservar_credenciais` e `devolver_o_modo_original` — que era o que o comentário ao
     lado dele já mandava fazer.
  3. `smoke_pdv_legal` contava com a CAFETERIA e o BAR deixados pela importação do cardápio.
     ⚠️ E `_garantir` precisou comparar **sem caixa**: a unicidade do nome ignora maiúsculas,
     então o POST devolve 409 para "BAR" quando existe "Bar" — e a busca exata não achava o
     registro que o próprio servidor acabou de citar.
  4. 🔑 **A pior delas passava por SORTE há muito tempo:** *"o de nome idêntico acha dono"*
     exigia que a importação vinculasse um prato criado com o nome exato do cardápio — mas a
     **cascata por nome foi REMOVIDA** deste projeto. Ela passava porque o `PDV-10689993` de
     uma rodada anterior entrava como `ja_vinculados`, por CÓDIGO. A base virgem expôs. Agora
     afirma a regra: nome idêntico NÃO liga, e nenhum item fica órfão.
  5. `smoke_exportacoes` exigia `> 10` linhas na prévia do CMV — sem venda, a margem por prato
     vem vazia e o arquivo tem só as 10 da apuração. Passou a afirmar a SOMA: apuração + anexo.
  6. A checagem do preço do cardápio virou pergunta ao `/pdv/config`: com o envio ligado o
     Botané é dono do preço e o cardápio deixa de trazê-lo.

- 🔑 **O painel abre no dia da ÚLTIMA venda** (`GET /inicio/dia`, cartão "Vendas do dia",
  03/09/2026, pedido do dono). A tela inicial respondia pelo período inteiro e não dizia como
  foi o último dia — que é a primeira coisa que se olha de manhã. Três números: **quantidade de
  vendas, valor total e ticket médio**, com setas na data para andar para trás e para a frente.
  🔑 **Abre no dia da última venda, NÃO em hoje.** De manhã, ou num dia em que a busca no PDV
  ainda não rodou, "hoje" é um dia sem venda nenhuma — e um cartão zerado se lê como *"a casa
  não vendeu"*, que é diferente de *"ainda não importou"*. Abrindo no último dia com venda, o
  número na tela é sempre um número de verdade. É a regra "número verdadeiro ou nenhum" que o
  painel já seguia, aplicada à escolha do DIA.
  🔑 **As setas andam entre dias que TÊM venda, não entre dias do calendário.** Numa casa que
  fecha na segunda, avançar um dia cairia num zero — o mesmo engano pela outra porta. Quem diz
  para onde dá para ir é o SERVIDOR: `anterior` e `proximo` vêm nulos quando não há para onde, e
  é isso que desliga a seta. ⚠️ E a seta desligada **parece** desligada (`.link-acao:disabled`,
  que já existia): seta viva que não faz nada ao ser clicada se lê como tela quebrada.
  ⚠️ **O dia vem no MESMO pacote do painel**, não numa segunda chamada — painel que faz seis
  requisições pisca seis vezes. Só a NAVEGAÇÃO custa uma ida ao servidor, e aí é alguém pedindo.
  ⚠️ **E só o dia navega**: trocar de dia não recarrega a apuração do período, os alertas nem o
  peso por setor. Seria refazer a tela toda para mudar três números.
  ⚠️ **A receita sai de `venda_itens`, como a do CMV** — não do `vendas.valor_total` do
  cabeçalho. Hoje os dois concordam por construção (o cabeçalho é a soma dos itens), mas ler de
  fontes diferentes é como um painel passa a discordar de si mesmo: a receita do período está
  logo acima, na mesma tela.
  ⚠️ **Ticket médio é receita ÷ número de VENDAS**, não ÷ itens — é o quanto cada cliente
  gastou. E vem **nulo** num dia sem venda: um ticket de zero real é uma afirmação, não a
  ausência de uma.
  ⚠️ **Venda cancelada não conta**, aqui como em todo lugar. A suíte cobra os dois lados: a
  contagem e o valor.
  ⚠️ **Dinheiro obedece à permissão**: sem `cmv.painel` o `dia` vem nulo e a rota recusa. Um
  cartão só com a contagem seria uma quarta coisa a explicar em troca de nada.
  ⚠️ E quando o dia mostrado é o mais recente **e não é hoje**, o cartão diz isso ("é o dia mais
  recente com venda importada"): é a resposta para *"por que não estou vendo o movimento de
  hoje?"* antes de a pergunta ser feita.

- 🔑 **Busca MANUAL não consome a cota do dia** (mesmo pedido). `agenda_rodou_em` sempre foi
  movido só pelo agendador — mas o **cardápio do PDV** tinha um segundo relógio, `cardapio_em`,
  e ele era marcado dentro de `cardapio.sincronizar_cadastros`, que roda pelos DOIS caminhos.
  Um clique em "Buscar no PDV" às 10h fazia a busca agendada da madrugada **pular os cadastros**,
  e o prato criado no PDV depois disso esperava mais um dia para nascer aqui, sem nada dizendo
  por quê. O relógio saiu de lá e virou `cardapio.marcar_cardapio`, chamado **só pelo agendador**.
  ⚠️ **O "uma vez por dia" é do AGENDAMENTO, não de todo mundo**: quem clica no botão está
  pedindo agora, não dispensando a passada da madrugada. São dois pedidos diferentes, feitos por
  razões diferentes.
  ⚠️ O agendador marca o relógio **mesmo quando o cardápio dá erro** — mesma razão do
  `agenda_rodou_em`: reler 630 itens a cada minuto em cima de uma conta bloqueada só prolonga o
  bloqueio. O erro viaja em `cadastros.erro`.

- 🔑 **Dormir um tempo fixo e afirmar é SUPOR a precondição.** Três checagens do navegador
  quebraram assim em 29/08/2026, e nenhuma por defeito da tela: `pdv-legal.tsx` devolve
  `<Carregando/>` enquanto `/pdv/config` não responde, então `#agenda-pdv` não existe no DOM —
  e o teste acusava a tela de não ter a agenda. O bloco do Omie é outro componente e responde
  antes, o que fazia a falha parecer específica do PDV. A tela do produto tinha a mesma doença.
  A correção é `waitForSelector`/`waitForFunction` pelo que se vai medir.
  ⚠️ **Mas esperar pelo seletor ERRADO não espera nada.** `span.rotulo` existe igual no
  formulário de cadastro, que é a tela de onde se acabou de sair: a espera casava com a página
  velha e devolvia na hora, e a checagem seguinte media a tela ainda em branco. **Espere por
  algo que só existe na tela de DESTINO** — ali, o rótulo "NCM".

- ⚠️ **"O primeiro elemento que casa" deixa de identificar quando surge o segundo.** O teste da
  agenda do Omie pegava "o primeiro `select` que tem HORARIA"; assim que o PDV ganhou o mesmo
  bloco, passou a depender da ordem do DOM. Cada seção tem `id` (`#agenda-omie`, `#agenda-pdv`) e
  o teste aponta para o dela.

- ⚠️ **E o contrário também: base ZERADA descobre suíte que vivia de sobra.** Depois de
  `limpar_dados.py`, a fase 8g de `smoke_pdv_legal` caiu — ela conferia que a semelhança vira
  dica na observação do rascunho, mas o rascunho de nome IDÊNTICO criado numa fase anterior fazia
  a cascata parar no passo do nome e nunca chegar na semelhança. Só passava porque uma rodada
  antiga havia deixado a observação lá. Precondição garantida (o rascunho é renomeado e
  desativado antes) em vez de suposta. ⚠️ `web/scripts/base-vazia.mjs` passa pelas 26 telas com a
  base zerada — é o estado que ninguém testa e que o cliente vê no primeiro dia.

- 🔑 **O preço CHEIO do item passou a ser guardado** (`venda_itens.valor_unitario_cheio`,
  migração 056, 04/09/2026). A política da pessoa **reescreve** `valor_unitario` antes de
  gravar — o custo no lugar do preço, ou o preço com desconto — e o valor de tabela não
  sobrava em lugar nenhum. Sem ele não há como dizer quanto foi o desconto: `cheio - cobrado`
  é a única conta honesta, e ela precisa dos dois lados.
  ⚠️ **NULO quer dizer "a política não tocou nesta linha"**, e aí o cheio É o cobrado.
  Repetir o mesmo valor nos dois campos faria o relatório anunciar um desconto de zero onde
  não houve política alguma — "sem desconto" e "não se aplica" são coisas diferentes. E
  tratá-lo como zero faria a tela anunciar 100% de desconto em todo cupom comum.
  ⚠️ **O cliente NÃO pode declará-lo.** `importar` zera o campo antes de aplicar a política;
  aceitá-lo de fora deixaria qualquer chamador inventar um desconto que nunca houve, e o
  relatório de cobrança somaria dinheiro que ninguém deixou de pagar.
  ⚠️ **A política vai CONGELADA no cabeçalho** (`vendas.cupom_base`, `cupom_desconto_pct`),
  como o custo da ficha: ela muda no cadastro, e sem isso o cupom de março passaria a se
  explicar por uma regra de setembro.

- 🔑 **A prévia do cupom sai do SERVIDOR** (`POST /vendas/previa`, 04/09/2026, pedido do dono:
  "gostaria que o valor fosse ajustado ao digitar para ter esta percepção visual"). Antes a
  tela só AVISAVA que o servidor ia ajustar; o número aparecia depois de gravar.
  ⚠️ **A tela não recalcula por conta própria, e não deve.** O desconto ela até saberia
  aplicar, mas o CUSTO vem da cascata da ficha — a segunda implementação divergiria no dia em
  que a cascata mudasse, e o número prometido não seria o gravado. A prévia chama o mesmo
  `_aplicar_politica` do lançamento, e a suíte cobra que os dois cheguem ao mesmo total.
  ⚠️ **O campo editável continua com o preço CHEIO; o ajustado aparece numa coluna à parte.**
  Pôr o valor já descontado dentro do campo faria o envio levar o descontado e o servidor
  descontaria de novo — **20% viraria 36%, calado**. É a armadilha central desta feature.
  ⚠️ Resposta atrasada de um pedido velho é descartada (`valeu`): sem isso, digitar rápido
  faria a resposta de dois itens atrás sobrescrever a atual.

- 🔑 **Linha sem custo conhecido dentro de um cupom "pelo custo" é DITA** (04/09/2026).
  `_aplicar_politica` devolve quais linhas não conseguiu custear, e a tela e a resposta
  dizem quantas. Sem isso quem lança presume que a política valeu para tudo e só descobre na
  hora de cobrar.
  ⚠️ **O desconto também não se aplica ali, e é deliberado**: 10% sobre o preço de venda não
  é 10% sobre o custo, e cobrar quase o preço cheio de quem foi configurado para pagar o
  custo seria pior do que dizer que não deu para calcular.

- 🔑 **O relatório de consumo por pessoa** (`GET /vendas/por-pessoa`, tela
  `/vendas/por-pessoa`, relatório exportável `consumo-pessoa`, 04/09/2026). O caso do dono:
  "o funcionário vai comprar, lançamos e depois cobramos o valor dele".
  ⚠️ **A consulta mora em `services/consumo_pessoa.py` porque tem DOIS consumidores**: a tela
  e o arquivo de `/exportar`. Escrita duas vezes, a tela mostraria um valor e o arquivo
  entregue ao funcionário mostraria outro — e a diferença apareceria numa discussão sobre
  dinheiro.
  ⚠️ **Cupom cancelado fica de fora.** Ele existe na base para a conferência com o PDV
  fechar, mas cobrar alguém por um cupom cancelado seria cobrar o que não foi consumido.
  ⚠️ **As somas dos itens saem de uma CTE**, nunca do mesmo SELECT do cabeçalho: juntar
  `vendas` com `venda_itens` repete o cabeçalho uma vez por linha, e `sum(v.desconto)` ali
  multiplicaria o desconto pelo número de itens — a armadilha que já custou a conferência do
  dia 02/09.
  ⚠️ ~~**O filtro de pessoas do relatório exportável só oferece quem TEM política.**~~
  **Mudou em 26/09/2026**: oferece quem tem política **OU consumo lançado nesta loja**
  (`_opcoes_pessoas`). Pedido do dono: *"vinculei a uma pessoa sem política e não consigo
  emitir somente para ela"*. A tela busca no cadastro inteiro e mandava ao arquivo uma pessoa
  que a lista dele não tinha. O corte continua evitando as centenas de fornecedores.
  🔑 **Quatro detalhes, na tela e no arquivo** (26/09/2026, pedido do dono: *"agrupado por
  documento, agrupado por documento e destacando os itens; ter estas possibilidades na tela
  também"*): sintético · **por documento** (um total por cupom) · **por documento com os
  itens** · analítico. Os dois novos em `consumo_pessoa.apurar` (a tela e o arquivo usam a
  mesma). O "com itens" devolve cada cupom com `itens_do_documento`, tirados da MESMA consulta
  do analítico. ⚠️ O total do documento desconta o desconto do CABEÇALHO do cupom, como o
  sintético — senão o por documento somaria mais que o sintético.
  ⚠️ No arquivo, o "com itens" é achatado em linhas com `_estilo` ("grupo"/"item"), que o
  `exportacao.pdf_de` pinta: grupo em negrito, com fundo e traço em cima; item recuado na
  primeira célula preenchida. **Genérico** — outro relatório pode agrupar assim. ⚠️ Os totais
  do resumo saem ANTES de achatar: somar as linhas achatadas contaria cada cupom duas vezes.

- 🔑 **O período de consumo: abre, acumula, fecha no pagamento** (migração 057,
  `services/consumo_periodo.py`, telas `/consumo` e `/meu-consumo`, 04/09/2026).
  ⚠️ **"Em aberto" é a venda SEM carimbo de período** (`vendas.id_consumo_periodo`), nunca
  uma conta de datas. Fosse por data, corrigir as datas de um ciclo depois moveria dívida já
  paga de volta para aberto, e o saldo de quem já acertou mudaria sozinho. O carimbo é um
  fato do fechamento, e fatos não se recalculam.
  ⚠️ **O fechamento varre tudo que está em aberto ATÉ a data final**, não só o que cai dentro
  do início. Deixar de fora um consumo de agosto ainda não pago, enquanto se marca setembro
  como pago, faria o saldo daquela pessoa ficar errado para sempre — e ninguém olharia para
  trás. Como surpreende, `previa_do_fechamento` separa o que vem de antes, a tela mostra
  antes do clique e a resposta repete.
  ⚠️ **Venda posterior ao fim NÃO entra**: seria cobrar hoje o consumo de amanhã.
  ⚠️ **Um período aberto por loja, e a garantia é do ÍNDICE ÚNICO parcial** — a checagem em
  código perde a corrida entre dois cliques, e o efeito seriam dois ciclos disputando o mesmo
  consumo, cada um fechando metade da dívida. Sobreposição de datas também é recusada: um
  mesmo dia em dois ciclos cobraria aquele dia duas vezes.
  ⚠️ **A ordem no fechamento é RECIBO e depois carimbo.** O recibo se calcula sobre o que
  ainda está em aberto; carimbar antes faria a consulta não achar nada e gravar zero para
  todo mundo.
  🔑 **O recibo (`consumo_periodo_pessoas`) é congelado**, não recalculado: o que foi cobrado
  de cada pessoa naquele dia é um fato, e precisa continuar respondível depois de alguém
  cancelar ou corrigir uma venda antiga.
  🔑 **`reabrir` existe porque fechar sem volta seria um beco** — o fechamento reescreve
  centenas de vendas num clique. ⚠️ Só o ÚLTIMO fechado se reabre: reabrir um antigo
  devolveria para aberto vendas que os ciclos seguintes já cobraram.
  🔑 **`DELETE` do período ABERTO existe porque a alternativa era destrutiva.** Sem ele, quem
  errasse as datas só sairia do ciclo FECHANDO — e fechar carimba todo o consumo como pago.
  O conserto de um engano de digitação não pode ser cobrar todo mundo. Só o aberto se apaga:
  nada foi carimbado nele.
  ⚠️ ~~**O consumo NÃO espera o ciclo existir.**~~ **REVERTIDO em 08/09/2026** — ver a entrada
  "Consumo de pessoa exige ciclo aberto" abaixo. A regra era: quem come hoje deve hoje, e o
  ciclo é só o momento em que se cobra. O dono pediu o contrário, e o preço que esta linha
  previa é exatamente o que passou a valer.
  ⚠️ **Período aberto é um SINGLETON por loja, e isso atrapalha teste.** Uma sonda que deixou
  um aberto fez a suíte seguinte falhar em cascata no `abrir`. A suíte apaga o que encontrar
  aberto antes de criar o seu, e apaga o próprio no fim.

- 🔑 **`/consumo/meu` e a tela *Meu consumo* não exigem permissão, só autenticação** — como a
  Ajuda, e pelo mesmo motivo: ninguém precisa de autorização para ver a própria dívida, e
  quem tem menos acesso é justamente quem mais precisa da tela. Ela vive no **menu do
  usuário** (pedido do dono), não no menu lateral.
  ⚠️ **O escopo vem do vínculo usuário↔pessoa NO SERVIDOR**, nunca de um `id_pessoa` vindo da
  tela: aceitá-lo deixaria qualquer um ler o consumo de qualquer outro. A suíte cobra isso
  com uma pessoa vizinha cujo cupom não pode aparecer.
  ⚠️ **`cmv.painel` NÃO abre as telas de período.** Elas mostram o que cada PESSOA deve —
  dívida individual, não número de negócio — e `cmv.painel` é a chave mais larga da casa:
  quem só acompanha o CMV passaria a ver o saldo dos colegas. Ficam com `consumo.periodos` ou
  `cmv.relatorios`.
  ⚠️ **Login sem pessoa ligada não é erro**, é o estado da maioria — e a tela diz isso em vez
  de mostrar zero: "não devo nada" e "não estou ligado a um cadastro" são coisas diferentes,
  e a segunda se resolve no cadastro de usuários.

- 🔑 **Consumo de pessoa exige ciclo ABERTO** (08/09/2026, pedido do dono; `routers/vendas.py`,
  tela `vendas/lancar`). **Inverte a decisão de 04/09** registrada acima: o consumo passou a
  só se lançar dentro de um ciclo, porque é nele que a dívida se acumula e por ele que ela se
  cobra.
  ⚠️ **O preço é o que a decisão anterior já previa**: sem ciclo aberto a casa para de
  registrar consumo de pessoa. Por isso a mensagem diz o CAMINHO ("abra um período em
  Consumo") e a tela oferece o link — um "não foi possível" aqui deixaria quem lança sem
  saber que o conserto mora em outra tela.
  ⚠️ **A checagem é do SERVIDOR, e vale para todo caminho.** A tela avisa antes e desabilita o
  botão, mas ela não é a única porta: a importação do PDV chega no mesmo `/vendas/importar`.
  ⚠️ **Só bloqueia venda COM pessoa.** Venda de balcão continua entrando sem ciclo nenhum —
  travar o caixa porque ninguém abriu um ciclo fecharia a casa.
  ⚠️ **A tela só bloqueia quando o servidor DISSE que não há ciclo.** Enquanto a resposta não
  chega, e se a pergunta falhar, o padrão é não atrapalhar: travar por não ter conseguido
  perguntar impediria também a venda sem pessoa. `GET /vendas/periodo-aberto` mora no router de
  vendas, e não em `/consumo`, por causa da chave — aquele pede `consumo.periodos` ou
  `cmv.relatorios`, e quem lança venda tem `cmv.fechamento` ou `cmv.painel`: buscado lá, o
  aviso daria 403 justamente para quem precisa dele.

- 🔑 **O relatório de consumo por pessoa recorta por CICLO, não por datas** (08/09/2026, pedido
  do dono; `services/consumo_pessoa.recorte`, tela e arquivo).
  ⚠️ **A seleção é pelo CARIMBO** (`vendas.id_consumo_periodo`), a mesma regra que a migração
  057 gravou. O fechamento leva tudo que estava em aberto até a data final, **inclusive consumo
  anterior ao início do ciclo**: filtrar por data mostraria um conjunto diferente do que foi
  cobrado — e este relatório é o documento da cobrança.
  ⚠️ **Ciclo ABERTO ainda não carimbou nada**: o que pertence a ele é o que está em aberto até
  o `fim` dele, exatamente como `previa_do_fechamento` calcula. Venda posterior ao fim é do
  próximo ciclo.
  🔑 **"Em aberto" é uma OPÇÃO, não a ausência de escolha** — é o que a casa tem a receber e
  ainda não cobrou, a pergunta mais frequente, e o único recorte possível numa loja que nunca
  fechou um ciclo. Sem ela o filtro nasceria vazio no primeiro dia.
  ⚠️ **A tela recebe os ciclos junto com os dados**, do próprio `/vendas/por-pessoa`. Buscá-los
  em `/consumo/periodos` daria 403 para quem entra por `cmv.painel` — que abre este relatório
  mas não as telas de ciclo — e o filtro apareceria vazio sem explicação.
  ⚠️ **O filtro do arquivo chama-se `ciclo`, não `periodo`**, e o cabeçalho do arquivo nomeia o
  ciclo: dois arquivos de ciclos diferentes seriam indistinguíveis depois de salvos, e a
  conversa viraria "mas eu já paguei esse".

- ⚠️ **Suíte que lança consumo precisa de ciclo aberto, e as datas dele NÃO podem ser fixas.**
  `comum.garantir_ciclo_de_consumo` abre um começando depois do último ciclo existente e
  devolve o id só se foi ela que o criou. Datas constantes colidem com os ciclos reais da base
  de trabalho e `abrir` devolve 409 por sobreposição — a suíte inteira desaba em cascata
  acusando de quebrado um código intacto. Custou uma investigação: um ciclo de um dia só,
  criado à mão na base, derrubou sete checagens de `smoke_consumo_periodo`.

- 🔑 **A conta do "vendido e não saiu" é AGREGADA por produto, nunca por venda** (11/09/2026).
  A primeira versão da prévia perguntava, por VENDA, se existia movimento com
  `origem_id = venda.id`. Errado: a baixa que a FUSÃO faz (`produtos_vinculo`, "o que foi
  vendido e nunca saiu") é **um movimento único** com `origem_tipo = 'VINCULO'`, cobrindo todas
  as vendas do cadastro absorvido de uma vez — nenhuma delas casa por `origem_id`.
  ⚠️ **Medido, e por pouco não foi ao ar**: a água mineral tinha **138 vendidas e 138 já fora
  do estoque** (128 pela fusão, 10 por venda), e a prévia anunciava **128 faltando**. O botão
  teria baixado em DOBRO — e o razão é append-only, então o conserto seria um estorno por
  movimento.
  🔑 **O quanto é agregado; de QUAIS vendas sai é cronológico.** O que falta vem de
  `vendido − já saiu`; as saídas são lançadas das vendas mais ANTIGAS para as mais novas até
  cobrir a diferença, e assim cada uma continua levando a data da venda que a originou. A
  última pode entrar PARCIAL — o que falta raramente cai no fim exato de uma venda.
  ⚠️ Movimento ESTORNADO não conta como saída: a contrapartida devolveu a mercadoria, e a venda
  voltou a dever baixa.

- 🔑 **A reconciliação do PDV reapontava a venda e NÃO baixava o estoque** (11/09/2026, achado
  na varredura). Item de venda que entra sem produto não baixa — e está certo, não há de onde
  tirar. Quando alguém faz o vínculo, `cardapio.reconciliar` reaponta o item e recalcula o custo
  congelado, mas a saída que ficou para trás nunca acontecia.
  🔑 **O `fundir` já fechava esse mesmo buraco**, e a justificativa estava escrita lá desde
  sempre: *"comprou 15, vendeu 10, e o saldo dizendo 15. Na primeira contagem faltariam 10,
  aparecendo como ajuste de inventário — que é onde a diferença some sem nome."* A mesma
  situação, dois caminhos, e só um resolvia.
  ⚠️ **O sintoma NÃO aparece nos números da tela.** O saldo fica apenas negativo, não "negativo
  e mais 128 que nem chegaram a sair" — foi assim que 128 unidades de um produto real passaram
  dez dias despercebidas. Dá para ver o dia da virada: as vendas importadas até 09/09 07:25 não
  baixaram; as de 10/09 em diante, todas.
  ⚠️ **Uma saída por VENDA, com a DATA da venda.** O razão é o extrato do que aconteceu: um
  lançamento somado no dia de hoje diria que a casa consumiu tudo hoje, e o CMV de cada dia
  ficaria errado nos dois sentidos. `pode_retroativo` vem da permissão de quem clica, e mês
  fechado é recusado — uma recusa não derruba as outras.
  ⚠️ **A prévia mostra o saldo DEPOIS**, porque quase toda baixa destas deixa negativo. E
  resolve a RESERVA do local como o lançamento vai fazer: sem isso a coluna dizia "—" para todo
  produto sem local padrão, e quem confirma não via para onde a mercadoria saía.
  ⚠️ **`id_produto` no `baixar` existe por causa da SUÍTE.** A tela usa o botão único, como
  pedido; sem o filtro, cada rodada do teste baixava o estoque da casa inteira e os cenários que
  medem a identidade da movimentação acusavam — a armadilha que a memória de estoque já registra
  sobre saldo negativo.

- 🔑 **O agendador COMITA os cadastros antes de gravar a venda** (11/10/2026,
  `services/pdv/agenda.py`). `rota_vendas.importar` abre a conexão dela, e o prato que a
  passada acabou de criar (ainda não comitado na conexão do agendador) não existia para a
  gravação: a primeira venda dele derrubava o lote inteiro com
  `venda_itens_id_produto_fkey`. Reproduzido na base local com sete pratos novos do PDV.
  ⚠️ O botão "Buscar no PDV" nunca teve isto: ele fecha o bloco dos cadastros antes de
  importar. **Os dois caminhos chamam a mesma gravação, mas não com a mesma transação.**
  ⚠️ O relógio (`regra.marcar`) é gravado ANTES desse commit, porque o commit solta o
  advisory lock e uma segunda instância buscaria junto.
  ⚠️ Erro genérico agora faz `rollback` antes de registrar o erro: com a transação abortada
  o `UPDATE` do erro falhava, o relógio não andava e a passada se repetia a cada minuto.
  ⚠️ **Não há suíte que rode `rodar_uma`** — a prova foi um roteiro avulso (prato e venda
  cancelada de teste, `PROVA-AG-*`). Falta virar checagem em `smoke_pdv_legal`.
  ⚠️ **NÃO era esta a causa da parada no ar** de 09/10 a 11/10/2026 — foi achada procurando
  por ela. A causa é o item abaixo.

- 🔑 **`venda_itens.origem_custo` tinha 20 caracteres, e dois rótulos não cabiam** (migração
  111, 11/10/2026). `ficha_rascunho_parcial` (22) e `ficha_rascunho_sem_custo` (24) existem
  desde 02/09/2026, quando a ficha em rascunho passou a custear a venda. Só aparecem quando
  se VENDE um prato cuja ficha em rascunho está incompleta ou sem custo — e aí o lote
  inteiro cai com `StringDataRightTruncation`, porque a transação é uma só.
  ⚠️ **Parou a agendada E a manual**: as vendas do ar ficaram paradas em 10/10 09:53 (uma
  manual passou naquela manhã, antes de o prato ser vendido de novo). Reproduzido na base
  local com o mesmo erro, antes e depois da migração.
  ⚠️ **Um item ruim derruba TODAS as vendas do período**, e o erro não diz qual item nem
  qual coluna. Rótulo novo de origem de custo se confere contra o tamanho da coluna (40).
  ⚠️ **A mensagem de erro da agenda só existe na tela de Integrações** — o conector não a
  expõe, e ela foi o que fechou o diagnóstico. A bateria passava 85/85 com o defeito de pé:
  nenhuma suíte vende prato de ficha em rascunho sem custo.
  ✅ Fechado em 14/10/2026 pelos três itens abaixo e pelas checagens 7b e 7c de
  `smoke_vendas` (os dois rótulos longos gravados inteiros; lote com uma venda ruim).

- 🔑 **Cada venda da importação num SAVEPOINT** (14/10/2026). `vendas/importar` grava o que
  dá e devolve o resto em `falhas` (`documento`, `data`, `erro`), com a frase
  "N NÃO gravada(s): doc (motivo)" na `message` (`frase_das_falhas`, reaproveitada pela
  busca do PDV). Os contadores da venda desfeita voltam junto.
  ⚠️ **Falhou TUDO, a exceção sobe como antes** — é a venda única digitada na tela, e quem
  lança precisa do erro. Violação do índice único conta como **repetida**, não falha (o
  agendador e o botão gravando o mesmo cupom ao mesmo tempo).
  ⚠️ **Venda que ficou de fora põe a integração em ERRO** (`ultimo_status` no botão,
  `agenda_ultimo_erro` na agenda), e a tela mostra o aviso em VERMELHO. É obrigatório, não
  enfeite: a janela seguinte começa dois dias antes da última venda GRAVADA, e o cupom mais
  velho que isso não volta sozinho — sai só com `desde=` depois de corrigida a causa.

- 🔑 **A busca que falhou e a venda que parou viram ALERTA** (14/10/2026, `services/alertas`).
  `integracao.pdv`/`integracao.omie` (crítico, com a última mensagem) para quem tem a chave
  da integração; `vendas.paradas` (atenção, a partir de 3 dias sem venda do PDV com a
  integração ligada) para quem tem `cmv.painel`. O segundo existe porque o botão que estoura
  no meio da gravação não deixa mensagem em lugar nenhum — só a data parada.

- 🔑 **`smoke_rotulos_cabem`** (14/10/2026) confere, sem API, o rótulo gravado pelo código
  contra o tamanho da coluna no banco: os produtores de `origem_custo` (que viajam por
  variável e nenhuma varredura genérica acharia) e todo literal de coluna com nome ÚNICO
  no esquema. ⚠️ Nome repetido (`status`, `tipo`, `origem`) fica de fora — não há como saber
  para qual tabela vai. Produtor novo de `origem_custo` entra em `PRODUTORES_DO_CUSTO`.

- 🔑 **A tela do período estava certa; a ESPERA da bateria não esperava** (14/10/2026). A
  checagem "o dado do cabecalho continua a vista" (`verificar.mjs`, seção 10) falhou em sete
  rodadas seguidas lendo "carregando…". Primeiro, a espera fixa de 1,5 s ficou curta com o
  `.next` recém-apagado. Depois, a troca por "esperar o carregando sumir" criou uma corrida:
  a LISTA de onde se clica não tem "carregando", a espera voltava na hora e a leitura pegava o
  período ainda carregando. Agora a checagem espera a URL do período E o texto.
  ⚠️ **O que custou caro foi confiar em sinal errado.** O evento `response` do puppeteer não
  registrou respostas que o CDP (`Network.loadingFinished`) mostrava, e isso sustentou por
  horas "o navegador pede e não recebe". A foto do diagnóstico, tirada DEPOIS da leitura,
  mostrava um estado que a leitura não viu. Descartados no caminho: versão do Next, compilação
  a frio, lentidão da API, service worker, `<main>` escondido e aba em segundo plano.
  ⚠️ **Espera que pode ser verdadeira ANTES da ação não espera nada.** Condição de espera depois
  de um clique precisa de algo que só a tela de DESTINO tem (aqui, a URL).
  ⚠️ Achado à parte, medido numa sonda: aba escondida atrás de outra não roda o polling por
  animação do `waitForFunction` — a mesma espera vai de 1 s a 15 s. Não era a causa aqui (a aba
  estava visível), mas teste que alterna abas precisa trazer a da vez para a frente.

- 🔑 **A venda baixa da GÔNDOLA do dia** (176, 02/12/2026): `_baixar` pergunta `gondolas.local_da_venda` pela data
  da venda antes de usar o local de venda do produto. A regra mora em `docs/memoria/estoque.md` (Gôndolas).

## Armadilhas já pagas

- ⚠️ **`toISOString()` é UTC, e depois das 21h em Brasília ele já diz amanhã.** A tela de
  Vendas propunha a data de amanhã para a importação do dia: um restaurante que fecha às 23h
  lançaria a venda inteira no dia seguinte, o CMV do mês fecharia errado e nada na tela
  denunciaria. Toda data que vira texto `aaaa-mm-dd` no front passa por **`lib/datas.ts`**
  (`hoje`, `diaLocal`, `somarDias`, `somarMeses`, `primeiroDiaDoMes`) — `sv-SE` é o formato
  ISO no fuso de quem está olhando. É a mesma armadilha que o banco resolve com a sessão em
  `America/Sao_Paulo`.

- 🔑 **No cupom vale o nome do PDV, não o do cadastro** (`venda_itens` no detalhe da venda,
  03/09/2026, pedido do dono). É o que o caixa e o cliente viram — e, medido na base real, ele
  costuma ser **melhor** que o do cadastro: `produtos.nome` chega **truncado em 40 caracteres**
  nos itens de catering (o mapeador apara no tamanho da coluna), enquanto `nome_curto` traz a
  descrição inteira; e um rascunho chamado `RASCUNHO ANTIGO DO PAO DE QUEIJO 085800` tem
  `PAO DE QUEIJO` como nome de PDV.
  ⚠️ **O nome do CADASTRO não some**: quando os dois diferem, ele aparece embaixo como
  `cadastro: …`. Quem confere o cupom contra o cadastro precisa saber em que produto a linha
  caiu — mostrar só o do PDV esconderia justamente o que se está conferindo. São **10 casos em
  639** produtos do PDV, então não polui.
  ⚠️ **Sem nome de PDV, cai no do cadastro.** Produto lançado à mão nunca teve um, e é por isso
  que a checagem antiga ("com o prato vendido") continua valendo: ela passou a cobrir o caminho
  de reserva sem precisar de linha nova.
  ⚠️ O endpoint manda os DOIS (`produto` e `produto_curto`) e a tela escolhe. Fazer o servidor
  decidir com um `coalesce` mudaria o significado do campo em todo lugar que já o consome.

- 🔑 **O cupom CANCELADO entra, marcado — e o painel diz quantos e quanto** (03/09/2026, pedido
  do dono). Ele era descartado em `preparar`, e o efeito era a conferência não fechar: medido na
  conta real, o PDV dizia **164 cupons** em 02/09 e o Botané mostrava **154**, sem nada
  explicando os 10. Quem confere não tinha como distinguir "excluídos de propósito" de "sumiram"
  — e a desconfiança foi relatada como perda de dado grave.
  ⚠️ **Ele NÃO baixa estoque**, e é isso que o deixa entrar: mercadoria que voltou para a
  prateleira (ou nunca saiu) não pode sair do razão, que é append-only. A suíte cobra que
  `venda cancelada do PDV × movimento de estoque` seja zero.
  ⚠️ **E não conta em receita nenhuma**: tudo que soma dinheiro já filtrava `NOT cancelada` —
  conferido em `services/cmv.py:376` e `:501` e no painel antes de mexer.
  ⚠️ **Item cancelado dentro de cupom VÁLIDO continua fora.** São dois níveis de cancelamento, e
  o segundo é o que passa despercebido. Já no cupom cancelado os itens entram como vieram:
  filtrar ali faria a venda cancelada valer menos do que o PDV diz que ela valia, e é contra o
  número do PDV que ela existe para ser conferida.

- 🔴 **`iscancelado` no CABEÇALHO NÃO quer dizer cupom cancelado** (03/12/2026, achado do
  cliente: 02/12 dava 6.003,50 aqui e 8.084,00 no PDV). O PDV liga esse sinal quando
  **qualquer item** é cancelado. O cupom segue válido: nota autorizada (`status_sefaz` 100),
  pago, e `valortotal` já é só a soma dos itens vivos. Conferido no bruto de 26/08 a 02/12:
  **209 cupons e R$ 42.443,00** tinham saído inteiros da receita, em 61 dias.
  🔑 O cancelamento de verdade tem outra cara: `isestornado`, nota cancelada (101) e todas as
  linhas canceladas (só 2 no período). Regra em `mapeadores.cupom_cancelado`: cancela com
  `isestornado`, nota cancelada (101/135/151/155, `cancelado` ou `chave_acesso_cancel`) ou
  nenhum item vivo. Nota 0 ou 217 (não transmitida) NÃO cancela.
  ⚠️ **A nota de 03/09/2026 abaixo ("02/09 fecha no centavo, 154 cupons, 10 cancelados") estava
  errada**: os 10 eram desse tipo, e o 02/09 certo é 164 cupons e R$ 23.178,00. Os
  "cancelados" que a tela mostrava eram, quase todos, cupons válidos com um item cancelado.
  🔑 **Para o que já entrou: `POST /pdv/cancelados/revisar`** (Integrações ▸ PDV Legal ▸
  "Cupons com item cancelado"). Relê o PDV dia a dia, até 120 dias por vez; a prévia lista a
  venda, o item que fica de fora e o valor; "Corrigir" a reativa pelo mesmo `_gravar_item` da
  importação (custo congelado de HOJE, baixa de estoque na DATA da venda). Período fechado no
  CMV fica de fora com o motivo. A busca de sempre não conserta isso sozinha: documento
  repetido não muda.
  ⚠️ Sobra pequena e diferente, sem relação com cancelamento: em 16 dos 99 dias os itens
  diferem do cabeçalho em R$ 15 a 80. São a **taxa de entrega** (`valorentrega`, que não entra)
  e o desconto por item. Ainda não tratado.

- 🔑 **O DESCONTO do cupom passou a ser importado** (`vendas.desconto`, 03/09/2026). A coluna
  existia desde o começo e nunca foi preenchida — a mesma história do `usuario_setores`. O
  Botané gravava a soma dos ITENS (bruto) e o PDV informa o valor cobrado (líquido). Medido na
  conta real: **02/09 diferia 26,50, 29/08 diferia 13,50 e 28/08 diferia 722,00** — em todos,
  exatamente o desconto do dia.
  ⚠️ **Receita é o DENOMINADOR do food cost**: inflada, ela faz o food cost parecer melhor do
  que é. É o mesmo erro silencioso do custo zero.
  ⚠️ **O desconto fica no CABEÇALHO, não rateado nos itens.** Ele é um fato do cupom, e
  distribuí-lo entre as linhas seria invenção. A consequência, declarada: a receita **por
  produto** (`services/cmv.py:495`, os mais vendidos) continua BRUTA. O total do dia e o do
  período estão exatos.
  ⚠️ **A soma do desconto vai por SUBCONSULTA**, nunca `sum(v.desconto)` no mesmo SELECT: o join
  com os itens repete o cabeçalho uma vez por linha, e somá-lo ali multiplicaria o desconto pelo
  número de itens do cupom.
  Depois disso, 02/09 fecha no centavo: 154 cupons, 10 cancelados, R$ 21.897,50 — os três iguais
  ao PDV.

- 🔑 **O filtro de DIA na tela de Vendas** (03/09/2026). O servidor já aceitava `inicio` e `fim`
  desde sempre; a tela nunca ofereceu, e conferir um dia contra o PDV exigia rolar a lista até
  achar onde a data virava. Um campo só, não um par: a pergunta é "como foi o dia X".
  ⚠️ **Medir a lista de vendas é `<li>`, não `<table>`.** A checagem desta tela errou o lugar
  DUAS vezes: primeiro com `textoVisivel`, que anexa o VALOR dos campos de input — a caixa de
  busca continha o documento, então "a lista tem a venda" dava verdadeiro com a lista vazia, e a
  checagem irmã passava com a tela quebrada; depois com `tbody tr`, que é sempre zero ali, e aí
  "esvaziou" passava trivialmente e "voltou" falhava sempre, acusando a tela de um defeito que
  ela não tinha. Validar o seletor numa sonda isolada antes de gastar a bateria é o que separou
  as três coisas.

- 🔑 **Custo congelado na venda = custo da PORÇÃO** (26/09/2026, migração 094). Era
  `custo da ficha ÷ rendimento` (o cookie saía pelo custo de 1 KG de massa). A regra mora
  em Custos — ver `custos.md`, "O custo unitário da ficha é o da PORÇÃO".

- 🔑 **Documentos por MOTIVO: filtro, quadros, impressão e comparativo** (1.1.137, pedido do
  dono 26/10/2026: *"no painel de documentos filtros e quadros por motivos, onde podemos realizar
  a impressão e comparativos"*). Sem migração.
  - Lista (`GET /vendas?motivo=`): `VENDA` (sem motivo e não consumo interno), `QUALQUER` (todo
    documento com motivo — o cancelado também, marcado) ou um motivo; outro valor é 422. O filtro
    de dia virou PERÍODO (`de`/`ate` na URL); o "de" sozinho recorta aquele dia.
  - `GET /vendas/motivos` → `services/vendas_motivos.painel` — a MESMA função do relatório
    `vendas-motivos`. 🔑 O custo é o que SAIU DO ESTOQUE (SAIDA_CONSUMO_INTERNO/SAIDA_PERDA de
    origem VENDA, líquido de estorno pelo `id_estorno_de`), a conta do CMV; ⚠️ mas pela DATA DO
    DOCUMENTO, e o CMV conta pela data do movimento (só diverge na baixa atrasada entre meses).
    Custo pela ficha e referência (preço digitado) vão ao lado. Cancelado fica fora. Sem datas,
    o mês corrente; até dois anos.
  - Comparativo: `painel_vendas._anterior` (mesmo tamanho logo antes; um dia, o mesmo dia da
    semana anterior). Variação sobre zero é nula.
  - Quadros: por motivo, evolução empilhada (`GraficoBarras` ganhou `partes`), produto (o do
    MOVIMENTO: kit sai pelos componentes), pessoa, motivo da perda, documentos (até 500 na tela,
    todos no arquivo).
  - 🔑 A perda de Ajustes entra só como REFERÊNCIA (o dono é o painel de Estoque), e só sem
    filtro de pessoa e com a Perda entre os motivos.
  - Tela `vendas/motivos`: tudo na URL; ⚠️ o que filtra nos cartões e na tabela de pessoas NÃO é
    `<button>` — o `@media print` da casa esconde todo botão, e o cartão sumiria do papel. O
    recorte vai escrito numa linha `print:block`.
  - Exportação: filtros `motivo_venda` (vendas-documentos, com VENDA) e `motivos_venda`
    (vendas-motivos) — ⚠️ declarados também em `_Filtros` de `routers/exportacoes.py`, senão a
    query string é ignorada em silêncio.
  - Cobertura: `smoke_vendas_motivos.py` (44) e `verificar-motivos.mjs` (15, rodado pela bateria).

- 🔑 **O MOTIVO de um documento que não é venda** (1.1.136, migração 134, pedido do dono
  26/10/2026): *"ao lançar um documento à mão … campo Motivo, e quando selecionado algum, ter um
  campo Observação: Perda, Prêmio, Brinde/Aniversário, Outros … basicamente consumo interno, saindo
  pelo custo"*. A caixa "Considerar consumo interno" (095) virou o motivo CONSUMO_INTERNO.
  - `vendas.motivo` (CONSUMO_INTERNO, PERDA, PREMIO, BRINDE, OUTROS), `motivo_observacao`,
    `id_motivo_perda` (→ `perda_motivos`) e `id_premio` (→ `fidelidade_premios`; em uso desde a
    147/1.2.1: motivo PREMIO exige `codigo_premio` — ver `reservas.md`, "O documento com motivo
    Prêmio liga o prêmio"). CHECK: com motivo, `consumo_interno` é verdadeiro. A migração deu
    o motivo CONSUMO_INTERNO a todo consumo interno antigo.
  - 🔑 **`consumo_interno` continua sendo a chave de "fora da receita"** para TODO motivo: as dez
    consultas que já o excluem (apuração, margem, painel, início, cardápio) não mudaram.
  - `_normalizar_motivo` (routers/vendas.py): `consumo_interno=true` sem motivo vira
    CONSUMO_INTERNO (tela antiga, conector); CONSUMO_INTERNO exige pessoa; PERDA exige motivo de
    perda ativo; OUTROS exige observação (422). Os outros motivos NÃO exigem pessoa.
  - Saída (`_tipo_da_saida`): PERDA → `SAIDA_PERDA` com `id_motivo_perda` (entra em Perdas e no
    relatório de perdas); os outros → `SAIDA_CONSUMO_INTERNO`. O rótulo do movimento é
    "<motivo>: <observação>". Vale também no "acrescentar itens" e na baixa atrasada.
  - ⚠️ **Trocar a data relança o razão** (`alterar`): a perda volta COM `id_motivo_perda`, senão
    `lancar` recusa (exigir_motivo_perda). E a conferência "vendido × saiu" aceita `SAIDA_PERDA`
    de origem VENDA, como já aceitava o consumo interno — senão o botão baixaria de novo.
  - CMV: `consumo_por_motivo` na apuração (`cmv.consumo_por_motivo`, líquido de estorno; saída
    avulsa = "saídas de estoque"); somado parte a parte entre lojas; painel e exportação mostram
    as partes quando há mais de uma.
  - Tela: `vendas/lancar` — Motivo (Consumo interno desabilitado sem pessoa), Motivo da perda,
    Observação e o aviso do que acontece; lista e detalhe mostram o motivo. Conector: `lancar_vendas`
    aceita `motivo`, `motivo_observacao`, `id_motivo_perda`.
  - Cobertura: `smoke_venda_motivo.py` (27) e `verificar.mjs` (campo, motivo da perda, Outros).

- 🔑 **Venda de pessoa como CONSUMO INTERNO** (migração 095, 26/09/2026). Pedido do dono:
  *"quando lanço uma venda para uma pessoa, habilitar um novo campo, Considerar consumo
  interno … não é considerado no CMV, somente o custo … mesma regra do consumo interno."*
  `vendas.consumo_interno`; a caixa só aparece na tela depois de escolher a pessoa, e o
  servidor recusa (422) consumo interno sem pessoa — sem dono, é perda.
  - O estoque sai como `SAIDA_CONSUMO_INTERNO` (origem continua `VENDA`, que é por onde o
    cancelamento acha o movimento). O custo cai na linha "dos quais: consumo interno" da
    apuração, líquida de estorno.
  - ⚠️ **Fora da receita e do CMV teórico em TODO lugar que soma venda**: apuração (receita,
    desconto do cupom, teórico, receita com ficha), margem por prato e painel de início. Não
    fazer isso deixaria um prato que ninguém vendeu no food cost, pelo preço E pela ficha.
  - ⚠️ **A conferência "vendido × saiu" reconhece o consumo interno de VENDA** como saída
    (`SAIDA_CONSUMO_INTERNO` com `origem_tipo = 'VENDA'`) — sem isso o botão de baixa
    atrasada baixaria de novo. E a baixa atrasada usa o tipo do documento.
  - Continua no consumo por pessoa e no ciclo: o documento é da pessoa.
  - ⚠️ Não coberto: a fusão de cadastros (`produtos_vinculo`) baixa o "vendido e não saiu" do
    cadastro que sai como venda, sem distinguir consumo interno — caso raro.
  - Cobertura: `smoke_venda_consumo_interno.py` (18).

- 🔑 **O consumo no ciclo aberto, na ficha da pessoa** (26/09/2026). Pedido do dono: *"no
  cadastro da pessoa, incluir um item referente a consumos no período aberto atual."*
  `GET /vendas/por-pessoa/{id}/ciclo-aberto` (`consumo_pessoa.apurar`, por documento com os
  itens, recortado pelo ciclo aberto — a MESMA consulta do relatório) e o cartão
  `fornecedores/[id]/consumo-da-pessoa.tsx`, que reaproveita a `TabelaPorDocumento`.
  - ⚠️ Mesma chave do relatório (`cmv.painel`/`cmv.relatorios`): ver a ficha não é ver o que
    a pessoa deve. Sem a chave, o cartão SOME (o 403 é engolido de propósito); outro erro vira
    aviso.
  - ⚠️ Fornecedor que nunca consumiu não ganha cartão vazio; quem não é só fornecedor vê
    "nenhum consumo", porque "não deve nada" é informação.
  - Sem ciclo aberto, o cartão diz isso e aponta para Consumo.

- 🔑 **Cancelar a venda devolve também a PRODUÇÃO que ela disparou** (08/10/2026, migração
  110). Achado do dono em produção: vendeu um Café Passado (NA_HORA, um insumo), cancelou, o
  café voltou e o pó não. A baixa da venda nasce com `origem_tipo = 'VENDA'`, mas a produção
  na hora grava os movimentos dela com `origem_tipo = 'PRODUCAO'` apontando para
  `producoes.id` — e o cancelamento só procurava a primeira. Sobrava a produção inteira: o
  produzido com saldo e o insumo consumido por uma venda que não existiu.
  - `producoes.id_venda` liga as duas; `producao_da_venda` e `estoque.produzir` recebem
    `id_venda`. O cancelamento estorna VENDA + PRODUCAO num `ORDER BY id DESC` só.
  - ⚠️ A ordem importa: volta a saída da venda, depois sai a entrada da produção, por último
    voltam os insumos. Em outra ordem o produzido passa por negativo.
  - ⚠️ O vínculo das produções antigas saiu do instante da transação
    (`vendas.importada_em = producoes.data`) mais o documento na observação. Venda SEM
    documento ficou de fora de propósito. Na base local: 483 de 483 ligadas.
  - ⚠️ **Não coberto: a venda cancelada ANTES desta correção.** Ela já está `cancelada`, o
    cancelamento recusa repetir, e a produção dela continua de pé (236 na base local, quase
    tudo rastro de suíte). O conserto é estornar os movimentos da produção em Estoque.
  - ⚠️ A linha em `producoes` continua existindo depois do estorno — não há "produção
    cancelada". Quem lista produções vê a que foi desfeita.
  - Cobertura: `smoke_vendas.py`, seção 6 (três movimentos estornados, insumo de volta,
    prato em zero).
- 🔑 **O preço do DIA DA VENDA, não o de hoje** (1.1.114, 20/10/2026, pedido do dono: *"o preço
  considerado na venda é o preço atual, devemos considerar o preço de venda como o do dia da venda
  não do dia do lançamento"*).
  - `services/precos.na_data(cur, id_produto, id_unidade, data)`: vigência `[vigente_de,
    vigente_ate)` — `gravar` fecha o velho com `ate = hoje` e abre o novo com `de = hoje`, então no
    dia da troca vale o NOVO (o `>` estrito). Loja antes da casa, como no `vigente`.
  - ⚠️ Data anterior ao primeiro preço conhecido cai no PRIMEIRO preço (a casa cadastrou preço
    depois de já vender; sair de graça seria pior).
  - `GET /vendas/precos?data=&ids=` alimenta a tela (chave em texto). A tela marca `preco_auto` na
    linha que ELA preencheu: mudar a data reescreve só essas; o valor digitado fica.
  - Na importação, `_preparar_itens` resolve o produto (código, depois nome exato) ANTES do preço,
    e a linha MANUAL/PLANILHA sem valor sai pelo preço do dia. ⚠️ O PDV com zero continua zero:
    o cupom traz o valor cobrado.
- 🔑 **Acrescentar itens a uma venda** (1.1.114, pedido do dono: *"permitir editar um documento,
  adicionar mais itens, desde que o período que ele esteja já não foi fechado"*).
  - `POST /vendas/{id}/itens`. A linha passa por `_preparar_itens` + `_gravar_item` — a MESMA
    função da importação (custo congelado, baixa, produção na hora); a política aplicada é a
    CONGELADA na venda (`cupom_base`/`cupom_desconto_pct`), não a de hoje.
  - `_por_que_nao_edita`: cancelada; origem fora de MANUAL/PLANILHA (o cupom do PDV é do PDV);
    `id_consumo_periodo` (o ciclo já cobrou); `cmv_fechamentos` FECHADO na data. ⚠️ Sem exceção
    para `estoque.retroativo` — quem precisa reabre o período.
  - O detalhe devolve `pode_acrescentar` e `por_que_nao_acrescenta`; a tela só mostra o botão então.
  - ⚠️ Só ACRESCENTA. Tirar linha é cancelar a venda (o estorno devolve tudo) e lançar de novo.
  - Cobertura: `smoke_vendas.py` (seções "O PRECO DO DIA" e "ACRESCENTAR ITENS"), `verificar.mjs` 11zz.
- 🔑 **Renomear o ciclo de consumo** (1.1.114): `PUT /consumo/periodos/{id}` `{nome}` — aberto ou
  fechado, só o nome (`consumo.periodos`). Vazio = sem nome (valem as datas). Cobertura:
  `smoke_consumo_periodo.py` seção 9.

## PDV: "a cada hora" só em dias e horário escolhidos (migração 181, 03/12/2026)

🔑 Pedido do dono: *"na integração com o PDV, uma opção Hora em Hora em dias e horários configurados.
Exemplo: Ter - Sáb, das 9 às 18."*
- `integracoes.agenda_dias` (smallint[], 1 = segunda … 7 = domingo), `agenda_hora_de`, `agenda_hora_ate`;
  CHECK `ck_integracoes_janela` (as três nulas, ou todas válidas com de ≤ até). Comuns ao Omie e ao PDV;
  só a tela do PDV oferece.
- Regra em `agenda_integracao.deve_rodar` (a única): HORARIA com janela roda dentro dos dias e das horas, UMA
  vez por hora DO RELÓGIO (9h, 10h… — não "uma hora depois da última", que escorrega), e o "até" é inclusive.
  Sem janela, segue "uma hora depois da última". A última rodada do banco é comparada no fuso da casa.
- `PUT /pdv/config`: `agenda_dias` ausente MANTÉM (cliente antigo não apaga), lista vazia TIRA; validação
  no modelo (dia 1–7, horário obrigatório com dias, de ≤ até). Auditoria leva a janela.
- Tela: com "a cada hora", a caixa "Só em alguns dias e horários" (`#pdv-com-janela`), os dias
  (`[data-dia-janela]`, sugere Ter–Sáb), Das/Até (`#pdv-hora-de`/`#pdv-hora-ate`, sugere 9–18) e a conta
  (`#pdv-janela-conta`: quando roda e quantas buscas por semana). Outra frequência tira a janela ao salvar.
- ⚠️ A venda depois da última hora só entra na primeira busca do próximo dia marcado: quem quer o fechamento
  no mesmo dia põe o "até" uma hora depois de fechar.
- Cobertura: `smoke_agenda_janela.py` (20) e `verificar-sino-e-janela.mjs` seção 2.

- ➡️ **Contas a receber: forma combinada e chave Pix na geração do lote** (1.3.105, migração 212, 13/12/2026) —
  regra em `financeiro.md`. `consumo_lotes.forma_prevista` é separada de `forma_pagamento` (a da baixa).

## "Buscar no PDV" no painel de vendas, seguindo o "Ver" (15/12/2026, 1.3.132, sem migração)
🔑 Pedido do dono: *"no painel de vendas, incluir o botão Buscar no PDV, puxar da filial selecionada no Ver, ou de
todas se tiver selecionado Rede"*. Botão `#painel-vendas-buscar-pdv` (só com `integracao.pdv`). Loja do Ver = uma
busca; Rede = uma por loja de `p.lojas` (o que o servidor resolveu), em sequência, cada uma com a própria integração.
- `api.postNaLoja(id, ...)` manda `X-Unidade` de outra loja; o servidor confere como o seletor (`ve_unidade` + a
  permissão naquela loja).
- ⚠️ `POST /pdv/sincronizar?so_configurada=true`: loja SEM integração (ou em modo simulado) é PULADA com
  `pulada: true` — sem isso o `_cliente` cairia no modo simulado e gravaria vendas de DEMONSTRAÇÃO numa loja real.
  A busca de Vendas (lista) continua sem o parâmetro. Uma loja que falha não para as outras; o aviso junta as frases.
- ⚠️ Não testado: o pular (toda loja local tem PDV) e o botão no navegador.

- 🔑 **Categorias do PDV** (224, 15/12/2026): o grupo do cardápio do PDV espelhado em Tabelas de apoio e ligado ao produto (`id_pdv_categoria`). Regra e pendências em `cadastros.md` (seção "Categorias do PDV").

## Menu PDV — o espelho dos cadastros do PDV (migração 225, 15/12/2026, 1.3.139)

🔑 Pedido do dono: *"criar um menu PDV, onde este será a ponte entre o botane e o pdv … categorias, todo o cadastro
de operação, financeiro, preço e impostos e cadastros que serão utilizados no produto … somente para leitura e ter tudo
centralizado … tentar manter tudo igual em ambos os sistemas"*.
- `services/pdv/espelho.py`: `RECURSOS` (22 leituras do PDV, cada uma com escopo `conta` → `id_unidade 0` ou `filial` →
  a loja). `pdv_espelho` guarda cada registro como veio (jsonb); `pdv_espelho_puxadas` a última puxada + o RAIO-X dos
  campos (preenchidos/zerados/distintos/exemplo) — é a análise de "que campos o PDV usa de fato".
- **Só `cliente.get`**: nada escreve no PDV. Puxar é UM recurso por chamada (a tela faz o laço) — produto e tabela de
  preço têm milhares de linhas, e tudo numa requisição estouraria o tempo no ar. Puxar substitui o espelho do recurso.
- ⚠️ Corta campo de senha/token/segredo e texto > 2.000 caracteres (logotipo base64) antes de gravar.
- ⚠️ Erro do PDV num recurso fica registrado (`erro`) e não derruba os outros — rota inexistente/sem permissão na conta
  aparece na Visão geral.
- Tabela de preço: preço do PDV × preço vigente daqui (da loja, ou da casa) e filtro "só onde difere".
- **Campos da API**: lê as páginas `/Help/Api/<rota>` (e os sub-modelos `ResourceModel`, um nível) — campo, tipo,
  descrição, obrigatório. Em lotes de 4 com pausa (`/pdv/espelho/modelos/ler?inicio=`). As rotas em `ROTAS_MODELO`.
- Recusa (409) loja sem PDV ou simulada. Permissões: ver = `pdv.consultar` (nova, Administrador e Gerente) ou
  `integracao.pdv`; puxar = `integracao.pdv`/`admin.integracoes`.
- Menu: grupo **PDV** (seção Sistema) com Ponte com o PDV, Categorias do PDV e a Exportação (que saiu de Cadastros e
  continua só com o envio ligado).
- ⚠️ Feito sem a credencial (local quebrada): os nomes das rotas batem com o catálogo de agosto, mas o FORMATO das
  respostas de várias (modificador com data, oem/configuracoes, tools/*) só se conhece na primeira puxada no ar.
- `smoke_pdv_espelho` 21/21 (PDV falso, transação desfeita).
- ⚠️ **1.3.140 (15/12/2026)**: a primeira puxada no ar mostrou que `filial/get` traz `chaveproducao` e
  `chavehomologacao` (CSC da NFC-e), que o filtro só de senha/token deixou passar. `_SENSIVEL` agora corta
  também `chave|key|csc|certificado`. Depois de promover, **repuxar Filiais** para apagar os valores do espelho.
  Também: sub-modelos `System.*` (ruído do ASP.NET) fora dos Campos da API.
- Análise dos campos feita com a primeira puxada: [`docs/pdv-campos-analise.md`](../pdv-campos-analise.md).

## Perfil tributário (migração 226, 15/12/2026, 1.3.142)

🔑 Pedido do dono: *"cria o perfil tributário puxado do PDV"* (saiu da análise `docs/pdv-campos-analise.md`).
- `perfis_tributarios` (cfop, csosn, cst, icms, pis_cofins, servico, reforma jsonb, `assinatura` única = a
  combinação normalizada) e `produtos.id_perfil_tributario`.
- `services/pdv/perfis_tributarios.montar`: lê o ESPELHO `tabelapreco` (as duas lojas; nada chamado no PDV), cada
  combinação não vazia vira perfil, produto ligado pelo código do PDV (`vinculo.de_para`). Mesmo produto com
  combinações diferentes nas lojas: vale a de menor `id_unidade` (matriz) e conta `conflitos`. Montar de novo não
  duplica e MANTÉM o nome dado (renomear é `PUT /pdv/perfis-tributarios/{id}`). Montar sobrescreve o vínculo do
  produto (o PDV manda). Nomes dos códigos vêm das tabelas fiscais do espelho (cfop, csosn, cst, icms, piscofins).
- Fica fora do perfil o que é POR PRODUTO: NCM, CEST (`produtos.cest` já existia), origem, % IBPT.
- Tela: menu PDV ▸ Perfis tributários (`pdv/perfis-tributarios.tsx`); no produto, campo Perfil tributário; planilha
  de produtos (larga) com Categoria do PDV e Perfil tributário.
- ⚠️ O envio ao PDV continua sem mandar imposto nenhum (`envio.py`). Quando for usar, o perfil é a fonte.
- `smoke_perfis_tributarios` 12/12.


## Preparo do envio ao PDV — criar produto sem ajuste lá (migração 227, 15/12/2026)
Pergunta do dono: *"quando habilitar para exportar para o pdv, todo este processo já está preparado para criar um
produto sem precisar ajustar nada no pdv?"* — não estava. Passos 1 a 4 feitos (o 5, gravação real de teste, espera
autorização).
- **Grupo pela Categoria do PDV** (224): `corpo_do_produto` manda `codGrupo` = código do grupo lá, sem depender da
  categoria daqui ter sido adotada. Sem Categoria do PDV, cai no caminho antigo (`codGrupoExterno`).
- **Impostos pelo perfil** (226): produto NOVO sem linha na tabela de preço → `enviar_preco` faz `POST
  /tabelapreco/save` com o preço + os campos do perfil (`perfil_da_linha`). ⚠️ Com linha existente continua só trocando
  o `valor` (os impostos de lá ficam). ⚠️ Rota/corpo do `save` NÃO testados contra a conta real — é o passo 5.
- **Padrões da casa** (`pdv_padroes`, linha única): permiteDesconto, incideAcrescimo, chamaQuantidade, pedePrecoVenda,
  chamaModificadores, autoAtendimento, baixaEstoque, tipoBaixaEstoque, localEstoque, origem. Sugestão = valor da maioria
  dos produtos ATIVOS no espelho. ⚠️ Só vão no CRIAR — num update apagariam o ajuste feito à mão lá. A exceção do
  produto (`produtos.pdv_caixa`, só os 6 do dia a dia) vai sempre. No CRIAR vai também `descrTabletQrCodeMesa`.
- **Setor ↔ impressora**: `setores.codigo_pdv` editável no menu PDV ▸ Preparo do envio, com sugestão pela impressora
  mais usada pelos produtos daquele setor que já estão no PDV.
- **Pronto para o PDV?** (`preparo.pronto`, card no produto quando ele vai ao PDV): Categoria do PDV, perfil completo
  (CFOP+CSOSN), NCM com 8 dígitos, impressora pelo setor, preço na loja, unidade aceita pelo PDV. A MESMA regra
  (`impedimento_para_criar`) trava o CRIAR na fila — sem isso o item nasceria lá pedindo ajuste.
- Rotas: `GET/PUT /pdv/padroes`, `GET /pdv/setores-impressoras`, `PUT /pdv/setores/{id}/impressora`,
  `GET /pdv/pronto/{id}`, `PUT /pdv/produtos/{id}/caixa`. `smoke_pdv_preparo` 22/22 (sem rede, transação desfeita).
- ⚠️ **228 (mesmo dia): a impressora do produto mora em `setores.impressora_pdv`, NÃO em `setores.codigo_pdv`.** O
  `codigo_pdv` (042) é o de-para do setor ENVIADO como impressora — único, e o envio escreve o nome do setor nela. Ao
  gravar no ar, 3 de 7 setores deram 500 (índice único: ADMINISTRATIVO/ALMOXARIFADO/CATERING saem todos em NENHUM) e
  CONFEITARIA → VITRINE faria o envio renomear a impressora VITRINE. A 228 cria a coluna (não única, nunca enviada) e
  move para ela o que a tela do 227 tinha gravado (só setor sem envio em `pdv_envios`). Leitura: `coalesce(impressora_pdv,
  codigo_pdv)`.

## Modificadores do PDV ↔ adicionais do produto (migração 229, 15/12/2026)
PDV: 1.746 linhas, 318 produtos, 9 grupos (observação "O": MODIFICA VITRINE/COZINHA, Geladeira/Cafeteria Observação,
PONTO CARNE; adicional "A" com preço: ADICIONAL CONFEITARIA/COZINHA, Cafeteria adicionais, ICED MATCHA SABOR). Nenhum
com `codProdutoTributado`. No PDV, máximo 0 = sem limite (aqui vira o número de opções).
- Colunas novas: `produto_adicionais_grupos.so_pdv` (o cliente NÃO vê — filtro em `cardapio_vivo._adicionais`, a única
  leitura pública), `observacao`, `codigo_pdv` (codGrupo); `produto_adicionais_opcoes.codigo_pdv` (codmodificador).
  ⚠️ `interno` (188) NÃO servia: ele põe todos os itens no pedido sozinho.
- `services/pdv/modificadores.py`: `comparar` (faltando/diferente/igual por produto, pelo de-para do código do PDV) e
  `importar(gravar)` — cria os grupos que faltam como `so_pdv`, e LIGA sem mudar o de mesmo nome já existente. O ligado
  que mudou lá NÃO é sobrescrito (aparece como diferente). Lê o espelho da loja do seletor.
- Tela: menu PDV ▸ Modificadores (`pdv/modificadores.tsx`), prévia + confirmação. No produto, "só no caixa do PDV".
- ⚠️ O envio ainda NÃO manda modificadores ao PDV (só o cadastro, a impressora e o preço).
- `smoke_pdv_modificadores` 21/21.
- **Passo 5 — teste real (1.3.146)**: `POST /pdv/teste-criacao` {id_produto, confirmo} (só admin.integracoes),
  `services/pdv/teste_envio.py`. NÃO depende do interruptor do envio (ligá-lo deixaria "Enviar tudo" à mão de todos).
  Cria UMA cópia do produto como "TESTE BOTANE - NAO VENDER", `status: false` desde o início, SEM `codRefExterna` e
  sem EAN (não reivindica o produto real), cria/completa a linha de preço com o perfil, relê e compara campo a campo.
  Nada grava no produto daqui; o resultado vai para a auditoria (`teste_criacao_pdv`). O SELECT do produto da fila
  virou `envio._SQL_PRODUTO` / `linha_do_produto`.
  ⚠️ **1ª rodada no ar (15/12, 1.3.146): o PDV RECUSOU o `produtos/save` e a frase sumiu** — a rota respondia 502
  e o App Platform troca o corpo de todo 502 da API pela página dele ("Error code: 502 … via_upstream", status
  504, em 0 s). Sem log (recusa é tratada), sem auditoria (gravava só no fim) e NADA criado (espelho seguiu com 729
  produtos). 1.3.147: recusa em qualquer etapa volta como RESULTADO (etapa, frase do PDV, corpo mandado, código se
  já criou) e vai para a auditoria com o erro; e 502 sai como 424 no sistema todo (`main._http_erro`).
  ⚠️ **2ª rodada (16/12, 1.3.147): "O código de venda já está sendo utilizado no produto TESTE"** — o `codigoVenda`
  (o que se digita no caixa) é ÚNICO e sequencial na conta (0 a 728 em 729, inativos inclusive) e o corpo não o
  mandava: o PDV assume 0, que é do item TESTE antigo. Valeria para TODO produto criado pelo envio. 1.3.148:
  `envio.proximo_codigo_venda(cliente)` lê o maior do PDV na hora e guarda no cliente durante o lote; o CRIAR
  (e o teste) leva `codigoVenda`. Nada criado nas duas rodadas.
  ✅ **3ª rodada (16/12, 1.3.148): CRIADO** — item de teste **11466119** (codigoVenda 729), INATIVO, na Matriz
  (filial 30638), copiado do AFOGADO. O PDV **NÃO cria linha de preço sozinho**: `tabelapreco/save` criou com
  R$ 29 + perfil Padrão Simples (CFOP 5102, CSOSN 102, CST 00, ICMS 5, PIS/COFINS 99, serviço 101, reforma).
  Releitura: **0 campos diferentes** (produto e preço). O corpo do envio cria produto sem ajuste lá. Falta: o
  envio ainda não manda modificadores; ligar o envio de verdade é decisão do dono.

## A aba PDV do produto e o grupo tributário (1.3.151, 16/12/2026, sem migração)

🔑 Pedido do dono: aba PDV no produto com o que é do PDV, campos travados quando não se exporta, e investigar o
Grupo Tributário ("segundo a contabilidade é o principal para a venda correta"). Investigação em
`docs/pdv-campos-analise.md` § Grupo tributário: 4 grupos no admin, a API NÃO tem o grupo, item criado pela API
nasce com grupo "Nenhum".
- Perfis RENOMEADOS no ar (16/12) com os nomes dos grupos do PDV — Padrão Simples → TRIBUTADO INTEG, Substituição
  tributária → ST E MONOFASICO, ST outras saídas → 5405 BEBIDAS, Monofásico → MONOFASICO (amostras batem 1:1).
  Na tela, "Perfil tributário" virou **Grupo tributário** (menu PDV ▸ Grupos tributários; a tabela continua
  `perfis_tributarios`).
- Aba **PDV** (só produto que vai ao PDV: `integrado_pdv` ou `codigo_pdv`): Categoria do PDV, Grupo tributário,
  NCM/CEST (saem da Principal NESSES produtos — insumo continua com NCM na Principal), o quadro **No PDV**
  (`GET /pdv/produtos/{id}/no-pdv`, `services/pdv/aba_produto.py`, do ESPELHO: código de venda, grupo, impressora,
  NCM/CEST e, por loja, valor, pausado, impostos e o grupo cujos impostos batem) e o Pronto para o PDV?.
- 🔒 **Trava**: com o envio desligado NA LOJA do seletor, `aba_produto.travar` recusa (409) mudar Categoria do PDV,
  Grupo, NCM ou CEST de produto que vai ao PDV, no `PUT /produtos/{id}` (tela, conector) — valor igual passa, a tela
  manda o formulário inteiro; `travar_caixa` faz o mesmo no comportamento do caixa. Quem sincroniza DO PDV (Montar,
  Preencher NCM/CEST) não passa pela trava: é o PDV escrevendo.
- Cobertura: `smoke_pdv_preparo.py` §8 (36).

## Vendas sem baixa só depois do primeiro movimento do produto (16/12/2026, 1.3.159, sem migração)

🔑 Varredura: pão de queijo, croissant, brezel e outros 18 produzidos passaram a controlar estoque por volta de
15/12, e a prévia de "vendas sem baixa" (Matriz) dava 3.119 unidades vendidas desde agosto como "nunca baixadas" —
o botão tiraria 526 pães de queijo de uma vez (saldo −624). Agora prévia e botão (`routers/vendas.py`,
`_DEPOIS_DO_PRIMEIRO_MOVIMENTO`) só contam a venda com `data >=` o primeiro movimento do produto NAQUELA loja:
antes disso não havia estoque no sistema para sair. ⚠️ Troca aceita: o produto que vendeu antes da primeira compra
também fica de fora. Suíte: `smoke_vendas_sem_baixa_inicio.py` (transação desfeita, rota pelo TestClient) 7/7.

## Análise por produto (1.4.02, 16/12/2026, pedido do dono)

Dono: "uma tela onde podemos consultar um totalizador de vendas por produto, quanto ele representa no período, uma
análise entre períodos do ano, meses, semana — uma análise gerencial da venda completa de produto a produto". O
Painel já dava o produto NUM período e comparava só o TOTAL com o anterior.

- Tela `Vendas ▸ Análise por produto` (`web/app/(app)/vendas/analise-produtos/`), chaves do Painel
  (`cmv.painel`/`cmv.relatorios`), Ver loja/rede, tudo na URL. Serviço `api/services/analise_produtos.py`, rotas
  `GET /vendas/analise-produtos/{comparar,grade,produto}` (antes de `/{id_venda}`).
- **Comparar**: cada produto em A e B — qtd, faturado, participação, posição (e quanto andou), variação, situação
  (novo/parou/subiu/caiu). B: "anterior" respeita o formato (mês inteiro → mês inteiro anterior; ano → ano anterior;
  mês em andamento 1–14/12 → 1–14/11; resto → mesmo nº de dias antes), "ano" (mesmas datas −1 ano, 29/02 → 28/02) ou
  "livre".
- **Curva ABC** sobre A: o acumulado ANTES do produto abaixo de 80% → A (o que cruza a linha ainda é A), abaixo de 95%
  → B, resto C. Aba própria com os três cartões filtrando a mesma tabela.
- **Grade** produto × últimos N meses/semanas (semana de segunda). O período em andamento aparece com * e fica FORA da
  média e da tendência (3 últimos completos × 3 anteriores).
  ⚠️ (1.4.03) Média e tendência só com os períodos INTEIROS desde a primeira venda da loja: o histórico no ar começa
  em 20/08/2026, e set–nov contra jun–ago (vazios) dava +590% em quase todo produto. Com menos de seis, sem tendência.
- **Evolução** (janela ao clicar no produto): 12 meses × os mesmos do ano anterior, últimas 13 semanas, participação
  nos 12 meses.
- ⚠️ As regras do Painel: faturado por produto é o BRUTO dos itens (o desconto é do cupom); o cabeçalho traz também
  a receita líquida pela conta do Painel (`painel_vendas._totais`). Cancelado e consumo interno fora; sem vínculo
  agrupa pelo código do PDV.
- Relatório `vendas-produtos` (filtro novo `comparar_com`, também na rota de exportações): a comparação + a grade de
  12 meses atrás.
- Suíte: `api/tests/smoke_analise_produtos.py` (loja e vendas inventadas, transação desfeita).
