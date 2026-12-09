"""Métricas do app — o site do cliente (192, pedido do dono de 06/12/2026).

*"Dentro do menu App, uma nova aba Métricas: quantas vezes cada catálogo/cardápio foi acessado,
dentre outras, se foi pelo QR code ou vindo de outro lugar. Informações bem detalhadas para
analisar a eficácia do app."*

Duas metades:
* **`registrar`** — o lote que o site manda (`POST /publico/{loja}/app-eventos`, `text/plain` como
  os eventos do Cardápio Vivo). Um evento `visita` por sessão leva a ORIGEM; os outros (tela,
  catálogo, seção, prato, clique, reserva feita…) herdam a origem pela sessão.
* **`painel`** — o que a aba Métricas mostra: visitas, origem (QR de cada tipo, Instagram, Google,
  digitado…), cada catálogo, telas, pratos, funil, dia/hora, aparelho — e o Cardápio Vivo
  (`cardapio_sessoes`: a mesa É o QR da mesa).

🔑 **A origem é decidida AQUI, não no navegador.** O site manda o que viu (o `o=` do link, o tipo do
QR deduzido do endereço, o domínio de onde veio) e o servidor classifica — inclusive pelo navegador
embutido do Instagram/Facebook/TikTok, que muitas vezes não manda de onde veio.
⚠️ **Sem dado pessoal**: ids aleatórios do navegador; IP só contado em memória; o navegador vira
"celular/Android" e é descartado.
"""

from __future__ import annotations

import re
import time as _tempo
from collections import Counter, defaultdict, deque
from datetime import date, timedelta

from fastapi import HTTPException

from services import reservas as reservas_servico

# --------------------------------------------------------------------------- origens

#: código → (nome na tela, grupo). A ordem é a da tela.
ORIGENS: dict[str, tuple[str, str]] = {
    "qr-cardapio": ("QR code do cardápio (mesa)", "qr"),
    "qr-site": ("QR code do site", "qr"),
    "qr-reserva": ("QR code da reserva", "qr"),
    "qr-fidelidade": ("QR code da fidelidade", "qr"),
    "instagram": ("Instagram", "social"),
    "facebook": ("Facebook", "social"),
    "whatsapp": ("WhatsApp", "social"),
    "tiktok": ("TikTok", "social"),
    "google": ("Google (busca e Maps)", "busca"),
    "busca": ("Outros buscadores", "busca"),
    "email": ("E-mail", "link"),
    "link": ("Link de divulgação", "link"),
    "outro-site": ("Outros sites", "link"),
    "cardapio-vivo": ("Vindo do Cardápio Vivo", "interno"),
    "direto": ("Digitado, favorito ou sem origem", "direto"),
}
GRUPOS = {"qr": "QR codes", "social": "Redes sociais", "busca": "Buscadores", "link": "Links e sites",
          "interno": "Cardápio Vivo", "direto": "Direto"}
#: O que o site pode afirmar sozinho (o `o=` do link, ou o QR deduzido do endereço).
_DO_CLIENTE = set(ORIGENS) - {"outro-site", "busca"}

#: Domínio de onde veio → origem. Confere pelo FIM do domínio (l.instagram.com, m.facebook.com…).
_DOMINIOS = [
    (("instagram.com",), "instagram"),
    (("facebook.com", "fb.com", "fb.me", "messenger.com"), "facebook"),
    (("whatsapp.com", "wa.me"), "whatsapp"),
    (("tiktok.com",), "tiktok"),
    (("google.com", "google.com.br", "goo.gl", "g.page", "googleusercontent.com", "android-app"), "google"),
    (("bing.com", "duckduckgo.com", "yahoo.com", "ecosia.org", "search.brave.com"), "busca"),
    (("mail.google.com", "outlook.live.com", "outlook.office.com", "mail.yahoo.com"), "email"),
]

_PACOTES = [("com.google.android.gm", "email"), ("com.instagram", "instagram"), ("com.facebook", "facebook"),
             ("com.whatsapp", "whatsapp"), ("com.zhiliaoapp", "tiktok"), ("com.ss.android", "tiktok"),
             ("com.google", "google"), ("com.microsoft.office.outlook", "email")]

_ROBO = re.compile(r"bot|crawl|spider|slurp|facebookexternalhit|preview|lighthouse", re.I)


def _dominio_casa(host: str, dominios: tuple[str, ...]) -> bool:
    return any(host == d or host.endswith("." + d) for d in dominios)


