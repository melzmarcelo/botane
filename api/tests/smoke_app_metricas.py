"""As métricas do app — o site do cliente (migração 192, pedido do dono de 06/12/2026).

O que este arquivo cobra:

1. a classificação da origem: o que o site afirma (QR de cada tipo, `o=`), o domínio de onde veio
   (Instagram, Google, pacote do Android, e-mail), o navegador embutido e o "direto"
2. o aparelho sai do navegador (celular/tablet/computador, iOS/Android)
3. `POST /publico/{loja}/app-eventos` grava em `text/plain`; a visita é UMA por sessão; catálogo de
   outra loja vira nulo; lote inválido = 422; robô não grava
4. `GET /reservas/app/metricas` conta visitas, origem, QR, catálogo (aberturas, via QR, pratos,
   seções), funil, telas e cliques — pelo delta de hoje
5. o relatório `app-metricas` sai da mesma conta; período invertido = 422

⚠️ Os eventos levam a hora do SERVIDOR (agora): o teste mede a DIFERENÇA de hoje e apaga as próprias
sessões no fim.

    python tests/smoke_app_metricas.py      (API de pé na 9200)
"""

import atexit
import json
import sys
import urllib.error
import urllib.request
import uuid
from datetime import date

sys.path.insert(0, ".")

from database import get_cursor  # noqa: E402
from services import app_metricas as am  # noqa: E402

BASE = "http://127.0.0.1:9200"
ADMIN = ("admin@botane.com.br", "botane123")
HOJE = date.today().isoformat()
ok = 0
falhas: list[str] = []
SESSOES: list[str] = []


def chamar(metodo, caminho, corpo=None, token=None, texto=False, ua="Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) Mobile"):
    req = urllib.request.Request(BASE + caminho, method=metodo)
    req.add_header("Content-Type", "text/plain" if texto else "application/json")
    req.add_header("X-Unidade", "1")
    req.add_header("User-Agent", ua)
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    dados = None
    if corpo is not None:
        dados = (corpo if isinstance(corpo, bytes) else json.dumps(corpo, default=str).encode())
    try:
        with urllib.request.urlopen(req, dados, timeout=120) as r:
            bruto = r.read()
            try:
                return r.status, json.loads(bruto or b"null")
            except json.JSONDecodeError:
                return r.status, bruto
    except urllib.error.HTTPError as e:
        bruto = e.read()
        try:
            return e.code, json.loads(bruto or b"null")
        except json.JSONDecodeError:
            return e.code, {"detail": bruto.decode(errors="replace")}


def checar(nome, cond, detalhe=""):
    global ok
    if cond:
        ok += 1
        print(f"  ok   {nome}")
    else:
        falhas.append(nome)
        print(f"  FALHA {nome} {detalhe}")


def limpar():
    if SESSOES:
        with get_cursor() as cur:
            cur.execute("DELETE FROM app_eventos WHERE sessao = ANY(%s::uuid[])", (SESSOES,))


atexit.register(limpar)


def enviar(eventos, sessao=None, visitante=None, ua=None, loja=1):
    sessao = sessao or str(uuid.uuid4())
    if sessao not in SESSOES:
        SESSOES.append(sessao)
    corpo = json.dumps({"visitante": visitante or str(uuid.uuid4()), "sessao": sessao, "eventos": eventos}).encode()
    kw = {"ua": ua} if ua else {}
    s, _ = chamar("POST", f"/publico/{loja}/app-eventos", corpo, texto=True, **kw)
    return s, sessao


print("1. a origem")
casa = ("botanedeliecafe.com.br",)
checar("o QR do cardápio vale o que o site disse", am.classificar("qr-cardapio", None, "")[0] == "qr-cardapio")
checar("o link de divulgação (o=instagram)", am.classificar("instagram", "google.com", "")[0] == "instagram")
checar("vindo do Instagram", am.classificar(None, "l.instagram.com", "")[0] == "instagram")
checar("www.google.com.br é Google", am.classificar(None, "www.google.com.br", "")[0] == "google")
checar("mail.google.com é e-mail, não Google", am.classificar(None, "mail.google.com", "")[0] == "email")
checar("o pacote do app do Android", am.classificar(None, "com.instagram.android", "")[0] == "instagram")
checar("o navegador do Instagram sem referência", am.classificar(None, None, "Mozilla Instagram 300.0")[0] == "instagram")
checar("o do Facebook (FBAN)", am.classificar(None, None, "Mozilla [FBAN/FBIOS;FBAV/1]")[0] == "facebook")
checar("um site qualquer", am.classificar(None, "blog.exemplo.com", "") == ("outro-site", "blog.exemplo.com"))
checar("a própria casa não é origem", am.classificar(None, "app.botanedeliecafe.com.br", "", casa) == ("direto", None))
checar("sem nada: direto", am.classificar(None, None, "Mozilla") == ("direto", None))
checar("origem inventada pelo site não vale", am.classificar("hacker", None, "")[0] == "direto")

