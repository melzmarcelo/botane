# Reservas

> O módulo de reserva de mesa: parâmetro da loja, configuração, e — depois —
> salões, mesas, agenda e a reserva em si.
> Leia antes de mexer neste módulo.

O estudo que originou tudo está em [`../reservas-esboco.md`](../reservas-esboco.md),
com a revisão de 14/09/2026 no fim. O protótipo navegável, que é onde as telas
foram acertadas com o dono antes de existirem, está em
[`../../apresentacao/reservas-prototipo.html`](../../apresentacao/reservas-prototipo.html).

## O que já existe (migração 068, 14/09/2026)

🔑 **Pedido do dono:** *"isto tudo vai ser habilitado via parâmetro na loja,
podemos iniciar criando este parâmetro e colocando no menu, caso habilitado a
opção de Reservas. E a primeira tela que é as configurações, e também, caso
tenha habilitado, disponibilizar nas permissões dos usuários os itens de Reserva
que vamos criando."*

- **`parametros.reservas_ligado`** é o interruptor, uma loja de cada vez.
  ⚠️ **Ele mora em `parametros`, não em `reserva_config`**: é de lá que a tela de
  Lojas já lê e escreve (`_CAMPOS_PARAM` sai do próprio modelo Pydantic, então
  o GET e o PUT o conhecem sem uma linha a mais) e é de lá que o `/auth/me`
  responde ao menu sem uma consulta extra. `reserva_config` guarda **como** o
  módulo se comporta; `parametros` diz **se** ele existe nesta loja.

- 🔑 **Ligar muda TRÊS coisas, e é isso que justifica o interruptor existir.** O
  commit anterior (`b3c21b5`) tinha acabado de tirar da tela de Lojas dois
  interruptores que ninguém lia — configuração que não muda nada ensina que a
  tela mente. Este muda: (1) o grupo Reservas no menu, (2) o acesso às telas e
  (3) a oferta das chaves `reservas.*` no catálogo de permissões.

- **Três permissões**: `reservas.ver`, `reservas.editar`, `reservas.configurar`.
  A divisão é a mesma que Transferências já faz entre enviar e receber: quem
  atende o telefone precisa marcar e cancelar, e não precisa poder mudar o
  horário de funcionamento da casa.

- **A primeira tela é `/reservas/configuracoes`**: horário de funcionamento,
  permanência e as regras da reserva.

## As armadilhas que este primeiro corte já pagou

- ⚠️ **`response_model` recorta o que não está no modelo.** `reservas_ligado`
  foi acrescentado ao dict de `/auth/me` e voltou **nulo**: faltava em
  `MeResponse`. É a mesma armadilha que o `porcao_qtd` da ficha já tinha pago —
  campo novo numa resposta com `response_model` precisa dos DOIS lugares.

- ⚠️ **A migração 002 re-semeia os papéis de sistema a cada start, e roda ANTES
  desta.** "Administrador: tudo" é um `CROSS JOIN permissoes` — só que, na
  primeira subida depois do deploy, o catálogo dela ainda não tem `reservas.*`.
  O administrador ficaria sem as chaves até o restart SEGUINTE, e um módulo que
  só funciona na segunda vez que o servidor sobe é o tipo de coisa que ninguém
  relaciona à causa. Por isso a **068 concede explicitamente**: Administrador e
  Gerente por regra, e **Salão** ganha ver e editar (garçom e recepção são quem
  atende o telefone). ⚠️ Conceder não liga nada — o módulo segue desligado em
  toda loja, e até lá as chaves nem aparecem no catálogo.

- ⚠️ **O catálogo de permissões pergunta "alguma loja", não "a loja atual"**
  (`ligado_em_alguma_loja`). Papel é global — não tem loja —, então filtrar pela
  loja do seletor faria o catálogo mudar conforme a loja escolhida, e um papel
  montado numa loja pareceria quebrado na outra.

- ⚠️ **Esconder do catálogo NÃO revoga nada.** Quem já tem a chave continua com
  ela, e as rotas continuam exigindo a permissão. Desligar o módulo é tirar da
  vitrine, não confiscar: religar devolve a lista como estava, sem ninguém ter
  de refazer papel. Quem recusa uma loja desligada é a trava do router (409),
  não a ausência da permissão.

- ⚠️ **A suíte precisou MONTAR o estado virgem, e a razão é outra checagem
  dela.** A seção 7 prova que desligar não apaga a configuração; logo a rodada
  seguinte encontrava a semana da rodada anterior e a seção 4 acusava de defeito
  exatamente o comportamento que a 7 exige. Quatro checagens caíram na primeira
  bateria por isso. Suíte que afirma "nasce assim" tem de apagar antes.

## As decisões de desenho

- 🔑 **São TRÊS horas por dia, não uma.** `abre` e `fecha` são a loja;
  `ultima_reserva` é até quando a agenda aceita marcar. O site que a casa usa
  hoje anuncia "Ter-Sex 09h30–17h00", e 17h ali é a **última reserva** — a casa
  continua aberta depois disso. A diferença entre as duas é exatamente a
  permanência de quem senta por último.

- 🔑 **`reserva_horarios` é TABELA, não campo.** Sábado abre 9h e fecha 18h30;
  terça a sexta abrem 9h30 e fecham 18h. Um par `abertura`/`fechamento` na
  configuração não teria como dizer isso, e `dias_fechados` como lista só
  responderia metade.

- ⚠️ **`dia_semana` é ISO: 1 = segunda … 7 = domingo**, igual ao
  `parametros.fechamento_dia_semana` que já existia, e igual ao que
  `extract(isodow from data)` devolve. **NÃO** é o `dow` do Postgres (0 =
  domingo) nem o `Date.getDay()` do JavaScript. O servidor manda a semana pronta
  com nome e ordem, justamente para não haver um segundo jeito de contar os dias
  dentro da tela. Duas convenções de dia da semana no mesmo sistema não dão erro
  em lugar nenhum: só marcam no dia errado.

- 🔑 **A permanência não descreve a casa: ela DECIDE disponibilidade.** É o que
  diz quando a mesa das 12h volta a aparecer como livre. Curta demais vende mesa
  ocupada; longa demais recusa mesa vazia. Nenhum dos dois erros aparece na
  tela — os dois aparecem no salão. Por isso é faixa (café 60, almoço 90, tarde
  60) e não um número só: um valor para o dia inteiro erra nas duas pontas.

- ⚠️ **Faixas de permanência não podem se sobrepor** (validado no modelo).
  Sobrepondo, duas respostas valeriam para a mesma hora e o cálculo pegaria a
  primeira — a mesa liberaria num horário que depende da ORDEM das linhas.

- 🔑 **A casa nasce FECHADA em todos os dias, e a tela DIZ isso.** Semear
  "segunda a sábado, 9h às 18h" faria a agenda afirmar um horário que ninguém
  conferiu. Mas nascer fechada sem avisar pareceria pronta — então o servidor
  devolve `dias_abertos` e a tela mostra o aviso. ⚠️ **As faixas, ao contrário,
  já nascem preenchidas**: elas não afirmam que a casa abre, só dizem quanto
  tempo uma refeição dura, e nascer vazio esconderia o conceito.

- ⚠️ **Dia fechado GUARDA o horário dele**: reabrir a segunda não obriga a
  redigitar. Por isso a validação da janela vale mesmo com o dia desmarcado —
  deixar passar um par inválido enquanto está fechado só adiaria o erro.

- ⚠️ **A configuração nasce na PRIMEIRA VISITA** (`_garantir`), como
  `parametros`. Semear na criação da loja obrigaria a lembrar disto em dois
  lugares, e o segundo nasceria sem — e ainda deixaria de fora as lojas que já
  existiam antes do módulo. ⚠️ As faixas só são semeadas quando **não há
  nenhuma**: semear uma a uma com `ON CONFLICT` faria a faixa que a casa apagou
  de propósito voltar sozinha na visita seguinte.

- ⚠️ **As faixas são REESCRITAS no salvar; os horários, ATUALIZADOS.** Faixa é
  regra de cálculo e ninguém aponta para ela — casar linha a linha só abriria
  caminho para faixa órfã. Já os sete dias têm chave (loja, dia) e precisam
  continuar existindo: apagar e reinserir faria a semana sumir dentro da
  transação, e um erro no meio deixaria a loja sem horário nenhum.

- ⚠️ **A configuração FICA na limpeza da base** (`PRESERVADAS` em
  `limpar_dados.py`): horário e permanência descrevem a casa, não a operação.
  🔑 **Mas as reservas em si, quando existirem, vão para `OPERACAO`** — elas
  apontarão para pessoas e mesas, que saem no TRUNCATE, e o guarda do script vai
  apitar no dia em que a tabela nascer.

## Salões e mesas (migração 069, 14/09/2026)

🔑 **Pedido do dono:** *"para controle interno, ter o cadastro de salões, cadastro de
mesas, lugares por mesas."*

- 🔑 **O salão entra ENTRE a loja e a mesa**, e não é hierarquia decorativa: desligar o
  salão tira as mesas dele da disponibilidade sem apagar cadastro nenhum — é a Varanda no
  inverno, o Mezanino que só abre no fim de semana. Sem ele, a casa teria de desligar mesa
  por mesa e lembrar de religar todas.
  ⚠️ **`_mesas_vivas` exige as DUAS condições** (mesa ativa E salão ativo). Olhar só
  `mesas.ativo` faria o salão desligado continuar recebendo reserva, e ninguém entenderia.

- 🔑 **`lugares` e `capacidade_max` são dois números.** Lugares é o confortável; máximo é
  com a cadeira extra. A **alocação usa o máximo**, o relatório de ocupação usa os lugares.
  Um campo só obrigaria a escolher entre mentir para o cliente e recusar mesa que caberia.
  ⚠️ A coerência é verificada entre o valor NOVO e o que FICA, não entre dois novos: quem
  manda só `lugares` num PUT é comparado ao máximo já gravado. Sem isso dava para subir os
  lugares acima do máximo antigo e o banco só reclamaria no `UPDATE` seguinte.

- 🔑 **`junta_com` é RELAÇÃO, não atributo**, e é assim que um grupo de 8 senta em duas
  mesas de 4 sem ninguém cadastrar uma "mesa 7+8" que não existe no salão.
  ⚠️ **Vale nos dois sentidos, e quem garante é `casar_junta`.** Gravar de um lado só
  deixaria a alocação achando um par que a outra mesa não conhece — a 07 diria "encosto na
  08" e a 08 diria "não encosto em ninguém", e qual vale dependeria de por onde a consulta
  entrou.
  ⚠️ **Desfaz a junta anterior dos DOIS lados antes de criar a nova**, senão trocar o par
  da 07 da 08 para a 09 deixaria um triângulo que nenhuma das três descreve.
  ⚠️ **"Não mandou" e "mandou nulo" são coisas diferentes** — o router separa por
  `model_fields_set`. Sem isso, renomear a mesa 07 soltaria a 08 sem ninguém pedir.
  ⚠️ Mesas de salões DIFERENTES podem encostar (a da porta da varanda com a do canto do
  principal): a lista de candidatas exclui só a própria mesa.

- 🔑 **`maior_grupo` existe para comparar com `teto_online`**, e viaja nas duas respostas
  (salão e configuração). Se o teto do site passar do que a maior mesa — ou junta —
  acomoda, **quem pedir mais não acha horário nenhum e não sabe por quê**: a tela de
  disponibilidade não tem como explicar que o problema é o cadastro. Foi uma das duas
  descobertas do protótipo.

- ⚠️ **Chave composta `(id, id_unidade)` em `saloes`**, com a `mesas` se pendurando nela.
  Sem isso nada impediria uma mesa da loja A de apontar para um salão da loja B, e o erro
  só apareceria no dia em que a filial mostrasse uma mesa que não é dela.

- ⚠️ **Salão com mesa NÃO se exclui** (409, com a mensagem mandando desligar): o
  `ON DELETE CASCADE` da chave composta levaria as mesas junto, e com elas a resposta para
  "onde aquela reserva de agosto sentou".

- ⚠️ **Mesa se exclui enquanto ninguém sentou nela — e quem vai barrar é o BANCO.** Quando
  `reserva_mesas` nascer, a chave estrangeira dela recusa apagar mesa que já hospedou
  reserva, e a rota passa a devolver o erro sem ninguém ter de lembrar de acrescentar a
  regra. Mesma escolha de `_quem_referencia` em `limpar_dados.py`: perguntar ao Postgres em
  vez de manter uma lista que envelhece.
  ⚠️ Apagar solta a vizinha ANTES do `DELETE`: o `ON DELETE SET NULL` faria isso, mas
  depois — e a resposta desta transação já teria saído com o valor velho.

- ⚠️ **Cada recurso com o seu endereço, e não um PUT que reescreve tudo** (ao contrário da
  configuração). Ali as faixas não são apontadas por ninguém; aqui a mesa vai ser, e apagar
  e reinserir a cada gravação trocaria o `id` da mesma mesa física — a reserva de sábado
  passaria a apontar para outra.

- ⚠️ **`pos_x`/`pos_y` já existem e o mapa NÃO entra agora.** A recepção precisa saber *se
  cabe às 20h*, e isso a regra de disponibilidade responde sem desenho nenhum. As colunas
  ficam para não precisar de migração no dia.

## A usabilidade do cadastro (mesmo dia, depois de ver a tela)

🔑 **Pedido do dono:** *"daria para melhorar a usabilidade do cadastro do salão,
principalmente no cadastro de mesas que pode se tornar bem extenso. Poderia ser separado
por salão."*

- 🔑 **Um salão de cada vez, em abas.** A primeira versão empilhava um cartão por salão: a
  página crescia com o total de mesas da CASA. Agora ela tem o tamanho de um salão.
  ⚠️ A aba mora no ENDEREÇO (`useEstadoNaUrl`, sem atraso — aba é clique, não digitação),
  então recarregar, voltar e guardar o link caem no mesmo salão. Endereço apontando para
  salão que já não existe cai no primeiro, em vez de numa tela vazia sem explicação.
- 🔑 **A edição do salão foi para DENTRO da aba dele.** Antes havia uma tabela de salões no
  topo e os cartões embaixo — duas respostas para "onde eu mexo neste salão".
- ⚠️ **O seletor de junta continua oferecendo mesas de OUTROS salões** (a da porta da
  varanda encosta na do canto do principal), mas o nome do salão viaja junto na opção:
  "03" sozinho não diz de onde é.
- 🔑 **`POST /reservas/mesas/em-lote`** monta o salão de uma vez. É o trabalho real do
  cadastro, e acontece uma vez só — no dia em que a casa entra no sistema, que é
  exatamente quando ninguém tem paciência para clicar "+ mesa" doze vezes.
  ⚠️ **Pula os nomes já usados em vez de recusar o lote**: o nome é único por LOJA, e "já
  existe a 03" seria resposta inútil para quem só quis mais dez mesas. A busca do nome
  livre tem teto — sem ele, um prefixo que colidisse com tudo faria o laço rodar para
  sempre segurando a transação, e o sintoma seria a tela pendurada, não um erro.

## O ajuste do cadastro — primeira entrega (migração 106, 06/10/2026)

🔑 **Pedido do dono:** *"fazer um protótipo e análise para ajustar o cadastro de Salão"*. O
estudo é [`docs/salao-estudo.md`](../salao-estudo.md) e o protótipo
`apresentacao/salao-prototipo.html` — seis mudanças em três entregas. Esta é a primeira: as
três que **não mexem na regra de disponibilidade**.

- 🔑 **A mesa se edita num PAINEL, com Salvar e Desfazer.** Cada campo da tabela gravava ao
  perder o foco: um número digitado errado já valia para a disponibilidade no instante em que o
  cursor saía, e nada dizia que tinha gravado. Agora a tabela só mostra; clicar na linha abre a
  mesa ao lado, numa CÓPIA, e nada vale antes do Salvar.
  ⚠️ **Só vai no corpo o que MUDOU** — e a junta só se foi mexida: ausente é "não falei dela",
  nulo é "desfaça" (a regra de `model_fields_set` do router continua valendo).
  ⚠️ **Lugares e máximo são botões de − / +**, e um arrasta o outro: subir os lugares acima do
  máximo sobe o máximo junto. A coerência é a do banco, resolvida antes de virar erro.
  ⚠️ **Recusa do servidor mantém o rascunho na tela**, para a pessoa corrigir sem redigitar.
  ⚠️ O nome do salão também ganhou Salvar; "Atende" continua imediato — é interruptor.
  ⚠️ **Excluir mesa passou a pedir confirmação** (era um clique na linha).

- 🔑 **Características da mesa** (`mesas.caracteristicas text[]`): JANELA, SOFA, ACESSIVEL,
  CADEIRAO, TOMADA, COBERTA. ⚠️ **Lista FIXA, conferida pelo banco e pelo Pydantic** — texto
  livre viraria três grafias para a mesma janela, e um filtro que não acha nenhuma. Acrescentar
  uma é migração de uma linha. ⚠️ **Só INFORMA**: a disponibilidade não lê a coluna.
  ⚠️ O dono não respondeu se as seis servem — foram as do protótipo. Trocar a lista é barato.
  ⚠️ Gravadas sem repetição e em ordem, para a mesa não "mudar" pela sequência dos cliques.

- 🔑 **A tela confere o próprio cadastro.** `GET /reservas/salao` passou a devolver
  `teto_online`, e a tela avisa quando o site aceita mais gente do que cabe — o aviso só
  existia na Configuração, e quem cria o problema é quem mexe nas mesas.
  `GET /reservas/salao/simular?pessoas=N` (`services/reservas.onde_sentaria`) responde onde o
  grupo sentaria com o salão VAZIO.
  ⚠️ **É a `alocar` da agenda chamada com nenhuma mesa presa**, não uma segunda conta: duas
  versões divergiriam na primeira mudança, e a conferência prometeria o que a agenda não
  entrega. A tela também não refaz — cada posição do controle consulta o servidor.
  ⚠️ Confere o CADASTRO, não o dia: "há mesa às 20h de sábado" é da disponibilidade.

- **Ficou para as próximas entregas** (ver o estudo): a planta do salão (`pos_x`/`pos_y`
  continuam sem uso), a junta como CONJUNTO de N mesas com capacidade própria, e os dias em que
  o salão abre / "aceita reserva pelo site". ⚠️ As duas últimas mudam `_mesas_vivas` e
  `alocar` — a suíte de disponibilidade ganha os casos ANTES de a regra mudar.

- Cobertura: bloco `9b` do `smoke_reservas_salao.py` (o salão A/B/C/D conferido à mão) e as
  checagens do painel no `verificar.mjs`.

## A planta do salão — segunda entrega (migração 108, 07/10/2026)

🔑 **Pedido do dono:** *"vamos iniciar pelo salão"* — a segunda entrega do estudo: as mesas
desenhadas onde estão. Só DESENHO: a disponibilidade não lê formato nem posição (a suíte
confere que "onde o grupo senta" responde igual antes e depois).

- 🔑 **`mesas.formato`** (REDONDA, QUADRADA, RETANGULAR; padrão QUADRADA) e o uso, enfim, de
  `pos_x`/`pos_y`, que existiam desde a 069. O formato se edita no painel da mesa, com o
  Salvar dela; ⚠️ a planta desenha o RASCUNHO da mesa aberta — mudar o formato já muda o
  desenho antes de gravar.
- 🔑 **Arrastar é RASCUNHO; quem grava é o "Salvar planta"** — `PUT /reservas/salao/planta`,
  com todas as mesas no mesmo corpo. Um PUT a cada soltar do mouse seria o "grava ao sair do
  campo" que a primeira entrega tirou. ⚠️ **Tudo ou nada**: mesa de outra loja recusa o corpo
  inteiro (404).
- ⚠️ **Mesa sem posição é arrumada em fileiras**, abaixo das posicionadas, e o Salvar grava
  TODAS as do salão, inclusive as arrumadas: senão a fileira mudaria de lugar a cada mesa
  fixada.
- ⚠️ **Clique abre, arrasto move**, separados pela DISTÂNCIA (5 px), não pelo tempo. As setas
  movem a mesa em foco de um passo da grade (30) — arrastar não pode ser o único jeito.
  `touch-action: none` só NA MESA: o dedo no fundo rola a planta, que no celular é mais larga
  que a tela.
- ⚠️ **A linha entre duas mesas MOSTRA a junta já cadastrada**; não cria junta. Criar pela
  planta vem com os conjuntos, na terceira entrega.
- 🔑 **A tela abre na PLANTA; a Lista fica num botão**, e a escolha mora no endereço
  (`?ver=lista`). ⚠️ As fases antigas do `verificar.mjs` falam da tabela e passaram a abrir com
  `ver=lista`.
- ⚠️ **`bg-fundo2` não existe no tema** — a primeira entrega usou a classe nos botões de −/+ e
  no formulário de lote, e eles ficaram sem fundo sem ninguém notar. É `bg-superficie2`.
- **Fora, de propósito** (ver o estudo): paredes e escala real, ocupação ao vivo na planta,
  mesa que muda de salão arrastando. A planta é do CADASTRO, não da operação — o dono ainda
  não respondeu se quer ver na agenda as mesas ocupadas.
