-- 180 — O que o sistema libera, tela a tela, para esta instalação (03/12/2026).
--
-- 🔑 Pedido do dono: "O meu usuário, o criado na criação do site, que é o administrador/
-- programador, pode ter em Administração um menu como todo o menu do sistema, e por ali eu
-- consiga dar permissão em todo o menu que está disponível; aí todo o sistema passa a respeitar
-- esta permissão e depois as demais permissões individuais. Assim, caso outro cliente compre o
-- sistema, podemos vendê-lo por partes."
--
-- ⚠️ As tabelas guardam o que está DESLIGADO: instalação que nunca abriu a tela fica com tudo
-- liberado, como sempre foi. Idempotente.

-- O programador: quem o start criou ao subir o site (o primeiro usuário). Não há rota que
-- marque outro: muda-se só no banco, de propósito.
ALTER TABLE usuarios ADD COLUMN IF NOT EXISTS programador boolean NOT NULL DEFAULT false;
UPDATE usuarios SET programador = true
 WHERE id = (SELECT min(id) FROM usuarios)
   AND NOT EXISTS (SELECT 1 FROM usuarios WHERE programador);

-- As telas do menu desligadas (o endereço da tela, como em `web/lib/menu.ts`).
CREATE TABLE IF NOT EXISTS licenca_telas (
    href          varchar(160) PRIMARY KEY,
    desligada_em  timestamptz NOT NULL DEFAULT now(),
    desligada_por integer REFERENCES usuarios(id)
);

-- As chaves que ficaram sem nenhuma tela liberada: saem das permissões de TODO MUNDO (o
-- programador inclusive), em `seguranca.carregar_contexto`. É o que faz rota, conector e
-- Papéis respeitarem a liberação, e não só o menu.
CREATE TABLE IF NOT EXISTS licenca_chaves (
    chave         varchar(60) PRIMARY KEY REFERENCES permissoes(chave) ON DELETE CASCADE,
    desligada_em  timestamptz NOT NULL DEFAULT now(),
    desligada_por integer REFERENCES usuarios(id)
);
