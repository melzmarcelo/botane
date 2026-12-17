"""O que o SITE DO CLIENTE pode ler — sem login, sem token, sem cabeçalho.

🔑 **Pedido do dono (21/09/2026):** *"agora vamos criar o site para o cliente,
onde o front será separado, no oficial vamos colocar em
reserva.botanedeliecafe.com.br. Os itens serão: Reserva, Catálogos cadastrados e
ativos, Entre em Contato (onde vai abrir o whatsapp para enviar mensagem para o
número cadastrado para a empresa)."*

⚠️ **Este é o único router SEM permissão, e por isso ele é o mais estreito do
sistema.** Todo o resto da casa declara a chave que exige; aqui quem entra é o
público da internet. A regra que substitui a permissão é a do CONTEÚDO: só sai
daqui o que a casa já decidiu publicar — o catálogo que ela marcou como ativo, o
telefone que ela cadastrou, os horários que o salão comporta.

⚠️ **Nada de `id` interno, nada de contagem, nada de dado de negócio.** A
tentação num endpoint público é reaproveitar o serializador de dentro; o preço é
vazar o que ninguém pediu — quantas mesas a casa tem, quantas reservas existem
hoje, o nome de quem atendeu. Cada resposta aqui é montada à mão.

⚠️ **A loja vem no CAMINHO, não no cabeçalho `X-Unidade`.** O site do cliente não
tem sessão para guardar loja; e um dia haverá duas casas com reserva, cada uma no
seu endereço. `/publico/{id_unidade}/...` deixa isso resolvido desde já.

🔑 **A porta continua sendo `parametros.reservas_ligado`**: casa que não faz
reserva não aparece aqui — nem o catálogo dela, que é do site de reservas.
"""

from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, File, HTTPException, Query, Request, Response, UploadFile

from database import get_cursor
from relogio import agora_da_casa
from seguranca import ip_do_cliente
from models.catalogos import ORIGEM_PRODUTOS
from models.reservas import CancelamentoDoSite, ClienteDoSite, IdentificacaoDoSite, PerfilDoSite, ReservaCreate, ReservaDoSite, TelefoneDoSite
from services import reserva_clientes as clientes
from services import catalogo_cartoes
from services import traducao
from services import reservas as reservas_servico
from services import reservas_agenda as agenda
from services import termo_consentimento as termo
from services import fidelidade
from services import whatsapp
from services import assistente_equipe
from services import notificacoes_loja
from services import site_config
from services import pedidos as pedidos_servico
from services import marca
from services import vales_site
from models.pedidos import ConsultaDeCep, EnderecoNovoDoCliente, PedidoDoCliente, PedidoDoSite
from models.fidelidade import CheckinDoSite, CodigoDoCaixa, PedidoDeCodigo

router = APIRouter(prefix="/publico", tags=["site do cliente"])

# Como o site chama a casa enquanto o cadastro da empresa está sem nome. ⚠️ Nunca
# o nome de uma casa de verdade: o cliente veria a marca de outra empresa.
_CASA_SEM_NOME = "Nossa casa"


def _so_digitos(v: str | None) -> str | None:
    """O telefone como o `wa.me` pede: só números, sem máscara.

    ⚠️ **O cadastro aceita o número digitado de qualquer jeito** — "(47) 99910-5033"
    é o normal —, e o link do WhatsApp não aceita nada além de dígitos. Quem
    limpa é aqui, não a tela: o site do cliente não deve saber o formato do
    cadastro da casa.
    """
    if not v:
        return None
    d = "".join(c for c in str(v) if c.isdigit())
    return d or None


def _casa_aberta(cur, id_unidade: int) -> dict:
    """A loja, se ela existe, está ativa e faz reserva. Senão, 404.

    ⚠️ **404, não 403.** Loja que não faz reserva não é um segredo guardado: do
    ponto de vista do site do cliente, ela simplesmente não existe. Um 403 diria
    ao público que aquele número corresponde a uma casa real.
    """
    cur.execute(
        """SELECT id, nome, apelido, cidade, uf, telefone, whatsapp, email,
                  logradouro, numero, bairro, cep, latitude, longitude, maps_url,
                  nullif(btrim(google_avaliacao_url), '') AS avaliacao_url,
                  nullif(btrim(wifi_rede), '') IS NOT NULL AS tem_wifi
             FROM unidades WHERE id = %s AND ativo""",
        (id_unidade,),
    )
    loja = cur.fetchone()
    if not loja or not reservas_servico.ligado(cur, id_unidade):
        raise HTTPException(status_code=404, detail="Casa não encontrada.")
    return dict(loja)


@router.get("/marca")
def marca_da_casa() -> dict:
    """O nome e a logo da casa, para a tela de ENTRADA do sistema.

    🔑 **Pedido do dono (05/10/2026):** o login deixou de trazer o nome de uma
    casa escrito no código — mostra o que está em Administração ▸ Empresa.
    ⚠️ Pública por necessidade (é a tela de quem ainda não entrou), e por isso
    devolve só nome e logo. Ver `services/marca.py`.
    """
    with get_cursor() as cur:
        return marca.publica(cur)


@router.get("/marca/logo")
def logo_da_casa() -> Response:
    """A logo da casa num endereço FIXO — a imagem da prévia do link do site.

    🔑 **v1.2.0 (análise de 30/10/2026):** quem compartilha o site no WhatsApp ou no
    Instagram via só o endereço cru. A prévia (`og:image`) é lida por um robô que não roda
    JavaScript e precisa de um endereço absoluto que não mude — e o arquivo da logo muda de
    nome a cada envio (sufixo aleatório). Aqui o endereço fica, e o conteúdo acompanha.
    ⚠️ Cache CURTO (uma hora): a casa troca a logo e a prévia acompanha no mesmo dia.
    """
    import arquivos

    with get_cursor() as cur:
        url = (marca.publica(cur) or {}).get("logo_url")
    achado = arquivos.ler(url) if url else None
    if not achado:
        raise HTTPException(status_code=404, detail="A casa ainda não tem logo.")
    conteudo, tipo = achado
    if tipo == arquivos.PDF_TIPO:
        raise HTTPException(status_code=404, detail="A casa ainda não tem logo.")
    return Response(content=conteudo, media_type=tipo, headers={
        "Cache-Control": "public, max-age=3600", "X-Content-Type-Options": "nosniff"})


@router.get("/lojas")
def lojas() -> list[dict]:
    """As casas que recebem pelo site — o "Qual casa?" da página inicial.

    🔑 **Pedido do dono (24/09/2026):** duas lojas com reserva ligada no mesmo
    site. O cliente escolhe a casa; reserva, catálogos e contato são dela.
    ⚠️ **Só o NOME** (pedido do dono, 24/09/2026: *"no seletor de loja, colocar
    somente o nome; o endereço só ao selecionar, no rodapé"*). O endereço sai
    de `/casa`, depois da escolha. Nada de CNPJ, nada de quantas mesas.
    ⚠️ **Declarada ANTES de `/{id_unidade}/...`** por clareza; o caminho não
    colide, mas quem ler procura a lista antes do detalhe.
    """
    with get_cursor() as cur:
        cur.execute(
            """SELECT u.id, coalesce(nullif(u.apelido, ''), u.nome) AS nome
                 FROM unidades u JOIN parametros p ON p.id_unidade = u.id
                WHERE u.ativo AND p.reservas_ligado
                ORDER BY u.matriz DESC, u.nome""")
        return [{"id": r["id"], "nome": r["nome"]} for r in cur.fetchall()]


@router.get("/{id_unidade}/casa")
def casa(id_unidade: int) -> dict:
    """Quem é a casa, e como falar com ela.

    🔑 **É o que alimenta o "Entre em Contato"**: o WhatsApp sai daqui, do
    cadastro da empresa, e não escrito no site. O dia em que a casa trocar de
    número, ela troca em Administração ▸ Empresa e o site acompanha.
    ⚠️ **`whatsapp` pode vir nulo, e o site precisa lidar com isso** — hoje o
    campo está em branco nesta base. Devolver um número inventado seria pior que
    devolver nada: o cliente mandaria mensagem para um desconhecido.
    """
    with get_cursor() as cur:
        loja = _casa_aberta(cur, id_unidade)
        cur.execute(
            """SELECT nome_fantasia, razao_social, whatsapp, telefone, email,
                      instagram, logradouro, numero, bairro, cidade, uf, cep, logo_url,
                      cor_primaria
                 FROM empresa WHERE id = 1""",
        )
        e = dict(cur.fetchone() or {})

        # ⚠️ O telefone da LOJA ganha do da empresa: é para ele que quem quer
        # falar com esta casa deve ligar. O WhatsApp é da empresa porque é o
        # canal único que o dono cadastrou.
        # 🔑 **O contato é da LOJA, com a empresa como segundo degrau** (pedido do
        # dono, 24/09/2026: *"o entre em contato separado por loja"*). Loja sem
        # WhatsApp próprio continua mostrando o da empresa, que é o de sempre.
        zap = _so_digitos(loja.get("whatsapp")) or _so_digitos(e.get("whatsapp"))
        # ⚠️ O endereço vai INTEIRO de um lado ou do outro: misturar a rua da
        # empresa com o bairro da loja daria um endereço que não existe.
        fonte = loja if loja.get("logradouro") else e
        endereco = ", ".join(
            [p for p in (fonte.get("logradouro"), fonte.get("numero"), fonte.get("bairro"))
             if p])

        return {
            "loja": loja["apelido"] or loja["nome"],
            "casa": e.get("nome_fantasia") or e.get("razao_social") or _CASA_SEM_NOME,
            "cidade": loja.get("cidade") or e.get("cidade"),
            "uf": loja.get("uf") or e.get("uf"),
            "endereco": endereco or None,
            "cep": fonte.get("cep"),
            # 🔑 (04/12/2026, pedido do dono: "como chegar mais preciso") O ponto da LOJA no mapa — o mesmo do
            # check-in da fidelidade. Com ele, o "Como chegar" leva à porta, e não ao endereço adivinhado.
            "mapa": ({"lat": float(loja["latitude"]), "lng": float(loja["longitude"])}
                     if loja.get("latitude") is not None and loja.get("longitude") is not None else None),
            # 🔑 186: o link do LUGAR no Google Maps, quando a loja cadastrou — o "Como chegar" vai direto a ele.
            "maps_url": (loja.get("maps_url") or "").strip() or None,
            # 🔑 (04/12/2026) O botão discreto "Avaliar no Google", abaixo do "Fale com a gente".
            "avaliacao_url": loja.get("avaliacao_url"),
            # Só o "tem": a senha sai por `POST /{loja}/wifi`, para quem tem cadastro.
            "tem_wifi": bool(loja.get("tem_wifi")),
            # 🔑 187 (05/12/2026): o que a casa configurou para o app (Portal de Clientes ▸ App de reservas).
            "app": site_config.publico(cur, id_unidade),
            "telefone": loja.get("telefone") or e.get("telefone"),
            # 🔑 Só os dígitos: é o que o `https://wa.me/<numero>` pede.
            "whatsapp": zap,
            "email": loja.get("email") or e.get("email"),
            "instagram": e.get("instagram"),
            # 🔑 **A logo cadastrada** (pedido do dono, 21/09/2026). Nula quando
            # a casa ainda não enviou uma — e aí o site desenha o medalhão com o
            # nome, como o protótipo. ⚠️ Inventar uma imagem seria pior: o
            # cliente veria a marca de outra pessoa.
            "logo_url": e.get("logo_url"),
            # A cor da casa, que o cadastro já guarda. O site pinta a capa com
            # ela em vez de trazer um verde escrito no HTML.
            "cor": e.get("cor_primaria"),
            # 🔑 **A aparência da CASA** (15/10/2026, pedido do dono: "tudo com o mesmo
            # layout"): a mesma que o feed do Cardápio Vivo recebe — cores, fonte dos títulos
            # e logo. O site e o feed leem daqui, e a casa muda num lugar só.
            "marca": _marca_da_casa(cur, id_unidade, e.get("logo_url")),
            **_quando_atende(cur, id_unidade),
            **_textos_do_zap(cur, id_unidade),
            # 🔑 **A fidelidade desta loja** (091): as regras, para o site mostrar o
            # item "Fidelidade" e o que falta. Nula com o programa desligado aqui.
            # ⚠️ Sem o token — ele é da MESA, e vem só pelo QR.
            "fidelidade": (fidelidade.regras(fidelidade.config(cur))
                           if fidelidade.ligada(cur, id_unidade) else None),
            # 🔑 **O que o site MOSTRA** (migração 144, pedido do dono, 30/10/2026): sem a
            # marca, o site não desenha o botão. ⚠️ Esconder não desliga: o QR da mesa
            # (check-in) continua abrindo a fidelidade, e a agenda do balcão continua.
            **_botoes_do_site(cur, id_unidade),
            # 🔑 (173) A venda de vales pelo site: ligada, com chave Pix e algum modelo pronto.
            "vales_no_site": vales_site.no_site(cur, id_unidade),
        }


