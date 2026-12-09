# De quem é a tela — loja, empresa ou rede (análise de 09/12/2026)

> Pedido do dono: *"Hoje temos 2 lojas em produção, a seleção e a verificação de qual empresa está posicionado não
> é muito visível, assim como não sabemos bem quais telas são pela empresa toda ou pela loja. … nas telas de dados
> que podem ser unificados, como métrica do app, poderia ter uma opção para verificar por loja ou da rede, e até
> verificar da loja que não está posicionado. Talvez outras telas tenham isto também … analisar como melhor fazer."*

## 1. Como funciona hoje (o que a análise achou)

- **Uma loja por vez, para o sistema inteiro.** O seletor do topo grava a loja no navegador, todo pedido à API vai
  com o cabeçalho `X-Unidade`, e a API resolve a loja num lugar só (`seguranca.unidade_atual`), conferindo se a
  pessoa enxerga aquela loja. 33 dos 65 grupos de rotas da API trabalham assim.
- **O que é da empresa não tem loja**: produto, ficha, fornecedor/pessoa, categoria, usuário, papel. Isso é decisão
  do plano da segunda loja (`docs/segunda-loja.md`, 2.7) e está certo.
- **Há telas que já mostram a rede sem dizer**: a base de **Clientes** e o **Painel de clientes** (cliente único por
  telefone desde a migração 087), a **Auditoria** (não filtra por loja) e a **configuração da Fidelidade** (uma para
  a rede). Quem está "na Raiz" e abre Clientes vê os clientes das duas lojas — e nada na tela avisava.
- **Telas mistas**: Produtos (cadastro da empresa, mas saldo, custo e preço da loja) e Fichas (receita única, custo
  calculado com os preços da loja).
- **Visão de rede só onde foi construída**: menu Rede (Visão geral, Estoque, Vendas) e o CMV (escolha loja/empresa
  na própria tela).
- **O seletor era pequeno**: uma etiqueta de 180 px no canto direito, sem rótulo, igual em todas as lojas.

## 2. O que entrou agora (1.3.71)

1. **A faixa no topo de cada tela** (`components/faixa-escopo.tsx`, regra em `web/lib/escopo.ts`), só para quem
   enxerga mais de uma loja:
   - **● Loja Matriz** — "os dados desta tela são só desta loja", com **trocar** (abre o seletor);
   - **▣ Empresa** — "cadastro único, vale para todas as lojas" (e a nota das mistas);
   - **◎ Rede — todas as lojas** (Rede, Clientes, Auditoria, configuração da Fidelidade);
   - nas telas com escolha própria, segue a escolha da tela ("o seletor continua em Matriz").
   Telas pessoais (perfil, senha, meu consumo, ajuda) ficam sem faixa.
2. **Cada loja tem uma cor**: verde para a matriz, azul para a segunda, âmbar e roxo para as seguintes. A etiqueta do
   topo ganhou o rótulo "Loja", borda grossa e a cor da loja; a faixa usa a mesma cor. Trocar de loja muda a cor da
   tela — dá para perceber sem ler.
3. **"Ver: Matriz · Raiz · Rede" nas Métricas do app**: outra loja ou a rede inteira **sem trocar o seletor**. Na rede,
   o quadro **Por loja** compara as lojas; o visitante que usou as duas conta uma vez só; o relatório (Imprimir) leva
   a mesma escolha. A escolha fica no endereço (`?lojas=todas`).
4. **A peça reaproveitável**: na API, `seguranca.lojas_da_consulta(cur, ctx, lojas)` (o `?lojas=`: vazio, `todas` ou
   ids, cada loja conferida no acesso da pessoa); no front, `components/escolha-de-lojas.tsx`. Levar outra tela para
   a escolha é trocar o `id_unidade` do serviço por uma lista e pôr o componente na tela.
   ⚠️ **Só para CONSULTA.** Gravar continua sempre na loja do seletor.

## 3. A classificação de cada tela

