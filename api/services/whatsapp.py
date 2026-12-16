"""Mensagens por WhatsApp — a API oficial da Meta (Cloud API), configurada por NÚMERO da loja.

🔑 **Pedido do dono (28/09/2026):** *"envio de mensagens via WhatsApp para clientes, como
reservas, confirmação de reserva, prêmios e outros assuntos, de forma configurável; e a
confirmação de presença via WhatsApp, recebendo a opção selecionada pelo cliente."* E:
*"API da Meta direto … numa aba nova dentro da loja: a loja faz toda a validação com a Meta e
só informa como vamos usar — fica configurável para outros clientes."*
Estudo em `docs/whatsapp-estudo.md`.

Como funciona:
1. Um fato acontece (reserva confirmada, prêmio ganho…) → `enfileirar` grava a mensagem em
   `whatsapp_mensagens`, se o aviso estiver ligado NAQUELA loja, com o número por onde sai
   (`_por_onde`: o do pedido → o do aviso → o principal, o primeiro conectado — 146).
2. O laço (`laco`) acorda a cada 30 s e envia o que venceu — o lembrete nasce agendado para
   X horas antes da reserva.
3. A Meta chama o webhook: entregue / lida / falhou, e os BOTÕES do lembrete ("Confirmo",
   "Preciso cancelar"), que viram a presença da reserva ou o cancelamento.

⚠️ **Mensagem que a casa inicia é SEMPRE um modelo aprovado pela Meta** (template): aqui só se
diz o NOME dele e as variáveis. O texto de cada aviso vai pronto para a loja submeter.
⚠️ **Modo simulado** (padrão, e sempre que faltar credencial): a mensagem vai para o
histórico marcada SIMULADA e não sai — o mesmo desenho do Omie. É o que permite testar tudo
antes de a conta na Meta ficar pronta.
"""

import asyncio
import hashlib
import hmac
import json
import re
import secrets
from datetime import datetime, time, timedelta

import httpx
from fastapi import HTTPException

from database import get_cursor
from relogio import agora_da_casa
from services import erros, segredos

API_VERSAO_PADRAO = "v21.0"
INTERVALO_DE_CHECAGEM = 30          # segundos
TENTATIVAS_MAXIMAS = 3

# ---------------------------------------------------------------- o catálogo de avisos
# 🔑 **O texto de cada aviso vai PRONTO** para a loja cadastrar o modelo na Meta: {{n}} são
# as variáveis, na ordem de `variaveis`. `botoes` só existem no lembrete — é por eles que o
# cliente confirma ou cancela. `antecedencia`: horas (lembrete) ou dias (prêmio vencendo).
EVENTOS: dict[str, dict] = {
    "RESERVA_RECEBIDA": {
        "nome": "Reserva recebida (aguardando a casa)",
        "quando": "Ao marcar pelo site, quando a casa confirma à mão",
        "modelo": "reserva_recebida",
        "texto": "Olá, {{1}}! Recebemos seu pedido de reserva no {{2}} para {{3}} às {{4}}, "
                 "{{5}} pessoa(s). Assim que a casa confirmar, avisamos por aqui.",
        "variaveis": ["nome", "casa", "data", "hora", "pessoas"],
        "categoria": "Utilidade",
    },
    "RESERVA_CONFIRMADA": {
        "nome": "Reserva confirmada",
        "quando": "Ao confirmar a reserva (na hora ou pela casa)",
        "modelo": "reserva_confirmada",
        "texto": "Olá, {{1}}! Sua reserva no {{2}} está confirmada para {{3}} às {{4}}, "
                 "{{5}} pessoa(s). Até lá!",
        "variaveis": ["nome", "casa", "data", "hora", "pessoas"],
        "categoria": "Utilidade",
    },
    "RESERVA_LEMBRETE": {
        "nome": "Lembrete com confirmação de presença",
        "quando": "Horas antes da reserva",
        "modelo": "reserva_lembrete",
        "texto": "Olá, {{1}}! Lembrete da sua reserva no {{2}}: {{3}} às {{4}}, {{5}} "
                 "pessoa(s). Você confirma sua presença?",
        "variaveis": ["nome", "casa", "data", "hora", "pessoas"],
        "botoes": ["Confirmo", "Preciso cancelar"],
        "categoria": "Utilidade",
        "antecedencia": 3, "unidade": "horas antes",
    },
    "RESERVA_CANCELADA": {
        "nome": "Reserva cancelada pela casa",
        "quando": "Quando a casa cancela a reserva",
        "modelo": "reserva_cancelada",
        "texto": "Olá, {{1}}. Sua reserva no {{2}} para {{3}} às {{4}} foi cancelada. Se "
                 "precisar, fale com a gente por aqui.",
        "variaveis": ["nome", "casa", "data", "hora"],
        "categoria": "Utilidade",
    },
    "PREMIO_GANHO": {
        "nome": "Prêmio da fidelidade conquistado",
        "quando": "Ao completar o cartão fidelidade",
        "modelo": "fidelidade_premio",
        "texto": "Parabéns, {{1}}! Você completou seu cartão fidelidade no {{2}} e ganhou: "
                 "{{3}}. Vale a partir da sua próxima visita, até {{4}}. Código: {{5}}. Esperamos você!",
        "variaveis": ["nome", "casa", "premio", "vence", "codigo"],
        "categoria": "Marketing",
    },
    "PREMIO_VENCENDO": {
        "nome": "Prêmio da fidelidade vencendo",
        "quando": "Dias antes de o prêmio vencer",
        "modelo": "fidelidade_vencendo",
        # ⚠️ (10/12/2026) Submetidos à Meta como MARKETING (pedido do dono), com o texto IGUAL ao daqui. O da
        # "vencendo" foi alongado: a Meta recusou "variáveis demais para a extensão" no texto curto; e o do prêmio
        # ganhou "Esperamos você!" porque terminar em "{{5}}." conta como terminar em variável.
        "texto": "Olá, {{1}}! Passando para lembrar que o seu prêmio do cartão fidelidade, {{2}}, no {{3}}, "
                 "vence em {{4}}. Para usar, é só apresentar o código {{5}} na sua próxima visita. "
                 "Esperamos você!",
        "variaveis": ["nome", "premio", "casa", "vence", "codigo"],
        "categoria": "Marketing",
        "antecedencia": 3, "unidade": "dias antes",
        "hora": "09:00",
    },
    # 🔑 Pedidos pelo catálogo (101): por enquanto só o "confirmado" (decisão do dono).
    "PEDIDO_CONFIRMADO": {
        "nome": "Pedido do site confirmado",
        "quando": "Quando a casa confirma um pedido feito pelo catálogo",
        "modelo": "pedido_confirmado",
        "texto": "Olá, {{1}}! Seu pedido nº {{2}} no {{3}} está confirmado: {{4}}, "
                 "{{5}}. Total: R$ {{6}}. Qualquer dúvida, fale com a gente no WhatsApp de "
                 "atendimento. Obrigado pela preferência!",
        # ⚠️ A Meta recusou "… R$ {{6}}. Obrigado!": variáveis demais para o tamanho (24/11/2026).
        # ⚠️ 26/11/2026: saiu o "é só responder esta mensagem" — o número de avisos não lê
        #    respostas de cliente (manda o número do atendimento). Editado também na Meta.
        "variaveis": ["nome", "numero", "casa", "retirada/entrega", "quando", "total"],
        "categoria": "Utilidade",
    },
    # 🔑 219 (14/12/2026, etapa 4 dos pedidos): "ao cliente: pagamento confirmado e pronto / saiu para entrega".
    # ⚠️ Modelos NOVOS: submeter e aprovar na Meta (Utilidade) antes de ligar. Desligados por padrão, como todos.
    "PEDIDO_PAGO": {
        "nome": "Pagamento do pedido recebido",
        "quando": "Quando a casa recebe o sinal (ou o pagamento antecipado) de um pedido — ele vai para a produção",
        "modelo": "pedido_pagamento_recebido",
        "texto": "Olá, {{1}}! Recebemos o pagamento do seu pedido nº {{2}} no {{3}}. Ele já está na nossa "
                 "programação de produção para {{4}}. Qualquer dúvida, fale com a gente no WhatsApp de atendimento.",
        "variaveis": ["nome", "numero", "casa", "quando"],
        "categoria": "Utilidade",
    },
    "PEDIDO_PRONTO": {
        "nome": "Pedido pronto para retirar",
        "quando": "Quando a ordem de serviço de um pedido de RETIRADA fica pronta",
        "modelo": "pedido_pronto_retirar",
        "texto": "Olá, {{1}}! Seu pedido nº {{2}} no {{3}} está pronto para retirar. Combinado para {{4}}. "
                 "Qualquer dúvida, fale com a gente no WhatsApp de atendimento.",
        "variaveis": ["nome", "numero", "casa", "quando"],
        "categoria": "Utilidade",
    },
    "PEDIDO_SAIU": {
        "nome": "Pedido saiu para entrega",
        "quando": "Quando a casa marca que o pedido de ENTREGA saiu da loja",
        "modelo": "pedido_saiu_entrega",
        "texto": "Olá, {{1}}! Seu pedido nº {{2}} no {{3}} saiu para entrega e chega em breve no endereço "
                 "combinado. Qualquer dúvida, fale com a gente no WhatsApp de atendimento.",
        "variaveis": ["nome", "numero", "casa"],
        "categoria": "Utilidade",
    },
    # 🔑 (184/185, 04/12/2026, pedido do dono) As notificações para o WhatsApp da LOJA. Este aviso é o liga/desliga
    # e o número por onde saem; o MODELO é um por tipo de aviso (`notificacoes_loja.MODELOS`): o modelo único de
    # texto livre a Meta classificava como Marketing. O `modelo` aqui é só o do botão Testar.
    "ALERTA_LOJA": {
        "nome": "Notificações da loja (reserva, gôndola, ordem de compra, transferência…)",
        "quando": "Quando acontece um dos avisos marcados em Notificações da loja — um modelo por tipo (veja o cartão)",
        "modelo": "botane_loja_estoque_minimo",
        "texto": "Alerta da loja {{1}}: {{2}} produto(s) estão abaixo do estoque mínimo. Confira a reposição "
                 "no sistema.",
        "variaveis": ["loja", "quantidade"],
        "categoria": "Utilidade",
    },
    "ANIVERSARIO": {
        "nome": "Aniversário do cliente",
        "quando": "No dia do aniversário (quem não pediu para parar)",
        "modelo": "aniversario",
        "texto": "Feliz aniversário, {{1}}! O {{2}} deseja um dia especial. Venha comemorar "
                 "com a gente!",
        "variaveis": ["nome", "casa"],
        "categoria": "Marketing",
        # 🔑 187 (05/12/2026, pedido do dono: "está de madrugada, colocar configurável"): a partir de que hora sai.
        "hora": "09:00",
    },
}
# As respostas ao botão: texto livre, dentro da janela de 24 h que o toque do cliente abre.
RESPOSTA = "RESPOSTA"
PALAVRAS_DE_SAIDA = {"PARAR", "SAIR", "STOP", "CANCELAR MENSAGENS"}


