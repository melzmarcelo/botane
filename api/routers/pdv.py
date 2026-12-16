"""PDV Legal — credencial, autenticação e a busca das vendas.

O catálogo de endpoints da Tablet Cloud não é público, mas apareceu em
`GET /help` — a página de ajuda do ASP.NET, que só responde com o Bearer token.
O que se sabe dele está em `docs/pdv-legal-api.md`, conferido contra a conta
real do cliente.

⚠️ **A gravação da venda NÃO acontece aqui.** A sincronização busca, traduz e
entrega ao mesmo `/vendas/importar` que a planilha usa — com o mesmo de-para, o
mesmo congelamento do custo da ficha e a mesma baixa de estoque. Era o que o
mapeamento previa: *"quando a API abrir, muda a fonte e não o resto"*. Duas
gravações de venda seriam duas contas de CMV conforme a origem.
"""

from datetime import date, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from psycopg2.extras import Json

import auditoria
import relogio
from database import get_cursor
from seguranca import Contexto, requer_permissao, unidade_atual
from models.cmv import ImportarVendasRequest, VendaImportar
from routers import vendas as rota_vendas
from services import conferencia_pdv, segredos, venda_pagamentos
from services.pdv import cardapio, envio, importador, mapeadores, vinculo
from services.pdv import categorias as categorias_pdv
from services.pdv import espelho
from services.pdv import aba_produto
from services.pdv import perfis_tributarios
from services.pdv import modificadores
from services.pdv import preparo
from services.pdv import teste_envio
from services.pdv.cliente import ClientePdv, ErroPdv

router = APIRouter(prefix="/pdv", tags=["PDV Legal"])

SERVICO = "PDV_LEGAL"


class ConfigPdv(BaseModel):
    # ⚠️ Os quatro em branco mantêm o que já estava: a tela mostra mascarado, e
    # exigir redigitar a senha para mudar o modo é o caminho mais curto para
    # alguém guardar a credencial num bloco de notas.
    # ⚠️ As filiais que a busca cobre — uma lista separada por vírgula, como a
    # API pede ("37622" ou "10,20,30"). Em branco, a sincronização descobre
    # sozinha em `filial/get`: uma casa com uma filial só não deveria precisar
    # digitar o código dela em lugar nenhum.
    filiais: str | None = Field(default=None, max_length=200)
    username: str | None = Field(default=None, max_length=120)
    password: str | None = Field(default=None, max_length=200)
    # O `client_id` é o código do grupo econômico; o `client_secret`, o token do
    # grupo. Nomes deles, não nossos.
    client_id: str | None = Field(default=None, max_length=120)
    client_secret: str | None = Field(default=None, max_length=200)
    modo: str = "simulado"          # simulado | real
    ativa: bool = False
    # ⚠️ **A busca automática nasce DESLIGADA e assim continua até alguém
    # ligar.** Cada dia da janela é uma requisição ao PDV (é o único jeito sem
    # teto de 100 cupons), então uma agenda horária com janela de 30 dias são
    # 720 chamadas por dia para reler o mesmo mês. Ligar é decisão de quem
    # opera, não padrão que aparece sozinho.
    # ⚠️ Nasce DESLIGADO. Ligar é decisão de quem paga a conta e responde
    # pelo cardápio: a busca errada custa uma venda não importada, o envio
    # errado custa o cardápio do cliente no meio do expediente.
    #
    # 🔑 **`None` MANTÉM o que está guardado — e isso não é conveniência.**
    # Este PUT substitui a linha inteira, e com `False` de padrão qualquer
    # chamada que não mandasse o campo **desligava o envio em silêncio**: um
    # cliente antigo, uma tela que só salva a agenda, um script de restauro.
    # Aconteceu com o restaurador da agenda na suíte de navegador, e o sintoma
    # é o pior possível — a tela de Exportação some do menu e nada explica.
    # É a mesma regra que a credencial já segue aqui: em branco, mantém.
    enviar_ao_pdv: bool | None = None
    # 🔑 O grupo do cardápio do PDV vira categoria aqui? (21/10/2026, pedido do dono.)
    # `None` mantém, pela mesma razão do `enviar_ao_pdv`; linha nova nasce trazendo.
    trazer_categorias: bool | None = None
    agenda_frequencia: Literal["MANUAL", "HORARIA", "DIARIA"] = "MANUAL"
    agenda_hora: int = Field(default=4, ge=0, le=23)
    # Nulo = janela automática (desde a última venda importada, com 2 dias de
    # folga). Preencher varre um período fixo a cada rodada — e cada dia a mais
    # é uma requisição a mais.
    agenda_janela_dias: int | None = Field(default=None, ge=1, le=60)
    # 🔑 181 (03/12/2026): o "a cada hora" só em dias e horário escolhidos ("Ter–Sáb, das 9 às 18").
    # `None` MANTÉM o que está guardado (a mesma regra do `enviar_ao_pdv`: um cliente antigo que não
    # manda o campo não apaga a janela); lista VAZIA tira a janela. Dias: 1 = segunda … 7 = domingo.
    agenda_dias: list[int] | None = Field(default=None, max_length=7)
    agenda_hora_de: int | None = Field(default=None, ge=0, le=23)
    agenda_hora_ate: int | None = Field(default=None, ge=0, le=23)

    @model_validator(mode="after")
    def _janela(self):
        if self.agenda_dias:
            if any(d < 1 or d > 7 for d in self.agenda_dias):
                raise ValueError("Dia da semana vai de 1 (segunda) a 7 (domingo).")
            self.agenda_dias = sorted(set(self.agenda_dias))
            if self.agenda_hora_de is None or self.agenda_hora_ate is None:
                raise ValueError("Diga o horário da janela: de que hora até que hora.")
            if self.agenda_hora_de > self.agenda_hora_ate:
                raise ValueError("A janela começa depois de terminar: confira o horário (de ≤ até).")
        return self


def _filial(cur, id_unidade: int) -> int | None:
    """A filial da tabela de preços — uma só.

    ⚠️ Preço é POR filial, e mandar (ou comparar) o daqui contra a loja errada
    seria pior que não fazer nada. Com mais de uma configurada, devolve nulo.
    """
    cur.execute(
        "SELECT credenciais FROM integracoes WHERE id_unidade = %s AND servico = %s",
        (id_unidade, SERVICO))
    linha = cur.fetchone()
    filiais = (segredos.decifrar(linha["credenciais"]) if linha else {}).get("filiais")
    so = [f.strip() for f in str(filiais or "").split(",") if f.strip()]
    return int(so[0]) if len(so) == 1 else None


def _cliente(cur, id_unidade: int) -> ClientePdv:
    cur.execute(
        "SELECT credenciais, modo FROM integracoes WHERE id_unidade = %s AND servico = %s",
        (id_unidade, SERVICO),
    )
    linha = cur.fetchone()
    if not linha:
        return ClientePdv(modo="simulado")
    c = segredos.decifrar(linha["credenciais"])
    return ClientePdv(c.get("username"), c.get("password"), c.get("client_id"),
                      c.get("client_secret"), linha["modo"])


def _filiais_da_busca(cred: dict, cliente: ClientePdv) -> str:
    """As filiais que a busca de cupons cobre.

    ⚠️ Sem filial configurada, descobre sozinho — uma casa com uma filial
    só não deveria precisar digitar o código dela em lugar nenhum. Só
    pergunta quando há mais de uma: aí a escolha é de quem configura, e
    somar todas mudaria o CMV de cada loja.
    """
    filiais = (cred.get("filiais") or "").strip()
    if filiais:
        return filiais
    try:
        lista = cliente.get("/filial/get") or []
    except ErroPdv as e:
        raise HTTPException(status_code=502, detail=f"PDV Legal: {e.mensagem}")
    codigos = [str(f.get("codigo")) for f in lista if f.get("codigo")]
    if len(codigos) != 1:
        raise HTTPException(
            status_code=400,
            detail=(f"A conta tem {len(codigos)} filial(is). Diga quais entram na "
                    "busca no campo Filiais da configuração, separadas por vírgula."),
        )
    return codigos[0]


