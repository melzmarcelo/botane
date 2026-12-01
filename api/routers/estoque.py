"""Estoque: saldos, razão e lançamentos.

Nenhum endpoint aqui escreve em `estoque_movimentos` na mão — todos passam por
`services.estoque.lancar`, que é onde ficam a trava e o cálculo do médio.
"""

from datetime import date, timedelta
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response

import auditoria
from database import get_cursor
from models.estoque import (
    EntradaRequest,
    EstornoRequest,
    MovimentoResponse,
    ProducaoRequest,
    ReprocessarRequest,
    SaidaRequest,
    SaldoAgrupadoResponse,
    SaldoRedeForaResponse,
    SaldoRedeResponse,
    SaldoResponse,
    TransferenciaRequest,
)
from paginacao import com_total, pagina
from seguranca import (
    Contexto, contexto_atual, frase_sem_permissao, requer_permissao, sem_custo, unidade_atual,
)
import relogio
from services import estoque as motor
from services import painel_estoque
from services import painel_entradas
from services import transferencias as transito_servico

router = APIRouter(prefix="/estoque", tags=["estoque"])


# ------------------------------------------------------------------ o painel
# 🔑 O painel de estoque (22/10/2026, pedido do dono) — ver `services/painel_estoque.py`.
# ⚠️ A chave é a de CONSULTAR o estoque, a mesma de Saldos: o painel não mostra nada que a
# lista de saldos e o razão já não mostrem a quem tem `estoque.saldos`.

def _periodo(inicio: date | None, fim: date | None, padrao_dias: int = 30) -> tuple[date, date]:
    """O recorte, com o padrão de até hoje e o teto de dois anos (a regra do painel de vendas)."""
    hoje = relogio.hoje_da_casa()
    fim = fim or (inicio + timedelta(days=padrao_dias - 1) if inicio else hoje)
    inicio = inicio or fim - timedelta(days=padrao_dias - 1)
    if fim < inicio:
        raise HTTPException(status_code=400, detail="O fim do período vem antes do início.")
    if (fim - inicio).days > 731:
        raise HTTPException(status_code=400,
                            detail="O recorte passa de dois anos — estreite o período.")
    return inicio, fim


@router.get("/painel")
def painel(limite: int = Query(15, ge=1, le=100),
           ctx: Contexto = Depends(requer_permissao("estoque.saldos"))) -> dict:
    """A visão geral: negativos, abaixo do mínimo, parados, validade e perdas do mês."""
    with get_cursor() as cur:
        return painel_estoque.visao_geral(cur, unidade_atual(cur, ctx), limite)


@router.get("/painel/produto/{id_produto}")
def painel_produto(id_produto: int, inicio: date | None = None, fim: date | None = None,
                   agrupar: str = "dia",
                   ctx: Contexto = Depends(requer_permissao("estoque.saldos"))) -> dict:
    """Como anda o estoque de um produto — sem datas, os últimos 30 dias."""
    inicio, fim = _periodo(inicio, fim)
    with get_cursor() as cur:
        r = painel_estoque.produto(cur, unidade_atual(cur, ctx), id_produto, inicio, fim,
                                   agrupar)
    if r is None:
        raise HTTPException(status_code=404, detail="Produto não encontrado.")
    return r


@router.get("/painel/perdas")
def painel_perdas(inicio: date | None = None, fim: date | None = None,
                  agrupar: str = "dia",
                  id_motivo: int | None = Query(None, ge=0),
                  id_categoria: int | None = None, id_setor: int | None = None,
                  id_local: int | None = None, id_produto: int | None = None,
                  limite: int = Query(20, ge=1, le=500),
                  ctx: Contexto = Depends(requer_permissao("estoque.saldos"))) -> dict:
    """Onde a casa perde mercadoria, e por quê. `id_motivo=0` é "sem motivo"."""
    inicio, fim = _periodo(inicio, fim)
    with get_cursor() as cur:
        return painel_estoque.perdas(
            cur, unidade_atual(cur, ctx), inicio, fim, agrupar,
            {"motivo": id_motivo, "categoria": id_categoria, "setor": id_setor,
             "local": id_local, "produto": id_produto}, limite)


@router.get("/painel/entradas")
def painel_entradas_por_nota(inicio: date | None = None, fim: date | None = None,
                             situacao: list[str] | None = Query(default=None),
                             busca: str | None = Query(default=None, max_length=80),
                             ctx: Contexto = Depends(requer_permissao("estoque.saldos"))) -> dict:
    """Os itens das notas de entrada do período, por situação e com a nota de cada um.

    🔑 Pedido do dono (26/11/2026) — ver `services/painel_entradas.py`. Sem datas, os
    últimos 30 dias. `situacao` é lista (IMPORTADA, CONCILIADA, RECEBIDA, LANCADA).
    """
    inicio, fim = _periodo(inicio, fim)
    with get_cursor() as cur:
        return painel_entradas.entradas(cur, unidade_atual(cur, ctx), inicio, fim,
                                        [s.upper() for s in situacao or [] if s], busca)


