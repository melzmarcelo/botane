"""Inventário: contar o que existe e acertar o razão pela diferença.

A contagem não escreve no razão — só ao fechar. E o acerto entra como
movimento de ajuste, com o custo médio do momento: some estoque sem virar
perda anônima, mas com nome e rastro.
"""

from fastapi import APIRouter, Depends, HTTPException, Query, Response

import auditoria
from database import get_cursor
from psycopg2.extras import Json
from paginacao import com_total
from models.estoque import (
    ContagemRequest,
    IncluirItemRequest,
    InventarioCreate,
    InventarioRenomear,
    InventarioResponse,
    ItemSemCadastro,
    PedirNaContagem,
    VincularSemCadastro,
)
from seguranca import Contexto, requer_permissao, unidade_atual
from services import custos
from services import estoque as motor
from services import inventario_selecao as selecao
from services import ordens_compra
from services.custos import dec

router = APIRouter(prefix="/inventarios", tags=["inventário"])


def _conferir_loja_do_inventario(ctx: Contexto, id_inventario: int) -> None:
    """A contagem é de uma loja que esta pessoa enxerga? Se não, 404.

    🔑 **Achado na validação de 29/09/2026**: ver, contar, incluir, fechar, cancelar e
    renomear buscavam só pelo `id` — quem trabalha só na filial fechava a contagem da
    matriz, e fechar grava ajuste no razão. ⚠️ 404, não 403 (não confirma que existe).
    """
    with get_cursor() as cur:
        cur.execute("SELECT id_unidade FROM inventarios WHERE id = %s", (id_inventario,))
        linha = cur.fetchone()
    if not linha or not ctx.ve_unidade(linha["id_unidade"]):
        raise HTTPException(status_code=404, detail="Inventário não encontrado")

# Contar e montar a contagem são trabalhos diferentes, feitos por gente
# diferente: quem vai à prateleira precisa de uma coisa só — abrir a contagem
# que já existe e digitar o que viu.
_perm = requer_permissao("estoque.inventario")
_perm_criar = requer_permissao("estoque.inventario_criar")


def _pode_contar(cur, id_inventario: int, ctx: Contexto) -> bool:
    """Esta pessoa foi escalada para ESTA contagem?

    🔑 **Lista vazia quer dizer "qualquer um que tenha a permissão"** — é o
    comportamento de sempre, e é o que faz as contagens antigas continuarem
    valendo sem ninguém reconfigurar nada.
    ⚠️ Quem pode CRIAR passa por cima da escala: é quem monta a contagem, e
    ficar de fora da própria contagem seria uma trava sem propósito.
    """
    if "estoque.inventario_criar" in ctx.permissoes:
        return True
    cur.execute(
        "SELECT id_usuario FROM inventario_contadores WHERE id_inventario = %s",
        (id_inventario,),
    )
    escalados = {r["id_usuario"] for r in cur.fetchall()}
    return not escalados or ctx.id_usuario in escalados


def _exigir_contador(cur, id_inventario: int, ctx: Contexto) -> None:
    if not _pode_contar(cur, id_inventario, ctx):
        raise HTTPException(
            status_code=403,
            detail=("Esta contagem foi escalada para outras pessoas. "
                    "Quem a abriu escolhe quem conta."))


def _locais_por_produto(cur, id_inventario: int) -> dict[int, list[int]]:
    """Em que locais cada produto aparece nesta contagem."""
    cur.execute(
        "SELECT id_produto, id_local FROM inventario_itens WHERE id_inventario = %s",
        (id_inventario,),
    )
    mapa: dict[int, list[int]] = {}
    for r in cur.fetchall():
        mapa.setdefault(r["id_produto"], []).append(r["id_local"])
    return mapa


def _local_do_item(item, mapa: dict[int, list[int]], local_do_cabecalho: int | None) -> int:
    """Onde gravar a contagem deste produto.

    ⚠️ **Ambiguidade é recusa, não escolha.** Com o produto em dois locais da
    mesma contagem, adivinhar gravaria na prateleira errada — e o erro só
    apareceria no fechamento, como ajuste em duas pontas: falta num lugar, sobra
    no outro. Nada na tela denunciaria.
    """
    if item.id_local:
        return item.id_local
    locais = mapa.get(item.id_produto) or []
    if len(locais) == 1:
        return locais[0]
    if not locais and local_do_cabecalho:
        return local_do_cabecalho
    if not locais:
        raise HTTPException(
            status_code=400,
            detail=(f"Produto {item.id_produto} não está nesta contagem. "
                    "Informe o local para incluí-lo."),
        )
    raise HTTPException(
        status_code=400,
        detail=(f"O produto {item.id_produto} está em {len(locais)} locais desta contagem. "
                "Informe em qual deles a quantidade foi contada."),
    )


def _conferir_outra_contagem(cur, id_inventario: int, item, id_local: int, nova, ctx) -> None:
    """Outra pessoa contou este item depois que a tela foi carregada? Pergunta (409).

    ⚠️ Só com `conferir` (172): a tela completa segue trocando, como sempre. ⚠️ `FOR UPDATE`:
    sem ele, duas pessoas gravando juntas passariam as duas pela conferência.
    ⚠️ O mesmo número não é conflito: as duas contagens concordam.
    """
    cur.execute(
        """SELECT ii.qtd_contada, ii.contado_por, u.nome, p.nome AS produto, p.um_estoque
             FROM inventario_itens ii
             JOIN produtos p ON p.id = ii.id_produto
             LEFT JOIN usuarios u ON u.id = ii.contado_por
            WHERE ii.id_inventario = %s AND ii.id_produto = %s AND ii.id_local = %s
              FOR UPDATE OF ii""",
        (id_inventario, item.id_produto, id_local))
    r = cur.fetchone()
    if not r or r["qtd_contada"] is None or r["contado_por"] in (None, ctx.id_usuario):
        return
    atual = dec(r["qtd_contada"])
    if item.visto is not None and dec(item.visto) == atual:
        return
    if nova is not None and dec(nova) == atual:
        return
    raise HTTPException(
        status_code=409,
        detail=f"{r['nome']} já contou {r['produto']}: {float(atual):g} {r['um_estoque'] or ''}."
               .replace(" .", "."))


def _rotulo_do_recorte(inv: dict) -> str:
    """Como a contagem se chama quando não é de um local só.

    Prefere o nome que a pessoa deu; sem ele, descreve o recorte. "Contagem"
    sozinho não distingue duas na mesma lista.
    """
    if inv.get("nome"):
        return inv["nome"]
    partes = []
    if inv.get("filtro_setores"):
        partes.append("setores escolhidos")
    if inv.get("filtro_categorias"):
        partes.append("categorias escolhidas")
    if inv.get("filtro_tipos"):
        partes.append(", ".join(t.lower().replace("_", " ") for t in inv["filtro_tipos"]))
    if not partes:
        return "todos os locais"
    return "todos os locais · " + " · ".join(partes)


def _descrever(cur, inv: dict) -> dict:
    """Traduz os filtros gravados em nomes — a tela não remonta isso sozinha.

    ⚠️ Quem abre uma contagem de três meses atrás vê 40 produtos e precisa saber
    por que aqueles 40. Guardar só os ids e deixar o front resolver exigiria que
    ele carregasse setores e categorias inativos, ou apagados — e aí a explicação
    some justamente na contagem velha, que é a que ninguém lembra.
    """
    def nomes(tabela, ids):
        if not ids:
            return []
        cur.execute(f"SELECT nome FROM {tabela} WHERE id = ANY(%s) ORDER BY lower(nome)", (ids,))
        return [r["nome"] for r in cur.fetchall()]

    return {
        "locais": nomes("locais_estoque", inv.get("filtro_locais")),
        "setores": nomes("setores", inv.get("filtro_setores")),
        "categorias": nomes("categorias", inv.get("filtro_categorias")),
        "tipos": list(inv.get("filtro_tipos") or []),
    }


