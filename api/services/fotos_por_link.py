"""Foto de produto por LINK, e em lote por pasta do Google Drive ou ZIP (04/12/2026).

🔑 **Pedido do dono:** *"a ferramenta enviar_foto_do_produto só aceita a imagem em
imagem_base64. Mesmo uma foto reduzida vira 70 a 110 mil caracteres, que o Claude
precisa repetir sem nenhum erro"* — e havia 158 produtos sem foto no Cardápio Botané.
O link resolve: o modelo escreve uma URL curta, e quem lê os bytes é o servidor.

⚠️ **Baixar o que alguém aponta é a porta clássica de SSRF.** Só https; o endereço é
resolvido e recusado quando não é público (rede interna, loopback, metadados da nuvem
em 169.254.x) — a cada redirecionamento, porque o primeiro salto pode ser legítimo e
o segundo apontar para dentro. Com `DEBUG` (só em casa) o loopback e o http passam,
para a suíte de fumaça poder servir os arquivos ela mesma.

⚠️ **Tamanho limitado DURANTE o download**, não depois: um link para um arquivo de
2 GB não pode encher a memória antes de alguém conferir.
"""

from __future__ import annotations

import html as html_mod
import ipaddress
import os
import re
import socket
import tempfile
import threading
import unicodedata
import zipfile
from dataclasses import dataclass, field
from io import BytesIO
from typing import Callable
from urllib.parse import parse_qs, urljoin, urlparse

import httpx
from fastapi import HTTPException

import arquivos
import config

# O que o cardápio precisa: 1200 px no lado maior é o dobro da maior largura que a tela
# pede numa coluna, e a rota `redimensionada` serve o resto.
LADO_MAIOR = 1200
# A foto crua do celular passa fácil dos 2 MB: aceita-se até 15 MB e reduz-se aqui.
LIMITE_IMAGEM = 15 * 1024 * 1024
# ⚠️ O ZIP vai para o DISCO (temporário), não para a memória: 158 fotos de celular passam
# de 500 MB, e a instância do App Platform tem pouca RAM.
LIMITE_ZIP = 300 * 1024 * 1024
# ⚠️ Bomba de descompressão: 60 MP cobre a câmera de 50 MP e para o PNG de 20.000 × 20.000.
LIMITE_PIXELS = 60_000_000
EXTENSOES_IMAGEM = {".jpg", ".jpeg", ".png", ".webp"}
_REDIRECIONAMENTOS = 6
_CABECALHOS = {"User-Agent": "Mozilla/5.0 (compatible; Botane/1.0; fotos de produto)"}

MSG_COMPARTILHAMENTO = ("Se o arquivo é do Google Drive, confira se o compartilhamento está "
                        "como \"Qualquer pessoa com o link\".")


# ---------------------------------------------------------------------------
# Google Drive
# ---------------------------------------------------------------------------

_HOSTS_DRIVE = {"drive.google.com", "docs.google.com", "drive.usercontent.google.com"}


@dataclass
class LinkDrive:
    tipo: str                 # "arquivo" ou "pasta"
    id: str
    resourcekey: str | None = None


def link_do_drive(url: str) -> LinkDrive | None:
    """Reconhece os formatos de link do Drive; `None` quando não é do Drive.

    `…/file/d/ID/view?usp=sharing`, `…/open?id=ID`, `…/uc?id=ID&export=download`,
    `…/drive/folders/ID`, `…/drive/u/0/folders/ID`, `…/embeddedfolderview?id=ID`.
    ⚠️ Os links antigos levam `resourcekey`, sem o qual o Google responde 404 mesmo com
    o arquivo público — ele segue junto.
    """
    p = urlparse((url or "").strip())
    if (p.hostname or "").lower() not in _HOSTS_DRIVE:
        return None
    q = parse_qs(p.query)
    rk = (q.get("resourcekey") or [None])[0]
    if m := re.search(r"/folders/([\w-]{10,})", p.path):
        return LinkDrive("pasta", m.group(1), rk)
    if m := re.search(r"/file/d/([\w-]{10,})", p.path):
        return LinkDrive("arquivo", m.group(1), rk)
    ident = (q.get("id") or [None])[0]
    if ident and re.fullmatch(r"[\w-]{10,}", ident):
        if "folderview" in p.path:
            return LinkDrive("pasta", ident, rk)
        return LinkDrive("arquivo", ident, rk)
    return None


def download_do_drive(link: LinkDrive) -> str:
    """O link de download direto. `confirm=t` pula o aviso de "não verificado por vírus"."""
    url = (f"https://drive.usercontent.google.com/download?id={link.id}"
           f"&export=download&confirm=t")
    if link.resourcekey:
        url += f"&resourcekey={link.resourcekey}"
    return url


