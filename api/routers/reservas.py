"""Reservas — o módulo que a casa liga uma loja de cada vez.

A porta de entrada de tudo é `parametros.reservas_ligado`. Enquanto ele estiver
desligado nesta loja, o menu não mostra o módulo, a tela não abre e **estas
rotas recusam** — as três coisas, e não só a primeira.

⚠️ **A trava do servidor não é redundância da do menu.** Esconder o item do menu
é conforto; o que impede uma loja sem o módulo de ganhar configuração de reserva
é a recusa aqui. É a regra da casa desde sempre: nada de checagem só na tela.

Construído até aqui: a **configuração** (janela de funcionamento e permanência),
o **salão** (salões, mesas e a junta entre vizinhas), a **regra de
disponibilidade** — que consome as duas e mora em `services/reservas_agenda.py`,
num lugar só — e a **reserva** pelo balcão, com o ciclo de status, o remarcar e
os bloqueios do dia. Falta a reserva pelo site do cliente; o estudo está em
`docs/reservas-esboco.md`.
"""

from datetime import date

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile

import arquivos
import auditoria
from database import get_cursor
from paginacao import pagina
from models.reservas import (
    AppDeReservas, BloqueioCreate, ConfiguracaoReservas, ConjuntoCreate, ConjuntoUpdate, DiaExcecao,
    MesaCreate, MesasEmLote, MesaUpdate, MudarStatus, NascimentoDoCliente, PlantaDoSalao, ReservaCreate, ReservaRemarcar, SalaoCreate, SalaoUpdate,
)
from seguranca import Contexto, lojas_da_consulta, requer_permissao, unidade_atual
from services import clientes_painel
from services import importacao_leadsfood as importacao
from services import reserva_clientes as clientes
from services import reservas as servico
from services import reservas_agenda as agenda
from services import reservas_painel as painel_reservas
from services import reservas_plano as plano_reservas
from services import whatsapp
from services import site_config

router = APIRouter(prefix="/reservas", tags=["Reservas"])

# 🔑 **Ver, operar e configurar são três chaves** (migração 068), e a divisão
# tem razão de ser: quem atende o telefone precisa marcar e cancelar, e não
# precisa poder mudar o horário de funcionamento da casa. É a mesma divisão que
# Transferências já faz entre enviar e receber.
_CONFIGURAR = requer_permissao("reservas.configurar")


def _exige(cur, tabela: str, id_registro: int, id_unidade: int, mensagem: str) -> None:
    """A linha existe E é desta loja.

    ⚠️ **As duas coisas na mesma pergunta.** Conferir só a existência deixaria a
    filial editar a mesa da matriz mandando o `id` na URL — e o nome da tabela
    nunca vem de fora, só destas chamadas, então a interpolação é segura.
    """
    cur.execute(f"SELECT 1 FROM {tabela} WHERE id = %s AND id_unidade = %s",
                (id_registro, id_unidade))
    if not cur.fetchone():
        raise HTTPException(status_code=404, detail=mensagem)


def _recusar_nome_repetido(cur, tabela: str, id_unidade: int, nome: str,
                           id_ignorar: int | None = None) -> None:
    """Recusa ANTES de o índice único estourar.

    ⚠️ O índice já garante a unicidade — o que ele não faz é explicar. Deixar o
    banco falhar devolveria um 500 com texto de Postgres para quem só digitou
    "Mesa 01" duas vezes.
    """
    cur.execute(
        f"SELECT nome FROM {tabela} WHERE id_unidade = %s AND lower(nome) = lower(%s)"
        "   AND (%s::int IS NULL OR id <> %s)",
        (id_unidade, nome.strip(), id_ignorar, id_ignorar or 0),
    )
    achado = cur.fetchone()
    if achado:
        rotulo = "salão" if tabela == "saloes" else "mesa"
        raise HTTPException(status_code=409,
                            detail=f'Já existe {rotulo} com o nome "{achado["nome"]}".')


def _unidade(cur, ctx: Contexto) -> int:
    """A loja atual — desde que ela tenha o módulo ligado."""
    id_unidade = unidade_atual(cur, ctx)
    if not servico.ligado(cur, id_unidade):
        raise HTTPException(
            status_code=409,
            detail=("O Portal de Clientes não está ligado nesta loja. "
                    "Ligue em Administração → Lojas, no parâmetro Portal de Clientes."),
        )
    return id_unidade


@router.get("/app")
def ver_app(ctx: Contexto = Depends(_CONFIGURAR)) -> dict:
    """187 (05/12/2026, pedido do dono): a configuração do app de reservas (o site) da loja atual."""
    with get_cursor() as cur:
        loja = _unidade(cur, ctx)
        from services import cardapio_vivo
        cv = cardapio_vivo.config(cur, loja)
        # 190: as cores que valem com o campo em branco (a Aparência do Cardápio Vivo) — a prévia pinta com elas.
        return site_config.ler(cur, loja) | {"padrao": site_config.PADRAO,
                                             "cores_da_casa": {"cor_principal": cv["cor_principal"],
                                                               "cor_fundo": cv["cor_fundo"]}}


@router.put("/app")
def salvar_app(body: AppDeReservas, ctx: Contexto = Depends(_CONFIGURAR)) -> dict:
    with get_cursor() as cur:
        loja = _unidade(cur, ctx)
        cfg = site_config.salvar(cur, loja, body.model_dump(exclude_none=True), ctx.id_usuario)
        auditoria.registrar(cur, ctx.id_usuario, "site", loja, "configurar_app", depois=cfg, id_unidade=loja)
        return cfg | {"padrao": site_config.PADRAO, "message": "App gravado."}


@router.get("/app/metricas")
def metricas_do_app(inicio: date, fim: date,
                    lojas: str | None = Query(None, max_length=200,
                                              description="vazio = loja atual; 'todas' = a rede; ou ids: 1,2"),
                    ctx: Contexto = Depends(_CONFIGURAR)) -> dict:
    """192 (06/12/2026, pedido do dono): a aba Métricas do App — acessos, origem (QR ou outro lugar), cada
    catálogo, telas, pratos, funil e o Cardápio Vivo, na loja atual. Ver `services/app_metricas.py`."""
    from services import app_metricas
    if fim < inicio:
        raise HTTPException(status_code=422, detail="O fim vem antes do início.")
    if (fim - inicio).days > 366:
        raise HTTPException(status_code=422, detail="No máximo um ano por vez.")
    with get_cursor() as cur:
        # 🔑 (09/12/2026) Outra loja ou a rede, sem trocar a loja do seletor. Os links de divulgação continuam os
        # da loja atual: são link de UMA loja (`?loja=`).
        escolhidas = lojas_da_consulta(cur, ctx, lojas)
        return app_metricas.painel(cur, escolhidas, inicio, fim) | {
            "links": app_metricas.links_de_divulgacao(cur, _unidade(cur, ctx))}


