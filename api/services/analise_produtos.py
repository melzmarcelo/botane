"""Vendas ▸ Análise por produto — a venda de cada produto entre períodos (1.4.02, 16/12/2026, pedido do dono).

Dono: *"uma tela onde podemos consultar um totalizador de vendas por produto, quanto ele representa no período, uma
análise entre períodos do ano, meses, semana — uma análise gerencial da venda completa, produto a produto"*.

O Painel de vendas já dizia quanto cada produto vendeu NUM período e comparava só o TOTAL com o anterior. Aqui:

1. `comparar` — cada produto em dois períodos (A e B): quantidade, faturado, participação, posição, variação, a
   classe ABC em A e a situação (novo, parou, subiu, caiu).
2. `grade` — produto × os últimos N meses (ou semanas): total, média e tendência.
3. A curva ABC e os novos/parados saem da MESMA resposta de `comparar` (a tela só filtra).
4. `produto` — a evolução de UM produto: 24 meses (este ano contra o anterior) e as últimas 13 semanas.

As regras são as do Painel (`painel_vendas`), e pelo mesmo motivo:
* ⚠️ **Por produto, a receita é a BRUTA dos itens.** O desconto é do cupom, não de um item; reparti-lo seria
  inventar. A participação é sobre a bruta de todos os itens do período, então as linhas somam 100%.
* ⚠️ Cupom cancelado e consumo interno ficam de fora.
* ⚠️ Item sem vínculo agrupa pelo CÓDIGO do PDV, não num "Sem vínculo" só (dez pratos sem cadastro não são um).
* ⚠️ Percentual sobre base zero vem nulo, nunca "+∞%".
"""

import calendar
from datetime import date, timedelta
from decimal import Decimal

from fastapi import HTTPException

from services import painel_vendas

COMPARAR_COM = {"anterior": "o período anterior", "ano": "o mesmo período do ano anterior", "livre": "outro período"}
# Limites da curva ABC: A até 80% do faturado acumulado, B até 95%, C o resto (a regra de sempre).
LIMITE_A, LIMITE_B = Decimal(80), Decimal(95)

_SEM_VINCULO = "CASE WHEN vi.id_produto IS NULL THEN coalesce(vi.codigo_pdv, vi.descricao_pdv) END"
_BASE = """
  FROM vendas v
  JOIN venda_itens vi ON vi.id_venda = v.id
  LEFT JOIN produtos p ON p.id = vi.id_produto
  LEFT JOIN categorias c ON c.id = p.id_categoria
  LEFT JOIN setores s ON s.id = p.id_setor
 WHERE v.id_unidade = ANY(%(u)s) AND NOT v.cancelada AND NOT v.consumo_interno
"""
_NOME = """max(p.codigo) AS codigo,
           coalesce(max(p.nome), max(vi.descricao_pdv), max(vi.codigo_pdv), 'Sem vínculo') AS produto,
           max(c.nome) AS categoria, max(s.nome) AS setor"""


def _f(v) -> float:
    return float(v or 0)


def _pct(parte, todo) -> float | None:
    return round(float(parte) / float(todo) * 100, 2) if todo else None


def _variacao(agora, antes) -> float | None:
    return round((float(agora) / float(antes) - 1) * 100, 1) if antes else None


def _menos_um_ano(d: date) -> date:
    try:
        return d.replace(year=d.year - 1)
    except ValueError:  # 29/02
        return d.replace(year=d.year - 1, day=28)


def _fim_do_mes(d: date) -> date:
    return d.replace(day=calendar.monthrange(d.year, d.month)[1])


