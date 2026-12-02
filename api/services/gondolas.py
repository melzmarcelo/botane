"""Gôndolas: o planograma (o que fica em cada local de exposição, e quanto), a reposição e o encerramento do dia.

🔑 **Pedido do dono (02/12/2026)**, migração 176. No varejo: *planograma* (o que mora em cada gôndola),
*reposição/abastecimento* (o que levar até ela) e *ruptura* (a gôndola vazia, o que se quer evitar).

    planograma do dia ──▶ a venda baixa da gôndola (`local_da_venda`)
          │
          └──▶ reposição: alvo − saldo da gôndola ─┬─ tem em outro local → transferir (com um clique, depois de repor)
                                                    ├─ é produzido e falta → produzir (agenda de produção)
                                                    └─ é comprado e falta → comprar
    fim do dia ──▶ a pessoa confirma o que FICA, VOLTA (para o abastecimento) ou SAI (perda: sobra de vitrine)

🔑 **Três camadas, e num dia vale a MAIS específica** do produto naquela gôndola: período (sazonal) > dia da
semana > fixo. Assim "vitrine de segunda" e "panetone de dezembro" convivem com o fixo sem somar duas vezes.
⚠️ Transferência e perda passam pelo motor de estoque de sempre (`estoque.transferir`/`lancar`): este serviço
não escreve no razão por conta própria.
"""

from datetime import date, timedelta
from decimal import Decimal

from fastapi import HTTPException
from psycopg2.extras import Json

from services import estoque, producao_agenda
from services.custos import dec

TIPOS = ("FIXO", "SEMANA", "PERIODO")
DIAS = {1: "seg", 2: "ter", 3: "qua", 4: "qui", 5: "sex", 6: "sáb", 7: "dom"}
ACOES_FIM = ("FICA", "VOLTA", "SAI")
_PRODUZIDOS = ("PRODUZIDO", "KIT")


# ----------------------------------------------------------------------------- os locais

def _local(cur, id_unidade: int, id_local: int, exposicao: bool | None = None) -> dict:
    cur.execute("""SELECT id, nome, id_unidade, exposicao, id_local_abastece, prioridade_gondola, ativo
                     FROM locais_estoque WHERE id = %s""", (id_local,))
    l = cur.fetchone()
    if not l or l["id_unidade"] != id_unidade:
        raise HTTPException(status_code=404, detail="Local não encontrado nesta loja.")
    if exposicao is True and not l["exposicao"]:
        raise HTTPException(status_code=409, detail=f"{l['nome']} não está marcado como gôndola.")
    return dict(l)


def locais(cur, id_unidade: int) -> list[dict]:
    """Os locais ativos da loja, com a marca de gôndola e quantos itens o planograma tem."""
    cur.execute(
        """SELECT l.id, l.nome, l.exposicao, l.id_local_abastece, a.nome AS abastece, l.prioridade_gondola,
                  (SELECT count(*) FROM gondola_itens g WHERE g.id_local = l.id AND g.ativo) AS itens
             FROM locais_estoque l LEFT JOIN locais_estoque a ON a.id = l.id_local_abastece
            WHERE l.id_unidade = %s AND l.ativo
            ORDER BY l.exposicao DESC, l.prioridade_gondola, lower(l.nome)""", (id_unidade,))
    return [dict(r) for r in cur.fetchall()]


def configurar_local(cur, id_unidade: int, id_local: int, exposicao: bool, id_local_abastece: int | None,
                     prioridade: int) -> dict:
    l = _local(cur, id_unidade, id_local)
    if id_local_abastece:
        if id_local_abastece == id_local:
            raise HTTPException(status_code=400, detail="A gôndola não se abastece dela mesma.")
        _local(cur, id_unidade, id_local_abastece)
    cur.execute("""UPDATE locais_estoque SET exposicao = %s, id_local_abastece = %s, prioridade_gondola = %s
                    WHERE id = %s""", (exposicao, id_local_abastece if exposicao else None, prioridade, id_local))
    return {**l, "exposicao": exposicao, "id_local_abastece": id_local_abastece, "prioridade_gondola": prioridade}


# ----------------------------------------------------------------------------- o planograma

_ITEM = """SELECT g.id, g.id_local, g.id_produto, p.nome AS produto, p.codigo, p.um_estoque, p.tipo AS tipo_produto,
                  g.tipo, g.dias, g.data_de, g.data_ate, g.quantidade_alvo, g.ponto_reposicao, g.ativo
             FROM gondola_itens g JOIN produtos p ON p.id = g.id_produto"""


