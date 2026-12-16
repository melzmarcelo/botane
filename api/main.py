"""Botané Deli e Café — API da fase 1 (fundação).

Sobe o pool, roda as migrações e garante que exista um administrador.
"""

import asyncio
import re

import psycopg2.errors
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exception_handlers import http_exception_handler
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.concurrency import run_in_threadpool
from pydantic import validate_email
from pydantic_core import PydanticCustomError

import arquivos
import auditoria
import paginacao
from services import erros, segredos
from services.omie import agenda as agenda_omie
from services.pdv import agenda as agenda_pdv
from services import whatsapp as whatsapp_servico
from services import cardapio_vivo as cardapio_vivo_servico
from services import contas_pagar as contas_pagar_servico
import impressao
from config import (
    ADMIN_EMAIL,
    ADMIN_EMAIL_PADRAO,
    ADMIN_NOME,
    ADMIN_SENHA,
    ADMIN_SENHA_PADRAO,
    CORS_ORIGINS,
    DEBUG,
    JWT_SECRET,
    JWT_SECRET_ANTERIOR,
    JWT_SECRET_MINIMO,
    JWT_SECRET_PADRAO,
    PORT,
    SENHA_MINIMA,
)
from database import BancoOcupado, close_pool, get_cursor, init_pool
from db_updater import run_migrations
from routers import (
    licenca,
    rede,
    ajuda,
    ajustes,
    assistente,
    alertas,
    autenticacao,
    bi,
    cadastros,
    caixa,
    cardapio_anuncios,
    contas_pagar,
    contas_receber,
    ordens_servico,
    entrega,
    cardapio_vivo,
    catalogo_cartoes,
    catalogos,
    etiquetas,
    fidelidade,
    ordens_compra,
    patrimonio,
    tarefas,
    recebimentos,
    pedidos,
    orcamentos,
    traducao,
    precificacao,
    preferencias,
    qrcodes,
    whatsapp,
    cmv,
    consumo,
    email_config,
    empresa,
    estoque,
    exportacoes,
    fichas,
    fornecedores,
    erros as erros_rota,
    historico,
    inicio,
    inventario,
    mcp,
    notas,
    oauth,
    omie,
    papeis,
    pdv,
    fiscal,
    producao_agenda,
    reservas,
    produto_cardapio,
    fotos_em_lote,
    produtos,
    publico,
    receber,
    solicitacoes,
    solicitacoes_loja,
    transferencias,
    tokens_api,
    usuarios,
    vales,
    vales_emissao,
    vales_site,
    vales_uso,
    gondolas,
    compras_painel,
    financeiro_anexos,
    melhorias,
    vendas,
)
from seguranca import PREFIXO_TOKEN_API, decodificar_token, hash_senha

# 🔑 **A versão é UMA linha, e o último número conta as PROMOÇÕES.** `1.1.xx`:
# `xx` sobe a cada `main → producao` que vai ao ar, e mais nada — não é contagem
# de commit nem de dia de trabalho. É o número que a pessoa lê no rodapé e
# repete ao pedir ajuda, e ele precisa responder "qual entrega você está
# usando?".
# ⚠️ **Quem mostra é o rodapé do sistema, lendo `GET /saude`** — nunca uma
# constante compilada no front. Um número gravado no build diz o que foi
# COMPILADO; este diz o que está NO AR, que é a pergunta que se faz quando algo
# não bate. É a mesma razão da `impressao`.
VERSAO = "1.3.160"


