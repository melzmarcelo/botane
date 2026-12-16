"""Quem reserva pelo site: achar pelo telefone, cadastrar, e conter abuso.

🔑 **Pedido do dono (21/09/2026):** *"para a realização de reserva, precisamos de
um cadastro simples do usuário. Clica em Reserve sua Mesa, abre uma tela com o
número do telefone; caso não tenha cadastrada, realiza o cadastro com Nome,
telefone, gênero e cidade."*

⚠️ **Este é o primeiro lugar do sistema onde a INTERNET grava.** Todo o resto do
que o público alcança (`routers/publico.py`) só lê o que a casa já publicou. Uma
rota que cria registro muda o problema: não basta cuidar do que sai, é preciso
cuidar de quanto entra. É o item que o esboço de Reservas deixou anotado como
pendência desde o começo — *"conter abuso: uma rota pública que CRIA registro
precisa de limite por telefone e por origem, senão o salão amanhece lotado de
reservas que ninguém fez."*
"""

import hashlib
import re
import unicodedata

from datetime import date

from fastapi import HTTPException

from database import get_cursor

from relogio import hoje_da_casa
from services import termo_consentimento as termo

GENEROS = ("FEMININO", "MASCULINO", "OUTRO", "NAO_INFORMADO")

# 🔑 **Os dois limites respondem a ataques diferentes**, e por isso são dois.
# O do telefone contém quem usa o site como devia e exagera (ou quem marca em
# todos os horários "para decidir depois"); o da origem contém o roteiro que
# inventa um telefone novo a cada requisição, para quem o primeiro limite não
# existe.
RESERVAS_ATIVAS_POR_TELEFONE = 3

_NOME_NAO_CONFERE = ("Já temos um cadastro neste telefone, mas o nome não confere. "
                     "Confira como você se cadastrou, ou fale com a casa.")
TENTATIVAS_POR_HORA = 20


def so_digitos(v: str | None) -> str:
    """O telefone como ele é guardado: só números.

    ⚠️ **Normalizar é o que faz o cadastro ser ACHADO.** "(47) 99910-5033" e
    "47999105033" são a mesma pessoa; guardar como veio faria a pessoa se
    recadastrar a cada reserva, e a casa ficaria com três fichas dela — cada uma
    com parte do histórico.
    """
    return "".join(c for c in str(v or "") if c.isdigit())


def sem_o_55(telefone: str | None) -> str:
    """Só dígitos e SEM o código do país: "+55 (47) 99910-5033" → "47999105033".

    🔑 **Pedido do dono (07/12/2026):** *"os novos cadastros devem ser cadastrados com DDD + número, mas caso tenha
    informado um com 13 números, gravar sem o 55"*. O celular preenchia "+55…" sozinho (`autocomplete="tel"`) e,
    desde 05/12, 7 cadastros entraram com o 55 — 4 deles duplicando quem já existia sem ele (migração 196 juntou).
    ⚠️ Só tira o 55 de 12 ou 13 dígitos: "55 9xxxx-xxxx" (11) é DDD 55 (RS), não o país.
    """
    d = so_digitos(telefone)
    if len(d) in (12, 13) and d.startswith("55"):
        d = d[2:]
    return d


def telefone_valido(telefone: str) -> str:
    """O telefone aparado (sem o 55), ou 422 dizendo o que falta.

    ⚠️ **Dez ou onze dígitos**, que é DDD + número no Brasil. Aceitar menos deixa
    entrar engano de digitação que a casa só descobre ao ligar; aceitar muito
    mais deixa entrar lixo de roteiro. Com o 55 na frente (12/13), ele sai.
    """
    d = sem_o_55(telefone)
    if not 10 <= len(d) <= 11:
        raise HTTPException(
            status_code=422,
            detail="Confira o telefone: só o DDD e o número, como (47) 99910-5033.",
        )
    return d


def _sem_acento(s: str) -> str:
    sem = unicodedata.normalize("NFKD", s or "")
    return "".join(c for c in sem if not unicodedata.combining(c))


def _primeiro_nome(nome: str) -> str:
    limpo = re.sub(r"\s+", " ", _sem_acento(nome or "").strip().lower())
    return limpo.split(" ")[0] if limpo else ""


