# Vales (Portal de Clientes) — memória

🔑 **De onde veio (01/12/2026):** a cliente fez no Claude uma página "Cartão-presente Botané" (uma
vitrine: valores, Pix estático e comprovante pelo WhatsApp; sem código, saldo nem registro). O dono
pediu para trazer isso para o Botané **por partes pequenas**, começando pelo cadastro.

## Parte 1: o cadastro (migração 170, 01/12/2026)

🔑 **Pedido do dono:** *"Em Portal de Clientes, vamos criar o Menu Vales. Dentro dele, Cadastro: o
usuário vai cadastrar o nome, o período de vigência, colocar a imagem de fundo que será impressa;
sobre a imagem, configurar variáveis que vão aparecer conforme seleção (Valor, Código, Validade,
Nome e Quem irá receber — informações adicionadas depois)."*

- 🔑 **`vale_modelos` é o MODELO, não o vale.** Não tem código, saldo nem dinheiro. O vale emitido
  será outra tabela.
- **Vigência** = o período em que o modelo pode ser **emitido**. A variável VALIDADE é a validade de
  cada vale, definida na emissão. **NOME** = "Quem presenteia". O dono respondeu "ok" aos dois.
- 🔑 **Posição, largura e letra em % da imagem** (a letra, da ALTURA). Em pixel ou milímetro, trocar
  a arte por uma maior tiraria tudo do lugar.
- 🔑 **A tela e o PDF fazem a mesma conta** (`arte-do-vale.tsx` e `services/vales.pdf`): altura de
  linha 1,3, linha de base em 0,99 da letra, Times/Arial na tela e Times/Helvetica no PDF (as larguras
  de letra são as mesmas) e texto maior que a caixa encolhe. ⚠️ Mudar um lado pede mudar o outro. A
  emissão vai usar a MESMA função: a prova só serve se for igual ao impresso.
- ⚠️ **A marcação da caixa é `outline`, não borda:** borda empurra o texto, e a tela deixaria de
  bater com o papel.
- **Prova** (`GET /vales/modelos/{id}/prova.pdf`): dados de exemplo e o carimbo "PROVA — SEM VALOR".
  ⚠️ A loja sai do MODELO, conferida com o que a pessoa enxerga: o `api.abrir` da web não manda
  `X-Unidade`.
- ⚠️ **A imagem fica em `/arquivos`, que é pública: só o FUNDO vai para lá.** O vale pronto, com
  código, nunca. Até 8 MB (`arquivos.ler_enviada` ganhou `limite`; o padrão segue 2 MB) e 40 milhões
  de pixels: arquivo pequeno pode abrir enorme na memória. A coluna se chama `imagem_url` porque
  `arquivos_orfaos` acha o arquivo em uso pelo `url` no nome.
- ⚠️ **Foto de celular tem marca de rotação (EXIF):** o navegador gira e o PDF não. `medir` e `pdf`
  giram também; sem isso, as proporções ficam trocadas.
- Permissões `vales.ver` e `vales.editar` (Administrador e Gerente); quem edita também vê.
- `vale_modelos` está em `PRESERVADAS` do `limpar_dados.py`; `vales` (171), em `OPERACAO`.
- Cobertura: `api/tests/smoke_vales_cadastro.py` (só pela API, sem abrir o banco) e
  `web/scripts/verificar-vales.mjs`.

## Parte 2: a emissão (migração 171, 01/12/2026)

🔑 **Escolhas do dono:** valor **só da lista** do modelo; validade em **meses, por modelo** (padrão 6);
emitem Administrador, Gerente e **Salão**; o vale só vale **depois do pagamento confirmado**.

- `vales`: AGUARDANDO → ATIVO (confirmado) ou CANCELADO (só antes do pagamento). 🔑 O BANCO garante:
  `ck_vale_ativo` exige código, validade e pagamento no ATIVO, e proíbe código nos outros.
- 🔑 **`valor` e `valor_pago` são dois números:** o vale de R$ 100 vendido por R$ 90. Pago maior, não.
- **A validade conta da CONFIRMAÇÃO** (escolha nossa, dita ao dono): antes dela o vale não servia. Os
  meses são copiados do modelo no pedido; mudar o modelo não muda o vale.
- ⚠️ **O código vale dinheiro:** `secrets`, 12 letras sem as que se confundem, índice único. Não vai
  para a lista (só os 4 últimos), nem para a auditoria, nem para `/arquivos`. Sai no PDF, com
  `no-store`, e cada impressão fica na auditoria.