def _locais_da_contagem(cur, inv: dict) -> list[dict]:
    """Em que prateleiras se pode INCLUIR um produto achado fora da lista (096).

    A da contagem, se é uma só; as do recorte, se ele escolheu; e, numa contagem de
    setor ou categoria sem prateleira definida, as ativas da loja — o produto pode ter
    sido achado em qualquer canto que a contagem está percorrendo.
    """
    if inv.get("id_local"):
        ids = [inv["id_local"]]
    elif inv.get("filtro_locais"):
        ids = list(inv["filtro_locais"])
    else:
        ids = None
    cur.execute(
        """SELECT id, nome FROM locais_estoque
            WHERE id_unidade = %s AND ativo AND (%s::int[] IS NULL OR id = ANY(%s))
            ORDER BY principal DESC, lower(nome)""",
        (inv["id_unidade"], ids, ids),
    )
    return [dict(r) for r in cur.fetchall()]


def _avulsos(cur, id_inventario: int) -> list[dict]:
    """Os itens achados sem cadastro (175), com o produto que viraram (se já vinculados)."""
    cur.execute(
        """SELECT a.id, a.descricao, a.id_local, l.nome AS local, a.qtd_contada, a.um, a.qtd_pedir,
                  a.um_pedir, a.observacao, a.criado_em, uc.nome AS criado_por, a.id_produto,
                  p.nome AS produto, p.codigo AS codigo_produto, a.vinculado_em, uv.nome AS vinculado_por,
                  a.id_item, a.id_ordem_item, a.pedir_falha
             FROM inventario_avulsos a
             LEFT JOIN locais_estoque l ON l.id = a.id_local
             LEFT JOIN usuarios uc ON uc.id = a.criado_por
             LEFT JOIN usuarios uv ON uv.id = a.vinculado_por
             LEFT JOIN produtos p ON p.id = a.id_produto
            WHERE a.id_inventario = %s ORDER BY a.id""", (id_inventario,))
    return [dict(r) for r in cur.fetchall()]


def _montar(cur, id_inventario: int, ctx: Contexto) -> dict:
    cur.execute(
        """SELECT i.*, l.nome AS local_unico FROM inventarios i
             LEFT JOIN locais_estoque l ON l.id = i.id_local
            WHERE i.id = %s""",
        (id_inventario,),
    )
    inv = cur.fetchone()
    if not inv:
        raise HTTPException(status_code=404, detail="Inventário não encontrado")
    inv = dict(inv)
    inv["filtros"] = _descrever(cur, inv)
    # ⚠️ Sem local único, o campo `local` traz o recorte por extenso em vez de
    # ficar vazio: é o que aparece no cabeçalho da contagem e na lista, e uma
    # linha sem nada ali não diz o que se está contando.
    inv["local"] = inv.pop("local_unico", None) or _rotulo_do_recorte(inv)

    # Quem foi escalado. Lista vazia = qualquer um com a permissão de contar, e
    # a tela precisa dizer isso em vez de mostrar um espaço em branco.
    cur.execute(
        """SELECT c.id_usuario, u.nome FROM inventario_contadores c
             JOIN usuarios u ON u.id = c.id_usuario
            WHERE c.id_inventario = %s ORDER BY u.nome""",
        (id_inventario,),
    )
    inv["contadores"] = [dict(r) for r in cur.fetchall()]

    cur.execute(
        """SELECT t.id_usuario, u.nome, t.terminado_em FROM inventario_terminos t
             JOIN usuarios u ON u.id = t.id_usuario
            WHERE t.id_inventario = %s ORDER BY t.terminado_em""",
        (id_inventario,),
    )
    inv["terminos"] = [dict(r) for r in cur.fetchall()]

    cur.execute(
        """SELECT ii.id, ii.id_produto, p.codigo, p.nome AS produto, p.um_estoque,
                  ii.qtd_sistema, ii.qtd_contada, ii.custo_medio, ii.observacao,
                  ii.qtd_informada, ii.um_informada, ii.parcelas, ii.contado_em, u.nome AS contado_por,
                  c.nome AS categoria, se.nome AS setor, p.tipo,
                  ii.id_local, l.nome AS local, ii.incluido,
                  -- 🔑 (174) O mínimo do produto e o pedido para compra feito na contagem.
                  p.estoque_minimo, p.um_compra,
                  (p.tipo NOT IN ('PRODUZIDO', 'KIT')) AS comprado,
                  ii.qtd_pedir, ii.um_pedir, up.nome AS pedir_por, ii.id_ordem_item, ii.pedir_falha,
                  (coalesce(ii.qtd_contada, ii.qtd_sistema) - ii.qtd_sistema) AS diferenca,
                  -- Em que unidades este produto pode ser contado. Vai junto
                  -- para o celular não precisar de uma chamada por produto.
                  coalesce((SELECT json_agg(json_build_object('um', pu.um, 'fator', pu.fator)
                                              ORDER BY pu.fator)
                              FROM produto_unidades pu
                             WHERE pu.id_produto = p.id), '[]'::json) AS unidades
             FROM inventario_itens ii
             JOIN produtos p ON p.id = ii.id_produto
             LEFT JOIN usuarios u ON u.id = ii.contado_por
             LEFT JOIN usuarios up ON up.id = ii.pedir_por
             LEFT JOIN categorias c ON c.id = p.id_categoria
             LEFT JOIN setores se ON se.id = p.id_setor
             LEFT JOIN locais_estoque l ON l.id = ii.id_local
            WHERE ii.id_inventario = %s
            -- 🔑 (14/12/2026, pedido do dono) "ordenar por local de estoque, setor, categoria e produto, para
            -- facilitar a leitura" — a mesma ordem da folha impressa.
            ORDER BY lower(l.nome) NULLS LAST, lower(se.nome) NULLS LAST, lower(c.nome) NULLS LAST, lower(p.nome)""",
        (id_inventario,),
    )
    itens = [dict(r) for r in cur.fetchall()]

    inv["itens"] = itens
    inv["locais_da_contagem"] = _locais_da_contagem(cur, inv)
    inv["avulsos"] = _avulsos(cur, id_inventario)
    inv["total_itens"] = len(itens)
    inv["contados"] = sum(1 for i in itens if i["qtd_contada"] is not None)
    inv["diferenca_valor"] = float(
        sum(dec(i["diferenca"]) * dec(i["custo_medio"]) for i in itens)
    )

    # Contagem CEGA: enquanto está aberta, o esperado não sai do servidor.
    # Esconder só na tela não é esconder — o número estaria no JSON, na aba de
    # rede do navegador e na folha impressa. E o objetivo é justamente que quem
    # conta não saiba o que "deveria" dar.
    if inv.get("cega") and inv["status"] == "ABERTO":
        for i in itens:
            i["qtd_sistema"] = None
            i["diferenca"] = None
            i["custo_medio"] = None
        inv["diferenca_valor"] = None
    # 🔑 (169) Quem só conta vê QUANTIDADE, não dinheiro: o custo médio e a diferença em reais
    # iam para qualquer um com `estoque.inventario`. No servidor, como o sigilo da cega.
    if not ctx.ve_custo:
        for i in itens:
            i["custo_medio"] = None
        inv["diferenca_valor"] = None
    return inv


