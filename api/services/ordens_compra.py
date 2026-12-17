"""Ordem de compra: o que precisa ser comprado, e o que já foi.

🔑 **Comprado não é recebido.** Este serviço não escreve no razão nem em custo: o estoque
só anda quando a nota é lançada. Ver `docs/ordem-de-compra-estudo.md`.

⚠️ Toda mudança de situação lê a linha com `FOR UPDATE`: duas pessoas no mercado marcando
o mesmo item é o caso normal, e a segunda precisa saber que a primeira já comprou.
"""

import re
from datetime import date
from decimal import ROUND_CEILING, Decimal

from fastapi import HTTPException

A_COMPRAR, COMPRADO, CANCELADO = "A_COMPRAR", "COMPRADO", "CANCELADO"
# 🔑 **Aprovação** (migração 165, pedido do dono de 25/11/2026): quem não tem
# `compras.ordem_aprovar` pede em AGUARDANDO, e só o aprovado vai para A comprar.
AGUARDANDO, RECUSADO = "AGUARDANDO", "RECUSADO"
ABERTOS = (AGUARDANDO, A_COMPRAR)
SITUACOES = {AGUARDANDO: "Aguardando aprovação", A_COMPRAR: "A comprar", COMPRADO: "Comprado",
             RECUSADO: "Recusado"}

# 🔑 **Cada um vê o que pediu** (migração 166, pedido do dono de 25/11/2026). A lista inteira é
# de quem tem `ordem_ver_todos`, e de quem compra ou aprova: não se compra o que não se vê.
VER_TODOS = ("compras.ordem_ver_todos", "compras.ordem_comprar", "compras.ordem_aprovar")


def so_de(pode, id_usuario: int) -> int | None:
    """None = vê tudo; senão, o id de quem pediu, e só as linhas dele aparecem."""
    return None if any(pode(c) for c in VER_TODOS) else id_usuario

# 🔑 **Para quando** (migração 159, modelo do dono de 24/11/2026). A ordem é a de A comprar:
# o mais urgente primeiro, e dentro de cada um o que espera há mais tempo.
URGENCIAS = {"HOJE": "Urgente — hoje", "SEMANA": "Esta semana", "PODE_ESPERAR": "Pode esperar"}
_PESO = {"HOJE": 0, "SEMANA": 1, "PODE_ESPERAR": 2}

# 🔑 Melhoria #2 (16/12/2026, pedido do dono): a marca vai na OBSERVAÇÃO, como "Marca: Tirol" — o mesmo campo, sem
# coluna nova. A tela destaca o trecho; aqui ele só decide se dois pedidos do mesmo produto podem virar uma linha.
_MARCA = re.compile(r"marca\s*:\s*([^·;,\n]+)", re.IGNORECASE)


def marca_da_observacao(texto: str | None) -> str | None:
    m = _MARCA.search(texto or "")
    return m.group(1).strip().casefold() or None if m else None

_COLUNAS = """
    i.id, i.id_unidade, i.id_produto, i.descricao_livre, i.quantidade, i.quantidade_pedida,
    i.um, i.observacao, i.status, i.urgencia, i.id_item_origem, i.id_fornecedor, i.criado_em,
    i.criado_por, i.comprado_em, i.comprado_por, i.aprovado_em, i.aprovado_por, i.recusado_em,
    i.motivo_recusa, ua.nome AS aprovado_por_nome, ur.nome AS recusado_por_nome,
    -- 🔑 "Pedido por: Cozinha" (modelo do dono): o setor de quem pediu, de `usuario_setores`.
    -- Sem setor, a tela mostra o nome.
    (SELECT string_agg(s.nome, ', ' ORDER BY s.nome) FROM usuario_setores us
       JOIN setores s ON s.id = us.id_setor WHERE us.id_usuario = i.criado_por) AS setor_pedido,
    coalesce(p.nome, i.descricao_livre) AS item, p.codigo, p.id_categoria,
    (i.id_produto IS NULL) AS fora_do_cadastro,
    uc.nome AS pedido_por, uq.nome AS comprado_por_nome,
    coalesce(f.nome_fantasia, f.nome) AS fornecedor,
    -- 🔑 **O fornecedor PRINCIPAL do produto** (26/11/2026, pedido do dono): o preferencial em
    -- `produto_fornecedor`, senão o primeiro pelo nome — a regra das sugestões do mínimo. É o que
    -- a tela sugere ao marcar como comprado e por onde agrupa. ⚠️ Só fornecedor ATIVO: sugerir
    -- um inativo daria 400 no comprar.
    -- 🔑 216: o fornecedor ESCOLHIDO na correção (item em aberto com `id_fornecedor`) vale no lugar do principal —
    -- na coluna, no agrupar e na sugestão da janela de comprar.
    CASE WHEN i.status IN ('AGUARDANDO', 'A_COMPRAR') AND i.id_fornecedor IS NOT NULL
         THEN i.id_fornecedor ELSE fp.id_fornecedor END AS id_fornecedor_principal,
    CASE WHEN i.status IN ('AGUARDANDO', 'A_COMPRAR') AND i.id_fornecedor IS NOT NULL
         THEN coalesce(f.nome_fantasia, f.nome) ELSE fp.nome END AS fornecedor_principal,
    (i.status IN ('AGUARDANDO', 'A_COMPRAR') AND i.id_fornecedor IS NOT NULL) AS fornecedor_escolhido,
    -- 216: quem alterou o item (produto, fornecedor…) por último, e por quê.
    i.alterado_em, i.alterado_motivo, ual.nome AS alterado_por_nome,
    -- 🔑 (15/12/2026, pedido do dono) "Recebida na nota K": o item COMPRADO de um fornecedor, e a primeira nota
    -- DAQUELE fornecedor, na mesma loja, com aquele produto, emitida no dia do pedido ou depois. Calculado na
    -- leitura (nada gravado): nota que chega ou é vinculada depois aparece sozinha.
    nr.id_nota AS recebida_id_nota, nr.numero AS recebida_nota_numero, nr.data AS recebida_nota_data"""

_JUNTAS = """
    FROM ordem_compra_itens i
    LEFT JOIN produtos p ON p.id = i.id_produto
    LEFT JOIN usuarios uc ON uc.id = i.criado_por
    LEFT JOIN usuarios uq ON uq.id = i.comprado_por
    LEFT JOIN usuarios ua ON ua.id = i.aprovado_por
    LEFT JOIN usuarios ur ON ur.id = i.recusado_por
    LEFT JOIN usuarios ual ON ual.id = i.alterado_por
    LEFT JOIN fornecedores f ON f.id = i.id_fornecedor
    LEFT JOIN LATERAL (
        SELECT pf.id_fornecedor, coalesce(fx.nome_fantasia, fx.nome) AS nome
          FROM produto_fornecedor pf JOIN fornecedores fx ON fx.id = pf.id_fornecedor
         WHERE pf.id_produto = i.id_produto AND fx.ativo
         ORDER BY pf.preferencial DESC, fx.nome LIMIT 1) fp ON true
    LEFT JOIN LATERAL (
        SELECT n.id AS id_nota, n.numero, coalesce(n.data_emissao, n.data_entrada) AS data
          FROM notas_entrada n
         WHERE i.status = 'COMPRADO' AND i.id_produto IS NOT NULL AND i.id_fornecedor IS NOT NULL
           AND n.id_fornecedor = i.id_fornecedor AND n.id_unidade = i.id_unidade
           AND n.status <> 'CANCELADA'
           AND coalesce(n.data_emissao, n.data_entrada) >= i.criado_em::date
           AND EXISTS (SELECT 1 FROM nota_itens ni WHERE ni.id_nota = n.id AND ni.id_produto = i.id_produto)
         ORDER BY coalesce(n.data_emissao, n.data_entrada), n.id LIMIT 1) nr ON true"""


