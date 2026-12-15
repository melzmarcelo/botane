""""Meus dados" do app de reservas (15/12/2026, pedido do dono).

    python tests/smoke_perfil_site.py

Sem a 9200 (TestClient). Cria UM cliente de teste por SQL, com telefone inventado, e apaga só ele no fim.
- O perfil não revela o nome inteiro nem a data — só o primeiro nome e se existem.
- Completar o nome mantendo o primeiro nome passa; trocar o primeiro nome é recusado (409).
- A data de nascimento entra e pode ser trocada; data no futuro é recusada (422).
- Telefone sem cadastro: 404. Cada troca deixa rastro na auditoria.
"""

import random
import sys

sys.path.insert(0, ".")

from fastapi.testclient import TestClient  # noqa: E402
from psycopg2.extras import RealDictCursor  # noqa: E402

from database import get_conn, init_pool  # noqa: E402
from main import app  # noqa: E402

init_pool()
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


fone = f"4790{random.randint(1000000, 9999999)}"
with get_conn() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
    cur.execute("SELECT id FROM unidades WHERE ativo ORDER BY matriz DESC, id LIMIT 1")
    loja = cur.fetchone()["id"]
    cur.execute("INSERT INTO reserva_clientes (id_unidade, telefone, nome) VALUES (%s, %s, %s) RETURNING id",
                (loja, fone, "Teste"))
    id_cli = cur.fetchone()["id"]
    conn.commit()

c = TestClient(app)
base = f"/publico/{loja}/cliente/perfil"
try:
    r = c.post(base, json={"telefone": fone})
    p = r.json()
    checar("perfil abre pelo telefone", r.status_code == 200, (r.status_code, p))
    checar("só o primeiro nome, sem a data", p.get("nome") == "Teste" and p.get("nome_completo") is False
           and p.get("tem_nascimento") is False and "nascimento" not in p, p)
    checar("traz a lista de endereços", isinstance(p.get("enderecos"), list), p)

    r = c.post(base + "/salvar", json={"telefone": fone, "nome": "Teste da Silva Smoke"})
    checar("completa o nome com o mesmo primeiro nome", r.status_code == 200 and r.json()["nome_completo"], r.text)
    checar("a resposta não devolve o sobrenome", "Silva" not in r.text, r.text)

    r = c.post(base + "/salvar", json={"telefone": fone, "nome": "Outra Pessoa"})
    checar("trocar o primeiro nome é recusado", r.status_code == 409, (r.status_code, r.text))

    r = c.post(base + "/salvar", json={"telefone": fone, "nascimento": "2999-01-01"})
    checar("data no futuro é recusada", r.status_code == 422, (r.status_code, r.text))

    r = c.post(base + "/salvar", json={"telefone": fone, "nascimento": "1990-05-20"})
    checar("grava a data", r.status_code == 200 and r.json()["tem_nascimento"], r.text)
    r = c.post(base + "/salvar", json={"telefone": fone, "nascimento": "1991-06-21"})
    checar("troca a data", r.status_code == 200, r.text)

    r = c.post(base, json={"telefone": "47 9999-0000" if fone != "4799990000" else "4788880000"})
    checar("telefone sem cadastro: 404", r.status_code == 404, (r.status_code, r.text))

    with get_conn() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("SELECT nome, nascimento FROM reserva_clientes WHERE id = %s", (id_cli,))
        g = cur.fetchone()
        checar("gravado no cadastro", g["nome"] == "Teste da Silva Smoke" and str(g["nascimento"]) == "1991-06-21", g)
        cur.execute("""SELECT acao FROM auditoria WHERE entidade = 'reserva_cliente' AND id_entidade = %s
                        ORDER BY id""", (str(id_cli),))
        acoes = [a["acao"] for a in cur.fetchall()]
        checar("auditoria: nome uma vez, data duas", acoes == ["site_completar_nome", "site_nascimento",
                                                                  "site_nascimento"], acoes)
finally:
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM reserva_clientes WHERE id = %s", (id_cli,))
        conn.commit()

print(f"\n{ok} ok, {len(falhas)} falha(s)")
sys.exit(1 if falhas else 0)