def itens(cur, id_unidade: int, id_local: int) -> list[dict]:
    _local(cur, id_unidade, id_local)
    cur.execute(f"""{_ITEM} WHERE g.id_local = %s AND g.ativo
                    ORDER BY CASE g.tipo WHEN 'FIXO' THEN 0 WHEN 'SEMANA' THEN 1 ELSE 2 END,
                             g.dias, g.data_de, lower(p.nome)""", (id_local,))
    return [dict(r) for r in cur.fetchall()]


def gravar_item(cur, id_unidade: int, id_local: int, d: dict, id_usuario: int, id_item: int | None = None) -> dict:
    """Uma linha do planograma. ⚠️ O produto precisa controlar estoque: a gôndola é um saldo."""
    _local(cur, id_unidade, id_local, exposicao=True)
    cur.execute("SELECT nome, ativo, controla_estoque FROM produtos WHERE id = %s", (d["id_produto"],))
    p = cur.fetchone()
    if not p:
        raise HTTPException(status_code=404, detail="Produto não encontrado.")
    if not p["ativo"] or not p["controla_estoque"]:
        raise HTTPException(status_code=400, detail=f"{p['nome']} não controla estoque (ou está inativo): "
                                                    "não entra numa gôndola.")
    tipo = d["tipo"]
    dias = sorted(set(d.get("dias") or [])) if tipo == "SEMANA" else None
    data_de = d.get("data_de") if tipo == "PERIODO" else None
    data_ate = d.get("data_ate") if tipo == "PERIODO" else None
    if tipo == "SEMANA" and not dias:
        raise HTTPException(status_code=400, detail="Escolha os dias da semana.")
    if tipo == "PERIODO" and (not data_de or not data_ate or data_ate < data_de):
        raise HTTPException(status_code=400, detail="Informe o período (de e até, com o fim depois do início).")
    alvo, ponto = dec(d["quantidade_alvo"]), (dec(d["ponto_reposicao"]) if d.get("ponto_reposicao") is not None else None)
    if ponto is not None and ponto >= alvo:
        raise HTTPException(status_code=400, detail="O ponto de reposição precisa ser menor que a quantidade da gôndola.")
    params = (id_local, d["id_produto"], tipo, dias, data_de, data_ate, alvo, ponto)
    try:
        cur.execute("SAVEPOINT item_gondola")
        if id_item:
            cur.execute("""UPDATE gondola_itens SET id_local = %s, id_produto = %s, tipo = %s, dias = %s, data_de = %s,
                                  data_ate = %s, quantidade_alvo = %s, ponto_reposicao = %s, atualizado_em = now()
                            WHERE id = %s AND id_local = %s AND ativo RETURNING id""", params + (id_item, id_local))
        else:
            cur.execute("""INSERT INTO gondola_itens (id_local, id_produto, tipo, dias, data_de, data_ate,
                                                      quantidade_alvo, ponto_reposicao, criado_por)
                           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""", params + (id_usuario,))
        r = cur.fetchone()
        cur.execute("RELEASE SAVEPOINT item_gondola")
    except Exception as e:  # noqa: BLE001
        cur.execute("ROLLBACK TO SAVEPOINT item_gondola")
        if getattr(getattr(e, "diag", None), "constraint_name", None) == "ux_gondola_fixo":
            raise HTTPException(status_code=409, detail=f"{p['nome']} já está fixo nesta gôndola: mude a quantidade dele.")
        raise
    if not r:
        raise HTTPException(status_code=404, detail="Item do planograma não encontrado.")
    cur.execute(f"{_ITEM} WHERE g.id = %s", (r["id"],))
    return dict(cur.fetchone())


def remover_item(cur, id_unidade: int, id_local: int, id_item: int) -> None:
    _local(cur, id_unidade, id_local)
    cur.execute("DELETE FROM gondola_itens WHERE id = %s AND id_local = %s RETURNING id", (id_item, id_local))
    if not cur.fetchone():
        raise HTTPException(status_code=404, detail="Item do planograma não encontrado.")


