"""Dizer que dois cadastros são o mesmo produto — e fundi-los.

O sistema recebe produto por três portas: o catálogo do **Omie** (o que a casa
compra), o cardápio do **PDV Legal** (o que a casa vende) e a mão de quem
cadastra. Nenhuma chave impede o mesmo produto de existir duas vezes — entre
portas não há chave nenhuma, e dentro de uma a chave garante que o
*identificador* não repita, não que o *produto* não repita.

⚠️ **Aqui não se adivinha NADA.** Existiu um detector que cruzava os nomes por
semelhança, e ele errava nos dois sentidos: não achava "BEB CERV HEINEKEN 350ML"
contra "CERVEJA HEINEKEN PILSEN" (63,8% — o mesmo produto) e juntava "CAKE BOARD
N19" com "CAKE BOARD N21", que são tamanhos diferentes. Nenhum piso de
semelhança separa os dois casos, porque a diferença não está no texto. Quem
reconhece produto é gente; este arquivo guarda o que ela disse.

⚠️ **O estrago que a fusão conserta.** Com dois cadastros para o mesmo item: a
compra entra no estoque por um, a venda não sai por nenhum (o item do cardápio
nasce sem controlar estoque), e a sobra aparece na contagem como "ajuste de
inventário" — onde a diferença some sem nome. Dentro de uma porta, é o custo
médio existindo em dois lugares, com cada ficha puxando o de um deles.
"""

from decimal import Decimal

# ⚠️ **O que o absorvido NÃO pode ter — e a lista já foi maior.** A primeira
# versão barrava nota de entrada e vínculo de fornecedor, e isso estava errado:
# são PONTEIROS, não história. Um item de nota diz "esta linha é deste produto";
# se os dois cadastros são o mesmo produto, a linha muda de dono e pronto. O
# sintoma foi um caso real — "AGUA MINERAL C/GAS 600ML PLATINA", com ZERO
# movimento no razão, recusado por ter uma nota não lançada.
#
# O que sobrou aqui é o que de fato não se move:
#
# * o razão é **append-only** — saldo e custo médio são construídos dele;
# * o mês fechado é **congelado**, e já foi ao contador;
# * a contagem registra **o que foi contado naquele dia**;
# * uma produção **aconteceu**;
# * duas fichas próprias não cabem num cadastro só (uma vigente por produto).
#
# ⚠️ Nota LANÇADA não escapa: ela gerou movimento, e `estoque_movimentos` barra.
_IMPEDIMENTOS = (
    ("estoque_movimentos", "id_produto", "tem movimento no razão, que é append-only"),
    ("estoque_lotes", "id_produto", "tem lote em estoque"),
    ("cmv_movimentacao", "id_produto", "aparece num mês já fechado, que é congelado"),
    ("inventario_itens", "id_produto", "foi contado num inventário"),
    ("producoes", "id_produto", "tem produção registrada"),
    ("fichas_tecnicas", "id_produto", "tem ficha técnica própria"),
)

# ⚠️ O que MUDA DE DONO na fusão: ponteiros, não fatos. Cada linha é "esta
# entrada é deste produto", e se os dois cadastros são o mesmo produto, ela passa
# para o que fica.
#
# ⚠️ **Quatro destas têm unicidade COMPOSTA com o produto**, e mudar o dono às
# cegas estouraria o índice — derrubando a fusão inteira, não só aquela linha. O
# terceiro campo é a expressão que identifica a linha GÊMEA do lado que fica
# (`{a}` vira o apelido da tabela); existindo a gêmea, a do absorvido é
# descartada, porque a que fica já diz a mesma coisa.
_REAPONTAVEIS = (
    ("nota_itens", "id_produto", None),
    # 🔑 **As PRATELEIRAS declaradas.** `estoque_saldos` com quantidade zero é o
    # cadastro dizendo "este produto mora aqui" — ponteiro, não fato. Ficava de
    # fora das duas listas: nem impedia a absorção, nem mudava de dono, então as
    # prateleiras do absorvido ficavam presas a um cadastro arquivado e o
    # sobrevivente aparecia "sem local".
    # ⚠️ Quem tem saldo DE VERDADE não chega aqui: ter mercadoria exige ter
    # movimento, e movimento já é impedimento. Então toda linha que passa por
    # esta regra é declaração, com quantidade zero.
    ("estoque_saldos", "id_produto", "({a}.id_unidade, {a}.id_local)"),
    ("nota_itens", "sugestao_produto", None),
    ("produto_fornecedor", "id_produto", "{a}.id_fornecedor"),
    ("produto_unidades", "id_produto", "upper({a}.um)"),
    ("producao_agenda", "id_produto", "{a}.data_prevista"),
    ("ficha_itens", "id_insumo", None),
    ("kit_itens", "id_componente", "{a}.id_kit"),
    ("kit_itens", "id_kit", "{a}.id_componente"),
    # 🔑 A ordem de compra (158): o pedido aberto acompanha o produto que fica.
    ("ordem_compra_itens", "id_produto", None),
    # (202) O apelido da ordem por lista ("batatinha") passa a dizer o produto que fica.
    ("ordem_compra_apelidos", "id_produto", None),
)

# ⚠️ Os campos que se completam quando estão em branco no que fica. `nome` e
# `nome_curto` ficam de FORA de propósito: eles têm regra própria, ver `_nomes`.
_COMPLETAVEIS = (
    "id_categoria", "id_setor", "um_estoque", "um_compra", "ncm", "cest", "marca",
    "peso_liquido", "peso_bruto", "id_local_padrao", "codigo_barras", "observacao",
    # 🔑 **`controla_estoque` entrou em 15/09/2026, junto com a prioridade do
    # PDV na direção.** A regra "se está em branco no que fica, vem do que sai"
    # vale para booleano como OR: se um dos dois controla estoque, o que fica
    # controla. ⚠️ **É esta linha que segura o buraco que a direção abriu**: o
    # rascunho do cardápio nasce sem controlar, e sem a herança a compra
    # deixaria de entrar no razão, calada — ver `direcao`.
    "controla_estoque",
)


def sobrevivente_de(cur, id_produto: int, profundidade: int = 12) -> dict | None:
    """Para qual cadastro ATIVO este produto foi fundido — seguindo a corrente.

    🔑 **A corrente existe de verdade**: medido na base local, 360 dos 756
    arquivados apontam para outro ARQUIVADO. O ABACATE foi fundido no ABACATE
    do outro fornecedor, que depois foi fundido no principal — parar no primeiro
    salto devolveria um cadastro morto, que é o mesmo problema com outro nome.

    ⚠️ **Devolve None quando a corrente termina em arquivado**, e isso é uma
    resposta: quer dizer que ninguém ativo herdou este cadastro, e aí não há
    para onde repontar sozinho — alguém precisa escolher.

    ⚠️ O teto de profundidade não é medo de ciclo (o banco não impede um), é o
    que garante que uma corrente circular não trave a requisição inteira.
    """
    visitados = {id_produto}
    atual = id_produto
    for _ in range(profundidade):
        cur.execute(
            """SELECT p.fundido_em, d.id, d.codigo, d.nome, d.ativo
                 FROM produtos p LEFT JOIN produtos d ON d.id = p.fundido_em
                WHERE p.id = %s""",
            (atual,),
        )
        linha = cur.fetchone()
        if not linha or not linha["fundido_em"] or linha["fundido_em"] in visitados:
            return None
        if linha["ativo"]:
            return {"id": linha["id"], "codigo": linha["codigo"], "nome": linha["nome"]}
        visitados.add(linha["fundido_em"])
        atual = linha["fundido_em"]
    return None


def impedimentos(cur, id_produto: int) -> list[str]:
    """O que impede este cadastro de ser absorvido — em português."""
    achados = []
    for tabela, coluna, frase in _IMPEDIMENTOS:
        cur.execute(f"SELECT 1 FROM {tabela} WHERE {coluna} = %s LIMIT 1", (id_produto,))
        if cur.fetchone():
            achados.append(frase)
    return achados


def _carregar(cur, id_produto: int) -> dict | None:
    cur.execute(
        # ⚠️ `p.*` de propósito: os campos que se completam são uma LISTA
        # (`_COMPLETAVEIS`), e enumerá-los aqui também faria a lista viver em dois
        # lugares — um campo novo entraria na lista, não no SELECT, e passaria a
        # não migrar sem ninguém notar. Foi o que aconteceu com `marca`.
        """SELECT p.*, c.nome AS categoria,
                  (SELECT count(*) FROM estoque_movimentos m WHERE m.id_produto = p.id)
                      AS movimentos,
                  (SELECT count(*) FROM fichas_tecnicas f WHERE f.id_produto = p.id) AS fichas,
                  (SELECT coalesce(sum(vi.quantidade), 0) FROM venda_itens vi
                     JOIN vendas v ON v.id = vi.id_venda AND NOT v.cancelada
                    WHERE vi.id_produto = p.id) AS vendido
             FROM produtos p
             LEFT JOIN categorias c ON c.id = p.id_categoria
            WHERE p.id = %s""",
        (id_produto,),
    )
    linha = cur.fetchone()
    return dict(linha) if linha else None


