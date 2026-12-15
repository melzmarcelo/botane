"""Perfil tributário (migração 226, 15/12/2026, pedido do dono: "cria o perfil tributário puxado do PDV").

🔑 A tabela de preço do PDV (`tabelapreco/get/{filial}`) traz, em cada produto, os códigos que decidem a nota:
CFOP, CSOSN, CST, ICMS, PIS/COFINS, código de serviço e o objeto da reforma tributária (IBS/CBS). A casa usa
poucas combinações deles. Cada combinação vira um PERFIL, e o produto aponta para o seu (`produtos.id_perfil_tributario`).

- **Montar** lê o ESPELHO (menu PDV ▸ Preço e impostos, já puxado), não o PDV: nada é chamado lá. As duas lojas
  entram; se o mesmo produto tiver combinações diferentes em cada uma, vale a da matriz (a de menor id) e o caso é
  contado em `conflitos`.
- Perfil é achado pela ASSINATURA (a combinação normalizada): montar de novo não duplica, e o NOME que alguém deu
  ao perfil fica.
- Montar SOBRESCREVE o vínculo do produto que o PDV conhece (o PDV manda, como nas Categorias do PDV); produto sem
  código do PDV não muda. Combinação toda vazia não vira perfil.
- O que vem por produto e não é do perfil (NCM, CEST, origem, % IBPT) fica no produto/no PDV.
"""
from __future__ import annotations

import json

from psycopg2.extras import Json

from services.pdv import vinculo

# campo do perfil → chave na linha da tabela de preço do PDV
CAMPOS = {"cfop": "codCFOP", "csosn": "codCSOSN", "cst": "codCST", "icms": "codICMS_ISS",
          "pis_cofins": "codPisCofins", "servico": "codServico"}
# tabela de apoio do PDV (no espelho) que dá o nome de cada código
APOIO = {"cfop": "cfop", "csosn": "csosn", "cst": "cst", "icms": "icms", "pis_cofins": "piscofins"}
ROTULO = {"cfop": "CFOP", "csosn": "CSOSN", "cst": "CST", "icms": "ICMS", "pis_cofins": "PIS/COFINS",
          "servico": "Serviço"}


def _texto(v) -> str | None:
    if v is None:
        return None
    t = str(v).strip()
    return t or None


def combinacao(dados: dict) -> dict | None:
    """Os campos do perfil numa linha da tabela de preço; None se vier tudo vazio."""
    c = {k: _texto(dados.get(ch)) for k, ch in CAMPOS.items()}
    reforma = dados.get("reformaTributaria")
    c["reforma"] = reforma if isinstance(reforma, dict) and any(_texto(v) for v in reforma.values()) else None
    if not any(c.values()):
        return None
    return c


def assinatura(c: dict) -> str:
    return json.dumps(c, sort_keys=True, ensure_ascii=False, default=str)


def nome_padrao(c: dict) -> str:
    partes = [f"{ROTULO[k]} {c[k]}" for k in ("cfop", "csosn", "cst", "pis_cofins") if c.get(k)]
    return (" · ".join(partes) or "Sem códigos")[:120]


