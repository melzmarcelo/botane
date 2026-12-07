"""A taxa de entrega por cidade e bairro — o lado do SISTEMA (198, 07/12/2026). O do app está em `publico.py`.

🔑 Pedido do dono: "quando um produto é serviço, vamos mostrar a opção Taxa de Entrega … uma aba para colocarmos os
bairros e o valor … limitar as cidades"; uma tabela POR LOJA, valor padrão por cidade e bairro fora da lista pagando o
padrão da cidade. A regra mora em `services/entrega.py`.
"""

from fastapi import APIRouter, Depends, Query

from auditoria import registrar
from database import get_cursor
from models.pedidos import BairrosEmGrupo, BairrosParaTirar, TabelaDeEntrega, ValorDaCidade
from seguranca import Contexto, contexto_atual, requer_permissao, unidade_atual
from services import entrega

router = APIRouter(prefix="/entrega", tags=["entrega"])


@router.get("/cidades")
def buscar_cidades(busca: str = Query("", max_length=60), ctx: Contexto = Depends(contexto_atual)) -> list[dict]:
    """A busca fixa de cidades (IBGE). ⚠️ Dado de referência: qualquer pessoa logada consulta."""
    with get_cursor() as cur:
        return entrega.buscar_cidades(cur, busca, 15)


@router.get("/cidades/{id_cidade}/bairros")
def bairros(id_cidade: int, ctx: Contexto = Depends(contexto_atual)) -> list[dict]:
    with get_cursor() as cur:
        return entrega.bairros_da_cidade(cur, id_cidade)


@router.get("/produtos")
def produtos_de_entrega(ctx: Contexto = Depends(contexto_atual)) -> list[dict]:
    """Os produtos marcados como "Taxa de entrega" — para o catálogo escolher qual usa."""
    with get_cursor() as cur:
        return entrega.produtos_de_entrega(cur)


@router.get("/produtos/{id_produto}/tabela")
def ver_tabela(id_produto: int, ctx: Contexto = Depends(requer_permissao("cadastros.produtos"))) -> dict:
    """A tabela deste produto na LOJA do seletor."""
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        return {"cidades": entrega.tabela(cur, id_produto, id_unidade)}


@router.put("/produtos/{id_produto}/tabela")
def salvar_tabela(id_produto: int, body: TabelaDeEntrega,
                  ctx: Contexto = Depends(requer_permissao("cadastros.produtos"))) -> dict:
    """Troca a tabela deste produto na LOJA do seletor (o que não veio sai)."""
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        cidades = entrega.salvar_tabela(cur, id_produto, id_unidade, [c.model_dump() for c in body.cidades])
        registrar(cur, ctx.id_usuario, "produto", id_produto, "tabela_de_entrega",
                  depois={"cidades": [{"id_cidade": c["id_cidade"], "valor": c["valor"],
                                       "bairros": len(c["bairros"])} for c in cidades]},
                  id_unidade=id_unidade)
        return {"cidades": cidades, "message": "Tabela de entrega salva."}


# 🔑 Por partes (pedido do dono, 07/12/2026: "selecionar vários bairros e adicionar o valor para todo o grupo …
# liberar isto no MCP"): mexem só no que foi dito, sem trocar a tabela inteira. Loja = a do seletor.

def _auditar(cur, ctx: Contexto, id_unidade: int, id_produto: int, acao: str, depois: dict) -> None:
    registrar(cur, ctx.id_usuario, "produto", id_produto, acao, depois=depois, id_unidade=id_unidade)


@router.put("/produtos/{id_produto}/cidades/{id_cidade}")
def definir_cidade(id_produto: int, id_cidade: int, body: ValorDaCidade,
                   ctx: Contexto = Depends(requer_permissao("cadastros.produtos"))) -> dict:
    """Acrescenta a cidade à tabela desta loja, ou troca o valor padrão dela (os bairros ficam)."""
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        cidades = entrega.definir_cidade(cur, id_produto, id_unidade, id_cidade, body.valor)
        _auditar(cur, ctx, id_unidade, id_produto, "entrega_cidade", {"id_cidade": id_cidade, "valor": body.valor})
        return {"cidades": cidades, "message": "Cidade gravada na tabela de entrega."}


@router.delete("/produtos/{id_produto}/cidades/{id_cidade}")
def tirar_cidade(id_produto: int, id_cidade: int,
                 ctx: Contexto = Depends(requer_permissao("cadastros.produtos"))) -> dict:
    """Tira a cidade (com os bairros dela) da tabela desta loja: ela deixa de receber entrega."""
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        cidades = entrega.tirar_cidade(cur, id_produto, id_unidade, id_cidade)
        _auditar(cur, ctx, id_unidade, id_produto, "entrega_tirar_cidade", {"id_cidade": id_cidade})
        return {"cidades": cidades, "message": "Cidade tirada da tabela de entrega."}


@router.post("/produtos/{id_produto}/cidades/{id_cidade}/bairros")
def definir_bairros(id_produto: int, id_cidade: int, body: BairrosEmGrupo,
                    ctx: Contexto = Depends(requer_permissao("cadastros.produtos"))) -> dict:
    """O MESMO valor para um grupo de bairros da cidade (a cidade precisa estar na tabela desta loja)."""
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        r = entrega.definir_bairros(cur, id_produto, id_unidade, id_cidade, body.valor, body.id_bairros, body.nomes)
        _auditar(cur, ctx, id_unidade, id_produto, "entrega_bairros",
                 {"id_cidade": id_cidade, "valor": body.valor, "bairros": r["gravados"]})
        return r | {"message": f"{r['gravados']} bairro(s) com R$ {body.valor:.2f}.".replace(".", ",")}


@router.post("/produtos/{id_produto}/cidades/{id_cidade}/bairros/tirar")
def tirar_bairros(id_produto: int, id_cidade: int, body: BairrosParaTirar,
                  ctx: Contexto = Depends(requer_permissao("cadastros.produtos"))) -> dict:
    """Tira o valor próprio destes bairros: voltam a pagar o padrão da cidade."""
    with get_cursor() as cur:
        id_unidade = unidade_atual(cur, ctx)
        r = entrega.tirar_bairros(cur, id_produto, id_unidade, id_cidade, body.id_bairros)
        _auditar(cur, ctx, id_unidade, id_produto, "entrega_tirar_bairros",
                 {"id_cidade": id_cidade, "bairros": r["tirados"]})
        return r | {"message": f"{r['tirados']} bairro(s) voltaram ao valor padrão da cidade."}
