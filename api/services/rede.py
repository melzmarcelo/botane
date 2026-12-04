"""A REDE: as lojas lado a lado, para quem responde por todas (04/12/2026).

🔑 Pedido do dono: *"quando mais de uma loja, podemos ter um menu Rede: a visão da rede que está no administrativo;
um de estoque, onde o gestor tem uma visão geral do estoque da rede — onde está cada produto, por loja (tenho 100
águas na matriz e 40 na filial, independente do local), algo bem gerencial; e um sobre as vendas, uma visão geral de
como está a rede como um todo."*

⚠️ **A mesma regra das telas de UMA loja, aplicada loja por loja** — como a Visão da rede faz com o CMV. As vendas
usam `painel_vendas._totais` (sem cancelado nem consumo interno, desconto descontado); o estoque, o saldo de
`estoque_saldos` somado por loja, sem o local. Uma segunda conta divergiria da tela da loja no primeiro caso de borda.
⚠️ **Só as lojas que a pessoa enxerga**: o total é o dela, nunca um consolidado que ela não pode ver.
"""

from datetime import date, timedelta
from decimal import Decimal

from services import painel_vendas


def lojas_que_ve(cur, ctx) -> list[dict]:
    cur.execute("SELECT id, nome, apelido, matriz FROM unidades WHERE ativo ORDER BY matriz DESC, id")
    return [{"id": r["id"], "loja": r["apelido"] or r["nome"], "matriz": r["matriz"]}
            for r in cur.fetchall() if ctx.ve_unidade(r["id"])]


def _f(v) -> float:
    return float(v or 0)


def resumo_do_estoque(cur, lojas: list[dict], ve_custo: bool) -> dict:
    """Os números de cada loja: valor do estoque, produtos com saldo, negativos e abaixo do mínimo.

    🔑 "Abaixo do mínimo" é pelo total DA LOJA (o mínimo do produto vale por loja): a filial com 2 de 10 está abaixo
    mesmo que a matriz tenha 50. É a pergunta de quem abastece a rede.
    """
    ids = [l["id"] for l in lojas]
    cur.execute(
        """WITH por_loja AS (
               SELECT s.id_unidade, s.id_produto, sum(s.quantidade) AS q, sum(s.quantidade * s.custo_medio) AS v
                 FROM estoque_saldos s JOIN produtos p ON p.id = s.id_produto AND p.ativo
                WHERE s.id_unidade = ANY(%s)
                GROUP BY 1, 2)
           SELECT pl.id_unidade,
                  coalesce(sum(pl.v), 0) AS valor,
                  count(*) FILTER (WHERE pl.q > 0) AS com_saldo,
                  count(*) FILTER (WHERE pl.q < 0) AS negativos,
                  count(*) FILTER (WHERE p.estoque_minimo IS NOT NULL AND pl.q < p.estoque_minimo) AS abaixo_do_minimo
             FROM por_loja pl JOIN produtos p ON p.id = pl.id_produto
            GROUP BY pl.id_unidade""", (ids,))
    por = {r["id_unidade"]: r for r in cur.fetchall()}
    linhas = []
    for l in lojas:
        r = por.get(l["id"]) or {}
        linhas.append({**l, "valor": round(_f(r.get("valor")), 2) if ve_custo else None,
                       "com_saldo": r.get("com_saldo", 0), "negativos": r.get("negativos", 0),
                       "abaixo_do_minimo": r.get("abaixo_do_minimo", 0)})
    total = sum(x["valor"] or 0 for x in linhas) if ve_custo else None
    for x in linhas:
        x["participacao_pct"] = (round(100 * x["valor"] / total, 1) if ve_custo and total else None)
    # Os produtos que existem numa loja e faltam noutra (saldo zero ou negativo onde a outra tem) — o que a rede
    # pode resolver com uma transferência antes de comprar.
    cur.execute(
        """WITH por_loja AS (
               SELECT s.id_unidade, s.id_produto, sum(s.quantidade) AS q
                 FROM estoque_saldos s JOIN produtos p ON p.id = s.id_produto AND p.ativo AND p.controla_estoque
                WHERE s.id_unidade = ANY(%s) GROUP BY 1, 2)
           SELECT count(DISTINCT a.id_produto) AS n
             FROM por_loja a JOIN por_loja b ON b.id_produto = a.id_produto AND b.id_unidade <> a.id_unidade
            WHERE a.q <= 0 AND b.q > 0""", (ids,))
    desequilibrados = cur.fetchone()["n"] if len(ids) > 1 else 0
    return {"lojas": linhas, "valor_total": round(total, 2) if total is not None else None,
            "falta_numa_sobra_noutra": desequilibrados}


