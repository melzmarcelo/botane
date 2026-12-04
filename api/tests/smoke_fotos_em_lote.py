"""Fotos de produto por LINK e em LOTE pelo nome do arquivo (04/12/2026).

🔑 Pedido do dono: o base64 de uma foto tem 70 a 110 mil caracteres e o Claude não
consegue repeti-lo sem erro; 158 produtos sem foto no Cardápio Botané travavam ali.

0. as funções puras: link do Drive, chave do nome, página da pasta, redução da imagem,
   guarda contra endereço interno
1. `enviar_foto_do_produto` por link: baixa, reduz para 1200 px, devolve a `foto_url`;
   os dois juntos ou nenhum são recusados; link que não é imagem diz por quê
2. a prévia do ZIP: nova, substitui, sem produto, vários, repetido, o que não é imagem
3. gravar: pula quem tem foto, `escolhas` desempata, `arquivos` restringe
4. `/casar` (a tela) e a permissão

⚠️ Os arquivos são servidos por um servidor http NESTA suíte, em 127.0.0.1: só passa
porque a API local roda com `DEBUG=true` (no ar, loopback e http são recusados).

    python tests/smoke_fotos_em_lote.py        (API de pé na 9200, DEBUG=true)
"""

import functools
import http.server
import json
import os
import shutil
import sys
import threading
import urllib.error
import urllib.request
import uuid
import zipfile
from io import BytesIO

sys.path.insert(0, ".")
sys.path.insert(0, "tests")

from fastapi import HTTPException  # noqa: E402
from PIL import Image  # noqa: E402

from database import get_cursor, init_pool  # noqa: E402
from services import fotos_por_link as fl  # noqa: E402

BASE = "http://127.0.0.1:9200"
ADMIN = ("admin@botane.com.br", "botane123")
MARCA = "FL" + uuid.uuid4().hex[:6].upper()

ok = 0
falhas: list[str] = []


def checar(nome, condicao, detalhe=""):
    global ok
    if condicao:
        ok += 1
        print(f"  ok   {nome}")
    else:
        falhas.append(nome)
        print(f"  FALHA {nome} {detalhe}")


def chamar(metodo, caminho, corpo=None, token=None):
    req = urllib.request.Request(BASE + caminho, method=metodo)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    dados = json.dumps(corpo).encode() if corpo is not None else None
    try:
        with urllib.request.urlopen(req, dados, timeout=120) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        bruto = e.read()
        try:
            return e.code, json.loads(bruto or b"null")
        except json.JSONDecodeError:
            return e.code, {"detail": bruto.decode(errors="replace")}


def jpeg(largura, altura, cor=(200, 120, 40)) -> bytes:
    b = BytesIO()
    Image.new("RGB", (largura, altura), cor).save(b, "JPEG", quality=90)
    return b.getvalue()


def recusa(funcao, *args) -> str:
    try:
        funcao(*args)
    except HTTPException as e:
        return str(e.detail)
    return ""


# ---------------------------------------------------------------------------
print("\n0. funções puras")
d = fl.link_do_drive("https://drive.google.com/file/d/1AbCdEfGhIjKlMnOp/view?usp=sharing")
checar("link de arquivo do Drive", d and d.tipo == "arquivo" and d.id == "1AbCdEfGhIjKlMnOp", d)
d = fl.link_do_drive("https://drive.google.com/drive/u/0/folders/1PastaXyZ123456?usp=sharing")
checar("link de pasta do Drive", d and d.tipo == "pasta" and d.id == "1PastaXyZ123456", d)
d = fl.link_do_drive("https://drive.google.com/open?id=1AbCdEfGhIjKlMnOp&resourcekey=0-xy")
checar("open?id= com resourcekey", d and d.tipo == "arquivo" and d.resourcekey == "0-xy", d)
checar("link de fora do Drive não é do Drive", fl.link_do_drive("https://exemplo.com/a.jpg") is None)
checar("o download direto do Drive",
       fl.link_direto("https://drive.google.com/file/d/1AbCdEfGhIjKlMnOp/view").startswith(
           "https://drive.usercontent.google.com/download?id=1AbCdEfGhIjKlMnOp"))
checar("pasta no lugar de uma foto é recusada com o caminho certo",
       "lote" in recusa(fl.link_direto, "https://drive.google.com/drive/folders/1PastaXyZ123456"))
checar("chave ignora acento, caixa, separador e extensão",
       fl.chave_do_arquivo("pasta/Croissant_Créme - 2.JPG") == "CROISSANT CREME 2",
       fl.chave_do_arquivo("pasta/Croissant_Créme - 2.JPG"))
checar("e o nome do produto dá a mesma chave",
       fl.chave_do_nome("CROISSANT CRÉME (2)") == "CROISSANT CREME 2")
