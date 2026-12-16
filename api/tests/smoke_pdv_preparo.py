"""Preparo do envio ao PDV (migração 227, 15/12/2026, pedido do dono).

    python tests/smoke_pdv_preparo.py

Sem a 9200 e sem o PDV (um cliente FALSO grava as chamadas); transação DESFEITA no fim.
- Padrões da casa: sugestão pela maioria do espelho; gravar e ler.
- Corpo do produto: grupo pela Categoria do PDV (codGrupo); padrões só ao CRIAR; exceção do produto sempre.
- Preço de produto NOVO: cria a linha da tabela de preço com os impostos do perfil; com linha, só troca o valor.
- Trava do CRIAR e "pronto para o PDV?": diz o que falta.
- Setor ↔ impressora: sugestão pelo uso no PDV; impressora desconhecida recusada.
- Rotas: padrões, setores, pronto, caixa do produto (404/403).
"""
import sys

sys.path.insert(0, ".")

from fastapi.testclient import TestClient  # noqa: E402
from psycopg2.extras import Json, RealDictCursor  # noqa: E402

from database import get_conn, init_pool  # noqa: E402
from main import app  # noqa: E402
from seguranca import Contexto, contexto_atual  # noqa: E402
from services.pdv import envio, preparo  # noqa: E402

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


class Falso:
    modo = "real"

    def __init__(self, tabela):
        self.tabela, self.chamadas = tabela, []

    def get(self, caminho, *a, **k):
        return self.tabela if caminho.startswith("/tabelapreco") else []

    def enviar(self, metodo, caminho, corpo):
        self.chamadas.append((metodo, caminho, corpo))
        return {"id": 1, "erro": False}


