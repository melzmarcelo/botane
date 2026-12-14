"""A ordem de serviço do pedido (migração 218, etapa 3 do estudo de pedidos, 14/12/2026).

🔑 Decisões do dono (`docs/pedidos-os-estudo.md`):
- **Nasce com o pagamento** (2): quando o pedido confirmado não tem mais nada a pagar ANTES (o sinal, o tudo-no-pedido,
  o Pix do app) — ou quando o gerente libera. Tudo na entrega e faturado: nasce na confirmação.
- **Uma por pedido** (4), com blocos por setor, como o modelo impresso do dono. O número é o do pedido.
- **Só checklist** (5): marcar não lança produção nem mexe no estoque.
- **Impressão sem valores** (11): só a SITUAÇÃO do pagamento ("restante na retirada"), nunca quanto.
- Todas as linhas marcadas (os itens e a separação) = **PRONTA**, e o pedido passa a "aguardando entrega".
⚠️ O pedido da MESA não tem OS (sai pela comanda do PDV).
"""
from __future__ import annotations

from datetime import date, datetime

from fastapi import HTTPException

from services.custos import dec


SITUACOES = {"ABERTA": "Em produção", "PRONTA": "Pronta", "CANCELADA": "Cancelada"}
SEPARACAO = "Separação e embalagem — conferido, embalado e etiquetado (validade)"
_SEM_SETOR = "Outros"


def _num(v) -> float | None:
    return float(v) if v is not None else None


def _dia_da_entrega(quando) -> date:
    from services.pedidos import _fuso
    return quando.astimezone(_fuso()).date() if isinstance(quando, datetime) else quando


def _pode(cur, p: dict) -> tuple[bool, str]:
    """Pode ir à produção? Devolve (sim/não, o porquê)."""
    if p["situacao"] != "CONFIRMADO":
        return False, "Só pedido confirmado vai à produção."
    if p.get("modo") == "MESA":
        return False, "O pedido da mesa sai pela comanda do PDV."
    if p.get("liberado_em"):
        return True, ""
    cur.execute("""SELECT 1 FROM contas_receber WHERE id_pedido = %s AND situacao = 'ABERTO' AND pagar_antes
                   LIMIT 1""", (p["id"],))
    if cur.fetchone():
        return False, "O pedido está aguardando pagamento: receba o sinal (ou peça ao gerente para liberar)."
    return True, ""


def gerar_se_pode(cur, id_pedido: int, id_usuario: int | None) -> int | None:
    """🔑 Chamado onde o pedido pode ter ficado liberado para produzir: confirmar, criar (casa), receber, liberar.
    Idempotente: a OS é UNIQUE por pedido; devolve a que existe, ou None se ainda não pode."""
    cur.execute("SELECT id FROM ordens_servico WHERE id_pedido = %s", (id_pedido,))
    ja = cur.fetchone()
    if ja:
        return ja["id"]
    cur.execute("SELECT * FROM pedidos WHERE id = %s", (id_pedido,))
    p = cur.fetchone()
    if not p:
        return None
    p = dict(p)
    pode, _ = _pode(cur, p)
    if not pode:
        return None
    return _criar(cur, p, id_usuario)


def _criar(cur, p: dict, id_usuario: int | None) -> int:
    cur.execute(
        """INSERT INTO ordens_servico (id_unidade, id_pedido, produzir_em, criado_por)
           VALUES (%s, %s, %s, %s) ON CONFLICT (id_pedido) DO NOTHING RETURNING id""",
        (p["id_unidade"], p["id"], _dia_da_entrega(p["para_quando"]), id_usuario))
    r = cur.fetchone()
    if not r:      # duas chamadas ao mesmo tempo: a outra criou
        cur.execute("SELECT id FROM ordens_servico WHERE id_pedido = %s", (p["id"],))
        return cur.fetchone()["id"]
    id_os = r["id"]
    # O setor que produz: o de PRODUÇÃO do produto, senão o do produto. Item livre fica sem setor ("Outros").
    cur.execute(
        """INSERT INTO ordem_servico_itens (id_os, tipo, id_pedido_item, id_produto, nome, quantidade, observacao,
                                           id_setor, setor, ordem)
           SELECT %s, 'ITEM', i.id, i.id_produto, i.nome, i.quantidade, i.observacao,
                  s.id, s.nome, i.ordem
             FROM pedido_itens i
             LEFT JOIN produtos pr ON pr.id = i.id_produto
             LEFT JOIN setores s ON s.id = coalesce(pr.id_setor_producao, pr.id_setor)
            WHERE i.id_pedido = %s ORDER BY i.ordem, i.id""", (id_os, p["id"]))
    cur.execute("""INSERT INTO ordem_servico_itens (id_os, tipo, nome, ordem)
                   VALUES (%s, 'SEPARACAO', %s, 100000)""", (id_os, SEPARACAO))
    from services.pedidos import _historico
    _historico(cur, p["id"], "OS_GERADA", None, None, {"os": p["numero"]}, id_usuario)
    # 🔑 219 (etapa 4): "OS nova no setor — com a data de produção". Nunca derruba o fato (savepoint no avisar).
    from services import notificacoes_loja
    prod = _dia_da_entrega(p["para_quando"])
    notificacoes_loja.avisar(cur, p["id_unidade"], "os_nova",
                             [p["numero"], notificacoes_loja.loja(cur, p["id_unidade"]), p["nome"], f"{prod:%d/%m}"],
                             f"os{id_os}", detalhe=lambda: _lista_para_email(cur, id_os))
    return id_os