def conferir_segredo() -> None:
    """Recusa subir com o `JWT_SECRET` de desenvolvimento. Em TODO start.

    🔑 **Ele carrega duas coisas, e nenhuma é pequena.** Assina a sessão
    (`seguranca.token`), então quem conhece o valor **forja um token para
    qualquer usuário** — inclusive administrador, sem senha, sem login e sem
    deixar tentativa registrada. E deriva a chave que cifra as credenciais de
    integração (`services.segredos`), então com ele conhecido a cifra do Omie,
    do PDV e do SMTP deixa de proteger.

    🔑 **O precedente é da casa.** O primeiro deploy real subiu com o e-mail e a
    senha padrão do administrador porque as variáveis não tinham sido definidas
    no painel — e nada avisou: a linha "administrador criado" saiu igual à de
    sempre. A trava do admin nasceu daí. Esta é a mesma lição aplicada ao
    segredo que protege tudo o mais.

    ⚠️ **Roda em TODO start, e essa é a diferença para `garantir_admin`.**
    Aquela sai cedo quando já existe usuário (`if cur.fetchone()["n"]: return`),
    porque a senha do admin só é decidida na criação. O segredo não: ele pode
    ser esquecido numa migração de ambiente, num app novo, num restore — e o
    risco não é só do primeiro dia.

    ⚠️ **Parar o start é o único aviso que ninguém deixa passar.** Um log de
    alerta seria lido no dia em que alguém fosse procurar outra coisa.

    ⚠️ Com `DEBUG` ligado não há trava: o desenvolvimento precisa subir sem
    `.env`, e é para isso que o padrão existe.
    """
    if DEBUG:
        return
    if JWT_SECRET == JWT_SECRET_PADRAO:
        raise RuntimeError(
            "JWT_SECRET está com o valor de desenvolvimento. Ele assina a sessão "
            "e cifra as credenciais de integração: com este valor, qualquer um "
            "que conheça o código entra como administrador. Defina JWT_SECRET "
            "nas variáveis do ambiente — o roteiro gera um com "
            "`python -c \"import secrets; print(secrets.token_urlsafe(48))\"`."
        )
    if len(JWT_SECRET) < JWT_SECRET_MINIMO:
        raise RuntimeError(
            f"JWT_SECRET curto demais ({len(JWT_SECRET)} caracteres; o mínimo é "
            f"{JWT_SECRET_MINIMO}). Ele assina a sessão e cifra as credenciais — "
            "gere um com `python -c \"import secrets; print(secrets.token_urlsafe(48))\"`."
        )


def rotacionar_segredos() -> None:
    """Regrava as credenciais guardadas quando o `JWT_SECRET` acabou de mudar.

    🔑 **É o que faz a troca do segredo não custar as integrações.** O
    `JWT_SECRET` deriva a chave que cifra `integracoes.credenciais`: trocá-lo
    deixava Omie, PDV e a senha de SMTP ilegíveis — e uma troca que custa
    redigitar tudo é uma troca que não se faz, o que deixa o segredo fraco no
    lugar. Definindo `JWT_SECRET_ANTERIOR` junto com o novo por um deploy, cada
    linha é aberta com a chave velha e regravada com a nova.

    ⚠️ **A sessão NÃO é preservada, de propósito.** Todo mundo entra de novo:
    aceitar o token antigo manteria o segredo aposentado valendo, que é
    exatamente o que a troca veio encerrar. É o único custo, e dura um login.

    ⚠️ **Roda depois das migrações e é idempotente**: o segundo start não acha
    nada para fazer, porque o primeiro já deixou tudo na chave de hoje.
    """
    if not JWT_SECRET_ANTERIOR:
        return
    with get_cursor() as cur:
        regravadas, perdidas = segredos.regravar_com_a_chave_atual(cur)
    if regravadas:
        print(f"[botane] {regravadas} credencial(is) regravada(s) com o JWT_SECRET novo")
    if perdidas:
        # Nem a chave de hoje nem a anterior abrem: outro ambiente, um terceiro
        # segredo, ou dado corrompido. Fica como está — a tela de integrações
        # denuncia, e apagar destruiria a única pista.
        print(f"[botane] ATENÇÃO: {perdidas} credencial(is) não abriram com nenhuma "
              "das duas chaves — redigite em Integrações")
    if not perdidas:
        print("[botane] troca de JWT_SECRET concluída — remova JWT_SECRET_ANTERIOR "
              "do ambiente no próximo deploy")


