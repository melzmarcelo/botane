"""Categorias do PDV: o GRUPO do cardápio do PDV Legal, espelhado aqui (migração 224, 15/12/2026, pedido do dono).

*"Vamos criar o campo no produto Categoria do PDV, onde é diferente da categoria no botane. E nas tabelas de apoio,
criar o cadastro de categorias do pdv, que neste momento serão puxadas do pdv e vinculadas neste novo campo."*

🔑 **Não é a categoria do Botane.** `categorias` é a árvore daqui (CMV, curva ABC) e pode ser bem diferente da
organização do cardápio do caixa. `pdv_categorias` é o espelho de `grupoprodutos/get`, pela chave `codigo` (o código
do grupo lá); `produtos.id_pdv_categoria` diz em que grupo do PDV o produto está. É o campo que um envio futuro de
cadastro ao PDV deve usar — e não a categoria daqui.
🔑 **Puxar** (`puxar`): grava/atualiza os grupos (nome, ativo), marca INATIVO o que sumiu de lá (não apaga: produto
pode apontar para ele) e vincula cada produto pelo código do PDV (`vinculo.de_para`: a coluna e os apelidos) ao grupo
que o PDV diz (`codGrupo` de `produtos/get`). Produto sem código do PDV não muda.
⚠️ Só com o PDV CONFIGURADO na loja: no modo simulado viriam os grupos de demonstração (quem barra é a rota).
"""
from __future__ import annotations

from services.pdv import vinculo
from services.pdv.cliente import ClientePdv, ErroPdv


def listar(cur, busca: str | None = None, so_ativas: bool = False) -> list[dict]:
    onde, params = ["true"], []
    if so_ativas:
        onde.append("c.ativo")
    if busca and busca.strip():
        onde.append("(c.nome ILIKE %s OR c.codigo = %s)")
        params += [f"%{busca.strip()}%", busca.strip()]
    cur.execute(f"""
        SELECT c.id, c.codigo, c.nome, c.ativo, c.puxada_em,
               (SELECT count(*) FROM produtos p WHERE p.id_pdv_categoria = c.id) AS produtos,
               (SELECT count(*) FROM produtos p WHERE p.id_pdv_categoria = c.id AND p.ativo) AS produtos_ativos
          FROM pdv_categorias c
         WHERE {' AND '.join(onde)}
         ORDER BY c.ativo DESC, lower(c.nome)""", params)
    return [dict(r) for r in cur.fetchall()]


def resumo(cur) -> dict:
    cur.execute("""SELECT (SELECT count(*) FROM pdv_categorias) AS categorias,
                          (SELECT max(puxada_em) FROM pdv_categorias) AS puxada_em,
                          (SELECT count(*) FROM produtos WHERE id_pdv_categoria IS NOT NULL) AS com_categoria,
                          (SELECT count(*) FROM produtos
                            WHERE id_pdv_categoria IS NULL AND ativo AND codigo_pdv IS NOT NULL) AS sem_categoria""")
    return dict(cur.fetchone())


def _lista(resposta) -> list[dict]:
    if isinstance(resposta, dict):
        resposta = resposta.get("data")
    return [x for x in (resposta or []) if isinstance(x, dict)]


def puxar(cur, cliente: ClientePdv) -> dict:
    """Traz os grupos do PDV e vincula os produtos. Devolve o resumo para a tela."""
    grupos = _lista(cliente.get("/grupoprodutos/get"))
    if not grupos:
        raise ErroPdv("o PDV não devolveu nenhum grupo de produtos.")
    novas = atualizadas = 0
    vistos: list[str] = []
    for g in grupos:
        codigo = str(g.get("codigo") or "").strip()
        nome = str(g.get("nome") or "").strip()[:120]
        if not codigo or not nome:
            continue
        ativo = g.get("ativo") is not False
        vistos.append(codigo)
        cur.execute("SELECT id, nome, ativo FROM pdv_categorias WHERE codigo = %s", (codigo,))
        atual = cur.fetchone()
        if not atual:
            cur.execute("""INSERT INTO pdv_categorias (codigo, nome, ativo, puxada_em)
                           VALUES (%s, %s, %s, now())""", (codigo, nome, ativo))
            novas += 1
        else:
            if atual["nome"] != nome or atual["ativo"] != ativo:
                atualizadas += 1
            cur.execute("""UPDATE pdv_categorias SET nome = %s, ativo = %s, puxada_em = now(),
                                  atualizada_em = CASE WHEN nome <> %s OR ativo <> %s THEN now() ELSE atualizada_em END
                            WHERE id = %s""", (nome, ativo, nome, ativo, atual["id"]))
    # O que sumiu do PDV fica INATIVO (produto pode apontar para ele; apagar quebraria o vínculo).
    cur.execute("""UPDATE pdv_categorias SET ativo = false, atualizada_em = now()
                    WHERE ativo AND NOT (codigo = ANY(%s))""", (vistos,))
    sumiram = cur.rowcount

    # Os produtos: cada item do cardápio diz o grupo (`codGrupo`); quem acha o produto é o código do PDV.
    itens = _lista(cliente.get("/produtos/get"))
    cur.execute("SELECT id, codigo FROM pdv_categorias")
    por_codigo = {r["codigo"]: r["id"] for r in cur.fetchall()}
    de_para = vinculo.de_para(cur)
    vinculados = mudaram = sem_produto = sem_grupo = 0
    alvo: dict[int, int] = {}
    for item in itens:
        codigo = str(item.get("codigo") or "").strip()
        grupo = str(item.get("codGrupo") or "").strip()
        if not codigo:
            continue
        id_cat = por_codigo.get(grupo)
        if not id_cat:
            sem_grupo += 1
            continue
        id_produto = de_para.get(codigo)
        if not id_produto:
            sem_produto += 1
            continue
        alvo[id_produto] = id_cat
    for id_produto, id_cat in alvo.items():
        cur.execute("""UPDATE produtos SET id_pdv_categoria = %s
                        WHERE id = %s AND id_pdv_categoria IS DISTINCT FROM %s""", (id_cat, id_produto, id_cat))
        vinculados += 1
        mudaram += cur.rowcount
    return {"grupos": len(vistos), "novas": novas, "atualizadas": atualizadas, "inativadas": sumiram,
            "itens_do_pdv": len(itens), "produtos_vinculados": vinculados, "produtos_mudaram": mudaram,
            "itens_sem_produto": sem_produto, "itens_sem_grupo": sem_grupo,
            "message": (f"{len(vistos)} categoria(s) do PDV ({novas} nova(s)"
                        + (f", {atualizadas} alterada(s)" if atualizadas else "")
                        + (f", {sumiram} inativada(s) por não existirem mais lá" if sumiram else "")
                        + f"). {vinculados} produto(s) vinculado(s)"
                        + (f", {mudaram} com categoria nova ou trocada" if mudaram else ", nenhum mudou")
                        + (f". {sem_produto} item(ns) do PDV sem produto no Botane" if sem_produto else "")
                        + ".")}
