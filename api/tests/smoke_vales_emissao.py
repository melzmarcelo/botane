"""Vales, parte 2: a emissão (migração 171).

O que este arquivo cobra:

1. só se emite de modelo pronto: em vigência, com valores, imagem e o Código na arte
2. o valor sai só da lista; repetir o envio não cria outro vale
3. aguardando pagamento: sem código, sem validade e sem impressão
4. confirmar: código, validade pelo modelo e valor pago (menor pode, maior não); repetir não troca
5. duas confirmações ao mesmo tempo geram UM código
6. o código não aparece na lista nem na auditoria; sai no PDF, que não fica em cache
7. cancelar só antes do pagamento; modelo com vale emitido não se apaga
8. mudar o modelo não muda o que já foi emitido; quem não tem a permissão não emite nem confirma

⚠️ **Vale emitido não se apaga pelo sistema, de propósito.** A limpeza é por SQL e casa com a MARCA
desta rodada (chave do vale e nome do modelo): apontada para outro banco, não acha nada.

    python tests/smoke_vales_emissao.py      (API de pé na 9200)
"""

import atexit
import io
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

sys.path.insert(0, ".")
sys.path.insert(0, "tests")

from PIL import Image  # noqa: E402

from comum import garantir_cozinha  # noqa: E402
from database import get_cursor  # noqa: E402
from services.contas_fixas import somar_meses  # noqa: E402

BASE = os.environ.get("BOTANE_API", "http://127.0.0.1:9200")
ADMIN = ("admin@botane.com.br", "botane123")
UNIDADE = 1
ok = 0
falhas: list[str] = []
FORMATO = re.compile(r"[2-9A-HJ-KM-NP-Z]{4}-[2-9A-HJ-KM-NP-Z]{4}-[2-9A-HJ-KM-NP-Z]{4}")


def pedir(metodo, caminho, corpo=None, token=None, bruto=None, tipo="application/json"):
    """(status, bytes, cabeçalhos)."""
    req = urllib.request.Request(BASE + caminho, method=metodo)
    req.add_header("X-Unidade", str(UNIDADE))
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    if corpo is not None:
        bruto = json.dumps(corpo, default=str).encode()
    if bruto is not None:
        req.data = bruto
        req.add_header("Content-Type", tipo)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, r.read(), r.headers
    except urllib.error.HTTPError as e:
        return e.code, e.read(), e.headers


def chamar(metodo, caminho, corpo=None, token=None):
    st, b, _ = pedir(metodo, caminho, corpo, token)
    try:
        return st, json.loads(b or b"null")
    except ValueError:
        return st, {"detail": b[:200].decode(errors="replace")}


def checar(nome, condicao, extra=""):
    global ok
    if condicao:
        ok += 1
        print(f"  ok   {nome}")
    else:
        falhas.append(nome)
        print(f"  FALHA {nome} {str(extra)[:400]}")


st, r = chamar("POST", "/auth/login", {"email": ADMIN[0], "senha": ADMIN[1]})
if st != 200:
    print("API não respondeu ao login:", st, r)
    sys.exit(1)
token = r["access_token"]
marca = uuid.uuid4().hex[:10]
PREFIXO = f"smoke-emissao-{marca}-"
modelos: list[int] = []
_st, parametros = chamar("GET", f"/unidades/{UNIDADE}/parametros", token=token)
estava_ligado = bool((parametros or {}).get("reservas_ligado"))


def _devolver():
    try:
        with get_cursor() as cur:
            cur.execute("DELETE FROM vales WHERE chave LIKE %s", (PREFIXO + "%",))
    except Exception as e:  # noqa: BLE001
        print("limpeza dos vales falhou:", e)
    for i in modelos:
        chamar("DELETE", f"/vales/modelos/{i}", token=token)
    if not estava_ligado:
        chamar("PUT", f"/unidades/{UNIDADE}/parametros", {"reservas_ligado": False}, token)


atexit.register(_devolver)
if not estava_ligado:
    chamar("PUT", f"/unidades/{UNIDADE}/parametros", {"reservas_ligado": True}, token)

HOJE = date.today()
CODIGO = {"campo": "CODIGO", "x": 25, "y": 60, "largura": 50, "tamanho": 6}
VALOR = {"campo": "VALOR", "x": 25, "y": 10, "largura": 50, "tamanho": 8}


