# Pedido na mesa e a comanda com o PDV — estudo (15/12/2026)

🔑 Pedido do dono: *"habilitar o pedido no catálogo: ao ler o QR da mesa, o cliente informa o telefone do cadastro e faz o
pedido; ao realizar, abre uma comanda para a mesa. Verificar como isto pode ser integrado diretamente com o PDV, para usar
a MESMA comanda pedindo na mesa ou pelo garçom — vou no balcão, peço algo e é criada uma comanda, depois passo a usar a
mesma, e vice-versa. Tudo deve seguir o mesmo fluxo de hoje no PDV: o pedido chegar na cozinha pelo PDV, depois a
cobrança, e verificar se foi aberta uma comanda e depois criada uma na mesa. O processo começa por integrar ida e volta a
comanda com o PDV. E montar um processo, pois produtos podem ser cadastrados no PDV e não estarem no Botane e/ou no
cardápio."*

Protótipo: canvas "Pedido na mesa e comanda com o PDV" (claude.ai/artifact/DHyKjtpgJvfuq2zMWnXxD6), fonte em
`.analise/comanda/canvas`.

---

## 1. O que já existe

**No Botane** (Cardápio Vivo, migração 115, out/2026):
- QR da mesa com token (`mesas.token`) → feed do cardápio → carrinho → `cardapio_pedido.enviar` grava um **pedido** com a
  mesa (`mesa_nome` congelado), idempotente pela chave. Chamado de garçom/conta (`cardapio_chamados`).
- O pedido cai no Painel de pedidos (coluna Mesas — escondida desde a 1.3.133 por não ser usada) e alguém **lança à mão
  no PDV** (`pedidos.lancado_no_pdv`, com o número do cupom opcional, que depois casa com a venda importada).
- A venda volta do PDV pelo importador de cupons (`cupom/get`, dia a dia). ⚠️ **O cupom NÃO diz mesa nem comanda**: só
  o canal (`tipovenda` "M" = SALAO). Hoje: 14 cupons SALAO na base local.
- Cadastro: o PDV é o dono (envio ao PDV desligado); `cardapio.sincronizar_cadastros` alinha antes de cada busca, e item
  novo do PDV nasce **rascunho** no Botane. O de-para é `codproduto` (o "código" do PDV).

**No PDV Legal** (central de ajuda, lida em 15/12/2026):
- Módulo **Mesas/Comandas**: o número é um só campo (mesa OU comanda, 1–6 dígitos; comanda física com código de barras
  COD39). Concluir (manda à cozinha/bar pela impressão de produção do produto), Transfere (itens para outra mesa/comanda),
  Conta (fecha temporariamente), Fech. Paga, Reabre; mesa aberta vive até 30 dias. Só aparecem produtos com
  "Venda mesa = Sim". Rateio de conta só no módulo Mesa.
- Impressão de produção por produto (Impressora Cozinha / Bar) — é o `nomeImpressora` que já usamos como setor.
- **Autoatendimento Mesa** (produto DELES): Tablet na Mesa, **QR Code na Mesa** e **Comanda QR**. O pedido do cliente
  entra na mesa/comanda do PDV, vai à cozinha (KDS/impressoras) e é cobrado no PDV (caixa, garçom ou Auto Pagamento).
  Exige o Gestor do Autoatendimento e um servidor local (Centralizador, Raspberry ou "Servidor Legal"). Produto precisa
  de classe, "Atendimento em Mesa/QR = SIM", descrição e imagem.
- **App do Garçom** (não lido em detalhe) e **Auto Pagamento** (cliente paga a comanda sozinho).
- Pedidos externos (iFood, Delivery Legal) chegam pelo **Gestor de Pedidos** (terminal marcado como Gestor, tela
  Delivery aberta), casando produto pelo **código** — imprimem a produção e viram venda ao concluir. Mas são DELIVERY,
  não comanda de mesa.

**Na API (Tablet Cloud, 173 rotas)** — o que poderia servir:

