-- 225 (15/12/2026, pedido do dono): o menu PDV — a ponte entre o Botané e o PDV Legal.
-- Um ESPELHO só de leitura dos cadastros de lá (operação, financeiro, preço e impostos,
-- cadastros do produto), para ter tudo centralizado e conferir que os dois lados batem
-- antes de um dia ligar a exportação. Nada aqui escreve no PDV.
-- Só cria tabelas e uma permissão: idempotente, não reescreve dado.

-- Um registro de lá, como veio (sem campos de senha/token, cortados na gravação).
-- id_unidade = 0 para o que é da CONTA do PDV (vale para todas as lojas); a loja, para o
-- que é por filial (preço, promoções, taxas de entrega…).
CREATE TABLE IF NOT EXISTS pdv_espelho (
    id          bigserial    PRIMARY KEY,
    recurso     varchar(40)  NOT NULL,
    id_unidade  integer      NOT NULL DEFAULT 0,
    codigo      varchar(80)  NOT NULL,
    nome        varchar(250),
    ativo       boolean,
    dados       jsonb        NOT NULL,
    puxado_em   timestamptz  NOT NULL DEFAULT now(),
    UNIQUE (recurso, id_unidade, codigo)
);
CREATE INDEX IF NOT EXISTS ix_pdv_espelho_recurso ON pdv_espelho (recurso, id_unidade);

-- A última puxada de cada recurso: quando, quantos, o erro (se houve) e o raio-X dos campos
-- (quantos registros têm cada campo preenchido) — é a análise do que o PDV usa de fato.
CREATE TABLE IF NOT EXISTS pdv_espelho_puxadas (
    recurso     varchar(40)  NOT NULL,
    id_unidade  integer      NOT NULL DEFAULT 0,
    puxado_em   timestamptz  NOT NULL DEFAULT now(),
    registros   integer      NOT NULL DEFAULT 0,
    erro        text,
    campos      jsonb,
    PRIMARY KEY (recurso, id_unidade)
);

-- Os MODELOS da API (as páginas de ajuda da Tablet Cloud): campo, tipo, descrição e se é
-- obrigatório, de cada rota que interessa. É o que diz o que o PDV exige num envio.
CREATE TABLE IF NOT EXISTS pdv_modelos (
    rota        varchar(160) PRIMARY KEY,
    campos      jsonb        NOT NULL,
    erro        text,
    lido_em     timestamptz  NOT NULL DEFAULT now()
);

INSERT INTO permissoes (chave, modulo, descricao, ordem) VALUES
    ('pdv.consultar', 'PDV', 'PDV: ver o espelho dos cadastros do PDV (categorias, operação, financeiro, preço e impostos)', 1)
ON CONFLICT (chave) DO UPDATE
    SET modulo = EXCLUDED.modulo, descricao = EXCLUDED.descricao, ordem = EXCLUDED.ordem;

INSERT INTO papel_permissoes (id_papel, chave)
SELECT p.id, x.chave
  FROM papeis p CROSS JOIN permissoes x
 WHERE p.sistema AND x.chave = 'pdv.consultar' AND p.nome IN ('Administrador', 'Gerente')
ON CONFLICT DO NOTHING;
