"""Remessa entre lojas — sai daqui, chega lá, e alguém confere no meio.

🔑 **O envio NÃO escreve no razão.** A quantidade continua contando no estoque
da ORIGEM, marcada como em trânsito; os dois movimentos nascem juntos no
recebimento. A alternativa — dar baixa no envio e entrada no recebimento —
faria o valor desaparecer das duas lojas enquanto a mercadoria estivesse no
caminho, inflando o CMV de quem mandou. Aqui o dinheiro nunca fica sem dono.

⚠️ **Dentro da mesma loja não há trânsito**: prateleira para prateleira alguém
carrega a caixa. Esse caso continua no `estoque.transferir`, imediato.

⚠️ **O custo é o do RECEBIMENTO, não o do envio.** A mercadoria foi da origem
até chegar, então quem responde por ela é o médio da origem no dia em que ela
sai de lá. Congelar o custo no envio criaria um terceiro número, que não seria
nem o de quem mandou nem o de quem recebeu.
"""

from fastapi import HTTPException

from services import estoque as motor
from services.custos import dec

ABERTA = "EM_TRANSITO"


def _local(cur, id_local: int) -> dict:
    cur.execute(
        """SELECT l.id, l.nome, l.id_unidade, u.nome AS loja
             FROM locais_estoque l
             JOIN unidades u ON u.id = l.id_unidade
            WHERE l.id = %s""", (id_local,))
    linha = cur.fetchone()
    if not linha:
        raise HTTPException(status_code=404, detail="Local não encontrado")
    return linha


def local_sugerido(cur, id_produto: int, id_unidade: int) -> int | None:
    """Onde o produto entra nesta loja, quando ninguém escolheu (182).

    Em ordem: o local padrão do cadastro, se for DESTA loja; o local onde ele já tem saldo aqui (o principal
    primeiro, depois o de mais quantidade); o local principal da loja.
    """
    cur.execute(
        """SELECT p.id_local_padrao FROM produtos p
             JOIN locais_estoque l ON l.id = p.id_local_padrao AND l.id_unidade = %s AND l.ativo
            WHERE p.id = %s""", (id_unidade, id_produto))
    r = cur.fetchone()
    if r:
        return r["id_local_padrao"]
    cur.execute(
        """SELECT s.id_local FROM estoque_saldos s
             JOIN locais_estoque l ON l.id = s.id_local AND l.ativo
            WHERE s.id_produto = %s AND s.id_unidade = %s
            ORDER BY l.principal DESC, s.quantidade DESC, l.id LIMIT 1""", (id_produto, id_unidade))
    r = cur.fetchone()
    if r:
        return r["id_local"]
    cur.execute("""SELECT id FROM locais_estoque WHERE id_unidade = %s AND ativo
                    ORDER BY principal DESC, id LIMIT 1""", (id_unidade,))
    r = cur.fetchone()
    return r["id"] if r else None


