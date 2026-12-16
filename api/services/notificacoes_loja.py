"""Notificações para o WhatsApp da LOJA (migração 184, 04/12/2026).

🔑 Pedido do dono: *"notificações para o número da loja, para informar diversos alertas que podemos configurar,
sendo tudo isto no mesmo modelo: reserva de mesa, problemas com produto na gôndola, ordem de compra, transferências
etc."*

- **Um aviso** (`ALERTA_LOJA` em `whatsapp.EVENTOS`: o liga/desliga e o número por onde sai, em Administração ▸ WhatsApp) e
  **um modelo de Utilidade por tipo** (`MODELOS`, 185 — o modelo único de texto livre a Meta via como Marketing).
  Aqui: os TELEFONES que recebem, os TIPOS e o texto de cada modelo.
- Dois jeitos de nascer um aviso:
  * **na hora** (`avisar`): reserva nova pelo site, pedido novo pelo site, remessa a caminho, solicitação de outra loja;
  * **pela central de alertas** (`varrer`, a cada 10 min no laço do WhatsApp): o mesmo `alertas.levantar` da tela de
    Alertas. ⚠️ Só avisa quando a quantidade AUMENTA (`loja_notificacoes_estado`): a gôndola que continua vazia não
    manda de novo a cada 10 minutos; a que esvaziou outro item, manda.
⚠️ A mensagem é dentro da janela da Meta só se a loja tiver número CONECTADO: sem ele, nada entra na fila (o mesmo
`whatsapp.enfileirar`).
🔑 **E-mail (201, 09/12/2026, pedido do dono):** *"adicionar a opção de enviar por e-mail também, com a configuração de
cada notificação para um e-mail configurável"*. A loja tem até 5 e-mails e, por aviso, quais recebem (como os
telefones). O e-mail NÃO depende do aviso ALERTA_LOJA do WhatsApp estar ligado: estar na lista basta. Ele entra na
fila `notificacao_emails` dentro da transação do fato e sai pelo laço (`processar_emails`), FORA de transação — o SMTP
nunca conversa com transação aberta. Sem SMTP real, sai SIMULADO (o `.eml` gravado), como o resto do sistema.
"""

import json
import re

from fastapi import HTTPException
from pydantic import TypeAdapter, EmailStr, ValidationError

from database import get_cursor
from services import alertas, whatsapp

EVENTO = "ALERTA_LOJA"

# Os avisos que nascem NA HORA (o código chama `avisar` no fato).
NA_HORA = {
    "reserva_nova": "Reserva nova pelo site",
    "pedido_novo": "Pedido novo pelo site",
    "remessa_a_caminho": "Remessa de outra loja a caminho",
    "solicitacao_recebida": "Solicitação de produtos de outra loja",
    # 🔑 (08/12/2026, pedido do dono) "criar este aviso ao fazer o pedido de vale no app".
    "vale_pedido": "Vale pedido pelo site",
    # 🔑 200 (08/12/2026): o cliente escreveu no número de avisos (que ninguém lê) — uma vez por telefone por dia.
    "mensagem_recebida": "Cliente escreveu no número de avisos",
    # 🔑 219 (14/12/2026, etapa 4 dos pedidos): a ordem de serviço nova e o pedido pronto.
    "os_nova": "Ordem de serviço nova (pedido para produzir)",
    "pedido_pronto": "Pedido pronto (OS concluída)",
    # 🔑 223 (15/12/2026, pedido do dono): "faz o aviso de pedido novo por e-mail e WhatsApp" — Administração ▸ Melhorias.
    "melhoria_nova": "Tarefa de melhoria aberta (Administração ▸ Melhorias)",
}
# Os da central de alertas (a chave é a de `alertas.levantar`).
DA_CENTRAL = {
    "gondolas.ruptura": "Gôndola vazia ou no ponto de reposição",
    "compras.ordem_aguardando": "Ordem de compra aguardando aprovação",
    "compras.ordem_a_comprar": "Ordem de compra esperando ser comprada",
    "vales.comprovante": "Vale do site com comprovante para conferir",
    "pedidos.parados": "Pedido do site sem resposta há 15 minutos",
    "pedidos.sem_pdv": "Pedido confirmado e não lançado no PDV",
    "pedidos.os_atrasada": "OS com entrega até amanhã ainda não começada",
    "estoque.negativo": "Produto com saldo negativo",
    "estoque.minimo": "Produto abaixo do estoque mínimo",
    "estoque.vencido": "Lote vencido no estoque",
    "inventario.terminado": "Contagem de inventário terminada, esperando fechar",
    "integracao.pdv": "A busca das vendas no PDV falhou",
    "etiquetas.vencidas": "Etiqueta vencida",
    "patrimonio.critico_parado": "Equipamento crítico parado",
}
# 🔑 206 (11/12/2026, pedido do dono): "enviar notificação em horario configuravel e distinatario configuravel sobre
# reservas do dia, entregas do dia". Saem UMA vez por dia, na hora marcada (`horarios`, padrão 08:00), para os
# destinatários do aviso (a mesma regra de destinos). Dia sem nada não manda mensagem.
AGENDADOS = {
    "resumo_reservas": "Reservas do dia",
    "resumo_entregas": "Entregas do dia",
    # 219: os pedidos com pagamento a receber hoje (o restante na entrega/retirada).
    "resumo_receber": "Pedidos a receber hoje",
}
HORA_PADRAO = "08:00"
# Da hora marcada até 2 h depois (como o bom dia do assistente): o contêiner que reinicia às 8h10 ainda manda; o que
# reinicia à tarde não manda o resumo da manhã.
JANELA_MIN = 120
TIPOS = {**NA_HORA, **DA_CENTRAL, **AGENDADOS}
MAX_TELEFONES = 5
MAX_EMAILS = 5
TENTATIVAS_EMAIL = 3
_EMAIL = TypeAdapter(EmailStr)

