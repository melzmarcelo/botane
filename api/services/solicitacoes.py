"""Solicitação entre lojas: a filial pede, a matriz monta a remessa (migração 178).

🔑 Pedido do dono (03/12/2026): "a filial cria um lote com os produtos que precisam ser solicitados; a matriz gera um
lote de transferência com o que vai mandar, podendo adicionar novos e apontar quais não vão, e os pendentes ficam para
um novo lote gerado automaticamente."

- A solicitação NÃO mexe no estoque: é um pedido. Quem mexe é a remessa que ela vira (e só no recebimento, 047).
- Atender = criar UMA remessa (`transferencias.enviar`) com a origem em cada item. O que foi pedido e não foi (ou foi
  a menos) vira uma solicitação NOVA, aberta, apontando para esta (`id_solicitacao_origem`). Esta fica ATENDIDA.
- Produto que a matriz acrescentou sem ter sido pedido vai na remessa e não gera pendência.
"""

from decimal import Decimal

from fastapi import HTTPException

from services import transferencias
from services.custos import dec

ABERTA, ATENDIDA, CANCELADA = "ABERTA", "ATENDIDA", "CANCELADA"


def _loja(cur, id_unidade: int) -> dict:
    cur.execute("SELECT id, nome, apelido, matriz, ativo FROM unidades WHERE id = %s", (id_unidade,))
    u = cur.fetchone()
    if not u or not u["ativo"]:
        raise HTTPException(status_code=404, detail="Loja não encontrada.")
    return u


def opcoes(cur, id_unidade: int) -> dict:
    """De quem a loja atual pode pedir (as outras lojas ativas, a matriz primeiro) e para onde vai (os locais dela)."""
    cur.execute("""SELECT id, nome, apelido, matriz FROM unidades
                    WHERE ativo AND id <> %s ORDER BY matriz DESC, nome""", (id_unidade,))
    fornecedoras = cur.fetchall()
    cur.execute("""SELECT id, nome, principal FROM locais_estoque
                    WHERE ativo AND id_unidade = %s ORDER BY principal DESC, nome""", (id_unidade,))
    return {"fornecedoras": fornecedoras, "destinos": cur.fetchall()}


def _inserir(cur, *, id_solicitante: int, id_fornecedora: int, id_local_destino: int, itens: list[dict],
             id_usuario: int, observacao: str | None, chave=None, id_origem: int | None = None) -> int:
    cur.execute(
        """INSERT INTO transferencia_solicitacoes
               (id_unidade_solicitante, id_local_destino, id_unidade_fornecedora, observacao,
                id_solicitacao_origem, chave, id_usuario_criacao)
           VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id""",
        (id_solicitante, id_local_destino, id_fornecedora, observacao, id_origem,
         str(chave) if chave else None, id_usuario))
    id_sol = cur.fetchone()["id"]
    for i in itens:
        cur.execute(
            """INSERT INTO transferencia_solicitacao_itens (id_solicitacao, id_produto, quantidade, observacao)
               VALUES (%s, %s, %s, %s)""",
            (id_sol, i["id_produto"], i["quantidade"], i.get("observacao")))
    return id_sol


