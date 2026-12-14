"""Operação simples, etapa 1: a chave da tarefa basta para a tarefa (migração 169).

Cada tarefa é feita do começo ao fim por um usuário que tem SÓ a chave dela:

1. produzir: receitas, a conta da receita, produzir, ver o que fez — sem custo em lugar nenhum
2. transferir: onde o produto está, transferir, conferir o que lançou; a origem negativa avisa
3. perda: lança e não recebe o custo
4. pedir compra
5. contar: conta sem ver dinheiro, nem na folha; quem ajusta continua vendo
6. `estoque.saidas` sozinha não produz mais (a produção tem chave própria)
7. o histórico separa o que a equipe lançou do automático das vendas
8. Início e Alertas mostram o mesmo a cada pessoa: só o que ela pode resolver
9. a busca acha com e sem acento, com as palavras em qualquer ordem; `%` e `_` são texto; o
   código exato vem primeiro
10. o 403 diz o que fazer
11. a receita vencida não é oferecida: a produção usa só a vigente

    python tests/smoke_operacional.py       (API de pé na 9200)
"""

import atexit
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, "tests")
from comum import garantir_local  # noqa: E402

BASE = os.environ.get("BOTANE_API", "http://127.0.0.1:9200")
ADMIN = ("admin@botane.com.br", "botane123")
SENHA = "tarefa12345"
marca = str(int(time.time()))[-7:]
ok = 0
falhas: list[str] = []


def chamar(metodo, caminho, corpo=None, token=None, texto=False):
    req = urllib.request.Request(
        BASE + urllib.parse.quote(caminho, safe="/?=&%"), method=metodo)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    dados = json.dumps(corpo, default=str).encode() if corpo is not None else None
    try:
        with urllib.request.urlopen(req, dados, timeout=90) as r:
            bruto = r.read()
            return r.status, bruto.decode("utf-8-sig") if texto else json.loads(bruto or b"null")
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
    """Todo campo `custo…` preenchido, em qualquer nível. ⚠️ `custo_provisorio` não é valor."""
    if isinstance(dados, list):
        return [c for d in dados for c in custos_em(d)]
    if isinstance(dados, dict):
        daqui = [(k, v) for k, v in dados.items()
                 if k.startswith("custo") and k != "custo_provisorio" and v is not None]
        return daqui + [c for v in dados.values() for c in custos_em(v)]
    return []


st, r = chamar("POST", "/auth/login", {"email": ADMIN[0], "senha": ADMIN[1]})
if st != 200:
    print("API não respondeu ao login:", st, r)
    sys.exit(1)
adm = r["access_token"]
criados: dict = {"usuarios": [], "papeis": [], "produtos": [], "locais": [],
                 "inventarios": [], "pedidos": []}


def _limpar():
    for i in criados["inventarios"]:
        chamar("DELETE", f"/inventarios/{i}", token=adm)
    for i in criados["pedidos"]:
        chamar("POST", f"/ordens-compra/{i}/cancelar", {}, token=adm)
    for i in criados["usuarios"]:
        # ⚠️ Excluir usuário é lógico e o papel continua preso a ele (409): solta antes.
        chamar("PUT", f"/usuarios/{i}", {"papeis": []}, token=adm)
        chamar("DELETE", f"/usuarios/{i}", token=adm)
    for i in criados["papeis"]:
        chamar("DELETE", f"/papeis/{i}", token=adm)
    for i in criados["produtos"]:
        chamar("DELETE", f"/produtos/{i}", token=adm)
    for i in criados["locais"]:
        chamar("DELETE", f"/locais/{i}", token=adm)


atexit.register(_limpar)


