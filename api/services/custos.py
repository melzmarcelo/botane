"""Cálculo de custo — o coração do sistema.

**Uma fonte só para o custo do insumo.** Desde a etapa 4 ela é o custo médio do
estoque, com o último preço de compra como reserva para quem ainda não teve
entrada. Tudo que precisa saber quanto custa um insumo pergunta aqui — ficha
técnica, produção e CMV.

Dinheiro em `Decimal`, sempre. `float` em custo unitário de insumo vira
diferença de centavos que reaparece multiplicada por mil no fim do mês.
"""

from datetime import datetime
from decimal import Decimal, InvalidOperation

CASAS_CUSTO = Decimal("0.000001")
CASAS_VALOR = Decimal("0.01")

PROFUNDIDADE_MAXIMA = 12


def dec(valor) -> Decimal:
    if valor is None:
        return Decimal(0)
    if isinstance(valor, Decimal):
        return valor
    try:
        return Decimal(str(valor))
    except InvalidOperation:
        return Decimal(0)


def custo_do_insumo(cur, id_produto: int,
                    id_unidade: int | None = None) -> tuple[Decimal | None, str]:
    """Custo de UMA unidade de estoque do insumo, e de onde ele veio.

    Ordem: **custo médio do estoque DA LOJA** → último preço do fornecedor →
    **custo de referência** (o que veio de fora, quando ninguém mais sabe).
    Devolve (None, "sem_custo") quando ninguém sabe quanto custa — o que a tela
    precisa dizer em vez de mostrar zero.

    O custo médio ganha do preço de tabela porque é o que a casa realmente pagou
    pelo que está na prateleira, frete e desconto já embutidos.

    🔑 **O médio é da LOJA, e sem isso duas lojas mentem uma para a outra.** A
    versão anterior somava `estoque_saldos` inteiro, sem filtrar `id_unidade`:
    o café que a matriz comprou a R$ 40/kg e a filial a R$ 52/kg valia R$ 45,30
    nas duas — e nenhuma pagou isso. Não fica contido: este número alimenta a
    ficha técnica, o custo CONGELADO do item de venda e a baixa por vínculo,
    ou seja, contamina ficha, CMV teórico, margem e food cost das duas ao mesmo
    tempo. E é silencioso: nenhum valor fica absurdo, só errado.

    ⚠️ **Sem `id_unidade` a conta é a de antes** — todas as lojas. É proposital:
    há caminhos que perguntam o custo sem estar dentro de uma operação de loja
    (uma prévia de ficha, um relatório da rede), e para eles a média geral
    continua sendo a melhor resposta disponível. Quem lança, produz ou vende
    passa a loja, porque ali o número vira dinheiro gravado.

    ⚠️ **A reserva é do fornecedor, e ela é da REDE de propósito** — decisão do
    dono, 31/08/2026. Preço negociado vale para as duas lojas, e é o que deixa a
    filial nova calcular ficha e CMV desde o primeiro dia, antes de ter recebido
    o insumo. Cair no médio da OUTRA loja seria voltar a misturar o que este
    filtro separa, e sem dizer que misturou.
    """
    # 🔑 208 (11/12/2026, pedido do dono): com o custo CENTRALIZADO numa loja, o médio que responde por qualquer
    # loja é o dela (`services/custo_central.py`). Sem loja pedida, segue a conta da rede.
    from services.custo_central import unidade_de_custo
    id_unidade = unidade_de_custo(cur, id_unidade)
    cur.execute(
        """
        SELECT sum(quantidade * custo_medio) AS valor, sum(quantidade) AS qtd
          FROM estoque_saldos
         WHERE id_produto = %(p)s AND quantidade > 0 AND custo_medio > 0
           AND (%(u)s::int IS NULL OR id_unidade = %(u)s)
        """,
        {"p": id_produto, "u": id_unidade},
    )
    linha = cur.fetchone()
    if linha and linha["qtd"] and dec(linha["qtd"]) > 0:
        # Médio ponderado entre os locais: o mesmo insumo pode estar na câmara
        # fria e no bar com custos diferentes.
        return (dec(linha["valor"]) / dec(linha["qtd"])).quantize(CASAS_CUSTO), "custo_medio"

    cur.execute(
        """
        SELECT pf.ultimo_preco, pf.fator, pf.preferencial
          FROM produto_fornecedor pf
         WHERE pf.id_produto = %s AND pf.ultimo_preco IS NOT NULL
         ORDER BY pf.preferencial DESC, pf.ultima_compra DESC NULLS LAST
         LIMIT 1
        """,
        (id_produto,),
    )
    linha = cur.fetchone()
    if linha:
        # `ultimo_preco` é gravado pelo lançamento da nota JÁ por unidade de
        # estoque (o `custo_aquisicao_unitario`, com frete e desconto dentro).
        # Dividir pelo fator de novo aplicaria a caixa duas vezes: 12,00 a caixa
        # de 12 viraria 0,08 o pacote.
        return dec(linha["ultimo_preco"]).quantize(CASAS_CUSTO), "ultima_compra"

    # 🔑 **O último degrau: o custo de REFERÊNCIA** (migração 049, 01/09/2026).
    # Medido na base: 2.323 produtos ativos que controlam estoque não chegavam
    # aqui com número nenhum — nunca entrou nota deles e não há preço de
    # fornecedor. Sem custo não há ficha, nem CMV teórico, nem margem: o prato
    # entra na conta valendo zero e o food cost sai bom demais, calado.
    #
    # ⚠️ **Vem por ÚLTIMO de propósito.** O médio do razão é o que a casa pagou
    # de verdade, com frete dentro; o preço do fornecedor é o que ela negociou.
    # A referência é o que OUTRO sistema acha — melhor que nada e pior que os
    # dois, então só responde quando ninguém mais sabe.
    cur.execute(
        "SELECT custo_referencia FROM produtos WHERE id = %s AND custo_referencia > 0",
        (id_produto,),
    )
    linha = cur.fetchone()
    if linha:
        return dec(linha["custo_referencia"]).quantize(CASAS_CUSTO), "referencia"

    return None, "sem_custo"


