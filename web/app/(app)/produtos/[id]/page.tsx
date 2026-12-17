"use client";

import Traducoes from "@/components/traducoes";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { api, ErroApi, unidadeAtual, urlArquivo } from "@/lib/api";
import { useAviso } from "@/components/aviso-flutuante";
import { useSessao } from "@/lib/sessao";
import {
  Categoria,
  CategoriaPdv,
  explicacaoDoTipo,
  Fornecedor,
  listarCategoriasPdv,
  listarDescricoesDeTipo,
  Local,
  reais,
  Setor,
  TipoDescricao,
  TIPOS_PRODUTO,
  UnidadeMedida,
} from "@/lib/cadastros";
import { listarPerfisTributarios, type PerfilTributario } from "@/lib/pdv-espelho";
import BotaoExportar from "@/components/exportar";
import {
  Aviso,
  Campo,
  CampoMoeda,
  Carregando,
  Cartao,
  Confirmacao,
  Vazio,
} from "@/components/ui";
import { moedaParaNumero, numeroParaMoeda, plural, qtd } from "@/lib/numeros";
import BuscaCadastro from "@/components/busca-cadastro";
import { fonteFornecedores, ItemBusca } from "@/lib/busca-cadastro";
import BensDoProduto from "./bens";
import CodigosDoProduto, { CodigoExterno } from "./codigos";
import CardapioVivoDoProduto from "./cardapio-vivo";
import EntregaDoProduto from "./entrega";
import ComposicaoKit from "./kit";
import CustoDoProduto from "./custo";
import FichaDoProdutoResumo from "./ficha";
import LocaisDoProduto from "./locais";
import UnidadesDeCompra from "./unidades";
import MovimentacaoDoProduto from "./movimentacao";
import ValidadesDoProduto from "./validades";
import Vincular from "./vincular";
import ResumoDoProduto from "./resumo";
import ProntoParaOPdv from "./pronto-pdv";
import NoPdv from "./no-pdv";
import NcmCest from "./ncm-cest";
import Voltar from "@/components/voltar";
import { RodapeSalvar } from "@/components/rodape-salvar";
import { PartesQueGravam, useRegistroDePartes } from "@/components/partes-que-gravam";

type VinculoFornecedor = {
  id_fornecedor: number;
  fornecedor?: string;
  codigo_no_fornecedor: string | null;
  embalagem: string | null;
  fator: number;
  ultimo_preco: number | null;
  preferencial: boolean;
};

type Form = {
  codigo: string;
  nome: string;
  nome_curto: string;
  tipo: string;
  id_categoria: string;
  /** 224: o grupo do cardápio do PDV — não é a categoria daqui. */
  id_pdv_categoria: string;
  /** 226: o perfil tributário puxado do PDV (CFOP, CSOSN, CST…). */
  id_perfil_tributario: string;
  id_setor: string;
  producao_propria: boolean;
  modo_producao: string;
  controla_estoque: boolean;
  um_estoque: string;
  um_compra: string;
  fator_compra: string;
  id_local_padrao: string;
  id_local_venda: string;
  /** 🔑 Quem PRODUZ (137). Vazio = o setor do produto. */
  id_setor_producao: string;
  perecivel: boolean;
  validade_dias: string;
  controla_lote: boolean;
  integrado_pdv: boolean;
  controla_validade: boolean;
  estoque_minimo: string;
  estoque_maximo: string;
  ncm: string;
  cest: string;
  marca: string;
  peso_liquido: string;
  peso_bruto: string;
  codigo_barras: string;
  observacao: string;
  /** 🔑 O nome como o CLIENTE lê. Vazio = usa o nome do cadastro. */
  nome_catalogo: string;
  /** 🔑 O que o CLIENTE lê sobre o produto — não é a `observacao`, que é
   *  recado interno. Ver a aba Catálogo. */
  informacao_adicional: string;
  preco_venda: string;
  /** 🔑 194: o caixa digita o valor na hora (entrega, vale-presente) — sem preço a cobrar aqui. */
  preco_no_caixa: boolean;
  /** 🔑 198: serviço que é a taxa de entrega — ganha a aba Entrega (cidades e bairros por loja). */
  taxa_entrega: boolean;
  status: string;
  ativo: boolean;
};

const VAZIO: Form = {
  codigo: "", nome: "", nome_curto: "", tipo: "INSUMO", id_categoria: "", id_pdv_categoria: "", id_perfil_tributario: "", id_setor: "",
  producao_propria: false, modo_producao: "PARA_ESTOQUE", controla_estoque: true, um_estoque: "", um_compra: "",
  fator_compra: "1", id_local_padrao: "", id_local_venda: "", id_setor_producao: "", perecivel: false, validade_dias: "", controla_lote: false,
  integrado_pdv: false,
  controla_validade: false, estoque_minimo: "", estoque_maximo: "", ncm: "",
  cest: "", marca: "", peso_liquido: "", peso_bruto: "",
  codigo_barras: "", observacao: "", nome_catalogo: "", informacao_adicional: "",
  preco_venda: "", preco_no_caixa: false, taxa_entrega: false, status: "ATIVO", ativo: true,
};

const num = (v: string) => (v.trim() === "" ? null : Number(v.replace(",", ".")));
const texto = (v: string) => (v.trim() === "" ? null : v.trim());

const FORNECEDORES = fonteFornecedores();

