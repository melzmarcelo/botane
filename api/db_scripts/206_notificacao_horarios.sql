-- 206 · Notificações da loja com HORÁRIO (11/12/2026, pedido do dono).
-- "Gostaria de enviar notificação em horario configuravel e destinatario configuravel sobre reservas do dia,
-- entregas do dia." Os destinatários já são por aviso (destinos/destinos_email, 187/201); aqui, a hora de cada aviso
-- agendado: {"resumo_reservas": "08:00", ...}. Tipo ausente = 08:00. Só acrescenta a coluna: idempotente.
ALTER TABLE loja_notificacoes ADD COLUMN IF NOT EXISTS horarios jsonb NOT NULL DEFAULT '{}'::jsonb;
