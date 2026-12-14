"""Cadastros de apoio: setores, locais de estoque, categorias e unidades de medida.

Os quatro moram no mesmo arquivo de propósito: são tabelas pequenas, editadas
na mesma tela e sempre lidas juntas. Leitura só exige autenticação (o formulário
de produto precisa das quatro); a escrita exige a chave do módulo.
"""

from fastapi import APIRouter, Depends, HTTPException, Query

import auditoria
from database import get_cursor
from models.cadastros import (
    ApelidoUnidade,
    CategoriaCreate,
    CategoriaResponse,
    CategoriaUpdate,
    GRANDEZAS,
    JuntarUnidade,
    LocalCreate,
    LocalResponse,
    LocalUpdate,
    SetorCreate,
    SetorResponse,
    SetorUpdate,
    TIPOS_CATEGORIA,
    TIPOS_LOCAL,
    TipoDescricaoResponse,
    TipoDescricaoUpdate,
    UnidadeMedidaCreate,
    UnidadeMedidaResponse,
    UnidadeMedidaUpdate,
)
from seguranca import Contexto, contexto_atual, requer_permissao, unidade_atual
from services import unidade_apelidos

router = APIRouter(tags=["cadastros"])


def _valida(valor: str | None, aceitos: tuple[str, ...], campo: str) -> None:
    if valor is not None and valor not in aceitos:
        raise HTTPException(
            status_code=400, detail=f"{campo} inválido. Use: {', '.join(aceitos)}"
        )


def _sets(dados: dict) -> tuple[str, list]:
    return ", ".join(f"{c} = %s" for c in dados), list(dados.values())


def _texto(valor: str | None) -> str | None:
    """Descrição em branco é AUSÊNCIA de descrição: guarda nulo, não string vazia —
    senão a dica do cadastro do produto mostraria um balão vazio."""
    valor = (valor or "").strip()
    return valor or None


# ================================================================ setores


@router.get("/setores", response_model=list[SetorResponse])
def listar_setores(incluir_inativos: bool = False, ctx: Contexto = Depends(contexto_atual)):
    with get_cursor() as cur:
        cur.execute(
            """SELECT id, nome, cor, ordem, id_unidade, ativo, integrado_pdv, descricao
                 FROM setores
                WHERE (%s OR ativo) ORDER BY ordem, nome""",
            (incluir_inativos,),
        )
        return [dict(r) for r in cur.fetchall()]


@router.post("/setores", status_code=201)
def criar_setor(body: SetorCreate,
                ctx: Contexto = Depends(requer_permissao("cadastros.setores"))) -> dict:
    with get_cursor() as cur:
        _recusar_repetido(
            cur,
            """SELECT 1 FROM setores
                WHERE lower(nome) = lower(%s) AND coalesce(id_unidade, 0) = coalesce(%s, 0)""",
            (body.nome.strip(), body.id_unidade),
            f"Já existe um setor chamado {body.nome.strip()}.",
        )
        cur.execute(
            """INSERT INTO setores (nome, cor, ordem, id_unidade, ativo, integrado_pdv, descricao)
               VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id""",
            (body.nome.strip(), body.cor, body.ordem, body.id_unidade, body.ativo,
             body.integrado_pdv, _texto(body.descricao)),
        )
        novo = cur.fetchone()["id"]
        auditoria.registrar(cur, ctx.id_usuario, "setor", novo, "criar", depois=body.model_dump())
    return {"id": novo, "message": "Setor criado"}


@router.put("/setores/{id_setor}")
def atualizar_setor(id_setor: int, body: SetorUpdate,
                    ctx: Contexto = Depends(requer_permissao("cadastros.setores"))) -> dict:
    dados = body.model_dump(exclude_unset=True)
    if not dados:
        raise HTTPException(status_code=400, detail="Nada para atualizar")
    if "descricao" in dados:
        dados["descricao"] = _texto(dados["descricao"])
    with get_cursor() as cur:
        # ⚠️ O `SELECT` do "antes" traz o campo novo: sem ele, marcar ou
        # desmarcar a integração entraria na auditoria como se nada tivesse
        # mudado. É a mesma lição do `um_estoque` que faltava no PUT do produto.
        cur.execute("SELECT nome, cor, ordem, ativo, integrado_pdv, descricao "
                    "  FROM setores WHERE id = %s",
                    (id_setor,))
        antes = cur.fetchone()
        if not antes:
            raise HTTPException(status_code=404, detail="Setor não encontrado")
        sets, valores = _sets(dados)
        cur.execute(f"UPDATE setores SET {sets} WHERE id = %s", [*valores, id_setor])
        auditoria.registrar(cur, ctx.id_usuario, "setor", id_setor, "atualizar",
                            antes=dict(antes), depois=dados)
    return {"message": "Setor atualizado"}


