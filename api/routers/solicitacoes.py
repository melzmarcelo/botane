"""Solicitações entre lojas — a filial pede, a matriz atende (migração 178).

🔑 Pedir é `estoque.solicitar`; atender (montar a remessa) é `estoque.transferencias`, a mesma de enviar remessa.
A ação é sempre da LOJA ATUAL (o seletor do topo): quem pede é a solicitante, quem atende é a fornecedora.
"""

from fastapi import APIRouter, Depends, HTTPException, Query, Response

import auditoria
from database import get_cursor
from models.solicitacoes import Atendimento, SolicitacaoCreate
from paginacao import pagina
from seguranca import Contexto, requer_permissao, unidade_atual
from services import licenca
from services import solicitacoes as servico

router = APIRouter(prefix="/solicitacoes", tags=["solicitações entre lojas"])

_ver = requer_permissao("estoque.solicitar", "estoque.transferencias")
_pedir = requer_permissao("estoque.solicitar")
_atender = requer_permissao("estoque.transferencias")


def _exigir_loja(cur, ctx: Contexto, id_esperada: int, papel: str) -> None:
    if unidade_atual(cur, ctx) != id_esperada:
        cur.execute("SELECT nome FROM unidades WHERE id = %s", (id_esperada,))
        nome = (cur.fetchone() or {}).get("nome", "a outra loja")
        raise HTTPException(status_code=403,
                            detail=f"{papel}. Troque para {nome} no seletor de loja, no topo da tela.")


@router.get("/opcoes")
def opcoes(ctx: Contexto = Depends(_pedir)) -> dict:
    with get_cursor() as cur:
        return servico.opcoes(cur, unidade_atual(cur, ctx))


@router.get("")
def listar(resposta: Response, status: str | None = Query(None, pattern="^(ABERTA|ATENDIDA|CANCELADA)$"),
           limite: int = Query(30, ge=1, le=200), offset: int = Query(0, ge=0),
           ctx: Contexto = Depends(_ver)) -> list[dict]:
    with get_cursor() as cur:
        sql, params = servico.consulta_da_lista(id_unidade=unidade_atual(cur, ctx), status=status)
        return pagina(cur, sql, params, limite=limite, offset=offset, resposta=resposta)


@router.get("/{id_sol}")
def obter(id_sol: int, ctx: Contexto = Depends(_ver)) -> dict:
    with get_cursor() as cur:
        s = servico.obter(cur, id_sol)
        if not (ctx.ve_unidade(s["id_unidade_solicitante"]) or ctx.ve_unidade(s["id_unidade_fornecedora"])):
            raise HTTPException(status_code=403, detail="Sem acesso a esta solicitação.")
        return s


_ANTIGA = ("A solicitação agora é por item (209): use Estoque ▸ Transferência ▸ Solicitação. As abertas daqui já "
           "estão na lista nova.")


@router.post("", status_code=201)
def criar(body: SolicitacaoCreate, ctx: Contexto = Depends(_pedir)) -> dict:
    # 🔑 209: pedir e atender pelo modelo antigo duplicariam o que foi copiado para `solicitacao_itens`.
    raise HTTPException(status_code=410, detail=_ANTIGA)
    with get_cursor() as cur:
        u = unidade_atual(cur, ctx)
        s, nova = servico.criar(cur, id_unidade=u, corpo=body.model_dump(), id_usuario=ctx.id_usuario)
        if nova:
            auditoria.registrar(cur, ctx.id_usuario, "solicitacao", s["id"], "criar",
                                depois={"para": s["id_unidade_fornecedora"], "itens": len(s["itens"])},
                                id_unidade=u)
    return {**s, "repetido": not nova,
            "message": f"Solicitação {s['id']} enviada para {s['loja_fornecedora']}."}


@router.post("/{id_sol}/atender", status_code=201)
def atender(id_sol: int, body: Atendimento, ctx: Contexto = Depends(_atender)) -> dict:
    raise HTTPException(status_code=410, detail=_ANTIGA)
    with get_cursor() as cur:
        s = servico.obter(cur, id_sol)
        _exigir_loja(cur, ctx, s["id_unidade_fornecedora"], "Quem atende é a loja que fornece")
        r = servico.atender(cur, id_sol=id_sol, corpo=body.model_dump(), id_usuario=ctx.id_usuario)
        if not r["repetido"]:
            auditoria.registrar(cur, ctx.id_usuario, "solicitacao", id_sol, "atender",
                                depois={"remessa": r["id_transferencia"], "pendencias": r["id_pendencias"]},
                                id_unidade=s["id_unidade_fornecedora"])
            auditoria.registrar(cur, ctx.id_usuario, "transferencia", r["id_transferencia"], "enviar",
                                depois={"solicitacao": id_sol}, id_unidade=s["id_unidade_fornecedora"])
    return r


@router.delete("/{id_sol}")
def excluir(id_sol: int, ctx: Contexto = Depends(_ver)) -> dict:
    """Só o programador (`usuarios.programador`): apaga a solicitação de teste."""
    with get_cursor() as cur:
        licenca.exigir_programador(cur, ctx.id_usuario, "Só o programador do sistema exclui solicitações.")
        r = servico.excluir(cur, id_sol=id_sol)
        auditoria.registrar(cur, ctx.id_usuario, "solicitacao", id_sol, "excluir",
                            antes={"status": r["status_anterior"]}, id_unidade=unidade_atual(cur, ctx))
    return {**r, "message": f"Solicitação {id_sol} excluída."}


@router.post("/{id_sol}/cancelar", status_code=201)
def cancelar(id_sol: int, ctx: Contexto = Depends(_ver)) -> dict:
    """Quem pediu desiste, ou quem fornece recusa: só enquanto aberta."""
    with get_cursor() as cur:
        s = servico.obter(cur, id_sol)
        u = unidade_atual(cur, ctx)
        if u not in (s["id_unidade_solicitante"], s["id_unidade_fornecedora"]):
            raise HTTPException(status_code=403, detail="Troque para uma das duas lojas no seletor, no topo da tela.")
        r = servico.cancelar(cur, id_sol=id_sol, id_usuario=ctx.id_usuario)
        auditoria.registrar(cur, ctx.id_usuario, "solicitacao", id_sol, "cancelar", id_unidade=u)
    return {**r, "message": f"Solicitação {id_sol} cancelada."}
