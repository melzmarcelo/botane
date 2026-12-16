"""Melhorias: pedidos internos de ajuste, erro e processo novo (15/12/2026, migração 223, pedido do dono).

*"Para que alguem do cliente possa abrir tarefas de melhorias/ajustes/erros para que eu possa realizar daqui, sem
que as conversas fiquem perdidas no whatsapp."*

🔑 Um pedido = tipo, título, tela (o endereço do menu) ou processo novo, texto, prioridade e situação. Tudo o que
acontece depois é um EVENTO: comentário de gente, comentário pelo conector (o Claude) e troca de situação. Fotos e
arquivos entram no pedido ou num comentário.
🔑 A lista é da EMPRESA (não da loja): quem tem `melhorias.abrir` vê todos. A loja de onde se abriu fica anotada.
🔑 Mudar situação e prioridade é de `melhorias.gerir`. Quem abriu pode cancelar o próprio pedido enquanto ninguém
começou (ABERTA) e, quando o pedido está NO_AR ou AGUARDANDO, confirmar (CONCLUIDA) ou devolver (ABERTA).
"""
from __future__ import annotations

from fastapi import HTTPException

import arquivos

TIPOS = ("ERRO", "AJUSTE", "MELHORIA", "PROCESSO")
PRIORIDADES = ("BAIXA", "NORMAL", "ALTA", "URGENTE")
SITUACOES = ("ABERTA", "EM_ANALISE", "FAZENDO", "AGUARDANDO", "NO_AR", "CONCLUIDA", "CANCELADA")
FECHADAS = ("CONCLUIDA", "CANCELADA")
NOME_BASE = "melhoria"
LIMITE_ANEXOS = 40

_FILTROS = {
    "abertas": "m.situacao NOT IN ('CONCLUIDA', 'CANCELADA')",
    "comigo": "m.situacao IN ('AGUARDANDO', 'NO_AR')",
    "fechadas": "m.situacao IN ('CONCLUIDA', 'CANCELADA')",
    "todas": "true",
}
_ORDEM_PRIORIDADE = "CASE m.prioridade WHEN 'URGENTE' THEN 0 WHEN 'ALTA' THEN 1 WHEN 'NORMAL' THEN 2 ELSE 3 END"


def listar(cur, filtro: str = "abertas", busca: str | None = None, tipo: str | None = None) -> list[dict]:
    onde = [_FILTROS.get(filtro, _FILTROS["abertas"])]
    params: list = []
    if tipo:
        onde.append("m.tipo = %s")
        params.append(tipo)
    if busca and busca.strip():
        b = busca.strip()
        if b.lstrip("#").isdigit():
            onde.append("m.id = %s")
            params.append(int(b.lstrip("#")))
        else:
            onde.append("(m.titulo ILIKE %s OR m.descricao ILIKE %s OR m.tela_nome ILIKE %s)")
            params += [f"%{b}%"] * 3
    cur.execute(f"""
        SELECT m.id, m.tipo, m.titulo, m.tela, m.tela_nome, m.prioridade, m.situacao, m.versao,
               m.criado_em, m.atualizada_em, u.nome AS criado_por_nome, un.nome AS loja,
               (SELECT count(*) FROM melhoria_eventos e WHERE e.id_melhoria = m.id AND e.texto IS NOT NULL)
                   AS comentarios,
               (SELECT count(*) FROM melhoria_anexos a WHERE a.id_melhoria = m.id) AS anexos
          FROM melhorias m
          LEFT JOIN usuarios u ON u.id = m.criado_por
          LEFT JOIN unidades un ON un.id = m.id_unidade
         WHERE {' AND '.join(onde)}
         ORDER BY (m.situacao IN ('CONCLUIDA', 'CANCELADA')), {_ORDEM_PRIORIDADE}, m.atualizada_em DESC
         LIMIT 300""", params)
    return [dict(r) for r in cur.fetchall()]


