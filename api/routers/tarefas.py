"""Tarefas da equipe — a porta da tela simples (migração 172).

🔑 Cada rota exige a chave da tarefa DELA, a mesma da tela completa: a tela simples muda o
caminho, não a permissão. ⚠️ Nada aqui devolve custo.
"""

from datetime import date

from pydantic import BaseModel, Field
from fastapi import APIRouter, Depends, Query, Response

import auditoria
from database import get_cursor
from models.tarefas import TarefaPedir, TarefaPerda, TarefaProduzir, TarefaTransferir
from paginacao import pagina
from seguranca import Contexto, contexto_atual, requer_permissao, unidade_atual
from services import licenca, ordens_compra, producao_agenda
from services import tarefas as servico

router = APIRouter(prefix="/tarefas", tags=["tarefas"])

_produzir = requer_permissao("producao.registrar")
_transferir = requer_permissao("estoque.transferencias")
_perder = requer_permissao("estoque.perdas")
_pedir = requer_permissao("compras.ordem_solicitar")


@router.get("")
def resumo(ctx: Contexto = Depends(contexto_atual)) -> dict:
    """O que há para fazer em cada tarefa DESTA pessoa, e o que ela já fez hoje.

    ⚠️ Só autenticação, e cada bloco confere a chave dele: sem a chave, vem nulo e o botão
    nem existe.
    """
    with get_cursor() as cur:
        u = unidade_atual(cur, ctx)
        r: dict = {"produzir": None, "receber": None, "pedir": None, "contar": None}
        if ctx.pode("producao.registrar"):
            r["produzir"] = len(servico.opcoes_de_producao(cur, ctx, u)["agenda"])
        if ctx.pode("estoque.transferencia_receber"):
            cur.execute("""SELECT count(*) AS n FROM transferencias
                            WHERE id_unidade_destino = %s AND status = 'EM_TRANSITO'""", (u,))
            r["receber"] = cur.fetchone()["n"]
        if ctx.pode("compras.ordem_solicitar"):
            cur.execute("""SELECT count(*) AS n FROM ordem_compra_itens
                            WHERE id_unidade = %s AND criado_por = %s
                              AND status IN ('AGUARDANDO', 'A_COMPRAR')""", (u, ctx.id_usuario))
            r["pedir"] = cur.fetchone()["n"]
        if ctx.pode("estoque.inventario"):
            # A mesma escala da lista de inventários: só o que esta pessoa pode contar.
            cur.execute(
                """SELECT i.id, count(*) FILTER (WHERE ii.qtd_contada IS NULL) AS faltam
                     FROM inventarios i
                     LEFT JOIN inventario_itens ii ON ii.id_inventario = i.id
                    WHERE i.id_unidade = %s AND i.status = 'ABERTO'
                      AND (%s OR NOT EXISTS (SELECT 1 FROM inventario_contadores c
                                              WHERE c.id_inventario = i.id)
                           OR EXISTS (SELECT 1 FROM inventario_contadores c
                                       WHERE c.id_inventario = i.id AND c.id_usuario = %s))
                    GROUP BY i.id ORDER BY i.id DESC""",
                (u, ctx.pode("estoque.inventario_criar"), ctx.id_usuario))
            abertas = [dict(x) for x in cur.fetchall()]
            r["contar"] = {"abertas": len(abertas),
                           "faltam": sum(a["faltam"] for a in abertas),
                           # Com uma só, o botão abre direto nela.
                           "unica": abertas[0]["id"] if len(abertas) == 1 else None}
        r["feitos"] = servico.feitos_hoje(cur, u, ctx.id_usuario)
        if ctx.pode("estoque.ajuste"):
            r["feitos_da_equipe"] = servico.feitos_da_equipe(cur, u, ctx.id_usuario)
        r["minutos_para_desfazer"] = servico.MINUTOS_PARA_DESFAZER
    return r


@router.get("/produzir")
def opcoes_de_producao(ctx: Contexto = Depends(_produzir)) -> dict:
    with get_cursor() as cur:
        return servico.opcoes_de_producao(cur, ctx, unidade_atual(cur, ctx))