# 🔑 (185, 04/12/2026) UM MODELO DE UTILIDADE POR TIPO, com o texto fixo. O modelo único de texto livre ("Aviso do
# {{1}}: {{2}}") a Meta classificava como Marketing, mesmo reescrito — decisão do dono: um por tipo.
# ⚠️ Regras da Meta: não começar nem terminar em variável; poucas variáveis para o tamanho. O texto aqui é o MESMO
# cadastrado na Meta (o nome do modelo é a chave); mudar um pede mudar o outro.
_ALERTA = "Alerta da loja {{1}}: {{2}} "
MODELOS: dict[str, dict] = {
    "reserva_nova": {"modelo": "botane_loja_reserva_nova", "variaveis": ["loja", "cliente", "dia", "hora", "pessoas"],
                     "texto": "Nova reserva pelo site na loja {{1}}: {{2}}, dia {{3}} às {{4}}, {{5}} pessoa(s). "
                              "Veja os detalhes na agenda de reservas do sistema."},
    "pedido_novo": {"modelo": "botane_loja_pedido_novo", "variaveis": ["numero", "loja", "cliente", "total"],
                    "texto": "Novo pedido nº {{1}} pelo site na loja {{2}}: cliente {{3}}, total de R$ {{4}}. "
                             "Confirme o pedido no painel de pedidos do sistema."},
    "remessa_a_caminho": {"modelo": "botane_loja_remessa", "variaveis": ["numero", "origem", "destino", "itens"],
                          "texto": "A remessa de estoque nº {{1}} saiu da loja {{2}} para a loja {{3}} com {{4}} "
                                   "item(ns). Confira e registre o recebimento no sistema."},
    "solicitacao_recebida": {"modelo": "botane_loja_solicitacao", "variaveis": ["solicitante", "numero", "loja", "itens"],
                             "texto": "A loja {{1}} enviou a solicitação de produtos nº {{2}} para a loja {{3}}, com "
                                      "{{4}} item(ns). Atenda a solicitação no sistema."},
    "vale_pedido": {"modelo": "botane_loja_vale_pedido", "variaveis": ["loja", "cliente", "valor"],
                    "texto": "Novo pedido de vale-presente pelo site na loja {{1}}: cliente {{2}}, valor de R$ {{3}}. "
                             "Confira o pagamento na emissão de vales do sistema."},
    "mensagem_recebida": {"modelo": "botane_loja_mensagem_recebida", "variaveis": ["loja", "cliente"],
                          "texto": "Mensagem de cliente no número de avisos da loja {{1}}: {{2}} escreveu. "
                                   "Veja em Notificações, aba Recebidos, e responda pelo número de atendimento."},
    # ⚠️ (10/12/2026) Texto editado na Meta: a tela WhatsApp virou Notificações (1.3.69) e as recebidas têm aba própria.
    "gondolas.ruptura": {"modelo": "botane_loja_gondola",
                         "texto": _ALERTA + "produto(s) estão com a gôndola vazia ou no ponto de reposição. Faça a "
                                            "reposição pelo sistema."},
    "compras.ordem_aguardando": {"modelo": "botane_loja_ordem_aprovar",
                                 "texto": _ALERTA + "item(ns) da ordem de compra aguardam aprovação. Aprove ou recuse "
                                                    "no sistema."},
    "compras.ordem_a_comprar": {"modelo": "botane_loja_ordem_comprar",
                                "texto": _ALERTA + "item(ns) aprovados da ordem de compra aguardam a compra. Registre a "
                                                   "compra no sistema."},
    # ⚠️ (08/12/2026) O `botane_loja_vale_comprovante` ("vale(s) vendido(s) pelo site…") a Meta RECLASSIFICOU como
    # Marketing — o "vendido" soa a venda. Reescrito como conferência de pagamento, num modelo novo (decisão do dono).
    "vales.comprovante": {"modelo": "botane_loja_vale_conferir",
                          "texto": _ALERTA + "comprovante(s) de pagamento de vale-presente aguardam a conferência da "
                                             "equipe. Confirme cada pagamento na emissão de vales do sistema."},
    "pedidos.parados": {"modelo": "botane_loja_pedido_parado",
                        "texto": _ALERTA + "pedido(s) do site aguardam confirmação há mais de 15 minutos. Responda no "
                                           "painel de pedidos."},
    "pedidos.sem_pdv": {"modelo": "botane_loja_pedido_sem_pdv",
                        "texto": _ALERTA + "pedido(s) confirmado(s) ainda não foram lançados no PDV. Lance no PDV e "
                                           "marque no sistema."},
    "estoque.negativo": {"modelo": "botane_loja_estoque_negativo",
                         "texto": _ALERTA + "produto(s) estão com saldo negativo no estoque. Confira os saldos no "
                                            "sistema."},
    "estoque.minimo": {"modelo": "botane_loja_estoque_minimo",
                       "texto": _ALERTA + "produto(s) estão abaixo do estoque mínimo. Confira a reposição no sistema."},
    "estoque.vencido": {"modelo": "botane_loja_lote_vencido",
                        "texto": _ALERTA + "lote(s) no estoque passaram da validade. Confira os lotes no sistema."},
    "etiquetas.vencidas": {"modelo": "botane_loja_etiqueta_vencida",
                           "texto": _ALERTA + "etiqueta(s) de validade venceram. Confira as etiquetas no sistema."},
    "patrimonio.critico_parado": {"modelo": "botane_loja_equipamento_parado",
                                  "texto": _ALERTA + "equipamento(s) crítico(s) estão parados. Confira o patrimônio "
                                                     "no sistema."},
    "inventario.terminado": {"modelo": "botane_loja_inventario",
                             "texto": _ALERTA + "contagem(ns) de inventário terminaram e aguardam o fechamento. Feche "
                                                "a contagem no sistema."},
    # 206: os resumos do dia. ⚠️ Só contagens no WhatsApp (lista não cabe em variável de modelo); o e-mail leva a lista.
    "resumo_reservas": {"modelo": "botane_loja_reservas_do_dia", "variaveis": ["loja", "quantidade", "pessoas", "primeira"],
                        "texto": "Reservas de hoje na loja {{1}}: {{2}} reserva(s) para {{3}} pessoa(s), a primeira às "
                                 "{{4}}. Veja a agenda de reservas no sistema."},
    "resumo_entregas": {"modelo": "botane_loja_entregas_do_dia", "variaveis": ["loja", "quantidade", "primeira"],
                        "texto": "Entregas de hoje na loja {{1}}: {{2}} pedido(s) para entregar, o primeiro às {{3}}. "
                                 "Veja o painel de pedidos no sistema."},
    # 🔑 219 (etapa 4 dos pedidos). ⚠️ Precisam ser submetidos e aprovados na Meta (Utilidade) antes de marcar com
    # telefone; por e-mail funcionam já.
    "os_nova": {"modelo": "botane_loja_os_nova", "variaveis": ["numero", "loja", "cliente", "dia"],
                "texto": "Nova ordem de serviço nº {{1}} na loja {{2}}: pedido de {{3}}, para produzir em {{4}}. "
                         "Veja os itens na tela de produção do sistema."},
    "pedido_pronto": {"modelo": "botane_loja_pedido_pronto", "variaveis": ["numero", "loja", "cliente", "quando"],
                      "texto": "O pedido nº {{1}} da loja {{2}} está pronto: cliente {{3}}, {{4}}. Confira no painel "
                               "de pedidos do sistema."},
    # 🔑 223: ⚠️ precisa ser submetido e aprovado na Meta (Utilidade) antes de marcar com telefone; por e-mail funciona já.
    # 16/12/2026 (melhoria #4): "tarefa", não "pedido" — modelo NOVO submetido à Meta (Utilidade, em análise); o
    # antigo `botane_loja_melhoria_nova` foi reclassificado como Marketing pela Meta e fica sem uso.
    "melhoria_nova": {"modelo": "botane_loja_tarefa_nova", "variaveis": ["numero", "tipo", "loja", "quem", "titulo"],
                      "texto": "Nova tarefa de melhoria nº {{1}} ({{2}}) aberta na loja {{3}} por {{4}}: {{5}}. Veja e "
                               "responda em Administração, Melhorias, no sistema."},
    "pedidos.os_atrasada": {"modelo": "botane_loja_os_atrasada",
                            "texto": _ALERTA + "ordem(ns) de serviço com entrega até amanhã ainda não começaram. "
                                               "Confira a produção no sistema."},
    "resumo_receber": {"modelo": "botane_loja_receber_hoje", "variaveis": ["loja", "quantidade", "total"],
                       "texto": "Pedidos a receber hoje na loja {{1}}: {{2}} pedido(s), total de R$ {{3}}. Receba na "
                                "entrega ou retirada e confira o contas a receber no sistema."},
    "integracao.pdv": {"modelo": "botane_loja_pdv_falhou",
                       "texto": "Alerta da loja {{1}}: a busca das vendas no PDV falhou {{2}} vez(es). Confira a "
                                "integração no sistema."},
}
for _m in MODELOS.values():
    _m.setdefault("variaveis", ["loja", "quantidade"])


