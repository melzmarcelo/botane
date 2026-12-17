-- 234 — Duas opções da loja do Lote 4 da análise de agilidade (17/12/2026). NASCEM DESLIGADAS:
-- mudam quem decide, e quem liga é o dono, na tela da loja.
--
-- `ordem_aprovar_recorrentes`: o pedido de compra de um produto que esta loja já aprovou nos
-- últimos 90 dias, numa quantidade que não passa da maior já aprovada nesse período, nasce
-- aprovado (A_COMPRAR) mesmo para quem não aprova. O que é novo ou maior continua indo para aprovação.
--
-- `lancar_nota_ao_conciliar`: quando o último item da nota ganha produto pela tela, e quem
-- vinculou pode lançar, a nota entra no estoque na hora — sem o clique a mais em "Lançar".
ALTER TABLE parametros ADD COLUMN IF NOT EXISTS ordem_aprovar_recorrentes boolean NOT NULL DEFAULT false;
ALTER TABLE parametros ADD COLUMN IF NOT EXISTS lancar_nota_ao_conciliar boolean NOT NULL DEFAULT false;
