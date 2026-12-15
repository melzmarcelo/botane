"""Melhorias (15/12/2026, migração 223, pedido do dono).

    python tests/smoke_melhorias.py

Sem a 9200 (TestClient, com o contexto trocado: um usuário que gere e um que só abre). Cria os próprios pedidos e
apaga só eles (e os arquivos deles) no fim.
- Abrir, listar, buscar pelo número, detalhe com histórico e anexos.
- Comentário pelo conector fica marcado; foto volta ao Claude como bloco de imagem (`routers/mcp.py`).
- Quem só abre não muda situação, a não ser cancelar o próprio pedido ABERTO e confirmar o que está NO_AR.
- Quem abriu responde enquanto o pedido está AGUARDANDO → volta para EM_ANALISE sozinho.
- Pedido novo entra na fila de e-mail do aviso "melhoria_nova" (a configuração de Notificações da loja é guardada e
  devolvida no fim), com o título no texto e a descrição no corpo.
"""

import base64
import json
import sys
from io import BytesIO

sys.path.insert(0, ".")

from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402
from psycopg2.extras import RealDictCursor  # noqa: E402

from database import get_conn, init_pool  # noqa: E402
from main import app  # noqa: E402
from routers.mcp import _conteudo  # noqa: E402
from seguranca import Contexto, contexto_atual  # noqa: E402

init_pool()
ok = 0
falhas: list[str] = []


def checar(nome, condicao, detalhe=""):
    global ok
    if condicao:
        ok += 1
        print(f"  ok   {nome}")
    else:
        falhas.append(nome)
        print(f"  FALHA {nome} {detalhe}")


with get_conn() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
    cur.execute("SELECT id FROM usuarios ORDER BY id LIMIT 2")
    ids = [r["id"] for r in cur.fetchall()]
gestor_id = ids[0]
autor_id = ids[-1] if len(ids) > 1 else ids[0]

atual: dict = {}


def ctx_falso() -> Contexto:
    c = Contexto(atual["id"], "teste@exemplo.com", "Teste", set(atual["perm"]), set(), True)
    c.id_token = atual.get("token")
    return c


app.dependency_overrides[contexto_atual] = ctx_falso


def como(id_usuario, *perm, token=None):
    atual.clear()
    atual.update(id=id_usuario, perm=perm, token=token)


def foto() -> bytes:
    img = Image.new("RGB", (40, 30), (35, 74, 54))
    b = BytesIO()
    img.save(b, "PNG")
    return b.getvalue()


with get_conn() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
    cur.execute("SELECT id FROM unidades WHERE ativo ORDER BY matriz DESC, id LIMIT 1")
    LOJA = cur.fetchone()["id"]
    cur.execute("SELECT tipos, emails, destinos_email FROM loja_notificacoes WHERE id_unidade = %s", (LOJA,))
    notif_antes = cur.fetchone()
    notif_antes = dict(notif_antes) if notif_antes else None
    cur.execute("""INSERT INTO loja_notificacoes (id_unidade, tipos, emails) VALUES (%s, %s, %s)
                   ON CONFLICT (id_unidade) DO UPDATE SET tipos = EXCLUDED.tipos, emails = EXCLUDED.emails,
                          destinos_email = '{}'::jsonb""",
                (LOJA, ["melhoria_nova"], ["teste-melhorias@exemplo.com.br"]))
    conn.commit()

