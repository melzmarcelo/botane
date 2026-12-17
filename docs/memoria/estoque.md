# Estoque

> Saldos, movimentos, ajustes, inventário e transferências entre lojas.
> Leia antes de mexer neste módulo.

## O que já existe

- 🔑 **Tarefas da equipe** (migração 172, 01/12/2026; etapas 2 e 3 de
  `docs/operacional-estudo.md`). Decisões do dono ("pode realizar as melhorias propostas"):
  celular de cada um, desfazer por 15 minutos, a equipe só pede compra, contagem cega por padrão.
  - 🔑 **`tarefa_envios`: uma linha por envio, na MESMA transação do lançamento.** Impede o envio
    em dobro, conta "O que eu fiz hoje" e guarda o que desfazer. Único por (pessoa, chave).
    - A mesma chave devolve a resposta gravada. Com OUTRO conteúdo, é 409 dizendo o que já foi
      gravado: devolver o resultado anterior mentiria. Envio recusado desfaz tudo e libera a chave.
    - ⚠️ Na tela, a chave mora COM o rascunho, no aparelho, e só troca quando se SABE se gravou.
      "Não se sabe" = sem resposta, 408, 5xx ou um 2xx ilegível (`envioIncerto`).
  - 🔑 **Desfazer é a exceção ao `estoque.ajuste`**, com travas: é da própria pessoa, tem menos de
    15 minutos, ela ainda tem a chave da tarefa, o que entrou continua lá e não há etiqueta
    impressa. É estorno (ou cancelamento da remessa). A produção da agenda volta com a
    quantidade PLANEJADA. Na transferência de vários, ou volta tudo ou nada.
  - 🔴 **Na transferência, a origem faz parte do item** e nunca é adivinhada: com saldo em mais de
    um local, a tela pergunta. Para outra loja, é uma remessa por local de origem.
  - **Contagem:** o número vai para o aparelho antes do servidor (`useFilaDaContagem`).
    `?enxuta=true` devolve só a linha gravada, e não a contagem inteira a cada número. Com
    `conferir` e `visto`, se OUTRA pessoa contou nesse meio-tempo é 409 (a tela completa segue
    trocando). "Terminei" (`inventario_terminos`) avisa quem tem `estoque.ajuste` e NÃO fecha.
    "Não tem" grava zero; "Pular" não grava.
  - **Tela simples:** só quando TODOS os papéis da pessoa têm a marca. ⚠️ Muda só o que se vê.
    Os quatro papéis "Equipe: …" nascem editáveis. Com o nome já usado pela casa, a migração não
    soma permissão nele.
  - ⚠️ Pedir compra não usa `/ordens-compra/lote`, que soma sozinho. Aqui quem decide é a pessoa.
  - 🔑 **Perda** tem tela e rota próprias (`/tarefas/perda`): local, motivo e o que aconteceu são
    obrigatórios, usa a chave de envio e se desfaz como as outras. **Nota** (`/tarefas/nota`) usa a
    rota de recebimentos, sem chave de envio (a foto não cabe no rascunho): quem barra a segunda
    é o 409 por número e fornecedor, e a tela pergunta se é outra entrega.
  - **Pedir** sugere também o que a EQUIPE pede, nos setores da pessoa, para quem não tem
    histórico. ⚠️ Vai só o produto: quanto e quem pediu continua restrito.
  - **Quantidade fora do comum** (10 vezes o costume) em Produzir, Transferir, Pedir e Perda. Em
    Transferir e Perda, o costume é a mediana de 90 dias, com pelo menos três lançamentos, e o
    estornado não conta. 🔴 **Contar não avisa, de propósito**: qualquer comparação daria uma pista
    do número esperado e quebraria a contagem cega.
  - Os relatórios acompanham: "Usuários e acessos" diz a tela (simples ou completa), e o de
    Produção abre no filtro da tela (equipe ou vendas).
  - Cobertura: `smoke_tarefas.py` e `verificar-tarefas.mjs`.
  - 🔴 **Não editar a 172 (nem a 169) depois de publicada**: o arquivo mudado é aplicado de novo. A
    172 recria os papéis "Equipe: …" que a casa apagou; a 169 devolve `producao.registrar`.
  - ⚠️ **Fora da `main` até o teste com duas pessoas da equipe** (decisão do dono, 01/12/2026). O
    roteiro do teste, o que não foi testado, os riscos da 172 e como juntar estão em
    [`docs/operacional-passagem.md`](../operacional-passagem.md).

- 🔴 **O que a tela mostra é o que ela envia** (migração 169, 01/12/2026). Em Ajustes, o local
  nascia no principal da loja. Com o produto em dois OUTROS locais, a lista passava a oferecer só
  esses, o navegador mostrava o primeiro (valor fora das opções) e o formulário enviava o
  principal. Provado na base local: mostrava CÂMARA FRIA e enviava ESTOQUE SECO, onde não havia
  saldo. Nada dava erro: negativo num local, sobra no outro.
  - 🔑 O valor do `<select>` é calculado (`localEscolhido`): fora das opções, é vazio e
    obrigatório. **O local só vem preenchido sem dúvida**: um local com saldo, ou um só na loja.
    Só a ENTRADA começa no principal. Trocar o produto zera o local, e as prévias de saldo e de
    custo esperam por ele.
  - ⚠️ As opções saem de "onde tem", e não de um filtro nos locais ativos: com o saldo só num
    local desativado, a lista ficava vazia e o campo obrigatório travaria a pessoa.
  - ⚠️ **Lançar sem saldo continua permitido**, de propósito: a tela avisa antes e a
    transferência avisa depois (`origem_negativa`).
  - ⚠️ Só aparece comparando a tela com o corpo do POST: `verificar-operacional.mjs` intercepta.

- 🔑 **A chave da tarefa basta para a tarefa, e sem custo** (169). `Contexto.ve_custo` (uma de
  `fichas.custos`, `estoque.saldos`, `estoque.ajuste` ou `estoque.custo`) e `sem_custo()`, em
  `seguranca.py`, zeram todo campo `custo…` da resposta. Valem na produção, na conta da receita,
  na saída e na perda, na contagem (com a diferença em reais) e na folha impressa.
  - **`GET /estoque/lancamentos-manuais`** no lugar de seis chamadas ao razão, que exige
    `estoque.saldos`. Sem essa chave, só os próprios lançamentos.
  - Onde o produto está e quanto tem: `/produtos/{id}/locais`, que já vinha sem custo.
  - Alertas e Início usam o mesmo filtro (`services/alertas.visiveis`), e cada número de "A casa"
    vem nulo para quem não abre a tela dele.
  - 403: "Seu acesso não permite fazer isto. Fale com o gestor (permissão: …)".
  - ⚠️ Ao fechar a contagem, a tela lia `valor`, e o servidor responde `diferenca_valor`.

- 🔑 **Alertas: vencidos e a vencer em quadros separados** (1.1.151, auditoria de 29/10/2026):
  "Vencidos — dar baixa" (só aparece se houver) e "Vencem nos próximos dias". O quadro único
  abria com lotes vencidos há 292 dias por cima do que vence amanhã. A rota é a mesma
  (`/alertas/vencimentos`); a divisão é na tela, por `dias_restantes`.

- 🔑 **Patrimônio mora em [`patrimonio.md`](patrimonio.md)** (1.1.143, migração 139): os bens um
  por item, plaqueta, manutenção. Está no menu de Estoque, mas **não escreve no razão** — o
  produto do tipo Patrimônio continua sendo quantidade aqui.

