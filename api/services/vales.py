"""Vales do Portal de Clientes — parte 1: o cadastro (o MODELO do vale, migração 170).

🔑 **Pedido do dono (01/12/2026):** *"o usuário vai cadastrar o nome, o período de vigência,
colocar a imagem de fundo que será impressa, sobre a imagem configurar variáveis que vão aparecer
conforme seleção (Valor, Código, Validade, Nome e Quem irá receber)"*.

🔑 **O modelo não tem código, saldo nem dinheiro.** Os dados de cada vale entram na emissão, que
é a próxima parte. Aqui, a arte e a prova usam dados de EXEMPLO, marcados como exemplo.
⚠️ **A arte fica na rota pública `/arquivos`, como as outras imagens, e só pode ser o FUNDO.** O
vale pronto, com código, nunca vai para lá.
"""

import hashlib
from decimal import ROUND_HALF_UP, Decimal
from io import BytesIO

from fastapi import HTTPException
from PIL import Image, ImageOps
from psycopg2.extras import Json
from reportlab.lib.colors import HexColor
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas

import arquivos
import relogio

# As variáveis, na ordem da tela, com o exemplo que a arte e a prova mostram. ⚠️ O código de
# exemplo se parece com um de verdade só no tamanho: a palavra EXEMPLO impede a confusão.
CAMPOS = [
    {"campo": "VALOR", "rotulo": "Valor", "exemplo": "R$ 100,00"},
    {"campo": "CODIGO", "rotulo": "Código", "exemplo": "EXEMPLO-0000"},
    # 🔑 03/12/2026 (dono): a validade sai SÓ com a data — o "Usar até:" de antes vira um texto livre, se a arte
    # quiser. E a data de EMISSÃO = o dia em que o pagamento foi aprovado.
    {"campo": "VALIDADE", "rotulo": "Data de vencimento", "exemplo": "31/12/2099"},
    {"campo": "EMISSAO", "rotulo": "Data de emissão", "exemplo": "01/12/2026"},
    # 🔑 "Nome" no pedido do dono é quem COMPRA o presente (01/12/2026).
    {"campo": "NOME", "rotulo": "Quem presenteia", "exemplo": "Quem presenteia (exemplo)"},
    {"campo": "PARA", "rotulo": "Quem irá receber", "exemplo": "Quem recebe (exemplo)"},
]
EXEMPLOS = {c["campo"]: c["exemplo"] for c in CAMPOS}
# Quantos textos livres a arte aceita (TEXTO1…TEXTO9).
TEXTOS_LIVRES = 9
# ⚠️ 03/12/2026: o cartão em branco não imprime mais rótulo antes da linha (o "Usar até:" saiu, a pedido do
# dono): quem quer a frase põe um texto livre na arte.
_ROTULOS_DO_CARTAO: dict[str, str] = {}

# 8 MB: a arte vai para o papel, e os 2 MB das fotos de tela são pouco para isso.
LIMITE_BYTES = 8 * 1024 * 1024
# ⚠️ Arquivo pequeno pode abrir enorme na memória ao gerar o PDF.
LIMITE_PIXELS = 40_000_000

# As fontes padrão do PDF e as da tela (Times/Arial) têm as mesmas larguras de letra.
_FONTES = {("SERIFA", False): "Times-Roman", ("SERIFA", True): "Times-Bold",
           ("SEM_SERIFA", False): "Helvetica", ("SEM_SERIFA", True): "Helvetica-Bold"}
# Onde fica a linha de base na caixa (altura de linha 1,3), em vezes o tamanho da letra.
_BASE = 0.99


def situacao(m: dict, hoje=None) -> str:
    """INATIVO | FUTURO | ENCERRADO | VIGENTE — quem decide é o servidor, pelo dia da CASA."""
    hoje = hoje or relogio.hoje_da_casa()
    if not m["ativo"]:
        return "INATIVO"
    if hoje < m["vigencia_de"]:
        return "FUTURO"
    if m["vigencia_ate"] and hoje > m["vigencia_ate"]:
        return "ENCERRADO"
    return "VIGENTE"