def _botoes_do_site(cur, id_unidade: int) -> dict:
    cur.execute(
        """SELECT reservas_no_site, fidelidade_no_site FROM reserva_config
            WHERE id_unidade = %s""", (id_unidade,))
    r = cur.fetchone()
    return {"reservas_no_site": bool(r["reservas_no_site"]) if r else True,
            "fidelidade_no_site": bool(r["fidelidade_no_site"]) if r else True}


def _marca_da_casa(cur, id_unidade: int, logo_da_empresa: str | None) -> dict:
    from services import cardapio_vivo
    cfg = cardapio_vivo.config(cur, id_unidade)
    return {"cor_principal": cfg["cor_principal"], "cor_fundo": cfg["cor_fundo"],
            "fonte": cfg["fonte"], "logo": cfg["logo_url"] or logo_da_empresa}


def _aceite_do_termo(cur, id_cliente: int, aceitou: bool) -> None:
    """O termo em vigor cita a fidelidade: sem ele aceito, a visita não conta."""
    if aceitou:
        clientes.aceitar_termo(cur, id_cliente)
    cur.execute("SELECT termo_versao FROM reserva_clientes WHERE id = %s", (id_cliente,))
    if not termo.em_dia(cur.fetchone()["termo_versao"]):
        raise HTTPException(
            status_code=409,
            detail="Para participar da fidelidade, marque que está de acordo com o termo "
                   "de consentimento atualizado.")


@router.post("/{id_unidade}/fidelidade/codigo/pedir")
def pedir_codigo(id_unidade: int, corpo: PedidoDeCodigo, pedido: Request) -> dict:
    """O cliente leu o QR do CAIXA: abre o pedido de código da visita (097).

    ⚠️ **A resposta NÃO traz o código** — ele só aparece na tela do caixa. Devolvê-lo
    aqui faria o cliente confirmar a própria visita sem ninguém da casa ver.
    """
    # O aceite grava na transação dele: um pedido recusado não desfaz o termo.
    with get_cursor() as cur:
        id_cliente = _cliente_da_fidelidade(cur, id_unidade, corpo.telefone, pedido)
        if corpo.aceite_termo:
            clientes.aceitar_termo(cur, id_cliente)
    with get_cursor() as cur:
        _aceite_do_termo(cur, id_cliente, False)
        return fidelidade.solicitar(cur, id_unidade, id_cliente, corpo.token)


@router.post("/{id_unidade}/fidelidade/codigo/confirmar")
def confirmar_codigo(id_unidade: int, corpo: CodigoDoCaixa, pedido: Request) -> dict:
    """O cliente digitou o código que o caixa passou: a visita conta, com os selos (097)."""
    with get_cursor() as cur:
        id_cliente = _cliente_da_fidelidade(cur, id_unidade, corpo.telefone, pedido)
        resposta, erro = fidelidade.confirmar(cur, id_unidade, id_cliente, corpo.codigo)
    # ⚠️ Levanta DEPOIS do `with`: a tentativa errada já foi gravada (é ela que cancela o
    # pedido na quinta vez) e não pode ser desfeita junto com a recusa.
    if erro:
        raise HTTPException(status_code=409, detail=erro)
    return resposta


def _cliente_da_fidelidade(cur, id_unidade: int, telefone: str, pedido: Request) -> int:
    """O cliente deste telefone, numa casa com fidelidade — ou a recusa que explica."""
    if not fidelidade.ligada(cur, id_unidade):
        raise HTTPException(status_code=404, detail="Esta casa não tem programa de fidelidade.")
    # ⚠️ Conta como tentativa, como a busca de cadastro: é leitura por telefone.
    clientes.marcar_tentativa(cur, id_unidade, _de_onde_veio(pedido))
    fone = clientes.telefone_valido(telefone)
    cur.execute("SELECT id FROM reserva_clientes WHERE telefone = %s", (fone,))
    linha = cur.fetchone()
    if not linha:
        raise HTTPException(status_code=404,
                            detail="Não achamos cadastro neste telefone. Cadastre-se para participar.")
    return linha["id"]


@router.post("/{id_unidade}/fidelidade/cartao")
def cartao_fidelidade(id_unidade: int, corpo: TelefoneDoSite, pedido: Request) -> dict:
    """O cartão do cliente: visitas, quanto falta e os prêmios ganhos.

    🔑 **Pedido do dono (24/09/2026):** *"no site de Reservas o link acima do Entre em
    contato, onde o usuário pode ver quantos pontos tem e quanto falta."*
    ⚠️ Pelo telefone, como a reserva (decisão do dono de 24/09: o telefone basta).
    """
    with get_cursor() as cur:
        id_cliente = _cliente_da_fidelidade(cur, id_unidade, corpo.telefone, pedido)
        return fidelidade.cartao(cur, id_cliente)


@router.post("/{id_unidade}/fidelidade/checkin")
def checkin_fidelidade(id_unidade: int, corpo: CheckinDoSite, pedido: Request) -> dict:
    """O check-in do QR da mesa: uma visita por dia, com a casa aberta.

    ⚠️ **O termo em vigor cita a fidelidade** (versão 2026-09-24.2). Quem aceitou
    só o anterior precisa aceitar este antes da primeira visita contar — o site
    mostra a caixa quando o cartão diz `precisa_termo`.
    """
    # ⚠️ **O aceite grava na SUA transação**: um check-in recusado (fora do
    # horário, dia que não conta) não pode desfazer o termo que a pessoa aceitou.
    with get_cursor() as cur:
        id_cliente = _cliente_da_fidelidade(cur, id_unidade, corpo.telefone, pedido)
        if corpo.aceite_termo:
            clientes.aceitar_termo(cur, id_cliente)
    with get_cursor() as cur:
        cur.execute("SELECT termo_versao FROM reserva_clientes WHERE id = %s", (id_cliente,))
        if not termo.em_dia(cur.fetchone()["termo_versao"]):
            raise HTTPException(
                status_code=409,
                detail="Para participar da fidelidade, marque que está de acordo com o termo "
                       "de consentimento atualizado.")
        return fidelidade.checkin(
            cur, id_unidade, id_cliente, corpo.token,
            posicao={"latitude": corpo.latitude, "longitude": corpo.longitude,
                     "precisao": corpo.precisao})


@router.get("/{id_unidade}/termo")
def termo_de_consentimento(id_unidade: int) -> dict:
    """O termo de consentimento (LGPD) que o cadastro pede para aceitar.

    🔑 **Pedido do dono (24/09/2026)**: *"o termo pode abrir em um popup … e para
    seguir o cadastro é necessário ter marcado."* O texto e a versão vêm de
    `services/termo_consentimento.py` — a mesma versão que o aceite grava.
    ⚠️ Com o nome e o contato da LOJA, pelo mesmo degrau de `/casa`.
    """
    with get_cursor() as cur:
        loja = _casa_aberta(cur, id_unidade)
        cur.execute("SELECT nome_fantasia, razao_social, whatsapp, email FROM empresa WHERE id = 1")
        e = dict(cur.fetchone() or {})
    zap = _so_digitos(loja.get("whatsapp")) or _so_digitos(e.get("whatsapp"))
    return termo.termo(
        casa=e.get("nome_fantasia") or e.get("razao_social") or _CASA_SEM_NOME,
        razao_social=e.get("razao_social"),
        email=loja.get("email") or e.get("email"),
        whatsapp=zap or None,
    )


# 🔑 **Os nomes dos dias, na voz de quem lê** — "Ter" e "Qua", não "2" e "3". A
# tela do cliente mostra "Ter · Qua · Qui · Sex · Sáb", como o protótipo.
# ⚠️ ISO: 1 = segunda … 7 = domingo. É a convenção da casa desde
# `parametros.fechamento_dia_semana`, e duas convenções de dia da semana no
# mesmo sistema não dão erro em lugar nenhum — só marcam no dia errado.
_DIAS = {1: "Seg", 2: "Ter", 3: "Qua", 4: "Qui", 5: "Sex", 6: "Sáb", 7: "Dom"}


