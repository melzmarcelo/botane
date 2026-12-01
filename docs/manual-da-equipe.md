# Botané — manual da equipe

O que cada pessoa faz no sistema, no dia a dia. Uma página por rotina, sem
jargão. Se algo aqui não bater com a tela, a tela está certa e este texto está
velho — avise.

*Atualizado na versão 1.1.111 (20/10/2026). O manual completo, com o porquê de
cada regra, fica no próprio sistema: **Ajuda**, no menu.*

---

## Antes de tudo: por que registrar

O sistema existe para responder **quanto custou o que a casa vendeu**. Ele faz
essa conta de dois jeitos e compara:

- **pelo estoque** — o que entrou de compra, menos o que sobrou na prateleira;
- **pela receita** — o que cada prato vendido deveria ter consumido.

A diferença entre os dois números tem nome: **variância**. Ela é o que aparece
quando alguém serve porção maior que a ficha, quando um produto estraga sem
ninguém apontar, ou quando falta mercadoria. Nenhum dos dois números existe
sozinho — os dois dependem do registro de quem está no salão e na cozinha.

Registrar não é burocracia: é o que transforma "acho que a margem caiu" em
"o queijo subiu 18% e é isso".

---

## Primeiro acesso

1. Abra o endereço do sistema no navegador.
2. Entre com o e-mail e a senha que o administrador passou.
3. O sistema pede para **trocar a senha** — a que veio não é sua, é provisória.
4. Esqueceu a senha depois? Na tela de entrada, **"Esqueci minha senha"**. Chega
   um link no seu e-mail que vale 30 minutos e uma vez só.

**No celular:** abra o sistema no navegador e escolha "Instalar" (Android) ou
Compartilhar → "Adicionar à Tela de Início" (iPhone). Ele passa a abrir em tela
cheia, com ícone próprio, e o ícone tem atalho direto para o inventário.

---

## A tela simples da equipe

Quem está num papel com **"Usar a tela simples"** (Administração → Papéis) abre o sistema direto
nas tarefas: botões grandes, só com o que a pessoa faz.

### Produzir

1. Toque na receita. O que está na agenda vem primeiro.
2. Diga quantas **receitas** fez.
3. Confira a conta em letra grande (*"2 receitas = 130 UN"*) e toque em **Produzir**.

### Transferir

1. Escolha **para onde vai**.
2. Junte os produtos e diga quanto vai de cada um. Se um deles estiver em mais de um lugar, o
   sistema pergunta **de onde sai**.
3. Toque em **Conferir** e depois em **Transferir**. Para outra loja, só entra lá quando alguém
   receber.

### Receber de outra loja

1. Toque na remessa.
2. Chegou tudo? **Chegou tudo**. Se não, **Faltou algo**: diga quanto chegou de cada produto e por
   que faltou.

### Pedir compra

1. Toque no que você ou a equipe costuma pedir, no que está abaixo do mínimo, ou procure. Não
   achou? **Não achei: escrever o nome**.
2. Diga quanto e **para quando**, e envie tudo de uma vez.
3. Em **Meus pedidos** você vê se foi aprovado, comprado ou recusado.

### Contar

1. Um produto por vez: digite e toque em **Próximo**. Acabou? **Não tem**. Vai contar depois?
   **Pular**. A lista do que falta vem separada por local.
2. Sem internet, continue contando: a tela mostra *Esperando internet* e envia sozinha depois.
3. No fim, **Terminei**. Quem fecha é o gestor.

### Registrar perda

1. Procure o produto e diga **de onde saiu** e quanto.
2. Escolha o motivo, conte **o que aconteceu** e toque em **Registrar perda**.

### Receber nota

1. Tire a foto, se quiser, e escreva o número e o fornecedor. Toque em **Registrar a nota**.
2. Se ela já foi registrada, o sistema pergunta se é outra entrega. Isto só avisa que a nota
   chegou: quem lança no estoque é o responsável pelas notas.

### Errou, ou a internet caiu

**O sistema pediu para conferir a quantidade?** Ela está muito acima do costume. Olhe a vírgula e a
unidade; se estiver certa, marque a caixa.

**Errou?** Em **O que eu fiz hoje**, toque em **Desfazer**. Vale por 15 minutos, para produção,
transferência e perda. A produção e a transferência só voltam se nada foi usado, e a produção, se
as etiquetas não foram impressas. Depois disso, fale com o gestor.

**A internet caiu no envio?** Toque de novo no mesmo botão, **sem mudar nada**: se já tiver sido
gravado, não duplica.

---

## Conferente / estoque

### Quando a mercadoria chega

Menu **Compras → Notas de entrada**. Três caminhos, escolha o que couber:

| Situação | O que fazer |
|---|---|
| O fornecedor mandou o XML por e-mail | **Importar XML** — pode selecionar vários de uma vez |
| Compra no mercado, açougue, feira (só cupom) | **Digitar nota** |
| A nota já está no Omie | **Sincronizar com o Omie** (traz as novas e relê as abertas) |

Depois de a nota entrar, **confira os itens**. Item que o sistema não reconheceu
aparece na fila de pendências: escolha o produto certo e marque **vincular**.
Da próxima vez que aquele fornecedor mandar o mesmo item, ele entra sozinho.

Item que não se controla em estoque (guardanapo avulso, serviço) → **"não
controla estoque"**.

Só depois de tudo conferido, **Lançar no estoque**. Enquanto houver item sem
produto, o botão fica desligado de propósito: nota lançada errada estraga o
custo de dois produtos ao mesmo tempo.

> **Por que o custo não é o valor da nota.** Uma caixa de 12 a R$ 60 com R$ 6 de
> frete custa R$ 5,50 a unidade, não R$ 5,00. O sistema faz essa conta sozinho —
> por isso o frete da nota importa.

### Lote e validade

Ao dar entrada em perecível, informe **lote e validade** se a embalagem trouxer.
Não é obrigatório, mas é o que faz o sistema avisar antes de vencer.

Na saída **você não escolhe o lote**: o sistema tira primeiro o que vence antes,
e diz qual foi — *"Saiu 6 do lote L338 (vence 08/09)"*. É essa frase que diz qual
pote pegar na prateleira.

### Contagem de inventário

Menu **Estoque → Inventário**.

1. **Abrir inventário** no local que vai contar.
2. Conte de verdade e vá digitando. **Nada muda no estoque enquanto você digita**
   — dá para parar no meio e voltar depois.
3. Precisa de papel? **Folha de contagem** — escolha **PDF**, que é o formato
   feito para imprimir. (Em contagem cega o papel também sai sem o esperado.)
4. No fim, **Fechar e ajustar**. Aí sim a diferença vira movimento, com o seu
   nome.

Antes de fechar, a tela mostra **o impacto em reais** da diferença. Número muito
alto quase sempre é erro de digitação (vírgula no lugar errado, unidade trocada)
— vale conferir antes de fechar.

### Perda

Menu **Estoque → Saldos e movimentos → Perda**. Sempre com **motivo**: quebra,
validade, erro de preparo, cortesia, descarte. O motivo é o que permite, no fim do mês,
separar "perdemos R$ 400" de "perdemos R$ 400 **em cortesia**", que são
problemas diferentes.

E sempre com **observação**: o que aconteceu ("caiu da prateleira na entrega",
"passou do ponto no forno"). Sem ela o sistema não lança a perda.