def converter(qtd: Decimal, de: str | None, para: str | None, ums: dict) -> Decimal | None:
    """Converte dentro da mesma grandeza (kg↔g, L↔ml). Fora dela, devolve None.

    ⚠️ **Caixa, fardo, pacote e bandeja NÃO convertem entre si por aqui.** Todas
    são grandeza UNIDADE com fator 1, então a conta diria que 1 CX = 1 PCT — e
    engoliria a caixa de 12 sem avisar ninguém. Quantas unidades cabem numa
    caixa depende do PRODUTO, e quem sabe é o cadastro dele
    (`converter_para_estoque`). Dúzia continua convertendo: doze é doze em
    qualquer produto, e é o fator ≠ 1 que separa um caso do outro.
    """
    if not de or not para or de == para:
        return qtd
    a, b = ums.get(de), ums.get(para)
    if not a or not b or a["grandeza"] != b["grandeza"]:
        return None
    if a["grandeza"] == "UNIDADE" and dec(a["fator_base"]) == dec(b["fator_base"]):
        return None
    return qtd * dec(a["fator_base"]) / dec(b["fator_base"])


def fator_de_embalagem(cur, id_produto: int, um: str | None) -> Decimal | None:
    """Quantas unidades de estoque cabem em uma unidade `um` DESTE produto.

    Sai do cadastro do produto: `produto_unidades` (a caixa desta água tem 12) e,
    como reserva, o par `um_compra`/`fator_compra` de quem só tinha um.
    """
    if not um:
        return None
    cur.execute(
        """SELECT fator FROM produto_unidades
            WHERE id_produto = %s AND upper(um) = upper(%s)""",
        (id_produto, um),
    )
    linha = cur.fetchone()
    if linha and dec(linha["fator"]) > 0:
        return dec(linha["fator"])
    cur.execute(
        "SELECT um_compra, fator_compra FROM produtos WHERE id = %s", (id_produto,)
    )
    linha = cur.fetchone()
    if linha and (linha["um_compra"] or "").upper() == um.upper() and dec(linha["fator_compra"]) > 0:
        return dec(linha["fator_compra"])
    return None


def converter_para_estoque(cur, qtd: Decimal, id_produto: int, um: str | None,
                           um_estoque: str | None, ums: dict) -> tuple[Decimal | None, str]:
    """A ÚNICA regra de conversão do sistema. Devolve (quantidade, de onde veio).

    A ordem importa e é sempre esta — ficha, produção e nota de entrada passam
    todas por aqui, senão a mesma caixa vale 12 num lugar e 1 no outro:

    1. **mesma unidade** — nada a fazer.
    2. **embalagem do produto** — o cadastro dele diz que a caixa tem 12. Vem
       antes da grandeza porque CX e PCT têm o mesmo fator base: a conta genérica
       diria 1 CX = 1 PCT e a caixa sumiria.
    3. **grandeza** — kg↔g, L↔ml, dúzia↔unidade.

    Sem nenhum dos três devolve `(None, "desconhecida")`: é melhor a tela dizer
    "cadastre a caixa deste produto" do que o razão baixar 1 onde saíram 12.
    """
    if not um or not um_estoque or um == um_estoque:
        return qtd, "mesma"
    fator = fator_de_embalagem(cur, id_produto, um)
    if fator:
        return qtd * fator, "embalagem"
    direta = converter(qtd, um, um_estoque, ums)
    if direta is not None:
        return direta, "grandeza"
    return None, "desconhecida"


# ⚠️ **A densidade 1 é uma SUPOSIÇÃO, e ela fica à vista.** Somar 500 ML de leite
# com 300 G de farinha exige tratar mililitro como grama — é o que a cozinha faz
# e o que todo sistema de ficha técnica faz, e erra pouco em leite (1,03) e em
# água (1,00). Erraria feio em óleo (0,92) e em mel (1,42). Por isso a resposta
# diz quando a suposição foi usada, e a tela conta isso a quem lê o número.
DENSIDADE_ASSUMIDA = Decimal(1)


def _em_gramas(qtd: Decimal, um: str | None, ums: dict) -> tuple[Decimal | None, bool]:
    """Quanto isto pesa, em gramas. Devolve `(gramas, assumiu_densidade)`.

    MASSA converte de verdade. VOLUME converte para ML e vira grama na razão de
    1:1 — com a marca, porque quem lê o rendimento precisa saber que houve
    suposição. Qualquer outra grandeza (UNIDADE, e é o caso do ovo) devolve
    `None`: quem sabe quanto pesa uma unidade é o cadastro do produto, não esta
    função.
    """
    u = ums.get(um or "")
    if not u:
        return None, False
    if u["grandeza"] == "MASSA":
        convertido = converter(qtd, um, "G", ums)
        return (dec(convertido), False) if convertido is not None else (None, False)
    if u["grandeza"] == "VOLUME":
        convertido = converter(qtd, um, "ML", ums)
        if convertido is None:
            return None, False
        return dec(convertido) * DENSIDADE_ASSUMIDA, True
    return None, False


def _peso_de_uma(cur, id_produto: int, ums: dict) -> tuple[Decimal | None, bool]:
    """Quanto pesa UMA unidade de estoque deste produto, em gramas.

    🔑 **A equivalência de peso do cadastro, lida ao contrário.** A linha do ovo
    diz "1 G = 0,02 UN"; o que a soma precisa é o inverso — 1 UN = 50 G. É a mesma
    leitura de trás para frente que a troca de unidade faz, e pela mesma razão: o
    número está gravado, só está apontando para o outro lado.

    ⚠️ **Serve a produto contado em UNIDADE**, que é onde a receita em gramas não
    fecha sozinha. Produto já estocado em peso não passa por aqui — `_em_gramas`
    resolve antes.
    """
    cur.execute(
        """SELECT um, fator FROM produto_unidades
            WHERE id_produto = %s AND fator > 0 ORDER BY padrao DESC, id""",
        (id_produto,),
    )
    linhas = [dict(r) for r in cur.fetchall()]
    cur.execute("SELECT um_compra, fator_compra FROM produtos WHERE id = %s", (id_produto,))
    p = cur.fetchone()
    if p and p["um_compra"] and dec(p["fator_compra"]) > 0:
        linhas.append({"um": p["um_compra"], "fator": p["fator_compra"]})

    for linha in linhas:
        # `fator` = quantas unidades de estoque cabem em uma desta. Invertido, é
        # quanto UMA unidade de estoque vale naquela unidade.
        gramas, assumiu = _em_gramas(Decimal(1) / dec(linha["fator"]), linha["um"], ums)
        if gramas is not None and gramas > 0:
            return gramas, assumiu
    return None, False