def montar(cur) -> dict:
    """Cria os perfis a partir do espelho da tabela de preço e vincula os produtos."""
    cur.execute("""SELECT codigo, id_unidade, dados FROM pdv_espelho
                    WHERE recurso = 'tabelapreco' ORDER BY id_unidade, codigo""")
    linhas = cur.fetchall()
    if not linhas:
        return {"perfis": 0, "novos": 0, "vinculados": 0, "mudaram": 0, "conflitos": 0, "sem_vinculo": 0,
                "message": "Puxe antes Preço e impostos (menu PDV) — o perfil é montado a partir dela."}
    mapa = vinculo.de_para(cur)
    por_produto: dict[int, str] = {}
    combos: dict[str, dict] = {}
    conflitos = sem_vinculo = 0
    for l in linhas:
        c = combinacao(l["dados"])
        if not c:
            continue
        a = assinatura(c)
        combos[a] = c
        idp = mapa.get(l["codigo"].split("#")[0])
        if not idp:
            sem_vinculo += 1
            continue
        if idp in por_produto:
            if por_produto[idp] != a:
                conflitos += 1
            continue
        por_produto[idp] = a
    novos = 0
    ids: dict[str, int] = {}
    for a, c in combos.items():
        cur.execute("SELECT id FROM perfis_tributarios WHERE assinatura = %s", (a,))
        achado = cur.fetchone()
        if achado:
            cur.execute("UPDATE perfis_tributarios SET puxado_em = now(), ativo = true WHERE id = %s",
                        (achado["id"],))
            ids[a] = achado["id"]
            continue
        cur.execute(
            """INSERT INTO perfis_tributarios (nome, cfop, csosn, cst, icms, pis_cofins, servico, reforma,
                                               assinatura, puxado_em)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, now()) RETURNING id""",
            (nome_padrao(c), c["cfop"], c["csosn"], c["cst"], c["icms"], c["pis_cofins"], c["servico"],
             Json(c["reforma"]) if c["reforma"] is not None else None, a))
        ids[a] = cur.fetchone()["id"]
        novos += 1
    mudaram = 0
    for idp, a in por_produto.items():
        cur.execute("""UPDATE produtos SET id_perfil_tributario = %s
                        WHERE id = %s AND id_perfil_tributario IS DISTINCT FROM %s""", (ids[a], idp, ids[a]))
        mudaram += cur.rowcount
    msg = (f"{len(combos)} {'perfil' if len(combos) == 1 else 'perfis'} ({novos} {'novo' if novos == 1 else 'novos'}); "
           f"{len(por_produto)} produtos vinculados, {mudaram} mudaram.")
    if conflitos:
        msg += f" {conflitos} produto(s) com impostos diferentes entre as lojas: valeu a matriz."
    return {"perfis": len(combos), "novos": novos, "vinculados": len(por_produto), "mudaram": mudaram,
            "conflitos": conflitos, "sem_vinculo": sem_vinculo, "message": msg}


def _nomes_dos_codigos(cur) -> dict[str, dict[str, str]]:
    cur.execute("""SELECT recurso, codigo, nome FROM pdv_espelho
                    WHERE recurso IN ('cfop','csosn','cst','icms','piscofins') AND id_unidade = 0""")
    nomes: dict[str, dict[str, str]] = {}
    for r in cur.fetchall():
        nomes.setdefault(r["recurso"], {})[r["codigo"]] = r["nome"]
    return nomes


def listar(cur) -> list[dict]:
    cur.execute("""
        SELECT t.id, t.nome, t.cfop, t.csosn, t.cst, t.icms, t.pis_cofins, t.servico, t.reforma, t.ativo,
               t.puxado_em,
               (SELECT count(*) FROM produtos p WHERE p.id_perfil_tributario = t.id) AS produtos,
               (SELECT count(*) FROM produtos p WHERE p.id_perfil_tributario = t.id AND p.ativo) AS produtos_ativos
          FROM perfis_tributarios t
         ORDER BY t.ativo DESC, produtos DESC, t.nome""")
    linhas = cur.fetchall()
    nomes = _nomes_dos_codigos(cur)
    saida = []
    for r in linhas:
        r = dict(r)
        r["descricoes"] = {k: nomes.get(APOIO[k], {}).get(r[k]) for k in APOIO if r.get(k)}
        saida.append(r)
    return saida


def resumo(cur) -> dict:
    cur.execute("""SELECT (SELECT count(*) FROM perfis_tributarios) AS perfis,
                          (SELECT max(puxado_em) FROM perfis_tributarios) AS puxado_em,
                          (SELECT count(*) FROM produtos WHERE id_perfil_tributario IS NOT NULL) AS com_perfil,
                          (SELECT count(*) FROM produtos WHERE id_perfil_tributario IS NULL AND ativo
                              AND codigo_pdv IS NOT NULL) AS sem_perfil,
                          (SELECT max(puxado_em) FROM pdv_espelho_puxadas WHERE recurso = 'tabelapreco')
                              AS tabela_puxada_em""")
    return dict(cur.fetchone())


def renomear(cur, id_perfil: int, nome: str) -> dict:
    cur.execute("UPDATE perfis_tributarios SET nome = %s, atualizado_em = now() WHERE id = %s RETURNING id",
                (nome.strip()[:120], id_perfil))
    if not cur.fetchone():
        raise LookupError("Perfil tributário não encontrado.")
    return {"id": id_perfil, "message": "Nome do perfil gravado."}
