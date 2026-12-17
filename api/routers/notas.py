"""Notas de entrada — as três portas e um caminho só.

    XML da NF-e ─┐
    digitação   ─┼─▶ nota_entrada ─▶ conciliação ─▶ rateio ─▶ ENTRADA_NF
    Omie        ─┘

A porta muda; o que acontece depois, não. Por isso este router cuida do **ciclo
da nota** (conferir, vincular, lançar, estornar) para as três origens, e o
router do Omie ficou só com o que é do Omie: credencial, sincronização e
catálogo.

A casa opera inteira sem integração nenhuma: o XML chega por e-mail do
fornecedor e a nota do açougue da esquina se digita em um minuto.
"""

import relogio
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile
from pydantic import BaseModel, Field

import auditoria
from database import get_cursor
from paginacao import pagina
from seguranca import Contexto, contexto_atual, requer_permissao, unidade_atual
from services import nfe_xml
from services.omie import importador
from services.omie import vinculo as vinculo_omie
from services import produtos_vinculo
from services import notas_lote
from services import estoque as motor_estoque

router = APIRouter(prefix="/notas", tags=["Notas de entrada"])


def _conferir_loja_da_nota(ctx: Contexto, id_nota: int) -> None:
    """A nota é de uma loja que esta pessoa enxerga? Se não, 404 — como se não existisse.

    🔑 **Achado na validação de 29/09/2026**: as rotas por número (ver, editar, lançar,
    estornar, descartar, itens) buscavam só pelo `id`. Quem trabalha só na filial abria e
    LANÇAVA nota da matriz trocando o número na URL — os números são sequenciais.
    ⚠️ 404, não 403: 403 confirmaria que a nota existe noutra loja.
    """
    with get_cursor() as cur:
        cur.execute("SELECT id_unidade FROM notas_entrada WHERE id = %s", (id_nota,))
        linha = cur.fetchone()
    if not linha or not ctx.ve_unidade(linha["id_unidade"]):
        raise HTTPException(status_code=404, detail="Nota não encontrada")


def _conferir_loja_do_item(ctx: Contexto, id_item: int) -> None:
    """O mesmo, chegando pelo ITEM: a loja é a da nota dele."""
    with get_cursor() as cur:
        cur.execute("""SELECT n.id_unidade FROM nota_itens i
                         JOIN notas_entrada n ON n.id = i.id_nota WHERE i.id = %s""", (id_item,))
        linha = cur.fetchone()
    if not linha or not ctx.ve_unidade(linha["id_unidade"]):
        raise HTTPException(status_code=404, detail="Item não encontrado")

# 8 MB cobre com folga a NF-e mais comprida que já vi (uns 900 itens).
LIMITE_XML = 8 * 1024 * 1024


class VincularRequest(BaseModel):
    id_produto: int
    fator: float | None = Field(default=None, gt=0)
    aprender: bool = True


class LancarRequest(BaseModel):
    id_local: int | None = None
    # 🔑 Dar entrada mesmo em produto INATIVO (pedido do dono, 06/11/2026). Sem a
    # marca o lançamento recusa e nomeia os inativos; com ela, entram.
    aceitar_inativos: bool = False
    # 🔑 233 (17/12/2026): lançar só o que já tem produto; o item sem produto fica na fila e
    # entra sozinho quando for vinculado.
    parcial: bool = False


class AtualizarAbertasRequest(BaseModel):
    """Uma leva da releitura das notas abertas. `antes_de` é o `proximo` da anterior."""

    antes_de: int | None = None
    # ⚠️ Teto baixo de propósito: cada nota é uma chamada ao Omie, com 0,6 s de
    # espera entre elas. Cinquenta já são meio minuto dentro de uma requisição.
    limite: int = Field(default=30, ge=1, le=50)


class LancarLoteRequest(BaseModel):
    # Nulo = todas as prontas. Uma lista só RESTRINGE: o servidor reclassifica.
    ids: list[int] | None = Field(default=None, max_length=2000)
    id_local: int | None = None


class ItemManual(BaseModel):
    id_produto: int | None = None
    descricao: str | None = Field(default=None, max_length=200)
    codigo_fornecedor: str | None = Field(default=None, max_length=60)
    quantidade: float = Field(gt=0)
    um: str | None = Field(default=None, max_length=10)
    valor_unitario: float = Field(ge=0)
    valor_desconto: float = Field(default=0, ge=0)
    # O outro lado do desconto: taxa de entrega, embalagem cobrada à parte.
    valor_acrescimo: float = Field(default=0, ge=0)
    lote: str | None = Field(default=None, max_length=40)
    validade: date | None = None


class NotaManual(BaseModel):
    id_fornecedor: int | None = None
    numero: str | None = Field(default=None, max_length=20)
    serie: str | None = Field(default=None, max_length=5)
    data_emissao: date | None = None
    data_entrada: date | None = None
    valor_frete: float = Field(default=0, ge=0)
    valor_desconto: float = Field(default=0, ge=0)
    valor_outros: float = Field(default=0, ge=0)
    id_local: int | None = None
    itens: list[ItemManual] = Field(min_length=1)


def _resumo(cur, id_nota: int) -> dict:
    cur.execute(
        """SELECT n.id, n.chave_nfe, n.numero, n.serie, n.nome_emitente, n.data_emissao,
                  n.valor_total, n.status, n.origem, f.nome AS fornecedor, f.nome_fantasia AS fornecedor_fantasia,
                  (SELECT count(*) FROM nota_itens i WHERE i.id_nota = n.id) AS itens,
                  (SELECT count(*) FROM nota_itens i
                    WHERE i.id_nota = n.id AND i.id_produto IS NULL AND NOT i.ignorado)
                      AS pendentes
             FROM notas_entrada n
             LEFT JOIN fornecedores f ON f.id = n.id_fornecedor
            WHERE n.id = %s""",
        (id_nota,),
    )
    return dict(cur.fetchone())


# ---------------------------------------------------------------- porta 1: XML


@router.post("/importar-xml")
async def importar_xml(arquivos: list[UploadFile] = File(...),
                       ctx: Contexto = Depends(requer_permissao("compras.notas"))) -> dict:
    """Sobe um ou vários XMLs da NF-e.

    Cada arquivo é independente: um inválido no meio não derruba os outros — o
    caso normal é selecionar a pasta inteira do mês e deixar rodar.
    """
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        cur.execute("SELECT cnpj FROM empresa WHERE id = 1")
        linha = cur.fetchone()
        cnpj_empresa = linha["cnpj"] if linha else None

        resultados = []
        for arquivo in arquivos:
            conteudo = await arquivo.read()
            nome = arquivo.filename or "arquivo.xml"
            if len(conteudo) > LIMITE_XML:
                resultados.append({"arquivo": nome, "status": "erro",
                                   "erro": "Arquivo grande demais para ser uma NF-e."})
                continue
            try:
                nota = nfe_xml.ler(conteudo)
                avisos = nfe_xml.conferir(nota, cnpj_empresa)
                id_nota, nova = importador.gravar_nota(
                    cur, id_unidade, nota, origem="XML",
                    xml=conteudo.decode("utf-8", errors="replace"),
                )
            except nfe_xml.XmlInvalido as e:
                resultados.append({"arquivo": nome, "status": "erro", "erro": e.mensagem})
                continue

            resumo = _resumo(cur, id_nota)
            resultados.append({
                **resumo,
                "arquivo": nome,
                # `status` aqui é o do ARQUIVO (entrou? repetiu? deu erro?); o da
                # nota vem junto com outro nome para não se atropelarem.
                "status_nota": resumo["status"],
                "status": "nova" if nova else "repetida",
                "avisos": avisos if nova else ["Esta nota já tinha sido importada."],
            })
            if nova:
                auditoria.registrar(cur, ctx.id_usuario, "nota", id_nota, "importar_xml",
                                    depois={"arquivo": nome, "chave": nota.get("chave_nfe")},
                                    id_unidade=id_unidade)

    novas = sum(1 for r in resultados if r["status"] == "nova")
    erros = sum(1 for r in resultados if r["status"] == "erro")
    pendentes = sum(r.get("pendentes") or 0 for r in resultados)
    return {
        "resultados": resultados,
        "novas": novas,
        "repetidas": sum(1 for r in resultados if r["status"] == "repetida"),
        "erros": erros,
        "pendentes": pendentes,
        "message": (f"{novas} nota(s) importada(s)"
                    + (f", {pendentes} item(ns) a vincular" if pendentes else "")
                    + (f", {erros} arquivo(s) recusado(s)" if erros else "")),
    }


# ------------------------------------------------------------ porta 2: digitação


def _montar(cur, body: "NotaManual") -> dict:
    """Traduz o que foi digitado na tela para o formato que o importador grava.

    Vale para a nota nova e para a correção dela: os dois caminhos montam o
    mesmo objeto, e é por isso que a conferência de fornecedor, produto e
    descrição mora aqui e não em cada endpoint.
    """
    if body.id_fornecedor:
        cur.execute("SELECT id FROM fornecedores WHERE id = %s", (body.id_fornecedor,))
        if not cur.fetchone():
            raise HTTPException(status_code=400, detail="Fornecedor não encontrado")

    itens, produtos = [], Decimal(0)
    for seq, item in enumerate(body.itens, start=1):
        descricao, um = item.descricao, item.um
        if item.id_produto:
            cur.execute("SELECT nome, um_estoque FROM produtos WHERE id = %s AND ativo",
                        (item.id_produto,))
            produto = cur.fetchone()
            if not produto:
                raise HTTPException(status_code=400,
                                    detail=f"Item {seq}: produto não encontrado")
            descricao = descricao or produto["nome"]
            um = um or produto["um_estoque"]
        if not descricao:
            raise HTTPException(
                status_code=400,
                detail=f"Item {seq}: escolha o produto ou escreva a descrição.",
            )
        total = (Decimal(str(item.quantidade)) * Decimal(str(item.valor_unitario))
                 ).quantize(Decimal("0.01"))
        produtos += total
        itens.append({
            "seq": seq,
            "descricao_fornecedor": descricao[:200],
            "codigo_fornecedor": item.codigo_fornecedor,
            "codigo_barras": None,
            "ncm": None,
            "quantidade": item.quantidade,
            "um_nota": um,
            "valor_unitario": item.valor_unitario,
            "valor_total": total,
            "valor_desconto": item.valor_desconto,
            "valor_acrescimo": item.valor_acrescimo,
            "lote_nf": item.lote,
            "validade_nf": item.validade,
            "id_produto": item.id_produto,
        })

    hoje = relogio.hoje_da_casa()
    return {
        "numero": body.numero,
        "serie": body.serie,
        "data_emissao": body.data_emissao or body.data_entrada or hoje,
        "data_entrada": body.data_entrada or body.data_emissao or hoje,
        "valor_produtos": produtos,
        "valor_frete": body.valor_frete,
        "valor_desconto": body.valor_desconto,
        "valor_outros": body.valor_outros,
        "valor_total": (produtos + Decimal(str(body.valor_frete))
                        + Decimal(str(body.valor_outros))
                        - Decimal(str(body.valor_desconto))),
        "id_local": body.id_local,
        "itens": itens,
    }


