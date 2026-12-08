"""O que as suítes de fumaça precisam ter antes de testar o que testam.

Base recém-instalada — ou recém-limpa pelo `limpar_dados.py` — não tem local de
estoque nem setor. Sem local, nenhum movimento entra; sem setor, o relatório por
grupo não tem grupo. Supor que existem fazia a suíte quebrar num ponto que não
tem nada a ver com o que ela prova, e escondia o resultado de tudo o mais.

Cada suíte **garante** o que precisa, do mesmo jeito que já cria os próprios
produtos. Rodar contra uma instalação virgem passou a ser parte do contrato.
"""

import sys
from datetime import date, timedelta

# Redirecionar a saída para arquivo troca o console (cp1252 aqui) por uma
# codificação que não tem o sinal de menos tipográfico e outros. A suíte morria
# ao IMPRIMIR o resultado, depois de já ter testado tudo — e o relatório se
# perdia inteiro por causa de um caractere de rótulo.
for _saida in (sys.stdout, sys.stderr):
    try:
        _saida.reconfigure(errors="replace")
    except (AttributeError, ValueError):  # pragma: no cover - saída redirecionada
        pass


def garantir_local(chamar, token) -> dict:
    """O local principal, criando um se não houver nenhum.

    Devolve o registro completo (e não o `{id, message}` do POST): quem chama
    costuma precisar de `principal` e `nome` também.
    """
    st, locais = chamar("GET", "/locais", token=token)
    if locais:
        return next((l for l in locais if l["principal"]), locais[0])
    # Sem `principal`: é o servidor que elege o primeiro local da loja, e é esse
    # caminho — o de quem não marca a caixinha — que precisa ser exercitado.
    chamar("POST", "/locais", {"nome": "Estoque seco", "tipo": "SECO"}, token=token)
    st, locais = chamar("GET", "/locais", token=token)
    return next((l for l in locais if l["principal"]), locais[0])


def garantir_locais(chamar, token, quantos: int = 2) -> list[dict]:
    """Pelo menos `quantos` locais — para transferência, que precisa de dois.

    Não manda `principal`: **de propósito**. O helper marcava a caixinha no
    primeiro local, coisa que quem cadastra "Balcão" não faz, e por isso
    nenhuma suíte passava pelo caminho de quem não marca. Quem elege o
    principal é o servidor, no primeiro local da loja.
    """
    st, locais = chamar("GET", "/locais", token=token)
    faltam = quantos - len(locais or [])
    for i in range(faltam):
        chamar("POST", "/locais",
               {"nome": f"Local {len(locais or []) + i + 1}", "tipo": "SECO"},
               token=token)
    st, locais = chamar("GET", "/locais", token=token)
    return locais


def garantir_setores(chamar, token, quantos: int = 2) -> list[dict]:
    """Pelo menos `quantos` setores — o CMV por grupo precisa de mais de um
    para provar que cada grupo fica com o seu."""
    st, setores = chamar("GET", "/setores", token=token)
    existentes = {(s["nome"] or "").lower() for s in (setores or [])}
    # Pula o nome que já está lá: repetir é 409 agora (antes era 500), e o
    # helper ficaria sem criar nada achando que criou.
    padrao = [n for n in ("Cozinha", "Bar", "Confeitaria", "Salão")
              if n.lower() not in existentes]
    for i in range(max(0, quantos - len(setores or []))):
        if i < len(padrao):
            chamar("POST", "/setores", {"nome": padrao[i], "ordem": i}, token=token)
    st, setores = chamar("GET", "/setores", token=token)
    return setores


def garantir_categorias(chamar, token, quantos: int = 2) -> list[dict]:
    """Pelo menos `quantos` categorias — a base nova não traz nenhuma."""
    st, categorias = chamar("GET", "/categorias", token=token)
    existentes = {(c["nome"] or "").lower() for c in (categorias or [])}
    padrao = [n for n in ("Mercearia", "Laticínios", "Hortifrúti", "Bebidas", "Descartáveis",
                          "Carnes", "Padaria", "Limpeza")
              if n.lower() not in existentes]
    for i in range(max(0, quantos - len(categorias or []))):
        if i < len(padrao):
            chamar("POST", "/categorias", {"nome": padrao[i], "tipo": "INSUMO"}, token=token)
    st, categorias = chamar("GET", "/categorias", token=token)
    return categorias


