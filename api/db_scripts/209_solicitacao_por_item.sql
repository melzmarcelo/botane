-- 209 — Solicitação entre lojas POR ITEM, remessa programada com data de envio (11/12/2026).
--
-- 🔑 Pedido do dono: "tudo na tela de solicitação, remessa vira um status … não criar uma solicitação, e sim uma
-- lista de produtos solicitados, onde todos estes itens podem entrar em uma remessa. Nesta remessa colocar a data
-- para envio … os itens solicitados podem ter 3 destinos: remessa com a quantidade ou maior (em lote), ordem de
-- compra, ou remessa a menos com o restante numa ordem de compra e numa nova solicitação."
--
-- ⚠️ Só ACRESCENTA: a tabela nova, duas colunas na remessa e a cópia das solicitações ainda ABERTAS (itens sem
-- atendimento) para a lista nova. As tabelas da 178 ficam como histórico — nada é apagado. Idempotente: a cópia
-- marca de onde veio (`id_solicitacao_antiga`) e não repete.

-- A remessa PROGRAMADA: montada, com data para sair, ainda mexível. Só ao "Enviar" vira EM_TRANSITO (e só então
-- conta como em trânsito e a filial pode receber). `status` não tem CHECK (047): estado novo não pede ALTER.
ALTER TABLE transferencias ADD COLUMN IF NOT EXISTS data_envio date;

CREATE TABLE IF NOT EXISTS solicitacao_itens (
    id                      bigserial PRIMARY KEY,
    id_unidade_solicitante  integer NOT NULL REFERENCES unidades(id),
    id_unidade_fornecedora  integer NOT NULL REFERENCES unidades(id),
    id_produto              integer NOT NULL REFERENCES produtos(id),
    -- Na unidade de ESTOQUE do produto: é nela que a remessa anda.
    quantidade              numeric(18,4) NOT NULL CONSTRAINT ck_solic_item_qtd CHECK (quantidade > 0),
    urgencia                varchar(12) NOT NULL DEFAULT 'SEMANA'
                            CONSTRAINT ck_solic_item_urgencia CHECK (urgencia IN ('HOJE', 'SEMANA', 'PODE_ESPERAR')),
    observacao              varchar(300),
    -- SOLICITADO → EM_REMESSA → RECEBIDO; SOLICITADO ⇄ AGUARDANDO_COMPRA; qualquer aberto → CANCELADO.
    status                  varchar(20) NOT NULL DEFAULT 'SOLICITADO'
                            CONSTRAINT ck_solic_item_status CHECK (status IN
                                ('SOLICITADO', 'AGUARDANDO_COMPRA', 'EM_REMESSA', 'RECEBIDO', 'CANCELADO')),
    -- O que ficou de uma remessa a menos nasce como item NOVO apontando para o original.
    id_item_origem          bigint REFERENCES solicitacao_itens(id),
    id_transferencia        integer REFERENCES transferencias(id) ON DELETE SET NULL,
    qtd_remessa             numeric(18,4),
    id_ordem_item           bigint REFERENCES ordem_compra_itens(id),
    -- A frase que a tela mostra ao lado ("Aguardando compra", "Comprado em 11/12 — pronto para enviar").
    anotacao                varchar(300),
    chave                   uuid UNIQUE,
    criado_em               timestamptz NOT NULL DEFAULT now(),
    criado_por              integer NOT NULL REFERENCES usuarios(id),
    cancelado_em            timestamptz,
    cancelado_por           integer REFERENCES usuarios(id),
    motivo_cancelamento     varchar(300),
    id_solicitacao_antiga   integer REFERENCES transferencia_solicitacoes(id),
    CONSTRAINT ck_solic_item_lojas CHECK (id_unidade_solicitante <> id_unidade_fornecedora)
);
CREATE INDEX IF NOT EXISTS ix_solic_item_fornecedora ON solicitacao_itens (id_unidade_fornecedora, status);
CREATE INDEX IF NOT EXISTS ix_solic_item_solicitante ON solicitacao_itens (id_unidade_solicitante, status);
CREATE INDEX IF NOT EXISTS ix_solic_item_remessa ON solicitacao_itens (id_transferencia) WHERE id_transferencia IS NOT NULL;
CREATE INDEX IF NOT EXISTS ix_solic_item_ordem ON solicitacao_itens (id_ordem_item) WHERE id_ordem_item IS NOT NULL;

-- As solicitações ABERTAS da tela antiga entram na lista nova, item a item. As atendidas e canceladas ficam só
-- como histórico (a remessa delas já existe).
INSERT INTO solicitacao_itens
       (id_unidade_solicitante, id_unidade_fornecedora, id_produto, quantidade, observacao,
        criado_em, criado_por, id_solicitacao_antiga)
SELECT s.id_unidade_solicitante, s.id_unidade_fornecedora, i.id_produto, i.quantidade,
       left(concat_ws(' · ', nullif(trim(i.observacao), ''), nullif(trim(s.observacao), '')), 300),
       s.criada_em, s.id_usuario_criacao, s.id
  FROM transferencia_solicitacoes s
  JOIN transferencia_solicitacao_itens i ON i.id_solicitacao = s.id
 WHERE s.status = 'ABERTA'
   AND NOT EXISTS (SELECT 1 FROM solicitacao_itens n WHERE n.id_solicitacao_antiga = s.id);
