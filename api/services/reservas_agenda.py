"""A regra de disponibilidade: dado dia, hora e pessoas, o que dá para marcar.

🔑 **É o coração do módulo, e é onde a maioria dos sistemas de reserva erra.** O
estudo em `docs/reservas-esboco.md` já dizia isso; o protótipo em
`apresentacao/reservas-prototipo.html` implementa a mesma regra em JavaScript e
serviu de especificação executável para este arquivo.

A regra, escrita:

1. As mesas candidatas são as **ativas, de salões ativos que atendem naquele dia
   da semana** — e, para o site, só os salões que aceitam reserva pelo site.
2. Uma mesa está **presa** no horário `H` se existe reserva `R` viva cujo
   intervalo `[R.hora, R.hora + permanência(R.hora) + folga)` cruza
   `[H, H + permanência(H) + folga)`.
3. **Cabe** o grupo de `P` pessoas se houver mesa livre com `capacidade_max >= P`
   — **a menor que serve** — ou um CONJUNTO (2 a 4 mesas, migração 109) com
   todas livres e a capacidade informada pela casa `>= P`.

⚠️ **"Esgotado" depende do TAMANHO DO GRUPO.** No mesmo sábado às 12h pode não
haver mesa para 6 e haver para 2. Por isso a lista de horários só se calcula
DEPOIS de saber quantas pessoas são — e por isso lotação nunca é um número só.

⚠️ **Contar lugares livres não serve.** Quatro lugares livres em duas mesas de
dois não sentam um grupo de quatro. A regra aloca MESA, não soma cadeira.

⚠️ **Reserva PENDENTE segura a mesa.** Foi uma das duas descobertas do
protótipo: se não segurasse, a casa aprovaria no dia seguinte e descobriria que
não cabe. Só `CANCELADA` e `NAO_COMPARECEU` soltam.

⚠️ **A verificação e a gravação acontecem na MESMA transação, com trava por
(loja, dia).** É o caso que define a arquitetura: conferir e depois gravar é
onde o overbooking nasce. A casa já tem precedente — o razão de estoque usa
`SELECT … FOR UPDATE` no saldo, e o lote de reembolso usa
`pg_advisory_xact_lock`. Aqui é a segunda forma.
"""

from datetime import date, datetime, time, timedelta

from fastapi import HTTPException

from relogio import agora_da_casa
from services import reservas as cadastro

# Status que NÃO soltam a mesa. Ver o aviso do cabeçalho sobre `PENDENTE`.
VIVOS = ("PENDENTE", "CONFIRMADA", "CHEGOU", "ENCERRADA")

# ⚠️ Quando nenhuma faixa cobre a hora pedida. Não é chute: é o que dizer quando
# a casa configurou faixas que deixam um buraco — e a alternativa (recusar a
# reserva) seria pior, porque o buraco é erro de cadastro e quem paga seria o
# cliente. A tela de configuração é quem deve avisar da falta.
PERMANENCIA_RESERVA = 90


def _min(t: time) -> int:
    return t.hour * 60 + t.minute


