/**
 * Estoque ▸ Transferências (03/12/2026): o histórico das transferências da loja e a nova, em lote.
 * A nova usa o mesmo envio das Tarefas (`POST /tarefas/transferir`); a lista sai dos envios dele.
 */
import { api } from "@/lib/api";
import { type Local } from "@/lib/cadastros";

/**
 * Os locais da loja e os de todas as lojas que a pessoa enxerga. 🔑 O destino pode ser a prateleira da OUTRA loja
 * (a matriz produz e manda para a filial); o servidor barra o que ela não enxerga.
 */
export async function locaisParaTransferir(): Promise<{ daLoja: Local[]; todos: Local[] }> {
  const [daLoja, todos] = await Promise.all([
    api.get<Local[]>("/locais"),
    api.get<Local[]>("/locais?todas_lojas=true").catch(() => [] as Local[]),
  ]);
  return { daLoja, todos };
}

export const ondeTemSaldo = (idProduto: number) =>
  api.get<{ id_local: number; local: string; quantidade: number }[]>(`/produtos/${idProduto}/locais`);

export type ItemTransferido = {
  id_produto: number; produto: string; um: string; quantidade: number; origem: string;
  /** Só na remessa para outra loja: EM_TRANSITO, RECEBIDA ou CANCELADA. */
  situacao?: string;
};

export type Transferencia = {
  id: number;
  /** 16/12/2026: "envio" (feita por esta tela; `id` é o envio) ou "remessa" (pelo Claude, pela Solicitação ou vinda de
   * outra loja; `id` é o da remessa). */
  fonte: "envio" | "remessa";
  /** A remessa que VEM de outra loja: o nome dela (quem recebe é esta loja). */
  vinda_de: string | null;
  /** A situação da remessa, quando todas as linhas estão na mesma. */
  situacao: string | null;
  criado_em: string;
  desfeito_em: string | null;
  resumo: string;
  usuario: string;
  outra_loja: boolean;
  remessas: number[];
  destino: string | null;
  observacao: string | null;
  itens: ItemTransferido[];
};

export type RespostaTransferir = { message: string; remessas?: number[]; negativos?: string[] };

export const listarTransferencias = (parametros: Record<string, string>) =>
  api.listar<Transferencia>(`/tarefas/transferencias?${new URLSearchParams(parametros)}`);

export const transferirEmLote = (corpo: {
  /** 182: INTERNA = `id_local_destino`; para a FILIAL = `id_unidade_destino`, sem local (ela escolhe ao receber). */
  chave: string; id_local_destino?: number; id_unidade_destino?: number; observacao: string | null;
  itens: ItemQueVai[];
}) => api.post<RespostaTransferir>("/tarefas/transferir", corpo);

/** O item da remessa: um produto do cadastro, ou (232, melhoria #8) um item FORA DO CADASTRO, pelo nome. */
export type ItemQueVai =
  | { id_produto: number; id_local_origem: number; quantidade: number }
  | { descricao_livre: string; um_livre: string | null; id_local_origem: number; quantidade: number };

/** 04/12/2026: a folha da remessa no padrão do sistema — o PDF com o timbre da casa, numa aba nova. */
export const imprimirRemessa = (idRemessa: number) => api.abrir(`/transferencias/${idRemessa}/remessa.pdf`);

/** 10/12/2026: só o programador — apaga a transferência de teste da lista, estornando o que ela lançou. */
export const excluirTransferencia = (idEnvio: number) =>
  api.delete<{ id: number; message: string }>(`/tarefas/transferencias/${idEnvio}`);

/** 10/12/2026: só o programador — apaga a remessa, estornando o que ela lançou. */
export const excluirRemessa = (id: number) => api.delete<{ id: number; message: string }>(`/transferencias/${id}`);

/** 03/12/2026: cancela pela lista — a remessa em trânsito, ou a interna (estorna as duas pontas). */
export const cancelarTransferencia = (idEnvio: number) =>
  api.post<{ id: number; message: string }>(`/tarefas/transferencias/${idEnvio}/cancelar`, {});

/** 🔑 (15/12/2026, dono) A transferência POR LISTA: a mesma leitura da ordem de compra e da solicitação. */
export const interpretarListaTransferencia = (texto: string) =>
  api.post<import("@/lib/ordens-compra").LeituraDaLista>("/transferencias/interpretar", { texto });
export const aprenderNaTransferencia = (apelidos: { termo: string; id_produto: number }[]) =>
  api.post<{ aprendidos: number }>("/transferencias/apelidos", apelidos);
export const unidadeNaTransferencia = (idProduto: number) =>
  api.get<{ id: number; nome: string; um: string }>(`/transferencias/produto/${idProduto}`);
/** 16/12/2026: cancelar a remessa que não nasceu na tela de Transferências (Claude, Solicitação) — pela rota dela. */
export const cancelarRemessa = (id: number) =>
  api.post<{ message: string }>(`/transferencias/${id}/cancelar`, {});

/** 🔑 (16/12/2026, melhoria #6) Itens a mais numa remessa programada ou a caminho — só a loja que manda. */
export type ItemAMais = {
  id_produto?: number; quantidade: number; id_local_origem: number; observacao?: string | null;
  /** 232: item fora do cadastro (sem `id_produto`). */
  descricao_livre?: string; um_livre?: string | null;
};
export const incluirNaRemessa = (id: number, itens: ItemAMais[]) =>
  api.post<{ message: string; novos: number; somados: number }>(`/transferencias/${id}/itens`, { itens });

/** (melhoria #6) Junta remessas não recebidas, da loja atual para a mesma loja, na de número mais baixo. */
export const juntarRemessas = (ids: number[]) =>
  api.post<{ id: number; juntadas: number[]; message: string }>("/transferencias/juntar", { ids });

/** 232 (melhoria #8): qual produto do cadastro é o item que foi fora do cadastro (nulo desfaz). */
export const apontarProdutoNaRemessa = (id: number, idItem: number, idProduto: number | null) =>
  api.post<{ message: string }>(`/transferencias/${id}/itens/${idItem}/produto`, { id_produto: idProduto });
