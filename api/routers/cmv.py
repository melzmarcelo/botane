"""Painel de CMV, curva ABC, margem por prato e fechamento de período."""

import relogio
from datetime import date, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query

import auditoria
from database import get_cursor
from models.cmv import (
    ApuracaoResponse,
    FechamentoRequest,
    FechamentoResponse,
    GrupoCmvRequest,
    GrupoCmvResponse,
)
from models.produtos import TIPOS as TIPOS_PRODUTO
from seguranca import Contexto, lojas_da_consulta, requer_permissao, unidade_atual
from services import cmv as motor
from services import cmv_conferencia, cmv_grupos, memoria_calculo, periodos, preco_custo, relatorios

router = APIRouter(prefix="/cmv", tags=["CMV"])


def _periodo(cur, id_unidade: int, inicio: date | None,
             fim: date | None) -> tuple[date, date]:
    """Sem datas, o padrão é o período CORRENTE da loja — dia, semana ou mês.

    ⚠️ Antes era sempre "do dia 1 até hoje". Numa casa que fecha toda semana,
    abrir o painel no mês inteiro mostra um número que ela não usa para decidir
    nada — e, pior, um número que não bate com o fechamento que ela acabou de
    assinar.

    O fim é `min(fim do período, hoje)`: o período corrente ainda não terminou,
    e pedir estoque de uma data futura devolveria o saldo de agora com cara de
    projeção.
    """
    if not inicio or not fim:
        c = periodos.config(cur, id_unidade)
        p_inicio, p_fim = periodos.periodo_do_dia(
            relogio.hoje_da_casa(), c["ciclo"], dia_semana=c["dia_semana"], dia_mes=c["dia_mes"])
        inicio = inicio or p_inicio
        fim = fim or min(p_fim, relogio.hoje_da_casa())
    if fim < inicio:
        raise HTTPException(status_code=400, detail="A data final é anterior à inicial.")
    return inicio, fim


def _float(v):
    return None if v is None else float(v)


# O que se SOMA ao juntar as lojas. Tudo o mais — percentual, rótulo, lista —
# ou se recalcula do total ou vale igual para as duas.
# ⚠️ **Percentual não se soma nem se tira a média.** `food_cost_pct` de duas
# lojas é `CMV somado ÷ receita somada`, e a média das duas daria outro número
# sempre que elas tivessem tamanhos diferentes — que é sempre.
_SOMAVEIS = ("estoque_inicial", "compras", "estoque_final", "cmv_real", "cmv_teorico",
             "variancia", "perdas", "consumo_interno", "ajustes", "ajuste_custo",
             "receita", "receita_com_custo", "vendas", "itens_sem_custo",
             "itens_com_custo")


def _apurar_escopo(cur, lojas: list[int], inicio: date, fim: date) -> dict:
    """A apuração de uma loja, ou a soma das lojas do escopo.

    🔑 **Somar é legítimo porque cada loja tem o próprio estoque**: a conta
    `inicial + compras − final` de duas lojas é a conta da soma delas. O que não
    se soma são os percentuais, e por isso eles são refeitos no fim.
    """
    if len(lojas) == 1:
        return motor.apurar(cur, lojas[0], inicio, fim)

    total: dict = {}
    por_loja = []
    for loja in lojas:
        parte = motor.apurar(cur, loja, inicio, fim)
        # 🔑 (09/12/2026) Na rede, cada loja lado a lado — com o food cost DELA, refeito dos totais dela.
        rec = parte.get("receita") or 0
        por_loja.append({"id_unidade": loja, "receita": _float(rec), "cmv_real": _float(parte["cmv_real"]),
                         "cmv_teorico": _float(parte.get("cmv_teorico") or 0),
                         "food_cost_pct": float(parte["cmv_real"] / rec * 100) if rec else None})
        for k, v in parte.items():
            if k in _SOMAVEIS:
                total[k] = (total.get(k) or 0) + v
            elif k == "consumo_por_motivo":
                # ⚠️ Lista se soma PARTE A PARTE (134): ficar com a da primeira loja
                # faria as partes não fecharem com o consumo interno somado.
                por = {l["motivo"]: dict(l) for l in total.get(k, [])}
                for l in v:
                    if l["motivo"] in por:
                        por[l["motivo"]]["valor"] += l["valor"]
                    else:
                        por[l["motivo"]] = dict(l)
                total[k] = list(por.values())
            elif k not in total:
                total[k] = v
    receita = total.get("receita") or 0
    total["food_cost_pct"] = (
        float(total["cmv_real"] / receita * 100) if receita else None)
    # ⚠️ A cobertura é por RECEITA, não por contagem de itens: um prato de
    # R$ 80 sem ficha pesa mais do que dez cafezinhos com ela.
    # 🔑 **Sem receita a cobertura é ZERO, não nula** (06/10/2026, bateria de duas
    # lojas). É o que `motor.apurar` devolve para uma loja só; aqui saía `None`, o
    # modelo de resposta exige número, e o painel da EMPRESA morria em 500 em
    # todo período sem venda — o primeiro minuto de cada dia, de cada semana.
    total["cobertura_ficha_pct"] = (
        float((total.get("receita_com_custo") or 0) / receita * 100) if receita else 0.0)
    cur.execute("SELECT id, coalesce(apelido, nome) AS loja FROM unidades WHERE id = ANY(%s)", (lojas,))
    nomes = {r["id"]: r["loja"] for r in cur.fetchall()}
    total["por_loja"] = [x | {"loja": nomes.get(x["id_unidade"])} for x in por_loja]
    return total


