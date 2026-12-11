"""Anexos das contas a pagar e a receber (11/12/2026, migração 205, pedido do dono).

*"CONTAS A PAGAR e receber, PERMITIR UPLOAD DE ARQUIVOS desde sua criação. Pois ao fazer um lançamento as vezes é
necessario anexar algum comprovante, depois algum recibo e assim por diante."*

🔑 Vários arquivos por lançamento, a qualquer momento (já na criação, e depois). Foto (reduzida no navegador) ou PDF.
🔑 O arquivo mora em `arquivos` (banco), nome `anexo-financeiro-…`, PRIVADO (`arquivos.PRIVADOS`): só sai por
   `GET /financeiro-anexos/arquivo/{id}`, com login e a chave da origem.
🔑 `origem`: PAGAR = `contas_pagar.id`; RECEBER = `consumo_lotes.id` (o lote de cobrança — é o "lançamento" das contas a
   receber). O comprovante do pagamento (`contas_pagar.comprovante`, 163) continua onde está; a tela o mostra junto.
⚠️ Excluir apaga a linha e o arquivo (o arquivo é só daquele anexo).
"""
from __future__ import annotations

from fastapi import HTTPException

import arquivos

ORIGENS = {"pagar": "PAGAR", "receber": "RECEBER"}
_TABELA = {"PAGAR": "contas_pagar", "RECEBER": "consumo_lotes"}
NOME_BASE = "anexo-financeiro"
LIMITE_POR_REGISTRO = 30


def conferir_registro(cur, id_unidade: int, origem: str, id_registro: int) -> None:
    cur.execute(f"SELECT 1 FROM {_TABELA[origem]} WHERE id = %s AND id_unidade = %s",
                (id_registro, id_unidade))
    if not cur.fetchone():
        raise HTTPException(status_code=404,
                            detail="Conta não encontrada." if origem == "PAGAR" else "Cobrança não encontrada.")


def listar(cur, id_unidade: int, origem: str, id_registro: int) -> list[dict]:
    conferir_registro(cur, id_unidade, origem, id_registro)
    cur.execute("""SELECT a.id, a.nome_original, a.tipo, a.bytes, a.descricao, a.criado_em,
                          u.nome AS criado_por_nome
                     FROM financeiro_anexos a LEFT JOIN usuarios u ON u.id = a.criado_por
                    WHERE a.origem = %s AND a.id_registro = %s AND a.id_unidade = %s
                    ORDER BY a.criado_em, a.id""", (origem, id_registro, id_unidade))
    return [dict(r) for r in cur.fetchall()]


def anexar(cur, id_unidade: int, origem: str, id_registro: int, id_usuario: int, conteudo: bytes, tipo: str,
           extensao: str, nome_original: str | None, descricao: str | None) -> dict:
    conferir_registro(cur, id_unidade, origem, id_registro)
    cur.execute("SELECT count(*) AS n FROM financeiro_anexos WHERE origem = %s AND id_registro = %s",
                (origem, id_registro))
    if cur.fetchone()["n"] >= LIMITE_POR_REGISTRO:
        raise HTTPException(status_code=409, detail=f"Este lançamento já tem {LIMITE_POR_REGISTRO} anexos.")
    url = arquivos.gravar(cur, conteudo, tipo, extensao, NOME_BASE)
    nome = url.rsplit("/", 1)[-1]
    cur.execute("""INSERT INTO financeiro_anexos (id_unidade, origem, id_registro, arquivo, nome_original, tipo,
                                                  bytes, descricao, criado_por)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
                (id_unidade, origem, id_registro, nome, (nome_original or "")[:200] or None, tipo, len(conteudo),
                 (descricao or "").strip()[:200] or None, id_usuario))
    return {"id": cur.fetchone()["id"], "message": "Arquivo anexado."}


def achar(cur, id_unidade: int, id_anexo: int) -> dict:
    cur.execute("SELECT * FROM financeiro_anexos WHERE id = %s AND id_unidade = %s", (id_anexo, id_unidade))
    linha = cur.fetchone()
    if not linha:
        raise HTTPException(status_code=404, detail="Anexo não encontrado.")
    return dict(linha)


def excluir(cur, id_unidade: int, id_anexo: int) -> dict:
    a = achar(cur, id_unidade, id_anexo)
    cur.execute("DELETE FROM financeiro_anexos WHERE id = %s", (id_anexo,))
    arquivos.remover(f"{arquivos.PREFIXO_URL}/{a['arquivo']}", cur)
    return a


def contagem(cur, origem: str, ids: list[int]) -> dict[int, int]:
    """Quantos anexos cada registro tem (para a lista mostrar o clipe com o número)."""
    if not ids:
        return {}
    cur.execute("""SELECT id_registro, count(*) AS n FROM financeiro_anexos
                    WHERE origem = %s AND id_registro = ANY(%s) GROUP BY id_registro""", (origem, ids))
    return {r["id_registro"]: r["n"] for r in cur.fetchall()}
