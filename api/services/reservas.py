"""Reservas — a configuração da loja e o salão: horários, permanência e mesas.

O módulo inteiro é ligado por `parametros.reservas_ligado`, uma loja de cada
vez. Este arquivo cuida das duas telas que descrevem a casa: **quando** ela
atende (janela de funcionamento e permanência) e **onde** as pessoas sentam
(salões, mesas e lugares). A regra de disponibilidade, que consome as duas, vem
a seguir.

🔑 **Por que a permanência é o coração de uma tela de configuração.** Ela não
descreve a casa, ela DECIDE disponibilidade: é o que diz quando a mesa das 12h
volta a aparecer como livre. Curta demais vende mesa que ainda está ocupada;
longa demais recusa mesa vazia. Nenhum dos dois erros aparece na tela — os dois
aparecem no salão.

⚠️ **`dia_semana` é ISO: 1 = segunda … 7 = domingo.** É o mesmo formato de
`parametros.fechamento_dia_semana`, que já existia neste sistema, e o que
`extract(isodow from data)` devolve. NÃO é o `dow` do Postgres (0 = domingo) nem
o `Date.getDay()` do JavaScript. Duas convenções de dia da semana no mesmo
sistema não dão erro em lugar nenhum: só marcam no dia errado.
"""

from datetime import date

from fastapi import HTTPException

from database import get_cursor  # noqa: F401  (re-exportado para quem importa daqui)

# 1 = segunda … 7 = domingo, na ordem em que a tela mostra.
DIAS = ((1, "Segunda"), (2, "Terça"), (3, "Quarta"), (4, "Quinta"),
        (5, "Sexta"), (6, "Sábado"), (7, "Domingo"))

# ⚠️ **Toda loja nasce FECHADA em todos os dias**, e é deliberado. O contrário —
# semear "segunda a sábado, 9h às 18h" — faria a casa ligar o módulo e a agenda
# passar a afirmar um horário que ninguém conferiu. Fechado não afirma nada e
# manda a pessoa exatamente para onde ela precisa ir: a tela de configuração,
# que diz o que falta.
_HORARIO_PADRAO = {"aberto": False, "abre": "09:00", "fecha": "18:00",
                   "ultima_reserva": "17:00"}

# ⚠️ As faixas de permanência JÁ nascem preenchidas, ao contrário dos dias. Elas
# não afirmam que a casa abre: só dizem quanto tempo uma refeição dura, o que é
# parecido em toda casa e é editável. Nascer vazio esconderia o conceito —
# ninguém procura uma tabela que não está lá.
_FAIXAS_PADRAO = (
    ("Café da manhã", "09:00", "11:00", 60),
    ("Almoço", "11:00", "15:00", 90),
    ("Lanche da tarde", "15:00", "23:59", 60),
)


def ligado(cur, id_unidade: int) -> bool:
    """Esta loja tem Reservas? Loja sem linha em `parametros` responde não.

    ⚠️ Loja sem linha não é erro: a linha nasce na primeira visita à tela de
    parâmetros. Sem ela vale o padrão do banco, que é desligado.
    """
    cur.execute("SELECT reservas_ligado FROM parametros WHERE id_unidade = %s", (id_unidade,))
    linha = cur.fetchone()
    return bool(linha and linha["reservas_ligado"])


def ligado_em_alguma_loja(cur) -> bool:
    """Alguma loja da casa tem Reservas ligado?

    🔑 **É esta a pergunta que o catálogo de permissões faz, e não "a loja
    ATUAL".** Papel é global — não tem loja —, então esconder `reservas.*`
    porque a loja do seletor não usa o módulo faria o catálogo de permissões
    mudar conforme a loja escolhida, e um papel montado numa loja pareceria
    quebrado na outra.
    """
    # ⚠️ (09/12/2026) Só loja ATIVA: uma loja desativada com o módulo ligado (as filiais das suítes, ou uma loja
    # que fechou) mantinha as chaves de Reserva no catálogo com todas as lojas reais desligadas.
    cur.execute("""SELECT 1 FROM parametros p JOIN unidades u ON u.id = p.id_unidade
                    WHERE p.reservas_ligado AND u.ativo LIMIT 1""")
    return cur.fetchone() is not None