def garantir_fornecedor(chamar, token, nome: str, cnpj: str) -> int:
    """O fornecedor do cenário, reaproveitando o que já existir com aquele CNPJ.

    A busca é pelo **CNPJ**, não pelo nome: o CNPJ é a chave única no banco, e
    procurar por nome já falhou quando o importador simulado do Omie criou um
    fornecedor com o mesmo documento e outro nome — a suíte não achava, tentava
    criar e levava 409.
    """
    digitos = "".join(c for c in cnpj if c.isdigit())
    st, achados = chamar("GET", f"/fornecedores?incluir_inativos=true&busca={digitos}",
                         token=token)
    existente = next(
        (f for f in (achados or [])
         if "".join(c for c in (f.get("cnpj") or "") if c.isdigit()) == digitos),
        None,
    )
    if existente:
        chamar("PUT", f"/fornecedores/{existente['id']}", {"ativo": True}, token=token)
        return existente["id"]

    st, r = chamar("POST", "/fornecedores", {"nome": nome, "cnpj": cnpj}, token=token)
    if r.get("id"):
        return r["id"]
    # 409: alguém criou entre a busca e o POST, ou o CNPJ está com outro nome.
    st, achados = chamar("GET", f"/fornecedores?incluir_inativos=true&busca={digitos}",
                         token=token)
    return (achados or [{}])[0].get("id")


def garantir_cozinha(chamar, token, email: str = "smoke.cozinha@botane.com.br",
                     senha: str = "smoke12345") -> str | None:
    """O usuário de Cozinha das suítes, criado se não existir. Devolve o token dele.

    Várias suítes só REATIVAVAM o usuário quando ele já estava lá. Numa base
    recém-instalada ele não está, o login falhava com 401 e as checagens de
    permissão passavam a comparar 401 com 403 — testando outra coisa.

    ⚠️ **`limite=500` não é zelo: sem ele a busca deixou de achar o usuário**
    (09/09/2026). `GET /usuarios` traz 100 por padrão, ordenados por
    `ativo DESC, nome` — e o usuário das suítes fica INATIVO entre as rodadas,
    porque `smoke_fundacao` o exclui no fim (exclusão de usuário é lógica). Com
    a base acumulando 148 inativos de rodadas anteriores, ele caiu para fora da
    primeira página: a busca não o achava, o POST batia em 409 "já existe", o
    login falhava, e **onze suítes passaram a comparar 401 com 403** — cada uma
    acusando um defeito de permissão que não existia. O sintoma aparece longe da
    causa e cresce sozinho com o tempo, que é o pior tipo.
    """
    st, papeis = chamar("GET", "/papeis", token=token)
    id_cozinha = next((p["id"] for p in (papeis or []) if p["nome"] == "Cozinha"), None)
    if not id_cozinha:
        return None

    # ⚠️ **E 500 também deixou de bastar** (28/09/2026: 1.101 usuários na base de
    # desenvolvimento). O usuário das suítes caiu da primeira página e o login voltou a dar
    # 401 no lugar do 403. Agora percorre as páginas até achar — a lista não tem busca.
    existente = achar_usuario(chamar, token, email)
    if existente:
        chamar("PUT", f"/usuarios/{existente['id']}",
               {"ativo": True, "senha": senha, "papeis": [{"id_papel": id_cozinha}]}, token=token)
    else:
        chamar("POST", "/usuarios",
               {"nome": "Smoke Cozinha", "email": email, "senha": senha,
                "papeis": [{"id_papel": id_cozinha}]}, token=token)

    st, r = chamar("POST", "/auth/login", {"email": email, "senha": senha})
    return r.get("access_token")


