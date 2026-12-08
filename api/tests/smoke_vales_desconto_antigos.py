"""Vales: o desconto no modelo e os vales antigos (migração 177).

O que este arquivo cobra:

1. desconto em % e em reais no modelo: o preço de cada valor; desconto que daria vale de graça é recusado
2. o pedido guarda o preço; a confirmação sem valor pago usa o preço; mudar o desconto não muda o pedido
3. o Pix do site cobra o preço com desconto
4. vale antigo: nasce pago, com o código de lá (qualquer formato), a data da venda e o já usado
5. o caixa acha o antigo digitando de qualquer jeito; código repetido é recusado; toque duplo devolve o mesmo
6. o relatório conta o antigo no dia da venda, e o "antes do sistema" não entra como uso do período
7. só quem tem vales.antigos cadastra

    python tests/smoke_vales_desconto_antigos.py      (API de pé na 9200)
"""

import atexit
import io
import json
import os
import sys
import urllib.error
import urllib.request
import uuid
from datetime import date, timedelta
from decimal import Decimal

sys.path.insert(0, ".")
sys.path.insert(0, "tests")

from PIL import Image  # noqa: E402

from comum import garantir_cozinha  # noqa: E402
from database import get_cursor  # noqa: E402
from services import vales_emissao, vales_site  # noqa: E402

BASE = os.environ.get("BOTANE_API", "http://127.0.0.1:9200")
UNIDADE = 1
ok = 0
falhas: list[str] = []


def pedir(metodo, caminho, corpo=None, token=None, bruto=None, tipo="application/json"):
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


st, r = chamar("POST", "/auth/login", {"email": "admin@botane.com.br", "senha": "botane123"})
if st != 200:
    print("API não respondeu ao login:", st, r)
    sys.exit(1)
token = r["access_token"]
marca = uuid.uuid4().hex[:10]
PREFIXO = f"smoke-desc-{marca}-"
modelos: list[int] = []
_st, parametros = chamar("GET", f"/unidades/{UNIDADE}/parametros", token=token)
estava_ligado = bool((parametros or {}).get("reservas_ligado"))


def _devolver():
    try:
        with get_cursor() as cur:
            cur.execute("DELETE FROM vale_baixas WHERE id_vale IN (SELECT id FROM vales WHERE chave LIKE %s)",
                        (PREFIXO + "%",))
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
CAMPOS = [{"campo": "VALOR", "x": 25, "y": 10, "largura": 50, "tamanho": 8},
          {"campo": "CODIGO", "x": 25, "y": 60, "largura": 50, "tamanho": 6}]


def corpo_modelo(nome, **k):
    return {"nome": f"{nome} {marca}", "vigencia_de": str(HOJE - timedelta(days=1)), "vigencia_ate": None,
            "campos": CAMPOS, "valores": [50, 100], "validade_meses": 6, **k}


def criar_modelo(nome, **k):
    s, m = chamar("POST", "/vales/modelos", corpo_modelo(nome, **k), token)
    if s != 201:
        return s, m
    modelos.append(m["id"])
    png = io.BytesIO()
    Image.new("RGB", (600, 400), (246, 235, 223)).save(png, "PNG")
    lim = uuid.uuid4().hex
    corpo = (f'--{lim}\r\nContent-Disposition: form-data; name="arquivo"; filename="a.png"\r\n'
             f"Content-Type: image/png\r\n\r\n").encode() + png.getvalue() + f"\r\n--{lim}--\r\n".encode()
    pedir("POST", f"/vales/modelos/{m['id']}/imagem", token=token, bruto=corpo,
          tipo=f"multipart/form-data; boundary={lim}")
    return chamar("GET", f"/vales/modelos/{m['id']}", token=token)


print("1. o desconto no modelo")
st, pct = criar_modelo("Desconto pct", desconto_tipo="PERCENTUAL", desconto=10)
checar("10%: 50 paga 45, 100 paga 90", st == 200 and pct["precos"] == [45, 90] and pct["desconto"] == 10, (st, pct))
st, rs = criar_modelo("Desconto reais", desconto_tipo="VALOR", desconto=10)
checar("R$ 10: 50 paga 40, 100 paga 90", st == 200 and rs["precos"] == [40, 90], (st, rs))
st, sem = criar_modelo("Sem desconto")
checar("sem desconto, o preço é o valor", st == 200 and sem["precos"] == [50, 100] and sem["desconto_tipo"] is None,
       (st, sem))
