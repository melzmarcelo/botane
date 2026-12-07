-- 195 — O histórico de acessos ao app LIGADO ao cliente (pedido do dono, 07/12/2026):
--   "podemos até ligar as métricas ao usuário. Exemplo, histórico de acessos…"
--
-- 🔑 As métricas (192) seguem anônimas: `app_eventos.visitante` é um id aleatório do navegador. Esta tabela só diz
-- QUAL cliente se identificou naquele navegador — e o histórico dele são os eventos desses visitantes.
-- 🔑 **Só com consentimento**: o vínculo nasce apenas para quem aceitou o termo na versão que inclui o histórico de
-- acessos (`termo_consentimento.VERSAO` "2026-12-07"). Quem não aceitou continua anônimo.
-- ⚠️ Apagar o cliente apaga o vínculo (CASCADE); os eventos continuam anônimos, como sempre foram.
-- Idempotente.

CREATE TABLE IF NOT EXISTS app_visitantes (
    visitante   uuid NOT NULL,
    id_cliente  integer NOT NULL REFERENCES reserva_clientes(id) ON DELETE CASCADE,
    primeiro_em timestamptz NOT NULL DEFAULT now(),
    ultimo_em   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (visitante, id_cliente)
);

CREATE INDEX IF NOT EXISTS ix_app_visitante_cliente ON app_visitantes (id_cliente);
-- O histórico de um cliente lê os eventos pelos visitantes dele.
CREATE INDEX IF NOT EXISTS ix_app_evento_visitante ON app_eventos (visitante, quando);
