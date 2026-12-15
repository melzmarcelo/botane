-- 224 · Categorias do PDV (15/12/2026, pedido do dono).
-- "Para uma melhor utilização do sistema integrado com o PDV, e caso futuramente passaremos a utilizar o envio de
-- dados. Vamos criar o campo no produto Categoria do PDV, onde é diferente da categoria no botane. E nas tabelas de
-- apoio, criar o cadastro de categorias do pdv, que neste momento serão puxadas do pdv e vinculadas neste novo campo."
-- 🔑 É o GRUPO do cardápio do PDV Legal (`grupoprodutos/get`), espelhado: `codigo` é o código do grupo lá. Não se
-- confunde com `categorias` (a árvore do Botane, que organiza CMV e curva ABC).
-- Só cria tabela e coluna: idempotente, não reescreve dado.
CREATE TABLE IF NOT EXISTS pdv_categorias (
    id             serial PRIMARY KEY,
    codigo         varchar(20)  NOT NULL UNIQUE,    -- código do grupo no PDV
    nome           varchar(120) NOT NULL,
    ativo          boolean      NOT NULL DEFAULT true,
    puxada_em      timestamptz,                     -- última vez que veio do PDV
    criado_em      timestamptz  NOT NULL DEFAULT now(),
    atualizada_em  timestamptz  NOT NULL DEFAULT now()
);

ALTER TABLE produtos ADD COLUMN IF NOT EXISTS id_pdv_categoria integer REFERENCES pdv_categorias(id);
CREATE INDEX IF NOT EXISTS ix_produtos_pdv_categoria ON produtos (id_pdv_categoria) WHERE id_pdv_categoria IS NOT NULL;
