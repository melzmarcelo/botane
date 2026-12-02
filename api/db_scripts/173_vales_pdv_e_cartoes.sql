-- 173 — Vales: o pagamento feito no PDV, com o número do cupom; quem presenteia, opcional.
-- Idempotente. Uma coluna nova (nula), a troca de uma checagem e um NOT NULL a menos: não reescreve dado.
--
-- 🔑 **Pedido do dono (02/12/2026):** no balcão, o vale é vendido no PDV como o produto
-- VALE-PRESENTE; depois de pago, o caixa emite no Botané com a forma "PDV" e, se quiser, o número
-- do cupom. ⚠️ O cupom é só referência para conferir com o PDV: não é obrigatório nem único (um
-- cupom pode ter vários vales).

ALTER TABLE vales ADD COLUMN IF NOT EXISTS cupom varchar(30);

-- A checagem da forma nasceu sem nome na 171 (o Postgres a chamou `vales_forma_pagamento_check`).
ALTER TABLE vales DROP CONSTRAINT IF EXISTS vales_forma_pagamento_check;
ALTER TABLE vales DROP CONSTRAINT IF EXISTS ck_vale_forma;
ALTER TABLE vales ADD CONSTRAINT ck_vale_forma
    CHECK (forma_pagamento IN ('PIX', 'DINHEIRO', 'CREDITO', 'DEBITO', 'PDV'));

-- O cupom só existe com a forma PDV.
ALTER TABLE vales DROP CONSTRAINT IF EXISTS ck_vale_cupom;
ALTER TABLE vales ADD CONSTRAINT ck_vale_cupom CHECK (cupom IS NULL OR forma_pagamento = 'PDV');

-- Quem presenteia passa a ser opcional (pedido do dono, 02/12/2026): no balcão, nem sempre se pergunta.
ALTER TABLE vales ALTER COLUMN presenteia DROP NOT NULL;

-- Venda pelo WhatsApp (pedido do dono, 02/12/2026): a conversa é no celular da loja, e o sistema só
-- entrega o PDF ao compartilhar do aparelho. O telefone é opcional, e o envio fica registrado (quem e
-- quando). ⚠️ "Enviado" quer dizer que a pessoa compartilhou: o sistema não vê a entrega.
ALTER TABLE vales ADD COLUMN IF NOT EXISTS telefone varchar(20);
ALTER TABLE vales ADD COLUMN IF NOT EXISTS enviado_em timestamptz;
ALTER TABLE vales ADD COLUMN IF NOT EXISTS enviado_por integer REFERENCES usuarios(id);

UPDATE permissoes SET descricao = 'Emitir, imprimir (também os cartões em branco), enviar pelo WhatsApp e cancelar vales ainda não pagos'
 WHERE chave = 'vales.emitir';

-- 🔑 Ver o código inteiro na tela é chave À PARTE (pedido do dono, 02/12/2026): é o que o caixa
-- copia no cartão escrito à mão, e quem o tem gasta o vale. Nasce com os mesmos papéis que emitem;
-- a casa tira de quem não deve ver, em Permissões.
INSERT INTO permissoes (chave, modulo, descricao, ordem) VALUES
    ('vales.ver_codigo', 'Portal de Clientes', 'Ver o código inteiro do vale pago (para escrever no cartão à mão)', 700)
ON CONFLICT (chave) DO UPDATE
    SET modulo = EXCLUDED.modulo, descricao = EXCLUDED.descricao, ordem = EXCLUDED.ordem;

INSERT INTO papel_permissoes (id_papel, chave)
SELECT p.id, 'vales.ver_codigo'
  FROM papeis p
 WHERE p.sistema AND p.nome IN ('Administrador', 'Gerente', 'Salão')
ON CONFLICT DO NOTHING;

-- ===========================================================================================
-- 🔑 Venda pelo SITE (pedido do dono, 02/12/2026): o cliente monta o vale no site (o app dos
-- catálogos), paga por Pix na chave que a loja configurou, envia o comprovante; a loja confere,
-- confirma o pagamento e envia o vale pelo WhatsApp (o fluxo de sempre da emissão).
-- ===========================================================================================

-- Quais modelos aparecem no site. Desligado por padrão: publicar é decisão da casa.
ALTER TABLE vale_modelos ADD COLUMN IF NOT EXISTS no_site boolean NOT NULL DEFAULT false;

