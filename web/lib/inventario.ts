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

/** A folha para contar no papel (174): setor e local, mínimo, unidade e os espaços em branco. */
export const imprimirFolhaDePapel = (idInventario: number | string) =>
  api.abrir(`/inventarios/${idInventario}/folha-papel.pdf`);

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
