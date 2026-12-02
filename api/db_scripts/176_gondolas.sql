-- 176 — Gôndolas: os locais de exposição, o planograma (fixo, por dia da semana, sazonal), a reposição e o
-- encerramento do dia. Idempotente. Colunas novas com padrão, tabelas novas e um motivo de perda.
--
-- 🔑 **Pedido do dono (02/12/2026):** *"controle de gôndolas: o usuário configura quais locais de estoque
-- são as gôndolas da loja e os produtos de cada uma; a gôndola é o local de onde o PDV retira o produto na
-- venda. Locais onde os produtos são sempre os mesmos (geladeira: 12 cervejas, 12 águas, 12 sucos) e outros
-- por dia da semana ou período (vitrine), além de sazonais. Um painel do que produzir e transferir para o
-- local, com o relatório do dia, e a transferência feita pelo sistema."* Escolhas dele: transfere com um
-- clique DEPOIS de repor (ajustando o que levou); enche até o alvo, com ponto de reposição opcional; produto
-- em duas gôndolas baixa da de maior prioridade; no fim do dia a pessoa confirma o que fica, volta ou sai.

ALTER TABLE locais_estoque ADD COLUMN IF NOT EXISTS exposicao boolean NOT NULL DEFAULT false;
-- De onde a gôndola é abastecida por padrão (a câmara, o estoque seco) — e para onde volta a sobra.
ALTER TABLE locais_estoque ADD COLUMN IF NOT EXISTS id_local_abastece integer REFERENCES locais_estoque(id);
-- Menor = primeiro. Decide de que gôndola a venda baixa quando o produto está em duas no mesmo dia.
ALTER TABLE locais_estoque ADD COLUMN IF NOT EXISTS prioridade_gondola smallint NOT NULL DEFAULT 100;

-- 🔑 O planograma, em três camadas: FIXO (todo dia), SEMANA (dias da semana, 1 = segunda … 7 = domingo) e
-- PERIODO (de/até, os sazonais). ⚠️ Num dia, vale a camada MAIS específica do produto naquela gôndola:
-- período > semana > fixo (a regra é do serviço, `services/gondolas.py`).
CREATE TABLE IF NOT EXISTS gondola_itens (
    id               bigserial PRIMARY KEY,
    id_local         integer NOT NULL REFERENCES locais_estoque(id) ON DELETE CASCADE,
    id_produto       integer NOT NULL REFERENCES produtos(id),
    tipo             varchar(8) NOT NULL CHECK (tipo IN ('FIXO', 'SEMANA', 'PERIODO')),
    dias             smallint[],
    data_de          date,
    data_ate         date,
    quantidade_alvo  numeric(18,4) NOT NULL CHECK (quantidade_alvo > 0),
    ponto_reposicao  numeric(18,4) CHECK (ponto_reposicao >= 0),
    ativo            boolean NOT NULL DEFAULT true,
    criado_em        timestamptz NOT NULL DEFAULT now(),
    criado_por       integer NOT NULL REFERENCES usuarios(id),
    atualizado_em    timestamptz,
    CONSTRAINT ck_gondola_camada CHECK (
        (tipo = 'FIXO' AND dias IS NULL AND data_de IS NULL AND data_ate IS NULL)
        OR (tipo = 'SEMANA' AND dias IS NOT NULL AND cardinality(dias) > 0 AND dias <@ ARRAY[1,2,3,4,5,6,7]::smallint[]
            AND data_de IS NULL AND data_ate IS NULL)
        OR (tipo = 'PERIODO' AND data_de IS NOT NULL AND data_ate IS NOT NULL AND data_ate >= data_de AND dias IS NULL)),
    CONSTRAINT ck_gondola_ponto CHECK (ponto_reposicao IS NULL OR ponto_reposicao < quantidade_alvo)
);
CREATE INDEX IF NOT EXISTS ix_gondola_itens_local ON gondola_itens (id_local) WHERE ativo;
CREATE INDEX IF NOT EXISTS ix_gondola_itens_produto ON gondola_itens (id_produto) WHERE ativo;
-- Um produto tem no máximo UMA linha fixa por gôndola (as de semana e período podem ser várias).
CREATE UNIQUE INDEX IF NOT EXISTS ux_gondola_fixo ON gondola_itens (id_local, id_produto) WHERE ativo AND tipo = 'FIXO';

