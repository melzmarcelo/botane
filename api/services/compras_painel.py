"""Painel de compras — começa pelas variações de preço de compra (10/12/2026, pedido do dono).

*"hoje so temos o que o custo subiu dentro do CMV, que acompanha a configuração de periodo, podemos ter um painel
dentro do compras e podemos inicar com esta informação. um filtro de periodo, conforme o padrão. por produto,
fornecedor, categoria. e apresentar as variações de preço de compra"*.

🔑 **O preço de comparação é o da compra ANTERIOR ao período**, não o primeiro dentro dele. O "O que subiu de preço" do
CMV (`relatorios.evolucao_de_preco`) compara o primeiro com o último DENTRO do período, e por isso só enxerga o insumo
comprado duas vezes no mês — o que a casa compra uma vez por mês nunca aparecia. Aqui: "antes" é a última compra
antes do início (ou a primeira do período, quando não há anterior), "último" é a última do período.

🔑 **A base é o custo de aquisição** (`custo_aquisicao_unitario`: frete rateado, desconto abatido) na unidade de
estoque — o número que vira CMV, como no relatório do CMV. Só notas LANÇADAS e itens com produto.

🔑 **Impacto = (último − antes) × quantidade comprada no período**: transforma o percentual em reais. É a ordem padrão,
porque 60% num item de trimestre importa menos que 8% num de toda semana.

⚠️ Por FORNECEDOR, a variação é do par produto×fornecedor (o preço daquele fornecedor contra ele mesmo); trocar de
fornecedor não vira "aumento" de ninguém. Por PRODUTO e por CATEGORIA, é o preço do produto, de quem quer que seja.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date
from decimal import Decimal

from services.custos import dec

INICIO_DE_TUDO = date(2000, 1, 1)
AGRUPAMENTOS = ("produto", "fornecedor", "categoria")
ZERO = Decimal(0)

_ITENS = """
    SELECT ni.id_produto, p.codigo, p.nome AS produto, p.um_estoque,
           p.id_categoria, coalesce(c.nome, 'Sem categoria') AS categoria,
           coalesce(n.id_fornecedor::text, 'nome:' || coalesce(n.nome_emitente, '')) AS chave_fornecedor,
           n.id_fornecedor,
           coalesce(f.nome, n.nome_emitente, 'Sem fornecedor') AS fornecedor,
           ni.custo_aquisicao_unitario AS preco,
           coalesce(ni.quantidade_convertida, ni.quantidade) AS qtd,
           coalesce(n.data_entrada, n.data_emissao) AS data,
           n.id AS id_nota, n.numero
      FROM nota_itens ni
      JOIN notas_entrada n ON n.id = ni.id_nota
      JOIN produtos p ON p.id = ni.id_produto
      LEFT JOIN categorias c ON c.id = p.id_categoria
      LEFT JOIN fornecedores f ON f.id = n.id_fornecedor
     WHERE n.id_unidade = %s AND n.status = 'LANCADA'
       AND ni.id_produto IS NOT NULL AND ni.custo_aquisicao_unitario > 0
