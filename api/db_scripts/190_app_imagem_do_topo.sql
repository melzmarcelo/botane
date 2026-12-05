-- 190 — A imagem de fundo do topo do app (05/12/2026).
--
-- 🔑 Pedido do dono: "na configuração do app de reservas, permitir configurar a imagem de fundo do topo do app, que
-- hoje está um fundo verde somente. Permitir configurar as cores do app."
-- ⚠️ A imagem ganha COLUNA (e não uma chave no jsonb `config`): a varredura de arquivos sem dono descobre quem aponta
-- para um arquivo pelas colunas de texto com `url` no nome — dentro do jsonb ela chamaria a imagem de órfã e a
-- limpeza a apagaria. As cores ficam no `config` (texto, não arquivo). Idempotente.

ALTER TABLE site_config ADD COLUMN IF NOT EXISTS imagem_topo_url varchar(500);