def pessoa(nome: str, *chaves: str) -> str:
    """O token de alguém que tem SÓ estas chaves."""
    st, p = chamar("POST", "/papeis", {"nome": f"SO {nome} {marca}",
                                       "permissoes": list(chaves)}, token=adm)
    criados["papeis"].append((p or {}).get("id"))
    email = f"so.{nome}.{marca}@exemplo.com.br"
    st, u = chamar("POST", "/usuarios", {"nome": f"So {nome}", "email": email, "senha": SENHA,
                                         "papeis": [{"id_papel": p["id"]}]}, token=adm)
    criados["usuarios"].append((u or {}).get("id"))
    st, r = chamar("POST", "/auth/login", {"email": email, "senha": SENHA})
    t = (r or {}).get("access_token")
    st, eu = chamar("GET", "/auth/me", token=t)
    # 213 (14/12/2026): todo papel nasce com o conector do Claude (`integracao.claude`), que não dá acesso a nada
    # além das outras chaves da pessoa.
    checar(f"quem só vai {nome} tem exatamente a chave da tarefa (e o conector do Claude)",
           set((eu or {}).get("permissoes", [])) == set(chaves) | {"integracao.claude"}, (st, eu))
    return t


print("0. cenário")
principal = garantir_local(chamar, adm)
local = {}
for nome in ("FRIA", "SECA"):
    st, l = chamar("POST", "/locais", {"nome": f"OP {nome} {marca}", "tipo": "SECO"}, token=adm)
    local[nome] = l["id"]
    criados["locais"].append(l["id"])


def produto(nome, **campos):
    corpo = {"nome": nome, "tipo": "INSUMO", "um_estoque": "KG", "status": "ATIVO"} | campos
    st, p = chamar("POST", "/produtos", corpo, token=adm)
    criados["produtos"].append((p or {}).get("id"))
    return p["id"]


farinha = produto(f"FARINHA OP {marca}")
for onde in (local["FRIA"], local["SECA"]):
    st, _ = chamar("POST", "/estoque/entradas", {
        "id_produto": farinha, "quantidade": 10, "custo_unitario": 4, "id_local": onde}, token=adm)
bolo = produto(f"BOLO OP {marca}", tipo="PRODUZIDO", um_estoque="UN", producao_propria=True,
               id_local_padrao=local["FRIA"])
st, fi = chamar("POST", "/fichas", {
    "id_produto": bolo, "rendimento_qtd": 10, "rendimento_um": "UN", "porcoes": 10,
    "itens": [{"id_insumo": farinha, "qtd_bruta": 1, "um": "KG"}]}, token=adm)
st, _ = chamar("POST", f"/fichas/{(fi or {}).get('id')}/homologar", {}, token=adm)
checar("a ficha está homologada e a farinha está em dois locais", st == 200, st)

print("\n1. produzir, só com producao.registrar")
t = pessoa("produzir", "producao.registrar")
st, rec = chamar("GET", "/producao-agenda/receitas", token=t)
checar("recebe as receitas", st == 200 and any(x["id_produto"] == bolo for x in rec or []), st)
checar("uma linha por produto", len({x["id_produto"] for x in rec}) == len(rec))
checar("as receitas não trazem custo", not custos_em(rec), custos_em(rec)[:2])
st, prev = chamar("GET", f"/producao-agenda/necessario?id_produto={bolo}&quantidade=2"
                         "&medida=RECEITAS", token=t)
checar("lê a conta: 2 receitas = 20 UN", st == 200 and prev["quantidade"] == 20, (st, prev))
checar("a conta vem sem custo", not custos_em(prev), custos_em(prev)[:3])
st, feito = chamar("POST", "/estoque/producoes", {
    "id_produto": bolo, "quantidade": 1, "medida": "RECEITAS"}, token=t)
checar("produz", st == 201 and feito.get("quantidade") == 10, (st, feito))
checar("a resposta vem sem custo", not custos_em(feito), custos_em(feito)[:3])
st, prev_adm = chamar("GET", f"/producao-agenda/necessario?id_produto={bolo}&quantidade=1",
                      token=adm)
checar("quem vê custo continua recebendo", bool(custos_em(prev_adm)), prev_adm)
st, minhas = chamar("GET", "/estoque/producoes", token=t)
checar("vê só a produção que fez, sem custo",
       st == 200 and [x["id"] for x in minhas] == [feito["id"]] and not custos_em(minhas),
       (st, minhas))
