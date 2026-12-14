# Financeiro

> Contas a pagar (e, no menu, as contas a receber, cuja memória continua em `vendas.md`).
> Leia antes de mexer neste módulo. Estudo em `docs/financeiro-estudo.md`.

## O que já existe

- 🔑 **Contas a pagar, etapa 1** (1.3.23, migração 163, 24/11/2026, pedido do dono: *"vamos criar
  um novo módulo financeiro… um contas a pagar… neste primeiro momento suprir a organização de
  pagamentos e agendamentos de funcionários freelancer, mas a ideia é englobar tudo"*).
  Tela `financeiro/pagar/` (page + `janelas.tsx`), `routers/contas_pagar.py`,
  `services/contas_pagar.py`, tabelas `contas_pagar` e `financeiro_categorias`, relatórios
  `contas-pagar` e `pagamentos-pessoa`.
  - **Grupo Financeiro no menu** (seção Gestão, depois do CMV): Contas a receber saiu de Vendas
    sem mudar de endereço (`/receber`).
  - 🔑 **Situações**: A_PAGAR → AGENDADO → PAGO, e CANCELADO. Estornar a baixa volta a AGENDADO
    se havia `agendado_para`, senão a A_PAGAR. Transição errada = 409 com a frase.
  - 🔑 **Baixa automática**: AGENDADO com `baixa_automatica` e data chegada vira PAGO **na data
    agendada**, `baixado_automaticamente = true`, `pago_por` nulo. Roda no laço
    (`contas_pagar.laco`, meia hora, em `main.py`) E antes de cada leitura da tela/resumo
    (`baixar_e_registrar`), com auditoria. ⚠️ Não confere o banco: o resumo mostra "baixadas
    sozinhas hoje", e o estorno de uma automática desliga a baixa automática dela (quem estornou
    sabe que o banco não pagou).
  - **A pessoa é do cadastro de Pessoas** (`fontePessoas`, todas, não só fornecedores). O cadastro
    ganhou **chave Pix** (`fornecedores.chave_pix`); o **CPF mora no `cnpj`** (só dígitos) e a tela
    usa `mascaraDocumento` (até 11 dígitos é CPF).
  - **Equipe do dia** (`POST /contas-pagar/equipe`): uma conta por pessoa, mesmo `lote`, tudo ou
    nada; o valor e a função vêm do último lançamento da pessoa (`/pessoa/{id}/ultimo`).
  - **Pagar**: várias de uma vez (cada uma pelo seu valor); valor diferente só com UMA conta.
    "Pagar todas" de uma pessoa no modo agrupado usa um comprovante só.
  - 🔑 **Comprovante** (foto ou PDF) em `arquivos` (banco), por `POST /contas-pagar/comprovante`
    (várias contas, troca o anterior, apaga o velho se ninguém mais aponta) e SÓ sai por
    `GET /contas-pagar/{id}/comprovante` autenticada. A tela abre num iframe (foto ou PDF).
    🔴 **(02/12/2026) A coluna `comprovante` guarda só o NOME** (sem `/arquivos/`, sem `url` no nome):
    a varredura de arquivos órfãos não a via e listava todo comprovante em uso para apagar (26 de 26
    na cópia local). Agora entra em `arquivos_orfaos._SO_O_NOME`. E a rota pública `/arquivos`
    entregava o arquivo a quem tivesse o nome: o prefixo `comprovante-` está em `arquivos.PRIVADOS`.
  - **Permissões**: `financeiro.pagar_ver`, `financeiro.pagar_lancar` (lançar, corrigir, agendar,
    cancelar, categorias), `financeiro.pagar_baixar` (pagar, comprovante, estornar) — Administrador
    e Gerente. A Cozinha não vê.
  - ⚠️ **Campo de valor livre usa `textoParaNumero`, NUNCA `moedaParaNumero`**: esta trata o
    texto como máscara de centavos, e "120" virava R$ 1,20 (a bateria pegou na equipe do dia; o
    mesmo erro estava no contado do caixa da 1.3.21 e foi corrigido junto).
  - ⚠️ No modo "agrupar por pessoa" o nome fica no cabeçalho do grupo, não na linha.
  - ⚠️ A janela do comprovante não fecha com Escape quando o foco está dentro do iframe (a tecla
    vai para o documento dele); o botão fechar funciona.
  - Não entra no CMV nem no estoque.
  - Cobertura: `smoke_contas_pagar.py` (37) e `verificar-contas-pagar.mjs` (13).

