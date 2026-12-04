"""O assistente pelo WhatsApp (etapa 1, migração 151): o número da casa e o vínculo do PRÓPRIO
telefone.

🔑 **Pedido do dono (06/11/2026):** *"no meu usuário vou vincular o meu número de telefone…"*, e
*"este número poderia ser compartilhado entre lojas"* — por isso o número é UM, da casa, e se
configura em Integrações (`admin.integracoes`), não na loja. A regra está em
`services/assistente.py`; o estudo em `docs/assistente-whatsapp-estudo.md`.

⚠️ **Cada um mexe só no próprio vínculo**: o `id_usuario` vem do login, nunca da requisição.
Quem perde a permissão ou é desativado deixa de ser atendido na hora — o webhook confere as
duas coisas a cada mensagem.
"""

from fastapi import APIRouter, Depends, Query, Response

import auditoria
from config import API_URL_PUBLICA
from database import get_cursor
from paginacao import pagina
from models.assistente import AvisosPessoa, BomDiaPessoa, ConfigAssistente
from seguranca import Contexto, requer_permissao
from services import assistente as servico

router = APIRouter(prefix="/assistente", tags=["assistente"])
_PODE = requer_permissao(servico.PERMISSAO)
_CONFIGURAR = requer_permissao("admin.integracoes")


# ---------------------------------------------------------------- o número (Integrações)
@router.get("/config")
def ver_config(ctx: Contexto = Depends(_CONFIGURAR)) -> dict:
    with get_cursor() as cur:
        return servico.configuracao(cur, API_URL_PUBLICA)


@router.put("/config")
def salvar_config(body: ConfigAssistente, ctx: Contexto = Depends(_CONFIGURAR)) -> dict:
    with get_cursor() as cur:
        servico.salvar(cur, body)
        # ⚠️ Nada de segredo na auditoria: só se foi trocado.
        auditoria.registrar(cur, ctx.id_usuario, "integracao", servico.SERVICO, "configurar",
                            depois={"ativa": body.ativa, "modo": body.modo, "numero": body.numero,
                                    "phone_number_id": body.phone_number_id,
                                    "token_trocado": bool((body.token or "").strip()),
                                    "segredo_trocado": bool((body.app_secret or "").strip()),
                                    "modelo": body.modelo, "limite_diario": body.limite_diario,
                                    "transcricao_provedor": body.transcricao_provedor,
                                    "bom_dia_ligado": body.bom_dia_ligado,
                                    "bom_dia_hora": body.bom_dia_hora,
                                    "id_whatsapp_loja": body.id_whatsapp_loja,
                                    "equipe_reserva_ligado": body.equipe_reserva_ligado,
                                    "equipe_pedido_ligado": body.equipe_pedido_ligado,
                                    "transcricao_chave_trocada": bool(
                                        (body.transcricao_chave or "").strip())})
        return servico.configuracao(cur, API_URL_PUBLICA) | {"message": "Assistente gravado."}


@router.get("/mensagens")
def mensagens(resposta: Response, status: str | None = Query(None, max_length=12),
              limite: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0),
              ctx: Contexto = Depends(_CONFIGURAR)) -> list[dict]:
    """O que o assistente ENVIOU (respostas, avisos à equipe, bom dia) — 04/12/2026, para a tela única de WhatsApp
    (pedido do dono: "verificar os logs de envio, tudo em um único lugar"). O texto vai cortado: é para conferir o
    envio, não para ler a conversa."""
    with get_cursor() as cur:
        linhas = pagina(
            cur,
            """SELECT m.id, m.telefone, left(m.texto, 300) AS texto, m.status, m.agendada_para, m.enviada_em,
                      m.erro, m.tentativas, m.criada_em, u.nome AS usuario
                 FROM assistente_mensagens m LEFT JOIN usuarios u ON u.id = m.id_usuario
                WHERE (%s::text IS NULL OR m.status = %s)
                ORDER BY m.criada_em DESC, m.id DESC""",
            (status, status), limite=limite, offset=offset, resposta=resposta)
    for x in linhas:
        for campo in ("agendada_para", "enviada_em", "criada_em"):
            x[campo] = x[campo].isoformat() if x[campo] else None
    return linhas


# ---------------------------------------------------------------- o vínculo (Perfil)
@router.get("/vinculo")
def obter(ctx: Contexto = Depends(_PODE)) -> dict:
    with get_cursor() as cur:
        return servico.estado(cur, ctx)


@router.post("/vinculo/codigo")
def gerar_codigo(ctx: Contexto = Depends(_PODE)) -> dict:
    """Um código para mandar do próprio WhatsApp ao número do assistente (15 minutos)."""
    with get_cursor() as cur:
        return servico.gerar_codigo(cur, ctx) | {
            "message": "Código gerado: mande-o pelo seu WhatsApp em até 15 minutos."}


@router.put("/vinculo/bom-dia")
def bom_dia(body: BomDiaPessoa, ctx: Contexto = Depends(_PODE)) -> dict:
    """155: a pessoa escolhe receber (ou não) o bom dia com as pendências."""
    with get_cursor() as cur:
        servico.definir_bom_dia(cur, ctx, body.ligado)
        return servico.estado(cur, ctx) | {
            "message": "Bom dia ligado." if body.ligado else "Bom dia desligado."}


@router.put("/vinculo/avisos")
def avisos(body: AvisosPessoa, ctx: Contexto = Depends(_PODE)) -> dict:
    """164: a pessoa escolhe receber a reserva nova e o pedido novo, com Confirmar / Recusar."""
    with get_cursor() as cur:
        servico.definir_avisos(cur, ctx, body.reserva, body.pedido)
        return servico.estado(cur, ctx) | {"message": "Avisos da loja gravados."}


@router.delete("/vinculo")
def desvincular(ctx: Contexto = Depends(_PODE)) -> dict:
    with get_cursor() as cur:
        servico.desvincular(cur, ctx)
        return servico.estado(cur, ctx) | {"message": "WhatsApp desligado do seu usuário."}