def direcao(cur, id_tela: int, id_escolhido: int) -> tuple[int, int, bool]:
    """Quem fica e quem sai — decidido pelos FATOS, não pela tela em que se está.

    ⚠️ **Existe porque a versão anterior mandava a pessoa trocar de tela.** Quem
    abria o cadastro do cardápio e escolhia o do Omie levava "não pode ser
    absorvido… faça a fusão a partir dele" — uma recusa que já sabia a resposta e
    ainda assim exigia refazer o caminho. Se um lado tem história e o outro não,
    a direção não é escolha: é o único jeito que funciona.

    ⚠️ **Com os dois sem história, manda a TELA.** É o contexto de quem está
    olhando, e não há motivo para contrariá-lo.

    ⚠️ Com os DOIS carregando história, ninguém fica: a recusa é legítima e o
    chamador a levanta. Juntar duas histórias de estoque exigiria reescrever o
    razão, e o custo médio resultante seria invenção.

    A ordem dos critérios:

    1. **história** — só um lado pode ser absorvido, então não há escolha;
    2. **o lado do PDV** — ver abaixo;
    3. **controlar estoque** — o cadastro que controla é o operacional; o do
       cardápio é um lugar-guardado que nasce sem controlar;
    4. **a tela** — sendo os dois iguais nos critérios acima, manda o contexto de
       quem está olhando.

    🔑 **O cadastro do PDV tem prioridade** (15/09/2026, pedido do dono: *"sempre
    dar prioridade para manter o produto do PDV e não do Omie — nomes, código,
    preço de venda"*). A razão é de negócio: o cadastro do cardápio é o que a
    casa VENDE — ele carrega o nome que a equipe fala, o preço de venda e o
    histórico de venda —, enquanto o do Omie é a cópia fiscal do catálogo do
    fornecedor. Fundindo ao contrário, o produto sobrevivia com o nome da nota
    ("ANA&GRAZI VINHO FINO TINTO SECO SYRAH 6X750 ML") e alguém reescrevia o
    nome na mão logo em seguida — foi exatamente o que aconteceu na primeira
    fusão feita com dado real.

    ⚠️ **E o critério de controlar estoque continua valendo — só que agora ele é
    resolvido por HERANÇA, não por direção.** Ele existia porque fundir o do Omie
    no rascunho do PDV produzia um produto com os dois códigos e **sem controlar
    estoque**: a compra deixaria de entrar no razão, calada, e o saldo pararia de
    existir para aquele item. O buraco não some por ter mudado a ordem — quem o
    fecha é `controla_estoque` estar em `_COMPLETAVEIS`: se um dos dois controla,
    o que fica passa a controlar. Sem isso, esta mudança reabriria um defeito que
    já custou caro.
    """
    # ⚠️ **A história é olhada dos DOIS lados, e isso passou a importar em
    # 15/09/2026.** Antes bastava perguntar pelo escolhido: não tendo ele
    # impedimento, a resposta caía no `return` do fim, que mantém a tela — e a
    # tela era justamente quem tinha história. Com o critério do PDV entrando no
    # meio, esse acaso acabou: ele escolhia o lado do cardápio mesmo quando o
    # outro tinha razão, e a fusão morria com "os dois têm história". Quem tem
    # história fica, sempre, e é o primeiro critério por isso.
    tem_tela = bool(impedimentos(cur, id_tela))
    tem_escolhido = bool(impedimentos(cur, id_escolhido))
    if tem_escolhido and not tem_tela:
        return id_escolhido, id_tela, True
    if tem_tela and not tem_escolhido:
        return id_tela, id_escolhido, False

    tela, escolhido = _carregar(cur, id_tela), _carregar(cur, id_escolhido)

    # ⚠️ **O critério é PDV contra OMIE, e não "PDV contra tudo".** O pedido do
    # dono foi *"prioridade para manter o produto do PDV e não do Omie"* — as
    # duas cópias automáticas do mesmo produto, uma vinda do cardápio e outra do
    # catálogo do fornecedor. **Contra um cadastro da CASA ele não vale**: lá o
    # que está do outro lado é um cadastro que alguém fez, com ficha, categoria
    # e setor, e o do PDV é um rascunho gerado sozinho — inverter arquivaria o
    # trabalho de gente em favor de um esboço. Foi a suíte do PDV que cobrou
    # isto, com o "PAO DE QUEIJO" da casa recebendo o código do rascunho.
    def so_do_pdv(p):
        return bool((p or {}).get("codigo_pdv")) and not (p or {}).get("codigo_omie")

    def so_do_omie(p):
        return bool((p or {}).get("codigo_omie")) and not (p or {}).get("codigo_pdv")

    if so_do_pdv(escolhido) and so_do_omie(tela):
        return id_escolhido, id_tela, True
    if so_do_pdv(tela) and so_do_omie(escolhido):
        return id_tela, id_escolhido, False

    if (escolhido or {}).get("controla_estoque") and not (tela or {}).get("controla_estoque"):
        return id_escolhido, id_tela, True

    return id_tela, id_escolhido, False


def grupos_por_nome(cur, so_do_omie: bool = False, limite: int = 300) -> list[dict]:
    """Cadastros ATIVOS que têm exatamente o mesmo nome — os candidatos a fusão.

    🔑 **O caso do ABACATE, em lote** (pedido do dono, 03/09/2026). O catálogo do
    Omie cria um cadastro por CÓDIGO, e o mesmo abacate aparece uma vez para cada
    fornecedor que já o vendeu. Juntar de dois em dois pela tela do Vincular
    resolve, mas com centenas de repetidos ninguém percorre a lista.

    ⚠️ **Isto DETECTA, e não decide.** É a distinção que o projeto já pagou uma
    vez: existiu uma cascata que vinculava sozinha por semelhança de nome, e ela
    foi removida porque errava nos dois sentidos — não achava "BEB CERV HEINEKEN
    350ML" contra "CERVEJA HEINEKEN PILSEN" (o mesmo produto) e juntava "CAKE
    BOARD N19" com "CAKE BOARD N21", que são tamanhos diferentes.
    **Nome IDÊNTICO é um sinal muito mais forte que semelhança** — dentro de um
    catálogo só, é quase sempre o mesmo item —, mas continua sendo um sinal: o
    mapeador do Omie **apara todo texto no tamanho da coluna**, e dois nomes
    longos e diferentes podem chegar aqui iguais. Por isso a lista existe para
    ser OLHADA antes de virar fusão, e quem confirma é gente.

    ⚠️ **Só ATIVOS.** O absorvido de uma fusão anterior fica inativo e com o
    mesmo nome; incluí-lo faria a lista nunca esvaziar, propondo de novo o que já
    foi feito.

    ⚠️ **O principal é resolvido pelos MESMOS critérios da tela** (`direcao`),
    dobrando o grupo dois a dois — história primeiro, depois quem controla
    estoque. O desempate final é o **menor id**, que é o cadastro mais antigo:
    num grupo não há "a tela" para desempatar, e um critério estável é o que faz
    a prévia e a execução concordarem.
    """
    cur.execute(
        """SELECT p.nome, count(*) AS n
             FROM produtos p
            WHERE p.ativo
              AND (NOT %(so_omie)s OR p.codigo_omie IS NOT NULL)
            GROUP BY p.nome
           HAVING count(*) > 1
            ORDER BY count(*) DESC, p.nome
            LIMIT %(limite)s""",
        {"so_omie": so_do_omie, "limite": limite},
    )
    nomes = [dict(r) for r in cur.fetchall()]

    grupos = []
    for linha in nomes:
        cur.execute(
            """SELECT p.id, p.codigo, p.nome, p.codigo_omie, p.codigo_pdv, p.tipo,
                      p.controla_estoque, p.um_estoque, c.nome AS categoria,
                      (SELECT count(*) FROM estoque_movimentos m WHERE m.id_produto = p.id)
                          AS movimentos
                 FROM produtos p
                 LEFT JOIN categorias c ON c.id = p.id_categoria
                WHERE p.ativo AND p.nome = %(nome)s
                  AND (NOT %(so_omie)s OR p.codigo_omie IS NOT NULL)
                ORDER BY p.id""",
            {"nome": linha["nome"], "so_omie": so_do_omie},
        )
        itens = [dict(r) for r in cur.fetchall()]
        for i in itens:
            i["travas"] = impedimentos(cur, i["id"])

        # O principal, pelos mesmos critérios da tela, dobrando o grupo.
        principal = itens[0]["id"]
        for outro in itens[1:]:
            principal, _sai, _inv = direcao(cur, principal, outro["id"])

        # ⚠️ **Grupo com DOIS que têm história não se funde**, e a lista diz isso
        # em vez de omitir: juntar duas histórias de estoque exigiria reescrever
        # o razão, e o custo médio resultante seria invenção.
        com_travas = [i for i in itens if i["travas"] and i["id"] != principal]
        grupos.append({
            "nome": linha["nome"],
            "quantos": len(itens),
            "id_principal": principal,
            "itens": itens,
            "pode": not com_travas,
            "impedidos": [i["id"] for i in com_travas],
        })
    return grupos


