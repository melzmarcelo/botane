"""A conferência com o PDV e a taxa de entrega/acréscimo do cupom (migração 191, 05/12/2026).

🔑 Pedido do dono, depois de novembro (PDV 181.788,45 × Botané 182.581,95, explicado por
R$ 1.118,50 lançados só no Botané e -R$ 325,00 de taxa de entrega).

O que este arquivo cobra:

1. o mapeador lê `valorentrega` e `valoracrescimo` do cabeçalho do cupom
2. a importação grava a taxa e o acréscimo FORA da receita (`valor_total` = itens - desconto)
3. o documento repetido do PDV, com pagamentos, regrava taxa e acréscimo (é a releitura)
4. `GET /vendas/conferencia-pdv` fecha a identidade dia a dia:
   PDV - taxa - acréscimo - reclassificadas + só no Botané = receita do Botané
5. o painel traz o mesmo resumo e a diferença das formas de pagamento desconta a taxa
6. `comparar_com_o_pdv` acha o cupom que falta, o a mais e o de valor diferente
7. o relatório `conferencia-pdv` sai da mesma conta
8. a rota recusa período invertido e vem antes de `/{id_venda}`

⚠️ **Trabalha num trecho do calendário SEM venda** (março de 1986) e confere que está vazio.

    python tests/smoke_conferencia_pdv.py      (API de pé na 9200)
"""

import atexit
import json
import sys
import time
import urllib.error
import urllib.request
from datetime import date

sys.path.insert(0, "tests")
sys.path.insert(0, ".")

BASE = "http://127.0.0.1:9200"
ADMIN = ("admin@botane.com.br", "botane123")
DIA1, DIA2 = "1986-03-11", "1986-03-12"
ok = 0
falhas: list[str] = []


def chamar(metodo, caminho, corpo=None, token=None):
    req = urllib.request.Request(BASE + caminho, method=metodo)
    req.add_header("Content-Type", "application/json")
    req.add_header("X-Unidade", "1")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    dados = json.dumps(corpo, default=str).encode() if corpo is not None else None
    try:
        with urllib.request.urlopen(req, dados, timeout=120) as r:
            bruto = r.read()
            try:
                return r.status, json.loads(bruto or b"null")
            except json.JSONDecodeError:
                return r.status, bruto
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


def igual(a, b):
    return a is not None and abs(float(a) - float(b)) < 0.005


# 1. o mapeador — sem API
print("1. o mapeador lê a taxa de entrega e o acréscimo")
from services.pdv import mapeadores  # noqa: E402

c = mapeadores.cupom({"venda_id": 1, "dtmovimento": "2026-11-25T00:00:00", "tipovenda": "D",
                      "valortotal": 139.0, "valordesconto": 0, "valorentrega": 20.0,
                      "valoracrescimo": 21.5, "itens": [], "formaPgtos": []})
checar("valorentrega vira taxa_entrega", igual(c["taxa_entrega"], 20), c)
# 🔴 06/12/2026: o `valoracrescimo` do PDV já contém a entrega (cupons 1612032370 e 1612042516).
checar("o acréscimo é o que passa da entrega (21,50 − 20,00)", igual(c["acrescimo"], 1.5), c)
c = mapeadores.cupom({"venda_id": 3, "dtmovimento": "2026-12-03T00:00:00", "tipovenda": "D",
                      "valorentrega": 35.0, "valoracrescimo": 35.0, "itens": [], "formaPgtos": []})
checar("entrega 35 + acréscimo 35 (o caso real) = só a entrega",
       igual(c["taxa_entrega"], 35) and igual(c["acrescimo"], 0), c)
c = mapeadores.cupom({"venda_id": 4, "dtmovimento": "2026-12-03T00:00:00", "tipovenda": "B",
                      "valoracrescimo": 5.0, "itens": [], "formaPgtos": []})
checar("acréscimo sem entrega fica inteiro", igual(c["acrescimo"], 5), c)
c0 = mapeadores.cupom({"venda_id": 2, "dtmovimento": "2026-11-25T00:00:00", "itens": []})
checar("sem os campos, zero", igual(c0["taxa_entrega"], 0) and igual(c0["acrescimo"], 0), c0)

# 🔴 07/12/2026: o desconto dado NO ITEM ("Desc. Itens" no PDV) ficava fora. Cupom 2978 de
# 28/08: itens 1.404, desconto da conta 682, desconto dos itens 40 → pago 682.
from services.pdv import importador  # noqa: E402