def rendimento_sugerido(cur, itens: list[dict], um_alvo: str | None = None) -> dict:
    """Quanto esta receita rende, somando os ingredientes.

    🔑 **Pedido do dono (12/09/2026):** *"o sistema que a cliente utiliza soma
    todos os ingredientes e gera isto automaticamente"*. A fórmula é a da área:
    **Σ (líquido convertido para massa × fator de cocção)**.

    ⚠️ **O que soma é o LÍQUIDO, não o bruto.** Um quilo de cenoura com casca vira
    800 g na panela: o bruto é o que sai do estoque (e é ele que custa), o líquido
    é o que entra no prato. Sem `qtd_liquida` informada, o bruto é o melhor
    palpite — e é o que a ficha já faz no resto das contas.

    🔑 **O fator de cocção finalmente ENTRA numa conta.** Ele está no banco desde
    a migração 006, com o comentário "muda rendimento, não custo" escrito na
    coluna, e até hoje não era lido por ninguém: bolo perde água no forno e arroz
    ganha, e sem isso a soma dá o rendimento CRU — 10 a 15% acima do real num
    bolo. ⚠️ **E não toca no custo, como a coluna sempre disse**: o custo é do que
    saiu do estoque, não do que sobrou na assadeira.

    ⚠️ **O que não converte fica de FORA e aparece na resposta.** Três ovos numa
    receita em gramas só entram na soma se o produto disser quanto pesa um ovo
    (a equivalência de peso do cadastro). Sem isso, somar 3 seria dizer que três
    ovos pesam três gramas. A tela mostra quem ficou fora, porque um rendimento
    sugerido que ignora metade da receita em silêncio é pior que nenhum.

    ⚠️ **Sub-ficha entra pelo RENDIMENTO dela**, que é o peso do que ela produz —
    não pela soma dos ingredientes dela outra vez.
    """
    ums = _carregar_ums(cur)
    total = Decimal(0)
    assumiu = False
    fora: list[dict] = []

    for item in itens:
        bruta = dec(item.get("qtd_bruta"))
        liquida = dec(item.get("qtd_liquida")) if item.get("qtd_liquida") else None
        usada = liquida if liquida and liquida > 0 else bruta
        if usada <= 0:
            continue
        coccao = dec(item.get("fator_coccao")) or Decimal(1)
        um = item.get("um")
        id_insumo, id_subficha = item.get("id_insumo"), item.get("id_subficha")

        gramas, com_densidade = _em_gramas(usada, um, ums)

        # 🔑 **A unidade do item não é de peso nem de volume** (UN, CX, DZ): quem
        # sabe quanto pesa uma delas é o cadastro do produto. Dois passos, e os
        # dois usam o conversor central:
        #   1. quanto isto vale na unidade de ESTOQUE do produto (3 DZ = 36 UN);
        #   2. quanto pesa UMA unidade de estoque (1 UN = 50 G).
        # ⚠️ A primeira versão tentou `fator_de_embalagem(produto, um)` direto, o
        # que responde "quantas unidades de estoque cabem em 1 UN" — para o
        # próprio um_estoque não existe linha nenhuma, e o ovo ficava fora da
        # soma com a equivalência de peso cadastrada ali do lado.
        if gramas is None and id_insumo:
            cur.execute("SELECT um_estoque FROM produtos WHERE id = %s", (id_insumo,))
            um_estoque = (cur.fetchone() or {}).get("um_estoque")
            no_estoque, _como = converter_para_estoque(
                cur, usada, id_insumo, um, um_estoque, ums)
            if no_estoque is not None:
                peso, com_densidade = _peso_de_uma(cur, id_insumo, ums)
                if peso:
                    gramas = no_estoque * peso

        if gramas is None:
            nome = None
            if id_insumo:
                cur.execute("SELECT nome FROM produtos WHERE id = %s", (id_insumo,))
                nome = (cur.fetchone() or {}).get("nome")
            elif id_subficha:
                cur.execute(
                    """SELECT p.nome FROM fichas_tecnicas f
                         JOIN produtos p ON p.id = f.id_produto WHERE f.id = %s""",
                    (id_subficha,))
                nome = (cur.fetchone() or {}).get("nome")
            fora.append({"nome": nome or "item sem nome", "um": um})
            continue

        assumiu = assumiu or com_densidade
        total += gramas * coccao

    # A resposta vai na unidade que a ficha usa, quando ela é de peso ou volume.
    # ⚠️ Em ficha que rende em UNIDADE (bolo, pão) não há conversão possível — o
    # peso vai em gramas e quem lê decide o que fazer com ele.
    qtd, um_saida = total, "G"
    if um_alvo:
        u = ums.get(um_alvo)
        if u and u["grandeza"] == "MASSA":
            convertido = converter(total, "G", um_alvo, ums)
            if convertido is not None:
                qtd, um_saida = dec(convertido), um_alvo
        elif u and u["grandeza"] == "VOLUME":
            convertido = converter(total / DENSIDADE_ASSUMIDA, "ML", um_alvo, ums)
            if convertido is not None:
                qtd, um_saida = dec(convertido), um_alvo
                assumiu = True

    return {
        "qtd": float(qtd.quantize(Decimal("0.0001"))) if qtd else 0.0,
        "um": um_saida,
        "itens_fora": fora,
        "assumiu_densidade": assumiu,
    }


def _carregar_ums(cur) -> dict:
    cur.execute("SELECT sigla, grandeza, fator_base FROM unidades_medida")
    return {r["sigla"]: dict(r) for r in cur.fetchall()}