@router.post("/produzir", status_code=201)
def produzir(body: TarefaProduzir, ctx: Contexto = Depends(_produzir)) -> dict:
    with get_cursor() as cur:
        u = unidade_atual(cur, ctx)
        r = servico.produzir(cur, ctx, u, body.model_dump())
        if not r["repetido"]:
            auditoria.registrar(
                cur, ctx.id_usuario, "producao", r["id_producao"], "produzir",
                depois={"produto": body.id_produto, "qtd": r["quantidade"],
                        "pedido": str(body.quantidade), "medida": body.medida,
                        "agenda": body.id_agenda, "origem": "tarefas"}, id_unidade=u)
            if body.id_agenda:
                auditoria.registrar(
                    cur, ctx.id_usuario, "producao_agenda", body.id_agenda, "produzir",
                    depois={"produzido": r["quantidade"], "origem": "tarefas"}, id_unidade=u)
    return r


@router.get("/transferir")
def opcoes_de_transferencia(ctx: Contexto = Depends(_transferir)) -> dict:
    with get_cursor() as cur:
        return servico.opcoes_de_transferencia(cur, ctx, unidade_atual(cur, ctx))


@router.post("/transferir", status_code=201)
def transferir(body: TarefaTransferir, ctx: Contexto = Depends(_transferir)) -> dict:
    with get_cursor() as cur:
        u = unidade_atual(cur, ctx)
        r = servico.transferir(cur, ctx, u, body.model_dump())
        if not r["repetido"]:
            for id_remessa in r.get("remessas") or []:
                auditoria.registrar(cur, ctx.id_usuario, "transferencia", id_remessa, "enviar",
                                    depois={"para": body.id_local_destino, "origem": "tarefas"},
                                    id_unidade=u)
            for m in r.get("movimentos") or []:
                auditoria.registrar(cur, ctx.id_usuario, "estoque", m["saida"], "transferencia",
                                    depois={"para": body.id_local_destino, "origem": "tarefas"},
                                    id_unidade=u)
    return r


@router.get("/transferencias")
def historico_de_transferencias(resposta: Response, de: date | None = None, ate: date | None = None,
                                limite: int = Query(30, ge=1, le=200), offset: int = Query(0, ge=0),
                                ctx: Contexto = Depends(_transferir)) -> list[dict]:
    """Estoque ▸ Transferências: as da loja, de toda a equipe, cada uma com os produtos dela."""
    with get_cursor() as cur:
        u = unidade_atual(cur, ctx)
        sql, params = servico.consulta_transferencias(u, de, ate)
        envios = pagina(cur, sql, params, limite=limite, offset=offset, resposta=resposta)
        return servico.itens_das_transferencias(cur, envios, u)


@router.post("/transferencias/{id_envio}/cancelar", status_code=201)
def cancelar_transferencia(id_envio: int, ctx: Contexto = Depends(_transferir)) -> dict:
    """Cancela uma transferência da lista (03/12/2026): remessa em trânsito, ou a interna estornada."""
    with get_cursor() as cur:
        u = unidade_atual(cur, ctx)
        r = servico.cancelar_transferencia(cur, ctx, u, id_envio)
        auditoria.registrar(cur, ctx.id_usuario, "tarefa", id_envio, "cancelar_transferencia",
                            antes=r.pop("referencias"), id_unidade=u)
    return r


@router.delete("/transferencias/{id_envio}")
def excluir_transferencia(id_envio: int, ctx: Contexto = Depends(_transferir)) -> dict:
    """Só o programador (`usuarios.programador`): apaga a transferência de teste, estornando o que ela lançou."""
    with get_cursor() as cur:
        licenca.exigir_programador(cur, ctx.id_usuario, "Só o programador do sistema exclui transferências.")
        u = unidade_atual(cur, ctx)
        r = servico.excluir_transferencia(cur, ctx, u, id_envio)
        auditoria.registrar(cur, ctx.id_usuario, "tarefa", id_envio, "excluir_transferencia",
                            antes=r.pop("referencias"), depois={"estornados": r["estornados"]}, id_unidade=u)
    n = r["estornados"]
    return {**r, "message": "Transferência excluída." + (
        f" {n} movimento{'s' if n > 1 else ''} de estoque estornado{'s' if n > 1 else ''}." if n else "")}