def modelo_com(nome, **k):
    return {"nome": f"{nome} {marca}", "vigencia_de": str(HOJE - timedelta(days=1)), "vigencia_ate": None,
            "campos": [VALOR, CODIGO], "valores": [300, 100], "validade_meses": 3, **k}


def criar_modelo(nome, imagem=True, **k):
    s, m = chamar("POST", "/vales/modelos", modelo_com(nome, **k), token)
    if s != 201:
        return s, m
    modelos.append(m["id"])
    if imagem:
        png = io.BytesIO()
        Image.new("RGB", (600, 400), (246, 235, 223)).save(png, "PNG")
        lim = uuid.uuid4().hex
        corpo = (f'--{lim}\r\nContent-Disposition: form-data; name="arquivo"; filename="a.png"\r\n'
                 f"Content-Type: image/png\r\n\r\n").encode() + png.getvalue() + f"\r\n--{lim}--\r\n".encode()
        s, b, _ = pedir("POST", f"/vales/modelos/{m['id']}/imagem", token=token, bruto=corpo,
                        tipo=f"multipart/form-data; boundary={lim}")
        return (201 if s == 200 else s), json.loads(b or b"null")
    return s, m


def emitir(id_modelo, valor=100, chave=None, tk=None, presenteia=f"Ana {marca}", recebe="Beto"):
    return chamar("POST", "/vales/emissoes",
                  {"id_modelo": id_modelo, "valor": valor, "presenteia": presenteia, "recebe": recebe,
                   "chave": chave or PREFIXO + uuid.uuid4().hex[:8]}, tk or token)


def confirmar(id_vale, tk=None, **k):
    return chamar("POST", f"/vales/emissoes/{id_vale}/confirmar", {"forma_pagamento": "PIX", **k}, tk or token)


def codigo_no_banco(id_vale):
    with get_cursor() as cur:
        cur.execute("SELECT codigo FROM vales WHERE id = %s AND chave LIKE %s", (id_vale, PREFIXO + "%"))
        linha = cur.fetchone()
    return linha["codigo"] if linha else None


print("1. só de modelo pronto")
st, m = criar_modelo("Emissao pronta")
checar("modelo pronto, com os valores em ordem e 3 meses",
       st == 201 and m["valores"] == [100, 300] and m["validade_meses"] == 3, (st, m))
if st != 201:
    print(f"\n{ok} passaram, {len(falhas)} falharam")
    sys.exit(1)
modelo = m["id"]
for nome, k in [("sem valores", {"valores": []}), ("sem imagem", {"imagem": False}),
                ("sem o codigo na arte", {"campos": [VALOR]}), ("inativo", {"ativo": False}),
                ("futuro", {"vigencia_de": str(HOJE + timedelta(days=3))})]:
    st, x = criar_modelo(f"Emissao {nome}", **k)
    s2, r = emitir(x.get("id") or 0)
    checar(f"{nome}: não emite (409)", st == 201 and s2 == 409, (st, s2, r))
st, prontos = chamar("GET", "/vales/emissoes/modelos", token=token)
checar("a tela só oferece os prontos", st == 200 and [x["id"] for x in prontos if x["id"] in modelos] == [modelo],
       (st, prontos))

print("2. o pedido")
st, r = emitir(modelo, valor=150)
checar("valor fora da lista: 409", st == 409, (st, r))
chave = PREFIXO + "repetida01"
st, v = emitir(modelo, chave=chave)
checar("emite, aguardando pagamento", st == 201 and v["situacao"] == "AGUARDANDO" and v["valor"] == 100, (st, v))
vale = v.get("id")
checar("sem código nem validade", v.get("codigo_final") is None and v.get("validade") is None, v)
st, r = emitir(modelo, chave=chave)
checar("repetir o envio devolve o mesmo vale", r.get("id") == vale, (st, r))
st, r = emitir(modelo, valor=300, chave=chave)
checar("a mesma chave com outro valor: 409", st == 409, (st, r))
chave2 = PREFIXO + "juntas0001"
with ThreadPoolExecutor(4) as ex:
    juntos = list(ex.map(lambda _: emitir(modelo, chave=chave2), range(4)))
