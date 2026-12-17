# Padrões de UI

> Extraído do CLAUDE.md original (seções "O que já existe" e "Armadilhas já pagas").
> Consultar antes de mexer nesta área do sistema.

## Layout novo (1.3.0, 05/11/2026) — fase 1: a base visual

🔑 **Pedido do dono:** *"gostaria de ter um layout único e mais moderno e suave"*, depois de um
protótipo navegável (artifact `https://claude.ai/artifact/Jvq2Pku1vEjUVy8DQxeQyh`, arquivos em
`apresentacao/novo-layout/`) → *"ficou muito bom, pode implementar igual ao protótipo"*.
- **Fase 1 (feita): a base**, que muda todas as telas de uma vez, sem mexer nas telas:
  - tokens em `globals.css`: papel `#f4f5f2` (era o verde `#dee6d3`), cartão `#ffffff`,
    `superficie2 #f1f3ef`, `linha #e3e6e0`, `linha2 #808a83`, e o token novo `--color-lateral #fafbf9`
    (fundo do menu e do cabeçalho de tabela);
  - **uma família só, Plus Jakarta Sans** (`--font-display`, `--font-leitura` e `--font-corpo`).
    Saíram Bricolage, Inter e Newsreader. A IBM Plex Mono continua carregada para código, mas
    `.mono` agora é a Jakarta com `tabular-nums`. ⚠️ A Newsreader do Cardápio Vivo passou a ter
    `url` própria em `FONTES` (antes vinha da folha do sistema);
  - `.rotulo` e `<th>`: sem-serifa em negrito (o rótulo segue em maiúsculas de 11px, o `<th>` em
    caixa normal de 12px); cartão com raio de 16 e sombra de um fio; foco do campo como halo;
    secundário branco que escurece no hover; terciário cinza;
  - menu: a pílula clara com negrito marca o item (a barra à esquerda saiu); seta do grupo na ponta;
  - barra do topo com 64px e a **busca no topo** (`.busca-topo`, `id="menu-busca"`); a da lateral
    ficou só para a gaveta do celular (`lg:hidden`). ⚠️ Mudou a altura: `top-16`/`calc(100vh-4rem)`
    no menu e `ALTURA_DA_BARRA = 80` em `paginacao.tsx`;
  - conteúdo até 1360px (era 1180);
  - login em duas metades (o painel verde só a partir de `lg`).
- ⚠️ **O que é norma NÃO seguiu o protótipo**: lá a borda do campo dava 1,2:1 e o botão 40px. Aqui
  a borda segue ≥ 3,0 (WCAG 1.4.11, a bateria confere), o botão 44px e o campo 16px (zoom do iPhone).
- **Fase 2 (feita em Produtos): o grid configurável** — `components/grade-configuravel.tsx`:
  `useGrade(nome, COLUNAS)` + `<VisoesDaGrade>`, `<DensidadeGrade>`, `<BotaoColunas>` e
  `<CabecalhoOrdenavel>`. Preferência POR USUÁRIO no servidor: tabela `preferencias_usuario`
  (migração 148), `GET/PUT/DELETE /preferencias/{chave}` (`routers/preferencias.py`, só
  autenticação — cada um só a sua, como `/auth/me`; chave validada, teto de 32 KB), `lib/preferencias.ts`.
  - A visão guarda a URL SEM `p`/`pp` + colunas + densidade; "Padrão" limpa filtros e colunas.
  - Coluna `fixa` (o nome) não esconde nem sai do lugar; coluna nova no código entra sozinha na
    posição padrão (`mesclarOrdem`).
  - **Ordenar é do servidor** (a lista é paginada): `/produtos?ordem=&direcao=`, com as chaves numa
    lista fechada (`ORDENS` em `routers/produtos.py`); chave desconhecida cai na ordem de sempre.
  - ⚠️ "Coluna vazia some" (regra de 14/09) agora só vale enquanto a pessoa NÃO personalizou
    (`g.personalizado`): escolheu Setor, o Setor aparece mesmo vazio.
  - ⚠️ `direcao=asc` é o padrão e por isso NÃO vai para a URL (a bateria quase reprovou por isso).
  - Cobertura: `smoke_preferencias.py` (15) e `verificar-grade-produtos.mjs` (18, na bateria).
  - Também em **Fichas** (colunas de custo só para `fichas.custos`, via `useMemo`), **Patrimônio** e
    **Portal de Clientes ▸ Clientes** — sem ordenar (o servidor delas não tem `ORDENS` ainda).
  - ⏳ Faltam as listas em `<li>` com grade fixa (Notas, Vendas): pedem reescrita para tabela.
