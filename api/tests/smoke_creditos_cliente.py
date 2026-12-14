"""Crédito do cliente (220): o pago num pedido cancelado abate o próximo pedido do mesmo telefone.

🔑 Decisão do dono (14/12/2026), sobre o sinal de um pedido cancelado depois de pago: "crédito no próximo pedido".
`services/creditos_cliente.py`, ligado em `pedidos.cancelar`, `pedidos_casa.digitar`, `orcamentos.aprovar` e
`pedidos.confirmar`.

    python tests/smoke_creditos_cliente.py        (API de pé na 9200)
"""

import json
import random
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta

sys.path.insert(0, ".")

from database import get_cursor, init_pool  # noqa: E402

BASE = "http://127.0.0.1:9200"
ADMIN = ("admin@botane.com.br", "botane123")
ok = 0
falhas: list[str] = []


def chamar(metodo, caminho, corpo=None, token=None):
    req = urllib.request.Request(BASE + urllib.parse.quote(caminho, safe="/?=&"), method=metodo)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    dados = json.dumps(corpo, default=str).encode() if corpo is not None else None
    try:
        with urllib.request.urlopen(req, dados, timeout=60) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        bruto = e.read()
        try:
            return e.code, json.loads(bruto or b"null")
        except json.JSONDecodeError:
            return e.code, {"detail": bruto.decode(errors="replace")}


def checar(nome, condicao, detalhe=""):
    global ok
    if condicao:
        ok += 1
        print(f"  ok   {nome}")
    else:
        falhas.append(nome)
        print(f"  FALHA {nome} {detalhe}")


def igual(a, b):
    return a is not None and abs(float(a) - float(b)) < 0.005