_pagina = ('<div class="flip-entries"><div class="flip-entry" id="entry-1ArqUmXXXXXX" tabindex="0">'
           '<a href="https://drive.google.com/file/d/1ArqUmXXXXXX/view?usp=drive_web">'
           '<div class="flip-entry-title">P&atilde;o de Queijo.jpg</div></a></div>'
           '<div class="flip-entry" id="entry-1SubPastaXXXX"><a href="https://drive.google.com/'
           'drive/folders/1SubPastaXXXX"><div class="flip-entry-title">velhas</div></a></div></div>')
itens, sub = fl._ler_pasta_html(_pagina)
checar("a página da pasta do Drive vira a lista (e a subpasta fica de fora)",
       itens == [("Pão de Queijo.jpg", "1ArqUmXXXXXX")] and sub == 1, (itens, sub))
conteudo, tipo, ext, reduzida = fl.preparar_imagem(jpeg(3000, 2000))
with Image.open(BytesIO(conteudo)) as _i:
    checar("foto grande é reduzida para 1200 px no lado maior",
           reduzida and _i.size == (1200, 800) and tipo == "image/jpeg", (_i.size, tipo))
_png = BytesIO()
Image.new("RGBA", (2000, 1000), (0, 0, 0, 0)).save(_png, "PNG")
_c, tipo, _e, _r = fl.preparar_imagem(_png.getvalue())
checar("PNG transparente reduzido vira WEBP (JPEG pintaria o fundo)", tipo == "image/webp", tipo)
_pequena = jpeg(400, 300)
checar("foto que já cabe fica como veio", fl.preparar_imagem(_pequena)[0] == _pequena)
checar("página no lugar da imagem diz para conferir o compartilhamento",
       "Qualquer pessoa" in recusa(fl.preparar_imagem, b"<!DOCTYPE html><html>login</html>"))
checar("endereço de rede interna é recusado",
       "interno" in recusa(fl._conferir_destino, "https://10.1.2.3/foto.jpg"))
checar("metadados da nuvem (169.254) também",
       "interno" in recusa(fl._conferir_destino, "https://169.254.169.254/latest"))
checar("ftp não", "https" in recusa(fl._conferir_destino, "ftp://exemplo.com/a.jpg"))

# ---------------------------------------------------------------------------
# O servidor dos arquivos
PASTA = os.path.join("tests", ".fotos-lote")
shutil.rmtree(PASTA, ignore_errors=True)
os.makedirs(PASTA)
with open(os.path.join(PASTA, "grande.jpg"), "wb") as f:
    f.write(jpeg(2600, 1300))
with open(os.path.join(PASTA, "pagina.html"), "w", encoding="utf-8") as f:
    f.write("<!DOCTYPE html><html><body>Faça login</body></html>")
with zipfile.ZipFile(os.path.join(PASTA, "fotos.zip"), "w") as z:
    z.writestr(f"fotos/{MARCA} Croissant Créme.jpg", jpeg(1600, 1200, (10, 200, 10)))
    z.writestr(f"fotos/{MARCA.lower()}_duplo.jpg", jpeg(300, 300))
    z.writestr(f"{MARCA} COM FOTO.jpg", jpeg(300, 300, (1, 2, 3)))
    z.writestr(f"{MARCA} NAO EXISTE.jpg", jpeg(300, 300))
    z.writestr(f"{MARCA} REPETIDO.jpg", jpeg(300, 300))
    z.writestr(f"{MARCA}-repetido.png", jpeg(300, 300))   # JPEG com nome .png: vale o conteúdo
    z.writestr("leia-me.txt", "nada")
    z.writestr(f"__MACOSX/fotos/._{MARCA} Croissant Créme.jpg", "lixo")

_srv = http.server.ThreadingHTTPServer(
    ("127.0.0.1", 0),
    functools.partial(type("H", (http.server.SimpleHTTPRequestHandler,),
                           {"log_message": lambda *a: None}), directory=PASTA))
threading.Thread(target=_srv.serve_forever, daemon=True).start()
SERV = f"http://127.0.0.1:{_srv.server_address[1]}"

_st, r = chamar("POST", "/auth/login", {"email": ADMIN[0], "senha": ADMIN[1]})
token = (r or {}).get("access_token")
checar("o administrador entra", bool(token))
init_pool()
criados: list[int] = []


def produto(nome, **extra) -> int:
    corpo = {"nome": nome, "tipo": "INSUMO", "um_estoque": "UN", "um_compra": "UN",
             "fator_compra": 1, "controla_estoque": False}
    _st, p = chamar("POST", "/produtos", corpo, token)
    criados.append(p["id"])
    if extra:
        chamar("PUT", f"/produtos/{p['id']}", extra, token)
    return p["id"]


