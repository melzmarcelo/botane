# Cadastros

> Produtos, pessoas e as tabelas de apoio — o que todo o resto referencia.
> Leia antes de mexer neste módulo.

## O que já existe

- 🔑 **"Valor informado pelo caixa"** (`produtos.preco_no_caixa`, migração 194, 1.3.55, pedido do dono
  de 07/12/2026): entrega, vale-presente e outros em que o PDV pede o valor na hora (a tabela de
  preço do PDV devolve 0 para eles). Marcação MANUAL no cartão Valores do produto (`#preco_no_caixa`);
  marcado, a tela mostra "Valor informado pelo caixa" no lugar do preço, esconde o preço da loja, a
  lista mostra "no caixa" e o relatório "Preços a acertar no PDV" o deixa fora (contado à parte).
  ⚠️ Não apaga o preço gravado: desmarcar volta a valer o que estava. Ler isso do cadastro do PDV
  automaticamente ficou para quando a credencial local do PDV voltar. Cobertura: `smoke_precos_pdv`.

- 🔑 **A busca de produto ignora acento e a ordem das palavras** (migração 169, 01/12/2026). No
  ar, "pão" achava 0 e "pao" achava 17: o cadastro está quase todo sem acento, e o corretor do
  celular põe o acento sozinho. Uma regra só, no banco:
  `busca_norm(concat_ws(' ', p.nome, p.codigo)) LIKE ALL (busca_padroes(%s))`. Vale em produtos,
  fichas, saldos (todas as visões), razão e nos relatórios deles.
  - ⚠️ `%`, `_` e a barra invertida digitados são texto, não curinga.
  - ⚠️ `translate`, e não a extensão `unaccent`, que depende da permissão do banco do ar.
  - O código EXATO vem primeiro, e a `BuscaCadastro` o escolhe mesmo com outros resultados.
  - Na tela, a mesma regra é `casaBusca` (`web/lib/texto.ts`): receitas e contagem.
  - ⚠️ Pessoas, notas, vendas e catálogos ainda buscam como antes.

- 🔑 **Filtro "PDV" na lista de produtos** (1.3.13, pedido do dono, 10/11/2026): Todos / Vende
  no PDV / Não vende no PDV (`#produtos-pdv`, `?pdv=sim|nao` na URL). A regra é a da aba PDV
  da ficha — **marcado (`integrado_pdv`) OU com `codigo_pdv`** —, nunca só `integrado_pdv` (ver
  "Vai ao PDV NÃO é integrado_pdv" abaixo). É do servidor: `GET /produtos?no_pdv=true|false`.
  O relatório "Cadastro de produtos" tem o mesmo recorte (filtro `pdv_produto`, que precisou
  entrar também na classe `_Filtros` de `routers/exportacoes.py` — sem ela o parâmetro era
  ignorado em silêncio). Cobertura: `smoke_produtos_pdv.py` e a seção 5b do
  `verificar-grade-produtos.mjs`.

- 🔑 **`em_uso` virou três estados** (1.1.151, auditoria de 29/10/2026): `true` = em uso, `false`
  = o AVESSO (rascunho que ninguém toca: sem nota aberta, sem venda em 30 dias, sem saldo),
  ausente = sem recorte. Na tela, "Rascunho parado". ⚠️ "Parado" não é "nunca usado": vendido há
  40 dias também é parado. Arquivar em lote NÃO foi feito de propósito — a limpeza dos rascunhos
  no ar é da equipe, pela tela. Cobertura: `smoke_fila_e_rascunhos.py`.

