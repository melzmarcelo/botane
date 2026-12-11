-- 211 — Preferência de salão na reserva pelo app (pedido do dono, 11/12/2026):
-- "no cadastro de salão, além do nome, tem uma observação no salão. no app de reserva, ter a opção de preferência
-- de salão, que lista o salão e sua observação. não sendo obrigatório. quando lotado em reservas, não lista."
--
-- `saloes.observacao`: o que o cliente lê ("ao ar livre, aceita pet"). `reservas.id_salao_preferido`: o salão que
-- o cliente pediu — a mesa sai SÓ dele. Nulo = sem preferência (a casa escolhe, como sempre).
-- Idempotente: só acrescenta colunas.

ALTER TABLE saloes ADD COLUMN IF NOT EXISTS observacao varchar(160);
ALTER TABLE reservas ADD COLUMN IF NOT EXISTS id_salao_preferido integer REFERENCES saloes(id) ON DELETE SET NULL;