_st, r = chamar("POST", "/auth/login", {"email": ADMIN[0], "senha": ADMIN[1]})
T = (r or {}).get("access_token")
checar("o administrador entra", bool(T))
init_pool()
MARCA = str(time.time_ns() // 100)[-7:]
TEL = f"479{random.randint(10_000_000, 99_999_999)}"           # 11 dígitos, um telefone só desta rodada
FONE = f"({TEL[:2]}) {TEL[2:7]}-{TEL[7:]}"
_st, eu = chamar("GET", "/auth/me", token=T)
U = (eu.get("unidades") or [{}])[0].get("id") or 1
_st, par = chamar("GET", f"/unidades/{U}/parametros", token=T)
portal_antes = par.get("reservas_ligado")
chamar("PUT", f"/unidades/{U}/parametros", {**par, "reservas_ligado": True}, T)
HOJE = date.today()
criados: list[int] = []


def pedido(sufixo, valor, telefone=FONE, **extra):
    corpo = {"chave": f"smoke-cred-{sufixo}-{MARCA}", "nome": f"Cliente Crédito {MARCA}", "telefone": telefone,
             "canal": "WHATSAPP", "modo": "RETIRADA", "para_quando": f"{HOJE + timedelta(days=3)}T15:00:00",
             "itens": [{"nome": f"Torta {sufixo} {MARCA}", "quantidade": 1, "preco_unitario": valor}], **extra}
    st, p = chamar("POST", "/pedidos", corpo, T)
    if st == 200:
        criados.append(p["id"])
    return st, p


def vivos(p):
    return {t["parcela"]: t for t in p["titulos"] if t["situacao"] != "CANCELADO"}


def saldo():
    return chamar("GET", f"/pedidos/creditos/saldo?telefone={TEL}", token=T)[1]["saldo"]


try:
    _st, res0 = chamar("GET", "/contas-receber/resumo", token=T)

    print("1. o cancelado com sinal pago gera crédito")
    st, a = pedido("a", 200, condicao_pagamento="SINAL", sinal_valor=80, meio_pagamento="PIX", recebido_agora=True)
    checar("pedido A com o sinal de 80 já recebido", st == 200 and igual(a["recebido"], 80), (st, str(a)[:300]))
    st, r = chamar("POST", f"/pedidos/{a['id']}/cancelar", {"motivo": "cliente adiou a festa"}, T)
    checar("cancelar diz que os 80 viraram crédito", st == 200 and igual(r.get("credito"), 80)
           and "crédito" in r.get("message", ""), (st, r))
    checar("o pedido mostra o crédito gerado", igual(r.get("credito_gerado"), 80), r.get("credito_gerado"))
    checar("o saldo do telefone é 80", igual(saldo(), 80), saldo())
    sinal_a = next(t for t in r["titulos"] if t["parcela"] == "SINAL")
    st, e = chamar("POST", "/contas-receber/estornar", {"ids": [sinal_a["id"]]}, T)
    checar("o recebimento que virou crédito não se estorna", st == 409, (st, e))
    st, lista = chamar("GET", f"/pedidos/creditos?busca={TEL}", token=T)
    checar("a lista de créditos traz o cliente, com o movimento gerado", st == 200 and len(lista) == 1
           and igual(lista[0]["saldo"], 80) and lista[0]["movimentos"][0]["tipo"] == "GERADO", (st, lista))
    st, again = chamar("POST", f"/pedidos/{a['id']}/cancelar", {"motivo": "de novo"}, T)
    checar("cancelar de novo é recusado e não dobra o crédito", st == 409 and igual(saldo(), 80), (st, again))

    print("2. o próximo pedido abate sozinho: primeiro o sinal, depois o restante")
    st, b = pedido("b", 300, condicao_pagamento="SINAL", sinal_valor=50, meio_pagamento="PIX")
    t = vivos(b)
    checar("o sinal de 50 sai coberto pelo crédito", "SINAL" not in t, list(t))
    checar("o restante cai de 250 para 220", igual(t.get("SALDO", {}).get("valor"), 220), t.get("SALDO"))
    checar("nasce a parte 'crédito' de 80, já recebida", t.get("CREDITO", {}).get("situacao") == "RECEBIDO"
           and igual(t["CREDITO"]["valor"], 80) and t["CREDITO"]["forma"] == "CREDITO", t.get("CREDITO"))
    checar("o pedido mostra 80 abatidos e falta 220", igual(b["credito_usado"], 80) and igual(b["a_receber"], 220),
           (b.get("credito_usado"), b.get("a_receber")))
    checar("coberto o sinal, não aguarda pagamento: a OS nasce", b["fase"] == "EM_PRODUCAO" and b.get("os"),
           (b["fase"], b.get("os")))
    checar("o saldo zera", igual(saldo(), 0), saldo())
    st, e = chamar("POST", "/contas-receber/estornar", {"ids": [t["CREDITO"]["id"]]}, T)
    checar("a parte paga com crédito não se estorna", st == 409, (st, e))
    st, e = chamar("POST", f"/pedidos/{b['id']}/usar-credito", {}, T)
    checar("abater de novo: nada a abater (409)", st == 409, (st, e))

    print("3. sem crédito, nada muda")
    st, c = pedido("c", 100, condicao_pagamento="SINAL", sinal_valor=30, meio_pagamento="PIX")
    checar("o pedido C nasce aguardando o sinal, sem parte de crédito", "CREDITO" not in vivos(c)
           and c["fase"] == "AGUARDANDO_PAGAMENTO", (list(vivos(c)), c["fase"]))

    print("4. cancelado o pedido que usou crédito, o crédito volta")
    st, r = chamar("POST", f"/pedidos/{b['id']}/cancelar", {"motivo": "mudou de ideia"}, T)
    checar("os 80 voltam a ser crédito", st == 200 and igual(r.get("credito"), 80) and igual(saldo(), 80), (st, r))

    print("5. devolver (gerente)")
    st, r = chamar("POST", "/pedidos/creditos/devolver", {"telefone": TEL, "valor": 100, "motivo": "teste"}, T)
    checar("devolver mais que o saldo é recusado", st == 409, (st, r))
    st, r = chamar("POST", "/pedidos/creditos/devolver", {"telefone": FONE, "valor": 30, "motivo": "devolvido em Pix"}, T)
    checar("devolve 30 e o saldo fica 50", st == 200 and igual(r["saldo"], 50) and igual(saldo(), 50), (st, r))

    print("6. o crédito que cobre o pedido inteiro")
    st, d = pedido("d", 40, condicao_pagamento="TUDO_NO_PEDIDO", meio_pagamento="PIX")
    t = vivos(d)
    checar("o total de 40 sai coberto; a parte crédito é de 40", "TOTAL" not in t
           and igual(t.get("CREDITO", {}).get("valor"), 40), list(t))
    checar("o pedido fica pago (nada a receber) e sobra 10 de crédito",
           igual(d["a_receber"], 0) and d.get("pago_em") and igual(saldo(), 10), (d["a_receber"], d.get("pago_em"), saldo()))

    print("7. o pedido que já existia: abater pela tela")
    st, r = chamar("POST", f"/pedidos/{c['id']}/usar-credito", {}, T)
    checar("o pedido C (sinal 30) abate os 10 que sobraram: o sinal cai para 20", st == 200
           and igual(vivos(r).get("SINAL", {}).get("valor"), 20) and igual(r["credito_usado"], 10)
           and igual(saldo(), 0), (st, str(r)[:300]))

    print("8. sem telefone, o cancelamento avisa")
    st, s = pedido("s", 60, telefone="", condicao_pagamento="TUDO_NO_PEDIDO", meio_pagamento="DINHEIRO",
                   recebido_agora=True)
    st, r = chamar("POST", f"/pedidos/{s['id']}/cancelar", {"motivo": "teste"}, T)
    checar("sem telefone não vira crédito, e a mensagem diz", st == 200 and not r.get("credito")
           and r.get("credito_sem_telefone") and "telefone" in r.get("message", ""), (st, r))

    print("9. o resumo e o relatório")
    _st, res1 = chamar("GET", "/contas-receber/resumo", token=T)
    checar("o 'recebido no mês' conta só o dinheiro de verdade (80 + 60), não o crédito usado",
           igual(res1["recebido_mes"] - res0["recebido_mes"], 140), (res0["recebido_mes"], res1["recebido_mes"]))
    st, rel = chamar("GET", "/exportar/creditos-clientes/dados?todos=true", token=T)
    txt = json.dumps(rel, ensure_ascii=False)
    checar("o relatório de créditos responde", st == 200 and "Créditos de clientes" in txt, (st, txt[:200]))
    st, lista = chamar("GET", f"/pedidos/creditos?busca={TEL}&todos=true", token=T)
    checar("com 'todos', o cliente de saldo zero aparece, com os 6 movimentos",
           st == 200 and len(lista) == 1 and igual(lista[0]["saldo"], 0) and len(lista[0]["movimentos"]) == 6,
           (st, lista[0]["movimentos"] if lista else lista))
finally:
    with get_cursor() as cur:
        cur.execute("DELETE FROM creditos_cliente WHERE telefone = %s", (TEL,))
        if criados:
            cur.execute("DELETE FROM ordens_servico WHERE id_pedido = ANY(%s)", (criados,))
            cur.execute("DELETE FROM pedidos WHERE id = ANY(%s)", (criados,))
    if not portal_antes:
        chamar("PUT", f"/unidades/{U}/parametros", {**par, "reservas_ligado": portal_antes}, T)

print(f"\n{ok} ok, {len(falhas)} falha(s)")
for f in falhas:
    print("  -", f)
sys.exit(1 if falhas else 0)
