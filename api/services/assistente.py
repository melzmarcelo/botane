"""O assistente pelo WhatsApp — etapa 1: o número do assistente e o vínculo telefone ↔ usuário.

🔑 **Pedido do dono (06/11/2026):** o funcionário vincula o próprio telefone no usuário e
conversa com o sistema pelo WhatsApp (pendências, receita, lançar produção). Estudo em
`docs/assistente-whatsapp-estudo.md`. Esta etapa só reconhece quem escreve e responde um
"olá" — as consultas e gravações vêm nas próximas.

🔑 **UM número, da casa toda** (*"poderia ser compartilhado entre lojas … quando pergunto o que
tenho de pendência, poderia encontrar coisas de duas lojas"*). A conexão mora em `integracoes`
(serviço `WHATSAPP_ASSISTENTE`, `id_unidade` nulo) e se configura em Administração ▸ Notificações ▸ Assistente da equipe.
Quem decide o que a pessoa vê é o usuário dela, não o número.

Como o vínculo nasce:
1. Em Perfil, a pessoa pede um código (`gerar_codigo`). Vale 15 minutos e fica só o hash.
2. Ela manda o código do PRÓPRIO WhatsApp para o número do assistente (o link da tela já leva
   o texto pronto).
3. O webhook (o mesmo das lojas, `whatsapp.receber`, que desvia o que é do assistente) entrega a
   mensagem a `receber`: o código casa, e o `from` da Meta vira o `wa_id` do usuário. ⚠️ **É o
   `from`, nunca o que a pessoa digitou** — prova a posse e evita o nono dígito, que a Meta às
   vezes tira do celular brasileiro.

⚠️ **As respostas são texto livre**: quem escreveu primeiro foi o funcionário, e isso abre a
janela de 24 h da Meta. Vão para a fila PRÓPRIA (`assistente_mensagens`), fora do histórico das
lojas — a conversa é do funcionário, não de uma loja.
⚠️ **Modo simulado** (padrão): a resposta fica na fila como SIMULADA e não sai — o mesmo
desenho do WhatsApp das lojas e do Omie.
"""

import hashlib
import hmac
import json
import re
import secrets
from datetime import timedelta
from urllib.parse import quote

import httpx
from fastapi import HTTPException

import auditoria
from database import get_cursor
from relogio import agora_da_casa
from services import segredos

PERMISSAO = "integracao.whatsapp_assistente"
SERVICO = "WHATSAPP_ASSISTENTE"
API_VERSAO_PADRAO = "v21.0"
TENTATIVAS_MAXIMAS = 3
VALIDADE = timedelta(minutes=15)
# Sem 0/O, 1/I/L: o código é lido na tela e, no pior caso, digitado à mão.
ALFABETO = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
TAMANHO = 8
PREFIXO = "BOTANE"
_CODIGO = re.compile(r"\b[A-Z0-9]{%d}\b" % TAMANHO)


def _hash(codigo: str) -> str:
    return hashlib.sha256(codigo.upper().encode()).hexdigest()


def _digitos(v: str | None) -> str:
    return re.sub(r"\D", "", v or "")


def _wa_me(numero: str | None) -> str | None:
    d = _digitos(numero)
    if len(d) in (10, 11):
        return "55" + d
    return d if len(d) >= 12 else None


def formatar(wa_id: str | None) -> str | None:
    """"5547999105033" → "+55 (47) 99910-5033" (o que der para formatar; senão, os dígitos)."""
    d = _digitos(wa_id)
    if not d:
        return None
    if d.startswith("55") and len(d) in (12, 13):
        ddd, num = d[2:4], d[4:]
        return f"+55 ({ddd}) {num[:-4]}-{num[-4:]}"
    return "+" + d


