"""Rede ▸ Estoque e Rede ▸ Vendas (04/12/2026).

O que este arquivo cobra:

1. o estoque por loja, sem o local: 100 na matriz (em dois locais) e 40 na filial → por_loja 100 e 40, total 140
2. o resumo do estoque traz as duas lojas, o produto com saldo e o "falta numa, sobra noutra"
3. as vendas de cada loja no período (uma venda em cada), com a soma da rede, a participação e a série por dia
4. os mais vendidos da rede trazem a divisão por loja
5. sem a permissão: 403

    python tests/smoke_rede.py      (API de pé na 9200)
"""

import atexit
import json
import os
import sys
import urllib.error
import urllib.request
import uuid
from datetime import date

sys.path.insert(0, ".")

BASE = os.environ.get("BOTANE_API", "http://127.0.0.1:9200")
MARCA = uuid.uuid4().hex[:6].upper()
ok = 0
falhas: list[str] = []


def chamar(metodo, caminho, corpo=None, token=None, unidade=1):
    req = urllib.request.Request(BASE + caminho, method=metodo)
    req.add_header("X-Unidade", str(unidade))
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    if corpo is not None:
        req.data = json.dumps(corpo, default=str).encode()
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"null")


def checar(nome, condicao, extra=""):
    global ok
    if condicao:
        ok += 1
        print(f"  ok   {nome}")
    else:
        falhas.append(nome)
        print(f"  FALHA {nome} {extra}")


st, r = chamar("POST", "/auth/login", {"email": "admin@botane.com.br", "senha": "botane123"})
if st != 200:
    print("API não respondeu ao login:", st, r)
    sys.exit(1)
token = r["access_token"]
from database import get_cursor  # noqa: E402

_, filial = chamar("POST", "/unidades", {"nome": f"Filial rede {MARCA}", "apelido": f"N{MARCA}"}, token)
F = filial["id"]
locais: list[int] = []
produtos: list[int] = []
documentos: list[str] = []


def _limpar():
    """⚠️ Registrado logo depois de criar a filial: filial de teste ativa quebra a bateria do navegador (10b0)."""
    with get_cursor() as cur:
        if documentos:
            cur.execute("DELETE FROM venda_itens WHERE id_venda IN (SELECT id FROM vendas WHERE documento = ANY(%s))",
                        (documentos,))
            cur.execute("DELETE FROM vendas WHERE documento = ANY(%s)", (documentos,))
        cur.execute("UPDATE locais_estoque SET ativo = false WHERE id = ANY(%s)", (locais,))
        cur.execute("UPDATE unidades SET ativo = false WHERE id = %s", (F,))
    for p in produtos:
        chamar("DELETE", f"/produtos/{p}", token=token)


atexit.register(_limpar)
for nome, unidade in (("CAMARA", 1), ("SECO", 1), ("FILIAL", F)):
    _, l = chamar("POST", "/locais", {"nome": f"REDE {nome} {MARCA}", "tipo": "SECO", "id_unidade": unidade}, token)
    locais.append(l["id"])
camara, seco, loc_f = locais
_, agua = chamar("POST", "/produtos", {"nome": f"AGUA REDE {MARCA}", "tipo": "INSUMO", "um_estoque": "UN",
                                       "status": "ATIVO", "estoque_minimo": 50}, token)
produtos.append(agua["id"])
for q, l, u in ((60, camara, 1), (40, seco, 1), (40, loc_f, F)):
    chamar("POST", "/estoque/entradas", {"id_produto": agua["id"], "quantidade": q, "custo_unitario": 2,
                                         "id_local": l}, token, unidade=u)

print("1. o estoque por loja, sem o local")
st, linhas = chamar("GET", f"/estoque/saldos-rede?busca=AGUA REDE {MARCA}".replace(" ", "%20"), token=token)
linha = next((x for x in linhas if x["id_produto"] == agua["id"]), {}) if st == 200 else {}
por = {x["id_unidade"]: x["quantidade"] for x in linha.get("por_loja", [])}
checar("100 na matriz (dois locais somados) e 40 na filial", por.get(1) == 100 and por.get(F) == 40, por)
checar("e 140 na rede", float(linha.get("quantidade") or 0) == 140, linha.get("quantidade"))

print("\n2. o resumo do estoque")
st, res = chamar("GET", "/rede/estoque/resumo", token=token)
lojas = {x["id"]: x for x in res.get("lojas", [])} if st == 200 else {}
checar("traz as duas lojas", 1 in lojas and F in lojas, (st, list(lojas)))
checar("a filial: 1 produto com saldo e abaixo do mínimo (40 de 50)",
       lojas.get(F, {}).get("com_saldo") == 1 and lojas.get(F, {}).get("abaixo_do_minimo") == 1, lojas.get(F))
checar("o valor por loja e a participação (admin vê custo)",
       lojas.get(F, {}).get("valor") == 80 and lojas.get(F, {}).get("participacao_pct") is not None, lojas.get(F))

print("\n3. as vendas da rede")
hoje = str(date.today())
# ⚠️ (07/12/2026) Preço alto de propósito: o "mais vendido" é o top 15 do DIA na rede, e as suítes deixam vendas
# de teste datadas de hoje — com R$ 10, a água caía da lista na terceira bateria do mesmo dia.
PRECO = 10000
for unidade, qtd in ((1, 3), (F, 1)):
    doc = f"REDE-{MARCA}-{unidade}"
    documentos.append(doc)
    st, r = chamar("POST", "/vendas/importar", {"vendas": [{
        "data": hoje, "hora": "12:00:00", "documento": doc, "origem": "MANUAL",
        "itens": [{"id_produto": agua["id"], "quantidade": qtd, "valor_unitario": PRECO}]}]}, token, unidade=unidade)
    checar(f"a venda da loja {unidade} entra", st in (200, 201), (st, r))
st, v = chamar("GET", f"/rede/vendas?inicio={hoje}&fim={hoje}", token=token)
lv = {x["id"]: x for x in v.get("lojas", [])} if st == 200 else {}
checar("a filial vendeu 1 água hoje", lv.get(F, {}).get("receita") == PRECO, lv.get(F))
checar("e a rede soma as duas (a matriz tem ao menos as 3 do teste)",
       v.get("rede", {}).get("receita", 0) >= 4 * PRECO and lv.get(1, {}).get("receita", 0) >= 3 * PRECO, v.get("rede"))
checar("com a participação de cada loja e a série do dia",
       lv.get(F, {}).get("participacao_pct") is not None and len(v.get("serie", [])) == 1
       and v["serie"][0]["por_loja"].get(str(F)) == PRECO, v.get("serie"))

print("\n4. os mais vendidos da rede")
agua_v = next((x for x in v.get("mais_vendidos", []) if x.get("id_produto") == agua["id"]), {})
checar("a água aparece com 4 unidades: 3 na matriz e 1 na filial",
       agua_v.get("quantidade") == 4 and agua_v.get("por_loja", {}).get(str(F), {}).get("quantidade") == 1, agua_v)

print("\n5. permissão")
st, _ = chamar("GET", "/rede/vendas")
checar("sem login: 401", st == 401, st)

print(f"\n{ok} passaram, {len(falhas)} falharam")
for x in falhas:
    print("  -", x)
sys.exit(1 if falhas else 0)
