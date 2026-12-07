-- 196 — Telefone do cliente SEM o 55 (pedido do dono, 07/12/2026):
--   "nestes casos podemos tirar o 55 … caso tenha informado um com 13 números, gravar sem o 55"
--
-- 🔑 Desde 05/12 o celular preenchia o campo do app com "+55 …" (`autocomplete="tel"`), e 7 cadastros entraram com 12/13
-- dígitos — 4 deles DUPLICANDO quem já estava na base sem o 55 (o LeadsFood já gravava sem). Daqui em diante o
-- servidor grava sem o 55 (`reserva_clientes.sem_o_55`) e o campo pede só DDD + número.
--
-- O que esta migração faz:
--   1. Duplicado (existe o mesmo número sem o 55): JUNTA no cadastro que já existia — completa o que estiver vazio nele
--      com o do cadastro novo, leva o termo mais recente, repassa reservas, pedidos, fidelidade, mensagens e o histórico
--      do app, e apaga o cadastro com o 55.
--   2. Sem duplicado: só tira o 55 do telefone.
-- ⚠️ Cada junção roda num bloco próprio: se uma esbarrar numa regra do banco (um índice único da fidelidade, por
--    exemplo), AQUELE par fica como está e a migração segue — nunca impede a API de subir.
-- ⚠️ "55 9xxxx-xxxx" com 10/11 dígitos é DDD 55 (RS), não o país: só 12/13 dígitos entram.
-- Idempotente: na segunda vez não há mais telefone com 55 de 12/13 dígitos.

DO $$
DECLARE
    novo record;
    velho_id integer;
BEGIN
    FOR novo IN
        SELECT id, telefone, substr(telefone, 3) AS sem55
          FROM reserva_clientes
         WHERE telefone ~ '^55[0-9]{10,11}$'
         ORDER BY id
    LOOP
        SELECT id INTO velho_id FROM reserva_clientes WHERE telefone = novo.sem55 AND id <> novo.id;
        BEGIN
            IF velho_id IS NULL THEN
                UPDATE reserva_clientes SET telefone = novo.sem55, atualizado_em = now() WHERE id = novo.id;
            ELSE
                UPDATE reserva_clientes v
                   SET genero = coalesce(v.genero, n.genero),
                       cidade = coalesce(v.cidade, n.cidade),
                       nascimento = coalesce(v.nascimento, n.nascimento),
                       termo_versao = CASE WHEN n.termo_versao IS NOT NULL
                                            AND (v.termo_versao IS NULL OR n.termo_versao > v.termo_versao)
                                           THEN n.termo_versao ELSE v.termo_versao END,
                       termo_aceito_em = CASE WHEN n.termo_versao IS NOT NULL
                                               AND (v.termo_versao IS NULL OR n.termo_versao > v.termo_versao)
                                              THEN n.termo_aceito_em ELSE v.termo_aceito_em END,
                       atualizado_em = now()
                  FROM reserva_clientes n
                 WHERE v.id = velho_id AND n.id = novo.id;
                UPDATE reservas SET id_cliente = velho_id WHERE id_cliente = novo.id;
                UPDATE pedidos SET id_cliente = velho_id WHERE id_cliente = novo.id;
                UPDATE whatsapp_mensagens SET id_cliente = velho_id WHERE id_cliente = novo.id;
                UPDATE fidelidade_solicitacoes SET id_cliente = velho_id WHERE id_cliente = novo.id;
                UPDATE fidelidade_checkins SET id_cliente = velho_id WHERE id_cliente = novo.id;
                UPDATE fidelidade_premios SET id_cliente = velho_id WHERE id_cliente = novo.id;
                INSERT INTO app_visitantes (visitante, id_cliente, primeiro_em, ultimo_em)
                     SELECT visitante, velho_id, primeiro_em, ultimo_em FROM app_visitantes WHERE id_cliente = novo.id
                ON CONFLICT (visitante, id_cliente) DO UPDATE SET ultimo_em = greatest(app_visitantes.ultimo_em,
                                                                                       EXCLUDED.ultimo_em);
                DELETE FROM reserva_clientes WHERE id = novo.id;
            END IF;
        EXCEPTION WHEN unique_violation OR foreign_key_violation THEN
            RAISE NOTICE '196: cliente % (%) ficou como estava: %', novo.id, novo.telefone, SQLERRM;
        END;
    END LOOP;
END $$;
