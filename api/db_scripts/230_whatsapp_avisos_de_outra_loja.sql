-- 230 (16/12/2026, pedido do dono: "na filial, cadastra o número de avisos com a mesma configuração da matriz")
-- 🔑 Uma loja sem número conectado pode mandar os avisos pelos números de OUTRA loja (a Raiz pelos da Matriz).
-- ⚠️ O mesmo número da Meta não pode estar em duas lojas (o webhook decide a loja pelo phone_number_id), e copiar a
-- conexão obrigaria a redigitar o token: por isso a loja APONTA para a outra, em vez de repetir o número.
-- Os avisos (ligado, modelo, hora) continuam de cada loja; só o número por onde saem é emprestado.
-- Só cria: idempotente.
ALTER TABLE unidades ADD COLUMN IF NOT EXISTS whatsapp_avisos_de integer
    REFERENCES unidades(id) ON DELETE SET NULL;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'ck_unidades_whatsapp_avisos_de') THEN
        ALTER TABLE unidades ADD CONSTRAINT ck_unidades_whatsapp_avisos_de
            CHECK (whatsapp_avisos_de IS NULL OR whatsapp_avisos_de <> id);
    END IF;
END $$;