@router.get("/config")
def config(ctx: Contexto = Depends(requer_permissao("integracao.pdv", "admin.integracoes"))
           ) -> dict:
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        cur.execute(
            """SELECT modo, ativa, credenciais, ultima_sincronizacao, ultimo_status,
                      ultima_mensagem, enviar_ao_pdv, trazer_categorias,
                      agenda_frequencia, agenda_hora, agenda_janela_dias,
                      agenda_rodou_em, agenda_ultimo_erro, agenda_id_usuario,
                      agenda_dias, agenda_hora_de, agenda_hora_ate
                 FROM integracoes WHERE id_unidade = %s AND servico = %s""",
            (id_unidade, SERVICO),
        )
        linha = cur.fetchone()

    cred = segredos.decifrar(linha["credenciais"]) if linha else {}
    return {
        "configurada": bool(cred.get("username") and cred.get("client_id")),
        "modo": linha["modo"] if linha else "simulado",
        "ativa": linha["ativa"] if linha else False,
        # ⚠️ Nada volta em claro — nem o usuário. A senha e o segredo do grupo
        # são credencial; o usuário e o código do grupo identificam a conta, e
        # mascarados ainda dão para reconhecer qual foi configurada.
        "username": segredos.mascarar(cred.get("username")),
        "password": segredos.mascarar(cred.get("password")),
        "client_id": segredos.mascarar(cred.get("client_id")),
        "client_secret": segredos.mascarar(cred.get("client_secret")),
        "filiais": cred.get("filiais"),
        "ultima_sincronizacao": linha["ultima_sincronizacao"] if linha else None,
        "ultimo_status": linha["ultimo_status"] if linha else None,
        "ultima_mensagem": linha["ultima_mensagem"] if linha else None,
        # A agenda: o que está configurado e o que aconteceu na última rodada.
        # ⚠️ `agenda_rodou_em` é quando o agendador RODOU, não quando trouxe
        # venda — uma casa fechada no domingo tem as duas coisas diferentes, e
        # mostrar a segunda faria parecer que a agenda parou.
        "enviar_ao_pdv": bool(linha["enviar_ao_pdv"]) if linha else False,
        "trazer_categorias": bool(linha["trazer_categorias"]) if linha else True,
        "agenda_frequencia": linha["agenda_frequencia"] if linha else "MANUAL",
        "agenda_hora": linha["agenda_hora"] if linha else 4,
        "agenda_janela_dias": linha["agenda_janela_dias"] if linha else None,
        # 181: a janela do "a cada hora" (nulo = o dia inteiro, todos os dias).
        "agenda_dias": list(linha["agenda_dias"]) if linha and linha["agenda_dias"] else None,
        "agenda_hora_de": linha["agenda_hora_de"] if linha else None,
        "agenda_hora_ate": linha["agenda_hora_ate"] if linha else None,
        "agenda_rodou_em": linha["agenda_rodou_em"] if linha else None,
        "agenda_ultimo_erro": linha["agenda_ultimo_erro"] if linha else None,
        # ⚠️ A agenda grava VENDA, e venda tem dono. Sem isto o agendador recusa
        # rodar e diz por quê — a tela precisa poder avisar antes.
        "agenda_assinada": bool(linha and linha["agenda_id_usuario"]),
        # O catálogo chegou em 26/08/2026 (ver `docs/pdv-legal-api.md`), então a
        # venda entra sozinha. O campo fica porque a TELA muda de cara com ele.
        "importador_disponivel": True,
    }


@router.put("/config")
def salvar_config(body: ConfigPdv,
                  ctx: Contexto = Depends(requer_permissao("admin.integracoes"))) -> dict:
    if body.modo not in ("simulado", "real"):
        raise HTTPException(status_code=400, detail="Modo deve ser 'simulado' ou 'real'.")

    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        cur.execute(
            """SELECT credenciais, agenda_dias, agenda_hora_de, agenda_hora_ate
                 FROM integracoes WHERE id_unidade = %s AND servico = %s""",
            (id_unidade, SERVICO),
        )
        atual = cur.fetchone()
        cred = segredos.decifrar(atual["credenciais"]) if atual else {}
        # 181: a janela — ausente mantém, vazia tira, preenchida troca (já validada no modelo).
        if body.agenda_dias is None:
            janela = ((list(atual["agenda_dias"]) if atual["agenda_dias"] else None,
                       atual["agenda_hora_de"], atual["agenda_hora_ate"]) if atual else (None, None, None))
        elif not body.agenda_dias:
            janela = (None, None, None)
        else:
            janela = (body.agenda_dias, body.agenda_hora_de, body.agenda_hora_ate)
        for campo in ("username", "password", "client_id", "client_secret"):
            valor = getattr(body, campo)
            if valor:
                cred[campo] = valor.strip()
        # Não é segredo: é o recorte da busca, e quem configura precisa vê-lo.
        if body.filiais is not None:
            cred["filiais"] = body.filiais.strip() or None

        # ⚠️ Modo real sem os quatro é promessa que a primeira chamada quebra —
        # e o erro apareceria como "não autorizado", que manda quem configurou
        # procurar a credencial errada.
        if body.modo == "real" and not all(cred.get(c) for c in
                                           ("username", "password", "client_id",
                                            "client_secret")):
            raise HTTPException(
                status_code=400,
                detail=("Para o modo real faltam credenciais. O PDV Legal precisa dos "
                        "quatro: usuário, senha, código do grupo econômico (client_id) e "
                        "token do grupo (client_secret)."),
            )

        # ⚠️ **Quem salva a agenda passa a assiná-la.** A busca automática grava
        # venda, e venda baixa estoque e entra no razão — toda escrita dessas
        # carrega um `id_usuario`, e o agendador não tem sessão. Inventar um
        # "usuário do sistema" criaria uma conta real que ninguém vigia; quem
        # ligou decidiu aquilo, e é quem responde por ela.
        cur.execute(
            """INSERT INTO integracoes (id_unidade, servico, ativa, modo, credenciais,
                                        enviar_ao_pdv, trazer_categorias,
                                        agenda_frequencia, agenda_hora, agenda_janela_dias,
                                        agenda_id_usuario)
               -- Linha NOVA: nulo vira falso — a integração nasce sem envio,
               -- e ligar é decisão explícita. As categorias nascem vindo.
               VALUES (%s, %s, %s, %s, %s, coalesce(%s::boolean, false),
                       coalesce(%s::boolean, true),
                       %s, %s, %s, %s)
               ON CONFLICT (id_unidade, servico) DO UPDATE
                   SET ativa = EXCLUDED.ativa, modo = EXCLUDED.modo,
                       credenciais = EXCLUDED.credenciais,
                       -- ⚠️ **`EXCLUDED` não serve aqui.** Ele carrega a linha
                       -- já montada para inserir, onde o nulo virou `false` —
                       -- e o `coalesce` sobre ele nunca veria o nulo. Quem
                       -- responde "veio ou não veio?" é o parâmetro CRU, e por
                       -- isso ele entra duas vezes.
                       enviar_ao_pdv = coalesce(%s::boolean,
                                                integracoes.enviar_ao_pdv),
                       trazer_categorias = coalesce(%s::boolean,
                                                    integracoes.trazer_categorias),
                       agenda_frequencia = EXCLUDED.agenda_frequencia,
                       agenda_hora = EXCLUDED.agenda_hora,
                       agenda_janela_dias = EXCLUDED.agenda_janela_dias,
                       agenda_id_usuario = EXCLUDED.agenda_id_usuario,
                       atualizado_em = now()""",
            (id_unidade, SERVICO, body.ativa, body.modo, segredos.cifrar(cred),
             body.enviar_ao_pdv, body.trazer_categorias,
             body.agenda_frequencia, body.agenda_hora, body.agenda_janela_dias,
             ctx.id_usuario,
             body.enviar_ao_pdv, body.trazer_categorias),
        )
        cur.execute(
            """UPDATE integracoes SET agenda_dias = %s, agenda_hora_de = %s, agenda_hora_ate = %s
                WHERE id_unidade = %s AND servico = %s""",
            (*janela, id_unidade, SERVICO))
        # ⚠️ Salvar limpa o erro anterior: manter a mensagem velha faria a tela
        # acusar uma falha já tratada, e quem acabou de arrumar a credencial
        # veria o mesmo aviso de antes.
        cur.execute(
            "UPDATE integracoes SET agenda_ultimo_erro = NULL "
            " WHERE id_unidade = %s AND servico = %s",
            (id_unidade, SERVICO),
        )
        # A auditoria registra a mudança sem registrar o segredo.
        auditoria.registrar(cur, ctx.id_usuario, "integracao", SERVICO, "configurar",
                            depois={"modo": body.modo, "ativa": body.ativa,
                                    "enviar_ao_pdv": body.enviar_ao_pdv,
                                    "trazer_categorias": body.trazer_categorias,
                                    "agenda": body.agenda_frequencia,
                                    "janela": ({"dias": janela[0], "de": janela[1], "ate": janela[2]}
                                               if janela[0] else None),
                                    "username": segredos.mascarar(cred.get("username"))},
                            id_unidade=id_unidade)
    return {"message": "Integração do PDV Legal salva"}


@router.post("/testar")
def testar(ctx: Contexto = Depends(requer_permissao("integracao.pdv", "admin.integracoes"))
           ) -> dict:
    """Pede um token e diz se veio. É a única chamada real que existe hoje.

    ⚠️ Registra o resultado em `integracoes`, inclusive a falha: quem configurou
    fecha a tela, e a próxima pessoa precisa ver que a última tentativa não
    passou — sem isso, "configurada" pareceria "funcionando".
    """
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        r = _cliente(cur, id_unidade).testar()
        cur.execute(
            """INSERT INTO integracoes (id_unidade, servico, modo, ultimo_status,
                                        ultima_mensagem)
               VALUES (%s, %s, %s, %s, %s)
               ON CONFLICT (id_unidade, servico) DO UPDATE
                   SET ultimo_status = EXCLUDED.ultimo_status,
                       ultima_mensagem = EXCLUDED.ultima_mensagem""",
            (id_unidade, SERVICO, r["modo"], "OK" if r["ok"] else "ERRO", r["detalhe"]),
        )
    return r


