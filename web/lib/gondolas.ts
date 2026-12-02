/**
 * Gôndolas (176): os locais de exposição, o planograma, a reposição do dia e o fim do dia.
 *
 * 🔑 Camada de service (regra da casa). A regra mora em `api/services/gondolas.py`.
 */
import { api } from "@/lib/api";

export type Camada = "FIXO" | "SEMANA" | "PERIODO";
export type AcaoFim = "FICA" | "VOLTA" | "SAI";

export type LocalGondola = {
  id: number; nome: string; exposicao: boolean; id_local_abastece: number | null; abastece: string | null;
  prioridade_gondola: number; itens: number;
};

export type ItemPlanograma = {
  id: number; id_local: number; id_produto: number; produto: string; codigo: string | null; um_estoque: string | null;
  tipo: Camada; dias: number[] | null; data_de: string | null; data_ate: string | null;
  quantidade_alvo: number; ponto_reposicao: number | null;
};

export type DadosItem = {
  id_produto: number; tipo: Camada; dias: number[] | null; data_de: string | null; data_ate: string | null;
  quantidade_alvo: number; ponto_reposicao: number | null;
};

export type Origem = { id_local: number; nome: string; disponivel: number };

export type LinhaReposicao = {
  id_local: number; gondola: string; id_produto: number; produto: string; codigo: string | null; um: string | null;
  camada: Camada; alvo: number; ponto: number | null; na_gondola: number; repor: number; ruptura: boolean;
  origens: Origem[]; id_local_origem: number | null; origem: string | null; transferir: number; falta: number;
  acao_falta: "PRODUZIR" | "COMPRAR" | null; agendado: number;
};

export type PainelReposicao = {
  data: string; linhas: LinhaReposicao[];
  resumo: { itens: number; repor: number; transferir: number; produzir: number; comprar: number; ruptura: number };
};

export type LinhaFimDoDia = {
  id_local: number; gondola: string; id_local_abastece: number | null; abastece: string | null; id_produto: number;
  produto: string; codigo: string | null; um: string | null; perecivel: boolean; quantidade: number;
  no_planograma_hoje: boolean; no_planograma_amanha: boolean; sugestao: AcaoFim;
};

export const DIAS: { n: number; r: string }[] = [
  { n: 1, r: "seg" }, { n: 2, r: "ter" }, { n: 3, r: "qua" }, { n: 4, r: "qui" }, { n: 5, r: "sex" },
  { n: 6, r: "sáb" }, { n: 7, r: "dom" },
];
export const ROTULO_CAMADA: Record<Camada, string> = { FIXO: "Todo dia", SEMANA: "Por dia da semana", PERIODO: "Sazonal (período)" };

export const locais = () => api.get<LocalGondola[]>("/gondolas/locais");
export const configurarLocal = (id: number, d: { exposicao: boolean; id_local_abastece: number | null; prioridade: number }) =>
  api.put<LocalGondola>(`/gondolas/locais/${id}`, d);
export const itens = (idLocal: number) => api.get<ItemPlanograma[]>(`/gondolas/${idLocal}/itens`);
export const incluirItem = (idLocal: number, d: DadosItem) => api.post<ItemPlanograma>(`/gondolas/${idLocal}/itens`, d);
export const corrigirItem = (idLocal: number, id: number, d: DadosItem) =>
  api.put<ItemPlanograma>(`/gondolas/${idLocal}/itens/${id}`, d);
export const removerItem = (idLocal: number, id: number) => api.delete<{ message: string }>(`/gondolas/${idLocal}/itens/${id}`);

export const reposicao = (data: string) => api.get<PainelReposicao>(`/gondolas/reposicao?data=${data}`);
export const lancarReposicao = (data: string, chave: string,
                                itensRepor: { id_local: number; id_produto: number; id_local_origem: number; quantidade: number }[]) =>
  api.post<{ transferencias: number; repetida: boolean; message: string }>("/gondolas/reposicao", { data, chave, itens: itensRepor });
export const agendarProducao = (data: string, itensProduzir: { id_produto: number; quantidade: number }[]) =>
  api.post<{ agendados: number; falhas: string[]; message: string }>("/gondolas/reposicao/produzir", { data, itens: itensProduzir });
export const imprimirReposicao = (data: string) => api.abrir(`/gondolas/reposicao.pdf?data=${data}`);

export const fimDoDia = (data: string) => api.get<{ data: string; linhas: LinhaFimDoDia[] }>(`/gondolas/encerramento?data=${data}`);
export const lancarFimDoDia = (data: string, chave: string,
                               itensFim: { id_local: number; id_produto: number; acao: AcaoFim; quantidade: number; id_local_destino: number | null }[]) =>
  api.post<{ message: string; repetida: boolean }>("/gondolas/encerramento", { data, chave, itens: itensFim });

/** Hoje no fuso do aparelho, AAAA-MM-DD. */
export const hojeIso = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);

// ----------------------------------------------------------------------------- etapa 2

export type ItemConferencia = {
  id_produto: number; produto: string; codigo: string | null; um: string | null; no_planograma: boolean;
  alvo: number | null;
};
export const conferencia = (idLocal: number, data: string) =>
  api.get<{ id_local: number; gondola: string; data: string; itens: ItemConferencia[] }>(`/gondolas/${idLocal}/conferencia?data=${data}`);
export const lancarConferencia = (idLocal: number, data: string, chave: string,
                                  itensConf: { id_produto: number; contado: number | null }[]) =>
  api.post<{ conferidos: number; ajustes: number; zerados: number; repetida: boolean; message: string;
             itens: { produto: string; sistema: string; contado: string; diferenca: string }[] }>(
    `/gondolas/${idLocal}/conferencia`, { data, chave, itens: itensConf });

export type Indicadores = {
  de: string; ate: string; item_dias: number; item_dias_ruptura: number; taxa: number | null;
  por_dia: { dia: string; item_dias: number; ruptura: number; taxa: number | null }[];
  produtos: { id_produto: number; produto: string; gondola: string; dias: number }[];
  vendas_sem_saldo: number;
  sobra: { itens: { produto: string; quantidade: number; valor: number; um: string | null }[]; quantidade: number; valor: number };
};
export const indicadores = (de: string, ate: string) => api.get<Indicadores>(`/gondolas/indicadores?de=${de}&ate=${ate}`);
