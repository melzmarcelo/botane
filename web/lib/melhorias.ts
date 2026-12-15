/**
 * Melhorias (15/12/2026, migração 223, pedido do dono) — camada de service.
 * Pedidos internos de ajuste, erro, melhoria e processo novo, com histórico e anexos. O conector do Claude lê e
 * escreve nos mesmos pedidos (o que ele escreve aparece marcado "pelo Claude").
 */
import { api } from "@/lib/api";

export type TipoMelhoria = "ERRO" | "AJUSTE" | "MELHORIA" | "PROCESSO";
export type Prioridade = "BAIXA" | "NORMAL" | "ALTA" | "URGENTE";
export type Situacao = "ABERTA" | "EM_ANALISE" | "FAZENDO" | "AGUARDANDO" | "NO_AR" | "CONCLUIDA" | "CANCELADA";
export type Filtro = "abertas" | "comigo" | "fechadas" | "todas";

export const TIPOS: { v: TipoMelhoria; r: string; dica: string }[] = [
  { v: "ERRO", r: "Erro", dica: "Algo que não funciona ou dá mensagem de erro" },
  { v: "AJUSTE", r: "Ajuste", dica: "Mudar algo que já existe numa tela" },
  { v: "MELHORIA", r: "Melhoria", dica: "Algo novo dentro de uma tela que existe" },
  { v: "PROCESSO", r: "Processo novo", dica: "Uma rotina que o sistema ainda não tem" },
];
export const ROTULO_TIPO: Record<TipoMelhoria, string> = Object.fromEntries(TIPOS.map((t) => [t.v, t.r])) as never;

export const PRIORIDADES: { v: Prioridade; r: string }[] = [
  { v: "BAIXA", r: "Baixa" }, { v: "NORMAL", r: "Normal" }, { v: "ALTA", r: "Alta" }, { v: "URGENTE", r: "Urgente" },
];
export const ROTULO_PRIORIDADE: Record<Prioridade, string> =
  Object.fromEntries(PRIORIDADES.map((p) => [p.v, p.r])) as never;

export const SITUACOES: { v: Situacao; r: string; cor: "neutro" | "erva" | "alerta" }[] = [
  { v: "ABERTA", r: "Aberta", cor: "neutro" },
  { v: "EM_ANALISE", r: "Em análise", cor: "neutro" },
  { v: "FAZENDO", r: "Fazendo", cor: "erva" },
  { v: "AGUARDANDO", r: "Aguardando você", cor: "alerta" },
  { v: "NO_AR", r: "No ar, conferir", cor: "alerta" },
  { v: "CONCLUIDA", r: "Concluída", cor: "erva" },
  { v: "CANCELADA", r: "Cancelada", cor: "neutro" },
];
export const SITUACAO: Record<Situacao, { r: string; cor: "neutro" | "erva" | "alerta" }> =
  Object.fromEntries(SITUACOES.map((s) => [s.v, { r: s.r, cor: s.cor }])) as never;

export type MelhoriaResumo = {
  id: number; tipo: TipoMelhoria; titulo: string; tela: string | null; tela_nome: string | null;
  prioridade: Prioridade; situacao: Situacao; versao: string | null; criado_em: string; atualizada_em: string;
  criado_por_nome: string | null; loja: string | null; comentarios: number; anexos: number;
};
export type Contagem = Record<Filtro, number>;
export type Evento = {
  id: number; texto: string | null; de_situacao: Situacao | null; para_situacao: Situacao | null;
  pelo_conector: boolean; criado_em: string; criado_por_nome: string | null;
};
export type AnexoMelhoria = {
  id: number; id_evento: number | null; nome_original: string | null; tipo: string; bytes: number;
  criado_em: string; criado_por: number | null; criado_por_nome: string | null;
};
export type Melhoria = MelhoriaResumo & {
  descricao: string; criado_por: number | null; concluida_em: string | null; eventos: Evento[]; anexos: AnexoMelhoria[];
};

export function listarMelhorias(filtro: Filtro, busca: string, tipo: string) {
  const q = new URLSearchParams({ filtro });
  if (busca.trim()) q.set("busca", busca.trim());
  if (tipo) q.set("tipo", tipo);
  return api.get<{ itens: MelhoriaResumo[]; contagem: Contagem }>(`/melhorias?${q}`);
}

export const verMelhoria = (id: number) => api.get<Melhoria>(`/melhorias/${id}`);

export const abrirMelhoria = (dados: {
  tipo: TipoMelhoria; titulo: string; descricao: string; tela: string | null; tela_nome: string | null;
  prioridade: Prioridade;
}) => api.post<{ id: number; message: string }>("/melhorias", dados);

export const comentarMelhoria = (id: number, texto: string) =>
  api.post<{ id: number; message: string }>(`/melhorias/${id}/comentarios`, { texto });

export const mudarMelhoria = (id: number, dados: {
  situacao?: Situacao; prioridade?: Prioridade; versao?: string; texto?: string;
}) => api.post<{ message: string }>(`/melhorias/${id}/situacao`, dados);

/** Envia os arquivos um a um (foto reduzida pelo `api.upload`). Devolve as falhas. */
export async function anexarNaMelhoria(id: number, arquivos: File[], idEvento?: number): Promise<string[]> {
  const falhas: string[] = [];
  for (const a of arquivos) {
    const fd = new FormData();
    fd.append("arquivo", a, a.name);
    if (idEvento) fd.append("id_evento", String(idEvento));
    try { await api.upload(`/melhorias/${id}/anexos`, fd); }
    catch (e) { falhas.push(`${a.name}: ${e instanceof Error ? e.message : e}`); }
  }
  return falhas;
}

export const abrirAnexoMelhoria = (id: number) => api.imagem(`/melhorias/anexo/${id}`);
export const excluirAnexoMelhoria = (id: number) => api.delete<{ message: string }>(`/melhorias/anexo/${id}`);

export const quando = (iso: string) =>
  new Date(iso).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