@router.get("/filiais")
def filiais(ctx: Contexto = Depends(requer_permissao("integracao.pdv", "admin.integracoes"))
            ) -> dict:
    """As filiais da conta do PDV, para escolher o código do campo Filiais.

    🔑 Pedido do dono em 03/12/2026, quando a filial nova abriu no PDV e ninguém
    sabia o código dela. Só lê: `GET filial/get`.

    ⚠️ **Loja sem credencial consulta com a da matriz.** A filial nova nasce sem
    integração, e é justamente nela que se precisa do código — pedir as quatro
    credenciais antes só para descobrir um número seria a volta inteira. É a
    mesma empresa (o grupo econômico do PDV), e a resposta diz de qual loja veio
    a conta usada.

    Cada filial volta com a loja daqui de mesmo CNPJ (comparando só os dígitos:
    esta conta manda sem pontuação) e com as lojas que já a têm no campo Filiais
    — o código em duas lojas soma a mesma venda nas duas.
    """
    so_digitos = lambda v: "".join(c for c in str(v or "") if c.isdigit())  # noqa: E731
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        cur.execute(
            """SELECT u.id, u.nome, u.cnpj, u.matriz,
                      i.credenciais, i.modo
                 FROM unidades u
                 LEFT JOIN integracoes i ON i.id_unidade = u.id AND i.servico = %s
                WHERE u.ativo OR u.id = %s""",
            (SERVICO, id_unidade),
        )
        lojas = cur.fetchall()

    def credencial(loja: dict) -> dict:
        return segredos.decifrar(loja["credenciais"]) if loja["credenciais"] else {}

    def tem_conta(loja: dict) -> bool:
        c = credencial(loja)
        return bool(c.get("username") and c.get("client_id"))

    atual = next(l for l in lojas if l["id"] == id_unidade)
    fonte = atual if tem_conta(atual) else next(
        (l for l in lojas if l["matriz"] and tem_conta(l)), atual)
    c = credencial(fonte)
    cliente = ClientePdv(c.get("username"), c.get("password"), c.get("client_id"),
                         c.get("client_secret"), fonte["modo"] or "simulado")
    try:
        lista = cliente.get("/filial/get") or []
    except ErroPdv as e:
        raise HTTPException(status_code=502, detail=f"PDV Legal: {e.mensagem}")

    usos: dict[str, list[str]] = {}
    for loja in lojas:
        for cod in (credencial(loja).get("filiais") or "").split(","):
            if cod.strip():
                usos.setdefault(cod.strip(), []).append(loja["nome"])
    por_cnpj = {so_digitos(l["cnpj"]): l["nome"] for l in lojas if so_digitos(l["cnpj"])}

    return {
        "modo": cliente.modo,
        "conta_da_loja": None if fonte["id"] == id_unidade else fonte["nome"],
        "filiais": [
            {
                "codigo": str(f.get("codigo")),
                "nome": f.get("nome") or f.get("razaoSocial"),
                "cnpj": f.get("cnpj") or f.get("CNPJ"),
                "cidade": "/".join(str(x) for x in (f.get("cidade"), f.get("uf")) if x),
                "loja_do_cnpj": por_cnpj.get(so_digitos(f.get("cnpj") or f.get("CNPJ"))),
                "usada_em": usos.get(str(f.get("codigo")), []),
            }
            for f in lista if f.get("codigo")
        ],
    }


@router.post("/sincronizar")
def sincronizar(
    dias: int | None = None,
    desde: date | None = None,
    ate: date | None = None,
    so_configurada: bool = False,
    ctx: Contexto = Depends(requer_permissao("integracao.pdv")),
) -> dict:
    """Busca as vendas do PDV Legal e as grava pelo caminho de sempre.

    🔑 `so_configurada` (15/12/2026, "Buscar no PDV" do painel de vendas, que na REDE passa loja por loja): loja sem a
    integração do PDV é PULADA (`pulada: true`) — sem isso cairia no modo simulado e gravaria vendas de demonstração
    numa loja real.

    🔑 `desde` + `ate` (06/12/2026) releem um período do passado — é o que a Conferência com o PDV
    usa para trazer o cupom que falta e o desconto que não tinha sido gravado. Até 60 dias, e o
    período acima disso é RECUSADO: cortar o começo calado era o que deixava agosto de fora.

    ⚠️ **Dia a dia.** O `cupom/get` devolve no máximo 100 registros num intervalo
    de até 10 dias — *exceto* quando a data inicial é igual à final, e aí não há
    teto. Uma casa com 48 cupons por dia estoura os 100 em três dias de janela, e
    o corte seria silencioso: 100 é um número plausível, ninguém veria falta, e o
    CMV do período sairia com receita a menos.

    ⚠️ **A gravação é do importador de vendas**, não daqui: o mesmo de-para, o
    mesmo custo congelado da ficha e a mesma baixa de estoque da planilha.
    """
    if ate and not desde:
        raise HTTPException(status_code=422, detail="Diga o início do período (desde) junto com o fim.")
    if desde and ate:
        if ate < desde:
            raise HTTPException(status_code=422, detail="O período termina antes de começar.")
        if (ate - desde).days + 1 > importador.TETO_DE_DIAS:
            raise HTTPException(status_code=422, detail=(
                f"No máximo {importador.TETO_DE_DIAS} dias por busca: divida o período."))
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        cur.execute(
            "SELECT credenciais, modo FROM integracoes WHERE id_unidade = %s AND servico = %s",
            (id_unidade, SERVICO),
        )
        linha = cur.fetchone()
        if so_configurada and (not linha or linha["modo"] == "simulado"):
            return {"pulada": True, "importadas": 0, "itens_sem_vinculo": 0, "modo": "nenhum",
                    "message": "Sem o PDV configurado nesta loja."}
        cred = segredos.decifrar(linha["credenciais"]) if linha else {}
        cliente = _cliente(cur, id_unidade)
        filiais = _filiais_da_busca(cred, cliente)

        # 🔑 **O cadastro vem ANTES da venda, e é por isso que a ordem importa.**
        # Prato criado no PDV hoje e vendido hoje: se a venda entrasse primeiro,
        # o item ficaria sem vínculo e sem custo, esperando alguém percorrer a
        # fila. Sincronizando antes, ele já existe quando a venda chega.
        # 🔑 Com o envio ao PDV desligado (o PDV é o dono), ALINHA os cadastros —
        # desde 20/10/2026. Ligado, só cria e desativa. Ver `sincronizar_cadastros`.
        # ⚠️ **Falhar aqui NÃO impede a busca de vendas.** Venda não importada é
        # receita faltando no CMV; cadastro não sincronizado é um item que fica
        # na fila mais um dia. Derrubar a segunda por causa da primeira trocaria
        # um problema pequeno por um grande.
        cadastros: dict = {}
        try:
            cadastros = cardapio.sincronizar_cadastros(
                cur, cliente, ctx.id_usuario, filiais.split(",")[0].strip(), id_unidade)
        except ErroPdv as e:
            cadastros = {"erro": e.mensagem}

        try:
            r = importador.sincronizar(cur, cliente, id_unidade, filiais, dias, desde, ate)
        except ErroPdv as e:
            cur.execute(
                """INSERT INTO integracoes (id_unidade, servico, modo, ultimo_status,
                                            ultima_mensagem)
                   VALUES (%s, %s, %s, 'ERRO', %s)
                   ON CONFLICT (id_unidade, servico) DO UPDATE
                       SET ultimo_status = 'ERRO', ultima_mensagem = EXCLUDED.ultima_mensagem""",
                (id_unidade, SERVICO, cliente.modo, e.mensagem),
            )
            raise HTTPException(status_code=502, detail=f"PDV Legal: {e.mensagem}")

    vendas = r.pop("vendas")
    gravado: dict = {"importadas": 0, "repetidas": 0}
    if vendas:
        # ⚠️ Chamada direta à função da rota de vendas, com o MESMO contexto:
        # `Depends` só vale quando o FastAPI a roteia. É o que garante um
        # caminho de gravação só — o de-para, o custo da ficha e a baixa de
        # estoque moram lá, e uma segunda cópia divergiria na primeira mudança.
        gravado = rota_vendas.importar(
            ImportarVendasRequest(vendas=[VendaImportar(**v) for v in vendas]), ctx
        )

    with get_cursor() as cur:
        cur.execute(
            """INSERT INTO integracoes (id_unidade, servico, modo, ultima_sincronizacao,
                                        ultimo_status, ultima_mensagem)
               VALUES (%s, %s, %s, now(), %s, %s)
               ON CONFLICT (id_unidade, servico) DO UPDATE
                   SET ultima_sincronizacao = now(), ultimo_status = EXCLUDED.ultimo_status,
                       ultima_mensagem = EXCLUDED.ultima_mensagem""",
            # ⚠️ Venda que ficou de fora deixa a integração em ERRO, com a frase
            # que diz qual — é o que acende o alerta do painel (ver `alertas`).
            (id_unidade, SERVICO, cliente.modo,
             "ERRO" if gravado.get("falhas") else "OK",
             gravado["message"] if gravado.get("falhas")
             else f"{gravado.get('importadas', 0)} venda(s) nova(s) ({r['janela']})"),
        )
        auditoria.registrar(cur, ctx.id_usuario, "integracao", SERVICO, "sincronizar",
                            depois={**r, **{k: gravado.get(k) for k in
                                            ("importadas", "repetidas", "sem_vinculo",
                                             "descontos_corrigidos")}},
                            id_unidade=id_unidade)

    return {
        **r, **gravado, "cadastros": cadastros,
        # ⚠️ O MODO viaja na resposta, como na busca do Omie. Sem ele, quem está
        # em simulado importa vendas de demonstração e não tem como saber — os
        # números aparecem no CMV como se fossem da casa.
        "modo": cliente.modo,
        # ⚠️ O cadastro entra na frase só quando ACONTECEU alguma coisa: dizer
        # "0 produto novo" em toda busca é ruído, e ruído esconde o dia em que o
        # número não é zero.
        "message": (f"{gravado.get('importadas', 0)} venda(s) nova(s) de {r['cupons']} "
                    f"cupom(ns) — {r['janela']}"
                    + rota_vendas.frase_das_falhas(gravado.get("falhas") or [])
                    + (f". {len(gravado['descontos_corrigidos'])} venda(s) com o desconto corrigido "
                       "pelo PDV" if gravado.get("descontos_corrigidos") else "")
                    + (f". {cadastros['criados']} produto(s) novo(s) do PDV"
                       if cadastros.get("criados") else "")
                    + (f", {cadastros['alinhados']} atualizado(s) pelo PDV"
                       if cadastros.get("alinhados") else "")
                    + (f", {cadastros['situacao_mudou']} com a situação alterada"
                       if cadastros.get("situacao_mudou") else "")
                    # 🔑 O preço vem junto desde 09/09/2026 (ver
                    # `cardapio._preco_e_do_pdv`). Ele aparece na frase pela
                    # mesma regra dos outros: só quando MUDOU alguma coisa —
                    # `precos.gravar` não grava valor repetido.
                    + (f", {cadastros['precos']} preço(s) atualizado(s) do PDV"
                       if cadastros.get("precos") else "")
                    + (f". Cadastros não sincronizados: {cadastros['erro']}"
                       if cadastros.get("erro") else "")),
    }


