"""A foto do produto: gravar (tela, conector, link) e o lote ligado pelo nome do arquivo.

🔑 **A foto é do PRODUTO** (decisão de 15/10/2026) e aparece em todo catálogo em que ele
estiver — Cardápio Botané, LeadsFood, Bolos Inteiros. Nada aqui sabe de catálogo, exceto
o `id_catalogo` opcional do lote, que só serve para desempatar nomes repetidos.
"""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from fastapi import HTTPException

import arquivos
import auditoria
from database import get_cursor
from services import fotos_por_link as link

# ⚠️ **O lote para antes do tempo do conector** (o MCP do claude.ai e o proxy do App
# Platform cortam pedido longo). Passou do orçamento, não começa foto nova e devolve
# `restantes` — chamar de novo continua de onde parou.
ORCAMENTO_SEGUNDOS = 50
EM_PARALELO = 4


def gravar(id_produto: int, conteudo: bytes, tipo: str, extensao: str,
           nome: str | None, id_usuario: int | None, origem: str | None = None) -> dict:
    """A gravação da foto, a mesma para a tela (multipart), o base64, o link e o lote.

    ⚠️ **Gravar o novo, apontar para ele e apagar o velho são UMA coisa só**, no mesmo
    cursor — a lição que a logo pagou.
    """
    with get_cursor() as cur:
        cur.execute("SELECT id, nome, foto_url, foto_nome FROM produtos WHERE id = %s",
                    (id_produto,))
        antes = cur.fetchone()
        if not antes:
            raise HTTPException(status_code=404, detail="Produto não encontrado.")
        antiga = antes.get("foto_url")
        url = arquivos.gravar(cur, conteudo, tipo, extensao, f"produto-{id_produto}")
        cur.execute(
            """UPDATE produtos
                  SET foto_url = %s, foto_nome = %s, foto_bytes = %s, foto_em = now()
                WHERE id = %s""",
            (url, (nome or "").strip()[:255] or None, len(conteudo), id_produto),
        )
        if antiga and antiga != url:
            arquivos.remover(antiga, cur)
        auditoria.registrar(
            cur, id_usuario, "produto", id_produto, "enviar_foto",
            antes={"foto_nome": antes.get("foto_nome")},
            depois={"foto_nome": nome, "bytes": len(conteudo),
                    **({"origem": origem} if origem else {})})
        return {"foto_url": url, "foto_nome": nome,
                "foto_bytes": len(conteudo), "message": "Foto atualizada"}


# ---------------------------------------------------------------------------
# Casar o nome do arquivo com o produto
# ---------------------------------------------------------------------------

def _indice(cur, id_catalogo: int | None) -> tuple[dict[str, set[int]], dict[int, dict]]:
    """Chave do nome → ids dos produtos ATIVOS, pelo nome, pelo nome no cardápio e pelo código."""
    cur.execute(
        """SELECT p.id, p.codigo, p.nome, p.nome_catalogo, p.foto_url,
                  EXISTS (SELECT 1 FROM catalogo_itens ci
                            JOIN catalogo_categorias cc ON cc.id = ci.id_categoria
                           WHERE ci.id_produto = p.id
                             AND (%(cat)s::int IS NULL OR cc.id_catalogo = %(cat)s::int)
                         ) AS no_catalogo
             FROM produtos p
            WHERE p.ativo""",
        {"cat": id_catalogo},
    )
    indice: dict[str, set[int]] = {}
    produtos: dict[int, dict] = {}
    for r in cur.fetchall():
        produtos[r["id"]] = dict(r)
        for texto in (r["nome"], r["nome_catalogo"], r["codigo"]):
            chave = link.chave_do_nome(texto)
            if chave:
                indice.setdefault(chave, set()).add(r["id"])
    return indice, produtos


def _resumo_produto(p: dict) -> dict:
    return {"id": p["id"], "codigo": p["codigo"], "nome": p["nome"],
            "nome_catalogo": p["nome_catalogo"], "tem_foto": bool(p["foto_url"]),
            "foto_url": p["foto_url"], "no_catalogo": p["no_catalogo"]}


def casar(nomes: list[str], id_catalogo: int | None = None,
          escolhas: dict[str, int] | None = None) -> list[dict]:
    """Uma linha por arquivo, com a situação:

    - `nova` — achou um produto, sem foto
    - `substitui` — achou um produto que JÁ tem foto
    - `sem_produto` — nenhum produto ativo com esse nome
    - `varios` — mais de um (vêm em `candidatos`; resolva com `escolhas`)
    - `repetido` — outro arquivo do lote cai no mesmo produto (nenhum dos dois grava)

    🔑 Com `id_catalogo`, o empate se desfaz pelo produto que está NAQUELE catálogo.
    `escolhas` (nome do arquivo → id do produto) decide na mão, e vale até para
    `sem_produto` — o arquivo "croissant.jpg" pode ir para o "CROISSANT TRADICIONAL".
    """
    escolhas = escolhas or {}
    with get_cursor() as cur:
        indice, produtos = _indice(cur, id_catalogo)
        faltando = [i for i in escolhas.values() if i not in produtos]
        if faltando:
            cur.execute(
                """SELECT id, codigo, nome, nome_catalogo, foto_url, false AS no_catalogo
                     FROM produtos WHERE id = ANY(%s) AND ativo""", (faltando,))
            for r in cur.fetchall():
                produtos[r["id"]] = dict(r)

    linhas: list[dict] = []
    for nome in nomes:
        chave = link.chave_do_arquivo(nome)
        linha: dict = {"arquivo": nome, "chave": chave, "produto": None, "candidatos": []}
        escolhido = escolhas.get(nome)
        if escolhido is not None:
            if escolhido not in produtos:
                linha["situacao"] = "sem_produto"
                linha["motivo"] = f"O produto {escolhido} escolhido não existe ou está inativo."
                linhas.append(linha)
                continue
            ids = [escolhido]
        else:
            ids = sorted(indice.get(chave, set()))
            if len(ids) > 1 and id_catalogo is not None:
                no_cat = [i for i in ids if produtos[i]["no_catalogo"]]
                if len(no_cat) == 1:
                    ids = no_cat
        if not ids:
            linha["situacao"] = "sem_produto"
        elif len(ids) > 1:
            linha["situacao"] = "varios"
            linha["candidatos"] = [_resumo_produto(produtos[i]) for i in ids]
        else:
            p = produtos[ids[0]]
            linha["produto"] = _resumo_produto(p)
            linha["situacao"] = "substitui" if p["foto_url"] else "nova"
        linhas.append(linha)

    # Dois arquivos no mesmo produto: qual é a foto certa não é coisa de adivinhar.
    por_produto: dict[int, list[dict]] = {}
    for l in linhas:
        if l["produto"]:
            por_produto.setdefault(l["produto"]["id"], []).append(l)
    for grupo in por_produto.values():
        if len(grupo) > 1:
            for l in grupo:
                l["situacao"] = "repetido"
                l["motivo"] = "Outros arquivos do lote também caem neste produto: " + ", ".join(
                    o["arquivo"] for o in grupo if o is not l)
    return linhas