def criar(cur, *, id_unidade: int, corpo: dict, id_usuario: int) -> tuple[dict, bool]:
    """A filial pede. Devolve `(solicitação, nova?)`; a mesma chave devolve a mesma (toque duplo)."""
    cur.execute("SELECT id FROM transferencia_solicitacoes WHERE chave = %s", (str(corpo["chave"]),))
    antes = cur.fetchone()
    if antes:
        return obter(cur, antes["id"]), False
    if corpo.get("id_unidade_fornecedora"):
        fornecedora = _loja(cur, corpo["id_unidade_fornecedora"])
    else:
        cur.execute("SELECT id FROM unidades WHERE ativo AND matriz AND id <> %s ORDER BY id LIMIT 1", (id_unidade,))
        m = cur.fetchone()
        if not m:
            raise HTTPException(status_code=400, detail="Diga de qual loja vai pedir.")
        fornecedora = _loja(cur, m["id"])
    if fornecedora["id"] == id_unidade:
        raise HTTPException(status_code=400, detail="A loja não pede para ela mesma: escolha outra loja.")
    cur.execute("SELECT id, nome, id_unidade, ativo FROM locais_estoque WHERE id = %s",
                (corpo["id_local_destino"],))
    destino = cur.fetchone()
    if not destino or destino["id_unidade"] != id_unidade:
        raise HTTPException(status_code=400, detail="O local que recebe precisa ser desta loja.")
    if not destino["ativo"]:
        raise HTTPException(status_code=400, detail=f"{destino['nome']} está desativado.")
    vistos: set[int] = set()
    for i in corpo["itens"]:
        if i["id_produto"] in vistos:
            raise HTTPException(status_code=400, detail="O mesmo produto aparece duas vezes. Some as quantidades.")
        vistos.add(i["id_produto"])
        cur.execute("SELECT nome, controla_estoque FROM produtos WHERE id = %s", (i["id_produto"],))
        p = cur.fetchone()
        if not p:
            raise HTTPException(status_code=404, detail="Produto não encontrado.")
        if not p["controla_estoque"]:
            raise HTTPException(status_code=400, detail=f"{p['nome']} não controla estoque.")
    id_sol = _inserir(cur, id_solicitante=id_unidade, id_fornecedora=fornecedora["id"],
                      id_local_destino=destino["id"], itens=corpo["itens"], id_usuario=id_usuario,
                      observacao=(corpo.get("observacao") or "").strip() or None, chave=corpo["chave"])
    # 184: o WhatsApp da loja que ATENDE, se ela marcou "solicitação de outra loja" em Notificações da loja.
    from services import notificacoes_loja
    notificacoes_loja.avisar(
        cur, fornecedora["id"], "solicitacao_recebida",
        [notificacoes_loja.loja(cur, id_unidade), id_sol, notificacoes_loja.loja(cur, fornecedora["id"]),
         len(corpo["itens"])], str(id_sol))
    return obter(cur, id_sol), True


def consulta_da_lista(*, id_unidade: int, status: str | None) -> tuple[str, tuple]:
    """As solicitações em que a loja atual é um dos lados: as que ela fez e as que ela atende."""
    sql = """
SELECT s.id, s.status, s.criada_em, s.atendida_em, s.observacao, s.id_transferencia, s.id_solicitacao_origem,
       s.id_unidade_solicitante, s.id_unidade_fornecedora,
       us.nome AS loja_solicitante, uf.nome AS loja_fornecedora, ld.nome AS local_destino,
       uc.nome AS criada_por,
       (SELECT count(*) FROM transferencia_solicitacao_itens i WHERE i.id_solicitacao = s.id) AS itens
  FROM transferencia_solicitacoes s
  JOIN unidades us ON us.id = s.id_unidade_solicitante
  JOIN unidades uf ON uf.id = s.id_unidade_fornecedora
  JOIN locais_estoque ld ON ld.id = s.id_local_destino
  JOIN usuarios uc ON uc.id = s.id_usuario_criacao
 WHERE (%s::text IS NULL OR s.status = %s)
   AND (s.id_unidade_solicitante = %s OR s.id_unidade_fornecedora = %s)
 ORDER BY s.criada_em DESC, s.id DESC"""
    return sql, (status, status, id_unidade, id_unidade)


def _cabecalho(cur, id_sol: int, travar: bool = False) -> dict:
    cur.execute("SELECT * FROM transferencia_solicitacoes WHERE id = %s" + (" FOR UPDATE" if travar else ""),
                (id_sol,))
    s = cur.fetchone()
    if not s:
        raise HTTPException(status_code=404, detail="Solicitação não encontrada.")
    return s