@router.get("", response_model=list[InventarioResponse])
def listar(limite: int = Query(default=100, ge=1, le=500),
           offset: int = Query(default=0, ge=0),
           # (172) A tela de tarefas mostra só as abertas.
           abertas: bool = False,
           resposta: Response = None,
           ctx: Contexto = Depends(_perm)) -> list[dict]:
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        # 🔑 **Quem só CONTA vê só o que pode contar.** Mostrar a lista inteira
        # para o conferente seria oferecer contagens que ele abre e não consegue
        # preencher — o 403 chegaria no primeiro número digitado, depois de ele
        # ter andado até a prateleira. Escala vazia continua valendo para todos.
        so_as_minhas = "estoque.inventario_criar" not in ctx.permissoes
        cur.execute(
            """SELECT i.id, i.nome, i.id_local, l.nome AS local_unico, i.data, i.status,
                      i.observacao, i.criado_em, i.fechado_em, i.cega,
                      i.filtro_locais, i.filtro_setores, i.filtro_categorias, i.filtro_tipos,
                      (SELECT count(*) FROM inventario_itens ii WHERE ii.id_inventario = i.id) AS total_itens,
                      (SELECT count(*) FROM inventario_itens ii
                        WHERE ii.id_inventario = i.id AND ii.qtd_contada IS NOT NULL) AS contados,
                      count(*) OVER () AS _total
                 FROM inventarios i
                 LEFT JOIN locais_estoque l ON l.id = i.id_local
                -- ⚠️ A listagem não filtrava por loja: com duas, a contagem de
                -- uma aparecia na tela da outra. Mesma correção que a de vendas
                -- já tinha precisado.
                WHERE i.id_unidade = %(u)s
                  AND (NOT %(abertas)s OR i.status = 'ABERTO')
                  AND (NOT %(so_minhas)s OR NOT EXISTS (
                        SELECT 1 FROM inventario_contadores c
                         WHERE c.id_inventario = i.id)
                       OR EXISTS (
                        SELECT 1 FROM inventario_contadores c
                         WHERE c.id_inventario = i.id AND c.id_usuario = %(eu)s))
                -- A aberta é a que se trabalha: as encerradas e canceladas vêm depois (172).
                ORDER BY (i.status = 'ABERTO') DESC, i.data DESC, i.id DESC
                LIMIT %(limite)s OFFSET %(offset)s""",
            {"u": id_unidade, "so_minhas": so_as_minhas, "eu": ctx.id_usuario,
             "limite": limite, "offset": offset, "abertas": abertas},
        )
        linhas = []
        for r in cur.fetchall():
            d = dict(r)
            # ⚠️ `LEFT JOIN`: contagem de vários locais não tem local único, e
            # o `JOIN` de antes a faria sumir da lista sem erro nenhum.
            d["local"] = d.pop("local_unico", None) or _rotulo_do_recorte(d)
            linhas.append(d)
    return com_total(linhas, resposta, offset)


@router.get("/previa")
def previa(
    locais: list[int] = Query(default=[]),
    setores: list[int] = Query(default=[]),
    categorias: list[int] = Query(default=[]),
    tipos: list[str] = Query(default=[]),
    ctx: Contexto = Depends(_perm_criar),
) -> dict:
    """Quantos itens este recorte traria — antes de abrir a contagem.

    ⚠️ Existe para ninguém abrir uma contagem de 2.000 linhas sem querer. Numa
    base real o filtro em branco traz o cadastro inteiro, e descobrir isso
    depois de abrir custa cancelar e recomeçar. Também avisa do choque com
    contagem aberta aqui, e não no meio do POST.
    """
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        pares = selecao.selecionar(cur, id_unidade, {
            "locais": locais, "setores": setores,
            "categorias": categorias, "tipos": tipos,
        })
        resumo = selecao.resumo(pares)
        choques = selecao.em_contagem_aberta(cur, pares)
    resumo["ja_em_contagem"] = [
        {"produto": c["produto"], "local": c["local"], "inventario": c["id_inventario"]}
        for c in choques[:10]
    ]
    resumo["ja_em_contagem_total"] = len(choques)
    return resumo


@router.get("/{id_inventario}", response_model=InventarioResponse)
def obter(id_inventario: int, ctx: Contexto = Depends(_perm)) -> dict:
    _conferir_loja_do_inventario(ctx, id_inventario)
    with get_cursor() as cur:
        return _montar(cur, id_inventario, ctx)


@router.post("", status_code=201)
def abrir(body: InventarioCreate, ctx: Contexto = Depends(_perm_criar)) -> dict:
    """Abre a contagem congelando o saldo de cada par produto × local, agora.

    Os quatro filtros combinam com E, e vazio quer dizer "todos". `id_local`
    continua aceito e vale como `locais = [ele]`: contar um lugar só é o caso
    comum, e nada do que já chamava esta API mudou.
    """
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)

        locais = list(body.locais)
        if body.id_local and body.id_local not in locais:
            locais.append(body.id_local)
        if locais:
            # 🔑 **Só local DESTA loja** (06/10/2026, bateria de duas lojas). Bastava
            # o local existir: com a matriz no seletor e uma prateleira da filial
            # no filtro, a contagem nascia como da matriz apontando para um local
            # que não é dela — e fechar lançaria o ajuste por lá.
            cur.execute(
                "SELECT id FROM locais_estoque WHERE id = ANY(%s) AND ativo AND id_unidade = %s",
                (locais, id_unidade),
            )
            achados = {r["id"] for r in cur.fetchall()}
            faltando = [l for l in locais if l not in achados]
            if faltando:
                raise HTTPException(
                    status_code=404,
                    detail=f"Local não encontrado: {', '.join(map(str, faltando))}",
                )

        filtros = {"locais": locais, "setores": body.setores,
                   "categorias": body.categorias, "tipos": body.tipos,
                   "produtos": body.produtos}
        pares = selecao.selecionar(cur, id_unidade, filtros)
        if not pares:
            raise HTTPException(
                status_code=400,
                detail=("Nenhum produto neste recorte. Confira os filtros — só entra o que "
                        "tem saldo ou já se moveu nos locais escolhidos."),
            )

        # ⚠️ **A guarda deixou de ser "um inventário aberto por local".** Com o
        # recorte, contar as bebidas e contar o hortifrúti do mesmo local ao
        # mesmo tempo é legítimo e não se atravessa. O que não pode é o MESMO
        # produto no MESMO local estar em duas contagens: as duas congelaram o
        # saldo, as duas lançariam ajuste, e a segunda desfaria a primeira.
        choques = selecao.em_contagem_aberta(cur, pares)
        if choques:
            quais = "; ".join(
                f"{c['produto']} em {c['local']} (contagem #{c['id_inventario']})"
                for c in choques[:3]
            )
            resto = f" e mais {len(choques) - 3}" if len(choques) > 3 else ""
            raise HTTPException(
                status_code=409,
                detail=(f"Já há contagem aberta com estes itens: {quais}{resto}. "
                        "Feche ou cancele a outra, ou estreite o filtro."),
            )

        # O local do cabeçalho só existe quando é UM: é o atalho de que o resto
        # do sistema depende, e mentir aqui faria o fechamento lançar tudo no
        # mesmo lugar.
        distintos = {p["id_local"] for p in pares}
        local_unico = distintos.pop() if len(distintos) == 1 else None

        cur.execute(
            """INSERT INTO inventarios (id_unidade, id_local, data, nome, observacao,
                                        id_usuario, cega, filtro_locais, filtro_setores,
                                        filtro_categorias, filtro_tipos)
               VALUES (%s, %s, coalesce(%s, current_date), %s, %s, %s, %s, %s, %s, %s, %s)
               RETURNING id""",
            (id_unidade, local_unico, body.data, (body.nome or "").strip() or None,
             body.observacao, ctx.id_usuario, body.cega,
             locais or None, body.setores or None,
             body.categorias or None, body.tipos or None),
        )
        novo = cur.fetchone()["id"]

        for par in pares:
            cur.execute(
                """INSERT INTO inventario_itens
                       (id_inventario, id_produto, id_local, qtd_sistema, custo_medio)
                   VALUES (%s, %s, %s, %s, %s)
                   ON CONFLICT (id_inventario, id_produto, id_local) DO NOTHING""",
                (novo, par["id_produto"], par["id_local"], par["quantidade"],
                 par["custo_medio"]),
            )

        # ⚠️ **Só quem existe e está ativo.** Escalar alguém desligado deixaria a
        # contagem com um dono que não entra no sistema — e a lista vazia, que
        # quer dizer "qualquer um", é o oposto do que se pediu.
        if body.contadores:
            cur.execute("SELECT id FROM usuarios WHERE id = ANY(%s) AND ativo",
                        (list(set(body.contadores)),))
            validos = [r["id"] for r in cur.fetchall()]
            if not validos:
                raise HTTPException(
                    400, "Nenhum dos usuários escolhidos para contar está ativo.")
            for id_u in validos:
                cur.execute(
                    """INSERT INTO inventario_contadores (id_inventario, id_usuario)
                       VALUES (%s, %s) ON CONFLICT DO NOTHING""", (novo, id_u))

        auditoria.registrar(cur, ctx.id_usuario, "inventario", novo, "abrir",
                            depois={"nome": body.nome, "itens": len(pares),
                                    "locais": locais, "setores": body.setores,
                                    "categorias": body.categorias, "tipos": body.tipos,
                                    "contadores": body.contadores})
        return _montar(cur, novo, ctx)