export default function FormularioProduto() {
  const [vinculando, setVinculando] = useState(false);
  const aviso = useAviso();
  const { id } = useParams<{ id: string }>();
  const novo = id === "novo";
  const router = useRouter();
  const { pode, eu } = useSessao();
  // 🔑 O preço por loja só faz sentido com mais de uma: com uma só, "da casa"
  // e "desta loja" são a mesma coisa, e o bloco seria ruído.
  const variasLojas = (eu?.unidades.length ?? 0) > 1;
  /** Qual aba está aberta. Ver a nota do seletor lá embaixo. */
  const [aba, setAba] = useState<
    "principal" | "fornecedores" | "vinculados" | "estoque" | "movimentacao" | "catalogo" | "entrega" | "pdv"
  >("principal");
  // 🔑 **O endereço pode pedir a aba** (`?aba=estoque`): é como Etiquetas →
  // Configuração leva direto às validades do produto, sem a pessoa procurar em
  // qual aba elas ficaram. ⚠️ Lido uma vez, na montagem — depois quem manda é o
  // clique; e só aceita aba que existe.
  useEffect(() => {
    const pedida = new URLSearchParams(window.location.search).get("aba");
    if (pedida === "fornecedores" || pedida === "vinculados" || pedida === "estoque"
        || pedida === "movimentacao" || pedida === "entrega" || pedida === "catalogo" || pedida === "pdv") {
      setAba(pedida);
    }
  }, []);
  /**
   * A foto fica FORA do formulário, e não é descuido.
   *
   * ⚠️ **Ela viaja por rota própria**, `POST /produtos/{id}/foto`, que é
   * multipart. O formulário é JSON e salva inteiro a cada correção; uma imagem
   * dentro dele faria quem só arruma o preço carregar megabytes sem saber por
   * quê. E, como a nota da fusão logo abaixo, o que é leitura não entra em `f`:
   * entraria no PUT de volta.
   */
  const [foto, setFoto] = useState<{ url: string; nome: string | null } | null>(null);
  const [enviandoFoto, setEnviandoFoto] = useState(false);
  const seletorDaFoto = useRef<HTMLInputElement>(null);
  /**
   * O código deste produto no PDV.
   *
   * ⚠️ **Fica FORA do formulário, pela mesma razão do `absorvidoPor` logo
   * acima**: é leitura, não edição. Quem escreve `codigo_pdv` é a importação do
   * cardápio e as rotas do Vincular — entrar em `f` faria a tela mandá-lo de
   * volta no PUT, e um campo que a tela não edita não deve viajar no salvar.
   */
  const [codigoPdv, setCodigoPdv] = useState<string | null>(null);
  const [precoLoja, setPrecoLoja] = useState("");
  // 1.5.09: o preço daqui que está gravado — o Salvar do rodapé só o regrava se mudou.
  const [precoLojaGravado, setPrecoLojaGravado] = useState("");
  // 🔑 1.5.09 (dono: "um salvar por página, inclusive como fez o produto"): as partes das abas que gravam por rota
  // própria (unidades, validades, códigos, custo, kit, entrega) se inscrevem aqui, e o Salvar do rodapé grava todas.
  const { registro: registroDePartes, alteradas: partesAlteradas, salvarPartes } = useRegistroDePartes();
  const [precoCasa, setPrecoCasa] = useState<number | null>(null);
  /**
   * 🔑 **Com UMA loja só, o campo edita o preço que VALE** (09/09/2026,
   * relatado pelo dono: *"no grid aparece o preço de venda, mas ao consultar o
   * produto o preço está vazio; este produto veio do PDV"*).
   *
   * O preço tem dois donos possíveis: o da casa (`id_unidade` nulo) e o da
   * loja. O que vem do PDV nasce **da loja**, de propósito — `tabelapreco` é
   * por filial. O grid mostra o resolvido (loja primeiro); o formulário mostra
   * só o da casa. E o bloco "Preço nesta loja" só aparece para quem tem mais de
   * uma loja. Resultado com uma loja: o preço ficava **invisível e não
   * editável** — 637 produtos do PDV na base de teste.
   *
   * ⚠️ **Nada muda com VÁRIAS lojas.** Lá a separação tem razão de ser: editar
   * um produto numa filial não pode gravar o preço dela como o da casa. Aqui,
   * "casa" e "loja" são a mesma coisa para quem olha.
   *
   * ⚠️ Grava de volta no MESMO dono de onde veio: preço que nasceu da loja
   * continua na loja. Escrevê-lo na casa criaria uma segunda linha vigente e a
   * loja continuaria mandando — o número editado não teria efeito nenhum.
   */
  const [precoEhDaLoja, setPrecoEhDaLoja] = useState(false);
  const [salvandoPreco, setSalvandoPreco] = useState(false);
  const enviaAoPdv = !!eu?.enviar_ao_pdv;
  const podeEditar = pode("cadastros.produtos");

  const [f, setF] = useState<Form>(VAZIO);
  // 🔑 (175) `?nome=` já preenche o nome do produto NOVO: é como o item sem cadastro (inventário e ordem de
  // compra) abre o cadastro com a descrição que a pessoa escreveu. ⚠️ Lido uma vez, na montagem.
  useEffect(() => {
    if (!novo) return;
    const nome = new URLSearchParams(window.location.search).get("nome")?.trim();
    if (nome) setF((a) => ({ ...a, nome: nome.slice(0, 160) }));
  }, [novo]);

  /**
   * **Este produto vai ao balcão?**
   *
   * 🔑 **Pedido do dono (22/09/2026):** *"disponibiliza somente esta aba para
   * produtos que são utilizados no PDV."*
   *
   * ⚠️ **Não basta `integrado_pdv`, e a diferença custa caro.** Aquela marca é
   * sobre ESCRITA — se o Botané deve criar ou atualizar o produto lá. Um
   * produto com `codigo_pdv` preenchido e a marca DESLIGADA é um estado
   * legítimo e comum: *veio do PDV e a casa não quer que o Botané mexa*. Ele é
   * vendido no balcão todo dia. Cortar por `integrado_pdv` esconderia a aba
   * justamente dos itens que a casa mais vende.
   * 🔑 Então são os dois caminhos: **marcado** (existe lá, ou está na fila para
   * ser criado) **ou com código** (veio de lá). Ver `docs/memoria/vendas.md`.
   */
  const vaiAoPdv = f.integrado_pdv || !!codigoPdv;
  /** 16/12/2026: os campos do PDV só se editam com o envio ligado — senão vale o que está lá. */
  const podeEditarPdv = podeEditar && enviaAoPdv;
  /**
   * 🔑 **A aba Catálogo pede TRÊS coisas ao mesmo tempo**: a casa usar Reservas
   * (`parametros.reservas_ligado`, a mesma porta do menu), o produto já existir
   * — a foto sobe por rota própria e precisa de um id — e ele ir ao balcão.
   */
  const temCatalogo = !!eu?.reservas_ligado && !novo && vaiAoPdv;
  const [vinculos, setVinculos] = useState<VinculoFornecedor[]>([]);
  const [categorias, setCategorias] = useState<Categoria[]>([]);
  // 🔑 224 (15/12/2026): os grupos do cardápio do PDV (Tabelas de apoio ▸ Categorias do PDV).
  const [categoriasPdv, setCategoriasPdv] = useState<CategoriaPdv[]>([]);
  const [perfisTrib, setPerfisTrib] = useState<PerfilTributario[]>([]);
  const [setores, setSetores] = useState<Setor[]>([]);
  // A explicação de cada tipo, editada em Tabelas de apoio ▸ Descrições (133).
  const [descTipos, setDescTipos] = useState<TipoDescricao[]>([]);
  const [ums, setUms] = useState<UnidadeMedida[]>([]);
  const [fornecedores, setFornecedores] = useState<Fornecedor[]>([]);
  const [locais, setLocais] = useState<Local[]>([]);
  // 🔑 As prateleiras escolhidas na tela de CRIAR. Sem id não há para onde
  // gravar, então ficam aqui e sobem logo depois do `POST /produtos` — mesmo
  // caminho da foto da ficha.
  const [locaisPendentes, setLocaisPendentes] = useState<number[]>([]);
  const [carregando, setCarregando] = useState(!novo);
  const [salvando, setSalvando] = useState(false);
  const [erro, setErro] = useState("");
  /**
   * 🔑 **O erro do CAMPO, no campo** (15/09/2026, protótipo aprovado).
   * O nome era validado pelo `required` do navegador, e isso significa o balão
   * CINZA DO CHROME — a mesma caixa que o resto do sistema já parou de usar
   * (ver `Confirmacao`): fonte de sistema, texto que ninguém escolheu, e some
   * sozinha ao clicar em qualquer lugar. Agora a regra é nossa, a frase é
   * nossa, e ela fica onde o olho já está: embaixo do campo.
   */
  const [erroNome, setErroNome] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([
      api.get<Categoria[]>("/categorias"),
      api.get<Setor[]>("/setores"),
      api.get<UnidadeMedida[]>("/unidades-medida"),
      api.get<Fornecedor[]>("/fornecedores?so_fornecedores=true"),
      api.get<Local[]>("/locais"),
    ])
      .then(([c, s, u, fo, lo]) => {
        setCategorias(c);
        setSetores(s);
        setUms(u);
        setFornecedores(fo);
        setLocais(lo);
      })
      .catch((e) => setErro(e.message));
    // ⚠️ Por fora do `Promise.all`: a dica é conforto, e base sem a rota (ou sem a
    // migração 133) não pode derrubar o cadastro inteiro — cai na ajuda do código.
    listarDescricoesDeTipo().then(setDescTipos).catch(() => setDescTipos([]));
    // ⚠️ Também por fora: sem a permissão (ou sem a 224) o campo some, e o cadastro segue.
    listarCategoriasPdv().then((r) => setCategoriasPdv(r.itens)).catch(() => setCategoriasPdv([]));
    listarPerfisTributarios().then((r) => setPerfisTrib(r.itens)).catch(() => setPerfisTrib([]));
  }, []);

  // 🔑 Os códigos de fora que caem neste produto — o de-para que a fusão e o
  // vínculo de nota criaram. Guardado à parte do formulário porque não é campo
  // do cadastro: é o que o mundo lá fora chama este produto.
  const [codigos, setCodigos] = useState<CodigoExterno[]>([]);
  const [recarga, setRecarga] = useState(0);

  /**
   * 🔑 **A previa da troca de unidade, ao vivo** (09/09/2026, relato do dono:
   * "conforme vou mexendo no fator de conversao o custo nao e ajustado em tempo
   * real"). Trocar a unidade CONVERTE o custo no servidor — e o numero so
   * aparecia depois de gravar, quando ja nao havia volta.
   *
   * ⚠️ Aconteceu com uma caixa de 1.000 unidades a R$ 33,99: um fator
   * invertido dividiu por mil, o custo virou R$ 0,03 e nada avisou.
   * ⚠️ **E o mesmo engano ao contrario multiplica** (12/09/2026, pedido do
   * dono): o custo que dispara nao some da vista como o zero, mas contamina
   * toda ficha que usa o insumo. `custo_salto` diz de que lado foi.
   */
  const [previaUnidade, setPreviaUnidade] = useState<{
    muda: boolean;
    pode: boolean;
    motivo?: string;
    /** "zera", "dispara" ou nulo — o custo dando um salto de ordem de grandeza
     *  num dos dois sentidos. Os dois pedem confirmação. */
    custo_salto?: "zera" | "dispara" | null;
    /** 🔑 O fator veio de uma SUPOSIÇÃO: o cadastro nada sabia sobre a unidade
     *  antiga (UN), e quem respondeu foi a embalagem que a pessoa acabou de
     *  informar. Pede o mesmo sim explícito do salto — `custo_referencia` não
     *  tem tela de edição, e a conversão não se desfaz. */
    supondo?: boolean;
    origem_do_fator?: string;
    resumo?: string;
    conversoes?: { campo: string; de: number; para: number }[];
    /** 🔑 O sistema NÃO sabe a relação entre as duas unidades e está
     *  perguntando (19/09/2026, pedido do dono: *"abrir uma tela para
     *  conversão, exemplo: cada UN vale 2 KG"*). KG→G ele resolve sozinho, pela
     *  grandeza; UN→KG ninguém resolve sem alguém dizer. */
    precisa_fator?: boolean;
    pergunta?: string;
    de?: string;
    para?: string;
    /** O saldo que vai virar, prateleira por prateleira. É o que faz a troca
     *  deixar de ser um salto no escuro: "10 KG viram 10.000 G", escrito. */
    saldo?: { loja: string; local: string; de: number; para: number; valor: number }[];
    /** Quantas prateleiras têm saldo — vem nos DOIS ramos, o que pergunta o
     *  fator e o que já planeja a conversão. */
    prateleiras?: number;
    saldo_total?: number;
    movimentos?: number;
  } | null>(null);
  /** O que a pessoa respondeu a "quantos KG vale 1 UN?". */
  const [fatorTroca, setFatorTroca] = useState("");
  const [confirmandoCusto, setConfirmandoCusto] = useState(false);
  /**
   * 🔑 **Quem absorveu este cadastro numa fusão** (13/09/2026, relato do dono:
   * *"os produtos que foram vinculados e desativados, acredito que eles não
   * poderiam ser ativados novamente, ou pelo menos um aviso"*).
   *
   * ⚠️ **Fica FORA do formulário** porque é leitura, não edição: entrar em `f`
   * faria a tela mandá-lo de volta no PUT, e ponteiro de fusão não se digita.
   */
  const [absorvidoPor, setAbsorvidoPor] = useState<{ nome: string; codigo: string } | null>(
    null,
  );
  const [confirmandoReativacao, setConfirmandoReativacao] = useState("");

  /**
   * Troca a foto do produto.
   *
   * ⚠️ **O seletor é limpo no fim, sempre.** Sem isso, escolher o MESMO arquivo
   * de novo — depois de um erro, que é justamente quando se tenta de novo — não
   * dispara `change`, e a tela fica parecendo travada.
   */
  async function enviarFoto(arquivo: File | undefined) {
    if (!arquivo) return;
    setEnviandoFoto(true);
    try {
      const corpo = new FormData();
      corpo.append("arquivo", arquivo);
      const r = await api.upload<{ foto_url: string; foto_nome: string | null }>(
        `/produtos/${id}/foto`, corpo);
      setFoto({ url: r.foto_url, nome: r.foto_nome });
      aviso.sucesso("Foto atualizada.");
    } catch (err) {
      aviso.erro(err instanceof ErroApi ? err.message : "Não foi possível enviar a imagem");
    } finally {
      setEnviandoFoto(false);
      if (seletorDaFoto.current) seletorDaFoto.current.value = "";
    }
  }

  async function removerFoto() {
    try {
      await api.delete(`/produtos/${id}/foto`);
      setFoto(null);
      aviso.sucesso("Foto removida.");
    } catch (err) {
      aviso.erro(err instanceof ErroApi ? err.message : "Não foi possível remover");
    }
  }

  // ⚠️ **Tirar o produto do PDV com a aba Catálogo ABERTA deixava a tela em
  // branco**: o painel deixa de ser desenhado e o `aba` continua apontando para
  // ele. Volta para a Principal, que é de onde a pessoa acabou de mexer.
  useEffect(() => {
    if (!temCatalogo && aba === "catalogo") setAba("principal");
  }, [temCatalogo, aba]);
  // A aba PDV (16/12/2026) só existe para o produto que vai ao PDV: desmarcou, volta à Principal.
  useEffect(() => {
    if (!carregando && !vaiAoPdv && aba === "pdv") setAba("principal");
  }, [carregando, vaiAoPdv, aba]);

  useEffect(() => {
    if (novo) return;
    api
      .get<Record<string, unknown>>(`/produtos/${id}`)
      .then((p) => {
        setCodigos((p.codigos_externos as CodigoExterno[]) ?? []);
        setF({
          ...VAZIO,
          ...Object.fromEntries(
            Object.entries(VAZIO).map(([k, padrao]) => {
              const v = p[k as keyof typeof p];
              if (typeof padrao === "boolean") return [k, !!v];
              return [k, v === null || v === undefined ? "" : String(v)];
            }),
          ),
        } as Form);
        setVinculos((p.fornecedores as VinculoFornecedor[]) ?? []);
        setFoto(
          p.foto_url
            ? { url: String(p.foto_url), nome: (p.foto_nome as string) ?? null }
            : null,
        );
        setCodigoPdv(p.codigo_pdv ? String(p.codigo_pdv) : null);
        setAbsorvidoPor(
          p.fundido_em
            ? {
                nome: String(p.fundido_em_nome ?? "outro cadastro"),
                codigo: String(p.fundido_em_codigo ?? "?"),
              }
            : null,
        );
        // ⚠️ Com VÁRIAS lojas o campo mostra o preço DA CASA, não o resolvido:
        // senão, editar um produto numa filial que cobra diferente gravaria o
        // preço dela como se fosse o da casa. Com uma loja só, essa distinção
        // não existe para quem olha — e esconder o preço da loja deixava o
        // campo vazio num produto que o grid mostra com preço. Ver
        // `precoEhDaLoja`.
        const casa = p.preco_casa as number | null;
        const daLoja = p.preco_loja as number | null;
        setPrecoCasa(casa ?? null);
        setPrecoLoja(numeroParaMoeda(daLoja));
        setPrecoLojaGravado(numeroParaMoeda(daLoja));
        const umaLojaSo = (eu?.unidades.length ?? 0) <= 1;
        const daLojaVale = umaLojaSo && daLoja !== null && daLoja !== undefined;
        setPrecoEhDaLoja(daLojaVale);
        const noCampo = daLojaVale ? daLoja : casa;
        setF((atual) => ({
          ...atual,
          preco_venda: numeroParaMoeda(noCampo),
        }));
      })
      .catch((e) => setErro(e.message))
      .finally(() => setCarregando(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id, novo, recarga, eu?.unidades.length]);

  // ⚠️ So depois de a tela ter carregado, e so quando a unidade REALMENTE
  // mudou: pedir a previa a cada tecla do nome seria ruido no servidor.
  useEffect(() => {
    if (novo || carregando || !f.um_estoque) {
      setPreviaUnidade(null);
      return;
    }
    let valeu = true;
    const q = new URLSearchParams({ um_estoque: f.um_estoque });
    if (f.um_compra) q.set("um_compra", f.um_compra);
    if (f.fator_compra) q.set("fator_compra", f.fator_compra.replace(",", "."));
    // ⚠️ O que a pessoa digitou entra na PRÓPRIA prévia: é assim que ela vê
    // "10 UN viram 20 KG" enquanto ajusta o número, e não depois de gravar.
    if (fatorTroca.trim()) q.set("fator", fatorTroca.replace(",", "."));
    const t = setTimeout(() => {
      api
        .get<typeof previaUnidade>(`/produtos/${id}/troca-de-unidade?${q}`)
        .then((r) => valeu && setPreviaUnidade(r))
        .catch(() => valeu && setPreviaUnidade(null));
    }, 400);
    return () => {
      valeu = false;
      clearTimeout(t);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id, novo, carregando, f.um_estoque, f.um_compra, f.fator_compra, fatorTroca]);

  async function salvarPrecoDaLoja(valor: number | null) {
    setSalvandoPreco(true);
    try {
      const r = await api.put<{ message: string }>(`/produtos/${id}/preco-loja`, {
        preco_venda: valor,
      });
      setPrecoLoja(numeroParaMoeda(valor));
      setPrecoLojaGravado(numeroParaMoeda(valor));
      aviso.sucesso(r.message);
      return true;
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível salvar o preço");
      return false;
    } finally {
      setSalvandoPreco(false);
    }
  }

  function set<K extends keyof Form>(campo: K, valor: Form[K]) {
    setF((atual) => {
      const proximo = { ...atual, [campo]: valor };
      // Produção própria só existe em produzido/kit — o servidor recusa o resto.
      if (campo === "tipo" && !["PRODUZIDO", "KIT"].includes(String(valor))) {
        proximo.producao_propria = false;
      }
      if (campo === "producao_propria" && valor === true && !["PRODUZIDO", "KIT"].includes(atual.tipo)) {
        proximo.tipo = "PRODUZIDO";
      }
      return proximo;
    });
  }

  async function salvar(e: FormEvent, confirmado = false, reativacaoOk = false) {
    e.preventDefault();
    // 🔑 **Pergunta ANTES de gravar quando o custo da um salto** — para
    // qualquer um dos dois lados. O servidor tambem recusa sem confirmacao:
    // esta janela existe para a pessoa ver os dois numeros e responder, nao
    // para ser a unica guarda.
    if (!confirmado && previaUnidade?.muda
        && (previaUnidade.custo_salto || previaUnidade.supondo)) {
      setConfirmandoCusto(true);
      return;
    }
    // ⚠️ **Antes de qualquer coisa, e ANTES de marcar "salvando".** Marcar o
    // trabalho e desistir em seguida deixaria o botão piscando sem motivo.
    const nome = f.nome.trim();
    if (nome.length < 2) {
      setErroNome(
        nome ? "O nome precisa de pelo menos duas letras." : "O produto precisa de um nome.",
      );
      // O foco vai para o campo: quem errou tem de poder corrigir sem procurar.
      document.getElementById("campo-nome")?.focus();
      return;
    }
    setErroNome(null);
    setSalvando(true);
    setErro("");
    const corpo = {
      codigo: texto(f.codigo),
      nome: f.nome.trim(),
      nome_curto: texto(f.nome_curto),
      tipo: f.tipo,
      id_categoria: num(f.id_categoria),
      id_pdv_categoria: num(f.id_pdv_categoria),
      id_perfil_tributario: num(f.id_perfil_tributario),
      id_setor: num(f.id_setor),
      producao_propria: f.producao_propria,
      modo_producao: f.modo_producao,
      controla_estoque: f.controla_estoque,
      um_estoque: texto(f.um_estoque),
      um_compra: texto(f.um_compra),
      fator_compra: num(f.fator_compra) ?? 1,
      id_local_padrao: num(f.id_local_padrao),
      // ⚠️ Vazio vai como NULO: "não escolhi" é diferente de "o local zero", e é
      // o nulo que faz a venda continuar no local de estoque.
      id_local_venda: num(f.id_local_venda),
      id_setor_producao: num(f.id_setor_producao),
      perecivel: f.perecivel,
      validade_dias: num(f.validade_dias),
      controla_lote: f.controla_lote,
      controla_validade: f.controla_validade,
      integrado_pdv: f.integrado_pdv,
      preco_no_caixa: f.preco_no_caixa,
      // 198: só serviço pode ser a taxa de entrega.
      taxa_entrega: f.tipo === "SERVICO" && f.taxa_entrega,
      estoque_minimo: num(f.estoque_minimo),
      estoque_maximo: num(f.estoque_maximo),
      ncm: texto(f.ncm),
      cest: texto(f.cest),
      marca: texto(f.marca),
      peso_liquido: num(f.peso_liquido),
      peso_bruto: num(f.peso_bruto),
      codigo_barras: texto(f.codigo_barras),
      observacao: texto(f.observacao),
      nome_catalogo: texto(f.nome_catalogo),
      informacao_adicional: texto(f.informacao_adicional),
      // ⚠️ Preço que veio da LOJA não sai no corpo do produto: ele é gravado
      // logo abaixo, pela rota da loja. Mandá-lo aqui abriria uma linha
      // vigente da CASA — e a da loja continuaria mandando, deixando o número
      // editado sem efeito nenhum.
      preco_venda: precoEhDaLoja ? undefined : moedaParaNumero(f.preco_venda),
      // ⚠️ Só vai quando a pessoa respondeu à janela: mandar sempre `true`
      // transformaria a guarda do servidor em decoração.
      ...(reativacaoOk ? { confirmar_reativacao: true } : {}),
      fornecedores: vinculos.map((v) => ({
        id_fornecedor: v.id_fornecedor,
        codigo_no_fornecedor: v.codigo_no_fornecedor,
        embalagem: v.embalagem,
        fator: Number(v.fator) || 1,
        ultimo_preco: v.ultimo_preco,
        preferencial: v.preferencial,
      })),
    };
    try {
      if (novo) {
        const r = await api.post<{ id: number }>("/produtos", corpo);
        // ⚠️ **Falhar aqui NÃO é "não foi possível salvar".** O produto já
        // existe deste ponto em diante, e a frase genérica mandaria cadastrar
        // tudo de novo — criando um segundo cadastro do mesmo item. Mesma
        // lição da foto da ficha.
        const naoForam: number[] = [];
        for (const idLocal of locaisPendentes) {
          try {
            await api.post(`/produtos/${r.id}/locais`, { id_local: idLocal });
          } catch {
            naoForam.push(idLocal);
          }
        }
        router.replace(`/produtos/${r.id}`);
        if (naoForam.length) {
          aviso.erro(
            `${f.nome.trim()} foi criado, mas ${naoForam.length} local(is) não foram` +
              " gravados. Acrescente-os no cartão “Onde este produto fica”.",
          );
        }
        // Quem cadastra um produto costuma cadastrar o próximo. O caminho para
        // isso vai junto do aviso, em vez de exigir voltar à lista e achar o
        // botão de novo.
        aviso.sucesso(`${f.nome.trim()} criado.`, {
          texto: "cadastrar outro",
          ao: () => router.push("/produtos/novo"),
        });
      } else {
        await api.put(`/produtos/${id}`, {
          ...corpo,
          ativo: f.ativo,
          confirmar_troca_de_unidade: confirmado,
          // ⚠️ Só quando há o que responder: mandar `null` a cada gravação
          // sujaria a auditoria com um campo que ninguém preencheu.
          ...(fatorTroca.trim()
            ? { fator_troca_unidade: Number(fatorTroca.replace(",", ".")) }
            : {}),
        });
        // 🔑 **O preço que é DA LOJA é gravado pela rota da loja** — ver
        // `precoEhDaLoja`. Com uma loja só o campo edita o preço que vale, e
        // ele precisa voltar para o mesmo dono de onde veio: escrito na casa,
        // abriria uma segunda linha vigente, a da loja continuaria mandando, e
        // o número editado não teria efeito nenhum — com a tela dizendo que
        // salvou.
        // ⚠️ **Depois do PUT do produto, não antes.** Se a gravação do produto
        // falhar (uma troca de unidade recusada, por exemplo), o preço não pode
        // ter mudado sozinho.
        // ⚠️ Campo vazio APAGA o preço da loja (a rota trata nulo como
        // remoção), e aí o produto volta a valer o da casa — que é o que
        // "apagar o preço" quer dizer nesta tela.
        if (precoEhDaLoja) {
          const valor = moedaParaNumero(f.preco_venda);
          await api.put(`/produtos/${id}/preco-loja`, { preco_venda: valor ?? null });
        }
        // 🔑 **Reler o produto depois de salvar** (09/09/2026, relato do dono:
        // "preciso dar F5 para mostrar o custo certo"). O servidor TRANSFORMA o
        // que recebe: o nome vira maiuscula, e trocar a unidade de estoque
        // CONVERTE o custo — 60,00/CX vira 5,00/UN. Sem reler, a tela seguia
        // mostrando 60,00 exatamente no momento em que o numero acabara de
        // mudar, e so o F5 revelava. O `recarga` refaz a busca da tela e dos
        // cartoes que leem do servidor.
        // 🔑 1.5.09: depois do produto, o preço daqui e as partes das abas que mudaram — o MESMO Salvar.
        if (precoLoja !== precoLojaGravado) await salvarPrecoDaLoja(moedaParaNumero(precoLoja));
        await salvarPartes();
        setRecarga((n) => n + 1);
        aviso.sucesso(`${f.nome.trim()} salvo.`, {
          texto: "voltar para a lista",
          ao: () => router.push("/produtos"),
        });
      }
    } catch (err) {
      const recado = err instanceof Error ? err.message : "";
      // 🔑 **O 409 da reativação vira PERGUNTA, não erro vermelho** (13/09/2026).
      // O servidor recusa reativar um cadastro absorvido numa fusão e explica o
      // efeito; quem tem razão para insistir responde na janela, e a tela reenvia
      // com a confirmação. ⚠️ O texto exibido é o DO SERVIDOR: ele nomeia o
      // sobrevivente com código, e reescrevê-lo aqui daria duas versões da mesma
      // recusa para manter em dia.
      if (err instanceof ErroApi && err.status === 409 && /absorvido/i.test(recado)) {
        setConfirmandoReativacao(recado);
      } else {
        aviso.erro(recado || "Não foi possível salvar");
      }
    } finally {
      setSalvando(false);
    }
  }

  async function revisar() {
    try {
      await api.post(`/produtos/${id}/revisar`);
      setF((a) => ({ ...a, status: "ATIVO" }));
      aviso.sucesso("Produto revisado — agora ele pode entrar no estoque.");
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível revisar");
    }
  }

  if (carregando) return <Carregando />;

  const umEstoque = ums.find((u) => u.sigla === f.um_estoque);
  const umCompra = ums.find((u) => u.sigla === f.um_compra);
  const mostraFator = !!f.um_compra && f.um_compra !== f.um_estoque;

  return (
    // ⚠️ `noValidate`: a validação nativa roda ANTES do `onSubmit` e mostra o
    // balão do navegador — a caixa cinza que esta casa já baniu do resto do
    // sistema. Quem valida aqui somos nós; o servidor continua sendo a guarda.
    <PartesQueGravam value={registroDePartes}>
    <form onSubmit={salvar} noValidate className="flex flex-col gap-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div className="min-w-0">
          <Voltar href="/produtos">
            produtos
          </Voltar>
          <h1 className="mt-1 break-words text-[26px] font-bold tracking-tight sm:text-[30px]">
            {novo ? "Novo produto" : f.nome || "Produto"}
          </h1>
          {/* 🔑 Protótipo (05/11/2026): a SITUAÇÃO num selo ao lado do nome, e a linha de baixo
              diz o que o produto é — código, tipo e categoria. ⚠️ O selo tem texto: a cor não
              vai sozinha. */}
          <div className="mt-1.5 flex flex-wrap items-center gap-2 text-[14px] text-suave">
            {!novo && (
              <span id="situacao-produto"
                    className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-[3px] text-[12px] font-bold ${
                      f.status === "RASCUNHO" ? "bg-alerta-claro text-alerta"
                        : f.ativo ? "bg-erva-claro text-erva" : "bg-superficie2 text-suave"}`}>
                <span className={`h-1.5 w-1.5 rounded-full ${f.status === "RASCUNHO" ? "bg-alerta" : f.ativo ? "bg-erva" : "bg-linha2"}`} aria-hidden />
                {f.status === "RASCUNHO" ? "Rascunho" : f.ativo ? "Ativo" : "Inativo"}
              </span>
            )}
            {!novo && f.codigo && <span className="mono">{f.codigo}</span>}
            {!novo && <span>· {TIPOS_PRODUTO.find((t) => t.valor === f.tipo)?.nome ?? f.tipo}</span>}
            {!novo && f.id_categoria && (
              <span>· {categorias.find((c) => String(c.id) === f.id_categoria)?.caminho}</span>
            )}
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          {/* ⚠️ Fora do `podeEditar`: levar os dados do produto para fora — para
              conferir uma compra, discutir preço com o fornecedor ou responder
              ao contador — é coisa de quem CONSULTA, não de quem edita. O bloco
              de estoque dentro do arquivo tem a permissão dele, no servidor. */}
          {!novo && (
            <BotaoExportar
              relatorio={`produto/${id}`}
              rotulo="Imprimir"
              avulso={{
                rotulo: `Produto — ${f.nome || "sem nome"}`,
                descricao:
                  "Cadastro, saldo por local, embalagens, fornecedores e os últimos movimentos.",
              }}
            />
          )}
          {/* 🔑 **A memória de cálculo deste insumo** (pedido da contabilidade,
              02/09/2026): a resposta para "como você chegou nesse custo
              unitário?". Cada movimento do período com a CONTA do custo médio
              escrita na linha — `(saldo × médio + entrada × custo) ÷ novo
              saldo` —, para o número deixar de aparecer pronto e passar a se
              conferir na calculadora.
              ⚠️ O produto vem SEMEADO: é o que está na tela, e obrigar a
              procurá-lo de novo na janela seria pedir duas vezes a mesma coisa.
              ⚠️ Pede `estoque.saldos` — custo médio é dado de ESTOQUE, e não
              passa a ser de cadastro por estar na tela do produto. */}
          {!novo && f.controla_estoque && pode("estoque.saldos") && (
            <BotaoExportar
              relatorio="memoria-produto"
              rotulo="Memória de cálculo"
              formatoPadrao="pdf"
              iniciais={{
                produtos: [{ id: Number(id), rotulo: f.nome || `Produto ${id}` }],
              }}
            />
          )}
          {podeEditar && (
            <>
            {/* ⚠️ **O caminho para dizer que dois cadastros são o mesmo.** Não
                existe detector: "BEB CERV HEINEKEN 350ML" e "CERVEJA HEINEKEN
                PILSEN" são o mesmo produto e batem 63,8% de semelhança, e
                nenhum piso honesto os junta. Quem reconhece está aqui, olhando
                o produto. */}
            {!novo && (
              <button
                type="button"
                className="btn btn-secundario"
                onClick={() => setVinculando(true)}
                title="Dizer que outro cadastro é este mesmo produto"
              >
                Vincular
              </button>
            )}
            {!novo && f.status === "RASCUNHO" && (
              <button type="button" className="btn btn-secundario" onClick={revisar}>
                Revisar e ativar
              </button>
            )}
            {/* 1.5.09 (dono): o Salvar fica SÓ no rodapé fixo. */}
            </>
          )}
        </div>
      </header>

      {vinculando && (
        <Vincular
          idProduto={Number(id)}
          aoFechar={() => setVinculando(false)}
          aoFundir={() => {
            setVinculando(false);
            // Recarrega: o nome, a descrição curta e os códigos mudaram.
            router.refresh();
            window.location.reload();
          }}
        />
      )}

      {!podeEditar && <Aviso tipo="info">Você tem acesso de leitura a esta tela.</Aviso>}
      {erro && <Aviso tipo="erro">{erro}</Aviso>}

      {/* 🔑 **O que a troca de unidade vai fazer, enquanto se digita.** Era
          invisivel: o custo so mudava depois de gravar, e ai nao havia volta. */}
      {/* 🔑 **A tela de conversão** (19/09/2026, pedido do dono: *"caso tenhamos
          10 UN e queremos utilizar para KG, abrir uma tela para conversão,
          exemplo: cada UN vale 2 KG"*). Antes isto era uma RECUSA seca: o
          sistema dizia que não sabia converter e parava ali. Agora ele
          pergunta — e o que a pessoa responde vira o fator.
          ⚠️ `info` É o amarelo da casa (`.aviso-info` usa `--color-alerta`):
          é pergunta, não erro. */}
      {previaUnidade?.muda && previaUnidade.precisa_fator && (
        <Aviso tipo="info">
          <b>{previaUnidade.pergunta}</b>
          <span className="mt-1 block">
            O sistema não sabe a relação entre <b>{previaUnidade.de}</b> e{" "}
            <b>{previaUnidade.para}</b> — elas não são da mesma grandeza, e este cadastro
            não tem embalagem que as ligue. Diga quanto vale uma, e ele converte o resto.
          </span>
          <span className="mt-2 flex flex-wrap items-end gap-2">
            <label>
              <span className="rotulo-campo">
                1 {previaUnidade.de} vale quantos {previaUnidade.para}?
              </span>
              {/* ⚠️ A largura mora no INVÓLUCRO: `.campo` tem `width:100%` fora
                  de camada e ganha da utilitária do Tailwind. */}
              <span className="mt-1.5 block w-[120px]">
                <input
                  className="campo mono text-right"
                  inputMode="decimal"
                  id="fator-troca-unidade"
                  aria-label={`quantos ${previaUnidade.para} vale 1 ${previaUnidade.de}`}
                  placeholder="2"
                  value={fatorTroca}
                  onChange={(e) => setFatorTroca(e.target.value)}
                />
              </span>
            </label>
            {(previaUnidade.prateleiras ?? 0) > 0 && (
              <span className="pb-2 text-[13px] text-suave">
                há saldo em {plural(previaUnidade.prateleiras, "prateleira", "prateleiras")} — ele vira junto
              </span>
            )}
          </span>
        </Aviso>
      )}
      {previaUnidade?.muda && !previaUnidade.pode && !previaUnidade.precisa_fator && (
        <Aviso tipo="erro">{previaUnidade.motivo}</Aviso>
      )}
      {previaUnidade?.muda && previaUnidade.pode && (
        <Aviso tipo={previaUnidade.custo_salto ? "erro" : "info"}>
          <b>{previaUnidade.resumo}</b>
          {(previaUnidade.conversoes ?? []).map((c) => (
            <span key={c.campo} className="mt-1 block">
              {c.campo === "custo_referencia"
                ? "O custo passa de "
                : `${c.campo === "estoque_minimo" ? "O mínimo" : "O máximo"} passa de `}
              <b>{reais(c.de)}</b> para <b>{reais(c.para)}</b>
              {c.campo !== "custo_referencia" && " (na nova unidade)"}
            </span>
          ))}
          {/* ⚠️ A suposição aparece ANTES de a pessoa salvar, e não só no 409:
              quem lê "supondo que o que o cadastro contava como 1 UN é um PCT"
              corrige o número ali mesmo, se a leitura estiver errada. */}
          {/* 🔑 **O saldo que vira, escrito prateleira por prateleira.** É a
              diferença entre "confie em mim" e "10 KG viram 10.000 G". O razão
              não se reescreve: a virada entra como um par de movimentos, e o
              histórico antigo continua na unidade da época. */}
          {(previaUnidade.saldo ?? []).length > 0 && (
            <span className="mt-2 block">
              <b>O estoque vira junto</b>, por um movimento de conversão no razão:
              {(previaUnidade.saldo ?? []).map((l, i) => (
                <span key={i} className="mt-0.5 block">
                  {l.loja} · {l.local}: <b className="mono">{qtd(l.de)} {previaUnidade.de}</b>
                  {" → "}
                  <b className="mono">{qtd(l.para)} {previaUnidade.para}</b>
                  <span className="text-suave"> (o valor não muda: {reais(l.valor)})</span>
                </span>
              ))}
              <span className="mt-0.5 block text-[12.5px] text-suave">
                O histórico anterior continua gravado em {previaUnidade.de} — o razão não se
                reescreve, e cada linha diz em que unidade foi lançada.
              </span>
            </span>
          )}
          {previaUnidade.supondo && !previaUnidade.custo_salto && (
            <span className="mt-1 block">
              ⚠️ O sistema não sabia quanto valia <b>1 UN</b> neste cadastro — está{" "}
              {previaUnidade.origem_do_fator}. Ele vai perguntar antes de gravar.
            </span>
          )}
          {previaUnidade.custo_salto && (
            <span className="mt-1 block">
              ⚠️ Isso{" "}
              {previaUnidade.custo_salto === "dispara" ? (
                <>
                  <b>multiplica o custo</b> de vez. Se o fator estiver invertido, esse
                  número passa a valer em toda ficha que usa este insumo
                </>
              ) : (
                <>
                  deixa o custo <b>praticamente zerado</b>. Se o fator estiver
                  invertido, o valor se perde e não volta
                </>
              )}{" "}
              — o sistema vai perguntar antes de gravar.
            </span>
          )}
        </Aviso>
      )}

      {/* 🔑 **Cadastro absorvido numa fusão diz isso na cara** (13/09/2026). Sem
          este aviso, a tela de um produto desativado nao explica POR QUE ele
          esta assim — e quem so ve "inativo" reativa achando que corrige um
          engano. ⚠️ Mostra o CÓDIGO junto do nome: e por ele que se acha o
          sobrevivente na busca. */}
      {absorvidoPor && (
        <Aviso tipo="erro">
          Este cadastro foi <b>absorvido numa fusão</b> por {absorvidoPor.codigo} —{" "}
          {absorvidoPor.nome}, e por isso está desativado. Os códigos dele já respondem por
          aquele: as notas e o PDV continuam caindo lá. Reativar aqui cria um segundo cadastro
          do mesmo produto.
        </Aviso>
      )}

      {confirmandoReativacao && (
        <Confirmacao
          titulo="Reativar um cadastro que foi absorvido?"
          perigo
          rotuloConfirmar="Sim, reativar"
          ocupado={salvando}
          aoConfirmar={() => {
            setConfirmandoReativacao("");
            void salvar({ preventDefault() {} } as React.FormEvent, true, true);
          }}
          aoCancelar={() => setConfirmandoReativacao("")}
        >
          <p>{confirmandoReativacao}</p>
          <p className="mt-2">
            Se a fusão foi um engano, reativar é o caminho — mas confira antes se o que você
            procura não está no cadastro que ficou.
          </p>
        </Confirmacao>
      )}

      {confirmandoCusto && (
        <Confirmacao
          titulo={
            previaUnidade?.custo_salto === "dispara"
              ? "O custo vai multiplicar. Seguir assim?"
              : "O custo vai ficar zerado. Seguir assim?"
          }
          perigo
          rotuloConfirmar="Sim, gravar"
          ocupado={salvando}
          aoConfirmar={() => {
            setConfirmandoCusto(false);
            // ⚠️ O `as` existe porque `salvar` espera um evento de formulario e
            // aqui nao ha um: o que importa e o `preventDefault`, que o objeto
            // abaixo cumpre.
            void salvar({ preventDefault() {} } as React.FormEvent, true);
          }}
          aoCancelar={() => setConfirmandoCusto(false)}
        >
          {(previaUnidade?.conversoes ?? [])
            .filter((c) => c.campo === "custo_referencia")
            .map((c) => (
              <p key={c.campo}>
                O custo deste produto passa de <b>{reais(c.de)}</b> para{" "}
                <b>{reais(c.para)}</b>. {previaUnidade?.resumo}
              </p>
            ))}
          <p className="mt-2">
            {previaUnidade?.custo_salto === "dispara"
              ? `Se o fator de conversão estiver invertido, esse custo contamina toda
                 ficha que usa este insumo, e não há como desfazer pela tela.`
              : `Se o fator de conversão estiver invertido, o custo se perde e não há
                 como desfazer pela tela.`}
          </p>
        </Confirmacao>
      )}


      {/* 🔑 **A tela em ABAS** (16/09/2026, protótipo aprovado pelo dono:
          *"poderia ter algumas abas — as informações principais em uma,
          fornecedores, estoque; e criar uma nova aba de movimentação"*). Eram
          NOVE cartões empilhados numa página só: quem entrava para corrigir o
          preço rolava por unidade, estoque, fiscal e fornecedores antes de
          achá-lo.
          ⚠️ **A régua da divisão é a PERGUNTA que trouxe a pessoa**, não a
          camada do dado: quem vem arrumar o cadastro fica na Principal, quem
          vem negociar fica em Fornecedores, quem vem conferir prateleira fica em
          Estoque, quem vem investigar um saldo vai à Movimentação.
          ⚠️ **Nenhum campo nasce ou morre nesta mudança** — é arrumação. Os
          `hidden` mantêm TODOS os campos montados: o formulário é um só e salva
          de uma vez, e desmontar o painel faria o que está fora da aba ativa
          sumir do envio.
          🔑 **Em produto NOVO sobram Principal e Estoque.** Fornecedor e
          movimento apontam para um id que ainda não existe — mas a PRATELEIRA
          não: o cartão dela aparece na criação de propósito (pedido do dono,
          02/09/2026), porque é ali, cadastrando, que a pessoa decide onde o
          produto vai morar. Esconder a aba inteira devolveria o defeito que
          aquele pedido consertou, por outra porta. */}
      <div className="flex flex-wrap gap-2 border-b border-linha" role="tablist">
          {(novo
            ? ([["principal", "Principal"], ["estoque", "Estoque"]] as const)
            : ([
            ["principal", "Principal"],
            ["fornecedores", "Fornecedores"],
            // 🔑 **Os vinculados ganharam aba própria, logo depois dos fornecedores**
            // (06/10/2026, pedido do dono). O cartão de códigos de fora morava no
            // pé da aba Fornecedores, e é outra pergunta: ali se negocia; aqui se
            // confere por quais códigos e cadastros este produto responde — e se
            // desvincula o que estiver errado.
            ["vinculados", "Vinculados"],
            ["estoque", "Estoque"],
            ["movimentacao", "Movimentação"],
            // 🔑 **Só na casa que usa Reservas**, e só em produto que já
            // existe: a foto sobe por rota própria e precisa de um id.
            // 🔑 16/12/2026 (pedido do dono): o que é do PDV numa aba só — e travado com o envio desligado.
            ...(vaiAoPdv ? ([["pdv", "PDV"]] as const) : []),
            ...(temCatalogo ? ([["catalogo", "Catálogo"]] as const) : []),
            // 🔑 198: o serviço "Taxa de entrega" ganha a tabela de cidades e bairros.
            ...(f.taxa_entrega ? ([["entrega", "Entrega"]] as const) : []),
          ] as const)).map(([chave, texto]) => (
            <button
              key={chave}
              type="button"
              role="tab"
              aria-selected={aba === chave}
              className={`-mb-px min-h-[44px] border-b-2 px-4 py-2.5 text-[14.5px] font-semibold ${
                aba === chave
                  ? "border-erva text-tinta"
                  : "border-transparent text-suave hover:text-tinta"
              }`}
              onClick={() => setAba(chave)}
            >
              {texto}
              {/* Quantos são, para a aba dizer se há o que ver sem precisar abrir. */}
              {chave === "vinculados" && codigos.length > 0 && (
                <span className="mono ml-1.5 text-[11.5px] font-normal opacity-70">
                  {codigos.length}
                </span>
              )}
            </button>
          ))}
      </div>


      {/* 🔑 Protótipo (05/11/2026): o RESUMO à direita da aba Principal. ⚠️ Só nela: as outras
          abas têm tabelas largas (movimentação, fornecedores), e a coluna as apertaria. */}
      <div hidden={aba !== "principal"}
           className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_300px] xl:items-start">
      <div className="flex min-w-0 flex-col gap-6">
      {/* 🔑 **O interruptor de ATIVO mora aqui** (16/09/2026, protótipo aprovado
          pelo dono). Ele era uma caixinha no pé do cartão "Observações", a nove
          cartões de distância do nome — e desativar um produto é decisão de
          cadastro, a primeira coisa que se procura quando um item sai de linha.
          ⚠️ Só em produto que JÁ existe: um cadastro novo nasce ativo, e oferecer
          o contrário seria oferecer criar algo desligado. */}
      <Cartao
        titulo="Identificação"
        acao={
          !novo && podeEditar ? (
            <label className="linha-interruptor">
              <input
                type="checkbox"
                role="switch"
                aria-label="Produto ativo"
                className="interruptor"
                checked={f.ativo}
                onChange={(e) => set("ativo", e.target.checked)}
              />
              <span className="text-[14px] font-semibold">
                {f.ativo ? "Ativo" : "Inativo"}
                {!f.ativo && (
                  <span className="ml-2 font-normal text-suave">
                    some das listas e das buscas
                  </span>
                )}
              </span>
            </label>
          ) : undefined
        }
      >
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {/* ⚠️ `uppercase` é só CSS, e é de propósito: o valor gravado é
              normalizado pelo BANCO (migração 036, gatilho), porque o nome do
              produto é escrito por cinco caminhos diferentes. A classe existe
              para quem digita ver, na hora, o que vai ficar salvo — em vez de
              descobrir depois que "Café latte" virou outra coisa. */}
          <Campo
            rotulo="Nome"
            className="sm:col-span-2"
            dica="fica em MAIÚSCULAS"
            erro={erroNome}
          >
            <input
              id="campo-nome"
              className="campo uppercase"
              disabled={!podeEditar}
              value={f.nome}
              onChange={(e) => {
                set("nome", e.target.value);
                // Corrigir tem de dar retorno na hora: erro que só some no
                // próximo clique em "salvar" deixa a pessoa sem saber se
                // acertou.
                if (erroNome && e.target.value.trim().length >= 2) setErroNome(null);
              }}
            />
          </Campo>
          <Campo rotulo="Código" dica={novo ? "em branco, o sistema gera" : undefined}>
            <input
              className="campo mono"
              disabled={!podeEditar}
              value={f.codigo}
              onChange={(e) => set("codigo", e.target.value)}
            />
          </Campo>
          <Campo rotulo="Nome curto" dica="para o cardápio e o PDV · MAIÚSCULAS">
            <input
              className="campo uppercase"
              disabled={!podeEditar}
              value={f.nome_curto}
              onChange={(e) => set("nome_curto", e.target.value)}
            />
          </Campo>

          {/* 🔑 (15/12/2026, pedido do dono) Tipo e Setor numa linha; Categoria e Categoria do PDV na outra. */}
          <div className="grid gap-4 sm:col-span-2 sm:grid-cols-2 lg:col-span-4">
          {/* 🔑 **Passar o mouse explica** (pedido do dono, 25/10/2026): o Tipo mostra o
              uso operacional, a Categoria os exemplos/abrangência e o Setor o uso
              previsto — textos editados em Tabelas de apoio ▸ Descrições. O `title` vai
              no seletor (o item escolhido) e em cada opção (a lista aberta). */}
          <Campo rotulo="Tipo">
            <select
              id="produto-tipo"
              className="campo"
              disabled={!podeEditar}
              value={f.tipo}
              title={explicacaoDoTipo(f.tipo, descTipos) || undefined}
              onChange={(e) => set("tipo", e.target.value)}
            >
              {TIPOS_PRODUTO.map((t) => (
                <option key={t.valor} value={t.valor}
                  title={explicacaoDoTipo(t.valor, descTipos) || undefined}>
                  {t.nome}
                </option>
              ))}
            </select>
            <span className="mt-1 block text-[12.5px] text-suave">
              {TIPOS_PRODUTO.find((t) => t.valor === f.tipo)?.ajuda}
            </span>
          </Campo>
          <Campo rotulo="Setor" dica="cozinha, bar, confeitaria">
            <select
              id="produto-setor"
              className="campo"
              disabled={!podeEditar}
              value={f.id_setor}
              title={setores.find((s) => String(s.id) === f.id_setor)?.descricao
                ?? undefined}
              onChange={(e) => set("id_setor", e.target.value)}
            >
              <option value="">—</option>
              {setores.map((s) => (
                <option key={s.id} value={s.id} title={s.descricao ?? undefined}>
                  {s.nome}
                </option>
              ))}
            </select>
          </Campo>
          <Campo rotulo="Categoria">
            <select
              id="produto-categoria"
              className="campo"
              disabled={!podeEditar}
              value={f.id_categoria}
              title={categorias.find((c) => String(c.id) === f.id_categoria)?.descricao
                ?? undefined}
              onChange={(e) => set("id_categoria", e.target.value)}
            >
              <option value="">—</option>
              {categorias.map((c) => (
                <option key={c.id} value={c.id} title={c.descricao ?? undefined}>
                  {c.caminho}
                </option>
              ))}
            </select>
          </Campo>
          </div>
        </div>
      </Cartao>

      {/* 🔑 **Preço e custo no mesmo bloco, porque a pergunta é uma só**: dá
          margem? (16/09/2026, protótipo aprovado.) Eles eram dois cartões com um
          terceiro no meio — o preço morava dentro de "Unidade e conversão" e o
          custo vinha depois do de estoque —, e a conta se fazia de cabeça. */}
      <Cartao
        titulo="Valores"
        descricao="O que se cobra e o que custa, lado a lado."
      >
        <div className="grid gap-5 lg:grid-cols-2">
          <div>
                {/* ⚠️ Este é o preço da CASA. O da loja tem bloco próprio abaixo:
                    fazer este campo gravar por loja faria o preço "da casa" nunca ser
                    definido — cada filial teria o seu e nenhuma herdaria nada. */}
                {f.preco_no_caixa ? (
                  <div>
                    <span className="rotulo-campo">
                      {variasLojas ? "Preço de venda da casa" : "Preço de venda"}
                    </span>
                    <p id="preco-informado-pelo-caixa"
                       className="mt-1.5 text-[15px] font-semibold">
                      Valor informado pelo caixa
                    </p>
                  </div>
                ) : (
                  <Campo
                    rotulo={variasLojas ? "Preço de venda da casa" : "Preço de venda"}
                    dica="grava com data de vigência"
                  >
                    <CampoMoeda
                      valor={f.preco_venda}
                      aoMudar={(v) => set("preco_venda", v)}
                      desabilitado={!podeEditar}
                    />
                  </Campo>
                )}
                {/* 🔑 194 (pedido do dono, 07/12/2026): entrega, vale-presente e outros que o PDV
                    pede o valor na hora. Desmarcar volta o preço que estava gravado. */}
                <label className="mt-3 flex cursor-pointer items-start gap-3">
                  <input
                    id="preco_no_caixa"
                    type="checkbox"
                    role="switch"
                    className="interruptor mt-0.5"
                    disabled={!podeEditar}
                    checked={f.preco_no_caixa}
                    onChange={(e) => set("preco_no_caixa", e.target.checked)}
                  />
                  <span>
                    <span className="block text-[14.5px] font-semibold">Valor informado pelo caixa</span>
                    <span className="mt-0.5 block text-[13px] leading-snug text-suave">
                      O caixa digita o valor na hora (taxa de entrega, vale-presente). Fica fora da
                      conferência de preços com o PDV.
                    </span>
                  </span>
                </label>
                {/* 🔑 198 (pedido do dono, 07/12/2026): "quando um produto é serviço, vamos mostrar a opção Taxa de
                    Entrega". Marcado, aparece a aba Entrega (cidades e bairros, por loja). */}
                {f.tipo === "SERVICO" && (
                  <label className="mt-3 flex cursor-pointer items-start gap-3">
                    <input
                      id="taxa_entrega"
                      type="checkbox"
                      role="switch"
                      className="interruptor mt-0.5"
                      disabled={!podeEditar}
                      checked={f.taxa_entrega}
                      onChange={(e) => set("taxa_entrega", e.target.checked)}
                    />
                    <span>
                      <span className="block text-[14.5px] font-semibold">Taxa de entrega</span>
                      <span className="mt-0.5 block text-[13px] leading-snug text-suave">
                        Este serviço é a taxa de entrega dos pedidos pelo app: salve e use a aba Entrega para dizer as
                        cidades atendidas e o valor de cada bairro.
                      </span>
                    </span>
                  </label>
                )}
          </div>
          <div>
            {/* 🔑 **O custo, que não tinha onde ser consultado** (pedido do dono,
                03/09/2026). Fica ACIMA do cartão de Estoque porque é a pergunta que
                se faz primeiro ao abrir um insumo — e porque a "Memória de cálculo"
                do topo só explica o custo médio, que numa casa recém-importada ainda
                não existe.
                ⚠️ `estoque.saldos` é a mesma chave do botão de memória ao lado: custo
                é dado de estoque e não vira dado de cadastro por estar nesta tela. */}
            {/* ⚠️ **Sem cartão próprio**: aqui ele é METADE de "Valores", e um
                cartão dentro de outro faz o olho ler dois blocos onde há um. */}
            {/* 🔑 **Quem NÃO controla estoque também tem custo** (08/10/2026): a
                Água entra em ficha e nunca entra por nota. O bloco só aparecia com
                a caixinha de estoque marcada, e era o único lugar para ver — e,
                agora, informar — quanto ela custa. */}
            {!novo && pode("estoque.saldos") ? (
              <>
                <span className="rotulo-campo">Custo</span>
                <div className="mt-1.5">
                  {/* ⚠️ `recarga` aqui NAO e enfeite: este bloco busca por conta
                      propria, e sem ele continuaria mostrando o custo de antes do
                      salvamento — que e justamente o que obrigava ao F5. */}
                  <CustoDoProduto
                    idProduto={Number(id)}
                    um={f.um_estoque || null}
                    recarga={recarga}
                    podeInformar={pode("estoque.custo")}
                  />
                </div>
              </>
            ) : null}
          </div>
        </div>
        {/* 🔑 **O preço da LOJA, e só com mais de uma.** O da casa vale para todas;
            este sobrepõe nesta. É a mesma forma da reserva do custo — o específico
            primeiro, o geral depois — e é o que permite a filial cobrar diferente
            sem recadastrar centenas de pratos que custam o mesmo nos dois lugares. */}
        {variasLojas && !novo && !f.preco_no_caixa && (
          <div className="mt-5 border-t border-linha pt-4">
            <span className="rotulo-campo">Preço nesta loja</span>
            <p className="prosa mt-1 text-[13.5px] text-suave">
              {precoCasa === null
                ? "Sem preço da casa: o que valer aqui vale só aqui."
                : `Sem um preço aqui, vale o da casa: ${reais(precoCasa)}.`}
            </p>
            <div className="mt-3 flex flex-wrap items-end gap-3">
              <Campo rotulo="Preço" className="w-[180px]">
                <CampoMoeda
                  valor={precoLoja}
                  aoMudar={setPrecoLoja}
                  desabilitado={!podeEditar}
                  placeholder={numeroParaMoeda(precoCasa)}
                />
              </Campo>
              {podeEditar && (
                <>
                  {/* 1.5.09: o preço daqui grava pelo Salvar do rodapé, junto do resto. */}
                  {/* ⚠️ Apagar não é zerar: zero seria dizer que aqui o prato é de
                      graça. Limpar devolve o preço da casa. */}
                  <button
                    type="button"
                    className="link-acao-erro"
                    aria-busy={salvandoPreco} disabled={salvandoPreco}
                    onClick={() => setPrecoLoja("")}
                  >
                    usar o preço da casa
                  </button>
                </>
              )}
            </div>
          </div>
        )}
      </Cartao>

      <Cartao
        titulo="Unidade e conversão"
        descricao="A conta do custo por quilo mora aqui: é o que separa a caixa comprada do grama consumido."
      >
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Campo rotulo="Unidade de estoque" dica="como se consome">
            <select
              className="campo"
              disabled={!podeEditar}
              value={f.um_estoque}
              onChange={(e) => set("um_estoque", e.target.value)}
            >
              <option value="">—</option>
              {ums.map((u) => (
                <option key={u.sigla} value={u.sigla}>
                  {u.sigla} · {u.nome}
                </option>
              ))}
            </select>
          </Campo>
          <Campo rotulo="Unidade de compra" dica="como vem do fornecedor">
            <select
              className="campo"
              disabled={!podeEditar}
              value={f.um_compra}
              onChange={(e) => set("um_compra", e.target.value)}
            >
              <option value="">—</option>
              {ums.map((u) => (
                <option key={u.sigla} value={u.sigla}>
                  {u.sigla} · {u.nome}
                </option>
              ))}
            </select>
          </Campo>
          <Campo
            rotulo="Fator de conversão"
            dica={
              mostraFator
                ? `1 ${umCompra?.sigla} = ? ${umEstoque?.sigla ?? "un. de estoque"}`
                : "1 quando compra e estoque usam a mesma unidade"
            }
          >
            <input
              className="campo mono"
              type="number"
              step="0.000001"
              min="0.000001"
              disabled={!podeEditar}
              value={f.fator_compra}
              onChange={(e) => set("fator_compra", e.target.value)}
            />
          </Campo>
        </div>
      </Cartao>

      {/* A conversão também só existe depois do produto: ela aponta para ele. */}
      {!novo && f.controla_estoque && (
        // 🔑 **`key` na recarga: salvar o produto refaz TODOS os cartões que leem do
        // servidor** (06/10/2026, pedido do dono: *"salvei o produto, pode atualizar
        // toda a tela"*). O custo já relia; a conversão, as prateleiras e a
        // movimentação não — e são justamente os que mudam quando a unidade ou a
        // embalagem de compra muda: a tabela de conversão ganha a linha nova e o
        // saldo de cada prateleira é convertido. Só o F5 mostrava.
        <UnidadesDeCompra
          key={`unidades-${recarga}`}
          idProduto={Number(id)}
          umEstoque={f.um_estoque || null}
          podeEditar={podeEditar}
        />
      )}

      {/* 🔑 **A natureza do produto ganhou cartão próprio.** Estes seis
          interruptores moravam dentro do cartão "Estoque", e só um deles fala de
          estoque: os outros dizem o que o produto É — se nasce de ficha, se vai ao
          PDV, se estraga. */}
      <Cartao
        titulo="Natureza"
        descricao="O que este produto é, para o sistema."
      >

          <ul className="mt-5 grid gap-px overflow-hidden rounded border border-linha bg-linha sm:grid-cols-2">
            {[
              {
                campo: "controla_estoque" as const,
                nome: "Controla estoque",
                explica: "Desligue para descartável avulso que você não quer contar.",
              },
              {
                campo: "producao_propria" as const,
                nome: "Produção própria",
                explica: "Tem ficha técnica. Só vale para produzido ou kit.",
              },
              {
                campo: "perecivel" as const,
                nome: "Perecível",
                explica: "Entra nos alertas de vencimento.",
              },
              {
                campo: "controla_lote" as const,
                nome: "Controla lote",
                explica: "Opcional no lançamento: o que não for identificado sai do saldo geral.",
              },
              {
                campo: "controla_validade" as const,
                nome: "Controla validade",
                explica: "Na saída, o sistema sugere o que vence primeiro.",
              },
              // ⚠️ Marca uma DECISÃO, não um fato derivado: quem já tem código
              // do PDV nasce marcado (e quem ganha o código depois também — quem
              // garante é o gatilho da 040). Mas um prato novo pode ser marcado
              // ANTES de existir lá, e um produto que veio de lá pode ser
              // desmarcado para o Botané não mexer nele.
              // ⚠️ Só aparece com o envio LIGADO na integração: controle para um
              // recurso desligado é ruído. Desligar o envio NÃO desmarca ninguém —
              // o valor gravado fica, e volta a aparecer quando religarem.
              // 🔑 **05/11/2026 (pedido do dono): SEMPRE à vista**, como no protótipo — "colocar
              // como visível se ele está no PDV, mas caso não utilize o envio das informações
              // não deixa alterar". Com o envio DESLIGADO a caixa mostra o FATO (`vaiAoPdv`:
              // marcado ou com código do PDV) e fica travada; ligado, edita `integrado_pdv`.
              {
                campo: "integrado_pdv" as const,
                nome: "Vende no PDV",
                explica: enviaAoPdv
                  ? "Este produto existe (ou deve existir) no cardápio do PDV."
                  : "Só leitura: o envio ao PDV está desligado em Integrações, e quem decide é o PDV.",
              },
            ].map((i, n, lista) => (
              <li
                key={i.campo}
                // ⚠️ O último só ocupa a linha inteira quando a lista é ÍMPAR —
                // senão sobra uma célula vazia ao lado dele.
                className={`flex items-start gap-3 bg-superficie p-4 ${
                  n === lista.length - 1 && lista.length % 2 ? "sm:col-span-2" : ""
                }`}
              >
                {/* ⚠️ Serviço nunca controla estoque (131): o servidor grava assim
                    qualquer que seja a caixa, e a tela não pode prometer outra coisa. */}
                {/* ⚠️ O id `integrado_pdv` é só da caixa que EDITA: travada, ela é `vende-no-pdv`. */}
                <input
                  id={i.campo === "integrado_pdv" && !enviaAoPdv ? "vende-no-pdv" : i.campo}
                  type="checkbox"
                  role="switch"
                  className="interruptor mt-0.5"
                  disabled={!podeEditar || (i.campo === "controla_estoque" && f.tipo === "SERVICO")
                    || (i.campo === "integrado_pdv" && !enviaAoPdv)}
                  checked={i.campo === "controla_estoque" && f.tipo === "SERVICO" ? false
                    : i.campo === "integrado_pdv" && !enviaAoPdv ? vaiAoPdv : f[i.campo]}
                  onChange={(e) => set(i.campo, e.target.checked)}
                />
                <label htmlFor={i.campo === "integrado_pdv" && !enviaAoPdv ? "vende-no-pdv" : i.campo}
                       className="cursor-pointer">
                  <span className="block text-[14.5px] font-semibold">{i.nome}</span>
                  <span className="mt-0.5 block text-[13px] leading-snug text-suave">
                    {i.explica}
                  </span>
                </label>
              </li>
            ))}
          </ul>

          {/* Duas naturezas que o sistema tratava igual e não são: a massa de
              pizza fica pronta esperando; o café passado não existe parado. */}
          {f.producao_propria && (
            <div className="mt-4 border-t border-linha pt-4">
              <span className="rotulo">Como este produto é produzido</span>
              <ul className="mt-2 grid gap-3 sm:grid-cols-2">
                {[
                  {
                    valor: "PARA_ESTOQUE",
                    nome: "Para estoque",
                    explica:
                      "Produz, guarda e sai depois — para venda ou para outra receita. Tem saldo, tem mínimo e entra na agenda de produção. É a massa de pizza.",
                  },
                  {
                    valor: "NA_HORA",
                    nome: "Na hora da venda",
                    explica:
                      "Não fica em estoque: a venda produz e baixa no mesmo instante, consumindo os insumos da ficha. É o café passado.",
                  },
                ].map((m) => {
                  const escolhido = f.modo_producao === m.valor;
                  return (
                    <li key={m.valor}>
                      <label
                        className={`flex h-full cursor-pointer items-start gap-3 rounded border p-3.5 ${
                          escolhido ? "border-erva bg-erva-claro" : "border-linha2 bg-superficie"
                        }`}
                      >
                        <input
                          type="radio"
                          name="modo_producao"
                          className="mt-1 h-4 w-4 accent-erva"
                          disabled={!podeEditar}
                          checked={escolhido}
                          onChange={() => set("modo_producao", m.valor)}
                        />
                        <span>
                          <span
                            className={`block text-[14.5px] font-semibold ${
                              escolhido ? "text-erva" : ""
                            }`}
                          >
                            {m.nome}
                          </span>
                          <span className="mt-0.5 block text-[13px] leading-snug text-suave">
                            {m.explica}
                          </span>
                        </span>
                      </label>
                    </li>
                  );
                })}
              </ul>
              {/* 🔑 **Quem PRODUZ** (migração 137, 27/10/2026, pedido do dono: "a
                  Confeitaria produz bolachas que vão junto com o café … após pronto,
                  vai direto para o estoque da Cafeteria"). O setor do produto diz a
                  quem ele PERTENCE (o CMV); este diz quem o faz: a agenda aparece para
                  esse setor, e os insumos saem primeiro dos locais dele. O produzido
                  continua entrando no local de estoque do produto. */}
              <div className="mt-4 max-w-[420px]">
                <Campo rotulo="Produzido por" dica="o setor que faz — vazio, o do produto">
                  <select
                    className="campo"
                    id="produto-setor-producao"
                    disabled={!podeEditar}
                    aria-label="Produzido por"
                    value={f.id_setor_producao}
                    onChange={(e) => set("id_setor_producao", e.target.value)}
                  >
                    <option value="">— o setor do produto —</option>
                    {setores.map((s) => (
                      <option key={s.id} value={s.id}>
                        {s.nome}
                      </option>
                    ))}
                  </select>
                </Campo>
                {f.id_setor_producao && f.id_setor_producao !== f.id_setor && (
                  <p className="mt-1.5 text-[13px] leading-snug text-suave" id="produto-setor-producao-explica">
                    A agenda aparece para{" "}
                    <b>{setores.find((s) => String(s.id) === f.id_setor_producao)?.nome}</b>, e os
                    insumos saem primeiro dos locais desse setor. O produto pronto entra no local de
                    estoque dele
                    {f.id_local_padrao
                      ? ` (${locais.find((l) => String(l.id) === f.id_local_padrao)?.nome ?? ""})`
                      : ""}
                    .
                  </p>
                )}
              </div>
            </div>
          )}

          {/* 🔑 Onde está a ficha, e se ela vale (pedido do dono, 26/10/2026) — ver
              `ficha.tsx`. Produto novo ainda não tem id para ter ficha. */}
          {f.producao_propria && !novo && (pode("fichas.visualizar") || pode("fichas.editar")) && (
            <FichaDoProdutoResumo
              key={`ficha-${recarga}`}
              idProduto={Number(id)}
              naHora={f.modo_producao === "NA_HORA"}
              podeCriar={pode("fichas.editar")}
            />
          )}
          {/* 🔑 Os bens deste produto Patrimônio (139, pedido do dono, 27/10/2026) — ver
              `bens.tsx`: cada item físico, e quantos faltam cadastrar pelo saldo. */}
          {f.tipo === "PATRIMONIO" && !novo
            && (pode("patrimonio.ver") || pode("patrimonio.cadastrar") || pode("patrimonio.manutencao")) && (
            <BensDoProduto key={`bens-${recarga}`} idProduto={Number(id)}
                           podeCadastrar={pode("patrimonio.cadastrar")} />
          )}
      </Cartao>

      {/* ⚠️ **EAN, NCM, CEST, marca e pesos saíram do cartão "Estoque"**, onde
          ninguém os procurava: eles IDENTIFICAM o produto e não dizem nada sobre
          prateleira. */}
      <Cartao
        titulo="Códigos e medidas"
        descricao="O que identifica este produto fora daqui — na nota, no fisco, na balança."
      >
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {/* ⚠️ **O EAN existia no formulário e não tinha campo na tela.** Era
                enviado ao salvar e lido pela conciliação da nota — nível 3 da
                cascata, o que casa o item do fornecedor com o produto certo —,
                mas ninguém conseguia ver nem digitar. Campo morto na direção
                inversa: o dado entrava só pela importação do Omie. */}
            <Campo rotulo="Código de barras (EAN/GTIN)" dica="casa o item da nota com este produto">
              <input
                className="campo mono"
                maxLength={20}
                inputMode="numeric"
                disabled={!podeEditar}
                value={f.codigo_barras}
                onChange={(e) => set("codigo_barras", e.target.value)}
              />
            </Campo>
            {/* 229: com a descrição oficial, busca e o CEST que combina com o NCM. */}
            {/* 16/12: no produto que vai ao PDV, NCM e CEST moram na aba PDV (travados com o envio desligado). */}
            {(novo || !vaiAoPdv) && (
              <NcmCest ncm={f.ncm} cest={f.cest} podeEditar={podeEditar} mudar={(c, v) => set(c, v)} />
            )}
            <Campo rotulo="Marca" dica="separa dois “café 500g”">
              <input
                className="campo"
                maxLength={60}
                disabled={!podeEditar}
                value={f.marca}
                onChange={(e) => set("marca", e.target.value)}
              />
            </Campo>
            {/* ⚠️ Peso é conversão, não enfeite: o pacote entra por UN e a ficha
                consome em KG. O LÍQUIDO é o que interessa — o bruto inclui a
                embalagem, e ninguém cozinha o papelão. */}
            <Campo rotulo="Peso líquido" dica="o que dá para usar">
              <input
                className="campo mono"
                type="number"
                step="0.001"
                disabled={!podeEditar}
                value={f.peso_liquido}
                onChange={(e) => set("peso_liquido", e.target.value)}
              />
            </Campo>
            <Campo rotulo="Peso bruto" dica="com a embalagem">
              <input
                className="campo mono"
                type="number"
                step="0.001"
                disabled={!podeEditar}
                value={f.peso_bruto}
                onChange={(e) => set("peso_bruto", e.target.value)}
              />
            </Campo>
        </div>
      </Cartao>

      {/* Combo só faz sentido depois de o produto existir: a composição aponta
          para ele, e produto novo ainda não tem id. */}
      {!novo && f.tipo === "KIT" && (
        <ComposicaoKit
          idProduto={Number(id)}
          podeEditar={podeEditar}
          podeVerCusto={pode("fichas.custos")}
        />
      )}

      <Cartao titulo="Observações">
        <textarea
          className="campo min-h-[90px]"
          disabled={!podeEditar}
          value={f.observacao}
          onChange={(e) => set("observacao", e.target.value)}
        />
      </Cartao>
      </div>
      {!novo && (
        <div className="order-first xl:order-none xl:sticky xl:top-20">
          <ResumoDoProduto idProduto={Number(id)} preco={f.preco_no_caixa ? null : moedaParaNumero(f.preco_venda)}
                           minimo={f.estoque_minimo === "" ? null : Number(f.estoque_minimo)}
                           um={f.um_estoque || null} controlaEstoque={f.controla_estoque}
                           podeVerCusto={pode("estoque.saldos")} vaiAoPdv={vaiAoPdv} recarga={recarga} />
        </div>
      )}
      </div>

      <div hidden={aba !== "pdv"} className="flex flex-col gap-6">
      {!novo && vaiAoPdv && (
        <>
          {/* 🔑 16/12/2026 (pedido do dono): "quando não exportamos para o PDV, deixar estes campos desabilitados
              no Botané para não haver alteração". A API recusa também (`services/pdv/aba_produto.travar`). */}
          {!enviaAoPdv && (
            <Aviso tipo="info">
              O envio ao PDV está desligado: estes campos mostram o que vale no PDV e não mudam por aqui. Para mudar,
              altere no PDV e puxe de novo (menu PDV), ou ligue o envio em Integrações.
            </Aviso>
          )}
          <Cartao titulo="Cadastro no PDV"
                  descricao="Grupo do cardápio, grupo tributário e classificação fiscal deste item no PDV.">
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Campo rotulo="Categoria do PDV" opcional
                   dica="O grupo deste item no cardápio do PDV. É diferente da categoria daqui e vem do PDV (menu PDV ▸ Categorias).">
              <select
                id="produto-categoria-pdv"
                className="campo"
                disabled={!podeEditarPdv}
                value={f.id_pdv_categoria}
                onChange={(e) => set("id_pdv_categoria", e.target.value)}
              >
                <option value="">—</option>
                {categoriasPdv.filter((c) => c.ativo || String(c.id) === f.id_pdv_categoria).map((c) => (
                  <option key={c.id} value={c.id}>{c.nome}{c.ativo ? "" : " (inativa no PDV)"}</option>
                ))}
              </select>
            </Campo>
            <Campo rotulo="Grupo tributário" opcional
                   dica="O grupo do PDV que decide CFOP, CSOSN, CST, ICMS e PIS/COFINS deste item na nota (menu PDV ▸ Grupos tributários).">
              <select
                id="produto-perfil-tributario"
                className="campo"
                disabled={!podeEditarPdv}
                value={f.id_perfil_tributario}
                onChange={(e) => set("id_perfil_tributario", e.target.value)}
              >
                <option value="">—</option>
                {perfisTrib.map((p) => (
                  <option key={p.id} value={p.id}>{p.nome}</option>
                ))}
              </select>
            </Campo>
              <NcmCest ncm={f.ncm} cest={f.cest} podeEditar={podeEditarPdv} mudar={(c, v) => set(c, v)} />
            </div>
          </Cartao>
          <NoPdv idProduto={Number(id)} recarga={recarga} />
          {(pode("cadastros.produtos") || pode("pdv.consultar") || pode("integracao.pdv")) && (
            <ProntoParaOPdv idProduto={Number(id)} podeEditar={podeEditarPdv} recarga={recarga} />
          )}
        </>
      )}
      </div>

      <div hidden={aba !== "fornecedores"} className="flex flex-col gap-6">
      <Cartao
        titulo="Fornecedores"
        descricao="De quem se compra, com que código e em que embalagem — é o que faz a nota entrar sozinha depois."
        acao={
          podeEditar && fornecedores.length ? (
            <button
              type="button"
              className="btn btn-secundario"
              onClick={() =>
                setVinculos((v) => [
                  ...v,
                  {
                    id_fornecedor: fornecedores.find((x) => !v.some((y) => y.id_fornecedor === x.id))
                      ?.id ?? fornecedores[0].id,
                    codigo_no_fornecedor: "",
                    embalagem: "",
                    fator: 1,
                    ultimo_preco: null,
                    preferencial: v.length === 0,
                  },
                ])
              }
            >
              Vincular fornecedor
            </button>
          ) : undefined
        }
      >
        {!fornecedores.length ? (
          <p className="text-[14.5px] text-suave">
            Nenhum fornecedor cadastrado ainda.{" "}
            <Link href="/fornecedores" className="text-erva underline">
              cadastrar
            </Link>
          </p>
        ) : !vinculos.length ? (
          <p className="text-[14.5px] text-suave">Nenhum fornecedor vinculado a este produto.</p>
        ) : (
          <ul className="flex flex-col gap-3">
            {vinculos.map((v, i) => (
              <li key={i} className="grid gap-3 rounded border border-linha p-3 sm:grid-cols-5">
                <label className="sm:col-span-2">
                  <span className="rotulo-campo">Fornecedor</span>
                  <div className="mt-1.5">
                    <BuscaCadastro
                      fonte={FORNECEDORES}
                      disabled={!podeEditar}
                      selecionado={
                        v.id_fornecedor
                          ? {
                              id: v.id_fornecedor,
                              rotulo:
                                v.fornecedor ??
                                fornecedores.find((fo) => fo.id === v.id_fornecedor)?.nome ??
                                "",
                            }
                          : null
                      }
                      aoEscolher={(item: ItemBusca | null) =>
                        setVinculos((l) =>
                          l.map((x, j) =>
                            j === i
                              ? {
                                  ...x,
                                  id_fornecedor: item?.id ?? 0,
                                  fornecedor: item?.nome ?? "",
                                }
                              : x,
                          ),
                        )
                      }
                    />
                  </div>
                </label>
                <label>
                  <span className="rotulo-campo">Código deles</span>
                  <input
                    className="campo mono mt-1.5"
                    disabled={!podeEditar}
                    value={v.codigo_no_fornecedor ?? ""}
                    onChange={(e) =>
                      setVinculos((l) =>
                        l.map((x, j) =>
                          j === i ? { ...x, codigo_no_fornecedor: e.target.value } : x,
                        ),
                      )
                    }
                  />
                </label>
                <label>
                  <span className="rotulo-campo">Embalagem</span>
                  <input
                    className="campo mt-1.5"
                    placeholder="cx 12 un"
                    disabled={!podeEditar}
                    value={v.embalagem ?? ""}
                    onChange={(e) =>
                      setVinculos((l) =>
                        l.map((x, j) => (j === i ? { ...x, embalagem: e.target.value } : x)),
                      )
                    }
                  />
                </label>
                <div className="flex items-end justify-between gap-2">
                  <label className="flex items-center gap-2 pb-2">
                    <input
                      type="checkbox"
                      className="h-4 w-4 accent-erva"
                      disabled={!podeEditar}
                      checked={v.preferencial}
                      onChange={(e) =>
                        setVinculos((l) =>
                          l.map((x, j) => ({
                            ...x,
                            preferencial: j === i ? e.target.checked : false,
                          })),
                        )
                      }
                    />
                    <span className="text-[13.5px]">principal</span>
                  </label>
                  {podeEditar && (
                    <button
                      type="button"
                      className="link-acao link-acao-erro mb-2"
                      onClick={() => setVinculos((l) => l.filter((_, j) => j !== i))}
                    >
                      remover
                    </button>
                  )}
                </div>
              </li>
            ))}
          </ul>
        )}
      </Cartao>

      {/* 🔑 **O caso do açúcar de confeiteiro** (pedido do dono, 04/09/2026): o
          fornecedor manda o pacote de 1 kg e o de 500 g como produtos
          diferentes, e aqui os dois são o mesmo. Depois da fusão, a nota do de
          500 g entrava como 1 kg por unidade — o estoque dobrava calado.
          ⚠️ O cartão aparece SEMPRE dentro da aba dele, mesmo sem código: aba
          aberta e vazia sem explicação seria pior que o cartão dizendo por quê —
          e o componente já tem a frase de quando não há nada. */}
      </div>

      <div hidden={aba !== "vinculados"} className="flex flex-col gap-6">
      {!novo && (
        <Cartao
          titulo="Códigos de fora, e quanto cada um vale"
          descricao="O que o Omie, o PDV e os fornecedores chamam deste produto — e quantas unidades de estoque vêm em cada um."
        >
          <CodigosDoProduto
            idProduto={Number(id)}
            codigos={codigos}
            umEstoque={f.um_estoque || null}
            podeEditar={podeEditar}
            aoMudar={() => setRecarga((n) => n + 1)}
          />
        </Cartao>
      )}
      </div>

      <div hidden={aba !== "estoque"} className="flex flex-col gap-6">
      {/* 🔑 As prateleiras onde o produto mora — e o cartão aparece TAMBÉM na
          tela de criar, porque é ali que a pessoa está decidindo isso. Só para
          quem controla estoque: produto que não controla não tem prateleira. */}
      {f.controla_estoque && (
        <LocaisDoProduto
          key={`locais-${recarga}`}
          idProduto={novo ? null : Number(id)}
          podeEditar={podeEditar}
          podeVerCusto={pode("estoque.saldos")}
          umEstoque={f.um_estoque || null}
          pendentes={locaisPendentes}
          aoMudarPendentes={setLocaisPendentes}
        />
      )}

      <Cartao
        titulo="Limites e validade"
        descricao="De onde entra, de onde a venda baixa, e o que dispara alerta."
      >
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {/* O local é do PRODUTO: uma nota traz congelado e seco na mesma
                folha, e um local por nota obrigaria a lançar duas vezes. */}
            <Campo rotulo="Local de estoque" dica="onde este produto entra">
              <select
                className="campo"
                disabled={!podeEditar}
                aria-label="Local de estoque"
                value={f.id_local_padrao}
                onChange={(e) => set("id_local_padrao", e.target.value)}
              >
                <option value="">— o local da nota —</option>
                {locais.map((l) => (
                  <option key={l.id} value={l.id}>
                    {l.nome}
                  </option>
                ))}
              </select>
            </Campo>
            {/* 🔑 **De onde a VENDA baixa** (migração 066, pedido do dono: "podemos
                criar no produto mais de um local, qual seria o local de estoque que
                o PDV consome"). O campo acima fazia TRÊS papéis — a venda, o
                fallback do consumo de insumo e o destino da produção —, e pôr a
                vitrine nele fazia a receita da pizza comer a massa da vitrine.
                ⚠️ Vazio é o normal, e é o padrão: sem escolha, a venda continua
                saindo do local de estoque, como sempre saiu. */}
            <Campo rotulo="Local da venda" dica="de onde o PDV baixa">
              <select
                className="campo"
                disabled={!podeEditar}
                aria-label="Local da venda"
                value={f.id_local_venda}
                onChange={(e) => set("id_local_venda", e.target.value)}
              >
                <option value="">— o local de estoque —</option>
                {locais.map((l) => (
                  <option key={l.id} value={l.id}>
                    {l.nome}
                  </option>
                ))}
              </select>
            </Campo>
            <Campo rotulo="Estoque mínimo" dica="alerta de ruptura">
              <input
                className="campo mono"
                type="number"
                step="0.001"
                disabled={!podeEditar}
                value={f.estoque_minimo}
                onChange={(e) => set("estoque_minimo", e.target.value)}
              />
            </Campo>
            <Campo rotulo="Estoque máximo">
              <input
                className="campo mono"
                type="number"
                step="0.001"
                disabled={!podeEditar}
                value={f.estoque_maximo}
                onChange={(e) => set("estoque_maximo", e.target.value)}
              />
            </Campo>
            <Campo rotulo="Validade (dias)" dica="a partir da entrada">
              <input
                className="campo mono"
                type="number"
                disabled={!podeEditar}
                value={f.validade_dias}
                onChange={(e) => set("validade_dias", e.target.value)}
              />
            </Campo>
        </div>
      </Cartao>

      {/* 🔑 **As validades por situação moram aqui, junto do "Validade (dias)"**
          (06/10/2026, pedido do dono). Estavam em Etiquetas → Configuração, com
          uma busca para escolher o produto. ⚠️ Só em produto que já existe: as
          regras apontam para um id. */}
      {!novo && (
        <ValidadesDoProduto
          idProduto={Number(id)}
          validadeDias={f.validade_dias}
          podeEditar={podeEditar || pode("etiquetas.configurar")}
        />
      )}
      </div>

      {/* 🔑 **A aba CATÁLOGO** (pedido do dono, 22/09/2026: *"no cadastro de
          produtos, quando utilizando Reservas, criar uma nova aba chamada
          Catálogo. Nesta aba teremos Foto e um campo para Informação
          Adicional"*).
          ⚠️ **Os dois campos são o que o CLIENTE vê**, e é isso que os separa
          do resto da tela: preço de custo, NCM e observação interna são da
          casa; foto e informação adicional são da vitrine. */}
      {temCatalogo && (
        <div hidden={aba !== "catalogo"} className="flex flex-col gap-6">
          <Cartao
            titulo="A foto do produto"
            descricao="É a imagem que o catálogo mostra. PNG, JPG ou WEBP — foto grande do celular é reduzida sozinha."
          >
            <div className="flex flex-wrap items-start gap-5">
              {/* ⚠️ Moldura de tamanho FIXO, com a imagem contida dentro: sem
                  ela, uma foto em pé e outra deitada empurram o botão para
                  lugares diferentes a cada produto. */}
              <div className="flex h-[132px] w-[132px] shrink-0 items-center justify-center overflow-hidden rounded-lg border border-linha bg-superficie2">
                {foto ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img
                    src={urlArquivo(foto.url) ?? undefined}
                    alt={f.nome || "foto do produto"}
                    className="h-full w-full object-contain"
                  />
                ) : (
                  <span className="px-3 text-center text-[13px] text-suave">
                    sem foto
                  </span>
                )}
              </div>
              <div className="flex flex-col gap-2">
                <input
                  ref={seletorDaFoto}
                  id="foto-do-produto"
                  type="file"
                  accept="image/png,image/jpeg,image/webp"
                  className="hidden"
                  onChange={(e) => enviarFoto(e.target.files?.[0])}
                />
                <button
                  type="button"
                  className="btn btn-secundario"
                  disabled={enviandoFoto || !podeEditar}
                  onClick={() => seletorDaFoto.current?.click()}
                >
                  {enviandoFoto ? "Enviando…" : foto ? "Trocar a foto" : "Escolher uma foto"}
                </button>
                {foto && (
                  <button
                    type="button"
                    className="btn btn-secundario"
                    disabled={enviandoFoto || !podeEditar}
                    onClick={removerFoto}
                  >
                    Remover
                  </button>
                )}
                {/* ⚠️ **A foto é gravada NA HORA, não no salvar.** Ela sobe por
                    rota própria, e dizer isso evita a pessoa trocar a imagem,
                    sair sem salvar e achar que perdeu. */}
                <p className="max-w-[260px] text-[13px] text-suave">
                  A foto é guardada assim que você a escolhe — não precisa
                  salvar o produto.
                  {foto?.nome ? ` Arquivo atual: ${foto.nome}.` : ""}
                </p>
              </div>
            </div>
          </Cartao>

          {/* 🔑 **O nome de vitrine** (pedido do dono, 22/09/2026: *"além da
              Informação Adicional, colocar o Nome para catálogo junto"*).
              ⚠️ **Existe porque o cadastro normaliza em CAIXA ALTA**, e isso é
              certo lá dentro — código, busca e conferência de nota vivem melhor
              sem diferença de caixa. O cardápio do cliente é que não é lugar de
              gritar. */}
          <Cartao
            titulo="Como o cliente vê este produto"
            descricao="O nome e a descrição que aparecem no cardápio do site."
          >
            <div className="flex flex-col gap-4">
              <Campo
                rotulo="Nome para catálogo"
                dica={`Em branco, o cardápio usa o nome do cadastro${
                  f.nome ? ` — “${f.nome}”` : ""}.`}
              >
                <input
                  id="nome-catalogo"
                  className="campo"
                  maxLength={120}
                  disabled={!podeEditar}
                  placeholder={f.nome || "Batata Rústica"}
                  value={f.nome_catalogo}
                  onChange={(e) => set("nome_catalogo", e.target.value)}
                />
              </Campo>
            <Campo
              rotulo="Texto do catálogo"
              dica="Aparece junto do produto. Até 500 caracteres."
            >
              <textarea
                id="informacao-adicional"
                className="campo"
                rows={4}
                maxLength={500}
                disabled={!podeEditar}
                placeholder="Ex.: massa de fermentação natural, 48 horas de descanso."
                value={f.informacao_adicional}
                onChange={(e) => set("informacao_adicional", e.target.value)}
              />
            </Campo>
            </div>
            {/* ⚠️ **Não é a observação da aba Principal**, e confundir as duas
                publica recado interno na vitrine. */}
            <p className="mt-3 text-[13px] text-suave">
              Isto é o que o <b>cliente</b> lê. Recado para a equipe continua em
              Principal ▸ Observações.
            </p>
            {/* 🔑 O site em inglês e alemão (103): o Claude traduz nome e texto ao salvar;
                aqui se confere e se corrige. ⚠️ `key` na recarga: depois de salvar o produto,
                a tradução pode ter mudado. */}
            {!novo && (
              <div className="mt-4">
                <Traducoes key={`traducao-${recarga}`} tipo="produto" id={Number(id)} />
              </div>
            )}
          </Cartao>
          {/* 🔑 Cardápio Vivo (113): vídeo, restrições e adicionais — rotas próprias. */}
          {!novo && <CardapioVivoDoProduto idProduto={Number(id)} podeEditar={podeEditar} />}
        </div>
      )}

      {/* 🔑 198 (07/12/2026): a tabela de entrega do serviço "Taxa de entrega", por loja. */}
      {!novo && f.taxa_entrega && (
        <div hidden={aba !== "entrega"} className="flex flex-col gap-6">
          <EntregaDoProduto idProduto={Number(id)} podeEditar={podeEditar}
                            nomeDaLoja={(() => {
                              const u = eu?.unidades.find((x) => String(x.id) === unidadeAtual());
                              return u ? (u.apelido || u.nome) : "esta loja";
                            })()} />
        </div>
      )}

      <div hidden={aba !== "movimentacao"} className="flex flex-col gap-6">
      {!novo && f.controla_estoque ? (
        <MovimentacaoDoProduto
          key={`movimentacao-${recarga}`}
          idProduto={Number(id)}
          umEstoque={f.um_estoque || null}
          podeVerCusto={pode("estoque.saldos")}
        />
      ) : (
        <Cartao titulo="Movimentação">
          <Vazio>
            Este produto não controla estoque — ele não tem razão para mostrar.
          </Vazio>
        </Cartao>
      )}
      </div>

      {/* 🔑 1.5.09: o rodapé FIXO de salvar — o mesmo Salvar do topo, sempre à mão enquanto se rola. */}
      {podeEditar && (
        <RodapeSalvar salvando={salvando} rotulo={novo ? "Criar produto" : "Salvar"}
                      recado={!novo && (partesAlteradas > 0 || precoLoja !== precoLojaGravado)
                        ? <><span className="rodape-salvar-ponto" aria-hidden /> Alterações não salvas</> : undefined}>
          <Link href="/produtos" className="btn btn-secundario">
            Voltar
          </Link>
        </RodapeSalvar>
      )}
    </form>
    </PartesQueGravam>
  );
}
