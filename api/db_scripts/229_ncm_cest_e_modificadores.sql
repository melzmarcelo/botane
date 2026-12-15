-- 229 (15/12/2026, pedido do dono): descrição do NCM e do CEST, e os modificadores do PDV nos adicionais do produto.
-- Só cria tabela e coluna: idempotente, não reescreve dado.

-- Tabelas oficiais (carregadas de `api/dados/fiscal/tabelas_fiscais.json.gz` pelo serviço `tabelas_fiscais`, na
-- primeira consulta): NCM da Receita/Siscomex (só os códigos de 8 dígitos) e CEST do Convênio ICMS 142/18.
CREATE TABLE IF NOT EXISTS ncm_tabela (
    codigo    char(8) PRIMARY KEY,
    descricao text NOT NULL,          -- a do próprio código ("Outros")
    completa  text NOT NULL           -- com os níveis de cima, para ler e para buscar
);
CREATE TABLE IF NOT EXISTS cest_tabela (
    codigo    char(7) PRIMARY KEY,
    ncm       text NOT NULL,          -- como o Convênio escreve: um ou vários códigos/posições
    descricao text NOT NULL
);
CREATE TABLE IF NOT EXISTS tabelas_fiscais_versao (
    tabela     varchar(10) PRIMARY KEY,
    versao     text NOT NULL,
    carregada_em timestamptz NOT NULL DEFAULT now()
);

-- Modificadores do PDV ↔ adicionais do produto.
-- `so_pdv`: grupo que existe só no caixa do PDV (observações como "bem quente", "ponto da carne") — o cliente NÃO o
-- vê no site nem na mesa. Os importados do PDV nascem assim; quem quiser oferecê-lo no cardápio tira a marca.
ALTER TABLE produto_adicionais_grupos ADD COLUMN IF NOT EXISTS so_pdv boolean NOT NULL DEFAULT false;
-- Observação (texto na comanda, sem preço) × adicional (soma no preço) — a classificação do PDV (O / A).
ALTER TABLE produto_adicionais_grupos ADD COLUMN IF NOT EXISTS observacao boolean NOT NULL DEFAULT false;
ALTER TABLE produto_adicionais_grupos ADD COLUMN IF NOT EXISTS codigo_pdv varchar(20);   -- codGrupo do modificador
ALTER TABLE produto_adicionais_opcoes ADD COLUMN IF NOT EXISTS codigo_pdv varchar(20);   -- codmodificador
