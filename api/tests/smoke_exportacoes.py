"""Teste de fumaça da exportação: catálogo, filtros e os dois formatos.

Baixar era um clique cego. O botão de `/produtos` despejava os 3.226 do
cadastro, sempre; o de saldos trazia todos os locais; e o razão MANDAVA
`id_produto` que o servidor ignorava — filtrar um produto na tela e baixar dava
a planilha inteira, calada.

O que este arquivo cobra:

1. o catálogo existe, e cada relatório declara os filtros DELE
2. o catálogo respeita permissão — não é porta lateral
3. a extensão do caminho é o formato, e a URL não mente
4. planilha e PDF saem do MESMO recorte (a contagem de linhas bate)
5. o filtro realmente corta — e corta no servidor
6. o produto do razão deixou de ser ignorado
7. a prévia responde antes do botão, e diz se cabe em PDF
8. os dois relatórios COMPOSTOS continuam com os dois quadros
9. formato e relatório que não existem respondem com frase, não com 500
10. a ficha técnica sai para o papel, com o modo de preparo junto
11. e o PDF da ficha NÃO é a porta lateral do custo
12. o nome do arquivo carrega o nome do REGISTRO
13. a folha de UM produto, com o bloco de estoque sob a permissão dele
14. todo PDF sai em papel timbrado e diz quem o emitiu

    python tests/smoke_exportacoes.py            (API de pé na 9200)

⚠️ Cria os PRÓPRIOS produtos e movimentos, com marca de tempo, e afirma sobre
eles: a base é compartilhada com as outras suítes e tem milhares de linhas.
"""

import atexit
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

# ⚠️ O `.` é para o bloco 11, que importa `services` direto: rodando
# `python tests/smoke_exportacoes.py`, o `sys.path[0]` é a pasta do SCRIPT, não
# a de onde se chamou — e `services` não estaria no caminho.
sys.path.insert(0, "tests")
sys.path.insert(0, ".")
from comum import garantir_local, preservar_logo  # noqa: E402

# ⚠️ Importados no TOPO: alguns blocos afirmam sobre funções puras (o slug do
# nome de arquivo, o teto do PDF, o papel timbrado) que HTTP não alcança, e
# importar no meio do arquivo fazia o bloco de cima estourar com NameError
# quando a ordem dos blocos mudava.
import io  # noqa: E402
from pathlib import Path as _Caminho  # noqa: E402
from PIL import Image as _Imagem  # noqa: E402
import arquivos  # noqa: E402
from database import get_cursor  # noqa: E402
from fastapi import HTTPException  # noqa: E402
from services import exportacao as _exp  # noqa: E402
from services import exportacao_catalogo as _cat  # noqa: E402

BASE = "http://127.0.0.1:9200"
ADMIN = ("admin@botane.com.br", "botane123")
COZINHA = ("cozinha.teste@botane.com.br", "cozinha12345")

ok = 0
falhas: list[str] = []


def chamar(metodo, caminho, corpo=None, token=None, bruto=False):
    caminho = urllib.parse.quote(caminho, safe="/?=&")
    req = urllib.request.Request(BASE + caminho, method=metodo)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    dados = json.dumps(corpo, default=str).encode() if corpo is not None else None
    try:
        with urllib.request.urlopen(req, dados, timeout=180) as r:
            conteudo = r.read()
            if bruto:
                return r.status, conteudo, dict(r.headers)
            return r.status, json.loads(conteudo or b"null")
    except urllib.error.HTTPError as e:
        cru = e.read()
        try:
            corpo_erro = json.loads(cru or b"null")
        except json.JSONDecodeError:
            corpo_erro = {"detail": cru.decode(errors="replace")}
        return (e.code, corpo_erro, {}) if bruto else (e.code, corpo_erro)


def checar(nome, condicao, extra=""):
    global ok
    if condicao:
        ok += 1
        print(f"  ok   {nome}")
    else:
        falhas.append(nome)
        print(f"  FALHA {nome} {extra}")


def exportado_do_nome(disposicao: str) -> str:
    """O nome do arquivo dentro do Content-Disposition."""
    marca_ = 'filename="'
    if marca_ not in disposicao:
        return ""
    return disposicao.split(marca_, 1)[1].split('"', 1)[0]


def linhas_do_csv(texto: str) -> int:
    """As linhas de DADO: o CSV leva título, data, resumo e cabeçalho antes."""
    return sum(1 for l in texto.splitlines() if l.strip())


st, r = chamar("POST", "/auth/login", {"email": ADMIN[0], "senha": ADMIN[1]})
if st != 200:
    print("API não respondeu ao login:", st, r)
    sys.exit(1)
token = r["access_token"]

# ⚠️ **A logo real da casa volta no fim.** Esta suíte sobe uma de teste por cima
# e a apaga depois — e a apagada era a do cliente. Mesma lição do
# `preservar_credenciais`: suíte devolve o que encontrou.
preservar_logo(BASE, token)

