"""Orçamentos: a proposta antes do pedido (215, pedido do dono de 14/12/2026).

🔑 *"Quando por WhatsApp, existe uma etapa de orçamento, onde é montada uma proposta, gerado um PDF e enviado ao
cliente; este pode ir sofrendo alterações e ajustes até que seja aprovado e vire um pedido, que entra no fluxo."*

Situações:
    RASCUNHO ──enviar──▶ ENVIADO ──editar──▶ AJUSTE (versão nova) ──enviar──▶ ENVIADO …
        └──────────────────┴──aprovar (o usuário aponta, decisão 9)──▶ APROVADO → vira o pedido
                           └──recusar (com motivo)──▶ RECUSADO
    VENCIDO não é gravado: é o ENVIADO cuja validade (opcional, decisão 8) já passou — some sozinho se a casa
    estender a validade numa versão nova.

⚠️ **Versão enviada não se edita**: o que o cliente recebeu fica como recebeu. Editar depois de enviar cria a
versão seguinte (cópia + mudanças), e o PDF de cada versão continua saindo igual.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from io import BytesIO

from fastapi import HTTPException

from config import FUSO_DA_CASA
from services import pedidos_casa as casa

SITUACOES = {"RASCUNHO": "Rascunho", "ENVIADO": "Enviado", "AJUSTE": "Em ajuste", "APROVADO": "Aprovado",
             "RECUSADO": "Recusado", "VENCIDO": "Vencido"}
_FILTROS = {"abertos": "o.situacao IN ('RASCUNHO', 'ENVIADO', 'AJUSTE')",
            "aprovados": "o.situacao = 'APROVADO'",
            "recusados": "o.situacao IN ('RECUSADO', 'VENCIDO')",
            "todos": "true"}


def _hoje(cur) -> date:
    cur.execute("SELECT (now() AT TIME ZONE %s)::date AS d", (FUSO_DA_CASA,))
    return cur.fetchone()["d"]


def _num(v):
    return float(v) if v is not None else None


def _situacao(situacao: str, validade: date | None, hoje: date) -> str:
    return "VENCIDO" if situacao == "ENVIADO" and validade and validade < hoje else situacao


def _cab(cur, id_unidade: int, id_orc: int, travar: bool = False) -> dict:
    cur.execute("SELECT * FROM orcamentos WHERE id = %s AND id_unidade = %s" + (" FOR UPDATE" if travar else ""),
                (id_orc, id_unidade))
    o = cur.fetchone()
    if not o:
        raise HTTPException(status_code=404, detail="Orçamento não encontrado nesta loja")
    return dict(o)


def _versao(cur, id_orc: int, versao: int) -> dict:
    cur.execute("SELECT * FROM orcamento_versoes WHERE id_orcamento = %s AND versao = %s", (id_orc, versao))
    v = cur.fetchone()
    if not v:
        raise HTTPException(status_code=404, detail="Versão não encontrada")
    return dict(v)


def _itens(cur, id_versao: int) -> list[dict]:
    cur.execute("""SELECT id_produto, nome, quantidade, preco_unitario, total, observacao
                     FROM orcamento_itens WHERE id_versao = %s ORDER BY ordem, id""", (id_versao,))
    return [dict(r) for r in cur.fetchall()]


def _historico(cur, id_orc: int, acao: str, versao: int | None, detalhe: str | None, id_usuario: int | None):
    cur.execute("""INSERT INTO orcamento_historico (id_orcamento, acao, versao, detalhe, id_usuario)
                   VALUES (%s, %s, %s, %s, %s)""", (id_orc, acao, versao, (detalhe or None) and detalhe[:300],
                                                    id_usuario))


def _gravar_versao(cur, id_unidade: int, id_orc: int, versao: int, dados: dict, id_usuario: int,
                   id_existente: int | None = None) -> None:
    linhas, tot, _dq = casa.calcular(cur, id_unidade, dados)
    cond = casa.conferir_condicao(dados, tot["total"], _hoje(cur))
    valores = (tot["subtotal"], tot["taxa_entrega"], tot["desconto"], tot["total"], cond["condicao_pagamento"],
               cond["sinal_valor"], cond["meio_pagamento"], cond["faturado_vencimento"], dados.get("validade"),
               (dados.get("observacao") or "").strip()[:1000] or None, (dados.get("nota") or "").strip()[:300] or None,
               tot["taxa_montagem"], tot["desconto_quantidade"], bool(dados.get("aplicar_desconto_quantidade", True)))
    if id_existente:
        cur.execute("""UPDATE orcamento_versoes SET subtotal = %s, taxa_entrega = %s, desconto = %s, total = %s,
                              condicao_pagamento = %s, sinal_valor = %s, meio_pagamento = %s,
                              faturado_vencimento = %s, validade = %s, observacao = %s, nota = %s,
                              taxa_montagem = %s, desconto_quantidade = %s, aplicar_desconto_quantidade = %s
                        WHERE id = %s""", valores + (id_existente,))
        id_v = id_existente
        cur.execute("DELETE FROM orcamento_itens WHERE id_versao = %s", (id_v,))
    else:
        cur.execute("""INSERT INTO orcamento_versoes (subtotal, taxa_entrega, desconto, total, condicao_pagamento,
                              sinal_valor, meio_pagamento, faturado_vencimento, validade, observacao, nota,
                              taxa_montagem, desconto_quantidade, aplicar_desconto_quantidade,
                              id_orcamento, versao, criado_por)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
                    valores + (id_orc, versao, id_usuario))
        id_v = cur.fetchone()["id"]
    for l in linhas:
        cur.execute("""INSERT INTO orcamento_itens (id_versao, id_produto, nome, quantidade, preco_unitario, total,
                                                    observacao, ordem)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
                    (id_v, l["id_produto"], l["nome"], l["quantidade"], l["preco_unitario"], l["total"],
                     l["observacao"], l["ordem"]))


def _cabecalho_valido(dados: dict) -> dict:
    nome = (dados.get("nome") or "").strip()
    if not nome:
        raise HTTPException(status_code=400, detail="Informe o nome do cliente.")
    modo = dados.get("modo") or "RETIRADA"
    if modo not in ("RETIRADA", "ENTREGA"):
        raise HTTPException(status_code=400, detail="Modo inválido.")
    canal = dados.get("canal") or "WHATSAPP"
    if canal not in casa.CANAIS:
        raise HTTPException(status_code=400, detail="Canal inválido.")
    return {"nome": nome[:120], "telefone": casa.telefone_ou_nada(dados.get("telefone")),
            "ocasiao": (dados.get("ocasiao") or "").strip()[:160] or None, "canal": canal, "modo": modo,
            "endereco": ((dados.get("endereco") or "").strip()[:300] or None) if modo == "ENTREGA" else None,
            "para_quando": dados.get("para_quando")}


# ---------------------------------------------------------------- criar, ler, listar

def criar(cur, id_unidade: int, id_usuario: int, dados: dict) -> dict:
    cur.execute("SELECT id FROM orcamentos WHERE id_unidade = %s AND chave = %s", (id_unidade, dados["chave"]))
    ja = cur.fetchone()
    if ja:
        return obter(cur, id_unidade, ja["id"])
    cab = _cabecalho_valido(dados)
    cur.execute("SELECT pg_advisory_xact_lock(hashtext('orcamento_numero'), %s)", (id_unidade,))
    cur.execute("SELECT coalesce(max(numero), 0) + 1 AS n FROM orcamentos WHERE id_unidade = %s", (id_unidade,))
    numero = cur.fetchone()["n"]
    cur.execute(
        """INSERT INTO orcamentos (id_unidade, numero, id_cliente, nome, telefone, ocasiao, canal, modo, endereco,
                                   para_quando, chave, criado_por)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
        (id_unidade, numero, dados.get("id_cliente") or casa.id_cliente_pelo_telefone(cur, cab["telefone"]),
         cab["nome"], cab["telefone"], cab["ocasiao"], cab["canal"], cab["modo"], cab["endereco"],
         cab["para_quando"], dados["chave"], id_usuario))
    id_orc = cur.fetchone()["id"]
    _gravar_versao(cur, id_unidade, id_orc, 1, dados["versao"], id_usuario)
    _historico(cur, id_orc, "CRIADO", 1, None, id_usuario)
    return obter(cur, id_unidade, id_orc)