@router.post("/pagamentos/completar")
def completar_pagamentos(
    desde: date | None = None,
    ctx: Contexto = Depends(requer_permissao("integracao.pdv")),
) -> dict:
    """Relê o PDV e grava a forma de pagamento das vendas que já existem (migração 160).

    🔑 Não cria venda nem mexe em item, custo ou estoque. Sem `desde`, começa na primeira
    venda do PDV que ainda não tem pagamento — rodar de novo continua de onde parou.
    ⚠️ Uma chamada ao PDV por dia, até `venda_pagamentos.TETO_DE_DIAS` por vez.
    """
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        cur.execute(
            "SELECT credenciais FROM integracoes WHERE id_unidade = %s AND servico = %s",
            (id_unidade, SERVICO))
        linha = cur.fetchone()
        cred = segredos.decifrar(linha["credenciais"]) if linha else {}
        cliente = _cliente(cur, id_unidade)
        filiais = _filiais_da_busca(cred, cliente)
        cur.execute(
            """SELECT min(v.data) AS ini, max(v.data) AS fim FROM vendas v
                WHERE v.id_unidade = %s AND v.origem = 'PDV_LEGAL'
                  AND NOT EXISTS (SELECT 1 FROM venda_pagamentos vp WHERE vp.id_venda = v.id)""",
            (id_unidade,))
        faltam = cur.fetchone()
        inicio = desde or faltam["ini"]
        if not inicio:
            return {"completadas": 0, "dias": 0, "cupons": 0, "sem_venda": 0,
                    "modo": cliente.modo,
                    "message": "Todas as vendas do PDV já têm a forma de pagamento."}
        # Com `desde`, até hoje; sem, até a última venda que ainda não tem pagamento.
        fim = relogio.hoje_da_casa() if desde else (faltam["fim"] or inicio)
        try:
            r = venda_pagamentos.completar(cur, cliente, mapeadores, id_unidade, filiais,
                                           inicio, fim)
        except ErroPdv as e:
            raise HTTPException(status_code=502, detail=f"PDV Legal: {e.mensagem}")
        auditoria.registrar(cur, ctx.id_usuario, "integracao", SERVICO, "completar_pagamentos",
                            depois={k: r[k] for k in ("inicio", "fim", "dias", "cupons",
                                                      "completadas", "sem_venda")},
                            id_unidade=id_unidade)
        cur.execute(
            """SELECT count(*) AS n FROM vendas v
                WHERE v.id_unidade = %s AND v.origem = 'PDV_LEGAL' AND NOT v.cancelada
                  AND NOT EXISTS (SELECT 1 FROM venda_pagamentos vp WHERE vp.id_venda = v.id)""",
            (id_unidade,))
        r["ainda_sem"] = cur.fetchone()["n"]
    return {**r, "modo": cliente.modo}


class RevisarCancelados(BaseModel):
    """O período a reler no PDV e se é só a prévia ou a correção."""
    inicio: date
    fim: date
    aplicar: bool = False


# Uma chamada ao PDV por dia; acima disso, peça em mais de uma vez.
TETO_REVISAO_DIAS = 120


@router.post("/cancelados/revisar")
def revisar_cancelados(
    body: RevisarCancelados,
    ctx: Contexto = Depends(requer_permissao("integracao.pdv")),
) -> dict:
    """Acha (e, com `aplicar`, corrige) os cupons gravados como CANCELADOS que eram válidos.

    🔴 Até 03/12/2026 o cupom com UM item cancelado entrava inteiro como cancelado: o PDV
    liga `iscancelado` no cabeçalho nesse caso (ver `mapeadores.cupom_cancelado`). A busca
    de sempre não conserta o que já entrou, porque documento repetido não muda. Esta rota
    relê o PDV dia a dia, prepara cada cupom pela regra nova e, para cada venda que está
    cancelada aqui e válida lá, mostra o valor que entra e os itens que ficam de fora.
    🔑 Sem `aplicar` é só prévia. Com ele, cada venda é reativada num SAVEPOINT pelo mesmo
    caminho da importação (custo congelado, baixa de estoque na data da venda).
    ⚠️ Período FECHADO no CMV não se corrige aqui: a venda aparece com o motivo, e quem
    precisa reabre o período (fica registrado quem foi).
    """
    if body.fim < body.inicio:
        raise HTTPException(status_code=422, detail="A data final é anterior à inicial.")
    dias = (body.fim - body.inicio).days + 1
    if dias > TETO_REVISAO_DIAS:
        raise HTTPException(
            status_code=422,
            detail=f"No máximo {TETO_REVISAO_DIAS} dias por vez (pedido: {dias}).")

    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        cur.execute(
            "SELECT credenciais FROM integracoes WHERE id_unidade = %s AND servico = %s",
            (id_unidade, SERVICO))
        linha = cur.fetchone()
        cred = segredos.decifrar(linha["credenciais"]) if linha else {}
        cliente = _cliente(cur, id_unidade)
        filiais = _filiais_da_busca(cred, cliente)

        cupons: list[dict] = []
        try:
            # `importador.buscar` corta em TETO_DE_DIAS; aqui vai em blocos para não cortar.
            ini = body.inicio
            while ini <= body.fim:
                fim_bloco = min(body.fim, ini + timedelta(days=importador.TETO_DE_DIAS - 1))
                cupons.extend(importador.buscar(cliente, filiais, ini, fim_bloco))
                ini = fim_bloco + timedelta(days=1)
        except ErroPdv as e:
            raise HTTPException(status_code=502, detail=f"PDV Legal: {e.mensagem}")

        preparadas, _ = importador.preparar(cupons, vinculo.de_para(cur))
        validas = {v["documento"]: v for v in preparadas
                   if v["documento"] and not v["cancelada"]}
        por_documento = {c["documento"]: c for c in cupons if c["documento"]}

        cur.execute(
            """SELECT id, documento, data, origem, cancelada, valor_total FROM vendas
                WHERE id_unidade = %s AND origem = %s AND cancelada
                  AND documento = ANY(%s)
                ORDER BY data, hora, id""",
            (id_unidade, importador.ORIGEM, list(validas)),
        )
        gravadas = cur.fetchall()

        lista, reativadas, valor_reativado, falhas = [], 0, Decimal(0), []
        custos_cache: dict = {}
        for g in gravadas:
            v = validas[g["documento"]]
            bruto = por_documento.get(g["documento"]) or {}
            fora = [{"descricao": i["descricao"], "quantidade": float(i["quantidade"]),
                     "valor": float(i["valor_total"])}
                    for i in bruto.get("itens", []) if i["cancelado"]]
            valor = sum(Decimal(str(i["quantidade"])) * Decimal(str(i["valor_unitario"]))
                        for i in v["itens"]) - Decimal(str(v["desconto"] or 0))
            linha = {
                "id_venda": g["id"], "data": g["data"].isoformat(),
                "documento": g["documento"],
                "valor_gravado": float(g["valor_total"]), "valor_que_entra": float(valor),
                "itens_cancelados": fora, "status_nota": bruto.get("status_nota"),
                "bloqueio": rota_vendas.por_que_nao_reativa_do_pdv(cur, id_unidade, g),
                "reativada": False,
            }
            if body.aplicar and not linha["bloqueio"]:
                cur.execute("SAVEPOINT reativar")
                try:
                    rota_vendas.reativar_cupom_do_pdv(
                        cur, id_unidade, g["id"], VendaImportar(**v), ctx.id_usuario,
                        custos_cache)
                    cur.execute("RELEASE SAVEPOINT reativar")
                    linha["reativada"] = True
                    reativadas += 1
                    valor_reativado += valor
                except Exception as e:  # noqa: BLE001 — uma venda não derruba as outras
                    cur.execute("ROLLBACK TO SAVEPOINT reativar")
                    detalhe = getattr(e, "detail", None) or str(e)
                    linha["bloqueio"] = str(detalhe)[:300]
                    falhas.append({"documento": g["documento"], "erro": linha["bloqueio"]})
            lista.append(linha)

        if body.aplicar:
            auditoria.registrar(
                cur, ctx.id_usuario, "integracao", SERVICO, "reativar_cancelados",
                depois={"inicio": body.inicio.isoformat(), "fim": body.fim.isoformat(),
                        "reativadas": reativadas, "valor": float(valor_reativado),
                        "documentos": [x["documento"] for x in lista if x["reativada"]],
                        "falhas": falhas},
                id_unidade=id_unidade)

    pendentes = [x for x in lista if not x["reativada"]]
    valor_total = sum(Decimal(str(x["valor_que_entra"])) for x in lista)
    return {
        "inicio": body.inicio.isoformat(), "fim": body.fim.isoformat(),
        "cupons_lidos": len(cupons), "encontradas": len(lista),
        "valor_encontrado": float(valor_total),
        "reativadas": reativadas, "valor_reativado": float(valor_reativado),
        "bloqueadas": sum(1 for x in pendentes if x["bloqueio"]),
        "falhas": falhas, "vendas": lista, "modo": cliente.modo,
        "message": (
            "Nenhum cupom gravado como cancelado com item cancelado no período."
            if not lista else
            (f"{reativadas} venda(s) corrigida(s), R$ {valor_reativado:.2f} de volta à receita"
             if body.aplicar else
             f"{len(lista)} venda(s) gravada(s) como canceladas são válidas no PDV "
             f"(R$ {valor_total:.2f})")
            + (f"; {sum(1 for x in pendentes if x['bloqueio'])} não podem ser corrigidas "
               "agora (ver o motivo)" if any(x["bloqueio"] for x in pendentes) else "")),
    }