def periodo_b(a_ini: date, a_fim: date, comparar_com: str, b_ini: date | None = None,
              b_fim: date | None = None) -> tuple[date, date, str]:
    """O período com que A é comparado.

    🔑 "Anterior" respeita o formato do recorte: um MÊS inteiro compara com o mês inteiro anterior (31 contra 30 dias,
    e não "os 31 dias anteriores"), um ANO com o ano anterior; o resto, com o mesmo número de dias logo antes.
    """
    if comparar_com == "livre":
        if not b_ini or not b_fim:
            raise HTTPException(status_code=400, detail="Escolha as datas do período de comparação.")
        if b_fim < b_ini:
            raise HTTPException(status_code=400, detail="O fim do período de comparação vem antes do início.")
        return b_ini, b_fim, f"{b_ini:%d/%m/%Y} a {b_fim:%d/%m/%Y}"
    if comparar_com == "ano":
        return _menos_um_ano(a_ini), _menos_um_ano(a_fim), "o mesmo período do ano anterior"
    if a_ini.day == 1 and a_fim == _fim_do_mes(a_fim):
        meses = (a_fim.year - a_ini.year) * 12 + a_fim.month - a_ini.month + 1
        fim = a_ini - timedelta(days=1)
        ini = fim.replace(day=1)
        for _ in range(meses - 1):
            ini = (ini - timedelta(days=1)).replace(day=1)
        rotulo = ("o ano anterior" if meses == 12 and a_ini.month == 1 else
                  "o mês anterior" if meses == 1 else f"os {meses} meses anteriores")
        return ini, fim, rotulo
    if a_ini.day == 1 and (a_ini.year, a_ini.month) == (a_fim.year, a_fim.month):
        # O mês em andamento (1 a 14/12) contra o MESMO trecho do mês anterior (1 a 14/11).
        ini = (a_ini - timedelta(days=1)).replace(day=1)
        return ini, min(ini.replace(day=min(a_fim.day, calendar.monthrange(ini.year, ini.month)[1])),
                        _fim_do_mes(ini)), "o mesmo trecho do mês anterior"
    n = (a_fim - a_ini).days + 1
    return a_ini - timedelta(days=n), a_ini - timedelta(days=1), (
        "a semana anterior" if n == 7 else "o dia anterior" if n == 1 else f"os {n} dias anteriores")


def _recorte(categorias, setores) -> tuple[str, dict]:
    return ("""AND (%(cats)s::int[] IS NULL OR p.id_categoria = ANY(%(cats)s))
               AND (%(sets)s::int[] IS NULL OR p.id_setor = ANY(%(sets)s))""",
            {"cats": categorias or None, "sets": setores or None})


