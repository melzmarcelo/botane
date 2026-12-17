import { useCallback, useEffect, useRef, useState } from "react";

import { api, ErroApi } from "@/lib/api";
import type { NomeIcone } from "@/lib/icones";
import type { NovoItem, OrdemItem } from "@/lib/ordens-compra";
import { useSessao } from "@/lib/sessao";

/** As tarefas da equipe (migração 172). Estudo: `docs/operacional-estudo.md`. */

export type Tarefa = {
  id: "produzir" | "transferir" | "receber" | "pedir" | "contar" | "perda" | "nota";
  nome: string;
  /** O nome na barra de baixo, onde cabe uma palavra. */
  curto: string;
  href: string;
  icone: NomeIcone;
  chave: string;
};

// ⚠️ A ORDEM é a da barra de baixo, que mostra as quatro primeiras da pessoa.
const TAREFAS: Tarefa[] = [
  { id: "produzir", nome: "Produzir", curto: "Produzir", href: "/tarefas/produzir", icone: "panela",
    chave: "producao.registrar" },
  { id: "transferir", nome: "Transferir", curto: "Transferir", href: "/tarefas/transferir", icone: "caminhao",
    chave: "estoque.transferencias" },
  { id: "pedir", nome: "Pedir compra", curto: "Pedir", href: "/tarefas/pedir", icone: "nota",
    chave: "compras.ordem_solicitar" },
  { id: "contar", nome: "Contar", curto: "Contar", href: "/tarefas/contar", icone: "inventario",
    chave: "estoque.inventario" },
  { id: "receber", nome: "Receber de outra loja", curto: "Receber", href: "/tarefas/receber", icone: "caixas",
    chave: "estoque.transferencia_receber" },
  { id: "perda", nome: "Registrar perda", curto: "Perda", href: "/tarefas/perda", icone: "ajustes",
    chave: "estoque.perdas" },
  { id: "nota", nome: "Receber nota", curto: "Nota", href: "/tarefas/nota", icone: "nota",
    chave: "compras.receber" },
];

export const tarefasDe = (pode: (chave: string) => boolean) => TAREFAS.filter((t) => pode(t.chave));

/**
 * Onde a tela simples abre: com uma tarefa só, direto nela.
 * ⚠️ Receber não conta: quem transfere tem as duas chaves e quase nunca há remessa a receber.
 */
export function inicioDaEquipe(pode: (chave: string) => boolean): string {
  const minhas = tarefasDe(pode);
  const principais = minhas.filter((t) => t.id !== "receber");
  return principais.length === 1 ? principais[0].href : minhas.length === 1 ? minhas[0].href : "/tarefas";
}

export type Feito = {
  id: number;
  tipo: "PRODUCAO" | "TRANSFERENCIA" | "PEDIDO" | "PERDA";
  resumo: string;
  criado_em: string;
  desfeito_em: string | null;
  pode_desfazer: boolean;
};

export type Resumo = {
  produzir: number | null;
  receber: number | null;
  pedir: number | null;
  contar: { abertas: number; faltam: number; unica: number | null } | null;
  feitos: Feito[];
  minutos_para_desfazer: number;
  /** Lote 4 (17/12/2026): só para quem tem `estoque.ajuste` — o que os outros lançaram hoje na loja. */
  feitos_da_equipe?: (Feito & { quem: string | null })[];
};

export type Receita = {
  id_produto: number;
  produto: string;
  um_estoque: string | null;
  rendimento_um: string | null;
  foto_url: string | null;
  setor: string | null;
  do_meu_setor: boolean;
  /** A quantidade de costume, na unidade de estoque. Nula sem histórico. */
  costume: number | null;
};

export type LinhaDaAgenda = {
  id: number;
  id_produto: number;
  produto: string;
  um_estoque: string | null;
  data_prevista: string;
  quantidade: number | string;
  modo: string | null;
  id_modo: number | null;
  local: string | null;
  id_local: number | null;
  atrasada: boolean;
};

export type Medida = "PORCOES" | "RECEITAS" | "RENDIMENTO";

/** A MESMA conta da produção, perguntada ao servidor. */
export type Previsao = {
  quantidade: number;
  lotes: number;
  um_estoque: string | null;
  local_destino: string | null;
  modos: { id: number; nome: string; quantidade_sugerida: number | null }[];
  itens: { produto: string; falta: number; um_estoque: string | null }[];
};