def fundir_grupo(cur, id_principal: int, ids_que_saem: list[int], id_usuario: int,
                 baixar_vendas: bool = True) -> dict:
    """Funde vários cadastros num só — o grupo inteiro de uma vez.

    🔑 **É a mesma `fundir`, repetida**, nunca uma segunda implementação: o
    de-para, a baixa do que foi vendido e sem sair do estoque, o custo dos itens
    de venda e o arquivamento do absorvido são os mesmos do botão Vincular. Duas
    implementações divergiriam na primeira correção.

    ⚠️ **Recusa ANTES de começar quando algum dos que saem tem história.** No
    meio do laço a recusa deixaria o grupo pela metade, e quem olhasse a lista
    depois não saberia dizer o que aconteceu com quais.

    ⚠️ **Recusa também quando o principal está na lista dos que saem** — seria o
    mesmo id dos dois lados, que é justamente o defeito que a tela do Vincular
    teve.
    """
    if id_principal in ids_que_saem:
        raise ValueError("O cadastro que fica não pode estar na lista dos que saem.")
    if not ids_que_saem:
        raise ValueError("Nenhum cadastro para juntar.")

    travados = {i: impedimentos(cur, i) for i in ids_que_saem}
    travados = {i: t for i, t in travados.items() if t}
    if travados:
        raise ValueError(
            "Estes cadastros têm história e não podem ser absorvidos: "
            + "; ".join(f"{i} ({', '.join(t)})" for i, t in travados.items()))

    # 🔑 **E recusa quando algum deles PUXARIA a direção para o lado dele**
    # (15/09/2026, junto com a prioridade do PDV). `fundir` resolve a direção de
    # novo a cada par — é o que faz o botão Vincular funcionar dos dois lados —,
    # e num LOTE isso vira armadilha: bastava um cadastro do cardápio na lista
    # dos que saem para aquele par sobreviver do outro lado, deixando o grupo
    # com dois sobreviventes e esta função relatando um principal que não é o
    # principal de todos.
    # ⚠️ Recusa ANTES de começar, pela mesma razão do bloco acima: parar no meio
    # deixaria o grupo pela metade, e quem olhasse a lista depois não saberia
    # dizer o que aconteceu com quais.
    contramao = [i for i in ids_que_saem if direcao(cur, id_principal, i)[0] != id_principal]
    if contramao:
        cur.execute("SELECT id, nome FROM produtos WHERE id = ANY(%s)", (contramao,))
        quais = "; ".join(f"{r['nome']}" for r in cur.fetchall())
        raise ValueError(
            f"Estes ficariam como principal, e não o escolhido: {quais}. "
            "Refaça a partir de um deles — ou tire-os da lista.")

    feitos, baixados = [], 0
    for id_sai in ids_que_saem:
        r = fundir(cur, id_principal, id_sai, id_usuario, baixar_vendas)
        feitos.append(id_sai)
        # A chave real é `baixa_de_estoque`, posta só quando houve baixa.
        baixados += 1 if r.get("baixa_de_estoque") else 0
    return {"id_principal": id_principal, "juntados": feitos, "baixas": baixados}


def previa(cur, id_tela: int, id_escolhido: int) -> dict:
    """O que a fusão faria — para ver ANTES de mandar.

    ⚠️ Existe porque fusão não tem desfazer. Quem confirma precisa ver com que
    nome o produto vai ficar, o que muda de dono e o que impede.

    ⚠️ **A direção é resolvida aqui** (`direcao`), e a resposta diz quando ela foi
    invertida — a tela mostra "Fica / Sai" pelo resultado, não pelo cadastro em
    que a pessoa estava.
    """
    if id_tela == id_escolhido:
        raise ValueError("Escolha dois cadastros diferentes.")
    if not _carregar(cur, id_tela) or not _carregar(cur, id_escolhido):
        raise LookupError("Produto não encontrado.")

    id_fica, id_sai, invertido = direcao(cur, id_tela, id_escolhido)
    fica, sai = _carregar(cur, id_fica), _carregar(cur, id_sai)

    # ⚠️ Trocar a direção sem dizer por quê é pior que não trocar: a pessoa
    # confirma achando que o cadastro que abriu é o que fica.
    # ⚠️ **A ordem aqui espelha a de `direcao`** — e tem de continuar espelhando.
    # Dizer "controla estoque" quando o que decidiu foi o PDV é explicar a tela
    # com uma regra que não foi a aplicada: quem lê confirma achando que
    # entendeu.
    motivo = None
    if invertido:
        if impedimentos(cur, id_sai) or fica["movimentos"]:
            motivo = "tem história que não muda de cadastro"
        elif fica.get("codigo_pdv") and not sai.get("codigo_pdv"):
            motivo = "é o cadastro do PDV, que tem o nome e o preço de venda"
        else:
            motivo = "é o cadastro que controla estoque"

    travas = impedimentos(cur, id_sai)
    nome, nome_curto, de_onde = _nomes(fica, sai)

    cur.execute("SELECT count(*) AS n FROM venda_itens WHERE id_produto = %s", (id_sai,))
    itens_venda = cur.fetchone()["n"]

    return {
        "fica": fica, "sai": sai,
        "impedimentos": travas,
        "pode": not travas,
        "resultado": {
            "nome": nome, "nome_curto": nome_curto, "de_onde": de_onde,
            "codigo_omie": fica["codigo_omie"] or sai["codigo_omie"],
            "codigo_pdv": fica["codigo_pdv"] or sai["codigo_pdv"],
            "codigo_barras": fica["codigo_barras"] or sai["codigo_barras"],
        },
        "itens_de_venda": itens_venda,
        # 🔑 **As linhas de código EXTERNO que o cadastro passa a ter.** É o que
        # responde ao ABACATE: o catálogo do Omie cria um produto por código, e
        # juntar os cinco só é confiável se dá para ver, ANTES de confirmar, que
        # o principal vai responder pelos cinco códigos de lá.
        "codigos_externos": _codigos_do_resultado(cur, fica, sai),
        # ⚠️ A tela precisa saber que a direção foi trocada — senão a pessoa
        # confirma achando que o cadastro que ela abriu é o que fica.
        "invertido": invertido,
        "motivo_da_direcao": motivo,
        "id_fica": id_fica,
        "id_sai": id_sai,
        "baixa": _baixa_pendente(cur, fica, sai),
        # O custo entra na lista do "Como fica" pelo mesmo motivo dos outros:
        # quem confirma precisa ver o que o principal vai ganhar.
        "completa": [
            *(c for c in _COMPLETAVEIS if not fica.get(c) and sai.get(c)),
            # ⚠️ A MESMA condicao da gravacao, incluindo a da unidade -- a
            # previa que promete um custo que a fusao nao copia e pior que
            # previa nenhuma.
            *(["custo_referencia"]
              if (not fica.get("custo_referencia") and sai.get("custo_referencia")
                  and ((fica.get("um_estoque") or sai.get("um_estoque") or "").upper()
                       == (sai.get("um_estoque") or "").upper()))
              else []),
        ],
    }


def _codigos_do_resultado(cur, fica: dict, sai: dict) -> list[dict]:
    """Os códigos de fora que vão cair no cadastro que fica, e de onde vêm.

    Três origens, e a tela mostra as três porque respondem a perguntas
    diferentes:

    * **principal** — a coluna `codigo_omie`/`codigo_pdv` do que fica;
    * **vira apelido** — a coluna do ABSORVIDO, quando os dois lados têm uma.
      É a linha que não existia: o `codigo_omie` de sair era simplesmente
      descartado, e a próxima nota que o trouxesse não achava o principal;
    * **já aponta** — o que já estava em `codigos_externos` dos dois lados (o do
      absorvido muda de dono na fusão).
    """
    linhas: list[dict] = []
    for coluna, sistema in (("codigo_omie", "OMIE_PRODUTO"), ("codigo_pdv", "PDV_LEGAL")):
        if fica.get(coluna):
            linhas.append({"sistema": sistema, "codigo": fica[coluna],
                           "origem": "principal", "descricao": fica["nome"]})
        if sai.get(coluna):
            # Sem código do lado que fica, ele sobe a PRINCIPAL em vez de virar
            # apelido — é o que `_absorver` faz, e a prévia tem de dizer o mesmo.
            linhas.append({
                "sistema": sistema, "codigo": sai[coluna],
                "origem": "principal" if not fica.get(coluna) else "vira apelido",
                "descricao": sai["nome"],
            })

    cur.execute(
        """SELECT c.sistema, c.codigo, c.descricao_externa, f.nome AS fornecedor
             FROM codigos_externos c
             LEFT JOIN fornecedores f ON f.id = c.id_fornecedor
            WHERE c.id_produto = ANY(%s)
            ORDER BY c.sistema, c.codigo""",
        ([fica["id"], sai["id"]],),
    )
    for r in cur.fetchall():
        linhas.append({"sistema": r["sistema"], "codigo": r["codigo"], "origem": "já aponta",
                       "descricao": r["descricao_externa"] or r["fornecedor"]})
    return linhas