| Rota | O que a ajuda diz | Serve para |
|---|---|---|
| `POST integrador/savePedido` | "Salva um pedido" | mandar o pedido da mesa — ⚠️ é a porta do Gestor de Pedidos (delivery); NÃO se sabe se aceita mesa/comanda |
| `GET integrador/getstatus/{id}` | status de um pedido | saber se o PDV aceitou |
| `GET integrador/get` / `check` | "utilizado pelo PDV para listar os pedidos pendentes" | (lado do PDV) |
| `POST stone/saveMesa…/{CodPDV}/{Identificador}` + `GET stone/getPedido` | "envia solicitação de dados para uma mesa específica" / "recupera informações de um pedido para exibir no Mamba" | **LER a conta de uma mesa** (é como a maquininha Stone pede a conta ao PDV) |
| `POST stone/liberaMesa` / `stone/saveConta` | avisa que a mesa deve ser liberada / salva conta fechada | fechar pela maquininha |
| `cupom/get…` | as vendas fechadas | a volta depois da cobrança (já usamos) |

🔴 **Nenhuma rota documentada escreve ITENS numa mesa/comanda aberta.** E as mesas/comandas vivem no servidor LOCAL do PDV
(Centralizador): a nuvem só enxerga o que alguém pede por ela (o caminho Stone) ou o que já virou cupom.
⚠️ Os MODELOS de campo de cada rota só aparecem na página de ajuda com token (`/Help/Api/POST-integrador-savePedido`).
A credencial local se perdeu (ver memória da bateria simultânea); com a do ar não se mexe sem o dono. Baixar essas páginas
é o **primeiro passo** (só leitura): `.analise/comanda/baixar_ajuda.py`.

---

## 2. Os caminhos

**A — Usar o Autoatendimento Mesa do próprio PDV Legal (QR na mesa/Comanda QR + App do Garçom).**
Faz tudo que foi pedido de um jeito nativo: a comanda é UMA só (balcão, garçom e mesa), a cozinha recebe pela impressão de
sempre, a cobrança é a de sempre, Transfere/Rateio/Auto Pagamento já existem. O Botane continua recebendo as vendas pelos
cupons. Custos: licença/módulo, o servidor local, cadastro de imagem/descrição no PDV, e o cliente **não** se identifica
pelo telefone do Botane (fidelidade/aniversário ficam de fora) nem vê o Cardápio Vivo.

**B — O Botane é a porta do cliente e ESCREVE no PDV pela API.**
QR → telefone (o mesmo cadastro) → Cardápio Vivo → pedido → `integrador/savePedido` → o PDV imprime na produção e
lança na comanda da mesa. Depende de uma resposta que só a Tablet Cloud dá: **o `savePedido` aceita o número da
mesa/comanda e cai DENTRO dela (e não como delivery no Gestor)?** Se sim, é o melhor dos dois mundos. Se não, o pedido
chegaria como "delivery" e alguém teria de transferir — o mesmo trabalho manual de hoje.
A volta em tempo real (o cliente ver "Minha conta" com o que o garçom lançou) dependeria do caminho Stone
(`saveMesa`/`getPedido`), feito para a maquininha — também a confirmar.

**C — Híbrido (recomendado como plano).**
A cozinha, a comanda e a cobrança ficam SEMPRE no PDV (é o que a casa já opera, e o fiscal — NFC-e — só sai de lá). O
Botane faz: a porta do cliente (telefone, cardápio, fidelidade), manda o pedido para a comanda pelo caminho que a Tablet
Cloud confirmar (B), e faz o **controle**: casa pedido ↔ comanda ↔ cupom e aponta o que ficou para trás. Enquanto a
resposta não vem, o pedido da mesa entra no painel como hoje, com **número da comanda** e uma tela de "lançar no PDV" de
um toque — fase 1 que já dá controle sem depender deles.

