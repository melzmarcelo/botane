"""Ver outra loja ou a rede sem trocar o seletor (09/12/2026, pedido do dono).

    python tests/smoke_lojas_da_consulta.py      (API na 9200 de pé)

🔑 `seguranca.lojas_da_consulta` (o `?lojas=`) e a primeira tela que o usa: Portal de Clientes ▸ App ▸ Métricas.
Cria uma filial de teste (desativada no fim, como as outras suítes) e grava visitas ao app numa data ANTIGA
(janeiro de 2020) — assim a janela só tem as visitas desta suíte, qualquer que seja a base.
"""
import atexit
import json
import os
import sys
import urllib.error
import urllib.request
import uuid

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from database import get_cursor  # noqa: E402
from fastapi import HTTPException  # noqa: E402
from seguranca import Contexto, lojas_da_consulta  # noqa: E402

API = os.environ.get("BOTANE_API", "http://127.0.0.1:9200")
MATRIZ = 1
PREFIXO = "Filial lojas da consulta"
JANELA = "inicio=2020-01-01&fim=2020-01-31"
ok = 0
falhas: list[str] = []
SESSOES: list[str] = []


def checar(nome, cond, detalhe=""):
    global ok
    if cond:
        ok += 1
        print(f"  ok   {nome}")
    else:
        falhas.append(nome)
        print(f"  FALHA {nome} {detalhe}")


def chamar(metodo, caminho, corpo=None, token=None, unidade=MATRIZ):
    req = urllib.request.Request(API + caminho, method=metodo,
                                 data=json.dumps(corpo).encode() if corpo is not None else None,
                                 headers={"Content-Type": "application/json", "X-Unidade": str(unidade),
                                          **({"Authorization": f"Bearer {token}"} if token else {})})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            corpo_r = r.read()
            return r.status, (json.loads(corpo_r) if corpo_r[:1] in (b"{", b"[") else corpo_r)
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"null")


st, login = chamar("POST", "/auth/login", {"email": "admin@botane.com.br", "senha": "botane123"})
token = login["access_token"]


def _desativar_filiais_de_teste():
    try:
        _st, lista = chamar("GET", "/unidades?incluir_inativas=true", token=token)
        for u in (lista or []):
            if u.get("ativo") and str(u.get("nome", "")).startswith(PREFIXO):
                chamar("PUT", f"/unidades/{u['id']}", {"ativo": False}, token=token)
    except Exception:
        pass
    if SESSOES:
        with get_cursor() as cur:
            cur.execute("DELETE FROM app_eventos WHERE sessao = ANY(%s::uuid[])", (SESSOES,))


atexit.register(_desativar_filiais_de_teste)


def visita(cur, loja, visitante, origem="qr-mesa", reserva=False, dia="2020-01-10"):
    sessao = str(uuid.uuid4())
    SESSOES.append(sessao)
    cur.execute("""INSERT INTO app_eventos (id_unidade, visitante, sessao, tipo, origem, novo, dispositivo, quando)
                   VALUES (%s, %s, %s, 'visita', %s, true, 'CELULAR', %s::date + time '12:00')""",
                (loja, visitante, sessao, origem, dia))
    cur.execute("""INSERT INTO app_eventos (id_unidade, visitante, sessao, tipo, alvo, quando)
                   VALUES (%s, %s, %s, 'tela', 'inicio', %s::date + time '12:01')""", (loja, visitante, sessao, dia))
    if reserva:
        cur.execute("""INSERT INTO app_eventos (id_unidade, visitante, sessao, tipo, quando)
                       VALUES (%s, %s, %s, 'reserva_feita', %s::date + time '12:05')""", (loja, visitante, sessao, dia))


print("1. a regra, sem HTTP")
with get_cursor() as cur:
    so_matriz = Contexto(1, "x@x", "x", set(), {MATRIZ}, False)
    checar("vazio = a loja atual", lojas_da_consulta(cur, so_matriz, None) == [MATRIZ])
    try:
        lojas_da_consulta(cur, so_matriz, "999999")
        checar("loja que a pessoa não enxerga: 403", False)
    except HTTPException as e:
        checar("loja que a pessoa não enxerga: 403", e.status_code == 403)
    checar("'todas' só traz as lojas que a pessoa enxerga", lojas_da_consulta(cur, so_matriz, "todas") == [MATRIZ])
    try:
        lojas_da_consulta(cur, so_matriz, "1,abc")
        checar("lista inválida: 422", False)
    except HTTPException as e:
        checar("lista inválida: 422", e.status_code == 422)