def preservar_credenciais(servico: str = "OMIE"):
    """Guarda a linha de integração e devolve a função que a repõe.

    ⚠️ **A suíte grava uma credencial de mentira na MESMA linha onde mora a de
    verdade.** Testar o mascaramento exige salvar uma chave conhecida, e a
    tabela `integracoes` tem uma linha por serviço e loja — então rodar o teste
    apagava a credencial real do cliente. Pior: a API **não devolve** a chave em
    claro (é a regra que protege o segredo), logo não havia como reconfigurar
    sem pedir tudo de novo ao dono da conta.

    A cópia é feita direto no banco pelo mesmo motivo: por fora não passa.

    ⚠️ **A reposição é registrada no `atexit`, não só no fim do roteiro.** Numa
    primeira versão ela era a penúltima linha da suíte — e bastou a suíte
    ESTOURAR no meio (um `KeyError` numa asserção) para a credencial de verdade
    ficar substituída pela de mentira, sem aviso. Guardar e não repor é pior que
    não guardar: dá a sensação de estar protegido. Repor duas vezes não faz mal
    nenhum (é o mesmo valor), então o caminho normal continua chamando também.
    """
    import atexit
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import psycopg2
    from psycopg2.extras import Json, RealDictCursor

    from config import DB_HOST, DB_NAME, DB_PASSWORD, DB_PORT, DB_SSLMODE, DB_USER

    def conectar():
        return psycopg2.connect(host=DB_HOST, port=DB_PORT, user=DB_USER,
                                password=DB_PASSWORD, dbname=DB_NAME, sslmode=DB_SSLMODE)

    with conectar() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(
            "SELECT id, credenciais, modo, ativa FROM integracoes WHERE servico = %s",
            (servico,),
        )
        antes = [dict(r) for r in cur.fetchall()]

    def repor() -> int:
        if not antes:
            return 0
        with conectar() as conn, conn.cursor() as cur:
            for linha in antes:
                cur.execute(
                    """UPDATE integracoes SET credenciais = %s, modo = %s, ativa = %s
                        WHERE id = %s""",
                    (linha["credenciais"], linha["modo"], linha["ativa"], linha["id"]),
                )
            conn.commit()
        return len(antes)

    atexit.register(repor)
    return repor


# As conexões que seguram a trava de cada loja, vivas até o processo terminar.
_travas_da_reserva: dict = {}
TRAVA_DA_RESERVA = 911  # 910 é a da fidelidade; aqui o par é (911, loja)


def travar_a_reserva(unidade: int, conectar, espera_maxima: int = 900) -> None:
    """Uma suíte de cada vez entre a foto e a devolução da reserva da loja.

    🔴 **Duas sessões testando na MESMA base apagaram as 184 reservas importadas do
    LeadsFood** (25/11/2026, descoberto em 01/12). A suíte A apaga as reservas da loja; a B,
    da bateria de outra sessão, fotografa a loja VAZIA; A devolve tudo; B termina depois e
    devolve o vazio por cima. Nenhuma falhou, nada ficou em disco, e as duas "devolveram o
    que encontraram".
    🔑 **Trava de SESSÃO do Postgres, numa conexão só dela**: o banco a solta quando o
    processo termina, inclusive se for morto no meio. Arquivo de trava ficaria para trás.
    ⚠️ Tem de vir ANTES da foto, e só cai com o processo, DEPOIS da devolução do `atexit`:
    soltar quando a suíte chama `repor()` deixaria a devolução repetida do `atexit` passar
    por cima da foto de quem entrou no meio.
    ⚠️ Esgotada a espera, a suíte PARA sem ter tocado em nada.
    ⚠️ Não cobre os roteiros do navegador (`verificar*.mjs`), que não fotografam a loja.
    """
    import time

    if unidade in _travas_da_reserva:
        return
    conn = conectar()
    # Sem transação aberta enquanto segura a trava: "idle in transaction" atrapalha o vacuum.
    conn.autocommit = True
    limite = time.monotonic() + espera_maxima
    avisou = False
    with conn.cursor() as cur:
        while True:
            cur.execute("SELECT pg_try_advisory_lock(%s, %s)", (TRAVA_DA_RESERVA, unidade))
            if cur.fetchone()[0]:
                break
            if time.monotonic() >= limite:
                conn.close()
                raise SystemExit(
                    f"Outra suíte está usando a reserva da loja {unidade} há mais de "
                    f"{espera_maxima} s. Nada foi tocado: espere ela terminar e rode de novo.")
            if not avisou:
                print(f"  .. outra suíte está usando a reserva da loja {unidade}; "
                      "esperando ela terminar", flush=True)
                avisou = True
            time.sleep(1)
    _travas_da_reserva[unidade] = conn


