"""Tarefas da equipe: produzir, transferir e pedir compra em poucos toques (migração 172).

🔑 **Nenhuma regra nova de estoque ou de compra mora aqui.** Este serviço junta vários itens num
envio só e chama quem já sabe fazer: `estoque.produzir`, `estoque.transferir`,
`transferencias.enviar` e `ordens_compra.adicionar`. O razão continua tendo uma porta só.

🔑 **Cada envio é uma linha de `tarefa_envios`**, gravada na MESMA transação do lançamento: ou
existem os dois, ou nenhum. O índice único (pessoa, chave) é o que impede o envio em dobro.
"""

import hashlib
import json

from fastapi import HTTPException
from psycopg2.extras import Json

from services import estoque, ordens_compra, producao_agenda, transferencias
from services.custos import dec

# Quanto tempo a pessoa tem para desfazer o PRÓPRIO lançamento. Depois, é com quem ajusta.
MINUTOS_PARA_DESFAZER = 15
PRODUCAO, TRANSFERENCIA, PEDIDO, PERDA = "PRODUCAO", "TRANSFERENCIA", "PEDIDO", "PERDA"
# O pedido de compra não mexe no estoque e se cancela em "Meus pedidos".
DESFAZIVEIS = (PRODUCAO, TRANSFERENCIA, PERDA)
# De onde sai a quantidade de costume de cada tarefa que mexe no estoque.
_COSTUME_DE = {TRANSFERENCIA: "TRANSFERENCIA_SAIDA", PERDA: "SAIDA_PERDA"}


def _num(valor) -> str:
    """O número como se lê: 2, 1,5, 0,125 — sem zeros sobrando nem notação científica."""
    texto = f"{dec(valor):f}"
    if "." in texto:
        texto = texto.rstrip("0").rstrip(".")
    return texto.replace(".", ",")


# ------------------------------------------------------------------ o envio

def abrir_envio(cur, ctx, id_unidade: int, tipo: str, corpo: dict) -> tuple[int | None, dict | None]:
    """Reserva a chave. Devolve `(id, None)` no envio novo e `(None, resposta)` no repetido.

    ⚠️ **O segundo envio simultâneo ESPERA o primeiro**: o `ON CONFLICT` aguarda a transação que
    está gravando a mesma chave. Se ela confirma, este lê a resposta pronta; se ela desfaz, a
    chave está livre e este segue como novo.
    """
    chave = str(corpo["chave"])
    conteudo = hashlib.sha256(json.dumps(
        {k: v for k, v in corpo.items() if k != "chave"} | {"_loja": id_unidade, "_tipo": tipo},
        sort_keys=True, default=str).encode()).hexdigest()
    cur.execute(
        """INSERT INTO tarefa_envios (id_unidade, id_usuario, chave, conteudo, tipo)
           VALUES (%s, %s, %s, %s, %s)
           ON CONFLICT (id_usuario, chave) DO NOTHING RETURNING id""",
        (id_unidade, ctx.id_usuario, chave, conteudo, tipo))
    novo = cur.fetchone()
    if novo:
        return novo["id"], None
    cur.execute("""SELECT conteudo, resumo, resposta FROM tarefa_envios
                    WHERE id_usuario = %s AND chave = %s""", (ctx.id_usuario, chave))
    antes = cur.fetchone()
    if antes["conteudo"] != conteudo:
        # A pessoa mudou a lista depois de um envio que PARECEU falhar, e ele tinha gravado.
        raise HTTPException(
            status_code=409,
            detail=f"O envio anterior já tinha sido gravado: {antes['resumo']}. Nada novo foi "
                   "lançado. Veja em “O que eu fiz hoje” antes de enviar de novo.")
    return None, {**antes["resposta"], "repetido": True}


def fechar_envio(cur, id_envio: int, resumo: str, referencias: dict, resposta: dict) -> dict:
    resposta = json.loads(json.dumps(
        {**resposta, "id_envio": id_envio, "resumo": resumo[:300], "repetido": False}, default=str))
    cur.execute("""UPDATE tarefa_envios SET resumo = %s, referencias = %s, resposta = %s
                    WHERE id = %s""",
                (resumo[:300], Json(referencias), Json(resposta), id_envio))
    return resposta


def feitos_hoje(cur, id_unidade: int, id_usuario: int) -> list[dict]:
    cur.execute(
        """SELECT id, tipo, resumo, criado_em, desfeito_em,
                  (desfeito_em IS NULL AND tipo = ANY(%s)
                   AND criado_em > now() - make_interval(mins => %s)) AS pode_desfazer
             FROM tarefa_envios
            WHERE id_usuario = %s AND id_unidade = %s AND criado_em >= current_date
            ORDER BY criado_em DESC LIMIT 30""",
        (list(DESFAZIVEIS), MINUTOS_PARA_DESFAZER, id_usuario, id_unidade))
    return [dict(r) for r in cur.fetchall()]


def feitos_da_equipe(cur, id_unidade: int, id_usuario: int) -> list[dict]:
    """Lote 4 (17/12/2026): o que OS OUTROS lançaram hoje nesta loja — para o gestor (`estoque.ajuste`)
    desfazer o engano sem esperar quem lançou nem passar pelo estorno movimento a movimento."""
    cur.execute(
        """SELECT e.id, e.tipo, e.resumo, e.criado_em, e.desfeito_em, u.nome AS quem,
                  (e.desfeito_em IS NULL AND e.tipo = ANY(%s)) AS pode_desfazer
             FROM tarefa_envios e LEFT JOIN usuarios u ON u.id = e.id_usuario
            WHERE e.id_unidade = %s AND e.id_usuario <> %s AND e.criado_em >= current_date
            ORDER BY e.criado_em DESC LIMIT 60""",
        (list(DESFAZIVEIS), id_unidade, id_usuario))
    return [dict(r) for r in cur.fetchall()]