@router.post("/app/imagem-topo")
async def enviar_imagem_topo(arquivo: UploadFile = File(...), ctx: Contexto = Depends(_CONFIGURAR)) -> dict:
    """190 (05/12/2026, pedido do dono): a imagem de fundo do topo do app (era só o verde).

    ⚠️ Gravar a nova, apontar para ela e apagar a antiga é UMA transação (o mesmo cuidado da logo da empresa).
    """
    conteudo, tipo, extensao = await arquivos.ler_enviada(arquivo)
    with get_cursor() as cur:
        loja = _unidade(cur, ctx)
        url = arquivos.gravar(cur, conteudo, tipo, extensao, "app-topo")
        anterior = site_config.trocar_imagem_topo(cur, loja, url, ctx.id_usuario)
        arquivos.remover(anterior, cur)
        auditoria.registrar(cur, ctx.id_usuario, "site", loja, "imagem_topo",
                            antes={"imagem_topo": anterior}, depois={"imagem_topo": url}, id_unidade=loja)
    return {"imagem_topo": url, "message": "Imagem do topo gravada."}


@router.delete("/app/imagem-topo")
def remover_imagem_topo(ctx: Contexto = Depends(_CONFIGURAR)) -> dict:
    with get_cursor() as cur:
        loja = _unidade(cur, ctx)
        anterior = site_config.trocar_imagem_topo(cur, loja, None, ctx.id_usuario)
        arquivos.remover(anterior, cur)
        auditoria.registrar(cur, ctx.id_usuario, "site", loja, "imagem_topo_remover",
                            antes={"imagem_topo": anterior}, id_unidade=loja)
    return {"imagem_topo": None, "message": "Imagem do topo removida: volta a cor do topo."}


@router.get("/configuracao")
def obter_configuracao(ctx: Contexto = Depends(_CONFIGURAR)) -> dict:
    """Horário de funcionamento e permanência desta loja.

    ⚠️ **Cria a configuração se ela ainda não existe** — o mesmo desenho
    preguiçoso de `parametros`. Loja ligada hoje, configurada amanhã.
    """
    with get_cursor() as cur:
        return servico.obter(cur, _unidade(cur, ctx))


@router.put("/configuracao")
def salvar_configuracao(body: ConfiguracaoReservas,
                        ctx: Contexto = Depends(_CONFIGURAR)) -> dict:
    """Grava a tela inteira de uma vez.

    ⚠️ A auditoria guarda o ANTES: mudança de horário é o tipo de coisa que
    alguém faz e ninguém lembra de ter feito, e a agenda de amanhã depende dela.
    """
    with get_cursor() as cur:
        id_unidade = _unidade(cur, ctx)
        antes = servico.obter(cur, id_unidade)
        depois = servico.salvar(cur, id_unidade, body)
        auditoria.registrar(cur, ctx.id_usuario, "reserva_config", id_unidade,
                            "atualizar", antes=antes, depois=depois)
    return depois | {"message": "Configuração de reservas salva"}


# ---------------------------------------------------------------- o salão
#
# 🔑 **Pedido do dono (14/09/2026):** *"para controle interno, ter o cadastro de
# salões, cadastro de mesas, lugares por mesas."*
#
# ⚠️ **Cada recurso com o seu endereço, e não um PUT que reescreve tudo.** A
# tentação era gravar a tela inteira de uma vez, como a configuração faz — mas
# ali as faixas de permanência não são apontadas por ninguém, e aqui a mesa vai
# ser: `reserva_mesas` nasce apontando para ela. Apagar e reinserir a cada
# gravação trocaria o `id` da mesma mesa física, e a reserva de sábado passaria
# a apontar para outra.


@router.get("/salao")
def obter_salao(ctx: Contexto = Depends(requer_permissao("reservas.ver"))) -> dict:
    """Salões, mesas, lugares e o maior grupo que a casa acomoda."""
    with get_cursor() as cur:
        return servico.salao(cur, _unidade(cur, ctx))


@router.get("/salao/simular")
def simular_grupo(pessoas: int = Query(ge=1, le=99),
                  dia_semana: int | None = Query(default=None, ge=1, le=7),
                  site: bool = False,
                  ctx: Contexto = Depends(requer_permissao("reservas.ver"))) -> dict:
    """Onde um grupo deste tamanho sentaria, com o salão vazio.

    🔑 **É a conferência do CADASTRO**, não uma consulta de horário: responde
    "o que eu cadastrei acomoda um grupo de 7?" sem ninguém criar reserva de
    teste. Usa a mesma `alocar` da disponibilidade — ver o service.
    """
    with get_cursor() as cur:
        return servico.onde_sentaria(cur, _unidade(cur, ctx), pessoas, dia_semana, site)


@router.post("/saloes", status_code=201)
def criar_salao(body: SalaoCreate, ctx: Contexto = Depends(_CONFIGURAR)) -> dict:
    with get_cursor() as cur:
        id_unidade = _unidade(cur, ctx)
        _recusar_nome_repetido(cur, "saloes", id_unidade, body.nome)
        cur.execute(
            """INSERT INTO saloes (id_unidade, nome, ativo, ordem, observacao)
               VALUES (%s, %s, %s, %s, %s) RETURNING id""",
            (id_unidade, body.nome.strip(), body.ativo, body.ordem, (body.observacao or "").strip() or None),
        )
        id_salao = cur.fetchone()["id"]
        auditoria.registrar(cur, ctx.id_usuario, "salao", id_salao, "criar",
                            depois={"nome": body.nome})
    return {"id": id_salao, "message": f"Salão {body.nome} criado"}


@router.put("/saloes/{id_salao}")
def atualizar_salao(id_salao: int, body: SalaoUpdate,
                    ctx: Contexto = Depends(_CONFIGURAR)) -> dict:
    """Muda nome, ordem, os dias em que atende, o site — ou liga/desliga o salão.

    🔑 **Desligar é o jeito de tirar a Varanda do inverno** sem mexer em mesa por
    mesa, e sem perder o cadastro. As mesas dele saem da disponibilidade na
    mesma hora — quem filtra é `_mesas_vivas`, que exige salão ativo.
    """
    dados = body.model_dump(exclude_unset=True)
    if not dados:
        raise HTTPException(status_code=400, detail="Nada para alterar.")
    with get_cursor() as cur:
        id_unidade = _unidade(cur, ctx)
        _exige(cur, "saloes", id_salao, id_unidade, "Salão não encontrado")
        if "nome" in dados:
            _recusar_nome_repetido(cur, "saloes", id_unidade, dados["nome"], id_salao)
            dados["nome"] = dados["nome"].strip()
        if "observacao" in dados:
            dados["observacao"] = (dados["observacao"] or "").strip() or None
        sets = ", ".join(f"{c} = %s" for c in dados)
        cur.execute(f"UPDATE saloes SET {sets} WHERE id = %s AND id_unidade = %s",
                    (*dados.values(), id_salao, id_unidade))
        auditoria.registrar(cur, ctx.id_usuario, "salao", id_salao, "atualizar", depois=dados)
    return {"message": "Salão atualizado"}