def link_direto(url: str) -> str:
    """O link que entrega os bytes: o do Drive é convertido, o resto passa como veio."""
    d = link_do_drive(url)
    if d and d.tipo == "pasta":
        raise HTTPException(status_code=400,
                            detail="Esse link é de uma PASTA. Para uma foto só, mande o link "
                                   "do arquivo; para a pasta inteira, use a importação em lote.")
    return download_do_drive(d) if d else url.strip()


def _ler_pasta_html(texto: str) -> tuple[list[tuple[str, str]], int]:
    """`([(nome, id_arquivo)], subpastas)` da página `embeddedfolderview` do Drive.

    Cada entrada é um `<div class="flip-entry" id="entry-ID">` com o título em
    `flip-entry-title`; subpasta tem link para `/drive/folders/`. ⚠️ É HTML do Google, sem
    contrato: se mudar, a lista vem vazia e a mensagem manda usar o ZIP.
    """
    itens: list[tuple[str, str]] = []
    subpastas = 0
    for bloco in re.split(r'(?=<div class="flip-entry")', texto)[1:]:
        m_id = re.search(r'id="entry-([\w-]{10,})"', bloco)
        m_nome = re.search(r'class="flip-entry-title"[^>]*>(.*?)</div>', bloco, re.S)
        if not m_id or not m_nome:
            continue
        if "/folders/" in bloco:
            subpastas += 1
            continue
        nome = html_mod.unescape(re.sub(r"<[^>]+>", "", m_nome.group(1))).strip()
        if nome:
            itens.append((nome, m_id.group(1)))
    return itens, subpastas


# ---------------------------------------------------------------------------
# Download com guarda
# ---------------------------------------------------------------------------

def _conferir_destino(url: str) -> None:
    p = urlparse(url)
    em_casa = config.DEBUG
    if p.scheme != "https" and not (em_casa and p.scheme == "http"):
        raise HTTPException(status_code=400, detail="O link precisa começar com https://.")
    host = p.hostname
    if not host:
        raise HTTPException(status_code=400, detail="Link inválido.")
    try:
        infos = socket.getaddrinfo(host, p.port or (443 if p.scheme == "https" else 80),
                                   proto=socket.IPPROTO_TCP)
    except (socket.gaierror, UnicodeError):
        raise HTTPException(status_code=400, detail=f"Não encontrei o endereço {host}.")
    for info in infos:
        ip = ipaddress.ip_address(str(info[4][0]).split("%")[0])
        if ip.is_global and not ip.is_multicast:
            continue
        if em_casa and ip.is_loopback:
            continue
        raise HTTPException(status_code=400,
                            detail="Esse link aponta para um endereço interno — não é aceito.")


def baixar(url: str, limite: int, destino=None) -> tuple[bytes, str]:
    """Baixa `url` com no máximo `limite` bytes. Devolve `(conteúdo, content-type)`.

    Com `destino` (arquivo aberto), grava nele e devolve `b""` — é o caminho do ZIP.
    ⚠️ Redirecionamento seguido À MÃO, conferindo cada destino (o Drive sempre redireciona).
    """
    atual = url
    with httpx.Client(timeout=httpx.Timeout(25.0, connect=10.0), follow_redirects=False,
                      headers=_CABECALHOS) as cliente:
        for _ in range(_REDIRECIONAMENTOS):
            _conferir_destino(atual)
            try:
                with cliente.stream("GET", atual) as r:
                    if r.status_code in (301, 302, 303, 307, 308) and r.headers.get("location"):
                        atual = urljoin(atual, r.headers["location"])
                        continue
                    if r.status_code in (401, 403, 404):
                        raise HTTPException(status_code=400,
                                            detail=f"O link respondeu {r.status_code} (sem acesso "
                                                   f"ou não existe). {MSG_COMPARTILHAMENTO}")
                    if r.status_code >= 400:
                        raise HTTPException(status_code=400,
                                            detail=f"O link respondeu {r.status_code}.")
                    declarado = r.headers.get("content-length")
                    if declarado and declarado.isdigit() and int(declarado) > limite:
                        raise HTTPException(status_code=413,
                                            detail=f"O arquivo do link passa de "
                                                   f"{limite // (1024 * 1024)} MB.")
                    tipo = r.headers.get("content-type", "")
                    total = 0
                    partes: list[bytes] = []
                    for pedaco in r.iter_bytes(64 * 1024):
                        total += len(pedaco)
                        if total > limite:
                            raise HTTPException(status_code=413,
                                                detail=f"O arquivo do link passa de "
                                                       f"{limite // (1024 * 1024)} MB.")
                        if destino is not None:
                            destino.write(pedaco)
                        else:
                            partes.append(pedaco)
                    return b"".join(partes), tipo
            except httpx.TimeoutException:
                raise HTTPException(status_code=400, detail="O link demorou demais para responder.")
            except httpx.HTTPError as e:
                raise HTTPException(status_code=400,
                                    detail=f"Não consegui baixar o link ({type(e).__name__}).")
    raise HTTPException(status_code=400, detail="O link redireciona vezes demais.")