@router.get("/saldos", response_model=list[SaldoResponse])
def saldos(
    busca: str | None = Query(default=None, max_length=80),
    # Fixar UM produto é diferente de buscar por texto: "café" traz cinco
    # cafés, e quem quer o saldo de um deles não quer conferir os outros.
    id_produto: int | None = None,
    id_local: int | None = None,
    apenas_com_saldo: bool = False,
    abaixo_do_minimo: bool = False,
    # 🔑 Só as prateleiras NEGATIVAS (22/10/2026): é para onde o cartão do painel e o
    # alerta levam — a contagem deles é `painel_estoque.SQL_NEGATIVOS`, a mesma condição.
    negativos: bool = False,
    # Produto desativado com saldo continua existindo — mas só aparece quando
    # pedido, senão o inventário do dia a dia fica cheio de coisa fora de linha.
    incluir_inativos: bool = False,
    limite: int = Query(default=200, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    resposta: Response = None,
    ctx: Contexto = Depends(requer_permissao("estoque.saldos")),
) -> list[dict]:
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        linhas = pagina(
            cur,
            """
            SELECT s.id_produto, p.codigo, p.nome AS produto, p.um_estoque, p.estoque_minimo,
                   s.id_local, l.nome AS local, s.quantidade, s.custo_medio,
                   round(s.quantidade * s.custo_medio, 2) AS valor, s.atualizado_em,
                   (p.estoque_minimo IS NOT NULL AND s.quantidade < p.estoque_minimo)
                       AS abaixo_do_minimo
              FROM estoque_saldos s
              JOIN produtos p ON p.id = s.id_produto
              JOIN locais_estoque l ON l.id = s.id_local
             WHERE s.id_unidade = %s
               AND (%s OR p.ativo)
               AND (%s::int IS NULL OR s.id_produto = %s)
               AND (%s::int IS NULL OR s.id_local = %s)
               AND (NOT %s OR s.quantidade <> 0)
               AND (NOT %s OR (p.estoque_minimo IS NOT NULL AND s.quantidade < p.estoque_minimo))
               AND (NOT %s OR s.quantidade < 0)
               AND (%s::varchar IS NULL
                    OR busca_norm(concat_ws(' ', p.nome, p.codigo)) LIKE ALL (busca_padroes(%s)))
             ORDER BY lower(p.nome), l.nome
            """,
            (id_unidade, incluir_inativos, id_produto, id_produto, id_local, id_local,
             apenas_com_saldo, abaixo_do_minimo, negativos, busca, busca),
            limite=limite, offset=offset, resposta=resposta,
        )
        # ⚠️ **Uma consulta só, casada em memória** — e não uma subconsulta por
        # linha. São 200 linhas por página contra um punhado de remessas
        # abertas; correlacionar cobraria o preço em toda listagem de saldo por
        # causa de um caso que quase sempre vem vazio.
        transito = transito_servico.em_transito_por_local(cur, id_unidade)
        if transito:
            for linha in linhas:
                linha["em_transito"] = transito.get(
                    (linha["id_produto"], linha["id_local"]), 0)
    return linhas


@router.get("/saldos-agrupados", response_model=list[SaldoAgrupadoResponse])
def saldos_agrupados(
    busca: str | None = Query(default=None, max_length=80),
    id_produto: int | None = None,
    id_setor: int | None = None,
    apenas_com_saldo: bool = False,
    abaixo_do_minimo: bool = False,
    # O produto com ALGUMA prateleira negativa (a soma pode até ser positiva).
    negativos: bool = False,
    incluir_inativos: bool = False,
    limite: int = Query(default=200, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    resposta: Response = None,
    ctx: Contexto = Depends(requer_permissao("estoque.saldos")),
) -> list[dict]:
    """Uma linha por PRODUTO, somando os locais desta loja.

    🔑 **O processo da casa põe o mesmo produto em vários locais.** O açúcar
    entra no Estoque Central e de manhã cada setor leva um pacote para o seu
    canto — Bar, Confeitaria, Cozinha. A lista por prateleira responde "onde
    está"; esta responde "quanto a loja tem", que é a pergunta de quem vai
    comprar. As duas são necessárias, e é por isso que a tela escolhe.

    ⚠️ **`id_setor` corta pelo setor do LOCAL**, não pelo do produto: a pergunta
    aqui é "o que a Confeitaria tem na mão", e quem responde isso é onde a
    mercadoria está — não como o produto foi classificado no cadastro.
    """
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        sql = """
            SELECT s.id_produto, p.codigo, p.nome AS produto, p.um_estoque,
                   p.estoque_minimo,
                   sum(s.quantidade) AS quantidade,
                   round(sum(s.quantidade * s.custo_medio), 2) AS valor,
                   -- Ponderado, nunca a media dos medios: o mesmo cafe pode
                   -- estar na camara e no bar com custos diferentes.
                   -- 🔑 **O MESMO recorte da cascata de `custos.custo_do_insumo`**,
                   -- e é isso que faz a tela e a ficha dizerem o mesmo número.
                   -- Sem o filtro, a prateleira NEGATIVA puxava o ponderado:
                   -- medido com 10 kg a 40 na câmara e −2 kg a 52 no bar, a
                   -- tela dizia R$ 37,00 enquanto a ficha, o CMV e o custo
                   -- congelado da venda usavam R$ 40,00 — o mesmo produto, no
                   -- mesmo instante, com dois valores e nada dizendo qual manda.
                   -- ⚠️ Saldo negativo é DÍVIDA, não mercadoria, e o custo dele
                   -- é provisório: pesá-lo no médio seria deixar uma estimativa
                   -- corrigir o que a casa realmente pagou.
                   -- ⚠️ **O `valor` continua somando TUDO**, de propósito: ele
                   -- responde "quanto vale o que está aqui", e o negativo faz
                   -- parte dessa conta. Por isso `valor` pode não ser
                   -- `quantidade × custo_medio` na mesma linha — são duas
                   -- perguntas diferentes, e a de dinheiro é a do custo.
                   CASE WHEN sum(s.quantidade) FILTER (
                             WHERE s.quantidade > 0 AND s.custo_medio > 0) > 0
                        THEN round(sum(s.quantidade * s.custo_medio) FILTER (
                                        WHERE s.quantidade > 0 AND s.custo_medio > 0)
                                   / sum(s.quantidade) FILTER (
                                        WHERE s.quantidade > 0 AND s.custo_medio > 0), 6)
                        -- 🔑 **Sem prateleira valorada, vale o custo CONHECIDO**
                        -- (pedido do dono, 11/09/2026: "quando unificado, lista
                        -- o custo na coluna Custo Médio, pois deve ser o mesmo").
                        -- Produto esgotado devolvia `—` embora o sistema soubesse
                        -- quanto ele custa, que é a mesma família de defeito do
                        -- custo zero. Com o custo único da loja as prateleiras
                        -- concordam, então o `max` É o custo; com custo por local
                        -- ele é o mais alto dos conhecidos, que é a estimativa
                        -- prudente.
                        -- ⚠️ **É o mesmo degrau de `_travar_custo_da_loja` e da
                        -- prévia da unificação** — três lugares, uma regra só. Foi
                        -- a falta dele na prévia que fez a água com gás não
                        -- aparecer para unificar.
                        -- ⚠️ O `valor` NÃO usa esta reserva: zero unidades valem
                        -- zero, e é ele que soma o patrimônio.
                        ELSE max(s.custo_medio) FILTER (WHERE s.custo_medio > 0)
                        END AS custo_medio,
                   (p.estoque_minimo IS NOT NULL
                    AND sum(s.quantidade) < p.estoque_minimo) AS abaixo_do_minimo
              FROM estoque_saldos s
              JOIN produtos p ON p.id = s.id_produto
              JOIN locais_estoque l ON l.id = s.id_local
             WHERE s.id_unidade = %s
               AND (%s OR p.ativo)
               AND (%s::int IS NULL OR s.id_produto = %s)
               AND (%s::int IS NULL OR l.id_setor = %s)
               AND (%s::varchar IS NULL
                    OR busca_norm(concat_ws(' ', p.nome, p.codigo)) LIKE ALL (busca_padroes(%s)))
             GROUP BY s.id_produto, p.codigo, p.nome, p.um_estoque, p.estoque_minimo
            HAVING (NOT %s OR sum(s.quantidade) <> 0)
               AND (NOT %s OR (p.estoque_minimo IS NOT NULL
                               AND sum(s.quantidade) < p.estoque_minimo))
               AND (NOT %s OR bool_or(s.quantidade < 0))
             ORDER BY lower(p.nome)
        """
        params = (id_unidade, incluir_inativos, id_produto, id_produto,
                  id_setor, id_setor, busca, busca,
                  apenas_com_saldo, abaixo_do_minimo, negativos)
        linhas = pagina(cur, sql, params, limite=limite, offset=offset, resposta=resposta)

        # Uma consulta a mais para a PAGINA, nao uma por linha — a mesma
        # escolha do `em_transito` e da visao de empresa.
        if linhas:
            cur.execute(
                """SELECT s.id_produto, s.id_local, l.nome AS local, se.nome AS setor,
                          sum(s.quantidade) AS quantidade,
                          round(sum(s.quantidade * s.custo_medio), 2) AS valor
                     FROM estoque_saldos s
                     JOIN locais_estoque l ON l.id = s.id_local
                     LEFT JOIN setores se ON se.id = l.id_setor
                    WHERE s.id_unidade = %s AND s.id_produto = ANY(%s)
                    GROUP BY 1, 2, 3, 4, l.principal, l.nome
                    ORDER BY l.principal DESC, lower(l.nome)""",
                (id_unidade, [l["id_produto"] for l in linhas]))
            por_produto: dict[int, list[dict]] = {}
            for r in cur.fetchall():
                por_produto.setdefault(r["id_produto"], []).append({
                    "id_local": r["id_local"], "local": r["local"], "setor": r["setor"],
                    "quantidade": float(r["quantidade"]), "valor": float(r["valor"] or 0),
                })
            # 🔑 **O trânsito vem para cá também** (11/09/2026). Ele só existia na
            # visão por prateleira; quando "por produto" virou o PADRÃO da tela
            # (pedido do dono), o aviso "3 KG em trânsito" desapareceu da
            # primeira coisa que a casa abre — e é ele que impede a segunda
            # remessa do dia despachar o que já saiu. A bateria do navegador
            # pegou.
            # ⚠️ Uma consulta para a PÁGINA, casada em memória — a mesma escolha
            # do `em_transito` por prateleira, e pela mesma razão: são poucas
            # remessas abertas contra 200 linhas.
            transito = transito_servico.em_transito_por_local(cur, id_unidade)
            for linha in linhas:
                locais = por_produto.get(linha["id_produto"], [])
                if transito:
                    for local in locais:
                        local["em_transito"] = transito.get(
                            (linha["id_produto"], local["id_local"]), 0)
                linha["por_local"] = locais
                # O total do produto, que é o que a coluna de quantidade mostra.
                linha["em_transito"] = sum(l.get("em_transito") or 0 for l in locais)
    return linhas


def _lojas_que_ve(cur, ctx: Contexto) -> list[dict]:
    """As lojas ATIVAS que esta pessoa enxerga, na ordem de sempre.

    ⚠️ Mesma regra da tela da rede: gerente de uma loja que abrir a visão
    consolidada vê a dele, e o total é o dela — nunca um consolidado que ele não
    pode ver. Somar o que a pessoa não pode consultar seria vazar pelo total.
    """
    cur.execute("SELECT id, nome, apelido FROM unidades WHERE ativo "
                "ORDER BY matriz DESC, id")
    return [dict(r) for r in cur.fetchall() if ctx.ve_unidade(r["id"])]


@router.get("/saldos-rede", response_model=list[SaldoRedeResponse])
def saldos_rede(
    busca: str | None = Query(default=None, max_length=80),
    id_produto: int | None = None,
    apenas_com_saldo: bool = False,
    abaixo_do_minimo: bool = False,
    incluir_inativos: bool = False,
    limite: int = Query(default=200, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    resposta: Response = None,
    ctx: Contexto = Depends(requer_permissao("estoque.saldos")),
) -> list[dict]:
    """O estoque da EMPRESA: uma linha por produto, somando as lojas.

    🔑 **A tela da rede dizia quanto VALE o estoque da empresa e não dizia de
    quê.** Para conferir um item era preciso trocar de loja no seletor e somar
    de cabeça — a mesma conta que a visão consolidada existe para evitar.

    ⚠️ **A prateleira sai da linha.** Aqui a pergunta é "quanto a rede tem de
    café", não "em que estante ele está": agrupar por local devolveria a mesma
    lista de sempre, só que mais longa. Onde ele está vem em `por_loja`.

    ⚠️ **Transferência em trânsito não aparece.** Entre lojas ela é movimento
    INTERNO da rede: a mercadoria continua contando na origem e o total não
    muda. Mostrá-la aqui sugeriria que parte do estoque da empresa está fora
    dela, o que não é verdade.
    """
    with get_cursor() as cur:
        lojas = _lojas_que_ve(cur, ctx)
        if not lojas:
            return []
        ids = [l["id"] for l in lojas]

        # ⚠️ **O corte é do SERVIDOR**, como em todo grid da casa — e aqui ele
        # é por PRODUTO, então o `LIMIT` só pode entrar depois do `GROUP BY`.
        sql = """
            SELECT s.id_produto, p.codigo, p.nome AS produto, p.um_estoque,
                   p.estoque_minimo,
                   sum(s.quantidade) AS quantidade,
                   round(sum(s.quantidade * s.custo_medio), 2) AS valor,
                   -- 🔑 **Ponderado, nunca a média dos médios**: a matriz com
                   -- 10 kg a 40 e a filial com 1 kg a 52 dão 41,09 na rede.
                   -- 🔑 **O MESMO recorte da cascata de `custos.custo_do_insumo`**,
                   -- e é isso que faz a tela e a ficha dizerem o mesmo número.
                   -- Sem o filtro, a prateleira NEGATIVA puxava o ponderado:
                   -- medido com 10 kg a 40 na câmara e −2 kg a 52 no bar, a
                   -- tela dizia R$ 37,00 enquanto a ficha, o CMV e o custo
                   -- congelado da venda usavam R$ 40,00 — o mesmo produto, no
                   -- mesmo instante, com dois valores e nada dizendo qual manda.
                   -- ⚠️ Saldo negativo é DÍVIDA, não mercadoria, e o custo dele
                   -- é provisório: pesá-lo no médio seria deixar uma estimativa
                   -- corrigir o que a casa realmente pagou.
                   -- ⚠️ **O `valor` continua somando TUDO**, de propósito: ele
                   -- responde "quanto vale o que está aqui", e o negativo faz
                   -- parte dessa conta. Por isso `valor` pode não ser
                   -- `quantidade × custo_medio` na mesma linha — são duas
                   -- perguntas diferentes, e a de dinheiro é a do custo.
                   CASE WHEN sum(s.quantidade) FILTER (
                             WHERE s.quantidade > 0 AND s.custo_medio > 0) > 0
                        THEN round(sum(s.quantidade * s.custo_medio) FILTER (
                                        WHERE s.quantidade > 0 AND s.custo_medio > 0)
                                   / sum(s.quantidade) FILTER (
                                        WHERE s.quantidade > 0 AND s.custo_medio > 0), 6)
                        -- 🔑 **Sem prateleira valorada, vale o custo CONHECIDO**
                        -- (pedido do dono, 11/09/2026: "quando unificado, lista
                        -- o custo na coluna Custo Médio, pois deve ser o mesmo").
                        -- Produto esgotado devolvia `—` embora o sistema soubesse
                        -- quanto ele custa, que é a mesma família de defeito do
                        -- custo zero. Com o custo único da loja as prateleiras
                        -- concordam, então o `max` É o custo; com custo por local
                        -- ele é o mais alto dos conhecidos, que é a estimativa
                        -- prudente.
                        -- ⚠️ **É o mesmo degrau de `_travar_custo_da_loja` e da
                        -- prévia da unificação** — três lugares, uma regra só. Foi
                        -- a falta dele na prévia que fez a água com gás não
                        -- aparecer para unificar.
                        -- ⚠️ O `valor` NÃO usa esta reserva: zero unidades valem
                        -- zero, e é ele que soma o patrimônio.
                        ELSE max(s.custo_medio) FILTER (WHERE s.custo_medio > 0)
                        END AS custo_medio,
                   (p.estoque_minimo IS NOT NULL
                    AND sum(s.quantidade) < p.estoque_minimo) AS abaixo_do_minimo
              FROM estoque_saldos s
              JOIN produtos p ON p.id = s.id_produto
             WHERE s.id_unidade = ANY(%s)
               AND (%s OR p.ativo)
               AND (%s::int IS NULL OR s.id_produto = %s)
               AND (%s::varchar IS NULL
                    OR busca_norm(concat_ws(' ', p.nome, p.codigo)) LIKE ALL (busca_padroes(%s)))
             GROUP BY s.id_produto, p.codigo, p.nome, p.um_estoque, p.estoque_minimo
            HAVING (NOT %s OR sum(s.quantidade) <> 0)
               AND (NOT %s OR (p.estoque_minimo IS NOT NULL
                               AND sum(s.quantidade) < p.estoque_minimo))
             ORDER BY lower(p.nome)
        """
        params = (ids, incluir_inativos, id_produto, id_produto,
                  busca, busca, apenas_com_saldo, abaixo_do_minimo)
        linhas = pagina(cur, sql, params, limite=limite, offset=offset, resposta=resposta)

        # ⚠️ **Uma consulta a mais para a PÁGINA, não uma por linha.** Só os
        # produtos que a página traz, e o de-para é feito em memória — mesma
        # escolha do `em_transito` dos saldos.
        if linhas:
            cur.execute(
                """SELECT s.id_produto, s.id_unidade, sum(s.quantidade) AS quantidade,
                          round(sum(s.quantidade * s.custo_medio), 2) AS valor
                     FROM estoque_saldos s
                    WHERE s.id_unidade = ANY(%s) AND s.id_produto = ANY(%s)
                    GROUP BY 1, 2""",
                (ids, [l["id_produto"] for l in linhas]))
            nomes = {l["id"]: (l["apelido"] or l["nome"]) for l in lojas}
            por_produto: dict[int, list[dict]] = {}
            for r in cur.fetchall():
                por_produto.setdefault(r["id_produto"], []).append({
                    "id_unidade": r["id_unidade"], "loja": nomes.get(r["id_unidade"], "—"),
                    "quantidade": float(r["quantidade"]), "valor": float(r["valor"] or 0),
                })
            for linha in linhas:
                # Na ordem das lojas, não na que o banco devolveu: coluna que
                # troca de lugar entre uma página e outra é coluna que ninguém lê.
                dele = {x["id_unidade"]: x for x in por_produto.get(linha["id_produto"], [])}
                linha["por_loja"] = [dele[i] for i in ids if i in dele]
    return linhas


@router.get("/saldos-rede/inativos", response_model=SaldoRedeForaResponse)
def saldos_rede_inativos(
    busca: str | None = Query(default=None, max_length=80),
    id_produto: int | None = None,
    apenas_com_saldo: bool = False,
    ctx: Contexto = Depends(requer_permissao("estoque.saldos")),
) -> dict:
    """O que a lista consolidada deixou de fora por o produto estar inativo.

    🔑 **É a linha que faz os dois números da empresa fecharem.** O painel da
    rede soma `estoque_saldos` inteiro — e está certo: tirar o inativo do
    estoque final inflaria o CMV. A lista filtra por ativo — e está certa
    também: ela mostra o que se opera. Sem dizer quanto ficou de fora, quem
    confere um contra o outro conclui que um dos dois mente.

    ⚠️ **Os MESMOS filtros da lista, sempre.** Um aviso que responde por outro
    recorte é pior que aviso nenhum: diria "e mais R$ 24 mil" com um produto só
    na tela. Por isso ele mora aqui e não numa consulta escrita na tela.

    ⚠️ **Só as lojas que a pessoa enxerga**, como a lista: o aviso é um TOTAL, e
    total é o pior lugar para vazar — nada nele denuncia um número maior do que
    devia.
    """
    with get_cursor() as cur:
        lojas = _lojas_que_ve(cur, ctx)
        if not lojas:
            return {"produtos": 0, "valor": 0.0}
        cur.execute(
            """SELECT count(*) AS produtos, coalesce(sum(valor), 0) AS valor
                 FROM (SELECT round(sum(s.quantidade * s.custo_medio), 2) AS valor
                         FROM estoque_saldos s
                         JOIN produtos p ON p.id = s.id_produto
                        WHERE s.id_unidade = ANY(%s)
                          AND NOT p.ativo
                          AND (%s::int IS NULL OR s.id_produto = %s)
                          AND (%s::varchar IS NULL
                               OR busca_norm(concat_ws(' ', p.nome, p.codigo)) LIKE ALL (busca_padroes(%s)))
                        GROUP BY s.id_produto
                       HAVING (NOT %s OR sum(s.quantidade) <> 0)) AS _fora""",
            ([l["id"] for l in lojas], id_produto, id_produto,
             busca, busca, apenas_com_saldo))
        r = cur.fetchone()
    return {"produtos": int(r["produtos"]), "valor": float(r["valor"] or 0)}


@router.get("/movimentos", response_model=list[MovimentoResponse])
def movimentos(
    id_produto: int | None = None,
    id_local: int | None = None,
    tipo: str | None = None,
    # `inicio`/`fim` com os mesmos nomes do CSV do razão: o período é a
    # pergunta mais comum aqui ("o que entrou de café em agosto?") e ter dois
    # nomes para a mesma coisa em duas portas só confunde.
    inicio: date | None = None,
    fim: date | None = None,
    busca: str | None = None,
    # 🔑 **A saída que não achou saldo sai por um custo PROVISÓRIO** — o último
    # que o sistema conhece, ou zero. A linha nasce marcada no razão, mas com
    # centenas de movimentos a etiqueta só ajuda quem já está olhando para ela:
    # não havia como perguntar "quais são?". A resposta é uma entrada que
    # ninguém lançou, e cada uma delas está deixando o CMV torto até ser
    # lançada.
    apenas_provisorios: bool = False,
    limite: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    resposta: Response = None,
    ctx: Contexto = Depends(requer_permissao("estoque.saldos")),
) -> list[dict]:
    with get_cursor() as cur:
        # 🔑 **O razão não filtrava por LOJA** — e o CSV do razão sempre filtrou.
        # Com duas lojas a tela mostrava os movimentos das duas misturados
        # enquanto o arquivo baixado trazia só os desta, que é a divergência
        # exata que este endpoint documenta querer evitar. Mesma dívida que
        # vendas, inventários e locais já pagaram: toda lista de coisa que tem
        # `id_unidade` nasce com ela.
        id_unidade = unidade_atual(cur, ctx)
        linhas = pagina(
            cur,
            """
            SELECT m.id, m.data_movimento, m.tipo, m.id_produto, p.nome AS produto, p.codigo,
                   l.nome AS local, m.quantidade, m.custo_unitario, m.custo_total,
                   m.saldo_apos, m.custo_medio_apos, m.custo_provisorio, m.documento,
                   -- 🔑 **A unidade DAQUELA linha** (migração 076). Sem ela, uma
                   -- quantidade gravada em CX seria lida na unidade de hoje, e o
                   -- razão passaria a mentir justamente sobre o que a troca de
                   -- unidade veio permitir. `coalesce` porque linha antiga de
                   -- produto sem unidade não ganhou sigla no backfill.
                   coalesce(m.um, p.um_estoque) AS um,
                   pm.nome AS motivo, m.observacao, u.nome AS usuario, m.id_estorno_de,
                   -- De onde o movimento veio. Sem isto, um ajuste feito em lote é
                   -- indistinguível de um avulso, e a pergunta "de onde veio?" só
                   -- se responde no banco.
                   m.origem_tipo, m.origem_id,
                   EXISTS (SELECT 1 FROM estoque_movimentos e
                            WHERE e.id_estorno_de = m.id) AS estornado
              FROM estoque_movimentos m
              JOIN produtos p ON p.id = m.id_produto
              JOIN locais_estoque l ON l.id = m.id_local
              LEFT JOIN perda_motivos pm ON pm.id = m.id_motivo_perda
              LEFT JOIN usuarios u ON u.id = m.id_usuario
             WHERE m.id_unidade = %s
               AND (%s::int IS NULL OR m.id_produto = %s)
               AND (%s::int IS NULL OR m.id_local = %s)
               AND (%s::varchar IS NULL OR m.tipo = %s)
               AND (%s::date IS NULL OR m.data_movimento >= %s)
               -- `fim` é dia CHEIO: `<= fim` cortaria o que foi lançado às 14h
               -- do próprio dia, porque a coluna guarda data e hora.
               AND (%s::date IS NULL OR m.data_movimento < %s::date + 1)
               AND (%s::varchar IS NULL
                    OR busca_norm(concat_ws(' ', p.nome, p.codigo)) LIKE ALL (busca_padroes(%s)))
               AND (NOT %s OR m.custo_provisorio)
             ORDER BY m.id DESC
            """,
            (id_unidade, id_produto, id_produto, id_local, id_local, tipo, tipo,
             inicio, inicio, fim, fim, busca, busca, apenas_provisorios),
            limite=limite, offset=offset, resposta=resposta,
        )
    for l in linhas:
        l["rotulo"] = motor.ROTULOS.get(l["tipo"], l["tipo"])
    return linhas


# O que nasce À MÃO na tela de Ajustes. Nota, produção, venda e contagem têm tela própria.
TIPOS_DA_MAO = ["ENTRADA_MANUAL", "SAIDA_CONSUMO_INTERNO", "SAIDA_PERDA",
                "TRANSFERENCIA_SAIDA", "TRANSFERENCIA_ENTRADA", "AJUSTE_CUSTO"]


@router.get("/lancamentos-manuais")
def lancamentos_manuais(
    limite: int = Query(default=12, ge=1, le=50),
    ctx: Contexto = Depends(requer_permissao(
        "estoque.saldos", "estoque.entradas", "estoque.saidas", "estoque.perdas",
        "estoque.transferencias", "estoque.ajuste", "estoque.custo")),
) -> list[dict]:
    """Os últimos lançamentos à mão, para conferir e não lançar em dobro.

    🔑 (169) A tela de Ajustes pedia o RAZÃO seis vezes, e o razão exige `estoque.saldos`: quem
    só transfere via um erro vermelho e um "Carregando…" sem fim. Quem tem `estoque.saldos` vê
    os de todos, como antes; quem tem só a tarefa vê os PRÓPRIOS, e sem custo.
    """
    so_meus = None if ctx.pode("estoque.saldos") else ctx.id_usuario
    with get_cursor() as cur:
        cur.execute(
            """SELECT m.id, m.data_movimento, m.tipo, m.id_produto, p.nome AS produto,
                      l.nome AS local, m.quantidade, m.custo_unitario, m.custo_total,
                      pm.nome AS motivo, m.observacao, u.nome AS usuario,
                      EXISTS (SELECT 1 FROM estoque_movimentos e
                               WHERE e.id_estorno_de = m.id) AS estornado
                 FROM estoque_movimentos m
                 JOIN produtos p ON p.id = m.id_produto
                 JOIN locais_estoque l ON l.id = m.id_local
                 LEFT JOIN perda_motivos pm ON pm.id = m.id_motivo_perda
                 LEFT JOIN usuarios u ON u.id = m.id_usuario
                WHERE m.id_unidade = %s AND m.tipo = ANY(%s)
                  AND (%s::int IS NULL OR m.id_usuario = %s)
                ORDER BY m.id DESC LIMIT %s""",
            (unidade_atual(cur, ctx), TIPOS_DA_MAO, so_meus, so_meus, limite))
        linhas = [dict(r) for r in cur.fetchall()]
    for linha in linhas:
        linha["rotulo"] = motor.ROTULOS.get(linha["tipo"], linha["tipo"])
        for campo in ("quantidade", "custo_unitario", "custo_total"):
            linha[campo] = float(linha[campo])
    return sem_custo(ctx, linhas)


@router.get("/tipos-movimento")
def tipos_movimento(ctx: Contexto = Depends(contexto_atual)) -> list[dict]:
    """Os tipos de movimento e como se chamam na tela.

    Vem do servidor para o filtro do razão não repetir a lista à mão: um tipo
    novo apareceria nos lançamentos e não no filtro, e ninguém notaria.
    """
    return [{"tipo": t, "rotulo": r} for t, r in motor.ROTULOS.items()]


@router.get("/motivos-perda")
def motivos_perda(ctx: Contexto = Depends(contexto_atual)) -> list[dict]:
    with get_cursor() as cur:
        cur.execute("SELECT id, nome FROM perda_motivos WHERE ativo ORDER BY nome")
        return [dict(r) for r in cur.fetchall()]


@router.get("/lotes")
def lotes(id_produto: int | None = None,
          incluir_zerados: bool = False,
          incluir_inativos: bool = False,
          ctx: Contexto = Depends(requer_permissao("estoque.saldos"))) -> list[dict]:
    """Os lotes em estoque, na ordem em que o FEFO vai consumi-los.

    Diferente de `/vencimentos`, que só olha a janela de alerta: aqui entra
    também o lote sem validade — que existe, ocupa prateleira, e é o último da
    fila justamente por não ter data.
    """
    with get_cursor() as cur:
        cur.execute(
            """SELECT el.id, el.id_produto, el.lote, el.validade, el.quantidade,
                      p.nome AS produto, p.codigo, p.um_estoque, l.nome AS local,
                      (el.validade - current_date) AS dias_restantes
                 FROM estoque_lotes el
                 JOIN produtos p ON p.id = el.id_produto
                 JOIN locais_estoque l ON l.id = el.id_local
                WHERE (%s::int IS NULL OR el.id_produto = %s)
                  AND (%s OR el.quantidade > 0)
                  -- Produto desativado guarda saldo e razão, mas não tem o que
                  -- fazer na fila de separação: ninguém vai buscar aquele pote.
                  AND (%s OR p.ativo)
                ORDER BY p.nome, el.validade NULLS LAST, el.id""",
            (id_produto, id_produto, incluir_zerados, incluir_inativos),
        )
        return [dict(r) for r in cur.fetchall()]


@router.get("/vencimentos")
def vencimentos(dias: int = Query(default=None, ge=0, le=365),
                ctx: Contexto = Depends(requer_permissao("estoque.saldos"))) -> list[dict]:
    """Lotes vencendo dentro da janela dos parâmetros (ou da informada)."""
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        if dias is None:
            cur.execute(
                "SELECT alerta_validade_dias FROM parametros WHERE id_unidade = %s", (id_unidade,)
            )
            p = cur.fetchone()
            dias = p["alerta_validade_dias"] if p else 15
        cur.execute(
            """SELECT el.id, el.lote, el.validade, el.quantidade, p.nome AS produto,
                      p.codigo, l.nome AS local,
                      (el.validade - current_date) AS dias_restantes
                 FROM estoque_lotes el
                 JOIN produtos p ON p.id = el.id_produto
                 JOIN locais_estoque l ON l.id = el.id_local
                WHERE el.quantidade > 0 AND el.validade IS NOT NULL
                  AND el.validade <= current_date + %s
                ORDER BY el.validade""",
            (dias,),
        )
        return [dict(r) for r in cur.fetchall()]


def _frase_dos_lotes(r: dict) -> str | None:
    """Diz de qual lote a mercadoria saiu — a conferência que se faz na prateleira."""
    lotes = r.get("lotes") or []
    if not lotes:
        return None
    partes = []
    for l in lotes:
        nome = l.get("lote") or "sem identificação"
        venc = f" (vence {l['validade'].strftime('%d/%m')})" if l.get("validade") else ""
        partes.append(f"{_qtd(l['quantidade'])} do lote {nome}{venc}")
    return "Saída lançada: " + ", ".join(partes)


def _qtd(valor) -> str:
    """6.0000 vira "6"; 2.5 vira "2,5".

    `:g` não serve: em `Decimal` ele preserva as casas do coeficiente, e a tela
    mostrava "6.0000 do lote" — número de sistema no meio de uma frase que a
    cozinha lê.
    """
    d = Decimal(str(valor)).normalize()
    if d == d.to_integral_value():
        d = d.quantize(Decimal(1))
    return f"{d:f}".replace(".", ",")


@router.post("/entradas", status_code=201)
def entrada(body: EntradaRequest,
            ctx: Contexto = Depends(requer_permissao("estoque.entradas"))) -> dict:
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        r = motor.lancar(
            cur, id_unidade=id_unidade, id_produto=body.id_produto, tipo="ENTRADA_MANUAL",
            quantidade=body.quantidade, id_local=body.id_local,
            custo_unitario=body.custo_unitario, data_movimento=body.data_movimento,
            origem_tipo="MANUAL", documento=body.documento, observacao=body.observacao,
            id_usuario=ctx.id_usuario, lote=body.lote, validade=body.validade,
            pode_retroativo=ctx.pode("estoque.retroativo"),
        )
        auditoria.registrar(cur, ctx.id_usuario, "estoque", r["id"], "entrada",
                            depois={"produto": body.id_produto, "qtd": body.quantidade,
                                    "custo": body.custo_unitario}, id_unidade=id_unidade)
    aviso = motor.aviso_fora_de_ordem(1 if r.get("fora_de_ordem") else 0)
    return {"id": r["id"], "saldo": float(r["saldo_apos"]),
            "custo_medio": float(r["custo_medio_apos"]),
            "lotes": r.get("lotes") or [], "fora_de_ordem": bool(r.get("fora_de_ordem")),
            "message": "Entrada lançada" + (f". {aviso}" if aviso else "")}


@router.post("/saidas", status_code=201)
def saida(body: SaidaRequest, ctx: Contexto = Depends(contexto_atual)) -> dict:
    # Perda e consumo têm chaves diferentes: quem aponta quebra não
    # necessariamente pode dar baixa de venda.
    chave = {"SAIDA_PERDA": "estoque.perdas"}.get(body.tipo, "estoque.saidas")
    if not ctx.pode(chave):
        raise HTTPException(status_code=403, detail=frase_sem_permissao(chave))
    if body.tipo not in motor.SAIDAS or body.tipo.startswith(("TRANSFERENCIA", "ESTORNO", "AJUSTE")):
        raise HTTPException(status_code=400, detail="Tipo de saída inválido para este endpoint.")
    # 🔑 **A perda diz o que aconteceu** (pedido do dono, 20/10/2026: "colocar o campo
    # observação como obrigatório"). O motivo é uma lista fechada; a observação é o
    # caso — "caiu da prateleira na entrega", "passou do ponto no forno" — e é ela que
    # explica a perda no CMV semanas depois.
    # ⚠️ No SERVIDOR, e só nesta rota: a tela e o conector passam por aqui. O descarte
    # de etiqueta e o inventário lançam perda pelo motor, com a frase deles.
    if body.tipo == "SAIDA_PERDA" and not (body.observacao or "").strip():
        raise HTTPException(status_code=400,
                            detail="Informe a observação da perda: o que aconteceu.")

    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        r = motor.lancar(
            cur, id_unidade=id_unidade, id_produto=body.id_produto, tipo=body.tipo,
            quantidade=body.quantidade, id_local=body.id_local,
            data_movimento=body.data_movimento, origem_tipo="MANUAL",
            id_motivo_perda=body.id_motivo_perda, observacao=body.observacao,
            id_usuario=ctx.id_usuario, lote=body.lote, validade=body.validade,
            pode_retroativo=ctx.pode("estoque.retroativo"),
        )
        auditoria.registrar(cur, ctx.id_usuario, "estoque", r["id"], body.tipo.lower(),
                            depois={"produto": body.id_produto, "qtd": body.quantidade},
                            id_unidade=id_unidade)
    return {"id": r["id"], "saldo": float(r["saldo_apos"]),
            # (169) Quem só aponta a perda não recebe quanto ela custa.
            "custo_unitario": float(r["custo_unitario"]) if ctx.ve_custo else None,
            "custo_provisorio": r["custo_provisorio"],
            # De quais lotes saiu: quem deu baixa precisa poder conferir na
            # prateleira que pegou o pote certo.
            "lotes": r.get("lotes") or [],
            "fora_de_ordem": bool(r.get("fora_de_ordem")),
            "message": (_frase_dos_lotes(r) or "Saída lançada")
            + (f". {motor.AVISO_FORA_DE_ORDEM}" if r.get("fora_de_ordem") else "")}


@router.post("/transferencias", status_code=201)
def transferencia(body: TransferenciaRequest,
                  ctx: Contexto = Depends(requer_permissao("estoque.transferencias"))) -> dict:
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        # ⚠️ **Quem não enxerga a loja não empurra mercadoria para dentro
        # dela.** A transferência entre lojas toca DUAS: mandar para uma loja
        # que a pessoa não vê seria mexer num estoque que ela não pode nem
        # consultar. A mesma validação do resto do sistema — `ve_unidade`.
        for id_local in (body.id_local_origem, body.id_local_destino):
            cur.execute("SELECT id_unidade FROM locais_estoque WHERE id = %s", (id_local,))
            linha = cur.fetchone()
            if linha and not ctx.ve_unidade(linha["id_unidade"]):
                raise HTTPException(
                    status_code=403,
                    detail="Sem acesso à loja de um dos locais desta transferência.")
        # 🔑 **Entre LOJAS a transferência vira remessa; dentro da mesma, não.**
        # Prateleira para prateleira da mesma casa alguém carrega a caixa — e
        # exigir recebimento ali seria burocracia inventada. Entre lojas a
        # mercadoria leva tempo no caminho, e dizer que ela já chegou é mentir
        # para as duas: a origem some com o que ainda é dela e o destino
        # aparece com o que ainda não tem.
        unidades = []
        for id_local in (body.id_local_origem, body.id_local_destino):
            cur.execute("SELECT id_unidade FROM locais_estoque WHERE id = %s", (id_local,))
            linha = cur.fetchone()
            unidades.append(linha and linha["id_unidade"])
        if unidades[0] != unidades[1]:
            remessa = transito_servico.enviar(
                cur, id_local_origem=body.id_local_origem,
                id_local_destino=body.id_local_destino,
                itens=[{"id_produto": body.id_produto, "quantidade": body.quantidade}],
                id_usuario=ctx.id_usuario, observacao=body.observacao)
            auditoria.registrar(
                cur, ctx.id_usuario, "transferencia", remessa["id"], "enviar",
                depois={"produto": body.id_produto, "qtd": body.quantidade,
                        "de": remessa["origem"], "para": remessa["destino"]},
                id_unidade=remessa["id_unidade_origem"])
            return {"remessa": remessa["id"], "entre_lojas": True, "em_transito": True,
                    "message": (f"Remessa {remessa['id']} em trânsito para "
                                f"{remessa['destino']}. A quantidade continua no estoque "
                                "daqui até alguém conferir e receber lá.")}

        r = motor.transferir(
            cur, id_unidade=id_unidade, id_produto=body.id_produto, quantidade=body.quantidade,
            id_local_origem=body.id_local_origem, id_local_destino=body.id_local_destino,
            id_usuario=ctx.id_usuario, observacao=body.observacao,
        )
        auditoria.registrar(cur, ctx.id_usuario, "estoque", r["saida"]["id"], "transferencia",
                            depois={"produto": body.id_produto, "qtd": body.quantidade,
                                    "de": body.id_local_origem, "para": body.id_local_destino,
                                    "entre_lojas": r["entre_lojas"]},
                            id_unidade=id_unidade)
    # ⚠️ Avisa, não bloqueia: lançar sem saldo é permitido de propósito (a entrada pode estar
    # atrasada). Mas a origem negativa quase sempre é local ou quantidade errada.
    ficou = float(r["saida"]["saldo_apos"])
    aviso = ("" if ficou >= 0 else
             " Atenção: o local de origem ficou com saldo negativo. Confira o local e a quantidade.")
    return {"saida": r["saida"]["id"], "entrada": r["entrada"]["id"],
            "entre_lojas": False, "em_transito": False, "origem_negativa": ficou < 0,
            "message": f"Transferência lançada.{aviso}"}


@router.post("/movimentos/{id_movimento}/estornar", status_code=201)
def estornar(id_movimento: int, body: EstornoRequest,
             ctx: Contexto = Depends(requer_permissao("estoque.ajuste"))) -> dict:
    with get_cursor() as cur:
        r = motor.estornar(cur, id_movimento, ctx.id_usuario, body.motivo)
        auditoria.registrar(cur, ctx.id_usuario, "estoque", id_movimento, "estornar",
                            depois={"movimento_estorno": r["id"], "motivo": body.motivo})
    return {"id": r["id"], "saldo": float(r["saldo_apos"]),
            "lotes": r.get("lotes") or [], "message": "Movimento estornado"}


@router.post("/reprocessar")
def reprocessar(body: ReprocessarRequest,
                ctx: Contexto = Depends(requer_permissao("estoque.custo"))) -> dict:
    """Relê o razão de um produto e refaz o que é derivado — ver o service.

    🔑 **A permissão é a do CUSTO** (`estoque.custo`), e não uma nova: o que esta
    rota reescreve é custo médio e custo de saída, que é exatamente o que a
    tela de Ajustes ▸ Custo já deixa corrigir à mão. Uma chave nova para a mesma
    autoridade só criaria um papel que alguém esqueceria de marcar.

    ⚠️ **Sem `aplicar`, é PRÉVIA e não grava nada.**
    """
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        r = motor.reprocessar(
            cur, id_unidade=id_unidade, id_produto=body.id_produto, aplicar=body.aplicar,
            pode_retroativo=ctx.pode("estoque.retroativo"), id_usuario=ctx.id_usuario,
        )
        if r["aplicado"]:
            auditoria.registrar(
                cur, ctx.id_usuario, "estoque", body.id_produto, "reprocessar",
                depois={"movimentos": r["movimentos"], "mudaram": r["mudam"],
                        "saldos": [{"id_local": s["id_local"],
                                    "de": float(s["quantidade_de"] or 0),
                                    "para": float(s["quantidade_para"])}
                                   for s in r["saldos"]]},
                id_unidade=id_unidade,
            )
    return r


@router.post("/producoes", status_code=201)
def produzir(body: ProducaoRequest,
             ctx: Contexto = Depends(requer_permissao("producao.registrar"))) -> dict:
    """Consome a ficha homologada e devolve o produzido ao estoque."""
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        r = motor.produzir(
            cur, id_unidade=id_unidade, id_produto=body.id_produto, quantidade=body.quantidade,
            id_local=body.id_local, id_usuario=ctx.id_usuario, observacao=body.observacao,
            medida=body.medida, id_modo=body.id_modo,
            consumos=[c.model_dump() for c in body.consumos],
        )
        # ⚠️ O que vai para a auditoria é o que ENTROU (`r["quantidade"]`, sempre
        # na unidade de estoque) junto com o que foi pedido: "2" sozinho não
        # distingue duas receitas de dois cookies, e foi essa ambiguidade que
        # fez a produção #29 render dois onde se esperavam cento e trinta.
        auditoria.registrar(cur, ctx.id_usuario, "producao", r["id"], "produzir",
                            depois={"produto": body.id_produto, "qtd": r["quantidade"],
                                    "pedido": body.quantidade, "medida": body.medida,
                                    "modo": r["modo"], "custo": r["custo_total"],
                                    "consumo_ajustado": r["consumo_ajustado"]},
                            id_unidade=id_unidade)
    return sem_custo(ctx, r)


@router.post("/producoes/{id_producao}/estornar", status_code=201)
def estornar_producao(id_producao: int, body: EstornoRequest,
                      ctx: Contexto = Depends(requer_permissao("estoque.ajuste"))) -> dict:
    """Desfaz a produção inteira — ver `services.estoque.estornar_producao`.

    ⚠️ `estoque.ajuste`, a mesma chave do estorno de um movimento: é a mesma
    operação, feita de uma vez. Quem produz (`producao.registrar`) não desfaz.
    """
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        r = motor.estornar_producao(cur, id_producao, id_unidade, ctx.id_usuario,
                                    body.motivo)
        auditoria.registrar(cur, ctx.id_usuario, "producao", id_producao, "estornar",
                            depois={"movimentos_estornados": r["estornados"],
                                    "motivo": body.motivo},
                            id_unidade=id_unidade)
    return r | {"message": f"Produção de {r['produto']} estornada — "
                           f"{r['estornados']} movimento(s) devolvido(s)"}


@router.get("/producoes")
def listar_producoes(limite: int = Query(default=50, ge=1, le=200),
                     offset: int = Query(default=0, ge=0),
                     # (169) EQUIPE = lançadas por gente; VENDAS = as automáticas do produto
                     # feito na hora, que no ar enchiam a primeira página inteira.
                     origem: Literal["EQUIPE", "VENDAS"] | None = None,
                     resposta: Response = None,
                     ctx: Contexto = Depends(requer_permissao(
                         "estoque.saldos", "producao.registrar"))) -> list[dict]:
    # ⚠️ Sem `estoque.saldos`, só as PRÓPRIAS produções (nunca as das vendas), e sem custo.
    so_meus = None if ctx.pode("estoque.saldos") else ctx.id_usuario
    if so_meus is not None:
        origem = "EQUIPE"
    with get_cursor() as cur:
        # ⚠️ A loja entra na busca: sem ela a lista somava as produções de todas
        # as lojas — o mesmo buraco que a listagem de vendas já teve.
        id_unidade = unidade_atual(cur, ctx)
        linhas = pagina(
            cur,
            # 🔑 **O local é o de onde o produzido ENTROU, não o de onde a produção
            # foi lançada** (achado do dono em produção, 08/10/2026). `producoes.
            # id_local` é o local de quem produz — e, sem um informado, o padrão da
            # loja —, mas o produzido vai para o local DELE (`produzir`: "o molho
            # vai para a câmara, não para onde por acaso se lançou a produção"). A
            # ganache entrou na CÂMARA FRIA e a lista dizia "GERAL SEM CATEGORIA",
            # um lugar por onde ela nunca passou.
            # ⚠️ O `coalesce` cobre a produção sem movimento de entrada, que não
            # deveria existir — mas a linha não pode sumir da lista por isso.
            # 🔑 **"Estornada" é o que o RAZÃO diz** (09/10/2026): a produção cujos
            # movimentos já têm todos o seu estorno. Não é coluna — a desfeita à
            # mão, linha por linha, e a desfeita pelo cancelamento da venda
            # aparecem do mesmo jeito que a do botão.
            """SELECT pr.id, pr.id_produto, pr.data, pr.quantidade, pr.custo_total,
                      pr.custo_unitario,
                      pr.versao_ficha, p.nome AS produto, p.codigo, l.nome AS local,
                      u.nome AS usuario, pr.id_venda,
                      (EXISTS (SELECT 1 FROM estoque_movimentos m
                                WHERE m.origem_tipo = 'PRODUCAO' AND m.origem_id = pr.id)
                       AND NOT EXISTS (
                           SELECT 1 FROM estoque_movimentos m
                            WHERE m.origem_tipo = 'PRODUCAO' AND m.origem_id = pr.id
                              AND NOT EXISTS (SELECT 1 FROM estoque_movimentos e
                                               WHERE e.id_estorno_de = m.id))
                      ) AS estornada
                 FROM producoes pr
                 JOIN produtos p ON p.id = pr.id_produto
                 LEFT JOIN LATERAL (
                      SELECT m.id_local FROM estoque_movimentos m
                       WHERE m.origem_tipo = 'PRODUCAO' AND m.origem_id = pr.id
                         AND m.tipo = 'ENTRADA_PRODUCAO'
                       ORDER BY m.id LIMIT 1) entrada ON true
                 JOIN locais_estoque l ON l.id = coalesce(entrada.id_local, pr.id_local)
                 LEFT JOIN usuarios u ON u.id = pr.id_usuario
                WHERE pr.id_unidade = %s
                  AND (%s::int IS NULL OR pr.id_usuario = %s)
                  AND (%s::varchar IS NULL OR (pr.id_venda IS NULL) = (%s = 'EQUIPE'))
                ORDER BY pr.data DESC""",
            (id_unidade, so_meus, so_meus, origem, origem),
            limite=limite, offset=offset, resposta=resposta,
        )
    return sem_custo(ctx, linhas)
