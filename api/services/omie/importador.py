"""Importador de notas de entrada: do Omie até o razão de estoque.

O caminho, e o que cada passo garante:

    ListarRecebimentos ─▶ notas_entrada   chave da NF-e única: reimportar não duplica
                  ─▶ CONCILIAÇÃO          item da nota encontra (ou não) o produto daqui
                  ─▶ CONVERSÃO            unidade da nota (CX) → unidade de estoque (KG)
                  ─▶ RATEIO               frete, desconto e IPI/ST diluídos por valor
                  ─▶ ENTRADA_NF           uma por item, pelo motor de custo médio

**Item sem produto não entra no estoque.** A nota fica conciliada pela metade e
aparece na fila de pendências — importar errado é pior que não importar.
"""

import json
import relogio
import unicodedata
from datetime import date, datetime, timedelta
from decimal import Decimal
from difflib import SequenceMatcher

from fastapi import HTTPException

from services import estoque as motor
from services import custos
from services.custos import CASAS_CUSTO, dec
from services import unidade_apelidos
from services.omie import mapeadores
from services.omie import vinculo
from services.omie.cliente import DIALETO_HUNGARO, DIALETO_POSICAO, ClienteOmie, ErroOmie

SISTEMA = "OMIE"


# ---------------------------------------------------------------- utilidades


def _normalizar(texto: str) -> str:
    sem_acento = "".join(
        c for c in unicodedata.normalize("NFD", texto or "") if unicodedata.category(c) != "Mn"
    )
    return " ".join(sem_acento.lower().split())


def _semelhanca(a: str, b: str) -> float:
    return SequenceMatcher(None, _normalizar(a), _normalizar(b)).ratio() * 100


def _ums(cur) -> dict:
    cur.execute("SELECT sigla, grandeza, fator_base FROM unidades_medida")
    return {r["sigla"]: dict(r) for r in cur.fetchall()}


def _registrar(cur, servico: str, chamada: str, status: str, registros: int = 0,
               mensagem: str | None = None, modo: str = "simulado", pagina: int | None = None):
    cur.execute(
        """INSERT INTO sync_log (servico, chamada, pagina, registros, status, mensagem, modo,
                                 terminado_em)
           VALUES (%s, %s, %s, %s, %s, %s, %s, now())""",
        (servico, chamada, pagina, registros, status, mensagem, modo),
    )


# ---------------------------------------------------------------- conciliação


def conciliar_item(cur, item: dict, id_fornecedor: int | None,
                   sugerir: bool = True) -> tuple[int | None, int | None, float | None, str]:
    """A cascata do de-para. Devolve (id_produto, sugestão, score, como).

    Só os três primeiros níveis vinculam sozinhos. Semelhança de texto **sugere**:
    "FILÉ FRANGO CONG" e "FILE FRANGO RESF" são parecidos e não são a mesma coisa,
    e errar aqui contamina o custo de dois produtos ao mesmo tempo.
    """
    codigo = item.get("codigo_fornecedor")
    ean = item.get("codigo_barras")

    # 1. vínculo que alguém já confirmou — PARA ESTE FORNECEDOR.
    # 🔑 **O código da linha da nota (`cCodigo`) é o código do produto NO
    # FORNECEDOR, e só é único dentro dele** (caso real de 14/09/2026: o ABACATE
    # de um fornecedor e o MORANGO de outro, os dois com código 1). Perguntar só
    # pelo código casava o MORANGO com o ABACATE, e a nota conciliada assim
    # levava a mercadoria errada para o razão. A migração 067 pôs o fornecedor
    # na chave; aqui ele entra na pergunta.
    #
    # ⚠️ **Sem recorrer à linha de fornecedor NULO quando se sabe quem é.**
    # Aceitar o nulo como reserva traria de volta exatamente a colisão que isto
    # conserta — seria o mesmo código global com outro nome. Não achando, a
    # cascata segue para os degraus 2 a 5, todos eles seguros (id do Omie, EAN,
    # `produto_fornecedor` já filtrado por fornecedor) e, no fim, para PENDENTE.
    # ⚠️ **E cair em pendente é a troca certa**: pendente aparece na conferência,
    # casamento errado não aparece em lugar nenhum até o CMV do mês.
    if codigo:
        cur.execute(
            """SELECT id_produto FROM codigos_externos
                WHERE sistema = %s AND codigo = %s
                  AND coalesce(id_fornecedor, 0) = coalesce(%s, 0)""",
            (SISTEMA, codigo, id_fornecedor),
        )
        achado = cur.fetchone()
        if achado:
            return achado["id_produto"], None, 100.0, "vinculo"

    # 2. identidade do produto no próprio Omie. O item do recebimento traz o
    # `nIdProduto`, e o catálogo importado guardou esse mesmo número em
    # `codigo_omie`: é o de-para que o Omie já fez, e não depende de EAN nem de
    # texto. Quem importou o catálogo antes das notas encontra tudo por aqui.
    # 🔑 **A coluna, e depois os APELIDOS** (`vinculo.por_codigo_omie`). Um
    # produto da casa pode ser vários lá — o catálogo cria um cadastro por
    # código, e o ABACATE aparece uma vez por fornecedor. Ao juntá-los, o código
    # do absorvido vira apelido; sem este passo, a próxima nota que o trouxesse
    # não acharia o principal e o duplicado renasceria.
    if item.get("codigo_omie"):
        achado = vinculo.por_codigo_omie(cur, item["codigo_omie"])
        if achado:
            return achado, None, 100.0, "codigo_omie"

    # 3. EAN — chave natural, não depende de quem digitou.
    # 🔑 **A coluna, e depois os APELIDOS** (`vinculo.por_ean`) — a mesma forma
    # do código do Omie logo acima, e pela mesma razão: fundir dois cadastros
    # com EANs diferentes deixava o do absorvido preso ao cadastro arquivado, e
    # a nota seguinte com aquele código recriava o duplicado.
    if ean:
        achado = vinculo.por_ean(cur, ean)
        if achado:
            return achado, None, 100.0, "ean"

    # 4. código no fornecedor — resolve hortifrúti e distribuidor sem EAN.
    # Só produto ativo, como no EAN: produto desativado guarda saldo e razão, mas
    # amarrar nota nova nele o ressuscitaria na compra sem ninguém ter decidido.
    if codigo and id_fornecedor:
        cur.execute(
            """SELECT pf.id_produto FROM produto_fornecedor pf
                JOIN produtos p ON p.id = pf.id_produto AND p.ativo
                WHERE pf.id_fornecedor = %s AND lower(pf.codigo_no_fornecedor) = lower(%s)""",
            (id_fornecedor, codigo),
        )
        achado = cur.fetchone()
        if achado:
            return achado["id_produto"], None, 100.0, "fornecedor"

    # 5. semelhança de descrição (+ NCM igual) → só sugestão
    # ⚠️ **`sugerir=False` para aqui** (09/10/2026): é o passo CARO — compara o texto
    # do item com até dois mil nomes — e não vincula nada, só sugere. A religação
    # automática de toda busca quer os quatro degraus exatos acima; a sugestão já
    # foi calculada quando a nota entrou, e refazê-la a cada hora para os mesmos
    # itens custava dois segundos por busca na base local.
    if not sugerir:
        return None, None, None, "pendente"
    descricao = item.get("descricao_fornecedor") or ""
    cur.execute(
        "SELECT id, nome, ncm FROM produtos WHERE ativo AND controla_estoque LIMIT 2000"
    )
    melhor, melhor_score = None, 0.0
    for p in cur.fetchall():
        score = _semelhanca(descricao, p["nome"])
        if item.get("ncm") and p["ncm"] and item["ncm"] == p["ncm"]:
            score = min(99.0, score + 10)
        if score > melhor_score:
            melhor, melhor_score = p["id"], score
    if melhor and melhor_score >= 55:
        return None, melhor, round(melhor_score, 2), "sugestao"

    return None, None, None, "pendente"


def fator_do_item_para_tela(cur, id_produto: int, id_fornecedor: int | None,
                            codigo: str | None, um_nota: str | None = None,
                            item_codigo_omie: str | None = None):
    """O MESMO fator que o lançamento usaria, para a tela poder conferir antes.

    ⚠️ **Delega, não repete.** Uma segunda versão da cascata aqui divergiria da
    de verdade no primeiro degrau novo — e a tela passaria a dizer que confere
    uma coisa enquanto o razão faz outra, que é pior do que não conferir.
    """
    return _fator_do_item(cur, id_produto, id_fornecedor, codigo, um_nota, item_codigo_omie)


def _fator_do_item(cur, id_produto: int, id_fornecedor: int | None, codigo: str | None,
                   um_nota: str | None = None, item_codigo_omie: str | None = None) -> Decimal:
    """Quantas unidades de estoque vêm em uma unidade da nota.

    A ordem é da resposta mais específica para a mais genérica:

    1. **de-para confirmado** — alguém disse que este código deste fornecedor é
       este produto, com este fator. Ninguém sabe mais que quem confirmou.
    1b. **a conversão dita para o produto do Omie** — o degrau que faz o caso do
       açúcar de confeiteiro funcionar: o fornecedor manda o pacote de 1 kg e o
       de 500 g como produtos DIFERENTES, os dois são fundidos num só aqui, e o
       que sobra do absorvido é o apelido em `OMIE_PRODUTO`. Sem ele não há
       como dizer que aquele código vale meio quilo.
    2. **a unidade da nota no cadastro do produto** — a caixa desta água tem 12.
       Vem antes do fator do fornecedor porque casa pela UNIDADE: o fornecedor
       pode ter mudado de embalagem, e o número dele ficou para trás.
    3. **fator do fornecedor** — a embalagem que aquele fornecedor costuma
       mandar, sem dizer em que unidade.
    4. **fator de compra do produto** — o padrão antigo, de quando havia um só.
    """
    # ⚠️ **Fator 1 não é resposta, é a falta dela.** Tanto `codigos_externos`
    # quanto `produto_fornecedor` nascem com fator 1 por padrão — e o
    # lançamento da nota CRIA a linha de `produto_fornecedor` só para guardar o
    # último preço. Aceitar esse 1 como informação faz o vínculo recém-criado
    # encobrir o `fator_compra` do produto: o azeite de 5 L entrou certo na
    # primeira nota e virou 1 L na segunda, sem nada mudar no cadastro.
    # Quem quer dizer "um por um" não precisa dizer nada: 1 já é o resultado.
    # ⚠️ **E aqui o fornecedor entra pela MESMA razão da conciliação** (migração
    # 067): sem ele, a caixa de 12 que um fornecedor manda no código 1 decidia a
    # conversão do produto que OUTRO fornecedor manda no código 1. O produto até
    # podia estar certo — a quantidade não estava, e o custo unitário saía
    # dividido pelo fator do estranho.
    if codigo:
        cur.execute(
            """SELECT fator, fator_confirmado FROM codigos_externos
                WHERE sistema = %s AND codigo = %s
                  AND coalesce(id_fornecedor, 0) = coalesce(%s, 0)""",
            (SISTEMA, codigo, id_fornecedor),
        )
        linha = cur.fetchone()
        # 🔑 **`fator_confirmado` faz o 1 valer** (migração 054). O caso do
        # açúcar de confeiteiro: o fornecedor manda o pacote de 1 kg e o de
        # 500 g como produtos diferentes, e aqui os dois são o mesmo. Feita a
        # fusão, o código do de 500 g vira apelido e a nota dele entrava como
        # 1 kg por unidade — o estoque dobrava calado. Quem digita a conversão
        # na tela do produto marca esta coluna, e aí o número vale seja ele qual
        # for; o 1 AUTOMÁTICO da coluna continua sendo ignorado, pela razão de
        # sempre.
        if linha and dec(linha["fator"]) > 0 and (
                linha["fator_confirmado"] or dec(linha["fator"]) != 1):
            return dec(linha["fator"])
    # 🔑 **O identificador do produto NO OMIE, quando a conversão foi dita**
    # (04/09/2026, o caso do açúcar de confeiteiro). O passo acima olha o código
    # do FORNECEDOR, que só existe quando alguém vinculou um item com
    # "aprender". Depois de uma FUSÃO não há linha dessas: o que sobra é o
    # apelido em `OMIE_PRODUTO`, e sem este degrau o pacote de 500 g fundido no
    # de 1 kg entrava como 1 kg por unidade — o estoque dobrava, calado.
    # ⚠️ **Só com a conversão CONFIRMADA.** Estes apelidos nascem em massa na
    # fusão, todos com fator 1; aceitá-los sem a marca faria cada fusão
    # encobrir o `fator_compra` do produto, que é exatamente o defeito que a
    # regra do "fator 1 não é resposta" existe para impedir.
    if item_codigo_omie:
        cur.execute(
            """SELECT fator FROM codigos_externos
                WHERE sistema = %s AND codigo = %s AND id_produto = %s
                  AND fator_confirmado AND fator > 0""",
            (vinculo.SISTEMA_PRODUTO, str(item_codigo_omie), id_produto),
        )
        linha = cur.fetchone()
        if linha:
            return dec(linha["fator"])

    da_embalagem = custos.fator_de_embalagem(cur, id_produto, um_nota)
    if da_embalagem:
        return da_embalagem
    if id_fornecedor:
        cur.execute(
            """SELECT fator FROM produto_fornecedor
                WHERE id_produto = %s AND id_fornecedor = %s""",
            (id_produto, id_fornecedor),
        )
        linha = cur.fetchone()
        if linha and dec(linha["fator"]) > 0 and dec(linha["fator"]) != 1:
            return dec(linha["fator"])
    cur.execute("SELECT fator_compra FROM produtos WHERE id = %s", (id_produto,))
    linha = cur.fetchone()
    return dec(linha["fator_compra"]) if linha and dec(linha["fator_compra"]) > 0 else Decimal(1)


def calcular_nota(cur, id_nota: int) -> dict:
    """Rateia frete/desconto/outros e calcula o custo de aquisição de cada item.

    **Custo de aquisição ≠ valor unitário da nota**: caixa de 12 a R$ 60 com R$ 6
    de frete dá R$ 5,50 por unidade, não R$ 5,00.
    """
    cur.execute(
        """SELECT id_fornecedor, valor_frete, valor_desconto, valor_outros
             FROM notas_entrada WHERE id = %s""",
        (id_nota,),
    )
    nota = cur.fetchone()
    if not nota:
        raise HTTPException(status_code=404, detail="Nota não encontrada")

    cur.execute(
        """SELECT id, quantidade, valor_unitario, valor_total, valor_desconto,
                  valor_acrescimo, um_nota, id_produto, codigo_fornecedor,
                  -- O identificador do produto no Omie: e por ele que a
                  -- conversao dita na tela do produto encontra a embalagem.
                  codigo_omie,
                  frete_informado, outros_informado
             FROM nota_itens WHERE id_nota = %s ORDER BY seq""",
        (id_nota,),
    )
    itens = [dict(r) for r in cur.fetchall()]
    if not itens:
        return {"itens": 0}

    base = sum(dec(i["valor_total"]) or dec(i["quantidade"]) * dec(i["valor_unitario"])
               for i in itens) or Decimal(1)
    frete, desconto_nota, outros = (dec(nota["valor_frete"]), dec(nota["valor_desconto"]),
                                    dec(nota["valor_outros"]))
    ums = _ums(cur)
    pendentes = 0

    for item in itens:
        bruto = dec(item["valor_total"]) or dec(item["quantidade"]) * dec(item["valor_unitario"])
        peso = bruto / base
        # O XML da NF-e costuma trazer frete e IPI/ST **já rateados pelo
        # emitente**, item a item. Quando vieram, valem: são o rateio de quem
        # emitiu a nota, e refazê-lo por valor daria outro número.
        frete_item = (dec(item["frete_informado"]) if item["frete_informado"] is not None
                      else (frete * peso).quantize(Decimal("0.01")))
        outros_item = (dec(item["outros_informado"]) if item["outros_informado"] is not None
                       else (outros * peso).quantize(Decimal("0.01")))
        desconto_item = dec(item["valor_desconto"]) + (desconto_nota * peso).quantize(
            Decimal("0.01")
        )
        # Acréscimo do item: taxa de entrega, embalagem cobrada à parte. Entra
        # no custo como o frete entra — encarece o que chega na prateleira.
        acrescimo_item = dec(item.get("valor_acrescimo"))

        convertida, custo_unitario, variacao = None, None, None
        if item["id_produto"]:
            cur.execute("SELECT um_estoque FROM produtos WHERE id = %s", (item["id_produto"],))
            um_estoque = cur.fetchone()["um_estoque"]
            # 🔑 **O de-para das unidades entra AQUI, num lugar só** (09/09/2026,
            # decisão do dono: *"conforme as unidades vão chegando pelas notas
            # podemos ir vinculando ou cadastrando"*). O fornecedor escreve
            # "UNID", "CX." ou "PT", e sem tradução nada disso casa com o
            # cadastro: a conversão não achava caminho e a quantidade entrava
            # 1:1 — dez BJ de um produto contado em KG viravam dez quilos.
            # ⚠️ **Resolvido uma vez e usado nos TRÊS lugares** abaixo (o fator
            # do item, a comparação com a unidade de estoque e a conversão por
            # grandeza). Traduzir em um só faria a nota casar a embalagem e
            # errar a comparação, ou o contrário.
            # ⚠️ **Sem tradução, fica como veio.** Unidade desconhecida segue o
            # caminho de sempre — a nota não para por falta de uma linha de
            # cadastro —, e aparece na fila de `unidade_apelidos.pendentes`.
            # ⚠️ O texto CRU continua gravado em `nota_itens.um_nota`: ele é o
            # que o fornecedor mandou, e é por ele que a fila reconhece o caso.
            um = unidade_apelidos.resolver(cur, item["um_nota"]) or item["um_nota"]
            fator = _fator_do_item(cur, item["id_produto"], nota["id_fornecedor"],
                                   item["codigo_fornecedor"], um,
                                   # 🔑 Sem este argumento o degrau da conversão
                                   # ditada na tela nunca é consultado, e o
                                   # pacote de 500 g fundido entra como 1 kg.
                                   item.get("codigo_omie"))
            # A quantidade da nota vira quantidade de estoque por um de dois
            # caminhos, e a ORDEM importa: CX e UN são as duas "unidade" com
            # fator 1, então a conversão de grandeza diria que 4 CX = 4 UN e
            # engoliria a caixa de 12. O fator da embalagem vem primeiro.
            qtd_nota = dec(item["quantidade"])
            if um and um_estoque and um == um_estoque:
                convertida = qtd_nota
            elif fator and fator != 1:
                convertida = qtd_nota * fator
            else:
                direta, _como = custos.converter_para_estoque(
                    cur, qtd_nota, item["id_produto"], um, um_estoque, ums)
                # Aqui a nota NÃO para: o item já está vinculado a um produto, e
                # 1:1 com a unidade da nota à vista na tela é melhor que recusar
                # o lançamento inteiro por falta de uma linha de cadastro.
                convertida = direta if direta is not None else qtd_nota

            liquido = bruto - desconto_item + acrescimo_item + frete_item + outros_item
            if convertida and convertida > 0:
                custo_unitario = (liquido / convertida).quantize(CASAS_CUSTO)

                cur.execute(
                    """SELECT custo_unitario FROM estoque_movimentos
                        WHERE id_produto = %s AND tipo IN ('ENTRADA_NF', 'ENTRADA_MANUAL')
                        ORDER BY id DESC LIMIT 1""",
                    (item["id_produto"],),
                )
                ultimo = cur.fetchone()
                if ultimo and dec(ultimo["custo_unitario"]) > 0:
                    anterior = dec(ultimo["custo_unitario"])
                    variacao = ((custo_unitario - anterior) / anterior * 100).quantize(
                        Decimal("0.01")
                    )
        else:
            pendentes += 1

        cur.execute(
            """UPDATE nota_itens
                  SET valor_frete_rateado = %s, valor_outros_rateado = %s,
                      quantidade_convertida = %s, custo_aquisicao_unitario = %s,
                      variacao_preco_pct = %s
                WHERE id = %s""",
            (frete_item, outros_item, convertida, custo_unitario, variacao, item["id"]),
        )

    # ⚠️ **A CANCELADA não é ressuscitada pelo recálculo** (09/10/2026). Esta conta
    # roda em toda religação e em toda correção de cadastro, e devolvia a nota para
    # IMPORTADA/CONCILIADA — de volta à fila de onde o cancelamento a tirou.
    # 🔑 **A RECEBIDA continua recebida** (168, 26/11/2026): conciliada de novo, a
    # nota que alguém marcou como recebida volta a RECEBIDA, não a CONCILIADA.
    # Com item pendente ela é IMPORTADA como qualquer outra — o recebimento fica
    # guardado nas colunas e reaparece quando o item for resolvido.
    cur.execute(
        """UPDATE notas_entrada
              SET status = CASE WHEN %s THEN 'IMPORTADA'
                                WHEN recebido_por IS NOT NULL THEN 'RECEBIDA'
                                ELSE 'CONCILIADA' END
            WHERE id = %s AND status NOT IN ('LANCADA', 'CANCELADA', 'NAO_ENCONTRADA')""",
        (bool(pendentes), id_nota),
    )
    return {"itens": len(itens), "pendentes": pendentes}


