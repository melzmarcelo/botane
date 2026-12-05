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


def da_loja(cur, id_unidade: int) -> dict:
    """🔑 189: a chave Pix do CADASTRO DA LOJA — a única, para o vale-presente e para os pedidos pelo app.

    Devolve sempre as quatro chaves (`tipo_chave`, `chave_pix`, `recebedor`, `cidade`), nulas quando faltam.
    """
    cur.execute("""SELECT pix_tipo_chave AS tipo_chave, pix_chave AS chave_pix, pix_recebedor AS recebedor,
                          pix_cidade AS cidade FROM unidades WHERE id = %s""", (id_unidade,))
    r = cur.fetchone()
    return dict(r) if r else {"tipo_chave": None, "chave_pix": None, "recebedor": None, "cidade": None}


def completa(c: dict | None) -> bool:
    """O Pix só funciona com a chave, o nome de quem recebe e a cidade (o QR sem os dois é recusado)."""
    return bool(c and c.get("chave_pix") and texto_do_pix(c.get("recebedor") or "", MAX_RECEBEDOR)
                and texto_do_pix(c.get("cidade") or "", MAX_CIDADE))


def conferir_da_loja(d: dict) -> dict:
    """Confere os campos `pix_*` que o cadastro da loja enviou; devolve com a chave normalizada.

    ⚠️ Só confere o que veio: um PUT parcial sem os campos do Pix não mexe neles.
    """
    d = dict(d)
    if "pix_chave" in d or "pix_tipo_chave" in d:
        chave = (d.get("pix_chave") or "").strip()
        if chave:
            d["pix_chave"] = normalizar_chave(d.get("pix_tipo_chave") or "", chave)
        else:
            d["pix_chave"] = None
            d["pix_tipo_chave"] = d.get("pix_tipo_chave") or None
    for campo, limite, rotulo in (("pix_recebedor", MAX_RECEBEDOR, "O nome de quem recebe o Pix"),
                                  ("pix_cidade", MAX_CIDADE, "A cidade do Pix")):
        if campo in d:
            v = (d[campo] or "").strip()
            if len(v) > limite:
                raise HTTPException(status_code=422,
                                    detail=f"{rotulo} pode ter até {limite} letras (é o limite do Pix). Abrevie.")
            d[campo] = v or None
    return d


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