- Cobertura: bloco `9c` do `smoke_reservas_salao.py` e o bloco da planta no `verificar.mjs`.

## Conjuntos de mesas e os dias do salão — terceira entrega (migração 109, 07/10/2026)

🔑 **As duas mudanças que mexem na regra que responde "tem mesa?"**, com as duas decisões do
dono (07/10/2026, respondidas com *"segue"* às propostas): **(1)** o conjunto vale pela
capacidade que a casa INFORMA, mesmo abaixo da soma dos máximos; **(2)** os dias do salão são
por dia da semana, sem horário por ora.

- 🔑 **A junta virou CONJUNTO**: `mesa_conjuntos` (capacidade própria) + `mesa_conjunto_itens`.
  De 2 a 4 mesas; a mesma mesa pode estar em mais de um (05+06 e 05+06+07); pode atravessar
  salões. Rotas `POST/PUT/DELETE /reservas/conjuntos`. ⚠️ O PUT muda só a CAPACIDADE: outro
  grupo de mesas é outro conjunto.
  - ⚠️ **`mesas.junta_com` foi descontinuada**: a 109 converte cada par num conjunto de duas
    (capacidade = soma, como era) e zera a coluna — o que a faz idempotente pelo próprio dado.
    A coluna fica, vazia; nenhum código a lê. `casar_junta` e o campo no `MesaUpdate` saíram
    (um PUT só com `junta_com` responde 400, "nada para alterar").
  - ⚠️ **O mesmo grupo de mesas não vira dois conjuntos** (409): com capacidades diferentes,
    qual valeria dependeria da ordem da consulta.
  - ⚠️ **Apagar a mesa apaga o conjunto INTEIRO**: "05+06+07 acomoda 12" sem a 07 não é um
    conjunto de 8, é um número que ninguém informou. E conjunto que ficou com UMA mesa (apagada
    por SQL cru, como fazem as suítes) não vale — `HAVING count(*) >= 2` em `conjuntos_vivos`.
- 🔑 **`alocar(mesas, presas, pessoas, conjuntos)`**: mesa sozinha primeiro (a menor que
  serve); depois o MENOR conjunto que serve, com todas as mesas livres — no empate, o que
  prende menos mesas. ⚠️ **O conjunto vale inteiro ou não vale**: `conjuntos_vivos` recebe as
  mesas JÁ filtradas e descarta o que tem mesa desligada, em salão fechado naquele dia ou fora
  do site. As duas listas não têm como divergir.
- 🔑 **`saloes.dias_semana`** (ISO, nunca vazio — salão sem dia é salão DESLIGADO, e para isso
  existe o `ativo`) e **`saloes.aceita_site`**. Quem lê é `_mesas_vivas(cur, id, dia, origem)`:
  - **com `dia`** (disponibilidade, marcar, remarcar, lugares da agenda) só entram os salões
    daquele dia da semana; **sem `dia`** a pergunta é sobre o CADASTRO e todos os ativos contam;
  - **com `origem="SITE"`** saem os salões fora do site. `routers/publico.py` passa a origem
    na disponibilidade; `criar` usa a do corpo. ⚠️ **Remarcar é sempre do balcão**: vale o dia
    novo e todos os salões dele, inclusive os fora do site.
  - ⚠️ A lista vazia tem DOIS motivos, e a mensagem separa: "Nenhuma mesa ativa cadastrada" ×
    "Nenhum salão atende neste dia da semana".
- 🔑 **`maior_grupo_site`** em `GET /reservas/salao`: o aviso do teto compara com o que o SITE
  consegue sentar. `simular` ganhou `dia_semana` e `site` ("e numa terça?", "e pelo site?").
- ⚠️ **O texto do salão para o cliente, previsto no estudo, ficou FORA**: o site não deixa
  escolher salão, e campo que ninguém lê é cadastro que envelhece.
- **Tela**: `conjuntos.tsx` dentro do cartão do salão — "+ conjunto" liga o modo de marcar, e
  aí clicar numa mesa da PLANTA a marca em vez de abrir (e ela não arrasta nesse modo); os
  mesmos botões existem na seção, para a lista, o celular e as mesas de outro salão. A
  capacidade de um conjunto já criado tem o próprio "Salvar"; desfazer pede confirmação.
  Nome, dias e site do salão têm um "Salvar salão" só ("Atende" continua imediato). O
  "junta com" saiu do painel da mesa, que agora lista os conjuntos dela. `Passo` foi para
  `passo.tsx`.
- Cobertura: `smoke_reservas_salao` (3, 4, 5, 9d), `smoke_reservas_disponibilidade` (13d — a
  regra num dia real: capacidade informada, menor conjunto, dias, remarcar, site e a página
  pública) e o bloco de conjuntos no `verificar.mjs`.
- **Ainda fora** (ver o estudo): horário por salão, o cliente escolher o salão no site, e a
  planta na operação (mesas ocupadas às 20h).

### Três armadilhas de TESTE que esta fatia pagou

Nenhuma era defeito de produto, e as três são da mesma família — **o teste afirmando ter
esperado por algo que não provava o que ele achava**:

- ⚠️ **`clicarQuando` recebia a fonte de uma RegExp, e o rótulo dos botões começa com
  "+".** Escapar aquilo custou duas tentativas (a barra se perdia no caminho até o
  arquivo), e `new RegExp("+ salão")` estourava com "nothing to repeat" — derrubando a
  bateria INTEIRA, não só a checagem. Agora casa por **texto puro**: botão se identifica
  pelo que está escrito nele, e regex ali só acrescentava uma linguagem a mais para errar.
- ⚠️ **`esperarTexto` inclui o VALOR DOS CAMPOS.** A fase esperava por "Principal …" logo
  depois de DIGITAR esse texto no input do salão novo: a espera casava no mesmo instante
  com o que a própria bateria tinha escrito, e o endereço era lido antes de a ida ao
  servidor voltar. O texto estava certo e mesmo assim não provava nada. Agora espera o
  ENDEREÇO. ⚠️ É a mesma propriedade que, do lado oposto, fez uma checagem procurar em
  `innerText` o nome de uma faixa que morava num `<input>`.
- ⚠️ **Espera fixa de 1,5 s numa tela que carrega por XHR** (o seletor de versão da ficha):
  passou em duas rodadas e caiu na terceira, sem ninguém tocar na tela. Virou
  `waitForSelector`.

## A regra de disponibilidade e a reserva (migrações 070, 14/09/2026)

🔑 **É o coração do módulo, e onde a maioria dos sistemas de reserva erra.** Mora em
`services/reservas_agenda.py`, num lugar só: a tela consulta a MESMA regra que a gravação
aplica. O protótipo já a implementava em JavaScript e serviu de especificação executável.

A regra: as candidatas são as mesas **ativas de salões ativos**; uma mesa está presa se
alguma reserva viva cruza `[hora, hora + permanência + folga)`; cabe se houver mesa livre
com `capacidade_max >= N` — **a menor que serve** — ou uma junta com as duas livres.

- ⚠️ **"Esgotado" depende do TAMANHO DO GRUPO.** Às 12h pode não haver mesa para 6 e haver
  para 2. Por isso a tela pergunta as pessoas **antes** do horário: a ordem é a regra, não
  preferência de layout.
- ⚠️ **Contar lugares livres não serve.** Seis lugares livres numa mesa de 2 e numa de 4 não
  sentam um grupo de 5. A regra aloca MESA.
- 🔑 **Mesa inteira ganha da JUNTA, e isso é produto.** Juntar mesas é trabalho físico e
  fragmenta o salão: só se faz quando não há mesa que sirva. ⚠️ A primeira versão da suíte
  esperava a junta com a mesa de 6 ainda livre e **acusou de defeito o comportamento certo**.
- 🔑 **A menor mesa que serve, não a primeira que couber.** Pôr um casal na mesa de 8 é o que
  faz o grupo de 8 não caber meia hora depois — e a recusa apareceria como "esgotado" sem
  nada no salão estar cheio.
- ⚠️ **Reserva PENDENTE segura a mesa.** Só `CANCELADA` e `NAO_COMPARECEU` soltam.
  `ENCERRADA` continua segurando: a mesa FOI usada, e a agenda tem de continuar explicando
  por que esteve ocupada.
- ⚠️ **Verificação e gravação na MESMA transação**, com `pg_advisory_xact_lock` por
  (loja, dia). É o caso que define a arquitetura — conferir e depois gravar é onde o
  overbooking nasce. Precedente da casa: `SELECT … FOR UPDATE` no razão, o lote de reembolso
  do outro sistema.
- ⚠️ **O teto e a antecedência valem para o SITE, não para o balcão.** Quem liga fala com
  uma pessoa, e essa pessoa pode aceitar um grupo maior sabendo que vai juntar mesas na mão.
- ⚠️ **`reserva_bloqueios` é diferente de fechar o dia da semana**: o horário vale toda
  semana, o bloqueio vale uma vez. Resolver o Natal desmarcando a quarta fecharia todas as
  quartas do ano. E o bloqueio **não cancela o que já estava marcado** — a casa precisa da
  lista para ligar para cada um; a resposta diz quantas são.

### Remarcar

🔑 **É a ligação mais comum depois de marcar** (*"dá para passar para as 13h?"*). Sem ela, a
recepção cancelaria e recriaria, perdendo o histórico.

- ⚠️ **A reserva não pode disputar mesa CONSIGO MESMA**: passar das 12h para as 12h30
  esbarraria na própria permanência, e o sistema diria "não há mesa" apontando para a mesa
  que ela mesma ocupa. É para isso que `disponibilidade` tem o `ignorar`, e o remarcar é o
  único chamador dele.
- ⚠️ **Mudando de dia, os DOIS dias são travados — do menor para o maior.** Sem a ordem
  fixa, remarcar sábado→domingo e domingo→sábado ao mesmo tempo daria impasse: cada um
  seguraria o dia que o outro espera.
- ⚠️ **Falhando, a reserva fica COMO ESTAVA.** Uma remarcação recusada que deixasse a
  reserva sem mesa seria pior que a recusa.
- ⚠️ **Só o que ainda não sentou se remarca.** `CHEGOU` quer dizer que as pessoas estão na
  mesa; mudar o horário delas não descreve nada que aconteça no salão.

### O 500 que virou 409, e a promessa que se fechou

🔑 A migração 069 prometia que apagar mesa com reserva seria barrado "pelo BANCO, quando
`reserva_mesas` nascer". Nasceu com `ON DELETE RESTRICT` e barrou — **com um 500 e texto de
Postgres**, que derrubou a bateria do navegador inteira num "Internal Server Error".
⚠️ **Quem GARANTE é o banco; quem EXPLICA é a rota.** A pergunta antes não substitui a chave
estrangeira (é ela que não envelhece quando outra tabela apontar para `mesas`) — acrescenta
a frase em português, como `_recusar_nome_repetido` faz com o índice único.
⚠️ E a suíte afirmava só `st >= 400`, o que **deixou o 500 passar**. Virou `st == 409` com a
mensagem.

## O site do cliente (21/09/2026)

🔑 **Pedido do dono:** *"agora vamos criar o site para o cliente, onde o front será separado,
no oficial vamos colocar em `reserva.botanedeliecafe.com.br`. Os itens serão: Reserva,
Catálogos cadastrados e ativos, Entre em Contato (onde vai abrir o whatsapp para enviar
mensagem para o número cadastrado para a empresa). Montar assim e depois vamos melhorando."*

⚠️ **O domínio que foi ao ar é `reservas.…`, com S** (22/09/2026). A citação acima diz
`reserva.` porque foi assim que o pedido chegou; o endereço publicado é o outro, e o CORS
exige o domínio EXATO — meio caractere de diferença e o navegador barra tudo sem explicar na
tela.

⚠️ **O esboço recomendava rota pública no mesmo app; o dono escolheu front separado.** A
decisão é dele e está tomada — e o que o esboço previa como preço é exatamente o que
aconteceu: **o CORS voltou a existir**. Hoje `web` e `api` dividem o domínio e o problema não
existe; com o site em `reserva.…` ele precisa da origem em `CORS_ORIGINS`, senão o site sobe,
abre bonito e **não carrega nada** — sem cardápio, sem horário e sem o WhatsApp. E o navegador
não diz por quê na tela.

- **`site/index.html`**, sem build. São três telas que leem a API: um arquivo que abre direto
  carrega mais rápido no celular de quem está na rua do que qualquer bundle, publica como site
  estático e não tem build para quebrar numa promoção. ⚠️ **É decisão de hoje**: com login do
  cliente e "minhas reservas", vale o app — e a troca é de hospedagem, não de backend.
  ⚠️ **A paleta é a do PROTÓTIPO**, não a do sistema interno: lá dentro é ferramenta de
  trabalho com dado denso; aqui é a casa se apresentando a quem vai jantar.

- 🔑 **`routers/publico.py` é o ÚNICO router sem permissão da casa**, e por isso é o mais
  estreito. A regra que substitui a permissão é a do CONTEÚDO: só sai dali o que a casa já
  decidiu publicar. ⚠️ **Cada resposta é montada à mão** — a tentação é reaproveitar o
  serializador de dentro, e o preço é vazar o que ninguém pediu: quantas mesas a casa tem,
  quantas reservas existem hoje, o nome de quem atendeu. A suíte cobra a AUSÊNCIA disso.
  ⚠️ **A loja vem no CAMINHO** (`/publico/{id_unidade}/…`), não no `X-Unidade`: o site não tem
  sessão, e um dia haverá duas casas com reserva, cada uma no seu endereço.
  ⚠️ **404, nunca 403**, para casa com reserva desligada: um 403 diria ao público que aquele
  número corresponde a uma casa real.

- 🔑 **Os horários vêm da MESMA `reservas_agenda`** que a agenda do balcão usa. Uma segunda
  regra para o público divergiria, e a divergência apareceria como mesa prometida ao cliente e
  indisponível na casa. ⚠️ Mas a resposta é **podada**: `mesas_livres` por horário é
  informação de operação, e o público não precisa saber se o salão está cheio para escolher as
  19h.

- 🔑 **`wa.me` é só um LINK.** O esboço deixou o WhatsApp para depois pensando no envio
  automático de confirmação — que exige Business API, provedor e modelo aprovado. **Abrir** a
  conversa não exige nada disso, e é o que o dono pediu. ⚠️ O número sai de `empresa.whatsapp`
  e é limpo no servidor (`_so_digitos`): o cadastro aceita "(47) 99910-5033" e o `wa.me` só
  aceita dígitos. ⚠️ **Sem número cadastrado vem NULO**, e o site diz isso — um placeholder
  faria o cliente mandar mensagem para um desconhecido.

- 🟡 **A reserva ainda NÃO grava pelo site.** Ele mostra os horários livres, de verdade, e ao
  escolher um monta a mensagem pronta para o WhatsApp. ⚠️ **A tela não promete o que não faz**:
  dizer "reservado" faria o cliente aparecer na porta sem mesa.
  **O que falta para fechar:** identificar quem reserva (o esboço já decidiu: `fornecedores` é
  a tabela de pessoas, e a chave é o telefone) e **conter abuso** — essa é a diferença entre
  ler e gravar numa rota pública, e sem limite o salão amanhece lotado de reservas que ninguém
  fez. A trava de concorrência já existe desde a 070 (`_travar_o_dia`, por loja e dia).


### O texto do WhatsApp mora na configuração, não no site (migração 081)

🔑 **Pedido do dono:** *"nos botões, colocar centralizado o texto, e somente o texto
necessário, exemplo, Reserve sua Mesa, Catálogo Y, Entre em Contato. Em configurações da
reserva, colocar o texto padrão configurável para o whatsapp."*

⚠️ **As duas frases estavam ESCRITAS DENTRO DO SITE.** Texto de cliente em código é texto que
só muda quando alguém publica: a casa que quisesse trocar o tom da mensagem — ou escrever em
outro idioma, ou citar uma promoção — teria de pedir uma versão nova do site.

- 🔑 **São DOIS textos, não um** (`whatsapp_texto` e `whatsapp_texto_reserva`). Quem toca em
  "Entre em Contato" ainda não escolheu nada; quem vem da reserva já tem dia, hora e quantas
  pessoas. Uma frase só nos dois lugares ou perde o que o cliente já disse, ou manda
  "reservar para {pessoas}" sem pessoas nenhuma.
- 🔑 **Moram em `reserva_config`, não em `empresa`.** O número do WhatsApp é da empresa; a
  MENSAGEM é do site de reservas e muda com o que a casa está oferecendo. Dois donos, duas
  decisões — e foi onde o dono pediu.
- 🔑 **Os marcadores chegam CRUS ao site** (`{casa}`, `{pessoas}`, `{data}`, `{hora}`). Quem
  troca é o JavaScript no clique, porque só ele sabe o que a pessoa escolheu na tela. O
  servidor resolver `{pessoas}` exigiria que ele soubesse de uma escolha que ainda não virou
  requisição.
- ⚠️ **Campo em branco vira NULO, não string vazia**, e o site cai no padrão dele. A string
  vazia passaria pelo `or` do JavaScript igualzinho, mas guardaria no banco uma mensagem que
  existe e não diz nada — e a tela mostraria o campo preenchido com o vazio.
- ⚠️ **Limite de 400 caracteres**, porque o texto vira `wa.me?text=`. Recusar na gravação é
  melhor do que gerar um link que o WhatsApp corta pela metade.
- ⚠️ A migração semeia o padrão **só onde está nulo**: migração roda de novo em toda base que
  ainda não a tem, e a casa que já escreveu o texto dela não pode perdê-lo.

🔑 **Os botões do site são só texto, centralizado.** Saíram o ícone, a seta e o subtítulo —
três elementos que competiam com a única informação que importa. ⚠️ **Dado de contato não é
botão**: endereço, telefone e e-mail viraram linhas `.dado` (rótulo em cima, valor embaixo),
porque centralizar um endereço o faz parecer clicável e ele não é.

### A bateria parou de apagar a reserva da casa — `preservar_reserva`

⚠️ **As três suítes de reserva DESMONTAVAM a casa e não a remontavam.** Elas desligam o
módulo, apagam a semana, apagam salões e mesas — e **precisam** mesmo: metade do que provam é
como o sistema se comporta com o módulo desligado e o salão vazio. O defeito nunca esteve no
que fazem no meio, e sim **no estado que deixavam no fim**: módulo desligado e loja sem nada,
que era "limpo" só enquanto nenhuma loja usava reserva de verdade.

🔑 **Foi assim que a configuração da loja 1 se perdeu, nesta sessão.** Uma rodada morreu no
meio e deixou a reserva desligada; as duas suítes seguintes respeitaram esse estado, e o sinal
que sobrou foi **o site do cliente respondendo 404 para a própria casa**. Quem roda a bateria
não tem como ligar uma coisa à outra.

🔑 **`comum.py` ganhou `preservar_reserva(unidade)`**, no mesmo padrão de
`preservar_credenciais` e `preservar_logo`: fotografa o interruptor e as oito tabelas do
módulo (configuração, semana, permanências, bloqueios, salões, mesas, reservas e o vínculo
reserva↔mesa), e devolve tudo no `atexit`. **Suíte devolve o que encontrou**, não um estado
que ela supõe ser o certo.

- ⚠️ **No `atexit`, não no fim do roteiro.** É a mesma lição da credencial do Omie: bastou a
  suíte estourar no meio para o que ela guardava se perder. Guardar e não repor é pior que não
  guardar — dá sensação de proteção.
- ⚠️ **Sem reserva nenhuma também é um estado a devolver**: a loja que chega sem salão sai sem
  salão, e o interruptor volta a desligado.
- 🔑 **`ON CONFLICT DO NOTHING` sem alvo**, na reposição: cada uma dessas tabelas tem uma chave
  diferente (`id`, `id_unidade`, o par reserva+mesa), e nomear a coluna erraria só numa delas.
- ⚠️ A ordem é a das chaves estrangeiras: apaga-se de baixo para cima, repõe-se de cima para
  baixo — `reserva_mesas` nem tem `id_unidade`, pendura na reserva.

🔴 **Devolver não basta com DUAS sessões na mesma base (01/12/2026).** As 184 reservas do
LeadsFood sumiram da base local em 25/11 sem nenhuma suíte falhar. Às 08:15–08:18 uma sessão
rodava `smoke_assistente_equipe` enquanto a bateria de outra (`rodar_tudo`, desde 08:13) estava
em curso. Uma suíte fotografa a loja que a outra esvaziou, a dona devolve tudo, e a primeira,
que acaba depois, devolve o vazio por cima. O rastro eram os cenários que sobraram ("Salao EQ …",
"Paula Pendente"). Clientes, selos e prêmios não somem: nenhuma dessas suítes os esvazia.
- 🔑 `travar_a_reserva` (`comum.py`): `preservar_reserva` pega `pg_try_advisory_lock(911, loja)`
  ANTES da foto, numa conexão própria que só cai com o processo (o banco solta até se ele for
  morto). Quem chega depois avisa e espera; em 15 min desiste sem tocar em nada.
- ⚠️ Não se solta no `repor()` explícito: o `atexit` devolve a foto de novo, por cima de quem
  tivesse entrado no meio.
