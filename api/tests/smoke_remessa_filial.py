"""Remessa para a filial SEM local, e cancelar transferência pela lista (migração 182, 03/12/2026).

🔑 Pedido do dono: "na transferência, selecionar se é interno (padrão) ou para alguma filial. Interno: seleciona
o local. Filial: não seleciona — o local fica a cargo da filial apontar no recebimento, pode selecionar ou
considerar o padrão do estoque do produto na filial." E "permitir cancelar a transferência/remessa".

O que este arquivo cobra:

1. para a filial, só a loja: a remessa nasce sem local de destino ("a definir na filial"), com o número
2. o detalhe sugere, por item, onde entrar: o local onde o produto já tem saldo na filial; senão o principal dela
3. a filial recebe escolhendo o local de UM item; o outro entra no sugerido — e os saldos estão lá
4. local de OUTRA loja no recebimento: 400
5. cancelar pela lista: a remessa em trânsito cancela; a interna estorna e devolve o saldo; duas vezes: 409
6. sem destino nenhum: 422

    python tests/smoke_remessa_filial.py      (API de pé na 9200)
"""

import json
import os
import sys
import urllib.error
import urllib.request
import uuid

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

from database import get_cursor  # noqa: E402


def saldo(id_produto, id_local):
    with get_cursor() as cur:
        cur.execute("SELECT quantidade FROM estoque_saldos WHERE id_produto = %s AND id_local = %s",
                    (id_produto, id_local))
        x = cur.fetchone()
        return float(x["quantidade"]) if x else 0.0


st, filial = chamar("POST", "/unidades", {"nome": f"Filial remessa {MARCA}", "apelido": f"R{MARCA}"}, token)
F = filial["id"]
criados_locais: list[int] = []
produtos: list[int] = []


def _limpar():
    """⚠️ Já registrado aqui: filial de teste ativa muda a barra e a ficha do produto na bateria (10b0)."""
    for p in produtos:
        chamar("DELETE", f"/produtos/{p}", token=token)
    with get_cursor() as cur:
        cur.execute("UPDATE locais_estoque SET ativo = false WHERE id = ANY(%s)", (criados_locais,))
        cur.execute("UPDATE unidades SET ativo = false WHERE id = %s", (F,))


import atexit  # noqa: E402

atexit.register(_limpar)
st, locais_f = chamar("GET", "/locais", token=token, unidade=F)
principal_f = next((l["id"] for l in locais_f if l.get("principal")), locais_f[0]["id"])
_, camara_f = chamar("POST", "/locais", {"nome": f"CAMARA FILIAL {MARCA}", "tipo": "SECO", "id_unidade": F},
                     token, unidade=F)
camara_f = camara_f["id"]
criados_locais.append(camara_f)
_, seco_m = chamar("POST", "/locais", {"nome": f"SECO REM {MARCA}", "tipo": "SECO"}, token)
_, coz_m = chamar("POST", "/locais", {"nome": f"COZINHA REM {MARCA}", "tipo": "SECO"}, token)
seco_m, coz_m = seco_m["id"], coz_m["id"]
criados_locais += [seco_m, coz_m]
produtos += [chamar("POST", "/produtos", {"nome": f"REM {n} {MARCA}", "tipo": "INSUMO", "um_estoque": "KG",
                                          "status": "ATIVO"}, token)[1]["id"] for n in ("LEITE", "SAL", "OVO")]
leite, sal, ovo = produtos
for p in produtos:
    chamar("POST", "/estoque/entradas", {"id_produto": p, "quantidade": 10, "custo_unitario": 3, "id_local": seco_m}, token)
# O leite já mora na câmara da filial: é lá que ele deve entrar quando ninguém escolher.
chamar("POST", "/estoque/entradas", {"id_produto": leite, "quantidade": 1, "custo_unitario": 3, "id_local": camara_f},
       token, unidade=F)