# ---------------------------------------------------------------- configuração
# 🔑 **A conexão é de cada NÚMERO** (146, pedido do dono, 30/10/2026): cada número da loja
# (`unidade_whatsapps`) pode ter a dele — ou nenhuma, e aí só serve para o cliente chamar.
_CAMPOS = """id, id_unidade, rotulo, numero, principal, conectado, modo, phone_number_id,
             waba_id, api_versao, verify_token, credenciais, conta_do_principal,
             ultimo_status, ultima_mensagem"""


def _conexoes(cur, id_unidade: int) -> list[dict]:
    """Os números da loja com a conexão de cada um, o principal primeiro.

    `cred` é o que o envio usa: o do próprio número, ou o do principal quando o número está
    marcado "usar a conta do principal". `cred_propria` é só o dele (o "configurado" da tela).
    """
    cur.execute(f"""SELECT {_CAMPOS} FROM unidade_whatsapps WHERE id_unidade = %s
                     ORDER BY principal DESC, ordem, id""", (id_unidade,))
    linhas = [dict(r) for r in cur.fetchall()]
    for x in linhas:
        bruto = x.pop("credenciais")
        x["cred_propria"] = segredos.decifrar(bruto) if bruto else {}
    principal = next((x for x in linhas if x["principal"]), None)
    for x in linhas:
        usa = x["conta_do_principal"] and principal and principal["id"] != x["id"]
        x["cred"] = principal["cred_propria"] if usa else x["cred_propria"]
    return linhas


def _conexao(cur, id_whatsapp: int | None) -> dict | None:
    if not id_whatsapp:
        return None
    cur.execute("SELECT id_unidade FROM unidade_whatsapps WHERE id = %s", (id_whatsapp,))
    linha = cur.fetchone()
    if not linha:
        return None
    return next((x for x in _conexoes(cur, linha["id_unidade"]) if x["id"] == id_whatsapp), None)


def _avisos(cur, id_unidade: int) -> dict[str, dict]:
    cur.execute("SELECT * FROM whatsapp_avisos WHERE id_unidade = %s", (id_unidade,))
    gravados = {r["evento"]: dict(r) for r in cur.fetchall()}
    saida = {}
    for evento, e in EVENTOS.items():
        g = gravados.get(evento, {})
        saida[evento] = {
            "evento": evento, "ativo": bool(g.get("ativo")),
            "modelo": g.get("modelo") or e["modelo"], "idioma": g.get("idioma") or "pt_BR",
            "antecedencia": g.get("antecedencia") if g.get("antecedencia") is not None
            else e.get("antecedencia"),
            "id_whatsapp": g.get("id_whatsapp"),
            # 187: a hora dos avisos de data ("HH:MM"); só os que têm `hora` no catálogo.
            "hora_envio": ((g["hora_envio"].strftime("%H:%M") if g.get("hora_envio") else e["hora"])
                           if e.get("hora") else None),
        }
    return saida


def avisos_de(cur, id_unidade: int) -> int | None:
    """230: a loja de cujos números esta manda os avisos (nulo = só os próprios)."""
    cur.execute("SELECT whatsapp_avisos_de FROM unidades WHERE id = %s", (id_unidade,))
    linha = cur.fetchone()
    return linha["whatsapp_avisos_de"] if linha else None


def _por_onde(cur, id_unidade: int, evento: str, id_whatsapp: int | None = None) -> dict | None:
    """O número conectado por onde a mensagem sai.

    A ordem: o pedido explícito (o número do catálogo do pedido; o número que recebeu a
    resposta do cliente) → o número escolhido no aviso → o principal. ⚠️ O primeiro que estiver
    CONECTADO ganha: número desligado não segura o aviso, ele sai pelo seguinte. Nenhum
    conectado: não sai.
    """
    conexoes = {c["id"]: c for c in _conexoes(cur, id_unidade)}
    candidatos = [id_whatsapp]
    if evento in EVENTOS:
        candidatos.append(_avisos(cur, id_unidade)[evento]["id_whatsapp"])
    candidatos.append(next((c["id"] for c in conexoes.values() if c["principal"]), None))
    # 🔑 230: nenhum número próprio conectado → os da loja de quem ela empresta, na ordem DAQUELA loja para o mesmo
    # aviso (o número que a Matriz escolheu para a reserva, depois o principal dela). Uma volta só, sem corrente.
    de = avisos_de(cur, id_unidade)
    if de:
        outros = {c["id"]: c for c in _conexoes(cur, de)}
        if evento in EVENTOS:
            candidatos.append(_avisos(cur, de)[evento]["id_whatsapp"])
        candidatos.append(next((c["id"] for c in outros.values() if c["principal"]), None))
        candidatos += list(outros)
        conexoes = {**outros, **conexoes}
    for i in candidatos:
        c = conexoes.get(i)
        if c and c["conectado"]:
            return c
    return None


def _garantir_verify_token(cur, conexoes: list[dict]) -> None:
    """O token de verificação do webhook nasce na primeira visita: a loja o cola na Meta."""
    for c in conexoes:
        if not c["verify_token"]:
            c["verify_token"] = secrets.token_urlsafe(18)
            cur.execute("UPDATE unidade_whatsapps SET verify_token = %s WHERE id = %s",
                        (c["verify_token"], c["id"]))


