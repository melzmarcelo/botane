# CMV

> O painel do CMV: apuração, grupos, fechamento e memória de cálculo.
> Leia antes de mexer neste módulo.

## O que já existe

- 🔑 **Os avisos que mudam o número viraram UM bloco recolhível** (`#cmv-avisos`, 1.1.151,
  auditoria de 29/10/2026): período incompleto, teórico não confiável e grupo fora do CMV eram
  três faixas antes dos ladrilhos, e o CMV ia para a segunda dobra. Agora uma linha diz QUAIS
  são ("3 coisas mudam este número: …") e abre para o detalhe. ⚠️ Continua ACIMA dos números
  (decisão de 16/09: a confiança vem antes). O vermelho do CMV negativo fica fora, sempre aberto.
- 🔑 **Sem meta de food cost, o Início pede a meta** ("sem meta: defina na loja", 1.1.151): no
  ar ela estava vazia, e a régua sem marca não dizia se o número era bom.
- 🔑 **"Fechamentos"** (era "Períodos fechados" e listava reabertos): reaberto vem apagado, e
  food cost de período com CMV negativo é "—" ali também.
- 🔑 **`/cmv?periodo=AAAA-MM-DD`** abre aquele período (o início). É para onde aponta o alerta
  `cmv.mes_aberto`, que sobe de "quando puder" para ATENÇÃO a partir do 2º dia depois do fim
  do período (no ar a semana de 19–25/10 seguia aberta na quarta seguinte).

- 🔑 **CMV negativo é conta que não fecha, e a tela diz isso** (29/10/2026, auditoria: a semana
  de 26/10 no ar deu CMV real de −R$ 5.599 e food cost de −45%, mostrados como número comum).
  Negativo quer dizer estoque final maior que inicial + compras: entrou mercadoria que não passou
  por compra (nota não lançada, contagem a mais, ajuste de entrada, inicial faltando). O painel
  ganha um aviso de erro com o link para a Memória de cálculo, o CMV real fica em vermelho e o
  food cost vira "—"; no Início, a coluna do food cost diz "—" e some a régua (o CMV negativo
  ali já era vermelho com legenda). ⚠️ O número do servidor não mudou: é só a leitura.

- 🔑 **O painel da EMPRESA morria em 500 em todo período sem venda** (06/10/2026, bateria de
  duas lojas). `_apurar_escopo` devolvia `cobertura_ficha_pct = None` quando a receita somada
  era zero; `motor.apurar`, para uma loja só, devolve 0 — e o modelo de resposta exige número.
  Acontecia no primeiro minuto de cada dia e de cada semana, e sempre que se abria uma loja
  nova. ⚠️ **Passou despercebido porque só aparece com MAIS de uma loja ativa**, e a base de
  trabalho tem uma. ⚠️ Na suíte, a apuração que falhava virava `{}` calado e as diferenças
  fechavam por acaso: uma leitura que não responde tem de ser falha, não dicionário vazio.

- **Movimentação do estoque por produto** (`cmv.movimentacao_por_produto`, migração 018,
  21/08/2026): estoque inicial, entradas, saídas e estoque final de cada produto — a conta que
  EXPLICA o CMV, que é uma linha só. Aba em `/cmv` e planilha em `/exportar/movimentacao.csv`.
  ⚠️ O saldo inicial e o final saem da **fotografia do razão** (`saldo_apos` ×
  `custo_medio_apos`), não de somar entradas menos saídas: a quantidade daria igual e o
  **valor** não, porque o médio muda a cada entrada. ⚠️ Entradas e saídas aqui são **todas**
  (produção, transferência e ajuste inclusive) — a soma que vira CMV continua sendo só a de
  compras; são perguntas diferentes.

- 🔑 **A conferência ANTES de fechar o período** (`services/cmv_conferencia.py`,
  `GET /cmv/fechamentos/conferencia`, `cmv/conferencia.tsx`, 05/10/2026). Fechar congelava o que
  estivesse lá: no ar, setembro tinha R$ 235 mil de receita e CMV real de R$ 3 mil, com 94 notas
  conciliadas sem lançar, saldo negativo e 797 saídas com custo provisório — e nada no caminho de
  quem clicava em "Fechar" dizia isso.
  🔑 **AVISA, não impede.** Fechar com pendência é decisão de quem fecha (a nota do dia 30 chega
  no dia 5, o contador não espera); travar empurraria a casa a não fechar nunca, e sem fechamento
  nada impede lançar para trás. O botão vira **"Fechar assim mesmo"**, e a auditoria do
  fechamento grava com que pendências ele foi feito (`depois.pendencias`).
  ⚠️ **Do PERÍODO e da LOJA, não "de agora"**: o alerta do início conta os últimos 30 dias; aqui
  a pergunta é o que distorce ESTE recorte. A exceção é o saldo negativo, que só existe como
  estado de hoje — e o título diz "hoje".
  ⚠️ **O período sai da MESMA pergunta do fechamento** (`periodos.periodo_do_dia`): conferir um
  recorte e fechar outro seria pior que não conferir.
  ⚠️ **Dois pesos**: `distorce` (muda o CMV: nota não lançada, custo provisório, saldo negativo,
  venda sem vínculo, estoque inicial ou CMV negativos, movimentação que não fecha) e `atencao`
  (inventário aberto, cobertura de ficha abaixo de 50%).
  ⚠️ **Cada ponto é uma LINHA que abre o detalhe**: a janela de confirmar tem os botões no fim
  do corpo, e a lista aberta os empurrava para baixo da dobra.
  ⚠️ A tolerância da identidade é de 2 centavos POR PRODUTO: um centavo é arredondamento do
  custo médio, e alarme que sempre toca ninguém escuta.
  Cobertura: `tests/smoke_cmv_conferencia.py` (17 checagens, por DELTA — a base local tem
  pendência de verdade).