def _lista_para_email(cur, id_os: int) -> str:
    """O e-mail do aviso leva os itens por setor (o WhatsApp não tem onde)."""
    linhas = []
    for i in _itens(cur, [id_os]).get(id_os, []):
        if i["tipo"] == "ITEM":
            linhas.append(f"{i['setor']} · {_qtd(i['quantidade'])} {i['nome']}" + (f" (obs.: {i['observacao']})" if i["observacao"] else ""))
    return "Itens:\n" + "\n".join(linhas)


def _qtd(v) -> str:
    if v is None:
        return ""
    t = f"{float(v):.3f}".rstrip("0").rstrip(".")
    return t.replace(".", ",")


def gerar(cur, id_unidade: int, id_pedido: int, id_usuario: int) -> dict:
    """O botão "Gerar OS" — para o pedido que já estava aberto antes da 218, ou quando a geração não aconteceu."""
    cur.execute("SELECT * FROM pedidos WHERE id = %s AND id_unidade = %s FOR UPDATE", (id_pedido, id_unidade))
    p = cur.fetchone()
    if not p:
        raise HTTPException(status_code=404, detail="Pedido não encontrado nesta loja.")
    cur.execute("SELECT id FROM ordens_servico WHERE id_pedido = %s", (id_pedido,))
    ja = cur.fetchone()
    if ja:
        return obter(cur, id_unidade, ja["id"])
    pode, motivo = _pode(cur, dict(p))
    if not pode:
        raise HTTPException(status_code=409, detail=motivo)
    return obter(cur, id_unidade, _criar(cur, dict(p), id_usuario))


def cancelar_do_pedido(cur, id_pedido: int) -> None:
    cur.execute("""UPDATE ordens_servico SET situacao = 'CANCELADA', cancelada_em = now(), atualizado_em = now()
                    WHERE id_pedido = %s AND situacao <> 'CANCELADA'""", (id_pedido,))


# ---------------------------------------------------------------- leitura

_CAB = """
    SELECT o.id, o.id_unidade, o.id_pedido, o.situacao, o.produzir_em, o.observacao, o.criado_em, o.pronta_em,
           (SELECT coalesce(un.apelido, un.nome) FROM unidades un WHERE un.id = o.id_unidade) AS loja,
           p.numero, p.nome AS cliente, p.telefone, p.modo, p.endereco, p.para_quando, p.situacao AS pedido_situacao,
           p.observacao AS pedido_observacao, p.canal, p.origem, p.condicao_pagamento, p.pago_em, p.pago_como,
           p.liberado_em, p.entregue_em,
           up.nome AS pronta_por_nome,
           (SELECT count(*) FROM ordem_servico_itens i WHERE i.id_os = o.id) AS linhas,
           (SELECT count(*) FROM ordem_servico_itens i WHERE i.id_os = o.id AND i.feito_em IS NOT NULL) AS feitas
      FROM ordens_servico o
      JOIN pedidos p ON p.id = o.id_pedido
      LEFT JOIN usuarios up ON up.id = o.pronta_por"""


def _itens(cur, ids_os: list[int]) -> dict[int, list[dict]]:
    if not ids_os:
        return {}
    cur.execute(
        """SELECT i.id, i.id_os, i.tipo, i.id_produto, i.nome, i.quantidade, i.observacao, i.id_setor,
                  coalesce(i.setor, CASE WHEN i.tipo = 'ITEM' THEN %s END) AS setor, i.feito_em, u.nome AS feito_por_nome
             FROM ordem_servico_itens i LEFT JOIN usuarios u ON u.id = i.feito_por
            WHERE i.id_os = ANY(%s)
            ORDER BY i.id_os, (i.tipo = 'SEPARACAO'), i.setor NULLS LAST, i.ordem, i.id""", (_SEM_SETOR, ids_os))
    por: dict[int, list[dict]] = {}
    for r in cur.fetchall():
        por.setdefault(r["id_os"], []).append({**dict(r), "quantidade": _num(r["quantidade"])})
    return por