def costume(cur, id_unidade: int, id_produto: int, tipo: str) -> float | None:
    """A quantidade de costume (a mediana de 90 dias), para avisar do que foge muito dela.

    ⚠️ Pede três lançamentos: com um ou dois, o "costume" ainda pode ser o próprio erro. E o
    estornado não conta, senão o engano desfeito viraria referência.
    """
    cur.execute(
        """SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY abs(m.quantidade))::float AS meio,
                  count(*) AS n
             FROM estoque_movimentos m
            WHERE m.id_unidade = %s AND m.id_produto = %s AND m.tipo = %s
              AND m.data_movimento > now() - interval '90 days'
              AND NOT EXISTS (SELECT 1 FROM estoque_movimentos e WHERE e.id_estorno_de = m.id)""",
        (id_unidade, id_produto, _COSTUME_DE[tipo]))
    r = cur.fetchone()
    return r["meio"] if r["n"] >= 3 else None


# ------------------------------------------------------------------ produzir

def opcoes_de_producao(cur, ctx, id_unidade: int) -> dict:
    """A agenda de hoje (e o que atrasou) e as receitas, as da pessoa primeiro. Sem custo."""
    cur.execute(
        """SELECT DISTINCT ON (f.id_produto)
                  f.id_produto, p.nome AS produto, p.um_estoque, f.foto_url, f.rendimento_um,
                  coalesce(p.id_setor_producao, p.id_setor) AS id_setor, s.nome AS setor,
                  coalesce(u.meus, 0) AS meus, coalesce(u.todos, 0) AS todos, u.costume
             FROM fichas_tecnicas f
             JOIN produtos p ON p.id = f.id_produto
             LEFT JOIN setores s ON s.id = coalesce(p.id_setor_producao, p.id_setor)
             LEFT JOIN (
                  SELECT id_produto, count(*) AS todos,
                         count(*) FILTER (WHERE id_usuario = %s) AS meus,
                         -- A mediana, e não a média: um lançamento errado de 1.000 não pode
                         -- virar o "costume" que deixaria passar o próximo.
                         percentile_cont(0.5) WITHIN GROUP (ORDER BY quantidade)::float AS costume
                    FROM producoes
                   WHERE id_unidade = %s AND id_venda IS NULL
                     AND data > now() - interval '90 days'
                   GROUP BY id_produto) u ON u.id_produto = p.id
            WHERE f.status = 'HOMOLOGADA' AND f.vigente_ate IS NULL AND p.ativo
              -- O feito na hora nasce e morre na venda: não se registra à mão.
              AND coalesce(p.modo_producao, '') <> 'NA_HORA'
            ORDER BY f.id_produto, f.versao DESC""",
        (ctx.id_usuario, id_unidade))
    receitas = [dict(r) for r in cur.fetchall()]
    # ⚠️ O setor ORDENA, não esconde: quem cobre a folga de outro setor ainda acha a receita.
    for r in receitas:
        r["do_meu_setor"] = bool(r["id_setor"]) and ctx.ve_setor(r["id_setor"])
    receitas.sort(key=lambda r: (-r["meus"], not r["do_meu_setor"], -r["todos"],
                                 r["produto"].lower()))
    setor_de = {r["id_produto"]: r["id_setor"] for r in receitas}

    cur.execute("SELECT current_date AS hoje")
    hoje = cur.fetchone()["hoje"]
    agenda = [
        {k: l[k] for k in ("id", "id_produto", "produto", "um_estoque", "data_prevista",
                           "quantidade", "modo", "id_modo", "atrasada", "local",
                           "id_local")}
        for l in producao_agenda.listar(cur, id_unidade, None, hoje, producao_agenda.PLANEJADA)
        if l["id_produto"] in setor_de and ctx.ve_setor(setor_de[l["id_produto"]])
    ]
    return {"agenda": agenda, "receitas": receitas}


def produzir(cur, ctx, id_unidade: int, corpo: dict) -> dict:
    id_envio, pronta = abrir_envio(cur, ctx, id_unidade, PRODUCAO, corpo)
    if pronta:
        return pronta
    referencias: dict = {}
    if corpo.get("id_agenda"):
        # ⚠️ Trava e confere a LOJA: `produzir_linha` busca a linha só pelo número.
        cur.execute("""SELECT id_produto, id_local, id_modo, quantidade, status
                         FROM producao_agenda WHERE id = %s AND id_unidade = %s FOR UPDATE""",
                    (corpo["id_agenda"], id_unidade))
        linha = cur.fetchone()
        if not linha or linha["id_produto"] != corpo["id_produto"]:
            raise HTTPException(status_code=404, detail="Esta linha não está mais na agenda.")
        if linha["status"] != producao_agenda.PLANEJADA:
            raise HTTPException(
                status_code=409,
                detail="Isto já foi feito ou saiu da agenda. Atualize a tela para conferir.")
        # A agenda fala a unidade de ESTOQUE, com o modo e o local planejados.
        quanto = estoque.quantidade_de_estoque(
            cur, id_unidade, corpo["id_produto"], corpo["quantidade"], linha["id_local"],
            corpo["medida"], linha["id_modo"])
        r = producao_agenda.produzir_linha(cur, corpo["id_agenda"], ctx.id_usuario,
                                           quanto["quantidade"])
        referencias = {"id_agenda": corpo["id_agenda"], "planejado": str(linha["quantidade"])}
    else:
        r = estoque.produzir(
            cur, id_unidade=id_unidade, id_produto=corpo["id_produto"],
            quantidade=corpo["quantidade"], medida=corpo["medida"], id_modo=corpo["id_modo"],
            id_local=corpo["id_local"], id_usuario=ctx.id_usuario,
            observacao=corpo.get("observacao"))
    cur.execute("""SELECT p.nome, p.um_estoque, l.nome AS local
                     FROM produtos p LEFT JOIN locais_estoque l ON l.id = %s
                    WHERE p.id = %s""", (r["id_local"], corpo["id_produto"]))
    p = cur.fetchone()
    resumo = f"Produzi {_num(r['quantidade'])} {p['um_estoque'] or ''} de {p['nome']}"
    resumo = resumo.replace("  ", " ")
    return fechar_envio(
        cur, id_envio, resumo, {**referencias, "id_producao": r["id"]},
        {"id_producao": r["id"], "quantidade": r["quantidade"], "um": p["um_estoque"],
         "lotes": r["lotes"], "local": p["local"], "lote": r.get("lote"),
         "message": f"{resumo}. Entrou em {p['local']}."})


