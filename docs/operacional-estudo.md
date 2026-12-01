# Operação simples: estudo

> Pedido do dono, 01/12/2026: *"algumas pessoas do operacional vão ter acessos específicos do
> sistema. Para registrar transferências, produção, realizar ordem de compra, contagem de
> produtos no inventário… onde precisamos deixar tudo mais simples e bem fácil e com menos
> cliques e entraves."*
>
> **Etapa 1 escrita em 01/12/2026 (migração 169), ainda sem a bateria completa e fora do ar.**
> Está na branch `operacional-correcoes`. **As etapas 2 e 3 (migração 172) foram escritas no mesmo
> dia**, com as decisões recomendadas, e também falta testar tudo. A etapa 4 espera o uso da equipe.

## Como foi analisado

- **Como a equipe, no celular** (390 × 844, versão 1.3.32, base local): cinco usuários de teste
  com as chaves de uma tarefa só, mais um no papel Cozinha. Usuários desativados e papéis de
  teste apagados no fim.
- **Pelo código** das telas e das rotas das quatro tarefas.
- **No sistema real**, só leitura, loja Matriz, em 01/12/2026.
- **Não foi feito**: teste com gente da equipe, nem em aparelho de verdade. Os toques são contados
  pelo passo a passo das telas (sem contar o que se digita) e servem para comparar, não como
  medida exata.

### O que o sistema real mostra

| Tarefa (Matriz) | Uso |
|---|---|
| Contagem | nenhuma até hoje |
| Transferência entre locais | 3 em novembro |
| Perda | nenhuma em outubro e novembro |
| Agenda de produção | nada marcado de 01/11 a 05/12 |
| Produção | 2.650 registros; **os 30 últimos são todos automáticos, de vendas** |

Não dá para saber quanto disso é dificuldade da tela e quanto é acesso que ainda não foi dado.
A ordem de compra não foi medida (o conector não a lê). O sistema real já tem **duas lojas**,
então as remessas entram no desenho.

---

## Etapa 1: corrigir antes de dar os acessos

### 1.1 🔴 Ajustes mostra um local e envia outro (comprovado)

Produto com saldo em **dois ou mais locais, nenhum deles o principal da loja**. A lista passa a
ter só os locais com saldo, mas o campo guarda o principal. O navegador mostra a primeira opção,
e o valor enviado continua sendo o principal.

Teste na base local, com o envio interceptado (nada gravado): a tela mostrava
`CÂMARA FRIA F890 — 51,8 L` (local 5368) e enviou `id_local_origem: 1` (ESTOQUE SECO), onde o
produto não tinha saldo. **O resultado seria saldo negativo num local e sobra no outro, sem
nenhum aviso.**

- Testado na **transferência**. Pelo código, saída, perda, ajuste de estoque e ajuste de custo
  usam o mesmo campo (`web/app/(app)/ajustes/page.tsx:295-329`). A entrada não: ela lista todos
  os locais.
- Na Matriz o principal é RECEBIMENTO. As 3 transferências de novembro não ficaram negativas e
  não houve perda. **Saídas, ajustes, meses anteriores e a Filial não foram conferidos.**
- **Correção:** com mais de um local, o campo começa vazio e obrigatório. E o servidor avisa
  quando a quantidade é maior que o saldo do local (hoje a transferência aceita ficar negativa).

### 1.2 🔴 A chave da tarefa não basta para fazer a tarefa (comprovado)

| Acesso dado | O que acontece |
|---|---|
| Só produção (`estoque.saidas`) | **Não produz.** A tela abre com dois erros. Foto: [produção](operacional-fotos/producao-so-com-a-chave.png) |
| Produção + agenda | **Ainda não produz**: sem `fichas.visualizar`, a lista de receitas não carrega |
| Só transferência | Funciona, mas abre com erro vermelho e "Carregando…" sem fim; e não mostra onde o produto está, nem quanto tem |
| Só ordem de compra | Abre sem erro |
| Só contagem | Início e lista abrem sem erro (na base local não havia contagem aberta para testar a digitação) |

- **A produção pede quatro chaves**: `estoque.saidas`, `producao.agenda`, `fichas.visualizar` e
  `estoque.saldos`. Sem `producao.agenda`, some também, sem aviso, a conta
  "2 receitas = 130 UN" (`/producao-agenda/necessario`), que evita produzir a quantidade errada.