def classificar(origem_cliente: str | None, referencia: str | None, navegador: str | None,
                hosts_da_casa: tuple[str, ...] = ()) -> tuple[str, str | None]:
    """(origem, referência gravada). `referencia` é só o DOMÍNIO de onde veio."""
    host = (referencia or "").strip().lower()[:80] or None
    if host and host.startswith("www."):
        host = host[4:]
    if host and hosts_da_casa and _dominio_casa(host, hosts_da_casa):
        host = None  # navegação dentro da casa não é origem
    if origem_cliente in _DO_CLIENTE:
        return origem_cliente, host
    if host:
        # O app do Android manda o PACOTE (android-app://com.instagram.android): vira o domínio.
        for pacote, origem in _PACOTES:
            if host.startswith(pacote):
                return origem, host
        for dominios, origem in _DOMINIOS[::-1]:  # e-mail antes de google (mail.google.com)
            if _dominio_casa(host, dominios):
                return origem, host
        return "outro-site", host
    ua = navegador or ""
    if "Instagram" in ua:
        return "instagram", None
    if "FBAN" in ua or "FBAV" in ua or "FB_IAB" in ua:
        return "facebook", None
    if "musical_ly" in ua or "TikTok" in ua or "BytedanceWebview" in ua:
        return "tiktok", None
    return "direto", None


def aparelho(navegador: str | None) -> tuple[str, str]:
    """(dispositivo, sistema) — o navegador inteiro é descartado depois disto."""
    ua = navegador or ""
    if re.search(r"iPad|Tablet|(Android(?!.*Mobile))", ua):
        disp = "TABLET"
    elif re.search(r"Mobi|iPhone|Android", ua):
        disp = "CELULAR"
    elif ua:
        disp = "COMPUTADOR"
    else:
        disp = "OUTRO"
    if re.search(r"iPhone|iPad|iPod", ua):
        so = "iOS"
    elif "Android" in ua:
        so = "Android"
    elif "Windows" in ua:
        so = "Windows"
    elif "Mac OS" in ua or "Macintosh" in ua:
        so = "Mac"
    elif "Linux" in ua or "CrOS" in ua:
        so = "Linux"
    else:
        so = "Outro"
    return disp, so


# --------------------------------------------------------------------------- gravar

LOTE_MAXIMO = 60
EVENTOS_POR_SESSAO = 2000
LOTES_POR_ORIGEM = 240  # em JANELA_ORIGEM segundos
JANELA_ORIGEM = 600
RETENCAO_DIAS = 25 * 31
_lotes_por_origem: dict[str, deque] = {}


def _freio(origem: str | None) -> None:
    """Conta lotes por endereço, em memória. ⚠️ Só CONTA — o endereço não é guardado."""
    if not origem:
        return
    agora = _tempo.monotonic()
    fila = _lotes_por_origem.setdefault(origem, deque())
    while fila and agora - fila[0] > JANELA_ORIGEM:
        fila.popleft()
    if len(fila) >= LOTES_POR_ORIGEM:
        raise HTTPException(status_code=429, detail="Muitos envios. Tente daqui a pouco.")
    fila.append(agora)
    if len(_lotes_por_origem) > 5000:
        for chave in [k for k, f in _lotes_por_origem.items() if not f][:2500]:
            _lotes_por_origem.pop(chave, None)


def _hosts_da_casa(cur) -> tuple[str, ...]:
    """Os domínios da própria casa (o do site e o do sistema): vir deles não é origem."""
    from services import fidelidade
    hosts = {"botanedeliecafe.com.br", "localhost", "127.0.0.1"}
    url = (fidelidade.config(cur).get("site_url") or "").lower()
    m = re.match(r"https?://([^/:]+)", url)
    if m:
        hosts.add(m.group(1).removeprefix("www."))
    return tuple(hosts)