- 🔑 **O lado REAL também diz quando não tem base** (`GET /cmv/conferencia`, faixa no painel,
  05/10/2026). O painel já avisava que o TEÓRICO é fraco com pouca ficha; do real ele calava —
  e no ar um mês de R$ 235 mil de receita mostrava food cost de 1,38%, porque 94 notas do
  período não tinham sido lançadas. É a MESMA lista da janela de fechar (`cmv_conferencia`), no
  recorte que a tela mostra, só com os pontos de peso `distorce`, e ANTES dos ladrilhos.
  ⚠️ **Permissão do PAINEL** (`cmv.painel`), não a de fechar: quem lê o número precisa saber o
  que falta nele, mesmo sem poder congelá-lo. ⚠️ Só no escopo da loja e em período ABERTO — a
  conferência é por loja, e o fechado já foi decidido.
  ⚠️ **A busca é à parte e não trava a tela**: aviso fora do ar não pode esconder o número.
  ⚠️ **Na tela inicial, CMV NEGATIVO vai em vermelho com a legenda dizendo o que é** — estoque
  que cresceu sem compra lançada não é economia, e sem a legenda ele parecia boa notícia.
  ⚠️ **O alerta do período aberto falava "Mês de 09/2026"** para uma casa que fecha por
  SEMANA, e procurava um fechamento mensal que ela nunca faria. Agora pergunta a `periodos`
  qual é o período anterior, e considera fechado qualquer fechamento que o CUBRA.

- **`services/relatorios.py`** (19/08/2026): os dois relatórios do dono. `cmv_por_grupo`
  quebra a MESMA conta do CMV por setor ou categoria — **não é rateio**, e a soma dos grupos
  fecha com o CMV do período (o teste confere isso). Produto sem grupo aparece como "Sem
  setor" em vez de sumir na junção. `evolucao_de_preco` ordena pelo **impacto em reais**, não
  pelo percentual: 8% num item semanal dói mais que 60% num trimestral. Base é o **custo de
  aquisição** (frete dentro), não o valor de tabela.

- **O fechamento tem três ritmos** (`services/periodos.py`, migração 028, 25/08/2026):
  `MENSAL` (o padrão e o de sempre), `SEMANAL` (escolhendo o dia em que a semana fecha) e
  `DIARIO`. A casa que viu a apresentação fecha o CMV toda **semana** — mês é o ritmo do
  contador, e uma variância que só aparece no dia 30 chega tarde para virar decisão. Escolhe-se
  em `parametros.ciclo_fechamento` + `fechamento_dia_semana` (ISO: 1 = segunda, 7 = domingo).
  ⚠️ **A pergunta "que período é este dia?" é feita num lugar só.** O mês estava escrito por
  dentro de quatro: o fechamento, o painel de CMV, a tela inicial e a frase com que o razão
  recusa lançamento. Trocar o ritmo em um deles faria o sistema discordar de si mesmo.
  ⚠️ **`dia_fechamento_cmv` era campo MORTO** — estava na tela de Lojas e ninguém lia. Virou o
  dia em que o mês do CMV COMEÇA: 1 dá o mês do calendário (idêntico ao de antes), 26 dá o
  ciclo 26/07–25/08 de quem fecha junto com o fornecedor. Limitado a 28: dia 30 não existe em
  fevereiro, e período de tamanho variável não compara com o anterior.
  ⚠️ **Período que ainda não terminou não fecha.** A conferência antiga (`competencia > mês
  corrente`) deixava fechar o mês CORRENTE: no dia 25, congelar agosto travava os seis dias que
  ainda iam acontecer. O corte é `fim > hoje`, e não `>=`, porque o dia do fechamento pertence
  ao período que ele encerra — recusar o último dia deixaria a casa sempre um período atrasada.
  ⚠️ **Períodos fechados não se sobrepõem** (409 nomeando o outro): quem fechava por mês e passa
  a fechar por semana teria dois congelados dizendo coisas diferentes sobre os mesmos dias.
  ⚠️ `cmv_fechamentos.ciclo` entra na unicidade (`ux_fechamento_ciclo`) — sem ele a semana que
  começa no dia 1 colidiria com o mês que começa no dia 1, e o `ON CONFLICT` sobrescreveria um
  com o outro em silêncio.
  ⚠️ **O nome do período vem do SERVIDOR** (`periodos.rotulo`), nunca remontado no front: só a
  coluna `ciclo` sabe se "01/08" é o mês de agosto ou a semana que começou nele. E o nome curto
  ("agosto de 2026") só vale para o período INTEIRO — um recorte que para no dia 25 mostra as
  duas pontas, senão manda-se ao contador um pedaço achando que é o mês.
  ⚠️ A tela de Lojas mostra a prévia do calendário **pedindo ao servidor**
  (`GET /unidades/{id}/parametros/previa-fechamento`), com os valores do formulário e sem
  salvar: semana que fecha na quarta, mês que começa no 26 e dia corrido são três aritméticas,
  e uma segunda implementação em TypeScript divergiria no primeiro caso de borda — aparecendo
  como fechamento no período errado, que só se desfaz reabrindo.

