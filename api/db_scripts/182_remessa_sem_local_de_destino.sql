-- 182 — Remessa para a filial sem local de destino: quem aponta é a filial, no recebimento (03/12/2026).
--
-- 🔑 Pedido do dono: "hoje a matriz seleciona o local do estoque da filial, o que é errado. Na
-- transferência, selecionar se é interno (padrão) ou para alguma filial. Interno: seleciona o local.
-- Filial: não seleciona local — o local fica a cargo da filial apontar no recebimento; pode selecionar
-- ou considerar o padrão do estoque do produto na filial."
--
-- ⚠️ `transferencias.id_local_destino` vira OPCIONAL (as remessas antigas ficam com o que tinham), e
-- cada item ganha o local onde ENTROU — escolhido no recebimento. Idempotente.

ALTER TABLE transferencias      ALTER COLUMN id_local_destino DROP NOT NULL;
ALTER TABLE transferencia_itens ADD COLUMN IF NOT EXISTS id_local_destino integer REFERENCES locais_estoque(id);

-- As já recebidas: o item entrou no local do cabeçalho.
UPDATE transferencia_itens i
   SET id_local_destino = t.id_local_destino
  FROM transferencias t
 WHERE t.id = i.id_transferencia AND i.id_local_destino IS NULL
   AND t.status = 'RECEBIDA' AND t.id_local_destino IS NOT NULL;
