import { api } from "./api";

/**
 * 🔑 O espelho do PDV (migração 225, 15/12/2026, pedido do dono): o menu PDV, a ponte entre o Botané e o PDV Legal.
 * SÓ LEITURA no PDV — "Puxar" lê lá e guarda aqui. Nada é enviado.
 */
export type RecursoPdv = {
  grupo: "produto" | "preco" | "financeiro" | "operacao";
  grupo_nome: string;
  recurso: string;
  titulo: string;
  escopo: "conta" | "filial";
  explica: string;
  puxado_em: string | null;
  registros: number | null;
  erro: string | null;
  campos: number | null;
};
export type CampoRaioX = {
  preenchidos: number; zerados: number; distintos: number; exemplo: string | null; tipo: string | null;
};
export type RegistroPdv = {
  codigo: string; nome: string | null; ativo: boolean | null; dados: Record<string, unknown>;
  id_produto?: number | null; preco_botane?: string | number | null; diferente?: boolean;
};
export type RegistrosPdv = {
  recurso: Omit<RecursoPdv, "puxado_em" | "registros" | "erro" | "campos">;
  puxado_em: string | null; erro: string | null; campos: Record<string, CampoRaioX>;
  total: number; itens: RegistroPdv[];
};
export type CampoModelo = { nome: string; descricao: string; tipo: string; info: string; modelo: string | null };
export type ModeloPdv = {
  rota: string; erro: string | null; lido_em: string;
  campos: { secoes?: Record<string, CampoModelo[]>; submodelos?: Record<string, CampoModelo[]> };
};

export const visaoPdv = () =>
  api.get<{ recursos: RecursoPdv[]; grupos: Record<string, string>; pdv_na_loja: boolean }>("/pdv/espelho");

export const registrosPdv = (recurso: string, o: { busca?: string; soDiferentes?: boolean; deslocamento?: number } = {}) => {
  const q = new URLSearchParams({ limite: "100", deslocamento: String(o.deslocamento ?? 0) });
  if (o.busca?.trim()) q.set("busca", o.busca.trim());
  if (o.soDiferentes) q.set("so_diferentes", "true");
  return api.get<RegistrosPdv>(`/pdv/espelho/${recurso}?${q}`);
};

export const puxarRecursoPdv = (recurso: string) =>
  api.post<{ recurso: string; registros: number; erro: string | null; message: string }>(
    `/pdv/espelho/${recurso}/puxar`);

export const modelosPdv = () => api.get<{ itens: ModeloPdv[]; rotas: string[] }>("/pdv/espelho/modelos");

export const lerModelosPdv = (inicio: number) =>
  api.post<{ lidas: number; erros: number; message: string; proximo: number | null; total: number }>(
    `/pdv/espelho/modelos/ler?inicio=${inicio}&quantos=4`);

export const quandoPdv = (iso: string | null) =>
  iso ? new Date(iso).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }) : "—";

/** 🔑 226 (15/12/2026): o perfil tributário — uma combinação de impostos da tabela de preço do PDV. */
export type PerfilTributario = {
  id: number; nome: string; cfop: string | null; csosn: string | null; cst: string | null; icms: string | null;
  pis_cofins: string | null; servico: string | null; reforma: Record<string, unknown> | null; ativo: boolean;
  puxado_em: string | null; produtos: number; produtos_ativos: number; descricoes: Record<string, string | null>;
};
export type ResumoPerfis = {
  perfis: number; puxado_em: string | null; com_perfil: number; sem_perfil: number; tabela_puxada_em: string | null;
};
export const listarPerfisTributarios = () =>
  api.get<{ itens: PerfilTributario[]; resumo: ResumoPerfis }>("/pdv/perfis-tributarios");
export const montarPerfisTributarios = () =>
  api.post<{ message: string; perfis: number; novos: number; vinculados: number; mudaram: number; conflitos: number }>(
    "/pdv/perfis-tributarios/montar");
export const renomearPerfilTributario = (id: number, nome: string) =>
  api.put<{ message: string }>(`/pdv/perfis-tributarios/${id}`, { nome });

// ------------------------------------------------------------ preparo do envio (227, 15/12/2026)
export type CampoCaixa = { chave: string; rotulo: string; tipo?: string; explica: string; do_produto?: boolean };
export type ValoresCaixa = Record<string, boolean | number | string | null>;
export type PadroesPdv = {
  valores: ValoresCaixa; atualizado_em: string | null; campos: CampoCaixa[];
  sugestao: Record<string, { valor: boolean | number | string; de: number; total: number }>;
};
export const padroesPdv = () => api.get<PadroesPdv>("/pdv/padroes");
export const gravarPadroesPdv = (valores: ValoresCaixa) =>
  api.put<{ message: string; valores: ValoresCaixa }>("/pdv/padroes", { valores });