def _custos_das_linhas(cur, linhas: list[dict], ums: dict, id_unidade: int | None,
                       visitadas: set[int], _nivel: int
                       ) -> tuple[list[dict], Decimal, int, int]:
    """O custo de cada linha da receita — o miolo, sem saber de onde ela veio.

    🔑 **Extraído em 15/09/2026** (pedido do dono: *"na ficha técnica, ao ir
    preenchendo os dados dos insumos, os valores demonstrados poderiam já ir
    ajustando na tela"*). A tela precisa do custo do que está sendo DIGITADO, e
    isso não está no banco ainda — mas a conta é a mesma: a cascata do custo do
    insumo, a conversão para a unidade de estoque, a sub-ficha pelo rendimento
    dela. ⚠️ **Calcular isso no navegador seria a segunda versão da mesma
    regra**, e ela divergiria na primeira correção — que é o erro que este
    projeto já pagou em outras contas.

    `linhas` vem do banco (`custo_da_ficha`) ou da tela (`custo_previsto`), com
    as mesmas chaves: o que muda é a origem, não o cálculo.
    """
    itens, total, sem_custo, provisorios = [], Decimal(0), 0, 0

    for l in linhas:
        qtd = dec(l["qtd_bruta"])
        detalhe = {
            "id": l["id"],
            "id_insumo": l["id_insumo"],
            "id_subficha": l["id_subficha"],
            "nome": l["insumo"] or l["subficha_nome"] or "—",
            "codigo": l["codigo"],
            "qtd_bruta": qtd,
            "qtd_liquida": dec(l["qtd_liquida"]) if l["qtd_liquida"] is not None else None,
            "um": l["um"],
            "fator_correcao": dec(l["fator_correcao"]),
            "fator_coccao": dec(l["fator_coccao"]),
            "observacao": l["observacao"],
            "ordem": l["ordem"],
            "custo_unitario": None,
            "custo_total": None,
            "origem_custo": "sem_custo",
            "aviso": None,
            # Preenchidos abaixo: quanto isto vale na unidade de estoque e por
            # qual regra. Ficam aqui para a sub-ficha também sair com as chaves.
            "qtd_estoque": None,
            "conversao": None,
            "um_estoque": l["um_estoque"] or l["sub_rendimento_um"],
        }

        if l["id_insumo"]:
            unitario, origem = custo_do_insumo(cur, l["id_insumo"], id_unidade)
            if unitario is None:
                # 🔑 **O produzido que ainda não foi produzido custa o que a
                # ficha DELE prevê** (pedido do dono, 08/10/2026: *"tenho uma
                # ficha que não foi produzida ainda … caso utilize ela em outra
                # ficha, o custo desta nova ficha não consegue demonstrar"*).
                # Sem médio, sem fornecedor e sem referência a linha saía "sem
                # preço", e a receita de cima ficava parcial — e sem sugestão na
                # precificação — até alguém produzir a de baixo.
                # ⚠️ Só quando NINGUÉM mais sabe: produziu uma vez, o médio do
                # razão volta a responder, que é o custo de verdade.
                previsto = _custo_pela_ficha_do_produto(
                    cur, l["id_insumo"], l["um_estoque"], id_unidade, visitadas, ums, _nivel)
                if previsto is not None:
                    unitario, origem = previsto, "ficha_provisoria"
            detalhe["origem_custo"] = origem
            # A receita pode estar em grama e o estoque em quilo — ou em caixa,
            # e aí quem sabe o tamanho da caixa é o cadastro do produto.
            convertida, como = converter_para_estoque(
                cur, qtd, l["id_insumo"], l["um"], l["um_estoque"], ums)
            detalhe["qtd_estoque"] = convertida
            detalhe["conversao"] = como
            if convertida is None:
                detalhe["aviso"] = (
                    f"{l['um'] or '?'} não converte para {l['um_estoque'] or '?'} — "
                    f"cadastre esta unidade de compra no produto"
                )
            elif unitario is not None:
                detalhe["custo_unitario"] = unitario
                detalhe["custo_total"] = (convertida * unitario).quantize(CASAS_CUSTO)
        else:
            # ⚠️ A loja desce junto: a sub-ficha consome o insumo da MESMA
            # prateleira, e perder o filtro aqui traria de volta a média das
            # duas lojas por dentro da receita.
            sub = custo_da_ficha(cur, l["id_subficha"], visitadas, ums, _nivel + 1,
                                 id_unidade)
            rendimento = dec(l["sub_rendimento"]) or Decimal(1)
            # Sub-ficha rende numa unidade de verdade (2 KG de molho), não numa
            # embalagem — aqui a conversão de grandeza basta.
            convertida = converter(qtd, l["um"], l["sub_rendimento_um"], ums)
            detalhe["qtd_estoque"] = convertida
            detalhe["conversao"] = "grandeza" if convertida is not None else None
            if sub.get("ciclo"):
                detalhe["aviso"] = "sub-ficha em ciclo"
            elif convertida is None:
                detalhe["aviso"] = (
                    f"{l['um'] or '?'} não converte para {l['sub_rendimento_um'] or '?'}"
                )
            elif sub["completo"]:
                unitario = (sub["custo_total"] / rendimento).quantize(CASAS_CUSTO)
                detalhe["custo_unitario"] = unitario
                detalhe["custo_total"] = (convertida * unitario).quantize(CASAS_CUSTO)
                detalhe["origem_custo"] = "subficha"
                # O provisório de baixo sobe: a receita de cima também depende dele.
                if sub.get("itens_provisorios"):
                    provisorios += 1
            else:
                detalhe["origem_custo"] = "subficha_incompleta"

        if detalhe["custo_total"] is None:
            sem_custo += 1
        else:
            total += detalhe["custo_total"]
            if detalhe["origem_custo"] == "ficha_provisoria":
                provisorios += 1
        itens.append(detalhe)
    return itens, total, sem_custo, provisorios


def _custo_pela_ficha_do_produto(cur, id_produto: int, um_estoque: str | None,
                                 id_unidade: int | None, visitadas: set[int],
                                 ums: dict, _nivel: int) -> Decimal | None:
    """O custo de UMA unidade de estoque do produto, pelo que a ficha dele prevê.

    ⚠️ **Mora aqui, e não em `custo_do_insumo`**, pela razão que
    `custo_provisorio_da_ficha` já registra: aquela cascata responde também por
    quanto vale o estoque e a baixa por vínculo, e um teórico entrando lá mudaria
    tudo de uma vez. Aqui ele só responde dentro de OUTRA receita, e sai marcado
    (`ficha_provisoria`) para a tela dizer que o número é previsão.

    ⚠️ **Por unidade de ESTOQUE, pela ponte da produção** (`unidades_por_receita`),
    e não por porção: a linha da receita já foi convertida para a unidade de
    estoque do insumo, e é nessa unidade que o médio vai nascer quando ele for
    produzido. Sem ponte, não há número — melhor "sem preço" do que um chute.

    ⚠️ **Ficha incompleta não responde.** Meio custo passado adiante viraria um
    total inteiro com cara de certo na receita de cima.
    """
    cur.execute(
        """SELECT id, rendimento_qtd, rendimento_um, porcoes
             FROM fichas_tecnicas
            WHERE id_produto = %s AND status <> 'ARQUIVADA'
            ORDER BY (status = 'HOMOLOGADA') DESC, versao DESC
            LIMIT 1""",
        (id_produto,),
    )
    ficha = cur.fetchone()
    if not ficha:
        return None
    # ⚠️ `visitadas` desce junto: o produto pode ser ingrediente da própria
    # receita, direto ou por uma volta — e é esse conjunto que para o laço.
    calculo = custo_da_ficha(cur, ficha["id"], visitadas, ums, _nivel + 1, id_unidade)
    if calculo.get("ciclo") or not calculo["completo"] or calculo["custo_total"] <= 0:
        return None
    unidades = unidades_por_receita(ficha["rendimento_qtd"], ficha["porcoes"],
                                    ficha["rendimento_um"], um_estoque, ums)
    if not unidades:
        return None
    return (dec(calculo["custo_total"]) / unidades).quantize(CASAS_CUSTO)