c = TestClient(app)
criados: list[int] = []
try:
    como(autor_id)
    r = c.get("/melhorias")
    checar("sem permissão: 403", r.status_code == 403, r.status_code)

    como(autor_id, "melhorias.abrir")
    r = c.post("/melhorias", json={"tipo": "ERRO", "titulo": "SMOKE botão não salva",
                                   "descricao": "Cliquei em salvar e nada aconteceu.", "tela": "/pedidos",
                                   "tela_nome": "Pedidos", "prioridade": "ALTA"})
    checar("abre o pedido", r.status_code == 201, r.text)
    mid = r.json()["id"]
    criados.append(mid)

    with get_conn() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("SELECT assunto, texto FROM notificacao_emails WHERE chave LIKE %s", (f"melhoria_nova:melhoria{mid}:%",))
        avisos = cur.fetchall()
    checar("pedido novo avisa por e-mail", len(avisos) == 1, avisos)
    checar("o aviso traz número, título e a descrição", avisos and f"nº {mid}" in avisos[0]["texto"]
           and "SMOKE botão não salva" in avisos[0]["texto"] and "nada aconteceu" in avisos[0]["texto"],
           avisos and avisos[0]["texto"])

    r = c.get("/melhorias", params={"busca": str(mid)})
    itens = r.json()["itens"]
    checar("acha pelo número", r.status_code == 200 and [i["id"] for i in itens] == [mid], r.text[:300])
    checar("lista traz contagem", "abertas" in r.json()["contagem"], r.json().get("contagem"))

    r = c.post(f"/melhorias/{mid}/anexos", files={"arquivo": ("tela.png", foto(), "image/png")})
    checar("anexa a foto", r.status_code == 201, r.text)
    id_anexo = r.json()["id"]
    r = c.get(f"/melhorias/anexo/{id_anexo}")
    checar("baixa a foto", r.status_code == 200 and r.headers["content-type"].startswith("image/"), r.status_code)

    r = c.post(f"/melhorias/{mid}/situacao", json={"situacao": "FAZENDO"})
    checar("quem só abre não muda a situação", r.status_code == 403, r.status_code)

    como(gestor_id, "melhorias.abrir", "melhorias.gerir", token=999)
    r = c.post(f"/melhorias/{mid}/comentarios", json={"texto": "Analisando: o botão chama a rota errada."})
    checar("comenta pelo conector", r.status_code == 201, r.text)
    r = c.get(f"/melhorias/anexo/{id_anexo}/para-o-claude")
    blocos = _conteudo(json.dumps(r.json(), ensure_ascii=False, separators=(",", ":")))
    checar("a foto volta ao Claude como imagem",
           blocos[0]["type"] == "image" and base64.b64decode(blocos[0]["data"])[:4] == b"\x89PNG", blocos[0].get("type"))
    r = c.post(f"/melhorias/{mid}/situacao", json={"situacao": "AGUARDANDO", "texto": "Em que pedido aconteceu?"})
    checar("quem gere muda para AGUARDANDO", r.status_code == 200, r.text)

    como(autor_id, "melhorias.abrir")
    r = c.post(f"/melhorias/{mid}/comentarios", json={"texto": "No pedido 120."})
    d = c.get(f"/melhorias/{mid}").json()
    if autor_id != gestor_id:
        checar("resposta de quem abriu volta para EM_ANALISE", d["situacao"] == "EM_ANALISE", d["situacao"])
    eventos = d["eventos"]
    checar("histórico com o comentário do Claude marcado", any(e["pelo_conector"] for e in eventos), eventos)
    checar("histórico com a troca de situação",
           any(e["de_situacao"] and e["para_situacao"] == "AGUARDANDO" for e in eventos), eventos)
    checar("detalhe traz os anexos", len(d["anexos"]) == 1, d["anexos"])

    como(gestor_id, "melhorias.abrir", "melhorias.gerir")
    r = c.post(f"/melhorias/{mid}/situacao", json={"situacao": "NO_AR", "versao": "9.9.9", "prioridade": "URGENTE"})
    d = c.get(f"/melhorias/{mid}").json()
    checar("NO_AR com versão e prioridade", d["situacao"] == "NO_AR" and d["versao"] == "9.9.9"
           and d["prioridade"] == "URGENTE", (d["situacao"], d["versao"], d["prioridade"]))

    como(autor_id, "melhorias.abrir")
    if autor_id != gestor_id:
        r = c.post(f"/melhorias/{mid}/situacao", json={"situacao": "CONCLUIDA", "texto": "Conferi, ok."})
        d = c.get(f"/melhorias/{mid}").json()
        checar("quem abriu confirma o que está no ar", r.status_code == 200 and d["situacao"] == "CONCLUIDA"
               and d["concluida_em"], r.text)
    r = c.get("/melhorias", params={"filtro": "abertas", "busca": str(mid)})
    checar("concluído sai das abertas", autor_id == gestor_id or r.json()["itens"] == [], r.text[:200])

    r = c.post("/melhorias", json={"tipo": "PROCESSO", "titulo": "SMOKE processo novo",
                                   "descricao": "Controle de validade dos ovos."})
    m2 = r.json()["id"]
    criados.append(m2)
    r = c.post(f"/melhorias/{m2}/situacao", json={"situacao": "CANCELADA"})
    checar("quem abriu cancela o próprio pedido aberto", r.status_code == 200, r.text)

    r = c.post(f"/melhorias/{mid}/anexos-base64",
               json={"imagem_base64": base64.b64encode(foto()).decode(), "nome_arquivo": "esboco.png"})
    checar("anexa por base64 (conector)", r.status_code == 201, r.text)
    r = c.post("/melhorias", json={"tipo": "OUTRO", "titulo": "x", "descricao": "y"})
    checar("tipo inválido: 422", r.status_code == 422, r.status_code)
finally:
    app.dependency_overrides.clear()
    with get_conn() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("DELETE FROM notificacao_emails WHERE para = 'teste-melhorias@exemplo.com.br'")
        if notif_antes:
            cur.execute("UPDATE loja_notificacoes SET tipos = %s, emails = %s, destinos_email = %s WHERE id_unidade = %s",
                        (notif_antes["tipos"], notif_antes["emails"], json.dumps(notif_antes["destinos_email"] or {}),
                         LOJA))
        else:
            cur.execute("DELETE FROM loja_notificacoes WHERE id_unidade = %s", (LOJA,))
        conn.commit()
    if criados:
        with get_conn() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT arquivo FROM melhoria_anexos WHERE id_melhoria = ANY(%s)", (criados,))
            nomes = [r["arquivo"] for r in cur.fetchall()]
            cur.execute("DELETE FROM melhorias WHERE id = ANY(%s)", (criados,))
            if nomes:
                cur.execute("DELETE FROM arquivos WHERE nome = ANY(%s)", (nomes,))
            cur.execute("DELETE FROM auditoria WHERE entidade = 'melhoria' AND id_entidade::text = ANY(%s)",
                        ([str(i) for i in criados],))
            conn.commit()

print(f"\n{ok}/{ok + len(falhas)}")
sys.exit(1 if falhas else 0)