def _filial_do_preco(cur, id_unidade: int, cliente: ClientePdv) -> str:
    """A filial cuja tabela de preço vale: a primeira configurada, ou a única que há.

    ⚠️ Com várias filiais e nenhuma configurada, nenhuma: preço de outra loja é pior
    que preço nenhum.
    """
    cur.execute(
        "SELECT credenciais FROM integracoes WHERE id_unidade = %s AND servico = %s",
        (id_unidade, SERVICO),
    )
    linha = cur.fetchone()
    cred = segredos.decifrar(linha["credenciais"]) if linha else {}
    filial = (cred.get("filiais") or "").split(",")[0].strip()
    if not filial:
        try:
            lista = cliente.get("/filial/get") or []
        except ErroPdv:
            lista = []
        codigos = [str(f.get("codigo")) for f in lista if f.get("codigo")]
        filial = codigos[0] if len(codigos) == 1 else ""
    return filial


class ImportarNovos(BaseModel):
    """Os itens que a pessoa deixou marcados na lista de novos."""
    codigos: list[str] = Field(min_length=1, max_length=5000)


class ConferirComPdv(BaseModel):
    """O período a reler no PDV para a conferência (só leitura)."""
    inicio: date
    fim: date


# Uma chamada ao PDV por dia: um mês e pouco por vez basta para conferir o mês fechado.
TETO_CONFERENCIA_DIAS = 62


@router.post("/conferencia")
def conferir_com_o_pdv(
    body: ConferirComPdv,
    ctx: Contexto = Depends(requer_permissao("integracao.pdv", "cmv.painel")),
) -> dict:
    """Relê o PDV no período e compara cupom a cupom com o que está gravado (05/12/2026).

    🔑 **Só leitura**: não grava venda, pagamento nem taxa. Acha o cupom que não entrou, o que
    está a mais aqui e o de valor diferente — ver `conferencia_pdv.comparar_com_o_pdv`.
    ⚠️ `cmv.painel` também abre: é a mesma pessoa que confere o painel de vendas, e ler o PDV
    não muda nada nele.
    """
    if body.fim < body.inicio:
        raise HTTPException(status_code=422, detail="A data final é anterior à inicial.")
    dias = (body.fim - body.inicio).days + 1
    if dias > TETO_CONFERENCIA_DIAS:
        raise HTTPException(
            status_code=422,
            detail=f"No máximo {TETO_CONFERENCIA_DIAS} dias por vez (pedido: {dias}).")
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        cur.execute(
            "SELECT credenciais FROM integracoes WHERE id_unidade = %s AND servico = %s",
            (id_unidade, SERVICO))
        linha = cur.fetchone()
        if not linha:
            raise HTTPException(status_code=409,
                                detail="Esta loja não tem o PDV Legal configurado em Integrações.")
        cred = segredos.decifrar(linha["credenciais"])
        cliente = _cliente(cur, id_unidade)
        filiais = _filiais_da_busca(cred, cliente)
        cupons: list[dict] = []
        try:
            ini = body.inicio
            while ini <= body.fim:
                fim_bloco = min(body.fim, ini + timedelta(days=importador.TETO_DE_DIAS - 1))
                cupons.extend(importador.buscar(cliente, filiais, ini, fim_bloco))
                ini = fim_bloco + timedelta(days=1)
        except ErroPdv as e:
            raise HTTPException(status_code=502, detail=f"PDV Legal: {e.mensagem}")
        r = conferencia_pdv.comparar_com_o_pdv(cur, id_unidade, body.inicio, body.fim, cupons)
    return {**r, "modo": cliente.modo}


@router.post("/produtos-novos")
def produtos_novos(ctx: Contexto = Depends(requer_permissao("integracao.pdv"))) -> dict:
    """O que o cardápio tem e o cadastro não — e os preços, que já entram.

    🔑 Botão Importar do cadastro de produtos (22/10/2026, pedido do dono). Ver
    `cardapio.novos`. ⚠️ É POST porque grava: o preço não pede aprovação.
    """
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        cliente = _cliente(cur, id_unidade)
        filial = _filial_do_preco(cur, id_unidade, cliente)
        try:
            r = cardapio.novos(cur, cliente, ctx.id_usuario, filial, id_unidade)
        except ErroPdv as e:
            raise HTTPException(status_code=502, detail=f"PDV Legal: {e.mensagem}")
        if r["precos"]:
            auditoria.registrar(cur, ctx.id_usuario, "integracao", SERVICO, "precos_do_pdv",
                                depois={"precos": r["precos"]}, id_unidade=id_unidade)
    return r | {"message": (
        f"{len(r['novos'])} produto(s) do PDV ainda não cadastrado(s)"
        + (f" · {r['precos']} preço(s) atualizado(s)" if r["precos"] else " · nenhum preço mudou")
        # ⚠️ Os dois zeros que são regra, não defeito — ditos na frase.
        + ("" if r["precos_do_pdv"] else
           ". Os preços não vêm porque o envio ao PDV está ligado: o preço é daqui")
        + ("" if r["com_preco"] or not r["precos_do_pdv"] else
           ". A tabela de preços não veio: confira a filial em Integrações"))}


@router.post("/produtos-novos/importar")
def importar_produtos_novos(
    body: ImportarNovos,
    ctx: Contexto = Depends(requer_permissao("integracao.pdv")),
) -> dict:
    """Cria, em rascunho, só os itens marcados — pelo mesmo `importar` do cardápio."""
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        cliente = _cliente(cur, id_unidade)
        filial = _filial_do_preco(cur, id_unidade, cliente)
        try:
            # ⚠️ `precos_tambem`: o prato que nasce leva o preço do PDV, que aqui não tinha
            # nenhum — não há dono a respeitar num preço que não existe.
            r = cardapio.importar(cur, cliente, ctx.id_usuario, filial, criar_ausentes=True,
                                  id_unidade=id_unidade, precos_tambem=True,
                                  so_codigos={c.strip() for c in body.codigos})
        except ErroPdv as e:
            raise HTTPException(status_code=502, detail=f"PDV Legal: {e.mensagem}")
        # O prato novo pode ter venda antiga esperando por ele.
        depois = cardapio.reconciliar(cur, id_unidade)
        auditoria.registrar(cur, ctx.id_usuario, "integracao", SERVICO, "importar_novos",
                            depois={**r, **depois}, id_unidade=id_unidade)
    return {**r, "reconciliados": depois["vinculados"],
            "message": (f"{r['criados']} produto(s) do PDV criado(s) em rascunho"
                        + (f", {depois['vinculados']} venda(s) reconciliada(s)"
                           if depois["vinculados"] else ""))}


# ------------------------------------------------------------ categorias do PDV (224, 15/12/2026)
# 🔑 Pedido do dono: o GRUPO do cardápio do PDV, espelhado em Tabelas de apoio ▸ Categorias do PDV e ligado ao produto
# (`produtos.id_pdv_categoria`), separado da categoria do Botane. Regra em `services/pdv/categorias.py`.
@router.get("/categorias")
def listar_categorias_pdv(busca: str | None = None, so_ativas: bool = False,
                          ctx: Contexto = Depends(requer_permissao("cadastros.categorias", "cadastros.produtos",
                                                                   "integracao.pdv", "pdv.consultar"))) -> dict:
    with get_cursor() as cur:
        return {"itens": categorias_pdv.listar(cur, busca, so_ativas), "resumo": categorias_pdv.resumo(cur)}


@router.post("/categorias/puxar")
def puxar_categorias_pdv(ctx: Contexto = Depends(requer_permissao("cadastros.categorias", "integracao.pdv"))) -> dict:
    """Traz os grupos do PDV da loja escolhida e vincula os produtos pelo código do PDV.

    ⚠️ Recusa sem o PDV configurado (ou em modo simulado): os grupos de demonstração virariam cadastro real."""
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        cur.execute("SELECT modo FROM integracoes WHERE id_unidade = %s AND servico = %s", (id_unidade, SERVICO))
        linha = cur.fetchone()
        if not linha or linha["modo"] == "simulado":
            raise HTTPException(status_code=409, detail="O PDV não está configurado nesta loja (Integrações ▸ PDV). "
                                                        "Escolha a loja que tem o PDV ligado e tente de novo.")
        try:
            r = categorias_pdv.puxar(cur, _cliente(cur, id_unidade))
        except ErroPdv as e:
            raise HTTPException(status_code=502, detail=f"PDV Legal: {e.mensagem}")
        auditoria.registrar(cur, ctx.id_usuario, "integracao", SERVICO, "categorias_pdv",
                            depois={k: v for k, v in r.items() if k != "message"}, id_unidade=id_unidade)
    return r


# ------------------------------------------------------------ o espelho do PDV (225, 15/12/2026)
# 🔑 Pedido do dono: o menu PDV, a ponte entre os dois sistemas. SÓ LEITURA no PDV — `services/pdv/espelho.py`.
_VER_PDV = requer_permissao("pdv.consultar", "integracao.pdv", "admin.integracoes")
_PUXAR_PDV = requer_permissao("integracao.pdv", "admin.integracoes")


def _cliente_real(cur, id_unidade: int) -> tuple[ClientePdv, dict]:
    """O cliente da loja, recusando loja sem PDV ou simulada (o espelho de demonstração viraria dado)."""
    cur.execute("SELECT modo, credenciais FROM integracoes WHERE id_unidade = %s AND servico = %s",
                (id_unidade, SERVICO))
    linha = cur.fetchone()
    if not linha or linha["modo"] == "simulado":
        raise HTTPException(status_code=409, detail="O PDV não está configurado nesta loja (Integrações ▸ PDV). "
                                                    "Escolha a loja que tem o PDV ligado e tente de novo.")
    return _cliente(cur, id_unidade), segredos.decifrar(linha["credenciais"])