# ---------------------------------------------------------------- a conexão (Integrações)
def conexao(cur) -> dict:
    """A conexão do número do assistente, com as credenciais decifradas. Sem linha: desligada."""
    cur.execute("""SELECT ativa, modo, credenciais, config, ultimo_status, ultima_mensagem
                     FROM integracoes WHERE servico = %s AND id_unidade IS NULL""", (SERVICO,))
    l = cur.fetchone()
    cfg = dict((l or {}).get("config") or {})
    propria = segredos.decifrar(l["credenciais"]) if l and l["credenciais"] else {}
    c = {
        "ativa": bool(l and l["ativa"]), "modo": (l or {}).get("modo") or "simulado",
        "numero": cfg.get("numero") or "", "phone_number_id": cfg.get("phone_number_id") or "",
        "waba_id": cfg.get("waba_id") or "", "api_versao": cfg.get("api_versao") or API_VERSAO_PADRAO,
        "verify_token": cfg.get("verify_token") or "",
        # 152: a conversa — o modelo do Claude e quantas perguntas por pessoa por dia.
        "modelo": (cfg.get("modelo") or "").strip(),
        "limite_diario": int(cfg.get("limite_diario") or 0),
        # ⚠️ Só para os testes (uma Anthropic falsa); ignorado fora de DEBUG.
        "url_api": cfg.get("url_api") or "",
        # 153: a transcrição do áudio (provedor openai/groq; a chave fica nas credenciais).
        "transcricao_provedor": cfg.get("transcricao_provedor") or "",
        "transcricao_modelo": cfg.get("transcricao_modelo") or "",
        # ⚠️ Só para os testes (Meta e transcrição falsas); ignorados fora de DEBUG.
        "url_meta": cfg.get("url_meta") or "",
        "url_transcricao": cfg.get("url_transcricao") or "",
        # 155: o bom dia (ver `assistente_bomdia.configuracao`).
        **{k: cfg.get(k) for k in _CHAVES_BOM_DIA},
        # 164: os avisos à equipe (ver `assistente_equipe.configuracao`).
        **{k: cfg.get(k) for k in _CHAVES_EQUIPE},
        "cred": propria,
        # ⚠️ Só o que é DESTA linha: é o que se grava de volta. Com número de loja, `cred` traz o
        # token da loja — e ele nunca pode ser copiado para cá.
        "cred_propria": propria,
        "_config": cfg,
        "id_whatsapp_loja": cfg.get("id_whatsapp_loja"),
        "compartilhado": False,
        "ultimo_status": (l or {}).get("ultimo_status"),
        "ultima_mensagem": (l or {}).get("ultima_mensagem"),
        "existe": bool(l),
    }
    # 🔑 164: o assistente pode usar um número de LOJA (decisão do dono, 25/11/2026: um número só
    # para clientes e equipe). Número, identificação e token vêm da conexão daquele número — a
    # troca de token na loja vale aqui sem redigitar. O webhook separa pela pessoa (`e_da_equipe`).
    if cfg.get("id_whatsapp_loja"):
        from services import whatsapp
        w = whatsapp._conexao(cur, int(cfg["id_whatsapp_loja"]))
        if w and w["phone_number_id"]:
            c |= {"numero": w["numero"] or "", "phone_number_id": w["phone_number_id"],
                  "waba_id": w["waba_id"] or "", "api_versao": w["api_versao"] or API_VERSAO_PADRAO,
                  "cred": propria | {k: w["cred"][k] for k in ("token", "app_secret")
                                     if w["cred"].get(k)},
                  "compartilhado": True}
        else:
            # O número da loja sumiu ou perdeu a identificação: o assistente fica sem número.
            c |= {"numero": "", "phone_number_id": ""}
    return c


def _gravar_linha(cur, ativa: bool, modo: str, config: dict, cred: dict) -> None:
    cur.execute(
        # ⚠️ O índice parcial da 012 (serviço da casa toda, id_unidade nulo) — o mesmo do SMTP.
        """INSERT INTO integracoes (id_unidade, servico, ativa, modo, credenciais, config)
           VALUES (NULL, %s, %s, %s, %s, %s)
           ON CONFLICT (servico) WHERE id_unidade IS NULL DO UPDATE
               SET ativa = EXCLUDED.ativa, modo = EXCLUDED.modo,
                   credenciais = EXCLUDED.credenciais, config = EXCLUDED.config,
                   atualizado_em = now()""",
        (SERVICO, ativa, modo, segredos.cifrar(cred) if cred else None, json.dumps(config)))


_CHAVES_BOM_DIA = ("bom_dia_ligado", "bom_dia_hora", "bom_dia_dias", "bom_dia_so_com_pendencia",
                   "bom_dia_modelo", "bom_dia_idioma")
_CHAVES_EQUIPE = ("equipe_reserva_ligado", "equipe_reserva_modelo", "equipe_pedido_ligado",
                  "equipe_pedido_modelo", "equipe_idioma")
_CHAVES_CONFIG = ("numero", "phone_number_id", "waba_id", "api_versao", "verify_token", "modelo",
                  "limite_diario", "url_api", "transcricao_provedor", "transcricao_modelo",
                  "url_meta", "url_transcricao", "id_whatsapp_loja") + _CHAVES_BOM_DIA + _CHAVES_EQUIPE


def _config_de(c: dict) -> dict:
    """O `config` como está GRAVADO (com número de loja, `c` traz o número dela — não se grava)."""
    return {k: c["_config"].get(k) for k in _CHAVES_CONFIG} | {"verify_token": c["verify_token"]}


