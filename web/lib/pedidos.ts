/**
 * Pedidos pelo catálogo do site — camada de service (regra da casa).
 *
 * 🔑 Pedido do dono (28/09/2026): *"o cliente poder realizar pedidos diretamente na tela de
 * catálogo … uma tela com pedidos, um painel para acompanhar e aviso na tela inicial."*
 * Regra em `api/services/pedidos.py`; decisões em `docs/pedidos-estudo.md` (seção 0).
 */
import { api } from "@/lib/api";

export type Situacao = "NOVO" | "CONFIRMADO" | "ENTREGUE" | "RECUSADO" | "CANCELADO";
export type FormaPagamento = "RETIRADA" | "ENTREGA" | "WHATSAPP" | "PIX";

export type ConfigPedidos = {
  aceita: boolean;
  retirada: boolean;
  entrega: boolean;
  taxa_entrega: number;
  pedido_minimo: number;
  antecedencia_min: number;
  antecedencia_max_dias: number;
  pagamentos: FormaPagamento[];
  texto_pagamento: string | null;
  /** 188: em que modos o "Pix pelo app" vale. */
  pix_modos: ("RETIRADA" | "ENTREGA")[];
  /** 188 (só leitura): a loja tem a chave Pix (Vale-presente ▸ venda pelo site). */
  chave_pix_loja?: boolean;
  /** 189: a loja do catálogo — o aviso leva ao cadastro dela, onde mora a chave Pix. */
  id_unidade?: number;
  /** 198: o produto "Taxa de entrega" cuja tabela (cidade/bairro, por loja) dá a taxa; nulo = a taxa fixa. */
  id_produto_entrega?: number | null;
  /** 198: entrega grátis a partir deste subtotal; nulo = nunca. */
  entrega_gratis_acima?: number | null;
};

export type PedidoResumo = {
  id: number;
  /** 🔑 (09/12/2026) A loja do pedido — aparece quando a lista mostra outra loja ou a rede. */
  id_unidade: number;
  loja: string;
  numero: number;
  nome: string;
  /** Nulo no pedido da MESA (Cardápio Vivo, 115): ele não pede telefone. */
  telefone: string | null;
  modo: "RETIRADA" | "ENTREGA" | "MESA";
  modo_rotulo: string;
  endereco: string | null;
  para_quando: string;
  forma_pagamento: FormaPagamento | null;
  pagamento_rotulo: string;
  total: number;
  situacao: Situacao;
  motivo: string | null;
  alterado: boolean;
  lancado_pdv_em: string | null;
  cupom_pdv: string | null;
  id_venda: number | null;
  pago_em: string | null;
  pago_como: string | null;
  /** 188: o comprovante do Pix pelo app (abre por `abrirComprovante`). */
  comprovante_url?: string | null;
  comprovante_em?: string | null;
  entregue_em: string | null;
  criado_em: string;
  catalogo: string | null;
  itens: number;
  /** Cardápio Vivo (115): de onde veio e, se da mesa, qual. */
  origem?: "SITE" | "CARDAPIO" | "CASA" | "ORCAMENTO";
  /** 215: o pedido da casa — canal, condição de pagamento combinada e o orçamento de onde veio. */
  canal?: string | null;
  condicao_pagamento?: "TUDO_NO_PEDIDO" | "SINAL" | "NA_ENTREGA" | "FATURADO" | null;
  sinal_valor?: number | null;
  id_orcamento?: number | null;
  mesa?: string | null;
  salao?: string | null;
  /** 🔑 217: a fase da tela ("aguardando pagamento" é o confirmado com o sinal em aberto) e o dinheiro pelos títulos. */
  fase?: Fase;
  fase_rotulo?: string;
  a_receber?: number;
  recebido?: number;
  liberado_em?: string | null;
  /** 219: saiu para entrega (a hora) e quem leva. */
  saiu_em?: string | null;
  entregador?: string | null;
  /** 218: a situação da OS do pedido (nula = sem OS). */
  os_situacao?: "ABERTA" | "PRONTA" | "CANCELADA" | null;
};

export type Fase = Situacao | "AGUARDANDO_PAGAMENTO" | "EM_PRODUCAO" | "AGUARDANDO_ENTREGA" | "SAIU_PARA_ENTREGA";

/** 🔑 217/218: a etiqueta da fase — o que a situação gravada não diz (pagamento, produção). */
export const FASE: Partial<Record<Fase, { r: string; cor: "erva" | "alerta" | "neutro" }>> = {
  AGUARDANDO_PAGAMENTO: { r: "aguardando pagamento", cor: "alerta" },
  EM_PRODUCAO: { r: "em produção", cor: "alerta" },
  AGUARDANDO_ENTREGA: { r: "aguardando entrega", cor: "erva" },
  SAIU_PARA_ENTREGA: { r: "saiu para entrega", cor: "erva" },
};

