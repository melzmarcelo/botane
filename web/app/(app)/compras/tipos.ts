/**
 * O que a tela de compras conhece de uma nota.
 *
 * Vive fora das páginas porque a lista, a visualização e a correção falam da
 * mesma nota — e três cópias do mesmo tipo divergem no primeiro campo novo.
 */

export type Nota = {
  id: number;
  chave_nfe: string | null;
  numero: string | null;
  nome_emitente: string | null;
  fornecedor: string | null;
  /** 🔑 (15/12/2026, pedido do dono) O nome fantasia do fornecedor — o nome pelo qual a casa o conhece. */
  fornecedor_fantasia?: string | null;
  data_emissao: string | null;
  valor_total: number;
  status: string;
  itens: number;
  pendentes: number;
  /** Quem recebeu a mercadoria (168). */
  recebido_por: string | null;
};

export type ItemNota = {
  id: number;
  seq: number;
  descricao_fornecedor: string;
  codigo_fornecedor: string | null;
  codigo_barras: string | null;
  quantidade: number;
  um_nota: string | null;
  valor_unitario: number;
  valor_total: number;
  valor_frete_rateado: number;
  valor_outros_rateado: number;
  quantidade_convertida: number | null;
  custo_aquisicao_unitario: number | null;
  variacao_preco_pct: number | null;
  id_produto: number | null;
  produto: string | null;
  /** O status do CADASTRO ligado a esta linha. `RASCUNHO` é o pré-cadastro
   *  feito a partir da própria nota: entra no estoque, mas ainda não tem
   *  unidade nem fator conferidos — e quem confere a nota é quem sabe os dois. */
  produto_status: string | null;
  /** `false` = o produto ligado está INATIVO: lançar pede confirmação. */
  produto_ativo: boolean | null;
  codigo_produto?: string | null;
  produto_fundido_em: number | null;
  /** Linha pendente cujo produto EXISTE, mas inativo (pedido do dono, 06/11/2026). */
  inativo_encontrado: { id: number; codigo: string; nome: string } | null;
  um_estoque: string | null;
  local_destino: string | null;
  sugestao_produto: number | null;
  sugestao_nome: string | null;
  sugestao_score: number | null;
  ignorado: boolean;
  lote_nf: string | null;
  validade_nf: string | null;
  valor_desconto: number;
  valor_acrescimo: number;
  /** O que a NOTA declarou como conversão (`qTrib/qCom` da NF-e). Nulo quando
   *  ela não disse — nota digitada, ou XML com unidade tributável = comercial.
   *  ⚠️ Nulo e 1 são coisas diferentes: um é "não declarou", o outro é "declarou
   *  que é um para um". */
  fator_declarado: number | null;
  /** O fator que o lançamento vai usar de verdade — vem da mesma cascata do
   *  servidor (`_fator_do_item`), não de uma conta refeita na tela. */
  fator_cadastro: number | null;
  /** Os dois discordam além da tolerância. É o que acende a etiqueta na linha. */
  fator_diverge: boolean;
  /** O preço subiu acima do limite que ESTA loja configurou. Quem decide é o
   *  servidor: o limite vive em `parametros.alerta_variacao_preco_pct`. */
  variacao_acima: boolean;
  /** O produto foi escolhido só para ESTA nota, sem ensinar o de-para do
   *  fornecedor (migração 132, pedido do dono de 23/10/2026). */
  so_nesta_nota?: boolean;
  /** 233: quando ESTE item entrou no razão. Nulo numa nota lançada = ainda falta. */
  lancado_em?: string | null;
};

/** O cabeçalho inteiro: é dele que a visualização e a correção se enchem. */
export type NotaDetalhe = Omit<Nota, "itens"> & {
  itens: ItemNota[];
  origem: string;
  id_fornecedor: number | null;
  cnpj_emitente: string | null;
  serie: string | null;
  data_entrada: string | null;
  valor_produtos: number;
  valor_frete: number;
  valor_desconto: number;
  valor_outros: number;
  id_local: number | null;
  lancada_em: string | null;
  tem_xml: boolean;
  /** Quem recebeu a mercadoria (168) — digitado, obrigatório ao marcar como recebida. */
  recebido_por: string | null;
  recebido_em: string | null;
  /** O usuário que marcou. */
  recebido_marcado_por: string | null;
  /** 11/12/2026 (migração 204): observação do recebimento, opcional. */
  recebido_observacao: string | null;
  /** Mostra "Marcar como recebida": conciliada do Omie com "Somente recebidas" desligado. */
  pode_receber: boolean;
  /** O limite de alta que esta loja configurou, em %. Zero desliga o aviso. */
  alerta_variacao_pct: number;
  /** 233: o que ainda não está no razão — `pendentes` sem produto, `prontos` vinculados e não lançados. */
  falta_lancar?: { pendentes: number; prontos: number };
};

export const CORES: Record<string, "erva" | "alerta" | "neutro"> = {
  LANCADA: "erva",
  CONCILIADA: "alerta",
  // 🔑 A mercadoria chegou; falta o recebimento no Omie (168, 26/11/2026).
  RECEBIDA: "erva",
  IMPORTADA: "neutro",
  // Cancelada no Omie: fora da fila e fora do estoque.
  CANCELADA: "neutro",
  // 🔑 Excluída no Omie depois de importada (20/10/2026): igual à cancelada.
  NAO_ENCONTRADA: "neutro",
};

/**
 * O status em português — `NAO_ENCONTRADA` em caixa baixa não se lê.
 * ⚠️ **Todos com rótulo** (auditoria de 29/10/2026): só este tinha, e o resto caía no
 * código em minúsculas — a lista inteira dizia "lancada", sem cedilha. Os nomes são os
 * mesmos do filtro de situação (`filtros-notas.tsx`).
 */
export const ROTULO_STATUS: Record<string, string> = {
  IMPORTADA: "importada",
  CONCILIADA: "conciliada",
  RECEBIDA: "recebida",
  LANCADA: "lançada",
  CANCELADA: "cancelada",
  NAO_ENCONTRADA: "não encontrada no Omie",
};
export const rotuloStatus = (status: string) => ROTULO_STATUS[status] ?? status.toLowerCase();

export const ORIGENS: Record<string, string> = {
  XML: "XML da NF-e",
  MANUAL: "digitada",
  OMIE: "Omie",
};

export const dataBr = (d: string | null | undefined) =>
  d ? new Date(d.slice(0, 10) + "T12:00:00").toLocaleDateString("pt-BR") : "—";

/** O nome do fornecedor na nota: o FANTASIA na frente (como a casa o chama) e a razão social depois. */
export const nomeDoFornecedor = (n: { fornecedor?: string | null; fornecedor_fantasia?: string | null;
                                      nome_emitente?: string | null }, vazio = "sem fornecedor") => {
  const razao = n.fornecedor ?? n.nome_emitente ?? null;
  const fantasia = n.fornecedor_fantasia?.trim();
  if (fantasia && razao && fantasia.toUpperCase() !== razao.toUpperCase()) return `${fantasia} (${razao})`;
  return fantasia || razao || vazio;
};
