"""Perfil tributário puxado do PDV (migração 226, 15/12/2026, pedido do dono).

    python tests/smoke_perfis_tributarios.py

Sem a 9200 e sem o PDV: o espelho da tabela de preço é semeado numa transação DESFEITA.
- Cada combinação de impostos vira um perfil; combinação vazia não; montar de novo não duplica e mantém o nome dado.
- O produto é vinculado pelo código do PDV; impostos diferentes entre lojas: vale a matriz (e conta conflito).
- Rotas: listar, montar sem permissão (403), renomear (404 no que não existe); o produto aceita o campo.
"""
import sys

sys.path.insert(0, ".")

from fastapi.testclient import TestClient  # noqa: E402
from psycopg2.extras import Json, RealDictCursor  # noqa: E402

from database import get_conn, init_pool  # noqa: E402
from main import app  # noqa: E402
from models.produtos import ProdutoResponse, ProdutoUpdate  # noqa: E402
from routers import produtos as rota_produtos  # noqa: E402
from seguranca import Contexto, contexto_atual  # noqa: E402
from services.pdv import perfis_tributarios as pt  # noqa: E402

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


def linha(cfop, csosn, extra=None):
    d = {"codCFOP": cfop, "codCSOSN": csosn, "codCST": "00", "codICMS_ISS": "5", "codPisCofins": "99",
         "codServico": "", "reformaTributaria": {"cstibscbs": "", "cClassTrib": ""}}
    d.update(extra or {})
    return d


print("1. montar (espelho semeado, transação desfeita)")
with get_conn() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
    try:
        cur.execute("DELETE FROM pdv_espelho WHERE recurso = 'tabelapreco'")
        cur.execute("UPDATE produtos SET id_perfil_tributario = NULL")
        cur.execute("SELECT id, codigo_pdv FROM produtos WHERE codigo_pdv IS NOT NULL ORDER BY id LIMIT 3")
        ps = cur.fetchall()
        assert len(ps) == 3, "a base local precisa de 3 produtos com código do PDV"
        semente = [(1, ps[0], linha("5102", "102")), (1, ps[1], linha("5102", "102")),
                   (1, ps[2], linha("5405", "500")), (2, ps[0], linha("5405", "500")),
                   (1, {"codigo_pdv": "99999991"}, linha("5102", "102")),
                   (1, {"codigo_pdv": "99999992"}, {"codCFOP": "", "codCSOSN": None})]
        for u, p, d in semente:
            cur.execute("INSERT INTO pdv_espelho (recurso, id_unidade, codigo, dados) VALUES ('tabelapreco', %s, %s, %s)",
                        (u, str(p["codigo_pdv"]), Json(d)))
        r = pt.montar(cur)
        checar("dois perfis, vazio não conta", r["perfis"] == 2 and r["novos"] == 2, r)
        checar("três produtos vinculados", r["vinculados"] == 3 and r["mudaram"] == 3, r)
        checar("conflito entre lojas contado", r["conflitos"] == 1, r)
        checar("sem vínculo contado", r["sem_vinculo"] == 1, r)
        cur.execute("SELECT id_perfil_tributario FROM produtos WHERE id = ANY(%s) ORDER BY id", ([p["id"] for p in ps],))
        v = [x["id_perfil_tributario"] for x in cur.fetchall()]
        checar("mesma combinação, mesmo perfil; matriz vale", v[0] == v[1] and v[2] != v[0], v)
        cur.execute("SELECT * FROM perfis_tributarios WHERE id = %s", (v[0],))
        p0 = cur.fetchone()
        checar("campos e nome padrão", p0["cfop"] == "5102" and p0["csosn"] == "102" and p0["reforma"] is None
               and p0["nome"].startswith("CFOP 5102"), p0)
        pt.renomear(cur, v[0], "Revenda Simples")
        r2 = pt.montar(cur)
        cur.execute("SELECT nome FROM perfis_tributarios WHERE id = %s", (v[0],))
        checar("montar de novo não duplica e mantém o nome",
               r2["novos"] == 0 and r2["mudaram"] == 0 and cur.fetchone()["nome"] == "Revenda Simples", r2)
        lst = pt.listar(cur)
        checar("listar traz contagem", any(x["id"] == v[0] and x["produtos"] == 2 for x in lst),
               [(x["id"], x["produtos"]) for x in lst][:5])
    finally:
        conn.rollback()

print("2. rotas e produto")
cli = TestClient(app)
ver = Contexto(id_usuario=1, email="t@t", nome="T", permissoes={"pdv.consultar"}, unidades=[1],
               todas_unidades=True, unidade_pedida=1)
app.dependency_overrides[contexto_atual] = lambda: ver
try:
    checar("listar", cli.get("/pdv/perfis-tributarios").status_code == 200)
    checar("montar sem permissão (403)", cli.post("/pdv/perfis-tributarios/montar").status_code == 403)
    app.dependency_overrides[contexto_atual] = lambda: Contexto(
        id_usuario=1, email="t@t", nome="T", permissoes={"integracao.pdv"}, unidades=[1], todas_unidades=True,
        unidade_pedida=1)
    checar("renomear inexistente (404)",
           cli.put("/pdv/perfis-tributarios/999999", json={"nome": "X Y"}).status_code == 404)
finally:
    app.dependency_overrides.clear()
checar("produto aceita o campo", "id_perfil_tributario" in ProdutoUpdate.model_fields
       and "perfil_tributario" in ProdutoResponse.model_fields
       and "id_perfil_tributario" in rota_produtos._EDITAVEIS)

print(f"\n{ok}/{ok + len(falhas)}")
sys.exit(1 if falhas else 0)
