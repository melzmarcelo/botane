-- 183 — O código do vale com tamanho e máscara por modelo (03/12/2026).
--
-- 🔑 Pedido do dono: "no cadastro de vale, permitir o tamanho e máscara do código do vale".
-- A máscara: X = letra ou número sorteado, 9 = só número; o resto sai como está (traço, espaço, letras fixas).
-- O padrão é o de sempre, XXXX-XXXX-XXXX (12 sorteados).
--
-- 🔑 `vales.codigo_chave` = o código só com letras e números, em maiúscula. É por ela que o caixa acha o vale
-- (digita com ou sem traço, minúscula ou maiúscula), seja qual for a máscara. Única: dois modelos com máscaras
-- diferentes não podem gerar o mesmo código. Idempotente.

ALTER TABLE vale_modelos ADD COLUMN IF NOT EXISTS codigo_mascara varchar(40) NOT NULL DEFAULT 'XXXX-XXXX-XXXX';

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'ck_vale_modelos_mascara') THEN
        ALTER TABLE vale_modelos ADD CONSTRAINT ck_vale_modelos_mascara CHECK (
            length(regexp_replace(codigo_mascara, '[^X9]', '', 'g')) BETWEEN 6 AND 20);
    END IF;
END $$;

ALTER TABLE vales ADD COLUMN IF NOT EXISTS codigo_chave varchar(40)
    GENERATED ALWAYS AS (regexp_replace(upper(codigo), '[^0-9A-Z]', '', 'g')) STORED;
CREATE UNIQUE INDEX IF NOT EXISTS ux_vale_codigo_chave ON vales (codigo_chave) WHERE codigo_chave IS NOT NULL;