# ------------------------------------------------------------------ transferir

def opcoes_de_transferencia(cur, ctx, id_unidade: int) -> dict:
    """Para onde (os mais usados primeiro) e o que costuma sair, com o saldo de cada local."""
    cur.execute(
        """SELECT l.id, l.nome, l.id_unidade, coalesce(u.apelido, u.nome) AS loja,
                  coalesce(x.n, 0) AS usos
             FROM locais_estoque l
             JOIN unidades u ON u.id = l.id_unidade AND u.ativo
             LEFT JOIN (SELECT id_local, count(*) AS n FROM estoque_movimentos
                         WHERE tipo = 'TRANSFERENCIA_ENTRADA'
                           AND data_movimento > now() - interval '90 days'
                         GROUP BY id_local) x ON x.id_local = l.id
            WHERE l.ativo
            ORDER BY (l.id_unidade <> %s), coalesce(x.n, 0) DESC, lower(l.nome)""",
        (id_unidade,))
    destinos = [dict(r) for r in cur.fetchall() if ctx.ve_unidade(r["id_unidade"])]
    cur.execute(
        """WITH saldo AS (
               SELECT s.id_produto,
                      json_agg(json_build_object('id_local', s.id_local, 'local', l.nome,
                                                 'quantidade', s.quantidade::float)
                               ORDER BY s.quantidade DESC) AS locais,
                      -- O que chegou e ainda está no local principal é o que costuma andar.
                      bool_or(l.principal) AS no_principal
                 FROM estoque_saldos s JOIN locais_estoque l ON l.id = s.id_local AND l.ativo
                WHERE s.id_unidade = %(u)s AND s.quantidade > 0
                GROUP BY s.id_produto),
           uso AS (
               SELECT id_produto, count(*) AS n FROM estoque_movimentos
                WHERE id_unidade = %(u)s AND tipo = 'TRANSFERENCIA_SAIDA'
                  AND data_movimento > now() - interval '90 days'
                GROUP BY id_produto)
           SELECT p.id AS id_produto, p.nome, p.codigo, p.um_estoque, s.locais
             FROM saldo s
             JOIN produtos p ON p.id = s.id_produto AND p.ativo AND p.controla_estoque
             LEFT JOIN uso x ON x.id_produto = p.id
            WHERE x.n IS NOT NULL OR s.no_principal
            ORDER BY coalesce(x.n, 0) DESC, lower(p.nome) LIMIT 20""",
        {"u": id_unidade})
    return {"destinos": destinos, "frequentes": [dict(r) for r in cur.fetchall()]}


def _local(cur, ctx, id_local: int) -> dict:
    cur.execute("""SELECT l.id, l.nome, l.id_unidade, l.ativo,
                          coalesce(u.apelido, u.nome) AS loja
                     FROM locais_estoque l JOIN unidades u ON u.id = l.id_unidade
                    WHERE l.id = %s""", (id_local,))
    local = cur.fetchone()
    # ⚠️ 404, e não 403: não confirma que o local de outra loja existe.
    if not local or not ctx.ve_unidade(local["id_unidade"]):
        raise HTTPException(status_code=404, detail="Local não encontrado.")
    return dict(local)


def transferir(cur, ctx, id_unidade: int, corpo: dict) -> dict:
    """Vários produtos para um destino: entra tudo ou nada.

    🔑 **Na mesma loja anda na hora; para outra loja vira REMESSA**, que só entra lá quando
    alguém confere. Desde a 178 é UMA remessa, com a origem em cada item.
    """
    id_envio, pronta = abrir_envio(cur, ctx, id_unidade, TRANSFERENCIA, corpo)
    if pronta:
        return pronta
    # 🔑 182 (pedido do dono): para a FILIAL não se escolhe local — a remessa vai para a loja, e quem aponta o
    # local é ela, no recebimento. INTERNA continua com o local.
    if corpo.get("id_unidade_destino") and not corpo.get("id_local_destino"):
        cur.execute("""SELECT id, coalesce(apelido, nome) AS loja, ativo FROM unidades WHERE id = %s""",
                    (corpo["id_unidade_destino"],))
        loja = cur.fetchone()
        if not loja or not loja["ativo"]:
            raise HTTPException(status_code=404, detail="Loja de destino não encontrada.")
        if loja["id"] == id_unidade:
            raise HTTPException(status_code=400, detail="Dentro desta loja, escolha o local de destino.")
        destino = {"id": None, "id_unidade": loja["id"], "loja": loja["loja"], "nome": None, "ativo": True}
    else:
        destino = _local(cur, ctx, corpo["id_local_destino"])
        if not destino["ativo"]:
            raise HTTPException(status_code=400, detail=f"{destino['nome']} está desativado.")
    itens = corpo["itens"]
    # 232 (melhoria #8): item fora do cadastro só vai em REMESSA — dentro da loja não há o que mover no estoque.
    if any(not i.get("id_produto") for i in itens) and destino["id_unidade"] == id_unidade:
        raise HTTPException(status_code=400,
                            detail="Item fora do cadastro só vai em remessa para outra loja. Aqui dentro, cadastre o produto.")
    pares = [(i["id_produto"], i["id_local_origem"]) for i in itens if i.get("id_produto")]
    if len(set(pares)) != len(pares):
        raise HTTPException(
            status_code=400,
            detail="O mesmo produto aparece duas vezes saindo do mesmo local. Some as quantidades.")
    for id_local in {i["id_local_origem"] for i in itens}:
        origem = _local(cur, ctx, id_local)
        if origem["id_unidade"] != id_unidade:
            raise HTTPException(
                status_code=400,
                detail=f"{origem['nome']} é de {origem['loja']}. Troque de loja para tirar de lá.")
    # Conta LINHAS (o mesmo produto pode sair de dois locais), como o botão da tela: "itens" (03/12/2026).
    quantos = f"{len(itens)} {'item' if len(itens) == 1 else 'itens'}"

    if destino["id_unidade"] != id_unidade:
        # 🔑 (178) UMA remessa, com a origem em cada item: era uma por local de origem.
        remessas = [transferencias.enviar(
            cur, id_local_destino=destino["id"], id_unidade_destino=destino["id_unidade"], itens=itens,
            id_usuario=ctx.id_usuario, observacao=corpo.get("observacao"))["id"]]
        resumo = (f"Enviei {quantos} para {destino['loja']} · {destino['nome']}" if destino["nome"]
                  else f"Enviei {quantos} para {destino['loja']} (remessa nº {remessas[0]})")
        return fechar_envio(
            cur, id_envio, resumo, {"remessas": remessas},
            {"remessas": remessas, "negativos": [],
             "message": f"{resumo}. Só entra lá quando alguém conferir e receber."})

    movimentos, negativos = [], []
    # ⚠️ Sempre na mesma ordem: dois envios com os mesmos produtos em ordens diferentes
    # travariam um ao outro no saldo.
    for i in sorted(itens, key=lambda x: (x["id_produto"], x["id_local_origem"])):
        cur.execute("SELECT nome, controla_estoque FROM produtos WHERE id = %s",
                    (i["id_produto"],))
        p = cur.fetchone()
        if not p or not p["controla_estoque"]:
            raise HTTPException(
                status_code=400,
                detail=f"{p['nome'] if p else 'Este produto'} não controla estoque.")
        r = estoque.transferir(
            cur, id_unidade=id_unidade, id_produto=i["id_produto"], quantidade=i["quantidade"],
            id_local_origem=i["id_local_origem"], id_local_destino=destino["id"],
            id_usuario=ctx.id_usuario, observacao=corpo.get("observacao"))
        movimentos.append({"saida": r["saida"]["id"], "entrada": r["entrada"]["id"]})
        if dec(r["saida"]["saldo_apos"]) < 0:
            negativos.append(p["nome"])
    resumo = f"Transferi {quantos} para {destino['nome']}"
    aviso = (f" Atenção: ficou com saldo negativo na origem: {', '.join(negativos)}. "
             "Confira o local e a quantidade." if negativos else "")
    return fechar_envio(cur, id_envio, resumo, {"movimentos": movimentos},
                        {"movimentos": movimentos, "negativos": negativos,
                         "message": f"{resumo}.{aviso}"})