def unidades_por_receita(rendimento, porcoes, rendimento_um: str | None,
                         um_estoque: str | None, ums: dict) -> Decimal | None:
    """Quantas unidades de ESTOQUE do produto UMA receita rende — ou None se não se sabe.

    🔑 **É a PONTE entre a ficha e o produto, e é UMA só no sistema** (26/09/2026,
    pedido do dono: *"na venda o custo da ficha técnica está indo por KG, não por
    unidade/porção … organizar o sistema para sempre considerar a porção no custo
    unitário de uma ficha técnica"*). A produção já a usava para dar entrada no
    estoque; a VENDA dividia o custo pelo rendimento cru. No cookie (rende 8,535 KG
    em 65 porções, contado em UN) a venda congelava o custo de 1 KG de massa por
    cookie — R$ 32,41 em vez de R$ 4,26.

    A regra, em ordem:
    1. **A ficha rende na unidade do produto** → o próprio rendimento (a massa de
       10 KG de um produto estocado em KG).
    2. **As PORÇÕES** → é exatamente "quantas unidades do produto a receita faz" (65
       cookies). É o caso de quase todo prato vendido.
    3. **A grandeza** (KG↔G, L↔ML), quando as duas são peso ou volume.

    ⚠️ Sem nenhuma das três, None — quem produz RECUSA (`estoque`), quem só estima
    custo decide o que fazer com a dúvida.
    """
    r = dec(rendimento) or Decimal(1)
    um_r = (rendimento_um or "").strip().upper()
    um_p = (um_estoque or "").strip().upper()
    if not um_r or not um_p or um_r == um_p:
        return r
    if porcoes and dec(porcoes) > 0:
        return dec(porcoes)
    convertida = converter(r, um_r, um_p, ums)
    if convertida is not None and convertida > 0:
        return convertida
    return None


def custo_unitario_da_ficha(cur, ficha: dict, custo_total, um_estoque: str | None,
                            ums: dict | None = None) -> Decimal:
    """O custo de UMA unidade do produto (a porção vendida, o cookie) por esta ficha.

    🔑 **Com mais de uma porção, é SEMPRE o custo da porção** (pedido do dono, 13/09 e
    de novo em 26/09/2026: *"sempre considerar a porção no custo unitário de uma ficha
    técnica"*). Vale para a venda (custo congelado), a tela do produto, os kits e o
    CMV teórico — os quatro pedem aqui, e por isso nunca mais discordam.
    ⚠️ **Sem porções** (a receita inteira é UMA), a porção seria o LOTE — R$ 20,00 por
    uma massa de 10 KG embaixo de um rótulo de unidade. Aí vale a ponte da produção
    (`unidades_por_receita`): o rendimento, quando a ficha rende na unidade do produto,
    ou a grandeza (G↔KG). Sem ponte nenhuma, o rendimento cru — e a produção desse
    produto já é recusada pedindo as porções.
    """
    porcoes = dec(ficha.get("porcoes")) or Decimal(0)
    if porcoes > 1:
        unidades = porcoes
    else:
        unidades = unidades_por_receita(ficha.get("rendimento_qtd"), porcoes,
                                        ficha.get("rendimento_um"), um_estoque,
                                        ums if ums is not None else _carregar_ums(cur))
        if not unidades:
            unidades = dec(ficha.get("rendimento_qtd")) or Decimal(1)
    return (dec(custo_total) / unidades).quantize(CASAS_CUSTO)


def custo_da_ficha(cur, id_ficha: int, _visitadas: set[int] | None = None,
                   _ums: dict | None = None, _nivel: int = 0,
                   id_unidade: int | None = None) -> dict:
    """Custo total de uma ficha, item a item, descendo nas sub-fichas.

    Devolve `{custo_total, custo_por_porcao, custo_por_unidade_rendimento,
    itens: [...], itens_sem_custo, completo}`. Nada de exceção quando falta
    preço: o que falta vem marcado, porque a ficha precisa ser útil antes de
    estar completa.
    """
    visitadas = set(_visitadas or ())
    if id_ficha in visitadas or _nivel > PROFUNDIDADE_MAXIMA:
        # Guarda de segurança: a gravação já recusa ciclo, mas dado antigo
        # não pode derrubar a tela.
        return {
            "custo_total": Decimal(0), "custo_por_porcao": Decimal(0),
            "custo_por_unidade_rendimento": Decimal(0), "itens": [],
            "itens_sem_custo": 0, "itens_provisorios": 0, "completo": False, "ciclo": True,
        }
    visitadas.add(id_ficha)
    ums = _ums or _carregar_ums(cur)

    cur.execute(
        """SELECT rendimento_qtd, rendimento_um, porcoes FROM fichas_tecnicas WHERE id = %s""",
        (id_ficha,),
    )
    ficha = cur.fetchone()
    if not ficha:
        raise ValueError("ficha inexistente")

    cur.execute(
        """
        SELECT fi.id, fi.id_insumo, fi.id_subficha, fi.qtd_bruta, fi.qtd_liquida, fi.um,
               fi.fator_correcao, fi.fator_coccao, fi.observacao, fi.ordem,
               p.nome AS insumo, p.um_estoque, p.codigo,
               sp.nome AS subficha_nome, sf.rendimento_qtd AS sub_rendimento,
               sf.rendimento_um AS sub_rendimento_um
          FROM ficha_itens fi
          LEFT JOIN produtos p ON p.id = fi.id_insumo
          LEFT JOIN fichas_tecnicas sf ON sf.id = fi.id_subficha
          LEFT JOIN produtos sp ON sp.id = sf.id_produto
         WHERE fi.id_ficha = %s
         ORDER BY fi.ordem, fi.id
        """,
        (id_ficha,),
    )
    linhas = [dict(r) for r in cur.fetchall()]

    itens, total, sem_custo, provisorios = _custos_das_linhas(
        cur, linhas, ums, id_unidade, visitadas, _nivel)

    porcoes = dec(ficha["porcoes"]) or Decimal(1)
    rendimento = dec(ficha["rendimento_qtd"]) or Decimal(1)

    return {
        "custo_total": total.quantize(CASAS_CUSTO),
        "custo_por_porcao": (total / porcoes).quantize(CASAS_CUSTO),
        "custo_por_unidade_rendimento": (total / rendimento).quantize(CASAS_CUSTO),
        "itens": itens,
        "itens_sem_custo": sem_custo,
        # Quantas linhas valem pela PREVISÃO de uma ficha ainda não produzida.
        # O total existe, mas muda quando a de baixo for feita — e a tela diz.
        "itens_provisorios": provisorios,
        "completo": sem_custo == 0 and bool(itens),
        "ciclo": False,
    }