def contagem(cur) -> dict:
    cur.execute("""SELECT count(*) FILTER (WHERE situacao NOT IN ('CONCLUIDA', 'CANCELADA')) AS abertas,
                          count(*) FILTER (WHERE situacao IN ('AGUARDANDO', 'NO_AR')) AS comigo,
                          count(*) FILTER (WHERE situacao IN ('CONCLUIDA', 'CANCELADA')) AS fechadas,
                          count(*) AS todas
                     FROM melhorias""")
    return dict(cur.fetchone())


def achar(cur, id_melhoria: int, travar: bool = False) -> dict:
    cur.execute(f"SELECT * FROM melhorias WHERE id = %s{' FOR UPDATE' if travar else ''}", (id_melhoria,))
    m = cur.fetchone()
    if not m:
        raise HTTPException(status_code=404, detail=f"Tarefa de melhoria nº {id_melhoria} não encontrada.")
    return dict(m)


def detalhe(cur, id_melhoria: int) -> dict:
    achar(cur, id_melhoria)
    cur.execute("""SELECT m.*, u.nome AS criado_por_nome, un.nome AS loja
                     FROM melhorias m LEFT JOIN usuarios u ON u.id = m.criado_por
                     LEFT JOIN unidades un ON un.id = m.id_unidade WHERE m.id = %s""", (id_melhoria,))
    m = dict(cur.fetchone())
    cur.execute("""SELECT e.id, e.texto, e.de_situacao, e.para_situacao, e.pelo_conector, e.criado_em,
                          u.nome AS criado_por_nome
                     FROM melhoria_eventos e LEFT JOIN usuarios u ON u.id = e.criado_por
                    WHERE e.id_melhoria = %s ORDER BY e.criado_em, e.id""", (id_melhoria,))
    m["eventos"] = [dict(r) for r in cur.fetchall()]
    cur.execute("""SELECT a.id, a.id_evento, a.nome_original, a.tipo, a.bytes, a.criado_em, a.criado_por, u.nome AS criado_por_nome
                     FROM melhoria_anexos a LEFT JOIN usuarios u ON u.id = a.criado_por
                    WHERE a.id_melhoria = %s ORDER BY a.criado_em, a.id""", (id_melhoria,))
    m["anexos"] = [dict(r) for r in cur.fetchall()]
    return m


