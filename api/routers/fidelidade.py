"""Fidelidade — o cartão de visitas do Portal de Clientes (configuração e balcão).

🔑 **Pedido do dono (24/09/2026):** *"no menu podemos ter Fidelidade — Configuração,
onde vamos configurar a quantidade, o prêmio, os dias de validade, os dias de
consumo … e a impressão do QR code."* A regra mora em `services/fidelidade.py`; o
site do cliente fala com `routers/publico.py`.

⚠️ **As rotas exigem o Portal ligado na loja atual** (a mesma trava de Reservas):
a configuração é da rede, mas quem mexe nela está dentro do módulo.
"""

from datetime import date

from fastapi import APIRouter, Depends, Query, Response

import auditoria
from database import get_cursor
from models.fidelidade import (DarSelos, EntregaPremio, FidelidadeConfig, LocalDaLoja,
                               NovoVencimento, SelosDoPedido)
from paginacao import pagina
import relogio
from relogio import agora_da_casa
from routers.reservas import _unidade
from seguranca import Contexto, lojas_da_consulta, requer_permissao
from services import fidelidade as servico
from services import fidelidade_qr

router = APIRouter(prefix="/fidelidade", tags=["Fidelidade"])

_CONFIGURAR = requer_permissao("fidelidade.configurar")
_OPERAR = requer_permissao("fidelidade.operar")


def _com_link(cur, id_unidade: int, cfg: dict) -> dict:
    local = servico.local_da_loja(cur, id_unidade)
    return cfg | {
        # As coordenadas da LOJA ATUAL (092) — a regra é da rede, o ponto é de cada casa.
        "local": {"latitude": local[0], "longitude": local[1]} if local else None,
        "ligada": servico.ligada(cur, id_unidade),
        "link": servico.link_do_qr(cfg, id_unidade),
        "regras": servico.regras(cfg),
    }


@router.get("/configuracao")
def obter(ctx: Contexto = Depends(_CONFIGURAR)) -> dict:
    """A configuração da rede, e o link do QR para a loja ATUAL."""
    with get_cursor() as cur:
        id_unidade = _unidade(cur, ctx)
        return _com_link(cur, id_unidade, servico.config(cur))


@router.put("/configuracao")
def salvar(body: FidelidadeConfig, ctx: Contexto = Depends(_CONFIGURAR)) -> dict:
    """⚠️ Não mexe no que já foi ganho: prêmio emitido guarda as regras dele."""
    with get_cursor() as cur:
        id_unidade = _unidade(cur, ctx)
        antes = servico.config(cur)
        cfg = servico.salvar(cur, body)
        auditoria.registrar(cur, ctx.id_usuario, "fidelidade_config", 1, "salvar",
                            antes={k: v for k, v in antes.items() if k != "token"},
                            depois=body.model_dump())
        return _com_link(cur, id_unidade, cfg) | {"message": "Fidelidade salva."}


@router.put("/localizacao")
def definir_localizacao(body: LocalDaLoja, ctx: Contexto = Depends(_CONFIGURAR)) -> dict:
    """As coordenadas da loja atual, de onde se mede o raio do check-in (092).

    🔑 A tela oferece "usar minha localização atual": quem configura estando na casa
    grava o ponto certo sem procurar coordenada em mapa.
    """
    with get_cursor() as cur:
        id_unidade = _unidade(cur, ctx)
        antes = servico.local_da_loja(cur, id_unidade)
        servico.definir_local(cur, id_unidade, body.latitude, body.longitude)
        auditoria.registrar(cur, ctx.id_usuario, "unidade", id_unidade, "localizacao",
                            antes={"latitude": antes[0], "longitude": antes[1]} if antes else None,
                            depois=body.model_dump())
        return _com_link(cur, id_unidade, servico.config(cur)) | {
            "message": "Localização da loja gravada."}


@router.post("/token")
def trocar_token(ctx: Contexto = Depends(_CONFIGURAR)) -> dict:
    """Gera outro segredo para o QR. ⚠️ Os QR já impressos deixam de valer."""
    with get_cursor() as cur:
        id_unidade = _unidade(cur, ctx)
        servico.novo_token(cur)
        auditoria.registrar(cur, ctx.id_usuario, "fidelidade_config", 1, "trocar_token")
        return _com_link(cur, id_unidade, servico.config(cur)) | {
            "message": "QR code trocado. Imprima os novos — os antigos não valem mais."}