def _baixa_pendente(cur, fica: dict, sai: dict) -> dict | None:
    """Quanto foi VENDIDO pelo cadastro absorvido e nunca saiu do estoque.

    ⚠️ **É o buraco que a fusão precisa fechar.** O item do cardápio nasce sem
    controlar estoque, então as vendas dele nunca tocaram o razão. Fundido no
    cadastro que compra, o resultado seria: comprou 15, vendeu 10, e o saldo
    dizendo 15. Na primeira contagem faltariam 10 unidades, aparecendo como
    "ajuste de inventário" — que é exatamente onde a diferença some sem nome, e é
    o problema que a fusão existe para resolver.

    ⚠️ **A conta é simples porque a trava garante**: só se absorve cadastro SEM
    movimento no razão, então NENHUMA venda dele baixou estoque. Não há o que
    separar entre "já baixou" e "não baixou".

    ⚠️ Só faz sentido quando o cadastro que FICA controla estoque. Se ele também
    não controla, não há prateleira de onde tirar — e a resposta honesta é nada.

    ⚠️ **O saldo pode ficar NEGATIVO**, e a prévia diz isso antes. Não é erro: o
    razão aceita, a saída sai por custo provisório e a próxima entrada revaloriza.
    Mas quem confirma precisa ver.
    """
    if not fica.get("controla_estoque"):
        return None

    cur.execute(
        """SELECT coalesce(sum(vi.quantidade), 0) AS qtd
             FROM venda_itens vi
             JOIN vendas v ON v.id = vi.id_venda AND NOT v.cancelada
            WHERE vi.id_produto = %s""",
        (sai["id"],),
    )
    quantidade = float(cur.fetchone()["qtd"] or 0)
    if quantidade <= 0:
        return None

    id_local = _local_da_baixa(cur, fica)
    cur.execute(
        """SELECT coalesce(sum(quantidade), 0) AS saldo FROM estoque_saldos
            WHERE id_produto = %s""",
        (fica["id"],),
    )
    saldo = float(cur.fetchone()["saldo"] or 0)

    cur.execute("SELECT nome FROM locais_estoque WHERE id = %s", (id_local,))
    local = (cur.fetchone() or {}).get("nome")

    return {
        "quantidade": quantidade,
        "um": fica.get("um_estoque"),
        "saldo_atual": saldo,
        "saldo_depois": saldo - quantidade,
        "fica_negativo": saldo - quantidade < 0,
        "id_local": id_local,
        "local": local,
    }


def _local_da_baixa(cur, fica: dict) -> int | None:
    """De qual prateleira a saída sai: a do produto, senão a principal da loja.

    Mesma ordem que a produção e a venda usam. Local errado registra a baixa por
    onde a mercadoria nunca passou, e o saldo do lugar certo continua cheio.
    """
    if fica.get("id_local_padrao"):
        return fica["id_local_padrao"]
    cur.execute(
        "SELECT id FROM locais_estoque WHERE ativo ORDER BY principal DESC, id LIMIT 1"
    )
    linha = cur.fetchone()
    return linha["id"] if linha else None


def _nomes(fica: dict, sai: dict) -> tuple[str, str | None, dict]:
    """De onde vem a descrição e a descrição curta.

    🔑 **As duas vêm do lado do PDV** (15/09/2026, pedido do dono: *"sempre dar
    prioridade para manter o produto do PDV e não do Omie — nomes, código, preço
    de venda"*). O nome do cardápio é o que a equipe fala e o que sai no cupom —
    "ANA & GRAZI VINHO TINTO SYRAH". O do Omie é o fiscal, o da nota do
    fornecedor — "ANA&GRAZI VINHO FINO TINTO SECO SYRAH 6X750 ML".

    ⚠️ **Era o contrário até hoje, e a troca tem um custo que vale dizer:** o
    nome fiscal deixa de ser o título do cadastro. Ele não se perde — continua na
    LINHA DA NOTA (`descricao_fornecedor`, que é o que a conferência lê) e no
    de-para do fornecedor. O que se ganha é o cadastro chamar-se, na lista e na
    ficha, do jeito que a casa o chama. Na primeira fusão com dado real o dono
    reescreveu o nome à mão um minuto depois da fusão — a regra antiga estava
    criando trabalho, não guardando informação.

    ⚠️ Sem lado do PDV, vale o do Omie; sem os dois, o que o cadastro que FICA já
    tinha — nunca apagar para ficar em branco.
    """
    lado_omie = fica if fica["codigo_omie"] else (sai if sai["codigo_omie"] else None)
    lado_pdv = fica if fica["codigo_pdv"] else (sai if sai["codigo_pdv"] else None)

    nome = (lado_pdv or lado_omie or fica)["nome"] or fica["nome"]
    curto = None
    if lado_pdv:
        curto = lado_pdv["nome_curto"] or lado_pdv["nome"]
    curto = curto or fica["nome_curto"]

    return nome, (curto[:60] if curto else None), {
        "nome": "pdv" if lado_pdv else ("omie" if lado_omie else "cadastro que fica"),
        "nome_curto": "pdv" if lado_pdv else "cadastro que fica",
    }


