/**
 * As métricas do app — o site do cliente (192, pedido do dono de 06/12/2026) — camada de service.
 * Ver `api/services/app_metricas.py`.
 */
import { api } from "@/lib/api";

export type Resumo = {
  visitas: number; visitantes: number; novos: number; recorrentes: number;
  via_qr: number; via_qr_pct: number; telas_por_visita: number; tempo_mediano_s: number;
  abriram_cardapio: number; abriram_cardapio_pct: number;
  reservas: number; pedidos: number; vales: number; checkins: number; cadastros: number;
  conversao_pct: number; instalado: number;
};

export type Origem = {
  origem: string; nome: string; grupo: string; visitas: number; pct: number; visitantes: number;
  abriram_cardapio: number; reservas: number; pedidos: number; conversao_pct: number;
  dominios: { dominio: string; visitas: number }[];
};

export type CatalogoMedido = {
  id_catalogo: number; nome: string; tipo: string; aberturas: number; visitas: number; visitantes: number;
  pct_das_visitas: number; via_qr: number; via_qr_pct: number; leituras_do_qr: number;
  por_origem: { origem: string; nome: string; visitas: number }[];
  secoes: { nome: string; vezes: number }[];
  pratos: { nome: string; vezes: number }[];
  pedidos: number;
};

export type Contagem = { chave: string; visitas: number; pct: number };

export type MetricasDoApp = {
  inicio: string; fim: string; desde: string | null;
  resumo: Resumo; anterior: Resumo;
  por_grupo: { grupo: string; nome: string; visitas: number; pct: number }[];
  origens: Origem[];
  catalogos: CatalogoMedido[];
  telas: { tela: string; nome: string; vezes: number; visitas: number; pct: number }[];
  cliques: { clique: string; nome: string; vezes: number; visitas: number; pct: number }[];
  pratos: { alvo: string; id_catalogo: number | null; catalogo: string | null; vezes: number; visitas: number }[];
  funil: { passo: string; nome: string; visitas: number; pct: number }[];
  por_dia: { data: string; visitas: number; via_qr: number; visitantes: number }[];
  por_hora: { hora: number; visitas: number }[];
  por_dia_semana: { dia: number; nome: string; visitas: number }[];
  dispositivos: Contagem[]; sistemas: Contagem[]; idiomas: Contagem[];
  confirmado: { reservas_site: number; pedidos_site: number; pedidos_total: number };
  cardapio_vivo: {
    sessoes: number; mesa: number;
    mesas: { mesa: string; salao: string | null; sessoes: number }[];
    catalogos: { id_catalogo: number; nome: string; sessoes: number; mesa: number }[];
  };
  links: { origem: string; nome: string; onde: string; link: string }[];
  /** 🔑 (09/12/2026) As lojas somadas e, com mais de uma, cada loja lado a lado. */
  lojas: number[];
  por_loja: {
    id_unidade: number; loja: string; visitas: number; visitantes: number; novos: number; via_qr_pct: number;
    abriram_cardapio_pct: number; reservas: number; pedidos: number; vales: number; conversao_pct: number;
    pct_das_visitas: number;
  }[];
};

/** `lojas`: "" = a loja do seletor; "todas" = a rede; ou o id de outra loja (`seguranca.lojas_da_consulta`). */
export const verMetricasDoApp = (inicio: string, fim: string, lojas = "") =>
  api.get<MetricasDoApp>(`/reservas/app/metricas?inicio=${inicio}&fim=${fim}${lojas ? `&lojas=${encodeURIComponent(lojas)}` : ""}`);
