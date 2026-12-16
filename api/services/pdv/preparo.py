"""Preparo do envio ao PDV (migração 227, 15/12/2026, pedido do dono).

🔑 *"Quando habilitar para exportar para o pdv, todo este processo já está preparado para criar um produto sem
precisar ajustar nada no pdv?"* — não estava. Aqui ficam as peças que faltavam, e o envio (`envio.py`) as usa:

1. **Setor ↔ impressora** (`setores.impressora_pdv`, 228 — NÃO o `codigo_pdv`, que é o envio do setor como impressora): a impressora em que o produto do setor sai. Com sugestão tirada do
   próprio PDV (a impressora mais usada pelos produtos daquele setor no espelho).
2. **Padrões da casa** (`pdv_padroes`): os campos de comportamento no caixa que o Botané não tinha. Sugeridos pelo
   que a MAIORIA dos produtos usa hoje no PDV. O produto pode fazer diferente (`produtos.pdv_caixa`).
3. **Pronto para o PDV?** (`pronto`): o que falta para um produto ser CRIADO lá sem ajuste — a mesma lista trava o
   envio do CRIAR.

⚠️ Os padrões só valem no CRIAR. Num ATUALIZAR, mandá-los apagaria o que alguém ajustou à mão no PDV (103 produtos
chamam adicionais, por exemplo). A exceção do produto (`pdv_caixa`), essa sim, vai sempre: é escolha feita aqui.
"""
from __future__ import annotations

from collections import Counter

from psycopg2.extras import Json

# chave no PDV → (rótulo, tipo, explicação)
CAMPOS_CAIXA: dict[str, tuple[str, str, str]] = {
    "permiteDesconto": ("Permite desconto", "bool", "O caixa pode dar desconto no item."),
    "incideAcrescimo": ("Incide acréscimo", "bool", "A taxa de serviço/acréscimo do cupom vale para o item."),
    "chamaQuantidade": ("Pergunta a quantidade", "bool", "Ao tocar no item, o caixa pede a quantidade."),
    "pedePrecoVenda": ("Pergunta o preço", "bool", "Ao tocar no item, o caixa digita o preço (preço aberto)."),
    "chamaModificadores": ("Abre os adicionais", "bool", "Ao tocar no item, abre a tela de adicionais/observações."),
    "autoAtendimento": ("No autoatendimento", "bool", "O item aparece no autoatendimento (totem/QR)."),
    "baixaEstoque": ("Baixa estoque no PDV", "bool", "O PDV controla estoque do item (o Botané controla o dele)."),
    "tipoBaixaEstoque": ("Tipo de baixa de estoque", "int", "Código do PDV para a forma de baixa."),
    "localEstoque": ("Local de estoque no PDV", "texto", "O local de estoque do PDV."),
    "origem": ("Origem da mercadoria", "texto", "Origem fiscal (N = nacional)."),
}
# Os que o produto pode mudar na tela (os de uso diário).
DO_PRODUTO = ("permiteDesconto", "incideAcrescimo", "chamaQuantidade", "pedePrecoVenda", "chamaModificadores",
              "autoAtendimento")


# ------------------------------------------------------------------ padrões da casa

def sugestao_de_padroes(cur) -> dict:
    """O valor que a maioria dos produtos ATIVOS do PDV usa, campo a campo (do espelho)."""
    cur.execute("SELECT dados FROM pdv_espelho WHERE recurso = 'produtos' AND id_unidade = 0")
    linhas = [r["dados"] for r in cur.fetchall()]
    ativos = [d for d in linhas if d.get("status")] or linhas
    saida = {}
    for k in CAMPOS_CAIXA:
        valores = [d.get(k) for d in ativos if d.get(k) not in (None, "")]
        if valores:
            valor, n = Counter(valores).most_common(1)[0]
            saida[k] = {"valor": valor, "de": n, "total": len(ativos)}
    return saida


def padroes(cur) -> dict:
    cur.execute("SELECT valores, atualizado_em FROM pdv_padroes WHERE id = 1")
    r = cur.fetchone()
    return {"valores": (r["valores"] if r else {}) or {}, "atualizado_em": r["atualizado_em"] if r else None}


def _normalizar(chave: str, valor):
    tipo = CAMPOS_CAIXA[chave][1]
    if valor is None or valor == "":
        return None
    if tipo == "bool":
        return valor if isinstance(valor, bool) else str(valor).lower() in ("true", "1", "sim")
    if tipo == "int":
        return int(valor)
    return str(valor).strip()[:40]