@router.delete("/saloes/{id_salao}")
def excluir_salao(id_salao: int, ctx: Contexto = Depends(_CONFIGURAR)) -> dict:
    """Só o salão VAZIO se exclui; com mesa, desliga.

    ⚠️ **Apagar um salão com mesas levaria as mesas junto** (o `ON DELETE
    CASCADE` da chave composta), e com elas a resposta para "onde aquela reserva
    de agosto sentou". Quem quer o salão fora de circulação desliga: o cadastro
    fica, a disponibilidade não o enxerga, e religar devolve tudo.
    """
    with get_cursor() as cur:
        id_unidade = _unidade(cur, ctx)
        _exige(cur, "saloes", id_salao, id_unidade, "Salão não encontrado")
        cur.execute("SELECT count(*) AS n FROM mesas WHERE id_salao = %s", (id_salao,))
        quantas = cur.fetchone()["n"]
        if quantas:
            raise HTTPException(
                status_code=409,
                detail=(f"Este salão tem {quantas} mesa(s). Mova-as para outro salão ou "
                        "apenas DESLIGUE o salão — desligado, ele sai da disponibilidade "
                        "sem perder o cadastro."),
            )
        cur.execute("DELETE FROM saloes WHERE id = %s AND id_unidade = %s",
                    (id_salao, id_unidade))
        auditoria.registrar(cur, ctx.id_usuario, "salao", id_salao, "excluir")
    return {"message": "Salão excluído"}


@router.post("/mesas", status_code=201)
def criar_mesa(body: MesaCreate, ctx: Contexto = Depends(_CONFIGURAR)) -> dict:
    with get_cursor() as cur:
        id_unidade = _unidade(cur, ctx)
        _exige(cur, "saloes", body.id_salao, id_unidade, "Salão não encontrado")
        _recusar_nome_repetido(cur, "mesas", id_unidade, body.nome)
        cur.execute(
            """INSERT INTO mesas (id_unidade, id_salao, nome, lugares, capacidade_max, ativo,
                                  caracteristicas)
               VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id""",
            (id_unidade, body.id_salao, body.nome.strip(), body.lugares,
             body.capacidade_max, body.ativo, sorted(set(body.caracteristicas))),
        )
        id_mesa = cur.fetchone()["id"]
        auditoria.registrar(cur, ctx.id_usuario, "mesa", id_mesa, "criar",
                            depois={"nome": body.nome, "lugares": body.lugares})
    return {"id": id_mesa, "message": f"Mesa {body.nome} criada"}


# ---------------------------------------------------------------- a agenda
#
# 🔑 **A regra de disponibilidade mora em `services/reservas_agenda.py`, num
# lugar só.** É a peça que tudo o mais consome — a agenda do balcão hoje, o site
# do cliente depois — e a única do módulo que não se refaz. Duas versões dela
# divergiriam no primeiro degrau novo, e a tela passaria a conferir uma coisa
# enquanto a gravação faz outra.


@router.get("/disponibilidade")
def ver_disponibilidade(
    data: date,
    pessoas: int = Query(ge=1, le=99),
    ignorar: int | None = None,
    duracao: int | None = None,
    minutos: int | None = Query(None, ge=5, le=720),
    ctx: Contexto = Depends(requer_permissao("reservas.ver")),
) -> dict:
    """Que horários aceitam um grupo deste tamanho neste dia. `duracao`: a opção de tempo (210).

    ⚠️ **`pessoas` é obrigatório porque "esgotado" DEPENDE do tamanho do
    grupo.** No mesmo sábado às 12h pode não haver mesa para 6 e haver para 2 —
    uma lista de horários sem saber quantos são não responde nada.
    """
    with get_cursor() as cur:
        return agenda.disponibilidade(cur, _unidade(cur, ctx), data, pessoas, ignorar, id_duracao=duracao,
                                      minutos=minutos)


@router.get("/duracoes")
def opcoes_de_tempo(ctx: Contexto = Depends(requer_permissao("reservas.ver"))) -> list[dict]:
    """As opções de "quanto tempo vão ficar" (210) — para o balcão trocar o tempo de uma reserva (11/12/2026).
    ⚠️ Com `reservas.ver`, não a de configurar: quem atende o salão troca o tempo, mas não mexe nas opções."""
    with get_cursor() as cur:
        return agenda.duracoes(cur, _unidade(cur, ctx))


@router.get("/clientes/painel")
def ver_painel_de_clientes(meses: int = Query(6, ge=1, le=36),
                           dias: int = Query(14, ge=7, le=90),
                           ctx: Contexto = Depends(requer_permissao("reservas.ver"))) -> dict:
    """Quem é a base: novos por mês e por dia, idade por gênero, cidades e origem.

    🔑 **Pedido do dono (04/11/2026):** o painel "Leads" do LeadsFood. A base é da REDE, como
    o grid de Clientes — as contas estão em `services/clientes_painel.py`.
    """
    with get_cursor() as cur:
        id_unidade = _unidade(cur, ctx)
        return {**clientes_painel.painel(cur, meses, dias),
                # Para a mensagem de parabéns dos aniversariantes (04/11/2026).
                "loja": clientes_painel.nome_da_casa(cur, id_unidade)}


@router.get("/clientes")
def listar_clientes(resposta: Response,
                    busca: str | None = Query(None, max_length=120),
                    limite: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0),
                    # 🔑 07/12/2026: ordenação e filtros (pedido do dono). Valor fora da lista é ignorado.
                    ordem: str = Query("nome", max_length=20), direcao: str = Query("asc", pattern="^(asc|desc)$"),
                    origem: str | None = Query(None, pattern="^(site|leadsfood)$"),
                    loja: int | None = Query(None, ge=1),
                    cadastro_de: date | None = None, cadastro_ate: date | None = None,
                    reservas: str | None = Query(None, pattern="^(com|sem)$"),
                    fidelidade: str | None = Query(None, pattern="^com$"),
                    termo: str | None = Query(None, pattern="^(aceito|sem)$"),
                    acesso: str | None = Query(None, pattern="^(7|30|90|nunca)$"),
                    aniversario: str | None = Query(None, pattern="^mes$"),
                    ctx: Contexto = Depends(requer_permissao("reservas.ver"))) -> list[dict]:
    """Os clientes cadastrados pelo site, em grid paginado.

    🔑 **Pedido do dono (24/09/2026):** *"dentro do Portal do Cliente, criar o menu e a
    página para listar os clientes cadastrados."* ⚠️ `reservas.ver`, como a agenda:
    quem atende o telefone já vê nome e telefone de quem reservou.
    ⚠️ O total vem no `X-Total` (`paginacao.pagina`), como em todo grid da casa.
    """
    with get_cursor() as cur:
        _unidade(cur, ctx)
        filtros = {"origem": origem, "loja": loja, "cadastro_de": cadastro_de, "cadastro_ate": cadastro_ate,
                   "reservas": reservas, "fidelidade": fidelidade, "termo": termo, "acesso": acesso,
                   "aniversario": aniversario}
        sql, params = clientes.consulta_da_lista(busca, filtros, ordem, direcao)
        linhas = pagina(cur, sql, params, limite=limite, offset=offset, resposta=resposta)
    for x in linhas:
        for campo in ("nascimento", "ultima"):
            x[campo] = x[campo].isoformat() if x[campo] else None
        for campo in ("criado_em", "termo_aceito_em", "ultimo_acesso"):
            x[campo] = x[campo].isoformat() if x[campo] else None
    return linhas


