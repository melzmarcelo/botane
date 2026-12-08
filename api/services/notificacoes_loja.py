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
"""

import json
import re

from fastapi import HTTPException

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
}
# Os da central de alertas (a chave é a de `alertas.levantar`).
DA_CENTRAL = {
    "gondolas.ruptura": "Gôndola vazia ou no ponto de reposição",
    "compras.ordem_aguardando": "Ordem de compra aguardando aprovação",
    "compras.ordem_a_comprar": "Ordem de compra esperando ser comprada",
    "vales.comprovante": "Vale do site com comprovante para conferir",
    "pedidos.parados": "Pedido do site sem resposta há 15 minutos",
    "pedidos.sem_pdv": "Pedido confirmado e não lançado no PDV",
    "estoque.negativo": "Produto com saldo negativo",
    "estoque.minimo": "Produto abaixo do estoque mínimo",
    "estoque.vencido": "Lote vencido no estoque",
    "inventario.terminado": "Contagem de inventário terminada, esperando fechar",
    "integracao.pdv": "A busca das vendas no PDV falhou",
    "etiquetas.vencidas": "Etiqueta vencida",
    "patrimonio.critico_parado": "Equipamento crítico parado",
}
TIPOS = {**NA_HORA, **DA_CENTRAL}
MAX_TELEFONES = 5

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
                                   "Veja em WhatsApp, aba Envios, e responda pelo número de atendimento."},
    "gondolas.ruptura": {"modelo": "botane_loja_gondola",
                         "texto": _ALERTA + "produto(s) estão com a gôndola vazia ou no ponto de reposição. Faça a "
                                            "reposição pelo sistema."},
    "compras.ordem_aguardando": {"modelo": "botane_loja_ordem_aprovar",
                                 "texto": _ALERTA + "item(ns) da ordem de compra aguardam aprovação. Aprove ou recuse "
                                                    "no sistema."},
    "compras.ordem_a_comprar": {"modelo": "botane_loja_ordem_comprar",
                                "texto": _ALERTA + "item(ns) aprovados da ordem de compra aguardam a compra. Registre a "
                                                   "compra no sistema."},
    "vales.comprovante": {"modelo": "botane_loja_vale_comprovante",
                          "texto": _ALERTA + "vale(s) vendido(s) pelo site têm comprovante de pagamento para conferir. "
                                             "Confira no sistema."},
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
    cur.execute("SELECT telefones, tipos, destinos FROM loja_notificacoes WHERE id_unidade = %s", (id_unidade,))
    r = cur.fetchone() or {}
    aviso = whatsapp._avisos(cur, id_unidade)[EVENTO]
    return {"ligado": aviso["ativo"],
            "telefones": list(r.get("telefones") or []), "tipos": list(r.get("tipos") or []),
            # 187: para cada tipo, quais telefones recebem (tipo ausente = todos).
            "destinos": dict(r.get("destinos") or {}),
            "opcoes": [{"tipo": k, "nome": v, "quando": "na hora" if k in NA_HORA else "central de alertas",
                        "modelo": MODELOS[k]["modelo"], "texto_do_modelo": MODELOS[k]["texto"]}
                       for k, v in TIPOS.items()]}


def salvar(cur, id_unidade: int, telefones: list[str], tipos: list[str], id_usuario: int,
           destinos: dict[str, list[str]] | None = None) -> dict:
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
    desconhecidos = sorted(set(tipos) - set(TIPOS))
    if desconhecidos:
        raise HTTPException(status_code=422, detail=f"Aviso desconhecido: {', '.join(desconhecidos)}.")
    escolhidos = [k for k in TIPOS if k in tipos]
    # 🔑 187 (05/12/2026, pedido do dono: "cada notificação da casa poder ir para um número diferente"): para cada tipo
    # marcado, os telefones que recebem — só os da lista. Tipo sem escolha (ou com todos) fica de fora: recebe todos.
    rotas: dict[str, list[str]] = {}
    for tipo, fones in (destinos or {}).items():
        if tipo not in escolhidos:
            continue
        sel = [d for d in dict.fromkeys(re.sub(r"\D", "", f or "") for f in fones) if d in limpos]
        if not sel:
            raise HTTPException(status_code=422, detail=f"{TIPOS[tipo]}: escolha ao menos um telefone.")
        if len(sel) < len(limpos):
            rotas[tipo] = sel
    cur.execute(
        """INSERT INTO loja_notificacoes (id_unidade, telefones, tipos, destinos, atualizado_por)
           VALUES (%s, %s, %s, %s, %s)
           ON CONFLICT (id_unidade) DO UPDATE SET telefones = EXCLUDED.telefones, tipos = EXCLUDED.tipos,
                                                  destinos = EXCLUDED.destinos,
                                                  atualizado_em = now(), atualizado_por = EXCLUDED.atualizado_por""",
        (id_unidade, limpos, escolhidos, json.dumps(rotas), id_usuario))
    return configuracao(cur, id_unidade)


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


def avisar(cur, id_unidade: int, tipo: str, variaveis: list, chave: str) -> int:
    """Põe o aviso na fila para cada telefone da loja — se o tipo está marcado e o aviso ALERTA_LOJA, ligado.

    `variaveis` na ordem de `MODELOS[tipo]["variaveis"]` (185: cada tipo tem o seu modelo na Meta).
    `chave` identifica o fato (a reserva 12, a remessa 30): a mesma não entra duas vezes. Devolve quantas entraram.
    ⚠️ Nunca levanta: é chamado na transação de outra coisa (a reserva, a remessa), e um aviso que falha não pode
    desfazer o fato.
    """
    # ⚠️ Savepoint: no Postgres, um erro dentro da transação a deixa ABORTADA — engolir a exceção sem voltar ao
    # savepoint faria a reserva/remessa falhar no comando seguinte.
    cur.execute("SAVEPOINT notificacao_loja")
    try:
        cur.execute("SELECT telefones, tipos, destinos FROM loja_notificacoes WHERE id_unidade = %s", (id_unidade,))
        r = cur.fetchone()
        n = 0
        if r and tipo in (r["tipos"] or []) and r["telefones"]:
            vs = [_texto(str(v), 200) for v in variaveis]
            if len(vs) != len(MODELOS[tipo]["variaveis"]):
                raise ValueError(f"{tipo}: {len(vs)} variáveis, o modelo pede {len(MODELOS[tipo]['variaveis'])}")
            # 187: o tipo com destino próprio vai só para os telefones dele (que ainda estão na lista).
            rota = [t for t in ((r.get("destinos") or {}).get(tipo) or []) if t in r["telefones"]]
            for tel in (rota or r["telefones"]):
                n += whatsapp.enfileirar(cur, id_unidade, EVENTO, f"{tipo}:{chave}:{tel}", tel, vs,
                                         modelo=MODELOS[tipo]["modelo"], texto=montar(tipo, vs))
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
    cur.execute("""SELECT n.id_unidade, n.tipos FROM loja_notificacoes n
                    JOIN whatsapp_avisos a ON a.id_unidade = n.id_unidade AND a.evento = %s AND a.ativo
                   WHERE cardinality(n.telefones) > 0""", (EVENTO,))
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