/** 217: um título do contas a receber — uma parte do pagamento do pedido (sinal, restante, total, faturado). */
export type Titulo = {
  id: number;
  parcela: "TOTAL" | "SINAL" | "SALDO" | "FATURADO";
  parcela_rotulo: string;
  pagar_antes: boolean;
  trava_entrega: boolean;
  valor: number;
  vencimento: string;
  situacao: "ABERTO" | "RECEBIDO" | "CANCELADO";
  situacao_rotulo: string;
  recebido_em: string | null;
  forma: string | null;
  forma_rotulo: string | null;
  forma_prevista: string | null;
  recebido_por_nome: string | null;
  motivo_cancelamento: string | null;
  vencido: boolean;
};

export const FORMAS_RECEBIDAS: [string, string][] = [
  ["PIX", "Pix"], ["CARTAO", "Cartão"], ["DINHEIRO", "Dinheiro"], ["TRANSFERENCIA", "Transferência"],
  ["LINK", "Link de pagamento"], ["BOLETO", "Boleto"], ["OUTRO", "Outro"],
];

export type ItemDoPedido = {
  id: number;
  /** Nulo = item LIVRE (veio do orçamento ou do pedido digitado, 215). */
  id_produto: number | null;
  nome: string;
  quantidade: number;
  preco_unitario: number;
  total: number;
  observacao: string | null;
  /** Os adicionais escolhidos na mesa, congelados no envio (115). */
  /** 188: `interno` = só da casa (o cliente não escolheu nem viu: a palha da cesta) — para montar e lançar no PDV. */
  adicionais?: { nome: string; preco: number | null; quantidade?: number; interno?: boolean }[] | null;
};

export type PedidoCompleto = Omit<PedidoResumo, "itens"> & {
  observacao: string | null;
  subtotal: number;
  taxa_entrega: number;
  /** 215 */
  desconto?: number;
  /** 221 */
  taxa_montagem?: number;
  desconto_quantidade?: number;
  faturado_vencimento?: string | null;
  meio_pagamento?: string | null;
  meio_pagamento_descricao?: string | null;
  orcamento_versao?: number | null;
  itens: ItemDoPedido[];
  /** 217 */
  titulos?: Titulo[];
  trava_entrega?: number;
  liberado_por_nome?: string | null;
  /** 219 */
  saiu_por_nome?: string | null;
  /** 219: os produtos deste pedido que, somados aos outros do mesmo dia, passam da capacidade. */
  capacidade?: { id_produto: number; nome: string; dia: string; total: number; capacidade: number; pedidos: number }[];
  id_cliente?: number | null;
  /** 218: o resumo da OS (nulo = ainda sem OS). */
  os?: { id: number; situacao: "ABERTA" | "PRONTA" | "CANCELADA"; situacao_rotulo: string; produzir_em: string; linhas: number; feitas: number } | null;
  liberado_motivo?: string | null;
  recebido_fica?: number;
  /** 🔑 220: o crédito do cliente (de pedido cancelado) — o saldo de agora pelo telefone, o que este pedido usou e
   * o que ele gerou ao ser cancelado. */
  credito_cliente?: number;
  credito_usado?: number;
  credito_gerado?: number;
  historico: { acao: string; de: string | null; para: string | null; detalhe: Record<string, unknown> | null; criado_em: string; quem: string | null }[];
};

export type ItemDoCatalogo = { id_item: number; id_produto: number; nome: string; preco: number };

export type Chamado = { id: number; tipo: "GARCOM" | "CONTA"; criado_em: string; mesa: string; salao: string };

export type Painel = {
  novos: PedidoResumo[];
  sem_pdv: PedidoResumo[];
  confirmados: PedidoResumo[];
  /** Os pedidos da MESA em aberto (Cardápio Vivo, 115). */
  mesas: PedidoResumo[];
  chamados: Chamado[];
  agora: string;
};

export const ROTULO: Record<Situacao, string> = {
  NOVO: "novo", CONFIRMADO: "confirmado", ENTREGUE: "entregue", RECUSADO: "recusado",
  CANCELADO: "cancelado",
};
export const COR: Record<Situacao, "erva" | "alerta" | "neutro"> = {
  NOVO: "alerta", CONFIRMADO: "erva", ENTREGUE: "neutro", RECUSADO: "neutro", CANCELADO: "neutro",
};

export const obterConfig = (idCatalogo: number) =>
  api.get<ConfigPedidos>(`/pedidos/config/${idCatalogo}`);
export const salvarConfig = (idCatalogo: number, c: ConfigPedidos) =>
  api.put<ConfigPedidos & { message: string }>(`/pedidos/config/${idCatalogo}`, c);

export const listar = (parametros: Record<string, string>, filtros: {
  situacao: string; dia: string; busca: string; lojas?: string;
}) => {
  const q = new URLSearchParams(parametros);
  // 🔑 (09/12/2026) "" = a loja do seletor; "todas" = a rede; ou o id de outra loja.
  if (filtros.lojas) q.set("lojas", filtros.lojas);
  q.set("situacao", filtros.situacao || "abertos");
  if (filtros.dia) q.set("dia", filtros.dia);
  if (filtros.busca) q.set("busca", filtros.busca);
  return api.listar<PedidoResumo>(`/pedidos?${q}`);
};