st, _ = chamar("GET", "/estoque/producoes?origem=VENDAS", token=t)
checar("e não troca isso pelo filtro", [x["id"] for x in _ or []] == [feito["id"]], _)
for rota in ("/estoque/saldos", "/estoque/movimentos", "/producao-agenda"):
    st, _ = chamar("GET", rota, token=t)
    checar(f"{rota} continua fechado (403)", st == 403, st)
st, _ = chamar("POST", "/estoque/saidas", {"id_produto": farinha, "quantidade": 1,
               "tipo": "SAIDA_CONSUMO_INTERNO", "id_local": local["FRIA"]}, token=t)
checar("quem só produz não dá saída avulsa (403)", st == 403, st)
st, _ = chamar("POST", f"/estoque/producoes/{feito['id']}/estornar", {}, token=t)
checar("nem estorna (403)", st == 403, st)

print("\n2. transferir, só com estoque.transferencias")
t = pessoa("transferir", "estoque.transferencias")
st, onde = chamar("GET", f"/produtos/{farinha}/locais", token=t)
com_saldo = {x["id_local"] for x in onde or [] if float(x["quantidade"]) != 0}
checar("vê os dois locais e a quantidade, sem custo",
       st == 200 and {local["FRIA"], local["SECA"]} <= com_saldo and not custos_em(onde),
       (st, onde))
corpo = {"id_produto": farinha, "quantidade": 1, "id_local_origem": local["FRIA"],
         "id_local_destino": local["SECA"]}
st, r = chamar("POST", "/estoque/transferencias", corpo, token=t)
checar("transfere sem aviso quando há saldo",
       st == 201 and r["origem_negativa"] is False and "Atenção" not in r["message"], (st, r))
st, ult = chamar("GET", "/estoque/lancamentos-manuais", token=t)
checar("confere os próprios lançamentos (as duas pontas), sem custo",
       st == 200 and len(ult) == 2 and {x["tipo"] for x in ult} == {
           "TRANSFERENCIA_SAIDA", "TRANSFERENCIA_ENTRADA"} and not custos_em(ult), (st, ult))
st, todos = chamar("GET", "/estoque/lancamentos-manuais", token=adm)
checar("quem tem saldos vê os de todos, com custo",
       st == 200 and {x["id"] for x in ult} <= {x["id"] for x in todos} and custos_em(todos),
       st)
st, r = chamar("POST", "/estoque/transferencias", corpo | {"quantidade": 500}, token=t)
checar("sem saldo continua PERMITIDO, e avisa",
       st == 201 and r["origem_negativa"] is True and "negativo" in r["message"], (st, r))
chamar("POST", "/estoque/transferencias", {
    "id_produto": farinha, "quantidade": 500, "id_local_origem": local["SECA"],
    "id_local_destino": local["FRIA"]}, token=adm)

print("\n3. perda, só com estoque.perdas")
t = pessoa("perder", "estoque.perdas")
st, motivos = chamar("GET", "/estoque/motivos-perda", token=t)
st, r = chamar("POST", "/estoque/saidas", {
    "id_produto": farinha, "quantidade": 0.5, "tipo": "SAIDA_PERDA", "id_local": local["SECA"],
    "id_motivo_perda": motivos[0]["id"], "observacao": "caiu no teste"}, token=t)
checar("lança a perda e não recebe o custo", st == 201 and not custos_em(r), (st, r))

print("\n4. pedir compra, só com compras.ordem_solicitar")
t = pessoa("pedir", "compras.ordem_solicitar")
st, r = chamar("POST", "/ordens-compra", {"id_produto": farinha, "quantidade": 2, "um": "KG"},
               token=t)
if (r or {}).get("id"):
    criados["pedidos"].append(r["id"])
checar("pede", st == 201, (st, r))
st, _ = chamar("GET", "/ordens-compra?status=AGUARDANDO", token=t)
checar("e acompanha o pedido", st == 200 and len(_) == 1, (st, _))

print("\n5. contar, só com estoque.inventario")
st, inv = chamar("POST", "/inventarios", {"locais": [local["SECA"]], "produtos": [farinha],
                                          "cega": False}, token=adm)