@router.delete("/setores/{id_setor}")
def desativar_setor(id_setor: int,
                    ctx: Contexto = Depends(requer_permissao("cadastros.setores"))) -> dict:
    with get_cursor() as cur:
        # ⚠️ A conferência do patrimônio (140) também é história do setor: a folha dela
        # diria "setor —" e o DELETE pararia na chave estrangeira com 500.
        cur.execute("""SELECT (SELECT count(*) FROM produtos WHERE id_setor = %s)
                            + (SELECT count(*) FROM bem_conferencias WHERE id_setor = %s) AS n""",
                    (id_setor, id_setor))
        if cur.fetchone()["n"]:
            # Nunca apaga o que já foi usado: o histórico ficaria sem nome.
            cur.execute("UPDATE setores SET ativo = false WHERE id = %s", (id_setor,))
            auditoria.registrar(cur, ctx.id_usuario, "setor", id_setor, "desativar")
            return {"message": "Setor tem produtos e foi desativado, não excluído"}
        cur.execute("DELETE FROM setores WHERE id = %s", (id_setor,))
        auditoria.registrar(cur, ctx.id_usuario, "setor", id_setor, "excluir")
    return {"message": "Setor excluído"}


# ================================================================ locais


@router.get("/locais", response_model=list[LocalResponse])
def listar_locais(incluir_inativos: bool = False, todas_lojas: bool = False,
                  ctx: Contexto = Depends(contexto_atual)):
    """As prateleiras da loja ATUAL.

    🔑 **Filtra pela loja, e não só pelo que a pessoa pode ver.** O
    `ve_unidade` sozinho devolve tudo para quem enxerga todas as lojas — e no
    dia em que existiu a segunda, o administrador passou a ver os locais das
    duas na mesma lista, com dois "Estoque" marcados como principal. Quem opera
    opera numa loja de cada vez; a que vale é a do seletor.
    ⚠️ Mesma correção que a listagem de vendas e a de inventários já
    precisaram. Toda lista de coisa que tem `id_unidade` nasce com essa dívida.

    🔑 **`todas_lojas` existe por causa da TRANSFERÊNCIA ENTRE LOJAS.** O destino
    de uma transferência pode ser a prateleira da outra loja — é o que a casa faz
    quando a matriz produz e manda para a filial. Só as lojas que a pessoa
    ENXERGA entram: quem não vê a loja não empurra mercadoria para dentro dela.
    ⚠️ Aí o nome da loja vem junto (`loja`), senão a lista mostraria dois
    "Estoque" e quem escolhe não teria como saber qual é qual.
    """
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        cur.execute(
            """SELECT l.id, l.id_unidade, l.nome, l.tipo, l.principal, l.ativo,
                      l.id_setor, s.nome AS setor,
                      u.apelido AS loja_apelido, u.nome AS loja_nome
                 FROM locais_estoque l
                 JOIN unidades u ON u.id = l.id_unidade
                 LEFT JOIN setores s ON s.id = l.id_setor
                WHERE (%(inativos)s OR l.ativo)
                  AND (%(todas)s OR l.id_unidade = %(u)s)
                  AND (NOT %(todas)s OR u.ativo)
                ORDER BY (l.id_unidade = %(u)s) DESC, u.id, l.principal DESC, l.nome""",
            {"inativos": incluir_inativos, "todas": todas_lojas, "u": id_unidade},
        )
        linhas = [dict(r) for r in cur.fetchall()]
    saida = []
    for l in linhas:
        if todas_lojas and not ctx.ve_unidade(l["id_unidade"]):
            continue
        l["loja"] = l.pop("loja_apelido", None) or l.pop("loja_nome", None)
        l.pop("loja_nome", None)
        saida.append(l)
    return saida