def montar(tipo: str, variaveis: list) -> str:
    texto = MODELOS[tipo]["texto"]
    for n, v in enumerate(variaveis, start=1):
        texto = texto.replace("{{%d}}" % n, str(v))
    return texto


def configuracao(cur, id_unidade: int) -> dict:
    cur.execute("""SELECT telefones, tipos, destinos, emails, destinos_email, horarios, nomes
                     FROM loja_notificacoes WHERE id_unidade = %s""", (id_unidade,))
    r = cur.fetchone() or {}
    aviso = whatsapp._avisos(cur, id_unidade)[EVENTO]
    from services import email
    return {"ligado": aviso["ativo"],
            "telefones": list(r.get("telefones") or []), "tipos": list(r.get("tipos") or []),
            # 187: para cada tipo, quais telefones recebem (tipo ausente = todos; lista vazia = nenhum, desde a 201).
            "destinos": dict(r.get("destinos") or {}),
            # 201: os e-mails e, por tipo, quais recebem (a mesma regra).
            "emails": list(r.get("emails") or []), "destinos_email": dict(r.get("destinos_email") or {}),
            # Sem SMTP real, o e-mail sai SIMULADO (só gravado): a tela avisa.
            "email_real": email.configuracao(cur)["modo"] == "real",
            # 207: o nome de cada contato (chave = telefone só dígitos ou e-mail minúsculo).
            "nomes": dict(r.get("nomes") or {}),
            # 206: a hora de cada aviso agendado (HH:MM).
            "horarios": {k: (r.get("horarios") or {}).get(k, HORA_PADRAO) for k in AGENDADOS},
            "opcoes": [{"tipo": k, "nome": v,
                        "quando": "na hora" if k in NA_HORA else "no horário" if k in AGENDADOS else "central de alertas",
                        "modelo": MODELOS[k]["modelo"], "texto_do_modelo": MODELOS[k]["texto"]}
                       for k, v in TIPOS.items()]}


