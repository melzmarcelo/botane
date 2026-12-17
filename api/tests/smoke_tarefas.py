"""Tarefas da equipe (migração 172): poucos toques, sem duplicar, e dá para desfazer.

1. a tela simples é do papel, e só vale quando TODOS os papéis da pessoa a pedem
2. os papéis prontos nascem com a chave da tarefa e nada mais
3. produzir: as opções (sem custo, sem o feito na hora), a agenda, o envio
4. **a mesma chave duas vezes não lança duas vezes** (nem ao mesmo tempo), e a mesma chave com
   outro conteúdo é recusada; envio recusado libera a chave
5. desfazer produção: volta tudo e a agenda; nem duas vezes, nem de outra pessoa, nem depois do
   prazo, nem com etiqueta impressa, nem com o produzido já usado
6. transferir vários: tudo ou nada; de locais diferentes; a origem negativa avisa
7. desfazer transferência: volta, e recusa se parte já saiu do destino
8. para outra loja vira remessa (uma por origem); desfazer cancela; recebida não se desfaz
9. pedir vários num envio; somar só quando a pessoa pede, e nunca no pedido dos outros
10. contar: resposta enxuta, conflito com outra pessoa, zero não é vazio, "Terminei" avisa quem
    fecha e não fecha
11. cada rota exige a chave da tarefa dela, e nada devolve custo

    python tests/smoke_tarefas.py       (API de pé na 9200)

⚠️ Cria filial e desativa no `atexit`: duas lojas ativas mudam a barra superior.
"""

import atexit
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

sys.path.insert(0, "tests")
sys.path.insert(0, os.getcwd())
from comum import garantir_local  # noqa: E402

BASE = os.environ.get("BOTANE_API", "http://127.0.0.1:9200")
ADMIN = ("admin@botane.com.br", "botane123")
SENHA = "tarefa12345"
marca = str(int(time.time()))[-7:]
ok = 0
falhas: list[str] = []


def chamar(metodo, caminho, corpo=None, token=None, unidade=None):
    req = urllib.request.Request(
        BASE + urllib.parse.quote(caminho, safe="/?=&%"), method=metodo)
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


def custos_em(dados) -> list:
    if isinstance(dados, list):
        return [c for d in dados for c in custos_em(d)]
    if isinstance(dados, dict):
        daqui = [(k, v) for k, v in dados.items()
                 if k.startswith("custo") and k != "custo_provisorio" and v is not None]
        return daqui + [c for v in dados.values() for c in custos_em(v)]
    return []


def nova() -> str:
    return str(uuid.uuid4())


st, r = chamar("POST", "/auth/login", {"email": ADMIN[0], "senha": ADMIN[1]})
if st != 200:
    print("API não respondeu ao login:", st, r)
    sys.exit(1)
adm = r["access_token"]
criados: dict = {k: [] for k in ("usuarios", "papeis", "produtos", "locais", "inventarios",
                                 "agenda", "unidades")}


def _limpar():
    for i in criados["inventarios"]:
        chamar("DELETE", f"/inventarios/{i}", token=adm)
    for i in criados["agenda"]:
        chamar("DELETE", f"/producao-agenda/{i}", token=adm)
    for i in criados["usuarios"]:
        # ⚠️ Excluir usuário é lógico e prende o papel (409): solta antes.
        chamar("PUT", f"/usuarios/{i}", {"papeis": []}, token=adm)
        chamar("DELETE", f"/usuarios/{i}", token=adm)
    for i in criados["papeis"]:
        chamar("DELETE", f"/papeis/{i}", token=adm)
    for i in criados["produtos"]:
        chamar("DELETE", f"/produtos/{i}", token=adm)
    for i in criados["locais"]:
        chamar("DELETE", f"/locais/{i}", token=adm)
    for i in criados["unidades"]:
        chamar("PUT", f"/unidades/{i}", {"ativo": False}, token=adm)


atexit.register(_limpar)


def papel(nome, chaves, simples=True) -> int:
    st, p = chamar("POST", "/papeis", {"nome": f"TAREFA {nome} {marca}", "permissoes": chaves,
                                       "tela_simples": simples}, token=adm)
    criados["papeis"].append(p["id"])
    return p["id"]


def pessoa(nome, *ids_papel) -> tuple[str, int]:
    email = f"tarefa.{nome}.{marca}@exemplo.com.br"
    st, u = chamar("POST", "/usuarios", {"nome": f"Tarefa {nome}", "email": email, "senha": SENHA,
                                         "papeis": [{"id_papel": i} for i in ids_papel]}, token=adm)
    criados["usuarios"].append(u["id"])
    st, r = chamar("POST", "/auth/login", {"email": email, "senha": SENHA})
    return r["access_token"], u["id"]


print("0. cenário")
principal = garantir_local(chamar, adm)
local = {}
for nome in ("A", "B", "C"):
    st, l = chamar("POST", "/locais", {"nome": f"TAR {nome} {marca}", "tipo": "SECO"}, token=adm)
    local[nome] = l["id"]
    criados["locais"].append(l["id"])


def produto(nome, **campos):
    corpo = {"nome": f"{nome} {marca}", "tipo": "INSUMO", "um_estoque": "KG", "status": "ATIVO"}
    st, p = chamar("POST", "/produtos", corpo | campos, token=adm)
    criados["produtos"].append(p["id"])
    return p["id"]


def entrada(id_produto, id_local, qtd):
    return chamar("POST", "/estoque/entradas", {"id_produto": id_produto, "quantidade": qtd,
                  "custo_unitario": 4, "id_local": id_local}, token=adm)[0]


def saldo(id_produto, id_local) -> float:
    st, l = chamar("GET", f"/produtos/{id_produto}/locais", token=adm)
    return sum(float(x["quantidade"]) for x in l if x["id_local"] == id_local)


