"""O que precisa de atenção hoje.

Um sistema de CMV sabe muita coisa que ninguém vai procurar: o insumo que
acabou, o lote que vence sexta, a nota que não entrou porque falta vincular um
item. Este módulo junta tudo isso num lugar só, com severidade e link — para o
dono abrir uma tela e ver o que fazer, em vez de descobrir no fim do mês.

Cada alerta responde três coisas: **o que é**, **quanto é** e **o que fazer**.
"""

import relogio
from datetime import date, timedelta

from services import painel_estoque, periodos, produtos_em_uso
from services.custos import dec

CRITICO, ATENCAO, AVISO = "critico", "atencao", "aviso"


# Cada alerta só aparece para quem pode fazer algo a respeito.
CHAVES = {
    "estoque.negativo": "estoque.saldos",
    "estoque.minimo": "estoque.saldos",
    "estoque.vencido": "estoque.saldos",
    "estoque.vencendo": "estoque.saldos",
    "estoque.provisorio": "estoque.saldos",
    "compras.pendencias": "compras.notas",
    "compras.nao_lancadas": "compras.notas",
    # A ordem de compra esperando sim (165): só quem pode aprovar.
    "compras.ordem_aguardando": "compras.ordem_aprovar",
    # E a aprovada esperando a compra (03/12/2026): só quem compra.
    "compras.ordem_a_comprar": "compras.ordem_comprar",
    "cadastro.rascunho": "cadastros.produtos",
    "fichas.faltando": "fichas.visualizar",
    "producao.ficha_provisoria": "fichas.visualizar",
    "cmv.sem_vinculo": "cmv.painel",
    "cmv.mes_aberto": "cmv.painel",
    # ⚠️ A falha vai para quem mexe na integração; a venda parada, para quem lê
    # o CMV — é o número dele que fica errado.
    "integracao.pdv": "integracao.pdv",
    "integracao.omie": "integracao.omie",
    "vendas.paradas": "cmv.painel",
    # O patrimônio (139): quem vê os bens vê o que está parado ou vencido.
    "patrimonio.critico_parado": "patrimonio.ver",
    "patrimonio.preventiva_vencida": "patrimonio.ver",
    "patrimonio.preventiva_30": "patrimonio.ver",
    "patrimonio.a_cadastrar": "patrimonio.ver",
    # (169) Caíam no padrão (`estoque.saldos`): apareciam para quem não podia agir.
    # "Terminei" (172): vê quem pode FECHAR a contagem.
    "inventario.terminado": "estoque.ajuste",
    "producao.agendar": "producao.agenda",
    "producao.atrasada": "producao.agenda",
    "etiquetas.vencidas": "etiquetas.imprimir",
    "etiquetas.hoje": "etiquetas.imprimir",
    "pedidos.parados": ("pedidos.ver", "pedidos.operar"),
    "pedidos.sem_pdv": ("pedidos.ver", "pedidos.operar"),
    "pedidos.os_atrasada": ("pedidos.producao", "pedidos.operar"),
    # (176) A gôndola vazia: quem repõe é quem pode agir.
    "gondolas.ruptura": "gondolas.repor",
    # (173) O vale comprado pelo site: quem confirma o pagamento é quem pode agir.
    "vales.comprovante": "vales.confirmar",
}


def visiveis(ctx, alertas: list[dict]) -> list[dict]:
    """Só os alertas sobre os quais ESTA pessoa pode agir.

    🔑 (169) Uma regra para as duas portas: a tela de Alertas filtrava e o Início não — quem só
    conta via nota a lançar e pedido do site.
    """
    def pode(chave: str) -> bool:
        exige = CHAVES.get(chave, "estoque.saldos")
        return any(ctx.pode(c) for c in ((exige,) if isinstance(exige, str) else exige))
    return [a for a in alertas if pode(a["chave"])]


def _um(cur, sql: str, params: tuple = ()) -> dict:
    cur.execute(sql, params)
    linha = cur.fetchone()
    return dict(linha) if linha else {}