def garantir_admin() -> None:
    """Primeiro acesso: sem nenhum usuário, cria o administrador do .env.

    ⚠️ **Fora de desenvolvimento, recusa subir com a senha padrão.** Ela está
    escrita no README, que é público — e o primeiro deploy real subiu com ela
    porque as variáveis não tinham sido definidas no painel. O sistema ficou na
    internet com senha de administrador conhecida, e nada avisou: a linha
    "administrador criado" saiu igual à de sempre.

    ⚠️ **E recusa e-mail que não seja e-mail.** O segundo deploy subiu com o
    marcador `DEFINA_NO_PAINEL` copiado do `app.yaml` para as duas variáveis:
    passou nas conferências acima (não é o valor padrão, e tem 16 caracteres) e
    criou um administrador com login `defina_no_painel`. A conta nasceu MORTA —
    `LoginRequest.email` é `EmailStr`, então o pedido morre na validação, com
    422, antes de chegar ao banco. Ninguém nunca ia entrar, e a única saída era
    apagar a linha direto no Postgres. Por isso a conferência usa a MESMA regra
    do login: se não passar aqui, não passaria lá.

    Parar o start é o único aviso que ninguém deixa passar. E vale só na
    criação: sistema que já tem gente dentro não é afetado.
    """
    with get_cursor() as cur:
        cur.execute("SELECT count(*) AS n FROM usuarios")
        if cur.fetchone()["n"]:
            return

        if not DEBUG:
            faltando = []
            if ADMIN_SENHA == ADMIN_SENHA_PADRAO:
                faltando.append("ADMIN_SENHA")
            if ADMIN_EMAIL == ADMIN_EMAIL_PADRAO:
                faltando.append("ADMIN_EMAIL")
            if len(ADMIN_SENHA) < SENHA_MINIMA:
                faltando.append(
                    f"ADMIN_SENHA (curta demais: mínimo {SENHA_MINIMA} caracteres)")
            # O marcador do `app.yaml` está no repositório: é senha publicada,
            # igual à do README, e o tamanho dele engana a conferência acima.
            if ADMIN_SENHA.strip().upper() == "DEFINA_NO_PAINEL":
                faltando.append("ADMIN_SENHA (é o marcador do app.yaml, que está no repositório)")
            try:
                validate_email(ADMIN_EMAIL)
            except (PydanticCustomError, ValueError):
                faltando.append(f"ADMIN_EMAIL ({ADMIN_EMAIL!r} não é um endereço de e-mail — "
                                "seria uma conta impossível de usar: o login recusa na validação)")
            if faltando:
                raise RuntimeError(
                    "Recusando criar o administrador com valor de desenvolvimento: "
                    + ", ".join(faltando)
                    + ". Defina essas variáveis no ambiente e suba de novo — a senha padrão "
                    "está escrita no README, que é público."
                )

        cur.execute(
            # 🔑 180: o administrador que o start cria é o PROGRAMADOR — quem libera as telas.
            """INSERT INTO usuarios (nome, email, senha_hash, ativo, trocar_senha, programador)
               VALUES (%s, %s, %s, true, true, true) RETURNING id""",
            (ADMIN_NOME, ADMIN_EMAIL.lower(), hash_senha(ADMIN_SENHA)),
        )
        id_usuario = cur.fetchone()["id"]
        cur.execute("SELECT id FROM papeis WHERE nome = 'Administrador'")
        papel = cur.fetchone()
        if papel:
            # id_unidade NULL = vale em todas as lojas, inclusive nas que ainda não existem.
            cur.execute(
                "INSERT INTO usuario_papeis (id_usuario, id_papel, id_unidade) VALUES (%s, %s, NULL)",
                (id_usuario, papel["id"]),
            )
    print(f"[botane] administrador criado: {ADMIN_EMAIL} (troque a senha no primeiro acesso)")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # ⚠️ **ANTES de tudo**: sem segredo válido nada mais importa, e falhar aqui
    # é mais barato que falhar depois de rodar migração.
    conferir_segredo()
    erros.VERSAO = VERSAO
    init_pool()
    run_migrations()
    garantir_admin()
    rotacionar_segredos()

    # ⚠️ **Os agendadores sobem SEMPRE; quem decide é a configuração.** O padrão
    # de `agenda_frequencia` é MANUAL, então numa casa que não ligou nada estes
    # laços acordam de minuto em minuto, fazem uma consulta com índice e voltam
    # a dormir. Ligar ou desligar não exige reiniciar a API — se o laço só
    # subisse quando houvesse agenda, mudar a configuração pediria um restart, e
    # ninguém lembraria disso.
    #
    # ⚠️ **Dois laços separados, não um.** As integrações falham por motivos
    # diferentes e em momentos diferentes; um laço só faria a busca de notas
    # esperar a de vendas terminar — e um erro no meio derrubaria as duas.
    parar = asyncio.Event()
    tarefas = [asyncio.create_task(agenda_omie.laco(parar)),
               asyncio.create_task(agenda_pdv.laco(parar)),
               # 🔑 A fila do WhatsApp (099): envia o que venceu e varre os avisos de data.
               asyncio.create_task(whatsapp_servico.laco(parar)),
               # 🔑 Cardápio Vivo (113): agrega a atenção do dia e aplica a retenção (LGPD).
               asyncio.create_task(cardapio_vivo_servico.laco(parar)),
               # 🔑 Contas a pagar (163): a baixa automática do que foi agendado.
               asyncio.create_task(contas_pagar_servico.laco(parar))]

    print(f"[botane] API {VERSAO} pronta em http://localhost:{PORT}")
    yield

    # ⚠️ Avisa e ESPERA. Sem o `await`, o processo morre no meio de uma busca e
    # a transação fica para o Postgres desfazer — com o advisory lock preso até
    # a conexão cair, o que atrasa a próxima instância.
    parar.set()
    for tarefa in tarefas:
        try:
            await asyncio.wait_for(tarefa, timeout=10)
        except (asyncio.TimeoutError, asyncio.CancelledError):
            tarefa.cancel()
    close_pool()


