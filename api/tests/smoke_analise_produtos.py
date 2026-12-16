"""Vendas ▸ Análise por produto (1.4.02, 16/12/2026): comparar, curva ABC, grade e a evolução de um produto.

Numa loja criada aqui, com vendas inventadas, numa transação DESFEITA no fim: nada fica na base.
    python tests/smoke_analise_produtos.py
"""
import os
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from psycopg2.extras import RealDictCursor  # noqa: E402

from database import get_conn, init_pool  # noqa: E402
from services import analise_produtos as ap  # noqa: E402

falhas = 0


def checar(nome, condicao, detalhe=""):
    global falhas
    print(("ok   " if condicao else "FALHA ") + nome + (f" — {detalhe}" if detalhe and not condicao else ""))
    if not condicao:
        falhas += 1


init_pool()
with get_conn() as conn:
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cur.execute("INSERT INTO unidades (nome) VALUES ('Loja análise') RETURNING id")
        U = cur.fetchone()["id"]
        cur.execute("SELECT id FROM produtos WHERE ativo ORDER BY id LIMIT 4")
        p1, p2, p3, p4 = [r["id"] for r in cur.fetchall()]

        def vender(dia: date, itens, cancelada=False, desconto=0):
            cur.execute("""INSERT INTO vendas (id_unidade, data, hora, origem, valor_total, cancelada, desconto)
                           VALUES (%s, %s, '12:00', 'SMOKE_ANALISE', %s, %s, %s) RETURNING id""",
                        (U, dia, sum(v for _, _, v in itens), cancelada, desconto))
            v = cur.fetchone()["id"]
            for prod, q, valor in itens:
                if isinstance(prod, str):
                    cur.execute("""INSERT INTO venda_itens (id_venda, codigo_pdv, descricao_pdv, quantidade,
                                       valor_unitario, valor_total) VALUES (%s, %s, %s, %s, %s, %s)""",
                                (v, prod, "PRATO SEM CADASTRO", q, valor / q, valor))
                else:
                    cur.execute("""INSERT INTO venda_itens (id_venda, id_produto, quantidade, valor_unitario, valor_total)
                                   VALUES (%s, %s, %s, %s, %s)""", (v, prod, q, valor / q, valor))

        # Novembro (B): p1 100, p2 50, p4 30 (p4 para de vender em dezembro).
        vender(date(2026, 11, 5), [(p1, 10, 100), (p2, 5, 50)])
        vender(date(2026, 11, 20), [(p4, 3, 30)])
        # Dezembro (A): p1 160, p2 30, p3 10 (novo), sem vínculo 'X9' 0,... e um cancelado que não conta.
        vender(date(2026, 12, 2), [(p1, 16, 160), (p2, 3, 30)], desconto=5)
        vender(date(2026, 12, 10), [(p3, 1, 10), ("X9", 2, 0.01)])
        vender(date(2026, 12, 11), [(p1, 99, 9999)], cancelada=True)
        # Dezembro do ano passado (para o "ano") e meses do meio (para a grade).
        vender(date(2025, 12, 3), [(p1, 4, 40)])
        for mes in range(1, 11):
            vender(date(2026, mes, 15), [(p1, mes, mes * 10)])

        c = ap.comparar(cur, [U], date(2026, 12, 1), date(2026, 12, 31), "anterior")
        por = {(p["id_produto"], p["codigo_pdv"]): p for p in c["produtos"]}
        checar("dezembro inteiro compara com novembro inteiro",
               (c["b"]["inicio"], c["b"]["fim"]) == (date(2026, 11, 1), date(2026, 11, 30)), str(c["b"]))
        checar("faturado A sem o cancelado (160+30+10+0,01)", abs(c["a"]["bruta"] - 200.01) < 0.001, str(c["a"]))
        checar("faturado B", c["b"]["bruta"] == 180, str(c["b"]))
        checar("cupons A não contam o cancelado", c["a"]["cupons"] == 2, str(c["a"]))
        checar("receita líquida A desconta o cupom (sem recorte)", abs(c["a"]["receita"] - 195.01) < 0.001)
        a1 = por[(p1, None)]
        checar("p1: 160 contra 100 = +60%", a1["a"]["receita"] == 160 and a1["b"]["receita"] == 100
               and a1["var_receita_pct"] == 60.0, str(a1))
        checar("p1: 1º nos dois, sem andar no ranking", a1["a"]["posicao"] == 1 and a1["dif_posicao"] == 0)
        checar("p1: participação ~80%", abs((a1["a"]["participacao_pct"] or 0) - 80.0) < 0.01, str(a1["a"]))
        checar("p1 é classe A (abre a curva)", a1["classe"] == "A")
        checar("p2 caiu (30 contra 50)", por[(p2, None)]["situacao"] == "caiu"
               and por[(p2, None)]["var_receita_pct"] == -40.0)
        # p1 fez 79,99% (160 de 200,01): ainda abaixo da linha, então p2 (o que cruza os 80%) também é A.
        checar("p2 é A (o que cruza os 80% ainda é A)", por[(p2, None)]["classe"] == "A", str(por[(p2, None)]["classe"]))
        checar("p3 é B (acumulado antes dele 94,99%)", por[(p3, None)]["classe"] == "B", str(por[(p3, None)]["classe"]))
        checar("p3 é novo", por[(p3, None)]["situacao"] == "novo" and por[(p3, None)]["var_receita_pct"] is None)
        checar("p4 parou, sem classe em A", por[(p4, None)]["situacao"] == "parou" and por[(p4, None)]["classe"] is None)
        checar("sem vínculo agrupa pelo código do PDV", (None, "X9") in por and por[(None, "X9")]["classe"] == "C")
        checar("contagem de novos e parados", (c["novos"], c["parados"]) == (2, 1), f"{c['novos']} {c['parados']}")
        checar("as classes somam todos os vendidos em A", sum(k["produtos"] for k in c["classes"]) == c["a"]["produtos"])

        c2 = ap.comparar(cur, [U], date(2026, 12, 1), date(2026, 12, 31), "ano")
        checar("contra dezembro do ano passado", c2["b"]["bruta"] == 40 and c2["b"]["inicio"] == date(2025, 12, 1))
        c3 = ap.comparar(cur, [U], date(2026, 12, 1), date(2026, 12, 10), "anterior")
        checar("mês em andamento: o mesmo trecho do mês anterior",
               (c3["b"]["inicio"], c3["b"]["fim"]) == (date(2026, 11, 1), date(2026, 11, 10)), str(c3["b"]))
        c4 = ap.comparar(cur, [U], date(2026, 12, 1), date(2026, 12, 31), "livre", date(2026, 10, 1), date(2026, 10, 31))
        checar("livre: outubro", c4["b"]["bruta"] == 100, str(c4["b"]))
        cur.execute("SELECT id_categoria FROM produtos WHERE id = %s", (p1,))
        cat1 = cur.fetchone()["id_categoria"]
        if cat1:
            c5 = ap.comparar(cur, [U], date(2026, 12, 1), date(2026, 12, 31), "anterior", categorias=[cat1])
            checar("recorte por categoria só traz a categoria", all(p["id_produto"] for p in c5["produtos"])
                   and c5["recorte"])

        g = ap.grade(cur, [U], date(2026, 12, 10), "mes", 12, "receita")
        linha = next(x for x in g["produtos"] if x["id_produto"] == p1)
        checar("grade: 12 meses, de jan a dez", len(g["periodos"]) == 12 and g["periodos"][0]["inicio"] == date(2026, 1, 1))
        checar("grade: dezembro parcial", g["parcial"])
        checar("grade: p1 em março = 30", linha["valores"][2] == 30, str(linha["valores"]))
        checar("grade: p1 em novembro = 100 e dezembro (até 10) = 160", linha["valores"][10:] == [100.0, 160.0])
        checar("grade: média só dos 11 completos", abs(linha["media"] - (550 + 100) / 11) < 0.01, str(linha["media"]))
        # Tendência: (set+out+nov)/3 = (90+100+100)/3 contra (jun+jul+ago)/3 = (60+70+80)/3.
        checar("grade: tendência pelos completos", linha["tendencia_pct"] == round((290 / 210 - 1) * 100, 1),
               str(linha["tendencia_pct"]))
        gq = ap.grade(cur, [U], date(2026, 12, 31), "semana", 4, "quantidade")
        checar("grade por semana começa na segunda", all(p["inicio"].weekday() == 0 for p in gq["periodos"]))

        e = ap.produto(cur, [U], date(2026, 12, 31), id_produto=p1)
        checar("evolução: 12 meses", len(e["meses"]) == 12 and e["meses"][-1]["mes"] == date(2026, 12, 1))
        checar("evolução: dezembro contra dezembro (160 × 40)",
               e["meses"][-1]["atual"]["receita"] == 160 and e["meses"][-1]["ano_anterior"]["receita"] == 40)
        checar("evolução: 13 semanas", len(e["semanas"]) == 13)
        checar("evolução: participação nos 12 meses", e["doze_meses"]["participacao_pct"] is not None)
        e2 = ap.produto(cur, [U], date(2026, 12, 31), codigo_pdv="X9")
        checar("evolução do item sem vínculo", e2["meses"][-1]["atual"]["quantidade"] == 2, str(e2["meses"][-1]))
        # O histórico que começa no MEIO de um mês (como o do ar, em agosto de 2026): os meses antes e o próprio mês
        # do começo ficam fora da média e da tendência.
        cur.execute("INSERT INTO unidades (nome) VALUES ('Loja histórico curto') RETURNING id")
        U2 = cur.fetchone()["id"]
        for dia, valor in ((date(2026, 8, 20), 50), (date(2026, 9, 10), 100), (date(2026, 10, 10), 100),
                           (date(2026, 11, 10), 100)):
            cur.execute("""INSERT INTO vendas (id_unidade, data, hora, origem, valor_total)
                           VALUES (%s, %s, '12:00', 'SMOKE_ANALISE', %s) RETURNING id""", (U2, dia, valor))
            cur.execute("""INSERT INTO venda_itens (id_venda, id_produto, quantidade, valor_unitario, valor_total)
                           VALUES (%s, %s, 1, %s, %s)""", (cur.fetchone()["id"], p1, valor, valor))
        g2 = ap.grade(cur, [U2], date(2026, 12, 10), "mes", 12, "receita")
        l2 = g2["produtos"][0]
        checar("histórico curto: só set, out e nov na conta", g2["periodos_na_conta"] == 3, str(g2["periodos_na_conta"]))
        checar("histórico curto: média 100 (não dilui com os meses vazios)", l2["media"] == 100, str(l2["media"]))
        checar("histórico curto: sem tendência (faltam 6 meses inteiros)", l2["tendencia_pct"] is None, str(l2))
    finally:
        conn.rollback()

print(f"\n{'TUDO CERTO' if not falhas else f'{falhas} FALHA(S)'}")
sys.exit(1 if falhas else 0)