checar("quatro envios juntos criam um vale só",
       all(s == 201 for s, _ in juntos) and len({x["id"] for _, x in juntos}) == 1, juntos)
checar("sem pagamento, não imprime (409)", pedir("GET", f"/vales/emissoes/{vale}/vale.pdf", token=token)[0] == 409)

print("3. a confirmação do pagamento")
st, r = confirmar(vale, valor_pago=120)
checar("pago maior que o valor: 422", st == 422, (st, r))
st, r = confirmar(vale, forma_pagamento="FIADO")
checar("forma que não existe: 422", st == 422, (st, r))
st, v = confirmar(vale, valor_pago=90)
checar("confirma por 90 um vale de 100, e guarda os dois",
       st == 200 and (v["situacao"], v["valor"], v["valor_pago"]) == ("ATIVO", 100, 90), (st, v))
checar("a validade são 3 meses depois da confirmação", v.get("validade") == str(somar_meses(HOJE, 3)), v.get("validade"))
checar("com quem confirmou e a forma", bool(v.get("confirmado_por")) and v.get("forma_pagamento") == "PIX", v)
codigo = codigo_no_banco(vale)
checar("o código tem o formato, e a tela recebe só o fim",
       bool(codigo and FORMATO.fullmatch(codigo)) and v.get("codigo_final") == codigo[-4:] and "codigo" not in v,
       "formato ou campo a mais")
st, r = confirmar(vale, valor_pago=90)
checar("repetir a confirmação não troca o código", st == 200 and codigo_no_banco(vale) == codigo, st)
st, r = confirmar(vale, valor_pago=100)
checar("confirmar de novo com outro valor: 409", st == 409, (st, r))

_s, w = emitir(modelo, valor=300)
with ThreadPoolExecutor(4) as ex:
    juntas = list(ex.map(lambda _: confirmar(w["id"]), range(4)))
checar("quatro confirmações juntas: todas respondem, com um código só",
       all(s == 200 for s, _ in juntas) and len({x["codigo_final"] for _, x in juntas}) == 1, [s for s, _ in juntas])
checar("sem informar o pago, vale o valor do vale", juntas[0][1].get("valor_pago") == 300, juntas[0][1].get("valor_pago"))
checar("e os códigos dos dois vales são diferentes", codigo_no_banco(w["id"]) not in (None, codigo))

print("4. onde o código aparece")
st, b, cab = pedir("GET", f"/vales/emissoes/{vale}/vale.pdf", token=token)
checar("pago, imprime em PDF, sem cache",
       st == 200 and b.startswith(b"%PDF-") and "no-store" in (cab.get("Cache-Control") or ""), (st, cab.get("Cache-Control")))
st, b, cab = pedir("GET", f"/vales/emissoes?busca={marca}&limite=100", token=token)
checar("a lista acha pelo nome e não traz nenhum código",
       st == 200 and str(vale).encode() in b and not FORMATO.search(b.decode()), st)
checar("e diz o total", cab.get("X-Total") is not None, dict(cab))
with get_cursor() as cur:
    cur.execute("""SELECT acao, coalesce(antes::text, '') || coalesce(depois::text, '') AS texto FROM auditoria
                    WHERE entidade = 'vale' AND id_entidade::text = %s""", (str(vale),))
    trilha = [dict(x) for x in cur.fetchall()]
checar("a auditoria registra emitir, confirmar e imprimir",
       {"emitir", "confirmar_pagamento", "imprimir"} <= {x["acao"] for x in trilha}, [x["acao"] for x in trilha])
checar("e nunca guarda o código", not any(FORMATO.search(x["texto"]) for x in trilha))

print("5. cancelar, e o modelo usado")
_s, c = emitir(modelo)
st, r = chamar("POST", f"/vales/emissoes/{c['id']}/cancelar", {"motivo": "  "}, token)
checar("cancelar sem motivo: 422", st == 422, (st, r))
st, r = chamar("POST", f"/vales/emissoes/{c['id']}/cancelar", {"motivo": "desistiu"}, token)
checar("antes do pagamento, cancela com o motivo", st == 200 and (r["situacao"], r["motivo"]) == ("CANCELADO", "desistiu"), (st, r))
checar("cancelado não se confirma (409)", confirmar(c["id"])[0] == 409)
checar("pago não se cancela por aqui (409)",
       chamar("POST", f"/vales/emissoes/{vale}/cancelar", {"motivo": "teste"}, token)[0] == 409)
