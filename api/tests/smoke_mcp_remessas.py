"""A remessa com vários itens e as solicitações entre lojas pelo conector do Claude (09/12/2026, pedido do dono:
"acrescenta a remessa com vários itens e as solicitações no mcp").

As ferramentas rodam pelo mesmo `mcp_ferramentas.chamar` do conector, dentro do processo (sem rede), com o token
do admin — passam pelas mesmas rotas e travas da tela.

1. enviar_remessa: vários itens viram UMA remessa em trânsito; o estoque muda quando o destino recebe
2. solicitar_produtos: a filial pede à matriz; a chave é gerada e, repetida, não duplica
3. solicitacoes / solicitacao / opcoes_de_solicitacao: a matriz vê
4. atender_solicitacao: vira remessa; o que faltou vira a solicitação das pendências
5. cancelar_solicitacao: a das pendências é cancelada

    python tests/smoke_mcp_remessas.py     (API local na 9200 de pé, para o login)
"""
import asyncio
import atexit
import json
import os
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from main import app  # noqa: E402
from services import mcp_ferramentas as mcp  # noqa: E402

BASE = os.environ.get("BOTANE_API", "http://127.0.0.1:9200")
marca = str(int(time.time()))[-6:]
ok = 0
falhas: list[str] = []


def chamar(metodo, caminho, corpo=None, token=None, unidade=None):
    req = urllib.request.Request(BASE + caminho, method=metodo,
                                 data=json.dumps(corpo).encode() if corpo is not None else None)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    if unidade:
        req.add_header("X-Unidade", str(unidade))
    try:
        with urllib.request.urlopen(req) as r:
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
adm = r["access_token"]


def ferramenta(nome, **args):
    """`(deu_erro, dados)` pelo caminho do conector."""
    try:
        texto = asyncio.run(mcp.chamar(app, adm, nome, args))
    except mcp.ErroFerramenta as e:
        return True, str(e)
    return False, json.loads(texto)


criados: dict = {k: [] for k in ("produtos", "locais", "unidades")}


def _limpar():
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
        x = cur.fetchone()
        return float(x["quantidade"]) if x else 0.0


print("0. cenário: matriz com estoque, filial nova")
st, filial = chamar("POST", "/unidades", {"nome": f"Filial MCP {marca}", "apelido": f"M{marca}"}, token=adm)
F = filial["id"]
criados["unidades"].append(F)
st, lf = chamar("GET", "/locais", token=adm, unidade=F)
destino = lf[0]["id"]
st, l = chamar("POST", "/locais", {"nome": f"MCP ORIGEM {marca}", "tipo": "SECO"}, token=adm)
origem = l["id"]
criados["locais"].append(origem)
M = next(u["id"] for u in chamar("GET", "/unidades", token=adm)[1] if u.get("matriz"))
prod = {}
for nome in ("FARINHA", "ACUCAR", "OVOS"):
    st, p = chamar("POST", "/produtos", {"nome": f"MCP {nome} {marca}", "tipo": "INSUMO", "um_estoque": "KG",
                                         "status": "ATIVO"}, token=adm)
    prod[nome] = p["id"]
    criados["produtos"].append(p["id"])
    chamar("POST", "/estoque/entradas", {"id_produto": p["id"], "quantidade": 20, "custo_unitario": 2,
                                         "id_local": origem}, token=adm)
checar("cenário montado", all(prod.values()) and destino and saldo(prod["OVOS"], origem) == 20)

print("\n1. enviar_remessa: vários itens, uma remessa")
erro, rem = ferramenta("enviar_remessa", id_local_origem=origem, id_local_destino=destino, id_loja=M,
                       observacao=f"mcp {marca}",
                       itens=[{"id_produto": prod["FARINHA"], "quantidade": 3},
                              {"id_produto": prod["ACUCAR"], "quantidade": 2.5}])
checar("enviada sem erro", not erro, rem)
id_rem = (rem or {}).get("id") if isinstance(rem, dict) else None
erro, t = ferramenta("transferencia", id_transferencia=id_rem, id_loja=M)
checar("UMA remessa com os dois itens, em trânsito",
       not erro and len(t.get("itens", [])) == 2 and t.get("status") in ("EM_TRANSITO", "ENVIADA"), t)