- ⚠️ **Dar as quatro não é uma boa saída**: `estoque.saldos` também **mostra os custos**.
- `estoque.saidas` ainda libera a "Saída" de Ajustes para quem só deveria produzir.
- O erro mostra o nome interno da chave: "Sem permissão para esta ação (estoque.saldos)".

**Correção:**
- Chave nova **`producao.registrar`**, dada na migração a quem já tem `estoque.saidas`.
- Rotas enxutas, sem custo: receitas que dá para produzir, conta da receita, onde o produto está
  e quanto tem, e os próprios lançamentos.
- A falha de uma parte da tela (o histórico, por exemplo) não derruba o resto.
- **Teste na bateria: cada tarefa feita do começo ao fim só com a chave dela.**

### 1.3 🔴 Buscar com acento não acha nada (comprovado no sistema real)

**"pão" acha 0 produtos; "pao" acha 17.** O cadastro está quase todo sem acento, e o corretor do
celular coloca o acento sozinho. As palavras também precisam estar na ordem do cadastro, e
digitar o código exato pode abrir a janela de escolha.

**Correção:** ignorar acento dos dois lados, aceitar as palavras em qualquer ordem, pôr o código
exato em primeiro. Melhora a busca de produto do sistema inteiro. A lista enquanto se digita fica
para as telas da etapa 3: nas atuais, ela mudaria o Tab (que hoje abre a janela quando há vários
resultados) e poderia escolher o primeiro sem perguntar.

### 1.4 🟠 O Início mostra pendências que não são da pessoa (comprovado)

Quem só conta vê notas a lançar, pedidos do site e fichas faltando. Foto:
[início](operacional-fotos/inicio-de-quem-conta.png). A rota `/alertas` filtra por permissão, mas
a `/inicio` não (`api/routers/inicio.py:353`). **Correção:** usar o mesmo filtro nas duas. O
quadro "A casa" também deve respeitar as permissões.

### 1.5 🟠 Correções menores (vistas no código)

- **Agenda:** "cancelar" fica ao lado de "Produzir" e cancela **sem perguntar**.
- **Produções recentes:** separar as automáticas das vendas das lançadas pela equipe.
- **Remessa:** com a outra loja selecionada, o botão de receber some sem explicação. Oferecer
  "Trocar para a Filial e receber".
- **Contagem:** quando não é cega, mostra a diferença **em reais** a quem só conta.
- **Permissões:** `estoque.inventario` diz "Contar **e fechar**", mas fechar exige
  `estoque.ajuste`.

---

## Etapa 2: tela simples

**Uma porta de entrada para a equipe, sem criar outro sistema.** As regras continuam no servidor;
muda o que a pessoa vê.

```
┌──────────────────────────────┐
│ Bom dia, Ana         Matriz  │
│ ┌────────────┐ ┌────────────┐│
│ │  PRODUZIR  │ │ TRANSFERIR ││
│ │ 3 p/ hoje  │ │ 1 a receber││
│ └────────────┘ └────────────┘│
│ ┌────────────┐ ┌────────────┐│
│ │PEDIR COMPRA│ │   CONTAR   ││
│ │ 2 pedidos  │ │ faltam 18  ││
│ └────────────┘ └────────────┘│
│ O que eu fiz hoje            │
│ 09:40 Produzi 2 receitas de… │
│                  [Desfazer]  │
└──────────────────────────────┘
```

- **Só aparecem as tarefas da pessoa**, com o que há para fazer. Quem tem uma tarefa só já entra
  nela. "Registrar perda" e "Receber nota" aparecem para quem tem a chave.
- **Ligada no papel** ("Usar a tela simples"). Quem tem vários papéis só entra nela se todos
  estiverem marcados. É só o que se vê: as permissões continuam iguais.
- **Os mesmos botões na barra de baixo** (hoje ela só tem Início, Estoque, Compras e Reservas;
  com uma tarefa só, ela nem aparece).
- **Loja:** com acesso a uma, ela já vem escolhida; com duas, o nome fica bem visível.
- **Palavras do dia a dia:** "Produzir", "De onde sai?", "Para onde vai?". Nada de "razão",
  "lançar" ou "custo provisório".

### As mesmas regras nas quatro tarefas