def _garantir(cur, id_unidade: int) -> None:
    """Cria a configuração desta loja se ela ainda não existe.

    ⚠️ **Preguiçoso de propósito**, como `parametros`: semear na criação da loja
    obrigaria a lembrar disto em dois lugares, e o segundo lugar nasceria sem.
    Aqui, a primeira visita à tela resolve — inclusive para as lojas que já
    existiam antes do módulo.
    """
    cur.execute(
        "INSERT INTO reserva_config (id_unidade) VALUES (%s) ON CONFLICT DO NOTHING",
        (id_unidade,),
    )
    # Os sete dias sempre existem: a tela mostra a semana inteira, e dia que
    # falta na tabela seria dia que some da tela.
    for dia, _nome in DIAS:
        cur.execute(
            """INSERT INTO reserva_horarios (id_unidade, dia_semana, aberto, abre, fecha,
                                             ultima_reserva)
               VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING""",
            (id_unidade, dia, _HORARIO_PADRAO["aberto"], _HORARIO_PADRAO["abre"],
             _HORARIO_PADRAO["fecha"], _HORARIO_PADRAO["ultima_reserva"]),
        )
    # ⚠️ As faixas só são semeadas quando NÃO HÁ NENHUMA. Semear uma a uma com
    # `ON CONFLICT` faria a faixa que a casa apagou de propósito voltar sozinha
    # na visita seguinte — e ninguém entenderia por quê.
    cur.execute("SELECT count(*) AS n FROM reserva_permanencias WHERE id_unidade = %s",
                (id_unidade,))
    if cur.fetchone()["n"] == 0:
        for nome, de, ate, minutos in _FAIXAS_PADRAO:
            cur.execute(
                """INSERT INTO reserva_permanencias (id_unidade, nome, de, ate, minutos)
                   VALUES (%s, %s, %s, %s, %s)""",
                (id_unidade, nome, de, ate, minutos),
            )


def _hm(valor) -> str | None:
    """`time` do banco vira "HH:MM" — que é o que o `<input type=time>` fala."""
    return valor.strftime("%H:%M") if valor is not None else None


# ---------------------------------------------------------------- o salão


def _mesas_vivas(cur, id_unidade: int, dia: date | None = None,
                 origem: str | None = None) -> list[dict]:
    """As mesas que contam: ativas, em salão ativo — e que atende NESTE dia.

    ⚠️ **As duas condições, e não só a da mesa.** Desligar o salão é o jeito de
    tirar a Varanda do inverno sem mexer em mesa por mesa — se a consulta
    olhasse só `mesas.ativo`, o salão desligado continuaria recebendo reserva e
    ninguém entenderia por quê.

    🔑 **`dia` e `origem` (migração 109).** Com `dia`, só entram os salões que
    atendem naquele dia da semana — o mezanino de sexta a domingo deixa de
    depender de alguém ligar na sexta. Com `origem="SITE"`, saem os salões que a
    recepção usa mas o site não oferece.
    ⚠️ **Sem `dia`, a pergunta é sobre o CADASTRO** ("quantas mesas a casa
    tem"), e todos os salões ativos contam. Quem pergunta sobre um dia —
    disponibilidade, marcar, remarcar — passa o dia, sempre.
    """
    cur.execute(
        """SELECT m.id, m.nome, m.lugares, m.capacidade_max, m.id_salao
             FROM mesas m JOIN saloes s ON s.id = m.id_salao
            WHERE m.id_unidade = %(u)s AND m.ativo AND s.ativo
              AND (%(dow)s::int IS NULL OR %(dow)s::int = ANY(s.dias_semana))
              AND (NOT %(site)s OR s.aceita_site)
            ORDER BY s.ordem, s.nome, m.nome""",
        {"u": id_unidade, "dow": dia.isoweekday() if dia else None,
         "site": origem == "SITE"},
    )
    return [dict(r) for r in cur.fetchall()]


