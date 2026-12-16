# Infraestrutura e deploy

> Extraído do CLAUDE.md original (seções "O que já existe" e "Armadilhas já pagas").
> Consultar antes de mexer nesta área do sistema.

## O que já existe

- 🔑 **Erro não tratado fica no BANCO, não só no log da nuvem** (migração 112, 14/10/2026).
  No incidente das vendas do PDV (09 a 11/10) a mensagem que fechou o diagnóstico só existia na
  tela de Integrações, e o dono precisou colá-la; o log do App Platform ninguém lê. Agora:
  `exception_handler(Exception)` em `main.py` grava todo 500 em `erros_sistema` e responde
  *"Erro interno do sistema (registro N em Auditoria ▸ Erros)"*; os laços e as passadas dos
  agendadores (PDV, Omie, WhatsApp) gravam também. Lê-se em **Auditoria ▸ Erros** (`GET /erros`,
  chave `admin.auditoria`) e pelo conector (`erros_do_sistema`).
  ⚠️ **`erros.registrar` nunca levanta** — roda dentro do tratamento de outro erro, e subir
  trocaria a exceção que importa pela dele. Também imprime o traceback, para o caso de o banco
  ser o que caiu. Poda a si mesmo (90 dias) a cada cem registros.
  ⚠️ **Só o inesperado**: `HTTPException` (4xx) é resposta, não defeito, e não entra.
  ⚠️ **A agenda do Omie tinha o defeito que a do PDV teve**: erro de banco deixava a transação
  abortada, o `marcar` falhava e a busca se repetia a cada minuto. Agora ela desfaz — mas só
  quando o banco abortou (`TRANSACTION_STATUS_INERROR`): erro que não é de banco não aborta
  nada, e desfazer ali jogaria fora as notas que já tinham entrado na passada.

- 🔑 **O pool de conexões não tinha FILA, e a rajada do conector estourava em 500**
  (06/10/2026, log de produção colado pelo dono: `psycopg2.pool.PoolError: connection pool
  exhausted`). O `ThreadedConnectionPool` tem dez conexões e, com as dez em uso, a décima
  primeira leva erro NA HORA. O conector do Claude dispara consultas em rajadas de cinco a dez
  (a prévia de fusão de vários cadastros de uma vez), e parte voltava 500 sem nada estar
  quebrado — só ocupado por meio segundo. Cada chamada do `/mcp` usa a conexão duas vezes (a
  credencial, depois a rota por dentro), o que dobra a disputa.
  **A correção** (`database.get_conn`): um semáforo com as MESMAS vagas do pool faz o pedido
  esperar a vez (até 20 s); quem não consegue recebe **503 com frase e `Retry-After`**
  (`BancoOcupado`, tratado em `main.py`), não um traceback.
  ⚠️ **Aumentar o pool não é a saída**: o Postgres gerenciado tem teto de conexões por plano, e
  durante o deploy dois contêineres dividem esse teto.
  ⚠️ **Quem segura um cursor e abre OUTRO na mesma thread ocupa duas vagas.** Sob rajada isso
  vira espera longa em vez do erro imediato de antes — função que recebe `cur` usa o que
  recebeu, não abre o seu.
  ⚠️ Cobertura: bloco 5 do `smoke_concorrencia.py` — trinta pedidos juntos, três vezes o pool,
  nenhum 5xx. Sem a correção ele devolve `[200, 500]`.

