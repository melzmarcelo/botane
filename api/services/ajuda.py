"""A ajuda do sistema para o conector do Claude (04/12/2026, pedido do dono).

🔑 *"Atualizar todo o help, e deixar o help atual para o MCP, para o Claude poder orientar uma possível dúvida do
usuário."* A ferramenta `ajuda` do conector lê o MESMO manual que a tela abre (`web/public/ajuda.html`).

⚠️ **No ar, a API só recebe a pasta `api/`**: por isso o manual tem uma cópia em `api/ajuda.html`, e
`smoke_ajuda.py` falha se as duas divergirem (o mesmo jeito do `site/index.html` → `web/public/portal`).
Quem editar o manual copia: `Copy-Item web/public/ajuda.html api/ajuda.html`.
"""

import html
import os
import re
import unicodedata
from functools import lru_cache

from fastapi import HTTPException

ARQUIVO = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ajuda.html")
LIMITE_TEXTO = 12000


def _sem_acento(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(c) != "Mn")


def _texto(trecho: str) -> str:
    """HTML → texto corrido, com as quebras dos blocos e as linhas de tabela separadas por " | "."""
    t = re.sub(r"<(script|style)\b.*?</\1>", " ", trecho, flags=re.S | re.I)
    t = re.sub(r"</t[dh]>\s*<t[dh][^>]*>", " | ", t, flags=re.I)
    t = re.sub(r"<li[^>]*>", "\n- ", t, flags=re.I)
    t = re.sub(r"<h3[^>]*>", "\n\n## ", t, flags=re.I)
    t = re.sub(r"</(p|tr|h2|h3|div|ul|ol|table)>|<br\s*/?>", "\n", t, flags=re.I)
    t = html.unescape(re.sub(r"<[^>]+>", "", t))
    t = re.sub(r"[ \t]+", " ", t)
    return re.sub(r"\n\s*\n\s*\n+", "\n\n", t).strip()


@lru_cache(maxsize=1)
def _secoes(_mtime: float) -> list[dict]:
    with open(ARQUIVO, encoding="utf-8") as f:
        bruto = f.read()
    saida = []
    for m in re.finditer(r'<section id="([\w-]+)">(.*?)</section>', bruto, flags=re.S):
        corpo = m.group(2)
        h2 = re.search(r"<h2[^>]*>(.*?)</h2>", corpo, flags=re.S)
        titulo = _texto(h2.group(1)) if h2 else m.group(1)
        texto = _texto(corpo)
        saida.append({"id": m.group(1), "titulo": titulo, "texto": texto, "_busca": _sem_acento(texto)})
    return saida


def secoes() -> list[dict]:
    if not os.path.exists(ARQUIVO):
        raise HTTPException(status_code=503, detail="O manual não está disponível nesta instalação.")
    return _secoes(os.path.getmtime(ARQUIVO))


def sumario() -> dict:
    return {"secoes": [{"id": s["id"], "titulo": s["titulo"]} for s in secoes()],
            "como_usar": "Passe `secao` (o id) para ler uma seção inteira, ou `busca` com palavras da dúvida."}


def secao(id_secao: str) -> dict:
    s = next((x for x in secoes() if x["id"] == id_secao), None)
    if not s:
        raise HTTPException(status_code=404, detail=f"Seção '{id_secao}' não existe. Chame sem parâmetros para o sumário.")
    texto = s["texto"]
    cortado = len(texto) > LIMITE_TEXTO
    return {"id": s["id"], "titulo": s["titulo"], "texto": texto[:LIMITE_TEXTO], "cortado": cortado}


def buscar(termos: str, limite: int = 5) -> dict:
    """As seções que mais falam das palavras, com os trechos em volta de cada achado."""
    tokens = re.findall(r"\w+", _sem_acento(termos))
    palavras = [p for p in tokens if len(p) >= 3]
    if not palavras:
        raise HTTPException(status_code=422, detail="Escreva ao menos uma palavra com três letras ou mais.")
    # 🔑 As FRASES (palavras seguidas, com "da"/"de" no meio) pesam muito: "baixa automática" é um assunto; "baixa"
    # e "automática" soltas aparecem em meio manual. Só vale a frase com duas palavras de verdade.
    frases = [" ".join(tokens[i:j]) for i in range(len(tokens)) for j in range(i + 2, len(tokens) + 1)
              if sum(len(t) >= 3 for t in tokens[i:j]) >= 2]
    achados = []
    for s in secoes():
        corpo = re.sub(r"\s+", " ", s["_busca"])
        contagens = [corpo.count(p) for p in palavras]
        if not any(contagens):
            continue
        pontos = (sum(min(c, 5) for c in contagens) + 6 * sum(c > 0 for c in contagens)
                  + sum(15 * len(f.split()) * min(corpo.count(f), 3) for f in frases)
                  + 8 * sum(p in _sem_acento(s["titulo"]) for p in palavras))
        if s["id"] == "novidades":
            pontos //= 3  # o histórico cita tudo; a seção do assunto explica melhor
        trechos, vistos = [], []
        for p in palavras:
            for m in re.finditer(re.escape(p), s["_busca"]):
                if any(abs(m.start() - v) < 300 for v in vistos):
                    continue
                vistos.append(m.start())
                a, b = max(0, m.start() - 220), min(len(s["texto"]), m.end() + 280)
                trechos.append(("…" if a else "") + s["texto"][a:b].replace("\n", " ") + ("…" if b < len(s["texto"]) else ""))
                if len(trechos) >= 3:
                    break
            if len(trechos) >= 3:
                break
        achados.append({"id": s["id"], "titulo": s["titulo"], "relevancia": pontos, "trechos": trechos})
    achados.sort(key=lambda x: -x["relevancia"])
    return {"busca": termos, "resultados": achados[:limite],
            "dica": "Para a seção inteira, chame de novo com `secao` = o id."}
