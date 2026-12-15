"""Ordem de compra POR LISTA: o texto livre (ou colado do WhatsApp) vira linhas de pedido.

🔑 Pedido do dono (10/12/2026), a partir do protótipo aprovado: *"uma lista, um memo, onde ele
digita ou copia do whatsapp assim, batatinha 10kg lavada... produto, quantidade, observação, e pode
ter n linhas... podemos ate ter o uso da ia... e ter um botão de conferencia"*.

Três camadas, nesta ordem:

1. **Regras** (aqui, sem custo): cabeçalho do WhatsApp, quantidade, unidade ("10kg", "2 cx de"),
   "urgente/hoje" e o produto pelas raízes das palavras ("batatinha" e "batata" dão "batat").
2. **O jeito de cada um** (`ordem_compra_apelidos`, 202): o que a pessoa já confirmou ou corrigiu
   antes entra direto, sem perguntar de novo.
3. **IA, só no que sobrou** — linha sem produto certo ou sem quantidade, com a chave da Anthropic da
   casa (a mesma da Tradução). Ela escolhe entre CANDIDATOS do cadastro, nunca inventa produto, e o
   que ela escolhe volta como "Confira": a pessoa vê antes de gerar.

⚠️ **Nada aqui grava pedido.** Interpretar só devolve a conferência; gerar é o `POST /lote` de
sempre, com a aprovação de sempre. O apelido nasce no gerar, só das linhas que a pessoa CONFIRMOU
ou CORRIGIU (o palpite que ela não olhou não ensina nada).
⚠️ **Falhar a IA não trava**: sem chave, fora do ar ou resposta estranha, fica o que as regras
acharam, e a tela diz que a IA não ajudou desta vez.
"""

import difflib
import json
import logging
import re
import unicodedata
from decimal import Decimal, InvalidOperation

import httpx
from fastapi import HTTPException

from services import traducao
from services.ordens_compra import TIPOS_PRODUZIDOS, _montar_unidades
from services.unidade_apelidos import resolver as resolver_unidade

log = logging.getLogger("botane.ordem_lista")

MAX_LINHAS = 200
MAX_IA = 40          # linhas que vão à IA numa conferência
MAX_CANDIDATOS = 10  # produtos oferecidos à IA por linha
MAX_ALTERNATIVAS = 4

# Palavras de ligação: não identificam produto ("2 cx DE leite").
_LIGA = {"de", "do", "da", "dos", "das", "com", "e", "p", "pra", "para", "o", "a", "os", "as"}

# Como a equipe escreve a unidade → a sigla do cadastro. ⚠️ Só se aplica à palavra LOGO DEPOIS
# do número: "10 lavada" não vira litro.
_UNIDADES = {
    "KG": ("kg", "kgs", "k", "quilo", "quilos", "kilo", "kilos"),
    "G": ("g", "gr", "grs", "grama", "gramas"),
    "L": ("l", "lt", "lts", "litro", "litros"),
    "ML": ("ml", "mls"),
    "UN": ("un", "und", "unid", "unids", "unidade", "unidades", "pc", "pcs", "peca", "pecas"),
    "DZ": ("dz", "duz", "duzia", "duzias"),
    "CX": ("cx", "cxs", "caixa", "caixas"),
    "PCT": ("pct", "pcts", "pac", "pacote", "pacotes"),
    "FD": ("fd", "fds", "fardo", "fardos"),
    "BDJ": ("bdj", "bandeja", "bandejas"),
    # 🔑 (11/12/2026, relatado pelo dono) "1 maco de salsinha" virou 1 MAÇÃ: "maco" não era unidade, ficou no nome,
    # e a raiz dele ("mac") é a de maçã. O cadastro tem MC = MAÇO.
    "MC": ("mc", "maco", "macos"),
}
_PALAVRA_UNIDADE = {p: sigla for sigla, ps in _UNIDADES.items() for p in ps}

