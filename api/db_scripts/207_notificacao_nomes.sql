-- 207 · Notificações da loja: o NOME de cada contato (11/12/2026, pedido do dono).
-- "Hoje colocamos o numero, poderia colocar o nome vinculado ao contato para ficar mais facil."
-- {"47999990001": "Marcelo", "gerencia@x.com.br": "Gerência"} — a chave é o telefone só com dígitos ou o e-mail em
-- minúsculas, como em telefones/emails. Só acrescenta a coluna: idempotente.
ALTER TABLE loja_notificacoes ADD COLUMN IF NOT EXISTS nomes jsonb NOT NULL DEFAULT '{}'::jsonb;