def registrar(cur, id_unidade: int, lote: dict, ip: str | None, navegador: str | None) -> dict:
    """Grava um lote de UMA sessão. Devolve quantos entraram.

    🔑 A hora é a do SERVIDOR, recuada pela idade que o navegador informa (no máximo 15 min).
    🔑 Catálogo só entra se for desta loja; id inventado vira nulo.
    """
    _freio(ip)
    if navegador and _ROBO.search(navegador):
        return {"gravados": 0}
    if not reservas_servico.ligado(cur, id_unidade):
        raise HTTPException(status_code=404, detail="Loja não encontrada.")
    eventos = lote["eventos"][:LOTE_MAXIMO]
    sessao, visitante = str(lote["sessao"]), str(lote["visitante"])

    cur.execute("SELECT id_unidade, count(*) AS n FROM app_eventos WHERE sessao = %s GROUP BY id_unidade",
                (sessao,))
    ja = cur.fetchall()
    if any(r["id_unidade"] != id_unidade for r in ja):
        raise HTTPException(status_code=409, detail="Sessão de outra casa.")
    sobra = EVENTOS_POR_SESSAO - sum(r["n"] for r in ja)
    if sobra <= 0:
        return {"gravados": 0}
    eventos = eventos[:sobra]

    catalogos = sorted({e["catalogo"] for e in eventos if e.get("catalogo")})
    da_loja: set[int] = set()
    if catalogos:
        cur.execute("""SELECT id_catalogo FROM catalogo_lojas
                        WHERE id_catalogo = ANY(%s) AND id_unidade = %s""", (catalogos, id_unidade))
        da_loja = {r["id_catalogo"] for r in cur.fetchall()}

    disp, so = aparelho(navegador)
    hosts = None
    gravados = 0
    for e in eventos:
        idade = min(max(int(e.get("idade_ms") or 0), 0), 15 * 60 * 1000)
        cat = e.get("catalogo") if e.get("catalogo") in da_loja else None
        alvo = (e.get("alvo") or "").strip()[:80] or None
        if e["tipo"] == "visita":
            hosts = hosts or _hosts_da_casa(cur)
            origem, ref = classificar(e.get("origem"), e.get("referencia"), navegador, hosts)
            cur.execute(
                """INSERT INTO app_eventos (id_unidade, visitante, sessao, tipo, alvo, id_catalogo, origem,
                                            referencia, novo, dispositivo, sistema, idioma, instalado, quando)
                   VALUES (%s, %s, %s, 'visita', %s, %s, %s, %s, %s, %s, %s, %s, %s,
                           now() - make_interval(secs => %s))
                   ON CONFLICT (sessao) WHERE tipo = 'visita' DO NOTHING""",
                (id_unidade, visitante, sessao, alvo, cat, origem, ref, bool(e.get("novo")), disp, so,
                 e.get("idioma"), bool(e.get("instalado")), idade / 1000))
        else:
            cur.execute(
                """INSERT INTO app_eventos (id_unidade, visitante, sessao, tipo, alvo, id_catalogo, quando)
                   VALUES (%s, %s, %s, %s, %s, %s, now() - make_interval(secs => %s))""",
                (id_unidade, visitante, sessao, e["tipo"], alvo, cat, idade / 1000))
        gravados += cur.rowcount
    if lote.get("cliente"):
        vincular(cur, visitante, lote["cliente"])
    return {"gravados": gravados}


def vincular(cur, visitante: str, telefone: str) -> bool:
    """🔑 195: liga este navegador ao cliente identificado.

    🔑 **Decisão do dono (07/12/2026):** *"os clientes que já estão na base não precisam aceitar mais, somente os
    novos"* — o vínculo vale para todo cadastro; o termo novo (que cita o histórico) é o que os NOVOS aceitam.
    ⚠️ O telefone não é gravado nos eventos: ele só acha o cadastro. Telefone inválido ou sem cadastro: não liga,
    calado (métrica nunca atrapalha o cliente nem diz quem existe).
    """
    from services import reserva_clientes as clientes
    # ⚠️ A MESMA régua do cadastro: sem o 55 (a aba pode guardar "5547…" de antes da correção de 07/12).
    fone = clientes.sem_o_55(telefone)
    if not 10 <= len(fone) <= 11:
        return False
    cur.execute("SELECT id FROM reserva_clientes WHERE telefone = %s", (fone,))
    c = cur.fetchone()
    if not c:
        return False
    cur.execute(
        """INSERT INTO app_visitantes (visitante, id_cliente) VALUES (%s, %s)
           ON CONFLICT (visitante, id_cliente) DO UPDATE SET ultimo_em = now()""",
        (visitante, c["id"]))
    return True