_ORDENS = {
    "produto": "lower(coalesce(p.nome, i.descricao_livre))",
    "quantidade": "i.quantidade",
    "urgencia": "CASE i.urgencia WHEN 'HOJE' THEN 0 WHEN 'SEMANA' THEN 1 ELSE 2 END",
    "pedido_por": "lower(uc.nome)",
    "fornecedor": ("lower(CASE WHEN i.status = 'COMPRADO' OR i.id_fornecedor IS NOT NULL "
                   "THEN coalesce(f.nome_fantasia, f.nome) ELSE fp.nome END)"),
    "situacao": "i.status",
    "data": "coalesce(i.comprado_em, i.recusado_em, i.criado_em)",
}


def consulta_da_lista(id_unidade: int, status: list[str], de: date | None = None,
                      ate: date | None = None, busca: str | None = None,
                      criado_por: int | None = None,
                      agrupar_fornecedor: bool = False,
                      pedido_por: int | None = None, ordem: str | None = None) -> tuple[str, dict]:
    """A consulta da tela e do relatório — uma só, para os dois não divergirem.

    O período é pela data da compra (ou da recusa) e, no que está aberto, pela do pedido.
    Aberto (aguardando ou a comprar) vem do mais urgente ao menos, e dentro dele o mais antigo.
    `criado_por` (de `so_de`): só os pedidos dessa pessoa (166).
    `pedido_por` (10/12/2026, pedido do dono): o FILTRO "Pedido por" de quem vê todos — soma-se ao
    `criado_por` (quem só vê os seus e escolhe outro não vê nada, em vez de ver o do outro).
    `agrupar_fornecedor` (26/11/2026): o fornecedor principal vem antes de tudo — nas abas abertas
    — e, no que já foi comprado, o fornecedor da compra; quem não tem fornecedor fica no fim.
    Dentro do grupo, a ordem de sempre. ⚠️ É no BANCO, não na tela: a lista é paginada, e
    agrupar só a página deixaria o mesmo fornecedor espalhado por várias.
    """
    termo = (busca or "").strip() or None
    # 🔑 (15/12/2026, pedido do dono) "No grid das ordens lançadas, permitir a ordenação clicando no cabeçalho".
    # `ordem` = chave da coluna, com "-" na frente para a ordem inversa. ⚠️ Só as chaves de `_ORDENS` — nada do
    # usuário entra no SQL. No BANCO, porque a lista é paginada. O agrupar por fornecedor continua mandando primeiro.
    escolhida = None
    if ordem and ordem.lstrip("-") in _ORDENS:
        escolhida = f"{_ORDENS[ordem.lstrip('-')]} {'DESC' if ordem.startswith('-') else 'ASC'} NULLS LAST, i.id DESC"
    sql = f"""SELECT {_COLUNAS} {_JUNTAS}
        WHERE i.id_unidade = %(u)s AND i.status = ANY(%(status)s)
          AND (%(quem)s::int IS NULL OR i.criado_por = %(quem)s)
          AND (%(pedido_por)s::int IS NULL OR i.criado_por = %(pedido_por)s)
          AND (%(de)s::date IS NULL OR
               coalesce(i.comprado_em, i.recusado_em, i.criado_em)::date >= %(de)s)
          AND (%(ate)s::date IS NULL OR
               coalesce(i.comprado_em, i.recusado_em, i.criado_em)::date <= %(ate)s)
          AND (%(busca)s::text IS NULL OR busca_norm(concat_ws(' ', p.nome, i.descricao_livre,
               p.codigo)) LIKE ALL (busca_padroes(%(busca)s)))
        ORDER BY (i.status NOT IN ('AGUARDANDO', 'A_COMPRAR')),
                 __GRUPO__
                 CASE WHEN i.status IN ('AGUARDANDO', 'A_COMPRAR') THEN
                      CASE i.urgencia WHEN 'HOJE' THEN 0 WHEN 'SEMANA' THEN 1 ELSE 2 END END,
                 CASE WHEN i.status IN ('AGUARDANDO', 'A_COMPRAR') THEN i.criado_em END,
                 coalesce(i.comprado_em, i.recusado_em, i.criado_em) DESC, i.id DESC"""
    # 216: no aberto com fornecedor escolhido, ele manda (o `f` é o do próprio item).
    grupo = ("lower(CASE WHEN i.status = 'COMPRADO' OR i.id_fornecedor IS NOT NULL "
             "THEN coalesce(f.nome_fantasia, f.nome) ELSE fp.nome END) NULLS LAST," if agrupar_fornecedor else "")
    if escolhida:
        # ⚠️ O ORDER BY PRINCIPAL: as colunas e as junções têm outros dentro de subconsultas.
        sql = sql[:sql.index("ORDER BY (i.status NOT IN")] + "ORDER BY __GRUPO__ " + escolhida
    return sql.replace("__GRUPO__", grupo), {
        "u": id_unidade, "status": status, "de": de, "ate": ate, "busca": termo, "quem": criado_por,
        "pedido_por": pedido_por}


def solicitantes(cur, id_unidade: int) -> list[dict]:
    """Quem já pediu nesta loja, para o filtro "Pedido por" (10/12/2026): nome e setor."""
    cur.execute(
        """SELECT u.id, u.nome,
                  (SELECT string_agg(s.nome, ', ' ORDER BY s.nome) FROM usuario_setores us
                     JOIN setores s ON s.id = us.id_setor WHERE us.id_usuario = u.id) AS setor
             FROM usuarios u
            WHERE u.id IN (SELECT DISTINCT criado_por FROM ordem_compra_itens WHERE id_unidade = %s)
            ORDER BY lower(u.nome)""", (id_unidade,))
    return [dict(r) for r in cur.fetchall()]


def resumo(cur, id_unidade: int, criado_por: int | None = None) -> dict:
    cur.execute("""SELECT count(*) FILTER (WHERE status = 'A_COMPRAR') AS a_comprar,
                          count(*) FILTER (WHERE status = 'AGUARDANDO') AS aguardando
                     FROM ordem_compra_itens
                    WHERE id_unidade = %s AND status IN ('A_COMPRAR', 'AGUARDANDO')
                      AND (%s::int IS NULL OR criado_por = %s)""",
                (id_unidade, criado_por, criado_por))
    r = cur.fetchone()
    return {"a_comprar": r["a_comprar"], "aguardando": r["aguardando"]}