# 🔑 O planograma VIGENTE num dia: por gôndola e produto, a camada mais específica que vale naquele dia.
_VIGENTE = """
    SELECT DISTINCT ON (g.id_local, g.id_produto)
           g.id, g.id_local, l.nome AS gondola, l.prioridade_gondola, l.id_local_abastece, g.id_produto, g.tipo,
           g.quantidade_alvo, g.ponto_reposicao
      FROM gondola_itens g
      JOIN locais_estoque l ON l.id = g.id_local
     WHERE l.id_unidade = %(u)s AND l.exposicao AND l.ativo AND g.ativo
       AND (g.tipo = 'FIXO'
            OR (g.tipo = 'SEMANA' AND %(dia)s = ANY(g.dias))
            OR (g.tipo = 'PERIODO' AND %(data)s BETWEEN g.data_de AND g.data_ate))
     ORDER BY g.id_local, g.id_produto,
              CASE g.tipo WHEN 'PERIODO' THEN 0 WHEN 'SEMANA' THEN 1 ELSE 2 END, g.id DESC"""


def _p(id_unidade: int, data: date) -> dict:
    return {"u": id_unidade, "data": data, "dia": data.isoweekday()}


def vigentes(cur, id_unidade: int, data: date) -> list[dict]:
    cur.execute(_VIGENTE, _p(id_unidade, data))
    return [dict(r) for r in cur.fetchall()]


def local_da_venda(cur, id_unidade: int, id_produto: int, data: date) -> int | None:
    """De que gôndola a venda deste produto baixa NAQUELE dia (a de menor prioridade), ou `None`.

    🔑 Pedido do dono: "esta gôndola deve ser o local que o PDV vai retirar o produto na venda". Fora do
    planograma do dia, quem decide continua sendo o local de venda do produto.
    """
    cur.execute(f"""SELECT v.id_local FROM ({_VIGENTE}) v WHERE v.id_produto = %(prod)s
                     ORDER BY v.prioridade_gondola, v.id_local LIMIT 1""", {**_p(id_unidade, data), "prod": id_produto})
    r = cur.fetchone()
    return r["id_local"] if r else None


# ----------------------------------------------------------------------------- a reposição

def reposicao(cur, id_unidade: int, data: date) -> dict:
    """O painel do dia: por gôndola e item, o alvo, o saldo, quanto repor e de onde vem (transferir, produzir,
    comprar). ⚠️ O saldo é o de AGORA: para o dia seguinte, a conta já considera o que está na gôndola hoje."""
    vig = vigentes(cur, id_unidade, data)
    if not vig:
        return {"data": data, "linhas": [], "resumo": {"itens": 0, "repor": 0, "transferir": 0, "produzir": 0,
                                                        "comprar": 0, "ruptura": 0}}
    produtos = sorted({v["id_produto"] for v in vig})
    cur.execute("""SELECT id, nome, codigo, um_estoque, tipo, producao_propria, id_local_padrao FROM produtos
                    WHERE id = ANY(%s)""", (produtos,))
    prod = {r["id"]: dict(r) for r in cur.fetchall()}
    cur.execute("""SELECT s.id_produto, s.id_local, l.nome, l.exposicao, s.quantidade
                     FROM estoque_saldos s JOIN locais_estoque l ON l.id = s.id_local
                    WHERE s.id_unidade = %s AND s.id_produto = ANY(%s) AND l.ativo""", (id_unidade, produtos))
    saldos: dict[int, dict[int, dict]] = {}
    for r in cur.fetchall():
        saldos.setdefault(r["id_produto"], {})[r["id_local"]] = dict(r)
    cur.execute("""SELECT id_produto, sum(quantidade) AS q FROM producao_agenda
                    WHERE id_unidade = %s AND data_prevista = %s AND status = 'PLANEJADA' AND id_produto = ANY(%s)
                    GROUP BY id_produto""", (id_unidade, data, produtos))
    agendado = {r["id_produto"]: r["q"] for r in cur.fetchall()}
    cur.execute("SELECT id, nome FROM locais_estoque WHERE id_unidade = %s AND ativo", (id_unidade,))
    nomes = {r["id"]: r["nome"] for r in cur.fetchall()}

    # O estoque de fora das gôndolas é dividido entre as gôndolas que pedem o mesmo produto (na ordem da prioridade).
    reservado: dict[tuple[int, int], Decimal] = {}
    linhas = []
    for v in sorted(vig, key=lambda x: (x["prioridade_gondola"], x["gondola"], prod[x["id_produto"]]["nome"])):
        p = prod[v["id_produto"]]
        do_produto = saldos.get(v["id_produto"], {})
        na_gondola = dec((do_produto.get(v["id_local"]) or {}).get("quantidade") or 0)
        alvo = dec(v["quantidade_alvo"])
        repor = max(alvo - na_gondola, Decimal(0))
        # As origens possíveis: o abastecimento da gôndola primeiro, depois os outros locais que não são gôndola.
        origens = []
        for id_l, s in do_produto.items():
            if id_l == v["id_local"] or s["exposicao"]:
                continue
            livre = dec(s["quantidade"]) - reservado.get((v["id_produto"], id_l), Decimal(0))
            if livre > 0:
                origens.append({"id_local": id_l, "nome": s["nome"], "disponivel": livre})
        origens.sort(key=lambda o: (o["id_local"] != v["id_local_abastece"], o["id_local"] != p["id_local_padrao"],
                                    -o["disponivel"]))
        sugerida = origens[0] if origens else None
        transferir = min(repor, sugerida["disponivel"]) if sugerida else Decimal(0)
        if sugerida and transferir > 0:
            chave = (v["id_produto"], sugerida["id_local"])
            reservado[chave] = reservado.get(chave, Decimal(0)) + transferir
        falta = repor - transferir
        produzido = p["tipo"] in _PRODUZIDOS or p["producao_propria"]
        ponto = dec(v["ponto_reposicao"]) if v["ponto_reposicao"] is not None else None
        linhas.append({
            "id_local": v["id_local"], "gondola": v["gondola"], "id_produto": v["id_produto"], "produto": p["nome"],
            "codigo": p["codigo"], "um": p["um_estoque"], "camada": v["tipo"],
            "alvo": alvo, "ponto": ponto, "na_gondola": na_gondola, "repor": repor,
            "ruptura": na_gondola <= 0 or (ponto is not None and na_gondola <= ponto),
            "origens": origens, "id_local_origem": sugerida["id_local"] if sugerida else v["id_local_abastece"],
            "origem": sugerida["nome"] if sugerida else nomes.get(v["id_local_abastece"]),
            "transferir": transferir, "falta": falta,
            "acao_falta": ("PRODUZIR" if produzido else "COMPRAR") if falta > 0 else None,
            "agendado": dec(agendado.get(v["id_produto"]) or 0),
        })
    resumo = {"itens": len(linhas), "repor": sum(1 for l in linhas if l["repor"] > 0),
              "transferir": sum(1 for l in linhas if l["transferir"] > 0),
              "produzir": sum(1 for l in linhas if l["acao_falta"] == "PRODUZIR"),
              "comprar": sum(1 for l in linhas if l["acao_falta"] == "COMPRAR"),
              "ruptura": sum(1 for l in linhas if l["ruptura"])}
    return {"data": data, "linhas": linhas, "resumo": resumo}


