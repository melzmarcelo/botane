"""Vendas sem baixa: só conta a venda feita depois do primeiro movimento do produto na loja (16/12/2026).

Varredura: pão de queijo, croissant e outros passaram a controlar estoque em 15/12, e a prévia dava as vendas
desde agosto como "nunca baixadas" — o botão tiraria 526 pães de queijo de uma vez.

Tudo numa transação DESFEITA no fim (a rota usa o cursor do teste): nada fica na base.
    python tests/smoke_vendas_sem_baixa_inicio.py
"""
import contextlib
import os
import sys
import uuid
from datetime import date, datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient  # noqa: E402
from psycopg2.extras import RealDictCursor  # noqa: E402

from database import get_conn, init_pool  # noqa: E402
from main import app  # noqa: E402
from routers import vendas as rota  # noqa: E402
from seguranca import Contexto, contexto_atual  # noqa: E402
from services import estoque  # noqa: E402

falhas = 0


def checar(nome, condicao, detalhe=""):
    global falhas
    print(("ok   " if condicao else "FALHA ") + nome + (f" — {detalhe}" if detalhe and not condicao else ""))
    if not condicao:
        falhas += 1


init_pool()
with get_conn() as conn:
    cur = conn.cursor(cursor_factory=RealDictCursor)
    original = rota.get_cursor
    rota.get_cursor = contextlib.contextmanager(lambda: (yield cur))
    app.dependency_overrides[contexto_atual] = lambda: Contexto(
        id_usuario=1, email="t@t", nome="T", permissoes={"cmv.painel", "estoque.saidas", "estoque.retroativo"},
        unidades={1}, todas_unidades=True, unidade_pedida=1)
    try:
        cur.execute("SELECT id FROM locais_estoque WHERE id_unidade = 1 AND ativo ORDER BY id LIMIT 1")
        local = cur.fetchone()["id"]
        marca = uuid.uuid4().hex[:6]
        cur.execute("""INSERT INTO produtos (codigo, nome, tipo, controla_estoque, ativo, um_estoque, id_local_padrao)
                       VALUES (%s, %s, 'REVENDA', true, true, 'UN', %s) RETURNING id""",
                    (f"TSB-{marca}", f"SEM BAIXA {marca}", local))
        pid = cur.fetchone()["id"]

        def venda(dia: date, qtd: int) -> None:
            cur.execute("INSERT INTO vendas (id_unidade, data, documento) VALUES (1, %s, %s) RETURNING id",
                        (dia, f"TSB{marca}{dia:%m%d}{qtd}"))
            cur.execute("INSERT INTO venda_itens (id_venda, id_produto, quantidade) VALUES (%s, %s, %s)",
                        (cur.fetchone()["id"], pid, qtd))

        hoje = date.today()
        venda(hoje - timedelta(days=60), 50)  # antes de o produto ter estoque: não deve baixa
        venda(hoje - timedelta(days=40), 30)  # idem
        estoque.lancar(cur, id_unidade=1, id_produto=pid, tipo="ENTRADA_MANUAL", quantidade=20, id_local=local,
                       custo_unitario=1, data_movimento=datetime.now(timezone.utc) - timedelta(days=10),
                       id_usuario=1)
        venda(hoje - timedelta(days=5), 4)  # depois: deve
        venda(hoje - timedelta(days=2), 3)  # depois: deve

        cli = TestClient(app)
        r = cli.get("/vendas/sem-baixa/previa")
        linha = next((x for x in r.json()["itens"] if x["id_produto"] == pid), None) if r.status_code == 200 else None
        checar("a prévia responde", r.status_code == 200, r.text[:200])
        checar("só as vendas depois do primeiro movimento (4 + 3)", linha and float(linha["quantidade"]) == 7,
               str(linha))
        checar("…e o saldo depois = 20 − 7", linha and linha["saldo_depois"] == 13, str(linha))

        r = cli.post(f"/vendas/sem-baixa/baixar?id_produto={pid}")
        checar("o botão baixa", r.status_code in (200, 201), r.text[:300])
        cur.execute("""SELECT coalesce(sum(-quantidade), 0) AS saiu FROM estoque_movimentos
                        WHERE id_produto = %s AND tipo = 'SAIDA_VENDA'""", (pid,))
        checar("…só as 7 de depois, não as 80 de antes", float(cur.fetchone()["saiu"]) == 7)
        r = cli.get("/vendas/sem-baixa/previa")
        checar("depois do botão, nada pendente", all(x["id_produto"] != pid for x in r.json()["itens"]))

        # Produto sem movimento nenhum: nenhuma venda dele deve baixa.
        cur.execute("""INSERT INTO produtos (codigo, nome, tipo, controla_estoque, ativo, um_estoque)
                       VALUES (%s, %s, 'REVENDA', true, true, 'UN') RETURNING id""",
                    (f"TSB2-{marca}", f"SEM MOV {marca}"))
        pid = cur.fetchone()["id"]
        venda(hoje - timedelta(days=1), 9)
        r = cli.get("/vendas/sem-baixa/previa")
        checar("produto que nunca teve movimento fica fora", all(x["id_produto"] != pid for x in r.json()["itens"]))
    finally:
        rota.get_cursor = original
        app.dependency_overrides.clear()
        conn.rollback()

print(f"\n{'TUDO CERTO' if not falhas else f'{falhas} FALHA(S)'}")
sys.exit(1 if falhas else 0)