app = FastAPI(
    title="Sistema de gestão · API",
    version=VERSAO,
    description="Base cadastral e CMV para café/restaurante.",
    lifespan=lifespan,
    # 🔴 **A documentação só existe em casa** (validação de 29/09/2026). No ar, `/api/docs` e
    # `/api/openapi.json` respondiam a qualquer pessoa com o mapa inteiro das rotas — o
    # primeiro passo de quem procura por onde entrar. Ninguém do sistema lê o `openapi.json`.
    docs_url="/docs" if DEBUG else None,
    redoc_url="/redoc" if DEBUG else None,
    openapi_url="/openapi.json" if DEBUG else None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    # Sem isto o navegador não deixa o front ler o nome do arquivo exportado:
    # em requisição de outra origem, só os cabeçalhos expostos são visíveis.
    # X-Total sustenta a paginação: sem expor, o navegador não o entrega à tela.
    # X-Impressao diz se a etiqueta vai direto para a impressora ou abre o PDF.
    expose_headers=["Content-Disposition", "X-Total", "X-Impressao"],
)


@app.middleware("http")
async def _marcar_pedido_de_total(request, chamar_o_resto):
    """`?com_total=1` faz a listagem contar mesmo fora da primeira página.

    🔑 **Existe por causa do voltar** (09/09/2026, relatado pelo dono). Quem
    estava na página 3, abriu um produto e voltou, tinha a página restaurada
    pela URL mas o total NÃO: a tela é montada do zero, a primeira busca já sai
    com `offset = 40`, e `X-Total` não vem fora do `offset = 0`. O rodapé sumia
    inteiro, e com ele o caminho de volta para a página 2.

    ⚠️ **Aqui, e não em cada rota, de propósito.** São oito chamadas de
    `paginacao.pagina` em cinco routers; um parâmetro por endpoint seriam
    dezesseis lugares para acertar, e a lista NOVA nasceria sem — com o mesmo
    defeito e sem nada avisando. Ver `paginacao.py`.
    """
    marca = paginacao.pediram_o_total.set(
        request.query_params.get("com_total") in ("1", "true"))
    # 🔑 **Quem marca a origem é o MIDDLEWARE, pelo prefixo da credencial** — e
    # não a dependência que resolve a chave. `contexto_atual` é SÍNCRONA: o
    # FastAPI a roda numa thread, com uma CÓPIA do contexto, e o que ela grava
    # num `ContextVar` morre com a thread. A auditoria saía sempre sem origem, e
    # a suíte pegou. Aqui o valor é posto antes de a requisição descer, que é
    # como o `pediram_o_total` logo acima já funciona.
    # ⚠️ Nulo = veio da tela, e é por isso que ele é reposto a cada requisição:
    # sem o `reset`, uma chamada de chave deixaria a marca na tarefa e a
    # requisição seguinte, de gente, sairia como se fosse do Claude.
    autorizacao = request.headers.get("Authorization", "")
    origem = "claude" if autorizacao.startswith("Bearer " + PREFIXO_TOKEN_API) else None
    # 154: o assistente do WhatsApp lança com um JWT que traz `origem` ASSINADA. O cabeçalho só
    # diz "olhe o token" — sozinho não marca nada, e um token sem a marca não vira whatsapp.
    if origem is None and request.headers.get("X-Origem-Assistente") and autorizacao.startswith("Bearer "):
        try:
            if decodificar_token(autorizacao[7:]).get("origem") == "whatsapp":
                origem = "whatsapp"
        except Exception:  # noqa: BLE001 — token ruim: a dependência da rota recusa adiante
            pass
    de_onde = auditoria.origem_do_pedido.set(origem)
    try:
        return await chamar_o_resto(request)
    finally:
        auditoria.origem_do_pedido.reset(de_onde)
        # ⚠️ Sempre devolvido: o `ContextVar` é da tarefa, e o servidor
        # reaproveita tarefas entre requisições.
        paginacao.pediram_o_total.reset(marca)


