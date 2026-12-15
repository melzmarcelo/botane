"""O espelho do PDV — menu PDV (migração 225, 15/12/2026, pedido do dono).

    python tests/smoke_pdv_espelho.py

Sem a 9200 e sem rede: um PDV FALSO responde; tudo numa transação DESFEITA no fim.
- Puxar grava os registros, o raio-X dos campos e corta senha/token e texto gigante.
- Puxar de novo substitui (o que sumiu lá some aqui); erro do PDV fica registrado, sem derrubar.
- Tabela de preço: nome do produto pelo espelho de produtos e o preço daqui ao lado.
- Ajuda da API: as tabelas de campos são lidas da página.
- Rotas: 409 em loja sem PDV, 404 em recurso desconhecido, 403 sem permissão.
"""
import sys

sys.path.insert(0, ".")

from fastapi.testclient import TestClient  # noqa: E402
from psycopg2.extras import RealDictCursor  # noqa: E402

from database import get_conn, init_pool  # noqa: E402
from main import app  # noqa: E402
from seguranca import Contexto, contexto_atual  # noqa: E402
from services.pdv import espelho  # noqa: E402
from services.pdv.cliente import ClientePdv, ErroPdv  # noqa: E402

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


class Falso(ClientePdv):
    def __init__(self, respostas):
        super().__init__(modo="simulado")
        self.respostas = respostas

    def get(self, caminho, *a, **k):
        r = self.respostas.get(caminho)
        if isinstance(r, Exception):
            raise r
        return r


USUARIOS = [{"codigo": 1, "nome": "CAIXA 1", "senha": "1234", "ativo": True, "logo": "x" * 5000,
             "chaveproducao": "abc", "tokenH": "t"},
            {"codigo": 2, "nome": "GERENTE", "Password": "abc", "ativo": False}]

print("1. puxar (PDV falso, transação desfeita)")
with get_conn() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
    try:
        cur.execute("SELECT codigo_pdv FROM produtos WHERE codigo_pdv IS NOT NULL LIMIT 1")
        p = cur.fetchone()
        cod = str(p["codigo_pdv"]) if p else "999001"
        f = Falso({"/usuariopdv/get": USUARIOS,
                   "/produtos/get": [{"codigo": int(cod) if cod.isdigit() else cod, "descricaoDetalhada": "PRATO X",
                                      "status": True, "codigoNCM": "21069090", "codigoEAN": ""}],
                   "/tabelapreco/get/30638": [{"codProduto": cod, "valor": 12345.67, "codCFOP": "5102",
                                               "pausado": False}],
                   "/formapagamentopdv/get": ErroPdv("Não autorizado", 403)})
        r = espelho.puxar(cur, f, "usuarios", 1, None)
        checar("puxa usuários", r["registros"] == 2 and r["erro"] is None, r)
        cur.execute("SELECT * FROM pdv_espelho WHERE recurso = 'usuarios' AND id_unidade = 0 ORDER BY codigo")
        us = cur.fetchall()
        checar("senha cortada", us[0]["dados"]["senha"] == "(cortado)" and us[1]["dados"]["Password"] == "(cortado)")
        checar("chave fiscal e token cortados", us[0]["dados"]["chaveproducao"] == "(cortado)"
               and us[0]["dados"]["tokenH"] == "(cortado)")
        checar("texto gigante omitido", us[0]["dados"]["logo"].startswith("(omitido"))
        checar("nome/ativo/codigo", us[0]["nome"] == "CAIXA 1" and us[1]["ativo"] is False and us[0]["codigo"] == "1")
        cur.execute("SELECT * FROM pdv_espelho_puxadas WHERE recurso = 'usuarios' AND id_unidade = 0")
        px = cur.fetchone()
        checar("raio-X dos campos", px["campos"]["ativo"]["preenchidos"] == 1 and px["campos"]["ativo"]["zerados"] == 1,
               px["campos"])
        f.respostas["/usuariopdv/get"] = USUARIOS[:1]
        espelho.puxar(cur, f, "usuarios", 1, None)
        cur.execute("SELECT count(*) AS n FROM pdv_espelho WHERE recurso = 'usuarios' AND id_unidade = 0")
        checar("puxar de novo substitui", cur.fetchone()["n"] == 1)
        r = espelho.puxar(cur, f, "formas", 1, None)
        cur.execute("SELECT erro FROM pdv_espelho_puxadas WHERE recurso = 'formas' AND id_unidade = 0")
        checar("erro do PDV registrado", r["erro"] and "Não autorizado" in cur.fetchone()["erro"])
        espelho.puxar(cur, f, "produtos", 1, None)
        r = espelho.puxar(cur, f, "tabelapreco", 1, "30638")
        checar("tabela de preço por loja", r["registros"] == 1)
        reg = espelho.registros(cur, "tabelapreco", 1)
        it = reg["itens"][0]
        checar("nome vem do espelho de produtos", it["nome"] == "PRATO X", it)
        checar("preço diferente marcado", it["diferente"] is True)
        checar("só diferentes filtra", espelho.registros(cur, "tabelapreco", 1, so_diferentes=True)["total"] == 1)
        v = {x["recurso"]: x for x in espelho.visao(cur, 1)}
        checar("visão geral", v["usuarios"]["registros"] == 1 and v["formas"]["erro"] and v["cfop"]["puxado_em"] is None)
    finally:
        conn.rollback()

