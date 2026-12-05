-- 191 — A taxa de entrega e o acréscimo do cupom do PDV, à parte da venda de produtos.
-- Idempotente.
--
-- 🔑 **Pedido do dono (05/12/2026)**, depois da conferência de novembro: o PDV mostrava
-- R$ 181.788,45 e o Botané R$ 182.581,95. Explicado no centavo: R$ 1.118,50 de três vendas
-- lançadas só no Botané e −R$ 325,00 de taxa de entrega de 10 cupons de DELIVERY. O PDV soma o
-- que o cliente pagou; o Botané somava só os itens, porque a taxa não é item — o cabeçalho traz
-- `valorentrega` e `valoracrescimo`, e o mapeador não os lia.
--
-- ⚠️ **NÃO entram na receita** (`valor_total` continua itens − desconto): a receita é o
-- denominador do food cost, e taxa de entrega não tem custo de mercadoria. O painel soma as duas
-- à parte, no "Total como o PDV".
--
-- 🔑 **O que já foi importado**: o PDV guarda o que foi pago (`venda_pagamentos`, 160). Onde o pago
-- (sem o troco) passa da venda, a sobra é taxa — de entrega no DELIVERY, acréscimo nos outros
-- canais. A releitura do PDV (Integrações ▸ PDV Legal ▸ completar, ou a busca de sempre nos
-- dias que ela relê) troca essa estimativa pelos campos exatos do cupom.
-- ⚠️ Só cupom do PDV, válido e com pagamento, e só sobra POSITIVA: pago a menos é outra coisa
-- (arredondamento, forma faltando) e a conferência mostra.

ALTER TABLE vendas ADD COLUMN IF NOT EXISTS taxa_entrega numeric(14,2) NOT NULL DEFAULT 0;
ALTER TABLE vendas ADD COLUMN IF NOT EXISTS acrescimo numeric(14,2) NOT NULL DEFAULT 0;

DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'ck_vendas_taxas_positivas') THEN
    ALTER TABLE vendas ADD CONSTRAINT ck_vendas_taxas_positivas
      CHECK (taxa_entrega >= 0 AND acrescimo >= 0);
  END IF;
END $$;

WITH pago AS (
    SELECT vp.id_venda,
           sum(CASE WHEN vp.grupo = 'TROCO' THEN -vp.valor ELSE vp.valor END) AS valor
      FROM venda_pagamentos vp
     GROUP BY vp.id_venda
), sobra AS (
    SELECT v.id, v.canal, round(p.valor - v.valor_total, 2) AS valor
      FROM vendas v
      JOIN pago p ON p.id_venda = v.id
     WHERE v.origem = 'PDV_LEGAL' AND NOT v.cancelada
       AND v.taxa_entrega = 0 AND v.acrescimo = 0
       AND p.valor - v.valor_total >= 0.01
)
UPDATE vendas v
   SET taxa_entrega = CASE WHEN s.canal = 'DELIVERY' THEN s.valor ELSE 0 END,
       acrescimo    = CASE WHEN s.canal = 'DELIVERY' THEN 0 ELSE s.valor END
  FROM sobra s
 WHERE s.id = v.id;