_URGENTE = re.compile(r"\b(urgente|urgencia|hoje|agora)\b", re.I)
_SEM_PRESSA = re.compile(r"\b(sem pressa|pode esperar)\b", re.I)
# "[10/12 08:14] Ana: …" e "10/12/2026 08:14 - Ana: …" (as duas exportações do WhatsApp).
_CABECALHO = (
    re.compile(r"^\[[^\]]{1,40}\]\s*[^:]{1,40}:\s*"),
    re.compile(r"^\d{1,2}/\d{1,2}(?:/\d{2,4})?,?\s*\d{1,2}:\d{2}\s*-\s*[^:]{1,40}:\s*"),
)
# 🔴 (13/12/2026, relatado pelo dono) A palavra depois do número era `[a-zA-Zçã]+`: "1 MAÇO" em MAIÚSCULAS
# parava no "Ç" — "MA" não é unidade, o "MAÇO" inteiro ficava no nome e a raiz dele casava com MAÇÃ.
# Qualquer letra, com ou sem acento, de qualquer caixa (`[^\W\d_]`).
_NUMERO = re.compile(r"(?<![\w,.])(\d+(?:[.,]\d+)?)(?:\s*([^\W\d_]+\.?))?")


def normalizar(texto: str | None) -> str:
    """Minúsculas, sem acento, um espaço só: é assim que termo e nome se comparam."""
    t = unicodedata.normalize("NFD", texto or "")
    t = "".join(c for c in t if unicodedata.category(c) != "Mn").lower()
    return re.sub(r"\s+", " ", t).strip(" .,;:-")


def raiz(palavra: str) -> str:
    """'batatinha', 'batatas' e 'batata' → 'batat'; 'ovos' → 'ov'. Tira grau, plural e vogal final."""
    w = re.sub(r"[^a-z]", "", normalizar(palavra))
    w = re.sub(r"(zinh|inh)(a|o)s?$", "", w)
    w = re.sub(r"s$", "", w)
    w = re.sub(r"[aeo]$", "", w)
    return w


def _unidade_pelo_nome(cur, palavra: str) -> str | None:
    """A sigla da unidade ativa cujo nome é a palavra (sem acento, singular ou plural: "macos" → MC)."""
    p = normalizar(palavra)
    if len(p) < 3:
        return None
    cur.execute("SELECT sigla, nome FROM unidades_medida WHERE ativo")
    for u in cur.fetchall():
        n = normalizar(u["nome"])
        if p in (n, n + "s", n + "es") or (n.endswith("ao") and p == n[:-2] + "oes"):
            return u["sigla"]
    return None


# 🔑 (13/12/2026) Número por extenso no COMEÇO do item: o ditado (microfone da lista) escreve "dois maços de
# salsinha", e há quem digite assim. ⚠️ Só a primeira palavra e só sem algarismo na linha: "um" no meio é artigo.
_POR_EXTENSO = {
    "um": "1", "uma": "1", "dois": "2", "duas": "2", "tres": "3", "quatro": "4", "cinco": "5", "seis": "6",
    "sete": "7", "oito": "8", "nove": "9", "dez": "10", "onze": "11", "doze": "12", "treze": "13",
    "quatorze": "14", "catorze": "14", "quinze": "15", "dezesseis": "16", "dezessete": "17", "dezoito": "18",
    "dezenove": "19", "vinte": "20", "trinta": "30", "quarenta": "40", "cinquenta": "50", "cem": "100",
    "meio": "0,5", "meia": "0,5",
}


def _extenso_na_frente(t: str) -> str:
    if re.search(r"\d", t):
        return t
    m = re.match(r"\s*([^\W\d_]+)(?=\s)", t)
    if m and (n := _POR_EXTENSO.get(normalizar(m.group(1)))):
        return n + t[m.end(1):]
    return t


def _quantidade(texto: str) -> Decimal | None:
    try:
        v = Decimal(texto.replace(",", "."))
    except InvalidOperation:
        return None
    return v if v > 0 else None


