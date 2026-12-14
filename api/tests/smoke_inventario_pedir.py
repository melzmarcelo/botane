"""Inventário (174): a folha para contar no papel, o mínimo na contagem e pedir para compra.

🔑 **Pedido do dono (02/12/2026):** *"gerar relatório da planilha dos produtos no inventário, para o
cliente utilizar o papel para contar (setor e local, produtos, quantidade mínima, unidade padrão, espaço
para a contagem, para a contagem de produto aberto e para solicitar quantidade para compra). Na contagem
pelo sistema, adicionar também a quantidade mínima e uma opção para solicitar quantidade para compra; após
finalizado o inventário, é gerado para a ordem de compra."*

    python tests/smoke_inventario_pedir.py        (API de pé na 9200)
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


def _limpar():
    for i in abertas:
        chamar("DELETE", f"/inventarios/{i}", token=token)
    # Os itens da ordem de compra que estas contagens geraram (a contagem fechada fica, como nas outras suítes).
    with get_cursor() as cur:
        cur.execute("UPDATE inventario_itens SET id_ordem_item = NULL WHERE id_inventario = ANY(%s)", (todas,))
        # ⚠️ A segunda contagem SOMA na mesma linha e a observação vira "Inventário #A · Inventário #B":
        # o `= ANY` exato deixava uma linha A comprar por rodada, e elas empurravam os pedidos do roteiro
        # de navegador para fora da primeira página (03/12/2026). Casa cada pedaço da observação.
        cur.execute("""DELETE FROM ordem_compra_itens
                        WHERE string_to_array(observacao, ' · ') && %s::text[]""",
                    ([f"Inventário #{i}" for i in todas],))


atexit.register(_limpar)


def novo(nome, **extra):
    st, r = chamar("POST", "/produtos", {"nome": nome, "tipo": "INSUMO", "um_estoque": "UN", **extra}, token=token)
    return (r or {}).get("id")


def abrir(local, produtos):
    # Só os produtos da rodada: o local de teste pode ter milhares (e a folha sairia com todos).
    st, inv = chamar("POST", "/inventarios", {"locais": [local], "produtos": produtos}, token=token)
    if st == 201:
        abertas.append(inv["id"])
        todas.append(inv["id"])
    return st, inv


def linha(inv, id_produto):
    return next((i for i in (inv or {}).get("itens", []) if i["id_produto"] == id_produto), {})


print("0. cenário: um produto comprado (mínimo 10, compra em CX de 12) e um produzido")
l1 = garantir_locais(chamar, token, 1)[0]
comprado = novo(f"Pedir comprado {marca}", estoque_minimo=10, um_compra="CX", fator_compra=12)
produzido = novo(f"Pedir produzido {marca}", tipo="PRODUZIDO")
for p in (comprado, produzido):
    chamar("POST", "/estoque/entradas", {"id_produto": p, "quantidade": 5, "custo_unitario": 2, "id_local": l1["id"]},
           token=token)
st, inv = abrir(l1["id"], [comprado, produzido])
checar("abre a contagem", st == 201, (st, inv))
id_inv = inv["id"]
st, inv = chamar("GET", f"/inventarios/{id_inv}", token=token)
a, b = linha(inv, comprado), linha(inv, produzido)
checar("a contagem traz o mínimo do produto e a unidade de compra",
       float(a.get("estoque_minimo") or 0) == 10 and a.get("um_compra") == "CX" and a.get("comprado") is True, a)
checar("e diz que o produzido não se compra", b.get("comprado") is False, b)

print("\n1. pedir para compra na contagem")
pedir = lambda **k: chamar("PUT", f"/inventarios/{id_inv}/pedir",  # noqa: E731
                           {"id_produto": comprado, "id_local": l1["id"], **k}, token=token)
st, r = pedir(quantidade=2, um="CX")
checar("pede 2 CX: fica na linha, com quem pediu", st == 200 and float(r["item"]["qtd_pedir"]) == 2
       and r["item"]["um_pedir"] == "CX" and r["item"]["pedir_por"], (st, r))
st, r = pedir(quantidade=1, um="KG")
checar("unidade em que o produto não se pede: 400", st == 400, (st, r))
st, r = chamar("PUT", f"/inventarios/{id_inv}/pedir", {"id_produto": produzido, "id_local": l1["id"],
                                                       "quantidade": 1, "um": "UN"}, token=token)
checar("produzido não se pede (409, como na ordem de compra)", st == 409, (st, r))
st, r = pedir(quantidade=0)
checar("zero desfaz o pedido", st == 200 and r["item"]["qtd_pedir"] is None, (st, r))
st, r = pedir(quantidade=3)
checar("sem unidade, vale a de compra (CX)", st == 200 and r["item"]["um_pedir"] == "CX"
       and float(r["item"]["qtd_pedir"]) == 3, (st, r))
cozinha = garantir_cozinha(chamar, token)
checar("quem não conta inventário não pede (403)",
       chamar("PUT", f"/inventarios/{id_inv}/pedir", {"id_produto": comprado, "id_local": l1["id"], "quantidade": 1},
              token=cozinha)[0] == 403)
with get_cursor() as cur:
    cur.execute("SELECT count(*) AS n FROM ordem_compra_itens WHERE observacao = %s", (f"Inventário #{id_inv}",))
    antes = cur.fetchone()["n"]
checar("pedir na contagem ainda NÃO cria item na ordem de compra", antes == 0, antes)

print("\n2. a folha para contar no papel")
st, pdf = chamar("GET", f"/inventarios/{id_inv}/folha-papel.pdf", token=token, bruto=True)
checar("sai em PDF", st == 200 and pdf[:5] == b"%PDF-", (st, pdf[:40]))
import fitz  # noqa: E402
texto = "".join(p.get_text() for p in fitz.open(stream=pdf, filetype="pdf")) if st == 200 else ""
checar("com as colunas pedidas: mínimo, unidade, contagem, aberto e pedir",
       all(t in texto for t in ("Mín.", "Unid.", "Contagem", "Aberto", "Pedir p/ compra")), texto[:300])
# 🔑 (14/12/2026, dono) uma linha por produto, com local, setor e categoria NA linha; PDF ou planilha; contagem ou
# ajuste (unidade de estoque e de compra, e a linha do que falta no cadastro).
checar("uma tabela só, com Local, Setor e Categoria em colunas",
       all(t in texto for t in ("Local", "Setor", "Categoria")), texto[:300])
st, pdf_aj = chamar("GET", f"/inventarios/{id_inv}/folha?formato=pdf&tipo=ajuste", token=token, bruto=True)
texto_aj = "".join(p.get_text() for p in fitz.open(stream=pdf_aj, filetype="pdf")) if st == 200 else ""
checar("a folha de AJUSTE traz unidade de estoque, de compra e a linha do que falta no cadastro",
       st == 200 and all(t in texto_aj for t in ("Unid. estoque", "Unid. compra", "falta", "folha de AJUSTE")),
       texto_aj[:400])
st, planilha = chamar("GET", f"/inventarios/{id_inv}/folha?formato=csv&tipo=ajuste", token=token, bruto=True)
cab_csv = planilha.decode("utf-8-sig") if st == 200 else ""
checar("e em planilha (CSV), com as mesmas colunas",
       st == 200 and "Unid. estoque (correta)" in cab_csv and f"PEDIR COMPRADO {marca}" in cab_csv.upper(), cab_csv[:300])
checar("formato ou tipo desconhecido: 422",
       chamar("GET", f"/inventarios/{id_inv}/folha?formato=doc", token=token, bruto=True)[0] == 422
       and chamar("GET", f"/inventarios/{id_inv}/folha?tipo=x", token=token, bruto=True)[0] == 422)
checar("o produto, o local e a unidade de pedir (CX)",
       f"PEDIR COMPRADO {marca}" in texto.upper() and l1["nome"].upper() in texto.upper() and "CX" in texto,
       texto[:400])
checar("o produzido sai marcado, sem espaço de pedir", "produzido" in texto)
checar("⚠️ sem o saldo do sistema (serve à contagem cega)", "Sistema" not in texto and "Saldo" not in texto)
checar("quem não conta inventário não imprime (403)",
       chamar("GET", f"/inventarios/{id_inv}/folha-papel.pdf", token=cozinha, bruto=True)[0] == 403)

print("\n3. fechar: o pedido vira item da ordem de compra")
chamar("PUT", f"/inventarios/{id_inv}/contagem", {"itens": [{"id_produto": comprado, "qtd_contada": 4}]},
       token=token)
st, r = chamar("POST", f"/inventarios/{id_inv}/fechar", token=token)
checar("fecha, dizendo quantos pedidos foram para a ordem", st == 200 and r.get("pedidos_de_compra") == 1
       and r.get("pedidos_que_falharam") == [], (st, r))
if st == 200:
    abertas.remove(id_inv)
with get_cursor() as cur:
    cur.execute("""SELECT id, quantidade, um, status, criado_por, observacao FROM ordem_compra_itens
                    WHERE id_produto = %s AND observacao = %s""", (comprado, f"Inventário #{id_inv}"))
    item_ordem = dict(cur.fetchone() or {})
    cur.execute("SELECT id_ordem_item FROM inventario_itens WHERE id_inventario = %s AND id_produto = %s",
                (id_inv, comprado))
    ligado = cur.fetchone()["id_ordem_item"]
checar("na ordem: 3 CX, já 'A comprar' (quem fechou aprova), com a contagem na observação",
       item_ordem and float(item_ordem["quantidade"]) == 3 and item_ordem["um"] == "CX"
       and item_ordem["status"] == "A_COMPRAR", item_ordem)
checar("e a linha da contagem aponta para o item criado", ligado == item_ordem.get("id"), (ligado, item_ordem))

print("\n4. outra contagem: o pedido SOMA no que já está aberto, e o que falha não trava o fechamento")
quebrado = novo(f"Pedir que some {marca}", um_compra="CX", fator_compra=6)
chamar("POST", "/estoque/entradas", {"id_produto": quebrado, "quantidade": 2, "custo_unitario": 3, "id_local": l1["id"]},
       token=token)
st, inv2 = abrir(l1["id"], [comprado, quebrado])
id_inv2 = inv2["id"]
chamar("PUT", f"/inventarios/{id_inv2}/pedir", {"id_produto": comprado, "id_local": l1["id"], "quantidade": 2,
                                                "um": "CX"}, token=token)
chamar("PUT", f"/inventarios/{id_inv2}/pedir", {"id_produto": quebrado, "id_local": l1["id"], "quantidade": 1,
                                                "um": "CX"}, token=token)
with get_cursor() as cur:  # o produto sai do cadastro entre o pedido e o fechamento
    cur.execute("UPDATE produtos SET ativo = false WHERE id = %s", (quebrado,))
chamar("PUT", f"/inventarios/{id_inv2}/contagem", {"itens": [{"id_produto": comprado, "qtd_contada": 4}]}, token=token)
st, r = chamar("POST", f"/inventarios/{id_inv2}/fechar", token=token)
checar("fecha mesmo com um pedido que não entra, e diz qual",
       st == 200 and r.get("pedidos_de_compra") == 1 and len(r.get("pedidos_que_falharam") or []) == 1
       and f"PEDIR QUE SOME {marca}" in r["pedidos_que_falharam"][0].upper(), (st, r))
if st == 200:
    abertas.remove(id_inv2)
with get_cursor() as cur:
    cur.execute("SELECT quantidade FROM ordem_compra_itens WHERE id = %s", (item_ordem.get("id"),))
    somado = cur.fetchone()["quantidade"]
    cur.execute("SELECT pedir_falha FROM inventario_itens WHERE id_inventario = %s AND id_produto = %s",
                (id_inv2, quebrado))
    motivo = cur.fetchone()["pedir_falha"]
checar("os 2 CX somaram nos 3 que já estavam a comprar (5)", float(somado) == 5, somado)
checar("a linha guarda por que não foi", motivo and "inativo" in motivo, motivo)
st, inv2 = chamar("GET", f"/inventarios/{id_inv2}", token=token)
checar("depois de fechada, a contagem mostra o pedido e a falha", linha(inv2, quebrado).get("pedir_falha")
       and linha(inv2, comprado).get("id_ordem_item"), linha(inv2, quebrado))
st, r = chamar("PUT", f"/inventarios/{id_inv2}/pedir", {"id_produto": comprado, "id_local": l1["id"], "quantidade": 1},
               token=token)
checar("contagem fechada não aceita pedido novo (400)", st == 400, (st, r))
with get_cursor() as cur:
    cur.execute("UPDATE produtos SET ativo = true WHERE id = %s", (quebrado,))

print(f"\n{ok} passaram, {len(falhas)} falharam")
for x in falhas:
    print("  -", x)
sys.exit(1 if falhas else 0)
