"""WhatsApp — a aba da loja (números e a conexão de cada um, avisos, teste, histórico) e o
webhook da Meta.

🔑 **Pedido do dono (28/09/2026):** *"tudo configurável, numa aba nova dentro da loja: a loja
faz toda a validação com a Meta e só informa como vamos usar."* A regra está em
`services/whatsapp.py`; o estudo em `docs/whatsapp-estudo.md`.

⚠️ **`admin.unidades`**, a chave da tela de Lojas: é configuração da loja, e guarda o token
dela. O token e o segredo nunca voltam na resposta.
"""

import secrets

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, Response

import auditoria
from config import API_URL_PUBLICA
from database import get_cursor
from models.whatsapp import ConfigWhatsapp, NotificacoesLoja, ReenvioWhatsapp, TesteWhatsapp
from paginacao import pagina
from seguranca import Contexto, requer_permissao
from services import notificacoes_loja
from services import whatsapp as servico

router = APIRouter(prefix="/unidades/{id_unidade}/whatsapp", tags=["WhatsApp"])
publico = APIRouter(prefix="/publico/whatsapp", tags=["WhatsApp"])
_ADMIN = requer_permissao("admin.unidades")


def _loja(cur, ctx: Contexto, id_unidade: int) -> None:
    cur.execute("SELECT 1 FROM unidades WHERE id = %s", (id_unidade,))
    if not cur.fetchone():
        raise HTTPException(status_code=404, detail="Loja não encontrada.")
    if not ctx.ve_unidade(id_unidade):
        raise HTTPException(status_code=403, detail="Sem acesso a esta loja.")


@router.get("")
def obter(id_unidade: int, ctx: Contexto = Depends(_ADMIN)) -> dict:
    with get_cursor() as cur:
        _loja(cur, ctx, id_unidade)
        return servico.configuracao(cur, id_unidade, API_URL_PUBLICA)


@router.put("")
def salvar(id_unidade: int, body: ConfigWhatsapp, ctx: Contexto = Depends(_ADMIN)) -> dict:
    with get_cursor() as cur:
        _loja(cur, ctx, id_unidade)
        servico.salvar(cur, id_unidade, body)
        # ⚠️ Nada de segredo na auditoria: só se foi trocado.
        auditoria.registrar(
            cur, ctx.id_usuario, "whatsapp", id_unidade, "configurar",
            depois={"numeros": None if body.numeros is None else [
                        {"numero": n.numero, "conectado": n.conectado, "modo": n.modo,
                         "phone_number_id": n.phone_number_id,
                         "conta_do_principal": n.conta_do_principal,
                         "token_trocado": bool((n.token or "").strip()),
                         "segredo_trocado": bool((n.app_secret or "").strip())}
                        for n in body.numeros],
                    "avisos": {a.evento: a.ativo for a in body.avisos},
                    **({"avisos_de": body.avisos_de} if "avisos_de" in body.model_fields_set else {})},
            id_unidade=id_unidade)
        return servico.configuracao(cur, id_unidade, API_URL_PUBLICA) | {
            "message": "WhatsApp da loja gravado."}


@router.post("/teste")
def testar(id_unidade: int, body: TesteWhatsapp, ctx: Contexto = Depends(_ADMIN)) -> dict:
    """Uma mensagem de exemplo do aviso escolhido, para o número informado.

    ⚠️ Sai pela FILA como qualquer outra — é o que prova o caminho inteiro, pelo número que o
    aviso usaria (146). Precisa de um número conectado; o aviso em si não precisa estar ligado.
    """
    if body.evento not in servico.EVENTOS:
        raise HTTPException(status_code=400, detail="Aviso desconhecido.")
    exemplo = {"nome": "Cliente", "casa": "", "data": "31/12", "hora": "12:00", "pessoas": 2,
               "premio": "Um almoço grátis", "vence": "31/12/2026", "codigo": "TESTE1",
               "numero": "123", "retirada/entrega": "retirada na loja", "quando": "31/12 às 12:00",
               "total": "50,00", "loja": "", "quantidade": "3"}
    with get_cursor() as cur:
        _loja(cur, ctx, id_unidade)
        exemplo["casa"] = servico._casa(cur, id_unidade)
        exemplo["loja"] = notificacoes_loja._loja(cur, id_unidade)
        variaveis = [exemplo[v] for v in servico.EVENTOS[body.evento]["variaveis"]]
        # 185: as notificações da loja têm um modelo por tipo; o teste usa o do "abaixo do mínimo".
        proprio = notificacoes_loja.MODELOS["estoque.minimo"] if body.evento == notificacoes_loja.EVENTO else None
        ok = servico.enfileirar(cur, id_unidade, body.evento, f"teste:{secrets.token_hex(4)}",
                                body.telefone, variaveis, nome="Teste", ignorar_aviso=True,
                                modelo=proprio["modelo"] if proprio else None,
                                texto=notificacoes_loja.montar("estoque.minimo", variaveis) if proprio else None)
        if not ok:
            raise HTTPException(
                status_code=400,
                detail="Não entrou na fila: conecte um número da loja e confira o telefone (com DDD).")
    enviados = servico.processar_fila()
    return {"message": "Mensagem de teste enviada para a fila"
                       + (" e processada — veja o histórico." if enviados else ".")}