def movimentos(id_produto) -> int:
    return len(chamar("GET", f"/estoque/movimentos?id_produto={id_produto}&limite=500",
                      token=adm)[1])


farinha, acucar = produto("TAR FARINHA"), produto("TAR ACUCAR")
entrada(farinha, local["A"], 100)
entrada(acucar, local["B"], 50)


def preparo(nome, **campos):
    p = produto(nome, tipo="PRODUZIDO", um_estoque="UN", producao_propria=True,
                id_local_padrao=local["C"], **campos)
    chamar("PUT", f"/produtos/{farinha}", {"id_local_padrao": local["A"]}, token=adm)
    st, f = chamar("POST", "/fichas", {"id_produto": p, "rendimento_qtd": 10,
                   "rendimento_um": "UN", "porcoes": 10,
                   "itens": [{"id_insumo": farinha, "qtd_bruta": 1, "um": "KG"}]}, token=adm)
    return p, chamar("POST", f"/fichas/{f['id']}/homologar", {}, token=adm)[0]


bolo, st1 = preparo("TAR BOLO")
cafe, st2 = preparo("TAR CAFE", modo_producao="NA_HORA")
checar("as fichas estão homologadas", st1 == 200 and st2 == 200, (st1, st2))

print("\n1. a tela simples é do papel")
p_produzir = papel("PRODUZIR", ["producao.registrar"])
p_transferir = papel("TRANSFERIR", ["estoque.transferencias", "estoque.transferencia_receber"])
p_pedir = papel("PEDIR", ["compras.ordem_solicitar"])
p_contar = papel("CONTAR", ["estoque.inventario"])
p_comum = papel("COMUM", ["estoque.saldos"], simples=False)
cozinha, id_cozinha = pessoa("cozinha", p_produzir)
outra, _ = pessoa("outra", p_produzir)
leva, id_leva = pessoa("leva", p_transferir, p_pedir)
mista, id_mista = pessoa("mista", p_produzir, p_comum)
simples = lambda t: chamar("GET", "/auth/me", token=t)[1]["tela_simples"]  # noqa: E731
checar("um papel simples liga a tela", simples(cozinha) is True)
checar("dois papéis simples também", simples(leva) is True)
checar("um papel comum junto traz a tela completa", simples(mista) is False)
checar("o administrador fica na completa", simples(adm) is False)
sem_papel, _ = pessoa("sempapel")
checar("sem papel nenhum, a completa", simples(sem_papel) is False)
chamar("PUT", f"/papeis/{p_comum}", {"tela_simples": True}, token=adm)
checar("marcar o outro papel liga", simples(mista) is True)
chamar("PUT", f"/papeis/{p_comum}", {"permissoes": ["estoque.saldos"]}, token=adm)
checar("salvar sem mandar a marca não a desliga", simples(mista) is True)

print("\n2. os papéis prontos")
st, papeis = chamar("GET", "/papeis", token=adm)
prontos = {p["nome"]: p for p in papeis if p["nome"].startswith("Equipe: ")}
esperado = {
    "Equipe: Produção": {"producao.registrar", "etiquetas.imprimir"},
    "Equipe: Movimentação": {"estoque.transferencias", "estoque.transferencia_receber"},
    "Equipe: Pedido de compra": {"compras.ordem_solicitar"},
    "Equipe: Contagem": {"estoque.inventario"},
}
for nome, chaves in esperado.items():
    p = prontos.get(nome)
    # ⚠️ A casa pode editar estes papéis: na base de desenvolvimento, só se cobra que existam.
    checar(f"{nome}: existe, não é de fábrica e nasce na tela simples",
           bool(p) and not p["sistema"] and p["tela_simples"] and chaves <= set(p["permissoes"]), p)

print("\n3. produzir")
st, ag = chamar("POST", "/producao-agenda", {"id_produto": bolo, "quantidade": 30,
                "data_prevista": time.strftime("%Y-%m-%d")}, token=adm)
criados["agenda"].append(ag["id"])
st, op = chamar("GET", "/tarefas/produzir", token=cozinha)
ids = [x["id_produto"] for x in op["receitas"]]
checar("a receita está na lista, uma vez só", st == 200 and ids.count(bolo) == 1, st)
checar("o feito na hora não está", cafe not in ids)
checar("a agenda de hoje também", ag["id"] in [x["id"] for x in op["agenda"]], op["agenda"])
checar("sem custo", not custos_em(op), custos_em(op)[:2])
antes_f = saldo(farinha, local["A"])
chave = nova()
corpo = {"chave": chave, "id_produto": bolo, "quantidade": "2", "medida": "RECEITAS"}
st, feito = chamar("POST", "/tarefas/produzir", corpo, token=cozinha)
checar("2 receitas = 20 UN, e diz onde entrou",
       st == 201 and feito["quantidade"] == 20 and "TAR C" in feito["message"]
       and not feito["repetido"] and not custos_em(feito), (st, feito))
checar("baixou 2 KG e entrou 20 UN",
       saldo(farinha, local["A"]) == antes_f - 2 and saldo(bolo, local["C"]) == 20,
       (saldo(farinha, local["A"]), saldo(bolo, local["C"])))

print("\n4. não lança em dobro")
n = movimentos(bolo)
st, de_novo = chamar("POST", "/tarefas/produzir", corpo, token=cozinha)
checar("a mesma chave devolve o resultado e não lança",
       st == 201 and de_novo["repetido"] and de_novo["id_producao"] == feito["id_producao"]
       and movimentos(bolo) == n and saldo(bolo, local["C"]) == 20, (st, de_novo))
st, r = chamar("POST", "/tarefas/produzir", corpo | {"quantidade": "5"}, token=cozinha)
checar("a mesma chave com outro conteúdo é recusada, dizendo o que foi gravado",
       st == 409 and "Produzi 20 UN" in r["detail"] and movimentos(bolo) == n, (st, r))