def vincular_item(cur, id_item: int, id_produto: int, fator: float | None = None,
                  id_usuario: int | None = None, aprender: bool = True) -> dict:
    """Liga o item ao produto e **ensina o sistema**: da próxima vez entra sozinho.

    🔑 **Serve também para TROCAR o produto de um item já vinculado** (pedido do
    dono, 14/09/2026: *"gostaria de ter uma opção para alterar o produto na nota
    na hora do recebimento, isto já deixaria tudo certo os produtos e estoque na
    nossa base"*). O caso é a nota que chegou casada no produto ERRADO — e
    consertar antes de lançar é justamente o que impede o erro de virar razão.

    ⚠️ **Só enquanto a nota está aberta.** Depois de lançada, os movimentos já
    estão no razão, que é append-only: repontar só a linha da nota faria o
    documento discordar do lançamento. Aí o caminho é estornar. Quem barra é o
    router, que conhece o status.
    """
    cur.execute(
        """SELECT ni.id_nota, ni.id_produto, ni.codigo_fornecedor, ni.descricao_fornecedor,
                  n.id_fornecedor
             FROM nota_itens ni JOIN notas_entrada n ON n.id = ni.id_nota
            WHERE ni.id = %s""",
        (id_item,),
    )
    item = cur.fetchone()
    if not item:
        raise HTTPException(status_code=404, detail="Item não encontrado")
    anterior = item["id_produto"]

    # 🔑 `so_nesta_nota` (migração 132, pedido do dono de 23/10/2026): sem aprender,
    # o item LEMBRA que a escolha foi só dele — é o que impede o "vincular
    # fornecedores" de transformá-la em código do fornecedor depois.
    cur.execute(
        """UPDATE nota_itens SET id_produto = %s, ignorado = false, so_nesta_nota = %s
            WHERE id = %s""",
        (id_produto, not aprender, id_item),
    )

    if aprender and item["codigo_fornecedor"]:
        # ⚠️ **O conflito é por (sistema, código, FORNECEDOR)** desde a migração
        # 067. Com a chave antiga, corrigir o MORANGO do fornecedor B
        # SOBRESCREVIA o ABACATE do fornecedor A, que tinha o mesmo código 1 —
        # a correção de um quebrava o outro, e o vai-e-vem não terminava.
        cur.execute(
            """INSERT INTO codigos_externos (sistema, codigo, id_produto, descricao_externa,
                                             fator, id_fornecedor, origem_vinculo, confirmado_por)
               VALUES (%s, %s, %s, %s, %s, %s, 'MANUAL', %s)
               ON CONFLICT (sistema, codigo, coalesce(id_fornecedor, 0)) DO UPDATE
                   SET id_produto = EXCLUDED.id_produto, fator = EXCLUDED.fator,
                       descricao_externa = EXCLUDED.descricao_externa,
                       confirmado_por = EXCLUDED.confirmado_por, confirmado_em = now()""",
            (SISTEMA, item["codigo_fornecedor"], id_produto, item["descricao_fornecedor"],
             fator or 1, item["id_fornecedor"], id_usuario),
        )
    return calcular_nota(cur, item["id_nota"]) | {"id_produto_anterior": anterior}


def vincular_fornecedores(cur, id_unidade: int) -> dict:
    """Cria o vínculo produto × fornecedor a partir das notas que já entraram.

    ⚠️ **O catálogo do Omie não diz quem fornece o quê** — o `ListarProdutos`
    devolve o produto, não a origem dele. Quem sabe isso é a NOTA: se o item do
    açúcar veio numa nota da distribuidora, a distribuidora fornece açúcar. É a
    mesma informação, vinda de onde ela de fato existe.

    Até aqui o vínculo só nascia no **lançamento** da nota, para guardar o
    último preço. Numa base real isso deixou 120 pares de fora: 227 produtos já
    tinham aparecido em nota com fornecedor e só 107 tinham vínculo — o resto
    eram notas importadas e ainda não lançadas, que é o estado normal de quem
    acabou de sincronizar.

    ⚠️ **Preço só de nota LANÇADA.** `custo_aquisicao_unitario` é calculado no
    lançamento (frete rateado, desconto abatido, convertido para a unidade de
    estoque); numa nota pendente ele ainda não existe. Gravar o valor bruto da
    linha ali poria na reserva de custo um número que não é custo — e a ficha
    de um insumo sem saldo passaria a mentir.

    ⚠️ **Não sobrescreve.** Vínculo que já existe fica como está: o preço dele
    veio de um lançamento de verdade, e o código no fornecedor pode ter sido
    corrigido à mão.
    """
    cur.execute(
        """
        WITH pares AS (
            SELECT ni.id_produto, n.id_fornecedor,
                   -- O código do produto NO fornecedor: é o nível 3 da cascata
                   -- de conciliação, o que resolve hortifrúti e distribuidor
                   -- sem EAN na próxima nota que chegar.
                   -- ⚠️ Menos o da troca "só nesta nota" (migração 132): o par
                   -- produto × fornecedor continua verdade, mas o CÓDIGO dela não
                   -- ensina nada — senão viraria o degrau 4 da conciliação.
                   (array_agg(ni.codigo_fornecedor ORDER BY n.id DESC)
                        FILTER (WHERE ni.codigo_fornecedor IS NOT NULL
                                  AND NOT ni.so_nesta_nota))[1] AS codigo,
                   max(coalesce(n.data_entrada, n.data_emissao))
                       FILTER (WHERE n.status = 'LANCADA') AS ultima_compra
              FROM nota_itens ni
              JOIN notas_entrada n ON n.id = ni.id_nota
             WHERE n.id_unidade = %s
               AND ni.id_produto IS NOT NULL AND n.id_fornecedor IS NOT NULL
               AND n.status NOT IN ('CANCELADA', 'NAO_ENCONTRADA')
             GROUP BY ni.id_produto, n.id_fornecedor
        )
        INSERT INTO produto_fornecedor (id_produto, id_fornecedor, codigo_no_fornecedor,
                                        ultima_compra)
        SELECT id_produto, id_fornecedor, codigo, ultima_compra FROM pares
        ON CONFLICT (id_produto, id_fornecedor) DO NOTHING
        """,
        (id_unidade,),
    )
    criados = cur.rowcount

    # Quantos produtos passaram a ter ao menos um fornecedor conhecido — é o
    # número que interessa a quem vai cotar, não a contagem de linhas.
    cur.execute(
        """SELECT count(DISTINCT pf.id_produto) AS produtos,
                  count(DISTINCT pf.id_fornecedor) AS fornecedores
             FROM produto_fornecedor pf"""
    )
    r = cur.fetchone()
    return {"vinculos_criados": criados, "produtos_com_fornecedor": r["produtos"],
            "fornecedores": r["fornecedores"]}


def reconciliar(cur, id_unidade: int, id_nota: int | None = None,
                so_as_mexidas: bool = False) -> dict:
    """Passa a cascata de novo nos itens que ficaram sem produto.

    Existe por causa da ordem em que as coisas acontecem de verdade: é a NOTA
    que revela quais insumos a casa compra, então quase sempre as notas entram
    antes de o cadastro estar pronto. Sem isto, cada item que não encontrou
    produto no dia da importação ficaria pendente para sempre — numa conta real,
    109 de 114 itens passaram a encontrar produto assim que o catálogo do Omie
    chegou, e vinculá-los na mão seria trabalho de um dia inteiro.

    ⚠️ **Nota já lançada não se mexe**: os movimentos dela estão no razão, e
    trocar o produto do item faria a tela contar uma história diferente do que
    o estoque registrou. Item que alguém marcou como ignorado também fica —
    é decisão tomada, não pendência.
    """
    onde = "AND i.id_nota = %s" if id_nota else ""
    parametros = [id_unidade] + ([id_nota] if id_nota else [])
    cur.execute(
        f"""SELECT i.id, i.id_nota, i.codigo_fornecedor, i.codigo_omie, i.codigo_barras,
                   i.ncm, i.descricao_fornecedor, n.id_fornecedor
              FROM nota_itens i
              JOIN notas_entrada n ON n.id = i.id_nota
             WHERE n.id_unidade = %s
               AND n.status NOT IN ('LANCADA', 'CANCELADA', 'NAO_ENCONTRADA')
               AND i.id_produto IS NULL AND NOT i.ignorado {onde}
             ORDER BY i.id_nota, i.seq""",
        parametros,
    )
    pendentes = [dict(r) for r in cur.fetchall()]

    vinculados, sugeridos, notas_mexidas = 0, 0, set()
    for item in pendentes:
        achado, sugestao, score, _como = conciliar_item(cur, item, item["id_fornecedor"],
                                                        sugerir=not so_as_mexidas)
        if not achado and not sugestao:
            continue
        cur.execute(
            "UPDATE nota_itens SET id_produto = %s, sugestao_produto = %s, sugestao_score = %s"
            " WHERE id = %s",
            (achado, sugestao, score, item["id"]),
        )
        vinculados += 1 if achado else 0
        sugeridos += 1 if (sugestao and not achado) else 0
        notas_mexidas.add(item["id_nota"])

    # ⚠️ Recalcula TODAS as notas ainda não lançadas, não só as que ganharam
    # vínculo agora. O custo de aquisição e a quantidade convertida ficam
    # gravados no item desde a importação — e o que muda entre uma coisa e
    # outra costuma ser o CADASTRO: alguém definiu a unidade de estoque que
    # faltava, ou o fator da embalagem. Sem passar tudo a limpo, a tela
    # continuaria mostrando o número velho até o lançamento, que recalcula.
    # A conta é barata e o conjunto é pequeno: nota lançada não entra.
    # 🔑 **`so_as_mexidas` é o modo da BUSCA automática** (09/10/2026). Passar tudo a
    # limpo é certo para o botão, que alguém aperta depois de arrumar o cadastro;
    # rodando a cada busca de notas, recalculava centenas de notas abertas para
    # religar três itens — e a busca pela tela passou de instantânea a segundos.
    # Ali só se refaz a conta das notas que GANHARAM vínculo agora.
    if so_as_mexidas:
        recalculadas = sorted(notas_mexidas)
    else:
        cur.execute(
            """SELECT id FROM notas_entrada
                WHERE id_unidade = %s AND status <> 'LANCADA'"""
            + (" AND id = %s" if id_nota else ""),
            parametros,
        )
        recalculadas = [r["id"] for r in cur.fetchall()]
    for nota in recalculadas:
        calcular_nota(cur, nota)

    return {"pendentes": len(pendentes), "vinculados": vinculados, "sugeridos": sugeridos,
            "notas": len(notas_mexidas), "recalculadas": len(recalculadas)}


def estornar_lancamento(cur, id_nota: int, id_usuario: int, *, na_data_original: bool = False,
                        motivo: str | None = None) -> int:
    """Desfaz o lançamento da nota: cada movimento ganha a contrapartida. Devolve quantos.

    A nota volta a CONCILIADA (a conferência), sem `lancada_em`/`lancada_por`.
    🔑 **Um código só para o botão e para a sincronização** (27/10/2026): o
    recebimento desfeito no Omie estorna sozinho, e duas cópias desta conta
    divergiriam na primeira correção.
    ⚠️ `na_data_original`: o estorno nasce NA DATA de cada movimento (a regra da
    venda que muda de data), para o dia da nota zerar em vez de a entrada ficar num
    período e a saída em outro. Período fechado recusa (`estoque._travar_periodo_fechado`),
    e a recusa sobe — quem chama decide o que fazer com ela.
    """
    cur.execute("SELECT status FROM notas_entrada WHERE id = %s FOR UPDATE", (id_nota,))
    nota = cur.fetchone()
    if not nota:
        raise HTTPException(status_code=404, detail="Nota não encontrada")
    if nota["status"] != "LANCADA":
        raise HTTPException(status_code=400, detail="Esta nota não está lançada.")
    cur.execute(
        """SELECT m.id, m.data_movimento FROM estoque_movimentos m
            WHERE m.origem_tipo = 'NOTA' AND m.origem_id = %s
              AND NOT EXISTS (SELECT 1 FROM estoque_movimentos e WHERE e.id_estorno_de = m.id)
            ORDER BY m.id""",
        (id_nota,),
    )
    movimentos = [dict(r) for r in cur.fetchall()]
    for m in movimentos:
        motor.estornar(cur, m["id"], id_usuario, motivo or f"Estorno da nota #{id_nota}",
                       data_movimento=m["data_movimento"] if na_data_original else None)
    # 233: nenhum item segue no razão (inclusive os que entraram depois, numa nota lançada em parte).
    cur.execute("UPDATE nota_itens SET lancado_em = NULL WHERE id_nota = %s", (id_nota,))
    cur.execute(
        # A nota que alguém marcou como RECEBIDA volta a recebida (168): a mercadoria
        # chegou, só o Omie desfez o recebimento dele.
        """UPDATE notas_entrada
              SET status = CASE WHEN recebido_por IS NOT NULL THEN 'RECEBIDA'
                                ELSE 'CONCILIADA' END,
                  lancada_em = NULL, lancada_por = NULL
            WHERE id = %s""",
        (id_nota,),
    )
    # A nota que foi lançada EM PARTE volta com o item pendente: IMPORTADA, como qualquer outra.
    calcular_nota(cur, id_nota)
    return len(movimentos)


def falta_lancar(cur, id_nota: int) -> dict:
    """233: o que de uma nota ainda não está no razão. `pendentes` = sem produto; `prontos` =
    vinculados e ainda não lançados (o vínculo foi feito por quem não pode lançar, ou o
    lançamento automático foi recusado)."""
    cur.execute(
        """SELECT count(*) FILTER (WHERE id_produto IS NULL) AS pendentes,
                  count(*) FILTER (WHERE id_produto IS NOT NULL) AS prontos
             FROM nota_itens WHERE id_nota = %s AND NOT ignorado AND lancado_em IS NULL""",
        (id_nota,),
    )
    return dict(cur.fetchone())