def dica_do_nome(nome: str) -> str:
    """O nome mascarado: primeira letra de cada parte, como "M••• S•••".

    🔑 **Decisão do dono (21/09/2026)**, entre mostrar o nome e confirmá-lo: a
    tela CONFIRMA, não revela.
    ⚠️ **Sem isto o site vira uma consulta aberta de telefone→nome.** A rota não
    tem login nenhum na frente: quem quisesse bastaria digitar números em
    sequência e colher o dono de cada um. A dica é o suficiente para a pessoa
    reconhecer o próprio cadastro e insuficiente para alguém descobrir o alheio.
    """
    partes = [p for p in re.split(r"\s+", (nome or "").strip()) if p]
    return " ".join(p[0].upper() + "•" * max(len(p) - 1, 1) for p in partes[:3])


# 🔑 **O cliente é da CASA, não da loja** (migração 087, pedido do dono 24/09/2026:
# *"o cadastro de cliente seria o mesmo"*). As buscas daqui são só pelo telefone;
# `id_unidade` continua nos parâmetros porque é a loja onde um cadastro NOVO nasce
# — e é por loja que continuam o limite de reservas e as tentativas.
def procurar(cur, id_unidade: int, telefone: str) -> dict:
    """Existe cadastro para este telefone? Sem dizer de quem é.

    ⚠️ **A resposta é a MESMA forma nos dois casos** (um booleano e uma dica que
    pode ser nula). Uma resposta 404 para telefone desconhecido e 200 para
    conhecido diria a mesma coisa que mostrar o nome, só que pelo código de
    status.
    """
    cur.execute(
        """SELECT nome FROM reserva_clientes
            WHERE telefone = %s""",
        (telefone,),
    )
    achado = cur.fetchone()
    return {
        "cadastrado": bool(achado),
        "dica": dica_do_nome(achado["nome"]) if achado else None,
        # 🔑 **O primeiro nome, para o site cumprimentar** (24/09/2026). Com a
        # identificação só pelo telefone, é o que diz à pessoa "é você mesmo".
        # ⚠️ Só o PRIMEIRO: o sobrenome não ajuda a saudação e completaria a
        # consulta telefone→pessoa que a dica existia para evitar.
        "nome": _primeiro_nome_exibido(achado["nome"]) if achado else None,
    }


def _primeiro_nome_exibido(nome: str) -> str:
    partes = (nome or "").strip().split()
    return partes[0].capitalize() if partes else ""


def conferir(cur, id_unidade: int, telefone: str, nome: str | None = None) -> dict | None:
    """O cadastro deste telefone. Sem cadastro, None.

    🔑 **O telefone basta** (pedido do dono, 24/09/2026). O nome, SE vier, ainda é
    conferido — mandar um nome errado continua sendo recusado.

    ⚠️ **Nome que não confere é 409, com a MESMA frase de `resolver`** — é a
    mesma prova, e duas frases para ela ensinariam qual das portas é mais frouxa.
    """
    cur.execute(
        """SELECT id, nome FROM reserva_clientes
            WHERE telefone = %s""",
        (telefone,),
    )
    achado = cur.fetchone()
    if not achado:
        return None
    if nome and _primeiro_nome(nome) != _primeiro_nome(achado["nome"]):
        raise HTTPException(status_code=409, detail=_NOME_NAO_CONFERE)
    return dict(achado)