st, r = chamar("POST", "/tarefas/transferir", {"chave": chave, "id_local_destino": local["A"],
               "itens": [{"id_produto": farinha, "id_local_origem": local["B"],
                          "quantidade": 1}]}, token=leva)
checar("a chave é por pessoa: a de uma não trava a outra", st == 201, (st, r))
chamar("POST", f"/tarefas/{r.get('id_envio')}/desfazer", {}, token=leva)
junto = {"chave": nova(), "id_produto": bolo, "quantidade": "1", "medida": "RECEITAS"}
respostas: list = []
fios = [threading.Thread(target=lambda: respostas.append(
    chamar("POST", "/tarefas/produzir", junto, token=cozinha))) for _ in range(5)]
[f.start() for f in fios]
[f.join() for f in fios]
checar("cinco envios AO MESMO TEMPO lançam uma vez",
       [s for s, _ in respostas] == [201] * 5
       and len({x["id_producao"] for _, x in respostas}) == 1
       and sum(not x["repetido"] for _, x in respostas) == 1
       and saldo(bolo, local["C"]) == 30, (respostas, saldo(bolo, local["C"])))
livre = nova()
ruim = {"chave": livre, "id_produto": farinha, "quantidade": "1"}
st, _ = chamar("POST", "/tarefas/produzir", ruim, token=cozinha)
st2, r = chamar("POST", "/tarefas/produzir", {"chave": livre, "id_produto": bolo,
                "quantidade": "1"}, token=cozinha)
checar("envio recusado não prende a chave", st >= 400 and st2 == 201, (st, st2, r))
chamar("POST", f"/tarefas/{r['id_envio']}/desfazer", {}, token=cozinha)

print("\n5. desfazer a produção")
st, tela = chamar("GET", "/tarefas", token=cozinha)
meu = next(f for f in tela["feitos"] if f["id"] == feito["id_envio"])
checar("aparece em “O que eu fiz hoje”, com o botão", meu["pode_desfazer"], meu)
st, r = chamar("POST", f"/tarefas/{feito['id_envio']}/desfazer", {}, token=outra)
checar("outra pessoa não desfaz (404)", st == 404, (st, r))
st, r = chamar("POST", f"/tarefas/{feito['id_envio']}/desfazer", {}, token=adm)
# Lote 4 (17/12/2026): o gestor (estoque.ajuste) desfaz o de outra pessoa — mas só dizendo o motivo.
checar("o gestor desfaz o de outra pessoa só com motivo (400 sem ele)", st == 400 and "motivo" in r["detail"], (st, r))
st, tela_adm = chamar("GET", "/tarefas", token=adm)
checar("o gestor vê o que a equipe lançou hoje",
       any(f["id"] == feito["id_envio"] for f in tela_adm.get("feitos_da_equipe") or []), tela_adm.get("feitos_da_equipe"))
f0 = saldo(farinha, local["A"])
st, r = chamar("POST", f"/tarefas/{feito['id_envio']}/desfazer", {}, token=cozinha)
checar("quem lançou desfaz, e os dois lados voltam",
       st == 201 and saldo(farinha, local["A"]) == f0 + 2 and saldo(bolo, local["C"]) == 10,
       (st, r, saldo(bolo, local["C"])))
checar("nada foi apagado: são estornos", movimentos(bolo) > n)
st, r = chamar("POST", f"/tarefas/{feito['id_envio']}/desfazer", {}, token=cozinha)
checar("duas vezes não", st == 409, (st, r))

st, pela = chamar("POST", "/tarefas/produzir", {"chave": nova(), "id_produto": bolo,
                  "quantidade": "25", "medida": "PORCOES", "id_agenda": ag["id"]}, token=cozinha)
checar("cumpre a agenda com o que saiu", st == 201 and pela["quantidade"] == 25, (st, pela))
st, r = chamar("POST", "/tarefas/produzir", {"chave": nova(), "id_produto": bolo,
               "quantidade": "30", "medida": "PORCOES", "id_agenda": ag["id"]}, token=outra)
checar("a mesma linha não se cumpre duas vezes", st == 409 and "agenda" in r["detail"], (st, r))
st, r = chamar("POST", "/tarefas/produzir", {"chave": nova(), "id_produto": cafe,
               "quantidade": "1", "id_agenda": ag["id"]}, token=outra)
checar("nem com outro produto", st == 404, (st, r))
st, r = chamar("POST", f"/tarefas/{pela['id_envio']}/desfazer", {}, token=cozinha)
st2, op = chamar("GET", "/tarefas/produzir", token=cozinha)
volta = next((x for x in op["agenda"] if x["id"] == ag["id"]), None)
checar("desfeita, volta para a agenda com a quantidade PLANEJADA",
       st == 201 and volta and float(volta["quantidade"]) == 30, (st, r, volta))

st, usada = chamar("POST", "/tarefas/produzir", {"chave": nova(), "id_produto": bolo,
                   "quantidade": "1"}, token=cozinha)
tem = saldo(bolo, local["C"])
chamar("POST", "/estoque/saidas", {"id_produto": bolo, "quantidade": tem - 5,
       "tipo": "SAIDA_CONSUMO_INTERNO", "id_local": local["C"]}, token=adm)
st, r = chamar("POST", f"/tarefas/{usada['id_envio']}/desfazer", {}, token=cozinha)
checar("parte já usada: recusa e não muda nada",
       st == 409 and saldo(bolo, local["C"]) == 5, (st, r))
entrada(bolo, local["C"], 50)

print("\n6. transferir vários de uma vez")
chamar("PUT", f"/usuarios/{id_leva}", {"papeis": [{"id_papel": p_transferir},
                                                  {"id_papel": p_pedir}]}, token=adm)
