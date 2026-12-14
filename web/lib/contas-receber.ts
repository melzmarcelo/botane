/**
 * Contas a receber GERAL — os títulos dos pedidos (por parcela) e os lançados à mão (217, 14/12/2026).
 * Camada de service (regra da casa). ⚠️ Não é o `/receber` do consumo da equipe (`lib/receber.ts`).
 */
import { api } from "./api";

export type SituacaoReceber = "abertos" | "vencidos" | "hoje" | "recebidos" | "cancelados" | "todos";

export type TituloReceber = {
  id: number;
  id_unidade: number;
  loja: string;
  origem: "PEDIDO" | "MANUAL";
  id_pedido: number | null;
  pedido_numero: number | null;
  parcela: string | null;
  parcela_rotulo: string | null;
  cliente: string | null;
  telefone: string | null;
  descricao: string;
  valor: number;
  vencimento: string;
  forma_prevista: string | null;
  forma_prevista_rotulo: string | null;
  situacao: "ABERTO" | "RECEBIDO" | "CANCELADO";
  situacao_rotulo: string;
  recebido_em: string | null;
  forma: string | null;
  forma_rotulo: string | null;
  recebido_por_nome: string | null;
  observacao: string | null;
  motivo_cancelamento: string | null;
  vencido: boolean;
};

export type ResumoReceber = {
  vencido: number; n_vencido: number; hoje: number; n_hoje: number; semana: number;
  aberto: number; n_aberto: number; recebido_mes: number;
};

export type NovoTitulo = {
  cliente: string; descricao: string; valor: number; vencimento: string;
  forma_prevista: string | null; observacao: string | null;
};

type Resposta = { message: string; ids?: number[] };

export const listarTitulos = (q: URLSearchParams) =>
  api.get<{ itens: TituloReceber[]; totais: { n: number; valor: number } }>(`/contas-receber?${q}`);
export const resumoReceber = (lojas = "") =>
  api.get<ResumoReceber>(`/contas-receber/resumo${lojas ? `?lojas=${encodeURIComponent(lojas)}` : ""}`);
export const lancarTitulo = (t: NovoTitulo) => api.post<Resposta & { id: number }>("/contas-receber", t);
export const corrigirTitulo = (id: number, t: NovoTitulo) => api.put<Resposta>(`/contas-receber/${id}`, t);
export const receberTitulos = (ids: number[], forma: string, data: string, observacao: string) =>
  api.post<Resposta>("/contas-receber/receber", { ids, forma, data: data || null, observacao: observacao || null });
export const estornarTitulos = (ids: number[]) => api.post<Resposta>("/contas-receber/estornar", { ids });
export const cancelarTitulos = (ids: number[], motivo: string) =>
  api.post<Resposta>("/contas-receber/cancelar", { ids, motivo });
