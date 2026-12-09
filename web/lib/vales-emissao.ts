/**
 * Vales, parte 2: a emissão (pedido, pagamento confirmado e impressão).
 *
 * 🔑 Camada de service (regra da casa). A regra mora em `api/services/vales_emissao.py`.
 * ⚠️ O código inteiro nunca chega à tela: só os quatro últimos. Ele sai no PDF.
 */
import { api } from "@/lib/api";

export type SituacaoDoVale = "AGUARDANDO" | "ATIVO" | "CANCELADO";
/** PDV = vendido no PDV como o produto VALE-PRESENTE (o balcão), com o cupom opcional. */
export type FormaDePagamento = "PIX" | "DINHEIRO" | "CREDITO" | "DEBITO" | "PDV" | "ANTERIOR";

export type Vale = {
  id: number;
  /** 🔑 (09/12/2026) De que loja é o vale — aparece na capa quando a lista mostra outra loja ou a rede. */
  id_unidade: number;
  loja: string;
  id_modelo: number;
  modelo: string;
  situacao: SituacaoDoVale;
  valor: number;
  /** 173: o que ainda se pode usar (valor − baixas + estornos). */
  saldo: number | null;
  validade_meses: number;
  presenteia: string | null;
  recebe: string | null;
  codigo_final: string | null;
  validade: string | null;
  vencido: boolean;
  valor_pago: number | null;
  forma_pagamento: FormaDePagamento | null;
  cupom: string | null;
  /** Só os números, com DDD. Opcional: a venda pelo WhatsApp pode enviar depois. */
  telefone: string | null;
  /** 🔑 199: o cartão que o cliente quer; null = de antes da pergunta. */
  cartao: "FISICO" | "ONLINE" | null;
  /** Quando a pessoa compartilhou pelo WhatsApp do celular da loja (o sistema não vê a entrega). */
  enviado_em: string | null;
  enviado_por: string | null;
  /** 173: BALCAO (emitido na loja) ou SITE (o cliente pediu pelo site e paga por Pix). */
  origem: "BALCAO" | "SITE" | "ANTIGO";
  /** 177: quanto se cobra (com o desconto do modelo); sem desconto, o próprio valor. */
  preco: number;
  /** 177: o vale antigo diz quando foi vendido (antes do sistema). */
  vendido_em: string | null;
  /** Quem pediu pelo site (o nome do cadastro). Nulo no balcão. */
  comprador: string | null;
  /** O cliente enviou o comprovante do Pix pelo site. Abre por `abrirComprovante`. */
  tem_comprovante: boolean;
  comprovante_em: string | null;
  confirmado_em: string | null;
  confirmado_por: string | null;
  motivo: string | null;
  criado_em: string;
  criado_por: string;
};

/** Um modelo pronto para emitir, com os valores permitidos. */
export type ModeloParaEmitir = {
  id: number; nome: string; valores: number[]; validade_meses: number;
  /** 177: o preço de cada valor (com o desconto), na mesma ordem. */
  precos: number[]; desconto_tipo: "PERCENTUAL" | "VALOR" | null; desconto: number | null;
};

/** 177: o vale vendido antes do sistema, com o código que o cliente já tem. */
export type DadosValeAntigo = {
  id_modelo: number; codigo: string; valor: number; valor_pago: number | null; usado: number | null;
  vendido_em: string; validade: string; presenteia: string | null; recebe: string | null;
  telefone: string | null; observacao: string | null; chave: string;
};
export const modelosParaAntigos = () =>
  api.get<{ id: number; nome: string; validade_meses: number; situacao: string }[]>("/vales/emissoes/modelos-antigos");
export const cadastrarAntigo = (d: DadosValeAntigo) => api.post<Vale>("/vales/emissoes/antigos", d);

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
/** 177: a forma do vale antigo (não se escolhe na confirmação). */
export const ROTULO_ANTERIOR = "Antes do sistema";