@router.get("/clientes/{id_cliente}")
def ver_cliente(id_cliente: int, ctx: Contexto = Depends(requer_permissao("reservas.ver"))) -> dict:
    """Um cliente: o cadastro, as últimas reservas e pedidos e o HISTÓRICO DE ACESSOS ao app (195).

    🔑 Pedido do dono (07/12/2026): *"podemos até ligar as métricas ao usuário. Exemplo, histórico de acessos"*.
    ⚠️ `reservas.ver`, como a lista: quem vê a agenda já vê nome e telefone. O histórico só existe para quem aceitou o
    termo na versão que o inclui — sem isso, a tela diz por quê.
    """
    from services import app_metricas
    from services import termo_consentimento as termo_atual
    with get_cursor() as cur:
        _unidade(cur, ctx)
        cur.execute(
            """SELECT c.id, c.nome, c.telefone, c.genero, c.cidade, c.nascimento, c.criado_em, c.termo_aceito_em,
                      c.termo_versao, c.origem, c.etiquetas, c.importado_de, coalesce(u.apelido, u.nome) AS loja
                 FROM reserva_clientes c LEFT JOIN unidades u ON u.id = c.id_unidade WHERE c.id = %s""",
            (id_cliente,))
        c = cur.fetchone()
        if not c:
            raise HTTPException(status_code=404, detail="Cliente não encontrado")
        cliente = dict(c)
        cur.execute(
            """SELECT r.data, r.hora, r.pessoas, r.status, r.origem, coalesce(u.apelido, u.nome) AS loja
                 FROM reservas r LEFT JOIN unidades u ON u.id = r.id_unidade
                WHERE r.id_cliente = %s ORDER BY r.data DESC, r.hora DESC LIMIT 15""", (id_cliente,))
        reservas_do_cliente = [{**dict(r), "data": r["data"].isoformat(), "hora": r["hora"].strftime("%H:%M")}
                               for r in cur.fetchall()]
        cur.execute(
            """SELECT p.numero, p.situacao, p.modo, p.total, p.criado_em, coalesce(u.apelido, u.nome) AS loja
                 FROM pedidos p LEFT JOIN unidades u ON u.id = p.id_unidade
                WHERE p.id_cliente = %s ORDER BY p.criado_em DESC LIMIT 15""", (id_cliente,))
        pedidos_do_cliente = [{**dict(p), "total": float(p["total"] or 0), "criado_em": p["criado_em"].isoformat()}
                              for p in cur.fetchall()]
        historico = app_metricas.historico_do_cliente(cur, id_cliente)
    for campo in ("nascimento", "criado_em", "termo_aceito_em"):
        cliente[campo] = cliente[campo].isoformat() if cliente[campo] else None
    return {**cliente, "termo_do_historico": cliente["termo_versao"] == termo_atual.VERSAO,
            "reservas": reservas_do_cliente, "pedidos": pedidos_do_cliente, "historico": historico}


@router.put("/clientes/{id_cliente}/nascimento")
def corrigir_nascimento(id_cliente: int, body: NascimentoDoCliente,
                        ctx: Contexto = Depends(requer_permissao("reservas.editar"))) -> dict:
    """🔑 (14/12/2026, pedido do dono) A casa corrige a data de nascimento na ficha do cliente.

    ⚠️ `reservas.editar` (quem mexe nas reservas), não `reservas.ver`: a data decide o parabéns do WhatsApp. A régua
    é a do site (`_nascimento_valido`), e a troca fica na auditoria com o antes e o depois.
    """
    nascimento = clientes._nascimento_valido(body.nascimento)
    with get_cursor() as cur:
        _unidade(cur, ctx)
        cur.execute("SELECT nascimento FROM reserva_clientes WHERE id = %s FOR UPDATE", (id_cliente,))
        antes = cur.fetchone()
        if not antes:
            raise HTTPException(status_code=404, detail="Cliente não encontrado")
        cur.execute("UPDATE reserva_clientes SET nascimento = %s WHERE id = %s", (nascimento, id_cliente))
        auditoria.registrar(cur, ctx.id_usuario, "reserva_cliente", id_cliente, "corrigir_nascimento",
                            antes={"nascimento": antes["nascimento"].isoformat() if antes["nascimento"] else None},
                            depois={"nascimento": nascimento.isoformat() if nascimento else None})
    return {"nascimento": nascimento.isoformat() if nascimento else None,
            "message": "Data de nascimento corrigida." if nascimento else "Data de nascimento apagada."}


@router.get("/plano-de-acao")
def ver_plano_de_acao(
    vip_reservas: int | None = Query(None, ge=1, le=100),
    vip_dias: int | None = Query(None, ge=1, le=3650),
    grupo_pessoas: int | None = Query(None, ge=2, le=99),
    grupo_reservas: int | None = Query(None, ge=1, le=100),
    grupo_dias: int | None = Query(None, ge=1, le=3650),
    adormecido_max: int | None = Query(None, ge=1, le=100),
    adormecido_dias: int | None = Query(None, ge=1, le=3650),
    ctx: Contexto = Depends(requer_permissao("reservas.ver")),
) -> dict:
    """Quem chamar de volta: VIPs em risco, organizadores de grupo sumidos e adormecidos.

    🔑 **Pedido do dono (30/10/2026):** *"comece pelo plano de ação de reservas"* — a tela do
    LeadsFood que a casa usa. A regra mora em `services/reservas_plano.py`. Critério que não
    vem fica no padrão. ⚠️ `reservas.ver`, como Clientes: a agenda já mostra nome e telefone.
    """
    c = plano_reservas.criterios(
        vip_reservas=vip_reservas, vip_dias=vip_dias, grupo_pessoas=grupo_pessoas,
        grupo_reservas=grupo_reservas, grupo_dias=grupo_dias,
        adormecido_max=adormecido_max, adormecido_dias=adormecido_dias)
    with get_cursor() as cur:
        return plano_reservas.plano(cur, _unidade(cur, ctx), c)