st, op = chamar("GET", "/tarefas/transferir", token=leva)
checar("recebe os destinos, sem custo",
       st == 200 and {local["A"], local["B"], local["C"]} <= {d["id"] for d in op["destinos"]}
       and not custos_em(op), st)
a0, b0 = saldo(farinha, local["A"]), saldo(acucar, local["B"])
itens = [{"id_produto": farinha, "id_local_origem": local["A"], "quantidade": "3.5"},
         {"id_produto": acucar, "id_local_origem": local["B"], "quantidade": "2"}]
st, t1 = chamar("POST", "/tarefas/transferir", {"chave": nova(), "id_local_destino": local["C"],
                "itens": itens}, token=leva)
checar("dois produtos, de dois locais, num envio",
       st == 201 and saldo(farinha, local["A"]) == a0 - 3.5 and saldo(farinha, local["C"]) == 3.5
       and saldo(acucar, local["B"]) == b0 - 2 and saldo(acucar, local["C"]) == 2
       and not t1["negativos"] and not custos_em(t1), (st, t1))
m = movimentos(farinha)
st, r = chamar("POST", "/tarefas/transferir", {"chave": nova(), "id_local_destino": local["B"],
               "itens": [{"id_produto": farinha, "id_local_origem": local["A"], "quantidade": 1},
                         {"id_produto": acucar, "id_local_origem": local["B"],
                          "quantidade": 1}]}, token=leva)
checar("um item impossível (origem = destino) derruba o envio inteiro",
       st == 400 and movimentos(farinha) == m, (st, r))
st, r = chamar("POST", "/tarefas/transferir", {"chave": nova(), "id_local_destino": local["C"],
               "itens": [itens[0], itens[0]]}, token=leva)
checar("produto repetido na mesma origem é recusado", st == 400 and movimentos(farinha) == m, st)
st, r = chamar("POST", "/tarefas/transferir", {"chave": nova(), "id_local_destino": local["C"],
               "itens": []}, token=leva)
checar("lista vazia é recusada", st == 422, st)
st, neg = chamar("POST", "/tarefas/transferir", {"chave": nova(), "id_local_destino": local["C"],
                 "itens": [{"id_produto": acucar, "id_local_origem": local["A"],
                            "quantidade": 1}]}, token=leva)
checar("sem saldo continua permitido, e diz qual produto",
       st == 201 and len(neg["negativos"]) == 1 and "negativo" in neg["message"], (st, neg))
st, _ = chamar("POST", f"/tarefas/{neg['id_envio']}/desfazer", {}, token=leva)
checar("e isso também se desfaz", st == 201 and saldo(acucar, local["A"]) == 0,
       (st, saldo(acucar, local["A"])))

print("\n7. desfazer a transferência")
chamar("POST", "/estoque/saidas", {"id_produto": acucar, "quantidade": 1,
       "tipo": "SAIDA_CONSUMO_INTERNO", "id_local": local["C"]}, token=adm)
m = movimentos(farinha)
st, r = chamar("POST", f"/tarefas/{t1['id_envio']}/desfazer", {}, token=leva)
checar("um dos produtos já saiu do destino: não desfaz NENHUM",
       st == 409 and "ACUCAR" in r["detail"] and movimentos(farinha) == m
       and saldo(farinha, local["C"]) == 3.5, (st, r))
entrada(acucar, local["C"], 1)
st, r = chamar("POST", f"/tarefas/{t1['id_envio']}/desfazer", {}, token=leva)
checar("com tudo lá, volta tudo",
       st == 201 and saldo(farinha, local["A"]) == a0 and saldo(farinha, local["C"]) == 0
       and saldo(acucar, local["B"]) == b0, (st, r))

print("\n8. para outra loja")
st, filial = chamar("POST", "/unidades", {"nome": f"Filial tarefas {marca}",
                    "apelido": f"T{marca}"}, token=adm)
criados["unidades"].append(filial["id"])
# ⚠️ O local que a loja nova já traz: `POST /locais` grava na loja do corpo, não na do cabeçalho.
st, l = chamar("GET", "/locais", token=adm, unidade=filial["id"])
la = l[0]["id"]
checar("a filial tem local próprio", la not in local.values() and l[0]["id_unidade"] == filial["id"],
       l)
a0 = saldo(farinha, local["A"])
st, rem = chamar("POST", "/tarefas/transferir", {"chave": nova(), "id_local_destino": la,
                 "itens": itens}, token=leva)
# 🔑 (178) UMA remessa, com a origem em cada item (era uma por local de origem).
checar("vira UMA remessa, com a origem em cada item, e o estoque ainda não anda",
       st == 201 and len(rem["remessas"]) == 1 and saldo(farinha, local["A"]) == a0, (st, rem))
st, x0 = chamar("GET", f"/transferencias/{rem['remessas'][0]}", token=leva)
checar("cada item diz de que local sai",
       sorted(i["id_local_origem"] for i in x0["itens"]) == sorted(i["id_local_origem"] for i in itens), x0)
st, tela = chamar("GET", "/tarefas", token=leva, unidade=filial["id"])
checar("a outra loja vê o que está chegando", tela["receber"] == 1, tela)
checar("e o meu envio não aparece na lista da outra loja", tela["feitos"] == [], tela["feitos"])
st, r = chamar("POST", f"/tarefas/{rem['id_envio']}/desfazer", {}, token=leva)
st2, x = chamar("GET", f"/transferencias/{rem['remessas'][0]}", token=leva)
checar("desfazer cancela a remessa", st == 201 and x["status"] == "CANCELADA", (st, r, x))
st, rem = chamar("POST", "/tarefas/transferir", {"chave": nova(), "id_local_destino": la,
                 "itens": itens}, token=leva)
