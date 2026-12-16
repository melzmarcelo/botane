"""Melhoria #6 (16/12/2026): incluir itens numa remessa não recebida e juntar várias remessas numa só.

Roda tudo numa transação que é DESFEITA no fim: nada fica na base.
    python tests/smoke_remessa_incluir_juntar.py
"""
import os
import sys
import uuid

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi import HTTPException  # noqa: E402
from psycopg2.extras import Json, RealDictCursor  # noqa: E402

from database import get_conn, init_pool  # noqa: E402
from services import tarefas, transferencias  # noqa: E402

falhas = 0


def checar(nome, condicao, detalhe=""):
    global falhas
    print(("ok   " if condicao else "FALHA ") + nome + (f" — {detalhe}" if detalhe and not condicao else ""))
    if not condicao:
        falhas += 1


def recusa(fn, **kw):
    try:
        fn(**kw)
    except HTTPException as e:
        return e
    return None


def itens(cur, id_t):
    cur.execute("""SELECT id_produto, id_local_origem, qtd_enviada::float AS q, id_local_destino
                     FROM transferencia_itens WHERE id_transferencia = %s ORDER BY id_produto, id_local_origem""",
                (id_t,))
    return [dict(r) for r in cur.fetchall()]


def status(cur, id_t):
    cur.execute("SELECT status, observacao FROM transferencias WHERE id = %s", (id_t,))
    return dict(cur.fetchone())


