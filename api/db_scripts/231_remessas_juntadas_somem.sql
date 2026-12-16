-- 231 (16/12/2026, pedido do dono: "as remessas que foram juntas podem sumir do cadastro de transferência,
-- mantendo somente a que sobrou")
-- 🔑 Desde a 1.4.04 o juntar APAGA as absorvidas. Esta limpa as que a 1.4.01–1.4.03 deixaram CANCELADAS com a
-- anotação "Juntada na remessa nº X" (no ar: 160, 161, 162 e 163, juntadas na 159).
-- ⚠️ Só apaga a que está vazia, cancelada e sem nada no razão — remessa não recebida não lança movimento, mas a
-- trava fica por garantia. Os vínculos (solicitações, envios da tela) já tinham passado para a que ficou.
-- Idempotente: na segunda vez não acha nada.
DELETE FROM transferencias t
 WHERE t.status = 'CANCELADA'
   AND t.observacao LIKE '%Juntada na remessa nº %'
   AND NOT EXISTS (SELECT 1 FROM transferencia_itens i WHERE i.id_transferencia = t.id)
   AND NOT EXISTS (SELECT 1 FROM estoque_movimentos m WHERE m.origem_tipo = 'REMESSA' AND m.origem_id = t.id)
   AND NOT EXISTS (SELECT 1 FROM transferencia_solicitacoes s WHERE s.id_transferencia = t.id);