st, x = chamar("GET", f"/transferencias/{rem['remessas'][0]}", token=leva)
chamar("POST", f"/transferencias/{x['id']}/receber", {"itens": [
    {"id_item": i["id"], "qtd_recebida": i["qtd_enviada"]} for i in x["itens"]]},
    token=leva, unidade=filial["id"])
st, r = chamar("POST", f"/tarefas/{rem['id_envio']}/desfazer", {}, token=leva)
st2, y = chamar("GET", f"/transferencias/{rem['remessas'][0]}", token=leva)
checar("já recebida: não desfaz", st == 409 and y["status"] == "RECEBIDA", (st, r, y["status"]))
st, r = chamar("POST", "/tarefas/transferir", {"chave": nova(), "id_local_destino": local["A"],
               "itens": [{"id_produto": farinha, "id_local_origem": la, "quantidade": 1}]},
               token=leva)
checar("não tira do local de outra loja", st == 400 and "Troque de loja" in r["detail"], (st, r))
presa, id_presa = pessoa("presa", p_transferir)
chamar("PUT", f"/usuarios/{id_presa}", {"papeis": [
    {"id_papel": p_transferir, "id_unidade": filial["id"]}]}, token=adm)
st, r = chamar("POST", "/auth/login", {"email": f"tarefa.presa.{marca}@exemplo.com.br",
                                       "senha": SENHA})
presa = r["access_token"]
st, op = chamar("GET", "/tarefas/transferir", token=presa)
checar("quem só vê a filial não recebe os locais da matriz",
       st == 200 and {d["id_unidade"] for d in op["destinos"]} == {filial["id"]}, (st, op))
st, r = chamar("POST", "/tarefas/transferir", {"chave": nova(), "id_local_destino": local["A"],
               "itens": [{"id_produto": farinha, "id_local_origem": la, "quantidade": 1}]},
               token=presa)
checar("nem manda para lá (404)", st == 404, (st, r))

print("\n9. pedir compra")
pede = {"chave": nova(), "itens": [
    {"id_produto": farinha, "quantidade": "3", "um": "KG", "urgencia": "HOJE"},
    {"descricao_livre": f"Pano {marca}", "quantidade": "2", "um": "UN"}]}
st, ped = chamar("POST", "/tarefas/pedir", pede, token=leva)
checar("dois itens num envio, cada um na sua linha, esperando aprovação",
       st == 201 and len(ped["pedidos"]) == 2
       and {p["status"] for p in ped["pedidos"]} == {"AGUARDANDO"}, (st, ped))
chamar("POST", "/tarefas/pedir", pede, token=leva)
st, meus = chamar("GET", "/tarefas/pedidos", token=leva)
checar("repetir o envio não duplica", len(meus) == 2, len(meus))
id_farinha = next(p["id"] for p in ped["pedidos"] if "FARINHA" in p["item"])
st, r = chamar("POST", "/tarefas/pedir", {"chave": nova(), "itens": [
    {"id_produto": farinha, "quantidade": "1", "um": "KG"}]}, token=leva)
st, meus = chamar("GET", "/tarefas/pedidos", token=leva)
checar("pedir de novo sem escolher somar cria outra linha", len(meus) == 3, len(meus))
st, r = chamar("POST", "/tarefas/pedir", {"chave": nova(), "itens": [
    {"id_produto": farinha, "quantidade": "2", "um": "KG", "somar_em": id_farinha}]}, token=leva)
st2, meus = chamar("GET", "/tarefas/pedidos", token=leva)
checar("escolhendo somar, soma naquela",
       st == 201 and len(meus) == 3
       and float(next(m["quantidade"] for m in meus if m["id"] == id_farinha)) == 5, (st, meus))
pedinte, id_pedinte = pessoa("pedinte", p_pedir)
st, r = chamar("POST", "/tarefas/pedir", {"chave": nova(), "itens": [
    {"id_produto": farinha, "quantidade": "9", "um": "KG", "somar_em": id_farinha}]},
    token=pedinte)
checar("ninguém soma no pedido que não pode ver (404)", st == 404, (st, r))
st, r = chamar("POST", "/tarefas/pedir", {"chave": nova(), "itens": [
    {"id_produto": acucar, "quantidade": "1", "um": "KG"},
    {"id_produto": bolo, "quantidade": "1", "um": "UN"}]}, token=pedinte)
checar("um item que não se compra derruba o envio inteiro",
       st == 409 and chamar("GET", "/tarefas/pedidos", token=pedinte)[1] == [], (st, r))
st, op = chamar("GET", "/tarefas/pedir", token=leva)
freq = next((f for f in op["frequentes"] if f["id_produto"] == farinha), None)
checar("o que a pessoa pediu vira sugestão, com a unidade",
       bool(freq) and freq["um"] == "KG" and "KG" in freq["unidades"], op["frequentes"])
st, r = chamar("POST", f"/tarefas/{ped['id_envio']}/desfazer", {}, token=leva)
checar("pedido não se desfaz por aqui: cancela-se em Meus pedidos", st == 404, (st, r))
for m_ in meus:
    chamar("POST", f"/ordens-compra/{m_['id']}/cancelar", {}, token=leva)

# ⚠️ A sugestão da equipe é um TOP 10: numa base com muitos pedidos, um produto pedido uma vez
# fica de fora. Com setor, o do setor da pessoa vem primeiro, e é isso que torna a conferência
# independente do resto da base.
st, s1 = chamar("POST", "/setores", {"nome": f"TAR S1 {marca}"}, token=adm)
st, s2 = chamar("POST", "/setores", {"nome": f"TAR S2 {marca}"}, token=adm)
chamar("PUT", f"/produtos/{acucar}", {"id_setor": s1["id"]}, token=adm)
st, r = chamar("PUT", f"/usuarios/{id_pedinte}", {"setores": [s1["id"]]}, token=adm)
checar("a pessoa que pede fica no setor do açúcar", st == 200, (st, r))
st, op = chamar("GET", "/tarefas/pedir", token=pedinte)
# ⚠️ Os pedidos acima foram cancelados, e cancelado não é costume: nasce um que fica em aberto.
st, vivo = chamar("POST", "/tarefas/pedir", {"chave": nova(), "itens": [
    {"id_produto": acucar, "quantidade": "7", "um": "KG"}]}, token=leva)
