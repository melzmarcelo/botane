-- 169 — Operação simples, etapa 1: a chave da tarefa basta para a tarefa, e a busca acha com acento.
--
-- 🔑 **Pedido do dono (01/12/2026):** *"algumas pessoas do operacional vão ter acessos
-- específicos… deixar tudo mais simples e com menos entraves"*. Estudo em
-- `docs/operacional-estudo.md`. Idempotente.

-- ---------------------------------------------------------------- produzir é uma chave própria
--
-- `estoque.saidas` juntava duas tarefas: dar saída (consumo interno) e produzir. Quem só produz
-- ganhava também a saída avulsa de Ajustes, e mesmo assim não produzia sem mais três chaves —
-- uma delas (`estoque.saldos`) mostra custo.
INSERT INTO permissoes (chave, modulo, descricao, ordem) VALUES
    ('producao.registrar', 'Estoque',
     'Registrar a produção do que foi feito (não mostra custo)', 331)
ON CONFLICT (chave) DO NOTHING;

-- ⚠️ Vai para quem JÁ produzia, papel criado pela casa inclusive: ninguém perde a tela no deploy.
INSERT INTO papel_permissoes (id_papel, chave)
SELECT pp.id_papel, 'producao.registrar'
  FROM papel_permissoes pp
 WHERE pp.chave = 'estoque.saidas'
ON CONFLICT DO NOTHING;

UPDATE permissoes SET descricao = 'Lançar saída (consumo interno, cortesia)'
 WHERE chave = 'estoque.saidas';
-- Fechar a contagem sempre exigiu `estoque.ajuste`; o texto dizia o contrário.
UPDATE permissoes SET descricao = 'Contar o inventário (fechar é de quem ajusta o saldo)'
 WHERE chave = 'estoque.inventario';

-- ---------------------------------------------------------------- a busca de produto
--
-- 🔑 "pão" achava ZERO produto no ar e "pao" achava 17: o cadastro está quase todo sem acento e
-- o corretor do celular põe o acento sozinho. Uma regra só, no banco, para toda busca de produto:
--     busca_norm(concat_ws(' ', p.nome, p.codigo)) LIKE ALL (busca_padroes(termo))
-- sem acento dos dois lados e com as palavras em qualquer ordem.
-- ⚠️ `translate`, e não a extensão `unaccent`: criar extensão depende da permissão do banco do ar.
-- ⚠️ As maiúsculas estão na lista: `lower()` de letra acentuada depende da collation do banco.
CREATE OR REPLACE FUNCTION busca_norm(t text) RETURNS text
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
    SELECT lower(translate(t,
        'ÁÀÂÃÄÉÈÊËÍÌÎÏÓÒÔÕÖÚÙÛÜÇÑáàâãäéèêëíìîïóòôõöúùûüçñ',
        'aaaaaeeeeiiiiooooouuuucnaaaaaeeeeiiiiooooouuuucn'))
$$;

-- Um padrão de LIKE por palavra. ⚠️ `%`, `_` e a barra digitados são texto, não curinga.
-- Termo vazio vira '%%' (acha tudo, como antes); termo nulo continua nulo.
CREATE OR REPLACE FUNCTION busca_padroes(termo text) RETURNS text[]
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
    SELECT array_agg('%' || replace(replace(replace(w, '\', '\\'), '%', '\%'), '_', '\_') || '%')
      FROM regexp_split_to_table(btrim(busca_norm(termo)), '\s+') AS w
$$;