def lancar_nota(cur, id_nota: int, id_usuario: int, id_local: int | None = None,
                pode_retroativo: bool = False, aceitar_inativos: bool = False,
                parcial: bool = False) -> dict:
    """Transforma a nota em movimento de estoque.

    🔑 **`parcial` (233, 17/12/2026)**: lança o que já tem produto e deixa o item sem produto
    pendente — a nota fica LANCADA e o item, na fila de conciliação. Numa nota já lançada em
    parte, lança os itens vinculados depois. Sem `parcial`, continua exigindo tudo conciliado
    (é o que a sincronização e o lote usam: nada entra pela metade sem alguém pedir)."""
    # 🔑 **`FOR UPDATE`, senão a guarda de "já lançada" não guarda.** Dois
    # cliques no botão de lançar leem a nota ABERTA os dois, passam os dois pela
    # conferência e lançam a mercadoria DUAS vezes no razão — que é append-only,
    # então o conserto é um estorno por movimento, e no mês a compra entra em
    # dobro no CMV. É a mesma lição de `transferencias._remessa(travar=True)`.
    # ⚠️ De todos os fluxos com esta forma, este é o mais exposto: é o que mais
    # gente usa, e o botão fica no fim de uma tela longa de conferência — onde o
    # clique repetido é o gesto natural de quem não viu a página responder.
    cur.execute("SELECT * FROM notas_entrada WHERE id = %s FOR UPDATE", (id_nota,))
    nota = cur.fetchone()
    if not nota:
        raise HTTPException(status_code=404, detail="Nota não encontrada")
    ja_lancada = nota["status"] == "LANCADA"
    if ja_lancada and not (parcial and falta_lancar(cur, id_nota)["prontos"]):
        if parcial and falta_lancar(cur, id_nota)["pendentes"]:
            raise HTTPException(
                status_code=400,
                detail="Nada novo a lançar: os itens que faltam desta nota ainda estão sem produto.")
        raise HTTPException(status_code=400, detail="Esta nota já foi lançada no estoque.")
    if nota["status"] == "CANCELADA":
        raise HTTPException(
            status_code=409,
            detail=("Esta nota foi cancelada no Omie e não entra no estoque. Se o "
                    "cancelamento foi desfeito lá, use 'atualizar do Omie'."))
    if nota["status"] == "NAO_ENCONTRADA":
        raise HTTPException(
            status_code=409,
            detail=("Esta nota não foi encontrada no Omie — foi excluída lá — e não entra "
                    "no estoque. Se ela voltar a existir, use 'atualizar do Omie'."))

    calcular_nota(cur, id_nota)

    cur.execute(
        """SELECT count(*) AS n FROM nota_itens
            WHERE id_nota = %s AND id_produto IS NULL AND NOT ignorado""",
        (id_nota,),
    )
    pendentes = cur.fetchone()["n"]
    if pendentes and not parcial:
        raise HTTPException(
            status_code=400,
            detail=(
                f"{pendentes} item(ns) ainda sem produto vinculado. "
                "Vincule, marque como 'não controla estoque' ou lance só o que já está vinculado."
            ),
        )

    # ⚠️ **Produto sem unidade de estoque não entra no razão.** Quantidade sem
    # unidade é número sem significado: "3" de champignon não diz se são três
    # bandejas ou três quilos, e o custo médio que sair daí contamina a ficha, o
    # CMV e a próxima compra. O catálogo do Omie cria rascunho sem unidade de
    # propósito (a sigla do fornecedor pode não existir na casa) — é aqui que a
    # dívida é cobrada. Todos de uma vez: quem for corrigir corrige a nota
    # inteira numa ida, não descobre um por lançamento recusado.
    cur.execute(
        """SELECT p.nome FROM nota_itens i
             JOIN produtos p ON p.id = i.id_produto
            WHERE i.id_nota = %s AND NOT i.ignorado AND p.um_estoque IS NULL
              AND i.lancado_em IS NULL
            ORDER BY i.seq""",
        (id_nota,),
    )
    sem_unidade = [r["nome"] for r in cur.fetchall()]
    if sem_unidade:
        mostra = ", ".join(sem_unidade[:3])
        resto = f" e mais {len(sem_unidade) - 3}" if len(sem_unidade) > 3 else ""
        raise HTTPException(
            status_code=400,
            detail=(f"{len(sem_unidade)} produto(s) ainda sem unidade de estoque: {mostra}{resto}. "
                    "Defina a unidade no cadastro antes de lançar — sem ela a quantidade "
                    "não significa nada."),
        )

    # 🔑 **Produto INATIVO entra só com confirmação** (pedido do dono, 06/11/2026:
    # *"caso quiser, pode dar entrada mesmo inativado"*). Sem a marca, a recusa
    # nomeia todos de uma vez — quem confere decide numa ida.
    # ⚠️ **Absorvido de FUSÃO nunca**, nem confirmado: a compra iria para o cadastro
    # morto, fora da ficha e do custo do sobrevivente. Esse a trava de
    # `estoque.lancar` recusa e diz para onde ir.
    cur.execute(
        """SELECT DISTINCT p.codigo, p.nome FROM nota_itens i
             JOIN produtos p ON p.id = i.id_produto
            WHERE i.id_nota = %s AND NOT i.ignorado AND NOT p.ativo AND p.fundido_em IS NULL
              AND i.lancado_em IS NULL""",
        (id_nota,),
    )
    inativos = [f"{r['nome']} ({r['codigo']})" for r in cur.fetchall()]
    if inativos and not aceitar_inativos:
        mostra = ", ".join(inativos[:3])
        resto = f" e mais {len(inativos) - 3}" if len(inativos) > 3 else ""
        raise HTTPException(
            status_code=409,
            detail=(f"{len(inativos)} produto(s) desta nota estão inativos: {mostra}{resto}. "
                    "Confirme para dar entrada mesmo assim, ou reative o cadastro."),
        )

    # `id_local_padrao` vem junto: o local é do PRODUTO. Uma nota traz congelado
    # e seco na mesma folha, e um local só para a nota inteira obrigaria a
    # lançar duas vezes ou a aceitar o sorvete no estoque seco. O local da nota
    # é a reserva de quem ainda não tem um definido.
    cur.execute(
        """SELECT i.id, i.id_produto, i.quantidade_convertida, i.custo_aquisicao_unitario,
                  i.lote_nf, i.validade_nf, p.id_local_padrao
             FROM nota_itens i
             JOIN produtos p ON p.id = i.id_produto
            WHERE i.id_nota = %s AND i.id_produto IS NOT NULL AND NOT i.ignorado
              AND i.lancado_em IS NULL
            ORDER BY i.seq""",
        (id_nota,),
    )
    itens = [dict(r) for r in cur.fetchall()]
    if not itens:
        raise HTTPException(status_code=400, detail=(
            "Nada a lançar: nenhum item desta nota tem produto vinculado ainda." if pendentes
            else "Nada a lançar: todos os itens foram ignorados."))

    lancados, valor = 0, Decimal(0)
    # Os produtos que já tinham movimento DEPOIS da data desta nota — a nota
    # atrasada, que é o caso comum. Quem lança fica sabendo que falta reprocessar.
    fora_de_ordem: set[int] = set()
    for item in itens:
        r = motor.lancar(
            cur,
            id_unidade=nota["id_unidade"],
            id_local=item["id_local_padrao"] or id_local or nota["id_local"],
            id_produto=item["id_produto"],
            tipo="ENTRADA_NF",
            quantidade=item["quantidade_convertida"],
            custo_unitario=item["custo_aquisicao_unitario"],
            data_movimento=nota["data_entrada"] or nota["data_emissao"],
            origem_tipo="NOTA",
            origem_id=id_nota,
            documento=f"NF {nota['numero'] or ''}".strip(),
            id_usuario=id_usuario,
            lote=item["lote_nf"],
            validade=item["validade_nf"],
            pode_retroativo=pode_retroativo,
            aceita_inativo=aceitar_inativos,
        )
        cur.execute("UPDATE nota_itens SET lancado_em = now() WHERE id = %s", (item["id"],))
        lancados += 1
        valor += dec(r["custo_total"])
        if r.get("fora_de_ordem"):
            fora_de_ordem.add(item["id_produto"])

        # O preço do fornecedor passa a valer para a próxima ficha e cotação.
        # É INSERT quando ainda não havia vínculo: um UPDATE só não pegava nada
        # na primeira compra, e a reserva de custo (produto sem saldo) ficava
        # vazia justamente para quem acabou de comprar pela primeira vez.
        # O valor é o custo POR UNIDADE DE ESTOQUE, não o da embalagem —
        # `custo_do_insumo` lê daqui sem dividir por fator nenhum.
        if nota["id_fornecedor"]:
            cur.execute(
                """INSERT INTO produto_fornecedor (id_produto, id_fornecedor,
                                                   ultimo_preco, ultima_compra)
                   VALUES (%s, %s, %s, %s)
                   ON CONFLICT (id_produto, id_fornecedor) DO UPDATE
                       SET ultimo_preco = EXCLUDED.ultimo_preco,
                           ultima_compra = EXCLUDED.ultima_compra""",
                (item["id_produto"], nota["id_fornecedor"],
                 item["custo_aquisicao_unitario"], nota["data_entrada"] or relogio.hoje_da_casa()),
            )

    cur.execute(
        """UPDATE notas_entrada SET status = 'LANCADA',
                                    lancada_em = coalesce(lancada_em, now()),
                                    lancada_por = coalesce(lancada_por, %s),
                                    id_local = coalesce(%s, id_local)
            WHERE id = %s""",
        (id_usuario, id_local, id_nota),
    )
    return {"itens_lancados": lancados, "valor": float(valor),
            "fora_de_ordem": sorted(fora_de_ordem), "pendentes": pendentes}


# ---------------------------------------------------------------- sincronização


def _fornecedor_da_nota(cur, cnpj: str | None, nome: str | None) -> int | None:
    if cnpj:
        cur.execute("SELECT id FROM fornecedores WHERE cnpj = %s", (cnpj,))
        achado = cur.fetchone()
        if achado:
            return achado["id"]
    if nome:
        cur.execute("SELECT id FROM fornecedores WHERE lower(nome) = lower(%s)", (nome,))
        achado = cur.fetchone()
        if achado:
            return achado["id"]
    if cnpj or nome:
        # Fornecedor novo entra no cadastro: sem ele a nota fica órfã e o
        # de-para por código do fornecedor nunca funciona.
        cur.execute(
            "INSERT INTO fornecedores (nome, cnpj) VALUES (%s, %s) RETURNING id",
            (nome or f"Fornecedor {cnpj}", cnpj),
        )
        return cur.fetchone()["id"]
    return None


def gravar_nota(cur, id_unidade: int, nota: dict, bruto: dict | None = None,
                origem: str = "OMIE", xml: str | None = None,
                id_fornecedor: int | None = None) -> tuple[int, bool]:
    """Grava (ou reconhece) a nota. Devolve (id, nova?).

    O mesmo caminho serve às três entradas — Omie, XML e digitação — porque a
    partir daqui a nota é só uma nota. Muda a porta, não o que acontece dentro.
    """
    chave, id_omie = nota.get("chave_nfe"), nota.get("id_omie")
    if chave:
        cur.execute("SELECT id FROM notas_entrada WHERE chave_nfe = %s", (chave,))
    elif id_omie:
        cur.execute("SELECT id FROM notas_entrada WHERE id_omie = %s", (id_omie,))
    else:
        # Nota digitada não tem chave: a repetição se reconhece por fornecedor +
        # número + série. Sem isso a mesma nota entra duas vezes e dobra o custo.
        cur.execute(
            """SELECT id FROM notas_entrada
                WHERE chave_nfe IS NULL AND id_unidade = %s AND id_fornecedor IS NOT DISTINCT FROM %s
                  AND numero IS NOT DISTINCT FROM %s AND coalesce(serie, '') = coalesce(%s, '')""",
            (id_unidade, id_fornecedor, nota.get("numero"), nota.get("serie")),
        )
    existente = cur.fetchone()
    if existente and existente["id"]:
        return existente["id"], False

    if id_fornecedor is None:
        id_fornecedor = _fornecedor_da_nota(cur, nota.get("cnpj_emitente"),
                                            nota.get("nome_emitente"))
    cur.execute(
        """INSERT INTO notas_entrada
               (id_unidade, chave_nfe, numero, serie, id_fornecedor, cnpj_emitente,
                nome_emitente, data_emissao, data_entrada, valor_produtos, valor_frete,
                valor_desconto, valor_outros, valor_total, origem, id_omie, bruto, xml_bruto,
                id_local)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
           RETURNING id""",
        (id_unidade, chave, nota.get("numero"), nota.get("serie"), id_fornecedor,
         nota.get("cnpj_emitente"), nota.get("nome_emitente"), nota.get("data_emissao"),
         nota.get("data_entrada"), nota.get("valor_produtos"), nota.get("valor_frete"),
         nota.get("valor_desconto"), nota.get("valor_outros"), nota.get("valor_total"),
         origem, id_omie, __import__("json").dumps(bruto, default=str) if bruto else None,
         xml, nota.get("id_local")),
    )
    id_nota = cur.fetchone()["id"]

    for item in nota.get("itens", []):
        # Item digitado já nasce com o produto escolhido na tela — a cascata só
        # trabalha quando ninguém disse qual é.
        id_produto, sugestao, score = item.get("id_produto"), None, None
        if not id_produto:
            id_produto, sugestao, score, _como = conciliar_item(cur, item, id_fornecedor)
        cur.execute(
            """INSERT INTO nota_itens
                   (id_nota, seq, descricao_fornecedor, codigo_fornecedor, codigo_barras, ncm,
                    quantidade, um_nota, valor_unitario, valor_total, valor_desconto,
                    valor_acrescimo, lote_nf, validade_nf, id_produto, sugestao_produto,
                    sugestao_score, frete_informado, outros_informado, ignorado,
                    codigo_omie, fator_declarado)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                       %s, %s, %s)""",
            (id_nota, item["seq"], item["descricao_fornecedor"], item.get("codigo_fornecedor"),
             item.get("codigo_barras"), item.get("ncm"), item["quantidade"], item.get("um_nota"),
             item["valor_unitario"], item["valor_total"], item.get("valor_desconto") or 0,
             item.get("valor_acrescimo") or 0,
             item.get("lote_nf"), item.get("validade_nf"), id_produto, sugestao, score,
             item.get("frete_informado"), item.get("outros_informado"),
             bool(item.get("ignorado")), item.get("codigo_omie"),
             # O que a NOTA declarou como conversão — guardado para conferir,
             # nunca para decidir. Ver `062_fator_declarado_na_nota.sql`.
             item.get("fator_declarado")),
        )

    calcular_nota(cur, id_nota)
    # 🔑 **Nota que já chega CANCELADA do Omie nasce cancelada aqui.** Ela é gravada
    # — a conferência "no Omie × aqui" continua fechando, e o documento fica à vista
    # para quem procurar —, mas não entra na fila, não se religa e não se lança.
    if nota.get("cancelada"):
        cur.execute("UPDATE notas_entrada SET status = 'CANCELADA' WHERE id = %s", (id_nota,))
    return id_nota, True


# Os campos do CABEÇALHO que denunciam um ajuste lá. Todos vêm na LISTA, que é
# a chamada barata: comparar por aqui evita pedir o detalhe de 3.670 notas para
# descobrir que nenhuma mudou.
# ⚠️ Valor é o que quase sempre muda, mas não é o único: corrigir a data de
# entrada muda o mês em que a compra pesa no CMV.
CAMPOS_DE_MUDANCA = ("valor_total", "valor_produtos", "valor_frete",
                     "valor_outros", "data_entrada", "data_emissao",
                     "numero", "serie")

# ⚠️ **`valor_desconto` FICA DE FORA, e nao por descuido.** Ele nao vem dos
# totais como os outros: o mapeador o calcula como "o desconto da nota MENOS a
# soma dos descontos dos itens", porque somar os dois tiraria o mesmo dinheiro
# duas vezes. Na LISTA nao ha itens, entao a subtracao devolve o valor cheio;
# no DETALHE ela devolve o que sobra -- e os dois DISCORDAM por construcao.
# Compara-lo faria toda nota com desconto por item parecer mudada em toda
# passada, e a sincronizacao pediria o detalhe de cada uma delas para sempre:
# exatamente a chamada cara que esta comparacao existe para evitar. Uma nota
# real (5115, 23,81 de desconto) reproduzia isso a cada rodada.
# ⚠️ **E nada se perde**: desconto que muda mexe no `valor_total`, que esta
# na lista. Desconto que nao mexe no total nao e desconto.


def _comparavel(v):
    """O valor como ele deve ser COMPARADO, não como está guardado.

    ⚠️ `Decimal("10.00")` e `10.0` são o mesmo dinheiro e comparam diferente; a
    data vem como `date` de um lado e string do outro. Sem normalizar, toda nota
    pareceria mudada e a sincronização pediria o detalhe de todas — que é
    exatamente o custo que a comparação existe para evitar.
    """
    if v is None:
        return None
    if isinstance(v, (int, float, Decimal)):
        return round(float(v), 2)
    if isinstance(v, (date, datetime)):
        return v.isoformat()[:10]
    return str(v).strip() or None


def _como_dict(bruto) -> dict | None:
    """O `bruto` guardado, como dicionário — o driver pode devolvê-lo em texto."""
    if isinstance(bruto, str):
        try:
            bruto = json.loads(bruto)
        except ValueError:
            return None
    return bruto if isinstance(bruto, dict) else None


def mudou_no_omie(cur, id_unidade: int, cabecalho: dict) -> dict | None:
    """A nota que já temos está diferente da que o Omie acabou de listar?

    🔑 **Pedido do dono (09/09/2026):** *"quando tem ajuste em alguma nota no
    Omie precisamos trazer isto para o Botané"*. Até aqui `_ja_temos` cortava a
    nota conhecida antes de qualquer comparação — o ajuste feito lá **nunca**
    chegava, e nada dizia que ele existia.

    Devolve `None` quando não mudou (ou quando não temos a nota), e o registro
    daqui — com `campos`, o que difere — quando mudou.

    ⚠️ **Compara o CABEÇALHO da lista, não o detalhe.** Item que muda sem mexer
    em valor nenhum passa despercebido por aqui; o botão da tela existe para
    esse caso, e ele pede o detalhe sem perguntar.
    """
    if cabecalho.get("chave_nfe"):
        onde, valor = "chave_nfe = %s", cabecalho["chave_nfe"]
    elif cabecalho.get("id_omie"):
        onde, valor = "id_omie = %s", cabecalho["id_omie"]
    else:
        return None
    cur.execute(
        f"""SELECT id, status, numero, serie, data_emissao, data_entrada,
                   valor_produtos, valor_frete, valor_desconto, valor_outros, valor_total,
                   bruto
              FROM notas_entrada WHERE {onde}""",
        (valor,),
    )
    aqui = cur.fetchone()
    if not aqui:
        return None
    difere = {c: (_comparavel(aqui[c]), _comparavel(cabecalho.get(c)))
              for c in CAMPOS_DE_MUDANCA
              # ⚠️ Campo que a LISTA não traz não é campo que mudou: `None` de um
              # lado contra um valor do outro diria "mudou" em toda nota.
              if cabecalho.get(c) is not None
              and _comparavel(aqui[c]) != _comparavel(cabecalho.get(c))}
    # 🔑 A nota cancelada no Omie depois de importada: o valor não muda, então os
    # campos acima não a pegam. ⚠️ Só quando a LISTA traz a marca — se não trouxer,
    # quem resolve é o botão "atualizar do Omie", que pede o detalhe.
    if cabecalho.get("cancelada") and aqui["status"] != "CANCELADA":
        difere["cancelada"] = (False, True)
    # 🔑 **Recebida lá depois de importada** (23/10/2026): o valor também não muda.
    # Relida, a nota guarda a marca nova no `bruto` — e é por ele que o "lançar
    # notas recebidas" decide. ⚠️ Só quando a LISTA traz a marca, como a de cima.
    # ⚠️ Só nota ABERTA: a lançada não se relê, e "mudou" nela seria um alarme falso
    # de nota travada.
    if (cabecalho.get("recebida") is True
            and aqui["status"] in ("IMPORTADA", "CONCILIADA", "RECEBIDA")
            and mapeadores.situacao_no_omie(_como_dict(aqui["bruto"]))["recebida"] is not True):
        difere["recebida"] = (False, True)
    # 🔑 **A ETAPA mudou lá** (27/10/2026, pedido do dono: a nota recebida que volta
    # para a conferência, e que depois é recebida de novo). A lista traz o `cEtapa`
    # — a marca `cRecebido`, talvez não —, e ele muda nas duas viradas: a 80 era a
    # recebida no ar, a 40 a não recebida. Mudou → o detalhe decide. ⚠️ Comparada com
    # a etapa guardada no `bruto` (o detalhe da última leitura): sem nada guardado,
    # não há o que comparar.
    etapa_aqui = mapeadores.situacao_no_omie(_como_dict(aqui["bruto"]))["marcas"].get("cEtapa")
    etapa_la = cabecalho.get("etapa_omie")
    if (etapa_la and etapa_aqui is not None
            and str(etapa_aqui).strip() != str(etapa_la).strip()):
        difere["etapa"] = (str(etapa_aqui).strip(), str(etapa_la).strip())
    if not difere:
        return None
    return {"id": aqui["id"], "status": aqui["status"], "campos": difere}