def preco(m: dict, valor) -> Decimal | None:
    """🔑 (177) Quanto o cliente PAGA por um vale deste valor, ou `None` sem desconto (paga o valor).

    Pedido do dono (02/12/2026): "vale-presente de 100 reais, mas pague 90,00, ou percentual". Em % ou em
    reais, para todos os valores do modelo; arredonda no centavo. ⚠️ Desconto em reais maior ou igual ao
    valor não vira vale de graça: sem preço (o cadastro avisa).
    """
    tipo, desconto = m.get("desconto_tipo"), m.get("desconto")
    if not tipo or not desconto:
        return None
    v = Decimal(str(valor))
    p = (v * (100 - Decimal(str(desconto))) / 100) if tipo == "PERCENTUAL" else v - Decimal(str(desconto))
    p = p.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return p if Decimal("0") < p < v else None


def _saida(m: dict) -> dict:
    return {**m, "largura_mm": float(m["largura_mm"]),
            "valores": [float(x) for x in m["valores"]], "situacao": situacao(m),
            "desconto": float(m["desconto"]) if m.get("desconto") is not None else None,
            # O preço de cada valor da lista, na mesma ordem (o valor de novo quando não há desconto).
            "precos": [float(preco(m, x) or x) for x in m["valores"]]}


_COLUNAS = """id, id_unidade, nome, vigencia_de, vigencia_ate, ativo, imagem_url, imagem_largura,
              imagem_altura, largura_mm, campos, valores, validade_meses, no_site, desconto_tipo, desconto,
              codigo_mascara, criado_em, atualizado_em"""


def listar(cur, id_unidade: int) -> list[dict]:
    cur.execute(f"SELECT {_COLUNAS} FROM vale_modelos WHERE id_unidade = %s "
                "ORDER BY ativo DESC, vigencia_de DESC, lower(nome)", (id_unidade,))
    return [_saida(dict(r)) for r in cur.fetchall()]


def obter(cur, id_unidade: int, id_modelo: int, travar: bool = False) -> dict:
    """⚠️ Vale de outra loja responde 404, como se não existisse."""
    cur.execute(f"SELECT {_COLUNAS} FROM vale_modelos WHERE id = %s AND id_unidade = %s"
                + (" FOR UPDATE" if travar else ""), (id_modelo, id_unidade))
    m = cur.fetchone()
    if not m:
        raise HTTPException(status_code=404, detail="Vale não encontrado nesta loja.")
    return _saida(dict(m))


def _nome_livre(cur, id_unidade: int, nome: str, fora: int | None = None) -> None:
    # ⚠️ A trava serializa duas gravações do mesmo nome; o índice único continua sendo a garantia.
    cur.execute("SELECT pg_advisory_xact_lock(hashtext('vale_modelos'), %s)", (id_unidade,))
    cur.execute("""SELECT 1 FROM vale_modelos
                    WHERE id_unidade = %s AND lower(nome) = lower(%s) AND id IS DISTINCT FROM %s""",
                (id_unidade, nome, fora))
    if cur.fetchone():
        raise HTTPException(status_code=409, detail=f"Já existe um vale chamado “{nome}” nesta loja.")


def criar(cur, id_unidade: int, d: dict, id_usuario: int) -> dict:
    _nome_livre(cur, id_unidade, d["nome"])
    cur.execute(
        """INSERT INTO vale_modelos (id_unidade, nome, vigencia_de, vigencia_ate, ativo,
                                     largura_mm, campos, valores, validade_meses, no_site,
                                     desconto_tipo, desconto, codigo_mascara, criado_por)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s::numeric[], %s, %s, %s, %s, %s, %s) RETURNING id""",
        (id_unidade, d["nome"], d["vigencia_de"], d["vigencia_ate"], d["ativo"],
         d["largura_mm"], Json(d["campos"]), d["valores"], d["validade_meses"], d.get("no_site", False),
         *_desconto(d), d.get("codigo_mascara") or "XXXX-XXXX-XXXX", id_usuario))
    return obter(cur, id_unidade, cur.fetchone()["id"])


def atualizar(cur, id_unidade: int, id_modelo: int, d: dict) -> dict:
    obter(cur, id_unidade, id_modelo, travar=True)
    _nome_livre(cur, id_unidade, d["nome"], fora=id_modelo)
    cur.execute(
        """UPDATE vale_modelos SET nome = %s, vigencia_de = %s, vigencia_ate = %s, ativo = %s,
                                   largura_mm = %s, campos = %s, valores = %s::numeric[],
                                   validade_meses = %s, no_site = %s, desconto_tipo = %s, desconto = %s,
                                   codigo_mascara = %s, atualizado_em = now()
            WHERE id = %s""",
        (d["nome"], d["vigencia_de"], d["vigencia_ate"], d["ativo"], d["largura_mm"],
         Json(d["campos"]), d["valores"], d["validade_meses"], d.get("no_site", False), *_desconto(d),
         d.get("codigo_mascara") or "XXXX-XXXX-XXXX", id_modelo))
    return obter(cur, id_unidade, id_modelo)