@router.get("/qrcodes.pdf")
def qrcodes(quantidade: int = Query(1, ge=1, le=200),
            tamanho: str = Query("M", pattern="^(P|M|G)$"),
            titulo: str = Query("Faça seu check-in", max_length=60),
            chamada: str | None = Query(None, max_length=120),
            extra: str | None = Query(None, max_length=200),
            numerar: bool = False,
            primeira_mesa: int = Query(1, ge=1, le=999),
            ctx: Contexto = Depends(_CONFIGURAR)) -> Response:
    """Os QR codes de check-in desta loja, em A4, para recortar."""
    with get_cursor() as cur:
        id_unidade = _unidade(cur, ctx)
        cfg = servico.config(cur)
        cur.execute("SELECT nome_fantasia, razao_social FROM empresa WHERE id = 1")
        e = cur.fetchone() or {}
        cur.execute("SELECT coalesce(apelido, nome) AS nome FROM unidades WHERE id = %s",
                    (id_unidade,))
        loja = (cur.fetchone() or {}).get("nome")
    casa = e.get("nome_fantasia") or e.get("razao_social") or "Nossa casa"
    if loja:
        casa = f"{casa} · {loja}"
    pdf = fidelidade_qr.gerar(
        link=servico.link_do_qr(cfg, id_unidade),
        quantidade=quantidade, tamanho=tamanho, titulo=titulo.strip() or "Faça seu check-in",
        chamada=(chamada if chamada is not None
                 else f"A cada {cfg['visitas']} visitas: {cfg['premio']}").strip(),
        extra=(extra or "").strip(), casa=casa, numerar=numerar, primeira_mesa=primeira_mesa,
    )
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition":
                             f'attachment; filename="qrcodes-fidelidade-{relogio.hoje_da_casa():%Y%m%d}.pdf"'})


@router.get("/premios")
def listar_premios(resposta: Response,
                   status: str | None = Query(None, pattern="^(DISPONIVEL|USADO|VENCIDO|SEM_DOCUMENTO)$"),
                   busca: str | None = Query(None, max_length=120),
                   limite: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0),
                   ctx: Contexto = Depends(_OPERAR)) -> list[dict]:
    """Os prêmios ganhos, da rede — o cliente pode buscar o almoço em qualquer loja."""
    with get_cursor() as cur:
        _unidade(cur, ctx)
        sql, params = servico.consulta_premios(status, busca)
        linhas = pagina(cur, sql, params, limite=limite, offset=offset, resposta=resposta)
    hoje = agora_da_casa().date()
    return [servico.linha_do_premio(x, hoje) for x in linhas]


@router.post("/premios/entregar")
def entregar(body: EntregaPremio, ctx: Contexto = Depends(_OPERAR)) -> dict:
    with get_cursor() as cur:
        id_unidade = _unidade(cur, ctx)
        r = servico.entregar(cur, id_unidade, body.codigo, ctx.id_usuario)
        auditoria.registrar(cur, ctx.id_usuario, "fidelidade_premio", r["id"], "entregar",
                            depois={"codigo": body.codigo.upper(), "loja": id_unidade})
    return r | {"message": f"Prêmio entregue a {r['cliente']}: {r['premio']}."
                           + (" O check-in de hoje foi retirado — a visita do prêmio não conta "
                              "carimbo." if r["carimbo_retirado"] else "")
                           # 147: o que falta — o documento com o que foi servido.
                           + f" Lance o que foi servido em Vendas com o motivo Prêmio e o "
                             f"código {body.codigo.strip().upper()}."}


# ---------------------------------------------------------------- código do caixa (097)
# 🔑 **Pedido do dono (27/09/2026):** *"na tela do nosso sistema vão aparecer os códigos e
# clientes … o usuário pode informar a quantidade de selos que o cliente recebeu nesta
# visita, por padrão 1."* `fidelidade.operar`, a mesma chave de entregar prêmio: é o caixa.

