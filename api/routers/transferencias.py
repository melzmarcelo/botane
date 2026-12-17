"""Remessas entre lojas — enviar, acompanhar e receber.

⚠️ **A transferência dentro da mesma loja NÃO passa por aqui**: ela continua
imediata, em `/estoque/transferencias`. Este router existe para o caso em que a
mercadoria leva tempo no caminho e alguém confere na chegada.
"""

from fastapi import APIRouter, Depends, HTTPException, Query, Response

import auditoria
from database import get_cursor
from models.estoque import ApontarProduto, RecebimentoRequest, RemessaCreate, RemessaInclusao, RemessasJuntar
from models.solicitacoes_loja import Apelido, ListaInterpretar
from paginacao import pagina
from seguranca import Contexto, requer_permissao, unidade_atual
from services import licenca
from services import transferencias as servico

router = APIRouter(prefix="/transferencias", tags=["transferências"])

# 🔑 **Ver, enviar e receber são três coisas.** Quem recebe na filial não
# precisa poder despachar mercadoria da casa — se fosse a mesma chave, a
# conferência perderia o sentido, porque remetente e conferente seriam a mesma
# pessoa por definição.
_ver = requer_permissao("estoque.transferencias", "estoque.transferencia_receber")
_enviar = requer_permissao("estoque.transferencias")
_receber = requer_permissao("estoque.transferencia_receber")


# 🔑 (15/12/2026, pedido do dono) A transferência POR LISTA, no padrão da ordem de compra e da solicitação: a MESMA
# leitura (regras, o jeito da pessoa, a IA só no que sobrou) sobre os produtos que controlam estoque. Gravar continua
# sendo o `POST /tarefas/transferir` de sempre (tudo ou nada); aqui só se lê, se aprende o apelido e se dá a unidade.
@router.post("/interpretar")
def interpretar(body: ListaInterpretar, ctx: Contexto = Depends(_enviar)) -> dict:
    from services import ordens_compra_lista as lista
    with get_cursor() as cur:
        return lista.interpretar(cur, unidade_atual(cur, ctx), ctx.id_usuario, body.texto, body.usar_ia,
                                 para="solicitacao")


@router.post("/apelidos")
def aprender(body: list[Apelido], ctx: Contexto = Depends(_enviar)) -> dict:
    """O jeito de escrever que a pessoa confirmou na conferência (como no `POST /lote` da ordem e da solicitação)."""
    from services import ordens_compra_lista as lista
    with get_cursor() as cur:
        n = sum(lista.aprender(cur, ctx.id_usuario, a.termo, a.id_produto) for a in body[:200])
    return {"aprendidos": n}


@router.get("/produto/{id_produto}")
def unidade_do_produto(id_produto: int, ctx: Contexto = Depends(_enviar)) -> dict:
    """A unidade de estoque (a transferência é sempre nela)."""
    with get_cursor() as cur:
        cur.execute("SELECT id, nome, um_estoque FROM produtos WHERE id = %s", (id_produto,))
        p = cur.fetchone()
    if not p:
        raise HTTPException(status_code=404, detail="Produto não encontrado.")
    return {"id": p["id"], "nome": p["nome"], "um": p["um_estoque"] or "UN"}


def _exigir_loja(cur, ctx: Contexto, id_esperada: int, nome: str, papel: str) -> None:
    """A ação pertence a uma loja, e a loja é a do seletor do topo.

    ⚠️ A frase nomeia a loja e diz o caminho: um 403 seco aqui deixaria a
    pessoa procurando permissão que ela já tem.
    """
    if unidade_atual(cur, ctx) != id_esperada:
        raise HTTPException(
            status_code=403,
            detail=f"{papel}. Troque para {nome} no seletor de loja, no topo da tela.")


def _ve_os_dois_lados(cur, ctx: Contexto, *locais: int) -> None:
    """Quem não enxerga a loja não empurra mercadoria para dentro dela."""
    for id_local in locais:
        cur.execute("SELECT id_unidade FROM locais_estoque WHERE id = %s", (id_local,))
        linha = cur.fetchone()
        if linha and not ctx.ve_unidade(linha["id_unidade"]):
            raise HTTPException(
                status_code=403,
                detail="Sem acesso à loja de um dos locais desta remessa.")


