"""Gôndolas (176): os locais de exposição, o planograma (fixo, dia da semana, sazonal), a venda baixando da
gôndola, a reposição (transferir, produzir, comprar) e o fim do dia (fica, volta, sai).

🔑 Pedido do dono (02/12/2026). Escolhas dele: transfere com um clique depois de repor; enche até o alvo, com
ponto de reposição opcional; produto em duas gôndolas baixa da de maior prioridade; no fim do dia a pessoa
confirma o que fica, volta ou sai.

    python tests/smoke_gondolas.py        (API de pé na 9200)
"""

import atexit
import json
import sys
import time
import urllib.error
import urllib.request
import uuid
from datetime import date, timedelta

sys.path.insert(0, ".")
sys.path.insert(0, "tests")

from comum import garantir_cozinha  # noqa: E402
from database import get_cursor, init_pool  # noqa: E402

BASE = "http://127.0.0.1:9200"
ADMIN = ("admin@botane.com.br", "botane123")
ok = 0
falhas: list[str] = []


def chamar(metodo, caminho, corpo=None, token=None, bruto=False):
    req = urllib.request.Request(BASE + caminho, method=metodo)
    req.add_header("Content-Type", "application/json")
    req.add_header("X-Unidade", "1")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    dados = json.dumps(corpo, default=str).encode() if corpo is not None else None
    try:
        with urllib.request.urlopen(req, dados, timeout=60) as r:
            b = r.read()
            return r.status, (b if bruto else json.loads(b or b"null"))
    except urllib.error.HTTPError as e:
        b = e.read()
        try:
            return e.code, json.loads(b or b"null")
        except ValueError:
            return e.code, b


def checar(nome, condicao, detalhe=""):
    global ok
    if condicao:
        ok += 1
        print(f"  ok   {nome}")
    else:
        falhas.append(nome)
        print(f"  FALHA {nome} {str(detalhe)[:400]}")


