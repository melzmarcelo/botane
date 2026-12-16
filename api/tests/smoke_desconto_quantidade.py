"""Montagem do espaço e desconto por quantidade nos orçamentos e pedidos digitados (221, 15/12/2026).

Regra da casa: produto acima de 50 unidades tem 10% sobre a QUANTIDADE INTEIRA (melhoria #3, 16/12/2026 — antes era só
nas que passavam); entregas e bebidas não entram.

    python tests/smoke_desconto_quantidade.py

⚠️ Roda a API DENTRO do processo (TestClient, sem os agendadores): não precisa da 9200 de pé. A migração 221 tem de
já ter rodado na base local. Deixa a regra da loja como estava e apaga o que criou.
"""

import sys
import time
from datetime import datetime, timedelta

sys.path.insert(0, ".")

from fastapi.testclient import TestClient  # noqa: E402

from database import get_cursor, init_pool  # noqa: E402
from main import app  # noqa: E402

init_pool()
c = TestClient(app)
ok = 0
falhas: list[str] = []


def checar(nome, condicao, detalhe=""):
    global ok
    if condicao:
        ok += 1
        print(f"  ok   {nome}")
    else:
        falhas.append(nome)
        print(f"  FALHA {nome} {detalhe}")


def perto(a, b):
    return abs(float(a) - float(b)) < 0.005


