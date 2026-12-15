"""Modificadores do PDV ↔ adicionais do produto (migração 229, 15/12/2026, pedido do dono).

🔑 Os dois sistemas tinham a mesma coisa em dois cadastros mantidos à mão: o PDV com 9 grupos de modificadores em
318 produtos (observações como "bem quente" e adicionais com preço), o Botané com os adicionais do produto (mesa,
site, pedidos). Aqui:
- **comparar**: por produto, o que está só no PDV, o que está ligado e igual, o que está ligado e diferente;
- **importar**: cria no Botané os grupos que faltam, ligados pelo código do PDV (`codigo_pdv`), e LIGA (sem mudar o
  conteúdo) o grupo que já existia aqui com o mesmo nome.

⚠️ **O importado nasce `so_pdv`** — o cliente não o vê no site nem na mesa. Importar 180 produtos com "MODIFICA
VITRINE" não pode mudar o cardápio do cliente sem ninguém decidir; quem quiser oferecer tira a marca no produto.
⚠️ Lê o ESPELHO já puxado (Modificadores, da loja do seletor) — nada é chamado no PDV.
⚠️ O que já está ligado e mudou lá NÃO é sobrescrito aqui: aparece como diferente, para alguém decidir.
"""
from __future__ import annotations

from services.pdv import vinculo

LIMITE_GRUPOS = 15
LIMITE_OPCOES = 40


def _do_espelho(cur, id_unidade: int) -> dict[str, list[dict]]:
    """Os grupos do PDV por código de produto: {cod_produto: [grupo{codigo, nome, min, max, observacao, opcoes}]}."""
    cur.execute("SELECT dados FROM pdv_espelho WHERE recurso = 'modificadores' AND id_unidade = %s", (id_unidade,))
    por_produto: dict[str, dict[str, dict]] = {}
    for r in cur.fetchall():
        d = r["dados"] or {}
        prod, grp = str(d.get("codproduto") or ""), str(d.get("codGrupo") or "")
        if not prod or not grp:
            continue
        g = por_produto.setdefault(prod, {}).setdefault(grp, {
            "codigo": grp, "nome": (d.get("descricaoGrupo") or "").strip() or f"Grupo {grp}",
            "minimo": int(d.get("qtdMinima") or 0), "maximo": int(d.get("qtdMaxima") or 0),
            "observacao": d.get("classificacaoGrupo") == "O", "ordem": int(d.get("ordemGrupo") or 0),
            "opcoes": []})
        g["opcoes"].append({"codigo": str(d.get("codmodificador") or ""),
                            "nome": (d.get("descricaoModificador") or "").strip(),
                            "preco": float(d.get("preco") or 0), "ativo": bool(d.get("ativo", True)),
                            "ordem": int(d.get("ordemModificador") or 0)})
    saida = {}
    for prod, grupos in por_produto.items():
        lista = sorted(grupos.values(), key=lambda g: (g["ordem"], g["nome"]))
        for g in lista:
            g["opcoes"].sort(key=lambda o: (o["ordem"], o["nome"]))
        saida[prod] = lista
    return saida


def _do_botane(cur, ids: list[int]) -> dict[int, list[dict]]:
    if not ids:
        return {}
    cur.execute("""
        SELECT g.id, g.id_produto, g.nome, g.minimo, g.maximo, g.so_pdv, g.observacao, g.codigo_pdv, g.ordem,
               coalesce(json_agg(json_build_object('nome', o.nome, 'preco', o.preco, 'ativo', o.ativo,
                                                   'codigo_pdv', o.codigo_pdv) ORDER BY o.ordem, o.id)
                        FILTER (WHERE o.id IS NOT NULL), '[]') AS opcoes
          FROM produto_adicionais_grupos g
          LEFT JOIN produto_adicionais_opcoes o ON o.id_grupo = g.id
         WHERE g.id_produto = ANY(%s)
         GROUP BY g.id ORDER BY g.ordem, g.id""", (ids,))
    saida: dict[int, list[dict]] = {}
    for r in cur.fetchall():
        saida.setdefault(r["id_produto"], []).append(dict(r))
    return saida


