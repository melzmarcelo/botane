"""Estoque ▸ Transferências: o histórico (GET /tarefas/transferencias), 03/12/2026.

O que este arquivo cobra:

1. a transferência em lote aparece em cima, com quem fez, o destino e cada produto (de onde saiu e quanto)
2. o mesmo produto saindo de dois locais vira duas linhas na mesma transferência
3. o filtro de datas corta (amanhã em diante: some)
4. desfeita, continua na lista, marcada
5. sem login, 401

    python tests/smoke_transferencias_historico.py      (API de pé na 9200)
"""

import json
import os
import sys
import urllib.error
import urllib.request
import uuid
from datetime import date, timedelta

sys.path.insert(0, ".")

BASE = os.environ.get("BOTANE_API", "http://127.0.0.1:9200")
MARCA = uuid.uuid4().hex[:6].upper()
ok = 0
falhas: list[str] = []


def chamar(metodo, caminho, corpo=None, token=None):
    req = urllib.request.Request(BASE + caminho, method=metodo)
    req.add_header("X-Unidade", "1")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    if corpo is not None:
        req.data = json.dumps(corpo, default=str).encode()
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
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

locais = [chamar("POST", "/locais", {"nome": f"HIST {n} {MARCA}", "tipo": "SECO"}, token)[1]["id"]
          for n in ("CAMARA", "SECO", "COZINHA")]
camara, seco, cozinha = locais
produtos = [chamar("POST", "/produtos", {"nome": f"HIST {n} {MARCA}", "tipo": "INSUMO", "um_estoque": "KG",
                                         "status": "ATIVO"}, token)[1]["id"] for n in ("FARINHA", "ACUCAR")]
farinha, acucar = produtos
for p, l, q in ((farinha, camara, 10), (acucar, camara, 4), (acucar, seco, 6)):
    chamar("POST", "/estoque/entradas", {"id_produto": p, "quantidade": q, "custo_unitario": 2, "id_local": l}, token)

try:
    print("1. a transferência em lote aparece em cima, com os produtos")
    st, envio = chamar("POST", "/tarefas/transferir", {
        "chave": str(uuid.uuid4()), "id_local_destino": cozinha, "observacao": f"obs {MARCA}",
        "itens": [{"id_produto": farinha, "id_local_origem": camara, "quantidade": 2.5},
                  {"id_produto": acucar, "id_local_origem": seco, "quantidade": 6},
                  {"id_produto": acucar, "id_local_origem": camara, "quantidade": 3}]}, token)
    checar("transferiu", st == 201, (st, envio))
    st, lista = chamar("GET", "/tarefas/transferencias?limite=5", token=token)
    t = lista[0] if st == 200 and lista else {}
    checar("a mais nova vem primeiro (é esta)", t.get("id") == envio.get("id_envio"), (st, t.get("id"), envio))
    checar("com quem fez, o destino e a observação",
           t.get("usuario") and t.get("destino") == f"HIST COZINHA {MARCA}" and t.get("observacao") == f"obs {MARCA}"
           and not t.get("outra_loja") and t.get("desfeito_em") is None, t)
    itens = sorted(((i["produto"], i["origem"], i["quantidade"]) for i in t.get("itens", [])))
    checar("2. três linhas: farinha da câmara; açúcar da câmara e do seco",
           itens == sorted([(f"HIST FARINHA {MARCA}", f"HIST CAMARA {MARCA}", 2.5),
                            (f"HIST ACUCAR {MARCA}", f"HIST SECO {MARCA}", 6.0),
                            (f"HIST ACUCAR {MARCA}", f"HIST CAMARA {MARCA}", 3.0)]), itens)
    checar("sem custo na resposta", "custo" not in json.dumps(t), t)

    print("\n3. o filtro de datas")
    amanha = date.today() + timedelta(days=1)
    st, futuro = chamar("GET", f"/tarefas/transferencias?de={amanha}", token=token)
    checar("de amanhã em diante: não aparece", st == 200 and all(x["id"] != t.get("id") or x.get("fonte") != "envio" for x in futuro), (st, futuro[:1]))
    st, hoje = chamar("GET", f"/tarefas/transferencias?de={date.today()}&ate={date.today()}", token=token)
    checar("de hoje: aparece", st == 200 and any(x["id"] == t.get("id") and x.get("fonte") == "envio" for x in hoje), st)

    print("\n4. desfeita continua na lista, marcada")
    st, d = chamar("POST", f"/tarefas/{envio.get('id_envio')}/desfazer", {}, token)
    checar("desfez", st == 201, (st, d))
    st, lista = chamar("GET", "/tarefas/transferencias?limite=5", token=token)
    t2 = next((x for x in lista if x["id"] == t.get("id") and x.get("fonte") == "envio"), {}) if st == 200 else {}
    checar("e aparece com a data em que foi desfeita", bool(t2.get("desfeito_em")) and len(t2.get("itens", [])) == 3, t2)

    print("\n5. permissão")
    st, _ = chamar("GET", "/tarefas/transferencias")
    checar("sem login: 401", st == 401, st)
finally:
    for p in produtos:
        chamar("DELETE", f"/produtos/{p}", token=token)
    from database import get_cursor  # noqa: E402
    with get_cursor() as cur:
        cur.execute("UPDATE locais_estoque SET ativo = false WHERE id = ANY(%s)", (locais,))

print(f"\n{ok} passaram, {len(falhas)} falharam")
for x in falhas:
    print("  -", x)
sys.exit(1 if falhas else 0)