export type LocalComSaldo = { id_local: number; local: string; quantidade: number | string };
export type Destino = { id: number; nome: string; id_unidade: number; loja: string };
export type ProdutoComSaldo = {
  id_produto: number; nome: string; codigo: string | null; um_estoque: string | null;
  locais: LocalComSaldo[];
};

export type SugestaoDePedido = {
  id_produto: number; nome: string; codigo: string | null; um: string | null; unidades: string[];
  costume?: number | null; sugerida?: number; saldo?: number; um_estoque?: string | null;
};

export type RespostaDeEnvio = { id_envio: number; message: string; repetido: boolean };

export const resumoDasTarefas = () => api.get<Resumo>("/tarefas");
export const desfazerEnvio = (id: number, motivo?: string) =>
  api.post<{ message: string }>(`/tarefas/${id}/desfazer`, motivo ? { motivo } : undefined);

export const opcoesDeProducao = () =>
  api.get<{ agenda: LinhaDaAgenda[]; receitas: Receita[] }>("/tarefas/produzir");
export const preverProducao = (q: Record<string, string>) =>
  api.get<Previsao>(`/producao-agenda/necessario?${new URLSearchParams(q)}`);
export const enviarProducao = (corpo: Record<string, unknown>) =>
  api.post<RespostaDeEnvio & { id_producao: number }>("/tarefas/produzir", corpo);

export const opcoesDeTransferencia = () =>
  api.get<{ destinos: Destino[]; frequentes: ProdutoComSaldo[] }>("/tarefas/transferir");
export const ondeTem = (id: number) => api.get<LocalComSaldo[]>(`/produtos/${id}/locais`);
export const enviarTransferencia = (corpo: Record<string, unknown>) =>
  api.post<RespostaDeEnvio & { negativos: string[] }>("/tarefas/transferir", corpo);

/** A quantidade de costume, ou nula sem histórico. ⚠️ É só um aviso: sem ela, a tela segue. */
export const costumeDe = async (tarefa: "transferir" | "perda", id: number) =>
  (await api.get<{ costume: number | null }>(`/tarefas/${tarefa}/costume/${id}`)).costume;
export const locaisDaLoja = () => api.get<{ id: number; nome: string; id_unidade: number }[]>("/locais");
export const enviarPerda = (corpo: Record<string, unknown>) =>
  api.post<RespostaDeEnvio & { negativo: boolean }>("/tarefas/perda", corpo);

export const opcoesDePedido = () =>
  api.get<{ frequentes: SugestaoDePedido[]; equipe: SugestaoDePedido[]; minimo: SugestaoDePedido[] }>("/tarefas/pedir");
export const enviarPedido = (corpo: { chave: string; itens: NovoItem[] }) =>
  api.post<RespostaDeEnvio>("/tarefas/pedir", corpo);
export const meusPedidos = () => api.get<OrdemItem[]>("/tarefas/pedidos");

export type Remessa = {
  id: number; id_unidade_destino: number; loja_origem: string; local_destino: string;
  enviada_em: string; itens: number;
};
export type RemessaAberta = Omit<Remessa, "itens"> & {
  status: string;
  itens: {
    id: number; nome: string; um_estoque: string | null; qtd_enviada: number | string;
    /** 232 (melhoria #8): foi pelo nome, sem baixa na origem; `id_produto` nulo até alguém apontar. */
    fora_do_cadastro?: boolean; id_produto: number | null;
  }[];
};
/** ⚠️ A rota traz as duas pontas; aqui só interessa o que CHEGA nesta loja. */
export const remessasAReceber = async (unidade: number) =>
  (await api.get<Remessa[]>("/transferencias?status=EM_TRANSITO&limite=200"))
    .filter((r) => r.id_unidade_destino === unidade);

/** Lote 3 (17/12/2026): TODAS as remessas a caminho que a pessoa enxerga — as das outras lojas dela
 *  aparecem também, e um toque troca a loja e abre (antes, quem estava na loja errada não via nada). */
export const remessasAReceberTodas = () =>
  api.get<Remessa[]>("/transferencias?status=EM_TRANSITO&limite=200");
