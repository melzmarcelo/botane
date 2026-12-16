# Administrativo

> Empresa, lojas, parâmetros, integrações e usuários.
> Leia antes de mexer neste módulo.

## O que já existe

- `api/` FastAPI: `database.py` (pool, sessão em America/Sao_Paulo), `db_updater.py`
  (migrações por checksum — **todo script tem de ser idempotente**), `seguranca.py`
  (bcrypt, JWT, refresh rotativo com hash no banco, `requer_permissao`),
  `auditoria.py` (grava no MESMO cursor da operação e filtra senha/credencial).

- `web/` Next.js 16 (App Router): `lib/api.ts` (cliente único, renova o token sozinho),
  `lib/sessao.tsx` (contexto + `pode()`), telas de início, empresa, lojas, usuários, papéis,
  auditoria e troca de senha.

- ⚠️ **Aba padrão escrita à mão abre na aba errada.** Tabelas de apoio abria em `"locais"`, que
  é a SEGUNDA da lista: entrar pelo menu caía nela com a primeira ali do lado, marcada como não
  escolhida. Agora o padrão é `ABAS.find(pode(chave))` — a primeira que a pessoa **pode ver**,
  que também resolve quem não tem permissão na primeira e caía numa aba vazia.

- Credenciais ficam cifradas (`services/segredos.py`, Fernet com chave derivada do
  `JWT_SECRET`) e **nunca voltam pela API** — só mascaradas. Trocar o `JWT_SECRET` invalida
  as credenciais guardadas.
- Integrações ▸ **Tradução** (29/09/2026): a chave da Anthropic que traduz o cardápio do site,
  mesmo molde do SMTP (serviço `ANTHROPIC`, da casa toda). A regra mora em
  [`catalogos.md`](catalogos.md).

- 🔑 **Em que loja cada pessoa trabalha** (31/08/2026, pedido do dono). O escopo por loja
  existe desde o **primeiro script**: `usuario_papeis.id_unidade`, nulo querendo dizer "todas".
  A tela de usuário mandava **sempre nulo**, com o comentário `// com uma loja só é o que faz
  sentido` — e fazia. Assim que a casa abriu a filial, todo mundo passou a enxergar as duas, e
  o `ve_unidade` que protege saldo, venda, inventário, remessa e apuração virou enfeite. É a
  mesma família do cadastro de loja: **o sistema sabia fazer e não oferecia isso a ninguém.**
  ⚠️ **O bloco "Onde trabalha" só aparece com mais de uma loja** — numa casa só a resposta é
  sempre "todas", e o campo seria um a mais para responder sempre igual.
  ⚠️ **As lojas oferecidas são as de QUEM ESTÁ CADASTRANDO** (`eu.unidades`, da sessão), não
  uma chamada a `/unidades` — que exigiria `admin.unidades` de quem só administra usuários. É
  também a lista certa: o servidor recusa dar acesso a loja que quem edita não enxerga, e
  oferecer o que vai levar 403 seria ensinar o erro.
  🔑 **Quem não enxerga a loja não põe ninguém dentro dela** (`_conferir_lojas`). Sem essa
  trava, um administrador escopado à filial criaria um usuário com acesso à matriz — dando a
  outra pessoa um alcance que ele mesmo não tem, que é o caminho clássico para escalar
  privilégio sem tocar em permissão nenhuma.
  🔑 **E ninguém encolhe o próprio alcance** (`_nao_encolher_o_proprio_alcance`): quem se
  lotasse só na filial perderia a matriz de vista — e a trava de cima o impediria de devolvê-la
  a si mesmo, porque ele já não a enxerga. Não é hipótese: é o primeiro erro de quem está
  configurando as lojas e testa em si. Mesma regra do `PUT /auth/me`, onde papel e loja ficam
  de fora.
  ⚠️ Loja **inexistente** estourava na chave estrangeira como 500 e loja **inativa** lotaria
  alguém numa casa fechada — 404 e 400 com frase.
  ⚠️ **A tela grava o produto cartesiano papéis × lojas**, que é como a tabela guarda. O modelo
  permite mais do que o formulário oferece — "Cozinha na matriz e Gerente na filial" —, e por
  isso ele **avisa quando o arranjo guardado é mais fino** (`arranjoMisto`): salvar por cima
  alargaria o acesso da pessoa sem ninguém pedir.
  ⚠️ **Ler o alcance é `any(id_unidade is None)`**, não "o primeiro vínculo": basta UM sem loja
  para valer em todas, e é assim que o servidor lê. `lojasDosVinculos` existe para a tela ler
  igual — duas leituras discordariam sobre o alcance da mesma pessoa.
  ⚠️ E a lista de usuários **de-duplica o papel**: com duas lojas, o mesmo papel vem uma vez por
  loja e a coluna mostrava "Cozinha, Cozinha".

- 🔑 **De que SETOR cada pessoa cuida** (`usuario_setores`, migração 052, cadastro de usuário
  ▸ "De que setor cuida", 03/09/2026, pedido do dono).
  🔑 **A tabela existia desde o script 004 e NUNCA foi lida por nada.** O comentário dela dizia
  "Restrição por setor (o ajudante conta só a área dele). Sem linha = sem limite." — e ficou
  vazia: nenhuma tela oferecia o campo, nenhum endpoint a consultava. É literalmente a mesma
  história de `usuario_papeis.id_unidade`, que também esperou a tela aparecer: **o sistema sabia
  fazer e não oferecia isso a ninguém.** Por isso a migração 052 não cria nada — só acrescenta o
  índice que faltava e registra o dia em que a tabela passou a valer.
  ⚠️ **Lista VAZIA quer dizer TODOS**, como o 004 já dizia — a mesma convenção da loja
  (`id_unidade` nulo) e da escala do inventário. É o que faz o deploy não tirar nada de ninguém:
  quem está cadastrado hoje continua vendo o que via.
  ⚠️ **`todos_setores` é a resposta, não o tamanho da lista.** Com ele ligado, `/auth/me` devolve
  a lista **cheia** (todos os ativos) — é ela que o formulário oferece para marcar, e um
  administrador com lista vazia não teria o que oferecer a ninguém. Deduzir "todos" de uma lista
  vazia faria tela e servidor discordarem exatamente no caso comum.
  ⚠️ **Nulo NÃO é lista vazia no `UsuarioUpdate`**: nulo é "não mexi nos setores" — é o que uma
  tela antiga manda — e vazio é a escolha explícita de "todos". Tratá-los igual faria qualquer
  PUT antigo apagar em silêncio a restrição que alguém acabou de configurar. A suíte cobra os
  dois caminhos.
  ⚠️ **Isto NÃO é permissão, e a tela DIZ isso.** A permissão diz o que a pessoa sabe fazer
  (`producao.agenda`); o setor diz de que parte da casa ela cuida. Quem lesse "só estes setores"
  como bloqueio deixaria de configurar o papel — e a pessoa continuaria abrindo as telas pelo
  menu. Misturar os dois obrigaria a criar um papel por setor ("Cozinha da Confeitaria",
  "Cozinha do Bar") e a repetir cada mudança de permissão em todos eles.
  ⚠️ **O alcance é o do PAINEL e o da agenda, não o do sistema inteiro** (decisão do dono).
  Transformar setor em escopo global, como a loja é, tiraria do ar no instante do deploy telas
  que a pessoa usa hoje.
  🔑 **As mesmas duas travas da loja**: quem não cuida do setor não põe ninguém nele, e ninguém
  encolhe o próprio alcance — quem se restringisse perderia os outros de vista, e a primeira
  trava o impediria de devolvê-los a si mesmo.
  ⚠️ **Só setores ATIVOS contam** ao montar o contexto: um setor desativado que continuasse na
  lista deixaria a pessoa restrita a um lugar que não existe mais, e o sintoma seria um painel
  vazio sem explicação. Desativar o último setor de alguém a devolve a "todos".
  ⚠️ **`DELETE /setores` APAGA o setor que nunca foi usado** e só desativa o que tem produto —
  a suíte precisa prender um produto ao setor antes de desativá-lo, senão a recusa volta como
  404 "não encontrado", que é outra afirmação.
  Coberto por `tests/smoke_setor_do_usuario.py` (29 checagens) e pelo bloco `10g` do
  `verificar.mjs`.

- 🔑 **Contar e MONTAR a contagem viraram permissões diferentes** (migração 045, 30/08/2026).
  `estoque.inventario` dava as duas coisas: quem ia à prateleira contar podia abrir contagem
  nova, escolher o recorte e cancelar a dos outros. A chave nova é **`estoque.inventario_criar`**
  (abrir, configurar, renomear, cancelar); a antiga ficou sendo **contar**.
  ⚠️ **A chave NOVA é a de criar, não a de contar** — e a escolha não é estética. Invertê-la
  faria todo mundo que hoje conta parar de contar no instante do deploy, até alguém
  reconfigurar os papéis. A migração dá a chave nova a quem já tinha a antiga: **ninguém perde
  o que já fazia**.
  🔑 **E cada contagem diz quem conta** (`inventario_contadores`). ⚠️ **Lista vazia quer dizer
  "qualquer um com a permissão"** — é o comportamento de sempre, e é o que faz as contagens
  antigas continuarem valendo sem ninguém reconfigurar nada.
  ⚠️ **Não é permissão, é ESCALA.** A permissão diz o que a pessoa sabe fazer; a lista diz quem
  está no turno de hoje. Misturar as duas obrigaria a mexer em papel toda vez que a equipe do
  dia mudasse — e a desfazer amanhã. Quem pode CRIAR passa por cima da escala: ficar de fora da
  própria contagem seria trava sem propósito.
  ⚠️ **Quem só conta VÊ só o que pode contar.** Mostrar a lista inteira seria oferecer contagens
  que a pessoa abre e não consegue preencher — o 403 chegaria no primeiro número digitado,
  depois da caminhada até a prateleira. E a escala aparece no cabeçalho da contagem, para quem
  não consegue digitar saber por quê sem perguntar a ninguém.
  ⚠️ **A listagem de inventários não filtrava por LOJA** — com duas, a contagem de uma
  apareceria na tela da outra. Mesma correção que a de vendas já precisou.
  ⚠️ **E a checagem da "contagem cega" pegava a ÚLTIMA caixinha da página** — o cartão novo
  "Quem vai contar" passou a ter caixinhas depois dela, e o teste media a escala de uma pessoa.
  Achar por RÓTULO, nunca por posição: é a armadilha do "primeiro elemento que casa", pela
  outra ponta.

- 🔑 **A casca do sistema: barra superior, menu do usuário e rodapé com a VERSÃO**
  (30/08/2026). A marca à esquerda e, embaixo dela, em que LOJA se está — pequeno. À
  direita, o nome de quem entrou vira o controle, abrindo **Alertas · Ajuda · Perfil ·
  Alterar senha · Sair**.
  🔑 **O bloco do usuário saiu do pé do menu lateral.** Lá era texto com dois botões
  pequenos, e no celular — onde a gaveta nasce fechada — sair do sistema exigia abrir o
  menu e rolar até o fim. Canto superior direito é a convenção que a pessoa já traz.
  ⚠️ **A loja é legenda da EMPRESA, não item de menu**: no menu ela tinha o tamanho de um
  rótulo de seção e, no celular, só aparecia com a gaveta aberta — quem tem duas lojas não
  via em qual estava. Com mais de uma, o seletor fica no mesmo lugar onde a legenda estaria.
  ⚠️ **Alertas e Ajuda saíram do menu lateral**: são de QUEM está usando, não assunto do
  sistema como estoque ou compras. E o grupo "Operação" acabou — sobrando só o Início, o
  cabeçalho de grupo custava um clique para chegar à primeira tela. O Início virou item de
  PRIMEIRO nível e usa a tinta dos títulos de grupo; sem chevron, porque não abre nada.
  🔑 **A versão sai do `GET /saude`, nunca de constante compilada no front.** Uma constante
  diz o que foi COMPILADO; esta diz o que está NO AR — e é justamente quando os dois
  discordam que alguém precisa do número. Mesma razão da `impressao`. **`1.1.xx`: o `xx`
  conta PROMOÇÕES**, não commits — é o número que a pessoa lê no rodapé e repete ao pedir
  ajuda. Subir a `VERSAO` em `api/main.py` virou passo do roteiro em `docs/deploy.md`.
  ⚠️ **Falha ao ler a versão não mostra nada** — nem "erro", nem "—": o rodapé é decoração
  informativa, e um aviso ali assustaria por algo que não impede nada.
  🔑 **`PUT /auth/me`** (nome e telefone) **não exige permissão de administrador, e não
  pode**: todo mundo que entra tem um cadastro, e quem digitou o próprio nome errado não vai
  abrir chamado. O que protege é o ESCOPO — o `id` vem do TOKEN, nunca do corpo.
  ⚠️ **E-mail fica FORA**: é a identidade de quem entra, e trocá-lo derrubaria o login da
  própria pessoa no instante seguinte. Papel e loja idem — quem se dá permissão não tem
  permissão nenhuma.
  🔑 **Entrar RECOLHE o menu**, e o padrão passou a ser recolhido para todos os grupos —
  inclusive o da tela aberta, que se expandia sozinho. O efeito era um menu que ia abrindo
  grupos conforme se navegava até não caber na altura da tela. Quem diz "você está aqui" é a
  cor do título. O `login` limpa `botane.menu`: a preferência é da SESSÃO de trabalho, não
  da máquina.
  🔑 **O menu era SERIF.** `font-corpo` (Newsreader) é a fonte do texto que se LÊ; navegação
  se percorre com o olho, item a item. E metade dele já estava certa sem ninguém notar: o
  `<button>` do grupo pegava a `font-display` pela regra de base, o `<a>` do item não — duas
  fontes na mesma lista. ⚠️ `.menu-grupo`, `.menu-item` e `.menu-raiz` vão em
  `@layer components` porque definem `display` (a mesma nota do `.campo`).
  ⚠️ **Item ativo é pílula COM BARRA à esquerda** (`::before`, para não empurrar o texto):
  só o fundo se perdia entre seis títulos de grupo recolhidos.

- **Recuperação de senha** (19/08/2026): `services/senhas.py` (token de 32 bytes, só o sha256
  no banco, 30 min, **uso único**, pedido novo mata o anterior; redefinir **revoga todas as
  sessões**), `services/email.py` + `routers/email_config.py` (SMTP em `integracoes`, senha
  cifrada e mascarada). ⚠️ A tela pública responde **a mesma frase** para e-mail cadastrado e
  inventado — senão vira verificador de quem trabalha na casa; o motivo real vai só para a
  auditoria. Sem SMTP o sistema **não para**: grava o `.eml` em `api/arquivos/emails/` e o
  admin entrega o link pela tela de Usuários (`POST /usuarios/{id}/recuperar-senha` devolve o
  link — é o único lugar onde ele aparece).
  🔴 **O SMTP nunca conversa com transação aberta** (1.3.15, 11/11/2026): `email.preparar(cur,
  …)` lê a configuração e monta; `email.despachar(cfg, msg)` envia SEM banco, depois do `with`.
  Antes era um `enviar(cur, …)` só, e cada pedido público prendia uma conexão do pool por até
  20 s — SMTP mal configurado + alguns pedidos = sistema inteiro fora. Na rota pública o envio
  vai em `BackgroundTasks` (resposta na hora, sem denunciar pelo TEMPO quem tem cadastro; falha
  vira `recuperacao_falhou` na auditoria). Na tela de Usuários, o token é gravado ANTES do envio
  e a falha volta como `modo = "falhou"` com o link — antes o 502 desfazia o token. E o 502 do
  botão de teste sai depois do `with`, senão desfazia o `ultimo_status = 'ERRO'`. `smoke_senha` §9b.

- 🔑 **A lista de USUÁRIOS também pagina** — a base acumula um por rodada, porque usuário com
  histórico vira inativo em vez de sumir, e a checagem do link de recuperação acusava a tela de
  não oferecer o botão numa linha que ela nem mostrava. Mesma correção da lista de apoio:
  aumentar a página para 100 antes de procurar, que é o que uma pessoa faria.