@router.get("/espelho")
def espelho_visao(ctx: Contexto = Depends(_VER_PDV)) -> dict:
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        cur.execute("SELECT modo FROM integracoes WHERE id_unidade = %s AND servico = %s", (id_unidade, SERVICO))
        linha = cur.fetchone()
        return {"recursos": espelho.visao(cur, id_unidade), "grupos": espelho.GRUPOS,
                "pdv_na_loja": bool(linha and linha["modo"] != "simulado")}


@router.get("/espelho/modelos")
def espelho_modelos(ctx: Contexto = Depends(_VER_PDV)) -> dict:
    with get_cursor() as cur:
        return {"itens": espelho.modelos(cur), "rotas": espelho.ROTAS_MODELO}


@router.post("/espelho/modelos/ler")
def espelho_ler_modelos(inicio: int = 0, quantos: int = 5, ctx: Contexto = Depends(_PUXAR_PDV)) -> dict:
    """Lê as páginas de ajuda da API (campos, tipos, obrigatórios) em lotes pequenos — a tela chama até acabar."""
    with get_cursor() as cur:
        cliente, _ = _cliente_real(cur, unidade_atual(cur, ctx))
        rotas = espelho.ROTAS_MODELO[max(0, inicio):max(0, inicio) + max(1, min(quantos, 8))]
        r = espelho.ler_modelos(cur, cliente, rotas)
    proximo = inicio + len(rotas)
    return {**r, "proximo": proximo if proximo < len(espelho.ROTAS_MODELO) else None,
            "total": len(espelho.ROTAS_MODELO)}


@router.get("/espelho/{recurso}")
def espelho_registros(recurso: str, busca: str = "", so_diferentes: bool = False, limite: int = 200,
                      deslocamento: int = 0, ctx: Contexto = Depends(_VER_PDV)) -> dict:
    if recurso not in espelho.POR_RECURSO:
        raise HTTPException(status_code=404, detail="Recurso do PDV desconhecido.")
    with get_cursor() as cur:
        return espelho.registros(cur, recurso, unidade_atual(cur, ctx), busca, so_diferentes,
                                 max(1, min(limite, 1000)), max(0, deslocamento))


@router.post("/espelho/{recurso}/puxar")
def espelho_puxar(recurso: str, ctx: Contexto = Depends(_PUXAR_PDV)) -> dict:
    """Lê UM recurso do PDV (só leitura lá) e atualiza o espelho. A tela chama um por um."""
    if recurso not in espelho.POR_RECURSO:
        raise HTTPException(status_code=404, detail="Recurso do PDV desconhecido.")
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        cliente, cred = _cliente_real(cur, id_unidade)
        filial = None
        if espelho.POR_RECURSO[recurso]["escopo"] == "filial":
            filial = _filiais_da_busca(cred, cliente).split(",")[0].strip()
        r = espelho.puxar(cur, cliente, recurso, id_unidade, filial)
        auditoria.registrar(cur, ctx.id_usuario, "integracao", SERVICO, "espelho_pdv",
                            depois={"recurso": recurso, "registros": r["registros"], "erro": r["erro"]},
                            id_unidade=id_unidade)
    return r



# ------------------------------------------------------------ perfil tributário (226, 15/12/2026)
# 🔑 Pedido do dono: "cria o perfil tributário puxado do PDV". Montado do ESPELHO da tabela de preço (nada é
# chamado no PDV). Regra em `services/pdv/perfis_tributarios.py`.
class PerfilNome(BaseModel):
    nome: str = Field(min_length=2, max_length=120)


@router.get("/perfis-tributarios")
def listar_perfis(ctx: Contexto = Depends(requer_permissao("pdv.consultar", "integracao.pdv", "admin.integracoes",
                                                          "cadastros.produtos"))) -> dict:
    with get_cursor() as cur:
        return {"itens": perfis_tributarios.listar(cur), "resumo": perfis_tributarios.resumo(cur)}


@router.post("/perfis-tributarios/montar")
def montar_perfis(ctx: Contexto = Depends(_PUXAR_PDV)) -> dict:
    with get_cursor() as cur:
        r = perfis_tributarios.montar(cur)
        auditoria.registrar(cur, ctx.id_usuario, "integracao", SERVICO, "perfis_tributarios",
                            depois={k: v for k, v in r.items() if k != "message"})
    return r


@router.put("/perfis-tributarios/{id_perfil}")
def renomear_perfil(id_perfil: int, body: PerfilNome, ctx: Contexto = Depends(_PUXAR_PDV)) -> dict:
    with get_cursor() as cur:
        try:
            return perfis_tributarios.renomear(cur, id_perfil, body.nome)
        except LookupError as e:
            raise HTTPException(status_code=404, detail=str(e))



# ------------------------------------------------------------ preparo do envio (227, 15/12/2026)
# 🔑 Pedido do dono: deixar o envio pronto para CRIAR produto no PDV sem ajuste lá. `services/pdv/preparo.py`.
class PadroesPdv(BaseModel):
    valores: dict[str, bool | int | str | None]


class ImpressoraDoSetor(BaseModel):
    codigo: str | None = Field(default=None, max_length=20)


class CaixaDoProduto(BaseModel):
    # Só os campos que o produto pode mudar; nulo = segue o padrão da casa.
    valores: dict[str, bool | None]


@router.get("/padroes")
def ver_padroes(ctx: Contexto = Depends(_VER_PDV)) -> dict:
    with get_cursor() as cur:
        return {**preparo.padroes(cur), "sugestao": preparo.sugestao_de_padroes(cur),
                "campos": [{"chave": k, "rotulo": r, "tipo": t, "explica": e, "do_produto": k in preparo.DO_PRODUTO}
                           for k, (r, t, e) in preparo.CAMPOS_CAIXA.items()]}


@router.put("/padroes")
def gravar_padroes(body: PadroesPdv, ctx: Contexto = Depends(_PUXAR_PDV)) -> dict:
    with get_cursor() as cur:
        r = preparo.gravar_padroes(cur, body.valores, ctx.id_usuario)
        auditoria.registrar(cur, ctx.id_usuario, "integracao", SERVICO, "padroes_pdv", depois=r["valores"])
    return r


@router.get("/setores-impressoras")
def setores_impressoras(ctx: Contexto = Depends(_VER_PDV)) -> dict:
    with get_cursor() as cur:
        return preparo.setores_e_impressoras(cur, unidade_atual(cur, ctx))


@router.put("/setores/{id_setor}/impressora")
def impressora_do_setor(id_setor: int, body: ImpressoraDoSetor, ctx: Contexto = Depends(_PUXAR_PDV)) -> dict:
    with get_cursor() as cur:
        try:
            r = preparo.definir_impressora(cur, id_setor, (body.codigo or "").strip() or None)
        except LookupError as e:
            raise HTTPException(status_code=404, detail=str(e))
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        auditoria.registrar(cur, ctx.id_usuario, "setor", id_setor, "impressora_pdv", depois={"codigo": body.codigo})
    return r


@router.get("/pronto/{id_produto}")
def pronto_para_o_pdv(id_produto: int, ctx: Contexto = Depends(requer_permissao(
        "cadastros.produtos", "pdv.consultar", "integracao.pdv"))) -> dict:
    with get_cursor() as cur:
        try:
            r = preparo.pronto(cur, id_produto, unidade_atual(cur, ctx))
        except LookupError as e:
            raise HTTPException(status_code=404, detail=str(e))
        cur.execute("SELECT pdv_caixa FROM produtos WHERE id = %s", (id_produto,))
        r["caixa"] = (cur.fetchone() or {}).get("pdv_caixa") or {}
        r["padroes"] = preparo.padroes(cur)["valores"]
        r["campos_caixa"] = [{"chave": k, "rotulo": preparo.CAMPOS_CAIXA[k][0], "explica": preparo.CAMPOS_CAIXA[k][2]}
                             for k in preparo.DO_PRODUTO]
    return r


@router.get("/produtos/{id_produto}/no-pdv")
def produto_no_pdv(id_produto: int, ctx: Contexto = Depends(
        requer_permissao("cadastros.produtos", "pdv.consultar", "integracao.pdv"))) -> dict:
    """A aba PDV do produto (16/12/2026): o que o PDV tem dele, pelo espelho. Nada é chamado no PDV."""
    with get_cursor() as cur:
        return aba_produto.no_pdv(cur, id_produto, unidade_atual(cur, ctx))


@router.put("/produtos/{id_produto}/caixa")
def caixa_do_produto(id_produto: int, body: CaixaDoProduto,
                     ctx: Contexto = Depends(requer_permissao("cadastros.produtos"))) -> dict:
    valores = {k: v for k, v in body.valores.items() if k in preparo.DO_PRODUTO and v is not None}
    with get_cursor() as cur:
        aba_produto.travar_caixa(cur, unidade_atual(cur, ctx), id_produto)   # 16/12: com o envio desligado, é do PDV
        cur.execute("UPDATE produtos SET pdv_caixa = %s WHERE id = %s RETURNING id",
                    (Json(valores) if valores else None, id_produto))
        if not cur.fetchone():
            raise HTTPException(status_code=404, detail="Produto não encontrado.")
        auditoria.registrar(cur, ctx.id_usuario, "produto", id_produto, "caixa_pdv", depois=valores)
    return {"valores": valores, "message": "Comportamento no caixa gravado."}




