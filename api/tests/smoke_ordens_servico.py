"""Ordens de serviço dos pedidos (218, etapa 3 do estudo de pedidos, 14/12/2026).

Decisões do dono em `docs/pedidos-os-estudo.md`: a OS nasce com o pagamento (2: já no sinal), uma por pedido com
blocos por setor (4), só checklist (5), impressão sem valores (11). `services/ordens_servico.py`.

    python tests/smoke_ordens_servico.py        (API de pé na 9200)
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


def pedido(sufixo, itens=None, **extra):
    corpo = {"chave": f"smoke-os-{sufixo}-{MARCA}", "nome": f"Cliente OS {MARCA}", "telefone": "(47) 99120-5584",
             "canal": "WHATSAPP", "modo": "ENTREGA", "endereco": "Rua das Missões, 455",
             "para_quando": f"{HOJE + timedelta(days=3)}T15:00:00",
             "itens": itens or [{"nome": f"Torta OS {sufixo} {MARCA}", "quantidade": 1, "preco_unitario": 200}], **extra}
    st, p = chamar("POST", "/pedidos", corpo, T)
    if st == 200:
        criados_ped.append(p["id"])
    return st, p


try:
    # ------------------------------------------------------------ nasce com o pagamento
    st, prods = chamar("GET", "/orcamentos/produtos", token=T)
    com_preco = next((x for x in prods if x["preco"]), None)
    checar("há produto com preço para o teste", com_preco is not None)
    itens = [{"id_produto": com_preco["id"], "quantidade": 10},
             {"nome": f"Bolo temático {MARCA}", "quantidade": 1, "preco_unitario": 150, "observacao": "Feliz 60"}]
    st, p = pedido("sinal", itens, condicao_pagamento="SINAL", sinal_valor=50, meio_pagamento="PIX")
    checar("pedido com sinal salvo", st == 200, (st, p))
    checar("aguardando pagamento: ainda sem OS", p["os"] is None and p["fase"] == "AGUARDANDO_PAGAMENTO", p.get("os"))
    st, r = chamar("POST", f"/pedidos/{p['id']}/os", {}, T)
    checar("gerar a OS à mão é recusado enquanto aguarda pagamento", st == 409 and "aguardando pagamento" in r["detail"], (st, r))
    st, p = chamar("POST", f"/pedidos/{p['id']}/receber", {"forma": "PIX"}, T)
    checar("recebido o sinal, a OS nasce sozinha", st == 200 and p["os"] and p["os"]["situacao"] == "ABERTA", p.get("os"))
    checar("e o pedido fica em produção", p["fase"] == "EM_PRODUCAO", p["fase"])
    id_os = p["os"]["id"]
    st, o = chamar("GET", f"/ordens-servico/{id_os}", token=T)
    checar("a OS tem o número do pedido e as linhas + separação", st == 200 and o["numero"] == p["numero"]
           and len([i for i in o["itens"] if i["tipo"] == "ITEM"]) == 2 and any(i["tipo"] == "SEPARACAO" for i in o["itens"]), o)
    checar("o produto do cadastro tem setor; o item livre cai em Outros",
           any(i["nome"] == f"Bolo temático {MARCA}" and i["setor"] == "Outros" for i in o["itens"]), o["itens"])
    checar("produzir em = o dia da entrega", o["produzir_em"] == str(HOJE + timedelta(days=3)), o["produzir_em"])
    checar("o pagamento na OS é situação, sem valor", o["pagamento"]["titulo"] == "RECEBER"
           and "restante na entrega" in o["pagamento"]["detalhe"] and "sinal já pago" in o["pagamento"]["detalhe"]
           and "R$" not in json.dumps(o["pagamento"]), o["pagamento"])
    st, p2 = chamar("POST", f"/pedidos/{p['id']}/os", {}, T)
    checar("gerar de novo devolve a mesma OS (uma por pedido)", st == 200 and p2["id"] == id_os, (st, p2))

    # ------------------------------------------------------------ impressão sem valores
    st, pdf = chamar("GET", f"/ordens-servico/{id_os}/pdf", token=T)
    checar("o PDF da OS sai", st == 200 and pdf[:4] == b"%PDF", st)
    try:
        from pypdf import PdfReader
        import io
        texto = "".join(pg.extract_text() for pg in PdfReader(io.BytesIO(pdf)).pages)
        checar("o PDF não tem valor monetário (decisão 11)", "R$" not in texto and "150,00" not in texto, texto[:300])
        junto = " ".join(texto.split())
        checar("e tem o cliente, os itens e as assinaturas", f"Cliente OS {MARCA}" in junto and "Bolo temático" in junto
               and "CONFERIDO POR" in junto and "Feliz 60" in junto, junto[-400:])
    except ImportError:
        checar("(pypdf ausente: texto do PDF não conferido)", True)
    setor = next((i["id_setor"] for i in o["itens"] if i["id_setor"]), None)
    if setor:
        st, pdf2 = chamar("GET", f"/ordens-servico/{id_os}/pdf?id_setor={setor}", token=T)
        checar("a folha de um setor sai", st == 200 and pdf2[:4] == b"%PDF", st)

    # ------------------------------------------------------------ cronograma e checklist
    st, p3 = pedido("entrega", [{"id_produto": com_preco["id"], "quantidade": 5}], condicao_pagamento="NA_ENTREGA")
    checar("tudo na entrega: a OS nasce com o pedido", st == 200 and p3["os"] and p3["fase"] == "EM_PRODUCAO", p3.get("os"))
    dia = str(HOJE + timedelta(days=3))
    st, lista = chamar("GET", f"/ordens-servico?de={dia}&ate={dia}&busca=OS {MARCA}", token=T)
    checar("o calendário lista as duas OS do dia", st == 200 and len([x for x in lista if x["cliente"] == f"Cliente OS {MARCA}"]) == 2, (st, lista))
    st, grupos = chamar("GET", f"/ordens-servico/por-produto?de={dia}&ate={dia}", token=T)
    g = next((x for x in grupos if x["id_produto"] == com_preco["id"]), None)
    nossas = [l for l in (g or {}).get("linhas", []) if l["cliente"] == f"Cliente OS {MARCA}"]
    checar("por produto: o mesmo produto de duas OS soma numa linha (10 + 5)", g and len(nossas) == 2
           and sum(l["quantidade"] for l in nossas) == 15, g)
    st, r = chamar("POST", "/ordens-servico/marcar", {"ids": [l["id"] for l in nossas]}, T)
    checar("marcar a linha do produto marca as duas OS", st == 200, (st, r))
    st, o3 = chamar("GET", f"/ordens-servico/{p3['os']['id']}", token=T)
    sep3 = next(i for i in o3["itens"] if i["tipo"] == "SEPARACAO")
    checar("a OS de um item só ainda espera a separação", o3["situacao"] == "ABERTA", o3["situacao"])
    st, r = chamar("POST", "/ordens-servico/marcar", {"ids": [sep3["id"]]}, T)
    st, p3 = chamar("GET", f"/pedidos/{p3['id']}", token=T)
    checar("tudo marcado: OS pronta e pedido aguardando entrega", p3["os"]["situacao"] == "PRONTA"
           and p3["fase"] == "AGUARDANDO_ENTREGA" and "pronta" in r["message"], (p3["os"], r))
    st, lista = chamar("GET", f"/pedidos?situacao=aguardando_entrega&busca=OS {MARCA}", token=T)
    checar("o filtro Aguardando entrega acha", st == 200 and any(x["id"] == p3["id"] for x in lista))
    st, r = chamar("POST", "/ordens-servico/marcar", {"ids": [sep3["id"]], "feito": False}, T)
    st, p3 = chamar("GET", f"/pedidos/{p3['id']}", token=T)
    checar("desmarcar reabre a OS (volta a em produção)", p3["os"]["situacao"] == "ABERTA" and p3["fase"] == "EM_PRODUCAO")
    st, o = chamar("PUT", f"/ordens-servico/{id_os}", {"produzir_em": str(HOJE + timedelta(days=2)),
                                                      "observacao": "adiantar a torta"}, T)
    checar("muda o dia de produzir", st == 200 and o["produzir_em"] == str(HOJE + timedelta(days=2)), (st, o))
    checar("o histórico do pedido registra a OS", any(h["acao"] == "OS_GERADA" for h in p3["historico"]))

    # ------------------------------------------------------------ cancelar e mesa
    st, p4 = chamar("POST", f"/pedidos/{p3['id']}/cancelar", {"motivo": "cliente desistiu"}, T)
    checar("cancelar o pedido cancela a OS", st == 200 and p4["os"]["situacao"] == "CANCELADA", p4.get("os"))
    st, r = chamar("POST", "/ordens-servico/marcar", {"ids": [sep3["id"]]}, T)
    checar("OS cancelada não se marca", st == 409, st)
    st, p5 = pedido("lib", condicao_pagamento="SINAL", sinal_valor=40)
    st, p5 = chamar("POST", f"/pedidos/{p5['id']}/liberar", {"motivo": "cliente de confiança"}, T)
    checar("liberado pelo gerente, a OS nasce", st == 200 and p5["os"] is not None, p5.get("os"))
    st, rel = chamar("GET", "/exportar/producao-pedidos/dados", token=T)
    checar("o relatório de produção por produto sai", st == 200 and "Produto" in json.dumps(rel, ensure_ascii=False),
           (st, str(rel)[:200]))
finally:
    with get_cursor() as cur:
        if criados_ped:
            cur.execute("DELETE FROM pedidos WHERE id = ANY(%s)", (criados_ped,))
    if not portal_antes:
        chamar("PUT", f"/unidades/{U}/parametros", {**par, "reservas_ligado": portal_antes}, T)

print(f"\n{ok} ok, {len(falhas)} falha(s)")
for f in falhas:
    print("  -", f)
sys.exit(1 if falhas else 0)
