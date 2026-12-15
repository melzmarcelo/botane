-- 223 · Melhorias: o canal interno de pedidos de ajuste, erro e processo novo (15/12/2026, pedido do dono).
-- "Para que alguem do cliente possa abrir tarefas de melhorias/ajustes/erros para que eu possa realizar daqui, sem que
-- as conversas fiquem perdidas no whatsapp." Cada pedido tem tela (ou processo novo), texto, fotos/arquivos e um
-- histórico (comentários e trocas de situação); o conector MCP lê e escreve, para o Claude analisar direto dali.
-- Só cria tabelas e permissões: idempotente, não reescreve dado.
CREATE TABLE IF NOT EXISTS melhorias (
    id             serial PRIMARY KEY,
    tipo           varchar(12)  NOT NULL CHECK (tipo IN ('ERRO', 'AJUSTE', 'MELHORIA', 'PROCESSO')),
    titulo         varchar(160) NOT NULL,
    descricao      text         NOT NULL,
    tela           varchar(120),          -- endereço da tela (ex.: /pedidos), nulo = processo novo / geral
    tela_nome      varchar(120),
    prioridade     varchar(8)   NOT NULL DEFAULT 'NORMAL' CHECK (prioridade IN ('BAIXA', 'NORMAL', 'ALTA', 'URGENTE')),
    situacao       varchar(12)  NOT NULL DEFAULT 'ABERTA'
                   CHECK (situacao IN ('ABERTA', 'EM_ANALISE', 'FAZENDO', 'AGUARDANDO', 'NO_AR', 'CONCLUIDA', 'CANCELADA')),
    versao         varchar(20),           -- em que versão foi ao ar
    id_unidade     integer      REFERENCES unidades(id),   -- a loja de onde se abriu (informativo)
    criado_por     integer      REFERENCES usuarios(id),
    criado_em      timestamptz  NOT NULL DEFAULT now(),
    atualizada_em  timestamptz  NOT NULL DEFAULT now(),
    concluida_em   timestamptz
);
CREATE INDEX IF NOT EXISTS ix_melhorias_situacao ON melhorias (situacao, atualizada_em DESC);

-- O histórico: comentário de gente, comentário do Claude pelo conector e troca de situação (de → para).
CREATE TABLE IF NOT EXISTS melhoria_eventos (
    id            serial PRIMARY KEY,
    id_melhoria   integer      NOT NULL REFERENCES melhorias(id) ON DELETE CASCADE,
    texto         text,
    de_situacao   varchar(12),
    para_situacao varchar(12),
    pelo_conector boolean      NOT NULL DEFAULT false,
    criado_por    integer      REFERENCES usuarios(id),
    criado_em     timestamptz  NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_melhoria_eventos ON melhoria_eventos (id_melhoria, criado_em);

-- Fotos e arquivos. O arquivo mora em `arquivos` com o prefixo `melhoria-` (privado: só sai por rota com login).
CREATE TABLE IF NOT EXISTS melhoria_anexos (
    id            serial PRIMARY KEY,
    id_melhoria   integer      NOT NULL REFERENCES melhorias(id) ON DELETE CASCADE,
    id_evento     integer      REFERENCES melhoria_eventos(id) ON DELETE SET NULL,
    arquivo       varchar(200) NOT NULL,
    nome_original varchar(200),
    tipo          varchar(80)  NOT NULL,
    bytes         integer      NOT NULL,
    criado_por    integer      REFERENCES usuarios(id),
    criado_em     timestamptz  NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_melhoria_anexos ON melhoria_anexos (id_melhoria);

INSERT INTO permissoes (chave, modulo, descricao, ordem) VALUES
    ('melhorias.abrir', 'Administração', 'Melhorias: ver, abrir pedidos de ajuste/erro, comentar e anexar', 75),
    ('melhorias.gerir', 'Administração', 'Melhorias: mudar a situação e a prioridade dos pedidos', 76)
ON CONFLICT (chave) DO UPDATE
    SET modulo = EXCLUDED.modulo, descricao = EXCLUDED.descricao, ordem = EXCLUDED.ordem;

INSERT INTO papel_permissoes (id_papel, chave)
SELECT p.id, x.chave
  FROM papeis p CROSS JOIN permissoes x
 WHERE p.sistema AND (
       (x.chave = 'melhorias.abrir' AND p.nome IN ('Administrador', 'Gerente'))
    OR (x.chave = 'melhorias.gerir' AND p.nome = 'Administrador'))
ON CONFLICT DO NOTHING;