def configuracao(cur, id_unidade: int, url_publica: str) -> dict:
    """Os números e avisos da loja (Administração ▸ WhatsApp). ⚠️ O token e o segredo NUNCA voltam — só "configurado"."""
    conexoes = _conexoes(cur, id_unidade)
    _garantir_verify_token(cur, conexoes)
    avisos = _avisos(cur, id_unidade)
    return {
        "webhook_url": f"{url_publica}/publico/whatsapp/webhook",
        "numeros": [{
            "id": c["id"], "rotulo": c["rotulo"], "numero": c["numero"],
            "principal": c["principal"], "conectado": c["conectado"], "modo": c["modo"],
            "phone_number_id": c["phone_number_id"], "waba_id": c["waba_id"],
            "api_versao": c["api_versao"] or API_VERSAO_PADRAO,
            "verify_token": c["verify_token"], "conta_do_principal": c["conta_do_principal"],
            "token_configurado": bool(c["cred_propria"].get("token")),
            "segredo_configurado": bool(c["cred_propria"].get("app_secret")),
            "ultimo_status": c["ultimo_status"], "ultima_mensagem": c["ultima_mensagem"],
        } for c in conexoes],
        "avisos": [{**EVENTOS[ev], **avisos[ev]} for ev in EVENTOS],
        # 230: por quais números da outra loja os avisos saem quando esta não tem número conectado.
        "avisos_de": avisos_de(cur, id_unidade),
        "lojas_com_numero": _lojas_com_numero(cur, id_unidade),
    }


def _lojas_com_numero(cur, id_unidade: int) -> list[dict]:
    """As outras lojas com número conectado e que não emprestam de ninguém (sem corrente)."""
    cur.execute("""SELECT u.id, u.nome,
                          string_agg(coalesce(nullif(w.rotulo, ''), w.numero), ', ' ORDER BY w.principal DESC, w.ordem)
                              AS numeros
                     FROM unidades u JOIN unidade_whatsapps w ON w.id_unidade = u.id AND w.conectado
                    WHERE u.id <> %s AND u.ativo AND u.whatsapp_avisos_de IS NULL
                    GROUP BY u.id, u.nome ORDER BY u.id""", (id_unidade,))
    return [dict(r) for r in cur.fetchall()]


def salvar(cur, id_unidade: int, body) -> None:
    """Grava os números (com a conexão de cada um) e os avisos.

    ⚠️ Token/segredo em branco = mantém o que já está. `body.numeros` ausente = não mexe neles.
    """
    from services import whatsapps_da_loja

    if "avisos_de" in body.model_fields_set:
        de = body.avisos_de
        cur.execute("SELECT 1 FROM unidades WHERE whatsapp_avisos_de = %s LIMIT 1", (id_unidade,))
        if de is not None and cur.fetchone():
            raise HTTPException(status_code=422, detail=(
                "Outra loja já usa os números desta: esta não pode usar os de uma terceira."))
        if de is not None:
            if de == id_unidade:
                raise HTTPException(status_code=422, detail="A loja não empresta os números de si mesma.")
            if de not in {x["id"] for x in _lojas_com_numero(cur, id_unidade)}:
                raise HTTPException(status_code=422, detail=(
                    "Essa loja não tem número conectado (ou já usa os de outra): os avisos não teriam por onde sair."))
        cur.execute("UPDATE unidades SET whatsapp_avisos_de = %s WHERE id = %s", (de, id_unidade))

    chaves: dict[str, int] = {}
    if body.numeros is not None:
        antes = {c["id"]: c for c in _conexoes(cur, id_unidade)}
        ids = whatsapps_da_loja.gravar_com_ids(
            cur, id_unidade, [n.model_dump() for n in body.numeros])
        pnids: dict[str, int] = {}
        for n, id_w in zip(body.numeros, ids):
            if id_w is None:
                continue
            chaves[str(id_w)] = id_w
            if n.chave:
                chaves[n.chave] = id_w
            pnid = (n.phone_number_id or "").strip() or None
            if pnid:
                if pnid in pnids:
                    raise HTTPException(status_code=422, detail=(
                        f"O identificador {pnid} da Meta está em dois números: cada número tem o dele."))
                pnids[pnid] = id_w
                cur.execute("""SELECT 1 FROM unidade_whatsapps
                                WHERE phone_number_id = %s AND id_unidade <> %s""",
                            (pnid, id_unidade))
                if cur.fetchone():
                    raise HTTPException(status_code=422, detail=(
                        f"O identificador {pnid} da Meta já é de um número de outra loja."))
            cred = dict((antes.get(id_w) or {}).get("cred_propria") or {})
            if (n.token or "").strip():
                cred["token"] = n.token.strip()
            if (n.app_secret or "").strip():
                cred["app_secret"] = n.app_secret.strip()
            # ⚠️ O identificador sai agora e volta no fim: o índice único não aceita o mesmo
            # em dois números nem por um instante (a casa pode ter trocado entre eles).
            cur.execute(
                """UPDATE unidade_whatsapps
                      SET phone_number_id = NULL, conectado = %s, modo = %s, waba_id = %s,
                          api_versao = %s, credenciais = %s, conta_do_principal = %s
                    WHERE id = %s""",
                (n.conectado, n.modo, (n.waba_id or "").strip() or None,
                 (n.api_versao or "").strip() or None, segredos.cifrar(cred) if cred else None,
                 n.conta_do_principal, id_w),
            )
        for pnid, id_w in pnids.items():
            cur.execute("UPDATE unidade_whatsapps SET phone_number_id = %s WHERE id = %s",
                        (pnid, id_w))
        # O envio de verdade precisa do identificador e de um token (o dele ou o do principal).
        conexoes = _conexoes(cur, id_unidade)
        _garantir_verify_token(cur, conexoes)
        for c in conexoes:
            if c["conectado"] and c["modo"] == "real" and not (
                    c["cred"].get("token") and c["phone_number_id"]):
                raise HTTPException(status_code=400, detail=(
                    f"Para enviar de verdade pelo {c['rotulo']} ({c['numero']}), informe o "
                    "identificador do número e o token da Meta."))
    else:
        chaves = {str(c["id"]): c["id"] for c in _conexoes(cur, id_unidade)}
    for a in body.avisos:
        if a.evento not in EVENTOS:
            raise HTTPException(status_code=400, detail=f"Aviso desconhecido: {a.evento}.")
        cur.execute(
            """INSERT INTO whatsapp_avisos (id_unidade, evento, ativo, modelo, idioma, antecedencia,
                                            id_whatsapp, hora_envio)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT (id_unidade, evento) DO UPDATE
                   SET ativo = EXCLUDED.ativo, modelo = EXCLUDED.modelo,
                       idioma = EXCLUDED.idioma, antecedencia = EXCLUDED.antecedencia,
                       id_whatsapp = EXCLUDED.id_whatsapp, hora_envio = EXCLUDED.hora_envio,
                       atualizado_em = now()""",
            (id_unidade, a.evento, a.ativo, (a.modelo or "").strip() or None,
             (a.idioma or "pt_BR").strip(), a.antecedencia, chaves.get(a.whatsapp or ""),
             a.hora_envio if EVENTOS[a.evento].get("hora") else None),
        )


# ---------------------------------------------------------------- a fila
def telefone_internacional(telefone: str | None) -> str | None:
    """"(47) 99910-5033" → "5547999105033". Sem DDD não dá: devolve None."""
    d = re.sub(r"\D", "", telefone or "")
    if len(d) in (10, 11):
        return "55" + d
    if len(d) in (12, 13) and d.startswith("55"):
        return d
    return None


def chave_do_fone(telefone: str | None) -> str | None:
    """🔑 (10/12/2026, pedido do dono: "na aba recebidos, mesmo com o cadastro do cliente, não aparece o nome — é pelo
    9") O WhatsApp entrega muitos celulares no formato ANTIGO, sem o nono dígito: `554784951234`, enquanto o cadastro
    guarda `47984951234`. Comparar o número inteiro não acha o cliente. A chave é DDD + os 8 últimos dígitos, igual
    nos dois formatos. Par em SQL: `CHAVE_FONE_SQL`."""
    d = re.sub(r"\D", "", telefone or "")
    if len(d) in (12, 13) and d.startswith("55"):
        d = d[2:]
    if len(d) not in (10, 11):
        return None
    return d[:2] + d[-8:]


# A mesma chave em SQL, para a coluna `telefone` do cadastro (10 ou 11 dígitos, sem o 55 desde a 1.3.58).
# ⚠️ Com a chave igual, o número IDÊNTICO vem primeiro (`ORDER BY telefone = … DESC`): um fixo de 8 dígitos e um
# celular com os mesmos 8 finais no mesmo DDD dariam a mesma chave.
CHAVE_FONE_SQL = "(substr({c}, 1, 2) || right({c}, 8))"


