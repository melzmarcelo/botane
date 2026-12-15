"""Tabelas oficiais de NCM e CEST (migração 229, 15/12/2026, pedido do dono).

🔑 *"O CEST e NCM no PDV aparece a descrição do que é cada, podemos ter isto também."* A API do PDV não tem essas
tabelas (só o código no produto), então elas vêm das fontes oficiais, num arquivo do repositório:
- **NCM**: Receita/Siscomex (`portalunico.siscomex.gov.br/classif/api/publico/nomenclatura/download/json`). Só os
  códigos de 8 dígitos, com a descrição completa (os dois níveis de cima + a do código: "Outros" sozinho não diz nada).
- **CEST**: Convênio ICMS 142/18 do Confaz (anexos), a redação vigente de cada código; os revogados ficam fora.

⚠️ **Carrega na primeira consulta**, e de novo quando a versão do arquivo muda (o arquivo vem com o deploy). Não é
migração porque 10 mil linhas de dado não são schema — e trocar a tabela é trocar o arquivo, não escrever SQL.
Para atualizar: baixar de novo as duas fontes e regerar o arquivo (`.analise/ler_ncm.py` e `ler_cest.py`).
"""
from __future__ import annotations

import gzip
import json
import re
from pathlib import Path

ARQUIVO = Path(__file__).resolve().parent.parent / "dados" / "fiscal" / "tabelas_fiscais.json.gz"
_pronto = False


def _digitos(v) -> str:
    return re.sub(r"\D", "", str(v or ""))


def garantir(cur) -> None:
    """Carrega as tabelas se estiverem vazias ou com a versão diferente da do arquivo."""
    global _pronto
    if _pronto:
        return
    dados = json.load(gzip.open(ARQUIVO, "rt", encoding="utf-8"))
    cur.execute("SELECT tabela, versao FROM tabelas_fiscais_versao")
    tem = {r["tabela"]: r["versao"] for r in cur.fetchall()}
    # 🔑 Trava de transação: duas consultas simultâneas na primeira carga não duplicam nem brigam.
    cur.execute("SELECT pg_advisory_xact_lock(229001)")
    if tem.get("ncm") != dados["ncm_versao"]:
        cur.execute("DELETE FROM ncm_tabela")
        cur.executemany("INSERT INTO ncm_tabela (codigo, descricao, completa) VALUES (%s, %s, %s)",
                        [tuple(x) for x in dados["ncm"]])
        cur.execute("""INSERT INTO tabelas_fiscais_versao (tabela, versao) VALUES ('ncm', %s)
                       ON CONFLICT (tabela) DO UPDATE SET versao = EXCLUDED.versao, carregada_em = now()""",
                    (dados["ncm_versao"],))
    if tem.get("cest") != dados["cest_versao"]:
        cur.execute("DELETE FROM cest_tabela")
        cur.executemany("INSERT INTO cest_tabela (codigo, ncm, descricao) VALUES (%s, %s, %s)",
                        [tuple(x) for x in dados["cest"]])
        cur.execute("""INSERT INTO tabelas_fiscais_versao (tabela, versao) VALUES ('cest', %s)
                       ON CONFLICT (tabela) DO UPDATE SET versao = EXCLUDED.versao, carregada_em = now()""",
                    (dados["cest_versao"],))
    _pronto = True


def ncm(cur, codigo) -> dict | None:
    garantir(cur)
    cur.execute("SELECT codigo, descricao, completa FROM ncm_tabela WHERE codigo = %s", (_digitos(codigo),))
    r = cur.fetchone()
    return dict(r) if r else None


def cest(cur, codigo) -> dict | None:
    garantir(cur)
    cur.execute("SELECT codigo, ncm, descricao FROM cest_tabela WHERE codigo = %s", (_digitos(codigo),))
    r = cur.fetchone()
    return dict(r) if r else None


def _ncm_do_cest_cobre(ncm_cest: str, ncm8: str) -> bool:
    """O Convênio escreve o NCM do CEST como código cheio ou POSIÇÃO ("2103", "3815.12.10 3815.12.90")."""
    return any(ncm8.startswith(_digitos(p)) for p in re.split(r"[\s;,e]+", ncm_cest) if _digitos(p))


def cests_do_ncm(cur, ncm8) -> list[dict]:
    garantir(cur)
    n = _digitos(ncm8)
    if len(n) != 8:
        return []
    cur.execute("SELECT codigo, ncm, descricao FROM cest_tabela WHERE ncm LIKE %s ORDER BY codigo", (n[:2] + "%",))
    return [dict(r) for r in cur.fetchall() if _ncm_do_cest_cobre(r["ncm"], n)]


def buscar_ncm(cur, termo: str, limite: int = 30) -> list[dict]:
    """Por código (começo) ou por palavras da descrição (todas precisam aparecer, sem acento)."""
    garantir(cur)
    termo = (termo or "").strip()
    d = _digitos(termo)
    if d and len(d) >= 2 and len(d) == len(re.sub(r"[\s.]", "", termo)):
        cur.execute("SELECT codigo, descricao, completa FROM ncm_tabela WHERE codigo LIKE %s ORDER BY codigo LIMIT %s",
                    (d + "%", limite))
        return [dict(r) for r in cur.fetchall()]
    palavras = [p for p in re.split(r"\s+", termo) if len(p) >= 2][:6]
    if not palavras:
        return []
    # ⚠️ `translate`, não a extensão `unaccent` (criar extensão depende da permissão do banco do ar — ver 169).
    sem = "translate(lower({}), 'áàâãäéèêëíìîïóòôõöúùûüç', 'aaaaaeeeeiiiiooooouuuuc')"
    filtro = " AND ".join([f"{sem.format('completa')} LIKE {sem.format('%s')}"] * len(palavras))
    cur.execute(f"SELECT codigo, descricao, completa FROM ncm_tabela WHERE {filtro} "  # noqa: S608
                "ORDER BY length(completa), codigo LIMIT %s", [f"%{p}%" for p in palavras] + [limite])
    return [dict(r) for r in cur.fetchall()]


def conferir(cur, ncm8, cest7) -> dict:
    """O que a tela do produto mostra ao lado dos campos: descrição, se existe, e se o CEST combina com o NCM."""
    saida: dict = {"ncm": None, "cest": None, "avisos": [], "cests_sugeridos": []}
    n, c = _digitos(ncm8), _digitos(cest7)
    if n:
        saida["ncm"] = ncm(cur, n)
        if len(n) != 8:
            saida["avisos"].append("O NCM tem 8 dígitos.")
        elif not saida["ncm"]:
            saida["avisos"].append("Este NCM não existe na tabela vigente da Receita — a nota pode ser recusada.")
        else:
            saida["cests_sugeridos"] = cests_do_ncm(cur, n)[:20]
    if c:
        saida["cest"] = cest(cur, c)
        if not saida["cest"]:
            saida["avisos"].append("Este CEST não existe na tabela vigente do Convênio ICMS 142/18.")
        elif n and len(n) == 8 and not _ncm_do_cest_cobre(saida["cest"]["ncm"], n):
            saida["avisos"].append(f"O CEST {c} é para o NCM {saida['cest']['ncm']}, não para {n}.")
    return saida
