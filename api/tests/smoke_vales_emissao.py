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
checar("o Salão emite, confirma, vê o código e dá baixa, sem mexer no cadastro nem estornar",
       salao == {"vales.emitir", "vales.confirmar", "vales.ver_codigo", "vales.baixar"}, salao)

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

print("8. quem presenteia é opcional; a validade sai só com a data; emissão e textos livres (03/12/2026)")
import fitz  # noqa: E402  (só aqui: ler o texto do PDF)

VALIDADE_NA_ARTE = {"campo": "VALIDADE", "x": 25, "y": 80, "largura": 50, "tamanho": 5}
EMISSAO_NA_ARTE = {"campo": "EMISSAO", "x": 25, "y": 88, "largura": 50, "tamanho": 4}
USAR_ATE = {"campo": "TEXTO1", "texto": "Valido ate:", "x": 2, "y": 80, "largura": 20, "tamanho": 4}
st, r = chamar("PUT", f"/vales/modelos/{modelo}", modelo_com(
    "Emissao pronta", valores=[500], validade_meses=12,
    campos=[VALOR, CODIGO, VALIDADE_NA_ARTE, {**USAR_ATE, "texto": "   "}]), token)
checar("texto livre vazio é recusado (422)", st == 422, (st, r))
st, r = chamar("PUT", f"/vales/modelos/{modelo}", modelo_com(
    "Emissao pronta", valores=[500], validade_meses=12, codigo_mascara="xxx",
    campos=[VALOR, CODIGO, VALIDADE_NA_ARTE]), token)
checar("máscara com menos de 6 posições sorteadas: 422", st == 422, (st, r))
st, r = chamar("PUT", f"/vales/modelos/{modelo}", modelo_com(
    "Emissao pronta", valores=[500], validade_meses=12, codigo_mascara="bot-9999-xxxx",
    campos=[VALOR, CODIGO, VALIDADE_NA_ARTE, EMISSAO_NA_ARTE, USAR_ATE]), token)
checar("o modelo ganha validade, emissão, um texto livre e a máscara (em maiúscula)",
       st == 200 and r.get("codigo_mascara") == "BOT-9999-XXXX"
       and any(c.get("texto") == "Valido ate:" for c in r.get("campos", [])), (st, r))
st, sem = chamar("POST", "/vales/emissoes", {"id_modelo": modelo, "valor": 500, "presenteia": "   ",
                                             "recebe": None, "chave": PREFIXO + uuid.uuid4().hex[:8]}, token)
checar("emite sem quem presenteia (só espaços vira vazio)", st == 201 and sem["presenteia"] is None, (st, sem))
st, r = confirmar(sem["id"], forma_pagamento="PDV")
st, b, _c = pedir("GET", f"/vales/emissoes/{sem['id']}/vale.pdf", token=token)
texto = fitz.open(stream=b, filetype="pdf")[0].get_text() if st == 200 else ""
validade = date.fromisoformat(r["validade"])
checar("e imprime a validade só com a data (sem 'Usar até:')",
       f"{validade:%d/%m/%Y}" in texto and "Usar até" not in texto, texto)
checar("a data de emissão é a da aprovação (hoje)", f"{date.today():%d/%m/%Y}" in texto, texto)
checar("e o texto livre sai escrito", "Valido ate:" in texto, texto)
cod = codigo_no_banco(sem["id"])
checar("o código segue a máscara BOT-9999-XXXX",
       bool(re.fullmatch(r"BOT-[2-9]{4}-[23456789ABCDEFGHJKMNPQRSTUVWXYZ]{4}", cod or "")), cod)
st, achado = chamar("POST", "/vales/uso/consultar", {"codigo": (cod or "").replace("-", "").lower()}, token)
checar("o caixa acha o vale digitando sem traço e em minúscula", st == 200 and achado.get("id") == sem["id"],
       (st, achado))
st, b, _c = pedir("GET", f"{base}?quantidade=1", token=token)
texto = fitz.open(stream=b, filetype="pdf")[0].get_text() if st == 200 else ""
checar("o cartão em branco não traz data nem 'Usar até:', e traz o texto livre",
       "Usar até" not in texto and not re.search(r"\d{2}/\d{2}/\d{4}", texto) and "Valido ate:" in texto, texto)
st, b, _c = pedir("GET", f"/vales/modelos/{modelo}/prova.pdf", token=token)
texto = fitz.open(stream=b, filetype="pdf")[0].get_text() if st == 200 else ""
checar("a prova mostra os exemplos (vencimento e emissão) e o texto livre",
       "31/12/2099" in texto and "01/12/2026" in texto and "Valido ate:" in texto, texto)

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

# 173 (pedido do dono, 02/12/2026): a venda pelo SITE. O cliente pede, paga por Pix e envia o
# comprovante; a loja confirma e envia. ⚠️ A configuração do site é da casa: guardada e devolvida.
print("10. a venda pelo site: Pix, comprovante e a loja confirmando")
import random  # noqa: E402