@router.get("/notificacoes")
def notificacoes(id_unidade: int, ctx: Contexto = Depends(_ADMIN)) -> dict:
    """184: as notificações para o WhatsApp da LOJA — quais avisos e para quais telefones."""
    with get_cursor() as cur:
        _loja(cur, ctx, id_unidade)
        return notificacoes_loja.configuracao(cur, id_unidade)


@router.put("/notificacoes")
def salvar_notificacoes(id_unidade: int, body: NotificacoesLoja, ctx: Contexto = Depends(_ADMIN)) -> dict:
    with get_cursor() as cur:
        _loja(cur, ctx, id_unidade)
        cfg = notificacoes_loja.salvar(cur, id_unidade, body.telefones, body.tipos, ctx.id_usuario, body.destinos,
                                       body.emails, body.destinos_email, body.horarios, body.nomes)
        auditoria.registrar(cur, ctx.id_usuario, "whatsapp", id_unidade, "notificacoes_da_loja",
                            depois={"telefones": cfg["telefones"], "tipos": cfg["tipos"],
                                    "destinos": cfg["destinos"], "emails": cfg["emails"],
                                    "destinos_email": cfg["destinos_email"], "horarios": cfg["horarios"], "nomes": cfg["nomes"]},
                            id_unidade=id_unidade)
        return cfg | {"message": "Notificações da loja gravadas."}


@router.get("/mensagens")
def mensagens(id_unidade: int, resposta: Response,
              status: str | None = Query(None, max_length=12),
              limite: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0),
              ctx: Contexto = Depends(_ADMIN)) -> list[dict]:
    """O histórico: para quem, qual aviso, quando e o que aconteceu com cada mensagem."""
    with get_cursor() as cur:
        _loja(cur, ctx, id_unidade)
        linhas = pagina(
            cur,
            """SELECT m.id, m.evento, m.telefone, m.nome, m.texto, m.status, m.agendada_para,
                      m.enviada_em, m.erro, m.tentativas, m.resposta, m.respondida_em,
                      m.criada_em, m.id_reserva, m.id_whatsapp,
                      w.rotulo AS whatsapp_rotulo, w.numero AS whatsapp_numero
                 FROM whatsapp_mensagens m
                 LEFT JOIN unidade_whatsapps w ON w.id = m.id_whatsapp
                WHERE m.id_unidade = %s AND (%s::text IS NULL OR m.status = %s)
                ORDER BY m.criada_em DESC, m.id DESC""",
            (id_unidade, status, status), limite=limite, offset=offset, resposta=resposta)
    for x in linhas:
        for campo in ("agendada_para", "enviada_em", "respondida_em", "criada_em"):
            x[campo] = x[campo].isoformat() if x[campo] else None
        x["aviso"] = servico.EVENTOS.get(x["evento"], {}).get("nome", "Resposta ao cliente")
    return linhas


@router.get("/emails")
def emails(id_unidade: int, resposta: Response,
           status: str | None = Query(None, pattern="^(FILA|ENVIANDO|ENVIADO|SIMULADO|FALHOU)$"),
           limite: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0),
           ctx: Contexto = Depends(_ADMIN)) -> list[dict]:
    """🔑 201 (09/12/2026): os e-mails das notificações da loja — para quem, qual aviso e o que aconteceu."""
    with get_cursor() as cur:
        _loja(cur, ctx, id_unidade)
        linhas = pagina(
            cur,
            """SELECT id, tipo, para, assunto, texto, status, tentativas, erro, criada_em, enviada_em
                 FROM notificacao_emails
                WHERE id_unidade = %s AND (%s::text IS NULL OR status = %s)
                ORDER BY criada_em DESC, id DESC""",
            (id_unidade, status, status), limite=limite, offset=offset, resposta=resposta)
    for x in linhas:
        for campo in ("criada_em", "enviada_em"):
            x[campo] = x[campo].isoformat() if x[campo] else None
        x["aviso"] = notificacoes_loja.TIPOS.get(x["tipo"], x["tipo"])
    return linhas


