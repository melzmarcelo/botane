"""A conferência das vendas do Botané com o PDV Legal (05/12/2026).

🔑 **Pedido do dono**, depois de novembro: *"adicionar no botane opções de ficar claro o por que
da diferença se ela vai existir"*. O PDV mostrava R$ 181.788,45 e o Botané R$ 182.581,95, e a
explicação levou uma análise à mão: R$ 1.118,50 de três vendas lançadas só aqui e −R$ 325,00 de
taxa de entrega de 10 cupons de DELIVERY. Esta conta faz essa análise sozinha, dia a dia.

🔑 **A identidade que fecha por construção** (só documentos não cancelados):

    receita do Botané = PDV (como o PDV soma) − taxas − reclassificadas + só no Botané

* **PDV, como o PDV soma**: os cupons do PDV, pelo que foi pago — itens − desconto + taxa de
  entrega + acréscimo. É o número do painel "Vendas PDV" do admin do PDV Legal.
* **Taxas** (191): entrega e acréscimo. O PDV conta; aqui ficam fora da receita, que é o
  denominador do food cost.
* **Reclassificadas**: cupom do PDV que aqui virou consumo interno, perda, prêmio… (motivo). O
  PDV o conta como venda; aqui ele sai da receita.
* **Só no Botané**: vendas lançadas à mão ou por planilha, que não passaram pelo PDV.

⚠️ Com o que está GRAVADO a conta sempre fecha — ela explica, não confere. Quem confere de
verdade é `comparar_com_o_pdv`, que recebe os cupons relidos do PDV agora e acha cupom que não
entrou, cupom a mais e cupom com valor diferente.
"""

from collections import defaultdict
from datetime import date
from decimal import Decimal

ORIGEM_PDV = "PDV_LEGAL"
# Lista de documentos por motivo e por dia: o bastante para conferir, sem estourar a resposta.
TETO_DOCUMENTOS = 300


def _f(v) -> float:
    return float(Decimal(str(v or 0)).quantize(Decimal("0.01")))


def _vazio() -> dict:
    return {"cupons": 0, "valor": Decimal(0)}


def _linhas(cur, id_unidade: int, inicio: date, fim: date) -> list[dict]:
    cur.execute(
        """SELECT v.id, v.data, v.hora, v.documento, v.origem, v.canal, v.motivo,
                  v.consumo_interno, v.valor_total, v.taxa_entrega, v.acrescimo
             FROM vendas v
            WHERE v.id_unidade = %s AND v.data BETWEEN %s AND %s AND NOT v.cancelada
            ORDER BY v.data, v.hora NULLS LAST, v.id""",
        (id_unidade, inicio, fim))
    return [dict(r) for r in cur.fetchall()]


def _doc(r: dict, valor) -> dict:
    return {"id_venda": r["id"], "documento": r["documento"],
            "hora": r["hora"].strftime("%H:%M") if r["hora"] else None,
            "canal": r["canal"], "motivo": r["motivo"], "valor": _f(valor)}


def _somar(linhas: list[dict]) -> dict:
    """As parcelas da identidade para um conjunto de vendas (um dia, ou o período)."""
    s = {"botane": _vazio(), "pdv": _vazio(), "taxa_entrega": _vazio(), "acrescimo": _vazio(),
         "reclassificadas": _vazio(), "so_botane": _vazio()}
    docs = {"taxas": [], "reclassificadas": [], "so_botane": []}
    for r in linhas:
        vt = Decimal(r["valor_total"] or 0)
        te, ac = Decimal(r["taxa_entrega"] or 0), Decimal(r["acrescimo"] or 0)
        do_pdv = r["origem"] == ORIGEM_PDV
        if not r["consumo_interno"]:
            s["botane"]["cupons"] += 1
            s["botane"]["valor"] += vt
        if do_pdv:
            s["pdv"]["cupons"] += 1
            s["pdv"]["valor"] += vt + te + ac
            for chave, v in (("taxa_entrega", te), ("acrescimo", ac)):
                if v:
                    s[chave]["cupons"] += 1
                    s[chave]["valor"] += v
            if te or ac:
                docs["taxas"].append({**_doc(r, te + ac), "taxa_entrega": _f(te),
                                      "acrescimo": _f(ac), "itens": _f(vt)})
            if r["consumo_interno"]:
                s["reclassificadas"]["cupons"] += 1
                s["reclassificadas"]["valor"] += vt
                docs["reclassificadas"].append(_doc(r, vt))
        elif not r["consumo_interno"]:
            s["so_botane"]["cupons"] += 1
            s["so_botane"]["valor"] += vt
            docs["so_botane"].append(_doc(r, vt))
    saida = {k: {"cupons": v["cupons"], "valor": _f(v["valor"])} for k, v in s.items()}
    saida["diferenca"] = _f(s["botane"]["valor"] - s["pdv"]["valor"])
    return {**saida, "documentos": {k: v[:TETO_DOCUMENTOS] for k, v in docs.items()}}


def resumo(cur, id_unidade: int, inicio: date, fim: date) -> dict:
    """O período inteiro, para o painel de vendas. `tem_pdv` falso = a loja não usa o PDV."""
    t = _somar(_linhas(cur, id_unidade, inicio, fim))
    t.pop("documentos")
    t["tem_pdv"] = t["pdv"]["cupons"] > 0
    return t