print("2. ajuda da API")
PAGINA = """<h2>Request Information</h2><h3>Body Parameters</h3>
<table class="help-page-table"><thead><tr><th>Name</th><th>Description</th><th>Type</th><th>Additional information</th></tr></thead>
<tbody><tr><td class="parameter-name">CodProduto</td><td><p>Código</p></td><td>integer</td><td><p>Required</p></td></tr>
<tr><td>Impostos</td><td></td><td><a href="/Help/ResourceModel?modelName=Fiweb.Models.Imp">Imp</a></td><td></td></tr></tbody></table>"""
sec = espelho.ler_tabelas(PAGINA)
campos = [c for cs in sec.values() for c in cs]
checar("campos lidos", [c["nome"] for c in campos] == ["CodProduto", "Impostos"] and campos[0]["info"] == "Required",
       sec)
checar("submodelo achado", campos[1]["modelo"] == "Fiweb.Models.Imp")
with get_conn() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
    try:
        r = espelho.ler_modelos(cur, None, ["POST-x"], http_get=lambda c: PAGINA, pausa=0)
        cur.execute("SELECT campos FROM pdv_modelos WHERE rota = 'POST-x'")
        cm = cur.fetchone()["campos"]
        checar("modelo gravado com submodelo", r["lidas"] == 1 and "Fiweb.Models.Imp" in cm["submodelos"])
    finally:
        conn.rollback()

print("3. rotas")
cli = TestClient(app)
adm = Contexto(id_usuario=1, email="t@t", nome="T", permissoes={"integracao.pdv", "pdv.consultar"},
               unidades=[999999], todas_unidades=True, unidade_pedida=999999)
app.dependency_overrides[contexto_atual] = lambda: adm
try:
    checar("409 sem PDV na loja", cli.post("/pdv/espelho/usuarios/puxar").status_code == 409)
    checar("404 recurso desconhecido", cli.get("/pdv/espelho/nada").status_code == 404)
    r = cli.get("/pdv/espelho")
    checar("visão pela rota", r.status_code == 200 and len(r.json()["recursos"]) == len(espelho.RECURSOS)
           and r.json()["pdv_na_loja"] is False, r.text[:200])
    checar("modelos pela rota", cli.get("/pdv/espelho/modelos").status_code == 200)
    app.dependency_overrides[contexto_atual] = lambda: Contexto(
        id_usuario=1, email="t@t", nome="T", permissoes={"pdv.consultar"}, unidades=[999999],
        todas_unidades=True, unidade_pedida=999999)
    checar("consultar não puxa (403)", cli.post("/pdv/espelho/usuarios/puxar").status_code == 403)
    checar("consultar vê categorias", cli.get("/pdv/categorias").status_code == 200)
finally:
    app.dependency_overrides.clear()

print(f"\n{ok}/{ok + len(falhas)}")
sys.exit(1 if falhas else 0)
