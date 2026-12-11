import { api } from "@/lib/api";

/**
 * 208 (11/12/2026, pedido do dono): custo centralizado numa loja — as outras usam o custo dela em tudo, até no
 * estoque. Regra em `api/services/custo_central.py`.
 */
export type CustoCentral = { id_unidade: number | null; loja: string | null };

export type PreviaCustoCentral = {
  id_unidade: number | null;
  produtos: number;
  reavaliadas: number;
  so_custo: number;
  diferenca: number;
  lojas: { id_unidade: number; loja: string; produtos: number; reavaliadas: number; so_custo: number; diferenca: number }[];
  exemplos: { loja: string; produto: string; quantidade: number; custo_atual: number; custo_central: number;
              diferenca: number }[];
};

export const obterCustoCentral = () => api.get<CustoCentral>("/empresa/custo-central");

export const previaCustoCentral = (idUnidade: number | null) =>
  api.get<PreviaCustoCentral>(`/empresa/custo-central/previa${idUnidade ? `?id_unidade=${idUnidade}` : ""}`);

export const gravarCustoCentral = (idUnidade: number | null) =>
  api.put<CustoCentral & { message: string; reavaliadas?: number; diferenca?: number }>("/empresa/custo-central",
    { id_unidade: idUnidade });

export const lojasAtivas = () => api.get<{ id: number; nome: string; matriz: boolean }[]>("/unidades");