st, r = chamar("POST", "/vales/modelos", corpo_modelo("De graca", desconto_tipo="VALOR", desconto=50), token)
checar("desconto em reais igual ao menor valor (vale de graça): 422", st == 422, (st, r))
st, r = chamar("POST", "/vales/modelos", corpo_modelo("Pct cheio", desconto_tipo="PERCENTUAL", desconto=100), token)
checar("100% de desconto: 422", st == 422, (st, r))
st, r = chamar("POST", "/vales/modelos", corpo_modelo("Pct quebrado", desconto_tipo="PERCENTUAL", desconto=33.33),
               token)
if st == 201:
    modelos.append(r["id"])
checar("33,33%: o preço arredonda no centavo (50 paga 33,34; 100 paga 66,67)",
       st == 201 and r["precos"] == [33.34, 66.67], (st, r))
st, lista = chamar("GET", "/vales/emissoes/modelos", token=token)
no_balcao = next((m for m in lista if m["id"] == pct["id"]), {})
checar("a emissão recebe os preços do modelo", no_balcao.get("precos") == [45, 90], no_balcao)

print("\n2. o pedido guarda o preço; a confirmação usa ele")
st, v = chamar("POST", "/vales/emissoes", {"id_modelo": pct["id"], "valor": 100, "chave": PREFIXO + "a1"}, token)
checar("o pedido de R$ 100 nasce com o preço R$ 90", st == 201 and v["preco"] == 90 and v["valor"] == 100, (st, v))
corpo_sem = {k: pct[k] for k in ("nome", "vigencia_de", "vigencia_ate", "ativo", "largura_mm", "campos",
                                 "valores", "validade_meses", "no_site")}
chamar("PUT", f"/vales/modelos/{pct['id']}", {**corpo_sem, "desconto_tipo": "PERCENTUAL", "desconto": 20}, token)
st, c = chamar("POST", f"/vales/emissoes/{v['id']}/confirmar", {"forma_pagamento": "PIX"}, token)
checar("mudar o desconto depois não muda o pedido: confirma pagando 90",
       st == 200 and c["valor_pago"] == 90 and c["preco"] == 90 and c["saldo"] == 100, (st, c))
st, v2 = chamar("POST", "/vales/emissoes", {"id_modelo": sem["id"], "valor": 50, "chave": PREFIXO + "a2"}, token)
st, c2 = chamar("POST", f"/vales/emissoes/{v2['id']}/confirmar", {"forma_pagamento": "DINHEIRO"}, token)
checar("sem desconto, confirma pagando o valor", st == 200 and c2["valor_pago"] == 50 and c2["preco"] == 50, (st, c2))
st, v3 = chamar("POST", "/vales/emissoes", {"id_modelo": rs["id"], "valor": 50, "chave": PREFIXO + "a3"}, token)
st, c3 = chamar("POST", f"/vales/emissoes/{v3['id']}/confirmar", {"forma_pagamento": "PIX", "valor_pago": 35}, token)
checar("o valor pago digitado continua mandando (35)", st == 200 and c3["valor_pago"] == 35, (st, c3))

print("\n3. o Pix do site cobra o preço")
st, v4 = chamar("POST", "/vales/emissoes", {"id_modelo": rs["id"], "valor": 100, "chave": PREFIXO + "a4"}, token)
with get_cursor() as cur:
    linha = vales_emissao.obter(cur, UNIDADE, v4["id"])
checar("o que o Pix cobra é o preço (90), não o valor (100)", vales_site.cobrar(linha) == Decimal("90.00"),
       vales_site.cobrar(linha))

print("\n4. o vale antigo")
codigo_antigo = f"bot-{marca[:6]}"


def antigo(**k):
    corpo = {"id_modelo": sem["id"], "codigo": codigo_antigo, "valor": 150, "valor_pago": 150, "usado": 40,
             "vendido_em": str(HOJE - timedelta(days=60)), "validade": str(HOJE + timedelta(days=120)),
             "presenteia": "Cliente antigo", "observacao": "da planilha", "chave": PREFIXO + "ant1"}
    return chamar("POST", "/vales/emissoes/antigos", {**corpo, **k}, token)


st, a = antigo()
checar("nasce pago, origem ANTIGO, forma 'antes do sistema', com a data da venda",
       st == 201 and a["situacao"] == "ATIVO" and a["origem"] == "ANTIGO" and a["forma_pagamento"] == "ANTERIOR"
       and a["vendido_em"] == str(HOJE - timedelta(days=60)), (st, a))
checar("o já usado vira baixa: saldo 110 de 150", a.get("saldo") == 110 and a["valor"] == 150, a)
checar("⚠️ a resposta não traz o código inteiro", "codigo" not in a and a["codigo_final"] == marca[:6][-4:].upper(), a)
with get_cursor() as cur:
    cur.execute("SELECT codigo FROM vales WHERE id = %s", (a["id"],))
    guardado = cur.fetchone()["codigo"]