def marcar_tentativa(cur, id_unidade: int, origem: str | None) -> None:
    """Conta mais uma batida nesta porta, e recusa quando passa do limite.

    ⚠️ **O que se guarda é o HASH da origem.** Contar quantas vieram do mesmo
    lugar não exige saber qual lugar é, e endereço de visitante é dado pessoal
    que a casa não tem por que acumular.
    ⚠️ **Sem origem identificável, a contagem cai num balde só** (`"?"`): um
    proxy que esconde todo mundo faz o limite ficar mais apertado para todos, e
    isso é melhor do que não ter limite nenhum.
    🔴 **A batida grava na SUA PRÓPRIA transação, não na de quem chamou** (11/11/2026).
    Gravada no `cur` da rota, ela era desfeita junto com qualquer recusa que viesse depois
    (404 "reserva não encontrada", 404 "sem cadastro", 409 "sem mesa"): justamente as
    tentativas que uma varredura faz nunca contavam. Provado na base local: 30 cancelamentos
    de reserva inexistente seguidos, nenhum 429. É a mesma lição de `confirmar_codigo`.
    O `cur` fica na assinatura para não mexer nos doze chamadores.
    """
    marca = hashlib.sha256((origem or "?").encode()).hexdigest() if origem else "?"
    with get_cursor() as proprio:
        proprio.execute(
            """SELECT count(*) AS n FROM reserva_tentativas
                WHERE id_unidade = %s AND origem = %s AND em > now() - interval '1 hour'""",
            (id_unidade, marca),
        )
        cheio = proprio.fetchone()["n"] >= TENTATIVAS_POR_HORA
        if not cheio:
            proprio.execute(
                "INSERT INTO reserva_tentativas (id_unidade, origem) VALUES (%s, %s)",
                (id_unidade, marca),
            )
    if cheio:
        raise HTTPException(
            status_code=429,
            detail="Muitas tentativas em pouco tempo. Tente de novo daqui a pouco.",
        )


def _recusar_telefone_cheio(cur, id_unidade: int, telefone: str) -> None:
    """Um telefone só segura algumas mesas de cada vez.

    🔑 **É o limite que protege o SALÃO**, não o servidor: sem ele, uma pessoa
    marca todos os horários do sábado "para decidir depois" e a casa recusa
    clientes de verdade a noite inteira.
    ⚠️ **Conta só o que está VIVO e à frente.** Reserva cancelada não ocupa nada,
    e a de semana passada já aconteceu — somá-las faria o cliente fiel ser
    barrado justamente por ser fiel.
    """
    cur.execute(
        """SELECT count(*) AS n FROM reservas
            WHERE id_unidade = %s AND telefone = %s
              AND status IN ('PENDENTE', 'CONFIRMADA')
              AND data >= current_date""",
        (id_unidade, telefone),
    )
    if cur.fetchone()["n"] >= RESERVAS_ATIVAS_POR_TELEFONE:
        raise HTTPException(
            status_code=429,
            detail=(f"Este telefone já tem {RESERVAS_ATIVAS_POR_TELEFONE} reservas em "
                    "aberto. Para marcar outra, fale com a casa."),
        )


def _nascimento_valido(nascimento: date | None) -> date | None:
    """A data de nascimento, se plausível. Nula passa: é "não informou".

    ⚠️ **Futuro e antes de 1900 são engano de digitação**, não gente: o seletor
    de data do celular começa no ano corrente, e um toque a menos grava "2026".
    Aceitar isso poria um recém-nascido na lista de aniversariantes.
    """
    if nascimento and (nascimento > hoje_da_casa() or nascimento.year < 1900):
        raise HTTPException(status_code=422, detail="Confira a data de nascimento.")
    return nascimento


def resolver(cur, id_unidade: int, corpo, exige_completo: bool) -> dict:
    """O cliente de uma RESERVA: confere o limite do telefone e identifica.

    ⚠️ **O limite de reservas em aberto é só daqui.** Quem se identifica para abrir
    o catálogo (`identificar`) não está segurando mesa nenhuma.
    """
    telefone = telefone_valido(corpo.telefone)
    _recusar_telefone_cheio(cur, id_unidade, telefone)
    return identificar(cur, id_unidade, corpo, exige_completo)


