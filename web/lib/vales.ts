/**
 * Os vales do Portal de Clientes — parte 1, o cadastro (o modelo do vale).
 *
 * 🔑 Camada de service (regra da casa). A regra mora em `api/services/vales.py`.
 */
import { api } from "@/lib/api";

export type NomeDoCampo = "VALOR" | "CODIGO" | "VALIDADE" | "NOME" | "PARA";

/** Onde uma informação aparece. ⚠️ Posição, largura e letra em % da imagem, nunca em pixel. */
export type CampoNaArte = {
  campo: NomeDoCampo;
  x: number;
  y: number;
  largura: number;
  /** A letra, em % da ALTURA da imagem. */
  tamanho: number;
  cor: string;
  fonte: "SERIFA" | "SEM_SERIFA";
  negrito: boolean;
  alinhamento: "ESQUERDA" | "CENTRO" | "DIREITA";
};

export type Situacao = "VIGENTE" | "FUTURO" | "ENCERRADO" | "INATIVO";

/** O que a tela grava. */
export type ValeModeloDados = {
  nome: string;
  vigencia_de: string;
  vigencia_ate: string | null;
  ativo: boolean;
  largura_mm: number;
  campos: CampoNaArte[];
  /** 171: os valores que se pode emitir, em ordem. */
  valores: number[];
  /** Quantos meses cada vale dura depois do pagamento confirmado. */
  validade_meses: number;
  /** 173: à venda no site (com a venda pelo site ligada em Vales ▸ Venda pelo site). */
  no_site: boolean;
  /** 177: desconto para todos os valores ("vale de R$ 100, pague R$ 90"), em % ou em reais. */
  desconto_tipo: TipoDesconto | null;
  desconto: number | null;
};

export type TipoDesconto = "PERCENTUAL" | "VALOR";

/** Quanto se paga por um vale deste valor com o desconto — a MESMA conta de `services/vales.preco`. */
export function precoComDesconto(valor: number, tipo: TipoDesconto | null, desconto: number | null): number {
  if (!tipo || !desconto) return valor;
  const centavos = Math.round(valor * 100);
  const p = tipo === "PERCENTUAL" ? Math.round((centavos * (100 - desconto)) / 100) : centavos - Math.round(desconto * 100);
  return p > 0 && p < centavos ? p / 100 : valor;
}

export type ValeModelo = ValeModeloDados & {
  id: number;
  /** 177: o preço de cada valor, na mesma ordem (o próprio valor sem desconto). */
  precos: number[];
  imagem_url: string | null;
  imagem_largura: number | null;
  imagem_altura: number | null;
  situacao: Situacao;
};

/** Uma informação que a arte aceita, com o exemplo. Vem do servidor. */
export type OpcaoDeCampo = { campo: NomeDoCampo; rotulo: string; exemplo: string };

export const ROTULO_SITUACAO: Record<Situacao, string> = {
  VIGENTE: "em vigência",
  FUTURO: "começa depois",
  ENCERRADO: "encerrado",
  INATIVO: "inativo",
};

export const LARGURA_PADRAO_MM = 148;
export const VALIDADE_PADRAO_MESES = 6;
export const MAXIMO_DE_VALORES = 12;

export const listar = () => api.get<ValeModelo[]>("/vales/modelos");
export const opcoesDeCampo = () => api.get<OpcaoDeCampo[]>("/vales/modelos/campos");
export const obter = (id: number) => api.get<ValeModelo>(`/vales/modelos/${id}`);
export const criar = (d: ValeModeloDados) => api.post<ValeModelo>("/vales/modelos", d);
export const salvar = (id: number, d: ValeModeloDados) => api.put<ValeModelo>(`/vales/modelos/${id}`, d);
export const excluir = (id: number) => api.delete<{ message: string }>(`/vales/modelos/${id}`);

export function enviarImagem(id: number, arquivo: File) {
  const corpo = new FormData();
  corpo.append("arquivo", arquivo);
  return api.upload<ValeModelo>(`/vales/modelos/${id}/imagem`, corpo);
}

export const imprimirProva = (id: number) => api.abrir(`/vales/modelos/${id}/prova.pdf`);

/** O lugar em que uma informação recém-marcada aparece: uma embaixo da outra, sem se cobrir. */
export const campoNovo = (campo: NomeDoCampo, ordem: number): CampoNaArte => ({
  campo, x: 25, y: 10 + ordem * 16, largura: 50, tamanho: 7, cor: "#2F2A22",
  fonte: "SERIFA", negrito: false, alinhamento: "CENTRO",
});

export function vigenciaEmPalavras(v: Pick<ValeModeloDados, "vigencia_de" | "vigencia_ate">): string {
  const dia = (d: string) => new Date(d + "T12:00").toLocaleDateString("pt-BR");
  return v.vigencia_ate ? `${dia(v.vigencia_de)} a ${dia(v.vigencia_ate)}` : `desde ${dia(v.vigencia_de)}, sem prazo`;
}

/** Quantos pontos por polegada a arte tem no papel: abaixo de 150, a impressão perde nitidez. */
export const pontosPorPolegada = (pixels: number, mm: number) => Math.round(pixels / (mm / 25.4));
