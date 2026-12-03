"""Vales, parte 1: o cadastro (o modelo do vale, migração 170).

O que este arquivo cobra:

1. cria com nome e vigência; o nome é limpo e não se repete na loja
2. recusa o que não faz sentido: fim antes do início, campo repetido, fora da borda, cor inválida
3. a situação é do servidor: em vigência, começa depois, encerrado e inativo
4. os campos da arte voltam como foram gravados
5. a imagem: só imagem, até 8 MB, com as medidas; trocar apaga a anterior
6. a prova em PDF: sem imagem, 409; com ela, um PDF (e não fica guardada em lugar nenhum)
7. quem não tem a permissão não vê nem grava; excluir apaga a imagem junto

⚠️ **Só fala com a API** (`BOTANE_API`), sem abrir o banco: assim não dá para apontar a API para
uma base de teste e, sem perceber, gravar direto em outra.

    python tests/smoke_vales_cadastro.py      (API de pé na 9200)
"""

import atexit
import io
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid
from datetime import date, timedelta

sys.path.insert(0, ".")
sys.path.insert(0, "tests")

from PIL import Image  # noqa: E402

from comum import garantir_cozinha  # noqa: E402

BASE = os.environ.get("BOTANE_API", "http://127.0.0.1:9200")
ADMIN = ("admin@botane.com.br", "botane123")
UNIDADE = 1
ok = 0
falhas: list[str] = []


def _abrir(req):
    """(status, corpo em bytes, tipo)."""
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, r.read(), r.headers.get("Content-Type", "")
    except urllib.error.HTTPError as e:
        return e.code, e.read(), e.headers.get("Content-Type", "")


def _json(corpo):
    try:
        return json.loads(corpo or b"null")
    except ValueError:
        return {"detail": corpo[:200].decode(errors="replace")}


def chamar(metodo, caminho, corpo=None, token=None):
    req = urllib.request.Request(BASE + caminho, method=metodo)
    req.add_header("X-Unidade", str(UNIDADE))
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    if corpo is not None:
        req.add_header("Content-Type", "application/json")
        req.data = json.dumps(corpo, default=str).encode()
    st, bruto, _ = _abrir(req)
    return st, _json(bruto)


def enviar(id_modelo, conteudo, tipo="image/png", nome="arte.png", token=None):
    """multipart na mão: o urllib não monta."""
    limite = "----" + uuid.uuid4().hex
    req = urllib.request.Request(f"{BASE}/vales/modelos/{id_modelo}/imagem", method="POST", data=b"".join([
        f"--{limite}\r\n".encode(),
        f'Content-Disposition: form-data; name="arquivo"; filename="{nome}"\r\n'.encode(),
        f"Content-Type: {tipo}\r\n\r\n".encode(), conteudo, f"\r\n--{limite}--\r\n".encode()]))
    req.add_header("Content-Type", f"multipart/form-data; boundary={limite}")
    req.add_header("X-Unidade", str(UNIDADE))
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    st, bruto, _ = _abrir(req)
    return st, _json(bruto)


def baixar(caminho, token=None):
    req = urllib.request.Request(BASE + caminho)
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    return _abrir(req)


def checar(nome, condicao, extra=""):
    global ok
    if condicao:
        ok += 1
        print(f"  ok   {nome}")
    else:
        falhas.append(nome)
        print(f"  FALHA {nome} {str(extra)[:400]}")


def imagem(largura, altura, formato="PNG", girada=False):
    saida = io.BytesIO()
    img = Image.new("RGB", (largura, altura), (246, 235, 223))
    if girada:
        exif = img.getexif()
        exif[0x0112] = 6  # a marca de rotação da câmera
        img.save(saida, "JPEG", exif=exif)
    else:
        img.save(saida, formato)
    return saida.getvalue()


st, r = chamar("POST", "/auth/login", {"email": ADMIN[0], "senha": ADMIN[1]})
if st != 200:
    print("API não respondeu ao login:", st, r)
    sys.exit(1)
