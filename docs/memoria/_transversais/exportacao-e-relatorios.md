# Exportação e relatórios

> Extraído do CLAUDE.md original (seções "O que já existe" e "Armadilhas já pagas").
> Consultar antes de mexer nesta área do sistema.

## O que já existe

- 🔑 **O botão de relatório se chama IMPRIMIR, não "Baixar"** (28/10/2026, pedido do dono:
  *"hoje utilizamos a palavra Baixar em botão de relatório, gostaria que em todos estes locais
  onde realizamos a impressão, seja considerado o termo Imprimir"*). `BotaoExportar` tem
  `rotulo = "Imprimir"`; a janela é "Imprimir — <relatório>"; e, escolhido pelo dono, o **PDF
  ABRE NUMA ABA** (`api.abrir`, botão "Imprimir PDF") em vez de baixar — a planilha continua
  arquivo ("Gerar planilha"), porque planilha não se imprime. O mesmo no lote de consumo e nos
  QR das reservas. ⚠️ `api.abrir` abre a aba ANTES do primeiro `await` (senão é popup
  bloqueado); sem aba, baixa com o nome do `Content-Disposition`.
  - ⚠️ **Dois "Imprimir" na mesma tela não**: Vendas ▸ Por motivo tinha o `window.print()`
    chamado "Imprimir" — virou **"Imprimir a tela"**. Botão novo de imprimir a tela segue isso.
  - "Baixar" continua onde é ESTOQUE ("Baixar todas" as vendas sem baixa) ou BAIXA de bem —
    é outro verbo. "Gerar a planilha atual" (Patrimônio ▸ Importar) é a planilha para editar.
  - Nas notas abaixo, "Baixar" é o nome antigo do mesmo botão.

- 🔑 **Baixar deixou de ser um clique cego** (`services/exportacao_catalogo.py`,
  `components/exportar.tsx`, 29/08/2026). O botão de `/produtos` despejava os **3.226** do
  cadastro, sempre; o de saldos trazia os 99 locais; o razão MANDAVA `id_produto` e o servidor
  **ignorava** — filtrar um produto na tela e baixar dava a planilha inteira, calada, que é
  exatamente o defeito que aquele endpoint dizia existir para evitar. Agora o botão abre uma
  janela: os filtros pertinentes ÀQUELE processo, todos de escolha múltipla, mais a escolha
  entre **planilha e PDF**.
  🔑 **O PDF não foi nove trabalhos, foi um** — e a razão é que os relatórios já se declaravam
  na mesma forma. `exportacao.pdf_de` tem a MESMA assinatura de `csv_de`
  (`linhas, colunas, titulo, resumo`), então relatório novo nasce com os dois formatos sem que
  ninguém escreva nada a mais, e é impossível a planilha e o PDF discordarem sobre o conteúdo.
  ⚠️ **O motor é `reportlab`** (preso em `requirements.txt`), e a escolha é restrição, não
  gosto: `weasyprint` exige GTK/cairo e **quebraria o build no App Platform**. Gerar no
  navegador criaria a segunda implementação do mesmo relatório.
  ⚠️ **A extensão do caminho É o formato, e por isso a URL não mente**: `/exportar/saldos.csv`
  e `/exportar/saldos.pdf`. Quando o caminho traz extensão é ela que manda — um `?formato=pdf`
  pendurado num `.csv` faria o arquivo baixado discordar do endereço que o gerou.
  ⚠️ **O catálogo dos filtros vem do SERVIDOR** (`GET /exportar/catalogo`), com as opções já
  resolvidas. É a lição das três listas de `TIPOS`: escrita no front, a lista divergiria
  **calada** — a tela ofereceria um filtro que o servidor ignora e o arquivo sairia com mais
  linhas do que se pediu. As opções vêm resolvidas para a janela não precisar de quatro
  requisições a mais (e piscar quatro vezes) antes de deixar escolher.
  ⚠️ **O vocabulário é o de `inventario_selecao`**: filtro opcional, combinando com E, vazio
  querendo dizer "todos", e no SQL `(%(x)s IS NULL OR coluna = ANY(%(x)s))`.
  ⚠️ **Produto NÃO vira lista de caixinhas** — são milhares, e seria a mesma mentira do
  `<select>` paginado. O catálogo marca o filtro com `tipo: "produtos"` e a tela resolve com a
  `BuscaCadastro` da casa, guardando o escolhido como etiqueta.
  ⚠️ **A prévia diz quantas linhas viriam ANTES do botão** (`/exportar/{rel}/previa`), como a
  do inventário — e conta o ANEXO junto, senão ela diria "10" e o contador abriria 443 linhas.
  ⚠️ **Dois relatórios são COMPOSTOS de propósito**: o do contador leva a apuração **e** a
  margem por prato; o da reunião com o fornecedor leva a evolução de preço **e** o peso por
  setor. `csv_de`/`pdf_de` recebem `anexos=` por causa deles. Partir em dois arquivos faria
  quem recebe juntar de novo — e duas suítes cobram os dois quadros no mesmo arquivo.
  ⚠️ O BOM do anexo **sai**: ele só vale no começo do arquivo, e um solto no meio vira
  caractere invisível numa célula do Excel (o `precos.csv` tinha esse desde sempre).
  ⚠️ **`MAXIMO_PDF = 5000`**: o razão de uma base real tem centenas de milhares de movimentos,
  e o PDF disso é um arquivo de milhares de páginas que ninguém abre e que estoura o tempo da
  requisição. Acima do teto a resposta é uma FRASE mandando usar a planilha, que não tem teto —
  e a janela desabilita o botão antes do clique, em vez de deixar a surpresa para depois.
  ⚠️ **`int` é contagem e não leva casa decimal no PDF**: o resumo dizia "Linhas 2,00". O tipo
  já separa os dois na origem — contagem chega de um `len()`, dinheiro chega como `Decimal`.
  ⚠️ E o número sai formatado **diferente** do CSV de propósito: a planilha precisa de vírgula
  decimal SEM separador de milhar (com ponto de milhar o Excel lê como texto e não soma); o PDF
  é para o olho, e "1.284.532,10" se lê enquanto "1284532,1" não.
  ⚠️ **A apuração do CMV passou a sair em centavos**, e é arredondamento de APRESENTAÇÃO: ela
  encadeia custo unitário de 6 casas, e o arquivo do contador dizia "56.138,035", que não é um
  valor em reais. Quem arredonda é a linha do relatório, nunca o motor.
  ⚠️ **Nem todo relatório filtra pelo banco**: a movimentação e os vencimentos são motores cuja
  consulta prova uma identidade (`inicial + entradas − saídas = final`) ou alimenta o alerta da
  tela inicial. Neles o corte é feito sobre as linhas devolvidas — daí o de-para de id para
  nome. Remodelar o SQL deles arriscaria a propriedade que o relatório existe para provar.
  ⚠️ **Toda exportação vai para a auditoria com o FILTRO que a gerou**: sem ele o registro diria
  "fulano exportou o estoque", e a pergunta que se faz depois é sempre *o quê, exatamente*.
  ⚠️ **A folha de contagem existia desde a etapa 4 sem botão em tela nenhuma** — só se chegava a
  ela pela URL, e ela é o caminho previsto para quem conta no papel. Ganhou o botão em
  `/inventario/[id]`, no modo "avulso" da janela (um registro só: pergunta o formato e mais
  nada). Em contagem CEGA aberta o servidor continua tirando as colunas do sistema.

- 🔑 **Todo PDF sai em papel TIMBRADO, e com o carimbo de quem o emitiu** (29/08/2026).
  O PDF sai da tela e circula: vira anexo de e-mail, papel na mesa do contador, foto no grupo.
  Sem o timbre ele não diz de que casa é; sem o rodapé não diz quem o emitiu nem quando — e um
  relatório sem essas duas coisas não se confere contra nada.
  Cabeçalho: logo + nome + CNPJ/IE + endereço + contato (`exportacao_catalogo.papel_timbrado`).
  Rodapé, em três partes: **título** à esquerda (uma página solta na mesa precisa dizer de que
  relatório é), **"emitido por Fulano em dd/mm/aaaa hh:mm"** ao centro, **"Página X de Y"** à
  direita.
  ⚠️ **Monta com o que EXISTE.** A base tem razão social, nome fantasia e UF, e mais nada. Uma
  linha reservada e vazia anuncia o que falta em cada página impressa; montar só o que tem sai
  limpo hoje e completo depois, sem ninguém tocar em nada.
  ⚠️ **A UF só aparece ATRÁS da cidade** — sozinha, virava uma linha de endereço escrita "SC".
  Nesse par a informação é o conjunto, não cada metade.
  ⚠️ **A logo vem do DISCO, por `arquivos.caminho_local`** — o PDF desenha a imagem, não a
  busca por HTTP. Mora naquele módulo pela mesma razão que `remover`: é o único que sabe onde
  os arquivos ficam, e é ele que muda no dia do Spaces. Altura fixa e largura pela PROPORÇÃO:
  logo esticada é pior que logo nenhuma.
  ⚠️ **Logo ausente ou ilegível NÃO derruba o relatório** — no App Platform `api/uploads/` é
  efêmera e some a cada deploy, então "sem logo" é estado normal, não erro.
  ⚠️ **O carimbo é calculado UMA vez, fora do rodapé**: `_CanvasNumerado` redesenha o rodapé de
  cada página no fim, e chamar `now()` ali daria horários diferentes entre a página 1 e a 40 do
  mesmo arquivo.
  ⚠️ **O timbre sai só na PRIMEIRA página** (é um flowable, não um `onPage`): repetido em 16
  páginas viraria ruído, e quem identifica as outras é o rodapé.
  ⚠️ Com o timbre em cima, o subtítulo padrão saiu — ele repetia o nome da casa e a data, e a
  data agora mora no rodapé. Dado repetido em dois lugares envelhece num deles.
  ⚠️ O **CSV não mudou** no timbre: ele já leva a linha "Botané Deli e Café — gerado em…".
  ⚠️ Mas o carimbo é do ARQUIVO, não de cada quadro: os anexos vinham com essa linha repetida
  embaixo de cada título, e a folha de um produto ficava com ela três vezes (`com_carimbo`).

- ⚠️ **Relatório cortado no topo esconde o registro que se procura.** `/cmv/margem` sai ordenado
  por receita e cortado no `limite` (50). Assim que a base ganhou 464 pratos e R$ 187 mil de
  venda real, o prato de R$ 500 de uma suíte saiu do topo — e "não está na lista" leu como
  "margem zero", um bug que não existia. O endpoint ganhou `id_produto`, que responde por UM
  prato sem depender do corte; a suíte pergunta pelo id dela. Vale para todo relatório com
  `LIMIT`: quem quer olhar um item específico precisa de um caminho que não passe pelo ranking.

- ⚠️ **O PDF e a planilha do MESMO relatório discordavam na terceira casa**
  (`exportacao._numero_br`, 10/09/2026). O CSV imprime o `Decimal` como o banco o entrega, ou
  seja, na escala da coluna; o PDF tinha teto de **três** casas. Um custo médio de 2,759514
  saía "2,759514" na planilha e **"2,760"** no PDF — arredondado, e com uma casa fantasma no
  fim. Quem conferisse os dois concluiria que um deles mente, que é o defeito que o relatório
  exportado existe para não ter. O teto agora é seis, a escala do custo unitário no banco, e o
  laço para na primeira casa que serve: dinheiro somável continua saindo em duas porque CABE
  em duas. A régua e o porquê das três famílias estão em
  [`padroes-de-ui.md`](padroes-de-ui.md).

- 🔑 **`tipo: "periodo"` COM opções deixa de ser duas datas e vira o seletor do ciclo**
  (16/09/2026, pedido do dono sobre o painel de CMV: *"esta vai abrir o filtro do período, e
  não datas como está"*). Quem decide é o SERVIDOR, mandando `opcoes` no filtro — a janela de
  exportação não sabe o que é um ciclo de CMV, e não deve saber.
  ⚠️ **O valor é `inicio|fim`, desmembrado no front.** O contrato do servidor não muda: todo o
  catálogo segue lendo as duas pontas em `_periodo(f)`, e a auditoria registra o recorte de
  verdade em vez de um apelido. Um parâmetro novo só para um relatório criaria uma segunda
  forma de dizer período.
  ⚠️ **O período corrente é truncado em HOJE** nas opções: ele ainda não terminou, e oferecer
  o fim que vai acontecer faria o arquivo prometer dias que não existem.

- 🔑 **`tipo: "escolha"` é a escolha ÚNICA, e nasceu porque `multipla` não dava conta.**
  `detalhe` e `ciclo` são múltiplas e o relatório usa só a PRIMEIRA — um remendo do vocabulário
  da janela que se aguentava com duas ou três opções. Com as doze abas do painel de CMV isso
  viraria doze caixinhas para uma escolha só.

- 🔑 **Uma `Saida` inteira vira anexo de outra** (`_como_anexo`, 16/09/2026). É o que permitiu
  o arquivo do painel de CMV levar a conta mais o quadro da aba sem reescrever consulta
  nenhuma: as abas já são relatórios deste mesmo catálogo, e uma segunda versão de cada uma
  divergiria na primeira correção feita só de um lado.
  ⚠️ **Anexo de anexo se perde em silêncio.** `_precos` leva um anexo próprio (o peso por
  setor); ao virar anexo do CMV, só a tabela dele entra. A memória é a exceção deliberada —
  ali os quadros SÃO o documento, e vão todos (`[_como_anexo(m), *m.anexos]`).

- ⚠️ **Dinheiro e percentual saem ARREDONDADOS no quadro, e quem arredonda é a linha do
  relatório.** O quadro da quebra do CMV saía cru do motor — `6094,0000000000` e
  `92,84221351575725` —, que num arquivo para o contador não é um valor em reais nem um
  percentual. Ficou em `_quadro_da_quebra`, num lugar só: o relatório de preços leva esse mesmo
  quadro como anexo desde sempre e sofria do mesmo. O número da CONTA continua com toda a
  precisão.

## Armadilhas já pagas

- 🔑 **Campo novo na tela vai junto para o relatório dela, na mesma entrega** (pedido do
  dono, 27/10/2026). O "Produzido por" (137) nasceu no cadastro e ficou fora da planilha de
  Produtos e da impressão do produto; as parcelas da contagem (135) ficaram fora da folha do
  inventário. Corrigido na 1.1.142. Onde olhar: `exportacao_catalogo.py` (o catálogo) e
  `routers/exportacoes.py` (as impressões avulsas: produto, inventário, ficha, lotes).
  Campo opcional só quando preenchido; coluna rara só quando alguma linha tem.

- 🔑 **Três filtros do Consumo por pessoa NÃO chegavam ao relatório, e ninguém soube**
  (19/09/2026). `ciclo`, `pessoas` e `detalhe` eram declarados no catálogo, a janela os
  oferecia e a pessoa escolhia — mas `_Filtros` em `routers/exportacoes.py` não os recebia. O
  FastAPI só repassa o que a dependência DECLARA, então `f` nunca os trazia e
  `_consumo_pessoa` caía nos próprios padrões: o arquivo saía **sempre** sintético, do ciclo em
  aberto e com todas as pessoas, qualquer que fosse a escolha.
  ⚠️ **É exatamente a divergência que o docstring do catálogo diz existir para evitar** — *"a
  tela ofereceria um filtro que o servidor ignora… e nada denunciaria"*. Nada denunciou mesmo,
  e o documento é o da COBRANÇA do funcionário.
  ⚠️ **A suíte tinha checagem e ela não pegava.** Afirmava que o filtro EXISTE no catálogo e
  que o arquivo SAI — inclusive chamando `?detalhe=analitico` e conferindo que veio um PDF.
  Nenhuma afirmava sobre o EFEITO. **Filtro que não muda o arquivo é pior que filtro que não
  existe**: quem escolheu acredita no que pediu.
  ⚠️ **Todo filtro declarado no catálogo precisa de um parâmetro correspondente em
  `_Filtros`** — a lista é a mesma em dois arquivos, e é a segunda cópia que envelhece. Ao
  acrescentar um filtro, acrescente os dois lados e uma checagem do EFEITO.
  ⚠️ A prova de que a checagem nova pega: repondo o defeito, as quatro caem.

- ⚠️ **O rodapé do relatório soma as linhas ARREDONDADAS**, de propósito — o total tem de
  fechar com a coluna que a pessoa confere a mão. Em centenas de produtos isso dá centavos de
  diferença na identidade "inicial + entradas − saídas = final", que **não são erro de razão**.
  A folga acompanha o tamanho do relatório (meio centavo por linha), na tela e nos testes: com
  folga fixa, uma base real acusava "a conta não fecha" toda vez, e alarme que sempre toca
  ninguém escuta.

- 🔑 **A folha de UM produto** (`GET /exportar/produto/{id}`, botão **Baixar** em
  `/produtos/[id]`): cadastro, saldo por local, embalagens de compra, quem fornece e os
  **últimos 50** movimentos. A tela junta tudo isso em blocos; quem precisava levar para fora —
  conferir uma compra, discutir preço com o fornecedor, responder ao contador — não tinha como.
  ⚠️ **O bloco de estoque exige `estoque.saldos`.** Saldo, custo médio e razão são dados de
  ESTOQUE e não passam a ser de cadastro por estarem no arquivo de um produto — mesma regra do
  custo na ficha.
  ⚠️ **Os ÚLTIMOS movimentos, não todos**: o razão de um insumo movimentado tem milhares de
  linhas, e quem abre a ficha de um produto quer o que aconteceu com ele agora. O razão inteiro
  tem relatório próprio.
  ⚠️ **Não há quadro principal**: são quatro assuntos do mesmo produto, e promover um deles a
  "a tabela" faria os outros três parecerem apêndice. O bloco principal fica só com título e
  resumo (`colunas=[]`), e cada quadro entra como anexo com o nome dele em cima.
  ⚠️ **Quadro vazio não entra** — produto recém-cadastrado não tem saldo nem fornecedor, e três
  tabelas vazias fazem o arquivo parecer defeituoso. Sem nenhum quadro, uma frase explica.
  ⚠️ O botão fica **fora do `podeEditar`**: baixar é de quem CONSULTA.
  ⚠️ **A ficha sai em RETRATO, e por isso `pdf_de` ganhou `orientacao`.** O corte automático é
  por número de colunas, e está certo para relatório de tabela — lá quem manda é a largura. A
  ficha é outra coisa: um documento com FORMA por convenção. Assim que a receita usava fator de
  correção ela caía em paisagem, e cartão de receita em paisagem não é o papel que se prende no
  armário da cozinha.
  ⚠️ **A coluna "No estoque" só entra quando houve CONVERSÃO de unidade.** Ela existe para o
  caso de a receita pedir 1 CX e o razão baixar 12 PCT; sem conversão é a cópia das duas
  colunas anteriores — e era uma das que empurravam a ficha para paisagem.
  ⚠️ **O custo da LINHA sai em centavos; o unitário, não.** A coluna vinha com "2,375" e
  "1,287" no meio de valores de dois dígitos, e é uma coluna que alguém soma com o dedo. O
  unitário é um PREÇO (R$ por KG) e fica com a precisão que tiver.
  🔑 **E o total do resumo NÃO virou a soma das linhas arredondadas.** Somar a coluna impressa
  dá um centavo a mais que "Custo da receita" — é o centavo que toda coluna arredondada carrega.
  A escolha é deliberada: o resumo mostra o número **autorizado**, o mesmo da tela e do CMV.
  Um relatório que discorda do sistema sobre o custo da receita é pior que um centavo de
  diferença numa soma feita à mão. (⚠️ É o oposto da regra do rodapé dos relatórios de tabela,
  onde o total FECHA com a coluna — lá o total é do próprio relatório; aqui ele é de fora.)
  ⚠️ `components/filtro-multiplo.tsx` saiu de dentro de `/inventario/novo` quando a exportação
  passou a precisar do mesmo controle; ganhou **busca dentro da lista** acima de 12 opções
  (99 locais e 70 categorias numa base real).

- Manuais: `docs/manual-da-equipe.md` (o que cada função faz no dia a dia) e
  **`web/public/ajuda.html`** — o manual de referência: os treze processos e o caminho do dado,
  de onde entra até virar número.
  🔑 **A seção "De onde vem cada número" é o coração dele** (28/08/2026): segue UM quilo de
  café da nota até a variância, com a aritmética real em cada passo — custo de aquisição com
  frete rateado, custo médio ponderado (e por que a média simples erraria R$ 0,92/kg), ficha,
  custo congelado no item de venda, CMV real pela fotografia do razão, e a variância fechando
  **exatamente** com a perda apontada. Fecha com a tabela "cada número e sua origem" e com o
  que ENFRAQUECE cada um (produto sem unidade, prato sem ficha, venda sem vínculo). Quem
  confere um relatório sem saber a origem do valor acaba aceitando o que está lá. ⚠️ **Fonte única**: a tela `/ajuda` o exibe num quadro que
  cresce até a altura do conteúdo, e o mesmo arquivo é o que se publica como artifact
  (republicar sempre com a mesma URL). Reescrevê-lo em JSX criaria duas versões que divergem
  no primeiro parágrafo novo — e aí o sistema explicaria duas coisas diferentes sobre si.
- 🔑 **Planilha com TODOS os campos, PDF com os principais** (1.1.114, 20/10/2026). O `exportar`
  passa `_formato` (interno, com `_`) a `montar`; `_produtos` e `_pessoas` escolhem as colunas por
  ele. ⚠️ A prévia não recebe o formato — a contagem de linhas é a mesma.
  - ⚠️ **"Todos" = os que a TELA do produto mostra** (21/10/2026, pedido do dono: *"alguns internos
    não precisamos exportar, exemplo é o código no Omie"*). Saíram `codigo_omie`, `um_omie`, `origem`,
    `criado_em`, `revisado_em` e `sincronizado_em`. O código no PDV fica (aparece em "Códigos").
    `smoke_exportacoes` cobra que os internos NÃO estão no cabeçalho. Em `pessoas`, a mesma regra:
    saíram `codigo_omie` e `criado_em`; o login fica (aparece na tela de Usuários).
  - `_com_as_lojas` passou a pôr também `_ve_custo` (`estoque.saldos`): o custo de referência só sai
    para quem vê custo — a regra do `GET /produtos/{id}`.
  - O relatório `pessoas` (`cadastros.fornecedores`): filtros `tipo_pessoa`, `situacao_pessoa` e
    `busca_pessoa` (texto próprio — o `busca` dos outros diz "Produto contém"). Pessoa é da CASA:
    a loja não entra.
  - Cobertura: `smoke_exportacoes.py` (cabeçalho do cadastro e seção 4b).
- 🔑 **Segunda leva** (1.1.125, 23/10/2026, itens 4, 5 e 7 da lista), na mesma suíte:
  - **Livro de fichas** — rota própria `GET /exportar/livro-de-fichas.pdf` (categorias,
    setores, `rascunhos`, `operacional` = true por padrão: o livro mora na cozinha). Cada
    página é a folha de `/ficha/{id}.pdf`: a montagem saiu da rota para
    `_documento_da_ficha` (um código só para as duas) e o PDF vai por `pdf_de_varios`.
    Rascunho se anuncia no subtítulo MESMO no operacional.
  - `producao` (`estoque.saldos`, tem custo): produção a produção ou por produto;
    `origem_producao` padrão só "cozinha" (a "na hora" é uma por café vendido).
    ⚠️ Estornada sai do RAZÃO (entrada do produzido com contrário), fica fora e o resumo
    conta — não há coluna de estorno em `producoes`.
  - `agenda-producao` (`producao.agenda`, filtro `data`): o PLANEJADO do dia + o atrasado
    só na folha de HOJE (atrasada é relativa a hoje, não ao dia escolhido — a 1ª versão
    chamava de atrasado tudo antes do dia impresso). Anexo "O que separar" somando
    `previsao_producao` de cada linha; linha sem ficha não derruba o papel.
  - `vendas-documentos` (`cmv.relatorios`): a fita do período; cancelada APARECE marcada e
    fica fora dos totais; anexos por dia (se >1 dia) e por origem e canal. Filtro
    `origem_venda` acrescentado a `FILTROS` DEPOIS da função de opções (o dicionário é
    montado antes dela).
- 🔴 **Filtro novo vai em DOIS lugares: `FILTROS` (a janela) e os parâmetros de
  `routers/exportacoes.py` (`Filtros.__init__` + `como_dict`).** Só no primeiro, a janela
  mostra a escolha e o arquivo sai com tudo, sem erro nenhum. Seis ficaram assim de 1.3.16 a
  1.3.24 (`situacao_ordem`, `busca_ordem`, `situacao_pagar`, `categorias_financeiro`,
  `situacao_recebimento` e o novo `secoes_vendas`), achados em 25/11/2026.
  `smoke_exportacao_filtros.py` agora confere um contra o outro (os de tipo `periodo` viajam
  como `inicio`/`fim` e ficam de fora).
- 🔑 **Terceira leva** (23/10/2026, itens 8 e 9 da lista). Mesma suíte, seções 12 e 13 (a
  reserva e o pedido entram DIRETO no banco: o que se cobra é o relatório, não a criação).
  - `reservas-dia` (`reservas.ver`, filtros `data` + `situacao_reserva`): a folha da recepção.
    ⚠️ Sem escolha saem todas MENOS as canceladas. Mesas juntadas numa célula ("3 + 4"), uma
    linha por reserva; observação interna entra (o papel não sai da casa); coluna "Chegou" em
    branco; quadro por horário quando há mais de um. Botão na agenda, visão do dia.
  - `pedidos` (`pedidos.ver`, filtros `periodo` + `situacao_pedido` + `detalhe_pedidos`):
    ⚠️ o período é o **`para_quando`** no fuso da casa, não o `criado_em` — o mesmo "Para o
    dia" da tela. Recusado/cancelado APARECE e fica fora dos totais. "Por produto" agrupa por
    `id_produto` (nome congelado do item) com % do total. Quadros por situação (todas), por
    origem e modo, e por dia. Botão na lista de Pedidos (o dia da tela vira o período).
- 🔑 **Quarta leva** (23/10/2026, itens 10, 11 e 12 — a lista de 12 fecha aqui).
  - `fidelidade` (`fidelidade.operar`, filtros `recorte_fidelidade` + `periodo_premios`): a
    MESMA consulta do painel (`fidelidade.consulta_participantes`), da REDE (o programa não é
    por loja); "Faltam" = visitas do cartão − selos. Anexo: prêmios EMITIDOS no período
    (usado / vencido / a usar, quem entregou e onde). ⚠️ `periodo_premios` é `tipo: periodo`
    com outro rótulo: a janela grava `inicio`/`fim` igual.
  - `acessos` (`admin.usuarios`, filtro `detalhe_acessos`): por usuário (papéis com a loja do
    escopo, último acesso, bloqueio, "sem papel") ou por papel (cada permissão, por módulo).
    Quadro "Papéis" nos dois. Botão em Usuários e em Papéis (este já na visão por papel).
  - `auditoria` (`admin.auditoria`, filtros `periodo` + `usuarios` + `entidades`): "Por onde"
    = `origem` (nula = tela; `claude`). "O que mudou" escrito por `_mudou` (campo: antes →
    depois; só os que mudaram; cortado em 400). Entidades das opções saem do DISTINCT.
- 🔑 **`etiquetas` — a lista das emitidas** (`etiquetas.imprimir`, 23/10/2026, pedido do
  dono: *"linha a linha, não quadrado para colar, e sim um pdf para conferência"*). Botão
  no Painel de validades, PDF por padrão. Período = `feito_em`; "vencida" é a ATIVA com
  `vence_em < now()` (derivada, o banco não guarda). Textos curtos de propósito (situação,
  conservação abreviada, data com ano de 2 dígitos): a linha tem 15 colunas.
- 🔑 **`exportacao._larguras` mede na fonte** (mesmo dia): `stringWidth` em vez de contar
  letras, +9 pt de recuo, cabeçalho pela MAIOR PALAVRA; se não cabe, as colunas curtas
  (≤ 70 pt) ficam com o que pedem e as longas encolhem, desde que recebam ao menos metade.
  Antes, código em maiúsculas, "2,00" e lote quebravam; a compras item a item caiu de 25
  para 22 páginas. Vale para TODO PDF tabular.
- (terceira leva, continuação) A lista de 12 está completa; transferências entre lojas
  seguem fora enquanto houver uma loja só no ar.
- 🔑 **Quatro relatórios de gestão** (1.1.125, 23/10/2026, pedido do dono: *"Gostaria de mais
  relatorios e planilhas"* — da lista proposta, escolheu 1, 2, 3 e 6). Suíte própria:
  `smoke_relatorios_gestao.py`.
  - `compras` (`compras.notas`): `detalhe_compras` (escolha: nota, fornecedor, produto, item),
    `situacao_nota` (padrão: lançadas + pendentes; cancelada só se pedir), `busca_fornecedor`
    (texto), categorias/setores (só valem nas visões por item). ⚠️ Data =
    `coalesce(data_entrada, data_emissao)`, a régua de `memoria_calculo.conciliacao_compras`.
    Custo do item = valor − desconto + frete e outros rateados.
  - `perdas` (`estoque.saldos`): SAIDA_PERDA + AJUSTE_INVENTARIO_SAIDA/ENTRADA e os ESTORNOS
    deles (achados por `id_estorno_de`, herdando o motivo do original). ⚠️ No razão a
    quantidade tem sinal e `custo_total` NÃO: valor perdido = custo com o sinal de
    `-quantidade`. `motivos` é texto (`m<id>`, `sem_motivo`, `inventario`, `ajuste`): motivo do
    cadastro e origem do ajuste respondem a mesma pergunta. Nota: o motivo "Consumo interno"
    do cadastro aparece aqui porque é motivo de PERDA lançado como perda.
  - `margem` (`precificacao.analisar`): `precificacao.analise` ganhou `inicio`/`fim` (troca a
    janela de `dias`) e devolve `food_cost_pct` e `receita`. Uma conta só de margem na casa.
  - `recebimentos` (`consumo.periodos`): lotes RECEBIDOS pela `recebido_em`; anexo "Por forma
    de pagamento". Filtros `formas` e `pessoas`.
  - ⚠️ Os filtros novos foram declarados também em `routers/exportacoes._Filtros` (a lição de
    sempre). ⚠️ `sum()` de lista vazia é o INT 0, sem `.quantize`: os totais começam em
    `Decimal(0)` — a primeira versão das perdas deu 500 num recorte sem sobra.
- 🔑 **O relatório `vendas` — Estudo de vendas** (1.1.116, 21/10/2026): a MESMA conta do painel
  de vendas (`painel_vendas.painel`, ver `vendas.md`). Os produtos na frente (até 5.000), e
  atrás a evolução, o dia da semana, a hora, a categoria e o setor. Filtro novo `agrupar`
  (escolha: dia, semana, mês), declarado também em `routers/exportacoes.py` — filtro que o
  catálogo oferece e o router não declara chega vazio (a lição do consumo por pessoa).
  Chave `cmv.relatorios`: quem tem só `cmv.painel` vê o painel sem o Baixar.

## A tela única de Relatórios e o Estúdio BI (1.3.0, 05/11/2026)
Ver `padroes-de-ui.md` → "Layout novo", fases 3 e 4. Em resumo: o catálogo ganhou a ÁREA de cada
relatório (`GRUPOS`), a rota `GET /exportar/{relatorio}/dados` devolve a prévia em folha (o mesmo
`montar` do arquivo), e os campos de filtro viraram uma peça só (`CamposDoRelatorio`). O Estúdio BI
(`services/bi.py`) monta relatórios personalizados a partir de uma lista branca, e imprime pelo
mesmo `_render` daqui. ⚠️ Relatório novo no catálogo precisa de uma entrada em `GRUPOS`.

- 🔑 **"Prévia" na janela de Imprimir de cada tela** (1.3.10, 06/11/2026, pedido do dono: *"na
  impressão dos relatórios em suas respectivas telas, adicionar a opção Prévia. Selecionando, na
  janela de filtros irá mostrar os dados do relatório, e no topo o botão de imprimir com as opções PDF
  ou Planilha"*). Terceiro cartão no "Formato" (`data-formato="previa"`): a janela alarga (1180px),
  a folha vem embaixo dos filtros pelo MESMO `GET /exportar/{rel}/dados` da tela de Relatórios e
  refaz a cada filtro (respiro de 450 ms); no topo, grudado (`sticky -top-5`, o -5 compensa o `p-5`
  do miolo do Modal), o botão **Imprimir ▾** com PDF e Planilha. Na prévia a janela NÃO fecha depois
  de imprimir (a pessoa pode querer o outro formato). PDF acima do teto fica desabilitado no menu.
  - A folha mudou para `components/folha-relatorio.tsx` (`Folha`, `FolhaDosDados`, tipo
    `DadosDoRelatorio`) — uma cópia só para a tela de Relatórios e para a janela.
  - ⚠️ O avulso (folha de UM registro: produto, inventário, ficha) não tem prévia: não está no
    catálogo e não tem `/dados`.
  - Cobertura: `verificar-inicio-personalizado.mjs` parte 2.

## O PDF de relatório sai como ARQUIVO (11/12/2026, 1.3.96)
🔑 Pedido do dono: *"tivemos um problema com o nome do relatório também, onde ele parece um link que foi enviado ao
cliente. não abrir o relatório e sim sempre já fazer o download dele"* — perguntado, "todos os relatórios".
Inverte a aba de 28/10: `BotaoExportar`, a tela Relatórios (inclusive os do Estúdio BI) e o documento do lote de
cobrança usam `api.baixar` (nome do Content-Disposition, ex. `botane-ordem-de-compra-simples-20261211.pdf`). O rótulo
continua "Imprimir"/"Imprimir PDF"; o aviso diz "PDF gerado: está nos downloads". ⚠️ Documentos (pedido, vale,
comprovante, remessa, folha de inventário, reposição, QR) seguem abrindo na aba. Cobertura:
`verificar-relatorio-arquivo.mjs` (arquivo com nome, nenhuma aba nova).

## No celular, o PDF vai pela folha de compartilhar (11/12/2026, 1.3.97)
🔑 Relatado pelo dono (print do WhatsApp): o PDF baixado no celular e mandado pelos downloads do Chrome chegava
com uma 2ª mensagem `blob:https://sistema…/<uuid>` — o endereço interno do arquivo; quem recebe clica e nada abre.
O nome do arquivo estava certo. Agora `api.baixar(caminho, { compartilhar: true })` (BotaoExportar, tela
Relatórios, lote de cobrança) usa `lib/compartilhar.ts`: em tela de toque com `navigator.canShare({files})`, abre
a folha do aparelho com SÓ o arquivo (WhatsApp aparece lá). ⚠️ A folha pede toque recente; esperando o PDF o
Chrome pode recusar (NotAllowedError) — aí surge no rodapé "Compartilhar PDF / Salvar no aparelho / Fechar"
(também se a pessoa fechar a folha). No computador, download como antes. Cobertura:
`verificar-relatorio-arquivo.mjs` (folha simulada: arquivo com nome, sem url/texto; botão de reserva).

- 🔑 (1.3.109, 14/12/2026, dono) **PDF é o formato padrão de TODO relatório**: `BotaoExportar` usa
  `formatoPadrao ?? "pdf"`. A planilha segue à escolha.