@router.put("/{id_inventario}/nome")
def renomear(id_inventario: int, body: InventarioRenomear,
             ctx: Contexto = Depends(_perm_criar)) -> dict:
    """Troca o nome da contagem. É rótulo: não mexe em item nem em razão.

    Vale também depois de fechada — quem quer achar "a contagem do Natal" seis
    meses depois não deveria depender de ter acertado o nome na abertura.
    """
    _conferir_loja_do_inventario(ctx, id_inventario)
    with get_cursor() as cur:
        cur.execute("SELECT nome FROM inventarios WHERE id = %s", (id_inventario,))
        antes = cur.fetchone()
        if not antes:
            raise HTTPException(status_code=404, detail="Inventário não encontrado")
        cur.execute("UPDATE inventarios SET nome = %s WHERE id = %s",
                    (body.nome.strip(), id_inventario))
        auditoria.registrar(cur, ctx.id_usuario, "inventario", id_inventario, "renomear",
                            antes={"nome": antes["nome"]}, depois={"nome": body.nome})
    return {"message": "Nome atualizado"}


@router.post("/{id_inventario}/terminei")
def terminei(id_inventario: int, ctx: Contexto = Depends(_perm)) -> dict:
    """Quem conta avisa que acabou (172). ⚠️ NÃO fecha: fechar é de quem tem `estoque.ajuste`."""
    _conferir_loja_do_inventario(ctx, id_inventario)
    with get_cursor() as cur:
        _exigir_contador(cur, id_inventario, ctx)
        cur.execute("SELECT status FROM inventarios WHERE id = %s FOR UPDATE", (id_inventario,))
        if cur.fetchone()["status"] != "ABERTO":
            raise HTTPException(status_code=400, detail="Esta contagem já foi encerrada.")
        cur.execute(
            """SELECT count(*) AS total, count(qtd_contada) AS contados
                 FROM inventario_itens WHERE id_inventario = %s""", (id_inventario,))
        n = cur.fetchone()
        if not n["contados"]:
            raise HTTPException(status_code=400, detail="Nenhum produto foi contado ainda.")
        cur.execute(
            """INSERT INTO inventario_terminos (id_inventario, id_usuario) VALUES (%s, %s)
               ON CONFLICT (id_inventario, id_usuario) DO UPDATE SET terminado_em = now()""",
            (id_inventario, ctx.id_usuario))
        faltam = n["total"] - n["contados"]
        auditoria.registrar(cur, ctx.id_usuario, "inventario", id_inventario, "terminei",
                            depois={"contados": n["contados"], "faltam": faltam})
    return {"faltam": faltam, "message": "Pronto! O gestor vê que você terminou e fecha a contagem."}


@router.put("/{id_inventario}/contagem")
def contar(id_inventario: int, body: ContagemRequest,
           # 🔑 (172) `enxuta`: devolve só as linhas gravadas e o andamento. A resposta inteira
           # tem cerca de 400 bytes por produto da contagem, A CADA número digitado.
           enxuta: bool = False, ctx: Contexto = Depends(_perm)) -> dict:
    """Grava a contagem. Ainda não mexe no razão — isso é no fechamento."""
    _conferir_loja_do_inventario(ctx, id_inventario)
    with get_cursor() as cur:
        _exigir_contador(cur, id_inventario, ctx)
        cur.execute("SELECT status, id_local FROM inventarios WHERE id = %s", (id_inventario,))
        inv = cur.fetchone()
        if not inv:
            raise HTTPException(status_code=404, detail="Inventário não encontrado")
        if inv["status"] != "ABERTO":
            raise HTTPException(status_code=400, detail="Inventário já fechado.")

        ums = custos._carregar_ums(cur)
        locais_do_item = _locais_por_produto(cur, id_inventario)
        gravados: set[tuple[int, int]] = set()
        for item in body.itens:
            # A pessoa conta na embalagem que está na mão; o sistema guarda na
            # unidade de estoque. A conversão é a MESMA da ficha e da nota.
            convertida, informada, um_informada = item.qtd_contada, None, None
            parcelas = None
            p = None

            def _produto():
                cur.execute("SELECT um_estoque, nome FROM produtos WHERE id = %s",
                            (item.id_produto,))
                achado = cur.fetchone()
                if not achado:
                    raise HTTPException(status_code=404,
                                        detail=f"Produto {item.id_produto} não encontrado")
                return achado

            def _converter(qtd, um):
                c, _como = custos.converter_para_estoque(
                    cur, dec(qtd), item.id_produto, um, p["um_estoque"], ums)
                if c is None:
                    raise HTTPException(
                        status_code=400,
                        detail=(f"{p['nome']}: {um} não converte para "
                                f"{p['um_estoque'] or '?'}. Cadastre esta unidade de compra "
                                f"no produto."),
                    )
                return c

            if item.parcelas is not None:
                # 🔑 **Em parcelas** (135): "3 UN + 948 ML". Cada uma pela MESMA
                # conversão, e a soma é a contagem. Uma parcela só grava como a
                # contagem de sempre — `parcelas` fica para quando são várias.
                p = _produto()
                if not item.parcelas:
                    convertida = None
                elif len(item.parcelas) == 1:
                    um1 = (item.parcelas[0].um or p["um_estoque"] or "").upper() or None
                    convertida = _converter(item.parcelas[0].qtd, um1)
                    informada, um_informada = item.parcelas[0].qtd, um1
                else:
                    convertida = dec(0)
                    parcelas = []
                    for parc in item.parcelas:
                        um_p = (parc.um or p["um_estoque"] or "").upper() or None
                        convertida += _converter(parc.qtd, um_p)
                        parcelas.append({"qtd": parc.qtd, "um": um_p})
            elif item.qtd_contada is not None and item.um:
                p = _produto()
                convertida = _converter(item.qtd_contada, item.um)
                informada, um_informada = item.qtd_contada, item.um.upper()

            # ⚠️ **De que prateleira é este número?** Com o recorte, o mesmo
            # café pode estar na câmara e no seco: são duas linhas, e gravar na
            # errada esconderia a diferença de uma e inventaria a da outra. O
            # local vem do pedido quando a tela o manda; se não vier e o produto
            # tiver uma linha só, é aquela; com duas, o servidor recusa em vez
            # de escolher.
            id_local = _local_do_item(item, locais_do_item, inv["id_local"])
            gravados.add((item.id_produto, id_local))
            if item.conferir:
                _conferir_outra_contagem(cur, id_inventario, item, id_local, convertida, ctx)

            cur.execute(
                """INSERT INTO inventario_itens (id_inventario, id_produto, id_local,
                                                 qtd_sistema, custo_medio, qtd_contada,
                                                 qtd_informada, um_informada, parcelas,
                                                 observacao, contado_em, contado_por)
                   SELECT %s, %s, %s, coalesce(s.quantidade, 0), coalesce(s.custo_medio, 0),
                          %s, %s, %s, %s, %s, now(), %s
                     FROM (SELECT 1) x
                     LEFT JOIN estoque_saldos s
                            ON s.id_produto = %s AND s.id_local = %s
                   ON CONFLICT (id_inventario, id_produto, id_local) DO UPDATE
                       SET qtd_contada = EXCLUDED.qtd_contada,
                           qtd_informada = EXCLUDED.qtd_informada,
                           um_informada = EXCLUDED.um_informada,
                           parcelas = EXCLUDED.parcelas,
                           observacao = EXCLUDED.observacao,
                           contado_em = now(),
                           contado_por = EXCLUDED.contado_por""",
                (id_inventario, item.id_produto, id_local, convertida, informada,
                 um_informada, Json(parcelas) if parcelas else None, item.observacao, ctx.id_usuario, item.id_produto, id_local),
            )
        tudo = _montar(cur, id_inventario, ctx)
    if not enxuta:
        return tudo
    return {"contados": tudo["contados"], "total_itens": tudo["total_itens"],
            "itens": [i for i in tudo["itens"] if (i["id_produto"], i["id_local"]) in gravados]}