def resumo(linhas: list[dict]) -> dict:
    contagem: dict[str, int] = {}
    for l in linhas:
        contagem[l["situacao"]] = contagem.get(l["situacao"], 0) + 1
    return contagem


# ---------------------------------------------------------------------------
# O lote por link
# ---------------------------------------------------------------------------

def previa_do_link(url: str, id_catalogo: int | None,
                   escolhas: dict[str, int] | None) -> dict:
    with link.abrir_fonte(url) as fonte:
        linhas = casar([a.nome for a in fonte.arquivos], id_catalogo, escolhas)
        return {"fonte": fonte.tipo, "total": len(linhas), "resumo": resumo(linhas),
                "avisos": fonte.avisos, "itens": linhas}


def gravar_do_link(url: str, *, pular_com_foto: bool, arquivos_filtro: list[str] | None,
                   id_catalogo: int | None, escolhas: dict[str, int] | None,
                   id_usuario: int | None) -> dict:
    """Grava as fotos casadas (`nova`, e `substitui` se `pular_com_foto` for falso).

    🔑 **Refaz a leitura e o casamento**, em vez de confiar numa prévia guardada: a pasta
    pode ter mudado entre a prévia e o ok, e um produto pode ter ganhado foto pela tela.
    ⚠️ Cada foto é UMA transação: a 40ª com defeito não desfaz as 39 anteriores.
    """
    inicio = time.monotonic()
    filtro = set(arquivos_filtro) if arquivos_filtro else None
    with link.abrir_fonte(url) as fonte:
        por_nome = {}
        for a in fonte.arquivos:
            por_nome.setdefault(a.nome, a)
        linhas = casar([a.nome for a in fonte.arquivos], id_catalogo, escolhas)
        fila: list[dict] = []
        pulados: list[dict] = []
        for l in linhas:
            if filtro is not None and l["arquivo"] not in filtro:
                continue
            if l["situacao"] == "nova" or (l["situacao"] == "substitui" and not pular_com_foto):
                fila.append(l)
            else:
                pulados.append({"arquivo": l["arquivo"], "situacao": l["situacao"],
                                **({"motivo": l["motivo"]} if l.get("motivo") else {})})

        gravados: list[dict] = []
        erros: list[dict] = []
        restantes: list[str] = []

        def uma(l: dict) -> dict:
            bruto = por_nome[l["arquivo"]].obter()
            conteudo, tipo, extensao, reduzida = link.preparar_imagem(bruto)
            r = gravar(l["produto"]["id"], conteudo, tipo, extensao, l["arquivo"], id_usuario,
                       origem="lote")
            return {"arquivo": l["arquivo"], "id_produto": l["produto"]["id"],
                    "produto": l["produto"]["nome"], "substituiu": l["situacao"] == "substitui",
                    "reduzida": reduzida, "foto_url": r["foto_url"]}

        with ThreadPoolExecutor(max_workers=EM_PARALELO) as pool:
            pendentes = {}
            indice = 0
            while indice < len(fila) or pendentes:
                while (indice < len(fila) and len(pendentes) < EM_PARALELO
                       and time.monotonic() - inicio < ORCAMENTO_SEGUNDOS):
                    pendentes[pool.submit(uma, fila[indice])] = fila[indice]
                    indice += 1
                if not pendentes:
                    break
                pronto = next(as_completed(pendentes))
                l = pendentes.pop(pronto)
                try:
                    gravados.append(pronto.result())
                except HTTPException as e:
                    erros.append({"arquivo": l["arquivo"], "erro": str(e.detail)})
                except Exception as e:  # noqa: BLE001 — uma foto ruim não derruba o lote
                    erros.append({"arquivo": l["arquivo"], "erro": type(e).__name__})
            restantes = [l["arquivo"] for l in fila[indice:]]

    msg = f"{len(gravados)} foto(s) gravada(s)"
    if erros:
        msg += f", {len(erros)} com erro"
    if restantes:
        msg += (f"; faltam {len(restantes)} — o tempo da chamada acabou: chame de novo com "
                "`arquivos` = a lista de `restantes` para continuar")
    return {"gravados": gravados, "erros": erros, "pulados": pulados,
            "restantes": restantes, "message": msg + "."}
