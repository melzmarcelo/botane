/**
 * Fotos de produto em lote, ligadas pelo nome do arquivo (04/12/2026).
 *
 * 🔑 A tela manda só os NOMES para o servidor casar com os produtos (ignorando acento,
 * maiúsculas e extensão); depois cada foto sobe pela rota de sempre do produto
 * (`enviarFotoDoProduto`), uma a uma, e o progresso aparece linha a linha.
 */
import { api } from "@/lib/api";
import { enviarFotoDoProduto } from "@/lib/catalogos";
import { reduzirFoto } from "@/lib/imagem";

export type SituacaoDoArquivo = "nova" | "substitui" | "sem_produto" | "varios" | "repetido";

export type ProdutoDoLote = {
  id: number;
  codigo: string | null;
  nome: string;
  nome_catalogo: string | null;
  tem_foto: boolean;
  foto_url: string | null;
  no_catalogo: boolean;
};

export type LinhaDoLote = {
  arquivo: string;
  situacao: SituacaoDoArquivo;
  produto: ProdutoDoLote | null;
  candidatos: ProdutoDoLote[];
  motivo?: string;
};

export type Casamento = {
  total: number;
  resumo: Partial<Record<SituacaoDoArquivo, number>>;
  itens: LinhaDoLote[];
};

export const casar = (
  nomes: string[],
  idCatalogo: number | null,
  escolhas: { arquivo: string; id_produto: number }[] = [],
) =>
  api.post<Casamento>("/produtos/fotos-em-lote/casar", {
    nomes,
    id_catalogo: idCatalogo,
    escolhas,
  });

/**
 * Sobe a foto de um produto. ⚠️ A foto do celular passa dos 2 MB que o servidor aceita:
 * reduz no navegador para 1200 px antes. PNG pequeno vai como veio — o JPEG do canvas
 * pintaria de preto o fundo transparente.
 */
export async function enviarFoto(idProduto: number, arquivo: File) {
  const grande = arquivo.size > 1.5 * 1024 * 1024;
  const pronto = grande || arquivo.type === "image/jpeg" ? await reduzirFoto(arquivo, 1200, 0.85) : arquivo;
  return enviarFotoDoProduto(idProduto, pronto);
}

export const ROTULO: Record<SituacaoDoArquivo, string> = {
  nova: "nova",
  substitui: "já tem foto",
  sem_produto: "produto não encontrado",
  varios: "mais de um produto",
  repetido: "arquivo repetido",
};