def _versao_completa(cur, v: dict) -> dict:
    return {"versao": v["versao"], "nota": v["nota"], "subtotal": _num(v["subtotal"]),
            "taxa_entrega": _num(v["taxa_entrega"]), "desconto": _num(v["desconto"]), "total": _num(v["total"]),
            # 🔑 221: a montagem do espaço e o desconto por quantidade (com a caixinha de cada versão).
            "taxa_montagem": _num(v["taxa_montagem"]), "desconto_quantidade": _num(v["desconto_quantidade"]),
            "aplicar_desconto_quantidade": v["aplicar_desconto_quantidade"],
            "condicao_pagamento": v["condicao_pagamento"],
            "condicao_rotulo": casa.CONDICOES[v["condicao_pagamento"]],
            "sinal_valor": _num(v["sinal_valor"]), "meio_pagamento": v["meio_pagamento"],
            "faturado_vencimento": v["faturado_vencimento"], "validade": v["validade"],
            "observacao": v["observacao"], "enviada_em": v["enviada_em"], "criado_em": v["criado_em"],
            "itens": [{**i, "quantidade": _num(i["quantidade"]), "preco_unitario": _num(i["preco_unitario"]),
                       "total": _num(i["total"]), "livre": i["id_produto"] is None}
                      for i in _itens(cur, v["id"])]}


