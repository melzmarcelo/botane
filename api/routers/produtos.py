"""Produtos — o cadastro central.

Leitura só exige autenticação: a cozinha consulta produto sem poder editar.
Escrita exige `cadastros.produtos`.
"""

from decimal import Decimal

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile

import arquivos
import auditoria
from database import get_cursor
from models.produtos import (
    AlteracaoMultiplaRequest,
    ColherEanRequest,
    FotoDoProduto,
    ConversaoDoCodigoRequest,
    DescricaoDoCodigoRequest,
    DesvincularCodigoRequest,
    FundirGrupoRequest,
    LocalDoProduto,
    LocalDoProdutoRequest,
    MoverCodigosRequest,
    PrecoDaLoja,
    KitRequest,
    UnidadesCompraRequest,
    ContagemProdutos,
    CustoInformadoRequest,
    ProdutoCreate,
    ProdutoResponse,
    ProdutoResumo,
    ProdutoUpdate,
    STATUS,
    TIPOS,
    TIPOS_SEM_ESTOQUE,
    VincularRequest,
)
from paginacao import pagina
from seguranca import Contexto, contexto_atual, requer_permissao, unidade_atual
from services import custo_referencia
from services import reclassificacao
from services import custos as motor_custos
from services import alteracao_multipla as alteracao_multipla_motor
from services import ean_das_notas, kits, openfoodfacts, precos, produtos_vinculo, traducao
from services import produtos_em_uso
from services import troca_de_unidade
from services import foto_do_produto, fotos_por_link
from services.pdv import aba_produto

router = APIRouter(prefix="/produtos", tags=["produtos"])

_EDITAVEIS = (
    "codigo", "nome", "nome_curto", "tipo", "id_categoria", "id_pdv_categoria", "id_perfil_tributario", "id_setor",
    "producao_propria", "controla_estoque", "um_estoque", "um_compra", "fator_compra",
    "id_local_padrao", "id_local_venda", "id_setor_producao", "modo_producao",
    "perecivel", "validade_dias", "controla_lote", "controla_validade",
    "estoque_minimo", "estoque_maximo", "ncm", "codigo_barras", "codigo_omie",
    "codigo_pdv",
    # ⚠️ Quem já tem `codigo_pdv` nasce marcado, e quem GANHA o código depois
    # também — quem garante isso é o gatilho da 040, não esta lista. Aqui ele é
    # editável porque a marca é uma DECISÃO: um prato novo pode ser marcado
    # antes de existir no PDV (é o que o põe na fila de criação), e um produto
    # que veio de lá pode ser desmarcado para o Botané não mexer nele.
    "integrado_pdv",
    # 194: o valor é digitado no caixa (entrega, vale-presente).
    "preco_no_caixa",
    # 198: serviço que é a taxa de entrega — ganha a aba Entrega (cidades e bairros por loja).
    "taxa_entrega",
    # Vêm do cadastro do Omie e são COMPLETADOS na sincronização — mas
    # continuam editáveis: quem corrige aqui é porque o dado de lá está errado,
    # e a completagem só preenche o que está em branco.
    "cest", "marca", "peso_liquido", "peso_bruto",
    "observacao", "status", "ativo",
    # ⚠️ **A FOTO não entra aqui.** Ela chega por `POST /produtos/{id}/foto`,
    # que é multipart — este formulário é JSON, e um campo de arquivo no meio
    # dele faria o salvar carregar megabytes a cada correção de preço.
    "nome_catalogo", "informacao_adicional",
)


# ⚠️ As três colunas com índice único além do `codigo`. Deixar a constraint
# estourar devolve "Internal Server Error" para quem só digitou um código que já
# é de outro produto — mesma família do nome repetido em tabela de apoio, que já
# custou um chamado. Ver `_recusar_codigo_de_outro`.
_UNICOS = (
    ("codigo_omie", "o código do Omie"),
    ("codigo_pdv", "o código do PDV"),
    ("codigo_barras", "o código de barras"),
)


def _recusar_codigo_de_outro(cur, dados: dict, id_produto: int | None = None) -> None:
    """Código único que já é de outro cadastro vira 409 com frase, não 500.

    ⚠️ E a frase **nomeia o dono** — porque a ação seguinte quase sempre é abrir
    aquele produto e usar o botão Vincular: dois cadastros disputando o mesmo
    identificador externo costumam ser o mesmo produto.
    """
    for coluna, rotulo in _UNICOS:
        valor = (dados.get(coluna) or "").strip() if isinstance(dados.get(coluna), str) \
            else dados.get(coluna)
        if not valor:
            continue
        cur.execute(
            f"SELECT id, codigo, nome FROM produtos WHERE {coluna} = %s AND id <> %s",
            (str(valor), id_produto or 0),
        )
        dono = cur.fetchone()
        if dono:
            raise HTTPException(
                status_code=409,
                detail=(f"{rotulo} {valor} já é de “{dono['nome']}” ({dono['codigo']}). "
                        "Se for o mesmo produto, abra aquele cadastro e use Vincular."),
            )


def _proximo_codigo(cur) -> str:
    cur.execute("SELECT nextval('seq_codigo_produto') AS n")
    return f"P{cur.fetchone()['n']:04d}"


MODOS_PRODUCAO = ("PARA_ESTOQUE", "NA_HORA")


def _valida_basico(dados: dict) -> None:
    if dados.get("tipo") and dados["tipo"] not in TIPOS:
        raise HTTPException(status_code=400, detail=f"Tipo inválido. Use: {', '.join(TIPOS)}")
    # 🔑 **Serviço não movimenta estoque físico** (131): a taxa de entrega não tem saldo
    # nem local. O cadastro sai sem controle de estoque, peça-se o que se pedir — recusar
    # faria toda criação de serviço esbarrar no padrão `controla_estoque = true`.
    if dados.get("tipo") in TIPOS_SEM_ESTOQUE:
        dados["controla_estoque"] = False
    if dados.get("status") and dados["status"] not in STATUS:
        raise HTTPException(status_code=400, detail=f"Status inválido. Use: {', '.join(STATUS)}")
    if dados.get("modo_producao") and dados["modo_producao"] not in MODOS_PRODUCAO:
        raise HTTPException(
            status_code=400,
            detail=f"Modo de produção inválido. Use: {', '.join(MODOS_PRODUCAO)}",
        )
    if dados.get("modo_producao") == "NA_HORA" and dados.get("producao_propria") is False:
        raise HTTPException(
            status_code=400,
            detail="Produzido na hora precisa ser de produção própria — é a ficha que baixa.",
        )
    if dados.get("producao_propria") and dados.get("tipo") not in (None, "PRODUZIDO", "KIT"):
        raise HTTPException(
            status_code=400,
            detail="Produção própria só vale para produto produzido ou kit.",
        )
    # ⚠️ **A trava do banco (`ck_produto_rascunho`) vazava como 500.** Produto
    # ATIVO precisa de unidade de estoque — é ela que decide o custo por
    # unidade, e sem ela ficha, CMV e compra herdam um número sem significado.
    # A regra é certa; o que estava errado era a mensagem: quem cadastrava um
    # prato sem escolher unidade recebia "Internal Server Error" e não tinha
    # como adivinhar. Mesma família do nome repetido em tabela de apoio.
    if (dados.get("status") or "ATIVO") == "ATIVO" and not dados.get("um_estoque"):
        raise HTTPException(
            status_code=400,
            detail=("Produto ativo precisa de unidade de estoque — é ela que dá sentido à "
                    "quantidade. Escolha uma, ou salve como rascunho para conferir depois."),
        )


def _gravar_preco(cur, id_produto: int, preco: float | None, id_usuario: int) -> None:
    """Fecha o preço vigente e abre outro. O histórico é o que sustenta a margem.

    ⚠️ **O formulário do produto grava o preço da CASA**, não o da loja atual —
    de propósito. Numa casa de uma loja só não existe distinção, e fazer o
    formulário gravar por loja faria o preço "da casa" nunca ser definido: cada
    filial teria o seu e nenhuma herdaria nada. O preço de uma loja específica
    se define no bloco próprio da tela do produto.
    """
    from services import precos

    precos.gravar(cur, id_produto, preco, id_usuario, None)

def _gravar_fornecedores(cur, id_produto: int, lista) -> None:
    """Só sai da tabela quem saiu da lista.

    Apagar tudo e reinserir levava junto o que a tela não manda: `ultima_compra`
    (e o `ultimo_preco`, quando a linha é nova) são escritos pelo LANÇAMENTO da
    nota, não pelo formulário. Salvar o produto zerava o preço de compra e, com
    ele, o custo de reserva de toda ficha do insumo sem entrada no estoque.
    """
    ids = [f.id_fornecedor for f in lista]
    if ids:
        cur.execute(
            "DELETE FROM produto_fornecedor WHERE id_produto = %s AND id_fornecedor <> ALL(%s)",
            (id_produto, ids),
        )
    else:
        cur.execute("DELETE FROM produto_fornecedor WHERE id_produto = %s", (id_produto,))
    for f in lista:
        cur.execute(
            """INSERT INTO produto_fornecedor
                   (id_produto, id_fornecedor, codigo_no_fornecedor, embalagem, fator,
                    ultimo_preco, preferencial)
               VALUES (%s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT (id_produto, id_fornecedor) DO UPDATE
                   SET codigo_no_fornecedor = EXCLUDED.codigo_no_fornecedor,
                       embalagem = EXCLUDED.embalagem,
                       fator = EXCLUDED.fator,
                       ultimo_preco = coalesce(EXCLUDED.ultimo_preco,
                                               produto_fornecedor.ultimo_preco),
                       preferencial = EXCLUDED.preferencial""",
            (id_produto, f.id_fornecedor, f.codigo_no_fornecedor, f.embalagem,
             f.fator, f.ultimo_preco, f.preferencial),
        )


# A coluna do grid → a expressão do ORDER BY. ⚠️ O texto vem DAQUI, nunca da requisição: o que
# a tela manda é só a chave, e chave desconhecida cai na ordem de sempre (por nome).
ORDENS = {
    "codigo": "lower(p.codigo)",
    "nome": "lower(p.nome)",
    "tipo": "p.tipo",
    "categoria": "lower(c.nome)",
    "setor": "lower(s.nome)",
    "unidade": "p.um_estoque",
    "preco": "preco_venda",
    "situacao": "p.status",
}