def _textos_do_zap(cur, id_unidade: int) -> dict:
    """As mensagens que a casa escreveu para o WhatsApp (migração 081).

    🔑 **Pedido do dono (21/09/2026):** *"em configurações da reserva, colocar o
    texto padrão configurável para o whatsapp."* Estavam escritas no site, e
    texto de cliente escrito em código só muda quando alguém publica.

    ⚠️ **Os marcadores são trocados no SITE, não aqui.** `{pessoas}`, `{data}` e
    `{hora}` só existem no instante do clique — o servidor não sabe o que o
    cliente escolheu, e montar a frase aqui exigiria mandar a escolha de volta
    para receber um texto.
    """
    cur.execute(
        """SELECT whatsapp_texto, whatsapp_texto_reserva
             FROM reserva_config WHERE id_unidade = %s""",
        (id_unidade,),
    )
    t = dict(cur.fetchone() or {})
    return {
        "zap_texto": t.get("whatsapp_texto"),
        "zap_texto_reserva": t.get("whatsapp_texto_reserva"),
    }


def _quando_atende(cur, id_unidade: int) -> dict:
    """Em que dias a casa atende, e se ela está aberta AGORA.

    🔑 **É o que a capa do protótipo mostra**: a tarja "Aberto agora" e a linha
    com os dias. Sem isso o cliente abre o site às 23h, vê "Reservar uma mesa" e
    só descobre que a casa está fechada depois de escolher dia e horário.

    ⚠️ **"Aberto agora" é sobre a CASA, não sobre a reserva.** A última reserva
    é mais cedo que o fechamento de propósito — quem chega às 17h55 numa casa
    que fecha às 18h ainda é atendido, mas já não se reserva mesa.
    """
    cur.execute(
        """SELECT dia_semana, aberto, abre, fecha FROM reserva_horarios
            WHERE id_unidade = %s ORDER BY dia_semana""",
        (id_unidade,),
    )
    linhas = [dict(r) for r in cur.fetchall()]
    abertos = [d for d in linhas if d["aberto"]]
    # ⚠️ **A hora da CASA, nunca a do contêiner.** Era `datetime.now()`, e no
    # App Platform o processo roda em UTC: às 15:25 em Blumenau o servidor via
    # 18:25, passava do fechamento das 18:00 e a tarja dizia "Fechado · abre Qua
    # 09:30" com a casa cheia. Errava TODO dia, nas três últimas horas do
    # expediente. Ver `relogio.py` — é a segunda vez que este erro aparece.
    agora = agora_da_casa()
    # 🔑 **Hoje e o próximo dia olham a DATA, não só a semana** (089): o 12/10
    # cai numa segunda fechada e abre; o dia bloqueado cai num sábado aberto e
    # não abre. A linha "Ter–Sex" continua sendo a semana — é o padrão da casa.
    datas = agenda.janelas(cur, id_unidade, agora.date(), agora.date() + timedelta(days=14))
    hoje = datas[agora.date()]["janela"] if datas[agora.date()]["aberta"] else None
    return {
        "dias": [_DIAS[d["dia_semana"]] for d in abertos],
        # 🔑 (05/12/2026, pedido do dono: "mesmo com horários diferentes, no app aparece sempre o mesmo horário") O
        # horário de CADA dia aberto, na ordem da semana — o site junta os dias de horário igual ("Ter–Sex 09:30 às
        # 18:00 · Sáb 09:00 às 13:00"). Antes só ia o de hoje, e parecia valer para todos.
        "semana": [{"dia": _DIAS[d["dia_semana"]], "abre": d["abre"].strftime("%H:%M"),
                    "fecha": d["fecha"].strftime("%H:%M")}
                   for d in abertos if d.get("abre") and d.get("fecha")],
        "aberta_agora": bool(hoje and hoje["abre"] <= agora.time() <= hoje["fecha"]),
        # ⚠️ Quando a casa abre de novo, para a tarja poder dizer "abre Sáb 11:00"
        # em vez de só "fechado" — que é uma porta na cara de quem chegou.
        "hoje": (f'{hoje["abre"].strftime("%H:%M")} às {hoje["fecha"].strftime("%H:%M")}'
                 if hoje else None),
        # ⚠️ **Hoje entra quando a casa ainda não abriu.** Começava no dia
        # seguinte, e numa quarta às 08:00 com abertura às 09:30 a tarja dizia
        # "abre Qui 09:30" — pulava o próprio dia. Depois do fechamento, o
        # próximo é outro dia.
        "proximo": next(
            (f'{_DIAS[d.isoweekday()]} às {x["janela"]["abre"].strftime("%H:%M")}'
             for d, x in sorted(datas.items())
             if x["aberta"] and (d > agora.date() or agora.time() < x["janela"]["abre"])),
            None),
    }


_IDIOMA = Query(default=None, pattern="^(pt|en|de)$",
                description="O idioma do site (103): nomes e textos em inglês ou alemão, "
                            "com o português onde faltar tradução.")


@router.get("/{id_unidade}/catalogos")
def catalogos(id_unidade: int, idioma: str | None = _IDIOMA) -> list[dict]:
    """Os catálogos que a casa está publicando HOJE.

    🔑 *"Catálogos cadastrados e ativos"* — e "ativo" aqui é mais estreito que a
    situação: entra o que está `ATIVO`, **dentro do período** e **com arquivo**.
    ⚠️ **Sem PDF não entra na lista.** Um catálogo ativo sem arquivo é uma capa
    sem conteúdo; mostrá-lo ao cliente seria oferecer um cardápio que não abre.
    A tela de dentro avisa a casa exatamente sobre isso.
    ⚠️ **A regra do "no ar" é a MESMA de `services/catalogos.py`**, escrita em
    SQL aqui porque a consulta é outra — se ela mudar lá, muda aqui. É o preço de
    não trazer o serializador de dentro para uma rota pública.
    """
    with get_cursor() as cur:
        _casa_aberta(cur, id_unidade)
        cur.execute(
            """SELECT c.id, c.nome, c.nome_en, c.nome_de, c.origem, c.arquivo_url, c.arquivo_bytes,
                      c.publica_ate, c.exige_cadastro,
                      -- 🔑 **Quantos produtos VIVOS o cardápio tem.** É o que
                      -- diz se um catálogo de PRODUTOS tem o que mostrar — o
                      -- equivalente do `arquivo_url IS NOT NULL` do PDF.
                      (SELECT count(*)
                         FROM catalogo_itens i
                         JOIN catalogo_categorias g ON g.id = i.id_categoria
                         LEFT JOIN produtos p ON p.id = i.id_produto
                        WHERE g.id_catalogo = c.id AND (p.ativo OR i.tipo = 'ESCOLHA')) AS itens,
                      -- 🔑 **É um Cardápio Vivo desta loja?** (pedido do dono, 14/10/2026:
                      -- o site abre o feed, e não a tela antiga de seções). Desde a 117 pode
                      -- haver vários: vem o nome no link e se é o principal.
                      (SELECT k.slug FROM cardapio_vivos k
                        WHERE k.id_unidade = %s AND k.id_catalogo = c.id) AS vivo_slug,
                      (SELECT k.principal FROM cardapio_vivos k
                        WHERE k.id_unidade = %s AND k.id_catalogo = c.id) AS vivo_principal,
                      -- 🔑 **A capa do cartão no site** (layout novo, 05/11/2026): a 1ª foto de
                      -- seção, na ordem do cardápio; sem nenhuma, a 1ª foto de prato vivo.
                      coalesce(
                        (SELECT g.foto_url FROM catalogo_categorias g
                          WHERE g.id_catalogo = c.id AND g.foto_url IS NOT NULL
                          ORDER BY g.ordem, g.id LIMIT 1),
                        (SELECT coalesce(i.foto_url, p.foto_url)
                           FROM catalogo_itens i
                           JOIN catalogo_categorias g ON g.id = i.id_categoria
                           LEFT JOIN produtos p ON p.id = i.id_produto
                          WHERE g.id_catalogo = c.id AND (p.ativo OR i.tipo = 'ESCOLHA')
                            AND coalesce(i.foto_url, p.foto_url) IS NOT NULL
                          ORDER BY g.ordem, i.ordem, i.id LIMIT 1)) AS capa
                 FROM catalogos c
                -- 🔑 **Visível NESTA loja** (migração 087), e não "dono é esta
                -- loja": a casa marca em que lojas cada catálogo aparece.
                WHERE EXISTS (SELECT 1 FROM catalogo_lojas l
                               WHERE l.id_catalogo = c.id AND l.id_unidade = %s)
                  AND c.situacao = 'ATIVO'
                  AND (c.publica_de IS NULL OR c.publica_de <= current_date)
                  AND (c.publica_ate IS NULL OR c.publica_ate >= current_date)
                ORDER BY c.publica_de NULLS FIRST, lower(c.nome)""",
            (id_unidade, id_unidade, id_unidade),
        )
        saida = []
        for r in cur.fetchall():
            r = dict(r)
            r["nome"] = traducao.escolher(r["nome"], r["nome_en"], r["nome_de"], idioma)
            # ⚠️ **Capa sem conteúdo não entra**, e cada origem tem o seu
            # conteúdo: o PDF é o arquivo, o PRODUTOS são os itens. Mostrar
            # qualquer uma das duas vazia seria oferecer um cardápio que não
            # abre. A tela de dentro avisa a casa exatamente sobre isso.
            if r["origem"] == ORIGEM_PRODUTOS:
                if not r["itens"]:
                    continue
                saida.append({
                    "nome": r["nome"], "origem": ORIGEM_PRODUTOS,
                    "exige_cadastro": r["exige_cadastro"],
                    # ⚠️ **O id entra aqui, e é a exceção da regra "nada de id
                    # interno".** Sem ele o site não tem como pedir o cardápio
                    # de volta. Não é segredo: é a chave de algo que a casa
                    # DECIDIU publicar, como o sufixo do PDF também é.
                    "id": r["id"],
                    "arquivo_url": None, "bytes": None,
                    "ate": r["publica_ate"],
                    # O site leva quem toca neste catálogo ao feed `/c/{loja}` — com
                    # `?cardapio=` quando não é o principal (117).
                    "cardapio_vivo": r["vivo_slug"] is not None,
                    "vivo": (None if r["vivo_slug"] is None else
                             {"slug": r["vivo_slug"], "principal": bool(r["vivo_principal"])}),
                    "capa": r["capa"],
                })
                continue
            if not r["arquivo_url"]:
                continue
            # 🔑 **Catálogo que exige cadastro NÃO entrega o endereço do PDF aqui**
            # (pedido do dono, 24/09/2026). O site recebe o id e pede o arquivo
            # por `/catalogos/{id}/abrir`, com telefone e nome. Esconder o botão
            # só na tela seria validação de enfeite: o link estaria na resposta.
            fechado = r["exige_cadastro"]
            saida.append({
                "nome": r["nome"], "origem": r["origem"],
                "exige_cadastro": fechado,
                # 🔑 O id vai SEMPRE (27/09/2026): o QR do cardápio na mesa aponta o
                # catálogo pelo id, inclusive o PDF aberto. Não é segredo — é a chave de
                # algo que a casa decidiu publicar; o que protege o fechado é o
                # `arquivo_url` nulo, não o id.
                "id": r["id"],
                "arquivo_url": None if fechado else r["arquivo_url"],
                "bytes": r["arquivo_bytes"],
                # ⚠️ Quando termina, para o site poder dizer "até domingo". Só
                # isso — a data de início não interessa a quem já está vendo.
                "ate": r["publica_ate"],
                # O PDF não tem foto: o site desenha o ícone.
                "capa": None,
            })
        return saida


