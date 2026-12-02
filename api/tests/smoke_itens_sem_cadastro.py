"""Itens SEM CADASTRO (175): no inventário (contar e pedir só com a descrição) e o "vincular ao cadastro"
(no inventário e na ordem de compra).

🔑 **Pedido do dono (02/12/2026):** *"na ordem de compra e no inventário podemos ter a opção de incluir um novo
produto que não está no sistema ainda. Assim colocaria somente uma descrição para posterior ajuste/cadastro."*

    python tests/smoke_itens_sem_cadastro.py        (API de pé na 9200)
"""

import atexit
import json
import sys
import time
import urllib.error
import urllib.request

sys.path.insert(0, ".")
sys.path.insert(0, "tests")

from comum import garantir_cozinha, garantir_locais  # noqa: E402
from database import get_cursor, init_pool  # noqa: E402

BASE = "http://127.0.0.1:9200"
ADMIN = ("admin@botane.com.br", "botane123")
ok = 0
falhas: list[str] = []


def chamar(metodo, caminho, corpo=None, token=None, bruto=False):
    req = urllib.request.Request(BASE + caminho, method=metodo)
    req.add_header("Content-Type", "application/json")
    req.add_header("X-Unidade", "1")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    dados = json.dumps(corpo, default=str).encode() if corpo is not None else None
    try:
        with urllib.request.urlopen(req, dados, timeout=60) as r:
            b = r.read()
            return r.status, (b if bruto else json.loads(b or b"null"))
    except urllib.error.HTTPError as e:
        b = e.read()
        try:
            return e.code, json.loads(b or b"null")
        except ValueError:
            return e.code, b


def checar(nome, condicao, detalhe=""):
    global ok
    if condicao:
        ok += 1
        print(f"  ok   {nome}")
    else:
        falhas.append(nome)
        print(f"  FALHA {nome} {str(detalhe)[:400]}")


