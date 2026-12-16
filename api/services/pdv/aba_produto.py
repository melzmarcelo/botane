"""A aba PDV do produto (16/12/2026, pedido do dono).

🔑 *"Poderíamos criar uma aba PDV no produto para conter estas informações que são do PDV … E quando não exportamos
para o PDV, deixar estes campos desabilitados no Botané para não haver alteração."*

- `no_pdv`: o que o PDV tem deste produto, lido do ESPELHO (nada é chamado no PDV): o cadastro (código de venda,
  grupo, impressora, unidade, NCM/CEST, status) e, por loja, a linha de Preço e impostos — com o grupo tributário que
  os impostos indicam.
- `travar`: com o envio ao PDV DESLIGADO na loja, os campos do PDV de um produto que vai ao PDV não mudam por aqui
  (tela E API). O que vale é o que está no PDV; mudar lá e puxar de novo.

⚠️ **Grupo tributário (investigado no admin do PDV, 16/12):** a API NÃO lê nem grava o grupo — só os impostos soltos.
O que se mostra é o perfil (= grupo, mesmos nomes desde 16/12) cujos impostos batem com a linha. Ver
`docs/pdv-campos-analise.md`.
"""
from __future__ import annotations

from fastapi import HTTPException

from services.pdv import perfis_tributarios, vinculo

SERVICO = "PDV_LEGAL"

# Os campos do produto que são do PDV — travados com o envio desligado.
CAMPOS_TRAVADOS = {
    "id_pdv_categoria": "Categoria do PDV",
    "id_perfil_tributario": "Grupo tributário",
    "ncm": "NCM",
    "cest": "CEST",
}


def envio_ligado(cur, id_unidade: int | None) -> bool:
    if not id_unidade:
        return False
    cur.execute("SELECT enviar_ao_pdv FROM integracoes WHERE id_unidade = %s AND servico = %s",
                (id_unidade, SERVICO))
    linha = cur.fetchone()
    return bool(linha and linha["enviar_ao_pdv"])


def vai_ao_pdv(cur, id_produto: int) -> bool:
    cur.execute("SELECT integrado_pdv, codigo_pdv FROM produtos WHERE id = %s", (id_produto,))
    p = cur.fetchone()
    return bool(p and (p["integrado_pdv"] or p["codigo_pdv"]))


def _igual(a, b) -> bool:
    norm = lambda v: "" if v is None else str(v).strip()  # noqa: E731
    return norm(a) == norm(b)


def travar(cur, id_unidade: int | None, id_produto: int, dados: dict) -> None:
    """Recusa (409) mudar campo do PDV com o envio desligado. Valor IGUAL passa: a tela manda o formulário inteiro."""
    if envio_ligado(cur, id_unidade):
        return
    pedidos = {k: v for k, v in dados.items() if k in CAMPOS_TRAVADOS}
    if not pedidos or not vai_ao_pdv(cur, id_produto):
        return
    cur.execute(f"SELECT {', '.join(CAMPOS_TRAVADOS)} FROM produtos WHERE id = %s", (id_produto,))
    antes = cur.fetchone() or {}
    mudou = [CAMPOS_TRAVADOS[k] for k, v in pedidos.items() if not _igual(v, antes.get(k))]
    if mudou:
        raise HTTPException(status_code=409, detail=(
            f"{', '.join(mudou)}: {'é campo' if len(mudou) == 1 else 'são campos'} do PDV e o envio ao PDV está "
            "desligado — o que vale é o que está lá. Mude no PDV e puxe de novo (menu PDV), ou ligue o envio."))


def travar_caixa(cur, id_unidade: int | None, id_produto: int) -> None:
    """O comportamento no caixa (exceção por produto) também é do PDV."""
    if not envio_ligado(cur, id_unidade) and vai_ao_pdv(cur, id_produto):
        raise HTTPException(status_code=409, detail=(
            "O comportamento no caixa é do PDV e o envio ao PDV está desligado — mude no PDV, ou ligue o envio."))


def _perfis_por_assinatura(cur) -> dict[str, dict]:
    cur.execute("SELECT id, nome, assinatura FROM perfis_tributarios")
    return {r["assinatura"]: {"id": r["id"], "nome": r["nome"]} for r in cur.fetchall()}


