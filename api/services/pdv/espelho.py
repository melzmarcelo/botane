"""O espelho do PDV (migração 225, 15/12/2026, pedido do dono).

🔑 *"Vamos criar um menu PDV, onde este será a ponte entre o botane e o pdv … todo o cadastro de
operação, financeiro, preço e impostos e cadastros que serão utilizados no produto. Neste momento,
sem a utilização do parâmetro para exportar para o pdv, será mais somente para leitura e ter tudo
centralizado. E tentar manter tudo igual em ambos os sistemas."*

- **Só leitura no PDV**: aqui só há `cliente.get`. Nenhum `enviar`.
- Cada recurso é puxado sozinho (uma chamada por recurso): o produto e a tabela de preço têm milhares
  de linhas, e puxar tudo numa requisição só estouraria o tempo do servidor no ar.
- O que veio substitui o que havia daquele recurso (é espelho: o que sumiu lá some aqui). As
  **Categorias do PDV** continuam na tabela própria (`pdv_categorias`, 224), porque o produto aponta
  para elas.
- ⚠️ Campo de senha/token/segredo é CORTADO antes de gravar (usuários do PDV, configurações).
- ⚠️ Texto gigante (logotipo em base64) vira "(omitido, N caracteres)".
"""
from __future__ import annotations

import html as _html
import json
import re
import time
from typing import Any

from psycopg2.extras import Json

from services.pdv import vinculo
from services.pdv.cliente import BASE, ClientePdv, ErroPdv