def preservar_reserva(unidade: int):
    """Fotografa a reserva da loja AGORA e a devolve quando a suíte terminar.

    🔑 **A foto só é tirada com a trava da loja na mão** (`travar_a_reserva`): com duas
    sessões testando juntas, uma fotografava a loja vazia da outra e a devolvia assim.

    🔑 **As três suítes de reserva DESMONTAM a casa para testar.** Elas desligam
    o módulo, apagam a semana, apagam salões e mesas e montam o cenário delas —
    e precisam mesmo: metade do que provam é como o sistema se comporta com o
    módulo desligado e com o salão vazio. O problema nunca foi o que elas fazem
    no meio, e sim **o estado que deixavam no fim**: módulo desligado e loja sem
    nada, que era "limpo" só enquanto nenhuma loja usava reserva de verdade.

    ⚠️ **Isto já aconteceu.** No dia em que a loja 1 passou a ter a semana
    cadastrada e o site do cliente lendo dela, uma rodada de bateria apagou a
    configuração da casa — e o sinal foi o site respondendo 404 para a própria
    casa. Quem rodou a bateria não tem como ligar uma coisa à outra.

    É a mesma lição de `preservar_credenciais` e `preservar_logo`: **suíte
    devolve o que encontrou**, e não um estado que ela supõe ser o certo.

    ⚠️ **Registrado no `atexit`**, não no fim do roteiro: foi estourando no meio
    que uma credencial se perdeu de vez, e foi estourando no meio que a reserva
    da loja 1 se perdeu. Repor duas vezes não faz mal — é o mesmo valor.

    ⚠️ **Sem reserva nenhuma também é um estado a devolver**: a loja que chegou
    sem salão sai sem salão, e o módulo volta a desligado.
    """
    import atexit
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import psycopg2
    # ⚠️ `Json` AQUI, e não só em `preservar_credenciais`: a reposição embrulha o `jsonb`
    # dos pedidos com ele, e sem o import ela estourava em TODA rodada (28 a 29/09/2026) —
    # a loja ficava sem a reserva devolvida e só a foto em disco sobrava.
    from psycopg2.extras import Json, RealDictCursor

    from config import DB_HOST, DB_NAME, DB_PASSWORD, DB_PORT, DB_SSLMODE, DB_USER

    def conectar():
        return psycopg2.connect(host=DB_HOST, port=DB_PORT, user=DB_USER,
                                password=DB_PASSWORD, dbname=DB_NAME, sslmode=DB_SSLMODE)

    # 🔑 **A ordem é a das chaves estrangeiras**: apaga-se de baixo para cima e
    # repõe-se de cima para baixo. `reserva_mesas` não tem `id_unidade` — ela
    # pendura na reserva, e é por ela que se chega à loja.
    TABELAS = [
        ("reserva_config", "id_unidade = %s"),
        ("reserva_horarios", "id_unidade = %s"),
        ("reserva_permanencias", "id_unidade = %s"),
        ("reserva_bloqueios", "id_unidade = %s"),
        ("reserva_dias_especiais", "id_unidade = %s"),
        ("saloes", "id_unidade = %s"),
        ("mesas", "id_unidade = %s"),
        # ⚠️ **Antes de `reservas`, porque `reservas.id_cliente` aponta para cá**
        # (migração 082). Esquecê-la aqui fez a reposição estourar com
        # `reservas_id_cliente_fkey`: as reservas voltavam carregando o id de um
        # cliente que a suíte tinha apagado e ninguém tinha reposto.
        # 🔑 **Chave estrangeira nova no módulo entra NESTA lista**, na posição
        # que a ordem de inserção pede — senão o estrago só aparece na bateria
        # seguinte, e num lugar que não tem nada a ver com a mudança.
        ("reserva_clientes", "id_unidade = %s"),
        # A fidelidade (091) pendura no cliente — sem ela aqui, apagar o cliente
        # levaria as visitas em cascata e a reposição não as traria de volta.
        ("fidelidade_premios", "id_unidade = %s"),
        ("fidelidade_checkins", "id_unidade = %s"),
        # Os pedidos de código do caixa (097) apontam para o check-in: vêm depois dele.
        ("fidelidade_solicitacoes", "id_unidade = %s"),
        ("reservas", "id_unidade = %s"),
        ("reserva_mesas", "id_reserva IN (SELECT id FROM reservas WHERE id_unidade = %s)"),
        # ⚠️ Os PEDIDOS do site (101) apontam para o cliente com `ON DELETE SET NULL`: sem
        # eles aqui, apagar e repor o cliente deixaria todo pedido real SEM DONO, calado.
        ("pedidos", "id_unidade = %s"),
        ("pedido_itens", "id_pedido IN (SELECT id FROM pedidos WHERE id_unidade = %s)"),
        ("pedido_historico", "id_pedido IN (SELECT id FROM pedidos WHERE id_unidade = %s)"),
    ]

    travar_a_reserva(unidade, conectar)  # ⚠️ ANTES da foto, nunca depois

    with conectar() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("SELECT reservas_ligado FROM parametros WHERE id_unidade = %s", (unidade,))
        linha = cur.fetchone()
        ligado = bool(linha and linha["reservas_ligado"])
        antes = {}
        for tabela, onde in TABELAS:
            cur.execute(f"SELECT * FROM {tabela} WHERE {onde}", (unidade,))  # noqa: S608
            antes[tabela] = [dict(r) for r in cur.fetchall()]

    def _repor_de_verdade() -> int:
        postas = 0
        with conectar() as conn, conn.cursor() as cur:
            # ⚠️ **`jsonb` pelo TIPO da coluna, não pelo valor**: os adicionais do pedido da
            # mesa (115) são uma LISTA em jsonb, e lista também é o que volta de `text[]`
            # (`mesas.caracteristicas`). Embrulhar toda lista em `Json` quebraria a mesa.
            cur.execute("""SELECT table_name, column_name FROM information_schema.columns
                            WHERE data_type = 'jsonb' AND table_schema = 'public'""")
            jsonb = {(t, c) for t, c in cur.fetchall()}
            for tabela, onde in reversed(TABELAS):
                cur.execute(f"DELETE FROM {tabela} WHERE {onde}", (unidade,))  # noqa: S608
            for tabela, _onde in TABELAS:
                for reg in antes[tabela]:
                    colunas = list(reg)
                    # ⚠️ `ON CONFLICT DO NOTHING` SEM alvo: cada uma destas
                    # tabelas tem uma chave diferente (`id`, `id_unidade`, o par
                    # reserva+mesa), e nomear a coluna errada quebraria só nela.
                    cur.execute(
                        f"INSERT INTO {tabela} ({', '.join(colunas)}) "  # noqa: S608
                        f"VALUES ({', '.join(['%s'] * len(colunas))}) "
                        "ON CONFLICT DO NOTHING",
                        # `jsonb` volta como dict (o histórico do pedido) e o driver não
                        # sabe gravar dict sem o `Json`.
                        [Json(reg[c]) if (tabela, c) in jsonb and reg[c] is not None else reg[c]
                         for c in colunas],
                    )
                    postas += 1
            cur.execute("UPDATE parametros SET reservas_ligado = %s WHERE id_unidade = %s",
                        (ligado, unidade))
            conn.commit()
        return postas

    def repor() -> int:
        """Devolve a foto — e, se não conseguir, GRAVA A FOTO EM DISCO.

        ⚠️ **Reposição que falha em silêncio é pior que reposição nenhuma**, e
        isto custou dado de verdade (22/09/2026). A suíte apaga numa transação e
        repõe noutra: quando a segunda estoura, o `rollback` desfaz só a
        reposição — o que foi apagado já tinha sido confirmado. O estrago foi
        a casa perder salão, mesas, cadastro e duas reservas, e a única pista
        foi uma linha de `atexit` que o Python imprime e ignora.
        🔑 **A foto em disco é a rede embaixo da rede.** Falhando, fica um JSON
        com tudo o que havia, e o conserto é lê-lo em vez de reconstituir o que
        existia pela auditoria — que foi o que salvou daquela vez, por sorte.
        ⚠️ **E o erro sobe na saída**, com o caminho do arquivo em maiúsculas:
        `atexit` engole a exceção, então a mensagem tem de ser impossível de
        não ver em meio a sessenta suítes passando.
        """
        import json
        from datetime import date, datetime, time
        from decimal import Decimal

        try:
            return _repor_de_verdade()
        except Exception as erro:  # noqa: BLE001 - qualquer falha perde dado
            destino = (Path(__file__).resolve().parent
                       / f"_foto_reserva_unidade{unidade}.json")

            def texto(v):
                if isinstance(v, (date, datetime, time, Decimal)):
                    return str(v)
                raise TypeError(type(v))

            try:
                with open(destino, "w", encoding="utf-8") as f:
                    json.dump({"reservas_ligado": ligado, "tabelas": antes},
                              f, ensure_ascii=False, indent=2, default=texto)
                onde = str(destino)
            except Exception:  # noqa: BLE001 - nem gravar deu; resta a tela
                onde = "NÃO FOI POSSÍVEL GRAVAR — copie o erro acima"
            print("\n" + "!" * 72)
            print("!! A RESERVA DA LOJA NÃO FOI DEVOLVIDA:", erro)
            print("!! A FOTO DO ESTADO ANTERIOR ESTÁ EM:", onde)
            print("!" * 72 + "\n")
            return 0

    atexit.register(repor)
    return repor