from services import pix  # noqa: E402

FONE = f"4798{random.randint(1000000, 9999999)}"
with get_cursor() as cur:
    cur.execute("SELECT * FROM vale_site_config WHERE id_unidade = %s", (UNIDADE,))
    config_antes = cur.fetchone()
    # 189: a chave Pix é do cadastro da loja — guardada e devolvida como o resto.
    cur.execute("SELECT pix_tipo_chave, pix_chave, pix_recebedor, pix_cidade FROM unidades WHERE id = %s", (UNIDADE,))
    pix_antes = dict(cur.fetchone())


def _devolver_site():
    with get_cursor() as cur:
        cur.execute("""UPDATE unidades SET pix_tipo_chave = %s, pix_chave = %s, pix_recebedor = %s, pix_cidade = %s
                        WHERE id = %s""", (*pix_antes.values(), UNIDADE))
        cur.execute("DELETE FROM vales WHERE origem = 'SITE' AND telefone = %s", (FONE,))
        cur.execute("DELETE FROM reserva_clientes WHERE id_unidade = %s AND telefone = %s", (UNIDADE, FONE))
        cur.execute("DELETE FROM vale_site_config WHERE id_unidade = %s", (UNIDADE,))
        if config_antes:
            c = dict(config_antes)
            cur.execute(f"INSERT INTO vale_site_config ({', '.join(c)}) VALUES ({', '.join(['%s'] * len(c))})",
                        list(c.values()))


# ⚠️ Registrada DEPOIS de `_devolver`: o atexit roda ao contrário, e os vales do site saem antes do modelo.
atexit.register(_devolver_site)


def publico(metodo, caminho, corpo=None, bruto=None, tipo="application/json"):
    """O site não tem login. ⚠️ Zera o limite de tentativas antes, como `smoke_pedidos`."""
    with get_cursor() as cur:
        cur.execute("DELETE FROM reserva_tentativas")
    st, b, h = pedir(metodo, f"/publico/{UNIDADE}{caminho}", corpo, bruto=bruto, tipo=tipo)
    try:
        return st, json.loads(b or b"null"), h
    except ValueError:
        return st, b, h


def arquivo_multipart(conteudo: bytes, nome: str, tipo_do_arquivo: str):
    lim = uuid.uuid4().hex
    corpo = (f'--{lim}\r\nContent-Disposition: form-data; name="arquivo"; filename="{nome}"\r\n'
             f"Content-Type: {tipo_do_arquivo}\r\n\r\n").encode() + conteudo + f"\r\n--{lim}--\r\n".encode()
    return corpo, f"multipart/form-data; boundary={lim}"


exemplo_bcb = ("00020126580014br.gov.bcb.pix0136123e4567-e12b-12d1-a456-4266554400005204000053039865802BR"
               "5913Fulano de Tal6008BRASILIA62070503***6304")
checar("o CRC do Pix bate com o exemplo do Banco Central (1D3D)", pix._crc16(exemplo_bcb) == "1D3D")

chamar("PUT", "/vales/site", {"ligado": False}, token)
st, s, _h = publico("GET", "/vales")
checar("desligado, o site não vende", st == 200 and s == {"ligado": False, "modelos": []}, (st, s))
checar("e a casa não mostra o botão", publico("GET", "/casa")[1].get("vales_no_site") is False)
# 🔑 189: a chave Pix é do CADASTRO DA LOJA (vale para o vale-presente e para os pedidos pelo app).
chamar("PUT", f"/unidades/{UNIDADE}", {"pix_tipo_chave": None, "pix_chave": None}, token)
st, r = chamar("PUT", "/vales/site", {"ligado": True, "instrucoes": "x"}, token)
checar("sem a chave na loja, não liga (e diz onde cadastrar)", st == 422 and "Lojas" in str(r), (st, r))
st, r = chamar("PUT", f"/unidades/{UNIDADE}", {"pix_tipo_chave": "TELEFONE", "pix_chave": "(47) 99999-0000",
                                               "pix_recebedor": "Botané Deli e Café de Blumenau",
                                               "pix_cidade": "Blumenau"}, token)
checar("a loja aceita nome de até 25 letras (o limite do Pix)", st == 422 and "25" in str(r), (st, r))
st, r = chamar("PUT", f"/unidades/{UNIDADE}", {"pix_tipo_chave": "ALEATORIA", "pix_chave": "abc"}, token)
checar("chave aleatória fora do formato: 422", st == 422, (st, r))
st, r = chamar("PUT", f"/unidades/{UNIDADE}", {"pix_tipo_chave": "TELEFONE", "pix_chave": "(47) 99999-0000",
                                               "pix_recebedor": "Botané Café", "pix_cidade": "Blumenau"}, token)
