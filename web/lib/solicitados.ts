import { api } from "./api";
import type { LeituraDaLista } from "./ordens-compra";

/**
 * Solicitação entre lojas POR ITEM (209, 11/12/2026, pedido do dono): uma lista de produtos solicitados, e a
 * remessa como status. Ver `api/services/solicitacoes_loja.py`.
 */

export type SituacaoSolicitado = "SOLICITADO" | "AGUARDANDO_COMPRA" | "EM_REMESSA" | "RECEBIDO" | "CANCELADO";
export type Urgencia = "HOJE" | "SEMANA" | "PODE_ESPERAR";

export const SITUACOES: Record<SituacaoSolicitado, string> = {
  SOLICITADO: "Solicitado",
  AGUARDANDO_COMPRA: "Aguardando compra",
  EM_REMESSA: "Em remessa",
  RECEBIDO: "Recebido",
  CANCELADO: "Cancelado",
};

export type ItemSolicitado = {
  id: number;
  status: SituacaoSolicitado;
  quantidade: number;
  urgencia: Urgencia;
  observacao: string | null;
  anotacao: string | null;
  criado_em: string;
  id_unidade_solicitante: number;
  id_unidade_fornecedora: number;
  id_produto: number;
  id_item_origem: number | null;
  id_transferencia: number | null;
  qtd_remessa: number | null;
  id_ordem_item: number | null;
  motivo_cancelamento: string | null;
  item: string;
  codigo: string | null;
  um: string;
  loja_solicitante: string;
  loja_fornecedora: string;
  pedido_por: string | null;
  cancelado_por_nome: string | null;
  status_remessa: string | null;
  data_envio: string | null;
  status_ordem: string | null;
  saldo_fornecedora: number;
};

export type Loja = { id: number; nome: string; apelido: string | null; matriz: boolean };

export const opcoesSolicitados = () => api.get<{ fornecedoras: Loja[] }>("/solicitados/opcoes");

export const opcoesDoProdutoSolicitado = (idProduto: number) =>
  api.get<{ id: number; nome: string; um: string;
    abertos: { id: number; quantidade: number; status: SituacaoSolicitado; id_unidade_fornecedora: number;
               pedido_por: string | null }[] }>(`/solicitados/produto/${idProduto}`);

export type Resumo = Record<SituacaoSolicitado, number> & { remessas: number };
export const resumoSolicitados = () => api.get<Resumo>("/solicitados/resumo");

export async function listarSolicitados(status: SituacaoSolicitado[], filtros: {
  busca?: string; outra_loja?: string; limite?: string; offset?: string;
}): Promise<{ itens: ItemSolicitado[]; total: number | null }> {
  const q = new URLSearchParams();
  status.forEach((s) => q.append("status", s));
  for (const [k, v] of Object.entries(filtros)) if (v) q.set(k, v);
  return api.listar<ItemSolicitado>(`/solicitados?${q}`);
}

export type NovoSolicitado = {
  id_produto: number;
  quantidade: number;
  urgencia: Urgencia;
  observacao: string | null;
  id_unidade_fornecedora?: number | null;
  somar_em?: number;
  chave: string;
};

export const pedirSolicitado = (corpo: NovoSolicitado) =>
  api.post<ItemSolicitado & { message: string; repetido: boolean }>("/solicitados", corpo);

export const corrigirSolicitado = (id: number, corpo: { quantidade?: number; urgencia?: Urgencia;
  observacao?: string | null }) => api.put<ItemSolicitado & { message: string }>(`/solicitados/${id}`, corpo);

export const cancelarSolicitados = (ids: number[], motivo: string | null) =>
  api.post<{ message: string }>("/solicitados/cancelar", { ids, motivo });

export const gerarOrdemDeCompra = (ids: number[]) =>
  api.post<{ message: string }>("/solicitados/ordem-de-compra", { ids });

export type LocalDeSaida = { id: number; nome: string; principal: boolean; saldo: number };
export type ParaRemessa = {
  itens: (ItemSolicitado & { locais: LocalDeSaida[]; id_local_sugerido: number | null })[];
  remessas_programadas: { id: number; status: string; data_envio: string | null; id_unidade_destino: number;
                          loja_destino: string; itens: number }[];
};
export const locaisParaRemessa = (ids: number[]) => api.post<ParaRemessa>("/solicitados/locais", { ids });

export type ItemDaRemessa = { id: number; quantidade: number; id_local_origem: number; restante: "COMPRAR" | "PENDENTE" };
export const gerarRemessa = (corpo: { itens: ItemDaRemessa[]; data_envio: string | null;
  observacao: string | null; id_remessa: number | null }) =>
  api.post<{ remessas: number[]; message: string }>("/solicitados/remessa", corpo);

export const enviarRemessa = (id: number) => api.post<{ message: string }>(`/solicitados/remessa/${id}/enviar`, {});
export const alterarDataDaRemessa = (id: number, data_envio: string | null) =>
  api.put<{ message: string }>(`/solicitados/remessa/${id}/data`, { data_envio });
export const tirarDaRemessa = (id: number, ids: number[]) =>
  api.post<{ message: string; remessa_cancelada: boolean }>(`/solicitados/remessa/${id}/tirar`, { ids });

export type RemessaNaLista = {
  id: number; status: string; enviada_em: string; recebida_em: string | null; data_envio: string | null;
  id_unidade_origem: number; id_unidade_destino: number; loja_origem: string; loja_destino: string;
  local_origem: string; itens: number; enviada_por: string | null; observacao: string | null;
};
export async function listarRemessas(status: string[]): Promise<RemessaNaLista[]> {
  const listas = await Promise.all(status.map((s) =>
    api.get<RemessaNaLista[]>(`/transferencias?status=${s}&limite=100`)));
  return listas.flat();
}

export const URGENCIAS_SOLIC: { valor: Urgencia; rotulo: string; dica: string }[] = [
  { valor: "HOJE", rotulo: "Urgente — hoje", dica: "Precisa chegar hoje." },
  { valor: "SEMANA", rotulo: "Esta semana", dica: "Pode ir na próxima remessa da semana." },
  { valor: "PODE_ESPERAR", rotulo: "Pode esperar", dica: "Sem pressa: vai quando der." },
];

/** 🔑 (11/12/2026) O pedido POR LISTA — a mesma leitura da ordem de compra, sobre os produtos que controlam estoque. */
export const interpretarListaSolicitada = (texto: string) =>
  api.post<LeituraDaLista>("/solicitados/interpretar", { texto });

export const pedirLoteSolicitado = (corpo: {
  itens: { id_produto: number; quantidade: number; urgencia: Urgencia; observacao: string | null }[];
  id_unidade_fornecedora: number | null;
  apelidos: { termo: string; id_produto: number }[];
}) => api.post<{ ids: number[]; aprendidos: number; message: string }>("/solicitados/lote", corpo);