def ler_linha(cur, bruta: str) -> dict | None:
    """Uma linha do texto, só pelas regras: quantidade, unidade escrita, urgência e as palavras."""
    t = bruta.strip()
    for c in _CABECALHO:
        t = c.sub("", t, count=1)
    t = re.sub(r"^[-*•·]+\s*", "", t).strip()
    if not t:
        return None
    linha = {"original": t[:300], "quantidade": None, "um_escrita": None, "um_sigla": None,
             "urgencia": "SEMANA"}
    t = _extenso_na_frente(t)  # depois do "original": a linha mostra o que a pessoa escreveu
    resto = t
    for m in _NUMERO.finditer(t):
        q = _quantidade(m.group(1))
        if q is None:
            continue
        linha["quantidade"] = q
        fim = m.end(1)
        palavra = (m.group(2) or "").rstrip(".")
        if palavra:
            sigla = _PALAVRA_UNIDADE.get(normalizar(palavra))
            if not sigla and len(palavra) <= 6:
                sigla = resolver_unidade(cur, palavra)
            if not sigla:
                # 🔑 (11/12/2026) O NOME da unidade no cadastro também vale ("maço", "lata", "frasco", "garrafas"):
                # o mapa acima é só o jeito curto de escrever; a unidade nova do cadastro não precisa entrar nele.
                sigla = _unidade_pelo_nome(cur, palavra)
            if sigla:
                linha["um_escrita"], linha["um_sigla"] = palavra, sigla
                fim = m.end()
        resto = (t[:m.start()] + " " + t[fim:]).strip()
        break
    if _URGENTE.search(resto):
        linha["urgencia"] = "HOJE"
        resto = _URGENTE.sub(" ", resto)
    elif _SEM_PRESSA.search(resto):
        linha["urgencia"] = "PODE_ESPERAR"
        resto = _SEM_PRESSA.sub(" ", resto)
    palavras = [p for p in re.split(r"\s+", resto.strip(" ,;:-")) if p]
    while palavras and normalizar(palavras[0]) in _LIGA:
        palavras.pop(0)
    # 🔑 (13/12/2026) Sem número, a unidade pode vir na frente: "maço de salsinha", "caixa de leite". Só a
    # palavra INTEIRA (3+ letras, do mapa ou o nome no cadastro) e com produto depois — senão "maço" fica no
    # nome e casa com MAÇÃ. A sigla curta ("l", "kg") não vale aqui: "l" na frente não é litro.
    if not linha["um_sigla"] and len(palavras) >= 2 and len(normalizar(palavras[0])) >= 3:
        primeira = normalizar(palavras[0]).rstrip(".")
        sigla = _PALAVRA_UNIDADE.get(primeira) or _unidade_pelo_nome(cur, primeira)
        if sigla:
            linha["um_escrita"], linha["um_sigla"] = palavras.pop(0), sigla
            while palavras and normalizar(palavras[0]) in _LIGA:
                palavras.pop(0)
    linha["palavras"] = palavras
    return linha


# ─── o cadastro ────────────────────────────────────────────────────────────────────────────

