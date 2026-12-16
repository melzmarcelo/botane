"""230 (16/12/2026): loja sem número conectado manda os avisos pelos números de OUTRA loja (a Raiz pelos da Matriz).

Tudo numa transação desfeita no fim — nada fica na base. Não precisa da API de pé.

    python tests/smoke_whatsapp_emprestado.py
"""
import sys

sys.path.insert(0, ".")

from fastapi import HTTPException  # noqa: E402
from psycopg2.extras import RealDictCursor  # noqa: E402

from database import get_conn, init_pool  # noqa: E402
from models.whatsapp import ConfigWhatsapp  # noqa: E402
from services import whatsapp as wa  # noqa: E402

init_pool()
ok = 0
falhas: list[str] = []


def checar(nome, condicao, detalhe=""):
    global ok
    if condicao:
        ok += 1
        print(f"  ok   {nome}")
    else:
        falhas.append(nome)
        print(f"  FALHA {nome} {detalhe}")


def recusa(f) -> str:
    try:
        f()
    except HTTPException as e:
        return str(e.detail)
    return ""


with get_conn() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
    try:
        # O cenário: a loja A com um número conectado (simulado), a B sem nenhum, a C inativa.
        cur.execute("INSERT INTO unidades (nome, ativo) VALUES ('Smoke A', true), ('Smoke B', true), "
                    "('Smoke C', false) RETURNING id")
        a, b, c = [r["id"] for r in cur.fetchall()]
        cur.execute("""INSERT INTO unidade_whatsapps (id_unidade, rotulo, numero, principal, conectado, modo, ordem)
                       VALUES (%s, 'Avisos', '4725100000', true, true, 'simulado', 0) RETURNING id""", (a,))
        num_a = cur.fetchone()["id"]

        print("1. sem empréstimo, a B não tem por onde")
        checar("B sem número → nada", wa._por_onde(cur, b, "RESERVA_RECEBIDA") is None)

        print("2. a tela")
        cfg = wa.configuracao(cur, b, "http://x")
        checar("B vê a A entre as lojas com número (e não a C, nem ela mesma)",
               a in [x["id"] for x in cfg["lojas_com_numero"]]
               and not {b, c} & {x["id"] for x in cfg["lojas_com_numero"]} and cfg["avisos_de"] is None, cfg)
        checar("de si mesma: recusa", "si mesma" in recusa(lambda: wa.salvar(cur, b, ConfigWhatsapp(avisos_de=b))))
        checar("de loja sem número: recusa", "não tem número" in recusa(
            lambda: wa.salvar(cur, b, ConfigWhatsapp(avisos_de=c))))
        wa.salvar(cur, b, ConfigWhatsapp(avisos_de=a, avisos=[
            {"evento": "RESERVA_RECEBIDA", "ativo": True}, {"evento": "ANIVERSARIO", "ativo": True}]))
        checar("gravado", wa.avisos_de(cur, b) == a)
        wa.salvar(cur, b, ConfigWhatsapp(avisos=[{"evento": "RESERVA_RECEBIDA", "ativo": True},
                                                 {"evento": "ANIVERSARIO", "ativo": True}]))
        checar("salvar SEM o campo não mexe no empréstimo", wa.avisos_de(cur, b) == a)
        checar("a A, que empresta, não pode emprestar de outra (sem corrente)", "Outra loja já usa" in recusa(
            lambda: wa.salvar(cur, a, ConfigWhatsapp(avisos_de=b))))

        print("3. o envio")
        n = wa._por_onde(cur, b, "RESERVA_RECEBIDA")
        checar("o aviso da B sai pelo número da A", n is not None and n["id"] == num_a, n)
        checar("enfileira na B, pelo número da A",
               wa.enfileirar(cur, b, "RESERVA_RECEBIDA", "smoke-230", "(47) 99999-0000", ["Ana", "Casa", "1", "2", "3"]))
        cur.execute("SELECT id_unidade, id_whatsapp FROM whatsapp_mensagens WHERE chave = 'smoke-230'")
        m = cur.fetchone()
        checar("a mensagem é da B e grava o número da A", m and m["id_unidade"] == b and m["id_whatsapp"] == num_a, m)
        checar("aviso desligado na B continua não saindo",
               not wa.enfileirar(cur, b, "PEDIDO_CONFIRMADO", "smoke-230b", "(47) 99999-0000", ["x"]))
        cur.execute("""SELECT a.id_unidade FROM whatsapp_avisos a
                        WHERE a.ativo AND a.evento IN ('PREMIO_VENCENDO', 'ANIVERSARIO') AND a.id_unidade = %s
                          AND EXISTS (SELECT 1 FROM unidade_whatsapps w JOIN unidades u ON u.id = a.id_unidade
                                       WHERE w.conectado AND w.id_unidade IN (a.id_unidade, u.whatsapp_avisos_de))""",
                    (b,))
        checar("a varredura dos avisos de data enxerga a B", cur.fetchone() is not None)

        print("4. número próprio ganha do emprestado; desligar o empréstimo")
        cur.execute("""INSERT INTO unidade_whatsapps (id_unidade, rotulo, numero, principal, conectado, modo, ordem)
                       VALUES (%s, 'Próprio', '4725100001', true, true, 'simulado', 0) RETURNING id""", (b,))
        num_b = cur.fetchone()["id"]
        checar("com número próprio conectado, sai pelo dela", wa._por_onde(cur, b, "RESERVA_RECEBIDA")["id"] == num_b)
        cur.execute("UPDATE unidade_whatsapps SET conectado = false WHERE id = %s", (num_b,))
        checar("o próprio desligado: volta ao emprestado", wa._por_onde(cur, b, "RESERVA_RECEBIDA")["id"] == num_a)
        print("5. aniversário de cliente sem loja: um só, mesmo com as duas lojas avisando")
        from datetime import date
        hoje = date.today()
        for loja in (a, b):
            cur.execute("""INSERT INTO whatsapp_avisos (id_unidade, evento, ativo, hora_envio)
                           VALUES (%s, 'ANIVERSARIO', true, '00:00')
                           ON CONFLICT (id_unidade, evento) DO UPDATE SET ativo = true, hora_envio = '00:00'""",
                        (loja,))
        cur.execute("""INSERT INTO reserva_clientes (nome, telefone, nascimento, id_unidade)
                       VALUES ('Smoke Aniversario', '47999990230', %s, NULL) RETURNING id""",
                    (date(1990, hoje.month, hoje.day),))
        id_cli = cur.fetchone()["id"]
        wa.varrer(cur)
        cur.execute("SELECT id_unidade FROM whatsapp_mensagens WHERE evento = 'ANIVERSARIO' AND id_cliente = %s",
                    (id_cli,))
        lojas = [r["id_unidade"] for r in cur.fetchall()]
        checar("um parabéns só (antes: um por loja)", len(lojas) == 1, lojas)
        wa.varrer(cur)
        cur.execute("SELECT count(*) AS n FROM whatsapp_mensagens WHERE evento = 'ANIVERSARIO' AND id_cliente = %s",
                    (id_cli,))
        checar("varrer de novo não repete", cur.fetchone()["n"] == 1)

        wa.salvar(cur, b, ConfigWhatsapp(avisos_de=None, avisos=[]))
        checar("empréstimo desligado: nada", wa.avisos_de(cur, b) is None
               and wa._por_onde(cur, b, "RESERVA_RECEBIDA") is None)
    finally:
        conn.rollback()

print(f"\n{ok}/{ok + len(falhas)}")
sys.exit(1 if falhas else 0)
