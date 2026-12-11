"""Quanto tempo o cliente pretende ficar (210, 11/12/2026, pedido do dono).

Roda DENTRO do processo, numa transação só que é desfeita no fim (nada fica na base): uma loja com UMA mesa, a faixa
de 2h e duas opções — "Visita" (pelo horário, padrão) e "Evento especial" (4h) —, e confere que o tempo escolhido
decide até quando a mesa fica presa, que fica gravado na reserva, que remarcar troca o tempo e que a configuração
mantém os ids.

    PYTHONUTF8=1 python tests/smoke_reserva_duracoes.py
"""

import sys
from datetime import date, time, timedelta
from pathlib import Path

sys.path.insert(0, "tests")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import comum  # noqa: E402,F401

from fastapi import HTTPException  # noqa: E402

from database import get_cursor  # noqa: E402
from models.reservas import ConfiguracaoReservas as _Cfg  # noqa: E402
from models.reservas import ReservaCreate, ReservaRemarcar  # noqa: E402
from services import reservas, reservas_agenda as agenda  # noqa: E402

ok, falhas = 0, []


def checar(nome, condicao, extra=""):
    global ok
    if condicao:
        ok += 1
        print(f"  ok   {nome}")
    else:
        falhas.append(nome)
        print(f"  FALHA {nome} {extra}")


class Desfazer(Exception):
    pass


U = 1
DIA = date.today() + timedelta(days=20)


def livres(cur, id_duracao=None, ignorar=None):
    r = agenda.disponibilidade(cur, U, DIA, 2, ignorar=ignorar, id_duracao=id_duracao)
    return {h["hora"]: h for h in r["horarios"]}, r


