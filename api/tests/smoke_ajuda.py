"""A ajuda para o conector do Claude (04/12/2026).

    python tests/smoke_ajuda.py      (API na 9200 de pé)

🔑 A primeira checagem é a que mais importa: a cópia `api/ajuda.html` (a que vai ao ar com a API) tem de ser IGUAL ao
manual da tela (`web/public/ajuda.html`). Falhou? `Copy-Item web/public/ajuda.html api/ajuda.html`.
"""
import hashlib
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, ".."))

from services import mcp_ferramentas  # noqa: E402

API = os.environ.get("BOTANE_API", "http://127.0.0.1:9200")
ok = 0
falhas: list[str] = []


def checar(nome, cond, detalhe=""):
    global ok
    if cond:
        ok += 1
        print(f"  ok   {nome}")
    else:
        falhas.append(nome)
        print(f"  FALHA {nome} {detalhe}")


def chamar(caminho, token=None, corpo=None):
    req = urllib.request.Request(API + caminho, method="POST" if corpo is not None else "GET",
                                 data=json.dumps(corpo).encode() if corpo is not None else None,
                                 headers={"Content-Type": "application/json",
                                          **({"Authorization": f"Bearer {token}"} if token else {})})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"null")


def hash_de(caminho):
    with open(caminho, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


print("1. a cópia do manual")
checar("api/ajuda.html é igual a web/public/ajuda.html (senão: copie o manual para a api)",
       hash_de(os.path.join(AQUI, "..", "ajuda.html")) == hash_de(os.path.join(AQUI, "..", "..", "web", "public", "ajuda.html")))

print("\n2. a rota")
st, _ = chamar("/ajuda")
checar("sem login: 401", st == 401, st)
st, login = chamar("/auth/login", corpo={"email": "admin@botane.com.br", "senha": "botane123"})
token = login["access_token"]
st, s = chamar("/ajuda", token)
ids = [x["id"] for x in (s or {}).get("secoes", [])]
checar("o sumário traz as seções, das antigas às novas",
       st == 200 and {"cmv", "whatsapp", "financeiro", "ordem-compra", "transferencias", "gondolas", "vales"} <= set(ids), ids)
st, r = chamar("/ajuda?" + urllib.parse.urlencode({"busca": "baixa automatica"}), token)
checar("a busca sem acento acha a baixa automática no Financeiro, com trecho",
       st == 200 and r["resultados"] and r["resultados"][0]["id"] == "financeiro" and r["resultados"][0]["trechos"],
       r)
st, r = chamar("/ajuda?" + urllib.parse.urlencode({"busca": "notificações da loja telefones"}), token)
checar("a busca das notificações da loja leva ao WhatsApp", st == 200 and r["resultados"][0]["id"] == "whatsapp", r)
st, r = chamar("/ajuda?secao=gondolas", token)
checar("a seção inteira vem em texto, sem HTML",
       st == 200 and "Reposição" in r["texto"] and "<" not in r["texto"] and r["titulo"].startswith("26"), r)
st, _ = chamar("/ajuda?secao=nao-existe", token)
checar("seção que não existe: 404", st == 404, st)
st, _ = chamar("/ajuda?" + urllib.parse.urlencode({"busca": "de"}), token)
checar("busca só com palavra curta: 422", st == 422, st)

print("\n3. o conector")
f = next((x for x in mcp_ferramentas.FERRAMENTAS if x.nome == "ajuda"), None)
checar("a ferramenta `ajuda` existe, lê /ajuda e não grava", f is not None and f.caminho == "/ajuda" and not f.grava)
checar("as instruções do conector mandam usar a `ajuda` nas dúvidas de uso", "`ajuda`" in mcp_ferramentas.INSTRUCOES)

print(f"\n{ok} passaram, {len(falhas)} falharam")
for x in falhas:
    print(f"  - {x}")
sys.exit(1 if falhas else 0)
