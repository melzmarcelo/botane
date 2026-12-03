/**
 * Revisão dos cupons do PDV gravados como cancelados — camada de service.
 *
 * 🔴 Até 03/12/2026 o cupom com UM item cancelado entrava INTEIRO como cancelado (o PDV
 * liga `iscancelado` no cabeçalho nesse caso). A rota relê o PDV no período e, com
 * `aplicar`, devolve essas vendas à receita sem o item cancelado.
 */
import { api } from "@/lib/api";

export type VendaRevisada = {
  id_venda: number;
  data: string;
  documento: string;
  valor_gravado: number;
  valor_que_entra: number;
  itens_cancelados: { descricao: string | null; quantidade: number; valor: number }[];
  status_nota: string | null;
  /** Por que não pode ser corrigida agora (período fechado no CMV, por exemplo). */
  bloqueio: string | null;
  reativada: boolean;
};

export type RevisaoCancelados = {
  inicio: string;
  fim: string;
  cupons_lidos: number;
  encontradas: number;
  valor_encontrado: number;
  reativadas: number;
  valor_reativado: number;
  bloqueadas: number;
  falhas: { documento: string; erro: string }[];
  vendas: VendaRevisada[];
  modo: string;
  message: string;
};

export const TETO_REVISAO_DIAS = 120;

export function revisarCancelados(inicio: string, fim: string, aplicar = false) {
  return api.post<RevisaoCancelados>("/pdv/cancelados/revisar", { inicio, fim, aplicar });
}