try:
    with get_cursor() as cur:
        print("1. o cenário: uma mesa, faixa de 2h, passo de 30 min")
        reservas._garantir(cur, U)
        cur.execute("UPDATE reserva_config SET folga_min = 0, passo_min = 30 WHERE id_unidade = %s", (U,))
        cur.execute("""UPDATE reserva_horarios SET aberto = true, abre = '09:00', fecha = '22:00',
                              ultima_reserva = '20:00' WHERE id_unidade = %s""", (U,))
        cur.execute("DELETE FROM reserva_bloqueios WHERE id_unidade = %s", (U,))
        cur.execute("DELETE FROM reserva_dias_especiais WHERE id_unidade = %s", (U,))
        cur.execute("DELETE FROM reserva_permanencias WHERE id_unidade = %s", (U,))
        cur.execute("""INSERT INTO reserva_permanencias (id_unidade, nome, de, ate, minutos)
                       VALUES (%s, 'Dia', '08:00', '23:00', 120)""", (U,))
        cur.execute("UPDATE saloes SET ativo = false WHERE id_unidade = %s", (U,))
        cur.execute("""INSERT INTO saloes (id_unidade, nome, ativo, ordem, dias_semana, aceita_site)
                       VALUES (%s, 'Teste duração', true, 0, '{1,2,3,4,5,6,7}', true) RETURNING id""", (U,))
        salao = cur.fetchone()["id"]
        cur.execute("""INSERT INTO mesas (id_unidade, id_salao, nome, lugares, capacidade_max, ativo)
                       VALUES (%s, %s, 'D1', 4, 4, true)""", (U, salao))

        print("2. sem opções, nada muda")
        cur.execute("DELETE FROM reserva_duracoes WHERE id_unidade = %s", (U,))
        h, r = livres(cur)
        checar("sem opção, a saída é pela faixa (12:00 → 14:00)", h["12:00"]["sai_por_volta"] == "14:00", h.get("12:00"))
        checar("e a resposta não traz duração", r.get("duracao") is None, r.get("duracao"))

        print("3. a configuração com duas opções")
        cfg = reservas.obter(cur, U)
        corpo = {k: cfg[k] for k in _Cfg.model_fields if k in cfg}
        corpo["duracoes"] = [
            {"nome": "Visita", "descricao": "Duração padrão da mesa", "minutos": None, "padrao": True},
            {"nome": "Evento especial", "descricao": "Aniversário, reunião, chá...", "minutos": 240},
        ]
        salvo = reservas.salvar(cur, U, _Cfg(**corpo))
        ops = salvo["duracoes"]
        visita, evento = ops[0], ops[1]
        checar("as duas opções, a Visita como padrão", [o["nome"] for o in ops] == ["Visita", "Evento especial"]
               and visita["padrao"] and not evento["padrao"], ops)
        corpo["duracoes"] = [dict(o) for o in ops]
        corpo["duracoes"][1]["descricao"] = "Aniversário, reunião"
        de_novo = reservas.salvar(cur, U, _Cfg(**corpo))["duracoes"]
        checar("salvar de novo mantém os ids (o site aberto não perde a escolha)",
               [o["id"] for o in de_novo] == [visita["id"], evento["id"]], de_novo)
        try:
            corpo2 = dict(corpo, duracoes=[dict(o, padrao=True) for o in ops])
            _Cfg(**corpo2)
            checar("duas padrão são recusadas", False)
        except Exception:
            checar("duas padrão são recusadas", True)

        print("4. o tempo escolhido decide a mesa")
        h, r = livres(cur, evento["id"])
        checar("Evento: 12:00 sai às 16:00", h["12:00"]["sai_por_volta"] == "16:00", h.get("12:00"))
        checar("e a resposta diz a opção usada", (r.get("duracao") or {}).get("id") == evento["id"], r.get("duracao"))
        feita = agenda.criar(cur, U, ReservaCreate(data=DIA, hora=time(12, 0), pessoas=2, nome="Teste Evento",
                                                   id_duracao=evento["id"]), None)
        cur.execute("SELECT permanencia_min, duracao FROM reservas WHERE id = %s", (feita["id"],))
        g = cur.fetchone()
        checar("a reserva grava 240 min e o nome da opção", g["permanencia_min"] == 240 and g["duracao"] == "Evento especial", g)
        h, _ = livres(cur)
        checar("com a mesa até as 16:00, 14:00 e 15:30 ficam presas; 16:00 livre",
               not h["14:00"]["livre"] and not h["15:30"]["livre"] and h["16:00"]["livre"],
               {k: h[k]["livre"] for k in ("14:00", "15:30", "16:00")})
        checar("e quem chega às 10:30 (sai 12:30, pela faixa) também não cabe", not h["10:30"]["livre"])
        checar("às 10:00 (sai 12:00) cabe", h["10:00"]["livre"])

        print("5. sem escolher, vale a padrão")
        feita2 = agenda.criar(cur, U, ReservaCreate(data=DIA, hora=time(17, 0), pessoas=2, nome="Teste Padrão"), None)
        cur.execute("SELECT permanencia_min, duracao FROM reservas WHERE id = %s", (feita2["id"],))
        g = cur.fetchone()
        checar("a padrão (pelo horário) grava minutos nulos e o nome", g["permanencia_min"] is None and g["duracao"] == "Visita", g)
        try:
            agenda.criar(cur, U, ReservaCreate(data=DIA, hora=time(19, 0), pessoas=2, nome="Xis", id_duracao=999999), None)
            checar("opção que não existe é recusada", False)
        except HTTPException as e:
            checar("opção que não existe é recusada", e.status_code == 409, e.detail)

        print("6. remarcar troca o tempo")
        r = agenda.remarcar(cur, U, feita["id"], ReservaRemarcar(id_duracao=visita["id"]))
        cur.execute("SELECT permanencia_min, duracao FROM reservas WHERE id = %s", (feita["id"],))
        g = cur.fetchone()
        checar("de Evento para Visita: volta para a faixa", g["permanencia_min"] is None and g["duracao"] == "Visita", g)
        h, _ = livres(cur)
        checar("e as 14:00 voltam a ficar livres", h["14:00"]["livre"], h["14:00"])
        r = agenda.remarcar(cur, U, feita["id"], ReservaRemarcar(hora=time(12, 30)))
        cur.execute("SELECT duracao FROM reservas WHERE id = %s", (feita["id"],))
        checar("mudar só a hora mantém o tempo escolhido", cur.fetchone()["duracao"] == "Visita")
        try:
            agenda.remarcar(cur, U, feita["id"], ReservaRemarcar(id_duracao=evento["id"]))
            checar("Evento das 12:30 esbarra na reserva das 17:00? (12:30+4h = 16:30, cabe)", True)
        except HTTPException as e:
            checar("Evento das 12:30 cabe antes das 17:00", False, e.detail)

        print("7. a agenda mostra o tempo de cada uma")
        ag = agenda.agenda(cur, U, DIA)
        linha = next(x for x in ag["reservas"] if x["id"] == feita["id"])
        checar("sai_por_volta 16:30 e o nome Evento especial", linha["sai_por_volta"] == "16:30"
               and linha["duracao"] == "Evento especial", {k: linha.get(k) for k in ("hora", "sai_por_volta", "duracao")})

        print("8. alterar o tempo de reserva já feita, inclusive de quem já sentou (11/12/2026)")
        cur.execute("UPDATE reservas SET status = 'CHEGOU' WHERE id = %s", (feita["id"],))
        try:
            agenda.remarcar(cur, U, feita["id"], ReservaRemarcar(permanencia_min=300))
            checar("sentado: 12:30 + 5h esbarra na reserva das 17:00 e é recusado", False)
        except HTTPException as e:
            checar("sentado: 12:30 + 5h esbarra na reserva das 17:00 e é recusado, dizendo qual",
                   e.status_code == 409 and "17:00" in e.detail and "Teste Padrão" in e.detail, e.detail)
        r = agenda.remarcar(cur, U, feita["id"], ReservaRemarcar(permanencia_min=270))
        cur.execute("SELECT permanencia_min, duracao, status FROM reservas WHERE id = %s", (feita["id"],))
        g = cur.fetchone()
        checar("sentado: 4h30 cabe (sai 17:00), fica 'Tempo ajustado' e continua CHEGOU",
               g["permanencia_min"] == 270 and g["duracao"] == "Tempo ajustado" and g["status"] == "CHEGOU"
               and r.get("sai_por_volta") == "17:00" and not r["mudou_mesa"], (dict(g), r.get("sai_por_volta")))
        try:
            ReservaRemarcar(permanencia_min=60, id_duracao=evento["id"])
            checar("opção e minutos juntos são recusados", False)
        except Exception:
            checar("opção e minutos juntos são recusados", True)
        # Quem ainda não sentou e não cabe na mesma mesa troca de mesa.
        cur.execute("""INSERT INTO mesas (id_unidade, id_salao, nome, lugares, capacidade_max, ativo)
                       VALUES (%s, %s, 'D2', 6, 6, true) RETURNING id""", (U, salao))
        d2 = cur.fetchone()["id"]
        feita3 = agenda.criar(cur, U, ReservaCreate(data=DIA, hora=time(19, 30), pessoas=2, nome="Teste Depois"), None)
        checar("a das 19:30 fica na D1 (a menor que serve)", feita3["mesas"] == ["D1"], feita3)
        r = agenda.remarcar(cur, U, feita2["id"], ReservaRemarcar(permanencia_min=180))
        cur.execute("SELECT array_agg(id_mesa) AS m FROM reserva_mesas WHERE id_reserva = %s", (feita2["id"],))
        checar("a das 17:00 com 3h esbarra na D1 e, sem ter sentado, passa para a D2",
               r["mudou_mesa"] and cur.fetchone()["m"] == [d2], r.get("mesas"))

        print("9. preferência de salão (211)")
        cur.execute("""INSERT INTO saloes (id_unidade, nome, ativo, ordem, dias_semana, aceita_site, observacao)
                       VALUES (%s, 'Varanda teste', true, 1, '{1,2,3,4,5,6,7}', true, 'Ao ar livre, aceita pet')
                       RETURNING id""", (U,))
        varanda = cur.fetchone()["id"]
        cur.execute("""INSERT INTO mesas (id_unidade, id_salao, nome, lugares, capacidade_max, ativo)
                       VALUES (%s, %s, 'V1', 4, 4, true) RETURNING id""", (U, varanda))
        v1 = cur.fetchone()["id"]
        _, r = livres(cur)
        sal = {s["id"]: s for s in r["saloes"]}
        checar("os dois salões aparecem, com a observação e os horários de cada um",
               varanda in sal and salao in sal and sal[varanda]["observacao"] == "Ao ar livre, aceita pet"
               and "09:00" in sal[varanda]["horarios_livres"], r["saloes"])
        _, so_v = livres(cur) if False else (None, agenda.disponibilidade(cur, U, DIA, 2, id_salao=varanda))
        checar("filtrando a Varanda, os horários são só os dela", [h["hora"] for h in so_v["horarios"] if h["livre"]]
               == sal[varanda]["horarios_livres"])
        pref = agenda.criar(cur, U, ReservaCreate(data=DIA, hora=time(9, 0), pessoas=2, nome="Teste Varanda",
                                                  id_salao=varanda, id_duracao=None), None)
        cur.execute("SELECT id_salao_preferido FROM reservas WHERE id = %s", (pref["id"],))
        checar("com preferência, a mesa sai da Varanda e a reserva guarda o salão",
               pref["mesas"] == ["V1"] and cur.fetchone()["id_salao_preferido"] == varanda, pref)
        # Lotar a Varanda o dia inteiro: a reserva das 09:00 segura a V1 por 12h.
        cur.execute("UPDATE reservas SET permanencia_min = 720 WHERE id = %s", (pref["id"],))
        _, r = livres(cur)
        # ⚠️ O cálculo devolve o salão com a lista vazia; quem o tira da lista do site é `/publico/.../horarios`.
        checar("lotada, a Varanda fica sem horário nenhum (o site não a lista)",
               next(s["horarios_livres"] for s in r["saloes"] if s["id"] == varanda) == [], r["saloes"])
        try:
            agenda.criar(cur, U, ReservaCreate(data=DIA, hora=time(15, 0), pessoas=2, nome="Teste Lotado",
                                               id_salao=varanda), None)
            checar("e marcar nela é recusado", False)
        except HTTPException as e:
            checar("e marcar nela é recusado, dizendo 'neste salão'", e.status_code == 409 and "neste salão" in e.detail,
                   e.detail)
        ag = agenda.agenda(cur, U, DIA)
        linha = next(x for x in ag["reservas"] if x["id"] == pref["id"])
        checar("a agenda mostra o salão preferido", linha.get("salao_preferido") == "Varanda teste", linha.get("salao_preferido"))
        raise Desfazer
except Desfazer:
    pass

print(f"\n{ok} passaram, {len(falhas)} falharam")
sys.exit(1 if falhas else 0)