@router.post("/fiscal/completar")
def completar_ncm_cest(gravar: bool = False, ctx: Contexto = Depends(_PUXAR_PDV)) -> dict:
    """NCM e CEST vazios no produto ← o que o PDV tem (229). Sem `gravar`, prévia. Nunca sobrescreve."""
    with get_cursor() as cur:
        r = preparo.completar_fiscal(cur, gravar)
        if gravar:
            auditoria.registrar(cur, ctx.id_usuario, "integracao", SERVICO, "completar_ncm_cest",
                                depois={"ncm": r["ncm"], "cest": r["cest"]})
    return r


class TesteCriacao(BaseModel):
    id_produto: int
    confirmo: bool = False   # ⚠️ escreve no PDV da casa: sem a confirmação explícita, recusa


@router.post("/teste-criacao")
def teste_criacao(body: TesteCriacao, ctx: Contexto = Depends(requer_permissao("admin.integracoes"))) -> dict:
    """Passo 5 (15/12/2026): cria UM item de teste INATIVO no PDV a partir do produto e compara o que ficou gravado.

    ⚠️ Independe do interruptor do envio de propósito: ligar o envio para a casa toda deixaria "Enviar tudo" à mão de
    qualquer um durante o teste. Só administrador, só com `confirmo`, só loja real, só na conta da casa.
    """
    if not body.confirmo:
        raise HTTPException(status_code=400, detail="Este teste grava no PDV. Mande confirmo: true.")
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        cliente, _ = _cliente_real(cur, id_unidade)
        filial = _filial(cur, id_unidade)
        if not filial:
            raise HTTPException(status_code=409, detail="A loja precisa ter UMA filial do PDV configurada.")
        cur.execute("SELECT cnpj FROM empresa WHERE id = 1")
        envio.conferir_a_conta(cliente, (cur.fetchone() or {}).get("cnpj"))
        try:
            r = teste_envio.rodar(cur, cliente, filial, body.id_produto, id_unidade)
        except LookupError as e:
            raise HTTPException(status_code=404, detail=str(e))
        except ValueError as e:
            raise HTTPException(status_code=422, detail=str(e))
        except ErroPdv as e:
            raise HTTPException(status_code=502, detail=f"O PDV recusou: {e}")
        auditoria.registrar(cur, ctx.id_usuario, "integracao", SERVICO, "teste_criacao_pdv",
                            depois={"id_produto": body.id_produto, "codigo_pdv": r.get("codigo_pdv"),
                                    "ok": r.get("ok"), "diferentes": r.get("diferentes"),
                                    "message": r.get("message"),
                                    "etapas": [{"etapa": e["etapa"], "ok": e["ok"],
                                                **({} if e["ok"] else {"erro": str(e.get("resposta"))[:500]})}
                                               for e in r.get("etapas", [])]},
                            id_unidade=id_unidade)
    return r

# ------------------------------------------------------------ modificadores ↔ adicionais (229, 15/12/2026)
@router.get("/modificadores/comparar")
def modificadores_comparar(ctx: Contexto = Depends(_VER_PDV)) -> dict:
    with get_cursor() as cur:
        return modificadores.comparar(cur, unidade_atual(cur, ctx))


@router.post("/modificadores/importar")
def modificadores_importar(gravar: bool = False, ctx: Contexto = Depends(_PUXAR_PDV)) -> dict:
    """Sem `gravar` é a PRÉVIA (conta e não grava). Lê o espelho; nada é chamado no PDV."""
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        r = modificadores.importar(cur, id_unidade, gravar)
        if gravar:
            auditoria.registrar(cur, ctx.id_usuario, "integracao", SERVICO, "importar_modificadores",
                                depois={k: r[k] for k in ("criados", "ligados", "produtos")}, id_unidade=id_unidade)
    return r


@router.post("/cardapio")
def importar_cardapio(
    criar_ausentes: bool = True,
    ctx: Contexto = Depends(requer_permissao("integracao.pdv")),
) -> dict:
    """Traz o cardápio do PDV e monta o de-para.

    ⚠️ **Sem isto o CMV teórico é zero.** A venda entra, a receita aparece, e a
    variância — que é o número que interessa — não tem com o que comparar.

    ⚠️ **Reconcilia as vendas que já entraram** logo em seguida: a ordem real é
    a venda chegar antes de o cardápio estar ligado, e sem isso os itens que
    entraram sem produto ficariam pendentes para sempre.

    ⚠️ **A filial é o que traz o PREÇO** (`tabelapreco/get/{filial}`), que mora
    em outra rota e não no cadastro do produto. Sem ela o cardápio entra sem
    preço nenhum — foi assim durante toda a primeira versão, com o número a uma
    chamada de distância. Preço é POR FILIAL: na dúvida, nenhum é melhor que o
    de outra loja.
    """
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        cliente = _cliente(cur, id_unidade)
        filial = _filial_do_preco(cur, id_unidade, cliente)
        try:
            r = cardapio.importar(cur, cliente, ctx.id_usuario, filial, criar_ausentes,
                                  id_unidade)
        except ErroPdv as e:
            raise HTTPException(status_code=502, detail=f"PDV Legal: {e.mensagem}")
        depois = cardapio.reconciliar(cur, id_unidade)
        auditoria.registrar(cur, ctx.id_usuario, "integracao", SERVICO, "cardapio",
                            depois={**r, **depois}, id_unidade=id_unidade)

    return {**r, "reconciliados": depois["vinculados"],
            "com_custo": depois["com_custo"], "sem_custo": depois["sem_custo"],
            # ⚠️ `ean_de_outro` sai na frase porque é um achado, não um detalhe:
            # dois cadastros disputando o mesmo EAN são o mesmo produto, e quem
            # resolve isso é a tela de duplicados — que sabe mover o de-para, os
            # itens de venda e o custo junto.
            "message": (f"{r['itens']} item(ns) do cardápio — {r['vinculados']} vinculado(s), "
                        f"{r['criados']} criado(s) em rascunho, "
                        f"{depois['vinculados']} venda(s) reconciliada(s)"
                        + (f", {r['precos']} preço(s) de venda" if r.get("precos") else "")
                        + (f". {r['ean_de_outro']} item(ns) trazem EAN que já é de outro "
                           "cadastro — abra o produto e use Vincular"
                           if r.get("ean_de_outro") else "")
                        # ⚠️ Dito, para o "nenhuma categoria mudou" não se ler como defeito.
                        + ("" if r.get("categorias_do_pdv", True)
                           else ". As categorias do PDV estão desligadas: nenhuma categoria "
                                "nem setor foi trazido"))}


@router.post("/reconciliar")
def reconciliar(ctx: Contexto = Depends(requer_permissao("integracao.pdv"))) -> dict:
    """Passa o de-para de novo nos itens de venda sem produto.

    Existe separado do cardápio porque o de-para também se arruma **à mão**, na
    tela de Vendas: depois de ligar meia dúzia de itens ali, é isto que faz o
    CMV teórico do mês passado enxergar o conserto.
    """
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        r = cardapio.reconciliar(cur, id_unidade)
        auditoria.registrar(cur, ctx.id_usuario, "integracao", SERVICO, "reconciliar",
                            depois=r, id_unidade=id_unidade)
    return {**r, "message": f"{r['vinculados']} item(ns) de venda vinculado(s)"}


# ---------------------------------------------------------------------------
# A mão inversa: enviar cadastros daqui para o cardápio do PDV
# ---------------------------------------------------------------------------

def _envio_ligado(cur, id_unidade: int) -> None:
    """O interruptor é a primeira porta; a conta certa é a segunda."""
    cur.execute(
        "SELECT enviar_ao_pdv FROM integracoes WHERE id_unidade = %s AND servico = %s",
        (id_unidade, SERVICO),
    )
    linha = cur.fetchone()
    if not linha or not linha["enviar_ao_pdv"]:
        raise HTTPException(
            status_code=409,
            detail=("O envio ao PDV está desligado. Ligue em Integrações ▸ PDV Legal, "
                    "em 'Enviar informações ao PDV'."),
        )


class MarcarCategorias(BaseModel):
    """⚠️ `simular` VERDADEIRO por padrão: quem esquecer o campo recebe a
    prévia, nunca uma escrita em trinta cadastros."""

    simular: bool = True


@router.post("/envio/marcar-categorias")
def marcar_categorias(
    body: MarcarCategorias | None = None,
    ctx: Contexto = Depends(requer_permissao("cadastros.categorias", "admin.integracoes")),
) -> dict:
    """Marca para integrar as categorias que JÁ EXISTEM no cardápio do PDV.

    🔑 **Pedido do dono (09/09/2026).** Sem nenhuma categoria marcada, todo
    produto marcado trava na fila: o PDV só resolve o grupo do produto se a
    categoria daqui tiver sido adotada lá. Na conta real eram 636 produtos
    parados por 30 categorias que ninguém tinha marcado — e marcá-las uma a uma
    são trinta idas ao cadastro para responder sempre a mesma pergunta.

    ⚠️ **NÃO exige o envio ligado, ao contrário da fila.** Este é o passo de
    PREPARAR: marcar não manda nada para lugar nenhum. Exigir o interruptor
    aqui obrigaria a ligá-lo antes de a fila estar sã — que é exatamente o que
    o dono não queria fazer.

    ⚠️ **Precisa da credencial**, porque quem responde "esta categoria existe no
    cardápio?" é o PDV. Sem ela não há como distinguir a categoria de venda da
    categoria de compra, e marcar as duas poria as de compra na fila propondo
    criar grupo que ninguém quer no cardápio do cliente.
    """
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        try:
            cliente = _cliente(cur, id_unidade)
            filial = _filial(cur, id_unidade)
        except HTTPException:
            raise
        try:
            r = envio.marcar_categorias_do_cardapio(
                cur, cliente, filial, ctx.id_usuario,
                simular=(body.simular if body else True))
        except ErroPdv as e:
            # ⚠️ Falhar a leitura NÃO pode virar "então marque tudo": sem saber o
            # que existe lá, marcar é escolher errado em silêncio.
            raise HTTPException(
                status_code=502,
                detail=(f"Não deu para ler o cardápio do PDV para saber quais categorias "
                        f"já existem lá: {e.mensagem}"))
        if r["aplicado"] and r["marcam"]:
            auditoria.registrar(cur, ctx.id_usuario, "integracao", SERVICO,
                                "marcar_categorias",
                                depois={"marcadas": len(r["marcam"])}, id_unidade=id_unidade)
    return r