@router.get("/recebidas")
def recebidas(id_unidade: int, resposta: Response,
              limite: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0),
              ctx: Contexto = Depends(_ADMIN)) -> list[dict]:
    """🔑 200 (08/12/2026): o que os clientes escreveram no número de avisos, com o nome quando há cadastro."""
    with get_cursor() as cur:
        _loja(cur, ctx, id_unidade)
        linhas = pagina(
            cur,
            # ⚠️ (10/12/2026) Pela chave DDD + 8 finais (`servico.chave_do_fone`): o WhatsApp entrega o número
            # sem o nono dígito, e o `LIKE` no número inteiro deixava o cliente cadastrado sem nome.
            f"""SELECT r.id, r.telefone, r.tipo, r.texto, r.recebida_em,
                      (SELECT c.nome FROM reserva_clientes c
                        WHERE {servico.CHAVE_FONE_SQL.format(c="c.telefone")}
                              = {servico.CHAVE_FONE_SQL.format(c="f.nacional")}
                        ORDER BY (c.telefone = f.nacional) DESC, length(c.telefone) DESC LIMIT 1) AS nome,
                      w.rotulo AS whatsapp_rotulo, w.numero AS whatsapp_numero
                 FROM whatsapp_recebidas r
                 CROSS JOIN LATERAL (SELECT CASE WHEN length(r.telefone) IN (12, 13) AND left(r.telefone, 2) = '55'
                                                 THEN substr(r.telefone, 3) ELSE r.telefone END AS nacional) f
                 LEFT JOIN unidade_whatsapps w ON w.id = r.id_whatsapp
                WHERE r.id_unidade = %s
                ORDER BY r.recebida_em DESC, r.id DESC""",
            (id_unidade,), limite=limite, offset=offset, resposta=resposta)
    for x in linhas:
        x["recebida_em"] = x["recebida_em"].isoformat()
    return linhas


@router.post("/mensagens/{id_mensagem}/reenviar")
def reenviar(id_unidade: int, id_mensagem: int, body: ReenvioWhatsapp | None = None,
             ctx: Contexto = Depends(_ADMIN)) -> dict:
    """Devolve à fila uma mensagem simulada ou que falhou e já processa a fila (regra no serviço)."""
    with get_cursor() as cur:
        _loja(cur, ctx, id_unidade)
        r = servico.reenviar(cur, id_unidade, id_mensagem, body.id_whatsapp if body else None)
        auditoria.registrar(cur, ctx.id_usuario, "whatsapp_mensagem", id_mensagem, "reenviar",
                            antes={"status": r["status_anterior"]},
                            depois={"status": "FILA", "id_whatsapp": r["id_whatsapp"]}, id_unidade=id_unidade)
    servico.processar_fila()
    return {"message": "Mensagem reenviada — confira a situação no histórico."}


# ---------------------------------------------------------------- o webhook da Meta
@publico.get("/webhook")
def verificar(request: Request) -> Response:
    """A Meta confere o endereço: devolve o `hub.challenge` se o token for de alguma loja."""
    q = request.query_params
    with get_cursor() as cur:
        ok = q.get("hub.mode") == "subscribe" and servico.verificar_webhook(
            cur, q.get("hub.verify_token"))
    if not ok:
        raise HTTPException(status_code=403, detail="Token de verificação não confere.")
    return Response(q.get("hub.challenge") or "", media_type="text/plain")


@publico.post("/webhook")
async def receber(request: Request, tarefas: BackgroundTasks) -> dict:
    """Estados das mensagens e respostas dos clientes. ⚠️ Assinatura conferida no serviço.

    🔑 151: as respostas do assistente saem DEPOIS do 200 (a Meta quer resposta rápida), sem
    esperar os 30 s do laço — é uma conversa, e quem escreveu está olhando o celular.
    """
    corpo = await request.body()
    with get_cursor() as cur:
        feito = servico.receber(cur, corpo, request.headers.get("X-Hub-Signature-256"))
    from services import assistente, assistente_acoes, assistente_conversa
    # 154: primeiro o que foi CONFIRMADO no botão é lançado; 152: depois o Claude responde as
    # perguntas guardadas; por fim a fila sai.
    tarefas.add_task(assistente_acoes.processar_confirmadas)
    tarefas.add_task(assistente_conversa.processar_pendentes)
    tarefas.add_task(assistente.processar_fila)
    return feito