def _uma_loja(cur, ctx, lojas: str | None) -> int:
    """🔑 (09/12/2026) As abas que são de UMA loja (curva ABC, margem, memória, movimentação, preços) mostram a
    OUTRA loja quando escolhida; a rede não se soma nelas (são listas por produto e documento) — 422 dizendo isso."""
    ids = lojas_da_consulta(cur, ctx, lojas)
    if len(ids) > 1:
        raise HTTPException(status_code=422, detail="Esta aba é de uma loja só: escolha uma loja para ver.")
    return ids[0]


@router.get("/apuracao", response_model=ApuracaoResponse)
def apuracao(
    inicio: date | None = None,
    fim: date | None = None,
    escopo: str = Query(default="loja", pattern="^(loja|empresa)$"),
    lojas: str | None = Query(None, max_length=200),
    ctx: Contexto = Depends(requer_permissao("cmv.painel")),
) -> dict:
    with get_cursor() as cur:
        lojas = _lojas_do_escopo(cur, ctx, escopo, lojas)
        id_unidade = lojas[0]
        inicio, fim = _periodo(cur, id_unidade, inicio, fim)
        c = periodos.config(cur, id_unidade)
        r = _apurar_escopo(cur, lojas, inicio, fim)
        # ⚠️ Vem junto da apuração, não numa segunda chamada: o painel do dono
        # que faz duas requisições pisca duas vezes, e a linha do grupo aparece
        # depois do total — dando a impressão de que foi somada por fora.
        # 🔑 (09/12/2026) Na rede, os grupos somam as lojas da conta e o período só está FECHADO quando está fechado
        # em TODAS — antes os dois olhavam só a primeira loja, ao lado de um CMV somado.
        grupos = cmv_grupos.valores(cur, lojas, inicio, fim)
        cur.execute(
            """SELECT DISTINCT id_unidade FROM cmv_fechamentos
                WHERE id_unidade = ANY(%s) AND status = 'FECHADO' AND fim >= %s AND inicio <= %s""",
            (lojas, inicio, fim),
        )
        lojas_fechadas = sorted(r["id_unidade"] for r in cur.fetchall())
        fechado = len(lojas_fechadas) == len(lojas)

    # ⚠️ A conversão para `float` vale para dinheiro. `tipos_fora_do_cmv` é uma
    # LISTA de siglas e passou por aqui como qualquer outro valor —
    # `float(list)` derruba a apuração inteira com 500. Campo novo na apuração
    # que não seja número precisa entrar nesta exceção.
    resposta = {
        k: (v if isinstance(v, (date, int, list)) else _float(v))
        for k, v in r.items()
    }
    resposta["variancia_pct"] = (
        float(r["variancia"] / r["cmv_teorico"] * 100) if r["cmv_teorico"] else None
    )
    resposta["fechado"] = fechado
    resposta["lojas_fechadas"] = lojas_fechadas
    resposta["ciclo"] = c["ciclo"]
    resposta["rotulo"] = periodos.rotulo(inicio, fim, c["ciclo"])
    resposta["termos"] = periodos.termos(c["ciclo"])
    resposta["grupos"] = grupos
    resposta["tipos_fora_do_cmv"] = list(r.get("tipos_fora_do_cmv") or [])
    resposta["lojas"] = lojas
    resposta["por_loja"] = [x | {"fechado": x["id_unidade"] in lojas_fechadas} for x in r.get("por_loja") or []]
    return resposta


@router.get("/abc")
def abc(
    inicio: date | None = None,
    fim: date | None = None,
    limite: int = Query(default=50, ge=5, le=200),
    # ⚠️ Com um produto escolhido, o corte por valor deixa de mandar. A classe
    # continua sendo a do período inteiro — é calculada antes do corte.
    id_produto: int | None = None,
    lojas: str | None = Query(None, max_length=200),
    ctx: Contexto = Depends(requer_permissao("cmv.relatorios", "cmv.painel")),
) -> list[dict]:
    with get_cursor() as cur:
        id_unidade = _uma_loja(cur, ctx, lojas)
        inicio, fim = _periodo(cur, id_unidade, inicio, fim)
        return motor.curva_abc(cur, id_unidade, inicio, fim, limite, id_produto)


@router.get("/margem")
def margem(
    inicio: date | None = None,
    fim: date | None = None,
    limite: int = Query(default=50, ge=5, le=200),
    # ⚠️ Com um prato escolhido, o corte por receita deixa de mandar: num
    # cardápio de centenas de itens o que se quer olhar raramente está no topo,
    # e não achá-lo na lista lê como "não vendeu", que é outra coisa.
    id_produto: int | None = None,
    lojas: str | None = Query(None, max_length=200),
    ctx: Contexto = Depends(requer_permissao("cmv.relatorios", "cmv.painel")),
) -> list[dict]:
    with get_cursor() as cur:
        id_unidade = _uma_loja(cur, ctx, lojas)
        inicio, fim = _periodo(cur, id_unidade, inicio, fim)
        return motor.margem_por_prato(cur, id_unidade, inicio, fim, limite, id_produto)


