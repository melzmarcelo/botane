-- 232 (17/12/2026, melhoria #8, pedido do dono): remessa com item que ainda NÃO está no cadastro.
-- 🔑 O item vai pelo NOME (`descricao_livre`, como na ordem de compra) e sai SEM baixa na origem
-- (`sem_baixa_origem`): lá ele nunca foi contado como produto. Antes ou na chegada, alguém aponta o produto
-- (`id_produto` passa a ter valor, `sem_baixa_origem` continua) — ele então ENTRA no destino, sem sair da origem.
-- Ou é recebido sem estoque (`recebido_sem_estoque`): fica só o registro.
-- Só acrescenta e afrouxa o NOT NULL: idempotente, nenhuma linha existente muda.
ALTER TABLE transferencia_itens ADD COLUMN IF NOT EXISTS descricao_livre varchar(160);
ALTER TABLE transferencia_itens ADD COLUMN IF NOT EXISTS um_livre varchar(20);
ALTER TABLE transferencia_itens ADD COLUMN IF NOT EXISTS sem_baixa_origem boolean NOT NULL DEFAULT false;
ALTER TABLE transferencia_itens ADD COLUMN IF NOT EXISTS recebido_sem_estoque boolean NOT NULL DEFAULT false;
ALTER TABLE transferencia_itens ALTER COLUMN id_produto DROP NOT NULL;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'ck_transferencia_itens_produto_ou_nome') THEN
        ALTER TABLE transferencia_itens ADD CONSTRAINT ck_transferencia_itens_produto_ou_nome
            CHECK (id_produto IS NOT NULL OR (sem_baixa_origem AND length(trim(coalesce(descricao_livre, ''))) > 0));
    END IF;
END $$;