def _difere(pdv: dict, nosso: dict) -> list[str]:
    """O que mudou entre o grupo do PDV e o ligado aqui (nome, faixa, opções e preços)."""
    dif = []
    if pdv["nome"].upper() != (nosso["nome"] or "").upper():
        dif.append(f"nome: {nosso['nome']} × {pdv['nome']}")
    no_pdv = {o["nome"].upper(): o for o in pdv["opcoes"] if o["ativo"]}
    aqui = {(o["nome"] or "").upper(): o for o in nosso["opcoes"] if o.get("ativo", True)}
    faltam = sorted(set(no_pdv) - set(aqui))
    sobram = sorted(set(aqui) - set(no_pdv))
    if faltam:
        dif.append("só no PDV: " + ", ".join(no_pdv[k]["nome"] for k in faltam[:5]) + ("…" if len(faltam) > 5 else ""))
    if sobram:
        dif.append("só aqui: " + ", ".join(aqui[k]["nome"] for k in sobram[:5]) + ("…" if len(sobram) > 5 else ""))
    for k in set(no_pdv) & set(aqui):
        p_la, p_aqui = no_pdv[k]["preco"] or 0, float(aqui[k]["preco"] or 0)
        if abs(p_la - p_aqui) > 0.004:
            dif.append(f"preço de {no_pdv[k]['nome']}: R$ {p_aqui:.2f} × R$ {p_la:.2f}".replace(".", ","))
    return dif


def comparar(cur, id_unidade: int) -> dict:
    pdv = _do_espelho(cur, id_unidade)
    mapa = vinculo.de_para(cur)
    ids = sorted({mapa[c] for c in pdv if c in mapa})
    nossos = _do_botane(cur, ids)
    cur.execute("SELECT id, nome, ativo FROM produtos WHERE id = ANY(%s)", (ids,))
    nomes = {r["id"]: r for r in cur.fetchall()}
    cur.execute("SELECT codigo, nome FROM pdv_espelho WHERE recurso = 'produtos' AND id_unidade = 0")
    nomes_pdv = {r["codigo"]: r["nome"] for r in cur.fetchall()}

    produtos, sem_vinculo = [], []
    resumo = {"produtos_pdv": len(pdv), "sem_vinculo": 0, "iguais": 0, "faltando": 0, "diferentes": 0,
              "grupos_a_criar": 0, "grupos_a_ligar": 0}
    for cod, grupos in pdv.items():
        idp = mapa.get(cod)
        if not idp:
            sem_vinculo.append({"codigo_pdv": cod, "nome": nomes_pdv.get(cod) or cod,
                                "grupos": [g["nome"] for g in grupos]})
            continue
        aqui = nossos.get(idp, [])
        por_cod = {g["codigo_pdv"]: g for g in aqui if g["codigo_pdv"]}
        por_nome = {(g["nome"] or "").upper(): g for g in aqui if not g["codigo_pdv"]}
        linhas = []
        for g in grupos:
            ligado = por_cod.get(g["codigo"])
            if ligado:
                dif = _difere(g, ligado)
                linhas.append({"grupo": g["nome"], "situacao": "diferente" if dif else "igual", "diferencas": dif,
                               "observacao": g["observacao"], "opcoes": len(g["opcoes"])})
            elif g["nome"].upper() in por_nome:
                linhas.append({"grupo": g["nome"], "situacao": "ligar", "diferencas": _difere(g, por_nome[g["nome"].upper()]),
                               "observacao": g["observacao"], "opcoes": len(g["opcoes"])})
                resumo["grupos_a_ligar"] += 1
            else:
                linhas.append({"grupo": g["nome"], "situacao": "criar", "diferencas": [],
                               "observacao": g["observacao"], "opcoes": len(g["opcoes"])})
                resumo["grupos_a_criar"] += 1
        so_aqui = [g["nome"] for g in aqui if not g["codigo_pdv"] and (g["nome"] or "").upper()
                   not in {x["nome"].upper() for x in grupos}]
        sit = {x["situacao"] for x in linhas}
        estado = ("faltando" if sit & {"criar", "ligar"} else "diferente" if "diferente" in sit else "igual")
        resumo[{"faltando": "faltando", "diferente": "diferentes", "igual": "iguais"}[estado]] += 1
        p = nomes.get(idp) or {}
        produtos.append({"id_produto": idp, "codigo_pdv": cod, "nome": p.get("nome") or nomes_pdv.get(cod),
                         "ativo": p.get("ativo"), "estado": estado, "grupos": linhas, "so_no_botane": so_aqui})
    resumo["sem_vinculo"] = len(sem_vinculo)
    ordem = {"faltando": 0, "diferente": 1, "igual": 2}
    produtos.sort(key=lambda p: (ordem[p["estado"]], (p["nome"] or "").upper()))
    cur.execute("SELECT max(puxado_em) AS em FROM pdv_espelho_puxadas WHERE recurso = 'modificadores' "
                "AND id_unidade = %s AND erro IS NULL", (id_unidade,))
    r = cur.fetchone()
    return {"resumo": resumo, "produtos": produtos, "sem_vinculo": sem_vinculo,
            "puxado_em": r["em"] if r else None}


