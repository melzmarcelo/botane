"""Produzir com ficha provisória (235, 17/12/2026 — último item do Lote 4 da análise de agilidade).

    python tests/smoke_ficha_provisoria.py

⚠️ Roda DENTRO do processo e numa transação DESFEITA no fim: não precisa da 9200 e não deixa nada.
- Opção desligada (padrão): produto só com ficha em rascunho NÃO se produz.
- Ligada: produz pela ÚLTIMA versão em rascunho, e a produção fica marcada `ficha_provisoria`.
- Havendo homologada vigente, vale ela mesmo com a opção ligada (o rascunho é a próxima versão).
- A venda não usa ficha provisória (`producao_agenda._produto` sem loja).
- O alerta do Início conta o produto produzido assim enquanto não houver homologada.
"""

import sys

sys.path.insert(0, ".")

from fastapi import HTTPException  # noqa: E402
from psycopg2.extras import RealDictCursor  # noqa: E402

from database import get_conn, init_pool  # noqa: E402
from services import alertas, producao_agenda  # noqa: E402
from services import estoque as motor  # noqa: E402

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
        cur.execute("SELECT id FROM usuarios WHERE ativo ORDER BY id LIMIT 1")
        eu = cur.fetchone()["id"]
        cur.execute("UPDATE parametros SET permitir_saldo_negativo = true WHERE id_unidade = %s", (u,))
        cur.execute(
            """SELECT f.id_produto, max(f.versao) AS versao FROM fichas_tecnicas f JOIN produtos p ON p.id = f.id_produto
                WHERE f.status = 'RASCUNHO' AND p.ativo AND f.rendimento_qtd > 0
                  AND EXISTS (SELECT 1 FROM ficha_itens i WHERE i.id_ficha = f.id)
                  AND NOT EXISTS (SELECT 1 FROM fichas_tecnicas h WHERE h.id_produto = f.id_produto
                                   AND h.status = 'HOMOLOGADA')
                GROUP BY f.id_produto ORDER BY f.id_produto LIMIT 1""")
        alvo = cur.fetchone()
        if not alvo:
            print("  (sem produto só com ficha em rascunho na base — nada a testar)")
            sys.exit(0)
        pid = alvo["id_produto"]

        def produz():
            return motor.produzir(cur, id_unidade=u, id_produto=pid, quantidade=1, id_local=None,
                                  id_usuario=eu)

        cur.execute("UPDATE parametros SET produzir_ficha_rascunho = false WHERE id_unidade = %s", (u,))
        cur.execute("SAVEPOINT s1")
        try:
            produz()
            checar("desligada: rascunho não se produz", False)
        except HTTPException as e:
            checar("desligada: rascunho não se produz", "homologada" in str(e.detail), e.detail)
        cur.execute("ROLLBACK TO SAVEPOINT s1")

        cur.execute("UPDATE parametros SET produzir_ficha_rascunho = true WHERE id_unidade = %s", (u,))
        r = produz()
        cur.execute("""SELECT pr.ficha_provisoria, f.versao FROM producoes pr JOIN fichas_tecnicas f ON f.id = pr.id_ficha
                        WHERE pr.id = %s""", ((r.get("id_producao") or r.get("id")),))
        pr = cur.fetchone()
        checar("ligada: produz pela ÚLTIMA versão em rascunho, marcada provisória",
               pr["ficha_provisoria"] and pr["versao"] == alvo["versao"], (pr, alvo))

        n = {a["chave"]: a for a in alertas.levantar(cur, u)}.get("producao.ficha_provisoria")
        checar("o Início cobra a homologação", n is not None and n["quantidade"] >= 1, n)

        checar("a venda não usa ficha provisória", producao_agenda._produto(cur, pid)["id_ficha"] is None)
        checar("a agenda usa (com a loja)", producao_agenda._produto(cur, pid, u)["id_ficha"] is not None)

        # homologada vigente vale mesmo com a opção ligada
        cur.execute("""UPDATE fichas_tecnicas SET status = 'HOMOLOGADA' WHERE id_produto = %s AND versao = 1""", (pid,))
        cur.execute("""SELECT count(*) n FROM fichas_tecnicas WHERE id_produto = %s AND status = 'RASCUNHO'""", (pid,))
        if cur.fetchone()["n"]:
            r2 = produz()
            cur.execute("""SELECT pr.ficha_provisoria, f.status FROM producoes pr JOIN fichas_tecnicas f ON f.id = pr.id_ficha
                            WHERE pr.id = %s""", ((r2.get("id_producao") or r2.get("id")),))
            pr2 = cur.fetchone()
            checar("com homologada vigente, vale ela (não o rascunho)",
                   not pr2["ficha_provisoria"] and pr2["status"] == "HOMOLOGADA", pr2)
    finally:
        conn.rollback()

print(f"\n{ok} ok, {len(falhas)} falha(s)")
sys.exit(1 if falhas else 0)
