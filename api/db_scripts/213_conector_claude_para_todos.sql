-- 213 (14/12/2026) — o conector do Claude (MCP) liberado em TODOS os papéis.
-- 🔑 Pedido do dono: "permitir nos papéis do sistema que todos tenham acesso ao conector MCP, mas cada um com suas
-- permissões, e validando se o usuário continua ativo em cada interação".
-- A 075 dava `integracao.claude` só a quem administra usuários. Cada ferramenta do conector é uma chamada à API com a
-- chave da PRÓPRIA pessoa: passa pelas permissões, pelas lojas e pela trava de usuário ativo dela, a cada chamada —
-- liberar o conector não libera nada que a pessoa não veja na tela.
-- Idempotente: ON CONFLICT DO NOTHING. O papel que o dono quiser deixar sem o Claude, ele desmarca em Papéis depois.
UPDATE permissoes
   SET descricao = 'Conectar o Claude (MCP) à própria conta, com as permissões e lojas da pessoa'
 WHERE chave = 'integracao.claude';

INSERT INTO papel_permissoes (id_papel, chave)
SELECT p.id, 'integracao.claude' FROM papeis p
ON CONFLICT DO NOTHING;
