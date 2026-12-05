/**
 * O que as telas de vendas conhecem de uma venda.
 *
 * Vive fora das páginas porque a lista, o detalhe e o lançamento falam da mesma
 * venda — e três cópias do mesmo tipo divergem no primeiro campo novo.
 */

export type Venda = {
  id: number;
  data: string;
  /** A hora do cupom. Nula na venda digitada: a planilha não a tem. */
  hora: string | null;
  origem: string;
  canal: string | null;
  documento: string | null;
  valor_total: number;
  cancelada: boolean;
  /** Consumo interno (095): fora da receita e do CMV teórico. */
  consumo_interno?: boolean;
  /** Por que não é venda (134): ver `MOTIVOS_VENDA`. */
  motivo?: string | null;
  itens: number;
  sem_custo: number;
};

/** Uma finalizadora do cupom do PDV (migração 160). O troco vem à parte, em `troco`. */
export type PagamentoDaVenda = {
  grupo: "DINHEIRO" | "CREDITO" | "DEBITO" | "PIX" | "VALE" | "OUTRO";
  rotulo: string;
  nome_pdv: string | null;
  valor: number | string;
};

export type ItemVenda = {
  id: number;
  codigo_pdv: string | null;
  descricao_pdv: string | null;
  id_produto: number | null;
  quantidade: number;
  valor_unitario: number;
  valor_total: number;
  /**
   * O preço de tabela, ANTES da política da pessoa.
   *
   * ⚠️ **NULO quer dizer "a política não tocou nesta linha"**, e aí o cheio É o
   * `valor_unitario`. Tratá-lo como zero faria a tela anunciar um desconto de
   * 100% em todo cupom comum.
   */
  valor_unitario_cheio: number | null;
  /** ⚠️ CONGELADO no momento da importação — não é o custo de hoje. */
  custo_ficha_unitario: number | null;
  origem_custo: string | null;
  produto: string | null;
  /**
   * O nome do PDV — é ele que sai no cupom.
   *
   * 🔑 **Num cupom, o nome certo é o que o caixa e o cliente viram**, não o do
   * cadastro. E na base real ele é frequentemente MELHOR: `nome` chega
   * truncado em 40 caracteres nos itens de catering (o mapeador apara no
   * tamanho da coluna), enquanto o curto traz a descrição inteira; e um
   * rascunho antigo chamado "RASCUNHO ANTIGO DO PAO DE QUEIJO 085800" tem
   * "PAO DE QUEIJO" como nome de PDV.
   */
  produto_curto: string | null;
  produto_codigo: string | null;
  tipo: string | null;
  categoria: string | null;
  setor: string | null;
};

/** O movimento de estoque que a venda causou — e o que o estorno devolveu. */
export type MovimentoDaVenda = {
  id: number;
  id_produto?: number;
  tipo: string;
  quantidade: number;
  custo_total: number | null;
  data_movimento: string;
  id_estorno_de: number | null;
  produto: string;
  local: string | null;
};

export type VendaDetalhe = {
  id: number;
  /** 20/10/2026: a venda aceita item novo? Quem decide é o servidor. */
  pode_acrescentar?: boolean;
  /** E por que não, em português — período fechado, ciclo cobrado, venda do PDV. */
  por_que_nao_acrescenta?: string | null;
  /** 23/10/2026: a venda à mão aceita trocar data e número? (lote recebido não aceita) */
  pode_alterar?: boolean;
  por_que_nao_altera?: string | null;
  /** 🔑 Mudar a quantidade e excluir linha (24/11/2026): só à mão e em aberto. */
  pode_mudar_itens?: boolean;
  por_que_nao_muda_itens?: string | null;
  /** 🔑 Como foi paga (migração 160); vazio na planilha e no lançado à mão. */
  pagamentos?: PagamentoDaVenda[];
  troco?: number | string;
  id_consumo_lote?: number | null;
  lote_status?: string | null;
  data: string;
  hora: string | null;
  origem: string;
  canal: string | null;
  documento: string | null;
  id_externo: string | null;
  mesa: string | null;
  valor_total: number;
  desconto: number;
  /** 191: fora da receita; o PDV as soma no total do cupom. */
  taxa_entrega?: number;
  acrescimo?: number;
  cancelada: boolean;
  /** Consumo interno (095): fora da receita e do CMV teórico. */
  consumo_interno?: boolean;
  /** Por que não é venda (134), o que a pessoa escreveu e o motivo da perda. */
  motivo?: string | null;
  motivo_observacao?: string | null;
  motivo_perda?: string | null;
  // 147: o prêmio da fidelidade ligado ao documento (motivo Prêmio).
  premio_codigo?: string | null;
  premio_cliente?: string | null;
  entregue_pelo_documento?: boolean | null;
  importada_em: string | null;
  usuario: string | null;
  /** Para quem foi este cupom — e a política que valia NO DIA, congelada. */
  id_pessoa: number | null;
  pessoa: string | null;
  cupom_base: "VENDA" | "CUSTO" | null;
  cupom_desconto_pct: number | null;
  itens: ItemVenda[];
  movimentos: MovimentoDaVenda[];
  receita: number;
  custo_teorico: number;
  itens_sem_custo: number;
  itens_sem_vinculo: number;
  /** Itens custeados por ficha ainda em RASCUNHO — o número vale, mas pode
      mudar quando a receita for homologada. */
  itens_ficha_rascunho: number;
};

