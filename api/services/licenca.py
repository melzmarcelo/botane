"""O que esta instalação libera, tela a tela (migração 180, 03/12/2026).

🔑 Pedido do dono: o programador (o usuário que o start criou) liga e desliga as telas do menu
inteiro; o sistema todo respeita isso, e as permissões de cada papel valem por cima. É o que
permite vender o sistema por partes.

Como as duas camadas se combinam:
- **telas** (`licenca_telas`): o endereço de cada tela desligada. O menu e a busca de telas
  escondem; é a resposta a "o que esta casa comprou".
- **chaves** (`licenca_chaves`): as permissões que ficaram SEM NENHUMA tela liberada. A tela de
  liberação as calcula ao salvar (o mapa tela → chave mora em `web/lib/menu.ts`), e elas saem
  das permissões de todo mundo em `seguranca.carregar_contexto` — a rota recusa com 403, o
  conector também, e a tela de Papéis deixa de oferecê-las.

⚠️ Uma chave que ainda serve a alguma tela ligada NÃO sai: desligar o Painel do estoque não pode
tirar `estoque.saldos` de quem ainda tem Saldos e movimentos.
⚠️ Guardar o DESLIGADO (e não o ligado) é de propósito: tela nova que nasce num deploy chega
ligada, e instalação que nunca abriu esta tela fica com tudo, como sempre foi.
"""

from fastapi import HTTPException


def chaves_desligadas(cur) -> set[str]:
    cur.execute("SELECT chave FROM licenca_chaves")
    return {r["chave"] for r in cur.fetchall()}


def telas_desligadas(cur) -> list[str]:
    cur.execute("SELECT href FROM licenca_telas ORDER BY href")
    return [r["href"] for r in cur.fetchall()]


def eh_programador(cur, id_usuario: int) -> bool:
    cur.execute("SELECT programador FROM usuarios WHERE id = %s", (id_usuario,))
    r = cur.fetchone()
    return bool(r and r["programador"])


def exigir_programador(cur, id_usuario: int,
                       mensagem: str = "Só o programador do sistema libera as telas.") -> None:
    """⚠️ Não é chave de papel: nenhum administrador da casa se dá isto pela tela de Papéis."""
    if not eh_programador(cur, id_usuario):
        raise HTTPException(status_code=403, detail=mensagem)


def situacao(cur) -> dict:
    cur.execute("SELECT chave, modulo, descricao FROM permissoes ORDER BY ordem, chave")
    permissoes = [dict(r) for r in cur.fetchall()]
    return {"telas_desligadas": telas_desligadas(cur),
            "chaves_desligadas": sorted(chaves_desligadas(cur)),
            "permissoes": permissoes}


def gravar(cur, id_usuario: int, telas: list[str], chaves: list[str]) -> dict:
    """Regrava as duas listas INTEIRAS (o que está desligado). Tudo ou nada."""
    telas = sorted({t.strip() for t in telas if t and t.strip()})
    chaves = sorted({c.strip() for c in chaves if c and c.strip()})
    if any(not t.startswith("/") or len(t) > 160 for t in telas):
        raise HTTPException(status_code=422, detail="Endereço de tela inválido.")
    if chaves:
        cur.execute("SELECT chave FROM permissoes WHERE chave = ANY(%s)", (chaves,))
        existem = {r["chave"] for r in cur.fetchall()}
        faltam = sorted(set(chaves) - existem)
        if faltam:
            raise HTTPException(status_code=422,
                                detail=f"Permissão desconhecida: {', '.join(faltam)}.")
    antes = {"telas": telas_desligadas(cur), "chaves": sorted(chaves_desligadas(cur))}
    cur.execute("DELETE FROM licenca_telas")
    cur.execute("DELETE FROM licenca_chaves")
    for t in telas:
        cur.execute("INSERT INTO licenca_telas (href, desligada_por) VALUES (%s, %s)",
                    (t, id_usuario))
    for c in chaves:
        cur.execute("INSERT INTO licenca_chaves (chave, desligada_por) VALUES (%s, %s)",
                    (c, id_usuario))
    return {"antes": antes, "telas_desligadas": telas, "chaves_desligadas": chaves}
