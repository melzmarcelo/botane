# Geral / não classificado

> Extraído do CLAUDE.md original (seções "O que já existe" e "Armadilhas já pagas").
> Consultar antes de mexer nesta área do sistema.

## O que já existe

- 🔑 **O manual (`web/public/ajuda.html`) ficou três semanas parado** — da 1.1.13 (04/09) à
  1.1.60 (28/09/2026), 47 versões e uns 15 módulos/recursos sem uma linha nele. Atualizado a
  pedido do dono (*"atualiza todo o Help com todas as novas implementações; deve estar bem
  desatualizado"*): seções novas `navegar`, `pessoas`, `etiquetas`, `portal`, `fidelidade`,
  `whatsapp`, `claude` e `novidades` (o histórico por data), e as antigas corrigidas.
  ⚠️ **Entrega que muda o que o usuário vê entra no manual NO MESMO COMMIT**, e ganha uma
  linha em "O que mudou, por data". A bateria do navegador (10c) cobra as seções pelo `id`.
  ⚠️ **Só entra no manual o que tem porta na TELA.** Open Food Facts e a colheita de EAN das
  notas existem só como rota/script — descrevê-los mandaria o usuário procurar um botão que
  não existe. Conferir o rótulo do botão e o nome do menu no código antes de citar.
  O `docs/manual-da-equipe.md` (passo a passo por função) é outro documento; parou em 13/09 e
  foi posto em dia na 1.1.111 (20/10/2026): produção (porções/receitas/no rendimento, usado de
  verdade, estornar), etiquetas, reservas, pedidos do site, fidelidade no balcão, esgotado,
  Antes de fechar, Precificação, Cardápio Vivo e o Claude. Ele é o CURTO — o porquê fica no
  `ajuda.html`; não duplicar regra inteira lá.
  ⚠️ **Parou de novo depois da 1.1.60**: em 17/10/2026 (1.1.108) entraram só catálogos e o
  Cardápio Vivo (seção `cardapio-vivo`, 17; Fidelidade, WhatsApp e Claude viraram 18–20).
  Em 19/10/2026 (1.1.109) entrou a **Precificação** como seção `precificacao`, **21** — no
  FIM, para não renumerar o resto (o número na tela não tem de seguir a ordem do menu). As
  demais entregas de 28/09 a 17/10 entraram na 1.1.110 (19/10/2026): o manual cobre tudo até
  ela. A lacuna era 1.1.66–1.1.95 (as versões até a 1.1.65 já tinham linha em novidades).

- 🔑 **A bateria do navegador tinha 26 falhas e NENHUMA era defeito do sistema** (28/09/2026) —
  eram testes que não acompanharam telas que mudaram. Três causas, todas de SELETOR:
  (1) a agenda virou calendário em 24/09 e abre no MÊS: a fase pedia `?dia=` e caía no
  calendário — 23 falhas em cascata procurando um formulário que não estava na tela. Hoje ela
  abre `?visao=dia&dia=…&modo=lista` (a lista mantém as ações na linha; a linha do tempo as põe
  num detalhe). (2) `main table tbody tr` e `querySelector(".grid-rolante")` pegavam OUTRA
  tabela da mesma tela (104 linhas numa página de 100; um grid de 4 linhas medido como o
  longo) — agora escolhem a tabela pelo cabeçalho, ou o maior grid. (3) `innerText` respeita o
  `text-transform: uppercase` do `th`: "O quê" vira "O QUÊ" — casar cabeçalho por
  `textContent` com `/i`.
  ⚠️ **Mudou a tela, roda a bateria do navegador no mesmo dia.** A de 24/09 não foi rodada, e as
  falhas se somaram por quatro dias até alguém olhar.

- `api/db_scripts/`: 001 acesso+empresa, 002 permissões e papéis de fábrica, 003 empresa inicial.

- **Loja atual em `seguranca.unidade_atual(cur, ctx)`** (19/08/2026): estava copiado em SETE
  routers, e a cópia ficou para trás quando o seletor passou a existir. A escolha vem do
  cabeçalho **`X-Unidade`** (não do corpo: vale para GET e nenhuma tela precisa repassá-la),
  validada com `ctx.ve_unidade` — mandar o cabeçalho não dá acesso a loja nenhuma.

- ⚠️ **Voltar tem de parecer um controle**: era `class="rotulo"` (10,5px, maiúsculas, cinza) e
  lia como legenda. Virou `.link-voltar`, pílula com borda e seta.

- ⚠️ **`.campo` é `width:100%` e vence a utilitária de largura do Tailwind.** `w-[110px]` num
  input com `campo` não faz nada — a largura tem de ir na COLUNA (`<th>`), e com `min-w` além
  do `w`: em `table-layout: auto` o navegador ignora a largura sugerida quando falta espaço.

- **`web/scripts/base-vazia.mjs`** passa por todas as 26 telas com a base ZERADA e diz qual
  quebra. ⚠️ Tela com zero registro é o estado que ninguém testa e que o cliente vê no primeiro
  dia: divisão por zero, `lista[0]` e `.toFixed()` em nulo só aparecem ali — e aparecem na frente
  de quem está conhecendo o sistema. Não cria nada; roda depois de `limpar_dados.py`.

- ⚠️ **`.campo` tem `font-size: 15px` e vence a utilitária** — abaixo de 16px o Safari do
  iPhone dá **zoom ao focar** e a tela salta a cada campo. Use `.campo-toque` (16px + alvo
  maior) em tela de uso no aparelho. `scripts/celular.mjs` fotografa e checa corte lateral.

- ⚠️ **`innerText` não enxerga valor de campo.** Depois que a escolha virou input, "o nome
  aparece na tela" ficou falso no teste e verdadeiro no monitor — `verificar.mjs` tem
  `textoVisivel()`, que junta `innerText` com o valor dos inputs.

- ⚠️ **Digitar por um HANDLE some no vazio quando a tela recarrega.** A checagem nova do
  Vincular ficou três rodadas falhando com "a busca não seleciona": a fusão do bloco anterior
  dispara `window.location.reload()`, e o recarregamento chegava DEPOIS, desmontando a janela
  recém-aberta. Digitar num input descartado **não dá erro nenhum** — o texto some, o Tab cai
  em campo vazio e a falha aparece como defeito da busca. Duas correções, e as duas valem como
  regra: **esperar a navegação pendente** (`waitForNavigation(...).catch(() => {})` depois da
  ação que recarrega) e **digitar de DENTRO do documento**, conferindo o valor antes de seguir.

- ⚠️ **Um bloco de tela que depende de rede vai num `try`.** Uma exceção custa as checagens do
  resto da rodada; um `checar` que falha custa uma linha — e o `catch` leva junto a URL e o
  texto da janela, senão a falha diz só "timeout" e não onde.

- ⚠️ **`elementHandle.click()` também estoura o `protocolTimeout`** — e não só o `p.click`.
  Limpar o campo de busca com `(await p.$(campo)).click()` derrubou a rodada inteira num ponto
  sem defeito nenhum: ele rola o elemento e espera ele ficar estável. Focar de DENTRO do
  documento (`p.evaluate(() => input.focus())`) e seguir com `p.keyboard` faz a mesma coisa sem
  depender de layout.

- ⚠️ **Procurar no DOCUMENTO INTEIRO uma string que também mora na casca.** A checagem "a lista
  de lojas só aparece depois de escolher restringir" usava
  `body.innerText.includes(apelido_da_filial)` — e o apelido aparece no **seletor de loja da
  barra superior**, então ela era verdadeira antes de a lista existir e o teste acusava a tela
  de mostrar o que ela não mostrava. Medir pelo **id do elemento** (`#loja-<id>`), que só existe
  onde interessa. É a armadilha do "primeiro elemento que casa" pela outra ponta.

- ⚠️ **`p.click` do puppeteer estourou o `protocolTimeout` na barra superior** — ele rola o
  elemento e espera ele ficar estável, e a dança derrubou a rodada inteira num ponto sem
  defeito. Clique de DENTRO do documento (`p.evaluate(... .click())`) faz a mesma coisa sem
  depender de layout. ⚠️ E a tela do Perfil se alcança pelo ENDEREÇO: encenar o clique num
  link que fecha o próprio menu ao ser clicado só acrescenta interação frágil.

- ⚠️ **A agenda é lista de TAREFA, não histórico**: linha produzida some dela. O que já foi
  feito aparece em "Produções recentes" — misturar faria a agenda crescer para sempre e
  esconder o que falta no meio do que já foi. `?status=PRODUZIDA` traz o histórico, para
  conferir plano contra realizado.

- 🔑 **`irPara` re-lançava `ProtocolError: … timed out` e derrubava a rodada inteira** num
  `goto` comum, depois de 280 checagens verdes. O laço já tratava "detached Frame" — é a mesma
  família: navegação que não termina limpa. Três tentativas continuam sendo o teto, então um
  travamento de verdade ainda estoura, só que depois de o sistema ter tido chance. **Uma
  exceção custa as trezentas checagens seguintes; um `checar` que falha custa uma linha.**

- 🔑 **A lista das TABELAS DE APOIO pagina, e o registro da rodada cai fora da primeira
  página.** "Poucos por natureza" era suposição — a base tem dezenas de setores, e um nome que
  começa com T fica na página 2. A checagem acusava a tela de não oferecer "editar" numa linha
  que ela nem mostrava. A suíte passou a aumentar a página para 100 antes de procurar, que é o
  que uma pessoa faria. ⚠️ E a afirmação "salvar troca o nome sem criar outro registro" passou
  a ser feita pelo SERVIDOR: ela é sobre o ESTADO, não sobre o que cabe na tela.

- ⚠️ **Sono fixo depois de abrir a CONTAGEM derrubou a rodada três vezes num dia** (01/09/2026).
  Os 2,2 s bastavam com dez linhas e pararam de bastar com uma contagem de centenas: a checagem
  media a tela ainda em branco e acusava a contagem de não ter campo nenhum. Virou espera pelo
  campo de digitar. ⚠️ E o passo seguinte fazia `c.focus()` sem guarda: com a tela vazia era
  `Cannot read properties of null`, e a rodada INTEIRA morria ali — **um `checar` que falha
  custa uma linha; uma exceção custa as trezentas checagens seguintes.**

- 🔑 **Guarda de status não guarda nada sem `FOR UPDATE`** (10/09/2026, achado na varredura do
  módulo de Produção). Três fluxos liam a linha de estado, conferiam "isto ainda está aberto?" e
  só então escreviam no razão — sem travar: `producao_agenda.produzir_linha`,
  `importador.lancar_nota` e `inventario.fechar`. Dois pedidos simultâneos passavam os DOIS pela
  conferência e lançavam em dobro.
  🔑 **A lição já estava escrita no próprio repositório**, em `transferencias._remessa`: *"sem a
  trava, dois recebimentos simultâneos passam os dois pela conferência de status e lançam o
  dobro no razão"*. Ela só não tinha sido aplicada aos outros três. `consumo_periodo` também já
  fazia certo — os dois certos e os três errados conviviam há meses.
  ⚠️ **O `FOR UPDATE` do saldo, dentro de `lancar`, NÃO resolve isto.** Ali o que se protege é o
  custo médio; aqui é a linha de ESTADO. Por isso o defeito não produzia número absurdo:
  produzia **dois lançamentos legítimos** onde cabia um — e no caso da nota, a compra em dobro
  no CMV do mês.
  ⚠️ **De longe o mais exposto era o da nota**: é o que mais gente usa, e o botão fica no fim de
  uma tela longa de conferência, onde clicar de novo é o gesto natural de quem não viu a página
  responder.
  ⚠️ **`smoke_concorrencia.py` prova com duas THREADS presas na mesma barreira**, não com duas
  chamadas em sequência — sequencial a segunda sempre acha o status já mudado e passa mesmo sem
  trava, e o teste diria "ok" para o defeito. E a afirmação é sobre o RAZÃO (`count` em
  `estoque_movimentos` por origem), não sobre o código HTTP: "um 200 e um 409" seria fraco.
  ⚠️ **A suíte foi conferida contra o defeito de volta**, tirando uma trava de propósito: sem
  ela dá `[200, 200]` e **2 movimentos**. Teste de concorrência que nunca viu a corrida acontecer
  não prova nada — é a mesma armadilha do bloco que rodou com o usuário errado e passou.

- 🔑 **O mesmo em `locais_estoque` — e aqui NÃO se apaga** (10/09/2026). A matriz tinha **256
  locais ativos com 4 de verdade** (`CANTO DO BAR`, `CENTRAL REL` e parentes, das mesmas duas
  suítes). O estrago é maior que o dos setores: o seletor de local do produto oferece TODOS os
  da loja, que é o defeito que a tela já pagou uma vez ("o seletor oferecia 93 locais").
  🔑 **Nenhum dos 252 podia ser apagado, e o banco é quem diz**: todas as chaves para
  `locais_estoque` são `NO ACTION` (`estoque_movimentos`, `estoque_saldos`, `estoque_lotes`,
  inventários, notas, produções, transferências e `produtos.id_local_padrao`), e os 252 eram
  referenciados pelo razão — 719 lançamentos. A saída é DESATIVAR, que é o que o próprio
  `DELETE /locais/{id}` da API faz: some das telas, o razão fica inteiro.
  ⚠️ **É o contrário do que valeu para os setores**, e a diferença está nas chaves: lá são
  `SET NULL`/`CASCADE` e apagar passa em silêncio; aqui são `NO ACTION` e o banco recusa. Ler a
  regra de exclusão antes de escolher entre apagar e desativar é o que separa os dois casos.
  ⚠️ **`ESTOQUE` aparece 201 vezes e NÃO é resíduo de local**: é o primeiro local que nasce com
  cada loja, e o que acumulou foram as **unidades** (202 na base, 1 ativa). Como local é
  escopado por loja, essas 201 não sujam a lista da matriz — o resíduo de verdade era só o dela.

- 🔑 **Suíte que cria tabela de APOIO tem de desativar o que criou** (10/09/2026). `setores`
  não pagina no dia a dia porque se supõe curta — e a base local tinha **309**: 7 de verdade e
  o resto criado por rodada de bateria. Quem engordou: `smoke_estoque` ("Confeitaria <marca>",
  41 vivas), `smoke_relatorios` ("Bar rel" e "Confeitaria rel", 39 de cada) e a `verificar.mjs`
  em rodadas que falhavam antes da renomeação. As três passaram a desativar; medido depois de
  três baterias inteiras, os ATIVOS ficaram em 7.
  ⚠️ **O sintoma não parece resíduo.** Com mais de cem linhas, a checagem da tabela de apoio
  deixou de achar a PRÓPRIA linha (caiu para a segunda página) e acusou a tela de não oferecer
  editar. Escolher "100 por página" foi a correção anterior, e ela some assim que a base cresce
  mais um pouco — a de agora vira a página até achar.
  ⚠️ **Desativar, não apagar**: é o que a API oferece, e o local que aponta para o setor
  continua fazendo sentido sem ele. O que se apaga é resíduo VELHO, na mão e conferindo antes.
  ⚠️ **Conferir o que depende antes de apagar setor.** As chaves são `ON DELETE SET NULL`
  (produtos, locais) e `CASCADE` (`usuario_setores`): apagar nunca dá erro — dá SILÊNCIO, e um
  produto de verdade perde a classificação sem nada avisando. Na limpeza de hoje foram dois
  (dois chás do catálogo do Omie que estavam classificados em "BAR REL 602900", um setor de
  teste) e eles ficaram sem setor.
  ⚠️ **`limpar_dados.py --residuo-de-teste` NÃO serve para isto**: ele TRUNCA `setores`,
  `locais_estoque`, `categorias` e `papeis` inteiras, levando junto os de verdade.
  ⚠️ **`locais_estoque` tem o mesmo problema e continua aberto**: 119 locais ativos de resíduo
  ("CANTO DA CONF <marca>" e parentes), criados pelas mesmas suítes e nunca desativados.

## Armadilhas já pagas

- **`EmailStr` recusa domínio `.local`** (reservado). Por isso o admin é `@botane.com.br`.

- ⚠️ **Parâmetro NULL sem tipo dentro de `COALESCE` estoura no Postgres**: em
  `COALESCE(validade, '9999-12-31') = COALESCE(%s, '9999-12-31')`, um `None` vira `text` e dá
  "operador não existe: date = text". Entrada com lote **sem validade** dava 500 desde a etapa
  4 porque nenhum teste passava por esse caminho. Corrigido com `%s::date`.

- Teste que usa acento ou espaço na query precisa de `urllib.parse.quote` — o urllib recusa.

- `input[type=number]` no Chrome não seleciona conteúdo com `clickCount: 3` — no teste de
  navegador, limpar com ctrl+A, senão o valor entra colado (1 + 8 = 18).

- 🔑 **`[].every(...)` é VERDADEIRO, e foi isso que fez uma checagem da bateria falhar duas
  rodadas seguidas** (16/09/2026). A espera pelo resultado de um filtro era
  `[...tbody tr].every(tr => tr.textContent.includes(marca))` — com a tabela ainda vazia a
  condição nascia verdadeira, o `waitForFunction` voltava na hora e a medição lia a tela ANTES
  de a resposta chegar. A assinatura da falha (`{linhas:0, total:0, vazio:true}`, com a URL
  correta e os registros existindo no banco) parecia defeito de paginação e já tinha mandado
  turbinar o diagnóstico duas vezes; reproduzida isolada, ela passa — na máquina livre a
  resposta chega antes da leitura por sorte de milissegundos.
  ⚠️ **Toda espera por "a lista virou X" precisa exigir pelo menos UMA linha**, senão ela é uma
  espera por nada. A forma certa é `linhas.length > 0 && linhas.every(…)`.
  ⚠️ Digitar num campo com debounce dispara uma navegação por caractere no App Router; o pedido
  à API só sai depois da última. Medir por tempo fixo aí é apostar.

- 🔑 **A bateria do navegador espera a REDE, não o relógio: `assentar(N)`** (21/10/2026, pedido
  do dono: revisar os tempos fixos). Eram 286 `setTimeout` soltos; três rodadas do mesmo dia caíram
  por palpite curto, sempre com o sistema certo. Agora 262 deles são `await assentar(N)`: dorme os
  mesmos N ms (o MÍNIMO — há espera que é de debounce) e depois espera não haver requisição em voo
  e a última ter terminado há 150 ms, com teto de 8 s que não derruba nada. A contagem vem de um
  `fetch`/XHR embrulhado por `evaluateOnNewDocument` (`prepararPagina`, nas três páginas).
  ⚠️ **Rede, e NÃO o DOM parado**: a primeira versão esperava também o DOM quieto e caiu no
  primeiro aviso flutuante — a barrinha de contagem mexe na página sem parar, a espera ia ao teto
  e o aviso (6 s) já tinha sumido. Coisa passageira se lê enquanto está lá.
  ⚠️ **Ficam em `setTimeout`**: as 17 de dentro de laço (polling, já tentam de novo) e as 7 que
  rodam DENTRO do navegador (corpo de `evaluate`, onde `assentar` não existe — a primeira troca em
  massa derrubou a rodada por isso). Espera nova em código de bateria: `assentar`, ou melhor ainda
  um `waitForFunction` pelo que se vai medir.
  ⚠️ Custo: a rodada foi de ~15 para ~20 min.

- 🔑 **Arquivo temporário escrito dentro de `api/` REINICIA a API** (21/09/2026). O reloader do
  uvicorn observa a pasta inteira: gravar um `_tmp_*.py` em `api/tests/` derruba a conexão da
  chamada que estiver em curso, e o que se vê é um `ConnectionResetError: [WinError 10054]` no
  meio de uma suíte — que parece defeito da suíte e não é.
  ⚠️ **E o estrago não para no erro**: a rodada morre antes da limpeza, e uma suíte que
  desmonta para testar deixa o estado de teste para trás. Foi assim que a configuração de
  reservas da loja 1 se perdeu. Script descartável vai para `site/` ou para a raiz, nunca para
  dentro de `api/`.

- 🔑 **Suíte devolve o que ENCONTROU, não um estado "limpo".** Já são três os casos
  (`preservar_credenciais`, `preservar_logo` e `preservar_reserva`, todos em `tests/comum.py`),
  e os três nasceram do mesmo jeito: a suíte apagava dado real do cliente e ninguém ligava uma
  coisa à outra depois. ⚠️ **Sempre no `atexit`**, nunca como última linha do roteiro — o que
  se perde é justamente o que a suíte estava guardando quando ela estoura no meio.
  ⚠️ **"Não tem nada a perder" envelhece**: a limpeza destrutiva de reservas era inofensiva
  enquanto nenhuma loja usava o módulo, e virou perda de dado no dia em que uma passou a usar.
  Limpeza escrita quando a tabela estava vazia precisa ser revista quando ela deixa de estar.

- 🔑 **Dev server de dias PARA de recompilar o `globals.css`, e nada avisa** (22/09/2026). Uma
  regra nova (`.lista-rolante`) estava no arquivo, o `tsc` passava, a classe estava no
  elemento — e o estilo calculado vinha `max-height: none`. A folha servida
  (`/_next/static/chunks/app_globals_*.css`) simplesmente não tinha a regra, e o **hash do
  arquivo não mudava** nem depois de `touch`. O processo do Next estava de pé havia três dias.
  ⚠️ **O diagnóstico errado é acreditar no arquivo.** Perdi uma volta inteira supondo que o
  compilador tinha DESCARTADO a regra — porque o que vinha antes e o que vinha depois dela
  estavam na folha. Estavam porque foram escritos antes de o watcher congelar.
  🔑 **A prova barata**: acrescentar uma regra boba com nome único e conferir se ela aparece na
  folha servida. Não aparecendo nenhuma das duas, o problema não é a regra — é o servidor.
  🔑 **CSS se confere no que é SERVIDO**, não no que está no disco: `curl` no `.css` do
  `/_next/static/`, ou `getComputedStyle` na tela. E reiniciar o `npm run dev` é o conserto.

- 🔑 **O FUSO DO CONTÊINER já derrubou DUAS coisas, e por isso virou `relogio.py`.** O App
  Platform roda o processo em **UTC**; a casa vive em `America/Sao_Paulo`. `datetime.now()` e
  `date.today()` em Python leem o relógio do sistema operacional, e no ar ele está três horas
  à frente.
  1. **04/09/2026, o agendador do Omie**: "buscar às 20h" disparava às 20h UTC — 17h aqui.
  2. **22/09/2026, a tarja do site do cliente**: *"Fechado · abre Qua 09:30"* às 15:25 de uma
     terça, com a casa aberta até as 18:00. Errava TODO dia, nas três últimas horas.
  ⚠️ **É invisível em desenvolvimento e passa por bateria verde**: a máquina de casa está no
  mesmo fuso que o código presume, e todas as suítes rodam local. Quem vê é quem olha a tela
  no ar.
  🔑 **O banco já resolvia do lado dele** — `database.py` abre a sessão em `America/Sao_Paulo`,
  então `current_date` e `now()` DENTRO do SQL estão certos. Faltava o Python.
  ⚠️ **Data decidida em SQL não deve vir para o Python** justamente por isso: `current_date` no
  `WHERE` já é a data da casa; trazer a decisão para cá cria o problema.
  ⚠️ **`date.today()` é o caso mais estreito e mais difícil de notar**: só erra entre 21h e a
  meia-noite, quando UTC já virou o dia. É a janela em que um catálogo entraria no ar cedo ou
  um período venceria antes.
  🔑 **Função que dois lugares distantes precisam não mora dentro de um deles.** O helper viveu
  18 dias dentro de `services/agenda_integracao.py`, e a segunda ocorrência foi a prova de que
  o lugar era errado. `smoke_agenda_fuso` cobre as duas.

## Stack e portas

- 🔑 **O painel abre com o que a cozinha DESTA pessoa tem para fazer** (`GET /inicio`, bloco
  `producao`, cartão **Para produzir**, 03/09/2026, pedido do dono). A agenda de produção
  existia desde a etapa de fichas, mas só na tela dela: quem entrava de manhã via o painel do
  mês e tinha de navegar até Produção para descobrir o que assar hoje. E, com Bar, Confeitaria e
  Cafeteria na mesma lista, quem é da Confeitaria percorria a agenda inteira para achar as duas
  linhas dela.
  🔑 **O bloco vem ANTES do corte do dinheiro, de propósito.** `GET /inicio` devolve cedo para
  quem não tem `cmv.painel`; pôr a produção depois desse `return` daria à cozinha um painel só
  de contagens — que é justamente o que o pedido veio corrigir. Hoje a cozinha abre o sistema e
  vê o que tem para produzir.
  ⚠️ **E isso não abriu valor nenhum.** O bloco carrega quantidade e data, nunca custo; a suíte
  cobra que nenhuma chave de linha contenha "custo" ou "valor", e que `dinheiro`, `dia` e
  `pesos` continuem vazios para quem não vê dinheiro.
  ⚠️ **Sete dias à frente, só `PLANEJADA`, de ontem em diante** — as mesmas regras da tela de
  agenda. Ler diferente faria as duas discordarem sobre o que está pendente.
  ⚠️ **Produto SEM setor aparece para todos**: ele não é de ninguém, e escondê-lo sumiria com a
  linha do painel da casa inteira, sem nada dizendo por quê.
  ⚠️ **A resposta diz se é recorte ou casa inteira** (`todos_setores`), e a tela usa isso na
  frase do vazio: "nada planejado" sem essa distinção se lê como "a casa não produz nada".
  ⚠️ **`new Date('aaaa-mm-dd')` é meia-noite UTC** — em Brasília, o dia anterior às 21h. A data
  da linha é fatiada do texto (`diaCurto`), nunca construída: senão a agenda de amanhã apareceria
  como hoje. Mesma armadilha que `lib/datas.ts` documenta, pela ponta da leitura.

- 🔑 **Dinheiro no painel já obedecia a permissão, e continua** (`cmv.painel`). Medido em
  03/09/2026 com um usuário de Cozinha: `dinheiro`, `dia` e `pesos` voltam nulos/vazios, e
  sobram as contagens e os alertas, que são texto sem valor. `/inicio/dia` e `/inicio/rede`
  exigem a mesma chave. Hoje a têm Administrador, Gerente e Contador; não a têm Cozinha,
  Conferente e Salão. ⚠️ **Quem quiser mudar isso mexe no PAPEL, não no código** — é a chave que
  decide, e ela é configurável na tela de Papéis.

- **O que falta na primeira parte está em [`docs/o-que-falta.md`](docs/o-que-falta.md)** —
  levantado em 25/08/2026 comparando o MAPEAMENTO item a item com o que existe. O maior item
  é a **carga inicial das fichas**: com zero fichas não há CMV teórico, nem variância, nem
  food cost. O documento também registra as três decisões em que a construção divergiu do
  mapeamento e por quê (a venda passou a baixar estoque, `modo_producao`, `KIT`).

- ⚠️ **Tabela nova que aponta para as tabelas limpas derruba `limpar_dados.py`** — e a
  mensagem do Postgres passa longe de "atualize a lista do script". Aconteceu com
  `produto_unidades` e com `cmv_movimentacao`: a limpeza estourava no meio e quem rodou achava
  que tinha limpado. O script agora **confere antes** (`referenciam()`) e recusa nomeando o que
  falta na lista.

- 🔑 **`--filiais-de-teste` na limpeza** (01/09/2026): as suítes criam uma loja por rodada e
  ninguém as apagava — `unidades` está em `PRESERVADAS`, e numa casa de verdade a loja fica.
  Dezenove tinham se acumulado. Não é só sujeira de lista: **filial ATIVA muda a barra
  superior**, porque o seletor de loja aparece e vira o primeiro `<select>` do documento.
  ⚠️ **O critério é estar INATIVA, não o nome.** As suítes desativam a filial delas no
  `atexit`, então "inativa" é exatamente a marca que elas deixam; casar por nome seria o
  palpite que este projeto já removeu uma vez. A matriz nunca entra.
  ⚠️ Roda **depois** do TRUNCATE: com movimento, venda ou nota apontando para a loja, a
  exclusão bate na chave estrangeira.
  ⚠️ Locais, setores e categorias com marca de suíte continuam saindo **na mão** —
  `--tabelas-de-apoio` esvazia tudo, inclusive o que a casa usa.

- **Tela inicial = painel do dono** (20/08/2026): `routers/inicio.py` entrega tudo numa
  chamada só — painel que faz seis requisições pisca seis vezes. ⚠️ **Número verdadeiro ou
  nenhum**: sem venda importada, `food_cost_pct` e `variancia` vão como `null` (não 0) e a
  tela mostra "—" com o motivo; zero ali pareceria um resultado excelente. Dinheiro só sai
  com `cmv.painel` — quem não tem recebe `dinheiro: null`, não um valor zerado. A cobertura
  de ficha viaja junto porque é ela que diz o quanto dá para confiar na variância.

- ⚠️ **Comparar a tela FILTRADA com a API inteira acusa de defeito o comportamento certo.**
  A checagem do aviso "quanto ficou de fora por estar inativo" lia o texto com a busca de um
  produto preenchida e o comparava com `/estoque/saldos-rede/inativos` **sem filtro**: a API
  dizia 181 produtos, a tela dizia nada — e ela estava certa, porque o aviso obedece à busca,
  que é exatamente o que ele tem de fazer. Ou se limpa o filtro antes de medir, ou se pergunta
  à API pelo MESMO recorte. É a família do "teste que descreve o estado do dia", pela ponta do
  recorte em vez da do tempo.

- ⚠️ **Navegar com um parâmetro de URL que a tela não lê mede a tela errada.** A checagem do
  saldo em trânsito abria `/estoque?id_produto=…` — o filtro daquela tela é ESTADO dela, não
  query string, e o teste media a primeira página do cadastro inteiro. Digitar no campo é o
  único caminho que existe de verdade.

- **`tests/cenario_semana.py`**: a operação de uma semana com um usuário por papel (gerente,
  conferente, cozinha, salão, contador) — quem pode o quê, e a conta fechando no fim. Com a
  baixa da venda no lugar, a **variância = perdas + ajustes** exatamente, e o food cost sai em
  30,6%. Foi ele que achou a falha acima. ⚠️ Mede **delta** da apuração e afirma só sobre os
  produtos que ele mesmo mexeu: a base é compartilhada com as outras suítes.

- ⚠️ **Foto de página inteira não pode derrubar a bateria.** `fullPage` estoura o
  `protocolTimeout` do Chrome numa tela longa; aconteceu com o painel de CMV e voltou a acontecer
  quando Integrações ganhou o segundo bloco de agenda — e levou junto as 280 checagens da rodada.
  `foto()` agora cai para a foto da JANELA e avisa; o `protocolTimeout` subiu para 60 s.

- ⚠️ **"A primeira `table.tabela` da página" media a tabela errada.** A checagem do custo inicial
  do Omie perguntava se havia linhas com um seletor que casa com QUALQUER tabela da tela de
  Integrações: ela dizia "há o que aplicar" quando a lista estava vazia. Casar por **id**
  (`#custos-iniciais`). É a armadilha do "primeiro elemento que casa" outra vez.
  ⚠️ E a afirmação virou uma **propriedade**, não o estado do dia: havendo o que aplicar, o
  gravar é um botão separado; não havendo, a tela DIZ por que a lista está vazia. Exigir o botão
  sempre acusava a tela de um defeito que era do dado — e passou a falhar no instante em que a
  base foi limpa.

- ⚠️ **Duas rodadas do `verificar.mjs` no mesmo arquivo de saída se atropelam.** As duas escrevem
  em `scripts/_saida-navegador.txt` e disputam a mesma API local: o resultado lido era o da
  rodada velha, com falhas que a nova já tinha corrigido. É a versão de dois processos da nota
  "rodar a suíte de API junto com a de navegador inventa falha".

- ⚠️ **Handle de elemento ENVELHECE, e `p.evaluate(fn, handle)` estoura o `protocolTimeout`.**
  O laço `for (const b of await p.$$("button")) { await p.evaluate(el => el.innerText, b) }`
  derrubou a rodada inteira num ponto sem defeito nenhum — a troca de loja recarrega a página
  (`window.location.reload()`), então os handles colhidos antes já não existem. O texto continua
  sendo o que identifica o botão; a procura é que tem de ser feita **de dentro do documento**,
  num `p.evaluate` só. Mesma família da nota abaixo.

- ⚠️ **Fixture com data fixa envelhece.** As notas simuladas nasceram em 16–20/08/2026 e uma
  semana depois já caíam fora da janela automática da busca — o teste dizia que a importação
  tinha parado. `cliente._aproximar_datas` traz as datas da fixture para a semana de hoje
  mantendo o intervalo entre elas. Vale também para a demonstração: sistema que só mostra nota
  do mês passado parece parado.

- ⚠️ **Suíte de navegador que quebra no MEIO deixa rastro que derruba a próxima.** A limpeza de
  notas roda no fim; uma quebra antes dela deixou uma nota manual órfã, e as rodadas seguintes
  falharam num ponto sem relação nenhuma com a causa. Antes de caçar bug numa suíte que
  começou a falhar sozinha, **procure a sobra da rodada anterior**.
  ⚠️ O perfil do Chrome do `verificar.mjs` agora fica em `web/scripts/_chrome-perfil` — no
  TEMP do C: (que vive no limite nesta máquina) o Chrome falha com erro de PROTOCOLO em pontos
  diferentes a cada rodada, não com "disco cheio", e isso se lê como teste instável.

- ⚠️ **A marca das suítes precisa descartar os zeros do relógio** (26/09/2026). No Windows
  `time.time_ns()` anda de 100 em 100: os dois últimos dígitos são sempre `00`, e
  `str(time.time_ns())[-6:]` tinha só 10 mil valores (o `[-5:]` de `smoke_vendas`, só MIL).
  Com dezenas de rodadas acumuladas na base, código de nota, de produto, de venda e e-mail de
  usuário de teste passaram a repetir: `smoke_exportacoes`, `smoke_cmv`, `smoke_notas` e
  `smoke_inventario_filtros` caíram por isso (este último deixando uma contagem ABERTA que
  derrubou a rodada seguinte). Agora é `str(time.time_ns() // 100)[-6:]` em todas.

- 🔑 **A hora da casa, pela TERCEIRA vez** (09/10/2026, relato do dono: *"a hora no rodapé dos
  relatórios está saindo incorreta"*). `services/exportacao.py` carimbava o CSV e o PDF com
  `datetime.now()` — a hora do contêiner, UTC, três horas à frente. Trocado por
  `relogio.agora_da_casa()`, e `smoke_exportacoes` passou a cobrar que os dois módulos de
  exportação não perguntem a hora por conta própria (a checagem é sobre o CÓDIGO: o defeito é
  invisível na máquina de casa).
  - 🔑 **Na mesma passada, todo `date.today()` de `services/` e `routers/` virou
    `relogio.hoje_da_casa()`** (17 arquivos): painel do início, CMV, períodos, agenda, Omie,
    PDV, alertas. No ar, entre 21h e meia-noite, "hoje" era amanhã.
  - ⚠️ **`datetime.now()` fora da exportação NÃO foi trocado**: `agora_da_casa()` devolve
    data COM fuso, e misturá-la com data sem fuso numa conta derruba a rota. Sobram
    `services/ajustes.py` (trava de período), `services/email.py`, `services/whatsapp.py` e
    `services/omie/importador.py` — cada um precisa ser olhado, não substituído.
  - ✅ **Os que sobraram foram olhados um a um** (09/10/2026, na sequência):
    `services/ajustes.py` — a trava de período fechado do ajuste de custo recebia a hora do
    contêiner, e no ar, entre 21h e meia-noite, conferia o período de AMANHÃ; agora recebe
    `agora_da_casa()` (a função só usa a data). `services/email.py` — o cabeçalho `Date` e o
    nome do `.eml` passaram a sair no fuso da casa (era o mesmo instante, com "+0000").
    `services/whatsapp.py` — FICA com `datetime.now()` de propósito: é um intervalo ("passaram
    dez minutos?"), e o fuso some na subtração. O do importador do Omie já tinha sido trocado
    junto com a religação. Não resta `datetime.now()` nem `date.today()` decidindo dia ou hora
    em `services/` e `routers/`; `smoke_exportacoes` cobra os módulos de exportação, o ajuste
    e o e-mail.

## A Ajuda atualizada e lida pelo conector do Claude (04/12/2026)

🔑 Pedido do dono: *"atualizar todo o help, e deixar o help atual para o MCP, para o Claude poder orientar uma possível
dúvida do usuário."*
- O manual (`web/public/ajuda.html`) estava parado em 10/11. Ganhou as seções 23 a 29 (Financeiro, Ordem de compra e
  recebimento, Transferências/solicitações/Rede, Gôndolas, Tarefas da equipe, Vales, Caixa e PDV), as Notificações da
  loja e os Avisos à equipe no WhatsApp (19), a Liberação de telas no Acesso (11) e as novidades de 23/11 a 04/12.
- Ferramenta **`ajuda`** do conector → `GET /ajuda` (só login): sem nada, o sumário; `secao`, a seção em texto;
  `busca`, as seções com trechos (sem acento; frase de palavras seguidas pesa mais; o histórico de novidades fica
  atrás). As instruções do conector mandam usar a `ajuda` nas dúvidas de uso.
- 🔴 **No ar a API só recebe `api/`: o manual tem CÓPIA em `api/ajuda.html`.** Editou o manual? Copie:
  `Copy-Item web/public/ajuda.html api/ajuda.html`. `smoke_ajuda.py` falha na primeira checagem se divergirem.

## Foto do celular: sem o limite de 2 MB para quem envia (15/12/2026, 1.3.131, sem migração)
🔑 Pedido do dono: *"a foto do catálogo precisa mesmo ser limitada em 2MB? a cliente tira foto do celular, fica maior,
e ela precisa diminuir e depois importar — podemos aumentar ou diminuir a foto ao importar?"*. Resposta: os 2 MB
continuam sendo o que se GUARDA, mas quem envia não precisa mais se preocupar:
- **No navegador** (`api.upload`, vale para TODA tela que sobe arquivo): JPEG/HEIC acima de 2 MB é reduzido para
  1600 px / JPEG 85% antes de subir (`reduzirFotosGrandes` → `lib/imagem.reduzirFoto`). Sobe em segundos pelo 4G.
  PNG/WEBP não (o JPEG do canvas pintaria a transparência de preto) — fica para o servidor.
  ⚠️ `upload(..., { reduzir: false })` onde a resolução importa: a arte do vale (vai para o papel, 300 dpi).
- **No servidor** (`arquivos.ler_enviada`, a porta de todas as fotos de tela): no limite PADRÃO aceita até
  `LIMITE_FOTO_CELULAR` (15 MB) e reduz o que passa dos 2 MB com `fotos_por_link.preparar_imagem` (1200 px, JPEG — ou
  WEBP se transparente). Rotas com limite próprio (vale 8 MB, anexos do financeiro 8 MB, site) NÃO reduzem.
- Textos "até 2 MB" das telas (produto, ficha, empresa, patrimônio) trocados por "foto grande do celular é reduzida
  sozinha". O conector (base64) continua com 2 MB.
- Cobertura: `tests/smoke_foto_grande.py` (8; sem banco). ⚠️ A redução do navegador não tem teste automático.