def fundir(cur, id_tela: int, id_escolhido: int, id_usuario: int,
           baixar_vendas: bool = True) -> dict:
    """Funde os dois: um fica, o outro é inativado.

    ⚠️ **`baixar_vendas` fecha o buraco do estoque, e é o motivo de a fusão
    existir.** O item do cardápio vendia sem baixar (não controlava estoque);
    fundido no cadastro que compra, o resultado seria "comprou 15, vendeu 10,
    saldo 15" — e as 10 faltando apareceriam na primeira contagem como ajuste de
    inventário, que é onde a diferença some sem nome.

    ⚠️ **Não é lançamento retroativo, e é por isso que pode.** O razão é
    append-only: a saída entra com a data de HOJE, num movimento só, dizendo de
    onde veio. Datá-la no passado cairia dentro de mês possivelmente já fechado e
    reescreveria número que já foi ao contador.

    ⚠️ O tipo é **`SAIDA_VENDA`, não ajuste**: aquelas unidades foram vendidas
    mesmo. Como ajuste, elas engordariam a linha de "ajuste de inventário" do
    CMV — justamente a linha que quer dizer "não sabemos o que houve".

    ⚠️ Um movimento SÓ, com `origem_tipo = 'VINCULO'`. Cancelar depois uma
    daquelas vendas antigas não devolve a unidade ao estoque (o estorno procura
    por `origem_tipo = 'VENDA'`), e isso é aceito: a alternativa seria um
    movimento por venda antiga, todos com a data de hoje, enchendo o razão de
    linhas que não correspondem a nada que aconteceu naquele dia.

    ⚠️ **O custo dos itens de venda SEM custo é recalculado agora.** O item
    entrou contando zero no CMV teórico; ao ganhar um produto com ficha, passa a
    contar o que custa. Item que já tinha custo congelado NÃO é tocado — aquele
    número é o do dia em que a venda aconteceu.
    """
    from services import cmv as motor
    from services import precos
    from services.omie import vinculo as vinculo_omie
    from services.pdv import vinculo

    conferido = previa(cur, id_tela, id_escolhido)
    # ⚠️ A MESMA resolução da prévia: o que a pessoa confirmou é o que acontece.
    id_fica, id_sai = conferido["id_fica"], conferido["id_sai"]
    if conferido["impedimentos"]:
        # ⚠️ Chegar aqui quer dizer que os DOIS têm história — a `direcao` já
        # teria invertido se só um tivesse. A frase diz isso, em vez de mandar
        # "fazer ao contrário", que não resolveria nada.
        raise PermissionError(
            f"Os dois cadastros têm história e nenhum pode ser absorvido. "
            f"“{conferido['sai']['nome']}” " + "; ".join(conferido["impedimentos"])
            + ". Juntar duas histórias de estoque exigiria reescrever o razão, que é "
            "append-only — desative um deles à mão e siga com o outro."
        )
    fica, sai = conferido["fica"], conferido["sai"]

    # ---------------------------------------------------------- os dois nomes
    nome, nome_curto, _ = _nomes(fica, sai)
    cur.execute(
        "UPDATE produtos SET nome = %s, nome_curto = %s WHERE id = %s",
        (nome, nome_curto, id_fica),
    )

    # ------------------------------------- os códigos únicos, só para lado vazio
    movidos: dict = {}
    for coluna in ("codigo_omie", "codigo_pdv", "codigo_barras"):
        if sai[coluna] and not fica[coluna]:
            cur.execute(f"UPDATE produtos SET {coluna} = NULL WHERE id = %s", (id_sai,))
            cur.execute(
                f"UPDATE produtos SET {coluna} = %s WHERE id = %s", (sai[coluna], id_fica)
            )
            movidos[coluna] = sai[coluna]
        elif sai[coluna] and fica[coluna] and coluna == "codigo_pdv":
            # ⚠️ **Dois códigos do PDV é caso REAL**, não erro: "ENTREGA" tem
            # quatro no cardápio do cliente. O que sai vira APELIDO, senão ele
            # voltaria a criar rascunho na importação seguinte.
            cur.execute("UPDATE produtos SET codigo_pdv = NULL WHERE id = %s", (id_sai,))
            vinculo.gravar(cur, id_fica, sai[coluna], sai["nome"], id_usuario)
            movidos["apelido_pdv"] = sai[coluna]

    # 🔑 **Dois códigos do Omie também é caso REAL, e o de sair virava LIXO.**
    # Aqui ficava um `movidos["codigo_omie_descartado"]` e mais nada — a mesma
    # situação do PDV, tratada de dois jeitos na mesma função. O efeito: a casa
    # juntava os cinco cadastros de ABACATE que o catálogo tinha criado (um por
    # fornecedor) e, na primeira nota que trouxesse o código de um absorvido, o
    # sistema não achava o principal — a cascata filtra `AND ativo` e o
    # absorvido está arquivado. O item caía na fila de pendentes e quem
    # clicasse em "criar produto" recriava o duplicado: o trabalho de juntar se
    # desfazia sozinho.
    # ⚠️ A coluna do absorvido é ZERADA junto: ela é única, e deixá-la lá
    # manteria o código preso a um cadastro arquivado.
    if sai["codigo_omie"] and fica["codigo_omie"]:
        cur.execute("UPDATE produtos SET codigo_omie = NULL WHERE id = %s", (id_sai,))
        vinculo_omie.gravar_apelido(cur, id_fica, sai["codigo_omie"], sai["nome"], id_usuario)
        movidos["apelido_omie"] = sai["codigo_omie"]

    # 🔑 **O EAN dos DOIS lados era o mesmo buraco do Omie, e ficou aberto.**
    # Com os dois preenchidos, o laço acima não fazia nada: o absorvido seguia
    # ARQUIVADO carregando um código de barras VIVO. A nota seguinte que
    # trouxesse aquele EAN não achava o principal (a cascata filtra `ativo`),
    # caía em pendente, e quem clicasse em "criar produto" recriava o duplicado
    # — o trabalho de juntar se desfazendo sozinho, que é exatamente o defeito
    # que o apelido do Omie foi criado para fechar.
    # ⚠️ Vira APELIDO em vez de sumir: o EAN é chave natural do fabricante, e
    # jogá-lo fora faria a mesma nota voltar a não casar — só que sem nem
    # sobrar o rastro de que aquele código já foi deste produto.
    if sai["codigo_barras"] and fica["codigo_barras"]:
        cur.execute("UPDATE produtos SET codigo_barras = NULL WHERE id = %s", (id_sai,))
        vinculo_omie.gravar_apelido_ean(cur, id_fica, sai["codigo_barras"],
                                        sai["nome"], id_usuario)
        movidos["apelido_ean"] = sai["codigo_barras"]

    # -------------------------------------- o que estiver em branco no que fica
    completados = []
    for coluna in _COMPLETAVEIS:
        if coluna in ("codigo_barras",):
            continue
        if not fica.get(coluna) and sai.get(coluna):
            cur.execute(
                f"UPDATE produtos SET {coluna} = %s WHERE id = %s", (sai[coluna], id_fica)
            )
            completados.append(coluna)

    # 🔑 **O CUSTO DE REFERENCIA tambem atravessa** (09/09/2026, relatado pelo
    # dono). O produto do PDV nasce sem custo e o do Omie tem o CMC de la; a
    # direcao manda o do PDV ficar (e ele que tem venda), e o custo do outro era
    # DESCARTADO -- o principal ficava sem custo nenhum, a ficha calculava com
    # zero e o food cost saia bom demais, sem nada denunciando.
    #
    # ⚠️ **Nao entra em `_COMPLETAVEIS`, e a razao e a UNIDADE.** O custo e
    # sempre POR unidade de estoque: copiar o numero quando as duas unidades
    # diferem poe o preco do quilo no cadastro que conta em unidades. So se
    # copia quando as duas falam a mesma coisa -- inclusive quando o que fica
    # acabou de HERDAR a unidade do absorvido, no laco acima.
    um_fica = fica.get("um_estoque") or sai.get("um_estoque")
    if (not fica.get("custo_referencia") and sai.get("custo_referencia")
            and (um_fica or "").upper() == (sai.get("um_estoque") or "").upper()):
        cur.execute(
            """UPDATE produtos
                  SET custo_referencia = %s,
                      custo_referencia_em = %s,
                      custo_referencia_origem = %s
                WHERE id = %s""",
            (sai["custo_referencia"], sai.get("custo_referencia_em"),
             sai.get("custo_referencia_origem"), id_fica),
        )
        completados.append("custo_referencia")

    # 🔑 **E o PREÇO DE VENDA atravessa quando o que fica está sem ele**
    # (15/09/2026, pedido do dono, junto da prioridade do PDV). Com a direção
    # nova o cadastro do cardápio quase sempre fica — e é ele que tem preço —,
    # mas sobra o caso de dois cadastros do Omie: um com preço, outro sem. O
    # preço é a única das três coisas pedidas que mora em OUTRA tabela, e por
    # isso não vinha por `_COMPLETAVEIS`.
    # ⚠️ **Só quando o que fica não tem preço nenhum.** Sobrescrever um preço
    # vigente seria mudar o que a casa cobra por causa de uma fusão — e
    # `produto_precos` é histórico: a linha nova apagaria a pergunta "quando o
    # preço subiu?" com uma resposta que não é de venda nenhuma.
    # ⚠️ Preço da CASA (`id_unidade` nulo): o da loja é escolha de quem opera
    # aquela loja, e carregá-lo de um cadastro que está sendo arquivado
    # espalharia essa escolha para uma loja que não a fez.
    if precos.vigente(cur, id_fica) is None:
        preco_que_sai = precos.vigente(cur, id_sai)
        if preco_que_sai is not None and precos.gravar(cur, id_fica, preco_que_sai, id_usuario):
            completados.append("preco_venda")

    # ----------------------------------------- apelidos e itens de venda mudam
    cur.execute(
        "UPDATE codigos_externos SET id_produto = %s WHERE id_produto = %s",
        (id_fica, id_sai),
    )
    movidos["apelidos"] = cur.rowcount

    # ⚠️ Os PONTEIROS mudam de dono: item de nota, vínculo de fornecedor,
    # embalagem, agenda de produção, linha de ficha, componente de combo. Nenhum
    # deles é história — são "esta linha é deste produto", e se os dois cadastros
    # são o mesmo produto, a linha passa para o que fica.
    reapontados: dict[str, int] = {}
    descartados: dict[str, int] = {}
    for tabela, coluna, chave in _REAPONTAVEIS:
        if chave:
            cur.execute(
                f"""DELETE FROM {tabela} sai
                     WHERE sai.{coluna} = %s
                       AND EXISTS (SELECT 1 FROM {tabela} fica
                                    WHERE fica.{coluna} = %s
                                      AND {chave.format(a='fica')} = {chave.format(a='sai')})""",
                (id_sai, id_fica),
            )
            if cur.rowcount:
                descartados[tabela] = descartados.get(tabela, 0) + cur.rowcount
        cur.execute(
            f"UPDATE {tabela} SET {coluna} = %s WHERE {coluna} = %s",
            (id_fica, id_sai),
        )
        if cur.rowcount:
            reapontados[tabela] = reapontados.get(tabela, 0) + cur.rowcount
    if reapontados:
        movidos["reapontados"] = reapontados
    if descartados:
        movidos["descartados_por_ja_existirem"] = descartados

    cur.execute(
        "SELECT id, custo_ficha_unitario FROM venda_itens WHERE id_produto = %s", (id_sai,)
    )
    itens = [dict(r) for r in cur.fetchall()]
    # ⚠️ A loja do custo é a do LOCAL onde a baixa vai acontecer — e, sem baixa,
    # a matriz. Este número é congelado no item de venda: calculado com o
    # estoque das duas lojas, o erro fica gravado no CMV daquele mês.
    _baixa = conferido.get("baixa") or {}
    id_unidade_custo = None
    if _baixa.get("id_local"):
        cur.execute("SELECT id_unidade FROM locais_estoque WHERE id = %s",
                    (_baixa["id_local"],))
        id_unidade_custo = (cur.fetchone() or {}).get("id_unidade")
    if not id_unidade_custo:
        cur.execute("SELECT id FROM unidades WHERE ativo ORDER BY matriz DESC, id LIMIT 1")
        id_unidade_custo = (cur.fetchone() or {}).get("id")
    custo, origem_custo = motor.custo_teorico_do_produto(
        cur, id_fica, id_unidade=id_unidade_custo)
    recalculados = 0
    for item in itens:
        if item["custo_ficha_unitario"] is None:
            cur.execute(
                """UPDATE venda_itens
                      SET id_produto = %s, custo_ficha_unitario = %s, origem_custo = %s
                    WHERE id = %s""",
                (id_fica, custo, origem_custo, item["id"]),
            )
            recalculados += 1 if custo is not None else 0
        else:
            cur.execute(
                "UPDATE venda_itens SET id_produto = %s WHERE id = %s", (id_fica, item["id"])
            )

    # ---------------------------------- a baixa do que foi vendido e não saiu
    baixa = conferido.get("baixa")
    if baixar_vendas and baixa and baixa["quantidade"] > 0:
        from services import estoque as motor_estoque

        cur.execute("SELECT id_unidade FROM locais_estoque WHERE id = %s", (baixa["id_local"],))
        id_unidade = (cur.fetchone() or {}).get("id_unidade")
        cur.execute("SELECT id FROM unidades WHERE ativo ORDER BY matriz DESC, id LIMIT 1")
        id_unidade = id_unidade or (cur.fetchone() or {}).get("id")
        motor_estoque.lancar(
            cur, id_unidade=id_unidade, id_local=baixa["id_local"], id_produto=id_fica,
            tipo="SAIDA_VENDA", quantidade=baixa["quantidade"],
            origem_tipo="VINCULO", origem_id=id_sai,
            documento=f"vinculo-{id_sai}", id_usuario=id_usuario,
            observacao=(f"Vendas de “{sai['nome']}” que nunca baixaram estoque — "
                        f"{baixa['quantidade']:g} {fica.get('um_estoque') or ''}".strip()),
        )
        movidos["baixa_de_estoque"] = baixa["quantidade"]
        movidos["saldo_depois"] = baixa["saldo_depois"]

    nota = (f"Fundido em {fica['codigo']} — {nome}. "
            "Era o mesmo produto com outro cadastro.")
    # ⚠️ **`fundido_em` é o PONTEIRO; a frase continua para quem LÊ.** Os dois
    # dizem a mesma coisa de propósito: a observação é o que aparece na tela do
    # cadastro arquivado, e a coluna é o que o sistema consegue perguntar sem
    # fazer regex em texto livre. Ver `063_fundido_em.sql`.
    cur.execute(
        """UPDATE produtos
              SET ativo = false, status = 'ARQUIVADO', fundido_em = %s,
                  observacao = trim(both E'\\n' from coalesce(observacao, '') || E'\\n' || %s)
            WHERE id = %s""",
        (id_fica, nota, id_sai),
    )

    return {
        "invertido": conferido["invertido"],
        "fica": {"id": id_fica, "codigo": fica["codigo"], "nome": nome,
                 "nome_curto": nome_curto},
        "saiu": {"id": id_sai, "codigo": sai["codigo"], "nome": sai["nome"]},
        "completados": completados,
        "itens_de_venda": len(itens),
        "itens_que_ganharam_custo": recalculados,
        **movidos,
        "message": (f"“{sai['nome']}” foi fundido em “{nome}”"
                    + (f" — {len(itens)} item(ns) de venda mudaram de dono"
                       if itens else "")
                    + (f", {recalculados} ganharam custo" if recalculados else "")
                    + (f". {movidos['baixa_de_estoque']:g} unidade(s) vendida(s) baixaram do "
                       f"estoque agora — saldo {movidos['saldo_depois']:g}"
                       if movidos.get("baixa_de_estoque") else "")),
    }