def identificar(cur, id_unidade: int, corpo, exige_completo: bool) -> dict:
    """Quem é esta pessoa: o cadastro que já existe, ou um novo.

    🔑 **Uma identificação só, para a reserva e para o catálogo** (pedido do dono,
    24/09/2026: *"adicionar a validação do cliente ao acessar o catálogo"*). Duas
    portas de cadastro divergiriam na primeira regra nova — e a pessoa que se
    cadastrou para ver o cardápio já é conhecida quando vai reservar.

    🔑 **O nome é o que prova que o telefone é seu**, neste nível. Não há login,
    e não há código por WhatsApp (que exigiria Business API, provedor e modelo
    aprovado — justamente o que o site evitou ao usar só o link `wa.me`). Quem
    digita um telefone alheio precisa saber o nome de quem o tem; quem sabe o
    nome e o telefone já sabe as duas coisas que a reserva revelaria.

    ⚠️ **Confere só o PRIMEIRO nome, sem acento e sem caixa.** Exigir "Maria
    Eduarda da Silva Santos" idêntico ao que ela digitou meses atrás faria a
    dona do cadastro ser recusada no próprio telefone — e a saída dela seria se
    cadastrar de novo, que é o que o índice único impede.
    """
    telefone = telefone_valido(corpo.telefone)
    nascimento = _nascimento_valido(getattr(corpo, "nascimento", None))
    aceitou = bool(getattr(corpo, "aceite_termo", False))
    # 🔑 197 (pedido do dono, 07/12/2026: "podemos fazer uma busca fixa"): a cidade vem da LISTA OFICIAL. O texto
    # ("blumenau", "Blumenau/SC") vira a cidade da lista com o código do IBGE; fora da lista, 422 dizendo o que fazer.
    cidade_ok = None
    if (getattr(corpo, "cidade", None) or "").strip():
        from services import entrega
        cidade_ok = entrega.cidade_pelo_nome(cur, corpo.cidade)
        if not cidade_ok:
            raise HTTPException(status_code=422,
                                detail="Escolha a cidade na lista (comece a digitar e toque no nome).")

    cur.execute(
        """SELECT id, nome, genero, cidade FROM reserva_clientes
            WHERE telefone = %s""",
        (telefone,),
    )
    achado = cur.fetchone()

    if achado:
        # ⚠️ Só confere o nome que VEIO: desde 24/09 o site não o pede a quem
        # já tem cadastro (pedido do dono). Nome mandado e errado é recusado.
        if corpo.nome and _primeiro_nome(corpo.nome) != _primeiro_nome(achado["nome"]):
            raise HTTPException(status_code=409, detail=_NOME_NAO_CONFERE)
        # 🔑 **Cidade e gênero podem ser COMPLETADOS numa visita seguinte**, se o
        # cadastro antigo não os tiver. ⚠️ Mas o que já está preenchido não é
        # sobrescrito pelo que a tela mandar: quem corrigiu a cidade pelo balcão
        # não pode perder a correção porque o site reenviou o valor antigo.
        cur.execute(
            """UPDATE reserva_clientes
                  SET genero = COALESCE(genero, %s),
                      id_cidade = CASE WHEN cidade IS NULL THEN %s ELSE id_cidade END,
                      cidade = COALESCE(cidade, %s),
                      nascimento = COALESCE(nascimento, %s),
                      termo_aceito_em = CASE WHEN %s AND termo_versao IS DISTINCT FROM %s
                                             THEN now() ELSE termo_aceito_em END,
                      termo_versao = CASE WHEN %s THEN %s ELSE termo_versao END,
                      atualizado_em = now()
                WHERE id = %s""",
            (corpo.genero, cidade_ok["id"] if cidade_ok else None, cidade_ok["nome"] if cidade_ok else None,
             nascimento, aceitou, termo.VERSAO, aceitou, termo.VERSAO, achado["id"]),
        )
        return {"id": achado["id"], "nome": achado["nome"], "telefone": telefone,
                "novo": False}

    # ⚠️ **O que o cadastro novo exige sai da CONFIGURAÇÃO da loja**
    # (`reserva_config.cadastro_completo`), não do código. A casa que só quer o
    # nome desliga a caixa e o site para de perguntar o resto.
    if exige_completo:
        faltando = []
        if not corpo.genero:
            faltando.append("gênero")
        if not cidade_ok:
            faltando.append("cidade")
        if not nascimento:
            faltando.append("data de nascimento")
        if faltando:
            raise HTTPException(
                status_code=422,
                detail=f"Para o primeiro cadastro, informe também: {', '.join(faltando)}.",
            )
    # ⚠️ Sem cadastro, o nome é o mínimo: é por ele que a casa chama a pessoa.
    if not (corpo.nome or "").strip():
        raise HTTPException(status_code=422, detail="Diga seu nome para o cadastro.")
    # 🔑 **Sem o aceite do termo, o cadastro não nasce** (pedido do dono,
    # 24/09/2026: *"para seguir o cadastro é necessário ter marcado"*). ⚠️ Conferido
    # AQUI e não só na tela: a caixa marcada no navegador não prova nada.
    if not aceitou:
        raise HTTPException(
            status_code=422,
            detail="Para se cadastrar, marque que está de acordo com o termo de consentimento.")
    if corpo.genero and corpo.genero not in GENEROS:
        raise HTTPException(status_code=422, detail="Gênero inválido.")

    # 🔑 **`ON CONFLICT` em vez de "perguntar e depois inserir".** Duas abas do
    # mesmo celular tocando "cadastrar" ao mesmo tempo passam as duas pela
    # consulta acima; quem decide é o índice único, como manda a regra 8.
    cur.execute(
        """INSERT INTO reserva_clientes (id_unidade, telefone, nome, genero, cidade, id_cidade,
                                         nascimento, termo_aceito_em, termo_versao)
           VALUES (%s, %s, %s, %s, %s, %s, %s, now(), %s)
           ON CONFLICT (telefone) DO UPDATE SET atualizado_em = now()
           RETURNING id, nome""",
        (id_unidade, telefone, corpo.nome.strip(), corpo.genero,
         cidade_ok["nome"] if cidade_ok else None, cidade_ok["id"] if cidade_ok else None,
         nascimento, termo.VERSAO),
    )
    novo = cur.fetchone()
    return {"id": novo["id"], "nome": novo["nome"], "telefone": telefone, "novo": True}