def _rota(escolha: list[str] | None, todos: list[str], limpar) -> list[str] | None:
    """O destino de um tipo num canal: None = todos; lista (até vazia) = só esses, que ainda estão na lista."""
    if escolha is None:
        return None
    sel = [x for x in dict.fromkeys(limpar(f) for f in escolha) if x in todos]
    return None if len(sel) == len(todos) else sel


def salvar(cur, id_unidade: int, telefones: list[str], tipos: list[str], id_usuario: int,
           destinos: dict[str, list[str]] | None = None, emails: list[str] | None = None,
           destinos_email: dict[str, list[str]] | None = None, horarios: dict[str, str] | None = None,
           nomes: dict[str, str] | None = None) -> dict:
    horas: dict[str, str] = {}
    for k, v in (horarios or {}).items():
        if k not in AGENDADOS:
            continue
        if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", (v or "").strip()):
            raise HTTPException(status_code=422, detail=f"{AGENDADOS[k]}: horário inválido ({v}). Use HH:MM, ex.: 08:00.")
        horas[k] = v.strip()
    limpos = []
    for t in telefones:
        if not (t or "").strip():
            continue
        if not whatsapp.telefone_internacional(t):
            raise HTTPException(status_code=422, detail=f"Telefone inválido: {t}. Use o DDD, ex.: (47) 99207-9897.")
        d = re.sub(r"\D", "", t)
        if d not in limpos:
            limpos.append(d)
    if len(limpos) > MAX_TELEFONES:
        raise HTTPException(status_code=422, detail=f"No máximo {MAX_TELEFONES} telefones.")
    caixas: list[str] = []
    for e in emails or []:
        e = (e or "").strip().lower()
        if not e:
            continue
        try:
            _EMAIL.validate_python(e)
        except ValidationError:
            raise HTTPException(status_code=422, detail=f"E-mail inválido: {e}.")
        if e not in caixas:
            caixas.append(e)
    if len(caixas) > MAX_EMAILS:
        raise HTTPException(status_code=422, detail=f"No máximo {MAX_EMAILS} e-mails.")
    desconhecidos = sorted(set(tipos) - set(TIPOS))
    if desconhecidos:
        raise HTTPException(status_code=422, detail=f"Aviso desconhecido: {', '.join(desconhecidos)}.")
    escolhidos = [k for k in TIPOS if k in tipos]
    # 🔑 187 (05/12/2026, pedido do dono: "cada notificação da casa poder ir para um número diferente"): para cada tipo
    # marcado, os telefones que recebem — só os da lista. Tipo sem escolha (ou com todos) fica de fora: recebe todos.
    # 🔑 201: o mesmo para os e-mails; e um canal pode ficar VAZIO para o tipo (só por e-mail, ou só por WhatsApp),
    # desde que sobre ao menos um destino no total.
    so_digitos = lambda f: re.sub(r"\D", "", f or "")  # noqa: E731
    minusculo = lambda f: (f or "").strip().lower()  # noqa: E731
    rotas: dict[str, list[str]] = {}
    rotas_email: dict[str, list[str]] = {}
    for tipo in escolhidos:
        fones = _rota((destinos or {}).get(tipo), limpos, so_digitos)
        caixas_t = _rota((destinos_email or {}).get(tipo), caixas, minusculo)
        total = (len(limpos) if fones is None else len(fones)) + (len(caixas) if caixas_t is None else len(caixas_t))
        if (limpos or caixas) and not total:
            raise HTTPException(status_code=422,
                                detail=f"{TIPOS[tipo]}: escolha ao menos um telefone ou e-mail.")
        if fones is not None:
            rotas[tipo] = fones
        if caixas_t is not None:
            rotas_email[tipo] = caixas_t
    cur.execute(
        """INSERT INTO loja_notificacoes (id_unidade, telefones, tipos, destinos, emails, destinos_email, horarios,
                                          nomes, atualizado_por)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
           ON CONFLICT (id_unidade) DO UPDATE SET telefones = EXCLUDED.telefones, tipos = EXCLUDED.tipos,
                                                  destinos = EXCLUDED.destinos, emails = EXCLUDED.emails,
                                                  destinos_email = EXCLUDED.destinos_email,
                                                  horarios = loja_notificacoes.horarios || EXCLUDED.horarios,
                                                  nomes = EXCLUDED.nomes,
                                                  atualizado_em = now(), atualizado_por = EXCLUDED.atualizado_por""",
        (id_unidade, limpos, escolhidos, json.dumps(rotas), caixas, json.dumps(rotas_email), json.dumps(horas),
         json.dumps(_nomes(nomes, limpos, caixas)), id_usuario))
    return configuracao(cur, id_unidade)


