# Orçamento → pedido → pagamento → ordem de serviço → entrega — estudo

🔑 **Pedido do dono (14/12/2026):** melhorar o processo de pedidos — manter o pedido pelo app (Pix com
comprovante), tela de pedidos com filtros e visualização completa, **digitar pedidos novos** na tela,
**pagamento configurável** (Pix com comprovante no app; outras formas no combinado pelo WhatsApp), **X no
pedido e X na entrega** com o entregue condicionado ao restante, **contas a receber** baixado no dia da
entrega, **ordem de serviço** gerada após o pagamento, indo aos setores, **tela de OS** por calendário e
**agrupada por produto** (duas OS com o mesmo produto = produz uma vez) com **checklist**, OS finalizada →
pedido **aguardando entrega**, relatórios (lista e individual), avisos à equipe. Em seguida: uma **etapa de
orçamento** antes do pedido (WhatsApp): proposta, PDF ao cliente, ajustes em versões até aprovar e virar pedido.

Protótipo e análise (canvas privado): https://claude.ai/artifact/SKGprWiQWNgSF6GEyy7tw2 — fontes em
`.analise/prototipo-pedidos/project/` (fora do versionamento). Modelo de OS impresso do dono:
`Downloads\OS_Denis_17-12 (2).pdf` (uma folha, blocos por setor com caixa de marcar, pago/forma, endereço,
observações, responsável / conferido por / hora de saída).

## 0. O que o dono decidiu (14/12/2026) — manda sobre o resto

| # | Pergunta | Decisão |
|---|---|---|
| 1 | Contas a receber | **Caminho B**: um título a receber por parcela do pedido (o pago já nasce baixado, com data, forma e comprovante; o da entrega vence no dia e é baixado ao entregar). Pede um **contas a receber geral**, novo — o `/receber` de hoje é só o consumo da equipe |
| 2 | Quando a OS nasce | **Com o sinal**: na confirmação do pagamento no pedido, que já pode ser a do sinal |
| 3 | % do sinal | **Fica para escolher** em cada pedido (sem padrão obrigatório) |
| 4 | OS por pedido ou por setor | **Como o modelo: uma única OS por pedido**, com blocos por setor |
| 5 | Checklist lança produção no estoque? | **Não, por enquanto só o checklist** |
| 6 | Faturado (empresa paga depois, título com vencimento futuro, não trava o entregue) | **Sim, já** (14/12, depois de explicado) |
| 7 | Liberar sem pagamento | **Só gerente** (com justificativa no histórico) |
| 8 | Validade do orçamento | **Configurável no orçamento, não obrigatória** |
| 9 | Aprovação do orçamento | **Pela conversa: o usuário aponta** que foi aprovado (sem link de aprovação para o cliente) |
| 10 | Item livre no orçamento (fora do catálogo, preço digitado) | **Sim** |
| 11 | Valores na OS impressa | **Não** (14/12, pedido do dono): a OS impressa sai **sem nenhum valor monetário** — nem preço, nem total, nem quanto receber. Fica só a SITUAÇÃO do pagamento (ex.: "restante na retirada"), para quem entrega saber que há o que receber; o valor está no pedido |

## 1. Ordem de construção

**Etapa 1 construída em 14/12/2026** (migração 215, 1.3.111): orçamentos com versões/PDF/aprovação e o pedido digitado
(ver `docs/memoria/catalogos.md`). Filtros por canal/origem, detalhe ampliado e relatório individual entram com a etapa 2.

**Etapa 2 construída em 14/12/2026** (migração 217, 1.3.114): contas a receber geral, título por parcela, fase
"aguardando pagamento", entregue só recebendo o restante (o faturado não trava), liberar sem pagamento só gerente
(ver `docs/memoria/financeiro.md` e `catalogos.md`). ⚠️ As situações "em produção" e "aguardando entrega" ficam para a
etapa 3 (dependem da OS). Títulos no fluxo de caixa: feito na 1.3.117 (14/12) — em aberto como previsão; o de pedido só até ir para o PDV.

**Etapa 3 construída em 14/12/2026** (migração 218, 1.3.115): a OS nasce com o pagamento (ou na confirmação, quando
nada se paga antes; ou quando o gerente libera), uma por pedido com blocos por setor, checklist que não mexe no
estoque, PDF no modelo do dono sem valores (inteiro ou por setor), cronograma por calendário e por produto, e as fases
"em produção" / "aguardando entrega" (ver `docs/memoria/catalogos.md`). Próxima: etapa 4 (avisos, capacidade,
recorrência, entrega).

**Etapa 4 construída em 14/12/2026** (migração 219, 1.3.116): saiu para entrega (quem leva, hora, fase própria),
repetir pedido, capacidade do dia por produto (avisa, não trava), avisos à equipe (OS nova, pedido pronto, OS
atrasada, a receber hoje) e ao cliente (pagamento recebido, pronto para retirar, saiu para entrega). ⚠️ Os modelos
de WhatsApp novos dependem de aprovação na Meta. Ficou de fora: OS revisada. O cancelamento com sinal pago virou
**crédito no próximo pedido** (decisão do dono, 14/12/2026; migração 220, 1.3.119) — ver `docs/memoria/catalogos.md`.


1. Tela de pedidos (filtros, detalhe completo, pedido digitado, relatórios) e **orçamentos** (versões, PDF,
   aprovado vira pedido).
2. Pagamento por parcela, situações novas (aguardando pagamento, em produção, aguardando entrega), trava do
   entregue, contas a receber geral.
3. OS: geração no pagamento, impressão (modelo do dono), cronograma por calendário e por produto, checklist.
4. Avisos à equipe e ao cliente, capacidade do dia, recorrência, entrega.

⚠️ Restrições que vêm de antes: **o pedido NÃO vira venda** (lançado no PDV, decisão de 28/09) — o título a
receber controla o recebimento e não pode contar a venda de novo no CMV. Preço do SERVIDOR, idempotência pelo
banco, dinheiro em `numeric`.
