"""Notificações para o WhatsApp da loja (184, 04/12/2026).

    python tests/smoke_notificacoes_loja.py      (API na 9200 de pé, para a parte das rotas)

🔑 A regra roda no SERVIÇO dentro de UMA transação desfeita no fim (nada fica na base, nem o número ligado). As rotas
(GET/PUT) passam pela API e a configuração da loja volta a ser a de antes no `finally`.
"""
import json
import os
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from database import get_cursor  # noqa: E402
from fastapi import HTTPException  # noqa: E402
from services import alertas, notificacoes_loja as nl, whatsapp  # noqa: E402

API = os.environ.get("BOTANE_API", "http://127.0.0.1:9200")
LOJA = 1
ok = 0
falhas: list[str] = []


def checar(nome, cond, detalhe=""):
    global ok
    if cond:
        ok += 1
        print(f"  ok   {nome}")
    else:
        falhas.append(nome)
        print(f"  FALHA {nome} {detalhe}")


def chamar(metodo, caminho, corpo=None, token=None):
    req = urllib.request.Request(API + caminho, method=metodo,
                                 data=json.dumps(corpo).encode() if corpo is not None else None,
                                 headers={"Content-Type": "application/json", "X-Unidade": str(LOJA),
                                          **({"Authorization": f"Bearer {token}"} if token else {})})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"null")


class Desfazer(Exception):
    pass


def mensagens(cur):
    cur.execute("""SELECT telefone, texto, chave, modelo FROM whatsapp_mensagens
                    WHERE id_unidade = %s AND evento = 'ALERTA_LOJA' ORDER BY id""", (LOJA,))
    return [dict(r) for r in cur.fetchall()]


print("0. os modelos (185): um por tipo, dentro das regras da Meta")
import re as _re  # noqa: E402
checar("todo tipo tem o seu modelo, e os nomes não se repetem",
       set(nl.MODELOS) == set(nl.TIPOS) and len({m["modelo"] for m in nl.MODELOS.values()}) == len(nl.MODELOS))
ruins = [k for k, m in nl.MODELOS.items()
         if _re.match(r"\s*\{\{", m["texto"]) or _re.search(r"\}\}\W*$", m["texto"])
         or _re.findall(r"\{\{(\d+)\}\}", m["texto"]) != [str(i) for i in range(1, len(m["variaveis"]) + 1)]
         or not _re.fullmatch(r"[a-z0-9_]{1,80}", m["modelo"])]
checar("nenhum começa ou termina em variável, e as variáveis vão 1, 2, 3… na ordem", not ruins, ruins)

