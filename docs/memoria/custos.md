# Custos

> Tudo que decide quanto uma coisa custa: custo médio, custo de referência, ajuste de custo e a ordem de precedência.
> Leia antes de mexer neste módulo.

## O que já existe

- 🔑 **O custo inicial vindo do Omie** (migração 049, `importador.custos_iniciais`, botão
  **Trazer o custo inicial** em Integrações, 01/09/2026, pedido do dono). Medido na base:
  **2.323 produtos ativos que controlam estoque estavam sem custo NENHUM** — nunca entrou nota
  deles aqui e não há preço de fornecedor. Sem custo não há ficha, nem CMV teórico, nem margem:
  o prato entra na conta **valendo zero** e o food cost sai bom demais, sem nada denunciando. O
  Omie já sabe o número (o CMC da posição de estoque), e a tela só sabia COMPARAR os dois.
  🔑 **É REFERÊNCIA, não movimento — e essa é a decisão que importa.** Nada entra no razão e
  nenhum saldo muda: o CMV real continua saindo do que a casa comprou e contou. Como movimento,
  2.323 linhas erradas entrariam no CMV do período da carga e **não se apagariam** — o razão é
  append-only, e a única saída seria estornar 2.323 movimentos.
  ⚠️ **`produtos.custo_referencia` é o ÚLTIMO degrau de `custos.custo_do_insumo`**, depois do
  médio do razão e do último preço do fornecedor. A ordem é a da confiança: o médio é o que a
  casa pagou com o frete DELA rateado dentro; o preço do fornecedor é o que ela negociou; a
  referência é o que outro sistema acha — melhor que nada e pior que os dois.
  ⚠️ **Só quem NÃO tem custo**, e rodar de novo só alcança quem continua sem. Referência
  sobrescreve referência; custo de verdade, nunca.
  ⚠️ **CMC zero é PULADO.** Zero não é um custo: é o Omie dizendo que não sabe, e gravá-lo faria
  a ficha calcular com um número inventado — pior que calcular sem, porque o aviso de
  "sem_custo" some.
  🔑 **O CMC vem na unidade de LÁ, e é CONVERTIDO antes de gravar** (migração 071, 15/09/2026,
  relatado pelo dono: *"o custo também ficou estranho"*). O `ListarPosEstoque` manda o número e
  **não manda a unidade**. Enquanto a unidade de lá e a daqui coincidem — o caso de quem nasceu
  da importação e ficou como veio — não há o que fazer, e era essa a suposição calada da versão
  anterior. Basta alguém corrigir a unidade aqui para o CMC passar a ser gravado como se fosse
  por quilo: a **MANTEIGA SEM SAL ficou a R$ 315,00/KG**, que é o preço do bloco de 5 kg — cinco
  vezes o custo real, alimentando toda ficha que a usa, o CMV teórico e a margem, sem nada
  denunciando.
  A unidade do Omie passou a ser guardada em **`produtos.um_omie`** (escrita pelo importador de
  catálogo, nos dois caminhos — criação e produto que já existia), e a conversão é a **mesma da
  nota** (`custos.converter_para_estoque`): embalagem do produto primeiro, grandeza depois. E é
  uma **divisão** — R$ 315,00 o pacote ÷ 5 kg no pacote = R$ 63,00 o quilo.
  ⚠️ **Sem caminho de conversão, a linha é RECUSADA** e o motivo vai na resposta e na tela
  (`sem_conversao`). Melhor um custo que falta do que um que mente: custo errado não se anuncia,
  ele só sai na margem meses depois. A fila dos recusados fica no MESMO cartão da prévia — dizer
  só "1.900 aplicados de 2.198 conferidos" cala justamente o que dá para consertar.
  ⚠️ **`um_omie` nasce NULA e nula quer dizer "não sei"** — todo cadastro anterior à migração.
  Preenchê-la com `um_estoque` seria afirmar que ninguém nunca mexeu na unidade, que é exatamente
  a suposição que criou o defeito. Para esses, a saída é a AUDITORIA: `_trocaram_a_unidade` lista
  quem já teve `um_estoque` alterado (pela ação `troca_de_unidade` ou por um `atualizar` em que o
  antes e o depois diferem). Quem está nessa lista e não tem `um_omie` fica de fora da carga, com
  a frase mandando reimportar o catálogo; quem não está segue como sempre seguiu.
  ⚠️ **A prévia mostra as DUAS colunas** — o CMC cru com a unidade de lá e o custo convertido com
  a daqui. A diferença entre elas é a única coisa que denuncia uma embalagem errada antes de o
  número virar margem.

  ⚠️ **`custo_referencia_origem` existe para daqui a seis meses**: sem ela ninguém sabe se
  aquele número foi importado ou digitado, e é essa diferença que decide se ele pode ser
  sobrescrito sem perguntar.
  ⚠️ **A prévia vem antes, sempre** (`GET /omie/custos-iniciais/previa`): mesma varredura, sem
  gravar. Com 2.323 produtos, descobrir o efeito depois é tarde. E o de-para é
  `vinculo.por_codigo_omie` — a coluna e depois os apelidos, senão o principal que absorveu um
  duplicado ficaria de fora.
  ⚠️ **A suíte provava a precedência lançando uma ENTRADA no produto da conferência** — e o
  razão é append-only: o saldo ficava lá e a rodada seguinte falhava em "o saldo daqui é zero",
  acusando um defeito que não existia. Agora ela usa produto próprio e escreve o
  `custo_referencia` direto. **Teste que deixa rastro derruba a próxima; aqui o rastro seria
  permanente.**

