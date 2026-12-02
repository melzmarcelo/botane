-- 174 — Inventário: pedir para compra durante a contagem (vira ordem de compra ao fechar).
-- Idempotente. Só colunas novas, todas nulas: não reescreve dado.
--
-- 🔑 **Pedido do dono (02/12/2026):** *"na contagem pelo sistema, adicionar também a quantidade
-- mínima do produto, e uma opção para solicitar quantidade para compra. Após finalizado o inventário,
-- é gerado para a ordem de compra."* A folha impressa ganhou o mesmo espaço (sem coluna nova aqui).
--
-- ⚠️ O pedido fica na LINHA da contagem (produto × local) até o fechamento. Ao fechar, cada um vira
-- item da ordem de compra (somando no aberto do mesmo produto e unidade, como as sugestões do mínimo)
-- e a linha guarda qual item nasceu (`id_ordem_item`). Pedir não mexe no razão.

ALTER TABLE inventario_itens ADD COLUMN IF NOT EXISTS qtd_pedir numeric(18,4);
ALTER TABLE inventario_itens ADD COLUMN IF NOT EXISTS um_pedir varchar(6) REFERENCES unidades_medida(sigla);
ALTER TABLE inventario_itens ADD COLUMN IF NOT EXISTS pedir_por integer REFERENCES usuarios(id);
ALTER TABLE inventario_itens ADD COLUMN IF NOT EXISTS pedir_em timestamptz;
ALTER TABLE inventario_itens ADD COLUMN IF NOT EXISTS id_ordem_item bigint REFERENCES ordem_compra_itens(id);
-- O motivo de não ter ido para a ordem (produto inativo, unidade que não se pede...), para a tela dizer.
ALTER TABLE inventario_itens ADD COLUMN IF NOT EXISTS pedir_falha varchar(300);

ALTER TABLE inventario_itens DROP CONSTRAINT IF EXISTS ck_inventario_pedir;
ALTER TABLE inventario_itens ADD CONSTRAINT ck_inventario_pedir CHECK (
    (qtd_pedir IS NULL AND um_pedir IS NULL)
    OR (qtd_pedir > 0 AND um_pedir IS NOT NULL AND pedir_por IS NOT NULL));