def obter(cur, id_unidade: int, id_orc: int) -> dict:
    o = _cab(cur, id_unidade, id_orc)
    cur.execute("SELECT * FROM orcamento_versoes WHERE id_orcamento = %s ORDER BY versao DESC", (id_orc,))
    versoes = [_versao_completa(cur, dict(v)) for v in cur.fetchall()]
    cur.execute("""SELECT h.acao, h.versao, h.detalhe, h.criado_em, u.nome AS quem
                     FROM orcamento_historico h LEFT JOIN usuarios u ON u.id = h.id_usuario
                    WHERE h.id_orcamento = %s ORDER BY h.criado_em, h.id""", (id_orc,))
    historico = [dict(r) for r in cur.fetchall()]
    pedido = None
    if o["id_pedido"]:
        cur.execute("SELECT id, numero, situacao FROM pedidos WHERE id = %s", (o["id_pedido"],))
        r = cur.fetchone()
        pedido = dict(r) if r else None
    atual = versoes[0]
    sit = _situacao(o["situacao"], atual["validade"], _hoje(cur))
    return {"id": o["id"], "numero": o["numero"], "id_cliente": o["id_cliente"], "nome": o["nome"],
            "telefone": o["telefone"], "ocasiao": o["ocasiao"], "canal": o["canal"],
            "canal_rotulo": casa.CANAIS[o["canal"]], "modo": o["modo"], "endereco": o["endereco"],
            "para_quando": o["para_quando"], "situacao": sit, "situacao_rotulo": SITUACOES[sit],
            "motivo": o["motivo"], "versao_atual": o["versao_atual"], "atual": atual, "versoes": versoes,
            "historico": historico, "pedido": pedido, "aprovado_em": o["aprovado_em"],
            "criado_em": o["criado_em"],
            # O que dá para fazer agora — a tela não decide sozinha.
            "pode_editar": o["situacao"] in ("RASCUNHO", "ENVIADO", "AJUSTE"),
            "edicao_cria_versao": o["situacao"] == "ENVIADO" or atual["enviada_em"] is not None}


