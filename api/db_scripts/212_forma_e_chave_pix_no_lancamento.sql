-- 212 — Forma de pagamento e chave Pix já no lançamento (pedido do dono, 13/12/2026):
-- "No contas a pagar e receber, adicionar a Forma de pagamento, e qual for pix, habilita um campo para
-- informar a chave, caso a pessoa tenha, preencha deixando alterar."
--
-- Contas a pagar: `forma` já existia (gravada ao agendar/pagar); agora pode vir desde o lançamento.
-- `contas_pagar.chave_pix` é a chave DESTA conta — começa com a do cadastro da pessoa e pode ser trocada
-- sem mexer no cadastro. Nula = vale a do cadastro (as contas de antes continuam assim).
-- Contas a receber: `forma_pagamento` do lote é a da BAIXA (o estorno a apaga, o fluxo de caixa a lê);
-- a combinada na geração vai em coluna própria, `forma_prevista`, e sugere a forma na baixa.
-- Idempotente: só acrescenta colunas.

ALTER TABLE contas_pagar ADD COLUMN IF NOT EXISTS chave_pix varchar(140);
ALTER TABLE consumo_lotes ADD COLUMN IF NOT EXISTS forma_prevista varchar(20);
ALTER TABLE consumo_lotes ADD COLUMN IF NOT EXISTS chave_pix varchar(140);