antes_, op = op, chamar("GET", "/tarefas/pedir", token=pedinte)[1]
sug = next((e for e in op["equipe"] if e["id_produto"] == acucar), None)
checar("quem nunca pediu recebe o que a equipe pede, e o cancelado não conta",
       bool(sug) and sug["um"] == "KG" and op["frequentes"] == []
       and farinha not in [e["id_produto"] for e in antes_["equipe"]], op["equipe"])
checar("sem dizer quanto nem quem pediu",
       bool(sug) and set(sug) == {"id_produto", "nome", "codigo", "um", "unidades"}, sug)
checar("e o que a própria pessoa pede não se repete na lista da equipe",
       acucar not in [e["id_produto"] for e in
                      chamar("GET", "/tarefas/pedir", token=leva)[1]["equipe"]])
de_outro, id_de_outro = pessoa("deoutro", p_pedir)
st, r = chamar("PUT", f"/usuarios/{id_de_outro}", {"setores": [s2["id"]]}, token=adm)
st2, op = chamar("GET", "/tarefas/pedir", token=de_outro)
checar("de outro setor, a sugestão não aparece",
       st == 200 and st2 == 200 and acucar not in [e["id_produto"] for e in op["equipe"]],
       (st, r, op["equipe"]))
st, r = chamar("GET", f"/ordens-compra?status=AGUARDANDO&busca=açúcar {marca}", token=adm)
checar("a busca da ordem de compra ignora o acento",
       st == 200 and any(x["id"] == vivo["pedidos"][0]["id"] for x in r), (st, r))
for p_ in vivo["pedidos"]:
    chamar("POST", f"/ordens-compra/{p_['id']}/cancelar", {}, token=leva)
chamar("PUT", f"/produtos/{acucar}", {"id_setor": None}, token=adm)
chamar("PUT", f"/usuarios/{id_de_outro}", {"setores": []}, token=adm)
for s_ in (s1, s2):
    chamar("DELETE", f"/setores/{s_['id']}", token=adm)

print("\n9b. perda")
p_perder = papel("perder", ["estoque.perdas"])
perde, id_perde = pessoa("perde", p_perder)
motivo = chamar("GET", "/estoque/motivos-perda", token=perde)[1][0]["id"]
a0, m0 = saldo(farinha, local["A"]), movimentos(farinha)
corpo = {"chave": nova(), "id_produto": farinha, "id_local": local["A"], "quantidade": "2.5",
         "id_motivo_perda": motivo, "observacao": "caiu"}
st, pe = chamar("POST", "/tarefas/perda", corpo, token=perde)
checar("a perda sai do local escolhido, sem custo na resposta",
       st == 201 and saldo(farinha, local["A"]) == a0 - 2.5 and not custos_em(pe)
       and "TAR A" in pe["message"], (st, pe))
st, r = chamar("POST", "/tarefas/perda", corpo, token=perde)
checar("repetir o envio não lança de novo", st == 201 and r["repetido"]
       and movimentos(farinha) == m0 + 1, (st, r, movimentos(farinha)))
st, r = chamar("POST", "/tarefas/perda", corpo | {"quantidade": "3"}, token=perde)
checar("a mesma chave com outra quantidade é recusada (409)", st == 409, (st, r))
for nome, muda, esperado in (
        ("sem o local", {"id_local": None}, 422), ("sem o motivo", {"id_motivo_perda": None}, 422),
        ("sem dizer o que aconteceu", {"observacao": "   "}, 400),
        ("com motivo que não existe", {"id_motivo_perda": 99999999}, 400),
        ("no local de outra loja", {"id_local": la}, 400),
        ("com quantidade zero", {"quantidade": "0"}, 422)):
    st, r = chamar("POST", "/tarefas/perda", corpo | {"chave": nova()} | muda, token=perde)
    checar(f"{nome}, não registra", st == esperado and movimentos(farinha) == m0 + 1, (st, r))
st, r = chamar("POST", f"/tarefas/{pe['id_envio']}/desfazer", {}, token=leva)
checar("ninguém desfaz a perda de outra pessoa", st == 404, (st, r))
st, r = chamar("POST", f"/tarefas/{pe['id_envio']}/desfazer", {}, token=perde)
checar("quem lançou desfaz, e o saldo volta (com estorno no razão)",
       st == 201 and saldo(farinha, local["A"]) == a0 and movimentos(farinha) == m0 + 2, (st, r))
st, r = chamar("POST", f"/tarefas/{pe['id_envio']}/desfazer", {}, token=perde)
checar("e não duas vezes", st == 409 and saldo(farinha, local["A"]) == a0, (st, r))
costume = lambda: chamar("GET", f"/tarefas/perda/costume/{farinha}", token=perde)[1]["costume"]
for q in ("1", "1"):
    chamar("POST", "/tarefas/perda", corpo | {"chave": nova(), "quantidade": q}, token=perde)
checar("com dois lançamentos (e um desfeito) ainda não há costume", costume() is None, costume())
chamar("POST", "/tarefas/perda", corpo | {"chave": nova(), "quantidade": "2"}, token=perde)
checar("com três, o costume é o do meio", costume() == 1, costume())
checar("e o costume exige a chave da tarefa dele",
       chamar("GET", f"/tarefas/transferir/costume/{farinha}", token=perde)[0] == 403
       and chamar("GET", f"/tarefas/perda/costume/{farinha}", token=leva)[0] == 403)