def atualizar_nota(cur, id_nota: int, nota: dict, bruto: dict | None = None) -> dict:
    """Reescreve a nota com o que o Omie tem agora. Devolve o que mudou.

    🔑 **Pedido do dono (09/09/2026).** O ajuste feito no Omie — valor corrigido,
    item trocado, frete que apareceu depois — não tinha como chegar aqui: a nota
    conhecida era pulada na sincronização, e não havia botão nenhum.

    ⚠️ **Nota LANÇADA não se reescreve, e isso é recusa.** Os movimentos já estão
    no razão, que é append-only: trocar a quantidade do item deixaria o cadastro
    dizendo 10 e o estoque 12, a mesma prateleira com dois números. O caminho é
    estornar, atualizar e lançar de novo — e a recusa diz isso.

    🔑 **O VÍNCULO feito à mão sobrevive.** Quem conferiu a nota e escolheu o
    produto de vinte linhas não pode perder o trabalho porque o fornecedor
    corrigiu o frete. Os itens são reescritos, mas o produto e o "ignorado"
    voltam pelo CÓDIGO do item — a mesma chave que a cascata usa. Item que
    sumiu do Omie some daqui; item novo nasce sem vínculo, na fila de sempre.
    ⚠️ **Pelo código, nunca pela POSIÇÃO.** Casar por `seq` faria uma linha
    removida no meio deslocar todas as seguintes — cada item herdando o produto
    do vizinho, calado. É a versão silenciosa do item órfão.
    """
    cur.execute(
        """SELECT id, status, id_unidade, id_fornecedor, id_local
             FROM notas_entrada WHERE id = %s""",
        (id_nota,),
    )
    atual = cur.fetchone()
    if not atual:
        raise HTTPException(status_code=404, detail="Nota não encontrada")
    if atual["status"] == "LANCADA":
        raise HTTPException(
            status_code=409,
            detail=("Esta nota já foi lançada no estoque. Estorne o lançamento antes de "
                    "atualizá-la — o razão não se reescreve, e mudar a nota agora deixaria "
                    "o estoque e o documento com números diferentes."),
        )

    # O que a pessoa decidiu, guardado pelo código do item antes de reescrever.
    # ⚠️ `so_nesta_nota` vai junto (132): a troca feita só para esta nota precisa
    # continuar sendo SÓ desta nota depois da releitura.
    cur.execute(
        """SELECT codigo_omie, codigo_fornecedor, id_produto, ignorado, so_nesta_nota
             FROM nota_itens WHERE id_nota = %s""",
        (id_nota,),
    )
    decidido = {}
    for r in cur.fetchall():
        chave = (r["codigo_omie"] or "").strip() or (r["codigo_fornecedor"] or "").strip()
        if chave and (r["id_produto"] or r["ignorado"]):
            decidido[chave] = (r["id_produto"], r["ignorado"], r["so_nesta_nota"])

    antes = {}
    cur.execute("""SELECT valor_total, valor_produtos, valor_frete, valor_desconto,
                          valor_outros, data_entrada
                     FROM notas_entrada WHERE id = %s""", (id_nota,))
    antes = dict(cur.fetchone() or {})

    cur.execute(
        """UPDATE notas_entrada
              SET numero = coalesce(%s, numero), serie = coalesce(%s, serie),
                  data_emissao = coalesce(%s, data_emissao),
                  data_entrada = coalesce(%s, data_entrada),
                  valor_produtos = %s, valor_frete = %s, valor_desconto = %s,
                  valor_outros = %s, valor_total = %s,
                  bruto = coalesce(%s, bruto)
            WHERE id = %s""",
        (nota.get("numero"), nota.get("serie"), nota.get("data_emissao"),
         nota.get("data_entrada"), nota.get("valor_produtos"), nota.get("valor_frete"),
         nota.get("valor_desconto"), nota.get("valor_outros"), nota.get("valor_total"),
         __import__("json").dumps(bruto, default=str) if bruto else None, id_nota),
    )

    cur.execute("DELETE FROM nota_itens WHERE id_nota = %s", (id_nota,))
    reconhecidos = 0
    for item in nota.get("itens", []):
        chave = (item.get("codigo_omie") or "").strip() or (
            item.get("codigo_fornecedor") or "").strip()
        guardado = decidido.get(chave)
        so_nesta = False
        if guardado:
            id_produto, ignorado, so_nesta = guardado
            sugestao = score = None
            reconhecidos += 1
        else:
            ignorado = bool(item.get("ignorado"))
            id_produto, sugestao, score, _como = conciliar_item(
                cur, item, atual["id_fornecedor"])
        cur.execute(
            """INSERT INTO nota_itens
                   (id_nota, seq, descricao_fornecedor, codigo_fornecedor, codigo_barras, ncm,
                    quantidade, um_nota, valor_unitario, valor_total, valor_desconto,
                    valor_acrescimo, lote_nf, validade_nf, id_produto, sugestao_produto,
                    sugestao_score, frete_informado, outros_informado, ignorado,
                    codigo_omie, fator_declarado, so_nesta_nota)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                       %s, %s, %s, %s)""",
            (id_nota, item["seq"], item["descricao_fornecedor"], item.get("codigo_fornecedor"),
             item.get("codigo_barras"), item.get("ncm"), item["quantidade"], item.get("um_nota"),
             item["valor_unitario"], item["valor_total"], item.get("valor_desconto") or 0,
             item.get("valor_acrescimo") or 0,
             item.get("lote_nf"), item.get("validade_nf"), id_produto, sugestao, score,
             item.get("frete_informado"), item.get("outros_informado"),
             ignorado, item.get("codigo_omie"),
             # ⚠️ Reler a nota do Omie APAGA e reinsere os itens; sem este campo
             # aqui, a conferência do fator sumia justamente na releitura — que
             # é quando o fornecedor mandou algo diferente e ela mais serve.
             item.get("fator_declarado"), so_nesta),
        )

    # 🔑 **O cancelamento do Omie chega aqui** (09/10/2026). A nota 87313 foi
    # cancelada lá e continuava IMPORTADA: "atualizar do Omie" reescrevia os itens
    # e a devolvia à fila. ⚠️ E o caminho de volta existe: cancelamento desfeito no
    # Omie tira a marca daqui, senão a nota ficaria presa para sempre.
    # ⚠️ A NÃO ENCONTRADA que o Omie voltou a responder volta também (20/10/2026).
    if nota.get("cancelada"):
        cur.execute("UPDATE notas_entrada SET status = 'CANCELADA' WHERE id = %s", (id_nota,))
    elif atual["status"] in ("CANCELADA", "NAO_ENCONTRADA"):
        cur.execute("UPDATE notas_entrada SET status = 'IMPORTADA' WHERE id = %s", (id_nota,))
    calcular_nota(cur, id_nota)

    cur.execute("SELECT valor_total FROM notas_entrada WHERE id = %s", (id_nota,))
    depois = cur.fetchone()
    return {
        "id": id_nota,
        "cancelada": bool(nota.get("cancelada")),
        "itens": len(nota.get("itens", [])),
        "vinculos_preservados": reconhecidos,
        "valor_antes": float(antes.get("valor_total") or 0),
        "valor_depois": float(depois["valor_total"] or 0),
    }


def marcar_nao_encontrada(cur, id_nota: int) -> bool:
    """A nota que o Omie diz não ter mais: sai da fila, como a cancelada.

    🔑 **Pedido do dono (20/10/2026):** *"temos situação de notas lançadas [no Omie] e
    por algum motivo elas foram excluídas; caso elas já tenham sido importadas, ao
    atualizar, elas devem ficar com um status de não encontrada no Omie. E ficar igual
    a cancelada, sem poder lançar."*
    ⚠️ **A LANÇADA fica como está.** O estoque dela já está no razão, que é append-only;
    trocar o status esconderia uma entrada que aconteceu. Devolve se marcou.
    """
    cur.execute(
        """UPDATE notas_entrada SET status = 'NAO_ENCONTRADA'
            WHERE id = %s AND status NOT IN ('LANCADA', 'NAO_ENCONTRADA')""",
        (id_nota,),
    )
    return cur.rowcount > 0


def atualizar_abertas(cur, id_unidade: int, cliente: ClienteOmie, limite: int = 30,
                      antes_de: int | None = None) -> dict:
    """Relê do Omie as notas que ainda NÃO foram lançadas, uma leva por vez.

    🔑 **Pedido do dono (09/10/2026):** *"hoje temos o Atualizar do Omie somente
    quando estamos na nota. Tem como … atualizar todas que não estão lançadas
    ainda? Exemplo: atualizar do Omie na tela de listagem de notas."* É o botão da
    nota, repetido para cada nota aberta — o mesmo `atualizar_nota`, com os
    vínculos preservados e o cancelamento reconhecido.

    ⚠️ **Em LEVAS, e quem pede a próxima é a tela.** Cada nota é uma chamada ao
    Omie, e o cliente espera 0,6 s entre elas para não bloquear a conta: trinta
    notas são uns vinte segundos. Uma requisição só, para centenas de notas,
    morreria no tempo limite do servidor com metade do trabalho feito e nada
    dizendo qual metade. `proximo` é de onde a leva seguinte continua.

    ⚠️ **Só IMPORTADA e CONCILIADA.** A lançada não se reescreve (o razão é
    append-only), e a cancelada já saiu da fila — para ela existe o botão da nota.

    ⚠️ **Uma nota que falha não leva as outras**: cada uma tem o seu ponto de
    retorno. Mas falhas SEGUIDAS param a leva — conta bloqueada no Omie só piora
    com mais tentativas.
    """
    cur.execute(
        """SELECT id, id_omie, numero, nome_emitente FROM notas_entrada
            WHERE id_unidade = %s AND origem = 'OMIE' AND id_omie IS NOT NULL
              AND status IN ('IMPORTADA', 'CONCILIADA', 'RECEBIDA')
              AND (%s::bigint IS NULL OR id < %s)
            ORDER BY id DESC LIMIT %s""",
        (id_unidade, antes_de, antes_de, limite),
    )
    notas = [dict(r) for r in cur.fetchall()]

    atualizadas, canceladas, iguais, falhas, seguidas = [], [], 0, [], 0
    nao_encontradas: list[dict] = []
    ultima = None
    for n in notas:
        ultima = n["id"]
        rotulo = {"id": n["id"], "numero": n["numero"], "fornecedor": n["nome_emitente"]}
        cur.execute("SAVEPOINT atualizar_aberta")
        try:
            detalhe = cliente.chamar(MODULO_NOTAS, ITENS_DA_NOTA,
                                     {"nIdReceb": int(n["id_omie"])})
            r = atualizar_nota(cur, n["id"], mapeadores.recebimento_de_nfe(detalhe), detalhe)
            cur.execute("RELEASE SAVEPOINT atualizar_aberta")
            seguidas = 0
        except Exception as e:  # noqa: BLE001 — uma nota não derruba a leva
            cur.execute("ROLLBACK TO SAVEPOINT atualizar_aberta")
            # 🔑 "Não existe lá" não é falha: é a resposta (20/10/2026). A nota sai da
            # fila, e a sequência de falhas não conta — o Omie respondeu direito.
            if getattr(e, "nao_existe", False):
                marcar_nao_encontrada(cur, n["id"])
                nao_encontradas.append(rotulo)
                seguidas = 0
                continue
            motivo = (getattr(e, "mensagem", None) or getattr(e, "detail", None)
                      or f"{type(e).__name__}: {e}")
            falhas.append(rotulo | {"motivo": str(motivo)[:200]})
            seguidas += 1
            if seguidas >= FALHAS_SEGUIDAS:
                break
            continue
        if r.get("cancelada"):
            canceladas.append(rotulo)
        elif abs(r["valor_depois"] - r["valor_antes"]) >= 0.01:
            atualizadas.append(rotulo | {"de": r["valor_antes"], "para": r["valor_depois"]})
        else:
            iguais += 1

    restantes = 0
    if ultima is not None:
        cur.execute(
            """SELECT count(*) AS n FROM notas_entrada
                WHERE id_unidade = %s AND origem = 'OMIE' AND id_omie IS NOT NULL
                  AND status IN ('IMPORTADA', 'CONCILIADA', 'RECEBIDA') AND id < %s""",
            (id_unidade, ultima),
        )
        restantes = cur.fetchone()["n"]
    parou = seguidas >= FALHAS_SEGUIDAS
    return {
        "conferidas": (len(atualizadas) + len(canceladas) + iguais + len(falhas)
                       + len(nao_encontradas)),
        "atualizadas": atualizadas, "canceladas": canceladas, "iguais": iguais,
        "nao_encontradas": nao_encontradas,
        "falhas": falhas, "restantes": restantes,
        # De onde a leva seguinte continua. Nulo = acabou, ou parou por falha.
        "proximo": ultima if (restantes and not parou) else None,
        "parou_por_falhas": parou, "modo": cliente.modo,
    }


# Folga sobre a última sincronização. Nota emitida antes e lançada no Omie
# depois entraria fora da janela se ela começasse exatamente onde a anterior
# parou — e ninguém perceberia, porque o resultado seria "0 novas".
FOLGA_DIAS = 7

# Quando nunca se sincronizou, não há de onde partir: dois meses cobrem o
# giro de compras de um restaurante sem puxar o histórico inteiro.
JANELA_PADRAO = 60

# Quantos dias para trás a lista é varrida com o "lançar notas recebidas" ligado —
# para enxergar o recebimento desfeito no Omie depois do lançamento aqui.
VIGIA_DIAS = 30


def janela(cur, id_unidade: int, desde: date | None = None,
           dias: int | None = None) -> tuple[date, str]:
    """De quando buscar, e por quê — a frase vai para a tela e para o log.

    Três casos, nesta ordem:

    * `desde` — a data que a pessoa escolheu (a carga inicial do histórico);
    * `dias` — janela fixa pedida na chamada;
    * nada — **desde a última sincronização, com folga**. É o padrão, e é o que
      impede a nota lançada com atraso de cair fora da janela para sempre.
    """
    if desde:
        return desde, f"desde {desde.strftime('%d/%m/%Y')}"
    if dias:
        return _com_vigia(cur, id_unidade, relogio.hoje_da_casa() - timedelta(days=dias),
                          f"últimos {dias} dias")

    cur.execute(
        """SELECT ultima_sincronizacao, so_recebidas, aguardando_recebimento_desde
             FROM integracoes WHERE id_unidade = %s AND servico = 'OMIE'""",
        (id_unidade,),
    )
    linha = cur.fetchone()
    ultima = linha["ultima_sincronizacao"] if linha else None
    if not ultima:
        return (relogio.hoje_da_casa() - timedelta(days=JANELA_PADRAO),
                f"primeira vez: últimos {JANELA_PADRAO} dias")
    inicio = ultima.date() - timedelta(days=FOLGA_DIAS)
    motivo = (f"desde a última sincronização ({ultima.strftime('%d/%m/%Y')}), "
              f"com {FOLGA_DIAS} dias de folga")
    # 🔑 **"Somente recebidas": a nota que ainda espera recebimento puxa a janela.**
    # Ela não foi gravada, então só a janela a traz de volta — e um recebimento que
    # demora mais que a folga a deixaria para trás, calada. Até `JANELA_PADRAO` dias:
    # nota que nunca é recebida não pode alargar a busca para sempre.
    aguardando = linha["aguardando_recebimento_desde"] if linha["so_recebidas"] else None
    if aguardando and aguardando < inicio:
        inicio = max(aguardando, relogio.hoje_da_casa() - timedelta(days=JANELA_PADRAO))
        motivo += (f"; desde {inicio.strftime('%d/%m/%Y')} pela nota mais antiga "
                   "que esperava recebimento")
    return _com_vigia(cur, id_unidade, inicio, motivo)


def _com_vigia(cur, id_unidade: int, inicio: date, motivo: str) -> tuple[date, str]:
    """🔑 **Com o "lançar notas recebidas", a lista é VIGIADA por `VIGIA_DIAS`** (27/10/2026).

    O recebimento desfeito no Omie (a nota volta para a conferência) só se vê passando
    pela nota na lista; com a janela da última busca + folga — ou a de um dia, do botão
    —, a recebida há duas semanas e desfeita hoje ficaria de fora. A lista é a chamada
    BARATA (50 notas por página); o detalhe só é pedido quando a etapa mudou.
    ⚠️ Vale para a janela automática e para a de `dias`; a data escolhida (`desde`, a
    carga do histórico) manda sozinha.
    """
    if _opcoes_de_notas(cur, id_unidade)["lancar_recebidas"]:
        vigia = relogio.hoje_da_casa() - timedelta(days=VIGIA_DIAS)
        if vigia < inicio:
            return vigia, motivo + f"; vigiando os últimos {VIGIA_DIAS} dias (lançar recebidas)"
    return inicio, motivo


# O módulo das notas de compra. Não é `produtos/notaentrada` — ver o mapeador
# `recebimento_de_nfe`: aquele é o lançamento manual do Omie, este é o que
# recebe as NF-e dos fornecedores.
MODULO_NOTAS = "produtos/recebimentonfe"
LISTA_NOTAS = "ListarRecebimentos"
ITENS_DA_NOTA = "ConsultarRecebimento"

