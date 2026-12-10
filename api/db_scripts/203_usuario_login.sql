-- 203 — Entrar com NOME DE USUÁRIO, não com o e-mail (pedido do dono, 10/12/2026):
--   "cliente solicitou que o acesso ao sistema não seja por e-mail, e sim por um nome de usuario ... e os que ja tem
--    na base coloca como usuario o e-mail e permite alterar. Mas somente o adm pode alterar".
--
-- 🔑 `usuarios.login` é o que se digita para entrar. Quem já existe nasce com o próprio e-mail (minúsculo): ninguém
--    perde o acesso no deploy, e o administrador troca quando quiser (Administrativo ▸ Usuários).
-- 🔑 O e-mail CONTINUA: é para onde vai a recuperação de senha e as notificações. Só deixou de ser a credencial.
-- 🔑 Único sem diferenciar maiúsculas (índice em lower). A API grava sempre minúsculo.
-- ⚠️ Gatilho: INSERT sem `login` (o administrador que o start cria, scripts, suítes antigas) recebe o e-mail —
--    a coluna é NOT NULL e nenhuma porta de criação pode nascer sem como entrar.
-- Idempotente.

ALTER TABLE usuarios ADD COLUMN IF NOT EXISTS login varchar(160);

UPDATE usuarios SET login = lower(email) WHERE login IS NULL;

-- ⚠️ E-mails que só diferem em maiúsculas (a API sempre gravou minúsculo, mas um INSERT à mão não) virariam o
--    mesmo usuário e o índice abaixo derrubaria o START no ar. O mais novo ganha ".<id>"; o administrador acerta.
UPDATE usuarios u SET login = u.login || '.' || u.id
 WHERE EXISTS (SELECT 1 FROM usuarios o WHERE lower(o.login) = lower(u.login) AND o.id < u.id);

ALTER TABLE usuarios ALTER COLUMN login SET NOT NULL;

CREATE UNIQUE INDEX IF NOT EXISTS usuarios_login_unico ON usuarios (lower(login));

CREATE OR REPLACE FUNCTION usuarios_login_padrao() RETURNS trigger AS $$
BEGIN
    IF NEW.login IS NULL OR btrim(NEW.login) = '' THEN
        NEW.login := lower(NEW.email);
    END IF;
    NEW.login := lower(btrim(NEW.login));
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS usuarios_login_padrao ON usuarios;
CREATE TRIGGER usuarios_login_padrao BEFORE INSERT OR UPDATE OF login ON usuarios
    FOR EACH ROW EXECUTE FUNCTION usuarios_login_padrao();
