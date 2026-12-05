"""Pedidos do dono de 05/12/2026 no cadastro do catálogo (migração 188).

1. **Produto inativo nos itens para montar**: *"não deixa salvar e não consigo identificar qual … ao inativar, e depois
   salvar esta lista, este produto sair automaticamente"* → sai ao gravar, e a resposta diz qual.
2. **Item por descrição** (*"Cor do laço: cores…"*): grupo com itens sem produto, com ou sem acréscimo.
3. **Itens só da casa** (*"o usuário não vê, mas quando for lançar devemos identificar: palha, papel, laço"*): somem do
   site e da mesa, e vão sozinhos no pedido (R$ 0, marcados `interno`); o cliente não os vê no pedido dele.
4. **Pix pelo app** (*"algo como o vale … configurável se vai ser na entrega e/ou retirada"*): a configuração, o
   cardápio público, o envio com o Pix, o comprovante e a confirmação que marca pago.

    python tests/smoke_cesta_e_pix.py      (API de pé)

⚠️ As partes 1 a 3 gravam produtos e um catálogo de teste (apagados/inativados no fim). A parte 4 roda numa transação
DESFEITA no fim (o pedido, a chave Pix e o cliente não ficam).
"""

import atexit
import json
import sys
import urllib.error
import urllib.request
import uuid
from datetime import datetime

sys.path.insert(0, ".")
sys.path.insert(0, "tests")

from database import get_cursor, init_pool  # noqa: E402

BASE = "http://127.0.0.1:9200"
ADMIN = ("admin@botane.com.br", "botane123")
MARCA = uuid.uuid4().hex[:6].upper()
ok = 0
falhas: list[str] = []


def chamar(metodo, caminho, corpo=None, token=None):
    req = urllib.request.Request(BASE + caminho, method=metodo)
    req.add_header("Content-Type", "application/json")
    req.add_header("X-Unidade", "1")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    dados = json.dumps(corpo).encode() if corpo is not None else None
    try:
        with urllib.request.urlopen(req, dados, timeout=40) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        bruto = e.read()
        try:
            return e.code, json.loads(bruto or b"null")
        except json.JSONDecodeError:
            return e.code, {"detail": bruto.decode(errors="replace")}


def checar(nome, condicao, detalhe=""):
    global ok
    if condicao:
        ok += 1
        print(f"  ok   {nome}")
    else:
        falhas.append(nome)
        print(f"  FALHA {nome} {detalhe}")


_st, r = chamar("POST", "/auth/login", {"email": ADMIN[0], "senha": ADMIN[1]})
token = (r or {}).get("access_token")
checar("o administrador entra", bool(token))
init_pool()
produtos: list[int] = []


def _devolver():
    with get_cursor() as cur:
        cur.execute("DELETE FROM catalogos WHERE nome LIKE %s", (f"%{MARCA}%",))
        cur.execute("UPDATE produtos SET ativo = false WHERE id = ANY(%s)", (produtos,))


atexit.register(_devolver)


def produto(nome, preco):
    _st, p = chamar("POST", "/produtos", {"nome": f"{nome} {MARCA}", "tipo": "INSUMO",
                                          "um_estoque": "UN", "controla_estoque": False}, token)
    _st, atual = chamar("GET", f"/produtos/{p['id']}", token=token)
    chamar("PUT", f"/produtos/{p['id']}", {**atual, "integrado_pdv": True, "preco_venda": preco}, token)
    produtos.append(p["id"])
    return p["id"]


print("0. cenário: a Cesta (30) com Geleia (12), Pão (8) e o Mel que vai ser inativado")
CESTA, GELEIA, PAO, MEL = produto("PX CESTA", 30), produto("PX GELEIA", 12), produto("PX PAO", 8), produto("PX MEL", 9)
PALHA = produto("PX PALHA", 2)

print("\n1. o produto inativo sai ao gravar, com o nome na resposta")
st, r = chamar("PUT", f"/produtos/{CESTA}/adicionais", [
    {"nome": "Itens da cesta", "minimo": 1, "maximo": 3, "opcoes": [
        {"nome": "Geleia", "id_produto_ref": GELEIA}, {"nome": "Pão", "id_produto_ref": PAO},
        {"nome": "Mel", "id_produto_ref": MEL}]}], token)
