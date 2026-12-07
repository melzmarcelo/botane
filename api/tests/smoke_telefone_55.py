"""O telefone do cliente SEM o 55 (pedido do dono, 07/12/2026).

*"nestes casos podemos tirar o 55, e colocar um aviso que os novos cadastros devem ser cadastrados com DDD + número,
mas caso tenha informado um com 13 números, gravar sem o 55"*.

O que este arquivo cobra:
1. `sem_o_55`: tira o 55 de 12/13 dígitos e NÃO mexe no DDD 55 (RS) de 10/11
2. o cadastro pelo site com "+55 (47) …" grava sem o 55, e o mesmo número sem o 55 é o MESMO cliente
3. a migração 196: o duplicado (com e sem o 55) vira UM cadastro, com as reservas e o histórico do app juntos e os
   campos vazios completados; o avulso só perde o 55; rodar de novo não muda nada

    python tests/smoke_telefone_55.py      (API de pé na 9200)
"""

import atexit
import json
import sys
import urllib.error
import urllib.request
import uuid
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, ".")

from database import get_cursor  # noqa: E402
from services import reserva_clientes as clientes  # noqa: E402

BASE = "http://127.0.0.1:9200"
ok = 0
falhas: list[str] = []
MARCA = str(uuid.uuid4().int)[-8:]
CRIADOS: list[int] = []


def chamar(metodo, caminho, corpo=None):
    req = urllib.request.Request(BASE + caminho, method=metodo)
    req.add_header("Content-Type", "application/json")
    dados = json.dumps(corpo, default=str).encode() if corpo is not None else None
    try:
        with urllib.request.urlopen(req, dados, timeout=60) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"null")
        except json.JSONDecodeError:
            return e.code, None


def checar(nome, cond, detalhe=""):
    global ok
    if cond:
        ok += 1
        print(f"  ok   {nome}")
    else:
        falhas.append(nome)
        print(f"  FALHA {nome} {detalhe}")


def limpar():
    with get_cursor() as cur:
        cur.execute("DELETE FROM reservas WHERE observacao_cliente = %s", (f"teste-55-{MARCA}",))
        cur.execute("DELETE FROM reserva_clientes WHERE nome LIKE %s OR id = ANY(%s)", (f"%{MARCA}%", CRIADOS))


atexit.register(limpar)

print("1. sem_o_55")
checar("+55 (47) 99910-5033 → 47999105033", clientes.sem_o_55("+55 (47) 99910-5033") == "47999105033")
checar("12 dígitos (fixo com 55) → 10", clientes.sem_o_55("554733334444") == "4733334444")
checar("DDD 55 de 11 dígitos fica como está", clientes.sem_o_55("55999998888") == "55999998888")
checar("sem 55 fica como está", clientes.sem_o_55("(47) 99910-5033") == "47999105033")
try:
    clientes.telefone_valido("+1 555 0100")
    recusou = False
except Exception:  # noqa: BLE001
    recusou = True
checar("número estrangeiro/curto é recusado", recusou)

print("\n2. o cadastro pelo site com +55")
fone = f"479{MARCA}"
st, r = chamar("POST", "/publico/1/cliente", {
    "telefone": f"+55 {fone[:2]} {fone[2:]}", "nome": f"Cinquenta {MARCA}", "genero": "FEMININO",
    "cidade": "Blumenau", "nascimento": "1990-05-10", "aceite_termo": True})
checar("o cadastro entra", st == 200, (st, r))
with get_cursor() as cur:
    cur.execute("SELECT telefone FROM reserva_clientes WHERE nome = %s", (f"Cinquenta {MARCA}",))
    linha = cur.fetchone()
checar("gravado SEM o 55", linha and linha["telefone"] == fone, linha)
st, r = chamar("POST", "/publico/1/cliente/telefone", {"telefone": fone})
checar("o mesmo número sem o 55 é o mesmo cadastro", st == 200 and r.get("cadastrado") is True, (st, r))

print("\n3. a migração 196")
sem55 = f"478{MARCA}"
com55 = "55" + sem55
avulso = "55" + f"476{MARCA}"
dia = date.today() + timedelta(days=30)
with get_cursor() as cur:
    cur.execute("""INSERT INTO reserva_clientes (id_unidade, nome, telefone) VALUES (1, %s, %s) RETURNING id""",
                (f"Velho {MARCA}", sem55))
    id_velho = cur.fetchone()["id"]
    cur.execute("""INSERT INTO reserva_clientes (id_unidade, nome, telefone, cidade, termo_versao, termo_aceito_em)
                   VALUES (1, %s, %s, 'Gaspar', '2026-12-07', now()) RETURNING id""", (f"Novo {MARCA}", com55))
    id_novo = cur.fetchone()["id"]
    cur.execute("""INSERT INTO reserva_clientes (id_unidade, nome, telefone) VALUES (1, %s, %s) RETURNING id""",
                (f"Avulso {MARCA}", avulso))
    id_avulso = cur.fetchone()["id"]
    CRIADOS.extend([id_velho, id_novo, id_avulso])
    cur.execute("""INSERT INTO reservas (id_unidade, data, hora, pessoas, nome, telefone, status, origem,
                                         id_cliente, observacao_cliente)
                   VALUES (1, %s, '12:00', 2, %s, %s, 'CANCELADA', 'SITE', %s, %s)""",
                (dia, f"Novo {MARCA}", com55, id_novo, f"teste-55-{MARCA}"))
    vis = str(uuid.uuid4())
    cur.execute("INSERT INTO app_visitantes (visitante, id_cliente) VALUES (%s, %s)", (vis, id_novo))

sql = Path("db_scripts/196_telefone_sem_o_55.sql").read_text(encoding="utf-8")
with get_cursor() as cur:
    cur.execute(sql)
with get_cursor() as cur:
    cur.execute("SELECT id, telefone, cidade, termo_versao FROM reserva_clientes WHERE id = ANY(%s) ORDER BY id",
                ([id_velho, id_novo, id_avulso],))
    linhas = {r["id"]: dict(r) for r in cur.fetchall()}
    checar("o duplicado com o 55 sumiu", id_novo not in linhas, linhas.keys())
    checar("o que ficou é o antigo, com o telefone sem o 55", linhas.get(id_velho, {}).get("telefone") == sem55)
    checar("e ganhou a cidade e o termo do novo", linhas.get(id_velho, {}).get("cidade") == "Gaspar"
           and linhas.get(id_velho, {}).get("termo_versao") == "2026-12-07", linhas.get(id_velho))
    cur.execute("SELECT id_cliente FROM reservas WHERE observacao_cliente = %s", (f"teste-55-{MARCA}",))
    checar("a reserva do novo passou para o antigo", cur.fetchone()["id_cliente"] == id_velho)
    cur.execute("SELECT id_cliente FROM app_visitantes WHERE visitante = %s", (vis,))
    checar("o histórico do app também", [r["id_cliente"] for r in cur.fetchall()] == [id_velho])
    checar("o avulso só perdeu o 55", linhas.get(id_avulso, {}).get("telefone") == avulso[2:])
with get_cursor() as cur:
    cur.execute(sql)
    cur.execute("SELECT count(*) AS n FROM reserva_clientes WHERE id = ANY(%s)", ([id_velho, id_avulso],))
    checar("rodar de novo não muda nada", cur.fetchone()["n"] == 2)

print(f"\n{ok} passaram, {len(falhas)} falharam")
for f in falhas:
    print(f"  - {f}")
sys.exit(1 if falhas else 0)