def _montar(evento: str, variaveis: list[str]) -> str:
    texto = EVENTOS[evento]["texto"] if evento in EVENTOS else "{{1}}"
    for n, v in enumerate(variaveis, start=1):
        texto = texto.replace("{{%d}}" % n, str(v))
    return texto


def _casa(cur, id_unidade: int) -> str:
    cur.execute("SELECT nome_fantasia, razao_social FROM empresa WHERE id = 1")
    e = cur.fetchone() or {}
    return e.get("nome_fantasia") or e.get("razao_social") or "Nossa casa"


def enfileirar(cur, id_unidade: int, evento: str, chave: str, telefone: str | None,
               variaveis: list, *, nome: str | None = None, id_reserva: int | None = None,
               id_cliente: int | None = None, agendada_para: datetime | None = None,
               ignorar_aviso: bool = False, id_pedido: int | None = None,
               id_whatsapp: int | None = None, modelo: str | None = None,
               texto: str | None = None) -> bool:
    """Põe a mensagem na fila — se a loja tem número conectado e o aviso está ligado.

    ⚠️ **A mesma mensagem não entra duas vezes** (índice único em evento + chave): o
    disparo pode ser chamado de novo sem medo.
    🔑 O número por onde sai é decidido AQUI e gravado na mensagem (`_por_onde`).
    🔑 (185) `modelo`/`texto`: a mensagem com modelo PRÓPRIO (as notificações da loja, um por tipo de aviso); sem
    eles, vale o modelo e o texto do aviso.
    """
    if not ignorar_aviso and not _avisos(cur, id_unidade)[evento]["ativo"]:
        return False
    numero = _por_onde(cur, id_unidade, evento, id_whatsapp)
    if not numero:
        return False
    fone = telefone_internacional(telefone)
    if not fone:
        return False
    vs = [str(v) for v in variaveis]
    cur.execute(
        """INSERT INTO whatsapp_mensagens (id_unidade, evento, chave, id_reserva, id_cliente,
                                           telefone, nome, variaveis, texto, agendada_para,
                                           id_pedido, id_whatsapp, modelo)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, coalesce(%s, now()), %s, %s, %s)
           ON CONFLICT (id_unidade, evento, chave) DO NOTHING RETURNING id""",
        (id_unidade, evento, chave, id_reserva, id_cliente, fone, nome, json.dumps(vs),
         texto or (_montar(evento, vs) if evento != RESPOSTA else vs[0]), agendada_para, id_pedido,
         numero["id"], modelo),
    )
    return cur.fetchone() is not None


# ---------------------------------------------------------------- os disparos
def reserva_mudou(cur, id_unidade: int, id_reserva: int, pela_casa: bool = True) -> None:
    """Chamado depois de criar, confirmar, remarcar ou cancelar uma reserva."""
    cur.execute(
        """SELECT id, data, hora, pessoas, nome, telefone, status, id_cliente
             FROM reservas WHERE id = %s AND id_unidade = %s""",
        (id_reserva, id_unidade),
    )
    r = cur.fetchone()
    if not r:
        return
    r = dict(r)
    casa = _casa(cur, id_unidade)
    chave = f"{r['id']}:{r['data']}:{r['hora']:%H%M}"
    variaveis = [(r["nome"] or "").split(" ")[0] or "cliente", casa,
                 f"{r['data']:%d/%m}", f"{r['hora']:%H:%M}", r["pessoas"]]
    comum = {"nome": r["nome"], "id_reserva": r["id"], "id_cliente": r["id_cliente"]}
    # Remarcou: o lembrete e a confirmação da data antiga saem da fila.
    cur.execute(
        """UPDATE whatsapp_mensagens SET status = 'CANCELADA', atualizada_em = now(),
                  erro = 'A reserva mudou antes do envio.'
            WHERE id_reserva = %s AND status = 'FILA' AND chave <> %s""",
        (r["id"], chave),
    )
    # ⚠️ (09/12/2026) Mesma data e hora, mas outro telefone, nome ou número de pessoas: a chave não muda,
    # e o lembrete na fila sairia com o dado velho (para o número antigo). Ainda não enviado, sai da fila
    # e nasce de novo logo abaixo — CANCELADA não serviria: o índice único (evento + chave) barraria o novo.
    cur.execute(
        """DELETE FROM whatsapp_mensagens
            WHERE id_reserva = %s AND status = 'FILA' AND chave = %s
              AND (telefone IS DISTINCT FROM %s OR nome IS DISTINCT FROM %s
                   OR variaveis::jsonb <> %s::jsonb)""",
        (r["id"], chave, telefone_internacional(r["telefone"]), r["nome"],
         json.dumps([str(v) for v in variaveis])),
    )
    if r["status"] == "PENDENTE":
        enfileirar(cur, id_unidade, "RESERVA_RECEBIDA", f"{r['id']}", r["telefone"],
                   variaveis, **comum)
    elif r["status"] == "CONFIRMADA":
        enfileirar(cur, id_unidade, "RESERVA_CONFIRMADA", chave, r["telefone"], variaveis,
                   **comum)
        horas = _avisos(cur, id_unidade)["RESERVA_LEMBRETE"]["antecedencia"] or 3
        # A hora da reserva é da CASA; a fila guarda em UTC pelo `timestamptz`.
        quando = datetime.combine(r["data"], r["hora"]).replace(
            tzinfo=agora_da_casa().tzinfo) - timedelta(hours=int(horas))
        if quando > agora_da_casa():
            enfileirar(cur, id_unidade, "RESERVA_LEMBRETE", chave, r["telefone"], variaveis,
                       agendada_para=quando, **comum)
    elif r["status"] in ("CANCELADA", "NAO_COMPARECEU"):
        cur.execute(
            """UPDATE whatsapp_mensagens SET status = 'CANCELADA', atualizada_em = now(),
                      erro = 'A reserva foi cancelada antes do envio.'
                WHERE id_reserva = %s AND status = 'FILA'""",
            (r["id"],),
        )
        if r["status"] == "CANCELADA" and pela_casa:
            enfileirar(cur, id_unidade, "RESERVA_CANCELADA", f"{r['id']}", r["telefone"],
                       variaveis[:4], **comum)


def premio_ganho(cur, id_unidade: int, id_cliente: int, premio: dict) -> None:
    cur.execute("SELECT nome, telefone FROM reserva_clientes WHERE id = %s", (id_cliente,))
    c = cur.fetchone()
    if not c:
        return
    vence = datetime.fromisoformat(premio["vence_em"]).strftime("%d/%m/%Y")
    enfileirar(cur, id_unidade, "PREMIO_GANHO", premio["codigo"], c["telefone"],
               [c["nome"].split(" ")[0], _casa(cur, id_unidade), premio["premio"], vence,
                premio["codigo"]], nome=c["nome"], id_cliente=id_cliente)


def pedido_confirmado(cur, id_unidade: int, id_pedido: int) -> None:
    """O "pedido confirmado", já com o total final (a casa pode ter trocado produtos)."""
    cur.execute(
        """SELECT p.numero, p.nome, p.telefone, p.modo, p.para_quando, p.total, p.id_cliente,
                  c.id_whatsapp
             FROM pedidos p LEFT JOIN catalogos c ON c.id = p.id_catalogo
            WHERE p.id = %s AND p.id_unidade = %s""", (id_pedido, id_unidade))
    p = cur.fetchone()
    if not p:
        return
    from zoneinfo import ZoneInfo
    from config import FUSO_DA_CASA
    quando = p["para_quando"].astimezone(ZoneInfo(FUSO_DA_CASA))
    modo = "para retirar na loja" if p["modo"] == "RETIRADA" else "para entrega"
    enfileirar(cur, id_unidade, "PEDIDO_CONFIRMADO", f"pedido:{id_pedido}", p["telefone"],
               [p["nome"].split(" ")[0], p["numero"], _casa(cur, id_unidade), modo,
                quando.strftime("%d/%m às %H:%M"), f"{p['total']:.2f}".replace(".", ",")],
               nome=p["nome"], id_cliente=p["id_cliente"], id_pedido=id_pedido,
               # 🔑 146: sai pelo número do catálogo de onde veio o pedido, se conectado.
               id_whatsapp=p["id_whatsapp"])