def _recusar_repetido(cur, sql: str, parametros: tuple, mensagem: str) -> None:
    """Nome repetido é 409 com frase, não 500.

    A unicidade é do banco (é o certo), mas deixar a constraint estourar
    devolvia "Internal Server Error" para quem só digitou duas vezes o mesmo
    nome — e isso acontece no primeiro dia, cadastrando as tabelas de apoio.
    """
    cur.execute(sql, parametros)
    if cur.fetchone():
        raise HTTPException(status_code=409, detail=mensagem)


@router.post("/locais", status_code=201)
def criar_local(body: LocalCreate,
                ctx: Contexto = Depends(requer_permissao("cadastros.locais"))) -> dict:
    _valida(body.tipo, TIPOS_LOCAL, "tipo")
    with get_cursor() as cur:
        # 🔴 (14/12/2026) **Sem loja no corpo, vale a do SELETOR — não a matriz.** Caía na matriz: com
        # "Botané Raiz" no alto, tela e conector criavam o local na Itoupavazinha (9 criados por engano,
        # ids 24–32). Editar funcionava porque o PUT não escolhe loja. Mesma regra de toda gravação:
        # `unidade_atual`. E loja mandada no corpo só se a pessoa enxerga.
        id_unidade = body.id_unidade if body.id_unidade is not None else unidade_atual(cur, ctx)
        if not ctx.ve_unidade(id_unidade):
            raise HTTPException(status_code=403, detail="Sem acesso a essa loja.")
        _recusar_repetido(
            cur,
            "SELECT 1 FROM locais_estoque WHERE id_unidade = %s AND lower(nome) = lower(%s)",
            (id_unidade, body.nome.strip()),
            f"Já existe um local chamado {body.nome.strip()}.",
        )
        if body.principal:
            cur.execute(
                "UPDATE locais_estoque SET principal = false WHERE id_unidade = %s", (id_unidade,)
            )
        # O PRIMEIRO local da loja é o principal, marque-se ou não a caixinha.
        # Quem cadastra "Balcão" e vai contar o estoque não tem por que saber o
        # que "principal" quer dizer — e as telas usam o principal como padrão.
        principal = body.principal
        if not principal:
            cur.execute(
                "SELECT 1 FROM locais_estoque WHERE id_unidade = %s AND principal", (id_unidade,)
            )
            principal = cur.fetchone() is None
        # ⚠️ O setor é conferido: id inventado estouraria na chave estrangeira
        # como 500, e setor de OUTRA loja classificaria a prateleira daqui com
        # o trabalho de lá.
        if body.id_setor is not None:
            cur.execute(
                """SELECT 1 FROM setores
                    WHERE id = %s AND (id_unidade IS NULL OR id_unidade = %s)""",
                (body.id_setor, id_unidade))
            if not cur.fetchone():
                raise HTTPException(status_code=400,
                                    detail="Setor não encontrado nesta loja.")
        cur.execute(
            """INSERT INTO locais_estoque (id_unidade, nome, tipo, principal, ativo, id_setor)
               VALUES (%s, %s, %s, %s, %s, %s) RETURNING id""",
            (id_unidade, body.nome.strip(), body.tipo, principal, body.ativo, body.id_setor),
        )
        novo = cur.fetchone()["id"]
        auditoria.registrar(cur, ctx.id_usuario, "local", novo, "criar",
                            depois=body.model_dump(), id_unidade=id_unidade)
    return {"id": novo, "message": "Local criado"}