#: 🔑 07/12/2026 (pedido do dono: "colocar ordenações, para vermos quem são os últimos cadastrados, filtros"). A
#: chave que a tela manda → a expressão do ORDER BY. ⚠️ Lista FECHADA: o texto nunca vem da URL para o SQL.
ORDENS_DA_LISTA = {
    "nome": "lower(c.nome)",
    "cadastro": "c.criado_em",
    "ultima": "r.ultima",
    "reservas": "coalesce(r.reservas, 0)",
    "acesso": "a.ultimo_acesso",
    "fidelidade": "(SELECT count(*) FROM fidelidade_checkins f WHERE f.id_cliente = c.id AND f.id_premio IS NULL)",
    # O próximo aniversário primeiro: "0MMDD" para quem ainda faz este ano, "1MMDD" para quem já fez (vai para o fim).
    # ⚠️ Texto, não data: 29/02 não existe em todo ano, e `make_date` estouraria.
    "aniversario": "(CASE WHEN c.nascimento IS NULL THEN NULL "
                   "WHEN to_char(c.nascimento, 'MMDD') >= to_char(current_date, 'MMDD') "
                   "THEN '0' || to_char(c.nascimento, 'MMDD') ELSE '1' || to_char(c.nascimento, 'MMDD') END)",
}


