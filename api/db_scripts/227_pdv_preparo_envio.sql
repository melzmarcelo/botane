-- 227 (15/12/2026, pedido do dono): deixar o envio ao PDV pronto para CRIAR produto sem ajuste lá.
-- Os PADRÕES DA CASA dos campos de comportamento no caixa (permite desconto, incide acréscimo, origem…) e, no
-- produto, a exceção a eles. Só cria tabela e coluna: idempotente, não reescreve dado.
CREATE TABLE IF NOT EXISTS pdv_padroes (
    id             integer      PRIMARY KEY DEFAULT 1 CHECK (id = 1),
    valores        jsonb        NOT NULL DEFAULT '{}'::jsonb,
    atualizado_em  timestamptz  NOT NULL DEFAULT now(),
    atualizado_por integer      REFERENCES usuarios(id)
);
INSERT INTO pdv_padroes (id) VALUES (1) ON CONFLICT DO NOTHING;

-- O que ESTE produto faz diferente do padrão (só as chaves escolhidas; vazio = segue o padrão).
ALTER TABLE produtos ADD COLUMN IF NOT EXISTS pdv_caixa jsonb;
