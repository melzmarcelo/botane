-- 228 (15/12/2026): a impressora em que os produtos do setor SAEM no PDV, separada do vínculo setor = impressora.
-- ⚠️ `setores.codigo_pdv` (042) é o de-para do ENVIO DO SETOR como impressora: único, e o envio escreve o NOME do setor
-- na impressora. Usá-lo para "onde o produto imprime" fazia CONFEITARIA → VITRINE renomear a impressora VITRINE, e
-- recusava (índice único) dois setores na mesma impressora — o caso real: ADMINISTRATIVO, ALMOXARIFADO e CATERING
-- saem todos em NENHUM. Esta coluna NÃO é única e nada a envia ao PDV.
ALTER TABLE setores ADD COLUMN IF NOT EXISTS impressora_pdv varchar(40);

-- Os vínculos gravados pela tela do 227 (setor sem nenhum envio feito) migram para cá. Idempotente: só onde a nova
-- está vazia, e nunca mexe em setor que já foi enviado ao PDV como impressora.
UPDATE setores s
   SET impressora_pdv = s.codigo_pdv, codigo_pdv = NULL
 WHERE s.impressora_pdv IS NULL AND s.codigo_pdv IS NOT NULL
   AND NOT EXISTS (SELECT 1 FROM pdv_envios e WHERE e.tipo = 'SETOR' AND e.id_registro = s.id);
