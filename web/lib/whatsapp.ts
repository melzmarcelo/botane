/**
 * WhatsApp da loja (API oficial da Meta) — camada de service (regra da casa).
 *
 * 🔑 Pedido do dono (28/09/2026): configurável por loja, numa aba do cadastro da loja; a
 * loja faz a validação com a Meta e só informa os dados aqui. Desde a 146 (30/10/2026) a
 * conexão é de cada NÚMERO da loja, e cada aviso diz por qual número sai. Regra em
 * `api/services/whatsapp.py`, estudo em `docs/whatsapp-estudo.md`.
 */
import { api } from "@/lib/api";

export type AvisoWhatsapp = {
  evento: string;
  nome: string;
  quando: string;
  texto: string;
  variaveis: string[];
  botoes?: string[];
  categoria: string;
  unidade?: string;
  ativo: boolean;
  modelo: string;
  idioma: string;
  antecedencia: number | null;
  /** 187: a hora em que os avisos de data saem ("HH:MM"); nulo nos que não são de data. */
  hora_envio: string | null;
};

/** Um número da loja e a conexão dele com a Meta (146). */
export type NumeroDoWhatsapp = {
  id: number;
  rotulo: string;
  numero: string;
  principal: boolean;
  conectado: boolean;
  modo: "simulado" | "real";
  phone_number_id: string | null;
  waba_id: string | null;
  api_versao: string;
  verify_token: string;
  conta_do_principal: boolean;
  token_configurado: boolean;
  segredo_configurado: boolean;
  ultimo_status: string | null;
  ultima_mensagem: string | null;
};

export type WhatsappDaLoja = {
  webhook_url: string;
  numeros: NumeroDoWhatsapp[];
  avisos: (AvisoWhatsapp & { id_whatsapp: number | null })[];
  /** 230: a loja de cujos números saem os avisos quando esta não tem número conectado. */
  avisos_de: number | null;
  /** As outras lojas ativas com número conectado (e que não usam os de outra). */
  lojas_com_numero: { id: number; nome: string; numeros: string }[];
};

/** O número como a tela o edita. `chave`: o id, ou "novo-N" antes de gravar (é por ela que
 * um aviso aponta para um número que ainda não tem id). */
export type NumeroEmEdicao = {
  id: number | null;
  chave: string;
  rotulo: string;
  numero: string;
  principal: boolean;
  conectado: boolean;
  modo: "simulado" | "real";
  phone_number_id: string;
  waba_id: string;
  api_versao: string;
  /** Em branco = mantém o que já está gravado. */
  token: string;
  app_secret: string;
  conta_do_principal: boolean;
};

export type GravarWhatsapp = {
  numeros: NumeroEmEdicao[];
  avisos: {
    evento: string;
    ativo: boolean;
    modelo: string;
    idioma: string;
    antecedencia: number | null;
    /** A `chave` do número por onde sai; nulo = o principal. */
    whatsapp: string | null;
    hora_envio: string | null;
  }[];
  /** 230: nulo = só os números da própria loja. */
  avisos_de: number | null;
};

export type MensagemWhatsapp = {
  id: number;
  evento: string;
  aviso: string;
  telefone: string;
  nome: string | null;
  texto: string | null;
  status: "FILA" | "ENVIADA" | "ENTREGUE" | "LIDA" | "RESPONDIDA" | "FALHOU" | "SIMULADA" | "CANCELADA";
  agendada_para: string;
  enviada_em: string | null;
  erro: string | null;
  tentativas: number;
  resposta: string | null;
  respondida_em: string | null;
  criada_em: string;
  id_reserva: number | null;
  id_whatsapp: number | null;
  whatsapp_rotulo: string | null;
  whatsapp_numero: string | null;
};

export const obterWhatsapp = (idLoja: number) =>
  api.get<WhatsappDaLoja>(`/unidades/${idLoja}/whatsapp`);

export const gravarWhatsapp = (idLoja: number, corpo: GravarWhatsapp) =>
  api.put<WhatsappDaLoja & { message: string }>(`/unidades/${idLoja}/whatsapp`, corpo);

export const testarWhatsapp = (idLoja: number, telefone: string, evento: string) =>
  api.post<{ message: string }>(`/unidades/${idLoja}/whatsapp/teste`, { telefone, evento });

