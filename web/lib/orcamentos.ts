/**
 * Orçamentos e o pedido digitado pela casa — camada de service (215, pedido do dono de 14/12/2026).
 *
 * Regra em `api/services/orcamentos.py` e `api/services/pedidos_casa.py`; decisões em `docs/pedidos-os-estudo.md`.
 */
import { api } from "@/lib/api";
import type { PedidoCompleto } from "@/lib/pedidos";

export type Condicao = "TUDO_NO_PEDIDO" | "SINAL" | "NA_ENTREGA" | "FATURADO";
export type Meio = "PIX" | "CARTAO" | "DINHEIRO" | "TRANSFERENCIA" | "LINK" | "BOLETO" | "OUTRO";
export type Canal = "WHATSAPP" | "TELEFONE" | "EMAIL" | "BALCAO" | "OUTRO";
export type SituacaoOrc = "RASCUNHO" | "ENVIADO" | "AJUSTE" | "APROVADO" | "RECUSADO" | "VENCIDO";

export const CONDICOES: { v: Condicao; r: string; dica: string }[] = [
  { v: "TUDO_NO_PEDIDO", r: "Tudo no pedido", dica: "paga tudo para confirmar" },
  { v: "SINAL", r: "Sinal + restante", dica: "um valor agora, o resto na entrega" },
  { v: "NA_ENTREGA", r: "Tudo na entrega", dica: "paga ao receber ou retirar" },
  { v: "FATURADO", r: "Faturado", dica: "empresa: paga no vencimento, depois de receber" },
];
export const MEIOS: { v: Meio; r: string }[] = [
  { v: "PIX", r: "Pix" }, { v: "CARTAO", r: "Cartão" }, { v: "DINHEIRO", r: "Dinheiro" },
  { v: "TRANSFERENCIA", r: "Transferência" }, { v: "LINK", r: "Link de pagamento" }, { v: "BOLETO", r: "Boleto" },
  // 222 (15/12/2026, dono): "Outro", com uma descrição opcional.
  { v: "OUTRO", r: "Outro" },
];
export const CANAIS: { v: Canal; r: string }[] = [
  { v: "WHATSAPP", r: "WhatsApp" }, { v: "TELEFONE", r: "Telefone" }, { v: "EMAIL", r: "E-mail" },
  { v: "BALCAO", r: "Balcão" }, { v: "OUTRO", r: "Outro" },
];
export const COR_ORC: Record<SituacaoOrc, "erva" | "alerta" | "neutro"> = {
  RASCUNHO: "neutro", ENVIADO: "alerta", AJUSTE: "alerta", APROVADO: "erva", RECUSADO: "neutro", VENCIDO: "neutro",
};

export type ProdutoParaEscolher = { id: number; codigo: string | null; nome: string; tipo: string; preco: number | null; setor: string | null };

/** O item como a tela o edita. Sem `id_produto` = item LIVRE (nome e preço digitados). */
export type ItemEditado = {
  id_produto: number | null;
  nome: string;
  quantidade: number;
  /** null = o preço vigente da loja (do servidor). */
  preco_unitario: number | null;
  /** O preço do cadastro, só para a tela mostrar e somar a prévia. */
  preco_cadastro?: number | null;
  observacao: string;
};

export type Valores = {
  itens: ItemEditado[];
  taxa_entrega: number;
  desconto: number;
  /** 221: a montagem do espaço e a caixinha do desconto por quantidade. */
  taxa_montagem: number;
  aplicar_desconto_quantidade: boolean;
  condicao_pagamento: Condicao;
  sinal_valor: number | null;
  meio_pagamento: Meio | null;
  /** 222: a descrição do "Outro" (opcional). */
  meio_pagamento_descricao?: string | null;
  faturado_vencimento: string | null;
  observacao: string;
};

export type Cliente = {
  id_cliente?: number | null;
  nome: string;
  telefone: string;
  canal: Canal;
  modo: "RETIRADA" | "ENTREGA";
  endereco: string;
};

export type ItemGravado = {
  id_produto: number | null; nome: string; quantidade: number; preco_unitario: number; total: number;
  observacao: string | null; livre: boolean;
};

export type Versao = {
  versao: number; nota: string | null; subtotal: number; taxa_entrega: number; desconto: number; total: number;
  taxa_montagem: number; desconto_quantidade: number; aplicar_desconto_quantidade: boolean;
  condicao_pagamento: Condicao; condicao_rotulo: string; sinal_valor: number | null; meio_pagamento: Meio | null;
  meio_pagamento_descricao?: string | null;
  faturado_vencimento: string | null; validade: string | null; observacao: string | null;
  enviada_em: string | null; criado_em: string; itens: ItemGravado[];
};