print("1. padrões e corpo")
with get_conn() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
    try:
        cur.execute("DELETE FROM pdv_espelho WHERE recurso IN ('produtos', 'impressoras', 'unidades')")
        for i, (st, desc, imp) in enumerate([(True, True, "38552"), (True, True, "38552"), (True, False, "38550"),
                                             (False, False, "0")]):
            cur.execute("INSERT INTO pdv_espelho (recurso, codigo, dados) VALUES ('produtos', %s, %s)",
                        (f"88800{i}", Json({"status": st, "permiteDesconto": desc, "origem": "N",
                                            "codigoImpressora": imp})))
        cur.execute("INSERT INTO pdv_espelho (recurso, codigo, nome, dados) VALUES "
                    "('impressoras', '38552', 'BAR', '{}'), ('impressoras', '38550', 'COZINHA', '{}'), "
                    "('unidades', 'UN', 'UN', '{}')")
        sug = preparo.sugestao_de_padroes(cur)
        checar("sugestão pela maioria dos ativos", sug["permiteDesconto"]["valor"] is True
               and sug["permiteDesconto"]["de"] == 2 and sug["permiteDesconto"]["total"] == 3, sug)
        preparo.gravar_padroes(cur, {"permiteDesconto": True, "origem": "N", "inventado": 1}, 1)
        checar("padrões gravados (sem chave estranha)", preparo.padroes(cur)["valores"] == {"permiteDesconto": True,
                                                                                            "origem": "N"})
        linha = {"id": 9, "nome": "BOLO X", "nome_curto": "BOLO", "ativo": True, "pdv_grupo_codigo": "328940",
                 "id_categoria": 5, "um_estoque": "UN", "ncm": "19059090", "setor_codigo_pdv": "38550",
                 "pdv_padroes": {"permiteDesconto": True, "origem": "N"}, "pdv_caixa": {"chamaQuantidade": True}}
        novo = envio.corpo_do_produto(linha)
        checar("grupo pela Categoria do PDV", novo.get("codGrupo") == 328940 and "codGrupoExterno" not in novo, novo)
        checar("criar leva padrões + exceção", novo.get("permiteDesconto") is True and novo.get("origem") == "N"
               and novo.get("chamaQuantidade") is True and novo.get("descrTabletQrCodeMesa") == "BOLO", novo)
        upd = envio.corpo_do_produto(linha, remoto={"codigo": 77})
        checar("atualizar NÃO leva padrões, só a exceção", "permiteDesconto" not in upd
               and upd.get("chamaQuantidade") is True, upd)
        checar("difere compara codGrupo", envio._difere(envio.PRODUTO, upd, {**upd, "codGrupo": 1}, 328940)
               and not envio._difere(envio.PRODUTO, upd, {**upd, "codGrupo": 328940}, 328940))

        print("2. preço e perfil")
        perfil = envio.perfil_da_linha({"perfil_cfop": "5102", "perfil_csosn": "102", "perfil_cst": "00",
                                        "perfil_icms": "5", "perfil_pis_cofins": "99", "perfil_servico": "",
                                        "perfil_reforma": {"pCbs": 0.9}})
        checar("perfil vira campos da tabela de preço", perfil == {"codCFOP": "5102", "codCSOSN": "102",
               "codCST": "00", "codICMS_ISS": "5", "codPisCofins": "99", "reformaTributaria": {"pCbs": 0.9}}, perfil)
        f = Falso([])
        envio.enviar_preco(f, 30638, "123", 12.5, perfil)
        checar("produto novo: cria a linha com os impostos", f.chamadas and f.chamadas[0][:2] == ("POST",
               "/tabelapreco/save") and f.chamadas[0][2]["codCFOP"] == "5102" and f.chamadas[0][2]["valor"] == 12.5,
               f.chamadas)
        f2 = Falso([{"codProduto": 123, "valor": 10, "codCFOP": "5405"}])
        envio.enviar_preco(f2, 30638, "123", 12.5, perfil)
        checar("com linha: só troca o valor (impostos de lá ficam)", f2.chamadas[0][1] == "/tabelapreco/update"
               and f2.chamadas[0][2]["codCFOP"] == "5405" and f2.chamadas[0][2]["valor"] == 12.5, f2.chamadas)
        try:
            envio.enviar_preco(Falso([]), 30638, "123", 12.5, None)
            checar("sem perfil e sem linha: recusa", False)
        except envio.ErroPdv:
            checar("sem perfil e sem linha: recusa", True)

        print("3. trava e pronto")
        checar("trava diz o que falta", "Grupo tributário" in (preparo.impedimento_para_criar(linha) or "")
               and "NCM" not in preparo.impedimento_para_criar(linha))
        completo = {**linha, "perfil_cfop": "5102", "perfil_csosn": "102"}
        checar("completo não trava", preparo.impedimento_para_criar(completo) is None)
        cur.execute("SELECT id FROM produtos WHERE ativo ORDER BY id LIMIT 1")
        idp = cur.fetchone()["id"]
        cur.execute("UPDATE produtos SET id_pdv_categoria = NULL, id_perfil_tributario = NULL WHERE id = %s", (idp,))
        pr = preparo.pronto(cur, idp, 1)
        faltando = {i["chave"] for i in pr["itens"] if not i["ok"]}
        checar("pronto aponta categoria e perfil", not pr["pronto"] and {"categoria", "perfil"} <= faltando, pr)

        print("4. setor ↔ impressora")
        cur.execute("SELECT id FROM setores ORDER BY id LIMIT 1")
        ids = cur.fetchone()["id"]
        cur.execute("UPDATE produtos SET codigo_pdv = '888000', id_setor = %s WHERE id = %s", (ids, idp))
        si = preparo.setores_e_impressoras(cur, 1)
        s0 = next(x for x in si["setores"] if x["id"] == ids)
        checar("sugestão pela impressora usada no PDV", s0["sugestao"] and s0["sugestao"]["codigo"] == "38552", s0)
        preparo.definir_impressora(cur, ids, "38552")
        cur.execute("SELECT codigo_pdv, impressora_pdv FROM setores WHERE id = %s", (ids,))
        checar("impressora gravada no setor (impressora_pdv)", str(cur.fetchone()["impressora_pdv"]) == "38552")
        cur.execute("SELECT id FROM setores WHERE id <> %s ORDER BY id LIMIT 1", (ids,))
        outro = cur.fetchone()["id"]
        preparo.definir_impressora(cur, outro, "38552")
        checar("dois setores na mesma impressora", True)
        pr2 = preparo.pronto(cur, idp, 1)
        checar("pronto enxerga a impressora do setor",
               next(i for i in pr2["itens"] if i["chave"] == "impressora")["ok"], pr2)
        try:
            preparo.definir_impressora(cur, ids, "999")
            checar("impressora desconhecida recusada", False)
        except ValueError:
            checar("impressora desconhecida recusada", True)
    finally:
        conn.rollback()