def configuracao(cur, url_publica: str) -> dict:
    """A aba da tela. ⚠️ O token e o segredo NUNCA voltam — só "configurado"."""
    c = conexao(cur)
    if not c["verify_token"]:
        # O token de verificação do webhook nasce na primeira visita: a casa o cola na Meta.
        c["verify_token"] = secrets.token_urlsafe(18)
        _gravar_linha(cur, c["ativa"], c["modo"], _config_de(c), c["cred_propria"])
    return {
        "ativa": c["ativa"], "modo": c["modo"], "numero": c["numero"],
        "phone_number_id": c["phone_number_id"], "waba_id": c["waba_id"],
        "api_versao": c["api_versao"], "verify_token": c["verify_token"],
        "webhook_url": f"{url_publica}/publico/whatsapp/webhook",
        "token_configurado": bool(c["cred"].get("token")),
        "segredo_configurado": bool(c["cred"].get("app_secret")),
        "ultimo_status": c["ultimo_status"], "ultima_mensagem": c["ultima_mensagem"],
        # 152: a conversa. A chave da Anthropic é a da Tradução — aqui só se diz se existe.
        "modelo": c["modelo"], "modelo_padrao": _conversa().MODELO_PADRAO,
        "limite_diario": c["limite_diario"] or _conversa().LIMITE_DIARIO_PADRAO,
        "chave_anthropic": bool(_traducao_chave(cur)),
        # 153: o áudio. A chave da transcrição nunca volta — só "configurada".
        "transcricao_provedor": c["transcricao_provedor"],
        "transcricao_modelo": c["transcricao_modelo"],
        "transcricao_chave_configurada": bool(c["cred"].get("transcricao_chave")),
        "provedores_transcricao": [{"id": k, "nome": v["nome"], "modelo": v["modelo"]}
                                   for k, v in _transcricao().PROVEDORES.items()],
        # 155: o bom dia, com o texto do modelo pronto para a casa cadastrar na Meta.
        "bom_dia": _bom_dia().configuracao(c) | {
            "texto_do_modelo": _bom_dia().TEXTO_DO_MODELO,
            "botoes": [b["titulo"] for b in _bom_dia().BOTOES]},
        # 164: o número de loja que o assistente usa (nulo = número próprio) e os candidatos.
        "id_whatsapp_loja": c["id_whatsapp_loja"], "compartilhado": c["compartilhado"],
        "numeros_das_lojas": _numeros_das_lojas(cur),
        "equipe": _equipe().configuracao(c),
    }


def _numeros_das_lojas(cur) -> list[dict]:
    """Os números de loja que já têm a identificação da Meta — só esses podem servir ao assistente."""
    cur.execute("""SELECT w.id, w.rotulo, w.numero, coalesce(nullif(u.apelido, ''), u.nome) AS loja
                     FROM unidade_whatsapps w JOIN unidades u ON u.id = w.id_unidade
                    WHERE w.phone_number_id IS NOT NULL ORDER BY u.id, w.ordem, w.id""")
    return [dict(r) for r in cur.fetchall()]


def _equipe():
    from services import assistente_equipe
    return assistente_equipe


def _bom_dia():
    from services import assistente_bomdia
    return assistente_bomdia


def _transcricao():
    from services import transcricao
    return transcricao


def _conversa():
    from services import assistente_conversa
    return assistente_conversa


def _traducao_chave(cur) -> str:
    from services import traducao
    return traducao._config(cur).get("chave") or ""


def salvar(cur, body) -> None:
    """Grava a conexão. ⚠️ Token/segredo em branco = mantém o que já está."""
    c = conexao(cur)
    numero = (body.numero or "").strip()
    pnid = (body.phone_number_id or "").strip()
    cred = dict(c["cred_propria"])
    loja = None
    if body.id_whatsapp_loja:
        # 164: o número de uma loja — número, identificação e token são os DELA (não se gravam aqui).
        from services import whatsapp
        loja = whatsapp._conexao(cur, body.id_whatsapp_loja)
        if not loja or not loja["phone_number_id"]:
            raise HTTPException(status_code=422, detail=(
                "Esse número de loja ainda não tem a identificação da Meta: preencha-a na aba "
                "WhatsApp da loja antes."))
        numero, pnid = "", ""
    else:
        if numero and not _wa_me(numero):
            raise HTTPException(status_code=422, detail=f"O número “{numero}” está incompleto: use DDD e número.")
        if pnid:
            cur.execute("SELECT 1 FROM unidade_whatsapps WHERE phone_number_id = %s", (pnid,))
            if cur.fetchone():
                raise HTTPException(status_code=422, detail=(
                    f"O identificador {pnid} da Meta já é de um número de loja: para usar o mesmo "
                    "número, escolha-o em “Número de loja”, em vez de digitar."))
        if (body.token or "").strip():
            cred["token"] = body.token.strip()
        if (body.app_secret or "").strip():
            cred["app_secret"] = body.app_secret.strip()
    if (body.transcricao_chave or "").strip():
        cred["transcricao_chave"] = body.transcricao_chave.strip()
    provedor = body.transcricao_provedor or ""
    if provedor and provedor not in _transcricao().PROVEDORES:
        raise HTTPException(status_code=422, detail="Provedor de transcrição desconhecido.")
    if body.ativa and not (numero or loja):
        raise HTTPException(status_code=400, detail="Informe o número do assistente antes de ligar.")
    pronto = (loja["cred"].get("token") if loja else (pnid and cred.get("token")))
    if body.ativa and body.modo == "real" and not pronto:
        raise HTTPException(status_code=400, detail=(
            "Para enviar de verdade, informe o identificador do número e o token da Meta"
            + (" (em Administração ▸ Notificações)." if loja else ".")))
    _gravar_linha(cur, body.ativa, body.modo, {
        "id_whatsapp_loja": body.id_whatsapp_loja if loja else None,
        "equipe_reserva_ligado": body.equipe_reserva_ligado,
        "equipe_reserva_modelo": (body.equipe_reserva_modelo or "").strip(),
        "equipe_pedido_ligado": body.equipe_pedido_ligado,
        "equipe_pedido_modelo": (body.equipe_pedido_modelo or "").strip(),
        "equipe_idioma": (body.equipe_idioma or "").strip(),
        "numero": numero, "phone_number_id": pnid,
        "waba_id": "" if loja else (body.waba_id or "").strip(),
        "api_versao": (body.api_versao or "").strip() or API_VERSAO_PADRAO,
        "verify_token": c["verify_token"] or secrets.token_urlsafe(18),
        "modelo": (body.modelo or "").strip(),
        "limite_diario": body.limite_diario,
        # ⚠️ Mandado em branco, mantém (a tela não tem o campo: é dos testes).
        "url_api": c["url_api"] if body.url_api is None else body.url_api.strip(),
        "transcricao_provedor": provedor,
        "transcricao_modelo": (body.transcricao_modelo or "").strip(),
        "url_meta": c["url_meta"] if body.url_meta is None else body.url_meta.strip(),
        "url_transcricao": (c["url_transcricao"] if body.url_transcricao is None
                            else body.url_transcricao.strip()),
        "bom_dia_ligado": body.bom_dia_ligado, "bom_dia_hora": body.bom_dia_hora,
        "bom_dia_dias": sorted(set(body.bom_dia_dias)),
        "bom_dia_so_com_pendencia": body.bom_dia_so_com_pendencia,
        "bom_dia_modelo": (body.bom_dia_modelo or "").strip(),
        "bom_dia_idioma": (body.bom_dia_idioma or "").strip()}, cred)