export const painel = () => api.get<Painel>("/pedidos/painel");
export const obter = (id: number) => api.get<PedidoCompleto>(`/pedidos/${id}`);
export const catalogoParaTroca = (id: number) => api.get<ItemDoCatalogo[]>(`/pedidos/${id}/catalogo`);

type Resposta = PedidoCompleto & { message: string };
export const confirmar = (id: number, itens?: {
  id_produto?: number | null; id_item_catalogo?: number | null; quantidade: number; observacao?: string | null;
}[]) => api.post<Resposta>(`/pedidos/${id}/confirmar`, itens ? { itens } : {});
export const recusar = (id: number, motivo: string) => api.post<Resposta>(`/pedidos/${id}/recusar`, { motivo });
export const cancelar = (id: number, motivo: string) => api.post<Resposta>(`/pedidos/${id}/cancelar`, { motivo });
export const lancadoNoPdv = (id: number, cupom: string) =>
  api.post<Resposta>(`/pedidos/${id}/lancado-pdv`, { cupom: cupom || null });
export const pago = (id: number, como: string) => api.post<Resposta>(`/pedidos/${id}/pago`, { como });
/** 217: com saldo em aberto, a `forma` recebe e entrega no mesmo gesto. */
export const entregar = (id: number, forma?: string) =>
  api.post<Resposta>(`/pedidos/${id}/entregar`, forma ? { forma } : {});
/** 217: dar baixa num título do pedido (vazio = o próximo: o sinal antes do restante). */
export const receber = (id: number, corpo: { forma: string; id_titulo?: number; data?: string; observacao?: string }) =>
  api.post<Resposta>(`/pedidos/${id}/receber`, corpo);
/** 217, decisão 7 do dono: liberar sem pagamento é só do gerente (`pedidos.liberar`). */
export const liberar = (id: number, motivo: string) => api.post<Resposta>(`/pedidos/${id}/liberar`, { motivo });
export const imprimir = (id: number) => api.abrir(`/pedidos/${id}/pdf`);
/** 188: o comprovante do Pix que o cliente anexou pelo site (foto ou PDF), numa aba nova. */
export const abrirComprovante = (id: number) => api.abrir(`/pedidos/${id}/comprovante`);

/** 215: de onde o pedido veio, em palavras. */
export const ORIGEM: Record<string, string> = {
  SITE: "Pedido pelo site", CARDAPIO: "Pedido da mesa", CASA: "Pedido digitado", ORCAMENTO: "Pedido de orçamento",
};

export const reais = (v: number) => v.toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
export const quando = (iso: string | null) =>
  iso ? new Date(iso).toLocaleString("pt-BR", { weekday: "short", day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }) : "—";
export const fone = (t: string | null) => {
  // Pedido da mesa (115) não tem telefone.
  if (!t) return "";
  const m = t.match(/^(\d{2})(\d{4,5})(\d{4})$/);
  return m ? `(${m[1]}) ${m[2]}-${m[3]}` : t;
};

/** 219: o pedido de entrega saiu da loja (quem leva é opcional); `voltou` desfaz. */
export const saiu = (id: number, entregador: string | null) =>
  api.post<PedidoCompleto & { message: string }>(`/pedidos/${id}/saiu`, { entregador });
export const voltou = (id: number) => api.post<PedidoCompleto & { message: string }>(`/pedidos/${id}/voltou`, {});

/** 🔑 220 (decisão do dono, 14/12/2026): o crédito do cliente — o que foi pago num pedido cancelado abate o próximo. */
export type MovimentoDeCredito = { tipo: "GERADO" | "USADO" | "DEVOLVIDO"; valor: number; motivo: string | null;
  quando: string; id_pedido: number | null; numero: number | null; por: string | null };
export type CreditoDoCliente = { id_unidade: number; loja: string; telefone: string; nome: string | null;
  gerado: number; usado: number; devolvido: number; saldo: number; ultimo: string; movimentos: MovimentoDeCredito[] };
export const creditos = (todos: boolean, busca: string, lojas = "") => {
  const q = new URLSearchParams({ todos: String(todos) });
  if (busca.trim()) q.set("busca", busca.trim());
  if (lojas) q.set("lojas", lojas);
  return api.get<CreditoDoCliente[]>(`/pedidos/creditos?${q}`);
};
export const creditoDoTelefone = (telefone: string) =>
  api.get<{ saldo: number }>(`/pedidos/creditos/saldo?${new URLSearchParams({ telefone })}`);
export const devolverCredito = (telefone: string, valor: number, motivo: string) =>
  api.post<{ message: string; saldo: number }>("/pedidos/creditos/devolver", { telefone, valor, motivo });
export const usarCredito = (id: number) =>
  api.post<PedidoCompleto & { message: string }>(`/pedidos/${id}/usar-credito`, {});


/** 🔑 (15/12/2026, dono) A data de entrega/retirada trocada no pedido (leva junto a OS e o vencimento na entrega). */
export const trocarData = (id: number, paraQuando: string) =>
  api.post<PedidoCompleto & { message: string }>(`/pedidos/${id}/data`, { para_quando: paraQuando });
