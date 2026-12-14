-- Botané 216 — ordem de compra: corrigir o ITEM e o FORNECEDOR, com motivo e quem alterou. Idempotente.
--
-- 🔑 Pedido do dono (14/12/2026): "na ordem de compra, ao corrigir um item, permitir alterar o item e o fornecedor;
-- neste ajuste solicitar o motivo e gravar a informação que este item foi alterado por tal pessoa".
--
-- O fornecedor ESCOLHIDO para um item em aberto vai no próprio `id_fornecedor` (que até aqui só nascia na compra):
-- ele passa a valer no lugar do principal do produto — na coluna, no agrupar e na sugestão da janela de comprar.

-- A última alteração, para a lista mostrar "alterado por Fulano — motivo" sem consulta extra.
ALTER TABLE ordem_compra_itens ADD COLUMN IF NOT EXISTS alterado_em timestamptz;
ALTER TABLE ordem_compra_itens ADD COLUMN IF NOT EXISTS alterado_por integer REFERENCES usuarios(id);
ALTER TABLE ordem_compra_itens ADD COLUMN IF NOT EXISTS alterado_motivo varchar(300);

-- E cada alteração, com o antes e o depois (produto, fornecedor, quantidade, unidade, para quando, observação).
CREATE TABLE IF NOT EXISTS ordem_compra_alteracoes (
    id          serial PRIMARY KEY,
    id_item     integer NOT NULL REFERENCES ordem_compra_itens(id) ON DELETE CASCADE,
    id_usuario  integer REFERENCES usuarios(id),
    motivo      varchar(300) NOT NULL,
    antes       jsonb NOT NULL,
    depois      jsonb NOT NULL,
    criado_em   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_ordem_compra_alteracoes ON ordem_compra_alteracoes (id_item, criado_em);
