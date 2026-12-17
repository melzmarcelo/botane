"""Ordem de compra por pessoa, ordenação do grid e transferência por lista (15/12/2026, pedido do dono).

    python tests/smoke_ordem_por_pessoa.py

⚠️ Roda DENTRO do processo e numa transação que é DESFEITA no fim: não precisa da 9200 e não deixa nada na base.
- 10 limões de um e 5 de outro ficam em DUAS linhas (antes somavam em 15); do mesmo usuário, soma.
- A lista simples (vai ao fornecedor) soma por produto e não mostra quem pediu; o relatório completo mostra.
- A lista aceita `ordem` só das colunas conhecidas (o resto é ignorado, nada entra no SQL).
- As rotas novas da transferência por lista respondem.
"""

import sys

sys.path.insert(0, ".")

from fastapi.testclient import TestClient  # noqa: E402
from psycopg2.extras import RealDictCursor  # noqa: E402

from database import get_conn, init_pool  # noqa: E402
from main import app  # noqa: E402
from services import exportacao_catalogo as exp  # noqa: E402
from services import ordens_compra as oc  # noqa: E402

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


with get_conn() as conn:
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cur.execute("SELECT id FROM unidades WHERE ativo ORDER BY id LIMIT 1")
        u = cur.fetchone()["id"]
        cur.execute("SELECT id FROM usuarios WHERE ativo ORDER BY id LIMIT 2")
        a, b = [r["id"] for r in cur.fetchall()]
        cur.execute("""SELECT p.id, p.nome, p.um_estoque FROM produtos p
                        WHERE p.ativo AND p.status = 'ATIVO' AND p.um_estoque IS NOT NULL
                          AND p.tipo <> ALL(%s)
                          AND NOT EXISTS (SELECT 1 FROM ordem_compra_itens i WHERE i.id_produto = p.id
                                           AND i.status IN ('AGUARDANDO', 'A_COMPRAR'))
                        ORDER BY p.id LIMIT 1""", (list(oc.TIPOS_PRODUZIDOS),))
        p = cur.fetchone()
        item = {"id_produto": p["id"], "um": p["um_estoque"], "urgencia": "SEMANA"}

        r1 = oc.adicionar_lote(cur, u, a, [{**item, "quantidade": 10}], True)["itens"][0]
        r2 = oc.adicionar_lote(cur, u, b, [{**item, "quantidade": 5}], True)["itens"][0]
        checar("pedido de OUTRA pessoa não soma: duas linhas", not r2["somado"] and r2["id"] != r1["id"], (r1, r2))
        r3 = oc.adicionar_lote(cur, u, a, [{**item, "quantidade": 2}], True)["itens"][0]
        checar("pedido da MESMA pessoa soma na linha dela", r3["somado"] and r3["id"] == r1["id"]
               and float(r3["quantidade"]) == 12, r3)
        # Melhoria #2 (16/12/2026): a marca vai na observação ("Marca: X"); marcas diferentes não se somam.
        cur.execute("SAVEPOINT marca")
        m1 = oc.adicionar_lote(cur, u, a, [{**item, "quantidade": 3, "observacao": "Marca: Tirol"}], True)["itens"][0]
        checar("marca na observação: não soma na linha sem marca", not m1["somado"] and m1["id"] != r1["id"], m1)
        m2 = oc.adicionar_lote(cur, u, a, [{**item, "quantidade": 1, "observacao": "marca: tirol · sábado"}],
                               True)["itens"][0]
        checar("a MESMA marca soma (maiúsculas não importam)", m2["somado"] and m2["id"] == m1["id"], m2)
        m3 = oc.adicionar_lote(cur, u, a, [{**item, "quantidade": 1, "observacao": "Marca: Itambé"}], True)["itens"][0]
        checar("marca diferente vira outra linha", not m3["somado"] and m3["id"] not in (m1["id"], r1["id"]), m3)
        cur.execute("ROLLBACK TO SAVEPOINT marca")
        try:
            oc.adicionar(cur, u, b, {**item, "quantidade": 1, "somar_em": r1["id"]}, True)
            cur.execute("SELECT quantidade FROM ordem_compra_itens WHERE id = %s", (r1["id"],))
            checar("somar_em na linha de outro não aumenta a dela", float(cur.fetchone()["quantidade"]) == 12)
        except Exception as e:  # noqa: BLE001
            checar("somar_em na linha de outro não aumenta a dela", False, e)

        o = oc.opcoes_do_produto(cur, u, p["id"])
        checar("opções dizem de quem é cada linha aberta",
               {x["criado_por"] for x in o["abertos"]} >= {a, b}, o["abertos"])
        # Lote 1 da agilidade (17/12/2026): saldo da loja ao escolher e os mais pedidos de cada um.
        checar("opções trazem o saldo da loja e a unidade de estoque",
               "saldo" in o and o["um_estoque"] == p["um_estoque"], (o.get("saldo"), o.get("um_estoque")))
        fa = oc.frequentes(cur, u, a, limite=1000)
        checar("frequentes: o produto que a pessoa pediu, com a ÚLTIMA quantidade dela",
               any(f["id"] == p["id"] and float(f["quantidade"]) == 12 for f in fa), fa[:3])
        fb = oc.frequentes(cur, u, b, limite=1000)
        checar("frequentes de outra pessoa trazem a quantidade DELA",
               any(f["id"] == p["id"] and float(f["quantidade"]) == 5 for f in fb), fb[:3])

        saida = exp._ordens_compra_simples(cur, u, {})
        minhas = [l for l in saida.linhas if l["item"] == p["nome"]]
        checar("lista simples (vai ao fornecedor): UMA linha com o total, sem quem pediu",
               len(minhas) == 1 and minhas[0]["quantidade"].startswith("18")
               and not any(c[0] in ("pedido_por", "setor") for c in saida.colunas), (minhas, saida.colunas))
        completo = exp._ordens_compra(cur, u, {})
        dele = [l for l in completo.linhas if l["item"] == p["nome"]]
        checar("relatório completo: uma linha por pessoa, com o nome de quem pediu",
               len(dele) == 3 and all(l["pedido_quem"] for l in dele), dele)

        for ordem in ("produto", "-produto", "quantidade", "-pedido_por", "fornecedor", "urgencia", "data", "situacao"):
            sql, prm = oc.consulta_da_lista(u, ["A_COMPRAR"], ordem=ordem)
            cur.execute(sql, prm)
            linhas = cur.fetchall()
            if ordem == "produto":
                nomes = [(x["item"] or "").lower() for x in linhas]
                checar("ordem por produto crescente", nomes == sorted(nomes) or len(nomes) < 2, nomes[:5])
            if ordem == "-produto":
                nomes = [(x["item"] or "").lower() for x in linhas]
                checar("ordem por produto decrescente", nomes == sorted(nomes, reverse=True) or len(nomes) < 2)
        checar("todas as ordens montam SQL válido", True)
        sql, _ = oc.consulta_da_lista(u, ["A_COMPRAR"], ordem="1; DROP TABLE x")
        checar("ordem desconhecida é ignorada", "DROP" not in sql)
        sql, _ = oc.consulta_da_lista(u, ["A_COMPRAR"], ordem="produto", agrupar_fornecedor=True)
        checar("agrupar continua antes da ordem escolhida", sql.index("NULLS LAST,") < sql.index("lower(coalesce(p.nome"))
    finally:
        conn.rollback()

c = TestClient(app)
T = c.post("/auth/login", json={"email": "admin@botane.com.br", "senha": "botane123"}).json()["access_token"]
H = {"Authorization": f"Bearer {T}"}
r = c.post("/transferencias/interpretar", json={"texto": "2 kg farinha\n3 leite", "usar_ia": False}, headers=H)
checar("transferência: lê a lista", r.status_code == 200 and len(r.json().get("linhas", [])) == 2, (r.status_code, r.text[:200]))
r = c.get(f"/transferencias/produto/{p['id']}", headers=H)
checar("transferência: unidade do produto", r.status_code == 200 and r.json()["um"], r.text[:200])
r = c.get("/ordens-compra?status=A_COMPRAR&ordem=-quantidade", headers=H)
checar("rota da lista aceita ordem", r.status_code == 200, r.text[:200])

print(f"\n{ok} ok, {len(falhas)} falha(s)")
sys.exit(1 if falhas else 0)