def _ordem(ordem: str | None, direcao: str) -> str:
    expr = ORDENS.get(ordem or "")
    if not expr:
        return ""
    return f"{expr} {'DESC' if direcao == 'desc' else 'ASC'} NULLS LAST, "


@router.get("", response_model=list[ProdutoResumo])
def listar(
    busca: str | None = Query(default=None, max_length=80),
    tipo: str | None = None,
    id_categoria: int | None = None,
    id_setor: int | None = None,
    status: str | None = None,
    # ⚠️ Filtro do SERVIDOR porque a lista de fichas é paginada: comparar os
    # produzidos com "as fichas que vieram nesta página" apontaria como sem
    # ficha todo produto cuja ficha ficou na página seguinte.
    sem_ficha: bool = False,
    incluir_inativos: bool = False,
    # 🔑 **Ativacao em TRES estados** (09/09/2026, pedido do dono): so ativos,
    # so inativos, ou todos. `incluir_inativos` sozinho nao dava o do meio -- ele
    # so escolhia entre "os ativos" e "todos", e nao havia como perguntar "o que
    # foi desativado?", que e a pergunta de quem esta limpando o cadastro.
    #
    # ⚠️ **`incluir_inativos` FICA**, e nao e redundancia: e o que as outras
    # telas e a exportacao ja mandam. Tirar agora quebraria chamador que nao
    # tem nada a ver com este pedido. Quando `ativo` vem, ele manda.
    ativo: bool | None = None,
    # 🔑 **Dois recortes que eram feitos no NAVEGADOR e agora sao do servidor.**
    # A janela de busca filtrava a pagina depois de recebe-la, e isso quebrava
    # duas coisas de uma vez: o total virava o tamanho da pagina (entao nunca
    # havia segunda pagina) e uma pagina de 25 com um descartado mostrava 24.
    # Recorte que o servidor sabe fazer nao se faz no cliente.
    controla_estoque: bool | None = None,
    excluir_id: int | None = None,
    # 🔑 **Só o que a operação já está tocando** (05/10/2026): em nota aberta,
    # vendido nos últimos 30 dias ou com saldo. É o recorte do alerta de
    # rascunhos — a mesma condição, de `services/produtos_em_uso.py`.
    # `false` é o avesso (29/10/2026, auditoria): o rascunho que ninguém está tocando,
    # candidato a arquivar. Ausente = sem recorte.
    em_uso: bool | None = None,
    # 🔑 **Vende no PDV** (10/11/2026, pedido do dono): a regra de "vai ao PDV" da ficha —
    # marcado para o PDV OU com código de lá (ver cadastros.md, "Vai ao PDV NÃO é integrado_pdv").
    no_pdv: bool | None = None,
    # 🔑 **Só o que se COMPRA** (24/11/2026, pedido do dono para a ordem de compra): fora o
    # que a casa produz. A regra é a de `ordens_compra.TIPOS_PRODUZIDOS`.
    comprado: bool | None = None,
    # 🔑 **Ordenar pelo cabeçalho do grid** (layout novo, fase 2 — 05/11/2026). A lista é
    # paginada, então quem ordena é o servidor: ordenar a página no navegador mostraria os 20
    # primeiros por nome reordenados, e não os 20 mais caros. ⚠️ Só as chaves de `ORDENS`.
    ordem: str | None = Query(default=None, max_length=20),
    direcao: str = Query(default="asc", pattern="^(asc|desc)$"),
    limite: int = Query(default=200, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    resposta: Response = None,
    ctx: Contexto = Depends(contexto_atual),
) -> list[dict]:
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        linhas = pagina(
            cur,
            """
            SELECT p.id, p.codigo, p.nome, p.nome_curto, p.tipo, c.nome AS categoria,
                   s.nome AS setor,
                   p.um_estoque, p.producao_propria, p.controla_estoque, p.controla_lote,
                   p.status, p.ativo, p.preco_no_caixa,
                   -- ⚠️ Nem filtrava por loja: com um preço da casa e um da
                   -- loja, escolhia o de `vigente_de` mais recente, que é
                   -- arbitrário. A regra mora em `services/precos.py`.
                   (SELECT pp.preco_venda FROM produto_precos pp
                     WHERE pp.id_produto = p.id AND pp.vigente_ate IS NULL
                       AND (pp.id_unidade = %s OR pp.id_unidade IS NULL)
                     ORDER BY pp.id_unidade NULLS LAST LIMIT 1) AS preco_venda
              FROM produtos p
              LEFT JOIN categorias c ON c.id = p.id_categoria
              LEFT JOIN setores s ON s.id = p.id_setor
             WHERE (%s::boolean IS NULL OR p.ativo = %s)
               AND (%s::boolean IS NOT NULL OR %s OR p.ativo)
               AND (%s::varchar IS NULL OR p.tipo = %s)
               AND (%s::int IS NULL OR p.id_categoria = %s)
               AND (%s::int IS NULL OR p.id_setor = %s)
               AND (%s::varchar IS NULL OR p.status = %s)
               AND (%s::boolean IS NULL OR p.controla_estoque = %s)
               AND (%s::int IS NULL OR p.id <> %s)
               AND (NOT %s OR NOT EXISTS
                    (SELECT 1 FROM fichas_tecnicas f WHERE f.id_produto = p.id))
               AND (%s::boolean IS NULL OR __EM_USO__ = %s)
               AND (%s::boolean IS NULL
                    OR (p.integrado_pdv OR p.codigo_pdv IS NOT NULL) = %s)
               AND (%s::boolean IS NULL OR (p.tipo NOT IN ('PRODUZIDO', 'KIT')) = %s)
               AND (%s::varchar IS NULL
                    -- 🔑 Sem acento e com as palavras em qualquer ordem (169). O nome curto
                    -- entra porque quem lança a venda digita o nome do PDV (22/10/2026).
                    OR busca_norm(concat_ws(' ', p.nome, p.nome_curto, p.codigo,
                                            p.codigo_barras)) LIKE ALL (busca_padroes(%s)))
             -- O código EXATO na frente: quem digitou "123" quer o 123.
             ORDER BY p.ativo DESC, __ORDEM__
                      (lower(p.codigo) = lower(btrim(coalesce(%s, '')))) DESC, lower(p.nome)
            """.replace("__EM_USO__", produtos_em_uso.EM_USO.format(u="%s"))
               .replace("__ORDEM__", _ordem(ordem, direcao)),
            # ⚠️ A loja vai PRIMEIRO: o `%s` dela está na lista do SELECT, que
            # vem antes do WHERE. Parâmetro posicional é assim — a ordem do SQL
            # é a ordem da tupla.
            (id_unidade,
             ativo, ativo, ativo, incluir_inativos,
             tipo, tipo, id_categoria, id_categoria, id_setor, id_setor,
             status, status,
             controla_estoque, controla_estoque, excluir_id, excluir_id,
             sem_ficha,
             # `em_uso`, as três vezes em que a condição pergunta pela loja, e de novo
             # `em_uso` (o lado direito do `=`).
             em_uso, id_unidade, id_unidade, id_unidade, em_uso,
             no_pdv, no_pdv,
             comprado, comprado,
             busca, busca, busca),
            limite=limite, offset=offset, resposta=resposta,
        )
    return linhas


@router.get("/contagem", response_model=ContagemProdutos)
def contagem(ctx: Contexto = Depends(contexto_atual)) -> dict:
    with get_cursor() as cur:
        cur.execute(
            """SELECT tipo, count(*) FILTER (WHERE ativo) AS n,
                      count(*) FILTER (WHERE NOT ativo) AS inativos,
                      count(*) FILTER (WHERE status = 'RASCUNHO' AND ativo) AS rascunhos
                 FROM produtos GROUP BY tipo"""
        )
        linhas = cur.fetchall()
    return {
        "total": sum(l["n"] for l in linhas),
        "por_tipo": {l["tipo"]: l["n"] for l in linhas},
        "rascunhos": sum(l["rascunhos"] for l in linhas),
        "inativos": sum(l["inativos"] for l in linhas),
    }


@router.post("/alteracao-multipla")
def alteracao_multipla(
        body: AlteracaoMultiplaRequest,
        ctx: Contexto = Depends(requer_permissao("cadastros.produtos"))) -> dict:
    """Muda tipo, categoria, setor ou a ativacao em varios produtos de uma vez.

    🔑 **O pedido do dono (09/09/2026).** O catalogo tem 3.183 produtos e 2.229
    vieram do Omie sem categoria nem setor: arrumar um a um sao quatro passos por
    produto, e ninguem faz duas mil vezes -- o trabalho nao e feito, e o CMV por
    grupo responde "sem categoria" no maior pedaco da lista.

    ⚠️ **`simular=true` e o padrao.** A previa diz quantos MUDAM de verdade,
    quantos ja estavam assim e quais o servidor recusa, antes de qualquer
    escrita. Quem marcou 300 linhas nao confere uma a uma depois.

    ⚠️ **A previa e a aplicacao sao a MESMA funcao.** Duas implementacoes
    divergiriam no primeiro caso especial, e a divergencia apareceria como "a
    previa prometeu 300 e mudou 280", sem ninguem saber qual estava certa.
    """
    with get_cursor() as cur:
        return alteracao_multipla_motor.aplicar(
            cur, body.ids,
            {"tipo": body.tipo, "id_categoria": body.id_categoria,
             "id_setor": body.id_setor, "ativo": body.ativo},
            ctx.id_usuario, simular=body.simular)


@router.post("/reclassificar")
async def reclassificar(
        arquivo: UploadFile = File(...),
        simular: bool = True,
        ctx: Contexto = Depends(requer_permissao("cadastros.produtos"))) -> dict:
    """Tipo, categoria, setor e local padrão de cada produto, por planilha.

    🔑 **Pedido do dono (23/10/2026)**, a reestruturação de tipos, categorias, setores
    e locais: cada produto com o SEU destino. Exporta-se o cadastro, corrige-se no
    Excel e manda-se de volta — ver `services/reclassificacao.py`.
    ⚠️ **`simular=true` é o padrão**: a prévia diz quantos mudam, quantos já estavam
    assim e quais linhas o servidor recusa, com o porquê, antes de qualquer escrita.
    ⚠️ Os bytes são lidos ANTES de pedir a conexão, como no envio de foto.
    """
    conteudo = await arquivo.read(reclassificacao.MAXIMO_BYTES + 1)
    try:
        linhas = reclassificacao.ler(conteudo)
    except reclassificacao.PlanilhaInvalida as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    with get_cursor() as cur:
        return reclassificacao.aplicar(cur, unidade_atual(cur, ctx), linhas,
                                       ctx.id_usuario, simular=simular)


@router.get("/{id_produto}/troca-de-unidade")
def previa_da_troca_de_unidade(
        id_produto: int,
        um_estoque: str,
        um_compra: str | None = None,
        fator_compra: float | None = None,
        # 🔑 **Quantos NOVOS vale 1 ANTIGO** (19/09/2026, pedido do dono: *"abrir
        # uma tela para conversão, exemplo: cada UN vale 2 KG"*). Sem ele a
        # prévia devolve `precisa_fator`, que é o que faz a tela perguntar.
        fator: float | None = None,
        ctx: Contexto = Depends(requer_permissao("cadastros.produtos"))) -> dict:
    """O que a troca de unidade faria com o custo — ANTES de salvar.

    🔑 **"Conforme vou mexendo no fator, o custo nao e ajustado em tempo real"**
    (09/09/2026, relato do dono). A tela precisa dizer, enquanto a pessoa digita,
    que 33,99 vai virar 0,03 — e nao depois, quando ja gravou e nao ha volta.

    ⚠️ Le e nao escreve. E a MESMA funcao que o `PUT` usa para decidir
    (`troca_de_unidade.avaliar`): duas implementacoes divergiriam, e a
    divergencia apareceria como "a tela prometeu um numero e gravou outro".
    """
    with get_cursor() as cur:
        cur.execute("SELECT um_estoque FROM produtos WHERE id = %s", (id_produto,))
        atual = cur.fetchone()
        if not atual:
            raise HTTPException(status_code=404, detail="Produto não encontrado.")
        return troca_de_unidade.avaliar(
            cur, id_produto, atual["um_estoque"], um_estoque,
            um_compra, fator_compra, motor_custos._carregar_ums(cur), fator)


@router.get("/ean-das-notas")
def ean_das_notas_previa(
        ctx: Contexto = Depends(requer_permissao("cadastros.produtos"))) -> dict:
    """O código de barras que as notas já trouxeram, e que o cadastro não tem.

    🔑 **A maior fonte gratuita de EAN é a própria compra.** Medido na base:
    2.019 produtos não têm código de barras nenhum, e nenhuma API de GTIN ajuda
    quem não tem o número. O XML da NF-e traz `cEAN`, o parser já o guarda em
    `nota_itens.codigo_barras`, e ele ficava parado ali.

    ⚠️ **É prévia, não aplicação** — as três armadilhas estão no serviço, e as
    três aparecem aqui: o EAN pode ser o da CAIXA e não o da unidade (a resposta
    marca quando a unidade da nota difere da do estoque), o de-para pode estar
    errado, e `codigo_barras` é único.
    """
    with get_cursor() as cur:
        return ean_das_notas.previa(cur, unidade_atual(cur, ctx))


@router.post("/ean-das-notas")
def ean_das_notas_colher(
        body: ColherEanRequest,
        ctx: Contexto = Depends(requer_permissao("cadastros.produtos"))) -> dict:
    """Grava o EAN nos produtos escolhidos.

    ⚠️ **A tela manda ids, nunca o par (produto, código).** O código de cada um
    é recalculado aqui — aceitá-lo de fora deixaria qualquer chamador plantar um
    código em qualquer produto, e o campo é único: o plantado bloquearia para
    sempre o produto legítimo daquele código.
    """
    with get_cursor() as cur:
        r = ean_das_notas.colher(cur, unidade_atual(cur, ctx),
                                 body.ids_produto, ctx.id_usuario)
        if r["gravados"]:
            # ⚠️ Um registro para o LOTE, com os ids dentro: preencher código de
            # barras em massa é o tipo de coisa que alguém vai querer rastrear
            # depois ("de onde saiu este código?"), e a nota de origem está na
            # prévia, não aqui.
            auditoria.registrar(cur, ctx.id_usuario, "produto", None,
                                "ean_das_notas", depois=r | {"ids": body.ids_produto})
        return r


@router.get("/duplicados")
def duplicados(so_do_omie: bool = False, limite: int = Query(default=300, ge=1, le=1000),
               ctx: Contexto = Depends(requer_permissao("cadastros.produtos"))) -> list[dict]:
    """Cadastros ATIVOS com exatamente o mesmo nome — os candidatos a fusão.

    🔑 **A tela que faltava.** O sistema já mandava para cá (o cartão do PDV em
    Integrações tem "ver possíveis duplicados"), e o endereço não existia: o
    link levava a lugar nenhum.

    ⚠️ **Isto DETECTA, e quem decide é gente.** Nome idêntico é um sinal forte
    dentro de um catálogo só — o do Omie cria um cadastro por código, e o mesmo
    abacate aparece uma vez por fornecedor —, mas continua sendo um sinal:
    "VALE-PRESENTE" pode ser três valores diferentes com o mesmo nome, e o
    mapeador do Omie apara texto no tamanho da coluna, o que faz nomes longos e
    diferentes chegarem aqui iguais. A lista existe para ser OLHADA.

    ⚠️ Declarado ANTES de `/{id_produto}`: o FastAPI casa rotas na ordem de
    declaração, e com o parâmetro na frente "duplicados" viraria um id e o
    pedido morreria em 422.
    """
    with get_cursor() as cur:
        return produtos_vinculo.grupos_por_nome(cur, so_do_omie, limite)


@router.post("/duplicados/fundir")
def fundir_duplicados(body: FundirGrupoRequest,
                      ctx: Contexto = Depends(requer_permissao("cadastros.produtos"))) -> dict:
    """Junta um grupo inteiro num cadastro só.

    ⚠️ **Recebe os ids que a pessoa VIU**, não o nome: entre ver a lista e
    confirmar, uma importação pode ter criado mais um cadastro com aquele nome —
    e fundir o que ninguém olhou é o oposto do que esta tela existe para fazer.
    """
    with get_cursor() as cur:
        try:
            r = produtos_vinculo.fundir_grupo(
                cur, body.id_principal, body.ids_que_saem, ctx.id_usuario,
                body.baixar_vendas)
        except LookupError as e:
            raise HTTPException(status_code=404, detail=str(e))
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        except PermissionError as e:
            raise HTTPException(status_code=409, detail=str(e))
        auditoria.registrar(cur, ctx.id_usuario, "produto", body.id_principal,
                            "vincular_grupo", depois=r)
    return {**r, "message": f"{len(r['juntados'])} cadastro(s) juntado(s) num só."}


@router.get("/{id_produto}/codigos/desvinculo/previa")
def previa_do_desvinculo(id_produto: int, sistema: str = Query(max_length=20),
                         codigo: str = Query(max_length=60),
                         id_fornecedor: int | None = None,
                         ctx: Contexto = Depends(requer_permissao("cadastros.produtos"))) -> dict:
    """O que desvincular este código faria — sem fazer."""
    with get_cursor() as cur:
        try:
            return produtos_vinculo.previa_do_desvinculo(cur, id_produto, sistema, codigo,
                                                         id_fornecedor)
        except LookupError as e:
            raise HTTPException(status_code=404, detail=str(e))


@router.post("/{id_produto}/codigos/desvincular")
def desvincular_codigo(id_produto: int, body: DesvincularCodigoRequest,
                       ctx: Contexto = Depends(requer_permissao("cadastros.produtos"))) -> dict:
    """Tira um código de fora deste produto — ver o service.

    ⚠️ **Vale daqui para a frente.** O que já entrou no estoque por aquele código
    fica onde está: o razão é append-only, e a fusão não guarda de qual cadastro
    veio cada linha que ela moveu.
    """
    with get_cursor() as cur:
        try:
            r = produtos_vinculo.desvincular_codigo(
                cur, id_produto, body.sistema, body.codigo, body.id_fornecedor,
                ctx.id_usuario, body.devolver)
        except LookupError as e:
            raise HTTPException(status_code=404, detail=str(e))
        auditoria.registrar(cur, ctx.id_usuario, "produto", id_produto, "desvincular_codigo",
                            antes={"sistema": r["sistema"], "codigo": r["codigo"]},
                            depois={"devolvido_para": r["devolvido_para"]})
    return r


@router.get("/{id_produto}/codigos/mudanca/previa")
def previa_da_mudanca(id_produto: int, id_destino: int,
                      ctx: Contexto = Depends(requer_permissao("cadastros.produtos"))) -> dict:
    """O que mover os códigos deste produto para `id_destino` faria — sem fazer."""
    with get_cursor() as cur:
        try:
            return produtos_vinculo.previa_da_mudanca(cur, id_produto, id_destino)
        except LookupError as e:
            raise HTTPException(status_code=404, detail=str(e))


@router.post("/{id_produto}/codigos/mover")
def mover_codigos(id_produto: int, body: MoverCodigosRequest,
                  ctx: Contexto = Depends(requer_permissao("cadastros.produtos"))) -> dict:
    """Move códigos deste produto para outro — o caminho quando a fusão recusa
    porque os dois têm movimento no razão (o caso CATCHUP × KETCHUP, 10/11/2026).

    ⚠️ **Vale daqui para a frente**, como o desvincular: o que já entrou no estoque
    fica onde está. Só item de nota ainda não lançada muda de dono junto.
    """
    with get_cursor() as cur:
        try:
            r = produtos_vinculo.mover_codigos(
                cur, id_produto, body.id_destino,
                [c.model_dump() for c in body.codigos], ctx.id_usuario)
        except LookupError as e:
            raise HTTPException(status_code=404, detail=str(e))
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        auditoria.registrar(cur, ctx.id_usuario, "produto", id_produto, "mover_codigos",
                            antes={"id_produto": id_produto},
                            depois={"id_destino": body.id_destino, "movidos": r["movidos"],
                                    "notas_recalculadas": r["notas_recalculadas"]})
    return r


@router.put("/{id_produto}/codigos/conversao")
def conversao_do_codigo(id_produto: int, body: ConversaoDoCodigoRequest,
                        ctx: Contexto = Depends(requer_permissao("cadastros.produtos"))) -> dict:
    """Diz quantas unidades de estoque vêm em uma unidade daquele código de fora.

    🔑 **O caso do AÇÚCAR DE CONFEITEIRO.** O fornecedor manda o pacote de 1 kg
    e o de 500 g como produtos DIFERENTES, com códigos diferentes — e aqui os
    dois são o mesmo produto. Feita a fusão, o código do de 500 g vira apelido
    do sobrevivente, e a nota dele passava a entrar como **1 kg por unidade**: o
    estoque dobrava sem nada denunciando, e a diferença só apareceria na
    primeira contagem, como "ajuste de inventário".

    ⚠️ **Isto NÃO recalcula nota já lançada.** O razão é append-only, e as
    entradas antigas ficaram com a quantidade que se acreditava na época. A
    conversão vale da próxima nota em diante; corrigir o passado é estorno, à
    mão, por quem sabe o que aconteceu.

    ⚠️ **Marca `fator_confirmado`**, e é isso que faz o 1 valer: a coluna nasce
    com 1 e a cascata ignora esse 1 de propósito (senão o vínculo criado pelo
    lançamento encobriria o `fator_compra` do produto). Digitado por gente, 1 é
    uma afirmação.
    """
    with get_cursor() as cur:
        cur.execute(
            """UPDATE codigos_externos
                  SET fator = %s, fator_confirmado = true,
                      confirmado_por = %s, confirmado_em = now()
                WHERE sistema = %s AND codigo = %s AND id_produto = %s
              RETURNING codigo""",
            (body.fator, ctx.id_usuario, body.sistema.upper(), body.codigo, id_produto),
        )
        if not cur.fetchone():
            # ⚠️ Só os códigos DESTE produto: mandar o de outro repontaria a
            # conversão para o lugar errado, e o `id_produto` no WHERE é o que
            # impede isso.
            raise HTTPException(status_code=404,
                                detail="Este código não aponta para este produto.")
        auditoria.registrar(cur, ctx.id_usuario, "produto", id_produto, "conversao_codigo",
                            depois={"sistema": body.sistema, "codigo": body.codigo,
                                    "fator": body.fator})
    return {"message": (f"1 {body.codigo} passa a entrar como {body.fator:g} "
                        "unidade(s) de estoque. Vale da próxima nota em diante.")}


@router.put("/{id_produto}/codigos/descricao")
def descricao_do_codigo(id_produto: int, body: DescricaoDoCodigoRequest,
                        ctx: Contexto = Depends(requer_permissao("cadastros.produtos"))) -> dict:
    """Corrige o texto que diz o que um código de fora é (o "O que é lá" de Vinculados).

    🔑 **O caso do PÃO BOTANE** (23/10/2026, relatado pelo dono): o recebimento no
    Omie veio associado a "COSTELA PONTA DESOSSADA KG", o vínculo ao pão estava
    certo e o rótulo, errado — e não havia como trocá-lo.
    ⚠️ **Só o texto.** Não mexe em produto, fator nem cascata: a conciliação casa
    pelo código, nunca pela descrição. ⚠️ Vincular de novo o mesmo código a partir
    de uma nota regrava a descrição com a daquela nota.
    """
    with get_cursor() as cur:
        cur.execute(
            """SELECT descricao_externa FROM codigos_externos
                WHERE sistema = %s AND codigo = %s AND id_produto = %s
                  AND coalesce(id_fornecedor, 0) = coalesce(%s, 0)""",
            (body.sistema.upper(), body.codigo, id_produto, body.id_fornecedor),
        )
        linha = cur.fetchone()
        if not linha:
            # ⚠️ O `id_produto` no WHERE impede renomear o código de outro produto.
            raise HTTPException(status_code=404,
                                detail="Este código não aponta para este produto.")
        descricao = body.descricao.strip()
        cur.execute(
            """UPDATE codigos_externos SET descricao_externa = %s
                WHERE sistema = %s AND codigo = %s AND id_produto = %s
                  AND coalesce(id_fornecedor, 0) = coalesce(%s, 0)""",
            (descricao, body.sistema.upper(), body.codigo, id_produto, body.id_fornecedor),
        )
        auditoria.registrar(cur, ctx.id_usuario, "produto", id_produto, "descricao_codigo",
                            antes={"codigo": body.codigo,
                                   "descricao": linha["descricao_externa"]},
                            depois={"codigo": body.codigo, "descricao": descricao})
    return {"message": f"O código {body.codigo} passa a se chamar “{descricao}”."}


@router.get("/{id_produto}/custo")
def custo_do_produto(id_produto: int,
                     ctx: Contexto = Depends(requer_permissao("estoque.saldos"))) -> dict:
    """Quanto este produto custa hoje, e o que mudou isso.

    🔑 **O número não tinha onde ser consultado** (pedido do dono, 03/09/2026).
    Ele já alimentava ficha, CMV teórico e margem, mas nenhuma tela o mostrava:
    para saber quanto custava um insumo era preciso abrir uma ficha que o
    usasse. E a "Memória de cálculo" só sabe explicar o custo MÉDIO, que nasce
    de movimento — numa casa que importou o catálogo e ainda não lançou nota ela
    sai vazia, enquanto o custo de referência responde pela cascata sem aparecer
    em lugar nenhum.

    ⚠️ **Pede `estoque.saldos`, a mesma chave da memória de cálculo.** Custo é
    dado de estoque e não passa a ser de cadastro por estar na tela do produto —
    é a regra que já vale para o botão de memória ao lado.

    ⚠️ **A cascata é a MESMA que a ficha usa** (`custo_do_insumo`). Uma segunda
    conta aqui faria a tela do produto e a ficha discordarem sobre o custo do
    mesmo insumo, e ninguém saberia qual das duas acreditar.
    """
    with get_cursor() as cur:
        cur.execute("SELECT 1 FROM produtos WHERE id = %s", (id_produto,))
        if not cur.fetchone():
            raise HTTPException(status_code=404, detail="Produto não encontrado")
        return motor_custos.historico(cur, id_produto, unidade_atual(cur, ctx))


@router.put("/{id_produto}/custo-informado")
def informar_custo(id_produto: int, body: CustoInformadoRequest,
                   ctx: Contexto = Depends(requer_permissao("estoque.custo"))) -> dict:
    """Grava o custo que alguém DIGITOU para este produto.

    🔑 **O produto que tem custo e não tem estoque não tinha onde dizer quanto
    custa** (pedido do dono, 08/10/2026: a Água, que é encanada — não entra por
    nota, não tem fornecedor, e precisa custar na ficha). O número vai para o
    custo de REFERÊNCIA, com a origem `MANUAL`: é o último degrau da cascata e só
    responde quando não há médio no razão nem preço de fornecedor.

    ⚠️ **Não é ajuste de custo médio.** Nada entra no razão e nenhum saldo muda —
    quem tem estoque e quer corrigir o médio usa Ajustes. Para esse produto o
    número fica guardado e não responde, e a resposta diz (`responde`).
    ⚠️ `estoque.custo`, a mesma chave de quem ajusta custo: é dinheiro mudando
    sem mercadoria se mover.
    """
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        custo_referencia.corrigir(
            cur, [{"id_produto": id_produto, "custo": body.custo}], ctx.id_usuario,
            id_unidade, origem=custo_referencia.ORIGEM_MANUAL)
        _valor, origem = motor_custos.custo_do_insumo(cur, id_produto, id_unidade)
    return {
        "custo": body.custo,
        # Outro degrau na frente (médio ou fornecedor): o número está guardado,
        # mas não é ele que a ficha vai usar agora.
        "responde": origem == "referencia",
        "message": ("Custo informado"
                    if origem == "referencia"
                    else "Custo guardado — hoje quem responde é "
                         + ("o custo médio do estoque" if origem == "custo_medio"
                            else "o preço do fornecedor")),
    }


@router.get("/{id_produto}/openfoodfacts")
def sugestoes_openfoodfacts(
        id_produto: int,
        ctx: Contexto = Depends(requer_permissao("cadastros.produtos"))) -> dict:
    """O que o Open Food Facts sabe do código de barras deste produto.

    🔑 **Sugere, não escreve** (08/09/2026, pedido do dono). Quem aplica é a
    pessoa, campo a campo, olhando o produto — a mesma regra do "Vincular" ao
    lado, e pela mesma razão: não existe detector honesto.

    ⚠️ **A razão de não aplicar sozinho tem nome.** Na base real, o produto
    `CAIXA 30X30X14 1KG BR` (código `0000000027083`) casa no OFF com "Made
    Without Wheat Blueberry Muffins": o código é interno, preenchido com zeros,
    e por acaso bate com um registro de lá. Aplicado automaticamente, este
    recurso renomearia uma caixa de papelão.

    ⚠️ **O código é recusado ANTES da chamada** quando não é um GTIN de verdade,
    e a resposta diz por quê — "não achamos" e "isto não é código global" são
    coisas diferentes, e a segunda é sobre o cadastro daqui.

    ⚠️ **Nunca levanta por falha do OFF.** A tela do produto funciona sem esta
    consulta; derrubá-la porque um serviço de fora não respondeu seria trocar um
    enfeite por um cadastro inacessível.
    """
    with get_cursor() as cur:
        cur.execute("SELECT codigo_barras FROM produtos WHERE id = %s", (id_produto,))
        linha = cur.fetchone()
        if not linha:
            raise HTTPException(status_code=404, detail="Produto não encontrado.")
    r = openfoodfacts.consultar(linha["codigo_barras"])
    return {"codigo_barras": linha["codigo_barras"], **r}


@router.get("/{id_produto}/vincular/previa")
def previa_do_vinculo(id_produto: int, id_sai: int,
                      ctx: Contexto = Depends(requer_permissao("cadastros.produtos"))) -> dict:
    """O que a fusão faria — antes de mandar fazer.

    ⚠️ Existe porque fusão não tem desfazer. Quem confirma precisa ver com que
    nome o produto vai ficar, quais campos serão completados, quantos itens de
    venda mudam de dono, e — quando não dá — o que exatamente trava.
    """
    with get_cursor() as cur:
        try:
            return produtos_vinculo.previa(cur, id_produto, id_sai)
        except LookupError as e:
            raise HTTPException(status_code=404, detail=str(e))
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))


