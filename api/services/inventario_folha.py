"""A folha para contar no PAPEL (174): setor e local, produto, mínimo, unidade e os espaços para escrever.

🔑 **Pedido do dono (02/12/2026):** *"gerar relatório da planilha dos produtos no inventário, para que,
caso necessário, o cliente utilize o papel para contar. A folha deve conter o setor e local, os produtos,
a quantidade mínima, a unidade padrão dele, um espaço para a contagem, um espaço para a contagem de
produto aberto, e um espaço para solicitar quantidade para compra."*

⚠️ **Não é a folha de conferência** (`/exportar/inventario/{id}`, a tabela com o que foi contado e as
diferenças): esta sai em branco, com linhas altas para escrever, agrupada por onde se anda (setor, depois
local). Nunca traz o saldo do sistema: serve também para a contagem cega.
⚠️ O "aberto" é só no papel: no sistema ele entra como parcela ("3 UN + 948 ML", migração 135).

🔑 **(14/12/2026, pedido do dono) Uma tabela só, um produto por linha**, com local, setor e categoria NA linha (os
quadros por local ocupavam muito espaço), letra menor, ordenada por local, setor, categoria e produto — a mesma ordem
da tela. Em PDF ou planilha (CSV), e em dois tipos:
- **contagem**: a folha de sempre (contagem, aberto, pedir);
- **ajuste**: a mesma, mais o espaço para corrigir a unidade de estoque (armazenamento) e a de compra (embalagem), e
  uma linha embaixo de cada produto para os setores/locais/categoria que faltam no cadastro dele.
"""

from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

import relogio
from services import exportacao
from services.custos import dec

_LINHA = colors.HexColor("#9A9A9A")
_FUNDO = colors.HexColor("#EFEDE6")
_SUAVE = colors.HexColor("#6B6B6B")

_TITULO = ParagraphStyle("titulo", fontName="Helvetica-Bold", fontSize=15, leading=18)
_SUB = ParagraphStyle("sub", fontName="Helvetica", fontSize=9, leading=12, textColor=_SUAVE)
_GRUPO = ParagraphStyle("grupo", fontName="Helvetica-Bold", fontSize=11, leading=14, spaceBefore=4)
_CEL = ParagraphStyle("cel", fontName="Helvetica", fontSize=7.5, leading=8.6)
_CEL_SUAVE = ParagraphStyle("cels", fontName="Helvetica", fontSize=6.5, leading=7.5, textColor=_SUAVE)
_CAB = ParagraphStyle("cab", fontName="Helvetica-Bold", fontSize=7, leading=8.2)
_UNIDADE_NA_CAIXA = ParagraphStyle("unc", fontName="Helvetica", fontSize=7.5, leading=9, textColor=_SUAVE,
                                   alignment=2)


def _num(v) -> str:
    if v is None:
        return "—"
    n = dec(v).normalize()
    return f"{n:f}".replace(".", ",")


def itens_da_folha(cur, id_inventario: int) -> list[dict]:
    """As linhas da contagem, na ordem da tela: local, setor, categoria e produto.

    O setor é o do PRODUTO (o do local quando o produto não tem); a unidade de pedir é a embalagem padrão, a de
    compra, a de estoque (a mesma ordem da ordem de compra, `ordens_compra._montar_unidades`).
    """
    cur.execute(
        """SELECT p.codigo, p.nome AS produto, p.um_estoque, p.um_compra, p.estoque_minimo,
                  (p.tipo NOT IN ('PRODUZIDO', 'KIT')) AS comprado,
                  coalesce(l.nome, '—') AS local, coalesce(sp.nome, sl.nome) AS setor,
                  c.nome AS categoria,
                  coalesce((SELECT pu.um FROM produto_unidades pu
                             WHERE pu.id_produto = p.id ORDER BY pu.padrao DESC, pu.fator LIMIT 1),
                           p.um_compra, p.um_estoque) AS um_pedir
             FROM inventario_itens ii
             JOIN produtos p ON p.id = ii.id_produto
             LEFT JOIN locais_estoque l ON l.id = ii.id_local
             LEFT JOIN setores sl ON sl.id = l.id_setor
             LEFT JOIN setores sp ON sp.id = p.id_setor
             LEFT JOIN categorias c ON c.id = p.id_categoria
            WHERE ii.id_inventario = %s
            ORDER BY lower(l.nome) NULLS LAST, lower(coalesce(sp.nome, sl.nome)) NULLS LAST,
                     lower(c.nome) NULLS LAST, lower(p.nome)""",
        (id_inventario,))
    return [dict(r) for r in cur.fetchall()]


TIPOS = ("contagem", "ajuste")