@router.put("/locais/{id_local}")
def atualizar_local(id_local: int, body: LocalUpdate,
                    ctx: Contexto = Depends(requer_permissao("cadastros.locais"))) -> dict:
    dados = body.model_dump(exclude_unset=True)
    _valida(dados.get("tipo"), TIPOS_LOCAL, "tipo")
    if not dados:
        raise HTTPException(status_code=400, detail="Nada para atualizar")
    with get_cursor() as cur:
        # ⚠️ O campo novo entra no "antes": sem ele, mudar o setor da prateleira
        # entraria na auditoria como se nada tivesse mudado. Mesma lição do
        # `um_estoque` que faltava no PUT do produto.
        cur.execute(
            """SELECT id_unidade, nome, tipo, principal, ativo, id_setor
                 FROM locais_estoque WHERE id = %s""",
            (id_local,),
        )
        antes = cur.fetchone()
        if not antes:
            raise HTTPException(status_code=404, detail="Local não encontrado")
        if dados.get("id_setor") is not None:
            cur.execute(
                """SELECT 1 FROM setores
                    WHERE id = %s AND (id_unidade IS NULL OR id_unidade = %s)""",
                (dados["id_setor"], antes["id_unidade"]))
            if not cur.fetchone():
                raise HTTPException(status_code=400,
                                    detail="Setor não encontrado nesta loja.")
        if dados.get("principal"):
            cur.execute(
                "UPDATE locais_estoque SET principal = false WHERE id_unidade = %s AND id <> %s",
                (antes["id_unidade"], id_local),
            )
        sets, valores = _sets(dados)
        cur.execute(f"UPDATE locais_estoque SET {sets} WHERE id = %s", [*valores, id_local])
        auditoria.registrar(cur, ctx.id_usuario, "local", id_local, "atualizar",
                            antes=dict(antes), depois=dados)
    return {"message": "Local atualizado"}


@router.delete("/locais/{id_local}")
def desativar_local(id_local: int,
                    ctx: Contexto = Depends(requer_permissao("cadastros.locais"))) -> dict:
    with get_cursor() as cur:
        cur.execute("UPDATE locais_estoque SET ativo = false WHERE id = %s", (id_local,))
        auditoria.registrar(cur, ctx.id_usuario, "local", id_local, "desativar")
    return {"message": "Local desativado"}


# ================================================================ tipos de produto
#
# 🔑 A LISTA de tipos é do sistema (`TIPOS`, models/produtos.py) e não se edita; a
# EXPLICAÇÃO de cada um é da casa (133, pedido do dono 25/10/2026): é a dica que
# aparece ao passar o mouse no Tipo do cadastro do produto. Tipo sem linha na tabela
# volta com descrição nula — a tela cai na ajuda que já vem no código.


@router.get("/tipos-produto", response_model=list[TipoDescricaoResponse])
def listar_tipos_produto(ctx: Contexto = Depends(contexto_atual)):
    with get_cursor() as cur:
        cur.execute("SELECT tipo, descricao FROM tipos_produto_descricao")
        descricoes = {r["tipo"]: r["descricao"] for r in cur.fetchall()}
    return [{"tipo": t, "descricao": descricoes.get(t)} for t in TIPOS_CATEGORIA]


@router.put("/tipos-produto/{tipo}")
def atualizar_tipo_produto(tipo: str, body: TipoDescricaoUpdate,
                           ctx: Contexto = Depends(requer_permissao("cadastros.produtos"))) -> dict:
    _valida(tipo, TIPOS_CATEGORIA, "tipo")
    descricao = _texto(body.descricao)
    with get_cursor() as cur:
        cur.execute("SELECT descricao FROM tipos_produto_descricao WHERE tipo = %s", (tipo,))
        antes = cur.fetchone()
        cur.execute(
            """INSERT INTO tipos_produto_descricao (tipo, descricao) VALUES (%s, %s)
               ON CONFLICT (tipo) DO UPDATE SET descricao = EXCLUDED.descricao,
                                                atualizado_em = now()""",
            (tipo, descricao),
        )
        auditoria.registrar(cur, ctx.id_usuario, "tipo_produto", tipo, "atualizar",
                            antes=dict(antes) if antes else None,
                            depois={"descricao": descricao})
    return {"message": "Descrição do tipo atualizada"}


# ================================================================ categorias


