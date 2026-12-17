import { api } from "@/lib/api";

/**
 * Ordem de compra: o que falta comprar e o que já foi (migração 158, pedido do dono de
 * 23/11/2026). Comprado NÃO é recebido: o estoque só anda quando a nota é lançada.
 */

/**
 * 🔑 Aprovação (migração 165, pedido do dono de 25/11/2026): o pedido de quem não tem
 * `compras.ordem_aprovar` nasce em AGUARDANDO e só vai para A comprar quando é aprovado.
 */
export type AbaOrdem = "AGUARDANDO" | "A_COMPRAR" | "COMPRADO" | "RECUSADO";

export const ABAS_ORDEM: AbaOrdem[] = ["AGUARDANDO", "A_COMPRAR", "COMPRADO", "RECUSADO"];

/** Para quando o item precisa chegar (migração 159, modelo do dono de 24/11/2026). */
export type Urgencia = "PODE_ESPERAR" | "SEMANA" | "HOJE";

export const URGENCIAS: { valor: Urgencia; rotulo: string; dica: string }[] = [
  { valor: "PODE_ESPERAR", rotulo: "Pode esperar", dica: "Entra na próxima compra de rotina." },
  { valor: "SEMANA", rotulo: "Esta semana", dica: "Precisa chegar nos próximos dias." },
  { valor: "HOJE", rotulo: "Urgente — hoje", dica: "Falta para o serviço de hoje." },
];

export const rotuloUrgencia = (u: Urgencia) => URGENCIAS.find((x) => x.valor === u)?.rotulo ?? u;

export type OrdemItem = {
  id: number;
  id_produto: number | null;
  item: string;
  codigo: string | null;
  fora_do_cadastro: boolean;
  quantidade: number | string;
  quantidade_pedida: number | string | null;
  um: string;
  observacao: string | null;
  status: AbaOrdem;
  urgencia: Urgencia;
  id_item_origem: number | null;
  criado_em: string;
  criado_por: number;
  pedido_por: string | null;
  /** O setor de quem pediu ("Cozinha"); nulo quando a pessoa não tem setor. */
  setor_pedido: string | null;
  comprado_em: string | null;
  comprado_por_nome: string | null;
  /** De quem foi comprado (o que se informou ao marcar). */
  fornecedor: string | null;
  /**
   * O fornecedor principal do produto (26/11/2026): o preferencial, senão o primeiro pelo nome,
   * só entre os ativos. É o que a janela de comprar sugere e por onde a lista agrupa.
   */
  id_fornecedor_principal: number | null;
  fornecedor_principal: string | null;
  /** 216: o fornecedor acima foi ESCOLHIDO na correção (não é o principal do produto). */
  fornecedor_escolhido?: boolean;
  /** 216: a última alteração do item — quem, quando e por quê. */
  alterado_em?: string | null;
  alterado_por_nome?: string | null;
  alterado_motivo?: string | null;
  aprovado_em: string | null;
  aprovado_por: number | null;
  aprovado_por_nome: string | null;
  recusado_em: string | null;
  recusado_por_nome: string | null;
  motivo_recusa: string | null;
  /** 🔑 (15/12/2026) Comprado: a primeira nota do mesmo fornecedor, com o produto, do dia do pedido em diante. */
  recebida_id_nota?: number | null;
  recebida_nota_numero?: string | null;
  recebida_nota_data?: string | null;
};

export type OpcoesDoProduto = {
  id: number;
  nome: string;
  unidades: { um: string; fator: number | string }[];
  um_padrao: string | null;
  abertos: {
    id: number; quantidade: number | string; um: string; pedido_por: string | null;
    status: "AGUARDANDO" | "A_COMPRAR";
    /** 15/12/2026: só se soma na linha da MESMA pessoa. */
    criado_por?: number | null;
  }[];
  /** 17/12/2026: quanto a loja ainda tem, na unidade de estoque. */
  saldo?: number | string;
  um_estoque?: string | null;
};

/** 17/12/2026: o que a pessoa mais pede, para escolher num toque no celular. */
export type Frequente = { id: number; nome: string; codigo: string | null; quantidade: number | string; um: string };

export const frequentesOrdem = () => api.get<Frequente[]>("/ordens-compra/frequentes");

export type NovoItem = {
  id_produto?: number;
  descricao_livre?: string;
  quantidade: number;
  um: string;
  observacao?: string | null;
  urgencia?: Urgencia;
  somar_em?: number;
};

/** Abaixo do mínimo e comprado, com a quantidade já na unidade de pedir (etapa 2). */
export type Sugestao = {
  id_produto: number;
  codigo: string | null;
  nome: string;
  um_estoque: string | null;
  saldo: number | string;
  estoque_minimo: number | string;
  repor_ate: number | string;
  ate_o_maximo: boolean;
  na_lista: { quantidade: number | string; um: string }[];
  faltam: number | string;
  um: string;
  fator: number | string;
  /** Zero quando o que já está na lista cobre a falta. */
  sugerida: number | string;
  unidades: { um: string; fator: number | string }[];
  fornecedor: string | null;
};

/**
 * 🔑 Só o que se COMPRA (pedido do dono, 24/11/2026): produzido e kit ficam fora da busca, e a
 * API recusa os dois de qualquer jeito.
 */
export const FILTRO_COMPRADOS = "comprado=true";

