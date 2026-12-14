-- Botané 215 — orçamentos (com versões) e o pedido digitado pela casa. Idempotente.
-- Estudo e decisões do dono (14/12/2026) em `docs/pedidos-os-estudo.md`.
--
-- 🔑 O orçamento é a etapa ANTES do pedido (WhatsApp, e-mail, telefone): monta-se a proposta, sai um PDF,
-- e cada ajuste é uma VERSÃO nova até o cliente aprovar — aí a versão aprovada vira o pedido, sem redigitar.
-- 🔑 O pedido passa a nascer também na casa (digitado), não só pelo site e pela mesa.

-- ---------------------------------------------------------------- orçamentos
CREATE TABLE IF NOT EXISTS orcamentos (
    id              serial PRIMARY KEY,
    id_unidade      integer NOT NULL REFERENCES unidades(id),
    -- O número que a casa fala com o cliente ("orçamento 31"), por loja.
    numero          integer NOT NULL,
    id_cliente      integer REFERENCES reserva_clientes(id) ON DELETE SET NULL,
    nome            varchar(120) NOT NULL,
    telefone        varchar(20),
    -- Para que é (aniversário, café de reunião…): ajuda a achar e vai no PDF.
    ocasiao         varchar(160),
    canal           varchar(12) NOT NULL DEFAULT 'WHATSAPP'
                    CHECK (canal IN ('WHATSAPP', 'TELEFONE', 'EMAIL', 'BALCAO', 'OUTRO')),
    modo            varchar(10) NOT NULL DEFAULT 'RETIRADA' CHECK (modo IN ('RETIRADA', 'ENTREGA')),
    endereco        varchar(300),
    -- A data PRETENDIDA: ainda não é compromisso (o orçamento não segura a produção).
    para_quando     timestamptz,
    situacao        varchar(10) NOT NULL DEFAULT 'RASCUNHO'
                    CHECK (situacao IN ('RASCUNHO', 'ENVIADO', 'AJUSTE', 'APROVADO', 'RECUSADO', 'VENCIDO')),
    motivo          varchar(300),
    versao_atual    smallint NOT NULL DEFAULT 1,
    -- O pedido em que virou (APROVADO).
    id_pedido       integer REFERENCES pedidos(id) ON DELETE SET NULL,
    aprovado_em     timestamptz,
    aprovado_por    integer REFERENCES usuarios(id),
    -- ⚠️ Idempotência do "Salvar" (regra 8): o toque duplo devolve o mesmo orçamento.
    chave           varchar(60) NOT NULL,
    criado_por      integer REFERENCES usuarios(id),
    criado_em       timestamptz NOT NULL DEFAULT now(),
    atualizado_em   timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_orcamento_numero ON orcamentos (id_unidade, numero);
CREATE UNIQUE INDEX IF NOT EXISTS ux_orcamento_chave ON orcamentos (id_unidade, chave);
CREATE INDEX IF NOT EXISTS ix_orcamento_situacao ON orcamentos (id_unidade, situacao, criado_em DESC);

-- 🔑 Cada versão é uma foto completa (itens, taxa, condição de pagamento, validade): o PDF de uma versão
-- enviada sai sempre igual, e dá para ver exatamente o que o cliente recebeu.
CREATE TABLE IF NOT EXISTS orcamento_versoes (
    id                  serial PRIMARY KEY,
    id_orcamento        integer NOT NULL REFERENCES orcamentos(id) ON DELETE CASCADE,
    versao              smallint NOT NULL,
    -- O que mudou em relação à anterior (a casa escreve; a v1 fica vazia).
    nota                varchar(300),
    subtotal            numeric(12,2) NOT NULL DEFAULT 0,
    taxa_entrega        numeric(12,2) NOT NULL DEFAULT 0 CHECK (taxa_entrega >= 0),
    desconto            numeric(12,2) NOT NULL DEFAULT 0 CHECK (desconto >= 0),
    total               numeric(12,2) NOT NULL DEFAULT 0,
    -- A condição de pagamento proposta (a mesma do pedido, abaixo).
    condicao_pagamento  varchar(14) NOT NULL DEFAULT 'TUDO_NO_PEDIDO',
    sinal_valor         numeric(12,2),
    meio_pagamento      varchar(14),
    faturado_vencimento date,
    -- 🔑 Decisão 8 do dono: a validade é do orçamento e NÃO é obrigatória.
    validade            date,
    observacao          varchar(1000),
    enviada_em          timestamptz,
    enviada_por         integer REFERENCES usuarios(id),
    criado_por          integer REFERENCES usuarios(id),
    criado_em           timestamptz NOT NULL DEFAULT now(),
    UNIQUE (id_orcamento, versao)
);

CREATE TABLE IF NOT EXISTS orcamento_itens (
    id              serial PRIMARY KEY,
    id_versao       integer NOT NULL REFERENCES orcamento_versoes(id) ON DELETE CASCADE,
    -- 🔑 Decisão 10 do dono: item LIVRE (bolo temático, sob medida) não tem produto — só nome e preço.
    id_produto      integer REFERENCES produtos(id),
    nome            varchar(160) NOT NULL,
    quantidade      numeric(12,3) NOT NULL CHECK (quantidade > 0),
    preco_unitario  numeric(12,2) NOT NULL CHECK (preco_unitario >= 0),
    total           numeric(12,2) NOT NULL,
    observacao      varchar(200),
    ordem           smallint NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_orcamento_itens ON orcamento_itens (id_versao, ordem);

CREATE TABLE IF NOT EXISTS orcamento_historico (
    id            serial PRIMARY KEY,
    id_orcamento  integer NOT NULL REFERENCES orcamentos(id) ON DELETE CASCADE,
    acao          varchar(20) NOT NULL,
    versao        smallint,
    detalhe       varchar(300),
    id_usuario    integer REFERENCES usuarios(id),
    criado_em     timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_orcamento_historico ON orcamento_historico (id_orcamento, criado_em);

-- ---------------------------------------------------------------- o pedido digitado
-- Origem: SITE, CARDAPIO (mesa), CASA (digitado na tela) e ORCAMENTO (veio de um orçamento aprovado).
-- ⚠️ A coluna nasceu varchar(8) na 115 e "ORCAMENTO" tem 9 letras.
ALTER TABLE pedidos ALTER COLUMN origem TYPE varchar(12);
ALTER TABLE pedidos DROP CONSTRAINT IF EXISTS ck_pedido_origem;
ALTER TABLE pedidos ADD CONSTRAINT ck_pedido_origem CHECK (origem IN ('SITE', 'CARDAPIO', 'CASA', 'ORCAMENTO'));
-- Por onde o cliente falou (o site e a mesa ficam nulos: a origem já diz).
ALTER TABLE pedidos ADD COLUMN IF NOT EXISTS canal varchar(12);
ALTER TABLE pedidos DROP CONSTRAINT IF EXISTS ck_pedido_canal;
ALTER TABLE pedidos ADD CONSTRAINT ck_pedido_canal
    CHECK (canal IS NULL OR canal IN ('WHATSAPP', 'TELEFONE', 'EMAIL', 'BALCAO', 'OUTRO'));
-- ⚠️ O pedido da casa não tem a "forma de pagamento" do site (na retirada / na entrega / WhatsApp / Pix):
-- tem a CONDIÇÃO abaixo. Telefone também é opcional (cliente de balcão).
ALTER TABLE pedidos DROP CONSTRAINT IF EXISTS ck_pedido_site_completo;
ALTER TABLE pedidos ADD CONSTRAINT ck_pedido_site_completo
    CHECK (modo = 'MESA' OR origem IN ('CASA', 'ORCAMENTO')
           OR (telefone IS NOT NULL AND forma_pagamento IS NOT NULL));

-- 🔑 A condição de pagamento (decisões 2, 3 e 6 do dono, 14/12/2026):
--   TUDO_NO_PEDIDO  paga tudo antes
--   SINAL           um sinal antes (valor escolhido em cada pedido) e o restante na entrega/retirada
--   NA_ENTREGA      tudo na entrega/retirada
--   FATURADO        paga depois, no vencimento (empresa) — não trava a entrega
-- Nula nos pedidos antigos e nos do site/mesa (lá vale `forma_pagamento`).
ALTER TABLE pedidos ADD COLUMN IF NOT EXISTS condicao_pagamento varchar(14);
ALTER TABLE pedidos DROP CONSTRAINT IF EXISTS ck_pedido_condicao;
ALTER TABLE pedidos ADD CONSTRAINT ck_pedido_condicao
    CHECK (condicao_pagamento IS NULL
           OR condicao_pagamento IN ('TUDO_NO_PEDIDO', 'SINAL', 'NA_ENTREGA', 'FATURADO'));
ALTER TABLE pedidos ADD COLUMN IF NOT EXISTS sinal_valor numeric(12,2);
-- Pix, cartão, dinheiro, transferência, link de pagamento, boleto.
ALTER TABLE pedidos ADD COLUMN IF NOT EXISTS meio_pagamento varchar(14);
ALTER TABLE pedidos ADD COLUMN IF NOT EXISTS faturado_vencimento date;
ALTER TABLE pedidos ADD COLUMN IF NOT EXISTS desconto numeric(12,2) NOT NULL DEFAULT 0;
ALTER TABLE pedidos ADD COLUMN IF NOT EXISTS id_orcamento integer REFERENCES orcamentos(id) ON DELETE SET NULL;
ALTER TABLE pedidos ADD COLUMN IF NOT EXISTS orcamento_versao smallint;
ALTER TABLE pedidos ADD COLUMN IF NOT EXISTS criado_por integer REFERENCES usuarios(id);

DO $$ BEGIN
    ALTER TABLE orcamento_versoes ADD CONSTRAINT ck_orcamento_condicao
        CHECK (condicao_pagamento IN ('TUDO_NO_PEDIDO', 'SINAL', 'NA_ENTREGA', 'FATURADO'));
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

-- 🔑 Item livre também no pedido (o que veio do orçamento): sem produto, só nome e preço.
ALTER TABLE pedido_itens ALTER COLUMN id_produto DROP NOT NULL;

INSERT INTO permissoes (chave, modulo, descricao, ordem) VALUES
    ('pedidos.orcamentos', 'Portal de Clientes',
     'Montar orçamentos, gerar o PDF, registrar a aprovação e digitar pedidos na tela', 706)
ON CONFLICT (chave) DO UPDATE SET descricao = EXCLUDED.descricao, modulo = EXCLUDED.modulo;
-- Quem já opera pedidos ganha a chave nova (Administrador, Gerente, Salão — os de `pedidos.operar`).
INSERT INTO papel_permissoes (id_papel, chave)
SELECT pp.id_papel, 'pedidos.orcamentos' FROM papel_permissoes pp WHERE pp.chave = 'pedidos.operar'
ON CONFLICT DO NOTHING;
