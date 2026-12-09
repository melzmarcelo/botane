"""Vales, parte 2: a emissão — o pedido, o pagamento confirmado e o código (migração 171).

🔑 **Regras do dono (01/12/2026):** valor só da lista do modelo; validade em meses, por modelo;
emitem Administrador, Gerente e Salão; o vale só vale depois do pagamento confirmado.

    AGUARDANDO ──confirmar──▶ ATIVO   (nascem juntos: código, validade e o registro do pagamento)
         └──────cancelar────▶ CANCELADO (só antes do pagamento)

⚠️ **Cancelar vale JÁ PAGO não existe ainda**: é reembolso, e a casa não decidiu a regra.
⚠️ **O código vale dinheiro.** Ele não vai para a auditoria nem para a lista (que mostra só o fim):
só aparece no PDF, e cada impressão fica registrada.
"""

import secrets
from decimal import Decimal

from fastapi import HTTPException

import relogio
from services import reserva_clientes as clientes, vales
from services.contas_fixas import somar_meses

# Sem 0/O, 1/I/L, que se confundem no papel e ao telefone. 31 letras ^ 12 ≈ 7,9 × 10^17 códigos.
ALFABETO = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
TAMANHO = 12
FORMAS = {"PIX": "Pix", "DINHEIRO": "Dinheiro", "CREDITO": "Crédito", "DEBITO": "Débito", "PDV": "PDV",
         "ANTERIOR": "Antes do sistema"}  # 177: o vale antigo, vendido antes do cadastro

_SQL = """SELECT v.id, v.id_unidade, (SELECT coalesce(un.apelido, un.nome) FROM unidades un WHERE un.id = v.id_unidade) AS loja,
                 v.id_modelo, m.nome AS modelo, v.situacao, v.valor, v.validade_meses,
                 v.presenteia, v.recebe, v.codigo, v.validade, v.valor_pago, v.forma_pagamento, v.cupom,
                 v.confirmado_em, uc.nome AS confirmado_por, v.motivo, v.cancelado_em,
                 v.telefone, v.enviado_em, uv.nome AS enviado_por, v.cartao,
                 v.origem, v.comprador, v.token, v.comprovante_url, v.comprovante_em, v.preco, v.vendido_em,
                 (v.valor - coalesce((SELECT sum(CASE WHEN b.tipo = 'BAIXA' THEN b.valor ELSE -b.valor END)
                                        FROM vale_baixas b WHERE b.id_vale = v.id), 0)) AS saldo,
                 v.criado_em, coalesce(ue.nome, 'pelo site') AS criado_por
            FROM vales v
            JOIN vale_modelos m ON m.id = v.id_modelo
            LEFT JOIN usuarios ue ON ue.id = v.criado_por
            LEFT JOIN usuarios uc ON uc.id = v.confirmado_por
            LEFT JOIN usuarios uv ON uv.id = v.enviado_por"""


def _telefone(v: str | None) -> str | None:
    """Só os números, com DDD (a regra das reservas). Vazio continua vazio: o telefone é opcional."""
    return clientes.telefone_valido(v) if v else None


MASCARA_PADRAO = "XXXX-XXXX-XXXX"


def gerar_codigo(mascara: str | None = None) -> str:
    """Aleatório do sistema (`secrets`), na máscara do modelo (183): X = letra ou número, 9 = número.

    🔑 Pedido do dono (03/12/2026): "permitir o tamanho e máscara do código do vale". O resto da máscara
    (traço, espaço, letras fixas) sai como está. Sem máscara, a de sempre: XXXX-XXXX-XXXX.
    """
    saida = []
    for ch in (mascara or MASCARA_PADRAO):
        if ch == "X":
            saida.append(secrets.choice(ALFABETO))
        elif ch == "9":
            saida.append(secrets.choice("23456789"))
        else:
            saida.append(ch)
    return "".join(saida)


def chave_do_codigo(codigo: str) -> str:
    """O código só com letras e números, em maiúscula — é a `vales.codigo_chave` (183)."""
    return "".join(ch for ch in (codigo or "").upper() if ch.isascii() and ch.isalnum())


