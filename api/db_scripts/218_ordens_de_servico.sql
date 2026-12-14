-- 218 — A ordem de serviço do pedido (etapa 3 do estudo de pedidos, 14/12/2026).
--
-- 🔑 Decisões do dono (docs/pedidos-os-estudo.md): a OS nasce com o pagamento (2: "pode ser feito já no sinal"),
--    UMA por pedido com blocos por setor, como o modelo dele (4), e é SÓ checklist — não lança produção no estoque (5).
--    A impressão sai SEM valores monetários (11).
-- 🔑 Tela: cronograma por calendário e por produto (duas OS com o mesmo produto = produz uma vez). Todas as linhas
--    marcadas = OS PRONTA, e o pedido passa a "aguardando entrega" (fase calculada, como a de pagamento: a situação
--    gravada do pedido não muda).
-- ⚠️ Sem carga retroativa: o pedido confirmado antes desta migração ganha OS pelo botão "Gerar OS" do pedido.

CREATE TABLE IF NOT EXISTS ordens_servico (
    id            serial PRIMARY KEY,
    id_unidade    integer NOT NULL REFERENCES unidades(id),
    -- 🔑 Uma por pedido (decisão 4) — idempotência do banco (regra 8). O número da OS é o do pedido.
    id_pedido     integer NOT NULL UNIQUE REFERENCES pedidos(id) ON DELETE CASCADE,
    situacao      varchar(10) NOT NULL DEFAULT 'ABERTA' CHECK (situacao IN ('ABERTA', 'PRONTA', 'CANCELADA')),
    -- O dia de PRODUZIR (o cronograma ordena por ele). Nasce o dia da entrega; a casa adianta quando precisa.
    produzir_em   date NOT NULL,
    observacao    varchar(500),
    criado_por    integer REFERENCES usuarios(id),
    criado_em     timestamptz NOT NULL DEFAULT now(),
    pronta_em     timestamptz,
    pronta_por    integer REFERENCES usuarios(id),
    cancelada_em  timestamptz,
    atualizado_em timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_ordens_servico_dia ON ordens_servico (id_unidade, situacao, produzir_em);

CREATE TABLE IF NOT EXISTS ordem_servico_itens (
    id              serial PRIMARY KEY,
    id_os           integer NOT NULL REFERENCES ordens_servico(id) ON DELETE CASCADE,
    -- ITEM = uma linha do pedido; SEPARACAO = a última linha do checklist (conferido, embalado, etiquetado).
    tipo            varchar(10) NOT NULL DEFAULT 'ITEM' CHECK (tipo IN ('ITEM', 'SEPARACAO')),
    id_pedido_item  integer REFERENCES pedido_itens(id) ON DELETE SET NULL,
    id_produto      integer REFERENCES produtos(id),
    nome            varchar(200) NOT NULL,
    quantidade      numeric(14, 3),
    observacao      varchar(300),
    -- O setor que produz, congelado na geração (do cadastro do produto: o de produção, senão o do produto).
    id_setor        integer REFERENCES setores(id),
    setor           varchar(80),
    ordem           integer NOT NULL DEFAULT 0,
    feito_em        timestamptz,
    feito_por       integer REFERENCES usuarios(id)
);
CREATE INDEX IF NOT EXISTS ix_ordem_servico_itens_os ON ordem_servico_itens (id_os, ordem);

INSERT INTO permissoes (chave, modulo, descricao, ordem) VALUES
    ('pedidos.producao', 'Portal de Clientes',
     'Ver as ordens de serviço dos pedidos, marcar o checklist e imprimir (sem valores)', 708)
ON CONFLICT (chave) DO UPDATE SET descricao = EXCLUDED.descricao, modulo = EXCLUDED.modulo;
-- Quem já opera pedidos ou registra/agenda a produção vê e marca as OS.
INSERT INTO papel_permissoes (id_papel, chave)
SELECT DISTINCT pp.id_papel, 'pedidos.producao' FROM papel_permissoes pp
 WHERE pp.chave IN ('pedidos.operar', 'producao.registrar', 'producao.agenda')
ON CONFLICT DO NOTHING;