@router.get("/painel")
def ver_painel(meses: int = Query(12, ge=1, le=36),
               grupo_pessoas: int = Query(6, ge=2, le=99),
               lojas: str | None = Query(None, max_length=200),
               ctx: Contexto = Depends(requer_permissao("reservas.ver"))) -> dict:
    """Como a agenda andou: dia da semana, mês, objetivo, horário e grupos grandes.

    🔑 **Pedido do dono (30/10/2026):** os gráficos do BI de reservas do LeadsFood. As
    definições (válida, pessoas que passaram, no-show) estão em `services/reservas_painel.py`.
    """
    with get_cursor() as cur:
        # 🔑 (09/12/2026) Outra loja ou a rede, sem trocar o seletor (`?lojas=`). ⚠️ A loja do seletor continua
        # tendo de ter o Portal ligado (o 409 de sempre): `_unidade` antes de olhar as outras.
        _unidade(cur, ctx)
        return painel_reservas.painel(cur, lojas_da_consulta(cur, ctx, lojas), meses, grupo_pessoas)


@router.post("/importar-leadsfood")
async def importar_leadsfood(
    contatos: UploadFile | None = File(None),
    reservas: UploadFile | None = File(None),
    selos: UploadFile | None = File(None),
    premios: UploadFile | None = File(None),
    simular: bool = True,
    ctx: Contexto = Depends(_CONFIGURAR),
) -> dict:
    """Contatos, reservas, selos em aberto e prêmios do LeadsFood — qualquer combinação.

    🔑 **Pedido do dono (30/10/2026):** *"siga para a importação do LeadsFood"*. A regra (e por
    que pode repetir) está em `services/importacao_leadsfood.py`.
    ⚠️ **`simular=true` é o padrão**: a prévia diz o que entra, o que muda e o que é recusado,
    antes de qualquer escrita — como a importação do Patrimônio. Os bytes são lidos ANTES de
    pedir a conexão. ⚠️ `reservas.configurar`: mexe em cadastro, agenda e fidelidade de uma vez.
    """
    arquivos: dict[str, list[dict]] = {}
    for nome, arq in (("contatos", contatos), ("reservas", reservas), ("selos", selos),
                      ("premios", premios)):
        if arq is None or not arq.filename:
            continue
        try:
            arquivos[nome] = importacao.ler(await arq.read(importacao.MAXIMO_BYTES + 1), nome)
        except importacao.ArquivoInvalido as e:
            raise HTTPException(status_code=400, detail=f"{arq.filename}: {e}") from e
    if not arquivos:
        raise HTTPException(status_code=400, detail="Escolha pelo menos um arquivo.")
    with get_cursor() as cur:
        id_unidade = _unidade(cur, ctx)
        r = importacao.aplicar(cur, id_unidade, arquivos, simular=simular)
        if not simular:
            auditoria.registrar(cur, ctx.id_usuario, "importacao", id_unidade, "leadsfood",
                                depois={k: v for k, v in r.items() if k != "recusados"}
                                | {"recusados": len(r["recusados"])},
                                id_unidade=id_unidade)
    return r


def _loja_da_agenda(cur, ctx, lojas: str | None) -> int:
    """🔑 (09/12/2026, pedido do dono) A agenda de OUTRA loja, só para consulta. ⚠️ `_unidade` primeiro: a trava do
    Portal ligado (409) segue na loja do seletor. A agenda é de uma loja só — a rede não se mistura nela (422)."""
    atual = _unidade(cur, ctx)
    if not lojas:
        return atual
    ids = lojas_da_consulta(cur, ctx, lojas)
    if len(ids) > 1:
        raise HTTPException(status_code=422, detail="A agenda é de uma loja só: escolha uma loja para ver.")
    return ids[0]


@router.get("/agenda")
def ver_agenda(data: date, lojas: str | None = Query(None, max_length=200),
               ctx: Contexto = Depends(requer_permissao("reservas.ver"))) -> dict:
    """O dia inteiro, como a recepção olha. `lojas`: a agenda de outra loja, só para ver."""
    with get_cursor() as cur:
        return agenda.agenda(cur, _loja_da_agenda(cur, ctx, lojas), data)


@router.get("/calendario")
def ver_calendario(mes: str = Query(pattern=r"^\d{4}-(0[1-9]|1[0-2])$",
                                    description="AAAA-MM"),
                   lojas: str | None = Query(None, max_length=200),
                   ctx: Contexto = Depends(requer_permissao("reservas.ver"))) -> dict:
    """O mês da agenda, um resumo por dia: reservas, pessoas, pendentes e fechamentos."""
    with get_cursor() as cur:
        return agenda.calendario(cur, _loja_da_agenda(cur, ctx, lojas), date.fromisoformat(mes + "-01"))


@router.put("/dias/{data}")
def definir_dia(data: date, body: DiaExcecao, ctx: Contexto = Depends(_CONFIGURAR)) -> dict:
    """A exceção de uma data, feita direto no calendário da agenda.

    🔑 **Pedido do dono (24/09/2026):** *"12/10 abriremos e colocamos horário de
    sábado, ou tal dia não abriremos, motivo X. Na reserva, ao selecionar este
    dia, mostramos o motivo."* `PADRAO` desfaz, `ESPECIAL` abre com horário
    próprio, `FECHADO` vira bloqueio de um dia — o mesmo que o site já explica.

    ⚠️ **`reservas.configurar`, como o bloqueio**: mudar quando a casa abre não é
    tarefa de quem atende o telefone.
    """
    with get_cursor() as cur:
        id_unidade = _unidade(cur, ctx)
        r = agenda.definir_dia(cur, id_unidade, data, body)
        auditoria.registrar(cur, ctx.id_usuario, "reserva_dia", int(data.strftime("%Y%m%d")),
                            body.modo.lower(), antes=r["antes"],
                            depois=body.model_dump(mode="json"))
    frase = {
        "PADRAO": f"{data:%d/%m} volta ao horário normal da semana.",
        "ESPECIAL": (f"{data:%d/%m} abre das {body.abre:%H:%M} às {body.fecha:%H:%M}"
                     f" (última reserva {body.ultima_reserva:%H:%M})."
                     if body.modo == "ESPECIAL" else ""),
        "FECHADO": f"{data:%d/%m} fechado: {body.motivo}.",
    }[body.modo]
    n = r["reservas_fora"]
    return r | {
        "message": frase + (f" ⚠️ {n} reserva(s) já marcada(s) ficaram fora do horário — "
                            "elas continuam na agenda para a casa avisar cada uma."
                            if n else ""),
    }


