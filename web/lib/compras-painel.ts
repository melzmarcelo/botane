/**
 * Painel de compras — camada de service (10/12/2026). Começa pelas variações de preço de compra.
 *
 * 🔑 O "antes" é a última compra ANTERIOR ao período (ou a primeira dele, sem anterior) e o "último" é a última do
 * período — por isso aparece também o que se compra uma vez por mês. A conta: `api/services/compras_painel.py`.
 */
import { api } from "@/lib/api";

export type Agrupar = "produto" | "fornecedor" | "categoria";
export type Sentido = "todos" | "subiram" | "cairam";
export type Ordem = "impacto" | "alta" | "queda" | "variacao" | "valor" | "nome";

export type LinhaProduto = {
  id_produto: number;
  codigo: string | null;
  produto: string;
  um: string;
  categoria: string;
  fornecedores: string[];
  compras: number;
  quantidade: number;
  valor: number;
  antes: number | null;
  data_antes: string | null;
  /** Sem compra antes do período, a base é a primeira compra DENTRO dele. */
  antes_no_periodo: boolean;
  ultimo: number;
  data_ultimo: string;
  fornecedor_ultimo: string;
  menor: number;
  maior: number;
  variacao_pct: number | null;
  impacto: number;
};

export type LinhaGrupo = {
  chave: string;
  nome: string;
  produtos: number;
  compras: number;
  valor: number;
  comparaveis: number;
  subiram: number;
  cairam: number;
  impacto: number;
  variacao_pct: number | null;
};

export type PainelCompras = {
  inicio: string;
  fim: string;
  todas_as_datas: boolean;
  agrupar: Agrupar;
  totais: {
    notas: number; valor: number; produtos: number; comparaveis: number; subiram: number; cairam: number;
    impacto: number; impacto_alta: number; impacto_queda: number; variacao_pct: number | null;
  };
  total_linhas: number;
  linhas: (LinhaProduto | LinhaGrupo)[];
  categorias: { id: number; nome: string }[];
  fornecedores: { chave: string; nome: string }[];
};

export type CompraDoProduto = {
  data: string; id_nota: number; numero: string | null; fornecedor: string;
  quantidade: number; preco: number; variacao_pct: number | null; antes_do_periodo: boolean;
};

export type FiltroPainel = {
  inicio?: string; fim?: string; agrupar: Agrupar; categoria?: string; fornecedor?: string; busca?: string;
  sentido: Sentido; ordem: Ordem;
};

function consulta(f: Record<string, string | undefined>) {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(f)) if (v) q.set(k, v);
  const s = q.toString();
  return s ? `?${s}` : "";
}

export const pedirPainelCompras = (f: FiltroPainel) =>
  api.get<PainelCompras>(`/compras-painel/precos${consulta({ ...f, busca: f.busca?.trim() })}`);

export const pedirComprasDoProduto = (id: number, f: { inicio?: string; fim?: string; fornecedor?: string }) =>
  api.get<CompraDoProduto[]>(`/compras-painel/precos/${id}${consulta(f)}`);