def _rodada_repetida(cur, id_unidade: int, chave: str) -> dict | None:
    cur.execute("SELECT id, tipo, data, itens FROM gondola_rodadas WHERE id_unidade = %s AND chave = %s",
                (id_unidade, chave))
    r = cur.fetchone()
    return dict(r) if r else None


def lancar_reposicao(cur, id_unidade: int, data: date, itens: list[dict], chave: str, id_usuario: int) -> dict:
    """As transferências da reposição, de uma vez, DEPOIS de repor (pedido do dono: um clique, ajustando o que
    se levou). Tudo ou nada; toque duplo (a mesma `chave`) devolve a mesma rodada sem lançar de novo."""
    ja = _rodada_repetida(cur, id_unidade, chave)
    if ja:
        return {"id": ja["id"], "transferencias": len(ja["itens"]), "repetida": True,
                "message": "Esta reposição já foi lançada."}
    feitos = []
    for it in itens:
        destino = _local(cur, id_unidade, it["id_local"], exposicao=True)
        origem = _local(cur, id_unidade, it["id_local_origem"])
        qtd = dec(it["quantidade"])
        if qtd <= 0:
            continue
        cur.execute("SELECT nome FROM produtos WHERE id = %s", (it["id_produto"],))
        nome = (cur.fetchone() or {}).get("nome", "?")
        try:
            estoque.transferir(cur, id_unidade=id_unidade, id_produto=it["id_produto"], quantidade=qtd,
                               id_local_origem=origem["id"], id_local_destino=destino["id"], id_usuario=id_usuario,
                               observacao=f"Reposição de gôndola {data:%d/%m}")
        except HTTPException as e:
            raise HTTPException(status_code=e.status_code, detail=f"{nome} ({origem['nome']} → {destino['nome']}): {e.detail}")
        feitos.append({"id_produto": it["id_produto"], "produto": nome, "de": origem["nome"], "para": destino["nome"],
                       "quantidade": str(qtd)})
    if not feitos:
        raise HTTPException(status_code=400, detail="Nada a transferir: informe alguma quantidade.")
    cur.execute("""INSERT INTO gondola_rodadas (id_unidade, tipo, data, itens, chave, criado_por)
                   VALUES (%s, 'REPOSICAO', %s, %s, %s, %s) RETURNING id""",
                (id_unidade, data, Json(feitos), chave, id_usuario))
    n = len(feitos)
    return {"id": cur.fetchone()["id"], "transferencias": n, "repetida": False,
            "message": f"{n} transferência{'s' if n != 1 else ''} lançada{'s' if n != 1 else ''}."}