def do_assistente(cur, phone_number_id: str | None) -> dict | None:
    """A conexão, se o webhook veio para o número do assistente. Usado por `whatsapp.receber`."""
    if not phone_number_id:
        return None
    c = conexao(cur)
    return c if c["existe"] and c["phone_number_id"] == str(phone_number_id) else None


def token_de_verificacao(cur, token: str | None) -> bool:
    c = conexao(cur)
    return bool(token) and bool(c["verify_token"]) and hmac.compare_digest(c["verify_token"], token)


# ---------------------------------------------------------------- a tela (Perfil)
def _numero_para_chamar(cur) -> dict | None:
    c = conexao(cur)
    digitos = _wa_me(c["numero"])
    if not (c["ativa"] and digitos):
        return None
    return {"numero": c["numero"], "digitos": digitos}


def estado(cur, ctx) -> dict:
    """O que a tela mostra: vinculado a qual número, se há código pendente (sem o código) e para
    qual número mandar."""
    cur.execute("SELECT * FROM usuario_whatsapp WHERE id_usuario = %s", (ctx.id_usuario,))
    v = cur.fetchone() or {}
    pendente = bool(v.get("codigo_hash") and v.get("codigo_expira_em")
                    and v["codigo_expira_em"] > agora_da_casa())
    return {
        "vinculado": bool(v.get("wa_id")),
        "telefone": formatar(v.get("wa_id")),
        "verificado_em": v["verificado_em"].isoformat() if v.get("verificado_em") else None,
        "codigo_pendente": pendente,
        "codigo_expira_em": v["codigo_expira_em"].isoformat() if pendente else None,
        "assistente": _numero_para_chamar(cur),
        # 155: a escolha da pessoa, e se a casa mandou ligar o bom dia (e a que horas).
        "bom_dia": bool(v.get("bom_dia")),
        "bom_dia_casa": _bom_dia_da_casa(cur),
        # 164: os avisos à equipe — se a casa ligou, se esta pessoa pode agir, e a escolha dela.
        "avisos_equipe": _avisos_da_pessoa(cur, ctx, v),
    }


def _avisos_da_pessoa(cur, ctx, v: dict) -> dict:
    eq = _equipe()
    cfg = eq.configuracao(conexao(cur))
    return {tipo: {"casa": cfg[tipo]["ligado"], "pode": ctx.pode(a["permissao"]),
                   "ligado": bool(v.get(a["coluna"])), "titulo": a["titulo"]}
            for tipo, a in eq.AVISOS.items()}


def definir_avisos(cur, ctx, reserva: bool, pedido: bool) -> None:
    """164: a pessoa escolhe receber a reserva nova e o pedido novo. Sem permissão de agir, não liga."""
    eq = _equipe()
    reserva = reserva and ctx.pode(eq.AVISOS["reserva"]["permissao"])
    pedido = pedido and ctx.pode(eq.AVISOS["pedido"]["permissao"])
    cur.execute("""UPDATE usuario_whatsapp SET avisos_reserva = %s, avisos_pedido = %s
                    WHERE id_usuario = %s AND wa_id IS NOT NULL""", (reserva, pedido, ctx.id_usuario))
    if cur.rowcount == 0:
        raise HTTPException(status_code=409, detail="Vincule o seu WhatsApp antes.")