def consulta_da_lista(busca: str | None, filtros: dict | None = None, ordem: str = "nome",
                      direcao: str = "asc") -> tuple[str, list]:
    """Os clientes cadastrados, para o grid do Portal de Clientes — SEM `LIMIT`.

    🔑 **Pedido do dono (24/09/2026):** *"dentro do Portal do Cliente, criar o menu
    e a página para listar os clientes cadastrados, em grid paginado padrão."*
    ⚠️ **A rede inteira, não a loja do seletor**: desde a 087 o cadastro é UM (o
    telefone é único), e quem se cadastrou na matriz é o mesmo cliente na filial.
    A coluna `loja` diz onde ele nasceu.
    ⚠️ Sem `LIMIT`: quem corta é `paginacao.pagina`, que conta o total com o
    mesmo texto.
    """
    onde, params = [], []
    termo_busca = (busca or "").strip()
    if termo_busca:
        digitos = so_digitos(termo_busca)
        # Busca por nome (sem caixa) OU pelos dígitos do telefone —
        # quem procura "99910" não sabe como o número foi gravado.
        if digitos and len(digitos) >= 3:
            onde.append("(c.nome ILIKE %s OR c.telefone LIKE %s)")
            params += [f"%{termo_busca}%", f"%{digitos}%"]
        else:
            onde.append("c.nome ILIKE %s")
            params.append(f"%{termo_busca}%")
    f = filtros or {}
    # 🔑 Os filtros (07/12/2026). Cada um é opcional e se soma aos outros (E).
    if f.get("origem") == "site":
        onde.append("c.origem IS NULL AND c.importado_de IS NULL")
    elif f.get("origem") == "leadsfood":
        onde.append("c.importado_de IS NOT NULL")
    if f.get("loja"):
        onde.append("c.id_unidade = %s")
        params.append(int(f["loja"]))
    if f.get("cadastro_de"):
        onde.append("c.criado_em >= %s::date")
        params.append(f["cadastro_de"])
    if f.get("cadastro_ate"):
        onde.append("c.criado_em < %s::date + 1")
        params.append(f["cadastro_ate"])
    if f.get("reservas") == "com":
        onde.append("coalesce(r.reservas, 0) > 0")
    elif f.get("reservas") == "sem":
        onde.append("coalesce(r.reservas, 0) = 0")
    if f.get("fidelidade") == "com":
        onde.append("EXISTS (SELECT 1 FROM fidelidade_checkins fc WHERE fc.id_cliente = c.id)")
    if f.get("termo") == "aceito":
        onde.append("c.termo_aceito_em IS NOT NULL")
    elif f.get("termo") == "sem":
        onde.append("c.termo_aceito_em IS NULL")
    if f.get("acesso") == "nunca":
        onde.append("a.ultimo_acesso IS NULL")
    elif f.get("acesso") in ("7", "30", "90"):
        onde.append("a.ultimo_acesso >= now() - make_interval(days => %s)")
        params.append(int(f["acesso"]))
    if f.get("aniversario") == "mes":
        onde.append("extract(month FROM c.nascimento) = extract(month FROM current_date)")
    expressao = ORDENS_DA_LISTA.get(ordem, ORDENS_DA_LISTA["nome"])
    sentido = "DESC" if direcao == "desc" else "ASC"
    sql = f"""
        SELECT c.id, c.nome, c.telefone, c.genero, c.cidade, c.nascimento,
               c.criado_em, c.termo_aceito_em, c.termo_versao,
               -- De onde veio e as etiquetas (145, trazidas do LeadsFood).
               c.origem, c.etiquetas, c.importado_de,
               coalesce(u.apelido, u.nome) AS loja,
               coalesce(r.reservas, 0) AS reservas,
               coalesce(r.canceladas, 0) AS canceladas,
               r.ultima, a.ultimo_acesso, coalesce(a.acessos, 0) AS acessos,
               (SELECT count(*) FROM fidelidade_checkins f
                 WHERE f.id_cliente = c.id AND f.id_premio IS NULL) AS no_cartao,
               (SELECT count(*) FROM fidelidade_premios f
                 WHERE f.id_cliente = c.id) AS premios
          FROM reserva_clientes c
          LEFT JOIN unidades u ON u.id = c.id_unidade
          LEFT JOIN LATERAL (
                SELECT count(*) FILTER (WHERE status NOT IN ('CANCELADA', 'NAO_COMPARECEU'))
                           AS reservas,
                       count(*) FILTER (WHERE status IN ('CANCELADA', 'NAO_COMPARECEU'))
                           AS canceladas,
                       max(data) AS ultima
                  FROM reservas WHERE id_cliente = c.id
          ) r ON true
          -- 🔑 195: o último acesso ao app e quantas visitas, pelos aparelhos em que ele se identificou.
          LEFT JOIN LATERAL (
                SELECT max(e.quando) AS ultimo_acesso, count(DISTINCT e.sessao) AS acessos
                  FROM app_visitantes v JOIN app_eventos e ON e.visitante = v.visitante
                 WHERE v.id_cliente = c.id
          ) a ON true
         {"WHERE " + " AND ".join(onde) if onde else ""}
         ORDER BY {expressao} {sentido} NULLS LAST, lower(c.nome), c.id"""
    return sql, params


