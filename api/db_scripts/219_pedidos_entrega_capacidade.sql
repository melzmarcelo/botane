-- 219 — Etapa 4 do estudo de pedidos (14/12/2026): a saída para entrega e a capacidade do dia.
--
-- 🔑 docs/pedidos-os-estudo.md, etapa 4: "Entrega: quem leva, hora de saída e 'saiu para entrega' (aviso ao cliente)"
--    e "Capacidade do dia: aviso quando a soma de um produto passa do que o setor dá conta".
-- ⚠️ A saída NÃO é situação gravada (como as fases de pagamento e da OS): o pedido segue CONFIRMADO até o Entregue;
--    "saiu para entrega" é fase calculada pelo `saiu_em`.

ALTER TABLE pedidos ADD COLUMN IF NOT EXISTS saiu_em timestamptz;
ALTER TABLE pedidos ADD COLUMN IF NOT EXISTS saiu_por integer REFERENCES usuarios(id);
ALTER TABLE pedidos ADD COLUMN IF NOT EXISTS entregador varchar(80);

-- Quanto a casa dá conta de produzir de um produto, por dia, para os pedidos. Sem linha = sem limite.
CREATE TABLE IF NOT EXISTS capacidade_producao (
    id_unidade    integer NOT NULL REFERENCES unidades(id),
    id_produto    integer NOT NULL REFERENCES produtos(id),
    quantidade    numeric(14, 3) NOT NULL CHECK (quantidade > 0),
    atualizado_por integer REFERENCES usuarios(id),
    atualizado_em timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (id_unidade, id_produto)
);