def descendentes_da_ficha(cur, id_ficha: int) -> set[int]:
    """Todas as fichas usadas abaixo desta — é o que prova que não há ciclo."""
    cur.execute(
        """
        WITH RECURSIVE abaixo AS (
            SELECT fi.id_subficha AS id FROM ficha_itens fi
             WHERE fi.id_ficha = %s AND fi.id_subficha IS NOT NULL
            UNION
            SELECT fi.id_subficha FROM ficha_itens fi
              JOIN abaixo a ON a.id = fi.id_ficha
             WHERE fi.id_subficha IS NOT NULL
        ) SELECT id FROM abaixo
        """,
        (id_ficha,),
    )
    return {r["id"] for r in cur.fetchall()}


# ---------------------------------------------------------------- histórico

# 🔑 **O custo do produto não tinha onde ser CONSULTADO** (pedido do dono,
# 03/09/2026). O número existia e alimentava ficha, CMV teórico e margem, mas
# nenhuma tela o mostrava: para saber quanto custava um insumo era preciso abrir
# uma ficha que o usasse. E a "Memória de cálculo" que já existe só sabe explicar
# o custo MÉDIO, que nasce de movimento — numa casa que acabou de importar o
# catálogo e ainda não lançou nota, ela sai vazia, e o custo de referência que
# está respondendo pela cascata não aparece em lugar nenhum.
#
# ⚠️ **Não existe tabela de histórico de custo, e não se cria uma.** O razão já
# é a memória do custo: `estoque_movimentos.custo_medio_apos` guarda o médio
# depois de cada movimento, que é exatamente a série que se quer ver. Criar uma
# tabela nova começaria vazia para tudo o que já aconteceu — e passaria a haver
# duas versões da mesma verdade.
#
# ⚠️ As outras duas pontas da cascata NÃO têm série, e a tela precisa dizer
# isso: `produto_fornecedor.ultimo_preco` e `produtos.custo_referencia` guardam
# só o valor CORRENTE e a data dele. Mostrá-los como se fossem uma linha do
# tempo faria parecer que o sistema sabe o que não sabe.

_ORIGEM_EM_PORTUGUES = {
    "custo_medio": "custo médio do estoque desta loja",
    "ultima_compra": "último preço pago ao fornecedor",
    "referencia": "custo de referência, vindo de fora",
    "sem_custo": "ninguém sabe quanto custa",
}


def _ordenavel(quando):
    """A chave de ordenacao de `quando` — que vem em TRES formatos diferentes.

    🔑 **O historico de custo junta tres fontes e elas nao usam o mesmo tipo:**
    `estoque_movimentos.data_movimento` e `produtos.custo_referencia_em` sao
    `timestamptz` (viram `datetime` com fuso), e
    `produto_fornecedor.ultima_compra` e `date`. O Python recusa comparar `date`
    com `datetime` — e recusa comparar `datetime` com fuso e sem fuso. Ordenar a
    lista crua estourava um `TypeError` que virava **500 no cartao de custo da
    tela do produto**, em qualquer produto com movimento E ultimo preco de
    fornecedor: 92 na base de trabalho.

    ⚠️ O defeito era ANTIGO e ficou mais provavel: a fusao passou a levar o
    `custo_referencia` (e o `custo_referencia_em` junto) para o principal, entao
    a linha de referencia aparece onde antes nao aparecia.

    ⚠️ **So a ORDEM usa isto.** O valor devolvido na resposta continua o
    original — normalizar o que a tela mostra trocaria uma data por um instante,
    e o historico passaria a exibir 00:00 onde so se sabia o dia.
    """
    if quando is None:
        return None
    if isinstance(quando, datetime):
        # Sem fuso, para conviver com as datas puras convertidas abaixo.
        return quando.replace(tzinfo=None)
    return datetime(quando.year, quando.month, quando.day)


