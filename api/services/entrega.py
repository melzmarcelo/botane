"""A taxa de entrega por cidade e bairro, as cidades e bairros oficiais e os endereços do cliente (197/198, 07/12/2026).

🔑 Pedido do dono: um produto do tipo SERVIÇO marcado como "Taxa de entrega" ganha uma tabela POR LOJA — as cidades
atendidas, cada uma com o seu valor padrão, e bairros com valor próprio. Bairro fora da lista paga o padrão da cidade;
cidade fora da lista não recebe entrega. No catálogo: o produto da taxa e a entrega grátis acima de um valor.
🔑 Endereços do cliente no app: opcionais, mais de um. Com o CEP, o SERVIDOR consulta o ViaCEP e grava rua, bairro e
cidade — o app não manda esses campos e por isso não tem como alterá-los.
⚠️ A taxa é sempre calculada AQUI (envio e prévia); o site só mostra uma prévia com as mesmas regras.
"""

from __future__ import annotations

import json
import re
import time
import urllib.request
from collections import defaultdict, deque
from decimal import Decimal

from fastapi import HTTPException

_CENTAVO = Decimal("0.01")
ENDERECOS_POR_CLIENTE = 10


def _dec(v) -> Decimal:
    return Decimal(str(v or 0)).quantize(_CENTAVO)


def _num(v) -> float:
    return float(v) if v is not None else 0.0


# ---------------------------------------------------------------- cidades e bairros

def buscar_cidades(cur, termo: str, limite: int = 12) -> list[dict]:
    """Cidades pelo nome (sem acento, qualquer parte). SC primeiro — é onde a casa está."""
    termo = (termo or "").strip()
    if len(termo) < 2:
        return []
    cur.execute(
        """SELECT id, nome, uf FROM cidades
            WHERE busca_norm(nome) LIKE ALL (busca_padroes(%(t)s))
            ORDER BY (busca_norm(nome) = busca_norm(%(t)s)) DESC, (uf = 'SC') DESC,
                     (busca_norm(nome) LIKE busca_norm(%(t)s) || '%%') DESC, nome
            LIMIT %(l)s""",
        {"t": termo, "l": limite})
    return [dict(r) for r in cur.fetchall()]


def cidade(cur, id_cidade: int) -> dict | None:
    cur.execute("SELECT id, nome, uf FROM cidades WHERE id = %s", (id_cidade,))
    r = cur.fetchone()
    return dict(r) if r else None


def cidade_pelo_nome(cur, texto: str | None) -> dict | None:
    """O texto livre de antes ("blumenau", "Blumenau/SC") → a cidade da lista; SC primeiro. Nada bate: None."""
    texto = (texto or "").strip()
    m = re.search(r"\s*[-/,]\s*([A-Za-z]{2})\s*$", texto)
    uf = m.group(1).upper() if m else None
    limpo = texto[:m.start()] if m else texto
    if not limpo:
        return None
    # A UF escrita ("Blumenau/SC", o que a lista do app devolve) manda; sem ela, SC primeiro.
    cur.execute("""SELECT id, nome, uf FROM cidades WHERE busca_norm(nome) = busca_norm(%s)
                   ORDER BY (uf = %s) DESC, (uf = 'SC') DESC, id LIMIT 1""", (limpo, uf or "SC"))
    r = cur.fetchone()
    return dict(r) if r else None


def bairros_da_cidade(cur, id_cidade: int) -> list[dict]:
    cur.execute("SELECT id, nome, origem FROM bairros WHERE id_cidade = %s ORDER BY busca_norm(nome)", (id_cidade,))
    return [dict(r) for r in cur.fetchall()]


def bairro_da_cidade(cur, id_cidade: int, nome: str, origem: str) -> int | None:
    """O id do bairro com este nome na cidade — cria (com a origem dita) quando ainda não existe."""
    nome = " ".join((nome or "").split())[:100]
    if not nome:
        return None
    cur.execute("SELECT id FROM bairros WHERE id_cidade = %s AND busca_norm(nome) = busca_norm(%s)",
                (id_cidade, nome))
    r = cur.fetchone()
    if r:
        return r["id"]
    cur.execute("""INSERT INTO bairros (id_cidade, nome, origem) VALUES (%s, %s, %s)
                   ON CONFLICT (id_cidade, busca_norm(nome)) DO UPDATE SET nome = bairros.nome RETURNING id""",
                (id_cidade, nome[:1].upper() + nome[1:], origem))
    return cur.fetchone()["id"]