def agendar_producao(cur, id_unidade: int, data: date, itens: list[dict], id_usuario: int) -> dict:
    """O que falta e é produzido vai para a agenda de produção do dia (soma no que já estava agendado)."""
    feitos, falhas = [], []
    for it in itens:
        if dec(it["quantidade"]) <= 0:
            continue
        cur.execute("SAVEPOINT agenda_gondola")
        try:
            producao_agenda.agendar(cur, id_unidade, it["id_produto"], data, float(it["quantidade"]), id_usuario,
                                    id_local=it.get("id_local"), observacao="Reposição de gôndola", origem="GONDOLA")
            cur.execute("RELEASE SAVEPOINT agenda_gondola")
            feitos.append(it["id_produto"])
        except HTTPException as e:
            cur.execute("ROLLBACK TO SAVEPOINT agenda_gondola")
            falhas.append(str(e.detail))
    return {"agendados": len(feitos), "falhas": falhas,
            "message": f"{len(feitos)} produção(ões) na agenda de {data:%d/%m}."}


# ----------------------------------------------------------------------------- o fim do dia

def encerramento(cur, id_unidade: int, data: date) -> dict:
    """O que sobrou em cada gôndola, com a sugestão: FICA se amanhã continua na gôndola, senão VOLTA."""
    amanha = {(v["id_local"], v["id_produto"]) for v in vigentes(cur, id_unidade, data + timedelta(days=1))}
    hoje = {(v["id_local"], v["id_produto"]) for v in vigentes(cur, id_unidade, data)}
    cur.execute("""SELECT s.id_local, l.nome AS gondola, l.id_local_abastece, a.nome AS abastece, s.id_produto,
                          p.nome AS produto, p.codigo, p.um_estoque AS um, p.perecivel, s.quantidade
                     FROM estoque_saldos s
                     JOIN locais_estoque l ON l.id = s.id_local
                     LEFT JOIN locais_estoque a ON a.id = l.id_local_abastece
                     JOIN produtos p ON p.id = s.id_produto
                    WHERE s.id_unidade = %s AND l.exposicao AND l.ativo AND s.quantidade > 0
                    ORDER BY l.prioridade_gondola, lower(l.nome), lower(p.nome)""", (id_unidade,))
    linhas = []
    for r in cur.fetchall():
        fica = (r["id_local"], r["id_produto"]) in amanha
        linhas.append({**dict(r), "no_planograma_hoje": (r["id_local"], r["id_produto"]) in hoje,
                       "no_planograma_amanha": fica, "sugestao": "FICA" if fica else "VOLTA"})
    return {"data": data, "linhas": linhas}