@router.post("", status_code=201)
def criar_reserva(body: ReservaCreate,
                  ctx: Contexto = Depends(requer_permissao("reservas.editar"))) -> dict:
    """Marca a reserva — conferindo e gravando na MESMA transação.

    🔑 **É o caso que define a arquitetura.** Duas pessoas pedindo o mesmo
    horário ao mesmo tempo: conferir e depois gravar é onde o overbooking nasce.
    A trava é por (loja, dia), dentro de `agenda.criar`.

    ⚠️ **A regra de confirmação da loja é lida AQUI e passada ao serviço**, em
    vez de o serviço consultá-la: assim quem chama pelo site e quem chama pelo
    balcão passam pelo mesmo caminho, e o balcão não herda a espera por
    aprovação — quem marca falando com a casa já foi aceito pela casa.
    """
    with get_cursor() as cur:
        id_unidade = _unidade(cur, ctx)
        cur.execute("SELECT confirmacao FROM reserva_config WHERE id_unidade = %s",
                    (id_unidade,))
        linha = cur.fetchone()
        if linha:
            body.confirmacao_da_loja = linha["confirmacao"]
        r = agenda.criar(cur, id_unidade, body, ctx.id_usuario)
        # 🔑 WhatsApp (099): o aviso nasce na MESMA transação — reserva que não grava não avisa.
        whatsapp.reserva_mudou(cur, id_unidade, r["id"])
        auditoria.registrar(cur, ctx.id_usuario, "reserva", r["id"], "criar",
                            depois={"data": str(body.data), "hora": str(body.hora),
                                    "pessoas": body.pessoas, "nome": body.nome,
                                    "mesas": r["mesas"]})
    return r | {
        "message": (f"Reserva de {body.nome} às {body.hora:%H:%M} — mesa "
                    f"{'+'.join(r['mesas'])}."
                    + (" Aguardando confirmação da casa." if r["status"] == "PENDENTE"
                       else "")),
    }


@router.put("/{id_reserva}")
def remarcar_reserva(id_reserva: int, body: ReservaRemarcar,
                     ctx: Contexto = Depends(requer_permissao("reservas.editar"))) -> dict:
    """Altera a reserva: dia, hora, pessoas e, desde 09/12/2026, nome, telefone, ocasião e observações.

    🔑 Só dia, hora ou pessoas realocam a mesa; o resto muda sem tocar nela (e vale também para quem
    já CHEGOU — a observação interna se corrige com a mesa ocupada).

    ⚠️ **Realoca a mesa, na mesma transação e com os dias travados.** O horário
    novo pode não caber na mesa antiga, e a mesa antiga pode já servir a outra
    pessoa no horário novo — quem decide é a mesma regra da criação.

    ⚠️ **Falhando, a reserva fica como estava** e a mensagem diz isso: uma
    remarcação recusada que deixasse a reserva sem mesa seria pior que a recusa.
    """
    with get_cursor() as cur:
        id_unidade = _unidade(cur, ctx)
        r = agenda.remarcar(cur, id_unidade, id_reserva, body)
        # Remarcou: o lembrete da data antiga sai da fila e nasce o da nova.
        whatsapp.reserva_mudou(cur, id_unidade, id_reserva)
        auditoria.registrar(cur, ctx.id_usuario, "reserva", id_reserva, "remarcar",
                            antes=r["antes"], depois=r["depois"] | {"mesas": r["mesas"]})
    de, para = r["antes"], r["depois"]
    if not r["mudou_mesa"]:
        rotulos = {"nome": "nome", "telefone": "telefone", "objetivo": "ocasião",
                   "observacao_cliente": "observação do cliente", "observacao_interna": "observação interna"}
        mudou = [rotulos[k] for k in rotulos if k in para]
        # 🔑 (11/12/2026) O tempo trocado na mesma mesa: diz até quando ela fica.
        if "sai_por_volta" in r:
            mudou.insert(0, f"tempo ({para.get('duracao') or 'pelo horário'}, sai por volta de {r['sai_por_volta']})")
        return r | {"message": ("Reserva alterada: " + ", ".join(mudou) + ".") if mudou
                    else "Nada mudou na reserva."}
    mudou_dia = de["data"] != para["data"]
    return r | {
        "message": ("Remarcada para "
                    + (f"{para['data'][8:10]}/{para['data'][5:7]} às " if mudou_dia else "")
                    + f"{para['hora']}"
                    + (f", {para['pessoas']} pessoa(s)"
                       if de["pessoas"] != para["pessoas"] else "")
                    + f" — mesa {'+'.join(r['mesas'])}."),
    }


@router.put("/{id_reserva}/status")
def mudar_status_reserva(id_reserva: int, body: MudarStatus,
                         ctx: Contexto = Depends(
                             requer_permissao("reservas.editar"))) -> dict:
    """Confirma, marca chegada, encerra, cancela ou registra que não veio."""
    with get_cursor() as cur:
        id_unidade = _unidade(cur, ctx)
        r = agenda.mudar_status(cur, id_unidade, id_reserva, body.status)
        # Pela CASA: confirmou → "confirmada"; cancelou → "cancelada pela casa".
        whatsapp.reserva_mudou(cur, id_unidade, id_reserva, pela_casa=True)
        auditoria.registrar(cur, ctx.id_usuario, "reserva", id_reserva, "status",
                            antes={"status": r["de"]}, depois={"status": r["para"]})
    return r | {"message": f"Reserva marcada como {body.status.lower()}"}


@router.get("/bloqueios")
def listar_bloqueios(ctx: Contexto = Depends(requer_permissao("reservas.ver"))) -> list[dict]:
    with get_cursor() as cur:
        cur.execute(
            """SELECT id, de, ate, motivo FROM reserva_bloqueios
                WHERE id_unidade = %s AND ate >= current_date - 30 ORDER BY de""",
            (_unidade(cur, ctx),),
        )
        return [dict(r) for r in cur.fetchall()]


@router.post("/bloqueios", status_code=201)
def criar_bloqueio(body: BloqueioCreate, ctx: Contexto = Depends(_CONFIGURAR)) -> dict:
    """Feriado, evento fechado, manutenção.

    ⚠️ **É diferente de fechar o dia da semana.** O horário vale toda semana; o
    bloqueio vale uma vez. Resolver o Natal desmarcando a quarta-feira faria a
    casa fechar todas as quartas do ano.

    ⚠️ **Não cancela o que já estava marcado**, de propósito: a casa precisa
    ligar para cada um, e apagar as reservas tiraria dela a lista de para quem
    ligar. A resposta diz quantas existem no período.
    """
    with get_cursor() as cur:
        id_unidade = _unidade(cur, ctx)
        cur.execute(
            """INSERT INTO reserva_bloqueios (id_unidade, de, ate, motivo)
               VALUES (%s, %s, %s, %s) RETURNING id""",
            (id_unidade, body.de, body.ate, body.motivo.strip()),
        )
        id_bloqueio = cur.fetchone()["id"]
        cur.execute(
            """SELECT count(*) AS n FROM reservas
                WHERE id_unidade = %s AND data BETWEEN %s AND %s AND status = ANY(%s)""",
            (id_unidade, body.de, body.ate, list(agenda.VIVOS)),
        )
        afetadas = cur.fetchone()["n"]
        auditoria.registrar(cur, ctx.id_usuario, "reserva_bloqueio", id_bloqueio, "criar",
                            depois={"de": str(body.de), "ate": str(body.ate),
                                    "motivo": body.motivo, "reservas_no_periodo": afetadas})
    return {
        "id": id_bloqueio,
        "reservas_no_periodo": afetadas,
        "message": ("Bloqueio criado."
                    + (f" ⚠️ Há {afetadas} reserva(s) já marcada(s) nesse período — elas "
                       "continuam na agenda para a casa poder avisar cada uma."
                       if afetadas else "")),
    }


