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
FORMAS = {"PIX": "Pix", "DINHEIRO": "Dinheiro", "CREDITO": "Crédito", "DEBITO": "Débito", "PDV": "PDV"}

_SQL = """SELECT v.id, v.id_unidade, v.id_modelo, m.nome AS modelo, v.situacao, v.valor, v.validade_meses,
                 v.presenteia, v.recebe, v.codigo, v.validade, v.valor_pago, v.forma_pagamento, v.cupom,
                 v.confirmado_em, uc.nome AS confirmado_por, v.motivo, v.cancelado_em,
                 v.telefone, v.enviado_em, uv.nome AS enviado_por,
                 v.origem, v.comprador, v.token, v.comprovante_url, v.comprovante_em,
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


def gerar_codigo() -> str:
    """Aleatório do sistema (`secrets`), em três grupos: XXXX-XXXX-XXXX."""
    c = "".join(secrets.choice(ALFABETO) for _ in range(TAMANHO))
    return "-".join(c[i:i + 4] for i in range(0, TAMANHO, 4))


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
            "codigo_final": codigo[-4:] if codigo else None, "vencido": vencido}


def consulta(id_unidade: int, situacao: str | None, busca: str | None,
             origem: str | None = None) -> tuple[str, list]:
    """A lista, do mais novo para o mais antigo. ⚠️ Não busca pelo código: ele não é dado de lista.

    🔑 Os do site com comprovante e ainda sem confirmação vêm PRIMEIRO: é o cliente esperando.
    """
    sql, params = f"{_SQL} WHERE v.id_unidade = %s", [id_unidade]
    if situacao:
        sql += " AND v.situacao = %s"
        params.append(situacao)
    if origem:
        sql += " AND v.origem = %s"
        params.append(origem)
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
    return [{"id": m["id"], "nome": m["nome"], "valores": m["valores"], "validade_meses": m["validade_meses"]}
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
        """INSERT INTO vales (id_unidade, id_modelo, valor, validade_meses, presenteia, recebe,
                              telefone, chave, criado_por)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
           ON CONFLICT (id_unidade, chave) DO NOTHING RETURNING id""",
        (id_unidade, m["id"], d["valor"], m["validade_meses"], d["presenteia"], d["recebe"],
         d["telefone"], d["chave"], id_usuario))
    novo = cur.fetchone()
    if not novo:  # o outro toque gravou no meio do caminho
        return repetido(), False
    return obter(cur, id_unidade, novo["id"]), True


def confirmar(cur, id_unidade: int, id_vale: int, valor_pago: Decimal | None, forma: str,
              id_usuario: int, cupom: str | None = None) -> tuple[dict, bool]:
    """O pagamento conferido: gera o código e a validade. Devolve (vale, confirmou agora?)."""
    v = _travar(cur, id_unidade, id_vale)
    pago = valor_pago if valor_pago is not None else v["valor"]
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
    for _ in range(5):
        codigo = gerar_codigo()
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
            if getattr(getattr(e, "diag", None), "constraint_name", None) != "ux_vale_codigo":
                raise
            continue
        cur.execute("RELEASE SAVEPOINT codigo_do_vale")
        return obter(cur, id_unidade, id_vale), True
    raise HTTPException(status_code=503, detail="Não foi possível gerar o código agora. Tente de novo.")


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
    return {"VALOR": em_reais(v["valor"]), "CODIGO": v["codigo"],
            "VALIDADE": f"{vales.ROTULO_VALIDADE} {v['validade']:%d/%m/%Y}",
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
