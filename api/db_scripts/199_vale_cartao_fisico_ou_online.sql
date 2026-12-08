-- 199 — O cliente escolhe o cartão do vale: físico ou online (pedido do dono, 08/12/2026):
--   "adicionar a opção na emissão do vale se o cliente quer o cartão físico ou online. Colocar esta opção no app de
--    reserva também".
-- 🔑 FISICO = a casa imprime e entrega o cartão; ONLINE = segue pelo WhatsApp (como era). NULL = vale de antes da
--    pergunta (ou cadastrado à mão), não se sabe.
-- Idempotente.

ALTER TABLE vales ADD COLUMN IF NOT EXISTS cartao text;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'vales_cartao_check') THEN
        ALTER TABLE vales ADD CONSTRAINT vales_cartao_check CHECK (cartao IN ('FISICO', 'ONLINE'));
    END IF;
END $$;