def em_reais(v: Decimal) -> str:
    return "R$ " + f"{v:,.2f}".replace(",", "#").replace(".", ",").replace("#", ".")


def saida(v: dict) -> dict:
    """O vale para a tela. ⚠️ Sem o código inteiro: só os quatro últimos, para reconhecer.

    ⚠️ Nem o token do site (é do cliente) nem o endereço do comprovante (sai por rota com login).
    """
    codigo = v.get("codigo")
    vencido = v["situacao"] == "ATIVO" and v["validade"] < relogio.hoje_da_casa()
    return {**{k: x for k, x in v.items() if k not in ("codigo", "token", "comprovante_url")},
            "tem_comprovante": bool(v.get("comprovante_url")),
            "valor": float(v["valor"]),
            # 173: o que ainda se pode usar (valor − baixas + estornos).
            "saldo": float(v["saldo"]) if v.get("saldo") is not None else None,
            "valor_pago": float(v["valor_pago"]) if v["valor_pago"] is not None else None,
            # 177: quanto se cobra (com o desconto do modelo); sem desconto, o próprio valor.
            "preco": float(v["preco"] if v.get("preco") is not None else v["valor"]),
            "codigo_final": codigo[-4:] if codigo else None, "vencido": vencido}


def consulta(lojas: int | list[int], situacao: str | None, busca: str | None,
             origem: str | None = None, cartao: str | None = None) -> tuple[str, list]:
    """A lista, do mais novo para o mais antigo. ⚠️ Não busca pelo código: ele não é dado de lista.

    🔑 Os do site com comprovante e ainda sem confirmação vêm PRIMEIRO: é o cliente esperando.
    """
    # 🔑 (09/12/2026) Uma loja ou várias (a rede): `lojas_da_consulta`.
    sql, params = f"{_SQL} WHERE v.id_unidade = ANY(%s)", [lojas if isinstance(lojas, list) else [lojas]]
    if situacao:
        sql += " AND v.situacao = %s"
        params.append(situacao)
    if origem:
        sql += " AND v.origem = %s"
        params.append(origem)
    # 🔑 (09/12/2026) NENHUM = o vale de antes da pergunta (199) ou cadastrado à mão.
    if cartao == "NENHUM":
        sql += " AND v.cartao IS NULL"
    elif cartao:
        sql += " AND v.cartao = %s"
        params.append(cartao)
    if busca and busca.strip():
        termo = "%" + busca.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        # O cupom entra na busca: é como o caixa acha o vale vendido no PDV. E o telefone, pelos números.
        sql += (" AND (v.presenteia ILIKE %s OR v.recebe ILIKE %s OR m.nome ILIKE %s OR v.cupom ILIKE %s"
                " OR v.comprador ILIKE %s")
        params += [termo, termo, termo, termo, termo]
        digitos = clientes.so_digitos(busca)
        if len(digitos) >= 4:
            sql += " OR v.telefone LIKE %s"
            params.append(f"%{digitos}%")
        sql += ")"
    esperando = "(v.situacao = 'AGUARDANDO' AND v.comprovante_url IS NOT NULL)"
    return sql + f" ORDER BY {esperando} DESC, v.id DESC", params


def obter(cur, id_unidade: int, id_vale: int) -> dict:
    """A linha inteira, COM o código: uso interno. Para a tela, passar por `saida`."""
    cur.execute(f"{_SQL} WHERE v.id = %s AND v.id_unidade = %s", (id_vale, id_unidade))
    v = cur.fetchone()
    if not v:
        raise HTTPException(status_code=404, detail="Vale não encontrado nesta loja.")
    return dict(v)


def _travar(cur, id_unidade: int, id_vale: int) -> dict:
    """⚠️ Trava ANTES de ler: duas confirmações juntas não podem gerar dois códigos."""
    cur.execute("SELECT 1 FROM vales WHERE id = %s AND id_unidade = %s FOR UPDATE", (id_vale, id_unidade))
    return obter(cur, id_unidade, id_vale)