- ⚠️ Não cobre os roteiros do navegador (`verificar*.mjs`) nem a suíte MORTA no meio (o
  `atexit` não roda e a foto só vai ao disco quando a devolução falha). Continua valendo não
  rodar bateria com outra sessão testando: conferir os processos antes.

⚠️ **Arquivo descartável não se escreve dentro de `api/`.** O reloader do uvicorn observa a
pasta: gravar um script temporário ali reinicia a API e derruba a conexão da chamada em curso
— foi exatamente o que matou a rodada que começou tudo isto.

🔑 **A bateria do NAVEGADOR tinha as duas mesmas faltas**, e as duas foram corrigidas junto:

1. **O interruptor voltava fixo em `false`**, com o comentário *"uma casa que não faz reserva
   não pode terminar a bateria com o módulo ligado"*. O argumento era verdadeiro quando foi
   escrito e envelheceu: agora a casa faz reserva. ⚠️ **A fase precisa mesmo COMEÇAR
   desligada** — ela afirma que o menu não tem o grupo. O que não pode é o estado de teste
   sobrar no fim. Agora ela fotografa o parâmetro e o devolve.
2. **Os salões da casa ficavam DESLIGADOS e os de teste ficavam no cadastro.** Desligar os
   existentes é o jeito certo de a fase começar limpa (excluir é recusado, e com razão: o
   salão é a resposta para onde aquelas pessoas sentaram) — mas ninguém os religava, e cada
   rodada deixava mais um `Principal 4779526` na tela de quem usa o sistema.

⚠️ **Salão com reserva pendurada NÃO pode ser excluído, e não há rota que apague reserva** —
a exclusão de reserva não existe de propósito: reserva é registro do que aconteceu, e vira
`CANCELADA`/`ENCERRADA`, não some. 🔑 **A consequência é que a bateria não consegue limpar
tudo**: o salão onde ela criou reserva fica apenas *desativado*, com a reserva encerrada
junto. É resíduo conhecido e inofensivo (salão inativo sai da disponibilidade), mas cresce uma
linha por rodada — vale uma limpeza manual de tempos em tempos.


## A reserva marcada pelo site, e quem a marca (migração 082, 21/09/2026)

🔑 **Pedido do dono:** *"para a realização de reserva, precisamos de um cadastro simples do
usuário. Clica em Reserve sua Mesa, abre uma tela com o número do telefone; caso não tenha
cadastrada, realiza o cadastro com Nome, telefone, gênero e cidade."*

🔑 **É o primeiro lugar deste sistema em que a INTERNET grava.** Tudo o que o público
alcançava até aqui só mostrava o que a casa já tinha publicado. Uma rota que cria registro
muda a pergunta: não basta cuidar do que sai, é preciso cuidar de **quanto entra**. Era a
pendência que o esboço carregava desde o começo, e ela é metade deste trabalho.

### Onde mora quem reserva

⚠️ **O esboço dizia `fornecedores`, e isso estava ERRADO.** Aquela decisão é anterior à
integração com o Omie; desde então a casa aprendeu, na conta real, o que custa misturar as
duas coisas — uma conta com 919 cadastros despejou **888 clientes** dentro dos fornecedores, e
a saída foi filtrar por etiqueta no servidor. Mandar para lá quem reserva mesa é refazer à mão
o problema que aquele filtro resolveu, e a tela de Fornecedores passaria a listar quem jantou
no sábado. E `fornecedores` nem tem gênero.

🔑 **`reserva_clientes`, por loja, com o telefone como chave.** ⚠️ **Só dígitos**: o mesmo
número digitado como `(47) 99910-5033` e como `47999105033` tem de achar o MESMO cadastro,
senão a pessoa se recadastra a cada visita e a casa fica com três fichas dela, cada uma com
parte do histórico. ⚠️ **`reservas.id_pessoa` continua existindo e apontando para
`fornecedores`** — é o vínculo do balcão; quem vem do site entra por `id_cliente`. São dois
caminhos para a mesma pergunta, e aproveitar a coluna de um para o outro quebraria a agenda de
quem já usa.

### O nome é o que prova que o telefone é seu

🔑 **Decisão do dono (21/09/2026)**, entre três caminhos: a tela **confirma** o nome, não o
revela. Quem já tem cadastro vê a dica mascarada (`M••••• D•••••`) e digita o próprio nome.

- ⚠️ **Sem isso o site seria uma consulta aberta de telefone→nome.** Não há login nenhum na
  frente: bastaria digitar números em sequência para colher o dono de cada um.
- ⚠️ **A resposta tem a MESMA forma nos dois casos** — um booleano e uma dica que pode ser
  nula. Devolver 404 para telefone desconhecido e 200 para conhecido diria exatamente a mesma
  coisa que mostrar o nome, só que pelo código de status.
- ⚠️ **Confere só o PRIMEIRO nome, sem acento e sem caixa.** Exigir o nome completo idêntico
  ao que a pessoa digitou meses atrás faria a **dona** do cadastro ser recusada no próprio
  telefone — e a saída dela seria se cadastrar de novo, que é o que o índice único impede.
- 🔑 O caminho que de fato prova o telefone é o código por WhatsApp, e ele foi **recusado de
  propósito**: exige Business API, provedor e modelo aprovado — justamente o que o site evitou
  ao usar só o link `wa.me`.

### Conter abuso: dois limites, porque são dois ataques

- **Por telefone** (3 reservas vivas e futuras): protege o **salão**, não o servidor. Sem ele,
  uma pessoa marca todos os horários do sábado "para decidir depois" e a casa recusa clientes
  de verdade a noite inteira. ⚠️ Conta só o que está vivo e à frente — somar cancelada e
  passada faria o cliente fiel ser barrado por ser fiel.
- **Por origem** (20 tentativas por hora): contém o roteiro que inventa um telefone novo a
  cada requisição, para quem o primeiro limite não existe. ⚠️ **A busca de cadastro também
  conta**, embora não grave nada: é por ela que uma varredura passaria.
- ⚠️ **Guarda-se o HASH da origem, não o endereço.** Contar quantas vieram do mesmo lugar não
  exige saber qual lugar é, e IP de visitante é dado pessoal que a casa não tem por que
  acumular.
- 🔴 **A origem é o `do-connecting-ip`, NUNCA o `X-Forwarded-For`** (validação de 29/09/2026,
  `seguranca.ip_do_cliente`). A primeira versão lia o PRIMEIRO item do `X-Forwarded-For` —
  justamente o que o visitante escreve: trocando o cabeçalho a cada chamada, o limite nunca
  fechava (varrer telefones, abrir cartão fidelidade alheio, cadastrar em massa). No App
  Platform o `X-Forwarded-For` traz o servidor de entrada da DO; quem traz o visitante é o
  `do-connecting-ip`, preenchido pela plataforma. Em casa não há o cabeçalho e vale o endereço
  da conexão. `smoke_reserva_site` §9 prova que forjar o `X-Forwarded-For` não reabre a porta.
- 🔴 **A batida grava na transação DELA, não na da rota** (1.3.14, 11/11/2026). Gravada no
  `cur` da rota, era desfeita junto com qualquer recusa que viesse depois — e as recusas são
  justamente o que uma varredura produz: 30 cancelamentos de reserva inexistente (404) seguidos
  na base local, nenhum 429; o mesmo valia para o cartão da fidelidade de telefone sem cadastro
  (404 diz "não tem cadastro" — sem limite, a lista de quem é cliente) e para reserva recusada
  por falta de mesa. `marcar_tentativa` agora abre `get_cursor()` próprio (os doze chamadores
  não mudaram); `smoke_reserva_site` §9 prova que o 404 conta. ⚠️ Regra para rota pública
  nova: o que precisa sobreviver à recusa NÃO pode morar na transação que a recusa desfaz —
  é a mesma lição de `confirmar_codigo` (tentativa errada do código do caixa).
- ⚠️ `mudar_status` lê a reserva com `FOR UPDATE` (1.3.14): o cliente cancelando no site e a
  recepção marcando CHEGOU ao mesmo tempo liam os dois CONFIRMADA, e uma CANCELADA podia
  voltar a CHEGOU segurando mesa.

### A porta que já existia

🔑 **`reserva_config.aceita_online` existia desde a migração 068 e não fazia nada** — o
terreno estava preparado e a porta, fechada. Agora ela abre. ⚠️ **O site pergunta ANTES de
mostrar o botão** (`GET /publico/{loja}/reserva`): sem isso a tela mentiria por um fluxo
inteiro — a pessoa digitaria telefone, nome, gênero e cidade para descobrir no fim que a casa
não marca pelo site, e a saída dela seria fechar a página, não pegar o WhatsApp.
🔑 **A regra que aloca a mesa é a MESMA do balcão** (`reservas_agenda.criar`, com o
`pg_advisory_xact_lock` por loja e dia). Uma segunda regra para o público divergiria, e a
divergência apareceria como mesa prometida ao cliente e indisponível na casa.
⚠️ **O status sai da configuração**: `AUTOMATICA` nasce confirmada, `MANUAL` nasce pendente —
e a tela de "Pronto!" diz coisas diferentes nos dois casos. Dizer "sua mesa está reservada"
numa casa que confirma à mão seria prometer o que ela ainda não decidiu.

### Armadilhas que esta fatia pagou

- ⚠️ **`min_length` do Pydantic dispara ANTES do serviço**, e devolve *"String should have at
  least 8 characters"* — em inglês, falando de caracteres, para quem só errou o telefone. O
  modelo deixou de opinar sobre o tamanho; quem explica é `telefone_valido`, que sabe dizer
  que falta o DDD. A suíte pegou isto na primeira rodada.
- ⚠️ **`display` explícito VENCE o `[hidden]` do navegador.** `.regras` é `display: flex`, e
  toda caixa de aviso com `hidden` continuava ocupando espaço — uma **moldura vazia** sob o
  botão de confirmar, sem texto e sem explicação. O site não tinha `[hidden] { display: none
  !important }`; agora tem. Valia também para `.itens`, `.horarios` e `.dupla`.
- ⚠️ **`.regras` é flex em COLUNA**: texto solto e um `<a>` viram linhas separadas, e a frase
  saía quebrada com o ponto final órfão embaixo do link. Todo conteúdo de aviso vai dentro de
  um `<span>`.
- ⚠️ **A tela de configuração prometia DATA DE NASCIMENTO** em "cadastro completo" — era o
  desenho da 068, e não foi o que o dono pediu. Tela que descreve um campo que o site não
  pergunta ensina a não confiar na tela.

### O ícone da aba e a observação (21/09/2026)

🔑 **Pedido do dono:** *"ajusta a logo no título da página. Adiciona observação na reserva."*

- 🔑 **O ícone da aba é a logo CADASTRADA**, trocada em tempo de execução junto com o medalhão
  e o `document.title`. Faltava: a aba mostrava o ícone branco de página sem identidade ao
  lado de um título que já dizia o nome da casa. ⚠️ **Não dá para reaproveitar o `<img>` do
  medalhão** — o favicon é recurso do documento, e o navegador só o relê quando o `href` do
  `<link>` muda. ⚠️ **Sem logo, desenha** a inicial sobre o oliva, pelo mesmo princípio do
  medalhão: inventar uma imagem faria o cliente ver a marca de outra pessoa. ⚠️ E o `#` da cor
  vai escapado no `data:` — cru, ele encerra a URL ali e vira fragmento; o ícone some sem que
  nada explique.
- 🔑 **A observação é `observacao_cliente`, e a agenda do balcão JÁ a mostra.** O campo existia
  no servidor desde a migração 070 e só não tinha por onde ser preenchido pelo site — campo
  que ninguém lê do outro lado seria pior que campo nenhum. ⚠️ **Opcional, e dito no rótulo**:
  campo livre obrigatório faz quem não tem nada a dizer escrever "-" para poder seguir. ⚠️ Em
  branco vai como NULO, senão a agenda acende uma linha de recado sem recado.

### As mesas marcadas na tela inicial (22/09/2026)

🔑 **Pedido do dono:** *"reorganizar a tela de início. Primeiro colocar a linha do Custo que
saiu e outros, depois, caso tenha reserva ativado, listar as reservas marcadas, colocar 5 e
adicionar scroll. Depois colocar as vendas do dia e depois a agenda, com scroll também, e
depois os demais."*

A ordem passou a ser: **os indicadores → as mesas marcadas → as vendas do dia → a agenda de
produção → o resto**. ⚠️ **O dia deixou de vir primeiro**, e o comentário que explicava aquela
escolha (de 03/09/2026) saiu junto — comentário que defende uma ordem que não existe mais
ensina a não confiar nos comentários.

- 🔑 **`painel.reservas` é NULO quando a loja não faz reserva** — ou quando a pessoa não tem
  `reservas.ver`. Não uma lista vazia: vazia se leria como "ninguém reservou", e o cartão
  apareceria numa casa que nem usa o módulo. É a mesma convenção de `producao`.
- 🔑 **Só `PENDENTE` e `CONFIRMADA`, de hoje em diante.** `CHEGOU` já sentou e `ENCERRADA` já
  saiu; misturá-las faz a lista crescer para sempre e esconde o que falta no meio do
  histórico.
- 🔑 **`pendentes` vem separado e em destaque, ACIMA da lista.** Numa casa em confirmação
  manual, a reserva que chega pelo site fica esperando alguém olhar — e até aqui nada avisava
  ninguém. Este número é o aviso que faltava. ⚠️ E a etiqueta "a confirmar" só marca as linhas
  pendentes: marcar todas faria a que precisa de ação desaparecer no meio das que não precisam.
- ⚠️ **O servidor manda 20 linhas, a tela mostra 5 e rola.** Cortar em 5 no servidor faria a
  rolagem não ter para onde ir.

### A reposição que falha em silêncio custou dado de verdade (22/09/2026)

⚠️ **A bateria apagou salão, mesas, cadastro, duas reservas e a semana da casa** — e o único
sinal foi uma linha de `atexit` que o Python imprime e ignora, no meio de sessenta suítes
passando. O placar disse **61/61**.

🔑 **A mecânica, que vale para qualquer `preservar_*`:** a suíte apaga numa transação e repõe
noutra. Quando a segunda estoura, o `rollback` desfaz só a REPOSIÇÃO — o que foi apagado já
estava confirmado. Reposição que falha é, portanto, **pior que reposição nenhuma**: a suíte
destrói com a confiança de quem vai devolver.

🔑 **O gatilho foi uma chave estrangeira NOVA.** A migração 082 ligou `reservas.id_cliente` a
`reserva_clientes`, e `preservar_reserva` não conhecia essa tabela: repunha a reserva
carregando o id de um cliente que ninguém tinha reposto. ⚠️ **Chave estrangeira nova no módulo
entra na lista `TABELAS` do helper**, na posição que a ordem de inserção pede.

🔑 **Agora há uma rede embaixo da rede**: falhando, `repor()` grava a foto inteira num
`_foto_reserva_unidade<N>.json` ao lado da suíte e imprime um aviso impossível de não ver. Da
primeira vez o que salvou foi a **auditoria** (`auditoria`, com `entidade`/`acao`/`depois`),
que tinha o nome do salão, o lote de mesas e cada reserva — sorte, não desenho.

⚠️ **Conferir o placar não basta.** O que provou o estrago foi olhar o ESTADO da casa depois
da bateria, não o "0 falharam" dela.

### Duas armadilhas de LIMPEZA, e as duas vieram da mesma correção

🔑 **`preservar_reserva` (feito horas antes) destapou uma dependência de ORDEM que estava
escondida havia semanas.** Enquanto cada suíte terminava apagando tudo, a seguinte sempre
encontrava a loja vazia — e podia supor isso sem dizer. Quando elas passaram a **devolver o
que encontraram**, a suposição virou defeito.

- ⚠️ **Mesa com reserva pendurada NÃO se apaga**: `reserva_mesas_id_mesa_fkey` é
  `ON DELETE RESTRICT`, de propósito — a mesa é a resposta para onde aquelas pessoas sentaram.
  `smoke_reservas_salao` fazia `DELETE FROM mesas` cru no preparo e quebrava com um
  `RestrictViolation` **antes da primeira checagem**. A ordem é vínculo → reserva → mesa →
  salão. A suíte nova nasceu com o mesmo erro e o pagou na primeira rodada.
- ⚠️ **Limpeza no MEIO do roteiro tem de tirar só o que o teste sujou.** A suíte do site usava
  o mesmo `esvaziar_a_loja` entre seções, e ele levava as mesas junto: as três checagens
  seguintes passaram a recusar por *"não há mesa livre"* enquanto mediam outra coisa
  (confirmação manual, teto do site, cadastro simples). Viraram duas funções: uma esvazia a
  loja (preparo e fim), outra tira só quem reservou.
- 🔑 **O teste de que uma suíte é sã é rodá-la DUAS vezes seguidas** e conferir o estado da
  casa entre as rodadas. Suíte que depende do rastro da vizinha passa ou falha pela ordem do
  `glob`, e ninguém relaciona a quebra à mudança que a causou.


## O que vem a seguir

⚠️ **Esta lista esteve ERRADA por uma semana, e o erro é instrutivo.** Ela dizia
"nenhum deles começou" sobre os itens 2 e 3 — que a migração 070 já tinha
entregado, e que as seções acima deste mesmo arquivo descrevem em detalhe. Foi
escrita quando era verdade e não foi revista quando deixou de ser.
🔑 **Lista de pendências envelhece pior que decisão**: a decisão continua
valendo, a pendência vira mentira no dia em que alguém a cumpre. Ao fechar uma
fatia, o risco a fechar junto é esta seção.

Pela ordem do esboço (conferido no código em 21/09/2026):

1. ~~Salões e mesas~~ — **feito**, migração 069.
2. ~~A regra de disponibilidade no servidor, com teste próprio~~ — **feito**,
   migração 070. Mora em `services/reservas_agenda.py`; a seção "A regra de
   disponibilidade e a reserva" acima é a documentação dela.
3. ~~Reserva pelo balcão e a agenda do dia~~ — **feito**, migração 070, com
   ciclo de status, remarcar e bloqueios.
4. ~~A reserva pelo site do cliente~~ — **feita**, migração 082. O site identifica pelo
   telefone, cadastra quem é novo (nome, gênero, cidade) e **grava a reserva**, pela mesma
   regra do balcão. Os dois pontos que faltavam — identificar quem reserva e conter abuso —
   são a seção "A reserva marcada pelo site" acima.
   ⚠️ **Mas a porta continua FECHADA até a casa abrir**: `aceita_online` nasce desligado, e
   sem salão e mesas cadastrados não há horário a oferecer.

**O que o módulo tem hoje**, medido: 18 rotas em `routers/reservas.py`, os dois
serviços (`reservas.py` e `reservas_agenda.py`), quatro telas
(`agenda`, `salao`, `configuracoes` e o `escolher-horario.tsx` que as duas
primeiras compartilham), **169 checagens** em três suítes de API
(`smoke_reservas_config`, `_disponibilidade`, `_salao`) e **55 checagens de
navegador** na fase 12 da bateria — incluindo o caso de estar desligado.

⚠️ **Ele nasce DESLIGADO em toda loja** (`reservas_ligado = false`), que é o
nascimento certo — ver a primeira seção. Construído e testado não é o mesmo que
ligado: quem for avaliar o módulo numa loja nova precisa acender o interruptor
na tela de Lojas primeiro, senão encontra um menu sem o grupo e conclui que não
existe.
🔑 **Na loja 1 ele está LIGADO desde 21/09/2026**, com a semana cadastrada, e é o
que o site do cliente lê. ⚠️ **Não desligar** — foi pedido explícito do dono
(*"Ajustes, sem desativar o reservas"*), e desligar deixa o site no ar
respondendo 404 para a própria casa.

⚠️ **O terreno da reserva online já está preparado**, e é de propósito:
`reserva_config` tem `aceita_online` (hoje `false`), `teto_online` e
`confirmacao`, e a regra que o site consumiria é a MESMA que a agenda usa. Não
há uma segunda regra a escrever — há uma porta a abrir.

⚠️ **Duas regras que o protótipo revelou e que precisam valer desde a primeira
linha de código da agenda**: reserva `PENDENTE` já segura a mesa (senão a casa
aprova no dia seguinte e descobre que não cabe), e o teto do site tem de caber
no salão (quem pede mais que a maior junta não acha horário e não sabe por quê).
🔑 A primeira **já vale** — ver "Reserva PENDENTE segura a mesa" acima. A
segunda espera a reserva online, e é o que `maior_grupo` existe para comparar.

🔑 **A pergunta sobre `PENDENTE` ou `CONFIRMADA` está RESPONDIDA na arquitetura**: quem decide é `reserva_config.confirmacao`, a rota do site o obedece e a tela de "Pronto!" muda de texto conforme. O que resta é a casa escolher.

⚠️ **A pergunta original, para registro**: reserva online entra `PENDENTE` ou
`CONFIRMADA`? O campo `reserva_config.confirmacao` já existe, já é editável na
tela e está em `AUTOMATICA` — a decisão é da casa, e agora ela tem onde ser
tomada.

## O dia de hoje no site, e "Suas reservas" (23/09/2026)

