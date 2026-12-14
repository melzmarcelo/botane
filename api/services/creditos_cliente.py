"""Crédito do cliente (220): o que foi pago num pedido cancelado abate o próximo pedido da mesma pessoa.

🔑 **Decisão do dono (14/12/2026)**, sobre o sinal de um pedido cancelado depois de pago: *"crédito no próximo
pedido"*. Como funciona:

- **Gera** no cancelamento: tudo o que o pedido tinha RECEBIDO vira crédito do telefone dele, naquela loja.
- **Usa sozinho** no próximo pedido do mesmo telefone, quando os títulos dele nascem (pedido digitado, orçamento
  aprovado, pedido do site confirmado): abate os títulos em aberto — primeiro o que se paga ANTES (o sinal), depois o
  restante. O abatido vira um título "crédito" já recebido (forma CREDITO), e o título abatido diminui (ou sai, se o
  crédito o cobre inteiro). Coberto o sinal, a OS nasce.
- **Devolve** (gerente, com motivo): a casa devolveu o dinheiro ou corrigiu um engano.

⚠️ O razão é APPEND-ONLY: corrigir é lançar DEVOLVIDO, nunca apagar. ⚠️ A chave é o TELEFONE (sem o 55): o pedido
digitado nem sempre tem cadastro, e sem telefone não há como achar o próximo pedido — o cancelamento diz isso.
⚠️ O dinheiro recebido no pedido ANTES de usar o crédito vai primeiro para o sinal (o "já recebido" ao digitar):
o crédito é aplicado depois, sobre o que ainda falta.
"""
from __future__ import annotations

from decimal import Decimal

from fastapi import HTTPException

import relogio
from services.custos import dec

_ZERO = Decimal("0")
_CENTAVO = Decimal("0.01")


def chave(telefone: str | None) -> str | None:
    from services.reserva_clientes import sem_o_55
    d = sem_o_55(telefone or "")
    return d if 10 <= len(d) <= 11 else None


def _travar(cur, id_unidade: int, tel: str) -> None:
    """Um uso e um cancelamento ao mesmo tempo não podem gastar o mesmo crédito duas vezes."""
    cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"credito:{id_unidade}:{tel}",))


def saldo(cur, id_unidade: int, telefone: str | None) -> Decimal:
    tel = chave(telefone)
    if not tel:
        return _ZERO
    cur.execute("""SELECT coalesce(sum(CASE WHEN tipo = 'GERADO' THEN valor ELSE -valor END), 0) AS s
                     FROM creditos_cliente WHERE id_unidade = %s AND telefone = %s""", (id_unidade, tel))
    return dec(cur.fetchone()["s"]).quantize(_CENTAVO)


def gerar_do_cancelado(cur, id_unidade: int, id_pedido: int, id_usuario: int | None, motivo: str | None) -> dict:
    """O pedido cancelado: o que ele tinha RECEBIDO vira crédito. Idempotente pelo banco (um GERADO por pedido)."""
    cur.execute("SELECT numero, nome, telefone FROM pedidos WHERE id = %s", (id_pedido,))
    p = cur.fetchone()
    cur.execute("SELECT coalesce(sum(valor), 0) AS v FROM contas_receber WHERE id_pedido = %s AND situacao = 'RECEBIDO'",
                (id_pedido,))
    recebido = dec(cur.fetchone()["v"]).quantize(_CENTAVO)
    if recebido <= 0:
        return {"credito": 0.0, "sem_telefone": False}
    tel = chave(p["telefone"])
    if not tel:
        return {"credito": 0.0, "sem_telefone": True}
    _travar(cur, id_unidade, tel)
    cur.execute(
        """INSERT INTO creditos_cliente (id_unidade, telefone, nome, tipo, valor, id_pedido, motivo, criado_por)
           VALUES (%s, %s, %s, 'GERADO', %s, %s, %s, %s)
           ON CONFLICT (id_pedido) WHERE tipo = 'GERADO' DO NOTHING RETURNING id""",
        (id_unidade, tel, (p["nome"] or "")[:120] or None, recebido, id_pedido,
         (f"Pedido {p['numero']} cancelado" + (f": {motivo}" if motivo else ""))[:300], id_usuario))
    if cur.fetchone():
        from services.pedidos import _historico
        _historico(cur, id_pedido, "CREDITO_GERADO", None, None, {"valor": float(recebido)}, id_usuario)
    return {"credito": float(recebido), "sem_telefone": False, "saldo": float(saldo(cur, id_unidade, tel))}