**Perda não apontada não desaparece** — ela reaparece como variância no fim do
mês, sem nome e sem responsável. Apontar é melhor para todo mundo.

### Mandar mercadoria para outra loja

Menu **Estoque → Ajustes → Transferência**. Escolha o produto, a prateleira de
onde ele sai e, no destino, a prateleira **da outra loja** — o nome da loja
aparece ao lado, para não confundir dois "Estoque".

Entre lojas isso vira uma **remessa**, e ela não é imediata:

- enquanto está no caminho, **a mercadoria continua contando no estoque daqui**.
  O saldo mostra quanto dele já está na estrada, para você não despachar duas
  vezes a mesma coisa;
- **quem recebe é a outra loja.** Ela abre a remessa em *Estoque → Remessas entre
  lojas*, confere item a item e dá entrada. Só nesse momento o produto sai daqui
  e entra lá;
- **o que não chegou vira perda desta loja**, com motivo. Não é punição: a
  mercadoria saiu da prateleira daqui, e fingir que ela ainda está faz a falta
  reaparecer na próxima contagem sem ninguém saber de onde veio;
- **desistiu antes de chegar? Cancele.** Nada foi lançado, então não há nada a
  consertar.

Dentro da **mesma loja** — da câmara para o seco, por exemplo — continua sendo
imediato: alguém carrega a caixa e pronto.

---

### Quanto um produto custa, e desde quando

Abra o produto: o cartão **Custo** mostra o valor de uma unidade de estoque e,
embaixo, **de onde ele veio** — que é a parte que importa:

- **custo médio do estoque desta loja** — o que a casa pagou de verdade, com o
  frete já rateado dentro. É o melhor número que existe;
- **último preço pago ao fornecedor** — o que ela negociou, para quem ainda não
  teve entrada no estoque;
- **custo de referência, vindo de fora** — o que o Omie acha. Vale enquanto não
  houver melhor: na primeira nota daquele produto, o custo médio assume.

O botão **Histórico** abre a lista do que mudou o custo, com a fonte de cada
linha. Só o **razão** é uma linha do tempo — cada movimento guarda o custo médio
depois dele. Fornecedor e referência guardam apenas o valor de agora.

⚠️ **Sem custo aparece "—", não R$ 0,00.** Zero diria que o produto não custa
nada, e é justamente o número que faz o food cost parecer melhor do que é.

---

### Produto sem custo: trazer do Omie

Produto que nunca teve nota lançada aqui não tem custo — e sem custo ele entra
na ficha e no CMV **valendo zero**, o que faz a margem parecer melhor do que é.

Em **Integrações**, o botão **Trazer o custo inicial** busca o custo médio que o
Omie tem e o grava nos produtos que aqui não têm custo nenhum. Antes de gravar
ele mostra a lista e o total; o botão de aplicar vem depois.

⚠️ **Isso não mexe no estoque.** Nenhum saldo muda e nada entra no razão — é só
um custo de referência, para a conta poder ser feita. O custo médio das notas
lançadas aqui e o preço negociado com o fornecedor continuam ganhando dele.

⚠️ Rodar de novo só alcança quem continua sem custo.

⚠️ **Ele também acerta as vendas antigas que entraram valendo zero.** Um prato
vendido antes de ter custo ficou registrado sem nenhum, e contava zero no CMV
teórico. Ao trazer o custo, esses itens passam a contar o que custam, e a
mensagem diz quantos foram. **Item que já tinha custo não é tocado** — aquele
número é o do dia da venda — e **mês fechado fica de fora**, porque já foi ao
contador.

⚠️ Isso só alcança o prato que **tem ficha**: é a receita que transforma o custo
do insumo em custo do prato. Prato sem ficha continua sem custo — que é
diferente de valer zero, e é assim que deve ser.

---

### Filtrar as notas

Em **Notas de entrada**, abaixo da busca, dá para filtrar por **situação** (a
opção **a lançar** junta as importadas e as conciliadas — o que ainda falta pôr
no estoque), **origem** (Omie, XML ou digitada), **período** de entrada e **só
com item sem produto**. O título mostra quantas notas e quanto somam.

⚠️ O valor não soma as canceladas nem as que o Omie não tem mais: não é compra.

### A busca de notas traz os produtos novos junto

O botão **Buscar notas novas**, em Integrações, traz **primeiro o catálogo** e
depois as notas. Assim o produto que nasceu no Omie hoje já existe aqui quando a
nota dele chega, em vez de cair na fila de pendências esperando alguém importar
o catálogo à mão.

⚠️ **Por isso ela demora alguns minutos** — são milhares de produtos, uma página
de cada vez. A busca automática da madrugada faz o catálogo **uma vez por dia** e
as notas em toda passada.

⚠️ Falhar no catálogo não impede as notas de entrar: nota que não entra é compra
faltando no estoque, e isso é pior que um cadastro que espera mais um dia.

---

### Por que o PDV mostra mais cupons que o Botané

Não mostra mais: mostra a mesma coisa contada de outro jeito. O PDV conta os
**cupons emitidos**, incluindo os cancelados; o Botané conta as **vendas**.

O painel do dia diz a conta em português — *"10 cupom(ns) cancelado(s) no PDV,
somando R$ 1.529,00 — lá o dia tem 164 cupons"*. Some os dois e o número do PDV
aparece.

Os cancelados **entram no sistema, marcados**: aparecem na lista de vendas
esmaecidos, não baixam estoque e não entram em receita nem no CMV.

⚠️ **O desconto do cupom também vem.** O valor que o Botané mostra é o que a
casa recebeu, não a soma das etiquetas — é por isso que ele bate com o PDV no
centavo.

Para conferir um dia, use o **filtro de dia** na tela de Vendas.

---

### O cupom mostra o nome do PDV

Ao abrir uma venda, cada linha traz o nome do jeito que ele aparece no PDV — é o
que o caixa e o cliente viram. Quando esse nome é diferente do nome do cadastro,
o do cadastro aparece logo abaixo, marcado como **cadastro:**, para você saber em
que produto a linha caiu ao conferir.

Produto lançado à mão aqui nunca teve nome de PDV: nesse caso a linha mostra o
nome do cadastro mesmo.

---

### Prato novo no PDV aparece aqui sozinho

Toda busca de vendas traz os cadastros junto: o prato que nasceu no cardápio do
PDV é criado aqui como **rascunho**, e o que foi desligado lá fica **inativo**
aqui. Não precisa fazer nada — mas o prato novo entra sem ficha, e prato sem
ficha não tem custo. Ele aparece na fila de "produzido sem ficha".

⚠️ **Enquanto o Botané não envia nada ao PDV, quem manda no cadastro é o PDV.**
A busca de vendas traz também o que mudou lá: nome curto, categoria, setor, NCM,
CEST, código de barras, situação e **preço**. Corrigiu a categoria de um prato
aqui? Na próxima busca ela volta a ser a do PDV — o conserto é no PDV. A unidade
só se preenche quando está vazia (trocar a unidade de um produto com estoque é
pela tela de troca de unidade).

**Quer cuidar das categorias aqui?** Em **Integrações ▸ PDV Legal**, desmarque
**Trazer as categorias do PDV** e salve. A partir daí nem a busca de vendas nem o
Importar cardápio criam categoria ou mudam a de produto nenhum — a categoria passa
a ser só daqui. O que já veio fica como está, e o prato novo do PDV nasce sem
categoria. Marcar de novo volta ao de antes.