@router.post("/{id_produto}/vincular")
def vincular(id_produto: int, body: VincularRequest,
             ctx: Contexto = Depends(requer_permissao("cadastros.produtos"))) -> dict:
    """Diz que dois cadastros são o mesmo produto. `id_produto` é o que FICA.

    ⚠️ **Nada aqui adivinha.** Quem reconhece o produto é quem está olhando a
    tela; o sistema guarda o que ela disse. A descrição longa fica com o nome do
    lado do Omie e a curta com o do PDV, os códigos das duas integrações migram
    para o mesmo cadastro, e o que sai é **inativado** — nunca apagado, porque a
    auditoria e o histórico continuam apontando para ele.
    """
    with get_cursor() as cur:
        try:
            r = produtos_vinculo.fundir(cur, id_produto, body.id_sai, ctx.id_usuario,
                                        body.baixar_vendas)
        except LookupError as e:
            raise HTTPException(status_code=404, detail=str(e))
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        except PermissionError as e:
            raise HTTPException(status_code=409, detail=str(e))
        auditoria.registrar(cur, ctx.id_usuario, "produto", id_produto, "vincular",
                            depois={k: v for k, v in r.items() if k != "message"})
    return r


def _sem_zeros(v) -> str:
    """3.0000 não é uma quantidade que alguém escreve — 3 é."""
    return f"{Decimal(str(v)).normalize():f}"