/** 184: as notificações para o WhatsApp da LOJA (o liga/desliga é o aviso ALERTA_LOJA). */
export type NotificacoesDaLoja = {
  ligado: boolean;
  telefones: string[];
  tipos: string[];
  /** 187: para cada tipo, os telefones (só dígitos) que recebem; tipo ausente = todos; 201: lista vazia = nenhum. */
  destinos: Record<string, string[]>;
  /** 201: os e-mails (até 5) e, por tipo, quais recebem (a mesma regra dos telefones). */
  emails: string[];
  destinos_email: Record<string, string[]>;
  /** 201: sem SMTP real (Integrações ▸ E-mail), o e-mail sai simulado — só gravado. */
  email_real: boolean;
  /** 206: a hora (HH:MM) de cada aviso agendado — resumo das reservas e das entregas do dia. */
  horarios: Record<string, string>;
  /** 207: o nome de cada contato — chave = telefone só dígitos ou e-mail em minúsculas. */
  nomes: Record<string, string>;
  // 185: cada tipo tem o seu modelo de Utilidade na Meta (nome e texto exatos).
  opcoes: { tipo: string; nome: string; quando: "na hora" | "central de alertas" | "no horário"; modelo: string;
            texto_do_modelo: string }[];
};

export const obterNotificacoesDaLoja = (idLoja: number) =>
  api.get<NotificacoesDaLoja>(`/unidades/${idLoja}/whatsapp/notificacoes`);

export const gravarNotificacoesDaLoja = (idLoja: number, corpo: {
  telefones: string[]; tipos: string[]; destinos: Record<string, string[]>;
  emails: string[]; destinos_email: Record<string, string[]>; horarios?: Record<string, string>;
  nomes?: Record<string, string>;
}) => api.put<NotificacoesDaLoja & { message: string }>(`/unidades/${idLoja}/whatsapp/notificacoes`, corpo);

/** 201: um e-mail das notificações da loja. */
export type EmailDaNotificacao = {
  id: number;
  tipo: string;
  aviso: string;
  para: string;
  assunto: string;
  texto: string;
  status: "FILA" | "ENVIANDO" | "ENVIADO" | "SIMULADO" | "FALHOU";
  tentativas: number;
  erro: string | null;
  criada_em: string;
  enviada_em: string | null;
};

export const emailsDasNotificacoes = (idLoja: number, parametros: Record<string, string>, status: string) => {
  const q = new URLSearchParams(parametros);
  if (status) q.set("status", status);
  return api.listar<EmailDaNotificacao>(`/unidades/${idLoja}/whatsapp/emails?${q}`);
};

export const mensagensWhatsapp = (
  idLoja: number,
  parametros: Record<string, string>,
  status: string,
) => {
  const q = new URLSearchParams(parametros);
  if (status) q.set("status", status);
  return api.listar<MensagemWhatsapp>(`/unidades/${idLoja}/whatsapp/mensagens?${q}`);
};

/** A mensagem simulada ou que falhou volta à fila, com o mesmo texto (só por número em modo real).
 * `idWhatsapp`: o número por onde sai; nulo = o que o aviso usa hoje. */
export const reenviarMensagemWhatsapp = (idLoja: number, idMensagem: number, idWhatsapp: number | null) =>
  api.post<{ message: string }>(`/unidades/${idLoja}/whatsapp/mensagens/${idMensagem}/reenviar`,
    { id_whatsapp: idWhatsapp });

/** 🔑 (08/12/2026, pedido do dono) O que o CLIENTE escreveu para um número da loja que ninguém lê (o de avisos).
 * Antes só a resposta automática ficava no histórico — o texto do cliente se perdia. */
export type MensagemRecebida = {
  id: number;
  telefone: string;
  nome: string | null;
  tipo: string;
  texto: string | null;
  recebida_em: string;
  whatsapp_rotulo: string | null;
  whatsapp_numero: string | null;
};

export const mensagensRecebidas = (idLoja: number, parametros: Record<string, string>) =>
  api.listar<MensagemRecebida>(`/unidades/${idLoja}/whatsapp/recebidas?${new URLSearchParams(parametros)}`);