def _hora(minutos: int) -> time:
    return time((minutos // 60) % 24, minutos % 60)


def _hm(t: time) -> str:
    return t.strftime("%H:%M")


def permanencia(faixas: list[dict], minuto: int) -> int:
    """Quanto tempo a mesa fica ocupada por uma reserva que começa neste minuto."""
    for f in faixas:
        if _min(f["de"]) <= minuto < _min(f["ate"]):
            return int(f["minutos"])
    return PERMANENCIA_RESERVA


def duracoes(cur, id_unidade: int) -> list[dict]:
    """As opções de "quanto tempo vão ficar" (210), na ordem da casa. Nulo em `minutos` = pelo horário."""
    cur.execute("""SELECT id, nome, descricao, minutos, padrao FROM reserva_duracoes
                    WHERE id_unidade = %s ORDER BY ordem, id""", (id_unidade,))
    return [dict(r) for r in cur.fetchall()]


def resolver_duracao(cur, id_unidade: int, id_duracao: int | None) -> dict | None:
    """A opção escolhida, ou a PADRÃO quando não veio nenhuma; None se a loja não tem opções.

    🔑 (11/12/2026, pedido do dono) "Algo para ele selecionar, nada como uma obrigação": sem escolha vale a
    padrão. ⚠️ Opção que não é desta loja (ou foi apagada da configuração) é recusada com a frase — senão a
    reserva entraria com um tempo que a casa não oferece mais.
    """
    opcoes = duracoes(cur, id_unidade)
    if not opcoes:
        return None
    if id_duracao is None:
        return next((o for o in opcoes if o["padrao"]), opcoes[0])
    escolhida = next((o for o in opcoes if o["id"] == id_duracao), None)
    if not escolhida:
        raise HTTPException(status_code=409,
                            detail="Essa opção de tempo não existe mais. Atualize a página e escolha de novo.")
    return escolhida


def _saloes_do_dia(cur, por_salao: dict) -> list[dict]:
    """Nome, observação e os horários com mesa de cada salão (211), na ordem do cadastro."""
    if not por_salao:
        return []
    cur.execute("SELECT id, nome, observacao FROM saloes WHERE id = ANY(%s) ORDER BY ordem, nome",
                (list(por_salao),))
    return [{"id": r["id"], "nome": r["nome"], "observacao": r["observacao"],
             "horarios_livres": por_salao[r["id"]]["livres"]} for r in cur.fetchall()]


def _faixas(cur, id_unidade: int) -> list[dict]:
    cur.execute(
        "SELECT de, ate, minutos FROM reserva_permanencias WHERE id_unidade = %s ORDER BY de",
        (id_unidade,),
    )
    return [dict(r) for r in cur.fetchall()]


def bloqueio_do_dia(cur, id_unidade: int, dia: date) -> str | None:
    """O motivo pelo qual a casa não recebe neste dia, se houver.

    ⚠️ É diferente de "o dia da semana está fechado": o horário vale toda
    semana, o bloqueio vale uma vez. Resolver feriado desmarcando a quarta-feira
    faria a casa fechar todas as quartas do ano.
    """
    cur.execute(
        """SELECT motivo FROM reserva_bloqueios
            WHERE id_unidade = %s AND %s BETWEEN de AND ate ORDER BY de LIMIT 1""",
        (id_unidade, dia),
    )
    linha = cur.fetchone()
    return linha["motivo"] if linha else None


def dia_especial(cur, id_unidade: int, dia: date) -> dict | None:
    """O horário próprio desta data, se a casa abriu fora do padrão (089)."""
    cur.execute(
        """SELECT abre, fecha, ultima_reserva, motivo FROM reserva_dias_especiais
            WHERE id_unidade = %s AND data = %s""",
        (id_unidade, dia),
    )
    linha = cur.fetchone()
    return dict(linha) if linha else None


def janela_do_dia(cur, id_unidade: int, dia: date) -> dict | None:
    """Abre, fecha e última reserva deste dia — ou None se a casa não recebe.

    🔑 **O dia especial vem PRIMEIRO** (089): o 12/10 cai numa segunda fechada e
    abre com horário de sábado. É por estar aqui, e não em cada chamador, que a
    agenda, a disponibilidade, a gravação e o site respeitam a exceção pela mesma
    regra. ⚠️ O bloqueio continua vencendo — quem chama confere ele antes.

    ⚠️ **`isodow`, porque `reserva_horarios.dia_semana` é ISO** (1 = segunda …
    7 = domingo), igual a `parametros.fechamento_dia_semana`. O `dow` do Postgres
    é 0 = domingo e daria o dia errado sem erro nenhum.
    """
    especial = dia_especial(cur, id_unidade, dia)
    if especial:
        return especial | {"aberto": True, "especial": True}
    cur.execute(
        """SELECT h.aberto, h.abre, h.fecha, h.ultima_reserva
             FROM reserva_horarios h
            WHERE h.id_unidade = %s AND h.dia_semana = extract(isodow FROM %s::date)""",
        (id_unidade, dia),
    )
    linha = cur.fetchone()
    if not linha or not linha["aberto"]:
        return None
    return dict(linha) | {"especial": False, "motivo": None}


def janelas(cur, id_unidade: int, de: date, ate: date) -> dict[date, dict]:
    """O que vale em cada dia de `de` a `ate`, em três consultas — para o mês do
    calendário e a tarja "aberto agora" do site, que olham muitos dias de uma vez.

    Cada dia: `janela` (a mesma de `janela_do_dia`, ou None), `bloqueio` (motivo
    ou None) e `aberta` — que só é verdade com janela E sem bloqueio.
    """
    cur.execute(
        "SELECT dia_semana, abre, fecha, ultima_reserva FROM reserva_horarios "
        "WHERE id_unidade = %s AND aberto",
        (id_unidade,),
    )
    semana = {r["dia_semana"]: dict(r) | {"especial": False, "motivo": None}
              for r in cur.fetchall()}
    cur.execute(
        """SELECT data, abre, fecha, ultima_reserva, motivo FROM reserva_dias_especiais
            WHERE id_unidade = %s AND data BETWEEN %s AND %s""",
        (id_unidade, de, ate),
    )
    especiais = {r["data"]: {"abre": r["abre"], "fecha": r["fecha"],
                             "ultima_reserva": r["ultima_reserva"], "motivo": r["motivo"],
                             "especial": True}
                 for r in cur.fetchall()}
    cur.execute(
        """SELECT de, ate, motivo FROM reserva_bloqueios
            WHERE id_unidade = %s AND ate >= %s AND de <= %s ORDER BY de""",
        (id_unidade, de, ate),
    )
    bloqueios = [dict(r) for r in cur.fetchall()]
    saida = {}
    d = de
    while d <= ate:
        janela = especiais.get(d) or semana.get(d.isoweekday())
        bloqueio = next((b["motivo"] for b in bloqueios if b["de"] <= d <= b["ate"]), None)
        saida[d] = {"janela": janela, "bloqueio": bloqueio,
                    "aberta": janela is not None and bloqueio is None}
        d += timedelta(days=1)
    return saida


def _tirar_do_bloqueio(cur, id_unidade: int, dia: date) -> list[dict]:
    """Solta `dia` de todo bloqueio que o cobre, preservando o resto do período.

    🔑 **Abrir um dia no meio de um bloqueio de vários dias** (férias coletivas
    de 10 a 20, mas o dia 15 abre) não pode apagar o período inteiro: o bloqueio
    vira dois — de 10 a 14 e de 16 a 20 —, com o mesmo motivo.
    """
    cur.execute(
        """SELECT id, de, ate, motivo FROM reserva_bloqueios
            WHERE id_unidade = %s AND %s BETWEEN de AND ate FOR UPDATE""",
        (id_unidade, dia),
    )
    tirados = [dict(r) for r in cur.fetchall()]
    for b in tirados:
        cur.execute("DELETE FROM reserva_bloqueios WHERE id = %s", (b["id"],))
        for de, ate in ((b["de"], dia - timedelta(days=1)), (dia + timedelta(days=1), b["ate"])):
            if de <= ate:
                cur.execute(
                    """INSERT INTO reserva_bloqueios (id_unidade, de, ate, motivo)
                       VALUES (%s, %s, %s, %s)""",
                    (id_unidade, de, ate, b["motivo"]),
                )
    return tirados


def definir_dia(cur, id_unidade: int, dia: date, corpo) -> dict:
    """Grava a exceção de uma data: volta ao padrão, abre com horário próprio ou fecha.

    🔑 **Pedido do dono (24/09/2026):** *"podemos criar uma exceção diretamente no
    calendário da agenda … 12/10 abriremos com horário de sábado, ou tal dia não
    abriremos, motivo X."*

    ⚠️ **Uma data tem UM estado.** Antes de gravar o novo, o anterior sai inteiro
    — o dia especial e o bloqueio que cobre a data —, senão "fechado" e "abre às
    9h" conviveriam e quem decidiria seria a ordem das consultas.
    ⚠️ **Não mexe em reserva já marcada**, como o bloqueio nunca mexeu: a
    resposta diz quantas ficaram fora da nova janela, para a casa avisar cada uma.
    """
    _travar_o_dia(cur, id_unidade, dia)
    cur.execute(
        """SELECT abre, fecha, ultima_reserva, motivo FROM reserva_dias_especiais
            WHERE id_unidade = %s AND data = %s""",
        (id_unidade, dia),
    )
    especial_antes = cur.fetchone()
    cur.execute("DELETE FROM reserva_dias_especiais WHERE id_unidade = %s AND data = %s",
                (id_unidade, dia))
    bloqueios_antes = _tirar_do_bloqueio(cur, id_unidade, dia)

    if corpo.modo == "ESPECIAL":
        cur.execute(
            """INSERT INTO reserva_dias_especiais
                   (id_unidade, data, abre, fecha, ultima_reserva, motivo)
               VALUES (%s, %s, %s, %s, %s, %s)""",
            (id_unidade, dia, corpo.abre, corpo.fecha, corpo.ultima_reserva, corpo.motivo),
        )
    elif corpo.modo == "FECHADO":
        cur.execute(
            """INSERT INTO reserva_bloqueios (id_unidade, de, ate, motivo)
               VALUES (%s, %s, %s, %s)""",
            (id_unidade, dia, dia, corpo.motivo),
        )

    # Quantas reservas vivas o novo estado deixa de fora.
    janela = None if corpo.modo == "FECHADO" else janela_do_dia(cur, id_unidade, dia)
    cur.execute(
        """SELECT hora FROM reservas
            WHERE id_unidade = %s AND data = %s AND status = ANY(%s)""",
        (id_unidade, dia, list(VIVOS)),
    )
    horas = [r["hora"] for r in cur.fetchall()]
    fora = sum(1 for h in horas
               if not janela or not (janela["abre"] <= h <= janela["ultima_reserva"]))
    return {
        "data": dia.isoformat(),
        "modo": corpo.modo,
        "reservas_fora": fora,
        "antes": {
            "especial": ({k: (_hm(v) if isinstance(v, time) else v)
                          for k, v in dict(especial_antes).items()}
                         if especial_antes else None),
            "bloqueios": [{"de": str(b["de"]), "ate": str(b["ate"]), "motivo": b["motivo"]}
                          for b in bloqueios_antes],
        },
    }


def _reservas_do_dia(cur, id_unidade: int, dia: date,
                     ignorar: int | None = None) -> list[dict]:
    """As reservas que seguram mesa neste dia, com as mesas de cada uma."""
    cur.execute(
        f"""SELECT r.id, r.hora, r.permanencia_min, array_remove(array_agg(rm.id_mesa), NULL) AS mesas
              FROM reservas r
              LEFT JOIN reserva_mesas rm ON rm.id_reserva = r.id
             WHERE r.id_unidade = %s AND r.data = %s
               AND r.status = ANY(%s) AND (%s::bigint IS NULL OR r.id <> %s)
             GROUP BY r.id, r.hora, r.permanencia_min""",
        (id_unidade, dia, list(VIVOS), ignorar, ignorar or 0),
    )
    return [dict(r) for r in cur.fetchall()]


def _presas(reservas: list[dict], faixas: list[dict], inicio: int, folga: int,
            minutos: int | None = None) -> set[int]:
    """As mesas ocupadas por quem cruza a janela que começa em `inicio`.

    🔑 (210) Cada reserva segura a mesa pelo tempo DELA (`permanencia_min`, o que o cliente escolheu), e a nova
    pelo `minutos` pedido; nulo nos dois casos = a faixa do horário, como antes.
    """
    fim = inicio + (minutos or permanencia(faixas, inicio)) + folga
    presas: set[int] = set()
    for r in reservas:
        r_inicio = _min(r["hora"])
        r_fim = r_inicio + (r.get("permanencia_min") or permanencia(faixas, r_inicio)) + folga
        if r_inicio < fim and inicio < r_fim:
            presas.update(r["mesas"] or [])
    return presas


def alocar(mesas: list[dict], presas: set[int], pessoas: int,
           conjuntos: list[dict] | tuple = ()) -> list[int] | None:
    """A alocação que atende o grupo, ou None. **A menor mesa que serve primeiro.**

    🔑 **Conjunto é o ÚLTIMO recurso, e também o menor que serve** (109). Juntar
    mesas é trabalho no salão e tira duas ou três de circulação de uma vez; só
    se faz quando nenhuma sozinha resolve. `conjuntos` vem de
    `cadastro.conjuntos_vivos`, já sem os que têm mesa fora de circulação.

    🔑 **A menor, e não a primeira que couber.** Pôr um casal na mesa de oito às
    12h é o que faz o grupo de oito não caber às 12h30 — e a recusa apareceria
    como "esgotado" sem que nada no salão estivesse cheio.

    ⚠️ Usa `capacidade_max`, não `lugares`: é a capacidade com a cadeira extra
    que decide se cabe. Os `lugares` são para o relatório de ocupação.
    """
    livres = [m for m in mesas if m["id"] not in presas]
    servem = sorted((m for m in livres if m["capacidade_max"] >= pessoas),
                    key=lambda m: (m["capacidade_max"], m["id"]))
    if servem:
        return [servem[0]["id"]]

    # O conjunto: todas as mesas dele livres, e a capacidade que a casa INFORMOU
    # (não a soma) cobrindo o grupo.
    ids_livres = {m["id"] for m in livres}
    cabem = [c for c in conjuntos
             if c["capacidade"] >= pessoas and set(c["mesas"]) <= ids_livres]
    if cabem:
        # O menor que serve, pela mesma razão de cima; no empate, o que prende
        # MENOS mesas — três mesas para o que duas resolvem é desperdício.
        cabem.sort(key=lambda c: (c["capacidade"], len(c["mesas"]), sorted(c["mesas"])))
        return sorted(cabem[0]["mesas"])
    return None


def disponibilidade(cur, id_unidade: int, dia: date, pessoas: int,
                    ignorar: int | None = None, origem: str | None = None,
                    id_duracao: int | None = None, minutos: int | None = None,
                    id_salao: int | None = None) -> dict:
    """Os horários que aceitam um grupo de `pessoas` neste dia.

    `origem="SITE"` é a pergunta do site do cliente: só entram os salões que
    aceitam reserva pelo site (109). O balcão pergunta sem origem e vê todos.

    `ignorar` é a reserva que está sendo REMARCADA: ela não pode disputar mesa
    consigo mesma, senão remarcar das 12h para as 12h30 esbarraria na própria
    permanência.

    `id_duracao` (210) é a opção de "quanto tempo vão ficar": muda até quando a mesa fica presa, e portanto
    quais horários cabem. Sem ela vale a padrão — ou, remarcando, o tempo que a reserva já tem.
    """
    if minutos:
        # O balcão digitou um tempo (alterar a reserva): vale ele, sem opção marcada.
        escolhida, minutos_pedidos = None, minutos
    elif id_duracao is None and ignorar:
        cur.execute("SELECT permanencia_min, duracao FROM reservas WHERE id = %s AND id_unidade = %s",
                    (ignorar, id_unidade))
        r_ign = cur.fetchone()
        minutos_pedidos = r_ign["permanencia_min"] if r_ign else None
        # Só para a tela marcar o quadrado: o TEMPO é o gravado, mesmo que a opção tenha mudado depois.
        escolhida = next((o for o in duracoes(cur, id_unidade) if r_ign and o["nome"] == r_ign["duracao"]), None)
    else:
        escolhida = resolver_duracao(cur, id_unidade, id_duracao)
        minutos_pedidos = escolhida["minutos"] if escolhida else None
    cur.execute(
        """SELECT folga_min, passo_min, teto_online, antecedencia_min_horas,
                  antecedencia_max_dias
             FROM reserva_config WHERE id_unidade = %s""",
        (id_unidade,),
    )
    cfg = cur.fetchone()
    if not cfg:
        # A configuração nasce na primeira visita à tela; sem ela, a resposta
        # honesta é "a casa ainda não disse quando atende".
        return {"data": dia.isoformat(), "pessoas": pessoas, "horarios": [],
                "motivo": "A configuração de reservas ainda não foi feita."}

    bloqueio = bloqueio_do_dia(cur, id_unidade, dia)
    if bloqueio:
        return {"data": dia.isoformat(), "pessoas": pessoas, "horarios": [],
                "motivo": f"A casa não recebe neste dia: {bloqueio}."}

    janela = janela_do_dia(cur, id_unidade, dia)
    if not janela:
        return {"data": dia.isoformat(), "pessoas": pessoas, "horarios": [],
                "motivo": "A casa não atende neste dia da semana."}

    mesas = cadastro._mesas_vivas(cur, id_unidade, dia, origem)
    if not mesas:
        # ⚠️ Dois motivos diferentes para a mesma lista vazia: não há mesa
        # NENHUMA, ou há e nenhum salão atende hoje (ou pelo site). O segundo se
        # resolve nos dias do salão, e dizer "nenhuma mesa" mandaria a pessoa
        # procurar o problema no lugar errado.
        motivo = ("Nenhum salão atende neste dia da semana."
                  if cadastro._mesas_vivas(cur, id_unidade)
                  else "Nenhuma mesa ativa cadastrada.")
        return {"data": dia.isoformat(), "pessoas": pessoas, "horarios": [], "motivo": motivo}
    # 🔑 (211) Os salões do dia, cada um com os horários em que ELE tem mesa para o grupo — o site só lista os
    # que não estão lotados. Calculado sobre todas as mesas, antes do filtro do salão escolhido.
    todas = mesas
    if id_salao:
        mesas = [m for m in mesas if m["id_salao"] == id_salao]
        if not mesas:
            return {"data": dia.isoformat(), "pessoas": pessoas, "horarios": [], "saloes": [],
                    "motivo": "Esse salão não recebe neste dia. Escolha outro ou fique sem preferência."}
    conjuntos = cadastro.conjuntos_vivos(cur, id_unidade, mesas)

    faixas = _faixas(cur, id_unidade)
    reservas = _reservas_do_dia(cur, id_unidade, dia, ignorar)
    folga = int(cfg["folga_min"])
    passo = int(cfg["passo_min"])

    por_salao: dict[int, dict] = {}
    for m in todas:
        por_salao.setdefault(m["id_salao"], {"mesas": []})["mesas"].append(m)
    for sid, s in por_salao.items():
        s["conjuntos"] = cadastro.conjuntos_vivos(cur, id_unidade, s["mesas"])
        s["livres"] = []

    horarios = []
    minuto = _min(janela["abre"])
    ultimo = _min(janela["ultima_reserva"])
    while minuto <= ultimo:
        presas = _presas(reservas, faixas, minuto, folga, minutos_pedidos)
        onde = alocar(mesas, presas, pessoas, conjuntos)
        for s in por_salao.values():
            if alocar(s["mesas"], presas, pessoas, s["conjuntos"]) is not None:
                s["livres"].append(_hm(_hora(minuto)))
        horarios.append({
            "hora": _hm(_hora(minuto)),
            "livre": onde is not None,
            # Quantas mesas ainda sobram para um grupo deste tamanho — é o que
            # deixa a tela dizer "últimas mesas" em vez de só verde ou vermelho.
            "mesas_livres": sum(1 for m in mesas
                                if m["id"] not in presas and m["capacidade_max"] >= pessoas),
            "sai_por_volta": _hm(_hora(minuto + (minutos_pedidos or permanencia(faixas, minuto)))),
        })
        minuto += passo

    return {
        "duracao": ({"id": escolhida["id"], "nome": escolhida["nome"], "minutos": escolhida["minutos"]}
                    if escolhida else None),
        # As opções da casa, para o balcão mostrar os quadrados (o site as recebe por `/reserva`).
        "duracoes": duracoes(cur, id_unidade),
        "data": dia.isoformat(),
        "pessoas": pessoas,
        "abre": _hm(janela["abre"]),
        "fecha": _hm(janela["fecha"]),
        "ultima_reserva": _hm(janela["ultima_reserva"]),
        # 🔑 Dia especial (089) com motivo: o site mostra ao escolher o dia
        # ("Feriado — abrimos em horário de sábado").
        "aviso": janela["motivo"] if janela["especial"] else None,
        "teto_online": int(cfg["teto_online"]),
        "maior_grupo": cadastro.maior_grupo(cur, id_unidade, dia, origem),
        "horarios": horarios,
        "saloes": _saloes_do_dia(cur, por_salao),
        "motivo": None if any(h["livre"] for h in horarios) else
                  f"Não há mesa para {pessoas} pessoa(s) neste dia.",
    }


def limite_do_site(agora: datetime, antecedencia_horas: int) -> datetime:
    """O primeiro instante que o SITE ainda pode marcar.

    🔑 **Pedido do dono (23/09/2026):** *"como ainda não abriu a loja hoje, ainda
    podemos marcar, e conforme o dia anda, podemos permitir ainda em horários
    que ainda não chegaram — entrando às 10:00, marco para as 12:00."* É o
    agora mais a antecedência mínima da configuração.
    ⚠️ **Uma regra só para a LISTA e para a GRAVAÇÃO.** A lista oferecia os
    horários de hoje que já tinham passado, e a gravação os recusava: o
    cliente tocava num horário e ouvia "não".
    """
    return agora + timedelta(hours=antecedencia_horas)


def _travar_o_dia(cur, id_unidade: int, dia: date) -> None:
    """Serializa quem mexe neste (loja, dia) até o fim da transação.

    🔑 **É o caso que define a arquitetura.** Duas pessoas pedindo o mesmo
    horário ao mesmo tempo: conferir e depois gravar é onde o overbooking nasce.
    A trava é por (loja, dia) e não pela tabela inteira — sábado e domingo não
    disputam nada, e travar o módulo todo faria a casa parar de atender o
    telefone enquanto o site grava.

    ⚠️ `pg_advisory_xact_lock` solta sozinha no fim da transação, inclusive se
    ela abortar. É a mesma escolha do lote de reembolso do outro sistema da casa.
    """
    cur.execute("SELECT pg_advisory_xact_lock(%s, %s)",
                (id_unidade, int(dia.strftime("%Y%m%d"))))


def criar(cur, id_unidade: int, corpo, id_usuario: int | None) -> dict:
    """Marca a reserva — conferindo e gravando na MESMA transação."""
    _travar_o_dia(cur, id_unidade, corpo.data)

    cur.execute(
        """SELECT folga_min, teto_online, antecedencia_min_horas, antecedencia_max_dias
             FROM reserva_config WHERE id_unidade = %s""",
        (id_unidade,),
    )
    cfg = cur.fetchone()
    if not cfg:
        raise HTTPException(status_code=409,
                            detail="A configuração de reservas ainda não foi feita.")

    bloqueio = bloqueio_do_dia(cur, id_unidade, corpo.data)
    if bloqueio:
        raise HTTPException(status_code=409,
                            detail=f"A casa não recebe em {corpo.data:%d/%m}: {bloqueio}.")

    janela = janela_do_dia(cur, id_unidade, corpo.data)
    if not janela:
        raise HTTPException(status_code=409,
                            detail="A casa não atende neste dia da semana.")
    if not (janela["abre"] <= corpo.hora <= janela["ultima_reserva"]):
        raise HTTPException(
            status_code=409,
            detail=(f"Fora da janela de reservas: das {_hm(janela['abre'])} às "
                    f"{_hm(janela['ultima_reserva'])}."),
        )

    # ⚠️ **O teto e a antecedência valem para o SITE, não para o balcão.** Quem
    # liga fala com uma pessoa, e essa pessoa pode aceitar um grupo de doze
    # sabendo que vai juntar mesas na mão. Aplicar a regra do site ao balcão
    # tiraria da casa a decisão que é dela.
    if corpo.origem == "SITE":
        if corpo.pessoas > int(cfg["teto_online"]):
            raise HTTPException(
                status_code=409,
                detail=(f"Para grupos acima de {cfg['teto_online']} pessoas, fale com a "
                        "casa."),
            )
        # ⚠️ **A hora da CASA** (`relogio.py`). Era `datetime.now()`: no ar o
        # contêiner roda em UTC, três horas à frente, e às 09:00 uma reserva
        # para as 12:00 parecia ter antecedência ZERO — recusada.
        agora = agora_da_casa().replace(tzinfo=None)
        quando = datetime.combine(corpo.data, corpo.hora)
        if quando < limite_do_site(agora, int(cfg["antecedencia_min_horas"])):
            raise HTTPException(
                status_code=409,
                detail=(f"Reserva pelo site precisa de {cfg['antecedencia_min_horas']}h de "
                        "antecedência. Fale com a casa."),
            )
        if corpo.data - agora.date() > timedelta(days=int(cfg["antecedencia_max_dias"])):
            raise HTTPException(
                status_code=409,
                detail=f"A agenda vai até {cfg['antecedencia_max_dias']} dias à frente.",
            )

    # 🔑 O dia e a origem escolhem os salões (109): o mezanino que só abre no fim
    # de semana não recebe a reserva de terça, e o salão fora do site não recebe
    # a que veio do site — a MESMA lista que a disponibilidade mostrou.
    mesas = cadastro._mesas_vivas(cur, id_unidade, corpo.data, corpo.origem)
    # 🔑 (211) Preferência de salão: a mesa sai SÓ dele — preferência que a casa ignorasse seria promessa vazia.
    if corpo.id_salao:
        mesas = [m for m in mesas if m["id_salao"] == corpo.id_salao]
        if not mesas:
            raise HTTPException(status_code=409,
                                detail="Esse salão não recebe neste dia. Escolha outro ou fique sem preferência.")
    faixas = _faixas(cur, id_unidade)
    # 🔑 (210) O tempo que o cliente escolheu (ou a padrão) — é ele que segura a mesa, e fica gravado.
    escolhida = resolver_duracao(cur, id_unidade, corpo.id_duracao)
    reservas = _reservas_do_dia(cur, id_unidade, corpo.data)
    presas = _presas(reservas, faixas, _min(corpo.hora), int(cfg["folga_min"]),
                     escolhida["minutos"] if escolhida else None)
    onde = alocar(mesas, presas, corpo.pessoas,
                  cadastro.conjuntos_vivos(cur, id_unidade, mesas))
    if onde is None:
        raise HTTPException(
            status_code=409,
            detail=(f"Não há mesa livre para {corpo.pessoas} pessoa(s) às "
                    f"{_hm(corpo.hora)}{' neste salão' if corpo.id_salao else ''}. Veja os horários disponíveis."),
        )

    cur.execute(
        """INSERT INTO reservas (id_unidade, data, hora, pessoas, status, origem,
                                 id_pessoa, nome, telefone, objetivo,
                                 observacao_cliente, observacao_interna, criado_por,
                                 permanencia_min, duracao, id_salao_preferido)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
        (id_unidade, corpo.data, corpo.hora, corpo.pessoas, corpo.status_inicial(),
         corpo.origem, corpo.id_pessoa, corpo.nome.strip(), corpo.telefone,
         corpo.objetivo, corpo.observacao_cliente, corpo.observacao_interna, id_usuario,
         escolhida["minutos"] if escolhida else None, escolhida["nome"] if escolhida else None,
         corpo.id_salao),
    )
    id_reserva = cur.fetchone()["id"]
    for id_mesa in onde:
        cur.execute("INSERT INTO reserva_mesas (id_reserva, id_mesa) VALUES (%s, %s)",
                    (id_reserva, id_mesa))

    nomes = [m["nome"] for m in mesas if m["id"] in onde]
    return {"id": id_reserva, "mesas": nomes, "status": corpo.status_inicial(),
            "duracao": escolhida["nome"] if escolhida else None}


def _travar_os_dias(cur, id_unidade: int, *dias: date) -> None:
    """Trava um ou dois dias, **sempre na mesma ordem**.

    ⚠️ **A ordem é o que impede o impasse.** Remarcar de sábado para domingo
    precisa dos dois dias travados; se uma requisição pegasse sábado→domingo e
    outra domingo→sábado ao mesmo tempo, cada uma seguraria o dia que a outra
    espera e as duas ficariam paradas até o banco matar uma. Pegando sempre do
    menor para o maior, isso não acontece — é a regra clássica, e é barata.
    """
    for dia in sorted(set(dias)):
        _travar_o_dia(cur, id_unidade, dia)


# ⚠️ **Só reserva que ainda não sentou se remarca.** `CHEGOU` quer dizer que as
# pessoas estão na mesa: mudar o horário delas não descreve nada que aconteça no
# salão. O resto já terminou o ciclo.
REMARCAVEIS = ("PENDENTE", "CONFIRMADA")


def remarcar(cur, id_unidade: int, id_reserva: int, corpo) -> dict:
    """Muda dia, hora ou número de pessoas — realocando a mesa.

    🔑 **É a ligação mais comum depois de marcar** (*"dá para passar para as
    13h?"*), e sem ela a recepção teria de cancelar e recriar — perdendo o
    histórico da reserva e o lugar na fila de quem marcou primeiro.

    ⚠️ **A reserva não pode disputar mesa CONSIGO MESMA.** Passar das 12h para
    as 12h30 esbarraria na própria permanência, e o sistema responderia "não há
    mesa" apontando para a mesa que a própria reserva ocupa. É para isso que a
    disponibilidade tem o `ignorar` — e é o único chamador dele.
    """
    cur.execute(
        """SELECT data, hora, pessoas, status, nome, telefone, objetivo, observacao_cliente,
                  observacao_interna, permanencia_min, duracao FROM reservas
            WHERE id = %s AND id_unidade = %s FOR UPDATE""",
        (id_reserva, id_unidade),
    )
    atual = cur.fetchone()
    if not atual:
        raise HTTPException(status_code=404, detail="Reserva não encontrada")
    # 🔑 (09/12/2026) Contato, ocasião e observações mudam sem tocar na mesa.
    textos = _textos_alterados(atual, corpo)
    # 🔑 (11/12/2026) O tempo novo, se veio: (minutos, nome da opção). Minutos digitados = "Tempo ajustado".
    tempo = _tempo_pedido(cur, id_unidade, corpo) if corpo.mexe_no_tempo() else None
    if tempo and not corpo.mexe_na_mesa():
        so_tempo = _so_o_tempo(cur, id_unidade, id_reserva, atual, tempo, textos)
        if so_tempo:
            return so_tempo
        # Não coube na mesma mesa e ainda não sentou: segue para realocar com o tempo novo.
    if not corpo.mexe_na_mesa() and not tempo:
        if atual["status"] not in REMARCAVEIS + ("CHEGOU",):
            raise HTTPException(
                status_code=409,
                detail=f"A reserva de {atual['nome']} está {atual['status']} e não se altera mais.")
        if textos:
            _gravar_textos(cur, id_reserva, textos)
        cur.execute("""SELECT string_agg(m.nome, '+' ORDER BY m.nome) AS mesas FROM reserva_mesas rm
                         JOIN mesas m ON m.id = rm.id_mesa WHERE rm.id_reserva = %s""", (id_reserva,))
        mesas = (cur.fetchone()["mesas"] or "").split("+")
        base = {"data": str(atual["data"]), "hora": _hm(atual["hora"]), "pessoas": atual["pessoas"]}
        return {"id": id_reserva, "antes": base | {k: atual[k] for k in textos},
                "depois": base | textos, "mesas": [m for m in mesas if m], "mudou_mesa": False}
    if atual["status"] not in REMARCAVEIS:
        raise HTTPException(
            status_code=409,
            detail=(f"A reserva de {atual['nome']} está {atual['status']} e não se "
                    "remarca. Só dá para remarcar o que ainda não sentou."),
        )

    nova_data = corpo.data or atual["data"]
    nova_hora = corpo.hora or atual["hora"]
    novas_pessoas = corpo.pessoas or atual["pessoas"]
    _travar_os_dias(cur, id_unidade, atual["data"], nova_data)

    cur.execute(
        "SELECT folga_min FROM reserva_config WHERE id_unidade = %s", (id_unidade,)
    )
    cfg = cur.fetchone()
    if not cfg:
        raise HTTPException(status_code=409,
                            detail="A configuração de reservas ainda não foi feita.")

    bloqueio = bloqueio_do_dia(cur, id_unidade, nova_data)
    if bloqueio:
        raise HTTPException(status_code=409,
                            detail=f"A casa não recebe em {nova_data:%d/%m}: {bloqueio}.")
    janela = janela_do_dia(cur, id_unidade, nova_data)
    if not janela:
        raise HTTPException(status_code=409,
                            detail="A casa não atende neste dia da semana.")
    if not (janela["abre"] <= nova_hora <= janela["ultima_reserva"]):
        raise HTTPException(
            status_code=409,
            detail=(f"Fora da janela de reservas: das {_hm(janela['abre'])} às "
                    f"{_hm(janela['ultima_reserva'])}."),
        )

    # ⚠️ Remarcar é sempre do BALCÃO: vale o dia novo, e todos os salões que
    # atendem nele — inclusive os que o site não oferece.
    mesas = cadastro._mesas_vivas(cur, id_unidade, nova_data)
    faixas = _faixas(cur, id_unidade)
    # 🔑 `ignorar=id_reserva`: ela sai da conta de quem ocupa mesa, senão
    # disputaria com a versão antiga de si mesma.
    reservas = _reservas_do_dia(cur, id_unidade, nova_data, ignorar=id_reserva)
    # 🔑 (210) Trocar o tempo também realoca; sem trocar, vale o que a reserva já tinha.
    novo_min, novo_nome = tempo if tempo else (atual["permanencia_min"], atual["duracao"])
    presas = _presas(reservas, faixas, _min(nova_hora), int(cfg["folga_min"]), novo_min)
    onde = alocar(mesas, presas, novas_pessoas,
                  cadastro.conjuntos_vivos(cur, id_unidade, mesas))
    if onde is None:
        raise HTTPException(
            status_code=409,
            detail=(f"Não há mesa livre para {novas_pessoas} pessoa(s) às "
                    f"{_hm(nova_hora)} em {nova_data:%d/%m}. A reserva continua como "
                    "estava."),
        )

    cur.execute(
        """UPDATE reservas SET data = %s, hora = %s, pessoas = %s, permanencia_min = %s, duracao = %s
            WHERE id = %s""",
        (nova_data, nova_hora, novas_pessoas, novo_min, novo_nome, id_reserva),
    )
    if textos:
        _gravar_textos(cur, id_reserva, textos)
    # ⚠️ As mesas são reescritas: a alocação é resultado do cálculo, não algo que
    # alguém escolheu — casar linha a linha só deixaria mesa órfã presa à reserva.
    cur.execute("DELETE FROM reserva_mesas WHERE id_reserva = %s", (id_reserva,))
    for id_mesa in onde:
        cur.execute("INSERT INTO reserva_mesas (id_reserva, id_mesa) VALUES (%s, %s)",
                    (id_reserva, id_mesa))

    nomes = [m["nome"] for m in mesas if m["id"] in onde]
    return {
        "id": id_reserva,
        "antes": {"data": str(atual["data"]), "hora": _hm(atual["hora"]),
                  "pessoas": atual["pessoas"], "duracao": atual["duracao"]} | {k: atual[k] for k in textos},
        "depois": {"data": str(nova_data), "hora": _hm(nova_hora),
                   "pessoas": novas_pessoas, "duracao": novo_nome} | textos,
        "mesas": nomes,
        "mudou_mesa": True,
    }


TEMPO_AJUSTADO = "Tempo ajustado"


def _tempo_pedido(cur, id_unidade: int, corpo) -> tuple[int | None, str | None]:
    """O tempo que a alteração pede: o de uma opção da casa, ou os minutos digitados."""
    if corpo.permanencia_min is not None:
        return corpo.permanencia_min, TEMPO_AJUSTADO
    escolhida = resolver_duracao(cur, id_unidade, corpo.id_duracao)
    return (escolhida["minutos"], escolhida["nome"]) if escolhida else (None, None)


def _so_o_tempo(cur, id_unidade: int, id_reserva: int, atual, tempo, textos: dict) -> dict | None:
    """Troca só o tempo, NA MESMA MESA, se ela comporta. None = não coube (quem não sentou ainda pode realocar).

    🔑 (11/12/2026, pedido do dono) "Permitir alterar o tempo de permanência nas reservas já realizadas" — inclusive
    de quem JÁ SENTOU (`CHEGOU`): é o grupo que resolve ficar mais. ⚠️ Esse não troca de mesa (está sentado nela):
    se a próxima reserva da mesa esbarra no tempo novo, a recusa diz qual é, para a casa decidir.
    """
    if atual["status"] not in REMARCAVEIS + ("CHEGOU",):
        raise HTTPException(status_code=409,
                            detail=f"A reserva de {atual['nome']} está {atual['status']} e não se altera mais.")
    _travar_o_dia(cur, id_unidade, atual["data"])
    cur.execute("SELECT folga_min FROM reserva_config WHERE id_unidade = %s", (id_unidade,))
    cfg = cur.fetchone()
    folga = int(cfg["folga_min"]) if cfg else 0
    cur.execute("SELECT id_mesa FROM reserva_mesas WHERE id_reserva = %s", (id_reserva,))
    proprias = {r["id_mesa"] for r in cur.fetchall()}
    faixas = _faixas(cur, id_unidade)
    outras = _reservas_do_dia(cur, id_unidade, atual["data"], ignorar=id_reserva)
    inicio = _min(atual["hora"])
    novo_min, novo_nome = tempo
    fim = inicio + (novo_min or permanencia(faixas, inicio)) + folga
    esbarra = []
    for r in outras:
        r_ini = _min(r["hora"])
        r_fim = r_ini + (r.get("permanencia_min") or permanencia(faixas, r_ini)) + folga
        if r_ini < fim and inicio < r_fim and proprias & set(r["mesas"] or []):
            esbarra.append(r)
    if esbarra:
        if atual["status"] != "CHEGOU":
            return None
        primeira = min(esbarra, key=lambda r: _min(r["hora"]))
        cur.execute("SELECT nome FROM reservas WHERE id = %s", (primeira["id"],))
        quem = cur.fetchone()["nome"]
        raise HTTPException(
            status_code=409,
            detail=(f"A mesa tem a reserva de {quem} às {_hm(primeira['hora'])}: com esse tempo, não dá. "
                    "Escolha um tempo menor ou mude a outra reserva de mesa."))
    cur.execute("UPDATE reservas SET permanencia_min = %s, duracao = %s WHERE id = %s",
                (novo_min, novo_nome, id_reserva))
    if textos:
        _gravar_textos(cur, id_reserva, textos)
    cur.execute("""SELECT string_agg(m.nome, '+' ORDER BY m.nome) AS mesas FROM reserva_mesas rm
                     JOIN mesas m ON m.id = rm.id_mesa WHERE rm.id_reserva = %s""", (id_reserva,))
    mesas = (cur.fetchone()["mesas"] or "").split("+")
    base = {"data": str(atual["data"]), "hora": _hm(atual["hora"]), "pessoas": atual["pessoas"]}
    return {"id": id_reserva,
            "antes": base | {"duracao": atual["duracao"], "permanencia_min": atual["permanencia_min"]}
            | {k: atual[k] for k in textos},
            "depois": base | {"duracao": novo_nome, "permanencia_min": novo_min} | textos,
            "mesas": [m for m in mesas if m], "mudou_mesa": False,
            "sai_por_volta": _hm(_hora(inicio + (novo_min or permanencia(faixas, inicio))))}


_TEXTOS = ("nome", "telefone", "objetivo", "observacao_cliente", "observacao_interna")


def _textos_alterados(atual, corpo) -> dict:
    """Os campos de texto que vieram E mudaram. Vazio vira NULO (o nome não: o modelo já recusa)."""
    novos = {}
    for c in _TEXTOS:
        if c not in corpo.model_fields_set:
            continue
        v = (getattr(corpo, c) or "").strip() or None
        if v != atual[c]:
            novos[c] = v
    return novos


def _gravar_textos(cur, id_reserva: int, textos: dict) -> None:
    sets = ", ".join(f"{c} = %({c})s" for c in textos)
    cur.execute(f"UPDATE reservas SET {sets} WHERE id = %(id)s", textos | {"id": id_reserva})


def agenda(cur, id_unidade: int, dia: date) -> dict:
    """O dia inteiro, como a recepção olha."""
    cur.execute(
        """SELECT r.id, r.hora, r.pessoas, r.status, r.origem, r.nome, r.telefone,
                  r.objetivo, r.observacao_cliente, r.observacao_interna, r.id_pessoa,
                  r.permanencia_min, r.duracao,
                  (SELECT nome FROM saloes WHERE id = r.id_salao_preferido) AS salao_preferido,
                  -- 🔑 O que o cliente respondeu ao lembrete do WhatsApp (099).
                  r.presenca, r.presenca_em,
                  coalesce(
                      (SELECT string_agg(m.nome, '+' ORDER BY m.nome)
                         FROM reserva_mesas rm JOIN mesas m ON m.id = rm.id_mesa
                        WHERE rm.id_reserva = r.id), '') AS mesas
             FROM reservas r
            WHERE r.id_unidade = %s AND r.data = %s
            ORDER BY r.hora, r.id""",
        (id_unidade, dia),
    )
    linhas = [dict(r) for r in cur.fetchall()]
    faixas = _faixas(cur, id_unidade)
    for linha in linhas:
        linha["hora"] = _hm(linha["hora"])
        linha["sai_por_volta"] = (
            None if linha["status"] in ("CANCELADA", "NAO_COMPARECEU")
            else _hm(_hora(_min(time.fromisoformat(linha["hora"]))
                           + (linha.get("permanencia_min")
                              or permanencia(faixas, _min(time.fromisoformat(linha["hora"]))))))
        )
    vivas = [x for x in linhas if x["status"] in VIVOS]
    janela = janela_do_dia(cur, id_unidade, dia)
    cur.execute("SELECT passo_min FROM reserva_config WHERE id_unidade = %s", (id_unidade,))
    cfg = cur.fetchone()
    # O padrão da semana para este dia — é o que a janela de exceção mostra como
    # "normal", e o que volta a valer se a exceção sair.
    cur.execute(
        """SELECT aberto, abre, fecha, ultima_reserva FROM reserva_horarios
            WHERE id_unidade = %s AND dia_semana = %s""",
        (id_unidade, dia.isoweekday()),
    )
    padrao = cur.fetchone()
    cur.execute(
        """SELECT de, ate FROM reserva_bloqueios
            WHERE id_unidade = %s AND %s BETWEEN de AND ate ORDER BY de LIMIT 1""",
        (id_unidade, dia),
    )
    periodo = cur.fetchone()
    return {
        "data": dia.isoformat(),
        "reservas": linhas,
        "esperados": sum(x["pessoas"] for x in vivas),
        "ativas": len(vivas),
        "aberta": janela is not None,
        "bloqueio": bloqueio_do_dia(cur, id_unidade, dia),
        # Os lugares DESTE dia: salão que não abre hoje não entra na ocupação.
        "lugares": sum(m["lugares"] for m in cadastro._mesas_vivas(cur, id_unidade, dia)),
        # 🔑 **A janela do dia, para a linha do tempo** (24/09/2026): a visão
        # macro desenha a ocupação de `abre` a `fecha`, de passo em passo. Nulos
        # quando a casa não atende no dia — aí a linha do tempo não se desenha.
        "abre": _hm(janela["abre"]) if janela else None,
        "fecha": _hm(janela["fecha"]) if janela else None,
        "ultima_reserva": _hm(janela["ultima_reserva"]) if janela else None,
        "passo": int(cfg["passo_min"]) if cfg else 30,
        # 🔑 **A exceção do dia** (089): o horário especial, e de que período é o
        # bloqueio — "fechado de 10 a 20" é diferente de "fechado hoje".
        "especial": ({"abre": _hm(janela["abre"]), "fecha": _hm(janela["fecha"]),
                      "ultima_reserva": _hm(janela["ultima_reserva"]),
                      "motivo": janela["motivo"]}
                     if janela and janela["especial"] else None),
        "bloqueio_de": periodo["de"].isoformat() if periodo else None,
        "bloqueio_ate": periodo["ate"].isoformat() if periodo else None,
        "padrao": ({"aberto": padrao["aberto"], "abre": _hm(padrao["abre"]),
                    "fecha": _hm(padrao["fecha"]),
                    "ultima_reserva": _hm(padrao["ultima_reserva"])}
                   if padrao else None),
    }


def calendario(cur, id_unidade: int, inicio: date) -> dict:
    """O mês inteiro, um resumo por dia — a visão de calendário da agenda.

    🔑 **Pedido do dono (24/09/2026):** *"na agenda de reservas, ter uma visão de
    calendário, onde o usuário tem uma visão geral do que está reservado, e aí
    clicar no dia."*
    ⚠️ **Uma consulta agregada para o mês, não uma agenda por dia.** Trinta
    chamadas a `agenda()` fariam trinta idas ao banco por abertura de tela.
    ⚠️ **Conta só o que está VIVO** (`VIVOS`): reserva cancelada no calendário
    faria o dia parecer cheio sem ninguém vir. Os pendentes vêm à parte, porque
    são o que a recepção ainda precisa resolver.
    """
    fim = (inicio.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    estado = janelas(cur, id_unidade, inicio, fim)
    cur.execute(
        """SELECT data,
                  count(*) FILTER (WHERE status = ANY(%(vivos)s)) AS reservas,
                  coalesce(sum(pessoas) FILTER (WHERE status = ANY(%(vivos)s)), 0) AS pessoas,
                  count(*) FILTER (WHERE status = 'PENDENTE') AS pendentes
             FROM reservas
            WHERE id_unidade = %(u)s AND data BETWEEN %(de)s AND %(ate)s
            GROUP BY data""",
        {"vivos": list(VIVOS), "u": id_unidade, "de": inicio, "ate": fim},
    )
    por_dia = {r["data"]: dict(r) for r in cur.fetchall()}
    dias = []
    d = inicio
    while d <= fim:
        x = por_dia.get(d, {})
        janela = estado[d]["janela"]
        dias.append({
            "data": d.isoformat(),
            # A casa atende neste dia — pela semana OU por um dia especial (089).
            "aberta": janela is not None,
            "bloqueio": estado[d]["bloqueio"],
            # 🔑 Dia especial vem com o horário, que é o que a célula mostra.
            "especial": ({"abre": _hm(janela["abre"]), "fecha": _hm(janela["fecha"]),
                          "motivo": janela["motivo"]}
                         if janela and janela["especial"] else None),
            "reservas": int(x.get("reservas") or 0),
            "pessoas": int(x.get("pessoas") or 0),
            "pendentes": int(x.get("pendentes") or 0),
        })
        d += timedelta(days=1)
    return {
        "mes": inicio.strftime("%Y-%m"),
        "dias": dias,
        "lugares": sum(m["lugares"] for m in cadastro._mesas_vivas(cur, id_unidade)),
    }


# ⚠️ **Para onde cada status pode ir.** Escrito como tabela porque "cancelar uma
# reserva que já foi embora" e "marcar chegada de quem cancelou" são erros de
# operação, e o sistema tem de recusá-los dizendo o que era possível — não
# gravar calado e deixar a agenda contar uma história impossível.
TRANSICOES = {
    "PENDENTE": ("CONFIRMADA", "CANCELADA"),
    "CONFIRMADA": ("CHEGOU", "CANCELADA", "NAO_COMPARECEU"),
    "CHEGOU": ("ENCERRADA", "CANCELADA"),
    "ENCERRADA": (),
    "CANCELADA": (),
    "NAO_COMPARECEU": (),
}


def mudar_status(cur, id_unidade: int, id_reserva: int, novo: str) -> dict:
    """Move a reserva de status — só pelos caminhos que existem.

    ⚠️ **A reserva não se apaga**, nem mesmo cancelada: é a mesma disciplina do
    razão. "Cancelada" é um fato, e apagar a linha levaria junto a resposta para
    "por que a mesa ficou vazia naquele sábado".
    """
    # ⚠️ **FOR UPDATE** (11/11/2026): sem a trava, o cliente cancelando no site e a
    # recepção marcando CHEGOU ao mesmo tempo liam os dois CONFIRMADA, e quem gravasse
    # por último vencia — uma reserva CANCELADA podia voltar a CHEGOU e segurar mesa.
    cur.execute(
        "SELECT status, nome FROM reservas WHERE id = %s AND id_unidade = %s FOR UPDATE",
        (id_reserva, id_unidade),
    )
    atual = cur.fetchone()
    if not atual:
        raise HTTPException(status_code=404, detail="Reserva não encontrada")
    permitidos = TRANSICOES.get(atual["status"], ())
    if novo not in permitidos:
        fim = (" — ela já terminou o ciclo." if not permitidos
               else f" — daqui só dá para ir a {', '.join(permitidos)}.")
        raise HTTPException(
            status_code=409,
            detail=f"A reserva de {atual['nome']} está {atual['status']}{fim}",
        )
    cur.execute(
        "UPDATE reservas SET status = %s, status_em = now() WHERE id = %s",
        (novo, id_reserva),
    )
    return {"id": id_reserva, "de": atual["status"], "para": novo}