def historico_do_cliente(cur, id_cliente: int, limite_visitas: int = 60) -> dict:
    """O histórico de acessos ao app de UM cliente (pedido do dono, 07/12/2026: "histórico de acessos").

    🔑 São os eventos dos navegadores em que ele se identificou (`app_visitantes`) — inclusive o que fez naquele
    aparelho antes de se identificar. Uma linha por VISITA (sessão), com a origem, o aparelho e o que abriu.
    """
    cur.execute("SELECT count(*) AS n, min(primeiro_em) AS desde FROM app_visitantes WHERE id_cliente = %s",
                (id_cliente,))
    v = cur.fetchone()
    if not v["n"]:
        return {"vinculado": False, "aparelhos": 0, "visitas": [], "resumo": None}
    cur.execute(
        """WITH ev AS (
               SELECT e.* FROM app_eventos e
                WHERE e.visitante IN (SELECT visitante FROM app_visitantes WHERE id_cliente = %(c)s)
           ), sess AS (
               SELECT sessao, min(quando) AS inicio, max(quando) AS fim,
                      max(id_unidade) AS id_unidade,
                      max(origem) FILTER (WHERE tipo = 'visita') AS origem,
                      max(referencia) FILTER (WHERE tipo = 'visita') AS referencia,
                      max(dispositivo) FILTER (WHERE tipo = 'visita') AS dispositivo,
                      max(sistema) FILTER (WHERE tipo = 'visita') AS sistema,
                      bool_or(instalado) FILTER (WHERE tipo = 'visita') AS instalado,
                      array_agg(DISTINCT alvo) FILTER (WHERE tipo = 'tela' AND alvo IS NOT NULL) AS telas,
                      array_agg(DISTINCT id_catalogo) FILTER (WHERE tipo = 'catalogo' AND id_catalogo IS NOT NULL)
                          AS catalogos,
                      array_agg(DISTINCT alvo) FILTER (WHERE tipo = 'prato' AND alvo IS NOT NULL) AS pratos,
                      array_agg(DISTINCT alvo) FILTER (WHERE tipo = 'clique' AND alvo IS NOT NULL) AS cliques,
                      array_agg(DISTINCT tipo) FILTER (WHERE tipo IN ('reserva_feita', 'pedido_feito',
                                                                      'vale_comprado', 'checkin', 'cadastro'))
                          AS feitos
                 FROM ev GROUP BY sessao
           )
           SELECT s.*, coalesce(u.apelido, u.nome) AS loja FROM sess s
             LEFT JOIN unidades u ON u.id = s.id_unidade
            ORDER BY s.inicio DESC LIMIT %(lim)s""",
        {"c": id_cliente, "lim": limite_visitas})
    sessoes = cur.fetchall()
    ids_cat = sorted({c for s in sessoes for c in (s["catalogos"] or [])})
    nomes_cat: dict[int, str] = {}
    if ids_cat:
        cur.execute("SELECT id, nome FROM catalogos WHERE id = ANY(%s)", (ids_cat,))
        nomes_cat = {r["id"]: r["nome"] for r in cur.fetchall()}
    feitos_rotulo = {"reserva_feita": "Reservou", "pedido_feito": "Fez pedido", "vale_comprado": "Comprou vale",
                     "checkin": "Check-in", "cadastro": "Cadastrou-se"}
    visitas = [{
        "inicio": s["inicio"].isoformat(), "fim": s["fim"].isoformat(),
        "minutos": max(0, round((s["fim"] - s["inicio"]).total_seconds() / 60)),
        "loja": s["loja"], "origem": s["origem"],
        "origem_rotulo": ORIGENS.get(s["origem"] or "direto", (s["origem"] or "Direto", ""))[0],
        "referencia": s["referencia"], "dispositivo": s["dispositivo"], "sistema": s["sistema"],
        "instalado": bool(s["instalado"]),
        "telas": [TELAS.get(t, t) for t in (s["telas"] or [])],
        "catalogos": [nomes_cat.get(c, f"Cardápio {c}") for c in (s["catalogos"] or [])],
        "pratos": list(s["pratos"] or [])[:12],
        "cliques": [CLIQUES.get(c, c) for c in (s["cliques"] or [])],
        "feitos": [feitos_rotulo.get(f, f) for f in (s["feitos"] or [])],
    } for s in sessoes]
    cur.execute(
        """SELECT count(DISTINCT sessao) AS visitas, max(quando) AS ultimo,
                  count(DISTINCT sessao) FILTER (WHERE quando > now() - interval '30 days') AS visitas_30d
             FROM app_eventos WHERE visitante IN (SELECT visitante FROM app_visitantes WHERE id_cliente = %s)""",
        (id_cliente,))
    r = cur.fetchone()
    return {
        "vinculado": True, "aparelhos": v["n"], "desde": v["desde"].isoformat(),
        "resumo": {"visitas": r["visitas"], "visitas_30d": r["visitas_30d"],
                   "ultimo": r["ultimo"].isoformat() if r["ultimo"] else None},
        "visitas": visitas,
    }


def reter(cur, hoje: date | None = None) -> int:
    """Apaga o bruto além de 25 meses (chamado pelo job diário do Cardápio Vivo)."""
    from relogio import agora_da_casa
    hoje = hoje or agora_da_casa().date()
    cur.execute("DELETE FROM app_eventos WHERE quando < %s::date", (hoje - timedelta(days=RETENCAO_DIAS),))
    apagados = cur.rowcount
    # 195: o vínculo aparelho → cliente segue a mesma régua (sem uso há 25 meses, sai).
    cur.execute("DELETE FROM app_visitantes WHERE ultimo_em < %s::date", (hoje - timedelta(days=RETENCAO_DIAS),))
    return apagados


# --------------------------------------------------------------------------- painel

#: As telas do site com o nome que a casa entende.
TELAS = {
    "inicio": "Início", "catalogos": "Todos os cardápios", "lojas": "Escolha da loja",
    "quem": "Identificação (telefone)", "reserva": "Reserva", "pronto": "Reserva feita",
    "cardapio": "Cardápio", "secao": "Seção do cardápio", "carrinho": "Carrinho",
    "pedido-pronto": "Pedido enviado", "pedido-pix": "Pix do pedido", "meus-pedidos": "Meus pedidos",
    "vale": "Vale-presente", "vale-pix": "Pix do vale", "meus-vales": "Meus vales",
    "fidelidade": "Fidelidade", "contato": "Fale com a gente",
}
CLIQUES = {"whatsapp": "WhatsApp da casa", "como-chegar": "Como chegar (mapa)",
           "avaliacao": "Avaliar no Google", "telefone": "Ligar", "instagram": "Instagram da casa",
           "pdf": "Cardápio em PDF"}
