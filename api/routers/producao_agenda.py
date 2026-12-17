"""Agenda de produção: o plano do que a cozinha vai fazer.

Produzir já existia — mas só depois do fato. Aqui fica o passo anterior, que é
onde o estoque mínimo vira decisão em vez de susto.
"""

import relogio
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

import auditoria
from database import get_cursor
from seguranca import Contexto, requer_permissao, sem_custo, unidade_atual
from services import estoque as estoque_motor
from services import estoque
from services import producao_agenda as motor

router = APIRouter(prefix="/producao-agenda", tags=["produção"])

_ver = requer_permissao("producao.agenda")
# 🔑 Produzir tem chave própria desde a 169: era `estoque.saidas`, que também dá saída avulsa.
_produzir = requer_permissao("producao.registrar")
# ⚠️ Planejar e registrar precisam das mesmas leituras (as receitas e a conta). Exigir a chave
# da AGENDA para ler a conta escondia, sem aviso, o "2 receitas = 130 UN" de quem produz.
_planeja_ou_produz = requer_permissao("producao.agenda", "producao.registrar")


class AgendarRequest(BaseModel):
    id_produto: int
    data_prevista: date | None = None
    quantidade: float = Field(gt=0)
    id_local: int | None = None
    observacao: str | None = Field(default=None, max_length=240)
    # 🔑 **Em que a quantidade foi digitada** (pedido do dono, 15/09/2026):
    # `PORCOES` é a unidade de estoque do produto (130 cookies) e `RECEITAS`
    # são voltas inteiras da ficha (2 receitas de 65). O padrão é `PORCOES`,
    # que é como sempre foi. Ver `services.estoque._quanto_produzir`.
    # `RENDIMENTO` é a unidade em que a receita rende (5 KG de uma de 10 KG).
    medida: Literal["PORCOES", "RECEITAS", "RENDIMENTO"] = "PORCOES"
    # 🔑 O modo de rendimento planejado. Nulo é o padrão (ou o que a prateleira
    # herda). Ele fica GRAVADO na linha: cumprir a agenda três dias depois pelo
    # rendimento padrão seria a quantidade certa saindo da receita errada.
    id_modo: int | None = None


class ConsumoRealLinha(BaseModel):
    """O que realmente saiu de uma linha da receita. Ver `models.estoque.ConsumoReal`."""

    id_item: int
    quantidade: float = Field(ge=0)
    um: str | None = Field(default=None, max_length=6)


class ProduzirLinhaRequest(BaseModel):
    # A cozinha rendeu mais ou menos que o planejado — o que vale é o que saiu
    # do fogão. Vazio = o planejado.
    quantidade: float | None = Field(default=None, gt=0)
    id_local: int | None = None
    # 🔑 E o mesmo vale INSUMO a INSUMO: a receita pede cinco ovos, a banca usou
    # seis. É na folha da produção que isso se corrige, que é onde a lista está.
    consumos: list[ConsumoRealLinha] = Field(default_factory=list)


class CancelarRequest(BaseModel):
    motivo: str | None = Field(default=None, max_length=240)


@router.get("")
def listar(inicio: date | None = None, fim: date | None = None, status: str | None = None,
           ctx: Contexto = Depends(_ver)) -> dict:
    """O plano do período — o que ainda está POR FAZER.

    Sem datas, a lista traz só o que está planejado, de ontem em diante: a
    agenda é uma lista de tarefas, e tarefa cumprida sai dela. O que já foi
    produzido aparece em "Produções recentes", que é o registro do que
    aconteceu — misturar os dois faria a agenda crescer para sempre e esconder
    o que falta fazer no meio do que já foi feito.

    De ONTEM, não de hoje: a linha planejada que ninguém cumpriu é a que mais
    importa ver, e ela está no passado.

    `status=PRODUZIDA` (ou um período explícito) traz o histórico, para quem
    quiser conferir o que foi planejado contra o que saiu.
    """
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        linhas = motor.listar(cur, id_unidade, inicio, fim, status)
        if inicio is None and fim is None and status is None:
            linhas = [l for l in linhas
                      if l["status"] == "PLANEJADA"
                      and (l["data_prevista"] >= relogio.hoje_da_casa() or l["atrasada"])]
        return {
            "linhas": linhas,
            "resumo": motor.resumo(cur, id_unidade),
            "sugestoes": motor.sugestoes(cur, id_unidade),
        }