def _periodo_anterior(inicio: date, fim: date) -> tuple[date, date]:
    n = (fim - inicio).days + 1
    return inicio - timedelta(days=n), inicio - timedelta(days=1)


def vendas(cur, lojas: list[dict], inicio: date, fim: date) -> dict:
    """As vendas de cada loja no período, com a comparação, a série por dia e os produtos que mais vendem na rede."""
    ant_i, ant_f = _periodo_anterior(inicio, fim)
    sem = ("", {}, False)
    linhas = []
    for l in lojas:
        agora = painel_vendas._totais(cur, l["id"], inicio, fim, sem[0], sem[1], sem[2])
        antes = painel_vendas._totais(cur, l["id"], ant_i, ant_f, sem[0], sem[1], sem[2])
        variacao = (round(100 * (agora["receita"] - antes["receita"]) / antes["receita"], 1)
                    if antes["receita"] else None)
        linhas.append({**l, **agora, "receita_anterior": antes["receita"], "variacao_pct": variacao})
    total = sum(x["receita"] for x in linhas)
    cupons = sum(x["cupons"] for x in linhas)
    for x in linhas:
        x["participacao_pct"] = round(100 * x["receita"] / total, 1) if total else None
    total_antes = sum(x["receita_anterior"] for x in linhas)

    ids = [l["id"] for l in lojas]
    # A série por dia, por loja (o valor dos itens menos o desconto do cupom, como `_totais`).
    cur.execute(
        """SELECT v.data, v.id_unidade,
                  coalesce(sum(vi.valor_total), 0) AS bruta
             FROM vendas v JOIN venda_itens vi ON vi.id_venda = v.id
            WHERE v.id_unidade = ANY(%s) AND v.data BETWEEN %s AND %s
              AND NOT v.cancelada AND NOT v.consumo_interno
            GROUP BY 1, 2""", (ids, inicio, fim))
    brutas = {(r["data"], r["id_unidade"]): Decimal(r["bruta"]) for r in cur.fetchall()}
    cur.execute(
        """SELECT data, id_unidade, coalesce(sum(desconto), 0) AS d FROM vendas
            WHERE id_unidade = ANY(%s) AND data BETWEEN %s AND %s AND NOT cancelada AND NOT consumo_interno
            GROUP BY 1, 2""", (ids, inicio, fim))
    descontos = {(r["data"], r["id_unidade"]): Decimal(r["d"]) for r in cur.fetchall()}
    serie = []
    dia = inicio
    while dia <= fim:
        serie.append({"data": dia, "por_loja": {str(i): _f(brutas.get((dia, i), 0) - descontos.get((dia, i), 0))
                                                for i in ids}})
        dia += timedelta(days=1)

    cur.execute(
        """SELECT vi.id_produto, coalesce(p.nome, vi.descricao_pdv) AS produto, v.id_unidade,
                  sum(vi.quantidade) AS quantidade, sum(vi.valor_total) AS receita
             FROM vendas v JOIN venda_itens vi ON vi.id_venda = v.id
             LEFT JOIN produtos p ON p.id = vi.id_produto
            WHERE v.id_unidade = ANY(%s) AND v.data BETWEEN %s AND %s
              AND NOT v.cancelada AND NOT v.consumo_interno
            GROUP BY 1, 2, 3""", (ids, inicio, fim))
    produtos: dict[str, dict] = {}
    for r in cur.fetchall():
        chave = str(r["id_produto"] or r["produto"])
        p = produtos.setdefault(chave, {"id_produto": r["id_produto"], "produto": r["produto"], "receita": 0.0,
                                        "quantidade": 0.0, "por_loja": {}})
        p["receita"] += _f(r["receita"])
        p["quantidade"] += _f(r["quantidade"])
        p["por_loja"][str(r["id_unidade"])] = {"receita": _f(r["receita"]), "quantidade": _f(r["quantidade"])}
    mais = sorted(produtos.values(), key=lambda x: -x["receita"])[:15]
    return {"inicio": inicio, "fim": fim, "anterior": {"inicio": ant_i, "fim": ant_f},
            "lojas": linhas,
            "rede": {"receita": round(total, 2), "cupons": cupons,
                     "ticket_medio": round(total / cupons, 2) if cupons else None,
                     "receita_anterior": round(total_antes, 2),
                     "variacao_pct": round(100 * (total - total_antes) / total_antes, 1) if total_antes else None},
            "serie": serie, "mais_vendidos": mais}