# (grupo, recurso, título, caminho, escopo, explicação)
# escopo "conta" = vale para a conta inteira do PDV (id_unidade 0); "filial" = por loja.
RECURSOS: list[dict] = [
    # Cadastros que o produto usa
    {"grupo": "produto", "recurso": "produtos", "titulo": "Produtos (cadastro completo)",
     "caminho": "/produtos/get", "escopo": "conta",
     "explica": "Todos os campos do produto no PDV: códigos, descrições, grupo, impressora, unidade, NCM, CEST, EAN, estoque."},
    {"grupo": "produto", "recurso": "impressoras", "titulo": "Impressoras e KDS",
     "caminho": "/impressoras/get", "escopo": "conta",
     "explica": "Para onde cada produto sai (cozinha, bar…). No Botané corresponde ao setor."},
    {"grupo": "produto", "recurso": "classes", "titulo": "Classes",
     "caminho": "/classes/get", "escopo": "conta", "explica": "Classificação extra de produto do PDV."},
    {"grupo": "produto", "recurso": "modificadores", "titulo": "Modificadores (adicionais e observações)",
     "caminho": "/modificador/get/{filial}/2000-01-01", "escopo": "filial",
     "explica": "Os adicionais e observações que o caixa escolhe junto do produto."},
    {"grupo": "produto", "recurso": "unidades", "titulo": "Unidades de medida válidas",
     "caminho": "/impostos/unidademedida", "escopo": "conta",
     "explica": "As unidades que o PDV aceita no produto (a fiscal)."},
    # Preço e impostos
    {"grupo": "preco", "recurso": "tabelapreco", "titulo": "Preço e impostos por produto",
     "caminho": "/tabelapreco/get/{filial}", "escopo": "filial",
     "explica": "Preço de venda, custo e a tributação (CFOP, CSOSN, CST, PIS/COFINS…) de cada produto na loja."},
    {"grupo": "preco", "recurso": "promocoes", "titulo": "Promoções",
     "caminho": "/promocoes/get/{filial}", "escopo": "filial", "explica": "Promoções cadastradas na loja."},
    {"grupo": "preco", "recurso": "cfop", "titulo": "CFOP", "caminho": "/impostos/cfop", "escopo": "conta",
     "explica": "Tabela de CFOP do PDV."},
    {"grupo": "preco", "recurso": "csosn", "titulo": "CSOSN", "caminho": "/impostos/csosn", "escopo": "conta",
     "explica": "Tabela de CSOSN (Simples Nacional)."},
    {"grupo": "preco", "recurso": "cst", "titulo": "CST", "caminho": "/impostos/cst", "escopo": "conta",
     "explica": "Tabela de CST."},
    {"grupo": "preco", "recurso": "piscofins", "titulo": "PIS/COFINS", "caminho": "/impostos/codpiscofins",
     "escopo": "conta", "explica": "Códigos de PIS/COFINS."},
    {"grupo": "preco", "recurso": "icms", "titulo": "ICMS", "caminho": "/impostos/icms/false", "escopo": "conta",
     "explica": "Alíquotas/situações de ICMS para produto (não serviço)."},
    # Financeiro
    {"grupo": "financeiro", "recurso": "formas", "titulo": "Formas de pagamento",
     "caminho": "/formapagamentopdv/get", "escopo": "conta",
     "explica": "As finalizadoras: classificação, TEF, taxa do cartão e prazo."},
    {"grupo": "financeiro", "recurso": "descontos", "titulo": "Tipos de desconto",
     "caminho": "/tools/tipodesconto/{filial}", "escopo": "filial", "explica": "Os descontos que o caixa pode dar."},
    {"grupo": "financeiro", "recurso": "cancelamentos", "titulo": "Motivos de cancelamento",
     "caminho": "/tools/motivocancelamento/{filial}", "escopo": "filial",
     "explica": "Os motivos que o caixa escolhe ao cancelar."},
    {"grupo": "financeiro", "recurso": "entrega", "titulo": "Taxas de entrega",
     "caminho": "/delivery/get/{filial}", "escopo": "filial", "explica": "As taxas de entrega da loja no PDV."},
    # Operação
    {"grupo": "operacao", "recurso": "filiais", "titulo": "Filiais", "caminho": "/filial/get", "escopo": "conta",
     "explica": "As lojas da conta do PDV."},
    {"grupo": "operacao", "recurso": "pontos", "titulo": "Pontos de venda", "caminho": "/pontovenda/get",
     "escopo": "conta", "explica": "Os pontos de venda cadastrados."},
    {"grupo": "operacao", "recurso": "dispositivos", "titulo": "Terminais", "caminho": "/dispositivo/get",
     "escopo": "conta", "explica": "Os aparelhos (tablets/caixas) licenciados."},
    {"grupo": "operacao", "recurso": "usuarios", "titulo": "Usuários do PDV", "caminho": "/usuariopdv/get",
     "escopo": "conta", "explica": "Os operadores do caixa (sem senhas — são cortadas)."},
    {"grupo": "operacao", "recurso": "perfis", "titulo": "Perfis de usuário", "caminho": "/usuariopdv/perfil/get",
     "escopo": "conta", "explica": "O que cada perfil de operador pode fazer."},
    {"grupo": "operacao", "recurso": "configuracoes", "titulo": "Configurações da conta",
     "caminho": "/oem/configuracoes/{filial}", "escopo": "filial", "explica": "Configurações gerais da conta/loja."},
]
POR_RECURSO = {r["recurso"]: r for r in RECURSOS}
GRUPOS = {"produto": "Cadastros do produto", "preco": "Preço e impostos",
          "financeiro": "Financeiro", "operacao": "Operação"}

# ⚠️ `chave` entrou depois da primeira puxada no ar (15/12/2026): `filial/get` traz `chaveproducao` e
# `chavehomologacao` (o CSC da NFC-e), que o filtro só de senha/token deixou passar. Cortado agora, e repuxado.
_SENSIVEL = re.compile(r"(senha|password|passwd|token|secret|segredo|chave|key|csc|certificado|pin$)", re.I)
_TEXTO_MAX = 2000
_CODIGOS = ("codigo", "codProduto", "cod", "id", "Codigo", "Id", "codigoVenda", "mac", "valor")
_NOMES = ("nome", "descr", "descricao", "descricaoDetalhada", "descricaoCupom", "Nome", "Descricao",
          "nomeProduto", "titulo")
_ATIVOS = ("ativo", "status", "isativo", "Ativo", "Status", "ativa")