def _aviso_do_pedido(cur, id_unidade: int, id_pedido: int, evento: str, com_quando: bool) -> None:
    """219: os avisos do pedido ao cliente (pago, pronto, saiu). Um por pedido (a chave), pelo número do catálogo."""
    cur.execute(
        """SELECT p.numero, p.nome, p.telefone, p.para_quando, p.id_cliente, c.id_whatsapp
             FROM pedidos p LEFT JOIN catalogos c ON c.id = p.id_catalogo
            WHERE p.id = %s AND p.id_unidade = %s""", (id_pedido, id_unidade))
    p = cur.fetchone()
    if not p or not p["telefone"]:
        return
    from zoneinfo import ZoneInfo
    from config import FUSO_DA_CASA
    vs = [p["nome"].split(" ")[0], p["numero"], _casa(cur, id_unidade)]
    if com_quando:
        vs.append(p["para_quando"].astimezone(ZoneInfo(FUSO_DA_CASA)).strftime("%d/%m às %H:%M"))
    enfileirar(cur, id_unidade, evento, f"pedido:{id_pedido}", p["telefone"], vs, nome=p["nome"],
               id_cliente=p["id_cliente"], id_pedido=id_pedido, id_whatsapp=p["id_whatsapp"])


def pedido_pago(cur, id_unidade: int, id_pedido: int) -> None:
    _aviso_do_pedido(cur, id_unidade, id_pedido, "PEDIDO_PAGO", True)


def pedido_pronto(cur, id_unidade: int, id_pedido: int) -> None:
    _aviso_do_pedido(cur, id_unidade, id_pedido, "PEDIDO_PRONTO", True)


def pedido_saiu(cur, id_unidade: int, id_pedido: int) -> None:
    _aviso_do_pedido(cur, id_unidade, id_pedido, "PEDIDO_SAIU", False)


def varrer(cur) -> int:
    """Os avisos que nascem de uma DATA: prêmio vencendo e aniversário. Idempotente."""
    agora = agora_da_casa()
    hoje = agora.date()
    n = 0
    cur.execute(
        """SELECT a.id_unidade, a.evento, a.antecedencia, a.hora_envio FROM whatsapp_avisos a
            WHERE a.ativo AND a.evento IN ('PREMIO_VENCENDO', 'ANIVERSARIO')
              AND EXISTS (SELECT 1 FROM unidade_whatsapps w JOIN unidades u ON u.id = a.id_unidade
                           WHERE w.conectado
                             AND w.id_unidade IN (a.id_unidade, u.whatsapp_avisos_de))""")   # 230
    for a in [dict(x) for x in cur.fetchall()]:
        # 🔑 187 (05/12/2026, pedido do dono): o aviso de data só sai A PARTIR da hora configurada (padrão 09:00).
        # Antes saía na primeira varredura depois da meia-noite — o parabéns chegava de madrugada. A chave por dia
        # (cliente + ano) continua impedindo o segundo envio.
        hora = a["hora_envio"] or time.fromisoformat(EVENTOS[a["evento"]]["hora"])
        if agora.time() < hora:
            continue
        casa = _casa(cur, a["id_unidade"])
        if a["evento"] == "PREMIO_VENCENDO":
            alvo = hoje + timedelta(days=int(a["antecedencia"] or 3))
            cur.execute(
                """SELECT p.id, p.codigo, p.premio, p.vence_em, c.id AS id_cliente, c.nome,
                          c.telefone
                     FROM fidelidade_premios p JOIN reserva_clientes c ON c.id = p.id_cliente
                    WHERE p.usado_em IS NULL AND p.vence_em = %s AND p.id_unidade = %s""",
                (alvo, a["id_unidade"]),
            )
            for p in cur.fetchall():
                n += enfileirar(cur, a["id_unidade"], "PREMIO_VENCENDO",
                                f"{p['id']}:{p['vence_em']}", p["telefone"],
                                [p["nome"].split(" ")[0], p["premio"], casa,
                                 f"{p['vence_em']:%d/%m}", p["codigo"]],
                                nome=p["nome"], id_cliente=p["id_cliente"])
        else:
            cur.execute(
                """SELECT id, nome, telefone FROM reserva_clientes
                    WHERE nascimento IS NOT NULL AND whatsapp_optout_em IS NULL
                      AND extract(month FROM nascimento) = %s
                      AND extract(day FROM nascimento) = %s
                      AND (id_unidade = %s OR id_unidade IS NULL)
                      -- 🔑 230 (16/12/2026): cliente SEM loja entra no aniversário de TODAS as lojas, e a trava
                      -- da fila é por loja (id_unidade, evento, chave). Com a Raiz avisando também, o mesmo
                      -- parabéns sairia duas vezes. Um por cliente por ano, venha de que loja vier.
                      AND NOT EXISTS (SELECT 1 FROM whatsapp_mensagens m
                                       WHERE m.evento = 'ANIVERSARIO'
                                         AND m.chave = reserva_clientes.id || ':' || %s)""",
                (hoje.month, hoje.day, a["id_unidade"], str(hoje.year)),
            )
            for c in cur.fetchall():
                n += enfileirar(cur, a["id_unidade"], "ANIVERSARIO", f"{c['id']}:{hoje.year}",
                                c["telefone"], [c["nome"].split(" ")[0], casa],
                                nome=c["nome"], id_cliente=c["id"])
    return n


# ---------------------------------------------------------------- o envio
def _payload(msg: dict, aviso: dict | None) -> dict:
    if msg["evento"] == RESPOSTA:
        return {"messaging_product": "whatsapp", "to": msg["telefone"], "type": "text",
                "text": {"body": msg["texto"]}}
    componentes = [{"type": "body", "parameters": [
        {"type": "text", "text": v} for v in (msg["variaveis"] or [])]}]
    for i, acao in enumerate(("CONFIRMAR", "CANCELAR")
                             if EVENTOS[msg["evento"]].get("botoes") else ()):
        # 🔑 O `payload` do botão volta no webhook: é assim que se sabe QUAL mensagem (e
        # portanto qual reserva) o cliente respondeu.
        componentes.append({"type": "button", "sub_type": "quick_reply", "index": str(i),
                            "parameters": [{"type": "payload", "payload": f"{acao}:{msg['id']}"}]})
    return {"messaging_product": "whatsapp", "to": msg["telefone"], "type": "template",
            "template": {"name": msg.get("modelo") or aviso["modelo"], "language": {"code": aviso["idioma"]},
                         "components": componentes}}


def _enviar_um(cur, msg: dict) -> None:
    integ = _conexao(cur, msg.get("id_whatsapp"))
    if not integ or not integ["conectado"]:
        cur.execute("""UPDATE whatsapp_mensagens SET status = 'CANCELADA', atualizada_em = now(),
                              erro = 'O número foi desligado ou removido.' WHERE id = %s""",
                    (msg["id"],))
        return
    if integ["modo"] != "real":
        cur.execute("""UPDATE whatsapp_mensagens SET status = 'SIMULADA', enviada_em = now(),
                              atualizada_em = now() WHERE id = %s""", (msg["id"],))
        return
    aviso = None if msg["evento"] == RESPOSTA else _avisos(cur, msg["id_unidade"])[msg["evento"]]
    url = (f"https://graph.facebook.com/{integ['api_versao'] or API_VERSAO_PADRAO}/"
           f"{integ['phone_number_id']}/messages")
    try:
        r = httpx.post(url, json=_payload(msg, aviso), timeout=15,
                       headers={"Authorization": f"Bearer {integ['cred'].get('token')}"})
        dados = r.json() if r.content else {}
        if r.status_code >= 400:
            raise RuntimeError((dados.get("error") or {}).get("message") or f"HTTP {r.status_code}")
        wamid = ((dados.get("messages") or [{}])[0]).get("id")
        cur.execute("""UPDATE whatsapp_mensagens SET status = 'ENVIADA', enviada_em = now(),
                              id_meta = %s, erro = NULL, atualizada_em = now() WHERE id = %s""",
                    (wamid, msg["id"]))
        cur.execute("""UPDATE unidade_whatsapps SET ultimo_status = 'ok', ultima_mensagem = NULL
                        WHERE id = %s""", (integ["id"],))
    except Exception as e:  # noqa: BLE001
        tentativas = int(msg["tentativas"]) + 1
        falhou = tentativas >= TENTATIVAS_MAXIMAS
        cur.execute(
            """UPDATE whatsapp_mensagens
                  SET tentativas = %s, erro = %s, atualizada_em = now(),
                      status = CASE WHEN %s THEN 'FALHOU' ELSE 'FILA' END,
                      agendada_para = now() + interval '5 minutes'
                WHERE id = %s""",
            (tentativas, str(e)[:500], falhou, msg["id"]),
        )
        cur.execute("""UPDATE unidade_whatsapps SET ultimo_status = 'erro', ultima_mensagem = %s
                        WHERE id = %s""", (str(e)[:500], integ["id"]))


