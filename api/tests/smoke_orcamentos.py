"""Orçamentos (versões, PDF, aprovar → pedido) e o pedido digitado pela casa (215, 14/12/2026).

Decisões do dono em `docs/pedidos-os-estudo.md`. `services/orcamentos.py` e `services/pedidos_casa.py`.

    python tests/smoke_orcamentos.py        (API de pé na 9200)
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
criados_orc, criados_ped = [], []

try:
    # ------------------------------------------------------------ produtos para escolher
    st, prods = chamar("GET", "/orcamentos/produtos", token=T)
    checar("lista produtos com preço para o orçamento", st == 200 and isinstance(prods, list) and prods, st)
    com_preco = next((p for p in prods if p["preco"]), None)
    checar("há produto com preço da loja", com_preco is not None)
    P = com_preco["preco"]
    st, busca = chamar("GET", "/orcamentos/produtos?busca=" + com_preco["nome"][:6], token=T)
    checar("a busca acha pelo nome", st == 200 and any(p["id"] == com_preco["id"] for p in busca))

    # ------------------------------------------------------------ criar
    def versao(**extra):
        return {"itens": [{"id_produto": com_preco["id"], "quantidade": 3},
                          {"nome": f"Bolo temático {MARCA}", "quantidade": 1, "preco_unitario": 150,
                           "observacao": "escrita Feliz 60"}],
                "taxa_entrega": 15, "desconto": 5, "condicao_pagamento": "SINAL", "sinal_valor": 50,
                "meio_pagamento": "PIX", "validade": str(HOJE + timedelta(days=7)), **extra}

    corpo = {"chave": f"smoke-orc-{MARCA}", "nome": f"Cliente Orçamento {MARCA}", "telefone": "(47) 99120-5584",
             "ocasiao": "Aniversário de 60 anos", "canal": "WHATSAPP", "modo": "ENTREGA",
             "endereco": "Rua Teste, 300", "versao": versao()}
    st, o = chamar("POST", "/orcamentos", corpo, T)
    checar("cria o orçamento", st == 200 and o.get("id"), (st, o))
    criados_orc.append(o["id"])
    total = round(3 * P + 150 + 15 - 5, 2)
    checar("nasce RASCUNHO na versão 1", o["situacao"] == "RASCUNHO" and o["versao_atual"] == 1)
    checar("total = itens + taxa − desconto (preço do servidor)", abs(o["atual"]["total"] - total) < 0.005,
           (o["atual"]["total"], total))
    checar("item livre gravado sem produto", any(i["livre"] and i["preco_unitario"] == 150 for i in o["atual"]["itens"]))
    checar("telefone guardado só com dígitos", o["telefone"] == "47991205584", o["telefone"])
    st, o2 = chamar("POST", "/orcamentos", corpo, T)
    checar("o toque duplo devolve o mesmo orçamento", st == 200 and o2["id"] == o["id"])

    # ------------------------------------------------------------ recusas de dado
    ruim = {**corpo, "chave": f"smoke-orc-r1-{MARCA}",
            "versao": {**versao(), "itens": [{"nome": "Sem preço", "quantidade": 1}]}}
    st, _ = chamar("POST", "/orcamentos", ruim, T)
    checar("item livre sem preço é recusado", st == 400, st)
    st, _ = chamar("POST", "/orcamentos", {**corpo, "chave": f"smoke-orc-r2-{MARCA}",
                                           "versao": versao(sinal_valor=99999)}, T)
    checar("sinal maior que o total é recusado", st == 400, st)
    st, _ = chamar("POST", "/orcamentos", {**corpo, "chave": f"smoke-orc-r3-{MARCA}",
                                           "versao": versao(condicao_pagamento="FATURADO", sinal_valor=None)}, T)
    checar("faturado sem vencimento é recusado", st == 400, st)
    st, _ = chamar("POST", "/orcamentos", {**corpo, "chave": f"smoke-orc-r4-{MARCA}",
                                           "versao": versao(desconto=99999)}, T)
    checar("desconto maior que o pedido é recusado", st == 400, st)

    # ------------------------------------------------------------ editar e versões
    alt = {k: corpo[k] for k in ("nome", "telefone", "ocasiao", "canal", "modo", "endereco")}
    st, o = chamar("PUT", f"/orcamentos/{o['id']}", {**alt, "versao": versao(desconto=0)}, T)
    checar("rascunho editado fica na versão 1", st == 200 and len(o["versoes"]) == 1
           and o["atual"]["desconto"] == 0, (st, o.get("versoes") and len(o["versoes"])))
    st, o = chamar("POST", f"/orcamentos/{o['id']}/enviado", None, T)
    checar("marcado como enviado", st == 200 and o["situacao"] == "ENVIADO" and o["atual"]["enviada_em"])
    v2 = versao(nota="Incluiu 2 a mais", desconto=0)
    v2["itens"][0]["quantidade"] = 5
    st, o = chamar("PUT", f"/orcamentos/{o['id']}", {**alt, "versao": v2}, T)
    checar("editar depois de enviado cria a versão 2", st == 200 and o["versao_atual"] == 2
           and o["situacao"] == "AJUSTE" and len(o["versoes"]) == 2, (st, o.get("versao_atual")))
    v1 = next(v for v in o["versoes"] if v["versao"] == 1)
    checar("a versão 1 enviada continua como foi", v1["itens"][0]["quantidade"] == 3 and v1["enviada_em"])
    checar("a nota da versão nova fica gravada", o["atual"]["nota"] == "Incluiu 2 a mais")
    st, b1 = chamar("GET", f"/orcamentos/{o['id']}/pdf?versao=1", token=T)
    st2, b2 = chamar("GET", f"/orcamentos/{o['id']}/pdf", token=T)
    checar("PDF da versão 1 e da atual", st == 200 and st2 == 200 and b1[:4] == b"%PDF" and b2[:4] == b"%PDF"
           and b1 != b2)

    # ------------------------------------------------------------ aprovar → pedido
    st, r = chamar("POST", f"/orcamentos/{o['id']}/aprovar", {}, T)
    checar("sem data não aprova", st == 400 and "dia" in str(r.get("detail", "")), (st, r))
    quando = datetime.combine(HOJE + timedelta(days=3), datetime.min.time()).replace(hour=17)
    st, o = chamar("PUT", f"/orcamentos/{o['id']}", {**alt, "para_quando": quando.isoformat(), "versao": v2}, T)
    checar("a data entra na versão em ajuste (sem criar outra)", st == 200 and o["versao_atual"] == 2)
    st, o = chamar("POST", f"/orcamentos/{o['id']}/aprovar", {"observacao": "aprovado pelo WhatsApp"}, T)
    checar("aprovado vira pedido", st == 200 and o["situacao"] == "APROVADO" and o["pedido"], (st, o))
    criados_ped.append(o["pedido"]["id"])
    st, p = chamar("GET", f"/pedidos/{o['pedido']['id']}", token=T)
    checar("o pedido nasce CONFIRMADO, origem orçamento",
           st == 200 and p["situacao"] == "CONFIRMADO" and p["origem"] == "ORCAMENTO", (st, p.get("situacao")))
    checar("com o total e a condição da versão aprovada", abs(p["total"] - o["atual"]["total"]) < 0.005
           and p["condicao_pagamento"] == "SINAL" and p["sinal_valor"] == 50)
    checar("com o item livre", any(i["id_produto"] is None and i["nome"].startswith("Bolo") for i in p["itens"]))
    checar("rótulo do pagamento é a condição", p["pagamento_rotulo"] == "Sinal + restante na entrega",
           p["pagamento_rotulo"])
    checar("histórico diz de onde veio", p["historico"][0]["detalhe"]["orcamento"] == o["id"])
    st, o3 = chamar("POST", f"/orcamentos/{o['id']}/aprovar", {}, T)
    checar("aprovar de novo devolve o mesmo pedido", st == 200 and o3["pedido"]["id"] == o["pedido"]["id"])
    st, _ = chamar("PUT", f"/orcamentos/{o['id']}", {**alt, "versao": v2}, T)
    checar("aprovado não se edita", st == 409, st)

    # ------------------------------------------------------------ recusar, reabrir, vencido
    st, r = chamar("POST", "/orcamentos", {**corpo, "chave": f"smoke-orc-b-{MARCA}"}, T)
    criados_orc.append(r["id"])
    st, r = chamar("POST", f"/orcamentos/{r['id']}/recusar", {"motivo": "preço"}, T)
    checar("recusado com motivo", st == 200 and r["situacao"] == "RECUSADO" and r["motivo"] == "preço")
    st, r = chamar("POST", f"/orcamentos/{r['id']}/reabrir", None, T)
    checar("reaberto volta para ajuste", st == 200 and r["situacao"] == "AJUSTE")

    st, r = chamar("POST", "/orcamentos", {**corpo, "chave": f"smoke-orc-c-{MARCA}",
                                           "para_quando": quando.isoformat(),
                                           "versao": versao(validade=str(HOJE - timedelta(days=1)))}, T)
    criados_orc.append(r["id"])
    chamar("POST", f"/orcamentos/{r['id']}/enviado", None, T)
    st, lista = chamar("GET", f"/orcamentos?situacao=todos&busca={MARCA}", token=T)
    venc = next((x for x in lista if x["id"] == r["id"]), {})
    checar("enviado com validade passada aparece VENCIDO", venc.get("situacao") == "VENCIDO", venc.get("situacao"))
    st, _ = chamar("POST", f"/orcamentos/{r['id']}/aprovar", {}, T)
    checar("vencido não aprova sem nova versão", st == 409, st)
    checar("a lista acha os três pela busca", len(lista) == 3, len(lista))

    # ------------------------------------------------------------ pedido digitado
    dig = {"chave": f"smoke-ped-{MARCA}", "nome": f"Empresa Faturada {MARCA}", "telefone": "",
           "canal": "TELEFONE", "modo": "ENTREGA", "para_quando": quando.isoformat(),
           "itens": [{"id_produto": com_preco["id"], "quantidade": 10}],
           "condicao_pagamento": "FATURADO", "faturado_vencimento": str(HOJE + timedelta(days=30)),
           "meio_pagamento": "BOLETO"}
    st, _ = chamar("POST", "/pedidos", dig, T)
    checar("entrega sem endereço é recusada", st == 400, st)
    dig["endereco"] = "Rua da Empresa, 10"
    st, p = chamar("POST", "/pedidos", dig, T)
    checar("pedido digitado salvo", st == 200 and p.get("id"), (st, p))
    criados_ped.append(p["id"])
    checar("nasce CONFIRMADO, origem casa, faturado", p["situacao"] == "CONFIRMADO" and p["origem"] == "CASA"
           and p["condicao_pagamento"] == "FATURADO" and p["pagamento_rotulo"] == "Faturado")
    checar("total pelo preço do servidor", abs(p["total"] - round(10 * P, 2)) < 0.005)
    st, p2 = chamar("POST", "/pedidos", dig, T)
    checar("o toque duplo devolve o mesmo pedido", st == 200 and p2["id"] == p["id"])
    st, lista = chamar("GET", f"/pedidos?situacao=todos&busca=Faturada {MARCA}", token=T)
    checar("o pedido digitado aparece na lista", st == 200 and any(x["id"] == p["id"] for x in lista))
    st, _ = chamar("POST", "/pedidos", {**dig, "chave": f"smoke-ped-b-{MARCA}",
                                        "faturado_vencimento": str(HOJE - timedelta(days=1))}, T)
    checar("faturado vencido no passado é recusado", st == 400, st)
    st, pdf = chamar("GET", f"/pedidos/{p['id']}/pdf", token=T)
    checar("o PDF do pedido digitado sai", st == 200 and pdf[:4] == b"%PDF")
finally:
    with get_cursor() as cur:
        if criados_ped:
            cur.execute("UPDATE orcamentos SET id_pedido = NULL WHERE id_pedido = ANY(%s)", (criados_ped,))
            cur.execute("DELETE FROM pedidos WHERE id = ANY(%s)", (criados_ped,))
        if criados_orc:
            cur.execute("DELETE FROM orcamentos WHERE id = ANY(%s)", (criados_orc,))
    if not portal_antes:
        chamar("PUT", f"/unidades/{U}/parametros", {**par, "reservas_ligado": portal_antes}, T)

print(f"\n{ok} ok, {len(falhas)} falha(s)")
for f in falhas:
    print("  -", f)
sys.exit(1 if falhas else 0)