- 🔑 **A logo sumia a cada deploy, e agora mora no BANCO** (migração 046, 31/08/2026). O
  filesystem do App Platform é EFÊMERO: `api/uploads/` some a cada publicação. O risco estava
  anotado desde o preparo da subida, com o Spaces como saída — mas para UMA imagem de até 2 MB
  o banco é a resposta mais honesta: ele já sobrevive ao deploy, já entra no backup do roteiro,
  e não pede bucket, chave nem segredo. **Este projeto já perdeu duas credenciais guardadas; a
  melhor credencial é a que não existe.**
  ⚠️ **Quem chama continua recebendo uma URL** e não sabe de onde ela vem — foi para isso que
  `api/arquivos.py` existe desde o começo, e é por isso que a troca coube em cinco pontos.
  ⚠️ **O `StaticFiles` virou rota, e ela é PÚBLICA como o estático era**: a logo aparece no topo
  de toda tela e no cabeçalho dos PDFs, e a `<img>` do navegador não manda cabeçalho de
  autenticação. O nome tem sufixo aleatório, então a URL não é adivinhável.
  ⚠️ **Cache de um ano, e é seguro PORQUE o nome muda a cada envio** — sem isso seria uma
  consulta ao banco por tela aberta. E `_nome_da_url` recusa `..`, subpasta e prefixo de fora.
  ⚠️ **O PDF recebe os BYTES**, não um caminho: ele DESENHA a logo, não a busca por HTTP.
  ⚠️ **A limpeza da versão anterior é na MESMA transação** da gravação: falhando, a antiga
  continua valendo. ⚠️ E no dia do deploy a logo **não migra sozinha** — ela já não existe no
  disco do servidor; é reenviar uma vez.
  ⚠️ No dia em que houver foto de produto ou anexo de nota — arquivo grande, muitos, servidos
  direto —, o Spaces volta a ser a resposta, e é só `arquivos.py` que muda.
  🔑 **Medido em 20/10/2026, antes de escrever o Spaces: a CDN JÁ EXISTE.** O App Platform tem a
  Cloudflare na frente, e ela guarda `/api/arquivos/*` pelo `Cache-Control: public, immutable`:
  a logo respondeu `cf-cache-status: HIT` com `Age` de 16 h; a foto de prato, `MISS` em ~0,8 s na
  primeira vez e `HIT` em ~0,08 s depois — também com `?w=480` (cada largura é uma URL). O PDF de
  850 KB, HIT. Ou seja: o banco só é lido uma vez por arquivo e por borda. O que o Spaces ainda
  daria é tirar os bytes do banco (tamanho e backup) — vale quando o banco crescer, não antes.
  Conferir de novo com `curl -sD - -o /dev/null <url> | grep -i cf-cache`.

## Armadilhas já pagas