cupom_item = mapeadores.cupom({
    "venda_id": 5, "dtmovimento": "2026-08-28T00:00:00", "tipovenda": "M",
    "valordesconto": 682.0, "formaPgtos": [],
    "itens": [
        {"codproduto": "1", "quantidade": 1, "valortotal": 1004.0, "valordesconto": 40.0},
        {"codproduto": "2", "quantidade": 1, "valortotal": 400.0, "valordesconto": 0},
        {"codproduto": "3", "quantidade": 1, "valortotal": 50.0, "valordesconto": 7.0,
         "iscancelado": True},
    ]})
prontas, _ = importador.preparar([cupom_item], {})
checar("desconto da venda = conta 682 + itens 40 (o do item cancelado fica fora)",
       len(prontas) == 1 and igual(prontas[0]["desconto"], 722), prontas)

st, r = chamar("POST", "/auth/login", {"email": ADMIN[0], "senha": ADMIN[1]})
if st != 200:
    print("API não respondeu ao login:", st, r)
    sys.exit(1)
token = r["access_token"]
marca = str(time.time_ns() // 1000)[-8:]
criadas: list[int] = []


def _limpar():
    for i in criadas:
        try:
            chamar("DELETE", f"/vendas/{i}", token=token)
        except Exception:
            pass


atexit.register(_limpar)

st, vazio = chamar("GET", f"/vendas/conferencia-pdv?inicio={DIA1}&fim={DIA2}", token=token)
if st != 200 or vazio["dias"]:
    print("O trecho de teste não está vazio (ou a rota falhou):", st, str(vazio)[:300])
    sys.exit(1)


def importar(documento, dia, valor, origem="PDV_LEGAL", canal=None, taxa=0, acrescimo=0,
             pagamentos=None, desconto=0, motivo=None):
    venda = {"data": dia, "hora": "12:00:00", "documento": documento, "origem": origem,
             "canal": canal, "desconto": desconto, "taxa_entrega": taxa, "acrescimo": acrescimo,
             "pagamentos": pagamentos or [],
             "itens": [{"descricao": f"Item conferência {marca}", "quantidade": 1,
                        "valor_unitario": valor}]}
    if motivo:
        venda.update({"motivo": "OUTROS", "motivo_observacao": "teste da conferência"})
    return chamar("POST", "/vendas/importar", {"vendas": [venda]}, token=token)


def id_da_venda(documento):
    _s, l = chamar("GET", f"/vendas?busca={documento}&inicio={DIA1}&fim={DIA2}&limite=10",
                   token=token)
    itens = l["itens"] if isinstance(l, dict) and "itens" in l else (l or [])
    return next((v["id"] for v in itens if v.get("documento") == documento), None)


print("2. a importação grava a taxa fora da receita")
d_entrega = f"CF{marca}E"
st, r = importar(d_entrega, DIA1, 119, canal="DELIVERY", taxa=20,
                 pagamentos=[{"grupo": "PIX", "nome_pdv": "PIX WEB", "valor": 139}])
checar("a venda com taxa entra", st in (200, 201) and r.get("importadas") == 1, (st, r))
id_entrega = id_da_venda(d_entrega)
criadas.append(id_entrega)
_s, det = chamar("GET", f"/vendas/{id_entrega}", token=token)
checar("a receita é só a dos itens", igual(det.get("valor_total"), 119) and igual(det.get("receita"), 119),
       (det.get("valor_total"), det.get("receita")))
checar("a taxa de entrega fica no cabeçalho", igual(det.get("taxa_entrega"), 20), det.get("taxa_entrega"))

d_balcao = f"CF{marca}B"
importar(d_balcao, DIA1, 50, canal="BALCAO", acrescimo=5, desconto=2,
         pagamentos=[{"grupo": "DINHEIRO", "valor": 60}, {"grupo": "TROCO", "valor": 7}])
criadas.append(id_da_venda(d_balcao))
d_manual = f"CF{marca}M"
importar(d_manual, DIA1, 184, origem="MANUAL")
criadas.append(id_da_venda(d_manual))
d_reclass = f"CF{marca}R"
importar(d_reclass, DIA2, 33, motivo=True)
criadas.append(id_da_venda(d_reclass))
d_comum = f"CF{marca}C"
importar(d_comum, DIA2, 80, pagamentos=[{"grupo": "CREDITO", "valor": 80}])
criadas.append(id_da_venda(d_comum))

print("3. o documento repetido regrava a taxa")
st, r = importar(d_entrega, DIA1, 119, canal="DELIVERY", taxa=25,
                 pagamentos=[{"grupo": "PIX", "nome_pdv": "PIX WEB", "valor": 144}])
_s, det = chamar("GET", f"/vendas/{id_entrega}", token=token)
checar("repetido não duplica e troca a taxa", r.get("repetidas") == 1 and igual(det.get("taxa_entrega"), 25),
       (r, det.get("taxa_entrega")))

print("4. a conferência fecha dia a dia")
st, c = chamar("GET", f"/vendas/conferencia-pdv?inicio={DIA1}&fim={DIA2}", token=token)
checar("rota responde", st == 200, (st, c))
d1 = next(d for d in c["dias"] if d["data"] == DIA1)
d2 = next(d for d in c["dias"] if d["data"] == DIA2)
# DIA1: PDV = (119+25) + (48+5) = 197; Botané = 119 + 48 + 184 = 351
checar("PDV do dia 1 = itens - desconto + taxas", igual(d1["pdv"]["valor"], 197) and d1["pdv"]["cupons"] == 2,
       d1["pdv"])
checar("taxa de entrega e acréscimo à parte",
       igual(d1["taxa_entrega"]["valor"], 25) and igual(d1["acrescimo"]["valor"], 5),
       (d1["taxa_entrega"], d1["acrescimo"]))
checar("lançada só no Botané", igual(d1["so_botane"]["valor"], 184) and d1["so_botane"]["cupons"] == 1,
       d1["so_botane"])
checar("receita do Botané no dia 1", igual(d1["botane"]["valor"], 351) and d1["botane"]["cupons"] == 3,
       d1["botane"])
checar("a identidade fecha (dia 1)",
       igual(d1["pdv"]["valor"] - d1["taxa_entrega"]["valor"] - d1["acrescimo"]["valor"]
             - d1["reclassificadas"]["valor"] + d1["so_botane"]["valor"], d1["botane"]["valor"])
       and igual(d1["diferenca"], 351 - 197))
checar("os documentos de cada motivo vêm listados",
       {x["documento"] for x in d1["documentos"]["taxas"]} == {d_entrega, d_balcao}
       and [x["documento"] for x in d1["documentos"]["so_botane"]] == [d_manual], d1["documentos"])
checar("cupom do PDV reclassificado: no PDV, fora da receita",
       igual(d2["reclassificadas"]["valor"], 33) and igual(d2["pdv"]["valor"], 113)
       and igual(d2["botane"]["valor"], 80), d2)
t = c["total"]
checar("o total soma os dias", igual(t["diferenca"], d1["diferenca"] + d2["diferenca"]), t)

print("5. o painel")
_s, p = chamar("GET", f"/vendas/painel?inicio={DIA1}&fim={DIA2}", token=token)
cp = p.get("conferencia_pdv") or {}
checar("o painel traz o total como o PDV", igual(cp.get("pdv", {}).get("valor"), 310) and cp.get("tem_pdv"), cp)
checar("as formas fecham com receita + taxas (sem diferença)",
       igual(p["por_pagamento"]["diferenca"], 0), p.get("por_pagamento"))
_s, pr = chamar("GET", f"/vendas/painel?inicio={DIA1}&fim={DIA2}&categorias=999999", token=token)
checar("com recorte não há conferência", (pr or {}).get("conferencia_pdv") is None, str(pr)[:200])

print("6. a comparação com o PDV relido")
from database import get_cursor  # noqa: E402
from services import conferencia_pdv  # noqa: E402

with get_cursor() as cur:
    cupons = [
        # o de entrega bate (144 pago = 119 + 25)
        {"documento": d_entrega, "data": date(1986, 3, 11), "cancelada": False,
         "pagamentos": [{"grupo": "PIX", "valor": 144}]},
        # o de balcão com valor diferente no PDV (pagou 60, troco 5 → 55; aqui 48 + 5 = 53)
        {"documento": d_balcao, "data": date(1986, 3, 11), "cancelada": False,
         "pagamentos": [{"grupo": "DINHEIRO", "valor": 60}, {"grupo": "TROCO", "valor": 5}]},
        # um que não entrou
        {"documento": f"CF{marca}X", "data": date(1986, 3, 12), "cancelada": False,
         "valor_total": 10, "pagamentos": []},
        # o comum foi cancelado no PDV depois
        {"documento": d_comum, "data": date(1986, 3, 12), "cancelada": True,
         "pagamentos": [{"grupo": "CREDITO", "valor": 80}]},
    ]
    cmp = conferencia_pdv.comparar_com_o_pdv(cur, 1, date(1986, 3, 11), date(1986, 3, 12), cupons)
checar("acha o que não entrou", [x["documento"] for x in cmp["faltam_no_botane"]] == [f"CF{marca}X"],
       cmp["faltam_no_botane"])
checar("acha os que estão a mais aqui (cancelado no PDV e o reclassificado ausente)",
       {x["documento"] for x in cmp["a_mais_no_botane"]} == {d_comum, d_reclass}, cmp["a_mais_no_botane"])
checar("acha o de valor diferente", [x["documento"] for x in cmp["valor_diferente"]] == [d_balcao]
       and igual(cmp["valor_diferente"][0]["diferenca"], -2), cmp["valor_diferente"])
checar("o dia do PDV soma o pago sem troco", igual(cmp["dias"][DIA1]["valor"], 199), cmp["dias"])
checar("não confere", cmp["confere"] is False)

print("7. o relatório")
st, arq = chamar("GET", f"/exportar/conferencia-pdv/dados?inicio={DIA1}&fim={DIA2}", token=token)
texto = json.dumps(arq, ensure_ascii=False, default=str)
checar("o relatório sai, com a diferença do dia 1", st == 200 and "154" in texto
       and "Taxa de entrega" in texto, (st, texto[:300]))

print("8. bordas")
st, _ = chamar("GET", f"/vendas/conferencia-pdv?inicio={DIA2}&fim={DIA1}", token=token)
checar("período invertido: 422", st == 422)
st, _ = chamar("POST", "/pdv/conferencia", {"inicio": DIA2, "fim": DIA1}, token=token)
checar("releitura com período invertido: 422", st == 422)
st, _ = chamar("POST", f"/pdv/sincronizar?desde={DIA2}&ate={DIA1}", token=token)
checar("busca do PDV com período invertido: 422", st == 422, st)
st, _ = chamar("POST", "/pdv/sincronizar?desde=2026-01-01&ate=2026-03-31", token=token)
checar("busca do PDV acima de 60 dias: 422 (e não corta calada)", st == 422, st)
st, _ = chamar("POST", f"/pdv/sincronizar?ate={DIA1}", token=token)
checar("busca com fim e sem início: 422", st == 422, st)

print("9. a releitura corrige o desconto que não foi gravado (06/12/2026)")
# O caso de 02/09/2026: itens 39,00, pago 19,50 no PDV, desconto zero aqui — a importação de antes de
# 03/09 não gravava o desconto, e o repetido nunca o atualizava.
d_desc = f"CF{marca}D"
importar(d_desc, DIA2, 39, pagamentos=[{"grupo": "CREDITO", "valor": 19.5}])
id_desc = id_da_venda(d_desc)
criadas.append(id_desc)
st, r = importar(d_desc, DIA2, 39, desconto=19.5, pagamentos=[{"grupo": "CREDITO", "valor": 19.5}])
_s, det = chamar("GET", f"/vendas/{id_desc}", token=token)
checar("o repetido do PDV corrige o desconto",
       r.get("repetidas") == 1 and len(r.get("descontos_corrigidos") or []) == 1, r)
checar("e o líquido vira itens − desconto (19,50)",
       igual(det.get("desconto"), 19.5) and igual(det.get("valor_total"), 19.5),
       (det.get("desconto"), det.get("valor_total")))
st, r = importar(d_desc, DIA2, 39, desconto=19.5, pagamentos=[{"grupo": "CREDITO", "valor": 19.5}])
checar("de novo, igual: nada a corrigir", not r.get("descontos_corrigidos"), r)
st, r = importar(d_manual, DIA1, 184, origem="MANUAL", desconto=10)
_s, det = chamar("GET", f"/vendas/{id_da_venda(d_manual)}", token=token)
checar("o lançado à mão não muda pela importação", igual(det.get("desconto"), 0), det.get("desconto"))

print(f"\n{ok} passaram, {len(falhas)} falharam")
for f in falhas:
    print("  -", f)
sys.exit(1 if falhas else 0)