def importar(cur, id_unidade: int, gravar: bool) -> dict:
    """Cria os grupos que faltam (só no PDV) e liga os de mesmo nome. `gravar=False` é a prévia: conta e não grava."""
    pdv = _do_espelho(cur, id_unidade)
    mapa = vinculo.de_para(cur)
    ids = sorted({mapa[c] for c in pdv if c in mapa})
    nossos = _do_botane(cur, ids)
    criados = ligados = produtos = 0
    pulados: list[str] = []
    for cod, grupos in pdv.items():
        idp = mapa.get(cod)
        if not idp:
            continue
        aqui = nossos.get(idp, [])
        ja = {g["codigo_pdv"] for g in aqui if g["codigo_pdv"]}
        por_nome = {(g["nome"] or "").upper(): g for g in aqui if not g["codigo_pdv"]}
        ordem = max([g["ordem"] for g in aqui] + [-1]) + 1
        total = len(aqui)
        mexeu = False
        for g in grupos:
            if g["codigo"] in ja:
                continue
            existente = por_nome.get(g["nome"].upper())
            if existente:
                ligados += 1
                mexeu = True
                if gravar:
                    cur.execute("UPDATE produto_adicionais_grupos SET codigo_pdv = %s, observacao = %s WHERE id = %s",
                                (g["codigo"], g["observacao"], existente["id"]))
                    for o in g["opcoes"]:
                        cur.execute("""UPDATE produto_adicionais_opcoes SET codigo_pdv = %s
                                        WHERE id_grupo = %s AND upper(nome) = upper(%s) AND codigo_pdv IS NULL""",
                                    (o["codigo"], existente["id"], o["nome"]))
                continue
            if total >= LIMITE_GRUPOS:
                pulados.append(f"{g['nome']} (produto {cod}: já tem {LIMITE_GRUPOS} grupos)")
                continue
            opcoes = [o for o in g["opcoes"] if o["nome"]][:LIMITE_OPCOES]
            if not opcoes:
                continue
            # ⚠️ No PDV, máximo 0 é "sem limite" (as observações); aqui o máximo é ≥ 1 — vale o número de opções.
            maximo = min(30, g["maximo"] if g["maximo"] > 0 else len(opcoes))
            minimo = min(g["minimo"], maximo)
            criados += 1
            total += 1
            mexeu = True
            if gravar:
                cur.execute("""INSERT INTO produto_adicionais_grupos
                                   (id_produto, nome, minimo, maximo, ordem, so_pdv, observacao, codigo_pdv)
                               VALUES (%s, %s, %s, %s, %s, true, %s, %s) RETURNING id""",
                            (idp, g["nome"][:80], minimo, max(1, maximo), ordem, g["observacao"], g["codigo"]))
                id_grupo = cur.fetchone()["id"]
                for n, o in enumerate(opcoes):
                    cur.execute("""INSERT INTO produto_adicionais_opcoes
                                       (id_grupo, nome, preco, ordem, ativo, codigo_pdv)
                                   VALUES (%s, %s, %s, %s, %s, %s)""",
                                (id_grupo, o["nome"][:80], o["preco"] or None, n, o["ativo"], o["codigo"]))
            ordem += 1
        produtos += mexeu
    return {"criados": criados, "ligados": ligados, "produtos": produtos, "pulados": pulados, "gravado": gravar,
            "message": (f"{'Importados' if gravar else 'A importar'}: {criados} grupo(s) novo(s) e {ligados} "
                        f"ligado(s), em {produtos} produto(s)." + (f" {len(pulados)} pulado(s)." if pulados else ""))}
