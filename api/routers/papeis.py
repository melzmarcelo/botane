"""Papéis e o catálogo de permissões."""

from fastapi import APIRouter, Depends, HTTPException, Request

import auditoria
from database import get_cursor
from models.acesso import PapelCreate, PapelResponse, PapelUpdate, PermissaoResponse
from seguranca import Contexto, contexto_atual, requer_permissao
from services import reservas

router = APIRouter(tags=["papéis"])


@router.get("/permissoes", response_model=list[PermissaoResponse])
def listar_permissoes(ctx: Contexto = Depends(contexto_atual)) -> list[dict]:
    """Catálogo de chaves. Só autenticação: a tela de papéis e a de usuários usam.

    🔑 **Módulo desligado não oferece permissão** (pedido do dono, 14/09/2026:
    *"caso tenha habilitado, disponibilizar nas permissões dos usuários os itens
    de Reserva"*). Uma casa que não faz reserva não tem por que ver três chaves
    que não levam a tela nenhuma — e a lista de permissões é longa o bastante
    para que cada linha inútil custe atenção de quem monta um papel.

    ⚠️ **A pergunta é "alguma loja", não "a loja atual".** Papel é global — não
    tem loja —, então filtrar pela loja do seletor faria o catálogo mudar
    conforme a loja escolhida, e um papel montado numa loja pareceria quebrado
    na outra.

    ⚠️ **Esconder do catálogo NÃO revoga nada.** Quem já tem a chave continua
    com ela, e as rotas de Reservas continuam exigindo a permissão — o que
    recusa uma loja sem o módulo é a trava do próprio router. Desligar o módulo
    é tirar da vitrine, não confiscar: religar devolve a lista como estava, sem
    ninguém ter de refazer papel.
    """
    with get_cursor() as cur:
        # 🔑 180: a chave que a instalação não liberou não se oferece a papel nenhum — dá-la não
        # daria nada (sai em `carregar_contexto`), e a lista mentiria.
        cur.execute("""SELECT chave, modulo, descricao, ordem FROM permissoes
                        WHERE chave NOT IN (SELECT chave FROM licenca_chaves)
                        ORDER BY ordem, chave""")
        todas = [dict(r) for r in cur.fetchall()]
        if reservas.ligado_em_alguma_loja(cur):
            return todas
        # `fidelidade.*` (091) e `pedidos.*` (101) são do mesmo módulo e somem junto.
        return [p for p in todas
                if not p["chave"].startswith(("reservas.", "fidelidade.", "pedidos."))]


@router.get("/papeis", response_model=list[PapelResponse])
def listar(ctx: Contexto = Depends(contexto_atual)) -> list[dict]:
    """Lido também pela tela de usuários — por isso só exige autenticação."""
    with get_cursor() as cur:
        cur.execute(
            """SELECT p.id, p.nome, p.descricao, p.sistema, p.tela_simples,
                      COALESCE(array_agg(pp.chave) FILTER (WHERE pp.chave IS NOT NULL), '{}') AS permissoes,
                      (SELECT count(DISTINCT up.id_usuario) FROM usuario_papeis up
                        WHERE up.id_papel = p.id) AS usuarios
                 FROM papeis p
                 LEFT JOIN papel_permissoes pp ON pp.id_papel = p.id
                GROUP BY p.id
                ORDER BY p.sistema DESC, p.nome"""
        )
        return [dict(r) for r in cur.fetchall()]