⚠️ Produto que apenas **some** da lista do PDV não é desativado aqui. Só o que
vier marcado como desligado. A lista do PDV já veio incompleta sem avisar, e
desativar por ausência apagaria dezenas de pratos de uma vez.

---

### A busca automática, e o que ela promete

Em **Integrações** você escolhe se o sistema procura as notas do Omie e os cupons
do PDV sozinho: **manual**, **a cada hora** ou **uma vez por dia**, na hora que a
casa escolher.

**"Uma vez por dia" quer dizer *a partir* daquela hora, não *só* naquela hora.**
Se o sistema estiver fora do ar às 4h — uma publicação, um reinício, o computador
desligado —, a busca daquele dia acontece assim que ele voltar. Antes ela
simplesmente não acontecia, e nada dizia isso: a tela mostrava a última
sincronização, que uma busca manual tinha atualizado, e a agenda parecia em dia.

⚠️ Mesmo depois de dias parado, ela roda **uma vez**, não uma por dia perdido: a
janela da busca cobre o período inteiro de uma vez só.

⚠️ **Buscar no botão não dispensa a busca do dia.** A cota diária é do
agendamento: quem clica em *Buscar* está pedindo agora, não abrindo mão da
passada da madrugada.

---

### O mesmo produto em embalagens diferentes

O fornecedor manda o açúcar de confeiteiro em pacote de 1 kg e às vezes em
pacote de 500 g — e para ele são **produtos diferentes**, com códigos
diferentes. Aqui os dois são o mesmo produto.

Junte os dois cadastros com o botão **Vincular**. Feito isso, abra o produto e
vá ao cartão **Códigos de fora, e quanto cada um vale**: cada código aparece
com o que ele é lá e de onde veio. No do pacote de 500 g, informe a conversão
**0,5** — quer dizer *"uma unidade deste código é meio quilo"*.

⚠️ **A unidade de estoque tem de ser a medida, não a embalagem.** Açúcar em
`KG`, nunca em `PCT`: com o estoque contado em pacotes, o de 500 g não teria como
ser representado, e a ficha técnica consome em gramas.

⚠️ **Por padrão a conversão é 1**, e códigos que ninguém informou aparecem como
*"não informada"*. Informar 1 também vale — é uma afirmação, e o sistema passa a
tratá-la como tal.

⚠️ **Vale da próxima nota em diante.** O que já foi lançado não muda: a entrada
antiga ficou com a quantidade que se acreditava na época, e corrigir isso é
estorno, à mão.

---

### O mesmo produto com vários códigos

O catálogo do Omie cria **um cadastro por código** — e o mesmo abacate aparece uma
vez para cada fornecedor que já o vendeu. Para juntar tudo num produto só há dois
caminhos, e eles não são a mesma coisa:

Abra o cadastro que vai ser o **principal** e clique em **Vincular**, no alto da
tela. Procure o outro cadastro, e **vá acrescentando quantos quiser** — cada um
vira uma etiqueta na lista.

Antes do botão, a janela mostra:

- **Fica** e **Sai (vira inativo)** — quem sobrevive e quem é absorvido;
- **Como fica** — com que nome o produto vai ficar;
- **Códigos que passam a cair neste cadastro** — a lista dos códigos de fora que
  o principal vai responder depois da fusão.

⚠️ **O código do Omie de cada absorvido não se perde**: ele passa a apontar para o
principal. É por ele que a próxima nota daquele fornecedor entra no cadastro
certo, sem criar o duplicado de novo.

⚠️ **Cadastro com história não é absorvido.** O que já recebeu nota lançada tem
movimento no estoque, e a janela recusa com o motivo — juntar duas histórias
exigiria reescrever o razão, que não se reescreve. Para esses, o caminho é a
própria nota: no item pendente, **vincular** ao produto certo com a caixinha de
aprender marcada. Da próxima vez ele entra sozinho, e o estoque entra no
principal.

⚠️ O sistema **nunca adivinha** que dois cadastros são o mesmo produto. Quem
reconhece é você.

---

### Muitos cadastros com o mesmo nome, de uma vez

Menu **Administração → Integrações**, cartão **Cadastros com o mesmo nome**,
botão **Mesmo nome**. Fica ali, e não em Produtos, porque o repetido não é erro de
quem cadastra: ele nasce das importações. O catálogo do Omie cria um cadastro por
código, então o mesmo abacate aparece uma vez para cada fornecedor que já o
vendeu — e o cardápio do PDV traz o dele. A tela lista os grupos de cadastros que
têm o nome **exatamente igual**, mostra qual fica e quais são absorvidos, e junta
o grupo num clique.

⚠️ **Confira os códigos antes de juntar. Nome igual não é prova.** Dentro do
catálogo do Omie quase sempre é o mesmo item — mas *VALE-PRESENTE* pode ser três
valores diferentes com o mesmo nome, e o importador corta nomes longos no tamanho
do campo, o que faz dois nomes diferentes chegarem iguais. **A fusão não tem
desfazer.**

⚠️ Grupo em que **mais de um** cadastro já tem movimento no estoque aparece
marcado e não se junta: unir dois históricos de estoque não é possível.

⚠️ Depois de juntar, **os códigos dos absorvidos continuam caindo no cadastro que
ficou** — é isso que faz a próxima nota daquele fornecedor entrar no lugar certo,
em vez de criar o duplicado de novo.

---

### O mesmo produto em vários setores

O açúcar chega e entra no **Estoque Central**. De manhã, cada setor leva o que vai
usar para o seu canto — e esse canto é um **local de estoque** com o nome dele:
"Bar", "Confeitaria", "Cozinha". No cadastro do local você diz **a que setor ele
pertence**; o Estoque Central fica sem setor, porque serve a todos.

O caminho no dia a dia:

1. A nota entra no **Estoque Central**.
2. De manhã, **Estoque → Ajustes → Transferência**: do Central para o local do
   setor. É imediata.
3. Durante a semana o setor gasta do que pegou — inclusive pela **produção**: ao
   produzir informando o local do setor, os insumos saem **do estoque dele**.
4. No fim, **um inventário por setor**: em *Inventário → Nova contagem*, filtre
   pelo local daquele setor e conte só o que está lá.

⚠️ Se o insumo **acabou** no local do setor, a produção busca no local padrão do
produto em vez de deixar o saldo negativo. É de propósito: uma receita usa leite
da câmara e café do seco ao mesmo tempo.

Em **Estoque → Saldos**, o seletor **Ver por** troca a pergunta:

- **prateleira** — onde está cada parte. É o que quem conta precisa.
- **produto** — quanto a loja tem no total, com o detalhe de cada prateleira e o
  setor dela embaixo. É o que quem compra precisa.
- **produto, todas as lojas** — só com mais de uma loja.

**Prepare o cadastro antes de operar.** Na tela do produto, o cartão **Onde este
produto fica** lista as prateleiras dele nesta loja, com o **saldo** e o **custo
médio** de cada uma. Ali você acrescenta os cantos dos setores sem esperar a
primeira transferência: escolha o local e clique em *Acrescentar*. Ele passa a
existir vazio, já pronto para receber a mercadoria e para entrar na contagem.