export type Orcamento = {
  id: number; numero: number; id_cliente: number | null; nome: string; telefone: string | null;
  ocasiao: string | null; canal: Canal; canal_rotulo: string; modo: "RETIRADA" | "ENTREGA"; endereco: string | null;
  para_quando: string | null; situacao: SituacaoOrc; situacao_rotulo: string; motivo: string | null;
  versao_atual: number; atual: Versao; versoes: Versao[];
  historico: { acao: string; versao: number | null; detalhe: string | null; criado_em: string; quem: string | null }[];
  pedido: { id: number; numero: number; situacao: string } | null;
  aprovado_em: string | null; criado_em: string; pode_editar: boolean; edicao_cria_versao: boolean;
};

export type OrcamentoResumo = {
  id: number; numero: number; nome: string; telefone: string | null; ocasiao: string | null; canal: Canal;
  canal_rotulo: string; modo: string; para_quando: string | null; situacao: SituacaoOrc; situacao_rotulo: string;
  versao_atual: number; id_pedido: number | null; pedido_numero: number | null; total: number;
  validade: string | null; enviada_em: string | null; atualizado_em: string; sem_resposta_dias: number | null;
};

/** O que vai para a API: o item com preço do cadastro sem mudança manda `null` (o servidor resolve). */
export function corpoDosValores(v: Valores) {
  return {
    itens: v.itens.map((i) => ({
      id_produto: i.id_produto, nome: i.nome || null, quantidade: i.quantidade,
      preco_unitario: i.preco_unitario, observacao: i.observacao || null,
    })),
    taxa_entrega: v.taxa_entrega || 0,
    desconto: v.desconto || 0,
    taxa_montagem: v.taxa_montagem || 0,
    aplicar_desconto_quantidade: v.aplicar_desconto_quantidade,
    condicao_pagamento: v.condicao_pagamento,
    sinal_valor: v.condicao_pagamento === "SINAL" ? v.sinal_valor : null,
    meio_pagamento: v.meio_pagamento,
    meio_pagamento_descricao: v.meio_pagamento === "OUTRO" ? (v.meio_pagamento_descricao?.trim() || null) : null,
    faturado_vencimento: v.condicao_pagamento === "FATURADO" ? v.faturado_vencimento : null,
    observacao: v.observacao || null,
  };
}

export const precoDoItem = (i: ItemEditado) => i.preco_unitario ?? i.preco_cadastro ?? 0;
export const subtotalDe = (itens: ItemEditado[]) =>
  Math.round(itens.reduce((s, i) => s + i.quantidade * precoDoItem(i) * 100, 0)) / 100;

export const produtos = (busca: string) =>
  api.get<ProdutoParaEscolher[]>(`/orcamentos/produtos?busca=${encodeURIComponent(busca)}`);

export const listar = (parametros: Record<string, string>, f: { situacao: string; busca: string }) => {
  const q = new URLSearchParams(parametros);
  q.set("situacao", f.situacao || "abertos");
  if (f.busca) q.set("busca", f.busca);
  return api.listar<OrcamentoResumo>(`/orcamentos?${q}`);
};
export const obter = (id: number) => api.get<Orcamento>(`/orcamentos/${id}`);

type Cabecalho = Cliente & { ocasiao: string; para_quando: string | null };
type VersaoEditada = Valores & { validade: string | null; nota: string };
const corpoDaVersao = (v: VersaoEditada) => ({ ...corpoDosValores(v), validade: v.validade || null, nota: v.nota || null });
const corpoDoCabecalho = (c: Cabecalho) => ({
  id_cliente: c.id_cliente ?? null, nome: c.nome, telefone: c.telefone || null, canal: c.canal, modo: c.modo,
  endereco: c.modo === "ENTREGA" ? c.endereco || null : null, ocasiao: c.ocasiao || null,
  para_quando: c.para_quando || null,
});

export const criar = (chave: string, c: Cabecalho, v: VersaoEditada) =>
  api.post<Orcamento>("/orcamentos", { chave, ...corpoDoCabecalho(c), versao: corpoDaVersao(v) });
export const alterar = (id: number, c: Cabecalho, v: VersaoEditada) =>
  api.put<Orcamento>(`/orcamentos/${id}`, { ...corpoDoCabecalho(c), versao: corpoDaVersao(v) });