checar("quem não tem a chave não registra perda (403)",
       chamar("POST", "/tarefas/perda", corpo | {"chave": nova()}, token=leva)[0] == 403)
st, pe = chamar("POST", "/tarefas/perda", corpo | {"chave": nova()}, token=perde)
chamar("PUT", f"/usuarios/{id_perde}", {"papeis": [{"id_papel": p_pedir}]}, token=adm)
st, r = chamar("POST", f"/tarefas/{pe['id_envio']}/desfazer", {}, token=perde)
checar("sem a chave da perda, não desfaz mais (403)", st == 403, (st, r))

print("\n9c. o relatório de acessos diz quem usa a tela simples")


def csv_de(caminho):
    req = urllib.request.Request(BASE + caminho)
    req.add_header("Authorization", f"Bearer {adm}")
    with urllib.request.urlopen(req, timeout=90) as resp:
        return [x for x in resp.read().decode("utf-8-sig").splitlines() if marca in x]


linhas = csv_de("/exportar/acessos.csv")
checar("por usuário: a equipe na simples",
       any("tarefa.perde." in x and "simples" in x for x in linhas), linhas[:4])
p_comum = papel("comum do relatorio", ["estoque.perdas"], simples=False)
chamar("PUT", f"/usuarios/{id_perde}", {"papeis": [{"id_papel": p_perder},
                                                   {"id_papel": p_comum}]}, token=adm)
linhas = csv_de("/exportar/acessos.csv")
checar("com um papel comum junto, a tela é a completa",
       any("tarefa.perde." in x and "completa" in x for x in linhas), linhas[:4])
linhas = csv_de("/exportar/acessos.csv?detalhe_acessos=papeis")
checar("por papel: cada um diz a sua",
       any("TAREFA perder" in x and "simples" in x for x in linhas)
       and any("comum do relatorio" in x and "completa" in x for x in linhas), linhas[:6])

print("\n10. contar")
st, inv = chamar("POST", "/inventarios", {"locais": [local["A"], local["B"]],
                 "produtos": [farinha, acucar]}, token=adm)
criados["inventarios"].append(inv["id"])
conta, _ = pessoa("conta", p_contar)
conta2, _ = pessoa("conta2", p_contar)
linha = next(i for i in inv["itens"] if i["id_produto"] == farinha and i["id_local"] == local["A"])
par = {"id_produto": farinha, "id_local": local["A"]}
url = f"/inventarios/{inv['id']}/contagem"
st, tela = chamar("GET", "/tarefas", token=conta)
checar("a tarefa diz quantas contagens e quanto falta",
       tela["contar"]["abertas"] >= 1 and tela["contar"]["faltam"] >= len(inv["itens"]), tela)
st, r = chamar("POST", f"/inventarios/{inv['id']}/terminei", {}, token=conta)
checar("“Terminei” sem contar nada é recusado", st == 400, (st, r))
st, r = chamar("PUT", url + "?enxuta=true", {"itens": [
    par | {"parcelas": [{"qtd": 7, "um": "KG"}], "conferir": True, "visto": None}]}, token=conta)
checar("a resposta enxuta traz só a linha gravada e o andamento",
       st == 200 and len(r["itens"]) == 1 and r["contados"] == 1
       and r["total_itens"] == len(inv["itens"]) and float(r["itens"][0]["qtd_contada"]) == 7
       and not custos_em(r), (st, r))
checar("e não revela o saldo da contagem cega",
       inv["cega"] and r["itens"][0]["qtd_sistema"] is None, r["itens"][0])
st, r = chamar("PUT", url, {"itens": [par | {"qtd_contada": 7, "um": "KG"}]}, token=conta)
checar("sem `enxuta`, vem a contagem inteira, como antes",
       st == 200 and len(r["itens"]) == len(inv["itens"]), st)
mudou = {"parcelas": [{"qtd": 9, "um": "KG"}], "conferir": True, "visto": None}
st, r = chamar("PUT", url + "?enxuta=true", {"itens": [par | mudou]}, token=conta2)
checar("outra pessoa já contou: pergunta, dizendo quem e quanto",
       st == 409 and "Tarefa conta" in r["detail"] and "7 KG" in r["detail"], (st, r))
st, v = chamar("GET", f"/inventarios/{inv['id']}", token=adm)
atual = lambda v: float(next(  # noqa: E731
    i["qtd_contada"] for i in v["itens"]
    if i["id_produto"] == farinha and i["id_local"] == local["A"]))
checar("e não trocou", atual(v) == 7, atual(v))
st, r = chamar("PUT", url + "?enxuta=true", {"itens": [
    par | mudou | {"parcelas": [{"qtd": 7, "um": "KG"}]}]}, token=conta2)
checar("o mesmo número não é conflito", st == 200, (st, r))
st, r = chamar("PUT", url + "?enxuta=true", {"itens": [par | mudou]}, token=conta2)
checar("corrigir o PRÓPRIO número não pergunta", st == 200, (st, r))
st, r = chamar("PUT", url + "?enxuta=true", {"itens": [
    par | {"parcelas": [{"qtd": 8, "um": "KG"}], "conferir": True, "visto": 9}]}, token=conta)
checar("quem já viu o número novo pode trocar", st == 200, (st, r))
st, r = chamar("PUT", url + "?enxuta=true", {"itens": [par | mudou | {"conferir": False}]},
               token=conta2)
checar("“Usar o meu” troca sem perguntar de novo",
       st == 200 and float(r["itens"][0]["qtd_contada"]) == 9, (st, r))