- 🔑 **A saída provisória saía por ZERO enquanto o cupom da mesma venda mostrava o custo**
  (`estoque._ultimo_medio_conhecido`, 10/09/2026, relatado pelo dono). O "último médio
  conhecido" só olhava para dentro do próprio razão — `estoque_saldos.custo_medio` e o
  `custo_medio_apos` do último movimento. Produto que nunca recebeu nota não tinha nem um nem
  outro, então a baixa saía a R$ 0,00, e o saldo (negativo) ficava com médio zero: a tela
  Saldos e movimentos mostrava R$ 0,00 para o produto que a tela do produto mostrava a R$ 2,76.
  🔑 **Duas respostas para a MESMA venda.** O item de venda congela o custo pela cascata de
  `custo_do_insumo` (`origem_custo = 'referencia'`), então o cupom estava certo o tempo todo —
  quem estava sozinho era o razão. Agora o último degrau do helper é a própria cascata:
  fornecedor e referência entram, e a regra continua existindo num lugar só.
  ⚠️ **É o caso mais comum da casa, não uma borda**: catálogo importado do Omie, custo inicial
  trazido junto pelo botão de Integrações, PDV vendendo antes de a primeira nota chegar. Medido na base local:
  92 movimentos provisórios a zero.
  ⚠️ **A saída continua PROVISÓRIA.** Preço de fornecedor e referência são a melhor estimativa
  disponível, não o que a casa pagou; é o filtro "só custo provisório" que aponta o que rever
  quando a nota entrar.
  ⚠️ **Zero segue possível — e aí é verdade**: ninguém sabe quanto custa. O que não podia era
  zero por o razão olhar só para si mesmo com o número a uma consulta de distância.
  ⚠️ **As linhas já gravadas ficam a zero.** O razão é append-only e correção é estorno; o
  conserto natural é a primeira entrada do produto, que sobre saldo negativo grava o médio
  novo. Ponteiro em [`estoque.md`](estoque.md).
  ⚠️ **A suíte prova sem deixar rastro**: o `custo_referencia` vai direto no cadastro, nunca por
  uma entrada — mesma armadilha do teste de precedência acima, e aqui o rastro seria permanente.

- 🔑 **A TELA e a FICHA diziam custos diferentes do mesmo produto** (10/09/2026, achado na
  varredura do módulo). A cascata (`custo_do_insumo`) pondera só
  `quantidade > 0 AND custo_medio > 0`; os saldos agrupados, a visão da rede e a posição
  exportada ponderavam TUDO — inclusive prateleira negativa. Medido: câmara com 10 kg a R$ 40 e
  bar com −2 kg a R$ 52 davam **R$ 37,00 na tela e R$ 40,00 na ficha**, no mesmo instante; com
  o bar a custo zero, **R$ 50,00 contra R$ 40,00**.
  🔑 **A tela adotou o recorte da cascata** (decisão do dono). Saldo negativo é DÍVIDA, não
  mercadoria, e o custo dele é provisório: deixá-lo pesar no médio seria uma estimativa
  corrigindo o que a casa realmente pagou.
  ⚠️ **O `valor` continua somando TUDO**, de propósito — ele responde "quanto vale o que está
  aqui", e o negativo faz parte dessa conta. Então `valor` PODE não ser
  `quantidade × custo_medio` na mesma linha: são duas perguntas, e a de dinheiro é a do custo.
  A checagem antiga de `smoke_estoque` afirmava a igualdade e continua valendo — mas só porque
  naquele cenário as duas lojas estão positivas; o comentário agora diz isso.
  ⚠️ **Eram QUATRO cópias do ponderado** (`custos.py`, dois lugares em `estoque.py`,
  `exportacao_catalogo.py`). Foi assim que a divergência nasceu: a que decide dinheiro mudou e
  as três que mostram não acompanharam.