def aceitar_termo(cur, id_cliente: int) -> None:
    """Registra o aceite da versão EM VIGOR do termo.

    ⚠️ **Guarda a versão mais recente aceita**, com a data dela: quem aceitou a
    "2026-09-24" e depois a "2026-09-24.2" (fidelidade) fica com a segunda. A
    auditoria de quem aceitou o quê fica no `auditoria` de quem chama.
    """
    cur.execute(
        """UPDATE reserva_clientes
              SET termo_aceito_em = now(), termo_versao = %s, atualizado_em = now()
            WHERE id = %s AND termo_versao IS DISTINCT FROM %s""",
        (termo.VERSAO, id_cliente, termo.VERSAO),
    )


# ---------------------------------------------------------------------------
# "Meus dados" no app (15/12/2026, pedido do dono: "um avatar pequeno no topo, que abre um menu para o cliente
# completar o nome, ajustar a data de nascimento e adicionar endereço")
# ---------------------------------------------------------------------------
# ⚠️ **O telefone sozinho abre esta porta** (decisão de 24/09/2026). Por isso a regra é "completar, nunca revelar nem
# trocar a pessoa": a resposta nunca traz o nome inteiro nem a data (só se existem), o nome novo tem de COMEÇAR pelo
# mesmo primeiro nome do cadastro, e toda troca fica na auditoria com o antes e o depois (entidade `reserva_cliente`,
# ações `site_completar_nome`/`site_nascimento`, sem usuário). Trocar o primeiro nome é com a casa.

def perfil_do_site(cur, cliente: dict) -> dict:
    cur.execute("SELECT nome, nascimento FROM reserva_clientes WHERE id = %s", (cliente["id"],))
    c = cur.fetchone()
    partes = (c["nome"] or "").split()
    return {"nome": _primeiro_nome_exibido(c["nome"]), "nome_completo": len(partes) > 1,
            "tem_nascimento": c["nascimento"] is not None}


def ajustar_pelo_site(cur, id_unidade: int, cliente: dict, nome: str | None, nascimento) -> dict:
    import auditoria
    cur.execute("SELECT nome, nascimento FROM reserva_clientes WHERE id = %s FOR UPDATE", (cliente["id"],))
    atual = cur.fetchone()
    mudou = []
    novo_nome = re.sub(r"\s+", " ", (nome or "").strip())
    if novo_nome and novo_nome != atual["nome"]:
        if len(novo_nome) < 2:
            raise HTTPException(status_code=422, detail="Confira o nome.")
        if _primeiro_nome(novo_nome) != _primeiro_nome(atual["nome"]):
            raise HTTPException(status_code=409, detail=(
                "Aqui dá para completar o nome, mantendo o primeiro nome do cadastro. "
                "Para trocar o primeiro nome, fale com a casa."))
        cur.execute("UPDATE reserva_clientes SET nome = %s, atualizado_em = now() WHERE id = %s",
                    (novo_nome, cliente["id"]))
        auditoria.registrar(cur, None, "reserva_cliente", cliente["id"], "site_completar_nome",
                            antes={"nome": atual["nome"]}, depois={"nome": novo_nome}, id_unidade=id_unidade)
        mudou.append("nome")
    if nascimento is not None:
        nascimento = _nascimento_valido(nascimento)
        # 🔑 (16/12/2026, varredura) Data já gravada NÃO se troca pelo site: basta o telefone para chegar aqui
        # (decisão de 24/09), e trocar a data de outra pessoa daria a ela — ou a quem tem o telefone — o prêmio de
        # aniversário fora do dia. Completar a que falta continua livre; corrigir é com a casa, no sistema.
        if atual["nascimento"] and nascimento != atual["nascimento"]:
            raise HTTPException(status_code=409, detail=(
                "A data de nascimento já está no cadastro. Para corrigir, fale com a casa."))
        if nascimento != atual["nascimento"]:
            cur.execute("UPDATE reserva_clientes SET nascimento = %s, atualizado_em = now() WHERE id = %s",
                        (nascimento, cliente["id"]))
            auditoria.registrar(
                cur, None, "reserva_cliente", cliente["id"], "site_nascimento",
                antes={"nascimento": atual["nascimento"].isoformat() if atual["nascimento"] else None},
                depois={"nascimento": nascimento.isoformat()}, id_unidade=id_unidade)
            mudou.append("nascimento")
    return {**perfil_do_site(cur, cliente),
            "message": "Dados atualizados." if mudou else "Nada mudou."}