def lancar_encerramento(cur, id_unidade: int, data: date, itens: list[dict], chave: str, id_usuario: int) -> dict:
    """Confirma o fim do dia: VOLTA (transfere para o abastecimento ou o local escolhido), SAI (perda, motivo
    "sobra de vitrine") e FICA (nada se lança; fica registrado). Tudo ou nada; toque duplo pela `chave`."""
    ja = _rodada_repetida(cur, id_unidade, chave)
    if ja:
        return {"id": ja["id"], "repetida": True, "message": "Este encerramento já foi lançado."}
    cur.execute("SELECT id FROM perda_motivos WHERE lower(nome) = 'sobra de vitrine'")
    motivo = (cur.fetchone() or {}).get("id")
    feitos, contagem = [], {"FICA": 0, "VOLTA": 0, "SAI": 0}
    for it in itens:
        gondola = _local(cur, id_unidade, it["id_local"], exposicao=True)
        acao, qtd = it["acao"], dec(it.get("quantidade") or 0)
        cur.execute("SELECT nome FROM produtos WHERE id = %s", (it["id_produto"],))
        nome = (cur.fetchone() or {}).get("nome", "?")
        if acao != "FICA" and qtd <= 0:
            continue
        try:
            if acao == "VOLTA":
                destino_id = it.get("id_local_destino") or gondola["id_local_abastece"]
                if not destino_id:
                    raise HTTPException(status_code=400, detail="diga para onde volta (a gôndola não tem abastecimento).")
                destino = _local(cur, id_unidade, destino_id)
                estoque.transferir(cur, id_unidade=id_unidade, id_produto=it["id_produto"], quantidade=qtd,
                                   id_local_origem=gondola["id"], id_local_destino=destino["id"], id_usuario=id_usuario,
                                   observacao=f"Fim do dia na gôndola {data:%d/%m}: volta")
            elif acao == "SAI":
                estoque.lancar(cur, id_unidade=id_unidade, id_local=gondola["id"], id_produto=it["id_produto"],
                               tipo="SAIDA_PERDA", quantidade=qtd, id_motivo_perda=motivo, origem_tipo="GONDOLA",
                               observacao=f"Sobra da gôndola {gondola['nome']} em {data:%d/%m}", id_usuario=id_usuario)
        except HTTPException as e:
            raise HTTPException(status_code=e.status_code, detail=f"{nome} ({gondola['nome']}): {e.detail}")
        contagem[acao] += 1
        feitos.append({"id_local": gondola["id"], "id_produto": it["id_produto"], "produto": nome, "acao": acao,
                       "quantidade": str(qtd)})
    if not feitos:
        raise HTTPException(status_code=400, detail="Nada a confirmar.")
    cur.execute("""INSERT INTO gondola_rodadas (id_unidade, tipo, data, itens, chave, criado_por)
                   VALUES (%s, 'ENCERRAMENTO', %s, %s, %s, %s) RETURNING id""",
                (id_unidade, data, Json(feitos), chave, id_usuario))
    return {"id": cur.fetchone()["id"], "repetida": False, **{k.lower(): v for k, v in contagem.items()},
            "message": f"Fim do dia confirmado: {contagem['FICA']} fica(m), {contagem['VOLTA']} volta(m), "
                       f"{contagem['SAI']} sai(em) como perda."}


def em_ruptura(cur, id_unidade: int, data: date) -> int:
    """Quantos itens do planograma do dia estão zerados ou no ponto de reposição (o alerta do Início)."""
    cur.execute(f"""SELECT count(*) AS n FROM ({_VIGENTE}) v
                     LEFT JOIN estoque_saldos s ON s.id_local = v.id_local AND s.id_produto = v.id_produto
                    WHERE coalesce(s.quantidade, 0) <= coalesce(v.ponto_reposicao, 0)""", _p(id_unidade, data))
    return cur.fetchone()["n"]


# ----------------------------------------------------------------------------- etapa 2: a conferência

def conferencia(cur, id_unidade: int, id_local: int, data: date, mostrar_saldo: bool = False) -> dict:
    """O que conferir na gôndola: o planograma do dia e o que mais tiver saldo nela.

    ⚠️ **Cega por padrão** (como a contagem cega do inventário): ver o número do sistema transforma a conferência
    em "confere". O saldo só vai junto para quem pede `mostrar_saldo` (e a tela não pede).
    """
    gondola = _local(cur, id_unidade, id_local, exposicao=True)
    vig = {v["id_produto"]: v for v in vigentes(cur, id_unidade, data) if v["id_local"] == id_local}
    cur.execute("SELECT id_produto, quantidade FROM estoque_saldos WHERE id_local = %s AND quantidade <> 0", (id_local,))
    saldos = {r["id_produto"]: r["quantidade"] for r in cur.fetchall()}
    ids = sorted(set(vig) | set(saldos))
    if not ids:
        return {"id_local": id_local, "gondola": gondola["nome"], "data": data, "itens": []}
    cur.execute("SELECT id, nome, codigo, um_estoque FROM produtos WHERE id = ANY(%s) ORDER BY lower(nome)", (ids,))
    itens = []
    for p in cur.fetchall():
        v = vig.get(p["id"])
        itens.append({"id_produto": p["id"], "produto": p["nome"], "codigo": p["codigo"], "um": p["um_estoque"],
                      "no_planograma": bool(v), "alvo": v["quantidade_alvo"] if v else None,
                      "saldo": saldos.get(p["id"], Decimal(0)) if mostrar_saldo else None})
    itens.sort(key=lambda i: (not i["no_planograma"], i["produto"]))
    return {"id_local": id_local, "gondola": gondola["nome"], "data": data, "itens": itens}


