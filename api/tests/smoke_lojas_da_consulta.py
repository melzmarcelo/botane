"""Ver outra loja ou a rede sem trocar o seletor (09/12/2026, pedido do dono).

    python tests/smoke_lojas_da_consulta.py      (API na 9200 de pé)

🔑 `seguranca.lojas_da_consulta` (o `?lojas=`) e a primeira tela que o usa: Portal de Clientes ▸ App ▸ Métricas.
Cria uma filial de teste (desativada no fim, como as outras suítes) e grava visitas ao app numa data ANTIGA
(janeiro de 2020) — assim a janela só tem as visitas desta suíte, qualquer que seja a base.
"""
import atexit
import json
import os
import sys
import urllib.error
import urllib.request
import uuid

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from database import get_cursor  # noqa: E402
from fastapi import HTTPException  # noqa: E402
from seguranca import Contexto, lojas_da_consulta  # noqa: E402

API = os.environ.get("BOTANE_API", "http://127.0.0.1:9200")
MATRIZ = 1
PREFIXO = "Filial lojas da consulta"
JANELA = "inicio=2020-01-01&fim=2020-01-31"
ok = 0
falhas: list[str] = []
SESSOES: list[str] = []
CLIENTES: list[int] = []
LIMPAR: list[tuple[str, int]] = []


def checar(nome, cond, detalhe=""):
    global ok
    if cond:
        ok += 1
        print(f"  ok   {nome}")
    else:
        falhas.append(nome)
        print(f"  FALHA {nome} {detalhe}")


def chamar(metodo, caminho, corpo=None, token=None, unidade=MATRIZ):
    req = urllib.request.Request(API + caminho, method=metodo,
                                 data=json.dumps(corpo).encode() if corpo is not None else None,
                                 headers={"Content-Type": "application/json", "X-Unidade": str(unidade),
                                          **({"Authorization": f"Bearer {token}"} if token else {})})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            corpo_r = r.read()
            return r.status, (json.loads(corpo_r) if corpo_r[:1] in (b"{", b"[") else corpo_r)
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"null")


st, login = chamar("POST", "/auth/login", {"email": "admin@botane.com.br", "senha": "botane123"})
token = login["access_token"]


def _desativar_filiais_de_teste():
    try:
        _st, lista = chamar("GET", "/unidades?incluir_inativas=true", token=token)
        for u in (lista or []):
            if u.get("ativo") and str(u.get("nome", "")).startswith(PREFIXO):
                chamar("PUT", f"/unidades/{u['id']}", {"ativo": False}, token=token)
    except Exception:
        pass
    if SESSOES:
        with get_cursor() as cur:
            cur.execute("DELETE FROM app_eventos WHERE sessao = ANY(%s::uuid[])", (SESSOES,))
    if LIMPAR:
        for tabela, ident in reversed(LIMPAR):
            try:
                with get_cursor() as cur:
                    if tabela == "vendas":
                        cur.execute("DELETE FROM venda_itens WHERE id_venda = %s", (ident,))
                    cur.execute(f"DELETE FROM {tabela} WHERE id = %s", (ident,))
            except Exception:
                pass  # o que tiver dependência fica na filial de teste, desativada
        LIMPAR.clear()
    if CLIENTES:
        with get_cursor() as cur:
            cur.execute("DELETE FROM fidelidade_checkins WHERE id_cliente = ANY(%s)", (CLIENTES,))
            cur.execute("DELETE FROM reserva_clientes WHERE id = ANY(%s)", (CLIENTES,))
        CLIENTES.clear()


atexit.register(_desativar_filiais_de_teste)


