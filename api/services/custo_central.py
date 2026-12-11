"""Custo centralizado numa loja (migração 208, 11/12/2026, pedido do dono).

🔑 *"os custos da filial estão bem fora da realidade, pois as produções estão sendo feitas na matriz e por alguns
custos errados na filial que ainda não receberam entradas ficam muito errado. Como a produção e as entradas são
somente pela matriz, gostaria de uma configuração na empresa para utilizar Custo centralizado em determinada loja,
sendo assim, todo o sistema passa a considerar o custo correto daquela loja"* — e, perguntado, escolheu o alcance
"tudo, até o estoque".

`empresa.custo_central_unidade` vazio = cada loja com o seu custo (o de sempre). Preenchido com a loja C:

1. **Quanto custa** (`custos.custo_do_insumo` com loja): o degrau do médio é o de C — ficha, custo congelado na
   venda (CMV teórico), precificação, margem, previsão e produção, em qualquer loja.
2. **O estoque das outras lojas anda pelo médio de C** (`estoque.lancar`): entrada, saída, perda, venda e as duas
   pontas da transferência são valoradas por ele, e o médio das prateleiras delas É o de C.
3. **Quando o médio de C muda** (nota, produção, ajuste de custo em C), as prateleiras das outras lojas com saldo
   são REAVALIADAS por `AJUSTE_CUSTO` (origem `CUSTO_CENTRAL`) — o mesmo gesto da reavaliação entre prateleiras
   (migração 064). Um `UPDATE` calado quebraria `inicial + entradas − saídas = final` do CMV da filial.
4. **Ao ligar**, `aplicar` alinha de uma vez tudo o que está divergente (com prévia antes). O passado não muda:
   append-only.

⚠️ **Produto que C não sabe quanto custa** (nunca teve saldo valorado em C) segue o caminho de cada loja: reavaliar
a filial para zero seria inventar um custo.
⚠️ **Nota lançada direto numa filial** entra pelo médio de C: o valor da nota segue no financeiro, mas o estoque da
filial não guarda custo próprio — é a escolha do dono ("as entradas são somente pela matriz").
⚠️ **Travas**: a filial lê C sem travar (só trava as próprias prateleiras), e C, ao propagar, trava as da filial —
uma ordem só, sem ciclo, sem impasse.
"""
from decimal import Decimal

from fastapi import HTTPException

from services.custos import CASAS_CUSTO, dec

ORIGEM = "CUSTO_CENTRAL"
OBS = "Reavaliação pelo custo centralizado"


def unidade_central(cur) -> int | None:
    cur.execute("SELECT custo_central_unidade FROM empresa WHERE id = 1")
    r = cur.fetchone()
    return r["custo_central_unidade"] if r else None


def unidade_de_custo(cur, id_unidade: int | None) -> int | None:
    """A loja cujo médio responde pela loja pedida. Sem loja pedida, sem troca (a conta da rede)."""
    if id_unidade is None:
        return None
    return unidade_central(cur) or id_unidade


def subordinada(cur, id_unidade: int) -> int | None:
    """A loja central, se `id_unidade` anda pelo custo dela; None se é a própria central ou se está desligado."""
    c = unidade_central(cur) if id_unidade else None
    return c if c and c != id_unidade else None


def medio(cur, id_central: int, id_produto: int) -> Decimal | None:
    """O médio de C: ponderado das prateleiras positivas com custo; sem saldo, o maior conhecido nelas. Lido sem
    trava (ver o cabeçalho). None = C não sabe."""
    cur.execute("""SELECT quantidade, custo_medio FROM estoque_saldos
                    WHERE id_unidade = %s AND id_produto = %s""", (id_central, id_produto))
    q = v = Decimal(0)
    conhecidos = []
    for l in cur.fetchall():
        qt, c = dec(l["quantidade"]), dec(l["custo_medio"])
        if c > 0:
            conhecidos.append(c)
            if qt > 0:
                q += qt
                v += qt * c
    if q > 0:
        return (v / q).quantize(CASAS_CUSTO)
    return max(conhecidos).quantize(CASAS_CUSTO) if conhecidos else None


