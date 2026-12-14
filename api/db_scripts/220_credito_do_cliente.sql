-- 220 · Crédito do cliente: o que foi pago num pedido cancelado abate o próximo pedido dele.
--
-- 🔑 Decisão do dono (14/12/2026), sobre o sinal de um pedido cancelado depois de pago: "crédito no próximo pedido".
-- O razão é APPEND-ONLY (como o estoque): GERADO (o cancelamento), USADO (abatido num pedido), DEVOLVIDO (a casa
-- devolveu ou corrigiu, com motivo). Saldo = gerado − usado − devolvido, por loja e telefone.
-- ⚠️ A chave é o TELEFONE (só os dígitos, sem o 55), não o cadastro: o pedido digitado nem sempre tem cliente
-- cadastrado, e é o telefone que liga os pedidos da mesma pessoa.

CREATE TABLE IF NOT EXISTS creditos_cliente (
    id          serial PRIMARY KEY,
    id_unidade  integer NOT NULL REFERENCES unidades(id),
    telefone    varchar(20) NOT NULL,
    nome        varchar(120),
    tipo        varchar(10) NOT NULL CHECK (tipo IN ('GERADO', 'USADO', 'DEVOLVIDO')),
    valor       numeric(14, 2) NOT NULL CHECK (valor > 0),
    -- GERADO: o pedido cancelado; USADO: o pedido que usou.
    id_pedido   integer REFERENCES pedidos(id) ON DELETE CASCADE,
    -- USADO: o título "crédito" que o pedido ganhou (recebido com a forma CREDITO).
    id_titulo   integer REFERENCES contas_receber(id) ON DELETE CASCADE,
    motivo      varchar(300),
    criado_por  integer REFERENCES usuarios(id),
    criado_em   timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_creditos_cliente_pedido CHECK (tipo = 'DEVOLVIDO' OR id_pedido IS NOT NULL)
);
-- Regra 8: a idempotência é do banco — um pedido gera crédito uma vez só, e usa uma vez só.
CREATE UNIQUE INDEX IF NOT EXISTS ux_creditos_cliente_gerado
    ON creditos_cliente (id_pedido) WHERE tipo = 'GERADO';
CREATE UNIQUE INDEX IF NOT EXISTS ux_creditos_cliente_usado
    ON creditos_cliente (id_pedido) WHERE tipo = 'USADO';
CREATE INDEX IF NOT EXISTS ix_creditos_cliente_tel ON creditos_cliente (id_unidade, telefone);

-- O título do pedido pago com o crédito: parcela nova CREDITO.
ALTER TABLE contas_receber DROP CONSTRAINT IF EXISTS contas_receber_parcela_check;
ALTER TABLE contas_receber ADD CONSTRAINT contas_receber_parcela_check
    CHECK (parcela IN ('TOTAL', 'SINAL', 'SALDO', 'FATURADO', 'CREDITO'));
