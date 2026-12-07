"""A taxa de entrega por cidade e bairro, as cidades/bairros oficiais e os endereços do cliente (197/198, 07/12/2026).

O que este arquivo cobra:
1. a busca fixa de cidades (sem acento, SC primeiro) e os bairros oficiais de Blumenau
2. o produto "Taxa de entrega": a tabela POR LOJA (cidades, padrão, bairros — o bairro novo nasce na cidade)
3. o catálogo aponta o produto e a entrega grátis; o cardápio público traz as regras
4. o cadastro do cliente guarda a cidade DA LISTA (texto fora dela é recusado)
5. o pedido: bairro com valor próprio, bairro fora da lista = padrão da cidade, cidade fora = recusa com a lista,
   grátis acima do valor; o endereço guardado aparece com o número escondido e serve ao pedido seguinte
6. o CEP (sem rede: a consulta é trocada aqui) trava rua, bairro e cidade

    python tests/smoke_entrega.py      (API de pé na 9200)
"""

import json
import random
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, ".")
sys.path.insert(0, "tests")

from comum import preservar_reserva  # noqa: E402
from database import get_cursor, init_pool  # noqa: E402

BASE = "http://127.0.0.1:9200"
ADMIN = ("admin@botane.com.br", "botane123")
ok = 0
falhas: list[str] = []
_pool = False


def chamar(metodo, caminho, corpo=None, token=None):
    if caminho.startswith("/publico") and _pool:
        with get_cursor() as cur:
            cur.execute("DELETE FROM reserva_tentativas")
    req = urllib.request.Request(BASE + urllib.parse.quote(caminho, safe="/?=&"), method=metodo)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    dados = json.dumps(corpo, default=str).encode() if corpo is not None else None
    try:
        with urllib.request.urlopen(req, dados, timeout=60) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"null")
        except json.JSONDecodeError:
            return e.code, None


def checar(nome, cond, detalhe=""):
    global ok
    if cond:
        ok += 1
        print(f"  ok   {nome}")
    else:
        falhas.append(nome)
        print(f"  FALHA {nome} {detalhe}")