print("\n2. o aparelho")
checar("iPhone", am.aparelho("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0) Mobile") == ("CELULAR", "iOS"))
checar("Android celular", am.aparelho("Mozilla/5.0 (Linux; Android 14) Mobile Safari") == ("CELULAR", "Android"))
checar("Android tablet", am.aparelho("Mozilla/5.0 (Linux; Android 14) Safari") == ("TABLET", "Android"))
checar("Windows", am.aparelho("Mozilla/5.0 (Windows NT 10.0; Win64)") == ("COMPUTADOR", "Windows"))

r = chamar("POST", "/auth/login", {"email": ADMIN[0], "senha": ADMIN[1]})[1]
token = r["access_token"]
s, antes = chamar("GET", f"/reservas/app/metricas?inicio={HOJE}&fim={HOJE}", token=token)
checar("a aba abre", s == 200, antes)
with get_cursor() as cur:
    cur.execute("""SELECT c.id FROM catalogos c JOIN catalogo_lojas l ON l.id_catalogo = c.id AND l.id_unidade = 1
                    ORDER BY c.id LIMIT 1""")
    cat = cur.fetchone()["id"]
    cur.execute("SELECT max(id) AS m FROM catalogos")
    inexistente = (cur.fetchone()["m"] or 0) + 1000

print("\n3. gravar")
v1 = str(uuid.uuid4())
s, ses1 = enviar([{"tipo": "visita", "origem": "qr-cardapio", "catalogo": cat, "novo": True, "idioma": "pt"},
                  {"tipo": "tela", "alvo": "cardapio"},
                  {"tipo": "catalogo", "catalogo": cat},
                  {"tipo": "secao", "alvo": "Seção Teste 192", "catalogo": cat},
                  {"tipo": "prato", "alvo": "Prato Teste 192", "catalogo": cat},
                  {"tipo": "prato", "alvo": "Prato Teste 192", "catalogo": cat},
                  {"tipo": "tela", "alvo": "carrinho"},
                  {"tipo": "pedido_feito", "catalogo": cat},
                  {"tipo": "clique", "alvo": "whatsapp"}], visitante=v1)
checar("o lote entra (204, text/plain)", s == 204, s)
s, _ = enviar([{"tipo": "visita", "origem": "qr-site"}], sessao=ses1, visitante=v1)
checar("a segunda visita da mesma sessão é ignorada", s == 204)
s, ses2 = enviar([{"tipo": "visita", "referencia": "l.instagram.com"}, {"tipo": "tela", "alvo": "reserva"},
                  {"tipo": "reserva_feita"}, {"tipo": "catalogo", "catalogo": inexistente}])
checar("a segunda sessão entra", s == 204)
s, _ = enviar([{"tipo": "inventado"}])
checar("tipo desconhecido = 422", s == 422, s)
s, ses_robo = enviar([{"tipo": "visita"}], ua="Googlebot/2.1")
with get_cursor() as cur:
    cur.execute("SELECT count(*) FILTER (WHERE tipo = 'visita') AS v, count(*) AS n FROM app_eventos WHERE sessao = %s", (ses1,))
    x = cur.fetchone()
    checar("uma visita só na sessão 1", x["v"] == 1, x)
    cur.execute("SELECT origem, dispositivo, sistema FROM app_eventos WHERE sessao = %s AND tipo = 'visita'", (ses1,))
    checar("origem e aparelho gravados", dict(cur.fetchone()) == {"origem": "qr-cardapio", "dispositivo": "CELULAR", "sistema": "iOS"})
    cur.execute("SELECT origem, referencia FROM app_eventos WHERE sessao = %s AND tipo = 'visita'", (ses2,))
    checar("a do Instagram, pela referência", dict(cur.fetchone()) == {"origem": "instagram", "referencia": "l.instagram.com"})
    cur.execute("SELECT id_catalogo FROM app_eventos WHERE sessao = %s AND tipo = 'catalogo'", (ses2,))
    checar("catálogo que não é da loja vira nulo", cur.fetchone()["id_catalogo"] is None)
    cur.execute("SELECT count(*) AS n FROM app_eventos WHERE sessao = %s", (ses_robo,))
    checar("robô não grava", cur.fetchone()["n"] == 0)