checar("grava a lista com o Mel", st == 200 and len(r["adicionais"][0]["opcoes"]) == 3, (st, r))
with get_cursor() as cur:
    cur.execute("UPDATE produtos SET ativo = false WHERE id = %s", (MEL,))
_st, d = chamar("GET", f"/produtos/{CESTA}/cardapio", token=token)
mel = next((o for o in d["adicionais"][0]["opcoes"] if o["id_produto_ref"] == MEL), {})
checar("inativado, a lista marca o Mel como produto inativo", mel.get("produto_ativo") is False, mel)
st, r = chamar("PUT", f"/produtos/{CESTA}/adicionais", d["adicionais"], token)
checar("gravar a MESMA lista passa (antes era 422 sem nome)", st == 200, (st, r))
checar("o Mel saiu e a resposta diz qual", r.get("removidos") == ["Mel"] and "Mel" in r.get("message", "")
       and all(o["id_produto_ref"] != MEL for o in r["adicionais"][0]["opcoes"]), r)
st, r2 = chamar("PUT", f"/produtos/{CESTA}/adicionais", [
    {"nome": "Só mel", "minimo": 1, "maximo": 1, "opcoes": [{"nome": "Mel", "id_produto_ref": MEL}]}], token)
checar("grupo que ficaria vazio: 422 dizendo o grupo e o item",
       st == 422 and "Só mel" in str(r2) and "Mel" in str(r2), (st, r2))

print("\n2 e 3. itens por descrição (cor do laço) e itens só da casa (palha, papel)")
st, r = chamar("PUT", f"/produtos/{CESTA}/adicionais", [
    {"nome": "Itens da cesta", "minimo": 1, "maximo": 3, "permite_repetir": True, "opcoes": [
        {"nome": "Geleia", "id_produto_ref": GELEIA}, {"nome": "Pão", "id_produto_ref": PAO}]},
    {"nome": "Cor do laço", "minimo": 1, "maximo": 1, "opcoes": [
        {"nome": "Vermelho", "preco": None}, {"nome": "Dourado", "preco": 3}]},
    {"nome": "Vai junto", "minimo": 2, "maximo": 5, "interno": True, "opcoes": [
        {"nome": "Palha", "id_produto_ref": PALHA}, {"nome": "Papel celofane", "preco": 4}]}], token)
checar("grava os três grupos", st == 200 and len(r["adicionais"]) == 3, (st, r))
g3 = r["adicionais"][2] if st == 200 else {}
checar("o grupo só da casa volta marcado, sem mínimo (0)", g3.get("interno") is True and g3.get("minimo") == 0, g3)

_st, cat = chamar("POST", "/catalogos", {"nome": f"Cesta Pix {MARCA}", "origem": "PRODUTOS", "situacao": "ATIVO"}, token)
ID_CAT = cat["id"]
_st, g = chamar("POST", f"/catalogos/{ID_CAT}/categorias", {"nome": "Presentes"}, token)
st, v = chamar("POST", f"/catalogos/categorias/{g['id']}/itens", {"id_produto": CESTA}, token)
_st, site = chamar("GET", f"/catalogos/{ID_CAT}/previa-site", token=token)
item = next((i for c in site.get("categorias", []) for i in c["itens"]), None)
checar("o produto entrou no catálogo de teste", item is not None, (st, v, site))
if item:
    nomes = [x["nome"] for x in item["adicionais"]]
    checar("no SITE: Itens da cesta e Cor do laço, sem o 'Vai junto'", nomes == ["Itens da cesta", "Cor do laço"], nomes)
    checar("e sem a marca interna", all("interno" not in x for x in item["adicionais"]), item["adicionais"])
    cor = {o["nome"]: o["preco"] for o in item["adicionais"][1]["opcoes"]}
    checar("a cor do laço sai por descrição: Vermelho sem acréscimo, Dourado + R$ 3", cor == {"Vermelho": None, "Dourado": 3},
           cor)
    _st, feed = chamar("GET", f"/cardapio-vivo/previa?id_catalogo={ID_CAT}", token=token)
    f = next((i for i in feed.get("itens", []) if i["id"] == item["id"]), {})
    checar("na MESA também sem o 'Vai junto'", [x["nome"] for x in f.get("adicionais", [])] == ["Itens da cesta", "Cor do laço"],
           f.get("adicionais"))
    ad = {o["nome"]: o["id"] for x in item["adicionais"] for o in x["opcoes"]}
    corpo = {"modo": "RETIRADA", "itens": [{"id_item": item["id"], "quantidade": 1,
                                            "adicionais": [ad["Geleia"], ad["Pão"], ad["Dourado"]]}]}
    st, t = chamar("POST", f"/catalogos/{ID_CAT}/pedido-teste", corpo, token)
    linha = (t or {}).get("itens", [{}])[0]
    internos = [a for a in linha.get("adicionais") or [] if a.get("interno")]
    checar("o pedido cobra 30 + 12 + 8 + 3 = R$ 53 (os da casa a zero)", st == 200 and float(t["total"]) == 53, (st, t))
    checar("e leva a Palha e o Papel celofane marcados como da casa",
           sorted(a["nome"] for a in internos) == ["Palha", "Papel celofane"] and all(a["preco"] == 0 for a in internos),
           linha)
    corpo_casa = {**corpo, "itens": [{**corpo["itens"][0],
                                      "adicionais": corpo["itens"][0]["adicionais"] + [g3["opcoes"][0]["id"]]}]}
    st, t = chamar("POST", f"/catalogos/{ID_CAT}/pedido-teste", corpo_casa, token)
    checar("o cliente não consegue escolher um item da casa (409)", st == 409, (st, t))