def reavaliar_loja(cur, *, id_unidade: int, id_produto: int, custo: Decimal, origem_id: int | None,
                   data_movimento=None, id_usuario: int | None = None, travar: bool = True) -> Decimal:
    """Põe TODAS as prateleiras de `id_produto` em `id_unidade` no `custo`. Com saldo: um AJUSTE_CUSTO por prateleira
    (a diferença de valor); sem saldo: só o UPDATE. Devolve a soma das diferenças."""
    custo = dec(custo).quantize(CASAS_CUSTO)
    cur.execute(f"""SELECT id_local, quantidade, custo_medio FROM estoque_saldos
                     WHERE id_unidade = %s AND id_produto = %s AND custo_medio IS DISTINCT FROM %s
                     ORDER BY id_local {'FOR UPDATE' if travar else ''}""", (id_unidade, id_produto, custo))
    linhas = cur.fetchall()
    if not linhas:
        return Decimal(0)
    total = Decimal(0)
    for l in linhas:
        q, c = dec(l["quantidade"]), dec(l["custo_medio"])
        if q != 0:
            d = ((q * custo) - (q * c)).quantize(Decimal("0.01"))
            if d != 0:
                cur.execute(
                    """INSERT INTO estoque_movimentos
                           (id_unidade, id_local, id_produto, data_movimento, tipo, quantidade, custo_unitario,
                            custo_total, saldo_apos, custo_medio_apos, origem_tipo, origem_id, observacao,
                            id_usuario, um)
                       VALUES (%s, %s, %s, coalesce(%s, now()), 'AJUSTE_CUSTO', 0, %s, %s, %s, %s, %s, %s, %s, %s,
                               (SELECT um_estoque FROM produtos WHERE id = %s))""",
                    (id_unidade, l["id_local"], id_produto, data_movimento, custo, d, q, custo, ORIGEM, origem_id,
                     OBS, id_usuario, id_produto))
                total += d
        cur.execute("""UPDATE estoque_saldos SET custo_medio = %s, atualizado_em = now()
                        WHERE id_unidade = %s AND id_local = %s AND id_produto = %s""",
                    (custo, id_unidade, l["id_local"], id_produto))
    return total


def _data_aceita(cur, id_unidade: int, data_movimento):
    """A data do fato, se o período dela está aberto nesta loja; senão agora (a reavaliação acontece hoje)."""
    if data_movimento is None:
        return None
    from services import estoque
    try:
        estoque._travar_periodo_fechado(cur, id_unidade, data_movimento, False)
        return data_movimento
    except HTTPException:
        return None


def propagar(cur, *, id_central: int, id_produto: int, origem_id: int | None = None, data_movimento=None,
             id_usuario: int | None = None) -> Decimal:
    """Depois de o médio de C mudar: as outras lojas acompanham. Só se C está ligada como central."""
    if unidade_central(cur) != id_central:
        return Decimal(0)
    m = medio(cur, id_central, id_produto)
    if m is None:
        return Decimal(0)
    total = Decimal(0)
    # ⚠️ Só lojas ATIVAS: o estoque de uma loja desativada fica como está.
    cur.execute("""SELECT DISTINCT s.id_unidade FROM estoque_saldos s JOIN unidades u ON u.id = s.id_unidade AND u.ativo
                    WHERE s.id_produto = %s AND s.id_unidade <> %s ORDER BY s.id_unidade""", (id_produto, id_central))
    for r in cur.fetchall():
        total += reavaliar_loja(cur, id_unidade=r["id_unidade"], id_produto=id_produto, custo=m, origem_id=origem_id,
                                data_movimento=_data_aceita(cur, r["id_unidade"], data_movimento),
                                id_usuario=id_usuario)
    return total


# ---------------------------------------------------------------- a configuração
def _divergentes(cur, id_central: int) -> list[dict]:
    """Prateleiras das outras lojas cujo médio difere do de C (só produtos que C sabe quanto custam)."""
    cur.execute(
        """WITH c AS (
               SELECT id_produto,
                      CASE WHEN sum(quantidade) FILTER (WHERE quantidade > 0 AND custo_medio > 0) > 0
                           THEN round(sum(quantidade * custo_medio) FILTER (WHERE quantidade > 0 AND custo_medio > 0)
                                      / sum(quantidade) FILTER (WHERE quantidade > 0 AND custo_medio > 0), 6)
                           ELSE max(custo_medio) FILTER (WHERE custo_medio > 0) END AS medio
                 FROM estoque_saldos WHERE id_unidade = %(c)s GROUP BY id_produto)
           SELECT s.id_unidade, u.nome AS loja, s.id_produto, p.nome AS produto, s.id_local, s.quantidade,
                  s.custo_medio, c.medio
             FROM estoque_saldos s JOIN c ON c.id_produto = s.id_produto AND c.medio > 0
             JOIN produtos p ON p.id = s.id_produto JOIN unidades u ON u.id = s.id_unidade AND u.ativo
            WHERE s.id_unidade <> %(c)s AND s.custo_medio IS DISTINCT FROM c.medio
            ORDER BY s.id_unidade, p.nome, s.id_local""", {"c": id_central})
    return [dict(r) for r in cur.fetchall()]


