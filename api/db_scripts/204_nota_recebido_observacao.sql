-- 204 · Observação do recebimento da nota (11/12/2026, pedido do dono).
-- "Quando pedir o nome de quem recebeu, na mesma tela, colocar um campo observação, não obrigatório".
-- Só acrescenta a coluna (nula): idempotente, não reescreve dado.
ALTER TABLE notas_entrada ADD COLUMN IF NOT EXISTS recebido_observacao text;