def _lojas_do_escopo(cur, ctx, escopo: str, lojas: str | None = None) -> list[int]:
    """As lojas que a varredura vai correr. `empresa` = todas as do usuário.

    🔑 **Pedido do dono (16/09/2026, protótipo aprovado):** *"podendo ter a opção
    de ser pela empresa, por loja, por local de estoque..."*. A apuração sempre
    foi por LOJA, e está certo — quem opera opera numa de cada vez. Mas quem
    responde pelas duas precisava trocar de loja no seletor e somar de cabeça.

    ⚠️ **Empresa é o que o USUÁRIO enxerga, não o que existe.** Um gerente de
    filial com uma loja só continua vendo uma loja quando pede "empresa" — o
    escopo amplia até o limite da permissão, nunca além dele.
    """
    # 🔑 (09/12/2026) `?lojas=` (outra loja ou a rede, como nas outras telas) manda sobre o `escopo` antigo,
    # que segue aceito para o conector e para quem tem o endereço salvo.
    if lojas:
        return lojas_da_consulta(cur, ctx, lojas)
    if escopo != "empresa":
        return [unidade_atual(cur, ctx)]
    if ctx.unidades:
        return sorted(ctx.unidades)
    cur.execute("SELECT id FROM unidades WHERE ativo ORDER BY matriz DESC, id")
    return [r["id"] for r in cur.fetchall()]


@router.get("/por-grupo")
def por_grupo(
    agrupar: str = Query(default="setor",
                         pattern="^(setor|categoria|grupo|local|produto|loja)$"),
    escopo: str = Query(default="loja", pattern="^(loja|empresa)$"),
    inicio: date | None = None,
    fim: date | None = None,
    lojas: str | None = Query(None, max_length=200),
    ctx: Contexto = Depends(requer_permissao("cmv.relatorios", "cmv.painel")),
) -> list[dict]:
    """O CMV do período quebrado pelo recorte pedido.

    ⚠️ **Não é rateio**: é a mesma conta (`inicial + compras − final`) restrita a
    cada linha, e a soma das linhas FECHA com o CMV do período — é isso que dá
    sentido ao corte, e é o que a bateria cobra em todos os eixos.
    """
    with get_cursor() as cur:
        lojas = _lojas_do_escopo(cur, ctx, escopo, lojas)
        inicio, fim = _periodo(cur, lojas[0], inicio, fim)
        return relatorios.cmv_por_grupo(cur, lojas, inicio, fim, agrupar)


@router.get("/memoria")
def memoria(
    inicio: date | None = None,
    fim: date | None = None,
    limite: int = Query(default=200, ge=10, le=2000),
    lojas: str | None = Query(None, max_length=200),
    ctx: Contexto = Depends(requer_permissao("cmv.relatorios", "cmv.painel")),
) -> dict:
    """A apuração ABERTA nos documentos que a compõem — a memória de cálculo.

    🔑 **Pedido da contabilidade (02/09/2026), agora como TELA** (16/09/2026,
    protótipo aprovado pelo dono). A apuração dizia o resultado em dez linhas e
    não dizia de ONDE cada linha veio; perguntado *"estes R$ 237 mil de compras,
    de quais notas são?"*, o sistema não tinha resposta. O documento existe em
    PDF desde então — e a pergunta nasce **olhando o painel**, não baixando um
    arquivo.

    Quatro quadros, e cada um fecha com a linha que explica: o estoque inicial
    item a item, as compras por documento, o estoque final item a item, e a
    conciliação que leva da soma das notas até a linha "Compras".

    ⚠️ **O quadro 2 NÃO fecha com a linha "Compras", e é de propósito**: falta a
    remessa entre lojas, que é compra do destino sem nota. Quem fecha essa
    diferença é o quadro 4 — deixá-la solta seria pior que não mostrar.

    ⚠️ **`limite` corta as LISTAS, nunca os totais.** O estoque final desta base
    tem 1.331 produtos e mandar todos de uma vez trava a tela; os rodapés de cada
    quadro somam a tabela INTEIRA, e o corte vem dito na resposta (`de`/`ate`)
    para a tela não deixar acreditar que a lista é tudo.
    """
    with get_cursor() as cur:
        id_unidade = _uma_loja(cur, ctx, lojas)
        inicio, fim = _periodo(cur, id_unidade, inicio, fim)
        vespera = inicio - timedelta(days=1)
        a = motor.apurar(cur, id_unidade, inicio, fim)
        fora = motor.tipos_fora_do_cmv(cur)

        inicial = memoria_calculo.estoque_em(cur, id_unidade, vespera, fora)
        final = memoria_calculo.estoque_em(cur, id_unidade, fim, fora)
        notas = memoria_calculo.compras_por_nota(cur, id_unidade, inicio, fim, fora)
        concilia = memoria_calculo.conciliacao_compras(cur, id_unidade, inicio, fim, fora)

        cur.execute(
            """SELECT 1 FROM cmv_fechamentos
                WHERE id_unidade = %s AND status = 'FECHADO' AND fim >= %s AND inicio <= %s""",
            (id_unidade, inicio, fim),
        )
        fechado = cur.fetchone() is not None

    def quadro(linhas, campo_soma):
        """Uma lista cortada, com o total da lista INTEIRA ao pé.

        ⚠️ Só `Decimal` vira `float`. Converter todo número transformava
        `id_produto` em 5499.0 — e id com vírgula é o tipo de coisa que passa
        despercebida até alguém montá-lo numa URL.
        """
        return {
            "linhas": [{k: (float(v) if isinstance(v, Decimal) else v)
                        for k, v in dict(x).items()} for x in linhas[:limite]],
            "total": len(linhas),
            "mostrando": min(limite, len(linhas)),
            "soma": float(sum((x[campo_soma] or 0) for x in linhas)) if linhas else 0.0,
        }

    return {
        "inicio": inicio, "fim": fim, "vespera": vespera,
        "fechado": fechado,
        "metodo": "custo médio ponderado móvel",
        # A composição, com o quadro que abre cada linha — é o índice do documento.
        "composicao": [
            {"linha": "Estoque inicial", "valor": _float(a["estoque_inicial"]),
             "quadro": "quadro 1", "posicao": vespera},
            {"linha": "(+) Compras do período", "valor": _float(a["compras"]),
             "quadro": "quadros 2 e 4", "posicao": None},
            {"linha": "(−) Estoque final", "valor": _float(-a["estoque_final"]),
             "quadro": "quadro 3", "posicao": fim},
            {"linha": "(=) CMV real do período", "valor": _float(a["cmv_real"]),
             "quadro": None, "posicao": None},
        ],
        "estoque_inicial": quadro(inicial, "valor"),
        "compras_por_nota": quadro(notas, "valor_no_razao"),
        "estoque_final": quadro(final, "valor"),
        "conciliacao": [{"linha": c["linha"], "valor": _float(c["valor"])}
                        for c in concilia],
    }