def comparar(cur, lojas: list[int], a_ini: date, a_fim: date, comparar_com: str = "anterior",
             b_ini: date | None = None, b_fim: date | None = None,
             categorias: list[int] | None = None, setores: list[int] | None = None) -> dict:
    """Cada produto em A e em B, com a curva ABC de A. TODOS os produtos: a tela pagina e filtra."""
    b_ini, b_fim, rotulo = periodo_b(a_ini, a_fim, comparar_com, b_ini, b_fim)
    filtro, par = _recorte(categorias, setores)
    cur.execute(
        f"""SELECT vi.id_produto, {_SEM_VINCULO} AS codigo_pdv, {_NOME},
                   coalesce(sum(vi.quantidade) FILTER (WHERE v.data BETWEEN %(ai)s AND %(af)s), 0) AS qa,
                   coalesce(sum(vi.valor_total) FILTER (WHERE v.data BETWEEN %(ai)s AND %(af)s), 0) AS ra,
                   count(DISTINCT v.id) FILTER (WHERE v.data BETWEEN %(ai)s AND %(af)s) AS ca,
                   coalesce(sum(vi.quantidade) FILTER (WHERE v.data BETWEEN %(bi)s AND %(bf)s), 0) AS qb,
                   coalesce(sum(vi.valor_total) FILTER (WHERE v.data BETWEEN %(bi)s AND %(bf)s), 0) AS rb,
                   count(DISTINCT v.id) FILTER (WHERE v.data BETWEEN %(bi)s AND %(bf)s) AS cb
              {_BASE}
               AND (v.data BETWEEN %(ai)s AND %(af)s OR v.data BETWEEN %(bi)s AND %(bf)s)
               {filtro}
             GROUP BY vi.id_produto, {_SEM_VINCULO}""",
        {**par, "u": lojas, "ai": a_ini, "af": a_fim, "bi": b_ini, "bf": b_fim})
    linhas = [dict(r) for r in cur.fetchall()]
    total_a = sum(Decimal(l["ra"]) for l in linhas)
    total_b = sum(Decimal(l["rb"]) for l in linhas)

    def posicoes(chave: str) -> dict[int, int]:
        vendidos = sorted((l for l in linhas if Decimal(l[chave]) > 0), key=lambda l: -Decimal(l[chave]))
        return {id(l): k + 1 for k, l in enumerate(vendidos)}

    pos_a, pos_b = posicoes("ra"), posicoes("rb")
    # A curva ABC em A: acumulado ANTES do produto abaixo de 80% → A (o produto que cruza a linha ainda é A).
    classe: dict[int, str] = {}
    acumulado = Decimal(0)
    for l in sorted((l for l in linhas if Decimal(l["ra"]) > 0), key=lambda l: -Decimal(l["ra"])):
        antes = acumulado / total_a * 100 if total_a else Decimal(0)
        classe[id(l)] = "A" if antes < LIMITE_A else "B" if antes < LIMITE_B else "C"
        acumulado += Decimal(l["ra"])

    produtos = []
    for l in linhas:
        ra, rb, qa, qb = Decimal(l["ra"]), Decimal(l["rb"]), Decimal(l["qa"]), Decimal(l["qb"])
        situacao = ("novo" if ra > 0 and rb == 0 else "parou" if ra == 0 and rb > 0
                    else "subiu" if ra > rb else "caiu" if ra < rb else "igual")
        pa, pb = pos_a.get(id(l)), pos_b.get(id(l))
        produtos.append({
            "id_produto": l["id_produto"], "codigo_pdv": l["codigo_pdv"],
            "codigo": l["codigo"] or l["codigo_pdv"], "produto": l["produto"],
            "categoria": l["categoria"], "setor": l["setor"],
            "a": {"quantidade": _f(qa), "receita": _f(ra), "cupons": l["ca"],
                  "preco_medio": _f(ra / qa) if qa else None, "participacao_pct": _pct(ra, total_a), "posicao": pa},
            "b": {"quantidade": _f(qb), "receita": _f(rb), "cupons": l["cb"],
                  "preco_medio": _f(rb / qb) if qb else None, "participacao_pct": _pct(rb, total_b), "posicao": pb},
            "var_receita_pct": _variacao(ra, rb), "var_quantidade_pct": _variacao(qa, qb),
            "dif_receita": _f(ra - rb), "dif_quantidade": _f(qa - qb),
            # Positivo = subiu no ranking (era 10º, ficou 4º → +6).
            "dif_posicao": (pb - pa) if pa and pb else None,
            "classe": classe.get(id(l)), "situacao": situacao,
        })
    produtos.sort(key=lambda x: (-x["a"]["receita"], -x["b"]["receita"]))

    # Os cupons e a receita LÍQUIDA do período (sem recorte), pela conta do Painel — o cabeçalho bate com ele.
    ta = painel_vendas._totais(cur, lojas, a_ini, a_fim, filtro, par, bool(categorias or setores))
    tb = painel_vendas._totais(cur, lojas, b_ini, b_fim, filtro, par, bool(categorias or setores))

    def resumo_classe(c: str) -> dict:
        lista = [p for p in produtos if p["classe"] == c]
        receita = sum(Decimal(str(p["a"]["receita"])) for p in lista)
        return {"classe": c, "produtos": len(lista), "receita": _f(receita), "participacao_pct": _pct(receita, total_a)}

    return {
        "lojas": lojas, "recorte": bool(categorias or setores),
        "a": {"inicio": a_ini, "fim": a_fim, "bruta": _f(total_a), "cupons": ta["cupons"], "dias": ta["dias"],
              "receita": ta["receita"], "produtos": sum(1 for p in produtos if p["a"]["receita"] > 0)},
        "b": {"inicio": b_ini, "fim": b_fim, "rotulo": rotulo, "bruta": _f(total_b), "cupons": tb["cupons"],
              "dias": tb["dias"], "receita": tb["receita"],
              "produtos": sum(1 for p in produtos if p["b"]["receita"] > 0)},
        "var_bruta_pct": _variacao(total_a, total_b),
        "classes": [resumo_classe(c) for c in "ABC"],
        "novos": sum(1 for p in produtos if p["situacao"] == "novo"),
        "parados": sum(1 for p in produtos if p["situacao"] == "parou"),
        "produtos": produtos,
    }


def _passos(fim: date, agrupar: str, n: int) -> list[tuple[date, date]]:
    """Os N períodos (mês ou semana de segunda a domingo) que terminam no que contém `fim`."""
    saida = []
    if agrupar == "semana":
        ini = fim - timedelta(days=fim.weekday())
        for _ in range(n):
            saida.append((ini, ini + timedelta(days=6)))
            ini -= timedelta(days=7)
    else:
        ini = fim.replace(day=1)
        for _ in range(n):
            saida.append((ini, _fim_do_mes(ini)))
            ini = (ini - timedelta(days=1)).replace(day=1)
    return list(reversed(saida))


