-- 184 — Notificações para o WhatsApp da LOJA, configuráveis, num modelo só (04/12/2026).
--
-- 🔑 Pedido do dono: "implementar notificações para o número da loja, para informar diversos alertas que podemos
-- configurar, sendo tudo isto no mesmo modelo: reserva de mesa, problemas com produto na gôndola, ordem de compra,
-- transferências etc."
--
-- O envio usa o aviso ALERTA_LOJA (o modelo `botane_alerta_loja`, liga/desliga e o número por onde sai ficam em
-- `whatsapp_avisos`, como os outros). Aqui: para QUAIS telefones vai e QUAIS avisos a loja quer.
-- `loja_notificacoes_estado` guarda a última quantidade avisada de cada alerta da central: só avisa quando AUMENTA.
-- Idempotente.

CREATE TABLE IF NOT EXISTS loja_notificacoes (
    id_unidade     integer PRIMARY KEY REFERENCES unidades(id),
    telefones      text[]  NOT NULL DEFAULT '{}',
    tipos          text[]  NOT NULL DEFAULT '{}',
    atualizado_em  timestamptz NOT NULL DEFAULT now(),
    atualizado_por integer REFERENCES usuarios(id)
);

CREATE TABLE IF NOT EXISTS loja_notificacoes_estado (
    id_unidade    integer NOT NULL REFERENCES unidades(id),
    chave         varchar(60) NOT NULL,
    quantidade    integer NOT NULL DEFAULT 0,
    notificado_em timestamptz,
    PRIMARY KEY (id_unidade, chave)
);