@router.get("/precos")
def precos(
    inicio: date | None = None,
    fim: date | None = None,
    limite: int = Query(default=40, ge=5, le=200),
    lojas: str | None = Query(None, max_length=200),
    ctx: Contexto = Depends(requer_permissao("cmv.relatorios", "cmv.painel")),
) -> list[dict]:
    """O que subiu e o que caiu entre as notas — ordenado pelo impacto em reais."""
    with get_cursor() as cur:
        id_unidade = _uma_loja(cur, ctx, lojas)
        inicio, fim = _periodo(cur, id_unidade, inicio, fim)
        return relatorios.evolucao_de_preco(cur, id_unidade, inicio, fim, limite)


@router.get("/precos/{id_produto}")
def preco_do_produto(
    id_produto: int,
    lojas: str | None = Query(None, max_length=200),
    ctx: Contexto = Depends(requer_permissao("cmv.relatorios", "cmv.painel")),
) -> list[dict]:
    """Cada compra do insumo, da mais recente para a mais antiga."""
    with get_cursor() as cur:
        return relatorios.historico_de_preco(cur, _uma_loja(cur, ctx, lojas), id_produto)


@router.get("/preco-custo/{id_produto}")
def preco_e_custo(
    id_produto: int,
    meses: int = Query(default=12, ge=1, le=36),
    # ⚠️ `precificacao.analisar` é a chave da tela desde a migração 105; as do CMV
    # ficam porque a tela nasceu com elas, e quem a usava não pode perdê-la.
    ctx: Contexto = Depends(requer_permissao("precificacao.analisar", "cmv.relatorios",
                                             "cmv.painel")),
) -> dict:
    """A evolução do preço de venda e do custo de UM produto, em degraus.

    🔑 A primeira tela da Precificação (`docs/precificacao-estudo.md`): só lê, com
    o que o sistema já guarda. ⚠️ A mesma chave da "Margem por prato" — é a mesma
    informação (preço, custo e a distância entre os dois), vista no tempo.
    """
    with get_cursor() as cur:
        return preco_custo.evolucao(cur, unidade_atual(cur, ctx), id_produto, meses)


