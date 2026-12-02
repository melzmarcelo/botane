-- 173 — Vales: o pagamento feito no PDV, com o número do cupom; quem presenteia, opcional.
-- Idempotente. Uma coluna nova (nula), a troca de uma checagem e um NOT NULL a menos: não reescreve dado.
--
-- 🔑 **Pedido do dono (02/12/2026):** no balcão, o vale é vendido no PDV como o produto
-- VALE-PRESENTE; depois de pago, o caixa emite no Botané com a forma "PDV" e, se quiser, o número
-- do cupom. ⚠️ O cupom é só referência para conferir com o PDV: não é obrigatório nem único (um
-- cupom pode ter vários vales).

ALTER TABLE vales ADD COLUMN IF NOT EXISTS cupom varchar(30);

-- A checagem da forma nasceu sem nome na 171 (o Postgres a chamou `vales_forma_pagamento_check`).
ALTER TABLE vales DROP CONSTRAINT IF EXISTS vales_forma_pagamento_check;
ALTER TABLE vales DROP CONSTRAINT IF EXISTS ck_vale_forma;
ALTER TABLE vales ADD CONSTRAINT ck_vale_forma
    CHECK (forma_pagamento IN ('PIX', 'DINHEIRO', 'CREDITO', 'DEBITO', 'PDV'));

-- O cupom só existe com a forma PDV.
ALTER TABLE vales DROP CONSTRAINT IF EXISTS ck_vale_cupom;
ALTER TABLE vales ADD CONSTRAINT ck_vale_cupom CHECK (cupom IS NULL OR forma_pagamento = 'PDV');

-- Quem presenteia passa a ser opcional (pedido do dono, 02/12/2026): no balcão, nem sempre se pergunta.
ALTER TABLE vales ALTER COLUMN presenteia DROP NOT NULL;

UPDATE permissoes SET descricao = 'Emitir, imprimir (também os cartões em branco), ver o código e cancelar vales ainda não pagos'
 WHERE chave = 'vales.emitir';