def _pagamento(cur, o: dict) -> dict:
    """🔑 Decisão 11: a SITUAÇÃO do pagamento, sem valores — para quem entrega saber se há o que receber."""
    lugar = "na entrega" if o["modo"] == "ENTREGA" else "na retirada"
    cur.execute("""SELECT parcela, situacao, trava_entrega, vencimento FROM contas_receber
                    WHERE id_pedido = %s AND situacao <> 'CANCELADO'""", (o["id_pedido"],))
    ts = cur.fetchall()
    abertos = [t for t in ts if t["situacao"] == "ABERTO"]
    if o.get("pago_em") or (ts and not abertos):
        from services.contas_receber import FORMAS
        return {"titulo": "PAGO", "detalhe": FORMAS.get(o.get("pago_como") or "", "") or "", "receber": False}
    if not ts:
        return {"titulo": "PAGAMENTO", "detalhe": "a combinar", "receber": False}
    if all(not t["trava_entrega"] for t in abertos):
        venc = min(t["vencimento"] for t in abertos)
        return {"titulo": "FATURADO", "detalhe": f"vence {venc:%d/%m} · entregar sem receber", "receber": False}
    sinal = any(t["parcela"] == "SINAL" and t["situacao"] == "RECEBIDO" for t in ts)
    if o.get("liberado_em"):
        return {"titulo": "RECEBER", "detalhe": f"liberado pelo gerente · combinar {lugar}", "receber": True}
    return {"titulo": "RECEBER", "detalhe": f"restante {lugar}" + (" · sinal já pago" if sinal else ""),
            "receber": True}


def _linha(cur, r: dict, itens: list[dict]) -> dict:
    return {**dict(r), "situacao_rotulo": SITUACOES[r["situacao"]], "itens": itens,
            "pagamento": _pagamento(cur, dict(r))}


def listar(cur, lojas: list[int], de: date | None, ate: date | None, situacao: str = "abertas",
           busca: str | None = None) -> list[dict]:
    """O calendário: as OS pelo dia de produzir, com as linhas (o checklist)."""
    filtros = {"abertas": "o.situacao = 'ABERTA'", "prontas": "o.situacao = 'PRONTA'",
               "ativas": "o.situacao <> 'CANCELADA'", "todas": "true"}
    if situacao not in filtros:
        raise HTTPException(status_code=400, detail="Situação inválida.")
    termo = f"%{busca.strip()}%" if busca and busca.strip() else None
    numero = int(busca) if busca and busca.strip().isdigit() else None
    cur.execute(
        _CAB + f"""
         WHERE o.id_unidade = ANY(%s) AND {filtros[situacao]}
           AND (%s::date IS NULL OR o.produzir_em >= %s) AND (%s::date IS NULL OR o.produzir_em <= %s)
           AND (%s::text IS NULL OR p.nome ILIKE %s OR p.numero = %s)
         ORDER BY o.produzir_em, p.para_quando, p.numero LIMIT 500""",
        (lojas, de, de, ate, ate, termo, termo, numero))
    cabs = [dict(r) for r in cur.fetchall()]
    itens = _itens(cur, [c["id"] for c in cabs])
    return [_linha(cur, c, itens.get(c["id"], [])) for c in cabs]


def obter(cur, id_unidade: int, id_os: int) -> dict:
    cur.execute(_CAB + " WHERE o.id = %s AND o.id_unidade = %s", (id_os, id_unidade))
    r = cur.fetchone()
    if not r:
        raise HTTPException(status_code=404, detail="Ordem de serviço não encontrada nesta loja.")
    return _linha(cur, dict(r), _itens(cur, [id_os]).get(id_os, []))


def do_pedido(cur, id_pedido: int) -> dict | None:
    """O resumo da OS no detalhe do pedido."""
    cur.execute(_CAB + " WHERE o.id_pedido = %s", (id_pedido,))
    r = cur.fetchone()
    return ({"id": r["id"], "situacao": r["situacao"], "situacao_rotulo": SITUACOES[r["situacao"]],
             "produzir_em": r["produzir_em"], "linhas": r["linhas"], "feitas": r["feitas"]} if r else None)