@router.get("/codigos")
def codigos_do_caixa(ctx: Contexto = Depends(_OPERAR)) -> dict:
    """Os pedidos que aguardam código nesta loja (com o código) e os confirmados hoje."""
    with get_cursor() as cur:
        id_unidade = _unidade(cur, ctx)
        cfg = servico.config(cur)
        return servico.pedidos_do_caixa(cur, id_unidade) | {
            "metodo": cfg["metodo"], "ligada": servico.ligada(cur, id_unidade)}


@router.put("/codigos/{id_pedido}")
def selos_do_pedido(id_pedido: int, body: SelosDoPedido,
                    ctx: Contexto = Depends(_OPERAR)) -> dict:
    with get_cursor() as cur:
        id_unidade = _unidade(cur, ctx)
        servico.definir_selos(cur, id_unidade, id_pedido, body.selos, ctx.id_usuario)
        auditoria.registrar(cur, ctx.id_usuario, "fidelidade_pedido", id_pedido, "selos",
                            depois={"selos": body.selos})
    return {"message": f"Esta visita vale {body.selos} selo(s)."}


@router.delete("/codigos/{id_pedido}")
def cancelar_codigo(id_pedido: int, ctx: Contexto = Depends(_OPERAR)) -> dict:
    with get_cursor() as cur:
        id_unidade = _unidade(cur, ctx)
        servico.cancelar_pedido(cur, id_unidade, id_pedido, ctx.id_usuario)
        auditoria.registrar(cur, ctx.id_usuario, "fidelidade_pedido", id_pedido, "cancelar")
    return {"message": "Pedido de código cancelado."}


# ---------------------------------------------------------------- o painel (098)
# 🔑 **Pedido do dono (27/09/2026):** *"uma tela para verificar os selos, os resgates, a
# validade, ajustar o vencimento, dar selos, visualizar tudo que diz respeito ao plano de
# fidelidade em uma só tela."*
# ⚠️ **Ver é do caixa (`operar`); mexer é da gerência (`configurar`)**: dar selo, tirar selo
# e esticar validade é dar benefício de graça.

def _lojas_do_painel(cur, ctx: Contexto, lojas: str | None) -> list[int] | None:
    """Sem escolha = a rede inteira para quem enxerga todas (o de sempre); quem só enxerga algumas lojas vê só as
    dele — o painel não pode somar loja que a pessoa não consulta."""
    if not lojas or lojas == "todas":
        return None if ctx.todas_unidades else lojas_da_consulta(cur, ctx, "todas")
    return lojas_da_consulta(cur, ctx, lojas)


@router.get("/painel/graficos")
def graficos_do_programa(meses: int = Query(6, ge=1, le=24), dias: int = Query(14, ge=7, le=90),
                         lojas: str | None = Query(None, max_length=200),
                         ctx: Contexto = Depends(_OPERAR)) -> dict:
    """Check-ins por mês e por dia, e quem mais vem (30 dias e sempre). Pedido do dono,
    04/11/2026 — as contas estão em `services/fidelidade.graficos`.
    🔑 (09/12/2026) `lojas`: sem ele, a REDE (o programa é da rede, e o painel sempre foi assim); com ele, só essas
    lojas (`lojas_da_consulta` confere o acesso; "todas" = as que a pessoa enxerga)."""
    with get_cursor() as cur:
        _unidade(cur, ctx)
        return servico.graficos(cur, meses, dias, lojas=_lojas_do_painel(cur, ctx, lojas))


@router.get("/painel/resumo")
def resumo_do_programa(lojas: str | None = Query(None, max_length=200),
                       ctx: Contexto = Depends(_OPERAR)) -> dict:
    with get_cursor() as cur:
        _unidade(cur, ctx)
        cfg = servico.config(cur)
        return servico.resumo(cur, _lojas_do_painel(cur, ctx, lojas)) | {"visitas_por_premio": cfg["visitas"],
                                      "premio": cfg["premio"], "metodo": cfg["metodo"]}


