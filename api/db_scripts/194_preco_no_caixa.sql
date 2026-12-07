-- 194 — Produto com o valor informado pelo caixa (pedido do dono, 07/12/2026):
--   "tem alguns produtos configurados no PDV para solicitar o valor na hora, exemplo, vale-presente,
--    taxa de entrega e outros … para estes, não precisamos ter o valor, mas sim a indicação que será
--    informado pelo caixa".
--
-- 🔑 Marcação MANUAL no cadastro. A tabela de preço do PDV devolve 0 para esses itens, e o Botané
-- não sabe ler do PDV se o item pede o valor na hora (o cadastro de lá não foi lido ainda).
-- ⚠️ Não apaga o preço gravado: o histórico fica, e desmarcar volta a valer o que estava.
-- Idempotente.

ALTER TABLE produtos ADD COLUMN IF NOT EXISTS preco_no_caixa boolean NOT NULL DEFAULT false;