- ⚠️ **Só se emite de modelo com imagem e o Código na arte:** senão o cliente paga por um papel que
  o caixa não consegue conferir. A reimpressão usa a arte ATUAL do modelo.
- Toque duplo: `chave` por janela (igual = o mesmo vale; com outros dados = 409). Confirmar trava a
  linha: quatro juntas dão um código.
- `vales.confirmar` é separada de `vales.emitir`. O Salão nasce com as duas; a casa tira a de
  confirmar se quiser que uma pessoa emita e outra confira o dinheiro.
- Modelo com vale emitido não se apaga (409, e RESTRICT no banco): só se inativa.
- ⚠️ **Nada vai para vendas, caixa ou financeiro, e não há saldo nem baixa.** Cancelar vale pago
  (reembolso) também não existe. Falta o relatório da emissão.
- Cobertura: `smoke_vales_emissao.py` (40) e `web/scripts/verificar-vales-emissao.mjs` (26), os dois
  verdes em 02/12/2026 sobre a cópia `botane_vales` com dado; a 171 rodou duas vezes sem erro.
  ⚠️ Vale emitido não se apaga pelo sistema: a limpeza das duas é por SQL e casa com a marca da rodada.
- ⚠️ No roteiro, o CampoMoeda não se limpa selecionando tudo (o cursor fica preso no fim): apaga-se
  com Backspace, um algarismo por vez. E `/vales/emissoes` devolve a lista pura, com o total em `X-Total`.

## O balcão: PDV, código à mão e cartões em branco (migração 173, 02/12/2026)

🔑 **Pedido do dono:** no balcão, o vale é vendido no PDV como o produto VALE-PRESENTE; depois de
pago, o caixa emite no Botané. O caixa imprime vários cartões do modelo **sem valor, sem data, só
com os espaços**, e depois escreve à mão o valor e o código de cada vale emitido. Também pode
imprimir **com o valor, sem o código**.

- Forma de pagamento **PDV**, com o **número do cupom** opcional (`vales.cupom`). O banco garante
  cupom só com PDV (`ck_vale_cupom`); fora do PDV a API descarta. A busca da lista acha pelo cupom.
  ⚠️ O cupom não é único: um cupom pode ter vários vales.
- **Ver código** (`POST /vales/emissoes/{id}/codigo`, chave À PARTE `vales.ver_codigo`, que nasce com
  Administrador, Gerente e Salão e se tira em Permissões; só de vale pago, `no-store`):
  sem ele o caixa não teria como copiar o código no cartão. Cada consulta vai para a auditoria
  (`ver_codigo`), sem o código. ⚠️ É a única saída do código fora do PDF.
- **Imprimir cartões** (`GET /vales/emissoes/modelos/{id}/cartoes.pdf`, `vales.emitir`): de 1 a 100,
  em branco ou com um valor DA LISTA; um por folha (no tamanho do cadastro) ou vários na A4
  (`por_folha_a4` escolhe em pé ou deitada, a que couber mais; contorno cinza para cortar) e, se
  quiser, uma linha fina onde cada informação será escrita. Exige o modelo pronto (com o Código
  na arte, para haver o espaço dele). Auditoria `imprimir_cartoes` no modelo.
- 🔑 O vale, a prova e os cartões passam pela mesma `_cartao` (`services/vales.py`).
- **Quem presenteia é opcional** (dono, 02/12/2026; `presenteia` perdeu o NOT NULL na 173). Na lista,
  "Sem nome de quem presenteia". ⚠️ A limpeza do roteiro de navegador é pelo modelo da rodada, não pelo nome.
- 🔑 **A validade sai como "Usar até: dd/mm/aaaa"** (dono, 02/12/2026; `ROTULO_VALIDADE`). No cartão em
  branco, "Usar até:" sai impresso e a linha vem depois dele, para escrever só a data.