def listar(cur, id_unidade: int, situacao: str, busca: str | None, limite: int, offset: int, resposta) -> list[dict]:
    from paginacao import pagina
    if situacao not in _FILTROS:
        raise HTTPException(status_code=400, detail="Situação inválida")
    termo = f"%{busca.strip()}%" if busca and busca.strip() else None
    numero = int(busca) if busca and busca.strip().isdigit() else None
    linhas = pagina(
        cur,
        f"""SELECT o.id, o.numero, o.nome, o.telefone, o.ocasiao, o.canal, o.modo, o.para_quando, o.situacao,
                   o.versao_atual, o.id_pedido, o.criado_em, o.atualizado_em, v.total, v.validade, v.enviada_em,
                   (SELECT pe.numero FROM pedidos pe WHERE pe.id = o.id_pedido) AS pedido_numero
              FROM orcamentos o
              JOIN orcamento_versoes v ON v.id_orcamento = o.id AND v.versao = o.versao_atual
             WHERE o.id_unidade = %s AND {_FILTROS[situacao]}
               AND (%s::text IS NULL OR o.nome ILIKE %s OR o.telefone ILIKE %s OR o.ocasiao ILIKE %s
                    OR o.numero = %s)
             ORDER BY o.atualizado_em DESC, o.id DESC""",
        (id_unidade, termo, termo, termo, termo, numero), limite=limite, offset=offset, resposta=resposta)
    hoje = _hoje(cur)
    saida = []
    for r in linhas:
        sit = _situacao(r["situacao"], r["validade"], hoje)
        saida.append({**dict(r), "total": _num(r["total"]), "situacao": sit, "situacao_rotulo": SITUACOES[sit],
                      "canal_rotulo": casa.CANAIS[r["canal"]],
                      # 🔑 Ajuda do dia a dia: enviado e sem resposta há 2 dias ou mais pede um "e aí?".
                      "sem_resposta_dias": ((hoje - r["enviada_em"].astimezone().date()).days
                                            if r["situacao"] == "ENVIADO" and r["enviada_em"] else None)})
    return saida


# ---------------------------------------------------------------- mudar

def _aberto(o: dict) -> None:
    if o["situacao"] not in ("RASCUNHO", "ENVIADO", "AJUSTE"):
        raise HTTPException(status_code=409, detail=f"Orçamento {SITUACOES[o['situacao']].lower()} não muda mais.")


def alterar(cur, id_unidade: int, id_orc: int, id_usuario: int, dados: dict) -> dict:
    """Cabeçalho (cliente, data, entrega) e a versão atual.

    🔑 Se a versão atual já foi ENVIADA, nasce a próxima (cópia com as mudanças) e o orçamento vai para EM AJUSTE.
    Se ainda é rascunho, ela é regravada no lugar.
    """
    o = _cab(cur, id_unidade, id_orc, travar=True)
    _aberto(o)
    cab = _cabecalho_valido(dados)
    cur.execute("""UPDATE orcamentos SET nome = %s, telefone = %s, ocasiao = %s, canal = %s, modo = %s, endereco = %s,
                          para_quando = %s, id_cliente = coalesce(id_cliente, %s), atualizado_em = now()
                    WHERE id = %s""",
                (cab["nome"], cab["telefone"], cab["ocasiao"], cab["canal"], cab["modo"], cab["endereco"],
                 cab["para_quando"], casa.id_cliente_pelo_telefone(cur, cab["telefone"]), id_orc))
    atual = _versao(cur, id_orc, o["versao_atual"])
    if atual["enviada_em"] is None:
        _gravar_versao(cur, id_unidade, id_orc, atual["versao"], dados["versao"], id_usuario, atual["id"])
        _historico(cur, id_orc, "EDITADO", atual["versao"], None, id_usuario)
    else:
        nova = o["versao_atual"] + 1
        _gravar_versao(cur, id_unidade, id_orc, nova, dados["versao"], id_usuario)
        cur.execute("UPDATE orcamentos SET versao_atual = %s, situacao = 'AJUSTE' WHERE id = %s", (nova, id_orc))
        _historico(cur, id_orc, "NOVA_VERSAO", nova, dados["versao"].get("nota"), id_usuario)
    return obter(cur, id_unidade, id_orc)