print("5. rotas")
cli = TestClient(app)
app.dependency_overrides[contexto_atual] = lambda: Contexto(
    id_usuario=1, email="t@t", nome="T", permissoes={"integracao.pdv", "cadastros.produtos"}, unidades=[1],
    todas_unidades=True, unidade_pedida=1)
try:
    r = cli.get("/pdv/padroes")
    checar("padrões pela rota", r.status_code == 200 and len(r.json()["campos"]) == len(preparo.CAMPOS_CAIXA))
    checar("setores pela rota", cli.get("/pdv/setores-impressoras").status_code == 200)
    checar("setor inexistente (404)", cli.put("/pdv/setores/999999/impressora", json={"codigo": None}).status_code
           == 404)
    checar("pronto inexistente (404)", cli.get("/pdv/pronto/999999999").status_code == 404)
    checar("caixa de produto inexistente (404)",
           cli.put("/pdv/produtos/999999999/caixa", json={"valores": {"permiteDesconto": False}}).status_code == 404)
    app.dependency_overrides[contexto_atual] = lambda: Contexto(
        id_usuario=1, email="t@t", nome="T", permissoes={"pdv.consultar"}, unidades=[1], todas_unidades=True,
        unidade_pedida=1)
    checar("consultar não grava padrões (403)",
           cli.put("/pdv/padroes", json={"valores": {"origem": "N"}}).status_code == 403)

    print("6. 502 sai como 424 (o gateway engolia a frase) e recusa no teste vira resultado")
    from fastapi import HTTPException as _HE

    def _falha_de_fora():
        raise _HE(status_code=502, detail="O PDV recusou: campo X")
    app.add_api_route("/_smoke_502", _falha_de_fora, methods=["GET"])
    r = cli.get("/_smoke_502")
    checar("502 → 424 com a frase", r.status_code == 424 and r.json().get("detail") == "O PDV recusou: campo X",
           (r.status_code, r.text))
    from services.pdv import teste_envio
    from services.pdv.cliente import ErroPdv as _EP

    class Recusa(Falso):
        def enviar(self, metodo, caminho, corpo):
            raise _EP("codGrupo inválido", 400)
    with get_conn() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        try:
            lin = {"id": 1, "nome": "X", "nome_curto": "X", "ativo": True, "pdv_grupo_codigo": "1", "id_categoria": 1,
                   "um_estoque": "UN", "ncm": "19059090", "setor_codigo_pdv": "1", "preco_venda": 5,
                   "perfil_cfop": "5102", "perfil_csosn": "102", "pdv_padroes": {}, "pdv_caixa": None}
            orig = envio.linha_do_produto
            envio.linha_do_produto = lambda c, i, u: lin
            orig_imp = preparo.impedimento_para_criar
            preparo.impedimento_para_criar = lambda linha: None
            res = teste_envio.rodar(cur, Recusa([]), 30638, 1, 1)
            checar("recusa do PDV no teste volta como resultado", res["ok"] is False and res["codigo_pdv"] is None
                   and "codGrupo inválido" in res["message"] and res["etapas"][0]["ok"] is False, res)
        finally:
            envio.linha_do_produto = orig
            preparo.impedimento_para_criar = orig_imp
            conn.rollback()

    print("7. código de venda (único na conta; sem ele o PDV usa o 0 e recusa)")

    class Cardapio(Falso):
        def get(self, caminho, *a, **k):
            self.lidas = getattr(self, "lidas", 0) + (caminho == "/produtos/get")
            return [{"codigoVenda": 0}, {"codigoVenda": 5}, {"codigoVenda": None}] if caminho == "/produtos/get" else []
    c = Cardapio([])
    checar("próximo = maior + 1, e o seguinte no mesmo lote sem reler",
           envio.proximo_codigo_venda(c) == 6 and envio.proximo_codigo_venda(c) == 7 and c.lidas == 1)
    c2 = Cardapio([])
    envio.enviar_um(c2, {"tipo": envio.PRODUTO, "acao": envio.CRIAR, "corpo": {"codigo": 0, "descricaoCupom": "X"}})
    envio.enviar_um(c2, {"tipo": envio.PRODUTO, "acao": envio.ATUALIZAR, "corpo": {"codigo": 9, "descricaoCupom": "X"}})
    checar("CRIAR leva o código de venda; ATUALIZAR não mexe",
           c2.chamadas[0][2].get("codigoVenda") == 6 and "codigoVenda" not in c2.chamadas[1][2], c2.chamadas)
