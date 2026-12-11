"""Anexos das contas a pagar e a receber (11/12/2026, migração 205, pedido do dono).

1. pagar: anexar foto e PDF na conta (nome original e descrição), listar, contar na lista, abrir
2. as recusas: formato não aceito, PDF falso, conta de outra loja/inexistente (404), origem inválida
3. privacidade: a rota pública /arquivos não entrega o anexo; sem login, 401
4. excluir: some da lista e o arquivo sai do banco
5. receber: o mesmo no lote de cobrança (contagem no lote)
6. a varredura de órfãos não lista o anexo em uso

    python tests/smoke_financeiro_anexos.py      (API de pé na 9200)
"""

import atexit
import base64
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid
from datetime import date

sys.path.insert(0, ".")

from database import get_cursor  # noqa: E402

BASE = os.environ.get("BOTANE_API", "http://127.0.0.1:9200")
ADMIN = ("admin@botane.com.br", "botane123")
ok = 0
falhas: list[str] = []
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")
PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
marca = str(time.time_ns() // 1000)[-7:]


def chamar(metodo, caminho, corpo=None, token=None, bruto=False):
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
            c = r.read()
            return r.status, (c if bruto else json.loads(c or b"null"))
    except urllib.error.HTTPError as e:
        b = e.read()
        try:
            return e.code, json.loads(b or b"null")
        except json.JSONDecodeError:
            return e.code, {"detail": b.decode(errors="replace")}


def enviar(caminho, conteudo, tipo, nome, token, descricao=None):
    fr = uuid.uuid4().hex
    corpo = b""
    if descricao:
        corpo += f'--{fr}\r\nContent-Disposition: form-data; name="descricao"\r\n\r\n{descricao}\r\n'.encode()
    corpo += (f'--{fr}\r\nContent-Disposition: form-data; name="arquivo"; filename="{nome}"\r\n'
              f"Content-Type: {tipo}\r\n\r\n").encode() + conteudo + f"\r\n--{fr}--\r\n".encode()
    req = urllib.request.Request(BASE + caminho, data=corpo, method="POST")
    req.add_header("Content-Type", f"multipart/form-data; boundary={fr}")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    req.add_header("X-Unidade", "1")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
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


st, r = chamar("POST", "/auth/login", {"usuario": ADMIN[0], "senha": ADMIN[1]})
if st != 200:
    print("API não respondeu ao login:", st, r)
    sys.exit(1)
token = r["access_token"]
contas: list[int] = []
lotes: list[int] = []
pessoas: list[int] = []


def _limpar():
    with get_cursor() as cur:
        for origem, ids in (("PAGAR", contas), ("RECEBER", lotes)):
            if not ids:
                continue
            cur.execute("SELECT arquivo FROM financeiro_anexos WHERE origem = %s AND id_registro = ANY(%s)",
                        (origem, ids))
            nomes = [x["arquivo"] for x in cur.fetchall()]
            cur.execute("DELETE FROM financeiro_anexos WHERE origem = %s AND id_registro = ANY(%s)", (origem, ids))
            if nomes:
                cur.execute("DELETE FROM arquivos WHERE nome = ANY(%s)", (nomes,))
        if contas:
            cur.execute("DELETE FROM contas_pagar WHERE id = ANY(%s)", (contas,))
        if lotes:
            cur.execute("DELETE FROM consumo_lotes WHERE id = ANY(%s)", (lotes,))
        for p in pessoas:
            cur.execute("UPDATE fornecedores SET ativo = false WHERE id = %s", (p,))


atexit.register(_limpar)

print("0. preparo")
s, p = chamar("POST", "/fornecedores", {"nome": f"Anexos {marca}", "fornecedor": False}, token=token)
checar("pessoa", s == 201, (s, p))
pessoas.append(p["id"])
s, a = chamar("POST", "/contas-pagar", {"id_pessoa": p["id"], "descricao": f"Conserto {marca}",
                                        "competencia": str(date.today()), "vencimento": str(date.today()),
                                        "valor": 80}, token=token)
checar("conta lançada", s == 201 and a.get("id"), (s, a))
contas.append(a["id"])
c = a["id"]

print("1. pagar: anexar, listar, contar, abrir")
s, r1 = enviar(f"/financeiro-anexos/pagar/{c}", PNG, "image/png", "orcamento.png", token, "orçamento aprovado")
checar("foto anexada: 201", s == 201 and r1.get("id"), (s, r1))
s, r2 = enviar(f"/financeiro-anexos/pagar/{c}", PDF, "application/pdf", "recibo.pdf", token)
checar("PDF anexado: 201", s == 201 and r2.get("id"), (s, r2))
s, lista = chamar("GET", f"/financeiro-anexos/pagar/{c}", token=token)
checar("a lista traz os dois, na ordem, com nome original, descrição, tipo e quem anexou",
       s == 200 and [x["nome_original"] for x in lista] == ["orcamento.png", "recibo.pdf"]
       and lista[0]["descricao"] == "orçamento aprovado" and lista[1]["tipo"] == "application/pdf"
       and lista[0]["criado_por_nome"], lista)
s, l = chamar("GET", f"/contas-pagar?busca=Conserto%20{marca}", token=token)
itens = l["itens"] if isinstance(l, dict) and "itens" in l else l
linha = next((x for x in (itens or []) if x.get("id") == c), None)
checar("a lista de contas conta os anexos", linha is not None and linha.get("anexos") == 2, (s, str(l)[:300]))
s, corpo = chamar("GET", f"/financeiro-anexos/arquivo/{r2['id']}", token=token, bruto=True)
checar("abre o PDF com login", s == 200 and isinstance(corpo, bytes) and corpo.startswith(b"%PDF-"), (s, str(corpo)[:120]))

print("2. as recusas")
s, r = enviar(f"/financeiro-anexos/pagar/{c}", b"oi", "text/plain", "x.txt", token)
checar("texto: 400", s == 400, (s, r))
s, r = enviar(f"/financeiro-anexos/pagar/{c}", b"nada de pdf aqui", "application/pdf", "falso.pdf", token)
checar("PDF falso: 400", s == 400, (s, r))
s, r = enviar("/financeiro-anexos/pagar/999999999", PNG, "image/png", "a.png", token)
checar("conta inexistente: 404", s == 404, (s, r))
s, r = chamar("GET", "/financeiro-anexos/outra/1", token=token)
checar("origem inválida: 422", s == 422, (s, r))

print("3. privacidade")
with get_cursor() as cur:
    cur.execute("SELECT arquivo FROM financeiro_anexos WHERE id = %s", (r2["id"],))
    nome = cur.fetchone()["arquivo"]
checar("o nome é privado (anexo-financeiro-)", nome.startswith("anexo-financeiro-"), nome)
s, _ = chamar("GET", f"/arquivos/{nome}", bruto=True)
checar("a rota pública não entrega", s in (403, 404), s)
s, _ = chamar("GET", f"/financeiro-anexos/arquivo/{r2['id']}", bruto=True)
checar("sem login: 401", s == 401, s)

print("6. a varredura de órfãos")
from services import arquivos_orfaos  # noqa: E402
with get_cursor() as cur:
    cur.execute("UPDATE arquivos SET criado_em = now() - interval '400 days' WHERE nome = %s", (nome,))
    orf = arquivos_orfaos.listar(cur)
texto = json.dumps(orf, default=str)
checar("o anexo em uso não aparece como órfão", nome not in texto, texto[:200])

print("4. excluir")
s, r = chamar("DELETE", f"/financeiro-anexos/{r2['id']}", token=token)
checar("200", s == 200, (s, r))
s, lista = chamar("GET", f"/financeiro-anexos/pagar/{c}", token=token)
checar("sai da lista", [x["id"] for x in lista] == [r1["id"]], lista)
with get_cursor() as cur:
    cur.execute("SELECT 1 FROM arquivos WHERE nome = %s", (nome,))
    checar("e o arquivo sai do banco", cur.fetchone() is None)
s, r = chamar("DELETE", f"/financeiro-anexos/{r2['id']}", token=token)
checar("de novo: 404", s == 404, s)

print("5. receber (o lote de cobrança)")
with get_cursor() as cur:
    cur.execute("""INSERT INTO consumo_lotes (id_unidade, id_pessoa, ate) VALUES (1, %s, %s) RETURNING id""",
                (p["id"], date.today()))
    lote = cur.fetchone()["id"]
lotes.append(lote)
s, r = enviar(f"/financeiro-anexos/receber/{lote}", PNG, "image/png", "pix.png", token)
checar("anexa no lote", s == 201, (s, r))
s, d = chamar("GET", f"/receber/lotes/{lote}", token=token)
checar("o lote conta os anexos", s == 200 and d["lote"]["anexos"] == 1, (s, str(d)[:200]))
s, lista = chamar("GET", f"/financeiro-anexos/receber/{lote}", token=token)
checar("e lista", s == 200 and len(lista) == 1 and lista[0]["nome_original"] == "pix.png", lista)
s, lista = chamar("GET", f"/financeiro-anexos/pagar/{lote}", token=token)
checar("pela origem errada, não vê o do lote", s in (200, 404) and not any(x["nome_original"] == "pix.png"
                                                                      for x in (lista if s == 200 else [])), lista)

print(f"\n{ok} passaram, {len(falhas)} falharam")
if falhas:
    for x in falhas:
        print("  -", x)
    sys.exit(1)