def _unidades_do_produto(cur, produto: dict) -> list[dict]:
    """Em que unidades este produto se pede: a de compra, as embalagens e a de estoque."""
    cur.execute("""SELECT um, fator, padrao FROM produto_unidades
                    WHERE id_produto = %s ORDER BY padrao DESC, fator""", (produto["id"],))
    return _montar_unidades(produto, cur.fetchall())


def _montar_unidades(produto: dict, embalagens: list) -> list[dict]:
    """A primeira é a de pedir: a embalagem padrão, senão a de compra, senão a de estoque.
    `fator` = quantas unidades de estoque cabem em uma."""
    unidades: dict[str, dict] = {}
    for r in embalagens:
        unidades.setdefault(r["um"].upper(), {"um": r["um"], "fator": r["fator"]})
    if produto["um_compra"]:
        unidades.setdefault(produto["um_compra"].upper(),
                            {"um": produto["um_compra"], "fator": produto["fator_compra"]})
    if produto["um_estoque"]:
        unidades.setdefault(produto["um_estoque"].upper(),
                            {"um": produto["um_estoque"], "fator": Decimal(1)})
    return list(unidades.values())


def _produto(cur, id_produto: int) -> dict:
    cur.execute("""SELECT id, nome, tipo, ativo, status, um_estoque, um_compra, fator_compra,
                          producao_propria, modo_producao
                     FROM produtos WHERE id = %s""", (id_produto,))
    p = cur.fetchone()
    if not p:
        raise HTTPException(status_code=404, detail="Produto não encontrado.")
    return dict(p)


# 🔑 **Só entra o que se COMPRA** (24/11/2026, pedido do dono: "listar somente os produtos que
# são comprados e deixar de fora os produzidos"). Prato, preparo e kit a casa faz: repor é a
# agenda de produção. ⚠️ É o TIPO, não `producao_propria`: há 339 PRODUZIDO sem essa marca
# (pratos do PDV), e nenhum deles se compra. O filtro `comprado` de `/produtos` usa o mesmo.
TIPOS_PRODUZIDOS = ("PRODUZIDO", "KIT")


def _exigir_comprado(produto: dict) -> None:
    if produto["tipo"] in TIPOS_PRODUZIDOS:
        raise HTTPException(
            status_code=409,
            detail=f"{produto['nome']} é produzido pela casa e não entra na ordem de compra. "
                   "Para repor, use a agenda de produção.")


def opcoes_do_produto(cur, id_unidade: int, id_produto: int,
                      criado_por: int | None = None) -> dict:
    """O que a tela precisa ao escolher o produto: unidades e pedidos em aberto (só os da
    pessoa, quando ela não vê todos — 166)."""
    p = _produto(cur, id_produto)
    _exigir_comprado(p)
    unidades = _unidades_do_produto(cur, p)
    cur.execute(
        """SELECT i.id, i.quantidade, i.um, i.observacao, i.status, u.nome AS pedido_por, i.criado_por
             FROM ordem_compra_itens i LEFT JOIN usuarios u ON u.id = i.criado_por
            WHERE i.id_unidade = %s AND i.id_produto = %s
              AND i.status IN ('AGUARDANDO', 'A_COMPRAR')
              AND (%s::int IS NULL OR i.criado_por = %s)
            ORDER BY i.criado_em""", (id_unidade, id_produto, criado_por, criado_por))
    abertos = [dict(r) for r in cur.fetchall()]
    # 🔑 Lote 1 da análise de agilidade (17/12/2026): quem pede no celular vê o nome inteiro e
    # quanto a loja ainda tem, para não pedir o produto errado nem o que já sobra.
    cur.execute("""SELECT coalesce(sum(quantidade), 0) AS saldo FROM estoque_saldos
                    WHERE id_unidade = %s AND id_produto = %s""", (id_unidade, id_produto))
    return {
        "id": p["id"], "nome": p["nome"], "unidades": unidades,
        "um_padrao": unidades[0]["um"] if unidades else None,
        "abertos": abertos,
        "saldo": cur.fetchone()["saldo"], "um_estoque": p["um_estoque"],
    }


def frequentes(cur, id_unidade: int, id_usuario: int, limite: int = 8) -> list[dict]:
    """Os produtos que ESTA pessoa mais pediu nesta loja nos últimos 90 dias, com a última
    quantidade e unidade — um toque no celular escolhe e já preenche (17/12/2026). Só o que
    ainda se pode pedir: ativo e comprado (mesma regra de `_exigir_comprado`)."""
    cur.execute(
        """WITH meus AS (
               SELECT i.id_produto, count(*) AS vezes, max(i.criado_em) AS ultimo
                 FROM ordem_compra_itens i
                WHERE i.id_unidade = %s AND i.criado_por = %s AND i.id_produto IS NOT NULL
                  AND i.criado_em >= now() - interval '90 days'
                GROUP BY i.id_produto)
           SELECT m.id_produto AS id, p.nome, p.codigo, u.quantidade, u.um
             FROM meus m
             JOIN produtos p ON p.id = m.id_produto
             JOIN LATERAL (SELECT quantidade, um FROM ordem_compra_itens x
                            WHERE x.id_unidade = %s AND x.criado_por = %s AND x.id_produto = m.id_produto
                            ORDER BY x.criado_em DESC, x.id DESC LIMIT 1) u ON true
            WHERE p.ativo
            ORDER BY m.vezes DESC, m.ultimo DESC
            LIMIT %s""", (id_unidade, id_usuario, id_unidade, id_usuario, limite * 2))
    saida = []
    for r in cur.fetchall():
        try:
            _exigir_comprado(_produto(cur, r["id"]))
        except HTTPException:
            continue
        saida.append(dict(r))
        if len(saida) >= limite:
            break
    return saida


def _sigla(cur, um: str, produto: dict | None) -> str:
    """A sigla como está no cadastro, e só uma em que este produto se pede."""
    cur.execute("SELECT sigla FROM unidades_medida WHERE upper(sigla) = upper(%s)", (um.strip(),))
    linha = cur.fetchone()
    if not linha:
        raise HTTPException(status_code=400, detail=f"Unidade {um} não existe no cadastro.")
    if produto:
        aceitas = {u["um"].upper() for u in _unidades_do_produto(cur, produto)}
        if aceitas and linha["sigla"].upper() not in aceitas:
            raise HTTPException(
                status_code=400,
                detail=f"{produto['nome']} não é pedido em {linha['sigla']}. "
                       f"Use: {', '.join(sorted(aceitas))}.")
    return linha["sigla"]


def _texto(v: str | None) -> str | None:
    return (v or "").strip() or None


def _travar(cur, id_unidade: int, id_item: int) -> dict:
    cur.execute("""SELECT * FROM ordem_compra_itens
                    WHERE id = %s AND id_unidade = %s FOR UPDATE""", (id_item, id_unidade))
    linha = cur.fetchone()
    if not linha:
        raise HTTPException(status_code=404, detail="Item não encontrado nesta loja.")
    return dict(linha)


def _nome_do_item(cur, linha: dict) -> str:
    if not linha["id_produto"]:
        return linha["descricao_livre"]
    cur.execute("SELECT nome FROM produtos WHERE id = %s", (linha["id_produto"],))
    return cur.fetchone()["nome"]