# ---------------------------------------------------------------- desvincular
#
# 🔑 **Pedido do dono (06/10/2026):** *"cria a opção para desvincular um produto
# vinculado. Na linha do produto vinculado ter a opção de desvincular."* A tela
# do produto lista os códigos de fora que caem nele — o que veio de uma nota
# vinculada à mão, o que foi reconhecido sozinho e o que veio de uma FUSÃO de
# cadastros — e não havia como tirar uma linha dali. Vínculo errado ficava para
# sempre: toda nota com aquele código continuava entrando no produto errado.
#
# ⚠️ **Desvincular vale DAQUI PARA A FRENTE, e não é desfazer a fusão.** A fusão
# moveu ponteiros (itens de nota, itens de venda, fornecedor, linhas de ficha) e
# completou campos em branco; nada disso guarda de qual dos dois cadastros veio,
# então não há como separar de volta. O que se devolve é o que ainda se sabe de
# quem era: o CÓDIGO. O que já entrou no estoque e no CMV fica onde está.

# Em que coluna do cadastro cada sistema guarda o código principal. Os que não
# estão aqui (o de-para por fornecedor) só existem como linha de apelido.
_COLUNA_DO_CODIGO = {"OMIE_PRODUTO": "codigo_omie", "PDV_LEGAL": "codigo_pdv",
                     "EAN": "codigo_barras"}


def _linha_do_codigo(cur, id_produto: int, sistema: str, codigo: str,
                     id_fornecedor: int | None) -> dict:
    cur.execute(
        """SELECT c.sistema, c.codigo, c.descricao_externa, c.origem_vinculo,
                  c.id_fornecedor, f.nome AS fornecedor
             FROM codigos_externos c LEFT JOIN fornecedores f ON f.id = c.id_fornecedor
            WHERE c.id_produto = %s AND c.sistema = %s AND c.codigo = %s
              AND coalesce(c.id_fornecedor, 0) = coalesce(%s, 0)""",
        (id_produto, sistema.upper(), codigo, id_fornecedor),
    )
    linha = cur.fetchone()
    if not linha:
        # ⚠️ Só os códigos DESTE produto: o `id_produto` no WHERE é o que impede
        # de soltar, por engano de URL, o vínculo de outro cadastro.
        raise LookupError("Este código não aponta para este produto.")
    return dict(linha)


def _absorvido_do_codigo(cur, id_produto: int, linha: dict) -> dict | None:
    """O cadastro arquivado de onde este código veio, quando dá para saber.

    ⚠️ **Só com UMA resposta possível.** A fusão grava o nome do absorvido em
    `descricao_externa` e aponta `fundido_em` para o sobrevivente; casando os
    dois se chega ao dono antigo. Dois absorvidos com o mesmo nome, ou nenhum,
    e a função devolve nada — devolver o código ao cadastro errado seria trocar
    um vínculo errado por outro.
    """
    if linha["origem_vinculo"] != "FUSAO" or not linha["descricao_externa"]:
        return None
    cur.execute(
        """SELECT id, codigo, nome, um_estoque, codigo_omie, codigo_pdv, codigo_barras
             FROM produtos
            WHERE fundido_em = %s AND NOT ativo
              AND lower(nome) = lower(%s)""",
        (id_produto, linha["descricao_externa"]),
    )
    achados = [dict(r) for r in cur.fetchall()]
    return achados[0] if len(achados) == 1 else None


def previa_do_desvinculo(cur, id_produto: int, sistema: str, codigo: str,
                         id_fornecedor: int | None = None) -> dict:
    """O que desvincular este código faria — sem fazer."""
    linha = _linha_do_codigo(cur, id_produto, sistema, codigo, id_fornecedor)
    absorvido = _absorvido_do_codigo(cur, id_produto, linha)
    coluna = _COLUNA_DO_CODIGO.get(linha["sistema"])
    # O absorvido só recebe o código de volta na coluna se ela estiver vazia.
    pode_devolver = bool(absorvido) and not (coluna and absorvido.get(coluna))
    cur.execute(
        """SELECT count(*) AS n FROM nota_itens i JOIN notas_entrada n ON n.id = i.id_nota
            WHERE i.id_produto = %s AND n.status <> 'LANCADA' AND NOT i.ignorado""",
        (id_produto,),
    )
    abertas = cur.fetchone()["n"]
    return {
        "sistema": linha["sistema"],
        "codigo": linha["codigo"],
        "descricao": linha["descricao_externa"],
        "fornecedor": linha["fornecedor"],
        "id_fornecedor": linha["id_fornecedor"],
        "origem": linha["origem_vinculo"],
        # O cadastro que volta a existir com este código, se a pessoa quiser.
        "devolve_para": ({"id": absorvido["id"], "codigo": absorvido["codigo"],
                          "nome": absorvido["nome"]} if pode_devolver else None),
        # Itens de nota ainda não lançada apontando para este produto: eles NÃO
        # mudam sozinhos, e a tela avisa para conferir.
        "itens_de_nota_abertos": abertas,
    }