export function listar(parametros: Record<string, string>,
                       filtros: { situacao: string; busca: string; origem?: string; cartao?: string; lojas?: string }) {
  const q = new URLSearchParams(parametros);
  // 🔑 (09/12/2026) "" = a loja do seletor; "todas" = a rede; ou o id de outra loja.
  if (filtros.lojas) q.set("lojas", filtros.lojas);
  if (filtros.situacao) q.set("situacao", filtros.situacao);
  if (filtros.origem) q.set("origem", filtros.origem);
  if (filtros.cartao) q.set("cartao", filtros.cartao);
  if (filtros.busca.trim()) q.set("busca", filtros.busca.trim());
  return api.listar<Vale>(`/vales/emissoes?${q}`);
}

export const modelos = () => api.get<ModeloParaEmitir[]>("/vales/emissoes/modelos");

export const emitir = (d: { id_modelo: number; valor: number; presenteia: string | null; recebe: string | null; telefone: string | null; cartao: "FISICO" | "ONLINE"; chave: string }) =>
  api.post<Vale>("/vales/emissoes", d);

export const confirmar = (id: number, d: { forma_pagamento: FormaDePagamento; valor_pago: number | null; cupom: string | null }) =>
  api.post<Vale>(`/vales/emissoes/${id}/confirmar`, d);

export const cancelar = (id: number, motivo: string) =>
  api.post<Vale>(`/vales/emissoes/${id}/cancelar`, { motivo });

export const imprimir = (id: number) => api.abrir(`/vales/emissoes/${id}/vale.pdf`);

/** 173: o comprovante do Pix que o cliente enviou pelo site (foto ou PDF), numa aba nova. */
export const abrirComprovante = (id: number) => api.abrir(`/vales/emissoes/${id}/comprovante`);

/** A referência que vai no Pix do site e aparece no extrato (igual à da API). */
export const referenciaDoPix = (id: number) => `VALE${id}`;

/** O código inteiro, para escrever no cartão à mão. ⚠️ Cada consulta fica na auditoria. */
export const verCodigo = (id: number) => api.post<{ codigo: string }>(`/vales/emissoes/${id}/codigo`, {});

/**
 * Venda pelo WhatsApp (pedido do dono, 02/12/2026): a conversa é no celular da loja, e o sistema só
 * entrega o PDF. ⚠️ O PDF tem o código inteiro: nunca vai para link público, só para o compartilhar.
 */
export const NOME_DO_ARQUIVO = "vale-presente-botane.pdf";

export async function pdfParaEnviar(id: number): Promise<File> {
  const blob = await api.arquivo(`/vales/emissoes/${id}/vale.pdf`);
  return new File([blob], NOME_DO_ARQUIVO, { type: "application/pdf" });
}

export const registrarEnvio = (id: number, telefone: string | null) =>
  api.post<Vale>(`/vales/emissoes/${id}/whatsapp`, { telefone });

/** 🔑 (08/12/2026, pedido do dono) O lembrete do vale que espera o pagamento: o servidor monta o texto (com o
 * WhatsApp da loja), a loja manda do celular dela. Não é automático. */
export type Cobranca = { telefone: string | null; texto: string; numero_da_loja: string | null };
export const cobranca = (id: number) => api.get<Cobranca>(`/vales/emissoes/${id}/cobranca`);
export const registrarCobranca = (id: number) => api.post<{ message: string }>(`/vales/emissoes/${id}/cobranca`, {});

/** O texto que vai junto do PDF. */
export function mensagemDoVale(v: Vale, dia: (d: string) => string): string {
  const valor = v.valor.toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
  const para = v.recebe ? `, para ${v.recebe}` : "";
  return `Olá! Segue o vale-presente Botané de ${valor}${para}. Usar até ${dia(v.validade!)}. Apresente o código na loja.`;
}

/** wa.me com o número (55 + DDD + número) e o texto. Sem telefone, o WhatsApp pede o contato. */
export function linkDaConversa(telefone: string | null, texto: string): string {
  const d = (telefone ?? "").replace(/\D/g, "");
  const numero = d.length === 10 || d.length === 11 ? `55${d}` : d;
  return `https://wa.me/${numero}?text=${encodeURIComponent(texto)}`;
}

/** O celular sabe entregar um arquivo a outro app (o WhatsApp Business)? */
export function podeCompartilharArquivo(arquivo: File | null): boolean {
  return !!arquivo && typeof navigator !== "undefined" && "canShare" in navigator
    && navigator.canShare({ files: [arquivo] });
}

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