- 🔑 **Botão Importar na lista de produtos** (1.1.121, 22/10/2026, pedido do dono: *"colocar um
  botão Importar … opções do PDV ou do Omie. Aí realiza a busca e mostra os novos produtos, com
  um checkbox, padrão marcado … Na opção PDV, atualizar os preços também, mas isto não precisa
  aprovação, somente atualizar"*). `produtos/importar-produtos.tsx`.
  - Duas rotas por origem: `POST /pdv/produtos-novos` e `POST /omie/produtos-novos` LISTAM o
    que não existe aqui; `…/produtos-novos/importar` com `{codigos}` cria SÓ os marcados, em
    rascunho, pelos MESMOS importadores (`cardapio.importar(so_codigos=…)` e
    `importador.importar_catalogo(so_codigos=…)`). Com `so_codigos`, o resto do cardápio/catálogo
    nem é alinhado nem completado — quem marcou alguns não pediu a varredura inteira.
  - "Já existe" é a mesma cascata do importador, sem nome: PDV = código do PDV (campo ou
    apelido), EAN, `PDV-<codigo>` (`cardapio._ja_existe`); Omie = `codigo_omie` ou apelido
    (`importador._do_catalogo_ja_existe`, que o `importar_catalogo` também passou a usar).
  - ⚠️ **A busca do PDV GRAVA os preços** dos que já existem — é a parte sem aprovação — mas
    segue o dono do preço (`_preco_e_do_pdv`): com o envio ao PDV ligado, não traz e a frase diz
    por quê. O prato que nasce leva o preço do PDV (`precos_tambem=True`).
  - ⚠️ **Desmarcar não é "nunca trazer".** A busca de vendas do PDV e a sincronização do Omie
    continuam criando o que é novo lá, como sempre; o desmarcado só não nasce AGORA.
  - Permissão: `integracao.pdv` / `integracao.omie` (as dos botões que já importavam); a tela
    só oferece a origem que a pessoa pode usar.
  - Cobertura: `smoke_pdv_legal` 8g4 e `smoke_omie` 5b.

- 🔑 **As validades por situação moram no cadastro do produto** (aba Estoque, cartão "Validade
  por situação", 06/10/2026) — vieram de Etiquetas → Configuração. A decisão e as armadilhas
  estão na memória do módulo dono da regra: [`etiquetas.md`](etiquetas.md). ⚠️ A tela do produto
  aceita `?aba=` no endereço para abrir direto numa aba.

- 🔑 **Desvincular um código de fora, na linha dele** (`produtos_vinculo.desvincular_codigo`,
  `GET /produtos/{id}/codigos/desvinculo/previa` e `POST /produtos/{id}/codigos/desvincular`,
  06/10/2026, pedido do dono: *"cria a opção para desvincular um produto vinculado. Na linha do
  produto vinculado ter a opção de desvincular"*). O cartão "Códigos de fora" lista o que cai
  no produto — vinculado à mão, reconhecido sozinho ou vindo de FUSÃO — e não havia como tirar
  uma linha: vínculo errado ficava para sempre, com toda nota daquele código entrando no
  produto errado.
  ⚠️ **Vale DAQUI PARA A FRENTE, e não é "desfazer a fusão".** A fusão moveu ponteiros (itens
  de nota, itens de venda, fornecedor, linhas de ficha) e completou campos em branco, e nada
  disso guarda de qual dos dois cadastros veio — não há como separar de volta. O que se devolve
  é o que ainda se sabe de quem era: o CÓDIGO. O que já entrou no estoque e no CMV fica.
  🔑 **Quando o código veio de uma fusão e o absorvido ainda existe, ele VOLTA** (`devolver`,
  ligado por padrão): recebe o código de volta na coluna dele (`codigo_omie`, `codigo_pdv` ou
  `codigo_barras`), é reativado e `fundido_em` é zerado. É isso que "desvincular um produto"
  quer dizer — os dois voltam a ser cadastros separados.
  ⚠️ **Só com UMA resposta possível**: o absorvido é quem tem `fundido_em` apontando para este
  produto E o nome igual ao `descricao_externa` que a fusão gravou. Dois candidatos, ou nenhum,
  e a linha só é removida — devolver ao cadastro errado seria trocar um vínculo errado por
  outro. ⚠️ Volta ATIVO se tem unidade de estoque, senão RASCUNHO.
  ⚠️ **Sem devolver, a próxima nota com aquele código cai na conciliação** — é o esperado, e a
  janela diz isso antes do botão.
  ⚠️ **`id_fornecedor` é parte da identidade da linha** (migração 067): passou a sair na lista
  de códigos do produto, porque é o que a tela manda de volta para soltar a linha certa.
  ⚠️ O código PRINCIPAL do produto (o que mora na coluna) não aparece nesse cartão e não se
  desvincula por aqui — edita-se no campo dele.
  🔑 **O cartão ganhou aba própria, "Vinculados", logo depois de Fornecedores** (mesmo dia,
  pedido do dono: *"colocar os produtos vinculados em uma nova página após os
  fornecedores"*). Morava no pé da aba Fornecedores, e é outra pergunta: ali se negocia; aqui
  se confere por quais códigos e cadastros o produto responde. A aba mostra a contagem ao lado
  do nome. ⚠️ O cartão aparece SEMPRE dentro dela, mesmo sem código (antes só aparecia havendo
  algum): aba aberta e vazia sem explicação seria pior que a frase dizendo por quê.
  Cobertura: bloco 10 do `smoke_vinculo.py` e o bloco "desvincular" do `verificar.mjs`.
  🔑 **O rótulo da linha se CORRIGE, e mostra o que a nota mais nova diz** (23/10/2026, relatado
  pelo dono: o PÃO BOTANE aparecia em Vinculados como *"COSTELA PONTA DESOSSADA KG"*). O vínculo
  estava CERTO (código 50 da Família Luciani → pão); o recebimento no Omie é que tinha sido
  associado ao produto "Costela" de lá, e a nota veio com esse nome. `descricao_externa` é a
  descrição da nota em que se vinculou e CONGELA ali — sem como trocar.
  `PUT /produtos/{id}/codigos/descricao` corrige só o texto (sistema, código, fornecedor; 404
  se o código não é deste produto; auditoria `descricao_codigo`); `descricao_recente` /
  `descricao_recente_em` saem no detalhe do produto — o que a nota mais nova (não cancelada)
  daquele fornecedor chamou o código, só para OMIE com fornecedor. A célula é
  `produtos/[id]/descricao-codigo.tsx`.
  ⚠️ **Só o texto**: a cascata casa pelo código, nunca pela descrição. ⚠️ Vincular de novo o
  mesmo código por uma nota regrava a descrição com a daquela nota (`vincular_item`).
  ⚠️ **O Enter do campo precisa de `preventDefault`**: a tabela mora dentro do `<form>` do
  cadastro, e sem isso o Enter salvava o produto inteiro junto.
  Cobertura: `smoke_codigos_do_produto.py` (bloco 3) e `verificar-codigos-do-produto.mjs`.

- 🔑 **Mover códigos para outro produto** (`produtos_vinculo.previa_da_mudanca` /
  `mover_codigos`, `GET /produtos/{id}/codigos/mudanca/previa?id_destino=` e
  `POST /produtos/{id}/codigos/mover`, 10/11/2026, pedido do dono: CATCHUP × KETCHUP). A fusão
  recusou — os DOIS tinham movimento no razão —, o saldo foi passado à mão (saída no CATCHUP,
  entrada no KETCHUP, movimentos 13759/13760 no ar) e o CATCHUP desativado; os códigos ficaram
  presos nele. Código é ponteiro: muda de dono sem tocar em história.
  Entradas: botão na aba Vinculados (aparece mesmo com a tabela vazia — os principais da
  coluna não são listados ali) e o link "mover os códigos de … para cá" no aviso da fusão
  travada. Janela: `produtos/[id]/mover-codigos.tsx`. Conector: `previa_mudanca_de_codigos`
  e `mover_codigos`.
  - A prévia lista TUDO pelo que a origem é achada: colunas (`codigo_omie`, `codigo_barras`,
    `codigo_pdv` → "principal"), linhas de `codigos_externos` ("vinculado") e
    `produto_fornecedor.codigo_no_fornecedor` ("fornecedor", que vira de-para `OMIE` do
    destino — o primeiro degrau da cascata). A linha de `produto_fornecedor` da origem fica.
  - 🔴 **Conversão obrigatória no `OMIE` e no `OMIE_PRODUTO`**, gravada `fator_confirmado`. O
    CATCHUP compra bag de 2 kg, o KETCHUP galão de 3,8 kg: sem fator o código caía no
    `fator_compra` do destino e 1 bag entrava como 3,8 kg. Sugestão (só com a MESMA unidade
    de estoque): fator confirmado da linha → última nota LANÇADA
    (`quantidade_convertida / quantidade`) → fator da linha ≠ 1 → `fator_compra` da origem.
    EAN e PDV não pedem: não decidem quantidade.
  - ⚠️ O principal do destino não muda: coluna da origem vira APELIDO no destino e é zerada
    na origem (com a origem ativa, a coluna ganharia do apelido). PDV vai por
    `pdv.vinculo.gravar` (coluna vazia recebe). Linhas no destino ficam `origem_vinculo =
    'MOVIDO'` ("veio de outro produto").
  - ⚠️ Destino inativo é recusado. Item de nota NÃO lançada com aqueles códigos muda de dono e
    a nota é recalculada (`calcular_nota`); nota lançada não se toca.
  - Cobertura: `smoke_mover_codigos.py` (34) e `verificar-mover-codigos.mjs` (9).

- ⚠️ **Código único em branco vira NULO no modelo** (23/10/2026, erro 500 no ar desde a 1.1.108):
  `codigo_barras`, `codigo_omie` e `codigo_pdv` têm índice único que só poupa o NULO; o primeiro
  `""` gravado passava e o segundo produto salvo com o campo vazio (o conector manda `""`)
  estourava `ux_produto_barras`. `_recusar_codigo_de_outro` pula o vazio de propósito, então a
  porta é o `field_validator` de `ProdutoBase`. O `""` que já está no ar some sozinho quando
  aquele produto for salvo de novo. Cobertura: bloco 1 do `smoke_codigos_do_produto.py`.

- `api/db_scripts/`: 004 cadastros (setores, locais, categorias, UM, fornecedores, produtos,
  preços e produto×fornecedor), 005 semente dos cadastros.

- Routers da etapa 2: `cadastros.py` (as quatro tabelas de apoio no mesmo arquivo — são
  pequenas e sempre lidas juntas), `fornecedores.py`, `produtos.py`.

- 🔑 **E a lição do Voltar nunca tinha sido generalizada — valia para mais trinta lugares**
  (29/08/2026, pedido do dono: *"há muitos lugares clicáveis que parecem somente palavras"*).
  Varredura dos 213 elementos clicáveis do front: **82 não tinham forma de controle**. A causa
  era `.rotulo` usada em AÇÃO — `vincular`, `criar produto`, `desbloquear`, `estornar`,
  `remover`, `desativar` —, que é a mesma tinta do `<th>` da tabela e da legenda do campo ao
  lado. Três peças novas em `globals.css`:
  **`.link-acao`** (pílula com borda: ação em linha, dentro de célula, aviso ou cartão),
  **`.link-acao-erro`** (a mesma, vermelha no hover — o que estorna, apaga ou remove se anuncia
  ANTES do clique) e **`.link-registro`** (o NOME que leva ao registro: sublinhado fino
  permanente, verde no hover).
  ⚠️ **O `<button>` do Tailwind 4 mostra a SETA, não a mão.** O Preflight não devolve
  `cursor: pointer` — só `.btn` pedia o dele —, então todo botão sem classe própria tinha
  literalmente a pista de "isto é texto". A rede de segurança está em `@layer base`.
  ⚠️ **`.link-registro` existe por causa do CELULAR.** Nos cartões (produtos, fichas, compras,
  inventário, vendas) o nome era `font-semibold` puro e a única pista aparecia no hover — onde
  não há ponteiro, não havia pista nenhuma de que o cartão inteiro era clicável.
  ⚠️ **As três vão em `@layer components`, ao contrário de `.campo` e `.btn`**: elas definem
  `display`, e CSS sem camada VENCE a utilitária do Tailwind (é a mesma nota do `.campo`). Sem
  a camada, o `lg:hidden` do "fechar" do menu lateral parava de valer e ele aparecia no desktop.
  ⚠️ Ficaram de fora, de propósito: abas com sublinhado, cartão selecionável com borda, o × de
  fechar (é símbolo, não palavra) e link dentro de frase — sublinhado já é a convenção do link.

- 🔑 **A descrição do produto é MAIÚSCULA, e quem garante é um GATILHO** (migração 036,
  27/08/2026 — o primeiro do projeto). A base tinha 752 de 3.226 em caixa mista: "Matcha
  Culinario 500g" ao lado de "CAFE EXPRESSO". Não é feiura — é lista que não se lê: numa
  conferência de compra o olho percorre a coluna, e caixa alternada quebra a varredura.
  ⚠️ **Gatilho e não helper porque o nome é escrito em CINCO lugares**: o formulário, o catálogo
  do Omie, o cardápio do PDV, a criação a partir do item da nota e a fusão de cadastros. Um
  helper teria de ser chamado nos cinco, e o sexto — que vai existir — nasceria sem ele. "Por
  padrão" é regra de DADO; quem garante regra de dado sem depender de memória é o banco.
  ⚠️ Só `nome` e `nome_curto`. **`observacao` fica fora**: é texto que alguém escreveu para ser
  lido, e em maiúsculas vira grito. `codigo` também, porque mexer nele mudaria o de-para.
  ⚠️ O `upper()` do Postgres foi conferido contra o do Python acento a acento.
  ⚠️ **A tela mostra `uppercase` por CSS** — só dica visual, para quem digita ver o que vai ser
  gravado em vez de descobrir depois. O valor real é normalizado no banco.
  ⚠️ **Toda suíte que compara nome de produto precisa de `.upper()`** — onze checagens de API e
  seis de tela caíram de uma vez quando o gatilho entrou, e nenhuma por bug: elas afirmavam sobre
  o que mandaram, não sobre o que foi gravado.
  ⚠️ ~~Nome de **fornecedor** NÃO segue a regra~~ — **revertido em 01/09/2026** (ver a
  migração 050 logo abaixo). O argumento era: "é razão social, vem de um lugar só, e 'Cia.
  Brasileira de Distribuição' em caixa alta perde a leitura sem ganhar nada".

- 🔑 **Fornecedor e tabelas de apoio também em MAIÚSCULAS** (migração 050, 01/09/2026, pedido
  do dono — e é uma REVERSÃO da nota acima). O argumento antigo vale para LER um nome isolado;
  é falso para o que a casa faz o dia inteiro, que é percorrer uma COLUNA procurando um item.
  Ali a caixa alternada quebra a varredura — e ter produto em caixa alta ao lado de fornecedor
  em caixa mista deixa a tela com duas convenções.
  Estado da base: 43 fornecedores, 31 setores, 111 locais, 14 categorias e 17 unidades fora do
  padrão. Cobre `fornecedores.nome` e `nome_fantasia`, `setores`, `locais_estoque`,
  `categorias` e `unidades_medida.nome`.
  ⚠️ **Gatilho, e não helper — a mesma razão da 036.** Estes nomes são escritos pelo
  formulário, pelo importador de fornecedores do Omie, pela família do Omie que vira categoria,
  pelo grupo e pela impressora do cardápio do PDV, e pela loja nova que nasce com um local.
  ⚠️ **NENHUMA colisão era possível**, e foi medido: a unicidade de `setores`, `locais_estoque`
  e `perda_motivos` já é `lower(nome)` — dois nomes que só diferem na caixa nunca puderam
  coexistir. Os 65 "ESTOQUE" da base são de 65 lojas, e a unicidade do local é
  `(id_unidade, lower(nome))`.
  ⚠️ **`unidades_medida.sigla` fica FORA, e não é esquecimento**: é chave primária referenciada
  por produto, ficha, item de nota e razão — subir a caixa ali não renomeia um rótulo, quebra o
  de-para. Mesma razão pela qual `produtos.codigo` ficou fora da 036.
  ⚠️ **`perda_motivos` fica fora de propósito**: não é uma das quatro tabelas da tela, e
  "Quebra no transporte" é uma frase, não um rótulo de coluna.
  ⚠️ **Dez checagens de API e três de tela caíram de uma vez, e nenhuma por defeito** — em
  `smoke_cadastros`, `smoke_notas`, `smoke_pdv_legal`, `smoke_produto_do_omie`, nos dois
  cenários e no `verificar.mjs`. Todas afirmavam sobre o que MANDARAM, não sobre o que foi
  gravado. É exatamente o que a 036 já tinha custado a onze; a lição não muda, mas o número de
  suítes que a esquecem, sim.
  ⚠️ **E a LIMPEZA da suíte de tela também casava pelo nome que mandou** — o setor de teste
  ficava ATIVO e a base acumulava um por rodada. Ao mexer numa regra de dado, procurar o nome
  nas asserções **e** no teardown.

- 🔑 **As tabelas de apoio deixaram de ser só-leitura depois de criadas**
  (01/09/2026, pedido do dono). Dava para criar e desativar, e **não dava para
  CORRIGIR** — os quatro PUT existem no servidor desde o começo e nenhuma tela os
  oferecia. Um setor cadastrado com o nome errado no primeiro dia ficava errado para sempre, e
  o "conserto" era desativar e criar outro, deixando o histórico apontando para um cadastro
  morto. É a mesma família do cadastro de loja e do "onde a pessoa trabalha": **o sistema sabia
  fazer e não oferecia isso a ninguém.**
  ⚠️ **A correção usa o MESMO formulário do cadastro**, e não uma janela nem campos na linha:
  criar e corrigir têm a mesma forma, para o olho reconhecer — o corte que Fornecedores e
  Usuários já usam. O botão troca "Adicionar" por "Salvar" e ganha um "cancelar" ao lado.
  ⚠️ **O formulário é trazido para a VISTA** (`#form-apoio` + `scrollIntoView`): com 184 locais,
  clicar em "editar" na linha 90 preencheria um formulário fora da tela, e a pessoa concluiria
  que o botão não fez nada. Em `requestAnimationFrame`, senão a rolagem chega antes dos valores.
  ⚠️ **Trocar de aba cancela a edição aberta**: senão o formulário das unidades de medida
  apareceria preenchido com o nome de um setor, dizendo "Salvar" para um registro que não está
  mais na tela.
  ⚠️ **A SIGLA da unidade de medida não se edita** — é a chave primária, e dela dependem
  produto, ficha, item de nota e razão. O campo fica desabilitado com a dica dizendo por quê;
  quem quer outra sigla cria outra unidade.
  ⚠️ **A categoria em edição sai da lista de "dentro de"**, ela e as filhas (casadas pelo
  `caminho`): dentro de si mesma seria um ciclo, e a consulta recursiva da árvore entraria em
  laço. Quem de fato barra é o servidor, com 400 e frase — a lista só evita oferecer o que vai
  ser recusado.

- ⚠️ **Cadastro em coluna lateral não cabe no cadastro.** Fornecedor (13 campos em 360 px) e
  usuário (uma lista de papéis que cresce, cada um com descrição de duas linhas, em 380 px) eram
  formulários na direita da lista: quem cadastrava rolava a tela para achar o botão, e no de
  usuário ele caía fora — marcava-se caixinha sem ver o que se marcava. Viraram
  `/fornecedores/novo` + `/fornecedores/[id]` e `/usuarios/novo` + `/usuarios/[id]`, com o
  formulário num componente só (criar e corrigir têm a mesma forma, para o olho reconhecer).
  Mesmo corte de Compras, Vendas e Inventário — **consultar e cadastrar são telas diferentes**.

- ⚠️ **Nome repetido em tabela de apoio devolvia 500.** A unicidade é do banco (é o certo),
  mas deixar a constraint estourar dava "Internal Server Error" para quem só digitou duas
  vezes o mesmo nome — no primeiro dia, cadastrando setores e locais. `_recusar_repetido()`
  em `routers/cadastros.py` confere antes e devolve 409 com frase.

- ⚠️ **As suítes rodam contra base virgem.** `tests/comum.py` tem `garantir_local`,
  `garantir_locais`, `garantir_setores` e `garantir_fornecedor` — nenhuma suíte pode supor
  que existe local, setor ou fornecedor, nem contar linhas de semente. `garantir_fornecedor`
  procura pelo **CNPJ**, não pelo nome: o CNPJ é a chave única, e buscar por nome falhava
  quando o Omie simulado criava outro fornecedor com o mesmo documento.

- ⚠️ **A limpeza NÃO toca nas tabelas de apoio** (locais, setores, categorias): elas são
  cadastro base e ficam. Mas as suítes criam locais e setores com marcador a cada rodada, e a
  lista incha — vale tirar o que não é da semente de fábrica depois de uma bateria. A flag
  `--tabelas-de-apoio` esvazia mesmo, e aí a base fica MAIS vazia que uma instalação nova (a
  semente do script 005 não volta: o `db_updater` não reexecuta migração já aplicada).

- `api/limpar_dados.py` zera a operação e deixa a base como instalação nova (`--simular`
  mostra sem apagar). Produtos e fornecedores saem inteiros de propósito: o seed não cria
  nenhum. **Recusa banco que não seja local.**

- Telas: `/produtos`, `/fornecedores`, `/cadastros`, `/fichas`, `/estoque`, `/ajustes`,
  `/producao`, `/inventario`, `/transferencias`, `/compras`, `/cmv`, `/vendas`,
  `/integracoes`. As que têm detalhe e formulário em página própria: `/compras/[id]`,
  `/compras/nova`, `/inventario/[id]`, `/inventario/novo`, `/producao/[id]`, `/produtos/[id]`,
  `/fichas/[id]`, `/transferencias/[id]`, `/vendas/[id]`, `/vendas/lancar`,
  `/vendas/sem-vinculo`, `/fornecedores/novo`, `/fornecedores/[id]`, `/usuarios/novo`,
  `/usuarios/[id]`, `/lojas/nova` e `/lojas/[id]`.

- **Busca de cadastro é o padrão onde havia combobox** (21/08/2026):
  `components/busca-cadastro.tsx` + `lib/busca-cadastro.ts`. Digita-se código ou nome e dá
  **Tab**: um resultado preenche e segue; mais de um (ou nenhum) abre a janela de pesquisa já
  filtrada; a lupa abre direto. A busca vai ao SERVIDOR (`?busca=`), então não depende da
  página carregada — combobox só serve até umas dezenas de linhas. Aplicado em produto
  (ajustes, nota manual, conciliação, ficha, kit, venda) e fornecedor (nota manual, vínculo do
  produto). ⚠️ Categoria, setor, local e unidade **continuam `<select>`**: são poucos por
  natureza, e trocar por busca ali seria atrito sem ganho.
  ⚠️ Na ficha o item aceita insumo OU preparo com ficha; **o id do preparo entra negativo**,
  que é o que deixa produto 5 e ficha 5 conviverem na mesma lista.
  ⚠️ Ficha só de leitura mostra o nome como TEXTO, não campo desabilitado.

- **A contagem se monta por RECORTE** (`services/inventario_selecao.py`, migração 030,
  26/08/2026): **local, setor, categoria e tipo de produto**, cada um opcional, combinando com
  E, e vazio querendo dizer "todos". Contar a despensa inteira é raro — o que a casa faz é
  contar a câmara fria, ou só as bebidas, ou só o hortifrúti antes da feira; antes disso a
  única pergunta era o LOCAL, e quem quisesse um pedaço escolhia produto por produto.
  ⚠️ **A linha da contagem virou o par produto × LOCAL** (`inventario_itens.id_local`, unicidade
  `(inventário, produto, local)`). Sem local escolhido, o mesmo café pode ter saldo na câmara e
  no seco: são duas prateleiras, duas contagens e dois ajustes. Sem isso o fechamento lançaria
  os dois no mesmo lugar e sumiria com o estoque de um deles.
  ⚠️ **`inventarios.id_local` virou NULO quando a contagem cobre vários.** Não é redundância: é
  o atalho de que todo o resto depende, e continua sendo a resposta certa no caso comum.
  ⚠️ **Contar sem dizer o local, com o produto em dois, é RECUSADO — não adivinhado.** O erro
  só apareceria no fechamento, como falta num lugar e sobra no outro, e nada na tela denunciaria.
  ⚠️ **A guarda deixou de ser "um inventário aberto por local"** e passou a ser o par
  produto × local: contar as bebidas e o hortifrúti do mesmo local ao mesmo tempo é legítimo.
  ⚠️ **Cega por padrão** (`InventarioCreate.cega = True`): a opção certa não pode depender de
  alguém lembrar de marcá-la. Suíte que confere saldo congelado ou diferença passa `cega: False`
  de propósito.
  ⚠️ O vínculo é com o **tipo/setor/categoria do produto**, e o que gerou a lista fica gravado
  (`filtro_*`): quem abre uma contagem de três meses atrás vê 40 produtos e precisa saber por
  que aqueles 40.
  ⚠️ **`/inventario` é só a LISTA; `/inventario/novo` monta.** O formulário morava no topo da
  lista e empurrava as contagens para fora do campo de visão — com quatro filtros e a prévia não
  caberia. Mesma separação de Compras. A prévia (`GET /inventarios/previa`) diz **quantas linhas
  viriam, de quais locais**, antes do botão: numa base real o filtro em branco traz o cadastro
  inteiro, e descobrir isso depois custa cancelar e recomeçar.
  ⚠️ O **nome** é editável depois, inclusive com a contagem fechada — é rótulo, não mexe em item
  nem em razão.

- ⚠️ **Seletor com uma opção só, desabilitado, lê como travado.** O de unidade da contagem
  ficava assim para produto sem embalagem cadastrada. Agora ele oferece as três origens que
  convertem de verdade — unidade de estoque, embalagens do produto e unidades da **mesma
  grandeza** (KG↔G sem cadastro nenhum) — e, ao lado, o caminho "contar em outra embalagem?"
  para o cadastro do produto. ⚠️ Dentro de UNIDADE, siglas com o mesmo fator base ficam de
  fora: CX e PCT não se convertem entre si (é a mesma regra de `custos.converter`).

- **As quatro tabelas de apoio ficam num item de menu só** — decisão do dono, 24/08/2026,
  depois de experimentar as quatro separadas. ⚠️ Como "Tabelas de apoio" não é o nome de nada
  que alguém procura, **a tela diz o que tem dentro** logo abaixo do título, e cada aba tem
  endereço próprio (`/cadastros?aba=locais`) para guardar e voltar direto.
  ⚠️ O item de menu aceita **lista** de chaves — Tabelas de apoio serve a quatro permissões.

- **Cadastro pode vir do Omie por três caminhos** (20/08/2026): catálogo de produtos (já
  existia, nasce RASCUNHO), **catálogo de fornecedores** (`importar_fornecedores`) e
  **criar produto direto do item da nota** (`POST /notas/itens/{id}/criar-produto`, que já
  cria o de-para e o `produto_fornecedor`). ⚠️ O importador de fornecedores **só preenche o
  que está em branco** — nunca sobrescreve o que alguém digitou aqui, senão reimportar
  desfaria correção. ⚠️ No Omie **cliente e fornecedor moram na mesma lista**: daí o
  `apenas_completar`. ⚠️ Criar produto do item **vincula ao existente quando o EAN já é de
  outro produto** — dois cadastros para o mesmo insumo partiriam o custo dele em dois (antes
  disso era 500). Depois de cada sincronização com nota nova, os fornecedores da leva são
  completados sozinhos.

- **Achados da PRIMEIRA conta real** (24/08/2026) — cada um derrubava ou falseava a
  importação, e nenhum aparecia no modo simulado:
  1. ⚠️ **Fornecedor se separa de cliente por ETIQUETA.** Sem filtro, uma conta de 919
     cadastros trouxe **888 clientes** (pessoas físicas) para dentro dos fornecedores. O
     filtro vai no servidor: `clientesFiltro: {"tags": [{"tag": "Fornecedor"}]}` — desce 648
     em vez de 919. A etiqueta é configurável na tela (em branco = traz todo mundo).
  2. ⚠️ **`ListarProdutos` sem `filtrar_apenas_omiepdv: "N"` devolve ZERO.** A conta tinha
     2.198 produtos e a importação dizia "0 criado(s)" — indistinguível de "não tem catálogo".
  3. ⚠️ **Unidade que a casa não tem derrubava a carga inteira** pela FK (o catálogo trazia
     "M", de metro). Agora o produto nasce **sem unidade** e a mensagem conta quantos foram —
     é rascunho, e rascunho existe para lembrar que falta conferir unidade e fator.
  4. ⚠️ **O mundo real não respeita largura de coluna.** O "código" de um produto era a
     descrição inteira (42 caracteres) e o NCM vinha `2202.99.00.05`. Todo texto sai **aparado
     no tamanho da coluna** no mapeador, e NCM só em dígitos (pontuado num lado só nunca casaria
     com o do XML).
  5. ⚠️ **O teto de páginas truncava calado**: 992 de 2.198, e a mensagem dizia só "992
     criado(s)". `paginar` agora avisa por `ao_truncar(trazidos, total)`.
  6. ⚠️ **O Omie BLOQUEIA a conta por consumo indevido** quando as chamadas vêm rápido demais
     — e o bloqueio pega a integração inteira. Há `INTERVALO_MINIMO` entre chamadas, a espera
     que ele pede ("Aguarde 56 segundos") é obedecida, e **erro de estrutura não é repetido**:
     parâmetro errado continua errado na quarta tentativa e só gasta a cota.
  7. ⚠️ **`ListarNotaEnt` não aceita `apenas_importado`** — foi esse parâmetro inválido que
     consumiu cota até o bloqueio.

- **O cadastro do produto aproveita mais do que o Omie já tem** (migração 031, 26/08/2026).
  Medido na conta real: 2.189 produtos importados, **todos** com NCM, **1.149 com EAN** e
  **zero com categoria** — e sem categoria o CMV por grupo e a curva ABC não separam nada.
  ⚠️ **O buraco não era o campo, era a reimportação: produto que já existia não recebia NADA.**
  A importação contava "atualizado" e seguia com um `continue`, então quem foi criado antes de
  um campo ser mapeado — ou criado a partir do item da nota — nunca mais era completado. Agora
  `_completar_produto` preenche **só o que está em branco** (`coalesce(coluna, %s)`), pela mesma
  regra do importador de fornecedores: reimportar não pode desfazer correção. Quem corrigiu
  corrigiu porque o dado de lá estava errado.
  ⚠️ Campos novos: `marca`, `cest`, `peso_liquido`, `peso_bruto`, `sincronizado_em`. **Peso é
  conversão, não enfeite** — o pacote entra por UN e a ficha consome em KG; o LÍQUIDO é o que
  interessa, porque o bruto inclui a embalagem.
  ⚠️ **A família do Omie vira categoria**, criada na primeira vez que aparece: é a classificação
  que a casa já fez do outro lado, e deixá-la para trás obrigava a classificar dois mil itens
  à mão.
  ⚠️ **`produtos.codigo_omie` já era o "código interno" que sobrevive à troca do código** — não
  havia campo a criar. Ele guarda o `codigo_produto` do Omie (o id de lá, que a casa não
  escolhe), tem índice único e é o nível 2 da cascata de conciliação. `produtos.codigo` é o da
  casa e pode ser renomeado à vontade; a suíte cobra que renomear NÃO faça a importação criar um
  duplicado. ⚠️ **O vínculo com o Omie NÃO aparece na tela do produto** — é interno, e quem
  cadastra não tem o que fazer com ele.
  ⚠️ **O EAN estava no formulário e não tinha campo na tela.** Era enviado ao salvar e lido pela
  conciliação da nota, mas ninguém conseguia ver nem digitar: o dado só entrava pela importação
  do Omie. Campo que o servidor aceita e a tela não oferece é campo morto na direção inversa — e
  esse some sem ninguém notar, porque nada quebra. O `verificar.mjs` passou a cobrar os cinco
  campos fiscais do formulário.
  ⚠️ **O `ListarProdutos` do Omie NÃO diz quem fornece o quê** — conferido campo a campo contra
  a conta real. Quem sabe isso é a NOTA, e até aqui o vínculo só nascia no LANÇAMENTO: numa base
  real, 227 produtos já tinham aparecido em nota com fornecedor e só 107 tinham vínculo. O resto
  eram notas importadas e não lançadas, que é o estado normal de quem acabou de sincronizar.
  `POST /notas/vincular-fornecedores` fecha essa lacuna (185 vínculos na primeira execução).
  ⚠️ **Preço só de nota LANÇADA**: `custo_aquisicao_unitario` é calculado no lançamento, e o
  valor bruto da linha não é custo.
  ⚠️ **A conta real deixa `marca`, `cest`, `peso` e `descricao_familia` VAZIOS.** O mapeador lê
  os nomes certos (conferidos num registro só, em 26/08/2026); é o cadastro do cliente que não
  os preenche. O que ele preenche é descrição, código, EAN, NCM, unidade e valor.

- ⚠️ **Código único repetido virava 500.** `codigo_omie`, `codigo_pdv` e `codigo_barras` têm
  índice único, e a violação vazava como "Internal Server Error" para quem só digitou um código
  que já é de outro produto. Virou 409 com frase que **nomeia o dono** — porque a ação seguinte
  quase sempre é abrir aquele cadastro e usar **Vincular**. Mesma família do nome repetido em
  tabela de apoio.

- ⚠️ **`ListarRecebimentos` não aceita filtro de data nenhum.** Testados e recusados:
  `dDtInicial`, `dDataInicial`, `dEmissaoDe`, `dDtEmissaoDe`, `dRegistroInicial`. Aceita só
  `cEtapa` e `nIdFornecedor`. Como a lista vem da nota mais VELHA para a mais nova, a varredura
  vai **da última página para a primeira** (`paginar(do_fim=True)`) e para na primeira página
  inteira fora da janela — senão a sincronização diária atravessaria três anos de histórico.

- **`nIdProduto` do item é o `codigo_omie` do produto** — nível 2 da cascata de conciliação,
  antes do EAN. É o de-para que o Omie já fez. Numa conta real, **109 de 114 itens** acharam
  produto por aí assim que o catálogo entrou.

- ⚠️ **O rodapé de tributos do DANFE vem grudado na descrição** e ia para o nome do produto:
  59 cadastros se chamavam "MAMÃO FORMOSA Trib. Aprox. (Fed: R$ 3,63…) Fonte: IBPT/…".
  `mapeadores._nome_limpo` corta na entrada; a migração 023 limpa o que já entrou.

- ⚠️ **Fator 1 num vínculo não é resposta, é a falta dela.** `codigos_externos.fator` e
  `produto_fornecedor.fator` nascem 1 por padrão — e **o lançamento da nota CRIA a linha de
  `produto_fornecedor`** só para guardar o último preço. A cascata de `_fator_do_item` aceitava
  esse 1 como informação, e o vínculo recém-criado passava na frente do `fator_compra` do
  produto: o galão de azeite de 5 L entrou certo na primeira nota e virou 1 L na segunda, sem
  ninguém mexer no cadastro. Agora só fator **diferente de 1** conta como resposta.

- ⚠️ **A unidade da nota ia CRUA para `produtos.um_compra`, que é chave estrangeira.** Uma
  conta real trouxe "UND", "BJ", "GA", "GF", "1UNID" — e criar produto a partir do item da nota
  devolvia 500 sem dizer por quê. Sigla desconhecida vira nulo.

- 🔑 **O ABACATE: um cadastro por fornecedor, e o de-para que junta os cinco** (01/09/2026,
  pedido do dono). O catálogo do Omie cria um produto por CÓDIGO, e o mesmo abacate aparece uma
  vez para cada fornecedor que já o vendeu. O pedido foi "um produto principal e poder vincular
  os demais, por uma tabela auxiliar com os códigos do Omie".
  ⚠️ **A tabela já existia** — `codigos_externos`, chave `(sistema, código) → id_produto`, com
  fornecedor, fator, a descrição de lá e quem confirmou. Ela é o **nível 1 da cascata** de
  conciliação da nota, e o "aprender" do item pendente já a alimentava. O que faltava era o
  lado do PRODUTO do Omie, e uma tela.
  🔑 **A fusão DESCARTAVA o `codigo_omie` do absorvido** — enquanto o `codigo_pdv` virava
  apelido, na MESMA função, com a justificativa de que senão "ele voltaria a criar rascunho na
  importação seguinte". A mesma situação, tratada de dois jeitos. O efeito era o trabalho se
  desfazendo sozinho: juntavam-se os cinco abacates e, na primeira nota que trouxesse o código
  de um absorvido, o sistema não achava o principal (a cascata filtra `AND ativo`, e ele está
  arquivado) — o item caía na fila de pendentes e quem clicasse em "criar produto" recriava o
  duplicado. Agora ele vira apelido, e a coluna do absorvido é **zerada** junto: ela é única, e
  deixá-la lá manteria o código preso a um cadastro arquivado.
  ⚠️ **`SISTEMA_PRODUTO = "OMIE_PRODUTO"` é um espaço de nome NOVO, e tinha de ser.** O
  `sistema = "OMIE"` guarda o código que vem na LINHA da nota (o do fornecedor); o identificador
  do produto no Omie é outra coisa, que pode ter o mesmo valor. Enfiar os dois na mesma chave é
  a família do erro que ligou REDBULL a LIMÃO TAITY.
  🔑 **Tudo pelo MESMO botão Vincular, e ele passou a aceitar VÁRIOS** (decisão do dono, depois
  de ver a primeira versão). Houve um cartão separado "Outros códigos deste produto" no cadastro,
  com endpoints próprios para gravar e tirar código à mão — e ele **saiu**: duas portas para a
  mesma coisa são duas versões da mesma verdade, e a janela do Vincular já é onde se reconhece
  que dois cadastros são o mesmo produto. Juntar os cinco abacates um a um seria abrir aquela
  janela cinco vezes, e a quinta já não lembraria o que a primeira decidiu.
  🔑 **E o "Como fica" mostra as LINHAS DE CÓDIGO EXTERNO que vão sobrar**
  (`previa.codigos_externos`), com a origem de cada uma: **principal** (a coluna do que fica),
  **vira apelido** (a coluna do absorvido, a linha que antes era descartada) e **já aponta** (o
  que os dois lados já tinham). É o que faz a fusão em lote ser confiável — sem ver por quais
  códigos o cadastro vai responder, confirma-se no escuro e o defeito só aparece na nota que
  não achou dono.
  ⚠️ **Sem código do lado que fica, o do absorvido sobe a PRINCIPAL** em vez de virar apelido —
  a prévia diz exatamente o que `_absorver` faz, e a suíte cobra os dois caminhos.
  ⚠️ **Todos os escolhidos têm de cair no MESMO principal.** A direção é dos fatos: um cadastro
  com história puxa a fusão para o lado dele. Num lote isso vira trava com frase, porque o
  sobrevivente seria outro e a pessoa confirmaria uma coisa acontecendo outra.
  🔑 **O cadastro do PDV passou a ter prioridade sobre o do Omie** (15/09/2026, pedido do dono:
  *"sempre dar prioridade para manter o produto do PDV e não do Omie — nomes, código, preço de
  venda"*). Ele é o que a casa VENDE: carrega o nome que a equipe fala, o preço e o histórico de
  venda; o do Omie é a cópia fiscal do catálogo do fornecedor. O que motivou foi a primeira
  fusão feita com dado real: o produto sobreviveu chamando-se "ANA&GRAZI VINHO FINO TINTO SECO
  SYRAH 6X750 ML" e o dono reescreveu o nome à mão **um minuto depois** — a regra antiga estava
  criando trabalho, não guardando informação.
  ⚠️ **A ordem dos critérios importa, e ela custou duas rodadas para ficar certa:**
  1. **história** — e agora olhada dos DOIS lados. Antes bastava perguntar pelo escolhido:
     não tendo ele impedimento, a resposta caía no `return` do fim, que mantém a tela — e a tela
     era justamente quem tinha razão. Esse acaso acabou quando o critério do PDV entrou no meio,
     e a fusão passou a morrer com *"os dois têm história"*. **Quem tem história fica, sempre.**
  2. **PDV contra OMIE** — e só contra o Omie. Contra um cadastro da CASA ele não vale: do outro
     lado está um cadastro que alguém fez, com ficha, categoria e setor, e o do PDV é um
     rascunho gerado sozinho. Quem cobrou isso foi a suíte do PDV, com o "PAO DE QUEIJO" da casa
     recebendo o código do rascunho.
  3. **controlar estoque** · 4. **a tela**.
  ⚠️ **E o critério 3 virou HERANÇA, não direção**: `controla_estoque` entrou em `_COMPLETAVEIS`.
  Ele existia porque o rascunho do cardápio nasce sem controlar, e fundir o do Omie nele
  produzia um produto **sem controlar estoque** — a compra deixaria de entrar no razão, calada.
  Mudar a ordem sem essa linha teria reaberto um defeito que já custou caro.
  🔑 **O NOME vem do lado do PDV mesmo quando quem sobrevive é o do Omie** (`_nomes`): são duas
  perguntas diferentes — *qual linha sobrevive* é fato do razão, *de quem é o nome* é escolha do
  dono. O nome fiscal não se perde: continua na linha da nota (`descricao_fornecedor`), que é o
  que a conferência lê.
  🔑 **E o PREÇO DE VENDA atravessa quando o que fica está sem preço** — é a única das três
  coisas pedidas que mora em outra tabela (`produto_precos`), e por isso não vinha por
  `_COMPLETAVEIS`. ⚠️ Só quando não há preço vigente nenhum: sobrescrever seria mudar o que a
  casa cobra por causa de uma fusão, e a linha nova apagaria a pergunta "quando o preço subiu?".
  ⚠️ **Um pedido por cadastro, em ordem, e parar no meio deixa as anteriores feitas** — que é um
  estado bom, não pela metade: cada fusão é a mesma operação repetida. A mensagem de erro diz
  quantas já foram.
  ⚠️ **`key={escolhidos.length}` no `BuscaCadastro`**: ele guarda o texto digitado em estado
  próprio e só o sincroniza quando o `selecionado` muda — passando `null` sempre, o nome do
  produto anterior ficaria no campo e o próximo seria digitado por cima dele.
  ⚠️ **E a janela passou a ser o `Modal` da casa, não um overlay próprio** (01/09/2026, pedido
  do dono). Ela montava o seu — e com a lista de escolhidos e a tabela de códigos passou a sair
  da tela **sem barra de rolagem em lugar nenhum**, porque o corpo da página fica travado
  enquanto ela está aberta. É o mesmo defeito que a janela de exportação já tinha tido em
  29/08, e a segunda implementação divergiu na primeira correção — que é sempre o que acontece.
  Os botões vão no `rodape`, fora da rolagem.
  ⚠️ A checagem mede numa tela de **1440×760**: a altura de 1000 do resto da bateria esconde
  exatamente esta classe de defeito.
  ⚠️ **Continua sem detector.** Nada aqui adivinha quais cadastros são o mesmo abacate: a tela
  guarda o que a pessoa disse. Mesma decisão que removeu a cascata por semelhança.
  ⚠️ E para o duplicado que a fusão RECUSA (já tem movimento no razão), o caminho continua
  sendo o item da nota: vincular com "aprender" grava o de-para, e o estoque entra no principal.
  🔑 **"O estoque sempre entra no principal" é verdade CONDICIONADA, e vale escrever qual.** O
  movimento vai para `nota_itens.id_produto` — o produto que o ITEM aponta —, e quem o decide é
  a cascata. Depois de juntar, ele é o principal: o código do absorvido virou apelido, a coluna
  dele foi zerada e ele ficou inativo, então os passos que filtram `AND ativo` também deixam de
  achá-lo. **Antes** de juntar, não: enquanto o duplicado é um cadastro ativo com aquele código,
  ele é o dono dele, e o estoque entra nele — que é o certo. E nota **já lançada** não se move:
  o razão é append-only, e é justamente por isso que a fusão recusa absorver quem tem movimento.
  ⚠️ Nota importada e ainda NÃO lançada muda de dono na fusão (`nota_itens` está em
  `_REAPONTAVEIS`), então lançá-la depois entra no principal.
  ⚠️ **O apelido NÃO filtra por `ativo`**, ao contrário da coluna: ele É a decisão de alguém,
  gravada para apontar para o principal. A contrapartida é que um principal desativado depois
  continuaria recebendo — aceito, e é o mesmo comportamento do vínculo de nível 1.
  🔑 **E o CATÁLOGO do Omie tinha o mesmo defeito, pela porta do lado** (01/09/2026).
  `importar_catalogo` procurava só pela COLUNA `codigo_omie` — e ao juntar dois cadastros a do
  absorvido é zerada, então o código passa a existir **só como apelido**: a consulta não achava
  nada e um **rascunho novo** era criado. O duplicado renascia na sincronização seguinte,
  desfazendo o trabalho de juntar, e sem ninguém ter feito nada. Ele agora consulta a coluna e
  depois os apelidos.
  ⚠️ **Sem `AND ativo` ali, ao contrário da cascata**: a pergunta do catálogo é "este produto do
  Omie já existe aqui?", e cadastro inativo existe — completá-lo é certo, duplicá-lo não.
  ⚠️ **Fornecedor NOVO com código novo não tem como cair no principal sozinho**, e está certo:
  a cascata tenta o EAN (que resolve quando a nota traz `cEAN` e o principal tem o mesmo) e o
  código no fornecedor; falhando, o item fica PENDENTE com sugestão, e quem reconhece decide —
  vincular com "aprender" grava o de-para e a próxima nota daquele fornecedor entra sozinha.
  Adivinhar por semelhança é o que este projeto removeu.

- 🔑 **Os cadastros com o MESMO NOME, em lote** (`GET /produtos/duplicados`, tela
  **Integrações ▸ Cadastros com o mesmo nome**, `api/vincular_por_nome.py`, 03/09/2026, pedido
  do dono). O catálogo do Omie cria um cadastro por CÓDIGO, e o mesmo abacate aparece uma vez
  para cada fornecedor
  que já o vendeu. Juntar de dois em dois pelo Vincular resolve — mas com centenas de repetidos
  ninguém percorre a lista, e o trabalho não é feito.
  ⚠️ **O caminho mora em INTEGRAÇÕES, não em Produtos** (movido a pedido do dono, 03/09/2026).
  O primeiro lugar foi um botão no cabeçalho de Produtos, e estava errado de origem: o duplicado
  não é erro de quem cadastra — ele nasce das duas integrações, o catálogo do Omie criando um
  cadastro por CÓDIGO e o cardápio do PDV criando o dele. O caminho para desfazer fica ao lado
  do que produz. ⚠️ O cartão é guardado por `cadastros.produtos`, a permissão do ENDPOINT, e não
  por `admin.integracoes`: quem só configura credencial veria o cartão e levaria 403 no clique.
  🔑 **A tela já era referenciada e NUNCA existiu.** `/produtos/duplicados` aparecia no cartão do
  PDV em Integrações ("ver possíveis duplicados") e em dois comentários do código: o link levava
  a 404. Agora existe.
  🔑 **Isto DETECTA; quem decide é gente — e essa é a linha que não se cruza.** O projeto já
  removeu uma cascata que vinculava sozinha por semelhança de nome, porque errava nos dois
  sentidos. **Nome IDÊNTICO é um sinal muito mais forte que semelhança** — dentro de um catálogo
  só é quase sempre o mesmo item —, mas continua sendo um sinal: medido na base, **"VALE-PRESENTE"
  aparece três vezes com códigos de cardápio consecutivos**, que são quase certamente três
  valores diferentes; e o mapeador do Omie **apara todo texto no tamanho da coluna**, o que faz
  dois nomes longos e diferentes chegarem aqui iguais. A lista existe para ser OLHADA.
  ⚠️ **Por isso NÃO virou migração**, que foi o pedido literal. Migração roda sozinha no start,
  sobre a base de produção, sem ninguém ver a lista — e fusão não tem desfazer. Seria a única
  operação do projeto a juntar centenas de cadastros sem prévia, contra a regra que o Vincular
  segue desde que existe. O script faz o mesmo trabalho num comando, com `--simular` imprimindo
  cada grupo e os códigos de cada linha antes.
  ⚠️ **A razão de existir são os APELIDOS**: os códigos dos absorvidos passam a cair no
  principal. Sem isso a próxima nota que trouxesse o código de um deles não acharia o
  sobrevivente, o item cairia na fila de pendentes, e quem clicasse em "criar produto" recriaria
  o duplicado — o trabalho de juntar se desfazendo sozinho.
  ⚠️ **É a mesma `fundir` do botão Vincular**, repetida — nunca uma segunda implementação. O
  de-para, a baixa do que foi vendido e nunca saiu do estoque, o custo dos itens de venda e o
  arquivamento do absorvido são os mesmos.
  ⚠️ **O principal sai dos MESMOS critérios da tela** (`direcao`), dobrando o grupo dois a dois.
  O desempate final é o **menor id** — o cadastro mais antigo: num grupo não existe "a tela" para
  desempatar, e só um critério estável faz a prévia e a execução concordarem.
  ⚠️ **Grupo com DOIS que têm história não se junta**, e a lista diz isso em vez de omitir:
  unir dois razões exigiria reescrever movimento, e o custo médio resultante seria invenção. A
  recusa vem ANTES do laço — no meio dele o grupo ficaria pela metade e ninguém saberia dizer o
  que aconteceu com quais.
  ⚠️ **Só ATIVOS entram na lista.** O absorvido fica inativo com o mesmo nome; incluí-lo faria a
  lista nunca esvaziar, propondo de novo o que já foi feito.
  ⚠️ **O endpoint recebe os IDS que a pessoa viu, não o nome do grupo**: entre ver a lista e
  confirmar, uma importação pode ter criado mais um cadastro com aquele nome — e fundir o que
  ninguém olhou é o oposto do que a tela existe para fazer.
  ⚠️ **Uma transação por GRUPO no script.** Falhando um, os anteriores continuam feitos — que é
  um estado bom, não pela metade. É a lição do envio ao PDV, onde o laço inteiro numa transação
  só desfez 29 registros já gravados do outro lado.

- **O vínculo entre cadastros é DECLARADO, não detectado** (`services/produtos_vinculo.py`,
  botão **Vincular** na tela do produto, 27/08/2026). O sistema recebe produto por três portas —
  catálogo do Omie (o que se compra), cardápio do PDV (o que se vende) e a mão de quem cadastra —
  e nenhuma chave impede o mesmo produto de existir duas vezes.
  🔑 **Existiu um detector por semelhança de nome, e ele foi REMOVIDO porque errava nos dois
  sentidos.** Não achava `BEB CERV HEINEKEN 350ML` contra `CERVEJA HEINEKEN PILSEN` — o mesmo
  produto, **63,8%** de semelhança — e juntava `CAKE BOARD N19` com `CAKE BOARD N21`, que são
  tamanhos diferentes. **Nenhum piso separa os dois casos, porque a diferença não está no
  texto**: um é a descrição abreviada do fornecedor com o volume, o outro é o nome comercial com
  o estilo. Palpite que vincula sozinho contamina o CMV teórico de todo mês em que o prato foi
  vendido, e ninguém vai procurar ali.
  ⚠️ **`produtos.codigo_pdv`** (migração 035) é o espelho do `codigo_omie`: único, visível e
  editável. **Com os dois preenchidos, o cadastro é o mesmo produto nas duas integrações** — e
  isso se lê na tela, sem abrir o banco.
  ⚠️ **O vínculo do PDV tem DOIS níveis** (`services/pdv/vinculo.py`): a coluna é o código
  PRINCIPAL e `codigos_externos` guarda os **apelidos**. Não é sobra de projeto antigo — na conta
  real, `ENTREGA` tem **quatro** códigos de cardápio apontando para a mesma coisa. Uma coluna
  sozinha guardaria um, e os outros três voltariam a virar rascunho na importação seguinte: o
  duplicado renascendo sozinho, sem ninguém ter feito nada. A resolução é coluna → apelidos, e a
  regra mora num arquivo só.
  ⚠️ **A descrição fica com o nome do lado do OMIE e a curta com o do PDV**, e não é preferência
  estética: são nomes com funções diferentes. O do Omie é o fiscal, o que aparece na nota do
  fornecedor e o que se procura ao conferir uma compra; o do PDV é o que sai no cupom e o que a
  equipe fala. Guardar os dois é o que faz o mesmo cadastro ser reconhecível nas duas pontas.
  ⚠️ **A prévia vem antes do botão** (`GET /produtos/{id}/vincular/previa`): fusão não tem
  desfazer, e quem confirma precisa ver com que nome o produto vai ficar, que campos serão
  completados, quantos itens de venda mudam de dono e — quando não dá — o que exatamente trava.
  🔑 **A direção é decidida pelos FATOS, não pela tela** (`direcao`, 27/08/2026). Antes, abrir o
  cadastro do cardápio e escolher o do Omie levava *"não pode ser absorvido… faça a fusão a partir
  dele"* — uma recusa que já sabia a resposta e ainda exigia refazer o caminho noutra tela. Três
  critérios, nesta ordem:
  1. **história** — só um lado pode ser absorvido, então não há escolha;
  2. **controlar estoque** — o cadastro que controla é o operacional; o do cardápio nasce sem.
     ⚠️ Sem este critério, fundir o do Omie no rascunho do PDV produzia um produto com os dois
     códigos e **sem controlar estoque**: a compra deixaria de entrar no razão, calada, e o saldo
     pararia de existir para aquele item;
  3. **a tela** — empatados os dois acima, manda o contexto de quem está olhando.
  ⚠️ **Inverter calado seria pior que não inverter**: a resposta traz `invertido` e
  `motivo_da_direcao`, e a tela avisa — senão a pessoa confirma achando que o cadastro que abriu
  é o que fica.
  🔑 **E foi a inversão que quebrou a tela — só do lado do PDV** (03/09/2026, achado pelo dono:
  *"vincular dois produtos do Omie funciona, mas PDV com Omie diz que é o mesmo produto"*). A
  prévia resolve a direção e devolve `id_sai`; **quando ela inverte, `id_sai` É o cadastro em
  que a pessoa está** — e a tela mandava esse `id_sai` de volta como "o que sai". O pedido
  chegava em `POST /produtos/{X}/vincular {id_sai: X}`, e o servidor recusava com "Escolha dois
  cadastros diferentes" — com dois cadastros diferentes escolhidos.
  ⚠️ **A trava do servidor está certa e não se mexe nela**: era a tela que a acionava sem
  querer. Afrouxá-la esconderia o defeito em vez de corrigi-lo, e a suíte passou a cobrar que
  mandar o mesmo id dos dois lados continue sendo 400.
  ⚠️ **A tela manda o cadastro ESCOLHIDO**, nunca o `id_sai` resolvido — o servidor re-resolve a
  direção pela mesma `previa`, então o que a pessoa confirmou é o que acontece, venha o pedido
  de que lado vier. O id escolhido viaja DENTRO da prévia, não casado por índice na lista.
  ⚠️ **Entre dois cadastros do Omie não há inversão** (nenhum controla estoque a mais que o
  outro), e por isso aquele caminho sempre funcionou — o defeito só existia no par PDV × Omie,
  que é justamente onde o critério "controla estoque" decide.
  🔑 **As duas suítes provavam a INVERSÃO e nunca a FUSÃO a partir do lado invertido.** A de API
  parava na prévia; a de navegador funde de verdade, mas começa do lado do Omie — onde não há
  inversão. **Um caminho que nenhuma das duas percorre é onde o defeito mora**: as duas ganharam
  o caso que começa no cadastro que vai ser absorvido.
  ⚠️ **Só absorve cadastro SEM história, e a lista de travas já foi MAIOR.** Ela barrava nota de
  entrada e vínculo de fornecedor, e isso estava errado: são PONTEIROS, não história — um item de
  nota diz "esta linha é deste produto", e se os dois cadastros são o mesmo produto, a linha muda
  de dono. O sintoma foi um caso real: `AGUA MINERAL C/GAS 600ML PLATINA`, com **zero** movimento
  no razão, recusado por causa de uma nota **não lançada**. Sobraram as travas do que de fato não
  se move: razão, lote, mês fechado, contagem de inventário, produção e ficha própria. Nota
  LANÇADA não escapa — ela gerou movimento, e o razão barra.
  ⚠️ Mudam de dono (`_REAPONTAVEIS`): item de nota, sugestão de produto na nota, fornecedor,
  embalagem, agenda de produção, linha de ficha e componente de combo. **Quatro têm unicidade
  composta com o produto**, e mudar o dono às cegas estouraria o índice — derrubando a fusão
  inteira, não só a linha: quando a gêmea já existe do lado que fica, a do absorvido é descartada.
  ⚠️ Com os DOIS carregando história, a recusa continua — e agora diz isso, em vez de mandar
  fazer ao contrário, que não resolveria nada.
  ⚠️ **Completa o que está em branco, nunca sobrescreve** — mesma regra do importador de
  fornecedores. `_carregar` faz `SELECT p.*` de propósito: enumerar as colunas ali faria a lista
  de campos completáveis viver em dois lugares, e um campo novo entraria na lista e não no
  SELECT. Foi o que aconteceu com `marca` na primeira versão.
  🔑 **A fusão BAIXA do estoque o que foi vendido e nunca saiu** (`baixar_vendas`, ligado por
  padrão). É o motivo de ela existir, e o caso é este:

      PRODUTO PDV    estoque  0   vendas 10
      PRODUTO OMIE   estoque 15   vendas  0
      ao vincular →  estoque  5   vendas 10

  O item do cardápio nasce sem controlar estoque, então as vendas dele nunca tocaram o razão.
  Sem a baixa, o resultado seria "comprou 15, vendeu 10, saldo 15" — e as 10 faltando
  apareceriam na primeira contagem como **ajuste de inventário**, que é justamente onde a
  diferença some sem nome.
  ⚠️ **Não é lançamento retroativo, e é por isso que pode.** A saída entra com a data de HOJE,
  num movimento só, dizendo de onde veio. Datá-la no passado cairia dentro de mês possivelmente
  já fechado.
  ⚠️ O tipo é **`SAIDA_VENDA`, não ajuste**: aquelas unidades foram vendidas mesmo. Como ajuste,
  engordariam a linha do CMV que quer dizer "não sabemos o que houve".
  ⚠️ **A conta é simples porque a trava garante**: só se absorve cadastro SEM movimento no
  razão, então nenhuma venda dele baixou — não há o que separar entre "já baixou" e "não baixou".
  ⚠️ A prévia mostra a quantidade, a prateleira e o **saldo que vai sobrar**, e avisa quando ele
  fica NEGATIVO (o razão aceita, com custo provisório, mas quem confirma tem de ver). Desligar é
  possível e a tela diz o que se perde.
  ⚠️ **Um movimento SÓ, com `origem_tipo = 'VINCULO'`.** Cancelar depois uma daquelas vendas
  antigas não devolve a unidade (o estorno procura `origem_tipo = 'VENDA'`) — aceito de propósito:
  a alternativa seria um movimento por venda antiga, todos com a data de hoje, enchendo o razão de
  linhas que não correspondem a nada que aconteceu naquele dia.
  ⚠️ O item de venda **sem** custo ganha o custo de hoje; o que já tinha congelado não é tocado.
  ⚠️ O absorvido vira **inativo e ARQUIVADO**, com a observação dizendo para onde foi — nunca
  apagado, porque auditoria e histórico continuam apontando para ele.

- 🔑 **Preço de venda POR LOJA — e sem migração** (`services/precos.py`, 31/08/2026). O índice
  único já previa os dois donos: `(id_produto, coalesce(id_unidade, 0)) WHERE vigente_ate IS
  NULL`. A regra é **o preço da loja manda; sem ele, vale o da casa** — a mesma forma da reserva
  do custo, o específico primeiro e o geral depois.
  ⚠️ **A queda para o preço da casa é o CASO COMUM, não conveniência**: quem abre a segunda loja
  cobra o mesmo na maioria dos itens, e obrigar a cadastrar duas vezes faria a filial nascer com
  centenas de pratos sem preço — e prato sem preço não vende.
  🔑 **A leitura nem filtrava por loja**: pegava a linha de `vigente_de` mais recente, de quem
  fosse — com um preço da casa e um de loja, o resultado era **arbitrário**. Estava assim em
  SEIS consultas, cada uma com a regra copiada por dentro. Agora ela é escrita uma vez.
  🔑 **E o gravador do cardápio estava errado de origem**: `tabelapreco/get/{filial}` é POR
  FILIAL, e o preço importado nascia como preço DA CASA. Com duas lojas, o valor da filial
  sobrescreveria o da matriz a cada importação — as duas terminariam com um preço só, o da
  última que sincronizou.
  ⚠️ **O formulário do produto grava o da CASA**, de propósito: fazê-lo gravar por loja faria o
  preço da casa nunca ser definido — cada filial teria o seu e nenhuma herdaria nada. O da loja
  tem bloco próprio, e os dois só aparecem separados com mais de uma loja.
  ⚠️ **Apagar não é ZERAR**: limpar devolve o preço da casa; zero diz que ali o prato é de
  graça. São coisas diferentes, e o histórico guarda as duas.
  ⚠️ **Setor continua GLOBAL e local por loja** — decisão registrada, não omissão: setor é
  organização do cardápio (o mesmo prato sai do bar nas duas lojas), local é prateleira física,
  que é de cada uma.

- 🔑 **A loja ganhou cadastro de verdade** (31/08/2026): `/lojas` virou só a LISTA, com botão
  de **Nova loja**; `/lojas/nova` e `/lojas/[id]` compartilham o mesmo formulário — nome,
  apelido, CNPJ, IE, endereço, contato e mesas.
  ⚠️ **O sistema sabia criar loja pela API e não oferecia isso a ninguém**, o que é o mesmo que
  não saber. A tela antiga juntava lista, seleção por clique na linha e o formulão de
  parâmetros embaixo, e trazia um bilhete admitindo o vão: *"cadastro completo da loja entra
  junto com a segunda unidade"*. Ela chegou.
  🔑 **Os parâmetros foram para DENTRO de cada loja**: o endereço passa a guardar a loja — dá
  para voltar, guardar o link e saber de qual se está falando. Mesmo corte de Compras, Vendas,
  Fornecedores e Usuários.
  ⚠️ **A caixa "é a matriz" não se desmarca sozinha**: só uma loja é matriz, e desmarcar a
  atual deixaria a casa sem nenhuma — a matriz é a resposta padrão de quem não escolheu loja.
  Para trocar, marca-se na outra, e o servidor tira daqui.
  ⚠️ **A integração NÃO ficou na tela da loja**, de propósito: ela é por loja, mas mora em
  Integrações, resolvida pelo seletor do topo. Duas portas para a mesma configuração seriam
  duas versões da mesma verdade. A tela de nova loja DIZ isso antes de salvar — quem abre a
  filial esperando que ela já converse com o PDV descobriria o contrário no primeiro dia.

- 🔑 **O seletor de LOJA virou o primeiro `<select>` do documento** (31/08/2026) — e derrubou
  DEZ checagens do navegador assim que existiu a segunda loja. Elas liam `["1","15"]`, os ids
  das lojas, achando que liam os tipos de produto; e `p.select("select", …)` chegaria a
  **trocar a loja no meio do teste**, com a falha aparecendo três telas adiante. Tudo passou a
  ser escopado em **`main select`** — o conteúdo da página, não a casca.
  ⚠️ É a armadilha do "primeiro elemento que casa" outra vez, e a pior versão dela: **some
  enquanto há uma loja só e volta no dia em que a casa abre a filial**.
  ⚠️ **E a filial de teste da suíte tinha ficado ATIVA na base do dono** — a limpeza do fim só
  roda quando a rodada chega lá. Virou `atexit`, que roda mesmo com traceback: mesma lição do
  `preservar_credenciais`.

- ⚠️ **A linha de unidade de compra se remove ONDE ELA ESTÁ** (02/09/2026, pedido do dono).
  O rodapé dizia "remover a última": quem tinha caixa, fardo e palete e queria tirar o fardo
  apagava dois e redigitava um. Cada linha ganhou o seu `remover`, e ele some quando resta uma
  só — produto sem nenhuma unidade de compra não converte nota nenhuma.

- 🔑 **Reaproveitar "a primeira ficha homologada da base" caiu pela SEGUNDA vez** (02/09/2026),
  e agora num produto **`NA_HORA`** — que é produzido e baixado no mesmo instante da venda e por
  isso não se agenda. A primeira vez tinha sido num produto inativo. E o filtro não tinha como
  ser feito pela lista: **`/produtos` não devolve `modo_producao`**, então o teste "filtrava" por
  um campo que não vinha e o filtro era um no-op silencioso. A checagem passou a criar a
  **própria** ficha, sempre. **Precondição garantida, nunca suposta** — e cada suíte procura os
  registros DELA.

- ⚠️ **`produtos.id_local_padrao` é UM local, e local pertence a UMA loja** (31/08/2026). A
  produção usava esse local direto, com o `id_unidade` de quem estava produzindo: a filial que
  fizesse um molho cujo local padrão é a câmara da MATRIZ gravaria o movimento com a loja da
  filial e a prateleira da matriz. O saldo tem chave `(loja, local, produto)` — nascia uma
  **linha fantasma**, e o produto ficava num lugar onde ninguém o acha. `_local_desta_loja`
  aceita o local padrão só na loja dona dele; fora dela, cai no principal de quem produz.
  ⚠️ Não é o cadastro que está errado: o local padrão é a resposta certa na loja dele.

- 🔑 **A busca de vendas passou a trazer os CADASTROS junto** (migração 048,
  `cardapio.sincronizar_cadastros`, 01/09/2026, pedido do dono). Prato que nasce no PDV é
  cadastrado aqui; prato desligado lá é desativado aqui. E o cadastro vem **antes** da venda,
  de propósito: prato criado hoje e vendido hoje entraria como item sem vínculo e sem custo,
  esperando alguém percorrer a fila.
  🔑 **20/10/2026 — INVERTIDO (1.1.115): enquanto o envio ao PDV está DESLIGADO, o PDV é o
  dono do cadastro e a busca de vendas ALINHA** (pedido do dono: *"como ainda não estamos
  enviando nada para o PDV, o preço que deve ser considerado é do PDV; quando as vendas são
  importadas, os produtos devem ser atualizados, cadastrando os novos e ajustando os produtos
  que tiveram alteração, inclusive de preço"*). `sincronizar_cadastros` chama
  `importar(alinhar=do_pdv, precos_tambem=do_pdv, trocar_unidade=False)`, onde `do_pdv` =
  `_preco_e_do_pdv` (envio desligado). ⚠️ Correção feita AQUI num produto do PDV volta a ser a
  do PDV na busca seguinte — o conserto é no PDV. ⚠️ A unidade só se COMPLETA (vazia), nunca
  se troca sozinha: trocar UN por KG com saldo sem converter estoque e custo é a armadilha da
  troca de unidade; o botão "Importar cardápio" continua trocando, porque ali alguém olha.
  Com o envio LIGADO, vale o texto abaixo. Resposta: `alinhados` (PDV dono) ou
  `situacao_mudou` (Botané dono); a frase diz "N atualizado(s) pelo PDV". Cobertura:
  `smoke_pdv_legal.py` 8g2, os dois lados.
  (Histórico) **Mas só CRIAR e DESATIVAR — nunca alinhar** (`importar(alinhar=False)`). O alinhamento
  (nome curto, categoria, setor, unidade, NCM, CEST, EAN, preço) continua sendo o botão
  "Importar cardápio", e a razão é a que já estava escrita no código: *o que evita o ping-pong
  é ser MANUAL*. Rodá-lo sozinho, de hora em hora, desfaria **calada** a correção de quem
  arrumou a categoria de um prato à mão. Separar em duas o que era uma função só é o que deixa
  a sincronização automática existir sem reverter a decisão de 30/08.
  ⚠️ **`ativo` é o único campo que a sincronização automática escreve**, e é o que se pediu:
  ninguém corrige `ativo` à mão esperando que ele fique — produto desligado no cardápio tem de
  sumir das listas daqui.
  ⚠️ **Nada é desativado por AUSÊNCIA.** Só o item que vier com a situação desligada. Sumir da
  lista é ambíguo: `getlistaresumida` já devolveu 570 de 630 sem avisar que faltavam sessenta,
  e uma leitura truncada desativaria dezenas de pratos de uma vez — derrubando o vínculo das
  vendas que chegassem depois.
  🔑 **Na agenda, UMA VEZ POR DIA** (`integracoes.cardapio_em`). A busca de vendas pode ser
  HORÁRIA, e ler os 630 itens 24 vezes por dia para achar um prato novo é caro sem ser mais
  útil: prato novo não nasce de hora em hora. O botão "Buscar no PDV" sincroniza **sempre** —
  ali é alguém pedindo.
  ⚠️ **Relógio PRÓPRIO, não `ultima_sincronizacao`** — aquela é o relógio das VENDAS e avança a
  cada busca. Mesma lição do `agenda_rodou_em`.
  ⚠️ **Falhar o cadastro NÃO impede a busca de vendas**, e a ordem é essa de propósito: venda
  não importada é receita faltando no CMV; cadastro não sincronizado é um item que fica na fila
  mais um dia. Derrubar a segunda por causa da primeira trocaria um problema pequeno por um
  grande. O erro viaja na resposta, em `cadastros.erro`.
  ⚠️ **O preço nem é PEDIDO no modo desligado**: `tabelapreco/get` é uma chamada a mais, e ele
  não seria gravado — pedir seria gastar requisição para jogar fora.
  ⚠️ E o número dos cadastros entra na frase só quando **aconteceu** alguma coisa: "0 produto
  novo" em toda busca é ruído, e ruído esconde o dia em que o número não é zero.

- 🔑 **`produtos/save` NÃO cria a linha de `tabelapreco` — medido** (30/08/2026): 631 produtos
  no cardápio para **630** linhas de preço. O produto criado pelo Botané nasce **sem preço e
  sem tributação** (CFOP, CSOSN, CST e `codICMS_ISS` vazios), e com `validarImpostos = true`
  em todos os 630 é provável que ele trave no caixa. `tabelapreco/save` existe no catálogo —
  criar essa linha é a decisão fiscal que ficou para depois.
  ⚠️ **São CINCO campos fiscais obrigatórios na prática, não três**, e eles moram na linha de
  PREÇO: `codCFOP` (5102), `codCSOSN` (102/103), `codCST` (00), `codICMS_ISS` (5) e
  `codPisCofins` — este preenchido em **630 de 630**, o único que existe até no produto sem
  CFOP. No cadastro do produto há só `codigoNCM`, `codigoCest` e `origem`.

- ⚠️ **Desativar no PDV NÃO volta para o Botané, em nenhum dos três.** A importação do cardápio
  completa apenas `id_categoria`, `id_setor`, `ncm`, `codigo_barras` e `um_estoque` — **`ativo`
  não está na lista**, e o `status` de lá só é usado quando o produto NASCE aqui. Categoria e
  setor a importação apenas cria. **Nome alterado no PDV também não volta**, pela mesma regra.
  ⚠️ E a assimetria é deliberada: desativar AQUI tira do PDV (produto), porque o que autoriza
  mexer no `status` de lá é a PENDÊNCIA — uma mudança feita neste sistema.
  ⚠️ **Setor não tem como ser desativado**: o modelo da impressora é `{codigo, nome, kds}` e
  mais nada. Por isso a tela diz "fora da integração", não "desativada".

- 🔑 **A lista das tabelas de apoio abre com o que está EM USO** (30/08/2026), com a caixinha
  "mostrar inativos" de Produtos. O inativo aparecia junto, só com opacidade baixa — e numa
  base com histórico ele é a maioria. ⚠️ O corte é do SERVIDOR: os quatro endpoints já tinham
  o parâmetro, e o padrão deles sempre foi "só os ativos" — era a TELA que pedia todos.

- ⚠️ **Editar `api/` com o `--reload` ligado derruba a requisição de quem está usando o
  sistema** — e o navegador só sabe dizer "Failed to fetch". Aconteceu duas vezes com o dono
  no meio de um envio ao PDV. Vale igual para rodar suíte de API enquanto alguém cadastra: ela
  escreve na MESMA base local, e deixou 13 produtos, 2 setores, 4 categorias e 14 pendências
  órfãs no cadastro real dele.

- 🔑 **Apagar uma categoria aqui poderia DUPLICAR o cardápio do cliente** (30/08/2026). O
  `codRefExterna` do grupo aponta para o id da nossa categoria; sem ela, o grupo sumia do
  `por_ref` (ninguém o reivindica) **e** do `por_nome` (que só recebe grupo sem dono) — e a
  categoria recadastrada com o MESMO nome não achava nada dos dois lados: a fila proporia
  **CRIAR**, e o botão Enviar criaria 30 grupos repetidos. Bastava apagar UMA categoria.
  Agora grupo de dono inexistente volta a ser adotável pelo nome, e a fixture tem um grupo
  órfão para a suíte cobrar isso sempre.

- 🔑 **O PRODUTO no envio, e o Botané virando DONO DO PREÇO** (migração 044, 29/08/2026).
  O que sai é **valor, nome, setor e categoria** — decisão do dono, nestas palavras.
  ⚠️ **NENHUM imposto é enviado, e isso é a trava mais importante do arquivo.** Os campos
  fiscais estão preenchidos em **629 de 630** no PDV (CFOP 5102, CSOSN 102, CST 00, PIS/Cofins
  e o objeto da reforma tributária) e o Botané **não tem nenhum deles**. Mandá-los zerados —
  o que um `{**nosso}` faria sozinho — derrubaria a emissão fiscal do cliente. `corpo_do_produto`
  leva descrição, grupo, impressora, unidade, NCM, CEST, EAN e `status`, e nada mais; a suíte
  cobra a AUSÊNCIA dos oito campos fiscais.
  ⚠️ **`produtos/delete` nunca é chamado.** Sair do cardápio é `status: false`.
  🔑 **O preço mora noutra tabela, e por isso são DOIS gatilhos.** Mudar o preço não toca em
  `produtos` — sem o gatilho de `produto_precos`, um envio diria "tudo integrado" com o
  cardápio cobrando o valor velho. Ele é só de **INSERT**: linha nova É a mudança de preço; o
  `UPDATE` de lá só fecha a vigência da anterior. ⚠️ E `NEW.id` ali é o id da LINHA DE PREÇO —
  usá-lo criaria pendência para um produto que não existe, e ela nunca sairia da fila.
  ⚠️ **`enviar_preco` é ler → mudar só `valor` → gravar.** A linha de `tabelapreco` volta como
  veio; qualquer campo não repetido seria apagado, e são os fiscais que moram ali.
  🔑 **Ser dono do preço obriga a PARAR de importá-lo.** `cardapio.importar` deixa de ler
  `tabelapreco` quando `enviar_ao_pdv` está ligado naquela loja — senão os dois sistemas
  brigam: o preço alterado lá volta por cima na sincronização seguinte, o envio o desfaz, e
  `produto_precos`, que existe para responder *"quando o preço subiu?"*, vira ruído de ida e
  volta. ⚠️ Só o PREÇO para de vir: nome, grupo, impressora e NCM continuam sendo importados —
  dono do preço não é dono de tudo.
  ⚠️ **`ativo` ENTRA na regra do produto, ao contrário da categoria.** Lá o campo é sazonal e
  tem donos diferentes; aqui, desativar um produto deve tirá-lo do cardápio. O que impede o
  ping-pong é a **pendência**: é a mudança feita AQUI que autoriza mexer no `status` de LÁ.
  Desativaram no PDV e nada mudou aqui? Não há pendência, e nada é reativado.
  ⚠️ **O casamento é pelo `codigo_pdv`, NUNCA por nome** — é a lição do REDBULL → LIMÃO TAITY,
  e escrevendo ela criaria produto em cima do cadastro errado.
  ⚠️ **Produto INATIVO aqui não NASCE no cardápio** (eram 67, resíduo de suíte): povoar o PDV
  com o que a casa já não vende. E **vínculo perdido não vira cadastro novo** — `codigo_pdv`
  guardado que sumiu do cardápio (137, com nomes de teste) vira `SEM_PAR`, à VISTA na aba
  Integrados e sem ação: criar um segundo cadastro deixaria o código velho apontando para o
  nada e um duplicado no lugar.
  🔑 **18 "PAO DE QUEIJO" quase foram criados no PDV do cliente**, e a causa era do TESTE:
  `_soltar_codigo()` limpava o `codigo_pdv` e deixava `integrado_pdv = true`, então o resíduo
  entrava na fila como CRIAR. Fila derivada tem esta propriedade — lixo de suíte vira proposta
  de escrita no sistema de quem está vendendo. Conferir a fila ANTES de mandar, sempre.

- **O fechamento congela a movimentação junto** (`cmv_movimentacao`): fechar o mês trava o
  relatório que explica o número, não só o número. Nome, código, categoria e setor vão
  **gravados** — renomear o produto depois não reescreve mês fechado. ⚠️ O congelado é do MÊS
  INTEIRO: um recorte dentro dele não vem congelado, e a resposta traz `mes_fechado` para a
  tela oferecer o mês completo em vez de deixar mandarem o parcial ao contador.

- **`UTENSILIO` — "Utensílios"** (migração 037, 27/08/2026), pedido da cliente.
  Prato, talher, taça, panela e avental entravam como INSUMO ou REVENDA e sumiam dentro do
  custo da comida.
  🔑 **O que o separa de EMBALAGEM e MATERIAL_LIMPEZA não é ser "não comida" — os três são. É
  que utensílio NÃO É CONSUMIDO**: marmita sai com o pedido, detergente acaba; uma taça vive
  meses e some num sábado. Ele quebra, some e é REPOSTO. Por isso ganhou grupo próprio no CMV
  em vez de virar apêndice do de limpeza: "quanto se quebrou e se repôs no mês?" não é a mesma
  pergunta que "quanto disto não é comida?".
  ⚠️ **Nasce FORA do CMV real** (`considerar_no_cmv = false`), pelo mesmo motivo do grupo de
  limpeza: taça quebrada não é custo do prato, e o food cost é o percentual que vira decisão de
  cardápio. Como nenhum produto tinha o tipo ainda, **nada no passado muda** — todo mês já
  fechado continua idêntico, e a suíte cobra que comprar utensílio não mova o CMV real.
  ⚠️ **A lista viva é `TIPOS`, em `api/models/produtos.py`** — `cmv_grupos`,
  `inventario_selecao` e o router do CMV a importam, então o tipo se propaga sozinho para
  grupos, filtro de inventário e painel. **Não há CHECK no banco de propósito**: tipo novo é
  migração de dado, não alteração de tabela. Mas são DUAS listas, e a outra é
  `TIPOS_PRODUTO` em `web/lib/cadastros.ts` — mexer só numa faz o servidor aceitar um tipo que
  ninguém consegue escolher (a lição do EAN, na direção inversa: essa não quebra nada, só
  nunca aparece). O `verificar.mjs` passou a contar os tipos do `<select>`.
  ⚠️ **`TIPOS_CATEGORIA` é uma TERCEIRA lista** (`api/models/cadastros.py`), e estava sem
  `MATERIAL_LIMPEZA` desde a 029: a tela oferecia o tipo e o servidor recusava com 422 —
  ninguém tinha tentado criar a categoria ainda. Corrigido junto. Ela espelha `TIPOS` menos
  `KIT`, que não se classifica em categoria de compra.
  ⚠️ Tipo inválido devolve **400 com a lista inteira na frase**, não 422 — "UTENSILIOS" no
  plural é o erro provável, e a resposta mostra a grafia certa.

- ⚠️ **`<select>` alimentado por endpoint paginado é uma lista mentirosa — e MUDA.** O produto
  da ficha vinha de `/produtos?tipo=PRODUZIDO`: eram os 200 primeiros em ordem alfabética.
  Enquanto a casa tinha dezenas de pratos, ninguém notou; ao importar o cardápio do PDV (627
  itens), o prato recém-criado deixou de estar na lista — e o `<select>` não tem como dizer isso.
  A tela ficava certa, o produto simplesmente não estava lá, e o formulário recusava salvar sem
  explicar. Virou `BuscaCadastro`, que é o padrão da casa exatamente para isto. A regra de bolso
  do `<select>` continua valendo — **poucos por natureza** (categoria, setor, local, unidade) —,
  e produto nunca foi disso.

- ⚠️ **Rodar a suíte de API junto com a de navegador inventa falha.** As duas disputam a mesma
  API local; a de navegador espera tempos fixos, e sob a carga da outra a tela não pinta a
  tempo. Duas checagens do formulário de produto "falharam" assim e passaram sozinhas na
  rodada seguinte — meia hora atrás de um defeito que não existia.

- ⚠️ **As suítes têm de sobreviver a uma base com dado REAL, não só a uma base virgem.** Depois
  de importar 37 notas e 2.183 produtos de uma conta de verdade, SEIS checagens quebraram — e
  nenhuma por bug do sistema: pegavam "o primeiro produto que controla estoque" (caiu num
  rascunho sem unidade), "o primeiro item pendente" (caiu numa nota do cliente), buscavam nota
  numa LISTA paginada onde a da fixture não estava mais, ou afirmavam sobre as primeiras linhas
  de um CSV. Regra: **cada suíte procura os registros DELA**, pelo código ou pelo número que
  ela mesma criou, e garante a precondição em vez de supô-la.
  ⚠️ **Vale igual para o teste de TELA, e lá o disfarce é outro**: "o primeiro `select` da
  página". A contagem de inventário tem 257 linhas numa base real, e a primeira é a que a
  ordem alfabética entregar — caiu num rascunho do catálogo do Omie, sem unidade de estoque,
  cujo seletor legitimamente não tem o que oferecer. A checagem acusava a tela de um defeito
  que era do dado. Agora ela acha o cartão pelo NOME do produto daquela rodada (em maiúsculas,
  que é como o gatilho grava) — e o "digitar grava sozinho" escreve nele, em vez de deixar
  contagem em produto de terceiro.

- 🔑 **O custo vazava pelo cadastro, e a porta era o `SELECT p.*`** (10/09/2026, achado numa
  varredura de permissões). `GET /produtos/{id}` devolvia `custo_referencia` a QUALQUER pessoa
  logada, enquanto `GET /produtos/{id}/custo` respondia **403** à mesma pessoa por falta de
  `estoque.saldos`. Medido com um usuário cuja única permissão era `producao.agenda`:
  **R$ 2,759514 de um lado, 403 do outro** — a mesma informação com duas respostas, e a de trás
  era a que abria.
  🔑 **Havia uma SEGUNDA porta, pior**: `_locais_do_produto` devolve `custo_medio` e `valor` por
  prateleira, e sai em `GET /produtos/{id}` e `GET /produtos/{id}/locais`, as duas só
  autenticadas. A tela já escondia as colunas (`podeVerCusto`) — o servidor mandava o número
  assim mesmo. Tela que esconde não protege: protege quem corta na rota.
  ⚠️ **A chave é a mesma do `/custo`** (`estoque.saldos`), de propósito: custo é dado de ESTOQUE
  e não vira dado de cadastro por estar nesta tela. Duas chaves para o mesmo número seriam duas
  políticas para a mesma coisa.
  ⚠️ **Some do corpo, não vira 403.** Quem edita produto sem ver dinheiro tem direito ao resto
  do cadastro; negar a tela inteira por três campos tiraria trabalho de quem pode fazê-lo. É a
  mesma escolha que o custo do KIT já fazia (`if not ctx.pode("fichas.custos")`). A QUANTIDADE
  por prateleira também fica: "onde o produto está" é pergunta de cadastro.
  ⚠️ **A primeira versão da checagem usou o usuário de cozinha das suítes — que TEM
  `estoque.saldos`** — e o bloco inteiro foi pulado em silêncio: 63 checagens antes, 63 depois.
  Teste que não roda passa. Agora ele cria papel e usuário próprios e AFIRMA que a permissão
  falta antes de medir.

- 🔑 **A troca de unidade deixou de ser recusada quando há razão** (19/09/2026, pedido do
  dono). `troca_de_unidade.avaliar` contava os movimentos e parava ali; agora ele planeja a
  conversão, e `aplicar` chama `estoque.converter_unidade` antes de mexer no cadastro. O
  plano leva o **saldo prateleira por prateleira**, que é o que a tela escreve antes do sim.
  ⚠️ **A quarta fonte do fator é a PESSOA** (`_fator(..., informado)`), e ela vem na FRENTE
  das três antigas: quem digitou o número está olhando a mercadoria; o cadastro pode estar
  velho.
  ⚠️ **Sem saber a relação, o sistema PERGUNTA em vez de recusar** — `precisa_fator` é o que
  abre a caixinha *"Quantos KG vale 1 UN?"*. KG→G ele resolve sozinho, pela grandeza; UN→KG
  ninguém resolve sem alguém dizer. ⚠️ Mas **sem resposta continua recusando**: gravar a
  unidade nova deixando a quantidade seria o pior dos mundos.
  ⚠️ **Com SALDO sempre há o que converter.** O atalho "não havia número nenhum para
  converter" existe para o rascunho recém-importado; aplicá-lo a um produto com mercadoria na
  prateleira viraria a unidade deixando a quantidade intacta.
  ⚠️ **`fator_troca_unidade` sai de `dados` com `pop`, não `get`**: é instrução da troca, não
  campo do produto. Deixado ali, o filtro de `_EDITAVEIS` o descartaria em silêncio.
  ⚠️ **As fichas NÃO precisam ser convertidas**: `ficha_itens.um` guarda a unidade do item, e
  o conversor central resolve na hora do custo. Medido: 224 itens já usavam unidade diferente
  da do insumo antes disto.

## A aba Catálogo do produto (migração 083, 22/09/2026)

🔑 **Pedido do dono:** *"no cadastro de produtos, quando utilizando Reservas, criar uma nova
aba chamada Catálogo. Nesta aba teremos Foto e um campo para Informação Adicional."*

- 🔑 **A aba pede TRÊS coisas ao mesmo tempo**: a casa usar Reservas
  (`parametros.reservas_ligado`, o mesmo interruptor do menu), o produto já existir — a foto
  sobe por rota própria e precisa de um id, como Fornecedores e Movimentação já exigiam — e o
  produto **ir ao balcão**.

- 🔑 **"Vai ao PDV" NÃO é `integrado_pdv`** (pedido do dono, 22/09/2026: *"disponibiliza
  somente esta aba para produtos que são utilizados no PDV"*), e a diferença custa caro.
  ⚠️ `integrado_pdv` é sobre **escrita**: se o Botané deve criar ou atualizar o produto lá.
  **Com `codigo_pdv` preenchido e a marca DESLIGADA** existe um estado legítimo e comum —
  *veio do PDV e a casa não quer que o Botané mexa* —, e esse produto é vendido no balcão todo
  dia. Cortar por `integrado_pdv` esconderia a aba justamente dos itens que a casa mais vende.
  🔑 São os dois caminhos: **marcado** (existe lá, ou está na fila para ser criado) **ou com
  código** (veio de lá). Ver `vendas.md`, seção "Enviar ao PDV".
  ⚠️ **`codigo_pdv` entra na tela como LEITURA, fora do formulário** — pela mesma regra do
  `absorvidoPor`: quem o escreve é a importação do cardápio e as rotas do Vincular, e pôr em
  `f` o faria viajar de volta no PUT.
  ⚠️ **E desmarcar o PDV com a aba ABERTA deixava a tela em branco**: o painel deixa de ser
  desenhado e o `aba` continua apontando para ele. Volta para a Principal, que é de onde a
  pessoa acabou de mexer. ⚠️ Só dá para topar nisso com `integracoes.enviar_ao_pdv` LIGADO —
  a caixa nem aparece com o envio desligado —, o que torna o caso fácil de não testar.
- 🔑 **Os nomes das colunas são GENÉRICOS; a aba é que é do catálogo.** Foto de produto é
  atributo do produto: no dia em que a ficha técnica, o PDV ou um cardápio impresso quiserem a
  mesma imagem, ela já está em `foto_url`. `catalogo_foto_url` teria de ser lido como "a foto
  que por acaso mora no catálogo".
- 🔑 **`nome_catalogo`: o nome como o CLIENTE lê** (migração 085, pedido do dono: *"além da
  Informação Adicional, colocar o Nome para catálogo junto"*). Nulo quer dizer *"use o nome do
  cadastro"* — o produto cujo nome já serve à vitrine não precisa de dois.
  🔑 **Nasceu de um defeito visível**: o cardápio no site mostrava "BATATA RÚSTICA" onde o
  cardápio impresso diz "Batata Rústica". O cadastro normaliza em CAIXA ALTA, e isso é certo lá
  dentro — código, busca e conferência de nota vivem melhor sem diferença de caixa.
  ⚠️ **As três saídas que foram recusadas, e por quê**: minúsculas por CSS quebraria sigla
  ("NCM", "IPA"); *title case* automático erra nas preposições do português ("Suco De
  Laranja"); e renomear o produto mudaria o nome para TODO o sistema — nota, estoque, ficha e
  PDV — para resolver um problema que é só da vitrine.
  ⚠️ **O nome do cadastro não muda junto**, e a suíte cobra isso: é um segundo nome, não um
  apelido que reescreve o primeiro.

- ⚠️ **`informacao_adicional` NÃO é `observacao`, e a diferença é quem lê.** Observação é
  recado interno, escrito para quem trabalha na casa; esta é para o CLIENTE. Misturá-las
  publicaria *"conferir com o fornecedor, veio errado da última vez"* no site. A tela diz isso
  embaixo do campo, e a suíte cobra que sejam duas colunas.
- 🔑 **A foto tem rota própria e é gravada NA HORA** (`POST /produtos/{id}/foto`, multipart).
  ⚠️ Um campo de arquivo dentro do formulário faria quem só arruma o preço carregar megabytes
  a cada salvar — o cadastro é JSON e salva inteiro. ⚠️ E a tela AVISA que a foto não espera o
  "Salvar": sem isso, quem trocasse a imagem e saísse sem salvar acharia que perdeu.
- ⚠️ **Gravar a nova, apontar e apagar a velha são UMA coisa só**, no mesmo cursor — é a lição
  que a logo pagou: gravar numa transação e apagar noutra deixa, num erro no meio, o registro
  apontando para arquivo que já não existe.
- ⚠️ **Campo novo numa resposta com `response_model` precisa dos DOIS lugares.** O
  `SELECT p.*` já trazia `foto_url` e `informacao_adicional`, e o FastAPI os **recortava fora**
  em silêncio: a tela recebia nulo num campo que o banco tinha preenchido. É a terceira vez
  desta armadilha na casa (`reservas_ligado` no `/auth/me`, `porcao_qtd` da ficha) — desta vez
  a suíte pegou de primeira.

⚠️ **Nada LÊ estes campos ainda.** O catálogo do site é um PDF; foto e informação adicional
são cadastro, esperando a vitrine que os mostre. Ver [`catalogos.md`](catalogos.md).


- 🔑 **O alerta de rascunho conta só o que está EM USO** (`services/produtos_em_uso.py`,
  05/10/2026). "Produto em rascunho" marcava 1.356 no ar e ninguém lia: quase tudo é resíduo
  da carga do catálogo do Omie. Em uso = aparece em nota ABERTA, foi vendido nos últimos 30
  dias ou tem saldo (positivo ou negativo). A frase do alerta diz quantos ficaram de fora.
  ⚠️ **A condição é escrita UMA vez** e serve ao alerta e ao filtro `em_uso` de `GET /produtos`
  ("Rascunho em uso" na tela): se as duas discordassem, o alerta diria 40 e a lista aberta por
  ele mostraria outro número. A suíte cobra que contem igual.
  ⚠️ **O link do alerta estava QUEBRADO desde sempre**: apontava `/produtos?status=RASCUNHO`,
  e a tela lê `situacao` — abria a lista sem filtro nenhum.

- 🔑 **Trocar a unidade com o estoque ZERADO deixava o custo na unidade antiga** (05/10/2026,
  achado no café de 250 g do Botané). O pacote era estocado em KG (R$ 133,46 o quilo) e foi
  passado para UN com a nota estornada. A troca converteu `custo_referencia`, mas há dois custos
  por unidade de estoque guardados FORA de `produtos`, e os dois ficaram como estavam: o
  `custo_medio` da prateleira VAZIA (a memória do último custo, de onde sai o custo provisório
  da saída sem saldo) e o `produto_fornecedor.ultimo_preco` (o segundo degrau da cascata). O
  pacote passou a "custar" R$ 133,46 — quatro vezes o certo — até a nota seguinte entrar.
  ⚠️ **Com saldo o defeito não aparecia**: o par de movimentos da conversão acerta o médio da
  prateleira que tem mercadoria, e era o único caso que a suíte media.
  Agora `troca_de_unidade.aplicar` leva os dois (`estoque.converter_custo_guardado` + o
  `UPDATE` do preço do fornecedor), o levantamento os conta como "algo a converter" (então o
  fator é exigido), e a auditoria diz quantos foram levados.
  ⚠️ **`_ultimo_medio_conhecido` só lê movimento gravado na unidade de HOJE** (`um`, migração
  076): o custo de um movimento antigo é por KG se o produto era KG.
  ⚠️ **A prateleira vazia não vira movimento**: não há quantidade nem valor mudando de lugar —
  zero vezes qualquer custo é zero. Muda só em que unidade o custo guardado está escrito.
  Cobertura: bloco 10 do `smoke_troca_de_unidade` — sem a correção, 4 das checagens falham.

- 🔑 **Produto comprado e vendido em PACOTE, e usado em receita por PESO** (o mesmo café).
  A venda baixa a quantidade vendida na unidade de ESTOQUE e congela o custo dessa unidade:
  estocado em KG, vender 1 pacote tirava 1 kg e custava o quilo. O cadastro certo é estoque em
  **UN** (o pacote) com a equivalência de peso no cartão de unidades — `1 UN = 250 G` (e
  `1 UN = 0,25 KG` se alguma ficha usa quilo). A ficha continua pedindo gramas: 18 g baixam
  0,072 UN. Conferido na base local antes de aplicar nos dois cafés do ar.

## Armadilhas já pagas

- ⚠️ **Teste de tela que procura "o produto que contém X" cai no produto de outra rodada.**
  Produto com movimento não é apagado, vira INATIVO — então a base acumula um por rodada. O
  `verificar.mjs` clicava no primeiro item cujo nome continha `"Est tela"`, sem o marcador: a
  partir da segunda rodada a entrada de 10 kg ia para o produto de OUTRO teste, o desta ficava
  com saldo zero, e a checagem acusava a tela de não gravar. Duas checagens falhavam de forma
  intermitente e pareciam instabilidade do navegador. Vale a mesma regra das suítes de API:
  **cada teste procura o registro DELE**, pelo nome completo com marca de tempo.
  ⚠️ E `foto(fullPage)` no painel de CMV estoura o tempo do protocolo do Chrome — a página tem
  composição, ABC e margem, todas longas. Fotografar a tela do assunto, não a maior.

- Produto, fornecedor e categoria **não são apagados** quando já têm uso: viram inativos.
  Os testes contam com isso (reaproveitam em vez de recriar).

- **Um produto tem UMA unidade de estoque e N de compra** (20/08/2026, migração 015):
  `produto_unidades` (CX=12, FD=6, palete=480). `produtos.um_compra/fator_compra` continuam
  como reserva e são mantidos em dia pela unidade padrão. ⚠️ A ordem em `_fator_do_item`:
  de-para confirmado → **unidade da nota no cadastro** → fator do fornecedor → fator de
  compra. A unidade da nota vem antes do fornecedor porque casa pela UNIDADE; o número do
  fornecedor não diz em que embalagem.

- ⚠️ **CX, FD, PCT, BDJ e UN são todas grandeza UNIDADE com fator 1**: a conversão de
  grandeza diria que 1 CX = 1 PCT e engoliria a caixa de 12. `custos.converter()` agora
  **recusa** o par (devolve `None`) quando os dois lados são UNIDADE com o mesmo fator base —
  quem sabe o tamanho da caixa é o cadastro do PRODUTO. Dúzia continua convertendo: o fator
  12 é que separa "unidade de medida" de "nome de embalagem".

- 🔑 **Trocar a unidade de estoque CONVERTE o que depende dela**
  (`services/troca_de_unidade.py`, 08/09/2026, pedido do dono: *"o custo está em CX, mas
  alteramos para o estoque em UN e a unidade de compra CX — deve fazer a alteração. E caso
  haja alteração e não for possível fazer a conversão, apresentar uma mensagem de
  validação"*). A unidade de estoque é o **denominador de tudo**: custo de referência,
  mínimo, máximo e os fatores de `produto_unidades` são todos *por unidade de estoque*.
  ⚠️ **O custo DIVIDE e as quantidades MULTIPLICAM** — a caixa de 12 a R$ 60 dá unidade a
  R$ 5, e um mínimo de 2 CX vira 24 UN. Trocar os dois sentidos daria R$ 720 por unidade.
  ⚠️ **Quem já tem razão não troca**: `estoque_movimentos` é append-only, e converter só o
  cadastro faria saldo e histórico falarem unidades diferentes.
  ⚠️ Dividir o custo por cem ou mais **pergunta antes** (409): foi assim que uma caixa de
  1.000 unidades a R$ 33,99 virou R$ 0,03 com um fator invertido, e não voltou.
  🔑 **E multiplicar por cem ou mais pergunta igual** (12/09/2026, pedido do dono). É o MESMO
  fator invertido visto do outro lado, e tão irreversível quanto — a conversão só roda quando
  a unidade muda, e `custo_referencia` não tem tela de edição. O custo que dispara não some da
  vista como o zero: ele contamina toda ficha que usa o insumo e aparece no CMV do mês, longe
  da causa. ⚠️ **A direção subiu de importância** quando a troca passou a aceitar a relação
  lida ao contrário: antes, multiplicar o custo por mil exigia uma conversão de grandeza
  (G→KG); agora basta um fator de embalagem errado, que é o número que mais tem palpite no
  cadastro. ⚠️ `custo_zera` (booleano) virou **`custo_salto`** — `"zera"`, `"dispara"` ou
  nulo —, a frase de cada caso mora no service (`frase_do_salto`, junto da regra que decide
  perguntar, senão o dia em que a régua mudar a frase fala da antiga) e a tela troca título,
  aviso e texto conforme o sentido. ⚠️ O corte é o mesmo cem nos dois lados: régua diferente
  por sentido seria uma decisão a mais para defender sem nenhum caso que a peça. 1 CX = 12 UN
  continua gravando sem perguntar.

- 🔑 **A relação entre duas unidades vale nas DUAS direções — e lia-se só numa**
  (12/09/2026, relato do dono: *"no estoque o produto está em KG e a compra em PCT, às vezes
  dá uma mensagem que a conversão não aceita e não é permitido salvar"*). `_fator` perguntava
  se a unidade de compra era a **antiga**; com o estoque em KG e a compra em PCT, a pessoa que
  quisesse estocar em PCT levava recusa — enquanto o cadastro ali do lado já dizia que 1 PCT =
  5 KG, que é a mesma coisa que 1 KG = 0,2 PCT. Agora a segunda fonte é
  `custos.fator_de_embalagem(produto, unidade NOVA)`, **invertida**.
  ⚠️ **E a frase da recusa mandava fazer o que não funcionava**: "cadastre a embalagem do
  produto", sendo que `produto_unidades` não era consultado ali. Quem seguia a instrução
  levava a mesma recusa e não tinha como saber por quê. Hoje é consultado — é o mesmo
  `fator_de_embalagem` da nota e da ficha —, então a frase virou verdade.
  ⚠️ **O número vem do BANCO, nunca do formulário.** `fator_compra` quer dizer "quantas
  unidades de estoque cabem em uma de compra", e a unidade de estoque do formulário é a NOVA:
  com as duas iguais o campo vale 1 e não diria nada. Quem responde é o cadastro de antes.
  ⚠️ **A unidade de compra que vira a de estoque tem fator 1**, e `aplicar` passou a
  normalizá-lo. Sem isso ficava "1 PCT = 5 PCT" gravado: hoje não muda conta nenhuma (a
  conversão para de comparar quando as siglas são iguais), mas é o número que a PRÓXIMA troca
  leria como verdade.
  ⚠️ **Fator 1 é o padrão da coluna, e o sistema acredita nele.** Medido na base local: os 25
  produtos em KG comprando PCT estão todos com `fator_compra = 1` (são sobras das suítes, mas
  a forma é a mesma que chega do catálogo, onde 1 é o que se grava quando ninguém informou).
  A troca passa a ser aceita dizendo "1 KG = 1 PCT" — que é o que o cadastro afirma. Quem
  quiser o número certo corrige o fator ANTES de trocar; a prévia da tela mostra o resultado
  enquanto se digita, e é ela que denuncia o 1 que ninguém escolheu.

- 🔑 **A tela do produto virou QUATRO ABAS** (16/09/2026, protótipo aprovado pelo dono:
  *"poderia ter algumas abas — as informações principais em uma, fornecedores, estoque; na
  principal podemos agrupar os valores, ter o preço de venda e custo em um bloco, o produto ativo
  poderia ter a flag no bloco de identificação; criar uma nova aba de movimentação"*). Eram **nove
  cartões empilhados** numa página só: quem entrava para corrigir o preço rolava por unidade,
  estoque, fiscal e fornecedores antes de achá-lo.
  🔑 **A régua da divisão é a PERGUNTA que trouxe a pessoa**, não a camada do dado: quem vem
  arrumar o cadastro fica na Principal, quem vem negociar fica em Fornecedores, quem vem conferir
  prateleira fica em Estoque, quem vem investigar um saldo vai à Movimentação.
  ⚠️ **Os painéis usam `hidden`, não montagem condicional.** O formulário é UM e salva de uma vez:
  desmontar o painel faria o que está fora da aba ativa sumir do envio — e o produto perderia
  campos ao salvar, calado.
  ⚠️ **Em produto NOVO só existe a Principal**: fornecedor, prateleira e movimento apontam para um
  produto que ainda não tem id.
  🔑 **Preço e custo no mesmo bloco ("Valores"), porque a pergunta é uma só**: dá margem? O preço
  morava dentro de "Unidade e conversão" e o custo vinha depois do cartão de estoque, com outro no
  meio. ⚠️ E nenhum dos dois tem cartão próprio lá dentro — cartão dentro de cartão faz o olho ler
  dois blocos onde há um.
  🔑 **O interruptor de ATIVO foi para o cabeçalho da Identificação.** Era uma caixinha no pé do
  cartão "Observações", a nove cartões de distância do nome — e desativar é decisão de cadastro, a
  primeira coisa que se procura quando um item sai de linha.
  ⚠️ **EAN, NCM, CEST, marca e pesos saíram do cartão "Estoque"** e viraram "Códigos e medidas":
  eles identificam o produto e não dizem nada sobre prateleira. Os seis interruptores de natureza
  também saíram de lá, pela mesma razão — só um deles fala de estoque.
  🔑 **A aba de MOVIMENTAÇÃO é nova e é SÓ LEITURA.** Para saber por que o saldo de um item está
  negativo era preciso sair do cadastro, abrir Saldos e movimentos e achar o produto de novo pela
  lupa. Estornar e reprocessar continuam lá, que é a tela com a permissão certa
  (`estoque.custo`) e com a prévia antes do botão; o link ao pé leva para lá **já filtrado no
  produto** — Saldos e movimentos passou a aceitar `aba` e `id_produto` pela URL, com o `produto`
  junto porque o `FiltroCadastro` fixa `{id, rotulo}` e só o id deixaria a etiqueta sem nome.
  ⚠️ O razão **só é buscado quando a aba abre**: é a tabela que mais cresce da casa, e carregá-la
  junto com o cadastro faria toda visita ao produto pagar por uma consulta que quase ninguém pediu.

- 🔑 **Trocar de UN para KG declarando a compra na MESMA tela** (15/09/2026, dois relatos do
  dono, pelo produto 218 — *"MANTEIGA SEM SAL - 5KG: quero estoque em KG e compra PCT com
  conversão de 5, mas aparece 'Não dá para converter de UN para KG'"* — e pelo 745, *"UN de
  estoque para KG, compra PCT fator 0,5; preciso disto ajustado para o cliente poder cadastrar
  assim"*). O produto nasceu do catálogo do Omie em **UN** e nunca teve fator nenhum: as duas
  fontes de `_fator` (o cadastro antigo e a embalagem invertida) não tinham o que responder, e
  UN→KG não converte por grandeza. A recusa estava certa na mecânica e errada na vida — a pessoa
  estava **dizendo**, ali, quanto pesa a unidade.
  🔑 **Duas correções, e a ordem entre elas é a regra.** Primeira: `avaliar()` junta o que
  PRECISA converter antes de exigir um fator — sem custo, sem mínimo e sem embalagem não há nada
  a converter, e recusar era pedir um número para não usá-lo (`pode: True, fator: 1`). Segunda:
  quando a unidade antiga é **UN sem fator nenhum no cadastro** e a pessoa declara a unidade de
  compra na mesma gravação, o fator declarado vale — é a **suposição** de que a UN que estava lá
  era a embalagem que ela acabou de descrever.
  ⚠️ **Suposição pede um sim explícito**, pela mesma razão do salto de custo: `custo_referencia`
  não tem tela de edição, e um fator errado apaga um número que não volta. `plano["supondo"]` só
  liga quando há custo a converter — sem ele não há o que perder, e perguntar seria ruído —, e a
  frase diz **o que foi suposto**, não só o resultado: é o que permite responder "não, o pacote
  tem outro tamanho" antes de o custo virar outro número para sempre.
  ⚠️ **E a troca converte `custo_referencia` — mas a próxima importação do Omie o reescrevia.**
  Foi o que fez a MANTEIGA voltar para R$ 315,00/KG dez minutos depois de a conversão acertá-la.
  A correção mora em Custos (`um_omie`, migração 071): quem teve a unidade trocada aqui fica de
  fora da carga de custo até o catálogo ser reimportado.

- 🔑 **O ovo comprado na dúzia, contado por unidade e usado em GRAMAS**
  (12/09/2026, caso da cliente trazido pelo dono: *"ela compra a dúzia de ovos, e entra no
  estoque em unidade. Mas em determinadas receitas ela usa, por exemplo, 50 GR de ovo"*).
  🔑 **O sistema já resolvia, e o lugar é `produto_unidades`**: com `DZ = 12` e `G` valendo
  1/50, a nota entra em dúzia, a contagem pode ser em dúzia ou unidade, e a ficha aceita 50 G
  — medido ponta a ponta: 50 G viram **1 UN** pela conversão `embalagem`, e a produção baixa
  um ovo do razão. Nenhuma regra nova no motor: é o `fator_de_embalagem` de sempre.
  ⚠️ **O que estava errado era o LADO DA PERGUNTA.** A coluna dizia "Quantos UN" e esperava
  `0,02`. Ninguém sabe quantos ovos cabem num grama; a cozinha sabe que **o ovo pesa 50 g**.
  Quem lesse o cabeçalho e digitasse `50` passaria a consumir cinquenta ovos por grama de
  receita, calado — o mesmo fator invertido que custou o custo de um produto em 09/09. Agora
  a linha mostra a relação inteira, `1 UN = [50] G`, e a tela grava o inverso.
  ⚠️ **Vira só quando a unidade da linha é de peso/volume E o estoque é contado em unidades.**
  Estoque em KG com linha em UN já perguntava certo ("1 UN = 0,05 KG"); embalagem contra
  embalagem (CX, FD, DZ) também — "1 CX = 12 UN" é como se fala. A regra olha a grandeza das
  duas siglas, não a sigla.
  ⚠️ **A volta é o detalhe que mais deu trabalho**: `fator` é `numeric(18,6)`, então 1/55
  grava 0,018182 e o inverso disso dá 55,0005 — devolver isso a quem digitou 55 seria mostrar
  um número que ela não escreveu. O laço para na primeira casa que reproduz o fator gravado
  (a mesma regra do relatório exportado), então 50, 55 e 350 ML voltam inteiros.
  ⚠️ **Trocar a unidade da linha ESVAZIA o número** quando o lado da pergunta vira: 12 UN por
  caixa não diz nada sobre o peso de um ovo, e converter seria inventar.
  ⚠️ Consequência para a cliente, que vale dizer a ela: receita em grama consome **fração de
  unidade** (30 g de ovo = 0,6 UN). Está certo para o custo, é estranho para quem abre a
  geladeira, e o inventário acerta na contagem.
  ⚠️ **`produtos.peso_liquido` continua campo MORTO** — o importador do Omie o preenche e
  nenhum cálculo o lê. Foi considerado como ponte automática de peso e recusado por ora:
  ligá-lo mudaria o custo de ficha de 2.183 produtos importados que ninguém revisou, sem
  ninguém ter pedido. Se um dia for ligado, precisa de confirmação por produto — o precedente
  é o `fator_confirmado` dos códigos de fora.

- ⏸️ **A CLARA e a GEMA do mesmo ovo — analisado em 12/09/2026, decisão adiada**
  (pergunta do dono: *"em algumas fichas uso somente a clara, em outras somente a gema, como
  faço os cadastros?"*). Fica registrado porque a próxima pessoa vai fazer as mesmas três
  perguntas.
  🔑 **`fichas_tecnicas` tem UMA saída** (`id_produto` + `rendimento_qtd/um`): não há
  subproduto nem co-produto em lugar nenhum do sistema. E "quebrar o ovo" é, por natureza,
  uma produção com duas saídas — é isso que define as opções.
  ⚠️ **A armadilha é de ESTOQUE, não de custo.** Lançar 3 ovos na ficha do prato com clara e
  outros 3 na do prato com gema baixa **6 ovos** onde se quebraram 3. O custo fica plausível e
  o razão mente; a mentira só aparece na contagem do mês, como "ajuste de inventário".
  🔑 **Se a outra parte vai pro lixo, não precisa de produto novo**: o par
  `qtd_bruta`/`qtd_liquida` do item da ficha já é isso — bruta em ovos inteiros (o que sai do
  estoque), líquida na parte que vai ao prato. O custo fica com o prato que gastou o ovo, e o
  fator de correção aparece na tela.
  🔑 **Se as duas partes são usadas, o que funciona HOJE é uma ficha por parte consumindo a
  FRAÇÃO do ovo** correspondente ao peso aproveitável dela. Medido: entrada de 30 ovos a
  R$ 1,00; ficha da clara rende 300 G consumindo 6,6667 UN, ficha da gema rende 150 G
  consumindo 3,3333 UN. Saldo do ovo 30 → 20 (baixou 10 exatos), clara e gema a
  R$ 0,022222/g, R$ 6,67 + R$ 3,33 = os R$ 10,00 dos dez ovos. Nada inventado, nada perdido.
  Sobra de gema que se joga fora tem caminho próprio: **saída de perda**, que leva o
  desperdício para o CMV como perda em vez de escondê-lo no custo de um prato.
  ⚠️ **Duas fraquezas reais desse arranjo.** (1) Nada obriga a lançar as duas produções
  juntas: quebrou 10 e lançou só a clara, ficam 3,33 ovos no sistema que não existem na
  geladeira. (2) **A ficha mente para quem a lê** — diz "consome 6,6667 ovos" para render
  300 g de clara, quando a cozinha quebra 10. O razão está certo; o documento que a cozinheira
  usa como receita, não. Essa é a pior parte.
  ⏸️ **O que resolveria: ficha de desmembramento com rendimento múltiplo.** Uma ficha declara
  "consome 10 UN de ovo, rende 300 G de clara e 150 G de gema" com o rateio do custo
  declarado; uma produção gera N entradas no razão. Custo: tabela nova (`ficha_rendimentos`),
  `produzir` rateando em `Decimal` (centavos de sobra nas primeiras, como o rateio de
  parcelas), soma dos percentuais fechando 100, cartão na tela da ficha e bateria. **É
  migração nova, logo ponto de não retorno** — validar em base COM dado antes de promover.
  ✅ **DECIDIDO em 13/09/2026: controla-se com produto novo** — o caminho medido acima, sem
  código nenhum. CLARA e GEMA viram produtos, cada um com a ficha que consome a fração do ovo
  correspondente ao peso aproveitável dela. O desmembramento com rendimento múltiplo fica
  **fora do escopo**; se um dia voltar, o desenho está no parágrafo acima.
  ⚠️ **O que isso passa a exigir da casa**: lançar as duas produções juntas e na proporção —
  quebrou 10 ovos e lançou só a clara, ficam 3,33 ovos no sistema que não existem na geladeira.
  Nada no sistema obriga, e é a única fragilidade conhecida do arranjo.

- 🔑 **Cadastro ABSORVIDO numa fusão não volta a ativo por acidente** (13/09/2026, relato do
  dono: *"os produtos que foram vinculados e desativados, acredito que eles não poderiam ser
  ativados novamente, ou pelo menos um aviso"*). Ele foi desativado porque outro assumiu o lugar
  dele: os códigos viraram apelido do sobrevivente, e é lá que nota e PDV continuam caindo.
  Reativado, ele volta às buscas como um segundo cadastro do mesmo produto — alguém o escolhe
  numa ficha, e a história daquele item passa a morar em dois lugares.
  ⚠️ **É 409 com confirmação, não proibição.** Fusão errada acontece e não há desfazer: proibir
  de vez deixaria o cadastro morto para sempre e obrigaria a criar outro — que é o problema que a
  fusão veio resolver. Mesma forma do `confirmar_troca_de_unidade`.
  ⚠️ **Em LOTE é recusa seca**, nomeada na prévia: quem marcou 300 linhas não confere uma a uma,
  e a janela de confirmação não existe ali. Quem tem razão para reativar faz pelo cadastro.
  ⚠️ **A tela avisa ANTES**: `fundido_em` (com nome e código de quem absorveu) passou a vir no
  `GET /produtos/{id}`. Sem isso a tela só descobriria pelo 409, depois de a pessoa tentar.

- ⚠️ **`produto_fornecedor.ultimo_preco` é POR UNIDADE DE ESTOQUE**, não pela embalagem: quem
  grava é o lançamento da nota (o `custo_aquisicao_unitario`, com frete dentro), e
  `custo_do_insumo` lê **sem dividir por fator** — dividir de novo aplicaria a caixa duas vezes
  (12,00 a caixa de 12 virava 0,08 o pacote). O lançamento faz UPSERT: com `UPDATE` só, a
  primeira compra de um insumo não gravava preço nenhum.

- ⚠️ **Salvar o produto pela tela não pode apagar o que a tela não manda**: `_gravar_fornecedores`
  apagava tudo e reinseria, levando junto `ultima_compra` e `ultimo_preco` — e com eles o custo
  de reserva de toda ficha de insumo sem entrada no estoque. Agora só sai da tabela quem saiu
  da lista.

- 🔑 **A conversão do código de fora, dita na tela do produto** (`codigos_externos.fator` +
  `fator_confirmado`, migração 054, cartão **Códigos de fora, e quanto cada um vale**,
  04/09/2026, pedido do dono). **O caso do AÇÚCAR DE CONFEITEIRO**: o fornecedor manda o pacote
  de 1 kg e o de 500 g como produtos DIFERENTES, com códigos diferentes — e aqui os dois são o
  mesmo produto. Feita a fusão, o código do de 500 g vira apelido do sobrevivente e a nota dele
  passava a entrar como **1 kg por unidade**: o estoque dobrava calado, e a diferença só
  apareceria na primeira contagem, como "ajuste de inventário".
  🔑 **Dois obstáculos reais apareceram ao construir, e os dois eram de projeto.**
  ⚠️ **Primeiro: a cascata IGNORA o fator 1 de propósito.** A coluna nasce com 1 e o lançamento
  da nota cria linhas com 1 só para guardar o último preço — aceitá-lo como informação fazia o
  vínculo recém-criado encobrir o `fator_compra` do produto (foi assim que o azeite de 5 L
  entrou certo na primeira nota e virou 1 L na segunda). Mas "por padrão 1" foi o pedido, e 1
  digitado por gente **é uma afirmação**. `fator_confirmado` separa o 1 automático do 1 dito.
  ⚠️ **Segundo, e maior: são DOIS espaços de nome de código**, e `_fator_do_item` só olhava um.
  `OMIE` é o código do produto **no fornecedor**, que vem na linha da nota e só existe quando
  alguém vinculou um item com "aprender"; `OMIE_PRODUTO` é o identificador do produto **no
  Omie**, que é o que a FUSÃO transforma em apelido. Sem o degrau novo, **produto fundido nunca
  poderia ter conversão por embalagem** — por construção, não por esquecimento.
  ⚠️ O degrau novo exige `fator_confirmado`: estes apelidos nascem em massa na fusão, todos com
  fator 1, e aceitá-los sem a marca faria cada fusão encobrir o `fator_compra` do produto — o
  defeito que a regra do "fator 1 não é resposta" existe para impedir.
  ⚠️ **Não recalcula nota já lançada.** O razão é append-only e a entrada antiga ficou com a
  quantidade que se acreditava na época; corrigir o passado é estorno, à mão.
  ⚠️ **`response_model` descarta chave não declarada**: o campo novo saía do SELECT e sumia na
  resposta até ser declarado em `models/produtos.CodigoExterno`. O sintoma foi o teste dizendo
  que a marca não gravava, quando ela gravava e não viajava.
  ⚠️ O `id_produto` entra no WHERE do UPDATE: sem ele, mandar o código de outro produto
  repontaria a conversão para o cadastro errado. E fator zero é recusado (422) — a nota inteira
  entraria como nada, e é erro de digitação plausível.

- 🔑 **O fornecedor virou PESSOA — visualmente** (migração 055, 04/09/2026, pedido do dono).
  "Hoje temos somente o cadastro de fornecedores, podemos tratar ele como pessoa; na base
  podemos manter a mesma estrutura." É o que foi feito: **nenhuma tabela foi renomeada**.
  `fornecedores` continua `fornecedores`, e `notas_entrada`, `produto_fornecedor` e
  `codigos_externos` não mudaram uma linha.
  ⚠️ **A ROTA também continua `/fornecedores`.** Mudá-la espalharia risco por Compras,
  Integrações e exportações para o usuário ver exatamente a mesma tela. O nome que importa é o
  do menu.
  🔑 **`fornecedores.fornecedor` nasce TRUE, e é isso que faz a mudança não mexer em nada.**
  Toda linha da tabela era oferecida no seletor de fornecedor da nota e do produto; com gente
  da casa entrando ali, aquele seletor viraria uma lista de funcionários. Os seletores passaram
  a pedir `?so_fornecedores=true`; a tela de Pessoas não filtra, e é ela que herda a lista
  inteira.
  ⚠️ **No tipo do front o campo é OPCIONAL, e ausente quer dizer SIM** — um cadastro lido de
  resposta antiga não o traz, e tratá-lo como "não é fornecedor" o sumiria dos seletores.

- 🔑 **O vínculo entre o USUÁRIO e a PESSOA** (`usuarios.id_pessoa`). O usuário é a credencial;
  a pessoa é o cadastro. Sem o vínculo, o funcionário que compra com desconto e o usuário que
  abre o sistema são dois registros que ninguém liga.
  🔑 **Duas portas, nunca as duas juntas**: vincular uma que existe ou criar na hora com nome e
  e-mail. Mandar as duas é ambíguo — qual vale? — e a resposta honesta é recusar (400) em vez de
  escolher por quem pediu.
  ⚠️ **A pessoa criada a partir do usuário NÃO nasce fornecedor.** Quem cadastra um usuário está
  cadastrando gente da casa.
  ⚠️ **Uma pessoa, UM usuário** (409): dois logins na mesma pessoa fariam a política de cupom
  dela responder por duas credenciais, e ninguém saberia qual comprou.
  ⚠️ **`id_pessoa: 0` DESVINCULA.** Nulo já quer dizer "não mexi" no PUT — sem um valor para
  "tire o vínculo", só daria para trocar, nunca desfazer.

- 🔑 **A política de cupom da pessoa** (`cupom_base`, `cupom_desconto_pct`, 04/09/2026). A venda
  lançada à mão **sempre puxa o preço de venda**; informando a pessoa, o item passa a valer o
  CUSTO ou o preço com desconto. É o desconto de funcionário e o consumo do proprietário com a
  mesma mecânica — o que muda é a política no cadastro dela. Conferido com preço 100 e custo 40:
  sem pessoa 100, pelo custo 40, com 20% 80, custo com 10% 36.
  ⚠️ **A conta acontece no SERVIDOR.** Se a regra vivesse na tela, uma venda lançada por outro
  caminho sairia com outro número — e o custo congelado no item ficaria errado para sempre.
  ⚠️ **Pelo custo usa `custo_teorico_do_produto`**, a mesma cascata da ficha e do CMV. Uma
  segunda conta faria a venda ao funcionário discordar do custo que o sistema atribui ao prato.
  ⚠️ **Item sem produto ou sem custo conhecido fica como está.** Zerá-lo faria a venda sair de
  graça, e o CMV contaria receita zero contra custo real.
  ⚠️ **Política que não muda nada devolve NADA** (base VENDA sem desconto): devolvê-la faria
  toda venda anunciar um ajuste que não houve.
  ⚠️ **Só a venda MANUAL usa isto.** O cupom que vem do PDV traz os valores cobrados de verdade,
  e reescrevê-los inventaria receita.
  ⚠️ E a venda para a pessoa **baixa estoque e entra no CMV** como qualquer venda — com margem
  menor, ou negativa se o desconto for sobre o custo. A tela diz isso antes de lançar.
  🔑 **Dois erros que só apareceram testando contra o SERVIDOR**, e ambos teriam ido para
  produção: o `@router.post` grudou na função errada (as auxiliares foram inseridas entre o
  decorador e o `importar`, e o FastAPI passou a expor `_politica_da_pessoa` como endpoint,
  pedindo um cursor por query string — quebraria TODA importação de venda); e `Decimal` não
  estava importado no arquivo, então a venda sem política passava e as com política davam 500
  com corpo vazio. Exercitar os QUATRO casos é o que os separou.

- 🔑 **Open Food Facts completa o cadastro pelo código de barras** (08/09/2026, pedido do dono;
  `services/openfoodfacts.py`, `GET /produtos/{id}/openfoodfacts`, botão na tela do produto).
  Medido na base real ANTES de escrever a integração, com `api/sonda_openfoodfacts.py`:
  **1.162 dos 3.071 produtos têm código de barras, e o OFF conhece ~30% deles** — duas amostras
  independentes de 60 deram 17 e 18 acertos. São ~350 fichas hoje pela metade.
  🔑 **Ele SUGERE, nunca escreve** — quem aplica é a pessoa, campo a campo. Mesma regra do
  "Vincular" ao lado, e pela mesma razão: não existe detector honesto.
  ⚠️ **A razão de não aplicar sozinho tem nome, e apareceu sozinha na amostra:** o produto
  `CAIXA 30X30X14 1KG BR`, de código `0000000027083`, casa no OFF com *"Made Without Wheat
  Blueberry Muffins"*, da Marks & Spencer. O código é interno, preenchido com zeros, e por
  acaso ocupa um número real de lá. Uma caixa de papelão viraria muffin de mirtilo, calada.
  ⚠️ **`codigo_utilizavel` recusa ANTES da chamada** e diz por quê: prefixo `2` (faixa de uso
  interno da loja / peso variável), zeros à esquerda, comprimento fora de 8/12/13/14, e dígito
  verificador que não confere. Na base há **21 códigos assim** (5 com zeros, 16 na faixa 2).
  "Não achamos" e "isto não é um código global" são coisas diferentes — a segunda é sobre o
  cadastro daqui, e a frase precisa dizer qual das duas é.
  ⚠️ **Quantidade e categoria do OFF NÃO viram campo, de propósito.** A quantidade é texto
  livre e vem errada: `AGUA MIN CRYSTAL 1 5L` voltou como `1`, não 1,5 L — e fator de conversão
  errado contamina o custo de tudo que usa o insumo. A categoria é a taxonomia deles
  (`en:whole-pasteurised-milks`), que não é a tabela desta casa. Ficam como ajuda visual.
  ⚠️ **O nome sugerido é MAIÚSCULO**: os 3.071 produtos da base estão assim, e o OFF devolve
  "Leite UHT Integral". Uma linha em caixa mista salta na lista antes de qualquer outra coisa.
  ⚠️ **O endereço é `world.openfoodfacts.org/api/v2/product/<ean>.json`** — sem o `world` e o
  `api/v2` a chamada não existe. Foi o primeiro tropeço.
  ⚠️ **O teto real de chamadas é MUITO menor que os 100/min documentados.** Com 0,7 s entre
  pedidos o OFF devolveu **429 em metade** de uma amostra de 60 — e a primeira versão da sonda
  contou cada 429 como erro de rede, produzindo uma taxa de acerto de **8% que não media nada**.
  429 não é falha, é "pergunte mais devagar". Com 1,6 s e recuo honrando `Retry-After`: zero
  erros. Uma varredura dos 1.162 levaria ~31 min — é trabalho de fila, nunca de tela.
  ⚠️ **Falha do OFF nunca derruba a tela do produto**: o cadastro funciona sem a consulta.
  ⚠️ `smoke_openfoodfacts.py` **não depende da internet** — todas as checagens param antes da
  chamada externa. Suíte que precisa de serviço de fora falha quando ele cai e ensina a ignorar
  o vermelho.

- 🔑 **Colher o código de barras que a NOTA já trouxe** (08/09/2026, pedido do dono;
  `services/ean_das_notas.py`, `GET/POST /produtos/ean-das-notas`, tela
  `/produtos/ean-das-notas`). Medido na base real: **2.019 dos 3.183 produtos não têm código
  de barras nenhum** — e nenhuma API de GTIN ajuda quem não tem o número. O XML da NF-e traz
  `cEAN`, `nfe_xml` já o guardava em `nota_itens.codigo_barras`, e ele ficava parado ali.
  🔑 **É fonte melhor que qualquer base pública**: o fornecedor declara o GTIN do que ELE
  mandou, num documento fiscal, e cobre exatamente o que a casa compra — inclusive o item de
  food service que o Open Food Facts nunca vai ter.
  ⚠️ **Ainda assim SUGERE, e não aplica sozinho**, por três armadilhas que a prévia mostra:
  1. **O EAN pode ser o da CAIXA.** `cEAN` é o GTIN da unidade COMERCIAL: se a nota vende
     caixa com 12, o código é o da caixa, e gravá-lo rotula errado o que se conta na
     prateleira. A prévia mostra a unidade da nota ao lado da do estoque e marca a divergência
     — e o aviso vem ANTES da tabela, porque depois dela ninguém leria.
  2. **O de-para item→produto pode estar errado**, e leva o EAN do produto do vizinho.
  3. **`codigo_barras` é ÚNICO** (`ux_produto_barras`): dois produtos com o mesmo EAN é o
     sintoma de (2), e o banco recusaria o segundo no meio do lote. Vira conflito na prévia.
  ⚠️ **A régua do dígito verificador é obrigatória, mas a da faixa 2 NÃO se aplica aqui** —
  diferente do Open Food Facts. Lá o código precisa identificar o produto no mundo; aqui basta
  ser um GTIN bem formado que o fornecedor declarou. São perguntas diferentes.
  ⚠️ **A nota mais RECENTE ganha** quando o produto aparece em várias: embalagem muda.
  ⚠️ **`colher` recalcula a prévia em vez de confiar no que a tela mandou.** A tela manda só
  ids; o CÓDIGO vem do servidor. Aceitar o par (produto, código) do cliente deixaria qualquer
  chamador plantar um código em qualquer produto — e sendo único, o plantado bloquearia para
  sempre o produto legítimo daquele número.
  ⚠️ **Os conflitos ficam à vista, não escondidos**: quem vê "80 sem código" e uma lista de 60
  quer saber dos outros 20, e cada motivo aponta um problema real do cadastro.
  ⚠️ **A seleção nasce VAZIA.** Marcar tudo por padrão faria um clique gravar centenas de
  códigos que ninguém olhou.
  ⚠️ **Os EANs da suíte nascem da marca da rodada, com dígito calculado.** A primeira versão
  usou códigos reais (`7891000315507`) que já eram de produtos do catálogo: o cenário não
  subia e três checagens caíam acusando um código intacto — e uma rodada que quebrasse no meio
  deixava produtos donos daqueles números, envenenando a seguinte.
- 🔑 **Pessoas: o filtro por tipo e o relatório** (1.1.114, pedido do dono). A tela passa
  `so_fornecedores` (que os seletores de compra já usavam) pelo seletor "Tipo", na URL (`?tipo=`).
  O botão **Baixar** abre o relatório `pessoas` com os filtros da tela já escolhidos.
- 🔑 **O cadastro de produtos inteiro na planilha** (1.1.114, pedido do dono: *"listar todos os campos
  do cadastro, principalmente na planilha"*). Ver `_transversais/exportacao-e-relatorios.md`.
- 🔑 **Reestruturação dos tipos e reclassificação por planilha** (1.1.131, migração 131, pedido do dono
  23/10/2026, com o documento da casa "BOTANE_TABELAS_TIPO_CATEGORIA_SETOR": *"Tipo, Categoria e
  Setor são campos independentes"*).
  - Tipos: `MATERIAL_LIMPEZA` → **`MATERIAL_OPERACIONAL`** (o consumível da rotina: limpeza,
    descartável, escritório, a copa). RENOMEADO no lugar — produtos, categorias, `cmv_grupo_tipos`
    e `inventarios.filtro_tipos` —, então todo mês já apurado continua idêntico. Novos **`PATRIMONIO`**
    e **`SERVICO`**, num grupo "Patrimônio e serviços" FORA do CMV real (guarda da 037: não ressuscita).
    `TIPOS_SEM_ESTOQUE = ("SERVICO",)`: serviço sai sempre com `controla_estoque = false` (criar,
    editar, reclassificar; a tela trava a caixa). Reclassificar para serviço quem tem saldo é recusado.
  - ⚠️ **As listas de tipo agora são UMA**: `TIPOS_CATEGORIA = TIPOS` (api e web), e o conector usa
    `list(TIPOS)` — eram seis enums copiados à mão em `mcp_ferramentas.py`.
  - **`categorias.tipo` é opcional** (NULL = qualquer tipo). Ele nunca filtrou nada.
  - **`POST /produtos/reclassificar`** (multipart CSV, `simular=true` padrão) + tela
    `/produtos/reclassificar` (botão na lista de Produtos). Lê a PRÓPRIA planilha exportada do
    cadastro (`/exportar/produtos.csv`): procura o cabeçalho (o arquivo abre com título e carimbo),
    `;` ou `,`, UTF-8 ou cp1252. Colunas: Código (obrigatória), Tipo, Categoria, Setor, Local padrão.
    Pelo NOME sem caixa nem acento; tipo pelo código ou rótulo ("Material operacional", "Utensílios").
    ⚠️ Célula vazia OU igual ao atual = não mexe nem valida — senão a linha não mexida de quem está
    numa categoria desativada seria recusada. Recusas por linha nomeadas (nome inexistente/inativo/
    ambíguo, código desconhecido, produto repetido, produção própria fora de produzido/kit, fusão);
    as outras seguem. Auditoria `reclassificar` por produto, com o antes.
  - ⚠️ No PDV, **categoria = grupo do cardápio e setor = impressora/KDS** (só pelo envio, desligado
    nesta casa em 23/10/2026 — o dono confirmou que não usa nem um nem outro). O documento supunha que
    o setor integrado servia à baixa das vendas: não serve.
  - Cobertura: `smoke_reclassificacao.py` e o roteiro `verificar-reclassificar.mjs`.

- 🔑 **Descrições de tipo, categoria e setor** (1.1.134, migração 133, pedido do dono 25/10/2026):
  *"nos combobox de tipo, setor e categoria, ao passar o mouse … mostra o uso operacional …
  exemplo/abrangência … uso previsto"*. São as três colunas do documento da casa, carregadas pela
  migração (só onde está em branco — rodar de novo não desfaz edição).
  - `categorias.descricao` e `setores.descricao` (PUT/POST normais; em branco vira NULL, máx. 500).
  - Tipo é fixo do sistema, a explicação é da casa: tabela `tipos_produto_descricao` (tipo PK) e
    `GET/PUT /tipos-produto[/{tipo}]` (leitura autenticada, escrita `cadastros.produtos`, audita
    `tipo_produto`). Tipo sem linha volta nulo e a tela cai em `TIPOS_PRODUTO[].ajuda`
    (`explicacaoDoTipo`, `web/lib/cadastros.ts`).
  - Cadastro do produto: `title` no seletor (o escolhido) e em cada `<option>` (a lista aberta) —
    `#produto-tipo`, `#produto-categoria`, `#produto-setor`. A dica do tipo é carregada fora do
    `Promise.all`: falhar não derruba o cadastro.
  - Tabelas de apoio ▸ botão **Descrições** (`cadastros/descricoes.tsx`): janela com três listas,
    só ativos, grava só o que mudou; cada lista respeita a própria permissão.
  - Conector: `criar/atualizar_categoria` e `criar/atualizar_setor` aceitam `descricao`.
  - Cobertura: `smoke_descricoes.py` e `verificar.mjs` (dica do tipo; janela sem salvar).

- 🔑 **A ficha técnica no cadastro do produzido** (1.1.135, pedido do dono 26/10/2026):
  *"quando ele é produzido, … informação que está faltando o cadastro de ficha, ou se a ficha não
  está homologada ou homologada, e ter acesso à ficha direto do produto"*. Veio da conferência do
  local PRODUÇÃO: 26 bebidas negativas porque a venda baixou o produto sem produzir — a produção na
  hora (`producao_agenda.producao_da_venda`) e a manual (`estoque.produzir`) só usam ficha HOMOLOGADA.
  - `produtos/[id]/ficha.tsx`, no cartão Natureza, com produção própria ligada e produto salvo;
    `GET /fichas?id_produto=` (já existia, `fichas.visualizar`/`fichas.editar`). Sem API nova.
  - Três estados (`#ficha-do-produto[data-situacao]`): `sem_ficha` (alerta + `#criar-ficha` →
    `/fichas/nova?produto=ID`, só com `fichas.editar`), `rascunho` (alerta: rascunho NÃO vale) e
    `homologada` (verde + `#abrir-ficha`; rascunho mais novo aparece junto, `#abrir-rascunho`).
    O texto da falta muda com o modo: NA_HORA diz que a venda não consome os insumos.
  - O botão **Reclassificar por planilha** saiu da lista de produtos (a tela continua em
    `/produtos/reclassificar`, sem link). `verificar-reclassificar.mjs` confere a ausência.
  - Cobertura: `verificar.mjs` (produto e ficha próprios: sem ficha → rascunho → homologada).

## Cadastro de produto no estilo do protótipo (05/11/2026, 1.3.0)

🔑 Pedido do dono: *"gostei como no protótipo ficou o cadastro de produtos… com o resumo, o estilo
do botão de situação, colocar como visível se ele está no PDV, mas caso não utilize o envio das
informações não deixa alterar"*.
- **Selo de situação** (`#situacao-produto`) ao lado do código: Ativo / Inativo / Rascunho, com
  texto (a cor não vai sozinha). A linha diz código · tipo · categoria.
- **Interruptor** = `input.interruptor` em `globals.css`: a CAIXA NATIVA redesenhada
  (`appearance: none`, `role="switch"`), não um botão — `checked`/`disabled`, teclado e os testes que
  leem `.checked` continuam valendo. Trilha desligada `#808a83` (≥ 3:1, a régua da borda do campo);
  o alvo de 44px é do rótulo `.linha-interruptor`. Usado no Ativo e nos itens de Natureza.
- 🔑 **"Vende no PDV" SEMPRE à vista** (antes sumia com o envio desligado). Envio DESLIGADO: a
  caixa é `#vende-no-pdv`, travada, e mostra o FATO `vaiAoPdv` (marcado OU com código do PDV —
  ver "Vai ao PDV NÃO é integrado_pdv" acima). Envio LIGADO: `#integrado_pdv`, editável como antes.
  ⚠️ O id muda de propósito: `#integrado_pdv` existe só quando dá para editar.
- **Resumo** (`resumo.tsx`, `#resumo-produto`) à direita da aba **Principal só** (as outras têm
  tabela larga). Margem BRUTA (preço − custo) ÷ preço, antes de impostos — a de verdade é a da
  Precificação. Preço vem do formulário (mexe enquanto se digita); custo de `/produtos/{id}/custo`
  (só com `estoque.saldos`; sem apurado, o da ficha por porção) e saldo de `/produtos/{id}/locais`,
  refeitos a cada salvar. Aviso de saldo abaixo do mínimo. No celular vem antes dos campos.
- Cobertura: `verificar-cadastro-produto.mjs` (12); o bloco do PDV em `verificar.mjs` passou a
  exigir a caixa travada com o envio desligado.

- 🔑 **Taxa de entrega (198, 07/12/2026)**: serviço com `produtos.taxa_entrega` ganha a aba Entrega (cidades e bairros
  por loja). A regra e as cidades/bairros oficiais (197) estão em [`catalogos.md`](catalogos.md), seção "Taxa de entrega
  por cidade e bairro".

## Local de estoque nasce na loja do SELETOR (14/12/2026, 1.3.123)
- 🔴 `POST /locais` sem `id_unidade` caía na MATRIZ (`WHERE matriz LIMIT 1`); com a Raiz no alto, tela e conector
  criaram 9 locais na Itoupavazinha (ids 24–32 no ar, desativados como "X ERRO n - NAO USAR"; nomes originais
  perdidos — a casa recadastra na Raiz). Agora `unidade_atual(cur, ctx)`; loja no corpo só se `ve_unidade`.
  Checagem em `smoke_duas_lojas` ("local criado com a filial no seletor nasce NA FILIAL").

## Categorias do PDV (migração 224, 15/12/2026, 1.3.138)

🔑 Pedido do dono: *"criar o campo no produto Categoria do PDV, onde é diferente da categoria no botane. E nas tabelas
de apoio, criar o cadastro de categorias do pdv, que neste momento serão puxadas do pdv e vinculadas neste novo
campo"* — pensando num envio futuro de cadastro ao PDV.
- `pdv_categorias` (codigo = código do GRUPO no PDV, único; nome; ativo; puxada_em) e `produtos.id_pdv_categoria`.
  Não confundir com `categorias` (a árvore daqui, CMV/ABC) nem com `categorias.integrado_pdv`.
- Menu **PDV ▸ Categorias** (`pdv/categorias-pdv.tsx`; nasceu em Tabelas de apoio e foi para o menu PDV na 1.3.139, antes de ir ao ar): só leitura + **Puxar do PDV**
  (`POST /pdv/categorias/puxar`, chave `cadastros.categorias` ou `integracao.pdv`). Puxar = `grupoprodutos/get`
  (cria/atualiza nome e ativo; o que sumiu fica INATIVO, não apaga) + `produtos/get` (`codGrupo`) → produto pelo
  código do PDV (`vinculo.de_para`, coluna e apelidos). Produto sem código do PDV não muda. Puxar SOBRESCREVE a
  escolha manual (o PDV manda). ⚠️ Recusa (409) loja sem PDV ou em modo simulado — os grupos de demonstração viraram
  cadastro real se não.
- No produto: campo "Categoria do PDV" (opcional, some se não houver nenhuma puxada).
- ⚠️ **Ainda NÃO ligado**: (a) a sincronização automática não preenche o campo dos produtos novos — só o botão;
  (b) o envio ao PDV (`services/pdv/envio.py`) continua mandando a CATEGORIA DAQUI como grupo; quando o envio for
  usado, trocar para `id_pdv_categoria`. Assume uma conta só do PDV para as lojas (grupo é da conta, não da filial).
- `smoke_categorias_pdv` 14/14 (simulado, transação desfeita).
- 🔑 **Perfil tributário** no produto (226, 15/12/2026): `produtos.id_perfil_tributario`, montado do PDV. Regra em `vendas.md` ("Perfil tributário").


## NCM e CEST com descrição (migração 229, 15/12/2026)
Pedido do dono: a descrição do NCM e do CEST como no PDV. A API do PDV não tem as tabelas — vêm das oficiais:
NCM da Receita/Siscomex (10.516 códigos de 8 dígitos, descrição com os 2 níveis de cima) e CEST do Convênio ICMS 142/18
(1.044 vigentes), em `api/dados/fiscal/tabelas_fiscais.json.gz` (300 KB). `services/tabelas_fiscais.garantir` carrega
na primeira consulta e de novo quando a versão do arquivo muda — não é migração (dado, não schema). Para atualizar:
baixar as fontes e regerar (`.analise/ler_ncm.py`, `ler_cest.py`).
- ⚠️ Busca sem acento por `translate`, não `unaccent` (extensão depende do banco do ar — ver 169).
- O CEST do Convênio vem com NCM ou POSIÇÃO ("2103", "3815.12.10 3815.12.90"): combina pelo começo do código.
- Rotas `GET /fiscal/ncm?busca=` e `GET /fiscal/conferir?ncm=&cest=`. No produto, `ncm-cest.tsx`: descrição, avisos
  (não existe / CEST de outro NCM), Buscar por palavra e os CESTs do NCM a um toque.
- Preencher pelo PDV (menu PDV ▸ Preparo do envio): só o VAZIO; o diferente fica listado. Fecha a pendência de envio
  que a própria cópia abriu (o valor veio de lá), mas não a que já existia.

## Produto inativo na busca, com "deseja ativar?" (17/12/2026, 1.4.13, pedido do dono)
- 🔑 `fonteProdutos(filtro, { comInativos: true })` lista também os inativos (`incluir_inativos=true`; a API já
  ordena os ativos primeiro) e marca INATIVO/RASCUNHO no detalhe. A fonte ganha `reativavel`.
- 🔑 `BuscaCadastro` intercepta a escolha de inativo numa fonte `reativavel` e abre `PerguntaInativo`:
  "Ativar e usar" chama `POST /produtos/{id}/reativar` (`cadastros.produtos`) e só então entrega o item;
  "Não ativar" volta ao campo. Escolha de vários: os ativos seguem, a pergunta vale para os inativos juntos.
  Sem a permissão, o aviso só manda pedir a quem cuida do cadastro.
- ⚠️ Fundido (`fundido_em`) NÃO se reativa pela busca: 409 nomeando o cadastro que ficou. O caminho com
  confirmação continua sendo o cadastro (`confirmar_reativacao`).
- Ligado em: ordem de compra (um item, por lista, corrigir), Tarefas ▸ Pedir e Transferir, solicitação (nova e
  incluir), transferência em lote, incluir na remessa, nota (vincular), nota manual e `VincularCadastro` (apontar
  produto na remessa/ordem/receber, inventário sem cadastro). Rascunho já aparecia (é ativo); só ganhou a marca.
- Help: regra `#produto-inativo-na-busca` na seção 24, ponteiros na 25 e na conciliação de notas, novidades 17/12.
