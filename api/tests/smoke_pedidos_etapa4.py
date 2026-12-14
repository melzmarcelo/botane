"""Etapa 4 dos pedidos (219, 14/12/2026): saída para entrega, capacidade do dia e os avisos (equipe e cliente).

`docs/pedidos-os-estudo.md`, etapa 4. Serviços `pedidos.saiu/voltou`, `ordens_servico` (capacidade, avisos de OS nova e
pronta), `notificacoes_loja` (os_nova, pedido_pronto, pedidos.os_atrasada, resumo_receber) e `whatsapp` (PEDIDO_PAGO,
PEDIDO_PRONTO, PEDIDO_SAIU). ⚠️ A configuração das notificações da loja é trocada e VOLTA no `finally`.

    python tests/smoke_pedidos_etapa4.py        (API de pé na 9200)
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

from services import alertas, notificacoes_loja as nl, whatsapp  # noqa: E402

DIA = HOJE + timedelta(days=20)


def pedido(sufixo, itens=None, dia=None, hora="15:00", **extra):
    corpo = {"chave": f"smoke-e4-{sufixo}-{MARCA}", "nome": f"Cliente E4 {MARCA}", "telefone": "(47) 99120-5584",
             "canal": "WHATSAPP", "modo": "ENTREGA", "endereco": "Rua das Missões, 455",
             "para_quando": f"{dia or DIA}T{hora}:00", "condicao_pagamento": "NA_ENTREGA",
             "itens": itens or [{"nome": f"Torta E4 {sufixo} {MARCA}", "quantidade": 1, "preco_unitario": 200}], **extra}
    st, p = chamar("POST", "/pedidos", corpo, T)
    if st == 200:
        criados_ped.append(p["id"])
    return st, p


with get_cursor() as cur:
    cur.execute("SELECT * FROM loja_notificacoes WHERE id_unidade = %s", (U,))
    notif_antes = cur.fetchone()
    notif_antes = dict(notif_antes) if notif_antes else None
id_prod_cap = None
try:
    # ------------------------------------------------------------ os avisos da equipe (só e-mail, sem Meta)
    with get_cursor() as cur:
        cur.execute("""INSERT INTO loja_notificacoes (id_unidade, tipos, emails)
                       VALUES (%s, %s, %s)
                       ON CONFLICT (id_unidade) DO UPDATE SET tipos = EXCLUDED.tipos, emails = EXCLUDED.emails,
                              destinos_email = '{}'::jsonb""",
                    (U, ["os_nova", "pedido_pronto", "resumo_receber"], [f"teste-e4-{MARCA}@exemplo.com.br"]))

    st, prods = chamar("GET", "/orcamentos/produtos", token=T)
    com_preco = next((x for x in prods if x["preco"]), None)
    st, a = pedido("a", [{"id_produto": com_preco["id"], "quantidade": 10}])
    checar("pedido na entrega nasce com OS", st == 200 and a["os"] is not None, (st, a.get("os")))

    def emails(prefixo):
        with get_cursor() as cur:
            cur.execute("SELECT chave, texto FROM notificacao_emails WHERE id_unidade = %s AND chave LIKE %s",
                        (U, prefixo + "%"))
            return [dict(r) for r in cur.fetchall()]
    e = emails(f"os_nova:os{a['os']['id']}:")
    checar("a OS nova entra na fila de e-mail, com os itens", len(e) == 1 and com_preco["nome"] in e[0]["texto"]
           and "produzir em" in e[0]["texto"], e)

    # ------------------------------------------------------------ saída para entrega
    st, p = chamar("POST", f"/pedidos/{a['id']}/saiu", {"entregador": "João moto"}, T)
    checar("saiu para entrega: fase própria, quem leva e a hora", st == 200 and p["fase"] == "SAIU_PARA_ENTREGA"
           and p["entregador"] == "João moto" and p["saiu_em"] and p["saiu_por_nome"], (st, p.get("fase")))
    st, lista = chamar("GET", f"/pedidos?situacao=saiu&busca=E4 {MARCA}", token=T)
    itens_l = lista["itens"] if isinstance(lista, dict) else lista
    checar("o filtro Saiu para entrega acha", st == 200 and any(x["id"] == a["id"] for x in itens_l), str(lista)[:200])
    st, p = chamar("POST", f"/pedidos/{a['id']}/voltou", {}, T)
    checar("voltou desfaz a saída (volta a em produção)", st == 200 and p["fase"] == "EM_PRODUCAO" and not p["saiu_em"],
           (st, p.get("fase")))
    st, r = pedido("ret", modo="RETIRADA", endereco=None)
    st, r2 = chamar("POST", f"/pedidos/{r['id']}/saiu", {}, T)
    checar("pedido de retirada não sai para entrega", st == 409, (st, r2))
    st, s = pedido("sinal", condicao_pagamento="SINAL", sinal_valor=50)
    st, s2 = chamar("POST", f"/pedidos/{s['id']}/saiu", {}, T)
    checar("aguardando pagamento não sai", st == 409 and "pagamento" in s2["detail"], (st, s2))
    chamar("POST", f"/pedidos/{a['id']}/saiu", {}, T)
    st, p = chamar("POST", f"/pedidos/{a['id']}/entregar", {"forma": "PIX"}, T)
    checar("saído, o Entregue segue cobrando o restante", st == 200 and p["situacao"] == "ENTREGUE", (st, p.get("detail")))

    # ------------------------------------------------------------ pedido pronto (OS concluída)
    st, b = pedido("b", [{"id_produto": com_preco["id"], "quantidade": 5}])
    st, o = chamar("GET", f"/ordens-servico/{b['os']['id']}", token=T)
    chamar("POST", "/ordens-servico/marcar", {"ids": [i["id"] for i in o["itens"]]}, T)
    checar("OS pronta avisa a equipe (pedido pronto)", len(emails(f"pedido_pronto:pedido{b['id']}:")) == 1)

    # ------------------------------------------------------------ capacidade do dia
    id_prod_cap = com_preco["id"]
    st, r = chamar("PUT", "/ordens-servico/capacidade", {"id_produto": id_prod_cap, "quantidade": 12}, T)
    checar("define a capacidade do produto", st == 200 and "12" in r["message"], (st, r))
    st, caps = chamar("GET", "/ordens-servico/capacidade", token=T)
    checar("a capacidade aparece na lista", any(c["id_produto"] == id_prod_cap and c["quantidade"] == 12 for c in caps))
    st, pb = chamar("GET", f"/pedidos/{b['id']}", token=T)
    checar("10 (entregue não conta) + 5 = cabe: sem excesso", pb["capacidade"] == [], pb.get("capacidade"))
    st, c = pedido("c", [{"id_produto": id_prod_cap, "quantidade": 8}])
    checar("5 + 8 = 13 passa de 12: o pedido mostra o excesso", c["capacidade"]
           and c["capacidade"][0]["total"] == 13 and c["capacidade"][0]["capacidade"] == 12, c.get("capacidade"))
    st, grupos = chamar("GET", f"/ordens-servico/por-produto?de={DIA}&ate={DIA}", token=T)
    g = next((x for x in grupos if x["id_produto"] == id_prod_cap), {})
    checar("a produção por produto marca o dia que passou", g.get("capacidade") == 12
           and any(x["dia"] == str(DIA) and x["total"] == 13 for x in g.get("excessos", [])), g)
    st, r = chamar("PUT", "/ordens-servico/capacidade", {"id_produto": id_prod_cap, "quantidade": None}, T)
    st, c = chamar("GET", f"/pedidos/{c['id']}", token=T)
    checar("sem capacidade, sem limite", c["capacidade"] == [], c.get("capacidade"))

    # ------------------------------------------------------------ a receber hoje e OS atrasada (no serviço)
    with get_cursor() as cur:
        r = nl._resumo_receber(cur, U, DIA)
        checar("o resumo a receber do dia lista os pedidos com o restante", r and f"nº {c['numero']}" in r[1]
               and r[0][1] >= 1, r)
        amanha = HOJE + timedelta(days=1)
    st, d = pedido("d", dia=amanha, hora="10:00")
    with get_cursor() as cur:
        al = {x["chave"]: x for x in alertas.levantar(cur, U)}
        checar("OS com entrega amanhã e nada marcado vira alerta", "pedidos.os_atrasada" in al,
               list(al)[:20])

    # ------------------------------------------------------------ avisos ao cliente (transação desfeita)
    class Desfazer(Exception):
        pass
    try:
        with get_cursor() as cur:
            cur.execute("UPDATE unidade_whatsapps SET principal = false WHERE id_unidade = %s", (U,))
            cur.execute("""INSERT INTO unidade_whatsapps (id_unidade, rotulo, numero, principal, conectado, modo)
                           VALUES (%s, 'Teste', '(47) 90000-0001', true, true, 'simulado')""", (U,))
            for ev in ("PEDIDO_SAIU", "PEDIDO_PRONTO", "PEDIDO_PAGO"):
                cur.execute("""INSERT INTO whatsapp_avisos (id_unidade, evento, ativo) VALUES (%s, %s, true)
                               ON CONFLICT (id_unidade, evento) DO UPDATE SET ativo = true""", (U, ev))
            whatsapp.pedido_saiu(cur, U, d["id"])
            whatsapp.pedido_pronto(cur, U, d["id"])
            whatsapp.pedido_pago(cur, U, d["id"])
            whatsapp.pedido_saiu(cur, U, d["id"])
            cur.execute("SELECT evento, texto FROM whatsapp_mensagens WHERE id_pedido = %s ORDER BY id", (d["id"],))
            ms = [dict(x) for x in cur.fetchall()]
            checar("os três avisos ao cliente entram, uma vez cada", sorted(m["evento"] for m in ms)
                   == ["PEDIDO_PAGO", "PEDIDO_PRONTO", "PEDIDO_SAIU"], ms)
            checar("o texto leva o número do pedido", all(f"nº {d['numero']}" in m["texto"] for m in ms), ms)
            raise Desfazer
    except Desfazer:
        pass
    checar("os modelos novos seguem as regras da Meta (não começam nem terminam em variável)",
           all(not nl.MODELOS[k]["texto"].rstrip().endswith("}}") for k in ("os_nova", "pedido_pronto",
                                                                           "pedidos.os_atrasada", "resumo_receber"))
           and all(not whatsapp.EVENTOS[e]["texto"].rstrip().endswith("}}") for e in ("PEDIDO_PAGO", "PEDIDO_PRONTO",
                                                                                       "PEDIDO_SAIU")))
finally:
    with get_cursor() as cur:
        if criados_ped:
            cur.execute("DELETE FROM notificacao_emails WHERE id_unidade = %s AND para = %s",
                        (U, f"teste-e4-{MARCA}@exemplo.com.br"))
            cur.execute("DELETE FROM pedidos WHERE id = ANY(%s)", (criados_ped,))
        if id_prod_cap:
            cur.execute("DELETE FROM capacidade_producao WHERE id_unidade = %s AND id_produto = %s", (U, id_prod_cap))
        if notif_antes:
            cur.execute("UPDATE loja_notificacoes SET tipos = %s, emails = %s, destinos_email = %s WHERE id_unidade = %s",
                        (notif_antes["tipos"], notif_antes["emails"], json.dumps(notif_antes.get("destinos_email") or {}), U))
        else:
            cur.execute("DELETE FROM loja_notificacoes WHERE id_unidade = %s", (U,))
    if not portal_antes:
        chamar("PUT", f"/unidades/{U}/parametros", {**par, "reservas_ligado": portal_antes}, T)

print(f"\n{ok} ok, {len(falhas)} falha(s)")
for f in falhas:
    print("  -", f)
sys.exit(1 if falhas else 0)