/** O painel de estoque e os alertas abrem a ordem de compra direto nas sugestões. */
export const LINK_SUGESTOES = "/compras/ordens?sugestoes=1";

type Resposta = { id: number; message: string; status?: AbaOrdem };
type RespostaLote = { ids: number[]; message: string };

export const listarOrdens = (aba: AbaOrdem, q: Record<string, string>) =>
  api.listar<OrdemItem>(`/ordens-compra?${new URLSearchParams({ status: aba, ...q })}`);

/** Quem já pediu nesta loja — o filtro "Pedido por" (10/12/2026). */
export const solicitantesOrdens = () =>
  api.get<{ id: number; nome: string; setor: string | null }[]>("/ordens-compra/solicitantes");

export const resumoOrdens = () =>
  api.get<{ a_comprar: number; aguardando: number }>("/ordens-compra/resumo");

export const opcoesDoProduto = (id: number) =>
  api.get<OpcoesDoProduto>(`/ordens-compra/produto/${id}`);

export const unidadesDeMedida = () =>
  api.get<{ sigla: string; nome: string }[]>("/unidades-medida");

export const pedirItem = (corpo: NovoItem) => api.post<Resposta>("/ordens-compra", corpo);

export const sugestoesOrdem = () => api.get<Sugestao[]>("/ordens-compra/sugestoes");

export const pedirLote = (
  itens: NovoItem[],
  extra: { origem?: "sugestao" | "lista"; apelidos?: { termo: string; id_produto: number }[] } = {},
) => api.post<RespostaLote & { aprendidos?: number }>("/ordens-compra/lote", { itens, ...extra });

/**
 * 🔑 Pedido POR LISTA (202, pedido do dono de 10/12/2026): o texto livre ou colado do WhatsApp
 * vira linhas para conferir. CADASTRO = achou sem dúvida; CONFIRA = escolheu o mais provável
 * (ou foi a IA); LIVRE = vai como item escrito. Sem quantidade a tela não deixa gerar.
 */
export type SituacaoLida = "CADASTRO" | "CONFIRA" | "LIVRE";

export type LinhaLida = {
  n: number;
  original: string;
  /** Como a pessoa escreveu o produto, normalizado: vira apelido se ela confirmar ou corrigir. */
  termo: string;
  situacao: SituacaoLida;
  id_produto: number | null;
  produto: string | null;
  codigo: string | null;
  descricao_livre: string | null;
  alternativas: { id: number; nome: string }[];
  quantidade: string | null;
  um: string;
  unidades: string[];
  aviso_unidade: string | null;
  observacao: string;
  urgencia: Urgencia;
  aprendido: boolean;
  origem: "regra" | "apelido" | "ia";
};

export type LeituraDaLista = {
  linhas: LinhaLida[];
  /** O que a IA fez nesta conferência — a tela diz quando ela não ajudou. */
  ia: "usada" | "desligada" | "falhou" | "nao_precisou" | "nao_pedida";
  unidades_gerais: string[];
};

export const interpretarLista = (texto: string) =>
  api.post<LeituraDaLista>("/ordens-compra/interpretar", { texto });

export type ApelidoDaLista = {
  id: number; termo: string; id_produto: number; produto: string; usos: number;
};

export const meusApelidos = () => api.get<ApelidoDaLista[]>("/ordens-compra/apelidos");

export const esquecerApelido = (id: number) =>
  api.delete<{ message: string }>(`/ordens-compra/apelidos/${id}`);

export const corrigirItem = (
  id: number,
  corpo: {
    quantidade: number; um: string; observacao: string | null; urgencia: Urgencia;
    /** 216: trocar o produto (ausente = não mexi) e o fornecedor escolhido (null = volta o principal). */
    id_produto?: number; id_fornecedor?: number | null; motivo?: string | null;
  },
) => api.put<Resposta>(`/ordens-compra/${id}`, corpo);

/** 175: o item pedido em texto livre passa a ser um produto do cadastro (a unidade, se precisar mudar). */
export const vincularItem = (id: number, idProduto: number, um: string | null) =>
  api.post<Resposta>(`/ordens-compra/${id}/vincular`, { id_produto: idProduto, um });

export const cancelarItem = (id: number) =>
  api.post<Resposta>(`/ordens-compra/${id}/cancelar`, {});

export const marcarComprado = (
  itens: { id: number; quantidade: number }[],
  id_fornecedor: number | null,
) => api.post<RespostaLote>("/ordens-compra/comprar", { itens, id_fornecedor });

export const aprovarPedidos = (ids: number[]) =>
  api.post<RespostaLote>("/ordens-compra/aprovar", { ids });

/** 10/12/2026: o motivo da recusa é escolhido entre os pré-listados (a lista vem do servidor). */
export type MotivoRecusa = { codigo: string; nome: string };
export const motivosRecusa = () => api.get<MotivoRecusa[]>("/ordens-compra/motivos-recusa");

export const recusarPedidos = (ids: number[], motivoCodigo: string, motivo: string | null) =>
  api.post<RespostaLote>("/ordens-compra/recusar", { ids, motivo_codigo: motivoCodigo, motivo });

export const voltarParaLista = (ids: number[]) =>
  api.post<RespostaLote>("/ordens-compra/voltar", { ids });

/** Quantidade para o campo de digitação: vírgula e sem zeros à toa. */
export const qtdParaCampo = (v: number | string) => String(Number(v)).replace(".", ",");