def falta_no_modelo(m: dict) -> str | None:
    """Por que este modelo ainda não pode ser emitido, ou `None`.

    🔑 A arte e o CÓDIGO nela são obrigatórios: sem isso, o cliente pagaria por um papel que o
    caixa não tem como conferir.
    """
    if m["situacao"] != "VIGENTE":
        return "Este modelo está fora da vigência ou inativo."
    if not m["valores"]:
        return "Cadastre os valores deste modelo antes de emitir."
    if not m["imagem_url"]:
        return "Envie a imagem de fundo deste modelo antes de emitir."
    if not any(c["campo"] == "CODIGO" for c in m["campos"]):
        return "Coloque o Código na arte deste modelo antes de emitir."
    return None


def modelos_para_emitir(cur, id_unidade: int) -> list[dict]:
    """Os modelos prontos, com os valores. O Salão emite sem precisar ver o cadastro."""
    return [{"id": m["id"], "nome": m["nome"], "valores": m["valores"], "precos": m["precos"],
             "desconto_tipo": m["desconto_tipo"], "desconto": m["desconto"], "validade_meses": m["validade_meses"]}
            for m in vales.listar(cur, id_unidade) if not falta_no_modelo(m)]


def emitir(cur, id_unidade: int, d: dict, id_usuario: int) -> tuple[dict, bool]:
    """O pedido, aguardando pagamento. Devolve (vale, nasceu agora?)."""
    d = {**d, "telefone": _telefone(d.get("telefone"))}

    def repetido():
        cur.execute("SELECT id FROM vales WHERE id_unidade = %s AND chave = %s", (id_unidade, d["chave"]))
        r = cur.fetchone()
        if not r:
            return None
        v = obter(cur, id_unidade, r["id"])
        # ⚠️ A mesma chave com outros dados não é toque duplo: devolver o antigo calado faria a
        # pessoa achar que gravou o que digitou.
        if (v["id_modelo"], v["valor"], v["presenteia"], v["recebe"], v["telefone"]) != (
                d["id_modelo"], d["valor"], d["presenteia"], d["recebe"], d["telefone"]):
            raise HTTPException(status_code=409, detail="Este pedido já foi gravado com outros dados. "
                                                        "Feche a janela e confira a lista.")
        return v

    achado = repetido()
    if achado:
        return achado, False
    # A trava no modelo segura a exclusão e a troca da lista de valores até gravar.
    m = vales.obter(cur, id_unidade, d["id_modelo"], travar=True)
    falta = falta_no_modelo(m)
    if falta:
        raise HTTPException(status_code=409, detail=falta)
    if d["valor"] not in [Decimal(str(x)) for x in m["valores"]]:
        raise HTTPException(status_code=409, detail="Este valor não está na lista do modelo.")
    cur.execute(
        """INSERT INTO vales (id_unidade, id_modelo, valor, preco, validade_meses, presenteia, recebe,
                              telefone, cartao, chave, criado_por)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
           ON CONFLICT (id_unidade, chave) DO NOTHING RETURNING id""",
        (id_unidade, m["id"], d["valor"], vales.preco(m, d["valor"]), m["validade_meses"], d["presenteia"],
         d["recebe"], d["telefone"], d.get("cartao"), d["chave"], id_usuario))
    novo = cur.fetchone()
    if not novo:  # o outro toque gravou no meio do caminho
        return repetido(), False
    return obter(cur, id_unidade, novo["id"]), True


