"""Estoque ▸ Transferências lista TODAS as remessas da loja (16/12/2026).

Dono: "esta sendo feito transferencia da matriz para a filial, esta gravando a auditoria mas não esta gerando
nada no sistema". As remessas feitas pelo Claude (`enviar_remessa` → POST /transferencias) não passavam por
`tarefa_envios`, e a tela dizia "Nenhuma transferência ainda" com cinco remessas a caminho.

Roda tudo numa transação que é DESFEITA no fim: nada fica na base.
    python tests/smoke_transferencias_todas.py
"""
import os
import sys
import uuid

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from psycopg2.extras import Json, RealDictCursor  # noqa: E402

from database import get_conn, init_pool  # noqa: E402
from services import tarefas, transferencias  # noqa: E402

falhas = 0


def checar(nome, condicao, detalhe=""):
    global falhas
    print(("ok   " if condicao else "FALHA ") + nome + (f" — {detalhe}" if detalhe and not condicao else ""))
    if not condicao:
        falhas += 1


def listar(cur, u):
    sql, params = tarefas.consulta_transferencias(u)
    cur.execute(sql, params)
    return tarefas.itens_das_transferencias(cur, [dict(r) for r in cur.fetchall()], u)


init_pool()
with get_conn() as conn:
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cur.execute("SELECT id FROM usuarios ORDER BY id LIMIT 1")
        id_usuario = cur.fetchone()["id"]
        cur.execute("SELECT id FROM locais_estoque WHERE id_unidade = 1 AND ativo ORDER BY id LIMIT 1")
        origem = cur.fetchone()["id"]
        # A loja de destino: uma criada aqui dentro, para não depender de filial de teste nenhuma.
        cur.execute("""INSERT INTO unidades (nome) VALUES ('Filial transf todas') RETURNING id""")
        filial = cur.fetchone()["id"]
        cur.execute("""INSERT INTO locais_estoque (id_unidade, nome) VALUES (%s, 'DESTINO TT') RETURNING id""",
                    (filial,))
        destino = cur.fetchone()["id"]
        cur.execute("SELECT id FROM produtos WHERE controla_estoque AND ativo ORDER BY id LIMIT 1")
        id_produto = cur.fetchone()["id"]
        item = [{"id_produto": id_produto, "id_local_origem": origem, "quantidade": 2}]

        # 1) Como o Claude faz: direto na remessa, sem envio.
        pelo_claude = transferencias.enviar(cur, itens=item, id_usuario=id_usuario, id_local_destino=destino)["id"]
        # 2) Como a tela de Transferências faz: a remessa + a linha do envio apontando para ela.
        pela_tela = transferencias.enviar(cur, itens=item, id_usuario=id_usuario, id_local_destino=destino)["id"]
        cur.execute(
            """INSERT INTO tarefa_envios (id_unidade, id_usuario, chave, conteudo, tipo, resumo, referencias)
               VALUES (1, %s, %s, %s, 'TRANSFERENCIA', 'Enviei 1 item para teste', %s) RETURNING id""",
            (id_usuario, str(uuid.uuid4()), "x" * 64, Json({"remessas": [pela_tela]})))
        id_envio = cur.fetchone()["id"]

        matriz = listar(cur, 1)
        rem = [t for t in matriz if t["fonte"] == "remessa" and t["id"] == pelo_claude]
        checar("a remessa feita pelo Claude aparece na lista da origem", len(rem) == 1)
        if rem:
            checar("…em trânsito, com o produto", rem[0]["situacao"] == "EM_TRANSITO" and len(rem[0]["itens"]) == 1,
                   str(rem[0]))
            checar("…sem 'vinda de' (é a origem)", rem[0]["vinda_de"] is None)
            checar("…com o número da remessa", rem[0]["remessas"] == [pelo_claude])
        checar("a feita pela tela aparece UMA vez, como envio",
               [t["fonte"] for t in matriz if pela_tela in t["remessas"]] == ["envio"])
        checar("…e o envio é o dela", any(t["id"] == id_envio and t["fonte"] == "envio" for t in matriz))

        na_filial = listar(cur, filial)
        ids = sorted(t["id"] for t in na_filial if t["fonte"] == "remessa")
        checar("a filial vê as DUAS remessas que vêm para ela", ids == sorted([pelo_claude, pela_tela]), str(ids))
        checar("…marcadas como vindas da Matriz", all(t["vinda_de"] for t in na_filial), str(na_filial))

        transferencias.cancelar(cur, id_transferencia=pelo_claude, id_usuario=id_usuario)
        rem = [t for t in listar(cur, 1) if t["fonte"] == "remessa" and t["id"] == pelo_claude]
        checar("a cancelada segue na lista, com a data do cancelamento",
               bool(rem) and rem[0]["desfeito_em"] is not None and rem[0]["situacao"] == "CANCELADA")

        # 16/12/2026: UMA remessa com origens e destinos por item (o que o Claude passa a mandar).
        cur.execute("SELECT id FROM locais_estoque WHERE id_unidade = 1 AND ativo ORDER BY id LIMIT 2")
        o1, o2 = [r["id"] for r in cur.fetchall()]
        cur.execute("""INSERT INTO locais_estoque (id_unidade, nome) VALUES (%s, 'DESTINO TT 2') RETURNING id""",
                    (filial,))
        destino2 = cur.fetchone()["id"]
        cur.execute("SELECT id FROM produtos WHERE controla_estoque AND ativo ORDER BY id LIMIT 2")
        p1, p2 = [r["id"] for r in cur.fetchall()]
        junta = transferencias.enviar(cur, id_usuario=id_usuario, itens=[
            {"id_produto": p1, "quantidade": 1, "id_local_origem": o1, "id_local_destino": destino},
            {"id_produto": p2, "quantidade": 3, "id_local_origem": o2, "id_local_destino": destino2}])
        checar("sem cabeçalho, a loja de destino sai dos itens", junta["id_unidade_destino"] == filial, str(junta))
        doc = transferencias.obter(cur, junta["id"])
        sug = {i["id_produto"]: i["id_local_sugerido"] for i in doc["itens"]}
        checar("cada item já sugere o local que veio no envio", sug == {p1: destino, p2: destino2}, str(sug))
        transferencias.receber(cur, id_transferencia=junta["id"], conferido={}, id_usuario=id_usuario)
        cur.execute("""SELECT i.id_produto, e.id_local FROM transferencia_itens i
                         JOIN estoque_movimentos e ON e.id = i.id_movimento_entrada
                        WHERE i.id_transferencia = %s""", (junta["id"],))
        entrou = {r["id_produto"]: r["id_local"] for r in cur.fetchall()}
        checar("recebida sem escolher nada, cada item entra no SEU local", entrou == {p1: destino, p2: destino2},
               str(entrou))
        cur.execute("SELECT id_local_origem FROM transferencia_itens WHERE id_transferencia = %s ORDER BY id",
                    (junta["id"],))
        checar("…e sai do SEU local de origem", [r["id_local_origem"] for r in cur.fetchall()] == [o1, o2])
        try:
            cur.execute("SAVEPOINT s")
            transferencias.enviar(cur, id_usuario=id_usuario, itens=[
                {"id_produto": p1, "quantidade": 1, "id_local_origem": o1, "id_local_destino": destino},
                {"id_produto": p2, "quantidade": 1, "id_local_origem": o2, "id_local_destino": o1}])
            checar("destino de duas lojas: recusado", False)
        except Exception as e:  # noqa: BLE001
            cur.execute("ROLLBACK TO SAVEPOINT s")
            checar("destino de duas lojas: recusado", "uma loja só" in str(getattr(e, "detail", e)), str(e))

        from models.estoque import RemessaCreate
        m = RemessaCreate(itens=[{"id_produto": 1, "quantidade": 1, "id_local_origem": 2, "id_local_destino": 3}])
        checar("o corpo aceita origem e destino por item", m.itens[0].id_local_destino == 3 and m.id_local_origem is None)
        from services.mcp_ferramentas import FERRAMENTAS
        f = next(x for x in FERRAMENTAS if x.nome == "enviar_remessa")
        props = f.params["itens"].itens["properties"]
        checar("o Claude manda origem e destino por item",
               "id_local_origem" in props and "id_local_destino" in props
               and not f.params["id_local_origem"].obrigatorio and "id_unidade_destino" in f.params)

        sql, params = tarefas.consulta_transferencias(1, "2000-01-01", "2000-01-02")
        cur.execute(sql, params)
        checar("o filtro de período vale para as duas fontes", cur.fetchall() == [])
    finally:
        conn.rollback()

print(f"\n{'TUDO CERTO' if not falhas else f'{falhas} FALHA(S)'}")
sys.exit(1 if falhas else 0)
