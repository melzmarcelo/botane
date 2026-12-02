"""A folha para contar no PAPEL (174): setor e local, produto, mínimo, unidade e os espaços para escrever.

🔑 **Pedido do dono (02/12/2026):** *"gerar relatório da planilha dos produtos no inventário, para que,
caso necessário, o cliente utilize o papel para contar. A folha deve conter o setor e local, os produtos,
a quantidade mínima, a unidade padrão dele, um espaço para a contagem, um espaço para a contagem de
produto aberto, e um espaço para solicitar quantidade para compra."*

⚠️ **Não é a folha de conferência** (`/exportar/inventario/{id}`, a tabela com o que foi contado e as
diferenças): esta sai em branco, com linhas altas para escrever, agrupada por onde se anda (setor, depois
local). Nunca traz o saldo do sistema: serve também para a contagem cega.
⚠️ O "aberto" é só no papel: no sistema ele entra como parcela ("3 UN + 948 ML", migração 135).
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
_CEL = ParagraphStyle("cel", fontName="Helvetica", fontSize=9.5, leading=11)
_CEL_SUAVE = ParagraphStyle("cels", fontName="Helvetica", fontSize=7.5, leading=9, textColor=_SUAVE)
_CAB = ParagraphStyle("cab", fontName="Helvetica-Bold", fontSize=8.5, leading=10)
_UNIDADE_NA_CAIXA = ParagraphStyle("unc", fontName="Helvetica", fontSize=7.5, leading=9, textColor=_SUAVE,
                                   alignment=2)


def _num(v) -> str:
    if v is None:
        return "—"
    n = dec(v).normalize()
    return f"{n:f}".replace(".", ",")


def itens_da_folha(cur, id_inventario: int) -> list[dict]:
    """As linhas da contagem, com o setor do local e o do produto, o mínimo e a unidade de pedir.

    🔑 Agrupa pelo LOCAL (é por onde se anda). O setor do local vai no título do bloco; local sem setor
    lista os produtos por setor, com um subtítulo a cada setor. (Agrupar pelo setor do produto partia o
    mesmo local em vários blocos de uma linha: 233 páginas numa contagem de 4.400 produtos.)
    """
    cur.execute(
        """SELECT p.codigo, p.nome AS produto, p.um_estoque, p.estoque_minimo,
                  (p.tipo NOT IN ('PRODUZIDO', 'KIT')) AS comprado,
                  coalesce(l.nome, '—') AS local, sl.nome AS setor_local,
                  coalesce(sp.nome, 'Sem setor') AS setor_produto,
                  -- A unidade em que o produto se PEDE: a embalagem padrão, a de compra, a de estoque
                  -- (a mesma ordem da ordem de compra, `ordens_compra._montar_unidades`).
                  coalesce((SELECT pu.um FROM produto_unidades pu
                             WHERE pu.id_produto = p.id ORDER BY pu.padrao DESC, pu.fator LIMIT 1),
                           p.um_compra, p.um_estoque) AS um_pedir
             FROM inventario_itens ii
             JOIN produtos p ON p.id = ii.id_produto
             LEFT JOIN locais_estoque l ON l.id = ii.id_local
             LEFT JOIN setores sl ON sl.id = l.id_setor
             LEFT JOIN setores sp ON sp.id = p.id_setor
            WHERE ii.id_inventario = %s
            ORDER BY lower(coalesce(sl.nome, 'zzz')), lower(l.nome), lower(coalesce(sp.nome, 'zzz')),
                     lower(p.nome)""",
        (id_inventario,))
    return [dict(r) for r in cur.fetchall()]


def pdf(titulo: str, data, itens: list[dict], empresa: dict | None, emitido_por: str | None) -> bytes:
    """A4 deitada; um quadro por setor × local, com linhas altas para escrever à mão."""
    saida = BytesIO()
    largura = landscape(A4)[0] - 24 * mm
    doc = SimpleDocTemplate(saida, pagesize=landscape(A4), leftMargin=12 * mm, rightMargin=12 * mm,
                            topMargin=12 * mm, bottomMargin=14 * mm, title=titulo)
    historia = []

    # Cabeçalho: a casa (com a logo, se houver) e a contagem.
    nome_casa = (empresa or {}).get("nome") or ""
    logo = exportacao._figura((empresa or {}).get("logo"), alta=12 * mm) if empresa else None
    topo = [Paragraph(titulo, _TITULO),
            Paragraph(f"{nome_casa} · {len(itens)} produtos · contagem de {data:%d/%m/%Y}", _SUB)]
    historia.append(Table([[logo or "", topo]], colWidths=[20 * mm if logo else 0, largura - (20 * mm if logo else 0)],
                          style=TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                                            ("LEFTPADDING", (0, 0), (-1, -1), 0)])))
    historia.append(Spacer(1, 3 * mm))
    historia.append(Table(
        [["Contado por: ______________________________", "Data: ____/____/______",
          "Hora: ____:____", "Conferido por: ______________________"]],
        colWidths=[largura * 0.34, largura * 0.2, largura * 0.14, largura * 0.32],
        style=TableStyle([("FONTNAME", (0, 0), (-1, -1), "Helvetica"), ("FONTSIZE", (0, 0), (-1, -1), 9),
                          ("LEFTPADDING", (0, 0), (-1, -1), 0)])))
    historia.append(Spacer(1, 2 * mm))
    historia.append(Paragraph(
        "Conte na unidade da coluna \"Unid.\". \"Aberto\": a embalagem já aberta (ex.: meia garrafa, 948 ML). "
        "\"Pedir\": quanto comprar, na unidade indicada. No sistema, o aberto entra como \"+ somar outra unidade\".",
        _SUB))
    historia.append(Spacer(1, 3 * mm))

    pesos = [0.36, 0.09, 0.08, 0.06, 0.14, 0.13, 0.14]
    larguras = [largura * p for p in pesos]
    cabecalho = [Paragraph(t, _CAB) for t in ("Produto", "Código", "Mínimo", "Unid.", "Contagem",
                                               "Aberto", "Pedir p/ compra")]

    grupos: dict[tuple[str | None, str], list[dict]] = {}
    for i in itens:
        grupos.setdefault((i["setor_local"], i["local"]), []).append(i)
    if not grupos:
        historia.append(Paragraph("Nenhum produto nesta contagem.", _CEL))
    for (setor, local), linhas in grupos.items():
        dados = [cabecalho]
        subtitulos = []  # as linhas de setor do produto (só no local sem setor)
        setor_atual = object()
        for i in linhas:
            if setor is None and i["setor_produto"] != setor_atual:
                setor_atual = i["setor_produto"]
                subtitulos.append(len(dados))
                rotulo = ("Sem setor" if setor_atual == "Sem setor"
                          else f"Setor {exportacao_escape(setor_atual)}")
                dados.append([Paragraph(f"<b>{rotulo}</b>", _CEL_SUAVE),
                              "", "", "", "", "", ""])
            minimo = f"{_num(i['estoque_minimo'])}" if i["estoque_minimo"] is not None else "—"
            pedir = (Paragraph(i["um_pedir"] or "", _UNIDADE_NA_CAIXA) if i["comprado"]
                     else Paragraph("produzido", _CEL_SUAVE))
            dados.append([Paragraph(exportacao_escape(i["produto"]), _CEL), Paragraph(i["codigo"] or "", _CEL_SUAVE),
                          Paragraph(minimo, _CEL), Paragraph(i["um_estoque"] or "", _CEL), "", "", pedir])
        alturas = [7 * mm] + [5.5 * mm if n in subtitulos else 9 * mm for n in range(1, len(dados))]
        estilo = [
            ("GRID", (0, 0), (-1, -1), 0.4, _LINHA),
            ("BACKGROUND", (0, 0), (-1, 0), _FUNDO),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            # Os três espaços de escrever ficam brancos e um pouco mais marcados.
            ("LINEBEFORE", (4, 0), (4, -1), 0.9, colors.black),
            ("VALIGN", (6, 1), (6, -1), "BOTTOM"),
        ]
        for n in subtitulos:
            estilo += [("SPAN", (0, n), (-1, n)), ("BACKGROUND", (0, n), (-1, n), colors.HexColor("#F7F6F2"))]
        tabela = Table(dados, colWidths=larguras, repeatRows=1, rowHeights=alturas)
        tabela.setStyle(TableStyle(estilo))
        titulo_grupo = f"{exportacao_escape(setor)} · {exportacao_escape(local)}" if setor else exportacao_escape(local)
        cab_grupo = Paragraph(f"{titulo_grupo} <font size=8 color='#6B6B6B'>({len(linhas)})</font>", _GRUPO)
        # O título do grupo não fica sozinho no pé da página.
        historia.append(KeepTogether([cab_grupo, Spacer(1, 1.5 * mm), tabela]) if len(linhas) <= 12
                        else KeepTogether([cab_grupo, Spacer(1, 1.5 * mm)]))
        if len(linhas) > 12:
            historia.append(tabela)
        historia.append(Spacer(1, 4 * mm))

    # 🔑 (175) Linhas em branco para o que se achou e NÃO está no cadastro: só a descrição, para cadastrar
    # depois. No sistema, entra em "Item sem cadastro" na tela da contagem.
    larg_sem = [largura * p for p in (0.40, 0.18, 0.12, 0.08, 0.22)]
    sem_cadastro = [[Paragraph(t, _CAB) for t in ("Descrição (sem cadastro)", "Local", "Contagem", "Unid.",
                                                   "Pedir p/ compra")]] + [["", "", "", "", ""] for _ in range(8)]
    tabela_sem = Table(sem_cadastro, colWidths=larg_sem, rowHeights=[7 * mm] + [9 * mm] * 8)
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
        c.drawString(12 * mm, 7 * mm, f"{titulo} — emitido por {emitido_por or '—'} em "
                                      f"{relogio.agora_da_casa():%d/%m/%Y %H:%M}")
        c.drawRightString(landscape(A4)[0] - 12 * mm, 7 * mm, f"Página {d.page}")
        c.restoreState()

    doc.build(historia, onFirstPage=rodape, onLaterPages=rodape)
    return saida.getvalue()


def exportacao_escape(t: str | None) -> str:
    """O Paragraph lê marcação: & < > do nome do produto viram texto."""
    return (t or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