1. **Uma pergunta por vez**, com o botão principal fixo embaixo, sem precisar rolar.
2. **O mais usado aparece primeiro**: os itens que a pessoa ou o setor mais usam; a busca vem
   depois.
3. **O sistema preenche o que já sabe** (local, unidade, setor). Se houver dúvida, pergunta;
   **nunca escolhe um local no escuro** (ver 1.1).
4. **Vários itens, um envio só.**
5. **Número fácil**: botões − e +, teclado numérico e a unidade escrita ao lado.
6. **Uma confirmação que diz o que vai acontecer**, sem um segundo "tem certeza?". Quantidade
   fora do comum (10 vezes a de costume, por exemplo) pede atenção.
7. **Desfazer o que acabou de fazer.** Hoje todo estorno exige `estoque.ajuste`. Proposta: a
   pessoa desfaz o **próprio** lançamento por **15 minutos**, se nada dele foi usado. Continua
   sendo estorno, com registro; nada é apagado.
8. **Toque duplo ou internet ruim não duplica**: cada envio leva um identificador único, com
   índice único no banco (a regra 8 do projeto).

---

## Etapa 3: as quatro tarefas

| Exemplo | Hoje | Proposta |
|---|---:|---:|
| Transferir 5 produtos entre os mesmos locais | ≈ 39 toques | ≈ 19 |
| Registrar 1 produção | 7 a 9 toques | ≈ 4 |
| Pedir 5 itens para compra | ≈ 18 toques | ≈ 12 |
| Contar 100 produtos | ≈ 200 toques | ≈ 100 |

### Transferir

**Hoje:** Menu › Estoque › Ajustes › Transferência, **um produto por vez**; o destino se apaga a
cada envio. Entre lojas, cada produto vira **uma remessa separada**, embora o servidor já aceite
uma lista (`POST /transferencias`).

**Proposta:**
1. **Para onde vai?** Botões com os destinos mais usados, separados por loja.
2. **O que vai?** Vários produtos, cada um com o saldo e o local de onde sai. Um botão
   **Tudo** preenche o saldo inteiro (as 3 de novembro zeraram o local de origem).
3. **Conferir e transferir.** Na mesma loja, entra tudo ou nada. Para outra loja, vira **uma
   remessa** com todos os produtos.

**Receber:** botão **"Chegou tudo"**. Só quem tiver falta informa a diferença e o motivo.
Precisa de uma rota nova, em lote, para transferir dentro da mesma loja.

### Produzir

**Hoje:** a tela abre na Agenda, que está sem nada marcado, e o registro fica em outra aba.
Produto, destino, modo, quantidade, medida e observação aparecem no mesmo formulário.

**Proposta:**
1. **O que você fez?** O que está na agenda de hoje aparece primeiro; depois, as receitas do
   setor, com foto.
2. **Quanto?** Botões de ½, 1, 2 e 3 **receitas** ou "Outra quantidade", com o resultado em letra
   grande: **"2 receitas = 130 UN"**. Se a ficha tiver modos, eles viram botões com nome.
3. **Produzir.** Mostra onde o produto entra e oferece **Imprimir etiquetas**.

Se faltar insumo, avisa sem travar (produzir com saldo negativo continua permitido). Destino,
observação e consumo diferente da receita ficam em "Mudar algo". Planejar a agenda fica com quem
tem `producao.agenda`.

### Pedir compra

**Hoje:** é a mais simples das quatro. Mas, no celular, o primeiro campo fica a cerca de 600 px
do topo e o botão de enviar a 1.200 px, numa tela de 844 px. Cada item é enviado separadamente,
e, depois do primeiro, a tela troca de aba.

**Proposta:**
1. **O que está faltando?** "Você costuma pedir" e "Abaixo do mínimo" já vêm na lista (o segundo
   depende do mínimo no cadastro). A opção **"Não achei: escrever o nome"** fica à vista.
2. **Quanto?** Botões − e +, na embalagem de compra.
3. **Um envio para tudo**, com uma urgência só: Hoje, Esta semana ou Pode esperar. Observação
   por item, se precisar.

Se já houver pedido igual, avisa no item e oferece somar. **"Meus pedidos"** mostra tudo numa
lista só: esperando, aprovado, comprado ou recusado (com o motivo). Continua uma linha por item.
⚠️ O `POST /ordens-compra/lote` **soma sozinho** ao pedido igual, então só pode ser usado se
passar a respeitar a escolha da pessoa.