def desvincular_codigo(cur, id_produto: int, sistema: str, codigo: str,
                       id_fornecedor: int | None, id_usuario: int | None,
                       devolver: bool = True) -> dict:
    """Tira um código de fora deste produto.

    Com `devolver` e havendo o cadastro absorvido (ver `_absorvido_do_codigo`),
    o código volta para ele e o cadastro é reativado. Sem isso, a linha só some:
    a próxima nota com aquele código não acha produto e cai na conciliação.

    ⚠️ **O absorvido volta como RASCUNHO quando não tem unidade de estoque**, e
    ATIVO quando tem: é a mesma régua do cadastro — produto ativo precisa de
    unidade para entrar em nota e ficha.
    ⚠️ **`fundido_em` é zerado**: ele deixou de ser "o mesmo produto com outro
    cadastro", e mantê-lo faria a reativação pedir confirmação para sempre.
    """
    conferido = previa_do_desvinculo(cur, id_produto, sistema, codigo, id_fornecedor)
    linha_sistema, linha_codigo = conferido["sistema"], conferido["codigo"]
    alvo = conferido["devolve_para"] if devolver else None

    cur.execute(
        """DELETE FROM codigos_externos
            WHERE id_produto = %s AND sistema = %s AND codigo = %s
              AND coalesce(id_fornecedor, 0) = coalesce(%s, 0)""",
        (id_produto, linha_sistema, linha_codigo, id_fornecedor),
    )

    devolvido = None
    if alvo:
        coluna = _COLUNA_DO_CODIGO.get(linha_sistema)
        if coluna:
            cur.execute(f"UPDATE produtos SET {coluna} = %s WHERE id = %s",
                        (linha_codigo, alvo["id"]))
        else:
            # De-para por fornecedor: não há coluna — a linha de apelido muda de dono.
            cur.execute(
                """INSERT INTO codigos_externos (sistema, codigo, id_produto, descricao_externa,
                                                 id_fornecedor, origem_vinculo, confirmado_por)
                   VALUES (%s, %s, %s, %s, %s, 'MANUAL', %s)""",
                (linha_sistema, linha_codigo, alvo["id"], conferido["descricao"],
                 id_fornecedor, id_usuario),
            )
        cur.execute("SELECT codigo, nome FROM produtos WHERE id = %s", (id_produto,))
        de = cur.fetchone() or {}
        nota = (f"Desvinculado de {de.get('codigo', '?')} — {de.get('nome', '')} "
                "e reativado com o código dele.")
        cur.execute(
            """UPDATE produtos
                  SET ativo = true, fundido_em = NULL,
                      status = CASE WHEN um_estoque IS NULL THEN 'RASCUNHO' ELSE 'ATIVO' END,
                      observacao = trim(both E'\\n' from coalesce(observacao, '') || E'\\n' || %s)
                WHERE id = %s""",
            (nota, alvo["id"]),
        )
        devolvido = alvo

    return {
        "sistema": linha_sistema, "codigo": linha_codigo,
        "devolvido_para": devolvido,
        "message": (
            f"O código {linha_codigo} voltou para “{devolvido['nome']}”, que foi reativado. "
            "Vale da próxima nota em diante."
            if devolvido else
            f"O código {linha_codigo} deixou de apontar para este produto. A próxima nota "
            "com ele vai pedir conciliação."),
    }


# ------------------------------------------------------------ mover códigos
#
# 🔑 **Pedido do dono (10/11/2026):** CATCHUP e KETCHUP eram o mesmo produto, e a
# fusão recusou — os DOIS tinham movimento no razão. O saldo foi passado à mão
# (saída num, entrada no outro) e o CATCHUP desativado, mas os códigos dele
# continuavam presos nele: a próxima nota da SDB cairia em "produto inativo" e
# só ali alguém poderia dizer que é o KETCHUP. Mover os códigos é a parte da
# fusão que NÃO depende de história: código é ponteiro, e ponteiro muda de dono.
#
# ⚠️ **A conversão vai JUNTO, e é obrigatória para o que decide quantidade.** O
# CATCHUP compra em UN (bag de 2 kg); o KETCHUP, em GL de 3,8 kg. Movido sem
# fator, o código do bag cairia no `fator_compra` do destino e 1 bag entraria
# como 3,8 kg — o estoque inflando calado. Por isso o código do Omie e o do
# fornecedor só se movem com fator, gravado CONFIRMADO (o 1 automático a cascata
# ignora, ver `_fator_do_item`). A sugestão é o que a última nota LANÇADA fez.
#
# ⚠️ **O principal do destino não é tocado.** O que vem da coluna da origem
# (`codigo_omie`, `codigo_barras`) vira APELIDO no destino e a coluna da origem é
# zerada — senão, com a origem ativa, a coluna ganharia do apelido na cascata.
# O do PDV segue `pdv.vinculo.gravar`: coluna vazia recebe, ocupada vira apelido.
#
# ⚠️ **"Código no fornecedor" (o de `produto_fornecedor`) vira de-para OMIE** do
# destino — o mesmo que "vincular com aprender" grava, e é o primeiro degrau da
# cascata. A linha de `produto_fornecedor` da origem fica: é negociação e preço
# do passado, não ponteiro.
#
# ⚠️ Vale da próxima nota em diante. O que já entrou no estoque fica onde está;
# só itens de nota AINDA NÃO LANÇADA com aqueles códigos mudam de dono (e a nota
# é recalculada, para a conversão nova valer).

_PEDE_FATOR = ("OMIE", "OMIE_PRODUTO")


def _produto_resumo(cur, id_produto: int) -> dict | None:
    cur.execute(
        """SELECT id, codigo, nome, um_estoque, ativo, status, fator_compra,
                  codigo_omie, codigo_pdv, codigo_barras
             FROM produtos WHERE id = %s""",
        (id_produto,),
    )
    linha = cur.fetchone()
    return dict(linha) if linha else None


def _fator_da_ultima_nota(cur, id_produto: int, sistema: str, codigo: str,
                          id_fornecedor: int | None) -> dict | None:
    """Quanto 1 unidade deste código valeu na última nota LANÇADA deste produto."""
    if sistema == "OMIE_PRODUTO":
        onde, args = "i.codigo_omie = %s", (codigo,)
    elif sistema == "EAN":
        onde, args = "i.codigo_barras = %s", (codigo,)
    elif sistema == "OMIE" and id_fornecedor:
        onde, args = ("lower(i.codigo_fornecedor) = lower(%s) AND n.id_fornecedor = %s",
                      (codigo, id_fornecedor))
    else:
        return None
    cur.execute(
        f"""SELECT i.quantidade, i.quantidade_convertida, i.um_nota, n.data_emissao
              FROM nota_itens i JOIN notas_entrada n ON n.id = i.id_nota
             WHERE i.id_produto = %s AND n.status = 'LANCADA' AND NOT i.ignorado
               AND i.quantidade > 0 AND i.quantidade_convertida > 0 AND {onde}
             ORDER BY n.data_emissao DESC NULLS LAST, i.id DESC LIMIT 1""",
        (id_produto, *args),
    )
    linha = cur.fetchone()
    if not linha:
        return None
    fator = Decimal(linha["quantidade_convertida"]) / Decimal(linha["quantidade"])
    return {"fator": float(round(fator, 6)), "um_nota": linha["um_nota"],
            "data": linha["data_emissao"].isoformat() if linha["data_emissao"] else None}


def _codigos_da_origem(cur, origem: dict, id_destino: int) -> list[dict]:
    """Tudo pelo que a origem é achada: colunas, apelidos e código no fornecedor."""
    codigos: list[dict] = []

    for sistema, coluna in (("OMIE_PRODUTO", "codigo_omie"), ("EAN", "codigo_barras"),
                            ("PDV_LEGAL", "codigo_pdv")):
        if origem.get(coluna):
            codigos.append({"sistema": sistema, "codigo": origem[coluna], "id_fornecedor": None,
                            "fornecedor": None, "descricao": origem["nome"],
                            "onde": "principal", "fator": None, "fator_confirmado": False})

    cur.execute(
        """SELECT c.sistema, c.codigo, c.id_fornecedor, f.nome AS fornecedor,
                  c.descricao_externa, c.fator, c.fator_confirmado
             FROM codigos_externos c LEFT JOIN fornecedores f ON f.id = c.id_fornecedor
            WHERE c.id_produto = %s
            ORDER BY c.sistema, c.codigo""",
        (origem["id"],),
    )
    for r in cur.fetchall():
        codigos.append({"sistema": r["sistema"], "codigo": r["codigo"],
                        "id_fornecedor": r["id_fornecedor"], "fornecedor": r["fornecedor"],
                        "descricao": r["descricao_externa"], "onde": "vinculado",
                        "fator": float(r["fator"]) if r["fator"] is not None else None,
                        "fator_confirmado": r["fator_confirmado"]})

    cur.execute(
        """SELECT pf.id_fornecedor, f.nome AS fornecedor, pf.codigo_no_fornecedor,
                  c.id_produto AS dono
             FROM produto_fornecedor pf
             JOIN fornecedores f ON f.id = pf.id_fornecedor
             LEFT JOIN codigos_externos c
                    ON c.sistema = 'OMIE' AND lower(c.codigo) = lower(pf.codigo_no_fornecedor)
                   AND c.id_fornecedor = pf.id_fornecedor
            WHERE pf.id_produto = %s AND coalesce(trim(pf.codigo_no_fornecedor), '') <> ''""",
        (origem["id"],),
    )
    for r in cur.fetchall():
        if r["dono"] == origem["id"]:
            continue  # já listado como linha de de-para, acima
        item = {"sistema": "OMIE", "codigo": r["codigo_no_fornecedor"].strip(),
                "id_fornecedor": r["id_fornecedor"], "fornecedor": r["fornecedor"],
                "descricao": origem["nome"], "onde": "fornecedor",
                "fator": None, "fator_confirmado": False}
        if r["dono"] == id_destino:
            item["bloqueio"] = "já cai no produto de destino"
        elif r["dono"]:
            item["bloqueio"] = "este código deste fornecedor já aponta para outro produto"
        codigos.append(item)
    return codigos