def limpar(x: Any) -> Any:
    """Corta campo sensível e texto gigante, em qualquer profundidade."""
    if isinstance(x, dict):
        return {k: ("(cortado)" if _SENSIVEL.search(k) else limpar(v)) for k, v in x.items()}
    if isinstance(x, list):
        return [limpar(v) for v in x]
    if isinstance(x, str) and len(x) > _TEXTO_MAX:
        return f"(omitido, {len(x)} caracteres)"
    return x


def _lista(resposta: Any) -> list[dict]:
    """A resposta do PDV vira lista de objetos, qualquer que seja o formato."""
    if isinstance(resposta, list):
        return [r if isinstance(r, dict) else {"valor": r} for r in resposta]
    if isinstance(resposta, dict):
        for chave in ("data", "itens", "lista", "Data", "items"):
            if isinstance(resposta.get(chave), list):
                return _lista(resposta[chave])
        return [resposta]
    if resposta is None:
        return []
    return [{"valor": resposta}]


def _primeiro(d: dict, chaves: tuple) -> Any:
    for k in chaves:
        if k in d and d[k] not in (None, ""):
            return d[k]
    return None


def _vazio(v: Any) -> bool:
    return v is None or v == "" or v == [] or v == {}


def raio_x(itens: list[dict]) -> dict:
    """Por campo: em quantos registros vem preenchido, quantos zerados/falsos, distintos e um exemplo."""
    campos: dict[str, dict] = {}
    for it in itens:
        for k, v in it.items():
            c = campos.setdefault(k, {"preenchidos": 0, "zerados": 0, "_vals": set(), "exemplo": None,
                                      "tipo": None})
            if _vazio(v):
                continue
            if v is False or v == 0 or v == "0":
                c["zerados"] += 1
            else:
                c["preenchidos"] += 1
                if c["exemplo"] is None:
                    ex = v if not isinstance(v, (dict, list)) else json.dumps(v, ensure_ascii=False)
                    c["exemplo"] = str(ex)[:80]
            c["tipo"] = c["tipo"] or type(v).__name__
            if len(c["_vals"]) <= 50:
                c["_vals"].add(json.dumps(v, ensure_ascii=False, sort_keys=True, default=str)[:200])
    for c in campos.values():
        c["distintos"] = len(c.pop("_vals"))
    return campos