def _nomes(nomes: dict[str, str] | None, telefones: list[str], emails: list[str]) -> dict[str, str]:
    """207: só o nome de quem continua na lista; a chave chega como foi digitada (com máscara, maiúscula) e é limpa
    do mesmo jeito que os contatos. Nome vazio não fica."""
    fica: dict[str, str] = {}
    for k, v in (nomes or {}).items():
        nome = " ".join((v or "").split())[:60]
        chave = (k or "").strip().lower() if "@" in (k or "") else "".join(c for c in (k or "") if c.isdigit())
        if nome and (chave in telefones or chave in emails):
            fica[chave] = nome
    return fica


def _loja(cur, id_unidade: int) -> str:
    cur.execute("SELECT coalesce(nullif(apelido, ''), nome) AS n FROM unidades WHERE id = %s", (id_unidade,))
    r = cur.fetchone()
    return r["n"] if r else "loja"


def _texto(t: str, limite: int = 900) -> str:
    """Variável de modelo: uma linha só (a Meta recusa quebra de linha e espaço repetido)."""
    t = re.sub(r"\s+", " ", t or "").strip()
    return t if len(t) <= limite else t[:limite - 1].rstrip() + "…"


def loja(cur, id_unidade: int) -> str:
    """O nome curto da loja, já limpo para variável de modelo."""
    return _texto(_loja(cur, id_unidade), 60)


