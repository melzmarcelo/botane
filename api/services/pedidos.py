"""Pedidos pelo catálogo do site — do carrinho à entrega.

🔑 **Pedido do dono (28/09/2026):** *"o cliente poder realizar pedidos diretamente na tela de
catálogo … um carrinho … uma tela com pedidos, um painel e aviso na tela inicial. O pagamento
não será pelo sistema."* Decisões em `docs/pedidos-estudo.md`, seção 0.

Quatro regras seguram o módulo:

* **O pedido NÃO vira venda.** A casa lança no PDV e a venda chega pela busca de sempre; aqui
  se registra "lançado no PDV" (+ cupom). Uma segunda venda seria estoque, receita e CMV em
  dobro, calados.
* **Preço é do SERVIDOR.** O site manda o item do catálogo e a quantidade; o valor sai da
  mesma cascata do cardápio (preço da loja → da casa). Nome e preço ficam congelados no item.
* **A casa sempre confirma**, e pode trocar produtos antes — o que o cliente pediu fica no
  histórico.
* **Enviar duas vezes não cria dois** (regra 8): a chave do carrinho tem índice único.
"""

from datetime import date, datetime, time, timedelta
from decimal import Decimal
from io import BytesIO
from zoneinfo import ZoneInfo

from fastapi import HTTPException

from config import FUSO_DA_CASA
from services.custos import dec
from services import entrega
from services import item_do_pedido

ORIGEM_PRODUTOS = "PRODUTOS"
MODOS = {"RETIRADA": "Retirar na loja", "ENTREGA": "Entrega",
         # 🔑 O pedido da MESA, pelo Cardápio Vivo (115): sem telefone, endereço nem pagamento.
         "MESA": "Na mesa"}
PAGAMENTOS = {"RETIRADA": "Na retirada", "ENTREGA": "Na entrega", "WHATSAPP": "Combinar pelo WhatsApp",
              # 🔑 188 (05/12/2026, dono): "fazer algo como o vale" — o site gera o Pix com o valor, o cliente paga e
              # anexa o comprovante, e a casa confirma com base nele. A chave é a da LOJA (Vale-presente ▸ venda pelo
              # site); ⚠️ o sistema não vê o Pix: quem confere é a casa.
              "PIX": "Pix pelo app"}
SITUACOES = ("NOVO", "CONFIRMADO", "ENTREGUE", "RECUSADO", "CANCELADO")
from services.pedidos_casa import CONDICOES  # noqa: E402  (215: o pedido da casa)
_CENTAVO = Decimal("0.01")

_PADRAO = {"aceita": False, "retirada": True, "entrega": False, "taxa_entrega": 0.0,
           "pedido_minimo": 0.0, "antecedencia_min": 30, "antecedencia_max_dias": 7,
           "pagamentos": ["RETIRADA"], "texto_pagamento": None, "pix_modos": [],
           # 198: a taxa pela tabela do produto de entrega, e a entrega grátis acima de um valor.
           "id_produto_entrega": None, "entrega_gratis_acima": None}

# O preço vigente: o da LOJA primeiro, o da casa depois — a MESMA cascata do cardápio
# público (`routers/publico._montar_cardapio`). Uma segunda regra cobraria diferente do site.
_PRECO = """(SELECT pr.preco_venda FROM produto_precos pr
              WHERE pr.id_produto = p.id AND pr.vigente_ate IS NULL
                AND (pr.id_unidade = %(u)s OR pr.id_unidade IS NULL)
              ORDER BY pr.id_unidade NULLS LAST LIMIT 1)"""
_NOME = "coalesce(nullif(btrim(p.nome_catalogo), ''), p.nome)"


def _fuso():
    return ZoneInfo(FUSO_DA_CASA)


def _agora(cur) -> datetime:
    cur.execute("SELECT now() AS agora")
    return cur.fetchone()["agora"].astimezone(_fuso())


def _num(v) -> float:
    return float(v) if v is not None else 0.0


# ---------------------------------------------------------------- configuração

def config(cur, id_catalogo: int) -> dict:
    cur.execute("SELECT * FROM catalogo_pedidos_config WHERE id_catalogo = %s", (id_catalogo,))
    linha = cur.fetchone()
    if not linha:
        return dict(_PADRAO)
    c = dict(linha)
    c.pop("id_catalogo", None)
    c.pop("atualizado_em", None)
    c["taxa_entrega"] = _num(c["taxa_entrega"])
    c["pedido_minimo"] = _num(c["pedido_minimo"])
    c["pagamentos"] = list(c["pagamentos"] or [])
    c["pix_modos"] = list(c.get("pix_modos") or [])
    c["entrega_gratis_acima"] = (_num(c["entrega_gratis_acima"])
                                 if c.get("entrega_gratis_acima") is not None else None)
    return c


def chave_pix_da_loja(cur, id_unidade: int) -> dict | None:
    """🔑 189: a chave Pix do CADASTRO DA LOJA (a mesma do vale-presente). Incompleta, o Pix pelo app não aparece."""
    from services import pix
    c = pix.da_loja(cur, id_unidade)
    return c if pix.completa(c) else None


def _txid(id_pedido: int) -> str:
    """O identificador que vai no Pix e aparece no extrato: a casa acha o pedido por ele."""
    return f"PEDIDO{id_pedido}"


def _pix_do_pedido(cur, p: dict) -> dict | None:
    """O Pix para pagar o pedido: só com a forma PIX, enquanto a casa não confirmou nem marcou pago."""
    if p.get("forma_pagamento") != "PIX" or p["situacao"] != "NOVO" or p.get("pago_em"):
        return None
    c = chave_pix_da_loja(cur, p["id_unidade"])
    if not c:
        return None
    from services import pix
    return {"copia_e_cola": pix.copia_e_cola(c["chave_pix"], c["recebedor"] or "", c["cidade"] or "",
                                             dec(p["total"]), _txid(p["id"])),
            "chave": c["chave_pix"], "tipo": pix.TIPOS.get(c["tipo_chave"], ""), "recebedor": c["recebedor"],
            "referencia": _txid(p["id"])}


def salvar_config(cur, id_catalogo: int, dados: dict) -> dict:
    """⚠️ Só catálogo de origem PRODUTOS aceita pedido (decisão do dono): o PDF não tem item
    para pôr no carrinho."""
    cur.execute("SELECT origem FROM catalogos WHERE id = %s", (id_catalogo,))
    cat = cur.fetchone()
    if not cat:
        raise HTTPException(status_code=404, detail="Catálogo não encontrado")
    if cat["origem"] != ORIGEM_PRODUTOS and dados.get("aceita"):
        raise HTTPException(status_code=400,
                            detail="Só o catálogo montado por produtos aceita pedidos — o PDF não tem itens.")
    # 🔑 188: o Pix vale nos modos marcados (retirada e/ou entrega), e só entre os que o catálogo atende.
    dados = dict(dados)
    if "PIX" in dados.get("pagamentos", []):
        dados["pix_modos"] = [m for m in ("RETIRADA", "ENTREGA")
                              if m in (dados.get("pix_modos") or []) and dados.get(m.lower())]
        if dados.get("aceita") and not dados["pix_modos"]:
            raise HTTPException(status_code=422, detail="Marque se o Pix pelo app vale na retirada, na entrega ou nos dois.")
        so_pix = set(dados["pagamentos"]) == {"PIX"}
        sem = [MODOS[m] for m in ("RETIRADA", "ENTREGA") if dados.get(m.lower()) and m not in dados["pix_modos"]]
        if dados.get("aceita") and so_pix and sem:
            raise HTTPException(status_code=422,
                                detail=f"Com só o Pix pelo app, “{', '.join(sem)}” ficaria sem forma de pagamento.")
    else:
        dados["pix_modos"] = []
    # 🔑 198: o produto da taxa tem de ser um marcado como "Taxa de entrega".
    if dados.get("id_produto_entrega"):
        cur.execute("SELECT taxa_entrega FROM produtos WHERE id = %s", (dados["id_produto_entrega"],))
        p = cur.fetchone()
        if not p or not p["taxa_entrega"]:
            raise HTTPException(status_code=422,
                                detail="O produto escolhido não está marcado como “Taxa de entrega”.")
    cur.execute(
        """INSERT INTO catalogo_pedidos_config
               (id_catalogo, aceita, retirada, entrega, taxa_entrega, pedido_minimo,
                antecedencia_min, antecedencia_max_dias, pagamentos, texto_pagamento, pix_modos,
                id_produto_entrega, entrega_gratis_acima)
           VALUES (%(c)s, %(aceita)s, %(retirada)s, %(entrega)s, %(taxa_entrega)s,
                   %(pedido_minimo)s, %(antecedencia_min)s, %(antecedencia_max_dias)s,
                   %(pagamentos)s, %(texto_pagamento)s, %(pix_modos)s,
                   %(id_produto_entrega)s, %(entrega_gratis_acima)s)
           ON CONFLICT (id_catalogo) DO UPDATE SET
               aceita = EXCLUDED.aceita, retirada = EXCLUDED.retirada,
               entrega = EXCLUDED.entrega, taxa_entrega = EXCLUDED.taxa_entrega,
               pedido_minimo = EXCLUDED.pedido_minimo,
               antecedencia_min = EXCLUDED.antecedencia_min,
               antecedencia_max_dias = EXCLUDED.antecedencia_max_dias,
               pagamentos = EXCLUDED.pagamentos, texto_pagamento = EXCLUDED.texto_pagamento,
               pix_modos = EXCLUDED.pix_modos, id_produto_entrega = EXCLUDED.id_produto_entrega,
               entrega_gratis_acima = EXCLUDED.entrega_gratis_acima, atualizado_em = now()""",
        dados | {"c": id_catalogo,
                 "texto_pagamento": (dados.get("texto_pagamento") or "").strip() or None,
                 "id_produto_entrega": dados.get("id_produto_entrega"),
                 "entrega_gratis_acima": dados.get("entrega_gratis_acima")},
    )
    return config(cur, id_catalogo)


