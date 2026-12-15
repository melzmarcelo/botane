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
               tot["taxa_montagem"], tot["desconto_quantidade"], bool(dados.get("aplicar_desconto_quantidade", True)),
               cond["meio_pagamento_descricao"])
    if id_existente:
        cur.execute("""UPDATE orcamento_versoes SET subtotal = %s, taxa_entrega = %s, desconto = %s, total = %s,
                              condicao_pagamento = %s, sinal_valor = %s, meio_pagamento = %s,
                              faturado_vencimento = %s, validade = %s, observacao = %s, nota = %s,
                              taxa_montagem = %s, desconto_quantidade = %s, aplicar_desconto_quantidade = %s,
                              meio_pagamento_descricao = %s
                        WHERE id = %s""", valores + (id_existente,))
        id_v = id_existente
        cur.execute("DELETE FROM orcamento_itens WHERE id_versao = %s", (id_v,))
    else:
        cur.execute("""INSERT INTO orcamento_versoes (subtotal, taxa_entrega, desconto, total, condicao_pagamento,
                              sinal_valor, meio_pagamento, faturado_vencimento, validade, observacao, nota,
                              taxa_montagem, desconto_quantidade, aplicar_desconto_quantidade,
                              meio_pagamento_descricao, id_orcamento, versao, criado_por)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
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
        (id_unidade, numero, casa.cliente_valido(cur, dados.get("id_cliente")) or casa.id_cliente_pelo_telefone(cur, cab["telefone"]),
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
            "meio_pagamento_descricao": v.get("meio_pagamento_descricao"),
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
                          para_quando = %s, id_cliente = %s, atualizado_em = now()
                    WHERE id = %s""",
                (cab["nome"], cab["telefone"], cab["ocasiao"], cab["canal"], cab["modo"], cab["endereco"],
                 cab["para_quando"],
                 # 15/12/2026: o cliente escolhido na lista manda; sem escolha, o do telefone (como antes).
                 casa.cliente_valido(cur, dados.get("id_cliente")) or casa.id_cliente_pelo_telefone(cur, cab["telefone"]),
                 id_orc))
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
            recebido_agora: bool = False, forma: str | None = None, para_quando=None) -> dict:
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
            "meio_pagamento": v["meio_pagamento"], "meio_pagamento_descricao": v.get("meio_pagamento_descricao"),
            "faturado_vencimento": v["faturado_vencimento"]}
    # 🔑 (15/12/2026, pedido do dono) A aprovação mostra a data de entrega e deixa trocar (nunca em branco: o
    # `criar_pedido` recusa). Trocada, ela vale também para o orçamento, que é o que o pedido carrega.
    if para_quando and para_quando.tzinfo is None:
        from services.pedidos import _fuso
        para_quando = para_quando.replace(tzinfo=_fuso())
    quando = para_quando or o["para_quando"]
    if para_quando and para_quando != o["para_quando"]:
        cur.execute("UPDATE orcamentos SET para_quando = %s WHERE id = %s", (para_quando, id_orc))
        _historico(cur, id_orc, "DATA", v["versao"],
                   f"data de entrega trocada na aprovação para {para_quando:%d/%m/%Y %H:%M}", id_usuario)
    if cond["condicao_pagamento"] == "FATURADO" and cond["faturado_vencimento"] and cond["faturado_vencimento"] < hoje:
        raise HTTPException(status_code=409, detail="O vencimento do faturado já passou. Edite antes de aprovar.")
    obs = "\n".join(x for x in (v["observacao"], (observacao or "").strip() or None) if x) or None
    id_pedido = casa.criar_pedido(
        cur, id_unidade, id_usuario,
        {"nome": o["nome"], "telefone": o["telefone"], "id_cliente": o["id_cliente"], "modo": o["modo"],
         "endereco": o["endereco"], "para_quando": quando, "canal": o["canal"]},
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
    """A proposta que vai ao cliente (A4). Cada versão sai sempre igual. Devolve (bytes, nome do arquivo).

    🔑 (15/12/2026, pedido do dono) No padrão do orçamento de catering que a casa já mandava (o da CIPAC): papel
    creme, "ORÇAMENTO · CLIENTE" em versalete, a DATA grande com o dia da semana, pílulas (horário, ocasião, montagem
    ou entrega), o local, a tabela QTD/ITEM/UNITÁRIO/TOTAL, o subtotal com montagem e entrega embaixo e a faixa verde
    do TOTAL. No alto, o cabeçalho PADRÃO dos relatórios do sistema (logo, nome da casa, CNPJ, endereço, contato).
    ⚠️ Entrega sem taxa sai "a confirmar" (a casa ainda não calculou), não "R$ 0,00".
    ⚠️ Fontes padrão do PDF (Helvetica/Times): o sinal de menos é o travessão curto, que elas têm.
    """
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Flowable, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    from services import pedidos
    from services.exportacao import _figura, _escapar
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

    creme = colors.HexColor("#F4F1E9")
    verde = colors.HexColor("#223F2C")
    pilula = colors.HexColor("#E2E8DA")
    tinta = colors.HexColor("#1E2420")
    suave = colors.HexColor("#6B7068")
    fio = colors.HexColor("#DDDBD0")
    menos = "– "

    def estilo(nome, **kw):
        base = {"fontName": "Helvetica", "fontSize": 10.5, "leading": 14, "textColor": tinta}
        return ParagraphStyle(nome, **{**base, **kw})

    base = estilo("b")
    peq = estilo("p", fontSize=8.5, leading=11, textColor=suave)
    versal = estilo("v", fontName="Helvetica-Bold", fontSize=8.5, leading=11, textColor=suave)
    rot = estilo("r", fontName="Helvetica-Bold", fontSize=7.5, leading=10, textColor=suave)
    dir_ = estilo("d", alignment=2)
    forte_dir = estilo("fd", fontName="Helvetica-Bold", alignment=2)

    def espacado(texto: str) -> str:
        """Versalete espaçado: letra a letra, e um espaço largo (que não some) entre as palavras."""
        return "&nbsp;&nbsp;&nbsp;".join(_escapar(" ".join(p)) for p in texto.upper().split())

    # ⚠️ A moldura do SimpleDocTemplate tem 6 pt de folga de cada lado: com a largura da página menos as margens, a
    # tabela vazava para fora e o resto (data, pílulas, faixa) ficava desalinhado dela.
    largura = A4[0] - 36 * mm - 12
    corpo: list = []

    # ---------------------------------------------------------------- o cabeçalho padrão do sistema
    if emp and emp.get("nome"):
        texto = [Paragraph(_escapar(emp["nome"]), estilo("casa", fontName="Helvetica-Bold", fontSize=13, leading=16))]
        texto += [Paragraph(_escapar(l), peq) for l in (emp.get("linhas") or [])]
        logo = _figura(emp.get("logo"), alta=15 * mm)
        lado = (logo.drawWidth + 5 * mm) if logo else 0
        cab = Table([[logo or "", texto]], colWidths=[lado, largura - lado])
        cab.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                 ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0),
                                 ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
                                 ("LINEBELOW", (0, 0), (-1, -1), 1.2, verde)]))
        corpo += [cab, Spacer(1, 6 * mm)]

    # ---------------------------------------------------------------- ORÇAMENTO · CLIENTE, e a data grande
    emitido = (v["enviada_em"] or v["criado_em"]).astimezone(pedidos._fuso())
    kicker = Table([[Paragraph(f"{espacado('Orçamento')} &nbsp;·&nbsp; {espacado(d['nome'])}", versal),
                     Paragraph(f"Nº {d['numero']} · versão {n} · {emitido:%d/%m/%Y}", estilo("k", fontSize=8.5,
                                                                                            textColor=suave,
                                                                                            alignment=2))]],
                   colWidths=[largura * 0.68, largura * 0.32])
    kicker.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                                ("VALIGN", (0, 0), (-1, -1), "BOTTOM")]))
    corpo.append(kicker)
    dias = ["Segunda-feira", "Terça-feira", "Quarta-feira", "Quinta-feira", "Sexta-feira", "Sábado", "Domingo"]
    q = d["para_quando"].astimezone(pedidos._fuso()) if d["para_quando"] else None
    if q:
        data = (f"<font name='Times-Bold' size='44' color='#223F2C'>{q:%d/%m}</font>"
                f"&nbsp;&nbsp;<font name='Times-Roman' size='20'>{dias[q.weekday()]}</font>")
    else:
        data = "<font name='Times-Bold' size='30' color='#223F2C'>Data a combinar</font>"
    corpo += [Spacer(1, 2 * mm), Paragraph(data, estilo("data", leading=50 if q else 36)), Spacer(1, 2 * mm)]

    # ---------------------------------------------------------------- as pílulas
    class Pilulas(Flowable):
        def __init__(self, textos: list[str]):
            super().__init__()
            self.textos = textos

        def wrap(self, *_a):
            return largura, 9 * mm

        def draw(self):
            c = self.canv
            x = 0
            for t in self.textos:
                w = c.stringWidth(t, "Helvetica", 9.5) + 9 * mm
                c.setFillColor(pilula)
                c.roundRect(x, 0, w, 7.5 * mm, 3.75 * mm, stroke=0, fill=1)
                c.setFillColor(verde)
                c.setFont("Helvetica", 9.5)
                c.drawCentredString(x + w / 2, 2.55 * mm, t)
                x += w + 2.5 * mm

    textos = []
    if q:
        textos.append(f"{q:%H:%M}")
    if d.get("ocasiao"):
        textos.append(d["ocasiao"][:60])
    if v.get("taxa_montagem"):
        textos.append("Montagem no espaço")
    textos.append("Entrega" if d["modo"] == "ENTREGA" else "Retirada na loja")
    corpo.append(Pilulas(textos))
    local = (d["endereco"] or "[endereço a confirmar]") if d["modo"] == "ENTREGA" else f"retirada em {loja['loja']}"
    corpo += [Spacer(1, 1.5 * mm), Paragraph(f"Local: {_escapar(local)}", estilo("l", fontSize=9.5, textColor=suave)),
              Spacer(1, 5 * mm)]

    # ---------------------------------------------------------------- os itens
    cab_tab = estilo("ct", fontName="Helvetica-Bold", fontSize=7.5, leading=10, textColor=suave)
    cab_tab_dir = estilo("ctd", fontName="Helvetica-Bold", fontSize=7.5, leading=10, textColor=suave, alignment=2)
    linhas = [[Paragraph(espacado("Qtd"), cab_tab), Paragraph(espacado("Item"), cab_tab),
               Paragraph(espacado("Unitário"), cab_tab_dir), Paragraph(espacado("Total"), cab_tab_dir)]]
    for i in v["itens"]:
        item = Paragraph(_escapar(i["nome"]) + (f"<br/><font size=8.5 color='#6B7068'>{_escapar(i['observacao'])}"
                                                "</font>" if i["observacao"] else ""), base)
        linhas.append([Paragraph(f"<b>{_qtd(i['quantidade'])}</b>", estilo("q", textColor=verde)), item,
                       Paragraph(_brl(i["preco_unitario"]), estilo("u", alignment=2, textColor=suave)),
                       Paragraph(_brl(i["total"]), forte_dir)])
    tab = Table(linhas, colWidths=[16 * mm, largura - 16 * mm - 60 * mm, 30 * mm, 30 * mm], repeatRows=1)
    tab.setStyle(TableStyle([
        ("LINEBELOW", (0, 0), (-1, 0), 1, verde), ("LINEBELOW", (0, 1), (-1, -2), 0.4, fio),
        ("LINEBELOW", (0, -1), (-1, -1), 1, verde), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (0, -1), 0), ("RIGHTPADDING", (-1, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
    corpo.append(tab)

    # ---------------------------------------------------------------- subtotal, montagem, entrega, descontos
    resumo = [("Subtotal (itens)", _brl(v["subtotal"]))]
    if v.get("taxa_montagem"):
        resumo.append(("Serviço de montagem no espaço", _brl(v["taxa_montagem"])))
    if d["modo"] == "ENTREGA":
        resumo.append(("Entrega", _brl(v["taxa_entrega"]) if v["taxa_entrega"] else "[taxa de entrega a confirmar]"))
    if v.get("desconto_quantidade"):
        resumo.append(("Desconto por quantidade", menos + _brl(v["desconto_quantidade"])))
    if v["desconto"]:
        resumo.append(("Desconto", menos + _brl(v["desconto"])))
    res = Table([[Paragraph(_escapar(a), base), Paragraph(_escapar(b), dir_)] for a, b in resumo],
                colWidths=[largura * 0.6, largura * 0.4])
    res.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                             ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))
    corpo += [Spacer(1, 2 * mm), res, Spacer(1, 6 * mm)]

    # ---------------------------------------------------------------- a faixa do TOTAL
    partes = ["Itens"] + (["montagem"] if v.get("taxa_montagem") else []) + \
             (["entrega"] if d["modo"] == "ENTREGA" and v["taxa_entrega"] else [])
    legenda = partes[0] if len(partes) == 1 else ", ".join(partes[:-1]) + " e " + partes[-1]

    class FaixaTotal(Flowable):
        def wrap(self, *_a):
            return largura, 22 * mm

        def draw(self):
            c = self.canv
            c.setFillColor(verde)
            c.roundRect(0, 0, largura, 22 * mm, 3 * mm, stroke=0, fill=1)
            c.setFillColor(colors.white)
            c.setFont("Helvetica-Bold", 12)
            x = 9 * mm
            for letra in "TOTAL":
                c.drawString(x, 12 * mm, letra)
                x += c.stringWidth(letra, "Helvetica-Bold", 12) + 1.4
            c.setFillColor(colors.HexColor("#C9D3C4"))
            c.setFont("Helvetica", 8.5)
            c.drawString(9 * mm, 7 * mm, legenda)
            c.setFillColor(colors.white)
            c.setFont("Times-Bold", 28)
            c.drawRightString(largura - 9 * mm, 7.5 * mm, _brl(v["total"]))

    corpo += [FaixaTotal(), Spacer(1, 7 * mm)]

    # ---------------------------------------------------------------- pagamento, validade, observações
    nome_meio = casa.MEIOS.get(v["meio_pagamento"] or "", "")
    if v["meio_pagamento"] == "OUTRO" and v.get("meio_pagamento_descricao"):
        nome_meio = _escapar(v["meio_pagamento_descricao"])
    meio = f" ({nome_meio})" if nome_meio else ""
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
        pag += f"<br/><font size=8.5 color='#6B7068'>Chave Pix: {_escapar(chave['chave_pix'])}</font>"
    blocos = [[Paragraph(espacado("Pagamento"), rot), Paragraph(pag, base)]]
    if v["validade"]:
        blocos.append([Paragraph(espacado("Validade"), rot),
                       Paragraph(f"Valores garantidos até <b>{v['validade']:%d/%m/%Y}</b>.", base)])
    if v["observacao"]:
        blocos.append([Paragraph(espacado("Observações"), rot),
                       Paragraph(_escapar(v["observacao"]).replace("\n", "<br/>"), base)])
    info = Table(blocos, colWidths=[34 * mm, largura - 34 * mm])
    info.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -2), 0.4, fio),
                              ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                              ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    # 15/12/2026 (dono): sem a frase "Para aprovar, é só responder…" no fim.
    corpo += [KeepTogether([info])]

    def fundo(c, _doc):
        c.saveState()
        c.setFillColor(creme)
        c.rect(0, 0, A4[0], A4[1], stroke=0, fill=1)
        c.setFillColor(suave)
        c.setFont("Helvetica", 7.5)
        c.drawRightString(A4[0] - 18 * mm - 6, 9 * mm, f"Orçamento Nº {d['numero']} · versão {n} · página {c.getPageNumber()}")
        c.restoreState()

    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                            bottomMargin=16 * mm, title=f"Orçamento {d['numero']} v{n} — {d['nome']}",
                            author=(emp or {}).get("nome") or "")
    doc.build(corpo, onFirstPage=fundo, onLaterPages=fundo)
    # ⚠️ Sem acento no nome do arquivo: ele vai no cabeçalho HTTP, que só aceita latin-1 — "Diagnóstico"
    # derrubava o download com 500 (15/12/2026).
    import unicodedata
    sem_acento = unicodedata.normalize("NFKD", d["nome"]).encode("ascii", "ignore").decode()
    nome = "".join(c for c in sem_acento if c.isalnum() or c == " ").strip().replace(" ", "_")[:40]
    return buf.getvalue(), f"Orcamento_{d['numero']}_v{n}_{nome}.pdf"
