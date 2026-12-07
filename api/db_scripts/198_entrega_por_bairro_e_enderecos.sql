-- 198 — Taxa de entrega por cidade e bairro, e os endereços do cliente (pedido do dono, 07/12/2026):
--   "quando um produto é serviço, vamos mostrar a opção para ser marcada, Taxa de Entrega. Caso este seja habilitado,
--    vai ficar disponível uma aba para colocarmos os bairros e o valor … e podemos limitar as cidades"; "1- uma tabela
--    por loja; 2- valor por cidade; 3- valor padrão da cidade (para bairro fora da lista); 4- no catálogo, entrega grátis
--    acima de…"; "no app … um cadastro de endereço do cliente … pode ter mais de um … informando o CEP, carregando as
--    demais informações, e as informações carregadas não deixa alterar".
--
-- 🔑 A tabela é do PRODUTO de taxa de entrega e da LOJA: Matriz e Raiz entregam em áreas e preços diferentes.
-- 🔑 O catálogo aponta o produto (`id_produto_entrega`); sem ele, vale a taxa fixa de antes (`taxa_entrega`).
-- ⚠️ Endereço do cliente: o que veio do CEP (rua, bairro, cidade) é gravado pelo SERVIDOR, a partir da consulta dele —
--    o app não manda esses campos quando há CEP, e por isso não tem como alterá-los.
-- Idempotente.

ALTER TABLE produtos ADD COLUMN IF NOT EXISTS taxa_entrega boolean NOT NULL DEFAULT false;

CREATE TABLE IF NOT EXISTS entrega_cidades (
    id          serial PRIMARY KEY,
    id_produto  integer NOT NULL REFERENCES produtos(id) ON DELETE CASCADE,
    id_unidade  integer NOT NULL REFERENCES unidades(id) ON DELETE CASCADE,
    id_cidade   integer NOT NULL REFERENCES cidades(id),
    valor       numeric(12,2) NOT NULL CHECK (valor >= 0),
    UNIQUE (id_produto, id_unidade, id_cidade)
);

CREATE TABLE IF NOT EXISTS entrega_bairros (
    id                serial PRIMARY KEY,
    id_entrega_cidade integer NOT NULL REFERENCES entrega_cidades(id) ON DELETE CASCADE,
    id_bairro         integer NOT NULL REFERENCES bairros(id),
    valor             numeric(12,2) NOT NULL CHECK (valor >= 0),
    UNIQUE (id_entrega_cidade, id_bairro)
);

ALTER TABLE catalogo_pedidos_config
    ADD COLUMN IF NOT EXISTS id_produto_entrega integer REFERENCES produtos(id) ON DELETE SET NULL;
ALTER TABLE catalogo_pedidos_config ADD COLUMN IF NOT EXISTS entrega_gratis_acima numeric(12,2);
DO $$ BEGIN
    ALTER TABLE catalogo_pedidos_config ADD CONSTRAINT ck_entrega_gratis_acima
        CHECK (entrega_gratis_acima IS NULL OR entrega_gratis_acima >= 0);
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

CREATE TABLE IF NOT EXISTS cliente_enderecos (
    id          serial PRIMARY KEY,
    id_cliente  integer NOT NULL REFERENCES reserva_clientes(id) ON DELETE CASCADE,
    apelido     varchar(40),
    cep         varchar(8),
    logradouro  varchar(150) NOT NULL,
    numero      varchar(20) NOT NULL,
    complemento varchar(80),
    referencia  varchar(150),
    id_bairro   integer REFERENCES bairros(id),
    bairro      varchar(100),
    id_cidade   integer NOT NULL REFERENCES cidades(id),
    ativo       boolean NOT NULL DEFAULT true,
    criado_em   timestamptz NOT NULL DEFAULT now(),
    usado_em    timestamptz
);
CREATE INDEX IF NOT EXISTS ix_cliente_endereco ON cliente_enderecos (id_cliente) WHERE ativo;

ALTER TABLE pedidos ADD COLUMN IF NOT EXISTS id_cidade_entrega integer REFERENCES cidades(id);
ALTER TABLE pedidos ADD COLUMN IF NOT EXISTS id_bairro_entrega integer REFERENCES bairros(id);
ALTER TABLE pedidos ADD COLUMN IF NOT EXISTS id_endereco integer REFERENCES cliente_enderecos(id) ON DELETE SET NULL;