@router.get("/categorias", response_model=list[CategoriaResponse])
def listar_categorias(incluir_inativas: bool = False, ctx: Contexto = Depends(contexto_atual)):
    """Devolve a árvore achatada, já com o caminho montado e em ordem de leitura."""
    with get_cursor() as cur:
        cur.execute(
            """
            WITH RECURSIVE arvore AS (
                SELECT c.id, c.id_pai, c.nome, c.tipo, c.ordem, c.ativo, c.integrado_pdv,
                       c.descricao, c.nome::text AS caminho, 0 AS nivel,
                       lpad(c.ordem::text, 5, '0') || c.nome AS chave
                  FROM categorias c WHERE c.id_pai IS NULL
                UNION ALL
                SELECT f.id, f.id_pai, f.nome, f.tipo, f.ordem, f.ativo, f.integrado_pdv,
                       f.descricao, a.caminho || ' › ' || f.nome, a.nivel + 1,
                       a.chave || '/' || lpad(f.ordem::text, 5, '0') || f.nome
                  FROM categorias f JOIN arvore a ON a.id = f.id_pai
            )
            SELECT a.id, a.id_pai, a.nome, a.caminho, a.nivel, a.tipo, a.ordem, a.ativo,
                   a.integrado_pdv, a.descricao,
                   (SELECT count(*) FROM produtos p WHERE p.id_categoria = a.id) AS produtos
              FROM arvore a
             WHERE (%s OR a.ativo)
             ORDER BY a.chave
            """,
            (incluir_inativas,),
        )
        return [dict(r) for r in cur.fetchall()]


def _descendentes(cur, id_categoria: int) -> set[int]:
    cur.execute(
        """
        WITH RECURSIVE abaixo AS (
            SELECT id FROM categorias WHERE id_pai = %s
            UNION ALL
            SELECT c.id FROM categorias c JOIN abaixo a ON a.id = c.id_pai
        ) SELECT id FROM abaixo
        """,
        (id_categoria,),
    )
    return {r["id"] for r in cur.fetchall()}


@router.post("/categorias", status_code=201)
def criar_categoria(body: CategoriaCreate,
                    ctx: Contexto = Depends(requer_permissao("cadastros.categorias"))) -> dict:
    _valida(body.tipo, TIPOS_CATEGORIA, "tipo")
    with get_cursor() as cur:
        cur.execute(
            """INSERT INTO categorias (nome, id_pai, tipo, ordem, ativo, integrado_pdv, descricao)
               VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id""",
            (body.nome.strip(), body.id_pai, body.tipo, body.ordem, body.ativo,
             body.integrado_pdv, _texto(body.descricao)),
        )
        nova = cur.fetchone()["id"]
        auditoria.registrar(cur, ctx.id_usuario, "categoria", nova, "criar",
                            depois=body.model_dump())
    return {"id": nova, "message": "Categoria criada"}


@router.put("/categorias/{id_categoria}")
def atualizar_categoria(id_categoria: int, body: CategoriaUpdate,
                        ctx: Contexto = Depends(requer_permissao("cadastros.categorias"))) -> dict:
    dados = body.model_dump(exclude_unset=True)
    _valida(dados.get("tipo"), TIPOS_CATEGORIA, "tipo")
    if not dados:
        raise HTTPException(status_code=400, detail="Nada para atualizar")
    if "descricao" in dados:
        dados["descricao"] = _texto(dados["descricao"])
    with get_cursor() as cur:
        cur.execute(
            # ⚠️ O campo novo entra no "antes": sem ele, marcar ou desmarcar a
            # integração entraria na auditoria como se nada tivesse mudado.
            "SELECT nome, id_pai, tipo, ordem, ativo, integrado_pdv, descricao "
            "  FROM categorias WHERE id = %s",
            (id_categoria,),
        )
        antes = cur.fetchone()
        if not antes:
            raise HTTPException(status_code=404, detail="Categoria não encontrada")

        novo_pai = dados.get("id_pai")
        if novo_pai is not None:
            # Pai que está abaixo dela criaria um ciclo — e a consulta recursiva
            # da árvore entraria em laço infinito.
            if novo_pai == id_categoria or novo_pai in _descendentes(cur, id_categoria):
                raise HTTPException(
                    status_code=400,
                    detail="Uma categoria não pode ficar dentro dela mesma ou de uma filha",
                )

        sets, valores = _sets(dados)
        cur.execute(f"UPDATE categorias SET {sets} WHERE id = %s", [*valores, id_categoria])
        auditoria.registrar(cur, ctx.id_usuario, "categoria", id_categoria, "atualizar",
                            antes=dict(antes), depois=dados)
    return {"message": "Categoria atualizada"}


