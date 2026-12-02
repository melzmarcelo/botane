-- 175 — Itens SEM CADASTRO no inventário, e o "vincular ao cadastro" (inventário e ordem de compra).
-- Idempotente. Uma tabela nova e colunas nulas: não reescreve dado.
--
-- 🔑 **Pedido do dono (02/12/2026):** *"na ordem de compra e no inventário podemos ter a opção de incluir
-- um novo produto que não está no sistema ainda. Assim colocaria somente uma descrição para posterior
-- ajuste/cadastro."* A ordem de compra já aceitava texto livre (158); faltava ligar depois ao produto.
--
-- ⚠️ **O item sem cadastro NÃO mexe no estoque**: não há produto, nem unidade de estoque, nem custo. Ele
-- guarda o que se contou e o que se quer comprar. Com a contagem ABERTA, vinculá-lo a um produto o
-- transforma numa linha normal (e o fechamento acerta o razão); fechada, vincular só registra qual foi.

CREATE TABLE IF NOT EXISTS inventario_avulsos (
    id              bigserial PRIMARY KEY,
    id_inventario   integer NOT NULL REFERENCES inventarios(id) ON DELETE CASCADE,
    id_local        integer REFERENCES locais_estoque(id),
    descricao       varchar(160) NOT NULL CHECK (length(trim(descricao)) > 0),
    qtd_contada     numeric(18,4) CHECK (qtd_contada >= 0),
    um              varchar(6) REFERENCES unidades_medida(sigla),
    qtd_pedir       numeric(18,4),
    um_pedir        varchar(6) REFERENCES unidades_medida(sigla),
    observacao      varchar(300),
    criado_em       timestamptz NOT NULL DEFAULT now(),
    criado_por      integer NOT NULL REFERENCES usuarios(id),
    atualizado_em   timestamptz,
    -- O ajuste posterior: o produto que ele virou.
    id_produto      integer REFERENCES produtos(id),
    vinculado_em    timestamptz,
    vinculado_por   integer REFERENCES usuarios(id),
    -- Com a contagem aberta, vincular cria a linha normal: aqui fica qual.
    id_item         bigint REFERENCES inventario_itens(id) ON DELETE SET NULL,
    -- O pedido que ele gerou ao fechar (em texto livre), e o motivo de não ter ido.
    id_ordem_item   bigint REFERENCES ordem_compra_itens(id),
    pedir_falha     varchar(300),
    CONSTRAINT ck_avulso_contagem CHECK ((qtd_contada IS NULL) OR (um IS NOT NULL)),
    CONSTRAINT ck_avulso_pedir CHECK ((qtd_pedir IS NULL AND um_pedir IS NULL) OR (qtd_pedir > 0 AND um_pedir IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS ix_inventario_avulsos ON inventario_avulsos (id_inventario, id);
CREATE INDEX IF NOT EXISTS ix_inventario_avulsos_pendentes ON inventario_avulsos (id_inventario) WHERE id_produto IS NULL;

-- A ordem de compra: quem ligou o item em texto livre a um produto, e quando (a descrição fica, como
-- histórico do que foi pedido).
ALTER TABLE ordem_compra_itens ADD COLUMN IF NOT EXISTS vinculado_em timestamptz;
ALTER TABLE ordem_compra_itens ADD COLUMN IF NOT EXISTS vinculado_por integer REFERENCES usuarios(id);
