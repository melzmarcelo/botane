"""Solicitação entre lojas: a filial pede, a matriz monta a remessa (migração 178, 03/12/2026).

O que este arquivo cobra:

1. a filial pede à matriz (que vem sozinha), num local dela; o toque duplo devolve a mesma
2. a matriz vê a solicitação com onde cada produto tem saldo NA MATRIZ
3. só a loja que fornece atende; atender gera UMA remessa, com a origem em cada item (o mesmo produto de dois locais)
4. o que não foi (ou foi a menos) vira a solicitação das pendências, aberta; o acrescentado não vira pendência
5. a mesma chave devolve o mesmo atendimento; atender de novo é recusado
6. a filial recebe e o saldo anda de cada local de origem
7. cancelar a aberta; quem só pede não atende

⚠️ Cria filial e desativa no `atexit`: duas lojas ativas mudam a barra superior (e a ficha do produto).

    python tests/smoke_solicitacoes.py      (API de pé na 9200)
"""

import atexit
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

sys.path.insert(0, ".")

BASE = os.environ.get("BOTANE_API", "http://127.0.0.1:9200")
SENHA = "solicita12345"
marca = str(int(time.time()))[-7:]
ok = 0
falhas: list[str] = []


def chamar(metodo, caminho, corpo=None, token=None, unidade=1):
    req = urllib.request.Request(BASE + urllib.parse.quote(caminho, safe="/?=&%"), method=metodo)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    if unidade:
        req.add_header("X-Unidade", str(unidade))
    dados = json.dumps(corpo, default=str).encode() if corpo is not None else None
    try:
        with urllib.request.urlopen(req, dados, timeout=90) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        bruto = e.read()
        try:
            return e.code, json.loads(bruto or b"null")
        except json.JSONDecodeError:
            return e.code, {"detail": bruto.decode(errors="replace")}


def checar(nome, condicao, extra=""):
    global ok
    if condicao:
        ok += 1
        print(f"  ok   {nome}")
    else:
        falhas.append(nome)
        print(f"  FALHA {nome} {extra}")


def nova() -> str:
    return str(uuid.uuid4())


st, r = chamar("POST", "/auth/login", {"email": "admin@botane.com.br", "senha": "botane123"})
if st != 200:
    print("API não respondeu ao login:", st, r)
    sys.exit(1)
adm = r["access_token"]
criados: dict = {k: [] for k in ("usuarios", "papeis", "produtos", "locais", "unidades")}


def _limpar():
    for i in criados["usuarios"]:
        chamar("PUT", f"/usuarios/{i}", {"papeis": []}, token=adm)
        chamar("DELETE", f"/usuarios/{i}", token=adm)
    for i in criados["papeis"]:
        chamar("DELETE", f"/papeis/{i}", token=adm)
    for i in criados["produtos"]:
        chamar("DELETE", f"/produtos/{i}", token=adm)
    from database import get_cursor
    with get_cursor() as cur:
        cur.execute("UPDATE locais_estoque SET ativo = false WHERE id = ANY(%s)", (criados["locais"],))
    for i in criados["unidades"]:
        chamar("PUT", f"/unidades/{i}", {"ativo": False}, token=adm)


atexit.register(_limpar)


def saldo(p, l) -> float:
    from database import get_cursor
    with get_cursor() as cur:
        cur.execute("SELECT quantidade FROM estoque_saldos WHERE id_produto = %s AND id_local = %s", (p, l))
        r = cur.fetchone()
        return float(r["quantidade"]) if r else 0.0


print("0. cenário: matriz com estoque, filial nova")
st, filial = chamar("POST", "/unidades", {"nome": f"Filial solicita {marca}", "apelido": f"S{marca}"}, token=adm)
F = filial["id"]
criados["unidades"].append(F)
st, lf = chamar("GET", "/locais", token=adm, unidade=F)
destino = lf[0]["id"]
local = {}
for nome in ("CAMARA", "SECO"):
    st, l = chamar("POST", "/locais", {"nome": f"SOL {nome} {marca}", "tipo": "SECO"}, token=adm)
    local[nome] = l["id"]
    criados["locais"].append(l["id"])