🔑 **Pedido do dono:** *"como ainda não abriu a loja hoje, ainda podemos marcar, e
conforme o dia anda, podemos permitir ainda em horários que ainda não chegaram —
entrando às 10:00, marco para as 12:00. E uma área dentro de Reserve sua mesa para
Suas Reservas."*

- ⚠️ **A tarja pulava o próprio dia.** `_quando_atende` procurava o próximo dia
  aberto com `range(1, 8)`: numa quarta às 08:00, com abertura às 09:30, dizia
  "abre Qui". Agora começa em 0, e hoje conta só se a abertura ainda está à frente.
  O texto virou "Qua às 09:30".
- ⚠️ **`agenda.criar` usava `datetime.now()`** (UTC no ar, 3h à frente) na
  antecedência do site: às 09:00 uma reserva para as 12:00 tinha "antecedência
  zero". Agora `agora_da_casa()` — terceira vez do erro de `relogio.py`.
- 🔑 **Lista e gravação usam o MESMO limite** (`agenda.limite_do_site` = agora +
  `antecedencia_min_horas`). A rota pública de horários esconde o que já passou; a
  lista vazia diz por quê ("os horários de hoje já passaram…"), para ninguém achar
  que lotou. ⚠️ O filtro mora na rota PÚBLICA, não em `disponibilidade`: o balcão
  continua vendo o dia inteiro.
- ⚠️ **O erro do "Confirmar" sumia**: `buscarHorarios()` começa escondendo
  `#aviso-reserva`, e era chamado DEPOIS do `avisar`. Agora `await` primeiro.
- 🔑 **`POST /publico/{u}/reserva/minhas`** (telefone + nome no corpo): as
  reservas PENDENTE/CONFIRMADA de hoje em diante. Mesma prova do primeiro nome que
  `resolver` (via `clientes.conferir`, com a mesma frase). Sem cadastro → lista
  vazia, não 404. Entra também a do balcão no mesmo telefone (compara dígitos).
  Conta tentativa. O site a chama ao confirmar o nome — o que também antecipa o
  "nome não confere" para antes de escolher horário.
- 🔑 **Cancelar pelo site** (`POST /publico/{u}/reserva/cancelar`, telefone + nome
  + data + hora). Por data e hora, não por id — o site não recebe id interno.
  Usa `agenda.mudar_status(... "CANCELADA")`, o mesmo caminho do balcão: a linha
  fica, a mesa solta, e `observacao_interna` ganha "Cancelada pelo cliente no
  site" para a recepção saber quem cancelou. Horário já passado → 409 (vir ou não
  vir é a casa quem marca). Lista e cancelamento compartilham o filtro
  `_DO_CLIENTE` — se divergissem, o site mostraria reserva que o botão não acha.
  No site, dois toques no mesmo botão ("Cancelar" → "Cancelar mesmo?"): o
  viewer não tem `confirm()` confiável e um toque só cancelaria por esbarrão.
- 🔑 **A tela de horários abre em HOJE quando ainda dá para marcar** (pedido do
  dono, 23/09/2026: *"posicionar no dia corrente, caso aberto ainda"*), senão em
  amanhã. `abrirReserva()` no site pergunta à própria rota de horários — ⚠️ não à
  tarja "Aberto agora": às 17h a casa está aberta mas a última reserva já passou,
  e abrir em hoje daria lista vazia de cara. Dia escolhido à mão (`diaTocado`)
  não é trocado ao voltar e entrar de novo.

## Data de nascimento e a identificação sem reserva (migração 086, 24/09/2026)

🔑 **Pedido do dono:** *"adicionar data de nascimento no cadastro do cliente em Reservas."*
- `reserva_clientes.nascimento` (date, nula). Entra com gênero e cidade: **obrigatória para
  quem é NOVO quando `cadastro_completo`**, e completada por COALESCE em cadastro antigo
  (nunca sobrescreve). Futuro ou antes de 1900 → 422 "Confira a data de nascimento" (toque
  errado no seletor do celular). ⚠️ Estava prevista na 068 e saiu em 21/09 porque não era
  pedida; o texto da tela de configuração, que tinha sido corrigido por isso, voltou a citá-la.
- 🔑 **`clientes.identificar` separado de `resolver`**: `resolver` = limite de reservas em
  aberto por telefone + `identificar`. O catálogo que exige cadastro usa só `identificar`
  (não segura mesa nenhuma). Rotas `POST /publico/{u}/cliente/telefone` e `/cliente` — ⚠️
  SEM `_reserva_online`: a casa pode exigir cadastro no catálogo sem marcar mesa pelo site.
  Contam no mesmo limite por origem. O site passou a consultar o telefone por
  `/cliente/telefone` (que devolve `cadastro_completo`); `/reserva/telefone` ficou de pé.

## Só o telefone, a sessão da aba e o F5 (24/09/2026)

🔑 **Pedido do dono:** *"deixar mais estável. Recarregar corretamente as informações quando
der F5 tendo cadastrado um novo produto no catálogo. Trabalhar com sessão — entrei num
catálogo que exigia cadastro, ao entrar na reserva não preciso logar novamente. Não
solicitar a confirmação do nome, somente com o telefone já confirmamos os dados."*
- ⚠️ **O F5 NÃO era cache** (a API responde `private`, o CDN faz BYPASS). Era o site voltar
  para `#cardapio`/`#secao` pelo endereço sem carregar cardápio nenhum. Agora
  `restaurarTela()` reabre o catálogo e a seção guardados e busca o conteúdo DE NOVO.
- 🔑 **Sessão = `sessionStorage`** (chave `botane.sessao`): quem é (telefone, primeiro nome)
  e onde estava — nunca o conteúdo. Sobrevive ao F5, some ao fechar a aba. ⚠️ A decisão de
  21/09 era não guardar nada (celular emprestado); a aba é o meio-termo, e a tela de reserva
  ganhou "Olá, X! Não é você? Trocar telefone" (`esquecer()`).
- ⚠️ **"Confirma, não revela" CAIU por decisão do dono.** O cadastrado é reconhecido só pelo
  telefone: `nome` virou opcional em `ClienteDoSite`/`IdentificacaoDoSite`/`ReservaDoSite`;
  se vier, ainda é conferido (409). Novo sem nome → 422. **Consequência aceita**: quem souber
  um telefone alheio vê as reservas em aberto e pode cancelá-las; o que resta de contenção é
  o limite por origem. Para não completar a consulta telefone→pessoa, o site só recebe o
  PRIMEIRO nome (`_primeiro_nome_exibido`) em `/cliente/telefone`, `/cliente` e na resposta da
  reserva. Se um dia isso incomodar, a saída é código por WhatsApp (Business API).

## Duas lojas no mesmo site (migração 087, 24/09/2026)

🔑 **Pedido do dono:** *"o cadastro de cliente seria o mesmo. A reserva, os catálogos e o entre
em contato seriam separados por loja."* Escolhido o **seletor no site** (não um link por loja
nem um site por loja).
- 🔑 **Cliente ÚNICO da casa**: `reserva_clientes` passou a ter índice único só por `telefone`
  (`ux_reserva_cliente_telefone`); as buscas de `services/reserva_clientes.py` não filtram
  loja. `id_unidade` ficou como "loja onde se cadastrou" (nulo permitido, FK `SET NULL`).
  ⚠️ A 087 **funde** os repetidos por telefone antes do índice: fica o mais antigo, completado
  (COALESCE) com gênero/cidade/nascimento dos outros, e as reservas dos outros passam a apontar
  para ele. Testado numa transação desfeita com a mesma pessoa em duas lojas.
- **Por loja continuam**: reservas, "Suas reservas", o limite de 3 em aberto por telefone, as
  tentativas e o contato.
- 🔑 **Contato por loja**: `unidades.whatsapp` (tela de Lojas). `/publico/{u}/casa` prefere a
  loja e cai na empresa — WhatsApp e e-mail campo a campo; o ENDEREÇO vai inteiro de um lado ou
  do outro (misturar rua de um com bairro de outro dá endereço que não existe).
- 🔑 **`GET /publico/lojas`**: lojas ativas com `reservas_ligado`, só `{id, nome (apelido)}`.
  ⚠️ **Só o nome no seletor** (pedido do dono): o endereço aparece no rodapé DEPOIS da
  escolha, vindo de `/casa`. No site, com mais de uma, a tela **"Qual casa?"** vem antes de tudo; a escolha vai
  para a sessão da aba (`loja`); "Trocar de loja" esquece a casa e mantém a pessoa (o cadastro
  é único). ⚠️ Trocar RECARREGA a página: cardápios, horários e contato são da loja velha.
  ⚠️ O botão de reservar espera `aceitaPronta` — um toque antes da resposta de `/reserva`
  caía no caminho de quem não aceita reserva online (achado no teste de duas lojas).
- ⚠️ **`smoke_reservas_config` supunha uma loja só**: desligar a loja 1 esconderia as chaves
  `reservas.*`. A regra é "alguma loja usa?" (papel é global); com a Centro ligada a suíte
  quebrou. Agora mede os dois cenários.
- Cobertura: `4d` do `smoke_publico.py`.

## Cardápio e site em inglês e alemão (estudo de 24/09/2026 — ✅ construído em 29/09/2026)

✅ **Decidido e feito** (migração 103): Claude Haiku, categorias também, site nos três idiomas.
A regra da tradução do cardápio mora em [`catalogos.md`](catalogos.md). O que é do SITE:
- Seletor **PT · EN · DE** no canto da capa; a escolha fica na aba (`botane.idioma` no
  `sessionStorage`) e, sem escolha, vem de `navigator.language`. Trocar RECARREGA a página
  (o cardápio precisa vir de novo no idioma); carrinho, sessão e tela sobrevivem.
- 🔑 **Dicionário com a frase em PORTUGUÊS como chave** (`TRADUCOES`). Texto fixo — um nó de
  texto inteiro, `placeholder`, `aria-label`, `title` — é traduzido sozinho por um
  `MutationObserver`, inclusive no que o JavaScript desenha depois. ⚠️ Texto MONTADO com dado
  precisa de `t("modelo {x}", {x})`: a frase inteira nunca bate com a chave. Frase nova na tela
  = entrada nova no dicionário, senão ela aparece em português no site em inglês.
- ⚠️ **Fica em português, de propósito**: a mensagem que vai ao WhatsApp da CASA (quem lê é a
  equipe), o termo de consentimento (texto jurídico), o `texto_pagamento` que a casa escreve, o
  prêmio/consumo da fidelidade e as mensagens de erro do servidor.
