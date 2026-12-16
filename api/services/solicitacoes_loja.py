"""Solicitação entre lojas POR ITEM, e a remessa como um status dela (migração 209, 11/12/2026).

🔑 Pedido do dono: "tudo na tela de solicitação, remessa vira um status … não criar uma solicitação, e sim uma lista
de produtos solicitados, onde todos estes itens podem entrar em uma remessa. Nesta remessa colocar a data para envio.
Os itens solicitados podem ter 3 destinos, que a matriz, ou a loja de quem foi solicitado, possa fazer:
  1. gerar uma remessa com a quantidade informada ou maior — em lote;
  2. gerar uma ordem de compra com os itens selecionados;
  3. gerar uma remessa com quantidade menor e, com o restante, abrir uma ordem de compra e deixar essa quantidade
     numa nova solicitação. Os que foram para a ordem de compra ficam anotados 'aguardando compra'."

Escolhas do dono (perguntadas): comprado na ordem → o item VOLTA para "solicitado", pronto para remessa (nada vai
sozinho); a remessa nasce PROGRAMADA com a data e só vira EM_TRANSITO no "Enviar"; o recebimento também é por aqui.

- O item NÃO mexe no estoque; a remessa também não, até ser recebida (047: o razão só se mexe no recebimento).
- Quantidade na unidade de ESTOQUE do produto (é nela que a remessa anda).
- Remessa a MENOS: o item original fica com `qtd_remessa` = o que foi, e o restante nasce como item NOVO
  (`id_item_origem`) — "solicitado" de novo, ou "aguardando compra" com a ordem de compra já aberta (destino 3).
"""

from datetime import date
from decimal import Decimal

from fastapi import HTTPException

from services import transferencias
from services.custos import dec

SOLICITADO, AGUARDANDO_COMPRA, EM_REMESSA, RECEBIDO, CANCELADO = (
    "SOLICITADO", "AGUARDANDO_COMPRA", "EM_REMESSA", "RECEBIDO", "CANCELADO")
SITUACOES = {SOLICITADO: "Solicitado", AGUARDANDO_COMPRA: "Aguardando compra", EM_REMESSA: "Em remessa",
             RECEBIDO: "Recebido", CANCELADO: "Cancelado"}
ABERTOS = (SOLICITADO, AGUARDANDO_COMPRA)
PROGRAMADA = "PROGRAMADA"
_PESO = {"HOJE": 0, "SEMANA": 1, "PODE_ESPERAR": 2}
# Um aviso por leva: quem pede item a item não dispara um WhatsApp por produto.
_JANELA_AVISO_MIN = 30


def _texto(v) -> str | None:
    t = (v or "").strip() if isinstance(v, str) else v
    return t or None


def _loja(cur, id_unidade: int) -> dict:
    cur.execute("SELECT id, nome, apelido, matriz, ativo FROM unidades WHERE id = %s", (id_unidade,))
    u = cur.fetchone()
    if not u or not u["ativo"]:
        raise HTTPException(status_code=404, detail="Loja não encontrada.")
    return dict(u)


def opcoes(cur, id_unidade: int) -> dict:
    """De quem a loja atual pode pedir (as outras lojas ativas, a matriz primeiro)."""
    cur.execute("""SELECT id, nome, apelido, matriz FROM unidades
                    WHERE ativo AND id <> %s ORDER BY matriz DESC, nome""", (id_unidade,))
    return {"fornecedoras": [dict(r) for r in cur.fetchall()]}


def _produto(cur, id_produto: int) -> dict:
    cur.execute("""SELECT id, nome, codigo, tipo, ativo, status, controla_estoque, um_estoque
                     FROM produtos WHERE id = %s""", (id_produto,))
    p = cur.fetchone()
    if not p:
        raise HTTPException(status_code=404, detail="Produto não encontrado.")
    if not p["controla_estoque"]:
        raise HTTPException(status_code=400, detail=f"{p['nome']} não controla estoque — não há o que mandar.")
    if not p["ativo"] or p["status"] == "ARQUIVADO":
        raise HTTPException(status_code=409, detail=f"{p['nome']} está inativo.")
    return dict(p)


def opcoes_do_produto(cur, id_unidade: int, id_produto: int) -> dict:
    """Ao escolher o produto: a unidade (a de estoque) e o que esta loja já tem pedido dele, em aberto."""
    p = _produto(cur, id_produto)
    cur.execute(
        """SELECT si.id, si.quantidade, si.status, si.id_unidade_fornecedora, u.nome AS pedido_por
             FROM solicitacao_itens si LEFT JOIN usuarios u ON u.id = si.criado_por
            WHERE si.id_unidade_solicitante = %s AND si.id_produto = %s AND si.status = ANY(%s)
            ORDER BY si.criado_em""", (id_unidade, id_produto, list(ABERTOS)))
    return {"id": p["id"], "nome": p["nome"], "um": p["um_estoque"], "abertos": [dict(r) for r in cur.fetchall()]}


