-- 233 — Nota lançada em parte (17/12/2026, Lote 2 da análise de agilidade, pedido do dono:
-- "destravar a operação mantendo a constância e a validação de dados").
--
-- Antes, um item sem produto vinculado barrava a nota INTEIRA: 64 notas paradas no ar em
-- 17/12/2026, e a mercadoria delas fora do estoque (de onde vinham saldos negativos e custo
-- provisório). Agora se lança o que já está vinculado e o item pendente fica na fila; quando
-- for vinculado, entra sozinho no estoque, com a data da nota.
--
-- 🔑 A marca é POR ITEM: `lancado_em` diz que AQUELE item já está no razão. É ela que impede
-- lançar o mesmo item duas vezes, e não o status da nota (que continua LANCADA).
-- Uma nota LANCADA com item não ignorado e sem `lancado_em` = lançada em parte.

ALTER TABLE nota_itens ADD COLUMN IF NOT EXISTS lancado_em timestamptz;

-- As notas já lançadas tinham TODOS os itens vinculados (a trava antiga garantia): marca os
-- itens delas com a data do lançamento. Idempotente: só preenche o que está vazio.
UPDATE nota_itens i
   SET lancado_em = coalesce(n.lancada_em, now())
  FROM notas_entrada n
 WHERE n.id = i.id_nota
   AND n.status = 'LANCADA'
   AND i.id_produto IS NOT NULL
   AND NOT i.ignorado
   AND i.lancado_em IS NULL;