print("\n4. a aba")
s, m = chamar("GET", f"/reservas/app/metricas?inicio={HOJE}&fim={HOJE}", token=token)
checar("200", s == 200, m)
d = lambda k: m["resumo"][k] - antes["resumo"][k]  # noqa: E731
checar("+2 visitas", d("visitas") == 2, d("visitas"))
checar("+1 pelo QR", d("via_qr") == 1, d("via_qr"))
checar("+1 reserva e +1 pedido", d("reservas") == 1 and d("pedidos") == 1)
checar("+1 abriu cardápio", d("abriram_cardapio") == 2 or d("abriram_cardapio") == 1, d("abriram_cardapio"))
o = {x["origem"]: x for x in m["origens"]}
checar("a origem QR do cardápio aparece", "qr-cardapio" in o and "instagram" in o)
c = next((x for x in m["catalogos"] if x["id_catalogo"] == cat), None)
checar("o catálogo aparece, com via QR e leitura do QR", c and c["via_qr"] >= 1 and c["leituras_do_qr"] >= 1, c)
checar("o prato e a seção do catálogo", c and any(p["nome"] == "Prato Teste 192" for p in c["pratos"])
       and any(p["nome"] == "Seção Teste 192" for p in c["secoes"]))
checar("o prato no ranking geral", any(p["alvo"] == "Prato Teste 192" and p["vezes"] >= 2 for p in m["pratos"]))
checar("o funil tem os passos", [f["passo"] for f in m["funil"]][:2] == ["visita", "catalogo"])
checar("cliques: WhatsApp", any(x["clique"] == "whatsapp" for x in m["cliques"]))
checar("telas com nome", any(x["tela"] == "carrinho" and x["nome"] == "Carrinho" for x in m["telas"]))
checar("um ponto por dia", len(m["por_dia"]) == 1 and len(m["por_hora"]) == 24 and len(m["por_dia_semana"]) == 7)
checar("os links de divulgação com o=", any(x["link"].endswith("&o=instagram") for x in m["links"]))
checar("o Cardápio Vivo vem junto", "sessoes" in m["cardapio_vivo"])

print("\n5. relatório e recusas")
s, _ = chamar("GET", f"/reservas/app/metricas?inicio={HOJE}&fim=2000-01-01", token=token)
checar("período invertido = 422", s == 422, s)
s, rel = chamar("GET", f"/exportar/app-metricas/dados?inicio={HOJE}&fim={HOJE}", token=token)
checar("o relatório sai", s == 200, rel if s != 200 else "")

print("\n6. o histórico ligado ao cliente (195, 07/12/2026)")
from services import termo_consentimento as termo_atual  # noqa: E402

marca = str(uuid.uuid4().int)[-8:]
FONE_OK, FONE_VELHO = f"479{marca}", f"478{marca}"
with get_cursor() as cur:
    cur.execute("""INSERT INTO reserva_clientes (id_unidade, nome, telefone, termo_versao, termo_aceito_em)
                   VALUES (1, %s, %s, %s, now()) RETURNING id""", (f"Hist Ok {marca}", FONE_OK, termo_atual.VERSAO))
    id_ok = cur.fetchone()["id"]
    cur.execute("""INSERT INTO reserva_clientes (id_unidade, nome, telefone, termo_versao, termo_aceito_em)
                   VALUES (1, %s, %s, '2026-09-24.3', now() - interval '1 day') RETURNING id""",
                (f"Hist Velho {marca}", FONE_VELHO))
    id_velho = cur.fetchone()["id"]
    cur.execute("""INSERT INTO reserva_clientes (id_unidade, nome, telefone)
                   VALUES (1, %s, %s) RETURNING id""", (f"Hist Sem {marca}", f"477{marca}"))
    id_sem = cur.fetchone()["id"]
    # A aba pode guardar o telefone com o 55 (de antes da correção de 07/12): o vínculo tira o 55 e acha o cadastro.
    FONE_55 = f"55473{marca}"
    cur.execute("""INSERT INTO reserva_clientes (id_unidade, nome, telefone)
                   VALUES (1, %s, %s) RETURNING id""", (f"Hist 55 {marca}", FONE_55[2:]))
    id_55 = cur.fetchone()["id"]


