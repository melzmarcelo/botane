-- 202 — Ordem de compra POR LISTA: o jeito de cada um escrever (pedido do dono, 10/12/2026):
--   "uma lista, um memo, onde ele digita ou copia do whatsapp assim, batatinha 10kg lavada... podemos ate ter o uso
--    da ia neste caso, pois cada usuario pode ter um padrão de digitação".
--
-- 🔑 Apelido POR PESSOA: "batatinha" de uma é a Batata inglesa, de outra pode ser a Batata bolinha. Nasce quando a
--    pessoa CONFIRMA ou CORRIGE o produto na conferência e gera a ordem — nunca do palpite que ela não olhou.
-- 🔑 `termo` já vem normalizado (minúsculas, sem acento, espaços simples): é assim que a comparação acontece.
-- ⚠️ ON DELETE CASCADE nos dois lados: apelido de produto apagado ou de usuário que saiu não traduz nada.
-- ⚠️ Na fusão de produtos o apelido acompanha o que fica (`_REAPONTAVEIS`).
-- Idempotente.

CREATE TABLE IF NOT EXISTS ordem_compra_apelidos (
    id            serial PRIMARY KEY,
    id_usuario    integer NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    termo         varchar(80) NOT NULL,
    id_produto    integer NOT NULL REFERENCES produtos(id) ON DELETE CASCADE,
    usos          integer NOT NULL DEFAULT 1,
    criado_em     timestamptz NOT NULL DEFAULT now(),
    atualizado_em timestamptz NOT NULL DEFAULT now(),
    UNIQUE (id_usuario, termo)
);

CREATE INDEX IF NOT EXISTS ordem_compra_apelidos_produto ON ordem_compra_apelidos (id_produto);
