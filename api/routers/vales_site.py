"""Vales vendidos pelo site (173). Ver `services/vales_site.py`.

Dois routers neste arquivo:
- `router` (`/vales/site`, com login): o liga/desliga e o recado (`vales.site`). A chave Pix é da loja (189).
- `publico` (`/publico/{loja}/vales`, SEM login): a vitrine, a compra, o Pix e o comprovante.

⚠️ **As rotas públicas seguem as regras de `routers/publico.py`:** loja no caminho, nada de id interno,
telefone no corpo, e toda porta que grava ou consulta por telefone conta tentativas (`marcar_tentativa`).
"""

from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile

import arquivos
import auditoria
from database import get_cursor
from models.vales import ClienteDosVales, ValeDoSite, ValeSiteConfig
from routers.publico import _casa_aberta, _cliente_do_pedido, _de_onde_veio
from routers.reservas import _unidade
from seguranca import Contexto, requer_permissao
from services import fidelidade_qr, notificacoes_loja, pix, vales
from services import reserva_clientes as clientes
from services import vales_site as servico

router = APIRouter(prefix="/vales/site", tags=["Vales"])
_CONFIGURAR = requer_permissao("vales.site")


def _resumo(c: dict) -> dict:
    """Para a auditoria. 🔑 189: a troca da CHAVE fica na auditoria da loja (é lá que ela se grava)."""
    return {k: c.get(k) for k in ("ligado", "instrucoes")}


@router.get("")
def obter_config(ctx: Contexto = Depends(_CONFIGURAR)) -> dict:
    with get_cursor() as cur:
        id_unidade = _unidade(cur, ctx)
        c = servico.config(cur, id_unidade)
        return {**c, "tipos": pix.TIPOS, "id_unidade": id_unidade,
                "modelos": [{"id": m["id"], "nome": m["nome"], "no_site": m["no_site"],
                             "pronto": m["ativo"] and not servico.emissao.falta_no_modelo(m)}
                            for m in vales.listar(cur, id_unidade)]}


@router.put("")
def gravar_config(body: ValeSiteConfig, ctx: Contexto = Depends(_CONFIGURAR)) -> dict:
    with get_cursor() as cur:
        id_unidade = _unidade(cur, ctx)
        antes = servico.config(cur, id_unidade)
        depois = servico.gravar_config(cur, id_unidade, body.model_dump(), ctx.id_usuario)
        auditoria.registrar(cur, ctx.id_usuario, "vale_site", id_unidade, "configurar",
                            antes=_resumo(antes), depois=_resumo(depois), id_unidade=id_unidade)
        return {**depois, "message": "Venda pelo site gravada."}


# ============================== o site do cliente (sem login) ==============================

publico = APIRouter(prefix="/publico", tags=["site do cliente"])

# 8 MB na foto (print de celular grande) e o limite de sempre no PDF.
_LIMITE_FOTO = 8 * 1024 * 1024


@publico.get("/{id_unidade}/vales")
def vitrine(id_unidade: int) -> dict:
    """Os vales à venda e as instruções. Desligado: `ligado: false` (e o site esconde o botão)."""
    with get_cursor() as cur:
        _casa_aberta(cur, id_unidade)
        return servico.vitrine(cur, id_unidade)


@publico.post("/{id_unidade}/vales", status_code=201)
def comprar(id_unidade: int, corpo: ValeDoSite, pedido: Request) -> dict:
    """O cliente monta o vale. Devolve a compra com o Pix (copia e cola) para pagar."""
    with get_cursor() as cur:
        _casa_aberta(cur, id_unidade)
        cliente = _cliente_do_pedido(cur, id_unidade, corpo.telefone, corpo.nome, pedido)
        v, novo = servico.comprar(cur, id_unidade, cliente, corpo.model_dump())
        if novo:
            auditoria.registrar(cur, None, "vale", v["id"], "pedir_pelo_site",
                                depois={"modelo": v["modelo"], "valor": float(v["valor"])},
                                id_unidade=id_unidade)
            # 🔑 (08/12/2026, pedido do dono) O WhatsApp da LOJA, se ela marcou "vale pedido pelo site" em
            # Notificações da loja. Na mesma transação; o aviso que falha não desfaz a compra (`avisar` nunca levanta).
            notificacoes_loja.avisar(
                cur, id_unidade, "vale_pedido",
                [notificacoes_loja.loja(cur, id_unidade), v["comprador"] or "cliente",
                 servico.emissao.em_reais(servico.cobrar(v))[3:]], str(v["id"]))
        return servico.para_o_site(cur, v)