def grade(cur, lojas: list[int], fim: date, agrupar: str = "mes", periodos: int = 12, medida: str = "receita",
          categorias: list[int] | None = None, setores: list[int] | None = None, limite: int = 100) -> dict:
    """Produto × período. 🔑 O último período pode estar PELA METADE (o mês corrente): ele aparece, marcado, e fica fora
    da tendência — comparar 16 dias de dezembro com novembro inteiro diria que tudo caiu."""
    agrupar = "semana" if agrupar == "semana" else "mes"
    medida = "quantidade" if medida == "quantidade" else "receita"
    passos = _passos(fim, agrupar, max(2, min(periodos, 36 if agrupar == "mes" else 104)))
    inicio = passos[0][0]
    parcial = passos[-1][1] > fim
    filtro, par = _recorte(categorias, setores)
    trunc = "date_trunc('week', v.data)::date" if agrupar == "semana" else "date_trunc('month', v.data)::date"
    cur.execute(
        f"""SELECT vi.id_produto, {_SEM_VINCULO} AS codigo_pdv, {trunc} AS periodo, {_NOME},
                   sum(vi.quantidade) AS quantidade, sum(vi.valor_total) AS receita
              {_BASE} AND v.data BETWEEN %(i)s AND %(f)s {filtro}
             GROUP BY vi.id_produto, {_SEM_VINCULO}, {trunc}""",
        {**par, "u": lojas, "i": inicio, "f": fim})
    por_produto: dict[tuple, dict] = {}
    totais_periodo = {p[0]: Decimal(0) for p in passos}
    for r in cur.fetchall():
        chave = (r["id_produto"], r["codigo_pdv"])
        linha = por_produto.setdefault(chave, {
            "id_produto": r["id_produto"], "codigo_pdv": r["codigo_pdv"], "codigo": r["codigo"] or r["codigo_pdv"],
            "produto": r["produto"], "categoria": r["categoria"], "setor": r["setor"], "valores": {}})
        v = Decimal(r[medida] or 0)
        linha["valores"][r["periodo"]] = v
        totais_periodo[r["periodo"]] = totais_periodo.get(r["periodo"], Decimal(0)) + v
    completos = [p[0] for p in passos[:-1]] if parcial else [p[0] for p in passos]
    # 🔑 (1.4.03) Só os períodos INTEIROS desde a primeira venda da loja contam na média e na tendência. O histórico
    # no ar começa em agosto de 2026, pela metade: sem isto, set–nov contra jun–ago (vazios) dava +590% em tudo.
    cur.execute("SELECT min(data) AS d FROM vendas WHERE id_unidade = ANY(%s) AND NOT cancelada "
                "AND NOT consumo_interno", (lojas,))
    primeira = (cur.fetchone() or {}).get("d")
    completos = [p for p in completos if primeira and p >= primeira]
    linhas = []
    for l in por_produto.values():
        valores = [l["valores"].get(p[0], Decimal(0)) for p in passos]
        total = sum(valores)
        base = [l["valores"].get(p, Decimal(0)) for p in completos]
        media = sum(base) / len(base) if base else Decimal(0)
        # Tendência: a média dos 3 últimos períodos COMPLETOS contra a dos 3 antes deles.
        tendencia = None
        if len(base) >= 6:
            recentes, anteriores = sum(base[-3:]) / 3, sum(base[-6:-3]) / 3
            tendencia = _variacao(recentes, anteriores)
        linhas.append({k: l[k] for k in ("id_produto", "codigo_pdv", "codigo", "produto", "categoria", "setor")}
                      | {"valores": [_f(v) for v in valores], "total": _f(total), "media": _f(media),
                         "tendencia_pct": tendencia,
                         "periodos_com_venda": sum(1 for v in base if v > 0)})
    linhas.sort(key=lambda x: -x["total"])
    return {
        "lojas": lojas, "agrupar": agrupar, "medida": medida, "fim": fim, "parcial": parcial,
        "primeira_venda": primeira, "periodos_na_conta": len(completos),
        "periodos": [{"inicio": a, "fim": b} for a, b in passos],
        "totais": [_f(totais_periodo.get(p[0], 0)) for p in passos],
        "total_geral": _f(sum(totais_periodo.values())),
        "produtos_total": len(linhas), "produtos": linhas[:limite],
    }