def enviado(cur, id_unidade: int, id_orc: int, id_usuario: int) -> dict:
    """A casa mandou o PDF ao cliente. A versão atual fica congelada."""
    o = _cab(cur, id_unidade, id_orc, travar=True)
    _aberto(o)
    cur.execute("""UPDATE orcamento_versoes SET enviada_em = coalesce(enviada_em, now()),
                          enviada_por = coalesce(enviada_por, %s)
                    WHERE id_orcamento = %s AND versao = %s""", (id_usuario, id_orc, o["versao_atual"]))
    cur.execute("UPDATE orcamentos SET situacao = 'ENVIADO', atualizado_em = now() WHERE id = %s", (id_orc,))
    _historico(cur, id_orc, "ENVIADO", o["versao_atual"], None, id_usuario)
    return obter(cur, id_unidade, id_orc)


def aprovar(cur, id_unidade: int, id_orc: int, id_usuario: int, observacao: str | None = None,
            recebido_agora: bool = False, forma: str | None = None) -> dict:
    """🔑 Decisão 9 do dono: o cliente aprova pela conversa e o USUÁRIO aponta. A versão atual vira o pedido,
    com os mesmos itens, preços, data e condição — e o pedido entra no fluxo (CONFIRMADO).

    Idempotente: aprovar de novo devolve o mesmo pedido (a chave do pedido é a do orçamento).
    """
    o = _cab(cur, id_unidade, id_orc, travar=True)
    if o["situacao"] == "APROVADO":
        return obter(cur, id_unidade, id_orc)
    _aberto(o)
    v = _versao(cur, id_orc, o["versao_atual"])
    hoje = _hoje(cur)
    if v["validade"] and v["validade"] < hoje:
        raise HTTPException(status_code=409,
                            detail="A validade desta versão já passou. Edite (nova versão com validade nova) "
                                   "antes de aprovar.")
    itens = _itens(cur, v["id"])
    linhas = [{**i, "ordem": n} for n, i in enumerate(itens)]
    tot = {"subtotal": v["subtotal"], "taxa_entrega": v["taxa_entrega"], "desconto": v["desconto"],
           "taxa_montagem": v["taxa_montagem"], "desconto_quantidade": v["desconto_quantidade"],
           "total": v["total"]}
    cond = {"condicao_pagamento": v["condicao_pagamento"], "sinal_valor": v["sinal_valor"],
            "meio_pagamento": v["meio_pagamento"], "faturado_vencimento": v["faturado_vencimento"]}
    if cond["condicao_pagamento"] == "FATURADO" and cond["faturado_vencimento"] and cond["faturado_vencimento"] < hoje:
        raise HTTPException(status_code=409, detail="O vencimento do faturado já passou. Edite antes de aprovar.")
    obs = "\n".join(x for x in (v["observacao"], (observacao or "").strip() or None) if x) or None
    id_pedido = casa.criar_pedido(
        cur, id_unidade, id_usuario,
        {"nome": o["nome"], "telefone": o["telefone"], "id_cliente": o["id_cliente"], "modo": o["modo"],
         "endereco": o["endereco"], "para_quando": o["para_quando"], "canal": o["canal"]},
        linhas, tot, cond, "ORCAMENTO", f"orcamento-{id_orc}", obs, id_orc, v["versao"])
    if recebido_agora:
        casa.receber_na_hora(cur, id_unidade, id_pedido, id_usuario,
                             cond | ({"meio_pagamento": forma} if forma else {}))
    # 🔑 220: o crédito do cliente abate o que ainda falta.
    from services import creditos_cliente
    creditos_cliente.aplicar(cur, id_unidade, id_pedido, id_usuario)
    cur.execute("""UPDATE orcamentos SET situacao = 'APROVADO', id_pedido = %s, aprovado_em = now(),
                          aprovado_por = %s, atualizado_em = now() WHERE id = %s""", (id_pedido, id_usuario, id_orc))
    cur.execute("SELECT numero FROM pedidos WHERE id = %s", (id_pedido,))
    _historico(cur, id_orc, "APROVADO", v["versao"], f"virou o pedido {cur.fetchone()['numero']}", id_usuario)
    return obter(cur, id_unidade, id_orc)