_st, r = chamar("POST", "/auth/login", {"email": ADMIN[0], "senha": ADMIN[1]})
token = (r or {}).get("access_token")
checar("o administrador entra", bool(token))
init_pool()
marca = str(time.time_ns() // 100)[-6:]
hoje = date.today()
amanha = hoje + timedelta(days=1)
locais_novos: list[int] = []


def _limpar():
    with get_cursor() as cur:
        cur.execute("DELETE FROM gondola_itens WHERE id_local = ANY(%s)", (locais_novos,))
        cur.execute("UPDATE locais_estoque SET exposicao = false, id_local_abastece = NULL, ativo = false "
                    "WHERE id = ANY(%s)", (locais_novos,))


atexit.register(_limpar)


def local(nome):
    st, r = chamar("POST", "/locais", {"nome": f"{nome} {marca}", "tipo": "SECO"}, token=token)
    locais_novos.append(r["id"])
    return r["id"]


def novo(nome, **extra):
    st, r = chamar("POST", "/produtos", {"nome": f"{nome} {marca}", "tipo": "REVENDA", "um_estoque": "UN", **extra},
                   token=token)
    return r["id"]


def saldo(id_produto, id_local):
    with get_cursor() as cur:
        cur.execute("SELECT quantidade FROM estoque_saldos WHERE id_produto = %s AND id_local = %s", (id_produto, id_local))
        r = cur.fetchone()
    return float(r["quantidade"]) if r else 0.0


print("0. cenário: estoque, duas gôndolas, cerveja (comprada, com estoque), água (sem estoque) e salgado (produzido)")
est = local("Estoque gondola")
g1 = local("Geladeira")
g2 = local("Balcao")
cerveja = novo("Cerveja gondola")
agua = novo("Agua gondola")
salgado = novo("Salgado gondola", tipo="PRODUZIDO")
sem_estoque = novo("Servico gondola", controla_estoque=False)
chamar("POST", "/estoque/entradas", {"id_produto": cerveja, "quantidade": 30, "custo_unitario": 4, "id_local": est},
       token=token)
chamar("POST", "/estoque/entradas", {"id_produto": cerveja, "quantidade": 5, "custo_unitario": 4, "id_local": g1},
       token=token)

print("\n1. marcar as gôndolas")
st, r = chamar("PUT", f"/gondolas/locais/{g1}", {"exposicao": True, "id_local_abastece": est, "prioridade": 10},
               token=token)
checar("a geladeira vira gôndola, abastecida pelo estoque", st == 200 and r["exposicao"] is True, (st, r))
chamar("PUT", f"/gondolas/locais/{g2}", {"exposicao": True, "id_local_abastece": est, "prioridade": 20}, token=token)
checar("gôndola não se abastece dela mesma (400)",
       chamar("PUT", f"/gondolas/locais/{g1}", {"exposicao": True, "id_local_abastece": g1}, token=token)[0] == 400)
st, ls = chamar("GET", "/gondolas/locais", token=token)
checar("a lista mostra as gôndolas com o abastecimento",
       st == 200 and any(l["id"] == g1 and l["exposicao"] and l["id_local_abastece"] == est for l in ls), ls[:2])
cozinha = garantir_cozinha(chamar, token)
checar("sem a permissão, não configura (403)",
       chamar("PUT", f"/gondolas/locais/{g1}", {"exposicao": True}, token=cozinha)[0] == 403)

print("\n2. o planograma em três camadas")
item = lambda g, **k: chamar("POST", f"/gondolas/{g}/itens", k, token=token)  # noqa: E731
st, r = item(g1, id_produto=cerveja, tipo="FIXO", quantidade_alvo=12, ponto_reposicao=4)
checar("fixo: 12 cervejas, repor no 4", st == 201 and float(r["quantidade_alvo"]) == 12, (st, r))
checar("o mesmo produto fixo duas vezes: 409", item(g1, id_produto=cerveja, tipo="FIXO", quantidade_alvo=8)[0] == 409)
checar("ponto maior que o alvo: 400",
       item(g1, id_produto=agua, tipo="FIXO", quantidade_alvo=6, ponto_reposicao=6)[0] == 400)
checar("produto que não controla estoque: 400", item(g1, id_produto=sem_estoque, tipo="FIXO", quantidade_alvo=1)[0] == 400)
checar("dia da semana sem dias: 400", item(g1, id_produto=agua, tipo="SEMANA", dias=[], quantidade_alvo=2)[0] == 400)
checar("período invertido: 400", item(g1, id_produto=agua, tipo="PERIODO", data_de=amanha, data_ate=hoje,
                                      quantidade_alvo=2)[0] == 400)
st, r = item(g1, id_produto=cerveja, tipo="SEMANA", dias=[amanha.isoweekday()], quantidade_alvo=20)
checar("amanhã (dia da semana): 20 cervejas", st == 201 and r["dias"] == [amanha.isoweekday()], (st, r))
item(g1, id_produto=agua, tipo="FIXO", quantidade_alvo=6)
item(g1, id_produto=salgado, tipo="FIXO", quantidade_alvo=10)
item(g2, id_produto=cerveja, tipo="FIXO", quantidade_alvo=6)
checar("local que não é gôndola não recebe planograma (409)",
       item(est, id_produto=agua, tipo="FIXO", quantidade_alvo=1)[0] == 409)

print("\n3. o painel de reposição")
st, rep = chamar("GET", f"/gondolas/reposicao?data={hoje}", token=token)
linha = lambda g, p, rr=None: next((l for l in (rr or rep)["linhas"] if l["id_local"] == g and l["id_produto"] == p), {})  # noqa: E731
c1, c2, ag, sg = linha(g1, cerveja), linha(g2, cerveja), linha(g1, agua), linha(g1, salgado)
checar("geladeira: alvo 12, tem 5, repor 7, vem do estoque", float(c1.get("alvo", 0)) == 12
       and float(c1.get("na_gondola", 0)) == 5 and float(c1.get("transferir", 0)) == 7 and c1.get("id_local_origem") == est, c1)
checar("balcão: 6 a transferir do mesmo estoque (o que sobra depois da geladeira)",
       float(c2.get("transferir", 0)) == 6 and c2.get("acao_falta") is None, c2)
checar("água sem estoque: falta 6, comprar", float(ag.get("falta", 0)) == 6 and ag.get("acao_falta") == "COMPRAR", ag)
checar("salgado produzido sem estoque: falta 10, produzir", sg.get("acao_falta") == "PRODUZIR", sg)
checar("a ruptura marca o que está zerado (água, salgado, balcão) e não a geladeira (5 > ponto 4)",
       ag.get("ruptura") and sg.get("ruptura") and c2.get("ruptura") and not c1.get("ruptura"), rep["resumo"])
st, rep_amanha = chamar("GET", f"/gondolas/reposicao?data={amanha}", token=token)
checar("amanhã vale a camada do dia da semana: alvo 20", float(linha(g1, cerveja, rep_amanha).get("alvo", 0)) == 20,
       linha(g1, cerveja, rep_amanha))
item(g1, id_produto=cerveja, tipo="PERIODO", data_de=amanha, data_ate=amanha, quantidade_alvo=30)
st, rep_amanha = chamar("GET", f"/gondolas/reposicao?data={amanha}", token=token)
checar("o sazonal (período) passa por cima: alvo 30", float(linha(g1, cerveja, rep_amanha).get("alvo", 0)) == 30,
       linha(g1, cerveja, rep_amanha))
st, pdf = chamar("GET", f"/gondolas/reposicao.pdf?data={hoje}", token=token, bruto=True)
import fitz  # noqa: E402
texto = "".join(p.get_text() for p in fitz.open(stream=pdf, filetype="pdf")) if st == 200 else ""
checar("a lista de reposição do dia sai em PDF (onde pegar, para onde levar)",
       "Reposição das gôndolas" in texto and "Pegar em" in texto and f"CERVEJA GONDOLA {marca}" in texto.upper(), texto[:200])
from services import alertas  # noqa: E402
with get_cursor() as cur:
    chaves = [a["chave"] for a in alertas.levantar(cur, 1)]
checar("o alerta de ruptura aparece no Início", "gondolas.ruptura" in chaves, chaves)
checar("quem não repõe não vê o painel (403)", chamar("GET", "/gondolas/reposicao", token=cozinha)[0] == 403)

print("\n4. repor: as transferências de uma vez, depois de levar")
chave = f"rep-{marca}-{uuid.uuid4().hex[:12]}"
corpo = {"data": str(hoje), "chave": chave, "itens": [
    {"id_local": g1, "id_produto": cerveja, "id_local_origem": est, "quantidade": 7},
    {"id_local": g2, "id_produto": cerveja, "id_local_origem": est, "quantidade": 6}]}
st, r = chamar("POST", "/gondolas/reposicao", corpo, token=token)
checar("lança as duas transferências", st == 201 and r["transferencias"] == 2, (st, r))
checar("geladeira 12, balcão 6, estoque 17", (saldo(cerveja, g1), saldo(cerveja, g2), saldo(cerveja, est)) == (12, 6, 17),
       (saldo(cerveja, g1), saldo(cerveja, g2), saldo(cerveja, est)))
st, r = chamar("POST", "/gondolas/reposicao", corpo, token=token)
checar("toque duplo (a mesma chave) não transfere de novo", st == 201 and r["repetida"] and saldo(cerveja, g1) == 12, r)
st, r = chamar("POST", "/gondolas/reposicao/produzir",
               {"data": str(hoje), "itens": [{"id_produto": salgado, "quantidade": 10}]}, token=token)
checar("produzir o que falta: produto sem ficha volta como falha, sem derrubar", st == 201 and r["agendados"] == 0
       and len(r["falhas"]) == 1, (st, r))

print("\n5. a venda baixa da gôndola (a de maior prioridade)")
st, r = chamar("POST", "/vendas/importar", {"vendas": [{
    "data": str(hoje), "hora": "10:00:00", "documento": f"GOND-{marca}", "origem": "MANUAL", "canal": "BALCAO",
    "itens": [{"id_produto": cerveja, "quantidade": 2, "valor_unitario": 9}]}]}, token=token)
checar("a venda entra", st == 201 and r.get("importadas") == 1, (st, r))
checar("e saiu da geladeira (prioridade 10), não do balcão nem do estoque",
       (saldo(cerveja, g1), saldo(cerveja, g2), saldo(cerveja, est)) == (10, 6, 17),
       (saldo(cerveja, g1), saldo(cerveja, g2), saldo(cerveja, est)))

print("\n6. o fim do dia: fica, volta, sai")
st, fim = chamar("GET", f"/gondolas/encerramento?data={hoje}", token=token)
f1 = next((l for l in fim["linhas"] if l["id_local"] == g1 and l["id_produto"] == cerveja), {})
checar("a geladeira tem 10 cervejas; amanhã continuam lá, então a sugestão é FICA",
       float(f1.get("quantidade", 0)) == 10 and f1.get("sugestao") == "FICA", f1)
chave_fim = f"fim-{marca}-{uuid.uuid4().hex[:12]}"
st, r = chamar("POST", "/gondolas/encerramento", {"data": str(hoje), "chave": chave_fim, "itens": [
    {"id_local": g1, "id_produto": cerveja, "acao": "VOLTA", "quantidade": 4},
    {"id_local": g2, "id_produto": cerveja, "acao": "SAI", "quantidade": 1},
    {"id_local": g2, "id_produto": cerveja, "acao": "FICA", "quantidade": 5}]}, token=token)
checar("confirma: 1 volta, 1 sai, 1 fica", st == 201 and (r.get("volta"), r.get("sai"), r.get("fica")) == (1, 1, 1), (st, r))
checar("a geladeira devolveu 4 ao estoque (6 e 21) e o balcão perdeu 1 (5)",
       (saldo(cerveja, g1), saldo(cerveja, est), saldo(cerveja, g2)) == (6, 21, 5),
       (saldo(cerveja, g1), saldo(cerveja, est), saldo(cerveja, g2)))
with get_cursor() as cur:
    cur.execute("""SELECT m.tipo, pm.nome FROM estoque_movimentos m LEFT JOIN perda_motivos pm ON pm.id = m.id_motivo_perda
                    WHERE m.id_produto = %s AND m.id_local = %s AND m.tipo = 'SAIDA_PERDA'""", (cerveja, g2))
    perda = cur.fetchone()
checar("o que saiu é perda com o motivo 'sobra de vitrine'", perda and perda["nome"].upper() == "SOBRA DE VITRINE", perda)
st, r = chamar("POST", "/gondolas/encerramento", {"data": str(hoje), "chave": chave_fim, "itens": [
    {"id_local": g1, "id_produto": cerveja, "acao": "VOLTA", "quantidade": 4}]}, token=token)
checar("toque duplo não lança de novo", st == 201 and r["repetida"] and saldo(cerveja, g1) == 6, r)

print("\n7. tirar do planograma")
st, its = chamar("GET", f"/gondolas/{g1}/itens", token=token)
fixo_agua = next(i for i in its if i["id_produto"] == agua)
st, r = chamar("DELETE", f"/gondolas/{g1}/itens/{fixo_agua['id']}", token=token)
st, its2 = chamar("GET", f"/gondolas/{g1}/itens", token=token)
checar("a água sai do planograma da geladeira", st == 200 and all(i["id_produto"] != agua for i in its2), its2)

print("\n8. etapa 2: a conferência rápida (cega) acerta a gôndola")
st, conf = chamar("GET", f"/gondolas/{g1}/conferencia?data={hoje}", token=token)
cc = next((i for i in conf.get("itens", []) if i["id_produto"] == cerveja), {})
checar("lista o planograma do dia, sem o saldo do sistema (cega)",
       st == 200 and cc.get("no_planograma") and cc.get("saldo") is None and float(cc.get("alvo") or 0) == 20 - 8, cc)
checar("quem não confere não abre (403)", chamar("GET", f"/gondolas/{g1}/conferencia", token=cozinha)[0] == 403)
chave_conf = f"conf-{marca}-{uuid.uuid4().hex[:12]}"
st, r = chamar("POST", f"/gondolas/{g1}/conferencia", {"data": str(hoje), "chave": chave_conf, "itens": [
    {"id_produto": cerveja, "contado": 5}, {"id_produto": salgado, "contado": 0}, {"id_produto": agua, "contado": None}]},
               token=token)
checar("contou 5 cervejas (o sistema tinha 6): um ajuste, e o salgado conferido zerado",
       st == 201 and r["ajustes"] == 1 and r["conferidos"] == 2 and r["zerados"] == 1, (st, r))
checar("a geladeira passa a ter 5", saldo(cerveja, g1) == 5, saldo(cerveja, g1))
with get_cursor() as cur:
    cur.execute("""SELECT tipo, observacao FROM estoque_movimentos WHERE id_produto = %s AND id_local = %s
                    AND origem_tipo = 'GONDOLA' AND tipo LIKE 'AJUSTE%%' ORDER BY id DESC LIMIT 1""", (cerveja, g1))
    aj = dict(cur.fetchone() or {})
checar("o acerto é ajuste no razão, com o nome da conferência",
       aj.get("tipo") == "AJUSTE_INVENTARIO_SAIDA" and "Conferência da gôndola" in (aj.get("observacao") or ""), aj)
st, r = chamar("POST", f"/gondolas/{g1}/conferencia", {"data": str(hoje), "chave": chave_conf, "itens": [
    {"id_produto": cerveja, "contado": 1}]}, token=token)
checar("toque duplo não ajusta de novo", st == 201 and r["repetida"] and saldo(cerveja, g1) == 5, r)

print("\n9. etapa 2: os indicadores de ruptura")
st, ind = chamar("GET", f"/gondolas/indicadores?de={hoje}&ate={hoje}", token=token)
# O salgado ficou o dia inteiro vazio (ruptura); o balcão começou vazio mas foi reposto antes de vender (não conta).
checar("hoje: os itens planejados e quantos ficaram sem nada (o salgado; o balcão reposto não conta)",
       st == 200 and ind["item_dias"] >= 3 and ind["item_dias_ruptura"] >= 1 and ind["taxa"] is not None
       and all(pp["gondola"].upper() != f"BALCAO {marca}" for pp in ind["produtos"]), ind)
checar("os produtos que mais faltaram trazem o salgado (zerado e conferido zero)",
       any(pp["id_produto"] == salgado for pp in ind["produtos"]), ind["produtos"][:5])
checar("a sobra de vitrine soma a perda do fim do dia (1 cerveja)",
       float(ind["sobra"]["quantidade"]) >= 1 and any(f"CERVEJA GONDOLA {marca}" in s["produto"].upper()
                                                       for s in ind["sobra"]["itens"]), ind["sobra"])
checar("período invertido: 400", chamar("GET", f"/gondolas/indicadores?de={hoje}&ate={hoje - timedelta(days=1)}",
                                         token=token)[0] == 400)
st, dados = chamar("GET", f"/exportar/gondolas/dados?inicio={hoje}&fim={hoje}", token=token)
checar("o relatório 'Ruptura de gôndola' sai pelo catálogo, com a taxa no resumo",
       st == 200 and any(k == "Taxa de ruptura" for k, _ in dados.get("resumo", [])), (st, dados.get("resumo")))

print(f"\n{ok} passaram, {len(falhas)} falharam")
for x in falhas:
    print("  -", x)
sys.exit(1 if falhas else 0)