- ⚠️ **Cópia congelada acompanha a largura da ORIGEM.** `cmv_movimentacao.codigo` era
  `varchar(20)` contra `produtos.codigo varchar(40)`: **fechar o mês estourava com 500** assim
  que a base tinha um código real de 40 caracteres. Migração 026. É a terceira vez que largura
  de coluna quebra com dado de verdade (catálogo do Omie e NCM foram as outras).

- ⚠️ **`lancar()` devolve `custo_exato` além de `custo_total`.** O razão guarda dinheiro em
  centavos, mas quem ENCADEIA custo (a produção soma consumos para achar o custo do prato)
  precisa do valor sem arredondar: a produção somava 4,48 + 4,98 = 9,46 onde a conta era
  9,455, e o prato nascia a 0,946 em vez de 0,9455 — meio centavo por unidade que reaparece
  multiplicado no CMV teórico.

- **`services/custos.py` é o único lugar que sabe quanto custa um insumo**: custo médio do
  estoque, com o último preço do fornecedor como reserva. Dinheiro em `Decimal`.

- **O médio segue a ordem de LANÇAMENTO, não a data do movimento** — data serve ao relatório;
  recalcular por data faria o CMV de ontem mudar sozinho.

- 🔑 **Preço × custo no tempo — a primeira tela da Precificação** (`services/preco_custo.py`,
  `GET /cmv/preco-custo/{id}`, tela `/precos`, 05/10/2026). O estudo inteiro está em
  [`docs/precificacao-estudo.md`](../precificacao-estudo.md); esta parte só LÊ, e por isso veio
  primeiro — não depende de nenhuma das decisões em aberto da configuração.
  🔑 **Três fontes, e a tela DIZ qual usou**: preço de venda de `produto_precos` (o da loja
  manda; sem ele, o da casa); custo de quem tem FICHA pelo `venda_itens.custo_ficha_unitario`
  congelado em cada venda; custo de quem se revende pelo `custo_medio_apos` do razão. Quem tem
  ficha e ainda não vendeu cai no razão em vez de mostrar gráfico vazio.
  ⚠️ **A ficha não tem série própria**: o custo dela é calculado na hora, com o preço de hoje
  dos ingredientes. O congelado na venda é a fotografia certa, mas só existe nos dias em que
  houve venda — a linha segue o último custo conhecido, e a frase embaixo do gráfico diz isso.
  ⚠️ **Degrau, não diagonal.** Preço e custo valem até a próxima mudança; a API devolve só as
  datas em que algo mudou (mais as pontas), e o gráfico desenha `H…V…`.
  ⚠️ **Sem custo é NULO, nunca zero** — zero faria a margem do trecho sair em 100%. A suíte cobra.
  ⚠️ **A janela começa onde o sistema começa a saber algo**: produto de um mês, visto em doze,
  teria onze meses vazios à esquerda e o desenho espremido na beirada.
  ⚠️ **O primeiro preço não é "mudança"**: contá-lo faria todo produto novo aparecer com uma.
  ⚠️ **A margem tem gráfico PRÓPRIO**, e não um segundo eixo: duas escalas no mesmo desenho
  inventam uma relação que não existe. As cores das séries (`#2a8a5c`, `#3d6fc4`) foram
  validadas para daltonismo e a do custo é tracejada — não trocar por gosto.
  ⚠️ **Sem migração e sem permissão nova**: usa `cmv.painel`/`cmv.relatorios`, a mesma chave da
  "Margem por prato" (é a mesma informação, vista no tempo). As chaves `precificacao.*` do
  estudo nascem com a Configuração.
  ⚠️ **No menu, é um grupo "Preços" de um item só** (vira item direto). Fora do grupo do CMV de
  propósito: o dono pediu o CMV direto na lateral, e um segundo item o faria voltar a ser pasta.
  ⚠️ **O produto mora na URL** (`/precos?produto=ID`), para a tela ser destino de link.
  Cobertura: `tests/smoke_preco_custo.py` (25 checagens) e o bloco de Preços no `verificar.mjs`.
  ⚠️ A suíte insere a vigência antiga de preço por SQL (a tela só grava preço com a data de
  hoje) e apaga o que criou — é fixture de `produto_precos`, não do razão.

## Armadilhas já pagas