print("\n4. o Pix pelo app (numa transação desfeita)")


class Desfazer(Exception):
    pass


from services import pedidos as ped  # noqa: E402

try:
    with get_cursor() as cur:
        # 189: a chave Pix é do cadastro da loja (a transação é desfeita no fim).
        cur.execute("UPDATE unidades SET pix_chave = NULL WHERE id = 1")
        # Um catálogo de teste, aceitando pedido só por Pix na retirada.
        # O catálogo de teste da parte 2 (já com a Cesta): o pedido leva 2 cestas com Geleia e Pão.
        id_cat = ID_CAT
        id_item = item["id"]
        ad = {o["nome"]: o["id"] for x in item["adicionais"] for o in x["opcoes"]}
        base = {"aceita": True, "retirada": True, "entrega": True, "taxa_entrega": 5, "pedido_minimo": 0,
                "antecedencia_min": 0, "antecedencia_max_dias": 7, "texto_pagamento": None}
        try:
            ped.salvar_config(cur, id_cat, base | {"pagamentos": ["PIX"], "pix_modos": []})
            checar("Pix sem modo marcado é recusado", False)
        except Exception as e:  # noqa: BLE001
            checar("Pix sem modo marcado é recusado", getattr(e, "status_code", 0) == 422, e)
        try:
            ped.salvar_config(cur, id_cat, base | {"pagamentos": ["PIX"], "pix_modos": ["RETIRADA"]})
            checar("só Pix, mas a entrega sem Pix: recusado (a entrega ficaria sem pagamento)", False)
        except Exception as e:  # noqa: BLE001
            checar("só Pix, mas a entrega sem Pix: recusado (a entrega ficaria sem pagamento)",
                   getattr(e, "status_code", 0) == 422 and "Entrega" in str(getattr(e, "detail", "")), e)
        cfg = ped.salvar_config(cur, id_cat, base | {"pagamentos": ["ENTREGA", "PIX"], "pix_modos": ["RETIRADA"]})
        checar("Pix na retirada + pagar na entrega: grava", cfg["pix_modos"] == ["RETIRADA"], cfg)
        pub = ped.config_publica(cur, 1, id_cat)
        checar("sem a chave Pix da loja, o site não oferece o Pix",
               pub is not None and [p["valor"] for p in pub["pagamentos"]] == ["ENTREGA"], pub and pub["pagamentos"])
        cur.execute("""UPDATE unidades SET pix_tipo_chave = 'EMAIL', pix_chave = 'pix@botane.com.br',
                              pix_recebedor = 'BOTANE', pix_cidade = NULL WHERE id = 1""")
        pub = ped.config_publica(cur, 1, id_cat)
        checar("chave sem a cidade não vale (o QR seria recusado)",
               [p["valor"] for p in pub["pagamentos"]] == ["ENTREGA"], pub["pagamentos"])
        cur.execute("UPDATE unidades SET pix_cidade = 'BLUMENAU' WHERE id = 1")
        pub = ped.config_publica(cur, 1, id_cat)
        pix = next((p for p in pub["pagamentos"] if p["valor"] == "PIX"), None)
        checar("com a chave, o Pix aparece, dizendo em que modo vale", pix is not None and pix["modos"] == ["RETIRADA"],
               pub["pagamentos"])

        cur.execute("""INSERT INTO reserva_clientes (nome, telefone, id_unidade) VALUES ('Cliente Pix', '(47) 98888-0188', 1)
                       RETURNING id, nome, telefone""")
        cliente = dict(cur.fetchone())
        dia = next((d for d in pub["dias"] if d["dia"] > datetime.now().date().isoformat()), None)
        if not dia:
            checar("há um dia aberto à frente para o pedido de teste", False, pub["dias"])
            raise Desfazer
        quando = datetime.fromisoformat(f"{dia['dia']}T{dia['abre']}")
        pedido = {"chave": f"pix-{MARCA}", "modo": "ENTREGA", "endereco": "Rua X, 1", "para_quando": quando,
                  "forma_pagamento": "PIX", "observacao": None,
                  "itens": [{"id_item": id_item, "quantidade": 2,
                             "adicionais": [ad["Geleia"], ad["Pão"], ad["Vermelho"]]}]}
        try:
            ped.enviar(cur, 1, id_cat, cliente, pedido)
            checar("Pix na ENTREGA (não marcada) é recusado", False)
        except Exception as e:  # noqa: BLE001
            checar("Pix na ENTREGA (não marcada) é recusado", getattr(e, "status_code", 0) == 400, e)
        p = ped.enviar(cur, 1, id_cat, cliente, pedido | {"modo": "RETIRADA", "endereco": None})
        checar("Pix na retirada: o pedido nasce com token e o Pix com o valor (2 × 50 = 100)",
               p["token"] and p["pix"] and "540" in p["pix"]["copia_e_cola"] and "100.00" in p["pix"]["copia_e_cola"]
               and p["total"] == 100 and p["pix"]["referencia"].startswith("PEDIDO"), p)
        checar("o cliente vê o pedido SEM os itens da casa",
               all(not a.get("interno") for a in p["itens"][0]["adicionais"] or []), p["itens"])
        cur.execute("SELECT adicionais FROM pedido_itens WHERE id_pedido = (SELECT id FROM pedidos WHERE token = %s)",
                    (p["token"],))
        guardados = cur.fetchone()["adicionais"]
        checar("mas o pedido guarda a Palha e o Papel para a casa", sum(1 for a in guardados if a.get("interno")) == 2,
               guardados)
        st, _r = chamar("GET", "/publico/1/pedidos/pix/token-que-nao-existe")
        checar("token desconhecido no site: 404", st == 404, st)
        reg = ped.por_token(cur, 1, p["token"], travar=True)
        checar("o copia e cola sai pelo token", ped.copia_e_cola(cur, reg) == p["pix"]["copia_e_cola"])
        ped.guardar_comprovante(cur, reg, "privado-teste.png")
        pub_p = ped.publico(cur, reg["id"])
        checar("com o comprovante, o cliente vê 'comprovante enviado'", pub_p["comprovante_enviado"] is True, pub_p)
        r = ped.confirmar(cur, 1, reg["id"], None, {})
        checar("a casa confirma com base no comprovante: o pedido fica PAGO (PIX)",
               r["situacao"] == "CONFIRMADO" and r["pago_em"] and r["pago_como"] == "PIX", r)
        checar("e o Pix some para o cliente (já confirmado)", ped.publico(cur, reg["id"])["pix"] is None)
        try:
            ped.guardar_comprovante(cur, ped.por_token(cur, 1, p["token"]), "outro.png")
            checar("confirmado, não troca mais o comprovante", False)
        except Exception as e:  # noqa: BLE001
            checar("confirmado, não troca mais o comprovante", getattr(e, "status_code", 0) == 409, e)
        raise Desfazer
except Desfazer:
    pass

print()
print(f"{ok} passaram, {len(falhas)} falharam")
for x in falhas:
    print("  -", x)
raise SystemExit(1 if falhas else 0)
