"""Melhoria #8 (232, 17/12/2026): remessa com item FORA DO CADASTRO.

Sai sem baixa na origem; aponta-se o produto antes ou na chegada (entra no destino como entrada manual), ou se
recebe sem estoque. Tudo numa transação DESFEITA no fim: nada fica na base.
    python tests/smoke_remessa_fora_do_cadastro.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi import HTTPException  # noqa: E402
from psycopg2.extras import RealDictCursor  # noqa: E402

from database import get_conn, init_pool  # noqa: E402
from services import transferencias  # noqa: E402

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


def saldo(cur, id_local, id_produto):
    cur.execute("SELECT coalesce(sum(quantidade), 0)::float AS q FROM estoque_saldos WHERE id_local = %s AND id_produto = %s",
                (id_local, id_produto))
    return cur.fetchone()["q"]


init_pool()
with get_conn() as conn:
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cur.execute("""SELECT 1 FROM information_schema.columns
                        WHERE table_name = 'transferencia_itens' AND column_name = 'sem_baixa_origem'""")
        if not cur.fetchone():
            base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            with open(os.path.join(base, "db_scripts", "232_remessa_item_fora_do_cadastro.sql"), encoding="utf-8") as f:
                cur.execute(f.read())
        cur.execute("SELECT id FROM usuarios ORDER BY id LIMIT 1")
        eu = cur.fetchone()["id"]
        cur.execute("SELECT id FROM locais_estoque WHERE id_unidade = 1 AND ativo ORDER BY id LIMIT 1")
        o1 = cur.fetchone()["id"]
        cur.execute("INSERT INTO unidades (nome) VALUES ('Filial fora do cadastro') RETURNING id")
        filial = cur.fetchone()["id"]
        cur.execute("INSERT INTO locais_estoque (id_unidade, nome, principal) VALUES (%s, 'DEST FC', true) RETURNING id",
                    (filial,))
        d1 = cur.fetchone()["id"]
        cur.execute("SELECT id FROM produtos WHERE controla_estoque AND ativo ORDER BY id LIMIT 3")
        p1, p2, p3 = [r["id"] for r in cur.fetchall()]
        cur.execute("SELECT id FROM produtos WHERE NOT controla_estoque ORDER BY id LIMIT 1")
        sem_controle = (cur.fetchone() or {}).get("id")

        # ---- envio
        e = recusa(transferencias.enviar, cur=cur, id_usuario=eu, id_unidade_destino=filial,
                   itens=[{"id_local_origem": o1, "quantidade": 1, "descricao_livre": "  "}])
        checar("item sem produto e sem nome é recusado", e is not None and e.status_code == 400)
        t = transferencias.enviar(cur, id_usuario=eu, id_unidade_destino=filial, itens=[
            {"id_produto": p1, "id_local_origem": o1, "quantidade": 1},
            {"descricao_livre": "Vaso decorativo", "um_livre": "UN", "id_local_origem": o1, "quantidade": 2},
            {"descricao_livre": "Brinde de Natal", "id_local_origem": o1, "quantidade": 5},
            {"descricao_livre": "Forma nova", "id_local_origem": o1, "quantidade": 3}])["id"]
        r = transferencias.obter(cur, t)
        livres = {i["descricao_livre"]: i for i in r["itens"] if i["fora_do_cadastro"]}
        checar("os três itens fora do cadastro vieram com o nome", set(livres) == {"Vaso decorativo", "Brinde de Natal",
                                                                                 "Forma nova"}, str(list(livres)))
        checar("…sem produto e com a unidade escrita",
               livres["Vaso decorativo"]["id_produto"] is None and livres["Vaso decorativo"]["um_estoque"] == "UN")
        transito = transferencias.em_transito_por_local(cur, 1)
        checar("em trânsito só conta o produto do cadastro", transito.get((p1, o1), 0) >= 1
               and not any(k[0] is None for k in transito))

        # ---- apontar antes de chegar
        vaso, brinde, forma = (livres[n]["id"] for n in ("Vaso decorativo", "Brinde de Natal", "Forma nova"))
        if sem_controle:
            e = recusa(transferencias.apontar_produto, cur=cur, id_transferencia=t, id_item=vaso, id_produto=sem_controle)
            checar("apontar produto sem controle de estoque é recusado", e is not None and e.status_code == 400)
        e = recusa(transferencias.apontar_produto, cur=cur, id_transferencia=t, id_item=vaso, id_produto=p1)
        checar("apontar um produto que já está na remessa do mesmo local é recusado (409)",
               e is not None and e.status_code == 409)
        i1 = next(i for i in r["itens"] if i["id_produto"] == p1)
        e = recusa(transferencias.apontar_produto, cur=cur, id_transferencia=t, id_item=i1["id"], id_produto=p2)
        checar("apontar em item normal é recusado", e is not None and e.status_code == 400)
        a = transferencias.apontar_produto(cur, id_transferencia=t, id_item=vaso, id_produto=p2)
        checar("apontar o vaso como p2", a["id_produto"] == p2, str(a))
        transferencias.apontar_produto(cur, id_transferencia=t, id_item=vaso, id_produto=None)
        cur.execute("SELECT id_produto FROM transferencia_itens WHERE id = %s", (vaso,))
        checar("…e desfazer volta a fora do cadastro", cur.fetchone()["id_produto"] is None)
        transferencias.apontar_produto(cur, id_transferencia=t, id_item=vaso, id_produto=p2)

        # ---- receber
        origem_p2_antes = saldo(cur, o1, p2)
        origem_p3_antes = saldo(cur, o1, p3)
        feito = transferencias.receber(cur, id_transferencia=t, id_usuario=eu, conferido={
            brinde: {"sem_estoque": True},
            forma: {"id_produto": p3}})
        por_nome = {x["produto"]: x for x in feito["itens"]}
        checar("recebida", transferencias.obter(cur, t)["status"] == "RECEBIDA")
        checar("o vaso (apontado antes) entrou no destino", saldo(cur, d1, p2) == 2, str(saldo(cur, d1, p2)))
        checar("a forma (apontada na chegada) entrou no destino", saldo(cur, d1, p3) == 3, str(saldo(cur, d1, p3)))
        checar("…e nada saiu da origem", saldo(cur, o1, p2) == origem_p2_antes and saldo(cur, o1, p3) == origem_p3_antes)
        checar("o brinde ficou só registrado", por_nome.get("Brinde de Natal", {}).get("sem_estoque") is True, str(por_nome))
        cur.execute("""SELECT tipo, origem_tipo, origem_id FROM estoque_movimentos
                        WHERE origem_tipo = 'REMESSA' AND origem_id = %s""", (t,))
        movs = cur.fetchall()
        checar("as entradas são manuais e ligadas à remessa", len(movs) == 2 and all(m["tipo"] == "ENTRADA_MANUAL"
                                                                                   for m in movs), str(movs))
        cur.execute("SELECT recebido_sem_estoque, id_produto FROM transferencia_itens WHERE id = %s", (brinde,))
        b = cur.fetchone()
        checar("…o brinde marcado recebido sem estoque", b["recebido_sem_estoque"] and b["id_produto"] is None)
        e = recusa(transferencias.apontar_produto, cur=cur, id_transferencia=t, id_item=brinde, id_produto=p3)
        checar("apontar depois de recebida é recusado (409)", e is not None and e.status_code == 409)

        # ---- excluir estorna a entrada manual
        transferencias.excluir(cur, id_transferencia=t, id_usuario=eu)
        checar("excluir a remessa estorna as entradas do fora do cadastro",
               saldo(cur, d1, p2) == 0 and saldo(cur, d1, p3) == 0, f"{saldo(cur, d1, p2)} {saldo(cur, d1, p3)}")

        # ---- incluir e juntar
        x = transferencias.enviar(cur, id_usuario=eu, id_unidade_destino=filial,
                                  itens=[{"id_produto": p1, "id_local_origem": o1, "quantidade": 1}])["id"]
        y = transferencias.enviar(cur, id_usuario=eu, id_unidade_destino=filial,
                                  itens=[{"descricao_livre": "Cesta", "id_local_origem": o1, "quantidade": 1}])["id"]
        inc = transferencias.incluir_itens(cur, id_transferencia=x, id_usuario=eu,
                                           itens=[{"descricao_livre": "Toalha", "quantidade": 4}])
        checar("incluir item fora do cadastro numa remessa", inc["novos"] == 1, str(inc))
        transferencias.juntar(cur, ids=[x, y], id_usuario=eu)
        nomes = sorted(i["nome"] for i in transferencias.obter(cur, x)["itens"])
        checar("juntar leva o item fora do cadastro junto", "Cesta" in nomes and "Toalha" in nomes, str(nomes))
    finally:
        conn.rollback()

print(f"\n{falhas} FALHA(S)" if falhas else "\nTUDO CERTO")
sys.exit(1 if falhas else 0)