### A comanda única (balcão ↔ mesa ↔ garçom)
- 🔑 **Quem numera é o PDV.** Mesa e comanda são o mesmo campo lá. Proposta: **comanda física com QR** (Comanda QR) ou o
  QR da mesa levando o número da mesa; o pedido do app diz "Mesa 7" e o PDV lança na 7. Balcão que abre comanda usa o
  número da comanda física; se a pessoa senta, o garçom faz **Transfere** (o PDV já tem) — ou o QR da comanda continua
  valendo na mesa, porque a comanda vai com a pessoa.
- No Botane, a "comanda" é o agrupamento: pedidos da mesa + o que o PDV disser que está nela + o cupom no fim.

### Os controles pedidos ("verificar se foi aberta uma comanda e depois criada uma na mesa")
1. Pedido do app **não chegou ao PDV** em X minutos (status do integrador, ou sem "lançado") → alerta no painel.
2. **Duas comandas para a mesma mesa/pessoa** no mesmo período (balcão + mesa) → sugerir Transfere.
3. **Comanda aberta há mais de N horas** / passou o fechamento da casa.
4. **Pedido do app sem cupom** depois de fechado o dia (lançado e nunca cobrado) → divergência, como a Conferência com o
   PDV já faz para vendas.
5. **Cupom SALAO com itens que vieram do app** casado pelo pedido (cupom informado, ou janela de horário + itens).
6. Cancelamento: item cancelado no PDV depois do pedido do app → aparece no pedido (já lemos `iscancelado` por item).

### Produtos: o PDV, o Botane e o cardápio
O cadastro é manual nos dois lados; o pedido na mesa só pode oferecer o que o PDV consegue lançar. Regras propostas:
- **O código do PDV é a chave.** Item do cardápio sem `codproduto` vinculado **não aparece** para pedir na mesa (aparece
  só como vitrine). Fila "Cardápio sem código no PDV".
- **Produto novo no PDV** → já nasce rascunho no Botane pela sincronização; entra na fila "No PDV, fora do cardápio"
  para alguém decidir se vai ao cardápio da mesa.
- **Venda mesa = Não no PDV** ou produto inativo lá → some do pedido na mesa (sincronização diária + na hora do envio).
- **Preço**: o do PDV manda na cobrança; o cardápio mostra o da loja. Divergência vira fila "Preço diferente".
- Uma tela única "Vínculo de produtos" com as três filas e ação em um toque.

---

## 3. Perguntas para a Tablet Cloud (antes de construir a integração)
1. O `POST integrador/savePedido` aceita **número de mesa/comanda** e lança **dentro** da comanda aberta (Módulo
   Mesas/Comandas), imprimindo a produção? Ou só entra como pedido de delivery no Gestor de Pedidos?
2. Precisa de terminal Gestor ligado / licença do Delivery Legal para o integrador?
3. Há rota para **ler** a comanda aberta (itens e total) fora do caminho Stone? O `stone/saveMesa` + `getPedido` pode ser
   usado por um integrador sem maquininha Stone?
4. O cupom (`cupom/get`) pode trazer o **número da mesa/comanda**? (Hoje não vem.)
5. O Autoatendimento Mesa deles aceita **identificação do cliente** (telefone) ou integração de cliente? Custo do módulo.
6. Os modelos de campo das rotas acima (as páginas `/Help/Api/...`).

## 4. Fases
1. **Sem depender do PDV** (pode começar já): QR da mesa → telefone → pedido (o que existe) + número de mesa/comanda no
   pedido + painel "Comandas" (a mesa e o que foi pedido, situação: novo/lançado/cobrado) + lançar no PDV de um toque +
   tela de vínculo de produtos + conferência pedido × cupom no fim do dia.
2. **Ida** (depois da resposta 1): o envio automático ao PDV pelo integrador; o painel passa a mostrar "no PDV".
3. **Volta** (depois da resposta 3): "Minha conta" no celular com o que o garçom/balcão lançou, e pedir a conta.
4. Pagamento pelo app (Pix) e fechamento — só se o PDV aceitar a baixa de fora; senão fica no PDV/Auto Pagamento.