def conjuntos_vivos(cur, id_unidade: int, mesas: list[dict]) -> list[dict]:
    """Os conjuntos que podem ser usados com ESTAS mesas: todas as dele vivas.

    🔑 **O conjunto vale inteiro ou não vale.** Se uma das mesas está desligada,
    num salão que não abre hoje ou fora do site, o conjunto não existe para esta
    pergunta — sentar oito em "05 + 06" com a 06 fora seria sentar oito na 05.
    Por isso recebe as mesas JÁ filtradas, em vez de refazer o filtro: as duas
    listas não têm como divergir.
    """
    vivas = {m["id"] for m in mesas}
    if not vivas:
        return []
    cur.execute(
        """SELECT c.id, c.capacidade, array_agg(i.id_mesa ORDER BY i.id_mesa) AS mesas
             FROM mesa_conjuntos c JOIN mesa_conjunto_itens i ON i.id_conjunto = c.id
            WHERE c.id_unidade = %s
            GROUP BY c.id, c.capacidade
           -- ⚠️ Conjunto que ficou com UMA mesa (apagada por fora da rota) não
           -- vale: seria uma mesa sozinha respondendo pela capacidade do grupo.
           HAVING count(*) >= 2
            ORDER BY c.id""",
        (id_unidade,),
    )
    return [dict(r) for r in cur.fetchall() if set(r["mesas"]) <= vivas]


def maior_grupo(cur, id_unidade: int, dia: date | None = None,
                origem: str | None = None) -> int:
    """Quantas pessoas a maior mesa — ou o maior conjunto — acomoda.

    🔑 **É o número que diz se o teto do site cabe no salão.** Se
    `reserva_config.teto_online` passar dele, quem pedir mais não vai achar
    horário nenhum e **não vai saber por quê**: a tela de disponibilidade não
    tem como explicar que o problema é o cadastro. Foi uma das duas descobertas
    do protótipo, e por isso o servidor devolve este número às duas telas que
    mexem nos termos do problema.

    ⚠️ Usa `capacidade_max`, não `lugares`: é o que a alocação vai usar. Do
    conjunto, a capacidade que a casa INFORMOU — não a soma das mesas.
    """
    vivas = _mesas_vivas(cur, id_unidade, dia, origem)
    return max([m["capacidade_max"] for m in vivas]
               + [c["capacidade"] for c in conjuntos_vivos(cur, id_unidade, vivas)],
               default=0)


def conjuntos(cur, id_unidade: int) -> list[dict]:
    """Todos os conjuntos da loja, com as mesas de cada um — para a tela."""
    cur.execute(
        """SELECT c.id, c.capacidade, m.id AS id_mesa, m.nome, m.id_salao, m.capacidade_max
             FROM mesa_conjuntos c
             JOIN mesa_conjunto_itens i ON i.id_conjunto = c.id
             JOIN mesas m ON m.id = i.id_mesa
            WHERE c.id_unidade = %s ORDER BY c.id, m.nome""",
        (id_unidade,),
    )
    por_id: dict[int, dict] = {}
    for r in cur.fetchall():
        c = por_id.setdefault(r["id"], {"id": r["id"], "capacidade": r["capacidade"],
                                        "mesas": [], "soma_maximos": 0})
        c["mesas"].append({"id": r["id_mesa"], "nome": r["nome"], "id_salao": r["id_salao"]})
        # A soma viaja junto: a tela mostra "acomoda 8 (as mesas somam 10)".
        c["soma_maximos"] += r["capacidade_max"]
    return list(por_id.values())