print("\n1. a regra, numa transação desfeita no fim")
levantar_original = alertas.levantar
RES = ["Loja", "Ana", "12/12", "20:00", 2]
try:
    with get_cursor() as cur:
        cur.execute("DELETE FROM whatsapp_mensagens WHERE id_unidade = %s AND evento = 'ALERTA_LOJA'", (LOJA,))
        cur.execute("DELETE FROM loja_notificacoes_estado WHERE id_unidade = %s", (LOJA,))
        # Um número conectado (simulado) e o aviso ALERTA_LOJA ligado.
        cur.execute("UPDATE unidade_whatsapps SET principal = false WHERE id_unidade = %s", (LOJA,))
        cur.execute("""INSERT INTO unidade_whatsapps (id_unidade, rotulo, numero, principal, conectado, modo)
                       VALUES (%s, 'Teste', '(47) 90000-0001', true, true, 'simulado')""", (LOJA,))

        checar("sem configuração, nada entra", nl.avisar(cur, LOJA, "reserva_nova", RES, "1") == 0)
        try:
            nl.salvar(cur, LOJA, ["123"], [], 1)
            checar("telefone sem DDD é recusado", False)
        except HTTPException as e:
            checar("telefone sem DDD é recusado", e.status_code == 422)
        try:
            nl.salvar(cur, LOJA, ["(47) 99999-0001"], ["nao_existe"], 1)
            checar("aviso desconhecido é recusado", False)
        except HTTPException as e:
            checar("aviso desconhecido é recusado", e.status_code == 422)
        cfg = nl.salvar(cur, LOJA, ["(47) 99999-0001", "47 99999-0002", "(47) 99999-0001"],
                        ["reserva_nova", "gondolas.ruptura"], 1)
        checar("grava dois telefones (o repetido sai) e os dois avisos",
               cfg["telefones"] == ["47999990001", "47999990002"] and cfg["tipos"] == ["reserva_nova", "gondolas.ruptura"],
               cfg)

        checar("com o aviso ALERTA_LOJA desligado, nada entra", nl.avisar(cur, LOJA, "reserva_nova", RES, "1") == 0)
        cur.execute("""INSERT INTO whatsapp_avisos (id_unidade, evento, ativo) VALUES (%s, 'ALERTA_LOJA', true)
                       ON CONFLICT (id_unidade, evento) DO UPDATE SET ativo = true""", (LOJA,))

        checar("aviso não marcado (pedido novo) não entra", nl.avisar(cur, LOJA, "pedido_novo", ["1", "Loja", "Ana", "10,00"], "1") == 0)
        n = nl.avisar(cur, LOJA, "reserva_nova", ["Loja X", "Ana\n  Souza", "12/12", "20:00", 4], "77")
        checar("marcado: uma mensagem para cada telefone", n == 2, n)
        m = mensagens(cur)
        checar("o texto é o do modelo da reserva, numa linha só",
               bool(m) and m[0]["texto"] == "Nova reserva pelo site na loja Loja X: Ana Souza, dia 12/12 às 20:00, 4 pessoa(s). Veja os detalhes na agenda de reservas do sistema."
               and m[0]["modelo"] == "botane_loja_reserva_nova", m[:1])
        checar("a mesma reserva não avisa duas vezes", nl.avisar(cur, LOJA, "reserva_nova", RES, "77") == 0)
        # 🔑 (08/12/2026, pedido do dono) O vale pedido pelo site: só com o tipo marcado, no modelo dele.
        checar("vale pedido sem o tipo marcado: não entra",
               nl.avisar(cur, LOJA, "vale_pedido", ["Loja X", "Clara", "500,00"], "9001") == 0)
        nl.salvar(cur, LOJA, ["(47) 99999-0001"], ["reserva_nova", "gondolas.ruptura", "vale_pedido"], 1)
        n = nl.avisar(cur, LOJA, "vale_pedido", ["Loja X", "Clara Site", "500,00"], "9001")
        ultima = mensagens(cur)[-1:]
        checar("vale pedido marcado: entra no modelo do vale, com loja, cliente e valor",
               n == 1 and ultima and ultima[0]["modelo"] == "botane_loja_vale_pedido"
               and ultima[0]["texto"] == "Novo pedido de vale-presente pelo site na loja Loja X: cliente Clara Site, "
                                         "valor de R$ 500,00. Confira o pagamento na emissão de vales do sistema.",
               (n, ultima))
        nl.salvar(cur, LOJA, ["(47) 99999-0001", "47 99999-0002"], ["reserva_nova", "gondolas.ruptura"], 1)

        # Um erro lá dentro não pode deixar a transação abortada (é a da reserva).
        enfileirar_original = whatsapp.enfileirar
        whatsapp.enfileirar = lambda c, *a, **k: c.execute("SELECT * FROM tabela_que_nao_existe")
        try:
            r = nl.avisar(cur, LOJA, "reserva_nova", RES, "78")
        finally:
            whatsapp.enfileirar = enfileirar_original
        cur.execute("SELECT 1 AS um")
        checar("erro no aviso: devolve 0 e a transação segue viva", r == 0 and cur.fetchone()["um"] == 1)

        # A central de alertas: só avisa quando AUMENTA.
        quantidade = {"q": 2}
        alertas.levantar = lambda c, u: [{"chave": "gondolas.ruptura", "titulo": "Gôndola vazia ou no ponto de reposição",
                                           "quantidade": quantidade["q"], "detalhe": "Reponha.", "severidade": "ATENCAO"},
                                          {"chave": "estoque.negativo", "titulo": "Negativo", "quantidade": 9,
                                           "detalhe": "x", "severidade": "CRITICO"}]
        antes = len(mensagens(cur))
        nl.varrer(cur)
        depois = mensagens(cur)
        checar("primeira varredura: avisa a gôndola (marcada) e não o negativo (não marcado)",
               len(depois) - antes == 2 and all(x["modelo"] == "botane_loja_gondola" and ": 2 produto(s) estão com a gôndola" in x["texto"] for x in depois[antes:]), depois[antes:])
        antes = len(depois)
        nl.varrer(cur)
        checar("a mesma quantidade não avisa de novo", len(mensagens(cur)) == antes)
        quantidade["q"] = 1
        nl.varrer(cur)
        checar("quando diminui, não avisa", len(mensagens(cur)) == antes)
        quantidade["q"] = 3
        cur.execute("UPDATE whatsapp_mensagens SET chave = chave || ':velha' WHERE evento = 'ALERTA_LOJA' AND id_unidade = %s", (LOJA,))
        nl.varrer(cur)
        checar("quando aumenta, avisa outra vez", len(mensagens(cur)) - antes == 2)

        # 🔑 201 (09/12/2026, pedido do dono): as notificações também por E-MAIL, cada aviso com os seus e-mails.
        print("\n1b. por e-mail (201)")
        def emails_na_fila():
            cur.execute("SELECT tipo, para, assunto, texto, status FROM notificacao_emails WHERE id_unidade = %s ORDER BY id",
                        (LOJA,))
            return [dict(r) for r in cur.fetchall()]
        cur.execute("DELETE FROM notificacao_emails WHERE id_unidade = %s", (LOJA,))
        try:
            nl.salvar(cur, LOJA, [], ["reserva_nova"], 1, emails=["nao-e-email"])
            checar("e-mail inválido é recusado", False)
        except HTTPException as e:
            checar("e-mail inválido é recusado", e.status_code == 422)
        try:
            nl.salvar(cur, LOJA, [], ["reserva_nova"], 1, emails=[f"x{i}@exemplo.com" for i in range(6)])
            checar("mais de 5 e-mails é recusado", False)
        except HTTPException as e:
            checar("mais de 5 e-mails é recusado", e.status_code == 422)
        cfg = nl.salvar(cur, LOJA, ["(47) 99999-0001"], ["reserva_nova", "pedido_novo"], 1,
                        destinos={"pedido_novo": []},
                        emails=["Gerente@Exemplo.com", "cozinha@exemplo.com", "gerente@exemplo.com"],
                        destinos_email={"reserva_nova": ["gerente@exemplo.com"]})
        checar("grava os e-mails em minúscula, sem repetir, e o destino de cada aviso",
               cfg["emails"] == ["gerente@exemplo.com", "cozinha@exemplo.com"]
               and cfg["destinos_email"] == {"reserva_nova": ["gerente@exemplo.com"]}
               and cfg["destinos"] == {"pedido_novo": []}, cfg)
        try:
            nl.salvar(cur, LOJA, ["(47) 99999-0001"], ["reserva_nova"], 1, destinos={"reserva_nova": []},
                      emails=["gerente@exemplo.com"], destinos_email={"reserva_nova": []})
            checar("aviso sem nenhum destino (nem telefone, nem e-mail) é recusado", False)
        except HTTPException as e:
            checar("aviso sem nenhum destino (nem telefone, nem e-mail) é recusado", e.status_code == 422)
        antes = len(mensagens(cur))
        n = nl.avisar(cur, LOJA, "reserva_nova", ["Loja X", "Bia", "13/12", "19:00", 2], "501")
        fila = emails_na_fila()
        checar("reserva: um WhatsApp e um e-mail (só o do gerente), com o mesmo texto do modelo",
               n == 2 and len(mensagens(cur)) - antes == 1 and [f["para"] for f in fila] == ["gerente@exemplo.com"]
               and fila[0]["texto"].startswith("Nova reserva pelo site na loja Loja X: Bia")
               and fila[0]["assunto"].startswith("Reserva nova pelo site — ") and fila[0]["status"] == "FILA", (n, fila))
        antes = len(mensagens(cur))
        n = nl.avisar(cur, LOJA, "pedido_novo", ["12", "Loja X", "Bia", "45,00"], "502")
        fila = emails_na_fila()
        checar("pedido só por e-mail: nenhum WhatsApp, e os dois e-mails",
               n == 2 and len(mensagens(cur)) == antes
               and sorted(f["para"] for f in fila if f["tipo"] == "pedido_novo") == ["cozinha@exemplo.com", "gerente@exemplo.com"],
               (n, fila))
        checar("o mesmo pedido não manda o e-mail de novo", nl.avisar(cur, LOJA, "pedido_novo", ["12", "Loja X", "Bia", "45,00"], "502") == 0)
        # Sem o aviso de WhatsApp ligado, o e-mail sai do mesmo jeito.
        cur.execute("UPDATE whatsapp_avisos SET ativo = false WHERE id_unidade = %s AND evento = 'ALERTA_LOJA'", (LOJA,))
        n = nl.avisar(cur, LOJA, "pedido_novo", ["13", "Loja X", "Caio", "10,00"], "503")
        checar("com o WhatsApp desligado, o e-mail sai do mesmo jeito", n == 2, n)
        # A central de alertas também chega a quem só tem e-mail.
        nl.salvar(cur, LOJA, [], ["gondolas.ruptura"], 1, emails=["gerente@exemplo.com"])
        cur.execute("DELETE FROM loja_notificacoes_estado WHERE id_unidade = %s", (LOJA,))
        quantidade["q"] = 4
        nl.varrer(cur)
        checar("a central de alertas manda o e-mail mesmo sem telefone",
               any(f["tipo"] == "gondolas.ruptura" and ": 4 produto(s)" in f["texto"] for f in emails_na_fila()))

        # 🔑 206 (11/12/2026, pedido do dono): resumos do dia na hora marcada — reservas e entregas.
        print("  1c. resumos do dia (206)")
        cur.execute("UPDATE whatsapp_avisos SET ativo = true WHERE id_unidade = %s AND evento = 'ALERTA_LOJA'", (LOJA,))
        from datetime import datetime, timedelta
        agora = whatsapp.agora_da_casa().replace(hour=9, minute=30, second=0, microsecond=0)
        dia = agora.date()
        try:
            nl.salvar(cur, LOJA, [], ["resumo_reservas"], 1, emails=["gerente@exemplo.com"],
                      horarios={"resumo_reservas": "25:00"})
            checar("horário inválido é recusado", False)
        except HTTPException as e:
            checar("horário inválido é recusado", e.status_code == 422)
        cfg = nl.salvar(cur, LOJA, ["(47) 99999-0001"], ["resumo_reservas", "resumo_entregas"], 1,
                        emails=["gerente@exemplo.com"], horarios={"resumo_reservas": "09:00", "resumo_entregas": "11:00"})
        # 219: o resumo "a receber hoje" entrou no grupo, com a hora padrão.
        checar("grava os horários", cfg["horarios"] == {"resumo_reservas": "09:00", "resumo_entregas": "11:00",
                                                        "resumo_receber": nl.HORA_PADRAO}, cfg["horarios"])
        checar("as opções trazem o grupo 'no horário'",
               {o["tipo"] for o in cfg["opcoes"] if o["quando"] == "no horário"}
               == {"resumo_reservas", "resumo_entregas", "resumo_receber"})
        cur.execute("DELETE FROM reservas WHERE id_unidade = %s AND data = %s", (LOJA, dia))
        cur.execute("""UPDATE pedidos SET situacao = 'CANCELADO' WHERE id_unidade = %s AND modo = 'ENTREGA'
                         AND (para_quando AT TIME ZONE 'America/Sao_Paulo')::date = %s""", (LOJA, dia))
        antes = len(mensagens(cur))
        checar("dia sem reserva: nada sai", nl.varrer_agendados(cur, agora) == 0)
        for hora, pessoas, nome, status in (("12:30", 4, "Ana Resumo", "CONFIRMADA"), ("19:00", 2, "Bia Resumo", "PENDENTE"),
                                            ("20:00", 6, "Cancelada", "CANCELADA")):
            cur.execute("""INSERT INTO reservas (id_unidade, data, hora, pessoas, status, origem, nome)
                           VALUES (%s, %s, %s, %s, %s, 'BALCAO', %s)""", (LOJA, dia, hora, pessoas, status, nome))
        checar("antes da hora: nada", nl.varrer_agendados(cur, agora.replace(hour=8, minute=59)) == 0)
        checar("passada a janela de 2 h: nada", nl.varrer_agendados(cur, agora.replace(hour=11, minute=1)) == 0)
        n = nl.varrer_agendados(cur, agora)
        checar("na janela: um WhatsApp e um e-mail", n == 2, n)
        m = mensagens(cur)[antes:]
        checar("o WhatsApp leva o modelo das reservas, só com as contagens (cancelada fora)",
               len(m) == 1 and m[0]["modelo"] == "botane_loja_reservas_do_dia"
               and "2 reserva(s) para 6 pessoa(s), a primeira às 12:30" in m[0]["texto"], m)
        em = [f for f in emails_na_fila() if f["tipo"] == "resumo_reservas"]
        checar("o e-mail leva a lista, com cada reserva", len(em) == 1 and "12:30 · Ana Resumo · 4 pessoa(s)" in em[0]["texto"]
               and "Bia Resumo" in em[0]["texto"] and "Cancelada" not in em[0]["texto"], em)
        checar("uma vez por dia: a volta seguinte não repete", nl.varrer_agendados(cur, agora + timedelta(minutes=10)) == 0)
        checar("as entregas (11:00) ainda não", not [f for f in emails_na_fila() if f["tipo"] == "resumo_entregas"])

        # 🔑 207 (11/12/2026, pedido do dono): o nome de cada contato.
        cfg = nl.salvar(cur, LOJA, ["(47) 99999-0001", "(47) 99999-0002"], ["reserva_nova"], 1,
                        emails=["Gerente@Exemplo.com"],
                        nomes={"(47) 99999-0001": "  Ana   Souza ", "Gerente@Exemplo.com": "Gerência",
                               "(47) 99999-0009": "Fora da lista", "(47) 99999-0002": ""})
        checar("207: grava o nome pela chave limpa; quem saiu da lista e nome vazio não ficam",
               cfg["nomes"] == {"47999990001": "Ana Souza", "gerente@exemplo.com": "Gerência"}, cfg["nomes"])

        # 🔑 (11/12/2026, pedido do dono) "Cliente escreveu no número de avisos": o e-mail leva o que o cliente escreveu.
        print("  1d. a mensagem do cliente no e-mail")
        nl.salvar(cur, LOJA, [], ["mensagem_recebida"], 1, emails=["gerente@exemplo.com"])
        cur.execute("SELECT id FROM unidade_whatsapps WHERE id_unidade = %s AND numero = '(47) 90000-0001'", (LOJA,))
        id_wa = cur.fetchone()["id"]
        whatsapp._guardar_recebida(cur, LOJA, {"from": "5547988870001", "id": "wamid.smoke.notif.1", "type": "text",
                                               "text": {"body": "Vocês abrem no feriado?"}}, id_wa)
        em = [f for f in emails_na_fila() if f["tipo"] == "mensagem_recebida"]
        checar("o e-mail traz o texto do cliente e o telefone",
               len(em) == 1 and "Vocês abrem no feriado?" in em[0]["texto"] and "5547988870001" in em[0]["texto"], em)
        whatsapp._guardar_recebida(cur, LOJA, {"from": "5547988870002", "id": "wamid.smoke.notif.2", "type": "audio",
                                               "audio": {"id": "x"}}, id_wa)
        em = [f for f in emails_na_fila() if f["tipo"] == "mensagem_recebida"]
        checar("áudio: o e-mail diz o que veio", len(em) == 2 and "enviou um áudio" in em[1]["texto"], em)
        raise Desfazer
