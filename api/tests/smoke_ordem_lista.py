"""Ordem de compra POR LISTA (202): o texto vira conferência, o lote gera, a pessoa ensina.

O que este arquivo cobra:

1. interpretar: cabeçalho do WhatsApp sai, quantidade e unidade ("10kg", "2 cx de"), diminutivo
   ("qurumbinha" = qurumba), ambíguo vira "Confira" com alternativa, observação no que sobra,
   "urgente" marca hoje, unidade que o produto não usa avisa, fora do cadastro vira item escrito,
   linha sem quantidade volta sem quantidade
2. gerar pelo lote com `origem=lista`: grava os itens e o apelido confirmado; termo igual ao nome
   não vira apelido
3. o apelido vale na próxima conferência, só para quem ensinou; esquecer apaga
4. a IA (trocada por uma resposta fixa): escolhe entre candidatos e volta "Confira"; id fora dos
   candidatos é ignorado; falhar não trava; sem chave diz "desligada"
5. limite de linhas

    python tests/smoke_ordem_lista.py       (API de pé na 9200)
"""

import atexit
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, "tests")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import comum  # noqa: E402,F401  (a saída que não morre no caractere)

BASE = "http://127.0.0.1:9200"
ADMIN = ("admin@botane.com.br", "botane123")
ok = 0
falhas: list[str] = []


def chamar(metodo, caminho, corpo=None, token=None, unidade=None):
    caminho = urllib.parse.quote(caminho, safe="/?=&")
    req = urllib.request.Request(BASE + caminho, method=metodo)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    if unidade:
        req.add_header("X-Unidade", str(unidade))
    dados = json.dumps(corpo, default=str).encode() if corpo is not None else None
    try:
        with urllib.request.urlopen(req, dados, timeout=60) as r:
            return r.status, json.loads(r.read() or b"null")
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


st, r = chamar("POST", "/auth/login", {"email": ADMIN[0], "senha": ADMIN[1]})
if st != 200:
    print("API não respondeu ao login:", st, r)
    sys.exit(1)