O cartão está **também na tela de cadastrar um produto novo** — é ali que se
decide onde ele vai morar. As prateleiras escolhidas são gravadas junto com o
produto, vazias.

⚠️ **Acrescentar um local não movimenta nada** — não é entrada, não vai para o
razão e não muda saldo nenhum. É só o cadastro dizendo que o produto mora ali.

⚠️ **Só sai da lista a prateleira VAZIA.** Com mercadoria, o sistema recusa e diz
quanto tem: o caminho é transferir ou lançar a saída primeiro. Apagar ali faria o
estoque sumir da vista sem nenhum movimento explicando para onde ele foi. E o que
já passou por aquela prateleira continua no razão depois de ela sair do cadastro.

⚠️ **O CMV por setor passou a somar pela prateleira de onde a mercadoria saiu**,
não pelo setor do cadastro do produto. Com o açúcar em quatro cantos, antes todo
o consumo dele ia para um setor só. Saída do Estoque Central — que não pertence
a setor nenhum — continua caindo no setor do produto.

---

### Os nomes são gravados em MAIÚSCULAS

Produto, fornecedor, setor, local, categoria e unidade de medida: o nome que você
digita é gravado em caixa alta, seja qual for a tela. O campo já mostra assim
enquanto você escreve.

Não é enfeite — é para a **lista poder ser lida**. Numa conferência de compra o
olho percorre a coluna procurando um item, e caixa alternada quebra essa
varredura. Como os nomes chegam de três lugares (o Omie, o cardápio do PDV e a
mão de quem cadastra), cada um com sua convenção, sem isso a mesma tela fica com
três jeitos de escrever.

⚠️ A **sigla** da unidade de medida e o **código** do produto não são tocados:
são chaves, e mexer neles quebraria o vínculo com as notas e o histórico.

⚠️ Observação, endereço e contato também ficam de fora: são texto para ser lido,
e em maiúsculas viram grito.

---

### Corrigir um setor, local, categoria ou unidade

Menu **Cadastros → Tabelas de apoio**. Cada linha tem **editar**: o registro
sobe para o mesmo formulário do cadastro, o botão passa a dizer **Salvar** e
aparece um *cancelar* ao lado.

⚠️ **Corrigir é melhor que desativar e criar outro.** O cadastro antigo continua
apontado por todo o histórico — nota, razão, ficha —, e criar um substituto
deixa metade do passado num nome e metade no outro.

⚠️ A **sigla** da unidade de medida não muda: é ela que produto, ficha e razão
guardam. Quem precisa de outra sigla cria outra unidade.

## Cozinha

### O painel já abre no que é seu

Ao entrar, o cartão **Para produzir** mostra o que está planejado para os
próximos sete dias — o que é para hoje, o que ficou atrasado e quanto de cada
coisa. Se o seu cadastro tem um setor marcado, a lista já vem só com o seu: quem
é da Confeitaria não precisa percorrer a agenda do Bar para achar as duas linhas
que são dela.

O botão **Abrir a agenda** leva à lista inteira, onde se marca o que foi feito.

⚠️ Não aparecendo nada, a frase diz se é a casa que não tem nada planejado ou se
é só o seu setor — as duas coisas são diferentes.

⚠️ Quem define o seu setor é quem cadastra os usuários. Se o painel está
mostrando setor que não é o seu, é lá que se corrige.

---

### Ficha técnica

Menu **Cadastros → Fichas técnicas**. A ficha diz o que entra em cada prato e
quanto rende.

- **Quantidade bruta** é o que sai do estoque; **líquida** é o que fica no
  prato. A diferença é a casca, a aparagem, o osso — e ela custa.
- Prato que usa outro prato (o molho da casa, a massa base) entra como
  **sub-ficha**, não como ingrediente solto.
- **Ficha homologada não se edita.** Mudou a receita? **Nova versão.** Editar a
  antiga reescreveria o custo de tudo que já foi vendido.
- **A foto do prato pronto** entra no cartão *Foto do prato*, e sai junto na
  ficha impressa — é ela que responde "está pronto?" para quem está montando.
  ⚠️ A foto é a única coisa que se troca mesmo com a ficha **publicada**: o
  prato só pode ser fotografado depois de feito. Ao criar uma versão nova, ela
  vem junto.

**Ficha em rascunho já custeia a venda — mas o sistema avisa.** A receita
escrita e ainda não homologada passou a valer para calcular o custo do prato
vendido. Antes ele entrava com **custo zero**, e o resultado era margem alta
demais e food cost bom demais, sem nada denunciando. Na tela da venda, o item
aparece com a origem *"ficha técnica em RASCUNHO"* e um aviso acima dos números
dizendo que aquele custo ainda pode mudar.

⚠️ **A homologada manda, sempre.** O rascunho só responde quando não existe
versão aprovada. Homologar não muda o custo das vendas já registradas: ele é
**congelado** no momento da venda, e é assim que o CMV do mês passado não se
reescreve sozinho.

⚠️ **Produzir continua exigindo ficha homologada.** Ali a receita tira
mercadoria do estoque de verdade — seguir uma versão não aprovada baixaria o
insumo errado.

### Quanto a receita rende, e onde

No cartão **O que esta ficha produz** há uma tabela. A primeira linha é a
prateleira **padrão** do produto, e os números dela valem em qualquer lugar:

| Onde é produzido | Rende | Porções | Cada porção |
|---|---|---|---|
| CÂMARA · padrão | 10 KG | 8 | 1,25 KG |
| VITRINE | 8 KG | 20 | 0,40 KG |

- **Rende** é quanto sai da receita inteira. **Ele divide o consumo**: pedir 10
  para uma prateleira que rende 8 gasta uma receita e um quarto de ingredientes.
- **Porções** e **cada porção** são o mesmo dado visto dos dois lados — digite um
  e o outro se ajusta sozinho.
- **"+ prateleira"** acrescenta uma linha **já preenchida igual ao padrão**. Use
  quando o processo muda o rendimento: a massa que vai ao forno para a vitrine
  perde água e não rende o mesmo que a crua.

⚠️ Ao **programar a produção** você escolhe a prateleira, e a tela diz qual
rendimento está valendo — com "nesta prateleira" quando é o de um destino.

### O sistema soma os ingredientes para você

Abaixo da tabela aparece **"A soma dos ingredientes dá 1,85 KG · usar"**. Um
clique põe o número no rendimento. Ele nunca é escrito sozinho: há receita em que
a soma não é o rendimento — massa que descansa, calda que reduz de propósito.

A conta usa o **líquido** de cada item e o **fator de cocção** (o campo *cocção*
na linha do ingrediente): bolo perde água no forno (0,88), arroz ganha (2,5).

⚠️ **Ingrediente em unidade só entra na soma se o produto disser quanto pesa
um.** Três ovos não pesam três gramas. Faltando isso, a tela lista quem ficou de
fora e diz o caminho — é o cadastro do produto que responde (veja *O peso de uma
unidade*).

⚠️ Líquido em mililitro entra como grama (1 ML = 1 G), e a tela avisa quando
usou essa conta. Vale para água e leite; erraria em óleo e mel.

### Copiar uma receita para outro prato

Botão **Duplicar receita**. Escolha o produto de destino e a receita inteira vai
junto: ingredientes com quantidades e fatores, rendimento, porções, modo de
preparo, alérgenos e a foto.