def _desconto(d: dict) -> tuple[str | None, Decimal | None]:
    """(tipo, desconto) para gravar. Sem tipo ou sem número, sem desconto.

    ⚠️ Em reais, o desconto tem de ficar abaixo do MENOR valor da lista: senão algum vale sairia de graça.
    """
    tipo, desconto = d.get("desconto_tipo"), d.get("desconto")
    if not tipo or not desconto:
        return None, None
    desconto = Decimal(str(desconto))
    if tipo == "PERCENTUAL" and not (0 < desconto < 100):
        raise HTTPException(status_code=422, detail="O desconto em % fica entre 0 e 100.")
    if tipo == "VALOR" and d["valores"] and desconto >= min(Decimal(str(x)) for x in d["valores"]):
        raise HTTPException(status_code=422, detail="O desconto em reais precisa ser menor que o menor valor do vale.")
    return tipo, desconto


def remover(cur, id_unidade: int, id_modelo: int) -> dict:
    """⚠️ Modelo com vale emitido (171) não se apaga, só se inativa: o vale precisa da arte."""
    m = obter(cur, id_unidade, id_modelo, travar=True)
    cur.execute("SELECT 1 FROM vales WHERE id_modelo = %s LIMIT 1", (id_modelo,))
    if cur.fetchone():
        raise HTTPException(status_code=409,
                            detail="Este modelo já tem vales emitidos. Desmarque “Ativo” para parar de usá-lo.")
    cur.execute("DELETE FROM vale_modelos WHERE id = %s", (id_modelo,))
    arquivos.remover(m["imagem_url"], cur)
    return {"message": f"Vale “{m['nome']}” excluído."}


def medir(conteudo: bytes) -> tuple[int, int]:
    """Largura e altura da arte como o NAVEGADOR a mostra.

    ⚠️ Foto de celular vem deitada com uma marca de rotação (EXIF). O navegador gira e o PDF não:
    sem isto, a tela e o papel teriam proporções trocadas.
    """
    try:
        with Image.open(BytesIO(conteudo)) as img:
            largura, altura = img.size
            girada = img.getexif().get(0x0112) in (5, 6, 7, 8)
    except Image.DecompressionBombError:
        largura, altura, girada = LIMITE_PIXELS, 2, False
    if largura * altura > LIMITE_PIXELS:
        raise HTTPException(status_code=400,
                            detail="A imagem tem pixels demais (máximo de 40 milhões). Reduza-a e envie de novo.")
    return (altura, largura) if girada else (largura, altura)


def guardar_imagem(cur, id_unidade: int, id_modelo: int, conteudo: bytes, tipo: str,
                   extensao: str, medidas: tuple[int, int]) -> dict:
    """Troca a arte. Gravar a nova, apontar para ela e apagar a velha: uma transação só."""
    antes = obter(cur, id_unidade, id_modelo, travar=True)
    url = arquivos.gravar(cur, conteudo, tipo, extensao, f"vale-{id_modelo}")
    cur.execute("""UPDATE vale_modelos SET imagem_url = %s, imagem_largura = %s,
                                           imagem_altura = %s, atualizado_em = now()
                    WHERE id = %s""", (url, *medidas, id_modelo))
    arquivos.remover(antes["imagem_url"], cur)
    return obter(cur, id_unidade, id_modelo)


# 🔑 (09/12/2026, "a emissão do vale está muito lenta para gerar o PDF") A arte ia para o PDF como PIXELS CRUS
# (a imagem PIL vira um fluxo Flate do bitmap inteiro): 1280 px davam 1,2 s e 2,4 MB; uma arte de gráfica (3508 px),
# 6,6 s e 13 MB — de CPU no servidor e de download no celular. Agora vai como JPEG, no máximo a 300 dpi no tamanho
# impresso (mais que isso a impressora não usa): 0,2 s / 0,3 MB e 0,8 s / 0,45 MB. E a arte pronta fica em memória
# por conteúdo, para o segundo vale do mesmo modelo nem refazer a conversão.
_DPI_DA_ARTE = 300
_QUALIDADE_DA_ARTE = 92
_ARTES_PRONTAS: dict[tuple[str, float], bytes] = {}