@router.get("/{id_unidade}/catalogos/{id_catalogo}")
def cardapio(id_unidade: int, id_catalogo: int, idioma: str | None = _IDIOMA) -> dict:
    """O cardápio montado: categorias, subcategorias, itens e PREÇO.

    🔑 **Pedido do dono (22/09/2026):** apresentar o catálogo na tela do site,
    com a estrutura dos dois prints — categoria com foto e descrição, tira de
    subcategorias, e o item com nome, preço e descrição.

    ⚠️ **Só produto ATIVO sai daqui.** A tela de configuração mostra o
    desativado marcado, para a casa descobrir que publicou algo que saiu de
    linha; o site é quem o esconde. São papéis diferentes da mesma informação.

    ⚠️ **Seção vazia não sai.** Uma categoria sem item nenhum vivo viraria um
    título com nada embaixo — o cliente rolaria procurando o que não existe.

    🔑 **O preço é o VIGENTE da loja**, com o da casa como segundo degrau — a
    mesma cascata que o PDV usa (`produto_precos`, `id_unidade` primeiro).
    ⚠️ **Produto sem preço sai sem preço, não com zero.** Zero é um número, e um
    número no cardápio é uma promessa.
    """
    with get_cursor() as cur:
        _casa_aberta(cur, id_unidade)
        capa = _no_ar(cur, id_unidade, id_catalogo)
        if not capa or capa["origem"] != ORIGEM_PRODUTOS:
            raise HTTPException(status_code=404, detail="Cardápio não encontrado.")
        # ⚠️ **403 com a frase, não o cardápio.** Sem isto, a exigência de
        # cadastro seria só do botão: quem chamasse a rota direto leria tudo.
        if capa["exige_cadastro"]:
            raise HTTPException(status_code=403,
                                detail="Identifique-se para ver este cardápio.")
        return _montar_cardapio(cur, id_unidade, id_catalogo,
                                traducao.escolher(capa["nome"], capa["nome_en"], capa["nome_de"],
                                                  idioma), idioma)


def _no_ar(cur, id_unidade: int, id_catalogo: int) -> dict | None:
    """O catálogo, se ele está publicado HOJE nesta casa. Senão, None.

    ⚠️ **A regra do "no ar" é a mesma da lista** (ativo e dentro do período).
    Rascunho, fora do período ou de outra casa simplesmente não existe para o
    público — por isso quem chama responde 404.
    """
    cur.execute(
        """SELECT nome, nome_en, nome_de, origem, arquivo_url, exige_cadastro FROM catalogos
            WHERE id = %s AND situacao = 'ATIVO'
              AND EXISTS (SELECT 1 FROM catalogo_lojas l
                           WHERE l.id_catalogo = catalogos.id AND l.id_unidade = %s)
              AND (publica_de IS NULL OR publica_de <= current_date)
              AND (publica_ate IS NULL OR publica_ate >= current_date)""",
        (id_catalogo, id_unidade),
    )
    linha = cur.fetchone()
    return dict(linha) if linha else None


def _montar_cardapio(cur, id_unidade: int, id_catalogo: int, nome: str,
                     idioma: str | None = None) -> dict:
    """A árvore do cardápio montado por produtos: categorias, subcategorias, itens."""
    cur.execute(
        """SELECT g.id AS id_categoria, g.nome AS categoria,
                  g.descricao AS categoria_descricao, g.foto_url AS categoria_foto,
                  g.nome_en AS categoria_en, g.nome_de AS categoria_de,
                  g.descricao_en AS categoria_descricao_en, g.descricao_de AS categoria_descricao_de,
                  s.nome_en AS subcategoria_en, s.nome_de AS subcategoria_de,
                  s.descricao_en AS subcategoria_descricao_en,
                  s.descricao_de AS subcategoria_descricao_de,
                  -- 🔑 142: o item de ESCOLHA traz nome, descrição e foto dele.
                  CASE WHEN i.tipo = 'ESCOLHA' THEN i.nome_en ELSE p.nome_catalogo_en END AS produto_en,
                  CASE WHEN i.tipo = 'ESCOLHA' THEN i.nome_de ELSE p.nome_catalogo_de END AS produto_de,
                  CASE WHEN i.tipo = 'ESCOLHA' THEN i.descricao_en ELSE p.informacao_adicional_en END
                      AS informacao_en,
                  CASE WHEN i.tipo = 'ESCOLHA' THEN i.descricao_de ELSE p.informacao_adicional_de END
                      AS informacao_de,
                  i.tipo, p.id AS id_produto,
                  g.ordem AS categoria_ordem,
                  s.id AS id_subcategoria, s.nome AS subcategoria,
                  s.descricao AS subcategoria_descricao,
                  s.foto_url AS subcategoria_foto, s.ordem AS subcategoria_ordem,
                  i.id AS id_item, i.ordem AS item_ordem,
                  -- 🔑 30/10/2026: destaque e esgotado valem também no site (decisão do dono).
                  i.destaque,
                  (i.esgotado AND (i.esgotado_ate IS NULL OR i.esgotado_ate > now())) AS esgotado,
                  -- 🔑 **O nome de vitrine ganha do nome do cadastro**
                  -- (migração 085): o cadastro normaliza em CAIXA ALTA, e o
                  -- cardápio do cliente não é lugar de gritar. Nulo cai no
                  -- nome de sempre — a casa só escreve o segundo quando o
                  -- primeiro não serve.
                  coalesce(nullif(btrim(p.nome_catalogo), ''), p.nome, i.nome) AS produto,
                  coalesce(i.foto_url, p.foto_url) AS produto_foto,
                  CASE WHEN i.tipo = 'ESCOLHA' THEN i.descricao ELSE p.informacao_adicional END
                      AS informacao_adicional,
                  -- 🔑 O preço da LOJA primeiro, o da casa depois: é a
                  -- cascata de `services/precos.py`, e uma segunda regra
                  -- aqui faria o site cobrar diferente do balcão.
                  (SELECT pr.preco_venda FROM produto_precos pr
                    WHERE pr.id_produto = p.id AND pr.vigente_ate IS NULL
                      AND (pr.id_unidade = %(u)s OR pr.id_unidade IS NULL)
                    ORDER BY pr.id_unidade NULLS LAST LIMIT 1) AS preco
             FROM catalogo_itens i
             JOIN catalogo_categorias g ON g.id = i.id_categoria
             LEFT JOIN catalogo_subcategorias s ON s.id = i.id_subcategoria
             LEFT JOIN produtos p ON p.id = i.id_produto
            WHERE g.id_catalogo = %(c)s AND (p.ativo OR i.tipo = 'ESCOLHA')
            ORDER BY g.ordem, lower(g.nome),
                     s.ordem NULLS FIRST, lower(s.nome),
                     i.ordem, lower(coalesce(p.nome, i.nome))""",
        {"c": id_catalogo, "u": id_unidade},
    )
    linhas = [dict(r) for r in cur.fetchall()]
    # 🔑 142: adicionais de cada produto e as opções do item de escolha — as MESMAS que o
    # envio confere (`pedidos._com_opcoes`), para o site não oferecer o que o servidor recusa.
    opcoes = {l["id_item"]: {"tipo": l["tipo"], "id_produto": l["id_produto"]} for l in linhas}
    pedidos_servico._com_opcoes(cur, id_unidade, opcoes)
    from services import cardapio_vivo as cv_servico  # import tardio, como o resto deste arquivo
    linhas = [l for l in linhas if l["tipo"] != "ESCOLHA" or opcoes[l["id_item"]]["escolhas"]]
    # 🔑 O idioma do site (103): cada texto no idioma pedido, e o português onde faltar.
    if idioma in ("en", "de"):
        for l in linhas:
            for campo, fonte in (("categoria", "categoria"), ("categoria_descricao", "categoria_descricao"),
                                 ("subcategoria", "subcategoria"),
                                 ("subcategoria_descricao", "subcategoria_descricao"),
                                 ("produto", "produto"), ("informacao_adicional", "informacao")):
                l[campo] = traducao.escolher(l[campo], l.get(f"{fonte}_en"), l.get(f"{fonte}_de"), idioma)

    # 🔑 **A árvore é montada aqui, em memória, a partir de UMA consulta.**
    # Uma consulta por categoria transformaria um cardápio de dez seções em
    # dezenas de idas ao banco — e este é o caminho que o público percorre.
    categorias: list[dict] = []
    por_categoria: dict[int, dict] = {}
    por_subcategoria: dict[int, dict] = {}
    for l in linhas:
        cat = por_categoria.get(l["id_categoria"])
        if cat is None:
            # `id` da seção (30/10/2026): é por ele que o site encaixa os cartões. Não é id de
            # produto — a regra "nada de id de produto" continua valendo.
            cat = {"id": l["id_categoria"], "nome": l["categoria"], "descricao": l["categoria_descricao"],
                   "foto": l["categoria_foto"], "subcategorias": [], "itens": []}
            por_categoria[l["id_categoria"]] = cat
            categorias.append(cat)

        item = {
            # 🔑 O ITEM do catálogo, para o carrinho (101). É o que o site manda de volta ao
            # pedir — o produto e o preço o servidor descobre; nenhum dos dois vem de lá.
            "id": l["id_item"],
            "nome": l["produto"],
            "descricao": l["informacao_adicional"],
            "foto": l["produto_foto"],
            # ⚠️ `float` e não `Decimal`: o JSON não fala decimal, e deixar o
            # FastAPI resolver mandaria string para a tela.
            "preco": float(l["preco"]) if l["preco"] is not None else None,
            # 188: sem os grupos só da casa (o pedido os põe sozinho).
            "adicionais": cv_servico.visiveis(opcoes[l["id_item"]]["adicionais"]),
            "destaque": l["destaque"], "esgotado": l["esgotado"],
            # 🔑 142: nulo = prato comum; lista = o cliente escolhe UMA (o produto que vai).
            "escolhas": None,
            # 🔑 150: a opção escolhida (a embalagem da cesta) não é cobrada — o site esconde
            # o preço dela e a mostra marcada e travada na lista dos itens.
            "nao_cobrar": bool(opcoes[l["id_item"]].get("nao_cobrar")),
        }
        escolhas = opcoes[l["id_item"]]["escolhas"]
        if escolhas is not None:
            # ⚠️ Sem `id_produto`: o cliente manda o id da OPÇÃO, e o servidor acha o produto.
            item["escolhas"] = [{"id": o["id"], "nome": o["nome"], "adicionais": cv_servico.visiveis(o["adicionais"]),
                                 "preco": float(o["preco"]) if o["preco"] is not None else None}
                                for o in escolhas]
            precos = [o["preco"] for o in item["escolhas"] if o["preco"] is not None]
            item["preco"] = min(precos) if precos else None  # "a partir de"
            if item["nao_cobrar"]:
                item["preco"] = None  # sem preço no cartão: o valor sai dos itens escolhidos
        if l["id_subcategoria"] is None:
            cat["itens"].append(item)
            continue
        sub = por_subcategoria.get(l["id_subcategoria"])
        if sub is None:
            sub = {"id": l["id_subcategoria"], "nome": l["subcategoria"],
                   "descricao": l["subcategoria_descricao"],
                   "foto": l["subcategoria_foto"], "itens": []}
            por_subcategoria[l["id_subcategoria"]] = sub
            cat["subcategorias"].append(sub)
        sub["itens"].append(item)

    return {"nome": nome, "categorias": categorias,
            # 🔑 30/10/2026: a abertura (cartão sem seção) e os cartões entre os pratos, sem vídeo.
            "cartoes": catalogo_cartoes.do_site(cur, id_catalogo, idioma),
            # 🔑 Nulo quando o catálogo não aceita pedido: o site só desenha o carrinho se vier.
            "pedidos": pedidos_servico.config_publica(cur, id_unidade, id_catalogo),
            # 🔑 143: o WhatsApp que atende ESTE catálogo (o escolhido nele → o principal da
            # loja → o da empresa) e se o cabeçalho mostra o botão "entre em contato".
            **_contato_do_catalogo(cur, id_unidade, id_catalogo)}