def gravar_padroes(cur, valores: dict, id_usuario: int) -> dict:
    limpos = {k: _normalizar(k, v) for k, v in valores.items() if k in CAMPOS_CAIXA}
    limpos = {k: v for k, v in limpos.items() if v is not None}
    cur.execute("""INSERT INTO pdv_padroes (id, valores, atualizado_em, atualizado_por) VALUES (1, %s, now(), %s)
                   ON CONFLICT (id) DO UPDATE SET valores = EXCLUDED.valores, atualizado_em = now(),
                                                  atualizado_por = EXCLUDED.atualizado_por""",
                (Json(limpos), id_usuario))
    return {"valores": limpos, "message": "Padrões do PDV gravados."}


def campos_do_caixa(padrao: dict, do_produto: dict | None, criar: bool) -> dict:
    """O que vai no corpo do produto: padrão (só no CRIAR) + a exceção do produto (sempre)."""
    corpo = dict(padrao) if criar else {}
    for k, v in (do_produto or {}).items():
        if k in CAMPOS_CAIXA and v is not None:
            corpo[k] = v
    return corpo


# ------------------------------------------------------------------ setor ↔ impressora

def setores_e_impressoras(cur, id_unidade: int) -> dict:
    cur.execute("SELECT codigo, nome, dados FROM pdv_espelho WHERE recurso = 'impressoras' AND id_unidade = 0 "
                "ORDER BY nome")
    impressoras = [{"codigo": r["codigo"], "nome": r["nome"], "kds": bool((r["dados"] or {}).get("kds"))}
                   for r in cur.fetchall()]
    # A impressora que os produtos de cada setor usam hoje no PDV (pelo código do PDV do produto).
    cur.execute("""
        SELECT p.id_setor, e.dados->>'codigoImpressora' AS impressora, count(*) AS n
          FROM produtos p
          JOIN pdv_espelho e ON e.recurso = 'produtos' AND e.id_unidade = 0 AND e.codigo = p.codigo_pdv::text
         WHERE p.id_setor IS NOT NULL AND coalesce(e.dados->>'codigoImpressora', '0') <> '0'
         GROUP BY 1, 2""")
    uso: dict[int, Counter] = {}
    for r in cur.fetchall():
        uso.setdefault(r["id_setor"], Counter())[r["impressora"]] = r["n"]
    cur.execute("""
        SELECT s.id, s.nome, s.ativo, coalesce(s.impressora_pdv, s.codigo_pdv) AS codigo_pdv,
               (SELECT count(*) FROM produtos p WHERE p.id_setor = s.id AND p.ativo) AS produtos,
               (SELECT count(*) FROM produtos p WHERE p.id_setor = s.id AND p.ativo
                   AND (p.integrado_pdv OR p.codigo_pdv IS NOT NULL)) AS no_pdv
          FROM setores s
         WHERE s.id_unidade IS NULL OR s.id_unidade = %s
         ORDER BY s.ativo DESC, lower(s.nome)""", (id_unidade,))
    nomes = {i["codigo"]: i["nome"] for i in impressoras}
    setores = []
    for s in cur.fetchall():
        s = dict(s)
        c = uso.get(s["id"])
        if c:
            cod, n = c.most_common(1)[0]
            s["sugestao"] = {"codigo": cod, "nome": nomes.get(cod, cod), "de": n, "total": sum(c.values())}
        else:
            s["sugestao"] = None
        s["impressora"] = nomes.get(str(s["codigo_pdv"])) if s["codigo_pdv"] else None
        setores.append(s)
    return {"impressoras": impressoras, "setores": setores}


def definir_impressora(cur, id_setor: int, codigo: str | None) -> dict:
    if codigo:
        cur.execute("SELECT nome FROM pdv_espelho WHERE recurso = 'impressoras' AND id_unidade = 0 AND codigo = %s",
                    (str(codigo),))
        if not cur.fetchone():
            raise ValueError("Essa impressora não está no espelho do PDV. Puxe as Impressoras antes.")
    # ⚠️ 228: `impressora_pdv`, não `codigo_pdv` (único, e o envio do setor renomearia a impressora).
    cur.execute("UPDATE setores SET impressora_pdv = %s WHERE id = %s RETURNING id", (codigo or None, id_setor))
    if not cur.fetchone():
        raise LookupError("Setor não encontrado.")
    return {"message": "Impressora do setor gravada." if codigo else "Setor sem impressora."}