| Abrangência | Telas |
|---|---|
| **Empresa** (cadastro único) | Produtos*, Fichas técnicas*, Pessoas, Tabelas de apoio (os locais são da loja), Usuários, Papéis, Empresa, Lojas, Liberação de telas |
| **Rede** (todas as lojas) | Rede ▸ Visão geral, Estoque e Vendas; Clientes, Painel de clientes e Importar clientes; Auditoria; Fidelidade ▸ Configuração |
| **Escolha na própria tela** | Métricas do app (loja, outra loja ou rede); CMV (loja ou empresa); Notificações (a loja no topo da tela) |
| **Loja** (a do seletor) | todas as outras: Início, Compras, Vendas, Estoque, Produção, Inventário, Gôndolas, Patrimônio, Financeiro, Precificação, Reservas, Fidelidade (painel, códigos, prêmios), Vales, Catálogos, Cardápio Vivo, Pedidos, Etiquetas, Relatórios, Estúdio BI, Integrações, Tarefas |
| Pessoal (sem faixa) | Perfil, Trocar senha, Meu consumo, Ajuda |

\* mistas: o cadastro é da empresa, mas saldo, custo e preço mostrados são da loja do seletor.

## 4. Próxima etapa proposta — onde mais vale o "Ver: loja · outra · rede"

Critério: tela de **consulta**, com dado por loja que **faz sentido somar ou comparar**. Operação do dia (lançar nota,
contar inventário, produzir, ajustar, transferir, tarefas) continua só pela loja do seletor — misturar lojas ali é
convite a gravar no lugar errado.

| Prioridade | Tela | Observação |
|---|---|---|
| ✅ 1.3.72 | **Reservas ▸ Painel** | indicadores por período; soma direta; quadro "Por loja" na rede |
| ✅ 1.3.72 | **Vales ▸ Emissão** (lista e relatório) | a lista mostra outra loja ou a rede, com a loja na capa; confirmar, cobrar, enviar, ver o código e cancelar agem na loja DO VALE (`_loja_do_vale`); emitir e cadastrar antigo seguem na loja do seletor; relatório com coluna Loja na rede |
| ✅ 1.3.72 | **Vales ▸ Uso** (saldos e baixas) | ficou da loja: o uso é por código e o vale vale em todas; a faixa avisa que a baixa fica registrada nesta loja |
| ✅ 1.3.72 | **Pedidos ▸ Lista** (histórico) | coluna Loja na rede; abrir e agir num pedido usa a loja DO PEDIDO (`_loja_do_pedido`); relatório com a mesma escolha; o Painel (operação ao vivo) fica por loja |
| ✅ 1.3.72 | **Fidelidade ▸ Painel** | abre na REDE, como sempre (`padraoRede`); números e gráficos de uma loja só por escolha; quadro "Por loja"; a lista de participantes segue da rede |
| ✅ 1.3.74 | **Vendas ▸ Painel** | o painel completo de outra loja; na rede, soma com quadro "Por loja" e SEM formas de pagamento e conferência com o PDV (são de cada loja) |
| ✅ 1.3.74 | **Financeiro ▸ Painel, Fluxo e Contas a pagar** | painel e fluxo com "Por loja"; o fluxo da rede é o fluxo DE CADA loja (taxas, previsão e fixas dela) somado dia a dia (`fluxo_caixa.fluxo_das_lojas`); Contas a pagar de outra loja é SÓ PARA VER — pagar, lançar e estornar seguem na loja do seletor (`_travar`), a tela esconde as ações |
| ✅ 1.3.74 | **Etiquetas ▸ Painel de validades**, **Patrimônio** (lista e valor) | etiquetas: coluna Loja e as ações agem na loja DA etiqueta (como pelo QR); patrimônio: lista só para ver (o bem de outra loja aparece sem link — a ficha segue na loja do seletor; a regra em `escopo.ts` é `exato` para não descer às subpáginas); valor com "Por loja" |
| ✅ 1.3.76 | **CMV** | o "Escopo" (esta loja / empresa) virou a escolha de lojas; a conta e a Quebra somam a rede (com "Por loja": receita, CMV real e food cost de cada uma, refeito dos totais dela); ABC, margem, movimentação, preços e memória são de uma loja só — mostram a outra loja e, na rede, dizem que não somam (API 422 `_uma_loja`); relatório com a mesma escolha; `?escopo=` segue aceito (conector, endereço salvo) |
| ✅ 1.3.76 | **Reservas ▸ Agenda** | a agenda (dia e mês) de outra loja, SÓ PARA VER: sem Nova reserva, alterar, situação nem exceção do dia, com aviso de trocar o seletor; sem a opção Rede (`comRede={false}`; API 422); a folha do dia imprime a da loja escolhida |