def _contato_do_catalogo(cur, id_unidade: int, id_catalogo: int) -> dict:
    """O WhatsApp do catálogo (143), para o pedido e para o botão do cabeçalho.

    🔑 Pedido do dono (30/10/2026): *"no cardápio, permitir a seleção do número que será
    responsável pela interação … um botão para entrar em contato no cabeçalho do catálogo, que
    direcionará para o contato cadastrado no catálogo"*. `contato` só vem verdadeiro quando há
    número: botão que abre um WhatsApp vazio é pior que botão nenhum.
    """
    from services import whatsapps_da_loja
    numero = whatsapps_da_loja.numero_do_catalogo(cur, id_catalogo, id_unidade)
    cur.execute("SELECT permite_contato FROM catalogos WHERE id = %s", (id_catalogo,))
    r = cur.fetchone()
    return {"whatsapp": numero, "contato": bool(r and r["permite_contato"] and numero)}


@router.get("/{id_unidade}/horarios")
def horarios(
    id_unidade: int,
    dia: date,
    pessoas: int = Query(ge=1, le=50),
    duracao: int | None = None,
    salao: int | None = None,
) -> dict:
    """Os horários que aceitam um grupo neste dia. `duracao`: a opção de tempo que o cliente tocou (210);
    `salao`: o salão preferido (211) — os horários passam a ser só os dele.

    🔑 **É a MESMA regra que a agenda do balcão usa** (`reservas_agenda`), e isso
    é o ponto: uma segunda regra para o público divergiria da primeira, e a
    divergência apareceria como mesa prometida ao cliente e não disponível na
    casa.

    ⚠️ **O cliente não escolhe mesa** — ele vê "19:00 disponível" e a casa decide
    onde sentar. É o que o esboço já dizia, e é o que evita que a escolha do
    cliente trave a operação.

    ⚠️ **Esta rota LÊ e não grava.** Gravar a reserva pela internet é outra
    conversa — precisa identificar a pessoa e conter abuso — e é a próxima fatia.
    """
    with get_cursor() as cur:
        _casa_aberta(cur, id_unidade)
        # 🔑 `origem="SITE"`: só os salões que aceitam reserva pelo site (109).
        r = agenda.disponibilidade(cur, id_unidade, dia, pessoas, origem="SITE", id_duracao=duracao,
                                   id_salao=salao)
        livres = [h["hora"] for h in (r.get("horarios") or []) if h["livre"]]
        motivo = r.get("motivo")

        # 🔑 **Só o que ainda dá tempo de marcar** (pedido do dono, 23/09/2026):
        # hoje, antes de abrir, o dia inteiro vale; às 10:00 com 2h de
        # antecedência, só das 12:00 em diante. É o MESMO limite que
        # `agenda.criar` confere ao gravar — oferecer o que a gravação recusa
        # era o "toco no horário e nada acontece".
        cur.execute(
            "SELECT antecedencia_min_horas FROM reserva_config WHERE id_unidade = %s",
            (id_unidade,),
        )
        cfg = cur.fetchone()
        horas = int(cfg["antecedencia_min_horas"]) if cfg else 0
        agora = agora_da_casa().replace(tzinfo=None)
        limite = agenda.limite_do_site(agora, horas)
        cedo = [h for h in livres
                if datetime.combine(dia, time.fromisoformat(h)) < limite]
        if cedo:
            livres = [h for h in livres if h not in cedo]
            if not livres:
                # ⚠️ **A frase diz POR QUE a lista ficou vazia.** "Nenhum horário
                # livre" num dia de casa vazia faria o cliente achar que lotou.
                motivo = ("Esse dia já passou." if dia < agora.date() else
                          ("Os horários de hoje já passaram" if dia == agora.date()
                           else "Ainda não dá para marcar esse dia pelo site")
                          + (f" (reserva pelo site com {horas}h de antecedência)"
                             if horas else "")
                          + ". Escolha outro dia ou fale com a casa.")

        # ⚠️ **Só o que o cliente precisa, e nada de operação.** A resposta de
        # dentro traz `mesas_livres` por horário — quantas mesas a casa ainda
        # tem —, e isso é informação de negócio: o público não precisa saber se
        # o salão está cheio ou vazio para escolher as 19h.
        return {
            "dia": dia.isoformat(),
            "pessoas": pessoas,
            "abre": r.get("abre"),
            "fecha": r.get("fecha"),
            # 🔑 Só os LIVRES, já em texto. Mandar os ocupados junto faria a tela
            # ter de filtrar — e uma tela que filtra é uma tela que pode errar o
            # filtro e oferecer o que não há.
            "horarios": livres,
            # ⚠️ **O teto do site é do CADASTRO**, e o maior grupo é do SALÃO:
            # teto maior que a maior junta é uma promessa que a casa não cumpre,
            # e o site precisa dos dois para não oferecer mesa para 12 quando a
            # maior junta senta 8.
            "teto": min(int(r.get("teto_online") or 0) or 99,
                        int(r.get("maior_grupo") or 0) or 99),
            "motivo": motivo,
            # 🔑 O motivo do dia especial (089), para o cliente saber por que a
            # segunda está aberta — "Feriado: abrimos em horário de sábado".
            "aviso": r.get("aviso"),
            # 🔑 (211) A preferência de salão: só os que ainda têm horário marcável para o grupo neste dia
            # ("quando lotado em reservas, não lista"), com a observação. ⚠️ O mesmo corte de antecedência dos
            # horários: salão que só tem horário cedo demais está lotado para quem marca agora.
            "saloes": [{"id": s["id"], "nome": s["nome"], "observacao": s["observacao"]}
                       for s in (r.get("saloes") or [])
                       if any(datetime.combine(dia, time.fromisoformat(h)) >= limite
                              for h in s["horarios_livres"])],
        }


# ---------------------------------------------------------------------------
# A reserva pelo site — o único lugar em que a INTERNET grava neste sistema.
# ---------------------------------------------------------------------------
#
# 🔑 **Pedido do dono (21/09/2026):** *"para a realização de reserva, precisamos
# de um cadastro simples do usuário. Clica em Reserve sua Mesa, abre uma tela com
# o número do telefone; caso não tenha cadastrada, realiza o cadastro com Nome,
# telefone, gênero e cidade."*
#
# ⚠️ **Gravar muda o problema.** Tudo acima nesta arquivo só mostra o que a casa
# já publicou; aqui nasce registro, e a pergunta deixa de ser "o que pode sair" e
# passa a ser também "quanto pode entrar". O limite mora em
# `services/reserva_clientes.py`, e é por telefone E por origem: são dois ataques
# diferentes.


def _de_onde_veio(pedido: Request) -> str | None:
    """O endereço de quem chamou, para CONTAR — nunca para guardar.

    ⚠️ Vem de `seguranca.ip_do_cliente`: o cabeçalho que a DigitalOcean preenche, nunca o
    `X-Forwarded-For` que o visitante pode escrever (era o furo do limite, 29/09/2026).
    """
    return ip_do_cliente(pedido)


def _reserva_online(cur, id_unidade: int) -> dict:
    """A configuração da reserva do site, se a casa a estiver aceitando.

    🔑 **`aceita_online` existia desde a migração 068 e não fazia nada** — o
    terreno estava preparado e a porta, fechada. É aqui que ela abre.
    ⚠️ **409 com a frase, não 404**: a casa existe e o site dela está no ar; o
    que não está ligado é marcar sozinho. O site cai no WhatsApp, que continua
    funcionando.
    """
    cur.execute(
        """SELECT aceita_online, confirmacao, cadastro_completo, teto_online,
                  antecedencia_min_horas, antecedencia_max_dias
             FROM reserva_config WHERE id_unidade = %s""",
        (id_unidade,),
    )
    cfg = cur.fetchone()
    if not cfg or not cfg["aceita_online"]:
        raise HTTPException(
            status_code=409,
            detail="Esta casa ainda não marca reserva pelo site. Fale com a gente.",
        )
    return dict(cfg)


