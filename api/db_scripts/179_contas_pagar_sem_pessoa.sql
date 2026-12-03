-- 179 — Conta a pagar sem pessoa cadastrada: só o nome (03/12/2026).
--
-- 🔑 Pedido do dono: "hoje está obrigatório informar a pessoa, mas tem pagamentos que não temos a
-- pessoa cadastrada e nem precisamos, por isto podemos disponibilizar somente o nome quando a
-- pessoa não for informada." Vale para a conta e para a conta fixa (que gera as contas).
--
-- ⚠️ Uma das duas, sempre: `id_pessoa` (cadastro) OU `pessoa_nome` (texto livre). As linhas que
-- já existem têm todas `id_pessoa`, então a regra entra válida. Idempotente.

ALTER TABLE contas_pagar  ADD COLUMN IF NOT EXISTS pessoa_nome varchar(120);
ALTER TABLE contas_fixas  ADD COLUMN IF NOT EXISTS pessoa_nome varchar(120);
ALTER TABLE contas_pagar  ALTER COLUMN id_pessoa DROP NOT NULL;
ALTER TABLE contas_fixas  ALTER COLUMN id_pessoa DROP NOT NULL;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'ck_contas_pagar_quem') THEN
        ALTER TABLE contas_pagar ADD CONSTRAINT ck_contas_pagar_quem
            CHECK (id_pessoa IS NOT NULL OR nullif(btrim(pessoa_nome), '') IS NOT NULL);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'ck_contas_fixas_quem') THEN
        ALTER TABLE contas_fixas ADD CONSTRAINT ck_contas_fixas_quem
            CHECK (id_pessoa IS NOT NULL OR nullif(btrim(pessoa_nome), '') IS NOT NULL);
    END IF;
END $$;
