"""O "a cada hora" com janela de dias e horário (migração 181, 03/12/2026).

🔑 Pedido do dono: "na integração com o PDV, uma opção Hora em Hora em dias e horários
configurados. Exemplo: Ter - Sáb, das 9 às 18."

O que este arquivo cobra:

1. a REGRA (`agenda_integracao.deve_rodar`, sem API): fora do dia não roda; antes das 9 e depois
   das 18 não roda; às 18h roda (o "até" é inclusive); uma vez por hora DO RELÓGIO (rodou 9h50,
   roda de novo às 10h00, não às 10h50); sem janela, continua "uma hora depois da última"
2. a ROTA (`PUT/GET /pdv/config`): grava e devolve a janela; sem o campo, MANTÉM; lista vazia
   tira; recusa dia 8, janela sem horário e "de" depois do "até"; a configuração anterior volta no fim

    python tests/smoke_agenda_janela.py      (API de pé na 9200)
"""

import atexit
import json
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

sys.path.insert(0, ".")

from services.agenda_integracao import deve_rodar  # noqa: E402

BASE = "http://127.0.0.1:9200"
ADMIN = ("admin@botane.com.br", "botane123")
FUSO = ZoneInfo("America/Sao_Paulo")
ok = 0
falhas: list[str] = []


def checar(nome, condicao, extra=""):
    global ok
    if condicao:
        ok += 1
        print(f"  ok   {nome}")
    else:
        falhas.append(nome)
        print(f"  FALHA {nome} {extra}")


def em(dia_semana: int, hora: int, minuto: int = 0) -> datetime:
    """Um instante na semana de 07/12/2026 (segunda = 1) no fuso da casa."""
    return datetime(2026, 12, 6 + dia_semana, hora, minuto, tzinfo=FUSO)


janela = {"agenda_frequencia": "HORARIA", "ativa": True, "agenda_rodou_em": None,
          "agenda_dias": [2, 3, 4, 5, 6], "agenda_hora_de": 9, "agenda_hora_ate": 18}

print("1. a regra")
checar("segunda (fora dos dias) não roda", not deve_rodar(janela, em(1, 10)))
checar("domingo não roda", not deve_rodar(janela, em(7, 12)))
checar("terça às 8h59 não roda", not deve_rodar(janela, em(2, 8, 59)))
checar("terça às 9h roda", deve_rodar(janela, em(2, 9)))
checar("sábado às 18h roda (o 'até' é inclusive)", deve_rodar(janela, em(6, 18, 30)))
checar("sábado às 19h não roda", not deve_rodar(janela, em(6, 19)))
r = {**janela, "agenda_rodou_em": em(3, 9, 50)}
checar("rodou 9h50: às 9h59 não roda de novo", not deve_rodar(r, em(3, 9, 59)))
checar("rodou 9h50: às 10h00 já roda (hora do relógio, não 'uma hora depois')",
       deve_rodar(r, em(3, 10, 0)))
utc = {**janela, "agenda_rodou_em": em(3, 9, 50).astimezone(ZoneInfo("UTC"))}
checar("a última rodada vinda do banco em UTC é comparada no fuso da casa",
       not deve_rodar(utc, em(3, 9, 55)) and deve_rodar(utc, em(3, 10, 1)))
desligada = {**janela, "ativa": False}
checar("integração desligada não roda", not deve_rodar(desligada, em(2, 10)))
sem = {"agenda_frequencia": "HORARIA", "ativa": True, "agenda_rodou_em": em(1, 3, 10),
       "agenda_dias": None, "agenda_hora_de": None, "agenda_hora_ate": None}
checar("sem janela, segunda de madrugada roda (como sempre)", deve_rodar(sem, em(1, 4, 10)))
checar("sem janela, continua 'uma hora depois da última'", not deve_rodar(sem, em(1, 4, 5)))


def chamar(metodo, caminho, corpo=None, token=None):
    req = urllib.request.Request(BASE + caminho, method=metodo)
    req.add_header("X-Unidade", "1")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    dados = None
    if corpo is not None:
        req.add_header("Content-Type", "application/json")
        dados = json.dumps(corpo).encode()
    try:
        with urllib.request.urlopen(req, dados, timeout=60) as resp:
            return resp.status, json.loads(resp.read() or b"null")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"null")


print("\n2. a rota")
st, r = chamar("POST", "/auth/login", {"email": ADMIN[0], "senha": ADMIN[1]})
if st != 200:
    print("API não respondeu ao login:", st, r)
    sys.exit(1)
token = r["access_token"]
st, antes = chamar("GET", "/pdv/config", token=token)
checar("a configuração lê", st == 200, (st, antes))

# O PUT substitui a linha: o corpo de base repete o que está guardado (credencial em branco = mantém).
base = {"modo": antes["modo"], "ativa": antes["ativa"], "filiais": antes.get("filiais"),
        "agenda_frequencia": antes["agenda_frequencia"], "agenda_hora": antes["agenda_hora"],
        "agenda_janela_dias": antes["agenda_janela_dias"]}


def _devolver():
    chamar("PUT", "/pdv/config", {**base, "agenda_dias": antes.get("agenda_dias") or [],
                                  "agenda_hora_de": antes.get("agenda_hora_de"),
                                  "agenda_hora_ate": antes.get("agenda_hora_ate")}, token)


atexit.register(_devolver)

st, r = chamar("PUT", "/pdv/config", {**base, "agenda_frequencia": "HORARIA",
                                      "agenda_dias": [6, 2, 3, 4, 5, 3], "agenda_hora_de": 9,
                                      "agenda_hora_ate": 18}, token)
checar("grava a janela", st == 200, (st, r))
st, c = chamar("GET", "/pdv/config", token=token)
checar("e devolve ter–sáb (sem repetir, em ordem), das 9 às 18",
       c.get("agenda_dias") == [2, 3, 4, 5, 6] and c.get("agenda_hora_de") == 9
       and c.get("agenda_hora_ate") == 18, c)
st, r = chamar("PUT", "/pdv/config", {**base, "agenda_frequencia": "HORARIA"}, token)
st, c = chamar("GET", "/pdv/config", token=token)
checar("salvar SEM o campo mantém a janela (cliente antigo não apaga)",
       c.get("agenda_dias") == [2, 3, 4, 5, 6] and c.get("agenda_hora_ate") == 18, c)
for nome, corpo in (("dia 8", {"agenda_dias": [8], "agenda_hora_de": 9, "agenda_hora_ate": 18}),
                    ("janela sem horário", {"agenda_dias": [2]}),
                    ("'de' depois do 'até'", {"agenda_dias": [2], "agenda_hora_de": 19,
                                              "agenda_hora_ate": 9})):
    st, r = chamar("PUT", "/pdv/config", {**base, **corpo}, token)
    checar(f"recusa {nome} (422)", st == 422, (st, r))
st, r = chamar("PUT", "/pdv/config", {**base, "agenda_dias": []}, token)
st, c = chamar("GET", "/pdv/config", token=token)
checar("lista vazia tira a janela", st == 200 and c.get("agenda_dias") is None
       and c.get("agenda_hora_de") is None, c)

print(f"\n{ok} passaram, {len(falhas)} falharam")
for f in falhas:
    print(f"  - {f}")
sys.exit(1 if falhas else 0)