# 🔴 **Cabeçalhos de segurança em toda resposta da API** (validação de 29/09/2026: no ar não
# saía nenhum). ⚠️ `setdefault`: a tela do OAuth e o `/arquivos` já mandam os deles, mais
# rígidos, e não podem ser afrouxados aqui.
# ⚠️ Moldura `SAMEORIGIN`, não `DENY`: no ar web e API dividem o domínio, e o próprio
# sistema pode precisar mostrar um arquivo daqui.
_CABECALHOS_DE_SEGURANCA = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "SAMEORIGIN",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Strict-Transport-Security": "max-age=31536000",
}


@app.exception_handler(Exception)
async def _erro_nao_tratado(request, erro: Exception):
    """Todo erro que estourou sem tratamento vai para `erros_sistema` (112).

    🔑 **A resposta diz o NÚMERO do registro.** É o que a pessoa repete ao pedir
    ajuda — e com ele quem investiga acha o traceback na tela de Auditoria, sem
    precisar do log da nuvem.
    ⚠️ Fora da thread do laço: gravar no banco aqui dentro travaria todas as
    outras requisições enquanto o INSERT não volta.
    """
    numero = await run_in_threadpool(erros.registrar, "api", erro,
                                     metodo=request.method, rota=request.url.path)
    return JSONResponse(status_code=500, content={
        "detail": "Erro interno do sistema"
                  + (f" (registro {numero} em Auditoria ▸ Erros)" if numero else "") + "."})


@app.exception_handler(psycopg2.errors.UniqueViolation)
async def _valor_repetido(request, erro: psycopg2.errors.UniqueViolation):
    """🔑 (16/12/2026, varredura) Valor repetido em campo único é **409 com frase**, não 500 mudo.

    O código de impressora do PDV repetido em dois setores deu "Erro interno" três vezes em 15/12, e quem estava
    na tela não tinha como saber o que mudar. A rota que deveria conferir antes continua devendo a frase dela;
    esta é a rede para a que esqueceu — e o registro continua indo para Auditoria ▸ Erros, para alguém conferir.
    """
    numero = await run_in_threadpool(erros.registrar, "api", erro,
                                     metodo=request.method, rota=request.url.path)
    detalhe = (getattr(erro.diag, "message_detail", None) or "")
    m = re.search(r"(?:Key|Chave) \((.+?)\)=\((.+?)\)", detalhe)
    oque = f" ({m.group(1)} {m.group(2)})" if m else ""
    return JSONResponse(status_code=409, content={
        "detail": f"Esse valor já está em uso em outro cadastro{oque}. Troque e grave de novo"
                  + (f" (registro {numero} em Auditoria ▸ Erros)" if numero else "") + "."})