- ⚠️ **O ajuste de custo é MAIS UM TIPO na tela de Ajustes, um produto por vez** — não um
  processo em lote com tela própria. A primeira versão fez lote (`/ajustes/lote`,
  `/ajustes/custo`, item no menu) e o dono pediu igual aos outros quatro: mesma tela, mesma
  forma. O lote saiu; o que ficou do backend é `POST /ajustes/custo` (recebe lista, a tela
  manda uma) e `POST /ajustes/custo/previa`. `ajuste_lotes` continua no banco e recebe um lote
  de UM por ajuste — é o que guarda autor e observação e amarra o movimento por
  `origem_tipo = 'AJUSTE_LOTE'`. **Quantidade tem porta própria e mais antiga**
  (`/estoque/entradas`, `/saidas`, `/transferencias`); o lote de estoque virou código morto e
  foi removido.
  ⚠️ **A prévia é pedida ao SERVIDOR no blur do campo**, não recalculada em TypeScript: seria a
  segunda versão da mesma regra, e as duas divergiriam no primeiro caso de borda.
  ⚠️ O campo de quantidade **some** no tipo custo — mostrá-lo desabilitado sugeriria que alguma
  quantidade se move.

- 🔑 **Movimento de quantidade ZERO some das somas que ramificam por sinal.** O ajuste de custo
  (migração 039) reavalia o estoque sem mover mercadoria: `quantidade = 0`, `custo_total <> 0`.
  A CTE da movimentação ramificava só em `quantidade > 0` e `< 0`, então ele caía em nenhum dos
  dois lados e o valor sumia — enquanto o estoque FINAL, que sai da fotografia do razão, já o
  incluía. A identidade `inicial + entradas − saídas = final` parou de fechar, e a diferença era
  exatamente o reavaliado. **Três suítes caíram de uma vez.** Agora o valor entra pelo SINAL do
  `custo_total` quando a quantidade é zero. ⚠️ A quantidade continua fora (é zero mesmo): a linha
  mostra valor sem unidade, que é literalmente o que aconteceu.
  ⚠️ **O sinal do efeito é contraintuitivo e precisa estar escrito na tela**: subir o custo do
  estoque AUMENTA o estoque final, e o CMV é `inicial + compras − final` — estoque mais caro,
  CMV **menor**. A prévia diz isso em reais antes do botão.
  ⚠️ **Teste de tela que desvia tem de VOLTAR.** As checagens novas navegavam para
  `/ajustes/lote` e `/ajustes/custo` e o bloco seguinte supunha estar em `/ajustes` — a suíte
  morria procurando campos numa página que não os tem, longe da causa.

- 🔑 **O custo do produto passou a ter onde ser CONSULTADO** (`GET /produtos/{id}/custo`, cartão
  **Custo** + botão **Histórico** na tela do produto, 03/09/2026, pedido do dono). O número já
  alimentava ficha, CMV teórico e margem, mas nenhuma tela o mostrava: para saber quanto custava
  um insumo era preciso abrir uma ficha que o usasse.
  🔑 **E a "Memória de cálculo" não cobria o caso.** Ela explica o custo MÉDIO, que nasce de
  movimento — numa casa que importou o catálogo e ainda não lançou nota ela sai VAZIA, enquanto o
  custo de referência responde pela cascata sem aparecer em lugar nenhum. Foi exatamente o
  sintoma relatado depois da carga do Omie.
  ⚠️ **A ORIGEM vem junto do valor, sempre.** "R$ 20,03" sozinho não responde se é o que a casa
  pagou, o que o fornecedor cobra ou o que outro sistema acha — três coisas que valem diferente.
  ⚠️ **Sem custo é "—", nunca R$ 0,00.** Zero é uma afirmação, e é o número que faz o food cost
  sair bom demais sem ninguém desconfiar.
  ⚠️ **NÃO se criou tabela de histórico, e não é economia.** O razão já é a memória do custo:
  `estoque_movimentos.custo_medio_apos` guarda o médio depois de cada movimento. Tabela nova
  nasceria vazia para tudo o que já aconteceu e criaria duas versões da mesma verdade. Só as
  linhas em que o médio MUDOU entram (`lag` por local) — listar todas viraria extrato de estoque.
  ⚠️ **As outras duas pontas da cascata não têm série, e a janela DIZ isso**:
  `produto_fornecedor.ultimo_preco` e `produtos.custo_referencia` guardam só o valor corrente e a
  data dele. Mostrá-los como linha do tempo faria parecer que o sistema sabe o que não sabe.
  ⚠️ Pede `estoque.saldos`, a mesma chave da memória de cálculo: custo é dado de ESTOQUE e não
  vira dado de cadastro por estar na tela do produto.