- 🔑 **Venda pelo WhatsApp** (dono, 02/12/2026): a conversa é no **celular da loja (99207-9897, WhatsApp
  Business no aparelho, fora da API)**; alguém negocia, recebe, emite no Botané e o sistema só entrega o
  PDF. O dono escolheu o celular da loja, e não o número de Avisos (2510-0971, que pediria modelo
  aprovado na Meta e chegaria de outro número). Também quis **emitir agora e enviar depois**.
  - `vales.telefone` (opcional, só números, regra `telefone_valido` das reservas), `enviado_em` e
    `enviado_por`. "Enviar pelo WhatsApp" em todo vale pago (`vales.emitir`); a busca acha pelo telefone.
  - No celular: `navigator.share` com o PDF (`api.arquivo`). ⚠️ O PDF é buscado AO ABRIR a janela: no
    iPhone, o compartilhar só abre chamado direto do toque. Cancelar o compartilhar não conta como enviado.
  - No computador: salva o PDF e abre o `wa.me` (antes de qualquer espera, senão vira popup barrado);
    depois a pessoa marca "Já enviei". ⚠️ "Enviado" = a pessoa compartilhou; o sistema não vê a entrega.
  - ⚠️ O PDF tem o código: nunca vai para link público, só para o compartilhar.
- No cadastro, a posição também em número ("Da esquerda" e "Do topo", em %), além de arrastar.
  Tamanho da letra e largura do espaço já existiam.
- Cobertura: seção 7 da `smoke_vales_emissao.py` (60 no total), `verificar-vales-emissao.mjs` (35) e
  `verificar-vales.mjs` (20). ⚠️ No roteiro, campo de número não se seleciona com clique triplo: Ctrl+A.

## A venda pelo site (migração 173, 02/12/2026)

🔑 **Pedido do dono:** *"disponibilizar a venda via app de catálogos, onde o usuário pode criar o seu
vale disponível, realizar o pagamento via chave Pix que seja configurada, enviar o comprovante à loja
e esta confirmar o pagamento e enviar o vale para o cliente."*

- **Vales ▸ Venda pelo site** (`vale_site_config`, por loja, chave À PARTE `vales.site`, só o
  Administrador): liga/desliga, tipo e chave Pix, nome de quem recebe (até 25) e cidade (até 15; são os
  limites do BR Code: maior, o banco recusa), recado ao cliente. Cada troca vai para a auditoria COM a
  chave (`vale_site`/`configurar`): trocar a chave decide para onde vai o dinheiro.
- No cadastro, **"Vender pelo site"** por modelo (`vale_modelos.no_site`). Só aparece o modelo pronto
  para emitir (a mesma regra do balcão). O site só mostra o atalho com tudo junto (`vales_no_site` em `/casa`).
- 🔑 **O vale do site é o MESMO vale** (`origem = 'SITE'`, `comprador`, `telefone`, `criado_por` nulo;
  `ck_vale_autor`). AGUARDANDO até a loja confirmar, como o do balcão; a confirmação e o envio pelo
  WhatsApp são os de sempre. Na Emissão: etiqueta "pelo site", filtro de origem, "ver o comprovante",
  referência do Pix, e os que têm comprovante sem confirmação vêm primeiro. Alerta `vales.comprovante`.
- **Pix estático com valor** (`services/pix.py`): copia e cola + QR (`fidelidade_qr.png`), com o valor e o
  `txid` `VALE{id}`, que aparece no extrato. CRC conferido com o exemplo do manual do Banco Central.
  ⚠️ O sistema NÃO vê o pagamento: quem confere é a loja (o aviso da confirmação já dizia que o
  comprovante pode ser falso).
- 🔑 **O site nunca recebe o código.** O cliente acompanha pelo `token` (situação, Pix, comprovante,
  validade, "enviado"); o vale pronto chega pela loja. Um token vazado não gasta o vale.
- ⚠️ **O comprovante tem dado pessoal** (nome, banco, parte do CPF): nome `vale-comprovante-…`, e a rota
  pública `/arquivos` recusa esse prefixo (`arquivos.PRIVADOS`). A loja abre por
  `/vales/emissoes/{id}/comprovante` (com login, `no-store`). Coluna `comprovante_url` (com `url` no nome,
  para a limpeza de órfãos não o apagar). Trocar o comprovante apaga o anterior; depois de confirmado, não troca.
- Abuso: só cliente CADASTRADO compra (a identificação do site, pelo telefone); `marcar_tentativa` na
  compra, em "Meus vales" e no comprovante; no máximo **3 vales esperando pagamento por telefone**
  (com trava, para dois pedidos juntos não passarem). Toque duplo pela `chave`, como o carrinho.
- ⚠️ **Em casa, o site fala com a API irmã da porta** (3100→9200, 3101→9201): é o que deixa o ambiente
  dos vales testar o site sem tocar no principal. Fora de casa o endereço é fixo.