@app.exception_handler(StarletteHTTPException)
async def _http_erro(request, erro: StarletteHTTPException):
    """🔑 502 da API sai como **424** (15/12/2026).

    ⚠️ O App Platform TROCA o corpo de um 502 vindo da API pela página genérica dele ("Error code: 502 …
    via_upstream"), e a frase que dizia o motivo — "O PDV recusou: …", "o Omie respondeu …" — nunca chegava à
    tela: no teste real do passo 5 o PDV recusou a gravação e só se viu um 504 em HTML, sem log nem auditoria.
    Os 26 `status_code=502` do código ("o sistema de fora falhou") continuam escritos assim; a troca é só aqui.
    """
    if erro.status_code == 502:
        erro = StarletteHTTPException(status_code=424, detail=erro.detail, headers=erro.headers)
    return await http_exception_handler(request, erro)


@app.exception_handler(BancoOcupado)
async def _banco_ocupado(_request, erro: BancoOcupado):
    """Sem conexão livre dentro da espera: 503 com frase, não 500 com traceback.

    ⚠️ `Retry-After` curto: quem chama (o navegador, o conector do Claude) tem de
    saber que é para tentar de novo, e logo — o sistema não caiu, só encheu.
    """
    return JSONResponse(status_code=503, content={"detail": str(erro)},
                        headers={"Retry-After": "2"})


@app.middleware("http")
async def _cabecalhos_de_seguranca(request, chamar_o_resto):
    resposta = await chamar_o_resto(request)
    for nome, valor in _CABECALHOS_DE_SEGURANCA.items():
        resposta.headers.setdefault(nome, valor)
    return resposta


@app.get(arquivos.PREFIXO_URL + "/{nome}", tags=["infra"])
def servir_arquivo(nome: str, request: Request,
                   w: int | None = Query(None, ge=64, le=4000)):
    """A logo e o PDF do catálogo, entregues do BANCO.

    🔑 **Era um `StaticFiles` sobre `api/uploads/`, e o disco do App Platform é
    EFÊMERO**: a cada deploy a pasta some e a logo com ela. Agora o arquivo vive
    no banco, que sobrevive à publicação e já entra no backup.

    ⚠️ **Rota PÚBLICA, como o estático era.** A logo aparece no topo de toda
    tela e no cabeçalho dos PDFs; exigir token aqui faria a `<img>` do navegador
    falhar — ela não manda cabeçalho de autenticação. O nome carrega sufixo
    aleatório, então a URL não é adivinhável.
    ⚠️ **Cache longo, e é seguro**: o nome muda a cada envio, então a versão
    nova nunca é servida do cache antigo. Sem isto seria uma consulta ao banco
    por tela aberta.
    """
    # ⚠️ Comprovantes (contas a pagar, nota recebida e o do vale pelo site) ficam guardados aqui
    # também, mas não saem pela porta pública.
    if nome.startswith(arquivos.PRIVADOS):
        raise HTTPException(status_code=404, detail="Arquivo não encontrado")
    url = f"{arquivos.PREFIXO_URL}/{nome}"
    # 🔑 **`?w=` devolve a imagem no tamanho da tela, em WebP** (Cardápio Vivo, 113):
    # a foto de 2 MB que a casa enviou vira ~60 KB num celular. Só imagem; o resto
    # ignora o parâmetro e sai como foi gravado.
    if w:
        menor = arquivos.redimensionada(url, w)
        if menor is not None:
            return Response(content=menor, media_type="image/webp", headers={
                "Cache-Control": "public, max-age=31536000, immutable",
                "X-Content-Type-Options": "nosniff"})
    achado = arquivos.ler(url)
    if not achado:
        raise HTTPException(status_code=404, detail="Arquivo não encontrado")
    conteudo, tipo = achado
    cabecalhos = {
        "Cache-Control": "public, max-age=31536000, immutable",
        # ⚠️ **`nosniff` em tudo.** Sem ele o navegador pode adivinhar o tipo
        # pelo conteúdo e tratar como HTML o que foi gravado como outra coisa —
        # e esta rota é pública.
        "X-Content-Type-Options": "nosniff",
    }
    if tipo == arquivos.PDF_TIPO:
        # 🔑 **PDF é servido ISOLADO, e não é zelo excessivo.** Um PDF pode
        # conter JavaScript, e esta rota vive no MESMO domínio da aplicação (a
        # API responde sob `/api`, o web na raiz). `sandbox` tira dele qualquer
        # origem: sem script, sem formulário, sem acesso ao que é da casa.
        cabecalhos["Content-Security-Policy"] = "sandbox"
        # ⚠️ **`inline`, porque o pedido é EXIBIR** — *"para ele ser exibido"*.
        # `attachment` forçaria download, e o site de reservas precisa mostrar o
        # cardápio, não entregá-lo.
        cabecalhos["Content-Disposition"] = "inline"
    if tipo.startswith("video/"):
        # ⚠️ **O Safari do iPhone NÃO toca vídeo sem `Range`**: ele pede `bytes=0-1`
        # primeiro e desiste se a resposta vier inteira com 200.
        cabecalhos["Accept-Ranges"] = "bytes"
        faixa = request.headers.get("range", "")
        if faixa.startswith("bytes="):
            total = len(conteudo)
            ini_txt, _, fim_txt = faixa[6:].split(",")[0].partition("-")
            try:
                if ini_txt:
                    ini = int(ini_txt)
                    fim = min(int(fim_txt), total - 1) if fim_txt else total - 1
                else:  # `bytes=-500`: os últimos 500
                    ini, fim = max(0, total - int(fim_txt)), total - 1
            except ValueError:
                ini, fim = 0, total - 1
            if ini >= total or ini > fim:
                return Response(status_code=416, headers={"Content-Range": f"bytes */{total}"})
            cabecalhos["Content-Range"] = f"bytes {ini}-{fim}/{total}"
            return Response(content=conteudo[ini:fim + 1], status_code=206,
                            media_type=tipo, headers=cabecalhos)
    return Response(content=conteudo, media_type=tipo, headers=cabecalhos)