- **A casa monta os próprios grupos do CMV, por TIPO de produto**
  (`services/cmv_grupos.py`, migração 029, 26/08/2026). O painel já mostrava Perdas, Consumo
  interno e Ajustes de inventário como linhas que EXPLICAM o número; faltava a pergunta que o
  dono faz olhando a nota do mês: **quanto disto não é comida?** Detergente, sacola e marmita
  entram no custo pela mesma porta dos insumos e somem no total. Tipo novo:
  **`MATERIAL_LIMPEZA`**. O grupo de exemplo ("Material de limpeza e embalagem" = EMBALAGEM +
  MATERIAL_LIMPEZA) nasce na migração — funcionalidade que não aparece é funcionalidade que
  ninguém procura —, e é editável e apagável como qualquer outro.
  ⚠️ **Um tipo só entra em UM grupo, e quem garante é o BANCO**: `tipo` é a chave primária de
  `cmv_grupo_tipos`. Conferir só na aplicação deixaria duas telas gravarem ao mesmo tempo — e o
  mesmo custo apareceria em dois grupos, com a soma dos grupos deixando de fechar com o CMV, que
  é justamente a propriedade que dá sentido ao corte (a suíte cobra a identidade).
  ⚠️ **O vínculo é com o TIPO, nunca com o produto.** Mudar a configuração reclassifica o
  passado inteiro sem tocar em cadastro nenhum; gravar o grupo no produto exigiria varrer o
  cadastro a cada mudança e deixaria para trás justamente os produtos antigos, que são os que
  têm histórico.
  ⚠️ **O grupo escolhe se entra no CMV real** (`considerar_no_cmv`, migração 032). Marcado, a
  linha EXPLICA o CMV — como Perdas: o custo já está no total e a linha diz quanto do total é
  aquilo. Desmarcado, o custo **sai da conta**, e é isso que separa comida de detergente no food
  cost, que é o percentual que vira decisão de cardápio.
  ⚠️ **Sair é sair das TRÊS pontas** — estoque inicial, compras e estoque final. Tirar só as
  compras deixaria o estoque de limpeza do começo e do fim na conta, e a diferença entre os dois
  viraria custo de comida do mesmo jeito, com sinal imprevisível. Saindo das três, a
  contribuição do grupo se anula por completo: a suíte cobra que o CMV caia **exatamente** o que
  o grupo valia, e que remarcar devolva o número.
  ⚠️ **O dinheiro NÃO some da tela**: o grupo continua no painel, dito "FORA do CMV real", e um
  aviso acima da conta nomeia o que ficou de fora. Gasto que desaparece da vista é gasto que
  ninguém controla — e quem compara com o mês passado precisa saber que a régua mudou.
  ⚠️ `tipos_fora_do_cmv` viaja na apuração e é uma **lista**: o router converte os valores para
  `float`, e `float(list)` derrubava a apuração inteira com 500. Campo novo que não seja número
  precisa entrar na exceção de `_float`.
  ⚠️ **Grupo configurado aparece no painel mesmo valendo zero**, ao contrário do relatório por
  grupo (que lista o que pesou): ali "não apareceu" é indistinguível de "não salvou". E na ordem
  que a casa definiu, não na do valor — linha que troca de lugar entre um período e outro é
  linha que ninguém acha.
  ⚠️ A conta é a MESMA de `relatorios.cmv_por_grupo` (`agrupar="grupo"`), não uma soma escrita à
  parte: painel e relatório mostram o número lado a lado. Configura-se em **Tabelas de apoio ▸
  Grupos do CMV**, sob a chave `cmv.grupos` — ver o painel e remontar a apuração da casa são
  coisas diferentes, e o Contador tem a primeira.

- **`services/cmv.py`**: `CMV real = estoque inicial + compras − estoque final`. O valor do
  estoque numa data sai do próprio razão (último movimento antes do corte já traz
  `saldo_apos` × `custo_medio_apos`) — não se recalcula série nenhuma.
  ⚠️ **Data de HOJE responde pelo `estoque_saldos`, não pelo razão.** Os dois dão o mesmo
  número (o saldo é a fotografia corrente, e o razão não aceita movimento no futuro), mas o
  caminho é outro: uma linha por produto e local contra um `DISTINCT ON` sobre tudo o que já
  aconteceu. Com 400.000 movimentos, **837 ms viraram zero** — e é o caso mais comum, porque
  todo mês aberto termina hoje. O atalho está em DOIS lugares (`valor_do_estoque` e a CTE
  `final` de `movimentacao_por_produto`) e `smoke_cmv` cobra que continuem concordando.
  Para data passada vale o índice `ix_mov_fotografia` (migração 027): apuração do mês de
  ~1.700 ms para **625 ms**, movimentação do mês aberto de 1.262 ms para **642 ms**.