def por_produto(cur, lojas: list[int], de: date | None, ate: date | None, id_setor: int | None = None) -> list[dict]:
    """🔑 "Duas OS com o mesmo produto = produz uma vez": as linhas de ITEM das OS em aberto e prontas, somadas por
    produto (o item livre, pelo nome), com cada OS embaixo. Marcar a linha marca todas."""
    cur.execute(
        """SELECT i.id, i.id_produto, i.nome, i.quantidade, i.observacao, i.id_setor,
                  coalesce(i.setor, %s) AS setor, i.feito_em, o.id AS id_os, o.produzir_em, o.situacao AS os_situacao,
                  p.numero, p.nome AS cliente, p.para_quando
             FROM ordem_servico_itens i
             JOIN ordens_servico o ON o.id = i.id_os
             JOIN pedidos p ON p.id = o.id_pedido
            WHERE o.id_unidade = ANY(%s) AND o.situacao <> 'CANCELADA' AND i.tipo = 'ITEM'
              AND (%s::date IS NULL OR o.produzir_em >= %s) AND (%s::date IS NULL OR o.produzir_em <= %s)
              AND (%s::int IS NULL OR i.id_setor = %s)
            ORDER BY o.produzir_em, p.numero""",
        (_SEM_SETOR, lojas, de, de, ate, ate, id_setor, id_setor))
    grupos: dict[str, dict] = {}
    for r in cur.fetchall():
        chave = f"p{r['id_produto']}" if r["id_produto"] else f"l{r['nome'].strip().lower()}"
        g = grupos.setdefault(chave, {"chave": chave, "id_produto": r["id_produto"], "nome": r["nome"],
                                      "setor": r["setor"], "total": 0.0, "pendente": 0.0, "linhas": []})
        q = _num(r["quantidade"]) or 0.0
        g["total"] += q
        if not r["feito_em"]:
            g["pendente"] += q
        g["linhas"].append({"id": r["id"], "id_os": r["id_os"], "numero": r["numero"], "cliente": r["cliente"],
                            "quantidade": q, "observacao": r["observacao"], "produzir_em": r["produzir_em"],
                            "para_quando": r["para_quando"], "feito": r["feito_em"] is not None})
    # 🔑 219: a capacidade do dia — só quando a vista é de UMA loja (a capacidade é da loja).
    if len(lojas) == 1:
        caps = {c["id_produto"]: c["quantidade"] for c in capacidades(cur, lojas[0])}
        ids = [g["id_produto"] for g in grupos.values() if g["id_produto"] in caps]
        excesso: dict[int, list] = {}
        for o in _ocupacao(cur, lojas[0], ids, de, ate):
            if o["total"] > dec(caps[o["id_produto"]]):
                excesso.setdefault(o["id_produto"], []).append({"dia": o["dia"], "total": _num(o["total"])})
        for g in grupos.values():
            g["capacidade"] = caps.get(g["id_produto"])
            g["excessos"] = sorted(excesso.get(g["id_produto"], []), key=lambda x: x["dia"])
    return sorted(grupos.values(), key=lambda g: (g["pendente"] == 0, g["setor"] or "~", g["nome"].lower()))


# ---------------------------------------------------------------- o checklist

def marcar(cur, id_unidade: int, id_usuario: int, ids: list[int], feito: bool) -> dict:
    """Marca (ou desmarca) linhas — de uma OS ou de várias (a linha do "por produto"). Recalcula cada OS: tudo marcado
    = PRONTA (o pedido passa a "aguardando entrega"); desmarcar uma linha de OS pronta a reabre."""
    if not ids:
        raise HTTPException(status_code=400, detail="Escolha pelo menos uma linha.")
    cur.execute(
        """SELECT i.id, i.id_os, o.situacao FROM ordem_servico_itens i JOIN ordens_servico o ON o.id = i.id_os
            WHERE i.id = ANY(%s) AND o.id_unidade = %s ORDER BY i.id FOR UPDATE OF i""",
        (sorted(set(ids)), id_unidade))
    linhas = cur.fetchall()
    if len(linhas) != len(set(ids)):
        raise HTTPException(status_code=404, detail="Linha não encontrada nesta loja.")
    if any(l["situacao"] == "CANCELADA" for l in linhas):
        raise HTTPException(status_code=409, detail="A OS foi cancelada (o pedido foi cancelado).")
    cur.execute(
        """UPDATE ordem_servico_itens SET feito_em = CASE WHEN %s THEN coalesce(feito_em, now()) END,
                  feito_por = CASE WHEN %s THEN coalesce(feito_por, %s) END
            WHERE id = ANY(%s)""", (feito, feito, id_usuario, [l["id"] for l in linhas]))
    mudaram = []
    for id_os in sorted({l["id_os"] for l in linhas}):
        mudaram += _recalcular(cur, id_os, id_usuario)
    n = len(linhas)
    msg = (f"{n} linha(s) marcada(s)." if feito else f"{n} linha(s) desmarcada(s).")
    if mudaram:
        msg += " " + " ".join(mudaram)
    return {"message": msg}