except Desfazer:
    pass
finally:
    alertas.levantar = levantar_original

with get_cursor() as cur:
    cur.execute("SELECT count(*) AS n FROM unidade_whatsapps WHERE id_unidade = %s AND numero = '(47) 90000-0001'", (LOJA,))
    checar("nada da parte 1 ficou na base", cur.fetchone()["n"] == 0)

print("\n2. as rotas")
st, login = chamar("POST", "/auth/login", {"email": "admin@botane.com.br", "senha": "botane123"})
token = login["access_token"]
with get_cursor() as cur:
    cur.execute("SELECT telefones, tipos, destinos, emails, destinos_email FROM loja_notificacoes WHERE id_unidade = %s",
                (LOJA,))
    antes_cfg = cur.fetchone()
try:
    st, _ = chamar("GET", f"/unidades/{LOJA}/whatsapp/notificacoes")
    checar("sem login: 401", st == 401, st)
    st, c = chamar("PUT", f"/unidades/{LOJA}/whatsapp/notificacoes",
                   {"telefones": ["(47) 99999-0003"], "tipos": ["remessa_a_caminho", "compras.ordem_aguardando"]}, token)
    checar("grava pela rota", st == 200 and c["tipos"] == ["remessa_a_caminho", "compras.ordem_aguardando"], (st, c))
    st, c = chamar("GET", f"/unidades/{LOJA}/whatsapp/notificacoes", token=token)
    checar("lê pela rota, com as opções e o texto do modelo",
           st == 200 and c["telefones"] == ["47999990003"] and len(c["opcoes"]) == len(nl.TIPOS)
           and all(o["modelo"].startswith("botane_loja_") and "{{2}}" in o["texto_do_modelo"] for o in c["opcoes"]), (st, c))
    st, c = chamar("GET", f"/unidades/{LOJA}/whatsapp", token=token)
    checar("o aviso aparece na aba WhatsApp", st == 200 and any(a["evento"] == "ALERTA_LOJA" for a in c["avisos"]))
    # 201: os e-mails pela rota.
    st, c = chamar("PUT", f"/unidades/{LOJA}/whatsapp/notificacoes",
                   {"telefones": [], "tipos": ["remessa_a_caminho"], "emails": ["estoque@exemplo.com"]}, token)
    checar("grava os e-mails pela rota, e diz se o SMTP está em modo real",
           st == 200 and c["emails"] == ["estoque@exemplo.com"] and isinstance(c.get("email_real"), bool), (st, c))
    st, c = chamar("PUT", f"/unidades/{LOJA}/whatsapp/notificacoes",
                   {"telefones": [], "tipos": [], "emails": ["errado"]}, token)
    checar("e-mail inválido pela rota: 422", st == 422, (st, c))