marca = str(time.time_ns() // 100)[-6:]
hoje = date.today()
periodo = f"inicio={hoje.replace(day=1)}&fim={hoje}"
id_local = garantir_local(chamar, token)["id"]

criados: list[int] = []


fichas_criadas: list[int] = []


def limpar():
    # ⚠️ A ficha sai ANTES dos produtos: o produto com ficha não se apaga.
    for id_f in fichas_criadas:
        chamar("DELETE", f"/fichas/{id_f}", token=token)
    for id_p in criados:
        chamar("DELETE", f"/produtos/{id_p}", token=token)


atexit.register(limpar)


print("1. o catálogo dos relatórios")
st, catalogo = chamar("GET", "/exportar/catalogo", token=token)
checar("o servidor publica o catálogo", st == 200 and isinstance(catalogo, list), st)
chaves = {c["chave"] for c in catalogo}
checar("com os oito relatórios da casa",
       {"saldos", "movimentos", "produtos", "vencimentos",
        "cmv", "abc", "movimentacao", "precos", "precos-pdv"} <= chaves, sorted(chaves))

porchave = {c["chave"]: c for c in catalogo}
filtros_de = lambda k: [f["nome"] for f in porchave[k]["filtros"]]  # noqa: E731
checar("o cadastro filtra por tipo, categoria, setor, situação e PDV",
       set(filtros_de("produtos")) == {"tipos_produto", "categorias", "setores", "situacao",
                                       "pdv_produto"},
       filtros_de("produtos"))
checar("o razão filtra por período, movimento, local e produto",
       {"periodo", "tipos_movimento", "locais", "produtos"} <= set(filtros_de("movimentos")),
       filtros_de("movimentos"))

# ⚠️ As opções vêm RESOLVIDAS: sem isso a janela precisaria de quatro
# requisições a mais só para saber o que oferecer, e piscaria quatro vezes.
locais_no_catalogo = next(f for f in porchave["saldos"]["filtros"] if f["nome"] == "locais")
checar("e as opções vêm resolvidas, prontas para a tela",
       locais_no_catalogo.get("opcoes") and "nome" in locais_no_catalogo["opcoes"][0],
       str(locais_no_catalogo.get("opcoes"))[:80])
# ⚠️ Produto NÃO é lista de caixinhas: são milhares. O tipo diz isso à tela.
produtos_filtro = next(f for f in porchave["saldos"]["filtros"] if f["nome"] == "produtos")
checar("produto é busca, não lista de caixinhas",
       produtos_filtro["tipo"] == "produtos" and "opcoes" not in produtos_filtro,
       produtos_filtro)

# Os rótulos dos movimentos saem de `estoque.ROTULOS`, não de uma lista copiada.
st, tipos_tela = chamar("GET", "/estoque/tipos-movimento", token=token)
tipos_catalogo = {o["valor"] for f in porchave["movimentos"]["filtros"]
                  if f["nome"] == "tipos_movimento" for o in f["opcoes"]}
checar("os tipos de movimento do filtro são os mesmos da tela",
       tipos_catalogo == {t["tipo"] for t in tipos_tela}, sorted(tipos_catalogo)[:4])


print("2. o catálogo respeita permissão")
st, r = chamar("POST", "/auth/login", {"email": COZINHA[0], "senha": COZINHA[1]})
if st == 200:
    tk = r["access_token"]
    st, cat_coz = chamar("GET", "/exportar/catalogo", token=tk)
    coz = {c["chave"] for c in cat_coz}
    checar("a cozinha vê o estoque (ela consulta saldos)", "saldos" in coz, sorted(coz))
    checar("e NÃO vê o CMV nem o cadastro", not ({"cmv", "produtos"} & coz), sorted(coz))
    st, _r, _h = chamar("GET", "/exportar/cmv.csv", token=tk, bruto=True)
    checar("e a rota, na unha, é barrada igual", st == 403, st)
else:
    print("  (sem usuário de cozinha nesta base — bloco pulado)")


print("3. a extensão do caminho é o formato")
st, csv, cab = chamar("GET", "/exportar/saldos.csv", token=token, bruto=True)
checar("planilha sai como CSV", st == 200 and csv[:3] == b"\xef\xbb\xbf", (st, csv[:6]))
checar("e o nome do arquivo termina em .csv",
       ".csv\"" in cab.get("content-disposition", ""), cab.get("content-disposition"))
# ⚠️ (08/12/2026) Com filtro: a base de testes passou de 5.000 linhas de saldo e o PDF recusa (400, de propósito).
st, pdf, cab = chamar("GET", "/exportar/saldos.pdf?tipos_produto=UTENSILIO", token=token, bruto=True)
checar("PDF sai como PDF", st == 200 and pdf[:4] == b"%PDF", (st, pdf[:6]))
checar("e o nome do arquivo termina em .pdf",
       ".pdf\"" in cab.get("content-disposition", ""), cab.get("content-disposition"))


print("4. o filtro corta, e corta no servidor")
st, prod = chamar("POST", "/produtos", {
    "codigo": f"EXP{marca}", "nome": f"Exp insumo {marca}",
    "tipo": "INSUMO", "um_estoque": "KG", "id_local_padrao": id_local,
}, token=token)
checar("cria o insumo desta rodada", st == 201, (st, prod))
id_produto = prod.get("id")
criados.append(id_produto)
st, _ = chamar("POST", "/estoque/entradas", {
    "id_produto": id_produto, "quantidade": 4, "custo_unitario": 9,
    "id_local": id_local,
}, token=token)
checar("e uma entrada para ele existir no razão", st in (200, 201), st)

st, tudo, _ = chamar("GET", "/exportar/saldos.csv", token=token, bruto=True)
tudo = tudo.decode("utf-8")
st, so_um, _ = chamar("GET", f"/exportar/saldos.csv?produtos={id_produto}",
                      token=token, bruto=True)
so_um = so_um.decode("utf-8")
# ⚠️ `.upper()`: o gatilho da migração 036 normaliza o nome no banco, e a suíte
# afirma sobre o que foi GRAVADO, não sobre o que mandou.
nome = f"Exp insumo {marca}".upper()
checar("sem filtro, o produto está na planilha", nome in tudo)
checar("com o filtro, ele continua lá", nome in so_um)
checar("e o resto sai", linhas_do_csv(so_um) < linhas_do_csv(tudo),
       (linhas_do_csv(so_um), linhas_do_csv(tudo)))

st, so_tipo, _ = chamar("GET", "/exportar/produtos.csv?tipos_produto=UTENSILIO",
                        token=token, bruto=True)
checar("o cadastro filtrado por tipo não traz o insumo desta rodada",
       nome not in so_tipo.decode("utf-8"))

# 🔑 (20/10/2026, pedido do dono: "listar todos os campos do cadastro, principalmente
# na planilha") A planilha leva o cadastro inteiro; o PDF, os principais.
st, cad, _ = chamar("GET", f"/exportar/produtos.csv?tipos_produto=INSUMO", token=token, bruto=True)
cad = cad.decode("utf-8")
_cabecalho = next((l for l in cad.splitlines() if l.startswith("Código;")), "")
checar("a planilha do cadastro traz todos os campos (nome curto, locais, PDV, "
       "fornecedores, cardápio)",
       all(c in _cabecalho for c in ("Nome curto", "Local padrão", "Local de venda",
                                     "Controla estoque", "Código no PDV",
                                     "Fornecedores", "Nome no cardápio", "Observação")), _cabecalho)
# ⚠️ (21/10/2026, pedido do dono) "Todos" é o que a tela mostra: os internos ficam de fora.
checar("e não traz os campos internos (código e unidade do Omie, origem, datas)",
       not any(c in _cabecalho for c in ("Código no Omie", "Un. no Omie", "Origem do cadastro",
                                         "Cadastrado em", "Revisado em", "Sincronizado em")),
       _cabecalho)
checar("e o custo de referência, para quem vê custo", "Custo de referência" in _cabecalho,
       _cabecalho)
# ⚠️ O PDF tem teto de linhas: o recorte é o primeiro tipo que cabe nele.
_tipo_pdf = next((t for t in ("KIT", "UTENSILIO", "MATERIAL_OPERACIONAL", "EMBALAGEM", "PRODUZIDO")
                  if (chamar("GET", f"/exportar/produtos/previa?tipos_produto={t}",
                             token=token)[1] or {}).get("cabe_no_pdf")), "KIT")
st, pdf_cad, _ = chamar("GET", f"/exportar/produtos.pdf?tipos_produto={_tipo_pdf}",
                        token=token, bruto=True)
checar("o PDF do cadastro continua saindo", st == 200 and pdf_cad[:4] == b"%PDF", (st, _tipo_pdf))

print("4b. o relatório de pessoas")
# 🔑 (20/10/2026, pedido do dono: "baixar um relatório de pessoas, com filtros padrões")
checar("o catálogo tem o relatório de pessoas, com tipo, situação e busca",
       "pessoas" in chaves
       and set(filtros_de("pessoas")) == {"tipo_pessoa", "situacao_pessoa", "busca_pessoa"},
       filtros_de("pessoas") if "pessoas" in chaves else sorted(chaves))
st, _forn = chamar("POST", "/fornecedores", {"nome": f"Exp Pessoa Fornece {marca}",
                                             "fornecedor": True}, token=token)
st, _func = chamar("POST", "/fornecedores", {"nome": f"Exp Pessoa Equipe {marca}",
                                             "fornecedor": False, "cupom_base": "CUSTO"},
                   token=token)
try:
    st, pes, cab = chamar("GET", f"/exportar/pessoas.csv?busca_pessoa={marca}",
                          token=token, bruto=True)
    pes = pes.decode("utf-8")
    checar("a planilha de pessoas sai, com o nome do arquivo certo",
           st == 200 and "pessoas" in exportado_do_nome(cab.get("content-disposition", "")),
           (st, cab.get("content-disposition")))
    checar("e a busca traz as duas desta rodada",
           f"EXP PESSOA FORNECE {marca}" in pes.upper() and f"EXP PESSOA EQUIPE {marca}" in pes.upper(),
           pes[:300])
    # ⚠️ (21/10/2026, pedido do dono) Só o que a tela da pessoa mostra.
    _cab_pes = next((l for l in pes.splitlines() if l.startswith("Nome;")), "")
    checar("a planilha de pessoas não traz o código no Omie nem a data de cadastro",
           "Nome fantasia" in _cab_pes and "Código no Omie" not in _cab_pes
           and "Cadastrada em" not in _cab_pes, _cab_pes)
    checar("com tipo e política do cupom na linha",
           "não fornecedor" in pes and "pelo custo" in pes, pes[-400:])
    st, so_outras, _ = chamar(
        "GET", f"/exportar/pessoas.csv?busca_pessoa={marca}&tipo_pessoa=outra",
        token=token, bruto=True)
    so_outras = so_outras.decode("utf-8").upper()
    checar("o filtro 'não fornecedores' deixa só a da equipe",
           f"EXP PESSOA EQUIPE {marca}" in so_outras
           and f"EXP PESSOA FORNECE {marca}" not in so_outras, so_outras[:300])
    chamar("DELETE", f"/fornecedores/{_forn.get('id')}", token=token)
    st, so_ativas, _ = chamar(
        "GET", f"/exportar/pessoas.csv?busca_pessoa={marca}&situacao_pessoa=ativas",
        token=token, bruto=True)
    checar("e 'ativas' deixa de fora a que foi desativada",
           f"EXP PESSOA FORNECE {marca}" not in so_ativas.decode("utf-8").upper())
    st, pdf_pes, _ = chamar("GET", f"/exportar/pessoas.pdf?busca_pessoa={marca}",
                            token=token, bruto=True)
    checar("o PDF de pessoas sai", st == 200 and pdf_pes[:4] == b"%PDF", st)
finally:
    for _p in (_forn, _func):
        if (_p or {}).get("id"):
            chamar("DELETE", f"/fornecedores/{_p['id']}", token=token)


print("5. o produto do razão deixou de ser ignorado")
# ⚠️ Era o defeito que o próprio endpoint dizia existir para evitar: a tela
# mandava `id_produto`, o servidor não lia, e a planilha vinha inteira.
st, razao_um, _ = chamar(
    "GET", f"/exportar/movimentos.csv?{periodo}&produtos={id_produto}",
    token=token, bruto=True)
razao_um = razao_um.decode("utf-8")
st, razao_tudo, _ = chamar("GET", f"/exportar/movimentos.csv?{periodo}",
                           token=token, bruto=True)
checar("o razão de um produto traz o produto", nome in razao_um)
checar("e é menor que o razão inteiro",
       linhas_do_csv(razao_um) < linhas_do_csv(razao_tudo.decode("utf-8")),
       linhas_do_csv(razao_um))

st, por_tipo, _ = chamar(
    "GET", f"/exportar/movimentos.csv?{periodo}&tipos_movimento=ENTRADA_MANUAL"
           f"&produtos={id_produto}", token=token, bruto=True)
checar("e o filtro de movimento aceita mais de um valor", nome in por_tipo.decode("utf-8"))
st, sem_nada, _ = chamar(
    "GET", f"/exportar/movimentos.csv?{periodo}&tipos_movimento=SAIDA_VENDA"
           f"&produtos={id_produto}", token=token, bruto=True)
checar("e um movimento que não houve devolve nada deste produto",
       nome not in sem_nada.decode("utf-8"))


print("6. a prévia responde antes do botão")
st, p_tudo = chamar("GET", "/exportar/saldos/previa", token=token)
st2, p_um = chamar("GET", f"/exportar/saldos/previa?produtos={id_produto}", token=token)
checar("a prévia diz quantas linhas viriam", st == 200 and p_tudo["linhas"] > 0, p_tudo)
checar("e o filtro estreita o número", p_um["linhas"] < p_tudo["linhas"], (p_um, p_tudo))
checar("ela diz também se cabe em PDF",
       "cabe_no_pdf" in p_tudo and "maximo_pdf" in p_tudo, p_tudo)
# ⚠️ A prévia tem de contar o ARQUIVO, anexo incluído: o CMV é 10 linhas de
# apuração mais a margem por prato, e dizer "10" faria o contador abrir outra coisa.
st, p_cmv = chamar("GET", f"/exportar/cmv/previa?{periodo}", token=token)
# ⚠️ **Contra o TAMANHO do anexo, não contra "> 10".** Numa base sem venda a
# margem por prato vem vazia e o arquivo tem só as 10 linhas da apuração — a
# versão anterior lia isso como "o anexo sumiu" e acusava um defeito que não
# existe. O que se afirma é a soma: apuração + anexo, seja qual for o anexo.
# ⚠️ **Com o teto no MAXIMO.** O endpoint corta em 50 por padrao e o
# relatorio leva o anexo INTEIRO: comparar um com o outro dizia que o
# arquivo tinha linha demais, quando quem estava cortado era a consulta.
st, _margem = chamar("GET", f"/cmv/margem?{periodo}&limite=200", token=token)
_anexo = len(_margem or []) if isinstance(_margem, list) else 0
# ⚠️ **A apuração não tem sempre 10 linhas** (03/11/2026): com mais de um motivo de
# consumo interno no período (134), o arquivo abre o consumo interno por motivo, uma
# linha cada. No começo do mês, os documentos de teste de várias suítes caem no mesmo
# período e o "10" fixo acusava um defeito que não existe.
_st, _apur = chamar("GET", f"/cmv/apuracao?{periodo}", token=token)
_motivos = len((_apur or {}).get("consumo_por_motivo") or [])
_base = 10 + (_motivos if _motivos > 1 else 0)
# ⚠️ Acima do teto do endpoint a igualdade deixa de valer — e ai o que se
# afirma e o que importa: o anexo ESTA no arquivo, nao so a apuracao.
if _anexo < 200:
    checar("e conta o anexo junto no relatório composto",
           p_cmv["linhas"] == _base + _anexo, (p_cmv, _base, _anexo))
else:
    checar("e conta o anexo junto no relatório composto",
           p_cmv["linhas"] > _base + _anexo - 1, (p_cmv, _base, _anexo))


print("7. planilha e PDF saem do MESMO recorte")
st, csv_um, _ = chamar("GET", f"/exportar/saldos.csv?produtos={id_produto}",
                       token=token, bruto=True)
st, pdf_um, _ = chamar("GET", f"/exportar/saldos.pdf?produtos={id_produto}",
                       token=token, bruto=True)
checar("os dois formatos respondem ao mesmo filtro",
       st == 200 and pdf_um[:4] == b"%PDF" and nome in csv_um.decode("utf-8"), st)
# O PDF é binário e comprimido: o que se afirma dele é que existe, que é PDF, e
# que o recorte chegou (a prévia acima já provou o número).


print("8. os relatórios compostos continuam com os dois quadros")
st, cmv, _ = chamar("GET", f"/exportar/cmv.csv?{periodo}", token=token, bruto=True)
cmv = cmv.decode("utf-8")
checar("o arquivo do contador tem a apuração", "Composição do CMV" in cmv)
checar("e a margem por prato junto", "Margem por prato" in cmv)
# ⚠️ O BOM só vale no COMEÇO do arquivo: um solto no meio vira caractere
# invisível numa célula do Excel. O anexo era emendado com o dele.
checar("com um BOM só, no começo", cmv.count("﻿") == 1, cmv.count("﻿"))

st, precos, _ = chamar("GET", f"/exportar/precos.csv?{periodo}", token=token, bruto=True)
precos = precos.decode("utf-8")
checar("o arquivo do fornecedor tem a evolução de preço", "Evolução de preço" in precos)
checar("e o peso por setor junto", "Onde o custo pesa" in precos)
checar("com um BOM só, no começo", precos.count("﻿") == 1, precos.count("﻿"))

st, cmv_pdf, _ = chamar("GET", f"/exportar/cmv.pdf?{periodo}", token=token, bruto=True)
checar("e o PDF do composto também sai", st == 200 and cmv_pdf[:4] == b"%PDF", st)


print("9. o que não existe responde com frase, não com 500")
st, r, _ = chamar("GET", "/exportar/saldos.xls", token=token, bruto=True)
checar("formato que não existe dá 400", st == 400, st)
checar("e a frase nomeia os que existem", "csv" in str(r.get("detail")), r)
st, r, _ = chamar("GET", "/exportar/nao-existe.csv", token=token, bruto=True)
checar("relatório que não existe dá 404", st == 404, st)
checar("e a frase lista os que existem", "saldos" in str(r.get("detail")), r)
st, r = chamar("GET", "/exportar/nao-existe/previa", token=token)
checar("a prévia de um relatório inexistente também dá 404", st == 404, st)


print("10. a folha de contagem tem os dois formatos")
st, invs = chamar("GET", "/inventarios", token=token)
lista = invs["itens"] if isinstance(invs, dict) and "itens" in invs else invs
if lista:
    id_inv = lista[0]["id"]
    st, folha, cab = chamar(f"GET", f"/exportar/inventario/{id_inv}.csv",
                            token=token, bruto=True)
    checar("a folha sai em planilha", st == 200 and folha[:3] == b"\xef\xbb\xbf", st)
    st, folha_pdf, _ = chamar("GET", f"/exportar/inventario/{id_inv}.pdf",
                              token=token, bruto=True)
    checar("e em PDF, que é o formato de quem vai IMPRIMIR e contar no papel",
           st == 200 and folha_pdf[:4] == b"%PDF", st)
else:
    print("  (nenhum inventário nesta base — bloco pulado)")


print("11. a ficha técnica sai para o papel")
# A ficha existe para ser SEGUIDA, e quem segue está de pé na cozinha.
st, insumo_f = chamar("POST", "/produtos", {
    "codigo": f"FIN{marca}", "nome": f"Fic insumo {marca}",
    "tipo": "INSUMO", "um_estoque": "KG", "id_local_padrao": id_local,
}, token=token)
st, prato = chamar("POST", "/produtos", {
    "codigo": f"FPR{marca}", "nome": f"Fic prato {marca}",
    "tipo": "PRODUZIDO", "um_estoque": "UN", "producao_propria": True,
    "id_local_padrao": id_local,
}, token=token)
criados.extend([insumo_f.get("id"), prato.get("id")])
MODO = "1. Misture tudo." + chr(10) + "2. Asse por 40 minutos."
st, fic = chamar("POST", "/fichas", {
    "id_produto": prato.get("id"), "rendimento_qtd": 2, "rendimento_um": "UN",
    "porcoes": 4, "modo_preparo": MODO, "observacao": f"Nota da ficha {marca}",
    "alergenos": "glúten",
    "itens": [{"id_insumo": insumo_f.get("id"), "qtd_bruta": 0.5, "um": "KG"}],
}, token=token)
checar("cria a ficha desta rodada", st == 201, (st, fic))
id_ficha = fic.get("id")
fichas_criadas.append(id_ficha)

st, folha_csv, cab = chamar(f"GET", f"/exportar/ficha/{id_ficha}.csv", token=token, bruto=True)
folha_csv = folha_csv.decode("utf-8")
checar("a ficha sai em planilha", st == 200, st)
checar("com o nome do prato no título",
       f"Fic prato {marca}".upper() in folha_csv, folha_csv[:60])
checar("e o ingrediente na tabela", f"Fic insumo {marca}".upper() in folha_csv)
checar("com rendimento e porções no resumo",
       "Rendimento;2 UN" in folha_csv and "Porções;4" in folha_csv, folha_csv[:300])
# ⚠️ Texto montado à mão escapa da formatação: o rendimento saía "2.0000 UN",
# com ponto decimal, no meio de um CSV que usa vírgula em todo o resto.
checar("e o número do rendimento com vírgula, não com ponto",
       "2.0000" not in folha_csv, folha_csv[:300])
# ⚠️ O modo de preparo NÃO é tabela: é o texto que a cozinha lê enquanto faz.
checar("o modo de preparo vai junto", "Modo de preparo" in folha_csv and
       "Asse por 40 minutos" in folha_csv, folha_csv[-300:])
checar("e a observação da ficha também", f"Nota da ficha {marca}" in folha_csv)
# ⚠️ Coluna sem informação sai: numa receita simples "Qtd líquida" e
# "Observação" vêm vazias em toda linha, e três colunas mortas empurram o
# documento para paisagem.
checar("coluna vazia não entra na ficha", "Qtd líquida" not in folha_csv, folha_csv[:400])

st, folha_pdf, _ = chamar(f"GET", f"/exportar/ficha/{id_ficha}.pdf", token=token, bruto=True)
checar("e sai em PDF, que é o formato de quem vai IMPRIMIR",
       st == 200 and folha_pdf[:4] == b"%PDF", st)

# 🔑 **A folha OPERACIONAL, que fica na cozinha** (pedido do dono, 08/10/2026:
# *"onde ficará o papel na cozinha, não precisa ter custos, e aquela tabela ao
# lado da foto, somente os dados pertinentes à ficha mesmo"*). ⚠️ Pedida pelo
# ADMINISTRADOR, que pode ver custo: é justamente quem imprime, e o papel não
# pode levar a margem do prato para a parede.
st, oper, cab_op = chamar("GET", f"/exportar/ficha/{id_ficha}.csv?operacional=true",
                          token=token, bruto=True)
oper = oper.decode("utf-8")
checar("a ficha operacional sai", st == 200, st)
checar("com a receita e o preparo",
       f"Fic insumo {marca}".upper() in oper and "Asse por 40 minutos" in oper, oper[:300])
checar("e o que se usa na bancada: rendimento e porções",
       "Rendimento;2 UN" in oper and "Porções;4" in oper, oper[:300])
checar("sem custo NENHUM, mesmo para quem pode ver custo",
       "Custo" not in oper, oper[:500])
checar("e sem os dados de escritório",
       "Código do produto" not in oper and "Situação" not in oper
       and "Homologada" not in oper, oper[:400])
checar("o arquivo se chama operacional, para não se confundir com o outro",
       "-operacional" in cab_op.get("content-disposition", ""),
       cab_op.get("content-disposition"))
st, oper_pdf, _ = chamar("GET", f"/exportar/ficha/{id_ficha}.pdf?operacional=true",
                         token=token, bruto=True)
checar("e sai em PDF também", st == 200 and oper_pdf[:4] == b"%PDF", st)
# ⚠️ A ficha normal continua levando o custo para quem pode vê-lo: a opção
# TIRA, e só quando pedida.
checar("a ficha completa continua com o custo", "Custo da receita" in folha_csv,
       folha_csv[:400])
# ⚠️ Ficha técnica é um CARTÃO DE RECEITA: sai em RETRATO, que é a forma do
# papel que se prende no armário da cozinha. Com o corte automático de largura
# ela caía em paisagem assim que a receita usava fator de correção.
caixa = re.search(rb"/MediaBox[^]]*]", folha_pdf)
retrato = caixa and b"595.2756 841.8898" in caixa.group(0)
checar("em retrato, que é a forma do papel que se pendura", bool(retrato),
       caixa.group(0) if caixa else None)

# ⚠️ Dinheiro da LINHA em centavos: a coluna vinha com "2,375" e "1,287" no
# meio de valores de dois dígitos, e é uma coluna que alguém soma com o dedo.
coluna_custo = [l.split(";")[-1] for l in folha_csv.splitlines()
                if l.startswith(f"Fic insumo {marca}".upper())]
checar("o custo da linha sai em centavos",
       all(len(v.split(",")[-1]) <= 2 for v in coluna_custo if "," in v), coluna_custo)

# ⚠️ "No estoque" existe para quando a receita pede 1 CX e o razão baixa 12 PCT.
# Sem conversão, ela é a cópia das duas colunas anteriores — e é uma das que
# empurravam a ficha para paisagem.
checar("sem conversão de unidade, a coluna 'No estoque' não entra",
       "No estoque" not in folha_csv, folha_csv[:400])

# E volta sozinha quando a receita converte de verdade: o insumo é estocado em
# KG e a receita pede em G.
st, fic2 = chamar("POST", "/fichas", {
    "id_produto": prato.get("id"), "rendimento_qtd": 1, "rendimento_um": "UN",
    "porcoes": 1,
    "itens": [{"id_insumo": insumo_f.get("id"), "qtd_bruta": 250, "um": "G"}],
}, token=token)
if fic2.get("id"):
    fichas_criadas.append(fic2["id"])
    st, com_conv, _ = chamar("GET", f"/exportar/ficha/{fic2['id']}.csv",
                             token=token, bruto=True)
    com_conv = com_conv.decode("utf-8")
    checar("mas volta quando a receita converte de unidade",
           "No estoque" in com_conv and "0,25 KG" in com_conv, com_conv[-400:])

st, r, _ = chamar("GET", "/exportar/ficha/99999999.pdf", token=token, bruto=True)
checar("ficha que não existe dá 404", st == 404, st)
st, r, _ = chamar("GET", "/exportar/ficha/abc.pdf", token=token, bruto=True)
checar("e id que não é número também", st == 404, st)


print("12. o PDF não é a porta lateral do custo")
# 🔑 Ver a ficha e ver o CUSTO são permissões diferentes — e um PDF é
# justamente o que SAI da tela e circula. Se o dinheiro vazasse por aqui, a
# regra do router de fichas viraria enfeite.
st, papeis = chamar("GET", "/papeis", token=token)
id_cozinha = next((p["id"] for p in papeis if p["nome"] == "Cozinha"), None)
st, usuarios = chamar("GET", "/usuarios?incluir_inativos=true&limite=500", token=token)
existente = next((u for u in usuarios if u["email"] == COZINHA[0]), None)
if id_cozinha and existente:
    chamar("PUT", f"/usuarios/{existente['id']}",
           {"ativo": True, "senha": COZINHA[1], "papeis": [{"id_papel": id_cozinha}]},
           token=token)
elif id_cozinha:
    chamar("POST", "/usuarios", {"nome": "Cozinha teste", "email": COZINHA[0],
                                 "senha": COZINHA[1], "papeis": [{"id_papel": id_cozinha}]},
           token=token)
st, r = chamar("POST", "/auth/login", {"email": COZINHA[0], "senha": COZINHA[1]})
if st == 200:
    tk = r["access_token"]
    st, sem_custo, _ = chamar(f"GET", f"/exportar/ficha/{id_ficha}.csv", token=tk, bruto=True)
    sem_custo = sem_custo.decode("utf-8")
    checar("a cozinha BAIXA a ficha", st == 200, st)
    checar("e a receita está lá", f"Fic insumo {marca}".upper() in sem_custo)
    checar("mas nenhuma coluna de custo entra no arquivo",
           "Custo unitário" not in sem_custo and "Custo total" not in sem_custo,
           sem_custo[:400])
    checar("nem o custo da receita no resumo",
           "Custo da receita" not in sem_custo and "Custo por porção" not in sem_custo,
           sem_custo[:400])
    st, pdf_coz, _ = chamar(f"GET", f"/exportar/ficha/{id_ficha}.pdf", token=tk, bruto=True)
    checar("e o PDF dela também sai", st == 200 and pdf_coz[:4] == b"%PDF", st)
else:
    print("  (sem usuário de cozinha nesta base — bloco pulado)")


print("13. o nome do arquivo diz o que ele e")
# ⚠️ `botane-ficha-431.pdf` obriga a ABRIR o arquivo para saber de que prato
# ele e — e quem baixa cinco fichas seguidas fica com cinco numeros. O nome do
# registro no nome do arquivo e o que torna a pasta de Downloads legivel.
checar("o acento vira letra sem acento",
       _exp.slug("Açúcar Refinado") == "acucar-refinado", _exp.slug("Açúcar Refinado"))
checar("e o resto vira hifen, sem repetir",
       _exp.slug("//CACAROLA  REDONDA 3/4") == "cacarola-redonda-3-4",
       _exp.slug("//CACAROLA  REDONDA 3/4"))
# 🔑 **A hora do relatório é a da CASA, não a do contêiner** (relato do dono,
# 09/10/2026: *"a hora no rodapé dos relatórios está saindo incorreta"*). O rodapé
# perguntava a hora ao sistema operacional, que no ar está em UTC — três horas à
# frente. ⚠️ É INVISÍVEL aqui: a máquina de casa está no fuso que o código presume.
# Por isso a checagem é sobre o CÓDIGO, e não sobre o relógio: nenhum dos dois
# módulos de exportação pode voltar a perguntar a hora por conta própria.
import inspect as _inspect  # noqa: E402
_fontes = _inspect.getsource(_exp) + _inspect.getsource(_cat)
checar("a exportação não pergunta a hora ao servidor",
       "datetime.now()" not in _fontes and "date.today()" not in _fontes)
import relogio as _relogio  # noqa: E402
# A trava de período fechado no ajuste de custo e o carimbo do e-mail também
# perguntavam a hora ao contêiner (09/10/2026).
from services import ajustes as _ajustes  # noqa: E402
from services import email as _email  # noqa: E402
checar("o ajuste de custo e o e-mail usam a hora da casa",
       "datetime.now()" not in _inspect.getsource(_ajustes)
       and "datetime.now()" not in _inspect.getsource(_email))
checar("e a hora da casa vem com fuso, que é o que a separa da do contêiner",
       _relogio.agora_da_casa().utcoffset() is not None)
checar("nome vazio nao vira arquivo sem nome",
       _exp.slug(None) == "" and _exp.slug("   ") == "")
checar("e o nome tem teto", len(_exp.slug("a" * 200)) <= 45)

st, _b, cab = chamar(f"GET", f"/exportar/ficha/{id_ficha}.pdf", token=token, bruto=True)
disp = cab.get("content-disposition", "")
# ⚠️ A VERSAO entra junto: duas versoes do mesmo prato sao dois documentos.
checar("o arquivo da ficha leva o nome do prato",
       exportado_do_nome(disp).startswith(f"botane-ficha-fic-prato-{marca}-v"), disp)

st, _b, cab = chamar(f"GET", f"/exportar/produto/{id_produto}.csv", token=token, bruto=True)
checar("e o do produto leva o nome do produto",
       exportado_do_nome(cab.get("content-disposition", "")).startswith(
           f"botane-produto-exp-insumo-{marca}"), cab.get("content-disposition"))


print("14. a folha de UM produto")
st, folha, _ = chamar(f"GET", f"/exportar/produto/{id_produto}.csv", token=token, bruto=True)
folha = folha.decode("utf-8")
checar("a folha do produto sai", st == 200, st)
checar("com o nome no titulo", f"Exp insumo {marca}".upper() in folha, folha[:80])
checar("o cadastro no resumo", "Código;" in folha and "Tipo;INSUMO" in folha, folha[:300])
# Os quatro quadros, na ordem em que se le um produto: onde ele esta, em que
# embalagem entra, com quem se compra, e o que aconteceu com ele.
checar("o saldo por local", "Saldo por local" in folha, folha[:600])
checar("e os ultimos movimentos", "Últimos movimentos" in folha, folha[-500:])
# ⚠️ O carimbo e do ARQUIVO, nao de cada quadro: os anexos vinham com
# "<casa> — gerado em…" repetido embaixo de cada titulo.
checar("com o carimbo uma vez so, no topo", folha.count("gerado em") == 1,
       folha.count("gerado em"))
st, folha_pdf, _ = chamar(f"GET", f"/exportar/produto/{id_produto}.pdf",
                          token=token, bruto=True)
checar("e sai em PDF também", st == 200 and folha_pdf[:4] == b"%PDF", st)
st, _r, _h = chamar("GET", "/exportar/produto/99999999.pdf", token=token, bruto=True)
checar("produto que não existe dá 404", st == 404, st)

# 🔑 Saldo, custo médio e razão são dados de ESTOQUE, e não passam a ser de
# cadastro por estarem no arquivo de um produto.
st, r = chamar("POST", "/auth/login", {"email": COZINHA[0], "senha": COZINHA[1]})
if st == 200:
    tk_coz = r["access_token"]
    st, _r, _h = chamar(f"GET", f"/exportar/produto/{id_produto}.csv",
                        token=tk_coz, bruto=True)
    checar("a cozinha não baixa a folha do produto (não é do cadastro)", st == 403, st)


print("15. o teto do PDF")
# ⚠️ Testado como FUNÇÃO, não por HTTP: esta base tem 3.940 movimentos no total
# e o teto é 5.000 — chegar lá por requisição exigiria criar cinco mil linhas a
# cada rodada, que é caro e não prova nada a mais.

checar("no teto, ainda passa", _cat.limite_do_pdf(_exp.MAXIMO_PDF) is None)
frase = ""
try:
    _cat.limite_do_pdf(_exp.MAXIMO_PDF + 1)
except HTTPException as e:
    frase = str(e.detail)
checar("acima do teto, recusa", bool(frase), frase)
checar("e a saída vai na frase: baixe a planilha", "planilha" in frase, frase)
checar("com o número em milhar brasileiro", "5.000" in frase, frase)
# ⚠️ `f"{n:,}".replace(",", ".")` troca a vírgula do MILHAR **e** a da FRASE
# pelo mesmo ponto: saía "acima de 5.000. porque vira um arquivo…". Frase de
# erro quebrada é o que a pessoa lê justamente quando já está confusa.
checar("e o separador de milhar não come a vírgula da frase",
       "5.000, porque" in frase and "planilha, que" in frase, frase)


print("16. o papel timbrado e o carimbo de quem emitiu")
# ⚠️ O PDF SAI da tela e circula — vira anexo de e-mail, papel na mesa do
# contador, foto no grupo. Sem o timbre não diz de que casa é; sem o rodapé não
# diz quem emitiu nem quando.


with get_cursor() as _cur:
    timbre = _cat.papel_timbrado(_cur)
st, empresa_api = chamar("GET", "/empresa", token=token)
checar("o timbre traz o nome da casa",
       timbre.get("nome") == (empresa_api.get("nome_fantasia")
                              or empresa_api.get("razao_social")), timbre)
# ⚠️ Monta com o que EXISTE. Uma linha reservada e vazia anuncia o que falta
# em cada página impressa; montar só o que tem sai limpo hoje e completo
# depois, sem ninguém tocar em nada.
checar("e não inventa linha para campo em branco",
       all(l and l.strip() for l in timbre.get("linhas", [])), timbre)
if not empresa_api.get("cidade"):
    checar("com a base sem endereço, nenhuma linha de endereço sai",
           not any("/" in l and len(l) < 4 for l in timbre.get("linhas", [])), timbre)

checar("o CNPJ sai formatado para quem lê",
       _cat._cnpj_formatado("45304800000134") == "45.304.800/0001-34",
       _cat._cnpj_formatado("45304800000134"))
# ⚠️ Cadastro pela metade não pode virar número inventado no papel.
checar("e um cadastro pela metade passa como veio",
       _cat._cnpj_formatado("123") == "123" and _cat._cnpj_formatado(None) is None)

# ⚠️ A UF só aparece ATRÁS da cidade: sozinha, virava uma linha de endereço
# escrita "SC" — que é o estado atual da base e não informa nada.
so_uf = _cat._junta(None, "SC", sep="/")
checar("_junta não deixa separador solto", so_uf == "SC", so_uf)
checar("e nada vira None em vez de string vazia", _cat._junta(None, "") is None)

# ⚠️ Logo ausente tem de sair sem logo, não derrubar o relatório — casa que
# nunca enviou uma é o estado normal.
checar("logo que não existe não vira bytes",
       arquivos.ler("/arquivos/nao-existe-999.png") is None)
# ⚠️ A URL vem do banco, mas nada impede alguém de chamar a rota com um
# caminho inventado: só passa nome simples dentro do prefixo.
checar("e URL de fora do prefixo é recusada",
       arquivos.ler("https://outro.site/logo.png") is None)
checar("nem caminho com ..",
       arquivos.ler("/arquivos/../config.py") is None)

carimbo = _exp._junta_rodape("Fulano")
checar("o rodapé diz quem emitiu e quando",
       carimbo.startswith("emitido por Fulano em"), carimbo)
checar("e sem nome ainda diz quando",
       _exp._junta_rodape(None).startswith("emitido em"), _exp._junta_rodape(None))

# O PDF sai com o timbre montado, inclusive apontando para uma logo que não
# existe — que é o caso do dia seguinte a um deploy.
sem_quebrar = _exp.pdf_de(
    [{"a": "x"}], [("a", "A")], titulo="Timbre",
    empresa={"nome": "Casa", "linhas": ["CNPJ 00.000.000/0001-00"],
             "logo": "nao-existe.png"},
    emitido_por="Fulano")
checar("e o PDF sai mesmo com a logo faltando",
       sem_quebrar[:4] == b"%PDF", sem_quebrar[:8])


print("17. a logo sobrevive ao deploy")
# 🔑 **O disco do App Platform e EFEMERO.** `api/uploads/` sumia a cada deploy e
# levava a logo junto: a casa a enviava, publicava uma versao e ela desaparecia,
# sem nada explicando. Desde a migracao 046 ela mora no BANCO, que sobrevive a
# publicacao e ja entra no backup do roteiro.
_verde = io.BytesIO()
_Imagem.new("RGB", (40, 20), (44, 106, 74)).save(_verde, "PNG")
_png = _verde.getvalue()


def _subir_logo(bytes_png, tipo="image/png", nome="l.png"):
    lim = "----botane"
    corpo = (f"--{lim}\r\nContent-Disposition: form-data; name=\"arquivo\"; "
             f"filename=\"{nome}\"\r\nContent-Type: {tipo}\r\n\r\n").encode()
    corpo += bytes_png + f"\r\n--{lim}--\r\n".encode()
    req = urllib.request.Request(BASE + "/empresa/logo", data=corpo, method="POST")
    req.add_header("Content-Type", f"multipart/form-data; boundary={lim}")
    req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"null")
        except Exception:
            return e.code, None


