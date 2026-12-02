# Tarefas da equipe: o que falta para ir ao ar

> Escrito em 01/12/2026, no fechamento da sessão que fez o trabalho. O desenho e as decisões estão
> em [`operacional-estudo.md`](operacional-estudo.md); as armadilhas, em
> [`memoria/estoque.md`](memoria/estoque.md) ("Tarefas da equipe").

> **Atualização de 01/12/2026, à noite:** o dono mandou completar o que faltava e publicar **sem o
> teste com duas pessoas** (versão 1.3.33: correções, cadastro de vales e tarefas). O roteiro abaixo
> continua valendo para observar o uso. A tela Receber e a transferência entre lojas pela tela, que
> este documento lista como não testadas, agora têm teste em `verificar-tarefas.mjs`. O que segue
> sem teste: gente e aparelho de verdade, e iPhone.

## Onde está cada parte

| Parte | Migração | Onde |
|---|---|---|
| Correções (etapa 1) | 169 | commit `5e11ffa`; com os vales (170), na branch `correcoes-169` |
| Tarefas da equipe (etapas 2 e 3) | 172 | commit `bc41b6c`, na branch **`operacional-correcoes`** (worktree `D:\dsv\botane-operacional`) |
| Câmera, QR nos locais e áudio (etapa 4) | — | não começou; espera o uso da equipe |

**As tarefas estão completas**, mas o dono decidiu (01/12/2026) que elas **não entram na `main` antes
do teste com duas pessoas da equipe**.

⚠️ `D:\dsv\botane-operacional\web\node_modules` e `D:\dsv\botane-correcoes\web\node_modules` são
**junções** para a pasta principal. Antes de apagar uma worktree, remova só a junção, sem `/s`:
`cmd /c rmdir D:\dsv\botane-operacional\web\node_modules`. Apagar a pasta inteira pode levar junto
os arquivos da principal. A worktree `botane-correcoes` pode ter outra em `.tmp\ctrl\web\node_modules`.

## O que foi testado

Sempre num banco separado, sem dado real, na base `cb84b3e` (**sem os vales**):

- **API:** 23 suítes, 1.529 checagens, 0 falhas (`smoke_tarefas` 87, `smoke_operacional` 70).
- **Tipos:** `tsc` sem erro.
- **Navegador:** `verificar-tarefas` 62/62 no tamanho de celular (390 × 844), com queda de
  internet e conflito de contagem simulados, e `verificar-operacional` 25/25.

**Não foi testado:**

- gente da equipe, aparelho de verdade e teclado de celular;
- iPhone (Safari): tudo rodou no Chrome;
- internet ruim de verdade (o teste corta o pedido, não simula lentidão);
- **a tela Receber:** só a rota tem teste; nenhum roteiro toca em "Chegou tudo" ou "Faltou algo";
- **a transferência para outra loja pela tela** (a rota tem teste);
- a 172 sobre base com dado e as ordens com a 170 e a 171;
- tarefas e vales juntos, e a bateria completa;
- `limpar_dados` (ver o fim).

## Roteiro do teste com duas pessoas

**Quem:** uma pessoa da produção e uma do estoque, cada uma no **próprio celular**. Se der, um
Android e um iPhone.

**Onde:** ⚠️ **não no sistema no ar**, porque tudo o que se lança ali mexe no estoque de verdade.
Use uma cópia de teste na rede da casa, com banco separado e dados fictícios. Um usuário por
pessoa, só com papéis "Equipe: …", uma contagem aberta e uma linha na agenda do dia.
⚠️ Pelo IP da rede não há HTTPS, e o navegador do celular pode se comportar diferente do ar. O
envio já prevê isso: sem `randomUUID`, a chave é criada de outro jeito.

**Como:** entregue o celular e diga só o que fazer, **sem ensinar o caminho**. Não ajude antes de
dois minutos parados. Anote o tempo, onde parou, o que perguntou e o que fez errado.

| # | Peça assim | Quem | Passou se |
|---|---|---|---|
| 1 | "Entre no sistema." | as duas | chegou às tarefas sozinha |
| 2 | "Você fez duas receitas de [preparo]. Registre." | produção | conferiu "2 receitas = …" antes de tocar em Produzir |
| 3 | "Faça o que está marcado para hoje, mas saiu 10 a menos." | produção | abriu pela agenda e mudou a quantidade |
| 4 | "Você errou a última. Desfaça." | produção | achou o Desfazer |
| 5 | "Leve 2 kg de [produto em dois locais] para [local]." | estoque | respondeu **de onde sai** com o local certo |
| 6 | "Leve estes três produtos para [local]." | estoque | fez num envio só |
| 7 | "Acabaram estes dois e falta um pano de prato. É para hoje." | as duas | enviou tudo junto e escreveu o item fora do cadastro |
| 8 | "Seu pedido foi aprovado?" | as duas | achou Meus pedidos |
| 9 | "Conte esta prateleira." Um produto não tem e outro fica para depois. | as duas | usou **Não tem** e **Pular** sem trocar um pelo outro |
| 10 | No meio do 9, **desligue a internet** do celular por dois itens e ligue de novo. | as duas | continuou contando e viu "Tudo gravado" depois |
| 11 | As duas contam **o mesmo item** com números diferentes. | as duas | a segunda entendeu a pergunta e escolheu |
| 12 | "Terminou? Avise." | as duas | tocou em Terminei, e o gestor viu o aviso |