finally:
    with get_cursor() as cur:
        if antes_cfg:
            cur.execute("""UPDATE loja_notificacoes SET telefones = %s, tipos = %s, destinos = %s, emails = %s,
                                  destinos_email = %s WHERE id_unidade = %s""",
                        (antes_cfg["telefones"], antes_cfg["tipos"], json.dumps(antes_cfg["destinos"] or {}),
                         antes_cfg["emails"], json.dumps(antes_cfg["destinos_email"] or {}), LOJA))
        else:
            cur.execute("DELETE FROM loja_notificacoes WHERE id_unidade = %s", (LOJA,))

# 🔑 201: o envio da fila, fora de transação. Só com o SMTP em modo SIMULADO (grava o .eml): com SMTP real, mandaria
# e-mail de verdade para um endereço inventado.
print("\n3. o envio dos e-mails (201)")
from services import email as _email  # noqa: E402
with get_cursor() as cur:
    modo_email = _email.configuracao(cur)["modo"]
if modo_email != "simulado":
    print("  (pulado: o SMTP desta base está em modo real)")
else:
    MARCA = f"smoke-notif-{os.getpid()}"
    with get_cursor() as cur:
        cur.execute("""INSERT INTO notificacao_emails (id_unidade, tipo, chave, para, assunto, texto)
                       VALUES (%s, 'reserva_nova', %s, 'teste@exemplo.invalid', 'Assunto de teste', 'Texto de teste')
                       RETURNING id""", (LOJA, MARCA))
        id_email = cur.fetchone()["id"]
    try:
        nl.processar_emails()
        with get_cursor() as cur:
            cur.execute("SELECT status, tentativas, enviada_em FROM notificacao_emails WHERE id = %s", (id_email,))
            e = dict(cur.fetchone())
        checar("a fila sai SIMULADA (o .eml gravado), com a tentativa e a hora", e["status"] == "SIMULADO"
               and e["tentativas"] == 1 and e["enviada_em"] is not None, e)
        st, lista = chamar("GET", f"/unidades/{LOJA}/whatsapp/emails?limite=100", token=token)
        achado = next((x for x in (lista or []) if x["id"] == id_email), None)
        checar("a rota de envios por e-mail lista, com o nome do aviso",
               st == 200 and achado and achado["aviso"] == "Reserva nova pelo site" and achado["status"] == "SIMULADO",
               (st, achado))
        checar("sem login: 401", chamar("GET", f"/unidades/{LOJA}/whatsapp/emails")[0] == 401)
    finally:
        with get_cursor() as cur:
            cur.execute("DELETE FROM notificacao_emails WHERE chave = %s", (MARCA,))

print(f"\n{ok} passaram, {len(falhas)} falharam")
for f in falhas:
    print(f"  - {f}")
sys.exit(1 if falhas else 0)