def visita(cur, loja, visitante, origem="qr-mesa", reserva=False, dia="2020-01-10"):
    sessao = str(uuid.uuid4())
    SESSOES.append(sessao)
    cur.execute("""INSERT INTO app_eventos (id_unidade, visitante, sessao, tipo, origem, novo, dispositivo, quando)
                   VALUES (%s, %s, %s, 'visita', %s, true, 'CELULAR', %s::date + time '12:00')""",
                (loja, visitante, sessao, origem, dia))
    cur.execute("""INSERT INTO app_eventos (id_unidade, visitante, sessao, tipo, alvo, quando)
                   VALUES (%s, %s, %s, 'tela', 'inicio', %s::date + time '12:01')""", (loja, visitante, sessao, dia))
    if reserva:
        cur.execute("""INSERT INTO app_eventos (id_unidade, visitante, sessao, tipo, quando)
                       VALUES (%s, %s, %s, 'reserva_feita', %s::date + time '12:05')""", (loja, visitante, sessao, dia))


print("1. a regra, sem HTTP")
with get_cursor() as cur:
    so_matriz = Contexto(1, "x@x", "x", set(), {MATRIZ}, False)
    checar("vazio = a loja atual", lojas_da_consulta(cur, so_matriz, None) == [MATRIZ])
    try:
        lojas_da_consulta(cur, so_matriz, "999999")
        checar("loja que a pessoa não enxerga: 403", False)
    except HTTPException as e:
        checar("loja que a pessoa não enxerga: 403", e.status_code == 403)
    checar("'todas' só traz as lojas que a pessoa enxerga", lojas_da_consulta(cur, so_matriz, "todas") == [MATRIZ])
    try:
        lojas_da_consulta(cur, so_matriz, "1,abc")
        checar("lista inválida: 422", False)
    except HTTPException as e:
        checar("lista inválida: 422", e.status_code == 422)

