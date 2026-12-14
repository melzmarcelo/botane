"""Vales, o USO: consultar o saldo pelo código e dar baixa no que foi usado no caixa (migração 173).

🔑 **Pedido do dono (02/12/2026):** *"O cliente chega no caixa e apresenta o código; o caixa verifica se
é válido e se ainda tem saldo, pois pode haver baixas parciais. No PDV, informa a forma de pagamento
VALE; depois informa no Botané a baixa do saldo do código, total ou parcial, e em mais de um cupom. Ao
realizar a baixa, solicitar o número do cupom."*

    saldo = valor do vale − baixas + estornos      (nada se apaga: corrigir é estornar)

⚠️ **O PDV não diz qual vale foi usado**, só que o cupom teve VALE. Por isso a baixa é aqui, pelo código,
com o cupom; e o histórico mostra quanto o cupom tem em VALE no PDV (quando a venda já foi importada),
para conferir.
⚠️ **O vale vale em qualquer loja da casa** (o código é único no sistema); a baixa guarda a loja onde foi
usado (dono, 02/12/2026: "pode valer em qualquer loja"). ⚠️ **Vencido não baixa** (dono: "vencido não
aceita mesmo"), mas quem tem `vales.prorrogar` ajusta a data (`ajustar_validade`), com motivo e registro.
"""

import re
from datetime import date, timedelta
from decimal import Decimal

from fastapi import HTTPException

import relogio
from services import vales_emissao as emissao

_SO_LETRAS = re.compile(r"[^0-9A-Z]")

# O saldo de um vale, para usar como subconsulta (o `v` é o vale).
SALDO_SQL = """(v.valor - coalesce((SELECT sum(CASE WHEN b.tipo = 'BAIXA' THEN b.valor ELSE -b.valor END)
                                     FROM vale_baixas b WHERE b.id_vale = v.id), 0))"""


# 177: os vales ANTIGOS trazem o código de antes do sistema, de outro tamanho.
ANTIGO_MIN, ANTIGO_MAX = 4, 20


def normalizar(codigo: str) -> str:
    """O código como o caixa digitar (minúscula, com espaço, com ou sem traço) → a forma guardada, ou 422.

    Os do sistema têm 12 letras e números e se guardam XXXX-XXXX-XXXX. 🔑 (177) Os antigos, cadastrados com
    o código que o cliente já tinha, se guardam só com letras e números, em maiúscula (traço, ponto e espaço
    não contam): é a mesma regra na hora de cadastrar e na de procurar, então o caixa digita como estiver
    no papel.
    """
    c = _SO_LETRAS.sub("", (codigo or "").upper())
    # 🔑 183: a busca é pela `codigo_chave` (só letras e números), seja qual for a máscara do modelo — então
    # aqui não se formata mais: o vale do sistema (XXXX-XXXX-XXXX ou outra máscara) e o antigo casam igual.
    if not ANTIGO_MIN <= len(c) <= ANTIGO_MAX:
        raise HTTPException(status_code=422, detail="O código tem de 4 a 20 letras e números. "
                                                    "Confira o que foi digitado.")
    return c


def _bloqueio(v: dict, saldo: Decimal) -> str | None:
    """Por que este vale não pode ser usado agora, ou `None`."""
    if v["situacao"] == "AGUARDANDO":
        return "O pagamento deste vale ainda não foi confirmado: ele ainda não vale."
    if v["situacao"] == "CANCELADO":
        return "Este vale foi cancelado."
    if v["validade"] < relogio.hoje_da_casa():
        return f"Este vale venceu em {v['validade']:%d/%m/%Y}."
    if saldo <= 0:
        return "Este vale já foi todo usado: não tem saldo."
    return None