# ---------------------------------------------------------------------------
# A imagem: conferir e reduzir
# ---------------------------------------------------------------------------

def preparar_imagem(conteudo: bytes) -> tuple[bytes, str, str, bool]:
    """`(bytes, tipo, extensão, reduzida)` — PNG, JPG ou WEBP, até 1200 px e 2 MB.

    🔑 Imagem que já cabe (lado ≤ 1200 e ≤ 2 MB) é guardada COMO VEIO: reencodar perderia
    qualidade sem ganho. A que não cabe vira JPEG 85 (ou WEBP, se tem transparência —
    o JPEG pintaria o fundo de preto), já virada pela orientação do EXIF.
    """
    from PIL import Image, ImageOps

    if not conteudo:
        raise HTTPException(status_code=400, detail="O link entregou um arquivo vazio.")
    inicio = conteudo[:200].lstrip().lower()
    if inicio.startswith((b"<!doctype", b"<html")) or b"<html" in inicio:
        raise HTTPException(status_code=400,
                            detail="O link entregou uma página, não uma imagem. "
                                   + MSG_COMPARTILHAMENTO)
    try:
        img = Image.open(BytesIO(conteudo))
        formato = img.format
        if img.width * img.height > LIMITE_PIXELS:
            raise HTTPException(status_code=400,
                                detail=f"Imagem grande demais ({img.width} × {img.height} px).")
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=400,
                            detail="O link não entregou uma imagem (PNG, JPG ou WEBP).")
    tipo = arquivos._FORMATOS.get(formato or "")
    if not tipo:
        raise HTTPException(status_code=400,
                            detail=f"Formato {formato or 'desconhecido'} não aceito. "
                                   "Use PNG, JPG ou WEBP.")
    if max(img.size) <= LADO_MAIOR and len(conteudo) <= arquivos.LIMITE_BYTES:
        try:
            img.verify()
        except Exception:
            raise HTTPException(status_code=400, detail="A imagem do link está corrompida.")
        return conteudo, tipo, arquivos.TIPOS[tipo], False

    try:
        img.load()
        img = ImageOps.exif_transpose(img)
        img.thumbnail((LADO_MAIOR, LADO_MAIOR), Image.Resampling.LANCZOS)
    except Exception:
        raise HTTPException(status_code=400, detail="A imagem do link está corrompida.")
    transparente = img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info)
    for qualidade in (85, 75, 65):
        buf = BytesIO()
        if transparente:
            img.convert("RGBA").save(buf, "WEBP", quality=qualidade, method=4)
            tipo = "image/webp"
        else:
            img.convert("RGB").save(buf, "JPEG", quality=qualidade, optimize=True,
                                    progressive=True)
            tipo = "image/jpeg"
        if buf.tell() <= arquivos.LIMITE_BYTES:
            return buf.getvalue(), tipo, arquivos.TIPOS[tipo], True
    raise HTTPException(status_code=413, detail="A imagem não coube em 2 MB nem reduzida.")


def nome_do_link(url: str) -> str | None:
    """O nome do arquivo no fim do caminho (o do Drive não tem: fica `None`)."""
    if link_do_drive(url):
        return None
    nome = os.path.basename(urlparse(url).path)
    return nome[:255] or None


def imagem_do_link(url: str) -> tuple[bytes, str, str, bool]:
    """Baixa, confere e reduz a foto de UM link (o caminho de `enviar_foto_do_produto`)."""
    conteudo, _tipo = baixar(link_direto(url), LIMITE_IMAGEM)
    return preparar_imagem(conteudo)


# ---------------------------------------------------------------------------
# Nome do arquivo × nome do produto
# ---------------------------------------------------------------------------

def chave_do_nome(texto: str | None) -> str:
    """Sem acento, maiúsculas, e qualquer coisa que não é letra ou número vira um espaço.

    `"Croissant_Créme - 2.jpg"` sem a extensão e `"CROISSANT CRÉME 2"` dão a mesma chave.
    """
    s = unicodedata.normalize("NFKD", texto or "")
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^0-9A-Za-z]+", " ", s).strip().upper()


def chave_do_arquivo(nome: str) -> str:
    base = re.split(r"[\\/]", nome)[-1]
    raiz, ext = os.path.splitext(base)
    return chave_do_nome(raiz if ext and len(ext) <= 5 else base)


def e_imagem_pelo_nome(nome: str) -> bool:
    return os.path.splitext(nome)[1].lower() in EXTENSOES_IMAGEM


# ---------------------------------------------------------------------------
# A fonte do lote: pasta do Drive ou ZIP
# ---------------------------------------------------------------------------