export type ImpressoraPdv = { codigo: string; nome: string; kds: boolean };
export type SetorImpressora = {
  id: number; nome: string; ativo: boolean; codigo_pdv: string | null; impressora: string | null;
  produtos: number; no_pdv: number; sugestao: { codigo: string; nome: string; de: number; total: number } | null;
};
export const setoresImpressoras = () =>
  api.get<{ impressoras: ImpressoraPdv[]; setores: SetorImpressora[] }>("/pdv/setores-impressoras");
export const definirImpressoraDoSetor = (id: number, codigo: string | null) =>
  api.put<{ message: string }>(`/pdv/setores/${id}/impressora`, { codigo });

export type ProntoPdv = {
  id_produto: number; pronto: boolean; faltam: number; ja_no_pdv: boolean;
  itens: { chave: string; rotulo: string; ok: boolean; detalhe: string }[];
  caixa: Record<string, boolean>; padroes: ValoresCaixa; campos_caixa: CampoCaixa[];
};
export const prontoParaOPdv = (idProduto: number) => api.get<ProntoPdv>(`/pdv/pronto/${idProduto}`);
export const gravarCaixaDoProduto = (idProduto: number, valores: Record<string, boolean | null>) =>
  api.put<{ message: string }>(`/pdv/produtos/${idProduto}/caixa`, { valores });

// ------------------------------------------------------------ a aba PDV do produto (16/12/2026)
export type LinhaDaLojaNoPdv = {
  id_unidade: number; loja: string; tem_linha: boolean; valor: number | null; pausado: boolean;
  cfop: string | null; csosn: string | null; cst: string | null; icms: string | number | null;
  pis_cofins: string | null; servico: string | null;
  /** O grupo tributário cujos impostos batem com a linha (a API do PDV não diz o grupo). */
  grupo: { id: number; nome: string } | null; grupo_difere: boolean;
};
export type ItemNoPdv = {
  codigo: string; principal: boolean; no_espelho: boolean; ativo: boolean | null;
  codigo_venda: number | null; descricao: string | null; grupo_produto: string | null;
  impressora: string | number | null; unidade: string | null; ncm: string | null; cest: string | null;
  lojas: LinhaDaLojaNoPdv[];
};
export type ProdutoNoPdv = {
  id_produto: number; vai_ao_pdv: boolean; envio_ligado: boolean; travados: string[];
  grupo_do_produto: string | null; puxado_em: string | null; itens: ItemNoPdv[]; aviso_grupo: string;
};
export const produtoNoPdv = (idProduto: number) => api.get<ProdutoNoPdv>(`/pdv/produtos/${idProduto}/no-pdv`);

// ------------------------------------------------------------ NCM / CEST e modificadores (229, 15/12/2026)
export type NcmItem = { codigo: string; descricao: string; completa: string };
export type CestItem = { codigo: string; ncm: string; descricao: string };
export type ConferenciaFiscal = { ncm: NcmItem | null; cest: CestItem | null; avisos: string[]; cests_sugeridos: CestItem[] };
export const buscarNcm = (busca: string) =>
  api.get<{ itens: NcmItem[] }>(`/fiscal/ncm?busca=${encodeURIComponent(busca)}`);
export const conferirFiscal = (ncm: string, cest: string) =>
  api.get<ConferenciaFiscal>(`/fiscal/conferir?ncm=${encodeURIComponent(ncm)}&cest=${encodeURIComponent(cest)}`);

export type GrupoComparado = {
  grupo: string; situacao: "igual" | "diferente" | "criar" | "ligar"; diferencas: string[]; observacao: boolean;
  opcoes: number;
};
export type ProdutoComparado = {
  id_produto: number; codigo_pdv: string; nome: string; ativo: boolean | null;
  estado: "faltando" | "diferente" | "igual"; grupos: GrupoComparado[]; so_no_botane: string[];
};
export type ComparacaoModificadores = {
  resumo: { produtos_pdv: number; sem_vinculo: number; iguais: number; faltando: number; diferentes: number;
    grupos_a_criar: number; grupos_a_ligar: number };
  produtos: ProdutoComparado[]; sem_vinculo: { codigo_pdv: string; nome: string; grupos: string[] }[];
  puxado_em: string | null;
};
export const compararModificadores = () => api.get<ComparacaoModificadores>("/pdv/modificadores/comparar");
export const importarModificadores = (gravar: boolean) =>
  api.post<{ criados: number; ligados: number; produtos: number; pulados: string[]; message: string }>(
    `/pdv/modificadores/importar?gravar=${gravar}`, {});
export type CompletarFiscal = {
  ncm: number; cest: number; total_divergentes: number; gravado: boolean; message: string;
  divergentes: { id_produto: number; nome: string; campo: string; aqui: string; pdv: string }[];
};
export const completarFiscal = (gravar: boolean) =>
  api.post<CompletarFiscal>(`/pdv/fiscal/completar?gravar=${gravar}`, {});