finally:
    app.dependency_overrides.clear()

print("8. aba PDV do produto: o que o PDV tem e a trava com o envio desligado (16/12/2026)")
from fastapi import HTTPException as _HE2  # noqa: E402
from services.pdv import aba_produto  # noqa: E402

with get_conn() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
    try:
        cur.execute("""INSERT INTO produtos (codigo, nome, tipo, um_estoque, codigo_pdv, integrado_pdv, ncm)
                       VALUES ('SMK-ABA', 'Smoke aba PDV', 'REVENDA', 'UN', '9990777', true, '21011200')
                       RETURNING id""")
        idp = cur.fetchone()["id"]
        cur.execute("""INSERT INTO perfis_tributarios (nome, cfop, csosn, cst, icms, pis_cofins, assinatura)
                       VALUES ('SMK TRIBUTADO', '5102', '102', '00', '5', '99', %s) RETURNING id""",
                    (aba_produto.perfis_tributarios.assinatura(aba_produto.perfis_tributarios.combinacao(
                        {"codCFOP": "5102", "codCSOSN": "102", "codCST": "00", "codICMS_ISS": 5,
                         "codPisCofins": "99"})),))
        idg = cur.fetchone()["id"]
        cur.execute("""INSERT INTO pdv_espelho (recurso, id_unidade, codigo, nome, ativo, dados) VALUES
                       ('produtos', 0, '9990777', 'SMK', true, %s),
                       ('tabelapreco', 1, '9990777', 'SMK', true, %s)""",
                    (Json({"codigo": 9990777, "codigoVenda": 999, "descricaoCupom": "SMK", "status": True,
                           "nomeGrupo": "CAFETERIA", "codigoNCM": "21011200"}),
                     Json({"codProduto": 9990777, "valor": 12.5, "codCFOP": "5102", "codCSOSN": "102",
                           "codCST": "00", "codICMS_ISS": 5, "codPisCofins": "99"})))
        r = aba_produto.no_pdv(cur, idp, 1)
        it = r["itens"][0] if r["itens"] else {}
        loja1 = next((x for x in it.get("lojas", []) if x["id_unidade"] == 1), {})
        checar("no PDV: cadastro e código de venda", it.get("codigo_venda") == 999 and it.get("grupo_produto")
               == "CAFETERIA" and it.get("principal"), it)
        checar("no PDV: a linha da loja com o grupo pelos impostos", loja1.get("valor") == 12.5
               and (loja1.get("grupo") or {}).get("id") == idg, loja1)

        cur.execute("UPDATE integracoes SET enviar_ao_pdv = false WHERE id_unidade = 1 AND servico = 'PDV_LEGAL'")
        def recusa(f):
            try:
                f()
            except _HE2 as e:
                return e.status_code
            return 0
        checar("envio desligado: mudar NCM recusa (409)",
               recusa(lambda: aba_produto.travar(cur, 1, idp, {"ncm": "19059090"})) == 409)
        checar("envio desligado: o MESMO valor passa (a tela manda o formulário inteiro)",
               recusa(lambda: aba_produto.travar(cur, 1, idp, {"ncm": "21011200", "nome": "x"})) == 0)
        checar("envio desligado: campo que não é do PDV passa",
               recusa(lambda: aba_produto.travar(cur, 1, idp, {"nome": "outro"})) == 0)
        checar("envio desligado: o comportamento no caixa recusa",
               recusa(lambda: aba_produto.travar_caixa(cur, 1, idp)) == 409)
        cur.execute("UPDATE produtos SET integrado_pdv = false, codigo_pdv = NULL WHERE id = %s", (idp,))
        checar("produto que não vai ao PDV: NCM livre",
               recusa(lambda: aba_produto.travar(cur, 1, idp, {"ncm": "19059090"})) == 0)
        cur.execute("UPDATE produtos SET integrado_pdv = true WHERE id = %s", (idp,))
        cur.execute("UPDATE integracoes SET enviar_ao_pdv = true WHERE id_unidade = 1 AND servico = 'PDV_LEGAL'")
        checar("envio ligado: muda", recusa(lambda: aba_produto.travar(cur, 1, idp, {"ncm": "19059090"})) == 0)
    finally:
        conn.rollback()

print(f"\n{ok}/{ok + len(falhas)}")
sys.exit(1 if falhas else 0)