id_inv = (inv or {}).get("id")
criados["inventarios"].append(id_inv)
checar("quem monta a contagem vê o valor", st == 201 and inv["diferenca_valor"] is not None,
       (st, inv))
t = pessoa("contar", "estoque.inventario")
st, vista = chamar("GET", f"/inventarios/{id_inv}", token=t)
checar("abre a contagem e vê a quantidade do sistema (não é cega)",
       st == 200 and vista["itens"][0]["qtd_sistema"] is not None, (st, vista))
checar("sem custo nem diferença em reais",
       not custos_em(vista) and vista["diferenca_valor"] is None, custos_em(vista))
st, r = chamar("PUT", f"/inventarios/{id_inv}/contagem", {"itens": [
    {"id_produto": farinha, "id_local": local["SECA"], "qtd_contada": 3}]}, token=t)
checar("grava a contagem, e a resposta também vem sem dinheiro",
       st == 200 and r["contados"] == 1 and not custos_em(r) and r["diferenca_valor"] is None,
       (st, r))
st, folha = chamar("GET", f"/exportar/inventario/{id_inv}.csv", token=t, texto=True)
checar("a folha dele não tem custo nem impacto",
       st == 200 and "Custo médio" not in folha and "Impacto" not in folha, (st, folha))
st, folha = chamar("GET", f"/exportar/inventario/{id_inv}.csv", token=adm, texto=True)
checar("a de quem vê custo tem", st == 200 and "Custo médio" in folha and "Impacto" in folha, st)
st, _ = chamar("POST", f"/inventarios/{id_inv}/fechar", {}, token=t)
checar("quem conta não fecha (403)", st == 403, st)

print("\n6. dar saída e produzir são tarefas diferentes")
t = pessoa("dar-saida", "estoque.saidas")
st, _ = chamar("POST", "/estoque/producoes", {"id_produto": bolo, "quantidade": 1}, token=t)
checar("só com estoque.saidas não produz (403)", st == 403, st)
st, papeis = chamar("GET", "/papeis", token=adm)
for nome in ("Administrador", "Gerente", "Cozinha", "Conferente / Estoque"):
    p = next(x for x in papeis if x["nome"] == nome)
    checar(f"{nome}, que já produzia, recebeu a chave nova",
           "producao.registrar" in p["permissoes"], p["permissoes"])

print("\n7. o histórico separa a equipe das vendas")
st, equipe = chamar("GET", "/estoque/producoes?origem=EQUIPE&limite=200", token=adm)
checar("EQUIPE só traz as lançadas por gente, e a de agora está lá",
       st == 200 and all(x["id_venda"] is None for x in equipe)
       and feito["id"] in {x["id"] for x in equipe}, st)
st, vendas = chamar("GET", "/estoque/producoes?origem=VENDAS&limite=200", token=adm)
checar("VENDAS só traz as automáticas",
       st == 200 and all(x["id_venda"] is not None for x in vendas), st)
st, _ = chamar("GET", "/estoque/producoes?origem=OUTRA", token=adm)
checar("origem desconhecida é recusada (422)", st == 422, st)

print("\n8. Início e Alertas falam a mesma coisa")
t = pessoa("olhar", "estoque.inventario")
st, ini = chamar("GET", "/inicio", token=t)
checar("quem só conta não recebe pendência dos outros", st == 200 and ini["alertas"] == [],
       [a["chave"] for a in (ini or {}).get("alertas", [])])
checar("nem os números das telas que não abre",
       all(ini["operacao"][c] is None for c in (
           "produtos", "fichas", "notas_abertas", "itens_a_vincular", "vencendo",
           "abaixo_minimo")), ini["operacao"])
for quem, tok in (("admin", adm), ("quem só conta", t)):
    st, a = chamar("GET", "/inicio", token=tok)
    st, b = chamar("GET", "/alertas", token=tok)
    checar(f"as duas listas batem para {quem}",
           {x["chave"] for x in a["alertas"]} == {x["chave"] for x in b}, st)