T = c.post("/auth/login", json={"email": "admin@botane.com.br", "senha": "botane123"}).json()["access_token"]
U = (c.get("/auth/me", headers={"Authorization": f"Bearer {T}"}).json().get("unidades") or [{}])[0].get("id") or 1
H = {"Authorization": f"Bearer {T}", "X-Unidade": str(U)}
MARCA = str(time.time_ns() // 100)[-7:]
par = c.get(f"/unidades/{U}/parametros", headers=H).json()
portal_antes = par.get("reservas_ligado")
c.put(f"/unidades/{U}/parametros", json={**par, "reservas_ligado": True}, headers=H)
regra_antes = c.get("/orcamentos/regra-desconto", headers=H).json()
criados_orc, criados_ped = [], []

try:
    # Dois produtos com preço, de categorias diferentes: A entra na regra, B fica de fora (pela categoria).
    # ⚠️ A lista sem busca traz poucos: busca-se pelo nome dos produtos COM categoria, até achar dois com preço.
    with get_cursor() as cur:
        cur.execute("""SELECT id, nome, id_categoria FROM produtos
                        WHERE ativo AND id_categoria IS NOT NULL ORDER BY id DESC LIMIT 400""")
        candidatos = [dict(r) for r in cur.fetchall()]
    cat, achados = {}, []
    for x in candidatos:
        if len(achados) == 2:
            break
        if achados and x["id_categoria"] == achados[0][1]:
            continue
        lista = c.get("/orcamentos/produtos", params={"busca": x["nome"][:30]}, headers=H).json()
        y = next((p for p in lista if p["id"] == x["id"] and p["preco"]), None)
        if y:
            achados.append((y, x["id_categoria"]))
            cat[y["id"]] = x["id_categoria"]
    (A, _ca), (B, _cb) = achados
    PA, PB = A["preco"], B["preco"]

    print("1. a regra da loja")
    checar("a 221 deixou a regra da casa: 50 unidades, 10%",
           perto(regra_antes["a_partir_de"], 50) and perto(regra_antes["percentual"], 10), regra_antes)
    st = c.put("/orcamentos/regra-desconto", headers=H,
               json={"ativo": True, "a_partir_de": 50, "percentual": 10, "categorias_excluidas": [cat[B["id"]]]})
    checar("o gerente salva a regra com a categoria de B de fora", st.status_code == 200, st.text)
    st = c.put("/orcamentos/regra-desconto", headers=H,
               json={"ativo": True, "a_partir_de": 50, "percentual": 10, "categorias_excluidas": [999999]})
    checar("categoria que não existe é recusada", st.status_code == 400, st.status_code)

    def previa(itens, **extra):
        r = c.post("/orcamentos/previa-totais", headers=H, json={"itens": itens, **extra})
        return r.json() if r.status_code == 200 else {"erro": r.status_code, "texto": r.text}

    print("2. o cálculo")
    p = previa([{"id_produto": A["id"], "quantidade": 80}])
    checar("80 de A: desconto nas 80 (a quantidade inteira)", perto(p["desconto_quantidade"], round(80 * PA * 0.10, 2)), p)
    p = previa([{"id_produto": A["id"], "quantidade": 50}])
    checar("exatamente 50: sem desconto", perto(p["desconto_quantidade"], 0), p)
    p = previa([{"id_produto": A["id"], "quantidade": 40}, {"id_produto": A["id"], "quantidade": 20}])
    checar("o mesmo produto em duas linhas soma (40 + 20 → 60 com desconto)",
           perto(p["desconto_quantidade"], round(60 * PA * 0.10, 2)), p)
    p = previa([{"id_produto": A["id"], "quantidade": 51}])
    checar("51 (limite 50): desconto nos 51, não em 1", perto(p["desconto_quantidade"], round(51 * PA * 0.10, 2)), p)
    p = previa([{"id_produto": B["id"], "quantidade": 100}])
    checar("categoria de fora (bebida) não ganha desconto", perto(p["desconto_quantidade"], 0), p)
    p = previa([{"nome": f"Mini quiche {MARCA}", "quantidade": 70, "preco_unitario": 5}])
    checar("item livre entra (70 × 5 × 10% = 35)", perto(p["desconto_quantidade"], 35), p)
    p = previa([{"id_produto": A["id"], "quantidade": 80}], aplicar_desconto_quantidade=False)
    checar("a caixinha desligada tira o desconto deste caso", perto(p["desconto_quantidade"], 0), p)
    p = previa([{"id_produto": A["id"], "quantidade": 80}], taxa_entrega=20, taxa_montagem=150, desconto=5)
    esperado = round(80 * PA + 20 + 150 - round(80 * PA * 0.10, 2) - 5, 2)
    checar("total = itens + entrega + montagem − desconto por quantidade − desconto",
           perto(p["total"], esperado) and perto(p["taxa_montagem"], 150), (p.get("total"), esperado))
    checar("entrega e montagem não entram no desconto",
           perto(p["desconto_quantidade"], round(80 * PA * 0.10, 2)), p)

    print("3. o orçamento grava, mostra e vira pedido")
    corpo = {"chave": f"smoke-dq-{MARCA}", "nome": f"Cliente DQ {MARCA}", "telefone": "(47) 99120-5501",
             "canal": "WHATSAPP", "modo": "ENTREGA", "endereco": "Rua Teste, 10",
             "para_quando": (datetime.now() + timedelta(days=4)).replace(hour=16, minute=0, second=0,
                                                                        microsecond=0).isoformat(),
             "versao": {"itens": [{"id_produto": A["id"], "quantidade": 80}], "taxa_entrega": 20,
                        "taxa_montagem": 150, "condicao_pagamento": "NA_ENTREGA"}}
    r = c.post("/orcamentos", headers=H, json=corpo)
    o = r.json()
    checar("cria o orçamento", r.status_code == 200 and o.get("id"), r.text)
    criados_orc.append(o["id"])
    a = o["atual"]
    checar("a versão guarda montagem e desconto por quantidade",
           perto(a["taxa_montagem"], 150) and perto(a["desconto_quantidade"], round(80 * PA * 0.10, 2))
           and a["aplicar_desconto_quantidade"] is True, a)
    total_orc = round(80 * PA + 20 + 150 - round(80 * PA * 0.10, 2), 2)
    checar("o total do orçamento fecha", perto(a["total"], total_orc), (a["total"], total_orc))
    pdf = c.get(f"/orcamentos/{o['id']}/pdf", headers=H)
    checar("o PDF sai", pdf.status_code == 200 and pdf.content.startswith(b"%PDF"), pdf.status_code)
    r = c.post(f"/orcamentos/{o['id']}/aprovar", headers=H, json={"observacao": ""})
    ap = r.json()
    checar("aprova", r.status_code == 200 and ap.get("pedido"), r.text[:300])
    id_ped = (ap.get("pedido") or {}).get("id")
    if id_ped:
        criados_ped.append(id_ped)
        ped = c.get(f"/pedidos/{id_ped}", headers=H).json()
        checar("o pedido herda montagem e desconto por quantidade",
               perto(ped.get("taxa_montagem", 0), 150)
               and perto(ped.get("desconto_quantidade", 0), round(80 * PA * 0.10, 2)), ped)
        checar("e o mesmo total", perto(ped["total"], total_orc), (ped["total"], total_orc))
        with get_cursor() as cur:
            cur.execute("SELECT coalesce(sum(valor), 0) AS v FROM contas_receber WHERE id_pedido = %s "
                        "AND situacao <> 'CANCELADO'", (id_ped,))
            checar("os títulos a receber somam o total", perto(cur.fetchone()["v"], total_orc))

    print("4. o pedido digitado")
    quando = (datetime.now() + timedelta(days=3)).replace(hour=15, minute=0, second=0, microsecond=0).isoformat()
    r = c.post("/pedidos", headers=H, json={
        "chave": f"smoke-dq-ped-{MARCA}", "nome": f"Cliente DQ {MARCA}", "canal": "BALCAO", "modo": "RETIRADA",
        "endereco": "", "telefone": "", "para_quando": quando,
        "itens": [{"id_produto": A["id"], "quantidade": 60}, {"id_produto": B["id"], "quantidade": 60}],
        "taxa_montagem": 80, "condicao_pagamento": "NA_ENTREGA"})
    d = r.json()
    checar("digita o pedido", r.status_code == 200 and d.get("id"), r.text[:300])
    if d.get("id"):
        criados_ped.append(d["id"])
        ped = c.get(f"/pedidos/{d['id']}", headers=H).json()
        dq = round(60 * PA * 0.10, 2)
        checar("só A ganha (B é da categoria de fora)", perto(ped.get("desconto_quantidade", 0), dq), ped)
        checar("total com a montagem", perto(ped["total"], round(60 * PA + 60 * PB + 80 - dq, 2)), ped["total"])

    print("5. meio Outro com descrição, data na aprovação e no pedido (15/12/2026)")
    base_q = (datetime.now() + timedelta(days=5)).replace(hour=10, minute=0, second=0, microsecond=0)
    corpo = {"chave": f"smoke-dq-outro-{MARCA}", "nome": f"Cliente Outro {MARCA}", "telefone": "(47) 99120-5502",
             "canal": "WHATSAPP", "modo": "RETIRADA", "endereco": "", "para_quando": base_q.isoformat(),
             "versao": {"itens": [{"id_produto": A["id"], "quantidade": 2}], "condicao_pagamento": "NA_ENTREGA",
                        "meio_pagamento": "OUTRO", "meio_pagamento_descricao": "Vale-refeição"}}
    r = c.post("/orcamentos", headers=H, json=corpo)
    o5 = r.json()
    checar("orçamento com meio Outro e descrição", r.status_code == 200
           and o5["atual"]["meio_pagamento"] == "OUTRO"
           and o5["atual"]["meio_pagamento_descricao"] == "Vale-refeição", r.text[:300])
    criados_orc.append(o5["id"])
    pdf = c.get(f"/orcamentos/{o5['id']}/pdf", headers=H)
    try:
        import io
        from pypdf import PdfReader
        txt = " ".join(pg.extract_text() for pg in PdfReader(io.BytesIO(pdf.content)).pages)
        checar("PDF sem a frase 'Para aprovar' e com a descrição do meio",
               "Para aprovar" not in txt and "Vale-refei" in txt, txt[-400:])
    except ImportError:
        checar("PDF sai (sem pypdf para ler o texto)", pdf.status_code == 200)
    nova = base_q + timedelta(days=2, hours=3)
    r = c.post(f"/orcamentos/{o5['id']}/aprovar", headers=H, json={"observacao": "", "para_quando": nova.isoformat()})
    ap = r.json()
    checar("aprova com a data trocada na aprovação", r.status_code == 200 and ap.get("pedido"), r.text[:300])
    id5 = (ap.get("pedido") or {}).get("id")
    if id5:
        criados_ped.append(id5)
        ped = c.get(f"/pedidos/{id5}", headers=H).json()
        checar("o pedido nasce com a data da aprovação",
               datetime.fromisoformat(ped["para_quando"]).replace(tzinfo=None) == nova, ped["para_quando"])
        checar("e com o meio Outro e a descrição",
               ped.get("meio_pagamento") == "OUTRO" and ped.get("meio_pagamento_descricao") == "Vale-refeição", ped)
        outra = nova + timedelta(days=1)
        r = c.post(f"/pedidos/{id5}/data", headers=H, json={"para_quando": outra.isoformat()})
        checar("troca a data no pedido", r.status_code == 200
               and datetime.fromisoformat(r.json()["para_quando"]).replace(tzinfo=None) == outra, r.text[:300])
        with get_cursor() as cur:
            cur.execute("SELECT vencimento FROM contas_receber WHERE id_pedido = %s AND situacao = 'ABERTO'", (id5,))
            vs = [x["vencimento"] for x in cur.fetchall()]
            cur.execute("SELECT produzir_em FROM ordens_servico WHERE id_pedido = %s", (id5,))
            os_ = cur.fetchone()
        checar("o vencimento do que se paga na entrega acompanha", vs and all(v == outra.date() for v in vs), vs)
        checar("a OS acompanha (se existe)", not os_ or os_["produzir_em"] == outra.date(), os_)
        r = c.post(f"/pedidos/{id5}/data", headers=H, json={"para_quando": None})
        checar("data vazia é recusada", r.status_code == 422, r.status_code)
        h = c.get(f"/pedidos/{id5}", headers=H).json()["historico"]
        checar("o histórico registra a troca", any(x["acao"] == "DATA" for x in h), [x["acao"] for x in h])

    print("6. cliente: nome livre ou da base, no mesmo campo (15/12/2026)")
    with get_cursor() as cur:
        cur.execute("SELECT id, nome, telefone FROM reserva_clientes WHERE length(nome) >= 4 ORDER BY id LIMIT 1")
        cli = cur.fetchone()
    if cli:
        r = c.get("/orcamentos/clientes", params={"busca": cli["nome"][:12]}, headers=H)
        checar("acha o cliente pelo nome", r.status_code == 200 and any(x["id"] == cli["id"] for x in r.json()), r.text[:200])
        r = c.get("/orcamentos/clientes", params={"busca": cli["telefone"][-6:]}, headers=H)
        checar("acha o cliente pelo telefone", r.status_code == 200 and any(x["id"] == cli["id"] for x in r.json()), r.text[:200])
        r = c.get("/orcamentos/clientes", params={"busca": "x"}, headers=H)
        checar("uma letra só não busca", r.status_code == 200 and r.json() == [], r.text[:100])
        corpo = {"chave": f"smoke-dq-cli-{MARCA}", "nome": cli["nome"], "telefone": "", "id_cliente": cli["id"],
                 "canal": "WHATSAPP", "modo": "RETIRADA", "endereco": "",
                 "versao": {"itens": [{"id_produto": A["id"], "quantidade": 1}], "condicao_pagamento": "NA_ENTREGA"}}
        r = c.post("/orcamentos", headers=H, json=corpo)
        o6 = r.json()
        checar("o orçamento guarda o cliente escolhido (mesmo sem telefone)",
               r.status_code == 200 and o6.get("id_cliente") == cli["id"], r.text[:200])
        if o6.get("id"):
            criados_orc.append(o6["id"])
            r = c.put(f"/orcamentos/{o6['id']}", headers=H,
                      json={**corpo, "nome": f"Nome livre {MARCA}", "id_cliente": None})
            checar("desligar volta a ser nome livre", r.status_code == 200 and r.json().get("id_cliente") is None,
                   r.text[:200])

    print("7. itens por lista no orçamento e no pedido (15/12/2026)")
    r = c.post("/orcamentos/interpretar", headers=H, json={"texto": f"3 {A['nome']}", "usar_ia": False})
    li = (r.json().get("linhas") or [{}])[0] if r.status_code == 200 else {}
    checar("lê a lista sobre os produtos que se vendem", r.status_code == 200
           and li.get("id_produto") == A["id"] and str(li.get("quantidade")).startswith("3"),
           r.text[:300])
    r = c.get(f"/orcamentos/produto/{A['id']}", headers=H)
    checar("o produto da linha vem com o preço da loja", r.status_code == 200 and perto(r.json()["preco"], PA), r.text[:200])
finally:
    with get_cursor() as cur:
        if criados_ped:
            cur.execute("UPDATE orcamentos SET id_pedido = NULL WHERE id_pedido = ANY(%s)", (criados_ped,))
            cur.execute("DELETE FROM pedidos WHERE id = ANY(%s)", (criados_ped,))
        if criados_orc:
            cur.execute("DELETE FROM orcamentos WHERE id = ANY(%s)", (criados_orc,))
    c.put("/orcamentos/regra-desconto", headers=H, json={k: regra_antes[k] for k in
                                                         ("ativo", "a_partir_de", "percentual", "categorias_excluidas")})
    if not portal_antes:
        c.put(f"/unidades/{U}/parametros", json={**par, "reservas_ligado": portal_antes}, headers=H)

print(f"\n{ok} ok, {len(falhas)} falha(s)")
for f in falhas:
    print("  -", f)
sys.exit(1 if falhas else 0)