- 🔑 **As vendas antigas que entraram valendo ZERO passam a ser custeadas** (`custos_iniciais`,
  `_custear_vendas_sem_custo`, 03/09/2026, pedido do dono). Trazer o custo para o produto
  consertava METADE do problema: o item de venda guarda o custo congelado do dia da venda, e os
  que entraram antes de existir custo ficavam com nada — contando zero no CMV teórico, que é o
  que faz o food cost sair bom demais sem nada denunciando. Medido: 2.121 de 2.122 itens sem
  custo.
  🔑 **É a MESMA regra que o vínculo de cadastros já aplicava** (`fundir`): só quem está sem
  custo é tocado. Item com número guarda o que se sabia no dia da venda.
  ⚠️ **Mês FECHADO fica de fora — a fronteira que não se cruza.** Ele já foi ao contador. O
  relatório dele sobreviveria (o fechamento congela `cmv_teorico` e a movimentação por produto),
  mas reescrever as linhas por baixo faz o número congelado deixar de se reproduzir a partir dos
  dados — e reabrir o período o mudaria sozinho. A suíte prova nos DOIS sentidos: fechado não
  recusteia, aberto recusteia o mesmo item.
  ⚠️ **A origem vai GRAVADA** (`origem_custo`). A referência é o degrau mais fraco da cascata:
  congelar um palpite dentro do CMV de um mês passado só é aceitável porque a linha diz que é um
  palpite. Sem essa marca, isto não deveria existir.
  🔑 **O escopo errado devolveu ZERO, e o erro ensina onde o custo anda.** A primeira versão
  recalculava só as vendas dos produtos que acabaram de receber referência — e o custo do Omie
  cai nos INSUMOS comprados, enquanto quem foi vendido são os itens do cardápio do PDV, cadastros
  diferentes: dos 215 produtos vendidos, ZERO recebeu referência. O ganho chega ao prato pela
  FICHA, cujos insumos agora têm custo. Varre-se todo item sem custo, não os da carga.
  ⚠️ **Custo nulo continua NULO, não vira zero** — é justamente a afirmação falsa que se está
  corrigindo. Sobraram 213 produtos vendidos sem custo porque não têm ficha; a cada ficha nova,
  rodar o custo inicial de novo os alcança.