# Falhas seguidas no detalhe param a varredura. Uma nota problemática é uma
# nota; cinco em sequência é a conta recusando — e insistir é o que faz o Omie
# bloquear a integração inteira.
FALHAS_SEGUIDAS = 5


def _ja_temos(cur, id_unidade: int, nota: dict) -> bool:
    """A nota já está aqui? É o que evita a chamada cara do detalhe."""
    if nota.get("chave_nfe"):
        cur.execute("SELECT 1 FROM notas_entrada WHERE chave_nfe = %s", (nota["chave_nfe"],))
    elif nota.get("id_omie"):
        cur.execute("SELECT 1 FROM notas_entrada WHERE id_omie = %s", (nota["id_omie"],))
    else:
        return False
    return cur.fetchone() is not None


def _opcoes_de_notas(cur, id_unidade: int) -> dict:
    """As duas opções de notas da integração (130). Sem linha, as duas desligadas."""
    cur.execute(
        """SELECT so_recebidas, lancar_recebidas, lancar_recebidas_desde,
                  aguardando_recebimento_desde, lancar_recebidas_corte
             FROM integracoes WHERE id_unidade = %s AND servico = 'OMIE'""",
        (id_unidade,),
    )
    linha = cur.fetchone()
    return {"so_recebidas": bool(linha and linha["so_recebidas"]),
            "lancar_recebidas": bool(linha and linha["lancar_recebidas"]),
            "lancar_recebidas_desde": linha["lancar_recebidas_desde"] if linha else None,
            "lancar_recebidas_corte": linha["lancar_recebidas_corte"] if linha else None,
            "aguardando_recebimento_desde":
                linha["aguardando_recebimento_desde"] if linha else None}


def _lembrar_aguardando(cur, id_unidade: int, inicio: date, mais_antiga: date | None) -> None:
    """Guarda a data da nota mais antiga que esperava recebimento nesta busca.

    ⚠️ **A busca só responde pelo que varreu.** Uma de janela curta (`dias=1`, no
    botão) não viu a nota de dez dias atrás que esperava recebimento — apagar a
    lembrança dela seria esquecê-la sem ninguém ter decidido. A antiga só sai quando
    a janela desta busca a cobriu.
    """
    antes = _opcoes_de_notas(cur, id_unidade)["aguardando_recebimento_desde"]
    if antes and antes < inicio:
        mais_antiga = min(antes, mais_antiga) if mais_antiga else antes
    cur.execute(
        """UPDATE integracoes SET aguardando_recebimento_desde = %s
            WHERE id_unidade = %s AND servico = 'OMIE'""",
        (mais_antiga, id_unidade),
    )


def lancar_as_recebidas(cur, id_unidade: int, ids: list[int] | None = None) -> dict | None:
    """Lança no estoque as notas RECEBIDAS no Omie — a opção "lançar notas recebidas".

    🔑 Pedido do dono (23/10/2026): *"ao puxar uma nota recebida, já fazer o
    lançamento no estoque"*. Roda no fim de toda busca (botão e agenda), DEPOIS da
    religação: o item que achou produto agora já pode ir junto.

    ⚠️ **É o "lançar as conciliadas" (`notas_lote.lancar`), não uma cópia.** Valem as
    mesmas recusas — item sem produto, produto sem unidade, período fechado — e nota
    cuja conversão declarada diverge do cadastro fica para uma pessoa conferir. O que
    não lança fica na fila de sempre, com o motivo na resposta.
    🔑 **TODA nota aberta recebida, também as de ANTES de ligar** (27/10/2026, pedido
    do dono: *"caso tenha nota presa de antes de marcar, ao rodar, estas também podem
    ser atualizadas"*). Até a 1.1.139 só entrava a importada depois de ligar
    (`lancar_recebidas_desde`, que fica gravado e não filtra mais nada). A nota antiga
    precisa ter sido RELIDA para a marca valer — a releitura das abertas e a etapa
    que muda na lista fazem isso.
    🔑 E a que travou por um motivo (item sem produto, conversão a conferir) entra na
    próxima busca depois de ajustada: a seleção é refeita a cada rodada.
    ⚠️ **Com o CORTE de data** (migração 136, o dono escolheu 01/10/2026): só nota com
    entrada (ou emissão) a partir dele. No ar havia 17 abertas de setembro e outubro,
    várias de equipamento e obra, que ninguém lançou de propósito.
    ⚠️ **Nunca no período fechado** (`pode_retroativo=False`), seja quem for que assina.
    🔑 **Assina quem LIGOU a opção** (`agenda_id_usuario`, gravado por quem salvou a
    integração), e não quem clicou em buscar: o lançamento é decisão de quem
    configurou, e assim vale igual pelo botão, pela agenda e pela releitura das
    abertas. É a regra da 034 para a agenda. Sem ninguém ali, não lança — movimento
    de estoque sem dono é o que a 034 recusou.
    🔑 **`ids` restringe a uma nota** — o botão "Atualizar do Omie" DENTRO da nota
    (pedido do dono, 06/11/2026: *"quando é recebida novamente no Omie, deve ser
    atualizado o status dela no botane"*). Até aqui só a busca completa lançava, e no ar
    ela roda uma vez por dia: a nota relida como recebida ficava CONCILIADA até a noite.
    🔑 **A nota que JÁ FOI lançada aqui (e estornada) não olha o corte.** O estorno do
    recebimento desfeito nunca olhou; sem esta exceção, a nota de antes do corte
    estornada sozinha nunca mais voltava ao estoque sozinha.
    """
    opcoes = _opcoes_de_notas(cur, id_unidade)
    if not opcoes["lancar_recebidas"]:
        return None
    cur.execute("""SELECT agenda_id_usuario FROM integracoes
                    WHERE id_unidade = %s AND servico = 'OMIE'""", (id_unidade,))
    id_usuario = cur.fetchone()["agenda_id_usuario"]
    if not id_usuario:
        return {"lancadas": 0, "fora": [],
                "erro": "ninguém assina a busca automática — salve a integração de novo"}
    cur.execute(
        """SELECT id, bruto FROM notas_entrada
            WHERE id_unidade = %s AND origem = 'OMIE'
              AND status IN ('IMPORTADA', 'CONCILIADA', 'RECEBIDA')
              AND (%s::int[] IS NULL OR id = ANY(%s::int[]))
              AND (%s::date IS NULL OR coalesce(data_entrada, data_emissao) >= %s
                   OR EXISTS (SELECT 1 FROM estoque_movimentos m
                               WHERE m.origem_tipo = 'NOTA' AND m.origem_id = notas_entrada.id))""",
        (id_unidade, ids, ids, opcoes["lancar_recebidas_corte"], opcoes["lancar_recebidas_corte"]),
    )
    ids = [r["id"] for r in cur.fetchall()
           if mapeadores.situacao_no_omie(_como_dict(r["bruto"]))["recebida"] is True]
    if not ids:
        return {"lancadas": 0, "fora": []}
    # ⚠️ Importado aqui dentro: `notas_lote` importa este módulo.
    from services import notas_lote
    r = notas_lote.lancar(cur, id_unidade, id_usuario, ids, marca={"automatico": True})
    return {"lancadas": r["notas"], "itens": r["itens"], "valor": r["valor"],
            "fora": [{"id": f["id"], "numero": f["numero"], "fornecedor": f["fornecedor"],
                      "motivo": f["motivo"]} for f in r["fora"]],
            "fora_de_ordem": r["fora_de_ordem"]}


def sincronizar(cur, id_unidade: int, cliente: ClienteOmie, dias: int | None = None,
                desde: date | None = None, teto_paginas: int = 40) -> dict:
    """Puxa as notas de entrada da janela e grava o que ainda não existe aqui.

    ⚠️ **`ListarRecebimentos` não aceita filtro de data.** Foram testados
    `dDtInicial`, `dDataInicial`, `dEmissaoDe`, `dDtEmissaoDe` e
    `dRegistroInicial` — todos "não faz parte da estrutura". O que ele aceita é
    `cEtapa` e `nIdFornecedor`, que não servem para janela. Então o recorte de
    período é FEITO AQUI, varrendo **da última página para a primeira**: a lista
    vem da nota mais velha para a mais nova, e parar na primeira página inteira
    fora da janela é o que impede uma sincronização diária de atravessar três
    anos de histórico.

    ⚠️ **O detalhe só é pedido para nota que ainda não existe aqui.** A lista
    não traz itens, e cada `ConsultarRecebimento` é uma chamada: numa conta de
    3.670 notas, pedir o detalhe de todas custaria mais de meia hora e a conta
    bloqueada no meio. Como a dedução é pela chave da NF-e, a segunda
    sincronização do dia faz zero chamada de detalhe.
    """
    inicio, motivo = janela(cur, id_unidade, desde, dias)
    so_recebidas = _opcoes_de_notas(cur, id_unidade)["so_recebidas"]
    # As que ficaram de fora por ainda não terem sido recebidas — e a data da mais
    # antiga, que a próxima busca automática precisa alcançar (ver `janela`).
    aguardando, aguardando_desde = 0, None
    novas, repetidas, paginas, antigas, falhas = 0, 0, 0, 0, 0
    # 🔑 O que o ajuste no Omie produz aqui: as que foram reescritas e as que
    # NÃO puderam ser, por já estarem no razão. As segundas importam mais — elas
    # são a divergência que ninguém veria de outro jeito.
    atualizadas, travadas = 0, []
    # 🔑 As recebidas no Omie, lançadas aqui, cujo recebimento foi DESFEITO lá: estornadas
    # e de volta à conferência (27/10/2026).
    desfeitas: list[dict] = []
    lancar_recebidas = _opcoes_de_notas(cur, id_unidade)["lancar_recebidas"]
    seguidas, truncou = 0, {}

    def parou_no_teto(trazidos, total):
        truncou.update({"trazidos": trazidos, "total_no_omie": total})

    try:
        for _dados, registros in cliente.paginar(
            MODULO_NOTAS, LISTA_NOTAS, "recebimentos",
            por_pagina=50, maximo=teto_paginas, ao_truncar=parou_no_teto,
            dialeto=DIALETO_HUNGARO, do_fim=True,
        ):
            paginas += 1
            fora = 0
            # Dentro da página, da mais nova para a mais velha — assim o corte
            # da janela acontece o quanto antes.
            for bruto in reversed(registros):
                cabecalho = mapeadores.recebimento_de_nfe(bruto)
                data = cabecalho.get("data_entrada") or cabecalho.get("data_emissao")
                if data and data < inicio:
                    fora += 1
                    continue
                if _ja_temos(cur, id_unidade, cabecalho):
                    # 🔑 **A nota conhecida deixou de ser ignorada** (09/09/2026,
                    # pedido do dono: *"quando tem ajuste em alguma nota no Omie
                    # precisamos trazer isto para o Botané"*). Antes ela era
                    # cortada aqui e o ajuste feito lá nunca chegava.
                    # ⚠️ A comparação é com o cabeçalho da LISTA, que já veio:
                    # não custa chamada nenhuma. Só quando ele difere é que o
                    # detalhe caro é pedido.
                    mudanca = mudou_no_omie(cur, id_unidade, cabecalho)
                    if not mudanca:
                        repetidas += 1
                        continue
                    if mudanca["status"] == "LANCADA" and "etapa" in mudanca["campos"]:
                        # 🔑 **A etapa da LANÇADA mudou lá** (27/10/2026). Com o
                        # "lançar notas recebidas" ligado, o Omie manda: recebimento
                        # desfeito estorna e volta para a conferência. Sem a opção,
                        # etapa sozinha não é alarme — segue como antes.
                        r_etapa = (_lancada_mudou_de_etapa(cur, cliente, mudanca, cabecalho)
                                   if lancar_recebidas else None)
                        if r_etapa and r_etapa.get("desfeita"):
                            desfeitas.append(r_etapa["desfeita"])
                            repetidas += 1
                            continue
                        if r_etapa and r_etapa.get("travada"):
                            travadas.append(r_etapa["travada"])
                            repetidas += 1
                            continue
                        mudanca["campos"].pop("etapa", None)
                        if not mudanca["campos"]:
                            repetidas += 1
                            continue
                    if mudanca["status"] == "LANCADA":
                        # ⚠️ **Não reescreve, e não cala.** Os movimentos já
                        # estão no razão; o que se pode fazer é DIZER que a nota
                        # mudou lá, para alguém decidir sobre o estorno.
                        travadas.append({
                            "id": mudanca["id"],
                            "numero": cabecalho.get("numero"),
                            "fornecedor": cabecalho.get("nome_emitente"),
                            "campos": sorted(mudanca["campos"]),
                        })
                        repetidas += 1
                        continue
                    try:
                        detalhe = cliente.chamar(MODULO_NOTAS, ITENS_DA_NOTA,
                                                 {"nIdReceb": int(cabecalho["id_omie"])})
                    except (ErroOmie, TypeError, ValueError):
                        falhas += 1
                        repetidas += 1
                        continue
                    atualizar_nota(cur, mudanca["id"],
                                   mapeadores.recebimento_de_nfe(detalhe), detalhe)
                    atualizadas += 1
                    continue
                # 🔑 **"Somente recebidas"**: decidida pela LISTA quando ela traz a
                # marca — sem gastar a chamada do detalhe numa nota que não entra.
                if so_recebidas and cabecalho.get("recebida") is False:
                    aguardando += 1
                    aguardando_desde = min(filter(None, (aguardando_desde, data)), default=None)
                    continue
                try:
                    detalhe = cliente.chamar(MODULO_NOTAS, ITENS_DA_NOTA,
                                             {"nIdReceb": int(cabecalho["id_omie"])})
                    seguidas = 0
                except (ErroOmie, TypeError, ValueError):
                    # Uma nota que não abre não pode levar junto as que já
                    # entraram: conta, segue, e o log diz quantas ficaram.
                    falhas += 1
                    seguidas += 1
                    if seguidas >= FALHAS_SEGUIDAS:
                        raise
                    continue
                nota = mapeadores.recebimento_de_nfe(detalhe)
                # ⚠️ Pelo DETALHE quando a lista não disse. Sem a marca nem aqui
                # ("não sei"), a nota entra: deixar de fora uma compra por falta de
                # um campo seria pior que trazer uma nota antes da hora.
                if so_recebidas and nota.get("recebida") is False:
                    aguardando += 1
                    aguardando_desde = min(filter(None, (aguardando_desde, data)), default=None)
                    continue
                _id, nova = gravar_nota(cur, id_unidade, nota, detalhe)
                novas += 1 if nova else 0
                repetidas += 0 if nova else 1
            antigas += fora
            # Página inteira fora da janela: daqui para trás só fica mais velho.
            if fora == len(registros):
                break
    except ErroOmie as e:
        _registrar(cur, MODULO_NOTAS, LISTA_NOTAS, "ERRO", novas, e.mensagem,
                   cliente.modo, paginas)
        raise HTTPException(status_code=502, detail=f"Omie: {e.mensagem}")

    if so_recebidas:
        _lembrar_aguardando(cur, id_unidade, inicio, aguardando_desde)

    recado = f"{novas} nova(s), {repetidas} já existiam — {motivo}"
    if aguardando:
        recado += f"; {aguardando} ainda não recebida(s) no Omie, ficaram para depois"
    if atualizadas:
        recado += f"; {atualizadas} atualizada(s) com o ajuste do Omie"
    if desfeitas:
        recado += (f"; {len(desfeitas)} com o recebimento desfeito no Omie: estornada(s) e de "
                   "volta à conferência")
    # ⚠️ A travada entra na frase mesmo sendo "nada aconteceu": é justamente o
    # caso em que alguém precisa agir, e um silêncio aqui o esconderia.
    canceladas_lancadas = [t for t in travadas if "cancelada" in t["campos"]]
    if canceladas_lancadas:
        # ⚠️ O caso que mais pede ação: a mercadoria está no estoque daqui e a nota
        # não vale mais lá. Nada é estornado sozinho — o razão é de quem decide.
        recado += (f"; {len(canceladas_lancadas)} CANCELADA(S) no Omie e já lançada(s) "
                   "aqui — estorne a nota")
    if travadas:
        recado += f"; {len(travadas)} mudaram no Omie mas já estão lançadas"
    if falhas:
        recado += f"; {falhas} nota(s) sem detalhe"
    _registrar(cur, MODULO_NOTAS, LISTA_NOTAS,
               "OK" if novas or repetidas else "VAZIO", novas + repetidas,
               recado, cliente.modo, paginas)

    # Fornecedor que nasce da nota entra com nome e CNPJ e mais nada. Completar
    # agora custa uma chamada e evita a lista de fornecedores pela metade.
    # `apenas_completar`: a lista do Omie mistura cliente e fornecedor, e não é
    # aqui que se decide quem entra no cadastro.
    completados = 0
    if novas:
        try:
            completados = importar_fornecedores(
                cur, cliente, None, apenas_completar=True)["completados"]
        except Exception:
            # As notas já estão gravadas; falhar aqui desfaria o que deu certo.
            # O log de sincronização registra, e a importação manual resolve.
            _registrar(cur, "geral/clientes", "ListarClientes", "ERRO", 0,
                       "não deu para completar os fornecedores desta leva", cliente.modo)

    return {"novas": novas, "repetidas": repetidas, "atualizadas": atualizadas,
            "travadas": travadas, "desfeitas": desfeitas,
            "paginas": paginas, "modo": cliente.modo,
            "desde": inicio, "janela": motivo, "fornecedores_completados": completados,
            "fora_da_janela": antigas, "sem_detalhe": falhas,
            "aguardando_recebimento": aguardando,
            # Só preenchido quando a varredura parou no teto de páginas: sem
            # isso, "0 nova(s)" não se distingue de "não deu tempo de chegar lá".
            "faltou_varrer": truncou or None}