# ------------------------------------------------------------------ o histórico

def consulta_transferencias(id_unidade: int, de=None, ate=None) -> tuple[str, list]:
    """As transferências da loja, de TODA a equipe, a mais nova primeiro (Estoque ▸ Transferências).

    🔑 (03/12/2026, dono: "colocar as transferências direto no menu, estoque > transferências")
    A fonte é `tarefa_envios`: cada envio é UMA transferência, com os produtos juntos, venha da
    tela simples ou da completa. ⚠️ A transferência de um produto só, de antes do lote, não está
    aqui (não passava por envio); continua no razão, em Saldos e movimentos.
    🔑 (16/12/2026, dono: "esta gravando a auditoria mas não esta gerando nada no sistema") Entram também as
    REMESSAS que não nasceram por esta tela — pelo Claude (`enviar_remessa`), pela tela de Solicitação — e as que
    VÊM de outra loja para esta. Antes a lista dizia "Nenhuma transferência ainda" com cinco remessas no caminho.
    `fonte`: "envio" (tarefa_envios) ou "remessa" (transferencias, id da remessa).
    """
    params: list = [id_unidade, TRANSFERENCIA, id_unidade, id_unidade, id_unidade, TRANSFERENCIA]
    sql = """SELECT * FROM (
               SELECT e.id, 'envio' AS fonte, e.criado_em, e.desfeito_em, e.resumo, e.referencias,
                      u.nome AS usuario
                 FROM tarefa_envios e JOIN usuarios u ON u.id = e.id_usuario
                WHERE e.id_unidade = %s AND e.tipo = %s AND e.resumo <> ''
               UNION ALL
               SELECT t.id, 'remessa' AS fonte, t.enviada_em AS criado_em, t.cancelada_em AS desfeito_em,
                      CASE WHEN t.id_unidade_origem = %s THEN 'Remessa nº ' || t.id || ' para ' || ud.nome
                           ELSE 'Remessa nº ' || t.id || ' vinda de ' || uo.nome END AS resumo,
                      jsonb_build_object('remessas', jsonb_build_array(t.id)) AS referencias,
                      coalesce(ue.nome, '—') AS usuario
                 FROM transferencias t
                 JOIN unidades uo ON uo.id = t.id_unidade_origem
                 JOIN unidades ud ON ud.id = t.id_unidade_destino
                 LEFT JOIN usuarios ue ON ue.id = t.id_usuario_envio
                WHERE (t.id_unidade_origem = %s OR t.id_unidade_destino = %s)
                  -- a que nasceu por esta tela já está na linha do envio dela
                  AND NOT EXISTS (SELECT 1 FROM tarefa_envios e2
                                   WHERE e2.id_unidade = t.id_unidade_origem AND e2.tipo = %s
                                     AND t.id_unidade_origem = """ + "%s" + """
                                     AND e2.referencias -> 'remessas' @> jsonb_build_array(t.id))
             ) x"""
    params.append(id_unidade)
    filtros = []
    if de:
        filtros.append("(x.criado_em AT TIME ZONE 'America/Sao_Paulo')::date >= %s")
        params.append(de)
    if ate:
        filtros.append("(x.criado_em AT TIME ZONE 'America/Sao_Paulo')::date <= %s")
        params.append(ate)
    if filtros:
        sql += " WHERE " + " AND ".join(filtros)
    sql += " ORDER BY x.criado_em DESC, x.id DESC"
    return sql, params


