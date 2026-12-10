"""Painel de compras — as variações de preço de compra (10/12/2026, pedido do dono).

Monta um cenário PRÓPRIO direto no banco (só notas lançadas e itens — o painel só lê notas, nada passa pelo estoque)
e confere a conta contra números feitos à mão:

    Produto A (categoria X), forn. F1:  01/01 → 10,00 (antes do período) · 05/03 → 11,00 × 10 · 20/03 → 12,00 × 5
    Produto A,                forn. F2:  10/03 → 9,00 × 10              (sem compra anterior desse fornecedor)
    Produto B (categoria X), forn. F1:  15/02 → 20,00 (antes)            · 12/03 → 18,00 × 4
    Produto C (categoria Y), forn. F2:  08/03 → 5,00 × 2                 (uma compra só: sem base)
    Período: março do ano do cenário.

1. por produto: antes/último/variação/impacto/menor/maior; o "antes" vem de ANTES do período
2. o que se comprou uma vez só fica sem base (variação nula, impacto zero) mas soma no comprado
3. os totais: comprado, notas, subiram/caíram, impacto alta/queda/líquido e a média ponderada
4. por fornecedor: cada produto contra o MESMO fornecedor (A em F2 não tem base; não vira aumento)
5. por categoria: soma das linhas de produto
6. filtros: fornecedor (o "antes" passa a ser o daquele fornecedor), categoria, busca, sentido; as opções não somem
7. ordem: impacto, queda, nome
8. "todas as datas": sem início, a base é a primeira compra
9. a série de compras do produto, com a de antes do período
10. sem login: 401 (a chave é compras.notas ou cmv.relatorios)

    python tests/smoke_compras_painel.py      (API de pé na 9200)
"""

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, ".")

from database import get_cursor  # noqa: E402