def _recalcular(cur, id_os: int, id_usuario: int) -> list[str]:
    cur.execute("""SELECT o.situacao, o.id_pedido, p.numero,
                          bool_and(i.feito_em IS NOT NULL) AS tudo
                     FROM ordens_servico o JOIN pedidos p ON p.id = o.id_pedido
                     JOIN ordem_servico_itens i ON i.id_os = o.id
                    WHERE o.id = %s GROUP BY o.situacao, o.id_pedido, p.numero""", (id_os,))
    r = cur.fetchone()
    from services.pedidos import _historico
    if r["tudo"] and r["situacao"] == "ABERTA":
        cur.execute("""UPDATE ordens_servico SET situacao = 'PRONTA', pronta_em = now(), pronta_por = %s,
                              atualizado_em = now() WHERE id = %s""", (id_usuario, id_os))
        _historico(cur, r["id_pedido"], "OS_PRONTA", None, None, {"os": r["numero"]}, id_usuario)
        _avisar_pronto(cur, r["id_pedido"])
        return [f"OS {r['numero']} pronta: o pedido está aguardando entrega."]
    if not r["tudo"] and r["situacao"] == "PRONTA":
        cur.execute("""UPDATE ordens_servico SET situacao = 'ABERTA', pronta_em = NULL, pronta_por = NULL,
                              atualizado_em = now() WHERE id = %s""", (id_os,))
        _historico(cur, r["id_pedido"], "OS_REABERTA", None, None, {"os": r["numero"]}, id_usuario)
        return [f"OS {r['numero']} voltou para produção."]
    return []


def _avisar_pronto(cur, id_pedido: int) -> None:
    """🔑 219: "Pedido pronto — para o salão/entrega" (equipe) e, na retirada, "pronto para retirar" (cliente).
    Uma vez por pedido: reabrir e fechar de novo não repete (a chave das filas)."""
    from services import notificacoes_loja, whatsapp
    from services.pedidos import _fuso
    cur.execute("SELECT id, id_unidade, numero, nome, modo, para_quando FROM pedidos WHERE id = %s", (id_pedido,))
    p = cur.fetchone()
    q = p["para_quando"].astimezone(_fuso())
    quando = ("retirada" if p["modo"] != "ENTREGA" else "entrega") + f" {q:%d/%m} às {q:%H:%M}"
    notificacoes_loja.avisar(cur, p["id_unidade"], "pedido_pronto",
                             [p["numero"], notificacoes_loja.loja(cur, p["id_unidade"]), p["nome"], quando],
                             f"pedido{id_pedido}")
    if p["modo"] == "RETIRADA":
        whatsapp.pedido_pronto(cur, p["id_unidade"], id_pedido)


# ---------------------------------------------------------------- 219: a capacidade do dia

def capacidades(cur, id_unidade: int) -> list[dict]:
    cur.execute("""SELECT c.id_produto, pr.nome, c.quantidade FROM capacidade_producao c
                     JOIN produtos pr ON pr.id = c.id_produto
                    WHERE c.id_unidade = %s ORDER BY pr.nome""", (id_unidade,))
    return [{**dict(r), "quantidade": _num(r["quantidade"])} for r in cur.fetchall()]


def definir_capacidade(cur, id_unidade: int, id_usuario: int, id_produto: int, quantidade) -> dict:
    """Quanto a casa dá conta de produzir por dia, para os pedidos. Vazio (ou zero) tira o limite."""
    cur.execute("SELECT nome FROM produtos WHERE id = %s", (id_produto,))
    pr = cur.fetchone()
    if not pr:
        raise HTTPException(status_code=404, detail="Produto não encontrado.")
    if not quantidade or float(quantidade) <= 0:
        cur.execute("DELETE FROM capacidade_producao WHERE id_unidade = %s AND id_produto = %s", (id_unidade, id_produto))
        return {"message": f"{pr['nome']}: sem limite por dia."}
    cur.execute("""INSERT INTO capacidade_producao (id_unidade, id_produto, quantidade, atualizado_por)
                   VALUES (%s, %s, %s, %s)
                   ON CONFLICT (id_unidade, id_produto) DO UPDATE
                      SET quantidade = EXCLUDED.quantidade, atualizado_por = EXCLUDED.atualizado_por,
                          atualizado_em = now()""", (id_unidade, id_produto, quantidade, id_usuario))
    return {"message": f"{pr['nome']}: até {_qtd(quantidade)} por dia."}