# ---------------------------------------------------------------- a tabela da loja

def produtos_de_entrega(cur) -> list[dict]:
    cur.execute("""SELECT id, codigo, nome FROM produtos WHERE taxa_entrega AND ativo ORDER BY nome""")
    return [dict(r) for r in cur.fetchall()]


def tabela(cur, id_produto: int, id_unidade: int) -> list[dict]:
    """As cidades atendidas desta loja por este produto, com o valor padrão e os bairros de valor próprio."""
    cur.execute(
        """SELECT ec.id, ec.id_cidade, ci.nome, ci.uf, ec.valor
             FROM entrega_cidades ec JOIN cidades ci ON ci.id = ec.id_cidade
            WHERE ec.id_produto = %s AND ec.id_unidade = %s ORDER BY ci.nome""",
        (id_produto, id_unidade))
    cidades = [dict(r) | {"valor": _num(r["valor"]), "bairros": []} for r in cur.fetchall()]
    if cidades:
        cur.execute(
            """SELECT eb.id_entrega_cidade, eb.id_bairro, b.nome, eb.valor
                 FROM entrega_bairros eb JOIN bairros b ON b.id = eb.id_bairro
                WHERE eb.id_entrega_cidade = ANY(%s) ORDER BY busca_norm(b.nome)""",
            ([c["id"] for c in cidades],))
        por = defaultdict(list)
        for r in cur.fetchall():
            por[r["id_entrega_cidade"]].append({"id_bairro": r["id_bairro"], "nome": r["nome"],
                                                "valor": _num(r["valor"])})
        for c in cidades:
            c["bairros"] = por[c["id"]]
    for c in cidades:
        c.pop("id", None)
    return cidades


def salvar_tabela(cur, id_produto: int, id_unidade: int, cidades: list[dict]) -> list[dict]:
    """Troca a tabela inteira desta loja (o que não veio sai). Bairro digitado que não existe nasce com origem CASA."""
    cur.execute("SELECT taxa_entrega, tipo FROM produtos WHERE id = %s", (id_produto,))
    p = cur.fetchone()
    if not p:
        raise HTTPException(status_code=404, detail="Produto não encontrado")
    if not p["taxa_entrega"]:
        raise HTTPException(status_code=409, detail="Marque o produto como “Taxa de entrega” antes de montar a tabela.")
    vistos = set()
    for c in cidades:
        if c["id_cidade"] in vistos:
            raise HTTPException(status_code=422, detail="Uma cidade apareceu duas vezes na tabela.")
        vistos.add(c["id_cidade"])
        if not cidade(cur, c["id_cidade"]):
            raise HTTPException(status_code=422, detail="Cidade fora da lista oficial.")
    cur.execute("DELETE FROM entrega_cidades WHERE id_produto = %s AND id_unidade = %s", (id_produto, id_unidade))
    for c in cidades:
        cur.execute("""INSERT INTO entrega_cidades (id_produto, id_unidade, id_cidade, valor)
                       VALUES (%s, %s, %s, %s) RETURNING id""",
                    (id_produto, id_unidade, c["id_cidade"], _dec(c["valor"])))
        id_ec = cur.fetchone()["id"]
        feitos = set()
        for b in c.get("bairros") or []:
            id_b = b.get("id_bairro")
            if id_b:
                cur.execute("SELECT id FROM bairros WHERE id = %s AND id_cidade = %s", (id_b, c["id_cidade"]))
                if not cur.fetchone():
                    raise HTTPException(status_code=422, detail="Bairro de outra cidade na tabela.")
            else:
                id_b = bairro_da_cidade(cur, c["id_cidade"], b.get("nome") or "", "CASA")
            if not id_b or id_b in feitos:
                continue
            feitos.add(id_b)
            cur.execute("""INSERT INTO entrega_bairros (id_entrega_cidade, id_bairro, valor) VALUES (%s, %s, %s)""",
                        (id_ec, id_b, _dec(b["valor"])))
    return tabela(cur, id_produto, id_unidade)