@router.delete("/categorias/{id_categoria}")
def excluir_categoria(id_categoria: int,
                      ctx: Contexto = Depends(requer_permissao("cadastros.categorias"))) -> dict:
    with get_cursor() as cur:
        cur.execute("SELECT count(*) AS n FROM categorias WHERE id_pai = %s", (id_categoria,))
        if cur.fetchone()["n"]:
            raise HTTPException(
                status_code=409, detail="Categoria tem subcategorias. Mova ou exclua elas antes."
            )
        cur.execute("SELECT count(*) AS n FROM produtos WHERE id_categoria = %s", (id_categoria,))
        if cur.fetchone()["n"]:
            cur.execute("UPDATE categorias SET ativo = false WHERE id = %s", (id_categoria,))
            auditoria.registrar(cur, ctx.id_usuario, "categoria", id_categoria, "desativar")
            return {"message": "Categoria tem produtos e foi desativada, não excluída"}
        cur.execute("DELETE FROM categorias WHERE id = %s", (id_categoria,))
        auditoria.registrar(cur, ctx.id_usuario, "categoria", id_categoria, "excluir")
    return {"message": "Categoria excluída"}


# ================================================================ unidades de medida


@router.get("/unidades-medida", response_model=list[UnidadeMedidaResponse])
def listar_um(incluir_inativas: bool = False, ctx: Contexto = Depends(contexto_atual)):
    with get_cursor() as cur:
        cur.execute(
            """SELECT sigla, nome, grandeza, fator_base, ativo FROM unidades_medida
                WHERE (%s OR ativo) ORDER BY grandeza, fator_base DESC, sigla""",
            (incluir_inativas,),
        )
        return [dict(r) for r in cur.fetchall()]


@router.post("/unidades-medida", status_code=201)
def criar_um(body: UnidadeMedidaCreate,
             ctx: Contexto = Depends(requer_permissao("cadastros.unidades_medida"))) -> dict:
    _valida(body.grandeza, GRANDEZAS, "grandeza")
    sigla = body.sigla.strip().upper()
    with get_cursor() as cur:
        cur.execute("SELECT 1 FROM unidades_medida WHERE sigla = %s", (sigla,))
        if cur.fetchone():
            raise HTTPException(status_code=409, detail="Já existe unidade com esta sigla")
        cur.execute(
            """INSERT INTO unidades_medida (sigla, nome, grandeza, fator_base, ativo)
               VALUES (%s, %s, %s, %s, %s)""",
            (sigla, body.nome.strip(), body.grandeza, body.fator_base, body.ativo),
        )
        auditoria.registrar(cur, ctx.id_usuario, "unidade_medida", sigla, "criar",
                            depois=body.model_dump())
    return {"sigla": sigla, "message": "Unidade criada"}


@router.put("/unidades-medida/{sigla}")
def atualizar_um(sigla: str, body: UnidadeMedidaUpdate,
                 ctx: Contexto = Depends(requer_permissao("cadastros.unidades_medida"))) -> dict:
    dados = body.model_dump(exclude_unset=True)
    _valida(dados.get("grandeza"), GRANDEZAS, "grandeza")
    if not dados:
        raise HTTPException(status_code=400, detail="Nada para atualizar")
    sigla = sigla.upper()
    with get_cursor() as cur:
        cur.execute(
            "SELECT nome, grandeza, fator_base, ativo FROM unidades_medida WHERE sigla = %s",
            (sigla,),
        )
        antes = cur.fetchone()
        if not antes:
            raise HTTPException(status_code=404, detail="Unidade não encontrada")
        sets, valores = _sets(dados)
        cur.execute(f"UPDATE unidades_medida SET {sets} WHERE sigla = %s", [*valores, sigla])
        auditoria.registrar(cur, ctx.id_usuario, "unidade_medida", sigla, "atualizar",
                            antes=dict(antes), depois=dados)
    return {"message": "Unidade atualizada"}