def puxar(cur, cliente: ClientePdv, recurso: str, id_unidade: int, filial: str | None) -> dict:
    """Lê UM recurso do PDV e substitui o espelho dele. Erro de lá fica registrado, não derruba."""
    r = POR_RECURSO[recurso]
    unidade = id_unidade if r["escopo"] == "filial" else 0
    caminho = r["caminho"].replace("{filial}", str(filial or ""))
    try:
        itens = [limpar(i) for i in _lista(cliente.get(caminho))]
    except ErroPdv as e:
        cur.execute(
            """INSERT INTO pdv_espelho_puxadas (recurso, id_unidade, puxado_em, registros, erro, campos)
               VALUES (%s, %s, now(), 0, %s, NULL)
               ON CONFLICT (recurso, id_unidade) DO UPDATE
                  SET puxado_em = now(), erro = EXCLUDED.erro""",
            (recurso, unidade, (e.mensagem if "HTTP" in e.mensagem
                                else f"{e.mensagem} (HTTP {e.status or '?'})")[:500]))
        return {"recurso": recurso, "registros": 0, "erro": e.mensagem,
                "message": f"{r['titulo']}: o PDV recusou ({e.mensagem})."}

    nomes_prod: dict[str, str] = {}
    if recurso == "tabelapreco":
        cur.execute("SELECT codigo, nome FROM pdv_espelho WHERE recurso = 'produtos' AND id_unidade = 0")
        nomes_prod = {x["codigo"]: x["nome"] for x in cur.fetchall()}

    cur.execute("DELETE FROM pdv_espelho WHERE recurso = %s AND id_unidade = %s", (recurso, unidade))
    vistos: dict[str, int] = {}
    for pos, it in enumerate(itens, 1):
        cod = _primeiro(it, ("codProduto",) if recurso == "tabelapreco" else _CODIGOS)
        cod = str(cod) if cod is not None else str(pos)
        if cod in vistos:
            vistos[cod] += 1
            cod = f"{cod}#{vistos[cod]}"
        else:
            vistos[cod] = 1
        nome = _primeiro(it, _NOMES)
        if recurso == "tabelapreco":
            nome = nomes_prod.get(cod.split("#")[0]) or nome
        ativo = _primeiro(it, _ATIVOS)
        if recurso == "tabelapreco" and "pausado" in it:
            ativo = not bool(it.get("pausado"))
        ativo = bool(ativo) if isinstance(ativo, (bool, int)) else None
        cur.execute(
            """INSERT INTO pdv_espelho (recurso, id_unidade, codigo, nome, ativo, dados)
               VALUES (%s, %s, %s, %s, %s, %s)""",
            (recurso, unidade, cod[:80], str(nome)[:250] if nome is not None else None, ativo, Json(it)))
    campos = raio_x(itens)
    cur.execute(
        """INSERT INTO pdv_espelho_puxadas (recurso, id_unidade, puxado_em, registros, erro, campos)
           VALUES (%s, %s, now(), %s, NULL, %s)
           ON CONFLICT (recurso, id_unidade) DO UPDATE
              SET puxado_em = now(), registros = EXCLUDED.registros, erro = NULL, campos = EXCLUDED.campos""",
        (recurso, unidade, len(itens), Json(campos)))
    return {"recurso": recurso, "registros": len(itens), "erro": None,
            "message": f"{r['titulo']}: {len(itens)} {'registro' if len(itens) == 1 else 'registros'}."}


def visao(cur, id_unidade: int) -> list[dict]:
    """Os recursos, com a última puxada de cada um (o da conta e o da loja)."""
    cur.execute("SELECT * FROM pdv_espelho_puxadas WHERE id_unidade IN (0, %s)", (id_unidade,))
    puxadas = {(p["recurso"], p["id_unidade"]): p for p in cur.fetchall()}
    saida = []
    for r in RECURSOS:
        p = puxadas.get((r["recurso"], id_unidade if r["escopo"] == "filial" else 0))
        saida.append({**{k: r[k] for k in ("grupo", "recurso", "titulo", "escopo", "explica")},
                      "grupo_nome": GRUPOS[r["grupo"]],
                      "puxado_em": p["puxado_em"] if p else None,
                      "registros": p["registros"] if p else None,
                      "erro": p["erro"] if p else None,
                      "campos": len(p["campos"] or {}) if p else None})
    return saida