def obter(cur, id_sol: int) -> dict:
    """A solicitação, cada item com onde ele tem saldo NA LOJA QUE FORNECE (é o que a matriz precisa para montar)."""
    _cabecalho(cur, id_sol)
    cur.execute(
        """SELECT s.*, us.nome AS loja_solicitante, uf.nome AS loja_fornecedora, ld.nome AS local_destino,
                  uc.nome AS criada_por, ua.nome AS atendida_por,
                  (SELECT p.id FROM transferencia_solicitacoes p WHERE p.id_solicitacao_origem = s.id
                    ORDER BY p.id LIMIT 1) AS id_pendencias
             FROM transferencia_solicitacoes s
             JOIN unidades us ON us.id = s.id_unidade_solicitante
             JOIN unidades uf ON uf.id = s.id_unidade_fornecedora
             JOIN locais_estoque ld ON ld.id = s.id_local_destino
             JOIN usuarios uc ON uc.id = s.id_usuario_criacao
             LEFT JOIN usuarios ua ON ua.id = s.id_usuario_atendimento
            WHERE s.id = %s""", (id_sol,))
    s = cur.fetchone()
    cur.execute(
        """SELECT i.id, i.id_produto, p.nome AS produto, p.codigo, p.um_estoque AS um, i.quantidade,
                  i.qtd_atendida, i.observacao,
                  coalesce((SELECT json_agg(json_build_object('id_local', l.id, 'local', l.nome,
                                                              'quantidade', sa.quantidade) ORDER BY sa.quantidade DESC)
                              FROM estoque_saldos sa JOIN locais_estoque l ON l.id = sa.id_local
                             WHERE sa.id_produto = i.id_produto AND l.id_unidade = %s AND l.ativo
                               AND sa.quantidade > 0), '[]'::json) AS onde_tem
             FROM transferencia_solicitacao_itens i JOIN produtos p ON p.id = i.id_produto
            WHERE i.id_solicitacao = %s ORDER BY p.nome""", (s["id_unidade_fornecedora"], id_sol))
    itens = cur.fetchall()
    for i in itens:
        i["quantidade"] = float(i["quantidade"])
        i["qtd_atendida"] = None if i["qtd_atendida"] is None else float(i["qtd_atendida"])
        for o in i["onde_tem"]:
            o["quantidade"] = float(o["quantidade"])
    return {**s, "itens": itens}


def cancelar(cur, *, id_sol: int, id_usuario: int) -> dict:
    s = _cabecalho(cur, id_sol, travar=True)
    if s["status"] != ABERTA:
        raise HTTPException(status_code=409, detail="Só a solicitação aberta pode ser cancelada.")
    cur.execute("""UPDATE transferencia_solicitacoes
                      SET status = %s, cancelada_em = now(), id_usuario_cancelamento = %s WHERE id = %s""",
                (CANCELADA, id_usuario, id_sol))
    return {"id": id_sol, "status": CANCELADA}


def excluir(cur, *, id_sol: int) -> dict:
    """APAGA a solicitação — só o programador (pedido do dono, 10/12/2026).

    ⚠️ Não mexe em estoque: solicitação não lança nada. A remessa que a atendeu FICA (ela, sim,
    tem movimento) e só perde o ponteiro; para tirá-la também, Excluir na remessa.
    """
    s = _cabecalho(cur, id_sol, travar=True)
    cur.execute("UPDATE transferencias SET id_solicitacao = NULL WHERE id_solicitacao = %s", (id_sol,))
    cur.execute("""UPDATE transferencia_solicitacoes SET id_solicitacao_origem = NULL
                    WHERE id_solicitacao_origem = %s""", (id_sol,))
    cur.execute("DELETE FROM transferencia_solicitacoes WHERE id = %s", (id_sol,))
    return {"id": id_sol, "status_anterior": s["status"], "id_transferencia": s.get("id_transferencia")}