**Aprova** se:

- as duas completam as tarefas sem ajuda (uma dúvida rápida tudo bem);
- **nenhuma** transferência sai do local errado;
- **ninguém** grava zero querendo pular, nem o contrário;
- nada é lançado duas vezes e nenhum número se perde no passo 10.

Os três últimos são **impeditivos**: basta um caso para voltar e corrigir. Depois, com uma segunda
loja na base de teste, faça também **Receber** ("Chegou tudo" e "Faltou algo").

## Como levar para a `main` depois do teste

1. Na worktree das tarefas, com a `main` já contendo a `correcoes-169`: `git merge main`. O commit
   das correções (`5e11ffa`) é o mesmo dos dois lados e não entra duas vezes.
2. **Atenção aos arquivos que os vales também mudam:** `MODULOS.md`, `api/main.py`,
   `api/limpar_dados.py`, `web/lib/menu.ts` e `web/scripts/verificar.mjs`. Nas listas, fique com os
   dois lados. Em `docs/memoria/` e `verificar-operacional.mjs`, o lado da `main` é o mais novo.
   ⚠️ Junção sem conflito não prova nada: compare a lista de arquivos dos dois lados.
3. Repita as suítes das tarefas, das correções e dos vales em banco separado. Teste a 172 com dado,
   depois de 169 + 170 e de 169 + 170 + 171. Teste o **menu do Portal com a tela simples**.
4. Backup, bateria completa (API e navegador) e só então `promover.ps1`.

⚠️ **O `/saude` mostra a migração de MAIOR NOME, não a última aplicada.** Para saber se uma rodou,
consulte `schema_migrations` ou o log `[db_updater] aplicado: …`.

## Os riscos da 172

- **Ela cria quatro papéis:** "Equipe: Produção", "Equipe: Movimentação", "Equipe: Pedido de compra"
  e "Equipe: Contagem". Já nascem com "Usar a tela simples", podem ser editados e não são dados a
  ninguém. Com o nome já usado pela casa, a migração não muda o papel.
- 🔴 **Não editar a 172 depois de publicada.** Com o arquivo mudado, o `db_updater` a aplica de novo
  e **recria os papéis "Equipe: …" que a casa apagou ou renomeou**. O mesmo vale para a 169, que
  devolveria `producao.registrar` a um papel do qual a casa tirou a chave. Correção é migração nova.
- **`smoke_tarefas` (seção 2) espera os quatro papéis** com as chaves originais. Se a casa apagar um
  deles ou tirar uma chave na base local, a suíte falha sem haver defeito.
- **A tela simples só vale quando TODOS os papéis da pessoa têm a marca.** Um papel comum junto traz
  a tela completa. Não é permissão: quem barra é a rota.
- **Os papéis "Equipe: …" não recebem `vales.*`.** Se algum deve ter, quem decide é o dono.
- **O desfazer abre uma exceção ao `estoque.ajuste`.** As travas estão na memória de Estoque, e
  mudar qualquer uma pede rever `smoke_tarefas`, seções 5, 7, 8 e 12.
- **Voltar o código não desfaz a 172.** As tabelas e a coluna ficam no banco; o código anterior as
  ignora, mas os papéis continuam aparecendo na tela de Papéis.

## Pendências que não são deste trabalho

- **`limpar_dados.py` se recusa a rodar:** faltam na lista `cardapio_excecoes`, `contas_fixas`,
  `contas_pagar`, `ordem_compra_itens`, `precificacao_linhas`, `recebimentos` e `venda_pagamentos`
  (migrações 105 a 167). O dono precisa decidir o que sai e o que fica. A 172 já inclui
  `tarefa_envios` e `inventario_terminos`, mas a limpeza não foi testada.
- **CMV da base local:** a bateria de 01/12/2026 deixou R$ 348,00 de diferença em 4 produtos de
  teste (58030, 58117, 58121 e 58129). Sem acerto, `smoke_ajustes` e `smoke_cmv` devem falhar na
  próxima. Não é do sistema no ar.
- **Suítes com a porta fixa:** a maioria das suítes da API e alguns roteiros do navegador apontam
  direto para a 9200 e ignoram `BOTANE_API`. Para testar isolado, rode cópias com o endereço
  trocado e bloqueie qualquer outro banco. ⚠️ A variável do banco é **`DB_DATABASE`**: com
  `DB_NAME`, ela é ignorada sem erro e a suíte grava no `botane_db`.
- **Chrome isolado:** `--host-rules` não bloqueia endereço numérico. O que funcionou foi
  `--proxy-server` num proxy morto, com `--proxy-bypass-list="<-loopback>;…"`, provado antes do
  primeiro roteiro.