def _bom_dia_da_casa(cur) -> dict | None:
    cfg = _bom_dia().configuracao(conexao(cur))
    return {"hora": cfg["hora"], "dias": cfg["dias"]} if cfg["ligado"] else None


def definir_bom_dia(cur, ctx, ligado: bool) -> None:
    cur.execute("UPDATE usuario_whatsapp SET bom_dia = %s WHERE id_usuario = %s AND wa_id IS NOT NULL",
                (ligado, ctx.id_usuario))
    if cur.rowcount == 0:
        raise HTTPException(status_code=409, detail="Vincule o seu WhatsApp antes.")


def gerar_codigo(cur, ctx) -> dict:
    """Um código novo (o anterior deixa de valer). ⚠️ O código em claro só volta AQUI, uma vez.

    O vínculo que já existe continua valendo até o código ser usado: trocar de aparelho não
    deixa a pessoa sem assistente no meio do caminho.
    """
    if not _numero_para_chamar(cur):
        raise HTTPException(status_code=409, detail=(
            "O número do assistente ainda não está ligado. Quem administra o sistema o configura "
            "em Administração ▸ Notificações ▸ Assistente da equipe."))
    while True:
        codigo = "".join(secrets.choice(ALFABETO) for _ in range(TAMANHO))
        cur.execute("SELECT 1 FROM usuario_whatsapp WHERE codigo_hash = %s", (_hash(codigo),))
        if not cur.fetchone():
            break
    cur.execute(
        """INSERT INTO usuario_whatsapp (id_usuario, codigo_hash, codigo_expira_em)
           VALUES (%s, %s, %s)
           ON CONFLICT (id_usuario) DO UPDATE
               SET codigo_hash = EXCLUDED.codigo_hash,
                   codigo_expira_em = EXCLUDED.codigo_expira_em, atualizado_em = now()""",
        (ctx.id_usuario, _hash(codigo), agora_da_casa() + VALIDADE))
    texto = f"{PREFIXO} {codigo}"
    saida = estado(cur, ctx)
    saida["codigo"] = codigo
    saida["mensagem"] = texto
    saida["assistente"]["link"] = f"https://wa.me/{saida['assistente']['digitos']}?text={quote(texto)}"
    return saida


def desvincular(cur, ctx) -> bool:
    cur.execute("SELECT wa_id FROM usuario_whatsapp WHERE id_usuario = %s", (ctx.id_usuario,))
    v = cur.fetchone()
    if not v:
        return False
    cur.execute("DELETE FROM usuario_whatsapp WHERE id_usuario = %s", (ctx.id_usuario,))
    if v["wa_id"]:
        auditoria.registrar(cur, ctx.id_usuario, "assistente_whatsapp", ctx.id_usuario,
                            "desvincular", antes={"telefone": formatar(v["wa_id"])})
    return True


# ---------------------------------------------------------------- a fila e o envio
def responder(cur, chave: str, fone: str, texto: str, id_usuario: int | None = None,
              botoes: list[dict] | None = None, modelo: dict | None = None) -> bool:
    """Põe a resposta na fila. `botoes` (154): [{id, titulo}] — sai como mensagem interativa.
    `modelo` (155): {nome, idioma, variaveis, botoes} — sai como MODELO aprovado da Meta."""
    cur.execute(
        """INSERT INTO assistente_mensagens (chave, id_usuario, telefone, texto, botoes, modelo)
           VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (chave) DO NOTHING RETURNING id""",
        (chave[:120], id_usuario, fone, texto, json.dumps(botoes) if botoes else None,
         json.dumps(modelo) if modelo else None))
    return cur.fetchone() is not None


def _payload(msg: dict) -> dict:
    """Texto livre, ou — com botões — a mensagem interativa da Meta (até 3 botões de resposta;
    corpo até 1024 caracteres, título até 20). As duas valem dentro da janela de 24 h."""
    base = {"messaging_product": "whatsapp", "to": msg["telefone"]}
    if msg.get("modelo"):
        # 155: o bom dia. ⚠️ O payload de cada botão de resposta rápida é o que volta no webhook.
        m = msg["modelo"]
        componentes = [{"type": "body", "parameters": [{"type": "text", "text": str(v)}
                                                       for v in m.get("variaveis") or []]}]
        for i, carga in enumerate(m.get("botoes") or []):
            componentes.append({"type": "button", "sub_type": "quick_reply", "index": str(i),
                                "parameters": [{"type": "payload", "payload": carga}]})
        return base | {"type": "template", "template": {
            "name": m["nome"], "language": {"code": m.get("idioma") or "pt_BR"},
            "components": componentes}}
    if not msg.get("botoes"):
        return base | {"type": "text", "text": {"body": msg["texto"]}}
    return base | {"type": "interactive", "interactive": {
        "type": "button", "body": {"text": msg["texto"][:1024]},
        "action": {"buttons": [{"type": "reply", "reply": {"id": b["id"], "title": b["titulo"][:20]}}
                               for b in msg["botoes"][:3]]}}}


