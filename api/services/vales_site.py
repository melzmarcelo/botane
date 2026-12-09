"""Vales vendidos pelo SITE (o app dos catálogos) — migração 173.

🔑 **Pedido do dono (02/12/2026):** *"disponibilizar a venda via app de catálogos, onde o usuário pode
criar o seu vale disponível, realizar o pagamento via chave Pix que seja configurada, enviar o
comprovante à loja e esta confirmar o pagamento e enviar o vale para o cliente."*

    site: escolhe o modelo e o valor ─▶ vale AGUARDANDO (origem SITE) + Pix copia e cola com o valor
          envia o comprovante       ─▶ a loja vê na Emissão (o alerta avisa)
    loja: confirma o pagamento      ─▶ ATIVO, nasce o código (o fluxo de sempre)
          envia pelo WhatsApp        ─▶ o mesmo botão da venda pelo WhatsApp

⚠️ **Até 03/12/2026 o site nunca recebia o código.** O cliente acompanha pelo `token` (situação, Pix, comprovante),
e o vale pronto chega pela loja. 🔴 Desde então, por DECISÃO DO DONO (perguntado com o risco), o vale PAGO mostra o
código inteiro em Meus vales e no recibo — e quem souber o telefone do cliente o vê (`para_o_site`).
⚠️ **O sistema não vê o Pix** (estático, sem banco integrado): quem confere é a loja.
⚠️ Só um cliente CADASTRADO compra (a identificação de sempre do site, pelo telefone).
"""

import secrets
from decimal import Decimal

from fastapi import HTTPException

from services import pix, vales
from services import vales_emissao as emissao

# Quantos vales sem pagamento um telefone pode ter abertos ao mesmo tempo: segura quem enche a lista
# da loja de pedidos que nunca vai pagar.
LIMITE_ABERTOS = 3

_PADRAO = {"ligado": False, "tipo_chave": None, "chave_pix": None, "recebedor": None,
           "cidade": None, "instrucoes": None, "atualizado_em": None}


def config(cur, id_unidade: int) -> dict:
    """O liga/desliga e o recado (daqui) mais a chave Pix, que desde a 189 é do CADASTRO DA LOJA.

    ⚠️ `chave_pix` só aparece quando a chave da loja está COMPLETA (com recebedor e cidade): todo o código que
    pergunta "tem chave?" continua certo sem saber da mudança.
    """
    cur.execute("SELECT ligado, instrucoes, atualizado_em FROM vale_site_config WHERE id_unidade = %s",
                (id_unidade,))
    r = cur.fetchone()
    c = {k: _PADRAO[k] for k in ("ligado", "instrucoes", "atualizado_em")} | (dict(r) if r else {})
    p = pix.da_loja(cur, id_unidade)
    if not pix.completa(p):
        p = {"tipo_chave": p["tipo_chave"], "chave_pix": None, "recebedor": p["recebedor"], "cidade": p["cidade"]}
    return c | p


def gravar_config(cur, id_unidade: int, d: dict, id_usuario: int) -> dict:
    """Grava o liga/desliga e o recado. 🔑 189: a chave Pix NÃO é mais daqui — é do cadastro da loja."""
    if d["ligado"] and not pix.completa(pix.da_loja(cur, id_unidade)):
        raise HTTPException(status_code=422,
                            detail="Cadastre a chave Pix da loja (com o nome de quem recebe e a cidade) em "
                                   "Administração ▸ Lojas antes de ligar a venda pelo site.")
    cur.execute(
        """INSERT INTO vale_site_config (id_unidade, ligado, instrucoes, atualizado_em, atualizado_por)
           VALUES (%s, %s, %s, now(), %s)
           ON CONFLICT (id_unidade) DO UPDATE SET
               ligado = EXCLUDED.ligado, instrucoes = EXCLUDED.instrucoes,
               atualizado_em = now(), atualizado_por = EXCLUDED.atualizado_por""",
        (id_unidade, d["ligado"], d.get("instrucoes"), id_usuario))
    return config(cur, id_unidade)


def modelos_do_site(cur, id_unidade: int) -> list[dict]:
    """Os modelos marcados para o site e prontos para emitir (a mesma regra do balcão)."""
    return [m for m in vales.listar(cur, id_unidade)
            if m["ativo"] and m["no_site"] and not emissao.falta_no_modelo(m)]


def no_site(cur, id_unidade: int) -> bool:
    """O site mostra o botão "Vale-presente"? Ligado, com a chave, e com algum modelo pronto."""
    c = config(cur, id_unidade)
    return bool(c["ligado"] and c["chave_pix"]) and bool(modelos_do_site(cur, id_unidade))