- 🔑 **`JWT_SECRET` tinha padrão embutido e NADA o conferia** (11/09/2026, achado na varredura
  do módulo). `config.py` fazia `os.getenv("JWT_SECRET", "troque-este-valor-no-env")`, e nenhuma
  linha do sistema validava o valor.
  🔑 **Ele carrega duas coisas, e nenhuma é pequena.** Assina a sessão (`seguranca.token`),
  então quem conhece o valor **forja um token para qualquer usuário** — inclusive administrador,
  sem senha, sem login e sem deixar tentativa registrada. E deriva a chave que cifra as
  credenciais de integração (`services.segredos`), então com ele conhecido a cifra do Omie, do
  PDV e do SMTP deixa de proteger.
  🔑 **O precedente é da casa**: o primeiro deploy real subiu com o e-mail e a senha padrão do
  administrador porque as variáveis não foram definidas no painel — e nada avisou. A trava do
  admin nasceu daí; esta é a mesma lição aplicada ao segredo que protege todo o resto.
  ⚠️ **Roda em TODO start, e essa é a diferença para `garantir_admin`.** Aquela sai cedo quando
  já existe usuário (`if cur.fetchone()["n"]: return`), porque a senha do admin só é decidida na
  criação. O segredo pode ser esquecido numa migração de ambiente, num app novo, num restore —
  o risco não é só do primeiro dia.
  ⚠️ **Antes do `init_pool` e da migração**: sem segredo válido nada mais importa, e falhar
  cedo é mais barato que falhar depois de reescrever dado.
  ⚠️ **A frase diz o que está em jogo**, não "defina a variável": quem lê precisa entender por
  que largaria tudo para fazer isso agora. E traz o comando que gera um.
  ⚠️ **Com `DEBUG` ligado não há trava** — o desenvolvimento precisa subir sem `.env`, e é para
  isso que o padrão existe. Há também um mínimo de 24 caracteres, defensivo: o roteiro de deploy
  manda gerar 48 bytes.
  ⚠️ **Trocar o segredo depois torna ILEGÍVEIS as credenciais guardadas** (a chave Fernet deriva
  dele). O sistema já sabe distinguir isso de "não configurado" — `segredos.ilegivel()` —, então
  a tela diz o que houve em vez de mandar redigitar achando que foi erro de digitação.

- ⚠️ **A bateria de TELA bate na conta real do Omie quando o modo é `real`** (16/09/2026). A
  credencial voltou a estar configurada, e com ela `GET /omie/conferencia` e
  `/omie/custos-iniciais/previa` levam **~17 s cada** contra a conta do cliente — medido com a
  máquina livre. A fase de Integrações dava 30 s à conferência e caía por contenção; e a falha se
  espalhava, porque enquanto ela roda a tela fica `ocupado` e os botões ficam **desabilitados**,
  então o clique seguinte não acontece e o sintoma vira "o botão do custo inicial não está na
  tela". O orçamento subiu para 90 s, que é o que a prévia do custo já usava.
  🔑 **Para rodar a bateria, o modo `simulado` é o certo**: os mesmos endpoints respondem em
  0,0 s sobre as fixtures, e as duas rotas passam pelo mesmo código. Trocar o modo **preserva a
  credencial** (`app_key`/`app_secret` em branco mantêm o que está guardado), então voltar ao real
  é um clique — não é a perda documentada acima.
  ⚠️ E não é só tempo: cada rodada consumia cota da conta do cliente.

