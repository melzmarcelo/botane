-- 210 — Quanto tempo o cliente pretende ficar (pedido do dono, 11/12/2026):
-- "gostaria de uma opção para que o cliente selecione. na configuração podemos cadastrar as opções. E estas
-- opções ficariam disponíveis para o cliente selecionar, tendo uma de padrão."
--
-- 🔑 As opções NÃO substituem as faixas de permanência: uma opção sem minutos ("pelo horário") usa a faixa do
-- horário, como sempre foi. Sem opção nenhuma cadastrada, nada muda.
-- 🔑 A reserva GUARDA o tempo resolvido (`permanencia_min`) e o nome da opção (`duracao`): mudar a configuração
-- depois não muda quanto tempo uma reserva já marcada segura a mesa.
-- Idempotente: só cria.

CREATE TABLE IF NOT EXISTS reserva_duracoes (
    id         serial PRIMARY KEY,
    id_unidade integer     NOT NULL REFERENCES unidades(id) ON DELETE CASCADE,
    nome       varchar(40) NOT NULL,
    descricao  varchar(80),
    -- Nulo = "pelo horário": vale a faixa de permanência da hora da reserva.
    minutos    smallint,
    padrao     boolean     NOT NULL DEFAULT false,
    ordem      smallint    NOT NULL DEFAULT 0,
    CONSTRAINT ck_reserva_duracao_minutos CHECK (minutos IS NULL OR minutos BETWEEN 5 AND 720)
);
CREATE INDEX IF NOT EXISTS ix_reserva_duracoes_unidade ON reserva_duracoes (id_unidade, ordem);
-- Uma padrão por loja, no máximo.
CREATE UNIQUE INDEX IF NOT EXISTS ux_reserva_duracoes_padrao ON reserva_duracoes (id_unidade) WHERE padrao;

ALTER TABLE reservas ADD COLUMN IF NOT EXISTS permanencia_min smallint;
ALTER TABLE reservas ADD COLUMN IF NOT EXISTS duracao varchar(40);