st, r_logo = _subir_logo(_png)
url_logo = (r_logo or {}).get("logo_url")
checar("a logo sobe", st == 200 and bool(url_logo), (st, r_logo))

# ⚠️ **A rota e PUBLICA, como o estatico era.** A logo aparece no topo de toda
# tela e no cabecalho dos PDFs, e a `<img>` do navegador nao manda cabecalho de
# autenticacao: exigir token aqui faria a imagem falhar em todas as telas.
if url_logo:
    with urllib.request.urlopen(BASE + url_logo, timeout=30) as r:
        servida = r.read()
        tipo_servido = r.headers.get("Content-Type")
        cache = r.headers.get("Cache-Control") or ""
    checar("e volta pela URL sem precisar de token", servida == _png,
           (len(servida), len(_png)))
    checar("com o tipo certo", tipo_servido == "image/png", tipo_servido)
    # ⚠️ Cache longo e seguro PORQUE o nome muda a cada envio: sem isso seria uma
    # consulta ao banco por tela aberta.
    checar("e com cache longo, que o nome novo invalida", "max-age=" in cache, cache)

# 🔑 **A prova de que ela nao depende do disco.** Este teste roda na mesma
# maquina da API: se o arquivo estivesse em `api/uploads/`, ele estaria aqui.
_pasta_velha = _Caminho(__file__).resolve().parents[1] / "uploads"
_no_disco = sorted(p.name for p in _pasta_velha.glob("logo-empresa-*")) if _pasta_velha.exists() else []
checar("e NAO fica em disco — o que sumia a cada deploy", not _no_disco, _no_disco)