def avisar(cur, id_unidade: int, tipo: str, variaveis: list, chave: str, detalhe=None) -> int:
    """Põe o aviso na fila para cada telefone da loja — se o tipo está marcado e o aviso ALERTA_LOJA, ligado.

    `variaveis` na ordem de `MODELOS[tipo]["variaveis"]` (185: cada tipo tem o seu modelo na Meta).
    `chave` identifica o fato (a reserva 12, a remessa 30): a mesma não entra duas vezes. Devolve quantas entraram.
    `detalhe` (206): texto a mais SÓ no e-mail (a lista das reservas do dia) — no WhatsApp não cabe.
    Pode vir como função (sem argumentos): só é montado se houver e-mail, e DENTRO do savepoint — um erro ao
    montá-lo não derruba o fato (o pedido do site, 14/12/2026).
    ⚠️ Nunca levanta: é chamado na transação de outra coisa (a reserva, a remessa), e um aviso que falha não pode
    desfazer o fato.
    """
    # ⚠️ Savepoint: no Postgres, um erro dentro da transação a deixa ABORTADA — engolir a exceção sem voltar ao
    # savepoint faria a reserva/remessa falhar no comando seguinte.
    cur.execute("SAVEPOINT notificacao_loja")
    try:
        cur.execute("""SELECT telefones, tipos, destinos, emails, destinos_email
                         FROM loja_notificacoes WHERE id_unidade = %s""", (id_unidade,))
        r = cur.fetchone()
        n = 0
        if r and tipo in (r["tipos"] or []) and (r["telefones"] or r["emails"]):
            vs = [_texto(str(v), 200) for v in variaveis]
            if len(vs) != len(MODELOS[tipo]["variaveis"]):
                raise ValueError(f"{tipo}: {len(vs)} variáveis, o modelo pede {len(MODELOS[tipo]['variaveis'])}")
            texto = montar(tipo, vs)
            # 187: o tipo com destino próprio vai só para os telefones dele (que ainda estão na lista); 201: a lista
            # pode ser vazia (o aviso que vai só por e-mail).
            rotas = r.get("destinos") or {}
            fones = [t for t in rotas[tipo] if t in r["telefones"]] if tipo in rotas else r["telefones"]
            for tel in fones:
                n += whatsapp.enfileirar(cur, id_unidade, EVENTO, f"{tipo}:{chave}:{tel}", tel, vs,
                                         modelo=MODELOS[tipo]["modelo"], texto=texto)
            # 201: o e-mail entra na fila; o laço manda, fora desta transação.
            rotas_e = r.get("destinos_email") or {}
            caixas = [e for e in rotas_e[tipo] if e in r["emails"]] if tipo in rotas_e else r["emails"]
            if caixas and callable(detalhe):
                detalhe = detalhe()
            for para in caixas:
                cur.execute(
                    """INSERT INTO notificacao_emails (id_unidade, tipo, chave, para, assunto, texto)
                       VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (id_unidade, chave) DO NOTHING""",
                    (id_unidade, tipo, f"{tipo}:{chave}:{para}", para,
                     f"{TIPOS[tipo]} — {_texto(_loja(cur, id_unidade), 60)}",
                     texto + (f"\n\n{detalhe}" if detalhe else "")))
                n += cur.rowcount
        cur.execute("RELEASE SAVEPOINT notificacao_loja")
        return n
    except Exception as e:  # noqa: BLE001
        cur.execute("ROLLBACK TO SAVEPOINT notificacao_loja")
        try:
            from services import erros
            erros.registrar("notificacoes_loja", e)
        except Exception:  # noqa: BLE001
            pass
        return 0


def varrer(cur) -> int:
    """Os alertas da central, loja por loja: avisa o que AUMENTOU desde o último aviso. Idempotente."""
    # 201: a loja entra com WhatsApp (aviso ligado e telefones) OU com e-mails.
    cur.execute("""SELECT n.id_unidade, n.tipos FROM loja_notificacoes n
                    LEFT JOIN whatsapp_avisos a ON a.id_unidade = n.id_unidade AND a.evento = %s AND a.ativo
                   WHERE (a.id_unidade IS NOT NULL AND cardinality(n.telefones) > 0)
                      OR cardinality(n.emails) > 0""", (EVENTO,))
    lojas = [dict(r) for r in cur.fetchall()]
    n = 0
    for l in lojas:
        marcados = [t for t in (l["tipos"] or []) if t in DA_CENTRAL]
        if not marcados:
            continue
        atuais = {a["chave"]: a for a in alertas.levantar(cur, l["id_unidade"])}
        cur.execute("SELECT chave, quantidade FROM loja_notificacoes_estado WHERE id_unidade = %s", (l["id_unidade"],))
        antes = {r["chave"]: r["quantidade"] for r in cur.fetchall()}
        for chave in marcados:
            a = atuais.get(chave)
            q = int(a["quantidade"]) if a else 0
            if a and q > antes.get(chave, 0):
                n += avisar(cur, l["id_unidade"], chave, [loja(cur, l["id_unidade"]), q],
                            f"{q}:{whatsapp.agora_da_casa():%Y%m%d%H%M}")
            if q != antes.get(chave, 0):
                cur.execute(
                    """INSERT INTO loja_notificacoes_estado (id_unidade, chave, quantidade, notificado_em)
                       VALUES (%s, %s, %s, CASE WHEN %s THEN now() END)
                       ON CONFLICT (id_unidade, chave) DO UPDATE
                           SET quantidade = EXCLUDED.quantidade,
                               notificado_em = coalesce(EXCLUDED.notificado_em, loja_notificacoes_estado.notificado_em)""",
                    (l["id_unidade"], chave, q, q > antes.get(chave, 0)))
    return n