def custo_provisorio_da_ficha(cur, id_produto: int, id_unidade: int | None = None) -> dict | None:
    """O custo TEÓRICO da ficha deste produto — o que ele vai custar ao ser feito.

    🔑 **Pedido do dono (13/09/2026):** *"caso a ficha não tenha sido produzida, a
    ficha está sem custo, levar este custo provisório para a tela do cadastro de
    produto"*. Produto produzido só ganha custo médio quando uma produção entra no
    razão: antes disso a cascata inteira responde "ninguém sabe quanto custa" —
    enquanto a receita, ali do lado, sabe somar os ingredientes.

    ⚠️ **É PROVISÓRIO e a resposta diz isso.** O custo de verdade é o que saiu do
    estoque na produção: ingrediente mais caro no dia faz o lote custar mais. Este
    é o que a ficha prevê com os preços de hoje — bom para conferir e para precificar
    antes de produzir, e nunca a mesma coisa que o apurado.

    ⚠️ **Incompleto vem MARCADO, não escondido.** Ficha com item sem preço soma só
    parte da receita: devolver esse número sem `completo: false` seria um custo
    barato demais com cara de apurado — exatamente o que faz o food cost sair bom
    sem ninguém desconfiar.

    ⚠️ **Não entra na cascata de `custo_do_insumo`**, de propósito: ali o número
    alimenta ficha de terceiros, CMV e margem, e um teórico entrando calado mudaria
    todos eles de uma vez. Aqui é para a TELA do produto, que é o que foi pedido.

    ⚠️ Prefere a ficha VIGENTE; sem ela, a mais recente — que é o rascunho de quem
    está montando a receita agora, e é justamente quem ainda não produziu nada.
    """
    cur.execute(
        """SELECT f.id, f.versao, f.status, f.rendimento_qtd, f.rendimento_um, f.porcoes,
                  f.porcao_qtd, p.um_estoque
             FROM fichas_tecnicas f JOIN produtos p ON p.id = f.id_produto
            WHERE f.id_produto = %s AND f.status <> 'ARQUIVADA'
            ORDER BY (f.status = 'HOMOLOGADA') DESC, f.versao DESC
            LIMIT 1""",
        (id_produto,),
    )
    ficha = cur.fetchone()
    if not ficha:
        return None
    calculo = custo_da_ficha(cur, ficha["id"], id_unidade=id_unidade)
    rendimento = dec(ficha["rendimento_qtd"]) or Decimal(1)
    total = dec(calculo["custo_total"])
    if total <= 0:
        return None
    porcoes = dec(ficha["porcoes"]) or Decimal(1)
    por_unidade = (total / rendimento).quantize(CASAS_CUSTO)
    por_porcao = (total / porcoes).quantize(CASAS_CUSTO)
    return {
        # 🔑 **O número que lidera é o da PORÇÃO** (13/09/2026, correção do dono:
        # *"o custo do produto de ficha técnica deveria ser o custo da porção, e
        # não o custo do kg/un rendida"*). É o que a casa usa para precificar: o
        # prato sai em fatia, não em quilo, e "R$ 2,40 por KG" não responde
        # "quanto custa a fatia que eu vendo".
        # ⚠️ **O por UNIDADE continua na resposta, e a tela o mostra junto**: ele é
        # o que casa com o estoque, que se move na unidade de estoque. Trocar um
        # pelo outro sem dizer faria o número da tela discordar do razão sem nada
        # explicando.
        # ⚠️ **`porcoes = 1` NÃO quer dizer "a porção é uma unidade": quer dizer
        # que a receita inteira é uma porção só.** Numa ficha que rende 10 KG em
        # uma porção, o "custo da porção" é o do LOTE — R$ 20,00 contra R$ 2,00 o
        # quilo. Liderar com ele mostraria o custo do lote embaixo de um rótulo de
        # unidade, que é pior que o número que esta correção veio consertar. Então
        # a porção só lidera quando ela EXISTE como divisão: mais de uma.
        # (Foi a suíte que pegou isto, com a bisnaga de 5 KG.)
        # 🔑 **O número que lidera é o MESMO que a venda congela**
        # (`custo_unitario_da_ficha`, 26/09/2026): o da porção quando há mais de
        # uma — o que o dono pediu em 13/09 —, e o da unidade do produto quando a
        # receita inteira é uma porção só. A tela e a venda nunca mais discordam.
        "custo": float(custo_unitario_da_ficha(cur, dict(ficha), total, ficha["um_estoque"])),
        "custo_por_porcao": float(por_porcao),
        "custo_por_unidade": float(por_unidade),
        "porcoes": float(porcoes),
        "porcao_qtd": float(dec(ficha["porcao_qtd"])) if ficha["porcao_qtd"] else None,
        "id_ficha": ficha["id"],
        "versao": ficha["versao"],
        "status": ficha["status"],
        "rendimento_qtd": float(rendimento),
        "rendimento_um": ficha["rendimento_um"],
        "custo_total": float(total),
        # O que falta para o número ser inteiro. Zero é o caso bom.
        "itens_sem_custo": calculo["itens_sem_custo"],
        "completo": bool(calculo["completo"]),
    }


def historico(cur, id_produto: int, id_unidade: int | None = None,
              limite: int = 60) -> dict:
    """O custo de agora e o que o mudou — na ordem em que aconteceu.

    Devolve `atual` (o resultado da MESMA cascata que a ficha usa, para os dois
    números nunca discordarem) e `linhas`, do mais recente para o mais antigo.

    ⚠️ Cada linha diz de QUAL fonte veio. Misturar o médio do razão com o preço
    do fornecedor e com a referência de fora, sem etiqueta, faria três coisas
    diferentes parecerem a mesma medida.
    """
    atual, origem = custo_do_insumo(cur, id_produto, id_unidade)

    linhas: list[dict] = []

    # ---- o razão: a única série de verdade -------------------------------
    # ⚠️ Só as linhas em que o médio MUDOU. Uma saída não muda o custo médio, e
    # listar todas transformaria o histórico de custo num extrato de estoque —
    # com o que interessa perdido no meio.
    cur.execute(
        """SELECT * FROM (
             SELECT m.id, m.data_movimento, m.criado_em, m.tipo, m.documento,
                    m.quantidade, m.custo_unitario, m.custo_medio_apos, m.saldo_apos,
                    m.custo_provisorio, l.nome AS local,
                    lag(m.custo_medio_apos) OVER (
                        PARTITION BY m.id_local ORDER BY m.id) AS antes
               FROM estoque_movimentos m
               LEFT JOIN locais_estoque l ON l.id = m.id_local
              WHERE m.id_produto = %(p)s
                AND (%(u)s::int IS NULL OR m.id_unidade = %(u)s)
           ) t
          WHERE t.custo_medio_apos IS NOT NULL
            AND (t.antes IS NULL OR t.antes <> t.custo_medio_apos)
          ORDER BY t.id DESC
          LIMIT %(n)s""",
        {"p": id_produto, "u": id_unidade, "n": limite},
    )
    for r in cur.fetchall():
        linhas.append({
            "fonte": "movimento",
            "quando": r["data_movimento"],
            "custo": float(r["custo_medio_apos"]),
            "custo_do_documento": (float(r["custo_unitario"])
                                   if r["custo_unitario"] is not None else None),
            "anterior": float(r["antes"]) if r["antes"] is not None else None,
            "quantidade": float(r["quantidade"]),
            "saldo_apos": float(r["saldo_apos"]) if r["saldo_apos"] is not None else None,
            "detalhe": r["tipo"].replace("_", " ").lower(),
            "documento": r["documento"],
            "local": r["local"],
            # ⚠️ Custo provisório é entrada sem nota lançada: o número vale, mas
            # muda quando a nota chegar. Esconder isso faria a linha parecer
            # definitiva.
            "provisorio": bool(r["custo_provisorio"]),
        })

    # ---- o fornecedor: valor corrente, sem série -------------------------
    cur.execute(
        """SELECT pf.ultimo_preco, pf.ultima_compra, pf.preferencial, f.nome AS fornecedor
             FROM produto_fornecedor pf
             JOIN fornecedores f ON f.id = pf.id_fornecedor
            WHERE pf.id_produto = %s AND pf.ultimo_preco IS NOT NULL
            ORDER BY pf.preferencial DESC, pf.ultima_compra DESC NULLS LAST""",
        (id_produto,),
    )
    for r in cur.fetchall():
        linhas.append({
            "fonte": "fornecedor",
            "quando": r["ultima_compra"],
            "custo": float(r["ultimo_preco"]),
            "detalhe": f"último preço de {r['fornecedor']}"
                       + (" (preferencial)" if r["preferencial"] else ""),
            "documento": None, "local": None, "provisorio": False,
            "anterior": None, "custo_do_documento": None,
            "quantidade": None, "saldo_apos": None,
        })

    # ---- a referência: valor corrente, sem série -------------------------
    cur.execute(
        """SELECT custo_referencia, custo_referencia_em, custo_referencia_origem
             FROM produtos WHERE id = %s AND custo_referencia IS NOT NULL""",
        (id_produto,),
    )
    r = cur.fetchone()
    if r:
        linhas.append({
            "fonte": "referencia",
            "quando": r["custo_referencia_em"],
            "custo": float(r["custo_referencia"]),
            "detalhe": ("informado à mão no cadastro"
                        if r["custo_referencia_origem"] == "MANUAL"
                        else f"trazido de {r['custo_referencia_origem'] or 'fora'}"),
            "documento": None, "local": None, "provisorio": False,
            "anterior": None, "custo_do_documento": None,
            "quantidade": None, "saldo_apos": None,
        })

    # ⚠️ Data nula vai para o FIM, não para o começo: `ultima_compra` pode estar
    # em branco num vínculo antigo, e `None` primeiro poria o registro mais
    # obscuro no topo do histórico.
    linhas.sort(key=lambda x: (x["quando"] is not None, _ordenavel(x["quando"])),
                reverse=True)

    return {
        "atual": float(atual) if atual is not None else None,
        "origem": origem,
        # ⚠️ "Vindo de fora" seria mentira para o custo que alguém digitou no
        # cadastro: a origem é a mesma (o último degrau), a frase não.
        "origem_texto": ("custo informado à mão no cadastro"
                         if origem == "referencia" and r
                         and r["custo_referencia_origem"] == "MANUAL"
                         else _ORIGEM_EM_PORTUGUES.get(origem, origem)),
        "informado_a_mao": bool(r and r["custo_referencia_origem"] == "MANUAL"),
        # O número digitado, mesmo quando outro degrau responde na frente dele: a
        # tela precisa mostrar o que está guardado para quem for corrigir.
        "custo_informado": float(r["custo_referencia"]) if r else None,
        # 🔑 **O que a FICHA prevê, quando ninguém mais sabe** (13/09/2026, pedido
        # do dono). Só quando a cascata não respondeu: com custo apurado, oferecer
        # um teórico ao lado seria dar dois números para a mesma pergunta.
        "provisorio": (custo_provisorio_da_ficha(cur, id_produto, id_unidade)
                       if atual is None else None),
        "linhas": linhas,
    }