def _locais_do_produto(cur, id_produto: int, id_unidade: int,
                       ve_custo: bool = True) -> list[dict]:
    """As prateleiras onde este produto mora nesta loja, com o que há em cada uma.

    Escrito UMA vez porque responde em dois lugares — no cadastro inteiro e no
    cartão que se recarrega depois de acrescentar ou tirar um local. Duas
    consultas divergiriam no primeiro campo novo.

    🔑 **`ve_custo` decide se o DINHEIRO vai junto.** As prateleiras respondem
    "onde está o produto", que é pergunta de cadastro; `custo_medio` e `valor`
    respondem "quanto vale", que é pergunta de estoque e pede `estoque.saldos`
    — a mesma chave que a tela de Saldos exige para mostrar esses dois números.
    Sem o corte, qualquer pessoa logada lia o custo médio por prateleira pelo
    cadastro do produto, que é a porta de trás da mesma informação.
    ⚠️ A QUANTIDADE fica: ela é o que faz o cartão servir para quem organiza a
    casa, e não é dinheiro.
    """
    cur.execute(
        """SELECT s.id_local, l.nome AS local, l.principal, se.nome AS setor,
                  s.quantidade, s.custo_medio,
                  round(s.quantidade * s.custo_medio, 2) AS valor, s.atualizado_em
             FROM estoque_saldos s
             JOIN locais_estoque l ON l.id = s.id_local
             LEFT JOIN setores se ON se.id = l.id_setor
            WHERE s.id_produto = %s AND s.id_unidade = %s
            ORDER BY l.principal DESC, lower(l.nome)""",
        (id_produto, id_unidade),
    )
    linhas = [dict(r) for r in cur.fetchall()]
    if not ve_custo:
        for linha in linhas:
            linha["custo_medio"] = None
            linha["valor"] = None
    return linhas


