"""Nota lançada em parte (233, 17/12/2026 — Lote 2 da análise de agilidade).

    python tests/smoke_nota_lancada_em_parte.py

⚠️ Roda DENTRO do processo e numa transação que é DESFEITA no fim: não precisa da 9200 e não
deixa nada na base (nem o movimento, que é append-only).
- Sem `parcial`, a nota com item sem produto continua recusada (a sincronização e o lote seguem iguais).
- Com `parcial`, entra só o vinculado; a nota fica LANCADA e o item pendente na fila.
- Lançar de novo sem nada novo é recusado; o item lançado tem a marca `lancado_em`.
- Vinculado depois, o item entra sozinho (pelo caminho do router), com a data da nota.
- Quem não pode lançar só vincula: a frase diz que falta lançar, e o botão termina.
- Item já no razão não se reponta nem se ignora; o pendente de nota lançada sim.
- O estorno desfaz tudo (inclusive o item que entrou depois) e a nota volta a IMPORTADA se há pendente.
"""

import sys
import uuid
from decimal import Decimal
from types import SimpleNamespace

sys.path.insert(0, ".")

from fastapi import HTTPException  # noqa: E402
from psycopg2.extras import RealDictCursor  # noqa: E402

from database import get_conn, init_pool  # noqa: E402
from routers import notas as rota  # noqa: E402
from services.omie import importador  # noqa: E402

init_pool()
ok = 0
falhas: list[str] = []
marca = uuid.uuid4().hex[:6].upper()


def checar(nome, condicao, detalhe=""):
    global ok
    if condicao:
        ok += 1
        print(f"  ok   {nome}")
    else:
        falhas.append(nome)
        print(f"  FALHA {nome} {detalhe}")


def recusa(fn):
    try:
        fn()
    except HTTPException as e:
        return e
    return None