@router.get("")
def listar(resposta: Response,
           status: str | None = Query(None),
           limite: int = Query(50, le=200), offset: int = Query(0, ge=0),
           ctx: Contexto = Depends(_ver)) -> list[dict]:
    with get_cursor() as cur:
        sql, params = servico.consulta_da_lista(
            id_unidade=unidade_atual(cur, ctx), status=status)
        return pagina(cur, sql, params, limite=limite, offset=offset, resposta=resposta)


# 🔑 (16/12/2026, melhoria #6) Antes do `/{id}`: senão "juntar" seria lido como número de remessa.
@router.post("/juntar", status_code=201)
def juntar(body: RemessasJuntar, ctx: Contexto = Depends(_enviar)) -> dict:
    """Junta remessas não recebidas da loja atual para a mesma loja na de número mais baixo."""
    with get_cursor() as cur:
        u = unidade_atual(cur, ctx)
        cur.execute("SELECT id, id_unidade_origem FROM transferencias WHERE id = ANY(%s)", (body.ids,))
        achadas = {r["id"]: r for r in cur.fetchall()}
        faltam = sorted(set(body.ids) - set(achadas))
        if faltam:
            raise HTTPException(status_code=404, detail=f"Remessa {faltam[0]} não encontrada.")
        if any(r["id_unidade_origem"] != u for r in achadas.values()):
            raise HTTPException(status_code=403,
                                detail="Quem junta é a loja que manda as remessas. Troque de loja no seletor do topo.")
        feito = servico.juntar(cur, ids=body.ids, id_usuario=ctx.id_usuario)
        auditoria.registrar(cur, ctx.id_usuario, "transferencia", feito["id"], "juntar",
                            depois={"juntadas": feito["juntadas"], "itens": feito["itens"]}, id_unidade=u)
    return feito


@router.get("/{id_transferencia}")
def obter(id_transferencia: int, ctx: Contexto = Depends(_ver)) -> dict:
    with get_cursor() as cur:
        r = servico.obter(cur, id_transferencia)
        if not (ctx.ve_unidade(r["id_unidade_origem"])
                or ctx.ve_unidade(r["id_unidade_destino"])):
            raise HTTPException(status_code=403, detail="Sem acesso a esta remessa.")
        return r


@router.get("/{id_transferencia}/remessa.pdf")
def remessa_pdf(id_transferencia: int, ctx: Contexto = Depends(_ver)) -> Response:
    """A folha da remessa no PADRÃO do sistema (04/12/2026, pedido do dono): o timbre da casa, o resumo, os itens com
    a coluna "Conferido" para marcar à mão e as assinaturas. Vai junto com a mercadoria; a filial confere pelo número."""
    from services import exportacao, exportacao_catalogo
    with get_cursor() as cur:
        r = servico.obter(cur, id_transferencia)
        if not (ctx.ve_unidade(r["id_unidade_origem"]) or ctx.ve_unidade(r["id_unidade_destino"])):
            raise HTTPException(status_code=403, detail="Sem acesso a esta remessa.")
        timbre = exportacao_catalogo.papel_timbrado(cur)
        auditoria.registrar(cur, ctx.id_usuario, "transferencia", id_transferencia, "imprimir_remessa",
                            id_unidade=r["id_unidade_origem"])
    situacao = {"EM_TRANSITO": "em trânsito", "RECEBIDA": "recebida", "CANCELADA": "cancelada",
                "PROGRAMADA": "programada"}.get(r["status"], r["status"])
    linhas = [{"produto": i["nome"] + (" (fora do cadastro)" if i.get("fora_do_cadastro") and not i["id_produto"]
                                       else ""), "codigo": i["codigo"] or "", "origem": i["local_origem_item"],
               "quantidade": f"{float(i['qtd_enviada']):g}".replace(".", ","), "um": i["um_estoque"] or "",
               "entra": i.get("local_destino_item") or ("—" if r["status"] == "RECEBIDA" else ""),
               "conferido": ""} for i in r["itens"]]
    enviada = r["enviada_em"].strftime("%d/%m/%Y %H:%M") if r.get("enviada_em") else "—"
    # 209: programada mostra a data PARA envio; enviada, quando saiu.
    resumo = [("De", r["loja_origem"]), ("Para", r["loja_destino"]),
              *([("Data para envio", r["data_envio"].strftime("%d/%m/%Y"))] if r.get("data_envio") else []),
              *([] if r["status"] == "PROGRAMADA" else
                [("Enviada", f"{enviada}{' por ' + r['enviada_por'] if r.get('enviada_por') else ''}")]),
              ("Situação", situacao), ("Itens", len(linhas))]
    if r.get("observacao"):
        resumo.append(("Observação", r["observacao"]))
    conteudo = exportacao.pdf_de(
        linhas,
        [("produto", "Produto"), ("codigo", "Código"), ("origem", "Sai de"), ("quantidade", "Qtd."),
         ("um", "Un."), ("entra", "Entra em"), ("conferido", "Conferido")],
        titulo=f"Remessa nº {r['id']}", subtitulo=f"{r['loja_origem']} → {r['loja_destino']}",
        resumo=resumo, orientacao="retrato", empresa=timbre, emitido_por=ctx.nome,
        notas=[("Conferência", "Marque na coluna Conferido o que chegou. O que vier a menos é lançado como perda "
                               "na loja de origem no recebimento."),
               ("Assinaturas", "Enviado por: _______________________________     "
                               "Recebido por: _______________________________  Data: ____/____/______")])
    return Response(content=conteudo, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="remessa-{r["id"]}.pdf"',
                             "Cache-Control": "no-store"})