def _fornecedora_padrao(cur, id_unidade: int, escolhida: int | None) -> dict:
    if escolhida:
        f = _loja(cur, escolhida)
    else:
        cur.execute("SELECT id FROM unidades WHERE ativo AND matriz AND id <> %s ORDER BY id LIMIT 1", (id_unidade,))
        m = cur.fetchone()
        if not m:
            raise HTTPException(status_code=400, detail="Diga de qual loja vai pedir.")
        f = _loja(cur, m["id"])
    if f["id"] == id_unidade:
        raise HTTPException(status_code=400, detail="A loja não pede para ela mesma: escolha outra loja.")
    return f


def pedir(cur, id_unidade: int, id_usuario: int, dados: dict) -> tuple[dict, bool]:
    """Um produto na lista de solicitados. Devolve `(item, novo?)`: a mesma `chave` devolve o mesmo (toque duplo).

    `somar_em`: soma num item ainda SOLICITADO desta loja, do mesmo produto e para a mesma loja.
    """
    if dados.get("chave"):
        cur.execute("SELECT id FROM solicitacao_itens WHERE chave = %s", (str(dados["chave"]),))
        antes = cur.fetchone()
        if antes:
            return obter(cur, antes["id"]), False
    p = _produto(cur, dados["id_produto"])
    forn = _fornecedora_padrao(cur, id_unidade, dados.get("id_unidade_fornecedora"))
    qtd = dec(dados["quantidade"])
    if qtd <= 0:
        raise HTTPException(status_code=400, detail="Informe a quantidade.")
    urgencia = dados.get("urgencia") or "SEMANA"
    obs = _texto(dados.get("observacao"))
    if dados.get("somar_em"):
        cur.execute("SELECT * FROM solicitacao_itens WHERE id = %s FOR UPDATE", (dados["somar_em"],))
        alvo = cur.fetchone()
        if (not alvo or alvo["status"] != SOLICITADO or alvo["id_unidade_solicitante"] != id_unidade
                or alvo["id_produto"] != p["id"] or alvo["id_unidade_fornecedora"] != forn["id"]):
            raise HTTPException(status_code=409, detail="Esse pedido já mudou: peça separado.")
        juntas = " · ".join(x for x in (alvo["observacao"], obs) if x) or None
        urg = min((alvo["urgencia"], urgencia), key=lambda u: _PESO[u])
        cur.execute("""UPDATE solicitacao_itens SET quantidade = quantidade + %s, observacao = %s, urgencia = %s
                        WHERE id = %s""", (qtd, juntas[:300] if juntas else None, urg, alvo["id"]))
        return obter(cur, alvo["id"]), True
    cur.execute(
        """INSERT INTO solicitacao_itens
               (id_unidade_solicitante, id_unidade_fornecedora, id_produto, quantidade, urgencia, observacao,
                chave, criado_por)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
        (id_unidade, forn["id"], p["id"], qtd, urgencia, obs,
         str(dados["chave"]) if dados.get("chave") else None, id_usuario))
    novo = cur.fetchone()["id"]
    _avisar_pedido(cur, id_unidade, forn["id"], novo)
    return obter(cur, novo), True


def _avisar_pedido(cur, id_solicitante: int, id_fornecedora: int, id_item: int) -> None:
    """184: o WhatsApp da loja que ATENDE — um por leva, não um por produto."""
    cur.execute(
        """SELECT 1 FROM solicitacao_itens
            WHERE id_unidade_solicitante = %s AND id_unidade_fornecedora = %s AND id <> %s
              AND criado_em > now() - make_interval(mins => %s) LIMIT 1""",
        (id_solicitante, id_fornecedora, id_item, _JANELA_AVISO_MIN))
    if cur.fetchone():
        return
    from services import notificacoes_loja
    notificacoes_loja.avisar(
        cur, id_fornecedora, "solicitacao_recebida",
        [notificacoes_loja.loja(cur, id_solicitante), id_item, notificacoes_loja.loja(cur, id_fornecedora), 1],
        f"item-{id_item}")


_COLUNAS = """
SELECT si.id, si.status, si.quantidade, si.urgencia, si.observacao, si.anotacao, si.criado_em, si.criado_por,
       si.id_unidade_solicitante, si.id_unidade_fornecedora, si.id_produto, si.id_item_origem,
       si.id_transferencia, si.qtd_remessa, si.id_ordem_item, si.cancelado_em, si.motivo_cancelamento,
       p.nome AS item, p.codigo, p.um_estoque AS um, p.id_categoria,
       us.nome AS loja_solicitante, uf.nome AS loja_fornecedora, uc.nome AS pedido_por, ux.nome AS cancelado_por_nome,
       t.status AS status_remessa, t.data_envio, oc.status AS status_ordem,
       coalesce((SELECT sum(s.quantidade) FROM estoque_saldos s
                  WHERE s.id_produto = si.id_produto AND s.id_unidade = si.id_unidade_fornecedora), 0)
           AS saldo_fornecedora
  FROM solicitacao_itens si
  JOIN produtos p ON p.id = si.id_produto
  JOIN unidades us ON us.id = si.id_unidade_solicitante
  JOIN unidades uf ON uf.id = si.id_unidade_fornecedora
  LEFT JOIN usuarios uc ON uc.id = si.criado_por
  LEFT JOIN usuarios ux ON ux.id = si.cancelado_por
  LEFT JOIN transferencias t ON t.id = si.id_transferencia
  LEFT JOIN ordem_compra_itens oc ON oc.id = si.id_ordem_item"""


def consulta_da_lista(*, id_unidade: int, status: list[str], busca: str | None = None,
                      outra_loja: int | None = None, pedido_por: int | None = None) -> tuple[str, tuple]:
    """Os itens em que a loja atual é um dos lados: o que ela pediu e o que pediram a ela. Sem LIMIT."""
    termo = f"%{busca.strip()}%" if busca and busca.strip() else None
    sql = _COLUNAS + """
 WHERE si.status = ANY(%s)
   AND (si.id_unidade_solicitante = %s OR si.id_unidade_fornecedora = %s)
   AND (%s::int IS NULL OR si.id_unidade_solicitante = %s OR si.id_unidade_fornecedora = %s)
   AND (%s::int IS NULL OR si.criado_por = %s)
   AND (%s::text IS NULL OR p.nome ILIKE %s OR p.codigo ILIKE %s)
 ORDER BY CASE si.urgencia WHEN 'HOJE' THEN 0 WHEN 'SEMANA' THEN 1 ELSE 2 END, si.criado_em, si.id"""
    return sql, (list(status), id_unidade, id_unidade, outra_loja, outra_loja, outra_loja,
                 pedido_por, pedido_por, termo, termo, termo)


def obter(cur, id_item: int) -> dict:
    cur.execute(_COLUNAS + " WHERE si.id = %s", (id_item,))
    r = cur.fetchone()
    if not r:
        raise HTTPException(status_code=404, detail="Item solicitado não encontrado.")
    return dict(r)


def resumo(cur, id_unidade: int) -> dict:
    """As contagens das abas, dos dois lados."""
    cur.execute(
        """SELECT status, count(*) AS n FROM solicitacao_itens
            WHERE (id_unidade_solicitante = %s OR id_unidade_fornecedora = %s) AND status = ANY(%s)
            GROUP BY status""", (id_unidade, id_unidade, [SOLICITADO, AGUARDANDO_COMPRA, EM_REMESSA]))
    r = {s: 0 for s in SITUACOES}
    r.update({x["status"]: x["n"] for x in cur.fetchall()})
    cur.execute("""SELECT count(*) AS n FROM transferencias
                    WHERE status IN ('PROGRAMADA', 'EM_TRANSITO')
                      AND (id_unidade_origem = %s OR id_unidade_destino = %s)""", (id_unidade, id_unidade))
    r["remessas"] = cur.fetchone()["n"]
    return r


def _travar(cur, ids: list[int]) -> list[dict]:
    unicos = sorted(set(int(i) for i in ids))
    if len(unicos) != len(ids):
        raise HTTPException(status_code=400, detail="O mesmo item veio duas vezes.")
    cur.execute("SELECT * FROM solicitacao_itens WHERE id = ANY(%s) ORDER BY id FOR UPDATE", (unicos,))
    linhas = [dict(r) for r in cur.fetchall()]
    if len(linhas) != len(unicos):
        raise HTTPException(status_code=404, detail="Item solicitado não encontrado.")
    return linhas


def _nome(cur, id_produto: int) -> str:
    cur.execute("SELECT nome FROM produtos WHERE id = %s", (id_produto,))
    return (cur.fetchone() or {}).get("nome", "o produto")


def _exigir_fornecedora(cur, linhas: list[dict], id_unidade: int) -> None:
    for l in linhas:
        if l["id_unidade_fornecedora"] != id_unidade:
            cur.execute("SELECT nome FROM unidades WHERE id = %s", (l["id_unidade_fornecedora"],))
            nome = (cur.fetchone() or {}).get("nome", "a loja que fornece")
            raise HTTPException(status_code=403,
                                detail=f"Quem atende é {nome}. Troque para ela no seletor de loja, no topo da tela.")


def corrigir(cur, id_unidade: int, id_usuario: int, id_item: int, dados: dict) -> dict:
    """Quantidade, para quando e observação de um item ainda SOLICITADO — por quem pediu ou por quem atende."""
    (l,) = _travar(cur, [id_item])
    if id_unidade not in (l["id_unidade_solicitante"], l["id_unidade_fornecedora"]):
        raise HTTPException(status_code=403, detail="Troque para uma das duas lojas no seletor, no topo da tela.")
    if l["status"] != SOLICITADO:
        raise HTTPException(status_code=409,
                            detail=f"{_nome(cur, l['id_produto'])} já está {SITUACOES[l['status']].lower()}.")
    qtd = dec(dados["quantidade"]) if dados.get("quantidade") is not None else l["quantidade"]
    if qtd <= 0:
        raise HTTPException(status_code=400, detail="Informe a quantidade.")
    cur.execute("""UPDATE solicitacao_itens SET quantidade = %s, urgencia = %s, observacao = %s WHERE id = %s""",
                (qtd, dados.get("urgencia") or l["urgencia"],
                 _texto(dados["observacao"]) if "observacao" in dados else l["observacao"], id_item))
    return obter(cur, id_item)


def cancelar(cur, id_unidade: int, id_usuario: int, ids: list[int], motivo: str | None) -> dict:
    """Quem pediu desiste, ou quem atende recusa (com o motivo). Só o que está aberto.

    ⚠️ Item aguardando compra: a linha da ordem de compra aberta para ele é cancelada junto (ela existia só
    por causa dele). Se já foi comprada, ela fica — a compra aconteceu.
    """
    linhas = _travar(cur, ids)
    for l in linhas:
        if id_unidade not in (l["id_unidade_solicitante"], l["id_unidade_fornecedora"]):
            raise HTTPException(status_code=403, detail="Troque para uma das duas lojas no seletor, no topo da tela.")
        if l["status"] not in ABERTOS:
            raise HTTPException(status_code=409, detail=f"{_nome(cur, l['id_produto'])} já está "
                                                        f"{SITUACOES[l['status']].lower()}: não dá para cancelar.")
    for l in linhas:
        if l["id_ordem_item"]:
            cur.execute("""UPDATE ordem_compra_itens SET status = 'CANCELADO', cancelado_em = now(), cancelado_por = %s
                            WHERE id = %s AND status IN ('AGUARDANDO', 'A_COMPRAR')""",
                        (id_usuario, l["id_ordem_item"]))
    cur.execute("""UPDATE solicitacao_itens SET status = 'CANCELADO', cancelado_em = now(), cancelado_por = %s,
                          motivo_cancelamento = %s
                    WHERE id = ANY(%s)""", (id_usuario, _texto(motivo), [l["id"] for l in linhas]))
    n = len(linhas)
    return {"ids": [l["id"] for l in linhas],
            "message": "1 item cancelado." if n == 1 else f"{n} itens cancelados."}


# --------------------------------------------------------------------------------------- destino 2: ordem de compra
def _abrir_ordem(cur, id_unidade: int, id_usuario: int, item: dict, quantidade: Decimal, pode_aprovar: bool) -> int:
    from services import ordens_compra
    cur.execute("SELECT nome FROM unidades WHERE id = %s", (item["id_unidade_solicitante"],))
    loja = cur.fetchone()["nome"]
    obs = " · ".join(x for x in (f"Para {loja} (solicitação {item['id']})", item.get("observacao")) if x)
    cur.execute("SELECT um_estoque FROM produtos WHERE id = %s", (item["id_produto"],))
    r = ordens_compra.adicionar(
        cur, id_unidade, id_usuario,
        {"id_produto": item["id_produto"], "quantidade": quantidade, "um": cur.fetchone()["um_estoque"],
         "urgencia": item.get("urgencia") or "SEMANA", "observacao": obs[:300]},
        pode_aprovar)
    return r["id"]


def gerar_ordem(cur, id_unidade: int, id_usuario: int, ids: list[int], pode_aprovar: bool) -> dict:
    """Destino 2: os itens escolhidos viram linhas da ordem de compra DESTA loja (a que atende), e ficam
    "aguardando compra". Comprados lá, voltam para "solicitado" (`sincronizar_ordem`)."""
    linhas = _travar(cur, ids)
    _exigir_fornecedora(cur, linhas, id_unidade)
    for l in linhas:
        if l["status"] != SOLICITADO:
            raise HTTPException(status_code=409, detail=f"{_nome(cur, l['id_produto'])} já está "
                                                        f"{SITUACOES[l['status']].lower()}.")
    ordens = []
    for l in linhas:
        id_ordem = _abrir_ordem(cur, id_unidade, id_usuario, l, l["quantidade"], pode_aprovar)
        cur.execute("""UPDATE solicitacao_itens SET status = 'AGUARDANDO_COMPRA', id_ordem_item = %s,
                              anotacao = 'Aguardando compra (ordem de compra)'
                        WHERE id = %s""", (id_ordem, l["id"]))
        ordens.append(id_ordem)
    n = len(linhas)
    return {"ids": [l["id"] for l in linhas], "ordens": ordens,
            "message": ("1 item foi" if n == 1 else f"{n} itens foram") + " para a ordem de compra."
                       + ("" if pode_aprovar else " Aguardam aprovação lá.")}


def sincronizar_ordem(cur, ids_ordem: list[int]) -> int:
    """🔑 Chamado pela ordem de compra (comprar, voltar, cancelar, recusar): o item solicitado acompanha a linha.

    - comprada → volta para SOLICITADO, "Comprado em dd/mm — pronto para enviar" (escolha do dono);
    - cancelada ou recusada → volta para SOLICITADO, dizendo isso;
    - voltou para "a comprar" (comprado por engano) → aguardando compra de novo.
    """
    if not ids_ordem:
        return 0
    cur.execute(
        """SELECT si.id, si.status, si.anotacao, oc.status AS st_ordem
             FROM solicitacao_itens si JOIN ordem_compra_itens oc ON oc.id = si.id_ordem_item
            WHERE si.id_ordem_item = ANY(%s) AND si.status = ANY(%s)
            ORDER BY si.id FOR UPDATE OF si""", (list(ids_ordem), list(ABERTOS)))
    hoje = date.today().strftime("%d/%m")
    mudou = 0
    for r in cur.fetchall():
        nova = None
        if r["status"] == AGUARDANDO_COMPRA and r["st_ordem"] == "COMPRADO":
            nova = (SOLICITADO, f"Comprado em {hoje} — pronto para enviar")
        elif r["status"] == AGUARDANDO_COMPRA and r["st_ordem"] in ("CANCELADO", "RECUSADO"):
            nova = (SOLICITADO, f"A compra foi {'recusada' if r['st_ordem'] == 'RECUSADO' else 'cancelada'} em {hoje}")
        elif r["status"] == SOLICITADO and r["st_ordem"] in ("A_COMPRAR", "AGUARDANDO") \
                and (r["anotacao"] or "").startswith("Comprado"):
            nova = (AGUARDANDO_COMPRA, "Aguardando compra (ordem de compra)")
        if nova:
            cur.execute("UPDATE solicitacao_itens SET status = %s, anotacao = %s WHERE id = %s", (*nova, r["id"]))
            mudou += 1
    return mudou


# ------------------------------------------------------------------------------- destinos 1 e 3: remessa
def locais_de_saida(cur, id_unidade: int, ids: list[int]) -> dict:
    """Para a janela da remessa: cada item com os locais DESTA loja onde o produto tem saldo (o de mais saldo
    primeiro, já sugerido) — e as remessas PROGRAMADAS para a mesma loja, onde dá para juntar."""
    cur.execute(_COLUNAS + " WHERE si.id = ANY(%s) ORDER BY p.nome, si.id", (list(ids),))
    itens = [dict(r) for r in cur.fetchall()]
    _exigir_fornecedora(cur, itens, id_unidade)
    cur.execute("""SELECT id, nome, principal FROM locais_estoque WHERE ativo AND id_unidade = %s
                    ORDER BY principal DESC, nome""", (id_unidade,))
    todos = [dict(r) for r in cur.fetchall()]
    for i in itens:
        cur.execute("""SELECT s.id_local, s.quantidade FROM estoque_saldos s
                         JOIN locais_estoque l ON l.id = s.id_local AND l.ativo
                        WHERE s.id_produto = %s AND s.id_unidade = %s AND s.quantidade > 0
                        ORDER BY s.quantidade DESC""", (i["id_produto"], id_unidade))
        saldos = {r["id_local"]: r["quantidade"] for r in cur.fetchall()}
        i["locais"] = [{**l, "saldo": saldos.get(l["id"], 0)} for l in todos]
        i["locais"].sort(key=lambda l: (-(l["saldo"] or 0), not l["principal"], l["nome"]))
        i["id_local_sugerido"] = i["locais"][0]["id"] if i["locais"] else None
    destinos = sorted({i["id_unidade_solicitante"] for i in itens})
    # 🔑 (16/12/2026, melhoria #6) Também as EM TRÂNSITO: enquanto ninguém recebeu, dá para pôr mais coisa nelas.
    cur.execute("""SELECT t.id, t.status, t.data_envio, t.id_unidade_destino, u.nome AS loja_destino,
                          (SELECT count(*) FROM transferencia_itens x WHERE x.id_transferencia = t.id) AS itens
                     FROM transferencias t JOIN unidades u ON u.id = t.id_unidade_destino
                    WHERE t.status IN ('PROGRAMADA', 'EM_TRANSITO') AND t.id_unidade_origem = %s
                      AND t.id_unidade_destino = ANY(%s)
                    ORDER BY t.status DESC, t.data_envio NULLS LAST, t.id""", (id_unidade, destinos))
    return {"itens": itens, "remessas_programadas": [dict(r) for r in cur.fetchall()]}


def gerar_remessa(cur, id_unidade: int, id_usuario: int, itens: list[dict], data_envio: date | None,
                  observacao: str | None, id_remessa: int | None, pode_aprovar: bool) -> dict:
    """Destinos 1 e 3, em lote. Uma remessa PROGRAMADA por loja de destino (ou junta numa programada que já existe).

    Cada item: `{id, quantidade, id_local_origem, restante}` — quantidade igual ou maior que a pedida vai inteira;
    menor, o restante vira item NOVO: `restante="COMPRAR"` abre a ordem de compra (aguardando compra) e
    `"PENDENTE"` deixa só solicitado.
    """
    linhas = {l["id"]: l for l in _travar(cur, [i["id"] for i in itens])}
    _exigir_fornecedora(cur, list(linhas.values()), id_unidade)
    for l in linhas.values():
        if l["status"] != SOLICITADO:
            raise HTTPException(status_code=409, detail=f"{_nome(cur, l['id_produto'])} está "
                                                        f"{SITUACOES[l['status']].lower()}: só vai para remessa o "
                                                        "que está solicitado.")
    por_destino: dict[int, list[dict]] = {}
    for i in itens:
        q = dec(i["quantidade"])
        if q <= 0:
            raise HTTPException(status_code=400, detail=f"Quantidade de {_nome(cur, linhas[i['id']]['id_produto'])} "
                                                        "precisa ser maior que zero.")
        if not i.get("id_local_origem"):
            raise HTTPException(status_code=400, detail="Diga de que local sai cada produto.")
        por_destino.setdefault(linhas[i["id"]]["id_unidade_solicitante"], []).append({**i, "quantidade": q})
    if id_remessa and len(por_destino) > 1:
        raise HTTPException(status_code=400, detail="Para juntar numa remessa que já existe, escolha itens de uma loja só.")

    remessas, restantes = [], []
    for id_destino, grupo in por_destino.items():
        # O mesmo produto saindo do mesmo local, de dois pedidos, vira uma linha só na remessa.
        somados: dict[tuple[int, int], Decimal] = {}
        for i in grupo:
            chave = (linhas[i["id"]]["id_produto"], int(i["id_local_origem"]))
            somados[chave] = somados.get(chave, Decimal(0)) + i["quantidade"]
        if id_remessa:
            t = transferencias._remessa(cur, id_remessa, travar=True)
            # (melhoria #6) Programada ou em trânsito: o envio não mexeu no estoque, então ainda dá para acrescentar.
            if (t["status"] not in (PROGRAMADA, "EM_TRANSITO") or t["id_unidade_origem"] != id_unidade
                    or t["id_unidade_destino"] != id_destino):
                raise HTTPException(status_code=409,
                                    detail=f"A remessa {id_remessa} já não aceita itens (recebida, cancelada ou de outra loja).")
            for (id_produto, id_local), q in somados.items():
                _local_da_loja(cur, id_local, id_unidade)
                cur.execute(
                    """INSERT INTO transferencia_itens (id_transferencia, id_produto, id_local_origem, qtd_enviada)
                       VALUES (%s, %s, %s, %s)
                       ON CONFLICT (id_transferencia, id_produto, id_local_origem)
                       DO UPDATE SET qtd_enviada = transferencia_itens.qtd_enviada + EXCLUDED.qtd_enviada""",
                    (id_remessa, id_produto, id_local, q))
            if data_envio and t["status"] == PROGRAMADA:
                cur.execute("UPDATE transferencias SET data_envio = %s WHERE id = %s", (data_envio, id_remessa))
            id_t = id_remessa
        else:
            r = transferencias.enviar(
                cur, itens=[{"id_produto": p, "id_local_origem": l, "quantidade": q} for (p, l), q in somados.items()],
                id_usuario=id_usuario, id_unidade_destino=id_destino, observacao=_texto(observacao),
                programada=True, data_envio=data_envio)
            id_t = r["id"]
        remessas.append(id_t)
        for i in grupo:
            l = linhas[i["id"]]
            cur.execute("""UPDATE solicitacao_itens SET status = 'EM_REMESSA', id_transferencia = %s, qtd_remessa = %s,
                                  anotacao = NULL
                            WHERE id = %s""", (id_t, i["quantidade"], l["id"]))
            falta = l["quantidade"] - i["quantidade"]
            if falta > 0:
                comprar = (i.get("restante") or "COMPRAR") == "COMPRAR"
                cur.execute(
                    """INSERT INTO solicitacao_itens
                           (id_unidade_solicitante, id_unidade_fornecedora, id_produto, quantidade, urgencia,
                            observacao, id_item_origem, criado_em, criado_por, anotacao)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
                    (l["id_unidade_solicitante"], l["id_unidade_fornecedora"], l["id_produto"], falta, l["urgencia"],
                     l["observacao"], l["id"], l["criado_em"], l["criado_por"],
                     f"Restante da solicitação {l['id']} (remessa {id_t})"))
                novo = cur.fetchone()["id"]
                if comprar:
                    id_ordem = _abrir_ordem(cur, id_unidade, id_usuario, {**l, "id": novo}, falta, pode_aprovar)
                    cur.execute("""UPDATE solicitacao_itens SET status = 'AGUARDANDO_COMPRA', id_ordem_item = %s,
                                          anotacao = %s WHERE id = %s""",
                                (id_ordem, f"Aguardando compra — restante da remessa {id_t}", novo))
                restantes.append({"id": novo, "quantidade": falta, "comprar": comprar})
    frase = ("Remessa " + ", ".join(str(x) for x in remessas) if len(remessas) <= 3 else f"{len(remessas)} remessas")
    frase += " programada" + ("s" if len(remessas) > 1 else "") + (" (juntou na que já existia)" if id_remessa else "")
    if restantes:
        compra = sum(1 for r in restantes if r["comprar"])
        frase += f"; {len(restantes)} restante(s) " + (f"— {compra} na ordem de compra" if compra else "ficam solicitados")
    return {"remessas": remessas, "restantes": restantes, "message": frase + "."}


