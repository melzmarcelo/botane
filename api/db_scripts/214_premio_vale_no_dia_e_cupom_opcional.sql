-- 214 (14/12/2026) — dois pedidos do dono, sem relação entre si, numa migração só.
--
-- 1) Fidelidade: "já disponibilizar o prêmio assim que conseguir completar os 10, não somente no próximo dia".
--    O código novo grava `vale_de` = o dia do 10º check-in. Os prêmios JÁ emitidos e ainda não usados nem vencidos,
--    que valiam "a partir de amanhã", passam a valer desde o dia em que foram ganhos. Idempotente: só toca quem ainda
--    está com `vale_de` depois do dia da emissão.
UPDATE fidelidade_premios
   SET vale_de = (emitido_em AT TIME ZONE 'America/Sao_Paulo')::date
 WHERE usado_em IS NULL
   AND vale_de > (emitido_em AT TIME ZONE 'America/Sao_Paulo')::date
   AND vence_em >= (now() AT TIME ZONE 'America/Sao_Paulo')::date;

-- 2) Vales: "no usar o vale, o número do cupom tornar opcional". A 173 exigia o cupom na BAIXA; continua só
--    referência para conferir com o PDV.
ALTER TABLE vale_baixas DROP CONSTRAINT IF EXISTS ck_vale_baixa_tipo;
ALTER TABLE vale_baixas ADD CONSTRAINT ck_vale_baixa_tipo CHECK (
    (tipo = 'BAIXA' AND id_estornada IS NULL)
    OR (tipo = 'ESTORNO' AND id_estornada IS NOT NULL AND motivo IS NOT NULL));
