-- 208 · Custo centralizado numa loja (11/12/2026, pedido do dono).
-- "gostaria de uma configuração na empresa para utilizar Custo centralizado em determinada loja, sendo assim, todo o
-- sistema passa a considerar o custo correto daquela loja e assim fica tudo correto mesmo sem entradas na filial."
-- Vazio = cada loja com o seu custo (o de sempre). Ver services/custo_central.py. Só acrescenta a coluna: idempotente
-- e NÃO liga nada sozinho — ligar é pela tela Empresa, com prévia, e o alinhamento vira AJUSTE_CUSTO no razão.
ALTER TABLE empresa ADD COLUMN IF NOT EXISTS custo_central_unidade int REFERENCES unidades (id);