def itens_das_transferencias(cur, envios: list[dict], id_unidade: int | None = None) -> list[dict]:
    """Põe em cada envio o destino e os produtos: o que saiu, de onde e quanto.

    Na mesma loja, pelos movimentos (a saída diz a origem, a entrada diz o destino); para outra
    loja, pelas remessas, com a situação de cada uma.
    """
    # O envio guarda as DUAS pontas de cada produto: a saída diz a origem, a entrada, o destino.
    pares = [m for e in envios for m in (e["referencias"].get("movimentos") or [])]
    remessas = [r for e in envios for r in (e["referencias"].get("remessas") or [])]
    por_saida: dict[int, dict] = {}
    if pares:
        cur.execute(
            """SELECT s.id, s.id_produto, p.nome AS produto, p.um_estoque AS um,
                      abs(s.quantidade) AS quantidade, lo.nome AS origem, ld.nome AS destino,
                      s.observacao
                 FROM unnest(%s::bigint[], %s::bigint[]) AS par(saida, entrada)
                 JOIN estoque_movimentos s ON s.id = par.saida
                 JOIN estoque_movimentos en ON en.id = par.entrada
                 JOIN produtos p ON p.id = s.id_produto
                 JOIN locais_estoque lo ON lo.id = s.id_local
                 JOIN locais_estoque ld ON ld.id = en.id_local""",
            ([m["saida"] for m in pares], [m["entrada"] for m in pares]))
        por_saida = {r["id"]: r for r in cur.fetchall()}
    por_remessa: dict[int, list[dict]] = {}
    if remessas:
        cur.execute(
            """SELECT t.id AS id_remessa, t.status, t.id_unidade_origem, uo.nome AS loja_origem,
                      i.id_produto, coalesce(p.nome, i.descricao_livre) AS produto,
                      coalesce(p.um_estoque, i.um_livre) AS um, i.qtd_enviada AS quantidade, lo.nome AS origem,
                      ud.nome || ' · ' || coalesce(lid.nome, ld.nome, 'local a definir na filial') AS destino,
                      t.observacao
                 FROM transferencias t
                 JOIN transferencia_itens i ON i.id_transferencia = t.id
                 LEFT JOIN produtos p ON p.id = i.id_produto  -- 232: item fora do cadastro
                 JOIN locais_estoque lo ON lo.id = coalesce(i.id_local_origem, t.id_local_origem)
                 LEFT JOIN locais_estoque ld ON ld.id = t.id_local_destino
                 LEFT JOIN locais_estoque lid ON lid.id = i.id_local_destino
                 JOIN unidades ud ON ud.id = t.id_unidade_destino
                 JOIN unidades uo ON uo.id = t.id_unidade_origem
                WHERE t.id = ANY(%s) ORDER BY i.id""", (remessas,))
        for r in cur.fetchall():
            por_remessa.setdefault(r["id_remessa"], []).append(r)
    saida = []
    for e in envios:
        ref = e.pop("referencias")
        itens = [por_saida[m["saida"]] for m in (ref.get("movimentos") or []) if m["saida"] in por_saida]
        itens += [i for r in sorted(ref.get("remessas") or []) for i in por_remessa.get(r, [])]
        destinos = sorted({i["destino"] for i in itens if i.get("destino")})
        # 16/12/2026: a remessa que VEM de outra loja diz de onde vem (quem recebe é esta loja).
        vinda = next((i["loja_origem"] for i in itens
                      if id_unidade and i.get("id_unidade_origem") not in (None, id_unidade)), None)
        status = sorted({i["status"] for i in itens if i.get("status")})
        saida.append({
            **e,
            "fonte": e.get("fonte") or "envio",
            "vinda_de": vinda,
            "situacao": status[0] if len(status) == 1 else None,
            "outra_loja": bool(ref.get("remessas")),
            "remessas": sorted(ref.get("remessas") or []),
            "destino": ", ".join(destinos) or None,
            "observacao": next((i["observacao"] for i in itens if i.get("observacao")), None),
            "itens": [{"id_produto": i["id_produto"], "produto": i["produto"], "um": i["um"],
                       "quantidade": float(i["quantidade"]), "origem": i["origem"],
                       **({"situacao": i["status"]} if "status" in i else {})} for i in itens],
        })
    return saida


# ------------------------------------------------------------------ perda

def perder(cur, ctx, id_unidade: int, corpo: dict) -> dict:
    """Uma perda, com o local que a pessoa escolheu, o motivo e o que aconteceu."""
    id_envio, pronta = abrir_envio(cur, ctx, id_unidade, PERDA, corpo)
    if pronta:
        return pronta
    observacao = corpo["observacao"].strip()
    if not observacao:
        raise HTTPException(status_code=400, detail="Conte o que aconteceu.")
    local = _local(cur, ctx, corpo["id_local"])
    if local["id_unidade"] != id_unidade:
        raise HTTPException(
            status_code=400,
            detail=f"{local['nome']} é de {local['loja']}. Troque de loja para registrar lá.")
    cur.execute("SELECT nome, um_estoque, controla_estoque FROM produtos WHERE id = %s",
                (corpo["id_produto"],))
    p = cur.fetchone()
    if not p or not p["controla_estoque"]:
        raise HTTPException(
            status_code=400,
            detail=f"{p['nome'] if p else 'Este produto'} não controla estoque.")
    cur.execute("SELECT 1 FROM perda_motivos WHERE id = %s AND ativo", (corpo["id_motivo_perda"],))
    if not cur.fetchone():
        raise HTTPException(status_code=400, detail="Escolha o motivo da perda.")
    r = estoque.lancar(
        cur, id_unidade=id_unidade, id_produto=corpo["id_produto"], tipo="SAIDA_PERDA",
        quantidade=corpo["quantidade"], id_local=local["id"], origem_tipo="MANUAL",
        id_motivo_perda=corpo["id_motivo_perda"], observacao=observacao,
        id_usuario=ctx.id_usuario)
    resumo = " ".join(
        f"Perda de {_num(corpo['quantidade'])} {p['um_estoque'] or ''} de {p['nome']}".split())
    negativo = dec(r["saldo_apos"]) < 0
    aviso = (" Atenção: o local ficou com saldo negativo. Confira o local e a quantidade."
             if negativo else "")
    return fechar_envio(cur, id_envio, resumo, {"movimento": r["id"]},
                        {"movimento": r["id"], "negativo": negativo,
                         "message": f"{resumo}. Saiu de {local['nome']}.{aviso}"})


