"""Notificações para o WhatsApp da LOJA (migração 184, 04/12/2026).

🔑 Pedido do dono: *"notificações para o número da loja, para informar diversos alertas que podemos configurar,
sendo tudo isto no mesmo modelo: reserva de mesa, problemas com produto na gôndola, ordem de compra, transferências
etc."*

- **Um modelo só** (`ALERTA_LOJA` em `whatsapp.EVENTOS`, "Aviso automático do {{1}}: {{2}}. Confira…"): o liga/desliga, o nome do modelo e o
  número por onde sai ficam na aba WhatsApp, como os outros avisos. Aqui: os TELEFONES que recebem e os TIPOS.
- Dois jeitos de nascer um aviso:
  * **na hora** (`avisar`): reserva nova pelo site, pedido novo pelo site, remessa a caminho, solicitação de outra loja;
  * **pela central de alertas** (`varrer`, a cada 10 min no laço do WhatsApp): o mesmo `alertas.levantar` da tela de
    Alertas. ⚠️ Só avisa quando a quantidade AUMENTA (`loja_notificacoes_estado`): a gôndola que continua vazia não
    manda de novo a cada 10 minutos; a que esvaziou outro item, manda.
⚠️ A mensagem é dentro da janela da Meta só se a loja tiver número CONECTADO: sem ele, nada entra na fila (o mesmo
`whatsapp.enfileirar`).
"""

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


def configuracao(cur, id_unidade: int) -> dict:
    cur.execute("SELECT telefones, tipos FROM loja_notificacoes WHERE id_unidade = %s", (id_unidade,))
    r = cur.fetchone() or {}
    aviso = whatsapp._avisos(cur, id_unidade)[EVENTO]
    return {"ligado": aviso["ativo"], "modelo": aviso["modelo"],
            "texto_do_modelo": whatsapp.EVENTOS[EVENTO]["texto"],
            "telefones": list(r.get("telefones") or []), "tipos": list(r.get("tipos") or []),
            "opcoes": [{"tipo": k, "nome": v, "quando": "na hora" if k in NA_HORA else "central de alertas"}
                       for k, v in TIPOS.items()]}


def salvar(cur, id_unidade: int, telefones: list[str], tipos: list[str], id_usuario: int) -> dict:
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
    cur.execute(
        """INSERT INTO loja_notificacoes (id_unidade, telefones, tipos, atualizado_por)
           VALUES (%s, %s, %s, %s)
           ON CONFLICT (id_unidade) DO UPDATE SET telefones = EXCLUDED.telefones, tipos = EXCLUDED.tipos,
                                                  atualizado_em = now(), atualizado_por = EXCLUDED.atualizado_por""",
        (id_unidade, limpos, escolhidos, id_usuario))
    return configuracao(cur, id_unidade)


def _loja(cur, id_unidade: int) -> str:
    cur.execute("SELECT coalesce(nullif(apelido, ''), nome) AS n FROM unidades WHERE id = %s", (id_unidade,))
    r = cur.fetchone()
    return r["n"] if r else "loja"


def _texto(t: str, limite: int = 900) -> str:
    """Variável de modelo: uma linha só (a Meta recusa quebra de linha e espaço repetido)."""
    t = re.sub(r"\s+", " ", t or "").strip()
    return t if len(t) <= limite else t[:limite - 1].rstrip() + "…"


def avisar(cur, id_unidade: int, tipo: str, texto: str, chave: str) -> int:
    """Põe o aviso na fila para cada telefone da loja — se o tipo está marcado e o aviso ALERTA_LOJA, ligado.

    `chave` identifica o fato (a reserva 12, a remessa 30): a mesma não entra duas vezes. Devolve quantas entraram.
    ⚠️ Nunca levanta: é chamado na transação de outra coisa (a reserva, a remessa), e um aviso que falha não pode
    desfazer o fato.
    """
    # ⚠️ Savepoint: no Postgres, um erro dentro da transação a deixa ABORTADA — engolir a exceção sem voltar ao
    # savepoint faria a reserva/remessa falhar no comando seguinte.
    cur.execute("SAVEPOINT notificacao_loja")
    try:
        cur.execute("SELECT telefones, tipos FROM loja_notificacoes WHERE id_unidade = %s", (id_unidade,))
        r = cur.fetchone()
        n = 0
        if r and tipo in (r["tipos"] or []) and r["telefones"]:
            loja = _texto(_loja(cur, id_unidade), 60)
            for tel in r["telefones"]:
                n += whatsapp.enfileirar(cur, id_unidade, EVENTO, f"{tipo}:{chave}:{tel}", tel,
                                         [loja, _texto(texto)])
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
                texto = f"{a['titulo']}: {q}. {a['detalhe']}"
                n += avisar(cur, l["id_unidade"], chave, texto, f"{q}:{whatsapp.agora_da_casa():%Y%m%d%H%M}")
            if q != antes.get(chave, 0):
                cur.execute(
                    """INSERT INTO loja_notificacoes_estado (id_unidade, chave, quantidade, notificado_em)
                       VALUES (%s, %s, %s, CASE WHEN %s THEN now() END)
                       ON CONFLICT (id_unidade, chave) DO UPDATE
                           SET quantidade = EXCLUDED.quantidade,
                               notificado_em = coalesce(EXCLUDED.notificado_em, loja_notificacoes_estado.notificado_em)""",
                    (l["id_unidade"], chave, q, q > antes.get(chave, 0)))
    return n
