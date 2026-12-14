import { api } from "@/lib/api";
import type { UnidadeMedida } from "@/lib/cadastros";

/**
 * O que as duas telas de contagem dividem: a completa (`/inventario/[id]`) e a da equipe
 * (`/tarefas/contar/[id]`). ⚠️ Uma regra só: duas listas de unidades divergiriam na primeira
 * embalagem nova, e o erro viraria ajuste no razão.
 */
export type UnidadeDeContar = { um: string; fator: number };

/** Um pedaço da contagem, como digitado: as 3 UN fechadas, ou os 948 ML da aberta. */
export type Parcela = { qtd: string; um: string };

/**
 * Em que unidades este produto pode ser contado.
 *
 * Três origens, e todas convertem de verdade:
 *
 * 1. a unidade de ESTOQUE, que é o padrão;
 * 2. as embalagens do cadastro do produto (a caixa desta água tem 12);
 * 3. as unidades da MESMA GRANDEZA — quem estoca em KG pode contar em G, e
 *    isso não depende de cadastro nenhum.
 *
 * O que fica de fora é embalagem que ninguém cadastrou: oferecer CX para um
 * produto sem caixa definida seria oferecer um erro.
 */
export function unidadesDeContar(
  item: { um_estoque: string | null; unidades: UnidadeDeContar[] },
  ums: UnidadeMedida[],
): UnidadeDeContar[] {
  const estoque = (item.um_estoque ?? "").toUpperCase();
  const daCasa = ums.find((u) => u.sigla === estoque);
  const grandeza = daCasa?.grandeza;
  const base = daCasa?.fator_base;

  const vistas = new Set<string>();
  const lista: UnidadeDeContar[] = [];
  const juntar = (sigla: string, fator: number) => {
    const s = (sigla ?? "").toUpperCase();
    if (!s || vistas.has(s) || !Number.isFinite(fator) || fator <= 0) return;
    vistas.add(s);
    lista.push({ um: s, fator });
  };

  juntar(estoque, 1);
  for (const u of item.unidades ?? []) juntar(u.um, Number(u.fator));
  if (grandeza && base) {
    for (const u of ums) {
      if (u.grandeza !== grandeza) continue;
      // Dentro de UNIDADE, caixa/fardo/pacote têm o mesmo fator base e NÃO
      // se convertem entre si: quantas cabem depende do produto. Dúzia entra
      // porque doze é doze em qualquer um.
      if (grandeza === "UNIDADE" && Number(u.fator_base) === Number(base)) continue;
      juntar(u.sigla, Number(u.fator_base) / Number(base));
    }
  }
  return lista;
}

export type ItemDaContagem = {
  id_produto: number;
  /** ⚠️ A linha é o par produto × local: o mesmo café pode estar em dois. */
  id_local: number | null;
  local: string | null;
  /** Do produto — vêm na ordem local → setor → categoria → produto (14/12/2026). */
  setor?: string | null;
  categoria?: string | null;
  codigo: string;
  produto: string;
  um_estoque: string | null;
  qtd_contada: number | string | null;
  qtd_informada: number | string | null;
  um_informada: string | null;
  parcelas: { qtd: number; um: string }[] | null;
  contado_por: string | null;
  unidades: UnidadeDeContar[];
};

export type Contagem = {
  id: number;
  nome: string | null;
  local: string;
  data: string;
  status: string;
  itens: ItemDaContagem[];
  contados: number;
  total_itens: number;
  locais_da_contagem?: { id: number; nome: string }[];
};

export const chaveDoItem = (i: { id_produto: number; id_local: number | null }) =>
  `${i.id_produto}:${i.id_local ?? 0}`;

/** O que vai ao servidor por item. `visto` é o que a tela mostrava quando a pessoa digitou. */
export type Gravacao = {
  id_produto: number;
  id_local: number | null;
  parcelas: { qtd: number; um: string | null }[];
  visto: number | null;
  conferir: boolean;
};

export const listarContagens = (abertas: boolean) =>
  api.get<Contagem[]>(`/inventarios?limite=40${abertas ? "&abertas=true" : ""}`);

export const abrirContagem = (id: string | number) => api.get<Contagem>(`/inventarios/${id}`);

/** 🔑 `enxuta`: volta só a linha gravada e o andamento, e não a contagem inteira. */
export const gravarItem = (id: string | number, item: Gravacao) =>
  api.put<{ contados: number; total_itens: number; itens: ItemDaContagem[] }>(
    `/inventarios/${id}/contagem?enxuta=true`, { itens: [item] });

export const avisarTermino = (id: string | number) =>
  api.post<{ faltam: number; message: string }>(`/inventarios/${id}/terminei`);