# ---------------------------------------------------------------- o horário

def _dias_abertos(cur, id_unidade: int, de: date, ate: date) -> list[dict]:
    """Os dias em que a casa atende, com abre e fecha — para o site montar o seletor."""
    from services import reservas_agenda as agenda
    dias = []
    d = de
    while d <= ate:
        if not agenda.bloqueio_do_dia(cur, id_unidade, d):
            j = agenda.janela_do_dia(cur, id_unidade, d)
            if j:
                dias.append({"dia": d.isoformat(), "abre": j["abre"].strftime("%H:%M"),
                             "fecha": j["fecha"].strftime("%H:%M")})
        d += timedelta(days=1)
    return dias


def _conferir_quando(cur, id_unidade: int, cfg: dict, pedido_para: datetime | None) -> datetime:
    """Quando o pedido é para — e se a casa atende nessa hora.

    🔑 Nulo é "o quanto antes": agora + a antecedência mínima, e só se a casa estiver aberta
    até lá. ⚠️ Hora sem fuso vem do SITE e é a hora da CASA — nunca a do servidor.
    """
    from services import reservas_agenda as agenda
    agora = _agora(cur)
    cedo = agora + timedelta(minutes=int(cfg["antecedencia_min"]))
    if pedido_para is None:
        quando = cedo
    else:
        quando = (pedido_para.replace(tzinfo=_fuso()) if pedido_para.tzinfo is None
                  else pedido_para.astimezone(_fuso()))
        if quando < cedo - timedelta(minutes=1):
            raise HTTPException(
                status_code=400,
                detail=(f"Esse horário é cedo demais: a casa precisa de "
                        f"{int(cfg['antecedencia_min'])} minutos. Escolha a partir de "
                        f"{cedo:%d/%m às %H:%M}."))
    if quando.date() > agora.date() + timedelta(days=int(cfg["antecedencia_max_dias"])):
        raise HTTPException(
            status_code=400,
            detail=f"Pedidos só até {int(cfg['antecedencia_max_dias'])} dia(s) à frente.")
    motivo = agenda.bloqueio_do_dia(cur, id_unidade, quando.date())
    if motivo:
        raise HTTPException(status_code=400, detail=f"A casa não atende nesse dia: {motivo}.")
    janela = agenda.janela_do_dia(cur, id_unidade, quando.date())
    hora = quando.time().replace(tzinfo=None)
    if not janela or not (janela["abre"] <= hora <= janela["fecha"]):
        if pedido_para is None:
            raise HTTPException(status_code=400,
                                detail="A casa está fechada agora — escolha o dia e a hora do pedido.")
        detalhe = (f"Nesse dia a casa atende das {janela['abre']:%H:%M} às {janela['fecha']:%H:%M}."
                   if janela else "A casa não atende nesse dia.")
        raise HTTPException(status_code=400, detail=detalhe)
    return quando


def config_publica(cur, id_unidade: int, id_catalogo: int) -> dict | None:
    """O que o site precisa para montar o carrinho — ou None se o catálogo não aceita."""
    cfg = config(cur, id_catalogo)
    if not cfg["aceita"]:
        return None
    agora = _agora(cur)
    modos = [m for m in ("RETIRADA", "ENTREGA") if cfg[m.lower()]]
    # 🔑 188: o Pix pelo app só com a chave da loja, e dizendo em que modos vale (o site esconde nos outros).
    tem_pix = bool(chave_pix_da_loja(cur, id_unidade))
    pagamentos = [{"valor": p, "rotulo": PAGAMENTOS[p]} | ({"modos": cfg["pix_modos"]} if p == "PIX" else {})
                  for p in cfg["pagamentos"] if p != "PIX" or (tem_pix and cfg["pix_modos"])]
    if not pagamentos:
        return None  # só Pix e a loja sem chave: o carrinho não teria como pagar
    return {
        "modos": [{"valor": m, "rotulo": MODOS[m]} for m in modos],
        "taxa_entrega": cfg["taxa_entrega"] if cfg["entrega"] else 0.0,
        # 🔑 198: com a tabela do produto de entrega, o app pede o endereço em campos e mostra a taxa da cidade/bairro.
        "entrega": entrega.regras_publicas(cur, cfg, id_unidade) if cfg["entrega"] else None,
        "pedido_minimo": cfg["pedido_minimo"],
        "antecedencia_min": cfg["antecedencia_min"],
        "antecedencia_max_dias": cfg["antecedencia_max_dias"],
        "pagamentos": pagamentos,
        "texto_pagamento": cfg["texto_pagamento"],
        "dias": _dias_abertos(cur, id_unidade, agora.date(),
                              agora.date() + timedelta(days=int(cfg["antecedencia_max_dias"]))),
        "agora": agora.isoformat(),
    }


# ---------------------------------------------------------------- os itens

def _itens_do_catalogo(cur, id_unidade: int, id_catalogo: int, ids: list[int] | None = None) -> dict:
    """Os itens do catálogo, com o produto e o preço vigente — por id do item."""
    cur.execute(
        f"""SELECT i.id AS id_item, i.tipo, p.id AS id_produto, coalesce({_NOME}, i.nome) AS nome,
                   -- 142: o item de ESCOLHA vale como ativo e não tem preço próprio — o preço
                   -- é o da opção escolhida (`item_do_pedido.resolver`).
                   coalesce(p.ativo, true) AS ativo, {_PRECO} AS preco,
                   (i.esgotado AND (i.esgotado_ate IS NULL OR i.esgotado_ate > now())) AS esgotado
              FROM catalogo_itens i
              JOIN catalogo_categorias g ON g.id = i.id_categoria
              LEFT JOIN produtos p ON p.id = i.id_produto
             WHERE g.id_catalogo = %(c)s
               AND (%(ids)s::int[] IS NULL OR i.id = ANY(%(ids)s::int[]))""",
        {"c": id_catalogo, "u": id_unidade, "ids": ids},
    )
    return {r["id_item"]: dict(r) for r in cur.fetchall()}


def _com_opcoes(cur, id_unidade: int, catalogo: dict) -> None:
    """Pendura em cada item os adicionais do produto e, no item de escolha, as opções (142).

    ⚠️ Só as opções ATIVAS: a que saiu de linha não pode ser pedida, mesmo que o site
    aberto há uma hora ainda a mostre.
    """
    from services import cardapio_vivo as cv  # import tardio: o feed importa este módulo
    from services import catalogo_conteudo
    escolhas = catalogo_conteudo.opcoes_de_escolha(
        cur, id_unidade, [k for k, c in catalogo.items() if c["tipo"] == "ESCOLHA"])
    produtos = {c["id_produto"] for c in catalogo.values() if c["id_produto"]} | {
        o["id_produto"] for v in escolhas.values() for o in v}
    adicionais = cv._adicionais(cur, id_unidade, sorted(produtos))
    for k, c in catalogo.items():
        c["adicionais"] = adicionais.get(c["id_produto"], []) if c["id_produto"] else []
        c["escolhas"] = None
        # 🔑 150: a opção sai de graça (a embalagem da cesta) — o preço já vem zero da fonte.
        c["nao_cobrar"] = any(o["nao_cobrar"] for o in escolhas.get(k, []))
        if c["tipo"] == "ESCOLHA":
            # `id` = a opção (o que o cardápio público mostra); `id_produto` fica só aqui dentro.
            c["escolhas"] = [{"id": o["id"], "id_produto": o["id_produto"], "nome": o["nome"],
                              "preco": o["preco"], "adicionais": adicionais.get(o["id_produto"], [])}
                             for o in escolhas.get(k, []) if o["ativo"]]


def catalogo_para_troca(cur, id_unidade: int, id_pedido: int) -> list[dict]:
    """O que a casa pode pôr no lugar: os itens vivos e com preço do mesmo catálogo."""
    p = _pedido(cur, id_unidade, id_pedido)
    if not p["id_catalogo"]:
        return []
    itens = _itens_do_catalogo(cur, id_unidade, p["id_catalogo"])
    vistos, saida = set(), []
    for i in sorted(itens.values(), key=lambda x: x["nome"]):
        if i["ativo"] and i["preco"] is not None and i["id_produto"] not in vistos:
            vistos.add(i["id_produto"])
            saida.append({"id_item": i["id_item"], "id_produto": i["id_produto"],
                          "nome": i["nome"], "preco": _num(i["preco"])})
    return saida


def _totais(itens: list[dict], taxa: Decimal) -> dict:
    sub = sum((dec(i["total"]) for i in itens), Decimal(0)).quantize(_CENTAVO)
    return {"subtotal": sub, "total": (sub + taxa).quantize(_CENTAVO)}


# ---------------------------------------------------------------- o envio (site)

def _proximo_numero(cur, id_unidade: int) -> int:
    # ⚠️ Trava por LOJA na transação: dois envios ao mesmo tempo não disputam o mesmo número.
    cur.execute("SELECT pg_advisory_xact_lock(hashtext('pedido_numero'), %s)", (id_unidade,))
    cur.execute("SELECT coalesce(max(numero), 0) + 1 AS n FROM pedidos WHERE id_unidade = %s",
                (id_unidade,))
    return cur.fetchone()["n"]