checar("a chave entra no cadastro da loja", st == 200, (st, r))
st, r = chamar("PUT", "/vales/site", {"ligado": True, "instrucoes": "O vale chega no seu WhatsApp."}, token)
checar("liga, com a chave de telefone da loja no formato do Pix (+55…)",
       st == 200 and r["chave_pix"] == "+5547999990000" and r["ligado"], (st, r))
st, r = chamar("GET", "/vales/site", token=token)
checar("a Venda pelo site mostra a chave da loja e o id para ir até ela",
       st == 200 and r["chave_pix"] == "+5547999990000" and r["id_unidade"] == UNIDADE, (st, r))
checar("só quem tem vales.site configura (403)", chamar("GET", "/vales/site", token=cozinha)[0] == 403)

# O modelo de sempre da suíte (só 500) ainda não está marcado para o site.
st, s, _h = publico("GET", "/vales")
checar("sem modelo marcado, a vitrine vem vazia", st == 200 and all(m["id"] != modelo for m in s["modelos"]), s)
st, mod = chamar("GET", f"/vales/modelos/{modelo}", token=token)
corpo_modelo = {k: mod[k] for k in ("nome", "vigencia_de", "vigencia_ate", "ativo", "largura_mm", "campos",
                                    "valores", "validade_meses")}
st, mod = chamar("PUT", f"/vales/modelos/{modelo}", {**corpo_modelo, "no_site": True}, token)
checar("o modelo passa a ser vendido pelo site", st == 200 and mod["no_site"] is True, (st, mod))
st, s, _h = publico("GET", "/vales")
vitrine = next((m for m in s.get("modelos", []) if m["id"] == modelo), None)
checar("a vitrine mostra o modelo, o valor e a arte (sem dado interno)",
       vitrine and vitrine["valores"] == [500] and vitrine["imagem_url"]
       and set(vitrine) == {"id", "nome", "valores", "precos", "validade_meses", "imagem_url", "imagem_largura",
                            "imagem_altura"},
       s)
checar("e a casa mostra o botão", publico("GET", "/casa")[1].get("vales_no_site") is True)

compra = lambda **k: publico("POST", "/vales", {"telefone": FONE, "id_modelo": modelo, "valor": 500,  # noqa: E731
                                                 "presenteia": "Lia", "recebe": "Rui", "cartao": "ONLINE",
                                                 "chave": PREFIXO + uuid.uuid4().hex[:8], **k})
st, r, _h = compra()
checar("sem cadastro no site, 403 dizendo o que fazer", st == 403 and "cadastro" in str(r), (st, r))
st, r, _h = publico("POST", "/cliente", {"telefone": FONE, "nome": "Clara Site", "genero": "FEMININO",
                                         "cidade": "Blumenau", "nascimento": "1990-05-10", "aceite_termo": True})
checar("a cliente se cadastra no site", st == 200, (st, r))
st, r, _h = compra(valor=100)
checar("valor fora da lista: 409", st == 409, (st, r))
# 🔴 (09/12/2026) Pedido sem o cartão vem de página velha: recusado, mandando atualizar.
st, r, _h = compra(cartao=None)
checar("sem a escolha do cartão (página velha): 409 mandando atualizar",
       st == 409 and "Atualize a página" in str(r), (st, r))
chave_site = PREFIXO + uuid.uuid4().hex[:8]
st, c1, _h = compra(chave=chave_site)
checar("a compra nasce esperando o Pix, com o token e a referência",
       st == 201 and c1["situacao"] == "AGUARDANDO" and len(c1["token"]) >= 30
       and c1["referencia"].startswith("VALE") and not c1["comprovante_enviado"], (st, c1))
checar("⚠️ aguardando: sem código nem dado interno na resposta",
       c1.get("codigo") is None and "codigo_final" not in c1 and "id" not in c1 and "telefone" not in c1, c1)
pix_ok = (c1.get("pix") or {}).get("copia_e_cola", "")
checar("o Pix copia e cola leva a chave, o valor, a referência e um CRC válido",
       "+5547999990000" in pix_ok and "5406500.00" in pix_ok and c1["referencia"] in pix_ok
       and pix._crc16(pix_ok[:-4]) == pix_ok[-4:], pix_ok)
st, c1b, _h = compra(chave=chave_site)
checar("toque duplo devolve a MESMA compra", st == 201 and c1b["token"] == c1["token"], (st, c1b))
st, r, _h = compra(chave=chave_site, recebe="Outra")
checar("a mesma chave com outros dados: 409", st == 409, (st, r))
st, b, h = pedir("GET", f"/publico/{UNIDADE}/vales/compra/{c1['token']}/pix.png")
checar("o QR do Pix sai em PNG, sem cache", st == 200 and b[:4] == b"\x89PNG" and "no-store" in h.get("Cache-Control", ""),
       (st, b[:20]))
st, r, _h = publico("GET", "/vales/compra/naoexiste123")
checar("token desconhecido: 404", st == 404, (st, r))