- Cobertura: seção 10 da `smoke_vales_emissao.py` (116 no total) e `web/scripts/verificar-vales-site.mjs`
  (28; com `FOTOS=<pasta>` guarda as telas). ⚠️ No roteiro, a aba de fundo não desenha quadro e o clique do
  puppeteer trava: `bringToFront()` antes de usar a outra aba.

## O uso no caixa: saldo, baixa e estorno (migração 173, 02/12/2026)

🔑 **Pedido do dono:** *"O cliente chega no caixa e apresenta o código; o caixa verifica se é válido e se
ainda tem saldo, pois pode haver baixas parciais. No PDV informa a forma de pagamento VALE; depois informa
no Botané a baixa do saldo, total ou parcial, e em mais de um cupom. Ao realizar a baixa, solicitar o número
do cupom. Uma tela para informar o código, que apresenta o saldo, permite baixas e lista o histórico."*

- **Vales ▸ Usar vale** (`/vales/uso`): digita o código (formata XXXX-XXXX-XXXX enquanto digita; aceita
  minúscula e espaço), vê saldo, validade, para quem, loja que vendeu, se pode usar e o histórico.
- 🔑 **`vale_baixas` é append-only**: saldo = valor − baixas + estornos (`vales_uso.SALDO_SQL`, também na
  Emissão e no site do cliente). Corrigir é ESTORNAR (linha nova com motivo, `id_estornada` único); a baixa
  fica no histórico, riscada.
- Baixa: valor ≤ saldo, **cupom obrigatório**, trava o vale (`FOR UPDATE`: duas juntas não passam do saldo),
  toque duplo pela `chave`. Recusa: aguardando pagamento, cancelado, **vencido** e sem saldo.
- 🔑 **Vale em qualquer loja da casa** (o código é único); a baixa guarda a loja onde foi usado. Confirmado
  pelo dono (02/12/2026): *"pode valer em qualquer loja"*.
- 🔑 **Vencido não aceita baixa** (dono: *"vencido não aceita mesmo"*), **mas quem tem `vales.prorrogar`
  (Administrador e Gerente) ajusta o vencimento** (*"caso tenha permissão, pode haver ajuste na data"*):
  "ajustar vencimento" na tela Usar vale, nova data (de hoje a 5 anos) e motivo obrigatório. Serve para
  prorrogar e para reativar vencido. `vale_validades` guarda cada ajuste (antes, nova, motivo, quem, loja);
  auditoria `ajustar_validade`. A reimpressão e o site do cliente já mostram a data nova.
- **Conferência com o PDV**: cada baixa mostra quanto o cupom (`vendas.documento`, mesma loja) recebeu em
  VALE (`venda_pagamentos.grupo = 'VALE'`, o "VALE PRESENTE" do PDV), ou "ainda não importado".
  ⚠️ Supõe que o número que o caixa digita é o `documento` da venda importada: conferir com um cupom real.
- Permissões: `vales.baixar` (Administrador, Gerente, Salão) e `vales.estornar` (Administrador, Gerente).
  Auditoria `baixar` e `estornar_baixa` (sem o código). ⚠️ O código vai no corpo (POST), nunca na URL.
- Cobertura: seções 11 e 12 da `smoke_vales_emissao.py` (155 no total) e `web/scripts/verificar-vales-uso.mjs` (22).

## O relatório dos vales emitidos e usados (migração 173, 02/12/2026)

🔑 **Pedido do dono:** *"cria o relatório dos vales emitidos e usados"*. Chave `vales` no catálogo de
relatórios (`exportacao_catalogo._vales`, área Portal de Clientes), permissão própria `vales.relatorio`
(Administrador e Gerente). Botão "Relatório" na Emissão (leva a situação filtrada) e no Usar vale.
- Dois quadros num arquivo (PDF e planilha): os **emitidos na loja no período** (pela data do pedido: valor,
  pago, forma, cupom da venda, de/para, usar até, usado, saldo, código só com o fim) e os **usados no período**
  (baixas e estornos FEITOS nesta loja, com a loja que vendeu, quem e o motivo do estorno).
- Resumo: emitidos, pagos, valor dos vales pagos, recebido, esperando pagamento, usado no período e o
  **saldo com os clientes** (a vencer e vencido, hoje), que é o que a casa deve em consumo.
- ⚠️ Filtro novo de exportação precisa entrar em `routers/exportacoes._Filtros` (senão some calado):
  `situacao_vale` entrou lá.
- Cobertura: seção 13 da `smoke_vales_emissao.py` (163 no total) e o botão no `verificar-vales-uso.mjs` (23).

