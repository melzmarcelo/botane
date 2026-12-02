"""Pix estático com valor: o "copia e cola" e o QR (BR Code do Banco Central).

🔑 Vales vendidos pelo site (pedido do dono, 02/12/2026): o cliente paga na chave que a loja
configurou. O código já leva o VALOR e um identificador do vale (`txid`), então o cliente não digita
nada e a loja acha o pagamento no extrato.

⚠️ **O sistema não vê o pagamento**: é Pix estático, sem banco integrado. Quem confere é a loja,
pelo comprovante que o cliente envia e pelo extrato.

Formato (EMV/BR Code): cada campo é ID (2) + tamanho (2) + valor; o último é o CRC16 de tudo.
"""

import re
import unicodedata
from decimal import Decimal

from fastapi import HTTPException

TIPOS = {"CPF": "CPF", "CNPJ": "CNPJ", "TELEFONE": "Telefone", "EMAIL": "E-mail", "ALEATORIA": "Chave aleatória"}
_ALEATORIA = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
# O padrão aceita até 25 no nome e 15 na cidade; passar disso faz o banco recusar o QR.
MAX_RECEBEDOR = 25
MAX_CIDADE = 15


def _digitos(v: str) -> str:
    return "".join(c for c in v if c.isdigit())


def normalizar_chave(tipo: str, chave: str) -> str:
    """A chave como o Pix a espera, ou 422 dizendo o que está errado."""
    bruta = (chave or "").strip()
    if tipo == "CPF":
        d = _digitos(bruta)
        if len(d) != 11:
            raise HTTPException(status_code=422, detail="O CPF da chave Pix precisa ter 11 números.")
        return d
    if tipo == "CNPJ":
        d = _digitos(bruta)
        if len(d) != 14:
            raise HTTPException(status_code=422, detail="O CNPJ da chave Pix precisa ter 14 números.")
        return d
    if tipo == "TELEFONE":
        d = _digitos(bruta)
        if len(d) in (10, 11):
            d = "55" + d
        if len(d) not in (12, 13) or not d.startswith("55"):
            raise HTTPException(status_code=422, detail="O telefone da chave Pix precisa ter DDD e número.")
        return "+" + d
    if tipo == "EMAIL":
        e = bruta.lower()
        if not _EMAIL.match(e) or len(e) > 77:
            raise HTTPException(status_code=422, detail="O e-mail da chave Pix não parece válido.")
        return e
    if tipo == "ALEATORIA":
        a = bruta.lower()
        if not _ALEATORIA.match(a):
            raise HTTPException(status_code=422,
                                detail="A chave aleatória tem 36 caracteres, no formato do banco "
                                       "(xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx).")
        return a
    raise HTTPException(status_code=422, detail="Escolha o tipo da chave Pix.")


def texto_do_pix(v: str, limite: int) -> str:
    """Sem acento e só o que o padrão aceita (o QR com "ç" é recusado por vários bancos)."""
    simples = unicodedata.normalize("NFKD", v or "").encode("ascii", "ignore").decode()
    simples = re.sub(r"[^A-Za-z0-9 .\-]", "", simples)
    return " ".join(simples.split())[:limite].strip()


def _campo(id_: str, valor: str) -> str:
    return f"{id_}{len(valor):02d}{valor}"


def _crc16(texto: str) -> str:
    """CRC16-CCITT (polinômio 0x1021, início 0xFFFF), o que o BR Code pede."""
    crc = 0xFFFF
    for b in texto.encode():
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) if crc & 0x8000 else (crc << 1)
            crc &= 0xFFFF
    return f"{crc:04X}"


def copia_e_cola(chave: str, recebedor: str, cidade: str, valor: Decimal, txid: str) -> str:
    """O código que o cliente cola no app do banco (e que o QR carrega)."""
    conta = _campo("00", "br.gov.bcb.pix") + _campo("01", chave)
    ident = re.sub(r"[^A-Za-z0-9]", "", txid)[:25] or "***"
    corpo = (_campo("00", "01")
             + _campo("26", conta)
             + _campo("52", "0000")
             + _campo("53", "986")
             + _campo("54", f"{valor:.2f}")
             + _campo("58", "BR")
             + _campo("59", texto_do_pix(recebedor, MAX_RECEBEDOR) or "RECEBEDOR")
             + _campo("60", texto_do_pix(cidade, MAX_CIDADE) or "CIDADE")
             + _campo("62", _campo("05", ident))
             + "6304")
    return corpo + _crc16(corpo)