DIAS_SEMANA = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]

_SESSOES = """
WITH ev AS (
    SELECT * FROM app_eventos
     WHERE id_unidade = ANY(%(lojas)s) AND quando >= %(inicio)s::date AND quando < %(fim)s::date + 1
), ses AS (
    SELECT sessao, min(id_unidade) AS id_unidade, min(visitante::text) AS visitante, min(quando) AS inicio,
           count(*) FILTER (WHERE tipo = 'tela') AS telas,
           bool_or(tipo = 'catalogo') AS catalogo,
           bool_or(tipo = 'prato') AS prato,
           bool_or(tipo = 'tela' AND alvo = 'reserva') AS reserva_aberta,
           bool_or(tipo = 'reserva_feita') AS reserva_feita,
           bool_or(tipo = 'tela' AND alvo = 'carrinho') AS carrinho,
           bool_or(tipo = 'pedido_feito') AS pedido_feito,
           bool_or(tipo = 'vale_comprado') AS vale,
           bool_or(tipo = 'checkin') AS checkin,
           bool_or(tipo = 'cadastro') AS cadastro,
           bool_or(tipo = 'clique') AS clicou,
           max(quando) - min(quando) AS duracao
      FROM ev GROUP BY sessao
)
SELECT s.*, extract(isodow FROM s.inicio)::int AS dow, extract(hour FROM s.inicio)::int AS hora,
       s.inicio::date AS dia,
       coalesce(v.origem, 'direto') AS origem, v.referencia, coalesce(v.novo, false) AS novo,
       coalesce(v.dispositivo, 'OUTRO') AS dispositivo, coalesce(v.sistema, 'Outro') AS sistema,
       coalesce(v.idioma, 'pt') AS idioma, coalesce(v.instalado, false) AS instalado,
       v.id_catalogo AS qr_catalogo
  FROM ses s LEFT JOIN app_eventos v ON v.sessao = s.sessao AND v.tipo = 'visita'
"""


def _sessoes(cur, lojas: list[int], inicio: date, fim: date) -> list[dict]:
    cur.execute(_SESSOES, {"lojas": lojas, "inicio": inicio, "fim": fim})
    return [dict(r) for r in cur.fetchall()]


def _pct(a: float, b: float) -> float:
    return round(a * 100 / b, 1) if b else 0.0


