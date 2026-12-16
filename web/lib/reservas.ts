/**
 * A agenda de reservas — o calendário do mês, o dia e a mudança de status.
 *
 * 🔑 **Camada de service, e não `api.get` solto na página** — regra da casa. A
 * tela da agenda nasceu chamando a API direto; o que entrou com a visão de
 * calendário (24/09/2026) já mora aqui, e as chamadas antigas vêm para cá à
 * medida que a tela for tocada.
 */
import { api } from "@/lib/api";

export type Reserva = {
  id: number;
  hora: string;
  sai_por_volta: string | null;
  /** 210: a opção de tempo escolhida ("Evento especial"); nula nas reservas antigas. */
  duracao?: string | null;
  /** 211: o salão que o cliente pediu no app. */
  salao_preferido?: string | null;
  /** 210: os minutos que a reserva segura a mesa (nulo = pelo horário da casa). */
  permanencia_min?: number | null;
  pessoas: number;
  status: string;
  origem: string;
  nome: string;
  telefone: string | null;
  objetivo: string | null;
  observacao_cliente: string | null;
  observacao_interna: string | null;
  mesas: string;
  /** O que o cliente respondeu ao lembrete do WhatsApp (099). */
  presenca?: "CONFIRMADA" | "CANCELOU" | null;
};

/** 90 → "1h30", 120 → "2h", 45 → "45 min". */
export function tempoLegivel(min: number | null | undefined): string | null {
  if (!min) return null;
  const h = Math.floor(min / 60), m = min % 60;
  return h ? `${h}h${m ? String(m).padStart(2, "0") : ""}` : `${m} min`;
}

export type Agenda = {
  data: string;
  reservas: Reserva[];
  esperados: number;
  ativas: number;
  aberta: boolean;
  bloqueio: string | null;
  lugares: number;
  /** A janela do dia, para a linha do tempo. Nulos com a casa fechada. */
  abre: string | null;
  fecha: string | null;
  ultima_reserva: string | null;
  passo: number;
  /** Horário próprio desta data (abre fora do padrão da semana). */
  especial: (Janela & { motivo: string | null }) | null;
  /** O período do bloqueio que cobre o dia — "fechado de 10 a 20". */
  bloqueio_de: string | null;
  bloqueio_ate: string | null;
  /** O padrão da semana para este dia, o que volta a valer sem exceção. */
  padrao: (Janela & { aberto: boolean }) | null;
};

export type Janela = { abre: string; fecha: string; ultima_reserva: string };

export type DiaDoCalendario = {
  data: string;
  /** O dia da semana está aberto na configuração. */
  aberta: boolean;
  /** Motivo do bloqueio pontual (feriado, evento), se houver. */
  bloqueio: string | null;
  /** Dia que abre fora do padrão, com o horário dele. */
  especial: { abre: string; fecha: string; motivo: string | null } | null;
  /** Só as VIVAS — cancelada não enche o dia. */
  reservas: number;
  pessoas: number;
  /** Aguardando a casa confirmar: o que a recepção ainda precisa resolver. */
  pendentes: number;
};

export type Calendario = { mes: string; dias: DiaDoCalendario[]; lugares: number };

/** Status que seguram mesa — espelha `VIVOS` no servidor. */
export const VIVOS = ["PENDENTE", "CONFIRMADA", "CHEGOU", "ENCERRADA"];

// 🔑 (09/12/2026) `lojas`: o id de OUTRA loja, para ver a agenda dela (só consulta).
export const agendaDoDia = (dia: string, lojas = "") =>
  api.get<Agenda>(`/reservas/agenda?data=${dia}${lojas ? `&lojas=${encodeURIComponent(lojas)}` : ""}`);

/** `mes` no formato AAAA-MM. */
export const calendario = (mes: string, lojas = "") =>
  api.get<Calendario>(`/reservas/calendario?mes=${mes}${lojas ? `&lojas=${encodeURIComponent(lojas)}` : ""}`);

export const mudarStatus = (id: number, status: string) =>
  api.put<{ message: string }>(`/reservas/${id}/status`, { status });

/** Um dia da semana na configuração — de onde a exceção copia o horário. */
export type DiaDaSemana = Janela & { dia_semana: number; nome: string; aberto: boolean };