token = r["access_token"]
marca = str(time.time_ns() // 100)[-6:]
_s, unidades = chamar("GET", "/unidades", token=token)
matriz = next(u["id"] for u in unidades if u.get("matriz"))
criados: list[int] = []


def api(metodo, caminho, corpo=None):
    return chamar(metodo, caminho, corpo, token=token, unidade=matriz)


def limpar():
    try:
        for situacao in ("A_COMPRAR", "AGUARDANDO"):
            _s, l = api("GET", f"/ordens-compra?status={situacao}&limite=200")
            for x in l or []:
                if x.get("id_produto") in criados or marca in (x.get("item") or ""):
                    api("POST", f"/ordens-compra/{x['id']}/cancelar", {})
        from database import get_cursor
        with get_cursor() as cur:
            cur.execute("DELETE FROM ordem_compra_apelidos WHERE id_produto = ANY(%s)", (criados,))
        for idp in criados:
            api("DELETE", f"/produtos/{idp}")
    except Exception:
        pass


atexit.register(limpar)


def produto(nome, um_estoque, um_compra=None, fator=1):
    s, p = api("POST", "/produtos", {
        "codigo": f"OL{marca}{len(criados)}", "nome": f"{nome} {marca}", "tipo": "INSUMO",
        "um_estoque": um_estoque, "um_compra": um_compra or um_estoque, "fator_compra": fator,
        "status": "ATIVO"})
    checar(f"produto {nome} nasce", s == 201, (s, p))
    criados.append(p["id"])
    return p["id"]


print("0. preparo")
inglesa = produto("Qurumba inglesa", "KG")
doce = produto("Qurumba doce", "KG")
integral = produto("Leitex integral", "L", "CX", 12)
produto("Leitex desnatado", "L", "CX", 12)
ovo = produto("Ovoq branco", "UN")

print("1. interpretar")
texto = "\n".join([
    "[10/12 08:14] Ana: qurumbinha 10kg lavada",
    "[10/12 08:15] Ana: 2 cx de leitex integral",
    "ovoq 3 dz urgente",
    f"papelzqx zz{marca} 10 pct",
    "qurumba doce",
    "",
])
s, r = api("POST", "/ordens-compra/interpretar", {"texto": texto, "usar_ia": False})
checar("responde 200", s == 200, (s, r))
L = r.get("linhas", []) if isinstance(r, dict) else []
checar("cinco linhas (a vazia some)", len(L) == 5, len(L))
if len(L) == 5:
    a, b, c, d, e = L
    checar("cabeçalho do WhatsApp sai do original", a["original"] == "qurumbinha 10kg lavada", a)
    checar("diminutivo acha o produto, ambíguo vira Confira",
           a["situacao"] == "CONFIRA" and a["id_produto"] in (inglesa, doce), a)
    checar("e oferece a outra qurumba",
           {x["id"] for x in a["alternativas"]} == {inglesa, doce} - {a["id_produto"]}, a)
    checar("10kg = 10 KG, e 'lavada' vai para a observação",
           float(a["quantidade"]) == 10 and a["um"] == "KG" and a["observacao"] == "lavada", a)
    checar("'2 cx de leitex integral' = Leitex integral, 2 CX, sem dúvida",
           b["id_produto"] == integral and b["situacao"] == "CADASTRO"
           and float(b["quantidade"]) == 2 and b["um"] == "CX", b)
    checar("urgente marca hoje", c["urgencia"] == "HOJE" and c["id_produto"] == ovo, c)
    checar("dz num produto só em UN: fica UN e avisa",
           c["um"] == "UN" and c["aviso_unidade"] and "dz" in c["aviso_unidade"], c)
    checar("fora do cadastro vira item escrito, na unidade escrita",
           d["situacao"] == "LIVRE" and d["id_produto"] is None
           and d["descricao_livre"] == f"papelzqx zz{marca}" and d["um"] == "PCT", d)
    checar("as duas palavras decidem a qurumba doce",
           e["id_produto"] == doce and e["situacao"] == "CADASTRO", e)
    checar("sem quantidade volta sem quantidade", e["quantidade"] is None, e)
    checar("sem IA pedida", r["ia"] == "nao_pedida", r.get("ia"))

s, r = api("POST", "/ordens-compra/interpretar", {"texto": f"4 kg OL{marca}0 bem graúda", "usar_ia": False})
l0 = (r.get("linhas") or [{}])[0]
checar("o código do produto escrito na linha acha o produto",
       l0.get("id_produto") == inglesa and l0.get("situacao") == "CADASTRO"
       and l0.get("observacao") == "bem graúda", l0)

print("2. gerar pela lista, ensinando")
s, g = api("POST", "/ordens-compra/lote", {
    "origem": "lista",
    "itens": [{"id_produto": inglesa, "quantidade": 10, "um": "KG", "observacao": "lavada"},
              {"descricao_livre": f"papelzqx zz{marca}", "quantidade": 10, "um": "PCT"}],
    "apelidos": [{"termo": "qurumbinha", "id_produto": inglesa},
                 {"termo": f"qurumba inglesa {marca}", "id_produto": inglesa}]})
checar("lote grava", s == 201 and len(g.get("ids", [])) == 2, (s, g))
checar("um apelido aprendido (o nome igual não conta)", g.get("aprendidos") == 1, g)
s, ap = api("GET", "/ordens-compra/apelidos")
meu = next((x for x in ap or [] if x["termo"] == "qurumbinha"), None)
checar("aparece nos apelidos da pessoa", meu and meu["id_produto"] == inglesa, ap)
from database import get_cursor  # noqa: E402
with get_cursor() as cur:
    cur.execute("""SELECT depois FROM auditoria WHERE entidade = 'ordem_compra'
                    AND id_entidade = %s ORDER BY id DESC LIMIT 1""", (str(g["ids"][0]),))
    aud = cur.fetchone()
checar("auditoria diz origem lista", aud and (aud["depois"] or {}).get("origem") == "lista", aud)

print("3. o apelido na próxima conferência")
s, r = api("POST", "/ordens-compra/interpretar", {"texto": "Qurumbinha 5 kg", "usar_ia": False})
l0 = (r.get("linhas") or [{}])[0]
checar("entra direto como Qurumba inglesa, pelo jeito da pessoa",
       l0.get("id_produto") == inglesa and l0.get("situacao") == "CADASTRO"
       and l0.get("aprendido") is True and l0.get("origem") == "apelido", l0)
from services import ordens_compra_lista as lista  # noqa: E402
with get_cursor() as cur:
    cur.execute("SELECT id FROM usuarios WHERE lower(email) = %s", (ADMIN[0],))
    eu = cur.fetchone()["id"]
    cur.execute("SELECT id FROM usuarios WHERE id <> %s LIMIT 1", (eu,))
    outro = cur.fetchone()
    if outro:
        r2 = lista.interpretar(cur, matriz, outro["id"], "qurumbinha 5 kg", usar_ia=False)
        checar("para outra pessoa o apelido não vale",
               r2["linhas"][0]["aprendido"] is False, r2["linhas"][0])
s, x = api("DELETE", f"/ordens-compra/apelidos/{meu['id']}")
checar("esquecer apaga", s == 200, (s, x))
s, x = api("DELETE", f"/ordens-compra/apelidos/{meu['id']}")
checar("esquecer de novo: 404", s == 404, s)

print("4. a IA, trocada por uma resposta fixa")
from services import traducao  # noqa: E402
_config = traducao._config
_chamar = lista._chamar_ia
pedidos: list = []


def falsa(pedido, cfg):
    pedidos.append(pedido)
    saida = []
    for ln in pedido["linhas"]:
        ids = [c["id"] for c in ln["candidatos"]]
        saida.append({"n": ln["n"], "id_produto": inglesa if inglesa in ids else 999999999,
                      "quantidade": 4, "um": "KG", "observacao": "graúda"})
    return saida


try:
    traducao._config = lambda cur: {"ativa": False, "chave": "", "modelo": "m", "ilegivel": False}
    with get_cursor() as cur:
        r = lista.interpretar(cur, matriz, eu, "qurrumba inglês 4kg")
    checar("sem chave: desligada, e a linha fica como as regras acharam", r["ia"] == "desligada", r["ia"])

    traducao._config = lambda cur: {"ativa": True, "chave": "sk-ant-falsa", "modelo": "m", "ilegivel": False}
    lista._chamar_ia = falsa
    with get_cursor() as cur:
        r = lista.interpretar(cur, matriz, eu, "qurrumba ingles\nqurumba doce 2 kg")
    l1, l2 = r["linhas"]
    checar("a IA foi usada", r["ia"] == "usada", r["ia"])
    checar("só a linha pendente foi à IA", len(pedidos[-1]["linhas"]) == 1, pedidos[-1])
    checar("a IA escolheu entre os candidatos, e volta Confira",
           l1["id_produto"] == inglesa and l1["situacao"] == "CONFIRA" and l1["origem"] == "ia", l1)
    checar("e completou a quantidade que faltava", float(l1["quantidade"] or 0) == 4, l1)
    checar("a linha resolvida pelas regras não mudou", l2["id_produto"] == doce
           and l2["origem"] == "regra", l2)

    lista._chamar_ia = lambda pedido, cfg: [{"n": 1, "id_produto": 999999999, "quantidade": 1}]
    with get_cursor() as cur:
        r = lista.interpretar(cur, matriz, eu, "zzkwq xyzw")
    checar("id fora dos candidatos é ignorado", r["linhas"][0]["id_produto"] is None, r["linhas"][0])

    def quebra(pedido, cfg):
        raise RuntimeError("fora do ar")
    lista._chamar_ia = quebra
    with get_cursor() as cur:
        r = lista.interpretar(cur, matriz, eu, f"qurrumba ingles {marca} 3 kg")
    checar("a IA falhar não trava", r["ia"] == "falhou" and len(r["linhas"]) == 1, r)
finally:
    traducao._config = _config
    lista._chamar_ia = _chamar

print("5. limites")
s, x = api("POST", "/ordens-compra/interpretar", {"texto": "\n".join(["sal 1 kg"] * 201)})
checar("201 linhas: 400", s == 400, s)
s, x = api("POST", "/ordens-compra/interpretar", {"texto": ""})
checar("texto vazio: 422", s == 422, s)

# 🔑 (11/12/2026, relatado pelo dono) "1 maco de salsinha" virou 1 MAÇÃ.
print("6. maço e as unidades pelo nome")
with get_cursor() as cur:
    m = lista.ler_linha(cur, "1 maco de salsinha")
    checar("'1 maco de salsinha' = 1 MC, e só 'salsinha' procura o produto",
           m["quantidade"] == 1 and m["um_sigla"] == "MC" and m["palavras"] == ["salsinha"], m)
    m = lista.ler_linha(cur, "2 maços de salsinha")
    checar("'2 maços' também", m["um_sigla"] == "MC" and m["palavras"] == ["salsinha"], m)
    m = lista.ler_linha(cur, "2 quilogramas de arroz")
    checar("o NOME da unidade no cadastro vale (quilogramas = KG)", m["um_sigla"] == "KG", m)
    m = lista.ler_linha(cur, "2 molho de tomate")
    checar("'molho de tomate' continua produto", m["um_sigla"] is None and "molho" in m["palavras"], m)
    # 🔴 (13/12/2026, relatado pelo dono) "MAÇO" em maiúsculas parava no Ç e achava MAÇÃ.
    m = lista.ler_linha(cur, "1 MAÇO SALSINHA")
    checar("'1 MAÇO SALSINHA' (maiúsculas, com Ç) = 1 MC",
           m["quantidade"] == 1 and m["um_sigla"] == "MC" and m["palavras"] == ["SALSINHA"], m)
    m = lista.ler_linha(cur, "3 MAÇOS DE CEBOLINHA")
    checar("'3 MAÇOS DE' também", m["um_sigla"] == "MC" and m["palavras"] == ["CEBOLINHA"], m)
    m = lista.ler_linha(cur, "maço de salsinha")
    checar("sem número, a unidade na frente vale ('maço de salsinha')",
           m["quantidade"] is None and m["um_sigla"] == "MC" and m["palavras"] == ["salsinha"], m)
    m = lista.ler_linha(cur, "2 MAÇÃ")
    checar("'2 MAÇÃ' continua produto", m["um_sigla"] is None and m["palavras"] == ["MAÇÃ"], m)
    m = lista.ler_linha(cur, "pão de queijo")
    checar("'pão de queijo' continua produto", m["um_sigla"] is None and len(m["palavras"]) == 3, m)
    # 🔑 (13/12/2026) O ditado escreve o número por extenso.
    m = lista.ler_linha(cur, "dois maços de salsinha")
    checar("'dois maços de salsinha' = 2 MC (e o original fica como foi escrito)",
           m["quantidade"] == 2 and m["um_sigla"] == "MC" and m["palavras"] == ["salsinha"]
           and m["original"] == "dois maços de salsinha", m)
    m = lista.ler_linha(cur, "meia dúzia de ovos")
    checar("'meia dúzia de ovos' = 0,5 DZ", float(m["quantidade"]) == 0.5 and m["um_sigla"] == "DZ", m)
    m = lista.ler_linha(cur, "pão de um tipo")
    checar("'um' no meio é artigo, não quantidade", m["quantidade"] is None, m)

print(f"\n{ok} ok, {len(falhas)} falha(s)")
if falhas:
    for f in falhas:
        print("  -", f)
    sys.exit(1)