# Trocar a logo troca a URL: sem isso o navegador continuaria mostrando a antiga.
_azul = io.BytesIO()
_Imagem.new("RGB", (30, 30), (20, 40, 120)).save(_azul, "PNG")
st, r2_logo = _subir_logo(_azul.getvalue())
url2 = (r2_logo or {}).get("logo_url")
checar("trocar a logo troca a URL", bool(url2) and url2 != url_logo, (url_logo, url2))
if url_logo:
    st_velha, _ = chamar("GET", url_logo, token=token)
    checar("e a anterior deixa de existir", st_velha == 404, st_velha)

# 🔑 **A troca nao pode PERDER a logo — essa era a janela real.** A gravacao
# acontecia em TRES transacoes: a nova imagem entrava e a antiga era APAGADA
# numa; so depois, noutra, a empresa passava a apontar para a nova. Falhando a
# ultima — a API reiniciada, a requisicao abortada —, a antiga ja nao existia e
# a empresa continuava apontando para ela: a marca sumia da barra superior e do
# cabecalho de todo PDF, sem volta. Agora as tres sao uma transacao so.
#
# O que se prova aqui e a INVARIANTE: depois de cada troca, o endereco que a
# empresa guarda RESPONDE.
_anterior = url2
for _vez in range(3):
    _cinza = io.BytesIO()
    _Imagem.new("RGB", (12 + _vez, 12), (30 * _vez, 60, 90)).save(_cinza, "PNG")
    _st, _r = _subir_logo(_cinza.getvalue())
    _st_e, _emp = chamar("GET", "/empresa", token=token)
    _url = (_emp or {}).get("logo_url")
    # ⚠️ `bruto=True`: a resposta e um PNG, e o `chamar` normal tenta ler JSON.
    _st_img = chamar("GET", _url, token=token, bruto=True)[0] if _url else 0
    checar(f"trocar a logo ({_vez + 1}a vez) deixa o endereco da empresa respondendo",
           _st_img == 200, (_url, _st_img))
    if _anterior:
        checar(f"e a anterior ({_vez + 1}a) sai junto, na mesma transacao",
               chamar("GET", _anterior, token=token)[0] == 404, _anterior)
    _anterior = _url

# O PDF DESENHA a logo — nao a busca por HTTP. Com ela no banco, o timbre tem de
# continuar saindo.
st, pdf_logo, _cab = chamar("GET", "/exportar/saldos.pdf?tipos_produto=UTENSILIO", token=token, bruto=True)
checar("o PDF sai com a logo no timbre", st == 200 and pdf_logo[:5] == b"%PDF-",
       (st, pdf_logo[:8]))

# ⚠️ A logo de teste NAO e apagada aqui: quem devolve a base e o `preservar_logo`
# registrado no atexit, que repoe a REAL quando havia uma. Apagar aqui deixaria
# a casa sem marca no cabecalho de todo relatorio — foi o que acontecia.


print()
print(f"{ok} passaram, {len(falhas)} falharam")
if falhas:
    for f in falhas:
        print("  -", f)
sys.exit(1 if falhas else 0)