A cópia **nasce em rascunho** — é ponto de partida, não receita aprovada. Se o
destino já tiver ficha, a janela diz em que versão a cópia entra e avisa que a
atual continua valendo até alguém homologar a nova.

*Bolo de morango e bolo de banana têm a mesma base: duplique e troque a fruta,
em vez de redigitar doze linhas.*

### A lista mostra um prato por linha

Um produto com três versões aparece **uma vez** na lista, com "v3 de 3" — a linha
que aparece é a que vale (a homologada; sem ela, a mais nova). Para ver as
outras, abra a ficha: no alto há um **seletor de versão**.

### Apagar um rascunho

Ficha **em rascunho** tem o botão **Excluir rascunho**: ela some e não há como
desfazer. Rascunho nunca foi homologado nem produziu nada, então nenhum custo
apurado depende dele.

Ficha **publicada não se apaga — se arquiva**, e continua consultável. E o
sistema recusa apagar um rascunho que outra receita usa como sub-ficha, dizendo
onde está o vínculo.

### Produção

Menu **Estoque → Produção**. Escolha o prato, quanto vai produzir e **a
prateleira**: o sistema baixa os ingredientes pela ficha e dá entrada no
produzido. Não precisa apontar ingrediente por ingrediente.

**Diga em que você está contando.** "Produzir 2" pode ser dois cookies ou duas
receitas, então a tela pergunta: **porções** (130 cookies), **receitas** (2
receitas de 65) ou **no rendimento** (a receita rende 10 kg; produzir 5 kg é meia
receita).

**A folha é para a bancada.** Ela mostra quantidades, modo de preparo, tempo e
alergênicos — sem custo — e se imprime. A coluna **usado de verdade** vem com o
que a receita pede: foram seis ovos em vez de cinco? Corrija ali. Sem isso, o
sexto ovo aparece só no inventário, como falta sem explicação.

Depois de produzir, **Imprimir etiquetas** já leva o produto, o lote e a
quantidade para a tela das etiquetas.

### Desfazer uma produção

Na lista **Produções recentes**, o botão **estornar** desfaz a produção inteira:
sai o produzido e voltam os ingredientes. A linha continua na lista, marcada.

⚠️ Só se desfaz o que ainda está na prateleira. Se parte já foi usada, o sistema
recusa e mostra os dois números — aí o caminho é um ajuste. E o café feito *na
hora* pela venda se desfaz cancelando a venda.

### Etiquetas de validade

Menu **Etiquetas → Imprimir**. Escolha o produto, toque em **Produzi**, **Abri**
ou **Descongelei**, escolha a conservação e quantas etiquetas (uma por pote). A
prévia mostra a validade antes de gastar papel. O responsável é quem está logado
— no tablet de todos, digite o seu nome.

- **Abriu uma embalagem?** Informe a validade dela. "3 dias depois de aberto" de
  um creme que vence amanhã é amanhã.
- O prazo conta **da hora** em que a etiqueta foi feita, e ela imprime data e
  hora.

**O QR do pote**, lido no celular, abre tudo sobre ele e as ações:

| Ação | Quando |
|---|---|
| **Usei uma parte** | Saiu um pouco e o pote continua: diga quanto saiu ou quanto sobrou |
| **Usei tudo** | O pote acabou. Não mexe no estoque — a venda ou a produção já baixou |
| **Descartar** | Foi para o lixo. Lança a **perda**, com motivo — é o que vira número |
| **Descongelei** | Etiqueta nova, com o prazo do descongelado |
| **Reetiquetar** | Dividiu o pote ou mudou de lugar: etiqueta nova com a **mesma** validade |

Quando o QR não lê, digite no painel o código de seis letras impresso embaixo
dele.

**De manhã:** **Etiquetas → Painel de validades** mostra o que venceu, o que vence
hoje e o que vence amanhã. O Início também avisa.

### Apontar o que consumiu fora da ficha

Provou, queimou, refez? **Perda**, com motivo. É rápido e é o que mantém o
número honesto.

---

## Salão

As vendas entram sozinhas do PDV. Para trazer na hora: **Vendas → Documentos →
Buscar no PDV**. No dia em que a integração estiver fora do ar, **Lançar** aceita
a venda à mão ou a planilha colada. **Importar a mesma venda duas vezes não
duplica** — pode repetir sem medo.

O preço que entra sozinho é o **do dia da venda**, não o de hoje: lançando a
venda de semana passada, vale o preço de semana passada. Esqueceu um item? Na tela
da venda, **Acrescentar itens** põe mais linhas no mesmo documento — enquanto o
período do CMV daquela data não foi fechado.

Item de venda que o sistema não reconhece fica marcado como **sem vínculo**.
Enquanto estiver assim, aquele prato não entra no custo teórico — vale avisar
quem cuida do cadastro.

### Reservas

**Portal de Clientes → Reservas → Agenda**: o mês, o dia por horário e cada
reserva. Pelo balcão se marca, remarca e cancela. A reserva anda por *pendente →
confirmada → chegou → encerrada* (ou *cancelada*, *não compareceu*) — marque
**chegou** quando o grupo sentar. O ✓ ao lado diz que o cliente confirmou
presença pelo WhatsApp.

- Reserva do site com confirmação manual chega **pendente**: é a casa que
  confirma.
- Feriado aberto, ou um dia fechado para evento? No próprio calendário se **abre**
  ou **fecha** o dia, com o motivo — o site passa a mostrar isso.
- Dúvida de onde caberia um grupo? **Onde um grupo sentaria?**, na tela do Salão,
  responde com a mesa ou o conjunto que a reserva escolheria.

### Pedidos do site

**Portal de Clientes → Pedidos → Painel** é a tela do balcão: *confirmar*, *falta
lançar no PDV* e *para quando*. Ela se atualiza sozinha e toca um som quando chega
pedido.

1. **Confirme** — e, se preciso, troque produtos antes (quantidade, tirar, pôr
   outro do mesmo cardápio). O cliente vê o pedido como ficou.
2. **Lance no PDV**, como qualquer venda, e marque **Lançado no PDV** (com o
   número do cupom, se quiser).
3. Recebeu? Marque **pago**. Entregou? **Entregue**.

⚠️ **O pedido NÃO vira venda aqui.** A venda chega pela busca do PDV, como todas.
Lançar uma segunda venda no sistema contaria tudo em dobro, sem nada avisar.

⚠️ O Início avisa pedido novo parado há 15 minutos e pedido confirmado que ainda
não foi lançado no PDV.

### Fidelidade no balcão

O cliente lê o QR do caixa e recebe um código. Em **Portal de Clientes →
Fidelidade → Códigos** você vê o código, diz quantos **selos** a visita vale e
confirma — o código vale por poucos minutos. Prêmio completo: em **Prêmios**,
confira o código do prêmio e marque como entregue.

### Prato esgotado

No catálogo, toque no prato e marque **Esgotado**: ele continua no cardápio, sem
poder ser pedido. Antes, escolha quando ele volta:

- **volta sozinho amanhã (4h)** — o padrão. Marcado de madrugada (antes das 4h),
  volta às 4h do mesmo dia, porque a noite ainda é o turno de ontem;
- **só quando alguém tirar**.

---

## Dono / gerente

### O que olhar todo dia

Tela de **Início**: ela mostra o que precisa de atenção — produto abaixo do
mínimo, lote vencendo, nota parada esperando conferência.