def aplicar(cur, id_unidade: int, id_pedido: int, id_usuario: int | None) -> float:
    """🔑 Abate o crédito do telefone nos títulos em aberto deste pedido. Devolve quanto abateu (0 = nada).

    Idempotente: o pedido usa crédito uma vez só (índice do banco). Chamado DEPOIS do "já recebido", para o dinheiro
    que a pessoa acabou de pagar ir primeiro ao sinal.
    """
    cur.execute("SELECT id, numero, nome, telefone, situacao, modo FROM pedidos WHERE id = %s AND id_unidade = %s",
                (id_pedido, id_unidade))
    p = cur.fetchone()
    tel = chave(p["telefone"]) if p else None
    if not p or not tel or p["situacao"] != "CONFIRMADO" or p["modo"] == "MESA":
        return 0.0
    _travar(cur, id_unidade, tel)
    cur.execute("SELECT 1 FROM creditos_cliente WHERE id_pedido = %s AND tipo = 'USADO'", (id_pedido,))
    if cur.fetchone():
        return 0.0
    disponivel = saldo(cur, id_unidade, tel)
    if disponivel <= 0:
        return 0.0
    cur.execute("""SELECT id, valor, parcela FROM contas_receber
                    WHERE id_pedido = %s AND situacao = 'ABERTO'
                    ORDER BY pagar_antes DESC, vencimento, id FOR UPDATE""", (id_pedido,))
    resta, usado = disponivel, _ZERO
    for t in cur.fetchall():
        if resta <= 0:
            break
        valor = dec(t["valor"])
        uso = min(resta, valor)
        if uso == valor:
            cur.execute("""UPDATE contas_receber SET situacao = 'CANCELADO', cancelado_em = now(), cancelado_por = %s,
                                  motivo_cancelamento = 'Pago com o crédito do cliente', atualizado_em = now()
                            WHERE id = %s""", (id_usuario, t["id"]))
        else:
            cur.execute("""UPDATE contas_receber SET valor = valor - %s,
                                  observacao = left(concat_ws(' · ', observacao, %s), 300), atualizado_em = now()
                            WHERE id = %s""", (uso, f"R$ {uso} abatidos do crédito do cliente", t["id"]))
        resta -= uso
        usado += uso
    if usado <= 0:
        return 0.0
    hoje = relogio.hoje_da_casa()
    cur.execute(
        """INSERT INTO contas_receber (id_unidade, origem, id_pedido, parcela, pagar_antes, trava_entrega, cliente,
                                       descricao, valor, vencimento, situacao, recebido_em, forma, recebido_por,
                                       recebido_registro, observacao, criado_por)
           SELECT %s, 'PEDIDO', %s, 'CREDITO', false, false, %s, %s, %s, %s, 'RECEBIDO', %s, 'CREDITO', %s, now(),
                  'Crédito de pedido cancelado', %s
           RETURNING id""",
        (id_unidade, id_pedido, (p["nome"] or "")[:120] or None, f"Pedido {p['numero']} · crédito do cliente",
         usado, hoje, hoje, id_usuario, id_usuario))
    id_titulo = cur.fetchone()["id"]
    cur.execute("""INSERT INTO creditos_cliente (id_unidade, telefone, nome, tipo, valor, id_pedido, id_titulo,
                                                 motivo, criado_por)
                   VALUES (%s, %s, %s, 'USADO', %s, %s, %s, %s, %s)""",
                (id_unidade, tel, (p["nome"] or "")[:120] or None, usado, id_pedido, id_titulo,
                 f"Abatido no pedido {p['numero']}", id_usuario))
    # O pedido acompanha: pago se não falta nada, histórico, e a OS nasce se o crédito cobriu o sinal.
    from services import contas_receber
    contas_receber._depois_no_pedido(cur, {id_pedido}, id_usuario, "RECEBIDO",
                                     {id_pedido: {"parcelas": ["Crédito"], "valor": float(usado), "forma": "CREDITO",
                                                  "dia": hoje.isoformat()}})
    return float(usado)


