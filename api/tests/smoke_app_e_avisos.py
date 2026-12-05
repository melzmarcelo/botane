"""Pedidos do dono de 05/12/2026 (187): o app de reservas configurável, o horário de cada dia no site, a hora do
aniversário e o destino de cada notificação da loja.

    python tests/smoke_app_e_avisos.py      (API na 9200 de pé)

🔑 A parte de regra roda numa transação DESFEITA no fim; a das rotas devolve a configuração de antes no `finally`.
"""
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from database import get_cursor  # noqa: E402
from services import notificacoes_loja as nl, whatsapp  # noqa: E402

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


st, login = chamar("POST", "/auth/login", {"email": "admin@botane.com.br", "senha": "botane123"})
token = login["access_token"]

print("1. o app de reservas configurável")
st, antes = chamar("GET", "/reservas/app", token=token)
checar("sem login: 401", chamar("GET", "/reservas/app")[0] == 401)
checar("lê com os padrões de antes", st == 200 and antes["titulo_reserva"] and antes["padrao"]["titulo_reserva"] == "Reserve sua Mesa",
       antes)
try:
    st, c = chamar("PUT", "/reservas/app", {"titulo_reserva": "Garanta sua mesa", "aviso_inicio": "Fechado no dia 25/12.",
                                            "mostrar_vales": False, "subtitulo_reserva": ""}, token)
    checar("grava textos e chaves", st == 200 and c["titulo_reserva"] == "Garanta sua mesa" and c["mostrar_vales"] is False
           and c["subtitulo_reserva"] == c["padrao"]["subtitulo_reserva"], c)
    st, _ = chamar("PUT", "/reservas/app", {"aviso_inicio": "x" * 300}, token)
    checar("texto longo demais: 422", st == 422, st)
    st, casa = chamar("GET", f"/publico/{LOJA}/casa")
    checar("o site recebe a configuração, e sabe quais textos são padrão (para traduzir)",
           st == 200 and casa["app"]["titulo_reserva"] == "Garanta sua mesa" and casa["app"]["aviso_inicio"] == "Fechado no dia 25/12."
           and "titulo_reserva" not in casa["app"]["padroes"] and "subtitulo_reserva" in casa["app"]["padroes"], casa.get("app"))
    checar("o site recebe o horário de CADA dia aberto",
           isinstance(casa.get("semana"), list) and all({"dia", "abre", "fecha"} <= set(d) for d in casa["semana"])
           and len(casa["semana"]) == len(casa.get("dias") or []), casa.get("semana"))

    # 190 (05/12/2026, pedido do dono): as cores e a imagem do topo do app.
    checar("as cores nascem vazias (= as de antes) e a leitura traz as da Aparência",
           antes.get("cor_topo") is not None and "cores_da_casa" in antes and "imagem_topo" in antes, antes)
    st, c = chamar("PUT", "/reservas/app", {"cor_topo": "#112233", "cor_principal": "#AA3300", "cor_fundo": ""}, token)
    checar("grava as cores (#RRGGBB) e o vazio fica vazio",
           st == 200 and c["cor_topo"] == "#112233" and c["cor_principal"] == "#AA3300" and c["cor_fundo"] == "", c)
    st, r = chamar("PUT", "/reservas/app", {"cor_topo": "verde"}, token)
    checar("cor fora do formato: 422", st == 422, (st, r))
    st, r = chamar("PUT", "/reservas/app", {"cor_topo": "red;x"}, token)
    checar("nada além de #RRGGBB vai para o CSS do site", st == 422, (st, r))
    import uuid  # noqa: E402
    import io  # noqa: E402

    from PIL import Image  # noqa: E402
    buf = io.BytesIO()
    Image.new("RGB", (120, 40), (40, 80, 60)).save(buf, "PNG")
    png = buf.getvalue()
    lim = uuid.uuid4().hex
    corpo = (f'--{lim}\r\nContent-Disposition: form-data; name="arquivo"; filename="topo.png"\r\n'
             "Content-Type: image/png\r\n\r\n").encode() + png + f"\r\n--{lim}--\r\n".encode()
    req = urllib.request.Request(API + "/reservas/app/imagem-topo", method="POST", data=corpo,
                                 headers={"Content-Type": f"multipart/form-data; boundary={lim}", "X-Unidade": str(LOJA),
                                          "Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            st, img = resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as e:
        st, img = e.code, json.loads(e.read() or b"null")
    checar("envia a imagem do topo", st == 200 and str(img.get("imagem_topo", "")).startswith("/arquivos/"), (st, img))
    st, casa = chamar("GET", f"/publico/{LOJA}/casa")
    checar("o site recebe as cores e a imagem do topo, e as cores não entram nos 'padrões' a traduzir",
           casa["app"]["cor_topo"] == "#112233" and casa["app"]["imagem_topo"] == img.get("imagem_topo")
           and not {"cor_topo", "cor_principal", "cor_fundo"} & set(casa["app"]["padroes"]), casa.get("app"))
    st, c = chamar("PUT", "/reservas/app", {"titulo_reserva": "Outra"}, token)
    checar("salvar os textos não apaga a imagem", st == 200 and c["imagem_topo"] == img.get("imagem_topo"), c)
    with get_cursor() as cur:
        from services import arquivos_orfaos  # noqa: E402
        cur.execute(arquivos_orfaos._referencias(cur))
        refs = {x["nome"] for x in cur.fetchall()}
    checar("a varredura de órfãos enxerga a imagem do topo (não a apagaria)",
           str(img.get("imagem_topo", "")).rsplit("/", 1)[-1] in refs)
    st, r = chamar("DELETE", "/reservas/app/imagem-topo", token=token)
    checar("tira a imagem: volta a cor do topo", st == 200 and r["imagem_topo"] is None
           and chamar("GET", "/reservas/app", token=token)[1]["imagem_topo"] is None, (st, r))
finally:
    with get_cursor() as cur:
        cur.execute("DELETE FROM site_config WHERE id_unidade = %s", (LOJA,))
        # A imagem de antes (se havia) volta a ser a do topo.
        if antes and antes.get("imagem_topo"):
            cur.execute("INSERT INTO site_config (id_unidade, imagem_topo_url) VALUES (%s, %s)",
                        (LOJA, antes["imagem_topo"]))
    if antes and antes.get("padrao"):
        chamar("PUT", "/reservas/app", {k: v for k, v in antes.items()
                                        if k not in ("padrao", "imagem_topo", "cores_da_casa")}, token)

print("\n2. a hora do aniversário e o destino de cada aviso (numa transação desfeita)")
agora_original = whatsapp.agora_da_casa
try:
    with get_cursor() as cur:
        cur.execute("UPDATE unidade_whatsapps SET principal = false WHERE id_unidade = %s", (LOJA,))
        cur.execute("""INSERT INTO unidade_whatsapps (id_unidade, rotulo, numero, principal, conectado, modo)
                       VALUES (%s, 'Teste', '(47) 90000-0002', true, true, 'simulado')""", (LOJA,))
        hoje = datetime(2026, 12, 5)
        cur.execute("""INSERT INTO reserva_clientes (nome, telefone, nascimento, id_unidade)
                       VALUES ('Aniversariante Teste', '(47) 98888-1205', '1990-12-05', %s) RETURNING id""", (LOJA,))
        id_cli = cur.fetchone()["id"]
        cur.execute("""INSERT INTO whatsapp_avisos (id_unidade, evento, ativo, hora_envio)
                       VALUES (%s, 'ANIVERSARIO', true, '10:30')
                       ON CONFLICT (id_unidade, evento) DO UPDATE SET ativo = true, hora_envio = '10:30'""", (LOJA,))
        cur.execute("DELETE FROM whatsapp_mensagens WHERE evento = 'ANIVERSARIO' AND id_cliente = %s", (id_cli,))

        def msgs():
            cur.execute("SELECT count(*) AS n FROM whatsapp_mensagens WHERE evento = 'ANIVERSARIO' AND id_cliente = %s",
                        (id_cli,))
            return cur.fetchone()["n"]

        whatsapp.agora_da_casa = lambda: datetime.combine(hoje.date(), time(3, 0))
        whatsapp.varrer(cur)
        checar("às 03:00 (antes das 10:30 configuradas) o parabéns NÃO sai", msgs() == 0)
        whatsapp.agora_da_casa = lambda: datetime.combine(hoje.date(), time(10, 45))
        whatsapp.varrer(cur)
        checar("às 10:45 sai, uma vez", msgs() == 1)
        whatsapp.varrer(cur)
        checar("e não repete na varredura seguinte", msgs() == 1)
        checar("a configuração devolve a hora gravada", whatsapp._avisos(cur, LOJA)["ANIVERSARIO"]["hora_envio"] == "10:30")
        checar("e o padrão 09:00 nos avisos de data sem hora; nulo nos outros",
               whatsapp._avisos(cur, LOJA)["PREMIO_VENCENDO"]["hora_envio"] in ("09:00",) and
               whatsapp._avisos(cur, LOJA)["RESERVA_CONFIRMADA"]["hora_envio"] is None)

        # Destino por aviso.
        cur.execute("""INSERT INTO whatsapp_avisos (id_unidade, evento, ativo) VALUES (%s, 'ALERTA_LOJA', true)
                       ON CONFLICT (id_unidade, evento) DO UPDATE SET ativo = true""", (LOJA,))
        cfg = nl.salvar(cur, LOJA, ["(47) 99999-1001", "(47) 99999-1002"], ["reserva_nova", "pedido_novo"], 1,
                        {"reserva_nova": ["47999991001"], "pedido_novo": ["47999991001", "47999991002"]})
        checar("grava o destino só do tipo que não vai para todos",
               cfg["destinos"] == {"reserva_nova": ["47999991001"]}, cfg["destinos"])
        cur.execute("DELETE FROM whatsapp_mensagens WHERE evento = 'ALERTA_LOJA' AND id_unidade = %s", (LOJA,))
        n1 = nl.avisar(cur, LOJA, "reserva_nova", ["Loja", "Ana", "12/12", "20:00", 2], "d1")
        n2 = nl.avisar(cur, LOJA, "pedido_novo", ["9", "Loja", "Ana", "10,00"], "d2")
        cur.execute("SELECT chave, telefone FROM whatsapp_mensagens WHERE evento = 'ALERTA_LOJA' AND id_unidade = %s", (LOJA,))
        enviados = [dict(r) for r in cur.fetchall()]
        checar("a reserva nova vai só para o telefone escolhido; o pedido, para os dois",
               n1 == 1 and n2 == 2 and all(e["telefone"].endswith("999991001") for e in enviados if e["chave"].startswith("reserva_nova")),
               enviados)
        try:
            nl.salvar(cur, LOJA, ["(47) 99999-1001"], ["reserva_nova"], 1, {"reserva_nova": ["47000000000"]})
            checar("destino fora da lista de telefones é recusado", False)
        except Exception as e:  # noqa: BLE001
            checar("destino fora da lista de telefones é recusado", getattr(e, "status_code", 0) == 422, e)
        raise Desfazer
except Desfazer:
    pass
finally:
    whatsapp.agora_da_casa = agora_original

print(f"\n{ok} passaram, {len(falhas)} falharam")
for f in falhas:
    print(f"  - {f}")
sys.exit(1 if falhas else 0)