@router.delete("/bloqueios/{id_bloqueio}")
def remover_bloqueio(id_bloqueio: int, ctx: Contexto = Depends(_CONFIGURAR)) -> dict:
    with get_cursor() as cur:
        id_unidade = _unidade(cur, ctx)
        _exige(cur, "reserva_bloqueios", id_bloqueio, id_unidade, "Bloqueio não encontrado")
        cur.execute("DELETE FROM reserva_bloqueios WHERE id = %s AND id_unidade = %s",
                    (id_bloqueio, id_unidade))
        auditoria.registrar(cur, ctx.id_usuario, "reserva_bloqueio", id_bloqueio, "remover")
    return {"message": "Bloqueio removido"}


@router.post("/mesas/em-lote", status_code=201)
def criar_mesas_em_lote(body: MesasEmLote, ctx: Contexto = Depends(_CONFIGURAR)) -> dict:
    """Cria N mesas iguais de uma vez, numerando a partir do primeiro nome livre.

    🔑 **É o trabalho real do cadastro**, e acontece uma vez só: no dia em que a
    casa entra no sistema. Clicar "+ mesa" doze vezes e renomear cada uma é
    exatamente quando ninguém tem paciência — e cadastro mal feito no primeiro
    dia é o que faz a disponibilidade responder errado no segundo.

    ⚠️ **Pula os nomes já usados em vez de recusar o lote.** O nome é único por
    LOJA: pedir dez mesas num salão que já tem a 03 e a 07 devolveria um erro
    inútil ("já existe mesa 03") para quem só quis dizer "quero mais dez". Aqui
    ele procura o próximo livre e segue — a resposta diz quais nasceram.

    ⚠️ **A busca do nome livre tem teto.** Sem ele, um prefixo que colidisse com
    tudo faria o laço rodar para sempre segurando a transação — e o sintoma
    seria a tela pendurada, não um erro.
    """
    with get_cursor() as cur:
        id_unidade = _unidade(cur, ctx)
        _exige(cur, "saloes", body.id_salao, id_unidade, "Salão não encontrado")

        cur.execute("SELECT lower(nome) AS n FROM mesas WHERE id_unidade = %s", (id_unidade,))
        usados = {r["n"] for r in cur.fetchall()}

        criadas: list[str] = []
        numero = 1
        teto = body.quantidade + len(usados) + 100
        while len(criadas) < body.quantidade and numero <= teto:
            nome = f"{body.prefixo.strip()}{numero:02d}"
            numero += 1
            if nome.lower() in usados:
                continue
            usados.add(nome.lower())
            cur.execute(
                """INSERT INTO mesas (id_unidade, id_salao, nome, lugares, capacidade_max)
                   VALUES (%s, %s, %s, %s, %s)""",
                (id_unidade, body.id_salao, nome, body.lugares, body.capacidade_max),
            )
            criadas.append(nome)

        if len(criadas) < body.quantidade:
            # Só acontece com prefixo que colide com tudo; melhor dizer do que
            # entregar metade calado.
            raise HTTPException(
                status_code=409,
                detail=("Não consegui achar nomes livres para todas as mesas. "
                        "Use um prefixo diferente."),
            )
        auditoria.registrar(cur, ctx.id_usuario, "mesa", body.id_salao, "criar_em_lote",
                            depois={"nomes": criadas, "lugares": body.lugares})
    return {
        "criadas": criadas,
        "message": (f"{len(criadas)} mesas criadas ({criadas[0]} a {criadas[-1]}), "
                    f"com {body.lugares} lugares cada."),
    }


@router.put("/mesas/{id_mesa}")
def atualizar_mesa(id_mesa: int, body: MesaUpdate,
                   ctx: Contexto = Depends(_CONFIGURAR)) -> dict:
    """Muda a mesa. ⚠️ A junta NÃO passa por aqui desde a 109: é `/conjuntos`."""
    dados = body.model_dump(exclude_unset=True)
    if not dados:
        raise HTTPException(status_code=400, detail="Nada para alterar.")

    with get_cursor() as cur:
        id_unidade = _unidade(cur, ctx)
        cur.execute(
            "SELECT lugares, capacidade_max FROM mesas WHERE id = %s AND id_unidade = %s",
            (id_mesa, id_unidade),
        )
        atual = cur.fetchone()
        if not atual:
            raise HTTPException(status_code=404, detail="Mesa não encontrada")
        if "id_salao" in dados:
            _exige(cur, "saloes", dados["id_salao"], id_unidade, "Salão não encontrado")
        if "nome" in dados:
            _recusar_nome_repetido(cur, "mesas", id_unidade, dados["nome"], id_mesa)
            dados["nome"] = dados["nome"].strip()
        if dados.get("caracteristicas") is not None:
            # Sem repetição e em ordem: a mesma mesa não pode "mudar" só porque
            # alguém marcou as caixas noutra sequência.
            dados["caracteristicas"] = sorted(set(dados["caracteristicas"]))
        elif "caracteristicas" in dados:
            dados.pop("caracteristicas")

        # ⚠️ **A coerência é entre o valor NOVO e o que FICA**, não entre os dois
        # novos: quem manda só `lugares` tem de ser comparado ao máximo que já
        # está gravado, senão dá para subir os lugares acima do máximo antigo
        # sem o banco reclamar até o próximo `UPDATE`.
        lugares = dados.get("lugares", atual["lugares"])
        maximo = dados.get("capacidade_max", atual["capacidade_max"])
        if maximo < lugares:
            raise HTTPException(
                status_code=422,
                detail=(f"A capacidade máxima ({maximo}) não pode ser menor que os "
                        f"lugares ({lugares})."),
            )

        if dados:
            sets = ", ".join(f"{c} = %s" for c in dados)
            cur.execute(f"UPDATE mesas SET {sets} WHERE id = %s AND id_unidade = %s",
                        (*dados.values(), id_mesa, id_unidade))
        auditoria.registrar(cur, ctx.id_usuario, "mesa", id_mesa, "atualizar", depois=dados)
    return {"message": "Mesa atualizada"}


