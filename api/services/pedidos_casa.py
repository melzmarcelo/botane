"""O pedido que nasce NA CASA — digitado na tela ou vindo de um orçamento aprovado (215, 14/12/2026).

Estudo e decisões do dono em `docs/pedidos-os-estudo.md`. O que este módulo resolve, e que o orçamento e o pedido
digitado dividem (uma regra só, para o orçamento aprovado virar exatamente o pedido que foi proposto):

- **As linhas**: produto do cadastro com o preço vigente da loja (a mesma cascata do cardápio), ou com um preço
  combinado; e o **item livre** (decisão 10: bolo temático, sob medida) — sem produto, nome e preço digitados.
- **A condição de pagamento** (decisões 2, 3 e 6): tudo no pedido, sinal + restante, tudo na entrega, ou faturado.
- **Os totais**: subtotal + entrega + montagem − desconto por quantidade − desconto, em `Decimal` (221).

⚠️ O pedido da casa nasce **CONFIRMADO**: foi a própria casa que o aceitou. Ele não passa pelo "Confirmar / Recusar"
do pedido do site, e não dispara o WhatsApp "pedido confirmado" (os avisos ao cliente são a etapa 4 do estudo).
⚠️ Como o do site, **não vira venda**: é lançado no PDV (decisão de 28/09/2026).
"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from fastapi import HTTPException

from services.custos import dec

_CENTAVO = Decimal("0.01")

CONDICOES = {"TUDO_NO_PEDIDO": "Tudo pago no pedido",
             "SINAL": "Sinal + restante na entrega",
             "NA_ENTREGA": "Tudo na entrega/retirada",
             "FATURADO": "Faturado"}
MEIOS = {"PIX": "Pix", "CARTAO": "Cartão", "DINHEIRO": "Dinheiro", "TRANSFERENCIA": "Transferência",
         "LINK": "Link de pagamento", "BOLETO": "Boleto", "OUTRO": "Outro"}
CANAIS = {"WHATSAPP": "WhatsApp", "TELEFONE": "Telefone", "EMAIL": "E-mail", "BALCAO": "Balcão", "OUTRO": "Outro"}

# O preço vigente: o da LOJA primeiro, o da casa depois — a mesma cascata de `pedidos._PRECO`.
_PRECO = """(SELECT pr.preco_venda FROM produto_precos pr
              WHERE pr.id_produto = p.id AND pr.vigente_ate IS NULL
                AND (pr.id_unidade = %(u)s OR pr.id_unidade IS NULL)
              ORDER BY pr.id_unidade NULLS LAST LIMIT 1)"""
_NOME = "coalesce(nullif(btrim(p.nome_catalogo), ''), p.nome)"
# O que se vende. Insumo, embalagem e patrimônio só entram se tiverem preço de venda.
_VENDAVEIS = ("PRODUZIDO", "REVENDA", "KIT", "SERVICO")


def produtos(cur, id_unidade: int, busca: str | None, limite: int = 30) -> list[dict]:
    """Para escolher no orçamento e no pedido digitado: ativos, com o preço da loja (pode faltar)."""
    termo = f"%{busca.strip()}%" if busca and busca.strip() else None
    cur.execute(
        f"""SELECT * FROM (
              SELECT p.id, p.codigo, {_NOME} AS nome, p.tipo, {_PRECO} AS preco,
                     (SELECT s.nome FROM setores s WHERE s.id = coalesce(p.id_setor_producao, p.id_setor)) AS setor
                FROM produtos p
               WHERE p.ativo AND p.fundido_em IS NULL
                 AND (%(t)s::text IS NULL OR p.nome ILIKE %(t)s OR p.nome_catalogo ILIKE %(t)s
                      OR p.codigo ILIKE %(t)s)) x
             WHERE x.preco IS NOT NULL OR x.tipo = ANY(%(v)s)
             ORDER BY (x.preco IS NULL), lower(x.nome)
             LIMIT %(l)s""",
        {"u": id_unidade, "t": termo, "v": list(_VENDAVEIS), "l": limite})
    return [{**dict(r), "preco": float(r["preco"]) if r["preco"] is not None else None} for r in cur.fetchall()]


def montar_linhas(cur, id_unidade: int, itens: list[dict]) -> list[dict]:
    """As linhas com o preço resolvido.

    🔑 Produto do cadastro sem preço informado → o preço VIGENTE da loja (do servidor, nunca da tela).
    Com preço informado → o combinado com o cliente (orçamento é negociação). Item livre → nome e preço obrigatórios.
    """
    if not itens:
        raise HTTPException(status_code=400, detail="Inclua pelo menos um item.")
    ids = sorted({int(i["id_produto"]) for i in itens if i.get("id_produto")})
    cadastro = {}
    if ids:
        cur.execute(f"""SELECT p.id, {_NOME} AS nome, p.ativo, {_PRECO} AS preco
                          FROM produtos p WHERE p.id = ANY(%(ids)s)""", {"u": id_unidade, "ids": ids})
        cadastro = {r["id"]: dict(r) for r in cur.fetchall()}
    linhas = []
    for n, i in enumerate(itens):
        qtd = dec(i["quantidade"])
        if qtd <= 0:
            raise HTTPException(status_code=400, detail="A quantidade tem de ser maior que zero.")
        preco = dec(i["preco_unitario"]) if i.get("preco_unitario") is not None else None
        nome = (i.get("nome") or "").strip() or None
        if i.get("id_produto"):
            c = cadastro.get(int(i["id_produto"]))
            if not c or not c["ativo"]:
                raise HTTPException(status_code=400, detail="Um produto escolhido não existe ou está inativo.")
            if preco is None:
                if c["preco"] is None:
                    raise HTTPException(status_code=400,
                                        detail=f"{c['nome']} está sem preço de venda: informe o preço do item.")
                preco = dec(c["preco"])
            nome = nome or c["nome"]
            idp = c["id"]
        else:
            if not nome or preco is None:
                raise HTTPException(status_code=400, detail="Item livre precisa de nome e preço.")
            idp = None
        if preco < 0:
            raise HTTPException(status_code=400, detail="Preço não pode ser negativo.")
        preco = preco.quantize(_CENTAVO)
        linhas.append({"id_produto": idp, "nome": nome[:160], "quantidade": qtd, "preco_unitario": preco,
                       "total": (qtd * preco).quantize(_CENTAVO),
                       "observacao": (i.get("observacao") or "").strip()[:200] or None, "ordem": n})
    return linhas


def regra_desconto(cur, id_unidade: int) -> dict:
    """🔑 221: o desconto por quantidade da loja. Sem linha (loja criada depois da 221) = desligado."""
    cur.execute("""SELECT ativo, a_partir_de, percentual, categorias_excluidas
                     FROM regra_desconto_quantidade WHERE id_unidade = %s""", (id_unidade,))
    r = cur.fetchone()
    if not r:
        return {"ativo": False, "a_partir_de": Decimal(50), "percentual": Decimal(10), "categorias_excluidas": []}
    return {**dict(r), "categorias_excluidas": list(r["categorias_excluidas"] or [])}


def desconto_por_quantidade(cur, id_unidade: int, linhas: list[dict], aplicar: bool = True) -> dict:
    """🔑 221 (regra da casa, 15/12/2026): produto acima de N unidades ganha P% — sobre a QUANTIDADE INTEIRA.

    🔑 Melhoria #3 (16/12/2026, pedido do dono): "deve ser aplicado a toda a quantidade. Exemplo: configurado 49. Ao
    comprar 50, deve dar desconto sobre os 50 e não somente sobre 1." Até a 1.3.153 valia só no que passava de N.

    - Conta por PRODUTO: o mesmo produto em duas linhas soma (60 + 10 = 70 → 20 com desconto), pelo preço médio
      das linhas dele. Item livre (sem cadastro) conta por linha.
    - Fica de fora o produto de categoria excluída (ou filha dela) — as bebidas e os serviços/entregas.
    - Entrega e montagem nunca entram: o desconto só olha os itens.
    Devolve o valor e as linhas que ganharam (para a tela e o PDF explicarem de onde veio).
    """
    r = regra_desconto(cur, id_unidade)
    vazio = {"valor": Decimal(0), "itens": [], "regra": r}
    if not aplicar or not r["ativo"]:
        return vazio
    limite, pct = dec(r["a_partir_de"]), dec(r["percentual"])
    fora: set[int] = set()
    ids = sorted({l["id_produto"] for l in linhas if l.get("id_produto")})
    if ids and r["categorias_excluidas"]:
        cur.execute("""WITH RECURSIVE arvore AS (
                           SELECT id FROM categorias WHERE id = ANY(%(exc)s)
                           UNION SELECT c.id FROM categorias c JOIN arvore a ON c.id_pai = a.id)
                       SELECT p.id FROM produtos p WHERE p.id = ANY(%(ids)s)
                          AND p.id_categoria IN (SELECT id FROM arvore)""",
                    {"exc": r["categorias_excluidas"], "ids": ids})
        fora = {x["id"] for x in cur.fetchall()}
    grupos: dict = {}
    for n, l in enumerate(linhas):
        if l.get("id_produto") in fora:
            continue
        chave = ("p", l["id_produto"]) if l.get("id_produto") else ("l", n)
        g = grupos.setdefault(chave, {"nome": l["nome"], "qtd": Decimal(0), "valor": Decimal(0)})
        g["qtd"] += dec(l["quantidade"])
        g["valor"] += dec(l["total"])
    total, itens = Decimal(0), []
    for g in grupos.values():
        if g["qtd"] <= limite or g["qtd"] <= 0:
            continue
        d = (g["valor"] * pct / 100).quantize(_CENTAVO)
        if d > 0:
            total += d
            itens.append({"nome": g["nome"], "quantidade": g["qtd"], "com_desconto": g["qtd"], "valor": d})
    return {"valor": total, "itens": itens, "regra": r}


def totais(linhas: list[dict], taxa, desconto, montagem=0, desconto_quantidade=0) -> dict:
    """subtotal + entrega + montagem − desconto por quantidade − desconto, em `Decimal`."""
    sub = sum((l["total"] for l in linhas), Decimal(0)).quantize(_CENTAVO)
    taxa = dec(taxa or 0).quantize(_CENTAVO)
    montagem = dec(montagem or 0).quantize(_CENTAVO)
    desconto = dec(desconto or 0).quantize(_CENTAVO)
    dq = dec(desconto_quantidade or 0).quantize(_CENTAVO)
    if taxa < 0 or desconto < 0 or montagem < 0:
        raise HTTPException(status_code=400, detail="Taxas e desconto não podem ser negativos.")
    if desconto + dq > sub + taxa + montagem:
        raise HTTPException(status_code=400, detail="O desconto é maior que o pedido.")
    return {"subtotal": sub, "taxa_entrega": taxa, "taxa_montagem": montagem, "desconto_quantidade": dq,
            "desconto": desconto, "total": sub + taxa + montagem - dq - desconto}


def calcular(cur, id_unidade: int, dados: dict) -> tuple[list[dict], dict, dict]:
    """As linhas, os totais e o detalhe do desconto por quantidade — o mesmo cálculo para o orçamento, o pedido
    digitado e a prévia da tela (que só mostra: quem decide é isto aqui)."""
    linhas = montar_linhas(cur, id_unidade, dados["itens"])
    dq = desconto_por_quantidade(cur, id_unidade, linhas, dados.get("aplicar_desconto_quantidade", True))
    tot = totais(linhas, dados.get("taxa_entrega"), dados.get("desconto"), dados.get("taxa_montagem"), dq["valor"])
    return linhas, tot, dq


def conferir_condicao(dados: dict, total: Decimal, hoje: date) -> dict:
    """A condição de pagamento coerente com o total. Devolve só os campos que valem para ela."""
    cond = dados.get("condicao_pagamento") or "TUDO_NO_PEDIDO"
    if cond not in CONDICOES:
        raise HTTPException(status_code=400, detail="Condição de pagamento inválida.")
    meio = dados.get("meio_pagamento") or None
    if meio and meio not in MEIOS:
        raise HTTPException(status_code=400, detail="Meio de pagamento inválido.")
    # 🔑 222 (15/12/2026, dono): "Outro" leva uma descrição OPCIONAL (vale-refeição, permuta…); só nele.
    descricao = ((dados.get("meio_pagamento_descricao") or "").strip()[:80] or None) if meio == "OUTRO" else None
    sinal, venc = None, None
    if cond == "SINAL":
        # 🔑 Decisão 3 do dono: o sinal é escolhido em cada pedido (sem padrão obrigatório).
        if dados.get("sinal_valor") is None:
            raise HTTPException(status_code=400, detail="Informe o valor do sinal.")
        sinal = dec(dados["sinal_valor"]).quantize(_CENTAVO)
        if not (Decimal(0) < sinal < total):
            raise HTTPException(status_code=400, detail="O sinal tem de ser maior que zero e menor que o total.")
    if cond == "FATURADO":
        venc = dados.get("faturado_vencimento")
        if not venc:
            raise HTTPException(status_code=400, detail="Informe o vencimento do faturado.")
        if isinstance(venc, str):
            venc = date.fromisoformat(venc)
        if venc < hoje:
            raise HTTPException(status_code=400, detail="O vencimento do faturado não pode ser no passado.")
    return {"condicao_pagamento": cond, "sinal_valor": sinal, "meio_pagamento": meio,
            "meio_pagamento_descricao": descricao, "faturado_vencimento": venc}


def id_cliente_pelo_telefone(cur, telefone: str | None) -> int | None:
    """Liga ao cadastro de cliente que já existe com o mesmo telefone. NÃO cria cadastro: quem se cadastra é o cliente."""
    from services.reserva_clientes import sem_o_55
    d = sem_o_55(telefone)
    if len(d) < 10:
        return None
    cur.execute("SELECT id FROM reserva_clientes WHERE telefone = %s ORDER BY id LIMIT 1", (d,))
    r = cur.fetchone()
    return r["id"] if r else None


def buscar_clientes(cur, unidades: list[int] | None, termo: str) -> list[dict]:
    """🔑 (15/12/2026, pedido do dono) "O cliente no orçamento e pedido pode ser uma descrição livre ou um cliente já
    cadastrado — as duas ações no mesmo campo". A lista que aparece enquanto se digita: por nome (palavras soltas,
    sem acento) ou pelos dígitos do telefone. `unidades` None = todas (quem enxerga a rede)."""
    termo = (termo or "").strip()
    digitos = "".join(ch for ch in termo if ch.isdigit())
    if len(termo) < 2:
        return []
    cur.execute(
        """SELECT c.id, c.nome, c.telefone, c.cidade, u.nome AS loja
             FROM reserva_clientes c JOIN unidades u ON u.id = c.id_unidade
            WHERE (%(u)s::int[] IS NULL OR c.id_unidade = ANY(%(u)s))
              AND (busca_norm(c.nome) LIKE ALL (busca_padroes(%(t)s))
                   OR (length(%(d)s) >= 4 AND c.telefone LIKE '%%' || %(d)s || '%%'))
            ORDER BY lower(c.nome), c.id LIMIT 10""",
        {"u": unidades, "t": termo, "d": digitos})
    return [dict(r) for r in cur.fetchall()]


def cliente_valido(cur, id_cliente: int | None) -> int | None:
    """O cliente escolhido na lista, se existe (cadastro apagado no meio vira só o nome digitado)."""
    if not id_cliente:
        return None
    cur.execute("SELECT id FROM reserva_clientes WHERE id = %s", (id_cliente,))
    return id_cliente if cur.fetchone() else None


def telefone_ou_nada(telefone: str | None) -> str | None:
    from services.reserva_clientes import sem_o_55
    if not (telefone or "").strip():
        return None
    d = sem_o_55(telefone)
    if not 10 <= len(d) <= 11:
        raise HTTPException(status_code=422, detail="Confira o telefone: só o DDD e o número, como (47) 99910-5033.")
    return d


def criar_pedido(cur, id_unidade: int, id_usuario: int, cab: dict, linhas: list[dict], tot: dict,
                 cond: dict, origem: str, chave: str, observacao: str | None = None,
                 id_orcamento: int | None = None, orcamento_versao: int | None = None) -> int:
    """Grava o pedido da casa, já CONFIRMADO. Idempotente pela chave (regra 8). Devolve o id."""
    from services import pedidos
    cur.execute("SELECT id FROM pedidos WHERE id_unidade = %s AND chave = %s", (id_unidade, chave))
    ja = cur.fetchone()
    if ja:
        return ja["id"]
    if not cab.get("para_quando"):
        raise HTTPException(status_code=400, detail="Informe o dia e a hora da entrega ou retirada.")
    quando = cab["para_quando"]
    if isinstance(quando, str):
        quando = datetime.fromisoformat(quando)
    if quando.tzinfo is None:
        quando = quando.replace(tzinfo=pedidos._fuso())
    modo = cab.get("modo") or "RETIRADA"
    if modo not in ("RETIRADA", "ENTREGA"):
        raise HTTPException(status_code=400, detail="Modo inválido.")
    endereco = (cab.get("endereco") or "").strip() or None
    if modo == "ENTREGA" and not endereco:
        raise HTTPException(status_code=400, detail="Informe o endereço de entrega.")
    nome = (cab.get("nome") or "").strip()
    if not nome:
        raise HTTPException(status_code=400, detail="Informe o nome do cliente.")
    telefone = telefone_ou_nada(cab.get("telefone"))
    id_cliente = cliente_valido(cur, cab.get("id_cliente")) or id_cliente_pelo_telefone(cur, telefone)
    numero = pedidos._proximo_numero(cur, id_unidade)
    cur.execute(
        """INSERT INTO pedidos (id_unidade, numero, id_cliente, nome, telefone, modo, endereco, para_quando,
                                observacao, subtotal, taxa_entrega, desconto, total, chave, origem, canal,
                                condicao_pagamento, sinal_valor, meio_pagamento, faturado_vencimento,
                                id_orcamento, orcamento_versao, criado_por,
                                situacao, confirmado_em, confirmado_por, taxa_montagem, desconto_quantidade,
                                meio_pagamento_descricao)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                   'CONFIRMADO', now(), %s, %s, %s, %s)
           RETURNING id""",
        (id_unidade, numero, id_cliente, nome[:120], telefone, modo, endereco if modo == "ENTREGA" else None,
         quando, (observacao or "").strip()[:500] or None, tot["subtotal"], tot["taxa_entrega"],
         tot["desconto"], tot["total"], chave, origem, cab.get("canal"),
         cond["condicao_pagamento"], cond["sinal_valor"], cond["meio_pagamento"], cond["faturado_vencimento"],
         id_orcamento, orcamento_versao, id_usuario, id_usuario,
         tot.get("taxa_montagem") or 0, tot.get("desconto_quantidade") or 0, cond.get("meio_pagamento_descricao")))
    id_pedido = cur.fetchone()["id"]
    pedidos._gravar_itens(cur, id_pedido, linhas)
    # 🔑 217: os títulos do contas a receber, pela condição (o pedido da casa já nasce confirmado).
    from services import contas_receber
    contas_receber.gerar_do_pedido(cur, pedidos._pedido(cur, id_unidade, id_pedido), id_usuario)
    # 🔑 218: sem nada a pagar antes (na entrega, faturado), a OS nasce com o pedido.
    from services import ordens_servico
    ordens_servico.gerar_se_pode(cur, id_pedido, id_usuario)
    pedidos._historico(cur, id_pedido, "CRIADO", None, "CONFIRMADO",
                       {"origem": origem, "canal": cab.get("canal"), "orcamento": id_orcamento,
                        "versao": orcamento_versao}, id_usuario)
    return id_pedido


def digitar(cur, id_unidade: int, id_usuario: int, dados: dict) -> int:
    """🔑 O pedido digitado na tela (pedido do dono, 14/12/2026)."""
    from services import pedidos
    linhas, tot, _dq = calcular(cur, id_unidade, dados)
    cond = conferir_condicao(dados, tot["total"], pedidos._agora(cur).astimezone(pedidos._fuso()).date())
    id_pedido = criar_pedido(cur, id_unidade, id_usuario, dados, linhas, tot, cond, "CASA", dados["chave"],
                             dados.get("observacao"))
    if dados.get("recebido_agora"):
        receber_na_hora(cur, id_unidade, id_pedido, id_usuario, cond)
    # 🔑 220: o crédito do cliente abate o que ainda falta (depois do "já recebido", que vai primeiro ao sinal).
    from services import creditos_cliente
    creditos_cliente.aplicar(cur, id_unidade, id_pedido, id_usuario)
    return id_pedido


def receber_na_hora(cur, id_unidade: int, id_pedido: int, id_usuario: int, cond: dict) -> None:
    """🔑 217: "o sinal (ou o pagamento) já foi recebido" — marcado ao digitar ou ao aprovar o orçamento. Dá baixa
    no título que tinha de ser pago ANTES. Idempotente: repetido, não acha mais nada em aberto e não faz nada."""
    if cond["condicao_pagamento"] not in ("TUDO_NO_PEDIDO", "SINAL"):
        return
    if not cond.get("meio_pagamento"):
        raise HTTPException(status_code=400, detail="Para marcar como já recebido, escolha a forma de pagamento.")
    cur.execute("""SELECT id FROM contas_receber WHERE id_pedido = %s AND situacao = 'ABERTO' AND pagar_antes
                    ORDER BY id""", (id_pedido,))
    ids = [r["id"] for r in cur.fetchall()]
    if ids:
        from services import contas_receber
        contas_receber.receber(cur, id_unidade, id_usuario, ids, cond["meio_pagamento"],
                               observacao=cond.get("meio_pagamento_descricao") if cond["meio_pagamento"] == "OUTRO" else None)


def trocar_data(cur, id_unidade: int, id_pedido: int, id_usuario: int, para_quando: datetime) -> dict:
    """🔑 (15/12/2026, pedido do dono) "Esta data pode ser alterada no pedido": a data de entrega/retirada.

    Junto vão o dia de produção da OS (se ainda estava no dia antigo, ou depois do novo) e o vencimento dos títulos
    que se pagam NA entrega e seguem em aberto (o sinal e o faturado têm data própria e não mudam).
    ⚠️ Pedido entregue, cancelado ou recusado não muda: é história.
    """
    from services import pedidos
    from services.contas_receber import _dia_do_pedido
    p = pedidos._pedido(cur, id_unidade, id_pedido, travar=True)
    if p["situacao"] not in ("NOVO", "CONFIRMADO"):
        raise HTTPException(status_code=409, detail="Pedido entregue, cancelado ou recusado não muda de data.")
    if para_quando.tzinfo is None:
        para_quando = para_quando.replace(tzinfo=pedidos._fuso())
    antes = p["para_quando"]
    if antes == para_quando:
        return pedidos.obter(cur, id_unidade, id_pedido)
    dia_antes = _dia_do_pedido(p) if antes else None
    dia_novo = para_quando.astimezone(pedidos._fuso()).date()
    cur.execute("UPDATE pedidos SET para_quando = %s WHERE id = %s", (para_quando, id_pedido))
    cur.execute("""UPDATE ordens_servico SET produzir_em = %s
                    WHERE id_pedido = %s AND (produzir_em = %s OR produzir_em > %s)""",
                (dia_novo, id_pedido, dia_antes, dia_novo))
    hoje = pedidos._agora(cur).astimezone(pedidos._fuso()).date()
    cur.execute("""UPDATE contas_receber SET vencimento = %s
                    WHERE id_pedido = %s AND situacao = 'ABERTO' AND NOT pagar_antes
                      AND parcela IN ('SALDO', 'TOTAL')""", (max(dia_novo, hoje), id_pedido))
    fmt = lambda q: q.astimezone(pedidos._fuso()).strftime("%d/%m/%Y %H:%M") if q else None
    # ⚠️ `de`/`para` do histórico têm 12 letras: a data vai no detalhe.
    pedidos._historico(cur, id_pedido, "DATA", None, None, {"de": fmt(antes), "para": fmt(para_quando)}, id_usuario)
    return pedidos.obter(cur, id_unidade, id_pedido)