- 🔑 **O PAINEL de estoque** (`/estoque/painel`, 1.1.122, 22/10/2026, pedido do dono: *"algo assim
  [o painel de vendas] para o estoque … visão para [negativo e abaixo do mínimo], que ao clicar,
  vá para a listagem para poder tomar a melhor decisão … uma visão por produto … com gráfico e
  dados fáceis … uma visão de perdas … identificar os motivos"*). `services/painel_estoque.py`,
  rotas `GET /estoque/painel`, `/estoque/painel/produto/{id}` e `/estoque/painel/perdas`, chave
  `estoque.saldos` (não mostra nada que Saldos e o razão já não mostrem).
  - 🔑 **O número do cartão é o tamanho da lista** para onde ele leva: NEGATIVO é por PRATELEIRA
    (`/estoque?visao=prateleira&situacao=negativo` → `saldos?negativos=true`) e ABAIXO DO MÍNIMO é
    por PRODUTO, a soma da loja (`visao=produto&situacao=minimo` → `saldos-agrupados?abaixo_do_minimo`).
    As condições moram UMA vez (`painel_estoque.contagens`) e o alerta da tela inicial passou a
    usá-las, com o link já filtrado. ⚠️ Antes o alerta de mínimo contava PRATELEIRA (só as de saldo
    ≥ 0) e levava a Saldos inteiro: o número não era o de lista nenhuma.
  - ⚠️ Com a Situação escolhida, "só com saldo" não corta: o zerado abaixo do mínimo é o que mais falta.
  - **Abaixo do mínimo**, ordenado pelo que acaba primeiro: consumo/dia (líquido dos últimos 30
    dias: venda, produção, consumo interno e perda — transferência, ajuste e conversão NÃO são
    consumo), "acaba em" (nulo sem consumo, nunca infinito), o custo de repor e de quem comprar
    (ou "a casa produz", para o PARA_ESTOQUE).
  - **Parado**: saldo > 0 e nenhuma saída de consumo há 60 dias (`DIAS_PARADO`).
  - ⚠️ **"Valor em estoque" conta o INATIVO com saldo** (como o CMV) e o cartão diz quanto; a
    quebra por categoria tem a linha "Produtos inativos" para as barras somarem o cartão — medido
    na base local, R$ 97 mil no cartão contra R$ 15 mil nas barras antes disso.
  - **Por produto**: a série é o saldo ao FIM de cada ponto pela fotografia do razão — o último da
    corrente (`coalesce(ordem_cadeia, id)`), acompanhado numa passada porque o conjunto só cresce.
    Barras de entradas e saídas com o ESTORNO desfazendo o original (senão discordam do "por
    tipo", que é líquido). O último ponto tem de ser o saldo de hoje — a suíte cobra.
  - **Perdas** (`SAIDA_PERDA`): LÍQUIDAS de estorno, como `cmv._soma_movimentos` — o estorno entra
    na data dele, com motivo/produto/prateleira do ORIGINAL. Por motivo (`id_motivo=0` = sem
    motivo), setor (o da prateleira, senão o do produto — a regra do CMV por setor), categoria,
    prateleira, origem (Ajustes, etiqueta, remessa) e produto; clicar filtra. 🔑 Ao lado, a
    **falta da contagem** (`AJUSTE_INVENTARIO_SAIDA`): é perda sem nome, e quando ela passa da
    registrada o problema não é o desperdício conhecido. E a perda como % de tudo o que saiu.
  - ⚠️ Produto com toda a perda estornada não conta em "produtos" (o total é o tamanho da lista).
  - Gráficos em SVG à mão (`estoque/painel/graficos.tsx`): o saldo em DEGRAU (nível, não evento),
    entradas para cima e saídas para baixo. Reaproveita `BarrasDeitadas`/`GraficoBarras` e
    `periodo.ts` do painel de vendas.
  - Cobertura: `smoke_painel_estoque.py` (44, cenário conferido à mão no cabeçalho) e
    `verificar.mjs` (cartões, o cartão de negativos = a lista, as abas).

- 🔑 **A contagem só nasce em local DA LOJA** (06/10/2026, bateria de duas lojas).
  `POST /inventarios` conferia só se o local existia: com a matriz no seletor e uma prateleira
  da filial no filtro, a contagem nascia como da matriz apontando para um local alheio. Agora é
  404, como local que não existe. ⚠️ Pelo número, vale a regra de 29/09: abre e fecha quem
  enxerga a loja da contagem, e o ajuste é lançado na loja DELA.

- 🔑 **O local do movimento tem de ser da loja que lança** (05/10/2026, achado pela bateria de
  duas lojas, `tests/smoke_duas_lojas.py`). Ninguém conferia: com a matriz no seletor e o id de
  uma prateleira da filial no corpo, `POST /estoque/entradas` devolvia 201 e o movimento nascia
  como da MATRIZ, num local que não é dela. O saldo da matriz subia, o custo médio dela se
  misturava com a compra alheia, e a prateleira da filial ganhava uma linha de saldo de outra
  loja — que nenhuma tela das duas mostra inteira. Uma única entrada errada derrubou 28
  checagens em cascata (custo, ficha, produção, remessa, CMV das duas e da empresa).
  ⚠️ **A trava mora em `estoque.lancar`, não em cada rota**: todo movimento passa por ali
  (entrada, saída, ajuste, produção, venda, inventário, as duas pontas da remessa — cada ponta
  com a loja dela). Uma checagem por rota deixaria a próxima rota nova de fora. 400 com a frase
  que manda usar a transferência entre lojas.
  ⚠️ **A história inteira das duas lojas tem suíte própria** (`smoke_duas_lojas.py`): compra,
  ficha, produção, venda, remessa, CMV por loja e da empresa, fechamento, inventário, nota e
  precificação, com os números conferidos à mão no cabeçalho. Mede a matriz por DIFERENÇA.

- 🔑 **Perda com `origem_tipo = 'ETIQUETA'`** (28/09/2026): o descarte pela etiqueta lança
  `SAIDA_PERDA` pelo `lancar`, saindo do lote da produção quando ele cobre a quantidade. Ver
  [`etiquetas.md`](etiquetas.md).

- 🔑 **"Quais são as provisórias?" não tinha resposta** (01/09/2026, pedido do dono). A saída
  que não acha saldo sai por um custo **estimado** e a linha nasce marcada no razão — mas com
  centenas de movimentos a etiqueta só ajuda quem já está olhando para a linha certa. Cada uma
  delas é **uma entrada que ninguém lançou**, e deixa o CMV torto até ser lançada.
  `?apenas_provisorios=true` no razão, caixinha **"só custo provisório"** na tela.
  ⚠️ **Caixinha, não mais um valor no seletor de Movimento**: não é um TIPO de movimento — é
  uma marca que qualquer saída pode ter. Dentro daquela lista pareceria excludente das outras.
  ⚠️ **Lista vazia é a BOA notícia**, e a tela diz isso ("não há entrada faltando"): o
  "nenhum movimento com esses filtros" de sempre faria parecer que o filtro não funcionou.
  ⚠️ **E a lista precisa dizer o que FAZER** — ela é de saídas esperando uma entrada, não de
  erros a corrigir no razão, que é append-only.
  ⚠️ **O ARQUIVO aceita o mesmo filtro**, e ganhou a coluna "Custo provisório" — filtro que
  existe num lado só recria a divergência que o razão exportado existe para não ter. A coluna
  vem **vazia** quando o custo é firme, e não "não": ela é um alerta, e 600 "não" ao lado de 3
  "sim" escondem os três.
  🔑 **Nasceu daí o primeiro filtro de SIM OU NÃO da janela de exportação** (`tipo: "sim_nao"`).
  ⚠️ E `False` sai do que vai para a auditoria **por identidade** (`v is not False`): registrar
  `provisorio: false` em toda exportação é ruído, mas `v not in (None, [], "", False)` levaria
  junto o `dias=0`, que é filtro legítimo — em Python `0 == False`.

- 🔑 **E o razão NÃO filtrava por loja** (01/09/2026). `GET /estoque/movimentos` não tinha
  `id_unidade` no `WHERE` — enquanto o CSV do razão sempre teve. Com duas lojas a tela
  misturava os movimentos das duas e o arquivo baixado trazia só os desta: a divergência exata
  que aquele endpoint documenta querer evitar. Medido na base local: 22 linhas de outras lojas
  numa página de 500. É a mesma dívida que vendas, inventários e locais já pagaram — **toda
  lista de coisa que tem `id_unidade` nasce com ela**, e ela só aparece no dia em que a segunda
  loja existe.

- **O razão filtra por período, produto, tipo e local** (20/08/2026): `GET /estoque/movimentos`
  ganhou `inicio`/`fim`/`busca` (os mesmos nomes do CSV) e a tela ganhou a barra de filtro com
  paginação de 100 por `X-Total`. ⚠️ `fim` é dia **cheio** (`< fim + 1`): `<= fim` cortaria o que
  foi lançado às 14h do próprio dia, porque `data_movimento` guarda data e hora. O CSV aceita os
  mesmos filtros — filtrar na tela e baixar outra coisa faria quem conferisse achar que um dos
  dois mente. Os rótulos dos tipos saem de `GET /estoque/tipos-movimento`, não de uma lista
  copiada no front.

- ⚠️ **Produto ATIVO sem unidade de estoque também devolvia 500.** A trava é do banco
  (`ck_produto_rascunho`) e é a certa — quantidade sem unidade não decide custo nenhum —, mas
  vazava como "Internal Server Error" para quem cadastrava um prato sem escolher unidade.
  Virou 400 com frase, e a saída ("salve como rascunho") vai junto. ⚠️ Ao adicionar validação
  que consulta uma coluna, **o `SELECT` do "antes" no PUT precisa trazê-la**: sem `um_estoque`
  ali, um PUT que só mudava o preço levava 400 sem ter tocado no assunto.

- **Filtrar ≠ escolher** (`FiltroCadastro`): nos saldos e no razão o texto continua filtrando
  solto ("café" traz os cinco), e a **lupa FIXA** um produto — que vira etiqueta com ×, para
  ninguém achar que a lista está curta por acaso. Fixado manda `id_produto`; texto manda
  `busca`. Na **contagem de inventário** o filtro é só texto e local: a lista já está na tela e
  é ela que se percorre — abrir janela para escolher um item seria perder a contagem de vista.
  ⚠️ O impacto previsto soma **todos** os itens, nunca os filtrados.

- **A contagem tem tela própria, feita para o celular** (`/inventario/[id]`, 21/08/2026):
  quem conta anda pela despensa com o telefone, e uma tabela de dez colunas não serve na mão.
  Cada produto é um cartão; o progresso fica grudado no topo; há filtro "só o que falta".
  ⚠️ **Grava item a item, no blur** — contagem que só existe na tela até um "salvar tudo" no
  fim é contagem que se perde. ⚠️ A **unidade é escolhível** (migração 019), com a de estoque
  por padrão: quem conta conta caixa, e converter de cabeça é onde o erro entra. `qtd_contada`
  segue na unidade de ESTOQUE (é ela que o fechamento compara); `qtd_informada`/`um_informada`
  guardam o que foi digitado, senão ninguém sabe depois que 36 eram 3 caixas de 12.

- **Contagem cega** (`inventarios.cega`, migração 020): opção ao abrir o inventário. Ver o
  saldo esperado transforma a contagem em conferência — a pessoa lê 12, olha a prateleira e
  escreve 12. ⚠️ O esconderijo é no **servidor**: enquanto ABERTO, `qtd_sistema`, `diferenca`,
  `custo_medio` e `diferenca_valor` saem `null` para todos, e a folha CSV perde as colunas.
  Esconder só na tela deixaria o número no JSON e no papel impresso. Ao fechar, tudo aparece.

- **Consultar e lançar são telas separadas** (21/08/2026): entrada, saída, perda e
  transferência eram quatro botões no cabeçalho de `/estoque`, que é onde se CONSULTA.
  Viraram **Estoque ▸ Ajustes** (`/ajustes`): escolhe-se o tipo e o formulário se molda a ele.
  Depois de lançar o formulário **fica aberto e limpo** — quem ajusta um item ajusta o
  próximo. ⚠️ O item de menu aceita **lista** de chaves (`chave: string | string[]`): Ajustes
  serve a quatro permissões e quem só tem a de perda também precisa chegar nele.

- ⚠️ **Produto sem `um_estoque` NÃO entra no razão** (`lancar_nota`). Quantidade sem unidade é
  número sem significado — "3" de champignon não diz se são três bandejas ou três quilos —, e o
  custo médio que sair daí contamina ficha, CMV e a próxima compra. O catálogo do Omie cria
  rascunho sem unidade de propósito (a sigla do fornecedor pode não existir na casa); é no
  lançamento que a dívida é cobrada, e a recusa **nomeia todos** os produtos de uma vez.

- 🔑 **Transferência ENTRE LOJAS: dois movimentos ligados, cada um na sua loja** (31/08/2026,
  decisão do dono). `transferir` recebia UMA loja e dois locais: escolhendo um local da outra,
  o razão gravava saída e entrada sob a loja de quem estava na tela — o saldo das duas ficava
  errado e **nada denunciava**. Agora cada lado é lançado na loja do seu próprio local.
  🔑 **O custo ATRAVESSA a fronteira**: a entrada usa o `custo_unitario` que a saída apurou (o
  médio da origem). É isso que faz a origem perder exatamente o valor que o destino ganha.
  ⚠️ **Quem não enxerga a loja não empurra mercadoria para dentro dela** — a transferência toca
  DUAS, e mandar para uma loja que a pessoa não vê seria mexer num estoque que ela não pode nem
  consultar. Validado com o mesmo `ve_unidade`.
  ⚠️ **`/locais?todas_lojas=true` nasceu por causa disso**: o destino pode ser a prateleira da
  outra loja, e `/locais` tinha acabado de passar a filtrar pela atual. O nome da loja vem
  junto, senão a lista mostraria dois "Estoque".
  🔑 **E a remessa ENTRA na apuração como compra do destino e compra negativa da origem.**
  Dentro de uma loja a transferência se anula e por isso nunca contou como compra; entre lojas
  ela NÃO se anula — o destino recebe mercadoria que não comprou (CMV **negativo**) e a origem
  perde mercadoria que não vendeu (CMV inchado). Quem mostrou foi a TELA da rede: a filial que
  só recebeu uma remessa aparecia com **CMV de −R$ 160,00**. Somando de um lado e subtraindo do
  outro, as duas fecham e o total da rede não muda.
  ⚠️ **E isso quebrou a identidade "a soma dos grupos é o CMV do período"** em R$ 1.120,00: o
  relatório por grupo não conhecia a remessa. Ela entrou em TRÊS lugares da consulta — a coluna
  de compras, a expressão do **CMV** (esquecê-la ali manteve a diferença na primeira tentativa)
  e o `HAVING`, senão um grupo cujo único movimento fosse uma remessa sumiria da lista.
  ⚠️ A checagem do CMV da filial tem folga de **um centavo**: o custo unitário tem 6 casas e a
  conta encadeia entrada, saída e estoque — o resíduo é de milionésimos de real.

- 🔑 **A remessa: entre lojas a mercadoria leva TEMPO no caminho, e agora alguém confere na
  chegada** (migração 047, `services/transferencias.py`, tela **Estoque ▸ Remessas entre
  lojas**, 31/08/2026, pedido do dono). Saída e entrada eram gravadas na mesma transação: o
  carro saía hoje e chegava amanhã, e a filial já aparecia com o produto na prateleira. Pior,
  **quem recebia não conferia nada** — chegando menos, a diferença só apareceria na contagem
  seguinte como *ajuste de inventário*, que é exatamente onde a diferença some sem nome.
  🔑 **A decisão difícil não é a tela, é de QUEM É O VALOR no caminho.** Dar baixa no envio e
  entrada só no recebimento faria o valor **desaparecer das duas lojas** nesse intervalo,
  inflando o CMV da origem — um buraco que nenhum relatório explicaria. Por isso **o envio não
  escreve no razão**: a quantidade continua contando no estoque da ORIGEM, marcada como em
  trânsito, e os dois movimentos nascem juntos no recebimento, como sempre nasceram. A
  identidade `inicial + entradas − saídas = final` continua fechando nas duas em qualquer data
  de corte, e o dinheiro nunca fica sem dono.
  ⚠️ **Dentro da MESMA loja nada muda** — prateleira para prateleira alguém carrega a caixa.
  Continua imediata, e `POST /estoque/transferencias` é quem **ramifica**: mesma loja lança na
  hora, lojas diferentes criam a remessa. A frase de sucesso vem do servidor porque as duas
  coisas são diferentes, e escrevê-la no navegador seria repetir a regra lá.
  🔑 **O que não chegou vira PERDA na ORIGEM, não sobra de saldo.** A mercadoria saiu da
  prateleira do mesmo jeito; transferir só o que chegou deixaria a origem com um saldo que ela
  não tem, e a contagem seguinte cobriria o buraco como ajuste anônimo. Como perda ela tem
  nome, dono e uma linha própria no CMV de quem mandou. O recebimento parcial pede o motivo.
  ⚠️ **Nulo e zero são afirmações diferentes** em `qtd_recebida`: nulo é "ainda não conferido"
  (e, no corpo do recebimento, "chegou o que foi mandado" — o caso comum não se digita); zero é
  "conferi e não veio nada".
  ⚠️ **O custo é o do RECEBIMENTO, não o do envio.** A mercadoria foi da origem até chegar,
  então quem responde por ela é o médio da origem no dia em que ela sai de lá. Congelar no
  envio criaria um terceiro número, que não seria nem de quem mandou nem de quem recebeu.
  🔑 **Os dois movimentos apontam UM PARA O OUTRO, não para a remessa** — e isso quase virou um
  defeito calado. `_transferencia_entre_lojas` acha o outro lado com
  `JOIN estoque_movimentos o ON o.id = m.origem_id` para saber se a mercadoria atravessou a
  fronteira; pôr ali o id da remessa faria o JOIN cair num movimento QUALQUER de mesmo número, e
  o CMV das duas lojas passaria a depender de uma coincidência de numeração. Quem liga o
  movimento à remessa é `transferencia_itens`. Pela mesma razão a perda usa
  **`origem_tipo = 'REMESSA'`**: naquele vocabulário `origem_id` é um movimento, e aqui não há
  outro lado.
  ⚠️ **Cancelar não estorna nada, porque nada foi lançado** — é a vantagem silenciosa deste
  desenho, e a frase diz isso: quem cancela espera ter de consertar o razão. Depois de recebida
  não há cancelamento, só estorno dos movimentos.
  🔑 **Quem recebe é o DESTINO, e a pergunta é a LOJA ATUAL — não `ve_unidade`.** A primeira
  versão usou a visibilidade, e o administrador vê todas: com ele a trava **não travava nada**, e
  quem despachou daria entrada na outra loja sem ninguém ter conferido — que é o processo inteiro
  que o recebimento existe para impedir. A loja atual é a do seletor do topo. A frase nomeia a
  loja e manda trocar, senão um 403 seco deixa a pessoa procurando permissão que ela já tem.
  ⚠️ **`estoque.transferencia_receber` é a chave NOVA, não a de enviar** — quem transferia ontem
  continua transferindo e ganha o recebimento de graça. Invertida, o deploy tiraria de todo mundo
  uma coisa que já fazia. Mesma escolha do inventário (045).
  ⚠️ **A lista mostra os DOIS lados da loja atual** — o que ela mandou e o que ela espera.
  Filtrar só pela origem esconderia da filial justamente a remessa que ela precisa receber; a
  etiqueta "a receber" é que separa as duas.
  ⚠️ **O saldo da origem DIZ quanto já está na estrada** (`em_transito` em `/estoque/saldos`).
  Sem isso o "continua contando" vira armadilha: quem olha o saldo da matriz vê mercadoria que
  já está no carro e despacha de novo. Vem de **uma consulta só**, casada em memória — 200 linhas
  por página contra um punhado de remessas abertas, e correlacionar cobraria o preço em toda
  listagem de saldo por causa de um caso que quase sempre vem vazio.
  ⚠️ O item de menu só aparece **com mais de uma loja**: numa casa só, remessa não existe.

- 🔑 **O açúcar em vários setores: o local ganhou um SETOR** (migração 051, 01/09/2026, processo
  descrito pelo dono). O fluxo real: o açúcar entra no **Estoque Central**, e de manhã cada
  setor leva um pacote para o seu canto — Bar, Confeitaria, Cozinha, Cafeteria. Durante a
  semana cada um gasta do que pegou; no fim, **cada setor conta o seu estoque**.
  🔑 **O que ele chama de "setor" nesse fluxo é, no vocabulário do sistema, um LOCAL** — o teste
  é o comportamento: guarda mercadoria, recebe transferência e é contado num inventário próprio.
  Modelando assim, a transferência da manhã, o inventário por setor e o saldo por setor
  funcionam com o que **já existe** — e o "um produto pode ter vários setores" deixa de ser
  problema: ele não precisa de vários setores, ele tem **saldo em vários locais**
  (`estoque_saldos` é por local).
  ⚠️ **NULO é resposta legítima e é o padrão**: o Estoque Central não pertence a setor nenhum,
  ele serve a todos. Exigir setor em todo local obrigaria a inventar um para a despensa, e setor
  inventado suja o relatório que a coluna existe para melhorar.
  ⚠️ `ON DELETE SET NULL`: apagar um setor não pode levar junto a prateleira, que guarda saldo e
  razão. Perder a classificação é o custo certo; perder o local, não.
  🔑 **A produção passou a sair de ONDE SE PRODUZ** (`estoque._de_onde_sai`). Sem isso, o pacote
  que a Confeitaria pegou de manhã nunca baixava, e a contagem do fim da semana acusava uma
  sobra que não existe.
  ⚠️ **Mas só quando há saldo lá** — e a reserva não é conveniência. A regra anterior (cada
  insumo sai do local DELE) existe por um caso igualmente real: uma receita usa leite da câmara
  e café do seco ao mesmo tempo. Forçar tudo no local de quem produz faria a saída bater num
  lugar por onde o insumo nunca passou, com saldo negativo e **custo provisório contaminando o
  custo do prato** — que é justamente o número que a produção existe para apurar. A ordem é: o
  local de quem produz primeiro, o local do produto como reserva.
  ⚠️ **Pergunta pelo SALDO do dia, não pelo cadastro**: se a Confeitaria tem açúcar, sai de lá;
  se acabou no meio da tarde, sai do central. Decidir pelo cadastro faria a produção falhar
  justamente no dia em que o pacote da manhã acabou.
  ⚠️ **A folha da previsão resolve o local do MESMO jeito.** Prever com outra regra seria prever
  outra coisa: ela diria que falta açúcar no central enquanto a produção o tiraria da
  Confeitaria, e quem lesse iria comprar o que já tem.
  🔑 **`GET /estoque/saldos-agrupados`, e a tela escolhe a granularidade**: prateleira ("onde
  está" — o que quem conta precisa), produto ("quanto a loja tem" — o que quem compra precisa)
  e empresa. Um seletor, não duas caixinhas: duas fariam quatro combinações, duas delas sem
  sentido. ⚠️ O corte por setor ali é pelo setor do **LOCAL**, não pelo do produto — a pergunta
  é "o que a Confeitaria tem na mão", e quem responde é onde a mercadoria está.
  🔑 **E o CMV por setor passou a sair do LOCAL do movimento** (02/09/2026), fechando o
  desenho. Enquanto ele agrupava por `produtos.id_setor` — um setor só —, **todo o consumo de
  açúcar era atribuído a um deles**, e a resposta para *"a confeitaria está pesando mais que o
  bar?"* era ficção. Quem sabe de onde a mercadoria saiu é o MOVIMENTO, e ele guarda `id_local`
  desde sempre.
  🔑 **O grão da conta virou `(produto, LOCAL)`, e é isso que preserva a identidade.** Somar é
  associativo: agregar no grão fino e enrolar depois pelo grupo dá exatamente os mesmos totais
  que agregar por produto — então `categoria` e `grupo`, que são atributos do PRODUTO, **não
  mudam um centavo**, e *a soma dos grupos fecha com o CMV do período* continua valendo. Era o
  risco inteiro da mudança, e a suíte cobra as duas coisas.
  ⚠️ **A reserva é o setor do PRODUTO, não "Sem setor"**: o Estoque Central não pertence a setor
  nenhum, e sem a reserva toda casa que ainda não classificou as prateleiras veria o relatório
  inteiro virar uma linha só. Quem não configurou nada continua vendo exatamente o que via.
  ⚠️ **A checagem afirma a PROPRIEDADE, não um número calculado de cabeça.** A primeira versão
  esperava R$ 11,00 da saída do central e esqueceu que a ENTRADA de lá também é compra — o CMV
  daquele pedaço é `20 − 15 = 5`. O que importa provar é que o movimento engordou a linha do
  setor do produto em vez de criar uma linha "Sem setor".

- 🔑 **As prateleiras do produto entram no CADASTRO** (`GET/POST/DELETE /produtos/{id}/locais`,
  cartão "Onde este produto fica", 02/09/2026, pedido do dono). O cadastro só tinha o local
  **padrão** — aquele por onde o produto ENTRA. Os demais só passavam a existir na primeira
  transferência: o canto do Bar não existia até alguém levar o primeiro pacote para lá. Não
  havia como preparar a casa antes de operar, nem como ver de relance em quantos cantos o mesmo
  açúcar mora, com quanto e a que custo em cada um.
  🔑 **Não há tabela nova, e a razão é que ela já existe**: `estoque_saldos` É a relação
  `(loja, local, produto)`, e uma linha com quantidade **ZERO** diz exatamente *"mora aqui,
  vazio no momento"* — que é o que faltava poder declarar. Uma segunda tabela para dizer a
  mesma coisa daria duas versões da mesma verdade, e elas divergiriam no primeiro movimento.
  Acrescentar é o `INSERT ... ON CONFLICT DO NOTHING` que `_travar_saldo` já fazia.
  ⚠️ **Declarar NÃO lança nada no razão** — e a suíte cobra isso contando os movimentos antes e
  depois. A prateleira passa a existir vazia, pronta para receber a transferência e para entrar
  na contagem; se declarar movimentasse, o cadastro estaria inventando estoque.
  ⚠️ **Tirar só com a prateleira VAZIA** (409 com frase que diz o quanto tem e o que fazer).
  Apagar a linha de um produto com mercadoria ali faria o saldo sumir da vista sem um movimento
  explicando — e o razão é a única memória do custo. Quem quer esvaziar transfere ou lança a
  saída; aí a linha fica em zero e pode sair.
  ⚠️ **O razão da prateleira FICA depois de ela sair do cadastro.** Tirar o local é cadastro,
  não correção de movimento — `estoque_movimentos` é append-only, e o que aconteceu lá aconteceu.
  ⚠️ **Repetir responde 200, não 201.** Nada foi criado, e dizer 201 ali afirmaria que sim; a
  frase diz qual dos dois casos foi ("passa a ser" / "já era").
  ⚠️ **Sai da loja ATUAL**: prateleira é da loja, e somar as duas no cadastro mostraria dois
  "ESTOQUE" sem dizer de quem é cada um. O setor da prateleira vem junto — é ele que separa o
  canto da Confeitaria do estoque geral.
  ⚠️ O custo médio e o valor pedem **`estoque.saldos`**, como na ficha: são dados de ESTOQUE, e
  não passam a ser de cadastro por estarem na tela do produto.
  ⚠️ E o cartão só aparece para quem **controla estoque** — produto que não controla não tem
  prateleira nenhuma.
  🔑 **O cartão aparece TAMBÉM na tela de CRIAR** (02/09/2026, pedido do dono). A primeira
  versão o escondia ali, com a justificativa de que o produto não tem id e a linha de saldo não
  teria para onde apontar. Só que é EXATAMENTE ali que a pessoa está decidindo onde o produto
  vai morar — e o dono queria justamente "não precisar criar o local só na transferência". As
  prateleiras escolhidas ficam no estado e sobem logo depois do `POST /produtos`, com prévia da
  lista montada. **É o mesmo caminho da foto da ficha**, e pela mesma razão: campo que não
  aparece na hora do cadastro é campo que a pessoa conclui que não existe.
  ⚠️ **Falhar ao gravar as prateleiras NÃO é "não foi possível salvar"**: o produto já existe
  daquele ponto em diante, e a frase genérica mandaria cadastrar tudo de novo — criando um
  segundo cadastro do mesmo item. A mensagem diz quantas não foram e onde acrescentá-las.
  ⚠️ **Na criação a tabela não mostra saldo, custo nem valor**: não há nenhum, e uma coluna de
  zeros afirma que há.

- ⚠️ **Identidade que soma a lista INTEIRA precisa varrer a lista inteira** (02/09/2026). A
  checagem da conciliação do estoque da rede pedia `limite=1000`, que é o **teto** do endpoint:
  assim que a base passou de mil produtos com saldo, ela lia 1.000 de 1.065 e acusava a conta de
  não fechar — um defeito que só existia no teste, e que apareceria sozinho num dia qualquer,
  longe de qualquer commit. Agora ela **pagina** até acabar. É a mesma família do "relatório
  cortado no topo esconde o registro que se procura".

- 🔑 **O estoque da EMPRESA: `GET /estoque/saldos-rede`** (01/09/2026, pedido do dono). A tela
  da rede dizia quanto **VALE** o estoque da empresa e não dizia **de quê** — para conferir um
  item era preciso trocar de loja no seletor e somar de cabeça, que é exatamente a conta que a
  visão consolidada existe para evitar. Interruptor **"somar todas as lojas"** na aba de saldos
  de `/estoque`, só com mais de uma loja.
  ⚠️ **A linha vira o PRODUTO e a prateleira sai.** Agrupar por local devolveria a mesma lista
  de sempre, só que mais longa; onde ele está vem em `por_loja`, uma coluna por loja. O filtro
  de local **some** da barra nesse modo — seletor que não corta nada é promessa falsa.
  🔑 **O custo médio da rede é PONDERADO, nunca a média dos médios.** Matriz com 10 kg a R$ 40 e
  filial com 1 kg a R$ 52 dão **R$ 41,09**, não R$ 46 — a média simples daria o mesmo peso ao
  estoque grande e ao pequeno. É a mesma lição do food cost da rede.
  🔑 **Só as lojas que a pessoa ENXERGA entram na soma**, e essa é a trava que mais importa
  aqui: somar uma loja que ela não pode consultar entregaria pelo **total** justamente o que o
  `ve_unidade` esconde — e o total é o pior lugar para vazar, porque nada na tela denuncia um
  número maior do que devia. `smoke_lojas_do_usuario` cobra que quem só vê a filial some só a
  filial, na quantidade **e** no valor.
  ⚠️ **Transferência em trânsito não aparece**: entre lojas ela é movimento INTERNO da rede, a
  mercadoria continua contando na origem e o total não muda. Mostrá-la sugeriria que parte do
  estoque da empresa está fora dela.
  ⚠️ **Traço, não zero**, na coluna de uma loja sem aquele produto: "não tem linha aqui" e "tem
  zero" se leem igual e só o segundo é um saldo.
  ⚠️ **O relatório `saldos-rede` some do catálogo com uma loja só** — ali ele é o de sempre com
  uma coluna a mais, e oferecer os dois lado a lado faria escolher entre duas versões da mesma
  coisa. As lojas visíveis chegam ao montador por `_com_as_lojas`, num parâmetro `_lojas` com
  underscore: é INTERNO, não um filtro que a janela oferece — `exportacao_catalogo` não conhece
  `ve_unidade`, e resolver a lista lá dentro somaria o que a pessoa não pode ver.
  ⚠️ **O total do cartão de saldos somava a PÁGINA e se chamava "valor em estoque"** — a mentira
  que a casa já pagou noutra tela. Agora o rótulo diz qual das duas coisas é: "valor nesta
  página" quando há mais de uma.
  ⚠️ **A rede com ZERO daquele item derrubava a lista INTEIRA com 500.** O custo médio da rede
  é uma divisão pela quantidade — com o saldo zerado ele não existe —, e o modelo de resposta
  exigia `float`. O caminho é o comum (desmarcar "só com saldo"), e o que morria era a resposta
  da PÁGINA, não daquela linha: a tela ficava vazia sem dizer por quê. Agora ele é **nulo**, e
  a tela mostra traço — zero não serve, porque "não custa nada" e "não há nada para custar" se
  leem igual e só o primeiro é um custo.
  🔑 **O painel da rede e a lista consolidada NÃO fechavam, e nada dizia por quê**
  (`GET /estoque/saldos-rede/inativos`, 01/09/2026). Medido na base local: o painel dizia
  R$ 34.893,38 e a lista somava R$ 9.984,88 — **R$ 24.908,50 em 162 produtos INATIVOS que ainda
  têm saldo**. As duas regras estão certas e são antigas: o painel soma `estoque_saldos` inteiro
  (tirar o inativo do estoque final inflaria o CMV) e a lista de saldos filtra por ativo desde
  sempre, aqui e na visão de uma loja só. O que mudou é que passou a existir uma tela que
  **promete explicar** aquele total — e explicava menos de um terço dele. Agora a lista diz
  quanto ficou de fora, com a caixinha para incluí-los; com ela marcada os dois fecham ao
  centavo, e a suíte cobra essa identidade.
  ⚠️ **O aviso segue os MESMOS filtros da lista** — busca, produto e "só com saldo". Número que
  responde por outro recorte é pior que número nenhum: diria "e mais R$ 24 mil" com um produto
  só na tela. Por isso ele é do servidor, não uma conta escrita na tela.
  ⚠️ **E só as lojas que a pessoa enxerga**, como a lista: o aviso é um TOTAL, e total é o pior
  lugar para vazar — nada nele denuncia um número maior do que devia.
  ⚠️ **Endpoint próprio em vez de mais um cabeçalho.** `X-Total` é o padrão da casa para isso,
  mas ele passa por `api.listar`, que serve a TODA lista do sistema: alargar o contrato dele
  por causa de uma tela sairia caro em todas as outras. ⚠️ A mesma divergência existe entre
  `/inicio` e `/estoque` numa loja só — lá continua sem aviso, de propósito, porque ali a lista
  nunca prometeu explicar o painel.

- 🔑 **A visão da REDE** (`GET /inicio/rede` + tela `/rede`, 31/08/2026). Toda outra tela
  responde por UMA loja, e está certo: quem opera opera numa de cada vez. Mas o dono de duas
  não tinha onde ver as duas — e somar de cabeça dois food costs de bases diferentes é a conta
  que ninguém faz certo.
  ⚠️ **Roda a MESMA `apurar` de cada loja, uma por vez** — nunca uma consulta nova que soma
  tudo. Uma segunda implementação divergiria no primeiro caso de borda (ciclo diferente, grupo
  fora do CMV configurado só numa delas), e o consolidado passaria a discordar do painel de
  cada uma. Assim, **se a soma não bate, o erro está numa das partes**.
  🔑 **O food cost da rede se RECALCULA, não se soma**: média de percentuais dá o mesmo peso à
  loja que vendeu R$ 100 mil e à que vendeu R$ 5 mil — e erra justamente para quem tem uma
  grande e uma pequena, que é o caso de quem abre a segunda. A tela diz isso, porque quem
  confere com a calculadora acharia outro número.
  ⚠️ **Cada loja declara o SEU período** (uma pode fechar por semana e a outra por mês), e a
  tela avisa quando eles diferem. ⚠️ Só as lojas que a pessoa ENXERGA entram, e sem
  `cmv.painel` a tela não abre.
  ⚠️ **O item de menu só aparece com MAIS DE UMA loja** (`soComVariasLojas`): com uma só, a
  visão da rede é o Início repetido, e item de menu que leva a tela redundante ensina a
  ignorar o menu.

- 📄 **O estudo da SEGUNDA LOJA está em [`docs/segunda-loja.md`](docs/segunda-loja.md)**
  (30/08/2026), com a ordem aprovada. 🔑 O achado que manda: **`custos.custo_do_insumo` faz a
  média de `estoque_saldos` sem filtrar `id_unidade`** — com duas lojas, o insumo que uma
  comprou a R$ 40 e a outra a R$ 52 passa a valer R$ 45,30 nas duas, contaminando ficha, CMV
  teórico, margem e food cost. É silencioso, e o custo do item de venda é CONGELADO: o erro
  fica gravado. Também não há transferência entre lojas, e a loja nova nasce sem local.

- ⚠️ **O alerta de mínimo se divide em dois**: `estoque.minimo` (compra-se) e
  `producao.agendar` (a casa produz — aponta para a agenda, não para o estoque). Alerta que
  aponta para o lugar errado é alerta que ninguém segue. Há também `producao.atrasada`.

- ⚠️ **A produção baixa cada insumo do local DELE** (`id_local_padrao`), não do local
  informado no lançamento — uma receita usa leite da câmara e café do seco ao mesmo tempo.
  Achado pelo `cenario_cafeteria.py` em 24/08/2026: a saída batia num local sem saldo, o razão
  registrava a baixa por onde o insumo nunca passou (com **custo provisório**) e o saldo do
  lugar certo continuava cheio. O produzido também entra no local dele.

- ⚠️ **VENDER É SAIR DO ESTOQUE** (24/08/2026): a importação de venda lança `SAIDA_VENDA`
  para todo produto que `controla_estoque` — não só para o `NA_HORA`. Antes, o que era
  PARA_ESTOQUE (ou revenda) continuava na prateleira do sistema depois de vendido: o **CMV
  real saía subestimado** e a primeira contagem cobria o buraco inteiro como "ajuste de
  inventário", que é onde a diferença some sem nome. Cancelar a venda **estorna** os
  movimentos — cancelar sem devolver deixaria o produto fora da prateleira e fora do caixa.

- **FEFO (19/08/2026):** a saída de produto com `controla_lote` **escolhe o lote sozinha** —
  o que vence antes sai antes, quebrando em vários lotes se preciso (`_consumir_fefo`).
  Sem validade fica no fim da fila. ⚠️ **Lote nunca barra a operação**: a soma dos lotes pode
  ser menor que o saldo (o campo é opcional na entrada) e o que falta sai como "sem lote" —
  quem manda no saldo é o razão, lote é camada de controle. ⚠️ O **estorno espelha os lotes do
  movimento original** (`_lotes_espelho`), nunca o FEFO — senão devolveria ao lote errado.
  Antes disso a saída não baixava `estoque_lotes`: o saldo por lote só crescia e **o alerta de
  vencimento mentia**.

- **`services/estoque.py` é a única porta de escrita no razão.** `lancar()` trava a linha de
  saldo (`FOR UPDATE`), calcula o médio e grava a fotografia (`saldo_apos`,
  `custo_medio_apos`). Router nenhum monta INSERT em `estoque_movimentos`.

- 🔑 **Três interruptores da tela de Lojas não faziam NADA** (10/09/2026, achado varrendo todos
  os parâmetros um a um). Depois do `casas_decimais_qtd`, procurei onde cada coluna de
  `parametros` é lida. Três só existiam em `models/empresa.py`:
  `bloquear_saida_vencido`, `criar_produto_da_nota` e `alerta_variacao_preco_pct`.
  🔑 **O do preço foi implementado** (mesmo dia): o cálculo da variação já existia
  (`nota_itens.variacao_preco_pct`, à vista na nota), mas o limite que a loja configurava era
  ignorado — a tela acendia a partir de **10%, cravado no TSX**, enquanto o padrão do banco é
  **15**. Os dois nem concordavam. Pôr 5% na tela de Lojas não mudava coisa alguma.
  ⚠️ **Quem DECIDE é o servidor** (`variacao_acima` no item), não a tela. Refazer a comparação
  no TSX seria a segunda versão da mesma regra — e foi exatamente assim que o 10 e o 15
  passaram a discordar. A resposta leva também `alerta_variacao_pct`, para a tela poder dizer
  qual é o limite desta loja.
  ⚠️ **Só a ALTA dispara**: preço que caiu também é variação, e é boa notícia — avisar sobre
  ela treinaria a ignorar o aviso. E **zero DESLIGA**, como no `alerta_validade_dias` ao lado,
  não "avise sempre", que seria a leitura literal de "acima de zero".
  ⚠️ **Os outros dois continuam mortos e a tela continua os oferecendo**: "Bloquear saída de
  item vencido" e "Criar produto novo a partir da nota". Quem liga o primeiro pode estar
  confiando numa trava que não existe.
  ⚠️ Os que FUNCIONAM, para contraste: `permitir_saldo_negativo` (`estoque.py:306`),
  `alerta_validade_dias`, `exigir_motivo_perda`, `exigir_local_movimento`,
  `bloquear_retroativo`, `ciclo_fechamento` e `casas_decimais_qtd`.

- 🔑 **A venda leva a HORA dela para o razão, e o DOCUMENTO aparece na tela** (16/09/2026,
  relatado pelo dono: *"em Saldos e movimentos as vendas estão vindo sem a hora, e podemos
  adicionar o número do documento, tanto na entrada quanto na saída"*).
  ⚠️ A venda guarda `data` (date) e `hora` (time) em **colunas separadas**, e a baixa mandava só a
  data: todo movimento de venda nascia às 00:00. Na coluna "Quando", quarenta vendas do dia
  viravam quarenta linhas idênticas e a ordem entre elas deixava de existir. `_quando(data, hora)`
  junta as duas — e **sem hora continua sendo a data pura**, porque a planilha não tem hora e
  inventar meia-noite explicitamente seria a mesma mentira com mais código.
  ⚠️ O `documento` **já era gravado** — a nota, o cupom, o lote do ajuste — e a tela não mostrava:
  para saber de que nota veio uma entrada era preciso abrir Compras e procurar pela data. É por
  ele que se casa a linha do razão com o papel.
  ⚠️ A baixa por VÍNCULO continua em "agora": ela agrega muitas vendas num movimento só, e não há
  uma data única que seja verdade.

- ⚠️ **`estoque_saldos` é FOTO DERIVADA, e não se corrige na mão** (16/09/2026, pago em duas
  suítes vermelhas). Corrigindo o custo de referência de um insumo, reescrevi
  `estoque_saldos.custo_medio` por SQL — parece inofensivo, já que é a fotografia que o
  reprocessamento reescreve de qualquer jeito. Só que essa coluna ALIMENTA o estoque final do
  CMV: mexer nela sem um movimento correspondente quebra `inicial + entradas − saídas = final`,
  e `smoke_ajustes` e `smoke_cmv` acusaram com a diferença exata do que eu havia reavaliado.
  ⚠️ Pior: reavaliar duas vezes com saldos diferentes não se cancela — o rombo foi a soma das
  duas. **O instrumento certo é `POST /ajustes/custo`**, que grava um movimento de quantidade
  ZERO carregando a diferença de valor; e quando a foto já saiu de sincronia, quem a traz de
  volta é `POST /estoque/reprocessar`, que a recalcula a partir do razão.
  ⚠️ **Com saldo NEGATIVO o ajuste de custo injeta valor que não volta**: ele é recuperável
  enquanto o saldo continuar negativo, mas se o saldo passar por zero a diferença fica órfã —
  média móvel não fecha sobre estoque negativo. Preferir a nota de compra, quando houver.

- 🔑 **Reprocessar o estoque de um produto** (`services/estoque.reprocessar`,
  `POST /estoque/reprocessar`, 15/09/2026, pedido do dono: *"em saldos e movimentos, criar uma
  opção de reprocessar, caso tenha alterações, disponibilizar a opção de reprocessar o estoque,
  filtrando por produto"*).
  🔑 **O caso é o LANÇAMENTO RETROATIVO**, e ele não se acerta sozinho: a nota do dia 9 é
  lançada hoje, depois de a venda do dia 12 já ter saído. A venda saiu com custo estimado (não
  havia saldo) e o saldo ficou negativo — o custo médio é calculado no INSTANTE do lançamento,
  com o que a prateleira sabia ali. Reprocessar relê o razão em ordem de DATA e refaz o que é
  derivado: `saldo_apos`, `custo_medio_apos`, `custo_provisorio` e o custo das SAÍDAS.
  ⚠️ **Isto não fura o append-only, e a fronteira é a que importa**: o que se reescreve é o que
  o razão DERIVA. Não se toca em tipo, quantidade, data, origem — nem no **custo das ENTRADAS**,
  que é o que a casa pagou. Nenhum movimento é criado ou apagado.
  ⚠️ **E não é porta dos fundos para trocar unidade**: quem já tem razão não troca de unidade
  ([`troca_de_unidade`](../../api/services/troca_de_unidade.py)), porque as quantidades
  históricas estão gravadas na unidade antiga. Reprocessar recalcula sobre os números que estão
  lá; não os converte.
  ⚠️ **Recusa com custo GERAL e mais de uma prateleira**: nesse modo a entrada redistribui valor
  entre as prateleiras e grava uma linha de reavaliação por prateleira; refazer isso numa ordem
  diferente exigiria CRIAR e APAGAR linhas do razão. Melhor recusar com a frase do que devolver
  dinheiro aproximado.
  ⚠️ **Período fechado trava** (a mesma regra do lançamento), e a conferência é sobre o que
  MUDA, não sobre tudo: um produto com anos de histórico tem movimento em período fechado quase
  sempre, e travar por isso deixaria o recurso inútil para quem mais precisa dele.
  ⚠️ A prévia é o padrão (`aplicar` nasce falso) e a permissão é `estoque.custo` — a mesma
  autoridade do Ajuste de custo, que é o que a rota reescreve.
  🔑 **O ESTORNO de uma saída acompanha o custo dela** (16/09/2026). Reprocessar reescrevia o
  custo da saída e deixava o espelho — o `ESTORNO_ENTRADA` que a devolve — no valor antigo: o par
  que devolvia exatamente o que tirou passava a devolver outro valor, e a diferença ficava
  pendurada no estoque para sempre, quebrando a mesma identidade que o reprocessamento existe
  para fechar. Medido: uma saída de 2,712 KG reprecificada de R$ 63,00 para R$ 315,00 com o
  estorno parado em R$ 63,00 abriu um buraco de **R$ 683,42 num produto só**.
  ⚠️ Vale só para o estorno de SAÍDA. O estorno de uma ENTRADA é uma saída, e saída custa a
  média do momento — cai no caminho normal, não neste.
  🔑 **A suíte apaga o próprio rastro do razão, por SQL** — exceção deliberada. Reprocessar
  reescreve custo histórico, e três outras suítes conferem `inicial + entradas − saídas = final`
  sobre a base INTEIRA: qualquer produto com custo reescrito depois de outra fase ter fotografado
  o período abre essa conta, e a falha aparece em suítes que não têm nada a ver com o assunto.
  ⚠️ Tentei antes apagar o produto pela API (a diferença ficou), estornar os movimentos (piorou:
  estorno de saída é mais uma entrada) e mudar as datas de mês (o estoque inicial do mês seguinte
  passou a discordar). **O que fecha a conta é não deixar rastro nenhum.**

- 🔑 **O lançamento com data de trás AVISA** (`fora_de_ordem`, 05/10/2026). Período aberto
  aceita qualquer data — é assim que a nota do dia 9 entra no dia 12 —, mas o custo médio é do
  instante do lançamento: as saídas que já tinham acontecido depois daquela data ficam com o
  custo de antes. `estoque.lancar` devolve `fora_de_ordem` quando JÁ existe movimento do
  produto com data posterior (lido com o saldo travado), e entrada, saída, lançamento de nota e
  lote de notas levam a frase que manda reprocessar. A prévia do lote marca a nota atrasada.
  ⚠️ **Avisa, não impede**: recusar deixaria a nota atrasada sem porta de entrada, e é para ela
  que o lote existe. ⚠️ Estorno fica de fora — ele espelha a data do original de propósito.
  ⚠️ Só faz sentido recomendar o reprocessamento porque a ordem da corrente passou a ser lida
  (item abaixo): antes dele, reprocessar quebrava a quebra do CMV.

- 🔑 **A ordem da corrente passou a estar ESCRITA** (`estoque_movimentos.ordem_cadeia`,
  migração 104, 05/10/2026). O defeito: quem pergunta "quanto havia no dia X" pega o ÚLTIMO
  movimento antes de X, e "último" era o de maior `id` — a ordem de LANÇAMENTO, em que a
  fotografia (`saldo_apos`) é tirada. Só que reprocessar refaz a fotografia na ordem da DATA:
  depois dele o maior `id` deixa de ser o fim da corrente. Medido na base local: venda de
  setembro lançada depois da entrada de outubro, produto reprocessado — o relatório lia saldo
  **−5 onde havia 15**, e a soma do CMV por grupo deixou de fechar com o CMV em exatamente os
  R$ 800 da entrada. A movimentação de data passada errava do mesmo jeito.
  🔑 **Nula, a coluna vale o `id`** — todo movimento nunca reprocessado, e por isso nada muda
  para eles. O reprocessamento redistribui os PRÓPRIOS ids do produto na ordem da data: seguem
  únicos, e menores que o id de qualquer movimento futuro, que entra no fim da corrente.
  ⚠️ **É derivada**, da família de `saldo_apos`: reescrevê-la não fura o append-only.
  ⚠️ **São SETE leituras, e todas têm de usar `coalesce(ordem_cadeia, id) DESC`**: três em
  `cmv.py` (`valor_do_estoque` e as duas da movimentação), duas em `memoria_calculo.py`, duas em
  `relatorios.py`. Leitura nova da fotografia que ordenar por `id` reabre o defeito — e a soma
  dos grupos só fecha com o CMV enquanto as sete concordarem.
  ⚠️ **A migração preenche quem JÁ tinha sido reprocessado**, pela auditoria (`estoque` /
  `reprocessar`, com loja e hora): os movimentos que existiam até o último reprocessamento
  ganham a posição pela data. Exercitada na base local sobre o produto que revelou o defeito.
  ⚠️ **Não resolve o retroativo NÃO reprocessado** — esse continua sendo a limitação antiga
  (`docs/o-que-falta.md`): a fotografia é a do instante do lançamento.
  ⚠️ **A checagem foi provada dos dois lados**: sem a correção das leituras, o bloco `3b` do
  `smoke_reprocessar` falha em 4 das 5 checagens; com ela, passa.

- 🔑 **`estoque_movimentos.um`: a unidade em que CADA linha foi gravada** (migração 076,
  19/09/2026). Nasceu para desfazer um impasse: o razão é append-only, as quantidades
  históricas estão na unidade antiga, e por isso trocar a unidade de um produto com
  movimento era **recusado** — converter só o cadastro faria o razão dizer "10" numa
  unidade e o saldo "10" noutra.
  🔑 **Com a unidade na LINHA, o passado continua legível na unidade da época e o futuro
  anda na nova.** Nada precisa ser reescrito, e é isso que torna a troca possível sem ferir
  a regra mais antiga da casa.
  ⚠️ **O backfill diz o que era VERDADE**, não um palpite: nenhuma conversão existia ainda,
  então toda linha estava na unidade atual do produto. Medido: 6.403 de 6.404 linhas
  ganharam sigla — a que faltou é de produto sem `um_estoque` (rascunho do Omie), e nula ali
  é "não sei", não zero.
  ⚠️ **Sem FK para `unidades_medida`**: a sigla histórica tem de sobreviver a alguém apagar
  a unidade do cadastro.
  ⚠️ **Todo INSERT no razão grava `um`** — são quatro, dois em `estoque.py` e dois em
  `ajustes.py`. Um que esqueça deixa a linha muda, e a tela cai na unidade de hoje.

- 🔑 **Trocar a unidade com saldo é um PAR de movimentos, não um UPDATE**
  (`estoque.converter_unidade`, 19/09/2026, pedido do dono: *"mesmo com estoque, às vezes
  queremos alterar a unidade do produto, gostaria que fosse possível"*). Sai tudo em
  `CONVERSAO_UM_SAIDA` na unidade antiga, entra tudo em `CONVERSAO_UM_ENTRADA` na nova.
  ⚠️ **O VALOR é preservado, e é isso que mantém o CMV intacto.** A entrada NÃO usa
  `custo_medio ÷ fator`: usa o valor que a SAÍDA de fato levou, dividido pela quantidade
  nova. Dividir o custo daria centavos de diferença por prateleira, e centavo que sobra no
  razão vira buraco no CMV. Medido: 10 KG a R$ 30 → 10.000 G a R$ 0,03, CMV real inalterado.
  ⚠️ **Os dois tipos não são compra, perda nem consumo** — o CMV soma por tipo NOMEADO
  (`TIPOS_COMPRA`, `SAIDA_PERDA`…), então ficam de fora por construção. Entrar em
  `ENTRADAS`/`SAIDAS` é só para o razão saber de que lado a quantidade cai.
  ⚠️ **O cadastro muda NO MEIO do par**, entre a saída e a entrada: `lancar` grava em cada
  linha a unidade vigente, então a saída precisa nascer na antiga e a entrada na nova.
  ⚠️ **Toda loja, não só a atual**: `um_estoque` é do cadastro, que é global. Virar só o
  saldo de quem está olhando deixaria a filial com a quantidade velha sob a unidade nova.
  ⚠️ **O LOTE atravessa a virada**: a saída sem lote informado consome FEFO e devolve de
  quais lotes tirou; a entrada repõe os mesmos, com as quantidades convertidas, e a última
  leva a sobra da divisão. Sem isso a validade some junto com o lote, e o alerta de
  vencimento passa a mentir.
  ⚠️ **Saldo NEGATIVO não converte**: a saída não teria o que tirar. O caminho é o
  inventário, e a recusa diz isso.
  ⚠️ **Resíduo conhecido, e pequeno:** com fator que não divide redondo (7 CX a R$ 13,37
  viram 21 UN), `custo_medio` de 6 casas não reproduz o valor exato — medido, R$ 0,000007 por
  prateleira. É a mesma aritmética do custo médio que o sistema já carrega em qualquer
  entrada de preço quebrado; a tolerância de R$ 0,05 das suítes existe por isso.

- 🔑 **Contagem em PARCELAS: "3 UN + 948 ML"** (1.1.139, migração 135, 27/10/2026). Pedido do
  dono no teste do CAMPARI: estoque em UN, a dose sai 50 ML pela ficha (ML cadastrado no
  produto, fator 0,001002 = garrafa de 998 ML), e o saldo vira UN com casas (3,95 UN) — o
  sistema NÃO guarda "garrafas fechadas + aberta", e não precisa: valor e CMV são a mesma
  conta. O que faltava era CONTAR assim.
  - `PUT /inventarios/{id}/contagem` aceita `parcelas: [{qtd, um}]` (até 8). Quando vem,
    manda: cada uma passa por `custos.converter_para_estoque` (a MESMA regra) e a soma é
    `qtd_contada`. Uma parcela só grava como sempre (`qtd_informada`/`um_informada`,
    `parcelas` nulo); várias vão para `inventario_itens.parcelas` (jsonb) e o informado
    fica NULO — um número só ali mentiria. Lista vazia = não contei. Uma parcela que não
    converte é 400 e nada grava.
  - ⚠️ A unidade mora DENTRO do JSON, então `unidade_apelidos.juntar` reescreve as parcelas
    (fora do `_REAPONTAR`, que é coluna a coluna).
  - Tela: "+ somar outra unidade" abre a linha na primeira unidade ainda não usada; "tirar"
    desfaz; o total convertido aparece ao lado. ⚠️ **A resposta da gravação só limpa o
    rascunho se ele ainda é o que foi gravado**: clicar no "+ somar" tira o foco do campo
    de cima (grava), e a resposta, chegando depois, apagava a linha recém-aberta.
  - Conector `contar_inventario` aceita `parcelas`. Cobertura: `smoke_contagem_parcelas.py`
    (20) e `verificar-parcelas.mjs` (7, rodado pela bateria).

- 🔑 **Folha para contar no papel, mínimo e "pedir para compra" na contagem** (migração 174,
  02/12/2026). Pedido do dono: *"gerar relatório da planilha dos produtos no inventário, para o cliente
  utilizar o papel para contar: setor e local, produtos, quantidade mínima, unidade padrão, espaço para a
  contagem, para a contagem de produto aberto e para solicitar quantidade para compra. Na contagem pelo
  sistema, adicionar também a quantidade mínima e uma opção para solicitar quantidade para compra; após
  finalizado o inventário, é gerado para a ordem de compra."*
  - **Folha em papel** (`GET /inventarios/{id}/folha-papel.pdf`, `services/inventario_folha.py`, botão
    "imprimir folha para contar no papel"): A4 deitada, linhas de 9 mm. ⚠️ Agrupa pelo LOCAL (por onde se
    anda), com o setor do local no título; local sem setor ordena por setor do produto, com subtítulo.
    Agrupar pelo setor do produto partia o mesmo local em blocos de uma linha. Colunas: produto, código,
    mínimo, unidade (de estoque), contagem, aberto, pedir (com a unidade de pedir impressa; "produzido"
    sem espaço). ⚠️ Nunca traz o saldo do sistema (serve à cega). Não é a folha de conferência
    (`/exportar/inventario/{id}`), que continua. O "aberto" é só papel: no sistema é a parcela (135).
  - **Na contagem**: o mínimo (`produtos.estoque_minimo`, na unidade de estoque) e "Pedir p/ compra"
    (quantidade + unidade: embalagens, de compra, de estoque; padrão = a de compra). `PUT /inventarios/
    {id}/pedir` grava NA LINHA (`inventario_itens.qtd_pedir/um_pedir/pedir_por`), sem tocar na ordem;
    zero desfaz. Só produto que se compra (`ordens_compra._exigir_comprado`) e unidade aceita (`_sigla`).
    Quem conta pede (`estoque.inventario`, escalado).
  - **Ao fechar**, `_gerar_pedidos` chama `ordens_compra.adicionar_lote` por linha: SOMA no pedido aberto
    do mesmo produto e unidade, autor = quem pediu, observação "Inventário #N", situação de quem FECHA
    (com `compras.ordem_aprovar` vai direto para A comprar). ⚠️ Pedido que falha (produto inativado...)
    NÃO trava o fechamento: SAVEPOINT, `pedir_falha` na linha, e a resposta lista. `id_ordem_item` liga.
  - Cobertura: `smoke_inventario_pedir.py` (25) e `verificar-inventario-pedir.mjs` (9).

- 🔑 **Item SEM CADASTRO na contagem** (migração 175, 02/12/2026). Pedido do dono: *"na ordem de compra e
  no inventário podemos ter a opção de incluir um novo produto que não está no sistema ainda. Assim colocaria
  somente uma descrição para posterior ajuste/cadastro."*
  - `inventario_avulsos`: descrição, local (da contagem), o que se contou (qtd + unidade qualquer do
    cadastro de unidades), o pedido (qtd + unidade) e a observação. ⚠️ **NÃO mexe no estoque** (sem produto
    não há unidade de estoque nem custo). Botão "Item sem cadastro" e a lista "Itens sem cadastro" na tela
    (`inventario/[id]/sem-cadastro.tsx`). Rotas `/inventarios/{id}/avulsos` (incluir, corrigir, tirar,
    vincular), quem conta (`estoque.inventario`, escalado). `avulsos` está no `InventarioResponse`.
  - 🔑 **"Vincular ao cadastro"** (`components/vincular-cadastro.tsx`, o mesmo da ordem de compra): com a
    contagem ABERTA, vira linha normal (incluída, contado convertido pela regra de sempre, pedido junto;
    unidade que não converte é 400 antes de gravar) e o fechamento acerta o razão. FECHADA, só registra o
    produto (o razão não se mexe depois de fechar) e vincula junto o item da ordem que ele gerou, se ainda
    sem produto. A confirmação de fechar avisa quantos sem cadastro ainda não vincularam.
  - Ao fechar, o pedido dele vai para a ordem em TEXTO LIVRE (`ordens_compra.adicionar`, SAVEPOINT; falha
    vira `pedir_falha`). Contagem só de itens sem cadastro também fecha.
  - A folha em papel ganhou "Achados sem cadastro" (8 linhas em branco) no fim.
  - ⚠️ No celular, o botão novo empurrou o cartão para baixo da barra de abas e o `verificar-parcelas`
    clicava a barra no lugar do "tirar": o roteiro agora rola o botão para o meio antes de clicar.
  - `/produtos/novo?nome=` já preenche o nome (o "Cadastrar o produto" da janela abre assim, aba nova).
  - Cobertura: `smoke_itens_sem_cadastro.py` (24) e `verificar-itens-sem-cadastro.mjs` (7).

- 🔑 **Gôndolas: planograma, reposição e fim do dia** (migração 176, 02/12/2026). Pedido do dono: *"o usuário
  configura quais locais de estoque são as gôndolas e os produtos de cada uma; a gôndola é o local de onde o PDV
  retira o produto na venda. Uns locais com os mesmos produtos sempre (geladeira: 12 cervejas, 12 águas), outros
  por dia da semana ou período (vitrine), e sazonais. Um painel do que produzir e transferir, com o relatório do
  dia, e a transferência feita pelo sistema. Ruptura de gôndola."*
  - **Escolhas do dono:** transfere com UM clique DEPOIS de repor (ajustando o que levou), nunca sozinho em hora
    marcada (o sistema diria que está na gôndola sem ninguém ter levado); enche até o ALVO, com ponto de reposição
    opcional (avisa durante o dia); produto em duas gôndolas no mesmo dia baixa da de MENOR prioridade; no fim do
    dia a pessoa confirma o que FICA, VOLTA (para o abastecimento) e SAI (perda).
  - `locais_estoque.exposicao / id_local_abastece / prioridade_gondola`; `gondola_itens` em três camadas (FIXO,
    SEMANA com `dias` 1=seg…7=dom, PERIODO de/até). 🔑 Num dia vale a MAIS específica por gôndola e produto
    (período > semana > fixo, `_VIGENTE` com DISTINCT ON): "vitrine de segunda" e o panetone não somam com o fixo.
  - 🔑 **A venda baixa da gôndola** (`routers/vendas._baixar` → `gondolas.local_da_venda` pela DATA da venda): no
    planograma do dia, a gôndola de menor prioridade; fora dele, o `id_local_venda`/`id_local_padrao` de sempre.
    Produção na hora (`feito`) continua com o local dela. ⚠️ Venda sem reposição lançada deixa a gôndola negativa:
    é a ruptura real aparecendo.
  - **Reposição** (`/gondolas/reposicao`): alvo − saldo da gôndola AGORA; origem = abastecimento da gôndola, depois
    o `id_local_padrao`, depois o local (não gôndola) com mais saldo; o estoque livre se divide entre gôndolas pela
    prioridade. Falta → PRODUZIR (tipo PRODUZIDO/KIT ou `producao_propria`) ou COMPRAR. Botões: lançar as
    transferências (`estoque.transferir`, tudo ou nada, chave contra toque duplo, `gondola_rodadas`), agendar a
    produção (`producao_agenda.agendar`, origem GONDOLA, falha não derruba), pedir compra (ordem, urgência HOJE) e
    imprimir a lista (PDF ordenado por onde pegar). Alerta `gondolas.ruptura` (item do dia ≤ ponto, ou zerado).
  - **Fim do dia** (`/gondolas/encerramento`): sobra por gôndola; sugestão FICA se amanhã continua no planograma,
    senão VOLTA. VOLTA = transferência (destino = abastecimento, ou o escolhido); SAI = `SAIDA_PERDA` com o motivo
    "SOBRA DE VITRINE" (criado na 176); FICA só fica registrado.
  - Permissões `gondolas.configurar` (Administrador, Gerente) e `gondolas.repor` (+ Salão e Conferente/Estoque).
  - **Etapa 2** (mesmo dia, dono: "pode seguir com a etapa 2, e nas demais sem questionar"):
    - **Conferir gôndola** (`/gondolas/conferir`, chave À PARTE `gondolas.conferir`: Administrador, Gerente,
      Conferente/Estoque, porque ajusta o razão). Cega (o saldo do sistema não sai da API para a tela); item em
      branco não mexe; diferença = `AJUSTE_INVENTARIO_ENTRADA/SAIDA`, origem GONDOLA, com o nome da conferência;
      rodada CONFERENCIA (com `id_local`). Feita para o celular.
    - **Indicadores** (aba na Reposição, `/gondolas/indicadores`, relatório `gondolas` "Ruptura de gôndola" em
      Estoque): sem rotina agendada, pelo `saldo_apos` do razão. Item-dia em ruptura = item do planograma do dia
      que zerou (algum movimento do dia ≤ 0), ficou o dia vazio (sem movimento e o saldo de antes ≤ 0) ou a
      conferência contou zero. ⚠️ Começar o dia vazio e ser reposto NÃO conta (a vitrine montada de manhã daria
      100%). Também: vendas que saíram com a gôndola negativa (reposição não lançada) e a sobra de vitrine (as
      perdas do fim do dia; ⚠️ o razão grava saída com sinal: somar `abs`). Período de até 3 meses.
  - Cobertura: `smoke_gondolas.py` (46) e `verificar-gondolas.mjs` (14).

- 🔑 **Ajustes ▸ Transferência em LOTE** (02/12/2026, pedido do dono: *"hoje item por item, podemos fazer de uma
  quantidade maior; já mostrar onde ele está disponível, e não listar todos os locais; selecionar o destino uma
  vez"*). `ajustes/transferencia-lote.tsx`: o destino no topo, uma vez; cada produto incluído vira uma linha com
  "Sai de" listando SÓ onde tem saldo, com quanto tem, e a quantidade (com "tudo"). Confirmação com o resumo.
  - Sem backend novo: usa o envio das Tarefas, `POST /tarefas/transferir` (172): tudo ou nada, a `chave` contra
    o toque duplo, remessa por local de origem quando o destino é de outra loja, aviso de saldo negativo.
  - 🔴 A regra de 169 continua: a origem nunca é adivinhada. Um local com saldo vem escolhido; mais de um, a linha
    pergunta e o botão não deixa enviar; sem saldo em lugar nenhum, aparecem os locais da loja com o aviso. A linha
    só nasce depois da resposta de `/produtos/{id}/locais` (nada para escolher às cegas). Trocar o destino tira a
    origem da linha que saía dele.
  - 🔑 **O mesmo produto de dois locais** (dono, 02/12/2026: "pode liberar"): "+ tirar também de outro local" na
    linha, ou buscar o produto de novo, cria outra linha. Cada linha só oferece os locais que as OUTRAS linhas do
    produto não usam (a API recusa o par produto+origem repetido); com um local livre só, ele vem escolhido; sem
    local livre, o botão some e a busca avisa. As linhas têm `linha` própria (a chave não é mais o produto).
  - Os outros tipos de Ajustes continuam um produto por vez.
  - Cobertura: seção 1/1b/1c de `verificar-operacional.mjs` (o enviado é o que está na tela, POST abortado) e
    `verificar-transferencia-lote.mjs` (de verdade: o saldo anda e sai de onde a tela dizia).
  - O botão e a mensagem contam **itens** (linhas), não produtos: 3 produtos em 4 linhas = "Transferir 4 itens".
- 🔑 **Estoque ▸ Transferências no menu** (03/12/2026, dono: *"colocar as transferências direto no menu, estoque >
  transferências; o usuário pode dar uma nova transferência, selecionar o local que vai receber, selecionar os
  produtos e informar de onde e a quantidade"*). A transferência **saiu de Ajustes** (lá fica só um aviso com o link).
  - `/estoque/transferencias`: a lista da LOJA, de toda a equipe, a mais nova em cima (quando, para onde, itens, quem,
    situação: feita / desfeita / remessa / remessa em trânsito); clicar abre os produtos com de onde saiu e quanto, e
    o link da remessa. Filtro de datas. No celular, cartões. `/estoque/transferencias/nova`: o lote (componente
    movido para `estoque/transferencias/transferencia-lote.tsx`, carrega os locais sozinho); feita, volta à lista.
  - API: `GET /tarefas/transferencias` (chave `estoque.transferencias`, paginada, `de`/`ate`), sem migração: a fonte
    é `tarefa_envios` tipo TRANSFERENCIA (cada envio = uma transferência). Os itens saem das `referencias`: o par
    saída/entrada de cada produto (origem e destino) ou as remessas, com a situação. Sem custo na resposta.
  - ⚠️ A transferência de um produto só, de antes do lote (`POST /estoque/transferencias`), não passa por envio e
    **não aparece** na lista: continua no razão (Saldos e movimentos). No ar, a lista começa vazia no deploy.
  - "Remessas entre lojas" continua como estava (só com mais de uma loja).
  - Cobertura: `smoke_transferencias_historico.py` (10) e `verificar-transferencia-lote.mjs` (14, entra pelo
    menu, volta para a lista e abre os produtos).
  - A busca de produtos da nova transferência tem multisseleção (03/12, dono): a lupa abre com caixinhas
    (`aoEscolherVarios` do `BuscaCadastro`); o que já está na lista vem marcado e travado.
- 🔑 **Solicitação entre lojas e remessa como UM lote** (migração 178, 03/12/2026, dono: *"a filial solicita os
  produtos para a matriz; a matriz gera um lote de transferência com os produtos que serão mandados, podendo
  adicionar novos e apontar quais não vão, e os pendentes ficam para um novo lote gerado automaticamente. E a
  transferência sem solicitação, sempre tratar como um lote."*).
  - **Remessa = um lote**: `transferencia_itens.id_local_origem` (o local é do ITEM; o do cabeçalho fica como o
    primeiro, para quem lê o campo antigo). Único por (remessa, produto, origem): o mesmo produto pode vir de dois
    locais. O recebimento lança a saída e a perda no local do item. `POST /tarefas/transferir` para outra loja
    gera UMA remessa (era uma por local de origem). A lista de remessas mostra "N locais" quando são vários.
  - **Solicitação** (`transferencia_solicitacoes` + `_itens`, `services/solicitacoes.py`, rotas `/solicitacoes`):
    ABERTA → ATENDIDA | CANCELADA. Não mexe no estoque. A filial pede (chave `estoque.solicitar`, nova; quem já tinha
    `estoque.transferencias` ganhou) para a matriz por padrão, num local DELA; a mesma `chave` devolve a mesma.
  - **Atender** (`estoque.transferencias`, só com a loja FORNECEDORA no seletor): cria UMA remessa
    (`id_solicitacao` nela) com a origem em cada item; produto acrescentado vai junto e não vira pendência. Por
    produto pedido, `qtd_atendida` = o que foi; **o que faltou (não foi, ou foi a menos) vira uma solicitação NOVA,
    ABERTA**, em nome de quem pediu, mesma loja e local, `id_solicitacao_origem` apontando para a atendida. A mesma
    `chave_atendimento` devolve o mesmo atendimento; outra chave numa atendida é 409.
  - Cancelar: quem pediu (desiste) ou quem fornece (recusa), só ABERTA. Recusar as pendências é cancelar.
  - Decisões tomadas sem perguntar (autonomia do dono): a solicitação nasce já enviada (sem rascunho); a quantidade
    a menos também fica pendente; a matriz é a fornecedora padrão (dá para escolher outra loja).
  - Telas: Estoque ▸ Solicitações entre lojas (`/estoque/solicitacoes`, só com mais de uma loja): abas
    Abertas/Atendidas/Canceladas, "a atender" quando é a loja atual que fornece; `nova/` (de quem pedir, local,
    produtos com multisseleção, quantidade); `[id]/`: quem pediu acompanha; quem fornece monta a remessa (cada
    produto com os locais onde tem saldo NA loja que fornece, um só já escolhido, quantidade pedida preenchida,
    "não vai", "+ tirar também de outro local", "acrescentar produto"; diz quantos itens ficam pendentes antes de
    enviar). A remessa mostra de que local sai cada item e a solicitação de onde veio.
  - Cobertura: `smoke_solicitacoes.py` e `verificar-solicitacoes.mjs`.

## Armadilhas já pagas

- 🔴 **Inventário por número não conferia a loja** (validação de 29/09/2026): ver, contar,
  incluir, fechar, cancelar e renomear buscavam só pelo `id` — quem só vê a filial fechava a
  contagem da matriz, e fechar grava ajuste no razão. `_conferir_loja_do_inventario` responde
  404. O mesmo em `PUT /unidades/{id}` e `/parametros`, que conferiam a loja só na LEITURA.
  Cobertura: `smoke_lojas_do_usuario` §2b.
  ⚠️ A FOLHA impressa (`/exportar/inventario/{id}`) ficou de fora e abria a contagem de outra
  loja; fechada em 01/12/2026.

- 🔑 **O seletor de local oferecia TODOS os locais da casa — 93 numa base real.** O produto
  costuma estar em UM. Escolher o errado não dava erro na hora: numa saída, o razão registrava
  a baixa por um local onde o insumo nunca passou, criando saldo **negativo com custo
  provisório** — o mesmo defeito que a produção já teve. Agora a tela pergunta onde o produto
  tem saldo e oferece só esses, **com a quantidade no rótulo** ("Câmara fria — 12 KG"), o que
  faz a escolha ser consciente em vez de um chute entre nomes de prateleira. Um local só:
  escolhe sozinho.
  ⚠️ **Na ENTRADA a lista continua inteira**, de propósito: a primeira entrada de um produto
  novo não tem saldo em lugar nenhum, e restringir ali impediria de cadastrar o estoque inicial.
  O destino da transferência idem — as duas põem mercadoria onde ela ainda não está.
  ⚠️ **Tirar o seletor não era opção**: produto PODE ter saldo em mais de um local (há casos na
  base), e escolher sozinho ajustaria a prateleira errada em silêncio.
  ⚠️ **Sem saldo em lugar nenhum, a lista volta INTEIRA e o lançamento é PERMITIDO.** Houve
  uma versão que bloqueava com "este produto não tem saldo em nenhum local" — estava errado:
  perda e saída de algo que o sistema acha que é zero são legítimas, o razão aceita e marca o
  custo como provisório. Bloquear obrigaria a inventar uma entrada antes, que é pior: cria uma
  compra que não houve e o custo dela contamina o médio. O acerto de quantidade idem — "a
  prateleira tem 5 e o sistema não tem nada" é justamente o caso em que ele serve, e
  `_saldo_de(exigir=False)` trata a ausência de linha como zero.
  ⚠️ O ajuste de CUSTO continua recusando saldo zero, e não por política: `(novo − atual) × 0`
  é zero. Não há valor a corrigir.
  ⚠️ **Provisório não quer dizer ZERO** — e por um tempo quis. `_ultimo_medio_conhecido` só
  consultava o próprio razão, então produto sem nota nenhuma saía a R$ 0,00 mesmo com custo de
  referência no cadastro. Hoje o helper termina na cascata de `custos.custo_do_insumo`. A regra
  é do módulo Custos: [`custos.md`](custos.md).

- 🔑 **A tela de Ajustes tem SEIS tipos, e eles se dividem em dois grupos.** Entrada, Saída,
  Perda e Transferência dizem **o que se MOVEU**. Ajuste de estoque e Ajuste de custo declaram
  **a VERDADE** — quanto realmente tem, quanto realmente custa — e o sistema calcula a
  diferença. Pedir a diferença obrigaria a fazer a subtração de cabeça, que é onde o erro entra:
  quem conta lê "12" na etiqueta, não "menos 3".
  🔑 **`estoque.ajuste` ("ajustar saldo fora do inventário") existia desde o script 002 sem
  nenhuma funcionalidade atrás dela** — só era usada pelo estorno. O ajuste de estoque é ela.
  ⚠️ **Ele reusa `AJUSTE_INVENTARIO_ENTRADA/SAIDA`**, e não um tipo novo: é a mesma natureza de
  correção, então cai na linha "Ajustes de inventário" que o painel já mostra. Tipo novo criaria
  uma segunda linha para a mesma coisa.
  ⚠️ **A sobra entra pelo MÉDIO que já existe** (`custo_unitario=None`): item encontrado vale o
  que os outros valem, e assim o acerto de QUANTIDADE não mexe no custo médio — quem faz isso é
  o outro tipo.
  🔑 **Os dois têm efeito OPOSTO no CMV, e é o erro mais fácil de cometer.** Falta de estoque
  baixa o estoque final e o CMV é `inicial + compras − final`: menos estoque, **CMV maior**.
  Já subir o custo aumenta o estoque final: estoque mais caro, **CMV menor**. As duas prévias
  dizem qual dos dois em palavras, e a suíte cobra os dois sinais.

- ⚠️ **`/estoque/saldos` é paginado, e os dois CENÁRIOS montavam dicionário da primeira página.**
  `cenario_semana` estourou com `StopIteration` e `cenario_cafeteria` passava por sorte — o
  KeyError chegaria na rodada seguinte. Os dois agora pedem `?id_produto=` de cada produto
  DELES (`saldos_de()` no cafeteria).
  ⚠️ **`smoke_conversao` tinha a MESMA doença e ficou de fora daquela correção** — quebrou
  em 29/08/2026, com quatro checagens, na primeira base grande o bastante para empurrar os
  produtos dele para fora da primeira página. E o sintoma engana: a checagem acusa o razão de
  não ter gravado o que gravou. Ao corrigir uma armadilha deste tipo, **procurar todos os
  chamadores**, não só os que estão falhando naquele dia. ⚠️ Pior que o estouro é o caso mudo: a checagem final do
  `cenario_semana` filtrava a página e, vindo vazia, passava sem ter olhado nada.

- ⚠️ **Movimento de estoque no FUTURO não existe** (`estoque.lancar`). A trava do período
  fechado olha para trás; para a frente não olhava ninguém, e a data errada acima entrava
  calada — o movimento caía fora do mês e o relatório de movimentação deixava de fechar com o
  saldo. Foi um dia de caça a um erro de cálculo que não existia. O razão é append-only: data
  errada ali não se conserta, só se estorna.

- ⚠️ **Saída com saldo negativo deixa a identidade da movimentação aberta**, e não é erro. A
  saída sai por custo PROVISÓRIO (o último conhecido, ou zero); quando a entrada chega, o médio
  passa a valer para o saldo negativo inteiro e revaloriza o que já tinha saído — uma correção
  legítima que movimento nenhum carrega. Foi por isso que uma entrada de R$ 10 sobre saldo −3
  abriu 30 reais no relatório. A tela nomeia essa causa; a saída é lançar a entrada que faltava.
  ⚠️ Suíte que cria saldo negativo **não pode** lançar entrada nele depois: a base é
  compartilhada, e os cenários que medem a casa inteira acusam a diferença.

- ⚠️ **O primeiro local da loja nasce principal** (migração 016), marque-se a caixinha ou não:
  estoque, produção e inventário usam o principal como padrão, e sem nenhum marcado o seletor
  mostrava o nome do local (era o único da lista) enquanto o pedido saía **sem** local — 404
  "Local não encontrado" com o local à vista na tela. As telas também caem para o primeiro
  local quando não há principal. ⚠️ Nenhuma suíte pegou isso porque `garantir_locais` mandava
  `principal: true` — mais cuidado do que quem cadastra "Balcão" tem. O helper parou de mandar.

- **Fechamento de mês bloqueia lançamento retroativo** — mas quem tem `estoque.retroativo`
  (inclusive o admin) passa. Teste da trava precisa de usuário sem a chave (o Conferente).

- **Movimento de estoque não se apaga**: estorno cria a contrapartida apontando para o
  original. Produto desativado mantém saldo e razão (a lista de saldos filtra por padrão).

- 🔑 **Incluir na contagem ABERTA um produto achado fora da lista** (migração 096, 26/09/2026).
  Pedido do dono: *"ao realizar um inventário de um setor, e for encontrado um produto que não
  estava no inventário ou não estava naquele setor, como proceder? … pode incluir."*
  `POST /inventarios/{id}/incluir` + botão "Incluir produto achado" na tela da contagem
  (`inventario/[id]/incluir-produto.tsx`, service `lib/inventario.ts`).
  - Entra com o saldo que o sistema tinha NAQUELA prateleira (quase sempre zero) e
    `inventario_itens.incluido = true`; a tela o marca "incluído na contagem — não estava na
    lista" e a busca já o posiciona para digitar.
  - ⚠️ Só nas prateleiras da contagem (`locais_da_contagem`, que vai na resposta — campo novo
    no `InventarioResponse`, a armadilha do `response_model`): a do cabeçalho, as do recorte
    ou, sem prateleira no recorte (contagem de setor), as ativas da loja.
  - ⚠️ Quem CONTA pode incluir (`estoque.inventario`, escalado) — é quem está na prateleira.
  - ⚠️ No fechamento a sobra entra pelo custo MÉDIO (o `lancar` sem custo), nunca zero; e o
    produto passa a morar na prateleira (a linha de saldo nasce ali).
  - 🔑 A tela avisa a pergunta que evita ajuste falso: o produto MORA aqui ou foi guardado no
    lugar errado? Fora do lugar, devolver e contar onde mora — contado aqui, vira sobra aqui e
    falta lá. Setor errado no cadastro se corrige no cadastro; a contagem não muda setor.
  - Cobertura: `smoke_inventario_incluir.py` (14).
- 🔑 **Perda: o motivo Descarte e a observação obrigatória** (1.1.114, migração 126, pedido do dono).
  - `POST /estoque/saidas` com `SAIDA_PERDA` recusa (400) sem observação — em branco não vale. ⚠️ Na
    ROTA, não no motor: o descarte de etiqueta e o inventário lançam perda pelo motor, com a frase
    deles. A tela e o conector (`saida_de_estoque`) passam pela rota.
  - "Descarte" entra em `perda_motivos` só se faltar (índice por `lower(nome)`).
  - Cobertura: `smoke_estoque.py` (recusa sem observação, Descarte na lista) e `verificar.mjs` 11zz.

- 🔑 **Painel, aba "Entradas por nota"** (1.3.30, 26/11/2026, sem migração). Pedido do dono: *"no
  painel do estoque, vamos criar uma nova visualização … para ver os itens em notas de entrada …
  filtrar um período e ver todos os itens que estão em alguma nota naquele período, divididos por
  conciliados, lançados, recebido (quem recebeu) e o número da nota … uma visão dos produtos que
  estão entrando no estoque e por qual nota."*
  - `services/painel_entradas.py` → `GET /estoque/painel/entradas?inicio&fim&situacao=…&busca=`
    (`estoque.saldos`, a chave das outras abas). Sem datas, os últimos 30 dias (`_periodo`).
  - Situações = as da NOTA: a conciliar (IMPORTADA), conciliada, recebida (168, ver
    [compras.md](compras.md)) e lançada. ⚠️ Fora: cancelada, não encontrada no Omie, item `ignorado`.
  - Data = `coalesce(data_entrada, data_emissao)` e custo = valor − desconto + frete e outros
    rateados: as MESMAS réguas do relatório de compras. Quantidade = `quantidade_convertida`
    (unidade de estoque) quando há produto; senão, a da nota.
  - 🔑 `por_situacao` conta o período inteiro (com a busca, sem o filtro de situação): é o número ao
    lado de cada aba. A lista tem teto de 2.000 itens (`cortado`); o relatório, 20.000.
  - Tela: abas de situação (clicar de novo volta a todas), busca (produto, código, nota, fornecedor,
    quem recebeu), leitura "por produto" ou "por nota", nota com link, produto abre a aba "Por
    produto". Tudo na URL (`situacao`, `leitura`, `busca`). Imprimir → relatório `entradas-por-nota`.
  - ⚠️ A quarta aba fez a fila de abas passar da tela do celular: o `nav` ganhou `flex-wrap`.
  - Cobertura: `smoke_painel_entradas.py` (20, janela de abril/2033) e `verificar-entradas-nota.mjs`.

## Transferência: interna ou para a filial (sem local), imprimir e cancelar (migração 182, 03/12/2026)

🔑 Pedidos do dono: *"hoje a matriz seleciona o local do estoque da filial, o que é errado. Selecionar se é
interno (padrão) ou para alguma filial; interno seleciona o local, filial não — o local fica a cargo da filial
apontar no recebimento, pode selecionar ou considerar o padrão do estoque do produto na filial"*; *"ao gerar uma
remessa, permitir a impressão, para mandar junto e a filial conferir pelo número"*; *"permitir cancelar e/ou
excluir"*.
- 182: `transferencias.id_local_destino` OPCIONAL; `transferencia_itens.id_local_destino` = onde o item ENTROU
  (as recebidas antes da 182 foram preenchidas com o do cabeçalho).
- `POST /tarefas/transferir`: `id_local_destino` (interna) OU `id_unidade_destino` (filial, sem local); o
  `transferencias.enviar` aceita os dois. A solicitação da filial continua mandando o local (ela já escolheu).
- `transferencias.local_sugerido(produto, loja)`: o `id_local_padrao` se for da loja → onde já tem saldo
  (principal, depois mais quantidade) → o principal da loja. O detalhe da remessa em trânsito traz
  `id_local_sugerido` por item; o recebimento aceita `id_local_destino` por item (recusa local de outra loja).
- Tela Nova transferência: `#transf-tipo` ("Interna (nesta loja)" / "Para <filial>") só com outra loja; o
  `#transf-destino` só na interna. Tela da remessa: coluna "Entra em" (`[data-local-entrada]`, pré-escolhida)
  e "Entrou em" depois.
- **Imprimir** (`#remessa-imprimir`, e `?imprimir=1` abre e chama a impressão — o aviso de sucesso do envio
  leva para lá): folha só de papel (`#remessa-folha`, `print:` do Tailwind) com o Nº grande, de/para, coluna
  "Conferido" para marcar à mão e as assinaturas; o que é de tela tem `print:hidden`/`nao-imprimir`.
- **Cancelar pela lista** (`POST /tarefas/transferencias/{id_envio}/cancelar`, `estoque.transferencias`):
  remessa em trânsito cancela; interna estorna as duas pontas (quem lançou, 15 min; com `estoque.ajuste`, a
  qualquer momento; e o que entrou tem de estar lá). Recebida: 409. ⚠️ **"Excluir" não existe** — o razão é
  append-only; fica na lista como "cancelada".
- Cobertura: `smoke_remessa_filial.py` (16) e `verificar-remessa-filial.mjs` (15).
- Lista suspensa em TODA busca de cadastro (03/12/2026, pedido do dono): o `BuscaCadastro` passou a ter
  `sugerirAoDigitar = true` por padrão (era só na ordem de compra, gôndola e vincular).

## Menus em subgrupos e a remessa em PDF (04/12/2026, sem migração)

- Pedido do dono: Estoque ▸ **Transferência** (Cadastro = `/estoque/transferencias`, Solicitação = `/estoque/solicitacoes`,
  Remessa = `/transferencias`) e Estoque ▸ **Gôndola** (Cadastro, Reposição, Conferência). `subgrupo` + `manterSubgrupo`
  no `lib/menu.ts` (numa casa só sobra o Cadastro, e ele continua dentro de "Transferência"). Os endereços não mudaram
  (a Liberação de telas e os testes usam o href); a busca de telas mostra "Estoque › Transferência" ao lado do nome.
- **Imprimir a remessa no padrão do sistema**: `GET /transferencias/{id}/remessa.pdf` pelo `exportacao.pdf_de` — timbre
  da casa (`papel_timbrado`), resumo (de, para, enviada, situação, itens), itens com "Sai de", "Entra em" e a coluna
  "Conferido" em branco, e as assinaturas nas notas; rodapé com quem emitiu. Auditoria `imprimir_remessa`.
  Web: `imprimirRemessa` (`lib/transferencias-estoque.ts`, `api.abrir` numa aba) na tela da remessa, no aviso depois de
  enviar e na lista. A folha feita pela impressão do navegador (03/12) saiu.
  ⚠️ No roteiro de navegador, a aba do PDF trava o resto: fechar as abas extras logo depois.

### Resposta velha não sobrescreve a nova nos saldos (08/12/2026, 1.3.64)
A busca dos saldos dispara uma carga por mudança e não havia trava: a resposta de uma carga velha podia chegar por último. Visto na bateria — limpar o campo na visão de empresa deixava o aviso "E mais R$ … em N produtos inativos" com o número da busca anterior (zero, então o aviso sumia). Agora um contador (`cargaSaldos`) faz só a carga mais recente escrever lista, aviso e erro.

## Remessa com vários itens e solicitações pelo conector (09/12/2026, 1.3.79)
🔑 Pedido do dono: "acrescenta a remessa com vários itens e as solicitações no mcp". Ferramentas novas em
`api/services/mcp_ferramentas.py`, logo depois de `cancelar_transferencia`: `enviar_remessa` (POST /transferencias),
`opcoes_de_solicitacao`, `solicitacoes`, `solicitacao`, `solicitar_produtos`, `atender_solicitacao` e
`cancelar_solicitacao`. As mesmas rotas e travas da tela.
- 🔑 `Ferramenta.chave_unica`: a rota exige `chave: UUID` (idempotência). Sem ela nos argumentos, o conector gera
  uma; a resposta a devolve, e quem REPETE a tentativa manda a mesma chave, sem duplicar.
- ⚠️ A remessa NÃO tira do estoque ao enviar: o saldo só muda quando o destino recebe (até lá é "em trânsito",
  `em_transito_por_local`). A primeira versão das descrições dizia o contrário; o teste pegou.
- Cobertura: `api/tests/smoke_mcp_remessas.py` (chama `mcp_ferramentas.chamar` dentro do processo, com o token
  do admin).

## Excluir transferência, remessa e solicitação — só o programador (10/12/2026, 1.3.84, sem migração)

🔑 Pedido do dono: *"para o usuario Marcelo Melz, que é o programador/administrador, poderia colocar um botão
excluir nas transferencias/solicitação/remessa"* — testes feitos na produção (remessa 3 / solicitação 1).

- 🔑 **A trava é `usuarios.programador`** (a da Liberação de telas, 180), não chave de papel:
  `licenca.exigir_programador(cur, id, mensagem)` (ganhou a mensagem). A tela esconde para os outros
  (`components/excluir-do-programador.tsx`), a API recusa com 403 de qualquer jeito.
- 🔑 **O razão continua append-only: excluir ESTORNA e só depois apaga o registro.**
  - `DELETE /transferencias/{id}` (`transferencias.excluir`): estorna saída, entrada e a perda do que não chegou
    (pelos itens e por `origem_tipo='REMESSA'`), com o motivo "Remessa N excluída"; a solicitação que ela
    atendeu volta a ABERTA; apaga a remessa (itens em cascata). ⚠️ Confere com trava se o que ENTROU ainda está
    no destino; se já foi usado, 409 e nada muda.
  - `DELETE /tarefas/transferencias/{id_envio}` (`tarefas.excluir_transferencia`, a lista de Estoque ▸
    Transferências): exclui as remessas do envio pelo caminho acima, estorna as duas pontas da interna que
    ainda não foi desfeita (`_desfazer_transferencia`, com a conferência de saldo) e apaga o `tarefa_envios`.
  - `DELETE /solicitacoes/{id}`: solicitação não lança estoque; solta os ponteiros (a remessa dela FICA, e a
    das pendências perde `id_solicitacao_origem`) e apaga.
- Auditoria registra `excluir` / `excluir_transferencia` com o antes.
- Telas: "excluir" na lista de Transferências (link vermelho), cartão "Excluir a remessa" em
  `/transferencias/[id]` e "Excluir a solicitação" em `/estoque/solicitacoes/[id]`, que levam de volta à lista.
- No ar, o Marcelo Melz (id 2) já tem `programador = true` (conferido por `quem_sou` em 10/12).
- Cobertura: `smoke_solicitacoes.py` seção 8 e `verificar-solicitacoes.mjs` seção 5. ⚠️ No roteiro, o botão do
  cartão e o da confirmação têm o MESMO texto: clicar dentro de `[role=dialog]`.

## Solicitação POR ITEM, remessa como status — tudo numa tela (11/12/2026, 1.3.98, migração 209)

🔑 Pedido do dono: *"tudo na tela de solicitação, remessa vira um status. Deixar a tela de solicitação com o mesmo
layout de inclusão da ordem de compra. Não criar uma solicitação, e sim uma lista de produtos solicitados, onde todos
estes itens podem entrar em uma remessa. Nesta remessa colocar a data para envio. Permitir imprimir, como é hoje.
Incluir um relatório para emissão dos produtos solicitados. Os itens solicitados podem ter 3 destinos [a fazer pela
matriz, ou a loja a quem foi pedido]: 1. remessa com a quantidade informada ou maior, em lote; 2. ordem de compra com
os itens selecionados; 3. remessa com quantidade menor e, com o restante, abrir uma ordem de compra e deixar essa
quantidade numa nova solicitação. Para os itens que foram para a ordem de compra, anotar que estão aguardando compra."*
Perguntado: comprado na ordem → **volta para Solicitados** (nada vai sozinho); a remessa nasce **PROGRAMADA** e só
vira EM_TRANSITO no "Enviar"; o **recebimento também** é pela tela única.

- **209**: `solicitacao_itens` (um produto por linha, quantidade na UM de estoque, urgência, observação, `status`
  SOLICITADO · AGUARDANDO_COMPRA · EM_REMESSA · RECEBIDO · CANCELADO, `id_item_origem` do restante, `id_transferencia`
  + `qtd_remessa`, `id_ordem_item`, `anotacao`, `chave` de idempotência); `transferencias.data_envio`. As solicitações
  ABERTAS da 178 foram copiadas item a item (`id_solicitacao_antiga`, idempotente); as tabelas da 178 ficam de histórico.
  Sem local de destino: a filial aponta no recebimento (182).
- Serviço `services/solicitacoes_loja.py`, rotas `/solicitados` (`routers/solicitacoes_loja.py`): pedir (`somar_em`,
  `chave`), corrigir (PUT), cancelar (lote, motivo; aguardando compra cancela a linha da ordem junto), `ordem-de-compra`
  (destino 2, `ordens_compra.adicionar` na loja que atende, observação "Para <loja> (solicitação N)"), `locais`
  (saldos por local + programadas para juntar), `remessa` (destinos 1 e 3: uma remessa por loja de destino, ou junta
  numa programada; mesmo produto+local soma na linha; a menos → item novo com o restante, COMPRAR abre a ordem ou
  PENDENTE), `remessa/{id}/enviar|data|tirar`.
- 🔑 **Ganchos**: `ordens_compra.comprar/voltar/cancelar/recusar` chamam `sincronizar_ordem` (comprado → SOLICITADO
  "Comprado em dd/mm — pronto para enviar"; cancelado/recusado → SOLICITADO dizendo isso; voltou para a comprar →
  aguardando de novo). `transferencias.receber` → RECEBIDO; `cancelar` e `excluir` → `ao_desfazer` (volta a SOLICITADO).
- ⚠️ PROGRAMADA não conta em `em_transito_por_local` e `receber` a recusa ("ainda não foi enviada"); o aviso
  `remessa_a_caminho` sai no Enviar. O aviso `solicitacao_recebida` sai **um por leva** (nada se o mesmo par de lojas
  pediu algo nos últimos 30 min), para não mandar um WhatsApp por produto.
- Tela `/estoque/solicitacoes`: quadro "Novo pedido" (o mesmo da ordem de compra: produto, quanto, para quando,
  observação; "Pedir a" com mais de uma loja), abas Solicitados · Aguardando compra · Remessas · Recebidos · Cancelados,
  filtro de loja e busca, caixinhas + "Gerar remessa" / "Gerar ordem de compra" (só itens pedidos à loja do seletor) /
  "Cancelar". `partes/janela-remessa.tsx` (data, juntar, quantidade, local com saldo, o restante), `partes/lista-remessas.tsx`.
  `/transferencias/[id]` ganhou `programada.tsx` (data, enviar, tirar item, "pedidos que ela leva"). `/transferencias`
  e `/estoque/solicitacoes/nova` redirecionam; "Remessa" saiu do menu. `/estoque/solicitacoes/[id]` fica de histórico.
- Relatório `solicitados` ("Produtos solicitados entre lojas", Estoque): situação, loja, categorias.
- Conector: `opcoes_de_solicitacao`, `solicitacoes`, `solicitar_produtos` (um produto), `gerar_remessa_de_solicitados`,
  `solicitados_para_ordem_de_compra`, `enviar_remessa_programada`, `cancelar_solicitacao`; saíram `solicitacao` e
  `atender_solicitacao`. As rotas antigas `/solicitacoes` continuam (histórico).
- Cobertura: `smoke_solicitados.py` (dentro do processo, transação desfeita: 32), `smoke_mcp_remessas.py` (reescrito).
- 🔑 **Por lista** (11/12/2026, 1.3.99, dono: *"no padrão da ordem de compra, permitir o lançamento Por lista nas
  solicitações"*): o MESMO `compras/ordens/por-lista.tsx`, agora com a prop `destino` (`DestinoDaLista`: filtro da
  busca, rascunho próprio, interpretar, unidades, gerar, frases). Na solicitação: `POST /solicitados/interpretar`
  (`ordens_compra_lista.interpretar(..., para="solicitacao")` — catálogo dos que CONTROLAM ESTOQUE, inclusive
  PRODUZIDO, só na UM de estoque) e `POST /solicitados/lote` (tudo ou nada, aprende os apelidos na mesma transação —
  a tabela de apelidos é a da ordem; apelido de produzido é ignorado lá porque não está no catálogo de compra). Sem
  item fora do cadastro: a linha sem produto vira "Falta o item" com a busca aberta. Tela: "Por lista / Um item por
  vez" (`?modo=`) e "Pedir a" da lista. Cobertura: `smoke_solicitados` seção 7.
- 🔑 **Pedir numa tela própria** (11/12/2026, 1.3.100, dono: *"na página principal somente os pedidos … adiciona um
  botão, nova solicitação, que vai para uma nova tela com este primeiro quadro"*): `/estoque/solicitacoes` só com a
  lista (abas) e o botão `#nova-solicitacao`; o quadro (Por lista / Um item por vez, "Pedir a") mora em
  `/estoque/solicitacoes/nova`. Enviada a lista, volta para Solicitados; um item por vez fica na tela para o próximo.

## Folha do inventário: contagem ou ajuste (1.3.109, 14/12/2026)
- 🔑 Dono: ordenar conferência e impressão por local, setor, categoria, produto; um produto por linha, letra
  menor; só a folha "igual ao contar no papel", em PDF ou planilha; opção **para ajuste** com Unid. estoque,
  Unid. compra e uma linha para setores/locais/categoria que faltam no cadastro.
- Rota `GET /inventarios/{id}/folha?formato=pdf|csv&tipo=contagem|ajuste` (`folha-papel.pdf` delega a ela).
  Tela: botão "Imprimir folha" abre a escolha. O relatório "Conferência" de Exportações saiu da tela.
- ⚠️ (1.3.110) A ORDEM do servidor estava certa e o dono disse que "não estava aplicada": sem setor/categoria
  na tela, a troca de categoria parecia produto fora de ordem. As duas listas (inventário e tarefa Contar)
  ganharam título por grupo (local · setor · categoria). Lição: ordenação por campo invisível precisa mostrar o campo.

## Transferência POR LISTA (15/12/2026, 1.3.125, sem migração)
🔑 Pedido do dono: *"na tela de transferência, colocar o mesmo layout de lista que temos na ordem de compra e
solicitações"*. A Nova transferência ganhou o seletor **Por lista** (padrão) / **Um item por vez** (o quadro de antes,
`TransferenciaEmLote`), na URL `?modo=`.
- Por lista: "Vai para" (local desta loja ou outra loja, que escolhe o local ao receber) e "Sai de" (um local, ou
  "onde tiver mais saldo" — produto a produto, pelo `ondeTemSaldo`, sem contar o destino; sem saldo em lugar
  nenhum, para com o nome do produto). Depois o `PedidoPorLista` com `destino` próprio e `semUrgencia`.
- Rotas novas em `routers/transferencias.py` (permissão `estoque.transferencias`): `POST /transferencias/interpretar`
  (o mesmo leitor da ordem/solicitação, `para="solicitacao"`), `POST /transferencias/apelidos` (aprende o jeito de
  escrever) e `GET /transferencias/produto/{id}` (unidade de estoque). Gravar continua `POST /tarefas/transferir`
  com chave nova (tudo ou nada; saldo negativo avisado na mensagem).
- ⚠️ Sem teste de navegador ainda (servidores parados); as rotas estão em `smoke_ordem_por_pessoa`.

## Transferências lista TODAS as remessas, de onde vierem (16/12/2026, 1.3.157, sem migração)

🔑 Dono: "esta sendo feito transferencia da matriz para a filial, esta gravando a auditoria mas não esta gerando
nada no sistema". A Josie mandou as remessas 159–163 da Matriz para a Raiz **pelo Claude** (`enviar_remessa` →
`POST /transferencias`, auditoria com origem "claude"). Elas existiam, em trânsito, e apareciam em Solicitação ▸
Remessas — mas Estoque ▸ Transferências lê só `tarefa_envios`, que só o `POST /tarefas/transferir` grava, e dizia
"Nenhuma transferência ainda". E o estoque não tinha mexido porque **remessa só lança no receber** (é de projeto).
- `consulta_transferencias` agora é um UNION: os envios + as remessas (`transferencias`) em que a loja é origem OU
  destino, menos as que já estão num envio da origem (senão a da tela sairia duas vezes). Cada linha tem `fonte`
  ("envio" | "remessa") — ⚠️ **as numerações se cruzam**: a chave na tela é `fonte-id`, e teste que procura por
  `id` tem de olhar `fonte` também (ajustados `smoke_transferencias_historico` e `smoke_remessa_filial`).
- A que VEM de outra loja traz `vinda_de`, etiqueta "a receber" e o link "receber a remessa nº N"; cancelar só
  quem despachou (rota `/transferencias/{id}/cancelar` para `fonte = remessa`).
- Suíte: `smoke_transferencias_todas.py` (transação desfeita, sem API) 10/10.

## Remessa com origem E destino por item — o Claude junta tudo numa só (16/12/2026, 1.3.158, sem migração)

🔑 Dono: "pode fazer a mudança no Claude". As 159–163 saíram em cinco porque `enviar_remessa` tinha UM local de
origem e UM de destino. Agora `POST /transferencias` aceita, por item, `id_local_origem` e `id_local_destino`
(o cabeçalho virou opcional; `id_unidade_destino` para a loja sem local). Sem destino no cabeçalho, a loja sai
do primeiro item; destino de outra loja num item → 400 "uma loja só". O destino do item é gravado JÁ no envio em
`transferencia_itens.id_local_destino` (antes só no receber), vira o `id_local_sugerido` da tela de receber e é
onde entra quem recebe sem escolher nada (ordem: escolha > item > cabeçalho > sugerido).
A descrição da ferramenta manda o Claude acumular a lista na conversa e enviar UMA remessa quando a pessoa disser
que acabou. ⚠️ Conversas diferentes = remessas diferentes: o Claude não lembra de uma conversa na outra.
Suíte: `smoke_transferencias_todas.py` 17/17; `smoke_solicitados` 35. `smoke_mcp_remessas` (pede API 9200) não rodou.

## Incluir itens e juntar remessas (1.4.01, 16/12/2026, melhoria #6)

Pedido do dono: "incluir itens em remessa que não foi recebida" e "unificar remessas: selecionar várias e gerar uma só".

- 🔑 Pode porque **o envio não escreve no razão**: até o Receber a remessa é só uma lista. Vale para PROGRAMADA e
  EM_TRANSITO; recebida e cancelada estão travadas.
- **Incluir** — `POST /transferencias/{id}/itens` (`transferencias.incluir_itens`), só a loja que MANDA (seletor do
  topo), `estoque.transferencias`. O mesmo produto do mesmo local SOMA na linha (`ON CONFLICT … qtd + qtd`). Só
  acrescenta: tirar/diminuir continua sendo cancelar (ou o "Tirar" da programada). Tela: "+ Incluir itens nesta
  remessa" na página da remessa (`transferencias/[id]/incluir-itens.tsx`). Na janela de remessa da Solicitação, o
  "Juntar na nº" agora oferece também as remessas a caminho (`gerar_remessa` aceita EM_TRANSITO; a data só muda na
  programada).
- **Juntar** — `POST /transferencias/juntar` `{ids}` (`transferencias.juntar`): mesma loja de origem e de destino e
  MESMA situação (todas programadas ou todas em trânsito — misturar faria uma programada virar enviada sem ninguém
  pedir). Fica a de **número mais baixo**; os itens das outras mudam para ela (somando) e elas ficam CANCELADAS,
  vazias, com "Juntada na remessa nº X" na observação. Vínculos levados: `solicitacao_itens.id_transferencia`,
  `transferencia_solicitacoes.id_transferencia` e o `referencias.remessas` de `tarefa_envios` (senão o Cancelar do
  envio tentaria cancelar uma remessa já cancelada). O local de entrada do CABEÇALHO da absorvida desce para os itens
  dela. Tela: caixinhas na aba Remessas da Solicitação (filtro "Programadas e a caminho") + "Juntar remessas", com
  aviso de reimprimir a folha quando há remessa a caminho.
- `tarefas._remessas_por_cancelar`: o cancelar/desfazer do envio pula remessa já cancelada (dois envios podem apontar
  para a mesma depois de juntar).
- Conector: `incluir_na_remessa` e `juntar_remessas`.
- **1.4.04 (16/12, pedido do dono): as absorvidas SOMEM** — `juntar` apaga a linha de `transferencias` depois de
  levar os vínculos (antes ficava CANCELADA com "Juntada na remessa nº X"). Pode porque remessa não recebida não lança
  no razão; o rastro é o "Juntou as remessas …" da que ficou + auditoria "juntar". Migração **231** apagou as antigas
  (no ar 160–163, juntadas na 159), só as vazias, canceladas e sem movimento. Juntar com nº que sumiu = 404.
- Suíte: `api/tests/smoke_remessa_incluir_juntar.py` (transação desfeita, 22 checagens).

## Remessa com item fora do cadastro (1.4.07, 17/12/2026, melhoria #8, migração 232)
- `transferencia_itens.id_produto` pode ser nulo: o item vai pelo NOME (`descricao_livre`, `um_livre`) com
  `sem_baixa_origem = true` — **sai sem baixa na origem** (lá ele nunca foi contado como produto; decisão do dono).
- **Apontar produto** (`POST /transferencias/{id}/itens/{id_item}/produto`, qualquer dos dois lados, só antes de
  receber): diz qual produto é. Continua sem baixa na origem.
- **Receber** (`_receber_livre`): com produto (apontado antes ou `id_produto` no conferido) → `ENTRADA_MANUAL` no
  destino pelo custo médio da loja, `origem_tipo='REMESSA'`/`origem_id=remessa` (o Excluir da remessa estorna).
  ⚠️ NÃO é `TRANSFERENCIA_ENTRADA`: essa exige o par de saída, e a apuração do CMV procura por ele. Sem produto ou
  `sem_estoque` → `recebido_sem_estoque`, só o registro. Falta de item livre não vira perda.
- Em trânsito por local ignora o livre; juntar leva o livre como está (não soma). Item livre dentro da mesma loja
  (`tarefas.transferir` interna) é recusado.
- Telas: "+ item fora do cadastro" na Nova transferência (só para outra loja) e no Incluir itens; na remessa, a
  etiqueta e "apontar produto" (janela `components/vincular-cadastro.tsx`, que mudou de nome na tela: **"vincular ao
  cadastro" virou "apontar produto"** também na Ordem de compra e no Inventário — confundia com o vínculo de códigos).
  Tarefas ▸ Receber avisa e manda apontar na remessa. Conector: `apontar_produto_na_remessa`, `descricao_livre` em
  `enviar_remessa`/`incluir_na_remessa`, `id_produto`/`sem_estoque` em `receber_transferencia`.
- Suíte: `smoke_remessa_fora_do_cadastro` (20).

## Lote 3 da análise de agilidade (17/12/2026, 1.4.10, sem migração)
- Tarefas ▸ Receber: o item fora do cadastro ganha o produto NA PRÓPRIA tarefa ("apontar produto" /
  "trocar o produto", `VincularCadastro` + `apontarProdutoNaRemessa`); antes mandava abrir a remessa.
- Tarefas ▸ Receber lista também "Chegando nas suas outras lojas" (só lojas de `eu.unidades`): o toque
  troca a loja (`definirUnidade`) e recarrega com `?abrir=<id>`, que abre a remessa. ⚠️ Recarregar é de
  propósito, como o seletor do topo — quem recebe é a loja do seletor (`_exigir_loja` no servidor).
- Estoque com "abaixo do mínimo": aviso com "Pedir a compra do que falta" → `/compras/ordens?sugestoes=1`
  (a janela de sugestões já calcula a quantidade). Só para quem tem `compras.ordem_solicitar`.
- 🔑 (1.4.11, Lote 4) **O gestor desfaz o lançamento de outra pessoa** pelas Tarefas: quem tem `estoque.ajuste` vê
  "O que a equipe lançou hoje" (`feitos_da_equipe`) e desfaz o de qualquer um da loja, fora do prazo também, COM
  motivo (400 sem ele) — o motivo vai no estorno ("Desfeito pelo gestor: …") e na auditoria. Quem lançou segue com
  as travas de sempre (15 minutos). ⚠️ `smoke_tarefas` passou a esperar 400 (não 404) do administrador sem motivo.
