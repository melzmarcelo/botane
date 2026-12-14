-- 217 — Contas a receber GERAL e o pagamento do pedido por parcela (etapa 2 do estudo de pedidos, 14/12/2026).
--
-- 🔑 Decisão 1 do dono (docs/pedidos-os-estudo.md): "caminho B" — um título a receber por parcela do pedido. O
--    pago já nasce baixado (data, forma); o da entrega vence no dia e é baixado ao entregar; o faturado vence
--    depois e não trava o entregue. E um contas a receber GERAL, novo: o /receber de hoje é o consumo da equipe.
-- 🔑 Decisão 7: liberar sem pagamento é só do GERENTE, com justificativa no histórico (`pedidos.liberar`).
-- ⚠️ O pedido continua NÃO virando venda (lançado no PDV): o título controla o RECEBIMENTO, não conta receita.
-- ⚠️ Sem carga retroativa de propósito: só o pedido confirmado DEPOIS desta migração ganha títulos (e a trava do
--    entregue). O pedido que já estava aberto no ar segue como antes — entregar não passa a pedir pagamento.

CREATE TABLE IF NOT EXISTS contas_receber (
    id                serial PRIMARY KEY,
    id_unidade        integer NOT NULL REFERENCES unidades(id),
    origem            varchar(10) NOT NULL DEFAULT 'MANUAL' CHECK (origem IN ('PEDIDO', 'MANUAL')),
    id_pedido         integer REFERENCES pedidos(id),
    -- A parte do pedido: TOTAL (tudo de uma vez), SINAL, SALDO (o restante) ou FATURADO.
    parcela           varchar(10) CHECK (parcela IN ('TOTAL', 'SINAL', 'SALDO', 'FATURADO')),
    -- Tem de estar paga ANTES da produção (o sinal; o "tudo no pedido"; o Pix do app): "aguardando pagamento".
    pagar_antes       boolean NOT NULL DEFAULT false,
    -- Aberta, impede o ENTREGUE (tudo menos o faturado).
    trava_entrega     boolean NOT NULL DEFAULT false,
    id_cliente        integer REFERENCES reserva_clientes(id),
    cliente           varchar(120),
    descricao         varchar(200) NOT NULL,
    valor             numeric(14, 2) NOT NULL CHECK (valor > 0),
    vencimento        date NOT NULL,
    forma_prevista    varchar(20),
    situacao          varchar(10) NOT NULL DEFAULT 'ABERTO' CHECK (situacao IN ('ABERTO', 'RECEBIDO', 'CANCELADO')),
    recebido_em       date,
    forma             varchar(20),
    recebido_por      integer REFERENCES usuarios(id),
    recebido_registro timestamptz,
    comprovante_url   varchar(500),
    observacao        varchar(300),
    cancelado_em      timestamptz,
    cancelado_por     integer REFERENCES usuarios(id),
    motivo_cancelamento varchar(300),
    criado_por        integer REFERENCES usuarios(id),
    criado_em         timestamptz NOT NULL DEFAULT now(),
    atualizado_em     timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_contas_receber_pedido CHECK (origem <> 'PEDIDO' OR (id_pedido IS NOT NULL AND parcela IS NOT NULL)),
    CONSTRAINT ck_contas_receber_recebido CHECK (situacao <> 'RECEBIDO' OR (recebido_em IS NOT NULL AND forma IS NOT NULL))
);
-- O título sai junto com o pedido. ⚠️ Pedido não se apaga no uso (cancela-se); só a limpeza das suítes apaga, e o
-- título dela não pode impedir. Trocado por nome para valer também onde a tabela já nasceu sem o CASCADE.
ALTER TABLE contas_receber DROP CONSTRAINT IF EXISTS contas_receber_id_pedido_fkey;
ALTER TABLE contas_receber ADD CONSTRAINT contas_receber_id_pedido_fkey
    FOREIGN KEY (id_pedido) REFERENCES pedidos(id) ON DELETE CASCADE;

-- 🔑 Regra 8 da casa: a idempotência é do BANCO — uma parcela viva por pedido.
CREATE UNIQUE INDEX IF NOT EXISTS ux_contas_receber_parcela
    ON contas_receber (id_pedido, parcela) WHERE id_pedido IS NOT NULL AND situacao <> 'CANCELADO';
CREATE INDEX IF NOT EXISTS ix_contas_receber_loja ON contas_receber (id_unidade, situacao, vencimento);
CREATE INDEX IF NOT EXISTS ix_contas_receber_pedido ON contas_receber (id_pedido);

-- Liberar sem pagamento (decisão 7).
ALTER TABLE pedidos ADD COLUMN IF NOT EXISTS liberado_em timestamptz;
ALTER TABLE pedidos ADD COLUMN IF NOT EXISTS liberado_por integer REFERENCES usuarios(id);
ALTER TABLE pedidos ADD COLUMN IF NOT EXISTS liberado_motivo varchar(300);

INSERT INTO permissoes (chave, modulo, descricao, ordem) VALUES
    ('financeiro.receber_ver', 'Financeiro', 'Ver o contas a receber (pedidos e lançamentos)', 915),
    ('financeiro.receber_baixar', 'Financeiro',
     'Lançar, receber (dar baixa), estornar e cancelar títulos do contas a receber', 920),
    ('pedidos.liberar', 'Portal de Clientes',
     'Liberar um pedido sem o pagamento (entregar com saldo em aberto), com justificativa', 707)
ON CONFLICT (chave) DO UPDATE SET descricao = EXCLUDED.descricao, modulo = EXCLUDED.modulo;

-- Quem vê/paga o contas a pagar vê/baixa o a receber (os papéis do financeiro).
INSERT INTO papel_permissoes (id_papel, chave)
SELECT pp.id_papel, 'financeiro.receber_ver' FROM papel_permissoes pp WHERE pp.chave = 'financeiro.pagar_ver'
ON CONFLICT DO NOTHING;
INSERT INTO papel_permissoes (id_papel, chave)
SELECT pp.id_papel, 'financeiro.receber_baixar' FROM papel_permissoes pp WHERE pp.chave = 'financeiro.pagar_baixar'
ON CONFLICT DO NOTHING;
-- 🔑 Decisão 7: só o gerente (e o administrador) libera.
INSERT INTO papel_permissoes (id_papel, chave)
SELECT p.id, 'pedidos.liberar' FROM papeis p WHERE p.sistema AND p.nome IN ('Administrador', 'Gerente')
ON CONFLICT DO NOTHING;
