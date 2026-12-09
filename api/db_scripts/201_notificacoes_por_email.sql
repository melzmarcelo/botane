-- 201 — As notificações da loja também por E-MAIL (pedido do dono, 09/12/2026):
--   "nas notificações da loja, vamos adicionar a opção de enviar por e-mail também, com a configuração de cada
--    notificação para um e-mail configurável".
--
-- 🔑 Como os telefones (184/187): a loja tem uma lista de e-mails (até 5) e, para cada aviso marcado, quais deles
--    recebem. `destinos_email` ausente para o tipo = todos os e-mails; lista (até vazia) = só esses.
-- 🔑 A partir daqui `destinos` (telefones) também aceita lista VAZIA: o aviso que vai só por e-mail.
-- 🔑 A fila `notificacao_emails`: o aviso nasce dentro da transação do fato (a reserva, a remessa) e o SMTP nunca
--    conversa com transação aberta (1.3.15). O laço do WhatsApp manda a fila a cada 30 s.
-- ⚠️ ON DELETE CASCADE na loja: é histórico de envio, sai com a filial de teste.
-- Idempotente.

ALTER TABLE loja_notificacoes ADD COLUMN IF NOT EXISTS emails text[] NOT NULL DEFAULT '{}';
ALTER TABLE loja_notificacoes ADD COLUMN IF NOT EXISTS destinos_email jsonb NOT NULL DEFAULT '{}';

CREATE TABLE IF NOT EXISTS notificacao_emails (
    id          serial PRIMARY KEY,
    id_unidade  integer NOT NULL REFERENCES unidades(id) ON DELETE CASCADE,
    tipo        varchar(60) NOT NULL,
    -- `tipo:fato:email` — o mesmo fato não manda o mesmo e-mail duas vezes.
    chave       text NOT NULL,
    para        text NOT NULL,
    assunto     text NOT NULL,
    texto       text NOT NULL,
    status      varchar(12) NOT NULL DEFAULT 'FILA'
                CHECK (status IN ('FILA', 'ENVIANDO', 'ENVIADO', 'SIMULADO', 'FALHOU')),
    tentativas  integer NOT NULL DEFAULT 0,
    erro        text,
    criada_em   timestamptz NOT NULL DEFAULT now(),
    tentada_em  timestamptz,
    enviada_em  timestamptz,
    UNIQUE (id_unidade, chave)
);

CREATE INDEX IF NOT EXISTS ix_notificacao_emails_loja ON notificacao_emails (id_unidade, criada_em DESC);
CREATE INDEX IF NOT EXISTS ix_notificacao_emails_fila ON notificacao_emails (criada_em) WHERE status IN ('FILA', 'ENVIANDO');