def _enviar_um(cur, msg: dict, c: dict) -> None:
    if not c["ativa"]:
        cur.execute("""UPDATE assistente_mensagens SET status = 'CANCELADA', atualizada_em = now(),
                              erro = 'O número do assistente foi desligado.' WHERE id = %s""",
                    (msg["id"],))
        return
    if c["modo"] != "real":
        cur.execute("""UPDATE assistente_mensagens SET status = 'SIMULADA', enviada_em = now(),
                              atualizada_em = now() WHERE id = %s""", (msg["id"],))
        return
    url = f"https://graph.facebook.com/{c['api_versao']}/{c['phone_number_id']}/messages"
    try:
        r = httpx.post(url, timeout=15, headers={"Authorization": f"Bearer {c['cred'].get('token')}"},
                       json=_payload(msg))
        dados = r.json() if r.content else {}
        if r.status_code >= 400:
            raise RuntimeError((dados.get("error") or {}).get("message") or f"HTTP {r.status_code}")
        wamid = ((dados.get("messages") or [{}])[0]).get("id")
        cur.execute("""UPDATE assistente_mensagens SET status = 'ENVIADA', enviada_em = now(),
                              id_meta = %s, erro = NULL, atualizada_em = now() WHERE id = %s""",
                    (wamid, msg["id"]))
        cur.execute("""UPDATE integracoes SET ultimo_status = 'ok', ultima_mensagem = NULL
                        WHERE servico = %s AND id_unidade IS NULL""", (SERVICO,))
    except Exception as e:  # noqa: BLE001
        tentativas = int(msg["tentativas"]) + 1
        cur.execute(
            """UPDATE assistente_mensagens
                  SET tentativas = %s, erro = %s, atualizada_em = now(),
                      status = CASE WHEN %s THEN 'FALHOU' ELSE 'FILA' END,
                      agendada_para = now() + interval '1 minute'
                WHERE id = %s""",
            (tentativas, str(e)[:500], tentativas >= TENTATIVAS_MAXIMAS, msg["id"]))
        cur.execute("""UPDATE integracoes SET ultimo_status = 'erro', ultima_mensagem = %s
                        WHERE servico = %s AND id_unidade IS NULL""", (str(e)[:500], SERVICO))


def processar_fila(limite: int = 20) -> int:
    """Envia o que venceu. Chamado logo depois do webhook (a resposta não espera o laço) e, de
    reserva, pelo laço do WhatsApp a cada 30 s. ⚠️ `SKIP LOCKED`: nunca a mesma duas vezes."""
    with get_cursor() as cur:
        cur.execute("""SELECT id, telefone, texto, tentativas, botoes, modelo FROM assistente_mensagens
                        WHERE status = 'FILA' AND agendada_para <= now()
                        ORDER BY agendada_para, id LIMIT %s FOR UPDATE SKIP LOCKED""", (limite,))
        msgs = [dict(r) for r in cur.fetchall()]
        if msgs:
            c = conexao(cur)
            for m in msgs:
                _enviar_um(cur, m, c)
    return len(msgs)


# ---------------------------------------------------------------- o webhook
_ORDEM = {"FILA": 0, "SIMULADA": 1, "ENVIADA": 1, "ENTREGUE": 2, "LIDA": 3, "FALHOU": 1,
          "CANCELADA": 0}
_DA_META = {"sent": "ENVIADA", "delivered": "ENTREGUE", "read": "LIDA", "failed": "FALHOU"}


def estado_da_meta(cur, st: dict) -> int:
    """Entregue / lida / falhou de uma resposta do assistente. Só avança."""
    novo = _DA_META.get(st.get("status"))
    if not novo:
        return 0
    cur.execute("SELECT id, status FROM assistente_mensagens WHERE id_meta = %s", (st.get("id"),))
    m = cur.fetchone()
    if not m or not (_ORDEM.get(novo, 0) > _ORDEM.get(m["status"], 0) or novo == "FALHOU"):
        return 0
    erro = ((st.get("errors") or [{}])[0]).get("title") if novo == "FALHOU" else None
    cur.execute("""UPDATE assistente_mensagens SET status = %s, erro = coalesce(%s, erro),
                          atualizada_em = now() WHERE id = %s""", (novo, erro, m["id"]))
    return 1


def _tem_permissao(cur, id_usuario: int) -> bool:
    cur.execute("""SELECT 1 FROM usuario_papeis up
                     JOIN papel_permissoes pp ON pp.id_papel = up.id_papel
                    WHERE up.id_usuario = %s AND pp.chave = %s LIMIT 1""",
                (id_usuario, PERMISSAO))
    return cur.fetchone() is not None


def _primeiro(nome: str | None) -> str:
    return (nome or "").split(" ")[0] or "tudo bem"