def criar_conjunto(cur, id_unidade: int, ids_mesas: list[int],
                   capacidade: int | None) -> dict:
    """Junta de 2 a 4 mesas num conjunto, com a capacidade que a casa informar.

    ⚠️ **Sem capacidade, vale a soma dos máximos** — o que a junta em par sempre
    fez. A casa baixa quando sabe que na prática cabem menos.
    ⚠️ **O mesmo grupo de mesas não vira dois conjuntos** (409): com capacidades
    diferentes, qual das duas vale dependeria da ordem em que a consulta os lê.
    """
    ids = sorted(set(ids_mesas))
    cur.execute(
        "SELECT id, capacidade_max FROM mesas WHERE id_unidade = %s AND id = ANY(%s)",
        (id_unidade, ids),
    )
    achadas = cur.fetchall()
    if len(achadas) != len(ids):
        raise HTTPException(status_code=404, detail="Mesa não encontrada")
    cur.execute(
        """SELECT c.id FROM mesa_conjuntos c JOIN mesa_conjunto_itens i ON i.id_conjunto = c.id
            WHERE c.id_unidade = %s
            GROUP BY c.id HAVING array_agg(i.id_mesa ORDER BY i.id_mesa) = %s::int[]""",
        (id_unidade, ids),
    )
    if cur.fetchone():
        raise HTTPException(
            status_code=409,
            detail="Já existe um conjunto com exatamente estas mesas — ajuste a capacidade dele.")
    if capacidade is None:
        capacidade = min(sum(m["capacidade_max"] for m in achadas), 99)
    cur.execute(
        "INSERT INTO mesa_conjuntos (id_unidade, capacidade) VALUES (%s, %s) RETURNING id",
        (id_unidade, capacidade),
    )
    id_conjunto = cur.fetchone()["id"]
    for id_mesa in ids:
        cur.execute("INSERT INTO mesa_conjunto_itens (id_conjunto, id_mesa) VALUES (%s, %s)",
                    (id_conjunto, id_mesa))
    return {"id": id_conjunto, "capacidade": capacidade, "mesas": ids}


def salao(cur, id_unidade: int) -> dict:
    """Os salões desta loja, com as mesas de cada um e os totais."""
    cur.execute(
        """SELECT id, nome, ativo, ordem, dias_semana, aceita_site, observacao
             FROM saloes WHERE id_unidade = %s ORDER BY ordem, nome""",
        (id_unidade,),
    )
    saloes = [dict(r) for r in cur.fetchall()]

    cur.execute(
        """SELECT m.id, m.id_salao, m.nome, m.lugares, m.capacidade_max, m.ativo,
                  m.caracteristicas, m.formato, m.pos_x, m.pos_y
             FROM mesas m WHERE m.id_unidade = %s ORDER BY m.nome""",
        (id_unidade,),
    )
    mesas = [dict(r) for r in cur.fetchall()]

    ativos = {s["id"] for s in saloes if s["ativo"]}
    for s in saloes:
        suas = [m for m in mesas if m["id_salao"] == s["id"]]
        s["mesas"] = len([m for m in suas if m["ativo"]])
        s["lugares"] = sum(m["lugares"] for m in suas if m["ativo"])

    vivas = [m for m in mesas if m["ativo"] and m["id_salao"] in ativos]
    return {
        "saloes": saloes,
        "mesas": mesas,
        "conjuntos": conjuntos(cur, id_unidade),
        "mesas_ativas": len(vivas),
        "lugares": sum(m["lugares"] for m in vivas),
        "capacidade_max": sum(m["capacidade_max"] for m in vivas),
        "maior_grupo": maior_grupo(cur, id_unidade),
        # 🔑 **O que o SITE consegue sentar** (109): salão fora do site não conta
        # para o aviso do teto — "o site aceita 12 e aqui cabem 6" é sobre as
        # mesas que o site enxerga, não sobre as da casa toda.
        "maior_grupo_site": maior_grupo(cur, id_unidade, origem="SITE"),
        # 🔑 **O teto do site viaja junto** (06/10/2026): é a tela do SALÃO que
        # precisa dizer "o site aceita 12 e aqui cabem 6" — quem mexe nas mesas é
        # quem cria o problema, e o aviso só existia na Configuração.
        "teto_online": _teto_online(cur, id_unidade),
    }