def preservar_logo(base: str, token: str) -> None:
    """Guarda a logo da empresa AGORA e a devolve quando a suíte terminar.

    🔑 **Duas suítes apagavam a logo real da casa e ninguém notava.** Elas
    sobem uma imagem de teste por cima e, no fim, chamam `DELETE /empresa/logo`
    com o comentário "a real é a que o cliente subir" — só que a real já estava
    lá. O efeito é a marca sumindo da barra superior e do cabeçalho de todo PDF
    que a casa emitir depois, sem nada explicando: quem rodou a bateria não tem
    como ligar uma coisa à outra.

    É a mesma lição de `preservar_credenciais` e do `devolver_o_modo_original`
    do PDV — **suíte devolve o que encontrou**, e não um estado "limpo" que ela
    supõe ser o certo.

    ⚠️ Registrado no `atexit`, não no fim do roteiro: a suíte já estourou no
    meio antes, e foi assim que uma credencial se perdeu de vez.
    ⚠️ **Sem logo também é um estado a devolver**: se a casa não tinha nenhuma,
    o `atexit` apaga a de teste em vez de deixá-la lá.
    """
    import atexit
    import json
    import urllib.error
    import urllib.request

    def _pedir(metodo, caminho, dados=None, tipo=None):
        req = urllib.request.Request(base + caminho, data=dados, method=metodo)
        if tipo:
            req.add_header("Content-Type", tipo)
        req.add_header("Authorization", f"Bearer {token}")
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    st, bruto = _pedir("GET", "/empresa")
    if st != 200:
        return
    url = (json.loads(bruto or b"{}") or {}).get("logo_url")

    guardado = None
    if url:
        try:
            # A rota é pública — a `<img>` do navegador não manda cabeçalho.
            with urllib.request.urlopen(base + url, timeout=30) as r:
                guardado = (r.read(), r.headers.get("Content-Type") or "image/png")
        except Exception:
            # ⚠️ URL apontando para arquivo que não existe mais é estado
            # possível. Não dá para devolver o que não se conseguiu ler, e
            # derrubar a suíte por causa disso seria pior.
            guardado = None

    def devolver():
        if not guardado:
            _pedir("DELETE", "/empresa/logo")
            return
        conteudo, tipo = guardado
        extensao = {"image/png": ".png", "image/jpeg": ".jpg",
                    "image/webp": ".webp"}.get(tipo, ".png")
        lim = "----botane-logo"
        corpo = (f'--{lim}\r\nContent-Disposition: form-data; name="arquivo"; '
                 f'filename="logo{extensao}"\r\nContent-Type: {tipo}\r\n\r\n').encode()
        # ⚠️ O CRLF antes do fecho da fronteira é obrigatório: sem ele o
        # servidor não acha o campo e devolve 422 "Field required".
        corpo += conteudo + f"\r\n--{lim}--\r\n".encode()
        _pedir("POST", "/empresa/logo", corpo,
               f"multipart/form-data; boundary={lim}")

    atexit.register(devolver)