def por_dia(cur, id_unidade: int, inicio: date, fim: date) -> dict:
    """A conferência dia a dia (a tela Vendas ▸ Conferência com o PDV)."""
    linhas = _linhas(cur, id_unidade, inicio, fim)
    dias: dict[date, list] = defaultdict(list)
    for r in linhas:
        dias[r["data"]].append(r)
    total = _somar(linhas)
    total.pop("documentos")
    return {
        "inicio": inicio, "fim": fim,
        "dias": [{"data": d, **_somar(rs)} for d, rs in sorted(dias.items())],
        "total": total,
    }


def _pago(c: dict) -> Decimal:
    """O que o cliente pagou no cupom do PDV (sem o troco). Sem forma, o total que o PDV deu."""
    pags = c.get("pagamentos") or []
    if not pags:
        return (Decimal(str(c.get("valor_total") or 0)) + Decimal(str(c.get("taxa_entrega") or 0))
                + Decimal(str(c.get("acrescimo") or 0)))
    return sum((Decimal(str(p["valor"])) * (-1 if p["grupo"] == "TROCO" else 1) for p in pags),
               Decimal(0))


def comparar_com_o_pdv(cur, id_unidade: int, inicio: date, fim: date, cupons: list[dict]) -> dict:
    """Os cupons relidos AGORA do PDV contra o que está gravado aqui.

    🔑 Cupom a cupom, pelo documento (`venda_id` do PDV, a chave da importação):
    * **faltam_no_botane**: válido no PDV e ausente aqui (ou gravado aqui como cancelado);
    * **a_mais_no_botane**: válido aqui e cancelado ou ausente no PDV;
    * **valor_diferente**: o pago no PDV × itens − desconto + taxas daqui.
    ⚠️ Só leitura: corrigir é a busca de sempre (cupom que falta) ou a revisão dos cancelados.
    """
    validos = {c["documento"]: c for c in cupons if c.get("documento") and not c.get("cancelada")}
    cur.execute(
        """SELECT id, data, hora, documento, cancelada, consumo_interno, valor_total,
                  taxa_entrega, acrescimo
             FROM vendas
            WHERE id_unidade = %s AND origem = %s AND data BETWEEN %s AND %s""",
        (id_unidade, ORIGEM_PDV, inicio, fim))
    gravadas = {r["documento"]: dict(r) for r in cur.fetchall()}
    # Um documento do PDV pode ter entrado num dia vizinho (o período relido corta as pontas).
    fora_do_periodo = [d for d in validos if d not in gravadas]
    if fora_do_periodo:
        cur.execute(
            """SELECT id, data, hora, documento, cancelada, consumo_interno, valor_total,
                      taxa_entrega, acrescimo
                 FROM vendas WHERE id_unidade = %s AND origem = %s AND documento = ANY(%s)""",
            (id_unidade, ORIGEM_PDV, fora_do_periodo))
        for r in cur.fetchall():
            gravadas[r["documento"]] = dict(r)

    por_dia: dict[str, dict] = defaultdict(lambda: {"cupons": 0, "valor": Decimal(0)})
    faltam, a_mais, diferentes = [], [], []
    for doc, c in validos.items():
        pago = _pago(c)
        dia = c["data"].isoformat() if hasattr(c["data"], "isoformat") else str(c["data"])
        por_dia[dia]["cupons"] += 1
        por_dia[dia]["valor"] += pago
        g = gravadas.get(doc)
        base = {"documento": doc, "data": dia, "hora": c.get("hora"),
                "cupom": c.get("cupom"), "valor_pdv": _f(pago)}
        if not g or g["cancelada"]:
            faltam.append({**base, "motivo": "cancelado aqui" if g else "não importado",
                           "id_venda": g["id"] if g else None})
            continue
        aqui = (Decimal(g["valor_total"] or 0) + Decimal(g["taxa_entrega"] or 0)
                + Decimal(g["acrescimo"] or 0))
        if abs(aqui - pago) >= Decimal("0.01"):
            diferentes.append({**base, "id_venda": g["id"], "valor_botane": _f(aqui),
                               "diferenca": _f(aqui - pago)})
    for doc, g in gravadas.items():
        if g["cancelada"] or doc in validos or not (inicio <= g["data"] <= fim):
            continue
        a_mais.append({"documento": doc, "id_venda": g["id"], "data": g["data"].isoformat(),
                       "hora": g["hora"].strftime("%H:%M") if g["hora"] else None,
                       "valor_botane": _f(Decimal(g["valor_total"] or 0)
                                          + Decimal(g["taxa_entrega"] or 0)
                                          + Decimal(g["acrescimo"] or 0)),
                       "motivo": "cancelado no PDV" if doc in {c["documento"] for c in cupons}
                       else "não está no PDV"})
    return {
        "inicio": inicio, "fim": fim,
        "dias": {d: {"cupons": v["cupons"], "valor": _f(v["valor"])}
                 for d, v in sorted(por_dia.items())},
        "total": {"cupons": sum(v["cupons"] for v in por_dia.values()),
                  "valor": _f(sum((v["valor"] for v in por_dia.values()), Decimal(0)))},
        "faltam_no_botane": faltam[:TETO_DOCUMENTOS],
        "a_mais_no_botane": a_mais[:TETO_DOCUMENTOS],
        "valor_diferente": diferentes[:TETO_DOCUMENTOS],
        "confere": not (faltam or a_mais or diferentes),
    }