def _local_da_loja(cur, id_local: int, id_unidade: int) -> None:
    cur.execute("SELECT nome, id_unidade, ativo FROM locais_estoque WHERE id = %s", (id_local,))
    l = cur.fetchone()
    if not l or l["id_unidade"] != id_unidade or not l["ativo"]:
        raise HTTPException(status_code=400, detail="O local de saída precisa ser um local ativo desta loja.")


# ------------------------------------------------------------------------------- a remessa programada
def _programada(cur, id_transferencia: int, id_unidade: int) -> dict:
    t = transferencias._remessa(cur, id_transferencia, travar=True)
    if t["id_unidade_origem"] != id_unidade:
        raise HTTPException(status_code=403, detail="Quem mexe na remessa é a loja que manda. Troque no seletor.")
    if t["status"] != PROGRAMADA:
        raise HTTPException(status_code=409, detail="A remessa já foi enviada: não dá mais para mexer nela.")
    return dict(t)


def enviar_remessa(cur, id_transferencia: int, id_unidade: int, id_usuario: int) -> dict:
    """PROGRAMADA → EM_TRANSITO: agora conta como em trânsito e a filial pode receber; o aviso sai agora."""
    t = _programada(cur, id_transferencia, id_unidade)
    cur.execute("SELECT count(*) AS n FROM transferencia_itens WHERE id_transferencia = %s", (id_transferencia,))
    n = cur.fetchone()["n"]
    if not n:
        raise HTTPException(status_code=409, detail="A remessa está vazia.")
    cur.execute("""UPDATE transferencias SET status = 'EM_TRANSITO', enviada_em = now(), id_usuario_envio = %s
                    WHERE id = %s""", (id_usuario, id_transferencia))
    from services import notificacoes_loja
    notificacoes_loja.avisar(
        cur, t["id_unidade_destino"], "remessa_a_caminho",
        [id_transferencia, notificacoes_loja.loja(cur, t["id_unidade_origem"]),
         notificacoes_loja.loja(cur, t["id_unidade_destino"]), n], str(id_transferencia))
    return {"id": id_transferencia, "status": "EM_TRANSITO", "message": f"Remessa {id_transferencia} enviada."}