- 🔑 **Chave de acesso de MÁQUINA e o conector MCP do Claude** (migrações 074 e 075,
  19/09/2026, pedido do dono: "usar o Botané pelo Claude via MCP"). O conector mora NA API:
  `POST /mcp` (no ar, `https://sistema.botanedeliecafe.com.br/api/mcp`), cadastrado no
  claude.ai como conector personalizado, com login por OAuth. Só leitura.
  - `tokens_api` guarda **só o hash** (sha256, como o refresh). Duas origens: `manual`
    (gerada na tela de Usuários, valor `btn_…` mostrado UMA vez, validade 1 a 365 dias) e
    `oauth` (a pessoa conectou o Claude). Revogar não apaga: a linha diz quem usou e até quando.
  - 🔑 **A chave age COMO o usuário, nunca por cima dele.** `contexto_da_credencial` resolve a
    chave para um `id_usuario` e daí é o `Contexto` de sempre: papel, loja e setor valem
    igual. Usuário desativado leva as chaves junto (`carregar_contexto` recusa inativo).
  - 🔑 **O prefixo `btn_` escolhe a porta** antes de qualquer conta: JWT começa com `eyJ`.
  - 🔑 **Só leitura se decide num lugar só** (`contexto_da_credencial`, parâmetro `escreve`).
    `contexto_atual` passa o método HTTP; o `/mcp` passa `False`, porque é POST por protocolo
    mas só lê — e cada ferramenta vira um GET por dentro, que passa pela mesma conferência.
    Vale para toda rota que existe e para as que vão nascer.
    ⚠️ Nem as escritas "inofensivas" passam: chave vazada que troca a senha do dono toma a conta.
    ⚠️ **"Só leitura" é pelo método, então GET com efeito passa.** Varrido em 19/09: são
    benignos (auditoria das exportações, a linha de `parametros` criada na primeira leitura),
    EXCETO `GET /omie/conferencia`, `/conferencia-notas` e `/custos-iniciais/previa`, que chamam
    a conta real do Omie e **gastam cota**. As ferramentas do Claude não os chamam, mas a chave
    vale para qualquer GET — chave vazada de quem tem `integracao.omie` gastaria cota. GET novo
    que escreva ou chame fora tem de entrar nesta lista.
  - 🔑 **Chave não gere chave, nem para LISTAR** (`_so_por_login` / `_eu_por_login`, olham
    `ctx.id_token`). Uma chave que criasse outra ficaria imortal.
  - 🔑 **As travas de loja do cadastro, pela outra ponta** (`_conferir_alcance`): ninguém gera
    chave para quem enxerga loja que ele mesmo não enxerga. ⚠️ O alcance do alvo é lido direto
    de `usuario_papeis`: `carregar_contexto` dá 403 para inativo, e a lista das chaves de quem
    foi desativado deixava de abrir.
  - ⚠️ `ultimo_uso_em` grava com **resolução de 1 minuto**; revogada, vencida e inexistente dão
    **a mesma frase** (401).
  - **O `/mcp` (`routers/mcp.py`) é escrito À MÃO, sem o SDK `mcp`.** O SDK puxa `uvicorn`,
    `starlette` e `pydantic` mais novos que os presos no `requirements.txt`. Um servidor só de
    ferramentas precisa de pouco: JSON-RPC em POST, resposta JSON, `initialize`/`ping`/
    `tools/list`/`tools/call`. **Sem sessão** (`Mcp-Session-Id`): nada a perder quando o
    contêiner reinicia. Erro de ferramenta volta como resultado com `isError` (o modelo lê e se
    corrige); ferramenta inexistente é erro de protocolo.
  - 🔑 **As ferramentas são rotas que JÁ EXISTEM, chamadas por dentro**
    (`services/mcp_ferramentas.py`, `httpx.ASGITransport` sobre o próprio app, com a chave de
    quem pediu). Permissão, loja (`id_loja` → `X-Unidade`) e setor são os da tela. Ferramenta
    nova = uma entrada em `FERRAMENTAS`. São **80** (26/09/2026) — 64 de leitura e 16 de gravação —, cobrindo produtos, fichas,
    estoque, produção, inventário, remessas, compras, vendas, consumo, pessoas, tabelas de
    apoio, CMV, reservas, empresa e auditoria. ⚠️ **O caminho da rota é escrito à mão na
    tabela, e caminho errado só aparece quando alguém chama** — foi o que aconteceu com a
    auditoria (`/historico`, que não existe: o router é `/auditoria`). Por isso a suíte chama
    TODAS: 403 e 409 são resposta de negócio, 404 é defeito. ⚠️ Só inteiro entra no caminho (`{id_produto}`):
    string ali abriria `../` para outra rota.
  - 🔑 **OAuth 2.1 à mão** (`services/oauth.py`, `routers/oauth.py`): registro dinâmico aberto
    (RFC 7591; só https, ou http em localhost), PKCE **S256 obrigatório**, código de uso único
    queimado ANTES de conferir o verificador (errar não dá segunda chance), `iss` na volta
    (RFC 9207), revogação (RFC 7009). Cliente ou `redirect_uri` inválidos **nunca
    redirecionam** — erro na página, senão vira redirecionador aberto. A página de login não
    abre em moldura (clickjacking).
  - 🔑 **Uma linha por CONEXÃO, rotacionada no lugar**: a chave vive 1 h e a renovação
    (`btr_…`, 30 dias deslizantes) troca `token_hash` e `refresh_hash` na MESMA linha. Uma linha
    por renovação encheria a tela de 24 revogadas por dia. Por isso a tela lê **`vence_em`**
    (`coalesce(refresh_expira_em, expira_em)`) e não `expira_em`, que pintaria de "vencida" toda
    conexão parada há uma hora.
  - 🔑 **Descoberta pela RAIZ do domínio.** O claude.ai lê
    `/.well-known/oauth-protected-resource/api/mcp` e `/.well-known/oauth-authorization-server`
    — sem `/api`. O `app.yaml` manda esses dois caminhos para a API com
    `preserve_path_prefix: true`; sem isso cairiam no Next (404 em HTML). O emissor é a ORIGEM
    (sem `/api`), e tudo sai de `API_URL_PUBLICA` — a API não tem como deduzir o `/api`, que o
    App Platform tira antes de repassar.
  - 🔑 **Permissão nova `integracao.claude`**: conectar o Claude é levar dados da casa para a
    conta da pessoa num serviço de IA — decisão do dono, papel a papel. Nasce só com quem tem
    `admin.usuarios`. Exigida na autorização E em todo `POST /mcp` (tirar a permissão corta as
    conexões já feitas). ⚠️ Na página, a permissão é conferida ANTES da troca obrigatória de
    senha: é o "não" definitivo.
  - Tela: `components/chaves-de-acesso.tsx` com uma `FonteDeChaves` (`lib/tokens-api.ts`) — no
    cadastro do usuário (admin, gera chave) e em **Perfil ▸ Claude** (a pessoa vê o endereço do
    conector e desconecta pelo `/auth/me/tokens`). ⚠️ O cartão da chave recém-criada é
    `div.aviso`, não `<Aviso>`: o `Aviso` é `<p>`, e botão dentro de parágrafo é erro de
    hidratação.
  - ⚠️ **A fase 1 foi um conector stdio (`conector_mcp/`) e saiu no mesmo dia**: dois catálogos
    de ferramentas, um em cada lado, divergiriam. O Claude Code usa a mesma URL:
    `claude mcp add --transport http botane <url>/mcp` (OAuth), ou com
    `--header "Authorization: Bearer btn_…"` (chave manual — o dono dela precisa de
    `integracao.claude`).
  - Cobertura: `smoke_tokens_api.py` (34), `smoke_conector_claude.py` (60: o fluxo do claude.ai
    passo a passo, sem biblioteca), `smoke_bloqueio_login.py` e o bloco `9a2` do
    `verificar.mjs`. Validado também com o **SDK oficial** (`mcp` 2.2.0) fazendo descoberta +
    registro + login + ferramentas contra a API local. ⚠️ O SDK 2.x mudou a API (`FastMCP` →
    `MCPServer`, atributos em snake_case); exemplo da internet quase sempre é da 1.x.
  - 🔑 **Gravação pelo Claude** (20/09/2026, pedido do dono; migração 077). Seis ferramentas:
    ligar item de nota a produto, ignorar item, criar produto do item, criar produto,
    corrigir produto e **lançar nota no estoque**. Todas passam pela MESMA rota da tela, com
    as mesmas recusas.
    🔑 **Duas portas para a escrita, e as duas exigem um "sim" explícito**: a chave gerada
    à MÃO em Usuários (`somente_leitura = false`), e — desde a migração 078 — a **caixa na
    página de entrada do claude.ai** ("Deixar o Claude alterar cadastros"), que nasce
    DESMARCADA. Chave que altera só para quem tem `integracao.claude` (a permissão é a
    mesma de conectar, por decisão do dono).
    ⚠️ **A segunda porta nasceu de topar na prática** (21/09/2026). No dia anterior o dono
    escolheu "só chave gerada pelo admin", e a conexão do claude.ai ficou sempre só
    leitura; quando ele foi juntar cadastros repetidos por lá, o Claude respondeu que o
    Botané *"só me oferece consultas"* — certo, e inútil para o trabalho que ele queria
    fazer. Lição: **quando a escrita mora numa porta e o trabalho mora na outra, o desenho
    não sobrevive ao primeiro uso.**
    ⚠️ **A escolha viaja no CÓDIGO de autorização** (`oauth_codigos.escrita`), não na
    sessão: entre a página e a troca por chave não há estado do lado de cá, e sem isso o
    "sim" se perderia no caminho. A renovação **preserva** (a linha é a mesma e
    `somente_leitura` não é tocado): renovar não amplia nem encolhe o que foi autorizado.
    ⚠️ **A frase acima da caixa teve de mudar junto**: ela dizia "não vai poder alterar
    nada", que virou mentira no instante em que a caixa apareceu logo abaixo.
    🔑 **Chave só de leitura nem VÊ as ferramentas que gravam** (`tools/list` filtra). É
    conforto, não segurança: quem barra é `contexto_da_credencial`, com 403 no POST de
    dentro. O valor está em não deixar o modelo propor ao usuário algo que vai falhar.
    ⚠️ **`destructiveHint` ligado em TUDO que grava**, inclusive no que "só corrige um
    campo": é o que faz o Claude perguntar antes. Nenhuma é idempotente.
    🔑 **O `atualizar_produto` edita TODO campo que o `PUT /produtos/{id}` aceita**
    (23/09/2026, pedido do dono: *"permitir a marcação de Controla Estoque. Pode liberar
    ajuste em todos os campos editáveis do produto."*). O `smoke_conector_claude` confere
    que `ProdutoUpdate.model_fields` ⊆ esquema da ferramenta — campo novo no PUT que não
    chegar ao conector derruba a suíte.
    ⚠️ **Até ali a unidade de estoque e o fator de compra ficavam FORA** (20/09), porque
    trocá-los converte custo e saldo. Entraram porque a ROTA já não deixa a conversão
    passar calada: o salto de custo volta 409 com os dois números, e só
    `confirmar_troca_de_unidade` explícito grava — o mesmo vale para
    `confirmar_reativacao`. A descrição manda o Claude mostrar os números e só reenviar
    com o sim da pessoa. ⚠️ `fornecedores` SUBSTITUI a lista (o `Param` ganhou `itens`
    para descrever array). ⚠️ A FOTO continua fora: é multipart.
    ⚠️ **Só o que o modelo mandou vai no corpo** — o `PUT` de produto grava com
    `exclude_unset`, e mandar os não informados como nulo apagaria campo que ninguém pediu
    para apagar.
    🔑 **Fichas técnicas pelo Claude** (24/09/2026): criar, corrigir rascunho e abrir nova
    versão — homologar NÃO. A regra e o porquê moram em `producao.md` ("Fichas criadas pelo
    Claude"). O `Param` descreve arrays com `itens` (ingredientes, fornecedores).
    ⚠️ **`lancar_nota` entrou, `estornar` NÃO.** Lançar escreve no razão, que é append-only:
    desfazer é estornar, e o estorno fica na tela, com gente olhando. Dito ao dono; ele
    escolheu assim mesmo.
  - 🔑 **A auditoria diz POR ONDE veio a alteração** (`auditoria.origem`, migração 077):
    `claude` ou nulo (= a tela), com etiqueta "pelo Claude" na tela de Auditoria. A pergunta
    "o que o Claude fez ontem?" aparece justamente quando algo saiu errado; sem a coluna, a
    resposta seria cruzar horário com `ultimo_uso_em` da chave, à mão.
    🔑 **Quem marca é o MIDDLEWARE, pelo prefixo da credencial — e isso custou uma rodada.**
    A primeira versão marcava em `contexto_da_credencial`, que é SÍNCRONA: o FastAPI a roda
    numa thread com uma CÓPIA do contexto, e o `ContextVar` que ela grava morre com a
    thread. A auditoria saía sempre sem origem. **Regra de bolso: `ContextVar` que as rotas
    vão ler tem de ser posto ANTES de a requisição descer** — é onde o `pediram_o_total` já
    estava. ⚠️ E é reposto a cada requisição: sem o `reset`, uma chamada de chave deixaria a
    marca na tarefa e a requisição seguinte, de gente, sairia como se fosse do Claude.
  - 🔑 **Achar repetidos e fundi-los pelo Claude** (21/09/2026, pedido do dono: *"buscar
    pelo Claude os produtos iguais e vincular eles por lá"*): `produtos_duplicados` (nome
    idêntico, o mesmo sinal da tela), `previa_de_fusao` e `fundir_produtos`.
    ⚠️ **A prévia não é enfeite: fusão NÃO tem desfazer**, e é ela que diz com que nome
    fica, o que é completado e o que trava. A descrição da ferramenta manda chamá-la antes.
    ⚠️ **Quem SAI é o cadastro sem história** — o servidor recusa a direção invertida
    nomeando o que trava, e é o engano natural de quem olha dois nomes iguais.
    ⚠️ **A fusão em GRUPO (`/produtos/duplicados/fundir`) ficou de fora**: ela junta vários
    de uma vez sem prévia par a par, que é justamente a conferência que se quer aqui.
  - Cobertura da escrita: blocos `7c` (a chave de leitura não vê nem usa; a que altera grava;
    a auditoria marca) e `7d` (nota criada, conciliada, lançada e estornada, tudo pelo
    conector), `7e` (achar repetidos, prévia, fundir) e `7f` (a caixa do claude.ai: marcada
    grava, desmarcada não, e a renovação preserva) do `smoke_conector_claude.py`.
    ⚠️ A limpeza do `7f` revogava TODAS as conexões vivas e derrubava os blocos seguintes —
    agora acha a linha pelo **prefixo da chave**, não por "a primeira de escrita".

## O nome que aparece é o da CASA, do cadastro (05/10/2026)

🔑 **Pedido do dono:** o sistema nasceu para o Botané e passou a ser levado a outras casas do
ramo — *"dentro do sistema, não deixar nada fixo como botane, e sim pegar do cadastro de
empresa"*. O nome estava escrito em dezenas de lugares; cada um mostraria a marca de OUTRA
empresa ao cliente novo.

- **Duas palavras, e só duas.** *A casa* = nome fantasia (senão razão social) de Administração
  ▸ Empresa. *O sistema* = como o produto se chama quando o assunto é ele ("entre no sistema").
  ⚠️ O produto **ainda não tem nome próprio**: o genérico "Sistema de gestão" mora em DOIS
  lugares — `api/services/marca.py` (`SISTEMA`) e `web/lib/marca.ts` (`NOME_SISTEMA`). Nome
  escolhido, troca ali.
- **`GET /publico/marca`** (sem login): nome e logo, **e só isso** — é a porta de quem ainda não
  entrou. Alimenta o login, as telas de senha, o título/ícone da aba (`components/
  marca-na-aba.tsx`, como o `pintarOIcone` do site já fazia) e o manifesto do PWA.
- ⚠️ **`app/manifest.ts` virou dinâmico** (`force-dynamic`, busca a API no servidor com prazo de
  2,5 s e cai no genérico se falhar): o nome do app instalado é o da casa. Os ÍCONES do PWA
  continuam os PNG fixos (a xícara) — manifesto pede tamanhos exatos, e a logo cadastrada não
  tem tamanho garantido.
- ⚠️ **O login deixou de dizer "Gestão de custo · CMV"**: o sistema é inteiro, não um módulo.
- Na API saem do cadastro: página do conector Claude (`routers/oauth.py`), `serverInfo` e
  instruções do MCP, remetente e assuntos de e-mail, carimbo de CSV/PDF, prompt da tradução
  (casa + cidade). Quem fala com o CLIENTE da casa (site, WhatsApp, fidelidade) usa "Nossa
  casa" quando o cadastro está sem nome — nunca "Sistema de gestão".
- ⚠️ **Ficou de fora, de propósito:** as chaves de `localStorage` (`botane.access`,
  `botane.menu`…) — renomear derrubaria a sessão e as preferências de todo mundo; os comentários
  do código; o nome do repositório, do banco e do domínio. E `site/index.html` continua com o
  endereço da API e o `<title>` inicial do Botané: aquele arquivo é o site DE UMA casa, e casa
  nova ganha o dela.

## O produto e suas tabelas pelo Claude (26/09/2026)

🔑 **Pedido do dono:** *"liberar as opções do produto em tabelas periféricas, como onde o
produto está, para vincular mais de uma prateleira, unidades de conversão quando há produtos
vinculados, permitir desativar o produto."* Sete ferramentas novas, todas sobre a MESMA rota
da tela de produto (regra, trava e auditoria vêm junto):
- `locais_do_produto` / `incluir_local_do_produto` / `tirar_local_do_produto` —
  `/produtos/{id}/locais`. Por LOJA (`id_loja`); incluir não lança nada (linha zerada);
  tirar só com a prateleira vazia (409 com frase).
- `unidades_de_compra` / `gravar_unidades_de_compra` — `/produtos/{id}/unidades`. ⚠️ O
  PUT SUBSTITUI a tabela; a padrão vira `um_compra`/`fator_compra`.
- `converter_codigo_vinculado` — `PUT /produtos/{id}/codigos/conversao`: o código do
  produto que SAIU numa fusão entra como 1 unidade de estoque até alguém dizer o fator (o
  caso do açúcar de 500 g). Sistema e código vêm de `detalhe_produto.codigos_externos`.
- `desativar_produto` — `DELETE /produtos/{id}`. ⚠️ Já dava pelo `atualizar_produto`
  (`ativo: false`), mas escondido entre 40 campos; o Claude não achava. Reativar continua
  sendo `atualizar_produto` com `ativo: true` (passa pela trava do produto fundido).
- As `INSTRUCOES` do servidor diziam "acesso SÓ DE LEITURA" — mentira desde as ferramentas
  de gravação; agora dizem que grava só com chave que permite alterar, confirmando antes.
- Cobertura: bloco `7h` do `smoke_conector_claude.py`.

## Transferir e reprocessar pelo Claude (05/10/2026)

🔑 **Pedido do dono:** *"adicionar reprocessar e transferência ao conector"*. Depois da nota
6947 lançada com data retroativa, o acerto era reprocessar quatro produtos e devolver 6 KG a
uma prateleira — e o conector só sabia LER as duas coisas.
- `transferir_estoque` — `POST /estoque/transferencias`. Na mesma loja entra na hora; entre
  lojas vira remessa. Permissão `estoque.transferencias`, como na tela.
- `reprocessar_estoque` — `POST /estoque/reprocessar`. ⚠️ **Uma ferramenta só, com `aplicar`
  nascendo falso**: sem ele é a prévia e não grava. A descrição manda chamar a prévia, mostrar
  e só então aplicar. Duas ferramentas (prévia e aplicar) deixariam o Claude pular a primeira.
  ⚠️ **A prévia é POST, então só aparece para chave que altera** — mesmo sem gravar nada.
- ⚠️ **O reprocessamento RECUSA produto com movimento em duas prateleiras quando a loja usa
  custo único** (400 com a frase que manda ao Ajuste de custo). É regra do motor, não do
  conector: ele devolve a recusa com o motivo, e a suíte cobra isso.
- ⚠️ **Suíte que estoura no meio deixa a chave "Claude (suíte)" viva**, e a rodada seguinte
  falha em "continua sendo UMA linha" — longe da causa. Revogar a que sobrou resolve.
- Cobertura: fim do bloco `7c` do `smoke_conector_claude.py`.

## Armadilhas já pagas

- 🔑 **O bloqueio por tentativas de login NUNCA funcionou até 19/09/2026.** O `UPDATE
  tentativas_login` e o `raise` moravam no MESMO `with get_cursor()`, e `get_conn` faz
  **rollback** quando uma exceção atravessa o bloco: o contador voltava a zero a cada erro.
  Qualquer um podia tentar senhas sem limite. Achado ao escrever a página de autorização do
  Claude, que precisava da mesma trava. Agora mora em `seguranca.conferir_credenciais` (login e
  página do Claude), que grava a falha e levanta o erro DEPOIS do bloco.
  🔑 **Regra de bolso: escrita que precisa sobreviver a um erro não pode estar no mesmo
  `with get_cursor()` do `raise`.** Vale para qualquer contador, registro de tentativa ou log de
  recusa. Coberto por `tests/smoke_bloqueio_login.py`.
  ⚠️ Efeito esperado: no ar, cinco senhas erradas passam a travar a conta por
  `BLOQUEIO_MINUTOS` (15) — o desbloqueio é o botão em Usuários.

- 🔑 **A sessão caía no meio do uso, e a causa era o refresh ROTATIVO sem trava no cliente.**
  O antigo morre no instante em que o novo nasce; as telas disparam várias chamadas juntas
  (Integrações pede quatro), então, ao vencer o access, TODAS levavam 401 e todas chamavam
  `renovar()` com o **mesmo** refresh. A primeira rotacionava e revogava, as outras chegavam com
  token morto e caíam no `limparSessao()` — sessão encerrada sem ninguém ter feito nada errado.
  Duas defesas, em camadas diferentes: `renovacaoEmCurso` em `web/lib/api.ts` (uma renovação por
  vez, as demais esperam a MESMA promessa) e `REFRESH_GRACA_SEGUNDOS` no servidor, para o caso
  de duas ABAS — que a trava do front não cobre.
  ⚠️ **A graça vale só para token SUBSTITUÍDO por rotação** (`sessoes.substituida_em`), nunca
  para revogação explícita. A primeira versão olhava só `revogada_em`, que o **logout** também
  preenche: sair da conta deixava o refresh valendo mais 30 s. A suíte pegou. Sair vale na hora,
  sempre — assim como sessão derrubada pelo admin.

- 🔑 **Fechar o navegador não encerrava nada**: o token ia sempre para `localStorage` e o refresh
  valia 30 dias para todo mundo. Agora quem entra escolhe (`manter_conectado` no login):
  desmarcado → `sessionStorage` + refresh de `REFRESH_SESSAO_HORAS`; marcado → `localStorage` +
  os 30 dias de sempre.
  ⚠️ **O padrão é desmarcado**, e o servidor também trata a ausência do campo como sessão curta:
  a opção segura tem de ser a que vale para quem não escolheu — inclusive para cliente antigo.
  ⚠️ **`sessionStorage` é POR ABA**: abrir o sistema numa aba nova pede login de novo. É o preço
  de "fecha quando eu fechar o navegador", e é o que "manter conectado" resolve para quem
  prefere o contrário.
  ⚠️ **A rotação PRESERVA o modo** (`sessoes.persistente`, migração 038). Sem isso, renovar
  promoveria a sessão curta a 30 dias: a escolha da pessoa duraria até a primeira renovação e
  depois sumiria, sem nada avisando.
  ⚠️ **O front esquecer não é segurança.** Quem garante a promessa é a validade curta no
  servidor — token copiado não está preso ao navegador de ninguém.

- 🔑 **Credencial ILEGÍVEL e credencial AUSENTE davam a mesma resposta — e a diferença é tudo.**
  `JWT_SECRET` deriva a chave do Fernet; trocá-lo (ou subir a mesma base noutro ambiente) faz
  `segredos.decifrar` devolver `{}` em silêncio. O envio de e-mail saía com **senha vazia** e o
  servidor respondia *authentication failed* — que manda redigitar a senha, quando o que mudou
  foi a chave do ambiente. Aconteceu na produção em 28/08/2026, com `smtp.titan.email:465`.
  Agora existe `segredos.ilegivel(bruto)`: verdadeiro só quando **há** credencial guardada e a
  chave atual não a abre. `email.enviar` **para antes de conectar** (senão gasta uma tentativa
  de login num serviço que conta tentativa falha) e a tela de Integrações mostra o aviso sem
  precisar tentar enviar. ⚠️ Falso para credencial ausente: não configurar nada é estado normal,
  e avisar sobre ele seria alarme onde não há problema.
  ⚠️ **Vale para Omie e PDV também** — os três usam o mesmo `segredos`. Só o e-mail foi ligado.

- ⚠️ **Falha de e-mail agora vai para o LOG, não só para a tela.** O log da nuvem mostrava
  `POST /email/testar 502` e mais nada — o motivo ia para quem clicou, que quase nunca é quem lê
  o log. O `print` está em `email.entregar`, e não no router, porque são três chamadores e um
  deles é a recuperação de senha, **rota pública**: justamente a que ninguém está olhando quando
  falha. ⚠️ Servidor e porta entram na linha; usuário e senha **nunca**.

- 🔑 **`JSON.parse` antes de olhar `r.ok` transforma todo 5xx em erro de sintaxe.** Quem responde
  ao navegador não é só o FastAPI: o roteamento do App Platform responde HTML quando o app está
  reiniciando ou o tempo esgotou, e a tela dizia
  `Unexpected token '<', "<!DOCTYPE "... is not valid JSON` — engolindo o status real. Agora
  `corpoDaResposta` (em `web/lib/api.ts`) lê o corpo sem estourar e devolve frase útil. O
  `baixar()` já fazia certo; `pedir` e `login` não. ⚠️ No `login` era pior: HTML ali lê como
  **senha errada**.

- ⚠️ **O tamanho mínimo de senha mora em UM lugar**: `SENHA_MINIMA`, em `api/config.py` (hoje
  **6**), espelhado em `web/lib/senha.ts` para o `minLength` do input e a frase da dica. Estava
  escrito oito vezes, e com dois valores: 12 no start e 8 nos formulários — senha aceita na
  criação do administrador era recusada na troca obrigatória do primeiro acesso. A regra de
  verdade é a do servidor; o `minLength` só evita a viagem.

- ⚠️ **Marcador de configuração vira dado, e dado ruim não avisa.** O `ADMIN_EMAIL` do
  primeiro deploy subiu com o `DEFINA_NO_PAINEL` do `app.yaml` copiado tal e qual: passou pela
  guarda (não era o valor padrão, e a senha tinha 16 caracteres) e criou um administrador
  chamado `defina_no_painel`. A conta nasceu **morta** — `LoginRequest.email` é `EmailStr`, e o
  pedido morre com 422 antes de tocar o banco —, mas o log dizia "administrador criado" como em
  qualquer subida boa, e a única saída foi apagar a linha direto no Postgres. `garantir_admin`
  agora confere o e-mail com a **mesma regra do login** (`pydantic.validate_email`) e recusa o
  marcador como senha. Regra de bolso: **valor de configuração que vira registro no banco
  precisa passar pela validação de quem vai LER esse registro.**

- **`allowedDevOrigins` no `next.config.mjs`**: sem isso o dev server do Next devolve **403
  nos chunks** quando a página é aberta por `127.0.0.1` (ou pelo IP, no teste em celular).
  A tela renderiza, nunca hidrata, e o formulário vira submit nativo — parece bug de login.

- **`localStorage` é do domínio, não da aba**: no teste de navegador, logar como outro
  usuário em qualquer página troca a sessão de todas — voltar como admin antes de seguir.

- 🔑 **As notas de compra estão em `produtos/recebimentonfe`, NÃO em `produtos/notaentrada`**
  (24/08/2026). O segundo é o lançamento manual de nota do Omie: na conta do cliente tinha
  **uma** nota, de 2024, enquanto o recebimento de NF-e tinha **3.670**. Quem olhasse só o
  primeiro concluiria que a casa não compra nada. A varredura usa `ListarRecebimentos` para os
  cabeçalhos e `ConsultarRecebimento` (por `nIdReceb`) para os itens — a lista **não traz item
  nenhum**, e o detalhe só é pedido para nota que ainda não existe aqui: pedir o de todas
  custaria meia hora e a conta bloqueada. Mapeador: `recebimento_de_nfe` / `item_do_recebimento`.

- 🔑 **A conferência de estoque com o Omie NUNCA funcionou até 27/08/2026 — e o modo simulado
  dizia que sim.** `GET /omie/conferencia` sempre voltou "Tag [PAGINA] não faz parte da
  estrutura"; cada recusa gastava cota. Três erros empilhados, e o segundo é o pior:
  1. **`ListarPosEstoque` tem um dialeto SÓ DELE** (`DIALETO_POSICAO`): aceita `nPagina`,
     **recusa** `nRegistrosPorPagina` e quer `nRegPorPagina`; responde `nTotPaginas`/
     `nTotRegistros`. São **três** dialetos, não dois — e a lição não é o número: é que **o
     dialeto é por CHAMADA, não por módulo**. Uma chamada com um registro só diz qual é.
  2. **O mapeador lia `cCodigo` como `codigo_omie`.** `cCodigo` é o código da CASA registrado no
     Omie ("104304"); `codigo_omie` guarda o id de lá (`nCodProd`, "7302593753"). Nunca casava —
     e o sintoma seria uma **lista vazia**, que se lê como "está tudo certo". Mesma família do
     erro que ligou REDBULL a LIMÃO TAITY: ler o identificador errado não dá erro em lugar nenhum.
  3. **A comparação olhava só o custo médio.** Saldo diferente com custo igual é o caso mais
     comum de todos — a entrada lançada de um lado só.
  ⚠️ **E a fixture tinha sido escrita a partir da suposição errada** (`pagina`, `cCodigo`), então
  o simulado confirmava a suposição de quem a escreveu. **Fixture que copia o que se imagina não
  testa nada.** Agora ela copia a forma real, lida da conta do cliente.
  ⚠️ A resposta virou **objeto**, não lista: `conferidos`, `sem_cadastro_aqui`, `divergentes` e
  `truncado`. Lista sozinha não distingue "nenhuma divergência" de "nenhum produto comparado", e
  a tela mostra o resumo ANTES da tabela por isso. Medido na conta real: **1.987 produtos em
  ~17 s** (10 páginas de 200).

- ⚠️ **O Omie tem DOIS dialetos de paginação** (`cliente.DIALETO_PADRAO` e `DIALETO_HUNGARO`).
  Os módulos antigos falam `pagina`/`registros_por_pagina`; o recebimento exige
  `nPagina`/`nRegistrosPorPagina` e recusa o outro com "Tag [PAGINA] não faz parte da
  estrutura". Cada chamada recusada gasta cota — e cota gasta bloqueia a conta.

- **A busca das notas pode rodar sozinha** (`services/omie/agenda.py`, migração 033,
  26/08/2026): `MANUAL` (o padrão), `HORARIA` ou `DIARIA` numa hora escolhida, por loja, mais
  uma janela em dias opcional (nulo = a janela adaptativa de sempre). Nota que chega na sexta e
  ninguém busca até segunda é nota que não entrou no estoque — e o CMV do fim de semana sai com
  compra a menos.
  ⚠️ **O padrão é MANUAL e tem de continuar sendo.** Cada busca consome cota, e o Omie
  **bloqueia a integração inteira** de quem consome demais: ligar é decisão de quem paga a
  conta, não algo que uma migração liga sozinha. A tela avisa que "a cada hora" são 24 buscas
  por dia.
  ⚠️ **O relógio é `agenda_rodou_em`, não `ultima_sincronizacao`** — a segunda só avança quando
  alguma nota chega, e usá-la como relógio faria o agendador tentar de novo a cada minuto numa
  casa sem nota nova, que é a casa normal de domingo. Por isso ele avança **mesmo com erro**: o
  erro fica em `agenda_ultimo_erro`, à vista na tela, e a próxima tentativa é no horário
  seguinte. Repetir em cima de um bloqueio do Omie só o prolonga.
  ⚠️ A DIÁRIA dispara na hora escolhida **e só uma vez no dia**: sem a segunda condição ela
  rodaria a cada minuto durante os sessenta minutos daquela hora.
  ⚠️ **`pg_try_advisory_xact_lock` antes de olhar o relógio**: duas instâncias da API (ou o
  worker do `--reload` com um órfão) leriam a mesma linha vencida e gastariam cota em dobro.
  ⚠️ O laço vive no `lifespan` e sobe SEMPRE — quem decide é a configuração. Se ele só subisse
  havendo agenda, ligar exigiria reiniciar a API, e ninguém lembraria disso. A busca roda em
  `asyncio.to_thread`: o importador é síncrono e leva dezenas de segundos; no laço de eventos
  travaria a API inteira enquanto isso.

- ⚠️ **A janela da busca do Omie é adaptativa** (`importador.janela`): sem parâmetro, vai
  **desde a última sincronização com 7 dias de folga** — a folga existe porque nota emitida
  antes e lançada no Omie depois cairia fora se a janela começasse onde a anterior parou, e
  ninguém veria (o resultado seria "0 novas"). `desde=` faz a carga inicial do histórico;
  `dias=` fixa. O controle do que já veio continua sendo a **chave da NF-e**, nunca um
  marcador. `GET /omie/conferencia-notas` compara período a período e **nomeia** as notas que
  faltam — "0 novas" sozinho não distingue "nada mudou" de "passou batido".

- **`services/omie/`**: `cliente.py` (HTTP, paginação, back-off, modo simulado com fixtures),
  `mapeadores.py` (**o único arquivo que muda quando a credencial real chegar** — cada campo
  é lido por uma lista de nomes possíveis) e `importador.py` (de-para em cascata, rateio,
  conversão, lançamento).

- 🔑 **Nem toda rota do PDV responde um OBJETO — e isso derrubava o envio DEPOIS de gravar**
  (30/08/2026). `impressoras/update` devolve a STRING `"Registry updated successfully!"`, como
  o `delete` já fazia. O router fazia `resposta.get("id")` e levantava `AttributeError`:
  **500 com corpo vazio**, a alteração já feita do outro lado, a pendência continuando aberta
  e a tela só sabendo dizer que falhou. Clicar de novo repetia o ciclo.
  ⚠️ A nota da string já existia para o `delete` e o cliente HTTP já a tolerava — quem supunha
  o dicionário era o router, um lugar só, que a nota não alcançou.

- ⚠️ **O teste de navegador põe a integração em `simulado` e devolve o modo no fim.** Depois de
  o dono configurar a conta real, "Buscar no Omie" na suíte sincronizaria 3.670 notas de
  verdade — e a conta bloqueia quem consome demais. Trocar só o MODO não toca na credencial.
  O restauro é registrado em `aoTerminar` e roda no `finally` do roteiro: repor no fim do bloco
  não bastou, porque a suíte estourou no meio uma vez e deixou a integração em `simulado` — a
  busca do dono parou de trazer nota e nada explicava por quê. Mesma lição do
  `preservar_credenciais`.

- ⚠️ **Trabalhar na integração com a conta REAL configurada custa cota.** `POST
  /omie/importar-catalogo` varre os 2.189 produtos do cliente a cada chamada, e o Omie bloqueia
  quem consome demais. Antes de exercitar qualquer coisa do Omie: **conferir o modo** e pôr em
  `simulado` (só o MODO — a credencial fica onde está). Para descobrir que campos uma conta
  devolve de verdade, **uma** chamada com `registros_por_pagina: 1` responde tudo e não custa
  quase nada; adivinhar nome de campo e varrer o catálogo para conferir é o caminho caro.
  `preservar_credenciais()` repõe a linha inteira — credencial, modo e `ativa` —, então suíte
  que o chama devolve o modo sozinha.

- ⚠️ **`preservar_credenciais()` em `tests/comum.py`, registrado no `atexit`.** A suíte do Omie
  grava uma credencial de mentira na MESMA linha onde mora a real, e a API não devolve a chave
  em claro (é a regra que protege o segredo) — então perder a credencial do cliente é
  definitivo. Repor no fim do roteiro não bastava: a suíte estourou no meio uma vez, e foi
  assim que a chave real se perdeu. `atexit` repõe mesmo com traceback.

### Armadilhas já pagas

- 🔑 **O cadastro vem ANTES da nota** (`importador.sincronizar_completo`, migração 053,
  03/09/2026, pedido do dono, espelhando o que o PDV já fazia). Produto criado no Omie hoje e
  comprado hoje ficava sem vínculo, ia para a fila de pendências e esperava alguém lembrar de
  clicar em "Importar catálogo" — um segundo botão que ninguém sabe que precisa apertar.
  🔑 **A lógica mora no SERVIÇO, não no router, porque há DOIS chamadores.** A primeira versão
  ficou só no endpoint, e o agendador chama `sincronizar` direto: a integração funcionaria pelo
  botão e não pela madrugada, sem nada explicando. É a mesma lição do relógio do cardápio.
  ⚠️ **Falhar no catálogo NÃO impede a busca de notas.** Nota não importada é compra faltando no
  estoque e no CMV; cadastro não sincronizado é um item que fica na fila mais um dia.
  ⚠️ **Aqui NÃO existe o "só criar, nunca alinhar" do PDV**, e a diferença é real: o `importar`
  do cardápio sobrescreve campo, então rodá-lo a cada busca desfaria calada a correção de quem
  arrumou a categoria de um prato à mão. O `_completar_produto` do Omie usa
  `coalesce(coluna, valor)` — preenche só o que está nulo. Reimportar não desfaz nada.
  ⚠️ **O catálogo custa ~115 s** contra a conta real (2.201 produtos, paginados), enquanto as
  notas sozinhas levam 4 s. Medido, não estimado — a estimativa inicial era de 15 a 30 s e estava
  errada por um fator de quatro. Por isso: a agenda faz o catálogo **uma vez por dia**
  (`integracoes.catalogo_em`), `?catalogo=false` pula o passo, e a tela avisa que a busca demora.
  ⚠️ **A agenda do Omie aceita frequência HORÁRIA** — sem a trava diária, a varredura de 2.201
  produtos rodaria vinte e quatro vezes por dia para achar os dois que nasceram.
  ⚠️ **O relógio é do AGENDADOR, não do botão**: quem clica está pedindo agora, não dispensando a
  passada da madrugada. Mesma correção que o `cardapio_em` do PDV já precisou.
  ⚠️ **A premissa de um teste caiu junto, e não se enfraqueceu o teste.** O bloco "sem produto,
  sem lançamento" dependia de a nota chegar antes de o produto existir; com o catálogo na frente,
  a fila esvazia. Aquela sincronização passou a usar `catalogo=false` (com o porquê escrito) e o
  caminho novo ganhou bloco próprio, o `8b`.
  ⚠️ **Achado à parte, não regressão:** um item de nota descrevendo café estava ligado a
  `LARANJA PERA KG`. A causa é a conta REUSAR códigos — o item traz `codigo_fornecedor` PRD00004
  e o catálogo atual diz que PRD00004 é laranja. O vínculo saiu do nível 1 da cascata
  (`codigos_externos`), que já existia. Se a conta recicla códigos, cada reciclagem vira um
  vínculo silencioso e errado numa nota antiga — vale uma investigação própria.

- 🔑 **Trocar o `JWT_SECRET` deixou de custar as integrações.** Ele assina a sessão E deriva,
  por SHA-256, a chave Fernet que cifra `integracoes.credenciais` — uma tabela, uma coluna,
  guardando Omie, PDV e a senha de SMTP. Até 11/09/2026 trocá-lo tornava tudo isso ilegível, e
  o `deploy.md` dizia em duas linhas que o valor "não se troca depois".
  ⚠️ **Uma troca que custa redigitar tudo é uma troca que não se faz** — e aí o segredo fraco
  fica. Foi o que aconteceu: a trava do segredo parou o start em produção
  (`JWT_SECRET curto demais (16 caracteres)`), a DO manteve o contêiner anterior no ar, e a
  pergunta do dono foi justamente se dava para trocar sem perder o configurado.
  ⚠️ **O caminho é `JWT_SECRET_ANTERIOR`, e ela é de UM deploy.** Definida junto com o segredo
  novo, `rotacionar_segredos()` (no start, depois das migrações) abre cada linha com a chave
  velha e a regrava com a nova. Removida no deploy seguinte — deixá-la mantém um segredo
  aposentado vivo no ambiente, que é metade do motivo de estar sendo trocado. Por isso
  `decifrar` tenta a chave anterior **depois** da atual, nunca antes.
  ⚠️ **A sessão não é preservada, de propósito**: todo mundo entra de novo. Aceitar o token
  antigo manteria o segredo aposentado valendo, que é o que a troca veio encerrar.
  ⚠️ **Linha que nenhuma das duas chaves abre é contada e deixada em paz** (outro ambiente, um
  terceiro segredo, dado corrompido): regravar seria escrever lixo por cima de lixo e apagar
  destruiria a única pista. `ilegivel()` continua denunciando na tela.
  Roteiro em `docs/deploy.md` seção 6b; regressão em `api/tests/smoke_rotacao_segredo.py`.
  ⚠️ A suíte mede as perdidas por **delta**: a base local tem credenciais reais cifradas com o
  segredo DESTE ambiente, que caem na contagem sem que nada esteja errado.

- 🔑 **O conector abriu estoque e produção — lote 1** (09/10/2026, pedido do dono:
  *"disponibilizar as maiores opções possíveis para o conector, pois o cliente está utilizando
  muito por lá"*). De 84 para 110 ferramentas, de 19 para 42 que gravam. Entraram: acerto de
  saldo e de custo (cada um com a sua PRÉVIA), entrada avulsa, saída (perda/consumo interno),
  estorno de movimento e de produção, agenda (agendar, cumprir, cancelar), duplicar ficha,
  inventário (abrir, contar, incluir, fechar, cancelar), etiquetas (emitir, usar, usar parte,
  descartar) e remessa entre lojas (receber, cancelar). De leitura: `motivos_de_perda`,
  `etiquetas`, `painel_de_etiquetas`.
  - ⚠️ **Nenhuma regra nova**: cada ferramenta é a rota da tela, com a permissão dela.
  - ⚠️ **Homologar ficha NÃO entrou**, e eu (Claude) quase a incluí por engano: a decisão
    antiga é que a homologação fica na tela, e `smoke_conector_claude` cobra a ausência. Fica
    de fora até o dono dizer o contrário.
  - ⚠️ **As prévias são ferramentas de ESCRITA** para o catálogo (são POST): chave só de
    leitura não as vê, e o Claude pergunta antes de chamá-las. É o preço de não criar uma
    segunda regra de "POST que não grava".
  - ⚠️ `saida_de_estoque` só oferece PERDA e CONSUMO INTERNO. A rota aceita `SAIDA_VENDA`, mas
    venda entra por Vendas — pelo conector seria baixa em dobro.
  - 🔑 **O catálogo é conferido contra o esquema da API** (`smoke_conector_claude`): a rota
    existe, o parâmetro de caminho está na ferramenta e todo campo de corpo anunciado é lido
    pela rota. É o defeito de `necessario_para_produzir`, que anunciava `RENDIMENTO` antes de
    a rota entender.
  - **Ficou de fora de propósito**: usuários, papéis, senhas e chaves; credenciais e
    configuração das integrações; envio ao PDV e cargas do Omie; dados da empresa e das lojas.
  - **Próximos lotes combinados com o dono**: 2 — cadastros de apoio (categorias, setores,
    locais, fornecedores, unidades; custo informado, preço da loja, kit); 3 — vendas,
    precificação e CMV; 4 — portal de clientes (reservas, pedidos, catálogos, fidelidade).
  - ⚠️ **Suíte abortada no meio deixa a conexão "Claude (suíte)" VIVA**, e a rodada seguinte
    falha em "continua sendo UMA linha". Aconteceu comigo ao quebrar a suíte com um erro de
    Python; o conserto é revogar a linha em `tokens_api`.

- 🔑 **O produto novo do Omie que chega na nota: três furos, fechados em 09/10/2026.** Relato
  do dono: *"alguns não vem o cadastro novo de lá."* Medido no ar: ~48 itens na fila de
  conciliação, vários com um cadastro de nome IDÊNTICO já existindo — o produto tinha vindo,
  depois da nota. Tudo em `importador.sincronizar_completo`, que é o caminho do botão E da
  agenda:
  1. **O item pendente é RELIGADO em toda busca** (`reconciliar` no fim). Existia e só rodava
     pelo botão da tela de notas: o cadastro chegava de madrugada e o item de ontem seguia sem
     produto. Roda mesmo sem catálogo novo; falhar ali não desfaz a busca (`erro_ao_religar`).
  2. **A nota nova com código do Omie desconhecido traz o catálogo NAQUELA busca**
     (`catalogo_pela_nota`), mesmo a agenda já tendo ido hoje. A trava de "uma vez por dia"
     continua, e só cede quando há produto novo de verdade.
     ⚠️ Só nota DESTA busca (`importada_em = now()`, o instante da transação): nota velha com
     código que o Omie apagou não dispara a varredura a cada hora, para sempre.
  3. **O teto do catálogo subiu de 3.000 para 10.000 produtos** (`TETO_DO_CATALOGO`, 200
     páginas de 50). O cliente tinha ~2.200 em setembro; ao cruzar 3.000, os cadastros mais
     novos — as últimas páginas — parariam de vir. A frase da busca agora diz quando a
     varredura foi cortada. ⚠️ NÃO medi quantos produtos há no Omie hoje.
  - ⚠️ `catalogo_de_hoje` comparava com a data do CONTÊINER (UTC): a busca das 21h refazia a
    varredura do catálogo toda noite. Agora é `relogio.hoje_da_casa()`.
  - ⚠️ Nota já LANÇADA continua não sendo religada — regra antiga do `reconciliar`.
  - ⚠️ Parte da fila não se resolve com isto: equipamento e material que não é de estoque
    (vitrine, adega, resistência) fica até alguém marcar como ignorado.
  - Cobertura: `tests/smoke_omie_religar.py` (15) — Omie de mentira, e tudo numa transação
    DESFEITA no fim; não precisa da API de pé e não deixa rastro.
  - ⚠️ **A religação automática é o modo LEVE do `reconciliar`** (`so_as_mexidas=True`): só os
    quatro degraus exatos da cascata (vínculo aprendido, código do Omie, EAN, código no
    fornecedor), sem a sugestão por nome, e recalculando só as notas que ganharam vínculo. A
    primeira versão rodava o `reconciliar` inteiro a cada busca: 2 s na base local (9 itens
    comparados com 2.000 nomes, 954 notas abertas recalculadas), e a bateria do navegador
    acusou — "sincroniza pela tela" espera 2,5 s pela resposta. Ficou em 0,015 s. O botão de
    reconciliar da tela de notas continua completo.
  - ⚠️ Com `SAVEPOINT`: erro de banco na religação (impasse com alguém vinculando na tela)
    não aborta a transação da busca. ⚠️ Rodar a suíte ao mesmo tempo que a bateria PRODUZ esse
    impasse — foi como apareceu.

- 🔑 **O conector, lote 2: cadastros de apoio** (09/10/2026). De 110 para 129 ferramentas, de
  42 para 60 que gravam: categorias, setores, prateleiras, fornecedores/pessoas e unidades de
  medida (criar, corrigir, tirar; apelido de unidade), e no produto `informar_custo_do_produto`,
  `definir_preco_da_loja`, `kit_do_produto` (leitura) e `gravar_kit`.
  - ⚠️ **`integrado_pdv` não é oferecido** em categoria nem setor: marcar ali cria pendência de
    envio ao PDV, e o que vai ao caixa continua sendo decidido na tela.
  - ⚠️ Todos os `PUT` daqui usam `exclude_unset` na rota, e o conector só manda o que o modelo
    mandou: corrigir o telefone do fornecedor não apaga a cidade (a suíte cobra).
  - ⚠️ "Remover" categoria/setor é a regra da rota: o que está em uso é DESATIVADO, o vazio é
    apagado. Unidade de medida não se apaga — só `ativo: false`.
  - 🔑 **Texto no CAMINHO da rota, com regra estreita** (`_caminho`). Só inteiro entrava no
    caminho — string abriria `../` para outra rota —, e a unidade de medida não tem id: a
    chave é a sigla. Agora parâmetro DECLARADO como texto entra se for só letra e número (até
    20). Barra, ponto e espaço continuam recusados antes de virar caminho; a suíte cobra as
    duas guardas.

- 🔑 **O conector, lotes 3 e 4** (09/10/2026). De 129 para 190 ferramentas, de 60 para 104
  que gravam. Lote 3: vendas (lançar, cancelar, baixar as sem baixa), precificação (config,
  análise, simular, aplicar), CMV (grupos, fechar, reabrir) e períodos de consumo. Lote 4:
  reservas (criar, remarcar, status, bloquear dias, horário de um dia, calendário, clientes),
  salão e mesas, pedidos do cardápio, fidelidade (selos, prêmios) e catálogos do site
  (catálogo, seções, subseções, produtos).
  - **Fora de propósito**, e `smoke_conector_claude` cobra a ausência pelos nomes: usuários,
    papéis, senhas, chaves, credenciais, homologar ficha, envio ao PDV. Também ficaram fora
    as CONFIGURAÇÕES de módulo (reserva, fidelidade, pedidos), QR codes, a planta do salão e o
    upload de arquivo/foto do catálogo (rota multipart, que o conector não fala).
  - ⚠️ **`padrao` no esquema NÃO vai no corpo** — é só um aviso ao modelo. `criar_catalogo`
    anunciava "padrão PRODUTOS" e a rota, sem o campo, criava PDF (que não aceita seção nem
    produto). Onde o padrão da ROTA é outro, o campo tem de ser OBRIGATÓRIO.
  - ⚠️ **O esquema da API não distingue data de data-e-hora pelo TIPO** (os dois são
    "string"); quem distingue é o `format`. `bloquear_reservas` descrevia `de`/`ate` como
    data e hora e a rota quer DIAS. Conferi todas as ferramentas contra o `format` das rotas
    depois disso — essa conferência não ficou na suíte.
  - ⚠️ O hífen passou a ser aceito em texto de CAMINHO, por causa da data
    (`/reservas/dias/2030-01-01`). Barra e ponto continuam recusados.
  - ⚠️ A conferência do catálogo contra a API agora cobre também os filtros de CONSULTA.
  - ⚠️ O auxiliar `chamar_ferramenta` da suíte devolve sempre algo com `.get`: uma recusa em
    texto derrubava a suíte no meio e deixava a conexão "Claude (suíte)" viva na base.
  - ⚠️ A suíte NÃO cria salão nem período de consumo: cada rodada deixaria mais um na base
    local (salão não se apaga com reserva), que é o acúmulo que já quebrou a bateria do
    navegador. Essas ferramentas são cobertas só pela conferência contra a API.

- 🔑 **Homologar ficha pelo conector — LIBERADO pelo dono em 09/10/2026** (*"pode liberar a
  homologação"*), ferramenta `homologar_ficha`. Isto REVOGA o que as notas acima dizem
  ("homologar não entrou", "fica na tela", "a suíte cobra a ausência"): elas valeram até aqui.
  - ⚠️ **A conferência não sumiu, mudou de lugar.** A razão da regra antiga continua de pé —
    numa leva de fichas lidas de arquivo, um "10" que era "100" só aparece quando alguém olha.
    Por isso a descrição da ferramenta manda mostrar a ficha (ingredientes, quantidades,
    rendimento, porções, custo, itens sem custo) e esperar o sim, UMA ficha por vez. É
    orientação ao modelo, não trava de código: nada impede tecnicamente homologar várias em
    seguida.
  - A permissão é a da rota (`fichas.homologar`), e a chave precisa permitir alterar.
  - `smoke_conector_claude` trocou a checagem: cobrava a ausência, agora cobra que a
    ferramenta exista, que a descrição mande conferir, e que homologue de verdade.

- 🔑 **Desvincular código pelo conector** (pedido do dono, 20/10/2026): `previa_desvinculo_de_codigo`
  (leitura) e `desvincular_codigo` — as MESMAS rotas da aba Vinculados
  (`/produtos/{id}/codigos/desvinculo/previa` e `/codigos/desvincular`). Nasceu do código Lupato
  000172 (a sêmola) vinculado ao TOMATE CEREJA: o conector só sabia mudar o fator
  (`converter_codigo_vinculado`), e tirar o vínculo ficava para a tela. Vale para a frente; o que
  já entrou fica (corrigir é estorno ou ajuste).
  - ⚠️ `produtos_duplicados acha o par` passou a conferir na ROTA quando a resposta da ferramenta
    vem `[CORTADO:` — a base local acumulou 160+ "AZEITE EXTRA VIRGEM 500ML" e o par da rodada
    ficava depois do corte de 60 mil caracteres.
- Integrações ▸ Omie ganhou **"Somente recebidas"** e **"Lançar notas recebidas"** (migração 130,
  23/10/2026). A regra mora em Compras — ver `compras.md`. ⚠️ No `PUT /omie/config` os dois campos são
  opcionais: ausentes MANTÊM o que está (como o `trazer_categorias` do PDV).

## Vários WhatsApps por loja (migração 143, 1.1.156, 30/10/2026)
A loja tem uma LISTA de WhatsApps (`unidade_whatsapps`), um principal (★); `unidades.whatsapp`
virou espelho do principal, mantido por `services/whatsapps_da_loja.gravar` — não gravar à mão.
Desde a 146 (1.1.162) a lista mora na aba WhatsApp da loja (`lojas/[id]/whatsapp/numeros.tsx`), com a
conexão de cada número com a Meta (ver `reservas.md`); o cadastro só aponta para lá e não grava números. O uso pelo catálogo (número escolhido e
botão de contato) está em [`catalogos.md`](catalogos.md#vários-whatsapps-por-loja-o-número-do-catálogo-e-o-entre-em-contato-migração-143-11156-30102026).

## Assistente no WhatsApp — etapa 1: o número da casa e o vínculo do telefone (migração 151, 1.3.5, 06/11/2026)
🔑 **Pedido do dono:** *"no meu usuário vou vincular o meu número de telefone. Aí pela manhã mando
um áudio ou um texto para este número de WhatsApp … pedindo quais as minhas pendências para hoje
… confirmo a produção e o sistema já lança."* Estudo e as 5 etapas em
[`docs/assistente-whatsapp-estudo.md`](../assistente-whatsapp-estudo.md). Esta etapa só prova o
cano: reconhece quem escreve e responde "olá".
- 🔑 **UM número, da CASA, não da loja.** Dono, antes do commit: *"este número poderia ser
  compartilhado entre lojas. Pois eu posso ter acesso às duas lojas, e quando pergunto o que tenho
  de pendência, poderia encontrar coisas de duas lojas."* ⚠️ **A 1ª versão punha o número na loja
  (`unidade_whatsapps.assistente`) — foi desfeita antes de promover**, e a 151 dropa a coluna para
  limpar a base de quem a rodou. Quem decide o que a pessoa vê é o USUÁRIO, nunca o número.
- **A conexão** mora em `integracoes` (`servico = 'WHATSAPP_ASSISTENTE'`, `id_unidade` nulo, como
  Tradução e e-mail): `ativa`, `modo`, `config` (numero, phone_number_id, waba_id, api_versao,
  verify_token) e `credenciais` cifradas (token, app_secret — nunca voltam; em branco mantém).
  Tela Integrações ▸ Assistente (`integracoes/assistente-whatsapp.tsx`), `admin.integracoes`.
  ⚠️ O `phone_number_id` de um número de LOJA é recusado (422): o assistente tem número só dele.
- **Mesmo webhook das lojas** (`/publico/whatsapp/webhook`): `whatsapp.receber` olha primeiro
  `assistente.do_assistente(pnid)` e, se for, confere a assinatura com o segredo DO ASSISTENTE e
  desvia mensagens e estados para `services/assistente.py`. O GET aceita também o verify_token dele.
- 🔑 **Fila própria, `assistente_mensagens`, fora de `whatsapp_mensagens`** — aquela é o histórico
  de UMA loja, que o admin da loja lê; a conversa do funcionário vai trazer receita e pendência
  dele. `chave` única = id da mensagem da Meta (reenvio do webhook não responde duas vezes).
  Sai logo depois do 200 (`BackgroundTasks` no router do webhook) e, de reserva, no `laco` do
  WhatsApp. Simulado → SIMULADA; desligado → CANCELADA; estados da Meta só avançam.
- **O vínculo** (`usuario_whatsapp`, um por usuário): Perfil ▸ Assistente no WhatsApp gera um
  código de 8 caracteres (15 min, só o sha256 no banco, em claro só na resposta do POST; 409 se o
  número da casa não está ligado); a pessoa manda `BOTANE <código>` do próprio WhatsApp (o link
  wa.me já leva o texto). 🔑 **O que fica é o `from` da Meta (`wa_id`), NUNCA o telefone
  digitado**: prova a posse e evita o nono dígito, que a Meta às vezes tira do celular
  brasileiro. Gerar código novo não desfaz o vínculo atual.
- O mesmo `wa_id` provado por outro usuário **muda de dono** (aparelho trocou de mãos) — auditoria
  `assistente_whatsapp / vincular` com `tirado_do_usuario`.
- A cada mensagem: usuário ATIVO e permissão `integracao.whatsapp_assistente` (nasce com quem tem
  `admin.usuarios`, como a do Claude). Número desconhecido: UMA resposta por dia (chave
  `desconhecido:<fone>:<data>`), sem dizer nada de ninguém.
- Rotas `routers/assistente.py`: `GET/PUT /assistente/config`, `GET/DELETE /assistente/vinculo`,
  `POST /assistente/vinculo/codigo`. Perfil: `components/assistente-whatsapp.tsx`; service
  `lib/assistente.ts`. `assistente_mensagens` em `OPERACAO` do `limpar_dados`.
- Cobertura: `smoke_assistente_whatsapp.py` (35) e `verificar-assistente-whatsapp.mjs` (10, na bateria).
- ⏳ Próximo: contratar o número virtual (operadoras no estudo), ligar na Meta e configurar em
  Integrações; etapa 2 = consultas por texto com o Claude + `mcp_ferramentas`, com o contexto de
  TODAS as lojas do usuário.

## Assistente no WhatsApp — etapa 2: a conversa, só consulta (migração 152, 1.3.6, 06/11/2026)
🔑 **Pedido do dono:** *"pela manhã mando um texto pedindo quais as minhas pendências para hoje.
Aí ele retorna: para hoje precisa produzir 10 pães. Aí posso solicitar a receita…"*.
- **Fluxo**: o webhook só GUARDA a pergunta (`assistente_conversa`, PENDENTE, `id_meta` único) e
  devolve 200; a tarefa do webhook (`BackgroundTasks`) e, de reserva, o `laco` do WhatsApp chamam
  `assistente_conversa.processar_pendentes`, que pega UM usuário por vez (`FOR UPDATE SKIP LOCKED`
  → PROCESSANDO; preso há 5 min volta a PENDENTE) e junta as pendentes dele numa pergunta só.
- **O Claude** (`services/assistente_conversa.py`, HTTP direto como a Tradução — sem o SDK
  `anthropic`, por causa do `requirements.txt` preso): recebe as **96 ferramentas de LEITURA** do
  conector (`mcp_ferramentas.FERRAMENTAS` sem `grava`), em ordem estável, e cada uma é chamada
  por dentro (`mcp_ferramentas.chamar`, com o app registrado no `main` via `registrar_app`) com
  um **JWT de vida curta do próprio usuário** — permissão, loja e setor são os da tela.
  🔑 Ferramenta de gravação pedida mesmo assim volta `is_error` sem chamar nada (etapa 4).
- **Cache**: sistema FIXO com `cache_control` (ferramentas + sistema saem do cache da 2ª pergunta
  em diante). ⚠️ Data, nome e lojas do usuário vão NA MENSAGEM (`_contexto`), nunca no sistema —
  qualquer byte variável ali invalida o cache.
- **Modelo**: padrão `claude-opus-5-5`, configurável em Integrações ▸ Assistente (o
  `claude-haiku-5-5` custa ~40× menos). `output_config.effort = "low"` (exceto modelos antigos que
  não aceitam); `fallbacks: "default"` + `anthropic-beta: server-side-fallback-2026-07-01` só para
  Opus 5.5/5, Sonnet 5.5 e Fable 5.1. `stop_reason == "refusal"` é olhado ANTES do conteúdo.
  No laço o conteúdo do Claude volta INTEIRO; entre perguntas o histórico vai só em texto
  (12 falas, 3 horas, alternando e começando pelo usuário).
- **Chave**: a da Anthropic da casa, a MESMA da Tradução (`traducao._config`). Sem ela, a resposta
  diz onde cadastrar. 429/5xx/rede → volta a PENDENTE com `tentar_apos` (3 tentativas); 4xx →
  ERRO com aviso de configuração.
- **Limite por pessoa por dia** (`limite_diario`, padrão 40): passou, avisa uma vez por dia e não
  chama o Claude. Resposta cortada em 3.900 caracteres (WhatsApp corta em 4.096); resultado de
  ferramenta em 20 mil.
- ⚠️ **Reenvio da Meta**: `assistente.receber` ignora mensagem cujo id já está na fila de respostas
  OU na conversa — o código de vínculo reenviado virava pergunta ao Claude (achado na suíte).
- Conversa e fila somem em 30 dias (`assistente_conversa.limpar`, na varredura de 10 min do laço).
- 🔑 **Testes contra uma Anthropic FALSA** (`tests/anthropic_falsa.py`), apontada pela config
  `url_api` — que **só vale com DEBUG** (e o modelo Pydantic só aceita `http://127.0.0.1:porta/`).
  ⚠️ Toda suíte que faz funcionário vinculado mandar TEXTO precisa da falsa, senão chama a API real.
- Cobertura: `smoke_assistente_conversa.py` (22), `smoke_assistente_whatsapp.py` (35, passou a
  usar a falsa), `verificar-assistente-whatsapp.mjs` (11).
- ⏳ Não testado contra a Anthropic real (a base local não tem chave). Primeira conversa de
  verdade: conferir no `uso` da fala do assistente se `cache_lido` sobe a partir da 2ª pergunta.

## Assistente no WhatsApp — etapa 3: o áudio (migração 153, 1.3.7, 06/11/2026)
🔑 **Pedido do dono:** *"pela manhã mando um áudio ou um texto para este número…"*.
- ⚠️ **A API do Claude não recebe áudio** (conferido na referência em 06/11/2026): a nota de voz
  é transcrita por um serviço à parte. 🔑 **OpenAI e Groq falam o MESMO formato**
  (`POST {base}/audio/transcriptions`, multipart `file` + `model` + `language=pt`), então
  `services/transcricao.py` é um cliente só, e a casa escolhe o provedor em Integrações ▸
  Assistente ▸ Áudio (`assistente-audio.tsx`). Modelos padrão: `gpt-4o-mini-transcribe` (OpenAI),
  `whisper-large-v3-turbo` (Groq). Chave em `credenciais.transcricao_chave` (cifrada, nunca volta).
- **Fluxo**: o webhook guarda o áudio como pergunta (`texto = "[áudio]"`, `de_audio`, `midia_id`) —
  ou, sem transcrição configurada, responde na hora "ainda não consigo ouvir áudio". Depois do 200,
  `_transcrever_audios` baixa da Meta em DOIS passos (`GET /{versao}/{midia_id}` → URL temporária →
  `GET` da URL, os dois com o token do número do assistente), transcreve e grava o texto na hora
  (`transcrito_em`: a nova tentativa não baixa nem cobra de novo o que já ouviu).
- 🔑 **A resposta começa por "🎤 _Ouvi: “…”_"** — a pessoa confere se foi entendida; na etapa 4 é o
  que impede lançar "10 pães" que eram "12". O Claude recebe no contexto que a pergunta veio de
  áudio transcrito (pode ter erro).
- ⚠️ **O áudio não é guardado**: os bytes vivem só na memória. Vai, sim, ao provedor — a tela diz.
- Erros: transcrição vazia → "não consegui entender, repita ou escreva"; mídia que a Meta não
  entrega mais (404) e arquivo acima de 8 MB → frase definitiva; 429/5xx/rede da Meta ou do
  provedor → volta a PENDENTE (3 tentativas); 4xx do provedor → "configuração da transcrição".
  Foto, figurinha, documento → "entendo texto e áudio". Áudio conta no limite diário.
- Testes contra Meta e transcrição FALSAS (`tests/falsos_assistente.py`), pela config `url_meta` /
  `url_transcricao` — **só com DEBUG**, como o `url_api` da Anthropic.
- Cobertura: `smoke_assistente_audio.py` (17), `smoke_assistente_whatsapp.py` (35),
  `smoke_assistente_conversa.py` (22), `verificar-assistente-whatsapp.mjs` (13).
- ⏳ Não testado contra Meta, OpenAI ou Groq reais.

## Assistente no WhatsApp — etapa 4: lançar produção com botão (migração 154, 1.3.8, 06/11/2026)
🔑 **Pedido do dono:** *"depois posso confirmar a produção e o sistema já lança e coloca em estoque"*.
- 🔑 **O Claude nunca grava.** Para quem tem `integracao.whatsapp_lancar` (nasce com
  `admin.usuarios`), ele recebe também `produzir_da_agenda` e `produzir` (`GRAVAVEIS` em
  `services/assistente_acoes.py`) e um trecho fixo de sistema (`PODE_LANCAR`; quem não tem recebe
  `SO_CONSULTA` e só as de leitura — dois textos e duas listas FIXOS, dois caches). Chamar uma
  delas NÃO chama a rota: `_propor` monta a prévia e cria a ação PENDENTE (`assistente_acoes`).
- 🔑 **A prévia é do SISTEMA**: `assistente_acoes.resumo` lê `item_da_agenda` /
  `necessario_para_produzir` com os MESMOS argumentos (e a mesma `id_loja`) — produto, quantidade,
  "Entra em", o que sai do estoque e o que falta. Vai numa mensagem SÓ DELA, interativa, com os
  botões "✅ Confirmar" / "❌ Cancelar" (`ACAO:CONFIRMAR:<id>`; título ≤ 20, corpo ≤ 1024), depois
  do texto do Claude. O que a pessoa confirma é a prévia, não o que o Claude escreveu.
- **O toque** chega como `interactive.button_reply` e `assistente.receber` o entrega a
  `assistente_acoes.tocou_botao`, que confere: a ação é DESTA pessoa (o id do botão é só um
  número), está PENDENTE e não venceu (10 min). Cancelar responde na hora; confirmar marca
  CONFIRMADA e responde "Lançando…" (a chave da resposta é o id do toque: reenvio não confirma
  duas vezes). `processar_confirmadas` (tarefa do webhook + laço) lança com `SKIP LOCKED` e grava
  EXECUTADA/ERRO + resultado; a frase final vai ao WhatsApp E à conversa (o Claude sabe na
  próxima pergunta). 403 vira "você não tem permissão para lançar essa produção".
- Uma pendente por pessoa: proposta nova expira a anterior; duas propostas na mesma resposta → a
  segunda volta erro ao Claude. Pergunta que falha no meio expira a ação que tinha preparado.
- 🔑 **Auditoria `origem = whatsapp`**: o lançamento usa um JWT com `origem` ASSINADA
  (`criar_access_token(..., origem="whatsapp")`) e o cabeçalho `X-Origem-Assistente`; o middleware
  do `main` só marca se o token, decodificado, trouxer a marca — o cabeçalho sozinho não marca
  nada. `mcp_ferramentas.chamar` ganhou `cabecalhos_extra`.
- "Sim" por escrito NÃO confirma: o Claude, no máximo, propõe de novo (novos botões).
- Ações somem em 30 dias (`assistente_acoes.limpar`); `assistente_acoes` em `OPERACAO`.
- Cobertura: `smoke_assistente_lancar.py` (23, estoque de verdade com produtos de teste),
  `smoke_assistente_conversa.py` (22, ajustada: admin recebe as 2 de produção).
- ⏳ Próximas ferramentas candidatas (mesma trilha: entra em `GRAVAVEIS` + um ramo em `resumo`):
  etiqueta, perda/saída de estoque. Não testado contra Meta/Anthropic reais.

## Assistente no WhatsApp — etapa 5: o bom dia (migração 155, 1.3.9, 06/11/2026)
- ⚠️ **Mensagem que o sistema INICIA é sempre MODELO aprovado** (fora da janela de 24 h não há
  texto livre) e variável de modelo não aceita quebra de linha. Por isso o bom dia é curto —
  "Bom dia, {{1}}! Hoje você tem {{2}} na agenda de produção." — com dois botões de resposta
  rápida, `BOMDIA:VER` e `BOMDIA:PARAR` (`services/assistente_bomdia.py`). É a única mensagem do
  assistente que a Meta cobra.
- 🔑 **A contagem é do sistema, sem o Claude**: `agenda_producao` de cada loja que a pessoa vê,
  pela rota, com a credencial dela (linhas de hoje + atrasadas). Sem permissão de agenda numa loja,
  ela não conta. 🔑 **O detalhe é sob demanda**: "Ver pendências" volta como `type: button` no
  webhook, abre a janela de 24 h e vira a pergunta "Quais são as minhas pendências de hoje?" ao
  Claude (conta no limite diário). "Parar o bom dia" desliga `usuario_whatsapp.bom_dia`.
- **Quem recebe**: a casa liga em Integrações ▸ Assistente ▸ Bom dia (hora, dias ISO 1–7, "só com
  pendência", nome e idioma do modelo — o texto vem pronto para cadastrar) E a pessoa liga no
  Perfil (`PUT /assistente/vinculo/bom-dia`; desligado por padrão: ninguém recebe sem pedir).
  Precisa de usuário ativo, vinculado e com `integracao.whatsapp_assistente`.
- **Quando**: `varrer` roda em toda volta do laço do WhatsApp e só age da hora marcada até DUAS
  horas depois (o contêiner que reinicia às 7h10 manda; o que reinicia à tarde não). 🔑 Uma vez por
  dia: `usuario_whatsapp.bom_dia_em` é reivindicado num UPDATE com `SKIP LOCKED` ANTES de contar —
  vale também para quem foi pulado por não ter pendência.
- `assistente_mensagens.modelo` (nome, idioma, variáveis, payloads) → `_payload` monta o
  `template` com `components` body + `button quick_reply`.
- Teste: `smoke_assistente_bomdia.py` (19) chama `varrer(agora=…)` NO PRÓPRIO processo (importa o
  `main` para registrar o app) com hora fingida, e configura a hora seis horas longe da real para
  o laço da API não mandar junto. `verificar-assistente-whatsapp.mjs` (16).

## Assistente no WhatsApp — etapa 6: avisos à equipe e número compartilhado (migração 164, 25/11/2026)
🔑 **Pedido do dono:** *"o cliente reserva … o sistema dispara para o WhatsApp do cliente o aviso, e
também para o WhatsApp da loja para avisar que tem uma nova reserva, e este confirma … pode
realizar ações na reserva pelo sistema ou pelo próprio WhatsApp"* — e o mesmo nos pedidos do site.
Decisões (todas as recomendadas): quem recebe são **usuários vinculados**; **o mesmo número** dos
clientes; as **reservas do dia no bom dia**.
- **Número compartilhado**: `config.id_whatsapp_loja` (Integrações ▸ Assistente ▸ "Número de
  loja"). `assistente.conexao` passa a trazer número, identificação e token DAQUELE número de loja
  (`whatsapp._conexao`); ⚠️ `cred_propria` é o que se grava de volta — o token da loja nunca é
  copiado para a linha do assistente. Digitar a identificação de um número de loja continua 422,
  agora apontando a escolha.
- **O webhook separa por mensagem** (`whatsapp.receber`, `dividido`): estados → primeiro
  `assistente_mensagens`, depois a loja; mensagens → `assistente.e_da_equipe`: 🔑 **primeiro o
  BOTÃO** (ACAO:/BOMDIA:/EQUIPE: = assistente; CONFIRMAR:/CANCELAR: do lembrete = cliente, mesmo se
  quem tocou for funcionário com reserva própria), **depois a PESSOA** (wa_id vinculado ou código
  de vínculo válido = assistente). Assistente desligado: tudo vai para a loja.
- **Avisos** (`services/assistente_equipe.py`): reserva do site PENDENTE (`publico.marcar_reserva`)
  e pedido do site NOVO (`pedidos.enviar`), na MESMA transação. Modelos `botane_reserva_nova` e
  `botane_pedido_novo` (textos em `AVISOS`, prontos na tela), botões "Confirmar"/"Recusar" com
  payload `EQUIPE:<tipo>:<ação>:<id>`. Vão por `assistente_mensagens` (modelo), chave
  `equipe:<tipo>:<id>:<usuário>` (reenvio não repete). Recebe quem: ligou no Perfil
  (`usuario_whatsapp.avisos_reserva/avisos_pedido`), está ativo e vinculado, tem
  `integracao.whatsapp_assistente` E a permissão de agir (`reservas.editar` / `pedidos.operar`) e
  vê a loja. Itens do pedido numa linha só (variável de modelo não aceita quebra).
- **O toque** (`assistente_equipe.tocou`): permissão e loja conferidas DE NOVO, com
  `carregar_contexto` de quem tocou; auditoria com `origem = whatsapp` (seta o `ContextVar`).
  ⚠️ **Reserva: só age se ainda PENDENTE** — "Recusar" depois de alguém confirmar pela tela
  cancelava a reserva (CONFIRMADA → CANCELADA é caminho válido), achado na suíte. Pedido: os
  serviços já só aceitam NOVO. Confirmar a reserva dispara `reserva_mudou(pela_casa=True)` como a
  tela (o cliente recebe "confirmada" e o lembrete).
- **Cliente que ESCREVE para um número da Cloud API** recebe UMA resposta por dia
  (`whatsapp._ninguem_le`): o número não é lido; indica o principal da loja se for outro número.
  🔑 **1.3.135 (15/12/2026, pedido do dono): agradecimento puro não recebe essa resposta** — quem ganha os
  parabéns responde "obrigada!" e levava de volta o "não recebe mensagens". `whatsapp.so_agradecimento`:
  TODAS as palavras numa lista de cortesia e ao menos uma de agradecimento/carinho (ou só emoji); qualquer
  palavra de fora, número, "?" ou texto acima de 160 caracteres → responde como antes. Figurinha também
  não recebe resposta. A mensagem continua em Recebidos e o aviso à equipe não mudou. Como a resposta é
  uma por dia, quem agradece e depois pergunta recebe a resposta na pergunta. `smoke_so_agradecimento` 36/36.
- **Bom dia**: `TEXTO_DO_MODELO` virou "Bom dia, {{1}}! Para hoje: {{2}}. Toque em Ver pendências
  para os detalhes." ({{2}} = `resumo(produção, reservas, pessoas)`; reservas PENDENTE/CONFIRMADA
  do dia nas lojas em que a pessoa tem `reservas.ver`). ⚠️ O modelo ainda não estava na Meta: se já
  estiver cadastrado em algum lugar com o texto antigo, cadastrar de novo.
- Cobertura: `smoke_assistente_equipe.py` (34), `smoke_assistente_bomdia.py` (ajustada ao texto),
  `verificar-assistente-whatsapp.mjs` (+5).
- ⚠️ **25/11/2026: a Meta recusa o bom dia como Utilidade** (avisou em três versões: o texto atual,
  sem "Bom dia" e com o botão "Parar este aviso") — só aceita Marketing. Decisão do dono: **bom dia
  desligado**; a equipe recebe reserva e pedido na hora, e o resumo do dia se pergunta ao
  assistente. `botane_reserva_nova` e `botane_pedido_novo` foram aceitos para análise como Utilidade.

## Liberação de telas pelo programador (migração 180, 03/12/2026)

🔑 Pedido do dono: *"o meu usuário, o criado na criação do site, que é o administrador/programador,
pode ter em Administração um menu como todo o menu do sistema, e por ali eu consiga dar permissão em
todo o menu; aí todo o sistema passa a respeitar esta permissão e depois as demais permissões
individuais. Assim, caso outro cliente compre o sistema, podemos vendê-lo por partes."*
- **Programador** = `usuarios.programador` (a 180 marca o primeiro usuário; o `garantir_admin` cria
  já marcado). ⚠️ NÃO é chave de papel e não há rota que marque outro: muda-se só no banco — senão
  o administrador da casa se daria a liberação pela tela de Papéis.
- **Administração ▸ Liberação de telas** (`/liberacao`, item `soProgramador`): o menu inteiro em
  caixas (grupo e tela), inclusive as telas que dependem de módulo da loja. A tela não se oferece.
- Duas tabelas, ambas do que está DESLIGADO (instalação que nunca abriu a tela fica com tudo; tela
  nova de um deploy nasce ligada): `licenca_telas` (o href) e `licenca_chaves`.
- 🔑 **Quem faz o sistema todo respeitar é `seguranca.carregar_contexto`**: tira as
  `licenca_chaves` das permissões de TODO MUNDO (o programador inclusive). Rota, conector e Papéis
  obedecem sem cada router saber. O `/auth/me` traz `programador` e `telas_desligadas`; menu e
  busca de telas escondem pelo href (`visivel`, em `lib/menu.ts`).
- **Quais chaves saem** é calculado na tela (`chavesSemTela`, o mapa tela → chave mora no
  `menu.ts`) e mandado no PUT `/licenca`:
  - chave que ainda serve a uma tela ligada FICA (o Painel do estoque desligado não tira
    `estoque.saldos` de Saldos e movimentos);
  - ⚠️ chave que não abre tela nenhuma acompanha o MÓDULO (prefixo): `patrimonio.conferir` sai
    quando todas as chaves de tela de `patrimonio.*` saem — sem isto a rota ficava aberta;
  - ⚠️ tela `hub` (Relatórios, que abre com qualquer relatório) não segura as chaves das outras
    telas, só as exclusivas dela.
  - ⚠️ Quando o `menu.ts` muda (tela nova usando uma chave), `licenca_chaves` só é recalculada no
    próximo Salvar da tela de liberação.
- Papéis: `/permissoes` não oferece chave desligada, e salvar um papel NÃO apaga dele a chave
  desligada (o DELETE pula `licenca_chaves`) — religando, o papel volta como estava.
- Tela desligada cujas chaves todas continuam vivas por outra tela ainda abre pelo endereço digitado
  (some só do menu); a recusa real é por chave.
- Cobertura: `smoke_liberacao.py` (24) e `verificar-liberacao.mjs` (18, na bateria; religa tudo no
  `finally`). `limpar_dados`: as duas tabelas em PRESERVADAS.

## O crédito "Desenvolvido por Marcelo Melz" (03/12/2026)

⚠️ Vai no SITE do cliente (reserva e catálogo), NÃO no sistema — correção do dono no mesmo dia: *"não é no
rodapé do sistema, e sim no rodapé do app de reserva e catálogo"*. Ver [`reservas.md`](reservas.md).

## O menu Rede: Visão geral, Estoque e Vendas (04/12/2026, sem migração)

🔑 Pedido do dono: *"quando mais de uma loja, um menu Rede: a visão da rede que está no administrativo; um de estoque —
onde está cada produto, por loja (100 águas na matriz e 40 na filial), independente do local, algo bem gerencial; e um
sobre as vendas, uma visão geral de como está a rede como um todo."*
- Grupo **Rede** no `lib/menu.ts` (seção Gestão), todos `soComVariasLojas`: Visão geral (`/rede`, o CMV de cada loja — saiu
  de Administração), Estoque (`/rede/estoque`, `estoque.saldos`), Vendas (`/rede/vendas`, `cmv.painel`/`cmv.relatorios`).
- `services/rede.py` + `routers/rede.py`: **a mesma regra das telas de uma loja, loja por loja** (como a Visão geral faz
  com o CMV). Vendas: `painel_vendas._totais` (sem cancelado nem consumo interno, desconto descontado), comparação com o
  mesmo número de dias logo antes, participação, série por dia e os 15 mais vendidos da rede com a divisão por loja.
  Estoque: `GET /rede/estoque/resumo` (valor só com custo à vista, produtos com saldo, negativos, abaixo do mínimo — o
  mínimo vale POR LOJA —, e quantos produtos faltam numa loja e sobram noutra); a tabela produto × loja é o
  `GET /estoque/saldos-rede` de sempre. Só as lojas que a pessoa enxerga.
- Cobertura: `smoke_rede.py` (12) e `verificar-rede.mjs` (7). ⚠️ No roteiro, a venda baixa o estoque da filial.

## Notificações para o WhatsApp da loja (184, 04/12/2026)

🔑 Pedido do dono: *"notificações para o número da loja, para informar diversos alertas que podemos configurar, sendo
tudo isto no mesmo modelo: reserva de mesa, problemas com produto na gôndola, ordem de compra, transferências etc."*
- **Um modelo só**: o aviso `ALERTA_LOJA` em `whatsapp.EVENTOS` — modelo `botane_alerta_loja`, texto
  **"Aviso automático do {{1}}: {{2}}. Confira os detalhes no sistema de gestão."** ({{1}} loja, {{2}} o aviso
  inteiro, uma linha; ⚠️ a Meta recusa modelo que TERMINA em variável — a primeira versão, "Aviso do {{1}}: {{2}}",
  foi trocada antes de submeter). ⚠️ **Precisa ser submetido e aprovado na
  Meta** (categoria Utilidade) antes de ligar no ar. Liga/desliga, nome do modelo e número por onde sai: na lista de
  avisos da aba WhatsApp, como os outros (o "Testar" de lá já manda um exemplo).
- `loja_notificacoes` (por loja): **telefones** (até 5, só dígitos) e **tipos**. Cartão "Notificações da loja" na aba
  WhatsApp (`lojas/[id]/whatsapp/notificacoes.tsx`), rotas `GET/PUT /unidades/{id}/whatsapp/notificacoes`
  (`admin.unidades`).
- Dois jeitos de nascer (`services/notificacoes_loja.py`):
  * **na hora** (`avisar`): reserva nova pelo site (`publico.py`), pedido novo pelo site (`pedidos.criar`, mesa não),
    remessa a caminho (para a loja que RECEBE, `transferencias.enviar`), solicitação de outra loja (para a que ATENDE,
    `solicitacoes.criar`), e (08/12/2026, 1.3.64, pedido do dono) **vale pedido pelo site** (`vale_pedido`, modelo
    `botane_loja_vale_pedido`: loja, cliente, valor a pagar; chamado em `routers/vales_site.comprar` só quando o vale
    NASCE — o toque duplo não avisa de novo). ⚠️ O modelo precisa ser criado e aprovado na Meta antes de marcar;
  * **central de alertas** (`varrer`, a cada 10 min no laço do WhatsApp, transação à parte): as mesmas contagens de
    `alertas.levantar`. ⚠️ **Só avisa quando a quantidade AUMENTA** (`loja_notificacoes_estado`): o que continua igual
    não repete a cada 10 minutos; quando diminui, só guarda o número novo.
- ⚠️ `avisar` roda dentro da transação do fato (a reserva, a remessa) e **nunca derruba o fato**: SAVEPOINT + rollback
  para ele e `erros.registrar`. Sem o savepoint, o erro engolido deixaria a transação abortada no Postgres.
- Chave da mensagem `tipo:fato:telefone`: a mesma reserva não avisa duas vezes.
- Cobertura: `smoke_notificacoes_loja.py` (19, a regra numa transação desfeita) e `verificar-notificacoes-loja.mjs` (6).
  `smoke_whatsapp` agora conta 9 avisos.
- 🔑 **(185, 04/12/2026) Um modelo de Utilidade POR TIPO de aviso.** O modelo único de texto livre a Meta classificou como
  Marketing (avisou que rejeitaria como Utilidade), com duas redações — a causa é a variável de texto livre. Decisão do
  dono: "tenta o caminho 2". `notificacoes_loja.MODELOS`: nome (`botane_loja_*`), texto e variáveis de cada tipo;
  `whatsapp_mensagens.modelo` (185) leva o modelo da mensagem, e `_payload` usa ele antes do do aviso. O ALERTA_LOJA segue
  um aviso só (liga/desliga e número); o Testar dele usa o `botane_loja_estoque_minimo`. `avisar(cur, loja, tipo,
  variaveis, chave)` confere a quantidade de variáveis. A suíte confere as regras da Meta em todos (não começar/terminar
  em variável, numeração em ordem, nome válido). O cartão da loja lista os modelos (nome e texto) para a Meta.

## A tela única de WhatsApp (04/12/2026, sem migração)

🔑 Pedido do dono: *"em administração, unificar as telas sobre WhatsApp em uma só, onde podemos selecionar a empresa,
realizar as configurações de cada uma delas e verificar os logs de envio. Tudo em um único lugar."*
- **Administração ▸ WhatsApp** (`/whatsapp`, chave `admin.unidades` ou `admin.integracoes`, ícone `conversa`). Loja no
  topo (`?loja=`, as que a pessoa enxerga); abas no endereço (`?aba=`): **Números e avisos** e **Notificações da loja**
  (`admin.unidades`), **Assistente da equipe** (`admin.integracoes`, a casa toda, sem seletor de loja) e **Envios** (o
  histórico da loja + o do assistente).
- Os componentes saíram de `lojas/[id]/whatsapp/` e de `integracoes/assistente-*.tsx` para `app/(app)/whatsapp/partes/`.
  O cadastro da loja perdeu a aba WhatsApp (link `#loja-whatsapp-link`); Integrações perdeu a aba Assistente.
- Rota nova `GET /assistente/mensagens` (`admin.integracoes`, paginada, texto cortado em 300): o que o assistente enviou.
- Cobertura: `verificar-whatsapp-unico.mjs` (13); `verificar-whatsapps`, `verificar-notificacoes-loja` e
  `verificar-assistente-whatsapp` passaram a abrir `/whatsapp`.
- 🔑 **(187, 05/12/2026) Destino por aviso e a hora dos avisos de data.** Pedidos do dono: *"cada notificação da casa
  poder ir para um número diferente"* e *"alterar a data de envio de aniversários, está de madrugada, colocar
  configurável"*.
  - `loja_notificacoes.destinos` (jsonb `{tipo: [telefones]}`): tipo sem entrada = todos os telefones. No cartão, com
    mais de um telefone, cada aviso marcado mostra os telefones (botões acesos = recebe). `avisar` manda só para os do
    destino que ainda estão na lista.
  - `whatsapp_avisos.hora_envio` (time): os avisos de DATA (ANIVERSARIO, PREMIO_VENCENDO, `hora` em EVENTOS) só saem a
    partir dela (padrão 09:00). Antes saíam na primeira varredura depois da meia-noite. Campo "Enviar a partir de" na
    lista de avisos.

## Reenviar a mensagem que não saiu (1.3.63, 07/12/2026, sem migração)

🔑 Pedido do dono: a notificação da loja saiu SIMULADA (número ainda em modo simulado); ligado o modo real, *"como faço
para disparar aquela mensagem novamente?"*.
- ⚠️ **Disparar o fato de novo NÃO adianta**: `whatsapp_mensagens` tem índice único em (unidade, evento, chave) e a
  simulada ocupa a chave — `enfileirar` faria `DO NOTHING` em silêncio. E o aviso da central só repete quando a
  quantidade AUMENTA (`loja_notificacoes_estado`).
- **Botão "Reenviar"** em Administração ▸ WhatsApp ▸ Envios, só em SIMULADA e FALHOU, com `Confirmacao` (vai a uma pessoa
  real e não se desfaz; mostra o texto, que é o de quando a mensagem nasceu). `POST /unidades/{id}/whatsapp/mensagens/
  {id_mensagem}/reenviar` (`admin.unidades`, auditado `whatsapp_mensagem`/`reenviar`) → `whatsapp.reenviar`: volta a
  `FILA`, agendada agora, tentativas 0, erro/id_meta/enviada_em limpos, e a rota já processa a fila.
- ⚠️ **Recusa (400) se o número por onde sairia ainda está simulado** — seria simulada de novo. O número é decidido de novo
  por `_por_onde`, começando pelo da mensagem (o original pode ter sido desligado). Já enviada/entregue: 409.
- Cobertura: `smoke_whatsapp.py` seção 8d (4). O caminho feliz roda no processo do teste com a Meta falsa: pela rota, a
  API mandaria à Graph API de verdade.
- 🔑 **(1.3.64, 07/12/2026) O NÚMERO do reenvio.** No primeiro reenvio no ar o dono viu: *"tentou ir pelo número errado,
  não o de avisos"*. O número GRAVADO na mensagem é o de quando ela nasceu (o principal, antes de o aviso apontar para
  Avisos), e o reenvio começava por ele. Agora:
  - a janela de confirmação pergunta **"Enviar pelo número"** (só os conectados; simulado aparece desabilitado), já com o
    que o aviso usa HOJE escolhido, e mostra por onde foi da outra vez. Corpo `{id_whatsapp}` (`ReenvioWhatsapp`);
  - sem escolha, o servidor usa `_por_onde` SEM o número da mensagem (aviso → principal). Só a RESPOSTA ao cliente começa
    pelo da mensagem — tem de sair pelo número em que o cliente escreveu;
  - também se reenvia a que está na **FILA com erro** (esperando a próxima tentativa, de 5 em 5 min, pelo mesmo número
    que falhou) — antes o botão só aparecia depois da terceira falha.
  - Cobertura: mais 4 na 8d. ⚠️ Os reenvios por número em modo real rodam no processo do teste e, na MESMA transação,
    adiam a mensagem uma hora: o laço da API acorda a cada 30 s e a mandaria à Meta de verdade.

## Mensagens recebidas no número de avisos (migração 200, 08/12/2026, 1.3.66)
🔑 Pedido do dono: *"quando o cliente manda uma mensagem para o número de aviso … a gente consegue ver esta
mensagem?"* → "pode fazer". `whatsapp._guardar_recebida` grava em `whatsapp_recebidas` todo texto e mídia que chega
num número da LOJA (não o da equipe/assistente), inclusive as palavras de saída. Mídia vira só o tipo (o arquivo fica
na Meta). Idempotência pelo `id_meta` único (a Meta reentrega). A resposta automática de antes continua igual.
Tela: WhatsApp ▸ Envios, cartão "Mensagens recebidas" (acima do histórico), com nome quando há cadastro e o botão
"Responder no WhatsApp" (wa.me no aparelho de quem clica). Rota `GET /unidades/{id}/whatsapp/recebidas` (admin.unidades).
Notificação da loja NA_HORA `mensagem_recebida` ("Cliente escreveu no número de avisos"), modelo
`botane_loja_mensagem_recebida`, uma por telefone por dia (chave `fone:data`); só funciona depois de a Meta aprovar.
Savepoint: erro ao guardar não derruba o webhook. Cobertura: `smoke_assistente_equipe` seção 6 (36).

## A tela vira Notificações; notificações da loja também por e-mail (migração 201, 09/12/2026, 1.3.69)
🔑 Pedido do dono: *"mudar a tela de Whatsapp para Notificações. Nas notificações da loja, adicionar a opção de enviar
por e-mail também, com a configuração de cada notificação para um e-mail configurável … manter os envios de whatsapp e
e-mail. E criar um Recebidos, com os whatsapp recebidos."*
- Tela em `/notificacoes` (menu Administração ▸ Notificações). `/whatsapp` virou só um redirecionamento que mantém
  `?loja=`/`?aba=` — o texto aprovado do modelo `botane_loja_mensagem_recebida` ainda diz "WhatsApp, aba Envios" e
  só muda reenviando à Meta. ⚠️ A pasta não se renomeia com o `next dev` aberto (Windows: Permission denied): copiar e
  `git rm` a antiga. As rotas da API continuam em `/unidades/{id}/whatsapp/...`.
- Abas: Números e avisos · Notificações da loja · Assistente da equipe · **Envios** (WhatsApp da loja + E-mails das
  notificações + assistente) · **Recebidos** (o cartão de mensagens recebidas, que saiu de Envios).
- `loja_notificacoes.emails` (até 5, minúsculos, validados por `EmailStr`) e `destinos_email` (jsonb, mesma regra de
  `destinos`: tipo ausente = todos; **lista vazia = nenhum** — vale agora também para telefones). Salvar recusa (422)
  aviso marcado sem destino algum, quando a loja tem contatos.
- `avisar()` enfileira em `notificacao_emails` (chave única `tipo:chave:para`, `ON CONFLICT DO NOTHING`), na mesma
  transação do fato, com o MESMO texto do modelo; assunto "{aviso} — {loja}". ⚠️ O e-mail NÃO depende do aviso
  `ALERTA_LOJA` ligado — estar na lista basta. `varrer()` também passa pela loja que só tem e-mail.
- `processar_emails()` roda no `whatsapp.laco` (30 s): reserva FILA com `FOR UPDATE SKIP LOCKED` → ENVIANDO,
  `email.despachar` FORA de transação, grava ENVIADO/SIMULADO; falha volta à FILA (5 min) até a 3ª tentativa → FALHOU.
  ENVIANDO preso há >10 min volta à FILA. Rota `GET /unidades/{id}/whatsapp/emails` (admin.unidades).
- Cobertura: `smoke_notificacoes_loja` (37: 1b e 3 novas; a 3 só roda com SMTP simulado) e
  `verificar-notificacoes-loja.mjs` (14: redirecionamento, e-mail com destino por aviso, Envios e Recebidos).

## O alerta de comprovante de vale troca de modelo na Meta (1.3.70, 09/12/2026, sem migração)
A Meta reclassificou `botane_loja_vale_comprovante` como **Marketing** ("vale(s) vendido(s)…" soou a venda). Por decisão
do dono (08/12), o alerta `vales.comprovante` passou a sair pelo `botane_loja_vale_conferir` (Utilidade, aprovado), com o
texto de conferência de pagamento — idêntico ao aprovado. ⚠️ Excluir o antigo na Meta só DEPOIS desta versão estar no ar.

## Número sem o nono dígito (10/12/2026, 1.3.80)
🔴 Pedido do dono: "na aba recebidos, mesmo com o cadastro do cliente, não aparece o nome — é pelo 9". O WhatsApp
entrega muitos celulares no formato ANTIGO (`55 47 8495-xxxx`, 12 dígitos); o cadastro guarda `47 98495-xxxx`.
O `LIKE '%' || telefone` não casava: sem nome nos Recebidos, sem nome no alerta "Cliente escreveu no número de
avisos" e — o pior — **o SAIR não marcava o opt-out**.
- `whatsapp.chave_do_fone()` / `CHAVE_FONE_SQL`: DDD + 8 finais, igual nos dois formatos; o número idêntico vem
  primeiro no desempate (fixo e celular com os mesmos 8 finais no mesmo DDD).
- ⚠️ Qualquer comparação NOVA de número que CHEGA da Meta com o cadastro usa essa chave, nunca o número inteiro.
- Cobertura: seção 6 de `smoke_assistente_equipe.py`.

## Entrar com NOME DE USUÁRIO, não com o e-mail (migração 203, 10/12/2026, 1.3.86)

Pedido do dono: *"cliente solicitou que o acesso ao sistema não seja por e-mail, e sim por um nome de usuario ... e
os que ja tem na base coloca como usuario o e-mail e permite alterar. Mas somente o adm pode alterar"*.

- 🔑 `usuarios.login` (NOT NULL, único em `lower`). A migração preenche com `lower(email)` — ninguém perde o acesso no
  deploy. Gatilho `usuarios_login_padrao`: INSERT sem login (o admin que o start cria, scripts, suítes que inserem
  direto) recebe o e-mail; e grava sempre minúsculo/sem espaço nas pontas.
- 🔑 `seguranca.conferir_credenciais(login, senha)` procura por `lower(login)` — **só** por ele: trocado o usuário, o
  e-mail deixa de entrar (é o pedido). Mensagem única "Usuário ou senha inválidos". Vale para o login da tela e para
  o OAuth do conector (formulário com rótulo "Usuário"; o campo HTML continua `name="email"`).
- `LoginRequest` aceita `usuario` (novo) **e** `email` (página antiga em cache, service worker, as suítes) — os dois
  são o MESMO campo: o que vier é tratado como usuário. Não voltar o `email` a `EmailStr`: usuário não é e-mail.
- 🔑 **Só o administrador troca**: o campo só existe em `POST/PUT /usuarios` (router inteiro sob `admin.usuarios`);
  `PUT /auth/me` não o tem (e ignora se vier). Formato `validar_login` (models/acesso.py): `[a-z0-9._@-]{3,160}` —
  o `@` porque os existentes são e-mails. Repetido → 409 dizendo de quem.
- O e-mail continua obrigatório e é o da recuperação de senha (`senhas.pedir` segue por e-mail) e dos avisos.
- Tela: campo `#login-usuario` no login; "Usuário" no formulário de Usuários (`#usuario-login`; em branco no novo =
  o e-mail); a lista e a ficha mostram o usuário (e o e-mail, quando difere).
- ⚠️ Roteiros de navegador digitavam em `input[type="email"]` no login — trocados para `#login-usuario`
  (verificar.mjs, base-vazia, celular, verificar-auditoria-medias). A tela de "esqueci a senha" continua por e-mail.
- Cobertura: `tests/smoke_usuario_login.py` (22).

## Resumos do dia na hora marcada: reservas e entregas (migração 206, 11/12/2026, 1.3.93)
🔑 Pedido do dono: *"notificação para a loja. Gostaria de enviar notificação em horario configuravel e distinatario
configuravel sobre reservas do dia, entregas do dia."*
- Dois tipos novos em `notificacoes_loja.AGENDADOS`: `resumo_reservas` e `resumo_entregas` (grupo "no horário" no
  cartão Notificações da loja). Destinatários = a regra de sempre (`destinos`/`destinos_email` por tipo).
- `loja_notificacoes.horarios` (jsonb `{tipo: "HH:MM"}`, padrão 08:00; o salvar MESCLA com o que havia). Campo
  "enviar às" embaixo do aviso marcado.
- `varrer_agendados` roda no `_varrer_com_cursor` (a cada 10 min, transação à parte): na janela de 2 h a partir da hora
  (como o bom dia do assistente), uma vez por dia — chave = a data (`AAAAMMDD`), índice único das filas. **Dia sem
  nada não manda.** Reservas: status em `reservas_agenda.VIVOS`. Entregas: `pedidos.modo = 'ENTREGA'`,
  `para_quando` no dia (fuso da casa), fora RECUSADO/CANCELADO.
- WhatsApp só com contagens (modelos `botane_loja_reservas_do_dia` e `botane_loja_entregas_do_dia`, Utilidade —
  ⚠️ **precisam ser submetidos e aprovados na Meta** antes de marcar com telefone); o e-mail leva a LISTA
  (`avisar(..., detalhe=)` acrescenta só no e-mail). Por e-mail funciona já.
- Cobertura: `smoke_notificacoes_loja.py` seção 1c.
- 🔑 **(11/12/2026, 1.3.93) "Cliente escreveu no número de avisos" leva a MENSAGEM no e-mail.** Pedido do dono: *"quando
  for no e-mail, pode mandar a mensagem que foi enviada pelo cliente"*. `_guardar_recebida` passa `detalhe=` ao
  `avisar` (só o e-mail recebe): quem, telefone e o texto (mídia vira "enviou um áudio/foto…"). ⚠️ Continua um aviso
  por telefone por dia — é a 1ª mensagem do dia que vai; as seguintes ficam só em Recebidos (o e-mail diz isso).
  O WhatsApp segue igual (modelo aprovado). Cobertura: `smoke_notificacoes_loja` 1d.

## Nome de cada contato e "quem recebe" numa janela (migração 207, 11/12/2026, 1.3.94)
🔑 Pedido do dono: *"Hoje colocamos o numero, poderia colocar o nome vinculado ao contato para ficar mais facil. e o
vinculo com quem vai receber a mensagem esta ficando ruim. quando habilitado poderia ter um botãozinho de vinculo, abre
uma tela popup para selecionar quem vai receber. ai na tela principal so aparece na notiicação em vai receber"*.
- `loja_notificacoes.nomes` (jsonb `{chave: nome}`, chave = telefone só dígitos ou e-mail minúsculo). `salvar(nomes=)`
  limpa a chave como limpa o contato, aperta espaços, corta em 60 e descarta nome vazio ou de quem saiu da lista.
- Tela: cada linha de contato = Nome + número/e-mail. Embaixo do aviso marcado, SÓ quem recebe (nome; o número para
  quem ficou sem nome; "ninguém" em vermelho) e o botão "🔗 quem recebe" (com mais de um contato) que abre a janela
  `JanelaQuemRecebe` (caixinhas por WhatsApp e e-mail, Marcar/Desmarcar todos). ⚠️ A janela mexe no rascunho; grava
  no "Salvar notificações" — o texto da janela diz isso. Os botões riscáveis (chips) da 187/201 saíram.
- Cobertura: `smoke_notificacoes_loja` (207) e `verificar-notificacoes-loja.mjs` (janela, nomes, reload).

- ↪ **Custo centralizado** (cartão na tela Empresa, migração 208, 11/12/2026): a regra mora em
  [`custos.md`](custos.md) — "Custo CENTRALIZADO numa loja".

## Pedido novo DETALHADO nos avisos (14/12/2026, 1.3.107, sem migração)
🔑 Pedido do dono: *"na notificação de novo pedido, enviar os pedidos detalhados. com os itens e quantidade e valor"*.
- **WhatsApp da equipe** (`assistente_equipe.pedido_novo`, modelo `botane_pedido_novo`): a variável {{6}} "Itens" agora
  leva `pedidos.itens_numa_linha` — "2x Pão R$ 30,00; 1,5x Café R$ 12,50", adicionais visíveis entre parênteses, até
  600 caracteres; passando, corta no item e diz "e mais N item(ns)". ⚠️ Uma linha só (a Meta recusa quebra de linha
  em variável). O modelo aprovado NÃO mudou — só o conteúdo da variável.
- **E-mail da loja** (`notificacoes_loja.avisar(..., detalhe=)`): `pedidos.detalhe_para_aviso` — item a item com
  quantidade, preço unitário e total, adicionais ("com:"), observação do item, subtotal/taxa (se houver), total,
  retirada/entrega e quando, endereço, pagamento, cliente e telefone, observação do pedido. O `detalhe` agora aceita
  uma FUNÇÃO, montada só se houver e-mail e dentro do savepoint (um erro ao montar não derruba o pedido).
- ⚠️ **WhatsApp da LOJA** (`botane_loja_pedido_novo`: número, loja, cliente, total) continua SEM os itens: o modelo
  não tem variável para eles. Para ter, é preciso um modelo novo submetido e aprovado na Meta (pendência do dono, se
  ele quiser). Adicional `interno` (da casa: palha da cesta) não aparece em nenhum dos dois.
- Cobertura: `smoke_assistente_equipe` seção 5 (linha, detalhe, interno, corte) e `smoke_pedidos` seção 8 (pedido pelo
  site → e-mail detalhado na fila).

## Conector do Claude em TODOS os papéis (migração 213, 14/12/2026, 1.3.108)
🔑 Pedido do dono: *"permitir nos papéis do sistema que todos tenham acesso ao conector MCP, mas cada um com suas
permissões, e validando se o usuário continua ativo em cada interação"*.
- 213: `integracao.claude` em todo papel existente (descrição sem o "só leitura", que já não valia); `POST /papeis`
  acrescenta a chave a todo papel novo. Quem não deve ter, o dono desmarca no papel.
- "Cada um com suas permissões" e "ativo a cada interação" JÁ eram assim: `POST /mcp` e cada ferramenta (uma chamada
  interna à API com a chave da pessoa) passam por `contexto_da_credencial` → `carregar_contexto`, que relê usuário
  (ativo), papéis e lojas a cada chamada. O buraco era a RENOVAÇÃO: `oauth.renovar` agora exige `usuarios.ativo`.
- ⚠️ Testes que conferem "sem o conector" tiram a chave da Cozinha por um instante (`cozinha_sem_conector` no
  `smoke_conector_claude`); a seção 11 cobre papel novo, Cozinha conectando, recusa no que ela não pode, desativar
  (403 na próxima chamada e renovação recusada) e reativar.


## Avisos dos pedidos (219, 14/12/2026)
Quatro tipos novos nas notificações da loja (`os_nova`, `pedido_pronto`, `pedidos.os_atrasada`, `resumo_receber`) e três
avisos ao cliente (`PEDIDO_PAGO`, `PEDIDO_PRONTO`, `PEDIDO_SAIU`). Regra e nomes dos modelos em
`docs/memoria/catalogos.md` ("Etapa 4"). ⚠️ Modelos a submeter na Meta antes de ligar.

## Melhorias: pedidos internos de ajuste, erro e processo novo (migração 223, 15/12/2026, 1.3.136)

🔑 Pedido do dono: *"para que alguem do cliente possa abrir tarefas de melhorias/ajustes/erros para que eu possa
realizar daqui, sem que as conversas fiquem perdidas no whatsapp … pode ter acesso para gravação via mcp … assim o
claude já pode analisar diretamente de la"*. Administração ▸ **Melhorias** (`/melhorias`, `/melhorias/nova`,
`/melhorias/{id}`). ⚠️ **Não é "Tarefas"**: esse nome já é da tela de tarefas da equipe (produzir/transferir/pedir,
`services/tarefas.py`, 172) — por isso o módulo se chama Melhorias.
- Tabelas `melhorias` (tipo ERRO/AJUSTE/MELHORIA/PROCESSO, tela = href do menu + nome, prioridade, situação, versão),
  `melhoria_eventos` (comentário e troca de situação; `pelo_conector` = veio por chave/MCP → "Claude" na tela) e
  `melhoria_anexos` (arquivo privado `melhoria-`, ligado ao pedido ou a um comentário).
- A lista é da EMPRESA, não da loja; a loja de onde se abriu fica anotada.
- `melhorias.abrir` (Administrador e Gerente): ver, abrir, comentar, anexar. `melhorias.gerir` (Administrador):
  situação, prioridade, versão. Quem abriu cancela o próprio ABERTO e, em NO_AR/AGUARDANDO, confirma (CONCLUIDA) ou
  devolve (ABERTA). Quem abriu responder um AGUARDANDO devolve a EM_ANALISE sozinho.
- Conector: `melhorias`, `melhoria`, `anexo_da_melhoria` (a FOTO volta como bloco de imagem: a rota devolve
  `_imagem_mcp` e `routers/mcp._conteudo` o converte; o corte de 60 mil caracteres não vale para ela),
  `abrir_melhoria`, `comentar_melhoria`, `mudar_situacao_da_melhoria`, `anexar_na_melhoria`. O assistente do
  WhatsApp NÃO tem essas ferramentas (lista `_PERMITIDAS`).
- `smoke_melhorias` 22/22 (TestClient com contexto trocado).
- 🔑 **1.3.137 (15/12/2026, pedido do dono): aviso "Pedido de melhoria aberto"** (`melhoria_nova` em
  `notificacoes_loja.NA_HORA`), por e-mail (corpo com tela, prioridade e a descrição) e WhatsApp (modelo
  `botane_loja_melhoria_nova`, Utilidade — ⚠️ **ainda NÃO submetido à Meta**: por e-mail funciona já; telefone só depois
  de aprovado). Destinatários: os da loja de onde se abriu; se lá o aviso não está marcado/sem ninguém, os da MATRIZ
  (`melhorias._avisar`) — configurar na matriz basta para receber de todas.

## Avisos pelos números de outra loja (migração 230, 1.3.149, 16/12/2026)

🔑 Pedido do dono: "na filial, cadastra o número de avisos com a mesma configuração da matriz". **Não dá para repetir
o número**: `phone_number_id` é único entre lojas (o webhook acha a loja por ele) e o token não volta da tela (nem
Claude o digita). Então a loja APONTA para outra: `unidades.whatsapp_avisos_de` (CHECK ≠ id).
- `whatsapp._por_onde`: os candidatos próprios primeiro (pedido explícito → número do aviso → principal); nenhum
  conectado → os da loja emprestadora, na ordem DELA para o mesmo aviso (número do aviso → principal → os outros).
  A mensagem continua da loja que avisa (`id_unidade`), com o `id_whatsapp` do número emprestado — o envio usa a
  conexão do NÚMERO (`_conexao`), então sai com o token da Matriz sem copiar nada.
- Avisos (ligado, modelo, hora, antecedência) são da loja que avisa. A varredura de data (prêmio vencendo,
  aniversário) aceita número conectado na própria OU na emprestadora.
- Sem corrente: quem empresta não pode emprestar de outra, e só aparecem lojas ATIVAS, com número conectado, que não
  emprestam (`_lojas_com_numero`). `avisos_de` ausente no PUT = não mexe.
- ⚠️ A resposta do cliente chega na loja DONA do número (Recebidos da Matriz), e o "este número só envia avisos"
  indica o principal da Matriz.
- Tela: cartão "Avisos pelos números de outra loja" (`notificacoes/partes/avisos-de.tsx`), entre números e avisos.
- 🔴 **Aniversário duplicado** (achado ao ligar a Raiz no ar, 16/12 08:12, antes das 09:00): cliente SEM loja
  (`reserva_clientes.id_unidade IS NULL`) entra no aniversário de TODAS as lojas, e a trava da fila é por loja —
  com a Raiz avisando, o parabéns sairia duas vezes. O ANIVERSARIO da Raiz foi DESLIGADO no ar na hora; 1.3.150:
  `varrer` pula quem já tem ANIVERSARIO com a mesma chave (cliente:ano) em QUALQUER loja.
- No ar (16/12): Raiz com `whatsapp_avisos_de` = 1 e os avisos da Matriz (8 ligados; aniversário desligado até a
  1.3.150). 1.3.150 no ar e aniversário religado na Raiz em 16/12 08:21 — os 9 iguais aos da Matriz.
- Cobertura: `smoke_whatsapp_emprestado.py` (17, transação desfeita, sem API).

## Melhorias viram "tarefas" + só as telas do menu da pessoa (melhoria #4, 1.3.153, 16/12/2026)

🔑 Dono: *"Tratar as melhorias como Tarefa e não Pedido. Em telas, na melhorias, mostrar somente as ativas."* Textos da
tela, mensagens da API, rótulo do aviso (assunto do e-mail) e ferramentas do conector dizem "tarefa". O seletor Tela
usa `telasDisponiveis` (a regra do menu). ⚠️ O texto do modelo do WhatsApp `botane_loja_melhoria_nova` (e o corpo do
e-mail, que usa o mesmo texto) continua "Novo pedido de melhoria" — está na Meta; trocar exige submeter de novo.
- 🔑 16/12/2026 (1.3.154): modelo NOVO `botane_loja_tarefa_nova` submetido à Meta com OK do dono (Utilidade, pt_BR,
  "Nova tarefa de melhoria nº {{1}} ({{2}}) aberta na loja {{3}} por {{4}}: {{5}}. Veja e responda em Administração,
  Melhorias, no sistema."), em análise. O antigo `botane_loja_melhoria_nova` estava em análise e a Meta o
  reclassificou como Marketing — não se edita modelo em análise, por isso um nome novo. O código já usa o novo (o
  e-mail passa a dizer "tarefa" na hora); telefone neste aviso só depois de aprovado.
  O antigo `botane_loja_melhoria_nova` foi EXCLUÍDO na Meta em 16/12/2026 com OK do dono (nome bloqueado por 30 dias).