# ---------------------------------------------------------------- a tabela por partes (o conector e o "em grupo")
#
# 🔑 Pedido do dono (07/12/2026): "se tiver muitos bairros isto fica demorado. Pode ter algo de selecionar vários
# bairros e adicionar o valor para todo este grupo. Liberar isto para o cadastro de produtos no MCP." Trocar a tabela
# INTEIRA pelo conector é arriscado (um bairro esquecido some); estas mexem só no que foi dito.

def _conferir_produto(cur, id_produto: int) -> None:
    cur.execute("SELECT taxa_entrega FROM produtos WHERE id = %s", (id_produto,))
    p = cur.fetchone()
    if not p:
        raise HTTPException(status_code=404, detail="Produto não encontrado")
    if not p["taxa_entrega"]:
        raise HTTPException(status_code=409, detail="Marque o produto como “Taxa de entrega” antes de montar a tabela.")


def _cidade_da_tabela(cur, id_produto: int, id_unidade: int, id_cidade: int) -> int:
    cur.execute("SELECT id FROM entrega_cidades WHERE id_produto = %s AND id_unidade = %s AND id_cidade = %s",
                (id_produto, id_unidade, id_cidade))
    r = cur.fetchone()
    if not r:
        raise HTTPException(status_code=404,
                            detail="Esta cidade não está na tabela desta loja. Acrescente a cidade (com o valor padrão) antes.")
    return r["id"]


def definir_cidade(cur, id_produto: int, id_unidade: int, id_cidade: int, valor) -> list[dict]:
    """Acrescenta a cidade à tabela da loja, ou troca o valor padrão dela. Os bairros dela ficam."""
    _conferir_produto(cur, id_produto)
    if not cidade(cur, id_cidade):
        raise HTTPException(status_code=422, detail="Cidade fora da lista oficial.")
    cur.execute("""INSERT INTO entrega_cidades (id_produto, id_unidade, id_cidade, valor) VALUES (%s, %s, %s, %s)
                   ON CONFLICT (id_produto, id_unidade, id_cidade) DO UPDATE SET valor = EXCLUDED.valor""",
                (id_produto, id_unidade, id_cidade, _dec(valor)))
    return tabela(cur, id_produto, id_unidade)


def tirar_cidade(cur, id_produto: int, id_unidade: int, id_cidade: int) -> list[dict]:
    """Tira a cidade (e os bairros dela) da tabela da loja: ela deixa de receber entrega."""
    _conferir_produto(cur, id_produto)
    _cidade_da_tabela(cur, id_produto, id_unidade, id_cidade)
    cur.execute("DELETE FROM entrega_cidades WHERE id_produto = %s AND id_unidade = %s AND id_cidade = %s",
                (id_produto, id_unidade, id_cidade))
    return tabela(cur, id_produto, id_unidade)


def definir_bairros(cur, id_produto: int, id_unidade: int, id_cidade: int, valor, ids: list[int],
                    nomes: list[str]) -> dict:
    """O MESMO valor para um grupo de bairros da cidade (os da lista pelo id; nome novo vira bairro CASA).
    Bairro que já tinha valor próprio fica com o novo. Devolve a tabela e quantos foram gravados."""
    _conferir_produto(cur, id_produto)
    id_ec = _cidade_da_tabela(cur, id_produto, id_unidade, id_cidade)
    alvos = set()
    if ids:
        cur.execute("SELECT id FROM bairros WHERE id = ANY(%s) AND id_cidade = %s", (list(ids), id_cidade))
        achados = {r["id"] for r in cur.fetchall()}
        de_fora = set(ids) - achados
        if de_fora:
            raise HTTPException(status_code=422, detail=f"{len(de_fora)} bairro(s) não são desta cidade.")
        alvos |= achados
    for n in nomes or []:
        b = bairro_da_cidade(cur, id_cidade, n, "CASA")
        if b:
            alvos.add(b)
    if not alvos:
        raise HTTPException(status_code=422, detail="Diga ao menos um bairro.")
    for b in alvos:
        cur.execute("""INSERT INTO entrega_bairros (id_entrega_cidade, id_bairro, valor) VALUES (%s, %s, %s)
                       ON CONFLICT (id_entrega_cidade, id_bairro) DO UPDATE SET valor = EXCLUDED.valor""",
                    (id_ec, b, _dec(valor)))
    return {"gravados": len(alvos), "cidades": tabela(cur, id_produto, id_unidade)}