checar("guardado só com letras e números, em maiúscula", guardado == f"BOT{marca[:6]}".upper(), guardado)
st, a2 = antigo()
checar("toque duplo devolve o mesmo vale", st == 201 and a2["id"] == a["id"], (st, a2))
st, r = antigo(chave=PREFIXO + "ant2", codigo=f"BOT {marca[:6]}")
checar("o mesmo código (escrito de outro jeito) em outro cadastro: 409", st == 409 and "código" in str(r), (st, r))
st, r = antigo(chave=PREFIXO + "ant3", codigo="ab")
checar("código curto demais: 422", st == 422, (st, r))
st, r = antigo(chave=PREFIXO + "ant4", codigo=f"X{marca}", usado=200)
checar("usado maior que o valor: 422", st == 422, (st, r))
st, r = antigo(chave=PREFIXO + "ant5", codigo=f"Y{marca}", vendido_em=str(HOJE + timedelta(days=2)),
               validade=str(HOJE + timedelta(days=90)))
checar("venda no futuro: 422", st == 422, (st, r))
st, venc = antigo(chave=PREFIXO + "ant6", codigo=f"V{marca}", usado=None,
                  validade=str(HOJE - timedelta(days=1)))
checar("vencimento passado é aceito (é o do papel) e o vale fica vencido",
       st == 201 and venc["vencido"] is True, (st, venc))

print("\n5. no caixa")
st, f = chamar("POST", "/vales/uso/consultar", {"codigo": f"Bot.{marca[:6]}".lower()}, token)
checar("o caixa acha o antigo digitando com ponto e minúscula: saldo 110, pode usar",
       st == 200 and f["id"] == a["id"] and f["saldo"] == 110 and f["pode_usar"], (st, f))
antes = next((h for h in f.get("historico", []) if h["cupom"] == vales_emissao.CUPOM_ANTES), None)
checar("o histórico mostra o 'antes do sistema' de 40", antes and antes["valor"] == 40, f.get("historico"))
st, f2 = chamar("POST", "/vales/uso/consultar", {"codigo": f"V{marca}"}, token)
checar("o vencido aparece como vencido e não pode usar", st == 200 and not f2["pode_usar"], (st, f2))
st, lista = chamar("GET", "/vales/emissoes?origem=ANTIGO&limite=100", token=token)
checar("a lista filtra pelos antigos", st == 200 and any(x["id"] == a["id"] for x in lista)
       and all(x["origem"] == "ANTIGO" for x in lista), (st, lista[:2] if isinstance(lista, list) else lista))

print("\n6. o relatório")
ini, fim = HOJE - timedelta(days=61), HOJE - timedelta(days=59)
st, d = chamar("GET", f"/exportar/vales/dados?inicio={ini}&fim={fim}", token=token)
texto = json.dumps(d, ensure_ascii=False, default=str)
checar("o antigo entra nos emitidos do DIA DA VENDA, como 'antes do sistema'",
       st == 200 and "antes do sistema" in texto and marca[:6][-4:].upper() in texto, (st, texto[:300]))
# 🔑 (08/12/2026, pedido do dono) E também no período em que foi CADASTRADO (hoje), fora do recebido.
st, d_hoje = chamar("GET", f"/exportar/vales/dados?inicio={HOJE}&fim={HOJE}", token=token)
texto_d = json.dumps(d_hoje, ensure_ascii=False, default=str)
checar("o antigo aparece no período em que foi cadastrado, como 'antes do sistema'",
       st == 200 and "antes do sistema" in texto_d and marca[:6][-4:].upper() in texto_d, (st, texto_d[:300]))
checar("e o resumo o separa ('cadastrados à mão'), fora do recebido",
       "Cadastrados à mão no período" in texto_d, texto_d[-600:])
st, b, _h = pedir("GET", f"/exportar/vales.csv?inicio={HOJE}&fim={HOJE}", token=token)
texto_hoje = b.decode("utf-8-sig", errors="replace")
checar("e a baixa 'antes do sistema' não entra como uso de hoje",
       st == 200 and vales_emissao.CUPOM_ANTES not in texto_hoje, texto_hoje[:300])

print("\n7. permissão")
cozinha = garantir_cozinha(chamar, token)
st, r = chamar("POST", "/vales/emissoes/antigos", {"id_modelo": sem["id"], "codigo": f"Z{marca}", "valor": 10,
                                                   "vendido_em": str(HOJE), "validade": str(HOJE),
                                                   "chave": PREFIXO + "ant9"}, cozinha)
checar("sem vales.antigos: 403", st == 403, (st, r))

print(f"\n{ok} passaram, {len(falhas)} falharam")
for x in falhas:
    print("  -", x)
sys.exit(1 if falhas else 0)