-- A chave Pix e o liga/desliga, por loja. ⚠️ Recebedor (25) e cidade (15) têm o tamanho que o
-- padrão do Pix (BR Code) aceita: maior, o QR sai e o banco recusa.
CREATE TABLE IF NOT EXISTS vale_site_config (
    id_unidade      integer PRIMARY KEY REFERENCES unidades(id),
    ligado          boolean NOT NULL DEFAULT false,
    tipo_chave      varchar(10) CHECK (tipo_chave IN ('CPF', 'CNPJ', 'TELEFONE', 'EMAIL', 'ALEATORIA')),
    chave_pix       varchar(77),
    recebedor       varchar(25),
    cidade          varchar(15),
    instrucoes      varchar(500),
    atualizado_em   timestamptz NOT NULL DEFAULT now(),
    atualizado_por  integer REFERENCES usuarios(id),
    CONSTRAINT ck_vale_site_pix CHECK (
        NOT ligado OR (tipo_chave IS NOT NULL AND chave_pix IS NOT NULL AND recebedor IS NOT NULL
                       AND cidade IS NOT NULL))
);

-- O vale do site não tem usuário que o criou: tem o cliente (nome e telefone copiados do cadastro).
ALTER TABLE vales ALTER COLUMN criado_por DROP NOT NULL;
ALTER TABLE vales ADD COLUMN IF NOT EXISTS origem varchar(10) NOT NULL DEFAULT 'BALCAO';
ALTER TABLE vales DROP CONSTRAINT IF EXISTS ck_vale_origem;
ALTER TABLE vales ADD CONSTRAINT ck_vale_origem CHECK (origem IN ('BALCAO', 'SITE'));
ALTER TABLE vales ADD COLUMN IF NOT EXISTS comprador varchar(120);
ALTER TABLE vales DROP CONSTRAINT IF EXISTS ck_vale_autor;
ALTER TABLE vales ADD CONSTRAINT ck_vale_autor CHECK (
    (origem = 'BALCAO' AND criado_por IS NOT NULL)
    OR (origem = 'SITE' AND comprador IS NOT NULL AND telefone IS NOT NULL));
-- ⚠️ O token é o que o site guarda para acompanhar a compra e enviar o comprovante. Não abre o
-- código: o vale pronto só sai pela loja.
ALTER TABLE vales ADD COLUMN IF NOT EXISTS token varchar(64);
CREATE UNIQUE INDEX IF NOT EXISTS ux_vale_token ON vales (token) WHERE token IS NOT NULL;
-- `_url` no nome: é assim que a limpeza de arquivos órfãos sabe que o arquivo está em uso.
ALTER TABLE vales ADD COLUMN IF NOT EXISTS comprovante_url varchar(160);
ALTER TABLE vales ADD COLUMN IF NOT EXISTS comprovante_em timestamptz;
CREATE INDEX IF NOT EXISTS ix_vale_site_telefone ON vales (id_unidade, telefone) WHERE origem = 'SITE';

INSERT INTO permissoes (chave, modulo, descricao, ordem) VALUES
    ('vales.site', 'Portal de Clientes', 'Configurar a venda de vales pelo site (liga/desliga e a chave Pix)', 701)
ON CONFLICT (chave) DO UPDATE
    SET modulo = EXCLUDED.modulo, descricao = EXCLUDED.descricao, ordem = EXCLUDED.ordem;

-- ⚠️ Só o Administrador: quem troca a chave Pix decide para onde vai o dinheiro do cliente.
INSERT INTO papel_permissoes (id_papel, chave)
SELECT p.id, 'vales.site'
  FROM papeis p
 WHERE p.sistema AND p.nome = 'Administrador'
ON CONFLICT DO NOTHING;

-- ===========================================================================================
-- 🔑 O USO do vale (pedido do dono, 02/12/2026): o cliente apresenta o código no caixa; o caixa
-- confere o saldo no Botané, recebe no PDV com a forma VALE e registra aqui a baixa, com o número do
-- cupom. A baixa pode ser parcial, e um vale pode ser usado em vários cupons.
-- ===========================================================================================