def levantar(cur, id_unidade: int) -> list[dict]:
    alertas: list[dict] = []

    def juntar(chave, severidade, titulo, quantidade, detalhe, acao, href, valor=None):
        if quantidade:
            alertas.append({
                "chave": chave, "severidade": severidade, "titulo": titulo,
                "quantidade": int(quantidade), "detalhe": detalhe, "acao": acao,
                "href": href, "valor": float(valor) if valor is not None else None,
            })

    dias = _um(cur, "SELECT alerta_validade_dias FROM parametros WHERE id_unidade = %s",
               (id_unidade,)).get("alerta_validade_dias", 15)

    # ---------------------------------------------------------------- estoque
    # 🔑 **As MESMAS contagens do painel de estoque, e o link leva à lista JÁ filtrada**
    # (22/10/2026, pedido do dono: "ao clicar, ir para a listagem para poder tomar a melhor
    # decisão"). Antes o link abria Saldos inteiro, e o "abaixo do mínimo" contava
    # PRATELEIRA enquanto a lista por produto mostrava PRODUTO — o número do alerta não era
    # o da lista. Agora negativo é por prateleira e mínimo é por produto (a soma da loja),
    # nos três lugares.
    cont = painel_estoque.contagens(cur, id_unidade)
    juntar("estoque.negativo", CRITICO, "Produto com saldo negativo",
           cont["negativos"]["prateleiras"],
           "Saiu mais do que havia — falta lançar uma entrada ou a contagem está errada.",
           "conferir no estoque", "/estoque?visao=prateleira&situacao=negativo")

    juntar("estoque.minimo", ATENCAO, "Abaixo do estoque mínimo", cont["abaixo_do_minimo"],
           "Vai faltar antes da próxima entrega se ninguém comprar.",
           "ver quais", "/estoque?visao=produto&situacao=minimo")

    # O que falta e a casa PRODUZ não se resolve comprando: entra na agenda.
    # Separado do alerta acima de propósito — a ação é outra, e um alerta que
    # aponta para o lugar errado é um alerta que ninguém segue.
    r = _um(cur, """
        SELECT count(*) AS n FROM produtos p
         WHERE p.ativo AND p.producao_propria AND p.modo_producao = 'PARA_ESTOQUE'
           AND p.estoque_minimo IS NOT NULL
           AND EXISTS (SELECT 1 FROM fichas_tecnicas f
                        WHERE f.id_produto = p.id AND f.status = 'HOMOLOGADA')
           AND NOT EXISTS (SELECT 1 FROM producao_agenda a
                            WHERE a.id_produto = p.id AND a.status = 'PLANEJADA'
                              AND a.data_prevista >= current_date)
           AND coalesce((SELECT sum(s.quantidade) FROM estoque_saldos s
                          WHERE s.id_produto = p.id AND s.id_unidade = %s), 0)
               < p.estoque_minimo""", (id_unidade,))
    juntar("producao.agendar", ATENCAO, "Produzido abaixo do mínimo, sem agenda", r.get("n"),
           "A cozinha faz isto — mas ninguém marcou quando. Vai faltar no meio do serviço.",
           "pôr na agenda", "/producao")

    r = _um(cur, """
        SELECT count(*) AS n FROM producao_agenda
         WHERE id_unidade = %s AND status = 'PLANEJADA' AND data_prevista < current_date""",
            (id_unidade,))
    juntar("producao.atrasada", ATENCAO, "Produção planejada e não feita", r.get("n"),
           "O dia passou e a linha continua na agenda — ou se produz, ou se cancela.",
           "ver a agenda", "/producao")

    r = _um(cur, """
        SELECT count(*) AS n, coalesce(sum(el.quantidade * s.custo_medio), 0) AS valor
          FROM estoque_lotes el
          JOIN produtos p ON p.id = el.id_produto
          LEFT JOIN estoque_saldos s
                 ON s.id_produto = el.id_produto AND s.id_local = el.id_local
         WHERE el.id_unidade = %s AND el.quantidade > 0 AND el.validade IS NOT NULL
           AND el.validade < current_date""", (id_unidade,))
    juntar("estoque.vencido", CRITICO, "Lote vencido no estoque", r.get("n"),
           "Já passou da validade e continua contando como estoque bom.",
           "dar baixa como perda", "/estoque", r.get("valor"))

    r = _um(cur, """
        SELECT count(*) AS n FROM estoque_lotes el
         WHERE el.id_unidade = %s AND el.quantidade > 0 AND el.validade IS NOT NULL
           AND el.validade >= current_date AND el.validade <= current_date + %s""",
            (id_unidade, dias))
    juntar("estoque.vencendo", ATENCAO, f"Vence nos próximos {dias} dias", r.get("n"),
           "Dá tempo de usar antes de virar perda.", "ver os lotes", "/alertas")

    # 🔑 As ETIQUETAS (módulo de Etiquetas, 100): o pote aberto e a produção da
    # cozinha vencem em horas, não em semanas — a janela do lote não os pega a tempo.
    r = _um(cur, """
        SELECT count(*) FILTER (WHERE vence_em < now()) AS vencidas,
               count(*) FILTER (WHERE vence_em >= now()
                                  AND vence_em::date = current_date) AS hoje
          FROM etiquetas WHERE id_unidade = %s AND status = 'ATIVA'""", (id_unidade,))
    juntar("etiquetas.vencidas", CRITICO, "Etiqueta vencida", r.get("vencidas"),
           "O pote passou da validade e continua na câmara.",
           "descartar pela etiqueta", "/etiquetas/painel?situacao=vencidas")
    juntar("etiquetas.hoje", ATENCAO, "Etiqueta vence hoje", r.get("hoje"),
           "Usar hoje ou descartar no fim do dia.", "ver as etiquetas",
           "/etiquetas/painel?situacao=hoje")

    # 🔑 O PATRIMÔNIO (139): o equipamento crítico parado é venda que não sai ou insumo que
    # estraga; a preventiva vencida é a quebra que ainda dá para evitar. O link leva à lista
    # já filtrada.
    from services import patrimonio
    r = patrimonio.alertas(cur, id_unidade)
    juntar("patrimonio.critico_parado", CRITICO, "Equipamento crítico parado",
           r.get("criticos_parados"),
           "Criticidade alta, em manutenção ou parado — a venda ou o insumo dependem dele.",
           "ver os equipamentos", "/patrimonio?criticidade=ALTA&situacao=PARADOS")
    juntar("patrimonio.preventiva_vencida", ATENCAO, "Preventiva vencida", r.get("vencidas"),
           "Passou da data da manutenção preventiva — é a quebra que ainda dá para evitar.",
           "agendar o técnico", "/patrimonio?preventiva=VENCIDA")
    juntar("patrimonio.preventiva_30", AVISO, f"Preventiva nos próximos {patrimonio.JANELA_DIAS} dias",
           r.get("vencendo"), "Dá tempo de marcar com a assistência antes de vencer.",
           "ver quais", "/patrimonio?preventiva=VENCE_30")
    # 🔑 O produto Patrimônio que ENTROU (nota, entrada) e não virou bem: cada item físico
    # precisa do cadastro dele para ter plaqueta e manutenção (pedido do dono, 27/10/2026).
    juntar("patrimonio.a_cadastrar", ATENCAO, "Patrimônio que entrou e não virou bem",
           r.get("a_cadastrar_itens"),
           "Entrou no estoque como Patrimônio — cada item precisa ser cadastrado como bem.",
           "cadastrar os bens", "/patrimonio#a-cadastrar")

    # 🔑 Os PEDIDOS do site (101): pedido novo parado é cliente esperando resposta, e o
    # confirmado sem lançamento no PDV é venda que ainda não existe no caixa.
    r = _um(cur, """
        SELECT count(*) FILTER (WHERE situacao = 'NOVO'
                                  AND criado_em < now() - interval '15 minutes') AS parados,
               count(*) FILTER (WHERE situacao IN ('CONFIRMADO', 'ENTREGUE')
                                  AND lancado_pdv_em IS NULL) AS sem_pdv
          FROM pedidos WHERE id_unidade = %s""", (id_unidade,))
    juntar("pedidos.parados", CRITICO, "Pedido do site esperando confirmação", r.get("parados"),
           "Há mais de 15 minutos sem resposta — o cliente está esperando.",
           "confirmar ou recusar", "/pedidos/painel")
    juntar("pedidos.sem_pdv", ATENCAO, "Pedido confirmado e não lançado no PDV", r.get("sem_pdv"),
           "Lance no PDV e marque aqui — senão a venda não entra no caixa nem no CMV.",
           "ver os pedidos", "/pedidos?situacao=sem_pdv")
    # 🔑 219 (etapa 4: "OS atrasada — entrega amanhã e nada marcado"): OS aberta, entrega até o fim de amanhã, nenhuma
    # linha marcada.
    r = _um(cur, """
        SELECT count(*) AS n FROM ordens_servico o JOIN pedidos p ON p.id = o.id_pedido
         WHERE o.id_unidade = %s AND o.situacao = 'ABERTA' AND p.situacao = 'CONFIRMADO'
           AND (p.para_quando AT TIME ZONE 'America/Sao_Paulo')::date <= %s
           AND NOT EXISTS (SELECT 1 FROM ordem_servico_itens i WHERE i.id_os = o.id AND i.feito_em IS NOT NULL)""",
            (id_unidade, relogio.hoje_da_casa() + timedelta(days=1)))
    juntar("pedidos.os_atrasada", CRITICO, "OS com entrega até amanhã ainda não começada", r.get("n"),
           "Nada marcado na ordem de serviço e a entrega é hoje ou amanhã: confira com a produção.",
           "ver a produção", "/pedidos/producao?situacao=abertas")

    # 🔑 (176) A RUPTURA DE GÔNDOLA: item do planograma de hoje zerado ou no ponto de reposição.
    from services import gondolas
    juntar("gondolas.ruptura", ATENCAO, "Gôndola vazia ou no ponto de reposição",
           gondolas.em_ruptura(cur, id_unidade, relogio.hoje_da_casa()),
           "Item do planograma de hoje sem saldo na gôndola (ou no ponto): repor antes que o cliente procure.",
           "ver a reposição", "/gondolas/reposicao")

    # 🔑 (173) O VALE comprado pelo site com o comprovante enviado: o cliente pagou e espera o vale.
    r = _um(cur, """
        SELECT count(*) AS n FROM vales
         WHERE id_unidade = %s AND origem = 'SITE' AND situacao = 'AGUARDANDO'
           AND comprovante_url IS NOT NULL""", (id_unidade,))
    juntar("vales.comprovante", CRITICO, "Vale do site com comprovante para conferir", r.get("n"),
           "O cliente diz que pagou o Pix: confira no extrato, confirme e envie o vale.",
           "conferir o pagamento", "/vales/emissao?situacao=AGUARDANDO")

    # 🔑 A ORDEM DE COMPRA aguardando aprovação (165): enquanto ninguém aprova, quem compra
    # não vê o pedido. Só para quem aprova (`CHAVES`, neste arquivo).
    # 🔑 (03/12/2026, pedido do dono: "alerta quando tem ordem de compra pendente de compra e
    # aprovação pelas pessoas competentes") Os dois lados da ordem, cada um para quem pode agir:
    # aguardando → quem APROVA; a comprar (já aprovado, ou de quem não precisa de aprovação) →
    # quem COMPRA. O "Urgente — hoje" esperando vira CRÍTICO: é o insumo que falta no serviço de hoje.
    r = _um(cur, """
        SELECT count(*) FILTER (WHERE status = 'AGUARDANDO') AS aguardando,
               count(*) FILTER (WHERE status = 'AGUARDANDO' AND urgencia = 'HOJE') AS aguardando_hoje,
               count(*) FILTER (WHERE status = 'A_COMPRAR') AS a_comprar,
               count(*) FILTER (WHERE status = 'A_COMPRAR' AND urgencia = 'HOJE') AS a_comprar_hoje
          FROM ordem_compra_itens
         WHERE id_unidade = %s AND status IN ('AGUARDANDO', 'A_COMPRAR')""", (id_unidade,))
    urg = lambda n: f" {n} {'é urgente' if n == 1 else 'são urgentes'} para hoje." if n else ""  # noqa: E731
    juntar("compras.ordem_aguardando", CRITICO if r.get("aguardando_hoje") else ATENCAO,
           "Pedido de compra aguardando aprovação", r.get("aguardando"),
           "Só vai para a lista de quem compra depois de aprovado." + urg(r.get("aguardando_hoje")),
           "aprovar ou recusar", "/compras/ordens?aba=AGUARDANDO")
    juntar("compras.ordem_a_comprar", CRITICO if r.get("a_comprar_hoje") else ATENCAO,
           "Pedido de compra esperando ser comprado", r.get("a_comprar"),
           "Já pode ser comprado: marque como comprado quando fizer o pedido ao fornecedor."
           + urg(r.get("a_comprar_hoje")),
           "ver o que comprar", "/compras/ordens?aba=A_COMPRAR")

    r = _um(cur, """
        SELECT count(*) AS n FROM inventarios i
         WHERE i.id_unidade = %s AND i.status = 'ABERTO'
           AND EXISTS (SELECT 1 FROM inventario_terminos t WHERE t.id_inventario = i.id)""",
            (id_unidade,))
    juntar("inventario.terminado", ATENCAO, "Contagem terminada, esperando fechar", r.get("n"),
           "Quem contou avisou que terminou. O saldo só é acertado quando a contagem fecha.",
           "conferir e fechar", "/inventario")

    r = _um(cur, """
        SELECT count(*) AS n FROM estoque_movimentos
         WHERE id_unidade = %s AND custo_provisorio
           AND data_movimento >= current_date - 30""", (id_unidade,))
    juntar("estoque.provisorio", AVISO, "Saída com custo provisório", r.get("n"),
           "Saiu sem saldo e usou o último custo conhecido — o CMV do período fica aproximado.",
           "ver os movimentos", "/estoque")

    # 235 (17/12/2026): produzido pela ficha em RASCUNHO (opção da loja). O consumo foi real; a receita, não
    # conferida — cobra a homologação enquanto o produto seguir sem ficha homologada.
    r = _um(cur, """
        SELECT count(DISTINCT pr.id_produto) AS n FROM producoes pr
         WHERE pr.id_unidade = %s AND pr.ficha_provisoria AND pr.data > now() - interval '60 days'
           AND NOT EXISTS (SELECT 1 FROM fichas_tecnicas f WHERE f.id_produto = pr.id_produto
                            AND f.status = 'HOMOLOGADA' AND f.vigente_ate IS NULL)""", (id_unidade,))
    juntar("producao.ficha_provisoria", ATENCAO, "Produzido com ficha provisória", r.get("n"),
           "A receita em rascunho já foi usada na produção: confira e homologue a ficha.",
           "homologar", "/fichas")

    # ---------------------------------------------------------------- compras
    r = _um(cur, """
        SELECT count(DISTINCT i.id_nota) AS n FROM nota_itens i
          JOIN notas_entrada n ON n.id = i.id_nota
         WHERE n.id_unidade = %s AND i.id_produto IS NULL AND NOT i.ignorado
           AND n.status NOT IN ('CANCELADA', 'NAO_ENCONTRADA')""", (id_unidade,))
    juntar("compras.pendencias", ATENCAO, "Nota parada esperando conciliação", r.get("n"),
           "Tem item sem produto vinculado. O resto da nota pode ser lançado já; o item entra ao ser vinculado.",
           "conciliar agora", "/compras")

    r = _um(cur, """
        SELECT count(*) AS n, coalesce(sum(valor_total), 0) AS valor FROM notas_entrada
         WHERE id_unidade = %s AND status IN ('CONCILIADA', 'RECEBIDA')""", (id_unidade,))
    juntar("compras.nao_lancadas", ATENCAO, "Nota conciliada, ainda não lançada", r.get("n"),
           "Já está pronta: falta o clique que transforma em estoque.",
           "lançar", "/compras", r.get("valor"))

    # ------------------------------------------------------------- integrações
    # 🔑 **A busca que falhou aparece aqui, e não só em Integrações** (14/10/2026).
    # De 09 a 11/10 a busca das vendas do PDV falhou todos os dias com o erro
    # gravado em `agenda_ultimo_erro` — e ninguém viu, porque a mensagem só
    # existia na tela de Integrações, que ninguém abre num dia normal. Foram três
    # dias de receita fora do CMV até alguém notar que a lista de vendas parou.
    cur.execute(
        """SELECT servico, coalesce(agenda_ultimo_erro,
                                    CASE WHEN ultimo_status = 'ERRO' THEN ultima_mensagem END
                                   ) AS erro
             FROM integracoes
            WHERE id_unidade = %s AND ativa AND servico IN ('PDV_LEGAL', 'OMIE')
              AND (agenda_ultimo_erro IS NOT NULL OR ultimo_status = 'ERRO')""",
        (id_unidade,))
    for linha in cur.fetchall():
        pdv = linha["servico"] == "PDV_LEGAL"
        erro = (linha["erro"] or "").strip()
        juntar("integracao.pdv" if pdv else "integracao.omie", CRITICO,
               "A busca das vendas no PDV falhou" if pdv
               else "A busca das notas no Omie falhou", 1,
               (f"Última mensagem: {erro[:160]}. " if erro else "")
               + ("Enquanto não passar, nenhuma venda nova entra no CMV." if pdv
                  else "Enquanto não passar, nenhuma nota nova entra no estoque."),
               "ver a integração", "/integracoes?aba=" + ("pdv" if pdv else "omie"))

    # ⚠️ **E a venda que não chega, com ou sem erro gravado.** O botão "Buscar no
    # PDV" que estoura no meio da gravação não deixa mensagem em lugar nenhum — só
    # o efeito: a última venda importada fica parada no tempo. Três dias cobrem a
    # folga de uma casa que fecha domingo e segunda sem gritar toda terça.
    hoje = relogio.hoje_da_casa()
    r = _um(cur, """
        SELECT max(v.data) AS ultima FROM vendas v
         WHERE v.id_unidade = %s AND v.origem = 'PDV_LEGAL'
           AND EXISTS (SELECT 1 FROM integracoes i
                        WHERE i.id_unidade = v.id_unidade
                          AND i.servico = 'PDV_LEGAL' AND i.ativa)""", (id_unidade,))
    ultima = r.get("ultima")
    if ultima and (hoje - ultima).days >= 3:
        juntar("vendas.paradas", ATENCAO,
               f"Sem venda do PDV desde {ultima.strftime('%d/%m')}", (hoje - ultima).days,
               "A integração está ligada, mas nenhuma venda entrou nesses dias — a receita "
               "deles falta no CMV.", "buscar no PDV", "/vendas")

    # ---------------------------------------------------------------- cadastro
    # 🔑 **Só o rascunho EM USO** (05/10/2026): o que já aparece em nota aberta,
    # em venda recente ou em prateleira. O total — 1.356 no ar — era um alerta que
    # ninguém lia; quase tudo é resíduo da carga do catálogo. A frase diz quantos
    # ficaram de fora, para o número não parecer que o resto sumiu.
    r = _um(cur, f"""
        SELECT count(*) FILTER (WHERE {produtos_em_uso.EM_USO.format(u="%(u)s")}) AS n,
               count(*) AS todos
          FROM produtos p WHERE p.status = 'RASCUNHO' AND p.ativo""", {"u": id_unidade})
    parados = (r.get("todos") or 0) - (r.get("n") or 0)
    juntar("cadastro.rascunho", ATENCAO, "Produto em rascunho já em uso", r.get("n"),
           "Aparece em nota aberta, em venda recente ou no estoque, e ainda falta completar "
           "o cadastro (unidade de estoque e fator)."
           + (f" Outros {parados} rascunhos nunca foram usados e ficam fora deste aviso."
              if parados else ""),
           "completar cadastro", "/produtos?situacao=RASCUNHO_EM_USO")

    r = _um(cur, """
        SELECT count(*) AS n FROM produtos p
         WHERE p.ativo AND p.producao_propria
           AND NOT EXISTS (SELECT 1 FROM fichas_tecnicas f
                            WHERE f.id_produto = p.id AND f.status = 'HOMOLOGADA'
                              AND f.vigente_ate IS NULL)""")
    juntar("fichas.faltando", ATENCAO, "Produto de produção própria sem ficha homologada",
           r.get("n"),
           "Sem ficha ele não tem custo teórico e não pode ser produzido.",
           "criar a ficha", "/fichas")

    # ---------------------------------------------------------------- CMV
    r = _um(cur, """
        SELECT count(DISTINCT coalesce(vi.codigo_pdv, vi.descricao_pdv)) AS n,
               coalesce(sum(vi.valor_total), 0) AS valor
          FROM venda_itens vi JOIN vendas v ON v.id = vi.id_venda
         WHERE v.id_unidade = %s AND NOT v.cancelada AND vi.id_produto IS NULL""",
            (id_unidade,))
    juntar("cmv.sem_vinculo", ATENCAO, "Item vendido sem produto no cadastro", r.get("n"),
           "Essa receita não entra no CMV teórico, e a variância fica maior do que é.",
           "ver a fila", "/vendas", r.get("valor"))

    # 🔑 **O período ANTERIOR, no ritmo da casa** (05/10/2026). Isto dizia "Mês de
    # 09/2026 ainda não foi fechado" para uma casa que fecha toda SEMANA — e
    # procurava um fechamento mensal que ela nunca faria. Quem sabe qual é o
    # período é `periodos`, o mesmo lugar que o fechamento consulta.
    c = periodos.config(cur, id_unidade)
    inicio_atual, _fim = periodos.periodo_do_dia(
        relogio.hoje_da_casa(), c["ciclo"], dia_semana=c["dia_semana"], dia_mes=c["dia_mes"])
    anterior, fim_anterior = periodos.periodo_do_dia(
        inicio_atual - timedelta(days=1), c["ciclo"],
        dia_semana=c["dia_semana"], dia_mes=c["dia_mes"])
    # ⚠️ Fechado é qualquer fechamento que CUBRA o período — quem trocou de ritmo
    # tem o mês fechado cobrindo as semanas de dentro dele.
    r = _um(cur, """
        SELECT count(*) AS n FROM cmv_fechamentos
         WHERE id_unidade = %s AND status = 'FECHADO'
           AND inicio <= %s AND fim >= %s""",
            (id_unidade, anterior, fim_anterior))
    if not r.get("n"):
        cur.execute(
            "SELECT count(*) AS n FROM vendas WHERE id_unidade = %s AND data BETWEEN %s AND %s",
            (id_unidade, anterior, fim_anterior))
        # Só cobra o fechamento se houve venda no período — casa nova não é cobrada.
        if cur.fetchone()["n"]:
            nome = periodos.rotulo(anterior, fim_anterior, c["ciclo"])
            # 🔑 **Sobe para ATENÇÃO no segundo dia** (auditoria de 29/10/2026: no ar a
            # semana de 19 a 25/10 seguia aberta na quarta seguinte). O primeiro dia é de
            # lançar o que falta; depois disso, aberto é número apresentado que ainda muda.
            # E o link abre o PERÍODO que falta, não o corrente.
            atrasado = (relogio.hoje_da_casa() - fim_anterior).days >= 2
            juntar("cmv.mes_aberto", ATENCAO if atrasado else AVISO,
                   f"Período ainda não fechado: {nome}", 1,
                   "Fechar congela o período e evita que alguém lance para trás."
                   + (" Já passou o dia de lançar o que faltava." if atrasado else ""),
                   "fechar o período", f"/cmv?periodo={anterior.isoformat()}")

    ordem = {CRITICO: 0, ATENCAO: 1, AVISO: 2}
    alertas.sort(key=lambda a: (ordem[a["severidade"]], -a["quantidade"]))
    return alertas