-- Cada reposição ou encerramento lançado: o dia, quem e o que se fez (as transferências e perdas apontam
-- para cá pelo `origem_id`). ⚠️ Toque duplo: a tela manda uma chave por lançamento.
CREATE TABLE IF NOT EXISTS gondola_rodadas (
    id          bigserial PRIMARY KEY,
    id_unidade  integer NOT NULL REFERENCES unidades(id),
    tipo        varchar(12) NOT NULL CHECK (tipo IN ('REPOSICAO', 'ENCERRAMENTO')),
    data        date NOT NULL,
    itens       jsonb NOT NULL,
    chave       varchar(60) NOT NULL,
    criado_em   timestamptz NOT NULL DEFAULT now(),
    criado_por  integer NOT NULL REFERENCES usuarios(id)
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_gondola_rodada_chave ON gondola_rodadas (id_unidade, chave);
CREATE INDEX IF NOT EXISTS ix_gondola_rodadas ON gondola_rodadas (id_unidade, data DESC);

-- O que sai da vitrine no fim do dia é perda com nome.
INSERT INTO perda_motivos (nome)
SELECT 'SOBRA DE VITRINE' WHERE NOT EXISTS (SELECT 1 FROM perda_motivos WHERE lower(nome) = 'sobra de vitrine');

INSERT INTO permissoes (chave, modulo, descricao, ordem) VALUES
    ('gondolas.configurar', 'Estoque', 'Gôndolas: marcar os locais de exposição e montar o planograma', 365),
    ('gondolas.repor', 'Estoque', 'Gôndolas: ver a reposição, lançar as transferências e encerrar o dia', 366)
ON CONFLICT (chave) DO UPDATE
    SET modulo = EXCLUDED.modulo, descricao = EXCLUDED.descricao, ordem = EXCLUDED.ordem;

INSERT INTO papel_permissoes (id_papel, chave)
SELECT p.id, x.chave
  FROM papeis p
  JOIN (VALUES ('Administrador', 'gondolas.configurar'), ('Gerente', 'gondolas.configurar'),
               ('Administrador', 'gondolas.repor'), ('Gerente', 'gondolas.repor'), ('Salão', 'gondolas.repor'),
               ('Conferente / Estoque', 'gondolas.repor')) AS x(papel, chave)
    ON x.papel = p.nome
 WHERE p.sistema
ON CONFLICT DO NOTHING;

-- 🔑 Etapa 2 (02/12/2026): a CONFERÊNCIA rápida da gôndola (cega, pelo celular), que acerta o saldo com ajuste.
-- ⚠️ Mexe no razão: chave própria, com quem já ajusta estoque.
ALTER TABLE gondola_rodadas DROP CONSTRAINT IF EXISTS gondola_rodadas_tipo_check;
ALTER TABLE gondola_rodadas DROP CONSTRAINT IF EXISTS ck_gondola_rodada_tipo;
ALTER TABLE gondola_rodadas ADD CONSTRAINT ck_gondola_rodada_tipo
    CHECK (tipo IN ('REPOSICAO', 'ENCERRAMENTO', 'CONFERENCIA'));
-- A gôndola conferida (a rodada de conferência é de uma gôndola só).
ALTER TABLE gondola_rodadas ADD COLUMN IF NOT EXISTS id_local integer REFERENCES locais_estoque(id);

INSERT INTO permissoes (chave, modulo, descricao, ordem) VALUES
    ('gondolas.conferir', 'Estoque', 'Gôndolas: conferir o que tem na gôndola e acertar o saldo (ajuste)', 367)
ON CONFLICT (chave) DO UPDATE
    SET modulo = EXCLUDED.modulo, descricao = EXCLUDED.descricao, ordem = EXCLUDED.ordem;

INSERT INTO papel_permissoes (id_papel, chave)
SELECT p.id, 'gondolas.conferir'
  FROM papeis p
 WHERE p.sistema AND p.nome IN ('Administrador', 'Gerente', 'Conferente / Estoque')
ON CONFLICT DO NOTHING;