# ------------------------------------------------------------------ pedir compra

def opcoes_de_pedido(cur, ctx, id_unidade: int) -> dict:
    """O que a pessoa costuma pedir, o que a equipe costuma pedir e o que está abaixo do mínimo.

    🔑 **As da equipe são dos setores da pessoa**, e existem para quem ainda não tem histórico.
    ⚠️ Delas vai só o PRODUTO: quanto e quem pediu continua restrito (`ordens_compra.so_de`).
    """
    cur.execute(
        """SELECT p.id, p.nome, p.codigo, p.um_estoque, p.um_compra, p.fator_compra,
                  count(*) AS vezes,
                  (array_agg(i.um ORDER BY i.id DESC))[1] AS ultima_um,
                  (array_agg(i.quantidade::float ORDER BY i.id DESC))[1] AS ultima_qtd
             FROM ordem_compra_itens i JOIN produtos p ON p.id = i.id_produto
            WHERE i.id_unidade = %s AND i.criado_por = %s AND i.status <> 'CANCELADO'
              AND i.criado_em > now() - interval '120 days'
              AND p.ativo AND p.status <> 'ARQUIVADO' AND p.tipo <> ALL(%s)
            GROUP BY p.id ORDER BY count(*) DESC, lower(p.nome) LIMIT 15""",
        (id_unidade, ctx.id_usuario, list(ordens_compra.TIPOS_PRODUZIDOS)))
    frequentes = []
    for p in [dict(r) for r in cur.fetchall()]:
        unidades = ordens_compra._unidades_do_produto(cur, p)
        siglas = {u["um"].upper() for u in unidades}
        um = p["ultima_um"] if (p["ultima_um"] or "").upper() in siglas else (
            unidades[0]["um"] if unidades else p["ultima_um"])
        frequentes.append({
            "id_produto": p["id"], "nome": p["nome"], "codigo": p["codigo"], "um": um,
            "unidades": [u["um"] for u in unidades],
            # ⚠️ Só vale como costume na MESMA unidade: 3 CX e 3 UN não se comparam.
            "costume": p["ultima_qtd"] if um == p["ultima_um"] else None})
    minimo = [
        {"id_produto": s["id_produto"], "nome": s["nome"], "codigo": s["codigo"], "um": s["um"],
         "unidades": [u["um"] for u in s["unidades"]], "sugerida": float(s["sugerida"]),
         "saldo": float(s["saldo"]), "um_estoque": s["um_estoque"]}
        for s in ordens_compra.sugestoes(cur, id_unidade) if dec(s["sugerida"]) > 0]
    cur.execute(
        """SELECT p.id, p.nome, p.codigo, p.id_setor, p.um_estoque, p.um_compra, p.fator_compra
             FROM ordem_compra_itens i JOIN produtos p ON p.id = i.id_produto
            WHERE i.id_unidade = %s AND i.criado_por <> %s AND i.status <> 'CANCELADO'
              AND i.criado_em > now() - interval '120 days'
              AND p.ativo AND p.status <> 'ARQUIVADO' AND p.tipo <> ALL(%s)
              AND p.id <> ALL(%s)
              AND (%s OR p.id_setor IS NULL OR p.id_setor = ANY(%s))
            GROUP BY p.id
            ORDER BY coalesce(p.id_setor = ANY(%s), false) DESC, count(*) DESC, lower(p.nome) LIMIT 10""",
        (id_unidade, ctx.id_usuario, list(ordens_compra.TIPOS_PRODUZIDOS),
         [f["id_produto"] for f in frequentes],
         ctx.todos_setores, list(ctx.setores), list(ctx.setores)))
    # ⚠️ O setor vai NO SQL, antes do LIMIT (01/12/2026). Filtrado depois, numa casa com muito
    # pedido de outros setores, os 60 primeiros podiam ser todos de fora, e a lista vinha vazia.
    # 🔑 Os do setor da pessoa vêm antes dos sem setor (que são de todos, como em `ve_setor`).
    equipe = []
    for p in [dict(r) for r in cur.fetchall()]:
        unidades = ordens_compra._unidades_do_produto(cur, p)
        equipe.append({"id_produto": p["id"], "nome": p["nome"], "codigo": p["codigo"],
                       "um": unidades[0]["um"] if unidades else p["um_estoque"],
                       "unidades": [u["um"] for u in unidades]})
    return {"frequentes": frequentes, "equipe": equipe, "minimo": minimo}


def pedir(cur, ctx, id_unidade: int, corpo: dict) -> dict:
    """Vários itens num envio, cada um na sua linha: tudo ou nada.

    🔑 **Somar é escolha da pessoa** (`somar_em`). O lote das sugestões soma sozinho, e aqui
    isso aumentaria um pedido sem ela saber.
    """
    id_envio, pronta = abrir_envio(cur, ctx, id_unidade, PEDIDO, corpo)
    if pronta:
        return pronta
    aprova = ctx.pode("compras.ordem_aprovar")
    so_de = ordens_compra.so_de(ctx.pode, ctx.id_usuario)
    feitos = []
    # ⚠️ Os que somam, em ordem de id: é a ordem das travas.
    for item in sorted(corpo["itens"], key=lambda x: x.get("somar_em") or 0):
        if item.get("somar_em") and so_de is not None:
            cur.execute("""SELECT 1 FROM ordem_compra_itens
                            WHERE id = %s AND id_unidade = %s AND criado_por = %s""",
                        (item["somar_em"], id_unidade, so_de))
            if not cur.fetchone():
                raise HTTPException(status_code=404, detail="O pedido para somar não existe mais.")
        feitos.append(ordens_compra.adicionar(cur, id_unidade, ctx.id_usuario, item, aprova))
    n = len(feitos)
    resumo = (f"Pedi {feitos[0]['item']}" if n == 1 else f"Pedi {n} itens para compra")
    return fechar_envio(
        cur, id_envio, resumo, {"pedidos": [f["id"] for f in feitos]},
        {"pedidos": [{k: f[k] for k in ("id", "item", "somado", "status")} for f in feitos],
         "message": f"{resumo}." if aprova else f"{resumo}. Agora é só esperar a aprovação."})