st, r = chamar("PUT", url + "?enxuta=true", {"itens": [
    {"id_produto": acucar, "id_local": local["B"], "parcelas": [{"qtd": 0, "um": "KG"}],
     "conferir": True}]}, token=conta)
checar("“Não tem” grava zero, e zero conta como contado",
       st == 200 and float(r["itens"][0]["qtd_contada"]) == 0 and r["contados"] == 2, (st, r))
st, r = chamar("POST", f"/inventarios/{inv['id']}/terminei", {}, token=conta)
st2, v = chamar("GET", f"/inventarios/{inv['id']}", token=adm)
checar("“Terminei” registra quem terminou e NÃO fecha",
       st == 200 and v["status"] == "ABERTO"
       and [t["nome"] for t in v["terminos"]] == ["Tarefa conta"], (st, r, v["terminos"]))
chamar("POST", f"/inventarios/{inv['id']}/terminei", {}, token=conta)
st, v = chamar("GET", f"/inventarios/{inv['id']}", token=adm)
checar("avisar de novo não duplica", len(v["terminos"]) == 1, v["terminos"])
tem_alerta = lambda t: any(  # noqa: E731
    a["chave"] == "inventario.terminado" for a in chamar("GET", "/alertas", token=t)[1])
checar("quem fecha vê o aviso, e quem conta não", tem_alerta(adm) and not tem_alerta(conta))
st, l = chamar("GET", "/inventarios?abertas=true", token=conta)
checar("a lista de abertas só tem abertas, com a nossa",
       {x["status"] for x in l} == {"ABERTO"} and inv["id"] in [x["id"] for x in l], st)
chamar("DELETE", f"/inventarios/{inv['id']}", token=adm)
st, r = chamar("POST", f"/inventarios/{inv['id']}/terminei", {}, token=conta)
checar("encerrada, não dá mais para avisar", st in (400, 404), (st, r))

print("\n11. cada rota exige a chave da tarefa dela")
corpos = {
    "produzir": {"chave": nova(), "id_produto": bolo, "quantidade": 1},
    "transferir": {"chave": nova(), "id_local_destino": local["C"], "itens": [itens[0]]},
    "pedir": {"chave": nova(), "itens": [{"id_produto": farinha, "quantidade": 1, "um": "KG"}]},
}
for rota, corpo in corpos.items():
    st1, _ = chamar("GET", f"/tarefas/{rota}", token=conta)
    st2, _ = chamar("POST", f"/tarefas/{rota}", corpo, token=conta)
    checar(f"{rota}: sem a chave, 403 para ver e para enviar", (st1, st2) == (403, 403),
           (st1, st2))
checar("os pedidos também", chamar("GET", "/tarefas/pedidos", token=conta)[0] == 403)
st, tela = chamar("GET", "/tarefas", token=conta)
checar("o resumo só traz a tarefa da pessoa",
       tela["produzir"] is None and tela["pedir"] is None and tela["receber"] is None
       and tela["contar"] is not None, tela)
for nome, t in (("cozinha", cozinha), ("leva", leva)):
    checar(f"o resumo de {nome} não traz custo",
           not custos_em(chamar("GET", "/tarefas", token=t)[1]))
chamar("PUT", f"/usuarios/{id_cozinha}", {"papeis": [{"id_papel": p_contar}]}, token=adm)
st, r = chamar("POST", f"/tarefas/{usada['id_envio']}/desfazer", {}, token=cozinha)
checar("quem perdeu a chave não desfaz mais (403)", st == 403, (st, r))

# ⚠️ O prazo e a etiqueta só se provam mexendo no banco: aqui a suíte fala com ele direto.
print("\n12. o prazo e a etiqueta")
from database import get_cursor, init_pool  # noqa: E402

try:
    init_pool()
except Exception:  # noqa: BLE001 — já iniciado por outra parte do processo
    pass
chamar("PUT", f"/usuarios/{id_cozinha}", {"papeis": [{"id_papel": p_produzir}]}, token=adm)
st, velha = chamar("POST", "/tarefas/produzir", {"chave": nova(), "id_produto": bolo,
                   "quantidade": "1"}, token=cozinha)
with get_cursor() as cur:
    cur.execute("UPDATE tarefa_envios SET criado_em = now() - interval '16 minutes' WHERE id = %s",
                (velha["id_envio"],))
st, r = chamar("POST", f"/tarefas/{velha['id_envio']}/desfazer", {}, token=cozinha)
checar("depois de 15 minutos, manda falar com o gestor",
       st == 409 and "gestor" in r["detail"], (st, r))
with get_cursor() as cur:
    cur.execute("UPDATE tarefa_envios SET criado_em = now() WHERE id = %s", (velha["id_envio"],))
chamar("PUT", f"/papeis/{p_produzir}", {"permissoes": ["producao.registrar",
                                                       "etiquetas.imprimir"]}, token=adm)
st, e = chamar("POST", "/etiquetas", {"id_producao": velha["id_producao"], "evento": "PRODUCAO",
               "conservacao": "REFRIGERADO", "copias": 1,
               "vence_em": time.strftime("%Y-%m-%dT23:59:00")}, token=cozinha)
with get_cursor() as cur:
    cur.execute("SELECT count(*) AS n FROM etiquetas WHERE id_producao = %s",
                (velha["id_producao"],))
    tem_etiqueta = cur.fetchone()["n"]
if tem_etiqueta:
    st, r = chamar("POST", f"/tarefas/{velha['id_envio']}/desfazer", {}, token=cozinha)
    checar("com etiqueta impressa, não desfaz", st == 409 and "etiquetas" in r["detail"], (st, r))
else:
    checar("a etiqueta do teste foi emitida", False, (st, e))

print(f"\n{ok} ok, {len(falhas)} falha(s)")
for f in falhas:
    print("  -", f)
sys.exit(1 if falhas else 0)