def registros(cur, recurso: str, id_unidade: int, busca: str = "", so_diferentes: bool = False,
              limite: int = 200, deslocamento: int = 0) -> dict:
    """Os registros de um recurso, com o raio-X dos campos. Na tabela de preço, o preço daqui ao lado."""
    r = POR_RECURSO[recurso]
    unidade = id_unidade if r["escopo"] == "filial" else 0
    cur.execute("SELECT * FROM pdv_espelho_puxadas WHERE recurso = %s AND id_unidade = %s", (recurso, unidade))
    p = cur.fetchone()
    filtro, args = "", [recurso, unidade]
    if busca.strip():
        filtro = " AND (e.nome ILIKE %s OR e.codigo ILIKE %s)"
        args += [f"%{busca.strip()}%", f"{busca.strip()}%"]
    linhas: list[dict] = []
    if recurso == "tabelapreco":
        mapa = vinculo.de_para(cur)
        cur.execute(f"SELECT e.codigo, e.nome, e.ativo, e.dados FROM pdv_espelho e "
                    f"WHERE e.recurso = %s AND e.id_unidade = %s{filtro} ORDER BY e.nome NULLS LAST, e.codigo",
                    args)
        todas = cur.fetchall()
        ids = {mapa.get(x["codigo"].split("#")[0]) for x in todas} - {None}
        precos: dict[int, Any] = {}
        if ids:
            cur.execute(
                """SELECT DISTINCT ON (id_produto) id_produto, preco_venda
                     FROM produto_precos
                    WHERE id_produto = ANY(%s) AND vigente_ate IS NULL
                      AND (id_unidade = %s OR id_unidade IS NULL)
                    ORDER BY id_produto, (id_unidade IS NULL)""", (list(ids), id_unidade))
            precos = {x["id_produto"]: x["preco_venda"] for x in cur.fetchall()}
        for x in todas:
            idp = mapa.get(x["codigo"].split("#")[0])
            v_pdv = x["dados"].get("valor")
            v_aqui = precos.get(idp) if idp else None
            dif = idp is None or v_aqui is None or v_pdv is None or abs(float(v_aqui) - float(v_pdv)) >= 0.005
            if so_diferentes and not dif:
                continue
            linhas.append({**x, "id_produto": idp, "preco_botane": v_aqui, "diferente": dif})
        total = len(linhas)
        linhas = linhas[deslocamento:deslocamento + limite]
    else:
        cur.execute(f"SELECT count(*) AS n FROM pdv_espelho e WHERE e.recurso = %s AND e.id_unidade = %s{filtro}",
                    args)
        total = cur.fetchone()["n"]
        cur.execute(f"SELECT e.codigo, e.nome, e.ativo, e.dados FROM pdv_espelho e "
                    f"WHERE e.recurso = %s AND e.id_unidade = %s{filtro} "
                    f"ORDER BY e.nome NULLS LAST, e.codigo LIMIT %s OFFSET %s", args + [limite, deslocamento])
        linhas = cur.fetchall()
    return {"recurso": {**{k: r[k] for k in ("grupo", "recurso", "titulo", "escopo", "explica")},
                        "grupo_nome": GRUPOS[r["grupo"]]},
            "puxado_em": p["puxado_em"] if p else None, "erro": p["erro"] if p else None,
            "campos": (p["campos"] or {}) if p else {}, "total": total, "itens": linhas}


# ------------------------------------------------------------------ modelos da API (ajuda)

# As rotas cujo MODELO interessa: as de leitura do espelho e as de gravação de um envio futuro.
ROTAS_MODELO = [
    "GET-produtos-get", "POST-produtos-save", "PUT-produtos-update", "POST-produtos-saveunidades",
    "GET-grupoprodutos-get", "POST-grupoprodutos-save",
    "GET-tabelapreco-get-filial_id", "POST-tabelapreco-save",
    "GET-impressoras-get", "GET-classes-get", "GET-modificador-get-codFilial-data",
    "GET-promocoes-get-codFilial", "GET-formapagamentopdv-get", "POST-formapagamentopdv-save",
    "GET-tools-tipodesconto-CodFilial", "GET-tools-motivocancelamento-CodFilial", "GET-delivery-get-codFilial",
    "GET-filial-get", "GET-pontovenda-get", "GET-dispositivo-get", "GET-usuariopdv-get",
    "GET-usuariopdv-perfil-get", "GET-oem-configuracoes-codfilial",
    "GET-cupom-get-VendaId-CodFilial", "GET-cupom-getDadosFiscais-VendaId-CodFilial-MacTerminal",
    "GET-sangriasuprimento-getSangria-dataApartirDe", "GET-conferenciacaixa-getByCodigo-codigo",
    "GET-estoque-get-CodFilial", "GET-cliente-get-id", "POST-integrador-savePedido",
]

_TABELA = re.compile(r"<table[^>]*help-page-table[^>]*>(.*?)</table>", re.S | re.I)
_LINHA = re.compile(r"<tr>(.*?)</tr>", re.S | re.I)
_CELULA = re.compile(r"<td[^>]*>(.*?)</td>", re.S | re.I)
_MODELO = re.compile(r"ResourceModel\?modelName=([\w.]+)")


def _texto(h: str) -> str:
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", h))).strip()


