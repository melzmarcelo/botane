/**
 * Rede ▸ Estoque e Rede ▸ Vendas (04/12/2026, pedido do dono): as lojas lado a lado, para o gestor.
 * O produto por loja vem do `/estoque/saldos-rede` (a mesma conta da visão "empresa" dos Saldos).
 */
import { api } from "./api";

export type LojaEstoque = {
  id: number; loja: string; matriz: boolean;
  /** Nulo para quem não vê custo. */
  valor: number | null; participacao_pct: number | null;
  com_saldo: number; negativos: number; abaixo_do_minimo: number;
};
export type ResumoEstoque = { lojas: LojaEstoque[]; valor_total: number | null; falta_numa_sobra_noutra: number };

export type ProdutoNaRede = {
  id_produto: number; codigo: string | null; produto: string; um_estoque: string | null;
  estoque_minimo: number | null; quantidade: number; valor: number | null; abaixo_do_minimo: boolean;
  por_loja: { id_unidade: number; loja: string; quantidade: number; valor: number }[];
};

export type LojaVendas = {
  id: number; loja: string; matriz: boolean; receita: number; cupons: number; ticket_medio: number | null;
  itens: number; receita_anterior: number; variacao_pct: number | null; participacao_pct: number | null;
};
export type VendasRede = {
  inicio: string; fim: string; anterior: { inicio: string; fim: string };
  lojas: LojaVendas[];
  rede: { receita: number; cupons: number; ticket_medio: number | null; receita_anterior: number; variacao_pct: number | null };
  serie: { data: string; por_loja: Record<string, number> }[];
  mais_vendidos: { id_produto: number | null; produto: string; receita: number; quantidade: number;
                   por_loja: Record<string, { receita: number; quantidade: number }> }[];
};

export const resumoDoEstoque = () => api.get<ResumoEstoque>("/rede/estoque/resumo");
export const produtosNaRede = (q: Record<string, string>) =>
  api.listar<ProdutoNaRede>(`/estoque/saldos-rede?${new URLSearchParams(q)}`);
export const vendasDaRede = (inicio: string, fim: string) =>
  api.get<VendasRede>(`/rede/vendas?${new URLSearchParams({ inicio, fim })}`);