def _exigir_aberto(cur, linha: dict, aceitas: tuple[str, ...] = ABERTOS) -> None:
    """A frase diz quem chegou antes: um 409 seco faria a pessoa tentar de novo.

    `aceitas` = as situações em que a ação vale. Comprar só aceita A_COMPRAR; aprovar, só
    AGUARDANDO; corrigir e cancelar, as duas abertas.
    """
    if linha["status"] in aceitas:
        return
    nome = _nome_do_item(cur, linha)
    if linha["status"] == AGUARDANDO:
        raise HTTPException(status_code=409,
                            detail=f"{nome} ainda aguarda aprovação: só se compra o aprovado.")
    if linha["status"] == A_COMPRAR:
        quem = ""
        if linha.get("aprovado_por"):
            cur.execute("SELECT nome FROM usuarios WHERE id = %s", (linha["aprovado_por"],))
            r = cur.fetchone()
            quem = f" por {r['nome']}" if r else ""
        raise HTTPException(status_code=409, detail=f"{nome} já foi aprovado{quem}.")
    if linha["status"] == RECUSADO:
        cur.execute("SELECT nome FROM usuarios WHERE id = %s", (linha["recusado_por"],))
        r = cur.fetchone()
        raise HTTPException(status_code=409,
                            detail=f"{nome} foi recusado por {r['nome'] if r else '—'}.")
    if linha["status"] == COMPRADO:
        cur.execute(
            """SELECT u.nome, to_char(i.comprado_em, 'DD/MM "às" HH24:MI') AS quando
                 FROM ordem_compra_itens i LEFT JOIN usuarios u ON u.id = i.comprado_por
                WHERE i.id = %s""", (linha["id"],))
        r = cur.fetchone()
        raise HTTPException(status_code=409,
                            detail=f"{nome} já foi comprado por {r['nome']} em {r['quando']}.")
    raise HTTPException(status_code=409, detail=f"{nome} foi cancelado e saiu da lista.")


def exigir_dono_ou_comprador(linha: dict, id_usuario: int, pode_comprar: bool) -> None:
    """`pode_comprar` aqui = compra OU aprova: os dois corrigem e cancelam qualquer pedido."""
    if not pode_comprar and linha["criado_por"] != id_usuario:
        raise HTTPException(status_code=403,
                            detail="Só quem pediu, quem aprova ou quem compra pode mexer neste item.")


def _situacao_nova(pode_aprovar: bool) -> str:
    """🔑 Quem aprova pede direto em A comprar; os outros, em Aguardando aprovação."""
    return A_COMPRAR if pode_aprovar else AGUARDANDO


def de_sempre(cur, id_unidade: int, id_produto: int, um: str, quantidade) -> bool:
    """234 (Lote 4, 17/12/2026): o pedido "de sempre" — com `parametros.ordem_aprovar_recorrentes` ligado,
    produto que ESTA loja já aprovou nos últimos 90 dias, na mesma unidade, numa quantidade que não passa
    da maior aprovada nesse período. Desligado (o padrão), nunca."""
    cur.execute("SELECT ordem_aprovar_recorrentes FROM parametros WHERE id_unidade = %s", (id_unidade,))
    par = cur.fetchone()
    if not par or not par["ordem_aprovar_recorrentes"]:
        return False
    cur.execute(
        """SELECT max(quantidade) AS maior FROM ordem_compra_itens
            WHERE id_unidade = %s AND id_produto = %s AND upper(um) = upper(%s)
              AND aprovado_por IS NOT NULL AND aprovado_por <> criado_por
              AND status IN ('A_COMPRAR', 'COMPRADO')
              AND aprovado_em >= now() - interval '90 days'""",
        (id_unidade, id_produto, um))
    maior = cur.fetchone()["maior"]
    return maior is not None and Decimal(str(quantidade)) <= Decimal(str(maior))


def adicionar(cur, id_unidade: int, id_usuario: int, dados: dict, pode_aprovar: bool) -> dict:
    """Um item na lista.

    🔑 **Sem `compras.ordem_aprovar`, o pedido nasce AGUARDANDO** e só vai para A comprar
    quando alguém que aprova aprovar (migração 165).
    ⚠️ **Somar só na linha da MESMA situação.** Quem não aprova somando num pedido já aprovado
    aumentaria a compra sem aprovação: o que ele pede vira linha nova, aguardando. E quem aprova
    não soma no pedido de outro que ainda aguarda (aprovaria a linha inteira sem querer).
    """
    situacao = _situacao_nova(pode_aprovar)
    produto = None
    if dados.get("id_produto"):
        produto = _produto(cur, dados["id_produto"])
        if not produto["ativo"] or produto["status"] == "ARQUIVADO":
            raise HTTPException(
                status_code=409,
                detail=f"{produto['nome']} está inativo. Reative o cadastro ou escreva o item.")
        _exigir_comprado(produto)
    um = _sigla(cur, dados["um"], produto)
    observacao = _texto(dados.get("observacao"))
    # 🔑 234: o pedido de sempre nasce aprovado (opção da loja, desligada por padrão). ⚠️ Não soma em linha
    # nenhuma: somado, passaria da maior quantidade aprovada sem ninguém ver.
    automatico = (not pode_aprovar and produto is not None
                  and de_sempre(cur, id_unidade, produto["id"], um, dados["quantidade"]))
    if automatico:
        pode_aprovar = True
        situacao = _situacao_nova(True)
        dados = {**dados, "somar_em": None}

    alvo = None
    if dados.get("somar_em"):
        alvo = _travar(cur, id_unidade, dados["somar_em"])
        _exigir_aberto(cur, alvo)
        if not produto or alvo["id_produto"] != produto["id"] or alvo["um"].upper() != um.upper():
            raise HTTPException(status_code=400,
                                detail="Só dá para somar no mesmo produto e na mesma unidade.")
        if alvo["status"] != situacao:
            alvo = None  # vira linha nova, na situação de quem pede (ver a docstring)
        # 🔑 (15/12/2026, pedido do dono) "Não agrupar se for usuário diferente": 10 limões de um e 5 de outro
        # viravam UMA linha de 15, e no recebimento ninguém sabia o que era de quem. Pedido de outra pessoa
        # vira linha nova — cada um com a sua, no relatório e na tela.
        elif alvo["criado_por"] != id_usuario:
            alvo = None
        # Marcas diferentes (Marca: X na observação) não se somam: viram linhas separadas.
        elif marca_da_observacao(alvo["observacao"]) != marca_da_observacao(observacao):
            alvo = None
    if alvo:
        juntas = " · ".join(x for x in (alvo["observacao"], observacao) if x) or None
        # Somar nunca deixa o pedido menos urgente: vale o mais urgente dos dois.
        nova = dados.get("urgencia") or "SEMANA"
        urgencia = min((alvo["urgencia"], nova), key=lambda u: _PESO[u])
        cur.execute(
            """UPDATE ordem_compra_itens SET quantidade = quantidade + %s, observacao = %s,
                      urgencia = %s
                WHERE id = %s RETURNING quantidade""",
            (dados["quantidade"], juntas[:300] if juntas else None, urgencia, alvo["id"]))
        return {"id": alvo["id"], "somado": True, "quantidade": cur.fetchone()["quantidade"],
                "item": produto["nome"], "status": situacao,
                "message": f"Somado ao pedido de {produto['nome']}"
                           + ("." if pode_aprovar else ", que aguarda aprovação.")}

    livre = None if produto else _texto(dados.get("descricao_livre"))
    cur.execute(
        """INSERT INTO ordem_compra_itens
               (id_unidade, id_produto, descricao_livre, quantidade, um, observacao, urgencia,
                criado_por, status, aprovado_em, aprovado_por)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s,
                   CASE WHEN %s THEN now() END, CASE WHEN %s THEN %s::int END) RETURNING id""",
        (id_unidade, produto["id"] if produto else None, livre, dados["quantidade"], um,
         observacao, dados.get("urgencia") or "SEMANA", id_usuario, situacao,
         pode_aprovar, pode_aprovar, id_usuario))
    nome = produto["nome"] if produto else livre
    return {"id": cur.fetchone()["id"], "somado": False, "quantidade": dados["quantidade"],
            "item": nome, "status": situacao, "aprovado_sozinho": automatico,
            "message": (f"{nome} na lista — aprovado sozinho: é o pedido de sempre." if automatico
                        else f"{nome} na lista." if pode_aprovar
                        else f"{nome} foi para aprovação.")}