st, a = chamar("GET", "/inicio", token=adm)
checar("o admin continua vendo os números", a["operacao"]["produtos"] is not None)

print("\n9. a busca de produto")
com = produto(f"PÃO DE AÇÚCAR MACIO {marca}")
sem = produto(f"PAO INTEGRAL MACIO {marca}")
exato = produto(f"ZZ CODIGO CURTO {marca}", codigo=f"7{marca}")
produto(f"AA 7{marca}0 NO NOME")


def busca(termo, rota="/produtos?limite=50&busca="):
    st, l = chamar("GET", rota + urllib.parse.quote(termo, safe=""), token=adm)
    return [x["id"] for x in l] if st == 200 else [("erro", st, l)]


for termo in (f"pão {marca}", f"pao {marca}", f"PÃO {marca}", f"Pao  {marca} "):
    checar(f"“{termo}” acha os dois", {com, sem} == set(busca(termo)), busca(termo))
checar("as palavras em qualquer ordem", busca(f"macio acucar pão {marca}") == [com],
       busca(f"macio acucar pão {marca}"))
checar("todas as palavras têm de bater", busca(f"pao chocolate {marca}") == [])
checar("% e _ são texto, não curinga", busca(f"%{marca}") == [] and busca(f"pao_{marca}") == [])
checar("a barra invertida não quebra", busca(f"a\\{marca}") == [], busca(f"a\\{marca}"))
checar("o código exato vem primeiro", busca(f"7{marca}")[:1] == [exato], busca(f"7{marca}"))
# ⚠️ Compara com a lista sem busca: numa base nova não há 50 produtos.
checar("a busca vazia continua trazendo a lista",
       len(busca("")) == len(busca("", "/produtos?limite=50&x=")) > 0)
st, _ = chamar("POST", "/estoque/entradas", {"id_produto": com, "quantidade": 1,
               "custo_unitario": 1, "id_local": local["SECA"]}, token=adm)
for rota in ("/estoque/saldos", "/estoque/movimentos", "/estoque/saldos-agrupados",
             "/estoque/saldos-rede"):
    st, l = chamar("GET", f"{rota}?busca=" + urllib.parse.quote(f"acucar pão {marca}", safe=""),
                   token=adm)
    checar(f"{rota} usa a mesma regra",
           st == 200 and len(l) == 1 and l[0]["id_produto"] == com, (st, l))

print("\n10. o 403 diz o que fazer")
st, r = chamar("GET", "/estoque/saldos", token=t)
checar("manda falar com o gestor, e diz qual permissão",
       st == 403 and "gestor" in r["detail"] and "estoque.saldos" in r["detail"], (st, r))

print("\n11. a receita vencida não é oferecida")
# ⚠️ Direto no banco: homologar outra versão ARQUIVA a antiga, então "homologada e vencida" não
# nasce pela tela. É estado de base importada ou acertada à mão.
sys.path.insert(0, os.getcwd())
from database import get_cursor, init_pool  # noqa: E402

try:
    init_pool()
except Exception:  # noqa: BLE001 — o pool já estava de pé
    pass
t = pessoa("vencida", "producao.registrar")
oferece = lambda: bolo in [x["id_produto"] for x in chamar(  # noqa: E731
    "GET", "/producao-agenda/receitas", token=t)[1]]
checar("vigente, é oferecida", oferece())
with get_cursor() as cur:
    cur.execute("UPDATE fichas_tecnicas SET vigente_ate = current_date WHERE id = %s", (fi["id"],))
checar("vencida, não é", not oferece())
st, r = chamar("POST", "/estoque/producoes", {"id_produto": bolo, "quantidade": 1}, token=t)
checar("e a produção a recusa mesmo", st == 400, (st, r))
with get_cursor() as cur:
    cur.execute("UPDATE fichas_tecnicas SET vigente_ate = NULL WHERE id = %s", (fi["id"],))

print(f"\n{ok} ok, {len(falhas)} falha(s)")
for f in falhas:
    print("  -", f)
sys.exit(1 if falhas else 0)
