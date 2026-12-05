/**
 * Vales vendidos pelo site (173): o liga/desliga e o recado ao cliente.
 *
 * 🔑 Camada de service (regra da casa). A regra mora em `api/services/vales_site.py`.
 * 🔑 189: a chave Pix é do CADASTRO DA LOJA (Administração ▸ Lojas); aqui ela só é mostrada.
 */
import { api } from "@/lib/api";

export type TipoDeChave = "CPF" | "CNPJ" | "TELEFONE" | "EMAIL" | "ALEATORIA";

/** O que esta tela grava. */
export type ConfigDoSite = {
  ligado: boolean;
  instrucoes: string | null;
};

/** A chave da loja, só para mostrar. `chave_pix` nula = a loja ainda não tem a chave completa. */
export type PixDaLoja = {
  tipo_chave: TipoDeChave | null;
  chave_pix: string | null;
  recebedor: string | null;
  cidade: string | null;
};

export type ModeloNoSite = { id: number; nome: string; no_site: boolean; pronto: boolean };

export type ConfigComModelos = ConfigDoSite & PixDaLoja & {
  id_unidade: number;
  atualizado_em: string | null;
  tipos: Record<TipoDeChave, string>;
  modelos: ModeloNoSite[];
};

export const obter = () => api.get<ConfigComModelos>("/vales/site");
export const gravar = (d: ConfigDoSite) =>
  api.put<ConfigDoSite & PixDaLoja & { message: string }>("/vales/site", d);