# ------------------------------------------------------------------ pronto para o PDV?

def pronto(cur, id_produto: int, id_unidade: int) -> dict:
    """O que falta para este produto ser CRIADO no PDV sem ajuste lá. Cada item: ok + o que fazer."""
    cur.execute("""
        SELECT p.id, p.nome, p.nome_curto, p.ativo, p.ncm, p.cest, p.um_estoque, p.codigo_pdv, p.integrado_pdv,
               p.id_pdv_categoria, pc.nome AS pdv_categoria, pc.ativo AS pdv_categoria_ativa,
               p.id_perfil_tributario, pt.nome AS perfil, pt.cfop, pt.csosn,
               p.id_setor, s.nome AS setor, coalesce(s.impressora_pdv, s.codigo_pdv) AS impressora,
               (SELECT pp.preco_venda FROM produto_precos pp
                 WHERE pp.id_produto = p.id AND pp.vigente_ate IS NULL
                   AND (pp.id_unidade = %(u)s OR pp.id_unidade IS NULL)
                 ORDER BY pp.id_unidade NULLS LAST LIMIT 1) AS preco
          FROM produtos p
          LEFT JOIN pdv_categorias pc ON pc.id = p.id_pdv_categoria
          LEFT JOIN perfis_tributarios pt ON pt.id = p.id_perfil_tributario
          LEFT JOIN setores s ON s.id = p.id_setor
         WHERE p.id = %(p)s""", {"p": id_produto, "u": id_unidade})
    p = cur.fetchone()
    if not p:
        raise LookupError("Produto não encontrado.")
    cur.execute("SELECT codigo FROM pdv_espelho WHERE recurso = 'unidades' AND id_unidade = 0")
    unidades = {r["codigo"].upper() for r in cur.fetchall()}
    itens = [
        ("categoria", "Categoria do PDV", bool(p["id_pdv_categoria"]) and p["pdv_categoria_ativa"] is not False,
         p["pdv_categoria"] or "Escolha a Categoria do PDV no produto (é o grupo do cardápio lá)."),
        ("perfil", "Grupo tributário", bool(p["id_perfil_tributario"] and p["cfop"] and p["csosn"]),
         p["perfil"] if p["id_perfil_tributario"] and p["cfop"] and p["csosn"]
         else ("O grupo escolhido não tem CFOP/CSOSN — escolha um completo." if p["id_perfil_tributario"]
               else "Escolha o Grupo tributário na aba PDV do produto (CFOP, CSOSN… da nota).")),
        ("ncm", "NCM", bool(p["ncm"] and len(str(p["ncm"]).strip()) == 8),
         p["ncm"] or "Preencha o NCM (8 dígitos) — a nota não sai sem ele."),
        ("impressora", "Impressora (pelo setor)", bool(p["impressora"]),
         (f"{p['setor']}" if p["impressora"] else
          (f"O setor {p['setor']} não tem impressora do PDV (menu PDV ▸ Setores e impressoras)." if p["setor"]
           else "Escolha o Setor no produto — é ele que diz em que impressora o item sai."))),
        ("preco", "Preço de venda", p["preco"] is not None and float(p["preco"]) > 0,
         f"R$ {float(p['preco']):.2f}".replace(".", ",") if p["preco"] is not None and float(p["preco"]) > 0
         else "Sem preço de venda nesta loja — o item entraria no caixa sem valor."),
        ("unidade", "Unidade aceita pelo PDV", (not unidades) or (str(p["um_estoque"] or "").upper() in unidades),
         p["um_estoque"] or "Sem unidade de estoque."),
    ]
    lista = [{"chave": k, "rotulo": r, "ok": ok, "detalhe": d} for k, r, ok, d in itens]
    faltam = [i for i in lista if not i["ok"]]
    return {"id_produto": p["id"], "pronto": not faltam, "faltam": len(faltam), "itens": lista,
            "ja_no_pdv": bool(p["codigo_pdv"])}


def impedimento_para_criar(linha: dict) -> str | None:
    """A trava do CRIAR no envio — as mesmas regras do `pronto`, com o que já veio na linha da fila."""
    falta = []
    if not linha.get("pdv_grupo_codigo"):
        falta.append("a Categoria do PDV")
    if not (linha.get("perfil_cfop") and linha.get("perfil_csosn")):
        falta.append("o Grupo tributário (completo)")
    if not (linha.get("ncm") and len(str(linha["ncm"]).strip()) == 8):
        falta.append("o NCM")
    if not linha.get("setor_codigo_pdv"):
        falta.append("a impressora do setor")
    if not falta:
        return None
    return ("Para criar no PDV sem ajuste lá, falta " + ", ".join(falta[:-1])
            + (" e " if len(falta) > 1 else "") + falta[-1] + ". Veja “Pronto para o PDV?” no produto.")