@router.get("/{id_produto}/locais", response_model=list[LocalDoProduto])
def listar_locais(id_produto: int, ctx: Contexto = Depends(contexto_atual)) -> list[dict]:
    """Onde este produto fica, com o saldo e — para quem pode — o custo de AGORA."""
    with get_cursor() as cur:
        return _locais_do_produto(cur, id_produto, unidade_atual(cur, ctx),
                                  ve_custo=ctx.pode("estoque.saldos"))


@router.post("/{id_produto}/locais", status_code=201)
def acrescentar_local(id_produto: int, body: LocalDoProdutoRequest, resposta: Response,
                      ctx: Contexto = Depends(requer_permissao("cadastros.produtos"))) -> dict:
    """Diz que este produto também mora nesta prateleira.

    🔑 **Sem tabela nova: cria a linha de saldo com quantidade ZERO.**
    `estoque_saldos` já é a relação (loja, local, produto) — e uma linha zerada
    diz exatamente "mora aqui, vazio no momento". Uma segunda tabela para dizer
    a mesma coisa daria duas versões da mesma verdade, e elas divergiriam no
    primeiro movimento.

    ⚠️ **Serve para preparar a casa ANTES de operar.** Até aqui o vínculo só
    nascia na primeira transferência, então não havia como deixar o cadastro
    pronto — e o local só aparecia na contagem depois de já ter mercadoria.
    Declarado, ele entra no inventário desde a primeira contagem, que é onde a
    diferença precisa aparecer.

    ⚠️ Não mexe em saldo nem no razão: nada é lançado.
    """
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        cur.execute("SELECT 1 FROM produtos WHERE id = %s", (id_produto,))
        if not cur.fetchone():
            raise HTTPException(status_code=404, detail="Produto não encontrado")
        cur.execute(
            "SELECT nome FROM locais_estoque WHERE id = %s AND id_unidade = %s AND ativo",
            (body.id_local, id_unidade))
        local = cur.fetchone()
        if not local:
            raise HTTPException(status_code=400,
                                detail="Local não encontrado nesta loja, ou inativo.")
        # 🔑 **A prateleira nova NASCE sabendo o custo** quando ele é da loja
        # (migração 064). Criar a linha zerada fazia o cadastro mostrar o produto
        # valendo R$ 0,00 naquele local — que é exatamente o "tem custo em um
        # local e nos outros não" que o dono relatou, e agora aconteceria no
        # gesto de preparar a casa. A quantidade continua zero e nada entra no
        # razão: não há mercadoria nem valor, só o custo que a loja já conhece.
        cur.execute(
            """INSERT INTO estoque_saldos (id_unidade, id_local, id_produto, custo_medio)
               VALUES (%s, %s, %s,
                       CASE WHEN coalesce((SELECT custo_por_local FROM parametros
                                            WHERE id_unidade = %s), false)
                            THEN 0
                            ELSE coalesce((
                                SELECT round(sum(s.quantidade * s.custo_medio)
                                             / sum(s.quantidade), 6)
                                  FROM estoque_saldos s
                                 WHERE s.id_unidade = %s AND s.id_produto = %s
                                   AND s.quantidade > 0 AND s.custo_medio > 0), 0)
                       END)
               ON CONFLICT DO NOTHING""",
            (id_unidade, body.id_local, id_produto, id_unidade, id_unidade, id_produto))
        criou = cur.rowcount
        if criou:
            auditoria.registrar(cur, ctx.id_usuario, "produto", id_produto,
                                "local_acrescentar", depois={"local": local["nome"]},
                                id_unidade=id_unidade)
    # ⚠️ Repetir não cria nada, e dizer 201 ali afirmaria que criou. O 200 é a
    # resposta honesta de "já estava assim" — e a frase diz qual dos dois foi.
    if not criou:
        resposta.status_code = 200
    return {"message": (f"{local['nome']} passa a ser um local deste produto."
                        if criou else f"{local['nome']} já era um local deste produto.")}


@router.delete("/{id_produto}/locais/{id_local}")
def tirar_local(id_produto: int, id_local: int,
                ctx: Contexto = Depends(requer_permissao("cadastros.produtos"))) -> dict:
    """Tira a prateleira do produto — só quando ela está VAZIA.

    ⚠️ **Com saldo, é recusado com frase.** Apagar a linha de `estoque_saldos`
    de um produto que tem mercadoria ali faria o estoque sumir da vista sem um
    movimento no razão explicando — e o razão é a única memória do custo. Quem
    quer esvaziar a prateleira transfere ou lança a saída; aí a linha fica em
    zero e pode sair.
    """
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        cur.execute(
            """SELECT s.quantidade, l.nome FROM estoque_saldos s
                 JOIN locais_estoque l ON l.id = s.id_local
                WHERE s.id_produto = %s AND s.id_local = %s AND s.id_unidade = %s""",
            (id_produto, id_local, id_unidade))
        linha = cur.fetchone()
        if not linha:
            raise HTTPException(status_code=404,
                                detail="Este produto não está neste local.")
        if float(linha["quantidade"]) != 0:
            raise HTTPException(
                status_code=409,
                detail=(f"{linha['nome']} tem {_sem_zeros(linha['quantidade'])} em estoque. "
                        "Transfira ou lance a saída antes de tirar o local — apagar aqui "
                        "faria o saldo sumir sem um movimento explicando."))
        cur.execute(
            """DELETE FROM estoque_saldos
                WHERE id_produto = %s AND id_local = %s AND id_unidade = %s""",
            (id_produto, id_local, id_unidade))
        auditoria.registrar(cur, ctx.id_usuario, "produto", id_produto, "local_tirar",
                            antes={"local": linha["nome"]}, id_unidade=id_unidade)
    return {"message": f"{linha['nome']} deixou de ser um local deste produto."}