def _exigir_nao_aprovado(linha: dict, pode_mais: bool) -> None:
    """⚠️ **Aprovado pelo gestor, quem só pediu não mexe mais** (165 e 166): nem corrige nem
    cancela. Quem compra ou aprova continua podendo. Linha de antes da aprovação existir
    (`aprovado_por` nulo) segue a regra antiga."""
    if linha["status"] == A_COMPRAR and linha["aprovado_por"] and not pode_mais:
        raise HTTPException(
            status_code=409,
            detail="Este pedido já foi aprovado e não pode mais ser alterado por quem pediu. "
                   "Para mudar, fale com quem aprova.")


def corrigir(cur, id_unidade: int, id_item: int, id_usuario: int, pode_comprar: bool,
             dados: dict, pode_aprovar: bool = False) -> dict:
    """Aprovado, quem só pediu corrige pouco (Lote 4 da análise de agilidade, 17/12/2026): DIMINUIR a
    quantidade, a urgência e a observação seguem aprovadas; AUMENTAR volta o pedido para aprovação;
    trocar produto, unidade ou fornecedor continua sendo de quem compra ou aprova."""
    linha = _travar(cur, id_unidade, id_item)
    exigir_dono_ou_comprador(linha, id_usuario, pode_comprar or pode_aprovar)
    _exigir_aberto(cur, linha)
    enviados = dados.get("_enviados") or set()
    volta_para_aprovacao = False
    if linha["status"] == A_COMPRAR and linha["aprovado_por"] and not (pode_comprar or pode_aprovar):
        troca = (("id_produto" in enviados and dados.get("id_produto")
                  and dados["id_produto"] != linha["id_produto"])
                 or ("id_fornecedor" in enviados and dados.get("id_fornecedor") != linha["id_fornecedor"])
                 or (dados.get("um") or "").strip().upper() != (linha["um"] or "").upper())
        if troca:
            raise HTTPException(
                status_code=409,
                detail="Este pedido já foi aprovado: quem pediu muda só a quantidade, a urgência e a "
                       "observação. Para trocar produto, unidade ou fornecedor, fale com quem aprova.")
        volta_para_aprovacao = Decimal(str(dados["quantidade"])) > Decimal(str(linha["quantidade"]))
    # 🔑 216 (14/12/2026, dono): trocar o item e o fornecedor, com motivo e quem alterou.
    id_produto = linha["id_produto"]
    muda_produto = "id_produto" in enviados and dados.get("id_produto") and dados["id_produto"] != linha["id_produto"]
    id_fornecedor = dados.get("id_fornecedor") if "id_fornecedor" in enviados else linha["id_fornecedor"]
    muda_fornecedor = id_fornecedor != linha["id_fornecedor"]
    motivo = _texto(dados.get("motivo"))
    if (muda_produto or muda_fornecedor) and (not motivo or len(motivo) < 3):
        raise HTTPException(status_code=400, detail="Informe o motivo da alteração do item ou do fornecedor.")
    if muda_produto:
        # ⚠️ O item que atende a solicitação de outra loja (209) é o daquela solicitação: trocar aqui desligaria as duas.
        cur.execute("SELECT 1 FROM solicitacao_itens WHERE id_ordem_item = %s LIMIT 1", (id_item,))
        if cur.fetchone():
            raise HTTPException(status_code=409,
                                detail="Este item atende a uma solicitação de outra loja: troque o produto por lá.")
        novo = _produto(cur, dados["id_produto"])
        if not novo["ativo"] or novo["status"] == "ARQUIVADO":
            raise HTTPException(status_code=409, detail=f"{novo['nome']} está inativo.")
        _exigir_comprado(novo)
        id_produto = novo["id"]
    if muda_fornecedor and id_fornecedor is not None:
        cur.execute("SELECT 1 FROM fornecedores WHERE id = %s AND ativo", (id_fornecedor,))
        if not cur.fetchone():
            raise HTTPException(status_code=400, detail="Fornecedor não encontrado ou inativo.")
    produto = _produto(cur, id_produto) if id_produto else None
    um = _sigla(cur, dados["um"], produto)
    cur.execute("""UPDATE ordem_compra_itens SET quantidade = %s, um = %s, observacao = %s,
                          urgencia = coalesce(%s, urgencia), id_produto = %s, id_fornecedor = %s
                    WHERE id = %s""",
                (dados["quantidade"], um, _texto(dados.get("observacao")),
                 dados.get("urgencia"), id_produto, id_fornecedor, id_item))

    def foto(idp, idf, qtd, unidade, obs, urg):
        cur.execute("""SELECT (SELECT coalesce(p.nome, '') FROM produtos p WHERE p.id = %s) AS produto,
                              (SELECT coalesce(f.nome_fantasia, f.nome) FROM fornecedores f WHERE f.id = %s) AS fornecedor""",
                    (idp, idf))
        n = cur.fetchone()
        return {"produto": n["produto"] or linha["descricao_livre"], "id_produto": idp,
                "fornecedor": n["fornecedor"], "id_fornecedor": idf, "quantidade": str(qtd), "um": unidade,
                "observacao": obs, "urgencia": urg}
    antes = foto(linha["id_produto"], linha["id_fornecedor"], linha["quantidade"], linha["um"],
                 linha["observacao"], linha["urgencia"])
    depois = foto(id_produto, id_fornecedor, dados["quantidade"], um, _texto(dados.get("observacao")),
                  dados.get("urgencia") or linha["urgencia"])
    if volta_para_aprovacao:
        cur.execute("""UPDATE ordem_compra_itens SET status = %s, aprovado_em = NULL, aprovado_por = NULL
                        WHERE id = %s""", (AGUARDANDO, id_item))
    if motivo:
        import json
        cur.execute("""UPDATE ordem_compra_itens SET alterado_em = now(), alterado_por = %s, alterado_motivo = %s
                        WHERE id = %s""", (id_usuario, motivo, id_item))
        cur.execute("""INSERT INTO ordem_compra_alteracoes (id_item, id_usuario, motivo, antes, depois)
                       VALUES (%s, %s, %s, %s, %s)""",
                    (id_item, id_usuario, motivo, json.dumps(antes), json.dumps(depois)))
    return {"id": id_item, "antes": antes, "depois": {**depois, "motivo": motivo},
            "status": AGUARDANDO if volta_para_aprovacao else linha["status"],
            "message": ("Quantidade aumentada: o pedido voltou para aprovação." if volta_para_aprovacao
                        else "Pedido alterado." if (muda_produto or muda_fornecedor) else "Pedido corrigido.")}