checar("modelo com vale emitido não se apaga (409)", chamar("DELETE", f"/vales/modelos/{modelo}", token=token)[0] == 409)
_s, antes = emitir(modelo)
st, r = chamar("PUT", f"/vales/modelos/{modelo}", modelo_com("Emissao pronta", valores=[500], validade_meses=12), token)
st2, depois = confirmar(antes["id"])
checar("mudar o modelo não muda o vale já pedido",
       st == 200 and st2 == 200 and depois["valor"] == 100 and depois["validade"] == str(somar_meses(HOJE, 3)), (st, st2, depois))

print("6. quem pode")
cozinha = garantir_cozinha(chamar, token)
checar("a Cozinha entra para o teste", bool(cozinha))
checar("sem a permissão: não lista, não emite, não confirma e não imprime (403)",
       chamar("GET", "/vales/emissoes", token=cozinha)[0] == 403
       and emitir(modelo, 500, tk=cozinha)[0] == 403 and confirmar(vale, tk=cozinha)[0] == 403
       and pedir("GET", f"/vales/emissoes/{vale}/vale.pdf", token=cozinha)[0] == 403)
checar("sem login, não imprime (401)", pedir("GET", f"/vales/emissoes/{vale}/vale.pdf")[0] == 401)
with get_cursor() as cur:
    cur.execute("""SELECT pp.chave FROM papeis p JOIN papel_permissoes pp ON pp.id_papel = p.id
                    WHERE p.sistema AND p.nome = 'Salão' AND pp.chave LIKE 'vales.%%'""")
    salao = {x["chave"] for x in cur.fetchall()}
checar("o Salão emite, confirma e vê o código, sem mexer no cadastro",
       salao == {"vales.emitir", "vales.confirmar", "vales.ver_codigo"}, salao)

# 173 (pedido do dono, 02/12/2026): o balcão. ⚠️ Desde a seção 5 o modelo só tem o valor 500.
print("7. vendido no PDV, o código à mão e os cartões em branco")
_s, p1 = emitir(modelo, valor=500)
st, r = confirmar(p1["id"], forma_pagamento="PDV", cupom="  004512 ")
checar("confirma com a forma PDV e o cupom (sem os espaços)",
       st == 200 and (r["forma_pagamento"], r["cupom"]) == ("PDV", "004512"), (st, r))
st, r = confirmar(p1["id"], forma_pagamento="PDV", cupom="004512")
checar("repetir com o mesmo cupom é toque duplo", st == 200, (st, r))
st, r = confirmar(p1["id"], forma_pagamento="PDV", cupom="999")
checar("com outro cupom: 409", st == 409, (st, r))
_s, p2 = emitir(modelo, valor=500)
st, r = confirmar(p2["id"], forma_pagamento="PDV")
checar("o cupom não é obrigatório", st == 200 and r["cupom"] is None, (st, r))
_s, p3 = emitir(modelo, valor=500)
st, r = confirmar(p3["id"], forma_pagamento="PIX", cupom="123")
checar("cupom fora do PDV é descartado", st == 200 and r["cupom"] is None, (st, r))
st, b, _c = pedir("GET", f"/vales/emissoes?busca=004512&limite=100", token=token)
checar("a lista acha pelo cupom", st == 200 and [x["id"] for x in json.loads(b)] == [p1["id"]], b[:200])

st, r = chamar("POST", f"/vales/emissoes/{p1['id']}/codigo", token=token)
checar("Ver código devolve o código inteiro do vale pago", st == 200 and r.get("codigo") == codigo_no_banco(p1["id"]), st)
st, b, cab = pedir("POST", f"/vales/emissoes/{p1['id']}/codigo", token=token)
checar("sem cache", "no-store" in (cab.get("Cache-Control") or ""), cab.get("Cache-Control"))
_s, p4 = emitir(modelo, valor=500)
checar("antes do pagamento não há código (409)", chamar("POST", f"/vales/emissoes/{p4['id']}/codigo", token=token)[0] == 409)
checar("sem a permissão: 403", chamar("POST", f"/vales/emissoes/{p1['id']}/codigo", token=cozinha)[0] == 403)
# 🔑 Ver o código é chave À PARTE, configurável em Permissões: dada só ela à Cozinha, vê o código e
# continua sem emitir.
with get_cursor() as cur:
    cur.execute("""INSERT INTO papel_permissoes (id_papel, chave)
                   SELECT id, 'vales.ver_codigo' FROM papeis WHERE sistema AND nome = 'Cozinha'
                   ON CONFLICT DO NOTHING RETURNING id_papel""")
    dei = bool(cur.fetchall())