- 🔑 **A MEMÓRIA DE CÁLCULO** (`services/memoria_calculo.py`, três relatórios novos,
  02/09/2026, pedido da contabilidade numa reunião). O sistema já dizia o **resultado** (a
  apuração, dez linhas) e já provava a **identidade** (a movimentação por produto, onde
  `inicial + entradas − saídas = final` fecha na própria planilha). Faltava o passo do meio:
  **os documentos que compõem cada linha**. Perguntado *"estes R$ X de compras, de quais notas
  são?"*, não havia resposta — era abrir Compras, filtrar o período e somar à mão.
  🔑 **E somar as notas à mão dá OUTRO número, de propósito** — este é o ponto que faria a
  reunião seguinte terminar mal. A linha "Compras" **não** é a soma dos totais das notas: ela
  soma os MOVIMENTOS de entrada (com frete, IPI e ST já rateados por item), **tira** os grupos
  fora do CMV e **soma** a remessa recebida de outra loja. O contador que soma as notas encontra
  diferença, e ela parece erro. O **Quadro 4** é a conciliação que leva de uma à outra em linhas
  nomeadas, terminando exatamente no número da apuração.
  **Os três relatórios**, todos pela janela de exportação (CSV e PDF, timbre e rodapé de graça):
  * **`memoria-cmv`** (botão em `/cmv`, ao lado do arquivo do contador) — a apuração com quatro
    quadros anexos: estoque inicial item a item, compras por documento, estoque final item a
    item, e a conciliação.
  * **`inventario-valorizado`** (botão em `/estoque`) — o estoque NUMA DATA, com o método de
    custeio declarado no cabeçalho. É o documento do balanço.
  * **`memoria-produto`** (botão em `/produtos/[id]`, com o produto já semeado) — um insumo
    movimento a movimento, com a **conta escrita na linha**:
    `(saldo × médio + entrada × custo) ÷ novo saldo`. É a resposta para *"como você chegou nesse
    custo unitário?"*: sem a conta, o número aparece pronto e não se confere.
  ⚠️ **Nada aqui recalcula.** Toda ponta sai de `cmv.valor_do_estoque` e dos mesmos tipos de
  movimento da apuração — `estoque_em` espelha até o ATALHO de hoje (`estoque_saldos` para hoje,
  fotografia do razão para data passada). Uma segunda implementação divergiria no primeiro caso
  de borda, e o sintoma seria a memória discordando do número que ela existe para explicar: pior
  que memória nenhuma. **`smoke_memoria` cobra que cada quadro FECHE com a linha.**
  ⚠️ **Cada quadro traz DOIS totais: o da coluna e o da apuração.** O do quadro soma as linhas
  ARREDONDADAS (é ele que fecha com a coluna que alguém confere à mão); o da apuração é o
  AUTORIZADO. Em 158 linhas os dois deram 2 centavos de diferença — e esconder um deles seria
  pior: ou a coluna não soma, ou não bate com o painel. Vendo os dois, a diferença tem nome.
  ⚠️ **O custo unitário NÃO vai a centavos**, ao contrário do valor: ele é um PREÇO (R$ por KG),
  e arredondá-lo faria `quantidade × custo` deixar de reproduzir o valor da linha — que é
  justamente a conta que o contador refaz.
  ⚠️ **O inventário do balanço NÃO tira os tipos fora do CMV.** Aquele filtro é da conta do
  custo da comida; o balanço é o que a casa POSSUI, e detergente em estoque é patrimônio igual.
  ⚠️ **Uma DATA, não um período** — filtro novo (`tipo: "data"`) no catálogo e na janela. A
  pergunta "quanto valia o estoque em 31/12" tem uma resposta só, e duas pontas fariam escolher
  um intervalo para ela.
  ⚠️ **A chave é `inventario-valorizado`, não `inventario`**: já existe `/exportar/inventario/{id}`,
  a folha de CONTAGEM. Dois endereços parecidos para documentos diferentes é a divergência que
  só aparece no dia em que alguém baixa o errado e manda ao contador.
  ⚠️ **O sinal vai no VALOR, não no rótulo.** A conciliação dizia "(−) o que não vira mercadoria"
  e somava um número positivo: a conta andava para o lado contrário do texto. Aquela diferença
  vai para os dois lados — item ignorado tira, acessória rateada põe — e só o número sabe qual.
  ⚠️ **O documento diz se o período está FECHADO.** Aberto, o número ainda pode mudar depois de
  o arquivo sair da casa — e este é o que se assina embaixo.
  ⚠️ Sem escolher o produto, a memória por produto sai com uma frase mandando escolher, e não
  vazia: vazio se lê como "não houve movimento", que é outra coisa.