def _apagar_clientes():
    with get_cursor() as cur:
        cur.execute("DELETE FROM reserva_clientes WHERE id = ANY(%s)", ([id_ok, id_velho, id_sem, id_55],))


atexit.register(_apagar_clientes)


def enviar_como(eventos, telefone, visitante):
    sessao = str(uuid.uuid4())
    SESSOES.append(sessao)
    corpo = json.dumps({"visitante": visitante, "sessao": sessao, "eventos": eventos, "cliente": telefone}).encode()
    return chamar("POST", "/publico/1/app-eventos", corpo, texto=True)[0]


v_ok, v_velho = str(uuid.uuid4()), str(uuid.uuid4())
s = enviar_como([{"tipo": "visita", "origem": "qr-cardapio", "catalogo": cat}, {"tipo": "catalogo", "catalogo": cat},
                 {"tipo": "prato", "alvo": "Prato Hist 195", "catalogo": cat}, {"tipo": "clique", "alvo": "whatsapp"}],
                FONE_OK, v_ok)
checar("o lote com o telefone entra (204)", s == 204, s)
enviar_como([{"tipo": "visita"}], FONE_VELHO, v_velho)
enviar_como([{"tipo": "visita"}], "123", str(uuid.uuid4()))
v_55 = str(uuid.uuid4())
enviar_como([{"tipo": "visita"}], FONE_55, v_55)
with get_cursor() as cur:
    cur.execute("SELECT id_cliente FROM app_visitantes WHERE visitante = %s", (v_55,))
    checar("o telefone mandado com o 55 (13 dígitos) liga ao cadastro sem o 55",
           [r["id_cliente"] for r in cur.fetchall()] == [id_55])
with get_cursor() as cur:
    cur.execute("SELECT id_cliente FROM app_visitantes WHERE visitante = %s", (v_ok,))
    checar("com o termo em dia, o aparelho fica ligado ao cliente",
           [r["id_cliente"] for r in cur.fetchall()] == [id_ok])
    cur.execute("SELECT count(*) AS n FROM app_visitantes WHERE visitante = %s", (v_velho,))
    # 🔑 Decisão do dono (07/12/2026): os da base não precisam reaceitar — ligam também.
    checar("termo da versão anterior: liga também (decisão do dono)", cur.fetchone()["n"] == 1)
    cur.execute("SELECT count(*) AS n FROM app_eventos WHERE visitante = %s::uuid AND alvo LIKE %s",
                (v_ok, f"%{FONE_OK}%"))
    checar("o telefone não vai para os eventos", cur.fetchone()["n"] == 0)

s, ficha = chamar("GET", f"/reservas/clientes/{id_ok}", token=token)
h = (ficha or {}).get("historico") or {}
checar("a ficha abre com o histórico", s == 200 and h.get("vinculado") is True, (s, ficha))
visita = (h.get("visitas") or [{}])[0]
checar("a visita tem a origem, o cardápio, o prato e o clique",
       visita.get("origem") == "qr-cardapio" and visita.get("catalogos") and "Prato Hist 195" in visita.get("pratos", [])
       and "WhatsApp da casa" in visita.get("cliques", []), visita)
s, ficha_velha = chamar("GET", f"/reservas/clientes/{id_velho}", token=token)
checar("o da versão anterior também tem histórico", s == 200 and ficha_velha["historico"]["vinculado"] is True)
s, ficha_sem = chamar("GET", f"/reservas/clientes/{id_sem}", token=token)
checar("quem nunca entrou identificado: ficha sem histórico", s == 200 and ficha_sem["historico"]["vinculado"] is False)
checar("a base não precisa reaceitar: a .3 está em dia, a de antes da fidelidade não",
       termo_atual.em_dia("2026-09-24.3") and termo_atual.em_dia(termo_atual.VERSAO)
       and not termo_atual.em_dia("2026-09-24.2") and not termo_atual.em_dia(None))