_st, r = chamar("POST", "/auth/login", {"email": ADMIN[0], "senha": ADMIN[1]})
token = r["access_token"]
init_pool()
_pool = True
MARCA = str(time.time_ns() // 100)[-6:]
_st, eu = chamar("GET", "/auth/me", token=token)
U = (eu.get("unidades") or [{}])[0].get("id") or 1
preservar_reserva(U)
_st, par = chamar("GET", f"/unidades/{U}/parametros", token=token)
chamar("PUT", f"/unidades/{U}/parametros", {**par, "reservas_ligado": True}, token)
with get_cursor() as cur:
    cur.execute("DELETE FROM reserva_bloqueios WHERE id_unidade = %s", (U,))
    cur.execute("DELETE FROM reserva_dias_especiais WHERE id_unidade = %s", (U,))
    for d in range(1, 8):
        cur.execute("""INSERT INTO reserva_horarios (id_unidade, dia_semana, aberto, abre, fecha, ultima_reserva)
                       VALUES (%s, %s, true, '00:00', '23:59', '23:00')
                       ON CONFLICT (id_unidade, dia_semana) DO UPDATE
                          SET aberto = true, abre = '00:00', fecha = '23:59', ultima_reserva = '23:00'""", (U, d))
    cur.execute("SELECT id FROM cidades WHERE nome = 'Blumenau' AND uf = 'SC'")
    BLU = cur.fetchone()["id"]
    cur.execute("SELECT id FROM cidades WHERE nome = 'Gaspar' AND uf = 'SC'")
    GAS = cur.fetchone()["id"]
    cur.execute("SELECT id FROM cidades WHERE nome = 'Indaial' AND uf = 'SC'")
    IND = cur.fetchone()["id"]

print("1. cidades e bairros")
st, l = chamar("GET", "/publico/cidades?busca=blume")
checar("'blume' acha Blumenau/SC primeiro", st == 200 and l and l[0]["nome"] == "Blumenau" and l[0]["uf"] == "SC", l)
st, l = chamar("GET", "/publico/cidades?busca=sao jose dos")
checar("sem acento acha 'São José dos …'", st == 200 and any(c["nome"].startswith("São José dos") for c in l), l)
st, l = chamar("GET", "/publico/cidades?busca=b")
checar("uma letra só não busca", st == 200 and l == [])
st, bairros = chamar("GET", f"/publico/cidades/{BLU}/bairros")
nomes = {b["nome"]: b["id"] for b in bairros or []}
checar("Blumenau tem os bairros oficiais (Itoupavazinha, Velha, Centro…)",
       st == 200 and {"Itoupavazinha", "Velha", "Centro", "Garcia"} <= set(nomes), list(nomes)[:10])
ITOUPAVAZINHA, CENTRO = nomes.get("Itoupavazinha"), nomes.get("Centro")

print("\n2. o produto de taxa de entrega e a tabela da loja")
_st, p = chamar("POST", "/produtos", {"nome": f"ENTREGA TESTE {MARCA}", "tipo": "SERVICO", "um_estoque": "UN",
                                       "controla_estoque": False}, token)
ID_P = p["id"]
TABELA = {"cidades": [
    {"id_cidade": BLU, "valor": 30, "bairros": [{"id_bairro": ITOUPAVAZINHA, "valor": 15},
                                                 {"nome": f"Bairro Novo {MARCA}", "valor": 22}]},
    {"id_cidade": GAS, "valor": 50, "bairros": []}]}
st, r = chamar("PUT", f"/entrega/produtos/{ID_P}/tabela", TABELA, token)
checar("sem marcar 'Taxa de entrega', a tabela é recusada (409)", st == 409, (st, r))
_st, atual = chamar("GET", f"/produtos/{ID_P}", token=token)
st, r = chamar("PUT", f"/produtos/{ID_P}", {**atual, "taxa_entrega": True}, token)
checar("marca o serviço como Taxa de entrega", st == 200, (st, r))
st, lista_p = chamar("GET", "/entrega/produtos", token=token)
checar("e ele aparece na lista dos produtos de entrega", st == 200 and any(x["id"] == ID_P for x in lista_p))
st, r = chamar("PUT", f"/entrega/produtos/{ID_P}/tabela", TABELA, token)
blu = next((c for c in (r or {}).get("cidades", []) if c["id_cidade"] == BLU), {})
checar("a tabela salva: Blumenau 30 com 2 bairros, Gaspar 50",
       st == 200 and blu.get("valor") == 30 and len(blu.get("bairros", [])) == 2
       and any(c["id_cidade"] == GAS and c["valor"] == 50 for c in r["cidades"]), (st, r))
novo = next((b for b in blu.get("bairros", []) if b["nome"].startswith("Bairro Novo")), {})
with get_cursor() as cur:
    cur.execute("SELECT origem, id_cidade FROM bairros WHERE id = %s", (novo.get("id_bairro"),))
    b = cur.fetchone()
checar("o bairro digitado nasceu na cidade, com origem CASA", b and b["origem"] == "CASA" and b["id_cidade"] == BLU, b)
st, r = chamar("PUT", f"/entrega/produtos/{ID_P}/tabela",
               {"cidades": [{"id_cidade": BLU, "valor": 1}, {"id_cidade": BLU, "valor": 2}]}, token)
checar("cidade repetida é recusada", st == 422, st)
st, r = chamar("GET", f"/entrega/produtos/{ID_P}/tabela", token=token)
checar("e a tabela continua a de antes", st == 200 and len(r["cidades"]) == 2, r)

print("\n3. o catálogo aponta o produto")
_st, cat = chamar("POST", "/catalogos", {"nome": f"Entrega {MARCA}", "origem": "PRODUTOS", "situacao": "ATIVO"}, token)
ID_CAT = cat["id"]
_st, g = chamar("POST", f"/catalogos/{ID_CAT}/categorias", {"nome": "Bolos"}, token)
_st, pb = chamar("POST", "/produtos", {"nome": f"BOLO ENTREGA {MARCA}", "tipo": "INSUMO", "um_estoque": "UN",
                                        "controla_estoque": False}, token)
_st, atual = chamar("GET", f"/produtos/{pb['id']}", token=token)
chamar("PUT", f"/produtos/{pb['id']}", {**atual, "integrado_pdv": True, "preco_venda": 40}, token)
_st, it = chamar("POST", f"/catalogos/categorias/{g['id']}/itens", {"id_produto": pb["id"]}, token)
ITEM = it["id"]
CFG = {"aceita": True, "retirada": True, "entrega": True, "taxa_entrega": 9, "pedido_minimo": 0,
       "antecedencia_min": 30, "antecedencia_max_dias": 7, "pagamentos": ["ENTREGA"],
       "id_produto_entrega": ID_P, "entrega_gratis_acima": 100}
st, r = chamar("PUT", f"/pedidos/config/{ID_CAT}", {**CFG, "id_produto_entrega": pb["id"]}, token)
checar("produto que não é de entrega é recusado", st == 422, (st, r))
st, r = chamar("PUT", f"/pedidos/config/{ID_CAT}", CFG, token)
checar("o catálogo guarda o produto e a entrega grátis",
       st == 200 and r.get("id_produto_entrega") == ID_P and r.get("entrega_gratis_acima") == 100, (st, r))
st, r = chamar("GET", f"/publico/{U}/catalogos/{ID_CAT}")
ent = ((r or {}).get("pedidos") or {}).get("entrega") or {}
checar("o cardápio público traz as regras (por endereço, cidades e grátis acima)",
       ent.get("por_endereco") is True and ent.get("gratis_acima") == 100 and len(ent.get("cidades", [])) == 2, ent)

print("\n4. o cadastro do cliente com a cidade da lista")
FONE = f"4798{random.randint(1000000, 9999999)}"
st, r = chamar("POST", f"/publico/{U}/cliente", {"telefone": FONE, "nome": f"Entrega {MARCA}", "genero": "FEMININO",
                                                 "cidade": "Cidade Que Nao Existe", "nascimento": "1990-01-01",
                                                 "aceite_termo": True})
checar("cidade fora da lista é recusada (422)", st == 422 and "lista" in str(r), (st, r))
st, r = chamar("POST", f"/publico/{U}/cliente", {"telefone": FONE, "nome": f"Entrega {MARCA}", "genero": "FEMININO",
                                                 "cidade": "blumenau", "nascimento": "1990-01-01",
                                                 "aceite_termo": True})
checar("'blumenau' entra", st == 200, (st, r))
with get_cursor() as cur:
    cur.execute("SELECT cidade, id_cidade FROM reserva_clientes WHERE telefone = %s", (FONE,))
    c = cur.fetchone()
checar("gravada como 'Blumenau' com o código do IBGE", c and c["cidade"] == "Blumenau" and c["id_cidade"] == BLU, c)

print("\n5. o pedido com entrega")
n = [0]


def pedido(endereco=None, id_endereco=None, qtd=1):
    n[0] += 1
    corpo = {"telefone": FONE, "chave": f"entrega-{MARCA}-{n[0]}", "modo": "ENTREGA", "forma_pagamento": "ENTREGA",
             "itens": [{"id_item": ITEM, "quantidade": qtd}]}
    if endereco:
        corpo["endereco_novo"] = endereco
    if id_endereco:
        corpo["id_endereco"] = id_endereco
    return chamar("POST", f"/publico/{U}/catalogos/{ID_CAT}/pedido", corpo)


st, r = pedido()
checar("sem endereço é recusado", st == 400, (st, r))
st, r = pedido({"id_cidade": BLU, "id_bairro": ITOUPAVAZINHA, "logradouro": "Rua das Palmeiras", "numero": "120",
                "complemento": "casa 2", "apelido": "Casa", "salvar": True})
checar("Itoupavazinha paga o valor do bairro (15)", st == 201 and r.get("taxa_entrega") == 15, (st, r))
st, r = pedido({"id_cidade": BLU, "id_bairro": CENTRO, "logradouro": "Rua XV", "numero": "1", "salvar": False})
checar("bairro sem valor próprio paga o padrão de Blumenau (30)", st == 201 and r.get("taxa_entrega") == 30, (st, r))
st, r = pedido({"id_cidade": IND, "logradouro": "Rua A", "numero": "1", "salvar": False})
checar("cidade fora da tabela é recusada, dizendo onde a casa entrega",
       st == 400 and "Blumenau" in str(r) and "Gaspar" in str(r), (st, r))
st, r = pedido({"id_cidade": GAS, "logradouro": "Rua B", "numero": "5", "salvar": False}, qtd=3)
checar("acima de R$ 100 a entrega sai grátis (3 × 40)", st == 201 and r.get("taxa_entrega") == 0 and r.get("total") == 120,
       (st, r))
st, m = chamar("POST", f"/publico/{U}/enderecos/meus", {"telefone": FONE})
ends = (m or {}).get("enderecos", [])
checar("só o marcado para guardar ficou na lista", st == 200 and len(ends) == 1 and ends[0]["apelido"] == "Casa", m)
checar("e a lista esconde o número", ends and ends[0]["numero"] == "•••" and "120" not in json.dumps(ends), ends)
st, r = pedido(id_endereco=ends[0]["id"] if ends else None)
checar("o pedido seguinte só escolhe o endereço guardado (15 de novo)", st == 201 and r.get("taxa_entrega") == 15, (st, r))
with get_cursor() as cur:
    cur.execute("""SELECT endereco, id_cidade_entrega, id_bairro_entrega, id_endereco FROM pedidos
                    WHERE id_unidade = %s AND numero = %s""", (U, r.get("numero")))
    pd = cur.fetchone()
checar("a casa vê o endereço por extenso, com bairro e cidade",
       pd and "Rua das Palmeiras, 120, casa 2" in pd["endereco"] and "Itoupavazinha" in pd["endereco"]
       and pd["id_cidade_entrega"] == BLU and pd["id_bairro_entrega"] == ITOUPAVAZINHA, pd)
st, r = chamar("POST", f"/publico/{U}/enderecos/{ends[0]['id'] if ends else 0}/remover", {"telefone": FONE})
checar("tira o endereço da lista", st == 200 and r.get("enderecos") == [], (st, r))
st, r = pedido(id_endereco=ends[0]["id"] if ends else None)
checar("e o tirado não serve mais", st == 404, (st, r))

print("\n5b. a tabela por partes: grupo de bairros (07/12/2026) — a tela em grupo e o conector")
B5 = [nomes[n] for n in ("Velha", "Garcia", "Badenfurt") if nomes.get(n)]
st, r = chamar("POST", f"/entrega/produtos/{ID_P}/cidades/{IND}/bairros", {"valor": 20, "id_bairros": B5}, token)
checar("grupo numa cidade fora da tabela é recusado (404)", st == 404, (st, r))
st, r = chamar("POST", f"/entrega/produtos/{ID_P}/cidades/{BLU}/bairros", {"valor": 20, "id_bairros": [ITOUPAVAZINHA, *B5]},
               token)
blu = next((c for c in (r or {}).get("cidades", []) if c["id_cidade"] == BLU), {})
vals = {b["nome"]: b["valor"] for b in blu.get("bairros", [])}
checar("o MESMO valor para o grupo (4 bairros a 20), e Itoupavazinha trocou de 15 para 20",
       st == 200 and r.get("gravados") == 4 and vals.get("Itoupavazinha") == 20 and vals.get("Velha") == 20, (st, vals))
checar("o bairro novo de antes continuou (22)", any(v == 22 for v in vals.values()), vals)
st, r = chamar("POST", f"/entrega/produtos/{ID_P}/cidades/{BLU}/bairros", {"valor": 20, "id_bairros": [nomes["Centro"], 999999999]},
               token)
checar("bairro de outra cidade no grupo é recusado (422)", st == 422, (st, r))
st, r = chamar("POST", f"/entrega/produtos/{ID_P}/cidades/{BLU}/bairros/tirar", {"id_bairros": B5}, token)
checar("tirar o grupo volta ao padrão (3 tirados)", st == 200 and r.get("tirados") == len(B5), (st, r))
st, r = chamar("PUT", f"/entrega/produtos/{ID_P}/cidades/{IND}", {"valor": 45}, token)
checar("acrescenta Indaial com 45 pela rota da cidade", st == 200 and any(c["id_cidade"] == IND and c["valor"] == 45
                                                                          for c in r["cidades"]), (st, r))
st, r = chamar("PUT", f"/entrega/produtos/{ID_P}/cidades/{BLU}", {"valor": 32}, token)
blu = next((c for c in (r or {}).get("cidades", []) if c["id_cidade"] == BLU), {})
checar("trocar o padrão de Blumenau mantém os bairros", st == 200 and blu.get("valor") == 32 and len(blu.get("bairros", [])) == 2,
       blu)
st, r = chamar("DELETE", f"/entrega/produtos/{ID_P}/cidades/{IND}", token=token)
checar("tira Indaial", st == 200 and not any(c["id_cidade"] == IND for c in r["cidades"]), (st, r))

from services import mcp_ferramentas  # noqa: E402
from main import app  # noqa: E402

# ⚠️ Pelo OpenAPI: os routers não aparecem soltos em `app.routes`.
rotas = {(m.upper(), caminho) for caminho, ops in app.openapi()["paths"].items() for m in ops}
novas = ["buscar_cidades", "bairros_da_cidade", "produtos_de_entrega", "tabela_de_entrega", "definir_cidade_da_entrega",
         "tirar_cidade_da_entrega", "definir_bairros_da_entrega", "tirar_bairros_da_entrega"]
pelo_nome = {f.nome: f for f in mcp_ferramentas.FERRAMENTAS}
faltam = [n for n in novas if n not in pelo_nome or (pelo_nome[n].metodo, pelo_nome[n].caminho) not in rotas]
checar("as 8 ferramentas do conector apontam para rotas que existem, com o método certo", not faltam, faltam)
ap = pelo_nome.get("atualizar_produto")
checar("e o atualizar_produto do conector aceita taxa_entrega e preco_no_caixa",
       ap and {"taxa_entrega", "preco_no_caixa"} <= set(ap.params), list(ap.params)[-6:] if ap else None)

print("\n6. o CEP trava rua, bairro e cidade (consulta trocada, sem rede)")
from services import entrega  # noqa: E402

entrega._CACHE_CEP.clear()
entrega.consulta_de_cep = lambda cep: ({"cep": "89066-000", "logradouro": "Rua do CEP Teste", "bairro": "Itoupavazinha",
                                        "localidade": "Blumenau", "uf": "SC", "ibge": str(BLU)}
                                       if cep == "89066000" else None)
with get_cursor() as cur:
    e = entrega.montar_endereco(cur, {"cep": "89066-000", "numero": "10", "logradouro": "Rua que o app tentou mudar",
                                      "id_cidade": GAS})
    checar("rua, bairro e cidade vêm do CEP (o que o app mandou é ignorado)",
           e["logradouro"] == "Rua do CEP Teste" and e["id_bairro"] == ITOUPAVAZINHA and e["id_cidade"] == BLU, e)
    try:
        entrega.montar_endereco(cur, {"cep": "00000000", "numero": "1"})
        recusou = None
    except Exception as x:  # noqa: BLE001
        recusou = x
    checar("CEP que não existe é recusado", getattr(recusou, "status_code", None) in (404, 503), recusou)
    checar("o texto do endereço sai completo", "CEP 89066-000" in entrega.texto_do_endereco(e))

with get_cursor() as cur:
    cur.execute("DELETE FROM pedido_itens WHERE id_pedido IN (SELECT id FROM pedidos WHERE id_catalogo = %s)", (ID_CAT,))
    cur.execute("DELETE FROM pedidos WHERE id_catalogo = %s", (ID_CAT,))
    cur.execute("DELETE FROM cliente_enderecos WHERE id_cliente IN (SELECT id FROM reserva_clientes WHERE telefone = %s)",
                (FONE,))
    cur.execute("DELETE FROM reserva_clientes WHERE telefone = %s", (FONE,))
    cur.execute("DELETE FROM entrega_cidades WHERE id_produto = %s", (ID_P,))
    cur.execute("DELETE FROM bairros WHERE origem = 'CASA' AND nome LIKE %s", (f"Bairro Novo {MARCA}%",))
# ⚠️ Catálogo que esteve no ar: tira do ar e confirma o nome (é a regra da exclusão).
_st, c_atual = chamar("GET", f"/catalogos/{ID_CAT}", token=token)
chamar("PUT", f"/catalogos/{ID_CAT}", {**(c_atual or {}), "situacao": "INATIVO"}, token)
# ⚠️ O nome vai CRU: `chamar` já codifica o endereço (codificar aqui também mandaria "%2520").
chamar("DELETE", f"/catalogos/{ID_CAT}?confirmar_nome=Entrega {MARCA}", token=token)
for pid in (ID_P, pb["id"]):
    chamar("DELETE", f"/produtos/{pid}", token=token)

print(f"\n{ok} passaram, {len(falhas)} falharam")
for f in falhas:
    print(f"  - {f}")
sys.exit(1 if falhas else 0)