def configuracao(cur) -> dict:
    c = unidade_central(cur)
    nome = None
    if c:
        cur.execute("SELECT nome FROM unidades WHERE id = %s", (c,))
        r = cur.fetchone()
        nome = r["nome"] if r else None
    return {"id_unidade": c, "loja": nome}


def previa(cur, id_central: int | None) -> dict:
    """O que ligar (ou trocar a loja) faria, sem gravar: por loja, quantos produtos e o efeito no valor do estoque."""
    if id_central is None:
        return {"id_unidade": None, "lojas": [], "produtos": 0, "reavaliadas": 0, "so_custo": 0, "diferenca": 0.0,
                "exemplos": []}
    _loja_ativa(cur, id_central)
    linhas = _divergentes(cur, id_central)
    lojas: dict[int, dict] = {}
    exemplos = []
    for l in linhas:
        q = dec(l["quantidade"])
        d = ((q * dec(l["medio"])) - (q * dec(l["custo_medio"]))).quantize(Decimal("0.01")) if q != 0 else Decimal(0)
        g = lojas.setdefault(l["id_unidade"], {"id_unidade": l["id_unidade"], "loja": l["loja"], "produtos": set(),
                                               "reavaliadas": 0, "so_custo": 0, "diferenca": Decimal(0)})
        g["produtos"].add(l["id_produto"])
        if q != 0 and d != 0:
            g["reavaliadas"] += 1
            g["diferenca"] += d
            exemplos.append({"loja": l["loja"], "produto": l["produto"], "quantidade": float(q),
                             "custo_atual": float(dec(l["custo_medio"])), "custo_central": float(dec(l["medio"])),
                             "diferenca": float(d)})
        else:
            g["so_custo"] += 1
    exemplos.sort(key=lambda e: -abs(e["diferenca"]))
    saida = [{**g, "produtos": len(g["produtos"]), "diferenca": float(g["diferenca"])} for g in lojas.values()]
    return {"id_unidade": id_central, "lojas": saida,
            "produtos": len({l["id_produto"] for l in linhas}),
            "reavaliadas": sum(g["reavaliadas"] for g in saida), "so_custo": sum(g["so_custo"] for g in saida),
            "diferenca": round(sum(g["diferenca"] for g in saida), 2), "exemplos": exemplos[:20]}


def _loja_ativa(cur, id_unidade: int) -> None:
    cur.execute("SELECT ativo FROM unidades WHERE id = %s", (id_unidade,))
    r = cur.fetchone()
    if not r:
        raise HTTPException(status_code=404, detail="Loja não encontrada.")
    if not r["ativo"]:
        raise HTTPException(status_code=400, detail="A loja do custo centralizado precisa estar ativa.")


def aplicar(cur, id_central: int | None, id_usuario: int | None) -> dict:
    """Grava a escolha e, ligando, alinha as outras lojas ao médio de C (um AJUSTE_CUSTO por prateleira com saldo)."""
    if id_central is not None:
        _loja_ativa(cur, id_central)
    cur.execute("UPDATE empresa SET custo_central_unidade = %s WHERE id = 1", (id_central,))
    if id_central is None:
        return {**configuracao(cur), "reavaliadas": 0, "diferenca": 0.0,
                "message": "Custo centralizado desligado: cada loja volta a ter o próprio custo médio, a partir do "
                           "custo que cada produto tem hoje."}
    total = Decimal(0)
    produtos = 0
    pares = sorted({(l["id_unidade"], l["id_produto"]) for l in _divergentes(cur, id_central)})
    reav = 0
    for id_unidade, id_produto in pares:
        m = medio(cur, id_central, id_produto)
        if m is None:
            continue
        cur.execute("""SELECT count(*) AS n FROM estoque_saldos WHERE id_unidade = %s AND id_produto = %s
                         AND quantidade <> 0 AND custo_medio IS DISTINCT FROM %s""", (id_unidade, id_produto, m))
        reav += cur.fetchone()["n"]
        total += reavaliar_loja(cur, id_unidade=id_unidade, id_produto=id_produto, custo=m, origem_id=None,
                                id_usuario=id_usuario)
        produtos += 1
    cfg = configuracao(cur)
    return {**cfg, "produtos": produtos, "reavaliadas": reav, "diferenca": float(total.quantize(Decimal("0.01"))),
            "message": f"Custo centralizado na loja {cfg['loja']}: {produtos} produto(s) alinhado(s) nas outras lojas."}