_OCUPACAO = """
    SELECT i.id_produto, coalesce(os.produzir_em, (p.para_quando AT TIME ZONE 'America/Sao_Paulo')::date) AS dia,
           sum(i.quantidade) AS total, count(DISTINCT p.id) AS pedidos
      FROM pedido_itens i
      JOIN pedidos p ON p.id = i.id_pedido
      LEFT JOIN ordens_servico os ON os.id_pedido = p.id
     WHERE p.id_unidade = %s AND p.situacao IN ('NOVO', 'CONFIRMADO') AND p.modo <> 'MESA'
       AND (os.id IS NULL OR os.situacao <> 'CANCELADA') AND i.id_produto = ANY(%s)"""


def _ocupacao(cur, id_unidade: int, produtos: list[int], de: date | None, ate: date | None) -> list[dict]:
    """🔑 A soma de cada produto por DIA DE PRODUZIR (o da OS; sem OS ainda, o da entrega), nos pedidos vivos —
    inclusive os que aguardam pagamento: também vão ocupar a bancada."""
    if not produtos:
        return []
    cur.execute(f"""SELECT * FROM ({_OCUPACAO} GROUP BY 1, 2) x
                     WHERE (%s::date IS NULL OR dia >= %s) AND (%s::date IS NULL OR dia <= %s)""",
                (id_unidade, produtos, de, de, ate, ate))
    return [dict(r) for r in cur.fetchall()]


def excessos_do_pedido(cur, id_unidade: int, id_pedido: int) -> list[dict]:
    """Os produtos DESTE pedido que, somados aos outros pedidos do mesmo dia, passam da capacidade."""
    caps = {c["id_produto"]: c for c in capacidades(cur, id_unidade)}
    if not caps:
        return []
    cur.execute("""SELECT DISTINCT i.id_produto,
                          coalesce(os.produzir_em, (p.para_quando AT TIME ZONE 'America/Sao_Paulo')::date) AS dia
                     FROM pedido_itens i JOIN pedidos p ON p.id = i.id_pedido
                     LEFT JOIN ordens_servico os ON os.id_pedido = p.id
                    WHERE p.id = %s AND i.id_produto = ANY(%s)""", (id_pedido, list(caps)))
    meus = [dict(r) for r in cur.fetchall()]
    if not meus:
        return []
    dia = meus[0]["dia"]
    saida = []
    for o in _ocupacao(cur, id_unidade, [m["id_produto"] for m in meus], dia, dia):
        c = caps[o["id_produto"]]
        if o["total"] > dec(c["quantidade"]):
            saida.append({"id_produto": o["id_produto"], "nome": c["nome"], "dia": o["dia"],
                          "total": _num(o["total"]), "capacidade": c["quantidade"], "pedidos": o["pedidos"]})
    return saida


def alterar(cur, id_unidade: int, id_os: int, produzir_em: date, observacao: str | None) -> dict:
    o = obter(cur, id_unidade, id_os)
    if o["situacao"] == "CANCELADA":
        raise HTTPException(status_code=409, detail="A OS foi cancelada.")
    cur.execute("""UPDATE ordens_servico SET produzir_em = %s, observacao = %s, atualizado_em = now()
                    WHERE id = %s""", (produzir_em, (observacao or "").strip()[:500] or None, id_os))
    return obter(cur, id_unidade, id_os)


# ---------------------------------------------------------------- o papel

