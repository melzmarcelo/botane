-- 235 — Produzir com ficha provisória (17/12/2026, último item do Lote 4 da análise de agilidade).
-- Opção da loja, NASCE DESLIGADA: com ela, o produto que ainda não tem ficha HOMOLOGADA se produz
-- pela última versão em RASCUNHO. O consumo dos insumos é o real (sai do razão ao custo de sempre);
-- o que fica provisório é a RECEITA. A produção leva a marca, e o Início cobra a homologação.
ALTER TABLE parametros ADD COLUMN IF NOT EXISTS produzir_ficha_rascunho boolean NOT NULL DEFAULT false;
ALTER TABLE producoes ADD COLUMN IF NOT EXISTS ficha_provisoria boolean NOT NULL DEFAULT false;
