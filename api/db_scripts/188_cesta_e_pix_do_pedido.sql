-- 188 (05/12/2026, pedidos do dono no cadastro do catálogo)
--
-- 1. "Permitir selecionar itens que o usuário não vê, mas quando for lançar devemos identificar. Exemplo: palha na
--    cesta, papel, laço." → o grupo de adicionais SÓ DA CASA (`interno`): some do site e da mesa, e todos os itens dele
--    entram sozinhos no pedido (R$ 0), para quem lança no PDV.
-- 2. "Quando o catálogo aceita pedido, fazer algo como o vale: cadastramos um Pix, ele faz o pedido, já gera o Pix, faz o
--    pagamento e anexa o comprovante, e depois a casa aprova. Configurável se vai ser na entrega e/ou retirada."
--    → a forma `PIX` no pedido, os modos em que ela vale (`pix_modos`), e o comprovante no pedido.
-- Idempotente.

ALTER TABLE produto_adicionais_grupos ADD COLUMN IF NOT EXISTS interno boolean NOT NULL DEFAULT false;

ALTER TABLE catalogo_pedidos_config ADD COLUMN IF NOT EXISTS pix_modos text[] NOT NULL DEFAULT '{}';

-- A checagem da forma nasceu sem nome na 101 (o Postgres a chamou `pedidos_forma_pagamento_check`).
ALTER TABLE pedidos DROP CONSTRAINT IF EXISTS pedidos_forma_pagamento_check;
ALTER TABLE pedidos DROP CONSTRAINT IF EXISTS ck_pedido_forma_pagamento;
ALTER TABLE pedidos ADD CONSTRAINT ck_pedido_forma_pagamento
    CHECK (forma_pagamento IS NULL OR forma_pagamento IN ('RETIRADA', 'ENTREGA', 'WHATSAPP', 'PIX'));

-- O site acompanha o Pix do pedido pelo token (como o vale): nada de número sequencial na URL.
ALTER TABLE pedidos ADD COLUMN IF NOT EXISTS token varchar(64);
ALTER TABLE pedidos ADD COLUMN IF NOT EXISTS comprovante_url varchar(500);
ALTER TABLE pedidos ADD COLUMN IF NOT EXISTS comprovante_em timestamptz;
CREATE UNIQUE INDEX IF NOT EXISTS ux_pedido_token ON pedidos (id_unidade, token) WHERE token IS NOT NULL;