def catalogo(cur, id_unidade: int, para: str = "compra") -> list[dict]:
    """Os produtos que se COMPRAM, ativos, com as unidades de pedir e o quanto já se pediu/comprou.

    🔑 (11/12/2026, pedido do dono: "permitir o lançamento Por lista nas solicitações") `para="solicitacao"`: os
    produtos que CONTROLAM ESTOQUE, inclusive os produzidos (a matriz produz e manda), e só na unidade de estoque —
    é nela que a remessa anda.
    """
    if para == "venda":
        # 🔑 (15/12/2026, pedido do dono) "Adicionar este padrão por lista no orçamento e pedido": os produtos que se
        # VENDEM — o mesmo filtro da busca do orçamento (`pedidos_casa.produtos`: com preço na loja ou vendáveis),
        # pelo nome do cardápio. Sem unidade de compra: no orçamento conta a quantidade.
        from services import pedidos_casa as casa
        cur.execute(
            f"""SELECT * FROM (
                  SELECT p.id, {casa._NOME} AS nome, p.codigo, p.um_estoque, p.tipo, {casa._PRECO} AS preco,
                         coalesce((SELECT count(*) FROM pedido_itens pi WHERE pi.id_produto = p.id), 0) AS uso
                    FROM produtos p
                   WHERE p.ativo AND p.fundido_em IS NULL AND p.status <> 'ARQUIVADO') x
                 WHERE x.preco IS NOT NULL OR x.tipo = ANY(%(v)s)""",
            {"u": id_unidade, "v": list(casa._VENDAVEIS)})
        produtos = [dict(r) for r in cur.fetchall()]
        for p in produtos:
            p["unidades"] = [p["um_estoque"] or "UN"]
            p["normal"] = normalizar(p["nome"])
            p["raizes"] = [r for r in (raiz(w) for w in p["normal"].split() if w not in _LIGA) if r]
        return produtos
    if para == "solicitacao":
        cur.execute(
            """SELECT p.id, p.nome, p.codigo, p.um_estoque,
                      coalesce((SELECT count(*) FROM solicitacao_itens si
                                 WHERE si.id_produto = p.id AND si.id_unidade_solicitante = %s), 0)
                      + coalesce((SELECT count(*) FROM transferencia_itens ti WHERE ti.id_produto = p.id), 0) AS uso
                 FROM produtos p
                WHERE p.ativo AND p.status <> 'ARQUIVADO' AND p.controla_estoque""", (id_unidade,))
        produtos = [dict(r) for r in cur.fetchall()]
        for p in produtos:
            p["unidades"] = [p["um_estoque"]] if p["um_estoque"] else []
            p["normal"] = normalizar(p["nome"])
            p["raizes"] = [r for r in (raiz(w) for w in p["normal"].split() if w not in _LIGA) if r]
        return produtos
    cur.execute(
        f"""SELECT p.id, p.nome, p.codigo, p.um_estoque, p.um_compra, p.fator_compra,
                   coalesce(oc.n, 0) + coalesce(ni.n, 0) AS uso
              FROM produtos p
              LEFT JOIN (SELECT id_produto, count(*) AS n FROM ordem_compra_itens
                          WHERE id_unidade = %s AND id_produto IS NOT NULL GROUP BY 1) oc
                     ON oc.id_produto = p.id
              LEFT JOIN (SELECT id_produto, count(*) AS n FROM nota_itens
                          WHERE id_produto IS NOT NULL GROUP BY 1) ni ON ni.id_produto = p.id
             WHERE p.ativo AND p.status <> 'ARQUIVADO'
               AND p.tipo NOT IN ({", ".join(["%s"] * len(TIPOS_PRODUZIDOS))})""",
        (id_unidade, *TIPOS_PRODUZIDOS))
    produtos = [dict(r) for r in cur.fetchall()]
    cur.execute("""SELECT id_produto, um, fator, padrao FROM produto_unidades
                    WHERE id_produto = ANY(%s) ORDER BY padrao DESC, fator""",
                ([p["id"] for p in produtos],))
    embalagens: dict[int, list] = {}
    for r in cur.fetchall():
        embalagens.setdefault(r["id_produto"], []).append(r)
    for p in produtos:
        p["unidades"] = [u["um"] for u in _montar_unidades(p, embalagens.get(p["id"], []))]
        p["normal"] = normalizar(p["nome"])
        p["raizes"] = [r for r in (raiz(w) for w in p["normal"].split() if w not in _LIGA) if r]
    return produtos


def _casa(r: str, raizes: list[str]) -> bool:
    """A raiz bate com alguma do produto — igual, ou abreviada ('parm' → parmesão)."""
    return any(t == r or (len(r) >= 4 and t.startswith(r)) for t in raizes)