def preservar_cardapio_vivo(unidade: int) -> None:
    """Guarda a configuração do Cardápio Vivo da loja (casa E cardápios) e a devolve no fim.

    🔑 **Desde a 117 são DUAS tabelas**: `cardapio_config` (a aparência da casa) e
    `cardapio_vivos` (cada cardápio, com o principal da mesa). Devolver só a primeira
    deixaria a mesa da loja sem cardápio depois da bateria. ⚠️ Pede o pool já iniciado.
    """
    import atexit

    from database import get_cursor

    with get_cursor() as cur:
        cur.execute("SELECT * FROM cardapio_config WHERE id_unidade = %s", (unidade,))
        cfg = [dict(r) for r in cur.fetchall()]
        cur.execute("SELECT * FROM cardapio_vivos WHERE id_unidade = %s", (unidade,))
        vivos = [dict(r) for r in cur.fetchall()]

    def devolver():
        with get_cursor() as cur:
            for tabela, linhas in (("cardapio_config", cfg), ("cardapio_vivos", vivos)):
                cur.execute(f"DELETE FROM {tabela} WHERE id_unidade = %s", (unidade,))  # noqa: S608
                for linha in linhas:
                    # ⚠️ O catálogo pode ter sido apagado no meio (suíte que cria e apaga o seu).
                    if tabela == "cardapio_vivos":
                        cur.execute("SELECT 1 FROM catalogos WHERE id = %s", (linha["id_catalogo"],))
                        if not cur.fetchone():
                            continue
                    cols = list(linha)
                    cur.execute(f"INSERT INTO {tabela} ({', '.join(cols)}) "  # noqa: S608
                                f"VALUES ({', '.join(['%s'] * len(cols))})", [linha[c] for c in cols])

    atexit.register(devolver)