app.include_router(autenticacao.router)
app.include_router(entrega.router)
app.include_router(usuarios.router)
app.include_router(tokens_api.router)
app.include_router(tokens_api.router_eu)
app.include_router(oauth.router)
app.include_router(mcp.router)
app.include_router(papeis.router)
app.include_router(empresa.router)
app.include_router(email_config.router)
app.include_router(historico.router)
app.include_router(erros_rota.router)
app.include_router(cadastros.router)
app.include_router(fornecedores.router)
# 🔑 Cardápio Vivo (113): vídeo, restrições e adicionais do produto — rotas `/produtos/{id}/…`.
app.include_router(produto_cardapio.router)
# 🔑 (04/12/2026) `/produtos/fotos-em-lote/...` ANTES de `/produtos/{id_produto}/...`.
app.include_router(fotos_em_lote.router)
app.include_router(produtos.router)
app.include_router(fichas.router)
app.include_router(estoque.router)
app.include_router(inventario.router)
app.include_router(transferencias.router)
# (178) A filial pede à matriz; a matriz monta a remessa.
app.include_router(solicitacoes.router)
app.include_router(solicitacoes_loja.router)
app.include_router(licenca.router)  # 180: liberação de telas (só o programador)
app.include_router(rede.router)  # 04/12/2026: Rede ▸ Estoque e Vendas
app.include_router(ajuda.router)  # 04/12/2026: o manual para o conector do Claude
app.include_router(consumo.router)
app.include_router(receber.router)
app.include_router(vendas.router)
app.include_router(cmv.router)
app.include_router(notas.router)
app.include_router(omie.router)
app.include_router(pdv.router)
app.include_router(fiscal.router)
app.include_router(producao_agenda.router)
app.include_router(inicio.router)
app.include_router(ajustes.router)
app.include_router(alertas.router)
app.include_router(exportacoes.router)
# ⚠️ Os cartões (120) ANTES dos catálogos: lá há `/{id_catalogo}` de um segmento.
app.include_router(catalogo_cartoes.router)
app.include_router(catalogos.router)
# ⚠️ Antes do `publico`: `/publico/whatsapp/webhook` não pode cair em `/publico/{id_unidade}`.
app.include_router(whatsapp.publico)
# ⚠️ Antes do `publico` também: `/publico/cardapio/...` é do Cardápio Vivo (113).
app.include_router(cardapio_vivo.publico)
# Os anúncios (121) antes do Cardápio Vivo: o prefixo deles é mais comprido.
app.include_router(cardapio_anuncios.router)
app.include_router(cardapio_vivo.router)
app.include_router(publico.router)
app.include_router(whatsapp.router)
# ⚠️ Antes de `reservas`: `/reservas/qrcodes` não pode cair numa rota de reserva.
app.include_router(qrcodes.router)
app.include_router(reservas.router)
app.include_router(fidelidade.router)
app.include_router(etiquetas.router)
app.include_router(pedidos.router)
app.include_router(orcamentos.router)
app.include_router(traducao.router)
app.include_router(precificacao.router)
app.include_router(preferencias.router)
app.include_router(assistente.router)
# 152: o assistente do WhatsApp chama as ferramentas do conector por dentro, neste mesmo app.
from services import assistente_conversa as _assistente_conversa  # noqa: E402
_assistente_conversa.registrar_app(app)
app.include_router(bi.router)
# 🔑 Patrimônio (139, 27/10/2026): os bens, a plaqueta e a manutenção.
app.include_router(patrimonio.router)
# 🔑 Ordem de compra (158, 23/11/2026): o que falta comprar e o que já foi.
app.include_router(ordens_compra.router)
# 🔑 Caixa e taxas por forma (161, 24/11/2026): finalizadoras, etapas 3 e 4.
app.include_router(caixa.router)
# 🔑 Recebimento de notas (162, 24/11/2026): registrar que a nota chegou, com foto.
app.include_router(recebimentos.router)
# 🔑 Módulo Financeiro, contas a pagar (163, 24/11/2026).
app.include_router(contas_pagar.router)
app.include_router(contas_receber.router)
app.include_router(ordens_servico.router)
# As tarefas da equipe, na tela simples (172).
app.include_router(tarefas.router)
# 🔑 Vales (170, 01/12/2026), no Portal de Clientes. Parte 1: o cadastro.
app.include_router(vales.router)
# Parte 2 (171): a emissão, com o pagamento confirmado antes do código.
app.include_router(vales_emissao.router)
# 173: a venda pelo site — a configuração (Pix) aqui; as rotas públicas no mesmo arquivo.
app.include_router(vales_site.router)
app.include_router(vales_site.publico)
# 173: o uso no caixa (saldo pelo código, baixa com o cupom e estorno).
app.include_router(vales_uso.router)
# 🔑 Gôndolas (176, 02/12/2026): planograma, reposição e fim do dia.
app.include_router(gondolas.router)
# 🔑 Painel de compras (10/12/2026): começa pelas variações de preço de compra.
app.include_router(compras_painel.router)
# 🔑 Anexos das contas a pagar e a receber (205, 11/12/2026).
app.include_router(financeiro_anexos.router)
app.include_router(melhorias.router)


@app.get("/saude", tags=["infra"])
def saude() -> dict:
    """Diz que está de pé — e QUAL código está de pé.

    ⚠️ A `versao` é fixa no código e não distingue um deploy do outro. Quem
    responde "o que subiu é o que eu publiquei?" é a `impressao`: o mesmo
    cálculo roda na máquina de quem publicou (`python -c "import impressao;
    print(impressao.CODIGO)"`, de dentro de `api/`) e os dois se comparam.
    Sem isso não dava para separar "a correção não funcionou" de "a correção
    não foi publicada".

    A última migração aplicada vai junto porque é a outra metade da mesma
    pergunta: código novo com migração pendente é um estado real, e ele
    aparece aqui em vez de virar erro estranho numa tela qualquer.
    """
    with get_cursor() as cur:
        cur.execute("SELECT 1 AS ok")
        cur.fetchone()
        cur.execute(
            "SELECT script_name FROM schema_migrations ORDER BY script_name DESC LIMIT 1")
        linha = cur.fetchone()
    return {"status": "ok", "versao": VERSAO,
            "migracao": (linha or {}).get("script_name"),
            **impressao.CODIGO}


if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=PORT, reload=DEBUG)