def confirmar(cur, id_unidade: int, id_vale: int, valor_pago: Decimal | None, forma: str,
              id_usuario: int, cupom: str | None = None) -> tuple[dict, bool]:
    """O pagamento conferido: gera o código e a validade. Devolve (vale, confirmou agora?)."""
    v = _travar(cur, id_unidade, id_vale)
    # 177: sem o valor pago, vale o preço combinado no pedido (com o desconto do modelo), ou o valor.
    pago = valor_pago if valor_pago is not None else (v["preco"] or v["valor"])
    if pago > v["valor"]:
        raise HTTPException(status_code=422, detail="O valor pago não pode ser maior que o valor do vale.")
    if v["situacao"] == "ATIVO":
        if (v["valor_pago"], v["forma_pagamento"], v["cupom"]) == (pago, forma, cupom):
            return v, False  # toque duplo: o mesmo código continua valendo
        raise HTTPException(status_code=409, detail="O pagamento deste vale já foi confirmado com outros dados.")
    if v["situacao"] != "AGUARDANDO":
        raise HTTPException(status_code=409, detail="Este vale foi cancelado.")
    # 🔑 A validade conta de HOJE, o dia da confirmação: antes disso o vale não servia para nada.
    validade = somar_meses(relogio.hoje_da_casa(), v["validade_meses"])
    cur.execute("SELECT codigo_mascara FROM vale_modelos WHERE id = %s", (v["id_modelo"],))
    mascara = (cur.fetchone() or {}).get("codigo_mascara")
    for _ in range(5):
        codigo = gerar_codigo(mascara)
        # ⚠️ A colisão é quase impossível, e o índice único é a garantia. O SAVEPOINT deixa tentar
        # de novo sem perder a transação.
        cur.execute("SAVEPOINT codigo_do_vale")
        try:
            cur.execute(
                """UPDATE vales SET situacao = 'ATIVO', codigo = %s, validade = %s, valor_pago = %s,
                                    forma_pagamento = %s, cupom = %s, confirmado_em = now(),
                                    confirmado_por = %s
                    WHERE id = %s""",
                (codigo, validade, pago, forma, cupom if forma == "PDV" else None, id_usuario, id_vale))
        except Exception as e:
            cur.execute("ROLLBACK TO SAVEPOINT codigo_do_vale")
            if getattr(getattr(e, "diag", None), "constraint_name", None) not in ("ux_vale_codigo",
                                                                                 "ux_vale_codigo_chave"):
                raise
            continue
        cur.execute("RELEASE SAVEPOINT codigo_do_vale")
        return obter(cur, id_unidade, id_vale), True
    raise HTTPException(status_code=503, detail="Não foi possível gerar o código agora. Tente de novo.")


# O cupom da baixa que fecha o que foi gasto antes do cadastro (a baixa exige um cupom).
CUPOM_ANTES = "ANTES DO SISTEMA"


