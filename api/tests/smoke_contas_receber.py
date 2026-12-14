"""Contas a receber geral e o pagamento do pedido por parcela (217, etapa 2 do estudo de pedidos, 14/12/2026).

Decisões do dono em `docs/pedidos-os-estudo.md`: título por parcela (1), "aguardando pagamento" até o sinal,
entregue só com o saldo recebido (o faturado não trava), liberar sem pagamento só gerente (7).
`services/contas_receber.py` e `services/pedidos.py`.

    python tests/smoke_contas_receber.py        (API de pé na 9200)
218: sem nada a pagar antes, a OS nasce e a fase passa a EM_PRODUCAO (antes era CONFIRMADO).
"""

import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta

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
            bruto = r.read()
            return r.status, (bruto if bruto.startswith(b"%PDF") else json.loads(bruto or b"null"))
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


_st, r = chamar("POST", "/auth/login", {"email": ADMIN[0], "senha": ADMIN[1]})
T = (r or {}).get("access_token")
checar("o administrador entra", bool(T))
init_pool()
MARCA = str(time.time_ns() // 100)[-7:]
_st, eu = chamar("GET", "/auth/me", token=T)
U = (eu.get("unidades") or [{}])[0].get("id") or 1
_st, par = chamar("GET", f"/unidades/{U}/parametros", token=T)
portal_antes = par.get("reservas_ligado")
chamar("PUT", f"/unidades/{U}/parametros", {**par, "reservas_ligado": True}, T)
HOJE = date.today()
criados_ped = []


def pedido(sufixo, **extra):
    corpo = {"chave": f"smoke-cr-{sufixo}-{MARCA}", "nome": f"Cliente Receber {MARCA}", "telefone": "(47) 99120-5584",
             "canal": "WHATSAPP", "modo": "RETIRADA", "para_quando": f"{HOJE + timedelta(days=2)}T15:00:00",
             "itens": [{"nome": f"Torta {sufixo} {MARCA}", "quantidade": 1, "preco_unitario": 200}], **extra}
    st, p = chamar("POST", "/pedidos", corpo, T)
    if st == 200:
        criados_ped.append(p["id"])
    return st, p


def titulos(p):
    return {t["parcela"]: t for t in p["titulos"] if t["situacao"] != "CANCELADO"}


try:
    # ------------------------------------------------------------ sinal + restante
    st, p = pedido("sinal", condicao_pagamento="SINAL", sinal_valor=80, meio_pagamento="PIX")
    checar("pedido com sinal salvo", st == 200, (st, p))
    t = titulos(p)
    checar("nasce com dois títulos: sinal e restante", set(t) == {"SINAL", "SALDO"}, list(t))
    checar("sinal 80 vence hoje e é pago antes", t["SINAL"]["valor"] == 80 and t["SINAL"]["pagar_antes"]
           and t["SINAL"]["vencimento"] == str(HOJE), t.get("SINAL"))
    checar("restante 120 vence no dia da entrega e trava", t["SALDO"]["valor"] == 120 and t["SALDO"]["trava_entrega"]
           and t["SALDO"]["vencimento"] == str(HOJE + timedelta(days=2)), t.get("SALDO"))
    checar("fase: aguardando pagamento", p["fase"] == "AGUARDANDO_PAGAMENTO" and p["a_receber"] == 200, p["fase"])
    st, lista = chamar("GET", f"/pedidos?situacao=aguardando_pagamento&busca=Receber {MARCA}", token=T)
    checar("o filtro Aguardando pagamento acha", st == 200 and any(x["id"] == p["id"] for x in lista))
    st, r = chamar("POST", f"/pedidos/{p['id']}/entregar", None, T)
    checar("entregar sem receber o saldo é recusado", st == 409 and "Falta receber" in r["detail"], (st, r))
    st, p = chamar("POST", f"/pedidos/{p['id']}/receber", {"forma": "PIX"}, T)
    checar("receber sem dizer qual dá baixa no SINAL", st == 200 and titulos(p)["SINAL"]["situacao"] == "RECEBIDO"
           and titulos(p)["SALDO"]["situacao"] == "ABERTO", (st, p.get("titulos")))
    checar("pago o sinal, sai do aguardando pagamento", p["fase"] == "EM_PRODUCAO" and p["recebido"] == 80)
    checar("o histórico do pedido registra o recebimento", any(h["acao"] == "RECEBIDO" for h in p["historico"]))
    checar("ainda não está pago (pago_em só com tudo)", p["pago_em"] is None)
    st, r = chamar("GET", f"/contas-receber?situacao=abertos&busca=Receber {MARCA}", token=T)
    checar("o restante aparece no contas a receber", st == 200
           and any(x["id_pedido"] == p["id"] and x["parcela"] == "SALDO" for x in r["itens"]), (st, r))
    st, p = chamar("POST", f"/pedidos/{p['id']}/entregar", {"forma": "DINHEIRO"}, T)
    checar("entregar com a forma recebe o restante e entrega", st == 200 and p["situacao"] == "ENTREGUE"
           and titulos(p)["SALDO"]["situacao"] == "RECEBIDO" and titulos(p)["SALDO"]["forma"] == "DINHEIRO", (st, p))
    checar("com tudo recebido, o pedido fica pago", p["pago_em"] is not None and p["a_receber"] == 0)
    id_saldo = titulos(p)["SALDO"]["id"]
    st, r = chamar("POST", "/contas-receber/estornar", {"ids": [id_saldo]}, T)
    st2, p = chamar("GET", f"/pedidos/{p['id']}", token=T)
    checar("estornar o restante reabre o título e tira o pago", st == 200 and p["pago_em"] is None
           and titulos(p)["SALDO"]["situacao"] == "ABERTO", (st, r))
    st, r = chamar("POST", "/contas-receber/receber", {"ids": [id_saldo], "forma": "CARTAO"}, T)
    checar("e receber pelo contas a receber volta a pagar o pedido", st == 200
           and chamar("GET", f"/pedidos/{p['id']}", token=T)[1]["pago_em"] is not None, (st, r))
    st, r = chamar("POST", "/contas-receber/receber", {"ids": [id_saldo], "forma": "CARTAO"}, T)
    checar("receber de novo o mesmo título é recusado", st == 409, st)
    st, r = chamar("POST", "/contas-receber/cancelar", {"ids": [id_saldo], "motivo": "teste"}, T)
    checar("título de pedido não se cancela no contas a receber", st == 409, st)

    # ------------------------------------------------------------ já recebido ao digitar
    st, p = pedido("pago", condicao_pagamento="TUDO_NO_PEDIDO", meio_pagamento="PIX", recebido_agora=True)
    checar("tudo no pedido, já recebido: título baixado na hora", st == 200
           and titulos(p)["TOTAL"]["situacao"] == "RECEBIDO" and p["fase"] == "EM_PRODUCAO" and p["pago_em"], (st, p))
    st, _ = pedido("semforma", condicao_pagamento="TUDO_NO_PEDIDO", recebido_agora=True)
    checar("já recebido sem a forma é recusado", st == 400, st)

    # ------------------------------------------------------------ na entrega, faturado
    st, p = pedido("entrega", condicao_pagamento="NA_ENTREGA")
    checar("tudo na entrega: um título que trava, sem aguardar pagamento", st == 200
           and titulos(p)["TOTAL"]["trava_entrega"] and not titulos(p)["TOTAL"]["pagar_antes"]
           and p["fase"] == "EM_PRODUCAO", (st, p))
    venc = HOJE + timedelta(days=30)
    st, p = pedido("fat", condicao_pagamento="FATURADO", faturado_vencimento=str(venc))
    checar("faturado: título no vencimento, sem trava", st == 200 and titulos(p)["FATURADO"]["vencimento"] == str(venc)
           and not titulos(p)["FATURADO"]["trava_entrega"], (st, p))
    st, p = chamar("POST", f"/pedidos/{p['id']}/entregar", None, T)
    checar("o faturado entrega sem receber, e segue a receber", st == 200 and p["situacao"] == "ENTREGUE"
           and p["a_receber"] == 200, (st, p))

    # ------------------------------------------------------------ liberar (gerente) e cancelar
    st, p = pedido("lib", condicao_pagamento="SINAL", sinal_valor=50)
    st, r = chamar("POST", f"/pedidos/{p['id']}/liberar", {"motivo": "x"}, T)
    checar("liberar exige justificativa", st == 422, st)
    st, p = chamar("POST", f"/pedidos/{p['id']}/liberar", {"motivo": "cliente de confiança"}, T)
    checar("liberado: sai do aguardando e mostra quem liberou", st == 200 and p["fase"] == "EM_PRODUCAO"
           and p["liberado_por_nome"] and p["trava_entrega"] == 0, (st, p))
    st, p = chamar("POST", f"/pedidos/{p['id']}/entregar", None, T)
    checar("liberado entrega sem receber, e o título segue aberto", st == 200 and p["situacao"] == "ENTREGUE"
           and p["a_receber"] == 200, (st, p))
    st, p = pedido("canc", condicao_pagamento="SINAL", sinal_valor=60, meio_pagamento="PIX", recebido_agora=True)
    st, p = chamar("POST", f"/pedidos/{p['id']}/cancelar", {"motivo": "cliente desistiu"}, T)
    checar("cancelar tira o restante e mantém o sinal recebido", st == 200 and p["situacao"] == "CANCELADO"
           and p["recebido_fica"] == 60 and p["a_receber"] == 0
           and any(t["parcela"] == "SALDO" and t["situacao"] == "CANCELADO" for t in p["titulos"]), (st, p))

    # ------------------------------------------------------------ lançado à mão
    lanc = {"cliente": f"Empresa X {MARCA}", "descricao": "Aluguel do salão", "valor": "350.50",
            "vencimento": str(HOJE + timedelta(days=5)), "forma_prevista": "BOLETO"}
    st, r = chamar("POST", "/contas-receber", lanc, T)
    checar("lança um título à mão", st == 201 and r.get("id"), (st, r))
    idm = r["id"]
    st, r = chamar("PUT", f"/contas-receber/{idm}", {**lanc, "valor": "400"}, T)
    st2, lista = chamar("GET", f"/contas-receber?situacao=abertos&busca=Empresa X {MARCA}", token=T)
    checar("corrige o valor", st == 200 and lista["itens"][0]["valor"] == 400 and lista["totais"]["valor"] == 400,
           (st, lista))
    st, r = chamar("POST", "/contas-receber/receber",
                   {"ids": [idm], "forma": "PIX", "data": str(HOJE + timedelta(days=1))}, T)
    checar("recebimento com data no futuro é recusado", st == 400, st)
    st, r = chamar("POST", "/contas-receber/cancelar", {"ids": [idm], "motivo": "evento desmarcado"}, T)
    checar("o lançado à mão se cancela", st == 200, (st, r))
    st, res = chamar("GET", "/contas-receber/resumo", token=T)
    checar("o resumo responde com os números", st == 200 and "aberto" in res and "vencido" in res, res)
    st, rel = chamar("GET", "/exportar/contas-receber/dados", token=T)
    checar("o relatório do contas a receber sai", st == 200 and "Vencimento" in json.dumps(rel, ensure_ascii=False),
           (st, str(rel)[:200]))
finally:
    with get_cursor() as cur:
        cur.execute("DELETE FROM contas_receber WHERE cliente LIKE %s", (f"%{MARCA}%",))
        if criados_ped:
            cur.execute("DELETE FROM pedidos WHERE id = ANY(%s)", (criados_ped,))
    if not portal_antes:
        chamar("PUT", f"/unidades/{U}/parametros", {**par, "reservas_ligado": portal_antes}, T)

print(f"\n{ok} ok, {len(falhas)} falha(s)")
for f in falhas:
    print("  -", f)
sys.exit(1 if falhas else 0)