checar("o saldo fica na origem até o destino receber", saldo(prod["FARINHA"], origem) == 20)
erro, r = ferramenta("receber_transferencia", id_transferencia=id_rem, id_loja=F)
checar("a filial recebe pelo conector", not erro, r)
checar("e aí sai da origem e entra no destino",
       saldo(prod["FARINHA"], origem) == 17 and saldo(prod["ACUCAR"], origem) == 17.5
       and saldo(prod["FARINHA"], destino) == 3, (saldo(prod["FARINHA"], origem), saldo(prod["FARINHA"], destino)))
erro, r = ferramenta("enviar_remessa", id_local_origem=origem, id_local_destino=destino, id_loja=M,
                     itens=[{"id_produto": prod["OVOS"], "quantidade": 1}])
erro, r = ferramenta("cancelar_transferencia", id_transferencia=r.get("id"), id_loja=M)
checar("cancelar uma remessa em trânsito, sem mexer no saldo", not erro and saldo(prod["OVOS"], origem) == 20, r)

print("\n2. solicitar_produtos: a filial pede")
erro, op = ferramenta("opcoes_de_solicitacao", id_loja=F)
checar("opções: a matriz primeiro e os locais da filial",
       not erro and op["fornecedoras"][0]["id"] == M and any(d["id"] == destino for d in op["destinos"]), op)
erro, sol = ferramenta("solicitar_produtos", id_loja=F, id_local_destino=destino,
                       itens=[{"id_produto": prod["FARINHA"], "quantidade": 4},
                              {"id_produto": prod["OVOS"], "quantidade": 6}])
checar("criada, aberta, para a matriz", not erro and sol.get("status") == "ABERTA"
       and sol.get("id_unidade_fornecedora") == M, sol)
chave = sol.get("chave") if isinstance(sol, dict) else None
checar("com a chave gerada pelo conector, devolvida", bool(chave), sol)
erro, de_novo = ferramenta("solicitar_produtos", id_loja=F, id_local_destino=destino, chave=chave,
                           itens=[{"id_produto": prod["FARINHA"], "quantidade": 4},
                                  {"id_produto": prod["OVOS"], "quantidade": 6}])
checar("repetir com a mesma chave não duplica", not erro and de_novo.get("id") == sol["id"]
       and de_novo.get("repetido"), de_novo)

print("\n3. a matriz vê")
erro, lista = ferramenta("solicitacoes", id_loja=M, status="ABERTA")
checar("na lista da matriz", not erro and any(s["id"] == sol["id"] for s in lista.get("itens", lista)), lista)
erro, uma = ferramenta("solicitacao", id_sol=sol["id"], id_loja=M)
checar("e o detalhe com os itens", not erro and len(uma.get("itens", [])) == 2, uma)

print("\n4. atender_solicitacao")
erro, r = ferramenta("atender_solicitacao", id_sol=sol["id"], id_loja=F,
                     itens=[{"id_produto": prod["FARINHA"], "id_local_origem": origem, "quantidade": 4}])
checar("quem pediu não atende (a recusa chega)", erro, r)
erro, at = ferramenta("atender_solicitacao", id_sol=sol["id"], id_loja=M,
                      itens=[{"id_produto": prod["FARINHA"], "id_local_origem": origem, "quantidade": 4},
                             {"id_produto": prod["OVOS"], "id_local_origem": origem, "quantidade": 2}])
checar("a matriz atende: nasce a remessa", not erro and at.get("id_transferencia"), at)
checar("e as pendências (4 ovos) viram outra solicitação", not erro and at.get("id_pendencias"), at)
erro, t = ferramenta("transferencia", id_transferencia=at.get("id_transferencia"), id_loja=M)
checar("a remessa leva os dois itens, cada um com a origem", not erro and len(t.get("itens", [])) == 2, t)

print("\n5. cancelar_solicitacao")
erro, c = ferramenta("cancelar_solicitacao", id_sol=at.get("id_pendencias"), id_loja=F)
checar("a das pendências é cancelada", not erro and c.get("status") == "CANCELADA", c)
if at.get("id_transferencia"):
    ferramenta("cancelar_transferencia", id_transferencia=at["id_transferencia"], id_loja=M)

print(f"\n{ok} passaram, {len(falhas)} falharam")
for f in falhas:
    print("  -", f)
sys.exit(1 if falhas else 0)