def devolver(cur, id_unidade: int, id_usuario: int, telefone: str, valor: Decimal, motivo: str) -> dict:
    """A casa devolveu o dinheiro (ou corrige um engano): baixa do saldo, com motivo. Nunca além do saldo."""
    tel = chave(telefone)
    if not tel:
        raise HTTPException(status_code=422, detail="Telefone inválido.")
    _travar(cur, id_unidade, tel)
    s = saldo(cur, id_unidade, tel)
    valor = dec(valor).quantize(_CENTAVO)
    if valor <= 0 or valor > s:
        raise HTTPException(status_code=409, detail=f"O crédito deste cliente é de R$ {s}: devolva até esse valor.")
    cur.execute("SELECT nome FROM creditos_cliente WHERE id_unidade = %s AND telefone = %s ORDER BY id DESC LIMIT 1",
                (id_unidade, tel))
    r = cur.fetchone()
    cur.execute("""INSERT INTO creditos_cliente (id_unidade, telefone, nome, tipo, valor, motivo, criado_por)
                   VALUES (%s, %s, %s, 'DEVOLVIDO', %s, %s, %s) RETURNING id""",
                (id_unidade, tel, r["nome"] if r else None, valor, motivo.strip()[:300], id_usuario))
    return {"id": cur.fetchone()["id"], "saldo": float(s - valor),
            "message": f"R$ {valor} devolvidos; o crédito agora é de R$ {s - valor}."}


def lista(cur, lojas: list[int], todos: bool = False, busca: str | None = None) -> list[dict]:
    """Quem tem crédito (ou teve, com `todos`), por loja e telefone, com os movimentos."""
    termo = f"%{busca.strip()}%" if busca and busca.strip() else None
    cur.execute(
        """SELECT c.id_unidade, coalesce(un.apelido, un.nome) AS loja, c.telefone,
                  (array_agg(c.nome ORDER BY c.id DESC) FILTER (WHERE c.nome IS NOT NULL))[1] AS nome,
                  sum(c.valor) FILTER (WHERE c.tipo = 'GERADO') AS gerado,
                  coalesce(sum(c.valor) FILTER (WHERE c.tipo = 'USADO'), 0) AS usado,
                  coalesce(sum(c.valor) FILTER (WHERE c.tipo = 'DEVOLVIDO'), 0) AS devolvido,
                  sum(CASE WHEN c.tipo = 'GERADO' THEN c.valor ELSE -c.valor END) AS saldo,
                  max(c.criado_em) AS ultimo
             FROM creditos_cliente c JOIN unidades un ON un.id = c.id_unidade
            WHERE c.id_unidade = ANY(%(u)s)
            GROUP BY c.id_unidade, un.apelido, un.nome, c.telefone
           HAVING (%(todos)s OR sum(CASE WHEN c.tipo = 'GERADO' THEN c.valor ELSE -c.valor END) > 0)
              AND (%(t)s::text IS NULL OR c.telefone ILIKE %(t)s
                   OR bool_or(c.nome ILIKE %(t)s))
            ORDER BY max(c.criado_em) DESC""",
        {"u": lojas, "todos": todos, "t": termo})
    linhas = [dict(r) for r in cur.fetchall()]
    if not linhas:
        return []
    cur.execute(
        """SELECT c.id_unidade, c.telefone, c.tipo, c.valor, c.motivo, c.criado_em, c.id_pedido, p.numero,
                  u.nome AS por
             FROM creditos_cliente c LEFT JOIN pedidos p ON p.id = c.id_pedido
             LEFT JOIN usuarios u ON u.id = c.criado_por
            WHERE c.id_unidade = ANY(%s) AND c.telefone = ANY(%s) ORDER BY c.id""",
        (lojas, [l["telefone"] for l in linhas]))
    movs: dict[tuple, list] = {}
    for m in cur.fetchall():
        movs.setdefault((m["id_unidade"], m["telefone"]), []).append(
            {"tipo": m["tipo"], "valor": float(m["valor"]), "motivo": m["motivo"], "quando": m["criado_em"],
             "id_pedido": m["id_pedido"], "numero": m["numero"], "por": m["por"]})
    return [{**l, **{k: float(l[k]) for k in ("gerado", "usado", "devolvido", "saldo")},
             "movimentos": movs.get((l["id_unidade"], l["telefone"]), [])} for l in linhas]