REENVIAVEIS = ("SIMULADA", "FALHOU")


def reenviar(cur, id_unidade: int, id_mensagem: int, id_whatsapp: int | None = None) -> dict:
    """Devolve à fila uma mensagem que não saiu (simulada ou que falhou), com o mesmo texto.

    🔑 Pedido do dono (07/12/2026): a notificação da loja saiu SIMULADA porque o número ainda estava em modo
    simulado; ligado o modo real, ela precisava ir. Disparar o fato de novo não adianta: a chave (evento + chave) é
    única e a mensagem simulada já a ocupa — o novo disparo seria ignorado em silêncio.
    ⚠️ Só sai por número conectado e em modo REAL: reenviar por um simulado só a marcaria simulada outra vez.
    🔑 O número (07/12/2026, no primeiro reenvio no ar: *"tentou ir pelo número errado, não o de avisos"*):
    - `id_whatsapp` informado (a tela pergunta): é ele, se for da loja;
    - senão, o que o aviso usa HOJE (`_por_onde` sem o da mensagem). ⚠️ O número GRAVADO na mensagem é o de quando
      ela nasceu — muitas vezes o principal, antes de o aviso apontar para o número certo. Só a resposta ao cliente
      começa por ele: ela tem de sair pelo número em que o cliente escreveu.
    """
    cur.execute("""SELECT id, evento, status, id_whatsapp, erro FROM whatsapp_mensagens
                    WHERE id = %s AND id_unidade = %s FOR UPDATE""", (id_mensagem, id_unidade))
    m = cur.fetchone()
    if not m:
        raise HTTPException(status_code=404, detail="Mensagem não encontrada.")
    # ⚠️ A que está na FILA com erro também: é a que tentou e falhou, e espera 5 min para tentar de novo — pelo MESMO
    # número (o errado, no caso do dono). Sem isto, o botão só apareceria depois da terceira falha.
    if m["status"] not in REENVIAVEIS and not (m["status"] == "FILA" and m["erro"]):
        raise HTTPException(status_code=409,
                            detail="Só se reenvia mensagem simulada ou que falhou: esta já está "
                                   f"{m['status'].lower()}.")
    if id_whatsapp is not None:
        numero = next((c for c in _conexoes(cur, id_unidade) if c["id"] == id_whatsapp), None)
        if not numero:
            raise HTTPException(status_code=404, detail="Esse número não é desta loja.")
        if not numero["conectado"]:
            raise HTTPException(status_code=400,
                                detail=f"O número {numero['rotulo'] or numero['numero']} não está conectado.")
    else:
        numero = _por_onde(cur, id_unidade, m["evento"], m["id_whatsapp"] if m["evento"] == RESPOSTA else None)
    if not numero:
        raise HTTPException(status_code=400, detail="A loja não tem número conectado para enviar.")
    if numero["modo"] != "real":
        raise HTTPException(
            status_code=400,
            detail=f"O número {numero['rotulo'] or numero['numero']} ainda está em modo simulado: "
                   "a mensagem seria simulada de novo. Mude-o para \"enviando de verdade\" antes de reenviar.")
    cur.execute("""UPDATE whatsapp_mensagens
                      SET status = 'FILA', agendada_para = now(), tentativas = 0, erro = NULL,
                          enviada_em = NULL, id_meta = NULL, id_whatsapp = %s, atualizada_em = now()
                    WHERE id = %s""", (numero["id"], id_mensagem))
    return {"status_anterior": m["status"], "id_whatsapp": numero["id"]}


def processar_fila(limite: int = 20) -> int:
    """Envia o que venceu. ⚠️ `SKIP LOCKED`: dois processos nunca pegam a mesma mensagem."""
    with get_cursor() as cur:
        cur.execute(
            """SELECT id, id_unidade, evento, telefone, variaveis, texto, tentativas, id_whatsapp, modelo
                 FROM whatsapp_mensagens
                WHERE status = 'FILA' AND agendada_para <= now()
                ORDER BY agendada_para, id LIMIT %s FOR UPDATE SKIP LOCKED""",
            (limite,),
        )
        msgs = [dict(r) for r in cur.fetchall()]
        for m in msgs:
            _enviar_um(cur, m)
    return len(msgs)


_ultima_varredura: datetime | None = None


async def laco(parar: asyncio.Event) -> None:
    """Acorda a cada 30 s: envia a fila; a cada 10 min, varre os avisos de data.

    ⚠️ Nada aqui pode levantar: um agendador que morre no primeiro erro some sem avisar.
    """
    global _ultima_varredura
    while not parar.is_set():
        try:
            await asyncio.wait_for(parar.wait(), timeout=INTERVALO_DE_CHECAGEM)
            return
        except asyncio.TimeoutError:
            pass
        # 🔑 (16/12/2026, varredura) **Cada serviço no seu `try`.** Eram oito num bloco só: o primeiro que
        # estourasse pulava todos os de depois naquele ciclo — e, se estourasse sempre, e-mails, assistente e bom
        # dia parariam calados, com o erro registrado em nome do WhatsApp.
        agora = datetime.now()
        # ⚠️ Aqui o relógio do contêiner serve: é um INTERVALO (passaram dez
        # minutos?), não uma hora do dia — o fuso some na subtração.
        if not _ultima_varredura or agora - _ultima_varredura > timedelta(minutes=10):
            _ultima_varredura = agora
            await _passo(_varrer_com_cursor)
            await _passo(_limpar_assistente)
        await _passo(processar_fila)
        # 201: os e-mails das notificações da loja (o SMTP fora de transação).
        from services import notificacoes_loja
        await _passo(notificacoes_loja.processar_emails)
        # 151: de reserva — a resposta do assistente costuma sair logo após o webhook.
        from services import assistente, assistente_acoes, assistente_conversa
        await _passo(assistente_acoes.processar_confirmadas)
        # 155: o bom dia — não faz nada fora da janela do horário configurado.
        from services import assistente_bomdia
        await _passo(assistente_bomdia.varrer)
        await _passo(assistente_conversa.processar_pendentes)
        await _passo(assistente.processar_fila)


async def _passo(funcao) -> None:
    """Um serviço do laço: o erro dele fica registrado e os outros seguem."""
    try:
        await asyncio.to_thread(funcao)
    except Exception as e:  # noqa: BLE001
        try:
            await asyncio.to_thread(erros.registrar, "whatsapp", e)
        except Exception:  # noqa: BLE001 — registrar não pode derrubar o laço
            pass


def _limpar_assistente() -> None:
    from services import assistente_conversa
    with get_cursor() as cur:
        assistente_conversa.limpar(cur)


def _varrer_com_cursor() -> None:
    with get_cursor() as cur:
        varrer(cur)
    # 184: os alertas da central para o WhatsApp da loja — transação à parte: um erro lá não desfaz os avisos acima.
    from services import notificacoes_loja
    with get_cursor() as cur:
        notificacoes_loja.varrer(cur)
    # 206: os resumos do dia (reservas, entregas) na hora marcada — outra transação, pelo mesmo motivo.
    with get_cursor() as cur:
        notificacoes_loja.varrer_agendados(cur)


# ---------------------------------------------------------------- o webhook
def verificar_webhook(cur, token: str | None) -> bool:
    """A Meta confere o webhook com o token que a loja colou lá."""
    if not token:
        return False
    cur.execute("SELECT 1 FROM unidade_whatsapps WHERE verify_token = %s", (token,))
    if cur.fetchone():
        return True
    # 151: o número do assistente (da casa) pode estar num app da Meta só dele.
    from services import assistente
    return assistente.token_de_verificacao(cur, token)


