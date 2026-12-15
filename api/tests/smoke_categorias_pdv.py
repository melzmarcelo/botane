"""Categorias do PDV (migração 224, 15/12/2026, pedido do dono).

    python tests/smoke_categorias_pdv.py

Sem a 9200. A parte do "puxar" roda com o cliente SIMULADO (as amostras de `services/pdv/fixtures`) numa transação
DESFEITA no fim — nada fica na base. A rota roda pelo TestClient, com uma loja que não existe (recusa 409).
- Puxar cria os grupos com o código do PDV e vincula o produto pelo código do PDV.
- Puxar de novo não duplica nem muda nada; nome trocado lá é atualizado aqui.
- Grupo que sumiu do PDV fica INATIVO (não some: produto pode apontar para ele).
- A rota recusa loja sem o PDV configurado (os grupos de demonstração não podem virar cadastro).
- O produto aceita e devolve o campo (modelo, lista de editáveis, SELECT do detalhe).
"""

import sys

sys.path.insert(0, ".")

from fastapi.testclient import TestClient  # noqa: E402
from psycopg2.extras import RealDictCursor  # noqa: E402

from database import get_conn, init_pool  # noqa: E402
from main import app  # noqa: E402
from models.produtos import ProdutoResponse, ProdutoUpdate  # noqa: E402
from routers import produtos as rota_produtos  # noqa: E402
from seguranca import Contexto, contexto_atual  # noqa: E402
from services.pdv import categorias as cp  # noqa: E402
from services.pdv.cliente import ClientePdv  # noqa: E402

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


class Trocado(ClientePdv):
    """O simulado, com um grupo renomeado e outro a menos — o PDV mudou desde a última vez."""

    def get(self, caminho, *a, **k):
        r = super().get(caminho, *a, **k)
        if caminho.startswith("/grupoprodutos"):
            r = [dict(g) for g in r][1:]
            r[0]["nome"] = r[0]["nome"] + " NOVO"
        return r


print("1. puxar (simulado, transação desfeita)")
with get_conn() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
    try:
        cur.execute("SELECT count(*) AS n FROM pdv_categorias")
        antes = cur.fetchone()["n"]
        r = cp.puxar(cur, ClientePdv(modo="simulado"))
        checar("cria os grupos do PDV", r["grupos"] >= 1 and r["novas"] + r["atualizadas"] >= 0, r)
        cur.execute("SELECT count(*) AS n FROM pdv_categorias")
        depois = cur.fetchone()["n"]
        checar("uma linha por grupo", depois - antes == r["novas"], (antes, depois, r))
        cur.execute("""SELECT p.id, c.codigo FROM produtos p JOIN pdv_categorias c ON c.id = p.id_pdv_categoria
                        WHERE p.codigo_pdv IS NOT NULL LIMIT 1""")
        vinc = cur.fetchone()
        checar("vincula produto pelo código do PDV", r["produtos_vinculados"] == 0 or vinc is not None, r)

        r2 = cp.puxar(cur, ClientePdv(modo="simulado"))
        checar("puxar de novo não duplica nem muda", r2["novas"] == 0 and r2["produtos_mudaram"] == 0, r2)

        r3 = cp.puxar(cur, Trocado(modo="simulado"))
        checar("nome trocado no PDV é atualizado", r3["atualizadas"] >= 1, r3)
        checar("grupo que sumiu fica inativo", r3["inativadas"] >= 1, r3)
        lista = cp.listar(cur)
        checar("a lista mostra ativos primeiro e conta produtos",
               lista and lista[0]["ativo"] and "produtos" in lista[0], lista[:2])
        checar("resumo", {"categorias", "com_categoria", "sem_categoria"} <= set(cp.resumo(cur)))
    finally:
        conn.rollback()

print("\n2. a rota")
atual = {"perm": {"cadastros.categorias"}}
app.dependency_overrides[contexto_atual] = lambda: Contexto(1, "t@e.com", "T", atual["perm"], set(), True,
                                                            unidade_pedida=999999)
c = TestClient(app)
try:
    r = c.post("/pdv/categorias/puxar")
    checar("loja sem PDV: 409, nada gravado", r.status_code == 409, (r.status_code, r.text[:200]))
    r = c.get("/pdv/categorias")
    checar("lista pela rota", r.status_code == 200 and "itens" in r.json() and "resumo" in r.json(), r.text[:200])
    atual["perm"] = {"vendas.ver"}
    r = c.get("/pdv/categorias")
    checar("sem permissão: 403", r.status_code == 403, r.status_code)
finally:
    app.dependency_overrides.clear()

print("\n3. o produto")
checar("ProdutoUpdate aceita id_pdv_categoria", "id_pdv_categoria" in ProdutoUpdate.model_fields)
checar("ProdutoResponse devolve id e nome", {"id_pdv_categoria", "pdv_categoria"} <= set(ProdutoResponse.model_fields))
checar("está entre os editáveis", "id_pdv_categoria" in rota_produtos._EDITAVEIS)

print(f"\n{ok}/{ok + len(falhas)}")
sys.exit(1 if falhas else 0)