"""


def _pct(novo: Decimal, velho: Decimal) -> float | None:
    return float((novo - velho) / velho * 100) if velho else None


def _f(v) -> float:
    return float(v or 0)


def _itens_do_periodo(cur, id_unidade: int, inicio: date, fim: date) -> list[dict]:
    cur.execute(_ITENS + " AND coalesce(n.data_entrada, n.data_emissao) BETWEEN %s AND %s"
                " ORDER BY coalesce(n.data_entrada, n.data_emissao), n.id, ni.id",
                (id_unidade, inicio, fim))
    return [dict(r) for r in cur.fetchall()]


def _anteriores(cur, id_unidade: int, inicio: date, ids: list[int]) -> list[dict]:
    """A última compra ANTES do período, de cada par produto×fornecedor dos produtos comprados nele."""
    if not ids or inicio <= INICIO_DE_TUDO:
        return []
    cur.execute(
        "SELECT DISTINCT ON (x.id_produto, x.chave_fornecedor) x.* FROM (" + _ITENS +
        " AND coalesce(n.data_entrada, n.data_emissao) < %s AND ni.id_produto = ANY(%s)) x"
        " ORDER BY x.id_produto, x.chave_fornecedor, x.data DESC, x.id_nota DESC",
        (id_unidade, inicio, ids))
    return [dict(r) for r in cur.fetchall()]


def _variacao(compras: list[dict], anterior: dict | None) -> dict:
    """A conta de uma série (já em ordem de data): antes, último, menor, maior, quantidade, valor e impacto."""
    precos = [dec(c["preco"]) for c in compras]
    qtd = sum((dec(c["qtd"]) for c in compras), ZERO)
    valor = sum((dec(c["qtd"]) * dec(c["preco"]) for c in compras), ZERO)
    base = anterior or compras[0]
    antes, ultimo = dec(base["preco"]), precos[-1]
    # Sem compra anterior e uma compra só no período, não há variação a medir.
    comparavel = anterior is not None or len(compras) >= 2
    return {
        "compras": len(compras),
        "quantidade": qtd,
        "valor": valor,
        "antes": antes if comparavel else None,
        "data_antes": base["data"] if comparavel else None,
        "antes_no_periodo": anterior is None,
        "ultimo": ultimo,
        "data_ultimo": compras[-1]["data"],
        "fornecedor_ultimo": compras[-1]["fornecedor"],
        "menor": min(precos),
        "maior": max(precos),
        "variacao_pct": _pct(ultimo, antes) if comparavel else None,
        "impacto": (ultimo - antes) * qtd if comparavel else ZERO,
        # Base do percentual ponderado dos grupos: quanto o volume teria custado ao preço de antes.
        "base_ponderada": antes * qtd if comparavel else ZERO,
    }


def _linha_produto(chave, compras: list[dict], anterior: dict | None) -> dict:
    c0 = compras[-1]
    v = _variacao(compras, anterior)
    return {
        "id_produto": c0["id_produto"], "codigo": c0["codigo"], "produto": c0["produto"],
        "um": c0["um_estoque"], "id_categoria": c0["id_categoria"], "categoria": c0["categoria"],
        "fornecedores": sorted({c["fornecedor"] for c in compras}),
        **v,
    }


def _serializar(linha: dict) -> dict:
    out = {}
    for k, v in linha.items():
        if k == "base_ponderada":
            continue
        out[k] = float(v) if isinstance(v, Decimal) else v
    return out


def painel(cur, id_unidade: int, inicio: date | None, fim: date | None, *, agrupar: str = "produto",
           id_categoria: int | None = None, fornecedor: str | None = None, busca: str | None = None,
           sentido: str = "todos", ordem: str = "impacto", limite: int = 200) -> dict:
    hoje = date.today()
    inicio = inicio or INICIO_DE_TUDO
    fim = fim or hoje
    if agrupar not in AGRUPAMENTOS:
        agrupar = "produto"

    todos = _itens_do_periodo(cur, id_unidade, inicio, fim)
    # As opções dos filtros saem do período inteiro, antes dos filtros — senão escolher um fornecedor esvaziaria a
    # lista de fornecedores.
    opcoes_categorias = sorted({(i["id_categoria"], i["categoria"]) for i in todos}, key=lambda x: x[1].lower())
    opcoes_fornecedores = sorted({(i["chave_fornecedor"], i["fornecedor"]) for i in todos}, key=lambda x: x[1].lower())

    termo = (busca or "").strip().lower()
    itens = [i for i in todos
             if (id_categoria is None or (i["id_categoria"] or 0) == id_categoria)
             and (not fornecedor or i["chave_fornecedor"] == fornecedor)
             and (not termo or termo in (i["produto"] or "").lower() or termo == str(i["codigo"] or "").lower())]

    ids = sorted({i["id_produto"] for i in itens})
    anteriores = _anteriores(cur, id_unidade, inicio, ids)
    ant_par = {(a["id_produto"], a["chave_fornecedor"]): a for a in anteriores}
    ant_produto: dict[int, dict] = {}
    for a in anteriores:
        if fornecedor and a["chave_fornecedor"] != fornecedor:
            continue  # com fornecedor escolhido, o "antes" é o daquele fornecedor
        atual = ant_produto.get(a["id_produto"])
        if not atual or (a["data"], a["id_nota"]) > (atual["data"], atual["id_nota"]):
            ant_produto[a["id_produto"]] = a

    por_produto: dict[int, list[dict]] = defaultdict(list)
    por_par: dict[tuple, list[dict]] = defaultdict(list)
    for i in itens:
        por_produto[i["id_produto"]].append(i)
        por_par[(i["id_produto"], i["chave_fornecedor"])].append(i)

    linhas_produto = [_linha_produto(k, cs, ant_produto.get(k)) for k, cs in por_produto.items()]

    totais = {
        "notas": len({i["id_nota"] for i in itens}),
        "valor": sum((dec(i["qtd"]) * dec(i["preco"]) for i in itens), ZERO),
        "produtos": len(linhas_produto),
        "comparaveis": sum(1 for l in linhas_produto if l["variacao_pct"] is not None),
        "subiram": sum(1 for l in linhas_produto if (l["variacao_pct"] or 0) > 0),
        "cairam": sum(1 for l in linhas_produto if (l["variacao_pct"] or 0) < 0),
        "impacto": sum((l["impacto"] for l in linhas_produto), ZERO),
        "impacto_alta": sum((l["impacto"] for l in linhas_produto if l["impacto"] > 0), ZERO),
        "impacto_queda": sum((l["impacto"] for l in linhas_produto if l["impacto"] < 0), ZERO),
    }
    base = sum((l["base_ponderada"] for l in linhas_produto), ZERO)
    totais["variacao_pct"] = float(totais["impacto"] / base * 100) if base else None

    if agrupar == "produto":
        linhas = linhas_produto
    else:
        # Por fornecedor: cada par produto×fornecedor contra ele mesmo. Por categoria: as linhas de produto.
        if agrupar == "fornecedor":
            fontes = []
            for (idp, chave), cs in por_par.items():
                v = _variacao(cs, ant_par.get((idp, chave)))
                v["_chave"], v["_nome"] = chave, cs[-1]["fornecedor"]
                fontes.append(v)
        else:
            fontes = [{**l, "_chave": l["id_categoria"] or 0, "_nome": l["categoria"]} for l in linhas_produto]
        grupos: dict = {}
        for v in fontes:
            g = grupos.setdefault(v["_chave"], {
                "chave": v["_chave"], "nome": v["_nome"], "produtos": 0, "compras": 0, "valor": ZERO,
                "comparaveis": 0, "subiram": 0, "cairam": 0, "impacto": ZERO, "base_ponderada": ZERO,
                "maior_alta": None})
            g["produtos"] += 1
            g["compras"] += v["compras"]
            g["valor"] += v["valor"]
            g["impacto"] += v["impacto"]
            g["base_ponderada"] += v["base_ponderada"]
            if v["variacao_pct"] is not None:
                g["comparaveis"] += 1
                g["subiram"] += v["variacao_pct"] > 0
                g["cairam"] += v["variacao_pct"] < 0
        for g in grupos.values():
            g["variacao_pct"] = float(g["impacto"] / g["base_ponderada"] * 100) if g["base_ponderada"] else None
            g["chave"] = str(g["chave"])
        linhas = list(grupos.values())

    if sentido == "subiram":
        linhas = [l for l in linhas if (l["variacao_pct"] or 0) > 0]
    elif sentido == "cairam":
        linhas = [l for l in linhas if (l["variacao_pct"] or 0) < 0]

    chaves = {
        "impacto": lambda l: -abs(dec(l["impacto"])),
        "alta": lambda l: -dec(l["impacto"]),
        "queda": lambda l: dec(l["impacto"]),
        "variacao": lambda l: -(l["variacao_pct"] if l["variacao_pct"] is not None else -10**9),
        "valor": lambda l: -dec(l["valor"]),
        "nome": lambda l: (l.get("produto") or l.get("nome") or "").lower(),
    }
    nome = lambda l: (l.get("produto") or l.get("nome") or "").lower()  # noqa: E731
    linhas.sort(key=lambda l: (chaves.get(ordem, chaves["impacto"])(l), nome(l)))
    total_linhas = len(linhas)

    return {
        "inicio": inicio, "fim": fim, "todas_as_datas": inicio <= INICIO_DE_TUDO,
        "agrupar": agrupar,
        "totais": _serializar(totais),
        "total_linhas": total_linhas,
        "linhas": [_serializar(l) for l in linhas[:limite]],
        "categorias": [{"id": i or 0, "nome": n} for i, n in opcoes_categorias],
        "fornecedores": [{"chave": k, "nome": n} for k, n in opcoes_fornecedores],
    }


def compras_do_produto(cur, id_unidade: int, id_produto: int, inicio: date | None, fim: date | None,
                       fornecedor: str | None = None) -> list[dict]:
    """Cada compra do produto no período, mais a última de antes (a base da comparação), da mais recente à mais
    antiga, com a variação de cada uma contra a anterior."""
    inicio = inicio or INICIO_DE_TUDO
    fim = fim or date.today()
    filtro = " AND ni.id_produto = %s"
    params: list = [id_unidade, id_produto]
    if fornecedor:
        filtro += " AND coalesce(n.id_fornecedor::text, 'nome:' || coalesce(n.nome_emitente, '')) = %s"
        params.append(fornecedor)
    cur.execute(_ITENS + filtro + " AND coalesce(n.data_entrada, n.data_emissao) BETWEEN %s AND %s"
                " ORDER BY coalesce(n.data_entrada, n.data_emissao), n.id, ni.id", (*params, inicio, fim))
    periodo = [dict(r) for r in cur.fetchall()]
    antes = []
    if inicio > INICIO_DE_TUDO:
        cur.execute(_ITENS + filtro + " AND coalesce(n.data_entrada, n.data_emissao) < %s"
                    " ORDER BY coalesce(n.data_entrada, n.data_emissao) DESC, n.id DESC LIMIT 1",
                    (*params, inicio))
        antes = [dict(r) for r in cur.fetchall()]
    serie = antes + periodo
    out = []
    anterior = None
    for n, c in enumerate(serie):
        preco = dec(c["preco"])
        out.append({
            "data": c["data"], "id_nota": c["id_nota"], "numero": c["numero"], "fornecedor": c["fornecedor"],
            "quantidade": _f(c["qtd"]), "preco": float(preco),
            "variacao_pct": _pct(preco, anterior) if anterior is not None else None,
            "antes_do_periodo": bool(antes) and n == 0,
        })
        anterior = preco
    return list(reversed(out))
