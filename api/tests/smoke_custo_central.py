"""Custo centralizado numa loja (migração 208, 11/12/2026, pedido do dono).

    python tests/smoke_custo_central.py

🔑 Tudo no SERVIÇO, dentro de UMA transação desfeita no fim: uma filial e um produto de teste, a chave ligada e
desligada — nada fica na base. Afirma a regra que importa para o CMV: em cada loja, a soma do que o razão diz que
entrou e saiu (com as reavaliações) é o que o estoque vale no fim.
"""
import os
import sys
import uuid
from decimal import Decimal

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from database import get_cursor  # noqa: E402
from fastapi import HTTPException  # noqa: E402
from services import ajustes, custo_central, custos, estoque  # noqa: E402

ok = 0
falhas: list[str] = []
MATRIZ = 1


def checar(nome, cond, detalhe=""):
    global ok
    if cond:
        ok += 1
        print(f"  ok   {nome}")
    else:
        falhas.append(nome)
        print(f"  FALHA {nome} {detalhe}")


class Desfazer(Exception):
    pass


def razao_fecha(cur, id_unidade, id_produto):
    """Σ do valor dos movimentos (entradas +, saídas −, reavaliações com o sinal delas) = saldo × médio de hoje."""
    cur.execute("""SELECT coalesce(sum(CASE WHEN quantidade > 0 THEN custo_total
                                           WHEN quantidade < 0 THEN -custo_total
                                           ELSE custo_total END), 0) AS v
                     FROM estoque_movimentos WHERE id_unidade = %s AND id_produto = %s""", (id_unidade, id_produto))
    v = Decimal(cur.fetchone()["v"])
    cur.execute("""SELECT coalesce(sum(quantidade * custo_medio), 0) AS f FROM estoque_saldos
                    WHERE id_unidade = %s AND id_produto = %s""", (id_unidade, id_produto))
    f = Decimal(cur.fetchone()["f"]).quantize(Decimal("0.01"))
    return abs(v - f) <= Decimal("0.02"), (v, f)


def medio_da(cur, id_unidade, id_produto):
    cur.execute("SELECT custo_medio FROM estoque_saldos WHERE id_unidade = %s AND id_produto = %s ORDER BY id_local LIMIT 1",
                (id_unidade, id_produto))
    r = cur.fetchone()
    return Decimal(r["custo_medio"]) if r else None


