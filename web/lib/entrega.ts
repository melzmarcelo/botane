/**
 * A taxa de entrega por cidade e bairro (198, 07/12/2026) — a camada de service das telas.
 *
 * 🔑 Pedido do dono: o produto SERVIÇO marcado como "Taxa de entrega" ganha a aba Entrega, com uma tabela POR LOJA
 * (a do seletor): as cidades atendidas, o valor padrão de cada uma e os bairros com valor próprio. Bairro fora da lista
 * paga o padrão da cidade; cidade fora não recebe entrega. As cidades e os bairros vêm da lista oficial (IBGE, 197).
 */
import { api } from "@/lib/api";

export type Cidade = { id: number; nome: string; uf: string };
export type Bairro = { id: number; nome: string; origem?: string };
export type BairroDaTabela = { id_bairro?: number | null; nome: string; valor: number };
export type CidadeDaTabela = { id_cidade: number; nome: string; uf: string; valor: number; bairros: BairroDaTabela[] };
export type ProdutoDeEntrega = { id: number; codigo: string; nome: string };

export const buscarCidades = (busca: string) =>
  api.get<Cidade[]>(`/entrega/cidades?busca=${encodeURIComponent(busca)}`);

export const bairrosDaCidade = (idCidade: number) => api.get<Bairro[]>(`/entrega/cidades/${idCidade}/bairros`);

export const produtosDeEntrega = () => api.get<ProdutoDeEntrega[]>("/entrega/produtos");

export const verTabela = (idProduto: number) =>
  api.get<{ cidades: CidadeDaTabela[] }>(`/entrega/produtos/${idProduto}/tabela`);

export const salvarTabela = (idProduto: number, cidades: CidadeDaTabela[]) =>
  api.put<{ cidades: CidadeDaTabela[]; message: string }>(`/entrega/produtos/${idProduto}/tabela`, {
    cidades: cidades.map((c) => ({
      id_cidade: c.id_cidade,
      valor: c.valor,
      bairros: c.bairros.map((b) => (b.id_bairro ? { id_bairro: b.id_bairro, valor: b.valor } : { nome: b.nome, valor: b.valor })),
    })),
  });