@router.post("/papeis", status_code=201)
def criar(body: PapelCreate, request: Request,
          ctx: Contexto = Depends(requer_permissao("admin.papeis"))) -> dict:
    with get_cursor() as cur:
        cur.execute("SELECT 1 FROM papeis WHERE lower(nome) = lower(%s)", (body.nome,))
        if cur.fetchone():
            raise HTTPException(status_code=409, detail="Já existe um papel com este nome")
        cur.execute(
            """INSERT INTO papeis (nome, descricao, sistema, tela_simples)
               VALUES (%s, %s, false, %s) RETURNING id""",
            (body.nome.strip(), body.descricao, body.tela_simples),
        )
        novo = cur.fetchone()["id"]
        # 🔑 213 (14/12/2026, dono): todo papel nasce com o conector do Claude — cada um usa com as próprias
        # permissões. Quem não quiser, desmarca no papel depois.
        for chave in dict.fromkeys([*body.permissoes, "integracao.claude"]):
            cur.execute(
                "INSERT INTO papel_permissoes (id_papel, chave) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                (novo, chave),
            )
        auditoria.registrar(
            cur, ctx.id_usuario, "papel", novo, "criar",
            depois={"nome": body.nome, "permissoes": body.permissoes,
                    "tela_simples": body.tela_simples},
        )
    return {"id": novo, "message": "Papel criado"}


@router.put("/papeis/{id_papel}")
def atualizar(id_papel: int, body: PapelUpdate, request: Request,
              ctx: Contexto = Depends(requer_permissao("admin.papeis"))) -> dict:
    with get_cursor() as cur:
        cur.execute("SELECT id, nome, descricao, sistema, tela_simples FROM papeis WHERE id = %s", (id_papel,))
        antes = cur.fetchone()
        if not antes:
            raise HTTPException(status_code=404, detail="Papel não encontrado")
        if antes["sistema"]:
            # Editar papel de fábrica quebraria na próxima migração, que o redefine.
            raise HTTPException(
                status_code=400,
                detail="Papel de fábrica não é editável. Copie-o e ajuste a cópia.",
            )

        if body.nome or body.descricao is not None:
            cur.execute(
                "UPDATE papeis SET nome = COALESCE(%s, nome), descricao = COALESCE(%s, descricao) WHERE id = %s",
                (body.nome, body.descricao, id_papel),
            )
        if body.tela_simples is not None:
            cur.execute("UPDATE papeis SET tela_simples = %s WHERE id = %s",
                        (body.tela_simples, id_papel))
        if body.permissoes is not None:
            # ⚠️ 180: a chave desligada pela liberação NÃO sai do papel — a tela não a mostra, e
            # apagá-la aqui faria religar a tela depois devolver o papel pela metade.
            cur.execute("""DELETE FROM papel_permissoes WHERE id_papel = %s
                             AND chave NOT IN (SELECT chave FROM licenca_chaves)""", (id_papel,))
            for chave in body.permissoes:
                cur.execute(
                    "INSERT INTO papel_permissoes (id_papel, chave) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                    (id_papel, chave),
                )
        auditoria.registrar(
            cur, ctx.id_usuario, "papel", id_papel, "atualizar",
            antes=dict(antes), depois=body.model_dump(exclude_none=True),
        )
    return {"id": id_papel, "message": "Papel atualizado"}


@router.delete("/papeis/{id_papel}")
def excluir(id_papel: int, ctx: Contexto = Depends(requer_permissao("admin.papeis"))) -> dict:
    with get_cursor() as cur:
        cur.execute("SELECT nome, sistema FROM papeis WHERE id = %s", (id_papel,))
        p = cur.fetchone()
        if not p:
            raise HTTPException(status_code=404, detail="Papel não encontrado")
        if p["sistema"]:
            raise HTTPException(status_code=400, detail="Papel de fábrica não pode ser excluído")
        cur.execute("SELECT count(*) AS n FROM usuario_papeis WHERE id_papel = %s", (id_papel,))
        if cur.fetchone()["n"]:
            raise HTTPException(
                status_code=409, detail="Há usuários com este papel. Troque o papel deles antes."
            )
        cur.execute("DELETE FROM papeis WHERE id = %s", (id_papel,))
        auditoria.registrar(cur, ctx.id_usuario, "papel", id_papel, "excluir", antes=dict(p))
    return {"message": "Papel excluído"}