def atender(cur, *, id_sol: int, corpo: dict, id_usuario: int) -> dict:
    """A matriz manda o que vai: UMA remessa, e o que ficou de fora vira a solicitação das pendências.

    A mesma `chave` devolve o mesmo atendimento (toque duplo, rede que caiu depois de gravar).
    """
    s = _cabecalho(cur, id_sol, travar=True)
    if s["status"] == ATENDIDA and s["chave_atendimento"] and str(s["chave_atendimento"]) == str(corpo["chave"]):
        return _resposta(cur, s, repetido=True)
    if s["status"] != ABERTA:
        raise HTTPException(status_code=409, detail=("Esta solicitação já foi atendida." if s["status"] == ATENDIDA
                                                     else "Esta solicitação foi cancelada."))
    itens = corpo["itens"]
    for i in itens:
        cur.execute("SELECT id_unidade FROM locais_estoque WHERE id = %s", (i["id_local_origem"],))
        l = cur.fetchone()
        if not l or l["id_unidade"] != s["id_unidade_fornecedora"]:
            raise HTTPException(status_code=400, detail="Cada produto sai de um local da loja que atende.")
    remessa = transferencias.enviar(
        cur, id_local_destino=s["id_local_destino"], itens=itens, id_usuario=id_usuario,
        observacao=corpo.get("observacao") or f"Solicitação {id_sol}", id_solicitacao=id_sol)

    enviado: dict[int, Decimal] = {}
    for i in itens:
        enviado[i["id_produto"]] = enviado.get(i["id_produto"], Decimal(0)) + dec(i["quantidade"])
    cur.execute("SELECT id, id_produto, quantidade, observacao FROM transferencia_solicitacao_itens "
                "WHERE id_solicitacao = %s", (id_sol,))
    pendentes = []
    for item in cur.fetchall():
        foi = enviado.get(item["id_produto"], Decimal(0))
        cur.execute("UPDATE transferencia_solicitacao_itens SET qtd_atendida = %s WHERE id = %s", (foi, item["id"]))
        falta = dec(item["quantidade"]) - foi
        if falta > 0:
            pendentes.append({"id_produto": item["id_produto"], "quantidade": falta,
                              "observacao": item["observacao"]})
    cur.execute(
        """UPDATE transferencia_solicitacoes
              SET status = %s, atendida_em = now(), id_usuario_atendimento = %s, chave_atendimento = %s,
                  id_transferencia = %s
            WHERE id = %s""", (ATENDIDA, id_usuario, str(corpo["chave"]), remessa["id"], id_sol))
    if pendentes:
        # 🔑 As pendências nascem ABERTAS, em nome de quem pediu, para a mesma loja e o mesmo local.
        _inserir(cur, id_solicitante=s["id_unidade_solicitante"], id_fornecedora=s["id_unidade_fornecedora"],
                 id_local_destino=s["id_local_destino"], itens=pendentes, id_usuario=s["id_usuario_criacao"],
                 observacao=f"Pendências da solicitação {id_sol}", id_origem=id_sol)
    s = _cabecalho(cur, id_sol)
    return _resposta(cur, s, repetido=False)


def _resposta(cur, s: dict, repetido: bool) -> dict:
    cur.execute("SELECT id FROM transferencia_solicitacoes WHERE id_solicitacao_origem = %s ORDER BY id LIMIT 1",
                (s["id"],))
    p = cur.fetchone()
    n_pend = 0
    if p:
        cur.execute("SELECT count(*) AS n FROM transferencia_solicitacao_itens WHERE id_solicitacao = %s", (p["id"],))
        n_pend = cur.fetchone()["n"]
    frase = f"Remessa {s['id_transferencia']} em trânsito."
    if p:
        frase += (f" {n_pend} {'item ficou pendente' if n_pend == 1 else 'itens ficaram pendentes'}"
                  f": viraram a solicitação {p['id']}.")
    return {"id": s["id"], "id_transferencia": s["id_transferencia"], "id_pendencias": p["id"] if p else None,
            "pendentes": n_pend, "repetido": repetido, "message": frase}