try:
    print("1. para a filial, só a loja")
    st, r = chamar("POST", "/tarefas/transferir", {"chave": str(uuid.uuid4()), "itens": [{"id_produto": sal, "id_local_origem": seco_m, "quantidade": 1}]}, token)
    checar("sem destino nenhum: 422", st == 422, (st, r))
    st, envio = chamar("POST", "/tarefas/transferir", {
        "chave": str(uuid.uuid4()), "id_unidade_destino": F,
        "itens": [{"id_produto": leite, "id_local_origem": seco_m, "quantidade": 2},
                  {"id_produto": sal, "id_local_origem": seco_m, "quantidade": 3}]}, token)
    checar("transfere para a filial sem escolher local", st == 201 and envio.get("remessas"), (st, envio))
    id_rem = (envio.get("remessas") or [None])[0]
    checar("e a mensagem diz o número da remessa", f"nº {id_rem}" in envio.get("message", ""), envio.get("message"))
    st, rem = chamar("GET", f"/transferencias/{id_rem}", token=token)
    checar("a remessa nasce sem local de destino, 'a definir na filial'",
           st == 200 and rem.get("id_local_destino") is None and rem.get("local_destino") == "a definir na filial", rem)

    print("\n1b. a folha da remessa em PDF, no padrão do sistema (04/12/2026)")
    req = urllib.request.Request(f"{BASE}/transferencias/{id_rem}/remessa.pdf")
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("X-Unidade", "1")
    with urllib.request.urlopen(req, timeout=60) as resp:
        tipo, bruto = resp.headers.get("Content-Type", ""), resp.read()
    import fitz  # noqa: E402
    texto = fitz.open(stream=bruto, filetype="pdf")[0].get_text()
    checar("o PDF sai com o número, as lojas, os itens e a coluna Conferido",
           "pdf" in tipo and f"Remessa nº {id_rem}" in texto and f"REM SAL {MARCA}" in texto.upper()
           and "Conferido" in texto and "Recebido por" in texto, texto[:300])

    print("\n2. a sugestão de onde entrar")
    sug = {i["id_produto"]: i.get("id_local_sugerido") for i in rem.get("itens", [])}
    checar("o leite: na câmara da filial (onde já tem saldo)", sug.get(leite) == camara_f, sug)
    checar("o sal: no local principal da filial", sug.get(sal) == principal_f, (sug, principal_f))

    print("\n3. a filial recebe escolhendo o local de um item")
    item_sal = next(i for i in rem["itens"] if i["id_produto"] == sal)
    st, r = chamar("POST", f"/transferencias/{id_rem}/receber",
                   {"itens": [{"id_item": item_sal["id"], "id_local_destino": seco_m}]}, token, unidade=F)
    checar("4. local de OUTRA loja no recebimento: 400", st == 400 and "loja" in str(r.get("detail")), (st, r))
    st, r = chamar("POST", f"/transferencias/{id_rem}/receber",
                   {"itens": [{"id_item": item_sal["id"], "id_local_destino": camara_f}]}, token, unidade=F)
    checar("recebe", st == 201, (st, r))
    checar("o sal entrou na câmara (a escolha)", saldo(sal, camara_f) == 3, saldo(sal, camara_f))
    checar("o leite entrou na câmara (a sugestão), somando ao que já tinha", saldo(leite, camara_f) == 3,
           saldo(leite, camara_f))
    st, rem = chamar("GET", f"/transferencias/{id_rem}", token=token)
    checar("e o detalhe diz onde cada item entrou",
           all(i.get("local_destino_item") == f"CAMARA FILIAL {MARCA}" for i in rem.get("itens", [])), rem.get("itens"))

    print("\n5. cancelar pela lista")
    st, envio2 = chamar("POST", "/tarefas/transferir", {
        "chave": str(uuid.uuid4()), "id_unidade_destino": F,
        "itens": [{"id_produto": ovo, "id_local_origem": seco_m, "quantidade": 1}]}, token)
    st, r = chamar("POST", f"/tarefas/transferencias/{envio2['id_envio']}/cancelar", {}, token)
    st2, rem2 = chamar("GET", f"/transferencias/{envio2['remessas'][0]}", token=token)
    checar("a remessa em trânsito cancela", st == 201 and rem2.get("status") == "CANCELADA", (st, r, rem2.get("status")))
    st, r = chamar("POST", f"/tarefas/transferencias/{envio2['id_envio']}/cancelar", {}, token)
    checar("cancelar duas vezes: 409", st == 409, (st, r))
    antes = saldo(ovo, seco_m)
    st, envio3 = chamar("POST", "/tarefas/transferir", {
        "chave": str(uuid.uuid4()), "id_local_destino": coz_m,
        "itens": [{"id_produto": ovo, "id_local_origem": seco_m, "quantidade": 4}]}, token)
    checar("a interna anda na hora", saldo(ovo, coz_m) == 4 and saldo(ovo, seco_m) == antes - 4)
    st, r = chamar("POST", f"/tarefas/transferencias/{envio3['id_envio']}/cancelar", {}, token)
    checar("cancelar a interna estorna: o ovo volta ao seco",
           st == 201 and saldo(ovo, seco_m) == antes and saldo(ovo, coz_m) == 0, (st, r))
    st, lista = chamar("GET", "/tarefas/transferencias?limite=10", token=token)
    t3 = next((x for x in lista if x["id"] == envio3["id_envio"] and x.get("fonte") == "envio"), {})
    checar("e continua na lista, marcada como cancelada", bool(t3.get("desfeito_em")), t3)
finally:
    pass  # a limpeza é do atexit (registrado logo depois de criar a filial)

print(f"\n{ok} passaram, {len(falhas)} falharam")
for x in falhas:
    print("  -", x)
sys.exit(1 if falhas else 0)
