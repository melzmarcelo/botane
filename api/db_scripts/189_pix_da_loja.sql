-- 189 — A chave Pix passa a ser do cadastro da LOJA (05/12/2026).
--
-- 🔑 Pedido do dono: "coloca o campo pix no cadastro da loja, aí vale em todos os locais que vão ser utilizados o
-- pix". Até aqui a chave morava em `vale_site_config` (Vales ▸ Venda pelo site) e os pedidos pelo app a pegavam
-- emprestada de lá. Agora vale-presente e pedidos leem `unidades.pix_*`.
-- ⚠️ As colunas antigas de `vale_site_config` FICAM (apagar coluna não tem volta); ninguém mais lê nem grava nelas.
-- Idempotente: a cópia só preenche a loja que ainda não tem chave.

-- ⚠️ A trava de 173 exigia a chave AQUI para ligar a venda; agora quem confere é o serviço, na chave da loja.
ALTER TABLE vale_site_config DROP CONSTRAINT IF EXISTS ck_vale_site_pix;

ALTER TABLE unidades ADD COLUMN IF NOT EXISTS pix_tipo_chave varchar(12);
ALTER TABLE unidades ADD COLUMN IF NOT EXISTS pix_chave varchar(120);
ALTER TABLE unidades ADD COLUMN IF NOT EXISTS pix_recebedor varchar(25);
ALTER TABLE unidades ADD COLUMN IF NOT EXISTS pix_cidade varchar(15);

UPDATE unidades u
   SET pix_tipo_chave = v.tipo_chave,
       pix_chave      = v.chave_pix,
       pix_recebedor  = left(v.recebedor, 25),
       pix_cidade     = left(v.cidade, 15)
  FROM vale_site_config v
 WHERE v.id_unidade = u.id
   AND v.chave_pix IS NOT NULL
   AND u.pix_chave IS NULL;
