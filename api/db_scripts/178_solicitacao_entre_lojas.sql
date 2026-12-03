-- Botané 178 — a filial SOLICITA à matriz, e a remessa vira UM lote (origem por item). Idempotente.
--
-- 🔑 Pedido do dono (03/12/2026): "com a filial, temos a transferência entre lojas, mas não temos a solicitação, onde
-- a filial solicita os produtos para a matriz. A filial cria um lote com os produtos; a matriz gera um lote de
-- transferência com o que vai mandar, podendo adicionar novos e apontar quais não vão, e os pendentes ficam para um
-- novo lote gerado automaticamente. E a transferência sem solicitação, sempre tratar como um lote."
--
-- ⚠️ **A remessa saía de UM local só**: um envio com produtos da câmara e do seco virava DUAS remessas, e quem recebia
-- conferia dois papéis para uma viagem. Agora o local de origem é do ITEM; o do cabeçalho fica como o primeiro (as
-- telas e rotas antigas continuam lendo), e quem decide a saída no recebimento é o do item.

-- ---------------------------------------------------------------- a remessa como lote
ALTER TABLE transferencia_itens ADD COLUMN IF NOT EXISTS id_local_origem integer REFERENCES locais_estoque(id);
UPDATE transferencia_itens i
   SET id_local_origem = t.id_local_origem
  FROM transferencias t
 WHERE t.id = i.id_transferencia AND i.id_local_origem IS NULL;
ALTER TABLE transferencia_itens ALTER COLUMN id_local_origem SET NOT NULL;
-- O mesmo produto pode vir de dois locais na mesma remessa (duas linhas); do mesmo local, não.
ALTER TABLE transferencia_itens DROP CONSTRAINT IF EXISTS transferencia_itens_id_transferencia_id_produto_key;
CREATE UNIQUE INDEX IF NOT EXISTS ux_transferencia_item_origem
    ON transferencia_itens (id_transferencia, id_produto, id_local_origem);

-- ---------------------------------------------------------------- a solicitação
-- ABERTA (a matriz ainda não montou a remessa) → ATENDIDA (virou remessa) | CANCELADA.
CREATE TABLE IF NOT EXISTS transferencia_solicitacoes (
    id                      serial PRIMARY KEY,
    -- Quem pede (e recebe) e quem fornece.
    id_unidade_solicitante  integer NOT NULL REFERENCES unidades(id),
    id_local_destino        integer NOT NULL REFERENCES locais_estoque(id),
    id_unidade_fornecedora  integer NOT NULL REFERENCES unidades(id),
    status                  varchar(20) NOT NULL DEFAULT 'ABERTA'
                            CONSTRAINT ck_solicitacao_status CHECK (status IN ('ABERTA', 'ATENDIDA', 'CANCELADA')),
    observacao              text,
    -- 🔑 As pendências de um atendimento viram uma solicitação NOVA, sozinhas: esta coluna diz de qual nasceram.
    id_solicitacao_origem   integer REFERENCES transferencia_solicitacoes(id),
    -- Contra o toque duplo (a mesma chave devolve a mesma solicitação).
    chave                   uuid UNIQUE,
    criada_em               timestamptz NOT NULL DEFAULT now(),
    id_usuario_criacao      integer NOT NULL REFERENCES usuarios(id),
    atendida_em             timestamptz,
    id_usuario_atendimento  integer REFERENCES usuarios(id),
    chave_atendimento       uuid UNIQUE,
    id_transferencia        integer REFERENCES transferencias(id),
    cancelada_em            timestamptz,
    id_usuario_cancelamento integer REFERENCES usuarios(id),
    CONSTRAINT ck_solicitacao_lojas CHECK (id_unidade_solicitante <> id_unidade_fornecedora)
);
CREATE INDEX IF NOT EXISTS ix_solicitacao_solicitante ON transferencia_solicitacoes (id_unidade_solicitante, status);
CREATE INDEX IF NOT EXISTS ix_solicitacao_fornecedora ON transferencia_solicitacoes (id_unidade_fornecedora, status);

CREATE TABLE IF NOT EXISTS transferencia_solicitacao_itens (
    id              serial PRIMARY KEY,
    id_solicitacao  integer NOT NULL REFERENCES transferencia_solicitacoes(id) ON DELETE CASCADE,
    id_produto      integer NOT NULL REFERENCES produtos(id),
    quantidade      numeric(18,4) NOT NULL CONSTRAINT ck_solicitacao_item_qtd CHECK (quantidade > 0),
    observacao      text,
    -- No atendimento: quanto foi na remessa (0 = não foi). O que faltou vai para a solicitação das pendências.
    qtd_atendida    numeric(18,4),
    UNIQUE (id_solicitacao, id_produto)
);

-- A remessa que nasceu de uma solicitação aponta para ela (a remessa avulsa fica sem).
ALTER TABLE transferencias ADD COLUMN IF NOT EXISTS id_solicitacao integer REFERENCES transferencia_solicitacoes(id);

-- ---------------------------------------------------------------- a permissão
-- ⚠️ Pedir é outra coisa que mandar: quem só pede (a filial) não despacha mercadoria da casa. Quem já transfere ganha
-- o pedir de graça (como o receber, na 047), para o deploy não tirar nada de ninguém.
INSERT INTO permissoes (chave, modulo, descricao, ordem) VALUES
    ('estoque.solicitar', 'Estoque', 'Solicitar produtos a outra loja (a filial pede à matriz)', 352)
ON CONFLICT (chave) DO UPDATE
    SET modulo = EXCLUDED.modulo, descricao = EXCLUDED.descricao, ordem = EXCLUDED.ordem;

INSERT INTO papel_permissoes (id_papel, chave)
SELECT pp.id_papel, 'estoque.solicitar'
  FROM papel_permissoes pp
 WHERE pp.chave = 'estoque.transferencias'
ON CONFLICT DO NOTHING;
