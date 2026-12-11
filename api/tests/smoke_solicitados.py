"""Solicitação entre lojas por item e remessa programada (209, 11/12/2026, pedido do dono).

Roda DENTRO do processo, numa transação só que é desfeita no fim (nada fica na base): cria uma filial, pede itens à
matriz e passa pelos três destinos — remessa (em lote, a mais), ordem de compra e remessa a menos com o restante na
ordem de compra —, a volta do comprado, a remessa programada (data, tirar, enviar), o recebimento e o cancelamento.

    PYTHONUTF8=1 python tests/smoke_solicitados.py
"""

import sys
import uuid
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, "tests")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import comum  # noqa: E402,F401

from fastapi import HTTPException  # noqa: E402

from database import get_cursor  # noqa: E402
from services import estoque, ordens_compra, solicitacoes_loja as sl, transferencias  # noqa: E402

ok, falhas = 0, []


def checar(nome, condicao, extra=""):
    global ok
    if condicao:
        ok += 1
        print(f"  ok   {nome}")
    else:
        falhas.append(nome)
        print(f"  FALHA {nome} {extra}")


def recusa(fn, *a, **k):
    try:
        fn(*a, **k)
    except HTTPException as e:
        return e.status_code
    return None


class Desfazer(Exception):
    pass