@router.get("/{id_produto}", response_model=ProdutoResponse)
def obter(id_produto: int, ctx: Contexto = Depends(contexto_atual)) -> dict:
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        cur.execute(
            """SELECT p.*, c.nome AS categoria, pc.nome AS pdv_categoria, pt.nome AS perfil_tributario, s.nome AS setor, l.nome AS local_padrao,
                      sp.nome AS setor_producao,
                      -- Quem absorveu este cadastro, com nome e código: uma tela que
                      -- diz "foi fundido" sem dizer EM QUE manda procurar.
                      f.nome AS fundido_em_nome, f.codigo AS fundido_em_codigo
                 FROM produtos p
                 LEFT JOIN categorias c ON c.id = p.id_categoria
                 LEFT JOIN pdv_categorias pc ON pc.id = p.id_pdv_categoria
                 LEFT JOIN perfis_tributarios pt ON pt.id = p.id_perfil_tributario
                 LEFT JOIN setores s ON s.id = p.id_setor
                 LEFT JOIN setores sp ON sp.id = p.id_setor_producao
                 LEFT JOIN locais_estoque l ON l.id = p.id_local_padrao
                 LEFT JOIN produtos f ON f.id = p.fundido_em
                WHERE p.id = %s""",
            (id_produto,),
        )
        p = cur.fetchone()
        if not p:
            raise HTTPException(status_code=404, detail="Produto não encontrado")
        produto = dict(p)

        # 🔑 **O custo de referência NÃO sai para quem não pode ver custo.**
        # `SELECT p.*` é cômodo e foi por onde ele vazou: `GET /produtos/{id}`
        # devolvia `custo_referencia` a QUALQUER pessoa logada, enquanto
        # `GET /produtos/{id}/custo` respondia 403 à mesma pessoa por não ter
        # `estoque.saldos`. Medido com um usuário cuja única permissão era
        # `producao.agenda`: R$ 2,759514 de um lado, 403 do outro — a mesma
        # informação com duas respostas, e a de trás era a que abria.
        # ⚠️ **A chave é a mesma do `/custo`**, de propósito: custo é dado de
        # ESTOQUE e não vira dado de cadastro por estar nesta tela. Duas chaves
        # para o mesmo número seriam duas políticas para a mesma coisa.
        # ⚠️ Some do corpo em vez de virar 403: o resto do cadastro é legítimo
        # para quem edita produto sem ver dinheiro, e negar a tela inteira por
        # causa de três campos tiraria trabalho de quem tem direito a ele. É a
        # mesma escolha do custo do KIT logo abaixo.
        if not ctx.pode("estoque.saldos"):
            for campo in ("custo_referencia", "custo_referencia_em",
                          "custo_referencia_origem"):
                produto[campo] = None

        # 🔑 Os DOIS lado a lado: o da casa e o desta loja. A tela precisa
        # dizer de quem é o número que está mostrando — "R$ 12,00" sem dono não
        # responde se a filial cobra isso ou se herdou da matriz.
        cur.execute(
            """SELECT id_unidade, preco_venda, vigente_de FROM produto_precos
                WHERE id_produto = %(p)s AND vigente_ate IS NULL
                  AND (id_unidade = %(u)s OR id_unidade IS NULL)""",
            {"p": id_produto, "u": id_unidade},
        )
        # ⚠️ Não chamar de `precos`: o módulo `services.precos` está importado
        # neste arquivo, e a variável local o sombrearia dentro da função.
        vigentes = {r["id_unidade"]: r for r in cur.fetchall()}
        da_casa, da_loja = vigentes.get(None), vigentes.get(id_unidade)
        vale = da_loja or da_casa
        produto["preco_venda"] = vale["preco_venda"] if vale else None
        produto["preco_desde"] = vale["vigente_de"] if vale else None
        produto["preco_casa"] = da_casa["preco_venda"] if da_casa else None
        produto["preco_loja"] = da_loja["preco_venda"] if da_loja else None

        # 🔑 **Todos os códigos de fora que apontam para este produto.** As
        # colunas `codigo_omie` e `codigo_pdv` guardam UM cada; estes são os
        # outros — e eles são a resposta para o caso do ABACATE, que o catálogo
        # do Omie cria uma vez por fornecedor. Sem ver a lista, não há como
        # saber que aquele cadastro já responde por cinco códigos de lá.
        # ⚠️ Com o nome do fornecedor junto quando existe: "código 8821" não
        # diz nada; "8821 — Hortifruti Silva" diz de quem é.
        cur.execute(
            # 🔑 **`descricao_recente`: o que a NOTA mais nova chamou este código**
            # (23/10/2026, relatado pelo dono: o PÃO BOTANE aparecia em Vinculados
            # como "COSTELA PONTA DESOSSADA KG"). A descrição do vínculo é a da nota
            # em que alguém vinculou, e congela ali; quando o Omie associa o
            # recebimento ao produto errado, o rótulo errado fica preso no cadastro.
            # Ao lado dele, a tela mostra o que as notas dizem hoje — e a descrição
            # se corrige à mão (`PUT /codigos/descricao`).
            # ⚠️ Só para OMIE com fornecedor: é o par (código, fornecedor) que
            # identifica o item de nota; código de PDV e apelido de fusão não vêm de nota.
            """SELECT c.sistema, c.codigo, c.descricao_externa, c.fator,
                      c.fator_confirmado, c.id_fornecedor,
                      c.origem_vinculo, c.confirmado_em,
                      f.nome AS fornecedor, u.nome AS confirmado_por,
                      r.descricao AS descricao_recente, r.data AS descricao_recente_em
                 FROM codigos_externos c
                 LEFT JOIN fornecedores f ON f.id = c.id_fornecedor
                 LEFT JOIN usuarios u ON u.id = c.confirmado_por
                 LEFT JOIN LATERAL (
                       SELECT ni.descricao_fornecedor AS descricao, n.data_emissao AS data
                         FROM nota_itens ni JOIN notas_entrada n ON n.id = ni.id_nota
                        WHERE c.sistema = 'OMIE' AND c.id_fornecedor IS NOT NULL
                          AND n.id_fornecedor = c.id_fornecedor
                          AND ni.codigo_fornecedor = c.codigo
                          AND n.status <> 'CANCELADA'
                        ORDER BY n.data_emissao DESC NULLS LAST, ni.id DESC
                        LIMIT 1) r ON true
                WHERE c.id_produto = %s
                ORDER BY c.sistema, c.codigo""",
            (id_produto,),
        )
        produto["codigos_externos"] = [dict(r) for r in cur.fetchall()]
        # ⚠️ Continua saindo separado porque a tela do PDV o usa para dizer
        # quantos códigos de cardápio o produto tem — derivado da lista acima,
        # nunca de uma segunda consulta que possa divergir dela.
        produto["apelidos_pdv"] = [c["codigo"] for c in produto["codigos_externos"]
                                   if c["sistema"] == "PDV_LEGAL"]

        # 🔑 **Onde este produto fica, e o que há em cada prateleira AGORA.**
        # Antes o cadastro só tinha o local PADRÃO, e os demais só passavam a
        # existir quando alguém fazia a primeira transferência — então não havia
        # como preparar a casa antes de operar, nem como ver de relance que o
        # açúcar está no central e em três cantos.
        # ⚠️ Sai da loja ATUAL: prateleira é da loja, e somar as duas aqui
        # mostraria dois "Estoque" sem dizer de quem é cada um.
        produto["locais"] = _locais_do_produto(
            cur, id_produto, id_unidade, ve_custo=ctx.pode("estoque.saldos"))

        cur.execute(
            """SELECT pf.id_fornecedor, f.nome AS fornecedor, pf.codigo_no_fornecedor,
                      pf.embalagem, pf.fator, pf.ultimo_preco, pf.ultima_compra, pf.preferencial
                 FROM produto_fornecedor pf
                 JOIN fornecedores f ON f.id = pf.id_fornecedor
                WHERE pf.id_produto = %s
                ORDER BY pf.preferencial DESC, lower(f.nome)""",
            (id_produto,),
        )
        produto["fornecedores"] = [dict(r) for r in cur.fetchall()]
    return produto


@router.post("", status_code=201)
def criar(body: ProdutoCreate,
          ctx: Contexto = Depends(requer_permissao("cadastros.produtos"))) -> dict:
    dados = body.model_dump()
    fornecedores = dados.pop("fornecedores", [])
    preco = dados.pop("preco_venda", None)
    _valida_basico(dados)

    with get_cursor() as cur:
        codigo = (dados.get("codigo") or "").strip() or _proximo_codigo(cur)
        cur.execute("SELECT nome FROM produtos WHERE lower(codigo) = lower(%s)", (codigo,))
        existente = cur.fetchone()
        if existente:
            raise HTTPException(
                status_code=409, detail=f"O código {codigo} já é de {existente['nome']}"
            )
        _recusar_codigo_de_outro(cur, dados)
        dados["codigo"] = codigo
        dados["criado_por"] = ctx.id_usuario
        dados["nome"] = dados["nome"].strip()

        colunas = ", ".join(dados)
        marcas = ", ".join(["%s"] * len(dados))
        cur.execute(
            f"INSERT INTO produtos ({colunas}) VALUES ({marcas}) RETURNING id",
            list(dados.values()),
        )
        novo = cur.fetchone()["id"]
        _gravar_preco(cur, novo, preco, ctx.id_usuario)
        _gravar_fornecedores(cur, novo, body.fornecedores)
        auditoria.registrar(cur, ctx.id_usuario, "produto", novo, "criar",
                            depois={"codigo": codigo, "nome": dados["nome"], "tipo": dados["tipo"]})
    return {"id": novo, "codigo": codigo, "message": "Produto criado"}


@router.put("/{id_produto}/preco-loja")
def preco_da_loja(id_produto: int, body: PrecoDaLoja,
                  ctx: Contexto = Depends(requer_permissao("cadastros.produtos"))) -> dict:
    """Define — ou apaga — o preço DESTA loja para este produto.

    🔑 **O preço da loja manda; sem ele, vale o da casa.** É a mesma forma da
    reserva do custo: o específico primeiro, o geral depois. E é o que permite a
    filial cobrar diferente sem obrigar a recadastrar centenas de pratos que
    custam o mesmo nos dois lugares.

    ⚠️ **Apagar não é zerar.** Mandar nulo fecha a linha da loja e o produto
    volta a valer o preço da casa; mandar zero seria dizer que ali ele é de
    graça. São coisas diferentes, e o histórico guarda as duas.
    """
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        cur.execute("SELECT nome FROM produtos WHERE id = %s", (id_produto,))
        if not cur.fetchone():
            raise HTTPException(status_code=404, detail="Produto não encontrado")

        if body.preco_venda is None:
            cur.execute(
                """UPDATE produto_precos SET vigente_ate = current_date
                    WHERE id_produto = %s AND id_unidade = %s AND vigente_ate IS NULL""",
                (id_produto, id_unidade),
            )
            mudou = bool(cur.rowcount)
            mensagem = ("Preço desta loja removido — vale o preço da casa."
                        if mudou else "Esta loja já usava o preço da casa.")
        else:
            mudou = precos.gravar(cur, id_produto, body.preco_venda, ctx.id_usuario,
                                  id_unidade)
            mensagem = "Preço desta loja salvo." if mudou else "O preço já era esse."

        if mudou:
            auditoria.registrar(cur, ctx.id_usuario, "produto", id_produto, "preco_da_loja",
                                depois={"preco_venda": body.preco_venda},
                                id_unidade=id_unidade)
    return {"message": mensagem}


