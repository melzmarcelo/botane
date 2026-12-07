/**
 * A conferência das vendas com o PDV Legal (05/12/2026) — camada de service.
 *
 * `GET /vendas/conferencia-pdv` explica a diferença com o que está gravado (fecha por
 * construção); `POST /pdv/conferencia` relê o PDV agora e acha o que não bate de verdade.
 * Ver `api/services/conferencia_pdv.py`.
 */
import { api } from "@/lib/api";

export type Parcela = { cupons: number; valor: number };

export type DocConferencia = {
  id_venda: number; documento: string | null; hora: string | null; canal: string | null;
  motivo: string | null; valor: number; taxa_entrega?: number; acrescimo?: number; itens?: number;
};

export type Somas = {
  botane: Parcela; pdv: Parcela; taxa_entrega: Parcela; acrescimo: Parcela;
  reclassificadas: Parcela; so_botane: Parcela; diferenca: number;
};

export type DiaConferencia = Somas & {
  data: string;
  documentos: { taxas: DocConferencia[]; reclassificadas: DocConferencia[]; so_botane: DocConferencia[] };
};

export type Conferencia = { inicio: string; fim: string; dias: DiaConferencia[]; total: Somas };

export type CupomDoPdv = {
  documento: string; data: string; hora?: string | null; cupom?: string | null;
  id_venda?: number | null; valor_pdv?: number; valor_botane?: number; diferenca?: number;
  motivo?: string;
};

export type Releitura = {
  inicio: string; fim: string; modo?: string;
  dias: Record<string, Parcela>;
  total: Parcela;
  faltam_no_botane: CupomDoPdv[];
  a_mais_no_botane: CupomDoPdv[];
  valor_diferente: CupomDoPdv[];
  confere: boolean;
};

export const conferenciaPdv = (inicio: string, fim: string) =>
  api.get<Conferencia>(`/vendas/conferencia-pdv?inicio=${inicio}&fim=${fim}`);

export const relerPdv = (inicio: string, fim: string) =>
  api.post<Releitura>("/pdv/conferencia", { inicio, fim });

/**
 * 🔑 Traz do PDV os cupons do período (06/12/2026): grava o que falta e corrige o desconto do que já
 * existe. É a busca de sempre (`/pdv/sincronizar`), com o período da conferência — até 60 dias.
 */
export const trazerDoPdv = (inicio: string, fim: string) =>
  api.post<{ message: string; importadas?: number; falhas?: unknown[];
             descontos_corrigidos?: unknown[] }>(
    `/pdv/sincronizar?desde=${encodeURIComponent(inicio)}&ate=${encodeURIComponent(fim)}`);