def lancar_conferencia(cur, id_unidade: int, id_local: int, data: date, itens: list[dict], chave: str,
                       id_usuario: int) -> dict:
    """Acerta a gôndola pelo que se contou: cada diferença vira ajuste (entrada ou saída) no razão, com o nome da
    conferência. Item sem número não é mexido. Toque duplo pela `chave`."""
    ja = _rodada_repetida(cur, id_unidade, chave)
    if ja:
        return {"id": ja["id"], "repetida": True, "ajustes": 0, "message": "Esta conferência já foi lançada."}
    gondola = _local(cur, id_unidade, id_local, exposicao=True)
    feitos, ajustes = [], 0
    for it in itens:
        if it.get("contado") is None:
            continue
        contado = dec(it["contado"])
        if contado < 0:
            raise HTTPException(status_code=400, detail="Quantidade contada não pode ser negativa.")
        cur.execute("SELECT quantidade FROM estoque_saldos WHERE id_local = %s AND id_produto = %s FOR UPDATE",
                    (id_local, it["id_produto"]))
        r = cur.fetchone()
        sistema = dec(r["quantidade"]) if r else Decimal(0)
        diferenca = contado - sistema
        cur.execute("SELECT nome FROM produtos WHERE id = %s", (it["id_produto"],))
        nome = (cur.fetchone() or {}).get("nome", "?")
        if diferenca != 0:
            estoque.lancar(cur, id_unidade=id_unidade, id_local=id_local, id_produto=it["id_produto"],
                           tipo="AJUSTE_INVENTARIO_ENTRADA" if diferenca > 0 else "AJUSTE_INVENTARIO_SAIDA",
                           quantidade=abs(diferenca), origem_tipo="GONDOLA",
                           observacao=f"Conferência da gôndola {gondola['nome']} em {data:%d/%m}", id_usuario=id_usuario)
            ajustes += 1
        feitos.append({"id_produto": it["id_produto"], "produto": nome, "sistema": str(sistema),
                       "contado": str(contado), "diferenca": str(diferenca)})
    if not feitos:
        raise HTTPException(status_code=400, detail="Digite o que tem em pelo menos um produto.")
    cur.execute("""INSERT INTO gondola_rodadas (id_unidade, tipo, data, itens, chave, criado_por, id_local)
                   VALUES (%s, 'CONFERENCIA', %s, %s, %s, %s, %s) RETURNING id""",
                (id_unidade, data, Json(feitos), chave, id_usuario, id_local))
    zerados = sum(1 for f in feitos if dec(f["contado"]) == 0)
    return {"id": cur.fetchone()["id"], "repetida": False, "conferidos": len(feitos), "ajustes": ajustes,
            "zerados": zerados, "itens": feitos,
            "message": f"{len(feitos)} conferido(s), {ajustes} ajuste(s) no estoque."}


# ----------------------------------------------------------------------------- etapa 2: os indicadores

