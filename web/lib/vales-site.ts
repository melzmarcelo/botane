/**
 * Vales vendidos pelo site (173): o liga/desliga e a chave Pix da loja.
 *
 * 🔑 Camada de service (regra da casa). A regra mora em `api/services/vales_site.py`.
 */
import { api } from "@/lib/api";

export type TipoDeChave = "CPF" | "CNPJ" | "TELEFONE" | "EMAIL" | "ALEATORIA";

export type ConfigDoSite = {
  ligado: boolean;
  tipo_chave: TipoDeChave | null;
  chave_pix: string | null;
  /** Até 25 letras (limite do Pix). */
  recebedor: string | null;
  /** Até 15 letras (limite do Pix). */
  cidade: string | null;
  instrucoes: string | null;
};

export type ModeloNoSite = { id: number; nome: string; no_site: boolean; pronto: boolean };

export type ConfigComModelos = ConfigDoSite & {
  atualizado_em: string | null;
  tipos: Record<TipoDeChave, string>;
  modelos: ModeloNoSite[];
};

export const MAX_RECEBEDOR = 25;
export const MAX_CIDADE = 15;

export const obter = () => api.get<ConfigComModelos>("/vales/site");
export const gravar = (d: ConfigDoSite) => api.put<ConfigDoSite & { message: string }>("/vales/site", d);
