"""Fotos de produto em LOTE, ligadas pelo nome do arquivo (04/12/2026).

🔑 **Pedido do dono:** 158 produtos sem foto no Cardápio Botané. Cada arquivo tem o nome
do produto (`CROISSANT CREAM.jpg`); o sistema compara ignorando acentos, maiúsculas e a
extensão. Sempre em DUAS etapas — prévia, e só depois do ok a gravação.

- `POST /previa` e `POST /gravar`: pelo link de uma pasta do Google Drive ou de um ZIP
  (o caminho do conector do Claude).
- `POST /casar`: a tela manda só os NOMES dos arquivos que a pessoa escolheu; as fotos
  sobem depois, uma a uma, pela rota de sempre (`POST /produtos/{id}/foto`).

⚠️ **Registrado ANTES do router de produtos**: `/produtos/fotos-em-lote/...` não pode cair
em `/produtos/{id_produto}/...`.
"""

from fastapi import APIRouter, Depends

from models.produtos import FotosEmLoteCasar, FotosEmLoteGravar, FotosEmLotePrevia
from seguranca import Contexto, requer_permissao
from services import foto_do_produto

# A mesma permissão de gravar a foto de um produto.
router = APIRouter(prefix="/produtos/fotos-em-lote", tags=["produtos"],
                   dependencies=[Depends(requer_permissao("cadastros.produtos"))])


def _escolhas(body) -> dict[str, int]:
    return {e.arquivo: e.id_produto for e in body.escolhas}


@router.post("/casar")
def casar(body: FotosEmLoteCasar) -> dict:
    linhas = foto_do_produto.casar(body.nomes, body.id_catalogo, _escolhas(body))
    return {"total": len(linhas), "resumo": foto_do_produto.resumo(linhas), "itens": linhas}


@router.post("/previa")
def previa(body: FotosEmLotePrevia) -> dict:
    """Lê a pasta ou o ZIP e diz o que aconteceria. Não grava nada."""
    return foto_do_produto.previa_do_link(body.link, body.id_catalogo, _escolhas(body))


@router.post("/gravar")
def gravar(body: FotosEmLoteGravar,
           ctx: Contexto = Depends(requer_permissao("cadastros.produtos"))) -> dict:
    return foto_do_produto.gravar_do_link(
        body.link, pular_com_foto=body.pular_com_foto, arquivos_filtro=body.arquivos,
        id_catalogo=body.id_catalogo, escolhas=_escolhas(body), id_usuario=ctx.id_usuario)