@dataclass
class ArquivoDaFonte:
    nome: str
    obter: Callable[[], bytes]


@dataclass
class Fonte:
    tipo: str                                   # "pasta_drive" ou "zip"
    arquivos: list[ArquivoDaFonte] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    _temporario: object = None

    def __enter__(self) -> "Fonte":
        return self

    def __exit__(self, *_exc) -> None:
        if self._temporario is not None:
            try:
                self._temporario.close()
            except Exception:
                pass


def _nome_no_zip(info: zipfile.ZipInfo) -> str:
    """⚠️ ZIP do Windows grava o nome em cp437 sem a marca de UTF-8: "Créme" chegaria
    como "CrÃ©me". Tenta reler como UTF-8 antes de aceitar o que o `zipfile` decodificou."""
    if info.flag_bits & 0x800:
        return info.filename
    try:
        return info.filename.encode("cp437").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return info.filename


def _fonte_zip(temporario) -> Fonte:
    try:
        z = zipfile.ZipFile(temporario)
    except zipfile.BadZipFile:
        raise HTTPException(status_code=400, detail="O arquivo do link não é um ZIP válido.")
    fonte = Fonte("zip", _temporario=temporario)
    # ⚠️ O `ZipFile` não aguenta duas leituras ao mesmo tempo no mesmo arquivo, e o lote
    # baixa em paralelo: a leitura do ZIP é uma de cada vez (é disco, é rápida).
    trava = threading.Lock()

    def ler(i: zipfile.ZipInfo) -> bytes:
        with trava:
            return z.read(i)

    ignorados = 0
    for info in z.infolist():
        nome = _nome_no_zip(info)
        base = re.split(r"[\\/]", nome)[-1]
        if info.is_dir() or nome.startswith("__MACOSX") or not base or base.startswith("."):
            continue
        if info.file_size > LIMITE_IMAGEM:
            # Entra na lista e falha sozinho — o resto do lote segue.
            def grande(n=base):
                raise HTTPException(status_code=413, detail=f"{n} passa de 15 MB.")
            fonte.arquivos.append(ArquivoDaFonte(base, grande))
            continue
        if not e_imagem_pelo_nome(base):
            ignorados += 1
            continue
        fonte.arquivos.append(ArquivoDaFonte(base, lambda i=info: ler(i)))
    if ignorados:
        fonte.avisos.append(f"{ignorados} arquivo(s) do ZIP não são imagem (JPG, PNG ou WEBP) "
                            "e ficaram de fora.")
    return fonte


def _fonte_pasta(link: LinkDrive) -> Fonte:
    url = f"https://drive.google.com/embeddedfolderview?id={link.id}"
    if link.resourcekey:
        url += f"&resourcekey={link.resourcekey}"
    conteudo, _ = baixar(url, 5 * 1024 * 1024)
    itens, subpastas = _ler_pasta_html(conteudo.decode("utf-8", "replace"))
    if not itens:
        raise HTTPException(status_code=400,
                            detail="Não consegui ler a pasta do Drive (vazia, ou sem "
                                   "compartilhamento \"Qualquer pessoa com o link\"). "
                                   "Alternativa: baixe a pasta como ZIP, suba o ZIP no Drive "
                                   "e mande o link dele.")
    fonte = Fonte("pasta_drive")
    ignorados = 0
    for nome, ident in itens:
        if not e_imagem_pelo_nome(nome):
            ignorados += 1
            continue
        alvo = download_do_drive(LinkDrive("arquivo", ident, None))
        fonte.arquivos.append(
            ArquivoDaFonte(nome, lambda u=alvo: baixar(u, LIMITE_IMAGEM)[0]))
    if subpastas:
        fonte.avisos.append(f"{subpastas} subpasta(s) ignorada(s): só as fotos soltas na "
                            "pasta entram.")
    if ignorados:
        fonte.avisos.append(f"{ignorados} arquivo(s) da pasta não são imagem (JPG, PNG ou "
                            "WEBP) e ficaram de fora.")
    return fonte


def abrir_fonte(link: str) -> Fonte:
    """A pasta do Drive ou o ZIP (do Drive ou de qualquer https). Use com `with`."""
    link = (link or "").strip()
    d = link_do_drive(link)
    if d and d.tipo == "pasta":
        return _fonte_pasta(d)
    alvo = download_do_drive(d) if d else link
    temporario = tempfile.TemporaryFile()
    try:
        baixar(alvo, LIMITE_ZIP, destino=temporario)
        temporario.seek(0)
        if temporario.read(4) != b"PK\x03\x04":
            raise HTTPException(status_code=400,
                                detail="O link não é de uma pasta do Google Drive nem de um "
                                       "arquivo ZIP. " + MSG_COMPARTILHAMENTO)
        temporario.seek(0)
        return _fonte_zip(temporario)
    except Exception:
        temporario.close()
        raise
