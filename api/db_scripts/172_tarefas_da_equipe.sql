-- 172 — Operação simples, etapas 2 e 3: a tela de tarefas da equipe.
--
-- 🔑 **Pedido do dono (01/12/2026):** *"deixar tudo mais simples e bem fácil e com menos cliques
-- e entraves"*. Estudo em `docs/operacional-estudo.md`. Idempotente.
-- ⚠️ 170 e 171 são dos Vales. Depende da 169 (`producao.registrar`).

-- ---------------------------------------------------------------- a tela simples é do PAPEL
--
-- ⚠️ Muda só o que se VÊ: permissão continua sendo permissão, e quem decide é o servidor. Quem
-- tem vários papéis só entra nela se TODOS estiverem marcados (`/auth/me`).
ALTER TABLE papeis ADD COLUMN IF NOT EXISTS tela_simples boolean NOT NULL DEFAULT false;

-- ---------------------------------------------------------------- cada envio da equipe
--
-- 🔑 Uma linha por envio, e ela faz três coisas: impede o lançamento em dobro (o índice único:
-- toque repetido e internet ruim mandam o mesmo pedido outra vez), conta "o que eu fiz hoje" e
-- guarda o que desfazer. A regra 8 do projeto: idempotência é do BANCO, não da tela.
-- ⚠️ `conteudo` é o hash do que foi enviado: a mesma chave com OUTRO conteúdo é recusada, em vez
-- de devolver o resultado do envio anterior como se fosse deste.
CREATE TABLE IF NOT EXISTS tarefa_envios (
    id           bigserial PRIMARY KEY,
    id_unidade   integer NOT NULL REFERENCES unidades(id),
    id_usuario   integer NOT NULL REFERENCES usuarios(id),
    chave        uuid NOT NULL,
    conteudo     char(64) NOT NULL,
    tipo         varchar(16) NOT NULL
                 CHECK (tipo IN ('PRODUCAO', 'TRANSFERENCIA', 'PEDIDO', 'PERDA')),
    resumo       varchar(300) NOT NULL DEFAULT '',
    -- O que nasceu: produção, movimentos, remessas ou pedidos. É por aqui que se desfaz.
    referencias  jsonb NOT NULL DEFAULT '{}'::jsonb,
    resposta     jsonb NOT NULL DEFAULT '{}'::jsonb,
    criado_em    timestamptz NOT NULL DEFAULT now(),
    desfeito_em  timestamptz
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_tarefa_envio ON tarefa_envios (id_usuario, chave);
CREATE INDEX IF NOT EXISTS ix_tarefa_envio_do_dia
    ON tarefa_envios (id_usuario, id_unidade, criado_em DESC);

-- ---------------------------------------------------------------- "Terminei" de contar
--
-- 🔑 Quem conta avisa que acabou; quem FECHA continua sendo quem tem `estoque.ajuste`.
CREATE TABLE IF NOT EXISTS inventario_terminos (
    id_inventario integer NOT NULL REFERENCES inventarios(id) ON DELETE CASCADE,
    id_usuario    integer NOT NULL REFERENCES usuarios(id),
    terminado_em  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (id_inventario, id_usuario)
);

-- ---------------------------------------------------------------- papéis prontos
--
-- Um por função, já na tela simples. ⚠️ NÃO são papéis de fábrica: a casa edita e apaga.
-- ⚠️ A permissão só entra no papel que ESTE script acabou de criar. Com o nome já usado pela
-- casa, nada muda: somar permissão a um papel existente ampliaria o acesso de quem já o tem.
WITH modelo (nome, descricao, chaves) AS (VALUES
    ('Equipe: Produção', 'Registra o que foi produzido e imprime as etiquetas.',
     ARRAY['producao.registrar', 'etiquetas.imprimir']),
    ('Equipe: Movimentação', 'Transfere entre locais e recebe remessas de outra loja.',
     ARRAY['estoque.transferencias', 'estoque.transferencia_receber']),
    ('Equipe: Pedido de compra', 'Pede o que está faltando; a compra passa pela aprovação.',
     ARRAY['compras.ordem_solicitar']),
    ('Equipe: Contagem', 'Conta o inventário; quem fecha é o gestor.',
     ARRAY['estoque.inventario'])
), criados AS (
    INSERT INTO papeis (nome, descricao, sistema, tela_simples)
    SELECT m.nome, m.descricao, false, true FROM modelo m
     WHERE NOT EXISTS (SELECT 1 FROM papeis p WHERE lower(p.nome) = lower(m.nome))
    RETURNING id, nome
)
INSERT INTO papel_permissoes (id_papel, chave)
SELECT c.id, x.chave
  FROM criados c
  JOIN modelo m ON m.nome = c.nome
  CROSS JOIN LATERAL unnest(m.chaves) AS x(chave)
ON CONFLICT DO NOTHING;
