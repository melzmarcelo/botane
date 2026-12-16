/**
 * Vendas ▸ Análise por produto (1.4.02, 16/12/2026, pedido do dono): cada produto entre dois períodos, produto ×
 * meses/semanas, a curva ABC das vendas e a evolução de um produto. Contas em `api/services/analise_produtos.py`.
 */
import { api } from "@/lib/api";

export type CompararCom = "anterior" | "ano" | "livre";

export type Lado = {
  quantidade: number; receita: number; cupons: number; preco_medio: number | null;
  participacao_pct: number | null; posicao: number | null;
};
export type Situacao = "novo" | "parou" | "subiu" | "caiu" | "igual";
export type LinhaComparada = {
  id_produto: number | null; codigo_pdv: string | null; codigo: string | null; produto: string;
  categoria: string | null; setor: string | null;
  a: Lado; b: Lado;
  var_receita_pct: number | null; var_quantidade_pct: number | null;
  dif_receita: number; dif_quantidade: number; dif_posicao: number | null;
  classe: "A" | "B" | "C" | null; situacao: Situacao;
};
export type Periodo = { inicio: string; fim: string; bruta: number; cupons: number; dias: number; receita: number;
                        produtos: number };
export type Comparacao = {
  lojas: number[]; recorte: boolean;
  a: Periodo; b: Periodo & { rotulo: string };
  var_bruta_pct: number | null;
  classes: { classe: "A" | "B" | "C"; produtos: number; receita: number; participacao_pct: number | null }[];
  novos: number; parados: number;
  produtos: LinhaComparada[];
};

export type Grade = {
  agrupar: "mes" | "semana"; medida: "receita" | "quantidade"; fim: string; parcial: boolean;
  /** (1.4.03) Média e tendência só com os períodos inteiros desde a primeira venda da loja. */
  primeira_venda: string | null; periodos_na_conta: number;
  periodos: { inicio: string; fim: string }[]; totais: number[]; total_geral: number; produtos_total: number;
  produtos: {
    id_produto: number | null; codigo_pdv: string | null; codigo: string | null; produto: string;
    categoria: string | null; setor: string | null;
    valores: number[]; total: number; media: number; tendencia_pct: number | null; periodos_com_venda: number;
  }[];
};

export type Ponto = { quantidade: number; receita: number; cupons: number; preco_medio: number | null };
export type EvolucaoProduto = {
  id_produto: number | null; codigo_pdv: string | null; codigo: string | null; produto: string;
  categoria: string | null; setor: string | null; fim: string; parcial: boolean;
  meses: { mes: string; atual: Ponto; ano_anterior: Ponto; var_receita_pct: number | null }[];
  semanas: (Ponto & { inicio: string })[];
  doze_meses: { receita: number; receita_ano_anterior: number; var_receita_pct: number | null; quantidade: number;
                participacao_pct: number | null };
};

export type QualProduto = { id_produto: number | null; codigo_pdv: string | null; produto: string };

type Filtro = { categoria?: string; setor?: string; lojas?: string };

function base(f: Filtro) {
  const q = new URLSearchParams();
  if (f.categoria) q.append("categorias", f.categoria);
  if (f.setor) q.append("setores", f.setor);
  if (f.lojas) q.set("lojas", f.lojas);
  return q;
}

export function pedirComparacao(f: Filtro & { inicio?: string; fim?: string; comparar: CompararCom;
                                              bInicio?: string; bFim?: string }) {
  const q = base(f);
  if (f.inicio) q.set("inicio", f.inicio);
  if (f.fim) q.set("fim", f.fim);
  q.set("comparar_com", f.comparar);
  if (f.comparar === "livre") {
    if (f.bInicio) q.set("b_inicio", f.bInicio);
    if (f.bFim) q.set("b_fim", f.bFim);
  }
  return api.get<Comparacao>(`/vendas/analise-produtos/comparar?${q}`);
}

export function pedirGrade(f: Filtro & { fim?: string; agrupar: "mes" | "semana"; periodos: number;
                                         medida: "receita" | "quantidade"; limite: number }) {
  const q = base(f);
  if (f.fim) q.set("fim", f.fim);
  q.set("agrupar", f.agrupar);
  q.set("periodos", String(f.periodos));
  q.set("medida", f.medida);
  q.set("limite", String(f.limite));
  return api.get<Grade>(`/vendas/analise-produtos/grade?${q}`);
}

export function pedirEvolucao(p: QualProduto, fim: string | undefined, lojas: string) {
  const q = new URLSearchParams();
  if (p.id_produto) q.set("id_produto", String(p.id_produto));
  else if (p.codigo_pdv) q.set("codigo_pdv", p.codigo_pdv);
  if (fim) q.set("fim", fim);
  if (lojas) q.set("lojas", lojas);
  return api.get<EvolucaoProduto>(`/vendas/analise-produtos/produto?${q}`);
}