### O movimento do último dia

Logo no alto da tela inicial: **Vendas do dia** — quantas vendas, quanto entrou e
o **ticket médio** (quanto cada cliente gastou em média). As setinhas ao lado da
data andam para trás e para a frente.

⚠️ **Ele abre no dia da última venda, não em hoje.** De manhã, ou num dia em que
a busca no PDV ainda não rodou, hoje é um dia sem venda nenhuma — e um cartão
zerado se lê como "a casa não vendeu", que é diferente de "ainda não importou".

⚠️ **As setas pulam para o próximo dia que TEM venda**, não para o dia seguinte
do calendário. Numa casa que fecha na segunda, avançar um dia mostraria zero. A
seta fica apagada quando não há para onde ir.

⚠️ Quando o dia na tela é o mais recente e não é hoje, o cartão avisa — é o sinal
de que falta importar as vendas de hoje.

### O painel de vendas

Clicar em **Vendas**, **Faturado** ou **Ticket médio** na tela inicial abre o
**painel de vendas** naquele dia (também em **Vendas → Painel**). Nele:

- escolha **Dia, Semana, Mês ou Período**; as setinhas andam um passo daquele
  tamanho (a semana vai de segunda a domingo);
- os números de cima comparam com o anterior: um dia contra o mesmo dia da semana
  passada, um período contra o mesmo número de dias logo antes;
- os gráficos mostram a evolução, o **dia da semana** (a média dos dias que
  tiveram venda), a **hora** e o peso de cada **categoria** e **setor** — clicar
  numa categoria filtra o painel inteiro por ela;
- os **mais vendidos** saem por faturado ou por quantidade;
- **Baixar** leva o mesmo recorte para planilha ou PDF, com todos os produtos.

⚠️ Filtrando por categoria ou setor, o faturado é o dos itens escolhidos, **sem**
o desconto do cupom — o desconto é do cupom inteiro, não de um item.

### O que olhar todo mês

Menu **CMV → Painel de CMV**:

- **CMV real x teórico** e a **variância** entre eles. Variância grande e
  positiva = saiu mais do estoque do que as receitas explicam.
- **Cobertura de ficha**: quanto da receita vendida tem ficha. Cobertura baixa
  faz o teórico mentir por omissão — a variância parece enorme sem ser.
- **Curva ABC**: onde o dinheiro do estoque foi parar. Negociar preço na classe
  A muda o mês; na classe C, não muda nada.
- **Onde pesa e o que subiu**: o CMV por setor (cozinha x bar) e a lista do que
  subiu de preço, **ordenada pelo impacto em reais**. É a planilha para levar à
  conversa com o fornecedor — o botão "baixar esta tabela" gera o arquivo.

### Baixar: sempre a janela

Todo botão de **Baixar** abre uma janela antes de gerar o arquivo. Nela você
escolhe **o recorte** — o que faz sentido naquele relatório: locais, setores,
categorias, tipos de produto, produtos específicos, período — e **o formato**:

- **Planilha** para conferir e somar no Excel.
- **PDF** para ler, imprimir ou mandar por e-mail.

A **ficha técnica** também se imprime: na tela dela, **Imprimir ficha** — já vem
em PDF, com os ingredientes, o rendimento e o modo de preparo. É o cartão para
pendurar na cozinha. Quem não tem permissão de ver custo recebe a receita **sem
os valores**, igual à tela.

O rodapé da janela diz **quantas linhas vão sair** antes de você clicar. Se o
número estiver grande demais, estreite o filtro ali mesmo — é mais rápido que
abrir um arquivo de três mil linhas para descobrir que não era aquilo.

Deixar tudo em branco quer dizer **tudo**: nenhum filtro marcado não é "nada", é
"sem recorte".

### O que mandar para a contabilidade

Três documentos, e cada um responde uma pergunta diferente. Todos saem pelo botão
**Baixar**, em planilha ou em PDF.

**1. Memória de cálculo do CMV** — botão em *CMV*, ao lado do arquivo do contador.
É a apuração **aberta**: o estoque inicial item a item, as compras agrupadas por
nota, o estoque final item a item, e a conciliação. Cada quadro fecha com a linha
que ele explica.

⚠️ **A soma das notas fiscais não é a linha "Compras", e o quadro 4 explica por
quê.** A linha soma o que de fato entrou no estoque — com frete e IPI já
rateados por item —, tira o que é limpeza, embalagem e utensílio, e soma a
remessa recebida de outra loja. Sem esse quadro, quem soma as notas encontra
diferença e ela parece erro.

**2. Inventário valorizado** — botão em *Estoque*. O estoque **numa data**:
item, quantidade, custo unitário e valor, com o método de custeio declarado no
cabeçalho. É o documento do balanço.

⚠️ Ele conta **tudo o que a casa possui**, inclusive limpeza e embalagem — que
ficam de fora do CMV mas são patrimônio igual.

**3. Memória de cálculo por produto** — botão na tela do produto. Um insumo
movimento a movimento, com a **conta escrita em cada linha**:
`(saldo × médio + entrada × custo) ÷ novo saldo`. É a resposta para *"como você
chegou nesse custo unitário?"* — dá para refazer na calculadora.

⚠️ **Mande o período FECHADO.** O documento diz, no cabeçalho, se o período está
aberto — e período aberto ainda pode mudar depois de o arquivo sair daqui.

---

### Fechar o mês

No painel, **Fechar o mês**. Depois disso, lançamento com data daquele período é
recusado — é o que impede o número já apresentado de mudar sozinho. Reabrir
exige permissão e fica registrado.

A janela começa por **Antes de fechar**: o que ainda distorce o período — nota não
lançada, saída com custo provisório, saldo negativo, venda sem vínculo —, cada
item com o caminho para resolver. Ela **avisa e não impede**, mas o fechamento
grava com quais pendências foi feito.

### Preço: quem está abaixo do mínimo

Menu **Precificação**:

- **Configuração** — o que sai de cada real vendido (impostos, cartão, custo de
  manter a casa aberta), os custos por unidade (embalagem, sachê) e a margem que a
  casa quer. ⚠️ O imposto ali é estimativa para precificar: confirme com a
  contabilidade.
- **Precificação** — os produtos vendidos nos últimos 30 dias contra o **menor
  preço que paga a conta**, o que mais pesa no mês primeiro. Marque os que quer
  corrigir e **Aplicar**: o preço novo vale na hora, no sistema, no site e no
  Cardápio Vivo. Se o caixa não recebe o preço sozinho, **Preços a acertar no
  PDV** tira a lista para alguém acertar lá.
- **Preço × custo** — como o preço e o custo de um produto andaram no tempo.

⚠️ O sugerido é o **piso**, não o alvo: quem já vende acima dele não tem caixa de
marcar — a tela não manda baixar preço.

### O Cardápio Vivo: o que olhar

O cardápio da mesa, no celular do cliente, mede o que cada pessoa viu e por quanto
tempo — sem identificar ninguém.

| Tela | Responde |
|---|---|
| **Catálogos → Atenção × Vendas** | Quais pratos prendem o olho e quais vendem — e o que pôr ou tirar do destaque. Nada muda sem **aplicar** |
| **Catálogos → Testes A/B** | Vídeo ou foto? Esta ordem ou a sugerida? Metade das visitas vê cada versão; nada muda até alguém **Aplicar** |
| **Catálogos → Anúncios** | O relatório de cada anúncio, em PDF para mostrar ao parceiro |
| **O catálogo, aba Cardápio** | Quantas vezes cada cartão e cada abertura de seção foram vistos, e por quanto tempo |