_CAMPOS_DO_VIVO = ("modo", "exige_confirmacao", "pedido_hora_de", "pedido_hora_ate", "chamar_garcom")


def gravar_cardapio(chamar, token, cfg: dict) -> tuple[int, dict]:
    """Grava a configuração no formato de ANTES da 117, repartida nas duas rotas de hoje.

    A parte da casa vai a `/cardapio-vivo/config`; o catálogo e o comportamento viram o
    Cardápio Vivo PRINCIPAL (`/cardapio-vivo/vivos/{id}`). Devolve a primeira recusa, ou a
    última resposta — que traz `config` e `vivos`.
    """
    casa = {k: v for k, v in cfg.items() if k not in _CAMPOS_DO_VIVO and k != "id_catalogo"}
    st, r = chamar("PUT", "/cardapio-vivo/config", casa, token)
    if st != 200 or not cfg.get("id_catalogo"):
        return st, r
    vivo = {k: cfg[k] for k in _CAMPOS_DO_VIVO if k in cfg} | {"principal": True}
    return chamar("PUT", f"/cardapio-vivo/vivos/{cfg['id_catalogo']}", vivo, token)


def achar_usuario(chamar, token: str, email: str) -> dict | None:
    """O usuário pelo e-mail, percorrendo TODAS as páginas de `/usuarios` (a lista não tem busca).

    ⚠️ (08/12/2026) 4.195 usuários na base de desenvolvimento: `limite=500` numa página só deixou de achar o
    "Smoke Cozinha" (ordem `ativo DESC, nome`), e `smoke_fundacao`/`smoke_tokens_api` quebraram de novo.
    """
    offset = 0
    while True:
        st, usuarios = chamar("GET", f"/usuarios?incluir_inativos=true&limite=500&offset={offset}", token=token)
        if st != 200 or not usuarios:
            return None
        achado = next((u for u in usuarios if u["email"] == email), None)
        if achado:
            return achado
        offset += 500