@router.get("/{id_unidade}/reserva")
def reserva_ligada(id_unidade: int) -> dict:
    """O site pergunta ANTES de mostrar o botão: dá para marcar por aqui?

    🔑 **Sem isto a tela mentiria por um clique inteiro.** O cliente escolheria
    dia, pessoas e horário para só então descobrir que a casa não aceita reserva
    online — e a saída dele seria fechar o site, não pegar o WhatsApp.
    ⚠️ **Não é 409 aqui.** Esta rota RESPONDE a pergunta; recusar seria obrigar o
    site a tratar um erro para saber de um estado normal.
    """
    with get_cursor() as cur:
        _casa_aberta(cur, id_unidade)
        cur.execute(
            """SELECT aceita_online, cadastro_completo, confirmacao, teto_online
                 FROM reserva_config WHERE id_unidade = %s""",
            (id_unidade,),
        )
        cfg = cur.fetchone()
        if not cfg:
            return {"aceita": False}
        return {
            "aceita": bool(cfg["aceita_online"]),
            # 🔑 O site pergunta gênero e cidade só se a casa quiser.
            "cadastro_completo": bool(cfg["cadastro_completo"]),
            # ⚠️ O cliente precisa saber ANTES se a reserva ainda vai ser
            # confirmada por alguém — senão ele sai achando que tem mesa.
            "confirma_na_hora": cfg["confirmacao"] == "AUTOMATICA",
            "teto": int(cfg["teto_online"]),
            # 🔑 (210) "Quanto tempo vocês vão ficar": as opções da casa, com a padrão marcada. Vazio = sem pergunta.
            "duracoes": [{"id": d["id"], "nome": d["nome"], "descricao": d["descricao"],
                          "minutos": d["minutos"], "padrao": d["padrao"]}
                         for d in agenda.duracoes(cur, id_unidade)],
        }


@router.post("/{id_unidade}/reserva/telefone")
def procurar_cadastro(id_unidade: int, corpo: TelefoneDoSite, pedido: Request) -> dict:
    """Já existe cadastro neste telefone? Sem dizer de quem é.

    🔑 **Decisão do dono (21/09/2026)**: a tela CONFIRMA o nome, não o revela.
    ⚠️ **Sem isso o site seria uma consulta aberta de telefone→nome** — não há
    login nenhum na frente, e bastaria digitar números em sequência para colher o
    dono de cada um. A dica (`M••• S•••`) chega para a pessoa reconhecer o
    próprio cadastro e não chega para descobrir o alheio.
    ⚠️ **Conta como tentativa.** Esta rota não grava nada, mas é por ela que uma
    varredura passaria — limitar só a que grava deixaria a porta de leitura
    aberta justamente para o uso que se quer conter.
    """
    with get_cursor() as cur:
        _casa_aberta(cur, id_unidade)
        _reserva_online(cur, id_unidade)
        clientes.marcar_tentativa(cur, id_unidade, _de_onde_veio(pedido))
        telefone = clientes.telefone_valido(corpo.telefone)
        return clientes.procurar(cur, id_unidade, telefone)


@router.post("/{id_unidade}/reserva", status_code=201)
def marcar_reserva(id_unidade: int, corpo: ReservaDoSite, pedido: Request) -> dict:
    """Cadastra quem é (se for novo) e marca a mesa — na MESMA transação.

    🔑 **A regra que decide a mesa é a MESMA do balcão** (`reservas_agenda.criar`,
    com `pg_advisory_xact_lock` por loja e dia). Uma segunda regra para o público
    divergiria, e a divergência apareceria como mesa prometida ao cliente e
    indisponível na casa.
    ⚠️ **Nada de `id_pessoa` aqui**: aquela coluna aponta para `fornecedores`, que
    é o cadastro do balcão. Quem vem do site mora em `reserva_clientes` e entra
    por `id_cliente`.
    """
    with get_cursor() as cur:
        _casa_aberta(cur, id_unidade)
        cfg = _reserva_online(cur, id_unidade)
        clientes.marcar_tentativa(cur, id_unidade, _de_onde_veio(pedido))

        cliente = clientes.resolver(cur, id_unidade, corpo, bool(cfg["cadastro_completo"]))

        # 🔑 **O status sai da configuração da casa**, como `status_inicial` já
        # decidia: AUTOMATICA nasce confirmada, MANUAL nasce pendente esperando
        # alguém olhar. É a diferença entre a casa prometer a mesa e a casa
        # prometer uma resposta.
        pedido_de_reserva = ReservaCreate(
            data=corpo.data, hora=corpo.hora, pessoas=corpo.pessoas,
            nome=cliente["nome"], telefone=cliente["telefone"],
            origem="SITE", observacao_cliente=corpo.observacao_cliente,
            objetivo=(corpo.objetivo or "").strip() or None,
            confirmacao_da_loja=cfg["confirmacao"], id_duracao=corpo.id_duracao, id_salao=corpo.id_salao,
        )
        feita = agenda.criar(cur, id_unidade, pedido_de_reserva, None)
        cur.execute("UPDATE reservas SET id_cliente = %s WHERE id = %s",
                    (cliente["id"], feita["id"]))
        # 🔑 WhatsApp (099): recebida (aguardando a casa) ou confirmada, e o lembrete.
        whatsapp.reserva_mudou(cur, id_unidade, feita["id"])
        # 164: e a equipe, com Confirmar / Recusar — só a que espera a casa (PENDENTE).
        assistente_equipe.reserva_nova(cur, id_unidade, feita["id"])
        # 184: e o WhatsApp da LOJA, se ela marcou "reserva nova" em Notificações da loja.
        notificacoes_loja.avisar(
            cur, id_unidade, "reserva_nova",
            [notificacoes_loja.loja(cur, id_unidade), cliente["nome"], f"{corpo.data:%d/%m}", f"{corpo.hora:%H:%M}",
             corpo.pessoas], str(feita["id"]))

        return {
            "status": feita["status"],
            # ⚠️ **A tela não pode dizer "reservado" quando a casa ainda vai
            # olhar.** É a mesma regra que impediu o site de prometer o que não
            # fazia; agora ele faz, e continua não podendo prometer demais.
            "confirmada": feita["status"] == "CONFIRMADA",
            # ⚠️ Só o primeiro nome, como nas outras portas do site: desde 24/09
            # basta o telefone, e o nome inteiro aqui vazaria quem é o dono dele.
            "nome": clientes._primeiro_nome_exibido(cliente["nome"]),
            "cadastro_novo": cliente["novo"],
            "data": corpo.data.isoformat(),
            "hora": corpo.hora.strftime("%H:%M"),
            "pessoas": corpo.pessoas,
            "duracao": feita.get("duracao"),
            # 1.5.03: a ocasião, para o comprovante do app. ⚠️ O código da reserva (R-123) NÃO vai: é id interno, e
            # a regra deste arquivo é não devolver nenhum (smoke_reserva_site confere).
            "objetivo": (corpo.objetivo or "").strip() or None,
        }


# 🔑 **"As reservas desta pessoa", escrito UMA vez**: a lista e o cancelamento
# precisam concordar sobre o que é dela — se divergissem, o site mostraria uma
# reserva que o botão de cancelar não acha.
_DO_CLIENTE = """id_unidade = %s
                  AND (id_cliente = %s
                       OR regexp_replace(coalesce(telefone, ''), '[^0-9]', '', 'g') = %s)
                  AND status IN ('PENDENTE', 'CONFIRMADA')
                  AND data >= current_date"""


@router.post("/{id_unidade}/reserva/minhas")
def minhas_reservas(id_unidade: int, corpo: ClienteDoSite, pedido: Request) -> dict:
    """As reservas em aberto de quem se identificou — o "Suas reservas".

    🔑 **Pedido do dono (23/09/2026):** *"podemos ter uma área dentro de Reserve
    sua mesa para Suas Reservas."*
    ⚠️ **Desde 24/09/2026 basta o TELEFONE** (pedido do dono: *"não solicitar a
    confirmação do nome, somente com o telefone já confirmamos os dados"*). A
    consequência, aceita pelo dono: quem souber o telefone de alguém vê as
    reservas em aberto dele. O limite por origem é o que resta de contenção.
    ⚠️ **Telefone sem cadastro devolve lista vazia, não 404** — pelo mesmo
    motivo de `procurar`: o código de status não pode dizer quem existe.
    """
    with get_cursor() as cur:
        _casa_aberta(cur, id_unidade)
        _reserva_online(cur, id_unidade)
        clientes.marcar_tentativa(cur, id_unidade, _de_onde_veio(pedido))
        telefone = clientes.telefone_valido(corpo.telefone)
        cliente = clientes.conferir(cur, id_unidade, telefone, corpo.nome)
        if not cliente:
            return {"reservas": []}
        # 🔑 **As do balcão entram também**: quem ligou e deu o mesmo telefone
        # é a mesma pessoa, e "Suas reservas" sem a que ela marcou por telefone
        # a faria marcar de novo. O balcão grava o número com máscara; a
        # comparação é pelos dígitos.
        _COLUNAS = """r.data, r.hora, r.pessoas, r.status, r.observacao_cliente, r.objetivo, r.duracao,
                      r.id_salao_preferido, s.nome AS salao"""
        cur.execute(
            f"""SELECT {_COLUNAS}
                  FROM reservas r LEFT JOIN saloes s ON s.id = r.id_salao_preferido
                 WHERE {_DO_CLIENTE.replace('id_unidade', 'r.id_unidade')}
                 ORDER BY r.data, r.hora""",
            (id_unidade, cliente["id"], telefone),
        )
        abertas = cur.fetchall()
        # 🔑 1.5.06 (17/12/2026, protótipo aprovado): a aba "Anteriores", com "Reservar de novo, do mesmo jeito".
        # Só as que ACONTECERAM (chegou/encerrada): a cancelada e o não comparecimento não são lembrança que o
        # cliente queira repetir — e o "não veio" exposto no app seria constrangedor.
        cur.execute(
            f"""SELECT {_COLUNAS}
                  FROM reservas r LEFT JOIN saloes s ON s.id = r.id_salao_preferido
                 WHERE r.id_unidade = %s
                   AND (r.id_cliente = %s
                        OR regexp_replace(coalesce(r.telefone, ''), '[^0-9]', '', 'g') = %s)
                   AND r.status IN ('CHEGOU', 'ENCERRADA')
                 ORDER BY r.data DESC, r.hora DESC
                 LIMIT 10""",
            (id_unidade, cliente["id"], telefone),
        )
        anteriores = cur.fetchall()

        def _linha(r: dict) -> dict:
            return {
                "data": r["data"].isoformat(),
                "hora": r["hora"].strftime("%H:%M"),
                "pessoas": r["pessoas"],
                "confirmada": r["status"] == "CONFIRMADA",
                "observacao": r["observacao_cliente"],
                "objetivo": r["objetivo"],
                "duracao": r["duracao"],
                # O salão que a pessoa ESCOLHEU (211) — não a mesa.
                "salao": r["salao"],
                "id_salao": r["id_salao_preferido"],
            }
        # ⚠️ **Nada de id nem de mesa**, como no resto deste arquivo.
        return {"reservas": [_linha(r) for r in abertas], "anteriores": [_linha(r) for r in anteriores]}