- ⚠️ **"deploy readiness probe failed" sem log: ver QUAL componente falhou antes de mexer em
  código** (27/10/2026). A 1.1.141 não subiu e o `/saude` ficou na 137 — parecia a migração
  138 (a única com TEMP TABLE). Não era: o painel apontava o **web** ("não respondeu às
  verificações de integridade"), sem nenhuma mudança que afetasse o start. Um **Retry** no
  painel subiu o MESMO commit e a 138 rodou limpa. A implantação é tudo ou nada: com a web
  caindo, a API nova é descartada junto e a migração não fica no banco. Primeiro passo:
  Retry (sem push, sem bateria); só se falhar de novo, Runtime Logs do componente.

- 🔴 **Deploy que não chega ao ar: olhar o BUILD antes de suspeitar do autodeploy**
  (22/10/2026). O `/saude` ficou na 1.1.119 depois de dois pushes, e a causa era o buildpack
  Python da DO pedindo 3.13.17, que dava 404 no armazenamento deles. O `api/.python-version` foi
  preso em `3.13.13` até eles subirem o arquivo — ver `docs/deploy.md`. ⚠️ Para descobrir qual
  versão existe: `HEAD` em `https://apps-buildpack-python.fra1.digitaloceanspaces.com/python-<v>-ubuntu-22.04-amd64.tar.zst`.

- 🔴 **Bibliotecas Python com 79 avisos de segurança** (validação de 29/09/2026): starlette 0.38
  (negação de serviço no envio de arquivo — e o corpo é lido ANTES da checagem de login),
  python-multipart, pyjwt, cryptography, pillow, python-dotenv. Subiram para fastapi 0.142.1 +
  starlette 1.7.0 (presa no `requirements.txt`). Conferir antes de promover:
  `PYTHONUTF8=1 python -m pip_audit -r requirements.txt` (sem o `PYTHONUTF8` o Windows quebra
  lendo o arquivo). ⚠️ A FastAPI nova guarda cada router incluído como UM objeto em
  `app.routes` (`_IncludedRouter`): percorrer `app.routes` já não lista as rotas — use
  `app.openapi()["paths"]` ou desça pelos routers.
- 🔴 **`/api/docs` e `/api/openapi.json` respondiam no ar** a qualquer pessoa. Agora só existem
  com `DEBUG` ligado (`main.py`); `smoke_cabecalhos_seguranca` segura.
- 🔴 **Nenhum cabeçalho de segurança saía** (web nem API). Web: `next.config.mjs` (HSTS, moldura
  SAMEORIGIN, nosniff, referência, permissões, CSP de moldura/base/plugin/formulário). API:
  middleware com `setdefault` — a tela do OAuth mantém os dela, mais rígidos. ⚠️ Moldura
  SAMEORIGIN e não DENY: a Ajuda é um iframe do próprio site. ⚠️ A CSP não restringe script:
  o Next injeta script inline, e travar pede nonce por página.

- 🔴 **Next.js 16.3.1 tinha falha CRÍTICA de execução remota no otimizador de imagem**
  (GHSA-2xp9-vwfh-vxw4) — e `/_next/image` responde no ar. Subiu para 16.3.7 em 29/09/2026
  (`npm audit --omit=dev` limpo, `sharp` junto). Rodar `npm audit --omit=dev` antes de promover.
  ⚠️ Parar o `next dev` no meio deixa `.next/dev/types` cortado e o `next build` seguinte
  falha em TypeScript num arquivo gerado — apagar `.next/dev` e compilar de novo.
  🔴 **16.3.7 → 16.3.8 em 14/10/2026**: seis avisos altos (SSRF no otimizador de imagem,
  envenenamento de cache SSG/ISR, vazamento de Draft Mode, entre outros) e `source-map-js` 1.2.2.
  ⚠️ **`npm audit fix --omit=dev` APAGA as dependências de desenvolvimento do `node_modules`** —
  o Tailwind é uma delas, e o build seguinte morre com `Cannot find module '@tailwindcss/postcss'`.
  Depois dele, `npm install`; e se o erro persistir, é cache: apagar `.next` inteiro.
- ⚠️ **O IP do visitante no App Platform é o `do-connecting-ip`**, não o `X-Forwarded-For`
  (que lá é o servidor de entrada da DO — e o que o visitante escreve vem na frente dele).
  Ponto único: `seguranca.ip_do_cliente`.

- 🔑 **`timeout=` do smtplib é POR OPERAÇÃO, e são quatro — o pior caso era 80 s.** Conectar,
  STARTTLS, autenticar e enviar, 20 s cada. O roteamento do App Platform desiste em ~60 s e
  devolve **504 com página HTML**, então o que chegava na tela não era o erro do SMTP: era o do
  gateway, dizendo nada sobre a causa. Agora `email.entregar` tem **orçamento do envio inteiro**
  (`ORCAMENTO_ENVIO`, 20 s), reposto a cada passo com `s.sock.settimeout(_resta(ate))`.
  ⚠️ **O STARTTLS TROCA o socket** por um embrulhado em TLS — o prazo do anterior não acompanha,
  e sem repor depois dele os passos seguintes voltam a ficar sem prazo nenhum.
  ⚠️ **`settimeout(0)` não é "sem espera", é NÃO BLOQUEANTE** — a operação falha na hora com um
  erro que não parece tempo esgotado. Por isso `_resta` tem piso de 1 s.
  ⚠️ **A frase do erro leva o texto do socket de propósito**, porque é ele que separa as causas:
  *timed out* é pacote descartado (porta bloqueada na saída — o caso comum em nuvem),
  *Connection refused* é servidor ou porta errados, *Name or service not known* é o endereço.
  Sem isso os três viram "não foi possível enviar" e mandam procurar no lugar errado.
  ⚠️ `entregar` foi separado de `enviar` para **não tocar no banco**: dá para exercitar o prazo
  contra um endereço morto sem pôr o SMTP da casa em modo real — rastro que já custou uma
  credencial neste projeto. `smoke_email_prazo.py` usa 192.0.2.1 (TEST-NET-1, RFC 5737), que
  não é roteável: ninguém responde e ninguém recusa, que é exatamente o que a porta bloqueada faz.
  ⚠️ **Ainda pendente**: `enviar(cur, ...)` segura a transação do banco durante toda a conversa
  SMTP, nos três chamadores — inclusive na recuperação de senha, que é **rota pública**. Cada
  pedido prende uma conexão do pool por até 20 s. Ver `docs/o-que-falta.md`.

- ⚠️ **Domínio próprio: o certificado sobrevive ao desligamento, o roteamento não.** O sistema
  atende em `sistema.botanedeliecafe.com.br` (CNAME no HostGator → `botane-app-zqokg.
  ondigitalocean.app`; roteamento e certificado na DO). Aplicar um spec **sem o bloco
  `domains:`** desliga o domínio, e o sintoma engana: cadeado verde e **404 em tudo**. Quem
  responde a pergunta é o cabeçalho — `x-do-app-origin` presente quer dizer ligado, ausente
  quer dizer que a borda não sabe para qual app mandar. Por isso o bloco está no
  `.do/app.yaml`. ⚠️ Trocar o **primário** muda o `${APP_URL}` e obriga a **recompilar o
  `web`** no mesmo deploy (`NEXT_PUBLIC_API` é BUILD_TIME). O `.ondigitalocean.app` fica no
  `CORS_ORIGINS` de propósito: é a porta dos fundos no dia em que o DNS quebrar.
  `verificar_deploy.py` agora lê o endereço de dentro do JavaScript compilado e o compara com
  o host conferido — é a única forma de ver essa variável depois do build.

- ⚠️ **`ON CONFLICT (id_unidade, servico)` não pega linha com `id_unidade` NULL**: no Postgres
  nulos são distintos, então o UPSERT nunca conflita e cada gravação cria outra linha (o SMTP,
  que é da casa toda, sofreu disso). Quem garante a unicidade dessas linhas é o índice parcial
  `ux_integracao_global` (migração 012), e o `ON CONFLICT` precisa **nomeá-lo**:
  `ON CONFLICT (servico) WHERE id_unidade IS NULL`. Toda leitura da configuração global também
  filtra `AND id_unidade IS NULL`.

- ⚠️ **A API local pode estar rodando SEM `--reload`, e nada avisa** (15/09/2026). O
  `iniciar_local.ps1` sobe com `--reload`, mas o processo que estava de pé tinha sido iniciado
  **sem ele, no dia anterior**: mudança em `services/` não valia, e o sintoma foi a suíte
  falhando em sete checagens novas com o código certo no disco. A função pura devolvia o
  resultado novo quando chamada direto em Python, e a mesma regra pela API devolvia o antigo —
  **essa discordância é a assinatura de processo velho**, não de lógica errada. Conferir com
  `Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Select CommandLine` antes de
  caçar o defeito em outro lugar.

- ⚠️ **Matar o uvicorn no Windows pode deixar o worker órfão** segurando a 9200 — e o
  processo novo **sobe do mesmo jeito**, sem "address already in use". Os dois respondem
  alternadamente e metade dos pedidos volta do código velho (endpoint novo dando 404 no meio
  de um teste que já tinha passado). Ao reiniciar a API na mão, conferir se sobrou
  `multiprocessing-fork` órfão: `Get-CimInstance Win32_Process -Filter "Name='python.exe'"`.

- 🔑 **O agendador dispara na hora da CASA, não na do contêiner** (`FUSO_DA_CASA`,
  `agenda_integracao.agora_da_casa`, 04/09/2026, relato do dono). Ele configurou a busca para as
  20h em produção e **nunca havia registro daquela execução**. A suspeita era que a busca manual
  consumisse a cota do dia — não consumia: `regra.marcar`, único lugar que move
  `agenda_rodou_em`, tem exatamente dois chamadores, os dois agendadores.
  ⚠️ **A causa era o FUSO.** O agendador perguntava a hora ao sistema operacional
  (`datetime.now().astimezone()`), e o App Platform roda o contêiner em **UTC**: "20h" era
  avaliado contra 20h UTC, que são **17h em Brasília**. A busca não deixava de rodar — rodava
  três horas antes, e por isso nunca havia registro no horário escolhido.
  🔑 **É invisível em desenvolvimento**, porque a máquina de casa está no mesmo fuso que o
  código presumia. **Nenhuma suíte pegaria rodando normal** — todas rodam local. Por isso o
  `smoke_agenda_fuso.py` força o que só acontece no ar: um `agora` em UTC, e prova que o mesmo
  instante lido nos dois fusos dá respostas opostas.
  ⚠️ **O segundo efeito era pior porque é intermitente**: `agenda_rodou_em` volta do banco com o
  fuso da sessão (São Paulo) e o `agora` estava em UTC. Entre 21h e a meia-noite as datas
  divergem, e o `.date() >= .date()` fazia o agendador ora pular um dia, ora rodar duas vezes.
  Agora as duas datas são comparadas no mesmo fuso.
  ⚠️ **`tzdata` entrou no `requirements.txt` por causa disto.** `zoneinfo` lê a base do sistema
  operacional, e a imagem enxuta do deploy não a traz: sem o pacote, o próprio conserto
  levantaria `ZoneInfoNotFoundError` no start, em produção, falando de um fuso que ninguém
  tocou. Há queda para `-03:00` fixo **com aviso no log** — o Brasil não tem horário de verão
  desde 2019, então acerta hoje, e o aviso é o que impede a descoberta pelo relatório errado se
  ele voltar.
  ⚠️ **Se `agenda_rodou_em` estiver NULO**, não é o fuso: é `agenda_frequencia` ainda em
  `MANUAL`, a integração inativa, ou o processo não ficando de pé — o laço vive no `lifespan` e
  morre com o contêiner.

- 🔑 **A DIÁRIA só rodava se alguém estivesse acordado na hora marcada — e o dia inteiro
  passava em branco** (02/09/2026, pedido do dono). `deve_rodar` exigia
  `agora.hour == agenda_hora`: o disparo existia dentro daqueles sessenta minutos e em mais
  nenhum instante. Com a API parada às 4h — um deploy, um reinício, a máquina desligada — a
  busca daquele dia **simplesmente não acontecia**, e nada dizia isso: a tela mostrava a última
  sincronização, que uma busca manual tinha atualizado, e a agenda parecia em dia.
  **Medido na base local**: a diária das 4h do PDV tinha rodado pela última vez em **31/08**,
  com hoje sendo 02/09 — dois dias de notas e cupons perdidos, ou seja compra a menos e receita
  a menos no CMV, em silêncio.
  A regra virou a pergunta que a casa faz: *já buscou hoje?* Não tendo buscado e já passada a
  hora marcada, busca — assim que houver alguém para buscar.
  ⚠️ **Continua sendo UMA vez por dia.** Voltando depois de três dias fora do ar, roda uma vez e
  não três: quem responde é a DATA do último disparo, não quantos horários passaram. Três buscas
  seguidas só gastariam cota, e a janela adaptativa cobre o período inteiro numa ida só.
  ⚠️ **E a primeira configuração dispara logo**, quando a hora escolhida já passou — em vez de
  esperar até a madrugada seguinte. A tela diz isso.

- **PWA instalável** (19/08/2026): `app/manifest.ts`, `public/sw.js`, `app/offline/page.tsx`,
  `components/pwa.tsx` (registro + convite) e `scripts/gerar-icones-pwa.mjs` (roda na mão,
  usa sharp). Regras do service worker que **não se afrouxam**: a API (outra origem) e
  `/api` são ignoradas por completo — cachear serviria o saldo de um usuário para o próximo
  que entrasse no mesmo aparelho; HTML é network-first com a página `/offline` de reserva;
  só `_next/static/*` é cache-first (o nome tem hash). ⚠️ **Em dev o cache de estático é
  desligado** (`/sw.js?dev=1`), senão o HMR do Next serve pedaço velho e vira caça a bug que
  não existe. ⚠️ `apple-mobile-web-app-capable` está declarado à mão em `metadata.other`: o
  Next 16 só emite o nome padronizado, que o Safari entende do iOS 17.4 em diante.

- Testes (1.784 verificações de API): `smoke_fundacao.py` (47, 48 em base virgem), `smoke_cadastros.py` (55),
  `smoke_fichas.py` (55), `smoke_estoque.py` (170), `smoke_cmv.py` (63), `smoke_omie.py` (116),
  `smoke_notas.py` (70), `smoke_senha.py` (40), `smoke_email_prazo.py` (15), `smoke_sessao.py` (17), `smoke_lotes.py` (28),
  `smoke_relatorios.py` (44), `smoke_kits.py` (29), `smoke_conversao.py` (29),
  `smoke_producao.py` (46), `smoke_alertas.py` (28), `smoke_paginacao.py` (25), `smoke_ajustes.py` (48), `smoke_ciclos.py` (32),
  `smoke_grupos_cmv.py` (45), `smoke_utensilios.py` (23), `smoke_inventario_filtros.py` (50),
  `smoke_exportacoes.py` (110), `smoke_produto_do_omie.py` (31), `smoke_agenda_omie.py` (31), `smoke_pdv_legal.py` (156), `smoke_vendas.py` (69), `smoke_vinculo.py` (91),
  `smoke_transferencias.py` (47), `smoke_lojas_do_usuario.py` (26),
  `smoke_memoria.py` (37),
  `cenario_cafeteria.py` (57) e `cenario_semana.py` (54); mais
  `web/scripts/testar-sw.mjs` (17, sem navegador) e
  `web/scripts/verificar.mjs` (461, no Chrome, com fotos em `web/scripts/_fotos`).
  Todos idempotentes; os de CMV medem **delta** sobre a apuração anterior, porque o banco
  local já tem dado de outras rodadas.

## v1.2.0 — análise geral (30/10/2026)
Relatório inteiro em [`docs/analise-v1.2.0.md`](../../analise-v1.2.0.md).
- 🔑 **Pool que troca a conexão morta** (`database.py`): keepalive de TCP, `SELECT 1` na conexão
  parada há mais de `TESTAR_APOS` (30 s), a quebrada sai do pool (`putconn(close=True)`) e o
  rollback dela não levanta por cima do erro original. Nasceu do `/saude` em 500 no ar
  ("SSL SYSCALL error: EOF detected", 26/10).
- 🔴 **Dependência com falha conhecida é ponto de não retorno também**: o Next 16.3.8 tinha
  execução remota de código sem login, e ninguém olhava. `npm audit --omit=dev` (web) e
  `PYTHONUTF8=1 python -m pip_audit -r requirements.txt` (api) antes de promover. Next 16.4.6
  (1.3.17, 24/11/2026: a 16.4.3 tinha seis alertas moderados — cache entre parâmetros de rota,
  cookie HttpOnly na borda, SVG no otimizador de imagem; corrigidos a partir da 16.4.5),
  Pillow 13.0.0. O que sobra no `npm audit` (puppeteer-core, chromium-bidi, zod) é só da bateria
  do navegador e não vai ao ar.
- ⚠️ **O `next dev` dentro do Claude Code para sozinho quando a versão tem alerta**: o Next
  detecta o agente e sai com o aviso de segurança. Repetir o mesmo comando em até 5 minutos passa
  (recibo em `.next/dev/cache/next-agentic-upgrade-retries/`); na janela do dono não para.
- 🔴 **Sem conexão NÃO é sair da conta** (`lib/sessao.tsx`, `lib/api.ts`): só 401/403 do servidor
  apagam a sessão. Antes, qualquer falha do `/auth/me` ao abrir (rede, deploy, banco) e qualquer
  500/503 na renovação deslogavam. Tela `#sem-conexao` tenta sozinha a cada 5 s.
  `verificar-sessao-sem-conexao.mjs`. ⚠️ Foi a varredura de telas que achou: trocar `isMobile` no
  puppeteer recarrega a página no meio da navegação, o `/auth/me` era cortado e a sessão sumia.

## Navegador antigo: a guarda no <head> (09/12/2026, 1.3.78)
🔑 Pedido do dono: o tablet de um cliente ficava para sempre em "carregando…". Next 16 + React 19 pedem navegador
recente (Chrome/Edge 111+, Safari 16.4+, Firefox 111+); num aparelho mais velho o JS do sistema nem roda e a página
fica no texto que veio pronto do servidor, sem aviso nenhum.
- `components/guarda-navegador.tsx`: script **ES5** inline no `<head>` do layout raiz. Se o sistema não der sinal de
  vida (`components/sinal-de-vida.tsx`, um `useEffect` no layout raiz) 8 s depois do `load` (teto de 45 s), troca a
  tela por: o que fazer (atualizar Chrome e Android System WebView, ou o iPadOS), o **userAgent** do aparelho e o
  erro de JS, se houve — para o suporte saber a versão sem ir até lá — e os botões "Tentar de novo" e "Limpar e
  recarregar" (desregistra service worker e limpa caches: um SW velho dá o mesmo sintoma).
- ⚠️ O script tem de continuar ES5 (sem crase, seta, let/const): conferido com o acorn do Next em `ecmaVersion: 5`.
- `lib/sessao.tsx`: o `/auth/me` da entrada ganhou prazo de 25 s (cai no "sem conexão" com tentar de novo). Só
  ali: importação e reprocessamento demoram de verdade, um prazo global os quebraria.
- Cobertura: `web/scripts/verificar-guarda-navegador.mjs` (bloqueia os chunks do Next com userAgent de Chrome 64).
- Se o tablet do cliente for antigo DEMAIS para atualizar, a saída seria baixar o alvo de compilação (browserslist)
  e testar no aparelho — não feito: depende de saber a versão, que a própria guarda agora mostra.
- 🔴 **502 da API NUNCA chega com a frase no ar** (descoberto 15/12/2026, 1.3.147): o App Platform troca o corpo
  de qualquer 502 vindo do upstream pela página genérica ("Error code: 502 … via_upstream"; o navegador viu 504).
  Os 26 `status_code=502` ("o sistema de fora falhou": PDV, Omie, e-mail, tradução) ficam escritos assim, e
  `main._http_erro` responde 424 com o mesmo `detail`. Local (sem gateway) o 502 aparecia normal — por isso
  ninguém viu. smoke_pdv_preparo §6.

## Valor repetido vira 409 com frase; foto que não abre não derruba a rota (16/12/2026, 1.3.159)

- `main.py` `_valor_repetido`: `psycopg2.errors.UniqueViolation` sem tratamento sai como **409** "Esse valor já
  está em uso em outro cadastro (campo valor)", e continua registrado em Auditoria ▸ Erros. Era 500 mudo (3× em
  15/12, código de impressora do PDV — esse caminho em si já tinha sido corrigido na 1.3.144). A rota que deveria
  conferir antes continua devendo a frase dela; isto é a rede. A expressão lê `Key` e `Chave` (o Postgres local
  responde em português).
- `arquivos.redimensionada`: imagem que o Pillow não abre (produto 2665, 4× em 04/12) devolve `None` e a rota
  entrega o arquivo como foi gravado.
- (1.3.160) **Laço do WhatsApp com um `try` por serviço** (`whatsapp._passo`): eram oito num bloco só, e o
  primeiro que estourasse pulava e-mails, assistente e bom dia naquele ciclo. ⚠️ O painel de pedidos NÃO pausa com
  a aba escondida, de propósito: ele toca o som do pedido novo/chamado, e quem deixa a aba atrás conta com isso.

## Versão 1.4.00 (16/12/2026, pedido do dono)

🔑 "agora vamos atualizar a versão para 1.4.00": a série 1.3 terminou na 1.3.160. A partir daqui a numeração segue
1.4.01, 1.4.02… (duas casas, como o dono escreveu). Nada no sistema compara versões como número — `VERSAO` em
`api/main.py` é só texto, mostrado no `/saude`, nos erros e nas melhorias.
