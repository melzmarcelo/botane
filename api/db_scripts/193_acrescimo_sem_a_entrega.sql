-- 193 — O acréscimo do cupom do PDV sem a taxa de entrega dentro. Idempotente.
--
-- 🔴 **Achado na conferência de 06/12/2026** (01/11 a 06/12, Matriz): só dois cupons com valor
-- diferente do PDV, os dois de DELIVERY e os dois com entrega E acréscimo do mesmo valor:
--   1612032370 (03/12): itens 225,00 + entrega 35 + acréscimo 35 = 295 × pago no PDV 260
--   1612042516 (04/12): itens 229,00 + entrega 30 + acréscimo 30 = 289 × pago no PDV 259
-- O `valoracrescimo` do cabeçalho JÁ CONTÉM a `valorentrega`: somar os dois contava a taxa duas vezes.
-- O mapeador agora grava como acréscimo só o que passa da entrega (`mapeadores.cupom`).
--
-- 🔑 **O que já foi gravado**: o acréscimo vira o que o cliente pagou além dos itens e da entrega.
-- Só onde a entrega + o acréscimo passam do que foi pago — depois do acerto a soma bate com o pago e
-- a linha não é tocada de novo (por isso é idempotente). Nunca negativo.
-- ⚠️ Fora da receita nos dois casos (`valor_total` não muda): mexe só no "Total como o PDV" e na conferência.

WITH pago AS (
    SELECT vp.id_venda,
           sum(CASE WHEN vp.grupo = 'TROCO' THEN -vp.valor ELSE vp.valor END) AS valor
      FROM venda_pagamentos vp
     GROUP BY vp.id_venda
)
UPDATE vendas v
   SET acrescimo = greatest(round(p.valor - v.valor_total - v.taxa_entrega, 2), 0)
  FROM pago p
 WHERE p.id_venda = v.id
   AND v.origem = 'PDV_LEGAL' AND NOT v.cancelada
   AND v.taxa_entrega > 0 AND v.acrescimo > 0
   AND round(p.valor - v.valor_total, 2) < v.taxa_entrega + v.acrescimo;