def _ordenar(cands: list[dict], primeira: str, usadas: int) -> list[dict]:
    """O mais provável primeiro: começa pela palavra escrita, menos sobra no nome, mais usado."""
    return sorted(cands, key=lambda p: (0 if p["raizes"][:1] == [primeira] else 1,
                                        max(len(p["raizes"]) - usadas, 0), -p["uso"], p["normal"]))


def _parecidos(termo: str, produtos: list[dict], n: int = MAX_CANDIDATOS) -> list[dict]:
    """Para a IA: os nomes mais parecidos com o que se escreveu, quando as raízes não acharam nada."""
    if not termo:
        return []
    alvo = normalizar(termo)
    raizes = [raiz(w) for w in alvo.split() if w not in _LIGA]
    notas = []
    for p in produtos:
        nota = difflib.SequenceMatcher(None, alvo, p["normal"]).ratio()
        for r in raizes:
            if len(r) >= 3:
                nota += max((difflib.SequenceMatcher(None, r, t).ratio() for t in p["raizes"]),
                            default=0) * 0.5
        notas.append((nota, p))
    notas.sort(key=lambda x: -x[0])
    return [p for nota, p in notas[:n] if nota > 0.45]


def apelidos_do_usuario(cur, id_usuario: int) -> dict[str, int]:
    cur.execute("SELECT termo, id_produto FROM ordem_compra_apelidos WHERE id_usuario = %s",
                (id_usuario,))
    return {r["termo"]: r["id_produto"] for r in cur.fetchall()}


def _casar(linha: dict, produtos: list[dict], por_id: dict[int, dict],
           apelidos: dict[str, int], por_codigo: dict[str, dict]) -> None:
    """Decide o produto da linha: código, apelido da pessoa, depois as raízes. Escreve na linha."""
    palavras = linha["palavras"]
    linha.update({"id_produto": None, "alternativas": [], "termo": "", "aprendido": False,
                  "origem": "regra", "situacao": "LIVRE", "candidatos": []})
    # 0. o código do produto escrito na linha (quem sabe o código, escreve o código)
    for i, w in enumerate(palavras):
        p = por_codigo.get(w.strip(".,;:").upper())
        if p:
            linha.update({"id_produto": p["id"], "situacao": "CADASTRO",
                          "observacao": " ".join(_sem_liga(palavras[:i] + palavras[i + 1:]))})
            return
    # 1. o jeito da pessoa, da frase mais longa para a mais curta
    for k in range(len(palavras), 0, -1):
        termo = normalizar(" ".join(palavras[:k]))
        p = por_id.get(apelidos.get(termo, 0))
        if p:
            linha.update({"id_produto": p["id"], "termo": termo, "aprendido": True,
                          "origem": "apelido", "situacao": "CADASTRO",
                          "observacao": " ".join(_sem_liga(palavras[k:]))})
            return
    # 2. as raízes, palavra a palavra, enquanto alguma ainda casa
    cands, usadas = produtos, 0
    for i, w in enumerate(palavras):
        if normalizar(w) in _LIGA and usadas:
            continue
        r = raiz(w)
        if len(r) < 2:
            break
        f = [p for p in cands if _casa(r, p["raizes"])]
        if not f:
            break
        cands, usadas = f, i + 1
    if not usadas:
        linha["descricao"] = " ".join(palavras)
        # O termo é o que se escreveu: se a pessoa (ou a IA) ligar a linha a um produto, é ele
        # que vira apelido.
        linha["termo"] = normalizar(linha["descricao"])[:80]
        linha["candidatos"] = _parecidos(linha["descricao"], produtos)
        return
    termo = normalizar(" ".join(palavras[:usadas]))
    cands = _ordenar(cands, raiz(palavras[0]), usadas)
    exato = next((p for p in cands if p["normal"] == termo), None)
    escolhido = exato or cands[0]
    linha.update({
        "id_produto": escolhido["id"], "termo": termo,
        "situacao": "CADASTRO" if exato or len(cands) == 1 else "CONFIRA",
        "alternativas": [] if exato or len(cands) == 1
        else [p for p in cands if p is not escolhido][:MAX_ALTERNATIVAS],
        "candidatos": cands[:MAX_CANDIDATOS],
        "observacao": " ".join(_sem_liga(palavras[usadas:])),
    })