def foto_de(id_produto):
    return chamar("GET", f"/produtos/{id_produto}", token=token)[1].get("foto_url")


try:
    P_LINK = produto(f"{MARCA} PELO LINK")
    P_CROISSANT = produto(f"{MARCA} CROISSANT CREME")
    P_DUPLO_A = produto(f"{MARCA} DUPLO")
    P_DUPLO_B = produto(f"{MARCA} OUTRO NOME", nome_catalogo=f"{MARCA} Duplo")
    P_COM_FOTO = produto(f"{MARCA} COM FOTO")
    P_REPETIDO = produto(f"{MARCA} REPETIDO")

    print("\n1. uma foto por link")
    st, r = chamar("PUT", f"/produtos/{P_LINK}/foto-base64",
                   {"imagem_url": f"{SERV}/grande.jpg"}, token)
    checar("grava pelo link e devolve a foto_url", st == 200 and str(r.get("foto_url", "")).startswith(
        "/arquivos/"), (st, r))
    checar("com o nome do arquivo do link", r.get("foto_nome") == "grande.jpg", r)
    if st == 200:
        with urllib.request.urlopen(BASE + r["foto_url"]) as resp, Image.open(
                BytesIO(resp.read())) as img:
            checar("e a foto gravada tem 1200 px no lado maior", img.size == (1200, 600), img.size)
    st, r = chamar("PUT", f"/produtos/{P_LINK}/foto-base64", {}, token)
    checar("sem link e sem base64 é recusado", st == 400, (st, r))
    st, r = chamar("PUT", f"/produtos/{P_LINK}/foto-base64",
                   {"imagem_url": f"{SERV}/grande.jpg", "imagem_base64": "A" * 20}, token)
    checar("os dois juntos também", st == 400, (st, r))
    st, r = chamar("PUT", f"/produtos/{P_LINK}/foto-base64",
                   {"imagem_url": f"{SERV}/nao-tem.jpg"}, token)
    checar("link que não existe diz o código", st == 400 and "404" in str(r), (st, r))
    st, r = chamar("PUT", f"/produtos/{P_LINK}/foto-base64",
                   {"imagem_url": f"{SERV}/pagina.html"}, token)
    checar("link que entrega uma página explica o compartilhamento",
           st == 400 and "página" in str(r), (st, r))
    st, r = chamar("PUT", f"/produtos/{P_LINK}/foto-base64",
                   {"imagem_url": "https://192.168.0.10/foto.jpg"}, token)
    checar("link para a rede interna é recusado pela rota", st == 400 and "interno" in str(r),
           (st, r))
    _b = BytesIO()
    Image.new("RGB", (50, 50), (9, 9, 9)).save(_b, "JPEG")
    import base64  # noqa: E402
    st, r = chamar("PUT", f"/produtos/{P_COM_FOTO}/foto-base64",
                   {"imagem_base64": base64.b64encode(_b.getvalue()).decode(),
                    "nome_arquivo": "antiga.jpg"}, token)
    checar("o base64 continua funcionando", st == 200 and r.get("foto_url"), (st, r))
    FOTO_ANTIGA = foto_de(P_COM_FOTO)

    print("\n2. a prévia do ZIP")
    LINK = f"{SERV}/fotos.zip"
    st, pv = chamar("POST", "/produtos/fotos-em-lote/previa", {"link": LINK}, token)
    checar("a prévia responde", st == 200 and pv.get("fonte") == "zip", (st, pv))
    por = {i["arquivo"]: i for i in pv.get("itens", [])}
    checar("6 imagens (o txt e o __MACOSX ficam de fora)", pv.get("total") == 6, list(por))
    checar("e o aviso diz que o txt não é imagem", any("não são imagem" in a for a in pv.get("avisos", [])),
           pv.get("avisos"))
    i = por.get(f"{MARCA} Croissant Créme.jpg", {})
    checar("acento e caixa não atrapalham: nova", i.get("situacao") == "nova"
           and (i.get("produto") or {}).get("id") == P_CROISSANT, i)
    i = por.get(f"{MARCA.lower()}_duplo.jpg", {})
    checar("nome e nome no cardápio iguais: vários, com os dois candidatos",
           i.get("situacao") == "varios"
           and {c["id"] for c in i.get("candidatos", [])} == {P_DUPLO_A, P_DUPLO_B}, i)
    checar("produto com foto: substitui", por.get(f"{MARCA} COM FOTO.jpg", {}).get("situacao")
           == "substitui", por.get(f"{MARCA} COM FOTO.jpg"))
    checar("sem produto", por.get(f"{MARCA} NAO EXISTE.jpg", {}).get("situacao") == "sem_produto")
    checar("dois arquivos no mesmo produto: repetido, os dois",
           por.get(f"{MARCA} REPETIDO.jpg", {}).get("situacao") == "repetido"
           and por.get(f"{MARCA}-repetido.png", {}).get("situacao") == "repetido")
    checar("a prévia não gravou nada", foto_de(P_CROISSANT) is None)

    print("\n3. gravar")
    escolha = [{"arquivo": f"{MARCA.lower()}_duplo.jpg", "id_produto": P_DUPLO_B}]
    st, g = chamar("POST", "/produtos/fotos-em-lote/gravar",
                   {"link": LINK, "escolhas": escolha}, token)
    gravados = {x["arquivo"]: x for x in g.get("gravados", [])}
    checar("grava a nova e a escolhida na mão",
           st == 200 and set(gravados) == {f"{MARCA} Croissant Créme.jpg",
                                           f"{MARCA.lower()}_duplo.jpg"}, (st, g))
    checar("devolvendo a foto_url de cada uma",
           all(str(x.get("foto_url", "")).startswith("/arquivos/") for x in gravados.values()))
    checar("a foto ficou no produto certo", foto_de(P_DUPLO_B) and not foto_de(P_DUPLO_A))
    checar("a de 1600 px foi reduzida",
           gravados.get(f"{MARCA} Croissant Créme.jpg", {}).get("reduzida") is True)
    checar("pular_com_foto (padrão) não trocou a foto que já havia",
           foto_de(P_COM_FOTO) == FOTO_ANTIGA)
    checar("e conta o pulado com o motivo",
           {p["arquivo"] for p in g.get("pulados", [])} >= {f"{MARCA} COM FOTO.jpg",
                                                          f"{MARCA} NAO EXISTE.jpg",
                                                          f"{MARCA} REPETIDO.jpg"},
           g.get("pulados"))
    st, g = chamar("POST", "/produtos/fotos-em-lote/gravar",
                   {"link": LINK, "pular_com_foto": False,
                    "arquivos": [f"{MARCA} COM FOTO.jpg"]}, token)
    checar("sem pular, e só o arquivo pedido: troca aquela e nenhuma outra",
           st == 200 and [x["arquivo"] for x in g.get("gravados", [])] == [f"{MARCA} COM FOTO.jpg"]
           and g["gravados"][0]["substituiu"] is True, (st, g))
    checar("a foto antiga saiu do banco", foto_de(P_COM_FOTO) != FOTO_ANTIGA)
    with get_cursor() as cur:
        cur.execute("SELECT count(*) AS n FROM arquivos WHERE nome = %s",
                    (FOTO_ANTIGA.split("/")[-1],))
        checar("(o arquivo velho foi apagado junto)", cur.fetchone()["n"] == 0)
        cur.execute("""SELECT count(*) AS n FROM auditoria
                        WHERE entidade = 'produto' AND id_entidade = %s
                          AND depois->>'origem' = 'lote'""", (str(P_DUPLO_B),))
        checar("a auditoria marca a origem lote", cur.fetchone()["n"] == 1)

    print("\n4. a tela (/casar) e a permissão")
    st, c = chamar("POST", "/produtos/fotos-em-lote/casar",
                   {"nomes": [f"{MARCA} croissant creme.webp", "qualquer coisa.jpg"]}, token)
    sit = [i["situacao"] for i in c.get("itens", [])]
    checar("casar pelos nomes: agora substitui (ganhou foto) e sem produto",
           st == 200 and sit == ["substitui", "sem_produto"], (st, c))
    st, _ = chamar("POST", "/produtos/fotos-em-lote/casar", {"nomes": ["x.jpg"]})
    checar("sem login é barrado", st in (401, 403), st)
    st, _ = chamar("POST", "/produtos/fotos-em-lote/previa",
                   {"link": f"{SERV}/pagina.html"}, token)
    checar("link que não é pasta nem ZIP é recusado", st == 400, st)
finally:
    _srv.shutdown()
    shutil.rmtree(PASTA, ignore_errors=True)
    with get_cursor() as cur:
        cur.execute("SELECT foto_url FROM produtos WHERE id = ANY(%s)", (criados,))
        nomes = [r["foto_url"].split("/")[-1] for r in cur.fetchall() if r["foto_url"]]
        cur.execute("DELETE FROM arquivos WHERE nome = ANY(%s)", (nomes,))
        for pid in criados:
            cur.execute("DELETE FROM produtos WHERE id = %s", (pid,))

print()
print(f"{ok} passaram, {len(falhas)} falharam")
for f in falhas:
    print("  -", f)
raise SystemExit(1 if falhas else 0)