@publico.post("/{id_unidade}/vales/meus")
def meus_vales(id_unidade: int, corpo: ClienteDosVales, pedido: Request) -> dict:
    """As compras de quem se identificou. Telefone sem cadastro: lista vazia, não 404."""
    with get_cursor() as cur:
        _casa_aberta(cur, id_unidade)
        clientes.marcar_tentativa(cur, id_unidade, _de_onde_veio(pedido))
        fone = clientes.telefone_valido(corpo.telefone)
        cliente = clientes.conferir(cur, id_unidade, fone, corpo.nome)
        if not cliente:
            return {"vales": []}
        return {"vales": servico.meus(cur, id_unidade, fone)}


@publico.get("/{id_unidade}/vales/compra/{token}")
def acompanhar(id_unidade: int, token: str, resposta: Response) -> dict:
    """A situação da compra. ⚠️ Sem o código: o vale pronto chega pela loja."""
    with get_cursor() as cur:
        _casa_aberta(cur, id_unidade)
        v = servico.por_token(cur, id_unidade, token)
        resposta.headers["Cache-Control"] = "no-store"
        return servico.para_o_site(cur, v)


@publico.get("/{id_unidade}/vales/compra/{token}/pix.png")
def qr_do_pix(id_unidade: int, token: str) -> Response:
    """O QR do Pix com o valor, para pagar com a câmera do app do banco."""
    with get_cursor() as cur:
        _casa_aberta(cur, id_unidade)
        codigo = servico.copia_e_cola(cur, servico.por_token(cur, id_unidade, token))
    return Response(fidelidade_qr.png(codigo, 480), media_type="image/png",
                    headers={"Cache-Control": "no-store"})


@publico.post("/{id_unidade}/vales/compra/{token}/comprovante")
async def enviar_comprovante(id_unidade: int, token: str, pedido: Request,
                             arquivo: UploadFile = File(...)) -> dict:
    """O comprovante do Pix (foto ou PDF). Pode trocar enquanto a loja não confirmou.

    ⚠️ Lido ANTES da transação (ler o corpo demora). ⚠️ Fica guardado com nome privado: a rota
    pública `/arquivos` não o entrega (`arquivos.PRIVADOS`).
    """
    if (arquivo.content_type or "") == arquivos.PDF_TIPO:
        conteudo, tipo, extensao = await arquivos.ler_pdf(arquivo)
    else:
        conteudo, tipo, extensao = await arquivos.ler_enviada(arquivo, _LIMITE_FOTO)
    with get_cursor() as cur:
        _casa_aberta(cur, id_unidade)
        clientes.marcar_tentativa(cur, id_unidade, _de_onde_veio(pedido))
        v = servico.por_token(cur, id_unidade, token, travar=True)
        url = arquivos.gravar(cur, conteudo, tipo, extensao, arquivos.PRIVADOS[0].rstrip("-"))
        velho = servico.guardar_comprovante(cur, v, url)
        if velho:
            arquivos.remover(velho, cur)
        auditoria.registrar(cur, None, "vale", v["id"], "comprovante_pelo_site",
                            depois={"tipo": tipo, "trocou": bool(velho)}, id_unidade=id_unidade)
        return servico.para_o_site(cur, servico.por_token(cur, id_unidade, token))