def recusar(cur, id_unidade: int, id_orc: int, id_usuario: int, motivo: str) -> dict:
    o = _cab(cur, id_unidade, id_orc, travar=True)
    _aberto(o)
    cur.execute("""UPDATE orcamentos SET situacao = 'RECUSADO', motivo = %s, atualizado_em = now()
                    WHERE id = %s""", (motivo.strip()[:300], id_orc))
    _historico(cur, id_orc, "RECUSADO", o["versao_atual"], motivo, id_usuario)
    return obter(cur, id_unidade, id_orc)


def reabrir(cur, id_unidade: int, id_orc: int, id_usuario: int) -> dict:
    """O recusado que o cliente retomou volta a ser ajustado (a próxima edição vira versão nova)."""
    o = _cab(cur, id_unidade, id_orc, travar=True)
    if o["situacao"] != "RECUSADO":
        raise HTTPException(status_code=409, detail="Só orçamento recusado se reabre.")
    cur.execute("UPDATE orcamentos SET situacao = 'AJUSTE', motivo = NULL, atualizado_em = now() WHERE id = %s",
                (id_orc,))
    _historico(cur, id_orc, "REABERTO", o["versao_atual"], None, id_usuario)
    return obter(cur, id_unidade, id_orc)


# ---------------------------------------------------------------- o PDF da proposta

def _brl(v) -> str:
    s = f"{Decimal(str(v or 0)):,.2f}"
    return "R$ " + s.replace(",", "_").replace(".", ",").replace("_", ".")


def _qtd(v) -> str:
    t = f"{Decimal(str(v)):f}"
    if "." in t:
        t = t.rstrip("0").rstrip(".")
    return t.replace(".", ",")