def _loja_do_numero(cur, phone_number_id: str | None) -> tuple[int, dict] | None:
    """O número (e a loja dele) pelo identificador que a Meta manda no webhook."""
    cur.execute("SELECT id, id_unidade FROM unidade_whatsapps WHERE phone_number_id = %s",
                (str(phone_number_id or ""),))
    linha = cur.fetchone()
    if not linha:
        return None
    return linha["id_unidade"], _conexao(cur, linha["id"])


def assinatura_valida(corpo: bytes, assinatura: str | None, app_secret: str | None) -> bool:
    """`X-Hub-Signature-256` = sha256 HMAC do corpo com o segredo do app. Sem segredo, recusa."""
    if not app_secret or not assinatura or not assinatura.startswith("sha256="):
        return False
    esperado = hmac.new(app_secret.encode(), corpo, hashlib.sha256).hexdigest()
    return hmac.compare_digest(esperado, assinatura.split("=", 1)[1])


_ORDEM = {"FILA": 0, "SIMULADA": 1, "ENVIADA": 1, "ENTREGUE": 2, "LIDA": 3, "RESPONDIDA": 4,
          "FALHOU": 1, "CANCELADA": 0}
_DA_META = {"sent": "ENVIADA", "delivered": "ENTREGUE", "read": "LIDA", "failed": "FALHOU"}


def receber(cur, corpo: bytes, assinatura: str | None) -> dict:
    """O que a Meta avisa: estados das mensagens e as respostas dos clientes.

    ⚠️ **Nada muda sem a assinatura da loja conferida** — o webhook é público, e sem ela
    qualquer um cancelaria reserva alheia mandando um JSON.
    """
    try:
        dados = json.loads(corpo or b"{}")
    except ValueError:
        raise HTTPException(status_code=400, detail="Corpo inválido.")
    feito = {"estados": 0, "respostas": 0}
    for entrada in dados.get("entry") or []:
        for mudanca in entrada.get("changes") or []:
            valor = mudanca.get("value") or {}
            pnid = (valor.get("metadata") or {}).get("phone_number_id")
            # 🔑 151: o número do assistente é da CASA, não de loja — mesmo webhook, outro dono.
            from services import assistente
            ass = assistente.do_assistente(cur, pnid)
            achado = _loja_do_numero(cur, pnid)
            # 🔑 164: o número pode ser da loja E do assistente (um número só para clientes e
            # equipe). Aí cada mensagem vai para um lado (`assistente.e_da_equipe`).
            dividido = bool(ass and ass["compartilhado"] and ass["ativa"] and achado)
            if ass and not (ass["compartilhado"] and achado):
                if not assinatura_valida(corpo, assinatura, ass["cred"].get("app_secret")):
                    raise HTTPException(status_code=403, detail="Assinatura inválida.")
                for st in valor.get("statuses") or []:
                    feito["estados"] += assistente.estado_da_meta(cur, st)
                for msg in valor.get("messages") or []:
                    feito["respostas"] += assistente.receber(cur, msg)
                continue
            if not achado:
                continue
            id_unidade, integ = achado
            if not assinatura_valida(corpo, assinatura, integ["cred"].get("app_secret")):
                raise HTTPException(status_code=403, detail="Assinatura inválida.")
            for st in valor.get("statuses") or []:
                if dividido and assistente.estado_da_meta(cur, st):
                    feito["estados"] += 1
                    continue
                novo = _DA_META.get(st.get("status"))
                if not novo:
                    continue
                cur.execute("SELECT id, status FROM whatsapp_mensagens WHERE id_meta = %s",
                            (st.get("id"),))
                m = cur.fetchone()
                # ⚠️ Só avança: "entregue" atrasado não desfaz o "lida" que já chegou.
                if m and (_ORDEM.get(novo, 0) > _ORDEM.get(m["status"], 0) or novo == "FALHOU"):
                    erro = ((st.get("errors") or [{}])[0]).get("title") if novo == "FALHOU" else None
                    cur.execute("""UPDATE whatsapp_mensagens SET status = %s, erro = coalesce(%s, erro),
                                          atualizada_em = now() WHERE id = %s""",
                                (novo, erro, m["id"]))
                    feito["estados"] += 1
            for msg in valor.get("messages") or []:
                if dividido and assistente.e_da_equipe(cur, msg):
                    feito["respostas"] += assistente.receber(cur, msg)
                else:
                    feito["respostas"] += _resposta(cur, id_unidade, msg, integ["id"])
    return feito


def _ninguem_le(cur, id_unidade: int, msg: dict, id_whatsapp: int) -> int:
    """O cliente ESCREVEU para um número da Cloud API — que ninguém lê. Uma resposta por dia.

    🔑 25/11/2026: o número conectado à Meta não está em celular nenhum; sem isto, a pergunta do
    cliente sumia em silêncio. A resposta é texto livre (quem escreveu abriu a janela de 24 h) e
    indica o principal da loja, se for OUTRO número.
    """
    fone = telefone_internacional(re.sub(r"\D", "", msg.get("from") or ""))
    if not fone:
        return 0
    cur.execute("""SELECT numero FROM unidade_whatsapps
                    WHERE id_unidade = %s AND principal AND id <> %s""", (id_unidade, id_whatsapp))
    principal = cur.fetchone()
    contato = (f" Para falar com a gente, chame no WhatsApp {principal['numero']}."
               if principal and principal["numero"] else "")
    texto = (f"Olá! Este número só envia os avisos automáticos do {_casa(cur, id_unidade)} e não "
             f"recebe mensagens.{contato}")
    enfileirar(cur, id_unidade, RESPOSTA, f"ninguem-le:{fone}:{agora_da_casa().date()}", fone,
               [texto], ignorar_aviso=True, id_whatsapp=id_whatsapp)
    return 1


# 🔑 (15/12/2026, pedido do dono) Quem recebe os parabéns responde "obrigada!" — e levava de volta o "este número
# não recebe mensagens". Agradecimento puro não tem resposta. A regra é estreita de propósito: TODAS as palavras
# precisam estar nesta lista, e ao menos uma ser de agradecimento/carinho (ou a mensagem ser só emoji). Qualquer
# palavra de fora, número, "?" ou texto longo → responde como sempre; na dúvida, o cliente recebe o caminho.
# A mensagem continua guardada em Recebidos.
_AGRADECE = {
    "obrigado", "obrigada", "obrigadu", "obrigadao", "obrigadinho", "obrigadinha", "obg", "obgd", "obgda", "obgdo",
    "brigado", "brigada", "brigadao", "brigadu", "valeu", "vlw", "valew", "gratidao", "grato", "grata", "agradeco",
    "agradecemos", "agradecida", "agradecido", "thanks", "thank", "thx", "amei", "amo", "adorei", "lindo", "linda",
    "lindos", "lindas", "fofo", "fofa", "fofos", "fofas", "carinho", "carinhosos", "lembranca", "lembrar", "lembrado",
    "lembrada", "lembraram", "querido", "querida", "queridos", "queridas", "abencoe", "abencoado", "abencoada",
    "amem", "igualmente", "parabens", "felicidades", "beijo", "beijos", "bj", "bjs", "bjo", "bjos", "bjss", "abraco",
    "abracos", "abs", "top", "show", "demais", "maravilhoso", "maravilhosa", "maravilhosos", "maravilha", "perfeito",
    "gentileza", "gentis", "gentil", "atenciosos", "atencao", "you",
}
_CORTESIA = _AGRADECE | {
    "muito", "muita", "muitos", "mto", "mt", "mta", "mtos", "mtoo", "muuito", "super", "mais", "pela", "pelo",
    "pelas", "pelos", "por", "a", "o", "as", "os", "e", "de", "da", "do", "das", "dos", "um", "uma", "que", "q",
    "vc", "vcs", "voce", "voces", "ti", "te", "todos", "todas", "tudo", "toda", "todo", "equipe", "pessoal",
    "gente", "nossa", "ah", "aah", "ahh", "oi", "ola", "bom", "boa", "dia", "tarde", "noite", "tbm", "tb",
    "tambem", "pra", "para", "vida", "sempre", "ok", "okay", "certo", "sim", "deus", "abencoar", "s2", "kk",
    "kkk", "kkkk", "kkkkk", "rs", "rsrs", "haha", "hahaha", "hehe", "much", "so", "very", "minha", "meu", "nosso",
    "com", "ser", "sao", "esta", "estou", "fiquei", "feliz", "felizes", "contente", "linda", "mensagem",
    "botane", "cafe", "deli", "aniversario", "dias", "tmj", "juntos", "sucesso", "amor",
}