prod = {}
for nome in ("FARINHA", "ACUCAR", "OVOS", "LEITE", "SAL"):
    st, p = chamar("POST", "/produtos", {"nome": f"SOL {nome} {marca}", "tipo": "INSUMO", "um_estoque": "KG",
                                         "status": "ATIVO"}, token=adm)
    prod[nome] = p["id"]
    criados["produtos"].append(p["id"])
for p, l, q in (("FARINHA", "CAMARA", 10), ("ACUCAR", "CAMARA", 4), ("ACUCAR", "SECO", 6), ("OVOS", "SECO", 30),
                ("SAL", "SECO", 5)):
    chamar("POST", "/estoque/entradas", {"id_produto": prod[p], "quantidade": q, "custo_unitario": 2,
                                         "id_local": local[l]}, token=adm)
checar("cenário montado", all(prod.values()) and destino, (prod, destino))

print("\n1. a filial pede")
st, op = chamar("GET", "/solicitacoes/opcoes", token=adm, unidade=F)
checar("as opções: a matriz primeiro, e os locais da filial",
       st == 200 and op["fornecedoras"][0]["matriz"] and any(d["id"] == destino for d in op["destinos"])
       and all(f["id"] != F for f in op["fornecedoras"]), (st, op))
chave = nova()
corpo = {"chave": chave, "id_local_destino": destino, "observacao": f"pedido {marca}",
         "itens": [{"id_produto": prod["FARINHA"], "quantidade": 5}, {"id_produto": prod["ACUCAR"], "quantidade": 8},
                   {"id_produto": prod["OVOS"], "quantidade": 12}, {"id_produto": prod["LEITE"], "quantidade": 3}]}
st, sol = chamar("POST", "/solicitacoes", corpo, token=adm, unidade=F)
checar("criada, aberta, para a matriz (sem dizer qual)",
       st == 201 and sol["status"] == "ABERTA" and sol["id_unidade_fornecedora"] != F
       and sol["id_unidade_solicitante"] == F and len(sol["itens"]) == 4, (st, sol))
st, de_novo = chamar("POST", "/solicitacoes", corpo, token=adm, unidade=F)
checar("a mesma chave devolve a mesma", st == 201 and de_novo["id"] == sol["id"] and de_novo["repetido"], de_novo)
st, r = chamar("POST", "/solicitacoes", {**corpo, "chave": nova(), "itens": corpo["itens"] + corpo["itens"][:1]},
               token=adm, unidade=F)
checar("produto repetido: recusa", st == 400, (st, r))
st, r = chamar("POST", "/solicitacoes", {**corpo, "chave": nova(), "id_local_destino": local["SECO"]},
               token=adm, unidade=F)
checar("o local que recebe precisa ser da filial", st == 400, (st, r))

print("\n2. a matriz vê")
M = sol["id_unidade_fornecedora"]
st, lista = chamar("GET", "/solicitacoes?status=ABERTA", token=adm, unidade=M)
checar("na lista da matriz", st == 200 and any(x["id"] == sol["id"] for x in lista), st)
st, lista_f = chamar("GET", "/solicitacoes", token=adm, unidade=F)
checar("e na da filial", st == 200 and any(x["id"] == sol["id"] for x in lista_f), st)
st, det = chamar("GET", f"/solicitacoes/{sol['id']}", token=adm, unidade=M)
acucar = next((i for i in det.get("itens", []) if i["id_produto"] == prod["ACUCAR"]), {})
leite = next((i for i in det.get("itens", []) if i["id_produto"] == prod["LEITE"]), {})
checar("cada item com onde tem saldo na matriz (açúcar: câmara e seco; leite: nada)",
       {o["id_local"] for o in acucar.get("onde_tem", [])} >= {local["CAMARA"], local["SECO"]}
       and leite.get("onde_tem") == [], (acucar, leite))