def tirar_bairros(cur, id_produto: int, id_unidade: int, id_cidade: int, ids: list[int]) -> dict:
    """Tira o valor próprio destes bairros: eles voltam a pagar o padrão da cidade."""
    _conferir_produto(cur, id_produto)
    id_ec = _cidade_da_tabela(cur, id_produto, id_unidade, id_cidade)
    cur.execute("DELETE FROM entrega_bairros WHERE id_entrega_cidade = %s AND id_bairro = ANY(%s)",
                (id_ec, list(ids)))
    return {"tirados": cur.rowcount, "cidades": tabela(cur, id_produto, id_unidade)}


# ---------------------------------------------------------------- o cálculo

def por_endereco(cur, cfg: dict, id_unidade: int) -> bool:
    """O catálogo calcula a taxa pela tabela? Só com o produto apontado e alguma cidade nesta loja."""
    if not cfg.get("id_produto_entrega"):
        return False
    cur.execute("SELECT 1 FROM entrega_cidades WHERE id_produto = %s AND id_unidade = %s LIMIT 1",
                (cfg["id_produto_entrega"], id_unidade))
    return bool(cur.fetchone())


def regras_publicas(cur, cfg: dict, id_unidade: int) -> dict:
    """O que o site precisa para a prévia: as cidades atendidas (com os bairros e valores) e a entrega grátis."""
    gratis = _num(cfg.get("entrega_gratis_acima")) if cfg.get("entrega_gratis_acima") is not None else None
    if not por_endereco(cur, cfg, id_unidade):
        return {"por_endereco": False, "gratis_acima": gratis, "cidades": []}
    return {"por_endereco": True, "gratis_acima": gratis,
            "cidades": tabela(cur, cfg["id_produto_entrega"], id_unidade)}


def calcular(cur, cfg: dict, id_unidade: int, subtotal: Decimal, id_cidade: int | None,
             id_bairro: int | None) -> dict:
    """A taxa deste endereço. Cidade fora da tabela: 400 dizendo onde a casa entrega.

    Sem a tabela (catálogo sem produto de entrega), vale a taxa fixa de antes. A entrega grátis vale nos dois casos.
    """
    gratis_acima = cfg.get("entrega_gratis_acima")
    if not por_endereco(cur, cfg, id_unidade):
        taxa = _dec(cfg.get("taxa_entrega"))
    else:
        cur.execute("""SELECT ec.id, ec.valor FROM entrega_cidades ec
                        WHERE ec.id_produto = %s AND ec.id_unidade = %s AND ec.id_cidade = %s""",
                    (cfg["id_produto_entrega"], id_unidade, id_cidade))
        ec = cur.fetchone()
        if not ec:
            cur.execute("""SELECT ci.nome FROM entrega_cidades ec JOIN cidades ci ON ci.id = ec.id_cidade
                            WHERE ec.id_produto = %s AND ec.id_unidade = %s ORDER BY ci.nome""",
                        (cfg["id_produto_entrega"], id_unidade))
            nomes = [r["nome"] for r in cur.fetchall()]
            lista = ", ".join(nomes[:-1]) + (" e " if len(nomes) > 1 else "") + nomes[-1]
            raise HTTPException(status_code=400, detail=f"Não entregamos nesta cidade. Entregamos em {lista}.")
        taxa = _dec(ec["valor"])
        if id_bairro:
            cur.execute("SELECT valor FROM entrega_bairros WHERE id_entrega_cidade = %s AND id_bairro = %s",
                        (ec["id"], id_bairro))
            b = cur.fetchone()
            if b:
                taxa = _dec(b["valor"])
    gratis = gratis_acima is not None and subtotal >= _dec(gratis_acima) and taxa > 0
    return {"taxa": Decimal(0) if gratis else taxa, "gratis": gratis, "taxa_cheia": taxa}


# ---------------------------------------------------------------- o CEP (ViaCEP)

_CACHE_CEP: dict[str, tuple[float, dict | None]] = {}
_BATIDAS: dict[str, deque] = defaultdict(deque)
CEP_POR_MINUTO = 30