def custo_previsto(cur, itens: list[dict], rendimento_qtd, rendimento_um: str | None,
                   porcoes, id_unidade: int | None = None) -> dict:
    """O custo de uma ficha que ainda NÃO foi gravada — o que está na tela.

    🔑 **Pedido do dono (15/09/2026):** *"na ficha técnica, ao ir preenchendo os
    dados dos insumos, os valores demonstrados poderiam já ir ajustando na
    tela"*. Até aqui o custo só aparecia depois de salvar: quem montava uma
    receita ia escrevendo no escuro e só via o resultado no fim — e, se o número
    saísse errado, tinha de descobrir qual linha o causou.

    ⚠️ **É a MESMA conta da ficha gravada** (`_custos_das_linhas`), e por isso
    não pode divergir dela. O que muda é de onde vêm as linhas: aqui elas chegam
    da tela, com os ids que a pessoa já escolheu.

    ⚠️ **Não grava nada**, nem toca em `ficha_itens`. É uma pergunta.
    """
    ums = _carregar_ums(cur)
    linhas = []
    for i in itens:
        id_insumo = i.get("id_insumo")
        id_subficha = i.get("id_subficha")
        linha = {
            "id": None,
            "id_insumo": id_insumo,
            "id_subficha": id_subficha,
            "qtd_bruta": dec(i.get("qtd_bruta") or 0),
            "qtd_liquida": (dec(i["qtd_liquida"])
                            if i.get("qtd_liquida") not in (None, "") else None),
            "um": (i.get("um") or "").strip().upper() or None,
            "fator_correcao": dec(i.get("fator_correcao") or 1),
            "fator_coccao": dec(i.get("fator_coccao") or 1),
            "observacao": i.get("observacao"),
            "ordem": i.get("ordem"),
            "insumo": None, "um_estoque": None, "codigo": None,
            "subficha_nome": None, "sub_rendimento": None, "sub_rendimento_um": None,
        }
        # ⚠️ Os dados do insumo vêm do BANCO, não da tela: nome, unidade de
        # estoque e código são do cadastro, e aceitar a versão do navegador
        # abriria a porta para calcular sobre um produto que não é aquele.
        if id_insumo:
            cur.execute(
                "SELECT nome, um_estoque, codigo FROM produtos WHERE id = %s", (id_insumo,))
            p = cur.fetchone()
            if p:
                linha.update({"insumo": p["nome"], "um_estoque": p["um_estoque"],
                              "codigo": p["codigo"]})
        elif id_subficha:
            cur.execute(
                """SELECT sf.rendimento_qtd, sf.rendimento_um, sp.nome
                     FROM fichas_tecnicas sf
                     JOIN produtos sp ON sp.id = sf.id_produto
                    WHERE sf.id = %s""",
                (id_subficha,),
            )
            sf = cur.fetchone()
            if sf:
                linha.update({"subficha_nome": sf["nome"],
                              "sub_rendimento": sf["rendimento_qtd"],
                              "sub_rendimento_um": sf["rendimento_um"]})
        linhas.append(linha)

    itens_calculados, total, sem_custo, provisorios = _custos_das_linhas(
        cur, linhas, ums, id_unidade, set(), 0)

    # ⚠️ Zero vira UM nas divisões, como na ficha gravada: a receita em rascunho
    # tem rendimento vazio quase o tempo todo, e uma divisão por zero na tela
    # apagaria o custo enquanto a pessoa digita.
    p_qtd = dec(porcoes) or Decimal(1)
    r_qtd = dec(rendimento_qtd) or Decimal(1)
    return {
        "custo_total": total.quantize(CASAS_CUSTO),
        "custo_por_porcao": (total / p_qtd).quantize(CASAS_CUSTO),
        "custo_por_unidade_rendimento": (total / r_qtd).quantize(CASAS_CUSTO),
        "itens": itens_calculados,
        "itens_sem_custo": sem_custo,
        "itens_provisorios": provisorios,
        "completo": sem_custo == 0 and bool(itens_calculados),
        "rendimento_um": (rendimento_um or "").strip().upper() or None,
    }
