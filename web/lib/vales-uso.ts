/**
 * Vales, o uso no caixa (173): consultar o saldo pelo código, dar baixa com o cupom do PDV e estornar.
 *
 * 🔑 Camada de service (regra da casa). A regra mora em `api/services/vales_uso.py`.
 * ⚠️ O código vai no corpo (POST), nunca na URL.
 */
import { api } from "@/lib/api";

export type Movimento = {
  id: number;
  tipo: "BAIXA" | "ESTORNO";
  valor: number;
  cupom: string | null;
  id_estornada: number | null;
  motivo: string | null;
  criado_em: string;
  loja: string;
  criado_por: string;
  /** A baixa já foi estornada (continua no histórico). */
  estornada: boolean;
  saldo_depois: number;
  /** Quanto o cupom recebeu em VALE no PDV, se a venda já foi importada; nulo se ainda não chegou. */
  pdv_vale: number | null;
};

export type FichaDoVale = {
  id: number;
  /** A loja que vendeu (o vale vale em qualquer loja da casa). */
  loja: string;
  modelo: string;
  situacao: "AGUARDANDO" | "ATIVO" | "CANCELADO";
  valor: number;
  saldo: number;
  validade: string | null;
  vencido: boolean;
  presenteia: string | null;
  recebe: string | null;
  origem: "BALCAO" | "SITE" | "ANTIGO";
  codigo_final: string | null;
  pode_usar: boolean;
  /** Por que não pode usar agora (sem pagamento, cancelado, vencido, sem saldo). */
  bloqueio: string | null;
  historico: Movimento[];
  /** Os ajustes da data de vencimento (permissão `vales.prorrogar`). */
  ajustes_validade: AjusteDeValidade[];
};

export type AjusteDeValidade = {
  id: number;
  validade_antes: string;
  validade_nova: string;
  motivo: string;
  criado_em: string;
  loja: string;
  criado_por: string;
};

export const consultar = (codigo: string) => api.post<FichaDoVale>("/vales/uso/consultar", { codigo });
export const obter = (id: number) => api.get<FichaDoVale>(`/vales/uso/${id}`);
export const baixar = (id: number, d: { valor: number; cupom: string | null; chave: string }) =>
  api.post<FichaDoVale>(`/vales/uso/${id}/baixas`, d);
export const estornar = (idBaixa: number, motivo: string) =>
  api.post<FichaDoVale>(`/vales/uso/baixas/${idBaixa}/estornar`, { motivo });

/** Muda o vencimento (prorrogar ou reativar vencido), com o motivo. */
export const ajustarValidade = (id: number, validade: string, motivo: string) =>
  api.post<FichaDoVale>(`/vales/uso/${id}/validade`, { validade, motivo });

/**
 * O código como se escreve no cartão: XXXX-XXXX-XXXX, enquanto a pessoa digita.
 * 177: os vales ANTIGOS têm o código de antes do sistema (de 4 a 20 letras e números); o traço é só para
 * ler, a API ignora.
 */
export function formatarCodigo(texto: string): string {
  const c = texto.toUpperCase().replace(/[^0-9A-Z]/g, "").slice(0, 20);
  return c.match(/.{1,4}/g)?.join("-") ?? "";
}

/** Já dá para consultar: os do sistema têm 12; os antigos, de 4 a 20. */
export const codigoCompleto = (texto: string) => texto.replace(/[^0-9A-Z]/g, "").length >= 4;