def _historico(cur, id_vale: int, valor: Decimal) -> list[dict]:
    """As baixas e estornos, do mais antigo ao mais novo, com o saldo depois de cada um e o PDV do cupom."""
    cur.execute(
        """SELECT b.id, b.tipo, b.valor, b.cupom, b.id_estornada, b.motivo, b.criado_em, b.id_unidade,
                  coalesce(u.apelido, u.nome) AS loja, us.nome AS criado_por,
                  EXISTS (SELECT 1 FROM vale_baixas e WHERE e.id_estornada = b.id) AS estornada
             FROM vale_baixas b
             JOIN unidades u ON u.id = b.id_unidade
             JOIN usuarios us ON us.id = b.criado_por
            WHERE b.id_vale = %s ORDER BY b.id""", (id_vale,))
    linhas = [dict(r) for r in cur.fetchall()]
    saldo = valor
    for b in linhas:
        saldo += -b["valor"] if b["tipo"] == "BAIXA" else b["valor"]
        b["saldo_depois"] = float(saldo)
        b["valor"] = float(b["valor"])
        b["pdv_vale"] = None
        if b["cupom"]:
            # 🔑 A conferência com o PDV: quanto ESTE cupom recebeu em VALE, se a venda já foi importada.
            cur.execute("""SELECT sum(p.valor) AS total FROM venda_pagamentos p JOIN vendas ve ON ve.id = p.id_venda
                            WHERE ve.id_unidade = %s AND ve.documento = %s AND p.grupo = 'VALE'""",
                        (b["id_unidade"], b["cupom"]))
            total = cur.fetchone()["total"]
            b["pdv_vale"] = float(total) if total is not None else None
    return linhas


def _vale(cur, id_vale: int) -> dict:
    cur.execute(f"""SELECT v.id, v.id_unidade, coalesce(u.apelido, u.nome) AS loja, m.nome AS modelo,
                           v.situacao, v.valor, v.validade, v.presenteia, v.recebe, v.codigo,
                           v.confirmado_em, v.origem, {SALDO_SQL} AS saldo
                      FROM vales v
                      JOIN vale_modelos m ON m.id = v.id_modelo
                      JOIN unidades u ON u.id = v.id_unidade
                     WHERE v.id = %s""", (id_vale,))
    v = cur.fetchone()
    if not v:
        raise HTTPException(status_code=404, detail="Vale não encontrado.")
    return dict(v)


def ficha(cur, id_vale: int) -> dict:
    """O vale para a tela do caixa: saldo, se pode usar, e o histórico. ⚠️ Sem o código inteiro."""
    v = _vale(cur, id_vale)
    bloqueio = _bloqueio(v, v["saldo"])
    return {
        "id": v["id"], "loja": v["loja"], "modelo": v["modelo"], "situacao": v["situacao"],
        "valor": float(v["valor"]), "saldo": float(v["saldo"]), "validade": v["validade"],
        "vencido": bool(v["validade"] and v["validade"] < relogio.hoje_da_casa()),
        "presenteia": v["presenteia"], "recebe": v["recebe"], "origem": v["origem"],
        "codigo_final": v["codigo"][-4:] if v["codigo"] else None,
        "pode_usar": bloqueio is None, "bloqueio": bloqueio,
        "historico": _historico(cur, id_vale, v["valor"]),
        "ajustes_validade": _ajustes(cur, id_vale),
    }


def _ajustes(cur, id_vale: int) -> list[dict]:
    """Os ajustes da data de vencimento, do mais antigo ao mais novo."""
    cur.execute("""SELECT a.id, a.validade_antes, a.validade_nova, a.motivo, a.criado_em,
                          coalesce(u.apelido, u.nome) AS loja, us.nome AS criado_por
                     FROM vale_validades a
                     JOIN unidades u ON u.id = a.id_unidade
                     JOIN usuarios us ON us.id = a.criado_por
                    WHERE a.id_vale = %s ORDER BY a.id""", (id_vale,))
    return [dict(r) for r in cur.fetchall()]


# Até quantos anos à frente se pode jogar o vencimento (contra o dedo que digita 2062).
ANOS_NO_MAXIMO = 5


def ajustar_validade(cur, id_unidade: int, id_vale: int, nova: date, motivo: str,
                     id_usuario: int) -> date:
    """Muda a data de vencimento de um vale PAGO. Devolve a data de antes.

    🔑 Pedido do dono (02/12/2026): "caso tenha permissão, pode haver ajuste na data de vencimento".
    Serve para prorrogar e para reativar um vencido. ⚠️ Não aceita data passada (o vale já nasceria vencido)
    nem a mesma data.
    """
    cur.execute("SELECT situacao, validade FROM vales WHERE id = %s FOR UPDATE", (id_vale,))
    v = cur.fetchone()
    if not v:
        raise HTTPException(status_code=404, detail="Vale não encontrado.")
    if v["situacao"] != "ATIVO":
        raise HTTPException(status_code=409, detail="Só se ajusta o vencimento de vale pago.")
    hoje = relogio.hoje_da_casa()
    if nova < hoje:
        raise HTTPException(status_code=422, detail="A nova data não pode ser no passado.")
    if nova > hoje + timedelta(days=365 * ANOS_NO_MAXIMO):
        raise HTTPException(status_code=422, detail=f"A nova data pode ser até {ANOS_NO_MAXIMO} anos à frente.")
    if nova == v["validade"]:
        raise HTTPException(status_code=409, detail="O vale já vence nesta data.")
    cur.execute("UPDATE vales SET validade = %s WHERE id = %s", (nova, id_vale))
    cur.execute("""INSERT INTO vale_validades (id_vale, id_unidade, validade_antes, validade_nova, motivo, criado_por)
                   VALUES (%s, %s, %s, %s, %s, %s)""", (id_vale, id_unidade, v["validade"], nova, motivo, id_usuario))
    return v["validade"]