def vencimentos(cur, id_unidade: int, dias: int | None = None) -> list[dict]:
    """Detalhe do que vence — a lista que o alerta resume."""
    if dias is None:
        dias = _um(cur, "SELECT alerta_validade_dias FROM parametros WHERE id_unidade = %s",
                   (id_unidade,)).get("alerta_validade_dias", 15)
    cur.execute(
        """SELECT el.id, el.id_produto, el.lote, el.validade, el.quantidade,
                  (el.validade - current_date) AS dias_restantes,
                  p.nome AS produto, p.codigo, p.um_estoque, l.nome AS local,
                  coalesce(s.custo_medio, 0) AS custo_medio,
                  round(el.quantidade * coalesce(s.custo_medio, 0), 2) AS valor
             FROM estoque_lotes el
             JOIN produtos p ON p.id = el.id_produto
             JOIN locais_estoque l ON l.id = el.id_local
             LEFT JOIN estoque_saldos s
                    ON s.id_produto = el.id_produto AND s.id_local = el.id_local
            WHERE el.id_unidade = %s AND el.quantidade > 0 AND el.validade IS NOT NULL
              AND el.validade <= current_date + %s
            ORDER BY el.validade""",
        (id_unidade, dias),
    )
    return [dict(r) for r in cur.fetchall()]


def abaixo_do_minimo(cur, id_unidade: int) -> list[dict]:
    cur.execute(
        """SELECT p.id, p.codigo, p.nome AS produto, p.um_estoque, p.estoque_minimo,
                  sum(s.quantidade) AS saldo,
                  (p.estoque_minimo - sum(s.quantidade)) AS faltam,
                  f.nome AS fornecedor
             FROM produtos p
             JOIN estoque_saldos s ON s.id_produto = p.id AND s.id_unidade = %s
             LEFT JOIN produto_fornecedor pf
                    ON pf.id_produto = p.id AND pf.preferencial
             LEFT JOIN fornecedores f ON f.id = pf.id_fornecedor
            WHERE p.ativo AND p.estoque_minimo IS NOT NULL
            GROUP BY p.id, p.codigo, p.nome, p.um_estoque, p.estoque_minimo, f.nome
           HAVING sum(s.quantidade) < p.estoque_minimo
            ORDER BY (sum(s.quantidade) / nullif(p.estoque_minimo, 0))""",
        (id_unidade,),
    )
    return [dict(r) for r in cur.fetchall()]