def enviar(cur, *, itens: list[dict], id_usuario: int, id_local_destino: int | None = None,
           id_unidade_destino: int | None = None,
           id_local_origem: int | None = None, observacao: str | None = None,
           id_solicitacao: int | None = None, programada: bool = False, data_envio=None) -> dict:
    """Cria a remessa. Nenhum movimento de estoque nasce aqui.

    🔑 (178) **A remessa é UM lote**: cada item diz o seu `id_local_origem` (sem ele, vale o do cabeçalho). Um envio
    com produtos da câmara e do seco é uma remessa só, e não duas. O cabeçalho guarda o primeiro local, para quem
    ainda lê o campo antigo; quem decide de onde sai, no recebimento, é o item.
    🔑 (182, pedido do dono) **Para a filial, sem local**: basta `id_unidade_destino`. O local é a filial que aponta
    no recebimento (`receber`, com a sugestão de `local_sugerido`). `id_local_destino` continua aceito (a
    solicitação da filial já diz onde quer receber).
    🔑 (209, pedido do dono) `programada=True`: a remessa nasce PROGRAMADA, com `data_envio`, montada pela tela de
    solicitações; ainda mexível, não conta como em trânsito e a filial não recebe. O "Enviar"
    (`solicitacoes_loja.enviar_remessa`) a põe EM_TRANSITO — e só então sai o aviso para a filial.
    """
    if not itens:
        raise HTTPException(status_code=400, detail="Informe ao menos um produto.")
    # 🔑 (16/12/2026) O destino pode vir só nos itens: a loja sai do primeiro deles.
    destinos_item = [int(i["id_local_destino"]) if i.get("id_local_destino") else None for i in itens]
    if not id_local_destino and not id_unidade_destino and any(destinos_item):
        id_unidade_destino = _local(cur, next(d for d in destinos_item if d))["id_unidade"]
    origens = [int(i.get("id_local_origem") or id_local_origem or 0) for i in itens]
    if not all(origens):
        raise HTTPException(status_code=400, detail="Diga de que local sai cada produto.")
    locais_origem = {o: _local(cur, o) for o in dict.fromkeys(origens)}
    origem = locais_origem[origens[0]]
    if id_local_destino:
        destino = _local(cur, id_local_destino)
    elif id_unidade_destino:
        cur.execute("SELECT id, nome, ativo FROM unidades WHERE id = %s", (id_unidade_destino,))
        loja = cur.fetchone()
        if not loja or not loja["ativo"]:
            raise HTTPException(status_code=404, detail="Loja de destino não encontrada.")
        destino = {"id": None, "nome": "local a definir", "id_unidade": loja["id"], "loja": loja["nome"]}
    else:
        raise HTTPException(status_code=400, detail="Diga para que loja vai a remessa.")
    if len({l["id_unidade"] for l in locais_origem.values()}) > 1:
        raise HTTPException(status_code=400, detail="Uma remessa sai de uma loja só.")
    for d in {d for d in destinos_item if d}:
        ld = _local(cur, d)
        if ld["id_unidade"] != destino["id_unidade"]:
            raise HTTPException(status_code=400,
                                detail=f"{ld['nome']} não é da loja de destino: uma remessa vai para uma loja só.")
    if origem["id_unidade"] == destino["id_unidade"]:
        # Quem chama é que decide o caminho; chegar aqui é erro de programação,
        # e uma remessa dentro da mesma loja ficaria esperando um recebimento
        # que ninguém faria.
        raise HTTPException(
            status_code=400,
            detail="Remessa é entre LOJAS. Dentro da mesma loja a transferência é imediata.")

    cur.execute(
        """INSERT INTO transferencias
               (id_unidade_origem, id_local_origem, id_unidade_destino, id_local_destino,
                observacao, id_usuario_envio, id_solicitacao, status, data_envio)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
        (origem["id_unidade"], origem["id"], destino["id_unidade"], destino["id"],
         observacao, id_usuario, id_solicitacao, "PROGRAMADA" if programada else ABERTA, data_envio))
    id_transferencia = cur.fetchone()["id"]

    vistos: set[tuple[int, int]] = set()
    for item, id_origem, id_destino_item in zip(itens, origens, destinos_item):
        if not item.get("id_produto"):
            # 232 (melhoria #8): item fora do cadastro — pelo nome, sem baixa na origem.
            _item_livre(cur, id_transferencia, item, id_origem, id_destino_item)
            continue
        id_produto, qtd = int(item["id_produto"]), dec(item["quantidade"])
        if qtd <= 0:
            raise HTTPException(status_code=400, detail="Quantidade precisa ser maior que zero.")
        if (id_produto, id_origem) in vistos:
            # A unicidade é do banco; conferir antes devolve uma frase em vez
            # de deixar a constraint estourar como 500.
            raise HTTPException(
                status_code=400,
                detail="O mesmo produto aparece duas vezes saindo do mesmo local. Some as quantidades.")
        vistos.add((id_produto, id_origem))
        cur.execute("SELECT nome, controla_estoque FROM produtos WHERE id = %s", (id_produto,))
        p = cur.fetchone()
        if not p:
            raise HTTPException(status_code=404, detail="Produto não encontrado")
        if not p["controla_estoque"]:
            nome = p["nome"]
            raise HTTPException(
                status_code=400,
                detail=f"{nome} não controla estoque — não há o que transferir.")
        cur.execute(
            """INSERT INTO transferencia_itens
                   (id_transferencia, id_produto, id_local_origem, qtd_enviada, observacao, id_local_destino)
               VALUES (%s, %s, %s, %s, %s, %s)""",
            (id_transferencia, id_produto, id_origem, qtd, item.get("observacao"), id_destino_item))

    # 184: o WhatsApp da loja que RECEBE, se ela marcou "remessa a caminho" em Notificações da loja.
    # (209) A programada avisa só quando for enviada.
    from services import notificacoes_loja
    if not programada:
        notificacoes_loja.avisar(
            cur, destino["id_unidade"], "remessa_a_caminho",
            [id_transferencia, notificacoes_loja.loja(cur, origem["id_unidade"]),
             notificacoes_loja.loja(cur, destino["id_unidade"]), len(itens)], str(id_transferencia))

    return {"id": id_transferencia, "status": "PROGRAMADA" if programada else ABERTA,
            "id_unidade_origem": origem["id_unidade"],
            "id_unidade_destino": destino["id_unidade"],
            "origem": f"{origem['nome']} · {origem['loja']}" if len(locais_origem) == 1
                      else f"{len(locais_origem)} locais · {origem['loja']}",
            "destino": f"{destino['nome']} · {destino['loja']}"}


def _item_livre(cur, id_transferencia: int, item: dict, id_origem: int, id_destino: int | None) -> int:
    """Põe na remessa um item que AINDA NÃO ESTÁ NO CADASTRO (232, melhoria #8, pedido do dono, 17/12/2026).

    🔑 Vai pelo nome, como o "fora do cadastro" da ordem de compra, e **sai sem baixa na origem**: lá ele nunca foi
    contado como produto, e tirar agora deixaria o estoque da origem errado. Na chegada (ou antes) alguém aponta o
    produto — então ele ENTRA no destino — ou recebe sem estoque, e fica só o registro.
    """
    nome = (item.get("descricao_livre") or "").strip()
    if not nome:
        raise HTTPException(status_code=400, detail="Escolha o produto ou escreva o nome do item fora do cadastro.")
    qtd = dec(item["quantidade"])
    if qtd <= 0:
        raise HTTPException(status_code=400, detail="Quantidade precisa ser maior que zero.")
    cur.execute(
        """INSERT INTO transferencia_itens
               (id_transferencia, id_produto, descricao_livre, um_livre, sem_baixa_origem, id_local_origem,
                qtd_enviada, observacao, id_local_destino)
           VALUES (%s, NULL, %s, %s, true, %s, %s, %s, %s) RETURNING id""",
        (id_transferencia, nome[:160], (item.get("um_livre") or "").strip()[:20] or None, id_origem, qtd,
         item.get("observacao"), id_destino))
    return cur.fetchone()["id"]


def _produto_de_estoque(cur, id_produto: int) -> dict:
    cur.execute("SELECT id, nome, controla_estoque, ativo FROM produtos WHERE id = %s", (id_produto,))
    p = cur.fetchone()
    if not p:
        raise HTTPException(status_code=404, detail="Produto não encontrado")
    if not p["controla_estoque"]:
        raise HTTPException(status_code=400, detail=f"{p['nome']} não controla estoque — escolha outro.")
    return p


def apontar_produto(cur, *, id_transferencia: int, id_item: int, id_produto: int | None) -> dict:
    """Aponta o produto do cadastro para um item que foi FORA DO CADASTRO (232, melhoria #8).

    🔑 Não é "vincular" (o vínculo de códigos da nota/PDV é outra coisa): só diz qual produto é aquele item. Ele
    continua sem baixa na origem; na chegada entra no destino como esse produto. `id_produto=None` desfaz.
    """
    r = _remessa(cur, id_transferencia, travar=True)
    if r["status"] not in (ABERTA, "PROGRAMADA"):
        raise HTTPException(status_code=409, detail="A remessa já foi recebida ou cancelada: não dá mais para apontar.")
    cur.execute("SELECT * FROM transferencia_itens WHERE id = %s AND id_transferencia = %s FOR UPDATE",
                (id_item, id_transferencia))
    i = cur.fetchone()
    if not i:
        raise HTTPException(status_code=404, detail="Item não encontrado nesta remessa.")
    if not i["sem_baixa_origem"]:
        raise HTTPException(status_code=400, detail="Só se aponta produto em item que foi fora do cadastro.")
    nome = None
    if id_produto:
        p = _produto_de_estoque(cur, int(id_produto))
        nome = p["nome"]
        cur.execute("""SELECT 1 FROM transferencia_itens WHERE id_transferencia = %s AND id_produto = %s
                          AND id_local_origem = %s AND id <> %s""",
                    (id_transferencia, p["id"], i["id_local_origem"], id_item))
        if cur.fetchone():
            raise HTTPException(status_code=409,
                                detail=f"{nome} já está nesta remessa saindo do mesmo local. Some a quantidade nele.")
    cur.execute("UPDATE transferencia_itens SET id_produto = %s WHERE id = %s", (id_produto or None, id_item))
    return {"id": id_transferencia, "id_item": id_item, "id_produto": id_produto or None,
            "id_unidade_origem": r["id_unidade_origem"], "id_unidade_destino": r["id_unidade_destino"],
            "message": (f"“{i['descricao_livre']}” agora é {nome}." if nome
                        else f"“{i['descricao_livre']}” voltou a ser item fora do cadastro.")}


def _remessa(cur, id_transferencia: int, travar: bool = False) -> dict:
    """A remessa, opcionalmente TRAVADA até o fim da transação.

    🔑 **Sem a trava, dois recebimentos simultâneos passam os dois pela
    conferência de status e lançam o dobro no razão** — que é append-only, então
    o conserto seria um estorno para cada movimento. É a mesma razão do
    `SELECT … FOR UPDATE` no saldo: a pergunta "isto ainda está aberto?" só vale
    se ninguém puder responder ao mesmo tempo.
    """
    cur.execute(
        "SELECT * FROM transferencias WHERE id = %s" + (" FOR UPDATE" if travar else ""),
        (id_transferencia,))
    r = cur.fetchone()
    if not r:
        raise HTTPException(status_code=404, detail="Remessa não encontrada")
    return r


def receber(cur, *, id_transferencia: int, conferido: dict[int, dict], id_usuario: int,
            observacao: str | None = None) -> dict:
    """Confere e dá entrada. É AQUI que o razão se mexe, nas duas lojas.

    `conferido` é `{id_item: {"qtd_recebida": …, "id_motivo_perda": …, "id_local_destino": …}}`. Item
    que não vier na lista é recebido pelo que foi enviado — quem confere marca
    a exceção, não o caso comum.
    🔑 (182) O local de entrada é do ITEM: o escolhido no recebimento; sem escolha, o do cabeçalho (remessa
    antiga ou vinda de solicitação); sem cabeçalho, o sugerido (`local_sugerido`). Tem de ser da loja de destino.
    """
    r = _remessa(cur, id_transferencia, travar=True)
    if r["status"] != ABERTA:
        # ⚠️ Receber duas vezes lançaria a mercadoria duas vezes, e o razão é
        # append-only: o conserto seria um estorno para cada movimento.
        raise HTTPException(
            status_code=409,
            detail=("Esta remessa já foi recebida." if r["status"] == "RECEBIDA"
                    else "Esta remessa ainda não foi enviada." if r["status"] == "PROGRAMADA"
                    else "Esta remessa foi cancelada."))

    cur.execute(
        """SELECT i.*, p.nome, p.um_estoque
             FROM transferencia_itens i LEFT JOIN produtos p ON p.id = i.id_produto
            WHERE i.id_transferencia = %s ORDER BY coalesce(p.nome, i.descricao_livre), i.id""", (id_transferencia,))
    itens = cur.fetchall()

    resultado, faltas = [], []
    for item in itens:
        escolha = conferido.get(item["id"]) or {}
        if item["sem_baixa_origem"]:
            resultado.append(_receber_livre(cur, r, item, escolha, observacao, id_usuario))
            continue
        enviada = dec(item["qtd_enviada"])
        bruto = escolha.get("qtd_recebida")
        recebida = enviada if bruto is None else dec(bruto)
        if recebida < 0:
            raise HTTPException(status_code=400,
                                detail="Quantidade recebida não pode ser negativa.")

        saida = entrada = perda = None
        # A observação do razão nomeia a remessa: quem cai no movimento pelo
        # razão precisa chegar ao documento, não deduzir que existe um.
        nota = observacao or r["observacao"] or f"Remessa {id_transferencia}"
        # 16/12/2026: o local que o item trouxe do envio vem antes do cabeçalho.
        id_local_entrada = (escolha.get("id_local_destino") or item["id_local_destino"] or r["id_local_destino"]
                            or local_sugerido(cur, item["id_produto"], r["id_unidade_destino"]))
        if recebida > 0:
            if not id_local_entrada:
                raise HTTPException(status_code=400,
                                    detail="A loja de destino não tem local de estoque cadastrado.")
            if escolha.get("id_local_destino") and _local(cur, id_local_entrada)["id_unidade"] != r["id_unidade_destino"]:
                raise HTTPException(status_code=400,
                                    detail="O local de entrada tem de ser da loja que está recebendo.")
            saida = motor.lancar(
                cur, id_unidade=r["id_unidade_origem"], id_local=item["id_local_origem"],
                id_produto=item["id_produto"], tipo="TRANSFERENCIA_SAIDA", quantidade=recebida,
                origem_tipo="TRANSFERENCIA",
                observacao=nota, id_usuario=id_usuario)
            entrada = motor.lancar(
                cur, id_unidade=r["id_unidade_destino"], id_local=id_local_entrada,
                id_produto=item["id_produto"], tipo="TRANSFERENCIA_ENTRADA", quantidade=recebida,
                # 🔑 O custo ATRAVESSA a fronteira: a entrada usa o médio que a
                # saída apurou. É o que faz a origem perder exatamente o valor
                # que o destino ganha — transferência não cria dinheiro, e
                # entre lojas também não pode criar.
                custo_unitario=saida["custo_unitario"],
                origem_tipo="TRANSFERENCIA", origem_id=saida["id"],
                observacao=nota, id_usuario=id_usuario)
            # 🔑 **Os dois movimentos apontam UM PARA O OUTRO**, e não para a
            # remessa. É a convenção que o razão já tinha, e dela depende a
            # apuração: `_transferencia_entre_lojas` acha o outro lado por
            # `JOIN estoque_movimentos o ON o.id = m.origem_id` para saber se a
            # mercadoria atravessou a fronteira. Apontar para a remessa faria
            # esse JOIN cair num movimento QUALQUER de mesmo id — e o CMV das
            # duas lojas passaria a depender de uma coincidência de numeração.
            # Quem liga o movimento à remessa é `transferencia_itens`.
            cur.execute("UPDATE estoque_movimentos SET origem_id = %s WHERE id = %s",
                        (entrada["id"], saida["id"]))

        falta = enviada - recebida
        if falta > 0:
            # 🔑 **O que não chegou saiu da prateleira do mesmo jeito.**
            # Transferir só o que chegou deixaria a origem com um saldo que ela
            # não tem — e a próxima contagem cobriria o buraco como ajuste de
            # inventário, que é onde a diferença some sem nome. Como PERDA ela
            # tem nome, dono e uma linha própria no CMV de quem mandou.
            perda = motor.lancar(
                cur, id_unidade=r["id_unidade_origem"], id_local=item["id_local_origem"],
                id_produto=item["id_produto"], tipo="SAIDA_PERDA", quantidade=falta,
                id_motivo_perda=escolha.get("id_motivo_perda"),
                # ⚠️ **`REMESSA`, não `TRANSFERENCIA`.** Naquele vocabulário o
                # `origem_id` é o movimento do outro lado; aqui não existe outro
                # lado — a mercadoria não chegou. Reusar a mesma palavra poria
                # um id de remessa onde a apuração espera um id de movimento.
                origem_tipo="REMESSA", origem_id=id_transferencia,
                observacao=f"Não chegou na remessa {id_transferencia}",
                id_usuario=id_usuario)
            faltas.append({"produto": item["nome"], "quantidade": float(falta),
                           "um": item["um_estoque"]})

        cur.execute(
            """UPDATE transferencia_itens
                  SET qtd_recebida = %s, id_movimento_saida = %s,
                      id_movimento_entrada = %s, id_movimento_perda = %s,
                      observacao = coalesce(%s, observacao), id_local_destino = %s
                WHERE id = %s""",
            (recebida, saida and saida["id"], entrada and entrada["id"],
             perda and perda["id"], escolha.get("observacao"),
             id_local_entrada if recebida > 0 else None, item["id"]))
        resultado.append({"id_produto": item["id_produto"], "produto": item["nome"],
                          "enviada": float(enviada), "recebida": float(recebida),
                          "falta": float(falta)})

    cur.execute(
        """UPDATE transferencias
              SET status = 'RECEBIDA', recebida_em = now(),
                  id_usuario_recebimento = %s, observacao_recebimento = %s
            WHERE id = %s""", (id_usuario, observacao, id_transferencia))
    from services import solicitacoes_loja
    solicitacoes_loja.ao_receber(cur, id_transferencia)
    return {"id": id_transferencia, "itens": resultado, "faltas": faltas}


def _receber_livre(cur, r: dict, item: dict, escolha: dict, observacao: str | None, id_usuario: int) -> dict:
    """Recebe um item que foi FORA DO CADASTRO (232, melhoria #8).

    🔑 Nada sai da origem (ele nunca foi contado lá). Com produto apontado — antes, ou agora em `escolha["id_produto"]`
    —, ENTRA no destino como entrada manual pelo custo médio da loja, ligada à remessa (`origem_tipo='REMESSA'`: o
    Excluir da remessa a estorna). Sem produto, ou com `escolha["sem_estoque"]`, fica só o registro.
    ⚠️ Não é TRANSFERENCIA_ENTRADA: essa exige o par de saída do outro lado, e a apuração do CMV procura por ele.
    """
    id_t = r["id"]
    enviada = dec(item["qtd_enviada"])
    bruto = escolha.get("qtd_recebida")
    recebida = enviada if bruto is None else dec(bruto)
    if recebida < 0:
        raise HTTPException(status_code=400, detail="Quantidade recebida não pode ser negativa.")
    id_produto = escolha.get("id_produto") or item["id_produto"]
    sem_estoque = bool(escolha.get("sem_estoque")) or not id_produto
    nome = item["descricao_livre"]
    entrada = None
    id_local_entrada = None
    if id_produto:
        p = _produto_de_estoque(cur, int(id_produto))
        nome = p["nome"]
    if not sem_estoque and recebida > 0:
        id_local_entrada = (escolha.get("id_local_destino") or item["id_local_destino"] or r["id_local_destino"]
                            or local_sugerido(cur, int(id_produto), r["id_unidade_destino"]))
        if not id_local_entrada:
            raise HTTPException(status_code=400, detail="A loja de destino não tem local de estoque cadastrado.")
        if _local(cur, id_local_entrada)["id_unidade"] != r["id_unidade_destino"]:
            raise HTTPException(status_code=400, detail="O local de entrada tem de ser da loja que está recebendo.")
        entrada = motor.lancar(
            cur, id_unidade=r["id_unidade_destino"], id_local=id_local_entrada, id_produto=int(id_produto),
            tipo="ENTRADA_MANUAL", quantidade=recebida, origem_tipo="REMESSA", origem_id=id_t,
            observacao=(f"Remessa {id_t}: chegou fora do cadastro como “{item['descricao_livre']}”"
                        + (f" — {observacao}" if observacao else "")),
            id_usuario=id_usuario)
    cur.execute(
        """UPDATE transferencia_itens
              SET qtd_recebida = %s, id_produto = %s, id_movimento_entrada = %s, recebido_sem_estoque = %s,
                  observacao = coalesce(%s, observacao), id_local_destino = %s
            WHERE id = %s""",
        (recebida, id_produto or None, entrada and entrada["id"], entrada is None, escolha.get("observacao"),
         id_local_entrada, item["id"]))
    return {"id_produto": id_produto or None, "produto": nome, "enviada": float(enviada),
            "recebida": float(recebida), "falta": float(enviada - recebida), "fora_do_cadastro": True,
            "sem_estoque": entrada is None}


def excluir(cur, *, id_transferencia: int, id_usuario: int) -> dict:
    """APAGA a remessa — só o programador (pedido do dono, 10/12/2026: remessas de teste na produção).

    🔑 **O razão continua append-only**: o que a remessa lançou (saída, entrada, perda do que não
    chegou) é ESTORNADO antes de a remessa sumir. O estoque volta ao que era, e o razão guarda o
    par movimento + estorno com o motivo. Só a remessa e os itens dela são apagados.
    ⚠️ A solicitação atendida por ela volta a ABERTA (sem remessa, ela não foi atendida); quem
    quiser apagá-la também usa o Excluir da solicitação.
    ⚠️ Se o destino já consumiu o que chegou, o estorno da entrada pode ser recusado pelo saldo: a
    transação inteira volta e nada é apagado.
    """
    r = _remessa(cur, id_transferencia, travar=True)
    cur.execute(
        """SELECT id_movimento_entrada, id_movimento_saida, id_movimento_perda
             FROM transferencia_itens WHERE id_transferencia = %s ORDER BY id""",
        (id_transferencia,))
    movimentos = [m for row in cur.fetchall() for m in
                  (row["id_movimento_entrada"], row["id_movimento_saida"], row["id_movimento_perda"]) if m]
    # A perda do que não chegou aponta para a remessa pela origem, e pode não estar no item.
    cur.execute("""SELECT id FROM estoque_movimentos WHERE origem_tipo = 'REMESSA' AND origem_id = %s""",
                (id_transferencia,))
    movimentos += [m["id"] for m in cur.fetchall() if m["id"] not in movimentos]
    # ⚠️ O que ENTROU no destino tem de ainda estar lá: estornar o que já foi usado deixaria o
    # saldo negativo (com trava, como no cancelar da lista de transferências).
    cur.execute(
        """SELECT m.id_unidade, m.id_local, m.id_produto, p.nome, l.nome AS local,
                  sum(m.quantidade) AS quantidade
             FROM estoque_movimentos m JOIN produtos p ON p.id = m.id_produto
             JOIN locais_estoque l ON l.id = m.id_local
            WHERE m.id = ANY(%s) AND m.quantidade > 0
              AND NOT EXISTS (SELECT 1 FROM estoque_movimentos e WHERE e.id_estorno_de = m.id)
            GROUP BY m.id_unidade, m.id_local, m.id_produto, p.nome, l.nome""", (movimentos,))
    for e in [dict(x) for x in cur.fetchall()]:
        cur.execute("""SELECT quantidade FROM estoque_saldos
                        WHERE id_unidade = %s AND id_local = %s AND id_produto = %s FOR UPDATE""",
                    (e["id_unidade"], e["id_local"], e["id_produto"]))
        saldo = dec((cur.fetchone() or {}).get("quantidade"))
        if saldo < dec(e["quantidade"]):
            raise HTTPException(
                status_code=409,
                detail=f"Parte de {e['nome']} já saiu de {e['local']} ({saldo:g} de "
                       f"{dec(e['quantidade']):g}). Acerte o saldo antes de excluir a remessa.")
    estornados = 0
    for id_mov in movimentos:
        cur.execute("SELECT 1 FROM estoque_movimentos WHERE id_estorno_de = %s", (id_mov,))
        if cur.fetchone():
            continue
        motor.estornar(cur, id_mov, id_usuario,
                               motivo=f"Remessa {id_transferencia} excluída")
        estornados += 1
    cur.execute(
        """UPDATE transferencia_solicitacoes
              SET status = 'ABERTA', atendida_em = NULL, id_usuario_atendimento = NULL,
                  chave_atendimento = NULL, id_transferencia = NULL
            WHERE id_transferencia = %s""", (id_transferencia,))
    reabertas = cur.rowcount
    from services import solicitacoes_loja
    reabertas += solicitacoes_loja.ao_desfazer(cur, id_transferencia, "excluída")
    cur.execute("DELETE FROM transferencias WHERE id = %s", (id_transferencia,))
    return {"id": id_transferencia, "status_anterior": r["status"], "estornados": estornados,
            "solicitacoes_reabertas": reabertas}


def cancelar(cur, *, id_transferencia: int, id_usuario: int) -> dict:
    """Desiste da remessa. **Não estorna nada** — nada foi lançado."""
    r = _remessa(cur, id_transferencia, travar=True)
    if r["status"] not in (ABERTA, "PROGRAMADA"):
        raise HTTPException(
            status_code=409,
            detail=("Remessa já recebida — o caminho agora é estornar os movimentos."
                    if r["status"] == "RECEBIDA" else "Remessa já cancelada."))
    cur.execute(
        """UPDATE transferencias SET status = 'CANCELADA', cancelada_em = now(),
                  id_usuario_cancelamento = %s WHERE id = %s""",
        (id_usuario, id_transferencia))
    # 209: os itens solicitados que ela levava voltam para "solicitado".
    from services import solicitacoes_loja
    solicitacoes_loja.ao_desfazer(cur, id_transferencia, "cancelada")
    return {"id": id_transferencia, "status": "CANCELADA"}


NAO_RECEBIDAS = (ABERTA, "PROGRAMADA")


def _item_na_remessa(cur, id_transferencia: int, *, id_produto: int, id_local_origem: int, quantidade,
                     id_local_destino: int | None, observacao: str | None) -> bool:
    """Põe a linha na remessa; se o produto já sai do mesmo local, SOMA. Devolve True quando somou."""
    if not id_produto:
        raise HTTPException(status_code=400, detail="Item sem produto: use o item fora do cadastro.")
    cur.execute(
        """INSERT INTO transferencia_itens
               (id_transferencia, id_produto, id_local_origem, qtd_enviada, observacao, id_local_destino)
           VALUES (%s, %s, %s, %s, %s, %s)
           ON CONFLICT (id_transferencia, id_produto, id_local_origem) DO UPDATE
              SET qtd_enviada = transferencia_itens.qtd_enviada + EXCLUDED.qtd_enviada,
                  id_local_destino = coalesce(transferencia_itens.id_local_destino, EXCLUDED.id_local_destino),
                  observacao = CASE WHEN EXCLUDED.observacao IS NULL THEN transferencia_itens.observacao
                                    WHEN transferencia_itens.observacao IS NULL THEN EXCLUDED.observacao
                                    ELSE transferencia_itens.observacao || ' · ' || EXCLUDED.observacao END
           RETURNING (xmax <> 0) AS somou""",
        (id_transferencia, id_produto, id_local_origem, quantidade, observacao, id_local_destino))
    return bool(cur.fetchone()["somou"])


def incluir_itens(cur, *, id_transferencia: int, itens: list[dict], id_usuario: int) -> dict:
    """Acrescenta produtos a uma remessa que ainda NÃO foi recebida (melhoria #6, 16/12/2026, pedido do dono).

    🔑 Pode porque o envio não escreve no razão: até o Receber, a remessa é só uma lista. Programada ou em trânsito,
    tanto faz — a recebida está travada (o estoque já se mexeu) e a cancelada acabou.
    ⚠️ Só ACRESCENTA: produto que já sai do mesmo local soma na linha. Tirar ou diminuir continua sendo cancelar (ou,
    na programada, o "Tirar" dos solicitados).
    """
    if not itens:
        raise HTTPException(status_code=400, detail="Informe ao menos um produto.")
    r = _remessa(cur, id_transferencia, travar=True)
    if r["status"] not in NAO_RECEBIDAS:
        raise HTTPException(
            status_code=409,
            detail=(f"A remessa {id_transferencia} já foi recebida: não dá mais para incluir itens."
                    if r["status"] == "RECEBIDA" else f"A remessa {id_transferencia} está cancelada."))
    novos, somados = 0, 0
    for item in itens:
        if not item.get("id_produto"):
            id_destino = int(item["id_local_destino"]) if item.get("id_local_destino") else None
            if id_destino and _local(cur, id_destino)["id_unidade"] != r["id_unidade_destino"]:
                raise HTTPException(status_code=400, detail="O local de entrada precisa ser da loja que recebe.")
            _item_livre(cur, id_transferencia, item, int(item.get("id_local_origem") or r["id_local_origem"]),
                        id_destino)
            novos += 1
            continue
        id_produto, qtd = int(item["id_produto"]), dec(item["quantidade"])
        if qtd <= 0:
            raise HTTPException(status_code=400, detail="Quantidade precisa ser maior que zero.")
        id_origem = int(item.get("id_local_origem") or r["id_local_origem"])
        lo = _local(cur, id_origem)
        if lo["id_unidade"] != r["id_unidade_origem"]:
            raise HTTPException(status_code=400,
                                detail=f"{lo['nome']} não é da loja que manda a remessa ({lo['loja']}).")
        id_destino = int(item["id_local_destino"]) if item.get("id_local_destino") else None
        if id_destino and _local(cur, id_destino)["id_unidade"] != r["id_unidade_destino"]:
            raise HTTPException(status_code=400, detail="O local de entrada precisa ser da loja que recebe.")
        cur.execute("SELECT nome, controla_estoque FROM produtos WHERE id = %s", (id_produto,))
        p = cur.fetchone()
        if not p:
            raise HTTPException(status_code=404, detail="Produto não encontrado")
        if not p["controla_estoque"]:
            raise HTTPException(status_code=400, detail=f"{p['nome']} não controla estoque — não há o que transferir.")
        if _item_na_remessa(cur, id_transferencia, id_produto=id_produto, id_local_origem=id_origem, quantidade=qtd,
                            id_local_destino=id_destino, observacao=item.get("observacao")):
            somados += 1
        else:
            novos += 1
    partes = []
    if novos:
        partes.append(f"{novos} {'item novo' if novos == 1 else 'itens novos'}")
    if somados:
        partes.append(f"{somados} somado{'s' if somados > 1 else ''} ao que já ia")
    return {"id": id_transferencia, "status": r["status"], "novos": novos, "somados": somados,
            "id_unidade_origem": r["id_unidade_origem"],
            "message": f"Remessa {id_transferencia}: " + " e ".join(partes) + "."}


def juntar(cur, *, ids: list[int], id_usuario: int) -> dict:
    """Junta várias remessas não recebidas numa só — a de número mais baixo (melhoria #6, pedido do dono).

    🔑 Só entre remessas da MESMA loja para a MESMA loja e na MESMA situação (todas programadas ou todas em trânsito):
    misturar faria uma programada virar enviada, ou uma em trânsito deixar de poder ser recebida, sem ninguém pedir.
    🔑 Os itens MUDAM de remessa (o mesmo produto do mesmo local soma) e as outras SOMEM do cadastro (1.4.04, pedido do
    dono: "podem sumir, mantendo somente a que sobrou"). Pode apagar porque remessa não recebida não lançou nada no
    razão; o rastro fica na anotação "Juntou as remessas …" da que ficou e na auditoria.
    🔑 Os vínculos vão junto: os pedidos da solicitação (por item e a antiga), e o envio da tela de tarefas, que passa
    a apontar para a remessa que ficou — senão o "Cancelar" dele apontaria para uma remessa que não existe mais.
    ⚠️ O local de entrada que vinha no CABEÇALHO da remessa absorvida desce para os itens dela (a que fica tem o seu).
    """
    ids = sorted({int(i) for i in ids})
    if len(ids) < 2:
        raise HTTPException(status_code=400, detail="Escolha pelo menos duas remessas para juntar.")
    # Trava na ordem do id: duas junções ao mesmo tempo não se cruzam.
    remessas = [_remessa(cur, i, travar=True) for i in ids]
    for r in remessas:
        if r["status"] not in NAO_RECEBIDAS:
            raise HTTPException(
                status_code=409,
                detail=f"A remessa {r['id']} " + ("já foi recebida." if r["status"] == "RECEBIDA" else "está cancelada.")
                       + " Só se juntam remessas que ainda não foram recebidas.")
    if len({(r["id_unidade_origem"], r["id_unidade_destino"]) for r in remessas}) > 1:
        raise HTTPException(status_code=400,
                            detail="Só se juntam remessas que saem da mesma loja e vão para a mesma loja.")
    if len({r["status"] for r in remessas}) > 1:
        raise HTTPException(status_code=400,
                            detail="Junte remessas na mesma situação: todas programadas ou todas em trânsito.")
    alvo, outras = remessas[0], remessas[1:]
    movidos = 0
    for r in outras:
        # 232: o item fora do cadastro muda de remessa como está (não soma: não há produto para somar).
        cur.execute("""UPDATE transferencia_itens
                          SET id_transferencia = %s, id_local_destino = coalesce(id_local_destino, %s)
                        WHERE id_transferencia = %s AND sem_baixa_origem""",
                    (alvo["id"], r["id_local_destino"], r["id"]))
        movidos += cur.rowcount
        cur.execute("""SELECT id_produto, id_local_origem, qtd_enviada, id_local_destino, observacao
                         FROM transferencia_itens WHERE id_transferencia = %s ORDER BY id""", (r["id"],))
        for i in cur.fetchall():
            _item_na_remessa(cur, alvo["id"], id_produto=i["id_produto"], id_local_origem=i["id_local_origem"],
                             quantidade=i["qtd_enviada"],
                             id_local_destino=i["id_local_destino"] or r["id_local_destino"],
                             observacao=i["observacao"])
            movidos += 1
        cur.execute("DELETE FROM transferencia_itens WHERE id_transferencia = %s", (r["id"],))
        cur.execute("UPDATE solicitacao_itens SET id_transferencia = %s WHERE id_transferencia = %s",
                    (alvo["id"], r["id"]))
        cur.execute("UPDATE transferencia_solicitacoes SET id_transferencia = %s WHERE id_transferencia = %s",
                    (alvo["id"], r["id"]))
        # O envio da tela de tarefas: troca o número na lista dele, sem repetir.
        cur.execute(
            """UPDATE tarefa_envios e
                  SET referencias = jsonb_set(e.referencias, '{remessas}', (
                        SELECT coalesce(jsonb_agg(DISTINCT CASE WHEN x::int = %s THEN %s ELSE x::int END), '[]')
                          FROM jsonb_array_elements_text(e.referencias -> 'remessas') x))
                WHERE e.referencias -> 'remessas' @> jsonb_build_array(%s)""",
            (r["id"], alvo["id"], r["id"]))
        # Os vínculos já passaram para a que fica: agora a absorvida pode sumir.
        cur.execute("DELETE FROM transferencias WHERE id = %s", (r["id"],))
    juntadas = [r["id"] for r in outras]
    texto = f"Juntou as remessas {', '.join(map(str, juntadas))}."
    cur.execute(
        """UPDATE transferencias
              SET observacao = CASE WHEN coalesce(observacao, '') = '' THEN %s ELSE observacao || ' — ' || %s END,
                  data_envio = coalesce(data_envio, %s)
            WHERE id = %s""", (texto, texto, min((r["data_envio"] for r in outras if r.get("data_envio")), default=None),
                               alvo["id"]))
    cur.execute("SELECT count(*) AS n FROM transferencia_itens WHERE id_transferencia = %s", (alvo["id"],))
    n = cur.fetchone()["n"]
    return {"id": alvo["id"], "juntadas": juntadas, "itens": n, "status": alvo["status"],
            "id_unidade_origem": alvo["id_unidade_origem"],
            "message": (f"Remessas {', '.join(map(str, juntadas))} juntadas na nº {alvo['id']} "
                        f"({n} {'item' if n == 1 else 'itens'}). As outras saíram do cadastro.")}


def consulta_da_lista(*, id_unidade: int, status: str | None = None) -> tuple[str, tuple]:
    """O SQL **sem LIMIT** — o total usa o mesmo texto e os mesmos parâmetros.

    ⚠️ Uma cópia do filtro escrita à mão divergiria no primeiro `WHERE` novo, e
    o rodapé passaria a contar outra coisa que não a lista.
    ⚠️ Parâmetros POSICIONAIS porque `paginacao.pagina` faz `tuple(params)` —
    um dicionário viraria a tupla das CHAVES, calada, e a consulta falharia
    dizendo que falta argumento.
    """
    sql = """
SELECT t.id, t.status, t.enviada_em, t.recebida_em, t.observacao, t.data_envio,
       t.id_unidade_origem, t.id_unidade_destino,
       uo.nome AS loja_origem, ud.nome AS loja_destino,
       CASE WHEN (SELECT count(DISTINCT i.id_local_origem) FROM transferencia_itens i
                   WHERE i.id_transferencia = t.id) > 1
            THEN (SELECT count(DISTINCT i.id_local_origem) FROM transferencia_itens i
                   WHERE i.id_transferencia = t.id) || ' locais'
            ELSE lo.nome END AS local_origem,
       -- 182: remessa para a filial sem local: quem aponta é a filial, no recebimento.
       coalesce(ld.nome, CASE WHEN t.status = 'RECEBIDA' THEN 'no recebimento' ELSE 'a definir na filial' END)
           AS local_destino, t.id_solicitacao,
       ue.nome AS enviada_por,
       (SELECT count(*) FROM transferencia_itens i WHERE i.id_transferencia = t.id) AS itens,
       (SELECT coalesce(sum(i.qtd_enviada), 0) FROM transferencia_itens i
         WHERE i.id_transferencia = t.id) AS quantidade
  FROM transferencias t
  JOIN unidades uo ON uo.id = t.id_unidade_origem
  JOIN unidades ud ON ud.id = t.id_unidade_destino
  JOIN locais_estoque lo ON lo.id = t.id_local_origem
  LEFT JOIN locais_estoque ld ON ld.id = t.id_local_destino
  LEFT JOIN usuarios ue ON ue.id = t.id_usuario_envio
 WHERE (%s::text IS NULL OR t.status = %s)
   -- ⚠️ **A loja atual vê os dois lados**: o que ela mandou e o que ela
   -- espera. Filtrar só pela origem esconderia da filial justamente a remessa
   -- que ela precisa receber.
   AND (t.id_unidade_origem = %s OR t.id_unidade_destino = %s)
 ORDER BY t.enviada_em DESC, t.id DESC
"""
    return sql, (status, status, id_unidade, id_unidade)


def obter(cur, id_transferencia: int) -> dict:
    _remessa(cur, id_transferencia)
    cur.execute(
        """SELECT t.*, uo.nome AS loja_origem, ud.nome AS loja_destino,
                  lo.nome AS local_origem, ld.nome AS local_destino,
                  ue.nome AS enviada_por, ur.nome AS recebida_por
             FROM transferencias t
             JOIN unidades uo ON uo.id = t.id_unidade_origem
             JOIN unidades ud ON ud.id = t.id_unidade_destino
             JOIN locais_estoque lo ON lo.id = t.id_local_origem
             LEFT JOIN locais_estoque ld ON ld.id = t.id_local_destino
             LEFT JOIN usuarios ue ON ue.id = t.id_usuario_envio
             LEFT JOIN usuarios ur ON ur.id = t.id_usuario_recebimento
            WHERE t.id = %s""", (id_transferencia,))
    cabecalho = dict(cur.fetchone())
    cur.execute(
        """SELECT i.id, i.id_produto, i.qtd_enviada, i.qtd_recebida, i.observacao,
                  i.id_movimento_saida, i.id_movimento_entrada, i.id_movimento_perda,
                  -- 232: item fora do cadastro — o nome escrito e se já apontaram o produto.
                  coalesce(p.nome, i.descricao_livre) AS nome, p.codigo, coalesce(p.um_estoque, i.um_livre) AS um_estoque,
                  i.sem_baixa_origem AS fora_do_cadastro, i.descricao_livre, i.recebido_sem_estoque,
                  i.id_local_origem, lio.nome AS local_origem_item,
                  i.id_local_destino, lid.nome AS local_destino_item,
                  -- O saldo de HOJE na prateleira de onde vai sair: quem
                  -- confere precisa saber se a baixa vai deixar a origem
                  -- negativa antes de apertar o botão.
                  coalesce((SELECT s.quantidade FROM estoque_saldos s
                             WHERE s.id_produto = i.id_produto
                               AND s.id_local = i.id_local_origem), 0) AS saldo_origem
             FROM transferencia_itens i LEFT JOIN produtos p ON p.id = i.id_produto
             JOIN locais_estoque lio ON lio.id = i.id_local_origem
             LEFT JOIN locais_estoque lid ON lid.id = i.id_local_destino
            WHERE i.id_transferencia = %(t)s ORDER BY coalesce(p.nome, i.descricao_livre), i.id""",
        {"t": id_transferencia})
    itens = [dict(i) for i in cur.fetchall()]
    # 🔑 182: em trânsito, cada item já vem com o local SUGERIDO para entrar — a tela de receber pré-escolhe.
    if cabecalho["status"] == ABERTA:
        for i in itens:
            i["id_local_sugerido"] = (i["id_local_destino"] or cabecalho["id_local_destino"]
                                      or (local_sugerido(cur, i["id_produto"], cabecalho["id_unidade_destino"])
                                          if i["id_produto"] else None))
    if not cabecalho.get("local_destino"):
        cabecalho["local_destino"] = ("no recebimento" if cabecalho["status"] == "RECEBIDA"
                                      else "a definir na filial")
    # 209: de que pedido veio cada item (a solicitação por item).
    from services import solicitacoes_loja
    return {**cabecalho, "itens": itens, "solicitados": solicitacoes_loja.itens_da_remessa(cur, id_transferencia)}


def em_transito_por_local(cur, id_unidade: int) -> dict[tuple[int, int], float]:
    """Quanto de cada produto já foi despachado desta loja e ainda não chegou.

    🔑 **Ele continua no saldo, e é por isso que precisa aparecer.** A tela de
    saldos mostraria 12 KG numa prateleira de onde 10 já saíram no carro —
    verdade contábil e mentira operacional. Sem este número, a segunda remessa
    do dia despacharia mercadoria que já está na estrada.
    """
    cur.execute(
        """SELECT i.id_produto, i.id_local_origem, sum(i.qtd_enviada) AS qtd
             FROM transferencia_itens i JOIN transferencias t ON t.id = i.id_transferencia
            WHERE t.status = %s AND t.id_unidade_origem = %s AND NOT i.sem_baixa_origem
            GROUP BY 1, 2""", (ABERTA, id_unidade))
    return {(l["id_produto"], l["id_local_origem"]): float(l["qtd"]) for l in cur.fetchall()}