try:
    print("\n2. uma filial e visitas nas duas lojas")
    marca = uuid.uuid4().hex[:6]
    st, filial = chamar("POST", "/unidades", {"nome": f"{PREFIXO} {marca}", "apelido": f"LC{marca}"}, token=token)
    FILIAL = (filial or {}).get("id")
    checar("a filial é criada", st == 201 and bool(FILIAL), (st, filial))
    # O módulo de reservas ligado na filial (o app só existe com ele) — a matriz local já tem.
    with get_cursor() as cur:
        cur.execute("UPDATE parametros SET reservas_ligado = true WHERE id_unidade = %s", (FILIAL,))
        ana, bia, caio = (str(uuid.uuid4()) for _ in range(3))
        visita(cur, MATRIZ, ana, reserva=True)
        visita(cur, MATRIZ, bia, origem="instagram")
        visita(cur, MATRIZ, ana, dia="2020-01-11")
        visita(cur, FILIAL, caio, reserva=True)
        visita(cur, FILIAL, ana)  # a mesma pessoa nas duas lojas: na rede, conta uma vez

    print("\n3. as métricas")
    st, m = chamar("GET", f"/reservas/app/metricas?{JANELA}", token=token)
    checar("sem escolha: a loja do seletor (3 visitas, 2 pessoas, sem comparação)",
           st == 200 and m["resumo"]["visitas"] == 3 and m["resumo"]["visitantes"] == 2 and m["lojas"] == [MATRIZ]
           and m["por_loja"] == [], (st, m.get("resumo"), m.get("lojas")))
    st, m = chamar("GET", f"/reservas/app/metricas?{JANELA}&lojas={FILIAL}", token=token)
    checar("outra loja, sem trocar o seletor: as 2 visitas da filial",
           st == 200 and m["resumo"]["visitas"] == 2 and m["lojas"] == [FILIAL], (st, m.get("resumo")))
    checar("os links de divulgação continuam os da loja do seletor",
           all(f"loja={MATRIZ}&" in l["link"] for l in m["links"]), m.get("links", [])[:1])
    st, m = chamar("GET", f"/reservas/app/metricas?{JANELA}&lojas=todas", token=token)
    pl = {x["id_unidade"]: x for x in (m or {}).get("por_loja", [])}
    checar("a rede: 5 visitas, e a pessoa das duas lojas conta uma vez só (3 pessoas)",
           st == 200 and m["resumo"]["visitas"] == 5 and m["resumo"]["visitantes"] == 3, (st, m.get("resumo")))
    checar("e o quadro por loja compara as duas",
           pl.get(MATRIZ, {}).get("visitas") == 3 and pl.get(FILIAL, {}).get("visitas") == 2
           and pl[FILIAL]["reservas"] == 1 and pl[MATRIZ]["pct_das_visitas"] == 60.0, pl)
    st, _ = chamar("GET", f"/reservas/app/metricas?{JANELA}&lojas=xyz", token=token)
    checar("escolha inválida: 422", st == 422, st)

    print("\n4. o relatório leva a mesma escolha")
    st, d = chamar("GET", f"/exportar/app-metricas/dados?{JANELA}&lojas=todas", token=token)
    resumo = dict((d or {}).get("resumo", []))
    lojas_rel = [l for l in (d or {}).get("linhas", []) if l and l[0] == "Loja"]
    checar("na rede: o resumo diz as lojas e as visitas somadas, com uma linha por loja",
           st == 200 and "Lojas" in resumo and str(resumo.get("Visitas")) == "5" and len(lojas_rel) == 2,
           (st, resumo, lojas_rel))
    st, d = chamar("GET", f"/exportar/app-metricas/dados?{JANELA}", token=token)
    resumo = dict((d or {}).get("resumo", []))
    checar("sem escolha: a loja do seletor", st == 200 and str(resumo.get("Visitas")) == "3"
           and "Loja" in resumo, (st, resumo))

    # As telas de prioridade alta (09/12/2026). ⚠️ A base tem dado de verdade na matriz: as contas comparam
    # "a rede = a matriz + o que esta suíte gravou na filial", e não números absolutos.
    print("\n5. Reservas ▸ Painel")
    with get_cursor() as cur:
        for pessoas, status in ((4, "ENCERRADA"), (8, "NAO_COMPARECEU")):
            cur.execute("""INSERT INTO reservas (id_unidade, data, hora, pessoas, status, nome)
                           VALUES (%s, current_date - 1, '12:00', %s, %s, 'Teste lojas da consulta')""",
                        (FILIAL, pessoas, status))
    _, so_m = chamar("GET", "/reservas/painel?meses=3", token=token)
    st, so_f = chamar("GET", f"/reservas/painel?meses=3&lojas={FILIAL}", token=token)
    checar("outra loja: só as 2 reservas da filial (4 pessoas, 1 falta)",
           st == 200 and so_f["resumo"]["reservas"] == 2 and so_f["resumo"]["pessoas"] == 4
           and so_f["resumo"]["faltas"] == 1 and so_f["por_loja"] == [], (st, (so_f or {}).get("resumo")))
    st, rede = chamar("GET", "/reservas/painel?meses=3&lojas=todas", token=token)
    pl = {x["id_unidade"]: x for x in (rede or {}).get("por_loja", [])}
    checar("a rede soma a matriz e a filial, e compara as duas",
           st == 200 and rede["resumo"]["reservas"] == so_m["resumo"]["reservas"] + 2
           and pl.get(FILIAL, {}).get("reservas") == 2 and pl.get(MATRIZ, {}).get("reservas") == so_m["resumo"]["reservas"],
           (st, (rede or {}).get("resumo"), pl))

    print("\n6. Vales ▸ Emissão")
    with get_cursor() as cur:
        cur.execute("""INSERT INTO vale_modelos (id_unidade, nome, vigencia_de) VALUES (%s, 'Modelo teste', current_date)
                       RETURNING id""", (FILIAL,))
        id_modelo = cur.fetchone()["id"]
        cur.execute("""INSERT INTO vales (id_unidade, id_modelo, valor, validade_meses, chave, presenteia, criado_por)
                       VALUES (%s, %s, 50, 6, %s, 'Teste lojas da consulta',
                               (SELECT id FROM usuarios ORDER BY id LIMIT 1)) RETURNING id""",
                    (FILIAL, id_modelo, uuid.uuid4().hex))
        id_vale = cur.fetchone()["id"]
    st, vm = chamar("GET", "/vales/emissoes?limite=100", token=token)
    checar("sem escolha: o vale da filial NÃO aparece", st == 200 and all(v["id"] != id_vale for v in vm), st)
    st, vf = chamar("GET", f"/vales/emissoes?lojas={FILIAL}", token=token)
    checar("outra loja: o vale da filial, com o nome da loja",
           st == 200 and [v["id"] for v in vf] == [id_vale] and vf[0]["loja"] == f"LC{marca}"
           and vf[0]["id_unidade"] == FILIAL, (st, vf))
    st, v = chamar("POST", f"/vales/emissoes/{id_vale}/cancelar", {"motivo": "teste de outra loja"}, token=token)
    checar("cancelar o vale da filial estando na matriz age na loja DO VALE",
           st == 200 and v.get("situacao") == "CANCELADO", (st, v))
    st, d = chamar("GET", "/exportar/vales/dados?lojas=todas&inicio=2000-01-01&fim=2100-12-31", token=token)
    resumo = dict((d or {}).get("resumo", []))
    checar("o relatório dos vales na rede diz as lojas e tem a coluna Loja",
           st == 200 and "Lojas" in resumo and "loja" in [c["chave"] for c in (d or {}).get("colunas", [])], (st, resumo,
           (d or {}).get("colunas")))

    print("\n7. Pedidos ▸ Lista")
    with get_cursor() as cur:
        cur.execute("""INSERT INTO pedidos (id_unidade, numero, nome, telefone, forma_pagamento, modo, para_quando, total,
                                            chave, situacao)
                       VALUES (%s, 1, 'Teste lojas da consulta', '47999990000', 'RETIRADA', 'RETIRADA', now(), 30,
                               %s, 'NOVO') RETURNING id""",
                    (FILIAL, uuid.uuid4().hex))
        id_pedido = cur.fetchone()["id"]
    st, pm = chamar("GET", "/pedidos?situacao=todos&limite=200", token=token)
    checar("sem escolha: o pedido da filial NÃO aparece", st == 200 and all(p["id"] != id_pedido for p in pm), st)
    st, pr = chamar("GET", "/pedidos?situacao=todos&lojas=todas&limite=200", token=token)
    meu = [p for p in (pr or []) if p["id"] == id_pedido]
    checar("na rede: o pedido da filial, com a loja", st == 200 and meu and meu[0]["loja"] == f"LC{marca}", (st, meu))
    st, p = chamar("GET", f"/pedidos/{id_pedido}", token=token)
    checar("abrir o pedido da filial estando na matriz (loja DO pedido)", st == 200 and p.get("id") == id_pedido, st)
    st, d = chamar("GET", "/exportar/pedidos/dados?lojas=todas&inicio=2000-01-01&fim=2100-12-31", token=token)
    resumo = dict((d or {}).get("resumo", []))
    checar("o relatório de pedidos na rede diz as lojas e tem a coluna Loja",
           st == 200 and "Lojas" in resumo and "loja" in [c["chave"] for c in (d or {}).get("colunas", [])], (st, resumo))

    print("\n8. Fidelidade ▸ Painel")
    with get_cursor() as cur:
        cur.execute("""INSERT INTO reserva_clientes (telefone, nome) VALUES (%s, 'Teste lojas da consulta')
                       RETURNING id""", ("479" + uuid.uuid4().hex[:8].translate(str.maketrans("abcdef", "123456")),))
        id_cliente = cur.fetchone()["id"]
        CLIENTES.append(id_cliente)
        cur.execute("""INSERT INTO fidelidade_checkins (id_cliente, id_unidade, data)
                       VALUES (%s, %s, (now() AT TIME ZONE 'America/Sao_Paulo')::date)""", (id_cliente, FILIAL))
    st, rf = chamar("GET", f"/fidelidade/painel/resumo?lojas={FILIAL}", token=token)
    checar("uma loja só: a visita de hoje da filial", st == 200 and rf["visitas_hoje"] == 1
           and rf["participantes"] == 1, (st, rf))
    _, rm = chamar("GET", f"/fidelidade/painel/resumo?lojas={MATRIZ}", token=token)
    st, rr = chamar("GET", "/fidelidade/painel/resumo", token=token)
    checar("sem escolha: a REDE (o de sempre) = matriz + filial",
           st == 200 and rr["visitas_hoje"] == rm["visitas_hoje"] + 1, (st, rr, rm))
    st, g = chamar("GET", "/fidelidade/painel/graficos", token=token)
    gl = {x["id_unidade"]: x for x in (g or {}).get("por_loja", [])}
    checar("os gráficos da rede comparam as lojas", st == 200 and gl.get(FILIAL, {}).get("checkins") == 1, (st, gl))
    st, g = chamar("GET", f"/fidelidade/painel/graficos?lojas={FILIAL}", token=token)
    checar("os gráficos de uma loja só, sem comparação",
           st == 200 and g["por_loja"] == [] and sum(x["n"] for x in g["por_dia"]) == 1, (st, (g or {}).get("por_loja")))

    # As telas de prioridade média (1.3.74). Datas de janeiro de 2020 onde dá: a janela só tem o desta suíte.
    print("\n9. Vendas ▸ Painel")
    with get_cursor() as cur:
        cur.execute("""INSERT INTO vendas (id_unidade, data, valor_total) VALUES (%s, '2020-01-15', 80) RETURNING id""",
                    (FILIAL,))
        id_venda = cur.fetchone()["id"]
        LIMPAR.append(("vendas", id_venda))
        cur.execute("INSERT INTO venda_itens (id_venda, quantidade, valor_total) VALUES (%s, 2, 80)", (id_venda,))
    J20 = "inicio=2020-01-01&fim=2020-01-31"
    _, vm = chamar("GET", f"/vendas/painel?{J20}", token=token)
    st, vf = chamar("GET", f"/vendas/painel?{J20}&lojas={FILIAL}", token=token)
    checar("outra loja: o cupom da filial (R$ 80), com as formas e a conferência dela",
           st == 200 and vf["totais"]["cupons"] == 1 and vf["totais"]["receita"] == 80 and vf["por_loja"] == []
           and vf["por_pagamento"] is not None, (st, (vf or {}).get("totais")))
    st, vr = chamar("GET", f"/vendas/painel?{J20}&lojas=todas", token=token)
    pl = {x["id_unidade"]: x for x in (vr or {}).get("por_loja", [])}
    checar("a rede soma, compara as lojas e deixa de fora formas e conferência (são de cada loja)",
           st == 200 and vr["totais"]["cupons"] == vm["totais"]["cupons"] + 1 and pl.get(FILIAL, {}).get("receita") == 80
           and vr["por_pagamento"] is None and vr["conferencia_pdv"] is None, (st, (vr or {}).get("totais"), pl))
    st, d = chamar("GET", f"/exportar/vendas/dados?{J20}&lojas=todas", token=token)
    resumo = dict((d or {}).get("resumo", []))
    checar("o relatório de vendas na rede diz as lojas", st == 200 and "Lojas" in resumo, (st, resumo))

    print("\n10. Financeiro: painel, fluxo e contas a pagar")
    with get_cursor() as cur:
        cur.execute("""INSERT INTO contas_pagar (id_unidade, descricao, competencia, vencimento, valor, status, pago_em,
                                                 valor_pago, pessoa_nome, forma)
                       VALUES (%s, 'Teste lojas da consulta', '2020-01-10', '2020-01-10', 100, 'PAGO', '2020-01-15',
                               100, 'Fornecedor teste', 'PIX') RETURNING id""", (FILIAL,))
        id_conta = cur.fetchone()["id"]
        LIMPAR.append(("contas_pagar", id_conta))
    st, cf = chamar("GET", f"/contas-pagar?status=PAGO&de=2020-01-01&ate=2020-01-31&lojas={FILIAL}", token=token)
    checar("contas a pagar de outra loja: a conta da filial, com a loja",
           st == 200 and [c["id"] for c in cf["itens"]] == [id_conta] and cf["itens"][0]["loja"] == f"LC{marca}", (st, cf))
    st, r = chamar("POST", "/contas-pagar/estornar", {"ids": [id_conta]}, token=token)
    checar("mexer na conta de outra loja pela matriz: recusado (só para ver)", st == 404, (st, r))
    _, pm = chamar("GET", "/contas-pagar/painel?de=2020-01-01&ate=2020-01-31", token=token)
    st, pr = chamar("GET", "/contas-pagar/painel?de=2020-01-01&ate=2020-01-31&lojas=todas", token=token)
    pl = {x["id_unidade"]: x for x in (pr or {}).get("por_loja", [])}
    checar("painel do financeiro na rede = matriz + filial, com o quadro por loja",
           st == 200 and round(pr["periodo"]["pago"] - pm["periodo"]["pago"], 2) == 100
           and pl.get(FILIAL, {}).get("pago") == 100, (st, (pr or {}).get("periodo"), pl))
    _, fm = chamar("GET", "/contas-pagar/fluxo?de=2020-01-01&ate=2020-01-31&previsao=false", token=token)
    st, fr = chamar("GET", "/contas-pagar/fluxo?de=2020-01-01&ate=2020-01-31&previsao=false&lojas=todas&saldo_inicial=10",
                    token=token)
    pl = {x["id_unidade"]: x for x in (fr or {}).get("por_loja", [])}
    checar("fluxo na rede: a venda e a conta da filial somadas ao fluxo da matriz",
           st == 200 and round(fr["totais"]["saidas"] - fm["totais"]["saidas"], 2) == 100
           and round(fr["totais"]["entradas"] - fm["totais"]["entradas"], 2) == 80
           and pl.get(FILIAL, {}).get("saldo") == -20, (st, (fr or {}).get("totais"), pl))
    checar("e o acumulado parte do saldo inicial informado",
           round(fr["totais"]["saldo_final"] - fr["totais"]["saldo"], 2) == 10, (fr or {}).get("totais"))
    st, d = chamar("GET", "/exportar/fluxo-caixa/dados?inicio=2020-01-01&fim=2020-01-31&lojas=todas", token=token)
    checar("o relatório do fluxo na rede diz as lojas", st == 200 and "Lojas" in dict(d.get("resumo", [])), st)

    print("\n11. Etiquetas ▸ Painel de validades")
    with get_cursor() as cur:
        cur.execute("SELECT id FROM produtos ORDER BY id LIMIT 1")
        id_produto = cur.fetchone()["id"]
        cur.execute("""INSERT INTO etiquetas (codigo, id_unidade, id_produto, evento, conservacao, vence_em, responsavel)
                       VALUES (%s, %s, %s, 'ABERTURA', 'REFRIGERADO', now() - interval '1 hour', 'Teste')
                       RETURNING id""", ("T" + uuid.uuid4().hex[:7].upper(), FILIAL, id_produto))
        id_etq = cur.fetchone()["id"]
        LIMPAR.append(("etiquetas", id_etq))
    _, em = chamar("GET", f"/etiquetas/painel?lojas={MATRIZ}", token=token)
    st, er = chamar("GET", "/etiquetas/painel?lojas=todas", token=token)
    checar("painel de validades na rede: a vencida da filial somada, com o quadro por loja",
           st == 200 and er["vencidas"] == em["vencidas"] + 1
           and {x["id_unidade"]: x for x in er["por_loja"]}.get(FILIAL, {}).get("vencidas") == 1, (st, er))
    st, el = chamar("GET", f"/etiquetas?situacao=vencidas&lojas={FILIAL}", token=token)
    checar("a lista de outra loja traz a etiqueta com a loja", st == 200 and [e["id"] for e in el] == [id_etq]
           and el[0]["loja"] == f"LC{marca}", (st, el))
    st, r = chamar("POST", f"/etiquetas/{id_etq}/usar", {}, token=token)
    checar("usar a etiqueta da filial pela matriz age na loja DELA (como pelo QR)", st == 200, (st, r))

    print("\n12. Patrimônio: lista e valor")
    with get_cursor() as cur:
        cur.execute("""INSERT INTO bens (codigo, id_unidade, descricao, valor_compra, data_compra, situacao)
                       VALUES (%s, %s, 'Teste lojas da consulta', 1000, '2020-01-01', 'EM_USO') RETURNING id""",
                    ("LC" + uuid.uuid4().hex[:6].upper(), FILIAL))
        id_bem = cur.fetchone()["id"]
        LIMPAR.append(("bens", id_bem))
    st, bl = chamar("GET", f"/patrimonio?lojas={FILIAL}", token=token)
    checar("a lista de outra loja: o bem da filial, com a loja", st == 200 and [b["id"] for b in bl] == [id_bem]
           and bl[0]["loja"] == f"LC{marca}", (st, bl))
    st, _ = chamar("GET", f"/patrimonio/{id_bem}", token=token)
    checar("a ficha do bem de outra loja segue na loja do seletor (só para ver)", st == 404, st)
    _, vm2 = chamar("GET", f"/patrimonio/valor?lojas={MATRIZ}", token=token)
    st, vr2 = chamar("GET", "/patrimonio/valor?lojas=todas", token=token)
    checar("o valor na rede soma o bem da filial e compara as lojas",
           st == 200 and vr2["total"]["bens"] == vm2["total"]["bens"] + 1
           and {x["id_unidade"]: x for x in vr2["por_loja"]}.get(FILIAL, {}).get("valor_compra") == 1000, (st, vr2.get("total")))

    # As telas de prioridade baixa (1.3.76).
    print("\n13. CMV: outra loja e a rede")
    J20C = "inicio=2020-01-01&fim=2020-01-31"
    # Uma compra de UTENSÍLIO na filial em jan/2020 (entrada manual conta como compra): o grupo "Utensílios" da rede
    # tem de somá-la — com o grupo só da primeira loja (a matriz), não somaria.
    with get_cursor() as cur:
        cur.execute("SELECT id FROM produtos WHERE tipo = 'UTENSILIO' AND ativo ORDER BY id LIMIT 1")
        _ut = cur.fetchone()
    _st, _locs = chamar("POST", "/locais", {"nome": f"Seco LC{marca}", "tipo": "SECO", "id_unidade": FILIAL},
                          token=token, unidade=FILIAL)
    st_ent = None
    if _ut and _st in (200, 201):
        st_ent, _r = chamar("POST", "/estoque/entradas",
                            {"id_produto": _ut["id"], "quantidade": 2, "custo_unitario": 25, "id_local": _locs["id"],
                             "data_movimento": "2020-01-10T12:00:00-03:00", "documento": f"LC{marca}"},
                            token=token, unidade=FILIAL)
    checar("uma compra de utensílio na filial (jan/2020)", st_ent == 201, (_st, st_ent, _r if st_ent else None))
    _, cm = chamar("GET", f"/cmv/apuracao?{J20C}", token=token)
    st, cr = chamar("GET", f"/cmv/apuracao?{J20C}&lojas=todas", token=token)
    pl = {x["id_unidade"]: x for x in (cr or {}).get("por_loja", [])}
    checar("a conta da rede traz cada loja lado a lado, com a receita da filial",
           st == 200 and MATRIZ in pl and FILIAL in pl and pl[FILIAL]["receita"] == 80, (st, pl))
    checar("e a receita da rede = a da matriz + a da filial",
           round(cr["receita"] - cm["receita"], 2) == 80, (cr.get("receita"), cm.get("receita")))
    st, cf2 = chamar("GET", f"/cmv/apuracao?{J20C}&lojas={FILIAL}", token=token)
    checar("outra loja: a conta só da filial, sem o quadro por loja",
           st == 200 and cf2["receita"] == 80 and cf2["por_loja"] == [] and cf2["lojas"] == [FILIAL], (st, cf2))
    st, _ = chamar("GET", f"/cmv/por-grupo?{J20C}&agrupar=loja&lojas=todas", token=token)
    checar("a quebra soma a rede", st == 200, st)
    st, r = chamar("GET", f"/cmv/abc?{J20C}&lojas=todas", token=token)
    checar("as abas de uma loja só recusam a rede, dizendo o porquê", st == 422 and "uma loja" in r.get("detail", ""), (st, r))
    st, _ = chamar("GET", f"/cmv/abc?{J20C}&lojas={FILIAL}", token=token)
    checar("e aceitam a outra loja", st == 200, st)
    st, _ = chamar("GET", f"/cmv/movimentacao?{J20C}&lojas={FILIAL}", token=token)
    checar("a movimentação da outra loja responde", st == 200, st)
    # Grupos e período fechado na rede (09/12/2026): somam as lojas / só fechado com TODAS.
    g_m = {g["nome"]: g["compras"] for g in cm["grupos"]}
    g_r = {g["nome"]: g["compras"] for g in cr["grupos"]}
    g_f = {g["nome"]: g["compras"] for g in cf2["grupos"]}
    ut = next((g["nome"] for g in cr["grupos"] if "UTENSILIO" in g["tipos"]), None)
    checar("os grupos da rede somam os das lojas (a compra da filial entra)",
           ut is not None and g_f.get(ut) == 50 and round(g_r[ut] - g_m.get(ut, 0), 2) == 50
           and all(round(g_r[n] - g_m.get(n, 0) - g_f.get(n, 0), 2) == 0 for n in g_r), (g_r, g_m, g_f))
    with get_cursor() as cur:
        cur.execute("""INSERT INTO cmv_fechamentos (id_unidade, competencia, inicio, fim, status)
                       VALUES (%s, '2020-01-01', '2020-01-01', '2020-01-31', 'FECHADO') RETURNING id""", (FILIAL,))
        LIMPAR.append(("cmv_fechamentos", cur.fetchone()["id"]))
        cur.execute("""SELECT 1 FROM cmv_fechamentos WHERE id_unidade = %s AND status = 'FECHADO'
                         AND fim >= '2020-01-01' AND inicio <= '2020-01-31'""", (MATRIZ,))
        matriz_fechada = cur.fetchone() is not None
    _, cf3 = chamar("GET", f"/cmv/apuracao?{J20C}&lojas={FILIAL}", token=token)
    checar("a filial com o período fechado: fechado", cf3["fechado"] is True and cf3["lojas_fechadas"] == [FILIAL], cf3.get("lojas_fechadas"))
    _, cr3 = chamar("GET", f"/cmv/apuracao?{J20C}&lojas=todas", token=token)
    pl3 = {x["id_unidade"]: x for x in cr3["por_loja"]}
    checar("na rede, só fechado se TODAS fecharam; o quadro diz qual",
           cr3["fechado"] is matriz_fechada and FILIAL in cr3["lojas_fechadas"] and pl3[FILIAL]["fechado"] is True,
           (cr3["fechado"], cr3["lojas_fechadas"], matriz_fechada))
    st, d = chamar("GET", f"/exportar/cmv/dados?{J20C}&lojas=todas&aba=conta", token=token)
    checar("o relatório do CMV na rede diz as lojas", st == 200 and "Lojas" in dict(d.get("resumo", [])), (st, d.get("resumo") if d else None))

    print("\n14. Reservas ▸ Agenda de outra loja (só para ver)")
    dia_ag = "2020-01-15"
    st, ag_f = chamar("GET", f"/reservas/agenda?data={dia_ag}&lojas={FILIAL}", token=token)
    checar("a agenda da outra loja responde", st == 200 and "reservas" in ag_f, (st, ag_f))
    st, r = chamar("GET", f"/reservas/agenda?data={dia_ag}&lojas=todas", token=token)
    checar("a agenda não mistura a rede", st == 422, (st, r))
    st, _ = chamar("GET", f"/reservas/calendario?mes=2020-01&lojas={FILIAL}", token=token)
    checar("o mês da agenda da outra loja responde", st == 200, st)
    st, d = chamar("GET", f"/exportar/reservas-dia/dados?data={dia_ag}&lojas={FILIAL}", token=token)
    checar("a folha do dia da outra loja diz a loja", st == 200 and "Loja" in dict(d.get("resumo", [])), (st, d.get("resumo") if d else None))
finally:
    _desativar_filiais_de_teste()

print(f"\n{ok} passaram, {len(falhas)} falharam")
for f in falhas:
    print(f"  - {f}")
sys.exit(1 if falhas else 0)