def _teto_online(cur, id_unidade: int) -> int | None:
    """O maior grupo que o site aceita, ou nulo se a loja ainda não configurou."""
    cur.execute("SELECT teto_online FROM reserva_config WHERE id_unidade = %s", (id_unidade,))
    linha = cur.fetchone()
    return linha["teto_online"] if linha else None


def onde_sentaria(cur, id_unidade: int, pessoas: int, dia_semana: int | None = None,
                  site: bool = False) -> dict:
    """Onde um grupo de `pessoas` sentaria com o salão VAZIO — a conferência do cadastro.

    🔑 **Pedido do dono (06/10/2026)**, do estudo `docs/salao-estudo.md`: não
    havia como perguntar "onde um grupo de 7 sentaria?" sem criar uma reserva de
    teste. A resposta diz se o cadastro acomoda o grupo e COMO (mesa inteira ou
    conjunto), que é o que se quer ver antes de abrir a casa.

    ⚠️ **A regra é a `alocar` da agenda, chamada com nenhuma mesa presa** — e não
    uma segunda conta escrita aqui. Duas versões divergiriam na primeira mudança,
    e a conferência passaria a prometer o que a disponibilidade não entrega.

    ⚠️ **Salão vazio, de propósito.** Isto confere o CADASTRO, não o dia: se há
    mesa às 20h de sábado é pergunta para a disponibilidade, que sabe das
    reservas. `dia_semana` e `site` (109) escolhem QUAIS salões entram — "e numa
    terça?", "e pelo site?" —, pelo mesmo filtro da disponibilidade.
    """
    # Importado aqui: `reservas_agenda` já importa este módulo.
    from services import reservas_agenda

    # Um dia qualquer com aquele dia da semana: o filtro só olha o `isoweekday`.
    dia = date(2024, 1, dia_semana) if dia_semana else None  # 01/01/2024 foi segunda
    origem = "SITE" if site else None
    vivas = _mesas_vivas(cur, id_unidade, dia, origem)
    grupos = conjuntos_vivos(cur, id_unidade, vivas)
    escolhidas = reservas_agenda.alocar(vivas, set(), pessoas, grupos)
    por_id = {m["id"]: m for m in vivas}
    cur.execute(
        """SELECT m.id, s.nome AS salao FROM mesas m JOIN saloes s ON s.id = m.id_salao
            WHERE m.id_unidade = %s""",
        (id_unidade,),
    )
    salao_de = {r["id"]: r["salao"] for r in cur.fetchall()}
    mesas = [{"id": i, "nome": por_id[i]["nome"], "salao": salao_de.get(i),
              "capacidade_max": por_id[i]["capacidade_max"]} for i in (escolhidas or [])]
    if escolhidas and len(escolhidas) > 1:
        # A capacidade é a do CONJUNTO escolhido, não a soma das mesas dele.
        capacidade = min(c["capacidade"] for c in grupos
                         if c["mesas"] == sorted(escolhidas) and c["capacidade"] >= pessoas)
    else:
        capacidade = sum(m["capacidade_max"] for m in mesas)
    return {
        "pessoas": pessoas,
        "cabe": escolhidas is not None,
        # "mesa" quando uma só serve, "junta" quando precisou de um conjunto.
        "como": None if escolhidas is None else ("mesa" if len(escolhidas) == 1 else "junta"),
        "mesas": mesas,
        "capacidade": capacidade,
        "maior_grupo": maior_grupo(cur, id_unidade, dia, origem),
        "teto_online": _teto_online(cur, id_unidade),
    }