# O limite de abertos por telefone: já há 1; mais 2 passam, o quarto não.
compra()
compra()
st, r, _h = compra()
checar(f"no máximo {3} vales esperando pagamento por telefone (409)", st == 409 and "3" in str(r), (st, r))

png = io.BytesIO()
Image.new("RGB", (300, 500), (255, 255, 255)).save(png, "PNG")
corpo_arq, tipo_arq = arquivo_multipart(png.getvalue(), "comprovante.png", "image/png")
st, r, _h = publico("POST", f"/vales/compra/{c1['token']}/comprovante", bruto=corpo_arq, tipo=tipo_arq)
checar("o cliente envia o comprovante", st == 200 and r["comprovante_enviado"] and r["comprovante_em"], (st, r))
corpo_txt, tipo_txt = arquivo_multipart(b"isto nao e imagem", "x.txt", "text/plain")
st, r, _h = publico("POST", f"/vales/compra/{c1['token']}/comprovante", bruto=corpo_txt, tipo=tipo_txt)
checar("arquivo que não é foto nem PDF: recusado", st in (400, 415, 422), (st, r))
with get_cursor() as cur:
    cur.execute("SELECT id, comprovante_url FROM vales WHERE token = %s", (c1["token"],))
    linha = cur.fetchone()
id_site, url_comp = linha["id"], linha["comprovante_url"]
checar("o comprovante fica com nome privado", url_comp and url_comp.split("/")[-1].startswith("vale-comprovante-"), url_comp)
st_pub, _b, _h = pedir("GET", url_comp)
checar("⚠️ a rota pública /arquivos NÃO entrega o comprovante (404)", st_pub == 404, st_pub)
st, b, h = pedir("GET", f"/vales/emissoes/{id_site}/comprovante", token=token)
checar("a loja abre o comprovante pela rota com login", st == 200 and b[:4] == b"\x89PNG", (st, b[:20]))
checar("sem login, não", pedir("GET", f"/vales/emissoes/{id_site}/comprovante")[0] == 401)
corpo_arq2, tipo_arq2 = arquivo_multipart(png.getvalue(), "outro.png", "image/png")
publico("POST", f"/vales/compra/{c1['token']}/comprovante", bruto=corpo_arq2, tipo=tipo_arq2)
with get_cursor() as cur:
    cur.execute("SELECT comprovante_url FROM vales WHERE id = %s", (id_site,))
    novo_url = cur.fetchone()["comprovante_url"]
    cur.execute("SELECT count(*) AS n FROM arquivos WHERE nome = %s", (url_comp.split("/")[-1],))
    sobrou = cur.fetchone()["n"]
checar("trocar o comprovante apaga o anterior", novo_url != url_comp and sobrou == 0, (novo_url, sobrou))

st, b, _h = pedir("GET", "/vales/emissoes?origem=SITE&limite=100", token=token)
lista_site = json.loads(b) if st == 200 else []
meu = next((x for x in lista_site if x["id"] == id_site), None)
checar("na Emissão: origem SITE, o comprador e o comprovante, sem token nem endereço",
       meu and meu["origem"] == "SITE" and meu["comprador"] == "Clara Site" and meu["tem_comprovante"]
       and "token" not in meu and "comprovante_url" not in meu and meu["criado_por"] == "pelo site", meu)
checar("o que tem comprovante vem primeiro", lista_site and lista_site[0]["id"] == id_site,
       [x["id"] for x in lista_site][:4])
st, b, _h = pedir("GET", "/vales/emissoes?busca=Clara%20Site&limite=100", token=token)
checar("a busca acha pelo nome de quem comprou", st == 200 and id_site in [x["id"] for x in json.loads(b)])
from services import alertas as _alertas  # noqa: E402
with get_cursor() as cur:
    lista_alertas = _alertas.levantar(cur, UNIDADE)
checar("o alerta avisa que há comprovante para conferir",
       any(a["chave"] == "vales.comprovante" for a in lista_alertas), [a["chave"] for a in lista_alertas])

# 🔑 (08/12/2026, pedido do dono) O lembrete do pagamento, à mão: o texto vem pronto, com o WhatsApp da loja.
st, cb = chamar("GET", f"/vales/emissoes/{id_site}/cobranca", token=token)
checar("cobrar o pagamento: o texto pede o comprovante, com o nome, o valor e o telefone do cliente",
       st == 200 and cb["telefone"] == FONE and "Clara" in cb["texto"] and "R$ 500,00" in cb["texto"]
       and "pendente de pagamento" in cb["texto"] and "comprovante" in cb["texto"]
       and (("pelo número" in cb["texto"]) == bool(cb["numero_da_loja"])), (st, cb))
st, r = chamar("POST", f"/vales/emissoes/{id_site}/cobranca", {}, token)
with get_cursor() as cur:
    cur.execute("""SELECT count(*) AS n FROM auditoria WHERE entidade = 'vale' AND id_entidade = %s::text
                    AND acao = 'cobrar_pagamento'""", (id_site,))
    n_cob = cur.fetchone()["n"]