def vincular(cur, id_unidade: int, id_item: int, id_usuario: int, pode_comprar: bool,
             pode_aprovar: bool, id_produto: int, um: str | None) -> dict:
    """O item pedido em texto livre vira o produto do cadastro (175, pedido do dono, 02/12/2026).

    🔑 É o "ajuste posterior": pediu-se "papel manteiga 40 cm" antes de existir o cadastro; agora ele existe.
    A descrição fica (é o que foi pedido). Vale também para o já COMPRADO: a nota ainda vai chegar.
    ⚠️ Só o que estava fora do cadastro; cancelado ou recusado não. Quem pediu, quem compra ou quem aprova.
    """
    linha = _travar(cur, id_unidade, id_item)
    exigir_dono_ou_comprador(linha, id_usuario, pode_comprar or pode_aprovar)
    if linha["id_produto"]:
        raise HTTPException(status_code=409, detail="Este item já é de um produto do cadastro.")
    if linha["status"] in (CANCELADO, RECUSADO):
        raise HTTPException(status_code=409, detail="Item cancelado ou recusado não se vincula.")
    # 🔑 Lote 4 (17/12/2026): quem pediu também aponta o produto depois de aprovado — dizer QUAL cadastro é
    # o que foi pedido não muda o pedido, e quem pediu é quem melhor sabe. (Antes só quem compra ou aprova.)
    produto = _produto(cur, id_produto)
    if not produto["ativo"] or produto["status"] == "ARQUIVADO":
        raise HTTPException(status_code=409, detail=f"{produto['nome']} está inativo.")
    _exigir_comprado(produto)
    aceitas = {u["um"].upper() for u in _unidades_do_produto(cur, produto)}
    nova_um = linha["um"]
    if um:
        nova_um = _sigla(cur, um, produto)
    elif aceitas and linha["um"].upper() not in aceitas:
        raise HTTPException(status_code=400,
                            detail=f"{produto['nome']} não é pedido em {linha['um']}. "
                                   f"Escolha a unidade: {', '.join(sorted(aceitas))}.")
    cur.execute("""UPDATE ordem_compra_itens SET id_produto = %s, um = %s, vinculado_em = now(),
                          vinculado_por = %s
                    WHERE id = %s""", (produto["id"], nova_um, id_usuario, id_item))
    return {"id": id_item, "descricao": linha["descricao_livre"], "produto": produto["nome"], "um": nova_um,
            "message": f"“{linha['descricao_livre']}” agora é {produto['nome']}."}


def cancelar(cur, id_unidade: int, id_item: int, id_usuario: int, pode_comprar: bool,
             pode_aprovar: bool = False) -> dict:
    linha = _travar(cur, id_unidade, id_item)
    exigir_dono_ou_comprador(linha, id_usuario, pode_comprar or pode_aprovar)
    _exigir_aberto(cur, linha)
    _exigir_nao_aprovado(linha, pode_comprar or pode_aprovar)
    cur.execute("""UPDATE ordem_compra_itens
                      SET status = 'CANCELADO', cancelado_em = now(), cancelado_por = %s
                    WHERE id = %s""", (id_usuario, id_item))
    # 209: o item solicitado por outra loja que esperava esta compra volta para "solicitado".
    from services import solicitacoes_loja
    solicitacoes_loja.sincronizar_ordem(cur, [id_item])
    return {"id": id_item, "item": _nome_do_item(cur, linha), "message": "Pedido cancelado."}


def comprar(cur, id_unidade: int, id_usuario: int, itens: list[dict],
            id_fornecedor: int | None = None) -> dict:
    """Marca como comprado, tudo ou nada.

    🔑 **Comprou menos que o pedido: a linha se divide.** O comprado nasce numa linha nova
    e o que falta continua na lista, na linha original.
    ⚠️ Trava em ordem de id: duas pessoas marcando os mesmos itens em ordens diferentes
    dariam deadlock.
    """
    ids = [i["id"] for i in itens]
    if len(set(ids)) != len(ids):
        raise HTTPException(status_code=400, detail="O mesmo item veio duas vezes.")
    if id_fornecedor is not None:
        cur.execute("SELECT 1 FROM fornecedores WHERE id = %s AND ativo", (id_fornecedor,))
        if not cur.fetchone():
            raise HTTPException(status_code=400, detail="Fornecedor não encontrado ou inativo.")

    cur.execute("""SELECT * FROM ordem_compra_itens
                    WHERE id = ANY(%s) AND id_unidade = %s ORDER BY id FOR UPDATE""",
                (ids, id_unidade))
    linhas = {r["id"]: dict(r) for r in cur.fetchall()}
    if len(linhas) != len(ids):
        raise HTTPException(status_code=404, detail="Item não encontrado nesta loja.")
    for linha in linhas.values():
        _exigir_aberto(cur, linha, (A_COMPRAR,))

    comprados: list[int] = []
    parciais = 0
    for pedido in sorted(itens, key=lambda x: x["id"]):
        linha = linhas[pedido["id"]]
        total = linha["quantidade"]
        qtd = pedido.get("quantidade") or total
        if qtd < total:
            parciais += 1
            cur.execute("UPDATE ordem_compra_itens SET quantidade = quantidade - %s WHERE id = %s",
                        (qtd, linha["id"]))
            cur.execute(
                """INSERT INTO ordem_compra_itens
                       (id_unidade, id_produto, descricao_livre, quantidade, um, observacao,
                        urgencia, status, id_item_origem, id_fornecedor, criado_em, criado_por,
                        comprado_em, comprado_por, aprovado_em, aprovado_por)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, 'COMPRADO', %s, %s, %s, %s, now(), %s,
                           %s, %s)
                   RETURNING id""",
                (linha["id_unidade"], linha["id_produto"], linha["descricao_livre"], qtd,
                 linha["um"], linha["observacao"], linha["urgencia"], linha["id"], id_fornecedor,
                 linha["criado_em"], linha["criado_por"], id_usuario,
                 linha["aprovado_em"], linha["aprovado_por"]))
            comprados.append(cur.fetchone()["id"])
        else:
            cur.execute(
                """UPDATE ordem_compra_itens
                      SET status = 'COMPRADO', comprado_em = now(), comprado_por = %s,
                          id_fornecedor = %s, quantidade = %s, quantidade_pedida = %s
                    WHERE id = %s""",
                (id_usuario, id_fornecedor, qtd, total if qtd > total else None, linha["id"]))
            comprados.append(linha["id"])

    # 209 (escolha do dono): o item solicitado por outra loja, comprado, volta para "solicitado" — pronto para remessa.
    from services import solicitacoes_loja
    solicitacoes_loja.sincronizar_ordem(cur, ids)
    n = len(comprados)
    frase = "1 item comprado" if n == 1 else f"{n} itens comprados"
    if parciais:
        frase += " (o que faltou continua na lista)"
    return {"ids": comprados, "parciais": parciais, "message": f"{frase}."}