def cadastrar_antigo(cur, id_unidade: int, d: dict, id_usuario: int) -> tuple[dict, bool]:
    """🔑 (177) O vale vendido ANTES do sistema, com o código que o cliente já tem. Devolve (vale, novo?).

    Pedido do dono (02/12/2026): "opção para cadastrar os códigos já gerados anteriormente". Nasce ATIVO,
    com a forma ANTERIOR e a data em que foi vendido. O que já foi gasto vira uma baixa "antes do sistema"
    (o valor do vale fica o de verdade e o saldo fecha). ⚠️ O código não vai para a auditoria.
    Vencimento passado é aceito (é o que está no papel): o vale fica vencido, e quem tem `vales.prorrogar`
    ajusta, como em qualquer outro.
    """
    from services import vales_uso  # o uso importa esta; aqui só na chamada

    codigo = vales_uso.normalizar(d["codigo"])
    pago = d["valor_pago"] if d.get("valor_pago") is not None else d["valor"]
    usado = d.get("usado") or Decimal("0")
    if d["vendido_em"] > relogio.hoje_da_casa():
        raise HTTPException(status_code=422, detail="A data da venda não pode ser no futuro.")
    cur.execute("SELECT id FROM vales WHERE id_unidade = %s AND chave = %s", (id_unidade, d["chave"]))
    r = cur.fetchone()
    if r:
        v = obter(cur, id_unidade, r["id"])
        if chave_do_codigo(v["codigo"]) != chave_do_codigo(codigo) or v["valor"] != d["valor"]:
            raise HTTPException(status_code=409, detail="Este cadastro já foi gravado com outros dados. "
                                                        "Feche a janela e confira a lista.")
        return v, False
    m = vales.obter(cur, id_unidade, d["id_modelo"])
    cur.execute("SELECT 1 FROM vales WHERE codigo_chave = %s", (chave_do_codigo(codigo),))
    if cur.fetchone():
        raise HTTPException(status_code=409, detail="Já existe um vale com este código no sistema.")
    cur.execute("SAVEPOINT vale_antigo")
    try:
        cur.execute(
            """INSERT INTO vales (id_unidade, id_modelo, situacao, valor, validade_meses, presenteia, recebe,
                                  telefone, codigo, validade, valor_pago, forma_pagamento, confirmado_em,
                                  confirmado_por, origem, vendido_em, motivo, chave, criado_por)
               VALUES (%s, %s, 'ATIVO', %s, %s, %s, %s, %s, %s, %s, %s, 'ANTERIOR', now(), %s, 'ANTIGO', %s, %s,
                       %s, %s) RETURNING id""",
            (id_unidade, m["id"], d["valor"], m["validade_meses"], d.get("presenteia"), d.get("recebe"),
             _telefone(d.get("telefone")), codigo, d["validade"], pago, id_usuario, d["vendido_em"],
             d.get("observacao"), d["chave"], id_usuario))
        id_vale = cur.fetchone()["id"]
    except Exception as e:
        cur.execute("ROLLBACK TO SAVEPOINT vale_antigo")
        if getattr(getattr(e, "diag", None), "constraint_name", None) in ("ux_vale_codigo", "ux_vale_codigo_chave"):
            raise HTTPException(status_code=409, detail="Já existe um vale com este código no sistema.") from None
        raise
    cur.execute("RELEASE SAVEPOINT vale_antigo")
    if usado > 0:
        cur.execute("""INSERT INTO vale_baixas (id_vale, id_unidade, tipo, valor, cupom, motivo, criado_por)
                       VALUES (%s, %s, 'BAIXA', %s, %s, %s, %s)""",
                    (id_vale, id_unidade, usado, CUPOM_ANTES, "Usado antes do cadastro no sistema", id_usuario))
    return obter(cur, id_unidade, id_vale), True


def cancelar(cur, id_unidade: int, id_vale: int, motivo: str, id_usuario: int) -> dict:
    v = _travar(cur, id_unidade, id_vale)
    if v["situacao"] == "ATIVO":
        raise HTTPException(status_code=409, detail="Este vale já foi pago e não pode ser cancelado por aqui.")
    if v["situacao"] == "CANCELADO":
        raise HTTPException(status_code=409, detail="Este vale já foi cancelado.")
    cur.execute("""UPDATE vales SET situacao = 'CANCELADO', motivo = %s, cancelado_em = now(),
                                    cancelado_por = %s WHERE id = %s""", (motivo, id_usuario, id_vale))
    return obter(cur, id_unidade, id_vale)


def valores_da_arte(v: dict) -> dict[str, str]:
    """O que se escreve na arte: os mesmos campos do cadastro, agora com os dados do vale."""
    if v["situacao"] != "ATIVO":
        raise HTTPException(status_code=409, detail="Confirme o pagamento antes de imprimir o vale.")
    # 🔑 03/12/2026 (dono): a validade é só a data; EMISSAO = o dia em que o pagamento foi aprovado (na casa).
    from zoneinfo import ZoneInfo
    emissao_dia = (v["confirmado_em"].astimezone(ZoneInfo(relogio.FUSO_DA_CASA)).date()
                   if v.get("confirmado_em") else None)
    return {"VALOR": em_reais(v["valor"]), "CODIGO": v["codigo"],
            "VALIDADE": f"{v['validade']:%d/%m/%Y}",
            "EMISSAO": f"{emissao_dia:%d/%m/%Y}" if emissao_dia else "",
            "NOME": v["presenteia"] or "", "PARA": v["recebe"] or ""}