def obter(cur, id_unidade: int) -> dict:
    """A configuração inteira desta loja, pronta para a tela."""
    _garantir(cur, id_unidade)

    cur.execute(
        """SELECT aceita_online, confirmacao, teto_online, tolerancia_min, folga_min,
                  passo_min, antecedencia_min_horas, antecedencia_max_dias, cadastro_completo,
                  fidelidade_ligada, reservas_no_site, fidelidade_no_site,
                  whatsapp_texto, whatsapp_texto_reserva
             FROM reserva_config WHERE id_unidade = %s""",
        (id_unidade,),
    )
    config = dict(cur.fetchone())

    cur.execute(
        """SELECT dia_semana, aberto, abre, fecha, ultima_reserva
             FROM reserva_horarios WHERE id_unidade = %s ORDER BY dia_semana""",
        (id_unidade,),
    )
    nomes = dict(DIAS)
    horarios = [
        {"dia_semana": r["dia_semana"], "nome": nomes.get(r["dia_semana"], "?"),
         "aberto": r["aberto"], "abre": _hm(r["abre"]), "fecha": _hm(r["fecha"]),
         "ultima_reserva": _hm(r["ultima_reserva"])}
        for r in cur.fetchall()
    ]

    cur.execute(
        """SELECT id, nome, de, ate, minutos FROM reserva_permanencias
            WHERE id_unidade = %s ORDER BY de, id""",
        (id_unidade,),
    )
    faixas = [
        {"id": r["id"], "nome": r["nome"], "de": _hm(r["de"]), "ate": _hm(r["ate"]),
         "minutos": r["minutos"]}
        for r in cur.fetchall()
    ]

    cur.execute("""SELECT id, nome, descricao, minutos, padrao FROM reserva_duracoes
                    WHERE id_unidade = %s ORDER BY ordem, id""", (id_unidade,))
    opcoes = [dict(r) for r in cur.fetchall()]

    return config | {
        "id_unidade": id_unidade,
        "ligado": ligado(cur, id_unidade),
        "horarios": horarios,
        "permanencias": faixas,
        "duracoes": opcoes,
        # 🔑 **A tela precisa saber o que ainda falta**, e quem sabe é o
        # servidor. Sem nenhum dia aberto a agenda não responde nada, e a tela
        # tem de DIZER isso em vez de parecer pronta.
        "dias_abertos": sum(1 for h in horarios if h["aberto"]),
        # 🔑 **O maior grupo que o salão acomoda vem JUNTO com o teto do site**,
        # porque os dois só fazem sentido comparados: teto maior que isto é uma
        # promessa que o salão não cumpre, e quem pedir mais não acha horário
        # nenhum sem saber por quê. A tela de configuração é onde o teto se
        # edita, então é onde o aviso precisa aparecer.
        "maior_grupo": maior_grupo(cur, id_unidade),
    }