@router.get("/{id_inventario}/folha-papel.pdf")
def folha_papel(id_inventario: int, ctx: Contexto = Depends(_perm)) -> Response:
    """O endereço antigo da folha de contar no papel (174): a de contagem, em PDF."""
    return folha(id_inventario, "pdf", "contagem", ctx)


@router.get("/{id_inventario}/folha")
def folha(id_inventario: int, formato: str = "pdf", tipo: str = "contagem",
          ctx: Contexto = Depends(_perm)) -> Response:
    """A folha para contar no papel (174): local, setor, categoria, produto, mínimo, unidade e os espaços em branco.

    🔑 (14/12/2026, pedido do dono) A ÚNICA impressão da contagem: em PDF ou planilha (`formato` pdf|csv), e de
    contagem ou de AJUSTE (`tipo`), que acrescenta as unidades de estoque e de compra e a linha do que falta no
    cadastro. ⚠️ Nunca traz o saldo do sistema (serve à contagem cega). A loja se confere como nas outras rotas.
    """
    if formato not in ("pdf", "csv"):
        raise HTTPException(status_code=422, detail="Formato: pdf ou csv.")
    from services import inventario_folha as _folha
    if tipo not in _folha.TIPOS:
        raise HTTPException(status_code=422, detail="Tipo: contagem ou ajuste.")
    from services import exportacao_catalogo, inventario_folha
    _conferir_loja_do_inventario(ctx, id_inventario)
    with get_cursor() as cur:
        cur.execute("""SELECT i.data, i.nome, l.nome AS local_unico, i.filtro_setores, i.filtro_categorias,
                              i.filtro_tipos
                         FROM inventarios i LEFT JOIN locais_estoque l ON l.id = i.id_local
                        WHERE i.id = %s""", (id_inventario,))
        inv = dict(cur.fetchone())
        itens = inventario_folha.itens_da_folha(cur, id_inventario)
        timbre = exportacao_catalogo.papel_timbrado(cur)
        auditoria.registrar(cur, ctx.id_usuario, "exportacao", f"inventario-{id_inventario}",
                            "imprimir_folha_papel", depois={"linhas": len(itens), "formato": formato, "tipo": tipo})
    rotulo = inv["local_unico"] or _rotulo_do_recorte(inv)
    titulo = f"Contagem #{id_inventario} — {inv['nome'] or rotulo}"
    nome = f"contagem-{id_inventario}-{'ajuste' if tipo == 'ajuste' else 'papel'}"
    if formato == "csv":
        return Response(inventario_folha.csv(titulo, itens, tipo).encode("utf-8"), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{nome}.csv"'})
    conteudo = inventario_folha.pdf(titulo, inv["data"], itens, timbre, ctx.nome, tipo)
    return Response(conteudo, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="{nome}.pdf"'})


@router.put("/{id_inventario}/pedir")
def pedir(id_inventario: int, body: PedirNaContagem, ctx: Contexto = Depends(_perm)) -> dict:
    """Pede para compra na linha da contagem (174). Só vira ordem de compra ao FECHAR.

    🔑 Pedido do dono (02/12/2026). Quem conta pede: é quem está vendo a prateleira vazia.
    ⚠️ Só produto que se COMPRA (a regra da ordem de compra) e numa unidade em que ele se pede;
    quantidade nula ou zero desfaz. Devolve só a linha (a tela não recarrega a contagem inteira).
    """
    _conferir_loja_do_inventario(ctx, id_inventario)
    with get_cursor() as cur:
        _exigir_contador(cur, id_inventario, ctx)
        cur.execute("SELECT status FROM inventarios WHERE id = %s", (id_inventario,))
        inv = cur.fetchone()
        if not inv:
            raise HTTPException(status_code=404, detail="Inventário não encontrado")
        if inv["status"] != "ABERTO":
            raise HTTPException(status_code=400, detail="Inventário já fechado.")
        cur.execute("""SELECT id FROM inventario_itens
                        WHERE id_inventario = %s AND id_produto = %s AND id_local = %s FOR UPDATE""",
                    (id_inventario, body.id_produto, body.id_local))
        if not cur.fetchone():
            raise HTTPException(status_code=404, detail="Este produto não está nesta contagem, neste local.")
        if not body.quantidade:
            cur.execute("""UPDATE inventario_itens SET qtd_pedir = NULL, um_pedir = NULL, pedir_por = NULL,
                                  pedir_em = NULL
                            WHERE id_inventario = %s AND id_produto = %s AND id_local = %s""",
                        (id_inventario, body.id_produto, body.id_local))
        else:
            produto = ordens_compra._produto(cur, body.id_produto)
            ordens_compra._exigir_comprado(produto)
            um = ordens_compra._sigla(cur, body.um or produto["um_compra"] or produto["um_estoque"] or "",
                                      produto)
            cur.execute("""UPDATE inventario_itens SET qtd_pedir = %s, um_pedir = %s, pedir_por = %s,
                                  pedir_em = now()
                            WHERE id_inventario = %s AND id_produto = %s AND id_local = %s""",
                        (dec(body.quantidade), um, ctx.id_usuario, id_inventario, body.id_produto,
                         body.id_local))
        tudo = _montar(cur, id_inventario, ctx)
    linha = next(i for i in tudo["itens"]
                 if i["id_produto"] == body.id_produto and i["id_local"] == body.id_local)
    return {"item": linha}


def _gerar_pedidos(cur, id_unidade: int, id_inventario: int, ctx: Contexto) -> tuple[int, list[str]]:
    """Os pedidos da contagem viram itens da ordem de compra (174). Devolve (quantos, falhas).

    🔑 Soma no pedido aberto do mesmo produto e unidade (`adicionar_lote`), e quem PEDIU fica como
    autor. A situação segue quem FECHA: com `compras.ordem_aprovar`, já vai para "A comprar"
    (fechar a contagem é a revisão); sem, aguarda aprovação.
    ⚠️ Um pedido que não entra (produto inativo, unidade que não se pede mais) NÃO impede o
    fechamento: o razão já foi acertado. A linha guarda o motivo e a resposta diz quais.
    """
    cur.execute("""SELECT ii.id, ii.id_produto, ii.qtd_pedir, ii.um_pedir, ii.pedir_por, p.nome
                     FROM inventario_itens ii JOIN produtos p ON p.id = ii.id_produto
                    WHERE ii.id_inventario = %s AND ii.qtd_pedir IS NOT NULL AND ii.id_ordem_item IS NULL
                    ORDER BY ii.id""", (id_inventario,))
    pendentes = [dict(r) for r in cur.fetchall()]
    pode_aprovar = ctx.pode("compras.ordem_aprovar")
    feitos, falhas = 0, []
    for r in pendentes:
        cur.execute("SAVEPOINT pedido_da_contagem")
        try:
            res = ordens_compra.adicionar_lote(cur, id_unidade, r["pedir_por"], [{
                "id_produto": r["id_produto"], "quantidade": r["qtd_pedir"], "um": r["um_pedir"],
                "observacao": f"Inventário #{id_inventario}", "urgencia": "SEMANA"}], pode_aprovar)
        except HTTPException as e:
            cur.execute("ROLLBACK TO SAVEPOINT pedido_da_contagem")
            motivo = str(e.detail)[:300]
            cur.execute("UPDATE inventario_itens SET pedir_falha = %s WHERE id = %s", (motivo, r["id"]))
            falhas.append(f"{r['nome']}: {motivo}")
            continue
        cur.execute("RELEASE SAVEPOINT pedido_da_contagem")
        cur.execute("UPDATE inventario_itens SET id_ordem_item = %s, pedir_falha = NULL WHERE id = %s",
                    (res["ids"][0], r["id"]))
        feitos += 1
    # 🔑 (175) Os itens SEM CADASTRO pedidos vão em texto livre (a ordem aceita desde a 158).
    cur.execute("""SELECT id, descricao, qtd_pedir, um_pedir, criado_por FROM inventario_avulsos
                    WHERE id_inventario = %s AND qtd_pedir IS NOT NULL AND id_produto IS NULL
                      AND id_ordem_item IS NULL ORDER BY id""", (id_inventario,))
    for r in [dict(x) for x in cur.fetchall()]:
        cur.execute("SAVEPOINT pedido_sem_cadastro")
        try:
            res = ordens_compra.adicionar(cur, id_unidade, r["criado_por"], {
                "descricao_livre": r["descricao"], "quantidade": r["qtd_pedir"], "um": r["um_pedir"],
                "observacao": f"Inventário #{id_inventario}", "urgencia": "SEMANA"}, pode_aprovar)
        except HTTPException as e:
            cur.execute("ROLLBACK TO SAVEPOINT pedido_sem_cadastro")
            motivo = str(e.detail)[:300]
            cur.execute("UPDATE inventario_avulsos SET pedir_falha = %s WHERE id = %s", (motivo, r["id"]))
            falhas.append(f"{r['descricao']}: {motivo}")
            continue
        cur.execute("RELEASE SAVEPOINT pedido_sem_cadastro")
        cur.execute("UPDATE inventario_avulsos SET id_ordem_item = %s, pedir_falha = NULL WHERE id = %s",
                    (res["id"], r["id"]))
        feitos += 1
    return feitos, falhas


def _contagem_aberta(cur, id_inventario: int, ctx: Contexto) -> dict:
    _exigir_contador(cur, id_inventario, ctx)
    cur.execute("SELECT * FROM inventarios WHERE id = %s FOR UPDATE", (id_inventario,))
    inv = cur.fetchone()
    if not inv:
        raise HTTPException(status_code=404, detail="Inventário não encontrado")
    inv = dict(inv)
    if inv["status"] != "ABERTO":
        raise HTTPException(status_code=400, detail="Inventário já fechado.")
    return inv


def _dados_do_avulso(cur, inv: dict, body: ItemSemCadastro) -> dict:
    """Confere local e unidades do item sem cadastro. Sem produto, a unidade só precisa existir."""
    permitidos = {l["id"] for l in _locais_da_contagem(cur, inv)}
    id_local = body.id_local or (next(iter(permitidos)) if len(permitidos) == 1 else None)
    if not id_local:
        raise HTTPException(status_code=400, detail="Diga em que prateleira o item foi achado.")
    if id_local not in permitidos:
        raise HTTPException(status_code=400, detail="Esta prateleira não faz parte desta contagem.")
    contada = body.qtd_contada
    um = ordens_compra._sigla(cur, body.um, None) if (contada is not None and body.um) else None
    if contada is not None and not um:
        raise HTTPException(status_code=400, detail="Diga em que unidade foi contado.")
    pedir = body.qtd_pedir or None
    um_pedir = ordens_compra._sigla(cur, body.um_pedir or body.um or "", None) if pedir else None
    if pedir and not um_pedir:
        raise HTTPException(status_code=400, detail="Diga em que unidade pedir.")
    return {"descricao": " ".join(body.descricao.split()), "id_local": id_local,
            "qtd_contada": dec(contada) if contada is not None else None, "um": um,
            "qtd_pedir": dec(pedir) if pedir else None, "um_pedir": um_pedir,
            "observacao": (body.observacao or "").strip() or None}


@router.post("/{id_inventario}/avulsos", response_model=InventarioResponse, status_code=201)
def incluir_sem_cadastro(id_inventario: int, body: ItemSemCadastro, ctx: Contexto = Depends(_perm)) -> dict:
    """Um item achado que NÃO está no cadastro (175): a descrição, a contagem e, se quiser, o pedido.

    🔑 Pedido do dono (02/12/2026): "colocaria somente uma descrição para posterior ajuste/cadastro".
    ⚠️ Não mexe no estoque (não há produto). Ao fechar, o pedido vai para a ordem em texto livre.
    """
    _conferir_loja_do_inventario(ctx, id_inventario)
    with get_cursor() as cur:
        inv = _contagem_aberta(cur, id_inventario, ctx)
        d = _dados_do_avulso(cur, inv, body)
        cur.execute(
            """INSERT INTO inventario_avulsos (id_inventario, id_local, descricao, qtd_contada, um, qtd_pedir,
                                               um_pedir, observacao, criado_por)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
            (id_inventario, d["id_local"], d["descricao"], d["qtd_contada"], d["um"], d["qtd_pedir"],
             d["um_pedir"], d["observacao"], ctx.id_usuario))
        novo = cur.fetchone()["id"]
        auditoria.registrar(cur, ctx.id_usuario, "inventario", id_inventario, "incluir_sem_cadastro",
                            depois={"avulso": novo, "descricao": d["descricao"]})
        return _montar(cur, id_inventario, ctx)


def _avulso(cur, id_inventario: int, id_avulso: int) -> dict:
    cur.execute("SELECT * FROM inventario_avulsos WHERE id = %s AND id_inventario = %s FOR UPDATE",
                (id_avulso, id_inventario))
    a = cur.fetchone()
    if not a:
        raise HTTPException(status_code=404, detail="Item sem cadastro não encontrado nesta contagem.")
    return dict(a)


@router.put("/{id_inventario}/avulsos/{id_avulso}", response_model=InventarioResponse)
def corrigir_sem_cadastro(id_inventario: int, id_avulso: int, body: ItemSemCadastro,
                          ctx: Contexto = Depends(_perm)) -> dict:
    """Corrige descrição, local, contagem ou pedido do item sem cadastro (só antes de vincular)."""
    _conferir_loja_do_inventario(ctx, id_inventario)
    with get_cursor() as cur:
        inv = _contagem_aberta(cur, id_inventario, ctx)
        a = _avulso(cur, id_inventario, id_avulso)
        if a["id_produto"]:
            raise HTTPException(status_code=409, detail="Este item já foi vinculado a um produto: conte na linha dele.")
        d = _dados_do_avulso(cur, inv, body)
        cur.execute(
            """UPDATE inventario_avulsos SET descricao = %s, id_local = %s, qtd_contada = %s, um = %s,
                      qtd_pedir = %s, um_pedir = %s, observacao = %s, atualizado_em = now()
                WHERE id = %s""",
            (d["descricao"], d["id_local"], d["qtd_contada"], d["um"], d["qtd_pedir"], d["um_pedir"],
             d["observacao"], id_avulso))
        return _montar(cur, id_inventario, ctx)


@router.delete("/{id_inventario}/avulsos/{id_avulso}", response_model=InventarioResponse)
def tirar_sem_cadastro(id_inventario: int, id_avulso: int, ctx: Contexto = Depends(_perm)) -> dict:
    _conferir_loja_do_inventario(ctx, id_inventario)
    with get_cursor() as cur:
        _contagem_aberta(cur, id_inventario, ctx)
        a = _avulso(cur, id_inventario, id_avulso)
        if a["id_produto"]:
            raise HTTPException(status_code=409, detail="Este item já foi vinculado a um produto.")
        cur.execute("DELETE FROM inventario_avulsos WHERE id = %s", (id_avulso,))
        auditoria.registrar(cur, ctx.id_usuario, "inventario", id_inventario, "tirar_sem_cadastro",
                            antes={"descricao": a["descricao"]})
        return _montar(cur, id_inventario, ctx)


@router.post("/{id_inventario}/avulsos/{id_avulso}/vincular", response_model=InventarioResponse)
def vincular_sem_cadastro(id_inventario: int, id_avulso: int, body: VincularSemCadastro,
                          ctx: Contexto = Depends(_perm)) -> dict:
    """O ajuste posterior (175): o item sem cadastro passa a ser um produto.

    🔑 **Contagem ABERTA**: vira uma linha normal da contagem (marcada como incluída), com o que se contou
    convertido para a unidade de estoque e o pedido de compra junto; o fechamento acerta o razão.
    🔑 **Fechada**: só registra qual produto ele virou (o razão não se mexe depois do fechamento; para
    acertar o estoque, um ajuste ou uma entrada). Se o pedido dele foi para a ordem em texto livre e ainda
    está sem produto, o item da ordem é vinculado junto.
    """
    _conferir_loja_do_inventario(ctx, id_inventario)
    with get_cursor() as cur:
        _exigir_contador(cur, id_inventario, ctx)
        cur.execute("SELECT * FROM inventarios WHERE id = %s FOR UPDATE", (id_inventario,))
        inv = dict(cur.fetchone())
        a = _avulso(cur, id_inventario, id_avulso)
        if a["id_produto"]:
            raise HTTPException(status_code=409, detail="Este item já foi vinculado.")
        cur.execute("SELECT id, nome, ativo, controla_estoque, um_estoque, tipo FROM produtos WHERE id = %s",
                    (body.id_produto,))
        p = cur.fetchone()
        if not p:
            raise HTTPException(status_code=404, detail="Produto não encontrado.")
        if not p["ativo"]:
            raise HTTPException(status_code=409, detail=f"{p['nome']} está inativo.")
        id_item = None
        if inv["status"] == "ABERTO":
            if not p["controla_estoque"]:
                raise HTTPException(status_code=400,
                                    detail=f"{p['nome']} não controla estoque: não entra em contagem.")
            convertida, informada, um_informada = None, None, None
            if a["qtd_contada"] is not None:
                ums = custos._carregar_ums(cur)
                convertida, _como = custos.converter_para_estoque(cur, dec(a["qtd_contada"]), p["id"], a["um"],
                                                                  p["um_estoque"], ums)
                if convertida is None:
                    raise HTTPException(status_code=400,
                                        detail=f"O que foi contado está em {a['um']}, que não converte para "
                                               f"{p['um_estoque'] or '?'} em {p['nome']}. Cadastre a unidade no "
                                               "produto, ou corrija a contagem antes de vincular.")
                informada, um_informada = a["qtd_contada"], a["um"]
            um_pedir = None
            if a["qtd_pedir"]:
                produto = ordens_compra._produto(cur, p["id"])
                ordens_compra._exigir_comprado(produto)
                um_pedir = ordens_compra._sigla(cur, a["um_pedir"], produto)
            cur.execute(
                """INSERT INTO inventario_itens (id_inventario, id_produto, id_local, qtd_sistema, custo_medio,
                                                 qtd_contada, qtd_informada, um_informada, contado_em,
                                                 contado_por, incluido, observacao, qtd_pedir, um_pedir,
                                                 pedir_por, pedir_em)
                   SELECT %s, %s, %s, coalesce(s.quantidade, 0), coalesce(s.custo_medio, 0), %s, %s, %s,
                          CASE WHEN %s::numeric IS NOT NULL THEN now() END,
                          CASE WHEN %s::numeric IS NOT NULL THEN %s::int END, true, %s, %s, %s,
                          CASE WHEN %s::numeric IS NOT NULL THEN %s::int END,
                          CASE WHEN %s::numeric IS NOT NULL THEN now() END
                     FROM (SELECT 1) x
                     LEFT JOIN estoque_saldos s ON s.id_produto = %s AND s.id_local = %s
                   ON CONFLICT (id_inventario, id_produto, id_local) DO NOTHING RETURNING id""",
                (id_inventario, p["id"], a["id_local"], convertida, informada, um_informada,
                 convertida, convertida, a["criado_por"], f"Sem cadastro: {a['descricao']}"[:300],
                 a["qtd_pedir"] if um_pedir else None, um_pedir,
                 a["qtd_pedir"] if um_pedir else None, a["criado_por"],
                 a["qtd_pedir"] if um_pedir else None,
                 p["id"], a["id_local"]))
            novo = cur.fetchone()
            if not novo:
                raise HTTPException(status_code=409,
                                    detail=f"{p['nome']} já está nesta contagem, neste local: some a quantidade "
                                           "na linha dele e tire este item.")
            id_item = novo["id"]
        elif a["id_ordem_item"]:
            cur.execute("SAVEPOINT vincular_ordem")
            try:
                ordens_compra.vincular(cur, inv["id_unidade"], a["id_ordem_item"], ctx.id_usuario, True, True,
                                       p["id"], None)
                cur.execute("RELEASE SAVEPOINT vincular_ordem")
            except HTTPException:
                cur.execute("ROLLBACK TO SAVEPOINT vincular_ordem")
        cur.execute("""UPDATE inventario_avulsos SET id_produto = %s, id_item = %s, vinculado_em = now(),
                              vinculado_por = %s WHERE id = %s""", (p["id"], id_item, ctx.id_usuario, id_avulso))
        auditoria.registrar(cur, ctx.id_usuario, "inventario", id_inventario, "vincular_sem_cadastro",
                            depois={"avulso": id_avulso, "descricao": a["descricao"], "id_produto": p["id"],
                                    "virou_linha": bool(id_item)})
        return _montar(cur, id_inventario, ctx)


@router.post("/{id_inventario}/incluir", response_model=InventarioResponse)
def incluir(id_inventario: int, body: IncluirItemRequest,
            ctx: Contexto = Depends(_perm)) -> dict:
    """Inclui na contagem um produto achado na prateleira que não estava na lista.

    🔑 **Pedido do dono (26/09/2026):** *"ao realizar um inventário de um setor, e for
    encontrado um produto que não estava no inventário ou não estava naquele setor, como
    proceder? … pode incluir."* A lista nasce do recorte na abertura; o que se acha
    depois entra por aqui, com o saldo que o sistema tinha NAQUELA prateleira (quase
    sempre zero) e marcado `incluido`. A quantidade se digita como nos outros itens.
    ⚠️ **Quem conta pode incluir** (`estoque.inventario`, escalado): é quem está na
    frente da prateleira. Montar a contagem continua sendo outra chave.
    ⚠️ **A prateleira tem de ser da contagem** — incluir de outra seria contar um lugar
    que ninguém está percorrendo.
    ⚠️ No fechamento, a sobra entra pelo custo MÉDIO do produto (nunca zero), como todo
    ajuste de inventário.
    """
    _conferir_loja_do_inventario(ctx, id_inventario)
    with get_cursor() as cur:
        _exigir_contador(cur, id_inventario, ctx)
        cur.execute("SELECT * FROM inventarios WHERE id = %s", (id_inventario,))
        inv = cur.fetchone()
        if not inv:
            raise HTTPException(status_code=404, detail="Inventário não encontrado")
        inv = dict(inv)
        if inv["status"] != "ABERTO":
            raise HTTPException(status_code=400, detail="Inventário já fechado.")
        permitidos = {l["id"]: l["nome"] for l in _locais_da_contagem(cur, inv)}
        id_local = body.id_local or (next(iter(permitidos)) if len(permitidos) == 1 else None)
        if not id_local:
            raise HTTPException(status_code=400,
                                detail="Diga em que prateleira o produto foi achado.")
        if id_local not in permitidos:
            raise HTTPException(status_code=400,
                                detail="Esta prateleira não faz parte desta contagem.")
        cur.execute("SELECT nome, ativo, controla_estoque FROM produtos WHERE id = %s",
                    (body.id_produto,))
        p = cur.fetchone()
        if not p:
            raise HTTPException(status_code=404, detail="Produto não encontrado.")
        if not p["ativo"] or not p["controla_estoque"]:
            raise HTTPException(
                status_code=400,
                detail=f"{p['nome']} não controla estoque (ou está inativo): não entra em contagem.")
        cur.execute(
            """INSERT INTO inventario_itens (id_inventario, id_produto, id_local, qtd_sistema,
                                             custo_medio, incluido)
               SELECT %s, %s, %s, coalesce(s.quantidade, 0), coalesce(s.custo_medio, 0), true
                 FROM (SELECT 1) x
                 LEFT JOIN estoque_saldos s ON s.id_produto = %s AND s.id_local = %s
               ON CONFLICT (id_inventario, id_produto, id_local) DO NOTHING
               RETURNING id""",
            (id_inventario, body.id_produto, id_local, body.id_produto, id_local),
        )
        if not cur.fetchone():
            raise HTTPException(
                status_code=409,
                detail=f"{p['nome']} já está nesta contagem, em {permitidos[id_local]}.")
        auditoria.registrar(cur, ctx.id_usuario, "inventario", id_inventario, "incluir_item",
                            depois={"id_produto": body.id_produto, "id_local": id_local})
        return _montar(cur, id_inventario, ctx)


@router.post("/{id_inventario}/fechar")
def fechar(id_inventario: int, ctx: Contexto = Depends(requer_permissao("estoque.ajuste"))) -> dict:
    """Fecha e acerta o razão: cada diferença vira um movimento de ajuste."""
    _conferir_loja_do_inventario(ctx, id_inventario)
    with get_cursor() as cur:
        # 🔑 **`FOR UPDATE`, senão "já fechado" não é guarda nenhuma.** Dois
        # fechamentos simultâneos leem ABERTO os dois e cada diferença vira DOIS
        # movimentos de ajuste no razão — que é append-only, e um ajuste de
        # inventário duplicado é justamente o que ninguém percebe: ele tem cara
        # de acerto legítimo. Mesma lição de `transferencias._remessa`.
        cur.execute(
            "SELECT id_unidade, id_local, status FROM inventarios WHERE id = %s FOR UPDATE",
            (id_inventario,),
        )
        inv = cur.fetchone()
        if not inv:
            raise HTTPException(status_code=404, detail="Inventário não encontrado")
        if inv["status"] != "ABERTO":
            raise HTTPException(status_code=400, detail="Inventário já fechado.")

        # ⚠️ O local vem do ITEM, não do cabeçalho: numa contagem de vários
        # locais o cabeçalho não tem um, e lançar tudo no mesmo lugar sumiria
        # com o estoque de todos os outros.
        cur.execute(
            """SELECT id_produto, id_local, qtd_sistema, qtd_contada FROM inventario_itens
                WHERE id_inventario = %s AND qtd_contada IS NOT NULL""",
            (id_inventario,),
        )
        itens = [dict(r) for r in cur.fetchall()]
        # (175) Uma contagem só de itens sem cadastro também fecha (não acerta razão, mas gera os pedidos).
        cur.execute("SELECT 1 FROM inventario_avulsos WHERE id_inventario = %s LIMIT 1", (id_inventario,))
        if not itens and not cur.fetchone():
            raise HTTPException(status_code=400, detail="Nenhum item contado.")

        ajustes, valor = 0, 0.0
        for item in itens:
            # O saldo do sistema pode ter mudado depois da abertura: o ajuste
            # olha o saldo de AGORA, senão o inventário desfaz movimento válido.
            cur.execute(
                """SELECT quantidade FROM estoque_saldos
                    WHERE id_unidade = %s AND id_local = %s AND id_produto = %s""",
                (inv["id_unidade"], item["id_local"] or inv["id_local"], item["id_produto"]),
            )
            linha = cur.fetchone()
            atual = dec(linha["quantidade"]) if linha else dec(0)
            diferenca = dec(item["qtd_contada"]) - atual
            if diferenca == 0:
                continue
            r = motor.lancar(
                cur, id_unidade=inv["id_unidade"],
                id_local=item["id_local"] or inv["id_local"],
                id_produto=item["id_produto"],
                tipo="AJUSTE_INVENTARIO_ENTRADA" if diferenca > 0 else "AJUSTE_INVENTARIO_SAIDA",
                quantidade=abs(diferenca), origem_tipo="INVENTARIO", origem_id=id_inventario,
                observacao=f"Inventário #{id_inventario}", id_usuario=ctx.id_usuario,
            )
            ajustes += 1
            valor += float(r["custo_total"]) * (1 if diferenca > 0 else -1)

        # 🔑 (174) O que se pediu na contagem vira ordem de compra.
        pedidos, falhas = _gerar_pedidos(cur, inv["id_unidade"], id_inventario, ctx)

        cur.execute(
            """UPDATE inventarios SET status = 'FECHADO', fechado_em = now(), fechado_por = %s
                WHERE id = %s""",
            (ctx.id_usuario, id_inventario),
        )
        auditoria.registrar(cur, ctx.id_usuario, "inventario", id_inventario, "fechar",
                            depois={"ajustes": ajustes, "valor": round(valor, 2),
                                    "pedidos_de_compra": pedidos, "pedidos_que_falharam": len(falhas)})
    return {"message": f"Inventário fechado com {ajustes} ajuste(s)",
            "ajustes": ajustes, "diferenca_valor": round(valor, 2),
            "pedidos_de_compra": pedidos, "pedidos_que_falharam": falhas}


@router.delete("/{id_inventario}")
def cancelar(id_inventario: int, ctx: Contexto = Depends(_perm_criar)) -> dict:
    _conferir_loja_do_inventario(ctx, id_inventario)
    with get_cursor() as cur:
        cur.execute("SELECT status FROM inventarios WHERE id = %s", (id_inventario,))
        inv = cur.fetchone()
        if not inv:
            raise HTTPException(status_code=404, detail="Inventário não encontrado")
        if inv["status"] == "FECHADO":
            raise HTTPException(
                status_code=400,
                detail="Inventário fechado não se cancela — os ajustes já estão no razão.",
            )
        cur.execute("UPDATE inventarios SET status = 'CANCELADO' WHERE id = %s", (id_inventario,))
        auditoria.registrar(cur, ctx.id_usuario, "inventario", id_inventario, "cancelar")
    return {"message": "Inventário cancelado"}