# ⚠️ Na observação só sai o "de" que ligava a quantidade ao produto ("2 cx de leite"): "para o
# pão" e "pra sábado" SÃO a observação.
_LIGA_OBS = {"de", "do", "da", "dos", "das"}


def _sem_liga(palavras: list[str]) -> list[str]:
    p = list(palavras)
    while p and normalizar(p[0]) in _LIGA_OBS:
        p.pop(0)
    return p


# ─── a IA ──────────────────────────────────────────────────────────────────────────────────

_SISTEMA = """Você ajuda a equipe de um café/restaurante a transformar uma lista de compras \
escrita à mão (às vezes colada do WhatsApp) em itens do cadastro.

Para cada linha você recebe o texto escrito e uma lista de CANDIDATOS do cadastro (id, nome, \
unidades em que o produto é pedido). Devolva, para cada linha:
- "id_produto": o id do candidato que é claramente o mesmo produto, ou null se nenhum serve. \
Nunca invente id fora dos candidatos. Na dúvida entre dois, escolha o mais comum para um café.
- "quantidade": o número pedido (ex.: "meia dúzia" = 0.5 com unidade DZ, ou 6 com UN), ou null.
- "um": a sigla da unidade, uma das unidades do candidato escolhido; sem produto, uma das \
unidades gerais informadas. null se não der para saber.
- "descricao": só quando id_produto for null — o nome do item, sem quantidade nem observação.
- "observacao": o que sobrou e serve a quem compra (marca, ponto, para quando), ou "".

Responda SÓ com JSON, sem comentário: {"linhas": [{"n": 1, "id_produto": 12, "quantidade": 10, \
"um": "KG", "descricao": "", "observacao": "lavada"}]}"""


def _chamar_ia(pedido: dict, cfg: dict) -> list[dict]:
    """UMA chamada ao Claude com as linhas pendentes. ⚠️ Separada para os testes a trocarem."""
    r = httpx.post(
        "https://api.anthropic.com/v1/messages",
        headers={"x-api-key": cfg["chave"], "anthropic-version": "2023-06-01",
                 "content-type": "application/json"},
        json={"model": cfg["modelo"], "max_tokens": 4096, "system": _SISTEMA,
              "messages": [{"role": "user", "content": json.dumps(pedido, ensure_ascii=False)}]},
        timeout=40,
    )
    r.raise_for_status()
    texto = "".join(b.get("text", "") for b in r.json().get("content", []) if b.get("type") == "text")
    t = texto.strip()
    ini, fim = t.find("{"), t.rfind("}")
    return json.loads(t[ini:fim + 1]).get("linhas", [])


def _pendente(linha: dict) -> bool:
    if linha["aprendido"]:
        return linha["quantidade"] is None
    return linha["situacao"] != "CADASTRO" or linha["quantidade"] is None