def criar(cur, id_usuario: int, id_unidade: int | None, dados: dict) -> dict:
    cur.execute("""INSERT INTO melhorias (tipo, titulo, descricao, tela, tela_nome, prioridade, id_unidade, criado_por)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
                (dados["tipo"], dados["titulo"].strip(), dados["descricao"].strip(), dados.get("tela") or None,
                 dados.get("tela_nome") or None, dados.get("prioridade") or "NORMAL", id_unidade, id_usuario))
    novo = cur.fetchone()["id"]
    _avisar(cur, novo, id_usuario, id_unidade, dados)
    return {"id": novo, "message": f"Tarefa nº {novo} aberta."}


_NOME_TIPO = {"ERRO": "erro", "AJUSTE": "ajuste", "MELHORIA": "melhoria", "PROCESSO": "processo novo"}


def _avisar(cur, id_melhoria: int, id_usuario: int, id_unidade: int | None, dados: dict) -> None:
    """🔑 (15/12/2026, pedido do dono) Aviso "Pedido de melhoria aberto" por e-mail e WhatsApp (Notificações).

    A lista de melhorias é da EMPRESA, mas os destinatários dos avisos são por LOJA: vai pelos da loja de onde se abriu;
    se lá o aviso não está marcado (ou não tem ninguém), vai pelos da MATRIZ — quem configura só na matriz recebe de
    todas as lojas. ⚠️ `avisar` nunca levanta: o pedido nasce mesmo se o aviso falhar."""
    from services import notificacoes_loja as nl
    cur.execute("SELECT nome FROM usuarios WHERE id = %s", (id_usuario,))
    u = cur.fetchone()
    quem = (u and u["nome"]) or "alguém"
    tela = dados.get("tela_nome") or ("processo novo" if dados["tipo"] == "PROCESSO" else "sem tela")
    detalhe = (f"Tela: {tela}\nPrioridade: {(dados.get('prioridade') or 'NORMAL').lower()}\n\n"
               f"{dados['descricao'].strip()}\n\nPara ver as fotos e responder: Administração ▸ Melhorias ▸ nº "
               f"{id_melhoria}.")
    cur.execute("SELECT id FROM unidades WHERE ativo ORDER BY matriz DESC, id LIMIT 1")
    matriz = cur.fetchone()
    lojas = [x for x in dict.fromkeys([id_unidade, matriz and matriz["id"]]) if x]
    for loja in lojas:
        variaveis = [id_melhoria, _NOME_TIPO[dados["tipo"]], nl.loja(cur, id_unidade or loja), quem,
                     dados["titulo"].strip()]
        if nl.avisar(cur, loja, "melhoria_nova", variaveis, f"melhoria{id_melhoria}", detalhe=detalhe):
            return


def comentar(cur, id_melhoria: int, id_usuario: int, texto: str, pelo_conector: bool) -> dict:
    m = achar(cur, id_melhoria, travar=True)
    cur.execute("""INSERT INTO melhoria_eventos (id_melhoria, texto, pelo_conector, criado_por)
                   VALUES (%s, %s, %s, %s) RETURNING id""", (id_melhoria, texto.strip(), pelo_conector, id_usuario))
    id_evento = cur.fetchone()["id"]
    # 🔑 Quem abriu respondeu enquanto o pedido esperava por ele: volta para a fila de análise, sem ninguém mexer.
    if m["situacao"] == "AGUARDANDO" and m["criado_por"] == id_usuario and not pelo_conector:
        _trocar(cur, m, "EM_ANALISE", id_usuario, pelo_conector, None)
    cur.execute("UPDATE melhorias SET atualizada_em = now() WHERE id = %s", (id_melhoria,))
    return {"id": id_evento, "message": "Comentário gravado."}


def _trocar(cur, m: dict, para: str, id_usuario: int, pelo_conector: bool, texto: str | None) -> None:
    cur.execute("""INSERT INTO melhoria_eventos (id_melhoria, texto, de_situacao, para_situacao, pelo_conector, criado_por)
                   VALUES (%s, %s, %s, %s, %s, %s)""",
                (m["id"], (texto or "").strip() or None, m["situacao"], para, pelo_conector, id_usuario))
    cur.execute("""UPDATE melhorias SET situacao = %s, atualizada_em = now(),
                          concluida_em = CASE WHEN %s IN ('CONCLUIDA', 'CANCELADA') THEN now() END
                    WHERE id = %s""", (para, para, m["id"]))


def mudar(cur, id_melhoria: int, id_usuario: int, pode_gerir: bool, pelo_conector: bool, situacao: str | None,
          prioridade: str | None, versao: str | None, texto: str | None) -> dict:
    m = achar(cur, id_melhoria, travar=True)
    if not pode_gerir:
        autor = m["criado_por"] == id_usuario
        permitido = autor and (
            (situacao == "CANCELADA" and m["situacao"] == "ABERTA")
            or (situacao in ("CONCLUIDA", "ABERTA") and m["situacao"] in ("NO_AR", "AGUARDANDO")))
        if not permitido or prioridade or versao:
            raise HTTPException(status_code=403, detail="Mudar a situação desta tarefa é de quem cuida das melhorias.")
    if situacao and situacao != m["situacao"]:
        _trocar(cur, m, situacao, id_usuario, pelo_conector, texto)
        texto = None
    if prioridade and prioridade != m["prioridade"]:
        cur.execute("""INSERT INTO melhoria_eventos (id_melhoria, texto, pelo_conector, criado_por)
                       VALUES (%s, %s, %s, %s)""",
                    (id_melhoria, f"Prioridade: {m['prioridade'].lower()} → {prioridade.lower()}.", pelo_conector,
                     id_usuario))
        cur.execute("UPDATE melhorias SET prioridade = %s WHERE id = %s", (prioridade, id_melhoria))
    if versao is not None:
        cur.execute("UPDATE melhorias SET versao = %s WHERE id = %s", (versao.strip() or None, id_melhoria))
    if texto and texto.strip():
        comentar(cur, id_melhoria, id_usuario, texto, pelo_conector)
    cur.execute("UPDATE melhorias SET atualizada_em = now() WHERE id = %s", (id_melhoria,))
    return {"id": id_melhoria, "message": "Tarefa atualizada."}


def editar(cur, id_melhoria: int, id_usuario: int, pode_gerir: bool, dados: dict) -> dict:
    m = achar(cur, id_melhoria, travar=True)
    if not pode_gerir and (m["criado_por"] != id_usuario or m["situacao"] in FECHADAS):
        raise HTTPException(status_code=403, detail="Só quem abriu (ou quem cuida das melhorias) corrige a tarefa.")
    campos = {k: v for k, v in dados.items() if k in ("tipo", "titulo", "descricao", "tela", "tela_nome")}
    if campos:
        sets = ", ".join(f"{k} = %s" for k in campos)
        cur.execute(f"UPDATE melhorias SET {sets}, atualizada_em = now() WHERE id = %s",
                    [*(v.strip() if isinstance(v, str) else v for v in campos.values()), id_melhoria])
    return {"id": id_melhoria, "message": "Tarefa corrigida."}


def anexar(cur, id_melhoria: int, id_usuario: int, conteudo: bytes, tipo: str, extensao: str,
           nome_original: str | None, id_evento: int | None) -> dict:
    achar(cur, id_melhoria, travar=True)
    cur.execute("SELECT count(*) AS n FROM melhoria_anexos WHERE id_melhoria = %s", (id_melhoria,))
    if cur.fetchone()["n"] >= LIMITE_ANEXOS:
        raise HTTPException(status_code=409, detail=f"Esta tarefa já tem {LIMITE_ANEXOS} anexos.")
    if id_evento:
        cur.execute("SELECT 1 FROM melhoria_eventos WHERE id = %s AND id_melhoria = %s", (id_evento, id_melhoria))
        if not cur.fetchone():
            id_evento = None
    url = arquivos.gravar(cur, conteudo, tipo, extensao, NOME_BASE)
    cur.execute("""INSERT INTO melhoria_anexos (id_melhoria, id_evento, arquivo, nome_original, tipo, bytes, criado_por)
                   VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id""",
                (id_melhoria, id_evento, url.rsplit("/", 1)[-1], (nome_original or "")[:200] or None, tipo,
                 len(conteudo), id_usuario))
    novo = cur.fetchone()["id"]
    cur.execute("UPDATE melhorias SET atualizada_em = now() WHERE id = %s", (id_melhoria,))
    return {"id": novo, "message": "Arquivo anexado."}


def achar_anexo(cur, id_anexo: int) -> dict:
    cur.execute("SELECT * FROM melhoria_anexos WHERE id = %s", (id_anexo,))
    a = cur.fetchone()
    if not a:
        raise HTTPException(status_code=404, detail="Anexo não encontrado.")
    return dict(a)


def excluir_anexo(cur, id_anexo: int, id_usuario: int, pode_gerir: bool) -> dict:
    a = achar_anexo(cur, id_anexo)
    if not pode_gerir and a["criado_por"] != id_usuario:
        raise HTTPException(status_code=403, detail="Só quem anexou tira o arquivo.")
    cur.execute("DELETE FROM melhoria_anexos WHERE id = %s", (id_anexo,))
    arquivos.remover(f"{arquivos.PREFIXO_URL}/{a['arquivo']}", cur)
    return a