- Datas e valores no formato do idioma (`LOCALE`); os dias da semana que a API manda ("Sáb às
  11:00") passam por `tHorario`.

O estudo original, para referência:

🔑 **Pedido do dono:** *"em produtos, aba catálogo, conseguimos gerar o Texto do catálogo em
outros dois campos, em inglês e alemão, de forma automática? E disponibilizar a escolha do
idioma no site de reservas?"*

**O desenho proposto**
- Produto, aba Catálogo: `nome_catalogo_en/_de` e `informacao_adicional_en/_de`, gerados
  ao salvar e editáveis. ⚠️ Tradução corrigida à mão NÃO é sobrescrita depois (guardar se
  o campo foi gerado ou editado).
- Site: seletor **PT · EN · DE** no topo, escolha na sessão da aba (como a loja). Faltou
  tradução → mostra o português, nunca vazio.
- ⚠️ PDFs de catálogo ficam fora: não dá para traduzir o arquivo automaticamente.

**As três decisões que o dono ainda precisa tomar**
1. **Quem traduz** — (a) API da Anthropic, Claude Haiku: entende cozinha ("escondidinho"
   não se traduz ao pé da letra), centavos pelo cardápio inteiro, exige chave paga no
   `.env`; (b) **DeepL**: ótimo em alemão, plano grátis de 500 mil caracteres/mês, exige
   conta e chave; (c) sem serviço novo: os campos existem e o **conector do Claude**
   traduz em lote quando pedirem — custo zero, mas não é automático ao salvar.
2. **Categorias e subcategorias também** (nome e descrição) — recomendado: senão o turista
   lê o prato em inglês debaixo de um título em português.
3. **Os textos do próprio site** (~80 frases: botões, rótulos, avisos) — traduzidos uma
   vez no código, sem serviço; e as mensagens de erro mais comuns do servidor.

**Sugestão feita:** Claude Haiku (ou DeepL se o dono preferir custo zero), produtos E
categorias ao salvar, e o site nos três idiomas.

## O módulo virou "Portal de Clientes" (migração 088, 24/09/2026)

🔑 **Pedido do dono:** *"alterar o módulo Reservas para Portal de Clientes, tanto em textos
gerais e também na configuração de ativação. No menu: Portal de Clientes — Configuração —
Reservas, e dentro Agenda e Salão; no mesmo nível de Reservas, Catálogos."*
- ⚠️ **Mudou só o que a tela diz**: grupo do menu, interruptor da loja ("Portal de
  Clientes"), títulos ("Configuração do Portal de Clientes", "Agenda"), mensagens 409 da API
  e `permissoes.modulo` (088). **Ficaram**: chaves `reservas.*`/`catalogos.*` (renomear
  reescreveria papéis), rotas `/reservas/...` (atalhos e favoritos), a coluna
  `parametros.reservas_ligado`, o `soComReservas` do menu e o nome dos arquivos de memória.
- 🔑 **O menu ganhou um terceiro nível**: `ItemMenu.subgrupo` + `blocosDoGrupo()` em
  `lib/menu.ts`. Subgrupo com um item só vira item (a mesma regra do grupo); recolhido por
  padrão, verde quando a tela aberta está dentro. A busca (Ctrl+K) e os atalhos não sabem do
  subgrupo — cada item continua solto para eles. O contador do grupo conta LINHAS visíveis
  (o subgrupo é uma).
- A barra de baixo do celular continua dizendo "Reservas": ela leva à Agenda, que é reserva.
- 🔑 **A ordem do Portal, reorganizada pelo dono** (14/10/2026): Clientes · QR codes · Reservas
  (Agenda, Salão, Configuração) · Fidelidade (Painel, Códigos, Prêmios, Configuração) · Catálogos
  (Cadastro) · Pedidos (Painel, Lista de pedidos). A Configuração que era solta no grupo é a da
  reserva (`/reservas/configuracoes`) e foi para dentro de Reservas.
  ⚠️ **Catálogos é subgrupo com UM item**, contra a regra de `blocosDoGrupo` — o item leva
  `manterSubgrupo: true`. Sem isso, apareceria "Cadastro" solto no grupo, sem dizer de quê.
  ⚠️ **A busca (Ctrl+K) passou a saber do subgrupo**: procura nele também e mostra
  "Portal de Clientes › Catálogos" — senão "catálogo" deixava de achar a tela renomeada, e as
  várias "Configuração" e "Painel" eram indistinguíveis na lista.

## A agenda em calendário (24/09/2026)

🔑 **Pedido do dono:** *"na agenda de reservas, ter uma visão de calendário, onde o usuário
pode ter uma visão geral do que está reservado, e aí clicar no dia, dá uma visão mais macro
daquele dia, e aí pode visualizar a reserva."* Três níveis na mesma tela
(`reservas/agenda/`), todos no endereço (`visao=mes|dia`, `mes`, `dia`, `modo=tempo|lista`):
1. **Mês** — `calendario.tsx`, de `GET /reservas/calendario?mes=AAAA-MM`
   (`agenda.calendario`): por dia, reservas e pessoas VIVAS, pendentes, dia da semana
   aberto e bloqueio. ⚠️ Uma consulta agregada para o mês — trinta `agenda()` seriam trinta
   idas ao banco. Cancelada não conta (não enche o dia). Semana começa na segunda (ISO).
2. **Dia** — `linha-do-tempo.tsx` (padrão) ou a Lista (a tela de antes, intacta). 🔑 A barra é
   quem está SENTADO em cada horário, contando a permanência (`sai_por_volta`) — somar só as
   chegadas mostraria o salão vazio às 12:30 com ele cheio. A agenda do dia passou a devolver
   `abre`, `fecha` e `passo`. Hora de reserva fora da janela também vira linha.
3. **Reserva** — `detalhe.tsx`, com as MESMAS ações da lista, pelas mesmas funções da página.
- `status.ts` guarda `ADIANTE`/`ROTULO`/`COR` (usados pelos três); os formulários de marcar e
  remarcar foram para `formularios.tsx` (a página passava de 600 linhas). Chamadas novas pela
  camada de service `web/lib/reservas.ts`.
- ⚠️ O "hoje" da página era `toISOString()` (UTC): das 21h à meia-noite a agenda abria no dia
  seguinte. Agora é a data local.
- Cobertura: bloco 10 do `smoke_reserva_site.py` (números exatos, cancelada fora, 422, janela).

## Exceção de um dia, pelo calendário (migração 089, 24/09/2026)

🔑 **Pedido do dono:** *"dia 12 de outubro é feriado e segunda-feira, que não atende, mas
nesta segunda vamos abrir … colocamos horário de sábado; ou tal dia não abriremos, motivo X.
Na reserva, ao selecionar este dia, mostramos o motivo."*
- Botão **"Exceção do dia"** no dia da agenda (`agenda/excecao.tsx`, só com
  `reservas.configurar`): **Horário normal / Horário especial / Fechado**. O especial copia o
  horário de um dia da semana com um clique. Rota única: `PUT /reservas/dias/{data}`
  (`DiaExcecao`, `agenda.definir_dia`).
- 🔑 **Abrir é tabela nova (`reserva_dias_especiais`, chave loja+data); fechar CONTINUA sendo
  `reserva_bloqueios`** (de = ate = a data). O bloqueio já existia com motivo e o site já o
  explicava — só não tinha tela nenhuma: esta é a primeira.
- 🔑 **O dia especial entra em `janela_do_dia`**, então agenda, disponibilidade, gravação,
  remarcar e site respeitam a exceção pela mesma regra. Bloqueio vence (os chamadores o
  conferem antes). `janelas(de, ate)` faz o mesmo em lote para o calendário e para a tarja
  "aberto agora"/"abre Seg 09:00" do site, que agora olha a DATA e não só a semana.
- ⚠️ **Uma data tem UM estado**: gravar tira o especial e o bloqueio anteriores antes. Dia
  dentro de bloqueio de vários dias **parte o bloqueio em dois** (`_tirar_do_bloqueio`) — abrir
  o dia 15 das férias de 10 a 20 não reabre o período inteiro.
- ⚠️ Não mexe em reserva já marcada: a resposta traz `reservas_fora` (fora da nova janela), e
  a tela mostra a mensagem como alerta.
- O site: bloqueio → `motivo` ("A casa não recebe neste dia: X."), como já era; dia especial →
  `aviso` novo ("Horário especial neste dia (10:00 às 16:00): Feriado, abrimos.").
- A tabela vai com os bloqueios em `OPERACAO` (`limpar_dados.py`) e em `preservar_reserva`.
- Cobertura: bloco 10b do `smoke_reserva_site.py`.

## Termo de consentimento (LGPD) no cadastro do site (migração 090, 24/09/2026)

🔑 **Pedido do dono:** *"no cadastro de cliente, adicionar o item Estou de acordo com o termo
de consentimento. O termo pode abrir em um popup … para seguir o cadastro é necessário ter
marcado."* Referência dele: o termo da LeadsFood (PDF). ⚠️ O nosso é texto PRÓPRIO, com a
mesma estrutura (dados, finalidades, compartilhamento, segurança, guarda, direitos do titular,
contato, mudanças), escrito para o que este sistema coleta — não cópia.
- **O texto mora na API** (`services/termo_consentimento.py`, `GET /publico/{loja}/termo`), com
  nome e contato da loja/empresa. 🔑 Porque o aceite grava a `VERSAO`: o que o cliente leu e o
  que o cadastro diz que ele aceitou saem do mesmo lugar. **Mudou o texto, muda a `VERSAO`.**
- `reserva_clientes.termo_aceito_em` + `termo_versao`. Nulos nos cadastros anteriores — não
  viram termo; preencher seria afirmar um aceite que não houve.
- ⚠️ **Só quem é NOVO vê a caixa**; quem é reconhecido pelo telefone segue direto. Se um
  cliente antigo mandar o aceite, ele é gravado (COALESCE), nunca sobrescrito.
- ⚠️ **A API recusa (422) o cadastro novo sem `aceite_termo`** — nas duas portas (reserva e
  catálogo, ambas por `clientes.identificar`). A caixa marcada no navegador não prova nada.
- Site: `<dialog>` nativo (Esc, foco e fundo vêm do navegador). O link é um `<button>` dentro
  do rótulo com `preventDefault`: abrir o termo não marca a caixa. "Li e concordo" marca.
- ⚠️ O termo cita envio de novidades/ofertas por WhatsApp/SMS e o aniversário, como o de
  referência. Se a casa não fizer isso, tirar a linha e subir a versão.
- Cobertura: seção 4/5 do `smoke_reserva_site.py`; `smoke_publico.py` manda o aceite.

## O grid de Clientes (24/09/2026)

🔑 **Pedido do dono:** *"dentro do Portal do Cliente, criar o menu e a página para listar os
clientes cadastrados, em grid paginado padrão do sistema."* Menu Portal de Clientes →
**Clientes** (mesmo nível de Reservas e Catálogos), tela `reservas/clientes/`, rota
`GET /reservas/clientes` (`clientes.consulta_da_lista` + `paginacao.pagina`, total no `X-Total`).
- ⚠️ **A rede inteira**, não a loja do seletor: o cadastro é único por telefone desde a 087.
  A coluna "Cadastro" traz a data e a loja onde nasceu. A rota ainda exige o módulo ligado na
  loja atual (`_unidade`), como todas do router.
- `reservas.ver` basta — a agenda já mostra nome e telefone a quem atende.
- Busca: nome (`ILIKE`, sem caixa; a base não tem `unaccent`) OU dígitos do telefone (3+).
- "Reservas" conta só as que valeram; canceladas e não-comparecimentos vêm à parte.
- Termo: "aceito" + data (versão no `title`); "sem registro" nos cadastros de antes da 090.
- Cobertura: fim da seção 5 do `smoke_reserva_site.py`.

## Fidelidade — o cartão de visitas (migração 091, 24/09/2026)

🔑 **Pedido do dono:** *"O cupom será por visita. Atualmente é utilizado o LeadsFood, onde tem
um QRCode na mesa, que o cliente lê e realiza o check-in. Após 10, ele recebe um almoço
grátis."* Conta e consome de segunda a sexta, "mas deixar configurado"; impressão dos QR com
quantidade, tamanho e informação extra; flag no Portal; link no site acima do "Entre em
contato". WhatsApp fica para uma fase própria. Estudo inicial: `docs/fidelidade-estudo.md`
(escrito antes da decisão por visita — a parte de pontos por real e cupom do PDV ficou de fora).

- **Menu** Portal de Clientes → Fidelidade → **Prêmios** (balcão, `fidelidade.operar`) e
  **Configuração** (`fidelidade.configurar`). Prêmios vem primeiro, como a Agenda antes do Salão.
  Permissões novas na 091, concedidas ali (Administrador/Gerente tudo, Salão só operar) e
  escondidas do catálogo com `reservas.*` quando nenhuma loja tem o Portal.
- **Rotas:** `routers/fidelidade.py` (config, token, `qrcodes.pdf`, prêmios, entregar) e, no
  `publico.py`, `POST /{loja}/fidelidade/cartao` e `/checkin`; `/casa` traz `fidelidade`
  (regras, SEM o token) ou nulo. Regra em `services/fidelidade.py`, PDF em `fidelidade_qr.py`.
- 🔑 **Um programa para a REDE** (`fidelidade_config`, linha única): o cadastro é único por
  telefone, então o cartão também. **Por loja** só a participação:
  `reserva_config.fidelidade_ligada` (a flag "Utiliza Fidelidade" do Portal).
- 🔑 **O QR é o mesmo para todas as mesas da loja**: `site_url/?loja=X&checkin=<token>`. O
  token prova que a pessoa viu o QR; "gerar outro" invalida os impressos (se um vazar). A
  numeração "Mesa 7" é só impressa. `site_url` fica na tabela (não no `.env`) para ajustar sem
  deploy — ⚠️ local, apontar para `http://localhost:3200` antes de testar o QR no celular.
- ⚠️ **Contra check-in do sofá**: uma visita por cliente por DIA (`UNIQUE (id_cliente, data)`,
  regra 8), só nos `dias_pontua` e, com `so_no_horario` (padrão), só dentro de abre–fecha do
  dia pela MESMA `agenda.janelas` (dia especial e bloqueio valem).
- Ao juntar `visitas` check-ins abertos nasce o prêmio (trava `pg_advisory_xact_lock(910,
  cliente)` contra dois prêmios). ⚠️ `premio`, `visitas` e `dias_consumo` são **congelados** no
  prêmio: mudar a configuração não mexe no que já foi ganho. Código de 6 letras sem 0/O/1/I/L.
- **Entrega**: o cliente mostra o código no cartão do site; o balcão busca em Prêmios e
  entrega. Recusa: já entregue, vencido, fora do dia de consumo DO PRÊMIO. Status derivado
  (`usado_em`, `vence_em`), não gravado.
- 🔑 **LGPD — termo versão `2026-09-24.2`**: acrescenta as visitas e o cartão. Quem aceitou a
  anterior vê a caixa no site antes do check-in; o aceite grava em transação PRÓPRIA (check-in
  recusado não desfaz o termo). `identificar` agora GRAVA a versão nova quando a pessoa aceita
  de novo (antes era COALESCE, "nunca sobrescreve").
- **Site**: item "Fidelidade" colado acima do contato (os catálogos entram antes dele);
  tela com os carimbos, "faltam N", prêmios com código. Chegando pelo QR, o check-in é
  AUTOMÁTICO depois do telefone (a leitura do QR já é o pedido); o `?checkin=` sai do endereço
  na hora, para o F5 não repetir.
- **PDF**: A4, três tamanhos que enchem a folha (G 1, M 4, P 12 por folha), título, chamada,
  informação extra e numeração opcional. QR conferido com leitor (OpenCV) no teste manual.
- Clientes ganhou a coluna Fidelidade (visitas no cartão e prêmios).
- Tabelas: `fidelidade_checkins`/`_premios` em `OPERACAO` e em `preservar_reserva`;
  `fidelidade_config` em `PRESERVADAS`.
- Cobertura: `smoke_fidelidade.py` (53, com localização e próxima visita).

### "No próximo é grátis e não vale o carimbo" (migração 093, 26/09/2026)

🔑 **Pedido do dono:** *"a cada 10 visitas 1 prêmio, ou seja o prêmio vem na 11ª visita … é
a 1. A cada 10, no próximo é grátis e não vale o carimbo."* Antes, o prêmio valia na hora
(podia ser usado na própria 10ª visita) e a visita do prêmio pontuava.
- `fidelidade_premios.vale_de` = dia seguinte ao do 10º check-in, **gravado** no prêmio como a
  validade (regra que o cliente leu ao ganhar). `entregar` recusa antes disso; o grid de
  Prêmios diz "vale a partir de dd/mm"; o site, "a partir da sua próxima visita".
- **A visita do prêmio não conta carimbo**, nos DOIS sentidos da ordem:
  - check-in feito ANTES de pedir o prêmio → `entregar` apaga o check-in de hoje (só o ABERTO,
    `id_premio IS NULL`) e avisa o balcão ("o check-in de hoje foi retirado");
  - prêmio entregue ANTES → o check-in do dia é recusado explicando.
  Dia do prêmio = `usado_em` no fuso da casa.
- ⚠️ Não é configurável, de propósito: é a regra do programa, não uma preferência de loja.

### Localização no check-in (migração 092, 24/09/2026)

🔑 **Pedido do dono:** *"tem como validar a localização ao ler o QR code e contar a visita? …
pode implementar a localização configurável."* Fecha a brecha que o token e o horário deixavam:
quem fotografou o QR marcando a visita do sofá, em dia de semana, com a casa aberta.
- `fidelidade_config.exige_local` (padrão **ligado**) e `raio_m` (padrão 200, 30–5000) — da
  REDE; `unidades.latitude/longitude` — de cada LOJA, gravadas em Fidelidade → Configuração
  ("usar minha localização atual", estando na casa, ou digitadas). `PUT /fidelidade/localizacao`.
- 🔑 **Quem decide é o SERVIDOR** (`conferir_local`, haversine): o site só pergunta ao celular
  e manda `latitude/longitude/precisao` no check-in. Conferir no navegador seria conferir no
  aparelho de quem quer burlar.
- ⚠️ **Desconta a margem de erro que o celular informa, mas nunca mais que o raio**: dentro de
  prédio o GPS erra 20–100 m (sem desconto, o cliente no salão seria recusado); sem teto, uma
  margem de 3 km aprovaria qualquer um. Precisão pior que 1.000 m (só pela rede) → pede GPS.
- ⚠️ Loja SEM coordenadas com a exigência ligada → check-in recusado dizendo "a casa ainda não
  configurou" (e a tela avisa em vermelho). Recusar é o lado seguro; a fidelidade nasceu
  desligada em todas as lojas, então ninguém é pego de surpresa.
- ⚠️ **Não se guarda a posição do cliente**, só `fidelidade_checkins.distancia_m`. Termo sobe
  para `2026-09-24.3` citando a localização (re-aceite de quem tinha a .2).
- A localização é pedida por ÚLTIMO, depois das regras baratas (token, dia, horário): "hoje não
  conta" é mais útil que um pedido de permissão que não resolveria nada.
- Não é à prova de GPS falso (app que falsifica posição) — é contra a foto do QR, a fraude
  provável. Alternativas descartadas por ora: QR rotativo num tablet, aprovação pela equipe.

### Código de confirmação no caixa, selos e a tela de QR codes (migração 097, 27/09/2026)

🔑 **Pedido do dono:** *"hoje o método de pontuação é a leitura do QR na mesa. Na configuração,
vamos implementar o método código de confirmação: no caixa tem um QR, o cliente lê e aparece
uma tela aguardando um código. Na tela do sistema aparecem os códigos e clientes; o usuário
passa o código … e pode informar a quantidade de selos, por padrão 1. Implementar também mais
QR codes: pontuação, cardápio (vai na mesa), reserva. Criar uma tela em reservas para
organizá-los."*
- `fidelidade_config.metodo` = `QRCODE_MESA` (a visita conta na leitura, 1 selo) ou
  `CODIGO_CAIXA`; `codigo_validade_min` (padrão 30). No caixa a LOCALIZAÇÃO não vale
  (`regras.exige_local` falso): quem confirma a presença é o atendente. E o check-in pelo QR
  da mesa é RECUSADO nesse método — seria um atalho em volta do atendente.
- Fluxo: site `POST /fidelidade/codigo/pedir` (depois do telefone, automático como na mesa) →
  `fidelidade_solicitacoes` PENDENTE (um por cliente, índice único parcial; ler de novo devolve
  o mesmo) → tela **Fidelidade → Códigos** (`GET /fidelidade/codigos`, atualiza a cada 5 s,
  pausa com a aba escondida) mostra nome, código de 4 algarismos e selos (± , `PUT`) →
  cliente digita → `POST /fidelidade/codigo/confirmar`.
  ⚠️ **O código NUNCA vai para o celular** — só para a tela do caixa. É o que prova que
  alguém da casa viu o cliente.
  ⚠️ `confirmar` DEVOLVE o erro em vez de levantar: a tentativa errada precisa ser gravada
  (a 5ª cancela o pedido), e a exceção desfaria a gravação. Vencido → VENCIDA (lazy).
- 🔑 **Selos**: `fidelidade_checkins.selos` e `parte`. O cartão soma SELOS. `_fechar_cartoes`
  fecha quantos cartões couberem; a visita que ultrapassa é REPARTIDA (a sobra vira `parte`
  nova do mesmo dia, sem prêmio). O índice único virou `(id_cliente, data, parte)` — a visita
  continua sendo uma por dia (a `parte 0`).
- O serviço foi repartido: `_validar_token`, `_validar_dia`, `_pode_pontuar_hoje`,
  `_registrar_visita`, `_fechar_cartoes` — os dois métodos passam pelas mesmas regras
  (dia que conta, casa aberta, uma visita por dia, visita do prêmio sem selo, prêmio na
  próxima visita).
- **Tela Portal de Clientes → QR codes** (`routers/qrcodes.py`, `GET /reservas/qrcodes`,
  `PUT /reservas/qrcodes/site`, `GET /reservas/qrcodes/pdf?tipo=`): site (`?loja=X`),
  reserva (`#reserva`), cardápio por catálogo ativo da loja (`&catalogo=ID#cardapio`) e
  fidelidade (o segredo). O endereço do site fica aqui (continua em
  `fidelidade_config.site_url`). A impressão saiu da configuração da Fidelidade e virou
  `reservas/qrcodes/impressao.tsx`, genérica. Registrada ANTES do router de reservas.
- Site: todo QR com `?loja=` escolhe a loja; `&catalogo=` abre o cardápio (o PDF aberto vai
  direto ao arquivo, na mesma aba — aba nova sem toque é bloqueada como popup). Os parâmetros
  saem do endereço na chegada.
  ⚠️ A lista pública de catálogos passou a mandar o `id` também do PDF (o QR o usa); o que
  protege o PDF com cadastro continua sendo o `arquivo_url` nulo.
- Cobertura: seções 5c e 5d do `smoke_fidelidade.py` (80 no total).

### O painel da fidelidade (migração 098, 27/09/2026)

🔑 **Pedido do dono:** *"uma tela para verificar os selos, os resgates, a validade, ajustar o
vencimento, dar selos, visualizar tudo que diz respeito ao plano de fidelidade em uma só tela."*
**Fidelidade → Painel** (`fidelidade/painel/`, primeiro do subgrupo): números do programa
(`GET /fidelidade/painel/resumo`, os cartões filtram o grid), participantes em grid paginado
(`GET /fidelidade/participantes`, busca e filtros com prêmio / vencendo / vencidos) e a ficha
do cliente numa janela (`GET /fidelidade/participantes/{id}`): cartão, prêmios, selos lançados
e pedidos de código.
- ⚠️ **Ver é do caixa (`fidelidade.operar`); mexer é da gerência (`fidelidade.configurar`)**:
  dar selos (`POST …/selos`, motivo obrigatório), retirar um lançamento ABERTO
  (`DELETE /fidelidade/selos/{id}` — o que já virou prêmio não sai) e ajustar o vencimento
  (`PUT /fidelidade/premios/{id}/vencimento`, nunca antes do `vale_de`; guarda
  `vencimento_original` na 1ª mudança; prêmio entregue recusa). Tudo auditado.
- 🔑 `fidelidade_checkins.origem` (QRCODE, CODIGO, MANUAL; as antigas ficam VISITA), `motivo` e
  `concedido_por`. ⚠️ **O selo MANUAL não é a visita do dia**: entra numa `parte` acima de
  zero, e `_ja_fez_hoje` passou a olhar só a `parte 0` — o cliente ainda faz a visita de
  verdade no mesmo dia. A sobra repartida herda a origem do lançamento que a gerou.
- Cobertura: seção 5e do `smoke_fidelidade.py` (93 no total).

## ✅ O consumo (resgate) do prêmio da fidelidade (pendente de 28/09/2026, construído na 1.2.1)

🔑 **Pedido do dono:** *"implementar o consumo do prêmio adquirido"*, e em seguida: *"vamos
gravar em memória este resgate do prêmio, por isto preciso validar com a cliente como é
utilizado. E implementamos isto depois."* **Nada construído — aguarda a validação com a
cliente.**
- **O que existe hoje:** o prêmio nasce ao completar o cartão (código de 6 letras, vale da
  visita seguinte, `vence_em`, `dias_consumo`). O balcão ENTREGA em Fidelidade → Prêmios ou no
  Painel: marca `usado_em`/`usado_por`/`id_unidade_uso`, e retira o selo do dia se houver.
- **O que falta decidir e construir:** o prato servido de graça NÃO sai do estoque pelo
  Botané e o custo dele não aparece em lugar nenhum — a não ser que o caixa o lance no PDV
  (aí entra como venda de valor zero, custo no CMV teórico e receita zero, puxando o food
  cost para cima). As opções levadas ao dono:
  1. **Baixa + custo pelo Botané**: ao entregar, escolher o(s) prato(s); baixa o estoque
     (produz na hora se NA_HORA) e o custo cai numa linha própria "prêmios de fidelidade" na
     apuração — fora da receita e do teórico, como o consumo interno. Dá o custo do programa
     por mês. (Recomendada.)
  2. **Pelo PDV**: o caixa lança o prato a zero no PDV; o Botané só liga o cupom ao código do
     prêmio, para o relatório de custo do programa.
  3. Só marcar como usado (o que já existe).
  E, se houver custo: linha própria no CMV ou junto com consumo interno.
- ⚠️ Perguntas para a cliente: o prêmio é sempre o mesmo prato ou o cliente escolhe? é
  lançado no PDV hoje (a zero, com desconto de 100%)? quem entrega (caixa, garçom)? o custo
  do programa precisa aparecer separado no CMV?
- **03/11/2026 — estudo do vínculo documento × prêmio**: [`docs/fidelidade-resgate-estudo.md`](../fidelidade-resgate-estudo.md).
  A 134 já trouxe o motivo PREMIO (baixa pelo custo, fora da receita) e `vendas.id_premio`
  sem uso; a proposta é o documento Prêmio ENTREGAR o prêmio na mesma transação (opção 1
  acima). Dono respondeu: o almoço vai num documento do PDV que NÃO
  é importado e é lançado à mão depois — o documento manual é o único registro, e o caso
  principal é prêmio já entregue → o documento só liga. Código: obrigatório (dono, 03/11).

### O documento com motivo Prêmio liga o prêmio (migração 147, 1.2.1, 03/11/2026)

🔑 **Pedido do dono:** *"sim, obrigatório, pode construir"*. Estudo:
[`docs/fidelidade-resgate-estudo.md`](../fidelidade-resgate-estudo.md).
- **Vendas ▸ Lançar, motivo Prêmio → `codigo_premio` OBRIGATÓRIO** (422 sem; o código em
  outro motivo é descartado). `fidelidade.ligar_ao_documento` roda DENTRO do savepoint da
  venda (a entrega volta se a venda falhar): prêmio já entregue → só liga; disponível →
  ENTREGA na DATA DO DOCUMENTO (meio-dia no fuso da casa se retroativo; as regras de vale_de,
  vencimento e dia de consumo conferidas naquele dia por `_conferir_dia_da_entrega`, a mesma
  função do balcão), tira o check-in aberto daquele dia e marca
  `fidelidade_premios.entregue_pelo_documento`.
- 🔑 **Cancelar o documento**: só devolve o prêmio quando foi o DOCUMENTO quem entregou; o do
  balcão continua entregue (o almoço foi servido) e volta a "sem documento". O check-in
  retirado não volta. Trocar a data do documento leva a entrega junto (`mudar_dia_da_entrega`).
- Banco (regra 8): `ck_vendas_premio` (`id_premio` só com motivo PREMIO) e `ux_venda_premio`
  (um documento NÃO cancelado por prêmio — o cancelado libera para um documento novo). O CHECK
  não exige código: os documentos Prêmio de antes da 147 não têm.
- Prêmios: aba **Sem documento** (`status=SEM_DOCUMENTO`, constante `SEM_DOCUMENTO`) com o
  botão "Lançar documento" → `/vendas/lancar?motivo=PREMIO&premio=COD` (só para quem lança
  vendas: `cmv.fechamento`/`cmv.painel`). ⚠️ Os prêmios IMPORTADOS do LeadsFood ficam fora de
  "sem documento" — servidos antes do Botané. O grid mostra o documento e o custo (o que saiu
  do estoque e não foi estornado). Entregar no balcão lembra de lançar o documento.
- Painel: `entregues_sem_documento`, `documentos_no_mes`, `custo_no_mes` (pela data do
  documento). Detalhe da venda: o prêmio, o cliente e quem entregou (balcão/documento).
  Conector: `lancar_vendas` aceita `codigo_premio`.
- Cobertura: `smoke_premio_no_documento.py` (27) e `verificar-premio-documento.mjs` (10, na
  bateria; cenário em `api/tests/cenario_premio.py`, telefone `00900002…`).

## Mensagens por WhatsApp — API oficial da Meta, por loja (migração 099, 28/09/2026)

🔑 **Pedido do dono:** *"envio de mensagens via WhatsApp para clientes, como reservas,
confirmação de reserva, prêmios e outros assuntos, de forma configurável; e a confirmação de
presença via WhatsApp."* E a decisão: *"API da Meta direto, com o número atual … tudo
configurável, numa aba nova dentro da loja: a loja faz toda a validação com a Meta e só
informa como vamos usar — fica configurável para outros clientes."* Estudo:
[`docs/whatsapp-estudo.md`](../whatsapp-estudo.md).
- **Aba WhatsApp no cadastro da loja** (`lojas/[id]` ganhou abas; `lojas/[id]/whatsapp/`:
  conexão, avisos, histórico). `admin.unidades`. Rotas `routers/whatsapp.py`
  (`/unidades/{id}/whatsapp`, `/teste`, `/mensagens`) e o webhook público
  `/publico/whatsapp/webhook` (registrado ANTES do `publico`).
- ⚠️ **Desde a 146 a conexão é por NÚMERO** (`unidade_whatsapps`) — ver a seção da 146 abaixo.
- **Credenciais na `integracoes`** (até a 146) (`servico = 'whatsapp'`, por loja, cifradas como Omie/PDV):
  token permanente e App secret. ⚠️ Nunca voltam na resposta ("configurado"), nem na
  auditoria; campo em branco no salvar MANTÉM o que está. `config` guarda phone_number_id,
  waba_id, número, versão da API e o `verify_token` (gerado na 1ª visita).
- **Modo simulado** (padrão): a mensagem vai para o histórico como SIMULADA e não sai. "Enviar
  de verdade" exige token e phone_number_id (400 sem eles).
- **Sete avisos** (`EVENTOS` em `services/whatsapp.py`, com o TEXTO do modelo pronto para
  cadastrar na Meta, variáveis {{n}} e categoria): reserva recebida, confirmada, lembrete com
  confirmação de presença (botões Confirmo / Preciso cancelar, antecedência em horas),
  cancelada pela casa, prêmio ganho, prêmio vencendo (dias antes), aniversário (marketing).
  `whatsapp_avisos`: liga/desliga, nome do modelo, idioma, antecedência — por loja.
- **Fila = histórico** (`whatsapp_mensagens`). ⚠️ `UNIQUE (id_unidade, evento, chave)`: a mesma
  mensagem não entra duas vezes (chave = reserva+data+hora; remarcar muda a chave). O laço
  `whatsapp.laco` (no `lifespan`, a cada 30 s, `SKIP LOCKED`) envia o que venceu; a cada 10 min
  `varrer` enfileira prêmio vencendo e aniversário. Falha → volta à fila em 5 min, 3 tentativas,
  e o erro aparece na tela da loja.
- **Disparos na MESMA transação** do fato: `reserva_mudou` (criar e remarcar no balcão, mudar
  status, reserva e cancelamento pelo site) e `premio_ganho` (em `_fechar_cartoes`). Remarcar e
  cancelar tiram da fila o que era da data velha. Cancelou o CLIENTE → sem o aviso "a casa
  cancelou".
- **Webhook**: GET confere o `verify_token` de alguma loja; POST acha a loja pelo
  `phone_number_id` e ⚠️ **confere a `X-Hub-Signature-256` com o App secret dela antes de
  mexer em qualquer coisa** (403 sem). Estados só AVANÇAM (lida não volta a entregue). Botão
  `CONFIRMAR:<id>` → `reservas.presenca = CONFIRMADA` (✓ na agenda); `CANCELAR:<id>` → reserva
  CANCELADA pela regra de status + presença CANCELOU. Em seguida uma RESPOSTA em texto livre
  (a janela de 24 h que o toque abriu). "PARAR" → `reserva_clientes.whatsapp_optout_em` (sai do
  aniversário).
- O envio real monta `template` com `components` body + botões quick_reply cujo `payload` é a
  referência da mensagem — conferido na suíte com a Meta falsa (`httpx.post` trocado).
- Tabelas: `whatsapp_mensagens` em `OPERACAO`, `whatsapp_avisos` em `PRESERVADAS`.
- Cobertura: `smoke_whatsapp.py` (43).
- ⏳ Falta: a loja fazer a parte dela na Meta (passo a passo na própria aba) e o 1º envio real.

## A conexão com a Meta por NÚMERO da loja (migração 146, 1.1.162, 30/10/2026)
🔑 **Pedido do dono:** *"foi realizado o cadastro somente do número; teria que criar uma
configuração completa como tem na aba WhatsApp da loja, onde permite enviar mensagem
automaticamente e receber os devidos retornos."* Desfaz a decisão 2 da 143 (conexão única por loja).
- **A conexão mora em `unidade_whatsapps`** (colunas `conectado`, `modo`, `phone_number_id` —
  índice único parcial —, `waba_id`, `api_versao`, `verify_token`, `credenciais` cifradas,
  `conta_do_principal`, `ultimo_status/ultima_mensagem`). ⚠️ **A `integracoes` com
  `servico = 'whatsapp'` deixou de ser lida**; a 146 copiou a de cada loja para o número de mesmos
  dígitos (senão o principal), com o MESMO `verify_token` — nada a refazer na Meta — e marcou as
  mensagens antigas com esse número.
- 🔑 **`conta_do_principal`**: o número usa o token e o segredo do principal (o caso comum: os números
  da loja no mesmo app da Meta). `_conexoes` resolve `cred` (o que o envio e a assinatura usam) e
  `cred_propria` (o "configurado" da tela).
- 🔑 **Por onde sai — `_por_onde`**: o número pedido explicitamente (o do CATÁLOGO do pedido, em
  `pedido_confirmado`; o que RECEBEU a resposta do cliente) → o do aviso (`whatsapp_avisos.id_whatsapp`,
  nulo = principal) → o principal. ⚠️ **O primeiro CONECTADO ganha**: número desligado não segura
  o aviso. Nenhum conectado: nada entra na fila. A mensagem grava `id_whatsapp`, e o envio usa a
  conexão DELA (desligada depois → CANCELADA "O número foi desligado ou removido").
- **Webhook**: o GET aceita o `verify_token` de qualquer número; o POST acha o número pelo
  `phone_number_id` e confere a assinatura com o segredo dele (ou o do principal). A resposta ao
  botão sai pelo mesmo número. ⚠️ O webhook é do APP na Meta: números no mesmo app usam um só.
- **Tela**: a lista saiu do cadastro da loja (que agora só aponta para a aba, `#whatsapps-na-aba`, e
  NÃO manda mais `whatsapps` ao gravar) e mora na aba WhatsApp: `numeros.tsx` (cartão por número,
  ★, "Conexão com a Meta" em `conexao.tsx`), avisos com "Sai pelo número" (`data-aviso-numero`).
  O PUT leva `numeros` (com `chave`: "novo-N" antes do id, é por ela que o aviso aponta para número
  recém-criado) e `avisos[].whatsapp`; `numeros` ausente = só os avisos. Token/segredo em branco mantém.
- ⚠️ **Teste que fotografa `unidade_whatsapps` tem de devolver TODAS as colunas**: o
  `smoke_whatsapps_da_loja` regravava só rótulo e número e apagou o `verify_token` da loja 1 na
  base local (corrigido).
- ⚠️ Os modelos de mensagem são da conta (WABA): número em outra conta precisa dos modelos lá.
- Cobertura: `smoke_whatsapp.py` (56, com a seção 8c de vários números) e `verificar-whatsapps.mjs` (13).
- 🔑 **151: o webhook também atende o número do ASSISTENTE** (da casa, em `integracoes`, não da
  loja): `whatsapp.receber` desvia o que é dele para `services/assistente.py`, com o segredo dele.
  Ver `administrativo.md`, seção do assistente.

## Reservas e Fidelidade visíveis no site (migração 144, 1.1.157, 30/10/2026)
🔑 **Pedido do dono:** *"nas configurações das reservas, criar uma opção se as reservas vão estar
visíveis no site. Fazer isto também para a Fidelidade. Caso desmarcado, não aparecerá o botão
desta ação."*
- `reserva_config.reservas_no_site` e `fidelidade_no_site`, **padrão true** (o site no ar não muda).
  No modelo `ConfiguracaoReservas` com padrão true: cliente antigo que não manda as marcas deixa
  as duas visíveis.
- `/publico/{u}/casa` devolve as duas (`_botoes_do_site`). O site esconde `#ir-reservar` e não
  monta `#ir-fidelidade`; F5 numa tela de reserva com as reservas fora do site volta ao início.
- ⚠️ **Esconder não é desligar.** `casa.fidelidade` continua vindo (o QR da mesa abre o check-in e
  conta a visita) e as rotas de reserva continuam respondendo — é só o botão. Quem desliga de
  verdade é "Utiliza Fidelidade" e "Aceitar reserva pelo site".
- Tela: Reservas ▸ Configurações, as duas caixas (`#reservas-no-site`, `#fidelidade-no-site`; a
  da fidelidade só vale com "Utiliza Fidelidade").
- Cobertura: `smoke_portal_no_site.py` (10) e `verificar-portal-no-site.mjs` (5).

## Plano de ação das reservas (30/10/2026, sem migração)
🔑 **Pedido do dono:** *"comece pelo plano de ação de reservas"* — depois da leitura do LeadsFood
que a casa usa (`docs/leadsfood-analise.md`, item 2). Reservas ▸ **Plano de ação**
(`reservas/plano-de-acao/`), `GET /reservas/plano-de-acao`, regra em `services/reservas_plano.py`.
- Três listas: **VIPs em risco** (3+ reservas, 120+ dias sem vir), **organizadores de grupo
  sumidos** (2+ reservas de 6+ pessoas, 120+ dias) e **adormecidos** (até 2 reservas, 90+ dias) —
  os padrões do LeadsFood. Os critérios vêm na query (padrão no que não vier) e a tela os ajusta
  na hora; ⚠️ não são gravados: é lente, não configuração.
- ⚠️ **A pessoa é o TELEFONE**, não o `id_cliente`: a reserva do balcão não liga ao cadastro (só
  a do site preenche `reservas.id_cliente`). Normaliza como o cadastro guarda (só dígitos, sem o
  55). Reserva sem telefone de 10/11 dígitos fica de fora. Nome: o do cadastro, senão o da
  reserva mais recente.
- 🔑 **Conta como visita**: CONFIRMADA, CHEGOU ou ENCERRADA com data ≤ hoje. CONFIRMADA no passado
  conta porque o balcão nem sempre marca a chegada. Faltas vêm à parte.
- ⚠️ **Quem tem reserva marcada para frente não entra.** **Cada pessoa numa lista só**, na ordem
  VIP → organizador → adormecido (`classificar`, função pura).
- O botão **abre** o WhatsApp de quem está na tela (`wa.me/55…?text=`) com o convite pronto,
  editável na tela (`{nome}` = primeiro nome, `{loja}` = nome fantasia da EMPRESA — o apelido
  "Matriz" não diz nada ao cliente). ⚠️ Não envia pela API oficial: reativação é marketing e
  pediria modelo aprovado na Meta. Quem respondeu "PARAR" (`whatsapp_optout_em`) aparece sem botão.
- ⚠️ **O histórico está no LeadsFood** (170 reservas desde 11/2025): até importar, o plano daqui
  só enxerga o que foi reservado no Botané.
- `reservas.ver`, como Clientes. Por loja (as reservas da loja atual).
- Cobertura: `smoke_plano_de_acao.py` (23) e `verificar-plano-de-acao.mjs` (15, na bateria), com
  o cenário em `tests/cenario_plano.py` (telefones `00900001…`, montar/limpar).

## Painel das reservas (30/10/2026, sem migração)
🔑 **Pedido do dono:** *"seguir para os gráficos"* — a "Análise de desempenho" e os "Grupos
grandes" do BI de reservas do LeadsFood. Reservas ▸ **Painel** (`reservas/painel/`),
`GET /reservas/painel?meses=&grupo_pessoas=`, regra em `services/reservas_painel.py`.
- 🔑 **Três contas diferentes:** *reserva válida* = CONFIRMADA, CHEGOU, ENCERRADA ou
  NAO_COMPARECEU com data ≤ hoje (a conta do LeadsFood, faltas dentro); *pessoas que vieram* =
  pessoas das válidas que NÃO faltaram; *no-show* = NAO_COMPARECEU ÷ válidas. Cancelada vem à
  parte; PENDENTE no passado não conta (nunca foi aprovada). ⚠️ Só o passado.
- Quadros: números do período, evolução por mês (com "Ver os números" em tabela), dia da semana
  (ISO, 1 = segunda, os 7 sempre), horário de chegada (por hora cheia), objetivo da visita
  (texto livre agrupado sem caixa/espaço; 7 mais frequentes, "Outros" e "Não informado" no fim)
  e grupos grandes (6+, com a evolução mensal). Medida Reservas/Pessoas e período (3/6/12/24
  meses) na URL.
- ⚠️ **Os meses vêm TODOS, com zero**: mês sem reserva é o vale da sazonalidade, não buraco.
- Clientes diferentes = telefones normalizados (o mesmo `FONE` do Plano de ação, agora exportado
  por `reservas_plano.py`); sem telefone válido, conta pelo nome.
- Desenhos: `GraficoBarras`/`BarrasDeitadas` do painel de vendas. `GraficoBarras` ganhou
  `maxRotulos` (padrão 12): no quadro de meia tela, doze meses encostavam — ali vão 6.
- ✅ Ano contra ano e sazonalidade entraram em 04/11/2026 — ver "Os painéis do LeadsFood" abaixo.
- Cobertura: `smoke_painel_reservas.py` (21, por DIFERENÇA antes/depois do cenário) e
  `verificar-painel-reservas.mjs` (18, na bateria), com `cenario_plano.py painel` (um ano de
  reservas determinístico).

## Os painéis do LeadsFood aqui dentro (1.2.2, 04/11/2026, sem migração)
🔑 **Pedido do dono:** *"podemos aplicar uma tela com todos os indicadores que são apresentados
lá?"* → *"sim, pode construir os três"*. Lidos no LeadsFood em 04/11 (só olhando): Desempenho ▸
Leads, Reservas (BI) e Fidelidade; o quarto, "Strategy", é só um blog.
- **Portal de Clientes ▸ Painel de clientes** (`reservas/clientes/painel/`,
  `GET /reservas/clientes/painel`, `reservas.ver`, `services/clientes_painel.py`): base, novos no
  ano/mês/hoje, novos por mês (6) e por dia (14), pirâmide idade × gênero (faixas de 5 do
  LeadsFood, "até 14" só se houver), gênero, top 10 cidades e origem.
  - 🔑 **Base da REDE**, sem filtro de loja (telefone único desde a 087), como o grid.
  - ⚠️ "Chegou" = `criado_em`, que a importação já grava com a "Data de criação" de lá.
  - ⚠️ Idade fora de 0–110 anos = "sem data" (nascimento digitado errado não vira bebê).
  - Cidade agrupada por `lower(trim())`, com a grafia mais usada (`mode()`).
  - Origem vazia = "Cadastro no Botané": só o importado tem origem.
- **Reservas ▸ Painel** ganhou `ano_contra_ano` e `sazonalidade` (`reservas_painel._historia`):
  sobre a HISTÓRIA INTEIRA (não o período) e só MESES FECHADOS. Em janeiro, ano passado inteiro ×
  retrasado. 🔑 Sem nada no ano anterior a variação é `None` e a tela diz "sem reservas para
  comparar" — o LeadsFood mostra "+0%" com 0 contra 154. Sazonalidade = média de cada mês do
  calendário do primeiro mês com reserva ao último fechado, com zero onde não houve.
- **Fidelidade ▸ Painel** ganhou check-ins por mês (com clientes únicos), por dia (14) e "Quem
  mais veio" (30 dias e sempre, 10 cada; o nome abre a ficha). `GET /fidelidade/painel/graficos`,
  `services/fidelidade.graficos`. ⚠️ Check-in = `parte = 0` (o selo manual não é visita).
  ⚠️ O "desde sempre" daqui é menor que o de lá: a importação trouxe só os selos dos cartões em
  aberto, não os cartões que já viraram prêmio.
- Desenho: `GraficoBarrasPareadas` (duas barras por ponto, UM eixo, legenda sempre, parcial
  tracejado) em `vendas/painel/graficos.tsx`; a 2ª série usa o token novo `--color-serie-2`
  (#b08a3e). ⚠️ O latão reprovou no validador de paleta (protan 5,6 contra a erva).
- ⚠️ **Enquanto a casa usar o LeadsFood, os números daqui param na última importação** (em 04/11
  lá havia 9 contatos e 6 check-ins novos): bater com o de lá só depois da troca ou reimportando.
- Cobertura: `smoke_paineis_leadsfood.py` (30, por diferença) e `verificar-paineis-leadsfood.mjs`
  (19, na bateria). `verificar-painel-reservas.mjs` passou a esperar 6 desenhos.
  ⚠️ No verificador, o clique no ranking é `$eval(b => b.click())`: o `p.click` caía na faixa
  fixa do rodapé (aviso de instalar) depois de rolar.

## Aniversariantes no Painel de clientes (1.2.3, 04/11/2026, sem migração)
🔑 **Pedido do dono:** *"podemos colocar no Painel de cliente algo relacionado a aniversariantes"*.
Quadro no fim do painel (`reservas/clientes/painel/aniversariantes.tsx`), dados em
`clientes_painel._aniversariantes` dentro do mesmo `GET /reservas/clientes/painel`.
- Abas **Hoje / Próximos 7 dias / Em <mês> / Em <mês seguinte>** (os filtros prontos do LeadsFood
  mais o mês que vem, para planejar). A API manda a lista do mês corrente INTEIRO (inclusive quem
  já fez, `faltam` negativo) e do seguinte; as abas recortam na tela. Abre na primeira aba com
  gente; a aba vai para a URL (`?aniversario=`).
- Botão **WhatsApp** = `wa.me` com o parabéns editável (`{nome}`, `{loja}`; `montarMensagem` do
  Plano de ação). ⚠️ ABRE, não envia. O parabéns automático é outra coisa: o aviso ANIVERSARIO
  do WhatsApp da loja (`whatsapp.varrer`), só com número conectado. Quem disse PARAR
  (`whatsapp_optout_em`) aparece sem botão.
- A rota passou a devolver `loja` (o fantasia da empresa, `clientes_painel.nome_da_casa`, mesma
  regra do Plano de ação).
- ⚠️ Mesma régua da pirâmide: nascimento fora de 0–110 anos fica fora. ⚠️ 29/02 comemora em 28/02
  no ano comum. ⚠️ Em dezembro, o "mês que vem" é janeiro do ano SEGUINTE (a idade conta por ele).
- ⚠️ Na base LOCAL, janeiro aparecia inflado: 164 "Tela Pedido" (02/01/1988) e 14 "Site Pedido",
  com 70 pedidos, deixados pelos verificadores de pedido. Apagados em 04/11, e desde então
  `verificar.mjs` e `verificar-pedido-site.mjs` chamam `api/tests/limpar_clientes_de_teste.py` no
  fim (SQL direto, casando nome + nascimento + cidade do cadastro de teste).
- Cobertura: +10 em `smoke_paineis_leadsfood.py` (40) e +5 em `verificar-paineis-leadsfood.mjs`
  (25). ⚠️ No verificador, a troca de aba espera a URL: `useEstadoNaUrl` escreve com 300 ms.

## Importação do LeadsFood (migração 145, 30/10/2026)
🔑 **Pedido do dono:** *"siga para a importação do LeadsFood"*. Portal de Clientes ▸ Clientes ▸
**Importar do LeadsFood** (`reservas/clientes/importar/`), `POST /reservas/importar-leadsfood`
(multipart, `simular=true` padrão, `reservas.configurar`), regra em
`services/importacao_leadsfood.py`.
- Quatro CSVs, qualquer combinação: **contatos**, **reservas**, **selos em aberto** e **prêmios**.
  O serviço reconhece o arquivo pelas colunas e recusa o que veio no campo errado.
- ⚠️ **Como tirar os arquivos do LeadsFood** (descoberto na extração de 30/10):
  - Reservas que passaram ficam ARQUIVADAS lá: exportar com o filtro de status removido E
    "Registros excluídos → Exibir" — senão o arquivo sai vazio (a lista mostra só as futuras).
  - Check-in NÃO tem exportação. 672 check-ins = 672 selos (um por check-in); os de cartão
    completado ficam arquivados. Os NÃO arquivados (253) são os cartões em aberto: o arquivo
    de selos é a lista da tela (sem filtro de status, sem arquivados, "por página: todos"),
    gravada em CSV `nome,celular,pin,campanha,status,criado_em`.
  - Prêmios: tirar o filtro "Não utilizado" (41 no total). O CSV não traz quando o prêmio nasceu
    nem o PIN: `vale_de` volta a validade da casa a partir do vencimento; o código é novo.
  - O LeadsFood reaplica o filtro padrão de cada tela ao abrir de novo — tirar não estraga nada.
- 🔑 **Pode repetir até virar a chave.** Cliente pelo telefone (o daqui só ganha campo vazio e
  o `criado_em` recua para o primeiro contato); reserva por loja+telefone+dia+hora e prêmio por
  cliente+vencimento (índices parciais da 145, só sobre `importado_de`); a repetida atualiza o
  status, e o prêmio só ANDA para usado. ⚠️ **Selos em aberto são FOTO**: o selo importado que não
  está no arquivo novo sai (o cartão fechou lá). Visita marcada AQUI no mesmo dia vale, e a de
  lá vira "conflito" (não entra). Vários check-ins no mesmo dia = UMA visita com `selos` = N.
- 🔑 **A prévia é a importação desfeita** (`SAVEPOINT` + `ROLLBACK TO`): o número da tela sai do
  mesmo código que grava.
- Status: Compareceu → ENCERRADA, Não compareceu → NAO_COMPARECEU, Confirmado/Notificado →
  CONFIRMADA, Pendente → PENDENTE, Cancelado… → CANCELADA. Origem `SITE`; a mesa de lá vai na
  nota interna. Celular: só dígitos, sem o 55; fora de 10/11 dígitos é recusado com o nome (os
  10 recusados de 30/10 são estrangeiros ou com dígito a mais).
- A 145 também deu ao cadastro `email`, `uf`, `origem` e `etiquetas` (text[]). **Origem e
  etiquetas aparecem no grid de Clientes** (pedido do dono, 30/10, 1.1.161): origem vazia sem
  importação = "Site" (o cadastro só nasce pelo nosso site); importado mostra "do LeadsFood"
  embaixo; etiquetas como `Etiqueta`. A tela de Clientes não tem relatório — nada a acompanhar.
- ⚠️ **Um arquivo de selos INCOMPLETO apaga selos reais** (a foto retira todo selo importado
  que não está nele). Aconteceu em 30/10 na base local: o roteiro de navegador gravou um arquivo
  de teste de um cliente só e levou os 253 selos reais (reimportados em seguida). Agora o
  roteiro grava SEM o arquivo de selos, e a prévia mostra um alerta (`#leadsfood-alerta-selos`)
  quando alguma visita importada vai sair. Teste que grava selos tem de devolver a loja
  (`preservar_reserva`), como a suíte de API faz.
- ⚠️ `api.upload` (front) passou a mandar o `X-Unidade`: sem ele, toda importação (esta e a do
  Patrimônio) caía na primeira loja do usuário, não na do seletor.
- **Base local, 30/10:** a importação real entrou (3.607 clientes, 184 reservas, 253 selos em
  200 visitas, 41 prêmios). Painel conferido contra o BI deles: 165 válidas × 170, 39 × 38
  no-shows, 58 × 57 grupos — a diferença são as 16 pendentes que eles contam.
  ⚠️ "Pessoas que vieram" dá mais que o "548" deles: aqui CONFIRMADA no passado conta como veio
  (19 reservas que a casa não marcou lá). O Plano de ação também difere (89 adormecidos × 126):
  o deles mede "sumiu" pelas visitas da fidelidade junto com as reservas.
- 📁 Os arquivos da extração ficam em `api/arquivos/leadsfood/` (fora do git — dado pessoal).
  Levar ao ar = subir os mesmos quatro na tela, no sistema online (ou exportações mais novas).
- Cobertura: `smoke_importacao_leadsfood.py` (35) e `verificar-importacao-leadsfood.mjs` (11, na
  bateria), com CSVs sintéticos (telefones `00900003…`/`00900004…`).

## Site do cliente no layout novo (05/11/2026, 1.3.2)

🔑 Pedido do dono: *"gostaria que fosse mais moderno e simples. Onde o cliente sinta algo moderno
e com fluidez"*, protótipo aprovado (`apresentacao/site-novo/`, artifact
https://claude.ai/artifact/CX9QXW8NGc1Ze8WzLHehBd) e *"pode implementar igual ao protótipo,
lembrando que podemos ter N catálogos"*.
- **Só a cara mudou**: ids, `data-tela`, fluxo (telefone primeiro, carrinho na aba, check-in pelo
  QR), traduções automáticas — tudo de sempre. `apresentacao/site-novo/aplicar.py` é o script que
  transformou o `site/index.html` antigo (com `css-base.css`, `css-novo.css`, `js-novo.js`,
  `traducoes-novas.js`): fica como registro do que mudou, NÃO roda de novo sobre o site novo.
- Capa verde só no início (logo, saudação pela hora do aparelho, nome, idioma e tarja); porta grande
  "Reserve sua Mesa" (`#ir-reservar`, título num `<strong>` — o teste de idioma lê `#ir-reservar strong`);
  atalhos Cardápio (`#ir-cardapio`) e Fidelidade (`#ir-fidelidade`); "Fale com a gente" (`#ir-contato`)
  vai SEMPRE à tela de contato (WhatsApp grande, endereço, horário, "Como chegar" no mapa).
- 🔑 **N catálogos**: cada um é um CARTÃO com capa (`cartaoDeCatalogo`) na fileira `#itens` (rola de lado,
  scroll-snap) e na grade `#lista-catalogos` da tela nova `catalogos` ("Ver tudo", com 3 ou mais).
  ⚠️ O texto do cartão é SÓ o nome (a capa é `aria-hidden`) — os testes conferem `textContent === nome`.
  A capa vem de `/publico/{loja}/catalogos` → `capa`: 1ª foto de seção na ordem; sem, 1ª foto de prato
  vivo; PDF = nula (ícone). Atalho/aba Cardápio: 1 catálogo abre direto; vários, a grade.
- **Abas de baixo** (`#abas`): Início sempre; Cardápio/Reservar/Fidelidade só se a casa oferece
  (`montarAbas`). ⚠️ Somem no carrinho e no telefone (`quem`) — o botão do fim ficava atrás delas.
- ⚠️ **A tela atual vai no `<body data-tela-atual>`, NUNCA `data-tela`**: com `data-tela` no body, o
  seletor `[data-tela="secao"] .voltar` dos testes passou a casar a página inteira.
- Reserva: pessoas com − e + (mexem no MESMO `#pessoas` e disparam `input`), os próximos 14 dias em
  que a casa abre em botões (`#dias`, de `casa.dias`) e o calendário `#dia` como "Outro dia" — os
  botões só preenchem o campo. Seção do cardápio: as seções em pílulas (`#pilulas-secoes`). Prato em
  cartão com foto pequena à direita. Fidelidade: cartão verde com "6/10" no canto (`#cf-conta`).
- Movimento: telas entram deslizando, carrinho sobe, selo de "pronto" salta; `prefers-reduced-motion`
  desliga tudo. Fonte do corpo Plus Jakarta Sans (a do sistema); títulos seguem a fonte da casa.
- Cobertura: `verificar-site-novo.mjs` (18, na bateria) + os de sempre do site.

## O crédito na barra das abas (03/12/2026)

Pedido do dono: *"coloca o rodapé dentro da parte que tem os botões de início, reserva, fidelidade. Um
traço e o texto."* "Desenvolvido por Marcelo Melz" é um `<p class="credito" id="credito">` DENTRO do
`nav#abas`, embaixo de `.abas-botoes` (o grid dos botões saiu do `nav` para esse miolo), com
`border-top` fino e 10,5 px na `--tinta-suave`. Vale no `site/index.html` e na cópia em `web/public/portal`.
- ⚠️ A barra cresceu ~16 px: subiram junto a folga da `.folha` (112), o `scroll-padding-bottom` (126),
  a barra do carrinho (104), o `#confirmar` (108) e o botão de subir (170).
- ⚠️ Casa só com o Início não mostra a barra — e então nem o crédito (a regra de `montarAbas`).
- ⚠️ Não vai no sistema interno (foi lá primeiro, e o dono corrigiu); antes disso, chegou a ficar no pé do
  conteúdo, e o dono pediu dentro da barra. Cobertura: `verificar-liberacao.mjs` seção 1.
## App de reservas: idioma e estado em toda tela, "Como chegar" preciso, hub só com cadastro (04/12/2026, sem migração)

🔑 Pedidos do dono: *"no app eu consigo alterar o idioma e ver se está aberto somente na primeira tela"*, *"como chegar
mais preciso"*, *"tirar a avaliação e o Wi-Fi do app, para somente o Cardápio Vivo; no app, quando tiver cadastro"*.
- Fora do início a capa vira uma FAIXA fina com o idioma e o estado (`.capa-casa` some); antes ela sumia inteira.
- `GET /publico/{loja}/casa` devolve `cep` e `mapa` (`{lat, lng}` da loja — o mesmo ponto do check-in da fidelidade).
  O "Como chegar" (`rotaAteACasa`) abre a ROTA (`maps/dir/?api=1&destination=`) até o ponto; sem ele, até o endereço com
  o CEP. ⚠️ Sem latitude/longitude cadastradas na loja, cai no endereço.
- O hub do Cardápio Vivo (avaliação e Wi-Fi) aparece na MESA (token) e na prévia; pelo app (sem token) só para quem se
  identificou no site — o feed lê `botane.sessao` (sessionStorage, mesmo endereço e mesma aba). Teste em
  `verificar-cardapio-vivo.mjs` (5b).
- 🔑 **Faixas no início (04/12/2026, pedido do dono: "tirar a imagem com destaque e deixar somente as faixas, como a
  Reserva de mesas, todos em uma linha").** Atalhos (cardápio, fidelidade, vales) e catálogos — no início e na grade
  de "todos" — viraram faixas iguais à da reserva: um por linha, ícone, título e seta; a foto de capa saiu
  (`cartaoDeCatalogo` só desenha o ícone; o nome vai em `.rotulo-cat`). `verificar-site-novo.mjs` confere.
  ⚠️ `verificar-pedido-site.mjs` já falhava antes (o carrinho não abre no passo 2) — não é das faixas; investigar.
- 🔑 **Sem a divisão "Catálogos", avaliação discreta, Wi-Fi com cadastro e o link do lugar (186, 04/12/2026).** Pedidos do
  dono: *"não precisa a divisão de Catálogo, os catálogos aparecem na sequência da reserva — assim fica duplicado"*;
  *"cadastrar um link para avaliação no Google … um botão mais discreto abaixo do fale conosco, e mais embaixo o Wi-Fi e
  a senha quando tiver cadastro"*; *"no como chegar, uma opção de colocar mais exato o local"*.
  - Catálogos em faixas LOGO ABAIXO da reserva, sem título nem "Ver tudo"; o atalho "Cardápio(s)" saiu (repetia). A aba
    Cardápio de baixo continua.
  - Migração 186: `unidades.maps_url` (o link do lugar no Google Maps) e `google_avaliacao_url` de 300 para 1000 (o link
    `/maps/place/…` passa de 400). Os dois no cadastro da loja (cartão "Site e cardápio da mesa").
  - `GET /publico/{loja}/casa`: `maps_url`, `avaliacao_url` e só `tem_wifi`. ⚠️ A SENHA do Wi-Fi sai por
    `POST /publico/{loja}/wifi` com o telefone conferido (403 sem cadastro), como o catálogo que exige cadastro.
  - "Como chegar": `maps_url` → ponto (lat/lng) → endereço com CEP.
  - ⚠️ Testes que clicam nas faixas por COORDENADA podem cair na barra de abas fixa (a faixa fica atrás dela no pé da
    tela): os testes passaram a clicar pelo elemento (`$eval(..., b => b.click())`). O mesmo na barra do carrinho, que
    sobe animada (.35 s) — era a falha antiga de `verificar-pedido-site.mjs`, não um defeito do site.
  - Cobertura: `verificar-site-avaliacao-wifi.mjs` (9) e `verificar-site-novo.mjs`.
- 🔑 **Faixas mais finas e com o texto no centro (04/12/2026, pedido do dono).** Reserva, catálogos, fidelidade, vales e
  contato: padding 10/14, ícone 36 px, texto centralizado; a seta da direita tem a largura do ícone para o texto ficar
  no centro da faixa. Bloco de CSS logo depois de `.cartao-catalogo .rotulo-cat`.

## O app configurável, o horário de cada dia e o crédito sem a barra (187, 05/12/2026)

🔑 Pedidos do dono: *"faz o app de reserva configurável pelo cliente por dentro do sistema"*; *"mesmo com horários
diferentes, no app aparece sempre o mesmo horário"*; *"mesmo sem o rodapé com os botões, colocar o desenvolvido por…
mesmo na tela de seleção de loja"*.
- **Portal de Clientes ▸ App de reservas** (`/reservas/app`, `reservas.configurar`, loja atual): `site_config` (187,
  jsonb por loja), `services/site_config.py` (PADRAO = os textos de antes), `GET/PUT /reservas/app`. Textos das faixas
  (reserva, contato, avaliação), AVISO no topo (`#aviso-inicio`) e chaves mostrar_catalogos/vales/contato/avaliacao/
  wifi/horarios. `GET /publico/{loja}/casa` traz `app` (+ `padroes`: os textos padrão, que o site traduz; o texto próprio
  vai como a casa escreveu). O site aplica em `aplicarApp()` e usa classes no body (`sem-catalogos`, `sem-contato`,
  `sem-horarios`), que valem qualquer que seja a ordem em que as partes carregam. O que já tinha lugar continua lá (a
  tela aponta): mostrar Reservas/Fidelidade e horários (Reservas ▸ Configuração), aparência (Cardápio Vivo), links e
  Wi-Fi (cadastro da loja).
- **Horário de cada dia**: `casa.semana` (dia, abre, fecha) e `linhaDaSemana()` junta os dias seguidos de horário igual
  ("Ter–Sex 09:30–18:00 · Sáb 09:00–13:00"). Antes ia a lista de dias + só o horário de HOJE, e parecia valer para todos.
- **Crédito solto** (`#credito-solto`): no fim da página quando a barra das abas NÃO aparece (o body nasce com
  `sem-abas`; escolha de loja, carrinho, telefone). Com a barra à vista, some (o da barra basta).
- Cobertura: `smoke_app_e_avisos.py` (14) e `verificar-app-reservas.mjs` (12; a escolha de loja é simulada respondendo
  `/publico/lojas` com duas lojas, porque a base local tem uma).

## Imagem do topo, cores do app e o menu "App" (190, 05/12/2026)

🔑 Pedidos do dono: *"permitir configurar a imagem de fundo do topo do app, que hoje está um fundo verde somente. Permitir
 configurar as cores do app. Adicionar tudo isto na prévia"* e *"mudo o nome no menu para App"*.
- Menu e título: **App** (rota segue `/reservas/app`).
- `site_config.imagem_topo_url` (190) — COLUNA, não chave do jsonb: a varredura de órfãos só enxerga coluna `*url*`; no
  jsonb a imagem seria apagada pela limpeza. `POST/DELETE /reservas/app/imagem-topo` (troca na mesma transação e apaga a
  anterior). `salvar` não toca na coluna.
- Cores no jsonb: `cor_topo`, `cor_principal`, `cor_fundo` (#RRGGBB, conferido; vazio = a de antes). Fora dos `padroes`.
  `GET /reservas/app` traz `imagem_topo` e `cores_da_casa` (Aparência do Cardápio Vivo) para a prévia pintar o real.
- Site: `aplicarCoresDoApp` (dentro de `aplicarApp`, DEPOIS de `aplicarMarca`): `--erva`, `--papel` (só claro),
  `--cor-topo` e `.capa.com-imagem` (véu escuro + `--img-topo` com `?w=1200`). Só #RRGGBB e caminho próprio vão ao CSS.
- Prévia: topo com imagem/cor, faixas brancas com o ícone na cor principal, fundo na cor de fundo (cores fixas do tema claro).
- Cobertura: `smoke_app_e_avisos.py` (23) e `verificar-app-reservas.mjs` (18).

## Varredura do app: carregamento sem botão que some, menos espera e o endereço do pedido (07/12/2026, sem migração)

🔑 Pedido do dono: *"varredura no app de reservas para encontrar possíveis falhas e vulnerabilidades, e também melhor de
desempenho e usabilidade. No carregar dele, às vezes aparece botão que somem ao final do carregamento."*
- **A causa do botão que some**: o HTML nascia com "Reserve sua Mesa", "Fale com a gente", o nome e o medalhão padrão, e só
  DEPOIS das respostas (lojas → casa → catálogos, em fila) o site escondia o que a loja não usa — na Raiz,
  `reservas_no_site: false` apagava a reserva; com duas lojas, o início inteiro dava lugar a "Qual casa?".
- **Esqueleto**: `<body class="carregando">`; o início mostra `.esqueleto` (faixas com brilho) e a capa esconde nome,
  saudação, a tarja "…" e o "Botané" do medalhão. `terminarCarregamento()` tira a classe ao fim da carga da loja (`finally`),
  ao ir para OUTRA tela (`ir()`) e num prazo de 8 s; reinicia a animação `entra` do início. Escolher a loja em "Qual casa?"
  chama `comecarCarregamento()` antes de `ir("inicio")`. ⚠️ Com a classe, os filhos do início ficam `display:none` — teste
  que clica por coordenada antes do fim da carga não acha o botão (os de hoje esperam o seletor).
- **Desempenho**: casa, catálogos e reserva em PARALELO (os catálogos não dependem da casa); `buscarHorarios()` saiu de
  `carregarLoja` (toda visita consultava horários, e na loja sem reserva só voltava erro) — `abrirReserva` busca ao entrar;
  `preconnect` à API (outro endereço). O HTML já sai comprimido (`br`, ~82 KB).
- 🔴 **Privacidade**: `POST /publico/{loja}/pedidos/meus` pede só o telefone e devolvia o ENDEREÇO de entrega inteiro.
  `pedidos.publico()` agora manda `endereco_mascarado` ("Rua das Flores, •••"); o site e o Cardápio Vivo não mostravam
  esse campo, e a casa vê o completo pelas telas de dentro. Cobertura: `smoke_pedidos` seção 3.
- O que ficou como estava, com o dono sabendo: o telefone sozinho abre reservas (ver/cancelar), pedidos (ver/cancelar),
  o cartão fidelidade e o Wi-Fi — decisão de 24/09/2026; o freio é 20 tentativas/hora por origem EM CADA LOJA. A saída
  definitiva é um código de confirmação pelo WhatsApp (modelo de autenticação na Meta) — proposta, não feito.
- Conferido sem achado: todo texto do servidor que vai para HTML passa por `esc`; preço do pedido é do servidor; o lote de
  métricas tem freio e teto de 32 KB; comprovante vai para arquivo privado.

## App orgânico, Clientes com ordem e filtros, e o histórico de acessos do cliente (195, 07/12/2026)

🔑 Pedido do dono: *"deixar ele mais suave e intuitivo … botões mais arredondados, sem uma cara de IA, algo mais orgânico.
No painel de cliente colocar ordenações, para vermos quem são os últimos cadastrados, filtros. E podemos até ligar as
métricas ao usuário. Exemplo, histórico de acessos."*
- **App — camada orgânica**: bloco "CAMADA ORGÂNICA" no FIM do `<style>` (tirar o bloco volta ao de antes): corpo em
  Nunito (era Plus Jakarta Sans; o `<link>` das fontes trocou junto), faixas em cápsula (30px), ícones em círculo, seta
  mais leve, sombras quentes sem contorno, toque que afunda (scale .985), capa sem os anéis (brilhos suaves, curva 38px),
  abas sem a linha dura, grão de papel só no tema claro, telas entrando com 8px em .5s. Mesmos ids e telas.
- **Clientes** (`/reservas/clientes`): ordem pelos cabeçalhos (`ordem`/`direcao` na URL; abre em `cadastro desc` = os mais
  recentes), filtros origem, loja do cadastro, acesso ao app (7/30/90/nunca), reservas, aniversário do mês, fidelidade,
  termo e período do cadastro. `reserva_clientes.ORDENS_DA_LISTA` é lista FECHADA (o texto da URL nunca vira SQL);
  aniversário ordena por "0MMDD"/"1MMDD" (texto: 29/02 não estoura). Coluna nova "Último acesso". O nome abre a ficha.
- **Ficha** `/reservas/clientes/[id]` + `GET /reservas/clientes/{id}`: cadastro, últimas 15 reservas e pedidos e os
  ACESSOS ao app (uma linha por visita: quando, quanto tempo, de onde veio, aparelho, cardápios, pratos, telas, cliques e o
  que fez). `app_metricas.historico_do_cliente`.
- **O vínculo (195)**: `app_visitantes (visitante, id_cliente)`. O site manda `cliente` (o telefone de `eu`) no lote de
  métricas; `app_metricas.vincular` liga o navegador ao cadastro (qualquer cadastro). O telefone não vai para os eventos.
  O histórico inclui o que o aparelho fez antes de se identificar. Retenção de 25 meses vale para o vínculo.
- 🔴 **Termo "2026-12-07"** (cita o histórico de acessos). **Decisão do dono (07/12/2026): "os clientes que já estão na
  base não precisam aceitar mais, somente os novos"** — a versão nova é a que o cadastro novo aceita; a base continua em
  dia. `termo_consentimento.em_dia(versao)` (≥ `VERSAO_EXIGIDA` "2026-09-24.3") substituiu os `!= VERSAO` da fidelidade
  (check-in, código do caixa, cartão e a mesa do Cardápio Vivo). ⚠️ Versão nova de termo NÃO deve comparar com `VERSAO`:
  faria a base inteira reaceitar.
- Cobertura: `smoke_app_metricas.py` seções 6 e 7 (63 no total).
- 🔑 **Telefone sem o 55 (196, 07/12/2026, pedido do dono).** Desde 05/12 o celular preenchia "+55…" no campo do app
  (`autocomplete="tel"`): 7 cadastros com 12/13 dígitos, 4 duplicando quem já existia sem o 55 (nenhum com reserva ou
  fidelidade). Agora: campo `autocomplete="tel-national"` + aviso "Só o DDD e o número, sem o 55" (`#dica-fone`);
  `reserva_clientes.sem_o_55` em `telefone_valido` (12/13 com 55 → sem; aceita só 10/11 depois) e no vínculo do
  histórico. ⚠️ DDD 55 (RS) de 10/11 dígitos fica como está. A 196 junta o duplicado no cadastro antigo (completa os
  campos vazios, leva o termo mais novo, repassa reservas, pedidos, fidelidade, mensagens e app) e tira o 55 do avulso;
  cada par num bloco com EXCEPTION, para nunca travar o start. Cobertura: `smoke_telefone_55.py` (15).

## App ▸ Métricas: acessos, origem (QR ou outro lugar) e cada cardápio (192, 06/12/2026)

🔑 Pedido do dono: *"dentro do menu App, uma nova aba Métricas, onde podemos ter as métricas de quantas vezes cada
catálogo/cardápio foi acessado, dentre outras, se foi pelo qrcode ou vindo de outro lugar. Informações bem detalhadas
para analisar a eficácia do app."*
- **Gravação**: `app_eventos` (192, append-only, sem dado pessoal: `visitante` = id aleatório do navegador em
  localStorage `botane.visitante`, `sessao` = id da aba em sessionStorage `botane.metricas`, nova após 30 min parada).
  Site: o bloco `medir` logo depois de `PREVIA` em `site/index.html` (e a cópia em `web/public/portal`). Lote a cada 8 s
  e no `pagehide`, `fetch keepalive` em `text/plain` para `POST /publico/{loja}/app-eventos` (sem preflight entre
  origens, como os eventos do Cardápio Vivo). Fora na prévia.
- 🔑 **A origem é lida ANTES de `lerQrDaMesa` limpar o endereço**: `o=`/`utm_source` (links de divulgação); sem ele, o
  tipo do QR pelo endereço — `checkin` = fidelidade, `catalogo` = cardápio, `loja` + `#reserva` = reserva, só `loja` =
  site. ⚠️ Por isso os QR JÁ IMPRESSOS são reconhecidos sem reimprimir (os links do QR não mudaram). `encomenda` =
  vindo do Cardápio Vivo.
- O SERVIDOR classifica (`services/app_metricas.classificar`): o que o site afirma (lista fechada; origem inventada =
  direto), o domínio de onde veio (Instagram, Facebook, WhatsApp, TikTok, Google, outros buscadores, e-mail; pacote
  `com.instagram…` do Android), o navegador embutido (Instagram, FBAN/FBAV, TikTok) e, sem nada, "direto". Domínio da
  própria casa não é origem. Aparelho e sistema saem do User-Agent, que é descartado. Robô (bot/crawl/preview) não grava.
- Uma visita por sessão (índice único parcial `ux_app_evento_visita`): F5 e a volta do Cardápio Vivo não contam de
  novo. Catálogo/seção/prato repetido em menos de 2 min (F5, voltar) também não. Catálogo de outra loja vira nulo.
- Eventos: visita, tela (`ir()`), catalogo (`abrirCatalogo`, o link do PDF e o QR que abre PDF), secao, prato, clique
  (WhatsApp, Como chegar, avaliação, telefone, Instagram), reserva_feita, pedido_feito (inclusive o do Pix),
  vale_comprado, checkin, cadastro (`cadastro_novo`).
- **Tela** `/reservas/app/metricas` (abas Configuração | Métricas em `reservas/app/abas.tsx`), `reservas.configurar`,
  loja do topo, período na URL (`de`/`ate`, atalhos 7/30/90 dias, este mês, mês passado), comparando com o período
  anterior de mesmo tamanho. `GET /reservas/app/metricas?inicio&fim` (máx. 1 ano): números, de onde vieram (grupos +
  tabela com domínios, conversão por origem), cada cardápio (aberturas, visitas, pessoas, via QR, leituras do QR dele,
  detalhe com origem, seções e pratos), visitas por dia (QR × outras), funil, telas, hora, dia da semana, pratos,
  cliques, aparelho/sistema/idioma/app instalado, o Cardápio Vivo (`cardapio_sessoes`: mesa = QR da mesa; top 10
  catálogos e 12 mesas) e a conferência com reservas/pedidos `origem='SITE'` que entraram de verdade.
- **Links para divulgar**: `site_url/?loja=N&o=instagram|whatsapp|facebook|google|tiktok|email|link`, com Copiar.
- Relatório `app-metricas` (Imprimir). Retenção: 25 meses, no job diário do Cardápio Vivo (`cardapio_vivo.reter`).
- Cobertura: `smoke_app_metricas.py` (43) e `verificar-app-metricas.mjs` (17, na bateria).

## Varredura de uso no celular e "caminhos sem volta" (1.3.62, 07/12/2026)

🔑 Pedido do dono: *"deixar ele bem aderente ao mobile e de fácil utilização para qualquer usuário sem instrução de uso,
verificar vulnerabilidades e caminhos sem volta, bem aderente ao mercado."*
- Medido num quadro de 390 px (todas as telas): nenhuma transborda nem rola de lado; nenhum campo com letra < 16 px (o
  iPhone não dá zoom); só os botões de "como ver os pratos" tinham 34 px → 40 px.
- **Caminhos sem volta (o "voltar" do celular)**: `semVoltaPara("inicio")` antes de "Pronto!" (reserva), "Pedido
  enviado!", o Pix de pedido recém-enviado e o Pix do vale recém-pedido — antes o voltar levava ao formulário já enviado
  (dava para enviar de novo) ou ao carrinho vazio. O `popstate` fecha QUALQUER `dialog` aberto e fica na tela (antes só o
  prato; montar o item e o termo ficavam abertos sobre outra tela) e não abre tela cujo conteúdo acabou
  (`telaPodeAbrir`: recibos, carrinho vazio, cardápio/seção sem cardápio, Pix sem pedido/vale) — vai ao início.
- Máscara ao digitar: telefone "(47) 99910-5033" (tira o 55) e CEP "89010-001"; o servidor segue lendo só os dígitos.
- App de tela inicial: `mobile-web-app-capable`, `apple-mobile-web-app-*` (barra translúcida) e a capa desce o tamanho do
  entalhe (`env(safe-area-inset-top)`).
- ⚠️ Testes: o perfil `web/scripts/_chrome-perfil-site` guardou o 301 do servidor estático (`/portal` → `/portal/`) e
  com o 308 do Next deu laço; apagar o `Cache` do perfil resolve. Não testar o site com `python -m http.server` nesse perfil.

## Selos para qualquer cliente (08/12/2026, 1.3.65)
🔑 Pedido do dono: *"poder adicionar selos de fidelidade para qualquer usuário, não somente participantes"*. O serviço
`dar_selos` já aceitava qualquer `reserva_clientes`; faltava achar o cliente: `GET /fidelidade/clientes?busca=`
(fidelidade.configurar, 20 resultados, nome ou telefone) e o cartão "Dar selos a qualquer cliente" no painel da
fidelidade, que abre a mesma ficha. O primeiro selo faz dele participante.

## Catálogo de permissões: só loja ATIVA liga as chaves (09/12/2026, 1.3.74)
`reservas.ligado_em_alguma_loja` contava qualquer linha de `parametros` com `reservas_ligado`, inclusive de loja
DESATIVADA. As filiais do `smoke_lojas_da_consulta` ligam o Portal e só são desativadas no fim: com a loja 1
desligada, as chaves de Reserva seguiam no catálogo e o `verificar.mjs` ("desligar tira as chaves da vitrine")
falhava. Agora junta `unidades` e exige `u.ativo` — e uma loja que fechou também deixa de segurar as chaves.
O oráculo do `smoke_reservas_config` segue a mesma regra.

## Alterar a reserva (09/12/2026, 1.3.75)
🔑 **Pedido do dono:** *"permitir alterar a reserva. deixar o usuario ajustar a reserva. o cliente pode entrar em
contato pedindo ajuste de data, horario, pessoas..."*. O "remarcar" da agenda (dia, hora e pessoas) já existia; virou
**alterar** e ganhou nome, telefone, objetivo, observação do cliente e observação interna — o mesmo `PUT /reservas/{id}`.
- Só dia, hora ou pessoas realocam a mesa (regra antiga, com `ignorar`); o resto só grava (`_textos_alterados`).
- Texto: não mandar mantém; mandar `null`/vazio APAGA — o serviço olha `model_fields_set`. Nome em branco é 422.
- Quem já CHEGOU altera contato e observações (a interna se corrige com a mesa ocupada), não dia/hora/pessoas
  (409 "não sentou", como antes). ENCERRADA, CANCELADA e NAO_COMPARECEU: 409.
- ⚠️ **O lembrete da fila com a mesma chave** (`id:data:hora`): trocar telefone, nome ou só pessoas não mudava a chave
  e o lembrete sairia com o dado velho (para o número antigo — já acontecia ao mudar só as pessoas). `reserva_mudou`
  agora APAGA o da fila que diverge (telefone/nome/variáveis) e enfileira de novo; CANCELADA não serviria, o índice
  único (evento + chave) barraria o novo. A confirmação já enviada não se repete.
- Conector: `alterar_reserva` com os campos novos. Cobertura: `smoke_reservas_disponibilidade` (13c2),
  `smoke_whatsapp` (telefone novo no lembrete) e `web/scripts/verificar-alterar-reserva.mjs` (monta um salão de teste
  com uma mesa e o desativa no fim — a base local não tem mesa ativa).

## A agenda de outra loja, só para ver (09/12/2026, 1.3.76)
`/reservas/agenda` e `/reservas/calendario` aceitam `?lojas=<id>` (`_loja_da_agenda`: `_unidade` primeiro, pela trava
do Portal; rede = 422). Na tela, `EscolhaDeLojas comRede={false}`, `podeEditar` falso e sem "Exceção do dia" quando é
outra loja, com o aviso de trocar o seletor; a folha "Reservas do dia" imprime a da loja escolhida.

## Quanto tempo o cliente vai ficar (migração 210, 11/12/2026, 1.3.101)

🔑 Pedido do dono: *"gostaria de uma opção para que o cliente selecione. na configuração podemos cadastrar as
opções… tendo uma de padrão. Colocar para o cliente algo para ele selecionar, nada como uma obrigação"* (com o
protótipo "Visita 2h / Evento especial até 4h").

- `reserva_duracoes` (nome, descrição, `minutos` NULO = "pelo horário" → a faixa de permanência, padrão, ordem; índice
  único de uma padrão por loja). **As opções NÃO substituem as faixas**: sem opção nenhuma, nada muda; a opção sem
  minutos usa a faixa da hora.
- 🔑 **A reserva GUARDA o tempo resolvido** (`reservas.permanencia_min`) e o nome (`reservas.duracao`). `_presas`
  usa o tempo de CADA reserva (`permanencia_min or faixa`) e o da nova (`minutos`); mudar a configuração depois não
  mexe nas já marcadas.
- ⚠️ **Opções salvas PELO ID, não reescritas** (ao contrário das faixas): o site aberto antes de salvar manda o id
  que o cliente tocou; reescrever trocaria os ids e a reserva dele seria recusada (409 "essa opção não existe
  mais"). Apagar é seguro: nada aponta para a opção.
- Sem escolha vale a **padrão** (`resolver_duracao`). Remarcar sem `id_duracao` mantém o tempo gravado; com ele,
  realoca (`mexe_na_mesa`). A disponibilidade do remarcar (`ignorar`) usa o tempo gravado.
- Telas: Configurações (cartão "Quanto tempo o cliente vai ficar", `opcoes-de-tempo.tsx`), balcão em
  `EscolherHorario` (`#reserva-duracoes`, só com 2+ opções; nova reserva e alterar), site (`#bloco-duracao`,
  `montarDuracoes`, `&duracao=` em `/horarios`, `id_duracao` no POST). Agenda: "sai por volta de… (Evento especial)";
  folha do dia: o tempo FIXO entra na observação.
- ⚠️ O MCP (`criar_reserva`, `disponibilidade_de_reserva`) ainda não recebe a opção: sem ela, vale a padrão.
- Cobertura: `smoke_reserva_duracoes` (18, em processo, desfeito).
- 🔑 **Trocar o tempo de reserva já feita** (11/12/2026, 1.3.102, dono: *"permitir alterar o tempo de permanência nas
  reservas já realizadas"*): `PUT /reservas/{id}` aceita `id_duracao` (opção) OU `permanencia_min` (minutos
  digitados → `duracao = "Tempo ajustado"`). `mexe_no_tempo()` é separado de `mexe_na_mesa()`. Só o tempo:
  `_so_o_tempo` tenta a MESMA mesa (vale também para `CHEGOU`, o grupo que resolve ficar mais); esbarrando na
  próxima reserva da mesa, quem sentou leva 409 dizendo quem e a que horas, e quem não sentou realoca pela regra de
  sempre. Tela: bloco "Tempo de permanência" no Alterar (`agenda/trocar-tempo.tsx`, opções de
  `GET /reservas/duracoes` com `reservas.ver` + "Outro tempo"); a disponibilidade do balcão aceita `&minutos=`.
  `smoke_reserva_duracoes` seção 8 (23 no total).

## Preferência de salão no app (migração 211, 11/12/2026, 1.3.103)

🔑 Pedido do dono: *"no cadastro de salão, além do nome, tem uma observação no salão. no app de reserva, ter a opção
de preferência de salão, que lista o salão e sua observação. não sendo obrigatório. quando lotado em reservas, não
lista para seleção."*

- `saloes.observacao` (160, editada em Salão ▸ dados do salão, `#salao-observacao`) e `reservas.id_salao_preferido`
  (FK, ON DELETE SET NULL).
- 🔑 **Preferência é restrição**: com `id_salao`, a mesa sai SÓ daquele salão (`criar` filtra `_mesas_vivas`, que
  agora traz `id_salao`) — preferência que a casa ignorasse seria promessa vazia. Sem ela, tudo como antes.
- `disponibilidade(..., id_salao=)` devolve `saloes` (todos do dia, cada um com `horarios_livres`, calculado sobre
  TODAS as mesas antes do filtro) e, filtrando, os horários só do salão. ⚠️ O cálculo devolve o salão lotado com a
  lista vazia; quem o tira é `/publico/{loja}/horarios`, que também aplica o corte de antecedência do site.
- Site: `#bloco-salao` (`montarSaloes`, "Sem preferência" + os salões, só com 2+ livres); `&salao=` nos horários e
  `id_salao` no POST; o salão escolhido que lotou (outro dia, mais gente) volta para "sem preferência" sozinho.
- ⚠️ Remarcar (balcão) NÃO respeita a preferência: realoca em todos os salões — a casa decide. A agenda mostra
  "Preferiu: salão X" no detalhe.
- Cobertura: `smoke_reserva_duracoes` seção 9 (29 no total).
- 11/12/2026 (1.3.104): o rótulo no site e no balcão virou **"Tempo de permanência previsto"** (o dono achou "Quanto tempo vocês vão ficar" seco).

## 1.3.109 (14/12/2026) — prêmio no dia, nascimento corrigível
- 🔑 Dono: *"já disponibilizar o prêmio assim que conseguir completar os 10, não somente no próximo dia"*.
  `fidelidade.entregar` grava `vale_de = hoje`; migração 214 trouxe para a emissão os prêmios em aberto que
  esperavam o dia seguinte. Textos do site/portal (pt/en/de) e do painel trocados para "já vale hoje".
  ⚠️ O modelo **Marketing** `fidelidade_premio` na Meta ainda diz "Vale a partir da sua próxima visita" —
  mudar exige submeter modelo novo (editar o aprovado volta para análise); depende do dono.
- 🔑 Dono: *"permitir ajustar a data de nascimento do cliente"*. `PUT /reservas/clientes/{id}/nascimento`
  com `reservas.editar` (a data decide o parabéns do WhatsApp), régua `_nascimento_valido` do site,
  auditoria `reserva_cliente`/`corrigir_nascimento` com antes e depois. Na ficha: "corrigir" ao lado da data.

## Painel de pedidos sem a coluna Mesas (15/12/2026, 1.3.133)
🔑 Pedido do dono: *"tirar a coluna Mesas, pois este processo ainda não temos no sistema"*. Em `pedidos/painel` a
coluna só aparece se houver pedido de mesa em aberto (para nenhum pedido sumir do painel); sem ela, a grade é de 3.
Os chamados das mesas no topo continuam (só aparecem se houver chamado). Texto do cabeçalho sem "mesas".

## "Meus dados" pelo avatar do app (15/12/2026, 1.3.134, sem migração)
🔑 Pedido do dono: *"quando o cliente realizar o login via telefone, um avatar pequeno no topo, onde vai abrir um menu
para o cliente realizar alguns ajustes: completar o nome, ajustar data de nascimento, adicionar endereço"*.
- **App** (`site/index.html`, copiado para `web/public/portal`): `#avatar` (a inicial) ao lado do estado, só com
  `eu.identificado` (e fora da prévia); `montarAvatar()` roda em `lembrar()` e na abertura. Menu `#menu-perfil`:
  Meus dados, Meus endereços, "Não é você? Sair" (`esquecer`). ⚠️ O menu é `position: fixed` posto pelo JS: a
  `.capa` tem `overflow: hidden` e o cortaria. Tela `data-tela="perfil"` (F5 busca de novo; `telaPodeAbrir` só com
  `perfilAtual`). Endereço com formulário PRÓPRIO (`pf-*`: CEP, ou cidade da lista oficial + bairro + rua) — o do
  carrinho depende do estado do carrinho. Guardar/tirar zera `enderecosDoCliente` para o carrinho buscar de novo.
- **Servidor**: `POST /publico/{u}/cliente/perfil` (primeiro nome, `nome_completo`, `tem_nascimento`, endereços com
  número escondido) e `/cliente/perfil/salvar` (`PerfilDoSite`). Endereços pelas rotas de sempre (`/enderecos`).
- 🔑 **Regra por causa do "só o telefone" (24/09)**: nunca devolve o nome inteiro nem a data; o nome só pode ser
  COMPLETADO — o novo tem de começar pelo MESMO primeiro nome (senão 409 "fale com a casa"); a data entra e pode ser
  trocada (só dispara o parabéns do WhatsApp, não dá prêmio), régua `_nascimento_valido`. Toda troca vai para a
  auditoria sem usuário: `reserva_cliente` / `site_completar_nome` / `site_nascimento`, com antes e depois. Contam no
  limite de tentativas por origem (`marcar_tentativa`).
- Cobertura: `tests/smoke_perfil_site.py` (12; cria e apaga um cliente de teste). ⚠️ A tela não foi aberta no navegador.

## Cardápio abre em lista (1.3.152, 16/12/2026)

🔑 Pedido do dono: a LISTA é a visualização padrão do cardápio no app (`escolherVisao`, `data-ver="lista"`). A escolha da pessoa continua valendo na aba (sessionStorage `botane.visao`).

## Tempo e salão escolhidos pelo cliente à vista na agenda (melhoria #5, 1.3.155, 16/12/2026, sem migração)

🔑 Dono: *"Ao visualizar a reserva, mostrar o tempo selecionado e o salão selecionado pelo cliente."* Os dados já vinham
(`duracao`, `permanencia_min`, `salao_preferido` em `reservas_agenda.agenda`), mas o tempo ia em cinza no fim do
Horário e o salão só aparecia quando havia escolha. Agora o detalhe (`agenda/detalhe.tsx`) tem as linhas **Tempo**
("Evento especial · 2h · sai por volta de 17:30" / "pelo horário da casa") e **Salão** ("X (escolha do cliente)" /
"sem preferência"); a lista mostra o nome do tempo sob a coluna Sai e "pref.: X" sob a Mesa. `tempoLegivel` em
`lib/reservas.ts`.
- 1.3.156 (16/12, pedido do dono): na LISTA do dia, clicar na linha (ou no nome) abre o mesmo detalhe da Linha do
  tempo; clique nos botões de ação da linha não abre (`closest("button, a, input, select")`).

## Data de nascimento: o app completa, não troca (16/12/2026, 1.3.160, sem migração)

🔑 Varredura: como o telefone sozinho abre "Meus dados" (decisão de 24/09), quem soubesse o telefone de alguém
podia TROCAR a data de nascimento dele — e com a fidelidade de aniversário, ganhar o prêmio fora do dia.
`ajustar_pelo_site` agora só grava a data que falta; trocar a que já existe é 409 "fale com a casa". No app o campo
fica desabilitado com a dica nova (pt/en/de). Corrigir continua livre no sistema, pela casa.

- 🔑 **1.5.06 (17/12/2026, dono: "pode fazer no padrão do protótipo") — início e "Suas reservas" do app.**
  - **Início**: a capa verde SAI só no início (topo claro: idioma, avatar, logo pequena e o nome da casa em itálico
    verde). A imagem do topo (190) vira a **foto da casa** (`#foto-casa`, 16:10) abaixo do nome; a `cor_topo`
    continua valendo na faixa fina das OUTRAS telas. Saudação grande `#ola` ("Boa tarde, Camila. / Uma mesa te
    espera.", o nome só de quem está identificado; `#saudacao` segue existindo, escondido, e os testes o leem).
    O aberto/fechado vai em `#ola-linha`; a tarja `#estado` fica escondida só no início. Reservar = botão verde
    cheio de 56px. Cartão fidelidade no ocre do protótipo. ⚠️ `.corpo` do início tinha `margin-top:-46px` para
    encavalar na capa verde — com o topo claro, zero.
  - **Sua próxima reserva** (`#proxima-reserva`) logo abaixo do botão, com "Ver todas" — buscada ao abrir se a aba
    já está identificada e a casa aceita reserva online.
  - **Suas reservas virou TELA** (`data-tela="minhas"`, `#lista-minhas` mudou para lá) com Próximas/Anteriores.
    No passo 1 da reserva ficou só a entrada (`#suas-reservas`, um botão). Anteriores = só CHEGOU/ENCERRADA (as
    10 últimas): cancelada e "não veio" ficam de fora de propósito. "Reservar de novo, do mesmo jeito" repõe
    pessoas e salão. ⚠️ **"Alterar" do protótipo NÃO foi feito**: o app não tem alteração de reserva, só cancelar.
  - `/reserva/minhas` devolve `anteriores` e, em cada reserva, `objetivo`, `duracao`, `salao` e `id_salao` (o
    id do SALÃO é público — a rota de horários já o mostra). ⚠️ O id da RESERVA continua proibido: a 1.5.03 tinha
    posto `id` na resposta da reserva (para o "R-123" do comprovante) e o `smoke_reserva_site` pegou — tirado; o
    comprovante fica sem código.