- 🔑 **Painel, etapa 2** (1.3.24, 25/11/2026, sem migração). Tela `financeiro/painel/` (primeiro
  item do grupo, mesmas três chaves), `GET /contas-pagar/painel?de&ate` (sem período = o mês
  corrente; período invertido ou maior que um ano = 422) e `contas_pagar.painel`, que o relatório
  `painel-financeiro` também usa (um só cálculo para a tela e o papel).
  - 🔑 **Dois recortes**: "pela frente" NÃO depende do período (resumo, os próximos 14 dias dia a
    dia, as baixas automáticas dos últimos 7 dias para conferir no banco); "o período" separa
    **pago (pela data do pagamento) × em aberto (pelo vencimento)** — a mesma regra da tela de
    contas — por categoria, pessoa e forma. Cancelada não entra em nada.
  - Os números e os dias levam para Contas a pagar já filtrada (aba e `de`/`ate` na URL).
  - ⚠️ O relatório põe as categorias no quadro e pessoa, forma, próximos dias e baixadas sozinhas
    nos anexos — que o `/exportar/{rel}/dados` não traz; o teste chama `_painel_financeiro` direto.
  - Cobertura: `smoke_contas_pagar.py` (50) e `verificar-contas-pagar.mjs` (18).

- 🔑 **Contas fixas e parcelas, etapa 3** (1.3.27, migração 167, 25/11/2026, pedido do dono: *"pode
  seguir com a etapa 3 do financeiro"*). `services/contas_fixas.py`, tabela `contas_fixas`,
  colunas `contas_pagar.id_conta_fixa`, `parcela`, `parcelas`; janela `financeiro/pagar/fixas.tsx`
  (botão "Contas fixas", para quem vê; editar e encerrar só com `pagar_lancar`); relatório
  `contas-fixas`.
  - 🔑 **Conta fixa = molde do mês** (pessoa, categoria, o que é, valor, dia do vencimento, primeiro
    e último mês, antecedência). A conta de cada mês nasce em `contas_pagar` quando
    `vencimento - antecedência <= hoje`, com competência no dia 1º do mês e a descrição
    "Aluguel — nov/2026". Dia 31 em mês curto vence no último dia (`somar_meses`).
  - 🔑 **Idempotência do banco** (regra 8): índice único `(id_conta_fixa, competencia)` e
    `ON CONFLICT DO NOTHING`. A geração roda dentro de `baixar_e_registrar` (o laço de meia hora E
    toda leitura da tela), ANTES da baixa automática, com auditoria `gerar_conta_fixa`.
  - ⚠️ **Nunca volta para trás do último mês gerado**: começa no mês seguinte a ele (ou no início,
    se for depois). Cancelar a conta de um mês não a faz nascer de novo (o mês segue ocupado).
    Início no passado gera os meses atrasados de uma vez (foi o que a pessoa pediu).
  - ⚠️ **Mudar a conta fixa vale para os meses que ainda não nasceram**; a gerada se corrige nela.
    Encerrar para de gerar; com "cancelar as em aberto", cancela as geradas que vencem de hoje em
    diante (as atrasadas ficam: são dívida). Reativar volta a gerar **a partir deste mês** (o
    início vai para o mês corrente): os meses encerrados não nascem atrasados.
  - **Débito automático** (`agendar`, exige `forma`): nasce AGENDADA para o vencimento com baixa
    automática — então uma conta fixa de débito com início no passado nasce e é baixada na mesma
    passada. **Valor variável** (luz, água): a observação avisa "valor previsto: corrija quando a
    fatura chegar".
  - 🔑 **Parcelar**: `POST /contas-pagar` com `parcelas` 2–60; `valor` é o TOTAL, rateado em
    centavos com a sobra nas primeiras (`contas_pagar.ratear`, espelhado em `lib/contas-pagar.ts`
    para a prévia da janela); o `vencimento` é o da 1ª e as outras um mês depois cada; mesma
    competência; lote `PC…`. Corrigir mexe numa parcela só. A linha e o relatório mostram
    "parcela 2/3" e "conta fixa".
  - ⚠️ O teste simula datas futuras com `contas_fixas.gerar(hoje=..., so_ids=[...])`: sem
    `so_ids`, uma data de 2031 geraria anos de contas para as contas fixas DE VERDADE da base.
    O roteiro do navegador encerra a conta fixa de teste no fim, senão ela gera todo mês.
  - Cobertura: `smoke_contas_fixas.py` (47) e `verificar-contas-pagar.mjs` seção 8 (25 no total).

- 🔑 **Fluxo de caixa, etapa 4** (1.3.28, 25/11/2026, sem migração, pedido do dono: *"pode seguir
  com a etapa 4 do financeiro"*). `services/fluxo_caixa.py`, `GET /contas-pagar/fluxo?de&ate&previsao&saldo_inicial`
  (mesmas três chaves; sem período = dia 1º do mês até hoje + 30; invertido ou > 400 dias = 422),
  tela `financeiro/fluxo/` (no menu entre Painel e Contas a receber), relatório `fluxo-caixa`.
  🔑 **Nada é gravado**: tudo é calculado do que as outras telas registram.
  - **Entra**: vendas pelas finalizadoras (160), dinheiro LÍQUIDO do troco; a venda sem forma
    entra pelo total como "não informado" (e o aviso diz quantas); lote de cobrança RECEBIDO na
    data da baixa. **Sai**: pago (data do pagamento, valor pago); em aberto pela data agendada ou
    pelo vencimento; a conta fixa que ainda NÃO nasceu, no vencimento do mês (o cálculo roda
    depois de `baixar_e_registrar`, então o mês nascido não conta duas vezes); taxa de cartão
    estimada pela taxa da loja (161).
  - ⚠️ **Fica de fora**: venda com pessoa (é contas a receber: entra quando o lote é recebido —
    contar as duas dobraria), consumo interno, cancelada, pagamento em VALE (o dinheiro entrou
    quando o vale foi vendido), lote em PERMUTA ou FOLHA. Lote em cobrança e consumo sem lote não
    têm data: aparecem só como "a receber sem data".
  - ⚠️ **O atrasado vai para HOJE** (é o primeiro dia em que ainda pode sair); período que não
    inclui hoje não o mostra. ⚠️ **O cartão conta no dia da venda**, não no depósito (a casa não
    registra o prazo de cada maquininha — possível etapa futura).
  - 🔑 **Previsão de vendas** (liga e desliga, padrão ligada): média do mesmo dia da semana nas 4
    semanas antes de hoje, só nos dias depois de hoje; a taxa dela é a taxa média real da loja.
  - **Saldo inicial**: o do banco não está no sistema; a pessoa digita (fica na URL). Sem ele o
    acumulado parte de zero, e o "menor saldo" diz isso. O relatório sempre parte de zero.
  - Cobertura: `smoke_fluxo_caixa.py` (42, por DIFERENÇA numa janela de 2032 — a base pode ter
    contas fixas de verdade projetando lá; zera as taxas da loja durante o teste e devolve) e
    `verificar-contas-pagar.mjs` seção 9 (34 no total).

## Sem pessoa cadastrada: só o nome (migração 179, 03/12/2026) e o conector

🔑 Pedido do dono: *"hoje está obrigatório informar a pessoa, mas tem pagamentos que não temos a
pessoa cadastrada e nem precisamos; podemos disponibilizar somente o nome quando a pessoa não for
informada"* — e lançar pelo conector do Claude.
- `contas_pagar.pessoa_nome` e `contas_fixas.pessoa_nome` (varchar 120); `id_pessoa` virou nulo.
  CHECK `ck_*_quem`: uma das duas. Com as duas no corpo, vale a pessoa (o modelo `_Quem` descarta o
  nome). A conta fixa passa o nome para cada conta que gera.
- Leitura: `LEFT JOIN fornecedores` e `coalesce(f.nome_fantasia, f.nome, c.pessoa_nome) AS pessoa`
  em toda consulta (lista, busca, painel por pessoa, baixadas sozinhas, relatório "Pagamentos por
  pessoa"). ⚠️ Sem cadastro, o mesmo nome escrito junta numa linha (painel, relatório e o agrupar da
  aba Pagos, que usa a chave `n<nome>`).
- Tela: "Não tem cadastro? Escrever só o nome" sob o campo Pessoa (`#conta-sem-cadastro`,
  `#fixa-sem-cadastro`). A equipe do dia continua exigindo o cadastro (é freelancer com Pix).
- Conector: `contas_a_pagar` (status em LISTA — o `_query` passou a mandar parâmetro repetido),
  `resumo_contas_a_pagar`, `categorias_financeiras`, `lancar_conta_a_pagar`,
  `corrigir_conta_a_pagar`, `agendar_contas_a_pagar`, `cancelar_contas_a_pagar`. ⚠️ Pagar,
  estornar e comprovante ficam na tela (conferir o banco; arquivo).
- Cobertura: `smoke_contas_pagar.py` (seção 1b), `smoke_contas_fixas.py` (4b),
  `smoke_conector_claude.py` e `verificar-liberacao.mjs` seção 2.

## Etapas seguintes

As quatro do estudo estão feitas. Ideias que ficaram: prazo de depósito do cartão por forma no
fluxo; integrar com o financeiro do Omie, se a casa usar.

- 🔑 **Anexos das contas a pagar e a receber** (1.3.93, migração 205, 11/12/2026, pedido do dono: *"CONTAS A PAGAR
  e receber, PERMITIR UPLOAD DE ARQUIVOS desde sua criação. Pois ao fazer um lançamento as vezes é necessario anexar
  algum comprovante, depois algum recibo e assim por diante."*).
  - Tabela `financeiro_anexos` (origem PAGAR = `contas_pagar.id`, RECEBER = `consumo_lotes.id`), vários por
    lançamento (até 30). Arquivo em `arquivos` (banco), nome `anexo-financeiro-…` — PRIVADO (`arquivos.PRIVADOS`) e
    na varredura de órfãos (`_SO_O_NOME`, só o nome). Foto reduzida no navegador (`reduzirFoto`; servidor aceita até
    8 MB) ou PDF (10 MB, confere `%PDF-`). Guarda o nome original e quem anexou.
  - Rotas `/financeiro-anexos/{pagar|receber}/{id}` (GET lista, POST multipart `arquivo` + `descricao`),
    `GET /financeiro-anexos/arquivo/{id}` (com login), `DELETE /financeiro-anexos/{id}` (apaga linha e arquivo).
    Chave pela origem, conferida dentro (a rota declara a união): pagar ver = `pagar_ver|lancar|baixar`, mexer =
    `pagar_lancar|baixar`; receber ver = `consumo.periodos|cmv.relatorios`, mexer = `consumo.periodos`.
  - Telas: "Nova conta a pagar" tem o campo Arquivos (parcelada: vão em TODAS as parcelas); cada linha tem
    "Arquivos (N)" (janela com abrir/anexar mais/excluir, e o atalho para o comprovante do pagamento, que continua na
    coluna `comprovante` da 163). Contas a receber: ao gerar o lote de UMA pessoa (documentos a dedo), na baixa do
    lote ("Comprovante ou outros arquivos") e o botão "Arquivos (N)" no lote. Gerar vários lotes de uma vez não pede
    arquivo (seria o mesmo arquivo em cada pessoa).
  - Listas trazem `anexos` (contagem): `contas_pagar._COLUNAS` e `receber._LOTE`.
  - Cobertura: `smoke_financeiro_anexos.py`.

- 🔑 **Forma e chave Pix já no lançamento** (1.3.105, migração 212, 13/12/2026, pedido do dono: *"No contas a pagar
  e receber, adicionar a Forma de pagamento, e qual for pix, habilita um campo para informar a chave, caso a pessoa
  tenha, preencha deixando alterar."*).
  - **Pagar**: `contas_pagar.forma` (já existia, gravada no agendar/pagar) agora vem do lançamento/correção;
    `contas_pagar.chave_pix` é a chave DESTA conta. Leitura: `coalesce(c.chave_pix, f.chave_pix) AS chave_pix`
    (nula = a do cadastro; as contas antigas seguem assim). O cadastro da pessoa NÃO muda.
  - O modelo descarta a chave fora do Pix. ⚠️ **Corrigir sem `forma` no corpo mantém forma e chave**
    (`coalesce`): o conector (`corrigir_conta_a_pagar`) manda a conta sem forma e apagaria a do agendamento.
    Consequência: pela tela não dá para voltar a "Não informada" depois de escolher uma forma.
  - `GET /contas-pagar/pessoa/{id}/ultimo` traz `chave_pix` do cadastro (mesmo sem lançamento anterior) — é o
    que preenche o campo ao escolher a pessoa. Agendar abre com a forma da conta (antes, sempre Pix).
  - **Receber**: `consumo_lotes.forma_prevista` e `chave_pix`. ⚠️ **Coluna própria, não `forma_pagamento`**:
    esta é a da BAIXA — o estorno a apaga e o fluxo de caixa filtra PERMUTA/FOLHA por ela. Com várias pessoas,
    a chave digitada não vale: cada lote copia a do cadastro da sua pessoa (no INSERT). `em_aberto` traz
    `chave_pix` por pessoa; a baixa já abre com a forma prevista; o documento do lote em cobrança mostra
    "Forma de pagamento" e "Chave Pix" no quadro de cima. Componente `app/(app)/receber/forma-prevista.tsx`.
  - Conector: `lancar_conta_a_pagar`/`corrigir_conta_a_pagar` ganharam `forma` e `chave_pix`.
  - Cobertura: `smoke_contas_pagar.py` seção 1c (71 no total) e `smoke_receber.py` seção 10b (79).

## Contas a receber GERAL (migração 217, 1.3.114, 14/12/2026)

Etapa 2 do estudo de pedidos (`docs/pedidos-os-estudo.md`, decisão 1 do dono: "caminho B", um título por parcela).
Tela `financeiro/receber/` (page + `janelas.tsx`), `routers/contas_receber.py` (`/contas-receber`),
`services/contas_receber.py`, tabela `contas_receber`, relatório `contas-receber`. Chaves `financeiro.receber_ver` e
`financeiro.receber_baixar` (dadas a quem tinha `pagar_ver`/`pagar_baixar`).

- 🔑 **Origem PEDIDO ou MANUAL.** O do pedido nasce na CONFIRMAÇÃO (`gerar_do_pedido`; o da casa nasce confirmado):
  SINAL (vence hoje, `pagar_antes`) + SALDO (dia da entrega); TOTAL (no pedido = `pagar_antes`; na entrega); FATURADO
  (no vencimento, `trava_entrega = false`). Site: Pix pelo app = pago antes; outras formas = na entrega. MESA não gera.
  Idempotência do BANCO: `ux_contas_receber_parcela` (uma parcela viva por pedido).
- ⚠️ **Sem carga retroativa**: pedido confirmado antes da 217 não tem título, e entregá-lo não pede pagamento.
- Situações ABERTO → RECEBIDO (estorno volta), CANCELADO. Título de pedido NÃO se cancela aqui (409): sai com o pedido
  (`cancelar_do_pedido`; o RECEBIDO fica — a resposta do cancelar traz `recebido_fica`). Corrigir o de pedido só
  muda vencimento, forma prevista e observação.
- 🔑 Cada recebimento/estorno escreve no HISTÓRICO do pedido e recalcula `pedidos.pago_em`/`pago_como` (pago = nada
  em aberto e algo recebido): o "pago" de antes continua valendo para quem lê o pedido.
- 🔑 **No fluxo de caixa desde 1.3.117** (14/12/2026, pedido do dono: *"pode seguir com os títulos no fluxo de
  caixa"*, sem migração). `fluxo_caixa.fluxo`: o título ABERTO entra como previsão em `greatest(vencimento, hoje)`
  (campos `titulos`, `n_titulos`, `titulos_atrasado` no dia; `totais.titulos`; `titulos_atrasados`). ⚠️ O de
  PEDIDO só enquanto `pedidos.lancado_pdv_em IS NULL` — lançado, a venda do PDV já conta. ⚠️ Título de pedido
  RECEBIDO não entra (o dinheiro vem pela venda do PDV); o MANUAL recebido entra em `receber` na data do
  recebimento. Sobreposição aceita: a previsão de vendas (média das 4 semanas) inclui pedidos já lançados no PDV
  no passado. Tela: "a receber" na linha do dia com link para o contas a receber, aviso dos vencidos; relatório
  `fluxo-caixa` com a coluna "Títulos a receber". Cobertura: `smoke_fluxo_caixa.py` seção 7 (56 no total).
- FK `id_pedido` com ON DELETE CASCADE: pedido não se apaga no uso; só a limpeza das suítes apaga.
- O antigo "Contas a receber" (`/receber`, consumo da equipe) virou **"Consumo da equipe"** no menu e no título.
- Suítes: `smoke_contas_receber.py` (34) e `verificar-pedido-pagamento.mjs` (11).