def voltar(cur, id_unidade: int, ids: list[int]) -> dict:
    """Devolve à lista o que foi marcado por engano.

    🔑 **A parte comprada de uma compra parcial volta para a linha de origem** enquanto ela
    estiver aberta, e os 6 + 4 viram de novo os 10 pedidos. A linha da parte fica como
    CANCELADO, sem apagar: é história de quem marcou.
    """
    unicos = sorted(set(ids))
    cur.execute("""SELECT id_item_origem FROM ordem_compra_itens
                    WHERE id = ANY(%s) AND id_unidade = %s AND id_item_origem IS NOT NULL""",
                (unicos, id_unidade))
    origens = [r["id_item_origem"] for r in cur.fetchall()]
    cur.execute("""SELECT * FROM ordem_compra_itens
                    WHERE id = ANY(%s) AND id_unidade = %s ORDER BY id FOR UPDATE""",
                (unicos + origens, id_unidade))
    linhas = {r["id"]: dict(r) for r in cur.fetchall()}
    if any(i not in linhas for i in unicos):
        raise HTTPException(status_code=404, detail="Item não encontrado nesta loja.")
    for i in unicos:
        if linhas[i]["status"] != COMPRADO:
            nome = _nome_do_item(cur, linhas[i])
            raise HTTPException(status_code=409, detail=f"{nome} não está em Comprados.")

    # ⚠️ Em ordem de id: se a origem também veio no pedido, ela reabre antes da parte.
    for i in unicos:
        linha = linhas[i]
        origem = linhas.get(linha["id_item_origem"])
        if origem and origem["status"] == A_COMPRAR and origem["um"] == linha["um"]:
            cur.execute("UPDATE ordem_compra_itens SET quantidade = quantidade + %s WHERE id = %s",
                        (linha["quantidade"], origem["id"]))
            origem["quantidade"] += linha["quantidade"]
            cur.execute("""UPDATE ordem_compra_itens
                              SET status = 'CANCELADO', cancelado_em = now(),
                                  cancelado_por = comprado_por
                            WHERE id = %s""", (i,))
            linha["status"] = CANCELADO
        else:
            cur.execute(
                """UPDATE ordem_compra_itens
                      SET status = 'A_COMPRAR', comprado_em = NULL, comprado_por = NULL,
                          id_fornecedor = NULL, quantidade = coalesce(quantidade_pedida, quantidade),
                          quantidade_pedida = NULL
                    WHERE id = %s""", (i,))
            linha["status"] = A_COMPRAR
    from services import solicitacoes_loja
    solicitacoes_loja.sincronizar_ordem(cur, unicos + origens)
    n = len(unicos)
    return {"ids": unicos,
            "message": "1 item voltou à lista." if n == 1 else f"{n} itens voltaram à lista."}


def _travar_varios(cur, id_unidade: int, ids: list[int]) -> list[dict]:
    """⚠️ Em ordem de id, como em `comprar`: dois aprovadores no mesmo lote não dão deadlock."""
    unicos = sorted(set(ids))
    if len(unicos) != len(ids):
        raise HTTPException(status_code=400, detail="O mesmo item veio duas vezes.")
    cur.execute("""SELECT * FROM ordem_compra_itens
                    WHERE id = ANY(%s) AND id_unidade = %s ORDER BY id FOR UPDATE""",
                (unicos, id_unidade))
    linhas = [dict(r) for r in cur.fetchall()]
    if len(linhas) != len(unicos):
        raise HTTPException(status_code=404, detail="Item não encontrado nesta loja.")
    return linhas


def aprovar(cur, id_unidade: int, id_usuario: int, ids: list[int]) -> dict:
    """Aprovado vai para A comprar. Tudo ou nada: o segundo aprovador recebe 409 com o nome
    de quem aprovou antes."""
    linhas = _travar_varios(cur, id_unidade, ids)
    for linha in linhas:
        _exigir_aberto(cur, linha, (AGUARDANDO,))
    cur.execute("""UPDATE ordem_compra_itens
                      SET status = 'A_COMPRAR', aprovado_em = now(), aprovado_por = %s
                    WHERE id = ANY(%s)""", (id_usuario, [l["id"] for l in linhas]))
    n = len(linhas)
    return {"ids": [l["id"] for l in linhas],
            "message": "1 pedido aprovado: está em A comprar." if n == 1
                       else f"{n} pedidos aprovados: estão em A comprar."}


# 🔑 Os motivos de recusa (10/12/2026, pedido do dono: "solicitar motivo já pre listados ex: já tem em estoque, adiar
# pedido (necessário solicitar novamente), pedido incorreto"). Fonte ÚNICA: a tela lê de GET /motivos-recusa.
# ⚠️ O que se grava é o TEXTO em `motivo_recusa` ("Já tem em estoque: no freezer 2") — é o que a aba Recusados, o
# relatório e quem pediu já leem; sem coluna nova nem migração.
MOTIVOS_RECUSA = {
    "TEM_ESTOQUE": "Já tem em estoque",
    "ADIAR": "Adiar o pedido — solicite novamente depois",
    "INCORRETO": "Pedido incorreto",
    "OUTRO": "Outro motivo",
}


def texto_do_motivo(codigo: str | None, complemento: str | None) -> str:
    """O texto gravado: o motivo escolhido e, se houver, o complemento. "Outro" exige o complemento."""
    extra = _texto(complemento)
    if not codigo:
        if not extra:
            raise HTTPException(status_code=422, detail="Escolha o motivo da recusa.")
        return extra   # página antiga, só com o texto: vale como "Outro"
    if codigo not in MOTIVOS_RECUSA:
        raise HTTPException(status_code=422, detail="Motivo de recusa que não existe.")
    if codigo == "OUTRO":
        if not extra:
            raise HTTPException(status_code=422, detail="Em “Outro motivo”, escreva qual é.")
        return extra
    return f"{MOTIVOS_RECUSA[codigo]}: {extra}" if extra else MOTIVOS_RECUSA[codigo]


def recusar(cur, id_unidade: int, id_usuario: int, ids: list[int], motivo: str | None) -> dict:
    """🔑 Recusado é situação própria, não cancelado: quem pediu vê na aba Recusados, e o
    motivo junto. Nada se apaga. `motivo` já vem pronto de `texto_do_motivo`."""
    linhas = _travar_varios(cur, id_unidade, ids)
    for linha in linhas:
        _exigir_aberto(cur, linha, (AGUARDANDO,))
    cur.execute("""UPDATE ordem_compra_itens
                      SET status = 'RECUSADO', recusado_em = now(), recusado_por = %s,
                          motivo_recusa = %s
                    WHERE id = ANY(%s)""",
                (id_usuario, _texto(motivo), [l["id"] for l in linhas]))
    from services import solicitacoes_loja
    solicitacoes_loja.sincronizar_ordem(cur, [l["id"] for l in linhas])
    n = len(linhas)
    return {"ids": [l["id"] for l in linhas],
            "message": "1 pedido recusado." if n == 1 else f"{n} pedidos recusados."}


