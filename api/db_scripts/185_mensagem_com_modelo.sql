-- 185 — Cada mensagem do WhatsApp pode dizer o seu MODELO (04/12/2026).
--
-- 🔑 As notificações da loja (184) nasceram num modelo só, de texto livre, e a Meta o classificou como Marketing
-- (recusaria como Utilidade). Decisão do dono: um modelo de Utilidade POR TIPO de aviso, com o texto fixo. O aviso
-- ALERTA_LOJA continua um só (liga/desliga e número); o nome do modelo de cada mensagem vai aqui.
-- Nulo = o modelo do aviso, como sempre. Idempotente.

ALTER TABLE whatsapp_mensagens ADD COLUMN IF NOT EXISTS modelo varchar(80);