def _resumo(sessoes: list[dict]) -> dict:
    n = len(sessoes)
    visitantes = {s["visitante"] for s in sessoes}
    novos = {s["visitante"] for s in sessoes if s["novo"]}
    qr = sum(1 for s in sessoes if ORIGENS.get(s["origem"], ("", ""))[1] == "qr")
    duracoes = sorted(s["duracao"].total_seconds() for s in sessoes if s["duracao"] is not None)
    mediana = duracoes[len(duracoes) // 2] if duracoes else 0
    conta = lambda k: sum(1 for s in sessoes if s[k])  # noqa: E731
    return {
        "visitas": n, "visitantes": len(visitantes), "novos": len(novos),
        "recorrentes": len(visitantes - novos),
        "via_qr": qr, "via_qr_pct": _pct(qr, n),
        "telas_por_visita": round(sum(s["telas"] for s in sessoes) / n, 1) if n else 0,
        "tempo_mediano_s": int(mediana),
        "abriram_cardapio": conta("catalogo"), "abriram_cardapio_pct": _pct(conta("catalogo"), n),
        "reservas": conta("reserva_feita"), "pedidos": conta("pedido_feito"), "vales": conta("vale"),
        "checkins": conta("checkin"), "cadastros": conta("cadastro"),
        "conversao_pct": _pct(sum(1 for s in sessoes if s["reserva_feita"] or s["pedido_feito"] or s["vale"]), n),
        "instalado": conta("instalado"),
    }


def _contar(sessoes: list[dict], chave: str) -> list[dict]:
    c = Counter(s[chave] for s in sessoes)
    n = len(sessoes)
    return [{"chave": k, "visitas": v, "pct": _pct(v, n)} for k, v in c.most_common()]


def painel(cur, lojas: list[int], inicio: date, fim: date) -> dict:
    """🔑 (09/12/2026) `lojas`: uma (a de sempre), outra, ou a rede inteira. Cada sessão do app é de UMA loja só
    (`registrar` recusa misturar), então juntar lojas não conta visita duas vezes; visitante é distinto na rede toda.
    Com mais de uma loja, `por_loja` compara as lojas lado a lado."""
    sessoes = _sessoes(cur, lojas, inicio, fim)
    dias = (fim - inicio).days + 1
    antes = _sessoes(cur, lojas, inicio - timedelta(days=dias), inicio - timedelta(days=1))
    n = len(sessoes)

    # Origens: visitas, visitantes e o que fizeram.
    por_origem: dict[str, list[dict]] = defaultdict(list)
    for s in sessoes:
        por_origem[s["origem"]].append(s)
    origens = []
    for codigo, (nome, grupo) in ORIGENS.items():
        lista = por_origem.get(codigo, [])
        if not lista:
            continue
        refs = Counter(s["referencia"] for s in lista if s["referencia"])
        origens.append({
            "origem": codigo, "nome": nome, "grupo": grupo, "visitas": len(lista), "pct": _pct(len(lista), n),
            "visitantes": len({s["visitante"] for s in lista}),
            "abriram_cardapio": sum(1 for s in lista if s["catalogo"]),
            "reservas": sum(1 for s in lista if s["reserva_feita"]),
            "pedidos": sum(1 for s in lista if s["pedido_feito"]),
            "conversao_pct": _pct(sum(1 for s in lista if s["reserva_feita"] or s["pedido_feito"] or s["vale"]),
                                  len(lista)),
            "dominios": [{"dominio": d, "visitas": v} for d, v in refs.most_common(5)],
        })
    grupos = Counter()
    for o in origens:
        grupos[o["grupo"]] += o["visitas"]
    por_grupo = [{"grupo": g, "nome": GRUPOS[g], "visitas": grupos[g], "pct": _pct(grupos[g], n)}
                 for g in GRUPOS if grupos[g]]

    params = {"lojas": lojas, "inicio": inicio, "fim": fim}
    janela = "id_unidade = ANY(%(lojas)s) AND quando >= %(inicio)s::date AND quando < %(fim)s::date + 1"
    origem_da = {s["sessao"]: s["origem"] for s in sessoes}

    # Catálogos: aberturas, por origem (QR × outros), seções e pratos.
    cur.execute(f"""SELECT e.id_catalogo, e.tipo, e.alvo, e.sessao, e.visitante::text AS visitante
                      FROM app_eventos e
                     WHERE {janela} AND e.id_catalogo IS NOT NULL
                       AND e.tipo IN ('catalogo', 'secao', 'prato', 'pedido_feito')""", params)  # noqa: S608
    por_cat: dict[int, dict] = {}
    for r in cur.fetchall():
        c = por_cat.setdefault(r["id_catalogo"], {"aberturas": 0, "sessoes": set(), "visitantes": set(),
                                                  "secoes": Counter(), "pratos": Counter(), "pedidos": 0})
        if r["tipo"] == "catalogo":
            c["aberturas"] += 1
            c["sessoes"].add(r["sessao"])
            c["visitantes"].add(r["visitante"])
        elif r["tipo"] == "secao" and r["alvo"]:
            c["secoes"][r["alvo"]] += 1
        elif r["tipo"] == "prato" and r["alvo"]:
            c["pratos"][r["alvo"]] += 1
        elif r["tipo"] == "pedido_feito":
            c["pedidos"] += 1
    # QR do cardápio que abriu este catálogo (a visita traz o catálogo do QR).
    qr_do_cat = Counter(s["qr_catalogo"] for s in sessoes if s["origem"] == "qr-cardapio" and s["qr_catalogo"])
    nomes = {}
    if por_cat or qr_do_cat:
        cur.execute("""SELECT c.id, c.nome, c.origem,
                              EXISTS (SELECT 1 FROM cardapio_vivos v WHERE v.id_catalogo = c.id) AS cardapio_vivo
                         FROM catalogos c WHERE c.id = ANY(%s)""",
                    (list(set(por_cat) | set(qr_do_cat)),))
        nomes = {r["id"]: dict(r) for r in cur.fetchall()}
    catalogos = []
    for cid in set(por_cat) | set(qr_do_cat):
        c = por_cat.get(cid) or {"aberturas": 0, "sessoes": set(), "visitantes": set(),
                                 "secoes": Counter(), "pratos": Counter(), "pedidos": 0}
        origens_cat = Counter(origem_da.get(s, "direto") for s in c["sessoes"])
        via_qr = sum(v for k, v in origens_cat.items() if ORIGENS.get(k, ("", ""))[1] == "qr")
        info = nomes.get(cid, {})
        catalogos.append({
            "id_catalogo": cid, "nome": info.get("nome") or f"Catálogo {cid}",
            "tipo": "Cardápio Vivo" if info.get("cardapio_vivo") else (
                "PDF" if info.get("origem") and info.get("origem") != "PRODUTOS" else "Cardápio"),
            "aberturas": c["aberturas"], "visitas": len(c["sessoes"]), "visitantes": len(c["visitantes"]),
            "pct_das_visitas": _pct(len(c["sessoes"]), n),
            "via_qr": via_qr, "via_qr_pct": _pct(via_qr, len(c["sessoes"])),
            "leituras_do_qr": qr_do_cat.get(cid, 0),
            "por_origem": [{"origem": k, "nome": ORIGENS.get(k, (k, ""))[0], "visitas": v}
                           for k, v in origens_cat.most_common()],
            "secoes": [{"nome": k, "vezes": v} for k, v in c["secoes"].most_common(8)],
            "pratos": [{"nome": k, "vezes": v} for k, v in c["pratos"].most_common(10)],
            "pedidos": c["pedidos"],
        })
    catalogos.sort(key=lambda x: (-x["aberturas"], x["nome"]))

    # Telas, cliques e pratos.
    cur.execute(f"""SELECT tipo, alvo, count(*) AS vezes, count(DISTINCT sessao) AS visitas
                      FROM app_eventos WHERE {janela} AND tipo IN ('tela', 'clique') AND alvo IS NOT NULL
                     GROUP BY tipo, alvo ORDER BY vezes DESC""", params)  # noqa: S608
    telas, cliques = [], []
    for r in cur.fetchall():
        if r["tipo"] == "tela":
            telas.append({"tela": r["alvo"], "nome": TELAS.get(r["alvo"], r["alvo"]), "vezes": r["vezes"],
                          "visitas": r["visitas"], "pct": _pct(r["visitas"], n)})
        else:
            cliques.append({"clique": r["alvo"], "nome": CLIQUES.get(r["alvo"], r["alvo"]), "vezes": r["vezes"],
                            "visitas": r["visitas"], "pct": _pct(r["visitas"], n)})
    cur.execute(f"""SELECT e.alvo, e.id_catalogo, c.nome AS catalogo, count(*) AS vezes,
                           count(DISTINCT e.sessao) AS visitas
                      FROM app_eventos e LEFT JOIN catalogos c ON c.id = e.id_catalogo
                     WHERE {janela.replace('id_unidade', 'e.id_unidade').replace('quando', 'e.quando')}
                       AND e.tipo = 'prato' AND e.alvo IS NOT NULL
                     GROUP BY e.alvo, e.id_catalogo, c.nome ORDER BY vezes DESC, e.alvo LIMIT 20""",
                params)  # noqa: S608
    pratos = [dict(r) for r in cur.fetchall()]

    # Funil.
    funil = [
        {"passo": "visita", "nome": "Abriram o app", "visitas": n},
        {"passo": "catalogo", "nome": "Abriram um cardápio", "visitas": sum(1 for s in sessoes if s["catalogo"])},
        {"passo": "prato", "nome": "Abriram um prato", "visitas": sum(1 for s in sessoes if s["prato"])},
        {"passo": "reserva_aberta", "nome": "Abriram a reserva", "visitas": sum(1 for s in sessoes if s["reserva_aberta"])},
        {"passo": "reserva_feita", "nome": "Reservaram", "visitas": sum(1 for s in sessoes if s["reserva_feita"])},
        {"passo": "carrinho", "nome": "Abriram o carrinho", "visitas": sum(1 for s in sessoes if s["carrinho"])},
        {"passo": "pedido_feito", "nome": "Enviaram pedido", "visitas": sum(1 for s in sessoes if s["pedido_feito"])},
    ]
    for f in funil:
        f["pct"] = _pct(f["visitas"], n)

    # Tempo: por dia, por hora, por dia da semana.
    por_dia_c = defaultdict(lambda: {"visitas": 0, "via_qr": 0, "visitantes": set()})
    for s in sessoes:
        d = por_dia_c[s["dia"]]
        d["visitas"] += 1
        d["visitantes"].add(s["visitante"])
        if ORIGENS.get(s["origem"], ("", ""))[1] == "qr":
            d["via_qr"] += 1
    por_dia = []
    for k in range(dias):
        d = inicio + timedelta(days=k)
        x = por_dia_c.get(d)
        por_dia.append({"data": d.isoformat(), "visitas": x["visitas"] if x else 0,
                        "via_qr": x["via_qr"] if x else 0, "visitantes": len(x["visitantes"]) if x else 0})
    horas = Counter(s["hora"] for s in sessoes)
    dows = Counter(s["dow"] for s in sessoes)

    # Conferência com o que entrou de verdade (reservas e pedidos pelo site).
    cur.execute("""SELECT count(*) AS n FROM reservas WHERE id_unidade = ANY(%(lojas)s) AND origem = 'SITE'
                      AND criado_em >= %(inicio)s::date AND criado_em < %(fim)s::date + 1""", params)
    reservas_site = cur.fetchone()["n"]
    cur.execute("""SELECT count(*) AS n, coalesce(sum(total), 0) AS total FROM pedidos
                    WHERE id_unidade = ANY(%(lojas)s) AND origem = 'SITE'
                      AND criado_em >= %(inicio)s::date AND criado_em < %(fim)s::date + 1
                      AND situacao NOT IN ('RECUSADO', 'CANCELADO')""", params)
    ped = cur.fetchone()

    # O Cardápio Vivo: a mesa É o QR da mesa; sem mesa, vitrine/link/vindo do app.
    cur.execute("""SELECT count(*) AS sessoes, count(*) FILTER (WHERE id_mesa IS NOT NULL) AS mesa
                     FROM cardapio_sessoes
                    WHERE id_unidade = ANY(%(lojas)s) AND inicio >= %(inicio)s::date AND inicio < %(fim)s::date + 1""",
                params)
    cv = dict(cur.fetchone())
    cur.execute("""SELECT m.nome AS mesa, s2.nome AS salao, count(*) AS sessoes
                     FROM cardapio_sessoes s JOIN mesas m ON m.id = s.id_mesa
                     LEFT JOIN saloes s2 ON s2.id = m.id_salao
                    WHERE s.id_unidade = ANY(%(lojas)s) AND s.inicio >= %(inicio)s::date AND s.inicio < %(fim)s::date + 1
                    GROUP BY m.nome, s2.nome ORDER BY sessoes DESC, m.nome LIMIT 12""", params)
    cv["mesas"] = [dict(r) for r in cur.fetchall()]
    cur.execute("""SELECT e.id_catalogo, c.nome, count(DISTINCT e.id_sessao) AS sessoes,
                          count(DISTINCT e.id_sessao) FILTER (WHERE e.id_mesa IS NOT NULL) AS mesa
                     FROM cardapio_eventos e JOIN catalogos c ON c.id = e.id_catalogo
                    WHERE e.id_unidade = ANY(%(lojas)s) AND e.quando >= %(inicio)s::date AND e.quando < %(fim)s::date + 1
                    GROUP BY e.id_catalogo, c.nome ORDER BY sessoes DESC, c.nome LIMIT 10""", params)
    cv["catalogos"] = [dict(r) for r in cur.fetchall()]

    cur.execute("SELECT min(quando)::date AS desde FROM app_eventos WHERE id_unidade = ANY(%s)", (lojas,))
    desde = cur.fetchone()["desde"]

    por_loja = []
    if len(lojas) > 1:
        cur.execute("SELECT id, coalesce(apelido, nome) AS nome FROM unidades WHERE id = ANY(%s) ORDER BY matriz DESC, id",
                    (lojas,))
        for u in cur.fetchall():
            daqui = [x for x in sessoes if x["id_unidade"] == u["id"]]
            r = _resumo(daqui)
            por_loja.append({"id_unidade": u["id"], "loja": u["nome"], "visitas": r["visitas"],
                             "visitantes": r["visitantes"], "novos": r["novos"], "via_qr_pct": r["via_qr_pct"],
                             "abriram_cardapio_pct": r["abriram_cardapio_pct"], "reservas": r["reservas"],
                             "pedidos": r["pedidos"], "vales": r["vales"], "conversao_pct": r["conversao_pct"],
                             "pct_das_visitas": _pct(r["visitas"], n)})

    return {
        "inicio": inicio.isoformat(), "fim": fim.isoformat(),
        "desde": desde.isoformat() if desde else None,
        "resumo": _resumo(sessoes), "anterior": _resumo(antes),
        "por_grupo": por_grupo, "origens": origens,
        "catalogos": catalogos, "telas": telas, "cliques": cliques, "pratos": pratos, "funil": funil,
        "por_dia": por_dia,
        "por_hora": [{"hora": h, "visitas": horas.get(h, 0)} for h in range(24)],
        "por_dia_semana": [{"dia": k + 1, "nome": DIAS_SEMANA[k], "visitas": dows.get(k + 1, 0)} for k in range(7)],
        "dispositivos": _contar(sessoes, "dispositivo"), "sistemas": _contar(sessoes, "sistema"),
        "idiomas": _contar(sessoes, "idioma"),
        "confirmado": {"reservas_site": reservas_site, "pedidos_site": ped["n"], "pedidos_total": float(ped["total"])},
        "cardapio_vivo": cv,
        "lojas": lojas, "por_loja": por_loja,
    }


def links_de_divulgacao(cur, loja: int) -> list[dict]:
    """Os links que dizem de onde vieram: na bio do Instagram, no status do WhatsApp…"""
    from services import fidelidade
    base = f"{fidelidade.config(cur)['site_url']}/?loja={loja}"
    return [{"origem": o, "nome": ORIGENS[o][0], "onde": onde, "link": f"{base}&o={o}"}
            for o, onde in [("instagram", "bio e stories do Instagram"),
                            ("whatsapp", "status, grupos e mensagens"),
                            ("facebook", "página e posts do Facebook"),
                            ("google", "Perfil da empresa no Google (site)"),
                            ("tiktok", "bio do TikTok"),
                            ("email", "assinatura e e-mails"),
                            ("link", "qualquer outro lugar")]]