- 🔑 **O custo médio passou a ser da LOJA, não da prateleira** (migração 064, 11/09/2026, pedido
  do dono: "hoje temos produto com custo em um local, porém em outros locais não tem. gostaria
  que neste primeiro momento o custo fosse geral"). `estoque_saldos` tem uma linha por
  `(unidade, local, produto)`, cada uma com o seu `custo_medio` — e o efeito prático era a saída
  pela prateleira que nunca recebeu nota sair **de graça**, o mesmo defeito de custo zero que
  este projeto já perseguiu por três caminhos diferentes.
  ⚠️ **`parametros.custo_por_local` é a chave, e nasce FALSA** — o padrão é geral, o que muda o
  comportamento de quem já está rodando. É o pedido. Ligar volta ao médio por prateleira, que
  faz sentido para quem compra o mesmo item por preços diferentes em depósitos diferentes.
  ⚠️ **A QUANTIDADE continua sempre da prateleira**, e a conferência de saldo insuficiente
  também: não se tira da despensa o que está no bar. Só o custo é que é da loja.
  ⚠️ **A base do médio é o ponderado das prateleiras POSITIVAS com custo** (`_travar_custo_da_loja`),
  o mesmo recorte da cascata. E a trava pega todas as linhas do produto em ordem de `id_local`,
  ANTES de qualquer escrita: travar a do movimento primeiro e as outras depois deixa duas
  requisições se cruzarem em ordens diferentes, que é a receita do impasse.

- 🔑 **A entrada REDISTRIBUI valor entre as prateleiras, e os DOIS lados têm de virar movimento.**
  Duas versões da propagação estiveram erradas, e a bateria mediu as duas:
  1. **`UPDATE` calado nas outras prateleiras.** `estoque_saldos` é a fotografia de HOJE, mas
     quem responde pelo passado — estoque inicial e final do CMV, movimentação por produto,
     valor numa data — é o `saldo_apos`/`custo_medio_apos` do último movimento daquela
     prateleira. Os dois passaram a discordar em **R$ 273,20** e a soma dos grupos deixou de
     fechar com o CMV do período.
  2. **Lançar só nas OUTRAS.** A prateleira que RECEBEU a mercadoria também é reavaliada: 10
     unidades entrando a R$ 30 numa loja cujo médio vira R$ 24,76 valem R$ 247,62, não R$ 300.
     A identidade `inicial + entradas − saídas = final` abria exatamente no que a vizinha tinha
     ganhado.
  ⚠️ **A soma dos ajustes de uma entrada é ZERO** — valor não nasceu nem morreu, só mudou de
  lugar. É essa soma que denuncia o lado que falta, e é ela que `smoke_custo_geral` afirma.
  ⚠️ **Saída não gera ajuste nenhum** (ela não mexe no médio), e prateleira com saldo zero
  também não: zero vezes qualquer coisa é zero, a fotografia continua batendo, e ela só recebe
  o `UPDATE` — que é o que faz o local que ainda não viu o produto já nascer sabendo o custo.

- 🔑 **Unificar o que já estava cadastrado é LANÇAMENTO, não conserto de dado**
  (`/ajustes/custo-geral/previa` e `/ajustes/custo-geral`, prévia e botão único). Cada
  prateleira com saldo vira um `AJUSTE_CUSTO` (migração 039) num lote com observação; um
  `UPDATE` calado mudaria o CMV do período sem nada explicando de onde veio, e o painel tem uma
  linha própria justamente para essa pergunta. Medido na base local: 10 prateleiras,
  R$ 240,00 de efeito no estoque e a linha "ajuste de custo" do CMV andando −240,00 (o inverso,
  como documentado: estoque mais caro, CMV menor).
  ⚠️ **Prateleira com saldo ZERO vai por `UPDATE` mesmo** — não há valor a reavaliar, e um
  movimento de diferença zero só sujaria o razão. A prévia conta as duas separadamente: juntar
  faria a pessoa aprovar uma reavaliação achando que estava preenchendo campo vazio.
  ⚠️ **No modo geral, `_ajustar_um` propaga** para as outras prateleiras, uma linha para cada —
  senão a tela que existe para corrigir custo reintroduziria a divergência que o custo geral veio
  acabar. Por isso a unificação chama o ajuste uma vez por PRODUTO, não por prateleira: chamá-lo
  prateleira a prateleira somaria o efeito em dobro.
  ⚠️ `smoke_estoque` 9f liga `custo_por_local` porque o cenário dele EXIGE prateleiras
  discordando — no modo geral esse cenário não pode existir — e desliga logo depois: a base é
  compartilhada.

- 🔑 **A conferência do custo de REFERÊNCIA** (`services/custo_referencia.py`,
  `GET /ajustes/custo-referencia/previa` e `POST /ajustes/custo-referencia`, cartão na aba
  "Ajuste de custo", 05/10/2026, relatado pelo dono). O ANA & GRAZI VINHO ROSÉ era vendido a
  R$ 109,00 e aparecia custando **R$ 264,00 — o preço da caixa de seis** —, enquanto o razão do
  mesmo produto saía a R$ 44,00. A referência **não tinha tela de edição**: o número errado
  ficava até a primeira nota chegar, alimentando ficha, CMV teórico, margem e a Precificação.
  ⚠️ **Por que o razão dizia 44 e o cadastro 264**: a saída sem saldo grava o custo do dia na
  prateleira, e `_ultimo_medio_conhecido` lê a prateleira ANTES da cascata. Já
  `custo_do_insumo` ignora prateleira sem saldo positivo e cai na referência. Quando a
  referência muda depois da primeira venda, os dois passam a dar respostas diferentes — e é
  essa discordância que a conferência usa como testemunha.
  ⚠️ **Não se descobriu o que levou a referência de 44 para 264 naquele produto** (a data
  `custo_referencia_em` não mudou, então não foi nova carga do Omie; troca de unidade e fusão
  são os caminhos que reescrevem o valor sem mexer na data). A conferência não depende da
  causa: compara o número com o que o resto do sistema sabe.
  ⚠️ **Só entra quem HOJE é custeado pela referência** — sem prateleira valorada com saldo e sem
  preço de fornecedor. Nos outros a referência está parada, sem efeito.
  ⚠️ **Duas testemunhas: o razão e o preço de venda.** Discordância de uma vez e meia com o
  razão sugere o valor do razão; custo acima do preço de venda sugere a divisão pela embalagem,
  se ela trouxer o custo para baixo do preço. **`confianca: "alta"` só quando duas coisas
  independentes concordam** (razão + fator da embalagem, ou razão + preço) — é o que a tela traz
  marcado. O resto vem desmarcado, com o campo editável: é palpite.
  ⚠️ **Insumo sem razão e sem preço de venda fica de fora**: não há contra o que comparar. Esse
  só se acerta pela nota.
  ⚠️ **É `UPDATE` no cadastro, não movimento** — a referência não é razão. A origem vira
  `CORRECAO`, e cada produto ganha a linha dele na auditoria (`custo_referencia_corrigido`) com
  o antes e o depois.
  ⚠️ **As vendas que congelaram a referência errada são recalculadas** (`origem_custo =
  'referencia'`, só dos produtos corrigidos, só em período ABERTO — a mesma fronteira de
  `_custear_vendas_sem_custo`). ⚠️ O prato que usa o produto como INSUMO de ficha não é
  recalculado: o custo de ficha congelado no item fica como estava.
  ⚠️ **A prateleira não é tocada.** Se o valor confirmado for diferente do que o razão guarda,
  a próxima saída sem saldo ainda sai pelo custo da prateleira — o caminho para isso é o
  Ajuste de custo, ao lado.
  O conector tem a leitura (`custos_de_referencia_suspeitos`); gravar é só pela tela.
  Cobertura: `tests/smoke_custo_referencia.py` (32 checagens) e o bloco de Ajustes no
  `verificar.mjs`.

## O custo unitário da ficha é o da PORÇÃO — em todo lugar (migração 094, 26/09/2026)

🔑 **Pedido do dono:** *"na venda o custo da ficha técnica está indo por KG, não por
unidade/porção, que é a correta. No produto mostra a por porção, mas na venda considera o
custo por KG. Organizar o sistema para sempre considerar a porção no custo unitário de uma
ficha técnica."* (Repete a decisão de 13/09, que só tinha chegado à tela do produto.)
- **Uma função só**: `custos.custo_unitario_da_ficha`. Usam: a venda (`cmv.custo_teorico_do_produto`,
  o custo CONGELADO no item), a tela do produto (`custo_provisorio_da_ficha`), os kits e tudo
  que passa pela cascata teórica. Duas contas tinham divergido: a venda fazia `total ÷ rendimento`.
- A regra: **porções > 1 → total ÷ porções, sempre** (inclusive produto estocado em KG).
  **Sem porções** (receita inteira = uma), a porção seria o LOTE, então vale a ponte da
  produção `custos.unidades_por_receita` (rendimento na unidade do produto, ou a grandeza
  G↔KG); sem ponte, o rendimento cru.
- 🔑 `unidades_por_receita` é também a ponte do ESTOQUE (`estoque._rendimento_em_estoque`
  agora só a chama e recusa quando ela devolve None) — cópia dupla da regra foi o que deu o bug.
- ⚠️ O caso que o dono via: **cookie** (8,535 KG em 65 porções, produto em UN) congelava
  R$ 32,41 por cookie (o custo de 1 KG de massa) em vez de R$ 4,26. Na base real, o Bolinho
  Amêndoas e Amora tinha 2 vendas a ~R$ 29,68 em vez de ~R$ 2,80.
- **Migração 094** corrige o custo congelado das vendas antigas: `× rendimento ÷ porções`
  (preserva o preço dos ingredientes do dia). Só produto com UMA configuração de rendimento
  em todas as versões da ficha; nunca período de CMV FECHADO. Idempotente pela marca
  `venda_itens.custo_revisto` (nula nas antigas, `true` por padrão nas novas).
  ⚠️ Não corrige item de KIT cujo componente tinha ficha (o custo do kit é a soma, gravada
  sem decompor) — vendas de kit anteriores a 26/09 podem ter o componente inflado.
- ⚠️ Armadilha conhecida (não resolvida aqui): produto estocado em KG e vendido "por porção"
  no PDV baixa 1 KG por venda. O custo agora é o da porção, mas a BAIXA segue a unidade de
  estoque — produto vendido em porção deve ser contado em UN.
- Cobertura: `smoke_custo_por_porcao.py` (19) e `smoke_rascunho_e_provisorio.py`.

- 🔑 **O custo que alguém DIGITA no cadastro** (`PUT /produtos/{id}/custo-informado`, botão
  "Informar custo" no bloco de custo do produto, 08/10/2026). Pedido do dono: *"temos o produto
  Água, que é água encanada, não tem estoque, mas precisa ter custo, e não conseguimos informar
  este custo em local nenhum."* Vai para `custo_referencia` com a origem **`MANUAL`** — o mesmo
  ÚLTIMO degrau, que só responde sem médio e sem fornecedor. Permissão `estoque.custo`.
  - ⚠️ **Não é ajuste de custo médio.** Em produto com estoque o número fica guardado e não
    responde; a rota devolve `responde: false` e a janela avisa antes de gravar.
  - ⚠️ **A carga do Omie não passa por cima do `MANUAL`** (`importador.custos_iniciais`).
    `CORRECAO` continua podendo ser sobrescrita, como antes — não mexi nessa regra.
  - ⚠️ O bloco de custo da tela do produto só aparecia com `controla_estoque`; agora aparece
    para todos (com `estoque.saldos`), senão a Água não teria onde mostrar nem informar.
  - ⚠️ `corrigir` pulava quando o número era igual; agora só pula se a ORIGEM também for a
    mesma — confirmar à mão o que veio do Omie é o que protege da próxima carga.

- 🔑 **Dentro de uma receita, o produzido sem custo apurado vale o que a ficha DELE prevê**
  (`_custo_pela_ficha_do_produto`, origem `ficha_provisoria`, 08/10/2026). Pedido do dono:
  *"tenho uma ficha que não foi produzida ainda … caso utilize ela em outra ficha, o custo
  desta nova ficha não consegue demonstrar."* O produto produzido usado como INSUMO comum (não
  como sub-ficha) caía em "sem preço" até a primeira produção.
  - ⚠️ **Mora em `_custos_das_linhas`, NÃO em `custo_do_insumo`** — a decisão de 13/09 continua
    de pé: aquela cascata também valoriza estoque e baixa por vínculo. Aqui o teórico só
    responde dentro de outra receita, e marcado.
  - ⚠️ **Por unidade de ESTOQUE** (`unidades_por_receita`), não por porção: a linha já foi
    convertida para a unidade de estoque do insumo. Sem ponte, ou com a ficha de baixo
    incompleta, não há número.
  - `custo_da_ficha` e `custo_previsto` devolvem `itens_provisorios`; a tela da ficha avisa na
    linha e no total. `custo_teorico_do_produto` devolve a origem **`ficha_provisoria`** para a
    receita homologada e completa que depende de uma previsão — é o que a venda congela e o que
    a Precificação etiqueta como "custo provisório" (junto com as de rascunho).
  - Produziu uma vez, o médio volta a responder e a marca some.