checar("abrir a conversa fica na auditoria", st == 200 and n_cob == 1, (st, r, n_cob))
checar("sem login, não", chamar("GET", f"/vales/emissoes/{id_site}/cobranca")[0] == 401)

st, r = confirmar(id_site, forma_pagamento="PIX")
checar("a loja confirma: nasce o código", st == 200 and r["situacao"] == "ATIVO", (st, r))
checar("vale pago não se cobra (409)", chamar("GET", f"/vales/emissoes/{id_site}/cobranca", token=token)[0] == 409)
st, c1, _h = publico("GET", f"/vales/compra/{c1['token']}")
# 🔴 03/12/2026, decisão do dono: o vale PAGO mostra o código inteiro no site (Meus vales).
with get_cursor() as cur:
    cur.execute("SELECT codigo FROM vales WHERE id = %s", (id_site,))
    codigo_site = cur.fetchone()["codigo"]
checar("o cliente vê 'pago', a validade e o código inteiro (decisão do dono)",
       st == 200 and c1["situacao"] == "ATIVO" and c1["validade"] and c1["pix"] is None
       and codigo_site and c1.get("codigo") == codigo_site, (st, c1))
corpo_arq3, tipo_arq3 = arquivo_multipart(png.getvalue(), "tarde.png", "image/png")
st, r, _h = publico("POST", f"/vales/compra/{c1['token']}/comprovante", bruto=corpo_arq3, tipo=tipo_arq3)
checar("depois de confirmado, não se troca o comprovante (409)", st == 409, (st, r))
st, r = chamar("POST", f"/vales/emissoes/{id_site}/whatsapp", {}, token)
checar("a loja envia pelo WhatsApp, com o telefone do cadastro", st == 200 and r["telefone"] == FONE, (st, r))
st, c1, _h = publico("GET", f"/vales/compra/{c1['token']}")
checar("e o cliente vê que foi enviado", c1["enviado"] is True, c1)
st, r, _h = publico("POST", "/vales/meus", {"telefone": FONE})
checar("'Meus vales' lista as compras do telefone (as 3: a quarta foi recusada)",
       st == 200 and len(r["vales"]) == 3, (st, r))
st, r, _h = publico("POST", "/vales/meus", {"telefone": "4790000000"})
checar("telefone sem cadastro: lista vazia, não 404", st == 200 and r == {"vales": []}, (st, r))
st, r = chamar("PUT", "/vales/site", {"ligado": False}, token)
st, r, _h = compra()
checar("desligada a venda, o site recusa (404)", st == 404, (st, r))
with get_cursor() as cur:
    cur.execute("""SELECT acao FROM auditoria WHERE entidade IN ('vale', 'vale_site')
                     AND acao IN ('configurar', 'pedir_pelo_site', 'comprovante_pelo_site')""")
    acoes = {x["acao"] for x in cur.fetchall()}
checar("configurar, pedir e enviar comprovante ficam na auditoria",
       {"configurar", "pedir_pelo_site", "comprovante_pelo_site"} <= acoes, acoes)

# 173 (pedido do dono, 02/12/2026): o USO no caixa. O cliente apresenta o código; o caixa vê o saldo,
# recebe no PDV como VALE e dá baixa aqui, com o cupom. Parcial, em vários cupons; corrigir é estornar.
print("11. o uso no caixa: saldo pelo código, baixa com o cupom e estorno")


def _apagar_baixas():
    # ⚠️ Antes dos vales (o atexit roda ao contrário): a baixa segura o vale (RESTRICT).
    with get_cursor() as cur:
        cur.execute("""DELETE FROM vale_baixas WHERE id_vale IN (SELECT id FROM vales WHERE chave LIKE %s)""",
                    (PREFIXO + "%",))


atexit.register(_apagar_baixas)
chave_baixa = lambda: PREFIXO + uuid.uuid4().hex[:12]  # noqa: E731


def baixa(id_vale, valor, cupom="1001", chave=None, tk=None):
    return chamar("POST", f"/vales/uso/{id_vale}/baixas",
                  {"valor": valor, "cupom": cupom, "chave": chave or chave_baixa()}, tk or token)


st, u = emitir(modelo, valor=500)
confirmar(u["id"], forma_pagamento="DINHEIRO")
cod = codigo_no_banco(u["id"])
digitado = cod.lower().replace("-", " ")
st, f = chamar("POST", "/vales/uso/consultar", {"codigo": digitado}, token)
checar("consulta pelo código digitado de qualquer jeito (minúscula, com espaço)",
       st == 200 and f["id"] == u["id"] and f["saldo"] == 500 and f["pode_usar"] and f["historico"] == [], (st, f))
