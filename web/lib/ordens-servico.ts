/**
 * Ordens de serviço dos pedidos — camada de service (218, etapa 3 do estudo de pedidos, 14/12/2026).
 *
 * 🔑 Decisões do dono (`docs/pedidos-os-estudo.md`): nasce com o pagamento (já no sinal), UMA por pedido com blocos
 * por setor, só checklist (não lança produção no estoque) e a impressão sai SEM valores. Regra em
 * `api/services/ordens_servico.py`.
 */
import { api } from "@/lib/api";

export type SituacaoOs = "ABERTA" | "PRONTA" | "CANCELADA";

export type LinhaOs = {
  id: number;
  tipo: "ITEM" | "SEPARACAO";
  id_produto: number | null;
  nome: string;
  quantidade: number | null;
  observacao: string | null;
  id_setor: number | null;
  setor: string | null;
  feito_em: string | null;
  feito_por_nome: string | null;
};

export type OrdemServico = {
  id: number;
  id_unidade: number;
  id_pedido: number;
  loja: string;
  numero: number;
  situacao: SituacaoOs;
  situacao_rotulo: string;
  produzir_em: string;
  observacao: string | null;
  cliente: string;
  telefone: string | null;
  modo: "RETIRADA" | "ENTREGA" | "MESA";
  endereco: string | null;
  para_quando: string;
  pedido_observacao: string | null;
  pronta_em: string | null;
  pronta_por_nome: string | null;
  linhas: number;
  feitas: number;
  /** 🔑 Decisão 11: a SITUAÇÃO do pagamento, sem valor ("restante na entrega · sinal já pago"). */
  pagamento: { titulo: string; detalhe: string; receber: boolean };
  itens: LinhaOs[];
};

export type ResumoOs = { id: number; situacao: SituacaoOs; situacao_rotulo: string; produzir_em: string; linhas: number; feitas: number };

export type GrupoProduto = {
  chave: string;
  id_produto: number | null;
  nome: string;
  setor: string;
  total: number;
  pendente: number;
  linhas: { id: number; id_os: number; numero: number; cliente: string; quantidade: number; observacao: string | null;
            produzir_em: string; para_quando: string; feito: boolean }[];
  /** 219: a capacidade por dia (nula = sem limite; ausente quando a vista é de várias lojas) e os dias que passam. */
  capacidade?: number | null;
  excessos?: { dia: string; total: number }[];
};

export type FiltroOs = { de?: string; ate?: string; situacao?: string; busca?: string; lojas?: string };

const q = (f: Record<string, string | undefined>) => {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(f)) if (v) p.set(k, v);
  const s = p.toString();
  return s ? `?${s}` : "";
};

export const listarOs = (f: FiltroOs) => api.get<OrdemServico[]>(`/ordens-servico${q(f)}`);
export const porProduto = (f: FiltroOs) =>
  api.get<GrupoProduto[]>(`/ordens-servico/por-produto${q({ de: f.de, ate: f.ate, lojas: f.lojas })}`);
export const obterOs = (id: number) => api.get<OrdemServico>(`/ordens-servico/${id}`);
export const marcarOs = (ids: number[], feito: boolean) =>
  api.post<{ message: string }>("/ordens-servico/marcar", { ids, feito });
export const alterarOs = (id: number, produzir_em: string, observacao: string | null) =>
  api.put<OrdemServico & { message: string }>(`/ordens-servico/${id}`, { produzir_em, observacao });
/** A folha para a bancada (aba nova, para imprimir). Com `idSetor`, só a parte daquele setor. */
export const imprimirOs = (id: number, idSetor?: number | null) =>
  api.abrir(`/ordens-servico/${id}/pdf${idSetor ? `?id_setor=${idSetor}` : ""}`);
export const gerarOs = (idPedido: number) =>
  api.post<OrdemServico & { message: string }>(`/pedidos/${idPedido}/os`, {});

/** As linhas de ITEM agrupadas por setor, na ordem em que chegam (a do servidor). */
export function porSetor(itens: LinhaOs[]): { setor: string; id_setor: number | null; linhas: LinhaOs[] }[] {
  const m = new Map<string, { setor: string; id_setor: number | null; linhas: LinhaOs[] }>();
  for (const i of itens) {
    if (i.tipo !== "ITEM") continue;
    const k = i.setor ?? "Outros";
    if (!m.has(k)) m.set(k, { setor: k, id_setor: i.id_setor, linhas: [] });
    m.get(k)!.linhas.push(i);
  }
  return [...m.values()];
}

export const qtd = (n: number | null) =>
  n == null ? "" : n.toLocaleString("pt-BR", { maximumFractionDigits: 3 });

/** 219: quanto a casa dá conta por dia, para os pedidos. `null` tira o limite. */
export const definirCapacidade = (idProduto: number, quantidade: number | null) =>
  api.put<{ message: string }>("/ordens-servico/capacidade", { id_produto: idProduto, quantidade });