def ler_tabelas(pagina: str) -> dict[str, list[dict]]:
    """As tabelas de campos de uma página de ajuda do ASP.NET, por seção (h2/h3 anterior)."""
    secoes: dict[str, list[dict]] = {}
    for m in _TABELA.finditer(pagina):
        antes = pagina[:m.start()]
        titulos = re.findall(r"<h[23][^>]*>(.*?)</h[23]>", antes, re.S | re.I)
        h2 = re.findall(r"<h2[^>]*>(.*?)</h2>", antes, re.S | re.I)
        secao = " ▸ ".join(t for t in (_texto(h2[-1]) if h2 else "", _texto(titulos[-1]) if titulos else "") if t)
        campos = []
        for linha in _LINHA.findall(m.group(1)):
            cel = _CELULA.findall(linha)
            if len(cel) < 3:
                continue
            modelo = _MODELO.search(cel[2])
            campos.append({"nome": _texto(cel[0]), "descricao": _texto(cel[1]), "tipo": _texto(cel[2]),
                           "info": _texto(cel[3]) if len(cel) > 3 else "",
                           "modelo": modelo.group(1) if modelo else None})
        secoes.setdefault(secao or "Campos", []).extend(campos)
    return secoes


def ler_modelos(cur, cliente: ClientePdv, rotas: list[str], http_get=None, pausa: float = 0.6) -> dict:
    """Lê as páginas de ajuda (só leitura) e guarda os campos. Segue os sub-modelos um nível."""
    import httpx

    def baixar(caminho: str) -> str:
        if http_get:
            return http_get(caminho)
        r = httpx.get(f"{BASE}/Help/{caminho}", headers={"Authorization": f"Bearer {cliente.token()}"},
                      timeout=40)
        if r.status_code >= 400:
            raise ErroPdv(f"HTTP {r.status_code}", r.status_code)
        return r.text

    lidas, erros = 0, 0
    for rota in rotas:
        try:
            secoes = {k: v for k, v in ler_tabelas(baixar(f"Api/{rota}")).items()
                      if not (rota.startswith(("POST", "PUT")) and k.startswith("Response"))}
            sub: dict[str, list[dict]] = {}
            # ⚠️ Os `System.*` (HttpResponseMessage da resposta) são ruído do ASP.NET, não campo do PDV.
            modelos = {c["modelo"] for cs in secoes.values() for c in cs
                       if c["modelo"] and not c["modelo"].startswith("System.")}
            for nome in sorted(modelos)[:12]:
                time.sleep(pausa)
                try:
                    s = ler_tabelas(baixar(f"ResourceModel?modelName={nome}"))
                    sub[nome] = [c for cs in s.values() for c in cs]
                except ErroPdv:
                    sub[nome] = []
            cur.execute(
                """INSERT INTO pdv_modelos (rota, campos, erro, lido_em) VALUES (%s, %s, NULL, now())
                   ON CONFLICT (rota) DO UPDATE SET campos = EXCLUDED.campos, erro = NULL, lido_em = now()""",
                (rota, Json({"secoes": secoes, "submodelos": sub})))
            lidas += 1
        except (ErroPdv, Exception) as e:  # noqa: BLE001 — rota que falha não derruba o lote
            msg = getattr(e, "mensagem", None) or str(e)
            cur.execute(
                """INSERT INTO pdv_modelos (rota, campos, erro, lido_em) VALUES (%s, '{}'::jsonb, %s, now())
                   ON CONFLICT (rota) DO UPDATE SET erro = EXCLUDED.erro, lido_em = now()""",
                (rota, msg[:500]))
            erros += 1
        time.sleep(pausa)
    return {"lidas": lidas, "erros": erros,
            "message": f"{lidas} {'modelo lido' if lidas == 1 else 'modelos lidos'}"
                       + (f", {erros} com erro" if erros else "") + "."}


def modelos(cur) -> list[dict]:
    cur.execute("SELECT rota, campos, erro, lido_em FROM pdv_modelos ORDER BY rota")
    return cur.fetchall()