## Desconto no modelo e os vales antigos (migração 177, 02/12/2026)

🔑 **Pedido do dono:** *"por ter a opção com desconto, exemplo, vale-presente de 100 reais, mas pague 90,00, ou
percentual. Opção para cadastrar os códigos já gerados anteriormente."* (A 177 era da botane-32, que a cedeu.)

- **Desconto** (`vale_modelos.desconto_tipo` PERCENTUAL|VALOR + `desconto`, `ck_vale_modelo_desconto`): vale para
  TODOS os valores do modelo. Escolha nossa: promoção com prazo é um modelo próprio, com a vigência dele.
  `vales.preco(m, valor)` arredonda no centavo (33,33% de 50 = 33,34); a tela (`precoComDesconto`) faz a mesma
  conta. ⚠️ Em reais, o desconto precisa ser MENOR que o menor valor da lista (422): senão algum vale sairia de graça.
- 🔑 **`vales.preco` é copiado do modelo NO PEDIDO** (como a validade em meses): mudar o desconto depois não muda
  o combinado. Nulo = sem desconto. A confirmação sem valor pago usa o preço; o Pix do site cobra o preço
  (`vales_site._cobrar`); o site mostra "pague R$ 90" no botão e "Você paga" no recibo. A emissão mostra
  "paga R$ 90" no valor e a confirmação já vem com R$ 90. O valor pago digitado continua mandando.
- **Vale antigo** (`origem = 'ANTIGO'`, `forma_pagamento = 'ANTERIOR'`, `vendido_em`; `ck_vale_antigo` amarra os
  três): Emissão ▸ "Cadastrar vale antigo", chave À PARTE `vales.antigos` (Administrador e Gerente: é crédito com o
  cliente sem dinheiro entrando agora). Nasce ATIVO com o código de lá, o modelo (qualquer um da loja, até
  encerrado), valor, pago (vazio = o valor), data da venda, "usar até" (sugerido: venda + meses do modelo) e o
  **já usado**, que vira uma baixa com o cupom `ANTES DO SISTEMA` (o valor fica o verdadeiro e o saldo fecha).
  "Gravar e cadastrar outro" mantém modelo e datas, para passar uma lista. Vencimento passado é aceito (é o do
  papel); quem tem `vales.prorrogar` ajusta. A observação vai em `vales.motivo`.
- 🔑 **O código antigo pode ter outro formato** (4 a 20 letras e números): `vales_uso.normalizar` guarda os de 12
  como XXXX-XXXX-XXXX e os outros só com letras e números em maiúscula (traço, ponto e espaço não contam), na hora
  de cadastrar E de procurar. A tela Usar vale aceita até 20 e consulta a partir de 4. ⚠️ Código antigo curto é
  mais fácil de adivinhar: é o que o cliente tem, não há o que fazer além da auditoria.
- **Relatório:** o antigo conta nos emitidos pelo `vendido_em` (origem "antes do sistema"), e a baixa `ANTES DO
  SISTEMA` não entra como uso do período (aconteceu antes de o vale existir aqui).
- Cobertura: `smoke_vales_desconto_antigos.py` (29) e `web/scripts/verificar-vales-desconto-antigos.mjs` (10);
  as suítes antigas dos vales seguem verdes (163, 36, 20, 44, 23, 28).

## O que falta decidir (antes das próximas partes)

- ⚠️ **O PDV não diz qual vale foi usado**, só a forma e o valor: a baixa é pelo código, no Botané,
  e o total do dia se confere com o PDV.
- ⚠️ **A receita pode contar em dobro** (a venda do vale e depois o consumo): existe o produto
  VALE-PRESENTE no PDV. Falta saber como a casa registra hoje e o que o contador orienta.
- Quantos vales já foram vendidos, onde estão anotados, e as regras de vencimento e reembolso.

## A cor de cada informação, à vista (03/12/2026, sem migração)

🔑 Pedido do dono: *"as variáveis disponíveis para colocar no cadastro dos vales poderem ter as cores
configuráveis também"*. ⚠️ A cor JÁ existia por informação desde a 170 (`CampoNaArte.cor`, `#RRGGBB`,
usada na tela e no PDF), mas só como o quadradinho nativo dentro do "ajustar" — o dono não achou.
- Na lista "O que aparece na arte", cada informação marcada tem a amostra de cor na própria linha
  (`[data-cor=CAMPO]`), sem abrir o ajuste.