print("\n3. atender")
atend = {"chave": nova(), "itens": [
    {"id_produto": prod["FARINHA"], "id_local_origem": local["CAMARA"], "quantidade": 5},
    {"id_produto": prod["ACUCAR"], "id_local_origem": local["CAMARA"], "quantidade": 4},
    {"id_produto": prod["ACUCAR"], "id_local_origem": local["SECO"], "quantidade": 3},
    # O sal não foi pedido: a matriz acrescentou.
    {"id_produto": prod["SAL"], "id_local_origem": local["SECO"], "quantidade": 2}]}
st, r = chamar("POST", f"/solicitacoes/{sol['id']}/atender", atend, token=adm, unidade=F)
checar("a filial não atende o próprio pedido (403)", st == 403, (st, r))
st, at = chamar("POST", f"/solicitacoes/{sol['id']}/atender", atend, token=adm, unidade=M)
checar("a matriz atende: uma remessa", st == 201 and at.get("id_transferencia"), (st, at))
st, rem = chamar("GET", f"/transferencias/{at.get('id_transferencia')}", token=adm, unidade=M)
origens = sorted((i["id_produto"], i["id_local_origem"], float(i["qtd_enviada"])) for i in rem.get("itens", []))
checar("com os quatro itens, cada um com a sua origem (açúcar de dois locais)",
       origens == sorted([(prod["FARINHA"], local["CAMARA"], 5.0), (prod["ACUCAR"], local["CAMARA"], 4.0),
                          (prod["ACUCAR"], local["SECO"], 3.0), (prod["SAL"], local["SECO"], 2.0)])
       and rem.get("status") == "EM_TRANSITO" and rem.get("id_solicitacao") == sol["id"]
       and rem.get("id_local_destino") == destino, (origens, rem.get("status")))
checar("e o estoque da matriz ainda não andou (anda no recebimento)",
       saldo(prod["ACUCAR"], local["CAMARA"]) == 4.0 and saldo(prod["ACUCAR"], local["SECO"]) == 6.0)

print("\n4. as pendências")
st, det = chamar("GET", f"/solicitacoes/{sol['id']}", token=adm, unidade=M)
atendido = {i["id_produto"]: i["qtd_atendida"] for i in det["itens"]}
checar("a solicitação fica atendida, com quanto foi de cada",
       det["status"] == "ATENDIDA" and det["id_transferencia"] == at["id_transferencia"]
       and atendido == {prod["FARINHA"]: 5.0, prod["ACUCAR"]: 7.0, prod["OVOS"]: 0.0, prod["LEITE"]: 0.0}, det)
checar("e aponta para a das pendências", det.get("id_pendencias") == at.get("id_pendencias") and at["pendentes"] == 3,
       (det.get("id_pendencias"), at))
st, pend = chamar("GET", f"/solicitacoes/{at.get('id_pendencias')}", token=adm, unidade=F)
faltam = {i["id_produto"]: i["quantidade"] for i in pend.get("itens", [])}
checar("as pendências: aberta, mesma loja e local, açúcar 1, ovos 12, leite 3 (o sal acrescentado não entra)",
       pend.get("status") == "ABERTA" and pend.get("id_solicitacao_origem") == sol["id"]
       and pend.get("id_local_destino") == destino and pend.get("id_unidade_solicitante") == F
       and faltam == {prod["ACUCAR"]: 1.0, prod["OVOS"]: 12.0, prod["LEITE"]: 3.0}, (pend.get("status"), faltam))

print("\n5. repetir")
st, r = chamar("POST", f"/solicitacoes/{sol['id']}/atender", atend, token=adm, unidade=M)
checar("a mesma chave devolve o mesmo atendimento",
       st == 201 and r["repetido"] and r["id_transferencia"] == at["id_transferencia"], (st, r))
st, r = chamar("POST", f"/solicitacoes/{sol['id']}/atender", {**atend, "chave": nova()}, token=adm, unidade=M)
checar("atender de novo, com outra chave: recusa", st == 409, (st, r))

print("\n6. a filial recebe")
st, r = chamar("POST", f"/transferencias/{at['id_transferencia']}/receber", {"itens": []}, token=adm, unidade=F)
checar("recebida", st == 201, (st, r))
checar("o saldo anda: filial com 5 de farinha, 7 de açúcar e 2 de sal",
       saldo(prod["FARINHA"], destino) == 5.0 and saldo(prod["ACUCAR"], destino) == 7.0
       and saldo(prod["SAL"], destino) == 2.0,
       [saldo(prod["FARINHA"], destino), saldo(prod["ACUCAR"], destino), saldo(prod["SAL"], destino)])