def montar_linhas(cur, id_unidade: int, id_catalogo: int, itens: list[dict]) -> list[dict]:
    """As linhas do pedido a partir do carrinho — preço, escolha e adicionais do SERVIDOR.

    ⚠️ Uma função só para o envio de verdade e para o TESTE da pré-visualização (30/10/2026):
    o teste que confere por outra conta deixaria de pegar justamente o que o envio recusa.
    """
    ids = [int(i["id_item"]) for i in itens]
    catalogo = _itens_do_catalogo(cur, id_unidade, id_catalogo, ids)
    _com_opcoes(cur, id_unidade, catalogo)
    linhas = []
    for n, i in enumerate(itens):
        c = catalogo.get(int(i["id_item"]))
        if not c or not c["ativo"]:
            raise HTTPException(status_code=409,
                                detail="Um item do carrinho saiu do cardápio. Atualize a página.")
        # 🔑 30/10/2026: o esgotado vale no site também (decisão do dono).
        if c["esgotado"]:
            raise HTTPException(status_code=409, detail=f"{c['nome']} esgotou.")
        # 🔑 142: a escolha e os adicionais, pela MESMA regra da mesa (`item_do_pedido`).
        linha = item_do_pedido.resolver(c, i.get("escolha"), [int(x) for x in i.get("adicionais") or []])
        qtd = dec(i["quantidade"])
        linhas.append({**linha, "quantidade": qtd,
                       "total": (qtd * linha["preco_unitario"]).quantize(_CENTAVO),
                       "observacao": (i.get("observacao") or "").strip() or None, "ordem": n})
    return linhas


def testar(cur, id_unidade: int, id_catalogo: int, dados: dict) -> dict:
    """O pedido de TESTE da pré-visualização: confere tudo e NÃO grava.

    🔑 Pedido do dono (30/10/2026): *"uma aba pré-visualização ... com as funcionalidades de
    teste"*. Mesmas linhas do envio (`montar_linhas`) e a mesma taxa e mínimo; sem cliente,
    sem número, sem chave — nada entra no painel.
    """
    cfg = config(cur, id_catalogo)
    linhas = montar_linhas(cur, id_unidade, id_catalogo, dados["itens"])
    modo = dados.get("modo") or "RETIRADA"
    taxa = Decimal(0)
    if modo == "ENTREGA":
        # 198: a taxa da cidade/bairro escolhidos; sem cidade na prévia, a primeira da tabela.
        id_cidade = dados.get("id_cidade")
        if not id_cidade and entrega.por_endereco(cur, cfg, id_unidade):
            id_cidade = entrega.tabela(cur, cfg["id_produto_entrega"], id_unidade)[0]["id_cidade"]
        subtotal = sum((dec(l["total"]) for l in linhas), Decimal(0))
        taxa = entrega.calcular(cur, cfg, id_unidade, subtotal, id_cidade, dados.get("id_bairro"))["taxa"]
    tot = _totais(linhas, taxa)
    return {
        "teste": True, "aceita": cfg["aceita"],
        "itens": [{"nome": l["nome"], "quantidade": _num(l["quantidade"]),
                   "preco_unitario": _num(l["preco_unitario"]), "total": _num(l["total"]),
                   "adicionais": l["adicionais"]} for l in linhas],
        "subtotal": _num(tot["subtotal"]), "taxa_entrega": _num(taxa), "total": _num(tot["total"]),
        "abaixo_do_minimo": tot["subtotal"] < dec(cfg["pedido_minimo"]),
        "pedido_minimo": cfg["pedido_minimo"],
        "message": "Teste: o servidor conferiu o pedido — nada foi gravado.",
    }


def enviar(cur, id_unidade: int, id_catalogo: int, cliente: dict, dados: dict) -> dict:
    """Grava o pedido que o site mandou. Devolve o resumo público."""
    cur.execute("SELECT id FROM pedidos WHERE id_unidade = %s AND chave = %s",
                (id_unidade, dados["chave"]))
    ja = cur.fetchone()
    if ja:
        return publico(cur, ja["id"]) | {"repetido": True}

    cfg = config(cur, id_catalogo)
    if not cfg["aceita"]:
        raise HTTPException(status_code=409, detail="Este cardápio não recebe pedidos pelo site.")
    modo = dados["modo"]
    if not cfg[modo.lower()]:
        raise HTTPException(status_code=400, detail=f"{MODOS[modo]} não está disponível.")
    # 🔑 198: com a tabela de entrega, o endereço vem em campos (guardado ou novo) — é dele que sai a taxa.
    tabela = modo == "ENTREGA" and entrega.por_endereco(cur, cfg, id_unidade)
    endereco_ok = None
    if tabela:
        if dados.get("id_endereco"):
            endereco_ok = entrega.endereco_do_cliente(cur, cliente["id"], dados["id_endereco"])
        elif dados.get("endereco_novo"):
            endereco_ok = entrega.montar_endereco(cur, dados["endereco_novo"])
        else:
            raise HTTPException(status_code=400, detail="Escolha ou informe o endereço de entrega.")
        dados["endereco"] = entrega.texto_do_endereco(endereco_ok)
    if modo == "ENTREGA" and not dados.get("endereco"):
        raise HTTPException(status_code=400, detail="Informe o endereço de entrega.")
    if dados["forma_pagamento"] not in cfg["pagamentos"]:
        raise HTTPException(status_code=400, detail="Forma de pagamento não disponível.")
    pix = dados["forma_pagamento"] == "PIX"
    if pix and (modo not in cfg["pix_modos"] or not chave_pix_da_loja(cur, id_unidade)):
        raise HTTPException(status_code=400, detail=f"O Pix pelo app não está disponível para {MODOS[modo].lower()}.")
    quando = _conferir_quando(cur, id_unidade, cfg, dados.get("para_quando"))

    linhas = montar_linhas(cur, id_unidade, id_catalogo, dados["itens"])
    subtotal = sum((dec(l["total"]) for l in linhas), Decimal(0))
    taxa = Decimal(0)
    if modo == "ENTREGA":
        # 198: pela tabela (cidade/bairro) ou a taxa fixa de antes; e a entrega grátis acima do valor do catálogo.
        taxa = entrega.calcular(cur, cfg, id_unidade, subtotal,
                                endereco_ok["id_cidade"] if endereco_ok else None,
                                endereco_ok["id_bairro"] if endereco_ok else None)["taxa"]
    tot = _totais(linhas, taxa)
    if tot["subtotal"] < dec(cfg["pedido_minimo"]):
        raise HTTPException(
            status_code=400,
            detail=f"O pedido mínimo é R$ {cfg['pedido_minimo']:.2f}".replace(".", ",") + ".")

    # 198: o endereço novo marcado para guardar entra na lista do cliente; o guardado marca o uso.
    id_endereco = None
    if endereco_ok:
        if endereco_ok.get("id"):
            id_endereco = endereco_ok["id"]
        elif (dados.get("endereco_novo") or {}).get("salvar", True):
            id_endereco = entrega.guardar_endereco(cur, cliente["id"], endereco_ok)
        if id_endereco:
            cur.execute("UPDATE cliente_enderecos SET usado_em = now() WHERE id = %s", (id_endereco,))

    numero = _proximo_numero(cur, id_unidade)
    import secrets
    cur.execute(
        """INSERT INTO pedidos (id_unidade, numero, id_catalogo, id_cliente, nome, telefone,
                                modo, endereco, para_quando, forma_pagamento, observacao,
                                subtotal, taxa_entrega, total, chave, token,
                                id_cidade_entrega, id_bairro_entrega, id_endereco)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
           RETURNING id""",
        (id_unidade, numero, id_catalogo, cliente["id"], cliente["nome"], cliente["telefone"],
         modo, dados.get("endereco") if modo == "ENTREGA" else None, quando,
         dados["forma_pagamento"], dados.get("observacao"), tot["subtotal"], taxa,
         tot["total"], dados["chave"],
         # 188: o pedido com Pix é acompanhado pelo token (o Pix e o comprovante), como o vale.
         secrets.token_urlsafe(24) if pix else None,
         endereco_ok["id_cidade"] if endereco_ok else None,
         endereco_ok["id_bairro"] if endereco_ok else None, id_endereco),
    )
    id_pedido = cur.fetchone()["id"]
    _gravar_itens(cur, id_pedido, linhas)
    _historico(cur, id_pedido, "CRIADO", None, "NOVO", None, None)
    # 164: o aviso à equipe (Confirmar / Recusar pelo WhatsApp) nasce na MESMA transação.
    from services import assistente_equipe
    assistente_equipe.pedido_novo(cur, id_unidade, id_pedido)
    # 184: e o WhatsApp da LOJA, se ela marcou "pedido novo" em Notificações da loja (mesa não: é a equipe na casa).
    if modo != "MESA":
        from services import notificacoes_loja
        total = f"{tot['total']:.2f}".replace(".", ",")
        notificacoes_loja.avisar(
            cur, id_unidade, "pedido_novo",
            [numero, notificacoes_loja.loja(cur, id_unidade), cliente["nome"], total], str(id_pedido),
            # 🔑 (14/12/2026, dono) o e-mail leva o pedido por extenso: itens, quantidade e valor.
            detalhe=lambda: detalhe_para_aviso(cur, id_pedido))
    return publico(cur, id_pedido) | {"repetido": False}


def por_token(cur, id_unidade: int, token: str, travar: bool = False) -> dict:
    """🔑 188: o pedido com Pix pelo token do site. Token desconhecido: 404 (o mesmo para todos)."""
    if not token or len(token) > 64:
        raise HTTPException(status_code=404, detail="Pedido não encontrado.")
    cur.execute("SELECT * FROM pedidos WHERE id_unidade = %s AND token = %s" + (" FOR UPDATE" if travar else ""),
                (id_unidade, token))
    p = cur.fetchone()
    if not p:
        raise HTTPException(status_code=404, detail="Pedido não encontrado.")
    return dict(p)