def pdf(cur, id_unidade: int, id_orc: int, versao: int | None = None) -> tuple[bytes, str]:
    """A proposta que vai ao cliente (A4). Cada versão sai sempre igual. Devolve (bytes, nome do arquivo)."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    from services import pedidos
    from services.exportacao import _figura
    from services.exportacao_catalogo import papel_timbrado

    d = obter(cur, id_unidade, id_orc)
    n = versao or d["versao_atual"]
    v = next((x for x in d["versoes"] if x["versao"] == n), None)
    if not v:
        raise HTTPException(status_code=404, detail="Versão não encontrada")
    emp = papel_timbrado(cur)
    cur.execute("SELECT coalesce(apelido, nome) AS loja, telefone, whatsapp FROM unidades WHERE id = %s",
                (id_unidade,))
    loja = cur.fetchone()
    azul = colors.HexColor("#1F2D5C")
    cinza = colors.HexColor("#5A5F6E")
    base = ParagraphStyle("b", fontName="Helvetica", fontSize=10, leading=14)
    peq = ParagraphStyle("p", parent=base, fontSize=8.5, leading=11, textColor=cinza)
    rot = ParagraphStyle("r", parent=base, fontName="Helvetica-Bold", fontSize=7.5, leading=10, textColor=cinza)
    forte = ParagraphStyle("f", parent=base, fontName="Helvetica-Bold", fontSize=12, leading=15)
    titulo = ParagraphStyle("t", parent=base, fontName="Helvetica-Bold", fontSize=20, leading=24, textColor=azul,
                            alignment=2)
    dir_ = ParagraphStyle("d", parent=base, alignment=2)

    largura = A4[0] - 36 * mm
    corpo = []
    logo = _figura(emp.get("logo"), alta=16 * mm)
    nome_casa = Paragraph(f"<b>{emp.get('nome') or ''}</b><br/>" + "<br/>".join(emp.get("linhas") or []), peq)
    emitido = v["enviada_em"] or v["criado_em"]
    direita = [Paragraph("ORÇAMENTO", titulo),
               Paragraph(f"Nº {d['numero']} · versão {n} · {emitido.astimezone(pedidos._fuso()):%d/%m/%Y}", dir_)]
    esquerda = nome_casa
    if logo:
        esquerda = Table([[logo, nome_casa]], colWidths=[logo.drawWidth + 4 * mm, largura * 0.5 - logo.drawWidth - 4 * mm])
        esquerda.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    cab = Table([[esquerda, direita]], colWidths=[largura * 0.5, largura * 0.5])
    cab.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "BOTTOM"), ("LINEBELOW", (0, 0), (-1, 0), 1.5, azul),
                             ("BOTTOMPADDING", (0, 0), (-1, -1), 8), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                             ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
    corpo += [cab, Spacer(1, 6 * mm)]

    para = [Paragraph("PARA", rot), Paragraph(d["nome"], forte)]
    if d["ocasiao"]:
        para.append(Paragraph(d["ocasiao"], base))
    quando = [Paragraph("ENTREGA" if d["modo"] == "ENTREGA" else "RETIRADA NA LOJA", rot)]
    if d["para_quando"]:
        dias = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo"]
        q = d["para_quando"].astimezone(pedidos._fuso())
        quando.append(Paragraph(f"{dias[q.weekday()]}, {q:%d/%m} · {q:%H:%M}", forte))
    else:
        quando.append(Paragraph("data a combinar", forte))
    if d["endereco"]:
        quando.append(Paragraph(d["endereco"], base))
    caixas = Table([[para, quando]], colWidths=[largura / 2 - 2 * mm, largura / 2 - 2 * mm], spaceBefore=0)
    caixas.setStyle(TableStyle([("BOX", (0, 0), (0, 0), 0.6, colors.HexColor("#C9CEDD")),
                                ("BOX", (1, 0), (1, 0), 0.6, colors.HexColor("#C9CEDD")),
                                ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 6),
                                ("BOTTOMPADDING", (0, 0), (-1, -1), 8), ("LEFTPADDING", (0, 0), (-1, -1), 8)]))
    corpo += [caixas, Spacer(1, 6 * mm)]

    linhas = [["Qtd.", "Item", "Unitário", "Total"]]
    for i in v["itens"]:
        item = Paragraph(i["nome"] + (f"<br/><font size=8.5 color='#5A5F6E'>{i['observacao']}</font>"
                                      if i["observacao"] else ""), base)
        linhas.append([_qtd(i["quantidade"]), item, _brl(i["preco_unitario"]), _brl(i["total"])])
    if v["taxa_entrega"]:
        linhas.append(["", Paragraph("Taxa de entrega", base), "", _brl(v["taxa_entrega"])])
    if v.get("taxa_montagem"):
        linhas.append(["", Paragraph("Montagem do espaço", base), "", _brl(v["taxa_montagem"])])
    if v.get("desconto_quantidade"):
        linhas.append(["", Paragraph("Desconto por quantidade", base), "", "− " + _brl(v["desconto_quantidade"])])
    if v["desconto"]:
        linhas.append(["", Paragraph("Desconto", base), "", "− " + _brl(v["desconto"])])
    tab = Table(linhas, colWidths=[16 * mm, largura - 16 * mm - 56 * mm, 26 * mm, 30 * mm], repeatRows=1)
    tab.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("TEXTCOLOR", (0, 0), (-1, 0), azul),
        ("LINEBELOW", (0, 0), (-1, 0), 1, azul), ("LINEBELOW", (0, 1), (-1, -1), 0.4, colors.HexColor("#E3E1DA")),
        ("FONTNAME", (0, 1), (0, -1), "Helvetica-Bold"), ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("ALIGN", (2, 0), (-1, -1), "RIGHT"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
    corpo.append(tab)
    total = Table([["TOTAL", _brl(v["total"])]], colWidths=[24 * mm, 40 * mm], hAlign="RIGHT")
    total.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), azul), ("TEXTCOLOR", (0, 0), (-1, -1), colors.white),
                               ("FONTNAME", (0, 0), (-1, -1), "Helvetica-Bold"), ("FONTSIZE", (1, 0), (1, 0), 15),
                               ("FONTSIZE", (0, 0), (0, 0), 9), ("ALIGN", (1, 0), (1, 0), "RIGHT"),
                               ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 7),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 9)]))
    corpo += [Spacer(1, 4 * mm), total, Spacer(1, 6 * mm)]

    meio = f" ({casa.MEIOS[v['meio_pagamento']]})" if v["meio_pagamento"] else ""
    cond = v["condicao_pagamento"]
    if cond == "SINAL":
        resto = Decimal(str(v["total"])) - Decimal(str(v["sinal_valor"]))
        pag = (f"Sinal de <b>{_brl(v['sinal_valor'])}</b>{meio} para confirmar. Restante (<b>{_brl(resto)}</b>) "
               f"na {'entrega' if d['modo'] == 'ENTREGA' else 'retirada'}.")
    elif cond == "TUDO_NO_PEDIDO":
        pag = f"Pagamento integral{meio} para confirmar o pedido."
    elif cond == "NA_ENTREGA":
        pag = f"Pagamento integral{meio} na {'entrega' if d['modo'] == 'ENTREGA' else 'retirada'}."
    else:
        venc = v["faturado_vencimento"]
        pag = f"Faturado{meio}" + (f", com vencimento em <b>{venc:%d/%m/%Y}</b>." if venc else ".")
    chave = None
    if v["meio_pagamento"] in (None, "PIX") and cond != "NA_ENTREGA":
        from services.pedidos import chave_pix_da_loja
        chave = chave_pix_da_loja(cur, id_unidade)
    if chave and chave.get("chave_pix"):
        pag += f"<br/><font size=8.5 color='#5A5F6E'>Chave Pix: {chave['chave_pix']}</font>"
    blocos = [[Paragraph("PAGAMENTO", rot), Paragraph(pag, base)]]
    if v["validade"]:
        blocos.append([Paragraph("VALIDADE", rot),
                       Paragraph(f"Valores garantidos até <b>{v['validade']:%d/%m/%Y}</b>.", base)])
    if v["observacao"]:
        blocos.append([Paragraph("OBSERVAÇÕES", rot), Paragraph(v["observacao"].replace("\n", "<br/>"), base)])
    info = Table(blocos, colWidths=[30 * mm, largura - 30 * mm])
    info.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -2), 0.4,
                                                                    colors.HexColor("#E3E1DA")),
                              ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                              ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    corpo += [info, Spacer(1, 8 * mm)]
    contato = loja["whatsapp"] or loja["telefone"]
    corpo.append(Paragraph("Para aprovar, é só responder <b>“aprovado”</b> na nossa conversa"
                           + (f" ou falar com a gente: {contato}." if contato else "."), base))

    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                            bottomMargin=16 * mm, title=f"Orçamento {d['numero']} v{n}")
    doc.build(corpo)
    nome = "".join(c for c in d["nome"] if c.isalnum() or c == " ").strip().replace(" ", "_")[:40]
    return buf.getvalue(), f"Orcamento_{d['numero']}_v{n}_{nome}.pdf"
