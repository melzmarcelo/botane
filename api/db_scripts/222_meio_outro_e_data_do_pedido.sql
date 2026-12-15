-- 222 (15/12/2026, pedido do dono): o meio de pagamento "Outro" com uma descrição opcional, nos orçamentos e nos
-- pedidos digitados. A data de entrega escolhida na aprovação e trocada no pedido não precisa de coluna nova
-- (é o `para_quando` de sempre). Só acrescenta: idempotente.
ALTER TABLE orcamento_versoes ADD COLUMN IF NOT EXISTS meio_pagamento_descricao varchar(80);
ALTER TABLE pedidos ADD COLUMN IF NOT EXISTS meio_pagamento_descricao varchar(80);