export const marcarEnviado = (id: number) => api.post<Orcamento>(`/orcamentos/${id}/enviado`);
/** 217: `recebido` = o sinal (ou o tudo-no-pedido) já foi pago — o título nasce baixado nessa forma. */
/** 🔑 (15/12/2026, dono) A data de entrega vai junto (vista e trocável na aprovação; nunca vazia). */
export const aprovar = (id: number, observacao: string, recebido: { forma: string } | null, paraQuando: string) =>
  api.post<Orcamento>(`/orcamentos/${id}/aprovar`, {
    observacao: observacao || null, recebido_agora: !!recebido, forma: recebido?.forma ?? null, para_quando: paraQuando,
  });
export const recusar = (id: number, motivo: string) => api.post<Orcamento>(`/orcamentos/${id}/recusar`, { motivo });
export const reabrir = (id: number) => api.post<Orcamento>(`/orcamentos/${id}/reabrir`);
/** O PDF da proposta como ARQUIVO com nome (no celular, pela folha de compartilhar — para mandar no WhatsApp). */
export const pdf = (id: number, versao?: number) =>
  api.baixar(`/orcamentos/${id}/pdf${versao ? `?versao=${versao}` : ""}`, { compartilhar: true });

/** 🔑 O pedido digitado na tela (nasce CONFIRMADO). */
export const digitarPedido = (chave: string, c: Cliente & { para_quando: string }, v: Valores,
                              recebidoAgora = false) =>
  api.post<PedidoCompleto & { message: string }>("/pedidos", {
    chave, ...corpoDoCabecalho({ ...c, ocasiao: "" }), para_quando: c.para_quando, ...corpoDosValores(v),
    // 🔑 217: o sinal (ou o tudo-no-pedido) já foi recebido — o título do contas a receber nasce baixado.
    recebido_agora: recebidoAgora,
  });

export const novaChave = () =>
  (typeof crypto !== "undefined" && "randomUUID" in crypto ? crypto.randomUUID() : `${Date.now()}-${Math.random()}`);

/** 221: os totais calculados pelo servidor (o mesmo cálculo de quem grava). */
export type PreviaTotais = {
  subtotal: number; taxa_entrega: number; taxa_montagem: number; desconto_quantidade: number; desconto: number;
  total: number;
  desconto_quantidade_itens: { nome: string; quantidade: number; com_desconto: number; valor: number }[];
  regra: { ativo: boolean; a_partir_de: number; percentual: number };
};
export const previaTotais = (v: Valores, entrega: boolean) => {
  const c = corpoDosValores(v);
  return api.post<PreviaTotais>("/orcamentos/previa-totais", {
    itens: c.itens, taxa_entrega: entrega ? c.taxa_entrega : 0, taxa_montagem: c.taxa_montagem,
    desconto: c.desconto, aplicar_desconto_quantidade: c.aplicar_desconto_quantidade,
  });
};

/** 221: o desconto por quantidade da loja. */
export type RegraDesconto = { ativo: boolean; a_partir_de: number; percentual: number; categorias_excluidas: number[] };
export const regraDesconto = () => api.get<RegraDesconto>("/orcamentos/regra-desconto");
export const salvarRegraDesconto = (r: RegraDesconto) => api.put<RegraDesconto>("/orcamentos/regra-desconto", r);

/** 🔑 (15/12/2026, dono) O campo Cliente: nome livre OU um cliente da base, escolhido na lista que aparece ao digitar. */
export type ClienteDaBase = { id: number; nome: string; telefone: string; cidade: string | null; loja: string };
export const buscarClientes = (busca: string) =>
  api.get<ClienteDaBase[]>(`/orcamentos/clientes?busca=${encodeURIComponent(busca)}`);

/** 🔑 (15/12/2026, dono) Os itens POR LISTA no orçamento e no pedido digitado (a mesma leitura da ordem de compra). */
export const interpretarListaVenda = (texto: string) =>
  api.post<import("@/lib/ordens-compra").LeituraDaLista>("/orcamentos/interpretar", { texto });
export const aprenderNaVenda = (apelidos: { termo: string; id_produto: number }[]) =>
  api.post<{ aprendidos: number }>("/orcamentos/apelidos", apelidos);
export const produtoDaLista = (id: number) =>
  api.get<{ id: number; nome: string; preco: number | null; um: string }>(`/orcamentos/produto/${id}`);
/** O exemplo da observação do item — o mesmo no "Um item por vez" e na lista. */
export const EXEMPLO_OBSERVACAO_ITEM = "Ex.: sem lactose, embalar para presente, vela de 60 anos…";
