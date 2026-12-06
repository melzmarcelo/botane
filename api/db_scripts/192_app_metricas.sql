-- 192 — Métricas do app (o site do cliente), pedido do dono de 06/12/2026:
--   "dentro do menu App, uma nova aba Métricas: quantas vezes cada catálogo/cardápio foi acessado,
--    dentre outras, se foi pelo QR code ou vindo de outro lugar. Informações bem detalhadas para
--    analisar a eficácia do app."
--
-- 🔑 **Sem dado pessoal.** `visitante` é um id aleatório guardado no navegador (localStorage) e
-- `sessao` um id da aba; nada de telefone, nome ou IP. O endereço de quem manda só é CONTADO em
-- memória (freio), como nos eventos do Cardápio Vivo (113).
-- 🔑 **Append-only**: o que o cliente fez não se corrige. A retenção (25 meses) apaga o bruto antigo.
-- ⚠️ A origem da visita fica só no evento `visita` (um por sessão); os outros eventos herdam pela sessão.

CREATE TABLE IF NOT EXISTS app_eventos (
    id           bigserial PRIMARY KEY,
    id_unidade   integer NOT NULL REFERENCES unidades(id) ON DELETE CASCADE,
    visitante    uuid NOT NULL,
    sessao       uuid NOT NULL,
    tipo         varchar(20) NOT NULL,
    -- O que foi visto: a tela, a seção, o prato, o link clicado (texto curto, nunca dado pessoal).
    alvo         varchar(80),
    id_catalogo  integer,
    -- Só no evento `visita`:
    origem       varchar(24),
    referencia   varchar(80),
    novo         boolean,
    dispositivo  varchar(10),
    sistema      varchar(10),
    idioma       varchar(2),
    instalado    boolean,
    quando       timestamptz NOT NULL DEFAULT now()
);

DO $$ BEGIN
    ALTER TABLE app_eventos ADD CONSTRAINT ck_app_evento_tipo CHECK (tipo IN (
        'visita', 'tela', 'catalogo', 'secao', 'prato', 'clique',
        'reserva_feita', 'pedido_feito', 'vale_comprado', 'checkin', 'cadastro'));
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

CREATE INDEX IF NOT EXISTS ix_app_evento_loja ON app_eventos (id_unidade, quando);
CREATE INDEX IF NOT EXISTS ix_app_evento_sessao ON app_eventos (sessao);
CREATE INDEX IF NOT EXISTS ix_app_evento_catalogo ON app_eventos (id_catalogo, quando) WHERE id_catalogo IS NOT NULL;
-- Uma visita por sessão: a aba que volta do Cardápio Vivo, ou um lote repetido, não conta de novo.
CREATE UNIQUE INDEX IF NOT EXISTS ux_app_evento_visita ON app_eventos (sessao) WHERE tipo = 'visita';