checar("⚠️ a consulta não devolve o código inteiro", cod not in json.dumps(f) and f["codigo_final"] == cod[-4:], f)
checar("código com tamanho errado: 422", chamar("POST", "/vales/uso/consultar", {"codigo": "ABC"}, token)[0] == 422)
checar("código que não existe: 404",
       chamar("POST", "/vales/uso/consultar", {"codigo": "2222-2222-2222"}, token)[0] == 404)
checar("sem a permissão: 403", chamar("POST", "/vales/uso/consultar", {"codigo": cod}, cozinha)[0] == 403)

# 🔑 214 (14/12/2026, dono): "no usar o vale, o número do cupom tornar opcional". Noutro vale, para não mexer
# no histórico conferido abaixo.
_st, u_sem = emitir(modelo, valor=500)
confirmar(u_sem["id"], forma_pagamento="DINHEIRO")
st, f_sem = chamar("POST", f"/vales/uso/{u_sem['id']}/baixas", {"valor": 30, "cupom": "  ", "chave": chave_baixa()},
                   token)
checar("baixa sem o número do cupom é aceita (cupom vazio vira nulo)",
       st == 201 and f_sem["saldo"] == 470 and [x["cupom"] for x in f_sem["historico"]] == [None], (st, f_sem))
k1 = chave_baixa()
st, f = baixa(u["id"], 200, cupom="1001", chave=k1)
checar("baixa parcial: saldo 300", st == 201 and f["saldo"] == 300 and len(f["historico"]) == 1, (st, f))
st, f = baixa(u["id"], 200, cupom="1001", chave=k1)
checar("toque duplo (a mesma chave) não baixa de novo", st == 201 and f["saldo"] == 300, (st, f))
st, r = baixa(u["id"], 150, cupom="1001", chave=k1)
checar("a mesma chave com outro valor: 409", st == 409, (st, r))
st, r = baixa(u["id"], 400)
checar("mais que o saldo: 409 dizendo o saldo", st == 409 and "300" in str(r), (st, r))
st, f = baixa(u["id"], 300, cupom="1002")
checar("o resto em outro cupom: saldo zero", st == 201 and f["saldo"] == 0, (st, f))
checar("sem saldo, não pode mais usar", not f["pode_usar"] and "todo usado" in f["bloqueio"], f)
checar("e outra baixa é recusada (409)", baixa(u["id"], 1)[0] == 409)
h = f["historico"]
checar("o histórico tem cada baixa com o cupom, a loja, quem e o saldo depois",
       [(x["cupom"], x["saldo_depois"]) for x in h] == [("1001", 300), ("1002", 0)]
       and all(x["loja"] and x["criado_por"] and x["tipo"] == "BAIXA" for x in h), h)
checar("cupom que não está no PDV: a conferência vem vazia", all("pdv_vale" in x and x["pdv_vale"] is None for x in h), h)

primeira = h[0]["id"]
checar("estornar sem a permissão: 403",
       chamar("POST", f"/vales/uso/baixas/{primeira}/estornar", {"motivo": "engano"}, cozinha)[0] == 403)
st, r = chamar("POST", f"/vales/uso/baixas/{primeira}/estornar", {"motivo": "x"}, token)
checar("estornar sem motivo: 422", st == 422, (st, r))
st, f = chamar("POST", f"/vales/uso/baixas/{primeira}/estornar", {"motivo": "cupom errado"}, token)
checar("o estorno devolve o saldo (200) e a baixa continua no histórico, marcada",
       st == 200 and f["saldo"] == 200 and len(f["historico"]) == 3 and f["historico"][0]["estornada"]
       and f["historico"][2]["tipo"] == "ESTORNO" and f["historico"][2]["motivo"] == "cupom errado", (st, f))
checar("estornar de novo: 409",
       chamar("POST", f"/vales/uso/baixas/{primeira}/estornar", {"motivo": "de novo"}, token)[0] == 409)
checar("estornar um estorno: 409",
       chamar("POST", f"/vales/uso/baixas/{f['historico'][2]['id']}/estornar", {"motivo": "volta"}, token)[0] == 409)
st, b, _h = pedir("GET", "/vales/emissoes?situacao=ATIVO&limite=100", token=token)
na_lista = next((x for x in json.loads(b) if x["id"] == u["id"]), None)
checar("a Emissão mostra o saldo", na_lista and na_lista["saldo"] == 200, na_lista)

# Duas baixas do saldo inteiro ao mesmo tempo: só uma passa.
with ThreadPoolExecutor(max_workers=2) as ex:
    juntos = list(ex.map(lambda c: baixa(u["id"], 200, cupom=c)[0], ["2001", "2002"]))
checar("duas baixas juntas do saldo inteiro: uma passa, a outra 409", sorted(juntos) == [201, 409], juntos)