def _com_ia(cur, linhas: list[dict], por_id: dict[int, dict], siglas: list[str]) -> str:
    """Manda à IA o que as regras não resolveram. Devolve o que aconteceu, para a tela dizer."""
    pendentes = [l for l in linhas if _pendente(l) and (l["candidatos"] or l["quantidade"] is None)]
    if not pendentes:
        return "nao_precisou"
    cfg = traducao._config(cur)
    if not (cfg["ativa"] and cfg["chave"]):
        return "desligada"
    pendentes = pendentes[:MAX_IA]
    pedido = {
        "unidades_gerais": siglas,
        "linhas": [{"n": l["n"], "texto": l["original"],
                    "candidatos": [{"id": p["id"], "nome": p["nome"], "unidades": p["unidades"]}
                                   for p in (l["candidatos"]
                                             or ([por_id[l["id_produto"]]] if l["id_produto"] else []))]}
                   for l in pendentes],
    }
    try:
        respostas = _chamar_ia(pedido, cfg)
    except Exception as e:  # noqa: BLE001 — a IA é ajuda, nunca trava a conferência
        log.warning("ordem por lista: a IA falhou (%s)", e)
        return "falhou"
    por_n = {l["n"]: l for l in pendentes}
    for r in respostas if isinstance(respostas, list) else []:
        l = por_n.get(r.get("n")) if isinstance(r, dict) else None
        if not l:
            continue
        ids_validos = {p["id"] for p in l["candidatos"]} | ({l["id_produto"]} if l["id_produto"] else set())
        idp = r.get("id_produto")
        mudou = False
        if idp in ids_validos and idp in por_id and l["situacao"] != "CADASTRO":
            if idp != l["id_produto"] or l["situacao"] == "LIVRE":
                l["alternativas"] = [p for p in l["candidatos"] if p["id"] != idp][:MAX_ALTERNATIVAS]
            l["id_produto"] = idp
            l["situacao"] = "CONFIRA"
            mudou = True
            if r.get("observacao") is not None:
                l["observacao"] = str(r.get("observacao") or "")[:300]
        elif idp is None and l["situacao"] == "LIVRE" and (r.get("descricao") or "").strip():
            l["descricao"] = str(r["descricao"]).strip()[:160]
            l["observacao"] = str(r.get("observacao") or "")[:300]
            mudou = True
        if l["quantidade"] is None:
            q = _quantidade(str(r.get("quantidade") or ""))
            if q:
                l["quantidade"] = q
                mudou = True
                um = str(r.get("um") or "").upper()
                if um:
                    l["um_sigla"] = um
        if mudou:
            l["origem"] = "ia"
    return "usada"


# ─── a conferência ─────────────────────────────────────────────────────────────────────────

def _unidade(linha: dict, produto: dict | None, siglas: list[str]) -> tuple[str, list[str], str | None]:
    """A unidade da linha, as que ela aceita e um aviso quando a escrita não serve."""
    escrita = (linha.get("um_sigla") or "").upper()
    if produto:
        aceitas = produto["unidades"] or siglas
        ok = next((u for u in aceitas if u.upper() == escrita), None)
        if ok:
            return ok, aceitas, None
        aviso = (f"Você escreveu {linha.get('um_escrita') or escrita}; este produto se pede em "
                 f"{', '.join(aceitas)}.") if escrita else None
        return aceitas[0] if aceitas else "", aceitas, aviso
    ok = next((u for u in siglas if u.upper() == escrita), None)
    return ok or ("UN" if "UN" in siglas else (siglas[0] if siglas else "")), siglas, None


