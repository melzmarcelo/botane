-- 205 · Anexos das contas a pagar e a receber (11/12/2026, pedido do dono).
-- "CONTAS A PAGAR e receber, PERMITIR UPLOAD DE ARQUIVOS desde sua criação. Pois ao fazer um lançamento as vezes
-- é necessario anexar algum comprovante, depois algum recibo e assim por diante."
-- Vários arquivos por lançamento, a qualquer momento. O arquivo mora em `arquivos` (banco), com o prefixo
-- `anexo-financeiro-` (privado: só sai por rota com login). `origem` diz de quem é: PAGAR = contas_pagar.id,
-- RECEBER = consumo_lotes.id (o lote de cobrança). O comprovante do pagamento (contas_pagar.comprovante, 163)
-- continua onde está. Só cria a tabela: idempotente, não reescreve dado.
CREATE TABLE IF NOT EXISTS financeiro_anexos (
    id            bigserial PRIMARY KEY,
    id_unidade    integer      NOT NULL REFERENCES unidades(id),
    origem        varchar(10)  NOT NULL CHECK (origem IN ('PAGAR', 'RECEBER')),
    id_registro   integer      NOT NULL,
    arquivo       varchar(200) NOT NULL,
    nome_original varchar(200),
    tipo          varchar(80)  NOT NULL,
    bytes         integer      NOT NULL,
    descricao     varchar(200),
    criado_por    integer      REFERENCES usuarios(id),
    criado_em     timestamptz  NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS financeiro_anexos_registro ON financeiro_anexos (origem, id_registro);