# ------------------------------------------------------------------ NCM e CEST pelo PDV (229)

def completar_fiscal(cur, gravar: bool) -> dict:
    """Preenche NCM e CEST VAZIOS no produto com o que o PDV tem (espelho de Produtos). Nunca sobrescreve: o que
    difere aparece para alguém decidir.

    ⚠️ Mudar NCM/CEST abre pendência de envio (gatilho do 044) — e aqui o valor VEIO do PDV, então não há nada a
    mandar. A pendência aberta por esta gravação é fechada na mesma transação; sem isso, o primeiro envio reescreveria
    o cadastro de centenas de produtos lá sem nada ter mudado.
    """
    dig = "regexp_replace({}, '\\D', '', 'g')"
    cur.execute(f"""
        SELECT p.id, p.nome, p.ncm, p.cest, p.codigo_pdv,
               {dig.format("coalesce(e.dados->>'codigoNCM', '')")} AS ncm_pdv,
               {dig.format("coalesce(e.dados->>'codigoCest', '')")} AS cest_pdv
          FROM produtos p
          JOIN pdv_espelho e ON e.recurso = 'produtos' AND e.id_unidade = 0 AND e.codigo = p.codigo_pdv
         ORDER BY p.nome""")  # noqa: S608
    so_digitos = lambda v: "".join(c for c in str(v or "") if c.isdigit())  # noqa: E731
    ncm_novos, cest_novos, divergentes = [], [], []
    for r in cur.fetchall():
        n_aqui, c_aqui = so_digitos(r["ncm"]), so_digitos(r["cest"])
        if r["ncm_pdv"] and not n_aqui:
            ncm_novos.append((r["id"], r["ncm_pdv"]))
        elif r["ncm_pdv"] and n_aqui != r["ncm_pdv"]:
            divergentes.append({"id_produto": r["id"], "nome": r["nome"], "campo": "NCM", "aqui": r["ncm"],
                                "pdv": r["ncm_pdv"]})
        if r["cest_pdv"] and not c_aqui:
            cest_novos.append((r["id"], r["cest_pdv"]))
        elif r["cest_pdv"] and c_aqui != r["cest_pdv"]:
            divergentes.append({"id_produto": r["id"], "nome": r["nome"], "campo": "CEST", "aqui": r["cest"],
                                "pdv": r["cest_pdv"]})
    if gravar and (ncm_novos or cest_novos):
        ids = sorted({i for i, _ in ncm_novos + cest_novos})
        # ⚠️ Só fecha a pendência que ESTA gravação abriu: a que já estava aberta (nome mudado, por exemplo) é
        # mudança real e tem de continuar na fila — o gatilho a reaproveita, então se guarda antes quem já tinha.
        cur.execute("""SELECT id_registro FROM pdv_pendencias
                        WHERE tipo = 'PRODUTO' AND id_registro = ANY(%s) AND resolvido_em IS NULL""", (ids,))
        ja_abertas = [r["id_registro"] for r in cur.fetchall()]
        cur.executemany("UPDATE produtos SET ncm = %s WHERE id = %s", [(v, i) for i, v in ncm_novos])
        cur.executemany("UPDATE produtos SET cest = %s WHERE id = %s", [(v, i) for i, v in cest_novos])
        cur.execute("""UPDATE pdv_pendencias SET resolvido_em = now()
                        WHERE tipo = 'PRODUTO' AND id_registro = ANY(%s) AND NOT (id_registro = ANY(%s))
                          AND resolvido_em IS NULL""", (ids, ja_abertas))
    return {"ncm": len(ncm_novos), "cest": len(cest_novos), "divergentes": divergentes[:200],
            "total_divergentes": len(divergentes), "gravado": gravar,
            "message": (f"{'Preenchidos' if gravar else 'A preencher'} pelo PDV: {len(ncm_novos)} NCM e "
                        f"{len(cest_novos)} CEST." + (f" {len(divergentes)} diferente(s) do PDV, sem mexer."
                                                       if divergentes else ""))}
