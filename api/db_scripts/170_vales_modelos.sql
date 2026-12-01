-- 170 — Vales, parte 1: o CADASTRO (o modelo do vale), no Portal de Clientes.
-- Idempotente. Só cria tabela e permissões: não reescreve dado.
--
-- 🔑 **Pedido do dono (01/12/2026):** *"Em Portal de Clientes, vamos criar o Menu Vales. Dentro
-- dele, Cadastro: o usuário vai cadastrar o nome, o período de vigência, colocar a imagem de
-- fundo que será impressa; sobre a imagem, configurar variáveis que vão aparecer conforme
-- seleção (Valor, Código, Validade, Nome e Quem irá receber — informações adicionadas depois)."*
--
-- 🔑 **Isto é o MODELO, não o vale.** Aqui não há código, saldo nem dinheiro: cada vale emitido
-- é outra tabela, da próxima parte.
-- ⚠️ `campos` guarda posição, largura e tamanho em PORCENTAGEM da imagem. Em pixel ou em
-- milímetro, trocar a arte por uma maior tiraria tudo do lugar.
-- ⚠️ A coluna da arte tem `url` no nome de propósito: é assim que `services/arquivos_orfaos.py`
-- descobre que o arquivo está em uso e não o oferece para apagar.

CREATE TABLE IF NOT EXISTS vale_modelos (
    id              serial PRIMARY KEY,
    id_unidade      integer NOT NULL REFERENCES unidades(id) ON DELETE CASCADE,
    nome            varchar(120) NOT NULL,
    -- Quando o modelo pode ser usado. Sem fim = sem prazo. ⚠️ Não é a validade de cada vale
    -- (a variável VALIDADE), que é definida na emissão.
    vigencia_de     date NOT NULL,
    vigencia_ate    date,
    ativo           boolean NOT NULL DEFAULT true,
    imagem_url      varchar(300),
    imagem_largura  integer CHECK (imagem_largura > 0),
    imagem_altura   integer CHECK (imagem_altura > 0),
    -- A largura no papel; a altura acompanha a proporção da arte. 148 mm = A6 deitado.
    largura_mm      numeric(6,2) NOT NULL DEFAULT 148 CHECK (largura_mm BETWEEN 40 AND 400),
    campos          jsonb NOT NULL DEFAULT '[]',
    criado_por      integer REFERENCES usuarios(id) ON DELETE SET NULL,
    criado_em       timestamptz NOT NULL DEFAULT now(),
    atualizado_em   timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_vale_modelo_vigencia CHECK (vigencia_ate IS NULL OR vigencia_ate >= vigencia_de)
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_vale_modelo_nome ON vale_modelos (id_unidade, lower(nome));

INSERT INTO permissoes (chave, modulo, descricao, ordem) VALUES
    ('vales.ver',    'Portal de Clientes', 'Ver o cadastro dos vales', 696),
    ('vales.editar', 'Portal de Clientes', 'Cadastrar vales e montar a arte deles', 697)
ON CONFLICT (chave) DO UPDATE
    SET modulo = EXCLUDED.modulo, descricao = EXCLUDED.descricao, ordem = EXCLUDED.ordem;

-- ⚠️ Concedido AQUI (ver 091). Emitir e dar baixa terão chaves próprias, nas próximas partes.
INSERT INTO papel_permissoes (id_papel, chave)
SELECT p.id, x.chave
  FROM papeis p CROSS JOIN permissoes x
 WHERE p.sistema AND p.nome IN ('Administrador', 'Gerente')
   AND x.chave IN ('vales.ver', 'vales.editar')
ON CONFLICT DO NOTHING;