# ---------------------------------------------------------------- 206: os resumos do dia, na hora marcada
def _resumo_reservas(cur, id_unidade: int, dia) -> tuple[list, str] | None:
    from services.reservas_agenda import VIVOS
    cur.execute("""SELECT hora, pessoas, nome, status, observacao_cliente FROM reservas
                    WHERE id_unidade = %s AND data = %s AND status = ANY(%s)
                    ORDER BY hora NULLS LAST, id""", (id_unidade, dia, list(VIVOS)))
    rs = [dict(r) for r in cur.fetchall()]
    if not rs:
        return None
    pessoas = sum(int(r["pessoas"] or 0) for r in rs)
    primeira = next((r["hora"] for r in rs if r["hora"]), None)
    linhas = [f"{r['hora']:%H:%M} · {r['nome'] or 'sem nome'} · {r['pessoas']} pessoa(s)"
              + (f" · {r['observacao_cliente']}" if r["observacao_cliente"] else "")
              if r["hora"] else f"sem hora · {r['nome']} · {r['pessoas']} pessoa(s)" for r in rs]
    return ([loja(cur, id_unidade), len(rs), pessoas, f"{primeira:%H:%M}" if primeira else "hora a definir"],
            "Reservas de hoje:\n" + "\n".join(linhas))


def _resumo_entregas(cur, id_unidade: int, dia) -> tuple[list, str] | None:
    cur.execute("""SELECT numero, nome, para_quando, endereco, total, situacao FROM pedidos
                    WHERE id_unidade = %s AND modo = 'ENTREGA'
                      AND (para_quando AT TIME ZONE 'America/Sao_Paulo')::date = %s
                      AND situacao NOT IN ('RECUSADO', 'CANCELADO')
                    ORDER BY para_quando, id""", (id_unidade, dia))
    ps = [dict(r) for r in cur.fetchall()]
    if not ps:
        return None
    fuso = whatsapp.agora_da_casa().tzinfo
    hora = lambda p: p["para_quando"].astimezone(fuso).strftime("%H:%M")  # noqa: E731
    linhas = [f"{hora(p)} · pedido nº {p['numero']} · {p['nome'] or 'sem nome'}"
              + (f" · {_texto(p['endereco'], 120)}" if p["endereco"] else "") + f" · R$ {p['total']:.2f}".replace(".", ",")
              for p in ps]
    return ([loja(cur, id_unidade), len(ps), hora(ps[0])], "Entregas de hoje:\n" + "\n".join(linhas))


def _resumo_receber(cur, id_unidade: int, dia) -> tuple[list, str] | None:
    """🔑 219 (etapa 4: "saldo a receber hoje — lista dos pedidos com pagamento na entrega"): os títulos de pedido que
    travam a entrega e vencem hoje (o restante, o total na entrega)."""
    cur.execute("""SELECT p.numero, p.nome, p.para_quando, p.modo, sum(t.valor) AS valor
                     FROM contas_receber t JOIN pedidos p ON p.id = t.id_pedido
                    WHERE t.id_unidade = %s AND t.situacao = 'ABERTO' AND t.trava_entrega AND t.vencimento = %s
                      AND p.situacao = 'CONFIRMADO'
                    GROUP BY p.id ORDER BY p.para_quando, p.id""", (id_unidade, dia))
    ps = [dict(r) for r in cur.fetchall()]
    if not ps:
        return None
    fuso = whatsapp.agora_da_casa().tzinfo
    brl = lambda v: f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")  # noqa: E731
    linhas = [f"{p['para_quando'].astimezone(fuso):%H:%M} · pedido nº {p['numero']} · {p['nome'] or 'sem nome'} · "
              f"{'entrega' if p['modo'] == 'ENTREGA' else 'retirada'} · R$ {brl(p['valor'])}" for p in ps]
    return ([loja(cur, id_unidade), len(ps), brl(sum(p["valor"] for p in ps))],
            "A receber hoje:\n" + "\n".join(linhas))


_RESUMOS = {"resumo_reservas": _resumo_reservas, "resumo_entregas": _resumo_entregas,
            "resumo_receber": _resumo_receber}