def _fundo(conteudo: bytes, largura_mm: float | None = None) -> ImageReader:
    chave = (hashlib.sha1(conteudo).hexdigest(), float(largura_mm or 0))
    pronta = _ARTES_PRONTAS.get(chave)
    if pronta is None:
        with Image.open(BytesIO(conteudo)) as crua:
            img = ImageOps.exif_transpose(crua).convert("RGBA")
        # A transparência vira branco, que é a cor do papel.
        fundo = Image.new("RGB", img.size, "white")
        fundo.paste(img, mask=img.getchannel("A"))
        if largura_mm:
            limite = round(float(largura_mm) / 25.4 * _DPI_DA_ARTE)
            if fundo.width > limite:
                fundo = fundo.resize((limite, max(1, round(fundo.height * limite / fundo.width))), Image.LANCZOS)
        saida = BytesIO()
        fundo.save(saida, "JPEG", quality=_QUALIDADE_DA_ARTE, optimize=True)
        pronta = saida.getvalue()
        if len(_ARTES_PRONTAS) >= 16:  # poucos modelos; o teto só evita crescer sem fim
            _ARTES_PRONTAS.pop(next(iter(_ARTES_PRONTAS)))
        _ARTES_PRONTAS[chave] = pronta
    # ⚠️ Um leitor novo a cada PDF: o ImageReader guarda posição de leitura e não é para dividir entre pedidos.
    return ImageReader(BytesIO(pronta))


def _medidas(m: dict) -> tuple[float, float]:
    largura = float(m["largura_mm"]) * mm
    return largura, largura * m["imagem_altura"] / m["imagem_largura"]


def _cartao(c, m: dict, fundo: ImageReader, valores: dict[str, str], x0: float, y0: float,
            linhas: bool = False, cartao_em_branco: bool = False) -> None:
    """Um cartão com o canto de baixo, à esquerda, em (x0, y0).

    🔑 O vale, a prova e os cartões em branco passam TODOS por aqui: a prova só serve se for igual
    ao impresso. Com `linhas`, a informação sem texto ganha uma linha fina para escrever à mão,
    na largura e na altura da letra que o cadastro deu a ela.
    """
    largura, altura = _medidas(m)
    c.drawImage(fundo, x0, y0, width=largura, height=altura)
    for campo in m["campos"]:
        # O texto livre sai igual em todo vale (e na prova, e no cartão em branco).
        texto = (campo.get("texto") or "") if campo["campo"].startswith("TEXTO") else (valores.get(campo["campo"]) or "")
        tamanho = campo["tamanho"] / 100 * altura
        caixa = campo["largura"] / 100 * largura
        base = y0 + altura - campo["y"] / 100 * altura - _BASE * tamanho
        x = x0 + campo["x"] / 100 * largura
        fonte = _FONTES[(campo["fonte"], bool(campo["negrito"]))]
        if not texto:
            # No cartão em branco, a validade traz o "Usar até:" impresso, e a linha vem depois dele.
            rotulo = _ROTULOS_DO_CARTAO.get(campo["campo"], "") if cartao_em_branco else ""
            inicio = x
            if rotulo:
                t = min(tamanho, tamanho * 0.5 * caixa / stringWidth(rotulo, fonte, tamanho))
                c.setFont(fonte, t)
                c.setFillColor(HexColor(campo["cor"]))
                c.drawString(x, base, rotulo)
                inicio = x + stringWidth(rotulo + " ", fonte, t)
            if linhas:
                c.saveState()
                c.setStrokeColor(HexColor(campo["cor"]), alpha=0.55)
                c.setLineWidth(0.6)
                c.line(inicio, base - 0.12 * tamanho, x + caixa, base - 0.12 * tamanho)
                c.restoreState()
            continue
        ocupa = stringWidth(texto, fonte, tamanho)
        if ocupa > caixa:  # nome comprido encolhe em vez de sair da caixa
            tamanho, ocupa = tamanho * caixa / ocupa, caixa
        if campo["alinhamento"] == "CENTRO":
            x += (caixa - ocupa) / 2
        elif campo["alinhamento"] == "DIREITA":
            x += caixa - ocupa
        c.setFont(fonte, tamanho)
        c.setFillColor(HexColor(campo["cor"]))
        c.drawString(x, base, texto)