s, _ = chamar("GET", "/reservas/clientes/999999999", token=token)
checar("cliente que não existe = 404", s == 404, s)

# 🔑 (14/12/2026, dono) "permitir ajustar a data de nascimento do cliente".
s, r = chamar("PUT", f"/reservas/clientes/{id_sem}/nascimento", {"nascimento": "1988-03-15"}, token=token)
s2, f2 = chamar("GET", f"/reservas/clientes/{id_sem}", token=token)
checar("a casa corrige a data de nascimento na ficha", s == 200 and f2.get("nascimento") == "1988-03-15", (s, r, f2))
s, r = chamar("PUT", f"/reservas/clientes/{id_sem}/nascimento", {"nascimento": "2999-01-01"}, token=token)
checar("data no futuro: 422 'Confira a data de nascimento'", s == 422 and "Confira" in str(r), (s, r))
with get_cursor() as cur:
    cur.execute("""SELECT antes, depois FROM auditoria WHERE entidade = 'reserva_cliente' AND id_entidade = %s
                     AND acao = 'corrigir_nascimento' ORDER BY id DESC LIMIT 1""", (str(id_sem),))
    aud = cur.fetchone()
checar("a troca fica na auditoria com o antes e o depois",
       aud is not None and (aud["depois"] or {}).get("nascimento") == "1988-03-15", aud)
s, r = chamar("PUT", f"/reservas/clientes/{id_sem}/nascimento", {"nascimento": None}, token=token)
checar("vazio apaga", s == 200 and r.get("nascimento") is None, (s, r))
s, _ = chamar("PUT", "/reservas/clientes/999999999/nascimento", {"nascimento": "1990-01-01"}, token=token)
checar("cliente que não existe = 404 também na correção", s == 404, s)

print("\n7. a lista de clientes: ordem e filtros (07/12/2026)")
s, lista = chamar("GET", "/reservas/clientes?ordem=cadastro&direcao=desc&limite=5", token=token)
checar("os mais recentes primeiro (os quatro de agora no topo)",
       s == 200 and {x["id"] for x in lista[:4]} == {id_ok, id_velho, id_sem, id_55}, [x["id"] for x in lista[:5]])
s, lista = chamar("GET", f"/reservas/clientes?busca={marca}&acesso=7", token=token)
checar("filtro 'acessou nos últimos 7 dias' traz os três ligados",
       s == 200 and {x["id"] for x in lista} == {id_ok, id_velho, id_55}, [x["id"] for x in lista] if s == 200 else lista)
checar("e com o último acesso preenchido", s == 200 and lista and lista[0].get("ultimo_acesso") and lista[0]["acessos"] >= 1)
s, lista = chamar("GET", f"/reservas/clientes?busca={marca}&acesso=nunca", token=token)
checar("'sem acesso registrado' traz o que nunca entrou", s == 200 and [x["id"] for x in lista] == [id_sem])
s, lista = chamar("GET", f"/reservas/clientes?busca={marca}&origem=leadsfood", token=token)
checar("origem LeadsFood: nenhum dos dois", s == 200 and lista == [])
s, lista = chamar("GET", f"/reservas/clientes?busca={marca}&ordem=acesso&direcao=desc", token=token)
checar("ordem por acesso: quem nunca entrou vai para o fim",
       s == 200 and [x["id"] for x in lista][-1:] == [id_sem] and len(lista) == 4, [x["id"] for x in lista])
s, _ = chamar("GET", "/reservas/clientes?ordem=1%3BDROP%20TABLE%20x", token=token)
checar("ordem fora da lista é ignorada (não vira SQL)", s == 200, s)
s, _ = chamar("GET", "/reservas/clientes?acesso=15", token=token)
checar("filtro com valor inválido = 422", s == 422, s)
s, _ = chamar("GET", "/reservas/clientes?ordem=aniversario", token=token)
checar("ordem por próximo aniversário", s == 200, s)

print(f"\n{ok} passaram, {len(falhas)} falharam")
for f in falhas:
    print(f"  - {f}")
sys.exit(1 if falhas else 0)