@router.get("/movimentacao")
def movimentacao(inicio: date | None = None, fim: date | None = None,
                 lojas: str | None = Query(None, max_length=200),
    ctx: Contexto = Depends(requer_permissao("cmv.painel"))) -> dict:
    """O que cada produto tinha, o que entrou, o que saiu e o que sobrou.

    Período FECHADO devolve o que foi congelado no fechamento; período aberto
    calcula do razão na hora. A resposta diz qual dos dois é (`congelado`), porque a
    diferença importa: um número que ainda pode mudar não se manda ao contador.
    """
    with get_cursor() as cur:
        id_unidade = _uma_loja(cur, ctx, lojas)
        inicio, fim = _periodo(cur, id_unidade, inicio, fim)
        # Só vale o fechamento que cobre EXATAMENTE o período pedido: um recorte
        # de dez dias dentro de um mês fechado não é o mês fechado.
        cur.execute(
            """SELECT id, competencia, status FROM cmv_fechamentos
                WHERE id_unidade = %s AND inicio = %s AND fim = %s AND status = 'FECHADO'""",
            (id_unidade, inicio, fim),
        )
        fechamento = cur.fetchone()
        if fechamento:
            linhas = motor.movimentacao_congelada(cur, fechamento["id"])
            congelado = True
        else:
            linhas = motor.movimentacao_por_produto(cur, id_unidade, inicio, fim)
            congelado = False

        # Um recorte DENTRO de um período fechado não é o período fechado — mas
        # quem pediu precisa saber que existe uma versão definitiva do período
        # inteiro, senão manda adiante o recorte achando que é ela.
        cur.execute(
            """SELECT competencia, inicio, fim, ciclo FROM cmv_fechamentos
                WHERE id_unidade = %s AND status = 'FECHADO'
                  AND inicio <= %s AND fim >= %s
                ORDER BY inicio DESC LIMIT 1""",
            (id_unidade, inicio, fim),
        )
        mes = cur.fetchone()
        mes_fechado = (
            {"competencia": str(mes["competencia"]), "inicio": str(mes["inicio"]),
             "fim": str(mes["fim"]),
             "rotulo": periodos.rotulo(mes["inicio"], mes["fim"], mes["ciclo"] or "MENSAL")}
            if mes and not congelado
            else None
        )

        # ⚠️ **A relação inversa também engana, e só apareceu com os ciclos.**
        # Numa casa que fecha toda semana, pedir "o mês" devolve um número que
        # mistura semanas congeladas com dias que ainda vão mudar — e nada na
        # tela dizia isso, porque a conferência de cima só olhava o recorte
        # CONTIDO num fechamento. Aqui a pergunta é a outra: quantos períodos
        # fechados este recorte atravessa?
        cur.execute(
            """SELECT count(*) AS n FROM cmv_fechamentos
                WHERE id_unidade = %s AND status = 'FECHADO'
                  AND inicio >= %s AND fim <= %s
                  AND NOT (inicio = %s AND fim = %s)""",
            (id_unidade, inicio, fim, inicio, fim),
        )
        atravessa = cur.fetchone()["n"] if not congelado else 0

    # A soma das linhas COMO ELAS APARECEM: o rodapé tem de fechar com a coluna
    # que a pessoa consegue conferir a mão. Isso quer dizer que a identidade
    # "inicial + entradas − saídas = final" pode diferir por centavos num
    # relatório de centenas de produtos — é o arredondamento de cada linha, não
    # erro de conta. Arredondar o rodapé também evita o 26865.370000000003 que
    # a soma de floats devolve.
    total = {
        campo: round(sum(float(l[campo]) for l in linhas), 2)
        for campo in ("valor_inicial", "valor_entradas", "valor_saidas", "valor_final")
    }
    return {
        "inicio": str(inicio), "fim": str(fim), "congelado": congelado,
        # Preenchido só quando o recorte cai dentro de um período fechado sem
        # ser ele: a tela oferece o período inteiro, que é o definitivo.
        "mes_fechado": mes_fechado,
        # E o contrário: quantos períodos já fechados este recorte engloba.
        "periodos_fechados_dentro": atravessa,
        "competencia": str(fechamento["competencia"]) if fechamento else None,
        "produtos": len(linhas), "total": total, "linhas": linhas,
    }


# --------------------------------------------------------- grupos do CMV


@router.get("/grupos", response_model=list[GrupoCmvResponse])
def listar_grupos(ctx: Contexto = Depends(requer_permissao("cmv.grupos", "cmv.painel"))
                  ) -> list[dict]:
    """Os grupos configurados. Quem vê o painel também lê — a tela os nomeia."""
    with get_cursor() as cur:
        return cmv_grupos.listar(cur)


@router.get("/grupos/tipos-livres")
def tipos_livres(
    id_grupo: int | None = None,
    ctx: Contexto = Depends(requer_permissao("cmv.grupos")),
) -> dict:
    """Os tipos de produto que ainda não pertencem a grupo nenhum.

    ⚠️ Ao editar, os tipos do próprio grupo contam como livres: sem isso a tela
    abriria sem as escolhas dele, e quem entrasse só para renomear sairia tendo
    esvaziado o grupo sem perceber.
    """
    with get_cursor() as cur:
        return {"tipos": cmv_grupos.tipos_livres(cur, id_grupo),
                "todos": list(TIPOS_PRODUTO)}


@router.post("/grupos", status_code=201)
def criar_grupo(body: GrupoCmvRequest,
                ctx: Contexto = Depends(requer_permissao("cmv.grupos"))) -> dict:
    with get_cursor() as cur:
        novo = cmv_grupos.criar(cur, body.nome, body.tipos, body.ordem,
                                body.considerar_no_cmv)
        auditoria.registrar(cur, ctx.id_usuario, "cmv_grupo", novo, "criar",
                            depois={"nome": body.nome, "tipos": body.tipos})
    return {"id": novo, "message": f"Grupo {body.nome} criado"}


@router.put("/grupos/{id_grupo}")
def atualizar_grupo(id_grupo: int, body: GrupoCmvRequest,
                    ctx: Contexto = Depends(requer_permissao("cmv.grupos"))) -> dict:
    with get_cursor() as cur:
        antes = next((g for g in cmv_grupos.listar(cur) if g["id"] == id_grupo), None)
        cmv_grupos.atualizar(cur, id_grupo, body.nome, body.tipos, body.ordem,
                             body.ativo, body.considerar_no_cmv)
        auditoria.registrar(cur, ctx.id_usuario, "cmv_grupo", id_grupo, "atualizar",
                            antes=antes and {"nome": antes["nome"],
                                             "tipos": list(antes["tipos"])},
                            depois={"nome": body.nome, "tipos": body.tipos})
    return {"message": "Grupo atualizado"}