def por_codigo(cur, codigo: str) -> int:
    """O id do vale deste código. Código que não existe: 404 com a mesma frase para todos."""
    cur.execute("SELECT id FROM vales WHERE codigo_chave = %s", (normalizar(codigo),))
    r = cur.fetchone()
    if not r:
        raise HTTPException(status_code=404, detail="Nenhum vale com este código. Confira as letras e os números.")
    return r["id"]


def baixar(cur, id_unidade: int, id_vale: int, valor: Decimal, cupom: str | None, chave: str,
           id_usuario: int) -> tuple[dict, bool]:
    """A baixa do que foi usado no caixa. Devolve (baixa, nova?).

    ⚠️ Trava o vale ANTES de somar: duas baixas juntas não podem passar do saldo.
    """
    cur.execute("SELECT 1 FROM vales WHERE id = %s FOR UPDATE", (id_vale,))
    if not cur.fetchone():
        raise HTTPException(status_code=404, detail="Vale não encontrado.")
    cur.execute("SELECT id, valor, cupom FROM vale_baixas WHERE id_vale = %s AND chave = %s", (id_vale, chave))
    repetida = cur.fetchone()
    if repetida:
        if (repetida["valor"], repetida["cupom"]) != (valor, cupom):
            raise HTTPException(status_code=409, detail="Esta baixa já foi registrada com outros dados. "
                                                        "Recarregue o vale e confira o histórico.")
        return dict(repetida), False
    v = _vale(cur, id_vale)
    bloqueio = _bloqueio(v, v["saldo"])
    if bloqueio:
        raise HTTPException(status_code=409, detail=bloqueio)
    if valor > v["saldo"]:
        raise HTTPException(status_code=409, detail=f"O vale tem só {emissao.em_reais(v['saldo'])} de saldo.")
    cur.execute("""INSERT INTO vale_baixas (id_vale, id_unidade, tipo, valor, cupom, chave, criado_por)
                   VALUES (%s, %s, 'BAIXA', %s, %s, %s, %s) RETURNING id, valor, cupom""",
                (id_vale, id_unidade, valor, cupom, chave, id_usuario))
    return dict(cur.fetchone()), True


def estornar(cur, id_unidade: int, id_baixa: int, motivo: str, id_usuario: int) -> tuple[int, dict]:
    """Devolve uma baixa feita por engano (uma linha nova, a baixa fica). Devolve (id do vale, estorno)."""
    cur.execute("SELECT id_vale FROM vale_baixas WHERE id = %s", (id_baixa,))
    r = cur.fetchone()
    if not r:
        raise HTTPException(status_code=404, detail="Baixa não encontrada.")
    cur.execute("SELECT 1 FROM vales WHERE id = %s FOR UPDATE", (r["id_vale"],))
    cur.execute("""SELECT b.tipo, b.valor, b.cupom,
                          EXISTS (SELECT 1 FROM vale_baixas e WHERE e.id_estornada = b.id) AS estornada
                     FROM vale_baixas b WHERE b.id = %s""", (id_baixa,))
    b = cur.fetchone()
    if b["tipo"] != "BAIXA":
        raise HTTPException(status_code=409, detail="Só se estorna uma baixa.")
    if b["estornada"]:
        raise HTTPException(status_code=409, detail="Esta baixa já foi estornada.")
    cur.execute("""INSERT INTO vale_baixas (id_vale, id_unidade, tipo, valor, id_estornada, motivo, criado_por)
                   VALUES (%s, %s, 'ESTORNO', %s, %s, %s, %s) RETURNING id, valor""",
                (r["id_vale"], id_unidade, b["valor"], id_baixa, motivo, id_usuario))
    return r["id_vale"], {**dict(cur.fetchone()), "cupom": b["cupom"]}