def _freio(origem: str | None) -> None:
    agora = time.monotonic()
    fila = _BATIDAS[origem or "?"]
    while fila and agora - fila[0] > 60:
        fila.popleft()
    if len(fila) >= CEP_POR_MINUTO:
        raise HTTPException(status_code=429, detail="Muitas consultas de CEP. Tente de novo em instantes.")
    fila.append(agora)


def _viacep(cep: str) -> dict | None:
    """A consulta de verdade. ⚠️ Só o CEP sai do servidor. Falha de rede = None (o app oferece digitar à mão)."""
    req = urllib.request.Request(f"https://viacep.com.br/ws/{cep}/json/", headers={"User-Agent": "botane-entrega"})
    try:
        with urllib.request.urlopen(req, timeout=6) as r:
            d = json.loads(r.read() or b"{}")
    except Exception:  # noqa: BLE001 — rede ou serviço fora: o app cai no endereço digitado
        return None
    return None if d.get("erro") else d


# Troca para os testes (sem rede).
consulta_de_cep = _viacep


def consultar_cep(cur, cep: str, origem: str | None = None) -> dict:
    """O endereço do CEP, já ligado à cidade e ao bairro da lista. 404 se o CEP não existe; 503 se o ViaCEP não responde."""
    digitos = re.sub(r"\D", "", cep or "")
    if len(digitos) != 8:
        raise HTTPException(status_code=422, detail="O CEP tem 8 números.")
    if origem is not None:
        _freio(origem)
    guardado = _CACHE_CEP.get(digitos)
    if guardado and time.monotonic() - guardado[0] < 86400:
        d = guardado[1]
    else:
        d = consulta_de_cep(digitos)
        if d is None and not guardado:
            raise HTTPException(status_code=503,
                                detail="Não conseguimos consultar o CEP agora. Escolha a cidade e o bairro à mão.")
        _CACHE_CEP[digitos] = (time.monotonic(), d)
    if not d:
        raise HTTPException(status_code=404, detail="CEP não encontrado. Confira os números.")
    ci = cidade(cur, int(d["ibge"])) if str(d.get("ibge") or "").isdigit() else None
    ci = ci or cidade_pelo_nome(cur, d.get("localidade"))
    if not ci:
        raise HTTPException(status_code=404, detail="A cidade deste CEP não está na lista. Escolha à mão.")
    id_bairro = bairro_da_cidade(cur, ci["id"], d.get("bairro") or "", "CEP") if d.get("bairro") else None
    return {"cep": digitos, "logradouro": (d.get("logradouro") or "").strip() or None,
            "bairro": (d.get("bairro") or "").strip() or None, "id_bairro": id_bairro,
            "id_cidade": ci["id"], "cidade": ci["nome"], "uf": ci["uf"]}


# ---------------------------------------------------------------- os endereços do cliente

def _mascarado(e: dict) -> dict:
    """Como o APP vê um endereço guardado: sem o número e o complemento (o telefone sozinho abre esta lista)."""
    return {"id": e["id"], "apelido": e["apelido"], "logradouro": e["logradouro"], "numero": "•••",
            "bairro": e["bairro"], "id_bairro": e["id_bairro"], "id_cidade": e["id_cidade"],
            "cidade": e["cidade"], "uf": e["uf"]}


def _do_cliente(cur, id_cliente: int, id_endereco: int | None = None) -> list[dict]:
    cur.execute(
        """SELECT e.*, ci.nome AS cidade, ci.uf FROM cliente_enderecos e JOIN cidades ci ON ci.id = e.id_cidade
            WHERE e.id_cliente = %s AND e.ativo AND (%s::int IS NULL OR e.id = %s)
            ORDER BY e.usado_em DESC NULLS LAST, e.id DESC""",
        (id_cliente, id_endereco, id_endereco))
    return [dict(r) for r in cur.fetchall()]


def meus_enderecos(cur, id_cliente: int) -> list[dict]:
    return [_mascarado(e) for e in _do_cliente(cur, id_cliente)]


def endereco_do_cliente(cur, id_cliente: int, id_endereco: int) -> dict:
    e = _do_cliente(cur, id_cliente, id_endereco)
    if not e:
        raise HTTPException(status_code=404, detail="Endereço não encontrado.")
    return e[0]