export const ORIGENS: Record<string, string> = {
  PDV_LEGAL: "PDV Legal",
  PLANILHA: "planilha",
  MANUAL: "lançada à mão",
};

/**
 * Por que um documento NÃO é venda (migração 134, pedido do dono, 26/10/2026). Todo
 * motivo põe o documento fora da receita e sai do estoque pelo custo: a perda como
 * perda (com o motivo da perda), os outros como consumo interno.
 */
export const MOTIVOS_VENDA: Record<string, string> = {
  CONSUMO_INTERNO: "Consumo interno",
  PERDA: "Perda",
  PREMIO: "Prêmio",
  BRINDE: "Brinde/Aniversário",
  OUTROS: "Outros",
};

/** A etiqueta do documento na lista e no detalhe: o motivo, ou "consumo interno". */
export const etiquetaDoMotivo = (v: { consumo_interno?: boolean; motivo?: string | null }) =>
  v.consumo_interno
    ? (MOTIVOS_VENDA[v.motivo || "CONSUMO_INTERNO"] ?? "Consumo interno").toLowerCase()
    : null;

export const CANAIS: Record<string, string> = {
  BALCAO: "balcão",
  SALAO: "salão",
  DELIVERY: "delivery",
  EVENTO: "evento",
};

/**
 * Por que este item não tem custo — dito em português.
 *
 * ⚠️ A origem do custo é o que separa "a ficha diz isto" de "não sabemos": sem
 * a frase, um custo em branco parece defeito da tela quando na verdade é o
 * cadastro que está incompleto, e é lá que alguém precisa ir.
 */
export const ORIGEM_CUSTO: Record<string, string> = {
  ficha: "ficha técnica",
  ficha_parcial: "ficha com insumo sem custo",
  // Um ingrediente é produzido e ainda não foi feito: vale a previsão da ficha dele.
  ficha_provisoria: "ficha técnica, com ingrediente de custo provisório",
  ficha_sem_custo: "a ficha existe, mas nenhum insumo tem custo",
  // 🔑 A ficha em rascunho custeia a venda — antes o item entrava com custo
  // zero e a margem saía alta demais. O rótulo diz que o número ainda pode
  // mudar: a receita não foi homologada.
  ficha_rascunho: "ficha técnica em RASCUNHO",
  ficha_rascunho_parcial: "ficha em RASCUNHO, com insumo sem custo",
  ficha_rascunho_sem_custo: "a ficha em rascunho existe, mas nenhum insumo tem custo",
  kit: "composição do combo",
  kit_parcial: "combo com componente sem custo",
  custo_medio: "custo médio do estoque",
  ultima_compra: "último preço de compra",
  sem_produto: "o item não achou produto no cadastro",
  sem_custo: "o produto não tem ficha técnica",
};

export const dataBr = (d: string | null | undefined) =>
  d ? new Date(d.slice(0, 10) + "T12:00:00").toLocaleDateString("pt-BR") : "—";

/**
 * A hora do cupom, curta.
 *
 * ⚠️ **Nunca "00:00" quando não há hora.** A venda digitada não tem hora
 * nenhuma, e meia-noite é um horário — quem lesse concluiria que a casa vendeu
 * na virada do dia. Sem hora, não se escreve nada.
 */
export const horaBr = (h: string | null | undefined) =>
  h ? String(h).slice(0, 5) : "";

/**
 * Lê a planilha colada (ou o CSV do PDV) e devolve as linhas.
 *
 * Aceita ponto e vírgula, vírgula ou tabulação, e número no formato brasileiro.
 * Mora aqui porque a página de lançamento a usa e a prévia mostra o resultado
 * antes de mandar — quem cola vê o que o sistema entendeu.
 */
export type LinhaPlanilha = {
  codigo: string;
  descricao: string;
  quantidade: number;
  valor_unitario: number;
};

export function lerPlanilha(texto: string): { linhas: LinhaPlanilha[]; erros: string[] } {
  const linhas: LinhaPlanilha[] = [];
  const erros: string[] = [];
  texto
    .split(/\r?\n/)
    .map((l) => l.trim())
    .filter(Boolean)
    .forEach((bruta, i) => {
      const partes = bruta.split(/[;\t]|,(?=\s*[^\d])/).map((p) => p.trim());
      if (partes.length < 3) {
        erros.push(`linha ${i + 1}: esperava código; descrição; quantidade; valor`);
        return;
      }
      const [codigo, descricao, q, v] = [
        partes[0],
        partes[1] ?? "",
        partes[2] ?? "",
        partes[3] ?? "0",
      ];
      const numero = (s: string) => Number(s.replace(/\./g, "").replace(",", ".")) || 0;
      const quantidade = numero(q);
      if (!quantidade) {
        erros.push(`linha ${i + 1}: quantidade inválida (${q})`);
        return;
      }
      linhas.push({ codigo, descricao, quantidade, valor_unitario: numero(v) });
    });
  return { linhas, erros };
}
