-- 171 — Vales, parte 2: a EMISSÃO (o pedido, o pagamento confirmado e o código).
-- Idempotente. Cria tabela, duas colunas com padrão e permissões: não reescreve dado.
--
-- 🔑 **Regras escolhidas pelo dono (01/12/2026):** o valor sai SÓ da lista do modelo; a validade é
-- em meses, por modelo (padrão 6); emitem Administrador, Gerente e Salão; e o vale só vale depois
-- que alguém confirma o pagamento: até lá, ele não tem código e não se imprime.
--
-- 🔑 **`valor` e `valor_pago` são dois números.** O cartão de R$ 100 vendido por R$ 90 na promoção
-- vale 100 e trouxe 90: guardar um só erraria o saldo ou o dinheiro.
-- ⚠️ **Esta parte não lança nada em vendas nem no financeiro** (a receita contaria em dobro com o
-- consumo; falta a orientação do contador) e ainda não tem saldo nem baixa.

ALTER TABLE vale_modelos ADD COLUMN IF NOT EXISTS valores numeric(12,2)[] NOT NULL DEFAULT '{}';
ALTER TABLE vale_modelos ADD COLUMN IF NOT EXISTS validade_meses smallint NOT NULL DEFAULT 6
    CHECK (validade_meses BETWEEN 1 AND 60);

CREATE TABLE IF NOT EXISTS vales (
    id              bigserial PRIMARY KEY,
    id_unidade      integer NOT NULL REFERENCES unidades(id),
    -- ⚠️ RESTRICT: modelo com vale emitido não se apaga, só se inativa.
    id_modelo       integer NOT NULL REFERENCES vale_modelos(id) ON DELETE RESTRICT,
    situacao        varchar(12) NOT NULL DEFAULT 'AGUARDANDO'
                    CHECK (situacao IN ('AGUARDANDO', 'ATIVO', 'CANCELADO')),
    valor           numeric(12,2) NOT NULL CHECK (valor > 0),
    -- Copiada do modelo no pedido: mudar o modelo depois não muda o que foi combinado.
    validade_meses  smallint NOT NULL CHECK (validade_meses BETWEEN 1 AND 60),
    presenteia      varchar(80) NOT NULL,
    recebe          varchar(80),
    -- Nascem na confirmação do pagamento, os quatro juntos.
    codigo          varchar(20),
    validade        date,
    valor_pago      numeric(12,2) CHECK (valor_pago > 0),
    forma_pagamento varchar(10) CHECK (forma_pagamento IN ('PIX', 'DINHEIRO', 'CREDITO', 'DEBITO')),
    confirmado_em   timestamptz,
    confirmado_por  integer REFERENCES usuarios(id),
    motivo          varchar(300),
    cancelado_em    timestamptz,
    cancelado_por   integer REFERENCES usuarios(id),
    -- ⚠️ Idempotência (regra 8): a tela manda uma chave por janela aberta; o toque duplo devolve
    -- o mesmo vale.
    chave           varchar(60) NOT NULL,
    criado_em       timestamptz NOT NULL DEFAULT now(),
    criado_por      integer NOT NULL REFERENCES usuarios(id),
    CONSTRAINT ck_vale_pago CHECK (valor_pago IS NULL OR valor_pago <= valor),
    -- 🔑 Quem garante "sem pagamento, sem código" é o BANCO.
    CONSTRAINT ck_vale_ativo CHECK (
        (situacao = 'ATIVO' AND codigo IS NOT NULL AND validade IS NOT NULL AND valor_pago IS NOT NULL
         AND forma_pagamento IS NOT NULL AND confirmado_em IS NOT NULL AND confirmado_por IS NOT NULL)
        OR (situacao <> 'ATIVO' AND codigo IS NULL AND validade IS NULL AND confirmado_em IS NULL)),
    CONSTRAINT ck_vale_cancelado CHECK (
        situacao <> 'CANCELADO' OR (motivo IS NOT NULL AND cancelado_em IS NOT NULL AND cancelado_por IS NOT NULL))
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_vale_codigo ON vales (codigo) WHERE codigo IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS ux_vale_chave ON vales (id_unidade, chave);
CREATE INDEX IF NOT EXISTS ix_vale_lista ON vales (id_unidade, situacao, id DESC);
CREATE INDEX IF NOT EXISTS ix_vale_modelo ON vales (id_modelo);

-- Confirmar é chave À PARTE de emitir: o Salão nasce com as duas, e a casa tira a de confirmar se
-- quiser que uma pessoa emita e outra confira o dinheiro.
INSERT INTO permissoes (chave, modulo, descricao, ordem) VALUES
    ('vales.emitir',    'Portal de Clientes', 'Emitir, imprimir e cancelar vales ainda não pagos', 698),
    ('vales.confirmar', 'Portal de Clientes', 'Confirmar o pagamento do vale (gera o código)', 699)
ON CONFLICT (chave) DO UPDATE
    SET modulo = EXCLUDED.modulo, descricao = EXCLUDED.descricao, ordem = EXCLUDED.ordem;

INSERT INTO papel_permissoes (id_papel, chave)
SELECT p.id, x.chave
  FROM papeis p CROSS JOIN permissoes x
 WHERE p.sistema AND p.nome IN ('Administrador', 'Gerente', 'Salão')
   AND x.chave IN ('vales.emitir', 'vales.confirmar')
ON CONFLICT DO NOTHING;