@router.post("/{id_unidade}/reserva/cancelar")
def cancelar_reserva(id_unidade: int, corpo: CancelamentoDoSite, pedido: Request) -> dict:
    """O cliente cancela uma das próprias reservas, em "Suas reservas".

    🔑 **O mesmo caminho do balcão** (`agenda.mudar_status` → `CANCELADA`): a
    linha não se apaga, a mesa se solta, e a agenda mostra a reserva riscada.
    ⚠️ **Desde 24/09/2026 basta o TELEFONE**, como na lista (pedido do dono). A
    consequência, dita ao dono: quem souber o telefone de alguém pode cancelar a
    mesa dele. O limite por origem é o que resta de contenção.
    ⚠️ **Reserva cujo horário já passou não se cancela pelo site.** Nesse ponto
    a pessoa ou veio ou não veio — `NAO_COMPARECEU` é a casa quem marca.
    """
    with get_cursor() as cur:
        _casa_aberta(cur, id_unidade)
        _reserva_online(cur, id_unidade)
        clientes.marcar_tentativa(cur, id_unidade, _de_onde_veio(pedido))
        telefone = clientes.telefone_valido(corpo.telefone)
        cliente = clientes.conferir(cur, id_unidade, telefone, corpo.nome)
        # ⚠️ Sem cadastro, a mesma resposta de "não achei": o código de status
        # não pode dizer se o telefone existe.
        achada = None
        if cliente:
            cur.execute(
                f"""SELECT id FROM reservas
                     WHERE {_DO_CLIENTE} AND data = %s AND hora = %s
                     ORDER BY id LIMIT 1 FOR UPDATE""",
                (id_unidade, cliente["id"], telefone, corpo.data, corpo.hora),
            )
            achada = cur.fetchone()
        if not achada:
            raise HTTPException(status_code=404, detail="Reserva não encontrada.")
        if datetime.combine(corpo.data, corpo.hora) <= agora_da_casa().replace(tzinfo=None):
            raise HTTPException(
                status_code=409,
                detail="O horário desta reserva já passou. Fale com a casa.",
            )
        agenda.mudar_status(cur, id_unidade, achada["id"], "CANCELADA")
        # Cancelou o CLIENTE: o lembrete sai da fila, sem o aviso "a casa cancelou".
        whatsapp.reserva_mudou(cur, id_unidade, achada["id"], pela_casa=False)
        # 🔑 A recepção precisa saber que foi o CLIENTE, e não alguém da casa,
        # quem cancelou — é a diferença entre um recado e um engano.
        cur.execute(
            """UPDATE reservas
                  SET observacao_interna = concat_ws(' · ', nullif(observacao_interna, ''),
                                                     'Cancelada pelo cliente no site')
                WHERE id = %s""",
            (achada["id"],),
        )
        return {"cancelada": True}


# ---------------------------------------------------------------------------
# Quem é a pessoa, sem reserva junto — a porta do catálogo que exige cadastro
# ---------------------------------------------------------------------------
#
# 🔑 **Pedido do dono (24/09/2026):** *"adicionar a validação do cliente ao
# acessar o catálogo, colocar no cadastro do catálogo se exige cadastro."*
# ⚠️ **Não passam por `_reserva_online`**: a casa pode publicar cardápio que exige
# cadastro sem marcar mesa pelo site. As batidas contam no mesmo limite por
# origem das rotas de reserva — é a mesma porta de consulta de telefone.


def _cadastro_completo(cur, id_unidade: int) -> bool:
    cur.execute("SELECT cadastro_completo FROM reserva_config WHERE id_unidade = %s",
                (id_unidade,))
    cfg = cur.fetchone()
    return bool(cfg and cfg["cadastro_completo"])


@router.post("/{id_unidade}/cliente/telefone")
def cliente_por_telefone(id_unidade: int, corpo: TelefoneDoSite, pedido: Request) -> dict:
    """Já existe cadastro neste telefone? Confirma, não revela — como na reserva.

    Devolve também se a casa pede cadastro completo, para o site saber o que
    perguntar a quem é novo sem depender da configuração de reserva online.
    """
    with get_cursor() as cur:
        _casa_aberta(cur, id_unidade)
        clientes.marcar_tentativa(cur, id_unidade, _de_onde_veio(pedido))
        telefone = clientes.telefone_valido(corpo.telefone)
        return {**clientes.procurar(cur, id_unidade, telefone),
                "cadastro_completo": _cadastro_completo(cur, id_unidade)}


@router.post("/{id_unidade}/cliente")
def identificar_cliente(id_unidade: int, corpo: IdentificacaoDoSite,
                        pedido: Request) -> dict:
    """Confere quem já tem cadastro, ou cadastra quem é novo.

    ⚠️ **A mesma regra da reserva** (`clientes.identificar`): primeiro nome que
    não confere é 409, e o que o cadastro novo exige sai da configuração da loja.
    """
    with get_cursor() as cur:
        _casa_aberta(cur, id_unidade)
        clientes.marcar_tentativa(cur, id_unidade, _de_onde_veio(pedido))
        cliente = clientes.identificar(cur, id_unidade, corpo,
                                       _cadastro_completo(cur, id_unidade))
        # ⚠️ Só o PRIMEIRO nome: desde 24/09 basta o telefone para chegar aqui, e o
        # nome inteiro completaria a consulta telefone→pessoa.
        return {"nome": clientes._primeiro_nome_exibido(cliente["nome"]),
                "cadastro_novo": cliente["novo"]}


@router.post("/{id_unidade}/cliente/perfil")
def perfil_do_cliente(id_unidade: int, corpo: TelefoneDoSite, pedido: Request) -> dict:
    """🔑 (15/12/2026) "Meus dados" do app: o primeiro nome, se o nome já está completo, se há data de nascimento e
    os endereços guardados (número escondido). ⚠️ Nunca o nome inteiro nem a data: o telefone sozinho chega aqui."""
    from services import entrega
    with get_cursor() as cur:
        _casa_aberta(cur, id_unidade)
        clientes.marcar_tentativa(cur, id_unidade, _de_onde_veio(pedido))
        cliente = clientes.conferir(cur, id_unidade, clientes.telefone_valido(corpo.telefone))
        if not cliente:
            raise HTTPException(status_code=404, detail="Cadastro não encontrado. Identifique-se de novo.")
        return {**clientes.perfil_do_site(cur, cliente), "enderecos": entrega.meus_enderecos(cur, cliente["id"])}


@router.post("/{id_unidade}/cliente/perfil/salvar")
def salvar_perfil_do_cliente(id_unidade: int, corpo: PerfilDoSite, pedido: Request) -> dict:
    """Completa o nome (mesmo primeiro nome) e grava a data de nascimento — ver `clientes.ajustar_pelo_site`."""
    with get_cursor() as cur:
        _casa_aberta(cur, id_unidade)
        clientes.marcar_tentativa(cur, id_unidade, _de_onde_veio(pedido))
        cliente = clientes.conferir(cur, id_unidade, clientes.telefone_valido(corpo.telefone))
        if not cliente:
            raise HTTPException(status_code=404, detail="Cadastro não encontrado. Identifique-se de novo.")
        return clientes.ajustar_pelo_site(cur, id_unidade, cliente, corpo.nome, corpo.nascimento)


@router.post("/{id_unidade}/catalogos/{id_catalogo}/abrir")
def abrir_catalogo(id_unidade: int, id_catalogo: int, corpo: ClienteDoSite,
                   pedido: Request, idioma: str | None = _IDIOMA) -> dict:
    """O conteúdo de um catálogo, para quem se identificou.

    🔑 **É por aqui que o catálogo que exige cadastro se abre**: o PDF devolve o
    endereço do arquivo; o montado por produtos, o cardápio inteiro.
    ⚠️ **Telefone sem cadastro é 403 dizendo o que fazer**, não 404: o catálogo
    existe e está no ar — o que falta é a pessoa se cadastrar.
    """
    with get_cursor() as cur:
        _casa_aberta(cur, id_unidade)
        clientes.marcar_tentativa(cur, id_unidade, _de_onde_veio(pedido))
        telefone = clientes.telefone_valido(corpo.telefone)
        capa = _no_ar(cur, id_unidade, id_catalogo)
        if not capa:
            raise HTTPException(status_code=404, detail="Cardápio não encontrado.")
        if not clientes.conferir(cur, id_unidade, telefone, corpo.nome):
            raise HTTPException(status_code=403,
                                detail="Faça seu cadastro para abrir este cardápio.")
        if capa["origem"] == ORIGEM_PRODUTOS:
            return {"origem": ORIGEM_PRODUTOS,
                    "cardapio": _montar_cardapio(cur, id_unidade, id_catalogo,
                                                 traducao.escolher(capa["nome"], capa["nome_en"],
                                                                   capa["nome_de"], idioma),
                                                 idioma)}
        if not capa["arquivo_url"]:
            raise HTTPException(status_code=404, detail="Cardápio não encontrado.")
        return {"origem": capa["origem"], "arquivo_url": capa["arquivo_url"]}


@router.post("/{id_unidade}/wifi")
def wifi_da_casa(id_unidade: int, corpo: ClienteDoSite, pedido: Request) -> dict:
    """A rede e a senha do Wi-Fi de clientes, para quem tem cadastro (04/12/2026, pedido do dono: "aparecer mais
    embaixo a wifi e senha quando tiver cadastrado").

    ⚠️ A senha NÃO vai na resposta pública da casa (qualquer visitante a leria): sai por aqui, com o telefone
    conferido — a mesma porta do catálogo que exige cadastro, com o mesmo limite de tentativas.
    """
    with get_cursor() as cur:
        _casa_aberta(cur, id_unidade)
        clientes.marcar_tentativa(cur, id_unidade, _de_onde_veio(pedido))
        telefone = clientes.telefone_valido(corpo.telefone)
        if not clientes.conferir(cur, id_unidade, telefone, corpo.nome):
            raise HTTPException(status_code=403, detail="Faça seu cadastro para ver o Wi-Fi.")
        cur.execute("SELECT nullif(btrim(wifi_rede), '') AS rede, wifi_senha FROM unidades WHERE id = %s",
                    (id_unidade,))
        r = cur.fetchone() or {}
        if not r.get("rede"):
            raise HTTPException(status_code=404, detail="Esta casa não informou o Wi-Fi.")
        return {"rede": r["rede"], "senha": r.get("wifi_senha") or ""}