st, w = emitir(modelo, valor=500)
st, f = chamar("GET", f"/vales/uso/{w['id']}", token=token)
checar("vale esperando pagamento não pode ser usado", st == 200 and not f["pode_usar"] and "pagamento" in f["bloqueio"], f)
checar("e a baixa é recusada (409)", baixa(w["id"], 10)[0] == 409)
confirmar(w["id"], forma_pagamento="PIX")
with get_cursor() as cur:
    cur.execute("UPDATE vales SET validade = current_date - 1 WHERE id = %s", (w["id"],))
st, r = baixa(w["id"], 10)
checar("vale vencido: a baixa é recusada dizendo a data", st == 409 and "venceu" in str(r), (st, r))
with get_cursor() as cur:
    cur.execute("""SELECT acao, count(*) AS n FROM auditoria WHERE entidade = 'vale' AND id_entidade::text = %s
                     AND acao IN ('baixar', 'estornar_baixa') GROUP BY acao""", (str(u["id"]),))
    contagem = {x["acao"]: x["n"] for x in cur.fetchall()}
checar("baixas e estorno ficam na auditoria (sem o toque duplo)",
       contagem == {"baixar": 3, "estornar_baixa": 1}, contagem)

# 173 (dono, 02/12/2026): "vencido não aceita mesmo. Mas, caso tenha permissão, pode haver ajuste na data".
print("12. o ajuste do vencimento (com permissão)")
from datetime import date as _date  # noqa: E402


def _apagar_ajustes():
    with get_cursor() as cur:
        cur.execute("""DELETE FROM vale_validades WHERE id_vale IN (SELECT id FROM vales WHERE chave LIKE %s)""",
                    (PREFIXO + "%",))


atexit.register(_apagar_ajustes)
ajustar = lambda id_vale, data, motivo="cliente viajou", tk=None: chamar(  # noqa: E731
    "POST", f"/vales/uso/{id_vale}/validade", {"validade": str(data), "motivo": motivo}, tk or token)
nova_data = HOJE + timedelta(days=30)
checar("sem a permissão: 403", ajustar(w["id"], nova_data, tk=cozinha)[0] == 403)
with get_cursor() as cur:
    cur.execute("""SELECT pp.chave FROM papeis p JOIN papel_permissoes pp ON pp.id_papel = p.id
                    WHERE p.sistema AND p.nome = 'Salão' AND pp.chave = 'vales.prorrogar'""")
    salao_prorroga = cur.fetchone()
checar("o Salão não nasce com a permissão (só Administrador e Gerente)", salao_prorroga is None)
checar("data no passado: 422", ajustar(w["id"], HOJE - timedelta(days=1))[0] == 422)
checar("mais de 5 anos à frente: 422", ajustar(w["id"], HOJE + timedelta(days=365 * 6))[0] == 422)
checar("sem motivo: 422", ajustar(w["id"], nova_data, motivo="")[0] == 422)
st, f = ajustar(w["id"], nova_data)
checar("o vencido é reativado: nova data e pode usar de novo",
       st == 200 and f["validade"] == str(nova_data) and f["pode_usar"] and not f["vencido"], (st, f))
checar("o ajuste fica no vale, com a data de antes, a nova, o motivo e quem",
       len(f["ajustes_validade"]) == 1 and f["ajustes_validade"][0]["validade_antes"] == str(HOJE - timedelta(days=1))
       and f["ajustes_validade"][0]["motivo"] == "cliente viajou" and f["ajustes_validade"][0]["criado_por"], f)
checar("agora a baixa passa", baixa(w["id"], 10)[0] == 201)
checar("a mesma data de novo: 409", ajustar(w["id"], nova_data)[0] == 409)
st, r = ajustar(w["id"], HOJE + timedelta(days=60), motivo="segunda prorrogação")
checar("prorroga de novo: dois ajustes no histórico", st == 200 and len(r["ajustes_validade"]) == 2, (st, r))
st, cx = emitir(modelo, valor=500)
checar("vale esperando pagamento não se ajusta (409)", ajustar(cx["id"], nova_data)[0] == 409)
st, b, _h = pedir("GET", f"/vales/emissoes/{w['id']}/vale.pdf", token=token)
import fitz  # noqa: E402,F811
texto_pdf = "".join(pg.get_text() for pg in fitz.open(stream=b, filetype="pdf"))
checar("o vale reimpresso já sai com a data nova",
       st == 200 and (HOJE + timedelta(days=60)).strftime("%d/%m/%Y") in texto_pdf, texto_pdf[:200])
with get_cursor() as cur:
    cur.execute("""SELECT count(*) AS n FROM auditoria WHERE entidade = 'vale' AND id_entidade::text = %s
                     AND acao = 'ajustar_validade'""", (str(w["id"]),))
    n_aj = cur.fetchone()["n"]
checar("cada ajuste fica na auditoria", n_aj == 2, n_aj)