def so_agradecimento(texto: str | None) -> bool:
    """True quando a mensagem é só um "obrigado" (com carinho, emoji e cortesia em volta) — não pede nada."""
    import unicodedata
    t = (texto or "").strip()
    if not t or len(t) > 160 or "?" in t or re.search(r"\d", t):
        return False
    sem_acento = "".join(c for c in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(c) != "Mn")
    palavras = re.findall(r"[a-z0-9]+", sem_acento)
    if not palavras:
        return True  # só emoji/pontuação: "🙏❤️", "😍😍"
    # "obrigadaaa", "valeeeu", "muitooo": letra repetida no fim/meio vira uma só antes de comparar
    palavras = [p if p in _CORTESIA else re.sub(r"(.)\1{2,}", r"\1", p) for p in palavras]
    palavras = [p if p in _CORTESIA else re.sub(r"(.)\1+$", r"\1", p) for p in palavras]
    if len(palavras) > 20 or any(p not in _CORTESIA for p in palavras):
        return False
    return any(p in _AGRADECE for p in palavras)


_TIPOS_MIDIA = {"image": "uma foto", "audio": "um áudio", "video": "um vídeo", "document": "um documento",
                "sticker": "uma figurinha", "location": "uma localização", "contacts": "um contato"}


def _guardar_recebida(cur, id_unidade: int, msg: dict, id_whatsapp: int) -> None:
    """🔑 200 (08/12/2026, pedido do dono): guarda o que o CLIENTE escreveu no número que ninguém lê, para a loja ver
    em Notificações ▸ Recebidos e responder pelo atendimento. Na 1ª mensagem do dia daquele telefone, avisa a equipe
    (notificação da loja "Cliente escreveu no número de avisos").
    ⚠️ Nunca levanta: um erro aqui não pode impedir o resto do webhook (savepoint)."""
    fone = re.sub(r"\D", "", msg.get("from") or "")
    id_meta = msg.get("id")
    if not fone or not id_meta:
        return
    tipo = msg.get("type") or "?"
    texto = ((msg.get("text") or {}).get("body") or "").strip()[:4000] if tipo == "text" else None
    cur.execute("SAVEPOINT recebida")
    try:
        cur.execute("""INSERT INTO whatsapp_recebidas (id_unidade, id_whatsapp, telefone, tipo, texto, id_meta)
                       VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (id_meta) DO NOTHING RETURNING id""",
                    (id_unidade, id_whatsapp, fone, tipo, texto, id_meta))
        if cur.fetchone():
            cur.execute(f"""SELECT nome FROM reserva_clientes
                             WHERE {CHAVE_FONE_SQL.format(c="telefone")} = %s
                             ORDER BY ('55' || telefone = %s) DESC, length(telefone) DESC LIMIT 1""",
                        (chave_do_fone(fone), fone))
            c = cur.fetchone()
            from services import notificacoes_loja
            # 🔑 (11/12/2026, pedido do dono) "quando for no e-mail, pode mandar a mensagem que foi enviada pelo
            # cliente": o e-mail leva o texto (o WhatsApp não — variável de modelo não aceita texto livre longo).
            # ⚠️ O aviso é o da 1ª mensagem do dia daquele telefone; as seguintes ficam só em Recebidos.
            conteudo = texto if texto else f"(o cliente enviou {_TIPOS_MIDIA.get(tipo, 'um arquivo')}, sem texto)"
            detalhe = (f"Mensagem de {(c and c['nome']) or 'cliente sem cadastro'} — telefone {fone}:\n\n{conteudo}"
                       "\n\nPara responder, use o número de atendimento. As mensagens seguintes deste telefone hoje "
                       "ficam em Notificações ▸ Recebidos.")
            notificacoes_loja.avisar(cur, id_unidade, "mensagem_recebida",
                                     [notificacoes_loja.loja(cur, id_unidade), (c and c["nome"]) or fone],
                                     f"{fone}:{agora_da_casa().date()}", detalhe=detalhe)
        cur.execute("RELEASE SAVEPOINT recebida")
    except Exception as e:  # noqa: BLE001
        cur.execute("ROLLBACK TO SAVEPOINT recebida")
        try:
            from services import erros
            erros.registrar("whatsapp_recebidas", e)
        except Exception:  # noqa: BLE001
            pass


def _resposta(cur, id_unidade: int, msg: dict, id_whatsapp: int) -> int:
    payload = None
    if msg.get("type") in ("text", "audio", "image", "video", "document", "sticker", "location"):
        _guardar_recebida(cur, id_unidade, msg, id_whatsapp)
    if msg.get("type") == "button":
        payload = (msg.get("button") or {}).get("payload")
    elif msg.get("type") == "interactive":
        payload = ((msg.get("interactive") or {}).get("button_reply") or {}).get("id")
    elif msg.get("type") == "text":
        texto = ((msg.get("text") or {}).get("body") or "").strip().upper()
        if texto in PALAVRAS_DE_SAIDA:
            fone = re.sub(r"\D", "", msg.get("from") or "")
            # ⚠️ Pela chave (DDD + 8 finais): o número chega sem o nono dígito e o SAIR não marcava ninguém.
            cur.execute(f"""UPDATE reserva_clientes SET whatsapp_optout_em = now()
                             WHERE {CHAVE_FONE_SQL.format(c="telefone")} = %s
                               AND whatsapp_optout_em IS NULL""",
                        (chave_do_fone(fone),))
            return 1
        if so_agradecimento((msg.get("text") or {}).get("body")):
            return 0  # 🔑 só um "obrigado": fica em Recebidos, sem a resposta de "número que ninguém lê"
        return _ninguem_le(cur, id_unidade, msg, id_whatsapp)
    elif msg.get("type") == "sticker":
        return 0  # figurinha é reação (quase sempre ao parabéns), não pergunta
    elif msg.get("type") in ("audio", "image", "video", "document", "location"):
        return _ninguem_le(cur, id_unidade, msg, id_whatsapp)
    if not payload or ":" not in payload:
        return 0
    acao, _, id_msg = payload.partition(":")
    if not id_msg.isdigit():
        return 0
    cur.execute("""SELECT id, id_reserva, nome, telefone, status FROM whatsapp_mensagens
                    WHERE id = %s AND id_unidade = %s FOR UPDATE""", (int(id_msg), id_unidade))
    m = cur.fetchone()
    if not m or not m["id_reserva"]:
        return 0
    cur.execute("""UPDATE whatsapp_mensagens SET status = 'RESPONDIDA', resposta = %s,
                          respondida_em = now(), atualizada_em = now() WHERE id = %s""",
                (acao, m["id"]))
    cur.execute("SELECT id, status, presenca FROM reservas WHERE id = %s", (m["id_reserva"],))
    reserva = cur.fetchone()
    if not reserva:
        return 1
    primeiro = (m["nome"] or "").split(" ")[0] or "cliente"
    if acao == "CONFIRMAR":
        cur.execute("""UPDATE reservas SET presenca = 'CONFIRMADA', presenca_em = now()
                        WHERE id = %s""", (reserva["id"],))
        texto = f"Obrigado, {primeiro}! Sua presença está confirmada. Até logo!"
    elif acao == "CANCELAR":
        cur.execute("""UPDATE reservas SET presenca = 'CANCELOU', presenca_em = now()
                        WHERE id = %s""", (reserva["id"],))
        if reserva["status"] in ("PENDENTE", "CONFIRMADA"):
            from services import reservas_agenda as agenda
            agenda.mudar_status(cur, id_unidade, reserva["id"], "CANCELADA")
            # O cancelamento foi do CLIENTE: sem o aviso "a casa cancelou".
            reserva_mudou(cur, id_unidade, reserva["id"], pela_casa=False)
        texto = f"Tudo certo, {primeiro}: sua reserva foi cancelada. Esperamos você numa próxima!"
    else:
        return 1
    # A resposta é TEXTO LIVRE: o toque do cliente abriu a janela de 24 h.
    enfileirar(cur, id_unidade, RESPOSTA, f"{m['id']}:{acao}", m["telefone"], [texto],
               nome=m["nome"], id_reserva=reserva["id"], ignorar_aviso=True,
               # A resposta volta pelo número que o cliente tocou: é a conversa dele.
               id_whatsapp=id_whatsapp)
    return 1