No catálogo, o painel **Abertura no Cardápio Vivo** tem o campo **Atenção dos**:
últimos 30 dias, 90 dias ou 12 meses. Ele vale para os cartões e para a linha de
cada seção. O que já passou do tempo de guarda dos dados vem do resumo diário, e a
tela avisa até quando.

⚠️ Com mais de um Cardápio Vivo na loja, Atenção × Vendas e os testes olham **um de
cada vez** — escolha no campo **Cardápio**.

### Perguntar ao Claude

Em **Perfil → Claude** está o endereço para ligar o sistema ao Claude (claude.ai).
Depois disso dá para perguntar *"quanto custa o cappuccino?"*, *"o que subiu de
preço este mês?"*, *"quais reservas temos sábado?"*.

Para ele também **fazer** — lançar, corrigir, produzir, reservar —, marque **Deixar o
Claude alterar cadastros** na tela de entrada, ao conectar. Sem marcar, ele só
consulta. Gravando, ele mostra a prévia antes.

⚠️ **O Claude é você**: tem as suas permissões e as suas lojas, e tudo o que ele
grava sai na auditoria em seu nome.

---

### Quanto a empresa inteira tem

Em **Estoque → Saldos**, com mais de uma loja, marque **somar todas as lojas**. A lista
deixa de ser por prateleira e passa a ser por produto: quanto a rede tem, em que lojas
está e quanto vale — com uma coluna para cada loja.

O custo médio dessa linha é **ponderado**: valor total dividido pela quantidade total.
Não é a média dos custos das lojas, que daria o mesmo peso a um estoque grande e a um
pequeno.

⚠️ Você só soma as lojas que você enxerga. Quem trabalha numa loja só vê o total dela.

Abaixo da lista pode aparecer um aviso dizendo **quanto ficou de fora por o produto estar
inativo**. Não é erro: o painel da rede conta tudo o que está na prateleira, inclusive o que
foi descontinuado, porque é isso que o CMV precisa contar. A lista mostra o que se opera.
Marcando **incluir inativos** os dois números passam a ser o mesmo.

---

### Quem trabalha em qual loja

No cadastro do usuário, com mais de uma loja aberta, aparece **Onde trabalha**:

- **Todas as lojas** — o padrão, e o que vale para você e para quem circula entre elas;
- **Só estas lojas** — a pessoa não vê nem escolhe as outras no seletor do topo. Saldo,
  venda, contagem, remessa e apuração passam a ser só da loja dela.

Duas travas que existem de propósito:

- **você só dá acesso a loja que você mesmo enxerga.** Um gerente lotado na filial não
  consegue criar alguém com acesso à matriz;
- **você não reduz as suas próprias lojas.** Ficaria sem como voltar atrás — peça a outro
  administrador.

---

### De que setor cada pessoa cuida

No mesmo cadastro do usuário, o cartão **De que setor cuida**:

- **A casa toda** — o padrão, e o que vale para todo mundo hoje. Serve também
  para os setores que a casa criar depois;
- **Só estes setores** — o painel da pessoa passa a mostrar só a produção
  planejada para eles.

⚠️ **Isto não é permissão.** Ele diz de que parte da casa a pessoa cuida, para o
painel dela abrir no que interessa — não bloqueia tela nenhuma. Quem decide o que
alguém *pode fazer* é o **papel**, no cartão acima.

⚠️ Produto sem setor cadastrado aparece para todo mundo: ele não é de ninguém, e
escondê-lo o faria sumir do painel da casa inteira.

As mesmas duas travas das lojas valem aqui: você só põe alguém num setor que você
mesmo enxerga, e não reduz os seus próprios setores.

---

### Quem vê os valores

Os números de dinheiro do painel — custo do que saiu, food cost, o que está
parado na prateleira, perdas, o movimento do dia — só aparecem para quem tem a
permissão **Ver o painel de CMV**, em **Papéis e permissões**. Quem não a tem
abre o mesmo Início e vê a parte operacional: o que tem para produzir, os
alertas e as contagens da casa. **Não é um zero no lugar do valor — o valor
simplesmente não vai até lá.**

Hoje a têm Administrador, Gerente e Contador. Cozinha, Conferente e Salão não.
Para mudar, mexa no **papel**, não em cada pessoa.

---

### O cadastro do produto: unidade, peso e prateleiras

**A unidade de estoque é o denominador de tudo** — saldo, custo, mínimo e
máximo são todos *por* ela. No cartão **Unidades de compra**, cada linha diz uma
equivalência, e a tela pergunta do lado que a cozinha sabe:

```
DZ     1 DZ = [12] UN        ← a dúzia que se compra
G      1 UN = [50] G         ← o peso de um ovo
```

- A linha de **embalagem** (caixa, dúzia, fardo) faz a nota entrar convertida:
  comprou 2 DZ, o estoque recebe 24 UN.
- A linha de **peso** é o que permite a receita pedir **50 G de ovo** quando o
  estoque conta em unidade. Sem ela, o item fica fora da conta de rendimento e
  sem custo na ficha.

⚠️ **Trocar a unidade de estoque converte o custo junto** (a caixa de 12 que
custava R$ 60 vira R$ 5 a unidade). Quando a conta derruba ou multiplica o custo
por cem ou mais, o sistema **pergunta antes** e mostra os dois números — é onde
um fator invertido se revela. Produto que já tem movimento no razão não troca de
unidade: o histórico está gravado na antiga.

**Local de estoque × local da venda.** O primeiro é onde a mercadoria entra e de
onde as receitas puxam. O segundo — vazio na maioria dos casos — é de onde o
**PDV baixa**. Eles se separam quando a mesma coisa mora em dois lugares: a massa
de pizza fica na câmara como insumo e na vitrine para vender.

**O custo antes da primeira produção.** Produto que ainda não foi produzido não
tem custo médio, e a tela mostra o que a **ficha prevê**, com etiqueta de
*provisório* e de qual versão veio. O custo de verdade nasce na primeira
produção: é o que saiu do estoque naquele dia.

⚠️ Se a ficha tiver item sem preço, o aviso fica vermelho e diz quantos faltam —
o número está por baixo.

⚠️ **Cadastro absorvido numa fusão não volta a ativo por acidente.** Ele foi
desativado porque outro assumiu o lugar dele, e os códigos dele já respondem por
aquele. A tela avisa por quem ele foi absorvido, e reativar exige confirmação.
Em alteração em lote, é recusado sem pergunta.

### Pessoas: quem a casa conhece

Menu **Cadastros → Pessoas**. É o mesmo lugar onde os fornecedores sempre
estiveram — agora ele guarda também quem trabalha na casa e quem consome dela.

⚠️ **A caixa "é fornecedor" decide onde a pessoa aparece.** Marcada, ela entra
nos seletores da nota de entrada e do produto. Desmarcada, ela continua aqui e
some de lá — é o caso do funcionário e do sócio.

A lista filtra por **tipo** (fornecedores ou não fornecedores), e **Baixar** leva
o cadastro de pessoas em planilha ou PDF, com os mesmos filtros.

### O cupom da pessoa

No cadastro da pessoa, o cartão **No cupom desta pessoa**:

- **o preço de venda**;
- **o custo**;
- e um **desconto em percentual**, que se aplica sobre o que foi escolhido.

Ao lançar uma venda à mão, o campo **Para quem** aplica isso. Sem pessoa, a venda
sai pelo preço de venda. Com ela, a tela avisa antes o que vai acontecer, e a
mensagem de sucesso repete o que foi aplicado.

**Você vê o valor antes de gravar.** Escolhida a pessoa, aparece a coluna
**Sai por**, com o que cada linha vai custar de verdade, e o rodapé mostra os
três números: cheio, desconto e total.

⚠️ **O campo continua com o preço cheio, de propósito.** O ajuste aparece ao
lado, não dentro dele. Quem calcula é o servidor, e é ele que grava.

⚠️ **Item sem custo cadastrado sai pelo preço de venda**, mesmo num cupom "pelo
custo" — e a tela diz quantos são. O sistema não inventa um custo que não sabe.
Para corrigir, cadastre a ficha técnica ou o custo do produto.

⚠️ **Essa venda baixa estoque e entra no CMV** como qualquer outra — com margem
menor, ou negativa se o desconto for sobre o custo. É o que aconteceu, e o painel
mostra.

⚠️ Isso **não** vale para o cupom que vem do PDV: aquele traz os valores
cobrados de verdade.

**Abrindo o cupom depois**, ele mostra para quem foi, a regra que valia **no
dia**, o valor cheio, o desconto e o cobrado — linha a linha. A regra fica
congelada: mudar o desconto no cadastro não reescreve cupom antigo.

### Cobrar o funcionário: Consumo por pessoa

Em **Vendas → Consumo por pessoa**. Escolha o período e, se quiser, uma pessoa.

- **Sintético** — um total por pessoa: cupons, itens, valor cheio, desconto e o
  que há a cobrar. É o número da cobrança.
- **Analítico** — item a item, com os dois preços lado a lado. É o que se manda
  para quem quer conferir o que consumiu.

O mesmo relatório sai em **planilha ou PDF** pelo botão de exportar (*Consumo
por pessoa*), com os mesmos números da tela.

⚠️ **Cupom cancelado não entra.** Ele existe para a conferência com o PDV
fechar, mas não se cobra o que foi cancelado.

### Períodos de consumo: abrir, acumular, fechar no pagamento

Em **CMV → Períodos de consumo**. É o ciclo da cobrança.

1. **Abrir** — escolha de que dia a que dia. Um por loja de cada vez.
2. O consumo do pessoal vai se acumulando. A tela mostra, a qualquer momento,
   quanto há em aberto e de quem.
3. **Fechar**, quando o pagamento acontecer. Isso grava o recibo de cada pessoa
   e zera o que estava em aberto.

⚠️ **O consumo não espera o período existir.** Quem consome hoje deve hoje;
abrir o período é só o jeito de organizar a cobrança.

⚠️ **Fechar leva junto o consumo anterior ao início que ainda não foi pago.** É
proposital: deixá-lo de fora faria o saldo daquela pessoa ficar errado para
sempre. A tela avisa quantos cupons são, antes de você confirmar.

⚠️ **Consumo com data depois do fim fica para o próximo ciclo.**

**Errou as datas?** Apague o período (só funciona enquanto ele está aberto) e
abra de novo. Não feche para "corrigir" — fechar cobra todo mundo.

**Quer mudar o nome?** **renomear**, na lista — vale para o aberto e para o
fechado, e só o nome muda.

**Fechou por engano?** **Reabrir** desfaz: os cupons voltam para em aberto e o
recibo é apagado. Só o último fechado se reabre, e só se não houver outro aberto.

### Meu consumo

No **menu do seu nome**, no canto superior direito. Mostra o que você consumiu e
ainda não pagou, cupom a cupom, com o valor cheio, o desconto e o que há a pagar
— além dos períodos já fechados.

Não precisa de permissão nenhuma: é a sua conta.

Se aparecer que seu login não está ligado a um cadastro de pessoa, quem cuida
dos usuários faz essa ligação no cadastro do usuário, no cartão **Quem é esta
pessoa**.

### Ligar o login à pessoa

No cadastro do usuário, o cartão **Quem é esta pessoa** liga o login a um
cadastro de Pessoas — ou cria um ali mesmo, com nome e e-mail. A pessoa criada
assim nasce **sem** a marca de fornecedor.

Uma pessoa só pode estar ligada a um usuário.

---

## Perguntas que sempre aparecem

**Lancei errado, e agora?**
Movimento não se apaga — apaga-se com **estorno**, que cria o movimento
contrário e mantém os dois no histórico. Nota lançada errada: estorne o
lançamento, corrija o vínculo, lance de novo.

**O sistema deixou a saída passar sem saldo. Está errado?**
Não. A cozinha usa antes de a nota chegar, e travar a operação por causa disso
seria pior. O movimento fica marcado como **custo provisório**, e se acerta
quando a nota entra.

**Como eu acho todas as saídas com custo provisório?**
Em **Estoque → Movimentos**, marque **só custo provisório**. Cada linha que
aparecer é uma entrada que ainda não foi lançada — lançar a nota que falta
resolve as duas coisas de uma vez: o saldo volta ao lugar e o custo daquela
saída passa a ser o de verdade. Lista vazia é a boa notícia. O botão de baixar
aceita o mesmo recorte, e a planilha traz a coluna **Custo provisório**.

**Por que não vejo os valores?**
Custo é informação restrita por papel. Cozinha vê a receita e não vê o dinheiro.
Se você precisa ver, peça ao administrador.

**Contei errado e já fechei o inventário.**
Abra outro inventário e conte de novo: o ajuste novo corrige o saldo, e os dois
ficam no histórico. Não existe "desfazer" silencioso.

**Compro a dúzia de ovos, conto por unidade e a receita pede 50 g.**

No cadastro do ovo, duas linhas em *Unidades de compra*: `1 DZ = 12 UN` e
`1 UN = 50 G`. A nota entra convertida, a contagem aceita dúzia ou unidade, e a
ficha pode pedir 50 G — o sistema baixa um ovo.

⚠️ Receita em grama consome **fração de unidade**: 30 g de ovo baixam 0,6 UN. Está
certo para o custo e é estranho para quem abre a geladeira; o inventário acerta
na contagem.

**Uso só a clara numa receita e só a gema em outra.**

Cadastre **CLARA** e **GEMA** como produtos, cada um com a ficha que consome a
fração do ovo correspondente ao peso dela. Um ovo de 50 g dá 30 g de clara e
15 g de gema, então a clara leva dois terços e a gema um terço:

```
ficha da CLARA: rende 300 G, consome 6,6667 UN de ovo
ficha da GEMA:  rende 150 G, consome 3,3333 UN de ovo
                                     ─────────
             produzindo as duas:     10 ovos, que é o que se quebrou
```

⚠️ **Lance as duas produções juntas.** Quebrou dez ovos e lançou só a clara?
Ficam 3,33 ovos no sistema que não existem na geladeira. E gema que vai fora é
**perda**, com motivo — assim o desperdício aparece como perda, e não escondido
no custo de um prato.

**Trabalho em duas lojas.**
O seletor de loja fica no alto do menu. Trocar de loja recarrega a tela: tudo o
que você vê a partir dali é daquela loja.
