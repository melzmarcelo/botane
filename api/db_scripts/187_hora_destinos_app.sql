-- 187 — Três pedidos do dono de 05/12/2026, num script só. Idempotente.
--
-- 1. "Alterar a data de envio de aniversários, está de madrugada, colocar configurável": a HORA a partir da qual os
--    avisos de DATA (aniversário, prêmio vencendo) saem no dia. Nulo = o padrão do aviso (09:00).
-- 2. "Configurar para cada notificação da casa poder ir para um número diferente": para cada tipo de aviso, QUAIS dos
--    telefones da loja recebem — {"reserva_nova": ["47999990001"], ...}. Tipo sem entrada = todos os telefones.
-- 3. "Faz o app de reserva configurável pelo cliente por dentro do sistema": a configuração do app (site) de cada loja.

ALTER TABLE whatsapp_avisos ADD COLUMN IF NOT EXISTS hora_envio time;

ALTER TABLE loja_notificacoes ADD COLUMN IF NOT EXISTS destinos jsonb NOT NULL DEFAULT '{}'::jsonb;

CREATE TABLE IF NOT EXISTS site_config (
    id_unidade     integer PRIMARY KEY REFERENCES unidades(id),
    config         jsonb NOT NULL DEFAULT '{}'::jsonb,
    atualizado_em  timestamptz NOT NULL DEFAULT now(),
    atualizado_por integer REFERENCES usuarios(id)
);