export const semanaDaCasa = () =>
  api.get<{ horarios: DiaDaSemana[] }>("/reservas/configuracao").then((c) => c.horarios);

export type ModoDoDia = "PADRAO" | "ESPECIAL" | "FECHADO";

/** A exceção de uma data: volta ao padrão, abre com horário próprio ou fecha. */
export const definirDia = (
  dia: string,
  corpo: { modo: ModoDoDia; motivo?: string | null } & Partial<Janela>,
) => api.put<{ message: string; reservas_fora: number }>(`/reservas/dias/${dia}`, corpo);

/** Um cliente cadastrado pelo site (a rede inteira — o cadastro é único). */
export type Cliente = {
  id: number;
  nome: string;
  telefone: string;
  genero: string | null;
  cidade: string | null;
  nascimento: string | null;
  criado_em: string;
  /** Onde se cadastrou. */
  loja: string | null;
  /** Reservas que valeram (sem canceladas e não-comparecimentos). */
  reservas: number;
  canceladas: number;
  ultima: string | null;
  termo_aceito_em: string | null;
  termo_versao: string | null;
  /** Visitas no cartão de fidelidade atual (091) e prêmios já ganhos. */
  no_cartao: number;
  premios: number;
  /** De onde veio (no LeadsFood: Conversão, Fidelidade, Reservas…) e as etiquetas (145). */
  origem: string | null;
  etiquetas: string[];
  /** "LEADSFOOD" quando veio da importação. */
  importado_de: string | null;
  /** 🔑 195: o último acesso ao app e quantas visitas (só de quem aceitou o termo do histórico). */
  ultimo_acesso: string | null;
  acessos: number;
};

/** 🔑 07/12/2026: a ordenação e os filtros da lista (pedido do dono). Vazio = sem o filtro. */
export type FiltrosClientes = {
  ordem?: string;
  direcao?: string;
  origem?: string;
  loja?: string;
  cadastro_de?: string;
  cadastro_ate?: string;
  reservas?: string;
  fidelidade?: string;
  termo?: string;
  acesso?: string;
  aniversario?: string;
};

/** `parametros` vem de `usePaginacao` (limite, offset e o pedido de total). */
export const listarClientes = (parametros: Record<string, string>, busca: string, filtros: FiltrosClientes = {}) => {
  const q = new URLSearchParams(parametros);
  if (busca.trim()) q.set("busca", busca.trim());
  for (const [k, v] of Object.entries(filtros)) if (v) q.set(k, v);
  return api.listar<Cliente>(`/reservas/clientes?${q}`);
};

/** Uma visita ao app (uma sessão), como o histórico do cliente mostra. */
export type VisitaDoApp = {
  inicio: string;
  fim: string;
  minutos: number;
  loja: string | null;
  origem: string | null;
  origem_rotulo: string;
  referencia: string | null;
  dispositivo: string | null;
  sistema: string | null;
  instalado: boolean;
  telas: string[];
  catalogos: string[];
  pratos: string[];
  cliques: string[];
  feitos: string[];
};

/** 🔑 195: um cliente com as reservas, os pedidos e o histórico de acessos ao app. */
export type ClienteDetalhe = Omit<Cliente, "reservas" | "canceladas" | "ultima" | "no_cartao" | "premios"
  | "ultimo_acesso" | "acessos"> & {
  /** Aceitou o termo na versão que inclui o histórico de acessos. */
  termo_do_historico: boolean;
  reservas: { data: string; hora: string; pessoas: number; status: string; origem: string | null; loja: string | null }[];
  pedidos: { numero: number; situacao: string; modo: string; total: number; criado_em: string; loja: string | null }[];
  historico: {
    vinculado: boolean;
    aparelhos: number;
    desde?: string;
    resumo: { visitas: number; visitas_30d: number; ultimo: string | null } | null;
    visitas: VisitaDoApp[];
  };
};

export const verCliente = (id: number) => api.get<ClienteDetalhe>(`/reservas/clientes/${id}`);
/** 🔑 (14/12/2026, dono) Corrige a data de nascimento na ficha (AAAA-MM-DD; nula apaga). */
export const corrigirNascimento = (id: number, nascimento: string | null) =>
  api.put<{ nascimento: string | null; message: string }>(`/reservas/clientes/${id}/nascimento`, { nascimento });

// ── Plano de ação (30/10/2026) ───────────────────────────────────────────────