@router.delete("/grupos/{id_grupo}")
def excluir_grupo(id_grupo: int,
                  ctx: Contexto = Depends(requer_permissao("cmv.grupos"))) -> dict:
    with get_cursor() as cur:
        antes = next((g for g in cmv_grupos.listar(cur) if g["id"] == id_grupo), None)
        cmv_grupos.excluir(cur, id_grupo)
        auditoria.registrar(cur, ctx.id_usuario, "cmv_grupo", id_grupo, "excluir",
                            antes=antes and {"nome": antes["nome"],
                                             "tipos": list(antes["tipos"])})
    return {"message": "Grupo excluído — os tipos dele voltaram a ficar livres"}


@router.get("/periodos")
def listar_periodos(
    quantos: int = Query(default=12, ge=1, le=60),
    ctx: Contexto = Depends(requer_permissao("cmv.painel")),
) -> dict:
    """Os últimos períodos da loja, no ritmo dela, e quais já estão fechados.

    É o que a tela oferece para escolher. Existe porque **o front não pode
    calcular isso**: a semana que fecha na quarta, o mês que começa no dia 26 e
    o dia corrido são três aritméticas diferentes, e uma segunda implementação
    em TypeScript divergiria da do servidor no primeiro caso de borda — com o
    agravante de que o desacordo apareceria como um fechamento no período
    errado, que é irreversível sem reabrir.

    ⚠️ O período corrente vem na lista com `fechavel: false`: ele é o que a
    pessoa está olhando, mas ainda não terminou.
    """
    hoje = relogio.hoje_da_casa()
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        c = periodos.config(cur, id_unidade)
        lista = periodos.periodos_ate_hoje(
            c["ciclo"], quantos, dia_semana=c["dia_semana"], dia_mes=c["dia_mes"], hoje=hoje)
        cur.execute(
            """SELECT competencia, status FROM cmv_fechamentos
                WHERE id_unidade = %s AND ciclo = %s AND competencia = ANY(%s)""",
            (id_unidade, c["ciclo"], [i for i, _ in lista]),
        )
        estado = {r["competencia"]: r["status"] for r in cur.fetchall()}

    return {
        "ciclo": c["ciclo"],
        "dia_semana": c["dia_semana"],
        "dia_mes": c["dia_mes"],
        "descricao": periodos.descricao_do_ciclo(
            c["ciclo"], dia_semana=c["dia_semana"], dia_mes=c["dia_mes"]),
        "periodos": [
            {
                "inicio": str(i), "fim": str(f),
                "rotulo": periodos.rotulo(i, f, c["ciclo"]),
                "corrente": i <= hoje <= f,
                "status": estado.get(i),
                "fechavel": f < hoje and estado.get(i) != "FECHADO",
            }
            for i, f in lista
        ],
    }


@router.get("/fechamentos", response_model=list[FechamentoResponse])
def listar_fechamentos(ctx: Contexto = Depends(requer_permissao("cmv.painel"))) -> list[dict]:
    """O histórico de fechamentos **da loja atual**.

    ⚠️ **O filtro por loja faltava, e a lista misturava a rede inteira.** Medido
    com um usuário preso à loja 1: pedir a apuração da filial devolvia 403, mas
    esta lista trazia o fechamento dela — e a resposta não carrega de que loja é
    cada linha, então não havia como notar. Quem confere o histórico via o CMV
    de outra casa como se fosse o seu.
    """
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        cur.execute(
            """SELECT f.*, u.nome AS fechado_por_nome FROM cmv_fechamentos f
                 LEFT JOIN usuarios u ON u.id = f.fechado_por
                WHERE f.id_unidade = %s
                ORDER BY f.fim DESC, f.competencia DESC LIMIT 60""",
            (id_unidade,),
        )
        linhas = []
        for r in cur.fetchall():
            d = dict(r)
            d["fechado_por"] = d.pop("fechado_por_nome", None)
            d["fechado_em"] = d["fechado_em"].isoformat() if d["fechado_em"] else None
            # ⚠️ O rótulo vem do SERVIDOR, não da tela: quem sabe se "01/08" é o
            # mês de agosto ou a semana que começou nele é a coluna `ciclo`, e
            # remontar essa frase no front daria duas versões da mesma verdade.
            d["rotulo"] = periodos.rotulo(d["inicio"], d["fim"], d.get("ciclo") or "MENSAL")
            linhas.append(d)
    return linhas


@router.get("/conferencia")
def conferir_periodo(inicio: date | None = None, fim: date | None = None,
                     ctx: Contexto = Depends(requer_permissao("cmv.painel"))) -> dict:
    """O que ainda distorce o CMV REAL do recorte que o painel está mostrando.

    🔑 **O lado real também precisa dizer quando não tem base** (05/10/2026). O
    painel já avisava que o TEÓRICO é fraco com pouca ficha; do real ele calava
    — e no ar um mês de R$ 235 mil de receita mostrava food cost de 1,38%,
    porque 94 notas do período não tinham sido lançadas. É a MESMA lista da
    janela de fechar (`cmv_conferencia`), no recorte da tela.
    ⚠️ Permissão do PAINEL, não a de fechar: quem lê o número precisa saber o
    que falta nele, mesmo sem poder congelá-lo.
    """
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        inicio, fim = _periodo(cur, id_unidade, inicio, fim)
        return cmv_conferencia.conferir(cur, id_unidade, inicio, fim)