def _lancada_mudou_de_etapa(cur, cliente: ClienteOmie, mudanca: dict,
                            cabecalho: dict) -> dict | None:
    """A nota LANÇADA aqui cuja etapa mudou no Omie. Devolve o que aconteceu.

    🔑 **Pedido do dono (27/10/2026):** *"foi recebida, depois voltada para conferência,
    no sistema deve estornar e voltar para conferência, e depois quando recebida
    novamente no Omie, atualizar sozinha"*.
    - O detalhe decide (a lista pode não trazer `cRecebido`). **Estorna só quando ERA
      recebida e deixou de ser** — a nota lançada à mão antes de ser recebida lá
      (marca "N" guardada) não é estornada porque a etapa andou.
    - O estorno vai na DATA ORIGINAL de cada movimento; depois a nota é reescrita com o
      que o Omie tem (`atualizar_nota`, vínculos preservados) e fica na conferência.
      Recebida de novo, a etapa muda outra vez, a releitura grava a marca e o
      "lançar notas recebidas" a lança — sozinha.
    - ⚠️ **Período fechado: NÃO estorna**, e a nota vai para `travadas` com o motivo.
      Mexer num período fechado é decisão de gente.
    - Assina quem LIGOU a opção (`agenda_id_usuario`), como o lançamento automático.
    - Ainda recebida (a etapa andou entre etapas de recebida): só o `bruto` é trocado,
      para a mesma diferença não pedir o detalhe a cada busca.
    """
    try:
        detalhe = cliente.chamar(MODULO_NOTAS, ITENS_DA_NOTA,
                                 {"nIdReceb": int(cabecalho["id_omie"])})
    except (ErroOmie, TypeError, ValueError):
        return None
    nova = mapeadores.recebimento_de_nfe(detalhe)
    cur.execute("SELECT bruto FROM notas_entrada WHERE id = %s", (mudanca["id"],))
    antes = mapeadores.situacao_no_omie(_como_dict(cur.fetchone()["bruto"]))
    rotulo = {"id": mudanca["id"], "numero": cabecalho.get("numero"),
              "fornecedor": cabecalho.get("nome_emitente")}
    if not (antes["recebida"] is True and nova.get("recebida") is False
            and not nova.get("cancelada")):
        cur.execute("UPDATE notas_entrada SET bruto = %s WHERE id = %s",
                    (json.dumps(detalhe, default=str), mudanca["id"]))
        return {}
    cur.execute("""SELECT agenda_id_usuario FROM integracoes
                    WHERE id_unidade = (SELECT id_unidade FROM notas_entrada WHERE id = %s)
                      AND servico = 'OMIE'""", (mudanca["id"],))
    linha = cur.fetchone()
    id_usuario = linha["agenda_id_usuario"] if linha else None
    if not id_usuario:
        return {"travada": rotulo | {"campos": ["recebimento_desfeito"],
                                     "motivo": "ninguém assina o estorno automático — "
                                               "salve a integração de novo"}}
    cur.execute("SAVEPOINT desfazer_recebimento")
    try:
        estornados = estornar_lancamento(
            cur, mudanca["id"], id_usuario, na_data_original=True,
            motivo=f"Recebimento desfeito no Omie — estorno da nota #{mudanca['id']}")
        atualizar_nota(cur, mudanca["id"], nova, detalhe)
        cur.execute("RELEASE SAVEPOINT desfazer_recebimento")
    except HTTPException as e:
        cur.execute("ROLLBACK TO SAVEPOINT desfazer_recebimento")
        cur.execute("RELEASE SAVEPOINT desfazer_recebimento")
        return {"travada": rotulo | {"campos": ["recebimento_desfeito"],
                                     "motivo": str(e.detail)}}
    import auditoria
    auditoria.registrar(cur, id_usuario, "nota", mudanca["id"], "estornar",
                        depois={"movimentos": estornados, "automatico": True,
                                "motivo": "recebimento desfeito no Omie",
                                "etapa": mudanca["campos"]["etapa"]})
    return {"desfeita": rotulo | {"estornados": estornados}}


def conferir_notas(cur, id_unidade: int, cliente: ClienteOmie,
                   inicio: date, fim: date) -> dict:
    """As notas que o Omie tem no período contra as que existem aqui.

    Existe porque "0 novas" é ambíguo: pode ser que não haja nada novo, ou que a
    janela tenha passado por cima de uma nota lançada com atraso. Aqui a
    pergunta é outra — **quais** faltam, com número e emitente, para dar para ir
    atrás de cada uma.
    """
    do_omie: dict[str, dict] = {}
    try:
        for _dados, registros in cliente.paginar(
            MODULO_NOTAS, LISTA_NOTAS, "recebimentos", por_pagina=50,
            dialeto=DIALETO_HUNGARO, do_fim=True,
        ):
            # A lista vem da mais velha para a mais nova e não aceita filtro de
            # data: varre-se de trás e para-se quando a página inteira já é
            # anterior ao período. O corte é nosso — sem ele a conferência
            # atravessaria o histórico inteiro para comparar uma semana.
            antes_do_periodo = 0
            for bruto in reversed(registros):
                n = mapeadores.recebimento_de_nfe(bruto)
                data = n.get("data_entrada") or n.get("data_emissao")
                if data and _como_data(data) < inicio:
                    antes_do_periodo += 1
                    continue
                if data and _como_data(data) > fim:
                    continue
                chave = n.get("chave_nfe") or f"omie:{n.get('id_omie')}"
                do_omie[chave] = {
                    "chave_nfe": n.get("chave_nfe"),
                    "numero": n.get("numero"),
                    "emitente": n.get("nome_emitente"),
                    "data": data,
                    "valor_total": float(dec(n.get("valor_total"))),
                }
            if antes_do_periodo == len(registros):
                break
    except ErroOmie as e:
        raise HTTPException(status_code=502, detail=f"Omie: {e.mensagem}")

    cur.execute(
        """SELECT chave_nfe, id_omie, numero, nome_emitente, status,
                  coalesce(data_entrada, data_emissao) AS data
             FROM notas_entrada
            WHERE id_unidade = %s AND origem = 'OMIE'
              AND coalesce(data_entrada, data_emissao) BETWEEN %s AND %s""",
        (id_unidade, inicio, fim),
    )
    aqui = {(r["chave_nfe"] or f"omie:{r['id_omie']}"): dict(r) for r in cur.fetchall()}

    faltando = [v for k, v in do_omie.items() if k not in aqui]
    return {
        "inicio": inicio,
        "fim": fim,
        "no_omie": len(do_omie),
        "aqui": len(aqui),
        "faltando": sorted(faltando, key=lambda x: (x["data"] or date.min), reverse=True)[:100],
        "modo": cliente.modo,
        # Nota que existe aqui e não veio na lista do Omie: quase sempre é nota
        # cancelada lá depois de importada. Vale mostrar, não vale alarmar.
        "so_aqui": [
            {"numero": v["numero"], "emitente": v["nome_emitente"], "status": v["status"]}
            for k, v in aqui.items() if k not in do_omie
        ][:50],
    }


def _como_data(valor):
    """A data pode chegar como `date` ou como texto ISO, conforme o mapeador."""
    if isinstance(valor, date):
        return valor
    return date.fromisoformat(str(valor)[:10])


# Os campos que a sincronização COMPLETA — nunca sobrescreve.
#
# ⚠️ **Só o que está em branco.** É a mesma regra do importador de fornecedores,
# e pela mesma razão: reimportar não pode desfazer correção. Se alguém arrumou
# o nome, corrigiu o peso ou escolheu outra categoria aqui, foi porque o dado
# de lá estava errado — e a próxima sincronização apagaria o conserto.
#
# `nome` fica FORA de propósito: ele é o que mais se corrige à mão (o rodapé de
# tributos do DANFE já entrou em 59 cadastros), e completá-lo não faz sentido
# porque ele nunca está vazio.
_COMPLETAVEIS = ("codigo_barras", "ncm", "marca", "cest", "peso_liquido", "peso_bruto",
                 "estoque_minimo")


def _categoria_da_familia(cur, familia: str | None, cache: dict[str, int]) -> int | None:
    """A família do Omie vira categoria aqui, criada na primeira vez que aparece.

    ⚠️ **É a classificação que a casa já fez do outro lado.** Numa conta real,
    2.189 produtos vieram com NCM e NENHUM com categoria — e sem categoria o CMV
    por grupo e a curva ABC não separam nada. A família é a resposta que já
    existia; deixá-la para trás obrigava a classificar dois mil itens à mão.
    """
    if not familia:
        return None
    chave = familia.strip().lower()
    if not chave:
        return None
    if chave in cache:
        return cache[chave]

    cur.execute("SELECT id FROM categorias WHERE lower(nome) = %s", (chave,))
    linha = cur.fetchone()
    if not linha:
        cur.execute(
            "INSERT INTO categorias (nome, tipo) VALUES (%s, 'INSUMO') RETURNING id",
            (familia.strip()[:80],),
        )
        linha = cur.fetchone()
    cache[chave] = linha["id"]
    return cache[chave]


def _completar_produto(cur, id_produto: int, p: dict, id_categoria: int | None,
                       um_omie: str | None = None) -> bool:
    """Preenche no produto o que está em branco. Devolve se mexeu em algo.

    O `coalesce(coluna, %s)` faz a regra no próprio UPDATE: coluna preenchida
    fica como está, coluna nula recebe o valor de fora. Conferir antes em
    Python custaria um SELECT por produto — são milhares.

    🔑 **`um_omie` é a exceção: ela SOBRESCREVE.** As outras colunas são desta
    casa e o Omie só as completa; `um_omie` é um fato sobre o outro lado — em
    que unidade o produto está cadastrado LÁ. Se lá trocaram de UN para KG, o
    CMC que vem junto passou a ser por quilo, e guardar a unidade antiga faria
    o custo entrar dividido por cinco. Por isso entra como atribuição, com a
    condição "está diferente" — que também mantém o UPDATE fora do caminho
    quando nada mudou.
    """
    campos = {c: p.get(c) for c in _COMPLETAVEIS if p.get(c) is not None}
    if id_categoria:
        campos["id_categoria"] = id_categoria
    if p.get("descricao_detalhada"):
        campos["observacao"] = p["descricao_detalhada"]
    if not campos and not um_omie:
        return False

    sets = [f"{c} = coalesce({c}, %s)" for c in campos]
    condicoes = [f"{c} IS NULL" for c in campos]
    # ⚠️ Os valores do SET vêm antes do `id` e os da condição depois — a ordem é
    # a da frase, não a dos campos.
    do_set, da_condicao = [*campos.values()], []
    if um_omie:
        sets.append("um_omie = %s")
        condicoes.append("um_omie IS DISTINCT FROM %s")
        do_set.append(um_omie)
        da_condicao.append(um_omie)
    cur.execute(
        f"UPDATE produtos SET {', '.join(sets)}, sincronizado_em = now() "
        f"WHERE id = %s AND ({' OR '.join(condicoes)})",
        [*do_set, id_produto, *da_condicao],
    )
    return cur.rowcount > 0


TETO_DO_CATALOGO = 200   # páginas de 50: 10.000 produtos


def _do_catalogo_ja_existe(cur, codigo_omie) -> int | None:
    """O produto daqui que já é este do Omie: a coluna e depois os apelidos.

    🔑 **A COLUNA e depois os APELIDOS** — e sem o segundo o duplicado renascia por
    esta porta. Ao juntar dois cadastros do mesmo abacate, o código do absorvido vira
    apelido e a coluna dele é zerada: só a coluna não achava mais nada e o catálogo
    criava um rascunho novo, desfazendo o trabalho de juntar.
    ⚠️ Sem `AND ativo`, ao contrário da cascata: aqui a pergunta é "este produto do
    Omie já existe aqui?", e cadastro inativo existe — completá-lo é certo, duplicá-lo não.
    """
    cur.execute("SELECT id FROM produtos WHERE codigo_omie = %s", (codigo_omie,))
    existente = cur.fetchone()
    if not existente:
        cur.execute(
            """SELECT id_produto AS id FROM codigos_externos
                WHERE sistema = %s AND codigo = %s""",
            (vinculo.SISTEMA_PRODUTO, str(codigo_omie)),
        )
        existente = cur.fetchone()
    return existente["id"] if existente else None


def novos_do_catalogo(cur, cliente: ClienteOmie) -> dict:
    """Os produtos do catálogo do Omie que ainda não existem aqui. Não grava nada.

    🔑 **O botão Importar do cadastro de produtos** (pedido do dono, 22/10/2026): a busca
    mostra os novos com uma caixa marcada em cada, e só os que ficarem marcados nascem
    (`importar_catalogo(..., so_codigos=...)`).
    """
    lista: list[dict] = []
    truncou: dict = {}

    def parou_no_teto(trazidos, total):
        truncou.update({"trazidos": trazidos, "total_no_omie": total})

    try:
        for _dados, registros in cliente.paginar(
            "geral/produtos", "ListarProdutos", "produto_servico_cadastro",
            # ⚠️ Os mesmos filtros e o mesmo teto do `importar_catalogo`: sem eles a busca
            # devolveria zero onde há dois mil (ver lá).
            param={"apenas_importado_api": "N", "filtrar_apenas_omiepdv": "N"},
            maximo=TETO_DO_CATALOGO, ao_truncar=parou_no_teto,
        ):
            for bruto in registros:
                p = mapeadores.produto_do_catalogo(bruto)
                if not p["codigo_omie"] or _do_catalogo_ja_existe(cur, p["codigo_omie"]):
                    continue
                lista.append({"codigo": str(p["codigo_omie"]), "codigo_omie": p["codigo"],
                              "nome": p["nome"], "um": p["um"], "familia": p["familia"],
                              "ncm": p["ncm"]})
    except ErroOmie as e:
        raise HTTPException(status_code=502, detail=f"Omie: {e.mensagem}")
    lista.sort(key=lambda x: (x["nome"] or "").lower())
    return {"novos": lista, "modo": cliente.modo, "faltou_varrer": truncou or None}


def importar_catalogo(cur, cliente: ClienteOmie, id_usuario: int,
                      so_codigos: set[str] | None = None) -> dict:
    """Traz o catálogo do Omie como **rascunho**.

    🔑 **`so_codigos` é a escolha do botão Importar** (22/10/2026): só esses nascem, e o
    resto do catálogo nem se completa — quem marcou alguns não pediu a varredura inteira.

    É o jeito mais barato de nascer com centenas de insumos cadastrados. Rascunho
    não entra no estoque enquanto não tiver unidade e fator — a trava que protege
    o custo.

    ⚠️ **`filtrar_apenas_omiepdv: "N"` não é opcional.** Sem ele, o
    `ListarProdutos` de uma conta real devolveu **zero** produto onde havia
    2.198 — e "0 criado(s)" não se distingue de "a conta não tem catálogo".
    O padrão do Omie devolve só o que veio do PDV dele.
    """
    criados, atualizados, paginas, sem_unidade = 0, 0, 0, 0
    completados = 0
    # Cache de família → categoria: uma conta real tem dezenas de famílias e
    # milhares de produtos, e uma consulta por produto seria uma por linha.
    categorias: dict[str, int] = {}
    truncou: dict = {}

    def parou_no_teto(trazidos, total):
        truncou.update({"trazidos": trazidos, "total_no_omie": total})

    try:
        for _dados, registros in cliente.paginar(
            "geral/produtos", "ListarProdutos", "produto_servico_cadastro",
            param={"apenas_importado_api": "N", "filtrar_apenas_omiepdv": "N"},
            # ⚠️ **O teto padrão (60 páginas de 50) são 3.000 produtos**, e o
            # catálogo do cliente já passava de 2.200 em setembro: no dia em que
            # cruzar, os cadastros MAIS NOVOS — os das últimas páginas — deixam de
            # vir, que é exatamente o produto que a nota de hoje traz. 200 páginas
            # dão 10.000, e `faltou_varrer` continua dizendo se nem isso bastou.
            maximo=TETO_DO_CATALOGO,
            ao_truncar=parou_no_teto,
        ):
            paginas += 1
            for bruto in registros:
                p = mapeadores.produto_do_catalogo(bruto)
                if not p["codigo_omie"]:
                    continue
                # ⚠️ Antes de tudo: o que não foi escolhido não conta nem cria categoria.
                if so_codigos is not None and str(p["codigo_omie"]) not in so_codigos:
                    continue
                # ⚠️ A unidade do fornecedor pode não existir na casa (um
                # catálogo real trouxe "M", de metro). Deixar entrar rebentava a
                # chave estrangeira e derrubava a importação INTEIRA — 2.198
                # produtos parados por um. Sem unidade conhecida, o produto
                # nasce sem ela: é rascunho, e rascunho existe justamente para
                # lembrar que alguém precisa conferir unidade e fator.
                # 🔑 **A unidade do Omie fica guardada MESMO quando não serve
                # aqui.** `um_estoque` só aceita sigla que existe na casa; já
                # `um_omie` é uma anotação sobre o outro lado, e o "M" de metro
                # que não vira unidade daqui continua sendo a unidade em que o
                # CMC de lá está. Por isso ela sai do bruto, antes da checagem.
                um_omie = (p["um"] or "").strip().upper()[:6] or None
                if p["um"]:
                    # 🔑 **Pelo de-para** (23/10/2026, juntar unidades): "UN1" juntada em
                    # UN deixou de ser unidade e virou apelido — sem traduzir aqui, o
                    # produto novo do Omie nasceria sem unidade, ou pior, a importação
                    # pediria para recriar a UN1 que a casa acabou de tirar.
                    resolvida = unidade_apelidos.resolver(cur, p["um"])
                    if resolvida:
                        p["um"] = resolvida
                    else:
                        sem_unidade += 1
                        p["um"] = None
                id_existente = _do_catalogo_ja_existe(cur, p["codigo_omie"])
                existente = {"id": id_existente} if id_existente else None
                if existente and so_codigos is not None:
                    # Nasceu entre a busca e o clique: já está aqui, nada a criar.
                    atualizados += 1
                    continue
                id_categoria = _categoria_da_familia(cur, p["familia"], categorias)
                if existente:
                    # ⚠️ **Produto que já existe passou a RECEBER o que falta.**
                    # Antes esta linha só contava "atualizado" e seguia sem
                    # escrever nada — e era por isso que o EAN, o NCM e a marca
                    # ficavam vazios aqui enquanto estavam preenchidos lá:
                    # quem foi criado antes de o campo ser mapeado, ou criado a
                    # partir do item da nota, nunca mais era completado.
                    if _completar_produto(cur, existente["id"], p, id_categoria, um_omie):
                        completados += 1
                    atualizados += 1
                    continue
                cur.execute(
                    """INSERT INTO produtos (codigo, nome, tipo, um_estoque, um_omie, ncm,
                                             codigo_barras,
                                             codigo_omie, marca, cest, peso_liquido, peso_bruto,
                                             estoque_minimo, id_categoria, observacao,
                                             sincronizado_em, origem, status, controla_estoque,
                                             criado_por)
                       VALUES (%s, %s, 'INSUMO', %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                               now(), 'OMIE', 'RASCUNHO', true, %s)
                       ON CONFLICT DO NOTHING RETURNING id""",
                    (p["codigo"] or f"OMIE-{p['codigo_omie']}", p["nome"], p["um"], um_omie,
                     p["ncm"],
                     p["codigo_barras"], p["codigo_omie"], p["marca"], p["cest"],
                     p["peso_liquido"], p["peso_bruto"], p["estoque_minimo"], id_categoria,
                     p["descricao_detalhada"], id_usuario),
                )
                if cur.fetchone():
                    criados += 1
    except ErroOmie as e:
        _registrar(cur, "geral/produtos", "ListarProdutos", "ERRO", criados, e.mensagem,
                   cliente.modo, paginas)
        raise HTTPException(status_code=502, detail=f"Omie: {e.mensagem}")

    _registrar(cur, "geral/produtos", "ListarProdutos", "OK", criados + atualizados,
               f"{criados} criado(s) em rascunho, {completados} completado(s)",
               cliente.modo, paginas)
    return {"criados": criados, "ja_existiam": atualizados,
            # Quantos JÁ EXISTIAM e ganharam campo que estava vazio — EAN,
            # marca, peso, categoria. É o número que explica por que reimportar
            # deixou de ser inútil.
            "completados": completados,
            "categorias_usadas": len(categorias),
            "sem_unidade": sem_unidade, "modo": cliente.modo,
            # Preenchido só quando a varredura parou no teto: sem isso, "992
            # criado(s)" não se distingue de "o catálogo tem 992".
            "faltou_varrer": truncou or None}