- No ajuste, `seletor-de-cor.tsx`: o seletor maior, o código (`#campo-cor-codigo`, aceita sem o `#`; só
  aplica com 6 dígitos válidos, e volta ao gravado se sair do campo pela metade) e as cores rápidas
  (grafite padrão, preto, branco, verde, dourado, vinho; `[data-cor-rapida]`).
- "Usar esta cor em todas" (`#cor-em-todas`), com mais de uma informação marcada.
- Nada mudou na API nem no PDF. Cobertura: `verificar-vales.mjs` seção 4b (26 no total).

## Máscara do código, data de emissão, textos livres, comprovante e Meus vales (migração 183, 03/12/2026)

🔑 Pedidos do dono (03/12/2026), quatro de uma vez:
- **Comprovante depois de aprovado** (*"manter a visualização do comprovante no vale comprado"*): na Emissão, o
  vale pago pelo site mostra "Comprovante do Pix enviado pelo cliente em … · ver o comprovante"
  (`[data-comprovante-pago]`); a rota `GET /vales/emissoes/{id}/comprovante` já servia qualquer situação.
- **Tamanho e máscara do código** (183): `vale_modelos.codigo_mascara` (padrão `XXXX-XXXX-XXXX`; X = letra ou
  número do ALFABETO sem 0/O/1/I/L, 9 = número 2–9, o resto sai como está — letras fixas, traço, ponto, barra,
  espaço). De 6 a 20 posições sorteadas (CHECK + modelo, que passa a máscara para maiúscula). Tela: `#vale-mascara`
  com exemplo ao vivo (`#vale-mascara-exemplo`). Vale para os PRÓXIMOS vales.
  - 🔑 `vales.codigo_chave` (coluna GERADA: só letras e números, em maiúscula) com índice único: a busca do caixa
    (`vales_uso.por_codigo`) e o "já existe" do vale antigo passaram a ser pela chave — digita com ou sem traço, em
    minúscula, qualquer máscara. `normalizar` não formata mais (devolve a chave, 4 a 20).