# ------------------------------------------------------------------ desfazer

def desfazer(cur, ctx, id_unidade: int, id_envio: int, motivo_gestor: str | None = None) -> dict:
    """A pessoa desfaz o PRÓPRIO lançamento, por pouco tempo e se nada dele foi usado.

    🔑 **Continua sendo estorno** (ou o cancelamento da remessa, que não lançou nada): o razão
    não perde linha. É a exceção ao `estoque.ajuste`, e por isso tem três travas: é da própria
    pessoa, tem menos de 15 minutos e o que entrou ainda está onde entrou.
    """
    # ⚠️ FOR UPDATE: dois toques não desfazem duas vezes.
    # 🔑 Lote 4 (17/12/2026): o gestor (`estoque.ajuste`) desfaz o de QUALQUER pessoa da loja, fora do
    # prazo também, com motivo — que vai no estorno. Quem lançou segue com as três travas de sempre.
    cur.execute(
        """SELECT *, criado_em > now() - make_interval(mins => %s) AS no_prazo
             FROM tarefa_envios
            WHERE id = %s AND id_unidade = %s FOR UPDATE""",
        (MINUTOS_PARA_DESFAZER, id_envio, id_unidade))
    envio = cur.fetchone()
    gestor = ctx.pode("estoque.ajuste")
    if not envio or envio["tipo"] not in DESFAZIVEIS or (envio["id_usuario"] != ctx.id_usuario and not gestor):
        raise HTTPException(status_code=404, detail="Lançamento não encontrado.")
    if envio["desfeito_em"]:
        raise HTTPException(status_code=409, detail="Este lançamento já foi desfeito.")
    pelo_gestor = envio["id_usuario"] != ctx.id_usuario or not envio["no_prazo"]
    if pelo_gestor and not gestor:
        raise HTTPException(
            status_code=409,
            detail=f"Passaram mais de {MINUTOS_PARA_DESFAZER} minutos. Fale com o gestor.")
    if pelo_gestor and len((motivo_gestor or "").strip()) < 3:
        raise HTTPException(status_code=400, detail="Diga o motivo: ele fica no estorno.")
    ref = envio["referencias"]
    motivo = f"Desfeito pelo gestor: {motivo_gestor.strip()[:200]}" if pelo_gestor else "Desfeito por quem lançou"
    extra = ""
    if envio["tipo"] == PRODUCAO:
        extra = _desfazer_producao(cur, ctx, id_unidade, ref, motivo)
    elif envio["tipo"] == PERDA:
        # A perda só tirou: desfazer devolve ao mesmo local e aos mesmos lotes.
        estoque.estornar(cur, ref["movimento"], ctx.id_usuario, motivo)
    elif ref.get("remessas"):
        for id_remessa in _remessas_por_cancelar(cur, ref["remessas"]):
            transferencias.cancelar(cur, id_transferencia=id_remessa, id_usuario=ctx.id_usuario)
    else:
        _desfazer_transferencia(cur, ctx, ref["movimentos"], motivo)
    cur.execute("UPDATE tarefa_envios SET desfeito_em = now() WHERE id = %s", (id_envio,))
    return {"id": id_envio, "tipo": envio["tipo"], "referencias": ref,
            "message": f"Desfeito: {envio['resumo']}.{extra}"}


def _remessas_por_cancelar(cur, ids: list[int]) -> list[int]:
    """As remessas do envio que ainda dá para cancelar. Depois de JUNTAR remessas (melhoria #6), dois envios podem
    apontar para a mesma; a que já foi cancelada pelo outro fica de fora, em vez de travar o cancelamento."""
    cur.execute("SELECT id FROM transferencias WHERE id = ANY(%s) AND status <> 'CANCELADA' ORDER BY id",
                (sorted(ids),))
    return [r["id"] for r in cur.fetchall()]


def cancelar_transferencia(cur, ctx, id_unidade: int, id_envio: int) -> dict:
    """Cancela uma transferência da lista de Estoque ▸ Transferências (03/12/2026, pedido do dono).

    🔑 Remessa em trânsito: cancela (nada tinha entrado). Interna: estorna as duas pontas — quem lançou, por
    `MINUTOS_PARA_DESFAZER`; quem tem `estoque.ajuste`, a qualquer momento (e ainda com o que entrou no lugar).
    ⚠️ Nada se APAGA: o razão é append-only e o envio fica na lista marcado como desfeito, com quem e quando.
    """
    cur.execute(
        """SELECT *, criado_em > now() - make_interval(mins => %s) AS no_prazo
             FROM tarefa_envios WHERE id = %s AND id_unidade = %s AND tipo = %s FOR UPDATE""",
        (MINUTOS_PARA_DESFAZER, id_envio, id_unidade, TRANSFERENCIA))
    envio = cur.fetchone()
    if not envio:
        raise HTTPException(status_code=404, detail="Transferência não encontrada nesta loja.")
    if envio["desfeito_em"]:
        raise HTTPException(status_code=409, detail="Esta transferência já foi cancelada.")
    ref = envio["referencias"]
    if ref.get("remessas"):
        for id_remessa in _remessas_por_cancelar(cur, ref["remessas"]):
            transferencias.cancelar(cur, id_transferencia=id_remessa, id_usuario=ctx.id_usuario)
        mensagem = "Remessa cancelada. Nada tinha entrado no estoque."
    else:
        do_proprio = envio["id_usuario"] == ctx.id_usuario and envio["no_prazo"]
        if not (do_proprio or ctx.pode("estoque.ajuste")):
            raise HTTPException(
                status_code=403,
                detail=(f"Só quem lançou cancela, e nos primeiros {MINUTOS_PARA_DESFAZER} minutos. Depois disso, "
                        "quem tem a permissão de ajuste de estoque (estoque.ajuste)."))
        _desfazer_transferencia(cur, ctx, ref["movimentos"], "Transferência cancelada")
        mensagem = "Transferência cancelada: os produtos voltaram ao local de onde saíram."
    cur.execute("UPDATE tarefa_envios SET desfeito_em = now() WHERE id = %s", (id_envio,))
    return {"id": id_envio, "referencias": ref, "message": mensagem}