# O que o Omie sabe do fornecedor e vale a pena trazer. Fica de fora o que é
# decisão da casa (prazo de entrega, pedido mínimo, dias de entrega): isso o
# dono negocia, não vem de cadastro fiscal.
CAMPOS_FORNECEDOR = ("nome_fantasia", "email", "telefone", "cidade", "uf")


def _completar_fornecedor(cur, atual: dict, vindo: dict) -> bool:
    """Preenche só o que está em branco aqui. Devolve se mexeu em algo.

    Nunca sobrescreve: o telefone que alguém digitou porque o do Omie estava
    desatualizado é mais confiável que o do Omie. Importar duas vezes não pode
    desfazer correção feita à mão.
    """
    mudancas = {c: vindo.get(c) for c in CAMPOS_FORNECEDOR
                if vindo.get(c) and not atual.get(c)}
    if vindo.get("codigo_omie") and not atual.get("codigo_omie"):
        mudancas["codigo_omie"] = vindo["codigo_omie"]
    # Nome genérico ("Fornecedor 12345678000195") é o que a nota cria quando não
    # veio o nome: esse vale trocar pela razão social de verdade.
    if vindo.get("nome") and (atual.get("nome") or "").startswith("Fornecedor "):
        mudancas["nome"] = vindo["nome"]
    if not mudancas:
        return False
    campos = ", ".join(f"{c} = %s" for c in mudancas)
    cur.execute(f"UPDATE fornecedores SET {campos} WHERE id = %s",
                (*mudancas.values(), atual["id"]))
    return True


def importar_fornecedores(cur, cliente: ClienteOmie, id_usuario: int,
                          apenas_completar: bool = False,
                          tag: str | None = "Fornecedor") -> dict:
    """Traz o cadastro de fornecedores do Omie.

    Faz duas coisas de uma vez: cria quem não existe aqui e **completa** quem já
    existe — os que nasceram da nota entram com nome e CNPJ e mais nada, e o
    Omie tem cidade, telefone e e-mail.

    ⚠️ **No Omie, cliente e fornecedor moram na mesma lista**, separados por
    ETIQUETA. Sem filtrar, uma conta real trouxe 888 pessoas físicas — os
    clientes da casa — para o cadastro de fornecedores. O filtro vai no
    SERVIDOR (`clientesFiltro.tags`): numa conta de 919 cadastros ele desce 648,
    e o que não é fornecedor nem trafega.

    `tag=None` traz todo mundo, para a conta que não usa etiqueta — e aí a
    responsabilidade de separar é de quem configurou.
    """
    criados, completados, ja_ok, paginas = 0, 0, 0, 0
    filtro = {"clientesFiltro": {"tags": [{"tag": tag}]}} if tag else {}
    try:
        for _dados, registros in cliente.paginar(
            "geral/clientes", "ListarClientes", "clientes_cadastro", param=filtro,
        ):
            paginas += 1
            for bruto in registros:
                f = mapeadores.fornecedor_do_cadastro(bruto)
                cnpj = f.get("cnpj")
                atual = None
                if cnpj:
                    cur.execute(
                        "SELECT * FROM fornecedores WHERE regexp_replace(coalesce(cnpj,''),"
                        " '[^0-9]', '', 'g') = %s", (cnpj,))
                    atual = cur.fetchone()
                if not atual and f.get("nome"):
                    cur.execute("SELECT * FROM fornecedores WHERE lower(nome) = lower(%s)",
                                (f["nome"],))
                    atual = cur.fetchone()

                if atual:
                    if _completar_fornecedor(cur, dict(atual), f):
                        completados += 1
                    else:
                        ja_ok += 1
                    continue

                if apenas_completar:
                    continue
                cur.execute(
                    """INSERT INTO fornecedores (nome, nome_fantasia, cnpj, email, telefone,
                                                 cidade, uf, codigo_omie, criado_por)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                       ON CONFLICT DO NOTHING RETURNING id""",
                    (f["nome"], f.get("nome_fantasia"), cnpj, f.get("email"), f.get("telefone"),
                     f.get("cidade"), f.get("uf"), f.get("codigo_omie"), id_usuario),
                )
                if cur.fetchone():
                    criados += 1
    except ErroOmie as e:
        _registrar(cur, "geral/clientes", "ListarClientes", "ERRO", criados, e.mensagem,
                   cliente.modo, paginas)
        raise HTTPException(status_code=502, detail=f"Omie: {e.mensagem}")

    _registrar(cur, "geral/clientes", "ListarClientes", "OK", criados + completados,
               f"{criados} criado(s), {completados} completado(s)", cliente.modo, paginas)
    return {"criados": criados, "completados": completados, "ja_estavam": ja_ok,
            "tag": tag, "modo": cliente.modo}


def _custear_vendas_sem_custo(cur) -> int:
    """Dá custo às vendas antigas que entraram valendo ZERO. Devolve quantas.

    🔑 **Trazer o custo para o produto consertava metade do problema** (pedido do
    dono, 03/09/2026). O item de venda guarda o custo CONGELADO do dia em que a
    venda aconteceu; os que entraram antes de existir custo ficaram com nada, e
    contam zero no CMV teórico — que é exatamente o que faz o food cost sair bom
    demais sem nada denunciando. Medido na base: 2.121 de 2.122 itens sem custo.

    🔑 **É a MESMA regra que o vínculo de cadastros já aplica** (`fundir`): só
    quem está sem custo é tocado. Item com número guarda o que se sabia no dia
    da venda — sobrescrevê-lo reescreveria história que estava certa.

    ⚠️ **Varre TODOS os itens sem custo, não só os dos produtos que acabaram de
    receber referência** — e a diferença é a razão de existir desta função. O
    custo do Omie cai nos INSUMOS comprados; quem foi vendido são os itens do
    cardápio, que são outros cadastros. Medido na base: dos 215 produtos
    vendidos, ZERO recebeu referência. O ganho chega ao prato pela FICHA, cujos
    insumos agora têm custo — filtrar pelos produtos da carga devolvia sempre
    zero, e o recálculo parecia não funcionar.

    ⚠️ **Mês FECHADO fica de fora, e essa é a fronteira que não se cruza.** Ele
    já foi ao contador. O relatório dele até sobreviveria (o fechamento congela
    `cmv_teorico` e a movimentação por produto), mas reescrever as linhas por
    baixo faz o número congelado deixar de se reproduzir a partir dos dados — e
    se alguém reabrir o período, ele muda sozinho, sem ninguém ter pedido. É a
    mesma trava que o lançamento retroativo de estoque já respeita.

    ⚠️ **A origem vai GRAVADA no item** (`origem_custo`). A referência é o
    degrau mais fraco da cascata: é o que outro sistema acha, não o que a casa
    pagou. Congelar um palpite dentro do CMV de um mês passado só é aceitável
    porque a linha diz que é um palpite — as telas de venda e de CMV já nomeiam
    a origem em português. Sem essa marca, isto não deveria existir.
    """
    from services import cmv as motor

    # ⚠️ A loja sai da VENDA, não da matriz: `custo_teorico_do_produto` resolve
    # o médio da loja, e usar a errada gravaria no item o custo de outra casa.
    cur.execute(
        """SELECT vi.id, vi.id_produto, v.id_unidade
             FROM venda_itens vi
             JOIN vendas v ON v.id = vi.id_venda
            WHERE vi.custo_ficha_unitario IS NULL
              AND vi.id_produto IS NOT NULL
              AND NOT v.cancelada
              AND NOT EXISTS (
                    SELECT 1 FROM cmv_fechamentos f
                     WHERE f.id_unidade = v.id_unidade AND f.status = 'FECHADO'
                       AND v.data BETWEEN f.inicio AND f.fim)
            ORDER BY vi.id""",
    )
    itens = [dict(r) for r in cur.fetchall()]
    if not itens:
        return 0

    # Um custo por (produto, loja): a mesma venda repete o produto muitas vezes,
    # e resolver a cascata por linha custaria uma varredura de ficha por item.
    cache: dict[tuple[int, int], tuple] = {}
    feitos = 0
    for item in itens:
        chave = (item["id_produto"], item["id_unidade"])
        if chave not in cache:
            cache[chave] = motor.custo_teorico_do_produto(
                cur, item["id_produto"], id_unidade=item["id_unidade"])
        custo, origem = cache[chave]
        # ⚠️ Custo nulo continua nulo — não vira zero. Zero é uma afirmação, e é
        # justamente a que se está corrigindo aqui.
        if custo is None:
            continue
        cur.execute(
            """UPDATE venda_itens SET custo_ficha_unitario = %s, origem_custo = %s
                WHERE id = %s""",
            (custo, origem, item["id"]),
        )
        feitos += 1
    return feitos


def _trocaram_a_unidade(cur) -> set[str]:
    """Os produtos cuja unidade de estoque JÁ foi mexida aqui dentro.

    🔑 **É a prova de que a suposição não vale.** Quando `um_omie` é nula (todo
    cadastro anterior à migração 071), a saída barata seria supor que a unidade
    de lá é a daqui — o que é verdade para quem nasceu da importação e nunca foi
    tocado. Mas é exatamente a suposição que criou o defeito: a MANTEIGA nasceu
    em UN, alguém a passou para KG, e o CMC do bloco de 5 kg entrou como se
    fosse por quilo.

    A auditoria já guarda o evento — tanto a `troca_de_unidade` quanto o
    `atualizar` do produto gravam `um_estoque` no antes e no depois. Quem está
    nesta lista e não tem `um_omie` fica de fora da carga, com o motivo à
    vista; uma reimportação do catálogo preenche a unidade e destrava.
    """
    # ⚠️ Devolve TEXTO, sem `::int`. `id_entidade` é varchar e serve a todas as
    # entidades; um cast dentro do WHERE pode ser avaliado antes do filtro que o
    # protege, e aí a consulta estoura por causa de uma linha de outra entidade.
    cur.execute(
        """SELECT DISTINCT id_entidade
             FROM auditoria
            WHERE entidade = 'produto'
              AND (acao = 'troca_de_unidade'
                   OR (antes ? 'um_estoque' AND depois ? 'um_estoque'
                       AND antes->>'um_estoque' IS DISTINCT FROM depois->>'um_estoque'))"""
    )
    return {r["id_entidade"] for r in cur.fetchall()}


def _cmc_na_unidade_daqui(cur, id_produto: int, p: dict, cmc: Decimal, ums: dict,
                          trocaram: set[str]) -> tuple[Decimal | None, str]:
    """O CMC do Omie, convertido para a unidade em que ESTA casa estoca.

    🔑 **O `ListarPosEstoque` manda o número e não manda a unidade** (15/09/2026,
    relatado pelo dono: *"o custo também ficou estranho"*). Ele é por unidade de
    lá; o custo daqui é por `um_estoque`. Enquanto as duas coincidem — o caso de
    quem nasceu da importação e ficou como veio — não há o que fazer. Quando
    divergem, gravar o número cru multiplica o custo pelo tamanho da embalagem:
    a MANTEIGA SEM SAL ficou a R$ 315,00/KG, que é o preço do bloco de 5 kg.

    A conversão é a MESMA da nota (`custos.converter_para_estoque`): embalagem
    do produto primeiro, grandeza depois. E é uma DIVISÃO — quantas unidades de
    estoque cabem em uma de lá: R$ 315,00 o pacote ÷ 5 kg no pacote = R$ 63,00
    o quilo.

    ⚠️ **Sem caminho de conversão, devolve nada.** Recusar a linha e dizer por
    quê é melhor que gravar um número cuja unidade ninguém sabe: custo errado
    não se anuncia, ele só sai na margem meses depois.
    """
    # ⚠️ A unidade do Omie passa pelo de-para: o CMC de um produto em "UN1" é por UN
    # depois que a casa juntou as duas — sem isso o custo seria recusado como
    # "sem caminho de conversão" entre duas unidades que são a mesma.
    um_omie = (unidade_apelidos.resolver(cur, p.get("um_omie"))
               or (p.get("um_omie") or "")).strip().upper()
    um_aqui = (p.get("um_estoque") or "").strip().upper()
    if not um_aqui:
        return None, "o produto ainda não tem unidade de estoque aqui"
    if not um_omie:
        if str(id_produto) in trocaram:
            return None, ("a unidade daqui já foi trocada e a do Omie é desconhecida — "
                          "reimporte o catálogo antes de trazer o custo")
        return cmc, "mesma"
    if um_omie == um_aqui:
        return cmc, "mesma"
    cabem, como = custos.converter_para_estoque(cur, Decimal(1), id_produto, um_omie,
                                                um_aqui, ums)
    if not cabem or cabem <= 0:
        return None, (f"o Omie custeia em {um_omie} e aqui o estoque é em {um_aqui} — "
                      f"cadastre quantos {um_aqui} cabem em 1 {um_omie}")
    return (cmc / cabem).quantize(CASAS_CUSTO), como