def vitrine(cur, id_unidade: int) -> dict:
    """O que o site mostra para escolher. ⚠️ Montado à mão: nada de id de usuário nem de dado interno."""
    c = config(cur, id_unidade)
    if not (c["ligado"] and c["chave_pix"]):
        return {"ligado": False, "modelos": []}
    return {
        "ligado": True,
        "instrucoes": c["instrucoes"],
        "modelos": [{"id": m["id"], "nome": m["nome"], "valores": m["valores"],
                     # 177: quanto se paga por cada valor (com o desconto do modelo), na mesma ordem.
                     "precos": m["precos"],
                     "validade_meses": m["validade_meses"],
                     # O fundo já é público (`/arquivos`); o vale pronto, com código, nunca.
                     "imagem_url": m["imagem_url"],
                     "imagem_largura": m["imagem_largura"], "imagem_altura": m["imagem_altura"]}
                    for m in modelos_do_site(cur, id_unidade)],
    }


def _txid(id_vale: int) -> str:
    """O identificador que vai no Pix e aparece no extrato: a loja acha o vale por ele."""
    return f"VALE{id_vale}"


def cobrar(v: dict) -> Decimal:
    """🔑 (177) O que o Pix cobra: o preço com desconto combinado no pedido, ou o valor do vale."""
    return v["preco"] if v.get("preco") is not None else v["valor"]


def para_o_site(cur, v: dict) -> dict:
    """A compra como o CLIENTE a vê. ⚠️ Sem o código, sem quem confirmou, sem id interno."""
    saida = {
        "token": v["token"], "situacao": v["situacao"], "modelo": v["modelo"],
        "valor": float(v["valor"]), "presenteia": v["presenteia"], "recebe": v["recebe"],
        "preco": float(cobrar(v)),
        "criado_em": v["criado_em"], "comprovante_enviado": bool(v["comprovante_url"]),
        "comprovante_em": v["comprovante_em"], "referencia": _txid(v["id"]),
        # 🔴 DECISÃO DO DONO (03/12/2026): "o código inteiro" em Meus vales, do vale PAGO. Perguntado com o risco à
        # vista — o site identifica só pelo telefone digitado, então quem souber o telefone do cliente vê o código e
        # pode gastar o saldo. Antes da confirmação o código nem existe.
        "codigo": v["codigo"] if v["situacao"] == "ATIVO" else None,
        "validade": v["validade"] if v["situacao"] == "ATIVO" else None,
        # 173: o cliente vê quanto ainda tem (as baixas são do caixa).
        "saldo": float(v["saldo"]) if v["situacao"] == "ATIVO" else None,
        "enviado": bool(v["enviado_em"]),
        "motivo": v["motivo"] if v["situacao"] == "CANCELADO" else None,
        "pix": None,
    }
    if v["situacao"] == "AGUARDANDO":
        c = config(cur, v["id_unidade"])
        if c["chave_pix"]:
            saida["pix"] = {
                "copia_e_cola": pix.copia_e_cola(c["chave_pix"], c["recebedor"] or "", c["cidade"] or "",
                                                 cobrar(v), _txid(v["id"])),
                "chave": c["chave_pix"], "tipo": pix.TIPOS.get(c["tipo_chave"], ""),
                "recebedor": c["recebedor"], "instrucoes": c["instrucoes"],
            }
    return saida