# ---------------------------------------------------------------------------
# Pedidos pelo catálogo (migração 101)
# ---------------------------------------------------------------------------
#
# 🔑 **Pedido do dono (28/09/2026):** *"o cliente poder realizar pedidos diretamente na tela de
# catálogo … um carrinho de compras para enviar pedidos ao sistema."*
# ⚠️ **Nenhum preço vem do site**: o servidor recalcula tudo pelo item do catálogo. E o cliente
# precisa ter cadastro — o mesmo telefone da reserva e do catálogo que exige cadastro.


def _cliente_do_pedido(cur, id_unidade: int, telefone: str, nome: str | None,
                       pedido: Request) -> dict:
    clientes.marcar_tentativa(cur, id_unidade, _de_onde_veio(pedido))
    fone = clientes.telefone_valido(telefone)
    cliente = clientes.conferir(cur, id_unidade, fone, nome)
    if not cliente:
        raise HTTPException(status_code=403, detail="Faça seu cadastro para enviar o pedido.")
    cur.execute("SELECT id, nome, telefone FROM reserva_clientes WHERE id = %s", (cliente["id"],))
    return dict(cur.fetchone())


@router.post("/{id_unidade}/catalogos/{id_catalogo}/pedido", status_code=201)
def enviar_pedido(id_unidade: int, id_catalogo: int, corpo: PedidoDoSite,
                  pedido: Request) -> dict:
    """Grava o carrinho. ⚠️ Toque duplo devolve o MESMO pedido (a chave do carrinho)."""
    with get_cursor() as cur:
        _casa_aberta(cur, id_unidade)
        capa = _no_ar(cur, id_unidade, id_catalogo)
        if not capa or capa["origem"] != ORIGEM_PRODUTOS:
            raise HTTPException(status_code=404, detail="Cardápio não encontrado.")
        cliente = _cliente_do_pedido(cur, id_unidade, corpo.telefone, corpo.nome, pedido)
        return pedidos_servico.enviar(cur, id_unidade, id_catalogo, cliente, corpo.model_dump())


@router.post("/{id_unidade}/pedidos/meus")
def meus_pedidos(id_unidade: int, corpo: PedidoDoCliente, pedido: Request) -> dict:
    """Os pedidos de quem se identificou. Telefone sem cadastro: lista vazia, não 404."""
    with get_cursor() as cur:
        _casa_aberta(cur, id_unidade)
        clientes.marcar_tentativa(cur, id_unidade, _de_onde_veio(pedido))
        fone = clientes.telefone_valido(corpo.telefone)
        cliente = clientes.conferir(cur, id_unidade, fone, corpo.nome)
        if not cliente:
            return {"pedidos": []}
        return {"pedidos": pedidos_servico.meus(cur, id_unidade, cliente["id"])}


@router.post("/{id_unidade}/pedidos/{numero}/cancelar")
def cancelar_pedido(id_unidade: int, numero: int, corpo: PedidoDoCliente,
                    pedido: Request) -> dict:
    """O cliente cancela — só enquanto a casa não confirmou."""
    with get_cursor() as cur:
        _casa_aberta(cur, id_unidade)
        cliente = _cliente_do_pedido(cur, id_unidade, corpo.telefone, corpo.nome, pedido)
        return pedidos_servico.cancelar_pelo_cliente(cur, id_unidade, cliente["id"], numero)


# ---- 197/198: cidades e bairros oficiais, o CEP e os endereços do cliente (07/12/2026, pedido do dono).

@router.get("/cidades")
def cidades_da_lista(busca: str = Query("", max_length=60)) -> list[dict]:
    """A busca fixa de cidades (IBGE) — o cadastro do app escolhe daqui em vez de digitar livre."""
    from services import entrega
    with get_cursor() as cur:
        return entrega.buscar_cidades(cur, busca)


@router.get("/cidades/{id_cidade}/bairros")
def bairros_da_lista(id_cidade: int) -> list[dict]:
    """Os bairros de uma cidade: os oficiais do Censo 2022 e os que a casa ou os CEPs acrescentaram."""
    from services import entrega
    with get_cursor() as cur:
        return [{"id": b["id"], "nome": b["nome"]} for b in entrega.bairros_da_cidade(cur, id_cidade)]


@router.post("/{id_unidade}/cep")
def consultar_cep(id_unidade: int, corpo: ConsultaDeCep, pedido: Request) -> dict:
    """O endereço de um CEP (ViaCEP), já com a cidade e o bairro da lista. ⚠️ Só o CEP sai do servidor."""
    from services import entrega
    with get_cursor() as cur:
        _casa_aberta(cur, id_unidade)
        return entrega.consultar_cep(cur, corpo.cep, _de_onde_veio(pedido))


@router.post("/{id_unidade}/enderecos/meus")
def meus_enderecos(id_unidade: int, corpo: PedidoDoCliente, pedido: Request) -> dict:
    """Os endereços guardados de quem se identificou — com o número ESCONDIDO (o telefone sozinho abre a lista)."""
    from services import entrega
    with get_cursor() as cur:
        _casa_aberta(cur, id_unidade)
        clientes.marcar_tentativa(cur, id_unidade, _de_onde_veio(pedido))
        fone = clientes.telefone_valido(corpo.telefone)
        cliente = clientes.conferir(cur, id_unidade, fone, corpo.nome)
        return {"enderecos": entrega.meus_enderecos(cur, cliente["id"]) if cliente else []}


@router.post("/{id_unidade}/enderecos", status_code=201)
def guardar_endereco(id_unidade: int, corpo: EnderecoNovoDoCliente, pedido: Request) -> dict:
    """Guarda um endereço na lista do cliente. Com CEP, rua/bairro/cidade são os da consulta (travados)."""
    from services import entrega
    with get_cursor() as cur:
        _casa_aberta(cur, id_unidade)
        cliente = _cliente_do_pedido(cur, id_unidade, corpo.telefone, corpo.nome, pedido)
        e = entrega.montar_endereco(cur, corpo.endereco.model_dump(), _de_onde_veio(pedido))
        id_e = entrega.guardar_endereco(cur, cliente["id"], e)
        return {"endereco": entrega.meus_enderecos(cur, cliente["id"])[0] | {"id": id_e},
                "enderecos": entrega.meus_enderecos(cur, cliente["id"])}


@router.post("/{id_unidade}/enderecos/{id_endereco}/remover")
def remover_endereco(id_unidade: int, id_endereco: int, corpo: PedidoDoCliente, pedido: Request) -> dict:
    from services import entrega
    with get_cursor() as cur:
        _casa_aberta(cur, id_unidade)
        cliente = _cliente_do_pedido(cur, id_unidade, corpo.telefone, corpo.nome, pedido)
        entrega.remover_endereco(cur, cliente["id"], id_endereco)
        return {"enderecos": entrega.meus_enderecos(cur, cliente["id"])}


# ---- 188: o Pix pelo app (05/12/2026, dono: "fazer algo como o vale") — pelo TOKEN do pedido, como o vale.

@router.get("/{id_unidade}/pedidos/pix/{token}")
def acompanhar_pedido_pix(id_unidade: int, token: str, resposta: Response) -> dict:
    """O pedido com Pix: situação, o Pix (enquanto espera) e se o comprovante já foi."""
    with get_cursor() as cur:
        _casa_aberta(cur, id_unidade)
        p = pedidos_servico.por_token(cur, id_unidade, token)
        resposta.headers["Cache-Control"] = "no-store"
        return pedidos_servico.publico(cur, p["id"])


@router.get("/{id_unidade}/pedidos/pix/{token}/pix.png")
def qr_do_pix_do_pedido(id_unidade: int, token: str) -> Response:
    """O QR do Pix com o valor do pedido, para pagar com a câmera do app do banco."""
    from services import fidelidade_qr
    with get_cursor() as cur:
        _casa_aberta(cur, id_unidade)
        codigo = pedidos_servico.copia_e_cola(cur, pedidos_servico.por_token(cur, id_unidade, token))
    return Response(fidelidade_qr.png(codigo, 480), media_type="image/png", headers={"Cache-Control": "no-store"})


@router.post("/{id_unidade}/pedidos/pix/{token}/comprovante")
async def comprovante_do_pedido(id_unidade: int, token: str, pedido: Request,
                                arquivo: UploadFile = File(...)) -> dict:
    """O comprovante do Pix (foto ou PDF). Pode trocar enquanto a casa não confirmou.

    ⚠️ Lido ANTES da transação (ler o corpo demora); guardado com nome PRIVADO (`arquivos.PRIVADOS`): a rota pública
    `/arquivos` não o entrega — a casa o vê por `/pedidos/{id}/comprovante`, com login.
    """
    import arquivos
    import auditoria
    if (arquivo.content_type or "") == arquivos.PDF_TIPO:
        conteudo, tipo, extensao = await arquivos.ler_pdf(arquivo)
    else:
        conteudo, tipo, extensao = await arquivos.ler_enviada(arquivo, 8 * 1024 * 1024)
    with get_cursor() as cur:
        _casa_aberta(cur, id_unidade)
        clientes.marcar_tentativa(cur, id_unidade, _de_onde_veio(pedido))
        p = pedidos_servico.por_token(cur, id_unidade, token, travar=True)
        url = arquivos.gravar(cur, conteudo, tipo, extensao, arquivos.PRIVADOS[0].rstrip("-"))
        velho = pedidos_servico.guardar_comprovante(cur, p, url)
        if velho:
            arquivos.remover(velho, cur)
        auditoria.registrar(cur, None, "pedido", p["id"], "comprovante_pelo_site",
                            depois={"tipo": tipo, "trocou": bool(velho)}, id_unidade=id_unidade)
        return pedidos_servico.publico(cur, p["id"])



# ---------------------------------------------------------------- 192: métricas do app

@router.post("/{id_unidade}/app-eventos", status_code=204)
async def eventos_do_app(id_unidade: int, pedido: Request) -> Response:
    """O lote de eventos do site (a aba Métricas do App, pedido do dono de 06/12/2026).

    ⚠️ **`text/plain`, de propósito**, como os eventos do Cardápio Vivo: é o tipo que o navegador
    manda entre origens (site em app.*, API em sistema.*) sem preflight, e com `keepalive` o lote
    chega mesmo com a aba fechando. O JSON é lido à mão e validado pelo modelo.
    """
    from pydantic import ValidationError
    from models.reservas import LoteDoApp
    from services import app_metricas
    corpo = await pedido.body()
    if len(corpo) > 32 * 1024:
        raise HTTPException(status_code=413, detail="Lote grande demais.")
    try:
        lote = LoteDoApp.model_validate_json(corpo)
    except ValidationError:
        raise HTTPException(status_code=422, detail="Lote inválido.")
    with get_cursor() as cur:
        app_metricas.registrar(cur, id_unidade, lote.model_dump(), _de_onde_veio(pedido),
                               pedido.headers.get("user-agent"))
    return Response(status_code=204)