with get_conn() as conn:
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cur.execute("SELECT id FROM unidades WHERE ativo ORDER BY id LIMIT 1")
        u = cur.fetchone()["id"]
        cur.execute("SELECT id FROM usuarios WHERE ativo ORDER BY id LIMIT 1")
        eu = cur.fetchone()["id"]
        cur.execute("SELECT id FROM locais_estoque WHERE id_unidade = %s AND ativo ORDER BY id LIMIT 1", (u,))
        local = cur.fetchone()["id"]
        ids = []
        for n in ("A", "B"):
            cur.execute(
                """INSERT INTO produtos (codigo, nome, tipo, um_estoque, status, controla_estoque, id_local_padrao)
                   VALUES (%s, %s, 'INSUMO', 'UN', 'ATIVO', true, %s) RETURNING id""",
                (f"LP{marca}{n}", f"PARTE {marca} {n}", local))
            ids.append(cur.fetchone()["id"])
        pa, pb = ids

        id_nota, _ = importador.gravar_nota(cur, u, {
            "numero": f"9{marca[:5]}", "serie": "1", "nome_emitente": f"FORNECEDOR PARTE {marca}",
            "data_emissao": "2026-12-15", "data_entrada": "2026-12-15",
            "valor_produtos": 30, "valor_total": 30, "valor_frete": 0, "valor_desconto": 0, "valor_outros": 0,
            "itens": [
                {"seq": 1, "descricao_fornecedor": "ITEM CERTO", "quantidade": 2, "um_nota": "UN", "valor_unitario": 5,
                 "valor_total": 10, "id_produto": pa},
                {"seq": 2, "descricao_fornecedor": f"ITEM DESCONHECIDO {marca}", "quantidade": 4, "um_nota": "UN",
                 "valor_unitario": 5, "valor_total": 20},
            ]}, origem="MANUAL")
        importador.calcular_nota(cur, id_nota)
        cur.execute("SELECT id, id_produto FROM nota_itens WHERE id_nota = %s ORDER BY seq", (id_nota,))
        it_a, it_b = [dict(r) for r in cur.fetchall()]
        if it_b["id_produto"]:   # a cascata casou com algo: solta para o teste
            cur.execute("UPDATE nota_itens SET id_produto = NULL WHERE id = %s", (it_b["id"],))
            importador.calcular_nota(cur, id_nota)

        # 234 (Lote 4): lançar ao conciliar o último item — só com a opção da loja ligada.
        lanca0 = SimpleNamespace(id_usuario=eu, pode=lambda chave: True)
        cur.execute("SAVEPOINT ao_conciliar")
        importador.vincular_item(cur, it_b["id"], pb, None, eu, False)
        frase = rota._lancar_o_que_entrou(cur, lanca0, rota._item_de_nota_aberta(cur, it_b["id"]) | {"status": "IMPORTADA"})
        cur.execute("SELECT status FROM notas_entrada WHERE id = %s", (id_nota,))
        checar("opção desligada: conciliar o último item NÃO lança", frase == "" and cur.fetchone()["status"] != "LANCADA",
               frase)
        cur.execute("UPDATE parametros SET lancar_nota_ao_conciliar = true WHERE id_unidade = %s", (u,))
        frase = rota._lancar_ao_conciliar(cur, lanca0, id_nota)
        cur.execute("SELECT status FROM notas_entrada WHERE id = %s", (id_nota,))
        checar("opção ligada: o último item lança a nota", "entrou no estoque" in frase
               and cur.fetchone()["status"] == "LANCADA", frase)
        cur.execute("ROLLBACK TO SAVEPOINT ao_conciliar")

        e = recusa(lambda: importador.lancar_nota(cur, id_nota, eu, pode_retroativo=True))
        checar("sem parcial, a nota com item pendente é recusada e a frase oferece o lançamento em parte",
               e is not None and "só o que já está vinculado" in str(e.detail), e and e.detail)

        r = importador.lancar_nota(cur, id_nota, eu, pode_retroativo=True, parcial=True)
        checar("com parcial, entra só o item vinculado", r["itens_lancados"] == 1 and r["pendentes"] == 1, r)
        cur.execute("SELECT status FROM notas_entrada WHERE id = %s", (id_nota,))
        checar("a nota fica LANCADA", cur.fetchone()["status"] == "LANCADA")
        cur.execute("SELECT id, lancado_em FROM nota_itens WHERE id_nota = %s ORDER BY seq", (id_nota,))
        marcas = [x["lancado_em"] for x in cur.fetchall()]
        checar("só o item lançado tem lancado_em", marcas[0] is not None and marcas[1] is None, marcas)
        checar("falta_lancar: 1 pendente, 0 prontos", importador.falta_lancar(cur, id_nota) ==
               {"pendentes": 1, "prontos": 0}, importador.falta_lancar(cur, id_nota))
        cur.execute("""SELECT count(*) n FROM estoque_movimentos WHERE origem_tipo = 'NOTA' AND origem_id = %s""",
                    (id_nota,))
        checar("um movimento no razão", cur.fetchone()["n"] == 1)

        e = recusa(lambda: importador.lancar_nota(cur, id_nota, eu, pode_retroativo=True, parcial=True))
        checar("lançar de novo sem nada novo é recusado", e is not None and "sem produto" in str(e.detail),
               e and e.detail)
        e = recusa(lambda: importador.lancar_nota(cur, id_nota, eu, pode_retroativo=True))
        checar("sem parcial, a lançada em parte diz 'já foi lançada'", e is not None and "já foi lançada" in str(e.detail))

        # item já no razão não se reponta; o pendente sim
        e = recusa(lambda: rota._item_de_nota_aberta(cur, it_a["id"]))
        checar("item já lançado não se reponta", e is not None and e.status_code == 409)
        item_b = rota._item_de_nota_aberta(cur, it_b["id"])
        checar("item pendente de nota lançada pode ser vinculado", item_b["status"] == "LANCADA")

        # quem só concilia: vincula, não lança
        so_concilia = SimpleNamespace(id_usuario=eu, pode=lambda chave: False)
        cur.execute("SAVEPOINT sem_lancar")
        importador.vincular_item(cur, it_b["id"], pb, None, eu, False)
        frase = rota._lancar_o_que_entrou(cur, so_concilia, item_b)
        checar("sem compras.lancar: só vincula e a frase avisa", "Falta lançar" in frase, frase)
        checar("o item fica 'pronto', esperando o botão",
               importador.falta_lancar(cur, id_nota) == {"pendentes": 0, "prontos": 1})
        r2 = importador.lancar_nota(cur, id_nota, eu, pode_retroativo=True, parcial=True)
        checar("o botão da nota lança o que ficou pronto", r2["itens_lancados"] == 1, r2)
        cur.execute("ROLLBACK TO SAVEPOINT sem_lancar")

        # quem lança: vincular já põe no estoque, com a data da nota
        lanca = SimpleNamespace(id_usuario=eu, pode=lambda chave: True)
        importador.vincular_item(cur, it_b["id"], pb, None, eu, False)
        frase = rota._lancar_o_que_entrou(cur, lanca, item_b)
        checar("com compras.lancar: o vínculo já lança", "já entrou no estoque" in frase, frase)
        cur.execute("""SELECT id_produto, quantidade, data_movimento FROM estoque_movimentos
                        WHERE origem_tipo = 'NOTA' AND origem_id = %s ORDER BY id""", (id_nota,))
        movs = [dict(x) for x in cur.fetchall()]
        checar("o item entrou com a DATA da nota",
               len(movs) == 2 and movs[1]["id_produto"] == pb and str(movs[1]["data_movimento"])[:10] == "2026-12-15",
               movs)
        checar("nada mais falta", importador.falta_lancar(cur, id_nota) == {"pendentes": 0, "prontos": 0})
        e = recusa(lambda: rota._item_de_nota_aberta(cur, it_b["id"]))
        checar("depois de lançado, o item tardio também não se reponta", e is not None and e.status_code == 409)

        # lançamento tardio recusado (produto sem unidade): o vínculo fica, a recusa vira frase
        cur.execute("SAVEPOINT sem_unidade")
        importador.estornar_lancamento(cur, id_nota, eu)
        cur.execute("UPDATE nota_itens SET id_produto = NULL WHERE id = %s", (it_b["id"],))
        importador.calcular_nota(cur, id_nota)
        importador.lancar_nota(cur, id_nota, eu, pode_retroativo=True, parcial=True)
        cur.execute("UPDATE produtos SET um_estoque = NULL, status = 'RASCUNHO' WHERE id = %s", (pb,))
        importador.vincular_item(cur, it_b["id"], pb, None, eu, False)
        frase = rota._lancar_o_que_entrou(cur, lanca, rota._item_de_nota_aberta(cur, it_b["id"]))
        cur.execute("SELECT id_produto FROM nota_itens WHERE id = %s", (it_b["id"],))
        checar("recusa no lançamento tardio: o vínculo fica e a frase explica",
               "Ainda não entrou" in frase and cur.fetchone()["id_produto"] == pb, frase)
        cur.execute("ROLLBACK TO SAVEPOINT sem_unidade")

        # estorno desfaz tudo
        n = importador.estornar_lancamento(cur, id_nota, eu)
        checar("o estorno desfaz os dois movimentos (o tardio também)", n == 2, n)
        cur.execute("SELECT count(*) n FROM nota_itens WHERE id_nota = %s AND lancado_em IS NOT NULL", (id_nota,))
        checar("o estorno limpa as marcas dos itens", cur.fetchone()["n"] == 0)
        cur.execute("UPDATE nota_itens SET id_produto = NULL WHERE id = %s", (it_b["id"],))
        importador.calcular_nota(cur, id_nota)
        cur.execute("SELECT status FROM notas_entrada WHERE id = %s", (id_nota,))
        checar("com pendente de novo, a nota é IMPORTADA", cur.fetchone()["status"] == "IMPORTADA")
        r3 = importador.lancar_nota(cur, id_nota, eu, pode_retroativo=True, parcial=True)
        checar("depois do estorno, lança em parte de novo", r3["itens_lancados"] == 1 and Decimal(str(r3["valor"])) > 0, r3)
    finally:
        conn.rollback()

print(f"\n{ok} ok, {len(falhas)} falha(s)")
sys.exit(1 if falhas else 0)