def colunas_csv(tipo: str) -> list[tuple[str, str]]:
    """A planilha: as mesmas colunas da folha; as de escrever vão vazias."""
    base = [("local", "Local"), ("setor", "Setor"), ("categoria", "Categoria"), ("produto", "Produto"),
            ("codigo", "Código"), ("estoque_minimo", "Mínimo")]
    if tipo == "ajuste":
        return base + [("um_estoque", "Unid. estoque (atual)"), ("_", "Unid. estoque (correta)"),
                       ("um_compra", "Unid. compra (atual)"), ("_", "Unid. compra (correta)"),
                       ("_", "Contagem"), ("_", "Aberto"), ("um_pedir", "Pedir p/ compra (unid.)"), ("_", "Pedir"),
                       ("_", "Setores/locais/categoria que faltam no cadastro")]
    return base + [("um_estoque", "Unid."), ("_", "Contagem"), ("_", "Aberto"),
                   ("um_pedir", "Pedir p/ compra (unid.)"), ("_", "Pedir")]


def csv(titulo: str, itens: list[dict], tipo: str = "contagem") -> str:
    linhas = [{**i, "um_pedir": i["um_pedir"] if i["comprado"] else "produzido"} for i in itens]
    return exportacao.csv_de(linhas, colunas_csv(tipo), titulo=titulo)


