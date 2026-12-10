"""Entrar pelo NOME DE USUÁRIO (migração 203, 10/12/2026, pedido do dono).

O que este arquivo cobra:

1. todo usuário tem `login`; quem não escolheu nasce com o e-mail (e entra com ele)
2. o administrador cria já com um usuário; entra-se com ele, e o e-mail deixa de entrar
3. o administrador troca o usuário; o antigo deixa de entrar, o novo entra; maiúsculas não importam
4. usuário repetido (de outra pessoa) e usuário com espaço/acento são recusados
5. só quem administra usuários troca: a própria pessoa não (nem por `/usuarios`, nem por `/auth/me`)
6. a mensagem de erro não diz se o usuário existe
7. a API ainda aceita o campo `email` (página antiga em cache) — como o usuário

    python tests/smoke_usuario_login.py      (API de pé na 9200)
"""

import atexit
import json
import os
import sys
import time
import urllib.error
import urllib.request

sys.path.insert(0, ".")

BASE = os.environ.get("BOTANE_API", "http://127.0.0.1:9200")
SENHA = "loginnovo12345"
marca = str(int(time.time()))[-7:]
ok = 0
falhas: list[str] = []
criados: list[int] = []


def chamar(metodo, caminho, corpo=None, token=None):
    req = urllib.request.Request(BASE + caminho, method=metodo)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    dados = json.dumps(corpo).encode() if corpo is not None else None
    try:
        with urllib.request.urlopen(req, dados, timeout=60) as r:
            texto = r.read().decode()
            return r.status, json.loads(texto) if texto else None
    except urllib.error.HTTPError as e:
        texto = e.read().decode()
        try:
            return e.code, json.loads(texto)
        except ValueError:
            return e.code, texto


def checar(nome, condicao, extra=""):
    global ok
    if condicao:
        ok += 1
        print(f"  ok   {nome}")
    else:
        falhas.append(nome)
        print(f"  FALHA {nome} {extra}")


def entrar(**corpo):
    return chamar("POST", "/auth/login", {"senha": SENHA, **corpo})


st, r = chamar("POST", "/auth/login", {"usuario": "admin@botane.com.br", "senha": "botane123"})
if st != 200:
    print("API não respondeu ao login:", st, r)
    sys.exit(1)
adm = r["access_token"]


def _limpar():
    for i in criados:
        chamar("PUT", f"/usuarios/{i}", {"papeis": []}, token=adm)
        chamar("DELETE", f"/usuarios/{i}", token=adm)


atexit.register(_limpar)

print("1. quem já existe")
checar("o administrador entra com o e-mail, que é o usuário dele", r["usuario"].get("login") == "admin@botane.com.br",
       r["usuario"])
from database import get_cursor  # noqa: E402
with get_cursor() as cur:
    cur.execute("SELECT count(*) AS n FROM usuarios WHERE login IS NULL OR login = ''")
    checar("ninguém ficou sem usuário", cur.fetchone()["n"] == 0)
email_a = f"login.a.{marca}@exemplo.com.br"
st, a = chamar("POST", "/usuarios", {"nome": "Login A", "email": email_a, "senha": SENHA}, token=adm)
criados.append(a["id"])
st, ua = chamar("GET", f"/usuarios/{a['id']}", token=adm)
checar("criado sem usuário: nasce com o e-mail", ua.get("login") == email_a, ua.get("login"))
st, r = entrar(usuario=email_a.upper())
checar("e entra com ele (maiúsculas não importam)", st == 200, (st, r))

print("\n2. criar com usuário")
email_b = f"login.b.{marca}@exemplo.com.br"
st, b = chamar("POST", "/usuarios", {"nome": "Login B", "email": email_b, "login": f"Caixa.{marca}",
                                     "senha": SENHA}, token=adm)
criados.append(b.get("id"))
checar("o administrador cria com o usuário escolhido", st == 201, (st, b))
st, r = entrar(usuario=f"caixa.{marca}")
checar("entra-se com o usuário", st == 200 and r["usuario"]["login"] == f"caixa.{marca}", (st, r))
st, r = entrar(usuario=email_b)
checar("e o e-mail dele NÃO entra", st == 401, (st, r))
checar("com a mesma mensagem de senha errada (não diz quem existe)",
       r.get("detail") == "Usuário ou senha inválidos", r)
st, r2 = entrar(usuario=f"caixa.{marca}", senha="errada")
checar("senha errada: a mesma frase", st == 401 and r2.get("detail") == r.get("detail"), r2)

print("\n3. trocar")
st, r = chamar("PUT", f"/usuarios/{a['id']}", {"login": f"cozinha.{marca}"}, token=adm)
checar("o administrador troca o usuário", st == 200, (st, r))
st, r = entrar(usuario=email_a)
checar("o antigo (o e-mail) deixa de entrar", st == 401, st)
st, r = entrar(usuario=f"  COZINHA.{marca} ")
checar("o novo entra (espaço nas pontas e maiúsculas não importam)", st == 200, (st, r))
tok_a = r.get("access_token")
st, eu = chamar("GET", "/auth/me", token=tok_a)
checar("o /auth/me mostra o usuário", eu.get("login") == f"cozinha.{marca}", eu.get("login"))
st, r = chamar("PUT", f"/usuarios/{a['id']}", {"login": f"cozinha.{marca}"}, token=adm)
checar("gravar o mesmo usuário de novo não reclama", st == 200, (st, r))

print("\n4. recusas")
st, r = chamar("PUT", f"/usuarios/{a['id']}", {"login": f"CAIXA.{marca}"}, token=adm)
checar("usuário de outra pessoa: 409, dizendo de quem", st == 409 and "Login B" in str(r.get("detail")), (st, r))
st, r = chamar("PUT", f"/usuarios/{a['id']}", {"login": "joão silva"}, token=adm)
checar("com espaço ou acento: 422", st == 422, (st, r))
st, r = chamar("PUT", f"/usuarios/{a['id']}", {"login": "ab"}, token=adm)
checar("curto demais: 422", st == 422, st)
st, r = chamar("POST", "/usuarios", {"nome": "Login C", "email": f"login.c.{marca}@exemplo.com.br",
                                     "login": f"caixa.{marca}", "senha": SENHA}, token=adm)
if st == 201:
    criados.append(r["id"])
checar("criar com usuário já usado: 409", st == 409, (st, r))

print("\n5. só o administrador troca")
st, r = chamar("PUT", f"/usuarios/{a['id']}", {"login": f"eu.mesmo.{marca}"}, token=tok_a)
checar("a própria pessoa não troca pela tela de usuários (403)", st == 403, (st, r))
st, r = chamar("PUT", "/auth/me", {"nome": "Login A", "login": f"eu.mesmo.{marca}"}, token=tok_a)
st, eu = chamar("GET", "/auth/me", token=tok_a)
checar("nem pelo Perfil: o campo é ignorado", eu.get("login") == f"cozinha.{marca}", eu.get("login"))

print("\n6. compatibilidade")
st, r = entrar(email=f"cozinha.{marca}")
checar("o campo `email` de página antiga vale como usuário", st == 200, (st, r))
st, r = chamar("POST", "/auth/login", {"senha": SENHA})
checar("sem usuário: 422", st == 422, st)

print(f"\n{ok} passaram, {len(falhas)} falharam")
for x in falhas:
    print("  -", x)
sys.exit(1 if falhas else 0)