/** Uma pessoa a chamar de volta. A pessoa é o TELEFONE (balcão e site juntos). */
export type PessoaDoPlano = {
  telefone: string;
  nome: string | null;
  /** O cadastro do site, quando há. */
  id_cliente: number | null;
  /** Reservas que contaram como visita (sem canceladas e faltas). */
  reservas: number;
  /** Delas, quantas foram grupo grande. */
  grupos: number;
  pessoas: number;
  maior_grupo: number;
  faltas: number;
  /** Última visita (AAAA-MM-DD) e há quantos dias. */
  ultima: string;
  dias: number;
  /** Respondeu "PARAR" ao WhatsApp da casa: não se manda mensagem. */
  nao_quer_whatsapp: boolean;
};

export type CriteriosDoPlano = {
  vip_reservas: number;
  vip_dias: number;
  grupo_pessoas: number;
  grupo_reservas: number;
  grupo_dias: number;
  adormecido_max: number;
  adormecido_dias: number;
};

export type ListaDoPlano = "vips" | "organizadores" | "adormecidos";

export type PlanoDeAcao = {
  loja: string | null;
  criterios: CriteriosDoPlano;
  resumo: { total: number } & Record<ListaDoPlano, number>;
} & Record<ListaDoPlano, PessoaDoPlano[]>;

/** Critério que não vem fica no padrão do servidor. */
export const verPlanoDeAcao = (criterios: Partial<CriteriosDoPlano> = {}) => {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(criterios)) if (v) q.set(k, String(v));
  return api.get<PlanoDeAcao>(`/reservas/plano-de-acao${q.size ? `?${q}` : ""}`);
};

// ── Painel das reservas (30/10/2026) ─────────────────────────────────────────

/** Uma fatia do painel: reservas válidas, pessoas que passaram e faltas. */
export type ContaDoPainel = { reservas: number; pessoas: number; faltas: number };

export type PainelReservas = {
  de: string;
  ate: string;
  meses: number;
  grupo_pessoas: number;
  resumo: ContaDoPainel & { clientes: number; canceladas: number };
  grupos: { reservas: number; pessoas: number; maior: number; faltas: number };
  por_dia_semana: (ContaDoPainel & { dia: number; nome: string })[];
  /** Todos os meses do período, com zero onde não houve reserva. */
  por_mes: (ContaDoPainel & { mes: string; parcial: boolean; grupos: number; grupos_pessoas: number })[];
  por_objetivo: (ContaDoPainel & { objetivo: string })[];
  por_hora: (ContaDoPainel & { hora: number })[];
  /** 04/11/2026: de janeiro ao último mês FECHADO, este ano × o anterior (história inteira). */
  ano_contra_ano: {
    ano: number;
    anterior: number;
    ate_mes: number;
    meses: { mes: number; nome: string; atual: ContaMensal; anterior: ContaMensal }[];
    /** `null` quando o ano anterior não tem nada: não há base para comparar. */
    variacao: { reservas: number | null; pessoas: number | null };
  };
  /** A média de cada mês do calendário sobre os meses fechados; `null` se o mês nunca passou. */
  sazonalidade: { mes: number; nome: string; anos: number; reservas: number | null; pessoas: number | null }[];
  /** 🔑 (09/12/2026) As lojas somadas e, com mais de uma, cada uma lado a lado. */
  lojas: number[];
  por_loja: { id_unidade: number; loja: string; reservas: number; pessoas: number; faltas: number; grupos: number }[];
};

export type ContaMensal = { reservas: number; pessoas: number };

/** `lojas`: "" = a loja do seletor; "todas" = a rede; ou o id de outra loja. */
export const verPainelReservas = (meses: number, grupoPessoas = 6, lojas = "") =>
  api.get<PainelReservas>(`/reservas/painel?meses=${meses}&grupo_pessoas=${grupoPessoas}${lojas ? `&lojas=${encodeURIComponent(lojas)}` : ""}`);

// ── Painel de clientes (04/11/2026) ──────────────────────────────────────────