- 🔑 **Ingrediente que não controla estoque entra no CUSTO da produção e não sai de lugar
  nenhum** (`estoque.produzir`, 08/10/2026). `lancar` recusa esse produto, e a recusa derrubava
  a produção INTEIRA de qualquer receita com água — achado pela suíte, não pelo dono. Agora a
  linha soma `quantidade × custo_do_insumo` no custo do lote, aparece em `consumos` com
  `sem_estoque: true`, e a folha de produção (`previsao_producao`) não diz que falta.
  - ⚠️ Sem custo conhecido soma ZERO, calado: a ficha já avisa "sem preço" antes.
  - Cobertura dos três: `tests/smoke_custo_informado.py` (37).

## Custo CENTRALIZADO numa loja (migração 208, 11/12/2026, 1.3.95)
🔑 Pedido do dono: *"os custos da filial estão bem fora da realidade, pois as produções estão sendo feitas na matriz
e por alguns custos errados na filial que ainda não receberam entradas ficam muito errado. Como a produção e as
entradas são somente pela matriz, gostaria de uma configuração na empresa para utilizar Custo centralizado em
determinada loja"*. Perguntado o alcance, escolheu **"tudo, até o estoque"** (não só ficha/CMV teórico).
- `empresa.custo_central_unidade` (vazio = cada loja com o seu). Serviço `services/custo_central.py`; cartão
  "Custo centralizado" em Administração ▸ Empresa (`admin.empresa`), com PRÉVIA antes de aplicar.