- **Data de emissão e textos livres** (*"disponibilizar a variável data de emissão — a data em que aprova o vale
  pelo pagamento. Na data de vencimento retirar o Usar até e disponibilizar variável de texto livre, N destas"*):
  - `EMISSAO` = `confirmado_em` no dia da casa; `VALIDADE` sai só com a data (o `ROTULO_VALIDADE` saiu, também do
    cartão em branco).
  - `TEXTO1…TEXTO9` com `texto` (até 120): iguais em todo vale, na prova e no cartão em branco. O modelo recusa
    texto vazio. Tela: "+ texto livre" (`#mais-texto-livre`), linha `[data-texto-livre]` com cor, ajustar e tirar;
    no ajuste, `#campo-texto`. Até 15 informações por arte.
  - ⚠️ Modelos que já tinham a VALIDADE contando com o "Usar até:" passam a imprimir só a data: quem quiser a
    frase põe um texto livre ao lado.
- **Meus vales no site** (*"mais visíveis, o código, destacar o saldo, e não precisa a referência VALE1"*): atalho
  próprio no início (`#ir-meus-vales`), saldo em destaque (`.saldo-vale`) na lista e no recibo, "Usar até" no
  pago; a referência `VALE…` só no Pix (é por ela que a casa acha o pagamento no extrato).
  - ⚠️ **05/12/2026, dono:** o atalho do início SAIU. "Meus vales" fica só dentro do vale-presente, no TOPO da tela
    (`#vale-ir-meus`, logo abaixo do título), não mais no fim. `verificar-vales-site` confere as duas coisas.
  - 🔴 **DECISÃO DO DONO: o código INTEIRO do vale pago aparece no site** (Meus vales e o recibo, `.codigo-vale`),
    perguntado com o risco à vista: o site identifica só pelo telefone digitado, então quem souber o telefone do
    cliente vê o código e pode gastar o saldo. Aguardando pagamento, nada de código (ele nem existe).
- Cobertura: `smoke_vales_emissao.py` seção 8 (169), `smoke_vales_cadastro.py` (36), `verificar-vales.mjs` 5b (31).

## A chave Pix é do cadastro da loja (189, 05/12/2026)

🔑 Pedido do dono: *"coloca o campo pix no cadastro da loja, aí vale em todos os locais que vão ser utilizados o pix"*.
- `unidades.pix_tipo_chave/pix_chave/pix_recebedor/pix_cidade` (Administração ▸ Lojas, cartão "Chave Pix"); a 189 copiou a
  chave de `vale_site_config` e tirou a trava `ck_vale_site_pix`. As colunas antigas ficam, sem uso.
- `pix.da_loja` / `pix.completa` / `pix.conferir_da_loja` (normaliza e confere 25/15 no PUT da loja).
- `vales_site.config` junta liga/recado + chave da loja (`chave_pix` nula se incompleta); o PUT `/vales/site` grava só
  `ligado` e `instrucoes` e recusa ligar sem a chave completa da loja. A tela Venda pelo site só MOSTRA a chave (link à loja).
- Pedidos pelo app: `pedidos.chave_pix_da_loja` lê a mesma; o aviso da aba Pedidos leva a `/lojas/{id}`.
- Cobertura: `smoke_vales_emissao` (172), `smoke_cesta_e_pix` (32), `verificar-vales-site.mjs` (34).

## Aviso à equipe e cobrança do pagamento (08/12/2026, 1.3.64, sem migração)

🔑 **Pedido do dono:** *"criar este aviso ao fazer o pedido de vale no app. E outro, não automático, que vai
aparecer na emissão do vale, quando está aguardando pagamento: temos uma emissão de vale pendente de pagamento,
caso já tenha realizado, nos envie o comprovante pelo número … da loja."*

- **Aviso à equipe:** novo tipo `vale_pedido` ("Vale pedido pelo site") nas Notificações da loja, na hora em que o
  cliente pede no app. Modelo `botane_loja_vale_pedido` (precisa ser criado e aprovado na Meta). Ver `administrativo.md`.
- **Cobrar o pagamento** (botão nos vales AGUARDANDO, chave `vales.emitir`): NÃO é automático e não passa pela
  API da Meta — como o envio do vale, abre a conversa no WhatsApp do celular da loja (`wa.me`). O texto vem do
  servidor (`GET /vales/emissoes/{id}/cobranca`): primeiro nome de quem comprou (ou presenteia), o valor A PAGAR
  (com o desconto do modelo), o nome da casa e o WhatsApp da LOJA (com o da empresa de segundo degrau, o mesmo do
  "Fale com a gente"); sem nenhum, pede o comprovante "por aqui". A pessoa pode editar antes de abrir.
  `POST …/cobranca` só registra na auditoria (`cobrar_pagamento`): o sistema não vê o envio. Vale pago: 409.
- Tela: `vales/emissao/cobrar-pagamento.tsx`. Cobertura: `smoke_vales_emissao` (176), `smoke_notificacoes_loja`
  (23), `verificar-vales-emissao.mjs` (47, seção 2b).

## Relatório: os cadastrados à mão aparecem no período do CADASTRO (08/12/2026, 1.3.64)
🔑 Pedido do dono: *"o relatório de vales não está listando os cadastrados à mão, antes do sistema. Considerar."*
O antigo contava só no dia da VENDA (meses antes): não aparecia no relatório do mês em que foi cadastrado. Agora entra
também pelo `criado_em` no período; nesse caso fica listado ("antes do sistema"), mas FORA de "Vales emitidos",
"Pagos", "Valor dos vales pagos" e "Recebido" — o dinheiro entrou antes do sistema. Linha própria no resumo:
"Cadastrados à mão no período (vendidos antes do sistema, fora do recebido)". Se a venda cai no período, conta como antes.
Cobertura: `smoke_vales_desconto_antigos` (31).

## Cartão físico ou online (migração 199, 08/12/2026, 1.3.65)
🔑 Pedido do dono: *"adicionar a opção na emissão do vale se o cliente quer o cartão físico ou online. Colocar esta
opção no app de reserva também"*. Coluna `vales.cartao` (FISICO | ONLINE; NULL = vale de antes da pergunta ou
cadastrado à mão). Na emissão do balcão a escolha é obrigatória (o botão Emitir trava sem ela); no app também
("Escolha se quer o cartão online ou físico."). A API aceita sem (opcional), para não quebrar quem chama sem o campo.
A lista mostra a etiqueta "cartão físico"/"cartão online". ⚠️ Promovida sem bateria, por ordem do dono.

## Cartão: filtro, capa e relatório (09/12/2026, 1.3.67, sem migração)
🔑 Pedido do dono: *"faz o filtro e a coluna no relatório. Mas na própria tela, na listagem de todos os vales, poderia
ter na capa a forma de envio"*.
- **Filtro** "Cartão" na Emissão (`#filtro-cartao`): Todos / Físico / Online / Não informado. API:
  `GET /vales/emissoes?cartao=FISICO|ONLINE|NENHUM` (NENHUM = `cartao IS NULL`, vale de antes da 199 ou à mão).
