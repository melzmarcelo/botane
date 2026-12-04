-- 186 — O link do lugar no Google Maps e o da avaliação, com espaço para o link inteiro (04/12/2026).
--
-- 🔑 Pedido do dono: "no como chegar, uma opção de colocar mais exato o local" (o link do lugar no Google Maps) e
-- "cadastrar um link para avaliação no Google" no formato que o Google dá (`https://www.google.com/maps/place/...`).
-- Esses links passam de 400 caracteres: o campo da avaliação (114) tinha 300. Idempotente.

ALTER TABLE unidades ADD COLUMN IF NOT EXISTS maps_url varchar(1000);
ALTER TABLE unidades ALTER COLUMN google_avaliacao_url TYPE varchar(1000);