checar("e saiu de cada local de origem (açúcar: câmara 0, seco 3)",
       saldo(prod["ACUCAR"], local["CAMARA"]) == 0.0 and saldo(prod["ACUCAR"], local["SECO"]) == 3.0
       and saldo(prod["FARINHA"], local["CAMARA"]) == 5.0)

print("\n7. cancelar e permissão")
st, r = chamar("POST", f"/solicitacoes/{at['id_pendencias']}/cancelar", {}, token=adm, unidade=M)
checar("a matriz recusa as pendências (cancela)", st == 201 and r["status"] == "CANCELADA", (st, r))
st, r = chamar("POST", f"/solicitacoes/{at['id_pendencias']}/cancelar", {}, token=adm, unidade=M)
checar("cancelar de novo: recusa", st == 409, (st, r))
st, p = chamar("POST", "/papeis", {"nome": f"SOLICITA {marca}", "permissoes": ["estoque.solicitar"]}, token=adm)
criados["papeis"].append(p["id"])
email = f"solicita.{marca}@exemplo.com.br"
st, u = chamar("POST", "/usuarios", {"nome": "Solicita", "email": email, "senha": SENHA,
                                     "papeis": [{"id_papel": p["id"]}]}, token=adm)
criados["usuarios"].append(u["id"])
st, r = chamar("POST", "/auth/login", {"email": email, "senha": SENHA})
so_pede = r["access_token"]
st, s2 = chamar("POST", "/solicitacoes", {**corpo, "chave": nova()}, token=adm, unidade=F)
st, r = chamar("POST", f"/solicitacoes/{s2['id']}/atender", {**atend, "chave": nova()}, token=so_pede, unidade=M)
checar("quem só pede não atende (403)", st == 403, (st, r))
chamar("POST", f"/solicitacoes/{s2['id']}/cancelar", {}, token=adm, unidade=F)
st, _ = chamar("GET", "/solicitacoes")
checar("sem login: 401", st == 401, st)

# 🔑 10/12/2026, pedido do dono: o programador exclui transferência, remessa e solicitação de teste. O que foi
# lançado é ESTORNADO (o razão continua append-only) e só o registro some.
print("\n8. excluir (só o programador)")
st, p2 = chamar("POST", "/papeis", {"nome": f"TRANSFERE {marca}",
                                    "permissoes": ["estoque.solicitar", "estoque.transferencias"]}, token=adm)
criados["papeis"].append(p2["id"])
email2 = f"transfere.{marca}@exemplo.com.br"
st, u2 = chamar("POST", "/usuarios", {"nome": "Transfere", "email": email2, "senha": SENHA,
                                      "papeis": [{"id_papel": p2["id"]}]}, token=adm)
criados["usuarios"].append(u2["id"])
st, r = chamar("POST", "/auth/login", {"email": email2, "senha": SENHA})
tecnico = r["access_token"]
id_rem = at["id_transferencia"]
st, r = chamar("DELETE", f"/transferencias/{id_rem}", token=tecnico, unidade=M)
checar("quem transfere mas não é programador não exclui a remessa (403)",
       st == 403 and "programador" in str(r.get("detail")), (st, r))
st, r = chamar("DELETE", f"/solicitacoes/{sol['id']}", token=tecnico, unidade=M)
checar("nem a solicitação (403)", st == 403, (st, r))

st, r = chamar("POST", "/tarefas/transferir", {"chave": nova(), "id_local_destino": local["SECO"], "observacao": None,
               "itens": [{"id_produto": prod["FARINHA"], "id_local_origem": local["CAMARA"], "quantidade": 1}]},
               token=adm, unidade=M)
checar("uma transferência interna para excluir", st in (200, 201) and saldo(prod["FARINHA"], local["SECO"]) == 1.0,
       (st, r))