def varrer_agendados(cur, agora=None) -> int:
    """Os resumos do dia: na janela da hora marcada de cada loja, uma vez por dia (a chave é a data). Idempotente."""
    from datetime import datetime, timedelta
    agora = agora or whatsapp.agora_da_casa()
    cur.execute("""SELECT n.id_unidade, n.tipos, n.horarios FROM loja_notificacoes n
                    LEFT JOIN whatsapp_avisos a ON a.id_unidade = n.id_unidade AND a.evento = %s AND a.ativo
                   WHERE ((a.id_unidade IS NOT NULL AND cardinality(n.telefones) > 0) OR cardinality(n.emails) > 0)
                     AND n.tipos && %s""", (EVENTO, list(AGENDADOS)))
    n = 0
    for l in [dict(r) for r in cur.fetchall()]:
        for tipo in [t for t in l["tipos"] if t in AGENDADOS]:
            hh, mm = map(int, (l["horarios"] or {}).get(tipo, HORA_PADRAO).split(":"))
            inicio = agora.replace(hour=hh, minute=mm, second=0, microsecond=0)
            if not (inicio <= agora < inicio + timedelta(minutes=JANELA_MIN)):
                continue
            r = _RESUMOS[tipo](cur, l["id_unidade"], agora.date())
            if r:
                n += avisar(cur, l["id_unidade"], tipo, r[0], f"{agora.date():%Y%m%d}", detalhe=r[1])
    return n


# ---------------------------------------------------------------- 201: o envio dos e-mails
def _rodape(cur) -> str:
    from services import marca
    return (f"\n\n—\nAviso automático do sistema de gestão da {marca.nome_da_casa(cur)}. "
            "Para mudar quem recebe, use Administração ▸ Notificações ▸ Notificações da loja.")


def processar_emails(limite: int = 20) -> int:
    """Manda os e-mails da fila. Chamado pelo laço do WhatsApp, a cada 30 s. Devolve quantos saíram (ou simulados).

    🔴 Em TRÊS tempos, e o SMTP fica fora de transação (1.3.15): (1) pega a fila e marca ENVIANDO, montando as
    mensagens; (2) fecha a transação e manda; (3) grava o resultado. ENVIANDO esquecido (o processo caiu no meio) volta
    à fila depois de 10 minutos. Falha: volta à fila até a terceira tentativa, e então FALHOU com o motivo.
    ⚠️ Nada aqui levanta: é o laço.
    """
    from services import email
    try:
        with get_cursor() as cur:
            cur.execute("""UPDATE notificacao_emails SET status = 'FILA'
                            WHERE status = 'ENVIANDO' AND tentada_em < now() - interval '10 minutes'""")
            cur.execute("""SELECT id, para, assunto, texto FROM notificacao_emails
                            WHERE status = 'FILA' AND (tentada_em IS NULL OR tentada_em < now() - interval '5 minutes')
                            ORDER BY id LIMIT %s FOR UPDATE SKIP LOCKED""", (limite,))
            fila = [dict(x) for x in cur.fetchall()]
            if not fila:
                return 0
            cur.execute("""UPDATE notificacao_emails SET status = 'ENVIANDO', tentativas = tentativas + 1,
                                  tentada_em = now() WHERE id = ANY(%s)""", ([f["id"] for f in fila],))
            rodape = _rodape(cur)
            prontas = [(f["id"], *email.preparar(cur, f["para"], f["assunto"], f["texto"] + rodape)) for f in fila]
    except Exception as e:  # noqa: BLE001
        from services import erros
        erros.registrar("notificacoes_email", e)
        return 0
    feitos = 0
    resultados = []
    for id_email, cfg, msg in prontas:
        try:
            r = email.despachar(cfg, msg)
            resultados.append((id_email, "ENVIADO" if r["modo"] == "real" else "SIMULADO", None))
            feitos += 1
        except Exception as e:  # noqa: BLE001
            motivo = getattr(e, "mensagem", None) or str(e) or e.__class__.__name__
            resultados.append((id_email, None, motivo[:500]))
    try:
        with get_cursor() as cur:
            for id_email, status, erro in resultados:
                if status:
                    cur.execute("""UPDATE notificacao_emails SET status = %s, erro = NULL, enviada_em = now()
                                    WHERE id = %s""", (status, id_email))
                else:
                    cur.execute("""UPDATE notificacao_emails
                                      SET status = CASE WHEN tentativas >= %s THEN 'FALHOU' ELSE 'FILA' END, erro = %s
                                    WHERE id = %s""", (TENTATIVAS_EMAIL, erro, id_email))
    except Exception as e:  # noqa: BLE001
        from services import erros
        erros.registrar("notificacoes_email", e)
    return feitos