def no_pdv(cur, id_produto: int, id_unidade: int | None) -> dict:
    cur.execute("""SELECT p.id, p.codigo_pdv, p.integrado_pdv, p.id_perfil_tributario, pt.nome AS perfil
                     FROM produtos p LEFT JOIN perfis_tributarios pt ON pt.id = p.id_perfil_tributario
                    WHERE p.id = %s""", (id_produto,))
    p = cur.fetchone()
    if not p:
        raise HTTPException(status_code=404, detail="Produto não encontrado.")
    # Os códigos do PDV que respondem por este produto: o principal primeiro, depois os apelidos.
    codigos = [c for c, i in vinculo.de_para(cur).items() if i == id_produto]
    codigos.sort(key=lambda c: (c != str(p["codigo_pdv"] or ""), c))

    cur.execute("""SELECT codigo, ativo, dados FROM pdv_espelho
                    WHERE recurso = 'produtos' AND id_unidade = 0 AND codigo = ANY(%s)""", (codigos or [""],))
    cadastros = {r["codigo"]: r for r in cur.fetchall()}
    cur.execute("SELECT max(puxado_em) AS em FROM pdv_espelho_puxadas WHERE recurso = 'produtos'")
    puxado_produtos = (cur.fetchone() or {}).get("em")

    cur.execute("""SELECT i.id_unidade, u.nome, i.modo
                     FROM integracoes i JOIN unidades u ON u.id = i.id_unidade
                    WHERE i.servico = %s AND u.ativo ORDER BY i.id_unidade""", (SERVICO,))
    lojas = [dict(r) for r in cur.fetchall()]
    perfis = _perfis_por_assinatura(cur)

    itens = []
    for cod in codigos:
        c = cadastros.get(cod)
        d = (c or {}).get("dados") or {}
        linhas = []
        for loja in lojas:
            cur.execute("""SELECT dados, ativo FROM pdv_espelho
                            WHERE recurso = 'tabelapreco' AND id_unidade = %s
                              AND (codigo = %s OR codigo LIKE %s) ORDER BY codigo LIMIT 1""",
                        (loja["id_unidade"], cod, f"{cod}#%"))
            tp = cur.fetchone()
            t = (tp or {}).get("dados") or {}
            combo = perfis_tributarios.combinacao(t) if tp else None
            grupo = perfis.get(perfis_tributarios.assinatura(combo)) if combo else None
            linhas.append({
                "id_unidade": loja["id_unidade"], "loja": loja["nome"], "tem_linha": bool(tp),
                "valor": t.get("valor"), "pausado": bool(t.get("pausado")),
                "cfop": t.get("codCFOP"), "csosn": t.get("codCSOSN"), "cst": t.get("codCST"),
                "icms": t.get("codICMS_ISS"), "pis_cofins": t.get("codPisCofins"), "servico": t.get("codServico"),
                "grupo": grupo,
                "grupo_difere": bool(grupo and p["id_perfil_tributario"] and grupo["id"] != p["id_perfil_tributario"]),
            })
        itens.append({
            "codigo": cod, "principal": cod == str(p["codigo_pdv"] or ""), "no_espelho": bool(c),
            "ativo": bool(d.get("status")) if c else None,
            "codigo_venda": d.get("codigoVenda"), "descricao": d.get("descricaoCupom"),
            "grupo_produto": d.get("nomeGrupo"), "impressora": d.get("nomeImpressora") or d.get("codigoImpressora"),
            "unidade": d.get("unidade"), "ncm": d.get("codigoNCM"), "cest": d.get("codigoCest"),
            "lojas": linhas,
        })
    return {
        "id_produto": id_produto, "vai_ao_pdv": bool(p["integrado_pdv"] or p["codigo_pdv"]),
        "envio_ligado": envio_ligado(cur, id_unidade), "travados": list(CAMPOS_TRAVADOS),
        "grupo_do_produto": p["perfil"], "puxado_em": puxado_produtos, "itens": itens,
        "aviso_grupo": ("A API do PDV não grava o grupo tributário: o produto que o Botané criar lá nasce com os "
                        "impostos certos e o grupo \"Nenhum\" — ligue o grupo no PDV (Preços, Impostos e "
                        "Modificadores)."),
    }