BASE = os.environ.get("BOTANE_API", "http://127.0.0.1:9200")
ADMIN = ("admin@botane.com.br", "botane123")
UNIDADE = 1
ok = 0
falhas: list[str] = []
marca = str(time.time_ns() // 1000)[-7:]
ANO = 2031  # um ano sem nota nenhuma: o cenário fica sozinho no período


def chamar(metodo, caminho, corpo=None, token=None):
    req = urllib.request.Request(BASE + caminho, method=metodo)
    req.add_header("X-Unidade", str(UNIDADE))
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    dados = None
    if corpo is not None:
        req.add_header("Content-Type", "application/json")
        dados = json.dumps(corpo, default=str).encode()
    try:
        with urllib.request.urlopen(req, dados, timeout=120) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        b = e.read()
        try:
            return e.code, json.loads(b or b"null")
        except json.JSONDecodeError:
            return e.code, {"detail": b.decode(errors="replace")}


def checar(nome, condicao, extra=""):
    global ok
    if condicao:
        ok += 1
        print(f"  ok   {nome}")
    else:
        falhas.append(nome)
        print(f"  FALHA {nome} {extra}")


def perto(a, b):
    return a is not None and abs(float(a) - float(b)) < 0.005


st, r = chamar("POST", "/auth/login", {"usuario": ADMIN[0], "senha": ADMIN[1]})
if st != 200:
    print("API não respondeu ao login:", st, r)
    sys.exit(1)
token = r["access_token"]

ids = {"notas": [], "produtos": [], "fornecedores": [], "categorias": []}


def limpar():
    with get_cursor() as cur:
        if ids["notas"]:
            cur.execute("DELETE FROM nota_itens WHERE id_nota = ANY(%s)", (ids["notas"],))
            cur.execute("DELETE FROM notas_entrada WHERE id = ANY(%s)", (ids["notas"],))
        if ids["produtos"]:
            cur.execute("DELETE FROM produtos WHERE id = ANY(%s)", (ids["produtos"],))
        if ids["fornecedores"]:
            cur.execute("DELETE FROM fornecedores WHERE id = ANY(%s)", (ids["fornecedores"],))
        if ids["categorias"]:
            cur.execute("DELETE FROM categorias WHERE id = ANY(%s)", (ids["categorias"],))


try:
    with get_cursor() as cur:
        def novo(sql, params):
            cur.execute(sql + " RETURNING id", params)
            return cur.fetchone()["id"]
        cx = novo("INSERT INTO categorias (nome) VALUES (%s)", (f"PAINEL X {marca}",))
        cy = novo("INSERT INTO categorias (nome) VALUES (%s)", (f"PAINEL Y {marca}",))
        ids["categorias"] += [cx, cy]
        f1 = novo("INSERT INTO fornecedores (nome) VALUES (%s)", (f"PAINEL F1 {marca}",))
        f2 = novo("INSERT INTO fornecedores (nome) VALUES (%s)", (f"PAINEL F2 {marca}",))
        ids["fornecedores"] += [f1, f2]
        prod = {}
        for k, cat in (("A", cx), ("B", cx), ("C", cy)):
            prod[k] = novo("""INSERT INTO produtos (codigo, nome, tipo, um_estoque, id_categoria)
                              VALUES (%s, %s, 'INSUMO', 'KG', %s)""", (f"PNL{k}{marca}", f"PAINEL {k} {marca}", cat))
        ids["produtos"] += list(prod.values())

        def nota(forn, data, itens):
            n = novo("""INSERT INTO notas_entrada (id_unidade, id_fornecedor, numero, data_emissao, data_entrada,
                                                   status, origem)
                        VALUES (%s, %s, %s, %s, %s, 'LANCADA', 'MANUAL')""",
                     (UNIDADE, forn, f"9{marca[-4:]}{len(ids['notas'])}", f"{ANO}-{data}", f"{ANO}-{data}"))
            ids["notas"].append(n)
            for seq, (k, q, preco) in enumerate(itens, 1):
                cur.execute("""INSERT INTO nota_itens (id_nota, seq, descricao_fornecedor, quantidade, valor_unitario,
                                                       valor_total, id_produto, quantidade_convertida,
                                                       custo_aquisicao_unitario)
                               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                            (n, seq, f"item {k}", q, preco, q * preco, prod[k], q, preco))
        nota(f1, "01-01", [("A", 3, 10)])
        nota(f1, "02-15", [("B", 2, 20)])
        nota(f1, "03-05", [("A", 10, 11)])
        nota(f2, "03-08", [("C", 2, 5)])
        nota(f2, "03-10", [("A", 10, 9)])
        nota(f1, "03-12", [("B", 4, 18)])
        nota(f1, "03-20", [("A", 5, 12)])

    PER = f"inicio={ANO}-03-01&fim={ANO}-03-31"

    def painel(extra=""):
        s, d = chamar("GET", f"/compras-painel/precos?{PER}&{extra}", token=token)
        return s, d

    print("\n1-3. por produto e totais")
    s, d = painel("agrupar=produto")
    checar("responde 200", s == 200, (s, d))
    L = {l["produto"]: l for l in d.get("linhas", [])}
    a, b, c = L.get(f"PAINEL A {marca}"), L.get(f"PAINEL B {marca}"), L.get(f"PAINEL C {marca}")
    checar("os três produtos do período", a and b and c and d["total_linhas"] == 3, list(L))
    # A: antes = 10 (01/01, F1), último = 12 (20/03), qtd 25, valor 110+90+60 = 260, impacto (12-10)*25 = 50
    checar("A: o antes vem de ANTES do período", perto(a["antes"], 10) and a["data_antes"] == f"{ANO}-01-01"
           and a["antes_no_periodo"] is False, a)
    checar("A: último, menor e maior", perto(a["ultimo"], 12) and perto(a["menor"], 9) and perto(a["maior"], 12), a)
    checar("A: variação +20% e impacto +50", perto(a["variacao_pct"], 20) and perto(a["impacto"], 50), a)
    checar("A: comprado 25 kg = 260", perto(a["quantidade"], 25) and perto(a["valor"], 260) and a["compras"] == 3, a)
    checar("A: dois fornecedores", sorted(a["fornecedores"]) == [f"PAINEL F1 {marca}", f"PAINEL F2 {marca}"], a)
    # B: antes 20 (15/02), último 18, qtd 4, impacto -8, -10%
    checar("B caiu: -10% e impacto -8", perto(b["variacao_pct"], -10) and perto(b["impacto"], -8), b)
    checar("C, comprado uma vez só: sem base", c["variacao_pct"] is None and c["antes"] is None
           and perto(c["impacto"], 0) and perto(c["valor"], 10), c)
    t = d["totais"]
    checar("totais: comprado 342 em 5 notas e 3 produtos", perto(t["valor"], 342) and t["notas"] == 5
           and t["produtos"] == 3, t)
    checar("totais: 2 comparáveis, 1 subiu, 1 caiu", t["comparaveis"] == 2 and t["subiram"] == 1 and t["cairam"] == 1, t)
    checar("totais: impacto +50, -8, líquido +42", perto(t["impacto_alta"], 50) and perto(t["impacto_queda"], -8)
           and perto(t["impacto"], 42), t)
    # base ponderada: 10*25 + 20*4 = 330 → 42/330
    checar("média ponderada pelo volume", perto(t["variacao_pct"], 42 / 330 * 100), t)
    checar("as opções dos filtros", {x["nome"] for x in d["categorias"]} == {f"PAINEL X {marca}", f"PAINEL Y {marca}"}
           and {x["chave"] for x in d["fornecedores"]} == {str(f1), str(f2)}, (d["categorias"], d["fornecedores"]))

    print("\n4. por fornecedor")
    s, d = painel("agrupar=fornecedor")
    G = {g["nome"]: g for g in d["linhas"]}
    g1, g2 = G.get(f"PAINEL F1 {marca}"), G.get(f"PAINEL F2 {marca}")
    # F1: A (10 → 12, qtd 15) impacto 30, B impacto -8 → 22; base 10*15 + 20*4 = 230
    checar("F1: A contra o próprio F1 (+30) e B (-8)", g1 and perto(g1["impacto"], 22) and g1["subiram"] == 1
           and g1["cairam"] == 1 and g1["produtos"] == 2, g1)
    checar("F1: variação ponderada", perto(g1["variacao_pct"], 22 / 230 * 100), g1)
    checar("F2: A sem anterior em F2 e C de uma compra — nada comparável, trocar de fornecedor não é aumento",
           g2 and g2["comparaveis"] == 0 and perto(g2["impacto"], 0) and g2["variacao_pct"] is None
           and perto(g2["valor"], 100), g2)

    print("\n5. por categoria")
    s, d = painel("agrupar=categoria")
    G = {g["nome"]: g for g in d["linhas"]}
    checar("X soma A e B (+42); Y só C", perto(G[f"PAINEL X {marca}"]["impacto"], 42)
           and G[f"PAINEL X {marca}"]["produtos"] == 2 and G[f"PAINEL Y {marca}"]["comparaveis"] == 0, G)
    checar("a chave da categoria é o id (para abrir os produtos)", G[f"PAINEL X {marca}"]["chave"] == str(cx), G)

    print("\n6. filtros")
    s, d = painel(f"fornecedor={f2}")
    L = {l["produto"]: l for l in d["linhas"]}
    checar("com F2: só o que veio de F2, e o 'antes' de A passa a ser o de F2 (a primeira no período)",
           set(L) == {f"PAINEL A {marca}", f"PAINEL C {marca}"} and L[f"PAINEL A {marca}"]["variacao_pct"] is None, L)
    checar("e as opções de fornecedor não somem", len(d["fornecedores"]) == 2, d["fornecedores"])
    s, d = painel(f"fornecedor={f1}")
    a = next(l for l in d["linhas"] if l["produto"] == f"PAINEL A {marca}")
    checar("com F1: A de 10 a 12 em 15 kg = +30", perto(a["impacto"], 30) and perto(a["quantidade"], 15), a)
    s, d = painel(f"categoria={cy}")
    checar("categoria Y: só C", [l["produto"] for l in d["linhas"]] == [f"PAINEL C {marca}"], d["linhas"])
    s, d = painel(f"busca=painel+b+{marca}")
    checar("busca pelo nome", [l["produto"] for l in d["linhas"]] == [f"PAINEL B {marca}"], d["linhas"])
    s, d = painel(f"busca=PNLA{marca}")
    checar("busca pelo código exato", [l["produto"] for l in d["linhas"]] == [f"PAINEL A {marca}"], d["linhas"])
    s, d = painel("sentido=subiram")
    checar("só os que subiram", [l["produto"] for l in d["linhas"]] == [f"PAINEL A {marca}"], d["linhas"])
    s, d = painel("sentido=cairam")
    checar("só os que caíram", [l["produto"] for l in d["linhas"]] == [f"PAINEL B {marca}"], d["linhas"])

    print("\n7. ordem")
    s, d = painel("ordem=impacto")
    checar("impacto: A (50), B (8), C (0)", [l["produto"][7] for l in d["linhas"]] == ["A", "B", "C"], d["linhas"])
    s, d = painel("ordem=queda")
    checar("queda: B primeiro", d["linhas"][0]["produto"] == f"PAINEL B {marca}", d["linhas"])
    s, d = painel("ordem=nome")
    checar("nome", [l["produto"][7] for l in d["linhas"]] == ["A", "B", "C"], d["linhas"])

    print("\n8. todas as datas")
    s, d = chamar("GET", f"/compras-painel/precos?fim={ANO}-12-31&fornecedor={f1}", token=token)
    a = next((l for l in d.get("linhas", []) if l["produto"] == f"PAINEL A {marca}"), None)
    checar("sem início: todas as datas, base = a primeira compra (10 → 12 em 18 kg = +36)",
           d.get("todas_as_datas") and a and perto(a["antes"], 10) and a["antes_no_periodo"] and perto(a["impacto"], 36),
           a)

    print("\n9. a série de compras do produto")
    s, serie = chamar("GET", f"/compras-painel/precos/{prod['A']}?{PER}", token=token)
    checar("4 linhas: as 3 do período e a de antes, da mais recente para a mais antiga",
           s == 200 and [x["preco"] for x in serie] == [12, 9, 11, 10] and serie[-1]["antes_do_periodo"]
           and not serie[0]["antes_do_periodo"], serie)
    checar("cada uma com a variação sobre a anterior", perto(serie[0]["variacao_pct"], (12 - 9) / 9 * 100)
           and perto(serie[2]["variacao_pct"], 10) and serie[-1]["variacao_pct"] is None, serie)
    s, serie = chamar("GET", f"/compras-painel/precos/{prod['A']}?{PER}&fornecedor={f2}", token=token)
    checar("com fornecedor: só as dele", s == 200 and [x["preco"] for x in serie] == [9], serie)

    print("\n10. permissão")
    s, _ = chamar("GET", f"/compras-painel/precos?{PER}")
    checar("sem login: 401", s == 401, s)
finally:
    limpar()

print(f"\n{ok} passaram, {len(falhas)} falharam")
if falhas:
    for f in falhas:
        print("  -", f)
    sys.exit(1)
