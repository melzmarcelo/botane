-- 221 — Montagem do espaço e desconto por quantidade nos orçamentos e pedidos digitados (pedido do dono, 15/12/2026).
--
-- 🔑 Montagem: o serviço de montar o espaço do evento, um valor ao lado da taxa de entrega. Não entra em desconto.
-- 🔑 Desconto por quantidade (a regra da casa): produto pedido ACIMA de 50 unidades tem 10% de desconto — SÓ nas
--    unidades que passam de 50. Entregas e bebidas não entram. Configurável por loja (limite, percentual e as
--    categorias que ficam de fora; a categoria vale com as filhas). Cada orçamento/pedido pode desligar o seu.
-- ⚠️ Idempotente. Os pedidos e versões antigos ficam com montagem 0 e desconto por quantidade 0 — o total deles
--    não muda.

ALTER TABLE pedidos ADD COLUMN IF NOT EXISTS taxa_montagem numeric(12,2) NOT NULL DEFAULT 0;
ALTER TABLE pedidos ADD COLUMN IF NOT EXISTS desconto_quantidade numeric(12,2) NOT NULL DEFAULT 0;
ALTER TABLE orcamento_versoes ADD COLUMN IF NOT EXISTS taxa_montagem numeric(12,2) NOT NULL DEFAULT 0;
ALTER TABLE orcamento_versoes ADD COLUMN IF NOT EXISTS desconto_quantidade numeric(12,2) NOT NULL DEFAULT 0;
-- A versão guarda se a regra valia para ela (a caixinha): reabrir para editar mostra igual.
ALTER TABLE orcamento_versoes ADD COLUMN IF NOT EXISTS aplicar_desconto_quantidade boolean NOT NULL DEFAULT true;

DO $$ BEGIN
    ALTER TABLE pedidos ADD CONSTRAINT ck_pedido_montagem CHECK (taxa_montagem >= 0 AND desconto_quantidade >= 0);
EXCEPTION WHEN duplicate_object THEN NULL; END $$;
DO $$ BEGIN
    ALTER TABLE orcamento_versoes ADD CONSTRAINT ck_orcamento_montagem
        CHECK (taxa_montagem >= 0 AND desconto_quantidade >= 0);
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

CREATE TABLE IF NOT EXISTS regra_desconto_quantidade (
    id_unidade            integer PRIMARY KEY REFERENCES unidades(id) ON DELETE CASCADE,
    ativo                 boolean NOT NULL DEFAULT false,
    -- Acima disto (por produto), as unidades que passam ganham o desconto.
    a_partir_de           numeric(12,3) NOT NULL DEFAULT 50 CHECK (a_partir_de >= 0),
    percentual            numeric(5,2) NOT NULL DEFAULT 10 CHECK (percentual > 0 AND percentual <= 100),
    -- Categorias que NÃO entram (com as filhas). Item livre (sem produto) entra.
    categorias_excluidas  integer[] NOT NULL DEFAULT '{}',
    atualizado_por        integer REFERENCES usuarios(id),
    atualizado_em         timestamptz NOT NULL DEFAULT now()
);

-- 🔑 A regra da casa já vem LIGADA em cada loja, com as bebidas e os serviços (entregas) de fora — pelos nomes das
-- categorias. Só para loja que ainda não tem linha: rodar de novo não desfaz o que a casa mudou.
INSERT INTO regra_desconto_quantidade (id_unidade, ativo, a_partir_de, percentual, categorias_excluidas)
SELECT u.id, true, 50, 10,
       COALESCE((SELECT array_agg(c.id ORDER BY c.id) FROM categorias c
                  WHERE c.id_pai IS NULL
                    AND (upper(c.nome) LIKE 'BEBIDAS%' OR upper(c.nome) IN
                         ('VINHOS E ESPUMANTES', 'CERVEJAS E DESTILADOS', 'SERVIÇOS'))), '{}')
  FROM unidades u
ON CONFLICT (id_unidade) DO NOTHING;

INSERT INTO permissoes (chave, modulo, descricao, ordem) VALUES
    ('pedidos.regras', 'Portal de Clientes',
     'Configurar o desconto por quantidade dos orçamentos e pedidos digitados', 708)
ON CONFLICT (chave) DO UPDATE SET descricao = EXCLUDED.descricao, modulo = EXCLUDED.modulo;
INSERT INTO papel_permissoes (id_papel, chave)
SELECT p.id, 'pedidos.regras' FROM papeis p WHERE p.sistema AND p.nome IN ('Administrador', 'Gerente')
ON CONFLICT DO NOTHING;
