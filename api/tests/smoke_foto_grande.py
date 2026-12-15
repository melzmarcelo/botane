"""Foto grande do celular nas telas (15/12/2026, pedido do dono).

    python tests/smoke_foto_grande.py

Não toca no banco nem precisa da 9200: confere `arquivos.ler_enviada`, a porta de todas as fotos enviadas pela tela.
- Foto de câmera (4000 × 3000, mais de 2 MB) é aceita e REDUZIDA (lado maior 1200, cabe nos 2 MB).
- Foto pequena passa como veio (sem reencodar).
- PNG grande com transparência continua transparente (vira WEBP).
- Acima de 15 MB, recusa. Limite próprio (a arte do vale) não reduz nada.
"""

import asyncio
import os
import sys
from io import BytesIO

sys.path.insert(0, ".")

from fastapi import HTTPException, UploadFile  # noqa: E402
from PIL import Image  # noqa: E402
from starlette.datastructures import Headers  # noqa: E402

import arquivos  # noqa: E402

ok = 0
falhas: list[str] = []


def checar(nome, condicao, detalhe=""):
    global ok
    if condicao:
        ok += 1
        print(f"  ok   {nome}")
    else:
        falhas.append(nome)
        print(f"  FALHA {nome} {detalhe}")


def arquivo(conteudo: bytes, tipo: str) -> UploadFile:
    return UploadFile(BytesIO(conteudo), filename="foto", headers=Headers({"content-type": tipo}))


def ler(conteudo: bytes, tipo: str, **kw):
    return asyncio.run(arquivos.ler_enviada(arquivo(conteudo, tipo), **kw))


def foto_de_camera(largura=4000, altura=3000, qualidade=95) -> bytes:
    img = Image.frombytes("RGB", (largura, altura), os.urandom(largura * altura * 3))
    buf = BytesIO()
    img.save(buf, "JPEG", quality=qualidade)
    return buf.getvalue()


grande = foto_de_camera()
print(f"foto de câmera: {len(grande) / 1024 / 1024:.1f} MB")
checar("a foto de teste passa dos 2 MB", len(grande) > arquivos.LIMITE_BYTES)
conteudo, tipo, ext = ler(grande, "image/jpeg")
with Image.open(BytesIO(conteudo)) as img:
    lado = max(img.size)
checar("aceita e reduz: cabe nos 2 MB", len(conteudo) <= arquivos.LIMITE_BYTES, len(conteudo))
checar("lado maior 1200 px", lado == 1200, lado)
checar("sai em JPEG", tipo == "image/jpeg" and ext, (tipo, ext))

pequena = foto_de_camera(800, 600, 80)
conteudo, tipo, _ = ler(pequena, "image/jpeg")
checar("a pequena passa como veio", conteudo == pequena)

# Uma imagem "de verdade" (suave, como foto), com transparência: ruído pequeno ampliado.
png = Image.frombytes("RGBA", (300, 300), os.urandom(300 * 300 * 4)).resize((1800, 1800), Image.Resampling.BICUBIC)
buf = BytesIO()
png.save(buf, "PNG")
print(f"png: {buf.tell() / 1024 / 1024:.1f} MB")
conteudo, tipo, _ = ler(buf.getvalue(), "image/png")
with Image.open(BytesIO(conteudo)) as img:
    checar("PNG grande transparente vira WEBP com transparência", tipo == "image/webp" and img.mode == "RGBA",
           (tipo, img.mode))

try:
    ler(b"\xff\xd8" + os.urandom(16 * 1024 * 1024), "image/jpeg")
    checar("acima de 15 MB recusa", False)
except HTTPException as e:
    checar("acima de 15 MB recusa", e.status_code == 413 and "15 MB" in e.detail, e.detail)

oito = 8 * 1024 * 1024
media = foto_de_camera(2000, 1300)
conteudo, _, _ = ler(media, "image/jpeg", limite=oito)
checar("limite próprio (arte do vale) não reduz", len(media) > arquivos.LIMITE_BYTES and conteudo == media, len(media))

print(f"\n{ok} ok, {len(falhas)} falha(s)")
sys.exit(1 if falhas else 0)