@router.post("", status_code=201)
def enviar(body: RemessaCreate, ctx: Contexto = Depends(_enviar)) -> dict:
    with get_cursor() as cur:
        locais = [body.id_local_origem, body.id_local_destino,
                  *(i.id_local_origem for i in body.itens), *(i.id_local_destino for i in body.itens)]
        _ve_os_dois_lados(cur, ctx, *(x for x in locais if x))
        if body.id_unidade_destino and not ctx.ve_unidade(body.id_unidade_destino):
            raise HTTPException(status_code=403, detail="Sem acesso à loja de destino desta remessa.")
        r = servico.enviar(
            cur, id_local_origem=body.id_local_origem, id_local_destino=body.id_local_destino,
            id_unidade_destino=body.id_unidade_destino,
            itens=[i.model_dump() for i in body.itens],
            id_usuario=ctx.id_usuario, observacao=body.observacao)
        auditoria.registrar(
            cur, ctx.id_usuario, "transferencia", r["id"], "enviar",
            depois={"de": r["origem"], "para": r["destino"],
                    "itens": len(body.itens)},
            id_unidade=r["id_unidade_origem"])
    return {**r, "message": f"Remessa {r['id']} em trânsito para {r['destino']}."}


@router.post("/{id_transferencia}/itens", status_code=201)
def incluir_itens(id_transferencia: int, body: RemessaInclusao, ctx: Contexto = Depends(_enviar)) -> dict:
    """Melhoria #6: acrescenta produtos a uma remessa programada ou em trânsito, pela loja que manda."""
    with get_cursor() as cur:
        r = servico.obter(cur, id_transferencia)
        _exigir_loja(cur, ctx, r["id_unidade_origem"], r["loja_origem"], "Quem inclui itens é a loja que manda")
        _ve_os_dois_lados(cur, ctx, *(x for i in body.itens for x in (i.id_local_origem, i.id_local_destino) if x))
        feito = servico.incluir_itens(cur, id_transferencia=id_transferencia,
                                      itens=[i.model_dump() for i in body.itens], id_usuario=ctx.id_usuario)
        auditoria.registrar(cur, ctx.id_usuario, "transferencia", id_transferencia, "incluir_itens",
                            depois={"itens": [i.model_dump() for i in body.itens]},
                            id_unidade=r["id_unidade_origem"])
    return feito


@router.post("/{id_transferencia}/itens/{id_item}/produto")
def apontar_produto(id_transferencia: int, id_item: int, body: ApontarProduto,
                    ctx: Contexto = Depends(_ver)) -> dict:
    """232 (melhoria #8): qual produto do cadastro é o item que foi fora do cadastro. Qualquer um dos dois lados aponta
    — quem manda sabe o que mandou, quem recebe vê o que chegou."""
    with get_cursor() as cur:
        r = servico.obter(cur, id_transferencia)
        if not (ctx.ve_unidade(r["id_unidade_origem"]) or ctx.ve_unidade(r["id_unidade_destino"])):
            raise HTTPException(status_code=403, detail="Sem acesso a esta remessa.")
        feito = servico.apontar_produto(cur, id_transferencia=id_transferencia, id_item=id_item,
                                        id_produto=body.id_produto)
        auditoria.registrar(cur, ctx.id_usuario, "transferencia", id_transferencia, "apontar_produto",
                            depois={"id_item": id_item, "id_produto": body.id_produto},
                            id_unidade=unidade_atual(cur, ctx))
    return feito