def indicadores(cur, id_unidade: int, de: date, ate: date) -> dict:
    """A ruptura no período, sem rotina agendada: o razão guarda o saldo de cada local depois de cada movimento
    (`saldo_apos`), então dá para saber quando a gôndola zerou.

    🔑 **Item-dia em ruptura**: um item do planograma daquele dia que ficou sem nada na gôndola em algum momento
    (algum movimento do dia deixou o saldo em zero ou menos; sem movimento, o saldo que vinha do dia anterior já era
    zero; ou a conferência daquele dia contou zero). Taxa = item-dias em ruptura ÷ item-dias planejados.
    ⚠️ **Começar o dia vazio e ser reposto NÃO conta**: a vitrine que devolve a sobra à câmara à noite e é montada de
    manhã daria 100% todo dia. Conta o que zerou DEPOIS de reposto, ou o dia inteiro vazio.
    Também: as vendas que saíram com a gôndola sem saldo (reposição não lançada, ou produto que estava lá sem
    estar no sistema) e a sobra de vitrine (as perdas do fim do dia).
    """
    if ate < de:
        raise HTTPException(status_code=400, detail="O fim do período é antes do início.")
    if (ate - de).days > 92:
        raise HTTPException(status_code=400, detail="Escolha um período de até 3 meses.")
    dias = [de + timedelta(days=n) for n in range((ate - de).days + 1)]
    planejado = {d: vigentes(cur, id_unidade, d) for d in dias}
    pares = {(v["id_local"], v["id_produto"]) for vs in planejado.values() for v in vs}
    if not pares:
        return {"de": de, "ate": ate, "item_dias": 0, "item_dias_ruptura": 0, "taxa": None, "por_dia": [],
                "produtos": [], "vendas_sem_saldo": 0, "sobra": {"itens": [], "quantidade": 0, "valor": 0}}
    locais_g = sorted({l for l, _ in pares})
    produtos_g = sorted({p for _, p in pares})
    # O saldo de cada par antes do período (o último movimento até a véspera).
    cur.execute("""SELECT DISTINCT ON (id_local, id_produto) id_local, id_produto, saldo_apos
                     FROM estoque_movimentos
                    WHERE id_local = ANY(%s) AND id_produto = ANY(%s) AND data_movimento < %s
                    ORDER BY id_local, id_produto, data_movimento DESC, id DESC""", (locais_g, produtos_g, de))
    antes = {(r["id_local"], r["id_produto"]): dec(r["saldo_apos"]) for r in cur.fetchall()}
    cur.execute("""SELECT id_local, id_produto, data_movimento::date AS dia, min(saldo_apos) AS minimo,
                          (array_agg(saldo_apos ORDER BY data_movimento DESC, id DESC))[1] AS fim,
                          count(*) FILTER (WHERE origem_tipo = 'VENDA' AND saldo_apos < 0) AS vendas_negativas
                     FROM estoque_movimentos
                    WHERE id_local = ANY(%s) AND id_produto = ANY(%s) AND data_movimento::date BETWEEN %s AND %s
                    GROUP BY id_local, id_produto, data_movimento::date""", (locais_g, produtos_g, de, ate))
    movs = {(r["id_local"], r["id_produto"], r["dia"]): dict(r) for r in cur.fetchall()}
    cur.execute("""SELECT data, id_local, itens FROM gondola_rodadas
                    WHERE id_unidade = %s AND tipo = 'CONFERENCIA' AND data BETWEEN %s AND %s""", (id_unidade, de, ate))
    contou_zero = set()
    for r in cur.fetchall():
        for it in r["itens"]:
            if dec(it.get("contado") or 0) == 0:
                contou_zero.add((r["id_local"], it["id_produto"], r["data"]))

    cur.execute("SELECT id, nome FROM produtos WHERE id = ANY(%s)", (produtos_g,))
    nomes = {r["id"]: r["nome"] for r in cur.fetchall()}
    saldo_corrente = dict(antes)
    por_dia, por_produto, total, rupturas, vendas_neg = [], {}, 0, 0, 0
    for d in dias:
        n_dia, r_dia = 0, 0
        vig_dia = {(v["id_local"], v["id_produto"]): v for v in planejado[d]}
        for par in sorted(pares):
            m = movs.get((par[0], par[1], d))
            inicio = saldo_corrente.get(par, Decimal(0))
            if m:
                vendas_neg += m["vendas_negativas"] or 0
                saldo_corrente[par] = dec(m["fim"])
            if par not in vig_dia:
                continue
            n_dia += 1
            vazio = (dec(m["minimo"]) <= 0) if m else (inicio <= 0)
            if vazio or (par[0], par[1], d) in contou_zero:
                r_dia += 1
                g = vig_dia[par]["gondola"]
                chave = (par[1], g)
                por_produto[chave] = por_produto.get(chave, 0) + 1
        total += n_dia
        rupturas += r_dia
        por_dia.append({"dia": d, "item_dias": n_dia, "ruptura": r_dia,
                        "taxa": round(r_dia / n_dia * 100, 1) if n_dia else None})
    produtos = sorted([{"id_produto": p, "produto": nomes.get(p, "?"), "gondola": g, "dias": n}
                       for (p, g), n in por_produto.items()], key=lambda x: (-x["dias"], x["produto"]))[:20]

    cur.execute("""SELECT p.nome AS produto, sum(abs(m.quantidade)) AS quantidade, sum(abs(m.custo_total)) AS valor,
                          p.um_estoque AS um
                     FROM estoque_movimentos m
                     JOIN produtos p ON p.id = m.id_produto
                     JOIN perda_motivos pm ON pm.id = m.id_motivo_perda
                    WHERE m.id_unidade = %s AND m.tipo = 'SAIDA_PERDA' AND lower(pm.nome) = 'sobra de vitrine'
                      AND m.data_movimento::date BETWEEN %s AND %s
                    GROUP BY p.nome, p.um_estoque ORDER BY sum(m.custo_total) DESC""", (id_unidade, de, ate))
    sobra = [dict(r) for r in cur.fetchall()]
    return {"de": de, "ate": ate, "item_dias": total, "item_dias_ruptura": rupturas,
            "taxa": round(rupturas / total * 100, 1) if total else None, "por_dia": por_dia, "produtos": produtos,
            "vendas_sem_saldo": vendas_neg,
            "sobra": {"itens": sobra, "quantidade": sum((dec(s["quantidade"]) for s in sobra), Decimal(0)),
                      "valor": sum((dec(s["valor"]) for s in sobra), Decimal(0))}}