export const abrirRemessa = (id: number) => api.get<RemessaAberta>(`/transferencias/${id}`);
export const motivosDePerda = () => api.get<{ id: number; nome: string }[]>("/estoque/motivos-perda");
export const receberRemessa = (id: number, corpo: unknown) =>
  api.post<{ message: string }>(`/transferencias/${id}/receber`, corpo);

// ---------------------------------------------------------------- o envio sem duplicar

/** ⚠️ `randomUUID` só existe em HTTPS ou localhost; pelo IP da rede ele não está lá. */
function novaChave(): string {
  // O tipo diz que ele sempre existe; fora de contexto seguro, não existe.
  if ((crypto as Partial<Crypto>).randomUUID) return crypto.randomUUID();
  const b = crypto.getRandomValues(new Uint8Array(16));
  b[6] = (b[6] & 0x0f) | 0x40;
  b[8] = (b[8] & 0x3f) | 0x80;
  const h = [...b].map((x) => x.toString(16).padStart(2, "0")).join("");
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`;
}

/**
 * Pode ter gravado? Sem resposta, tempo esgotado, erro do servidor, ou um "deu certo" ilegível
 * (o roteamento do App Platform responde HTML). Nos outros erros, com certeza não gravou.
 */
export const envioIncerto = (e: unknown) =>
  !(e instanceof ErroApi) || e.status < 400 || e.status === 408 || e.status >= 500;

const VALIDADE_DO_RASCUNHO = 12 * 60 * 60 * 1000;
type Guardado<T> = { dados: T; chave: string | null; quando: number };

/**
 * O que a pessoa está montando, guardado no aparelho, e a chave do envio junto.
 *
 * 🔑 **A chave fica com o rascunho.** Se o envio não teve resposta (internet ruim, aba
 * fechada), tentar de novo repete a MESMA chave, e o servidor devolve o que já gravou em vez de
 * lançar outra vez. Por isso ela também sobrevive a recarregar a página.
 * ⚠️ Por pessoa e por loja: no aparelho emprestado, o rascunho de um não aparece para o outro.
 */
export function useRascunho<T>(tarefa: string, vazio: T) {
  const { eu, unidade } = useSessao();
  const nome = `botane.tarefa.${tarefa}.${eu?.id ?? 0}.${unidade}`;
  const inicial = useRef<Guardado<T> | null>(null);
  if (inicial.current === null) {
    inicial.current = { dados: vazio, chave: null, quando: Date.now() };
    try {
      const salvo = JSON.parse(localStorage.getItem(nome) ?? "null") as Guardado<T> | null;
      if (salvo && Date.now() - salvo.quando < VALIDADE_DO_RASCUNHO) inicial.current = salvo;
    } catch { /* sem armazenamento, o rascunho vale só nesta tela */ }
  }
  const [dados, setDados] = useState<T>(inicial.current.dados);
  const chave = useRef<string | null>(inicial.current.chave);

  const guardar = useCallback((d: T) => {
    try {
      localStorage.setItem(nome, JSON.stringify({ dados: d, chave: chave.current, quando: Date.now() }));
    } catch { /* idem */ }
  }, [nome]);
  useEffect(() => { guardar(dados); }, [dados, guardar]);

  const limpar = useCallback(() => {
    chave.current = null;
    setDados(vazio);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  /** Envia com a chave do rascunho. ⚠️ Ela só é trocada quando se SABE se gravou ou não. */
  const enviar = useCallback(async <R,>(mandar: (chave: string) => Promise<R>): Promise<R> => {
    chave.current ??= novaChave();
    guardar(dados);
    try {
      const r = await mandar(chave.current);
      chave.current = null;
      return r;
    } catch (e) {
      if (envioIncerto(e)) {
        throw new Error("Não deu para confirmar o envio. Toque de novo: se já tiver sido gravado, "
                        + "não vai duplicar.");
      }
      chave.current = null;
      guardar(dados);
      throw e;
    }
  }, [dados, guardar]);

  return { dados, setDados, limpar, enviar };
}

/** Dez vezes o de costume quase sempre é vírgula ou unidade errada. */
export const foraDoComum = (quantidade: number, costume: number | null | undefined) =>
  !!costume && costume > 0 && quantidade >= costume * 10;