/** O painel "Leads" do LeadsFood, sobre a base da REDE (`services/clientes_painel.py`). */
export type PainelClientes = {
  hoje: string;
  resumo: { base: number; no_mes: number; no_ano: number; hoje: number };
  por_mes: { mes: string; n: number; parcial: boolean }[];
  por_dia: { dia: string; n: number }[];
  genero: { feminino: number; masculino: number; nao_informado: number };
  /** Dos mais velhos para os mais novos, como a pirâmide se lê. */
  idade: { faixa: string; feminino: number; masculino: number; outros: number }[];
  sem_idade: number;
  cidades: { top: { cidade: string; n: number }[]; outras: number; outras_cidades: number; sem_cidade: number };
  origens: { origem: string; n: number }[];
  /** Este mês inteiro (inclusive quem já fez) e o próximo; `por_mes` é jan..dez. */
  aniversariantes: {
    hoje: number; semana: number; no_mes: number; proximo_mes: number;
    por_mes: number[];
    lista: Aniversariante[];
  };
  /** O nome que o cliente conhece, para a mensagem de parabéns. */
  loja: string | null;
};

export type Aniversariante = {
  id: number; nome: string | null; telefone: string;
  /** O aniversário (AAAA-MM-DD) neste mês ou no próximo. */
  dia: string;
  /** A idade que faz. */
  faz: number;
  /** Dias até o aniversário; negativo se já passou neste mês. */
  faltam: number;
  nao_quer_whatsapp: boolean;
};

export const verPainelClientes = () => api.get<PainelClientes>("/reservas/clientes/painel");

// ── Importação do LeadsFood (30/10/2026) ─────────────────────────────────────

export type ArquivoLeadsfood = "contatos" | "reservas" | "selos" | "premios";

export type ResultadoLeadsfood = {
  clientes: { novos: number; completados: number; iguais: number };
  reservas?: { novas: number; atualizadas: number; iguais: number };
  selos?: { clientes: number; selos: number; dias: number; ja_tinham: number; retirados: number; conflitos: number };
  premios?: { novos: number; atualizados: number; iguais: number; abertos: number };
  recusados: { arquivo: ArquivoLeadsfood; linha: number; nome: string | null; motivo: string }[];
  linhas: Partial<Record<ArquivoLeadsfood, number>>;
  aplicado: boolean;
};

/** Qualquer combinação dos quatro arquivos. `simular` (o padrão do servidor) não grava nada. */
export function importarLeadsfood(arquivos: Partial<Record<ArquivoLeadsfood, File>>, simular: boolean) {
  const f = new FormData();
  for (const [k, v] of Object.entries(arquivos)) if (v) f.append(k, v);
  return api.upload<ResultadoLeadsfood>(`/reservas/importar-leadsfood?simular=${simular}`, f);
}

/** 187 (05/12/2026): a configuração do app de reservas (o site) da loja atual — Portal de Clientes ▸ App de reservas. */
export type AppDeReservas = {
  titulo_reserva: string; subtitulo_reserva: string; titulo_contato: string; subtitulo_contato: string;
  texto_avaliacao: string; aviso_inicio: string;
  mostrar_catalogos: boolean; mostrar_vales: boolean; mostrar_contato: boolean; mostrar_avaliacao: boolean;
  mostrar_wifi: boolean; mostrar_horarios: boolean;
  /** 190: as cores do app (#RRGGBB; "" = a de antes, da Aparência do Cardápio Vivo). */
  cor_topo: string; cor_principal: string; cor_fundo: string;
};
/** 190: a imagem do topo vem na leitura, mas se grava pela rota própria (envio de arquivo). */
export type AppDeReservasResposta = AppDeReservas & {
  padrao: AppDeReservas;
  imagem_topo: string | null;
  /** As cores da Aparência do Cardápio Vivo: valem com o campo em branco (nulas = as do site). */
  cores_da_casa?: { cor_principal: string | null; cor_fundo: string | null };
};
export const verAppDeReservas = () => api.get<AppDeReservasResposta>("/reservas/app");
export const salvarAppDeReservas = (c: Partial<AppDeReservas>) =>
  api.put<AppDeReservasResposta & { message: string }>("/reservas/app", c);
export function enviarImagemDoTopo(f: File) {
  const corpo = new FormData();
  corpo.append("arquivo", f);
  return api.upload<{ imagem_topo: string; message: string }>("/reservas/app/imagem-topo", corpo);
}
export const removerImagemDoTopo = () =>
  api.delete<{ imagem_topo: null; message: string }>("/reservas/app/imagem-topo");