def pdf(titulo: str, data, itens: list[dict], empresa: dict | None, emitido_por: str | None,
        tipo: str = "contagem") -> bytes:
    """A4 deitada; UMA tabela, um produto por linha (no ajuste, mais a linha do que falta no cadastro)."""
    ajuste = tipo == "ajuste"
    saida = BytesIO()
    largura = landscape(A4)[0] - 20 * mm
    doc = SimpleDocTemplate(saida, pagesize=landscape(A4), leftMargin=10 * mm, rightMargin=10 * mm,
                            topMargin=10 * mm, bottomMargin=13 * mm, title=titulo)
    historia = []

    nome_casa = (empresa or {}).get("nome") or ""
    logo = exportacao._figura((empresa or {}).get("logo"), alta=11 * mm) if empresa else None
    tipo_txt = "folha de AJUSTE" if ajuste else "folha de contagem"
    topo = [Paragraph(titulo, _TITULO),
            Paragraph(f"{nome_casa} · {len(itens)} produtos · {tipo_txt} · contagem de {data:%d/%m/%Y}", _SUB)]
    historia.append(Table([[logo or "", topo]], colWidths=[20 * mm if logo else 0, largura - (20 * mm if logo else 0)],
                          style=TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                                            ("LEFTPADDING", (0, 0), (-1, -1), 0)])))
    historia.append(Spacer(1, 2 * mm))
    historia.append(Table(
        [["Contado por: ______________________________", "Data: ____/____/______",
          "Hora: ____:____", "Conferido por: ______________________"]],
        colWidths=[largura * 0.34, largura * 0.2, largura * 0.14, largura * 0.32],
        style=TableStyle([("FONTNAME", (0, 0), (-1, -1), "Helvetica"), ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                          ("LEFTPADDING", (0, 0), (-1, -1), 0)])))
    historia.append(Spacer(1, 1.5 * mm))
    explica = ("Conte na unidade da coluna \"Unid.\". \"Aberto\": a embalagem já aberta (ex.: meia garrafa, 948 ML). "
               "\"Pedir\": quanto comprar, na unidade indicada. No sistema, o aberto entra como \"+ somar outra unidade\".")
    if ajuste:
        explica += (" Ajuste: escreva a unidade de ESTOQUE (armazenamento) e a de COMPRA (embalagem) certas quando a "
                    "atual estiver errada, e na linha de baixo os setores, locais ou a categoria que faltam no cadastro "
                    "do produto.")
    historia.append(Paragraph(explica, _SUB))
    historia.append(Spacer(1, 2 * mm))

    if ajuste:
        pesos = [0.10, 0.08, 0.09, 0.21, 0.06, 0.04, 0.09, 0.09, 0.09, 0.07, 0.08]
        titulos = ("Local", "Setor", "Categoria", "Produto", "Código", "Mín.", "Unid. estoque", "Unid. compra",
                   "Contagem", "Aberto", "Pedir p/ compra")
    else:
        pesos = [0.13, 0.10, 0.11, 0.27, 0.07, 0.05, 0.05, 0.09, 0.06, 0.07]
        titulos = ("Local", "Setor", "Categoria", "Produto", "Código", "Mín.", "Unid.", "Contagem", "Aberto",
                   "Pedir p/ compra")
    larguras = [largura * p for p in pesos]
    n_col = len(pesos)
    dados = [[Paragraph(t, _CAB) for t in titulos]]
    alturas = [6 * mm]
    faixas = []  # as linhas do "falta no cadastro" (ajuste)
    for i in itens:
        e = exportacao_escape
        minimo = _num(i["estoque_minimo"]) if i["estoque_minimo"] is not None else "—"
        pedir = (Paragraph(i["um_pedir"] or "", _UNIDADE_NA_CAIXA) if i["comprado"]
                 else Paragraph("produzido", _CEL_SUAVE))
        comeco = [Paragraph(e(i["local"]), _CEL_SUAVE), Paragraph(e(i["setor"] or "—"), _CEL_SUAVE),
                  Paragraph(e(i["categoria"] or "—"), _CEL_SUAVE), Paragraph(e(i["produto"]), _CEL),
                  Paragraph(e(i["codigo"] or ""), _CEL_SUAVE), Paragraph(minimo, _CEL)]
        if ajuste:
            dados.append(comeco + [Paragraph(f"atual: {e(i['um_estoque'] or '—')}", _CEL_SUAVE),
                                   Paragraph(f"atual: {e(i['um_compra'] or '—')}", _CEL_SUAVE), "", "", pedir])
            alturas.append(7.5 * mm)
            faixas.append(len(dados))
            dados.append([Paragraph("Setores / locais / categoria que faltam no cadastro deste produto:", _CEL_SUAVE)]
                         + [""] * (n_col - 1))
            alturas.append(6 * mm)
        else:
            dados.append(comeco + [Paragraph(e(i["um_estoque"] or ""), _CEL), "", "", pedir])
            alturas.append(7 * mm)
    if len(dados) == 1:
        historia.append(Paragraph("Nenhum produto nesta contagem.", _CEL))
    else:
        primeira_escrita = 8 if ajuste else 7
        estilo = [
            ("GRID", (0, 0), (-1, -1), 0.35, _LINHA),
            ("BACKGROUND", (0, 0), (-1, 0), _FUNDO),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 1.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5),
            ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
            # Os espaços de escrever, um pouco mais marcados.
            ("LINEBEFORE", (primeira_escrita, 0), (primeira_escrita, -1), 0.9, colors.black),
            ("VALIGN", (n_col - 1, 1), (n_col - 1, -1), "BOTTOM"),
        ]
        if ajuste:
            estilo += [("LINEBEFORE", (6, 0), (6, -1), 0.9, colors.black),
                       ("VALIGN", (6, 1), (7, -1), "TOP")]
        for n in faixas:
            # A linha de baixo continua o produto de cima: sem a linha entre os dois, com a régua fina embaixo.
            estilo += [("SPAN", (0, n), (-1, n)), ("LINEABOVE", (0, n), (-1, n), 0.2, _LINHA),
                       ("LINEBELOW", (0, n), (-1, n), 0.9, _LINHA), ("VALIGN", (0, n), (-1, n), "TOP")]
        tabela = Table(dados, colWidths=larguras, repeatRows=1, rowHeights=alturas)
        tabela.setStyle(TableStyle(estilo))
        historia.append(tabela)
    historia.append(Spacer(1, 4 * mm))

    # 🔑 (175) Linhas em branco para o que se achou e NÃO está no cadastro: só a descrição, para cadastrar
    # depois. No sistema, entra em "Item sem cadastro" na tela da contagem.
    larg_sem = [largura * p for p in (0.40, 0.18, 0.12, 0.08, 0.22)]
    sem_cadastro = [[Paragraph(t, _CAB) for t in ("Descrição (sem cadastro)", "Local", "Contagem", "Unid.",
                                                   "Pedir p/ compra")]] + [["", "", "", "", ""] for _ in range(8)]
    tabela_sem = Table(sem_cadastro, colWidths=larg_sem, rowHeights=[6 * mm] + [7.5 * mm] * 8)
    tabela_sem.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, _LINHA),
                                    ("BACKGROUND", (0, 0), (-1, 0), _FUNDO),
                                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    historia.append(KeepTogether([
        Paragraph("Achados sem cadastro", _GRUPO),
        Paragraph("O que está na prateleira e não aparece na folha: escreva a descrição. No sistema, use "
                  "\"Item sem cadastro\" na contagem; depois ele é vinculado ao produto cadastrado.", _SUB),
        Spacer(1, 1.5 * mm), tabela_sem]))

    def rodape(c, d):
        c.saveState()
        c.setFont("Helvetica", 7.5)
        c.setFillColor(_SUAVE)
        c.drawString(10 * mm, 6.5 * mm, f"{titulo} — emitido por {emitido_por or '—'} em "
                                        f"{relogio.agora_da_casa():%d/%m/%Y %H:%M}")
        c.drawRightString(landscape(A4)[0] - 10 * mm, 6.5 * mm, f"Página {d.page}")
        c.restoreState()

    doc.build(historia, onFirstPage=rodape, onLaterPages=rodape)
    return saida.getvalue()


def exportacao_escape(t: str | None) -> str:
    """O Paragraph lê marcação: & < > do nome do produto viram texto."""
    return (t or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