try:
    with get_cursor() as cur:
        cur.execute("SELECT id FROM unidades WHERE ativo AND matriz ORDER BY id LIMIT 1")
        matriz = cur.fetchone()["id"]
        cur.execute("SELECT id FROM usuarios ORDER BY id LIMIT 1")
        eu = cur.fetchone()["id"]
        cur.execute("INSERT INTO unidades (nome, apelido, ativo) VALUES ('Filial teste 209', 'F209', true) RETURNING id")
        filial = cur.fetchone()["id"]
        cur.execute("""INSERT INTO locais_estoque (id_unidade, nome, tipo, principal, ativo)
                       VALUES (%s, 'Estoque', 'SECO', true, true) RETURNING id""", (filial,))
        local_filial = cur.fetchone()["id"]
        cur.execute("SELECT id FROM locais_estoque WHERE id_unidade = %s AND ativo ORDER BY principal DESC, id LIMIT 1",
                    (matriz,))
        local_matriz = cur.fetchone()["id"]
        cur.execute("""SELECT id, nome, um_estoque FROM produtos
                        WHERE ativo AND controla_estoque AND status <> 'ARQUIVADO' AND tipo NOT IN ('PRODUZIDO', 'KIT')
                        ORDER BY id LIMIT 3""")
        a, b, c = [dict(r) for r in cur.fetchall()]
        for p in (a, b, c):
            estoque.lancar(cur, id_unidade=matriz, id_produto=p["id"], tipo="ENTRADA_MANUAL", quantidade=50,
                           id_local=local_matriz, custo_unitario=Decimal("2"), id_usuario=eu)

        print("1. pedir")
        ch = uuid.uuid4()
        ia, novo = sl.pedir(cur, filial, eu, {"id_produto": a["id"], "quantidade": 5, "urgencia": "HOJE", "chave": ch})
        checar("a filial pede à matriz (padrão)", novo and ia["status"] == "SOLICITADO"
               and ia["id_unidade_fornecedora"] == matriz, ia)
        ia2, novo2 = sl.pedir(cur, filial, eu, {"id_produto": a["id"], "quantidade": 5, "chave": ch})
        checar("a mesma chave devolve o mesmo item", not novo2 and ia2["id"] == ia["id"])
        somado, _ = sl.pedir(cur, filial, eu, {"id_produto": a["id"], "quantidade": 1, "somar_em": ia["id"],
                                                "observacao": "mais um"})
        checar("somar no mesmo pedido", somado["id"] == ia["id"] and somado["quantidade"] == 6, somado)
        ib, _ = sl.pedir(cur, filial, eu, {"id_produto": b["id"], "quantidade": 4})
        ic, _ = sl.pedir(cur, filial, eu, {"id_produto": c["id"], "quantidade": 10})
        checar("pedir para ela mesma é recusado",
               recusa(sl.pedir, cur, filial, eu, {"id_produto": a["id"], "quantidade": 1,
                                                  "id_unidade_fornecedora": filial}) == 400)
        sql, par = sl.consulta_da_lista(id_unidade=matriz, status=["SOLICITADO"])
        cur.execute(sql, par)
        checar("a matriz vê os três na lista", {ia["id"], ib["id"], ic["id"]} <= {r["id"] for r in cur.fetchall()})
        checar("a filial não dá destino (quem atende é a matriz)",
               recusa(sl.gerar_ordem, cur, filial, eu, [ib["id"]], True) == 403)

        print("2. destino 2: ordem de compra")
        r = sl.gerar_ordem(cur, matriz, eu, [ib["id"]], True)
        it = sl.obter(cur, ib["id"])
        checar("vai para a ordem de compra da matriz e fica aguardando compra",
               it["status"] == "AGUARDANDO_COMPRA" and it["id_ordem_item"] == r["ordens"][0]
               and "Aguardando compra" in (it["anotacao"] or ""), it)
        cur.execute("SELECT * FROM ordem_compra_itens WHERE id = %s", (r["ordens"][0],))
        oc = cur.fetchone()
        checar("a linha da ordem diz para quem é", oc["id_unidade"] == matriz and oc["status"] == "A_COMPRAR"
               and "Filial teste 209" in oc["observacao"] and oc["quantidade"] == 4, dict(oc))
        ordens_compra.comprar(cur, matriz, eu, [{"id": oc["id"]}])
        it = sl.obter(cur, ib["id"])
        checar("comprado, volta para solicitado — pronto para enviar",
               it["status"] == "SOLICITADO" and (it["anotacao"] or "").startswith("Comprado"), it)
        ordens_compra.voltar(cur, matriz, [oc["id"]])
        checar("comprado por engano e voltado: aguardando compra de novo",
               sl.obter(cur, ib["id"])["status"] == "AGUARDANDO_COMPRA")
        ordens_compra.comprar(cur, matriz, eu, [{"id": oc["id"]}])
        checar("comprado de novo", sl.obter(cur, ib["id"])["status"] == "SOLICITADO")

        print("3. destinos 1 e 3: remessa programada, em lote")
        loc = sl.locais_de_saida(cur, matriz, [ia["id"], ib["id"], ic["id"]])
        checar("a janela traz o local com saldo já sugerido",
               all(i["id_local_sugerido"] == local_matriz for i in loc["itens"]), loc["itens"][0].get("locais"))
        amanha = date.today() + timedelta(days=1)
        r = sl.gerar_remessa(cur, matriz, eu, [
            {"id": ia["id"], "quantidade": 8, "id_local_origem": local_matriz},             # a mais
            {"id": ib["id"], "quantidade": 4, "id_local_origem": local_matriz},             # igual
            {"id": ic["id"], "quantidade": 6, "id_local_origem": local_matriz, "restante": "COMPRAR"},  # a menos
        ], amanha, "teste", None, True)
        checar("uma remessa só para a filial", len(r["remessas"]) == 1, r)
        rem = r["remessas"][0]
        t = transferencias.obter(cur, rem)
        checar("nasce PROGRAMADA com a data de envio", t["status"] == "PROGRAMADA" and t["data_envio"] == amanha, t["status"])
        checar("com as quantidades da remessa (a mais vai a mais)",
               {i["id_produto"]: float(i["qtd_enviada"]) for i in t["itens"]} == {a["id"]: 8, b["id"]: 4, c["id"]: 6},
               t["itens"])
        checar("e os itens solicitados que ela leva", len(t["solicitados"]) == 3)
        checar("os três ficam em remessa", all(sl.obter(cur, x["id"])["status"] == "EM_REMESSA" for x in (ia, ib, ic)))
        (rest,) = r["restantes"]
        nr = sl.obter(cur, rest["id"])
        checar("o restante (4) vira item NOVO aguardando compra, com a ordem aberta",
               nr["quantidade"] == 4 and nr["status"] == "AGUARDANDO_COMPRA" and nr["id_item_origem"] == ic["id"]
               and nr["id_ordem_item"], nr)
        checar("programada não conta como em trânsito",
               not any(v for (pr, _), v in transferencias.em_transito_por_local(cur, matriz).items() if pr == a["id"]))
        checar("e a filial ainda não recebe",
               recusa(transferencias.receber, cur, id_transferencia=rem, conferido={}, id_usuario=eu) == 409)

        print("4. mexer na programada")
        id_extra, _ = sl.pedir(cur, filial, eu, {"id_produto": a["id"], "quantidade": 2})
        r2 = sl.gerar_remessa(cur, matriz, eu, [{"id": id_extra["id"], "quantidade": 2, "id_local_origem": local_matriz}],
                              None, None, rem, True)
        t = transferencias.obter(cur, rem)
        checar("juntar numa programada soma na mesma linha",
               r2["remessas"] == [rem] and {i["id_produto"]: float(i["qtd_enviada"]) for i in t["itens"]}[a["id"]] == 10)
        sl.tirar_da_remessa(cur, rem, matriz, [id_extra["id"]])
        t = transferencias.obter(cur, rem)
        checar("tirar devolve o item para solicitado e diminui a linha",
               sl.obter(cur, id_extra["id"])["status"] == "SOLICITADO"
               and {i["id_produto"]: float(i["qtd_enviada"]) for i in t["itens"]}[a["id"]] == 8)
        depois = amanha + timedelta(days=2)
        sl.alterar_data(cur, rem, matriz, depois)
        checar("mudar a data", transferencias.obter(cur, rem)["data_envio"] == depois)
        checar("a filial não mexe na remessa da matriz", recusa(sl.alterar_data, cur, rem, filial, amanha) == 403)

        print("5. enviar e receber")
        sl.enviar_remessa(cur, rem, matriz, eu)
        checar("enviada fica em trânsito", transferencias.obter(cur, rem)["status"] == "EM_TRANSITO")
        checar("enviada não se mexe mais", recusa(sl.alterar_data, cur, rem, matriz, amanha) == 409)
        transferencias.receber(cur, id_transferencia=rem, conferido={}, id_usuario=eu)
        checar("recebida, os itens ficam RECEBIDO",
               all(sl.obter(cur, x["id"])["status"] == "RECEBIDO" for x in (ia, ib, ic)))
        cur.execute("SELECT sum(quantidade) AS q FROM estoque_saldos WHERE id_unidade = %s AND id_produto = %s",
                    (filial, a["id"]))
        checar("e o estoque entra na filial", float(cur.fetchone()["q"] or 0) == 8)

        print("6. cancelar")
        r3 = sl.gerar_remessa(cur, matriz, eu, [{"id": id_extra["id"], "quantidade": 2, "id_local_origem": local_matriz}],
                              None, None, None, True)
        transferencias.cancelar(cur, id_transferencia=r3["remessas"][0], id_usuario=eu)
        checar("remessa cancelada devolve o item para solicitado",
               sl.obter(cur, id_extra["id"])["status"] == "SOLICITADO")
        sl.cancelar(cur, filial, eu, [nr["id"]], "não precisa mais")
        cur.execute("SELECT status FROM ordem_compra_itens WHERE id = %s", (nr["id_ordem_item"],))
        st_ordem = cur.fetchone()["status"]
        checar("cancelar o aguardando compra cancela a linha da ordem junto",
               sl.obter(cur, nr["id"])["status"] == "CANCELADO" and st_ordem == "CANCELADO", st_ordem)
        checar("recebido não se cancela", recusa(sl.cancelar, cur, filial, eu, [ia["id"]], None) == 409)
        print("7. por lista (11/12/2026)")
        from services import ordens_compra_lista as lista
        # ⚠️ Pelo CÓDIGO: os produtos de teste da base têm número no nome, que a leitura toma por quantidade.
        cur.execute("""SELECT id, nome, codigo, um_estoque FROM produtos WHERE ativo AND controla_estoque
                        AND status <> 'ARQUIVADO' AND tipo = 'PRODUZIDO' AND codigo ~ '[A-Za-z]' AND length(codigo) >= 3
                        ORDER BY id LIMIT 1""")
        prod = cur.fetchone()
        cur.execute("SELECT codigo FROM produtos WHERE id = %s", (a["id"],))
        cod_a = cur.fetchone()["codigo"]
        texto = f"{cod_a} 3\n" + (f"{prod['codigo']} 2 urgente" if prod else "")
        lido = lista.interpretar(cur, filial, eu, texto, usar_ia=False, para="solicitacao")
        l1 = lido["linhas"][0]
        checar("a lista acha o produto, na unidade de estoque", l1["id_produto"] == a["id"]
               and l1["um"] == a["um_estoque"] and float(l1["quantidade"]) == 3, l1)
        if prod:
            l2 = lido["linhas"][1]
            checar("e o PRODUZIDO também entra (a matriz produz e manda)", l2["id_produto"] == prod["id"]
                   and l2["urgencia"] == "HOJE", l2)
        compra = lista.interpretar(cur, matriz, eu, texto, usar_ia=False)
        if prod:
            checar("na ordem de compra o produzido continua de fora",
                   all(x["id_produto"] != prod["id"] for x in compra["linhas"]), compra["linhas"])
        res = sl.resumo(cur, filial)
        checar("o resumo conta as abas", res["SOLICITADO"] >= 1 and "remessas" in res, res)
        raise Desfazer()
except Desfazer:
    pass

print(f"\n{ok} passaram, {len(falhas)} falharam")
for f in falhas:
    print("  -", f)
sys.exit(1 if falhas else 0)