@router.get("/clientes")
def buscar_clientes(busca: str = Query(..., min_length=2, max_length=80),
                    ctx: Contexto = Depends(_CONFIGURAR)) -> list[dict]:
    """🔑 (08/12/2026, pedido do dono: "poder adicionar selos de fidelidade para qualquer usuário, não somente
    participantes") Qualquer cliente do cadastro, participe ou não, para abrir a ficha e dar selos."""
    termo = busca.strip()
    digitos = "".join(c for c in termo if c.isdigit())
    with get_cursor() as cur:
        _unidade(cur, ctx)
        cur.execute(
            """SELECT c.id, c.nome, c.telefone,
                      EXISTS (SELECT 1 FROM fidelidade_checkins f WHERE f.id_cliente = c.id) AS participa
                 FROM reserva_clientes c
                WHERE c.nome ILIKE %s OR (%s <> '' AND c.telefone LIKE %s)
                ORDER BY c.nome LIMIT 20""",
            (f"%{termo}%", digitos, f"%{digitos}%"))
        return [dict(r) for r in cur.fetchall()]


@router.get("/participantes")
def participantes(resposta: Response,
                  busca: str | None = Query(None, max_length=120),
                  filtro: str | None = Query(None, pattern="^(com_premio|vencendo|vencidos)$"),
                  limite: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0),
                  ctx: Contexto = Depends(_OPERAR)) -> list[dict]:
    """Quem participa do programa (tem selo ou prêmio), da rede inteira."""
    with get_cursor() as cur:
        _unidade(cur, ctx)
        sql, params = servico.consulta_participantes(busca, filtro)
        linhas = pagina(cur, sql, params, limite=limite, offset=offset, resposta=resposta)
    for x in linhas:
        for campo in ("ultima_visita", "proximo_vencimento"):
            x[campo] = x[campo].isoformat() if x[campo] else None
    return linhas


@router.get("/participantes/{id_cliente}")
def ficha_do_participante(id_cliente: int, ctx: Contexto = Depends(_OPERAR)) -> dict:
    with get_cursor() as cur:
        _unidade(cur, ctx)
        return servico.ficha(cur, id_cliente)


@router.post("/participantes/{id_cliente}/selos")
def dar_selos(id_cliente: int, body: DarSelos, ctx: Contexto = Depends(_CONFIGURAR)) -> dict:
    with get_cursor() as cur:
        id_unidade = _unidade(cur, ctx)
        premios = servico.dar_selos(cur, id_unidade, id_cliente, body.selos, body.motivo,
                                    ctx.id_usuario)
        auditoria.registrar(cur, ctx.id_usuario, "fidelidade_cliente", id_cliente, "dar_selos",
                            depois={"selos": body.selos, "motivo": body.motivo,
                                    "premios": [p["codigo"] for p in premios]},
                            id_unidade=id_unidade)
        ficha = servico.ficha(cur, id_cliente)
    frase = f"{body.selos} selo(s) lançado(s)."
    if premios:
        frase += f" O cartão completou: {len(premios)} prêmio(s) — vale(m) a partir de amanhã."
    return ficha | {"message": frase}


@router.delete("/selos/{id_checkin}")
def retirar_selos(id_checkin: int, ctx: Contexto = Depends(_CONFIGURAR)) -> dict:
    with get_cursor() as cur:
        _unidade(cur, ctx)
        v = servico.retirar_selo(cur, id_checkin)
        auditoria.registrar(cur, ctx.id_usuario, "fidelidade_cliente", v["id_cliente"],
                            "retirar_selos",
                            antes={"id": id_checkin, "data": str(v["data"]), "selos": v["selos"],
                                   "origem": v["origem"]})
        ficha = servico.ficha(cur, v["id_cliente"])
    return ficha | {"message": f"{v['selos']} selo(s) retirado(s)."}


@router.put("/premios/{id_premio}/vencimento")
def ajustar_vencimento(id_premio: int, body: NovoVencimento,
                       ctx: Contexto = Depends(_CONFIGURAR)) -> dict:
    with get_cursor() as cur:
        _unidade(cur, ctx)
        r = servico.ajustar_vencimento(cur, id_premio, body.vence_em)
        auditoria.registrar(cur, ctx.id_usuario, "fidelidade_premio", id_premio, "vencimento",
                            antes={"vence_em": r["antes"]}, depois={"vence_em": r["depois"]})
    return r | {"message": f"Prêmio {r['codigo']} passa a vencer em "
                           f"{body.vence_em:%d/%m/%Y}."}