try:
    st, r = chamar("POST", f"/vales/emissoes/{p1['id']}/codigo", token=cozinha)
    checar("com só a chave vales.ver_codigo, vê o código e não emite",
           st == 200 and r.get("codigo") == codigo_no_banco(p1["id"]) and emitir(modelo, 500, tk=cozinha)[0] == 403, st)
finally:
    if dei:
        with get_cursor() as cur:
            cur.execute("""DELETE FROM papel_permissoes WHERE chave = 'vales.ver_codigo'
                             AND id_papel IN (SELECT id FROM papeis WHERE sistema AND nome = 'Cozinha')""")
with get_cursor() as cur:
    cur.execute("""SELECT coalesce(depois::text, '') AS texto FROM auditoria
                    WHERE entidade = 'vale' AND id_entidade::text = %s AND acao = 'ver_codigo'""", (str(p1["id"]),))
    vistas = [x["texto"] for x in cur.fetchall()]
# Três: duas do admin e a da Cozinha com só a chave vales.ver_codigo.
checar("cada consulta fica na auditoria, sem o código", len(vistas) == 3 and not any(FORMATO.search(x) for x in vistas), vistas)


def paginas(b: bytes) -> int:
    return len(re.findall(rb"/Type\s*/Page[^s]", b))


base = f"/vales/emissoes/modelos/{modelo}/cartoes.pdf"
st, b, _c = pedir("GET", f"{base}?quantidade=3", token=token)
checar("3 cartões, um por folha: 3 páginas", st == 200 and b.startswith(b"%PDF-") and paginas(b) == 3, (st, paginas(b)))
st, b, _c = pedir("GET", f"{base}?quantidade=3&folha=A4", token=token)
# 148 × 98,7 mm: dois por A4 em pé (deitada, cabe um só).
checar("3 cartões de 148 mm na A4: 2 folhas, dois por folha", st == 200 and paginas(b) == 2, (st, paginas(b)))
st, b, _c = pedir("GET", f"{base}?quantidade=10&folha=A4", token=token)
checar("10 cartões na A4: 5 folhas", st == 200 and paginas(b) == 5, (st, paginas(b)))
st, b, _c = pedir("GET", f"{base}?quantidade=2&valor=500", token=token)
checar("com um valor da lista, imprime", st == 200 and paginas(b) == 2, st)
checar("valor fora da lista: 409", pedir("GET", f"{base}?quantidade=2&valor=77", token=token)[0] == 409)
checar("quantidade 0 ou 101: 422", pedir("GET", f"{base}?quantidade=0", token=token)[0] == 422
       and pedir("GET", f"{base}?quantidade=101", token=token)[0] == 422)
checar("sem a permissão: 403", pedir("GET", f"{base}?quantidade=1", token=cozinha)[0] == 403)
_s, rascunho = criar_modelo("Emissao sem codigo para cartao", campos=[VALOR])
checar("modelo sem o Código na arte não imprime cartões (409)",
       pedir("GET", f"/vales/emissoes/modelos/{rascunho['id']}/cartoes.pdf?quantidade=1", token=token)[0] == 409)
with get_cursor() as cur:
    cur.execute("""SELECT count(*) AS n FROM auditoria WHERE entidade = 'vale_modelo'
                    AND id_entidade::text = %s AND acao = 'imprimir_cartoes'""", (str(modelo),))
    n = cur.fetchone()["n"]
checar("a impressão dos cartões fica na auditoria", n == 4, n)

print("8. quem presenteia é opcional, e a validade sai como 'Usar até:'")
import fitz  # noqa: E402  (só aqui: ler o texto do PDF)

VALIDADE_NA_ARTE = {"campo": "VALIDADE", "x": 25, "y": 80, "largura": 50, "tamanho": 5}
st, r = chamar("PUT", f"/vales/modelos/{modelo}",
               modelo_com("Emissao pronta", valores=[500], validade_meses=12, campos=[VALOR, CODIGO, VALIDADE_NA_ARTE]), token)