def _verificar_codigo(cur, texto: str, fone: str) -> dict | None:
    """O código da mensagem casa com um pendente e válido? Então liga o `from` ao usuário."""
    for candidato in _CODIGO.findall(texto.upper()):
        cur.execute(
            """SELECT v.id_usuario, v.wa_id, u.nome FROM usuario_whatsapp v
                 JOIN usuarios u ON u.id = v.id_usuario AND u.ativo
                WHERE v.codigo_hash = %s AND v.codigo_expira_em > now() FOR UPDATE OF v""",
            (_hash(candidato),))
        v = cur.fetchone()
        if not v:
            continue
        # 🔑 Quem provou a posse fica com o número: se ele estava ligado a outro usuário (o
        # aparelho mudou de mãos), sai de lá — e a auditoria conta.
        cur.execute("""SELECT id_usuario FROM usuario_whatsapp
                        WHERE wa_id = %s AND id_usuario <> %s""", (fone, v["id_usuario"]))
        anterior = cur.fetchone()
        if anterior:
            cur.execute("""UPDATE usuario_whatsapp SET wa_id = NULL, verificado_em = NULL,
                                  atualizado_em = now() WHERE id_usuario = %s""",
                        (anterior["id_usuario"],))
        cur.execute(
            """UPDATE usuario_whatsapp
                  SET wa_id = %s, verificado_em = now(), codigo_hash = NULL,
                      codigo_expira_em = NULL, atualizado_em = now()
                WHERE id_usuario = %s""",
            (fone, v["id_usuario"]))
        auditoria.registrar(
            cur, v["id_usuario"], "assistente_whatsapp", v["id_usuario"], "vincular",
            antes={"telefone": formatar(v["wa_id"])} if v["wa_id"] else None,
            depois={"telefone": formatar(fone),
                    "tirado_do_usuario": anterior["id_usuario"] if anterior else None})
        return dict(v)
    return None


def receber(cur, msg: dict) -> int:
    """Uma mensagem que chegou no número do assistente. Devolve 1 se tratou, 0 se ignorou.

    ⚠️ **A chave da resposta é o id da mensagem da Meta**: a Meta reenvia o webhook quando
    não recebe 200 a tempo, e o índice único da fila impede responder duas vezes.
    """
    fone = _digitos(msg.get("from"))
    if not fone:
        return 0
    chave = str(msg.get("id") or hashlib.sha256(
        json.dumps(msg, sort_keys=True).encode()).hexdigest()[:40])
    tipo = msg.get("type")
    texto = ((msg.get("text") or {}).get("body") or "").strip() if tipo == "text" else ""

    # ⚠️ **Reenvio da Meta: a mensagem já tratada não volta a ser tratada, por caminho nenhum.**
    # O código de vínculo reenviado chegava depois de a pessoa já estar vinculada e virava uma
    # pergunta ao Claude ("Olá! botane K7XM…").
    cur.execute("""SELECT 1 FROM assistente_mensagens WHERE chave = %s
                   UNION ALL SELECT 1 FROM assistente_conversa WHERE id_meta = %s LIMIT 1""",
                (chave, chave))
    if cur.fetchone():
        return 0

    if texto:
        novo = _verificar_codigo(cur, texto, fone)
        if novo:
            responder(cur, chave, fone,
                      f"Pronto, {_primeiro(novo['nome'])}! Este WhatsApp agora está ligado ao seu "
                      "usuário no Botané. Pode me perguntar por texto ou áudio: suas pendências "
                      "de hoje, uma receita, o estoque.", novo["id_usuario"])
            return 1

    cur.execute("""SELECT v.id_usuario, u.nome FROM usuario_whatsapp v
                     JOIN usuarios u ON u.id = v.id_usuario AND u.ativo
                    WHERE v.wa_id = %s""", (fone,))
    quem = cur.fetchone()
    if not quem:
        # ⚠️ Número desconhecido recebe UMA resposta por dia, e nada sobre o sistema: o webhook
        # não pode virar um jeito de descobrir quem é funcionário.
        responder(cur, f"desconhecido:{fone}:{agora_da_casa().date()}", fone,
                  "Este número não está ligado a nenhum usuário. Para ligar, entre no sistema e "
                  "abra Perfil ▸ Assistente no WhatsApp.")
        return 1
    nome, id_u = _primeiro(quem["nome"]), quem["id_usuario"]
    botao = ((msg.get("interactive") or {}).get("button_reply") or {}).get("id") \
        if tipo == "interactive" else None
    carga = _carga(msg)
    if carga.startswith(_equipe().PREFIXO):
        # 164: Confirmar / Recusar a reserva ou o pedido novo — com a permissão de quem tocou.
        if not _tem_permissao(cur, id_u):
            responder(cur, chave, fone, f"{nome}, seu usuário não tem o assistente liberado. "
                                        "Nada foi feito.", id_u)
        else:
            responder(cur, chave, fone, _equipe().tocou(cur, id_u, carga), id_u)
        return 1
    if tipo == "button" and str((msg.get("button") or {}).get("payload") or "").startswith("BOMDIA:"):
        # 155: o botão do modelo do bom dia. "Ver" vira a pergunta das pendências; "Parar" desliga.
        frase = _bom_dia().tocou(cur, id_u, msg["button"]["payload"])
        if frase:
            responder(cur, chave, fone, frase, id_u)
        elif _tem_permissao(cur, id_u) and not _no_limite(cur, id_u, fone, nome):
            _conversa().guardar_pergunta(cur, id_u, _bom_dia().PERGUNTA, chave)
        return 1
    if botao and botao.startswith("ACAO:"):
        # 154: o toque em Confirmar / Cancelar. A ação tem de ser desta pessoa (confere lá dentro).
        from services import assistente_acoes
        if not (_tem_permissao(cur, id_u) and assistente_acoes.pode_lancar(cur, id_u)):
            responder(cur, chave, fone, f"{nome}, seu usuário não pode mais lançar pelo WhatsApp. "
                                        "Nada foi lançado.", id_u)
            return 1
        frase = assistente_acoes.tocou_botao(cur, id_u, botao)
        if frase:
            responder(cur, chave, fone, frase, id_u)
        else:
            # Confirmou: o lançamento roda logo depois do 200 (`processar_confirmadas`). A chave
            # marca a mensagem como tratada, para o reenvio da Meta não confirmar duas vezes.
            responder(cur, chave, fone, "Lançando…", id_u)
        return 1
    if not _tem_permissao(cur, id_u):
        responder(cur, chave, fone, f"Olá, {nome}. Seu usuário não tem o assistente liberado — "
                                    "fale com o administrador.", id_u)
    elif tipo == "audio":
        # 153: o áudio vira pergunta como o texto; a transcrição acontece depois do 200.
        midia = (msg.get("audio") or {}).get("id")
        if not _transcricao().configuracao(conexao(cur))["ligada"]:
            responder(cur, chave, fone, f"{nome}, ainda não consigo ouvir áudio — falta configurar "
                                        "a transcrição em Administração ▸ Notificações ▸ Assistente da equipe. Por enquanto, "
                                        "escreva, por favor.", id_u)
        elif midia and not _no_limite(cur, id_u, fone, nome):
            _conversa().guardar_pergunta(cur, id_u, "[áudio]", chave, midia_id=midia)
    elif tipo != "text" or not texto:
        responder(cur, chave, fone, f"Olá, {nome}! Entendo texto e áudio — foto, figurinha e "
                                    "documento ainda não.", id_u)
    elif not _no_limite(cur, id_u, fone, nome):
        # 152: a pergunta fica guardada e o Claude responde logo depois do 200 do webhook.
        _conversa().guardar_pergunta(cur, id_u, texto, chave)
    return 1