- **O painel virou SETE ABAS, e a primeira é a conta** (16/09/2026, protótipo aprovado pelo
  dono: *"alterar para aparecer em Abas as informações, que elas apareçam de forma clara e
  real, podendo ter a opção de ser pela empresa, por loja, por local de estoque, setor,
  categoria, produto"*). `A conta` · `Quebra por <eixo>` · `Curva ABC` · `Margem por prato` ·
  `Movimentação` · `O que subiu de preço` · `Memória de cálculo`. Eram quatro listas empilhadas
  sob os ladrilhos.
  - **`cascata.tsx`** desenha `inicial + compras − final = CMV` em SVG à mão, sem biblioteca —
    cinco retângulos e dez rótulos. ⚠️ **É a MESMA conta da apuração, nada é recalculado ali**:
    um desenho que somasse por conta própria seria a segunda versão da regra e divergiria na
    primeira correção. A escala é `max(inicial + compras, receita, cmv)`, senão a barra da
    receita estoura o quadro. O `aria-label` é a conta em palavras — e é por ele que a bateria
    prova que o desenho não está vazio.
  - **`quebra.tsx`** é o antigo "Onde o custo pesa" com **seis eixos** (`loja`, `local`,
    `setor`, `categoria`, `grupo`, `produto`) em vez de dois, comandado pelo **"Ver por" do
    alto da tela** — eixo é decisão de RECORTE, da mesma família do período e do escopo, e
    dentro da aba ficava escondido. O rodapé escreve que **a soma das linhas fecha com o CMV do
    período**: é essa propriedade que separa o corte de um rateio, e é a primeira coisa que
    alguém confere ao desconfiar do número. ⚠️ O eixo `produto` traz mais de mil linhas nesta
    base — cresce em blocos de 60, sem paginar: quem investiga lê de cima para baixo e trocar
    de página perde o fio.
  - **`memoria.tsx`** traz para a TELA o documento que só existia em PDF. ⚠️ **O quadro 4 vem
    PRIMEIRO, ao contrário do papel**: no PDF a ordem é a da conta, na tela é a da dúvida — e a
    dúvida é sempre *"por que a soma das notas não é a linha Compras?"*. ⚠️ **O corte é das
    LISTAS, nunca dos totais**: o rodapé soma a tabela inteira e a tela diz quanto está
    mostrando, porque lista cortada em silêncio se lê como lista completa.

- **O cabeçalho é "Painel de CMV", e nele só mora o RECORTE** (16/09/2026, em duas voltas do
  dono: *"o nome no cabeçalho pode ser Painel de CMV"*, *"os filtros e botão do cabeçalho estão
  misturados, podendo haver confusão"* e, depois, *"retirar o baixar e o imprimir tela do
  cabeçalho"*). O título passou a ser o mesmo nome do item de menu. Os cinco controles viviam
  na mesma fileira, com a mesma altura e o mesmo espaçamento: o seletor de escopo encostava no
  botão de baixar e nada dizia que um muda o que a tela MOSTRA e o outro TIRA a tela de dentro
  do sistema. A primeira volta separou os grupos com um traço; a segunda tirou os botões dali.
  Sobram Período, Escopo e Ver por.
  ⚠️ **"Imprimir a tela" saiu, o recurso não**: `Ctrl+P` continua imprimindo o painel com os
  cartões e os gráficos, e as regras de `@media print` continuam em `globals.css`. O que sumiu
  foi o botão que duplicava o atalho do navegador ao lado de um "Baixar" que faz outra coisa.

- 🔑 **UM botão de baixar, e ele leva a CONTA mais a ABA** (16/09/2026, pedido do dono:
  *"alterar o baixar esta tabela para um botão de baixar… este deve baixar os números do CMV,
  abaixo do cabeçalho, e os dados da aba posicionada"*). Eram **cinco**: um no cabeçalho, um
  por aba como link discreto (`baixar esta tabela`) e mais um dentro da memória — cada um
  dando um arquivo diferente, e nenhum com a conta do CMV junto. Quem baixava a curva ABC
  recebia a curva ABC solta, sem o número que ela explica.
  ⚠️ **O relatório é sempre `cmv`; o que muda é o filtro `aba`.** Um relatório por aba seria a
  mesma conta escrita sete vezes, e bastaria corrigir uma para as outras mentirem. O anexo sai
  de `_anexo_da_aba`, que reusa `_abc`, `_movimentacao`, `_precos` e `_memoria_cmv` pela
  `Saida` deles (`_como_anexo`) — as abas do painel JÁ são relatórios deste catálogo.
  ⚠️ **A aba vai com o EIXO junto** (`quebra-setor`, `quebra-produto`…): "quebra" sem dizer por
  quê não identifica quadro nenhum, e o arquivo sairia num eixo que ninguém escolheu. Por isso
  os seis eixos são opções próprias em `ABAS_DO_PAINEL`, e não um segundo filtro.
  ⚠️ **"A conta" não leva anexo, e é escolha**: ela É a composição, e repeti-la atrás dobraria
  a mesma tabela.
  ⚠️ **Sem `aba`, o arquivo continua sendo o do contador** (a margem por prato), e aba
  desconhecida cai nesse padrão em vez de dar 422: quem baixa pela URL ou pelo catálogo, fora
  do painel, recebe o que sempre recebeu.
  ⚠️ **O botão de dentro da memória saiu junto.** Dois botões na mesma tela dando arquivos
  diferentes com o mesmo nome é a divergência que ninguém percebe até comparar os dois. O
  relatório `memoria-cmv` continua no catálogo, para quem o baixa de fora.

- 🔑 **O período é SÓ o ciclo do CMV: as datas soltas saíram** (16/09/2026, pedido do dono:
  *"colocar como filtro de período somente os períodos do CMV, não os de data inicial e
  final"*). ⚠️ **Data digitada à mão é onde o engano entra**: "17/08 a 23/08" com um dia a mais
  e a apuração deixa de bater com o fechamento — e ninguém percebe, porque o número continua
  saindo. O ciclo da loja (mensal, semanal ou diário) é o único recorte em que a conta fecha
  com o que foi fechado.
  ⚠️ **O seletor casa pelo INÍCIO, nunca pelo par início+fim.** O período corrente é truncado
  em `hoje()`, então o `fim` do estado não é o `fim` do período: casando pelos dois, o corrente
  NUNCA aparecia escolhido e a tela abria dizendo "outro recorte" sobre o período que estava
  mostrando. A opção vaga saiu junto — sem datas soltas ela não leva a lugar nenhum.

- **A barra de recorte tem QUANDO, ONDE e só então o que fazer** (16/09/2026): período →
  escopo → ver por → baixar/imprimir. Os botões vinham primeiro, e a pessoa escolhia o
  que baixar antes de escolher o que estava olhando.
  🔑 **`escopo=loja|empresa`** (`_lojas_do_escopo`, `_apurar_escopo` em `routers/cmv.py`): a
  apuração é por LOJA e está certo — quem opera opera numa de cada vez —, mas quem responde
  pelas duas tinha de trocar de loja no seletor e somar de cabeça. ⚠️ **Empresa é o que o
  USUÁRIO enxerga**: amplia até o limite da permissão, nunca além dele, e numa casa de uma loja
  só devolve exatamente a mesma conta. ⚠️ **Percentual não se soma nem se tira média**: food
  cost e cobertura são REFEITOS dos totais no fim, e é por isso que `receita_com_custo` existe
  como número em reais — juntar duas lojas exige o numerador.

- **A confiança do número vem ANTES do número** (16/09/2026). Com 29% de cobertura de ficha, a
  variância de 236% desta base não é notícia sobre a cozinha — é sobre o cadastro: o teórico
  compara a fatia que tem ficha contra o CMV inteiro. A faixa fica ACIMA dos ladrilhos, não
  abaixo: quem lê o número já leu.
  ⚠️ **A variância perdeu o ladrilho e virou a legenda do CMV teórico.** Sozinha ela competia
  de igual para igual com o CMV real, e ela não é um número: é a RELAÇÃO entre dois. O ladrilho
  vago virou **Receita**, que faltava. ⚠️ O aviso de variância alta só aparece quando o teórico
  MERECE confiança (`!pobreDeFicha`): com meia cozinha sem ficha, dizer "saiu 15 mil a mais" é
  acusar o estoque de um buraco que está no cadastro.


## Armadilhas já pagas

- 🔑 **A cobertura de ficha passava de 100%: numerador bruto contra denominador líquido.**
  `receita` é LÍQUIDA — a soma dos itens menos o desconto do cupom, e isso é antigo e está
  certo (receita é o denominador do food cost; inflada, ela faz o food cost parecer melhor do
  que é). `receita_com_custo`, nova em 16/09/2026, saía da soma **bruta** dos itens com ficha.
  Numa casa com cobertura alta a tela dizia que a receita com ficha era MAIOR que a receita
  inteira — `smoke_relatorios` pegou em R$ 2.102,00 contra R$ 2.079,50.
  ⚠️ **O desconto é do CUPOM, não do item** — não há onde lê-lo por linha. O rateio
  proporcional ao valor é o único que fecha: a parte com ficha nunca passa do total do cupom,
  logo a soma nunca passa da receita. Jogar o desconto inteiro no numerador puniria a ficha por
  um abatimento que é do cupom todo; ignorá-lo é o que estava errado.
  ⚠️ A checagem antiga (`receita_com_custo <= receita`) só pegou porque a base tinha desconto.
  Agora há uma segunda, direta sobre o efeito: **a cobertura nunca passa de 100%**.

- 🔑 **Apuração e movimentação NÃO respondem a mesma pergunta, e a diferença dormiu até o
  primeiro grupo fora do CMV existir na base.** `cmv.apuracao` desconta do estoque final os
  tipos com `considerar_no_cmv = false`; `cmv.movimentacao_por_produto` **não recebe esse
  filtro** — é relatório de ESTOQUE e mostra tudo, porque taça guardada é estoque mesmo não
  sendo custo de comida. A checagem do `smoke_cmv` comparava os dois crus e passou anos verde:
  a base local não tinha nenhum grupo fora do CMV (a semente da 029 sumiu numa limpeza com
  `--tabelas-de-apoio`, e migração não reexecuta). Assim que a 037 semeou o de utensílios, a
  identidade abriu **exatamente o valor das taças** — e parecia erro de razão.
  ⚠️ **A segunda checagem, a de ONTEM, passava por sorte**: o estoque do dia anterior ainda não
  tinha utensílio. Quebraria sozinha no dia seguinte, longe de qualquer commit — que é o pior
  tipo de teste frágil. As duas agora tiram a parcela fora do CMV dos dois lados.
  ⚠️ **A movimentação não devolve `tipo`** (só `categoria` e `setor`), então o teste casa por
  `id_produto` contra `/produtos?tipo=`. Pôr `tipo` no relatório seria melhor, mas a cópia
  congelada (`cmv_movimentacao`, migração 018) também não tem a coluna: mês fechado ficaria
  sem ela. É migração própria, não efeito colateral de outra coisa.

- 🔑 **A QUEBRA do CMV também separa o que está fora do CMV real** (1.1.144, 27/10/2026).
  `relatorios.cmv_por_grupo` não recebia `tipos_fora_do_cmv` — o mesmo descompasso da
  movimentação acima, só que aqui a quebra PROMETE fechar com o CMV real. Enquanto o utensílio
  ou o patrimônio ficava parado no estoque a parte dele dava zero e as somas fechavam por
  coincidência; a bateria da 1.1.143 abriu a diferença quando a suíte do patrimônio zerou o
  saldo de uma batedeira (um acerto = saída dentro do período). Na casa, o mesmo aconteceria no
  primeiro utensílio baixado como perda.
  - Cada linha traz `fora_do_cmv`. Eixo **puro** (`grupo`, `produto`): a linha fica e vem
    marcada. Eixo **misto** (`setor`, `categoria`, `local`, `loja`): o que está fora vai para
    UMA linha, "Fora do CMV real" — dentro da Cozinha, faria o setor pesar no food cost um
    custo que não é dele.
  - ⚠️ **A identidade agora é: a soma das linhas SEM a marca = CMV real.** A participação é
    fatia do CMV real (a linha de fora vale 0), o Total da tela soma só o resto, o Início
    ("onde o custo pesa") ignora a linha marcada e o arquivo exportado leva a coluna "Fora do
    CMV real". O dinheiro continua visível, como no painel.
  - Regressão: `smoke_grupos_cmv` 7c (perda de material com o grupo fora, quatro eixos, medida
    por DELTA porque a base compartilhada já tem utensílio mexido).

- ⚠️ **A fotografia do razão não sobrevive a lançamento retroativo — e não é dos ciclos.**
  `saldo_apos` é calculado na ordem de LANÇAMENTO (decisão certa: por data, o CMV de ontem
  mudaria sozinho). Como o saldo de uma data passada é lido do último movimento antes dela, um
  retroativo gravado hoje entra como "o último" e devolve um saldo que já inclui o que veio
  antes dele na fila. Resultado: `inicial + entradas − saídas = final` abre em recorte que
  termina antes de hoje. No mês inteiro fecha, porque o retroativo e o que ele contamina caem os
  dois dentro da janela — foi por isso que passou anos despercebido, com o mês sendo o único
  período possível. A tela nomeia a causa; o conserto está em `docs/o-que-falta.md`.
  ⚠️ **No começo do mês o mês inteiro TAMBÉM abre** (01/12/2026): a entrada é de hoje, e a saída
  lançada depois leva a data de ontem, no mês anterior. A foto dela vira o saldo inicial já com a
  entrada de hoje, que conta duas vezes. Nas baterias do começo do mês, as suítes que lançam saída
  de 1 ou 2 dias atrás (prêmio, motivos, sem baixa) deixam isso para a PRÓXIMA rodada:
  `smoke_ajustes` e `smoke_cmv` falham juntas, com a mesma diferença (R$ 348,00 por rodada). Achar
  os produtos com `cmv.movimentacao_por_produto` e, se forem só de teste, **reprocessar** cada um
  (prévia antes) na base local. Pode acontecer no ar; não foi conferido lá.
  ⚠️ Toda suíte que confere essa identidade tem de **garantir o ritmo MENSAL** antes, não supô-lo.

- 🔑 **A semente que sumia era a limpeza, e ela só repunha UMA das três.** A armadilha acima
  nomeia o sintoma ("a semente da 029 sumiu numa limpeza"); a causa estava em
  `limpar_dados.py`, que reaplicava só a `005_cadastros_iniciais.sql`. Os grupos do CMV nascem
  na **029** (material de limpeza e embalagem) e na **037** (utensílios, com
  `considerar_no_cmv = false`) — e migração aplicada não roda de novo, por checksum. Logo toda
  base criada com `--cliente-novo` ficava **sem grupo nenhum**: `tipos_fora_do_cmv` devolvia
  `[]` e utensílio entrava no CMV real como se fosse comida.
  ⚠️ **O raciocínio já estava escrito no próprio arquivo**, para a 005 — "o seed NÃO volta
  sozinho" — só não tinha sido aplicado às outras duas. `_SEED` virou `_SEEDS` (tupla) e
  `semear()` percorre as três.
  ⚠️ **Só `UTENSILIO` sai por padrão.** O grupo de limpeza nasce com `considerar_no_cmv = true`
  de propósito: é escolha da casa, configurável na tela. Grupo que existe mas não exclui
  ninguém não muda conta nenhuma — por isso a regressão em `smoke_grupos_cmv.py` afirma sobre o
  EFEITO (`tipos_fora_do_cmv`), não sobre a existência das linhas.
  ⚠️ **Medido na base recém-criada**: com os grupos de volta, `compras` caiu 900 e `cmv_real`
  **não se moveu** (12850,61519 antes e depois). É a confirmação do desenho documentado — grupo
  fora do CMV sai das três pontas, e a contribuição dele se anula por completo.

- 🔑 **Compra estornada virava custo de comida — e a conta tem QUATRO donos.**
  `_soma_movimentos` somava `ENTRADA_NF`/`ENTRADA_MANUAL`; o estorno de uma entrada é gravado
  como `ESTORNO_SAIDA`, que não é compra, nem perda, nem consumo, nem ajuste — e não entrava em
  conta nenhuma. A mercadoria saía do estoque final e a compra ficava: `inicial + compras −
  final` acusava consumo que não houve. Medido em 11/09/2026: nota de R$ 400 lançada e
  estornada no mesmo dia deixava o CMV real R$ 400 maior. **É o erro mais fácil de cometer na
  casa** — lançar a nota errada e estornar é a rotina da conferência.
  ⚠️ **O desconto vale pelo tipo do movimento ORIGINAL** (`id_estorno_de`), nunca pelo do
  estorno: `ESTORNO_SAIDA` também desfaz transferência e produção, que nunca foram compra.
  ⚠️ **O acerto entra no período do ESTORNO, e está certo assim.** No mesmo mês anula a compra;
  no mês seguinte entra como compra negativa e anula a saída que o estoque acusou. Nos dois o
  par fecha em zero, sem reescrever período já fechado.
  ⚠️ **A mesma conta existe em quatro lugares, e a bateria provou.** Consertar só a apuração
  quebrou 5 checagens: `relatorios.cmv_por_grupo` (de onde `cmv_grupos.valores` também sai) e
  `memoria_calculo.compras_por_nota` precisam do mesmo desconto, senão a soma dos grupos e a
  soma por documento deixam de fechar com a linha “Compras”. No relatório por documento o
  estorno é atribuído à **nota de origem**, não a uma linha “sem nota” negativa no fim.
  O ajuste de inventário estornado tem o mesmo furo e foi fechado junto. `AJUSTE_CUSTO` ficou de
  fora: mexe quantidade zero e o caminho de estorno dele não foi exercitado.

- ⚠️ **A conciliação de compras não somava até o próprio total, e o teste não via.** A última
  linha é calculada à parte (`compras + remessa`), então a checagem "termina exatamente na linha
  Compras" era tautológica — batia mesmo com as linhas do meio não levando até lá. E não
  levavam: `(−) Compras de tipo fora do CMV` abatia `ENTRADA_NF` **e** `ENTRADA_MANUAL`, e a
  linha seguinte (`entradas digitadas sem nota`) já filtrava os excluídos — a manual de tipo
  fora do CMV saía duas vezes. Medido: R$ 1.440,00 a menos. Quem confere soma a COLUNA na
  calculadora, que é o que a checagem nova faz.

- 🔑 **O fechamento não tinha dono.** `listar_fechamentos` não filtrava `id_unidade` (havia até
  um `JOIN unidades` sem servir a nada) e `reabrir` consultava por `id` puro. Medido em
  11/09/2026 com usuário preso à loja 1: a apuração da filial devolvia 403 para ele, a lista
  trazia o fechamento dela — e a resposta não diz de que loja é cada linha, então o histórico
  de outra casa aparecia como o seu — e `reabrir` devolvia 200, **destravando lançamento
  retroativo numa loja que ele não enxerga**, o contrário exato do que o fechamento existe para
  fazer. Agora as duas passam por `unidade_atual`, e reabrir de fora devolve **404** e não 403:
  403 confirmaria que aquele número existe.

## Outra loja ou a rede no painel (09/12/2026, 1.3.76)
O seletor "Escopo" (esta loja / empresa inteira) virou a escolha de lojas das outras telas (`?lojas=`, no endereço).
`_lojas_do_escopo(cur, ctx, escopo, lojas)`: `lojas` manda; o `escopo` antigo segue aceito (conector, endereço salvo).
- Na rede, `_apurar_escopo` devolve também `por_loja` (receita, CMV real, teórico e food cost DE CADA loja, refeito dos
  totais dela) — o quadro "Por loja" da aba A conta e o anexo do relatório na rede.
- ABC, margem, memória, movimentação e preços são de UMA loja (`_uma_loja`): aceitam a outra loja e recusam a rede
  com 422; a tela troca a aba por um aviso. A conferência de pendências só roda na loja do seletor (`!lojas`).
- ✅ (1.3.77) Na rede, os `grupos` somam as lojas (`cmv_grupos.valores` aceita a lista; `cmv_por_grupo` já somava) e
  o período só está `fechado` com TODAS fechadas; `lojas_fechadas` diz quais e o "Por loja" ganha a coluna Período.
  Antes os dois olhavam só a primeira loja, ao lado de um CMV somado.
- ⚠️ **Fechar e reabrir são da loja do SELETOR** (a API fecha sempre nela). Com outra loja ou a rede na tela, o botão
  "Fechar" fecharia a loja errada: some, e no lugar fica a situação (aberto / fechado em X de Y). O quadro
  "Fechamentos" passa a se chamar "da loja do seletor" e diz isso.