- **Mais perto do protótipo (05/11/2026, pedido do dono: *"algumas coisas ainda não estão iguais
  ao protótipo… os dashboards, o menu, entre outros"*):**
  - **Início**: saudação com as ações à direita (Painel de vendas, Nova análise); a faixa do dia
    virou CARTÕES de indicador (mesmas classes `.faixa-hoje`/`a.faixa-numero` e o mesmo
    `section[aria-label="hoje"]`, que a bateria procura); "Faturamento por dia" (7/14/30 dias, do
    `/vendas/painel`, terminando no dia da faixa) ao lado de "Precisa de atenção" (agora em blocos com
    o número num selo colorido); Atalhos (por permissão) ao lado de "Mais vendidos no dia"
    (`_inicio/vendas-dias.tsx`). Período, listas do dia, custo por setor e a casa continuam abaixo.
  - **Menu**: títulos de seção OPERAÇÃO / GESTÃO / ANÁLISE / SISTEMA (`SECAO_DO_GRUPO` em
    `lib/menu.ts`). ⚠️ A ORDEM dos grupos ficou a do dono de 28/09 (a bateria confere): as seções
    só dão título a trechos seguidos. O grupo Análise vai solto (`GRUPOS_SOLTOS`). Filhos com texto
    menor e ícone pequeno — ⚠️ o ícone FICA (a bateria exige ícone em toda linha do menu).
  - **☰ recolhe a lateral em ícones** no computador (`menu-recolhido`, 76 px, guardado em
    `botane.menu.recolhido`); clicar num grupo recolhido expande e abre o grupo. No celular o mesmo
    botão abre a gaveta (o `aria-label="Abrir menu"` é o que a bateria usa).
  - Barra do topo com Ajuda e Alertas em ícones e o papel embaixo do nome.
  - O rótulo acima do título de toda tela virou caminho ("Cadastros ›") por CSS
    (`header p.rotulo:has(+ h1)`), sem mexer tela a tela.
- **Fase 3 (feita): a tela única de Relatórios** (`relatorios/`): catálogo do servidor por área
  (`GRUPOS` em `exportacao_catalogo.py`; relatório sem área cai em "Outros" e a `smoke_bi` reprova),
  os campos de filtro são os MESMOS da janela de imprimir (`CamposDoRelatorio`, extraído de
  `components/exportar.tsx`), prévia em folha por `GET /exportar/{rel}/dados` (o mesmo `montar` do
  arquivo, 200 linhas + total; valores já formatados como no PDF). ⚠️ A prévia só roda no clique.
- **Fase 4 (feita): o Estúdio BI** (`bi/`, `routers/bi.py`, `services/bi.py`, migração 149).
  - 🔑 **Lista branca**: `FONTES` (tabela, campos com a expressão SQL, colunas de ligação, coluna de
    loja e de data, filtro de linha válida) e `RELACOES` (muitos → um). A tela manda NOMES; nome fora
    da lista = 422. Ligação manual só entre colunas de `chaves`.
  - **Segurança**: transação `READ ONLY` (com `rollback` antes, para ser a primeira instrução),
    `statement_timeout` de 8 s, `LIMIT 500`, e TODA fonte com loja recortada pela loja atual.
  - **Grão**: medida `soma=True` numa fonte que tem outra "muitos" ligada a ela é recusada com a
    explicação (somar o cupom com os itens junto repete o cupom). Contagem distinta vale.
  - "Manter todos" (LEFT) leva o recorte da fonte nova para o ON — no WHERE viraria INNER.
  - Itens da venda / da nota exigem Vendas / Notas (`exige`): a tela marca junto.
  - Relatório salvo guarda ESCOLHAS (jsonb), nunca SQL; salvar valida montando. Quem vê: EU, TODOS
    (`relatorios.personalizados`) ou PAPEIS; quem tem `bi.estudio` vê e edita todos. ⚠️ Rodar um
    publicado NÃO exige a permissão das fontes — publicar é a decisão do administrador. Quem não vê
    recebe 404.
  - Imprimir/Gerar planilha do personalizado reaproveitam `_render` de `routers/exportacoes.py`.
  - Cobertura: `smoke_bi.py` (40) e `verificar-bi-relatorios.mjs` (18, na bateria).

## O que já existe

- 🔑 **Plural da casa: `plural(n, "item", "itens")` e `concorda(n, um, varios)`** em
  `lib/numeros.ts` (1.1.152, auditoria de 29/10/2026). `plural` já escreve o número com milhar
  ("3.798 ativos"); `concorda` só devolve a palavra. Substituem "item(ns)", "cupom(ns)",
  "porção(ões)". Trocados em Início, Produtos, Fichas, Vendas, Lançar venda, Contas a receber,
  Notas de entrada, Painel de vendas, Catálogos e Papéis; o resto troca ao editar a tela.
  ⚠️ Só para CONTAGEM: quantidade fracionária usa `concorda(Number(q) === 1 …)` ao lado do `qtd`.
  ⚠️ Bateria que procurava "nota(s)" ou "produto(s) marcado" foi ajustada; teste novo não
  procura texto com "(s)".
- 🔑 **Paginação: o `rotulo` vai no PLURAL** ("notas", "produtos"). Ela só aparece com mais de
  uma página, então o total nunca é 1.
- 🔑 **Eixo dos gráficos de barra: `marcasDoEixo` e `eixoReais`** em
  `vendas/painel/graficos.tsx` (1.1.152). Marcas redondas (passo 1, 2 ou 5 × 10ⁿ) e "R$" na
  frente. ⚠️ Antes cada tela tinha a sua cópia do `eixoReais` (painel, perdas, motivos) e o eixo
  dividia o máximo × 1,1 em quatro — 0, 2, 5, 7, 10.
- ⚠️ **Lista que vem inteira do servidor e pode crescer leva `fatiar` + `Paginacao`** (Catálogos,
  1.1.152: 450 na base de teste, 40 mil px). Lista lateral de escolha (Papéis) rola dentro do
  cartão com `max-h-[60vh] overflow-y-auto`.
- ⚠️ **Grade de cartões de alturas diferentes leva `items-start`** (Início, listas do dia): com o
  `stretch` padrão, o cartão vazio ganhava um vão branco até a altura do maior.

- 🔑 **Menu "Mais" para o que é de vez em quando** (`components/menu-mais.tsx`, 1.1.151,
  auditoria de 29/10/2026). Topo de tela = um principal, dois ou três secundários, os botões
  condicionais (pendências) à vista, e o resto no `<MenuMais>`; os itens são os MESMOS botões da
  casa (`.btn`, `BotaoExportar`, `Link`), achatados pelo CSS `.menu-mais`. Usado em Notas de
  entrada, Vendas ▸ Documentos e Patrimônio.
  ⚠️ **Fechado é `invisible`, não desmontado**: o item abre janela (Imprimir) cujo estado vive
  nele; desmontar fecharia a janela no mesmo clique. Por isso o `Modal` leva `visible`.
  ⚠️ **O `z-index` do menu só vale ABERTO** (`.menu-mais:not(.invisible)`): com ele sempre, o
  menu era contexto de empilhamento e a janela do item ficava ATRÁS da barra do topo.
  ⚠️ No teste, `main button[aria-haspopup="menu"]`: o menu do usuário no topo também é popup.
  Cobertura: `scripts/verificar-auditoria-medias.mjs`.
- 🔑 **Lista em colunas no computador, linha no celular** (Notas de entrada e Documentos, 1.1.151):
  o `li` é `flex` e vira `sm:grid` com colunas FIXAS numa constante (`COLUNAS_NOTA`,
  `COLUNAS_DOC`), mais um `li` de cabeçalho `rotulo hidden sm:grid`. ⚠️ Coluna `auto` não serve:
  cada `li` é uma grade própria, e com `auto` as colunas desalinhavam de linha para linha.
- 🔑 **`.seta-data`**: as setas ‹ › de trocar dia/recorte têm 40×40 de toque (eram ~20 px).
- ⚠️ **`.campo` ganha de `w-[...]`** (largura 100% fora da camada de utilitários): para dar
  largura a um campo use `max-w-[...]` com `min-w-[...]`. E um grupo de datas lado a lado num
  `flex-wrap` encolhe ao mínimo e empilha: o grupo leva `sm:flex-nowrap`.

- 🔑 **Item de grade leva `min-w-0`, sempre** (29/10/2026, auditoria das telas no celular).
  Grade (`grid`) e flex começam com `min-width: auto`: o filho não encolhe abaixo do próprio
  conteúdo. Com uma linha `truncate`, uma tabela dentro de `overflow-x-auto` ou barras
  `whitespace-nowrap`, esse conteúdo é LARGO — e a coluna inteira estica além da tela. Foi a
  causa de seis telas que rolavam para o lado no celular (Início 439 px, Produtos 420, Estoque ›
  Painel 411, Notas 427, Documentos 398, Cardápio Vivo › Atenção 441, numa tela de 390).
  - Grade de cartões: `[&>*]:min-w-0` na grade, ou `min-w-0` em cada item.
  - Linha de botões ou filtros que pode não caber: `flex-wrap`.
  - ⚠️ **Medir abrindo a página JÁ no tamanho de celular.** Trocar de 1440 para 390 com a
    página aberta, como fazia a primeira passada, esconde o defeito. A sonda é
    `web/scripts/_sonda-largura.mjs /rota …` (lista quem passa da borda, o mais interno
    primeiro); as fotos, `web/scripts/_foto-cel.mjs pasta /rota …`. Com o Git Bash, rodar com
    `MSYS_NO_PATHCONV=1`, senão "/rota" vira caminho de pasta.

- 🔑 **Tabela de DIGITAR empilha no celular: `.tabela-empilha`** (29/10/2026, auditoria).
  Vendas › Lançar tinha produto, quantidade, valor e total lado a lado; no celular a quantidade
  nascia fora da tela. Abaixo de `sm`, a classe (em `globals.css`) esconde o `thead`, põe a
  primeira célula na largura toda e as outras duas a duas, com o rótulo lido de `data-rotulo`.
  O invólucro leva `grid-empilha` para perder a rolagem própria. ⚠️ Só para tabela de entrada
  de dados: tabela de LER continua rolando, porque comparar linhas pede colunas alinhadas.

- 🔑 **Escolher arquivo é um BOTÃO da casa, nunca o controle nativo** (28/10/2026, pedido do
  dono: *"para selecionar um arquivo, colocar um botão, a seleção no texto confunde, usa isto
  como padrão"*). Planilha: `SeletorDeArquivo` (`components/ui.tsx`) — botão "Escolher…" →
  "Trocar arquivo", e o nome do arquivo ao lado. Foto, vídeo e PDF que sobem na hora usam o
  `<label className="btn …">` com o input `sr-only` dentro, ou input `hidden` + botão (Empresa,
  ficha, produto, catálogos, Compras/XML) — também botão.
  - ⚠️ O `id` fica no INPUT escondido (é o que os roteiros preenchem com `uploadFile`); o botão
    é `<id>-botao`.
  - ⚠️ Limpar o `value` a cada clique: sem isso, escolher de novo o MESMO arquivo não dispara
    `onChange`.
  - Varredura de `type="file"` em 28/10: só Patrimônio › Importar e Produtos › Reclassificar
    mostravam o nativo; as duas passaram para o componente. Campo de arquivo NOVO entra por ele.

- 🔑 **Ir a um registro e voltar ao MESMO ponto** (06/10/2026, pedido do dono: *"estou na
  precificação e quero ver o cadastro de produto, tenho que copiar o nome, ir lá, voltar,
  buscar. Da movimentação, com o número do documento, a partir dali ir lá, ver, e voltar,
  continuando no mesmo contexto"*). Quatro peças:
  1. **`LinkProduto`** (`components/link-produto.tsx`): o nome do produto é o caminho para o
     cadastro. O `id` já vinha em quase toda linha; em dezesseis grades o nome era texto.
     ⚠️ Sem `id` vira texto (item de nota não conciliado não tem cadastro para abrir).
     ⚠️ Para o clique não propagar: há grade em que a LINHA é clicável (a precificação).
     ⚠️ Grade nova com nome de produto usa este componente, não um `<Link>` escrito à mão.
  2. **`LinkOrigem`** (`components/link-origem.tsx`): o documento do movimento leva à nota,
     venda, contagem ou remessa, por `origem_tipo`/`origem_id`. ⚠️ Só os tipos que TÊM tela:
     transferência entre prateleiras, estorno e lote de ajuste não têm página por número, e
     a produção fica de fora porque `/producao/[id]` é o item da AGENDA, não a produção feita.
  3. **A rolagem volta** (`components/rolagem.tsx`, montado na casca). O filtro e a página já
     voltavam pela URL; a rolagem não, porque o navegador restaura cedo demais — a tela ainda
     está no "carregando" e não há para onde rolar. O componente anota a posição por endereço
     e, no voltar, espera a página crescer (até 8 s — eram 3, e a lista lenta caía no topo; 15/10/2026).
     ⚠️ **Quem arma é o `popstate`, não o efeito de `usePathname`**: o Next conclui a troca de
     tela DENTRO do tratador dele, que roda antes do nosso, e o efeito já passou quando a
     marca chega. A primeira versão nunca restaurou por isso.
     ⚠️ Só no voltar/avançar; por link ou menu a tela começa do topo.
  4. **O que estava aberto volta**: na precificação o produto aberto mora na URL
     (`?aberto=`) e as caixas marcadas na aba (`sessionStorage`) — podem ser centenas, e URL
     com trezentos ids não é link.
  ⚠️ **`cacheComponents` (o `Activity` do Next 16) faria isso sozinho e NÃO foi ligado**: ele
  preserva a tela inteira ao voltar, inclusive os DADOS — e o outro pedido do mesmo dia era o
  contrário, tela que se atualiza sem F5. Aqui a tela volta remontada e relê do servidor.
  Cobertura: bloco "ir a um registro e voltar" no `verificar.mjs`.

- 🔑 **Salvar o produto refaz TODOS os cartões que leem do servidor** (06/10/2026, pedido do
  dono: *"salvei o produto, pode atualizar toda a tela"*). O `recarga` já relia o formulário e
  o custo (09/09); a conversão, as prateleiras e a movimentação não — e são os que mudam
  quando a unidade ou a embalagem muda. `key` na recarga remonta os três. ⚠️ O kit fica de
  fora: tem gravação própria, e remontar apagaria o que estivesse sendo editado nele.

- **Paginação**: as listas grandes devolvem o total em **`X-Total`** (via `count(*) OVER ()`,
  na mesma varredura) e o front usa `api.listar()`. ⚠️ O header precisa estar em
  `expose_headers` do CORS, senão o navegador não o entrega à tela.

- 🔑 **A janela (`Modal`) era do tamanho do CONTEÚDO, e conteúdo longo saía da tela sem
  rolagem nenhuma** (29/08/2026). A de exportação, com cinco filtros, passava de mil pixels:
  num notebook os últimos campos e o botão de baixar ficavam fora, **e não havia barra de
  rolagem em lugar nenhum** — porque `Modal` trava o `overflow` do corpo da página enquanto
  está aberta. O defeito era do componente, não daquela tela: valia para toda janela do
  sistema, e só apareceu quando uma delas cresceu.
  Agora o cartão é limitado pela altura da JANELA (`max-h-[calc(100dvh-4rem)]`), vira
  `flex-col`, e só o miolo rola (`min-h-0 flex-1 overflow-y-auto` — sem o `min-h-0` um filho
  de flex não encolhe abaixo do próprio conteúdo, e o `overflow` não teria o que rolar).
  ⚠️ **`dvh`, não `vh`**: no celular a barra de endereço entra na conta do `vh`, e o pé do
  cartão fica atrás dela.
  ⚠️ **`Modal` ganhou `rodape`**, que fica FORA da rolagem: botão de ação que rolou para fora
  da vista é botão que não existe, e quem não o acha conclui que a janela não tem saída. A
  contagem da prévia fica ao lado dele porque é o número que se olha imediatamente antes de
  clicar.
  ⚠️ **A bateria rodava a 1440×1000 e não pegaria isso.** A checagem nova MEDE numa tela de
  notebook de verdade (1440×760) e devolve o tamanho depois — altura generosa demais no teste
  esconde exatamente a classe de defeito que o teste existe para achar.

- **Aviso de ação flutua** (`components/aviso-flutuante.tsx`, 20/08/2026): sucesso e erro de
  AÇÃO saem por `useAviso()` e aparecem presos ao canto inferior — a mensagem ficava no topo e
  o botão de salvar está no fim de um formulário longo, então quem clicava não via confirmação
  nenhuma e clicava de novo. Sucesso some em 6 s; **erro fica até fecharem**. O aviso pode levar
  UMA ação ("cadastrar outro"), que é a resposta ao "cadastrei, e agora?".
  ⚠️ **Os dois somem sozinhos** (26/08/2026): sucesso em 6 s, erro em 14 — a frase do erro é
  mais longa. Antes o erro ficava até alguém fechar, e uma pilha que não se limpa acaba tapando
  a tela em uso. O que torna isso seguro é o aviso **parar de contar enquanto o ponteiro está
  em cima** (ou o foco dentro): o medo real era a mensagem sumir no meio da leitura. A barrinha
  embaixo mostra quanto falta — sem ela, o aviso sumindo parece a tela piscando.
  ⚠️ Erro de **carregamento** continua inline no cartão (é ele que explica a tela vazia) — a
  regra de bolso: mensagem com "Falha ao carregar" fica; o resto flutua.

- 🔑 **`localStorage` está VAZIO até alguém mexer no seletor de loja** (31/08/2026), e a tela da
  remessa foi a primeira a DECIDIR com base nele: `Number(unidadeAtual() || 0)` dava **zero**
  para quem nunca trocou de loja — que é a maioria —, e aí nem o botão de receber nem o de
  cancelar apareciam. Quem abrisse a própria remessa não tinha o que fazer com ela. O layout
  disfarçava o buraco porque só usava o valor para MARCAR a opção do `<select>`, com
  `?? eu.unidades[0].id` na frente.
  ⚠️ A resposta mora em `useSessao().unidade` e **espelha `seguranca.unidade_atual` passo a
  passo**: a escolhida no seletor, senão a matriz para quem enxerga todas, senão a de menor id.
  "O primeiro da lista" como reserva NÃO é o padrão do servidor quando a matriz não é a de
  menor id — o seletor mostraria uma loja e o pedido iria para outra.
  ⚠️ Ler `localStorage` no render é seguro **ali** porque `eu` nasce nulo: a primeira pintura do
  cliente é igual à do servidor, e o valor só aparece depois do `/auth/me`.

- 🔑 **4px de raio é canto vivo disfarçado** (30/08/2026). A tela é feita de caixas, e num
  raio tão curto nenhuma tem forma perceptível — só borda. `.cartao` foi para **14px** com
  **sombra dupla**: uma linha de 1px logo abaixo, que separa do papel, e um halo largo e
  claríssimo, que dá a altura. Sombra única e escura é o que faz uma tela parecer de 2012.
  Botão e campo foram para 9px — canto vivo dentro de cartão redondo são duas linguagens na
  mesma tela, e a mais dura é a que se nota.
  🔑 **E o aviso não era um balão, era uma LINHA**: barra de 2px à esquerda com o texto solto
  no fundo da página, lendo como mais um parágrafo com a cor trocada. Virou `.aviso` +
  `.aviso-{info,ok,erro}` — fundo tingido, borda da mesma família, 12px de canto. Entraram os
  tokens que faltavam (`--color-erro-claro`, `--color-alerta-claro`); o `erva-claro` já
  existia e servia só ao verde. ⚠️ A forma mora no CSS, não em oito utilitárias repetidas no
  componente: o aviso aparece em quase toda tela, e um balão diferente por página seria a
  primeira coisa a divergir.

- 🔑 **O banco declara TRÊS famílias de número, e a tela mostrava tudo como uma**
  (`lib/numeros.ts`, 10/09/2026, pedido do dono). Não é questão de gosto — está na escala
  das colunas: **valor** somável é `numeric(18,2)` (`custo_total`, `valor_total`,
  `preco_venda`), **custo unitário** é `numeric(18,6)` (`custo_unitario`, `custo_medio`,
  `ultimo_preco`, `custo_referencia`, `custo_ficha_unitario`) e **quantidade** é
  `numeric(18,4)`. O front achatava as três em duas casas.
  🔑 **`custo()` não inventa casa: para de esconder a que existe.** Medido na base: **846
  produtos** têm `custo_referencia` com dígito além da segunda casa e **128 saldos** têm
  `custo_medio` assim. Um adesivo a R$ 0,169020 aparecia como **R$ 0,17** — 0,6% de erro que
  reaparece multiplicado na ficha, exatamente o que `CASAS_CUSTO` existe para não deixar
  acontecer. Quem custa R$ 20,00 continua "R$ 20,00": o mínimo é duas casas e o Intl apara o
  zero à direita sozinho, então só quem tem fração aparece maior.
  ⚠️ **Valor continua em DUAS, e essa é a metade que não muda.** Na mesma linha de Saldos
  convivem "R$ 0,16902" (custo médio) e "-R$ 0,51" (valor em estoque) — famílias diferentes,
  precisões diferentes, de propósito. Trocar a segunda por seis casas seria inventar centavo
  que não existe numa conta que se soma.
  ⚠️ **`qtd` estava definido OITO vezes** — três casas em cinco arquivos, quatro em três — e
  `pct`, quatro. O mesmo saldo escrito de dois jeitos conforme a tela. Divergência assim não
  se acha lendo o código: acha-se quando alguém confere duas telas e conclui que uma delas
  mente. Agora `reais`, `custo`, `qtd`, `pct` e `inteiro` moram em `lib/numeros.ts`;
  `lib/cadastros.ts` reexporta `reais` porque trinta e cinco telas já o pedem de lá.
  ⚠️ **Quatro telas ficaram para trás naquela varredura, e foram fechadas em 12/09/2026**:
  Produção (duas quantidades com três casas fixas), a ficha (a quantidade que a receita tira
  do estoque, quatro casas), a remessa de transferência (um `numero` local, quatro casas) e o
  Vendas do dia (uma cópia de `inteiro`). As três primeiras **ignoravam o `casas_decimais_qtd`
  da loja** — mexer no ajuste não mudava nada nelas, que é o mesmo defeito que o ajuste tinha
  antes de ser ligado. ⚠️ Sobra uma, de propósito: o `fc` da ficha
  (`qtd_bruta / qtd_liquida`, `toFixed(3)`) é FATOR, não quantidade — não tem unidade e não é
  o que a loja configura.
  ⚠️ A variação do relatório do dono continua local, e está certo: ela leva **sinal**
  ("+3,2%" e "3,2%" dizem coisas diferentes) — só o "+" é dela, as casas vêm da casa.
  ⚠️ Ponteiro: a mesma régua valia para o PDF, que truncava em três casas —
  [`exportacao-e-relatorios.md`](exportacao-e-relatorios.md).
  🔑 **E dois dias depois a TELA voltou para duas casas** (12/09/2026, pedido do dono):
  `custo()` passou a ser `reais()` e todo dinheiro aparece com duas casas em toda tela —
  Saldos, Fichas, Produção, CMV, Compras, Ajustes, Produto > Custo, as trinta e poucas. O
  que se viu com as seis ligadas foi que a precisão aparecia onde ninguém a estava
  procurando: "R$ 0,169020" numa coluna de preços cansa a leitura de uma lista inteira para
  servir a uma conferência que se faz uma vez. ⚠️ **A precisão não sumiu, mudou de lugar**:
  o banco, a conta do servidor, o campo `CampoCusto` (que continua com seis, porque ele
  GRAVA) e a exportação — CSV e PDF seguem na escala da coluna, e é lá que se confere
  dígito. ⚠️ **O nome `custo()` ficou de propósito**, mesmo idêntico a `reais()`: é o que
  mantém a régua da exibição num lugar só. Trocar as chamadas por `reais()` espalharia a
  decisão por trinta arquivos e tornaria a volta atrás impossível de fazer sem varredura.
  ⚠️ **O efeito colateral aceito**: uma linha de "10 × R$ 0,17 = R$ 1,69" passa a não
  fechar aos olhos de quem multiplicar a mão. É o preço da leitura limpa, e foi decidido
  sabendo disso.

- 🔑 **Campo de equivalência pergunta do lado que a pessoa PENSA** (cartão de unidades do
  produto, 12/09/2026). Uma coluna "Quantos UN" com `0,02` embaixo não diz que 0,02 é o
  inverso de 50; a linha inteira — `1 UN = [50] G` — diz, com as duas siglas à vista. Quem
  digita um fator invertido não erra por desatenção: erra porque a pergunta estava do lado
  contrário do que a cozinha sabe. ⚠️ A regra de quando virar é da grandeza das unidades, não
  do rótulo — a decisão e o caso do ovo estão em
  [`cadastros.md`](../cadastros.md).

- 🔑 **`window.location` MENTE por um tempo, e duas escritas na URL se apagavam**
  (`lib/estado-na-url.ts`, 12/09/2026, achado ao investigar a checagem "filtrar volta para a
  primeira página"). `router.replace` do App Router é navegação suave: vai ao servidor buscar
  a árvore e só então a barra de endereço muda. Entre pedir e aterrissar — dezenas de
  milissegundos em produção, bem mais no `next dev` — `window.location.search` ainda é a URL
  ANTIGA, e quem montar a query a partir dali escreve em cima de um estado já trocado.
  🔑 **O caso medido, e ele é do usuário**: na página 2 de qualquer lista, digitar no filtro.
  O reset de página (`usePaginacao`) escreve `p: null` na hora; a busca (`useEstadoNaUrl`)
  escreve 300 ms depois e lê a URL — que ainda dizia `p=2`. Resultado `?p=2&busca=...`:
  página 2 de um resultado de uma página só, **lista vazia, sem nada explicando**.
  ⚠️ **Digitando devagar passava; colando, nunca** — por isso as quatro reproduções manuais
  de 11/09 deram certo e a checagem foi julgada "espera errada". A bateria digita instantâneo,
  que é o mesmo que colar um código na busca: o caso mais real que existe.
  🔑 **A correção é de raiz: a base da próxima escrita é o DESTINO do que ainda está em voo**,
  não a barra de endereço. O módulo guarda `{partida, destino}` da última escrita que pediu;
  enquanto a URL for uma das duas pontas, é o destino que descreve o estado. Qualquer outra
  coisa (outra tela, o voltar do navegador, tempo demais) descarta o rascunho.
  ⚠️ **O voltar do navegador é o único caso ambíguo**: ele devolve a URL exatamente à
  `partida`, que é indistinguível de "ainda não aterrissou", e o rascunho reaplicaria o que a
  pessoa acabou de desfazer. Daí o prazo de validade de 2 s — folgado para um `replace`,
  curto para qualquer pessoa ler a tela e decidir voltar.
  ⚠️ Vale para as catorze listas, não só Produtos: a escrita é a mesma para todas. E não
  resolve só o par busca/página — resolve a CLASSE, que é o próximo par de escritores.

- 🔑 **`type="number"` não serve para dinheiro** (`CampoMoeda` em `components/ui.tsx`,
  10/09/2026, pedido do dono). Era o que o preço de venda do cadastro de produtos usava, e
  traz três defeitos que só aparecem com gente digitando: no teclado pt-BR a vírgula não entra
  em parte dos navegadores (quem digitava "12,50" gravava **12**), o campo aceita "1e5" e
  "1.2.3", e a setinha de incremento aparece em cima de um preço, onde não quer dizer nada.
  Agora os centavos entram primeiro, como em caixa de banco: "1234567" vira **12.345,67**.
  ⚠️ **O cursor mora no FIM — na mudança E no foco.** Sem isso os dígitos se espalham pelo
  meio do número: medido, com "18,99" no campo e o cursor na posição 1, digitar "5" e depois
  "7" dava **1.578,99**, com o 5 e o 7 separados pelos dígitos velhos. O valor cresce pela
  direita, então o fim é o único lugar onde o cursor faz sentido — e é o que faz "selecionar
  tudo e digitar" substituir de verdade.
  ⚠️ **O "R$" fica FORA do campo**, como prefixo: dentro do valor ele seria apagável, e
  apagá-lo não muda nada — controle que aceita clique e não faz nada é pior que controle
  nenhum.
  ⚠️ **`Number()` cru não lê o que a máscara escreve.** "1.234,56" vira `NaN`, e o ponto de
  milhar seria lido como decimal — quem salva usa `moedaParaNumero`, quem carrega usa
  `numeroParaMoeda`. Havia três lugares assim na tela do produto (o corpo do produto, o preço
  da loja e o botão "Salvar preço daqui").
  ⚠️ **A bateria do navegador comparava `Number(campo) === 218`** e passou a acusar a tela de
  não mostrar um preço que ela mostra. O campo é mascarado: a checagem certa é pelo texto,
  `"218,00"` — é o que a pessoa vê, e é o formato que a máscara promete.

- 🔑 **Todo campo de dinheiro do sistema virou campo de dinheiro — em DUAS famílias**
  (10/09/2026, pedido do dono). Aplicar o `CampoMoeda` em tudo teria sido um erro: três dos
  campos gravam em `numeric(18,6)` (`ajustes.custo_novo`, o custo unitário da entrada e o
  valor unitário da nota manual), e a máscara de centavos fixa DUAS casas — truncaria o custo
  na digitação, reintroduzindo pela porta da frente o defeito que a varredura acabou de tirar
  da exibição. E o modelo centavos-primeiro é impraticável com seis: R$ 12,50 exigiria teclar
  "12500000".
  Então são dois componentes com o mesmo desenho e réguas diferentes: **`CampoMoeda`**
  (mascarado, duas casas) em `fornecedores.pedido_minimo`, `vendas/lancar.valor_unitario`,
  desconto e acréscimo da linha da nota e frete/desconto/outros da nota; **`CampoCusto`**
  (digitação livre, normaliza no blur, até seis casas) nos três de custo unitário.
  ⚠️ **A escala da coluna é quem decide, não o rótulo.** `nota_itens.valor_unitario` é 6 e
  `venda_itens.valor_unitario` é 2 — mesmo nome, famílias diferentes. Conferir no schema antes
  de escolher o componente.
  ⚠️ **`CampoCusto` normaliza no BLUR, nunca a cada tecla**: normalizar enquanto se digita
  apagaria a vírgula recém-digitada antes de virem os centavos. E ele leva `aoSair`, porque a
  tela de ajustes pede a prévia ao servidor quando o campo perde o foco.
  ⚠️ **`numero()` da nota manual era `Number(t.replace(",", "."))`** e devolve `NaN` para
  "1.234,56" — com o `|| 0` na frente, isso virava um zero CALADO e o total da nota fechava
  errado sem nada acusando. Agora ele delega a `textoParaNumero`, que decide o ponto pelo
  contexto: havendo vírgula, o ponto só pode ser milhar; não havendo, é decimal (quem digita
  "1.5" quer 1,5).
  ⚠️ **A bateria do navegador achava campos por ÍNDICE** (`input[type=number]`), e trocar o
  tipo do campo fez `numEstoque[1]` virar `undefined` — a suíte morreu com `TypeError`, longe
  da causa. Índice de lista muda quando a tela muda; rótulo, não. Mesma lição que o campo de
  preço já tinha ensinado neste arquivo.

- 🔑 **`casas_decimais_qtd` era ajuste MORTO, e agora `qtd()` o lê** (10/09/2026, pedido do
  dono). Ele existia em `parametros` desde a migração 001, o modelo da API o aceitava e a tela
  de Lojas o oferecia para editar — e **ninguém o lia**. Quem mexesse ali não via número nenhum
  mudar. Ajuste que não faz nada é pior que ajuste inexistente: ensina que a tela mente.
  🔑 **Viaja no `/auth/me`, pela mesma porta e pela mesma razão do `enviar_ao_pdv`**: é ajuste
  da loja ATUAL, toda tela precisa dele, e o `/me` já é carregado uma vez. Rota própria custaria
  uma requisição por tela para um número que não muda.
  ⚠️ **`qtd()` guarda o valor numa variável de MÓDULO, e isso é seguro por duas garantias que
  já existiam**: o layout de `(app)` segura toda tela enquanto o `/auth/me` não responde
  (`if (carregando)`), e trocar de loja no seletor recarrega a página inteira, de propósito.
  Não há tela pintada com o valor velho — nem no servidor, que não renderiza nada de dentro de
  `(app)` antes da sessão. Um contexto de React obrigaria a trocar `qtd(x)` por `fmt.qtd(x)` em
  dez arquivos para resolver o que essas duas garantias já resolvem.
  ⚠️ **A ordem no `ProvedorSessao` importa**: `definirCasasQtd` antes do `setEu`, porque é o
  `setCarregando(false)` que libera a pintura — definir depois faria a primeira tela sair com o
  padrão e o número mudar sozinho na frente de quem olha.
  ⚠️ **Zero é escolha legítima e arredonda só a EXIBIÇÃO** — 2,1875 KG aparece como "2", e o
  razão continua com 2,1875 gravado. A tela de Lojas escreve "0 a 6"; é isso que isso quer
  dizer. E pedir 5 ou 6 não inventa dígito: `quantidade` é `numeric(18,4)`, então o teto real
  continua sendo quatro.
  ⚠️ **A checagem MEDE a tela, não a gravação.** Gravar o parâmetro sempre funcionou — era a
  leitura que não existia, e uma checagem de "salvou?" teria passado durante os meses em que o
  campo esteve morto. A bateria do navegador troca o ajuste para 4, 2 e 0 e lê a mesma linha de
  saldo; `smoke_fundacao` garante que o campo CHEGA no `/me`.

- 🔑 **Espera de teste por um dado que PODE já estar na tela não é espera** (11/09/2026, achado
  ao devolver a bateria ao verde depois de recomeçar a base). A checagem "filtrar volta para a
  primeira página" esperava por uma LINHA contendo a marca dos produtos daquela fase. Com
  milhares de produtos na base eles nunca caíam na página 2, então a condição só ficava
  verdadeira DEPOIS de o filtro valer — e a espera funcionava por acidente. Numa base
  recém-limpa, com menos de cem produtos, eles **já estão** na página 2: a condição nasce
  verdadeira, o `waitForFunction` volta na hora, e a medição lê a tela ainda NÃO filtrada —
  rodapé "51–94 de 94", total inalterado. A checagem acusava a paginação de um defeito que era
  da espera.
  🔑 **A espera certa é pelo EFEITO**: a URL carregando `busca=`, e depois todas as linhas
  batendo com o termo. O que se espera tem de ser algo que só existe DEPOIS do que se está
  medindo.
  ⚠️ **Custou quatro reproduções manuais que passaram** — página 2, com 50 por página, saindo e
  voltando de outra tela, e até com o perfil de Chrome da própria bateria. Todas certas, porque
  todas criavam a situação do zero. Quem resolveu foi instrumentar a bateria no ponto exato da
  falha: o diagnóstico mostrou `url=?pp=50&busca=…` e 10 linhas — ou seja, o produto funcionava
  e o acréscimo de 2,5 s da instrumentação já fazia a checagem passar.
  ⚠️ **A segunda falha da mesma rodada era a mesma família**: o guarda `produtos > 10` usava a
  contagem da LISTA de pessoas, que inclui produto inativo, enquanto o cartão pinta só os
  ATIVOS. Numa base grande os dois números nunca se separavam; numa limpa, a pessoa aparece com
  doze e o cartão mostra sete, e a checagem cobrava um rodapé que não tinha o que paginar.
  ⚠️ **Base grande esconde defeito de teste.** Os dois passaram meses verdes porque o volume
  garantia por acaso o que a condição deveria garantir por construção.

- 🔑 **O período não é sempre "o mês", e o texto das telas dizia que era** (14/09/2026,
  relatado pelo dono: *"nas telas quando trata de período, sempre cita mês, mas caso o
  período for semanal, a descrição está errada — o CMV não é o mês que conta, e sim o
  período"*).
  🔑 **O NÚMERO já vinha certo**: o painel calcula por `periodos.periodo_do_dia`, que
  respeita o `ciclo_fechamento` da loja. Era só o texto ao redor dele — "o CMV do mês",
  "Perdas do mês", "o número deste mês" — que dizia mês numa casa que fecha toda semana.
  🔑 **As palavras passaram a vir do SERVIDOR** (`periodos.termos`), e isso não foi escolha
  nova: é o precedente que a própria tela de CMV já tinha escrito no comentário do
  fechamento — *"o nome do período vem do servidor. Ele é o único que sabe se '01/08' é o
  mês de agosto ou a semana que começou nele; remontar a frase aqui daria duas versões da
  mesma verdade."*
  ⚠️ **São QUATRO formas porque o português precisa das quatro**: "mês" e "dia" são
  masculinos, "semana" é feminina, e as preposições contraem (do/da, deste/desta,
  neste/nesta). Mandar só o substantivo obrigaria a tela a montar a contração — que é
  exatamente a segunda versão da verdade que o comentário acima recusa.
  ⚠️ **O `response_model` cortou o campo de novo.** `ApuracaoResponse` recorta o que não
  está nela, e `termos` sairia do serviço sem chegar à tela — calado. O aviso disso já
  estava escrito no mesmo arquivo, quatro linhas acima, no `ajuste_custo`. **Segunda vez
  nesta sessão** que a armadilha pega (a primeira foi `reservas_ligado` em `MeResponse`).
  ⚠️ **Três frases ficaram NEUTRAS em vez de seguirem o ciclo**, e ficaram melhores:
  "descobrir tarde demais" (alertas), "período fechado" (duplicados) e "não reescreve o que
  já passou" (vendas). Nem toda frase precisa do ciclo — algumas só precisavam parar de
  falar em mês.

- 🔑 **O layout passou por uma revisão medida contra a norma** (14/09/2026, pedido do dono:
  *"mais amigável e mais compatibilidade com as normas de UX… letras amigáveis e bonitas…
  a funcionalidade mais simples no dia a dia, tanto para computador quanto para celular"*).
  O estudo está em [`docs/ux-estudo.md`](../../ux-estudo.md), com o protótipo do antes e
  depois em `apresentacao/ux-prototipo.html`.

  🔑 **A tipografia se dividiu por FUNÇÃO.** `Newsreader` era o padrão do `body` e com isso
  carregava as CÉLULAS das tabelas: vinte linhas de nome de produto em serifada, negrito e
  sublinhado — e os nomes chegam do Omie em CAIXA ALTA, que é uma quarta ênfase. Agora o
  corpo é `Inter` e a serifada virou **opt-in** (`.prosa`), aplicada aos 52 parágrafos que
  explicam cada tela e à descrição de todo cartão. ⚠️ Título, campo e botão **já eram**
  Bricolage — o estudo tinha simplificado isso, e só ao aplicar ficou claro.

  🔑 **Três cores estavam fora da norma, e a primeira correção também estava.** `alerta`
  dava 4,06 (e pinta a etiqueta "rascunho", de 11px — a cor mais fraca no texto menor),
  `latao` 4,44, e a borda dos campos **1,69** contra os 3,0 da WCAG 1.4.11.
  ⚠️ **A borda foi corrigida DUAS vezes**: `#9aa78e` ainda dava 2,48, e quem avisou foi a
  guarda da bateria, não o olho. A cor final (`#748069`) dá 4,09 sobre o cartão e 3,25
  sobre o papel — os dois fundos em que um campo aparece.
  🔑 **E isso revelou que uma cor fazia dois trabalhos opostos**: `linha2` pintava a borda
  dos controles E o sublinhado do nome do registro. A borda precisa de contraste; o
  sublinhado aparece vinte vezes seguidas e precisa sumir de tão presente. Nasceu
  `--color-sublinhado`.

  🔑 **`.campo` foi para 16px em toda a casa.** A regra já estava escrita no próprio CSS, no
  `.campo-toque` — *"abaixo disso o Safari do iPhone dá zoom ao focar"* —, mas era opt-in e
  estava aplicada praticamente só na contagem de inventário. Nota, produto, ficha e reserva
  saltavam no celular do mesmo jeito.

  🔑 **Coluna vazia não custa largura — e a regra é do DADO.** Na lista de produtos,
  categoria, setor, unidade e preço vinham em branco em quase toda linha: cinco colunas de
  travessão comendo 40% da tela. Agora a coluna some quando está vazia em TODA a página e
  **volta sozinha** quando houver valor. ⚠️ Arrancá-las de vez seria otimizar para o resíduo
  da importação do Omie, que é passageiro.

  🔑 **No celular, as telas do dia a dia a um toque** (`components/barra-navegacao.tsx`).
  Trocar de tela eram cinco gestos (☰, esperar, achar o grupo, abrir, tocar) — e o efeito
  disso não é reclamação, é a pessoa parar de conferir o estoque no salão. ⚠️ Ela fica
  ACIMA do rodapé da versão, que continua existindo: aquele número é o que separa *"a
  correção não funcionou"* de *"a correção não foi publicada"*. ⚠️ E a folga do `main` subiu
  para `pb-28` no celular — com duas barras fixas, o último botão do formulário nasceria
  embaixo da navegação, e o defeito só apareceria no telefone.

  ### ⚠️ Quatro checagens que eu escrevi afirmando sem medir

  Vale mais que o defeito, porque é o padrão: **a fase nova produziu quatro checagens que
  não mediam o que diziam medir** — e o produto estava certo nas quatro.

  - **Renomear identificador não é substituir texto.** `barra` colidia com outra variável e
    o replace CEGO trocou também dentro das strings: a bateria passou a procurar
    `#barraDia-navegacao`, que nunca existiu. Quatro checagens falharam por duas rodadas
    acusando um componente correto, enquanto uma sonda isolada achava a barra na hora.
  - **`!== false` não é `=== true`.** Com a barra ausente o campo nunca era calculado, e
    `undefined !== false` é verdadeiro: a checagem passava exatamente nas rodadas em que as
    outras falhavam.
  - **Aceitar `"ausente"` é aceitar o estado da falha.** A checagem do computador dava por
    boa a mesma ausência que reprovava no celular.
  - **Medir elemento invisível dá zero.** A sonda pegava o primeiro `.link-acao` do DOM sem
    olhar se estava renderizado, e reprovava o alvo de toque por altura zero.

  E a precondição: medir a barra numa página que a fase anterior tinha deixado **fora do
  app** (a tela de sem-conexão do PWA) dava "ausente" e acusava o componente.

- 🔑 **O cabeçalho de tela virou componente, e o título ganhou definição**
  (`components/cabecalho-tela.tsx`, 14/09/2026).
  🔑 **Ele nasceu porque não existia**: as 55 telas repetiam a marcação na mão, e o
  resultado eram **oito classes diferentes para o mesmo `<h1>`** — `text-[26px]`,
  `text-[24px]`, `text-[30px]`, com e sem `leading-tight`, com e sem `break-words`. Não é
  desleixo: é o que sempre acontece quando a mesma peça é copiada em vez de compartilhada.
  ⚠️ **E `.titulo` era referenciada por três telas sem nunca ter sido definida** — elas
  renderizavam por acidente, caindo no estilo base do `h1`. O mesmo problema visto do outro
  lado: sem definição única, metade inventa a sua e a outra metade aponta para o vazio.
  Agora ela existe, com o tamanho da maioria, para a mudança não redesenhar tela nenhuma.
  ⚠️ **A frase explicativa é num nó de DOM só**: renderizar duas versões e esconder uma por
  breakpoint faria o leitor de tela ler a frase duas vezes.
  ⚠️ **Convertidas 4 das 55**, e de propósito: as demais têm variações que pedem olho, e
  afrouxar a regex sobre 55 arquivos é como edição mecânica dá errado.
  🔑 **Em 15/09/2026 o dono relatou que "em algumas telas o cabecalho falhou, por exemplo no
  painel do CMV" — e eram DOIS defeitos no mesmo lugar.**
  ⚠️ **O primeiro: a coluna do título era `min-w-0 flex-1`, e isso a deixa encolher até o
  nada.** O bloco de ações do CMV tem cinco controles (dois campos de data, o seletor de
  período e dois botões); o flex cedeu tudo para eles e o `<h1>` ficou com **2px de largura
  por 1.613px de altura** — uma letra por linha — em vez de a linha quebrar em duas. Com um
  piso (`min-w-[15rem]`) as ações descem para a própria linha quando não cabem ao lado, que
  era o comportamento esperado desde sempre. ⚠️ A bateria mede isso no CMV de propósito: é a
  tela com o maior bloco de ações do sistema, então é a que quebra primeiro.
  🔑 **E no mesmo dia ela foi para TODAS as telas** (*"colocar este saber mais em todas as
  telas que tenham o texto"*): a disciplina virou `components/explica-tela.tsx`, e as **35
  telas que montam o cabeçalho na mão** passaram a usá-la — se o controle só existisse nas 4
  que usam `CabecalhoTela`, a mesma frase apareceria de dois jeitos conforme a rota.
  ⚠️ **Cinco telas ficaram de fora, e é a parte que exige juízo:** a linha cinza abaixo do
  título que mostra o **e-mail do usuário**, o **período da conta**, a **origem da venda**, as
  **lojas de origem e destino** da remessa e o **nome de quem consome** tem exatamente a mesma
  cara da frase explicativa — e esconder o ASSUNTO da tela atrás de "saber mais" teria sido a
  leitura mecânica do pedido. A bateria guarda uma delas (`/consumo/{id}`), porque a próxima
  varredura mecânica vai encontrá-las de novo.
  ⚠️ **O `/cadastros` era o caso duvidoso** — a frase dele lista o que a tela tem dentro
  ("Setores, locais de estoque, categorias e unidades de medida"), e existia justamente porque
  "tabelas de apoio" não é o nome de nada que alguém procura. Ela foi recolhida assim mesmo
  porque **as ABAS logo abaixo nomeiam as quatro listas**: o que ficou escondido foi a lição,
  não a lista.
  ⚠️ **O segundo: a frase explicativa só se escondia no celular.** No computador ela custava
  duas linhas em toda tela, todo dia, para dizer o que quem trabalha na casa já sabe — e o
  estudo de layout já havia proposto recolhê-la (*"ela ensina na primeira semana e estorva na
  terceira"*). Agora vem fechada nos dois tamanhos, atrás de um **"saber mais"** que o mesmo
  controle fecha de volta ("ocultar"): botão que só sabe abrir deixa a tela no estado de que
  se estava saindo.

- 🔑 **O convite de instalar o app empurrava a página inteira 78px, TARDE** (14/09/2026).
  Ele vinha no topo do `main` e aparece quando o navegador dispara `beforeinstallprompt` —
  ou seja, depois de a página já estar sendo lida. Quem estava prestes a clicar numa linha
  clicava noutra.
  🔑 **Quem expôs foi a bateria, e por um caminho torto**: a checagem da rolagem ao virar de
  página começou a falhar depois de o cabeçalho encolher. A conclusão fácil — *"encurtei a
  página, a conta desregulou"* — estava errada. A sonda mostrou um elemento de 78px
  nascendo acima da lista DEPOIS de a rolagem ter sido calculada. ⚠️ E mostrou números
  diferentes a cada rodada (-8 numa, 169 noutra): **valor instável na mesma falha é a pista
  de que a causa é temporização, não cálculo.**
  ⚠️ **A correção foi no convite, não na tolerância do teste.** Ele foi para DEPOIS do
  conteúdo, onde não há nada abaixo para empurrar — e nenhuma linha de teste mudou, que é o
  sinal de que a correção acertou o lugar. Afrouxar a tolerância teria deixado a checagem
  verde e o defeito esperando para morder alguém no celular.

- 🔑 **Entrar na busca de cadastro com um registro já escolhido SELECIONA o texto**
  (`components/busca-cadastro.tsx`, 05/10/2026, pedido do dono a partir do protótipo de
  precificação). Quem volta ao campo quer trocar: digitar emendava no rótulo anterior
  ("PDV-123 · Cappuccinofatia"), a busca não achava nada e a janela abria vazia.
  ⚠️ **Só quando o campo mostra o escolhido** — com texto solto em digitação, selecionar tudo
  apagaria o que a pessoa acabou de escrever.
  ⚠️ **Só no clique que DEU o foco**: o segundo clique posiciona o cursor. Selecionar a cada
  clique prenderia quem quer corrigir uma letra do meio.
  ⚠️ O `onClick` refaz a seleção do `onFocus` porque o `mouseup` do mesmo clique a desfaz em
  parte dos navegadores.
  ⚠️ Vale para o `BuscaCadastro`; o `FiltroCadastro` mostra o fixado como etiqueta, não no campo.

- 🔑 **`BuscaCadastro` com lista suspensa: `sugerirAoDigitar`** (26/11/2026, pedido do dono na
  ordem de compra; detalhes em `compras.md`). A partir de 2 letras, 250 ms depois da última
  tecla, até 8 resultados, com o código EXATO primeiro. ↑ ↓ andam, Enter escolhe e devolve o
  foco, Tab escolhe e segue, Esc fecha. Sem a lista aberta, Enter faz o de sempre (abre a janela
  com vários resultados).
  ⚠️ **Opcional de propósito**: muda o que sair do campo faz. Com ela, o blur com VÁRIOS
  resultados não abre a janela (só escolhe com um) — nas telas sem ela, abrir é o gesto que a
  equipe já tem na mão.
  ⚠️ Os itens da lista usam `onMouseDown` com `preventDefault`: sem isso o campo perde o foco
  antes do clique, e o blur resolveria o texto por conta própria. O Tab que escolhe pela lista
  marca `escolheuPelaLista` para o blur seguinte não resolver de novo com o texto velho.

- 🔑 **No `BuscaCadastro`, o texto digitado EM SEQUÊNCIA decide quando as palavras soltas empatam**
  (01/12/2026). A busca por palavras (169) fez "FREELA TELA A …" achar também a "… B …" (o "A" está
  em "FREELA"), e o nome inteiro com Tab passou a abrir a janela: na base local, 1,2 mil produtos.
  Ordem: código exato, resultado único, único com a frase.
  ⚠️ **A frase só vale com menos de 25 resultados**: página cheia pode esconder outro igual, e aí a
  janela abre. Conta também a razão social, o nome curto e o código de barras, que a linha não mostra.
  ⚠️ As suítes da API passavam: quem pegou foi `verificar-contas-pagar`. Mudou a busca, rode os
  roteiros que digitam e dão Tab.

- 🔑 **Favoritos = os Atalhos do Início** (05/12/2026, pedido do dono: *"favoritar telas e elas ficam no
  dashboard … personalizar os atalhos"* e *"um botão personalizar … mostra todos os menus disponíveis e o
  usuário pode selecionar até 10"*). O quadro "Atalhos" (`app/(app)/_inicio/atalhos.tsx`) mostra as telas
  escolhidas por CADA usuário; "Personalizar" abre todas as telas que ele pode abrir (`telasDisponiveis`,
  agrupadas como o menu, com busca), marca até 10 e ordena. A estrela ☆ na barra do topo
  (`#favoritar-tela`, em `barra-superior.tsx`) favorita a tela aberta — só em tela que é item do menu.
  Grava em `preferencias_usuario`, chave `inicio:atalhos` (`{versao:1, telas:[href…]}`), por
  `lib/atalhos-inicio.ts` (estado único: estrela e quadro mudam juntos; preso ao id do usuário).
  Sem escolha salva valem os 4 primeiros de `PADRAO_ATALHOS` que a pessoa pode abrir.
  ⚠️ **Não voltou ao MENU** — a seção abaixo continua valendo. O quadro aparece mesmo vazio (é onde
  fica o "Personalizar").
  🔑 **Nome completo** (13/12/2026, dono: *"No atalho fica Emissão, emissão de que?"*): TODO atalho leva o
  subgrupo (ou o grupo) numa linha pequena em cima — "Vales ›" / "Emissão" — por `contextoDaTela` /
  `nomeCompletoDaTela` (`lib/atalhos-inicio.ts`); a ordem na janela e o aviso da estrela usam o nome inteiro.
  Antes só o nome repetido levava o grupo. ⚠️ Numa linha só, "Compras › Notas de entrada" quebrava no "›".
  Cobertura: `verificar-atalhos-inicio.mjs` (18).

- 🔑 **Voltar verde, "← Volta para (tela)"** (13/12/2026, dono: *"Os botões de Voltar estão pouco nítidos para
  quem não conhece de primeira, podemos colocar eles verdes no padrão escrito <-- Volta para (Tela anterior)"*).
  `.link-voltar` (globals.css): borda e texto da erva sobre o verde-claro, cheio só no hover — ⚠️ verde CHEIO é
  do botão principal. `components/voltar.tsx` escreve o "Volta para" sozinho: as telas passam só o NOME da tela
  de destino (ele tira a seta e põe maiúscula — havia "pessoas", "← Inventário"). O link direto do catálogo e o
  voltar das Tarefas (alvo de 44px) seguem o mesmo padrão. ⚠️ O nome é o do `href` de reserva; quem veio por
  outro caminho volta pelo histórico, para onde veio.

- 🔑 **Os atalhos fixados SAÍRAM do menu** (05/10/2026, pedido do dono: *"retira os meus
  atalhos do menu"* — confirmado: o recurso inteiro, para todos). Foram embora a seção "Seus
  atalhos", o alfinete de cada linha, `lib/atalhos.ts`, os estilos `.menu-fixar*`/`.menu-secao`
  e o ícone. O menu voltou a ser a busca (`Ctrl+K`), o Início e os grupos.
  ⚠️ **O item abaixo descreve o recurso como ele ERA**: os trechos sobre atalhos e alfinete
  ficam como história, e não valem mais. A busca, os ícones, a regra do grupo de um item só e a
  largura de 276px continuam.
  ⚠️ A chave `botane.atalhos` pode ter ficado no navegador de quem usava; nada a lê mais.
  ⚠️ A bateria cobra a AUSÊNCIA (sem seção, sem botão nas linhas) e que cada tela apareça uma
  vez só na lateral — antes, a tela fixada aparecia duas.

- 🔑 **O menu virou navegação, e não índice de livro** (15/09/2026, pedido do dono: *"pensando
  em layout, gostaria de um menu mais moderno"*). O diagnóstico não foi "está feio": a lateral
  levava a **25 telas em 6 grupos, todos recolhidos**, e mostrava **seis linhas numa coluna de
  900px** — cerca de 85% dela sem uso — enquanto **toda navegação custava dois cliques**. Ou
  seja: **o menu trocava espaço vertical que não usava por cliques que cobrava.**
  🔑 **A regra dos grupos recolhidos NÃO foi desfeita** — ela continua certa (sem ela, em dez
  minutos estão todos abertos e a lista não cabe na altura da tela). O que mudou foi tornar a
  árvore desnecessária para quem já sabe para onde vai. Três movimentos, nesta ordem de valor:
  * **Busca de telas com `Ctrl+K`** (`components/paleta-telas.tsx`): digita "invent", Enter,
    chegou — **zero cliques**. É a resposta moderna para 25 destinos.
  * **Atalhos fixados** (`lib/atalhos.ts`), no espaço que já estava vazio: a cozinha não abre
    as mesmas telas que o escritório, e o menu não sabia disso. Alfinete em cada linha, teto
    de cinco, guardados no navegador como a preferência de grupo aberto já era.
  * **Ícone em cada item e em cada grupo** (`lib/icones.ts`, 26 traçados próprios): era texto
    puro em MAIÚSCULAS de 11px, que lê como legenda de seção, não como navegação. O título de
    grupo desceu para caixa normal de 13,5px — o pedido de "letras amigáveis" onde ele mais
    aparece. ⚠️ **Nada de biblioteca de ícones**: uma fonte inteira para 26 desenhos é peso de
    download e uma dependência externa envelhecendo sozinha no meio da navegação.
  🔑 **Grupo que sobra com UM item vira item** (`montarMenu`): abrir uma pasta com um papel
  dentro é um clique que não compra nada. Vale para Compras, que nasce com um item só — e,
  mais importante, para quem tem permissão de UMA tela dentro de um grupo de seis.
  🔑 **A lista de telas saiu do `layout.tsx` para `lib/menu.ts`**, porque passou a servir a
  três peças (menu, busca e atalhos). ⚠️ **Lista de navegação duplicada é lista que diverge**:
  a tela nova entra numa e não na outra, e a busca vira uma coisa em que não se confia. Por
  isso a bateria prova, na sessão da COZINHA, que a busca não oferece "Empresa" — uma segunda
  lista seria o caminho natural para esse defeito nascer.
  ⚠️ **O alfinete é IRMÃO do link, nunca filho.** `<button>` dentro de `<a>` é HTML inválido:
  o navegador desmancha a árvore em silêncio e o leitor de tela anuncia um controle dentro do
  outro. A checagem `aside a button === 0` existe para isso.
  ⚠️ **Os atalhos são lidos no INICIALIZADOR do estado, não num `useEffect`** — e isso só é
  seguro porque o menu monta depois do `/auth/me` (a casca devolve `null` sem `eu`), então ele
  nunca participa da hidratação. Num efeito, eles apareceriam um quadro depois e empurrariam
  os grupos para baixo: exatamente o defeito do convite de instalação, logo acima nesta lista.
  ⚠️ **A busca não abre por cima de uma janela** (`haJanelaAberta()`, exportado de `ui.tsx`):
  com a janela de vincular produto aberta, um `Ctrl+K` distraído navegaria para outra tela e
  levaria junto o trabalho de dentro dela.
  ⚠️ **`.menu-raiz` deixou de existir.** Ela era o Início escrito como título de grupo, para
  ele não parecer um filho solto no topo; com ícone e sem indentação, a linha comum já diz o
  nível. ⚠️ E a barra do celular trocou os glifos de texto (◈ ▤ ❏ ☷) pelos mesmos ícones do
  menu — o Estoque da barra não parecia o Estoque da lateral, que é justamente a associação
  que a barra existe para criar.
  ⚠️ **E a bateria passou a rodar SEM cache de navegador** — descoberto ao mudar a largura da
  lateral. O perfil do Chrome é reaproveitado entre rodadas e, em desenvolvimento, o Next serve
  a folha de estilo sempre na MESMA URL enquanto o conteúdo dela muda: a rodada carregava o CSS
  da rodada anterior. Sem a classe nova, a grade virou UMA coluna, o menu (sticky, 100vh) passou
  a cobrir o conteúdo, e o clique no "Criar produto" — nas coordenadas certas — caiu no item
  "Painel de CMV". **A bateria acusou o cadastro de produto, que estava intacto.** 🔑 A lição
  tem a forma das outras desta lista: *CSS velho não falha, ele mente* — e o sintoma aparece
  a três telas de distância da causa. ⚠️ A mesma ilusão passou pela minha própria medição: a
  primeira conferência de "nenhum nome cortado" deu verde porque a lateral estava com 1440px
  de largura, e não com 276.
  ⚠️ **E a lateral foi de 240px para 276** (relatado no mesmo dia: *"alguns itens cortaram a
  descrição"*). O ícone e o alfinete comem largura: sobravam ~169px para o texto, e "Saldos e
  movimentos", "Exportação para o PDV" e "Papéis e permissões" não cabiam. **Nome de tela
  cortado obriga a pessoa a adivinhar o destino, que é o contrário do que um menu faz** — e a
  bateria agora abre todos os grupos e compara `scrollWidth` com `clientWidth` de cada nome,
  porque essa conta muda sozinha quando alguém acrescenta um ícone ou uma tela de nome longo.
  Protótipo aprovado antes de qualquer código: [`apresentacao/menu-prototipo.html`](../../../apresentacao/menu-prototipo.html)
  (os dois menus lado a lado, com contador de cliques).

- 🔑 **As peças de formulário foram redesenhadas** (15/09/2026, protótipo aprovado pelo dono:
  [`apresentacao/pecas-prototipo.html`](../../../apresentacao/pecas-prototipo.html) — os dois
  desenhos sobre a MESMA marcação, com as medidas da norma calculadas ao vivo na página).
  🔑 **O erro do campo passou a EXISTIR.** Ele não tinha onde morar: saía no balão flutuante do
  canto — longe do campo que o causou, sumindo em 6 segundos —, e quem digitava "doze" lia
  "quantidade inválida" do outro lado da tela e voltava a procurar qual dos quatro campos era.
  Agora `Campo` recebe `erro` e põe `aria-invalid` + `aria-describedby` **no controle, por
  clonagem**. ⚠️ Deixar essa ligação a cargo de cada tela seria deixar a cor e o anúncio livres
  para discordar — a pior forma de acessibilidade é a que parece pronta.
  ⚠️ **O balão do canto continua, e continua certo**: ele é para o que é da TELA ("produto
  criado", "falha ao carregar"). O que mudou foi parar de usá-lo para o que é de um campo.
  🔑 **O rótulo saiu do `.rotulo`.** Ele era a mesma classe do olho de seção, do `<th>` e da
  legenda de cartão — 10,5px, mono, MAIÚSCULAS, cinza —, e num formulário isso lê como etiqueta
  de arquivo, não como a pergunta que o campo faz. Virou `.rotulo-campo` (13,5px, caixa normal,
  cor do texto) em **39 lugares**. ⚠️ `.rotulo` continua certo onde nasceu; o que mudou foi
  parar de pedir a ele um trabalho que não era dele. ⚠️ **A bateria tinha 23 sondas que achavam
  campo por `span.rotulo`** — todas passaram a aceitar as duas classes, porque a pergunta delas
  sempre foi "existe um campo chamado X?", não "de que classe ele é".
  🔑 **O botão desabilitado era `opacity: .55`, e esse era o pior número da paleta**: branco
  sobre verde a **2,65:1**. O botão não ficava inativo, ficava ilegível — quem enxerga pouco não
  conseguia ler o que não podia fazer. Com cor própria (fundo `superficie2`, texto `suave`) dá
  **4,82:1** e continua obviamente inerte.
  🔑 **O botão que trabalha agora DIZ que trabalha** — `aria-busy` em **88 botões** que já se
  desabilitavam, e um giro desenhado em CSS no `::before`. ⚠️ **Pelo atributo, não por uma
  classe**: `aria-busy` já é o que o leitor de tela anuncia, e uma classe a mais para dizer a
  mesma coisa é uma chance a mais de as duas discordarem. ⚠️ A varredura só marcou os nomes que
  significam trabalho (`ocupado`, `salvando`, `enviando`…) — `somenteLeitura` e `bloqueado`
  desabilitam por PERMISSÃO, e botão parado não é botão ocupado.
  🔑 **Quatro variantes de botão, e não duas**: `terciario` e `perigo` nasceram porque
  "estornar" e "excluir" eram LINKS DE TEXTO, com a mesma forma de "ver detalhes". ⚠️ O de
  perigo não é vermelho cheio: botão sólido vermelho atrai o clique justamente onde ele não
  deve ser atraído.
  ⚠️ **`.btn` teve de ir para `@layer components`** ao ganhar `display: inline-flex` (o gap
  entre o giro e o texto) — CSS sem camada vence a utilitária do Tailwind, e um `w-full` ou um
  `hidden` sobre um botão deixaria de valer. Efeito colateral bom: os cinco botões que
  escreviam `px-2.5 py-1` à mão viraram `.btn-pequeno`, que é a peça que faltava.
  ⚠️ **O `required` do navegador foi embora do cadastro de produto** (`noValidate` no `<form>`):
  ele mostra o balão cinza do Chrome — a mesma caixa que a casa já baniu do resto do sistema.
  A regra passou a ser nossa, a frase é nossa, e ela aparece embaixo do campo, com o foco indo
  para lá. O servidor continua sendo a guarda de verdade.
  ⚠️ **O interruptor (switch) do protótipo NÃO foi implementado, de propósito.** Ele promete
  efeito IMEDIATO, e todo booleano destas telas só vale depois do "Salvar" — um interruptor que
  não liga nada até alguém salvar é um controle que mente. A caixa de marcar está certa aqui.

- 🔑 **Aba é PERGUNTA, não gaveta — e o rótulo diz a pergunta** (16/09/2026, protótipo do
  painel de CMV aprovado pelo dono). A tela longa que empilha quatro listas obriga a rolar para
  descobrir o que existe; a mesma tela em abas responde "o que dá para perguntar aqui?" numa
  linha. O padrão é `<nav role="tablist">` com `<button role="tab" aria-selected>` e
  `min-h-[44px]` (dedo), borda inferior de 2px no ativo.
  ⚠️ **A aba só monta quando está aberta** (`{aba === "x" && <Componente/>}`): cada uma destas
  busca a própria rota, e montar as sete de uma vez faria sete chamadas para mostrar uma.
  ⚠️ **O rótulo acompanha o estado.** No CMV a aba se chama `Quebra por setor` e vira
  `Quebra por categoria` quando o eixo muda — aba que não acompanha mente sobre o que está na
  tela. A bateria cobra isso.
  ⚠️ **Decisão de RECORTE fica FORA das abas**, no cabeçalho: período, escopo e eixo valem para
  a tela inteira. Dentro de uma aba elas ficam escondidas de quem está em outra, e a pessoa
  muda o recorte sem saber que mudou o que as outras seis mostram.
  ⚠️ **A ordem da barra de filtros é a da leitura**: QUANDO (período pronto, depois datas
  soltas), ONDE (escopo, eixo) e só então o que fazer com isso (baixar, imprimir). Os botões
  vinham primeiro, e a pessoa escolhia o que baixar antes de escolher o que estava olhando.

- 🔑 **Gráfico de cinco retângulos se desenha à mão, em SVG** (`cmv/cascata.tsx`, 16/09/2026).
  Uma dependência de gráfico para isso pesaria mais que a tela inteira. ⚠️ **O `viewBox` reserva
  as bordas** para os rótulos de fora não serem cortados, e o `aria-label` traz a mesma conta em
  PALAVRAS — é o que o leitor de tela lê e é por onde a bateria prova que o desenho não saiu
  vazio. ⚠️ **O desenho não recalcula nada**: os valores vêm prontos da apuração. Um gráfico que
  soma por conta própria é a segunda versão da regra, e diverge na primeira correção.

- 🔑 **Filtro e botão na mesma fileira se confundem — o traço é o que separa** (16/09/2026,
  pedido do dono sobre o painel de CMV). Controle que muda o que a tela MOSTRA e botão que TIRA
  a tela de dentro do sistema são famílias diferentes, e alinhados com o mesmo `gap` eles leem
  como uma coisa só. O padrão é dois grupos num `flex`, o segundo com
  `border-l-2 border-linha2 pl-3`.
  ⚠️ **A cor é `linha2`, não `linha`.** Medido: `--color-linha` (#d8ded0) some contra o fundo
  do miolo — a classe estava no HTML e o traço simplesmente não aparecia.
  ⚠️ **E sem variante de breakpoint.** `sm:border-l`, `sm:border-linha2` e `sm:pl-4` não
  chegaram à folha (`border-left-width: 0px` no elemento medido, com 25 s de espera pelo
  rebuild), enquanto as mesmas utilitárias sem prefixo aplicam — inclusive uma inédita no
  projeto (`pl-5`), o que descarta "o Tailwind não regenera". Quando a fileira quebra, a
  barrinha abre a linha de baixo e continua dizendo "aqui começa outro grupo".
  ⚠️ **Nunca filtre elemento por `className.includes("border-l")`**: `border-linha2` contém
  esse pedaço. A checagem da bateria procura `border-l-2`.

- 🔑 **`<select>` com `value` FORA das `options` MENTE, e não avisa** (21/09/2026). O
  navegador exibe a primeira opção e o estado do React continua com o valor antigo: a tela
  mostra uma coisa e o POST manda outra. Custou uma rodada inteira da bateria — o formulário
  de catálogo mostrava `PDF`, mandava `PDV`, e o 422 do servidor falava de uma origem que
  ninguém tinha escolhido.
  ⚠️ **O padrão de um cadastro novo não se escreve na tela** quando a lista vem do servidor:
  `{ ...VAZIO, origem: op?.origens[0] }`. Uma sigla escrita ali é a segunda cópia da lista, e
  esta divergiu calada no primeiro dia.
  ⚠️ E o `value` do próprio `<select>` cai na primeira opção quando o estado ainda não tem
  uma válida (`f.origem ?? op?.origens[0] ?? ""`) — assim o que se vê e o que se manda são o
  mesmo.

- ⚠️ **O menu lateral se lê pelos HREFS, nunca pelo `innerText`.** Os grupos começam
  recolhidos, então o texto da lateral não traz os itens de dentro: uma checagem por texto
  passa trivialmente com o item presente E com o item ausente, e não prova nada. Os `<a>`
  existem no DOM mesmo com o grupo fechado, e a ORDEM deles é o que prova em qual grupo o
  item mora.

- 🔑 **`.grid-rolante`: o grid longo tem altura máxima e cabeçalho fixo** (21/09/2026, pedido
  do dono: *"quando tem scroll mas possui muitos itens, a visualização fica ruim, pois precisa
  ir até o fim do grid para ir para os últimos campos. Isto em todos os grid"*).
  ⚠️ **O problema, medido antes de mexer:** a barra de rolagem horizontal fica presa ao PÉ do
  grid, e o grid tem a altura de todas as linhas. Saldos ▸ Movimentos com 100 linhas tinha
  **9.842px de altura** e exigia descer **9.545px** para alcançar a barra. Fichas 7.609,
  Auditoria 5.083, Alertas 3.328. Depois: altura 630px e 333px de descida no pior caso.
  🔑 **`max-height: 70vh` põe a barra na base da ÁREA VISÍVEL**, que é onde ela serve — e, uma
  vez que o container rola, o `thead` pode ficar `sticky`, que resolve o outro problema da
  tabela longa: ler a vigésima linha sem saber que coluna é qual.
  ⚠️ **`overflow: auto` nos DOIS eixos, e é obrigatório.** Com `overflow-y: visible` o
  navegador converte `overflow-x` para `auto` e o `sticky` passa a se ancorar na JANELA, não no
  container — o cabeçalho sumiria ao rolar a página.
  ⚠️ **A borda do cabeçalho vira `box-shadow`.** Com `border-collapse: collapse` a borda
  pertence à tabela, não à célula: ao rolar ela fica para trás e o cabeçalho flutua sem linha,
  com as linhas passando coladas. E o fundo do `th` precisa ser opaco.
  ⚠️ **Grid curto não ganha caixa**: `max-height` só age quando o conteúdo passa dela.
  ⚠️ **Dentro de `Modal`, a altura máxima é anulada** (`.modal-miolo .grid-rolante`). A janela
  já é um scroller, e dois aninhados fazem a roda do mouse rolar a lista inteira antes de mover
  a janela — quem procura o botão de baixo não entende por quê.
  ⚠️ **Na impressão, as duas somem** (`overflow: visible`, `max-height: none`): um `70vh` no
  papel imprimiria só a primeira tela da lista e cortaria o resto, sem barra para denunciar.
  ⚠️ **Eram 76 `overflow-x-auto` em 54 arquivos, sem componente compartilhado.** A troca foi
  feita por script, só onde o `<div>` envolve uma `<table>` — a cascata do CMV é um SVG e um
  `<pre>` de código também usavam a classe, e altura máxima ali cortaria o desenho.

## `.lista-rolante` — cinco linhas à vista (22/09/2026)

🔑 **Pedido do dono:** *"colocar 5 e adicionar scroll"*, sobre as listas da tela inicial.

⚠️ **Não é o `.grid-rolante`.** Aquele é para TABELA, e o que ele resolve é o `thead` grudado
no topo enquanto se rola. Estas são listas (`<ul>`) sem cabeçalho para fixar, e o que elas
precisam é só de um teto de altura.

- 🔑 **`max-height: 13.125rem`, em `rem` e não em pixel.** São cinco linhas de `py-2.5` sobre
  texto de ~21px mais o filete de 1px: 5 × 42px ≈ 210px. ⚠️ Em pixel fixo, quem aumenta a
  fonte do navegador passa a ver a sexta linha pela metade — justamente quem já enxerga mal.
- ⚠️ **`overscroll-behavior: contain` não é detalhe.** Sem ele, chegar ao fim da lista com a
  roda do mouse continua rolando a PÁGINA atrás, e quem estava lendo as reservas é jogado para
  o fim da tela sem ter pedido.


## De quem é a tela: loja, empresa ou rede (1.3.71, 09/12/2026)
🔑 Pedido do dono (duas lojas no ar). Análise completa e próxima etapa em [`docs/escopo-por-loja.md`](../../escopo-por-loja.md).
- `web/lib/escopo.ts` classifica cada tela pelo CAMINHO (prefixo mais longo vence): `loja` (padrão), `empresa`,
  `rede`, `escolha`, `pessoal`. **Tela nova que não é da loja entra lá** — senão a faixa diz "só desta loja" mentindo.
- `components/faixa-escopo.tsx` no layout (só com 2+ lojas); `corDaLoja` dá uma cor por loja (matriz primeiro), a
  mesma na etiqueta `#seletor-loja` do topo. ⚠️ A 2ª cor é AZUL de propósito: âmbar é "atenção" no sistema.
- "Ver outra loja / rede" numa tela de consulta: API `seguranca.lojas_da_consulta(cur, ctx, lojas)` (`?lojas=` vazio,
  `todas` ou ids; cada um passa por `ve_unidade`) + `components/escolha-de-lojas.tsx` com `useEstadoNaUrl("lojas")`.
  O relatório recebe o mesmo `lojas` (filtro genérico em `exportacoes._Filtros`, resolvido em `_com_as_lojas` como
  `_lojas_escolhidas`). ⚠️ Só leitura: gravar segue em `unidade_atual`. Primeira tela: Métricas do app.
- **1.3.72**: Reservas ▸ Painel, Vales ▸ Emissão, Pedidos ▸ Lista e Fidelidade ▸ Painel com a mesma escolha; Vales ▸
  Uso só ganhou nota na faixa. 🔑 **Ação num item listado da rede age na loja DO ITEM** (`_loja_do_vale`,
  `_loja_do_pedido`: lê o `id_unidade`, confere `ve_unidade`, 404 se não), não na do seletor — senão o vale da Raiz
  dava "não encontrado" estando na Matriz. ⚠️ **Trocar `_unidade` por `lojas_da_consulta` perde a trava do módulo**
  (o 409 "Portal não ligado"): chamar `_unidade(cur, ctx)` antes. O smoke_painel_reservas pegou isso.
- Tela cujo padrão é a REDE (Fidelidade ▸ Painel): `padraoRede: true` em `escopo.ts` e `<EscolhaDeLojas vazio="rede">`
  — aí "" = rede e a loja atual vira o id explícito. Na API, sem `lojas` = rede para quem enxerga todas; quem só vê
  algumas recebe só as dele (`_lojas_do_painel`).
- Teste da API com dado real na matriz: comparar "rede = matriz + o que a suíte gravou na filial", nunca absolutos.
- Ação em item de outra loja: OU age na loja DO ITEM (vales, pedidos, etiquetas), OU a tela é SÓ PARA VER e a API
  segue travada na loja do seletor (contas a pagar, patrimônio) — aí o front esconde checkbox/ações/link e diz
  "troque o seletor". Nunca as duas metades: botão visível que dá 404.
- Regra de `escopo.ts` com `exato: true` quando a lista é de escolha mas as subpáginas não (`/patrimonio` × a ficha).
- Soma na rede que depende de configuração por loja (fluxo de caixa: taxas, previsão, contas fixas): calcular CADA loja
  com a regra dela e somar, nunca uma consulta só com `ANY`.
- Relatório: `_lojas_do_relatorio(cur, id_unidade, f)` devolve as lojas e a linha "Loja(s)" do resumo; a coluna Loja
  só entra na rede (a planilha de uma loja do Patrimônio volta pela importação, não pode mudar).
- Tela que é de UMA loja (agenda de reservas, abas por produto do CMV): aceita outra loja e recusa a rede com 422
  dizendo "escolha uma loja"; no front, `<EscolhaDeLojas comRede={false}>` ou a aba some na rede com um aviso.
- Cobertura: `api/tests/smoke_lojas_da_consulta.py` (54) e `web/scripts/verificar-escopo-lojas.mjs` (51), ambas com
  filial de teste desativada no fim.

## Armadilhas já pagas

- Componente `Aviso` renderiza `<p>`: não colocar dentro de outro `<p>` (erro de hidratação).

- **Paginação é o PADRÃO de todo grid** (25/08/2026): `components/paginacao.tsx` —
  `usePaginacao(nome, { padrao, filtros })` + `<Paginacao p={pag} rotulo="…" />`. O rodapé diz
  "1–20 de 2.183", deixa escolher **20, 50 ou 100** e **lembra a escolha** (localStorage, por
  lista: conferir estoque numa tela grande pede 100, o celular pede 20).
  ⚠️ **O corte é do SERVIDOR** — trazer tudo e fatiar no navegador só troca a mentira de lugar.
  ⚠️ **Trocar o filtro volta para a primeira página** (é o que `filtros:` faz): quem está na
  página 7 e digita uma busca cairia numa tela vazia sem nada explicando.
  ⚠️ A preferência é lida num **efeito**, não no estado inicial: o servidor renderiza a tela
  antes de existir `localStorage`, e valores diferentes dos dois lados quebram a hidratação.
  Aplicado em produtos, fornecedores, notas, saldos, razão, fichas, vendas, inventários,
  produções, auditoria, usuários e movimentação do CMV. **Fora, de propósito**: tabelas de
  apoio, lojas, papéis e tudo que é detalhe de UM registro (itens da nota, insumos da ficha) —
  são poucos por natureza, e rodapé de página em lista de três linhas é ruído.
  ⚠️ **A movimentação do CMV é a única que fatia no navegador**, porque o rodapé precisa somar
  TODAS as linhas para a identidade fechar — o relatório vem inteiro de propósito.

- ⚠️ **O total sai em consulta SEPARADA e só na primeira página** (`paginacao.pagina`). Medido
  com 400.000 movimentos no razão: página de 100 sem total **4 ms**, com `count(*) OVER ()`
  **388 ms** — a janela obriga o banco a materializar todas as linhas do filtro para depois
  cortar em 100. Virar a página não muda o total, então a conta roda no `offset = 0` e mais
  nada: 148 ms na primeira, **2 ms** nas seguintes. Quando o cabeçalho não vem, `api.listar`
  devolve `total: null` e `usePaginacao.setTotal` **guarda o que já tinha** — tratar nulo como
  zero apagaria o rodapé na página 2. Quem monta a consulta passa o SQL **sem LIMIT**: o total
  usa o mesmo texto e os mesmos parâmetros, e uma cópia do filtro escrita à mão divergiria no
  primeiro `WHERE` novo. As listas limitadas por natureza (fichas, inventários, usuários)
  continuam com `com_total` e `count(*) OVER ()`.

- 🔑 **"Guardar o que já tinha" pressupõe TER TIDO** (09/09/2026, relatado pelo dono: *"quando
  vou para a segunda ou terceira página adiante, ao entrar no produto e voltar para o grid, a
  parte de paginação some"*). Quem volta de um registro não teve: a tela é montada do ZERO. A
  página vem da URL (`?p=3`) — isso já funcionava —, mas o total não vem de lugar nenhum: a
  primeira busca já sai com `offset = 40`, o cabeçalho não vem por regra, o total fica em 0 e o
  rodapé se esconde inteiro. **E com ele some o caminho de volta para a página 2**: a lista fica
  presa naquela fatia, sem nada dizendo que existem outras.

  🔑 **A correção é `?com_total=1`**: quem não tem o total pede a contagem, mesmo fora da
  primeira página. **Quem sabe que precisa é o CLIENTE** — o servidor não tem como saber se
  aquela tela já viu o número antes —, e o custo só é pago quando falta, nunca a cada clique.

  ⚠️ **No backend o flag é lido por MIDDLEWARE** (`main._marcar_pedido_de_total` → um
  `ContextVar` que `paginacao.pagina` consulta), não por parâmetro de cada rota. São oito
  chamadas de `pagina()` em cinco routers; um parâmetro por endpoint seriam dezesseis lugares
  para acertar, e **a lista NOVA nasceria sem** — com o mesmo defeito e sem nada avisando. É a
  armadilha da lista de campos que já comeu a `marca` e depois o `custo_referencia` na fusão.
  O `ContextVar` é devolvido no `finally`: sem isso uma listagem herdaria o pedido da anterior e
  a contagem cara voltaria a rodar em toda virada de página, sem ninguém ver.

  ⚠️ **No front o pedido sai de `p.parametros`**, que TODA lista espalha na query — uma linha
  conserta as catorze e a lista nova nasce consertada. Repetir a condição em cada tela seria
  repeti-la errado numa delas.

  ⚠️ **Isto não vale para o `fator_compra`.** Mudar o fator de conversão NÃO reescreve custo
  nenhum, e não é defeito: todo custo guardado já é por unidade de estoque (razão, último preço
  do fornecedor e `custo_referencia`), e o fator só converte a QUANTIDADE da próxima nota. Quem
  mexe em custo gravado é a troca de UNIDADE (`troca_de_unidade`), porque aí o denominador muda.

- ⚠️ **Nada de `window.prompt`/`confirm`**: é a caixa do NAVEGADOR — fonte de sistema, botão
  em inglês, sem espaço para explicar o que a ação faz. O que não se desfaz pergunta pelo
  `Confirmacao` de `components/ui.tsx`, e o número que a ação usa fica num campo **na linha**,
  à vista antes do clique. Aplicado em: estornar movimento (razão e ajustes), estornar nota,
  fechar contagem, fechar e reabrir mês, cancelar venda e produzir da agenda.
  ⚠️ **Confirmação só onde mexe no razão ou fecha período.** Lançar a nota NÃO pergunta — a
  tela inteira é a conferência (itens, custos e destinos à vista) e um diálogo no caminho
  comum treina a clicar sem ler. Cancelar linha da agenda também não: é plano, não é razão.
  Cada diálogo diz **o que a ação faz**, não só "tem certeza".

- 🔑 **Imprimir a tela é um recurso de verdade, e o esqueleto atrapalhava** (16/09/2026). O
  padrão da casa é `window.print()` num botão marcado `nao-imprimir`, e `@media print` em
  `globals.css` some com menu, botões e o que for marcado. Só que o esqueleto do app é
  `lg:grid-cols-[276px_minmax(0,1fr)]`: **esconder o `aside` não tira a coluna dele**, e o
  conteúdo ia parar na faixa de 276px com as colunas da direita cortadas. Descoberto ao imprimir
  a folha da produção, onde sumia justamente a coluna "Total" — e **o papel não denuncia o corte
  como a tela denuncia, com a barra de rolagem**. A regra passou a desfazer a grade
  (`.esqueleto { display: block }`), soltar o `max-width` do miolo e tornar `.overflow-x-auto`
  visível.
  ⚠️ **`break-inside: avoid` no cartão inteiro é armadilha**: empurra lista longa para a página
  seguinte e corta quando ela não cabe em nenhuma. A unidade que não se parte é a LINHA
  (`.tabela tr`).
  ⚠️ **O que é dinheiro fica fora do papel quando a folha circula.** A da produção é passada de
  mão em mão na cozinha: o custo continua na tela, para quem tem a permissão, e sai da impressão.

- ⚠️ **`.campo` tem `width: 100%` FORA de camada, e ganha da utilitária do Tailwind.** Um
  `className="campo w-[92px]"` não estreita coisa nenhuma: medido, o campo ficou com os 326px da
  célula e a coluna virou a mais larga da tabela. A largura mora no **invólucro**
  (`<span className="block w-[96px]"><input className="campo …" /></span>`), que resolve pela
  cascata em vez de brigar com ela. ⚠️ O mesmo vale para `<select className="campo">`.

- 🔑 **CMV direto no menu; Vendas com Períodos e Documentos** (28/09/2026, pedido do dono:
  *"colocar o CMV diretamente no menu, criar um novo item com Vendas, e dentro Períodos e
  Documentos (atual Vendas)"*). O grupo "CMV" ficou com UM item (`/cmv`, nome "CMV") e vira
  item direto pela regra do `montarMenu`. O grupo novo "Vendas" tem **Períodos** (`/consumo`,
  mesmas chaves de antes) e **Documentos** (`/vendas`, a antiga tela "Vendas").
  ⚠️ **A Visão da rede foi para Administração**, ao lado de Lojas: dentro do grupo CMV, numa
  casa de duas lojas, ele voltaria a ser pasta de dois itens — o contrário do pedido.
  ⚠️ Rotas e chaves NÃO mudaram (atalho fixado e favorito de quem usa continuam valendo); só
  nome no menu e o rótulo de caminho das telas (`Vendas`, `Administração`). A bateria do
  navegador cobra a forma nova; o manual (`ajuda.html`) foi acertado junto.
  🔑 **E a ordem dos grupos é a do dono** (mesmo dia): *"Cadastro · Nota de Entrada · Vendas ·
  Estoque · CMV · Portal de Cliente · Etiquetas · Administração"*. É a ordem do array `MENU`
  em `lib/menu.ts` — grupo novo entra no lugar que o dono disser, não no fim.

- 🔑 **A tela inicial nova** (29/09/2026, pedido do dono: *"um protótipo de tela inicial mais
  limpa e que tenha todas as informações necessárias; talvez alguns dados podem ter colunas e não
  a linha toda"* → *"pode implementar conforme o protótipo"*, `apresentacao/inicio-prototipo.html`).
  Código em `web/app/(app)/_inicio/` (pasta privada: o `_` a tira do roteamento) — `faixa.tsx`,
  `periodo.tsx`, `atencao.tsx`, `listas.tsx`, `custo-e-casa.tsx`, `tipos.ts`; `page.tsx` só monta.
  Saíram `vendas-do-dia.tsx` e `pedidos-do-dia.tsx` (absorvidos pela faixa e pelas listas).
  - **A faixa "Hoje"**: vendas, faturado, ticket, pedidos em aberto, mesas e produção, em colunas
    (6 no computador, 3 no tablet, 2 no celular — `.faixa-hoje` em `globals.css`). As setas entre
    dias com venda FICARAM (pedido de 03/09): só as vendas navegam.
  - 🔑 **Faturado contra o MESMO dia da semana anterior** (`_dia_de_vendas.comparacao`), e ATÉ A
    MESMA HORA quando o dia é hoje — às 10h40, comparar com a terça passada inteira faria toda
    manhã parecer ruim.
  - 🔑 **Meta de food cost** (`parametros.meta_food_cost_pct`, migração 102, tela de Lojas): a marca
    na régua; acima da meta, o número e a régua ficam em alerta. Nula = sem marca.
  - **O período ao lado da atenção**; no celular a atenção sobe (`order-1`). A cobertura de ficha
    ficou DENTRO do cartão do período.
  - **Quem não vê dinheiro** (cozinha): a faixa perde vendas e ganha **Etiquetas** (vencidas ·
    vencem hoje, `inicio.etiquetas`), e a atenção divide a linha com "A casa" — sem buraco.
  - ⚠️ "Pedidos do site" na faixa mostra os EM ABERTO (`pedidos.inicio.abertos`): com o "para
    hoje", a tela dizia "0 · 1 a confirmar", que se lê como contradição.
  - ⚠️ Os valores do período em 18px: "R$ 1.142.446,49" em quatro colunas estourava (visto na foto
    da tela com a base de desenvolvimento).
  - Rótulos que mudaram (e a bateria acompanhou): "Valor total" → **Faturado**, "Precisa da sua
    atenção" → **Precisa de atenção**, "Parado na prateleira" → **Parado no estoque**.
  - Cobertura: `smoke_inicio.py` (9) e as checagens do Início na bateria do navegador.
  - 🔑 **O menu e a barra do topo, a partir do protótipo** (29/09/2026, relato do dono: *"o menu
    e a barra do topo ficaram diferentes do protótipo"*). ⚠️ No protótipo eles eram ESQUEMÁTICOS
    (sem ícones, sem atalhos, sem contagem). Perguntado item a item, o dono escolheu só:
    **tirar a contagem ao lado do grupo** do menu; na barra, **a loja como etiqueta à direita**
    (`.etiqueta-loja`; com várias lojas a etiqueta É o `<select aria-label="Loja">`) e
    **"atualizado às HH:MM"** (muda a cada navegação), **mantendo o menu do usuário**. Ícones,
    atalhos fixados e a marca no topo FICARAM. A etiqueta aparece também no celular — é o único
    lugar de trocar de loja ali.


- 🔑 **O Início de CADA UM** (1.3.10, 06/11/2026, pedido do dono: *"permitir configuração no
  dashboard, assim o usuário pode configurar a sua tela inicial como achar melhor, com os dados que
  preferir e a posição que preferir. Gravar isto por usuário"*). Sem migração: grava em
  `preferencias_usuario` (148), chave `painel:inicio`, `{versao, blocos: [{id, largura, oculto}],
  indicadores_ocultos}` (`_inicio/layout.ts`). Onze quadros; largura ⅓ ½ ⅔ inteira numa grade só
  de 12 colunas. "Personalizar" (`_inicio/personalizar.tsx`) põe moldura com puxador (arrastar), setas,
  largura e Ocultar; bandeja dos ocultos; Restaurar o padrão; nada grava antes de Salvar.
  - ⚠️ O layout diz o que a pessoa QUER ver, não o que PODE: quadro sem dado some ao desenhar, e
    `larguras` estica o último da linha para não sobrar buraco (é o que substituiu as regras de
    "sem dinheiro, a casa sobe para o lado da atenção").
  - ⚠️ Quadro novo nascido depois de alguém salvar entra no FIM, visível (`normalizar`).
  - ⚠️ `indicadores_ocultos` NULO = nunca escolheu: vale a regra antiga (etiquetas na faixa só de quem
    não vê dinheiro). Escolheu, vale exatamente o que marcou.
  - ⚠️ Enquanto edita, o conteúdo do quadro não recebe clique (`pointer-events-none`): cada número é
    link, e arrastar não pode navegar.
  - Perdeu-se de propósito o "atenção primeiro no celular": a ordem agora é a da pessoa.
- 🔑 **Valor grande ENCOLHE só quando não cabe** (`components/valor-que-cabe.tsx`, 1.3.10, pedido do
  dono: *"dependendo do monitor, o valor faturado e ticket médio do dashboard está estourando o
  quadrado"*). Nasce no tamanho cheio (26px na faixa, 21px no período) e reduz na proporção exata do
  que passou, medido de novo com `ResizeObserver`. ⚠️ Tentou-se antes fonte por largura do cartão
  (`cqi`): cabia, mas deixava "77" minúsculo em seis colunas. Cobertura: parte 1 de
  `verificar-inicio-personalizado.mjs` (1024 a 1920px).

## Atalhos de data: Hoje · Na semana · No mês · Todos · Escolher datas (10/12/2026, 1.3.88, sem migração)

Pedido do dono: *"em todos os relatorios que tem filtro por data colocar as opões hoje, na semana, no mês, todos ou
escolher datas"*, e (confirmado) **também nas telas** com filtro de data/período.
- 🔑 Um componente só: `components/atalhos-de-data.tsx` (`AtalhosDeData`, `janelas`, `atalhoAtual`, `hojeIso`). Fica
  AO LADO das duas datas, não no lugar: só preenche o "de"/"até" que a tela já tinha (URL, recarga, roteiros que
  digitam na data continuam valendo). "Escolher datas" acende quando o par não casa com atalho e abre o calendário
  do "de" (`idDe`, senão o primeiro `input[type=date]` do pai). Ids `<prefixo>-hoje|semana|mes|todos|escolher`.
- 🔑 Semana SEG–DOM (a do `date_trunc('week')`), mês 1–último, inteiros para frente (contas a vencer no mês).
- ⚠️ **"Todos" não é sempre o par vazio.** Nas listas vazio = sem limite (padrão). Onde vazio é OUTRA coisa, a tela
  passa `todos`: relatórios do catálogo (vazio = mês corrente em `_periodo`) usam `["2000-01-01", ""]` — o servidor
  tem `INICIO_DE_TUDO` e o `_intervalo` escreve "todas as datas, até …"; caixa (vazio = 14 dias) e conferência PDV
  (vazio = mês) idem; relatório do anúncio, atenção do Cardápio Vivo, indicadores da gôndola e relatório personalizado
  do BI usam `["2000-01-01", hoje]`.
- ⚠️ **Sem "Todos"** (`semTodos`) onde tudo não faz sentido: fluxo de caixa (dia a dia), painel do financeiro, vendas
  da rede e métricas do app (comparam com o mesmo número de dias antes). No catálogo é `SEM_TODOS` e o filtro
  `periodo` leva `todos: false`.
- Fora, de propósito: formulários com datas (vigência do vale, vencimento, publicação do catálogo, anúncio), ações
  (apagar medição do Cardápio Vivo, importar notas do Omie, revisar cancelados do PDV) e os painéis que já têm o
  seletor próprio Dia/Semana/Mês/Período com setas (vendas/painel, vendas/motivos, estoque/painel).
- O painel do financeiro perdeu o botão "Este mês" (virou o "No mês"); "Mês passado" ficou.

- 🔑 **(14/12/2026, 1.3.108) Voltar verde em TODO o sistema** (pedido do dono). Convertidos os que sobravam: relatório
  do anúncio e ficha do cliente das reservas (`<Voltar>`), "Volta para o calendário" na agenda, "Volta para a
  conferência" na leitura da plaqueta, "Volta para a contagem", "Volta para a entrada" (esqueci a senha) e "Volta para
  a escolha do tipo" (novo catálogo) — `link-voltar`. ⚠️ FICAM de fora, de propósito: o "Voltar" das janelas de
  confirmação (quer dizer "não fazer", ao lado do botão da ação), "Voltar à lista"/"Voltar ao padrão" (são AÇÕES) e as
  setas ‹ › de data e de página.

## Celular e tablet — etapa 1: as peças comuns (14/12/2026, 1.3.120)

🔑 **Pedido do dono:** *"campos, botão e grid não estão sendo bem compreendidos"* no celular e no
tablet. Análise com medição de 16 telas (390 e 820 px) e protótipo navegável no canvas
`https://claude.ai/artifact/GxPKJcQQWpVXygrX9PbQkm` (fonte e fotos em `.analise/mobile/`, fora do git).
O dono aprovou as 8 regras e mandou começar pela etapa 1 (peças comuns). Etapa 2 = telas do balcão
e da cozinha; etapa 3 = escritório + barra de baixo por papel.

Tudo no FIM de `globals.css` (bloco "Celular e tablet — etapa 1"), valendo só abaixo de `lg` ou com
`pointer: coarse` — **o computador não muda, e os ids não mudam** (os roteiros seguem achando tudo):
- **Toque**: `.btn-pequeno` 44 px, `.link-acao` 40 px, caixa de marcar/rádio 22 px com o dedo.
- **Cabeçalho** (`CabecalhoTela` ganhou a classe `acoes-tela`): sem o caminho abaixo de `sm`, título
  23 px, "saber mais" na linha do título, e os botões numa fileira que ROLA de lado.
- 🔑 **A ação principal desce**: o `btn-primario` dentro de `.acoes-tela` fica FIXO embaixo, na largura
  toda, acima da barra de navegação (`--base-acao`). É CSS no MESMO botão. ⚠️ Por isso: um só
  `btn-primario` por cabeçalho; e `main` ganha `padding-bottom: 12rem` com ele (`:has`).
  ⚠️ Cabeçalho escrito à mão (sem `CabecalhoTela`) não ganha nada disso — converter na etapa 2/3.
- **"Mais" vira folha de baixo** (`.menu-mais` fixo, itens de 52 px) com o fundo `.menu-mais-fundo`
  (elemento real no `MenuMais`, fecha no toque). ⚠️ Fixo de propósito: absoluto dentro da fileira
  que rola seria cortado pelo `overflow`.
- **Janela (`Modal`, classes `janela-fundo`/`janela`) e `Gaveta` (`gaveta-fundo`/`gaveta`) viram folha
  de baixo** abaixo de `sm`, botões de 48 px.
- **Etiqueta sem borda** (fundo claro, 12 px): borda + pílula é de botão (`.link-acao`). Era a raiz do
  "etiqueta parece botão e botão parece etiqueta".
- **`FaixaDeFiltros`** (`components/faixa-de-filtros.tsx`): tablist que no celular é UMA fileira com as
  `principais` (5) + "Mais situações" (folha com todas); a escolhida aparece sempre. ⚠️ A ORDEM das
  opções decide quais ficam à vista. Em Pedidos ▸ Lista.
- **`FiltrosRecolhidos`** (`components/filtros-recolhidos.tsx`): os filtros que não são do dia atrás de
  "Filtros · N" no celular; no computador o invólucro é `display: contents` (nada muda). Campos ficam
  montados (só escondidos). Em Produtos, Estoque ▸ Saldos e Pedidos ▸ Lista.
- **Lista em cartões** (`tabela-cartoes` + `grid-cartoes`): no celular cada linha vira cartão; `td
  data-titulo` (abre o item; o link se estica sobre o cartão), `td data-destaque` (o número grande à
  direita), `data-rotulo`, `data-largo`, `data-sem-pilula`. ⚠️ OPCIONAL por tabela: tabela de
  COMPARAR continua rolando (`.grid-rolante`). Em Pedidos ▸ Lista.
- **Painel de pedidos**: ações viraram botões com verbo ("Lançar no PDV", não "lançado no PDV"); o
  nome é link de texto; o som virou interruptor.

## Celular e tablet — etapa 2: balcão e cozinha (14/12/2026, 1.3.121)

O dono mandou seguir ("pode seguir, promover e seguir novamente sem questionar"). Peças novas no fim de
`globals.css` (bloco "etapa 2"):
- **`barra-acao`**: o botão que CONCLUI um formulário gruda no pé da tela abaixo de `lg` (sticky acima da
  barra de navegação). ⚠️ O fundo vai às bordas pela SOMBRA + `clip-path`, não por margem negativa
  (margem negativa fora de cartão criava rolagem de lado). Em Etiquetas (Imprimir) e Novo pedido (Salvar).
- **`linha-marcavel`**: a linha de checklist inteira é um `label` de 56 px (64 com o dedo), caixa de
  26–30 px. Na OS (`pedidos/producao/[id]`).
- **`link-estica`**: o link se estica sobre o pai `relative` — o cartão abre inteiro; o resto tocável
  do cartão leva `relative z-[1]`. No calendário da Produção.
- **`nao-desce`**: segura um `btn-primario` no cabeçalho (o Imprimir da OS — o trabalho ali é marcar).
  E só o PRIMEIRO primário de `.acoes-tela` desce (dois fixos se cobririam): no pedido, o Confirmar /
  Lançado no PDV.
- `.atalho-data` (Hoje, Na semana…) com 40 px no dedo.
Telas: detalhe do pedido (ações em `acoes-tela`, itens e títulos em cartões, botão "ligar" `tel:`),
OS (linha marcável), Produção (datas e situação em `FiltrosRecolhidos`, cartão que abre inteiro),
Etiquetas (`barra-acao`, nome do evento com hífen em vez de quebrar no meio), Inventário ▸ lista
(virou `CabecalhoTela`: "Nova contagem" desce), Inventário ▸ contagem (**Enter/"próximo" do teclado
grava e pula para o próximo produto**, `enterKeyHint="next"`; só nos campos da 1ª parcela).

## Celular e tablet — etapa 3: escritório e barra por papel (14/12/2026, 1.3.122)

- 🔑 **Barra de baixo por PERFIL** (`components/barra-navegacao.tsx`, `perfilDaBarra`): o perfil sai das
  PERMISSÕES, não do nome do papel (texto livre da casa). `gerencia` (compras.notas ou
  financeiro.pagar_ver): Início, Pedidos, Estoque, Compras, Reservas, Produção; `cozinha` (produz ou
  etiqueta e NÃO atende): Produção, Etiquetas, Contagem, Estoque, Início; `balcao` (o resto): Início,
  Pedidos, Reservas, Vales, Estoque… Ficam as 4 primeiras permitidas (e com o módulo ligado — `portal`
  = só com `reservas_ligado`), mais **"Mais"** (botão `#barra-navegacao-mais` que clica o ☰ e abre a
  gaveta). ⚠️ "Mais" é BOTÃO, não link: a bateria conta os `a` da barra. A tela simples (172) não muda.
- Abas em `faixa-filtros` (fileira que rola no celular): Contas a pagar, Contas a receber, Solicitações.
- `FiltrosRecolhidos`: Contas a pagar (categoria, atalhos e datas), Contas a receber (origem e datas),
  Notas de entrada (situação, origem, atalhos, datas e "só com item sem produto" — UM botão só:
  dois `FiltrosRecolhidos` na mesma linha dão dois "Filtros").
- Notas de entrada: as ações em `acoes-tela` (o Sincronizar desce).
- Estoque ▸ Saldos (por produto e por prateleira) em `tabela-cartoes`: produto no alto, saldo grande.

## Coluna de valor: título e valor à DIREITA, juntos (15/12/2026, 1.3.133)
🔑 Pedido do dono: *"temos muitos grids com valores que no computador as colunas estão desalinhadas, o título à
esquerda e o valor à direita"*. Causa: `.tabela th { text-align: left }` está FORA de camada em `globals.css`, e CSS
fora de camada vence os utilitários do Tailwind (em `@layer utilities`) — o `text-right` do `<th>` nunca valia, só o
do `<td>`. E a classe `num` (~450 células) nunca tinha sido definida.
- Agora `.tabela th/td.num` e `.tabela th/td.text-right` alinham à direita (`text-center` centraliza), logo depois
  da regra do `.tabela`; o celular (`.tabela-empilha`) vem depois e continua mandando lá.
- 🔑 **Coluna de número = `className="num"` no `<th>` E no `<td>`.** Título sem classe sobre valor à direita é o
  desalinho de volta (as Métricas do app eram assim e foram corrigidas).
- Só vale em `<table className="tabela">`; as poucas tabelas sem a classe (fluxo de caixa, locais do produto) usam o
  Tailwind direto e já estavam alinhadas.

## Tablet: a grade depende da largura que SOBRA, não da janela (1.4.05, 16/12/2026)
- 🔴 A partir de `lg` (1024px) o menu lateral aparece e toma 276px: num tablet deitado sobram ~630px. Grade que
  ganha colunas em `lg` (`lg:grid-cols-5/6`, `lg:grid-cols-[…_340px]`) fica MAIS apertada justo quando a janela cresce
  — a Ordem de compra tinha 9 colunas umas sobre as outras.
- Lista em colunas (subgrade, `COLUNAS_*`): embrulhar em `<div className="@container">` e trocar `md:`/`sm:` por
  `@min-[NNrem]:` (Ordem de compra 60rem, Notas/Vendas 46rem, Caixa 48rem). Abaixo disso, cartão.
- Cartões de indicador: `grid-cols-2 sm:grid-cols-[repeat(auto-fit,minmax(11rem,1fr))]` — cabe quantos couberem.
- Coluna lateral fixa (Início, Etiquetas): só a partir de `xl`.
- Conferência: no ar, iframe de 1024 e 800px em cada rota medindo `scrollWidth > clientWidth` (o Chrome maximizado
  não encolhe com resize_window).

## Esconder valores (1.4.07, 17/12/2026, melhoria #7)
- Olho no topo (`BotaoOcultarValores`, barra-superior) + `VigiaDeValores` na casca: um MutationObserver marca com
  `.valor-oculto` o elemento de todo texto com "R$"; `html[data-ocultar-valores]` borra. Tocar revela 5 s.
- ⚠️ Só acrescenta CLASSE, nunca parte nó de texto (o React atualizaria um nó fora da página). Escolha por aparelho
  (localStorage `botane.ocultar_valores`). Impressão sai com os valores. Valor sem "R$" (ex.: só número) não borra.

## Sem aviso de "isto mudou de lugar" (17/12/2026, 1.4.14, pedido do dono)
- 🔑 Quando um processo muda de tela, a tela antiga NÃO ganha aviso do tipo "agora fica em tal tela". O dono
  pediu a limpeza: a informação vira ruído depois da primeira semana. O caminho novo vai no Help (Novidades).
- Removidos: Ajustes ("Transferência entre locais agora fica em…"), Etiquetas ▸ Configuração (validade no cadastro),
  cadastro da loja (WhatsApp em Administração — os dois avisos), Catálogo ▸ Publicação ("Aparência e mesas ficam
  em…"); Reservas ▸ Configuração deixou de citar o caminho velho "Administração ▸ Empresa ▸ WhatsApp".
- Ficaram, de propósito: dicas que dizem DE ONDE VEM um dado usado na tela (ex.: Wi-Fi no cadastro da loja,
  chave da Anthropic em Integrações ▸ Tradução) e o cartão "Em outras telas" do App de reservas — não são mudança.
- Testes do navegador ajustados para exigir a AUSÊNCIA do aviso: verificar-operacional, verificar-whatsapps,
  verificar-whatsapp-unico.

## Layout 1.5 (17/12/2026, pedido do dono: "mais leve e bonito, sem cara de IA, sem perder a essência")
- Protótipo no canvas "Botané — app de reservas e novo layout do sistema" (fonte em `.analise/prototipo-ux/`).
- 🔑 Tudo pelas peças globais (`globals.css`), sem mexer em tela: papel CREME #f6f2ea (o do site), lateral bege
  #f1ece2, erva #24503a, linhas quentes; Figtree em controle/dado/prosa; **Lora** (`--font-titulo`) em `.titulo`,
  `.titulo-cartao`, na marca (`.marca-nome`, itálico) e em TODO `main h1, main h2` (regra sem camada, vence o
  `font-bold` das telas que escrevem o título com utilitárias). Contraste conferido: suave ≥ 4,98, linha2 ≥ 3,28.
- Transições: cartão e cabeçalho de tela surgem subindo 6px em 0,32s (`entra-suave`), botão afunda 2% ao toque;
  tudo some com "reduzir movimento".
- Site do cliente: só o corpo trocou (Nunito → Figtree). O título é a fonte DA CASA (Cardápio Vivo ▸ Aparência);
  na base local foi posta em LORA para validar — no ar, o dono escolhe lá.
- `verificar.mjs` (normas de UX) passou a esperar Figtree na célula e na prosa.
- 🔑 **1.5.01 — afinação** (dono: "não achei parecido com o protótipo, cara artificial"). A cor e a fonte não
  bastaram: o que dava cara de painel pronto eram os PESOS e as CAIXAS. Bloco "AFINAÇÃO" no fim do
  `globals.css`: negrito máximo 600 (`font-bold`/`font-extrabold`), título de tela 32px, h2 de cartão 20px,
  cartão sem sombra, faixa de números do Início num bloco só dividido por fios, menu com pontinho no lugar
  do ícone (ícone volta no menu recolhido) e seções em letra normal, `.link-acao` sem pílula (texto verde),
  cabeçalho de tabela sem faixa bege, `.rotulo` sem MAIÚSCULA espaçada, barra do topo no creme.
  "Precisa de atenção": linhas por fio e número colorido sem selo.
- 🔑 **1.5.02 — moldura, Início e agenda do protótipo** (dono: "coloca tudo igual ao protótipo").
  - **No computador não há barra no topo** (`useEhComputador`, `lib/midia.ts`, 1024px): marca com "GESTÃO",
    loja e botão de recolher no alto da lateral (`.lateral-topo`); a busca (`#menu-busca`) na lateral em todo
    tamanho; quem entrou no PÉ da lateral (`BarraSuperior variante="lateral"`, `#pe-lateral`), menu abrindo
    para cima, com estrela, olho, ajuda, sino e "atualizado às" numa linha acima. ⚠️ É hook e não CSS: as
    duas molduras têm os mesmos ids e buscam os alertas — montar as duas duplicaria. Celular igual a antes.
  - **Início**: data pequena em cima, "Bom dia, Fulano." em 40px; ações Pedir compra / Produzir / Lançar nota
    (por permissão; Painel de vendas e Nova análise saíram do cabeçalho). Ordem padrão: números, "Precisa de
    você" (ponto + assunto + botão com o `acao` do alerta) ao lado de "Reservas de hoje", "Produção do dia" em
    ladrilhos, o resto depois. Títulos FORA do cartão (`.secao-inicio`). Quem personalizou segue com a sua ordem.
  - **Agenda do dia**: modo padrão `dia` (`dia-com-detalhe.tsx`): reservas por turno (almoço < 15h, tarde < 18h,
    noite) e a escolhida num painel ao lado, com as MESMAS ações (`ADIANTE`); ‹ Hoje › num grupo; números numa
    linha. Linha do tempo e lista seguem nas abas (as suítes usam `modo=lista`).
- 🔑 **1.5.03 — o app do cliente do protótipo** (`site/index.html`, copiado para `web/public/portal/`).
  - Bloco "O APP DO PROTÓTIPO" no fim do `<style>`: fio quente no lugar da sombra, cantos 12–18px, peso ≤ 600, números
    (pessoas, dia) na serifada da casa, `.rot` em versalete pequeno (o protótipo usa).
  - **Reserva em DOIS passos** sem mudar a lógica: `data-passo` na tela, `.so-passo-1` (pessoas, dia, tempo, salão,
    horários — tudo que decide se HÁ mesa; o salão filtra horários, por isso fica no 1) e `.so-passo-2` (ocasião,
    observação, quem é). `#rodape-passo` preso embaixo com o resumo; `#continuar-passo` só anda com hora tocada E
    reserva online; `#confirmar` mora no rodapé e só aparece no passo 2. ⚠️ `buscarHorarios` agora ZERA a hora
    tocada (antes a hora velha ficava valendo com os botões desmarcados). Erro ao gravar volta ao passo 1.
    ⚠️ O voltar no passo 2 volta ao passo 1 (ouvinte em captura antes do `data-ir`).
  - **Ocasião** vai como `objetivo` (`ReservaDoSite.objetivo`, máx. 40) — o mesmo campo do balcão, já na agenda.
  - **Pronto**: "Mesa reservada." (ou "Pedido de reserva enviado." quando a casa confirma depois), comprovante em
    cartão (dia, R-id, chegada/pessoas/tempo, nome, ocasião, endereço) e "Como chegar" (`rotaAteACasa`). A rota
    devolve agora `id` e `objetivo`.
- 🔑 **1.5.04** (dono: "no menu um verdinho que se destaque um pouco mais, mas não demais; nome da empresa mais
  industrial"): texto do menu #2f4a3b, pontinhos sálvia #9fbca9, seções #4a6b57 (5,05 sobre a lateral), item aberto
  em #dce9df com o ponto verde e um halo leve. O NOME DA CASA (`.marca-nome`) passou a **Barlow Condensed 600 em
  caixa alta espaçada** (carregada no `layout.tsx`); a Lora fica só nos títulos. Na lateral, 19px para caber numa linha.
- 🔑 **1.5.07 — a identidade do SITE INSTITUCIONAL** (dono, 17/12: "o Botané já tem um site, botanedeliecafe.com.br —
  pegar alguns contextos dele, como fonte e cores"). Lido do próprio site (estilos calculados): **Asap** em tudo
  (títulos 500–700, corpo 400; o herói em caixa alta com 2px de espaçamento), **#005046** (verde-petróleo) em títulos
  e botões, **#F1F0E5** creme e **#E8EBDD** sálvia claro nas faixas, ilustrações em terracota **#E48058** / pêssego
  #F7BD96. No sistema: Lora, Figtree e Barlow SAÍRAM — `--font-*` todos Asap; erva #005046, papel #f3f2e9,
  lateral/superficie2 #e8ebdd, linha #e1e2d6, menu nos tons petróleo; títulos de tela e de cartão em 600 e
  VERDE (como no site); a marca em Asap caixa alta espaçada (14,5px na lateral, uma linha) e o "GESTÃO" em
  terracota escura **#b0502b** (4,64 — a #E48058 dá 2,48 e só serve de enfeite). Contrastes no comentário do bloco.
  App do cliente: corpo em Asap e, no tema claro, as cores do site como PADRÃO; a **Aparência da casa** (Cardápio
  Vivo) continua por cima — ganhou a opção **ASAP** (api `FONTES`, configuracao.tsx, cardapio-vivo.tsx e
  `FONTES_DA_CASA`). ⚠️ Base local trocada para ASAP; **no ar, a fonte e a cor do app são as que a casa escolheu em
  Aparência** — para o app ficar como o site, a casa escolhe "Asap" lá (ou limpa a cor principal).
- 🔑 **1.5.08 — mais do site institucional**: os **legumes em traço** (cenoura, morango, folha, espiral, beterraba)
  DESENHADOS aqui no espírito das ilustrações do site (que lá são PNG hospedados — não foram baixados): terracota
  #E48058 no traço, pêssego #F7BD96 no miolo, sempre `aria-hidden`. Moram em `web/components/ilustracoes.tsx` E,
  copiados, em `site/index.html` (procure "ILUSTRACOES") — mudou num, muda no outro. Usados no painel do LOGIN
  (agora verde-petróleo, frase em caixa alta espaçada, "comida de raiz" em pêssego), no pé do início do app e acima de
  "Mesa reservada.". App: lema "comida de raiz" sob o nome da casa (só no início; nome de marca, não se traduz) e o
  "Fale com a gente" no cartão pêssego bem arredondado dos depoimentos do site (só no tema claro).
- 🔑 **1.5.09 — UM salvar por tela, no topo E num rodapé fixo** (dono, 17/12: "o salvar no topo, mas no fim da página
  também — ou um rodapé fixo. Para todo o sistema. Só um salvar por página; tendo mais de um, separar por aba").
  `components/rodape-salvar.tsx`: `RodapeSalvar` (preso no pé enquanto se rola, acima da barra da versão e, no
  celular, da navegação; mostra "Alterações não salvas"/"Tudo salvo" quando a tela passa `alterado`) e `BotaoSalvar`
  (o do topo; `form="id"` quando fica fora do `<form>`). `components/abas-da-tela.tsx`: `AbasDaTela` +
  `useAbaDaTela` (aba na URL em `?parte=` — NÃO `aba`, que as listas já usam para situação).
  ⚠️ Comparar com o gravado tratando "" e null como iguais (senão apagar o que digitou deixa "não salvas").
  🔑 Dono (17/12, depois do piloto): **SÓ no rodapé — o Salvar do topo saiu**; validar celular e tablet; espalhar.
  🔑 **Partes que gravam por rota própria** (`components/partes-que-gravam.tsx`): a tela põe `PartesQueGravam` +
  `useRegistroDePartes`; cada parte chama `useParteQueGrava(id, alterada, salvar)` e, recebendo `true`, ESCONDE o
  botão dela. O Salvar do rodapé grava o principal e depois cada parte alterada. Usado no Produto (preço daqui,
  unidades, validades, códigos/conversão, descrição do código, kit, entrega) e na Precificação (taxas).
  ⚠️ O hook vai ANTES de qualquer `return` antecipado (a Precificação quebrou inteira por isso).
  Abas novas: Empresa (Dados / Custo centralizado / Arquivos sem dono) e Loja (Cadastro / Parâmetros de operação).
  Rodapé em: empresa, produto, fichas, perfil, usuários, pessoas, lojas, liberação, patrimônio (fora do form, com
  `form=`, senão no celular só aparecia depois de rolar), vales/[id], vales/site, precificação, fidelidade, portal
  (configurações e app), pedido novo, orçamento, nota digitada, etiquetas (modelo), PDV (padrões), WhatsApp e
  notificações, integrações (Omie, PDV, e-mail, tradução), cardápio vivo (configuração).
  FICAM DE FORA, de propósito: janelas (já têm o botão no pé), editores de LINHA (Cadastros, Salão e mesas, exceções,
  desconto por quantidade, perfis tributários) e AÇÕES que não são "salvar o formulário" (custo informado, histórico).
  Teste: `scripts/verificar-rodape-salvar.mjs` — celular 390, tablet 820, computador 1366: rodapé visível sem
  rolar, nada por cima do botão, sem rolagem lateral, um salvar só. Tela nova com formulário entra na lista dele.
- 🔑 **1.5.11 — código do produto só no computador** (dono, 17/12: "no mobile ou tablet, os campos Produto e demais
  que mostram o código junto com a descrição: mostrar só a descrição"). `rotuloProduto(codigo, nome)` e `rotuloDe(item)`
  em `components/busca-cadastro.tsx` devolvem "código · nome" só com `min-width: 1024px`; abaixo, só o nome. NUNCA
  montar `${codigo} · ${nome}` à mão num rótulo de campo — usar a função. Nas listas, o `<span>` do código leva
  `hidden lg:inline` (ou `hidden lg:block`). A busca segue achando pelo código.
  ⚠️ Decide quando o rótulo é MONTADO (ao escolher), não a cada desenho — o rótulo é comparado com o texto do campo.
  ⚠️ Puppeteer abre com 800px (faixa do tablet): teste que espere o código no campo tem de pôr viewport ≥ 1024.
  Fora de propósito: telas em que o código É o assunto (plaqueta, NCM/CEST, vínculos, códigos do PDV).