- **Capa:** a etiqueta pequena saiu; cada vale tem logo abaixo do valor a linha `[data-forma-envio]`: "Cartão físico ·
  a casa imprime e entrega", "Cartão online · vai pelo WhatsApp" ou "Forma de envio não informada".
- **Relatório de vales:** coluna "Cartão" (físico / online / vazio) depois da Origem.
- 🔴 **A 1.3.65 tinha quebrado duas suítes do navegador** (promovida sem bateria): `verificar-vales-emissao` e
  `verificar-vales-desconto-antigos` esperavam o Emitir ligar sem a escolha do cartão. Corrigidas aqui.
- Cobertura: `smoke_vales_emissao` (182, seção 14), `verificar-vales-emissao.mjs` (51),
  `verificar-vales-desconto-antigos.mjs` (10), `smoke_vales_desconto_antigos` (31).

## 🔴 O cartão NUNCA chegou ao site no ar — e a página velha (09/12/2026, 1.3.68, sem migração)
Caso real: o vale 8 (08/12 20:26) chegou sem a escolha do cartão, e a compradora sem nenhum acesso no histórico.
- **Causa do cartão:** a 1.3.65 mudou só `site/index.html`. O que vai ao ar é a CÓPIA `web/public/portal/index.html`, que
  ficou na versão de 07/12 — o app dos clientes nunca teve a escolha. O `verificar-vales-site` abre `/portal` (a cópia),
  mas não conferia o cartão, e a API aceitava sem. Corrigido: cópia atualizada e a suíte **`smoke_site_copia.py`**
  (sem API nem banco) trava a bateria quando as duas divergem.
- **A API recusa** pedido de vale pelo site sem `cartao`: 409 "Há uma versão nova do site. Atualize a página para
  continuar." (página velha aberta no celular não grava vale sem a escolha).
- **Página velha se recarrega:** o site guarda a versão do `/saude` ao abrir e confere de novo quando o cliente VOLTA
  para a aba (ou o navegador a devolve da memória), no máximo uma vez por minuto; mudou, recarrega. Nunca no meio do uso.
- ⚠️ **O histórico vazio da compradora NÃO tem causa provada.** A cópia no ar (07/12) já ligava o navegador ao cadastro
  a cada 8 s. Hipóteses: aba aberta desde antes de 07/12 (1.3.57), navegador interno do Instagram ou bloqueador.
- ⚠️ `/portal/index.html` direto responde 304 para sempre (Last-Modified fixo em 1980 no contêiner); `/` responde 200.
  Não é usado em link nenhum; não corrigido.
- Cobertura: `smoke_vales_emissao` (183), `smoke_site_copia` (1), `verificar-vales-site.mjs` (35).

## PDF do vale lento (1.3.73, 09/12/2026)
🔑 Reclamação do dono: "a emissão do vale está muito lenta para gerar o PDF". Causa: `services/vales._fundo` passava ao
ReportLab uma imagem PIL, que vira um fluxo Flate do BITMAP CRU. Arte de 1280 px = 1,2 s e 2,4 MB; arte de gráfica
(3508 px) = 6,6 s e 13 MB, de CPU no servidor e de download no celular.
- Agora a arte vai como **JPEG (qualidade 92), no máximo a 300 dpi na largura impressa** (`largura_mm`): 0,2 s / 0,3 MB
  e 0,8 s / 0,45 MB. Vale, prova e cartões em branco passam todos por `_fundo`.
- Cache em memória da arte pronta por (sha1 do conteúdo, largura_mm), teto 16: o 2º vale do mesmo modelo sai em ~0,1 s.
  ⚠️ Um `ImageReader` NOVO por PDF (ele guarda posição de leitura); cacheia-se os bytes, não o leitor.
- ⚠️ Não voltar para `ImageReader(imagem_PIL)` em PDF com foto/arte grande: é o que deixava lento.

## Cupom opcional na baixa (1.3.109, 14/12/2026)
- 🔑 Dono: *"no usar o vale, o número do cupom tornar opcional"*. `ValeBaixar.cupom` nulo; migração 214
  refez `ck_vale_baixa_tipo` sem exigir cupom na BAIXA (o ESTORNO segue exigindo motivo). Tela: rótulo
  "(opcional)", botão liga só com o valor, estorno mostra "sem cupom".