### Contar

**Hoje:** a tela já foi feita para o celular, grava item a item e aceita "3 UN + 948 ML". Faltam:
- **Enter grava, mas não vai para o próximo.**
- **Cada gravação devolve a contagem inteira**: 1.559 KB com 3.815 itens, cerca de 120 KB com
  300 (sem compressão).
- Se a gravação falhar, o número fica só na tela e **se perde se ela for recarregada**.
- "Não tem" e "não contei" se confundem: é preciso digitar 0.
- Contagens canceladas aparecem misturadas com as abertas.

**Proposta:**
1. As contagens **abertas** aparecem primeiro; as encerradas ficam em "Histórico". Com uma aberta
   só, entra direto nela.
2. Separada **por local**, com **Próximo** (grava e avança), **Não tem** (grava zero) e **Pular**.
3. Cada item mostra **Gravado** ou **Esperando internet**. O que não foi enviado fica no aparelho
   e sai depois. Se outra pessoa já contou o item, pergunta antes de trocar.
4. No fim, **"Terminei"** mostra os itens pulados e avisa o gestor. **Só o gestor fecha** e
   acerta o estoque, como hoje.
5. A gravação devolve só a linha e o andamento. Sugestão: contagem **cega** como padrão na tela
   simples.

---

## Etapa 4: depois que a equipe estiver usando

- **Câmera para código de barras.** O leitor atual só lê QR e não funciona no Safari do iPhone;
  para atender todos, é preciso uma biblioteca. Antes, conferir quantos produtos têm EAN.
- **QR em cada local**, para abrir a contagem ou a transferência já naquele local.
- **WhatsApp por áudio.** O assistente já registra produção depois de confirmar. Só depois que a
  produção por ele for testada pela equipe, ampliar para pedido de compra e transferência.

## Papéis sugeridos

Juntar as tarefas de cada função num papel (cada tarefa também pode ser dada sozinha):

| Papel | Chaves (depois da etapa 1) |
|---|---|
| Produção | `producao.registrar` + `etiquetas.imprimir` |
| Movimentação | `estoque.transferencias` + `estoque.transferencia_receber` |
| Pedido de compra | `compras.ordem_solicitar` |
| Contagem | `estoque.inventario` |

**Ficam com o gestor:** `estoque.saldos` (mostra custo), `estoque.ajuste`, `estoque.custo`,
`estoque.inventario_criar`, `compras.ordem_aprovar` e `fichas.custos`. Registrar perda
(`estoque.perdas`) é opcional. Quem **faz a compra**, além de pedir, precisa de
`compras.ordem_comprar`.

## Ordem de entrega

| Entrega | O que inclui | Tamanho | Migração |
|---|---|---|---|
| A | Etapa 1 (a 1.1 pode sair sozinha, na frente) | pequeno a médio | sim |
| B | Tela simples + Produzir + desfazer | médio | sim |
| C | Transferir vários + "Chegou tudo" | médio | a definir |
| D | Contar: próximo, não tem, sem internet, terminei | médio | provável |
| E | Pedir compra com um envio só + Meus pedidos | pequeno a médio | a definir |
| F | Etapa 4, conforme o uso | a definir | a definir |

Cada entrega leva junto a proteção contra envio duplicado e só sobe depois de **duas pessoas da
equipe fazerem a tarefa no próprio celular, sem ajuda**. Anotar o tempo, onde pararam e quantos
lançamentos foram desfeitos: isso mostra se ficou mais fácil. O manual da equipe ganha uma página
por tarefa.

## Decisões do dono

> Em 01/12/2026 o dono pediu para realizar o proposto; vale o recomendado em cada uma.

1. **Aparelho:** celular de cada um ou tablet compartilhado? *Recomendo o celular de cada um*,
   porque o registro já sai no nome certo. O tablet pede uma troca rápida de pessoa, com PIN.
2. **Desfazer o próprio lançamento por 15 minutos?** *Recomendo que sim.* Sem isso, todo erro de
   digitação vai para o gestor.
3. **"Realizar ordem de compra" é só pedir, ou também marcar como comprado?** *O estudo considera
   só pedir.* A aprovação continua como está.
4. **Contagem cega como padrão para a equipe?** *Recomendo que sim.*
