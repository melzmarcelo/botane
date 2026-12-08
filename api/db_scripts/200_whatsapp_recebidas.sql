-- 200 — O que os clientes escrevem no número de avisos (pedido do dono, 08/12/2026):
--   "quando o cliente manda uma mensagem para o número de aviso, a gente responde para entrar em contato com o outro
--    número. a gente consegue ver esta mensagem?" → "pode fazer".
-- 🔑 Antes só a resposta automática ficava em whatsapp_mensagens; o texto do cliente se perdia.
-- 🔑 Áudio, foto, documento: só o TIPO (o arquivo fica na Meta). A idempotência é do banco: id_meta único
--    (a Meta reentrega o mesmo webhook).
-- Idempotente.

CREATE TABLE IF NOT EXISTS whatsapp_recebidas (
    id          bigserial PRIMARY KEY,
    id_unidade  integer NOT NULL REFERENCES unidades(id),
    id_whatsapp integer REFERENCES unidade_whatsapps(id) ON DELETE SET NULL,
    telefone    text NOT NULL,
    tipo        text NOT NULL,
    texto       text,
    id_meta     text NOT NULL,
    recebida_em timestamptz NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX IF NOT EXISTS whatsapp_recebidas_id_meta ON whatsapp_recebidas (id_meta);
CREATE INDEX IF NOT EXISTS whatsapp_recebidas_loja ON whatsapp_recebidas (id_unidade, recebida_em DESC);