def previa_da_mudanca(cur, id_origem: int, id_destino: int) -> dict:
    """O que mover os códigos de `id_origem` para `id_destino` faria — sem fazer."""
    origem = _produto_resumo(cur, id_origem)
    destino = _produto_resumo(cur, id_destino)
    if not origem or not destino:
        raise LookupError("Produto não encontrado.")
    impedimentos = []
    if id_origem == id_destino:
        impedimentos.append("origem e destino são o mesmo produto")
    if not destino["ativo"]:
        # ⚠️ Mover para um inativo prenderia o código de novo num cadastro que a
        # cascata não acha pela coluna — o mesmo problema que isto resolve.
        impedimentos.append(f"“{destino['nome']}” está inativo")

    mesma_unidade = (bool(origem["um_estoque"]) and (origem["um_estoque"] or "").upper()
                     == (destino["um_estoque"] or "").upper())
    codigos = _codigos_da_origem(cur, origem, id_destino)
    for c in codigos:
        c["pede_fator"] = c["sistema"] in _PEDE_FATOR
        c["ultima_nota"] = _fator_da_ultima_nota(cur, id_origem, c["sistema"], c["codigo"],
                                                 c["id_fornecedor"])
        # ⚠️ Só se sugere com a MESMA unidade de estoque: o número da origem fala
        # a unidade dela, e copiá-lo para outra é o erro do quilo no cadastro em UN.
        sugerido = None
        if c["pede_fator"] and mesma_unidade:
            if c["fator_confirmado"] and c["fator"]:
                sugerido = c["fator"]
            elif c["ultima_nota"]:
                sugerido = c["ultima_nota"]["fator"]
            elif c["fator"] and c["fator"] != 1:
                sugerido = c["fator"]
            elif origem["fator_compra"]:
                sugerido = float(origem["fator_compra"])
        c["fator_sugerido"] = sugerido

    cur.execute(
        """SELECT count(*) AS n FROM nota_itens i JOIN notas_entrada n ON n.id = i.id_nota
            WHERE i.id_produto = %s AND n.status NOT IN ('LANCADA', 'CANCELADA')
              AND NOT i.ignorado""",
        (id_origem,),
    )
    abertos = cur.fetchone()["n"]

    def _lado(p: dict) -> dict:
        return {"id": p["id"], "codigo": p["codigo"], "nome": p["nome"],
                "um_estoque": p["um_estoque"], "ativo": p["ativo"]}

    return {
        "origem": _lado(origem),
        "destino": _lado(destino),
        "mesma_unidade": mesma_unidade,
        "impedimentos": impedimentos,
        "pode": not impedimentos and any(not c.get("bloqueio") for c in codigos),
        "codigos": codigos,
        "itens_de_nota_abertos": abertos,
    }


def mover_codigos(cur, id_origem: int, id_destino: int, pedidos: list[dict],
                  id_usuario: int | None) -> dict:
    """Move os códigos escolhidos da origem para o destino — ver o bloco acima.

    `pedidos`: `[{sistema, codigo, id_fornecedor, fator}]`, só os marcados. Cada
    um precisa estar na prévia (recalculada aqui: o que se confirmou é o que
    acontece) e, se decide quantidade, trazer o fator.
    """
    from services.omie import vinculo as vinculo_omie
    from services.pdv import vinculo as vinculo_pdv

    conferido = previa_da_mudanca(cur, id_origem, id_destino)
    if conferido["impedimentos"]:
        raise ValueError("Não dá para mover: " + "; ".join(conferido["impedimentos"]) + ".")
    if not pedidos:
        raise ValueError("Escolha ao menos um código para mover.")

    def _chave(sistema: str, codigo: str, id_fornecedor: int | None) -> tuple:
        return (sistema.upper(), str(codigo).lower(), id_fornecedor or 0)

    conhecidos = {_chave(c["sistema"], c["codigo"], c["id_fornecedor"]): c
                  for c in conferido["codigos"]}
    escolhidos = []
    for p in pedidos:
        c = conhecidos.get(_chave(p["sistema"], p["codigo"], p.get("id_fornecedor")))
        if not c:
            raise LookupError(f"O código {p['codigo']} não é deste produto.")
        if c.get("bloqueio"):
            raise ValueError(f"O código {c['codigo']} não pode ser movido: {c['bloqueio']}.")
        fator = p.get("fator")
        if c["pede_fator"] and not (fator and fator > 0):
            raise ValueError(
                f"Diga quanto vale 1 unidade do código {c['codigo']} em "
                f"{conferido['destino']['um_estoque'] or 'unidade de estoque'} do destino.")
        escolhidos.append((c, fator if c["pede_fator"] else None))

    origem, destino = conferido["origem"], conferido["destino"]
    descricao_padrao = origem["nome"][:200]
    movidos = []
    for c, fator in escolhidos:
        sistema, codigo = c["sistema"], c["codigo"]
        if c["onde"] == "principal":
            coluna = _COLUNA_DO_CODIGO[sistema]
            cur.execute(f"UPDATE produtos SET {coluna} = NULL WHERE id = %s", (id_origem,))
            if sistema == "OMIE_PRODUTO":
                vinculo_omie.gravar_apelido(cur, id_destino, codigo, descricao_padrao, id_usuario)
            elif sistema == "EAN":
                vinculo_omie.gravar_apelido_ean(cur, id_destino, codigo, descricao_padrao,
                                                id_usuario)
            else:
                vinculo_pdv.gravar(cur, id_destino, codigo, descricao_padrao, id_usuario)
        elif c["onde"] == "vinculado":
            cur.execute(
                """UPDATE codigos_externos SET id_produto = %s, confirmado_por = %s,
                          confirmado_em = now()
                    WHERE id_produto = %s AND sistema = %s AND codigo = %s
                      AND coalesce(id_fornecedor, 0) = coalesce(%s, 0)""",
                (id_destino, id_usuario, id_origem, sistema, codigo, c["id_fornecedor"]),
            )
        else:  # código no fornecedor → de-para OMIE do destino
            cur.execute(
                """INSERT INTO codigos_externos (sistema, codigo, id_produto, descricao_externa,
                                                 id_fornecedor, origem_vinculo, confirmado_por)
                   VALUES ('OMIE', %s, %s, %s, %s, 'MOVIDO', %s)""",
                (codigo[:60], id_destino, descricao_padrao, c["id_fornecedor"], id_usuario),
            )
        # A marca de onde veio ("veio de outro produto" na aba Vinculados) e, quando
        # o código decide quantidade, a conversão CONFIRMADA no destino.
        cur.execute(
            """UPDATE codigos_externos
                  SET origem_vinculo = 'MOVIDO',
                      fator = coalesce(%s, fator),
                      fator_confirmado = fator_confirmado OR %s
                WHERE id_produto = %s AND sistema = %s AND codigo = %s
                  AND coalesce(id_fornecedor, 0) = coalesce(%s, 0)""",
            (fator, fator is not None, id_destino, sistema, codigo, c["id_fornecedor"]),
        )
        movidos.append({"sistema": sistema, "codigo": codigo,
                        "id_fornecedor": c["id_fornecedor"], "fator": fator})

    # Itens de nota ainda não lançada, destes códigos, mudam de dono — e a nota é
    # recalculada para a conversão nova valer antes do lançamento.
    filtros, args = [], []
    for m in movidos:
        if m["sistema"] == "OMIE_PRODUTO":
            filtros.append("i.codigo_omie = %s")
            args.append(m["codigo"])
        elif m["sistema"] == "EAN":
            filtros.append("i.codigo_barras = %s")
            args.append(m["codigo"])
        elif m["sistema"] == "OMIE" and m["id_fornecedor"]:
            filtros.append("(lower(i.codigo_fornecedor) = lower(%s) AND n.id_fornecedor = %s)")
            args += [m["codigo"], m["id_fornecedor"]]
    notas_recalculadas: list[int] = []
    itens_de_nota = 0
    if filtros:
        cur.execute(
            f"""UPDATE nota_itens i SET id_produto = %s
                  FROM notas_entrada n
                 WHERE n.id = i.id_nota AND i.id_produto = %s
                   AND n.status NOT IN ('LANCADA', 'CANCELADA')
                   AND ({' OR '.join(filtros)})
             RETURNING i.id_nota""",
            (id_destino, id_origem, *args),
        )
        linhas = cur.fetchall()
        itens_de_nota = len(linhas)
        notas_recalculadas = sorted({r["id_nota"] for r in linhas})
        if notas_recalculadas:
            from services.omie import importador
            for id_nota in notas_recalculadas:
                importador.calcular_nota(cur, id_nota)

    lista = ", ".join(m["codigo"] for m in movidos)
    nota = f"Códigos {lista} movidos para {destino['codigo']} — {destino['nome']}."
    cur.execute(
        """UPDATE produtos
              SET observacao = trim(both E'\\n' from coalesce(observacao, '') || E'\\n' || %s)
            WHERE id = %s""",
        (nota, id_origem),
    )

    return {
        "origem": origem, "destino": destino, "movidos": movidos,
        "itens_de_nota": itens_de_nota, "notas_recalculadas": notas_recalculadas,
        "message": (f"{len(movidos)} código(s) de “{origem['nome']}” passam a cair em "
                    f"“{destino['nome']}”. Vale da próxima nota em diante"
                    + (f"; {itens_de_nota} item(ns) de nota ainda não lançada mudaram junto"
                       if itens_de_nota else "") + "."),
    }