try:
    print("\n2. uma filial e visitas nas duas lojas")
    marca = uuid.uuid4().hex[:6]
    st, filial = chamar("POST", "/unidades", {"nome": f"{PREFIXO} {marca}", "apelido": f"LC{marca}"}, token=token)
    FILIAL = (filial or {}).get("id")
    checar("a filial é criada", st == 201 and bool(FILIAL), (st, filial))
    # O módulo de reservas ligado na filial (o app só existe com ele) — a matriz local já tem.
    with get_cursor() as cur:
        cur.execute("UPDATE parametros SET reservas_ligado = true WHERE id_unidade = %s", (FILIAL,))
        ana, bia, caio = (str(uuid.uuid4()) for _ in range(3))
        visita(cur, MATRIZ, ana, reserva=True)
        visita(cur, MATRIZ, bia, origem="instagram")
        visita(cur, MATRIZ, ana, dia="2020-01-11")
        visita(cur, FILIAL, caio, reserva=True)
        visita(cur, FILIAL, ana)  # a mesma pessoa nas duas lojas: na rede, conta uma vez

    print("\n3. as métricas")
    st, m = chamar("GET", f"/reservas/app/metricas?{JANELA}", token=token)
    checar("sem escolha: a loja do seletor (3 visitas, 2 pessoas, sem comparação)",
           st == 200 and m["resumo"]["visitas"] == 3 and m["resumo"]["visitantes"] == 2 and m["lojas"] == [MATRIZ]
           and m["por_loja"] == [], (st, m.get("resumo"), m.get("lojas")))
    st, m = chamar("GET", f"/reservas/app/metricas?{JANELA}&lojas={FILIAL}", token=token)
    checar("outra loja, sem trocar o seletor: as 2 visitas da filial",
           st == 200 and m["resumo"]["visitas"] == 2 and m["lojas"] == [FILIAL], (st, m.get("resumo")))
    checar("os links de divulgação continuam os da loja do seletor",
           all(f"loja={MATRIZ}&" in l["link"] for l in m["links"]), m.get("links", [])[:1])
    st, m = chamar("GET", f"/reservas/app/metricas?{JANELA}&lojas=todas", token=token)
    pl = {x["id_unidade"]: x for x in (m or {}).get("por_loja", [])}
    checar("a rede: 5 visitas, e a pessoa das duas lojas conta uma vez só (3 pessoas)",
           st == 200 and m["resumo"]["visitas"] == 5 and m["resumo"]["visitantes"] == 3, (st, m.get("resumo")))
    checar("e o quadro por loja compara as duas",
           pl.get(MATRIZ, {}).get("visitas") == 3 and pl.get(FILIAL, {}).get("visitas") == 2
           and pl[FILIAL]["reservas"] == 1 and pl[MATRIZ]["pct_das_visitas"] == 60.0, pl)
    st, _ = chamar("GET", f"/reservas/app/metricas?{JANELA}&lojas=xyz", token=token)
    checar("escolha inválida: 422", st == 422, st)

    print("\n4. o relatório leva a mesma escolha")
    st, d = chamar("GET", f"/exportar/app-metricas/dados?{JANELA}&lojas=todas", token=token)
    resumo = dict((d or {}).get("resumo", []))
    lojas_rel = [l for l in (d or {}).get("linhas", []) if l and l[0] == "Loja"]
    checar("na rede: o resumo diz as lojas e as visitas somadas, com uma linha por loja",
           st == 200 and "Lojas" in resumo and str(resumo.get("Visitas")) == "5" and len(lojas_rel) == 2,
           (st, resumo, lojas_rel))
    st, d = chamar("GET", f"/exportar/app-metricas/dados?{JANELA}", token=token)
    resumo = dict((d or {}).get("resumo", []))
    checar("sem escolha: a loja do seletor", st == 200 and str(resumo.get("Visitas")) == "3"
           and "Loja" in resumo, (st, resumo))
finally:
    _desativar_filiais_de_teste()

print(f"\n{ok} passaram, {len(falhas)} falharam")
for f in falhas:
    print(f"  - {f}")
sys.exit(1 if falhas else 0)
