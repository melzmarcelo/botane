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
  chave: string; id_local_destino: number; observacao: string | null;
  itens: { id_produto: number; id_local_origem: number; quantidade: number }[];
}) => api.post<RespostaTransferir>("/tarefas/transferir", corpo);