marca = uuid.uuid4().hex[:6]
try:
    with get_cursor() as cur:
        cur.execute("UPDATE empresa SET custo_central_unidade = NULL WHERE id = 1")
        cur.execute("INSERT INTO unidades (nome, ativo) VALUES (%s, true) RETURNING id", (f"Filial custo {marca}",))
        FILIAL = cur.fetchone()["id"]
        cur.execute("INSERT INTO locais_estoque (id_unidade, nome, ativo) VALUES (%s, 'SECO', true) RETURNING id",
                    (FILIAL,))
        LOCAL_F = cur.fetchone()["id"]
        LOCAL_M = estoque.local_padrao(cur, MATRIZ)
        cur.execute("""INSERT INTO produtos (codigo, nome, tipo, um_estoque, controla_estoque, ativo)
                       VALUES (%s, %s, 'INSUMO', 'KG', true, true) RETURNING id""",
                    (f"CC{marca}", f"INSUMO CUSTO CENTRAL {marca}"))
        P = cur.fetchone()["id"]

        print("1. desligado: cada loja com o seu custo")
        estoque.lancar(cur, id_unidade=FILIAL, id_produto=P, tipo="ENTRADA_MANUAL", quantidade=10, id_local=LOCAL_F,
                       custo_unitario=10)
        estoque.lancar(cur, id_unidade=MATRIZ, id_produto=P, tipo="ENTRADA_MANUAL", quantidade=10, id_local=LOCAL_M,
                       custo_unitario=20)
        checar("filial a 10, matriz a 20", medio_da(cur, FILIAL, P) == 10 and medio_da(cur, MATRIZ, P) == 20)
        checar("o custo do insumo na filial é o dela", custos.custo_do_insumo(cur, P, FILIAL)[0] == 10)

        print("2. a prévia e o ligar")
        pv = custo_central.previa(cur, MATRIZ)
        g = next((l for l in pv["lojas"] if l["id_unidade"] == FILIAL), None)
        checar("a prévia mostra a filial: 1 prateleira, +R$ 100,00 (10 × (20 − 10))",
               g and g["reavaliadas"] == 1 and g["diferenca"] == 100.0, g)
        checar("a prévia não grava", medio_da(cur, FILIAL, P) == 10 and custo_central.unidade_central(cur) is None)
        try:
            cur.execute("UPDATE unidades SET ativo = false WHERE id = %s", (FILIAL,))
            custo_central.aplicar(cur, FILIAL, 1)
            checar("loja inativa não centraliza", False)
        except HTTPException as e:
            checar("loja inativa não centraliza", e.status_code == 400)
        finally:
            cur.execute("UPDATE unidades SET ativo = true WHERE id = %s", (FILIAL,))
        r = custo_central.aplicar(cur, MATRIZ, 1)
        checar("ligar grava a loja e alinha a filial ao médio da matriz",
               custo_central.unidade_central(cur) == MATRIZ and medio_da(cur, FILIAL, P) == 20, r)
        cur.execute("""SELECT custo_total FROM estoque_movimentos WHERE id_unidade = %s AND id_produto = %s
                         AND tipo = 'AJUSTE_CUSTO' AND origem_tipo = 'CUSTO_CENTRAL'""", (FILIAL, P))
        aj = [Decimal(x["custo_total"]) for x in cur.fetchall()]
        checar("o alinhamento é um AJUSTE_CUSTO de +100,00 no razão da filial", aj == [Decimal("100.00")], aj)
        checar("o razão da filial fecha", razao_fecha(cur, FILIAL, P)[0], razao_fecha(cur, FILIAL, P)[1])
        checar("o custo do insumo na filial passa a ser o da matriz", custos.custo_do_insumo(cur, P, FILIAL)[0] == 20)

        print("3. a filial anda pelo médio da matriz")
        s = estoque.lancar(cur, id_unidade=FILIAL, id_produto=P, tipo="SAIDA_CONSUMO_INTERNO", quantidade=2, id_local=LOCAL_F)
        checar("saída na filial sai a 20", Decimal(s["custo_unitario"]) == 20, s["custo_unitario"])
        e = estoque.lancar(cur, id_unidade=FILIAL, id_produto=P, tipo="ENTRADA_MANUAL", quantidade=1, id_local=LOCAL_F,
                           custo_unitario=99)
        checar("entrada na filial (nota direto nela) entra pelo médio da matriz, não pelo valor dela",
               Decimal(e["custo_unitario"]) == 20 and medio_da(cur, FILIAL, P) == 20, e["custo_unitario"])
        checar("e a matriz não se mexe", medio_da(cur, MATRIZ, P) == 20)

        print("4. a matriz muda o médio: a filial acompanha")
        estoque.lancar(cur, id_unidade=MATRIZ, id_produto=P, tipo="ENTRADA_MANUAL", quantidade=10, id_local=LOCAL_M,
                       custo_unitario=30)
        checar("matriz a 25 (10 × 20 + 10 × 30) / 20", medio_da(cur, MATRIZ, P) == 25)
        checar("a filial foi reavaliada para 25", medio_da(cur, FILIAL, P) == 25, medio_da(cur, FILIAL, P))
        checar("e o razão da filial continua fechando", razao_fecha(cur, FILIAL, P)[0], razao_fecha(cur, FILIAL, P)[1])
        checar("o da matriz também", razao_fecha(cur, MATRIZ, P)[0], razao_fecha(cur, MATRIZ, P)[1])
        ajustes.lancar_custo(cur, id_unidade=MATRIZ, linhas=[{"id_produto": P, "id_local": LOCAL_M, "custo_novo": 27}],
                             observacao="teste", id_usuario=1)
        checar("ajuste de custo na matriz leva a filial junto", medio_da(cur, FILIAL, P) == 27, medio_da(cur, FILIAL, P))
        checar("e o razão da filial fecha", razao_fecha(cur, FILIAL, P)[0], razao_fecha(cur, FILIAL, P)[1])

        print("5. o que não se faz na filial")
        try:
            ajustes.lancar_custo(cur, id_unidade=FILIAL, linhas=[{"id_produto": P, "id_local": LOCAL_F, "custo_novo": 5}],
                                 id_usuario=1)
            checar("ajuste de custo na filial é recusado", False)
        except HTTPException as ex:
            checar("ajuste de custo na filial é recusado", ex.status_code == 400 and "centralizado" in ex.detail, ex.detail)
        try:
            estoque.reprocessar(cur, id_unidade=FILIAL, id_produto=P)
            checar("reprocessar na filial é recusado", False)
        except HTTPException as ex:
            checar("reprocessar na filial é recusado", ex.status_code == 400)
        checar("a prévia, ligado e alinhado, não acha nada na filial",
               not [l for l in custo_central.previa(cur, MATRIZ)["lojas"] if l["id_unidade"] == FILIAL])

        print("6. desligar")
        custo_central.aplicar(cur, None, 1)
        checar("desligado: a filial volta ao custo dela (que ficou 27)",
               custo_central.unidade_central(cur) is None and custos.custo_do_insumo(cur, P, FILIAL)[0] == 27)
        estoque.lancar(cur, id_unidade=MATRIZ, id_produto=P, tipo="ENTRADA_MANUAL", quantidade=10, id_local=LOCAL_M,
                       custo_unitario=50)
        checar("e não acompanha mais a matriz", medio_da(cur, FILIAL, P) == 27)
        raise Desfazer
except Desfazer:
    pass

with get_cursor() as cur:
    cur.execute("SELECT count(*) AS n FROM unidades WHERE nome = %s", (f"Filial custo {marca}",))
    checar("nada ficou na base", cur.fetchone()["n"] == 0)

print(f"\n{ok} passaram, {len(falhas)} falharam")
for f in falhas:
    print(f"  - {f}")
sys.exit(1 if falhas else 0)