def sugestoes(cur, id_unidade: int) -> list[dict]:
    """O que está abaixo do mínimo e se compra, com a quantidade para pedir (etapa 2).

    🔑 **Parte do PRODUTO, não do saldo.** O painel parte de `estoque_saldos`, e produto com
    mínimo e nenhuma linha de saldo na loja (o que mais falta) sumia da lista. Aqui o saldo é
    LEFT JOIN, e quem nunca teve estoque aparece com zero.
    🔑 **Repõe até o máximo quando há máximo**, senão até o mínimo.
    ⚠️ Saldo negativo conta como zero: o negativo é erro de lançamento, não mercadoria a comprar.
    ⚠️ O que já está em A comprar é descontado, convertido pela embalagem. Coberto, a linha
    vem com `sugerida = 0` e a tela mostra "já na lista".
    ⚠️ O mínimo é do produto, não da loja (`produtos.estoque_minimo`): com duas lojas, as duas
    usam o mesmo número.
    """
    cur.execute(
        """SELECT p.id AS id_produto, p.codigo, p.nome, p.um_estoque, p.um_compra,
                  p.fator_compra, p.estoque_minimo, p.estoque_maximo,
                  coalesce(sum(s.quantidade), 0) AS saldo,
                  (SELECT coalesce(f.nome_fantasia, f.nome) FROM produto_fornecedor pf
                     JOIN fornecedores f ON f.id = pf.id_fornecedor
                    WHERE pf.id_produto = p.id
                    ORDER BY pf.preferencial DESC, f.nome LIMIT 1) AS fornecedor
             FROM produtos p
             LEFT JOIN estoque_saldos s ON s.id_produto = p.id AND s.id_unidade = %s
            WHERE p.ativo AND p.status <> 'ARQUIVADO' AND p.controla_estoque
              AND p.um_estoque IS NOT NULL
              AND p.estoque_minimo > 0 AND p.tipo <> ALL(%s)
            GROUP BY p.id
           HAVING coalesce(sum(s.quantidade), 0) < p.estoque_minimo
            ORDER BY coalesce(sum(s.quantidade), 0) / p.estoque_minimo, lower(p.nome)""",
        (id_unidade, list(TIPOS_PRODUZIDOS)))
    linhas = [dict(r) for r in cur.fetchall()]
    if not linhas:
        return []
    ids = [l["id_produto"] for l in linhas]
    cur.execute("""SELECT id_produto, um, fator, padrao FROM produto_unidades
                    WHERE id_produto = ANY(%s) ORDER BY padrao DESC, fator""", (ids,))
    embalagens: dict[int, list] = {}
    for r in cur.fetchall():
        embalagens.setdefault(r["id_produto"], []).append(r)
    cur.execute("""SELECT id_produto, um, sum(quantidade) AS quantidade FROM ordem_compra_itens
                    WHERE id_unidade = %s AND status IN ('AGUARDANDO', 'A_COMPRAR')
                      AND id_produto = ANY(%s)
                    GROUP BY id_produto, um ORDER BY um""", (id_unidade, ids))
    abertos: dict[int, list] = {}
    for r in cur.fetchall():
        abertos.setdefault(r["id_produto"], []).append(r)

    saida = []
    for l in linhas:
        unidades = _montar_unidades(
            {"id": l["id_produto"], "um_compra": l["um_compra"],
             "fator_compra": l["fator_compra"], "um_estoque": l["um_estoque"]},
            embalagens.get(l["id_produto"], []))
        fatores = {u["um"].upper(): Decimal(u["fator"]) for u in unidades}
        na_lista = sum((Decimal(a["quantidade"]) * fatores.get(a["um"].upper(), Decimal(1))
                        for a in abertos.get(l["id_produto"], [])), Decimal(0))
        minimo, maximo = Decimal(l["estoque_minimo"]), l["estoque_maximo"]
        alvo = Decimal(maximo) if maximo and Decimal(maximo) > minimo else minimo
        saldo = Decimal(l["saldo"])
        faltam = alvo - max(saldo, Decimal(0)) - na_lista
        um = unidades[0]["um"] if unidades else l["um_estoque"]
        fator = Decimal(unidades[0]["fator"]) if unidades else Decimal(1)
        sugerida = (faltam / fator).to_integral_value(rounding=ROUND_CEILING) \
            if faltam > 0 and fator > 0 else Decimal(0)
        saida.append({
            "id_produto": l["id_produto"], "codigo": l["codigo"], "nome": l["nome"],
            "um_estoque": l["um_estoque"], "saldo": saldo, "estoque_minimo": minimo,
            "repor_ate": alvo, "ate_o_maximo": alvo != minimo,
            "na_lista": [{"quantidade": a["quantidade"], "um": a["um"]}
                         for a in abertos.get(l["id_produto"], [])],
            "faltam": max(faltam, Decimal(0)), "um": um, "fator": fator, "sugerida": sugerida,
            "unidades": unidades, "fornecedor": l["fornecedor"],
        })
    return saida


def adicionar_lote(cur, id_unidade: int, id_usuario: int, itens: list[dict],
                   pode_aprovar: bool) -> dict:
    """Vários itens de uma vez (as sugestões), tudo ou nada.

    🔑 **O que já tem linha aberta no mesmo produto e unidade, DA MESMA PESSOA, SOMA nela**, sem perguntar: a
    sugestão já descontou o que estava na lista, e duas linhas de farinha confundem quem compra.
    ⚠️ Só na linha da situação de quem pede (ver `adicionar`).
    """
    situacao = _situacao_nova(pode_aprovar)
    feitos = []
    for dados in itens:
        if dados.get("id_produto") and not dados.get("somar_em"):
            cur.execute(
                """SELECT id, observacao FROM ordem_compra_itens
                    WHERE id_unidade = %s AND id_produto = %s AND status = %s
                      AND upper(um) = upper(%s) AND criado_por = %s
                    ORDER BY criado_em""",
                (id_unidade, dados["id_produto"], situacao, dados["um"].strip(), id_usuario))
            abertas = cur.fetchall()
            # Melhoria #2: soma só na linha da MESMA marca ("Marca: X" na observação; sem marca = sem marca).
            marca = marca_da_observacao(dados.get("observacao"))
            ja = next((x for x in abertas if marca_da_observacao(x["observacao"]) == marca), None)
            if ja:
                dados = {**dados, "somar_em": ja["id"]}
        feitos.append(adicionar(cur, id_unidade, id_usuario, dados, pode_aprovar))
    n = len(feitos)
    frase = "1 item" if n == 1 else f"{n} itens"
    sozinhos = sum(1 for f in feitos if f.get("aprovado_sozinho"))
    if not pode_aprovar and sozinhos:
        return {"ids": [f["id"] for f in feitos], "itens": feitos,
                "message": f"{frase}: {sozinhos} aprovado(s) sozinho(s) (pedido de sempre), "
                           f"{n - sozinhos} para aprovação."}
    return {"ids": [f["id"] for f in feitos], "itens": feitos,
            "message": f"{frase} na lista." if pode_aprovar else f"{frase} para aprovação."}