_st, r = chamar("POST", "/auth/login", {"email": ADMIN[0], "senha": ADMIN[1]})
token = (r or {}).get("access_token")
checar("o administrador entra", bool(token))
init_pool()
marca = str(time.time_ns() // 100)[-6:]
abertas: list[int] = []
todas: list[int] = []
ordens: list[int] = []


def _limpar():
    for i in abertas:
        chamar("DELETE", f"/inventarios/{i}", token=token)
    with get_cursor() as cur:
        cur.execute("UPDATE inventario_itens SET id_ordem_item = NULL WHERE id_inventario = ANY(%s)", (todas,))
        cur.execute("UPDATE inventario_avulsos SET id_ordem_item = NULL WHERE id_inventario = ANY(%s)", (todas,))
        cur.execute("DELETE FROM ordem_compra_itens WHERE observacao = ANY(%s) OR id = ANY(%s)",
                    ([f"Inventário #{i}" for i in todas], ordens))


atexit.register(_limpar)


def novo(nome, **extra):
    st, r = chamar("POST", "/produtos", {"nome": nome, "tipo": "INSUMO", "um_estoque": "UN", **extra}, token=token)
    return (r or {}).get("id")


def abrir(local, produtos):
    st, inv = chamar("POST", "/inventarios", {"locais": [local], "produtos": produtos}, token=token)
    if st == 201:
        abertas.append(inv["id"])
        todas.append(inv["id"])
    return st, inv


l1 = garantir_locais(chamar, token, 1)[0]
base = novo(f"Sem cadastro base {marca}")
chamar("POST", "/estoque/entradas", {"id_produto": base, "quantidade": 1, "custo_unitario": 1, "id_local": l1["id"]},
       token=token)

print("1. incluir no inventário um item que não está no cadastro")
st, inv = abrir(l1["id"], [base])
id_inv = inv["id"]
avulso = lambda **k: chamar("POST", f"/inventarios/{id_inv}/avulsos",  # noqa: E731
                            {"descricao": f"Papel manteiga 40cm {marca}", "id_local": l1["id"], **k}, token=token)
st, r = avulso(qtd_contada=3)
checar("contagem sem unidade: 400", st == 400, (st, r))
st, r = avulso(qtd_contada=3, um="CX", qtd_pedir=2, um_pedir="CX")
a = next((x for x in (r or {}).get("avulsos", []) if x["descricao"].endswith(marca)), {})
checar("entra só com a descrição, a contagem e o pedido", st == 201 and float(a.get("qtd_contada") or 0) == 3
       and a.get("um") == "CX" and float(a.get("qtd_pedir") or 0) == 2 and a.get("local") == l1["nome"], (st, r))
with get_cursor() as cur:
    cur.execute("SELECT count(*) AS n FROM inventario_itens WHERE id_inventario = %s", (id_inv,))
    n_itens = cur.fetchone()["n"]
checar("⚠️ não vira linha da contagem nem mexe no estoque", n_itens == 1, n_itens)
st, r = chamar("PUT", f"/inventarios/{id_inv}/avulsos/{a['id']}",
               {"descricao": f"Papel manteiga 40 cm {marca}", "id_local": l1["id"], "qtd_contada": 4, "um": "CX",
                "qtd_pedir": 2, "um_pedir": "CX"}, token=token)
a = next((x for x in (r or {}).get("avulsos", []) if x["id"] == a["id"]), {})
checar("corrige a descrição e a contagem", st == 200 and float(a.get("qtd_contada") or 0) == 4
       and "40 cm" in a.get("descricao", ""), (st, a))
st, r2 = avulso(descricao=f"Outro sem cadastro {marca}", qtd_contada=1, um="UN")
outro = next((x for x in (r2 or {}).get("avulsos", []) if x["descricao"].startswith("Outro")), {})
st, r2 = chamar("DELETE", f"/inventarios/{id_inv}/avulsos/{outro['id']}", token=token)
checar("tira um item sem cadastro", st == 200 and all(x["id"] != outro["id"] for x in r2["avulsos"]), (st, r2))
cozinha = garantir_cozinha(chamar, token)
checar("quem não conta inventário não inclui (403)",
       chamar("POST", f"/inventarios/{id_inv}/avulsos", {"descricao": "x x", "id_local": l1["id"]}, token=cozinha)[0] == 403)
st, pdf = chamar("GET", f"/inventarios/{id_inv}/folha-papel.pdf", token=token, bruto=True)
import fitz  # noqa: E402
texto = "".join(p.get_text() for p in fitz.open(stream=pdf, filetype="pdf")) if st == 200 else ""
checar("a folha em papel tem as linhas em branco para os achados sem cadastro",
       "Achados sem cadastro" in texto and "Descrição (sem cadastro)" in texto, texto[-300:])

print("\n2. com a contagem ABERTA, vincular ao produto cadastrado vira linha normal")
cadastrado = novo(f"Papel manteiga cadastrado {marca}", um_compra="CX", fator_compra=10)
with get_cursor() as cur:  # 1 CX = 10 UN (embalagem do produto), para converter o que se contou
    cur.execute("INSERT INTO produto_unidades (id_produto, um, fator, padrao) VALUES (%s, 'CX', 10, true) "
                "ON CONFLICT DO NOTHING", (cadastrado,))
st, r = chamar("POST", f"/inventarios/{id_inv}/avulsos/{a['id']}/vincular", {"id_produto": cadastrado}, token=token)
item = next((i for i in (r or {}).get("itens", []) if i["id_produto"] == cadastrado), {})
a2 = next((x for x in (r or {}).get("avulsos", []) if x["id"] == a["id"]), {})
checar("vira linha da contagem: 4 CX = 40 UN, marcada como incluída, com o pedido junto",
       st == 200 and float(item.get("qtd_contada") or 0) == 40 and item.get("incluido") is True
       and float(item.get("qtd_pedir") or 0) == 2 and item.get("um_pedir") == "CX", (st, item))
checar("e o item sem cadastro fica marcado com o produto", a2.get("id_produto") == cadastrado and a2.get("id_item"), a2)
checar("vincular de novo: 409", chamar("POST", f"/inventarios/{id_inv}/avulsos/{a['id']}/vincular",
                                       {"id_produto": cadastrado}, token=token)[0] == 409)

print("\n3. um sem cadastro que só se cadastra DEPOIS: o pedido vai em texto livre e se vincula depois")
st, r = avulso(descricao=f"Guardanapo kraft {marca}", qtd_contada=2, um="UN", qtd_pedir=5, um_pedir="UN")
kraft = next((x for x in r["avulsos"] if x["descricao"].startswith("Guardanapo")), {})
st, r = chamar("POST", f"/inventarios/{id_inv}/fechar", token=token)
checar("fecha: o pedido do vinculado e o do sem cadastro vão para a ordem (2)",
       st == 200 and r.get("pedidos_de_compra") == 2, (st, r))
if st == 200:
    abertas.remove(id_inv)
with get_cursor() as cur:
    cur.execute("""SELECT id, id_produto, descricao_livre, quantidade, um FROM ordem_compra_itens
                    WHERE observacao = %s ORDER BY id""", (f"Inventário #{id_inv}",))
    na_ordem = [dict(x) for x in cur.fetchall()]
    cur.execute("SELECT quantidade FROM estoque_saldos WHERE id_produto = %s AND id_local = %s", (cadastrado, l1["id"]))
    saldo = (cur.fetchone() or {}).get("quantidade")
livre = next((o for o in na_ordem if o["descricao_livre"] and "Guardanapo" in o["descricao_livre"]), None)
checar("o sem cadastro entrou na ordem em texto livre (5 UN)", livre and livre["id_produto"] is None
       and float(livre["quantidade"]) == 5, na_ordem)
checar("o vinculado acertou o estoque no fechamento (40 UN)", saldo is not None and float(saldo) == 40, saldo)
guardanapo = novo(f"Guardanapo kraft cadastrado {marca}")
st, r = chamar("POST", f"/inventarios/{id_inv}/avulsos/{kraft['id']}/vincular", {"id_produto": guardanapo}, token=token)
k2 = next((x for x in (r or {}).get("avulsos", []) if x["id"] == kraft["id"]), {})
checar("fechada, vincular só registra o produto (não cria linha)", st == 200 and k2.get("id_produto") == guardanapo
       and not k2.get("id_item"), (st, k2))
with get_cursor() as cur:
    cur.execute("SELECT id_produto, descricao_livre, vinculado_em FROM ordem_compra_itens WHERE id = %s", (livre["id"],))
    ordem_depois = dict(cur.fetchone())
checar("e o item da ordem (ainda sem produto) é vinculado junto, guardando a descrição",
       ordem_depois["id_produto"] == guardanapo and ordem_depois["descricao_livre"] and ordem_depois["vinculado_em"],
       ordem_depois)

print("\n4. na ordem de compra: vincular ao cadastro um item pedido em texto livre")
# Pedido em KG: o produto que vai ser cadastrado se pede em CX ou UN, então a unidade precisa ser escolhida.
st, r = chamar("POST", "/ordens-compra", {"descricao_livre": f"Filme PVC 30cm {marca}", "quantidade": 3, "um": "KG"},
               token=token)
checar("pede em texto livre (já existia)", st == 201, (st, r))
id_ordem = r.get("id")
ordens.append(id_ordem)
filme = novo(f"Filme PVC cadastrado {marca}", um_compra="CX", fator_compra=1)
st, r = chamar("POST", f"/ordens-compra/{id_ordem}/vincular", {"id_produto": filme}, token=token)
checar("unidade que o produto não usa: 400 dizendo quais servem", st == 400 and "CX" in str(r), (st, r))
st, r = chamar("POST", f"/ordens-compra/{id_ordem}/vincular", {"id_produto": filme, "um": "CX"}, token=token)
checar("vincula escolhendo a unidade", st == 200 and r.get("um") == "CX", (st, r))
st, lista = chamar("GET", f"/ordens-compra?status=A_COMPRAR&busca={marca}&limite=200", token=token)
linha_ordem = next((x for x in (lista or []) if x.get("id") == id_ordem), {})
checar("na lista: agora é o produto, e não mais 'fora do cadastro'", linha_ordem.get("id_produto") == filme
       and linha_ordem.get("fora_do_cadastro") is False, linha_ordem)
checar("vincular de novo: 409", chamar("POST", f"/ordens-compra/{id_ordem}/vincular", {"id_produto": filme},
                                       token=token)[0] == 409)
produzido = novo(f"Sem cadastro produzido {marca}", tipo="PRODUZIDO")
st, r2 = chamar("POST", "/ordens-compra", {"descricao_livre": f"Outro livre {marca}", "quantidade": 1, "um": "UN"},
                token=token)
ordens.append(r2.get("id"))
checar("produto produzido não se vincula (409)", chamar("POST", f"/ordens-compra/{r2.get('id')}/vincular",
                                                         {"id_produto": produzido}, token=token)[0] == 409)
# A regra do corrigir (165/166): aprovado, quem só pediu não vincula mais.
st, r3 = chamar("POST", "/ordens-compra", {"descricao_livre": f"Pedido da cozinha {marca}", "quantidade": 1, "um": "UN"},
                token=cozinha)
if st == 201:
    ordens.append(r3["id"])
    chamar("POST", "/ordens-compra/aprovar", {"ids": [r3["id"]]}, token=token)
    st, r4 = chamar("POST", f"/ordens-compra/{r3['id']}/vincular", {"id_produto": filme}, token=cozinha)
    checar("aprovado, quem só pediu não vincula (409)", st == 409, (st, r4))
with get_cursor() as cur:
    cur.execute("SELECT count(*) AS n FROM auditoria WHERE entidade = 'ordem_compra' AND id_entidade::text = %s "
                "AND acao = 'vincular'", (str(id_ordem),))
    n_aud = cur.fetchone()["n"]
checar("o vínculo fica na auditoria", n_aud == 1, n_aud)

print(f"\n{ok} passaram, {len(falhas)} falharam")
for x in falhas:
    print("  -", x)
sys.exit(1 if falhas else 0)