token = r["access_token"]
marca = str(time.time_ns() // 1000)[-6:]
criados: list[int] = []

_st, parametros = chamar("GET", f"/unidades/{UNIDADE}/parametros", token=token)
estava_ligado = bool((parametros or {}).get("reservas_ligado"))


def _devolver():
    for i in criados:
        chamar("DELETE", f"/vales/modelos/{i}", token=token)
    if not estava_ligado:
        chamar("PUT", f"/unidades/{UNIDADE}/parametros", {"reservas_ligado": False}, token)


atexit.register(_devolver)
if not estava_ligado:
    chamar("PUT", f"/unidades/{UNIDADE}/parametros", {"reservas_ligado": True}, token)

HOJE = date.today()
CAMPO = {"campo": "VALOR", "x": 25, "y": 10, "largura": 50, "tamanho": 7}


def dados(nome, **k):
    return {"nome": f"{nome} {marca}", "vigencia_de": str(HOJE - timedelta(days=2)), "vigencia_ate": None, **k}


def criar(d):
    s, v = chamar("POST", "/vales/modelos", d, token)
    if s == 201:
        criados.append(v["id"])
    return s, v


# 03/12/2026: o campo ganhou 	exto (só dos textos livres; nulo nos outros) — compara sem ele.
def sem_texto(campos):
    return [{k: v for k, v in c.items() if not (k == "texto" and v is None)} for c in campos]


print("1. criar")
st, campos = chamar("GET", "/vales/modelos/campos", token=token)
checar("as seis informações, na ordem da tela (03/12/2026: + a data de emissão)",
       st == 200 and [c["campo"] for c in campos] == ["VALOR", "CODIGO", "VALIDADE", "EMISSAO", "NOME", "PARA"],
       (st, campos))
checar("o nome é de quem presenteia",
       st == 200 and next((c["rotulo"] for c in campos if c["campo"] == "NOME"), "") == "Quem presenteia", campos)
st, v = criar({**dados("Vale Natal"), "nome": f"  Vale   Natal  {marca} "})
checar("cria, com o nome limpo", st == 201 and v["nome"] == f"Vale Natal {marca}", (st, v))
checar("nasce em vigência, com 148 mm e sem campos",
       st == 201 and v["situacao"] == "VIGENTE" and v["largura_mm"] == 148 and v["campos"] == [], v)
if st != 201:
    print(f"\n{ok} passaram, {len(falhas)} falharam")
    sys.exit(1)
vale = v["id"]
st, r = chamar("POST", "/vales/modelos", {**dados("x"), "nome": f"VALE NATAL {marca}"}, token)
checar("o mesmo nome, com outra caixa, é recusado (409)", st == 409, (st, r))

print("2. o que não faz sentido")
for rotulo, extra in [
    ("fim antes do início", {"vigencia_ate": str(HOJE - timedelta(days=9))}),
    ("a mesma informação duas vezes", {"campos": [CAMPO, CAMPO]}),
    ("informação que passa da borda", {"campos": [{**CAMPO, "x": 60}]}),
    ("informação que não existe", {"campos": [{**CAMPO, "campo": "SALDO"}]}),
    ("cor inválida", {"campos": [{**CAMPO, "cor": "vermelho"}]}),
    ("largura impressa de 10 mm", {"largura_mm": 10}),
]:
    st, r = criar(dados(f"Ruim {rotulo}"[:60], **extra))
    checar(f"{rotulo}: 422", st == 422, (st, r))

print("3. a situação")
for nome, extra, espera in [
    ("Futuro", {"vigencia_de": str(HOJE + timedelta(days=5))}, "FUTURO"),
    ("Encerrado", {"vigencia_de": str(HOJE - timedelta(days=9)), "vigencia_ate": str(HOJE - timedelta(days=2))},
     "ENCERRADO"),
    ("Inativo", {"ativo": False}, "INATIVO"),
]:
    st, r = criar(dados(nome, **extra))
    checar(f"{nome.lower()}: {espera}", st == 201 and r["situacao"] == espera, (st, r))

print("4. os campos da arte")
arte = [
    {"campo": "VALOR", "x": 10.5, "y": 20.25, "largura": 40, "tamanho": 8, "cor": "#A8793A",
     "fonte": "SEM_SERIFA", "negrito": True, "alinhamento": "DIREITA"},
    {"campo": "CODIGO", "x": 30, "y": 70, "largura": 40, "tamanho": 5, "cor": "#000000",
     "fonte": "SERIFA", "negrito": False, "alinhamento": "CENTRO"},
]
st, r = chamar("PUT", f"/vales/modelos/{vale}",
               {**dados("Vale Natal"), "largura_mm": 200, "campos": arte}, token)
checar("grava posição, letra, cor e alinhamento", st == 200 and sem_texto(r["campos"]) == arte, (st, r))
st, r = chamar("GET", f"/vales/modelos/{vale}", token=token)
checar("e voltam iguais, com a largura impressa", st == 200 and sem_texto(r["campos"]) == arte and r["largura_mm"] == 200, r)
checar("manter o próprio nome não é repetição", r.get("nome") == f"Vale Natal {marca}", r)

print("5. a imagem")
st, bruto, _t = baixar(f"/vales/modelos/{vale}/prova.pdf", token)
checar("a prova sem imagem: 409", st == 409, (st, bruto[:200]))
st, r = enviar(vale, b"isto nao e imagem", token=token)
checar("arquivo que não é imagem: 400", st == 400, (st, r))
st, r = enviar(vale, b"\x00" * (8 * 1024 * 1024 + 1), token=token)
checar("acima de 8 MB: 413, com o limite na frase", st == 413 and "8 MB" in str(r), (st, r))
# 41 milhões de pixels de uma cor só: o arquivo é pequeno, e a memória para abrir, não.
st, r = enviar(vale, imagem(8200, 5000), token=token)
checar("pixels demais em arquivo pequeno: 400", st == 400 and "pixels" in str(r), (st, r))
st, r = enviar(vale, imagem(1280, 905), token=token)
primeira = r.get("imagem_url")
checar("PNG entra, com as medidas",
       st == 200 and (r.get("imagem_largura"), r.get("imagem_altura")) == (1280, 905), (st, r))
checar("e os campos continuam", sem_texto(r.get("campos") or []) == arte, r)
st, _b, tipo = baixar(primeira or "/nada")
checar("a arte abre", st == 200 and tipo.startswith("image/"), (st, tipo))
st, r = enviar(vale, imagem(800, 400, girada=True), "image/jpeg", "foto.jpg", token)
segunda = r.get("imagem_url")
checar("foto girada pela câmera: as medidas são as da tela",
       st == 200 and (r.get("imagem_largura"), r.get("imagem_altura")) == (400, 800), (st, r))
checar("trocar a imagem apaga a anterior", baixar(primeira or "/nada")[0] == 404 and segunda != primeira, segunda)

print("6. a prova")
st, bruto, tipo = baixar(f"/vales/modelos/{vale}/prova.pdf", token)
checar("com imagem, sai um PDF", st == 200 and bruto.startswith(b"%PDF-") and "pdf" in tipo, (st, tipo))
checar("sem login, não sai (401)", baixar(f"/vales/modelos/{vale}/prova.pdf")[0] == 401)

print("7. quem pode, e a exclusão")
cozinha = garantir_cozinha(chamar, token)
checar("a Cozinha entra para o teste", bool(cozinha))
checar("sem a permissão, não lista (403)", chamar("GET", "/vales/modelos", token=cozinha)[0] == 403)
checar("nem cria (403)", chamar("POST", "/vales/modelos", dados("Tentativa"), cozinha)[0] == 403)
checar("nem tira a prova (403)", baixar(f"/vales/modelos/{vale}/prova.pdf", cozinha)[0] == 403)
checar("vale que não existe: 404", chamar("GET", "/vales/modelos/999999999", token=token)[0] == 404)
st, lista = chamar("GET", "/vales/modelos", token=token)
checar("os quatro do teste estão na lista",
       st == 200 and set(criados) <= {x["id"] for x in lista} and len(criados) == 4, (st, criados))
st, r = chamar("DELETE", f"/vales/modelos/{vale}", token=token)
checar("exclui", st == 200, (st, r))
checar("e some, com a imagem junto",
       chamar("GET", f"/vales/modelos/{vale}", token=token)[0] == 404 and baixar(segunda or "/nada")[0] == 404)

print(f"\n{ok} passaram, {len(falhas)} falharam")
for x in falhas:
    print("  -", x)
sys.exit(1 if falhas else 0)
