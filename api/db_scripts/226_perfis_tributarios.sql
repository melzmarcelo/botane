-- 226 (15/12/2026, pedido do dono): o PERFIL TRIBUTÁRIO, puxado do PDV.
-- Cada combinação de impostos que a tabela de preço do PDV usa (CFOP, CSOSN, CST, ICMS, PIS/COFINS, serviço e o
-- objeto da reforma tributária) vira um perfil, e o produto aponta para o seu. É o que um envio futuro de produto
-- ao PDV precisa para a nota sair certa. Só cria tabela e coluna: idempotente, não reescreve dado.
CREATE TABLE IF NOT EXISTS perfis_tributarios (
    id           serial       PRIMARY KEY,
    nome         varchar(120) NOT NULL,
    cfop         varchar(10),
    csosn        varchar(10),
    cst          varchar(10),
    icms         varchar(10),
    pis_cofins   varchar(10),
    servico      varchar(20),
    reforma      jsonb,
    -- A combinação, normalizada: é ela que diz se dois produtos têm o mesmo perfil.
    assinatura   text         NOT NULL UNIQUE,
    ativo        boolean      NOT NULL DEFAULT true,
    puxado_em    timestamptz,
    criado_em    timestamptz  NOT NULL DEFAULT now(),
    atualizado_em timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE produtos ADD COLUMN IF NOT EXISTS id_perfil_tributario integer REFERENCES perfis_tributarios(id);
CREATE INDEX IF NOT EXISTS ix_produtos_perfil_tributario ON produtos (id_perfil_tributario)
    WHERE id_perfil_tributario IS NOT NULL;
