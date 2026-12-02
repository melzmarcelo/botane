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

-- Venda pelo WhatsApp (pedido do dono, 02/12/2026): a conversa é no celular da loja, e o sistema só
-- entrega o PDF ao compartilhar do aparelho. O telefone é opcional, e o envio fica registrado (quem e
-- quando). ⚠️ "Enviado" quer dizer que a pessoa compartilhou: o sistema não vê a entrega.
ALTER TABLE vales ADD COLUMN IF NOT EXISTS telefone varchar(20);
ALTER TABLE vales ADD COLUMN IF NOT EXISTS enviado_em timestamptz;
ALTER TABLE vales ADD COLUMN IF NOT EXISTS enviado_por integer REFERENCES usuarios(id);

UPDATE permissoes SET descricao = 'Emitir, imprimir (também os cartões em branco), enviar pelo WhatsApp e cancelar vales ainda não pagos'
 WHERE chave = 'vales.emitir';

-- 🔑 Ver o código inteiro na tela é chave À PARTE (pedido do dono, 02/12/2026): é o que o caixa
-- copia no cartão escrito à mão, e quem o tem gasta o vale. Nasce com os mesmos papéis que emitem;
-- a casa tira de quem não deve ver, em Permissões.
INSERT INTO permissoes (chave, modulo, descricao, ordem) VALUES
    ('vales.ver_codigo', 'Portal de Clientes', 'Ver o código inteiro do vale pago (para escrever no cartão à mão)', 700)
ON CONFLICT (chave) DO UPDATE
    SET modulo = EXCLUDED.modulo, descricao = EXCLUDED.descricao, ordem = EXCLUDED.ordem;

INSERT INTO papel_permissoes (id_papel, chave)
SELECT p.id, 'vales.ver_codigo'
  FROM papeis p
 WHERE p.sistema AND p.nome IN ('Administrador', 'Gerente', 'Salão')
ON CONFLICT DO NOTHING;