# ================================================ o de-para das unidades de fora


@router.get("/unidades-medida/apelidos")
def listar_apelidos(ctx: Contexto = Depends(contexto_atual)) -> dict:
    """O que já foi traduzido, e o que ainda está esperando alguém.

    🔑 **Decisão do dono (09/09/2026):** *"conforme as unidades vão chegando
    pelas notas podemos ir vinculando ou cadastrando"*. A alternativa era
    importar de uma vez as 603 unidades do cadastro do Omie — global,
    compartilhado, com `%`, `01` e `18x4x4` no meio.

    ⚠️ **`pendentes` é uma CONSULTA, não uma tabela.** Mesma decisão da fila de
    envio ao PDV: uma fila mantida à mão precisaria ser alimentada em todo lugar
    que grava um item de nota, e o próximo lugar nasceria sem ela.

    ⚠️ Só LEITURA exige apenas autenticação: a tela de Cadastros mostra o número
    de pendentes para quem passa por ali, e esconder isso de quem não edita não
    protege nada — o que edita tem a permissão nas rotas abaixo.
    """
    with get_cursor() as cur:
        return {"pendentes": unidade_apelidos.pendentes(cur),
                "apelidos": unidade_apelidos.listar(cur)}


@router.post("/unidades-medida/apelidos")
def vincular_apelido(
    body: ApelidoUnidade,
    ctx: Contexto = Depends(requer_permissao("cadastros.unidades_medida")),
) -> dict:
    """Diz que o texto que vem nas notas significa esta unidade daqui.

    ⚠️ **Regravar é o caso comum**, não um erro: quem traduziu "PC" para UN e
    percebeu que era PCT corrige aqui. A correção vale para a PRÓXIMA nota — o
    razão é append-only, e quantidade já gravada se corrige por estorno.
    """
    with get_cursor() as cur:
        r = unidade_apelidos.vincular(cur, body.apelido, body.sigla, ctx.id_usuario)
        auditoria.registrar(cur, ctx.id_usuario, "unidade_medida", r["sigla"],
                            "apelido_vincular", depois=r)
    return r


@router.get("/unidades-medida/{sigla}/juntar")
def previa_juntar_unidade(
    sigla: str, em: str = Query(min_length=1, max_length=6),
    ctx: Contexto = Depends(requer_permissao("cadastros.unidades_medida")),
) -> dict:
    """O que juntar `sigla` em `em` vai mexer — sem mexer (23/10/2026, pedido do dono)."""
    with get_cursor() as cur:
        return unidade_apelidos.previa_juntar(cur, sigla, em)


@router.post("/unidades-medida/{sigla}/juntar")
def juntar_unidade(
    sigla: str, body: JuntarUnidade,
    ctx: Contexto = Depends(requer_permissao("cadastros.unidades_medida")),
) -> dict:
    """Junta uma unidade em outra que quer dizer o mesmo (UN1 → UN).

    🔑 Pedido do dono (23/10/2026): o Omie tem `1UNID`, `UN`, `UN1` para a mesma coisa,
    e a casa quer uma só. A absorvida some do cadastro e vira APELIDO da que fica —
    a próxima nota ou catálogo do Omie que a trouxer já entra na principal. Ver
    `unidade_apelidos.juntar`.
    """
    with get_cursor() as cur:
        r = unidade_apelidos.juntar(cur, sigla, body.em, ctx.id_usuario)
        auditoria.registrar(cur, ctx.id_usuario, "unidade_medida", r["absorvida"], "juntar",
                            depois=r)
    return r


@router.delete("/unidades-medida/apelidos/{apelido}")
def remover_apelido(
    apelido: str,
    ctx: Contexto = Depends(requer_permissao("cadastros.unidades_medida")),
) -> dict:
    """Desfaz a tradução — a unidade volta para a fila."""
    with get_cursor() as cur:
        r = unidade_apelidos.remover(cur, apelido)
        auditoria.registrar(cur, ctx.id_usuario, "unidade_medida",
                            unidade_apelidos.limpar(apelido), "apelido_remover")
    return r