def excluir_transferencia(cur, ctx, id_unidade: int, id_envio: int) -> dict:
    """APAGA uma transferência da lista — só o programador (pedido do dono, 10/12/2026: testes na produção).

    🔑 O razão continua append-only: o que ainda não foi desfeito é ESTORNADO (interna: as duas
    pontas; remessa: `transferencias.excluir`, que estorna o que ela lançou e apaga a remessa), e
    só então o envio sai da lista.
    """
    cur.execute("""SELECT * FROM tarefa_envios WHERE id = %s AND id_unidade = %s AND tipo = %s FOR UPDATE""",
                (id_envio, id_unidade, TRANSFERENCIA))
    envio = cur.fetchone()
    if not envio:
        raise HTTPException(status_code=404, detail="Transferência não encontrada nesta loja.")
    ref = envio["referencias"] or {}
    estornados, remessas = 0, 0
    for id_remessa in sorted(ref.get("remessas") or []):
        cur.execute("SELECT 1 FROM transferencias WHERE id = %s", (id_remessa,))
        if cur.fetchone():
            estornados += transferencias.excluir(cur, id_transferencia=id_remessa,
                                                 id_usuario=ctx.id_usuario)["estornados"]
            remessas += 1
    movimentos = ref.get("movimentos") or []
    if movimentos and not envio["desfeito_em"]:
        cur.execute("SELECT id_estorno_de FROM estoque_movimentos WHERE id_estorno_de = ANY(%s)",
                    ([m["entrada"] for m in movimentos],))
        ja = {r["id_estorno_de"] for r in cur.fetchall()}
        pendentes = [m for m in movimentos if m["entrada"] not in ja]
        if pendentes:
            _desfazer_transferencia(cur, ctx, pendentes, "Transferência excluída")
            estornados += 2 * len(pendentes)
    cur.execute("DELETE FROM tarefa_envios WHERE id = %s", (id_envio,))
    return {"id": id_envio, "referencias": ref, "estornados": estornados, "remessas": remessas}


def _desfazer_producao(cur, ctx, id_unidade: int, ref: dict, motivo: str) -> str:
    # ⚠️ Com etiqueta impressa existe um pote na câmara dizendo que a produção aconteceu.
    cur.execute("SELECT 1 FROM etiquetas WHERE id_producao = %s LIMIT 1", (ref["id_producao"],))
    if cur.fetchone():
        raise HTTPException(
            status_code=409,
            detail="As etiquetas desta produção já foram impressas. Fale com o gestor.")
    estoque.estornar_producao(cur, ref["id_producao"], id_unidade, ctx.id_usuario, motivo)
    if not ref.get("id_agenda"):
        return ""
    # A linha volta para a agenda com a quantidade PLANEJADA (cumprir gravou a produzida).
    # ⚠️ Se alguém replanejou o mesmo produto no mesmo dia, não volta: o índice único só
    # aceita uma linha planejada, e a nova é a que vale.
    cur.execute(
        """UPDATE producao_agenda a
              SET status = 'PLANEJADA', quantidade = %s, id_producao = NULL,
                  produzido_em = NULL, produzido_por = NULL
            WHERE a.id = %s AND a.id_producao = %s
              AND NOT EXISTS (SELECT 1 FROM producao_agenda o
                               WHERE o.id_unidade = a.id_unidade AND o.id_produto = a.id_produto
                                 AND o.data_prevista = a.data_prevista
                                 AND o.status = 'PLANEJADA' AND o.id <> a.id)
        RETURNING a.id""",
        (ref["planejado"], ref["id_agenda"], ref["id_producao"]))
    return " Voltou para a agenda." if cur.fetchone() else ""


def _desfazer_transferencia(cur, ctx, movimentos: list[dict], motivo: str) -> None:
    """Estorna as duas pontas de cada produto. Antes, confere se TUDO ainda está no destino."""
    cur.execute(
        """SELECT m.id_unidade, m.id_local, m.id_produto, p.nome, p.um_estoque, l.nome AS local,
                  sum(m.quantidade) AS quantidade
             FROM estoque_movimentos m
             JOIN produtos p ON p.id = m.id_produto
             JOIN locais_estoque l ON l.id = m.id_local
            WHERE m.id = ANY(%s)
            GROUP BY m.id_unidade, m.id_local, m.id_produto, p.nome, p.um_estoque, l.nome
            ORDER BY m.id_produto, m.id_local""",
        ([m["entrada"] for m in movimentos],))
    for e in [dict(r) for r in cur.fetchall()]:
        # ⚠️ Com trava: sem ela, uma venda entre esta leitura e o estorno deixaria negativo.
        cur.execute(
            """SELECT quantidade FROM estoque_saldos
                WHERE id_unidade = %s AND id_local = %s AND id_produto = %s FOR UPDATE""",
            (e["id_unidade"], e["id_local"], e["id_produto"]))
        saldo = dec((cur.fetchone() or {}).get("quantidade"))
        if saldo < dec(e["quantidade"]):
            raise HTTPException(
                status_code=409,
                detail=f"Parte de {e['nome']} já saiu de {e['local']}: há {_num(saldo)} de "
                       f"{_num(e['quantidade'])} {e['um_estoque'] or ''}. Fale com o gestor.")
    for m in reversed(movimentos):
        estoque.estornar(cur, m["entrada"], ctx.id_usuario, motivo)
        estoque.estornar(cur, m["saida"], ctx.id_usuario, motivo)
