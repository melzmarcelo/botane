"""Modificadores do PDV ↔ adicionais e NCM/CEST com descrição (migração 229, 15/12/2026).

    python tests/smoke_pdv_modificadores.py

Sem a 9200 e sem o PDV; a parte de banco roda numa transação DESFEITA no fim.
"""
import sys

sys.path.insert(0, ".")

from fastapi.testclient import TestClient  # noqa: E402
from psycopg2.extras import Json, RealDictCursor  # noqa: E402

from database import get_conn, init_pool  # noqa: E402
from main import app  # noqa: E402
from seguranca import Contexto, contexto_atual  # noqa: E402
from services import cardapio_vivo, tabelas_fiscais  # noqa: E402
from services.pdv import modificadores  # noqa: E402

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


def mod(prod, grp, nome_g, cls, mn, mx, cod_m, nome_m, preco=0, ativo=True):
    return Json({"codproduto": prod, "codGrupo": grp, "descricaoGrupo": nome_g, "classificacaoGrupo": cls,
                 "qtdMinima": mn, "qtdMaxima": mx, "codmodificador": cod_m, "descricaoModificador": nome_m,
                 "preco": preco, "ativo": ativo, "ordemGrupo": 0, "ordemModificador": 0})


print("1. modificadores")
with get_conn() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
    try:
        cur.execute("SELECT id FROM produtos WHERE ativo ORDER BY id LIMIT 2")
        a, b = [r["id"] for r in cur.fetchall()]
        cur.execute("UPDATE produtos SET codigo_pdv = NULL WHERE codigo_pdv IN ('9990001', '9990002')")
        cur.execute("UPDATE produtos SET codigo_pdv = '9990001' WHERE id = %s", (a,))
        cur.execute("UPDATE produtos SET codigo_pdv = '9990002' WHERE id = %s", (b,))
        cur.execute("DELETE FROM produto_adicionais_grupos WHERE id_produto IN (%s, %s)", (a, b))
        # b já tem um grupo "ADICIONAL CAFE" (do cardápio) com o mesmo nome do PDV.
        cur.execute("INSERT INTO produto_adicionais_grupos (id_produto, nome, minimo, maximo) "
                    "VALUES (%s, 'Adicional cafe', 0, 2) RETURNING id", (b,))
        gb = cur.fetchone()["id"]
        cur.execute("INSERT INTO produto_adicionais_opcoes (id_grupo, nome, preco) VALUES (%s, 'Chantilly', 3)", (gb,))
        cur.execute("DELETE FROM pdv_espelho WHERE recurso = 'modificadores' AND id_unidade = 1")
        for d in [mod("9990001", 41, "Observacao", "O", 0, 0, 501, "bem quente"),
                  mod("9990001", 41, "Observacao", "O", 0, 0, 502, "sem açúcar"),
                  mod("9990001", 42, "PONTO", "O", 1, 2, 503, "mal passado"),
                  mod("9990002", 43, "ADICIONAL CAFE", "A", 0, 2, 504, "Chantilly", 4.0),
                  mod("9990003", 41, "Observacao", "O", 0, 0, 501, "bem quente")]:
            cur.execute("INSERT INTO pdv_espelho (recurso, id_unidade, codigo, dados) VALUES "
                        "('modificadores', 1, md5(random()::text), %s)", (d,))
        c = modificadores.comparar(cur, 1)
        r = c["resumo"]
        checar("comparar: a criar, a ligar, sem vínculo", r["grupos_a_criar"] == 2 and r["grupos_a_ligar"] == 1
               and r["sem_vinculo"] == 1, r)
        p = modificadores.importar(cur, 1, gravar=False)
        cur.execute("SELECT count(*) AS n FROM produto_adicionais_grupos WHERE id_produto = %s", (a,))
        checar("prévia não grava", p["criados"] == 2 and p["ligados"] == 1 and cur.fetchone()["n"] == 0, p)
        g = modificadores.importar(cur, 1, gravar=True)
        cur.execute("SELECT nome, minimo, maximo, so_pdv, observacao, codigo_pdv FROM produto_adicionais_grupos "
                    "WHERE id_produto = %s ORDER BY nome", (a,))
        gs = cur.fetchall()
        checar("importado nasce só no PDV e como observação", len(gs) == 2 and all(x["so_pdv"] and x["observacao"]
               for x in gs), gs)
        obs = next(x for x in gs if x["nome"] == "Observacao")
        checar("máximo 0 do PDV vira o número de opções", obs["maximo"] == 2 and obs["codigo_pdv"] == "41", obs)
        cur.execute("SELECT so_pdv, codigo_pdv FROM produto_adicionais_grupos WHERE id = %s", (gb,))
        x = cur.fetchone()
        checar("mesmo nome: só liga, não vira só-PDV", x["codigo_pdv"] == "43" and not x["so_pdv"], x)
        de_novo = modificadores.importar(cur, 1, gravar=True)
        checar("segunda importação não duplica", de_novo["criados"] == 0 and de_novo["ligados"] == 0, de_novo)
        c2 = modificadores.comparar(cur, 1)
        pb = next(p for p in c2["produtos"] if p["id_produto"] == b)
        checar("ligado com preço diferente aparece", pb["estado"] == "diferente"
               and any("preço" in d for d in pb["grupos"][0]["diferencas"]), pb)
        pub = cardapio_vivo._adicionais(cur, 1, [a, b])
        checar("cliente não vê o grupo só do PDV", not pub.get(a) and len(pub.get(b, [])) == 1, pub)
    finally:
        conn.rollback()