@router.post("")
def criar_manual(body: NotaManual,
                 ctx: Contexto = Depends(requer_permissao("compras.notas"))) -> dict:
    """Digita a nota inteira: o cupom do mercado, a compra do hortifrúti.

    O item já pode nascer com o produto escolhido na tela — nesse caso não passa
    pela cascata de de-para, porque quem digitou já disse o que era.
    """
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        nota = _montar(cur, body)
        id_nota, nova = importador.gravar_nota(cur, id_unidade, nota, origem="MANUAL",
                                               id_fornecedor=body.id_fornecedor)
        if not nova:
            raise HTTPException(
                status_code=409,
                detail=(f"Já existe uma nota #{body.numero} deste fornecedor (nº {id_nota}). "
                        "Abra a que existe em vez de digitar de novo."),
            )
        resumo = _resumo(cur, id_nota)
        auditoria.registrar(cur, ctx.id_usuario, "nota", id_nota, "digitar",
                            depois={"numero": body.numero, "itens": len(nota["itens"]),
                                    "valor": float(nota["valor_total"])},
                            id_unidade=id_unidade)
    return resumo | {"message": "Nota registrada — confira e lance no estoque"}


@router.put("/{id_nota}")
def editar_manual(id_nota: int, body: NotaManual,
                  ctx: Contexto = Depends(requer_permissao("compras.notas"))) -> dict:
    """Corrige a nota digitada enquanto ela não virou estoque.

    Quem digita uma nota de vinte itens acha o erro no item três — e antes
    disto a saída era descartar tudo e digitar de novo.

    **Só nota digitada se edita.** A que veio do XML ou do Omie é o documento
    do fornecedor: mudar valor ali faria o sistema divergir da nota fiscal
    sem deixar rastro. E **só antes de lançar**: depois de virar movimento no
    razão, o caminho é estornar.
    """
    _conferir_loja_da_nota(ctx, id_nota)
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        cur.execute(
            "SELECT origem, status, numero FROM notas_entrada WHERE id = %s", (id_nota,)
        )
        atual = cur.fetchone()
        if not atual:
            raise HTTPException(status_code=404, detail="Nota não encontrada")
        if atual["origem"] != "MANUAL":
            raise HTTPException(
                status_code=400,
                detail=("Esta nota veio do XML/Omie e não se edita — ela é o documento do "
                        "fornecedor. Corrija na origem ou descarte a nota."),
            )
        if atual["status"] == "LANCADA":
            raise HTTPException(
                status_code=400,
                detail="Nota já lançada no estoque. Estorne o lançamento antes de corrigir.",
            )

        nota = _montar(cur, body)

        # Número repetido: a unicidade é do banco (ux_nota_manual), e conferir
        # antes rende uma frase melhor que o erro de constraint.
        cur.execute(
            """SELECT id FROM notas_entrada
                WHERE id <> %s AND chave_nfe IS NULL AND id_unidade = %s
                  AND id_fornecedor IS NOT DISTINCT FROM %s
                  AND numero IS NOT DISTINCT FROM %s
                  AND coalesce(serie, '') = coalesce(%s, '')""",
            (id_nota, id_unidade, body.id_fornecedor, body.numero, body.serie),
        )
        repetida = cur.fetchone()
        if repetida:
            raise HTTPException(
                status_code=409,
                detail=f"Já existe outra nota com este número deste fornecedor (nº {repetida['id']}).",
            )

        cur.execute(
            """UPDATE notas_entrada
                  SET id_fornecedor = %s, numero = %s, serie = %s,
                      data_emissao = %s, data_entrada = %s, valor_produtos = %s,
                      valor_frete = %s, valor_desconto = %s, valor_outros = %s,
                      valor_total = %s, id_local = %s
                WHERE id = %s""",
            (body.id_fornecedor, nota["numero"], nota["serie"], nota["data_emissao"],
             nota["data_entrada"], nota["valor_produtos"], nota["valor_frete"],
             nota["valor_desconto"], nota["valor_outros"], nota["valor_total"],
             nota["id_local"], id_nota),
        )

        # Os itens são reescritos inteiros: nada aqui virou movimento ainda, e
        # casar linha a linha só criaria caminho para item órfão.
        cur.execute("DELETE FROM nota_itens WHERE id_nota = %s", (id_nota,))
        for item in nota["itens"]:
            cur.execute(
                """INSERT INTO nota_itens
                       (id_nota, seq, descricao_fornecedor, codigo_fornecedor, quantidade,
                        um_nota, valor_unitario, valor_total, valor_desconto, valor_acrescimo,
                        lote_nf, validade_nf, id_produto)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                (id_nota, item["seq"], item["descricao_fornecedor"],
                 item["codigo_fornecedor"], item["quantidade"], item["um_nota"],
                 item["valor_unitario"], item["valor_total"], item["valor_desconto"],
                 item["valor_acrescimo"], item["lote_nf"], item["validade_nf"],
                 item["id_produto"]),
            )

        importador.calcular_nota(cur, id_nota)
        resumo = _resumo(cur, id_nota)
        auditoria.registrar(cur, ctx.id_usuario, "nota", id_nota, "corrigir",
                            antes={"numero": atual["numero"]},
                            depois={"numero": body.numero, "itens": len(nota["itens"]),
                                    "valor": float(nota["valor_total"])},
                            id_unidade=id_unidade)
    return resumo | {"message": "Nota corrigida"}


# ---------------------------------------------------------------- consulta


class FiltroNotas:
    """Os filtros da lista de notas — os MESMOS para a página e para o total.

    🔑 **Pedido do dono (21/10/2026): "nas notas de entrada poderia ter mais
    filtros: período, situação..."** A rota já aceitava situação, origem e
    período; a tela só oferecia a busca. Duas mudanças aqui:

    * ⚠️ **Situação e origem viraram LISTA** (`?status=IMPORTADA&status=CONCILIADA`):
      "a lançar" são duas situações, e a tela pede as duas de uma vez. Um valor só
      continua valendo — é uma lista de um.
    * `pendentes`: só as notas com item ainda sem produto (e não ignorado) — a
      mesma regra da coluna `pendentes` e da fila de conciliação.

    ⚠️ O filtro mora numa classe só porque a lista e o RESUMO (`/notas/resumo`)
    têm de concordar: uma cópia do `WHERE` escrita à mão diverge no primeiro filtro
    novo, e o total em reais deixaria de ser o das notas que estão na tela.
    """

    def __init__(self,
                 status: list[str] | None = Query(default=None),
                 origem: list[str] | None = Query(default=None),
                 busca: str | None = Query(default=None, max_length=80),
                 inicio: date | None = None,
                 fim: date | None = None,
                 pendentes: bool = False):
        self.status = [s.upper() for s in status or [] if s] or None
        self.origem = [o.upper() for o in origem or [] if o] or None
        self.like = f"%{busca.strip()}%" if busca and busca.strip() else None
        self.inicio, self.fim, self.pendentes = inicio, fim, pendentes

    def sql(self, id_unidade: int) -> tuple[str, dict]:
        return (
            """WHERE n.id_unidade = %(u)s
                  AND (%(st)s::varchar[] IS NULL OR n.status = ANY(%(st)s))
                  AND (%(org)s::varchar[] IS NULL OR n.origem = ANY(%(org)s))
                  AND (%(ini)s::date IS NULL
                       OR coalesce(n.data_entrada, n.data_emissao) >= %(ini)s)
                  AND (%(fim)s::date IS NULL
                       OR coalesce(n.data_entrada, n.data_emissao) <= %(fim)s)
                  AND (%(like)s::varchar IS NULL
                       OR n.numero ILIKE %(like)s OR n.nome_emitente ILIKE %(like)s
                       OR f.nome ILIKE %(like)s OR f.nome_fantasia ILIKE %(like)s
                       OR n.chave_nfe ILIKE %(like)s)
                  AND (NOT %(pend)s OR EXISTS (
                       SELECT 1 FROM nota_itens i
                        WHERE i.id_nota = n.id AND i.id_produto IS NULL AND NOT i.ignorado))""",
            {"u": id_unidade, "st": self.status, "org": self.origem, "ini": self.inicio,
             "fim": self.fim, "like": self.like, "pend": self.pendentes},
        )


@router.get("/resumo")
def resumo(filtro: FiltroNotas = Depends(),
           ctx: Contexto = Depends(requer_permissao("compras.notas"))) -> dict:
    """Quantas notas e quanto somam, no MESMO filtro da lista.

    ⚠️ Rota própria, e não um cabeçalho da lista: a lista só conta na primeira
    página (`paginacao.pagina`), e o total em reais tem de continuar ali ao virar
    a página. ⚠️ Somar CANCELADA e NAO_ENCONTRADA no mesmo número das lançadas
    seria somar compra que não houve — por isso o valor vai também por situação.
    """
    with get_cursor() as cur:
        where, par = filtro.sql(unidade_atual(cur, ctx))
        cur.execute(
            f"""SELECT n.status, count(*) AS notas, coalesce(sum(n.valor_total), 0) AS valor
                  FROM notas_entrada n
                  LEFT JOIN fornecedores f ON f.id = n.id_fornecedor
                 {where}
                 GROUP BY n.status""",
            par,
        )
        por = [{"status": r["status"], "notas": r["notas"], "valor": float(r["valor"])}
               for r in cur.fetchall()]
    valem = [p for p in por if p["status"] not in ("CANCELADA", "NAO_ENCONTRADA")]
    return {
        "notas": sum(p["notas"] for p in por),
        # O valor que é COMPRA: sem as canceladas e as que o Omie não tem mais.
        "valor": round(sum(p["valor"] for p in valem), 2),
        "por_status": sorted(por, key=lambda p: -p["notas"]),
    }


@router.get("")
def listar(filtro: FiltroNotas = Depends(),
           limite: int = Query(default=50, ge=1, le=200),
           offset: int = Query(default=0, ge=0),
           resposta: Response = None,
           ctx: Contexto = Depends(requer_permissao("compras.notas"))) -> list[dict]:
    """As notas, da mais recente para a mais antiga.

    ⚠️ **Com busca e paginação porque a conta real tem 3.670 notas.** A tela
    mostrava as 50 mais recentes e mais nada: a nota do mês passado sumia, e
    nada na tela dizia que havia mais. Procurar pelo número da NF, pelo nome do
    fornecedor ou por período é o jeito como alguém procura uma nota de verdade
    — ninguém rola uma lista de milhares.
    """
    with get_cursor() as cur:
        where, par = filtro.sql(unidade_atual(cur, ctx))
        linhas = pagina(
            cur,
            """SELECT n.id, n.chave_nfe, n.numero, n.serie, n.nome_emitente, n.cnpj_emitente,
                      n.data_emissao, n.data_entrada, n.valor_total, n.status, n.origem,
                      n.recebido_por, n.recebido_em, f.nome AS fornecedor, f.nome_fantasia AS fornecedor_fantasia,
                      (SELECT count(*) FROM nota_itens i WHERE i.id_nota = n.id) AS itens,
                      (SELECT count(*) FROM nota_itens i
                        WHERE i.id_nota = n.id AND i.id_produto IS NULL AND NOT i.ignorado)
                          AS pendentes
                 FROM notas_entrada n
                 LEFT JOIN fornecedores f ON f.id = n.id_fornecedor
                -- 🔑 **Só as notas DESTA loja** (06/10/2026, bateria de duas lojas).
                -- A lista não filtrava: quem enxerga as duas via as notas das duas
                -- misturadas, enquanto o alerta e o Início já contavam por loja —
                -- a tela dizia "3 notas a lançar" e mostrava sete.
                """ + where + """
                ORDER BY n.data_emissao DESC NULLS LAST, n.id DESC""",
            par,
            limite=limite, offset=offset, resposta=resposta,
        )
    return linhas


@router.get("/pendencias")
def pendencias(ctx: Contexto = Depends(requer_permissao("compras.notas"))) -> list[dict]:
    """Os itens que ainda não acharam produto — a fila de trabalho da conciliação."""
    with get_cursor() as cur:
        cur.execute(
            """SELECT i.id, i.id_nota, n.numero, n.nome_emitente, i.descricao_fornecedor,
                      i.codigo_fornecedor, i.codigo_barras, i.quantidade, i.um_nota,
                      i.valor_unitario, i.sugestao_produto, i.sugestao_score,
                      s.nome AS sugestao_nome
                 FROM nota_itens i
                 JOIN notas_entrada n ON n.id = i.id_nota
                 LEFT JOIN produtos s ON s.id = i.sugestao_produto
                WHERE i.id_produto IS NULL AND NOT i.ignorado
                  AND n.status NOT IN ('CANCELADA', 'NAO_ENCONTRADA')
                  -- A fila é a da loja do seletor, como o alerta que aponta para ela.
                  AND n.id_unidade = %s
                ORDER BY n.data_emissao DESC NULLS LAST, i.seq
                LIMIT 200""",
            (unidade_atual(cur, ctx),),
        )
        return [dict(r) for r in cur.fetchall()]


@router.post("/vincular-fornecedores")
def vincular_fornecedores(ctx: Contexto = Depends(requer_permissao("compras.conciliar"))
                          ) -> dict:
    """Cria o vínculo produto × fornecedor a partir das notas que já entraram.

    ⚠️ **O catálogo do Omie não diz quem fornece o quê** — quem sabe isso é a
    nota. Até aqui o vínculo só nascia no LANÇAMENTO, para guardar o último
    preço, e nota importada e ainda não lançada — o estado normal de quem acabou
    de sincronizar — ficava de fora.

    O preço não vem daqui: `custo_aquisicao_unitario` só existe depois do
    lançamento. O que se cria é o vínculo e o código do produto no fornecedor,
    que é o nível 3 da cascata de conciliação da PRÓXIMA nota.
    """
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        r = importador.vincular_fornecedores(cur, id_unidade)
        auditoria.registrar(cur, ctx.id_usuario, "produto", 0, "vincular_fornecedores",
                            depois=r, id_unidade=id_unidade)
    return {**r, "message": f"{r['vinculos_criados']} vínculo(s) criado(s) a partir das notas"}


@router.post("/reconciliar")
def reconciliar(id_nota: int | None = None,
                ctx: Contexto = Depends(requer_permissao("compras.notas"))) -> dict:
    """Tenta de novo achar o produto dos itens pendentes.

    Serve ao dia seguinte ao cadastro: chegaram as notas, depois se cadastraram
    os produtos (ou se importou o catálogo do Omie) — e aí os itens que estavam
    pendentes passam a ter dono. Sem isto, a fila de conciliação só diminui na
    mão, item por item.
    """
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        r = importador.reconciliar(cur, id_unidade, id_nota)
        auditoria.registrar(cur, ctx.id_usuario, "nota", id_nota or 0, "reconciliar",
                            depois=r, id_unidade=id_unidade)
    achados = r["vinculados"]
    r["message"] = (
        f"{achados} item(ns) encontraram produto de {r['pendentes']} pendente(s)"
        if achados else
        f"nenhum dos {r['pendentes']} item(ns) pendentes encontrou produto"
    )
    return r


@router.get("/lote/previa")
def previa_do_lote(ctx: Contexto = Depends(requer_permissao("compras.lancar"))) -> dict:
    """O que "lançar as conciliadas" faria nesta loja, nota a nota, sem gravar nada.

    🔑 A prévia é o lançamento de verdade, ensaiado e desfeito — ver
    `services/notas_lote.py`. ⚠️ Declarada ANTES de `/{id_nota}`: "lote" não é
    número, e depois dela a rota por número responderia 422.
    """
    with get_cursor() as cur:
        return notas_lote.previa(cur, unidade_atual(cur, ctx), ctx.id_usuario,
                                 pode_retroativo=ctx.pode("estoque.retroativo"))


@router.post("/lote/lancar")
def lancar_o_lote(body: LancarLoteRequest,
                  ctx: Contexto = Depends(requer_permissao("compras.lancar"))) -> dict:
    """Lança de uma vez as notas PRONTAS da loja atual (todas, ou só as de `ids`).

    ⚠️ Só as da loja em que a pessoa está: `ids` de outra loja simplesmente não
    entram, como se não existissem. E nota que pede conferência do fator não é
    lançada pelo lote — é na tela dela que alguém decide.
    """
    with get_cursor() as cur:
        r = notas_lote.lancar(cur, unidade_atual(cur, ctx), ctx.id_usuario, body.ids,
                              body.id_local, ctx.pode("estoque.retroativo"))
    if r["notas"]:
        frase = f"{r['notas']} nota(s) lançada(s) no estoque, {r['itens']} item(ns)"
        if r["fora"]:
            frase += f". {len(r['fora'])} ficaram de fora — veja o motivo de cada uma"
        aviso = motor_estoque.aviso_fora_de_ordem(r["fora_de_ordem"])
        if aviso:
            frase += f". {aviso}"
    else:
        frase = "Nenhuma nota foi lançada."
    return r | {"message": frase}


@router.get("/vinculos")
def listar_vinculos(ctx: Contexto = Depends(requer_permissao("compras.notas"))) -> list[dict]:
    with get_cursor() as cur:
        cur.execute(
            """SELECT c.codigo, c.descricao_externa, c.fator, c.confirmado_em, c.sistema,
                      p.nome AS produto, p.codigo AS codigo_produto, u.nome AS confirmado_por
                 FROM codigos_externos c
                 JOIN produtos p ON p.id = c.id_produto
                 LEFT JOIN usuarios u ON u.id = c.confirmado_por
                ORDER BY c.confirmado_em DESC LIMIT 200"""
        )
        return [dict(r) for r in cur.fetchall()]


@router.delete("/vinculos/{codigo}")
def desvincular(codigo: str,
                ctx: Contexto = Depends(requer_permissao("compras.conciliar"))) -> dict:
    """Esquece um de-para. Serve para quando o vínculo foi feito no produto errado."""
    with get_cursor() as cur:
        cur.execute(
            "DELETE FROM codigos_externos WHERE codigo = %s RETURNING id_produto",
            (codigo,),
        )
        achado = cur.fetchone()
        if not achado:
            raise HTTPException(status_code=404, detail="Vínculo não encontrado")
        auditoria.registrar(cur, ctx.id_usuario, "codigo_externo", codigo, "desvincular",
                            antes={"id_produto": achado["id_produto"]})
    return {"message": "Vínculo desfeito — o próximo item volta para a fila"}


@router.get("/{id_nota}")
def obter(id_nota: int,
          ctx: Contexto = Depends(requer_permissao("compras.notas"))) -> dict:
    _conferir_loja_da_nota(ctx, id_nota)
    with get_cursor() as cur:
        cur.execute(
            """SELECT n.*, f.nome AS fornecedor, f.nome_fantasia AS fornecedor_fantasia, ur.nome AS recebido_marcado_por
                 FROM notas_entrada n
                 LEFT JOIN fornecedores f ON f.id = n.id_fornecedor
                 LEFT JOIN usuarios ur ON ur.id = n.recebido_id_usuario
                WHERE n.id = %s""",
            (id_nota,),
        )
        nota = cur.fetchone()
        if not nota:
            raise HTTPException(status_code=404, detail="Nota não encontrada")
        nota = dict(nota)
        # O XML e a resposta crua ficam guardados para auditoria, mas pesam
        # centenas de KB — não têm o que fazer no JSON da tela.
        # 🔑 Antes de descartar a resposta crua, o que ela diz da SITUAÇÃO lá: etapa e
        # marcas (cancelada, faturada…). É pouco, e é o que explica por que uma nota
        # está cancelada aqui — ou deveria estar.
        _bruto = nota.pop("bruto", None)
        if isinstance(_bruto, str):
            import json as _json
            try:
                _bruto = _json.loads(_bruto)
            except ValueError:
                _bruto = None
        from services.omie import mapeadores as _mapeadores
        nota["situacao_no_omie"] = (_mapeadores.situacao_no_omie(_bruto)
                                    if isinstance(_bruto, dict) else None)
        nota["tem_xml"] = bool(nota.pop("xml_bruto", None))
        # 🔑 O botão "Marcar como recebida" (168): só na nota do Omie e só com "Somente recebidas"
        # desligado — a MESMA regra que `receber` confere. 🔑 11/12/2026, pedido do dono: também na
        # IMPORTADA (item com produto não reconhecido), enquanto ninguém marcou.
        nota["pode_receber"] = bool(
            nota["status"] in ("CONCILIADA", "IMPORTADA") and not nota.get("recebido_por")
            and nota.get("origem") == "OMIE"
            and not importador._opcoes_de_notas(cur, nota["id_unidade"])["so_recebidas"])

        cur.execute(
            """SELECT i.*, p.nome AS produto, p.um_estoque, p.codigo AS codigo_produto,
                      -- 🔑 O pré-cadastro feito a partir da nota nasce RASCUNHO,
                      -- e a linha precisa DIZER isso: quem confere é quem sabe a
                      -- unidade e o fator, e é ali que ele está olhando. O
                      -- alerta "completar cadastro" do início continua sendo a
                      -- rede — mas ele avisa a casa, não esta nota.
                      p.status AS produto_status,
                      -- Produto INATIVO na linha: a tela avisa, e lançar pede
                      -- confirmação (`aceitar_inativos`).
                      p.ativo AS produto_ativo, p.fundido_em AS produto_fundido_em,
                      s.nome AS sugestao_nome,
                      -- Para onde ESTE item vai: o local do produto, ou o da
                      -- nota como reserva. A tela mostra antes de lançar, senão
                      -- só o inventário conta onde o congelado foi parar.
                      l.nome AS local_destino, p.id_local_padrao
                 FROM nota_itens i
                 LEFT JOIN produtos p ON p.id = i.id_produto
                 LEFT JOIN produtos s ON s.id = i.sugestao_produto
                 LEFT JOIN locais_estoque l ON l.id = p.id_local_padrao
                WHERE i.id_nota = %s ORDER BY i.seq""",
            (id_nota,),
        )
        itens = [dict(r) for r in cur.fetchall()]

        # 🔑 **O limite de variação vem da LOJA, e era campo morto.**
        # `parametros.alerta_variacao_preco_pct` existia no banco (padrão 15),
        # a tela de Lojas o oferecia — *"avisar se o preço subir (%)"* — e nada
        # o lia: quem conferia nota via o aviso a partir de **10%**, um número
        # cravado no TSX. Os dois nem concordavam no padrão. Pôr 5% na tela de
        # Lojas não mudava nada, que é o pior tipo de ajuste: ensina que a tela
        # mente.
        # ⚠️ **Quem DECIDE é o servidor** (`variacao_acima`), não a tela. A
        # regra num lugar só é o que impede a lista e o detalhe de divergirem
        # no dia em que alguém acrescentar uma condição — é a mesma escolha do
        # `fator_diverge` logo acima.
        cur.execute("SELECT alerta_variacao_preco_pct FROM parametros WHERE id_unidade = %s",
                    (nota.get("id_unidade"),))
        linha_par = cur.fetchone()
        # ⚠️ Loja sem linha em `parametros` não é erro: a linha nasce na
        # primeira visita à tela. Sem ela vale o padrão do banco, 15.
        limite = float(linha_par["alerta_variacao_preco_pct"]) if linha_par else 15.0
        nota["alerta_variacao_pct"] = limite
        for item in itens:
            v = item.get("variacao_preco_pct")
            # ⚠️ Só a alta dispara. Preço que CAIU também é variação, e é boa
            # notícia — avisar sobre ela treinaria a ignorar o aviso.
            # ⚠️ Limite ZERO desliga, como o `alerta_validade_dias` do lado.
            item["variacao_acima"] = bool(limite and v is not None and float(v) > limite)

        # 🔑 **A conferência do fator: o que a NOTA declarou contra o que o
        # CADASTRO vai usar.** Sem isto, um cadastro que diz "CX = 12" fazia uma
        # nota de CX de 24 entrar pela METADE, calada — e como o dinheiro da
        # nota é o mesmo, o custo unitário saía pelo dobro e contaminava o custo
        # médio, a ficha e o CMV. O número da nota não é palpite: vem de
        # `qTrib/qCom`, que o emitente declara no documento fiscal.
        # ⚠️ **Conferir, não decidir.** Quem manda no razão continua sendo o
        # cadastro; a divergência sobe para a tela e uma pessoa resolve. Deixar
        # a nota mandar sozinha trocaria um erro silencioso por outro — e o
        # fornecedor às vezes erra a unidade tributável.
        for item in itens:
            item["fator_cadastro"] = None
            item["fator_diverge"] = False
            if item.get("id_produto") and not item.get("ignorado"):
                usado = importador.fator_do_item_para_tela(
                    cur, item["id_produto"], nota.get("id_fornecedor"),
                    item.get("codigo_fornecedor"), item.get("um_nota"),
                    item.get("codigo_omie"))
                item["fator_cadastro"] = float(usado) if usado is not None else None
                declarado = item.get("fator_declarado")
                if declarado and usado is not None:
                    # ⚠️ Tolerância de meio por cento: `qTrib/qCom` é uma divisão
                    # e volta com dízima ("12,000001"). Comparar por igualdade
                    # exata acusaria divergência em nota certa, e alarme que
                    # sempre toca ninguém escuta.
                    item["fator_diverge"] = abs(float(declarado) - float(usado)) > (
                        float(usado) * 0.005)
        # 🔑 **O produto existe, mas está INATIVO** (pedido do dono, 06/11/2026). A
        # cascata não casa nota nova com cadastro inativo — e calada deixava o item
        # pendente sem dizer por quê. A linha pendente passa a mostrar quem ela
        # acharia; usar ou não é escolha de quem confere.
        for item in itens:
            item["inativo_encontrado"] = None
            if not item.get("id_produto") and not item.get("ignorado"):
                item["inativo_encontrado"] = vinculo_omie.inativo_que_casa(
                    cur, item.get("codigo_omie"), item.get("codigo_barras"),
                    item.get("codigo_fornecedor"), nota.get("id_fornecedor"))
        nota["itens"] = itens
        # 233: o que ainda não está no razão — numa nota LANCADA, é a lançada em parte.
        nota["falta_lancar"] = importador.falta_lancar(cur, id_nota)
    return nota


# ---------------------------------------------------------------- ciclo da nota


def _item_de_nota_aberta(cur, id_item: int) -> dict:
    """O item, com o estado da nota — e a recusa quando a nota já virou razão.

    ⚠️ **Nota LANÇADA não se reponta**, e é a mesma disciplina de `arquivados/
    repontar`: os movimentos estão em `estoque_movimentos`, que é append-only.
    Mudar só a linha da nota faria o documento discordar do lançamento, e o
    razão não teria como acompanhar. O caminho é estornar e lançar de novo.
    """
    cur.execute(
        """SELECT i.id, i.id_produto, i.id_nota, i.descricao_fornecedor,
                  i.codigo_fornecedor, i.codigo_barras, i.ncm, i.um_nota,
                  n.status, n.id_fornecedor, i.lancado_em, i.ignorado,
                  p.nome AS produto_atual, p.codigo AS codigo_atual
             FROM nota_itens i
             JOIN notas_entrada n ON n.id = i.id_nota
             LEFT JOIN produtos p ON p.id = i.id_produto
            WHERE i.id = %s""",
        (id_item,),
    )
    item = cur.fetchone()
    if not item:
        raise HTTPException(status_code=404, detail="Item não encontrado")
    # 🔑 233: na nota lançada EM PARTE, o item que ainda não entrou no razão se resolve normalmente.
    if item["status"] == "LANCADA" and item["lancado_em"] is not None:
        raise HTTPException(
            status_code=409,
            detail=("Esta nota já foi lançada: a mercadoria está no razão, que não se "
                    "reescreve. Para trocar o produto, estorne a nota e lance de novo."),
        )
    if item["status"] == "CANCELADA":
        raise HTTPException(status_code=409, detail="Esta nota está cancelada.")
    if item["status"] == "NAO_ENCONTRADA":
        raise HTTPException(status_code=409,
                            detail="Esta nota não foi encontrada no Omie (foi excluída lá).")
    return item


def _lancar_o_que_entrou(cur, ctx: Contexto, item: dict) -> str:
    """233: numa nota lançada em parte, o item que acabou de ganhar produto entra no estoque já,
    com a data da nota. ⚠️ Num SAVEPOINT: se o lançamento for recusado (produto sem unidade,
    inativo, período fechado) o VÍNCULO fica e a recusa vira frase — o item aparece como
    "vinculado, falta lançar" e o botão da nota resolve depois. Quem não tem `compras.lancar`
    só vincula; quem lança termina."""
    if item["status"] != "LANCADA":
        return _lancar_ao_conciliar(cur, ctx, item["id_nota"])
    if not ctx.pode("compras.lancar"):
        return ". Falta lançar no estoque: peça a quem lança notas."
    cur.execute("SAVEPOINT lancar_item")
    try:
        r = importador.lancar_nota(cur, item["id_nota"], ctx.id_usuario, None,
                                   ctx.pode("estoque.retroativo"), parcial=True)
    except HTTPException as e:
        cur.execute("ROLLBACK TO SAVEPOINT lancar_item")
        return f". Ainda não entrou no estoque: {e.detail}"
    cur.execute("RELEASE SAVEPOINT lancar_item")
    auditoria.registrar(cur, ctx.id_usuario, "nota", item["id_nota"], "lancar_item", depois=r)
    return " — e já entrou no estoque, com a data da nota."


def _lancar_ao_conciliar(cur, ctx: Contexto, id_nota: int) -> str:
    """234 (Lote 4, 17/12/2026): com `parametros.lancar_nota_ao_conciliar` ligado, o vínculo que resolve o
    ÚLTIMO item lança a nota inteira — sem o clique em "Lançar". Desligado (o padrão), nada muda.
    ⚠️ Só a nota que ficou CONCILIADA/RECEBIDA (nada pendente) e só para quem pode lançar. Recusa (inativo,
    sem unidade, período fechado) não desfaz o vínculo: vira frase, e o botão de sempre continua lá."""
    cur.execute(
        """SELECT n.status, coalesce(p.lancar_nota_ao_conciliar, false) AS ligado
             FROM notas_entrada n LEFT JOIN parametros p ON p.id_unidade = n.id_unidade
            WHERE n.id = %s""", (id_nota,))
    n = cur.fetchone()
    if not n or not n["ligado"] or n["status"] not in ("CONCILIADA", "RECEBIDA") or not ctx.pode("compras.lancar"):
        return ""
    cur.execute("SAVEPOINT lancar_ao_conciliar")
    try:
        r = importador.lancar_nota(cur, id_nota, ctx.id_usuario, None, ctx.pode("estoque.retroativo"))
    except HTTPException as e:
        cur.execute("ROLLBACK TO SAVEPOINT lancar_ao_conciliar")
        return f". A nota está conciliada, mas não entrou sozinha no estoque: {e.detail}"
    cur.execute("RELEASE SAVEPOINT lancar_ao_conciliar")
    auditoria.registrar(cur, ctx.id_usuario, "nota", id_nota, "lancar_ao_conciliar", depois=r)
    return f". Era o último item: a nota entrou no estoque ({r['itens_lancados']} item(ns))."


@router.post("/itens/{id_item}/vincular")
def vincular(id_item: int, body: VincularRequest,
             ctx: Contexto = Depends(requer_permissao("compras.conciliar"))) -> dict:
    """Diz de que produto é esta linha da nota — inclusive para TROCAR o que está lá.

    🔑 **Pedido do dono (14/09/2026):** *"gostaria de ter uma opção para alterar
    o produto na nota na hora do recebimento, isto já deixaria tudo certo os
    produtos e estoque na nossa base"*. O caso real: o ABACATE de um fornecedor
    e o MORANGO de outro têm o mesmo código no Omie, e a nota do segundo chegava
    **casada** no primeiro. Item casado não tinha como ser trocado na tela — só
    o pendente — e conciliar assim levava a mercadoria errada para o razão.

    ⚠️ **Trocar CORRIGE o de-para em vez de duplicá-lo**: com "aprender", a linha
    de `codigos_externos` daquele fornecedor passa a apontar para o produto novo.
    Desde a migração 067 isso já não pisa no vínculo do outro fornecedor.
    """
    _conferir_loja_do_item(ctx, id_item)
    with get_cursor() as cur:
        item = _item_de_nota_aberta(cur, id_item)
        trocou = bool(item["id_produto"]) and item["id_produto"] != body.id_produto
        r = importador.vincular_item(cur, id_item, body.id_produto, body.fator,
                                     ctx.id_usuario, body.aprender)
        auditoria.registrar(
            cur, ctx.id_usuario, "nota_item", id_item, "trocar_produto" if trocou else "vincular",
            antes={"id_produto": item["id_produto"], "produto": item["produto_atual"]},
            depois={"id_produto": body.id_produto, "aprender": body.aprender},
        )
        estoque = _lancar_o_que_entrou(cur, ctx, item)
    if trocou:
        return r | {"message": (f"Item trocado de {item['produto_atual']} para o produto "
                                "escolhido" + (" — e o código deste fornecedor passou a "
                                               "apontar para ele" if body.aprender else "")) + estoque}
    return r | {"message": "Item vinculado"
                + (" — as próximas notas deste fornecedor entram sozinhas" if body.aprender else "")
                + estoque}


class ProdutoDoItem(BaseModel):
    """O que dá para ajustar antes de criar. Tudo opcional: o padrão vem da nota."""
    nome: str | None = Field(default=None, max_length=160)
    tipo: str = "INSUMO"
    um_estoque: str | None = Field(default=None, max_length=6)
    fator: float | None = Field(default=None, gt=0)
    # ⚠️ **Criar sobre item JÁ vinculado exige dizer que é de propósito.** É o
    # caso do produto que chegou casado no errado e que nem existe no cadastro —
    # mas, sem a marca, um clique distraído criaria um segundo cadastro para um
    # insumo que já tem o seu, partindo o custo médio em dois.
    substituir: bool = False


@router.post("/itens/{id_item}/criar-produto")
def criar_produto_do_item(id_item: int, body: ProdutoDoItem | None = None,
                          ctx: Contexto = Depends(
                              requer_permissao("cadastros.produtos"))) -> dict:
    """Cria o produto a partir do item da nota e já vincula os dois.

    Quando o insumo não existe, o caminho era sair da conciliação, ir a
    Produtos, cadastrar, voltar e vincular — quatro passos para uma linha de
    nota. Aqui a descrição, o código de barras e o NCM que vieram na nota já
    entram no cadastro, e o de-para nasce junto: a próxima nota do mesmo
    fornecedor reconhece o item sozinha.

    **Nasce RASCUNHO de propósito.** Produto criado às pressas não tem preço de
    venda, categoria nem fator conferido; rascunho não entra em ficha nem em
    venda até alguém completar. É a mesma trava do catálogo importado do Omie.
    """
    _conferir_loja_do_item(ctx, id_item)
    body = body or ProdutoDoItem()
    with get_cursor() as cur:
        item = _item_de_nota_aberta(cur, id_item)
        # 🔑 **Pré-cadastro sobre item já vinculado, quando é de propósito**
        # (pedido do dono, 14/09/2026: *"caso o produto não seja encontrado,
        # podemos realizar um pré-cadastro nesta nota e apontamos que este
        # precisa ser completado"*). O caso é o MORANGO que chegou casado no
        # ABACATE por colisão de código e que ainda não existe aqui: sem esta
        # porta, era preciso primeiro vinculá-lo a um produto qualquer para
        # depois poder criá-lo.
        if item["id_produto"] and not body.substituir:
            raise HTTPException(
                status_code=409,
                detail=(f"Este item já está vinculado a {item['produto_atual']} "
                        f"({item['codigo_atual']}). Se o produto certo é outro e ainda não "
                        "existe no cadastro, confirme a substituição."),
            )

        # A unidade da nota serve de ponto de partida, mas só se for uma sigla
        # que existe: nota traz "CX", "FD", e às vezes coisa que não é unidade.
        def sigla_conhecida(valor: str | None) -> str | None:
            valor = (valor or "").strip().upper() or None
            if not valor:
                return None
            cur.execute("SELECT sigla FROM unidades_medida WHERE upper(sigla) = %s", (valor,))
            achada = cur.fetchone()
            return achada["sigla"] if achada else None

        um = sigla_conhecida(body.um_estoque or item["um_nota"])
        # ⚠️ `um_compra` também é chave estrangeira. A unidade da nota ia CRUA
        # para lá, e uma conta real trouxe "UND", "BJ", "GA", "GF", "1UNID" —
        # siglas de fornecedor que não existem no cadastro. O resultado era
        # "Internal Server Error" ao criar o produto do item, sem dizer por quê.
        # Sigla desconhecida vira nulo: o campo é reserva, não vale derrubar
        # a criação por causa dele.
        um_compra = sigla_conhecida(item["um_nota"])

        nome = (body.nome or item["descricao_fornecedor"] or "").strip()[:160]
        if not nome:
            raise HTTPException(status_code=400, detail="Sem descrição para virar nome.")

        # O código de barras é chave natural: se já existe produto com ele, o
        # produto É aquele. Criar um segundo partiria o custo do mesmo insumo em
        # dois cadastros — e é o caso comum de quem importou o catálogo do Omie
        # e o de-para não casou pelo código do fornecedor.
        # ⚠️ **`AND ativo`, como na cascata automática.** Sem ele este atalho
        # amarrava a nota num cadastro ARQUIVADO — e arquivado é quase sempre o
        # lado ABSORVIDO de uma fusão, que não tem local, não tem unidade e não
        # devia receber compra nenhuma. `conciliar_item` filtra desde sempre; só
        # este caminho não filtrava, e é justamente o que a pessoa usa quando a
        # cascata NÃO casou — ou seja, exatamente no caso em que o cadastro certo
        # é o outro. O sintoma na tela: "o produto aparece, e sem local".
        # ⚠️ Pela mesma cascata da conciliação (`vinculo.por_ean`): a coluna e
        # depois os apelidos. O apelido é o EAN que sobrou de uma fusão, e é
        # justamente ele que faz a nota achar o cadastro PRINCIPAL em vez de
        # recriar o duplicado.
        if item["codigo_barras"]:
            id_existente = vinculo_omie.por_ean(cur, item["codigo_barras"])
            existente = None
            if not id_existente:
                # ⚠️ **O EAN preso num cadastro ARQUIVADO** (23/10/2026, erro 500 no ar:
                # óleo de soja que um rascunho arquivado na limpeza ainda segurava).
                # `por_ean` não olha arquivado, de propósito, mas o índice único
                # `ux_produto_barras` olha TODOS — o INSERT abaixo estourava. Absorvido
                # de fusão leva ao principal (é o mesmo produto); qualquer outro
                # arquivado vira 409 com o nome, porque reativar é decisão de gente.
                cur.execute(
                    """SELECT p.id, p.codigo, p.nome, p.fundido_em, f.ativo AS principal_ativo
                         FROM produtos p LEFT JOIN produtos f ON f.id = p.fundido_em
                        WHERE p.codigo_barras = %s""",
                    (str(item["codigo_barras"]),),
                )
                arquivado = cur.fetchone()
                if arquivado and arquivado["fundido_em"] and arquivado["principal_ativo"]:
                    id_existente = arquivado["fundido_em"]
                elif arquivado:
                    raise HTTPException(
                        status_code=409,
                        detail=(f"O código de barras {item['codigo_barras']} é de "
                                f"“{arquivado['nome']}” ({arquivado['codigo']}), que está "
                                "arquivado. Se é o mesmo produto, reative-o em Produtos e "
                                "tente de novo — o item se vincula a ele. Se não é, corrija "
                                "o código de barras daquele cadastro."),
                    )
            if id_existente:
                cur.execute("SELECT id, nome, codigo FROM produtos WHERE id = %s",
                            (id_existente,))
                existente = cur.fetchone()
            if existente:
                r = importador.vincular_item(cur, id_item, existente["id"], body.fator,
                                             ctx.id_usuario, True)
                auditoria.registrar(cur, ctx.id_usuario, "produto", existente["id"],
                                    "vinculo_por_ean", depois={"id_item": id_item})
                estoque = _lancar_o_que_entrou(cur, ctx, item)
                return r | {
                    "id_produto": existente["id"],
                    "codigo": existente["codigo"],
                    "nome": existente["nome"],
                    "message": (f"O código de barras já é de {existente['nome']} "
                                f"({existente['codigo']}) — vinculei a ele em vez de criar "
                                "um segundo cadastro." + estoque),
                }

        cur.execute("SELECT nextval('seq_codigo_produto') AS n")
        codigo = f"P{cur.fetchone()['n']:04d}"
        cur.execute(
            """INSERT INTO produtos (codigo, nome, tipo, um_estoque, um_compra, fator_compra,
                                     codigo_barras, ncm, status, origem, controla_estoque,
                                     criado_por)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'RASCUNHO', 'NOTA', true, %s)
               RETURNING id""",
            (codigo, nome, body.tipo, um, um_compra, body.fator or 1,
             item["codigo_barras"], item["ncm"], ctx.id_usuario),
        )
        id_produto = cur.fetchone()["id"]

        # O código do fornecedor vira de-para no cadastro do produto: é o nível 3
        # da cascata, o que resolve hortifrúti e distribuidor sem EAN.
        if item["id_fornecedor"] and item["codigo_fornecedor"]:
            cur.execute(
                """INSERT INTO produto_fornecedor (id_produto, id_fornecedor,
                                                   codigo_no_fornecedor, fator)
                   VALUES (%s, %s, %s, %s) ON CONFLICT DO NOTHING""",
                (id_produto, item["id_fornecedor"], item["codigo_fornecedor"], body.fator or 1),
            )

        r = importador.vincular_item(cur, id_item, id_produto, body.fator, ctx.id_usuario, True)
        auditoria.registrar(cur, ctx.id_usuario, "produto", id_produto, "criar_do_item",
                            depois={"nome": nome, "codigo": codigo, "id_item": id_item})
        estoque = _lancar_o_que_entrou(cur, ctx, item)

    return r | {
        "id_produto": id_produto,
        "codigo": codigo,
        "nome": nome,
        "message": (f"{nome} criado como rascunho ({codigo}) e vinculado"
                    + (f", no lugar de {item['produto_atual']}" if item["id_produto"] else "")
                    + ". Complete a unidade e o fator no cadastro antes de ativar." + estoque),
    }


@router.post("/itens/{id_item}/ignorar")
def ignorar(id_item: int,
            ctx: Contexto = Depends(requer_permissao("compras.conciliar"))) -> dict:
    """Item que não se controla em estoque (descartável avulso, serviço)."""
    _conferir_loja_do_item(ctx, id_item)
    with get_cursor() as cur:
        # ⚠️ Item que já está no razão não se ignora (233): sumiria da nota e o movimento ficaria.
        _item_de_nota_aberta(cur, id_item)
        cur.execute(
            "UPDATE nota_itens SET ignorado = true, id_produto = NULL WHERE id = %s RETURNING id_nota",
            (id_item,),
        )
        linha = cur.fetchone()
        if not linha:
            raise HTTPException(status_code=404, detail="Item não encontrado")
        r = importador.calcular_nota(cur, linha["id_nota"])
        auditoria.registrar(cur, ctx.id_usuario, "nota_item", id_item, "ignorar")
        estoque = _lancar_ao_conciliar(cur, ctx, linha["id_nota"])
    return r | {"message": "Item marcado como fora do estoque" + estoque}


@router.post("/{id_nota}/lancar")
def lancar(id_nota: int, body: LancarRequest,
           ctx: Contexto = Depends(requer_permissao("compras.lancar"))) -> dict:
    _conferir_loja_da_nota(ctx, id_nota)
    with get_cursor() as cur:
        r = importador.lancar_nota(cur, id_nota, ctx.id_usuario, body.id_local,
                                   ctx.pode("estoque.retroativo"),
                                   aceitar_inativos=body.aceitar_inativos, parcial=body.parcial)
        auditoria.registrar(cur, ctx.id_usuario, "nota", id_nota,
                            "lancar_parcial" if r.get("pendentes") else "lancar", depois=r)
    aviso = motor_estoque.aviso_fora_de_ordem(len(r.get("fora_de_ordem") or []))
    falta = (f". {r['pendentes']} item(ns) sem produto ficam na fila e entram sozinhos ao serem vinculados"
             if r.get("pendentes") else "")
    return r | {"message": f"{r['itens_lancados']} item(ns) lançado(s) no estoque" + falta
                           + (f". {aviso}" if aviso else "")}


@router.post("/atualizar-do-omie")
def atualizar_abertas_do_omie(
        body: AtualizarAbertasRequest,
        ctx: Contexto = Depends(requer_permissao("compras.notas"))) -> dict:
    """Relê do Omie as notas ainda não lançadas — o botão da nota, para todas.

    Ver `importador.atualizar_abertas`: vai em LEVAS, e a resposta diz de onde a
    próxima continua (`proximo`). A tela repete até ele vir nulo.
    """
    from services import segredos
    from services.omie.cliente import ClienteOmie

    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        cur.execute(
            """SELECT credenciais, modo FROM integracoes
                WHERE id_unidade = %s AND servico = 'OMIE'""",
            (id_unidade,),
        )
        linha = cur.fetchone()
        if not linha:
            raise HTTPException(status_code=400,
                                detail="A integração com o Omie não está configurada.")
        cred = segredos.decifrar(linha["credenciais"]) if linha["credenciais"] else {}
        cliente = ClienteOmie(cred.get("app_key"), cred.get("app_secret"), linha["modo"])
        r = importador.atualizar_abertas(cur, id_unidade, cliente, body.limite, body.antes_de)
        if r["conferidas"]:
            auditoria.registrar(
                cur, ctx.id_usuario, "nota", 0, "atualizar_abertas_do_omie",
                depois={"conferidas": r["conferidas"],
                        "atualizadas": [n["id"] for n in r["atualizadas"]],
                        "canceladas": [n["id"] for n in r["canceladas"]],
                        "nao_encontradas": [n["id"] for n in r["nao_encontradas"]],
                        "falhas": len(r["falhas"])},
                id_unidade=id_unidade)
        # 🔑 "Lançar notas recebidas" (130): a releitura é onde a nota recebida no Omie
        # DEPOIS de importada aparece — sem isto ela esperaria a próxima busca.
        r["lancamento_automatico"] = importador.lancar_as_recebidas_seguro(cur, id_unidade)

    auto = r.get("lancamento_automatico") or {}
    partes = [f"{r['conferidas']} nota(s) conferida(s) no Omie"]
    if auto.get("lancadas"):
        partes.append(f"{auto['lancadas']} recebida(s) lançada(s) no estoque")
    if r["atualizadas"]:
        partes.append(f"{len(r['atualizadas'])} com valor diferente")
    if r["canceladas"]:
        partes.append(f"{len(r['canceladas'])} cancelada(s) lá")
    if r["nao_encontradas"]:
        partes.append(f"{len(r['nao_encontradas'])} não encontrada(s) lá (excluídas)")
    if r["falhas"]:
        partes.append(f"{len(r['falhas'])} não abriram")
    return r | {"message": (
        ", ".join(partes)
        + (f" — faltam {r['restantes']}" if r["proximo"] else "")
        # ⚠️ Dito na frase: parar no meio sem dizer faria a pessoa achar que acabou.
        + (" — parei: o Omie recusou várias notas seguidas, tente daqui a pouco"
           if r["parou_por_falhas"] else "")
        if r["conferidas"] else "Não há nota do Omie aberta para atualizar.")}


@router.post("/{id_nota}/atualizar-do-omie")
def atualizar_do_omie(id_nota: int,
                      ctx: Contexto = Depends(requer_permissao("compras.notas"))) -> dict:
    """Traz para esta nota o que o Omie tem AGORA.

    🔑 **Pedido do dono (09/09/2026):** *"quando tem ajuste em alguma nota no
    Omie precisamos trazer isto para o Botané … e também dentro da nota ter um
    botão para atualizar a nota"*.

    A sincronização compara o CABEÇALHO da lista, que é a chamada barata, e por
    isso enxerga o que mexe em valor ou data. Item trocado por outro do mesmo
    preço não muda cabeçalho nenhum — e é para esse caso que este botão existe:
    ele pede o detalhe sem perguntar se valia a pena.

    ⚠️ **Nota LANÇADA é recusada** (409), com a frase dizendo que o caminho é
    estornar antes: o razão é append-only, e reescrever a nota agora deixaria o
    documento e o estoque com números diferentes.

    ⚠️ **Só a nota que veio do Omie.** A digitada é da casa (e se edita pelo
    `PUT`); a do XML é o documento do fornecedor, e não há de onde reler.
    """
    _conferir_loja_da_nota(ctx, id_nota)
    from services import segredos
    from services.omie import mapeadores
    from services.omie.cliente import ClienteOmie, ErroOmie

    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        cur.execute(
            "SELECT id, id_omie, status, numero FROM notas_entrada WHERE id = %s",
            (id_nota,),
        )
        nota = cur.fetchone()
        if not nota:
            raise HTTPException(status_code=404, detail="Nota não encontrada")
        if not nota["id_omie"]:
            raise HTTPException(
                status_code=400,
                detail=("Esta nota não veio do Omie — não há de onde reler. "
                        "Nota digitada se corrige na própria tela; a do XML é o "
                        "documento do fornecedor."),
            )
        if nota["status"] == "LANCADA":
            raise HTTPException(
                status_code=409,
                detail=("Esta nota já foi lançada no estoque. Estorne o lançamento antes de "
                        "atualizá-la — o razão não se reescreve, e mudar a nota agora deixaria "
                        "o estoque e o documento com números diferentes."),
            )

        cur.execute(
            """SELECT credenciais, modo FROM integracoes
                WHERE id_unidade = %s AND servico = 'OMIE'""",
            (id_unidade,),
        )
        linha = cur.fetchone()
        if not linha:
            raise HTTPException(status_code=400,
                                detail="A integração com o Omie não está configurada.")
        cred = segredos.decifrar(linha["credenciais"]) if linha["credenciais"] else {}
        cliente = ClienteOmie(cred.get("app_key"), cred.get("app_secret"), linha["modo"])

        try:
            detalhe = cliente.chamar(importador.MODULO_NOTAS, importador.ITENS_DA_NOTA,
                                     {"nIdReceb": int(nota["id_omie"])})
        except ErroOmie as e:
            # 🔑 **Excluída no Omie** (pedido do dono, 20/10/2026): a nota fica NÃO
            # ENCONTRADA — fora da fila e sem lançar, como a cancelada. ⚠️ Volta sozinha
            # se um dia o Omie a responder de novo (`atualizar_nota`).
            if e.nao_existe:
                importador.marcar_nao_encontrada(cur, id_nota)
                auditoria.registrar(cur, ctx.id_usuario, "nota", id_nota, "nao_encontrada_no_omie",
                                    antes={"status": nota["status"]},
                                    depois={"status": "NAO_ENCONTRADA", "omie": e.mensagem[:200]},
                                    id_unidade=id_unidade)
                return {"id": id_nota, "nao_encontrada": True, "cancelada": False, "mudou": True,
                        "message": ("Esta nota não foi encontrada no Omie — foi excluída lá. "
                                    "Ficou como NÃO ENCONTRADA: saiu da fila de conciliação e "
                                    "não entra no estoque.")}
            raise HTTPException(status_code=502, detail=f"Omie: {e.mensagem}")
        except (TypeError, ValueError):
            raise HTTPException(
                status_code=400,
                detail=f"O identificador desta nota no Omie não é válido: {nota['id_omie']}")

        r = importador.atualizar_nota(cur, id_nota, mapeadores.recebimento_de_nfe(detalhe),
                                      detalhe)
        auditoria.registrar(cur, ctx.id_usuario, "nota", id_nota, "atualizar_do_omie",
                            antes={"valor_total": r["valor_antes"]},
                            depois={"valor_total": r["valor_depois"], "itens": r["itens"],
                                    "cancelada": r["cancelada"]},
                            id_unidade=id_unidade)
        # 🔑 **Recebida no Omie → lançada aqui, na hora** (pedido do dono, 06/11/2026:
        # *"quando é recebida novamente no Omie, deve ser atualizado o status dela no
        # botane"*). Com "lançar notas recebidas" ligado, a releitura que traz a marca
        # lança a nota pelas MESMAS regras da busca (quem assina, período, conversão a
        # conferir) — antes só a busca completa lançava, e no ar ela roda uma vez por dia.
        # Cancelada não entra: a seleção é só de IMPORTADA/CONCILIADA.
        auto = importador.lancar_as_recebidas_seguro(cur, id_unidade, [id_nota])

    # 🔑 Cancelada no Omie: é a única coisa que importa dizer, e vem na frente.
    if r["cancelada"]:
        return r | {"mudou": True, "message": (
            "Esta nota está CANCELADA no Omie. Ela saiu da fila de conciliação e não "
            "entra no estoque.")}

    if auto and auto.get("lancadas"):
        return r | {"mudou": True, "lancada": True, "message": (
            f"Nota atualizada e RECEBIDA no Omie: lançada no estoque "
            f"({auto['itens']} item(ns), R$ {float(auto['valor']):.2f}).")}
    # Recebida, mas presa (item sem produto, conversão a conferir…): a frase diz por quê.
    fora = (auto or {}).get("fora") or []
    presa = fora[0]["motivo"] if fora else None

    # ⚠️ A frase DIZ se algo mudou. "Nota atualizada" depois de uma releitura que
    # não mudou nada faria a pessoa procurar a diferença que não existe.
    mudou = abs(r["valor_depois"] - r["valor_antes"]) >= 0.01
    frase = (
        f"Nota atualizada: R$ {r['valor_antes']:.2f} → R$ {r['valor_depois']:.2f}"
        f", {r['itens']} item(ns)"
        + (f", {r['vinculos_preservados']} vínculo(s) preservado(s)"
           if r["vinculos_preservados"] else "")
        if mudou else
        f"A nota no Omie está igual à daqui — nada mudou ({r['itens']} item(ns))."
    )
    if presa:
        frase += f" Está recebida no Omie, mas não lançou sozinha: {presa}"
    return r | {"mudou": mudou, "nao_lancada": presa, "message": frase}


@router.get("/arquivados/previa")
def previa_dos_arquivados(
        ctx: Contexto = Depends(requer_permissao("compras.conciliar"))) -> dict:
    """Itens de nota AINDA NÃO LANÇADA apontando para cadastro arquivado.

    🔑 **Relatado pelo dono (10/09/2026).** Depois de uma fusão, as notas que já
    apontavam para o cadastro absorvido continuam apontando para ele. Enquanto
    a nota não foi lançada não há nada no razão, então dá para consertar — e é
    preciso, porque lançar assim poria o estoque num cadastro morto, fora da
    ficha e fora do custo do sobrevivente.

    ⚠️ **Nota LANÇADA fica de fora, e não é omissão.** Lá o razão já tem
    movimento sob o cadastro absorvido: a nota e o razão CONCORDAM, e repontar
    só a nota faria o documento discordar do lançamento — que é append-only e
    não teria como acompanhar. História de cadastro absorvido é normal.

    ⚠️ **Só quem tem para onde ir.** `sobrevivente_de` segue a corrente até o
    cadastro ATIVO (na base local, 360 dos 756 arquivados apontam para outro
    arquivado). Corrente que morre em arquivado sai numa lista à parte: ali
    ninguém herdou, e escolher por conta seria adivinhar.
    """
    with get_cursor() as cur:
        cur.execute(
            """SELECT i.id, i.id_nota, n.numero, n.status, n.data_emissao,
                      f.nome AS fornecedor, i.descricao_fornecedor, i.quantidade, i.um_nota,
                      p.id AS id_arquivado, p.codigo AS codigo_arquivado, p.nome AS arquivado
                 FROM nota_itens i
                 JOIN notas_entrada n ON n.id = i.id_nota
                 JOIN produtos p ON p.id = i.id_produto
                 LEFT JOIN fornecedores f ON f.id = n.id_fornecedor
                WHERE NOT p.ativo AND n.status <> 'LANCADA' AND NOT i.ignorado
                ORDER BY n.data_emissao DESC NULLS LAST, n.numero, i.seq""",
        )
        linhas = [dict(r) for r in cur.fetchall()]
        com_destino, sem_destino = [], []
        # ⚠️ Um `sobrevivente_de` por PRODUTO, não por linha: a mesma fusão
        # costuma aparecer em dezenas de itens, e a corrente não muda no meio.
        cache: dict[int, dict | None] = {}
        for linha in linhas:
            id_arq = linha["id_arquivado"]
            if id_arq not in cache:
                cache[id_arq] = produtos_vinculo.sobrevivente_de(cur, id_arq)
            destino = cache[id_arq]
            linha["destino"] = destino
            (com_destino if destino else sem_destino).append(linha)
    return {
        "itens": com_destino,
        "sem_destino": sem_destino,
        "notas": len({l["id_nota"] for l in com_destino}),
        "produtos": len({l["id_arquivado"] for l in com_destino}),
    }


@router.post("/arquivados/repontar")
def repontar_arquivados(
        ctx: Contexto = Depends(requer_permissao("compras.conciliar"))) -> dict:
    """Reaponta de uma vez os itens da prévia para o cadastro sobrevivente.

    ⚠️ **Recalcula a prévia AQUI em vez de receber a lista da tela.** Entre ver
    e clicar, uma importação pode ter trazido item novo e outra pessoa pode ter
    lançado uma daquelas notas — repontar o que a tela viu escreveria em nota
    que já virou razão. Quem manda é o estado de agora.

    ⚠️ **Não toca em nota LANÇADA nem em item sem destino**, pela mesma razão da
    prévia: um seria discordar do razão, o outro seria adivinhar.
    """
    with get_cursor() as cur:
        cur.execute(
            """SELECT i.id, i.id_produto, i.id_nota
                 FROM nota_itens i
                 JOIN notas_entrada n ON n.id = i.id_nota
                 JOIN produtos p ON p.id = i.id_produto
                WHERE NOT p.ativo AND n.status <> 'LANCADA' AND NOT i.ignorado
                FOR UPDATE OF i""",
        )
        pendentes = [dict(r) for r in cur.fetchall()]
        cache: dict[int, dict | None] = {}
        mexidos, notas = 0, set()
        for item in pendentes:
            id_arq = item["id_produto"]
            if id_arq not in cache:
                cache[id_arq] = produtos_vinculo.sobrevivente_de(cur, id_arq)
            destino = cache[id_arq]
            if not destino:
                continue
            cur.execute("UPDATE nota_itens SET id_produto = %s WHERE id = %s",
                        (destino["id"], item["id"]))
            mexidos += 1
            notas.add(item["id_nota"])
        # ⚠️ **Recalcular as notas tocadas.** A conversão e o custo de aquisição
        # saem do CADASTRO do produto, e o sobrevivente pode ter outro fator —
        # deixar o número velho faria a nota mostrar uma conta que já não é a
        # dela.
        for id_nota in notas:
            importador.calcular_nota(cur, id_nota)
        if mexidos:
            auditoria.registrar(cur, ctx.id_usuario, "nota", None, "repontar_arquivados",
                                depois={"itens": mexidos, "notas": len(notas)})
    return {
        "itens": mexidos, "notas": len(notas),
        "message": (f"{mexidos} item(ns) em {len(notas)} nota(s) passaram a apontar para o "
                    "cadastro em uso." if mexidos else
                    "Nada a repontar — nenhuma nota aberta aponta para cadastro arquivado."),
    }


class ReceberRequest(BaseModel):
    recebido_por: str = Field(min_length=2, max_length=120)
    # 11/12/2026, pedido do dono: observação do recebimento, opcional (migração 204).
    observacao: str | None = Field(default=None, max_length=500)


@router.post("/{id_nota}/receber")
def receber(id_nota: int, body: ReceberRequest,
            ctx: Contexto = Depends(requer_permissao("compras.notas"))) -> dict:
    """Marca a nota como RECEBIDA: a mercadoria chegou, o Omie ainda não deu o recebimento.

    🔑 **Pedido do dono (26/11/2026, migração 168):** com "Somente recebidas" DESLIGADO
    no Omie, a nota chega conciliada antes de a mercadoria chegar. Quem recebe na porta
    marca aqui, com o nome de quem recebeu (obrigatório); outra pessoa confere as
    recebidas e dá o recebimento no Omie — e a sincronização a traz como LANÇADA.
    ⚠️ **Só CONCILIADA, só do Omie e só com "Somente recebidas" desligado.** Com a opção
    ligada, a não recebida nem é importada; a XML/manual não passa pelo recebimento do Omie.
    ⚠️ Não mexe no estoque: quem lança continua sendo o lançamento (o automático, se
    "Lançar notas recebidas" estiver ligado, ou o botão).
    """
    _conferir_loja_da_nota(ctx, id_nota)
    nome = " ".join(body.recebido_por.split())
    if len(nome) < 2:
        raise HTTPException(status_code=422, detail="Informe o nome de quem recebeu.")
    obs = (body.observacao or "").strip() or None
    with get_cursor() as cur:
        cur.execute("""SELECT id_unidade, status, origem, recebido_por FROM notas_entrada
                        WHERE id = %s FOR UPDATE""", (id_nota,))
        nota = cur.fetchone()
        if not nota:
            raise HTTPException(status_code=404, detail="Nota não encontrada")
        if nota["status"] == "RECEBIDA" or (nota["status"] == "IMPORTADA" and nota["recebido_por"]):
            raise HTTPException(status_code=409, detail="Esta nota já está marcada como recebida.")
        # 🔑 11/12/2026, pedido do dono: a IMPORTADA (item com produto não reconhecido) também se marca.
        # Ela continua IMPORTADA — não se lança com item pendente —, o recebimento fica nas colunas, e o
        # recálculo (`calcular_nota`) a leva a RECEBIDA quando o último item for resolvido.
        if nota["status"] not in ("CONCILIADA", "IMPORTADA"):
            raise HTTPException(status_code=409,
                                detail="Só a nota ainda não lançada pode ser marcada como recebida.")
        if nota["origem"] != "OMIE":
            raise HTTPException(status_code=409,
                                detail="Só nota vinda do Omie é marcada como recebida.")
        if importador._opcoes_de_notas(cur, nota["id_unidade"])["so_recebidas"]:
            raise HTTPException(
                status_code=409,
                detail=("Com \"Somente recebidas\" ligado no Omie, a nota só chega aqui depois "
                        "de recebida lá — não há o que marcar."))
        cur.execute(
            """UPDATE notas_entrada
                  SET status = CASE WHEN status = 'IMPORTADA' THEN 'IMPORTADA' ELSE 'RECEBIDA' END,
                      recebido_por = %s, recebido_em = now(), recebido_id_usuario = %s,
                      recebido_observacao = %s
                WHERE id = %s
            RETURNING status""",
            (nome, ctx.id_usuario, obs, id_nota),
        )
        status = cur.fetchone()["status"]
        auditoria.registrar(cur, ctx.id_usuario, "nota", id_nota, "receber",
                            depois={"recebido_por": nome, "observacao": obs}, id_unidade=nota["id_unidade"])
    return {"id": id_nota, "status": status, "recebido_por": nome, "observacao": obs,
            "message": (f"Nota marcada como recebida por {nome}" if status == "RECEBIDA" else
                        f"Recebimento por {nome} registrado. A nota fica recebida quando os itens sem "
                        "produto forem resolvidos.")}


@router.delete("/{id_nota}/receber")
def desfazer_recebimento(id_nota: int,
                         ctx: Contexto = Depends(requer_permissao("compras.notas"))) -> dict:
    """Tira a marca de recebida (marcada por engano): a nota volta a CONCILIADA.

    ⚠️ Só a RECEBIDA (ou a IMPORTADA marcada, que segue IMPORTADA). A lançada já entrou no estoque — o
    nome de quem recebeu fica nela.
    """
    _conferir_loja_da_nota(ctx, id_nota)
    with get_cursor() as cur:
        cur.execute("""SELECT id_unidade, status, recebido_por FROM notas_entrada
                        WHERE id = %s FOR UPDATE""", (id_nota,))
        nota = cur.fetchone()
        if not nota:
            raise HTTPException(status_code=404, detail="Nota não encontrada")
        if not (nota["status"] == "RECEBIDA" or (nota["status"] == "IMPORTADA" and nota["recebido_por"])):
            raise HTTPException(status_code=409,
                                detail="Esta nota não está marcada como recebida.")
        cur.execute(
            """UPDATE notas_entrada
                  SET status = CASE WHEN status = 'IMPORTADA' THEN 'IMPORTADA' ELSE 'CONCILIADA' END,
                      recebido_por = NULL, recebido_em = NULL,
                      recebido_id_usuario = NULL, recebido_observacao = NULL
                WHERE id = %s
            RETURNING status""",
            (id_nota,),
        )
        status = cur.fetchone()["status"]
        auditoria.registrar(cur, ctx.id_usuario, "nota", id_nota, "desfazer_recebimento",
                            antes={"recebido_por": nota["recebido_por"]},
                            id_unidade=nota["id_unidade"])
    return {"id": id_nota, "status": status, "message": "Recebimento desfeito"}


@router.post("/{id_nota}/estornar")
def estornar_nota(id_nota: int,
                  ctx: Contexto = Depends(requer_permissao("estoque.ajuste"))) -> dict:
    """Desfaz o lançamento da nota: cada movimento ganha a contrapartida.

    Nota lançada errada acontece (item vinculado ao produto errado, quantidade
    trocada). O razão não se apaga — o estorno é o caminho.
    """
    _conferir_loja_da_nota(ctx, id_nota)
    with get_cursor() as cur:
        # A conta mora em `importador.estornar_lancamento` — a mesma que a sincronização
        # usa quando o recebimento é desfeito no Omie (27/10/2026).
        estornados = importador.estornar_lancamento(cur, id_nota, ctx.id_usuario)
        auditoria.registrar(cur, ctx.id_usuario, "nota", id_nota, "estornar",
                            depois={"movimentos": estornados})
    return {"estornados": estornados, "message": "Lançamento da nota desfeito"}


@router.delete("/{id_nota}")
def descartar(id_nota: int,
              ctx: Contexto = Depends(requer_permissao("compras.notas"))) -> dict:
    """Descarta uma nota que não deveria estar aqui (não é da casa, foi digitada
    errada, veio duplicada por outro caminho). Só antes de lançar."""
    _conferir_loja_da_nota(ctx, id_nota)
    with get_cursor() as cur:
        cur.execute("SELECT status FROM notas_entrada WHERE id = %s", (id_nota,))
        nota = cur.fetchone()
        if not nota:
            raise HTTPException(status_code=404, detail="Nota não encontrada")
        if nota["status"] == "LANCADA":
            raise HTTPException(
                status_code=400,
                detail="Nota lançada não se descarta — estorne o lançamento antes.",
            )
        cur.execute("DELETE FROM notas_entrada WHERE id = %s", (id_nota,))
        auditoria.registrar(cur, ctx.id_usuario, "nota", id_nota, "descartar")
    return {"message": "Nota descartada"}