# A folha A4 dos cartões em lote: margem e espaço entre eles, para a tesoura.
_A4 = (210 * mm, 297 * mm)
_MARGEM = 8 * mm
_VAO = 4 * mm


def por_folha_a4(m: dict) -> tuple[int, int, bool]:
    """Quantos cartões cabem numa A4: (colunas, linhas, deitada?). Escolhe a posição que cabe mais."""
    largura, altura = _medidas(m)
    melhor = (0, 0, False)
    for deitada in (False, True):
        fl, fa = (_A4[1], _A4[0]) if deitada else _A4
        cols = int((fl - 2 * _MARGEM + _VAO) // (largura + _VAO))
        lins = int((fa - 2 * _MARGEM + _VAO) // (altura + _VAO))
        if cols * lins > melhor[0] * melhor[1]:
            melhor = (cols, lins, deitada)
    return melhor


def cartoes_pdf(m: dict, conteudo: bytes, valores: dict[str, str], quantidade: int, folha: str,
                linhas: bool) -> bytes:
    """Vários cartões do modelo, para preencher à mão (pedido do dono, 02/12/2026).

    ⚠️ Sem código e sem data, de propósito: o código nasce na confirmação do pagamento, e o caixa o
    copia para o cartão. Um cartão em branco não vale nada sem um vale emitido no sistema.
    """
    largura, altura = _medidas(m)
    fundo = _fundo(conteudo, m["largura_mm"])
    saida = BytesIO()
    if folha == "A4":
        cols, lins, deitada = por_folha_a4(m)
        if not cols * lins:
            raise HTTPException(status_code=409, detail="Este cartão é maior que a folha A4. Use um por folha.")
        pagina = (_A4[1], _A4[0]) if deitada else _A4
        c = canvas.Canvas(saida, pagesize=pagina)
        c.setTitle(f"Cartões — {m['nome']}")
        # Centraliza o bloco de cartões na folha.
        bloco_l = cols * largura + (cols - 1) * _VAO
        bloco_a = lins * altura + (lins - 1) * _VAO
        x_ini = (pagina[0] - bloco_l) / 2
        y_topo = (pagina[1] + bloco_a) / 2
        for i in range(quantidade):
            n = i % (cols * lins)
            if i and not n:
                c.showPage()
            x = x_ini + (n % cols) * (largura + _VAO)
            y = y_topo - (n // cols + 1) * altura - (n // cols) * _VAO
            _cartao(c, m, fundo, valores, x, y, linhas, cartao_em_branco=True)
            # A linha de corte: um contorno cinza bem claro, por fora do cartão.
            c.saveState()
            c.setStrokeColor(HexColor("#9A9A9A"), alpha=0.6)
            c.setLineWidth(0.3)
            c.rect(x, y, largura, altura)
            c.restoreState()
        c.showPage()
    else:
        c = canvas.Canvas(saida, pagesize=(largura, altura))
        c.setTitle(f"Cartões — {m['nome']}")
        for _ in range(quantidade):
            _cartao(c, m, fundo, valores, 0, 0, linhas, cartao_em_branco=True)
            c.showPage()
    c.save()
    return saida.getvalue()


def pdf(m: dict, conteudo: bytes, valores: dict[str, str], prova: bool) -> bytes:
    """O vale no tamanho do papel: a arte inteira e as variáveis nas posições do cadastro.

    🔑 A emissão usa ESTA função, com os dados do vale: a prova só serve se for igual ao
    impresso. ⚠️ `prova=True` carimba a folha, para ela não circular como vale de verdade.
    """
    largura, altura = _medidas(m)
    saida = BytesIO()
    c = canvas.Canvas(saida, pagesize=(largura, altura))
    c.setTitle(f"{'Prova — ' if prova else ''}{m['nome']}")
    _cartao(c, m, _fundo(conteudo, m["largura_mm"]), valores, 0, 0)
    if prova:
        carimbo = "PROVA — SEM VALOR"
        c.saveState()
        c.setFillColor(HexColor("#B3261E"), alpha=0.28)
        tamanho = 0.8 * largura / stringWidth(carimbo, "Helvetica-Bold", 1)
        tamanho = min(tamanho, altura * 0.3)
        c.translate(largura / 2, altura / 2)
        c.rotate(12)
        c.setFont("Helvetica-Bold", tamanho)
        c.drawCentredString(0, -tamanho / 3, carimbo)
        c.restoreState()
    c.showPage()
    c.save()
    return saida.getvalue()
