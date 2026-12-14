/**
 * A contagem de inventário — camada de service (regra da casa: página não chama `api`).
 * A tela de contagem nasceu chamando a API direto; o que entra novo mora aqui.
 */
import { api } from "@/lib/api";

/**
 * Inclui na contagem ABERTA um produto achado na prateleira que não estava na lista
 * (migração 096). Devolve a contagem inteira de novo, já com a linha nova.
 */
export const incluirNaContagem = <T,>(idInventario: number | string, idProduto: number,
                                      idLocal: number | null) =>
  api.post<T>(`/inventarios/${idInventario}/incluir`, {
    id_produto: idProduto,
    id_local: idLocal,
  });

/**
 * Pede para compra na linha da contagem (174). Só vira item da ordem de compra quando a contagem
 * FECHA. Quantidade nula ou zero desfaz. Devolve a linha atualizada.
 */
export const pedirNaContagem = <T,>(idInventario: number | string, d: {
  id_produto: number; id_local: number; quantidade: number | null; um: string | null;
}) => api.put<{ item: T }>(`/inventarios/${idInventario}/pedir`, d);

/**
 * A folha para contar no papel (174): local, setor, categoria, produto, mínimo, unidade e os espaços em branco.
 * 🔑 (14/12/2026, dono) em PDF (abre) ou planilha (baixa), e de CONTAGEM ou de AJUSTE (unidades de estoque e de
 * compra e a linha do que falta no cadastro).
 */
export type FormatoDaFolha = "pdf" | "csv";
export type TipoDaFolha = "contagem" | "ajuste";
export const imprimirFolhaDePapel = (idInventario: number | string, formato: FormatoDaFolha = "pdf",
                                     tipo: TipoDaFolha = "contagem") => {
  const caminho = `/inventarios/${idInventario}/folha?formato=${formato}&tipo=${tipo}`;
  return formato === "pdf" ? api.abrir(caminho) : api.baixar(caminho);
};

/** As unidades em que um produto se PEDE: as embalagens, a de compra e a de estoque (sem repetir). */
export function unidadesDePedir(i: { unidades: { um: string }[]; um_compra: string | null;
                                     um_estoque: string | null }): string[] {
  const vistas = new Set<string>();
  const saida: string[] = [];
  for (const um of [...i.unidades.map((u) => u.um), i.um_compra, i.um_estoque]) {
    if (um && !vistas.has(um.toUpperCase())) {
      vistas.add(um.toUpperCase());
      saida.push(um);
    }
  }
  return saida;
}

/** 175: um item achado que NÃO está no cadastro (só a descrição). Não mexe no estoque. */
export type ItemSemCadastro = {
  id: number;
  descricao: string;
  id_local: number | null;
  local: string | null;
  qtd_contada: number | null;
  um: string | null;
  qtd_pedir: number | null;
  um_pedir: string | null;
  observacao: string | null;
  criado_por: string | null;
  /** O ajuste posterior: o produto que ele virou. */
  id_produto: number | null;
  produto: string | null;
  vinculado_por: string | null;
  /** Com a contagem aberta, vincular cria a linha normal: esta. */
  id_item: number | null;
  id_ordem_item: number | null;
  pedir_falha: string | null;
};

export type DadosSemCadastro = {
  descricao: string; id_local: number | null; qtd_contada: number | null; um: string | null;
  qtd_pedir: number | null; um_pedir: string | null; observacao: string | null;
};

export const incluirSemCadastro = <T,>(idInventario: number | string, d: DadosSemCadastro) =>
  api.post<T>(`/inventarios/${idInventario}/avulsos`, d);
export const corrigirSemCadastro = <T,>(idInventario: number | string, id: number, d: DadosSemCadastro) =>
  api.put<T>(`/inventarios/${idInventario}/avulsos/${id}`, d);
export const tirarSemCadastro = <T,>(idInventario: number | string, id: number) =>
  api.delete<T>(`/inventarios/${idInventario}/avulsos/${id}`);
export const vincularSemCadastro = <T,>(idInventario: number | string, id: number, idProduto: number) =>
  api.post<T>(`/inventarios/${idInventario}/avulsos/${id}/vincular`, { id_produto: idProduto });