print("2. NCM e CEST")
with get_conn() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
    try:
        tabelas_fiscais._pronto = False
        tabelas_fiscais.garantir(cur)
        n = tabelas_fiscais.ncm(cur, "1905.90.90")
        checar("NCM com descrição completa", n and "padaria" in n["completa"].lower(), n)
        checar("busca por palavra sem acento", any(x["codigo"] == "19059010" for x in tabelas_fiscais.buscar_ncm(cur, "pao forma")))
        checar("busca por código", tabelas_fiscais.buscar_ncm(cur, "1905.9")[0]["codigo"].startswith("19059"))
        cf = tabelas_fiscais.conferir(cur, "19059090", "1706200")
        checar("CEST que combina", cf["cest"] and not cf["avisos"] and cf["cests_sugeridos"], cf)
        checar("CEST que não combina avisa", tabelas_fiscais.conferir(cur, "22021000", "1706200")["avisos"])
        checar("NCM inexistente avisa", tabelas_fiscais.conferir(cur, "99999999", None)["avisos"])
    finally:
        conn.rollback()
        tabelas_fiscais._pronto = False

print("2b. NCM/CEST pelo PDV")
with get_conn() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
    try:
        from services.pdv import preparo
        cur.execute("SELECT id FROM produtos WHERE ativo ORDER BY id LIMIT 3")
        x, y, z = [r["id"] for r in cur.fetchall()]
        cur.execute("UPDATE produtos SET codigo_pdv = NULL WHERE codigo_pdv IN ('9990011', '9990012', '9990013')")
        for i, c, ncm, cest in ((x, "9990011", None, None), (y, "9990012", "11111111", None), (z, "9990013", None, None)):
            cur.execute("UPDATE produtos SET codigo_pdv = %s, ncm = %s, cest = %s WHERE id = %s", (c, ncm, cest, i))
        cur.execute("DELETE FROM pdv_espelho WHERE recurso = 'produtos' AND id_unidade = 0")
        for c, ncm, cest in (("9990011", "1905.90.90", "17.062.00"), ("9990012", "19059090", ""),
                             ("9990013", "19059090", "")):
            cur.execute("INSERT INTO pdv_espelho (recurso, codigo, dados) VALUES ('produtos', %s, %s)",
                        (c, Json({"codigoNCM": ncm, "codigoCest": cest})))
        cur.execute("DELETE FROM pdv_pendencias WHERE tipo = 'PRODUTO' AND id_registro IN (%s, %s, %s)", (x, y, z))
        cur.execute("INSERT INTO pdv_pendencias (tipo, id_registro, motivo) VALUES ('PRODUTO', %s, 'ALTERADO')", (z,))
        pv = preparo.completar_fiscal(cur, False)
        checar("prévia: preenche vazio, aponta diferente", pv["ncm"] == 2 and pv["cest"] == 1
               and pv["total_divergentes"] == 1, pv)
        preparo.completar_fiscal(cur, True)
        cur.execute("SELECT id, ncm, cest FROM produtos WHERE id IN (%s, %s)", (x, y))
        v = {r["id"]: r for r in cur.fetchall()}
        checar("gravou o vazio e não sobrescreveu", v[x]["ncm"] == "19059090" and v[x]["cest"] == "1706200"
               and v[y]["ncm"] == "11111111", v)
        cur.execute("SELECT id_registro, resolvido_em FROM pdv_pendencias WHERE tipo = 'PRODUTO' "
                    "AND id_registro IN (%s, %s)", (x, z))
        pend = {r["id_registro"]: r["resolvido_em"] for r in cur.fetchall()}
        checar("pendência aberta pela cópia fecha; a que já existia fica", pend.get(x) is not None
               and z in pend and pend[z] is None, pend)
    finally:
        conn.rollback()

print("3. rotas")
cli = TestClient(app)
app.dependency_overrides[contexto_atual] = lambda: Contexto(
    id_usuario=1, email="t@t", nome="T", permissoes={"pdv.consultar"}, unidades=[1], todas_unidades=True,
    unidade_pedida=1)
try:
    checar("comparar pela rota", cli.get("/pdv/modificadores/comparar").status_code == 200)
    checar("consultar não importa (403)", cli.post("/pdv/modificadores/importar").status_code == 403)
    r = cli.get("/fiscal/ncm", params={"busca": "bolo"})
    checar("busca NCM pela rota", r.status_code == 200 and isinstance(r.json()["itens"], list))
    checar("conferir pela rota", cli.get("/fiscal/conferir", params={"ncm": "19059090"}).json()["ncm"])
finally:
    app.dependency_overrides.clear()

print(f"\n{ok}/{ok + len(falhas)}")
sys.exit(1 if falhas else 0)