def _carga(msg: dict) -> str:
    """O payload do botão tocado (modelo: `button`; mensagem interativa: `button_reply`)."""
    if msg.get("type") == "button":
        return str((msg.get("button") or {}).get("payload") or "")
    if msg.get("type") == "interactive":
        return str(((msg.get("interactive") or {}).get("button_reply") or {}).get("id") or "")
    return ""


def e_da_equipe(cur, msg: dict) -> bool:
    """164, número COMPARTILHADO com uma loja: esta mensagem é do assistente ou de um cliente?

    🔑 Primeiro o BOTÃO, depois a PESSOA. Os botões do assistente têm prefixo próprio (ACAO:,
    BOMDIA:, EQUIPE:); os do lembrete do cliente (CONFIRMAR:/CANCELAR:) são da loja — mesmo que
    quem tocou seja um funcionário com reserva própria. Sem botão: funcionário vinculado, ou
    alguém mandando o código de vínculo, é do assistente; o resto é cliente.
    """
    carga = _carga(msg)
    if carga:
        return carga.startswith(("ACAO:", "BOMDIA:", _equipe().PREFIXO))
    fone = _digitos(msg.get("from"))
    if not fone:
        return False
    cur.execute("SELECT 1 FROM usuario_whatsapp WHERE wa_id = %s", (fone,))
    if cur.fetchone():
        return True
    texto = ((msg.get("text") or {}).get("body") or "").upper() if msg.get("type") == "text" else ""
    for candidato in _CODIGO.findall(texto):
        cur.execute("""SELECT 1 FROM usuario_whatsapp
                        WHERE codigo_hash = %s AND codigo_expira_em > now()""", (_hash(candidato),))
        if cur.fetchone():
            return True
    return False


def _no_limite(cur, id_u: int, fone: str, nome: str) -> bool:
    """Chegou ao limite de perguntas do dia? Então avisa (uma vez por dia) e diz que sim."""
    conversa = _conversa()
    limite = conversa.configuracao(cur)["limite_diario"]
    if conversa.perguntas_hoje(cur, id_u) < limite:
        return False
    responder(cur, f"limite:{fone}:{agora_da_casa().date()}", fone,
              f"{nome}, você chegou ao limite de {limite} perguntas por hoje. Amanhã eu volto a "
              "responder — ou peça a quem administra o sistema para aumentar o limite.", id_u)
    return True