@router.post("/{id_transferencia}/receber", status_code=201)
def receber(id_transferencia: int, body: RecebimentoRequest,
            ctx: Contexto = Depends(_receber)) -> dict:
    with get_cursor() as cur:
        r = servico.obter(cur, id_transferencia)
        # 🔑 **Quem recebe é o DESTINO — e a pergunta é a LOJA ATUAL, não a
        # visibilidade.** `ve_unidade` responde "esta pessoa pode olhar aquela
        # loja", e o administrador vê todas: com ele a trava não travava nada, e
        # quem despachou daria entrada na outra sem ninguém ter conferido — que
        # é exatamente o processo que este recebimento existe para impedir. A
        # loja atual é a do seletor do topo, e é ela que diz de onde a pessoa
        # está operando.
        _exigir_loja(cur, ctx, r["id_unidade_destino"], r["loja_destino"],
                     "Quem recebe é a loja de destino")
        conferido = {i.id_item: i.model_dump() for i in body.itens}
        feito = servico.receber(
            cur, id_transferencia=id_transferencia, conferido=conferido,
            id_usuario=ctx.id_usuario, observacao=body.observacao)
        auditoria.registrar(
            cur, ctx.id_usuario, "transferencia", id_transferencia, "receber",
            depois={"itens": feito["itens"], "faltas": feito["faltas"]},
            id_unidade=r["id_unidade_destino"])
    # A frase nomeia a divergência: recebimento que fecha certo não precisa de
    # explicação, o que veio a menos precisa.
    # 232: o item fora do cadastro recebido sem produto não entra no estoque — e a frase diz.
    sem = [i["produto"] for i in feito["itens"] if i.get("sem_estoque")]
    extra = f" Só registrado, sem estoque: {', '.join(sem)}." if sem else ""
    if feito["faltas"]:
        falta = ", ".join(f"{f['produto']} ({f['quantidade']:g} {f['um']})"
                          for f in feito["faltas"])
        return {**feito, "message": f"Remessa recebida. Lançado como perda o que não chegou: {falta}.{extra}"}
    return {**feito, "message": f"Remessa recebida e lançada no estoque.{extra}"}


@router.delete("/{id_transferencia}")
def excluir(id_transferencia: int, ctx: Contexto = Depends(_ver)) -> dict:
    """Só o programador (`usuarios.programador`): apaga a remessa de teste, estornando o que ela lançou."""
    with get_cursor() as cur:
        licenca.exigir_programador(cur, ctx.id_usuario, "Só o programador do sistema exclui remessas.")
        r = servico.obter(cur, id_transferencia)
        feito = servico.excluir(cur, id_transferencia=id_transferencia, id_usuario=ctx.id_usuario)
        auditoria.registrar(cur, ctx.id_usuario, "transferencia", id_transferencia, "excluir",
                            antes={"status": r["status"], "origem": r["loja_origem"],
                                   "destino": r["loja_destino"], "itens": len(r.get("itens") or [])},
                            depois={"estornados": feito["estornados"]},
                            id_unidade=r["id_unidade_origem"])
    n = feito["estornados"]
    partes = [f"Remessa {id_transferencia} excluída."]
    if n:
        partes.append(f"{n} movimento{'s' if n > 1 else ''} de estoque estornado{'s' if n > 1 else ''}.")
    if feito["solicitacoes_reabertas"]:
        partes.append("A solicitação dela voltou a aberta.")
    return {**feito, "message": " ".join(partes)}


@router.post("/{id_transferencia}/cancelar", status_code=201)
def cancelar(id_transferencia: int, ctx: Contexto = Depends(_enviar)) -> dict:
    with get_cursor() as cur:
        r = servico.obter(cur, id_transferencia)
        _exigir_loja(cur, ctx, r["id_unidade_origem"], r["loja_origem"],
                     "Quem cancela é a loja que despachou")
        feito = servico.cancelar(
            cur, id_transferencia=id_transferencia, id_usuario=ctx.id_usuario)
        auditoria.registrar(cur, ctx.id_usuario, "transferencia", id_transferencia,
                            "cancelar", id_unidade=r["id_unidade_origem"])
    # ⚠️ Dizer que nada foi estornado é o ponto: quem cancela espera ter de
    # consertar o razão, e não há nada para consertar.
    return {**feito, "message": "Remessa cancelada. Nada foi lançado no estoque."}