def comprar(cur, id_unidade: int, cliente: dict, d: dict) -> tuple[dict, bool]:
    """O pedido do cliente, aguardando o Pix. Devolve (vale, nasceu agora?).

    ⚠️ Toque duplo (a mesma `chave`) devolve a MESMA compra; a mesma chave com outros dados é 409.
    """
    def repetido():
        cur.execute("SELECT id FROM vales WHERE id_unidade = %s AND chave = %s", (id_unidade, d["chave"]))
        r = cur.fetchone()
        if not r:
            return None
        v = emissao.obter(cur, id_unidade, r["id"])
        if v["origem"] != "SITE" or (v["telefone"], v["id_modelo"], v["valor"], v["presenteia"], v["recebe"]) != (
                cliente["telefone"], d["id_modelo"], d["valor"], d["presenteia"], d["recebe"]):
            raise HTTPException(status_code=409, detail="Este vale já foi pedido com outros dados. Recarregue a página.")
        return v

    achado = repetido()
    if achado:
        return achado, False
    # 🔴 (09/12/2026, pedido do dono) O site atual não deixa pedir sem escolher o cartão (199). Pedido sem ele vem de
    # uma PÁGINA VELHA aberta no celular (caso real: o vale 8, 08/12 20:26, de uma aba de antes de 07/12): recusar e
    # mandar atualizar, em vez de gravar o vale sem saber se a casa imprime ou manda pelo WhatsApp.
    if not d.get("cartao"):
        raise HTTPException(status_code=409, detail="Há uma versão nova do site. Atualize a página para continuar.")
    if not no_site(cur, id_unidade):
        raise HTTPException(status_code=404, detail="A venda de vales pelo site não está disponível.")
    m = vales.obter(cur, id_unidade, d["id_modelo"], travar=True)
    if not (m["ativo"] and m["no_site"]) or emissao.falta_no_modelo(m):
        raise HTTPException(status_code=404, detail="Este vale não está à venda pelo site.")
    if d["valor"] not in [Decimal(str(x)) for x in m["valores"]]:
        raise HTTPException(status_code=409, detail="Este valor não está disponível para este vale.")
    # ⚠️ A trava por telefone serializa dois pedidos juntos: os dois veriam "2 abertos" e passariam.
    cur.execute("SELECT pg_advisory_xact_lock(hashtext('vales_site'), %s)", (cliente["id"],))
    cur.execute("""SELECT count(*) AS n FROM vales
                    WHERE id_unidade = %s AND origem = 'SITE' AND telefone = %s AND situacao = 'AGUARDANDO'""",
                (id_unidade, cliente["telefone"]))
    if cur.fetchone()["n"] >= LIMITE_ABERTOS:
        raise HTTPException(status_code=409,
                            detail=f"Você já tem {LIMITE_ABERTOS} vales esperando pagamento. Pague ou fale com "
                                   "a casa antes de pedir outro.")
    cur.execute(
        """INSERT INTO vales (id_unidade, id_modelo, valor, preco, validade_meses, presenteia, recebe, telefone,
                              origem, comprador, token, chave, cartao)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'SITE', %s, %s, %s, %s)
           ON CONFLICT (id_unidade, chave) DO NOTHING RETURNING id""",
        (id_unidade, m["id"], d["valor"], vales.preco(m, d["valor"]), m["validade_meses"], d["presenteia"], d["recebe"],
         cliente["telefone"], cliente["nome"], secrets.token_urlsafe(24), d["chave"], d.get("cartao")))
    novo = cur.fetchone()
    if not novo:
        return repetido(), False
    return emissao.obter(cur, id_unidade, novo["id"]), True


def por_token(cur, id_unidade: int, token: str, travar: bool = False) -> dict:
    """A compra pelo token do site. Token desconhecido: 404 (o mesmo para todos)."""
    if not token or len(token) > 64:
        raise HTTPException(status_code=404, detail="Vale não encontrado.")
    cur.execute("SELECT id FROM vales WHERE id_unidade = %s AND token = %s AND origem = 'SITE'"
                + (" FOR UPDATE" if travar else ""), (id_unidade, token))
    r = cur.fetchone()
    if not r:
        raise HTTPException(status_code=404, detail="Vale não encontrado.")
    return emissao.obter(cur, id_unidade, r["id"])


def copia_e_cola(cur, v: dict) -> str:
    if v["situacao"] != "AGUARDANDO":
        raise HTTPException(status_code=409, detail="Este vale não está esperando pagamento.")
    c = config(cur, v["id_unidade"])
    if not c["chave_pix"]:
        raise HTTPException(status_code=409, detail="A casa ainda não configurou a chave Pix.")
    return pix.copia_e_cola(c["chave_pix"], c["recebedor"] or "", c["cidade"] or "", cobrar(v), _txid(v["id"]))


def guardar_comprovante(cur, v: dict, url: str) -> str | None:
    """Aponta o vale para o comprovante novo. Devolve o anterior, para quem chamou apagar."""
    if v["situacao"] != "AGUARDANDO":
        raise HTTPException(status_code=409, detail="Este vale não está mais esperando pagamento.")
    cur.execute("UPDATE vales SET comprovante_url = %s, comprovante_em = now() WHERE id = %s", (url, v["id"]))
    return v["comprovante_url"]


def meus(cur, id_unidade: int, telefone: str) -> list[dict]:
    """As compras pelo site deste telefone, as mais novas primeiro (as 20 últimas)."""
    cur.execute("""SELECT id FROM vales WHERE id_unidade = %s AND origem = 'SITE' AND telefone = %s
                    ORDER BY id DESC LIMIT 20""", (id_unidade, telefone))
    return [para_o_site(cur, emissao.obter(cur, id_unidade, r["id"])) for r in cur.fetchall()]