@router.put("/{id_produto}")
def atualizar(id_produto: int, body: ProdutoUpdate,
              ctx: Contexto = Depends(requer_permissao("cadastros.produtos"))) -> dict:
    dados = body.model_dump(exclude_unset=True)
    fornecedores = dados.pop("fornecedores", None)
    preco = dados.pop("preco_venda", None)

    with get_cursor() as cur:
        cur.execute(
            # ⚠️ `um_estoque` entra aqui porque a validação o consulta: sem ele
            # no "antes", um PUT que só muda o preço pareceria estar deixando o
            # produto ativo sem unidade — e levava 400 sem ter mexido nisso.
            "SELECT codigo, nome, tipo, status, producao_propria, um_estoque, "
            "       um_compra, fator_compra, ativo, fundido_em "
            "  FROM produtos WHERE id = %s",
            (id_produto,),
        )
        antes = cur.fetchone()
        if not antes:
            raise HTTPException(status_code=404, detail="Produto não encontrado")

        # 🔑 16/12/2026 (pedido do dono): com o envio ao PDV desligado, os campos do PDV não mudam por aqui.
        aba_produto.travar(cur, unidade_atual(cur, ctx), id_produto, dados)
        # O tipo que vale na validação é o novo, se veio; senão o que já estava.
        _valida_basico({**dict(antes), **dados})
        # ⚠️ A validação acima trabalha numa CÓPIA: virar serviço tem de desligar o
        # estoque no que vai ser gravado.
        if dados.get("tipo") in TIPOS_SEM_ESTOQUE:
            dados["controla_estoque"] = False
        _recusar_codigo_de_outro(cur, dados, id_produto)

        if "codigo" in dados and dados["codigo"]:
            cur.execute(
                "SELECT nome FROM produtos WHERE lower(codigo) = lower(%s) AND id <> %s",
                (dados["codigo"], id_produto),
            )
            outro = cur.fetchone()
            if outro:
                raise HTTPException(status_code=409, detail=f"O código já é de {outro['nome']}")

        # 🔑 **Cadastro ABSORVIDO numa fusão não se reativa por acidente**
        # (13/09/2026, relato do dono: *"os produtos que foram vinculados e
        # desativados, acredito que eles não poderiam ser ativados novamente, ou
        # pelo menos um aviso"*). Ele foi desativado porque outro assumiu o lugar
        # dele: os códigos viraram apelido do sobrevivente, e é lá que as notas e o
        # PDV continuam caindo. Reativado, ele volta às buscas como um segundo
        # cadastro do mesmo produto — alguém o escolhe numa ficha, e a partir dali
        # a história daquele item mora em dois lugares.
        #
        # ⚠️ **É 409 com confirmação, não proibição.** Fusão errada acontece, e não
        # existe desfazer: proibir de vez deixaria o cadastro morto para sempre e
        # obrigaria a criar outro, que é exatamente o problema que a fusão veio
        # resolver. O `confirmar_reativacao` é a mesma forma do
        # `confirmar_troca_de_unidade`: quem chama por fora também tem de responder.
        if (dados.get("ativo") is True and not antes["ativo"] and antes["fundido_em"]
                and not dados.pop("confirmar_reativacao", False)):
            cur.execute("SELECT codigo, nome FROM produtos WHERE id = %s",
                        (antes["fundido_em"],))
            vivo = cur.fetchone() or {}
            raise HTTPException(
                status_code=409,
                detail=(f"Este cadastro foi absorvido por {vivo.get('codigo', '?')} — "
                        f"{vivo.get('nome', 'outro produto')} numa fusão, e por isso está "
                        f"desativado. Os códigos dele já respondem por aquele, então "
                        f"reativá-lo cria um segundo cadastro do mesmo produto: as notas "
                        f"continuam caindo no outro e este fica parado a zero. Confirme se "
                        f"é isso mesmo."),
            )
        dados.pop("confirmar_reativacao", None)

        # 🔑 **Trocar a unidade de estoque converte o que depende dela**
        # (08/09/2026, pedido do dono): custo de referencia, minimo, maximo e os
        # fatores de embalagem sao todos POR unidade de estoque. Sem isto, trocar
        # CX por UN divide ou multiplica por doze, calado, o custo de tudo que
        # usa o insumo -- e o erro so aparece no CMV do mes, longe da causa.
        #
        # ⚠️ **Nao dando para converter, RECUSA com a frase que diz o que fazer.**
        # Gravar a unidade nova deixando o custo velho seria o pior dos mundos:
        # o cadastro diria uma coisa e o numero, outra.
        # ⚠️ **`pop`, não `get`**: `fator_troca_unidade` é instrução da troca, não
        # campo do produto. Deixado em `dados`, ele cairia no filtro de
        # `_EDITAVEIS` — que o descartaria em silêncio — e ninguém saberia por
        # que a conversão usou outro número.
        fator_informado = dados.pop("fator_troca_unidade", None)
        plano = troca_de_unidade.avaliar(
            cur, id_produto,
            antes["um_estoque"],
            dados.get("um_estoque", antes["um_estoque"]),
            dados.get("um_compra", antes["um_compra"]),
            dados.get("fator_compra", antes["fator_compra"]),
            motor_custos._carregar_ums(cur),
            fator_informado,
        )
        if plano["muda"] and not plano["pode"]:
            raise HTTPException(status_code=400, detail=plano["motivo"])

        # ⚠️ **Custo que da um SALTO exige um sim explicito.** Nao e aviso de
        # tela: quem chama por outro caminho tambem tem de responder. Sem
        # `confirmar`, a recusa vem com os DOIS numeros, para a resposta ser
        # informada.
        # ⚠️ **Nos dois sentidos** (12/09/2026, pedido do dono): o custo que
        # multiplica por mil e o mesmo fator invertido visto do outro lado, e e
        # tao irreversivel quanto o que zera. A frase de cada caso mora no
        # service, junto da regra que decide perguntar.
        # ⚠️ **E a SUPOSIÇÃO entra na mesma porta** (15/09/2026): quando o fator
        # veio de supor que "1 UN" era o pacote que a pessoa acabou de informar,
        # o custo muda por uma inferência — e inferência sobre dinheiro que não
        # tem tela de edição pede o mesmo sim explícito que o salto.
        if ((plano.get("custo_salto") or plano.get("supondo"))
                and not dados.pop("confirmar_troca_de_unidade", False)):
            raise HTTPException(
                status_code=409, detail=troca_de_unidade.frase_do_salto(plano),
            )
        dados.pop("confirmar_troca_de_unidade", None)

        campos = {k: v for k, v in dados.items() if k in _EDITAVEIS}
        if campos:
            sets = ", ".join(f"{c} = %s" for c in campos)
            cur.execute(
                f"UPDATE produtos SET {sets} WHERE id = %s", [*campos.values(), id_produto]
            )
        # ⚠️ **Depois do UPDATE da unidade, e no MESMO cursor.** Meio caminho
        # aqui seria um custo dividido por doze num produto que continuou em CX.
        if plano["muda"] and plano["pode"]:
            troca_de_unidade.aplicar(cur, id_produto, plano, ctx.id_usuario)

        _gravar_preco(cur, id_produto, preco, ctx.id_usuario)
        if fornecedores is not None:
            _gravar_fornecedores(cur, id_produto, body.fornecedores or [])

        auditoria.registrar(cur, ctx.id_usuario, "produto", id_produto, "atualizar",
                            antes=dict(antes), depois=campos)
        # 🔑 O cardápio do site em EN/DE (103): mudou o que o cliente lê e o produto está num
        # catálogo → traduz. Só retraduz se o português mudou; nunca trava o salvar.
        if {"nome", "nome_catalogo", "informacao_adicional"} & set(campos):
            cur.execute("SELECT 1 FROM catalogo_itens WHERE id_produto = %s LIMIT 1", (id_produto,))
            if cur.fetchone():
                traducao.tentar(cur, "produto", id_produto)
    return {"message": "Produto atualizado"}


@router.get("/{id_produto}/unidades")
def unidades_de_compra(id_produto: int, ctx: Contexto = Depends(contexto_atual)) -> list[dict]:
    """Em que unidades este produto é comprado, e quantas de estoque vêm em cada.

    O saldo e o custo vivem numa unidade só — a de estoque. Isto aqui é a
    tabela de conversão: a mesma água vem em caixa de 12, fardo de 6 e palete
    de 480, e a nota chega em qualquer uma delas.
    """
    with get_cursor() as cur:
        cur.execute(
            """SELECT u.id, u.um, u.fator, u.padrao, u.observacao, m.nome AS unidade_nome
                 FROM produto_unidades u
                 LEFT JOIN unidades_medida m ON m.sigla = u.um
                WHERE u.id_produto = %s
                ORDER BY u.padrao DESC, u.fator""",
            (id_produto,),
        )
        return [dict(r) for r in cur.fetchall()]


@router.put("/{id_produto}/unidades")
def gravar_unidades(id_produto: int, body: UnidadesCompraRequest,
                    ctx: Contexto = Depends(requer_permissao("cadastros.produtos"))) -> dict:
    """Substitui a tabela de conversão inteira."""
    with get_cursor() as cur:
        cur.execute("SELECT nome, um_estoque FROM produtos WHERE id = %s", (id_produto,))
        produto = cur.fetchone()
        if not produto:
            raise HTTPException(status_code=404, detail="Produto não encontrado")

        vistas, padroes = set(), 0
        for u in body.itens:
            sigla = u.um.strip().upper()
            if sigla in vistas:
                raise HTTPException(
                    status_code=400,
                    detail=f"{sigla} aparece duas vezes — some numa linha só.",
                )
            vistas.add(sigla)
            padroes += 1 if u.padrao else 0
            cur.execute("SELECT sigla FROM unidades_medida WHERE upper(sigla) = %s", (sigla,))
            if not cur.fetchone():
                raise HTTPException(
                    status_code=400,
                    detail=f"{sigla} não é uma unidade cadastrada em Tabelas de apoio.",
                )
            # A unidade de estoque com fator diferente de 1 seria o produto
            # valendo outro tanto dele mesmo.
            if produto["um_estoque"] and sigla == produto["um_estoque"].upper() and u.fator != 1:
                raise HTTPException(
                    status_code=400,
                    detail=(f"{sigla} é a unidade de estoque: nela o fator é sempre 1."),
                )
        if padroes > 1:
            raise HTTPException(status_code=400, detail="Só uma unidade pode ser a padrão.")

        cur.execute("DELETE FROM produto_unidades WHERE id_produto = %s", (id_produto,))
        for u in body.itens:
            cur.execute(
                """INSERT INTO produto_unidades (id_produto, um, fator, padrao, observacao)
                   VALUES (%s, %s, %s, %s, %s)""",
                (id_produto, u.um.strip().upper(), u.fator, u.padrao, u.observacao),
            )

        # `um_compra`/`fator_compra` continuam existindo e sustentam o cálculo
        # quando a nota vem numa unidade que ninguém cadastrou: a padrão daqui
        # mantém os dois em dia.
        padrao = next((u for u in body.itens if u.padrao), None) or (
            body.itens[0] if body.itens else None)
        if padrao:
            cur.execute(
                "UPDATE produtos SET um_compra = %s, fator_compra = %s WHERE id = %s",
                (padrao.um.strip().upper(), padrao.fator, id_produto),
            )
        auditoria.registrar(cur, ctx.id_usuario, "produto", id_produto, "unidades_compra",
                            depois={"unidades": len(body.itens)})
    return {"itens": len(body.itens), "message": f"{len(body.itens)} unidade(s) de compra gravada(s)"}