init_pool()
with get_conn() as conn:
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cur.execute("SELECT id FROM usuarios ORDER BY id LIMIT 1")
        eu = cur.fetchone()["id"]
        cur.execute("SELECT id FROM locais_estoque WHERE id_unidade = 1 AND ativo ORDER BY id LIMIT 2")
        o1, o2 = [r["id"] for r in cur.fetchall()]
        cur.execute("INSERT INTO unidades (nome) VALUES ('Filial incluir juntar') RETURNING id")
        filial = cur.fetchone()["id"]
        cur.execute("INSERT INTO locais_estoque (id_unidade, nome) VALUES (%s, 'DEST IJ') RETURNING id", (filial,))
        d1 = cur.fetchone()["id"]
        cur.execute("INSERT INTO locais_estoque (id_unidade, nome) VALUES (%s, 'DEST IJ 2') RETURNING id", (filial,))
        d2 = cur.fetchone()["id"]
        cur.execute("INSERT INTO unidades (nome) VALUES ('Outra filial IJ') RETURNING id")
        outra = cur.fetchone()["id"]
        cur.execute("SELECT id FROM produtos WHERE controla_estoque AND ativo ORDER BY id LIMIT 3")
        p1, p2, p3 = [r["id"] for r in cur.fetchall()]
        cur.execute("SELECT id FROM produtos WHERE NOT controla_estoque ORDER BY id LIMIT 1")
        sem_estoque = (cur.fetchone() or {}).get("id")

        def nova(prod, qtd, **kw):
            return transferencias.enviar(cur, itens=[{"id_produto": prod, "id_local_origem": o1, "quantidade": qtd}],
                                         id_usuario=eu, **kw)["id"]

        # ---- incluir
        a = nova(p1, 2, id_unidade_destino=filial)
        r = transferencias.incluir_itens(cur, id_transferencia=a, id_usuario=eu, itens=[
            {"id_produto": p1, "id_local_origem": o1, "quantidade": 3},
            {"id_produto": p2, "id_local_origem": o2, "quantidade": 1, "id_local_destino": d2}])
        checar("incluir: 1 novo e 1 somado", (r["novos"], r["somados"]) == (1, 1), str(r))
        li = itens(cur, a)
        checar("…o mesmo produto do mesmo local somou (2+3)", any(i["id_produto"] == p1 and i["q"] == 5 for i in li), str(li))
        checar("…o novo guarda o local de entrada", any(i["id_produto"] == p2 and i["id_local_destino"] == d2 for i in li))
        cur.execute("SELECT id FROM locais_estoque WHERE id_unidade <> 1 AND id_unidade <> %s LIMIT 1", (filial,))
        e = recusa(transferencias.incluir_itens, cur=cur, id_transferencia=a, id_usuario=eu,
                   itens=[{"id_produto": p3, "id_local_origem": d1, "quantidade": 1}])
        checar("incluir: local de saída de outra loja é recusado", e is not None and e.status_code == 400)
        e = recusa(transferencias.incluir_itens, cur=cur, id_transferencia=a, id_usuario=eu,
                   itens=[{"id_produto": p3, "id_local_origem": o1, "quantidade": 1, "id_local_destino": o2}])
        checar("incluir: local de entrada fora da loja que recebe é recusado", e is not None and e.status_code == 400)
        if sem_estoque:
            e = recusa(transferencias.incluir_itens, cur=cur, id_transferencia=a, id_usuario=eu,
                       itens=[{"id_produto": sem_estoque, "id_local_origem": o1, "quantidade": 1}])
            checar("incluir: produto sem controle de estoque é recusado", e is not None and e.status_code == 400)
        prog = nova(p1, 1, id_unidade_destino=filial, programada=True)
        transferencias.incluir_itens(cur, id_transferencia=prog, id_usuario=eu,
                                     itens=[{"id_produto": p3, "quantidade": 4}])
        checar("incluir na PROGRAMADA, sem local: vale o do cabeçalho",
               any(i["id_produto"] == p3 and i["id_local_origem"] == o1 for i in itens(cur, prog)))
        transferencias.cancelar(cur, id_transferencia=prog, id_usuario=eu)
        e = recusa(transferencias.incluir_itens, cur=cur, id_transferencia=prog, id_usuario=eu,
                   itens=[{"id_produto": p3, "quantidade": 1}])
        checar("incluir na CANCELADA é recusado (409)", e is not None and e.status_code == 409)

        # ---- juntar
        b = nova(p1, 1, id_local_destino=d1)            # cabeçalho com local de entrada
        c = nova(p3, 7, id_unidade_destino=filial)
        cur.execute("""INSERT INTO solicitacao_itens (id_unidade_solicitante, id_unidade_fornecedora, id_produto,
                              quantidade, status, id_transferencia, criado_por)
                       VALUES (%s, 1, %s, 7, 'EM_REMESSA', %s, %s) RETURNING id""", (filial, p3, c, eu))
        id_solic = cur.fetchone()["id"]
        cur.execute(
            """INSERT INTO tarefa_envios (id_unidade, id_usuario, chave, conteudo, tipo, resumo, referencias)
               VALUES (1, %s, %s, %s, 'TRANSFERENCIA', 'teste juntar', %s) RETURNING id""",
            (eu, str(uuid.uuid4()), "x" * 64, Json({"remessas": [c]})))
        id_envio = cur.fetchone()["id"]

        j = transferencias.juntar(cur, ids=[c, b, a], id_usuario=eu)
        checar("juntar: fica a de número mais baixo", j["id"] == a and sorted(j["juntadas"]) == sorted([b, c]), str(j))
        li = itens(cur, a)
        checar("…p1 somou de novo (5+1)", any(i["id_produto"] == p1 and i["id_local_origem"] == o1 and i["q"] == 6
                                             for i in li), str(li))
        checar("…p3 veio com 7", any(i["id_produto"] == p3 and i["q"] == 7 for i in li), str(li))
        cur.execute("SELECT count(*) AS n FROM transferencias WHERE id = ANY(%s)", ([b, c],))
        checar("…as outras sumiram do cadastro", cur.fetchone()["n"] == 0)
        checar("…sem item órfão", not itens(cur, b) and not itens(cur, c))
        checar("…a que ficou anota as juntadas", str(b) in (status(cur, a)["observacao"] or ""))
        cur.execute("SELECT id_transferencia FROM solicitacao_itens WHERE id = %s", (id_solic,))
        checar("…a solicitação passou para a que ficou", cur.fetchone()["id_transferencia"] == a)
        cur.execute("SELECT referencias FROM tarefa_envios WHERE id = %s", (id_envio,))
        checar("…o envio da tela aponta para a que ficou", cur.fetchone()["referencias"]["remessas"] == [a])
        cur.execute("SELECT count(*) AS n FROM transferencia_itens WHERE id_transferencia = %s", (a,))
        checar("…em trânsito por local não conta em dobro",
               transferencias.em_transito_por_local(cur, 1).get((p3, o1)) == 7.0)

        e = recusa(transferencias.juntar, cur=cur, ids=[a], id_usuario=eu)
        checar("juntar uma só é recusado", e is not None and e.status_code == 400)
        x = nova(p2, 1, id_unidade_destino=outra)
        e = recusa(transferencias.juntar, cur=cur, ids=[a, x], id_usuario=eu)
        checar("juntar para lojas diferentes é recusado", e is not None and e.status_code == 400)
        y = nova(p2, 1, id_unidade_destino=filial, programada=True)
        e = recusa(transferencias.juntar, cur=cur, ids=[a, y], id_usuario=eu)
        checar("juntar programada com em trânsito é recusado", e is not None and e.status_code == 400)
        z = nova(p2, 1, id_unidade_destino=filial)
        transferencias.cancelar(cur, id_transferencia=z, id_usuario=eu)
        e = recusa(transferencias.juntar, cur=cur, ids=[a, z], id_usuario=eu)
        checar("juntar com cancelada é recusado (409)", e is not None and e.status_code == 409)
        e = recusa(transferencias.juntar, cur=cur, ids=[a, b], id_usuario=eu)
        checar("juntar com uma que já foi juntada (sumiu) é recusado (404)", e is not None and e.status_code == 404)

        # O envio da tela continua cancelável e cancela a remessa que ficou.
        class Ctx:
            id_usuario = eu
            def pode(self, _):
                return True
        tarefas.cancelar_transferencia(cur, Ctx(), 1, id_envio)
        checar("cancelar o envio cancela a remessa que ficou", status(cur, a)["status"] == "CANCELADA")
    finally:
        conn.rollback()

print(f"\n{'TUDO CERTO' if not falhas else f'{falhas} FALHA(S)'}")
sys.exit(1 if falhas else 0)