@router.get("/envio/fila")
def envio_fila(ctx: Contexto = Depends(requer_permissao("integracao.pdv",
                                                        "admin.integracoes"))) -> dict:
    """As três abas: pendentes, integrados e erros.

    ⚠️ **Pendentes é uma CONSULTA, não uma tabela.** Ver `services/pdv/envio.py`:
    uma fila mantida à mão precisaria ser alimentada em todo lugar que salva um
    cadastro, e o próximo lugar — que vai existir — nasceria sem ela.
    """
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        _envio_ligado(cur, id_unidade)
        # ⚠️ O cliente vai junto: a fila PERGUNTA ao PDV o que já existe lá.
        # Sem isso ela mandaria CRIAR para os grupos que já estão no cardápio.
        try:
            return envio.fila(cur, id_unidade, _cliente(cur, id_unidade),
                              _filial(cur, id_unidade))
        except ErroPdv as e:
            # ⚠️ Falhar a leitura NÃO pode virar "então crie tudo": a tela diz
            # que não deu para falar com o PDV, e o padrão seguro é não agir.
            raise HTTPException(
                status_code=502,
                detail=(f"Não deu para ler o cardápio do PDV para saber o que já existe "
                        f"lá: {e}. Sem essa leitura a lista mostraria como 'criar' o que "
                        f"já está no cardápio."))


class EnvioPedido(BaseModel):
    """O que enviar. Vazio = tudo o que está pendente."""

    itens: list[dict] | None = None


@router.post("/envio")
def envio_disparar(body: EnvioPedido,
                   ctx: Contexto = Depends(requer_permissao("integracao.pdv",
                                                            "admin.integracoes"))) -> dict:
    """Envia os pendentes, um a um, e grava CADA tentativa.

    ⚠️ **Um a um, e o erro de um não derruba o lote.** O que falhou vai para a
    aba de erros com a mensagem do PDV ao lado do corpo mandado — "erro 400"
    sozinho não diz o que ajustar; com o payload, quem olha vê que faltou o
    grupo ou que o nome já existe.

    ⚠️ **Categoria antes de setor.** O produto no cardápio aponta para os dois,
    e a ordem evita que a aba de erros encha de falha de dependência — que não é
    erro, é ordem.
    """
    # ---- preparo: uma transação curta, que só LÊ ----
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        _envio_ligado(cur, id_unidade)
        cliente = _cliente(cur, id_unidade)

        cur.execute("SELECT cnpj FROM empresa WHERE id = 1")
        empresa = cur.fetchone()
        # 🔑 De quem é a conta — antes de escrever qualquer coisa.
        envio.conferir_a_conta(cliente, (empresa or {}).get("cnpj"))

        panorama = envio.fila(cur, id_unidade, cliente, _filial(cur, id_unidade))
        pendentes = panorama["pendentes"]

        # 🔑 **Pendência sem o que fazer FECHA aqui.** Tirar do PDV uma
        # categoria que já está desativada lá pede uma ação que não existe: a
        # pendência ficaria aberta para sempre, e uma fila com linhas que
        # ninguém consegue resolver é uma fila que ninguém mais lê. Fecha sem
        # `id_envio` — o registro diz "resolvida, e nada precisou ser enviado".
        for i in panorama["integrados"]:
            cur.execute(
                """UPDATE pdv_pendencias SET resolvido_em = now()
                    WHERE tipo = %s AND id_registro = %s AND resolvido_em IS NULL""",
                (i["tipo"], i["id_registro"]),
            )

    if body.itens:
        querem = {(i.get("tipo"), i.get("id_registro")) for i in body.itens}
        pendentes = [p for p in pendentes if (p["tipo"], p["id_registro"]) in querem]

    # Categoria primeiro: o produto do cardápio aponta para o grupo.
    ordem = {envio.CATEGORIA: 0, envio.SETOR: 1}
    pendentes.sort(key=lambda p: (ordem.get(p["tipo"], 9), p["nome"]))

    # A filial da tabela de preços: sem ela o preço não sai, e o cadastro sai
    # igual. ⚠️ Uma só — preço é POR filial, e mandar o daqui para a loja errada
    # seria pior que não mandar.
    with get_cursor() as cur:
        filial = _filial(cur, id_unidade)

    # ---- o envio: UMA TRANSAÇÃO POR ITEM ----
    # 🔑 **O PDV não volta atrás, e o banco daqui volta.** Na primeira versão o
    # laço inteiro rodava dentro de um `with get_cursor()`: o envio de um setor
    # levantou no fim, a transação foi desfeita, e os 29 registros das
    # categorias já adotadas no PDV sumiram daqui. Ficamos com o cardápio
    # alterado do outro lado e nenhum registro deste — o pior dos dois mundos,
    # porque a fila não sabia mais o que tinha mandado.
    #
    # Cada item agora grava a sua própria linha, comitada, antes do próximo.
    # ⚠️ Sobra uma janela de UM item (se o processo morrer entre a chamada ao
    # PDV e o commit), e ela é aceitável porque se conserta sozinha: a fila
    # relê o cardápio e vê que aquele registro já está adotado.
    enviados, falhas = 0, 0
    for item in pendentes:
        try:
            resposta = envio.enviar_um(cliente, item, filial)
            # 🔑 **Nem toda rota do PDV responde um OBJETO.** `impressoras/update`
            # devolve a STRING "Registry updated successfully!", como o `delete`
            # já fazia — e o `.get("id")` num `str` levanta AttributeError. O
            # envio do setor dava **500 com corpo vazio** depois de o PDV ter
            # gravado: a alteração ia, a pendência ficava aberta e a tela só
            # sabia dizer que falhou. O cliente já tolerava a string; quem supunha
            # o dicionário era esta linha.
            corpo_resposta = resposta if isinstance(resposta, dict) else {}
            codigo = str(corpo_resposta.get("id") or item.get("codigo_pdv") or "") or None
            with get_cursor() as cur:
                cur.execute(
                    """INSERT INTO pdv_envios (id_unidade, tipo, id_registro, acao, estado,
                                               impressao, enviado, resposta, codigo_pdv,
                                               id_usuario)
                       VALUES (%s, %s, %s, %s, 'OK', %s, %s, %s, %s, %s)
                       RETURNING id""",
                    (id_unidade, item["tipo"], item["id_registro"], item["acao"],
                     item["impressao"], Json(item["corpo"]), Json(resposta), codigo,
                     ctx.id_usuario),
                )
                id_envio = cur.fetchone()["id"] if cur.description else None
                # ⚠️ A impressora não tem código externo: sem guardar o código
                # dela aqui, o próximo envio criaria outra com o mesmo nome.
                if item["tipo"] == envio.SETOR and codigo:
                    cur.execute("UPDATE setores SET codigo_pdv = %s WHERE id = %s",
                                (codigo, item["id_registro"]))
                # 🔑 **O produto também guarda o código, e não guardava.** O
                # primeiro cadastro real foi criado no PDV (código 10735980) e o
                # vínculo não voltou para cá: `produtos.codigo_pdv` continuou
                # nulo. O que segurou a fila foi o `codRefExterna` gravado do
                # outro lado — mas ele é a rede, não o vínculo: `codigo_pdv` é o
                # que a tela mostra, o que o `enviar_preco` usa e o que sobrevive
                # a alguém limpar o campo externo lá.
                if item["tipo"] == envio.PRODUTO and codigo:
                    cur.execute(
                        """UPDATE produtos SET codigo_pdv = %s
                            WHERE id = %s AND codigo_pdv IS NULL""",
                        (codigo, item["id_registro"]))
                # 🔑 **A pendência só fecha com o envio que deu CERTO.** No erro
                # ela fica aberta de propósito: é o que faz o registro voltar
                # para Pendentes depois de alguém corrigir o cadastro, sem
                # precisar mexer no cadastro de novo só para "reenfileirar".
                cur.execute(
                    """UPDATE pdv_pendencias
                          SET resolvido_em = now(), id_envio = %s
                        WHERE tipo = %s AND id_registro = %s AND resolvido_em IS NULL""",
                    (id_envio, item["tipo"], item["id_registro"]),
                )
            enviados += 1
        except ErroPdv as e:
            with get_cursor() as cur:
                cur.execute(
                    """INSERT INTO pdv_envios (id_unidade, tipo, id_registro, acao, estado,
                                               impressao, enviado, erro, id_usuario)
                       VALUES (%s, %s, %s, %s, 'ERRO', %s, %s, %s, %s)""",
                    (id_unidade, item["tipo"], item["id_registro"], item["acao"],
                     item["impressao"], Json(item["corpo"]), str(e), ctx.id_usuario),
                )
            falhas += 1

    with get_cursor() as cur:
        auditoria.registrar(cur, ctx.id_usuario, "integracao", SERVICO, "enviar",
                            depois={"enviados": enviados, "falhas": falhas,
                                    "pedidos": len(pendentes)},
                            id_unidade=id_unidade)

    if not pendentes:
        return {"enviados": 0, "falhas": 0, "message": "Nada pendente para enviar."}
    return {"enviados": enviados, "falhas": falhas,
            "message": (f"{enviados} enviado(s)"
                        + (f", {falhas} com erro" if falhas else ""))}