@router.get("/{id_produto}/kit")
def obter_kit(id_produto: int, ctx: Contexto = Depends(contexto_atual)) -> dict:
    """A composição do combo e quanto ele custa hoje.

    O custo vem junto de propósito: montar a composição sem ver o custo sair é
    trabalhar às cegas — o combo existe para ter preço, e o preço depende disto.
    """
    with get_cursor() as cur:
        itens = kits.componentes(cur, id_produto)
        valor, origem, detalhe = kits.custo(cur, id_produto)
        # Dinheiro só para quem pode ver custo de ficha: a mesma chave que
        # esconde o custo da receita esconde o do combo.
        if not ctx.pode("fichas.custos"):
            return {"itens": itens, "custo": None, "origem": None, "detalhe": []}
    return {
        "itens": itens,
        "custo": float(valor) if valor is not None else None,
        "origem": origem,
        "detalhe": detalhe,
    }


@router.put("/{id_produto}/kit")
def gravar_kit(id_produto: int, body: KitRequest,
               ctx: Contexto = Depends(requer_permissao("cadastros.produtos"))) -> dict:
    with get_cursor() as cur:
        r = kits.gravar(cur, id_produto, [i.model_dump() for i in body.itens])
        valor, origem, _ = kits.custo(cur, id_produto)
        auditoria.registrar(cur, ctx.id_usuario, "produto", id_produto, "kit_composicao",
                            depois={"itens": r["itens"]})
    return r | {
        "custo": float(valor) if valor is not None else None,
        "origem": origem,
        "message": f"Composição gravada com {r['itens']} componente(s)",
    }


@router.post("/{id_produto}/revisar")
def revisar(id_produto: int,
            ctx: Contexto = Depends(requer_permissao("cadastros.produtos"))) -> dict:
    """Tira o produto de rascunho — o que libera ele para entrar no estoque."""
    with get_cursor() as cur:
        cur.execute(
            "SELECT um_estoque, fator_compra, status FROM produtos WHERE id = %s", (id_produto,)
        )
        p = cur.fetchone()
        if not p:
            raise HTTPException(status_code=404, detail="Produto não encontrado")
        if not p["um_estoque"] or not p["fator_compra"]:
            raise HTTPException(
                status_code=400,
                detail="Defina a unidade de estoque e o fator de conversão antes de ativar.",
            )
        cur.execute(
            """UPDATE produtos SET status = 'ATIVO', revisado_em = now(), revisado_por = %s
                WHERE id = %s""",
            (ctx.id_usuario, id_produto),
        )
        auditoria.registrar(cur, ctx.id_usuario, "produto", id_produto, "revisar",
                            antes={"status": p["status"]}, depois={"status": "ATIVO"})
    return {"message": "Produto revisado e ativo"}


@router.post("/{id_produto}/reativar")
def reativar(id_produto: int,
             ctx: Contexto = Depends(requer_permissao("cadastros.produtos"))) -> dict:
    """Reativa o cadastro inativo escolhido numa busca (17/12/2026, pedido do dono: a ordem de compra, a
    transferência, a solicitação e o recebimento listam os inativos e perguntam "deseja ativar?").

    ⚠️ O cadastro absorvido numa fusão NÃO se reativa por aqui: os códigos dele já respondem pelo que ficou,
    e reativá-lo criaria um segundo cadastro do mesmo produto. A frase manda escolher o que ficou; o caminho
    com confirmação continua sendo o cadastro (`confirmar_reativacao`)."""
    with get_cursor() as cur:
        cur.execute("SELECT id, nome, ativo, fundido_em FROM produtos WHERE id = %s FOR UPDATE", (id_produto,))
        p = cur.fetchone()
        if not p:
            raise HTTPException(status_code=404, detail="Produto não encontrado")
        if p["ativo"]:
            return {"id": id_produto, "message": f"{p['nome']} já está ativo."}
        if p["fundido_em"]:
            cur.execute("SELECT codigo, nome FROM produtos WHERE id = %s", (p["fundido_em"],))
            vivo = cur.fetchone() or {}
            raise HTTPException(
                status_code=409,
                detail=(f"{p['nome']} foi juntado a {vivo.get('codigo', '?')} — {vivo.get('nome', 'outro produto')} "
                        "numa fusão. Escolha esse, que é o cadastro que ficou."))
        cur.execute("UPDATE produtos SET ativo = true WHERE id = %s", (id_produto,))
        auditoria.registrar(cur, ctx.id_usuario, "produto", id_produto, "reativar",
                            antes={"ativo": False}, depois={"ativo": True})
    return {"id": id_produto, "message": f"{p['nome']} reativado."}


@router.delete("/{id_produto}")
def desativar(id_produto: int,
              ctx: Contexto = Depends(requer_permissao("cadastros.produtos"))) -> dict:
    """Desativa. Produto com movimento no razão nunca pode sumir do histórico."""
    with get_cursor() as cur:
        cur.execute("UPDATE produtos SET ativo = false WHERE id = %s", (id_produto,))
        auditoria.registrar(cur, ctx.id_usuario, "produto", id_produto, "desativar")
    return {"message": "Produto desativado"}


# ---------------------------------------------------------------------------
# A foto do produto — a aba Catálogo
# ---------------------------------------------------------------------------
#
# 🔑 **Pedido do dono (22/09/2026):** *"no cadastro de produtos, quando
# utilizando Reservas, criar uma nova aba chamada Catálogo. Nesta aba teremos
# Foto e um campo para Informação Adicional."*
#
# ⚠️ **Rota própria, e não um campo do formulário.** O cadastro do produto é
# JSON e salva inteiro a cada correção; uma imagem dentro dele faria quem só
# arruma o preço carregar megabytes sem saber por quê. A informação adicional,
# essa sim, viaja no formulário — é texto.


def _produto_existe(cur, id_produto: int) -> dict:
    cur.execute("SELECT id, nome, foto_url, foto_nome FROM produtos WHERE id = %s",
                (id_produto,))
    achado = cur.fetchone()
    if not achado:
        raise HTTPException(status_code=404, detail="Produto não encontrado.")
    return dict(achado)


@router.post("/{id_produto}/foto")
async def enviar_foto(id_produto: int, arquivo: UploadFile = File(...),
                      ctx: Contexto = Depends(requer_permissao("cadastros.produtos"))
                      ) -> dict:
    """Guarda a foto do produto, substituindo a anterior.

    ⚠️ **Os bytes são lidos ANTES de pedir a conexão** — até 2 MB vindos pela
    rede com transação aberta prenderiam uma conexão do pool durante o envio
    inteiro. É a razão de `ler_enviada` ser separado de `gravar`.

    ⚠️ **Gravar o novo, apontar para ele e apagar o velho são UMA coisa só.** É
    a lição que a logo pagou: gravar numa transação e apagar noutra deixa, num
    erro no meio, o registro apontando para um arquivo que já não existe — o
    link quebra e nada explica.
    """
    conteudo, tipo, extensao = await arquivos.ler_enviada(arquivo)
    return _gravar_foto_do_produto(id_produto, conteudo, tipo, extensao, arquivo.filename, ctx)


def _gravar_foto_do_produto(id_produto: int, conteudo: bytes, tipo: str, extensao: str,
                            nome: str | None, ctx: Contexto, origem: str | None = None) -> dict:
    """A gravação da foto mora em `services.foto_do_produto` (04/12/2026): o lote usa a mesma."""
    return foto_do_produto.gravar(id_produto, conteudo, tipo, extensao, nome, ctx.id_usuario,
                                  origem=origem)


@router.put("/{id_produto}/foto-base64")
def enviar_foto_base64(id_produto: int, body: FotoDoProduto,
                       ctx: Contexto = Depends(requer_permissao("cadastros.produtos"))
                       ) -> dict:
    """A foto do produto pelo conector do Claude (MCP), que só fala JSON: base64 ou LINK.

    🔑 Pedido do dono (03/12/2026): cadastrar pelo conector as fotos e as informações do
    catálogo. Mesmas regras (tipo, 2 MB) e mesma gravação da foto pela tela.
    🔑 (04/12/2026) `imagem_url`: o servidor baixa (https; link do Google Drive vira o de
    download), confere e reduz para 1200 px. ⚠️ O nome é `foto-base64` por história — a
    ferramenta `enviar_foto_do_produto` aponta para cá e não muda de rota.
    """
    if bool(body.imagem_base64) == bool(body.imagem_url):
        raise HTTPException(status_code=400,
                            detail="Mande a foto em `imagem_url` (link) OU em `imagem_base64`, "
                                   "um dos dois.")
    if body.imagem_url:
        conteudo, tipo, extensao, _reduzida = fotos_por_link.imagem_do_link(body.imagem_url)
        nome = ((body.nome_arquivo or "").strip() or fotos_por_link.nome_do_link(body.imagem_url)
                or f"foto-produto-{id_produto}{extensao}")
        origem = "link"
    else:
        conteudo, tipo, extensao = arquivos.ler_base64(body.imagem_base64)
        nome = (body.nome_arquivo or "").strip() or f"foto-produto-{id_produto}{extensao}"
        origem = "base64"
    return _gravar_foto_do_produto(id_produto, conteudo, tipo, extensao, nome, ctx,
                                   origem=origem)


@router.delete("/{id_produto}/foto")
def remover_foto(id_produto: int,
                 ctx: Contexto = Depends(requer_permissao("cadastros.produtos"))
                 ) -> dict:
    """Tira a foto — o produto continua, sem imagem."""
    with get_cursor() as cur:
        antes = _produto_existe(cur, id_produto)
        antiga = antes.get("foto_url")
        cur.execute(
            """UPDATE produtos
                  SET foto_url = NULL, foto_nome = NULL, foto_bytes = NULL, foto_em = NULL
                WHERE id = %s""",
            (id_produto,),
        )
        if antiga:
            arquivos.remover(antiga, cur)
        auditoria.registrar(cur, ctx.id_usuario, "produto", id_produto, "remover_foto",
                            antes={"foto_nome": antes.get("foto_nome")})
        return {"foto_url": None, "message": "Foto removida"}
