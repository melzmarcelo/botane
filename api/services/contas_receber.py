"""Contas a receber GERAL — os títulos dos pedidos (por parcela) e os lançados à mão (migração 217).

🔑 **Decisão 1 do dono (14/12/2026, `docs/pedidos-os-estudo.md`)**: "caminho B" — o pedido gera um título por
parte: o sinal (ou o "tudo no pedido") vence hoje e tem de ser pago ANTES da produção; o restante vence no dia da
entrega e é baixado ao entregar; o faturado vence depois e não trava o entregue.
⚠️ **Não é o `/receber` do consumo da equipe** (`services/receber.py`, lotes por pessoa): esse continua igual.
⚠️ **O pedido não vira venda** (é lançado no PDV): o título controla o RECEBIMENTO. 🔑 No fluxo de caixa (pedido do
dono, 14/12/2026) o título EM ABERTO entra como previsão no vencimento — o de pedido só enquanto o pedido não foi
lançado no PDV (lançado, o PDV já conta a venda; somar os dois dobraria). O lançado à mão entra também recebido.
⚠️ Toda mudança de situação trava os títulos em ordem de id (`FOR UPDATE`), tudo ou nada.
"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from fastapi import HTTPException

import relogio
from services.custos import dec

SITUACOES = {"ABERTO": "A receber", "RECEBIDO": "Recebido", "CANCELADO": "Cancelado"}
PARCELAS = {"TOTAL": "Total", "SINAL": "Sinal", "SALDO": "Restante", "FATURADO": "Faturado",
            # 🔑 220: a parte paga com o crédito do cliente (de um pedido cancelado). Nasce RECEBIDA.
            "CREDITO": "Crédito"}
FORMAS = {"PIX": "Pix", "CARTAO": "Cartão", "DINHEIRO": "Dinheiro", "TRANSFERENCIA": "Transferência",
          "LINK": "Link de pagamento", "BOLETO": "Boleto", "OUTRO": "Outro",
          # ⚠️ Só o crédito do cliente usa (220); não se escolhe ao receber (o modelo da rota não aceita).
          "CREDITO": "Crédito do cliente"}
_CENTAVO = Decimal("0.01")

_COLUNAS = """
    t.id, t.id_unidade, (SELECT coalesce(un.apelido, un.nome) FROM unidades un WHERE un.id = t.id_unidade) AS loja,
    t.origem, t.id_pedido, t.parcela, t.pagar_antes, t.trava_entrega, t.id_cliente,
    coalesce(t.cliente, p.nome) AS cliente, t.descricao, t.valor, t.vencimento, t.forma_prevista, t.situacao,
    t.recebido_em, t.forma, t.observacao, t.motivo_cancelamento, t.criado_em,
    p.numero AS pedido_numero, p.situacao AS pedido_situacao, p.para_quando AS pedido_para_quando,
    p.telefone, ur.nome AS recebido_por_nome, uc.nome AS criado_por_nome,
    (t.situacao = 'ABERTO' AND t.vencimento < %(hoje)s) AS vencido"""
_JUNTAS = """
      FROM contas_receber t
      LEFT JOIN pedidos p ON p.id = t.id_pedido
      LEFT JOIN usuarios ur ON ur.id = t.recebido_por
      LEFT JOIN usuarios uc ON uc.id = t.criado_por"""
_FILTROS = {
    "abertos": "t.situacao = 'ABERTO'",
    "vencidos": "t.situacao = 'ABERTO' AND t.vencimento < %(hoje)s",
    "hoje": "t.situacao = 'ABERTO' AND t.vencimento = %(hoje)s",
    "recebidos": "t.situacao = 'RECEBIDO'",
    "cancelados": "t.situacao = 'CANCELADO'",
    "todos": "true",
}


def _lojas(id_unidade: int | list[int]) -> list[int]:
    return id_unidade if isinstance(id_unidade, list) else [id_unidade]


def _linha(r: dict) -> dict:
    return {**r, "valor": float(r["valor"]),
            "parcela_rotulo": PARCELAS.get(r["parcela"]) if r.get("parcela") else None,
            "forma_rotulo": FORMAS.get(r["forma"]) if r.get("forma") else None,
            "forma_prevista_rotulo": FORMAS.get(r["forma_prevista"]) if r.get("forma_prevista") else None,
            "situacao_rotulo": SITUACOES[r["situacao"]]}


def consulta(id_unidade: int | list[int], situacao: str = "abertos", de: date | None = None,
             ate: date | None = None, busca: str | None = None, origem: str | None = None) -> tuple[str, dict]:
    """A lista — a mesma da tela e do relatório.

    🔑 O período vale sobre o VENCIMENTO; em "recebidos", sobre o dia em que se recebeu.
    """
    if situacao not in _FILTROS:
        raise HTTPException(status_code=400, detail="Situação inválida.")
    if origem not in (None, "PEDIDO", "MANUAL"):
        raise HTTPException(status_code=400, detail="Origem inválida.")
    campo = "t.recebido_em" if situacao == "recebidos" else "t.vencimento"
    termo = f"%{busca.strip()}%" if busca and busca.strip() else None
    numero = int(busca) if busca and busca.strip().isdigit() else None
    ordem = "t.recebido_em DESC, t.id DESC" if situacao == "recebidos" else "t.vencimento, t.id"
    sql = f"""SELECT {_COLUNAS} {_JUNTAS}
               WHERE t.id_unidade = ANY(%(u)s) AND {_FILTROS[situacao]}
                 AND (%(de)s::date IS NULL OR {campo} >= %(de)s)
                 AND (%(ate)s::date IS NULL OR {campo} <= %(ate)s)
                 AND (%(origem)s::text IS NULL OR t.origem = %(origem)s)
                 AND (%(t)s::text IS NULL OR t.descricao ILIKE %(t)s OR coalesce(t.cliente, p.nome) ILIKE %(t)s
                      OR p.telefone ILIKE %(t)s OR p.numero = %(n)s)
               ORDER BY {ordem}"""
    return sql, {"u": _lojas(id_unidade), "hoje": relogio.hoje_da_casa(), "de": de, "ate": ate,
                 "origem": origem, "t": termo, "n": numero}


def totais(cur, sql: str, params: dict) -> dict:
    cur.execute(f"SELECT count(*) AS n, coalesce(sum(valor), 0) AS valor FROM ({sql}) x", params)
    r = cur.fetchone()
    return {"n": r["n"], "valor": float(r["valor"])}


def resumo(cur, id_unidade: int | list[int]) -> dict:
    """Os números do topo: vencido, vence hoje, nos próximos 7 dias, tudo em aberto, recebido no mês."""
    hoje = relogio.hoje_da_casa()
    cur.execute(
        """SELECT
             coalesce(sum(valor) FILTER (WHERE situacao = 'ABERTO' AND vencimento < %(h)s), 0) AS vencido,
             count(*) FILTER (WHERE situacao = 'ABERTO' AND vencimento < %(h)s) AS n_vencido,
             coalesce(sum(valor) FILTER (WHERE situacao = 'ABERTO' AND vencimento = %(h)s), 0) AS hoje,
             count(*) FILTER (WHERE situacao = 'ABERTO' AND vencimento = %(h)s) AS n_hoje,
             coalesce(sum(valor) FILTER (WHERE situacao = 'ABERTO' AND vencimento BETWEEN %(h)s AND %(h)s + 6), 0)
                 AS semana,
             coalesce(sum(valor) FILTER (WHERE situacao = 'ABERTO'), 0) AS aberto,
             count(*) FILTER (WHERE situacao = 'ABERTO') AS n_aberto,
             coalesce(sum(valor) FILTER (WHERE situacao = 'RECEBIDO' AND forma IS DISTINCT FROM 'CREDITO'
                                          AND recebido_em >= date_trunc('month', %(h)s::date)), 0) AS recebido_mes
           FROM contas_receber WHERE id_unidade = ANY(%(u)s)""",
        {"u": _lojas(id_unidade), "h": hoje})
    r = dict(cur.fetchone())
    return {k: (v if k.startswith("n_") else float(v)) for k, v in r.items()}


def do_pedido(cur, id_pedido: int) -> list[dict]:
    """Os títulos de um pedido (os cancelados também: o histórico do dinheiro)."""
    cur.execute(f"SELECT {_COLUNAS} {_JUNTAS} WHERE t.id_pedido = %(p)s "
                "ORDER BY (t.situacao = 'CANCELADO'), t.pagar_antes DESC, t.vencimento, t.id",
                {"p": id_pedido, "hoje": relogio.hoje_da_casa()})
    return [_linha(dict(r)) for r in cur.fetchall()]


# ---------------------------------------------------------------- os títulos do pedido

def _dia_do_pedido(p: dict) -> date:
    from services.pedidos import _fuso
    quando = p["para_quando"]
    if isinstance(quando, datetime):
        return quando.astimezone(_fuso()).date()
    return quando


def gerar_do_pedido(cur, p: dict, id_usuario: int | None) -> list[int]:
    """🔑 Os títulos de um pedido que acaba de ficar CONFIRMADO. Idempotente pelo banco (uma parcela viva).

    - Pedido da casa: pela condição — TUDO_NO_PEDIDO (um, pago antes), SINAL (sinal pago antes + restante na
      entrega), NA_ENTREGA (um, na entrega), FATURADO (um, no vencimento, sem travar o entregue).
    - Pedido do site: Pix pelo app = pago antes (o comprovante); as outras formas = na entrega/retirada.
    ⚠️ O pedido da MESA não gera título: ele se paga no caixa, como sempre.
    """
    if p.get("modo") == "MESA":
        return []
    total = dec(p["total"]).quantize(_CENTAVO)
    if total <= 0:
        return []
    hoje = relogio.hoje_da_casa()
    dia = _dia_do_pedido(p)
    cond = p.get("condicao_pagamento")
    meio = p.get("meio_pagamento")
    partes: list[tuple] = []        # (parcela, valor, vencimento, pagar_antes, trava, forma prevista)
    if cond == "SINAL":
        sinal = dec(p["sinal_valor"]).quantize(_CENTAVO)
        partes = [("SINAL", sinal, hoje, True, True, meio),
                  ("SALDO", total - sinal, max(dia, hoje), False, True, None)]
    elif cond == "TUDO_NO_PEDIDO":
        partes = [("TOTAL", total, hoje, True, True, meio)]
    elif cond == "NA_ENTREGA":
        partes = [("TOTAL", total, max(dia, hoje), False, True, meio)]
    elif cond == "FATURADO":
        partes = [("FATURADO", total, p["faturado_vencimento"], False, False, meio)]
    elif p.get("forma_pagamento") == "PIX":
        partes = [("TOTAL", total, hoje, True, True, "PIX")]
    else:
        partes = [("TOTAL", total, max(dia, hoje), False, True, None)]
    ids = []
    for parcela, valor, venc, antes, trava, prevista in partes:
        cur.execute(
            """INSERT INTO contas_receber (id_unidade, origem, id_pedido, parcela, pagar_antes, trava_entrega,
                                           id_cliente, cliente, descricao, valor, vencimento, forma_prevista,
                                           criado_por)
               VALUES (%s, 'PEDIDO', %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT (id_pedido, parcela) WHERE id_pedido IS NOT NULL AND situacao <> 'CANCELADO'
               DO NOTHING RETURNING id""",
            (p["id_unidade"], p["id"], parcela, antes, trava, p.get("id_cliente"), (p.get("nome") or "")[:120] or None,
             f"Pedido {p['numero']} · {PARCELAS[parcela].lower()}", valor, venc, prevista, id_usuario))
        r = cur.fetchone()
        if r:
            ids.append(r["id"])
    return ids


def cancelar_do_pedido(cur, id_pedido: int, id_usuario: int, motivo: str) -> dict:
    """O pedido recusado/cancelado: os títulos em ABERTO saem. O que já foi recebido FICA — e vira crédito do cliente
    no próximo pedido (220, decisão do dono: `creditos_cliente.gerar_do_cancelado`)."""
    cur.execute("""UPDATE contas_receber SET situacao = 'CANCELADO', cancelado_em = now(), cancelado_por = %s,
                          motivo_cancelamento = %s, atualizado_em = now()
                    WHERE id_pedido = %s AND situacao = 'ABERTO'""", (id_usuario, motivo[:300], id_pedido))
    cur.execute("SELECT coalesce(sum(valor), 0) AS v FROM contas_receber WHERE id_pedido = %s AND situacao = 'RECEBIDO'",
                (id_pedido,))
    return {"recebido": float(cur.fetchone()["v"])}


# ---------------------------------------------------------------- as ações

def _travar(cur, id_unidade: int, ids: list[int]) -> dict[int, dict]:
    if not ids:
        raise HTTPException(status_code=400, detail="Escolha pelo menos um título.")
    cur.execute("SELECT * FROM contas_receber WHERE id = ANY(%s) AND id_unidade = %s ORDER BY id FOR UPDATE",
                (sorted(set(ids)), id_unidade))
    linhas = {r["id"]: dict(r) for r in cur.fetchall()}
    if len(linhas) != len(set(ids)):
        raise HTTPException(status_code=404, detail="Título não encontrado nesta loja.")
    return linhas


def _exigir(linhas: dict[int, dict], permitidos: tuple[str, ...], acao: str) -> None:
    ruins = [l for l in linhas.values() if l["situacao"] not in permitidos]
    if ruins:
        l = ruins[0]
        raise HTTPException(status_code=409,
                            detail=f"“{l['descricao']}” está {SITUACOES[l['situacao']].lower()}: não dá para {acao}.")


def _dia(data: date | None) -> date:
    hoje = relogio.hoje_da_casa()
    data = data or hoje
    if data > hoje:
        raise HTTPException(status_code=400, detail="A data do recebimento não pode ser no futuro.")
    return data


def _forma(forma: str | None) -> str:
    if forma not in FORMAS:
        raise HTTPException(status_code=400, detail="Informe a forma de pagamento.")
    return forma


def _depois_no_pedido(cur, id_pedidos: set[int], id_usuario: int | None, acao: str, detalhe: dict) -> None:
    """🔑 O pedido acompanha os títulos: `pago_em` só com TUDO recebido (o "pago" de antes), e cada recebimento ou
    estorno entra no histórico do pedido."""
    from services.pedidos import _historico
    for idp in id_pedidos:
        cur.execute(
            """UPDATE pedidos p SET
                   pago_em = CASE WHEN x.abertos = 0 AND x.recebidos > 0 THEN coalesce(p.pago_em, now()) END,
                   pago_como = CASE WHEN x.abertos = 0 AND x.recebidos > 0 THEN coalesce(x.ultima, p.pago_como) END,
                   atualizado_em = now()
                 FROM (SELECT count(*) FILTER (WHERE situacao = 'ABERTO') AS abertos,
                              count(*) FILTER (WHERE situacao = 'RECEBIDO') AS recebidos,
                              (SELECT forma FROM contas_receber WHERE id_pedido = %(p)s AND situacao = 'RECEBIDO'
                                ORDER BY recebido_registro DESC NULLS LAST, id DESC LIMIT 1) AS ultima
                         FROM contas_receber WHERE id_pedido = %(p)s) x
                WHERE p.id = %(p)s""", {"p": idp})
        _historico(cur, idp, acao, None, None, detalhe.get(idp), id_usuario)
        if acao == "RECEBIDO":
            # 🔑 218, decisão 2 do dono: "com o sinal" — pago o que era antes, a OS nasce.
            from services import ordens_servico, whatsapp
            cur.execute("SELECT 1 FROM ordens_servico WHERE id_pedido = %s", (idp,))
            antes = cur.fetchone()
            if ordens_servico.gerar_se_pode(cur, idp, id_usuario) and not antes:
                # 🔑 219: o pagamento que libera a produção avisa o cliente (se o aviso estiver ligado).
                cur.execute("SELECT id_unidade FROM pedidos WHERE id = %s", (idp,))
                whatsapp.pedido_pago(cur, cur.fetchone()["id_unidade"], idp)


def receber(cur, id_unidade: int, id_usuario: int, ids: list[int], forma: str, data: date | None = None,
            observacao: str | None = None, comprovante_url: str | None = None) -> dict:
    """Dar baixa: cada título pelo seu valor (a casa recebe a parcela inteira)."""
    linhas = _travar(cur, id_unidade, ids)
    _exigir(linhas, ("ABERTO",), "receber")
    forma, data = _forma(forma), _dia(data)
    cur.execute(
        """UPDATE contas_receber SET situacao = 'RECEBIDO', recebido_em = %s, forma = %s, recebido_por = %s,
                  recebido_registro = now(), observacao = coalesce(%s, observacao),
                  comprovante_url = coalesce(%s, comprovante_url), atualizado_em = now()
            WHERE id = ANY(%s)""",
        (data, forma, id_usuario, (observacao or "").strip()[:300] or None, comprovante_url, list(linhas)))
    pedidos = {l["id_pedido"] for l in linhas.values() if l["id_pedido"]}
    _depois_no_pedido(cur, pedidos, id_usuario, "RECEBIDO", {
        idp: {"parcelas": [PARCELAS[l["parcela"]] for l in linhas.values() if l["id_pedido"] == idp],
              "valor": float(sum(l["valor"] for l in linhas.values() if l["id_pedido"] == idp)),
              "forma": forma, "dia": data.isoformat()} for idp in pedidos})
    total = sum(l["valor"] for l in linhas.values())
    return {"ids": sorted(linhas), "valor": float(total),
            "message": f"{len(linhas)} título(s) recebido(s): R$ {_brl(total)}."}


def estornar(cur, id_unidade: int, id_usuario: int, ids: list[int]) -> dict:
    """Desfaz a baixa: volta a ABERTO. ⚠️ Pedido já entregue segue entregue — só o dinheiro volta a faltar."""
    linhas = _travar(cur, id_unidade, ids)
    _exigir(linhas, ("RECEBIDO",), "estornar o recebimento")
    # 🔑 220: o crédito do cliente não se desfaz por estorno — o razão do crédito ficaria errado.
    if any(l["parcela"] == "CREDITO" for l in linhas.values()):
        raise HTTPException(status_code=409, detail="A parte paga com o crédito do cliente não se estorna "
                                                    "(cancele o pedido: o crédito volta para o cliente).")
    pedidos_ids = [l["id_pedido"] for l in linhas.values() if l["id_pedido"]]
    if pedidos_ids:
        cur.execute("SELECT 1 FROM creditos_cliente WHERE tipo = 'GERADO' AND id_pedido = ANY(%s)", (pedidos_ids,))
        if cur.fetchone():
            raise HTTPException(status_code=409, detail="Este recebimento já virou crédito do cliente (o pedido foi "
                                                        "cancelado). Para corrigir, devolva o crédito em Créditos de "
                                                        "clientes.")
    cur.execute("""UPDATE contas_receber SET situacao = 'ABERTO', recebido_em = NULL, forma = NULL,
                          recebido_por = NULL, recebido_registro = NULL, atualizado_em = now()
                    WHERE id = ANY(%s)""", (list(linhas),))
    pedidos = {l["id_pedido"] for l in linhas.values() if l["id_pedido"]}
    _depois_no_pedido(cur, pedidos, id_usuario, "ESTORNO", {
        idp: {"parcelas": [PARCELAS[l["parcela"]] for l in linhas.values() if l["id_pedido"] == idp]}
        for idp in pedidos})
    return {"ids": sorted(linhas), "message": f"{len(linhas)} recebimento(s) estornado(s)."}


def cancelar(cur, id_unidade: int, id_usuario: int, ids: list[int], motivo: str) -> dict:
    """⚠️ Só o lançado À MÃO se cancela aqui: o do pedido sai quando o PEDIDO é cancelado."""
    linhas = _travar(cur, id_unidade, ids)
    _exigir(linhas, ("ABERTO",), "cancelar")
    if any(l["origem"] == "PEDIDO" for l in linhas.values()):
        raise HTTPException(status_code=409,
                            detail="Título de pedido não se cancela aqui: cancele o pedido (ou receba o título).")
    cur.execute("""UPDATE contas_receber SET situacao = 'CANCELADO', cancelado_em = now(), cancelado_por = %s,
                          motivo_cancelamento = %s, atualizado_em = now() WHERE id = ANY(%s)""",
                (id_usuario, motivo.strip()[:300], list(linhas)))
    return {"ids": sorted(linhas), "message": f"{len(linhas)} título(s) cancelado(s)."}


def lancar(cur, id_unidade: int, id_usuario: int, dados: dict) -> dict:
    """O título lançado à mão: o que a casa tem a receber fora dos pedidos (um evento, um aluguel de espaço…)."""
    cliente = (dados.get("cliente") or "").strip()
    if not cliente:
        raise HTTPException(status_code=400, detail="Informe de quem receber.")
    cur.execute(
        """INSERT INTO contas_receber (id_unidade, origem, id_cliente, cliente, descricao, valor, vencimento,
                                       forma_prevista, observacao, criado_por)
           VALUES (%s, 'MANUAL', %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
        (id_unidade, dados.get("id_cliente"), cliente[:120], dados["descricao"].strip()[:200],
         dec(dados["valor"]).quantize(_CENTAVO), dados["vencimento"], dados.get("forma_prevista"),
         (dados.get("observacao") or "").strip()[:300] or None, id_usuario))
    return {"id": cur.fetchone()["id"], "message": "Título lançado."}


def corrigir(cur, id_unidade: int, id_titulo: int, dados: dict) -> dict:
    """Em aberto. 🔑 O do PEDIDO só muda o vencimento, a forma prevista e a observação: o valor é o do pedido."""
    t = _travar(cur, id_unidade, [id_titulo])[id_titulo]
    _exigir({id_titulo: t}, ("ABERTO",), "corrigir")
    if t["origem"] == "PEDIDO":
        cur.execute("""UPDATE contas_receber SET vencimento = %s, forma_prevista = %s, observacao = %s,
                              atualizado_em = now() WHERE id = %s""",
                    (dados["vencimento"], dados.get("forma_prevista"),
                     (dados.get("observacao") or "").strip()[:300] or None, id_titulo))
    else:
        cliente = (dados.get("cliente") or "").strip()
        if not cliente:
            raise HTTPException(status_code=400, detail="Informe de quem receber.")
        cur.execute("""UPDATE contas_receber SET cliente = %s, id_cliente = %s, descricao = %s, valor = %s,
                              vencimento = %s, forma_prevista = %s, observacao = %s, atualizado_em = now()
                        WHERE id = %s""",
                    (cliente[:120], dados.get("id_cliente"), dados["descricao"].strip()[:200],
                     dec(dados["valor"]).quantize(_CENTAVO), dados["vencimento"], dados.get("forma_prevista"),
                     (dados.get("observacao") or "").strip()[:300] or None, id_titulo))
    return {"id": id_titulo, "message": "Título corrigido."}


def _brl(v) -> str:
    return f"{dec(v):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