def produto(cur, lojas: list[int], fim: date, id_produto: int | None = None, codigo_pdv: str | None = None) -> dict:
    """A evolução de UM produto: os 12 meses até `fim` contra os 12 anteriores, e as últimas 13 semanas."""
    if not id_produto and not codigo_pdv:
        raise HTTPException(status_code=400, detail="Diga o produto.")
    quem = ("vi.id_produto = %(p)s" if id_produto
            else "vi.id_produto IS NULL AND coalesce(vi.codigo_pdv, vi.descricao_pdv) = %(p)s")
    meses = _passos(fim, "mes", 24)
    semanas = _passos(fim, "semana", 13)
    base = {"u": lojas, "p": id_produto or codigo_pdv}

    def por(trunc: str, inicio: date) -> dict[date, dict]:
        cur.execute(
            f"""SELECT {trunc} AS periodo, sum(vi.quantidade) AS quantidade, sum(vi.valor_total) AS receita,
                       count(DISTINCT v.id) AS cupons
                  {_BASE} AND v.data BETWEEN %(i)s AND %(f)s AND {quem}
                 GROUP BY 1""", {**base, "i": inicio, "f": fim})
        return {r["periodo"]: r for r in cur.fetchall()}

    m = por("date_trunc('month', v.data)::date", meses[0][0])
    s = por("date_trunc('week', v.data)::date", semanas[0][0])
    cur.execute(f"""SELECT {_NOME} {_BASE} AND {quem} AND v.data BETWEEN %(i)s AND %(f)s""",
                {**base, "i": meses[0][0], "f": fim})
    nome = dict(cur.fetchone() or {})
    if not nome.get("produto") or (nome["produto"] == "Sem vínculo" and not m):
        if id_produto:
            cur.execute("""SELECT p.codigo, p.nome AS produto, c.nome AS categoria, s.nome AS setor FROM produtos p
                             LEFT JOIN categorias c ON c.id = p.id_categoria LEFT JOIN setores s ON s.id = p.id_setor
                            WHERE p.id = %s""", (id_produto,))
            nome = dict(cur.fetchone() or {}) or nome

    def ponto(r) -> dict:
        q, v = Decimal((r or {}).get("quantidade") or 0), Decimal((r or {}).get("receita") or 0)
        return {"quantidade": _f(q), "receita": _f(v), "cupons": (r or {}).get("cupons") or 0,
                "preco_medio": _f(v / q) if q else None}

    linhas_mes = []
    for (ini, _f_), (ini_ant, _) in zip(meses[12:], meses[:12]):
        atual, anterior = ponto(m.get(ini)), ponto(m.get(ini_ant))
        linhas_mes.append({"mes": ini, "atual": atual, "ano_anterior": anterior,
                           "var_receita_pct": _variacao(atual["receita"], anterior["receita"])})
    doze = sum(Decimal(str(x["atual"]["receita"])) for x in linhas_mes)
    doze_ant = sum(Decimal(str(x["ano_anterior"]["receita"])) for x in linhas_mes)
    # A participação nos 12 meses: o faturado bruto dos itens da(s) loja(s) no mesmo intervalo.
    cur.execute(f"""SELECT coalesce(sum(vi.valor_total), 0) AS t {_BASE} AND v.data BETWEEN %(i)s AND %(f)s""",
                {**base, "i": meses[12][0], "f": fim})
    total_loja = Decimal(cur.fetchone()["t"])
    return {
        "id_produto": id_produto, "codigo_pdv": codigo_pdv,
        "codigo": nome.get("codigo") or codigo_pdv, "produto": nome.get("produto") or codigo_pdv,
        "categoria": nome.get("categoria"), "setor": nome.get("setor"), "fim": fim,
        "parcial": meses[-1][1] > fim,
        "meses": linhas_mes,
        "semanas": [{"inicio": ini, **ponto(s.get(ini))} for ini, _ in semanas],
        "doze_meses": {"receita": _f(doze), "receita_ano_anterior": _f(doze_ant),
                       "var_receita_pct": _variacao(doze, doze_ant),
                       "quantidade": sum(x["atual"]["quantidade"] for x in linhas_mes),
                       "participacao_pct": _pct(doze, total_loja)},
    }