def alterar_data(cur, id_transferencia: int, id_unidade: int, data_envio: date | None) -> dict:
    _programada(cur, id_transferencia, id_unidade)
    cur.execute("UPDATE transferencias SET data_envio = %s WHERE id = %s", (data_envio, id_transferencia))
    return {"id": id_transferencia, "data_envio": data_envio, "message": "Data de envio alterada."}


def tirar_da_remessa(cur, id_transferencia: int, id_unidade: int, ids: list[int]) -> dict:
    """Tira itens solicitados de uma remessa PROGRAMADA: voltam para "solicitado"; a linha da remessa diminui
    (ou some). Remessa que fica vazia é cancelada."""
    _programada(cur, id_transferencia, id_unidade)
    linhas = _travar(cur, ids)
    for l in linhas:
        if l["id_transferencia"] != id_transferencia or l["status"] != EM_REMESSA:
            raise HTTPException(status_code=409, detail=f"{_nome(cur, l['id_produto'])} não está nesta remessa.")
        cur.execute("""SELECT id, qtd_enviada FROM transferencia_itens
                        WHERE id_transferencia = %s AND id_produto = %s ORDER BY qtd_enviada DESC, id""",
                    (id_transferencia, l["id_produto"]))
        resta = dec(l["qtd_remessa"])
        for ti in cur.fetchall():
            if resta <= 0:
                break
            tira = min(resta, dec(ti["qtd_enviada"]))
            if tira >= dec(ti["qtd_enviada"]):
                cur.execute("DELETE FROM transferencia_itens WHERE id = %s", (ti["id"],))
            else:
                cur.execute("UPDATE transferencia_itens SET qtd_enviada = qtd_enviada - %s WHERE id = %s",
                            (tira, ti["id"]))
            resta -= tira
        cur.execute("""UPDATE solicitacao_itens SET status = 'SOLICITADO', id_transferencia = NULL, qtd_remessa = NULL,
                              anotacao = %s WHERE id = %s""", (f"Saiu da remessa {id_transferencia}", l["id"]))
    cur.execute("SELECT count(*) AS n FROM transferencia_itens WHERE id_transferencia = %s", (id_transferencia,))
    vazia = cur.fetchone()["n"] == 0
    if vazia:
        cur.execute("UPDATE transferencias SET status = 'CANCELADA', cancelada_em = now() WHERE id = %s",
                    (id_transferencia,))
    n = len(linhas)
    return {"ids": [l["id"] for l in linhas], "remessa_cancelada": vazia,
            "message": ("1 item voltou" if n == 1 else f"{n} itens voltaram") + " para solicitados"
                       + (" e a remessa, vazia, foi cancelada." if vazia else ".")}


