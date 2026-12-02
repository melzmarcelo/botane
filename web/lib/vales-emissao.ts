/**
 * Vales, parte 2: a emissão (pedido, pagamento confirmado e impressão).
 *
 * 🔑 Camada de service (regra da casa). A regra mora em `api/services/vales_emissao.py`.
 * ⚠️ O código inteiro nunca chega à tela: só os quatro últimos. Ele sai no PDF.
 */
import { api } from "@/lib/api";

export type SituacaoDoVale = "AGUARDANDO" | "ATIVO" | "CANCELADO";
/** PDV = vendido no PDV como o produto VALE-PRESENTE (o balcão), com o cupom opcional. */
export type FormaDePagamento = "PIX" | "DINHEIRO" | "CREDITO" | "DEBITO" | "PDV";

export type Vale = {
  id: number;
  id_modelo: number;
  modelo: string;
  situacao: SituacaoDoVale;
  valor: number;
  validade_meses: number;
  presenteia: string | null;
  recebe: string | null;
  codigo_final: string | null;
  validade: string | null;
  vencido: boolean;
  valor_pago: number | null;
  forma_pagamento: FormaDePagamento | null;
  cupom: string | null;
  confirmado_em: string | null;
  confirmado_por: string | null;
  motivo: string | null;
  criado_em: string;
  criado_por: string;
};

/** Um modelo pronto para emitir, com os valores permitidos. */
export type ModeloParaEmitir = { id: number; nome: string; valores: number[]; validade_meses: number };

export const ROTULO_SITUACAO: Record<SituacaoDoVale, string> = {
  AGUARDANDO: "aguardando pagamento",
  ATIVO: "pago",
  CANCELADO: "cancelado",
};

export const FORMAS: { v: FormaDePagamento; r: string }[] = [
  { v: "PIX", r: "Pix" },
  { v: "DINHEIRO", r: "Dinheiro" },
  { v: "CREDITO", r: "Crédito" },
  { v: "DEBITO", r: "Débito" },
  { v: "PDV", r: "PDV" },
];

export function listar(parametros: Record<string, string>, filtros: { situacao: string; busca: string }) {
  const q = new URLSearchParams(parametros);
  if (filtros.situacao) q.set("situacao", filtros.situacao);
  if (filtros.busca.trim()) q.set("busca", filtros.busca.trim());
  return api.listar<Vale>(`/vales/emissoes?${q}`);
}

export const modelos = () => api.get<ModeloParaEmitir[]>("/vales/emissoes/modelos");

export const emitir = (d: { id_modelo: number; valor: number; presenteia: string | null; recebe: string | null; chave: string }) =>
  api.post<Vale>("/vales/emissoes", d);

export const confirmar = (id: number, d: { forma_pagamento: FormaDePagamento; valor_pago: number | null; cupom: string | null }) =>
  api.post<Vale>(`/vales/emissoes/${id}/confirmar`, d);

export const cancelar = (id: number, motivo: string) =>
  api.post<Vale>(`/vales/emissoes/${id}/cancelar`, { motivo });

export const imprimir = (id: number) => api.abrir(`/vales/emissoes/${id}/vale.pdf`);

/** O código inteiro, para escrever no cartão à mão. ⚠️ Cada consulta fica na auditoria. */
export const verCodigo = (id: number) => api.post<{ codigo: string }>(`/vales/emissoes/${id}/codigo`, {});

export type FolhaDosCartoes = "CARTAO" | "A4";

/** Cartões em branco do modelo, para preencher à mão: sem código e sem data; o valor é opcional. */
export function imprimirCartoes(idModelo: number, d: { quantidade: number; valor: number | null; folha: FolhaDosCartoes; linhas: boolean }) {
  const q = new URLSearchParams({ quantidade: String(d.quantidade), folha: d.folha, linhas: String(d.linhas) });
  if (d.valor) q.set("valor", String(d.valor));
  return api.abrir(`/vales/emissoes/modelos/${idModelo}/cartoes.pdf?${q}`);
}

/** Uma chave por janela aberta. ⚠️ `randomUUID` só existe em endereço seguro (https ou localhost). */
export const novaChave = () =>
  typeof crypto !== "undefined" && "randomUUID" in crypto
    ? crypto.randomUUID()
    : `${Date.now()}-${Math.random().toString(36).slice(2)}-${Math.random().toString(36).slice(2)}`;