def interpretar(cur, id_unidade: int, id_usuario: int, texto: str, usar_ia: bool = True,
                para: str = "compra") -> dict:
    """O texto inteiro → as linhas da conferência. Não grava nada. `para`: "compra" ou "solicitacao" (ver `catalogo`)."""
    brutas = [b for b in (texto or "").splitlines() if b.strip()]
    if len(brutas) > MAX_LINHAS:
        raise HTTPException(status_code=400,
                            detail=f"São {len(brutas)} linhas; o máximo de uma vez é {MAX_LINHAS}.")
    produtos = catalogo(cur, id_unidade, para)
    por_id = {p["id"]: p for p in produtos}
    # ⚠️ Só código com letra e 3+ caracteres: "10" ou "2" são quantidade, nunca produto.
    por_codigo = {p["codigo"].upper(): p for p in produtos
                  if p["codigo"] and len(p["codigo"]) >= 3 and re.search(r"[A-Za-z]", p["codigo"])}
    apelidos = apelidos_do_usuario(cur, id_usuario)
    # As unidades do item fora do cadastro: as de sempre (o mapa acima) e as que algum produto
    # comprado usa. ⚠️ Não a tabela inteira: o catálogo do Omie trouxe siglas que ninguém escreve.
    usadas = {u.upper() for p in produtos for u in p["unidades"]} | set(_UNIDADES)
    cur.execute("SELECT sigla FROM unidades_medida WHERE upper(sigla) = ANY(%s) ORDER BY sigla",
                (list(usadas),))
    siglas = [r["sigla"] for r in cur.fetchall()]

    linhas = []
    for bruta in brutas:
        l = ler_linha(cur, bruta)
        if not l:
            continue
        l["n"] = len(linhas) + 1
        l["observacao"] = ""
        l["descricao"] = ""
        _casar(l, produtos, por_id, apelidos, por_codigo)
        linhas.append(l)

    ia = _com_ia(cur, linhas, por_id, siglas) if usar_ia else "nao_pedida"

    saida = []
    for l in linhas:
        p = por_id.get(l["id_produto"]) if l["id_produto"] else None
        um, unidades, aviso = _unidade(l, p, siglas)
        saida.append({
            "n": l["n"], "original": l["original"], "termo": l["termo"],
            "situacao": l["situacao"] if p else "LIVRE",
            "id_produto": p["id"] if p else None,
            "produto": p["nome"] if p else None,
            "codigo": p["codigo"] if p else None,
            "descricao_livre": None if p else (l["descricao"] or " ".join(l["palavras"]))[:160] or None,
            "alternativas": [{"id": a["id"], "nome": a["nome"]} for a in l["alternativas"]],
            "quantidade": str(l["quantidade"]) if l["quantidade"] is not None else None,
            "um": um, "unidades": unidades, "aviso_unidade": aviso,
            "observacao": (l["observacao"] or "")[:300],
            "urgencia": l["urgencia"], "aprendido": l["aprendido"], "origem": l["origem"],
        })
    return {"linhas": saida, "ia": ia, "unidades_gerais": siglas}


# ─── o jeito de cada um ────────────────────────────────────────────────────────────────────

def aprender(cur, id_usuario: int, termo: str, id_produto: int) -> bool:
    """Guarda (ou troca) o apelido. Termo igual ao nome do produto não precisa: as regras acham."""
    termo = normalizar(termo)[:80]
    if not termo:
        return False
    cur.execute("SELECT nome FROM produtos WHERE id = %s", (id_produto,))
    p = cur.fetchone()
    if not p or normalizar(p["nome"]) == termo:
        return False
    cur.execute(
        """INSERT INTO ordem_compra_apelidos (id_usuario, termo, id_produto)
           VALUES (%s, %s, %s)
           ON CONFLICT (id_usuario, termo) DO UPDATE
              SET id_produto = EXCLUDED.id_produto, atualizado_em = now(),
                  usos = CASE WHEN ordem_compra_apelidos.id_produto = EXCLUDED.id_produto
                              THEN ordem_compra_apelidos.usos + 1 ELSE 1 END""",
        (id_usuario, termo, id_produto))
    return True


def listar_apelidos(cur, id_usuario: int) -> list[dict]:
    cur.execute(
        """SELECT a.id, a.termo, a.id_produto, p.nome AS produto, a.usos, a.atualizado_em
             FROM ordem_compra_apelidos a JOIN produtos p ON p.id = a.id_produto
            WHERE a.id_usuario = %s ORDER BY a.termo""", (id_usuario,))
    return [dict(r) for r in cur.fetchall()]


def remover_apelido(cur, id_usuario: int, id_apelido: int) -> dict:
    cur.execute("DELETE FROM ordem_compra_apelidos WHERE id = %s AND id_usuario = %s RETURNING termo",
                (id_apelido, id_usuario))
    r = cur.fetchone()
    if not r:
        raise HTTPException(status_code=404, detail="Apelido não encontrado.")
    return {"id": id_apelido, "message": f"O sistema esqueceu \"{r['termo']}\"."}