def custos_iniciais(cur, cliente: ClienteOmie, id_usuario: int | None = None,
                    aplicar: bool = False) -> dict:
    """Traz o custo médio do Omie para os produtos que aqui não têm custo nenhum.

    🔑 **O problema, medido na base em 01/09/2026: 2.323 produtos ativos que
    controlam estoque sem custo algum** — nunca entrou nota deles aqui e não há
    preço de fornecedor. Sem custo não há ficha, nem CMV teórico, nem margem: o
    prato entra na conta valendo zero e o food cost sai bom demais, calado. O
    Omie já sabe o número (o CMC da posição de estoque), e trazê-lo destrava a
    conta para todos de uma vez.

    ⚠️ **É REFERÊNCIA, não movimento.** Nada aqui cria saldo nem entra no razão:
    o CMV real continua saindo do que a casa comprou e contou. Fosse movimento,
    uma carga errada não se apagaria — o razão é append-only —, e 2.323 linhas
    erradas entrariam no CMV do período em que a carga fosse feita.

    ⚠️ **Só quem NÃO tem custo.** Nunca sobrescreve o médio do razão (que é o
    que a casa pagou de verdade, com o frete desta casa rateado dentro) nem o
    último preço negociado com o fornecedor. Rodar de novo só alcança quem
    continua sem — é o mesmo "completa o que está em branco" do importador de
    fornecedores e do de produtos.

    ⚠️ **CMC zero é PULADO.** Zero não é um custo: é o Omie dizendo que não
    sabe, e gravá-lo faria a ficha calcular com um número inventado — pior que
    calcular sem, porque o "sem_custo" some do aviso.

    ⚠️ **O CMC vem na unidade de LÁ, e é convertido para a daqui** antes de
    gravar (`_cmc_na_unidade_daqui`). Sem isso, um produto que esta casa passou
    a estocar em quilo recebia o preço do pacote inteiro — foi o que fez a
    MANTEIGA SEM SAL valer R$ 315,00/KG. Quando a conversão não existe, a linha
    é RECUSADA e o motivo vai na resposta: melhor um custo que falta do que um
    que mente.

    ⚠️ **O de-para é o mesmo da nota** (`vinculo.por_codigo_omie`): a coluna e
    depois os apelidos. Um cadastro que absorveu o duplicado responde pelos
    códigos dos dois, e olhar só a coluna deixaria o principal de fora.

    `aplicar=False` é a PRÉVIA — mesma varredura, sem gravar. Ela existe porque
    2.323 produtos é grande demais para se descobrir o efeito depois.
    """
    achados: list[dict] = []
    # As linhas que o Omie sabia custear e esta casa recusou, com o porquê de
    # cada uma. Vão na resposta: um "conferidos 2.198, aplicados 1.900" sem
    # dizer o que houve com as outras 298 é um silêncio pior que um erro.
    sem_conversao: list[dict] = []
    vistos = 0
    sem_cadastro = 0
    ja_tem_custo = 0
    sem_cmc = 0
    truncou = {"foi": False}
    ums = _ums(cur)
    trocaram = _trocaram_a_unidade(cur)

    def marcar(trazidos, total):
        truncou["foi"] = True
        truncou["trazidos"], truncou["total"] = trazidos, total

    try:
        for _dados, registros in cliente.paginar(
            "estoque/consulta", "ListarPosEstoque", "produtos",
            dialeto=DIALETO_POSICAO, por_pagina=200, maximo=30, ao_truncar=marcar,
        ):
            for bruto in registros:
                pos = mapeadores.posicao_de_estoque(bruto)
                if not pos["codigo_omie"]:
                    continue
                vistos += 1
                id_produto = vinculo.por_codigo_omie(cur, pos["codigo_omie"])
                if not id_produto:
                    sem_cadastro += 1
                    continue
                if not pos["cmc"] or pos["cmc"] <= 0:
                    sem_cmc += 1
                    continue

                # ⚠️ Pergunta pela MESMA cascata que a ficha usa — e sem loja,
                # porque a referência é da rede: o custo que veio de fora não é
                # de uma prateleira, é do produto.
                atual, origem = custos.custo_do_insumo(cur, id_produto)
                if atual is not None and origem != "referencia":
                    ja_tem_custo += 1
                    continue

                cur.execute("SELECT codigo, nome, um_estoque, um_omie, "
                            "custo_referencia_origem FROM produtos "
                            "WHERE id = %s", (id_produto,))
                p = cur.fetchone()
                # ⚠️ **Referência sobrescreve referência — menos a DIGITADA.** O
                # custo que alguém informou à mão no cadastro (`MANUAL`) é uma
                # afirmação de quem conhece o produto; o CMC é o que outro sistema
                # acha. É para isto que `custo_referencia_origem` existe.
                if atual is not None and p["custo_referencia_origem"] == "MANUAL":
                    ja_tem_custo += 1
                    continue
                custo, como = _cmc_na_unidade_daqui(cur, id_produto, p, dec(pos["cmc"]),
                                                    ums, trocaram)
                if custo is None:
                    sem_conversao.append({
                        "id_produto": id_produto, "codigo": p["codigo"],
                        "produto": p["nome"], "custo_omie": float(pos["cmc"]),
                        "um_omie": p["um_omie"], "um_estoque": p["um_estoque"],
                        "motivo": como,
                    })
                    continue
                achados.append({
                    "id_produto": id_produto,
                    "codigo": p["codigo"],
                    "produto": p["nome"],
                    "codigo_omie": pos["codigo_omie"],
                    "custo_omie": float(pos["cmc"]),
                    # O número que vai ser GRAVADO, já por unidade de estoque
                    # daqui — e de onde saiu a conta. Quando a unidade é a
                    # mesma dos dois lados os dois valores coincidem, e é por
                    # isso que a prévia mostra os dois: a diferença entre eles
                    # é a única coisa que denuncia uma embalagem errada.
                    "custo": float(custo),
                    "um_omie": p["um_omie"],
                    "um_estoque": p["um_estoque"],
                    "conversao": como,
                    # Já tinha referência de uma rodada anterior? A linha diz, e
                    # o número novo substitui — referência sobrescreve
                    # referência, nunca custo de verdade.
                    "ja_era_referencia": origem == "referencia",
                })
    except ErroOmie as e:
        raise HTTPException(status_code=502, detail=f"Omie: {e.mensagem}")

    vendas_recalculadas = 0
    if aplicar and achados:
        for a in achados:
            cur.execute(
                """UPDATE produtos
                      SET custo_referencia = %s, custo_referencia_em = now(),
                          custo_referencia_origem = 'OMIE'
                    WHERE id = %s""",
                (a["custo"], a["id_produto"]),
            )
    if aplicar:
        # ⚠️ Fora do `if achados`: mesmo sem produto novo recebendo referência,
        # a carga anterior pode ter dado custo a um insumo cuja ficha custeia um
        # prato vendido. Amarrar o recálculo aos achados desta rodada deixaria
        # esse caso para sempre em zero.
        vendas_recalculadas = _custear_vendas_sem_custo(cur)

    achados.sort(key=lambda x: -x["custo"])
    sem_conversao.sort(key=lambda x: -x["custo_omie"])
    return {
        "linhas": achados[:500],
        "produtos": len(achados),
        # ⚠️ Fica ao lado das linhas aplicadas, não num canto: é a fila de
        # cadastro que destrava o custo desses produtos.
        "sem_conversao": sem_conversao[:500],
        "nao_convertidos": len(sem_conversao),
        # Quantos itens de venda antigos deixaram de contar ZERO no CMV
        # teórico. Sem este número, trazer o custo consertava metade do
        # problema e escondia a outra.
        "vendas_recalculadas": vendas_recalculadas,
        "conferidos": vistos,
        "sem_cadastro_aqui": sem_cadastro,
        "ja_tinham_custo": ja_tem_custo,
        "sem_custo_no_omie": sem_cmc,
        "aplicado": bool(aplicar),
        "truncado": truncou["foi"],
        "message": (
            (f"{len(achados)} produto(s) receberam custo de referência do Omie"
             if aplicar else
             f"{len(achados)} produto(s) receberiam custo de referência do Omie")
            + f" — {vistos} conferido(s)"
            + (f", {ja_tem_custo} já tinham custo" if ja_tem_custo else "")
            + (f", {sem_cadastro} sem cadastro aqui" if sem_cadastro else "")
            + (f", {sem_cmc} sem custo no Omie" if sem_cmc else "")
            + (f", {len(sem_conversao)} sem conversão de unidade"
               if sem_conversao else "")
            # 🔑 O número das VENDAS entra na frase: sem ele, "1.971 produtos
            # receberam custo" não diz que 2.121 itens de venda deixaram de
            # contar zero no CMV teórico — que é o efeito que interessa.
            + (f". {vendas_recalculadas} item(ns) de venda antigos deixaram de "
               "contar zero no CMV teórico" if vendas_recalculadas else "")
            + (". A varredura parou no teto de páginas — há mais no Omie."
               if truncou["foi"] else "")
        ),
    }


def conferir_estoque(cur, cliente: ClienteOmie, so_divergentes: bool = True) -> dict:
    """Saldo e custo médio daqui × posição de estoque do Omie.

    Divergência quer dizer que alguma entrada não foi conciliada de um dos lados
    — e é a conferência cruzada mais barata que existe, porque o Omie já mantém
    o número por outros motivos.

    ⚠️ **`ListarPosEstoque` tem um dialeto de paginação SÓ DELE**
    (`DIALETO_POSICAO`): aceita `nPagina`, recusa `nRegistrosPorPagina` e quer
    `nRegPorPagina`. Com o dialeto errado, **toda** chamada voltava "Tag [PAGINA]
    não faz parte da estrutura" — a conferência nunca funcionou, e cada recusa
    gastava cota.

    ⚠️ **O de-para é `nCodProd` → `produtos.codigo_omie`**, nunca `cCodigo`: esse
    é o código da CASA registrado no Omie, e comparar com `codigo_omie` não casa
    nunca. O sintoma seria pior que o erro — lista vazia, que se lê como "está
    tudo certo".

    ⚠️ **Só compara produto que existe DOS DOIS LADOS.** Produto do Omie que não
    tem cadastro aqui não é divergência: é catálogo que ninguém importou, e
    contá-lo encheria a lista de linhas sem ação possível. O resumo diz quantos
    foram por esse caminho, para o número não sumir.
    """
    linhas: list[dict] = []
    vistos = 0
    sem_cadastro = 0
    truncou = {"foi": False}

    def marcar(trazidos, total):
        truncou["foi"] = True
        truncou["trazidos"], truncou["total"] = trazidos, total

    try:
        for _dados, registros in cliente.paginar(
            "estoque/consulta", "ListarPosEstoque", "produtos",
            dialeto=DIALETO_POSICAO, por_pagina=200, maximo=30, ao_truncar=marcar,
        ):
            for bruto in registros:
                pos = mapeadores.posicao_de_estoque(bruto)
                if not pos["codigo_omie"]:
                    continue
                vistos += 1
                cur.execute(
                    """SELECT p.id, p.codigo, p.nome, p.um_estoque,
                              coalesce(sum(s.quantidade), 0) AS saldo,
                              CASE WHEN coalesce(sum(s.quantidade), 0) > 0
                                   THEN sum(s.quantidade * s.custo_medio) / sum(s.quantidade)
                                   ELSE 0 END AS custo_medio
                         FROM produtos p
                         LEFT JOIN estoque_saldos s ON s.id_produto = p.id
                        WHERE p.codigo_omie = %s
                        GROUP BY p.id, p.codigo, p.nome, p.um_estoque""",
                    (pos["codigo_omie"],),
                )
                nosso = cur.fetchone()
                if not nosso:
                    sem_cadastro += 1
                    continue

                dif_saldo = dec(nosso["saldo"]) - dec(pos["saldo"])
                dif_custo = dec(nosso["custo_medio"]) - pos["cmc"]
                # ⚠️ Duas divergências, não uma. A versão anterior olhava só o
                # custo — e saldo diferente com custo igual é o caso mais comum
                # de todos: a entrada foi lançada de um lado só.
                divergente = abs(dif_saldo) > Decimal("0.001") or abs(dif_custo) > Decimal("0.01")
                if so_divergentes and not divergente:
                    continue
                linhas.append({
                    "id_produto": nosso["id"],
                    "codigo": nosso["codigo"],
                    "produto": nosso["nome"],
                    "um_estoque": nosso["um_estoque"],
                    "codigo_omie": pos["codigo_omie"],
                    "saldo_botane": float(dec(nosso["saldo"])),
                    "saldo_omie": float(pos["saldo"]),
                    "diferenca_saldo": float(dif_saldo),
                    "custo_medio_botane": float(dec(nosso["custo_medio"])),
                    "cmc_omie": float(pos["cmc"]),
                    "diferenca_custo": float(dif_custo),
                    "divergente": divergente,
                })
    except ErroOmie as e:
        raise HTTPException(status_code=502, detail=f"Omie: {e.mensagem}")

    linhas.sort(key=lambda x: -abs(x["diferenca_saldo"]))
    return {
        "linhas": linhas,
        "conferidos": vistos,
        "sem_cadastro_aqui": sem_cadastro,
        "divergentes": sum(1 for x in linhas if x["divergente"]),
        # ⚠️ Truncar calado foi o erro que custou "992 criado(s)" no catálogo:
        # indistinguível de "o catálogo tem 992". Aqui o mesmo teto existe, e
        # quando bate, a tela precisa dizer.
        "truncado": truncou["foi"],
        "message": (
            f"{vistos} produto(s) conferido(s)"
            + (f", {sem_cadastro} sem cadastro aqui" if sem_cadastro else "")
            + f" — {sum(1 for x in linhas if x['divergente'])} divergente(s)"
            + (". A varredura parou no teto de páginas — há mais no Omie."
               if truncou["foi"] else "")
        ),
    }


# ---------------------------------------------------- o cadastro antes da nota

def catalogo_de_hoje(cur, id_unidade: int) -> bool:
    """A AGENDA já trouxe o catálogo hoje nesta loja?

    ⚠️ **Relógio PRÓPRIO** (`integracoes.catalogo_em`), e não
    `ultima_sincronizacao`: aquela é o relógio das NOTAS e avança a cada busca.
    Mesma lição do `agenda_rodou_em` e do `cardapio_em` do PDV.

    🔑 **E quem move esse relógio é só o AGENDADOR.** O botão não consome a cota
    do dia: quem clica está pedindo agora, não dispensando a passada da
    madrugada. É a correção que o cardápio do PDV já precisou fazer uma vez.
    """
    cur.execute(
        """SELECT catalogo_em FROM integracoes
            WHERE id_unidade = %s AND servico = 'OMIE'""",
        (id_unidade,),
    )
    linha = cur.fetchone()
    quando = linha["catalogo_em"] if linha else None
    # ⚠️ A data da CASA: o relógio do contêiner (UTC) vira o dia às 21h daqui, e a
    # busca das 21h refazia a varredura do catálogo todas as noites.
    return quando is not None and quando.date() >= relogio.hoje_da_casa()


def marcar_catalogo(cur, id_unidade: int) -> None:
    """Registra que a AGENDA trouxe o catálogo hoje. Só ela chama isto."""
    cur.execute(
        """UPDATE integracoes SET catalogo_em = now()
            WHERE id_unidade = %s AND servico = 'OMIE'""",
        (id_unidade,),
    )


def sincronizar_completo(cur, id_unidade: int, cliente: ClienteOmie,
                         id_usuario: int | None = None, dias: int | None = None,
                         desde: date | None = None, catalogo: bool = True) -> dict:
    """O catálogo primeiro, as notas depois — o caminho que os DOIS chamadores usam.

    🔑 **O cadastro vem ANTES da nota** (pedido do dono, 03/09/2026, espelhando
    o PDV). Produto criado no Omie hoje e comprado hoje: se a nota entrasse
    primeiro, o item ficaria sem vínculo, iria para a fila de pendências e
    esperaria alguém lembrar de clicar em "Importar catálogo" — um segundo botão
    que ninguém sabe que precisa apertar.

    🔑 **Mora aqui, e não no router, porque há DOIS chamadores**: o botão e o
    agendador. A primeira versão desta mudança ficou só no router, e o job
    diário — que chama `sincronizar` direto — continuaria criando pendência. É a
    lição que o projeto já pagou no relógio do cardápio: lógica em dois lugares
    diverge na primeira correção, e o sintoma é uma integração funcionando pelo
    botão e não pela agenda, sem nada explicando.

    ⚠️ **Falhar no catálogo NÃO impede a busca de notas.** Nota não importada é
    compra faltando no estoque e no CMV; cadastro não sincronizado é um item que
    fica na fila mais um dia. Derrubar a segunda por causa do primeiro trocaria
    um problema pequeno por um grande.

    ⚠️ **Não existe aqui o "só criar, nunca alinhar" do PDV.** O `importar` do
    cardápio sobrescreve campo, então rodá-lo a cada busca desfaria calada a
    correção de quem arrumou a categoria de um prato à mão. O
    `_completar_produto` do Omie usa `coalesce(coluna, valor)`: preenche só o
    que está nulo. Reimportar o catálogo inteiro não desfaz nada de ninguém.
    """
    cadastros: dict = {}
    if catalogo:
        try:
            cadastros = importar_catalogo(cur, cliente, id_usuario)
        except HTTPException as e:
            # ⚠️ A frase do erro viaja na resposta. O passo falhar em silêncio
            # seria pior que ele não existir: a fila de pendências encheria e
            # ninguém saberia que o catálogo parou de vir.
            cadastros = {"erro": str(e.detail)}
        except Exception as e:  # noqa: BLE001 — o catálogo não derruba as notas
            cadastros = {"erro": f"{type(e).__name__}: {e}"}

    r = sincronizar(cur, id_unidade, cliente, dias, desde)

    # 🔑 **O catálogo vem quando a NOTA pede** (relato do dono, 09/10/2026: *"sobre
    # novos produtos que são cadastrados no Omie e vêm na nota … alguns não vem o
    # cadastro novo de lá"*). A agenda traz o catálogo só na primeira busca do dia,
    # para não varrer milhares de produtos a cada hora: o produto cadastrado no Omie
    # às dez e comprado no mesmo dia chegava na nota da tarde sem cadastro, e ficava
    # na fila até a madrugada seguinte.
    # ⚠️ **Só quando há o que buscar**: nota que entrou NESTA busca, com item cujo
    # código do Omie ninguém aqui conhece. Uma nota velha com código que o Omie já
    # apagou não dispara a varredura de novo a cada hora, para sempre.
    r["catalogo_pela_nota"] = False
    if not catalogo and _nota_nova_com_produto_desconhecido(cur, id_unidade):
        r["catalogo_pela_nota"] = True
        try:
            cadastros = importar_catalogo(cur, cliente, id_usuario)
        except HTTPException as e:
            cadastros = {"erro": str(e.detail)}
        except Exception as e:  # noqa: BLE001 — o catálogo não derruba as notas
            cadastros = {"erro": f"{type(e).__name__}: {e}"}

    # 🔑 **E o item pendente é RELIGADO sozinho, em toda busca.** A religação existia
    # e só rodava pelo botão da tela de notas: o cadastro chegava de madrugada e o
    # item da nota de ontem continuava sem produto até alguém lembrar de clicar.
    # Medido no ar em 09/10/2026: quase cinquenta itens na fila, vários com um
    # cadastro de nome IDÊNTICO já existindo — o produto tinha vindo, depois da nota.
    # ⚠️ Roda mesmo sem catálogo novo: quem cadastrou à mão, vinculou outro item ou
    # juntou dois produtos também mudou a resposta da cascata.
    # ⚠️ Falhar aqui não desfaz a busca: nota importada e não religada é a fila de
    # sempre; nota perdida por causa da religação seria compra faltando.
    # 🔑 **Com PONTO DE RETORNO.** Um erro de banco no meio (um impasse com alguém
    # vinculando item na tela, por exemplo) deixa a transação inteira abortada: sem
    # o `SAVEPOINT`, o `except` engoliria o erro e a gravação seguinte — a das
    # próprias notas — falharia em "transação abortada". Medido na bateria: a
    # religação disputando linha com outra operação devolve impasse.
    cur.execute("SAVEPOINT religar_pendentes")
    try:
        religar = reconciliar(cur, id_unidade, so_as_mexidas=True)
        r["religados"] = religar["vinculados"]
        cur.execute("RELEASE SAVEPOINT religar_pendentes")
    except Exception as e:  # noqa: BLE001
        cur.execute("ROLLBACK TO SAVEPOINT religar_pendentes")
        r["religados"] = 0
        r["erro_ao_religar"] = f"{type(e).__name__}: {e}"

    # 🔑 **"Lançar notas recebidas"** — depois da religação, para o item que acabou
    # de achar produto ir junto.
    r["lancamento_automatico"] = lancar_as_recebidas_seguro(cur, id_unidade)

    r["cadastros"] = cadastros
    return r


def lancar_as_recebidas_seguro(cur, id_unidade: int, ids: list[int] | None = None) -> dict | None:
    """`lancar_as_recebidas` com ponto de retorno — o que a busca e a releitura chamam.

    ⚠️ Falhar aqui não pode levar junto as notas que acabaram de entrar ou de ser
    relidas. O inesperado vai para `erros_sistema`, com o traceback: engolido na
    agenda, ninguém saberia que as notas pararam de ser lançadas.
    """
    cur.execute("SAVEPOINT lancar_recebidas")
    try:
        r = lancar_as_recebidas(cur, id_unidade, ids)
        cur.execute("RELEASE SAVEPOINT lancar_recebidas")
        return r
    except Exception as e:  # noqa: BLE001
        cur.execute("ROLLBACK TO SAVEPOINT lancar_recebidas")
        from services import erros
        erros.registrar("lancar_recebidas", e, id_unidade=id_unidade)
        return {"lancadas": 0, "fora": [], "erro": f"{type(e).__name__}: {e}"}


def _nota_nova_com_produto_desconhecido(cur, id_unidade: int) -> bool:
    """A busca DESTA transação trouxe item com código do Omie que não existe aqui?

    ⚠️ `importada_em = now()`: `now()` é o instante em que a transação começou, e é
    o padrão da coluna — então só as notas gravadas nesta mesma busca casam.
    """
    cur.execute(
        """SELECT DISTINCT i.codigo_omie
             FROM nota_itens i
             JOIN notas_entrada n ON n.id = i.id_nota
            WHERE n.id_unidade = %s AND n.importada_em = now()
              AND i.id_produto IS NULL AND NOT i.ignorado
              AND i.codigo_omie IS NOT NULL AND i.codigo_omie <> ''""",
        (id_unidade,),
    )
    return any(not vinculo.por_codigo_omie(cur, linha["codigo_omie"])
               for linha in cur.fetchall())