def copia_e_cola(cur, p: dict) -> str:
    pix = _pix_do_pedido(cur, p)
    if not pix:
        raise HTTPException(status_code=409, detail="Este pedido não está esperando o Pix.")
    return pix["copia_e_cola"]


def guardar_comprovante(cur, p: dict, url: str) -> str | None:
    """Aponta o pedido para o comprovante novo (pode trocar enquanto a casa não confirmou). Devolve o anterior."""
    if p.get("forma_pagamento") != "PIX" or p["situacao"] != "NOVO":
        raise HTTPException(status_code=409, detail="Este pedido não está mais esperando o comprovante.")
    cur.execute("UPDATE pedidos SET comprovante_url = %s, comprovante_em = now(), atualizado_em = now() WHERE id = %s",
                (url, p["id"]))
    _historico(cur, p["id"], "COMPROVANTE", None, None, {"trocou": bool(p.get("comprovante_url"))}, None)
    return p.get("comprovante_url")


def _gravar_itens(cur, id_pedido: int, linhas: list[dict]) -> None:
    import json
    cur.execute("DELETE FROM pedido_itens WHERE id_pedido = %s", (id_pedido,))
    for l in linhas:
        cur.execute(
            """INSERT INTO pedido_itens (id_pedido, id_produto, nome, quantidade, preco_unitario,
                                         total, observacao, ordem, adicionais)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            (id_pedido, l["id_produto"], l["nome"], l["quantidade"], l["preco_unitario"],
             l["total"], l.get("observacao"), l.get("ordem", 0),
             # Os adicionais congelados (115; no site desde a 142).
             json.dumps(l["adicionais"], default=str) if l.get("adicionais") else None),
        )


def _historico(cur, id_pedido: int, acao: str, de: str | None, para: str | None,
               detalhe: dict | None, id_usuario: int | None) -> None:
    import json
    cur.execute(
        """INSERT INTO pedido_historico (id_pedido, acao, de, para, detalhe, id_usuario)
           VALUES (%s, %s, %s, %s, %s, %s)""",
        (id_pedido, acao, de, para, json.dumps(detalhe, default=str) if detalhe else None,
         id_usuario),
    )


def _itens(cur, id_pedido: int) -> list[dict]:
    cur.execute(
        """SELECT id, id_produto, nome, quantidade, preco_unitario, total, observacao, adicionais
             FROM pedido_itens WHERE id_pedido = %s ORDER BY ordem, id""", (id_pedido,))
    return [{**dict(r), "quantidade": _num(r["quantidade"]),
             "preco_unitario": _num(r["preco_unitario"]), "total": _num(r["total"])}
            for r in cur.fetchall()]


def endereco_mascarado(endereco: str | None) -> str | None:
    """A rua sem o número e o resto: "Rua das Flores, 123 - ap 4" → "Rua das Flores, •••".

    🔴 **Varredura de 07/12/2026.** Os pedidos do cliente saem por `POST /publico/{loja}/pedidos/meus`, que pede só o
    TELEFONE (decisão do dono de 24/09/2026), e a lista trazia o endereço de entrega inteiro: quem soubesse o celular de
    alguém descobria onde ele mora. O site e o Cardápio Vivo não mostram esse campo — a casa vê o endereço completo
    pelas telas de dentro, com login.
    """
    texto = (endereco or "").strip()
    if not texto:
        return None
    import re
    numero = re.search(r"\d", texto)
    rua = texto[:numero.start()] if numero else " ".join(texto.split()[:3])
    # Tira o "nº"/"n." solto e a pontuação do fim — nunca a última letra de um nome ("Rua Jordan").
    rua = re.sub(r"[\s,.\-]*(\bn[º°o]?\.?)?[\s,.\-]*$", "", rua, flags=re.IGNORECASE)
    return f"{rua}, •••" if rua else "•••"


def publico(cur, id_pedido: int) -> dict:
    """O pedido como o CLIENTE o vê — sem id interno, sem quem confirmou, e com o endereço MASCARADO."""
    cur.execute("""SELECT p.*, coalesce(m.nome, p.mesa_nome) AS mesa FROM pedidos p
                     LEFT JOIN mesas m ON m.id = p.id_mesa WHERE p.id = %s""", (id_pedido,))
    p = dict(cur.fetchone())
    return {
        "numero": p["numero"], "situacao": p["situacao"], "motivo": p["motivo"],
        "alterado": p["alterado"], "modo": p["modo"], "modo_rotulo": MODOS[p["modo"]],
        "endereco": endereco_mascarado(p["endereco"]), "mesa": p["mesa"],
        "para_quando": p["para_quando"].astimezone(_fuso()).isoformat(),
        # ⚠️ O pedido da mesa não tem forma de pagamento: paga-se no caixa, pelo fluxo de sempre.
        "forma_pagamento": PAGAMENTOS.get(p["forma_pagamento"]) if p["forma_pagamento"] else None,
        "subtotal": _num(p["subtotal"]), "taxa_entrega": _num(p["taxa_entrega"]),
        "total": _num(p["total"]), "observacao": p["observacao"],
        "criado_em": p["criado_em"].astimezone(_fuso()).isoformat(),
        # 🔑 188: o Pix pelo app — o token (para o comprovante), o Pix enquanto espera e se o comprovante já foi.
        "token": p.get("token"), "pix": _pix_do_pedido(cur, p),
        "comprovante_enviado": bool(p.get("comprovante_url")), "pago": bool(p.get("pago_em")),
        "itens": [{"nome": i["nome"], "quantidade": i["quantidade"],
                   "preco_unitario": i["preco_unitario"], "total": i["total"],
                   # 188: os itens só da casa (a palha da cesta) não aparecem para o cliente.
                   "observacao": i["observacao"],
                   "adicionais": [a for a in i["adicionais"] if not a.get("interno")] or None
                   if i["adicionais"] else i["adicionais"]}
                  for i in _itens(cur, id_pedido)],
    }


def meus(cur, id_unidade: int, id_cliente: int) -> list[dict]:
    """Os pedidos do cliente: os em aberto e os dos últimos 30 dias."""
    cur.execute(
        """SELECT id FROM pedidos
            WHERE id_unidade = %s AND id_cliente = %s
              AND (situacao IN ('NOVO', 'CONFIRMADO') OR criado_em >= now() - interval '30 days')
            ORDER BY criado_em DESC LIMIT 20""",
        (id_unidade, id_cliente),
    )
    return [publico(cur, r["id"]) for r in cur.fetchall()]


def cancelar_pelo_cliente(cur, id_unidade: int, id_cliente: int, numero: int) -> dict:
    """⚠️ Só enquanto NOVO: depois de a casa confirmar, o cliente fala com a casa."""
    cur.execute(
        """SELECT id, situacao FROM pedidos
            WHERE id_unidade = %s AND id_cliente = %s AND numero = %s FOR UPDATE""",
        (id_unidade, id_cliente, numero),
    )
    p = cur.fetchone()
    if not p:
        raise HTTPException(status_code=404, detail="Pedido não encontrado.")
    if p["situacao"] != "NOVO":
        raise HTTPException(status_code=409,
                            detail="A casa já confirmou este pedido — para cancelar, fale com a casa.")
    cur.execute("""UPDATE pedidos SET situacao = 'CANCELADO', motivo = 'Cancelado pelo cliente no site',
                          atualizado_em = now() WHERE id = %s""", (p["id"],))
    _historico(cur, p["id"], "CANCELADO", "NOVO", "CANCELADO", {"por": "cliente"}, None)
    return publico(cur, p["id"])


# ---------------------------------------------------------------- a casa

def _pedido(cur, id_unidade: int, id_pedido: int, travar: bool = False) -> dict:
    cur.execute("SELECT * FROM pedidos WHERE id = %s AND id_unidade = %s"
                + (" FOR UPDATE" if travar else ""), (id_pedido, id_unidade))
    p = cur.fetchone()
    if not p:
        raise HTTPException(status_code=404, detail="Pedido não encontrado nesta loja")
    return dict(p)


def _ligar_venda(cur, p: dict) -> dict:
    """🔑 Com o cupom informado, o pedido acha a VENDA que a busca do PDV trouxe — só para
    conferir. Nada muda em estoque, receita ou CMV."""
    if p.get("cupom_pdv") and not p.get("id_venda"):
        cur.execute(
            """SELECT id FROM vendas WHERE id_unidade = %s AND documento = %s
                ORDER BY id DESC LIMIT 1""", (p["id_unidade"], p["cupom_pdv"]))
        v = cur.fetchone()
        if v:
            cur.execute("UPDATE pedidos SET id_venda = %s WHERE id = %s", (v["id"], p["id"]))
            p["id_venda"] = v["id"]
    return p


_LISTA = """
    SELECT p.id, p.id_unidade,
           (SELECT coalesce(un.apelido, un.nome) FROM unidades un WHERE un.id = p.id_unidade) AS loja,
           p.numero, p.nome, p.telefone, p.modo, p.endereco, p.para_quando,
           p.forma_pagamento, p.total, p.situacao, p.motivo, p.alterado, p.lancado_pdv_em,
           p.cupom_pdv, p.id_venda, p.pago_em, p.pago_como, p.entregue_em, p.criado_em,
           p.origem, coalesce(m.nome, p.mesa_nome) AS mesa, s.nome AS salao,
           p.canal, p.condicao_pagamento, p.sinal_valor, p.id_orcamento,
           -- 🔑 217: o dinheiro do pedido pelos títulos do contas a receber.
           p.liberado_em, p.saiu_em, p.entregador,
           (SELECT coalesce(sum(t.valor), 0) FROM contas_receber t
             WHERE t.id_pedido = p.id AND t.situacao = 'ABERTO') AS a_receber,
           (SELECT coalesce(sum(t.valor), 0) FROM contas_receber t
             WHERE t.id_pedido = p.id AND t.situacao = 'RECEBIDO') AS recebido,
           EXISTS (SELECT 1 FROM contas_receber t WHERE t.id_pedido = p.id AND t.situacao = 'ABERTO'
                      AND t.pagar_antes) AS falta_pagar_antes,
           -- 🔑 218: a OS do pedido (uma por pedido).
           (SELECT os.situacao FROM ordens_servico os WHERE os.id_pedido = p.id) AS os_situacao,
           c.nome AS catalogo,
           (SELECT count(*) FROM pedido_itens i WHERE i.id_pedido = p.id) AS itens
      FROM pedidos p
      LEFT JOIN catalogos c ON c.id = p.id_catalogo
      LEFT JOIN mesas m ON m.id = p.id_mesa
      LEFT JOIN saloes s ON s.id = m.id_salao
"""

_AGUARDANDO = """p.situacao = 'CONFIRMADO' AND p.liberado_em IS NULL AND EXISTS (
        SELECT 1 FROM contas_receber t WHERE t.id_pedido = p.id AND t.situacao = 'ABERTO' AND t.pagar_antes)"""

_FILTROS = {
    "abertos": "p.situacao IN ('NOVO', 'CONFIRMADO')",
    "novos": "p.situacao = 'NOVO'",
    "sem_pdv": "p.situacao IN ('CONFIRMADO', 'ENTREGUE') AND p.lancado_pdv_em IS NULL",
    "confirmados": "p.situacao = 'CONFIRMADO'",
    # 🔑 217: a fase "aguardando pagamento" — confirmado, com o sinal (ou o tudo-no-pedido) em aberto, sem liberação.
    "aguardando_pagamento": _AGUARDANDO,
    # 🔑 218: as fases da OS.
    "em_producao": """p.situacao = 'CONFIRMADO' AND EXISTS (
        SELECT 1 FROM ordens_servico os WHERE os.id_pedido = p.id AND os.situacao = 'ABERTA')""",
    "aguardando_entrega": """p.situacao = 'CONFIRMADO' AND p.saiu_em IS NULL AND EXISTS (
        SELECT 1 FROM ordens_servico os WHERE os.id_pedido = p.id AND os.situacao = 'PRONTA')""",
    # 🔑 219: saiu da loja e ainda não foi marcado entregue.
    "saiu": "p.situacao = 'CONFIRMADO' AND p.saiu_em IS NOT NULL",
    "a_receber": """p.situacao NOT IN ('RECUSADO', 'CANCELADO') AND EXISTS (
        SELECT 1 FROM contas_receber t WHERE t.id_pedido = p.id AND t.situacao = 'ABERTO')""",
    "entregues": "p.situacao = 'ENTREGUE'",
    "recusados": "p.situacao IN ('RECUSADO', 'CANCELADO')",
    "todos": "true",
}


FASES = {"NOVO": "Novo", "AGUARDANDO_PAGAMENTO": "Aguardando pagamento", "CONFIRMADO": "Confirmado",
         "EM_PRODUCAO": "Em produção", "AGUARDANDO_ENTREGA": "Aguardando entrega",
         "SAIU_PARA_ENTREGA": "Saiu para entrega",
         "ENTREGUE": "Entregue", "RECUSADO": "Recusado", "CANCELADO": "Cancelado"}


def _fase(r: dict) -> str:
    """🔑 217: a fase que a tela mostra. ⚠️ Não é coluna: a situação gravada continua NOVO/CONFIRMADO/ENTREGUE (o
    site, a mesa e os avisos dependem dela) — "aguardando pagamento" é o confirmado com o sinal em aberto."""
    if r["situacao"] == "CONFIRMADO" and r.get("falta_pagar_antes") and not r.get("liberado_em"):
        return "AGUARDANDO_PAGAMENTO"
    # 🔑 219: saiu da loja (pedido de entrega) — vale sobre a fase da OS.
    if r["situacao"] == "CONFIRMADO" and r.get("saiu_em"):
        return "SAIU_PARA_ENTREGA"
    # 🔑 218: com a OS, "em produção" (aberta) e "aguardando entrega" (pronta: tudo marcado).
    if r["situacao"] == "CONFIRMADO" and r.get("os_situacao") == "ABERTA":
        return "EM_PRODUCAO"
    if r["situacao"] == "CONFIRMADO" and r.get("os_situacao") == "PRONTA":
        return "AGUARDANDO_ENTREGA"
    return r["situacao"]


def _linha(r: dict) -> dict:
    fase = _fase(r)
    return {**r, "total": _num(r["total"]), "fase": fase, "fase_rotulo": FASES[fase],
            "a_receber": _num(r.get("a_receber") or 0), "recebido": _num(r.get("recebido") or 0),
            "modo_rotulo": (f"Mesa {r['mesa']}" if r.get("modo") == "MESA" and r.get("mesa")
                            else MODOS[r["modo"]]),
            # 🔑 215: o pedido da casa tem a CONDIÇÃO combinada no lugar da forma do site.
            "pagamento_rotulo": (CONDICOES[r["condicao_pagamento"]] if r.get("condicao_pagamento")
                                 else PAGAMENTOS[r["forma_pagamento"]] if r.get("forma_pagamento")
                                 else "No caixa"),
            "sinal_valor": _num(r["sinal_valor"]) if r.get("sinal_valor") is not None else None}


def listar(cur, lojas: int | list[int], situacao: str, dia: date | None, busca: str | None,
           limite: int, offset: int, resposta) -> list[dict]:
    """🔑 (09/12/2026) `lojas`: a do seletor, outra, ou a rede (`seguranca.lojas_da_consulta`)."""
    from paginacao import pagina
    if situacao not in _FILTROS:
        raise HTTPException(status_code=400, detail="Situação inválida")
    termo = f"%{busca.strip()}%" if busca and busca.strip() else None
    numero = int(busca) if busca and busca.strip().isdigit() else None
    ordem = ("p.para_quando, p.numero" if situacao in ("abertos", "novos", "confirmados", "sem_pdv",
                                                       "aguardando_pagamento", "a_receber", "em_producao",
                                                       "aguardando_entrega", "saiu")
             else "p.criado_em DESC")
    linhas = pagina(
        cur,
        _LISTA + f"""
         WHERE p.id_unidade = ANY(%s) AND {_FILTROS[situacao]}
           AND (%s::date IS NULL OR (p.para_quando AT TIME ZONE %s)::date = %s::date)
           AND (%s::text IS NULL OR p.nome ILIKE %s OR p.telefone ILIKE %s OR p.numero = %s)
         ORDER BY {ordem}""",
        (lojas if isinstance(lojas, list) else [lojas], dia, FUSO_DA_CASA, dia, termo, termo, termo, numero),
        limite=limite, offset=offset, resposta=resposta)
    return [_linha(l) for l in linhas]


def obter(cur, id_unidade: int, id_pedido: int) -> dict:
    p = _ligar_venda(cur, _pedido(cur, id_unidade, id_pedido))
    cur.execute(
        """SELECT h.acao, h.de, h.para, h.detalhe, h.criado_em, u.nome AS quem
             FROM pedido_historico h LEFT JOIN usuarios u ON u.id = h.id_usuario
            WHERE h.id_pedido = %s ORDER BY h.criado_em, h.id""", (id_pedido,))
    historico = [dict(r) for r in cur.fetchall()]
    cur.execute("SELECT nome FROM catalogos WHERE id = %s", (p["id_catalogo"],))
    cat = cur.fetchone()
    from services import contas_receber
    titulos = contas_receber.do_pedido(cur, id_pedido)
    vivos = [t for t in titulos if t["situacao"] != "CANCELADO"]
    cur.execute("SELECT nome FROM usuarios WHERE id = %s", (p.get("liberado_por"),))
    lib = cur.fetchone()
    cur.execute("SELECT nome FROM usuarios WHERE id = %s", (p.get("saiu_por"),))
    saiu = cur.fetchone()
    from services import ordens_servico
    os_ = ordens_servico.do_pedido(cur, id_pedido)
    p = p | {"os_situacao": os_["situacao"] if os_ else None,
             "a_receber": sum(t["valor"] for t in vivos if t["situacao"] == "ABERTO"),
             "recebido": sum(t["valor"] for t in vivos if t["situacao"] == "RECEBIDO"),
             "falta_pagar_antes": any(t["situacao"] == "ABERTO" and t["pagar_antes"] for t in vivos)}
    return _linha(p | {"catalogo": cat["nome"] if cat else None}) | {
        "titulos": titulos, "liberado_por_nome": lib["nome"] if lib else None, "os": os_,
        "saiu_por_nome": saiu["nome"] if saiu else None,
        # 🔑 219: os produtos deste pedido que passam da capacidade do dia (a soma dos pedidos do mesmo dia).
        "capacidade": (ordens_servico.excessos_do_pedido(cur, id_unidade, id_pedido)
                       if p["situacao"] in ("NOVO", "CONFIRMADO") else []),
        # Falta receber para ENTREGAR (o faturado não trava; liberado também não).
        "trava_entrega": (0.0 if p.get("liberado_em") else
                          sum(t["valor"] for t in vivos if t["situacao"] == "ABERTO" and t["trava_entrega"])),
        "subtotal": _num(p["subtotal"]), "taxa_entrega": _num(p["taxa_entrega"]),
        "desconto": _num(p.get("desconto") or 0),
        # 🔑 221: a montagem do espaço e o desconto por quantidade.
        "taxa_montagem": _num(p.get("taxa_montagem") or 0),
        "desconto_quantidade": _num(p.get("desconto_quantidade") or 0),
        "itens": _itens(cur, id_pedido), "historico": historico,
        **_credito_do_pedido(cur, id_unidade, id_pedido, p.get("telefone")),
    }


def _credito_do_pedido(cur, id_unidade: int, id_pedido: int, telefone: str | None) -> dict:
    """🔑 220: o crédito do cliente — o saldo de agora (pelo telefone), o que este pedido usou e o que gerou."""
    from services import creditos_cliente
    cur.execute("""SELECT coalesce(sum(valor) FILTER (WHERE tipo = 'USADO'), 0) AS usado,
                          coalesce(sum(valor) FILTER (WHERE tipo = 'GERADO'), 0) AS gerado
                     FROM creditos_cliente WHERE id_pedido = %s""", (id_pedido,))
    r = cur.fetchone()
    return {"credito_cliente": float(creditos_cliente.saldo(cur, id_unidade, telefone)),
            "credito_usado": float(r["usado"]), "credito_gerado": float(r["gerado"])}


def confirmar(cur, id_unidade: int, id_pedido: int, id_usuario: int, dados: dict) -> dict:
    """A casa confirma — do jeito que veio, ou com os produtos trocados.

    ⚠️ Item que já estava no pedido mantém o preço congelado no envio; item NOVO entra pelo
    preço vigente do catálogo. O que o cliente pediu fica no histórico.
    """
    p = _pedido(cur, id_unidade, id_pedido, travar=True)
    if p["situacao"] != "NOVO":
        raise HTTPException(status_code=409, detail="Só pedido NOVO se confirma.")
    antes = _itens(cur, id_pedido)
    alterado = False
    if dados.get("itens"):
        do_pedido = {i["id_produto"]: i for i in antes}
        ids_cat = [int(i["id_item_catalogo"]) for i in dados["itens"] if i.get("id_item_catalogo")]
        catalogo = (_itens_do_catalogo(cur, id_unidade, p["id_catalogo"], ids_cat)
                    if ids_cat and p["id_catalogo"] else {})
        linhas = []
        for n, i in enumerate(dados["itens"]):
            qtd = dec(i["quantidade"])
            if i.get("id_item_catalogo"):
                c = catalogo.get(int(i["id_item_catalogo"]))
                if not c or c["preco"] is None or not c["ativo"]:
                    raise HTTPException(status_code=400,
                                        detail="Um produto escolhido não está no cardápio ou está sem preço.")
                ja = do_pedido.get(c["id_produto"])
                nome, preco, idp = ((ja["nome"], dec(ja["preco_unitario"]), ja["id_produto"]) if ja
                                    else (c["nome"], dec(c["preco"]), c["id_produto"]))
                adicionais = ja.get("adicionais") if ja else None
            else:
                ja = do_pedido.get(int(i["id_produto"]))
                if not ja:
                    raise HTTPException(status_code=400,
                                        detail="Para pôr um produto novo, escolha-o do cardápio.")
                nome, preco, idp = ja["nome"], dec(ja["preco_unitario"]), ja["id_produto"]
                adicionais = ja.get("adicionais")
            # ⚠️ Os adicionais da mesa (115) acompanham o item que FICA: a troca regrava os
            # itens, e sem isto o "sem cebola, ponto mal" sumiria do pedido confirmado.
            linhas.append({"id_produto": idp, "nome": nome, "quantidade": qtd,
                           "preco_unitario": preco, "total": (qtd * preco).quantize(_CENTAVO),
                           "observacao": (i.get("observacao") or "").strip() or None,
                           "adicionais": adicionais, "ordem": n})
        def assinatura(ls):
            return sorted((l["id_produto"], float(l["quantidade"])) for l in ls)
        alterado = assinatura(linhas) != assinatura(antes)
        if alterado:
            _gravar_itens(cur, id_pedido, linhas)
            tot = _totais(linhas, dec(p["taxa_entrega"]))
            cur.execute("UPDATE pedidos SET subtotal = %s, total = %s, alterado = true WHERE id = %s",
                        (tot["subtotal"], tot["total"], id_pedido))
    cur.execute(
        """UPDATE pedidos SET situacao = 'CONFIRMADO', confirmado_em = now(), confirmado_por = %s,
                  atualizado_em = now() WHERE id = %s""", (id_usuario, id_pedido))
    # 🔑 217: os títulos do contas a receber nascem na confirmação (com o total já trocado, se mudou).
    from services import contas_receber
    novo = _pedido(cur, id_unidade, id_pedido)
    ids = contas_receber.gerar_do_pedido(cur, novo, id_usuario)
    # 🔑 188: o Pix pelo app com comprovante — a casa confirma "com base nisto", e o pedido fica PAGO (Pix).
    if p.get("forma_pagamento") == "PIX" and p.get("comprovante_url") and not p.get("pago_em"):
        if ids:
            contas_receber.receber(cur, id_unidade, id_usuario, ids, "PIX",
                                   comprovante_url=p["comprovante_url"])
        else:
            cur.execute("UPDATE pedidos SET pago_em = now(), pago_como = 'PIX' WHERE id = %s", (id_pedido,))
        _historico(cur, id_pedido, "PAGO", None, None, {"como": "PIX", "pelo_comprovante": True}, id_usuario)
    _historico(cur, id_pedido, "CONFIRMADO", "NOVO", "CONFIRMADO",
               {"trocado": True, "pedido_pelo_cliente": antes,
                "observacao": dados.get("observacao")} if alterado
               else ({"observacao": dados.get("observacao")} if dados.get("observacao") else None),
               id_usuario)
    # 🔑 220: o crédito do cliente (de pedido cancelado) abate o que ainda falta — depois do Pix já recebido.
    from services import creditos_cliente
    creditos_cliente.aplicar(cur, id_unidade, id_pedido, id_usuario)
    # 🔑 218: sem nada a pagar antes (na entrega, faturado, Pix já recebido), a OS nasce aqui.
    from services import ordens_servico
    ordens_servico.gerar_se_pode(cur, id_pedido, id_usuario)
    from services import whatsapp
    whatsapp.pedido_confirmado(cur, id_unidade, id_pedido)
    return obter(cur, id_unidade, id_pedido)


def _mudar(cur, id_unidade: int, id_pedido: int, id_usuario: int, de: tuple, para: str,
           motivo: str | None = None) -> dict:
    p = _pedido(cur, id_unidade, id_pedido, travar=True)
    if p["situacao"] not in de:
        raise HTTPException(status_code=409,
                            detail=f"Pedido {p['situacao'].lower()} não pode ir para {para.lower()}.")
    extra = ", entregue_em = now()" if para == "ENTREGUE" else ""
    cur.execute(f"""UPDATE pedidos SET situacao = %s, motivo = coalesce(%s, motivo),
                           atualizado_em = now(){extra} WHERE id = %s""",
                (para, motivo, id_pedido))
    _historico(cur, id_pedido, para, p["situacao"], para, {"motivo": motivo} if motivo else None,
               id_usuario)
    return obter(cur, id_unidade, id_pedido)


def recusar(cur, id_unidade, id_pedido, id_usuario, motivo) -> dict:
    return _mudar(cur, id_unidade, id_pedido, id_usuario, ("NOVO",), "RECUSADO", motivo)


def cancelar(cur, id_unidade, id_pedido, id_usuario, motivo) -> dict:
    """🔑 217: os títulos em aberto saem junto; o que já foi RECEBIDO fica, e a resposta traz quanto em
    `recebido_fica`. 🔑 220 (decisão do dono, 14/12/2026): o recebido vira CRÉDITO do cliente no próximo pedido
    (`credito`; `sem_telefone` quando não há como achar o próximo pedido)."""
    from services import contas_receber, creditos_cliente
    p = _mudar(cur, id_unidade, id_pedido, id_usuario, ("NOVO", "CONFIRMADO"), "CANCELADO", motivo)
    r = contas_receber.cancelar_do_pedido(cur, id_pedido, id_usuario, f"Pedido cancelado: {motivo}")
    c = creditos_cliente.gerar_do_cancelado(cur, id_unidade, id_pedido, id_usuario, motivo)
    from services import ordens_servico
    ordens_servico.cancelar_do_pedido(cur, id_pedido)
    return obter(cur, id_unidade, id_pedido) | {"recebido_fica": r["recebido"], "credito": c["credito"],
                                                 "credito_sem_telefone": c["sem_telefone"]}


def entregar(cur, id_unidade, id_pedido, id_usuario, forma: str | None = None,
             data: date | None = None) -> dict:
    """🔑 217 (pedido do dono: "o entregue condicionado ao restante"): com saldo em aberto (fora o faturado), só
    entrega RECEBENDO — `forma` dá a baixa nos títulos que travam e entrega no mesmo gesto. Liberado pelo gerente
    (decisão 7), entrega e o título segue em aberto no contas a receber."""
    from services import contas_receber
    p = _pedido(cur, id_unidade, id_pedido, travar=True)
    if p["situacao"] == "CONFIRMADO" and not p.get("liberado_em"):
        cur.execute("""SELECT id, valor FROM contas_receber WHERE id_pedido = %s AND situacao = 'ABERTO'
                          AND trava_entrega ORDER BY id""", (id_pedido,))
        abertos = cur.fetchall()
        if abertos:
            if not forma:
                falta = sum(r["valor"] for r in abertos)
                raise HTTPException(status_code=409,
                                    detail=f"Falta receber R$ {contas_receber._brl(falta)} para entregar: "
                                           "informe a forma do pagamento (ou peça ao gerente para liberar).")
            contas_receber.receber(cur, id_unidade, id_usuario, [r["id"] for r in abertos], forma, data)
    return _mudar(cur, id_unidade, id_pedido, id_usuario, ("CONFIRMADO",), "ENTREGUE")


def saiu(cur, id_unidade: int, id_pedido: int, id_usuario: int, entregador: str | None) -> dict:
    """🔑 219 (etapa 4: "quem leva, hora de saída e 'saiu para entrega'"): o pedido de ENTREGA saiu da loja. Não muda a
    situação (segue CONFIRMADO até o Entregue, que continua cobrando o restante); avisa o cliente se o aviso estiver
    ligado. Marcar de novo só troca o entregador (a hora de saída fica a primeira)."""
    p = _pedido(cur, id_unidade, id_pedido, travar=True)
    if p["situacao"] != "CONFIRMADO":
        raise HTTPException(status_code=409, detail="Só pedido confirmado sai para entrega.")
    if p["modo"] != "ENTREGA":
        raise HTTPException(status_code=409, detail="Este pedido é para retirar na loja: não sai para entrega.")
    cur.execute("""SELECT 1 FROM contas_receber WHERE id_pedido = %s AND situacao = 'ABERTO' AND pagar_antes
                   LIMIT 1""", (id_pedido,))
    if cur.fetchone() and not p.get("liberado_em"):
        raise HTTPException(status_code=409, detail="O pedido está aguardando pagamento: receba antes de sair.")
    nome = (entregador or "").strip()[:80] or None
    primeira = p.get("saiu_em") is None
    cur.execute("""UPDATE pedidos SET saiu_em = coalesce(saiu_em, now()), saiu_por = coalesce(saiu_por, %s),
                          entregador = %s, atualizado_em = now() WHERE id = %s""", (id_usuario, nome, id_pedido))
    _historico(cur, id_pedido, "SAIU", None, None, {"entregador": nome} if nome else None, id_usuario)
    if primeira:
        from services import whatsapp
        whatsapp.pedido_saiu(cur, id_unidade, id_pedido)
    return obter(cur, id_unidade, id_pedido)


def voltou(cur, id_unidade: int, id_pedido: int, id_usuario: int) -> dict:
    """Desfaz o "saiu" (marcado por engano, ou a entrega voltou)."""
    p = _pedido(cur, id_unidade, id_pedido, travar=True)
    if p["situacao"] != "CONFIRMADO" or not p.get("saiu_em"):
        raise HTTPException(status_code=409, detail="O pedido não está marcado como saído.")
    cur.execute("""UPDATE pedidos SET saiu_em = NULL, saiu_por = NULL, entregador = NULL, atualizado_em = now()
                    WHERE id = %s""", (id_pedido,))
    _historico(cur, id_pedido, "VOLTOU", None, None, None, id_usuario)
    return obter(cur, id_unidade, id_pedido)


def liberar(cur, id_unidade: int, id_pedido: int, id_usuario: int, motivo: str) -> dict:
    """🔑 Decisão 7 do dono: só o GERENTE libera sem pagamento — com a justificativa no histórico. O título não some:
    segue em aberto no contas a receber, e o pedido pode ir à produção e ser entregue."""
    p = _pedido(cur, id_unidade, id_pedido, travar=True)
    if p["situacao"] != "CONFIRMADO":
        raise HTTPException(status_code=409, detail="Só pedido confirmado se libera.")
    if p.get("liberado_em"):
        raise HTTPException(status_code=409, detail="Este pedido já foi liberado.")
    cur.execute("SELECT 1 FROM contas_receber WHERE id_pedido = %s AND situacao = 'ABERTO'", (id_pedido,))
    if not cur.fetchone():
        raise HTTPException(status_code=409, detail="Não há nada a receber neste pedido: não precisa liberar.")
    cur.execute("""UPDATE pedidos SET liberado_em = now(), liberado_por = %s, liberado_motivo = %s,
                          atualizado_em = now() WHERE id = %s""", (id_usuario, motivo.strip()[:300], id_pedido))
    _historico(cur, id_pedido, "LIBERADO", None, None, {"motivo": motivo.strip()}, id_usuario)
    from services import ordens_servico
    ordens_servico.gerar_se_pode(cur, id_pedido, id_usuario)
    return obter(cur, id_unidade, id_pedido)


def receber(cur, id_unidade: int, id_pedido: int, id_usuario: int, forma: str, id_titulo: int | None = None,
            data: date | None = None, observacao: str | None = None) -> dict:
    """Registrar um pagamento no pedido: dá baixa no título escolhido, ou no próximo (o sinal antes do restante)."""
    from services import contas_receber
    p = _pedido(cur, id_unidade, id_pedido, travar=True)
    if p["situacao"] in ("RECUSADO", "CANCELADO"):
        raise HTTPException(status_code=409, detail="Pedido recusado ou cancelado não recebe pagamento.")
    cur.execute("""SELECT id FROM contas_receber WHERE id_pedido = %s AND situacao = 'ABERTO'
                      AND (%s::int IS NULL OR id = %s)
                    ORDER BY pagar_antes DESC, vencimento, id LIMIT 1""", (id_pedido, id_titulo, id_titulo))
    t = cur.fetchone()
    if not t:
        raise HTTPException(status_code=409, detail="Não há nada em aberto para receber neste pedido.")
    contas_receber.receber(cur, id_unidade, id_usuario, [t["id"]], forma, data, observacao)
    return obter(cur, id_unidade, id_pedido)


def lancado_no_pdv(cur, id_unidade: int, id_pedido: int, id_usuario: int, cupom: str | None) -> dict:
    """🔑 A casa lançou no PDV. Marca — não situação —, e o cupom pode ser informado depois."""
    p = _pedido(cur, id_unidade, id_pedido, travar=True)
    if p["situacao"] not in ("CONFIRMADO", "ENTREGUE"):
        raise HTTPException(status_code=409, detail="Confirme o pedido antes de lançá-lo no PDV.")
    cupom = (cupom or "").strip() or None
    cur.execute(
        """UPDATE pedidos SET lancado_pdv_em = coalesce(lancado_pdv_em, now()),
                  lancado_por = coalesce(lancado_por, %s), cupom_pdv = coalesce(%s, cupom_pdv),
                  id_venda = CASE WHEN %s::text IS NOT NULL AND %s::text IS DISTINCT FROM cupom_pdv
                                  THEN NULL ELSE id_venda END,
                  atualizado_em = now() WHERE id = %s""",
        (id_usuario, cupom, cupom, cupom, id_pedido))
    _historico(cur, id_pedido, "LANCADO_PDV", None, None, {"cupom": cupom}, id_usuario)
    return obter(cur, id_unidade, id_pedido)


def pago(cur, id_unidade: int, id_pedido: int, id_usuario: int, como: str) -> dict:
    p = _pedido(cur, id_unidade, id_pedido, travar=True)
    if p["situacao"] in ("RECUSADO", "CANCELADO"):
        raise HTTPException(status_code=409, detail="Pedido recusado ou cancelado não recebe pagamento.")
    # 🔑 217: com títulos, "pago" é receber TUDO o que está em aberto (e o `pago_em` vem dos títulos).
    cur.execute("SELECT id FROM contas_receber WHERE id_pedido = %s AND situacao = 'ABERTO' ORDER BY id",
                (id_pedido,))
    abertos = [r["id"] for r in cur.fetchall()]
    if abertos:
        from services import contas_receber
        contas_receber.receber(cur, id_unidade, id_usuario, abertos, como)
        return obter(cur, id_unidade, id_pedido)
    cur.execute("UPDATE pedidos SET pago_em = now(), pago_como = %s, atualizado_em = now() WHERE id = %s",
                (como, id_pedido))
    _historico(cur, id_pedido, "PAGO", None, None, {"como": como}, id_usuario)
    return obter(cur, id_unidade, id_pedido)


def painel(cur, id_unidade: int) -> dict:
    """As três colunas: confirmar, lançar no PDV, e o que é para hoje e depois."""
    def colunas(onde: str, ordem: str = "p.para_quando, p.numero") -> list[dict]:
        cur.execute(_LISTA + f" WHERE p.id_unidade = %s AND {onde} ORDER BY {ordem} LIMIT 60",
                    (id_unidade,))
        return [_linha(dict(r)) for r in cur.fetchall()]
    novos = colunas("p.situacao = 'NOVO' AND p.modo <> 'MESA'")
    sem_pdv = colunas("p.situacao IN ('CONFIRMADO', 'ENTREGUE') AND p.lancado_pdv_em IS NULL")
    agenda = colunas("p.situacao = 'CONFIRMADO' AND p.modo <> 'MESA'")
    # 🔑 **A coluna Mesas** (decisão 14 do Cardápio Vivo): os pedidos da mesa em aberto —
    # os novos primeiro (confirmar), depois os confirmados que ainda não foram entregues.
    mesas = colunas("p.modo = 'MESA' AND p.situacao IN ('NOVO', 'CONFIRMADO')",
                    "(p.situacao = 'NOVO') DESC, p.criado_em")
    for l in sem_pdv:
        _ligar_venda(cur, {"id": l["id"], "id_unidade": id_unidade, "cupom_pdv": l["cupom_pdv"],
                           "id_venda": l["id_venda"]})
    from services import cardapio_pedido
    return {"novos": novos, "sem_pdv": sem_pdv, "confirmados": agenda, "mesas": mesas,
            "chamados": cardapio_pedido.chamados_abertos(cur, id_unidade),
            "agora": _agora(cur).isoformat()}


def inicio(cur, id_unidade: int) -> dict | None:
    """O bloco do Início: nulo quando a loja nunca recebeu pedido."""
    cur.execute(
        """SELECT count(*) FILTER (WHERE situacao = 'NOVO') AS novos,
                  count(*) FILTER (WHERE situacao IN ('NOVO', 'CONFIRMADO')) AS abertos,
                  count(*) FILTER (WHERE situacao IN ('CONFIRMADO', 'ENTREGUE')
                                     AND lancado_pdv_em IS NULL) AS sem_pdv,
                  count(*) FILTER (WHERE situacao = 'CONFIRMADO'
                                     AND (para_quando AT TIME ZONE %s)::date
                                         = (now() AT TIME ZONE %s)::date) AS hoje,
                  count(*) AS todos
             FROM pedidos WHERE id_unidade = %s""", (FUSO_DA_CASA, FUSO_DA_CASA, id_unidade))
    r = dict(cur.fetchone())
    if not r["todos"]:
        return None
    cur.execute(_LISTA + """ WHERE p.id_unidade = %s AND p.situacao IN ('NOVO', 'CONFIRMADO')
                             ORDER BY (p.situacao = 'NOVO') DESC, p.para_quando LIMIT 10""",
                (id_unidade,))
    return r | {"linhas": [_linha(dict(x)) for x in cur.fetchall()]}


def alertas(cur, id_unidade: int) -> dict:
    cur.execute(
        """SELECT count(*) FILTER (WHERE situacao = 'NOVO'
                                     AND criado_em < now() - interval '15 minutes') AS parados,
                  count(*) FILTER (WHERE situacao IN ('CONFIRMADO', 'ENTREGUE')
                                     AND lancado_pdv_em IS NULL) AS sem_pdv
             FROM pedidos WHERE id_unidade = %s""", (id_unidade,))
    return dict(cur.fetchone())


# ---------------------------------------------------------------- o papel

def pdf(cur, id_unidade: int, id_pedido: int) -> bytes:
    """O pedido numa folha — para a cozinha, se precisar (a comanda de verdade é a do PDV)."""
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas

    p = obter(cur, id_unidade, id_pedido)
    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.setTitle(f"Pedido {p['numero']}")
    x, y = 18 * mm, A4[1] - 22 * mm

    def linha(texto, fonte="Helvetica", tam=11, pula=6):
        nonlocal y
        c.setFont(fonte, tam)
        c.drawString(x, y, texto)
        y -= pula * mm

    quando = p["para_quando"].astimezone(_fuso())
    linha(f"PEDIDO {p['numero']}", "Helvetica-Bold", 20, 10)
    linha(f"{p['modo_rotulo']} · {quando:%d/%m/%Y às %H:%M}", "Helvetica-Bold", 13, 8)
    linha(f"Cliente: {p['nome']}" + (f" · {p['telefone']}" if p["telefone"] else ""))
    if p["endereco"]:
        linha(f"Endereço: {p['endereco']}")
    linha(f"Pagamento: {p['pagamento_rotulo']}" + (f" · pago ({p['pago_como']})" if p["pago_em"] else ""))
    if p["cupom_pdv"]:
        linha(f"Cupom no PDV: {p['cupom_pdv']}")
    y -= 3 * mm
    for i in p["itens"]:
        q = f"{i['quantidade']:g}".replace(".", ",")
        linha(f"{q} x {i['nome']}", "Helvetica-Bold", 12, 6)
        # 🔑 142: os adicionais na folha da cozinha — é o que se monta (os itens da cesta).
        escolhidos = [a for a in (i.get("adicionais") or []) if not a.get("interno")]
        da_casa = [a for a in (i.get("adicionais") or []) if a.get("interno")]
        if escolhidos:
            linha("     " + " · ".join((f"{a['quantidade']}x " if (a.get("quantidade") or 1) > 1 else "")
                                      + a["nome"] for a in escolhidos), "Helvetica", 10, 6)
        # 🔑 188: o que vai junto e o cliente não escolheu (a palha, o papel, o laço) — para montar e lançar no PDV.
        if da_casa:
            linha("     vai junto: " + " · ".join(a["nome"] for a in da_casa), "Helvetica-Oblique", 10, 6)
        if i["observacao"]:
            linha(f"     obs.: {i['observacao']}", "Helvetica-Oblique", 10, 6)
    y -= 3 * mm
    if p["observacao"]:
        linha(f"Observação: {p['observacao']}", "Helvetica-Oblique", 11, 8)
    total = f"{p['total']:.2f}".replace(".", ",")
    linha(f"Total: R$ {total}", "Helvetica-Bold", 13, 8)
    c.save()
    return buf.getvalue()


# ---------------------------------------------------------------- o pedido por extenso, para os avisos
def _brl(v) -> str:
    s = f"{Decimal(str(v or 0)).quantize(_CENTAVO):,.2f}"
    return "R$ " + s.replace(",", "_").replace(".", ",").replace("_", ".")


def _qtd_texto(v) -> str:
    t = f"{Decimal(str(v if v is not None else 1)):f}"
    if "." in t:
        t = t.rstrip("0").rstrip(".")
    return t.replace(".", ",")


def _adicionais_visiveis(i: dict) -> list[str]:
    """Os adicionais que o cliente escolheu (os `interno` são da casa: a palha da cesta — não vão no aviso)."""
    import json
    ad = i.get("adicionais")
    if isinstance(ad, str):
        ad = json.loads(ad)
    return [(f"{_qtd_texto(a.get('quantidade'))}x " if (a.get("quantidade") or 1) != 1 else "") + str(a.get("nome"))
            for a in (ad or []) if not a.get("interno")]


def itens_numa_linha(cur, id_pedido: int, limite: int = 600) -> str:
    """🔑 (14/12/2026, pedido do dono) Os itens com quantidade e valor, numa linha só — vai dentro da variável do
    WhatsApp, que não aceita quebra de linha. Passando do limite, corta no item e diz quantos faltaram."""
    cur.execute("""SELECT nome, quantidade, preco_unitario, total, adicionais FROM pedido_itens
                    WHERE id_pedido = %s ORDER BY ordem, id""", (id_pedido,))
    partes = []
    for i in cur.fetchall():
        ad = _adicionais_visiveis(i)
        partes.append(f"{_qtd_texto(i['quantidade'])}x {i['nome']}" + (f" (+ {', '.join(ad)})" if ad else "")
                      + f" {_brl(i['total'])}")
    texto = ""
    for n, p in enumerate(partes):
        resto = len(partes) - n - 1
        candidato = (texto + "; " if texto else "") + p
        cauda = f"; e mais {resto} item(ns)" if resto else ""
        if len(candidato) + len(cauda) > limite:
            if texto:
                return texto + f"; e mais {len(partes) - n} item(ns)"
            return p[:max(limite - len(cauda) - 1, 10)].rstrip() + "…" + cauda
        texto = candidato
    return texto or "—"


def detalhe_para_aviso(cur, id_pedido: int) -> str:
    """🔑 (14/12/2026, pedido do dono) "enviar os pedidos detalhados, com os itens e quantidade e valor": o pedido
    inteiro, em várias linhas, para o E-MAIL do aviso de pedido novo (o WhatsApp leva `itens_numa_linha`)."""
    cur.execute("SELECT * FROM pedidos WHERE id = %s", (id_pedido,))
    p = cur.fetchone()
    cur.execute("""SELECT nome, quantidade, preco_unitario, total, observacao, adicionais FROM pedido_itens
                    WHERE id_pedido = %s ORDER BY ordem, id""", (id_pedido,))
    linhas = ["Itens do pedido:"]
    for i in cur.fetchall():
        linhas.append(f"  {_qtd_texto(i['quantidade'])} x {i['nome']} — {_brl(i['preco_unitario'])} cada = "
                      f"{_brl(i['total'])}")
        ad = _adicionais_visiveis(i)
        if ad:
            linhas.append(f"      com: {', '.join(ad)}")
        if (i["observacao"] or "").strip():
            linhas.append(f"      obs.: {i['observacao'].strip()}")
    linhas.append("")
    # 🔑 221: montagem e descontos também aparecem no aviso (senão o total não fecha com as linhas).
    extras = [("Taxa de entrega", p["taxa_entrega"], ""), ("Montagem do espaço", p.get("taxa_montagem"), ""),
              ("Desconto por quantidade", p.get("desconto_quantidade"), "− "),
              ("Desconto", p.get("desconto"), "− ")]
    if any(v for _r, v, _s in extras):
        linhas.append(f"Subtotal: {_brl(p['subtotal'])}")
        for rotulo, valor, sinal in extras:
            if valor:
                linhas.append(f"{rotulo}: {sinal}{_brl(valor)}")
    linhas.append(f"Total: {_brl(p['total'])}")
    linhas.append("")
    quando = (p["para_quando"].astimezone(ZoneInfo(FUSO_DA_CASA)).strftime("%d/%m às %H:%M")
              if p["para_quando"] else "o quanto antes")
    linhas.append(f"{MODOS.get(p['modo'], p['modo'])}: {quando}")
    if p["modo"] == "ENTREGA" and (p["endereco"] or "").strip():
        linhas.append(f"Endereço: {p['endereco'].strip()}")
    linhas.append(f"Pagamento: {PAGAMENTOS.get(p['forma_pagamento'], p['forma_pagamento'] or '—')}")
    linhas.append(f"Cliente: {p['nome'] or '—'}" + (f" — {p['telefone']}" if p["telefone"] else ""))
    if (p["observacao"] or "").strip():
        linhas.append(f"Observação do cliente: {p['observacao'].strip()}")
    return "\n".join(linhas)
