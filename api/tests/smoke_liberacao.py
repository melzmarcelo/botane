"""Liberação de telas da instalação (migração 180).

O que este arquivo cobra:

1. o programador (o usuário que o start criou) lê e grava a liberação; um ADMINISTRADOR comum
   recebe 403 — a trava não é chave de papel
2. desligar o Patrimônio: o `/auth/me` traz as telas desligadas e perde as chaves; a rota recusa
   com 403 até para o administrador; a lista de permissões de Papéis deixa de oferecê-las
3. salvar um papel pela tela (sem as chaves desligadas) NÃO apaga as chaves desligadas dele:
   religando, o papel volta como estava
4. chave inventada e endereço sem barra são recusados (422)
5. religar tudo devolve a rota e as chaves (e o atexit religa mesmo se a suíte cair no meio)

    python tests/smoke_liberacao.py      (API de pé na 9200)
"""

import atexit
import json
import sys
import time
import urllib.error
import urllib.request

sys.path.insert(0, ".")

BASE = "http://127.0.0.1:9200"
ADMIN = ("admin@botane.com.br", "botane123")
ok = 0
falhas: list[str] = []


def chamar(metodo, caminho, corpo=None, token=None):
    req = urllib.request.Request(BASE + caminho, method=metodo)
    req.add_header("X-Unidade", "1")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    dados = None
    if corpo is not None:
        req.add_header("Content-Type", "application/json")
        dados = json.dumps(corpo, default=str).encode()
    try:
        with urllib.request.urlopen(req, dados, timeout=60) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        b = e.read()
        try:
            return e.code, json.loads(b or b"null")
        except json.JSONDecodeError:
            return e.code, {"detail": b.decode(errors="replace")}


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
marca = str(time.time_ns() // 1000)[-7:]
papeis_criados: list[int] = []
usuarios_criados: list[int] = []

from database import get_cursor  # noqa: E402


def _limpar():
    """⚠️ Religa TUDO, mesmo se a suíte cair no meio: tela desligada deixada para trás quebraria
    todas as outras suítes (o administrador perderia as chaves)."""
    try:
        with get_cursor() as cur:
            cur.execute("DELETE FROM licenca_telas")
            cur.execute("DELETE FROM licenca_chaves")
            for p in papeis_criados:
                cur.execute("DELETE FROM papel_permissoes WHERE id_papel = %s", (p,))
                cur.execute("DELETE FROM usuario_papeis WHERE id_papel = %s", (p,))
                cur.execute("DELETE FROM papeis WHERE id = %s", (p,))
            for u in usuarios_criados:
                cur.execute("UPDATE usuarios SET ativo = false WHERE id = %s", (u,))
    except Exception as e:  # noqa: BLE001
        print("limpeza falhou:", e)


atexit.register(_limpar)

print("1. quem libera")
st, me = chamar("GET", "/auth/me", token=token)
checar("o administrador do start é o programador", st == 200 and me.get("programador") is True, me)
checar("e nada vem desligado de fábrica", me.get("telas_desligadas") == [], me.get("telas_desligadas"))
st, sit = chamar("GET", "/licenca", token=token)
checar("o programador lê a liberação", st == 200 and sit.get("telas_desligadas") == []
       and len(sit.get("permissoes", [])) > 50, (st, str(sit)[:200]))

_s, papeis = chamar("GET", "/papeis", token=token)
adm_papel = next(p for p in papeis if p["nome"] == "Administrador")
_s, unidades = chamar("GET", "/unidades", token=token)
matriz = next(u["id"] for u in unidades if u.get("matriz"))
email = f"lib{marca}@teste.botane"
st, novo = chamar("POST", "/usuarios", {"nome": f"Admin comum {marca}", "email": email,
                                         "senha": "Teste#12345",
                                         "papeis": [{"id_papel": adm_papel["id"], "id_unidade": None}]},
                  token=token)
if isinstance(novo, dict) and novo.get("id"):
    usuarios_criados.append(novo["id"])
_s, lg = chamar("POST", "/auth/login", {"email": email, "senha": "Teste#12345"})
tk_adm = (lg or {}).get("access_token")
st, r = chamar("GET", "/licenca", token=tk_adm)
checar("um ADMINISTRADOR comum não lê a liberação: 403", st == 403, (st, r))
st, r = chamar("PUT", "/licenca", {"telas_desligadas": ["/patrimonio"]}, token=tk_adm)
checar("nem grava: 403", st == 403, (st, r))
st, me2 = chamar("GET", "/auth/me", token=tk_adm)
checar("e o /auth/me dele diz que não é programador", me2.get("programador") is False, me2)

print("\n2. desligar o Patrimônio")
st, r = chamar("POST", "/papeis", {"nome": f"Papel liberação {marca}",
                                    "permissoes": ["patrimonio.ver", "cadastros.produtos"]}, token=token)
checar("um papel com patrimonio.ver e cadastros.produtos", st == 201, (st, r))
id_papel = r.get("id")
papeis_criados.append(id_papel)
st, r = chamar("GET", "/patrimonio", token=token)
checar("antes, o Patrimônio abre", st == 200, st)
# ⚠️ `patrimonio.conferir` não abre tela no menu: vai junto pelo módulo (`chavesSemTela`, na tela).
chaves_pat = ["patrimonio.cadastrar", "patrimonio.conferir", "patrimonio.manutencao", "patrimonio.ver"]
st, r = chamar("PUT", "/licenca", {"telas_desligadas": ["/patrimonio", "/patrimonio/manutencao"],
                                    "chaves_desligadas": chaves_pat}, token=token)
checar("grava a liberação", st == 200 and r.get("chaves_desligadas") == chaves_pat, (st, r))
st, me = chamar("GET", "/auth/me", token=token)
checar("o /auth/me traz as telas desligadas",
       set(me.get("telas_desligadas", [])) == {"/patrimonio", "/patrimonio/manutencao"}, me.get("telas_desligadas"))
checar("e as chaves saem das permissões, até do administrador",
       not (set(chaves_pat) & set(me.get("permissoes", []))), me.get("permissoes"))
checar("as outras continuam", "cadastros.produtos" in me.get("permissoes", []))
st, r = chamar("GET", "/patrimonio", token=token)
checar("a rota recusa com 403", st == 403, (st, r))
st, r = chamar("GET", "/patrimonio", token=tk_adm)
checar("para o administrador comum também", st == 403, (st, r))
st, cat = chamar("GET", "/permissoes", token=token)
checar("Papéis deixa de oferecer as chaves desligadas",
       st == 200 and not any(p["chave"] in chaves_pat for p in cat), [p["chave"] for p in cat][:5])

print("\n3. salvar o papel pela tela não apaga a chave desligada")
st, r = chamar("PUT", f"/papeis/{id_papel}", {"permissoes": ["cadastros.produtos"]}, token=token)
checar("salva o papel só com o que a tela mostra", st == 200, (st, r))
with get_cursor() as cur:
    cur.execute("SELECT chave FROM papel_permissoes WHERE id_papel = %s ORDER BY chave", (id_papel,))
    ficou = [x["chave"] for x in cur.fetchall()]
checar("e o papel guarda patrimonio.ver", ficou == ["cadastros.produtos", "patrimonio.ver"], ficou)

print("\n4. recusas")
st, r = chamar("PUT", "/licenca", {"chaves_desligadas": ["nao.existe"]}, token=token)
checar("chave inventada: 422", st == 422, (st, r))
st, r = chamar("PUT", "/licenca", {"telas_desligadas": ["patrimonio"]}, token=token)
checar("endereço sem barra: 422", st == 422, (st, r))
st, me = chamar("GET", "/auth/me", token=token)
checar("e a recusa não mexeu no que estava gravado",
       set(me.get("telas_desligadas", [])) == {"/patrimonio", "/patrimonio/manutencao"}, me.get("telas_desligadas"))

print("\n5. religar")
st, r = chamar("PUT", "/licenca", {"telas_desligadas": [], "chaves_desligadas": []}, token=token)
checar("religa tudo", st == 200 and "todas as telas" in r.get("message", ""), (st, r))
st, r = chamar("GET", "/patrimonio", token=token)
checar("a rota volta a abrir", st == 200, st)
st, me = chamar("GET", "/auth/me", token=token)
checar("as chaves voltam", set(chaves_pat) <= set(me.get("permissoes", [])), me.get("permissoes"))
with get_cursor() as cur:
    cur.execute("SELECT count(*) AS n FROM auditoria WHERE entidade = 'licenca'")
    n = cur.fetchone()["n"]
checar("cada gravação fica na auditoria", n >= 2, n)

print(f"\n{ok} passaram, {len(falhas)} falharam")
for f in falhas:
    print(f"  - {f}")
sys.exit(1 if falhas else 0)
