-- 181 — "De hora em hora" só em dias e horário escolhidos (03/12/2026).
--
-- 🔑 Pedido do dono: "na integração com o PDV, podemos configurar uma opção Hora em Hora em dias e
-- horários configurados. Exemplo: Ter - Sáb, das 9 às 18." A janela é OPCIONAL e só vale para a
-- frequência HORARIA: sem ela (as três colunas nulas), roda a cada hora o dia inteiro, como sempre.
--
-- ⚠️ As colunas são de `integracoes`, comuns ao Omie e ao PDV (a regra é uma só, em
-- `services/agenda_integracao.py`); hoje só a tela do PDV oferece a janela. Idempotente.

ALTER TABLE integracoes ADD COLUMN IF NOT EXISTS agenda_dias     smallint[];  -- 1 = segunda … 7 = domingo
ALTER TABLE integracoes ADD COLUMN IF NOT EXISTS agenda_hora_de  smallint;
ALTER TABLE integracoes ADD COLUMN IF NOT EXISTS agenda_hora_ate smallint;    -- inclusive: 18 = roda às 18h

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'ck_integracoes_janela') THEN
        ALTER TABLE integracoes ADD CONSTRAINT ck_integracoes_janela CHECK (
            (agenda_dias IS NULL AND agenda_hora_de IS NULL AND agenda_hora_ate IS NULL)
            OR (agenda_dias IS NOT NULL AND cardinality(agenda_dias) BETWEEN 1 AND 7
                AND agenda_dias <@ ARRAY[1,2,3,4,5,6,7]::smallint[]
                AND agenda_hora_de BETWEEN 0 AND 23 AND agenda_hora_ate BETWEEN 0 AND 23
                AND agenda_hora_de <= agenda_hora_ate));
    END IF;
END $$;