checar("o modelo ganha a validade na arte", st == 200, (st, r))
st, sem = chamar("POST", "/vales/emissoes", {"id_modelo": modelo, "valor": 500, "presenteia": "   ",
                                             "recebe": None, "chave": PREFIXO + uuid.uuid4().hex[:8]}, token)
checar("emite sem quem presenteia (só espaços vira vazio)", st == 201 and sem["presenteia"] is None, (st, sem))
st, r = confirmar(sem["id"], forma_pagamento="PDV")
st, b, _c = pedir("GET", f"/vales/emissoes/{sem['id']}/vale.pdf", token=token)
texto = fitz.open(stream=b, filetype="pdf")[0].get_text() if st == 200 else ""
validade = date.fromisoformat(r["validade"])
checar("e imprime, com 'Usar até: dd/mm/aaaa'", f"Usar até: {validade:%d/%m/%Y}" in texto, texto)
st, b, _c = pedir("GET", f"{base}?quantidade=1", token=token)
texto = fitz.open(stream=b, filetype="pdf")[0].get_text() if st == 200 else ""
checar("o cartão em branco traz 'Usar até:' sem data", "Usar até:" in texto and not re.search(r"\d{2}/\d{2}/\d{4}", texto), texto)
st, b, _c = pedir("GET", f"/vales/modelos/{modelo}/prova.pdf", token=token)
texto = fitz.open(stream=b, filetype="pdf")[0].get_text() if st == 200 else ""
checar("a prova mostra o exemplo com 'Usar até:'", "Usar até: 31/12/2099" in texto, texto)

# Venda pelo WhatsApp (dono, 02/12/2026): a conversa é no celular da loja; o sistema guarda o telefone
# e registra o envio, que pode ser depois.
print("9. o telefone e o envio pelo WhatsApp")
nova = lambda **k: chamar("POST", "/vales/emissoes", {"id_modelo": modelo, "valor": 500, "presenteia": None,  # noqa: E731
                                                      "recebe": None, "chave": PREFIXO + uuid.uuid4().hex[:8], **k}, token)
st, r = nova(telefone="12345")
checar("telefone sem DDD: 422", st == 422, (st, r))
st, w1 = nova(telefone="(47) 99910-5033")
checar("emite com o telefone, guardado só com os números", st == 201 and w1["telefone"] == "47999105033", (st, w1))
st, r = chamar("POST", f"/vales/emissoes/{w1['id']}/whatsapp", {}, token)
checar("antes do pagamento, não se envia (409)", st == 409, (st, r))
confirmar(w1["id"], forma_pagamento="PIX")
st, r = chamar("POST", f"/vales/emissoes/{w1['id']}/whatsapp", {}, token)
checar("pago, registra o envio com quem e quando, e mantém o telefone",
       st == 200 and r["enviado_em"] and r["enviado_por"] and r["telefone"] == "47999105033", (st, r))
primeiro = r.get("enviado_em")
st, r = chamar("POST", f"/vales/emissoes/{w1['id']}/whatsapp", {"telefone": "47 3333-4444"}, token)
checar("enviar de novo troca o telefone e atualiza o registro",
       st == 200 and r["telefone"] == "4733334444" and r["enviado_em"] >= primeiro, (st, r))
st, b, _c = pedir("GET", "/vales/emissoes?busca=3333-4444&limite=100", token=token)
checar("a lista acha pelo telefone, com ou sem máscara", st == 200 and [x["id"] for x in json.loads(b)] == [w1["id"]], b[:200])
checar("sem a permissão: 403", chamar("POST", f"/vales/emissoes/{w1['id']}/whatsapp", {}, cozinha)[0] == 403)
with get_cursor() as cur:
    cur.execute("""SELECT count(*) AS n FROM auditoria WHERE entidade = 'vale' AND id_entidade::text = %s
                     AND acao = 'enviar_whatsapp'""", (str(w1["id"]),))
    n = cur.fetchone()["n"]
checar("cada envio fica na auditoria", n == 2, n)

print(f"\n{ok} passaram, {len(falhas)} falharam")
for x in falhas:
    print("  -", x)
sys.exit(1 if falhas else 0)