def pdf(cur, id_unidade: int, id_os: int, id_setor: int | None = None) -> tuple[bytes, str]:
    """🔑 O modelo do dono (OS_Denis): data e horário, cliente, PAGAMENTO (situação, sem valor), entrega, blocos por
    setor com caixa de marcar, observações e responsável / conferido por / hora de saída.
    ⚠️ Decisão 11: NENHUM valor monetário. Com `id_setor`, a folha leva só a parte daquele setor."""
    from io import BytesIO

    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    from services import pedidos
    from services.exportacao import _figura
    from services.exportacao_catalogo import papel_timbrado

    o = obter(cur, id_unidade, id_os)
    emp = papel_timbrado(cur)
    azul = colors.HexColor("#1F2D5C")
    vinho = colors.HexColor("#8A2B1E")
    cinza = colors.HexColor("#5A5F6E")
    cores = [azul, colors.HexColor("#7A3B12"), colors.HexColor("#2E5E3A"), colors.HexColor("#5B2C6F")]
    base = ParagraphStyle("b", fontName="Helvetica", fontSize=10, leading=13)
    rot = ParagraphStyle("r", parent=base, fontName="Helvetica-Bold", fontSize=7.5, leading=10, textColor=cinza)
    forte = ParagraphStyle("f", parent=base, fontName="Helvetica-Bold", fontSize=14, leading=17, textColor=azul)
    peq = ParagraphStyle("p", parent=base, fontSize=8.5, leading=11, textColor=cinza)
    titulo = ParagraphStyle("t", parent=base, fontName="Helvetica-Bold", fontSize=20, leading=24, textColor=azul,
                            alignment=2)
    dir_ = ParagraphStyle("d", parent=base, alignment=2)
    item_q = ParagraphStyle("q", parent=base, fontName="Helvetica-Bold", fontSize=17, leading=20)
    item_n = ParagraphStyle("n", parent=base, fontSize=13, leading=16)

    largura = A4[0] - 30 * mm
    corpo = []
    logo = _figura(emp.get("logo"), alta=15 * mm)
    nome_casa = Paragraph(f"<b>{emp.get('nome') or ''}</b>", base)
    esquerda = nome_casa
    if logo:
        esquerda = Table([[logo, nome_casa]], colWidths=[logo.drawWidth + 4 * mm, largura * 0.5 - logo.drawWidth - 4 * mm])
        esquerda.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    canal = {"WHATSAPP": "WhatsApp", "TELEFONE": "telefone", "BALCAO": "balcão", "EMAIL": "e-mail"}.get(o["canal"] or "", "")
    origem = canal or {"SITE": "site", "CARDAPIO": "cardápio"}.get(o["origem"] or "", "")
    direita = [Paragraph("ORDEM DE SERVIÇO", titulo),
               Paragraph(f"Nº {o['numero']}" + (f" · {origem}" if origem else ""), dir_)]
    cab = Table([[esquerda, direita]], colWidths=[largura * 0.5, largura * 0.5])
    cab.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "BOTTOM"), ("LINEBELOW", (0, 0), (-1, 0), 1.5, azul),
                             ("BOTTOMPADDING", (0, 0), (-1, -1), 8), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                             ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
    corpo += [cab, Spacer(1, 5 * mm)]

    dias = ["Segunda-feira", "Terça-feira", "Quarta-feira", "Quinta-feira", "Sexta-feira", "Sábado", "Domingo"]
    q = o["para_quando"].astimezone(pedidos._fuso())
    prod = o["produzir_em"]
    pag = o["pagamento"]
    cor_pag = vinho if pag["receber"] else azul
    caixa_pag = [Paragraph(f"<font color='{cor_pag.hexval()}'><b>{pag['titulo']}</b></font>",
                           ParagraphStyle("pg", parent=forte, alignment=1, textColor=cor_pag)),
                 Paragraph(f"<font color='{cor_pag.hexval()}'>{pag['detalhe']}</font>",
                           ParagraphStyle("pd", parent=peq, alignment=1))]
    blocos = [
        [Paragraph("PRODUZIR", rot), Paragraph(f"{prod:%d/%m}", forte), Paragraph(dias[prod.weekday()], peq)],
        [Paragraph("ENTREGA" if o["modo"] == "ENTREGA" else "RETIRADA", rot), Paragraph(f"{q:%d/%m} · {q:%H:%M}", forte),
         Paragraph(dias[q.weekday()], peq)],
        [Paragraph("CLIENTE", rot), Paragraph(o["cliente"], ParagraphStyle("c", parent=forte, fontSize=12, leading=15)),
         Paragraph(_fone(o["telefone"]), peq)],
        caixa_pag,
    ]
    w = (largura - 6 * mm) / 4
    topo = Table([blocos], colWidths=[w] * 4)
    estilo = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 6),
              ("BOTTOMPADDING", (0, 0), (-1, -1), 8), ("LEFTPADDING", (0, 0), (-1, -1), 7)]
    for c in range(4):
        estilo.append(("BOX", (c, 0), (c, 0), 1.2 if c == 3 else 0.8, cor_pag if c == 3 else azul))
    topo.setStyle(TableStyle(estilo))
    corpo += [topo, Spacer(1, 4 * mm)]
    if o["modo"] == "ENTREGA" and o["endereco"]:
        end = Table([[Paragraph(f"<font size=7.5 color='#5A5F6E'><b>ENTREGA</b></font>&nbsp;&nbsp;<b>{o['endereco']}</b>", base)]],
                    colWidths=[largura])
        end.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.8, azul), ("TOPPADDING", (0, 0), (-1, -1), 6),
                                 ("BOTTOMPADDING", (0, 0), (-1, -1), 7), ("LEFTPADDING", (0, 0), (-1, -1), 8)]))
        corpo += [end, Spacer(1, 4 * mm)]

    itens = [i for i in o["itens"] if i["tipo"] == "ITEM" and (id_setor is None or i["id_setor"] == id_setor)]
    setores: dict[str, list[dict]] = {}
    for i in itens:
        setores.setdefault(i["setor"] or _SEM_SETOR, []).append(i)
    def caixa(feito: bool, cor):
        """A caixa de marcar do modelo do dono (com ✔ quando a linha já foi marcada na tela)."""
        c = Table([["X" if feito else ""]], colWidths=[5.5 * mm], rowHeights=[5.5 * mm])
        c.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 1, cor), ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                               ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("FONTSIZE", (0, 0), (-1, -1), 9),
                               ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 1)]))
        return c

    for n, (nome, linhas) in enumerate(setores.items()):
        cor = cores[n % len(cores)]
        dados = [[Paragraph(f"<font color='{cor.hexval()}'><b>{nome.upper()}</b></font>",
                            ParagraphStyle("s", parent=base, fontSize=12, leading=15)), "",
                  Paragraph(f"{len(linhas)} {'item' if len(linhas) == 1 else 'itens'}",
                            ParagraphStyle("si", parent=peq, alignment=2))]]
        for i in linhas:
            nome_i = i["nome"] + (f"<br/><font size=9 color='#5A5F6E'>obs.: {i['observacao']}</font>" if i["observacao"] else "")
            dados.append([caixa(bool(i["feito_em"]), cor),
                          Paragraph(f"<font color='{cor.hexval()}'>{pedidos._qtd_texto(i['quantidade'])}</font>", item_q),
                          Paragraph(nome_i, item_n)])
        t = Table(dados, colWidths=[10 * mm, 18 * mm, largura - 28 * mm])
        st = [("BOX", (0, 0), (-1, -1), 1, cor), ("LINEBELOW", (0, 0), (-1, 0), 1, cor), ("SPAN", (0, 0), (1, 0)),
              ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 7),
              ("BOTTOMPADDING", (0, 0), (-1, -1), 7), ("LEFTPADDING", (0, 1), (0, -1), 6)]
        for k in range(1, len(dados) - 1):
            st.append(("LINEBELOW", (0, k), (-1, k), 0.4, colors.HexColor("#C9CEDD")))
        t.setStyle(TableStyle(st))
        corpo += [t, Spacer(1, 4 * mm)]

    if id_setor is None:
        sep = next((i for i in o["itens"] if i["tipo"] == "SEPARACAO"), None)
        if sep:
            t = Table([[Paragraph("<b>SEPARAÇÃO E EMBALAGEM</b>", ParagraphStyle("se", parent=base, textColor=cinza)),
                        caixa(bool(sep["feito_em"]), cinza),
                        Paragraph("Conferido, embalado e etiquetado (validade)", base)]],
                      colWidths=[55 * mm, 9 * mm, largura - 64 * mm])
            t.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.8, cinza), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                                   ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7)]))
            corpo += [t, Spacer(1, 4 * mm)]
    obs = "<br/>".join(x for x in (o["pedido_observacao"], o["observacao"]) if x) or "&nbsp;"
    caixa_obs = Table([[Paragraph("OBSERVAÇÕES", rot)], [Paragraph(obs, base)]], colWidths=[largura],
                      rowHeights=[None, 26 * mm])
    caixa_obs.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.6, cinza), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                                   ("LEFTPADDING", (0, 0), (-1, -1), 8)]))
    corpo += [caixa_obs, Spacer(1, 16 * mm)]
    # Três linhas de assinatura separadas (as colunas de 8 mm entre elas ficam sem traço).
    col = (largura - 16 * mm) / 3
    ass = Table([["RESPONSÁVEL", "", "CONFERIDO POR", "", "HORA DE SAÍDA"]],
                colWidths=[col, 8 * mm, col, 8 * mm, col])
    ass.setStyle(TableStyle([("LINEABOVE", (0, 0), (0, 0), 1, azul), ("LINEABOVE", (2, 0), (2, 0), 1, azul),
                             ("LINEABOVE", (4, 0), (4, 0), 1, azul), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                             ("FONTNAME", (0, 0), (-1, -1), "Helvetica-Bold"),
                             ("FONTSIZE", (0, 0), (-1, -1), 7.5), ("TEXTCOLOR", (0, 0), (-1, -1), azul)]))
    corpo.append(ass)
    agora = datetime.now(pedidos._fuso())
    corpo += [Spacer(1, 4 * mm), Paragraph(
        f"Emitida em {agora:%d/%m/%Y %H:%M}" + (" · só a parte de um setor" if id_setor else ""), peq)]

    buf = BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=14 * mm,
                      bottomMargin=12 * mm, title=f"OS {o['numero']}").build(corpo)
    return buf.getvalue(), f"os-{o['numero']}-{o['cliente'].split()[0].lower() if o['cliente'] else 'pedido'}.pdf"


def _fone(t: str | None) -> str:
    d = "".join(c for c in (t or "") if c.isdigit())
    if len(d) == 11:
        return f"({d[:2]}) {d[2:7]}-{d[7:]}"
    if len(d) == 10:
        return f"({d[:2]}) {d[2:6]}-{d[6:]}"
    return t or ""