-- 🔑 O saldo é o valor MENOS as baixas: nada se apaga. Corrigir é ESTORNAR (uma linha nova que
-- devolve a baixa), como no estoque.
CREATE TABLE IF NOT EXISTS vale_baixas (
    id              bigserial PRIMARY KEY,
    id_vale         bigint NOT NULL REFERENCES vales(id) ON DELETE RESTRICT,
    -- A loja onde o vale foi USADO (pode não ser a que vendeu).
    id_unidade      integer NOT NULL REFERENCES unidades(id),
    tipo            varchar(8) NOT NULL DEFAULT 'BAIXA' CHECK (tipo IN ('BAIXA', 'ESTORNO')),
    valor           numeric(12,2) NOT NULL CHECK (valor > 0),
    cupom           varchar(30),
    -- O estorno aponta para a baixa que devolve; uma baixa só se estorna uma vez.
    id_estornada    bigint REFERENCES vale_baixas(id),
    motivo          varchar(300),
    -- ⚠️ Toque duplo: a tela manda uma chave por baixa; a mesma chave devolve a mesma baixa.
    chave           varchar(60),
    criado_em       timestamptz NOT NULL DEFAULT now(),
    criado_por      integer NOT NULL REFERENCES usuarios(id),
    CONSTRAINT ck_vale_baixa_tipo CHECK (
        (tipo = 'BAIXA' AND cupom IS NOT NULL AND id_estornada IS NULL)
        OR (tipo = 'ESTORNO' AND id_estornada IS NOT NULL AND motivo IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS ix_vale_baixas_vale ON vale_baixas (id_vale, id);
CREATE INDEX IF NOT EXISTS ix_vale_baixas_cupom ON vale_baixas (id_unidade, cupom) WHERE cupom IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS ux_vale_baixa_estornada ON vale_baixas (id_estornada) WHERE id_estornada IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS ux_vale_baixa_chave ON vale_baixas (id_vale, chave) WHERE chave IS NOT NULL;

INSERT INTO permissoes (chave, modulo, descricao, ordem) VALUES
    ('vales.baixar',   'Portal de Clientes', 'Consultar o saldo pelo código e dar baixa no vale usado no caixa', 702),
    ('vales.estornar', 'Portal de Clientes', 'Estornar uma baixa de vale feita por engano', 703)
ON CONFLICT (chave) DO UPDATE
    SET modulo = EXCLUDED.modulo, descricao = EXCLUDED.descricao, ordem = EXCLUDED.ordem;

-- Quem atende o caixa baixa; estornar (devolver saldo) fica com quem gerencia.
INSERT INTO papel_permissoes (id_papel, chave)
SELECT p.id, x.chave
  FROM papeis p
  JOIN (VALUES ('Administrador', 'vales.baixar'), ('Gerente', 'vales.baixar'), ('Salão', 'vales.baixar'),
               ('Administrador', 'vales.estornar'), ('Gerente', 'vales.estornar')) AS x(papel, chave)
    ON x.papel = p.nome
 WHERE p.sistema
ON CONFLICT DO NOTHING;

-- 🔑 O AJUSTE do vencimento (pedido do dono, 02/12/2026): vencido não aceita baixa, mas quem tem a
-- permissão pode mudar a data (prorrogar, ou reativar um vencido). Cada ajuste fica registrado: a data
-- de antes, a nova, o motivo, quem e quando. ⚠️ Append-only, como as baixas.
CREATE TABLE IF NOT EXISTS vale_validades (
    id              bigserial PRIMARY KEY,
    id_vale         bigint NOT NULL REFERENCES vales(id) ON DELETE RESTRICT,
    id_unidade      integer NOT NULL REFERENCES unidades(id),
    validade_antes  date NOT NULL,
    validade_nova   date NOT NULL,
    motivo          varchar(300) NOT NULL,
    criado_em       timestamptz NOT NULL DEFAULT now(),
    criado_por      integer NOT NULL REFERENCES usuarios(id),
    CONSTRAINT ck_vale_validade_mudou CHECK (validade_nova <> validade_antes)
);
CREATE INDEX IF NOT EXISTS ix_vale_validades_vale ON vale_validades (id_vale, id);

INSERT INTO permissoes (chave, modulo, descricao, ordem) VALUES
    ('vales.prorrogar', 'Portal de Clientes', 'Ajustar a data de vencimento de um vale pago (prorrogar ou reativar vencido)', 704)
ON CONFLICT (chave) DO UPDATE
    SET modulo = EXCLUDED.modulo, descricao = EXCLUDED.descricao, ordem = EXCLUDED.ordem;

INSERT INTO papel_permissoes (id_papel, chave)
SELECT p.id, 'vales.prorrogar'
  FROM papeis p
 WHERE p.sistema AND p.nome IN ('Administrador', 'Gerente')
ON CONFLICT DO NOTHING;

-- 🔑 O relatório dos vales emitidos e usados (pedido do dono, 02/12/2026): tem o vendido, o recebido e o
-- saldo com os clientes. Administrador e Gerente.
INSERT INTO permissoes (chave, modulo, descricao, ordem) VALUES
    ('vales.relatorio', 'Portal de Clientes', 'Relatório dos vales emitidos e usados', 705)
ON CONFLICT (chave) DO UPDATE
    SET modulo = EXCLUDED.modulo, descricao = EXCLUDED.descricao, ordem = EXCLUDED.ordem;

INSERT INTO papel_permissoes (id_papel, chave)
SELECT p.id, 'vales.relatorio'
  FROM papeis p
 WHERE p.sistema AND p.nome IN ('Administrador', 'Gerente')
ON CONFLICT DO NOTHING;