def montar_endereco(cur, dados: dict, origem: str | None = None) -> dict:
    """O endereço completo a partir do que o app mandou. Com CEP, rua/bairro/cidade vêm da CONSULTA (travados)."""
    numero = (dados.get("numero") or "").strip()[:20]
    if not numero:
        raise HTTPException(status_code=422, detail="Informe o número (ou “s/n”).")
    if dados.get("cep"):
        c = consultar_cep(cur, dados["cep"], origem)
        logradouro = c["logradouro"] or (dados.get("logradouro") or "").strip()  # CEP geral da cidade: sem rua
        id_bairro, bairro = c["id_bairro"], c["bairro"]
        if not id_bairro and dados.get("id_bairro"):
            id_bairro = dados["id_bairro"]
        if not id_bairro and dados.get("bairro"):
            id_bairro = bairro_da_cidade(cur, c["id_cidade"], dados["bairro"], "CEP")
        id_cidade, cep = c["id_cidade"], c["cep"]
    else:
        id_cidade = dados.get("id_cidade")
        if not id_cidade or not cidade(cur, id_cidade):
            raise HTTPException(status_code=422, detail="Escolha a cidade.")
        logradouro = (dados.get("logradouro") or "").strip()
        id_bairro = dados.get("id_bairro")
        if not id_bairro and dados.get("bairro"):
            id_bairro = bairro_da_cidade(cur, id_cidade, dados["bairro"], "CEP")
        cep = None
    if not logradouro:
        raise HTTPException(status_code=422, detail="Informe a rua.")
    if id_bairro:
        cur.execute("SELECT nome FROM bairros WHERE id = %s AND id_cidade = %s", (id_bairro, id_cidade))
        r = cur.fetchone()
        if not r:
            raise HTTPException(status_code=422, detail="Bairro de outra cidade.")
        bairro = r["nome"]
    else:
        bairro = None
    ci = cidade(cur, id_cidade)
    return {"cep": cep, "logradouro": logradouro[:150], "numero": numero,
            "complemento": (dados.get("complemento") or "").strip()[:80] or None,
            "referencia": (dados.get("referencia") or "").strip()[:150] or None,
            "apelido": (dados.get("apelido") or "").strip()[:40] or None,
            "id_bairro": id_bairro, "bairro": bairro, "id_cidade": id_cidade, "cidade": ci["nome"], "uf": ci["uf"]}


def guardar_endereco(cur, id_cliente: int, e: dict) -> int:
    cur.execute("SELECT count(*) AS n FROM cliente_enderecos WHERE id_cliente = %s AND ativo", (id_cliente,))
    if cur.fetchone()["n"] >= ENDERECOS_POR_CLIENTE:
        raise HTTPException(status_code=409,
                            detail=f"Já há {ENDERECOS_POR_CLIENTE} endereços guardados. Tire um antes de pôr outro.")
    cur.execute(
        """INSERT INTO cliente_enderecos (id_cliente, apelido, cep, logradouro, numero, complemento, referencia,
                                          id_bairro, bairro, id_cidade)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
        (id_cliente, e["apelido"], e["cep"], e["logradouro"], e["numero"], e["complemento"], e["referencia"],
         e["id_bairro"], e["bairro"], e["id_cidade"]))
    return cur.fetchone()["id"]


def remover_endereco(cur, id_cliente: int, id_endereco: int) -> None:
    """Some da lista do app; o pedido antigo continua com o texto do endereço que foi usado."""
    cur.execute("UPDATE cliente_enderecos SET ativo = false WHERE id = %s AND id_cliente = %s AND ativo",
                (id_endereco, id_cliente))
    if not cur.rowcount:
        raise HTTPException(status_code=404, detail="Endereço não encontrado.")


def texto_do_endereco(e: dict) -> str:
    """O endereço por extenso, como a casa lê no pedido."""
    linha = f"{e['logradouro']}, {e['numero']}" + (f", {e['complemento']}" if e.get("complemento") else "")
    lugar = " — ".join(x for x in (e.get("bairro"), f"{e['cidade']}/{e['uf']}") if x)
    cep = f" · CEP {e['cep'][:5]}-{e['cep'][5:]}" if e.get("cep") else ""
    ref = f" · Ref.: {e['referencia']}" if e.get("referencia") else ""
    return f"{linha} — {lugar}{cep}{ref}"[:300]