@router.get("/fechamentos/conferencia")
def conferir_antes_de_fechar(competencia: date,
                             ctx: Contexto = Depends(requer_permissao("cmv.fechamento"))
                             ) -> dict:
    """O que ainda distorce o período que se está prestes a fechar.

    🔑 A lista que a janela de "Fechar" mostra ANTES do botão: nota do período
    não lançada, saída com custo provisório, saldo negativo, venda sem vínculo,
    movimentação que não fecha. Avisa, não impede — ver
    `services/cmv_conferencia.py`.
    ⚠️ O período sai da MESMA pergunta do fechamento (`periodos.periodo_do_dia`):
    conferir um recorte e fechar outro seria pior que não conferir.
    """
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        c = periodos.config(cur, id_unidade)
        inicio, fim = periodos.periodo_do_dia(
            competencia, c["ciclo"], dia_semana=c["dia_semana"], dia_mes=c["dia_mes"])
        r = cmv_conferencia.conferir(cur, id_unidade, inicio, fim)
    return r | {"rotulo": periodos.rotulo(inicio, fim, c["ciclo"])}


@router.post("/fechamentos", status_code=201)
def fechar(body: FechamentoRequest,
           ctx: Contexto = Depends(requer_permissao("cmv.fechamento"))) -> dict:
    """Congela o período. Depois disso, movimento com data dentro dele é recusado.

    ⚠️ **O tamanho do período vem da loja, não do pedido.** `body.competencia` é
    qualquer dia dentro dele; quem diz se isso é um dia, uma semana ou um mês é
    `parametros.ciclo_fechamento`. Deixar o pedido escolher permitiria fechar a
    semana numa tela e o mês noutra, e aí "o período está fechado" passaria a
    depender de quem perguntou.
    """
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        c = periodos.config(cur, id_unidade)
        ciclo = c["ciclo"]
        competencia, fim = periodos.periodo_do_dia(
            body.competencia, ciclo, dia_semana=c["dia_semana"], dia_mes=c["dia_mes"])
        nome = periodos.rotulo(competencia, fim, ciclo)

        cur.execute(
            """SELECT status FROM cmv_fechamentos
                WHERE id_unidade = %s AND ciclo = %s AND competencia = %s""",
            (id_unidade, ciclo, competencia),
        )
        atual = cur.fetchone()
        if atual and atual["status"] == "FECHADO":
            raise HTTPException(status_code=409, detail=f"O período de {nome} já está fechado.")

        # ⚠️ **Período que ainda não chegou ao fim não fecha.** A conferência
        # antiga era "não dá para fechar mês futuro", e deixava fechar o mês
        # CORRENTE: no dia 25, congelar agosto travava os seis dias que ainda
        # iam acontecer, e a casa parava de conseguir lançar. Passava
        # despercebido porque ninguém fecha o mês no meio; com ciclo diário o
        # mesmo erro fica a um clique de distância.
        #
        # ⚠️ O corte é `fim > hoje`, não `fim >= hoje`: o dia de fechamento
        # pertence ao período que ele encerra, e é justamente à noite do
        # domingo — ou do próprio dia, no ciclo diário — que se fecha. Recusar
        # o último dia deixaria a casa sempre um período atrasada.
        if fim > relogio.hoje_da_casa():
            raise HTTPException(
                status_code=400,
                detail=(f"O período de {nome} só termina em "
                        f"{fim.strftime('%d/%m/%Y')} e ainda está em curso. "
                        "Fechar agora travaria os dias que faltam."),
            )

        # ⚠️ **Períodos fechados não se sobrepõem.** Uma casa que fechava por mês
        # e passa a fechar por semana teria a semana de 24 a 30/08 caindo dentro
        # de agosto já fechado: dois congelados diriam coisas diferentes sobre os
        # mesmos dias, e a movimentação congelada — que é o que vai ao contador —
        # passaria a depender de qual dos dois se abrisse.
        cur.execute(
            """SELECT inicio, fim, ciclo FROM cmv_fechamentos
                WHERE id_unidade = %s AND status = 'FECHADO'
                  AND inicio <= %s AND fim >= %s
                  AND NOT (ciclo = %s AND competencia = %s)
                ORDER BY inicio LIMIT 1""",
            (id_unidade, fim, competencia, ciclo, competencia),
        )
        choque = cur.fetchone()
        if choque:
            outro = periodos.rotulo(choque["inicio"], choque["fim"], choque["ciclo"])
            raise HTTPException(
                status_code=409,
                detail=(f"O período de {nome} se sobrepõe a {outro}, que já está "
                        "fechado. Reabra o outro antes, ou escolha um período que "
                        "não o atravesse."),
            )

        # 🔑 **O fechamento registra com que pendências foi feito.** A conferência
        # avisa e não impede; o que ela não pode é sumir — "quem fechou setembro
        # com 94 notas de fora?" é a pergunta de depois, e a resposta mora na
        # auditoria.
        pendencias = cmv_conferencia.conferir(cur, id_unidade, competencia, fim)

        r = motor.apurar(cur, id_unidade, competencia, fim)
        cur.execute(
            """INSERT INTO cmv_fechamentos
                   (id_unidade, ciclo, competencia, inicio, fim, estoque_inicial, compras,
                    estoque_final, cmv_real, cmv_teorico, variancia, perdas, consumo_interno,
                    ajustes, receita, food_cost_pct, status, fechado_por, fechado_em)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                       'FECHADO', %s, now())
               ON CONFLICT (id_unidade, ciclo, competencia) DO UPDATE SET
                   estoque_inicial = EXCLUDED.estoque_inicial, compras = EXCLUDED.compras,
                   estoque_final = EXCLUDED.estoque_final, cmv_real = EXCLUDED.cmv_real,
                   cmv_teorico = EXCLUDED.cmv_teorico, variancia = EXCLUDED.variancia,
                   perdas = EXCLUDED.perdas, consumo_interno = EXCLUDED.consumo_interno,
                   ajustes = EXCLUDED.ajustes, receita = EXCLUDED.receita,
                   food_cost_pct = EXCLUDED.food_cost_pct, status = 'FECHADO',
                   fechado_por = EXCLUDED.fechado_por, fechado_em = now()
               RETURNING id""",
            (id_unidade, ciclo, competencia, competencia, fim, r["estoque_inicial"], r["compras"],
             r["estoque_final"], r["cmv_real"], r["cmv_teorico"], r["variancia"], r["perdas"],
             r["consumo_interno"], r["ajustes"], r["receita"], r["food_cost_pct"],
             ctx.id_usuario),
        )
        novo = cur.fetchone()["id"]
        # A movimentação por produto é congelada junto: fechar o mês tem de
        # travar também o relatório que EXPLICA o número, não só o número.
        produtos_congelados = motor.congelar_movimentacao(cur, novo, id_unidade,
                                                          competencia, fim)
        auditoria.registrar(cur, ctx.id_usuario, "cmv", novo, "fechar",
                            depois={"ciclo": ciclo, "competencia": str(competencia),
                                    "inicio": str(competencia), "fim": str(fim),
                                    "cmv_real": float(r["cmv_real"]),
                                    "variancia": float(r["variancia"]),
                                    "pendencias": {i["chave"]: i["quantidade"]
                                                   for i in pendencias["itens"]}},
                            id_unidade=id_unidade)
    return {"id": novo, "ciclo": ciclo, "competencia": str(competencia),
            "inicio": str(competencia), "fim": str(fim), "rotulo": nome,
            "cmv_real": float(r["cmv_real"]), "variancia": float(r["variancia"]),
            "produtos": produtos_congelados,
            "pendencias": len(pendencias["itens"]),
            # ⚠️ "Período fechado: <nome>" e não "<Nome> fechado": o rótulo tanto
            # é feminino ("semana de 17 a 23") quanto masculino ("agosto de
            # 2026"), e concordar com os dois exigiria o sistema saber o gênero
            # de cada frase que ele mesmo monta.
            "message": f"Período fechado: {nome} — "
                       f"{produtos_congelados} produto(s) na movimentação"}