- `custos.custo_do_insumo(cur, p, loja)`: o degrau do médio usa a central (`unidade_de_custo`). Sem loja, a rede.
- `estoque.lancar` numa loja SUBORDINADA: antes de mexer, `reavaliar_loja` põe as prateleiras dela no médio da
  central (diferença vira `AJUSTE_CUSTO`, origem `CUSTO_CENTRAL`); entrada E saída valem esse médio — inclusive nota
  lançada direto na filial (o valor da nota fica no financeiro). Produto que a central não sabe quanto custa
  (`medio` = None) segue o caminho de sempre.
- Na CENTRAL, toda entrada chama `propagar` (as outras lojas ativas acompanham por `AJUSTE_CUSTO`); idem
  `ajustes._ajustar_um` e o `reprocessar` aplicado. ⚠️ A data da reavaliação é a do fato; se o período da outra loja
  estiver fechado nela, vai com a data de hoje.
- Na subordinada são RECUSADOS ajuste de custo e reprocessar (seriam desfeitos no próximo movimento).
- ⚠️ Só lojas ATIVAS entram (prévia, alinhamento e propagação). Na base local há dezenas de filiais de teste inativas.
- ⚠️ Travas: a subordinada lê a central sem travar; a central, ao propagar, trava as prateleiras das outras — uma
  ordem só, sem impasse.
- Ligar = `aplicar` alinha tudo de uma vez (AJUSTE_CUSTO por prateleira com saldo; UPDATE nas zeradas). Desligar
  não reescreve nada: cada loja segue do custo que ficou.
- Cobertura: `smoke_custo_central.py` (24, inclui "o razão fecha" — Σ dos movimentos = saldo × médio — nas duas
  lojas) e `verificar-custo-central.mjs` (9). Rodaram verdes também estoque, custo geral, ajustes, CMV, duas lojas,
  produção, transferências, remessa, reprocessar, preço×custo.