@router.post("/conjuntos", status_code=201)
def criar_conjunto(body: ConjuntoCreate, ctx: Contexto = Depends(_CONFIGURAR)) -> dict:
    """Junta de 2 a 4 mesas num conjunto, com capacidade própria.

    🔑 **A junta deixou de ser par** (migração 109, `docs/salao-estudo.md`): três
    mesas de 4 em fila viram uma de 12, e a capacidade é a que a casa informa —
    não necessariamente a soma. Uma mesa pode estar em mais de um conjunto.
    """
    with get_cursor() as cur:
        id_unidade = _unidade(cur, ctx)
        r = servico.criar_conjunto(cur, id_unidade, body.mesas, body.capacidade)
        auditoria.registrar(cur, ctx.id_usuario, "mesa_conjunto", r["id"], "criar", depois=r)
    return {"id": r["id"], "capacidade": r["capacidade"],
            "message": f"Conjunto criado — acomoda {r['capacidade']}"}


@router.put("/conjuntos/{id_conjunto}")
def atualizar_conjunto(id_conjunto: int, body: ConjuntoUpdate,
                       ctx: Contexto = Depends(_CONFIGURAR)) -> dict:
    """Muda quantas pessoas o conjunto acomoda. As mesas não mudam: outro grupo
    de mesas é outro conjunto."""
    with get_cursor() as cur:
        id_unidade = _unidade(cur, ctx)
        cur.execute(
            "UPDATE mesa_conjuntos SET capacidade = %s WHERE id = %s AND id_unidade = %s",
            (body.capacidade, id_conjunto, id_unidade))
        if not cur.rowcount:
            raise HTTPException(status_code=404, detail="Conjunto não encontrado")
        auditoria.registrar(cur, ctx.id_usuario, "mesa_conjunto", id_conjunto, "atualizar",
                            depois={"capacidade": body.capacidade})
    return {"message": f"Conjunto atualizado — acomoda {body.capacidade}"}


@router.delete("/conjuntos/{id_conjunto}")
def excluir_conjunto(id_conjunto: int, ctx: Contexto = Depends(_CONFIGURAR)) -> dict:
    """Desfaz o conjunto. As mesas ficam; reserva já marcada nele não muda (ela
    aponta para as MESAS, não para o conjunto)."""
    with get_cursor() as cur:
        id_unidade = _unidade(cur, ctx)
        cur.execute("DELETE FROM mesa_conjuntos WHERE id = %s AND id_unidade = %s",
                    (id_conjunto, id_unidade))
        if not cur.rowcount:
            raise HTTPException(status_code=404, detail="Conjunto não encontrado")
        auditoria.registrar(cur, ctx.id_usuario, "mesa_conjunto", id_conjunto, "excluir")
    return {"message": "Conjunto desfeito"}


@router.put("/salao/planta")
def gravar_planta(body: PlantaDoSalao, ctx: Contexto = Depends(_CONFIGURAR)) -> dict:
    """Grava a posição das mesas na planta — todas as mexidas de uma vez.

    ⚠️ **Só desenho**: não toca lugares, junta nem situação, e a disponibilidade
    não lê posição. Por isso não passa pela conferência do teto.
    ⚠️ **Tudo ou nada**: uma mesa que não é desta loja recusa o corpo inteiro
    (404), em vez de gravar metade da planta e deixar a outra onde estava.
    """
    # Repetida no corpo, vale a última — é o que a pessoa viu ao soltar.
    posicoes = {p.id: p for p in body.posicoes}
    with get_cursor() as cur:
        id_unidade = _unidade(cur, ctx)
        cur.execute("SELECT id FROM mesas WHERE id_unidade = %s AND id = ANY(%s)",
                    (id_unidade, list(posicoes)))
        if len(cur.fetchall()) != len(posicoes):
            raise HTTPException(status_code=404, detail="Mesa não encontrada")
        for p in posicoes.values():
            cur.execute("UPDATE mesas SET pos_x = %s, pos_y = %s WHERE id = %s AND id_unidade = %s",
                        (p.pos_x, p.pos_y, p.id, id_unidade))
        auditoria.registrar(cur, ctx.id_usuario, "salao", None, "planta",
                            depois={"mesas": len(posicoes)})
    n = len(posicoes)
    return {"message": f"Planta salva — {n} mesa{'' if n == 1 else 's'} posicionada{'' if n == 1 else 's'}"}


@router.delete("/mesas/{id_mesa}")
def excluir_mesa(id_mesa: int, ctx: Contexto = Depends(_CONFIGURAR)) -> dict:
    """Apaga a mesa — enquanto ninguém tiver sentado nela.

    🔑 **Quem GARANTE é o banco; quem EXPLICA é esta rota.** O `ON DELETE
    RESTRICT` de `reserva_mesas` (migração 070) recusa apagar mesa que já
    hospedou reserva — e essa era a promessa feita na 069. Só que a recusa do
    Postgres chega como **500 com texto de banco**: a bateria do navegador
    quebrou inteira num `Internal Server Error` ao tentar limpar o salão.
    ⚠️ **Perguntar antes não substitui a chave estrangeira, e nem tenta**: a
    trava continua sendo do banco (é ela que não envelhece quando alguém criar
    outra tabela apontando para `mesas`). O que a pergunta acrescenta é a frase
    em português, exatamente como `_recusar_nome_repetido` faz com o índice
    único.
    """
    with get_cursor() as cur:
        id_unidade = _unidade(cur, ctx)
        _exige(cur, "mesas", id_mesa, id_unidade, "Mesa não encontrada")
        cur.execute(
            """SELECT count(*) AS n, min(r.data) AS primeira, max(r.data) AS ultima
                 FROM reserva_mesas rm JOIN reservas r ON r.id = rm.id_reserva
                WHERE rm.id_mesa = %s""",
            (id_mesa,),
        )
        historia = cur.fetchone()
        if historia["n"]:
            raise HTTPException(
                status_code=409,
                detail=(f"Esta mesa já recebeu {historia['n']} reserva(s), de "
                        f"{historia['primeira']:%d/%m/%Y} a {historia['ultima']:%d/%m/%Y}. "
                        "Apagá-la levaria junto a resposta para onde aquelas pessoas "
                        "sentaram — desative a mesa: ela sai da disponibilidade e o "
                        "histórico fica."),
            )
        # ⚠️ **O conjunto que perde uma mesa deixa de existir**: "05 + 06 + 07
        # acomoda 12" sem a 07 não é um conjunto de 8 — é um número que ninguém
        # informou. O `ON DELETE CASCADE` tiraria só o item e deixaria o resto
        # valendo 12 com duas mesas.
        cur.execute(
            """DELETE FROM mesa_conjuntos WHERE id IN
                 (SELECT id_conjunto FROM mesa_conjunto_itens WHERE id_mesa = %s)""",
            (id_mesa,))
        cur.execute("DELETE FROM mesas WHERE id = %s AND id_unidade = %s",
                    (id_mesa, id_unidade))
        auditoria.registrar(cur, ctx.id_usuario, "mesa", id_mesa, "excluir")
    return {"message": "Mesa excluída"}