# 173 (dono, 02/12/2026): "cria o relatório dos vales emitidos e usados".
print("13. o relatório dos vales emitidos e usados")
periodo = f"inicio={HOJE}&fim={HOJE}"
st, cat = chamar("GET", "/exportar/catalogo", token=token)
checar("o relatório está no catálogo, em Portal de Clientes",
       st == 200 and any(r["chave"] == "vales" and r.get("grupo", "Portal de Clientes") == "Portal de Clientes"
                         for r in cat), [r["chave"] for r in cat][:5])
st, cat_c = chamar("GET", "/exportar/catalogo", token=cozinha)
checar("sem a permissão, não aparece", all(r["chave"] != "vales" for r in cat_c))
checar("e não exporta (403)", pedir("GET", f"/exportar/vales/dados?{periodo}", token=cozinha)[0] == 403)
st, d = chamar("GET", f"/exportar/vales/dados?{periodo}", token=token)
cols = [c["chave"] for c in d.get("colunas", [])]
resumo = dict(d.get("resumo", []))
checar("os emitidos do período, com valor, pago, usado e saldo, sem o código inteiro",
       st == 200 and {"valor", "valor_pago", "usado", "saldo", "codigo"} <= set(cols) and d["total"] >= 2
       and cod not in json.dumps(d) and f"…{cod[-4:]}" in json.dumps(d, ensure_ascii=False), (st, cols, d.get("total")))
checar("o resumo traz vendido, recebido, usado e o saldo com os clientes",
       {"Vales emitidos", "Valor dos vales pagos", "Recebido (pago pelos clientes)",
        "Usado nesta loja no período (baixas − estornos)", "Saldo com os clientes, a vencer (hoje)",
        "Saldo vencido (hoje)"} <= set(resumo), resumo)
st, d2 = chamar("GET", f"/exportar/vales/dados?{periodo}&situacao_vale=AGUARDANDO", token=token)
checar("o filtro de situação chega ao relatório (só os aguardando)",
       st == 200 and d2["total"] >= 1 and d2["total"] < d["total"]
       and all("aguardando" in str(l) for l in d2["linhas"]), (st, d2.get("total"), d.get("total")))
# 🔑 (09/12/2026, pedido do dono) O cartão físico ou online: filtro na lista e coluna no relatório.
print("14. cartão físico ou online: filtro e relatório")
marca_cartao = f"Cartao {marca}"
vales_cartao = {}
for qual in ("FISICO", "ONLINE", None):
    st, r = chamar("POST", "/vales/emissoes",
                   {"id_modelo": modelo, "valor": 500, "presenteia": marca_cartao, "recebe": None,
                    "chave": PREFIXO + uuid.uuid4().hex[:8], **({"cartao": qual} if qual else {})}, token)
    vales_cartao[qual or "NENHUM"] = r.get("id") if st in (200, 201) else None
checar("emite com cartão físico, online e sem a escolha (a API aceita sem)",
       all(vales_cartao.values()), vales_cartao)
for qual, id_esperado in vales_cartao.items():
    st, b, _h = pedir("GET", f"/vales/emissoes?busca={marca_cartao.replace(' ', '%20')}&cartao={qual}&limite=100",
                      token=token)
    ids = [x["id"] for x in json.loads(b)] if st == 200 else []
    checar(f"o filtro cartao={qual} traz só o vale dele", ids == [id_esperado], (st, ids, id_esperado))
checar("cartão fora da lista é recusado (422)",
       pedir("GET", "/vales/emissoes?cartao=CORREIO", token=token)[0] == 422)
st, d3 = chamar("GET", f"/exportar/vales/dados?{periodo}", token=token)
cols3 = [c["chave"] for c in d3.get("colunas", [])]
linhas_cartao = ({l[cols3.index("cartao")] for l in d3.get("linhas", []) if l[cols3.index("presenteia")] == marca_cartao}
                 if st == 200 and "cartao" in cols3 else None)
checar("o relatório tem a coluna Cartão, com físico, online e vazio",
       linhas_cartao == {"físico", "online", ""}, (st, cols3, linhas_cartao))
st, b, h = pedir("GET", f"/exportar/vales.pdf?{periodo}", token=token)
texto_rel = "".join(pg.get_text() for pg in fitz.open(stream=b, filetype="pdf")) if st == 200 else ""
checar("o PDF sai com os dois quadros (emitidos e usados)",
       st == 200 and "Vales emitidos e usados" in texto_rel and "Usados no período" in texto_rel
       and "cupom errado" in texto_rel, (st, texto_rel[:300]))
st, b, h = pedir("GET", f"/exportar/vales.csv?{periodo}", token=token)
csv_rel = b.decode("utf-8-sig", errors="replace") if st == 200 else ""
checar("a planilha também, com as baixas e o cupom", st == 200 and "1002" in csv_rel and "estorno" in csv_rel,
       (st, csv_rel[:300]))

print(f"\n{ok} passaram, {len(falhas)} falharam")
for x in falhas:
    print("  -", x)
sys.exit(1 if falhas else 0)