def salvar(cur, id_unidade: int, body) -> dict:
    """Grava a configuração inteira — a tela manda tudo, e tudo é reescrito.

    ⚠️ **As faixas são REESCRITAS, não casadas linha a linha.** É a mesma
    decisão do `PUT /produtos/{id}/unidades` e dos itens da nota manual: casar
    linha a linha só abriria caminho para faixa órfã, e nada aqui é apontado por
    outra tabela — permanência é regra de cálculo, não é fato registrado.

    ⚠️ **Os horários são atualizados, não reescritos**: a chave é
    (loja, dia_semana) e os sete dias têm de continuar existindo. Apagar e
    reinserir faria a semana sumir por um instante dentro da transação, e
    qualquer erro no meio deixaria a loja sem horário nenhum.
    """
    _garantir(cur, id_unidade)

    cur.execute(
        """UPDATE reserva_config
              SET aceita_online = %s, confirmacao = %s, teto_online = %s,
                  tolerancia_min = %s, folga_min = %s, passo_min = %s,
                  antecedencia_min_horas = %s, antecedencia_max_dias = %s,
                  cadastro_completo = %s, fidelidade_ligada = %s,
                  reservas_no_site = %s, fidelidade_no_site = %s,
                  whatsapp_texto = %s, whatsapp_texto_reserva = %s,
                  atualizado_em = now()
            WHERE id_unidade = %s""",
        (body.aceita_online, body.confirmacao, body.teto_online, body.tolerancia_min,
         body.folga_min, body.passo_min, body.antecedencia_min_horas,
         body.antecedencia_max_dias, body.cadastro_completo, body.fidelidade_ligada,
         body.reservas_no_site, body.fidelidade_no_site,
         # ⚠️ **Vazio vira NULO, não string vazia.** Nulo quer dizer "usa o
         # padrão"; `''` mandaria o cliente abrir o WhatsApp com a caixa em
         # branco, e quem apagou o campo sem querer não saberia por quê.
         (body.whatsapp_texto or "").strip() or None,
         (body.whatsapp_texto_reserva or "").strip() or None,
         id_unidade),
    )

    for h in body.horarios:
        cur.execute(
            """UPDATE reserva_horarios
                  SET aberto = %s, abre = %s, fecha = %s, ultima_reserva = %s
                WHERE id_unidade = %s AND dia_semana = %s""",
            (h.aberto, h.abre, h.fecha, h.ultima_reserva, id_unidade, h.dia_semana),
        )

    cur.execute("DELETE FROM reserva_permanencias WHERE id_unidade = %s", (id_unidade,))
    for f in body.permanencias:
        cur.execute(
            """INSERT INTO reserva_permanencias (id_unidade, nome, de, ate, minutos)
               VALUES (%s, %s, %s, %s, %s)""",
            (id_unidade, f.nome.strip(), f.de, f.ate, f.minutos),
        )

    _salvar_duracoes(cur, id_unidade, body.duracoes)
    return obter(cur, id_unidade)


def _salvar_duracoes(cur, id_unidade: int, opcoes) -> None:
    """As opções de tempo (210). ⚠️ Atualizadas PELO ID, não reescritas: o site que abriu antes de salvar manda
    o id da opção que o cliente tocou, e reescrever trocaria todos os ids — a reserva dele seria recusada. A
    reserva não aponta para a opção (guarda minutos e nome), então apagar a que saiu é seguro.
    🔑 Havendo opções, uma é a padrão: se nenhuma veio marcada, a primeira.
    """
    marcada = next((i for i, o in enumerate(opcoes) if o.padrao), 0)
    cur.execute("SELECT id FROM reserva_duracoes WHERE id_unidade = %s", (id_unidade,))
    existentes = {r["id"] for r in cur.fetchall()}
    mantidas = {o.id for o in opcoes if o.id in existentes}
    if existentes - mantidas:
        cur.execute("DELETE FROM reserva_duracoes WHERE id_unidade = %s AND NOT (id = ANY(%s))",
                    (id_unidade, list(mantidas)))
    # ⚠️ Tira a marca antes de remarcar: o índice único (uma padrão por loja) recusaria a troca no meio.
    cur.execute("UPDATE reserva_duracoes SET padrao = false WHERE id_unidade = %s", (id_unidade,))
    for i, o in enumerate(opcoes):
        valores = (o.nome.strip(), (o.descricao or "").strip() or None, o.minutos, i == marcada, i)
        if o.id in existentes:
            cur.execute("""UPDATE reserva_duracoes SET nome = %s, descricao = %s, minutos = %s, padrao = %s,
                                  ordem = %s WHERE id = %s""", (*valores, o.id))
        else:
            cur.execute("""INSERT INTO reserva_duracoes (nome, descricao, minutos, padrao, ordem, id_unidade)
                           VALUES (%s, %s, %s, %s, %s, %s)""", (*valores, id_unidade))