@router.post("/fechamentos/{id_fechamento}/reabrir")
def reabrir(id_fechamento: int,
            ctx: Contexto = Depends(requer_permissao("cmv.reabrir"))) -> dict:
    """Reabrir é exceção e fica registrado — é o que dá sentido ao fechamento.

    ⚠️ **Só o fechamento da loja atual, e é uma trava de segurança.** A consulta
    era por `id` puro: um usuário de uma loja reabria o período de outra
    passando o número, e **isso destrava lançamento retroativo numa casa que ele
    nem enxerga** — o contrário exato do que o fechamento existe para fazer.
    Medido: a apuração da filial devolvia 403 para esse mesmo usuário, enquanto
    esta rota devolvia 200 e deixava o período REABERTO.

    ⚠️ **404 e não 403**: responder "sem acesso" confirmaria que aquele número
    existe. Quem pode reabrir de outra loja troca de loja no seletor — é o mesmo
    caminho de todo o resto do módulo.
    """
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        cur.execute(
            """SELECT competencia, inicio, fim, ciclo, status FROM cmv_fechamentos
                WHERE id = %s AND id_unidade = %s""",
            (id_fechamento, id_unidade),
        )
        f = cur.fetchone()
        if not f:
            raise HTTPException(status_code=404, detail="Fechamento não encontrado")
        if f["status"] != "FECHADO":
            raise HTTPException(status_code=400, detail="Este período já está reaberto.")
        cur.execute(
            """UPDATE cmv_fechamentos SET status = 'REABERTO', reaberto_por = %s,
                                          reaberto_em = now()
                WHERE id = %s""",
            (ctx.id_usuario, id_fechamento),
        )
        auditoria.registrar(cur, ctx.id_usuario, "cmv", id_fechamento, "reabrir",
                            antes={"ciclo": f.get("ciclo"), "inicio": str(f["inicio"]),
                                   "fim": str(f["fim"])},
                            id_unidade=id_unidade)
    return {"message": "Período reaberto — lançamentos retroativos voltam a ser aceitos"}