@router.get("/receitas")
def receitas(ctx: Contexto = Depends(_planeja_ou_produz)) -> list[dict]:
    """O que dá para produzir: uma linha por produto ativo com ficha homologada, SEM custo.

    🔑 (169) A tela lia `/fichas`, que pede `fichas.visualizar`: quem só produz ficava sem a
    lista, e com ela sem produzir. ⚠️ E `/fichas` corta em 500: a receita depois disso sumia.
    ⚠️ Declarada ANTES de `/{id_agenda}`, senão "receitas" seria lida como um número.
    """
    with get_cursor() as cur:
        # 235: com a opção da loja, entra também o produto só com ficha em rascunho (`status` diz qual).
        cond = estoque_motor.ficha_de_producao(cur, unidade_atual(cur, ctx))
        cur.execute(
            f"""SELECT * FROM (
                 SELECT DISTINCT ON (f.id_produto)
                        f.id, f.id_produto, p.nome AS produto, f.versao, f.status,
                        f.rendimento_qtd::float AS rendimento_qtd, f.rendimento_um
                   FROM fichas_tecnicas f
                   JOIN produtos p ON p.id = f.id_produto
                  -- ⚠️ A VIGENTE, a mesma que a produção usa: oferecer a vencida era
                  -- oferecer uma receita que o botão Produzir recusa.
                  WHERE {cond} AND p.ativo
                  ORDER BY f.id_produto, f.versao DESC) r
                ORDER BY lower(produto)""")
        return [dict(r) for r in cur.fetchall()]


@router.get("/necessario")
def necessario(id_produto: int, quantidade: float, id_local: int | None = None,
               # ⚠️ Era `str` solto: `RENDIMENTO` (que o conector já anunciava) caía
               # calado no ramo de porções e a folha saía para outra quantidade.
               medida: Literal["PORCOES", "RECEITAS", "RENDIMENTO"] = "PORCOES",
               id_modo: int | None = None,
               ctx: Contexto = Depends(_planeja_ou_produz)) -> dict:
    """O que vai ser preciso para produzir tanto — sem produzir nada.

    A folha que se leva para a bancada: quanto de cada insumo, quanto disso
    existe no local de onde vai sair, e o que falta. Roda a MESMA conta da
    produção — prever com outra regra seria prever outra coisa.
    """
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        return sem_custo(ctx, estoque.previsao_producao(
            cur, id_unidade, id_produto, quantidade, id_local, medida, id_modo))


@router.get("/{id_agenda}")
def obter(id_agenda: int, ctx: Contexto = Depends(_ver)) -> dict:
    """Uma linha da agenda com tudo o que ela vai consumir."""
    with get_cursor() as cur:
        cur.execute(
            """SELECT a.*, p.nome AS produto, p.codigo, p.um_estoque, l.nome AS local,
                      u.nome AS criado_por_nome, pu.nome AS produzido_por_nome
                 FROM producao_agenda a
                 JOIN produtos p ON p.id = a.id_produto
                 LEFT JOIN locais_estoque l ON l.id = a.id_local
                 LEFT JOIN usuarios u ON u.id = a.criado_por
                 LEFT JOIN usuarios pu ON pu.id = a.produzido_por
                WHERE a.id = %s""",
            (id_agenda,),
        )
        linha = cur.fetchone()
        if not linha:
            raise HTTPException(status_code=404, detail="Linha da agenda não encontrada")
        linha = dict(linha)
        # A previsão é sempre de AGORA: o estoque mudou desde que se agendou, e
        # é o de agora que diz se dá para produzir.
        linha["previsao"] = estoque.previsao_producao(
            cur, linha["id_unidade"], linha["id_produto"], linha["quantidade"],
            linha["id_local"], None, linha.get("id_modo"),
        )
        return sem_custo(ctx, linha)