st, hist = chamar("GET", "/tarefas/transferencias?limite=50", token=adm, unidade=M)
envio = next((e for e in hist or [] if not e.get("outra_loja") and not e.get("desfeito_em")
              and any(i.get("id_produto") == prod["FARINHA"] for i in e.get("itens", []))), None)
checar("ela aparece na lista de transferências", envio is not None, hist[:2] if hist else hist)
if envio:
    st, r = chamar("DELETE", f"/tarefas/transferencias/{envio['id']}", token=tecnico, unidade=M)
    checar("não programador não exclui a transferência (403)", st == 403, (st, r))
    st, r = chamar("DELETE", f"/tarefas/transferencias/{envio['id']}", token=adm, unidade=M)
    checar("o programador exclui: as duas pontas estornadas", st == 200 and r.get("estornados") == 2, (st, r))
    checar("e a farinha volta à câmara",
           saldo(prod["FARINHA"], local["CAMARA"]) == 5.0 and saldo(prod["FARINHA"], local["SECO"]) == 0.0)
    st, hist = chamar("GET", "/tarefas/transferencias?limite=50", token=adm, unidade=M)
    checar("e some da lista", not any(e["id"] == envio["id"] for e in hist or []))

st, r = chamar("DELETE", f"/transferencias/{id_rem}", token=adm, unidade=M)
checar("o programador exclui a remessa recebida: 8 movimentos estornados (4 itens, saída e entrada)",
       st == 200 and r.get("estornados") == 8 and r.get("solicitacoes_reabertas") == 1, (st, r))
checar("a filial fica sem o que tinha chegado",
       saldo(prod["FARINHA"], destino) == 0.0 and saldo(prod["ACUCAR"], destino) == 0.0
       and saldo(prod["SAL"], destino) == 0.0)
checar("e a matriz recupera de cada local (farinha 10, açúcar: câmara 4, seco 6; sal 5)",
       saldo(prod["ACUCAR"], local["CAMARA"]) == 4.0 and saldo(prod["ACUCAR"], local["SECO"]) == 6.0
       and saldo(prod["SAL"], local["SECO"]) == 5.0 and saldo(prod["FARINHA"], local["CAMARA"]) == 10.0,
       [saldo(prod["ACUCAR"], local["CAMARA"]), saldo(prod["ACUCAR"], local["SECO"]),
        saldo(prod["SAL"], local["SECO"]), saldo(prod["FARINHA"], local["CAMARA"])])
st, _ = chamar("GET", f"/transferencias/{id_rem}", token=adm, unidade=M)
checar("a remessa não existe mais", st == 404, st)
from database import get_cursor  # noqa: E402
with get_cursor() as cur:
    cur.execute("SELECT count(*) AS n FROM estoque_movimentos WHERE observacao = %s", (f"Remessa {id_rem} excluída",))
    checar("o razão guarda os estornos, com o motivo", cur.fetchone()["n"] == 8)
st, det = chamar("GET", f"/solicitacoes/{sol['id']}", token=adm, unidade=M)
checar("a solicitação dela volta a aberta, sem remessa",
       det.get("status") == "ABERTA" and det.get("id_transferencia") is None, det.get("status"))
st, r = chamar("DELETE", f"/solicitacoes/{sol['id']}", token=adm, unidade=M)
checar("o programador exclui a solicitação", st == 200, (st, r))
st, _ = chamar("GET", f"/solicitacoes/{sol['id']}", token=adm, unidade=M)
checar("ela não existe mais", st == 404, st)
st, pend = chamar("GET", f"/solicitacoes/{at['id_pendencias']}", token=adm, unidade=M)
checar("e a das pendências fica, sem apontar para ela",
       st == 200 and pend.get("id_solicitacao_origem") is None, (st, pend.get("id_solicitacao_origem")))
st, r = chamar("DELETE", f"/solicitacoes/{sol['id']}", token=adm, unidade=M)
checar("excluir de novo: 404", st == 404, st)

print(f"\n{ok} passaram, {len(falhas)} falharam")
for x in falhas:
    print("  -", x)
sys.exit(1 if falhas else 0)