# ------------------------------------------------------------------------------- o que a remessa faz com os itens
def ao_receber(cur, id_transferencia: int) -> None:
    cur.execute("""UPDATE solicitacao_itens SET status = 'RECEBIDO', anotacao = NULL
                    WHERE id_transferencia = %s AND status = 'EM_REMESSA'""", (id_transferencia,))


def ao_desfazer(cur, id_transferencia: int, por: str) -> int:
    """Remessa cancelada ou excluída: os itens dela voltam para "solicitado", dizendo por quê."""
    cur.execute("""UPDATE solicitacao_itens SET status = 'SOLICITADO', id_transferencia = NULL, qtd_remessa = NULL,
                          anotacao = %s
                    WHERE id_transferencia = %s AND status IN ('EM_REMESSA', 'RECEBIDO')""",
                (f"Remessa {id_transferencia} {por} — voltou para solicitados", id_transferencia))
    return cur.rowcount


def itens_da_remessa(cur, id_transferencia: int) -> list[dict]:
    """Os itens solicitados que uma remessa leva (a tela da remessa mostra de que pedido veio cada um)."""
    cur.execute(_COLUNAS + " WHERE si.id_transferencia = %s ORDER BY p.nome, si.id", (id_transferencia,))
    return [dict(r) for r in cur.fetchall()]