@router.post("", status_code=201)
def agendar(body: AgendarRequest, ctx: Contexto = Depends(_ver)) -> dict:
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        # ⚠️ **A tradução acontece AQUI, na porta.** A agenda guarda sempre a
        # unidade de estoque; de dentro para lá — resumo, folha da bancada,
        # produção que fecha a linha — ninguém precisa lembrar de traduzir.
        quanto = estoque.quantidade_de_estoque(
            cur, id_unidade, body.id_produto, body.quantidade, body.id_local, body.medida,
            body.id_modo)
        r = motor.agendar(
            cur, id_unidade, body.id_produto,
            body.data_prevista or motor.proximo_dia_util(),
            quanto["quantidade"], ctx.id_usuario, body.id_local, body.observacao,
            id_modo=quanto["id_modo"],
        )
        auditoria.registrar(cur, ctx.id_usuario, "producao_agenda", r["id"], "agendar",
                            depois=r, id_unidade=id_unidade)
    return r | {"message": f"{r['produto']} na agenda de {r['data_prevista']}"}


@router.post("/{id_agenda}/produzir")
def produzir(id_agenda: int, body: ProduzirLinhaRequest,
             ctx: Contexto = Depends(_produzir)) -> dict:
    """Cumpre a linha — é aqui que o estoque se mexe."""
    with get_cursor() as cur:
        r = motor.produzir_linha(cur, id_agenda, ctx.id_usuario, body.quantidade,
                                 body.id_local,
                                 consumos=[c.model_dump() for c in body.consumos])
        auditoria.registrar(cur, ctx.id_usuario, "producao_agenda", id_agenda, "produzir",
                            depois={"produzido": r["produzido"],
                                    "planejado": r["planejado"],
                                    "custo": r["custo_total"]})
    return sem_custo(ctx, r) | {
        "message": f"{r['produzido']} produzido(s) — a linha saiu da agenda"}


@router.delete("/{id_agenda}")
def cancelar(id_agenda: int, ctx: Contexto = Depends(_ver)) -> dict:
    with get_cursor() as cur:
        r = motor.cancelar(cur, id_agenda)
        auditoria.registrar(cur, ctx.id_usuario, "producao_agenda", id_agenda, "cancelar")
    return r


@router.post("/das-sugestoes", status_code=201)
def agendar_sugestoes(ctx: Contexto = Depends(_ver)) -> dict:
    """Põe na agenda tudo o que está abaixo do mínimo, de uma vez.

    O alerta diz "vai faltar" e para por aí. Este é o botão que transforma o
    aviso em plano, que é o passo que costuma não acontecer.
    """
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        pendentes = motor.sugestoes(cur, id_unidade)
        if not pendentes:
            raise HTTPException(status_code=400,
                                detail="Nada abaixo do mínimo esperando agenda.")
        amanha = motor.proximo_dia_util()
        criadas = []
        for s in pendentes:
            criadas.append(motor.agendar(
                cur, id_unidade, s["id_produto"], amanha, float(s["sugerido"]),
                ctx.id_usuario, observacao="veio do alerta de estoque mínimo",
                origem="ALERTA",
            ))
        auditoria.registrar(cur, ctx.id_usuario, "producao_agenda", None, "agendar_sugestoes",
                            depois={"linhas": len(criadas)}, id_unidade=id_unidade)
    return {"criadas": len(criadas), "data": str(amanha), "linhas": criadas,
            "message": f"{len(criadas)} produto(s) na agenda de {amanha.strftime('%d/%m')}"}
