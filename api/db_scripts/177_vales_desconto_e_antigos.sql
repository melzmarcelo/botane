-- 177 — Vales: o DESCONTO no modelo (vale de R$ 100, pague R$ 90) e o cadastro dos vales ANTIGOS
-- (os códigos gerados antes do sistema). Idempotente. Colunas novas (nulas ou com padrão), duas checagens
-- trocadas e uma permissão: não reescreve dado.
--
-- 🔑 **Pedido do dono (02/12/2026):** *"por ter a opção com desconto, exemplo, vale-presente de 100 reais,
-- mas pague 90,00, ou percentual. Opção para cadastrar os códigos já gerados anteriormente."*

-- ---------------------------------------------------------------------------------------------- desconto
-- O desconto vale para todos os valores do modelo: em % (10% → 100 paga 90, 50 paga 45) ou em reais
-- (R$ 10 → 100 paga 90, 50 paga 40). Promoção com prazo é um modelo próprio, com a vigência dele.
ALTER TABLE vale_modelos ADD COLUMN IF NOT EXISTS desconto_tipo varchar(10);
ALTER TABLE vale_modelos ADD COLUMN IF NOT EXISTS desconto numeric(12,2);
ALTER TABLE vale_modelos DROP CONSTRAINT IF EXISTS ck_vale_modelo_desconto;
ALTER TABLE vale_modelos ADD CONSTRAINT ck_vale_modelo_desconto CHECK (
    (desconto_tipo IS NULL AND desconto IS NULL)
    OR (desconto_tipo = 'PERCENTUAL' AND desconto > 0 AND desconto < 100)
    OR (desconto_tipo = 'VALOR' AND desconto > 0));

-- 🔑 O preço que o cliente paga, COPIADO do modelo no pedido (como a validade em meses): mudar o desconto
-- depois não muda o que foi combinado. Nulo = sem desconto (paga o valor). É o que a confirmação sugere
-- como valor pago e o que vai no Pix do site.
ALTER TABLE vales ADD COLUMN IF NOT EXISTS preco numeric(12,2);
ALTER TABLE vales DROP CONSTRAINT IF EXISTS ck_vale_preco;
ALTER TABLE vales ADD CONSTRAINT ck_vale_preco CHECK (preco IS NULL OR (preco > 0 AND preco <= valor));

-- ------------------------------------------------------------------------------------------ vales antigos
-- O vale vendido antes do sistema, com o código que o cliente já tem na mão. Nasce ATIVO (já foi pago),
-- com a forma 'ANTERIOR' e a data em que foi vendido. ⚠️ O código é o de lá: pode não ter o formato
-- XXXX-XXXX-XXXX (o caixa digita do mesmo jeito; a busca ignora traço e espaço).
ALTER TABLE vales ADD COLUMN IF NOT EXISTS vendido_em date;

ALTER TABLE vales DROP CONSTRAINT IF EXISTS ck_vale_forma;
ALTER TABLE vales ADD CONSTRAINT ck_vale_forma
    CHECK (forma_pagamento IN ('PIX', 'DINHEIRO', 'CREDITO', 'DEBITO', 'PDV', 'ANTERIOR'));

ALTER TABLE vales DROP CONSTRAINT IF EXISTS ck_vale_origem;
ALTER TABLE vales ADD CONSTRAINT ck_vale_origem CHECK (origem IN ('BALCAO', 'SITE', 'ANTIGO'));
ALTER TABLE vales DROP CONSTRAINT IF EXISTS ck_vale_autor;
ALTER TABLE vales ADD CONSTRAINT ck_vale_autor CHECK (
    (origem IN ('BALCAO', 'ANTIGO') AND criado_por IS NOT NULL)
    OR (origem = 'SITE' AND comprador IS NOT NULL AND telefone IS NOT NULL));
-- O antigo diz quando foi vendido; os outros, não (a data é a do pedido).
ALTER TABLE vales DROP CONSTRAINT IF EXISTS ck_vale_antigo;
ALTER TABLE vales ADD CONSTRAINT ck_vale_antigo CHECK (
    (origem = 'ANTIGO') = (vendido_em IS NOT NULL AND forma_pagamento = 'ANTERIOR'));

-- ⚠️ Cadastrar um vale antigo é criar crédito com o cliente sem dinheiro entrando agora: chave À PARTE,
-- só Administrador e Gerente.
INSERT INTO permissoes (chave, modulo, descricao, ordem) VALUES
    ('vales.antigos', 'Portal de Clientes', 'Cadastrar os vales vendidos antes do sistema (com o código que o cliente já tem)', 706)
ON CONFLICT (chave) DO UPDATE
    SET modulo = EXCLUDED.modulo, descricao = EXCLUDED.descricao, ordem = EXCLUDED.ordem;

INSERT INTO papel_permissoes (id_papel, chave)
SELECT p.id, 'vales.antigos'
  FROM papeis p
 WHERE p.sistema AND p.nome IN ('Administrador', 'Gerente')
ON CONFLICT DO NOTHING;