def registrar_envio(cur, id_unidade: int, id_vale: int, telefone: str | None, id_usuario: int) -> dict:
    """O vale compartilhado pelo WhatsApp do celular da loja (pedido do dono, 02/12/2026).

    ⚠️ O sistema não manda a mensagem nem vê a entrega: registra que a pessoa compartilhou, quem e
    quando. Pode ser logo depois da confirmação ou dias depois; enviar de novo atualiza o registro.
    O telefone informado agora fica no vale; sem ele, o que já estava continua.
    """
    v = _travar(cur, id_unidade, id_vale)
    if v["situacao"] != "ATIVO":
        raise HTTPException(status_code=409, detail="Só se envia vale com o pagamento confirmado.")
    cur.execute("""UPDATE vales SET telefone = coalesce(%s, telefone), enviado_em = now(), enviado_por = %s
                    WHERE id = %s""", (_telefone(telefone), id_usuario, id_vale))
    return obter(cur, id_unidade, id_vale)


def codigo_completo(cur, id_unidade: int, id_vale: int) -> str:
    """O código inteiro, para o caixa copiar no cartão preenchido à mão (pedido do dono, 02/12/2026).

    ⚠️ Vale dinheiro: só de vale pago, e quem chama registra a consulta na auditoria (sem o código).
    """
    v = obter(cur, id_unidade, id_vale)
    if v["situacao"] != "ATIVO":
        raise HTTPException(status_code=409, detail="O código só existe depois da confirmação do pagamento.")
    return v["codigo"]


def valores_do_cartao(m: dict, valor: Decimal | None) -> dict[str, str]:
    """Os cartões em branco: só o valor, e só se for um da lista do modelo."""
    falta = falta_no_modelo(m)
    if falta:
        raise HTTPException(status_code=409, detail=falta)
    if valor is None:
        return {}
    if valor not in [Decimal(str(x)) for x in m["valores"]]:
        raise HTTPException(status_code=409, detail="Este valor não está na lista do modelo.")
    return {"VALOR": em_reais(valor)}


def _numero_na_mensagem(digitos: str) -> str:
    """(47) 2510-0971 / (47) 99999-0000 — o número como o cliente lê."""
    d = digitos[2:] if len(digitos) in (12, 13) and digitos.startswith("55") else digitos
    if len(d) not in (10, 11):
        return digitos
    return f"({d[:2]}) {d[2:-4]}-{d[-4:]}"


def cobranca(cur, id_unidade: int, id_vale: int) -> dict:
    """🔑 (08/12/2026, pedido do dono) O lembrete do vale que espera o pagamento — NÃO automático.

    *"algo que apareça quando está aguardando pagamento: temos uma emissão de vale pendente de pagamento, caso já
    tenha realizado, nos envie o comprovante pelo número … da loja"*. Sai pelo WhatsApp do celular da loja, como o
    envio do vale (`registrar_envio`): o sistema só monta o texto e a conversa. O número citado é o WhatsApp da LOJA,
    com o da empresa como segundo degrau — o mesmo do "Fale com a gente" do site.
    """
    v = obter(cur, id_unidade, id_vale)
    if v["situacao"] != "AGUARDANDO":
        raise HTTPException(status_code=409, detail="Só se cobra o vale que ainda espera o pagamento.")
    cur.execute("""SELECT u.whatsapp AS da_loja, e.whatsapp AS da_empresa,
                          coalesce(nullif(e.nome_fantasia, ''), nullif(e.razao_social, '')) AS casa
                     FROM unidades u LEFT JOIN empresa e ON e.id = 1 WHERE u.id = %s""", (id_unidade,))
    r = cur.fetchone() or {}
    numero = "".join(ch for ch in (r.get("da_loja") or r.get("da_empresa") or "") if ch.isdigit())
    nome = (v["comprador"] or v["presenteia"] or "").split(" ")[0].strip()
    a_pagar = v["preco"] if v.get("preco") is not None else v["valor"]
    texto = (f"Olá{', ' + nome if nome else ''}! Temos uma emissão de vale-presente de {em_reais(a_pagar)}"
             f"{' no ' + r['casa'] if r.get('casa') else ''} pendente de pagamento. Caso já tenha realizado, "
             "nos envie o comprovante "
             + (f"pelo número {_numero_na_mensagem(numero)} da loja." if numero else "por aqui."))
    return {"telefone": v["telefone"], "texto": texto, "numero_da_loja": numero or None}