@router.get("/transferir/costume/{id_produto}")
def costume_de_transferir(id_produto: int, ctx: Contexto = Depends(_transferir)) -> dict:
    with get_cursor() as cur:
        return {"costume": servico.costume(cur, unidade_atual(cur, ctx), id_produto,
                                           servico.TRANSFERENCIA)}


@router.get("/perda/costume/{id_produto}")
def costume_de_perder(id_produto: int, ctx: Contexto = Depends(_perder)) -> dict:
    with get_cursor() as cur:
        return {"costume": servico.costume(cur, unidade_atual(cur, ctx), id_produto,
                                           servico.PERDA)}


@router.post("/perda", status_code=201)
def perder(body: TarefaPerda, ctx: Contexto = Depends(_perder)) -> dict:
    with get_cursor() as cur:
        u = unidade_atual(cur, ctx)
        r = servico.perder(cur, ctx, u, body.model_dump())
        if not r["repetido"]:
            auditoria.registrar(cur, ctx.id_usuario, "estoque", r["movimento"], "saida_perda",
                                depois={"produto": body.id_produto, "qtd": str(body.quantidade),
                                        "local": body.id_local, "origem": "tarefas"},
                                id_unidade=u)
    return r


@router.get("/pedir")
def opcoes_de_pedido(ctx: Contexto = Depends(_pedir)) -> dict:
    with get_cursor() as cur:
        return servico.opcoes_de_pedido(cur, ctx, unidade_atual(cur, ctx))


@router.post("/pedir", status_code=201)
def pedir(body: TarefaPedir, ctx: Contexto = Depends(_pedir)) -> dict:
    with get_cursor() as cur:
        u = unidade_atual(cur, ctx)
        r = servico.pedir(cur, ctx, u, body.model_dump())
        if not r["repetido"]:
            for p in r["pedidos"]:
                auditoria.registrar(cur, ctx.id_usuario, "ordem_compra", p["id"],
                                    "somar" if p["somado"] else "pedir",
                                    depois={"item": p["item"], "status": p["status"],
                                            "origem": "tarefas"}, id_unidade=u)
    return r


@router.get("/pedidos")
def meus_pedidos(ctx: Contexto = Depends(_pedir)) -> list[dict]:
    """Os pedidos da própria pessoa numa lista só: o que está aberto primeiro."""
    with get_cursor() as cur:
        sql, params = ordens_compra.consulta_da_lista(
            unidade_atual(cur, ctx), list(ordens_compra.SITUACOES), criado_por=ctx.id_usuario)
        return pagina(cur, sql, params, limite=60, offset=0)


class DesfazerRequest(BaseModel):
    """Lote 4: o gestor desfazendo o de outra pessoa (ou fora do prazo) diz o porquê."""
    motivo: str | None = Field(default=None, max_length=200)


@router.post("/{id_envio}/desfazer", status_code=201)
def desfazer(id_envio: int, body: DesfazerRequest | None = None,
             ctx: Contexto = Depends(contexto_atual)) -> dict:
    """🔑 Sem `estoque.ajuste`, de propósito: só o próprio lançamento, por 15 minutos e se nada
    foi usado (ver o service). ⚠️ E ainda com a chave da tarefa: quem a perdeu não desfaz mais."""
    with get_cursor() as cur:
        u = unidade_atual(cur, ctx)
        cur.execute("SELECT tipo FROM tarefa_envios WHERE id = %s AND id_usuario = %s",
                    (id_envio, ctx.id_usuario))
        linha = cur.fetchone()
        if linha:
            chave = {servico.PRODUCAO: "producao.registrar",
                     servico.TRANSFERENCIA: "estoque.transferencias",
                     servico.PERDA: "estoque.perdas"}.get(linha["tipo"])
            if chave:
                requer_permissao(chave)(ctx)
        r = servico.desfazer(cur, ctx, u, id_envio, (body.motivo if body else None))
        ref = r.pop("referencias")
        auditoria.registrar(cur, ctx.id_usuario, "tarefa", id_envio, "desfazer",
                            antes={"tipo": r["tipo"], **ref},
                            depois={"motivo": body.motivo} if body and body.motivo else None, id_unidade=u)
        if ref.get("id_agenda"):
            auditoria.registrar(cur, ctx.id_usuario, "producao_agenda", ref["id_agenda"],
                                "desfazer", depois={"status": producao_agenda.PLANEJADA},
                                id_unidade=u)
    return r
