/**
 * Compras — camada de service (regra da casa: página não chama `api`).
 * A tela de notas nasceu chamando a API direto; o que entra novo mora aqui.
 */
import { api } from "@/lib/api";

/** Quantas notas e quanto somam, no mesmo filtro da lista. */
export type ResumoNotas = {
  notas: number;
  /** Sem as canceladas e as não encontradas no Omie: o que é COMPRA. */
  valor: number;
  por_status: { status: string; notas: number; valor: number }[];
};

/** `q` é a mesma query de filtros da lista, sem página. */
export const resumoNotas = (q: URLSearchParams) =>
  api.get<ResumoNotas>(`/notas/resumo${q.toString() ? `?${q}` : ""}`);

/** Em que pé a nota está para o lote. Quem decide é o servidor. */
export type SituacaoNoLote = "pronta" | "conferir" | "travada";

export type NotaDoLote = {
  id: number;
  numero: string | null;
  fornecedor: string | null;
  data: string | null;
  valor_total: number;
  itens: number;
  situacao: SituacaoNoLote;
  /** A frase do lançamento (travada) ou o que conferir. Nula na pronta. */
  motivo: string | null;
  /** Quanto entra no estoque — só na pronta. */
  valor_estoque?: number;
  /**
   * Quantos produtos desta nota já têm movimento com data POSTERIOR à dela — a
   * nota atrasada. Não trava; pede reprocessar esses produtos depois.
   */
  fora_de_ordem?: number;
};

export type PreviaDoLote = {
  notas: NotaDoLote[];
  resumo: Record<SituacaoNoLote, { notas: number; valor: number }>;
  /** Os cadastros que seguram notas travadas, do que solta mais para o que solta menos. */
  destrava: {
    id: number;
    codigo: string | null;
    nome: string;
    causa: "sem_unidade" | "arquivado";
    notas: number;
  }[];
};

export type ResultadoDoLote = {
  lancadas: NotaDoLote[];
  /** As pedidas que não entraram, cada uma com o motivo. */
  fora: NotaDoLote[];
  notas: number;
  itens: number;
  valor: number;
  message: string;
};

/**
 * O que "lançar as conciliadas" faria — o lançamento de verdade, ensaiado e
 * desfeito no servidor. Não grava nada.
 */
export const previaDoLote = () => api.get<PreviaDoLote>("/notas/lote/previa");

/**
 * Lança as notas prontas de `ids`. ⚠️ A lista só RESTRINGE: o servidor
 * reclassifica cada nota na hora, e a que deixou de estar pronta volta em `fora`.
 */
export const lancarLote = (ids: number[]) =>
  api.post<ResultadoDoLote>("/notas/lote/lancar", { ids });

/**
 * 🔑 **Nota RECEBIDA** (migração 168, pedido do dono, 26/11/2026): a mercadoria chegou e
 * falta o recebimento no Omie. O nome de quem recebeu é obrigatório e fica na nota.
 */
export const marcarRecebida = (idNota: number, recebidoPor: string, observacao?: string) =>
  api.post<{ message: string }>(`/notas/${idNota}/receber`,
                                { recebido_por: recebidoPor, observacao: observacao?.trim() || null });

export const desfazerRecebimento = (idNota: number) =>
  api.delete<{ message: string }>(`/notas/${idNota}/receber`);
