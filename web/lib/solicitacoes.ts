/**
 * Solicitações entre lojas (178, 03/12/2026): a filial pede, a matriz monta a remessa; o que não vai vira a
 * solicitação das pendências, sozinha.
 */
import { api } from "@/lib/api";

export type Situacao = "ABERTA" | "ATENDIDA" | "CANCELADA";

export type OndeTem = { id_local: number; local: string; quantidade: number };

export type ItemSolicitado = {
  id: number; id_produto: number; produto: string; codigo: string | null; um: string;
  quantidade: number; qtd_atendida: number | null; observacao: string | null;
  /** Onde o produto tem saldo NA LOJA QUE FORNECE. */
  onde_tem: OndeTem[];
};

export type Solicitacao = {
  id: number; status: Situacao; criada_em: string; atendida_em: string | null; cancelada_em: string | null;
  observacao: string | null;
  id_unidade_solicitante: number; id_unidade_fornecedora: number; id_local_destino: number;
  loja_solicitante: string; loja_fornecedora: string; local_destino: string;
  criada_por: string; atendida_por: string | null;
  id_transferencia: number | null; id_solicitacao_origem: number | null; id_pendencias: number | null;
  itens: ItemSolicitado[];
};

export type SolicitacaoNaLista = Omit<Solicitacao, "itens" | "cancelada_em" | "atendida_por" | "id_pendencias"
  | "id_local_destino"> & { itens: number };

export type Opcoes = {
  fornecedoras: { id: number; nome: string; apelido: string | null; matriz: boolean }[];
  destinos: { id: number; nome: string; principal: boolean }[];
};

export const opcoesDeSolicitacao = () => api.get<Opcoes>("/solicitacoes/opcoes");

export const listarSolicitacoes = (parametros: Record<string, string>) =>
  api.listar<SolicitacaoNaLista>(`/solicitacoes?${new URLSearchParams(parametros)}`);

export const obterSolicitacao = (id: number) => api.get<Solicitacao>(`/solicitacoes/${id}`);

export const criarSolicitacao = (corpo: {
  chave: string; id_local_destino: number; id_unidade_fornecedora: number | null; observacao: string | null;
  itens: { id_produto: number; quantidade: number }[];
}) => api.post<Solicitacao & { message: string; repetido: boolean }>("/solicitacoes", corpo);

export const atenderSolicitacao = (id: number, corpo: {
  chave: string; observacao: string | null;
  itens: { id_produto: number; id_local_origem: number; quantidade: number }[];
}) => api.post<{ id_transferencia: number; id_pendencias: number | null; pendentes: number; message: string }>(
  `/solicitacoes/${id}/atender`, corpo);

/** 10/12/2026: só o programador — apaga a solicitação de teste (a remessa dela fica). */
export const excluirSolicitacao = (id: number) => api.delete<{ message: string }>(`/solicitacoes/${id}`);

export const cancelarSolicitacao = (id: number) =>
  api.post<{ message: string }>(`/solicitacoes/${id}/cancelar`, {});

export const SITUACAO: Record<Situacao, string> = { ABERTA: "aberta", ATENDIDA: "atendida", CANCELADA: "cancelada" };
