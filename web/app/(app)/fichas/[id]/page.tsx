"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { FormEvent, useEffect, useMemo, useRef, useState } from "react";
import { api, ErroApi, urlArquivo } from "@/lib/api";
import { useAviso } from "@/components/aviso-flutuante";
import { useSessao } from "@/lib/sessao";
import { ProdutoResumo, UnidadeMedida, reais } from "@/lib/cadastros";
import BotaoExportar from "@/components/exportar";
import { Aviso, Campo, Carregando, Cartao, Confirmacao, Etiqueta } from "@/components/ui";
import BuscaCadastro, { rotuloDe } from "@/components/busca-cadastro";
import { fonteProdutos, FonteBusca, ItemBusca } from "@/lib/busca-cadastro";
import Voltar from "@/components/voltar";
import DuplicarFicha from "./duplicar";
import ModosDeRendimento, { LinhaModo } from "./rendimentos";

import { custo, plural, qtd } from "@/lib/numeros";
type Item = {
  id_insumo: number | null;
  id_subficha: number | null;
  nome?: string;
  qtd_bruta: string;
  qtd_liquida: string;
  um: string;
  fator_coccao: string;
  observacao: string;
  custo_total?: number | null;
  custo_unitario?: number | null;
  origem_custo?: string;
  aviso?: string | null;
  qtd_estoque?: number | null;
  conversao?: string | null;
  um_estoque?: string | null;
};

type Ficha = {
  id: number;
  id_produto: number;
  produto: string;
  codigo: string;
  versao: number;
  status: string;
  rendimento_qtd: number;
  rendimento_um: string | null;
  porcoes: number;
  /** Quanto vale uma porção, na unidade do rendimento. Nulo = ninguém informou. */
  porcao_qtd: number | null;
  /** A prateleira padrão do PRODUTO: encabeça a tabela de rendimentos. */
  id_local_padrao: number | null;
  local_padrao: string | null;
  /** Os modos de rendimento (migração 072). Vazio = só o Modo padrão, que é a ficha. */
  modos?: {
    id: number;
    nome: string;
    id_local: number | null;
    local: string | null;
    id_setor: number | null;
    setor: string | null;
    rendimento_qtd: number;
    porcoes: number | null;
    porcao_qtd: number | null;
    quantidade_sugerida: number | null;
    observacao: string | null;
  }[];
  tempo_preparo_min: number | null;
  modo_preparo: string | null;
  alergenos: string | null;
  observacao: string | null;
  foto_url: string | null;
  homologada_por: string | null;
  itens: Record<string, unknown>[];
  custo_total: number | null;
  custo_por_porcao: number | null;
  itens_sem_custo: number | null;
  itens_provisorios?: number | null;
  custo_completo: boolean | null;
  ve_custo: boolean;
};

type FichaListada = { id: number; id_produto: number; produto: string; versao: number; status: string };

const num = (v: string) => (v.trim() === "" ? null : Number(v.replace(",", ".")));
const texto = (v: string) => (v.trim() === "" ? null : v.trim());

const ITEM_VAZIO: Item = {
  id_insumo: null, id_subficha: null, qtd_bruta: "", qtd_liquida: "", um: "",
  fator_coccao: "1", observacao: "",
};

export default function EditorFicha() {
  const aviso = useAviso();
  const { id } = useParams<{ id: string }>();
  const nova = id === "nova";
  const router = useRouter();
  const { pode } = useSessao();
  const podeEditar = pode("fichas.editar");
  const podeHomologar = pode("fichas.homologar");
  const veCusto = pode("fichas.custos");

  const [ficha, setFicha] = useState<Ficha | null>(null);
  const [idProduto, setIdProduto] = useState("");
  // 🔑 **Quem vem do cadastro do produto já escolheu o produto**
  // (`/fichas/nova?produto=123`). Sem isto a pessoa clicava em "criar a ficha"
  // do cappuccino e caía num formulário em branco, procurando o cappuccino.
  // (Nasceu para a fila "Por onde começar", que saiu da tela em 26/10/2026.)
  // ⚠️ Num efeito, lendo a barra de endereço: a página é pré-renderizada, e ler
  // isso na primeira pintura daria HTML diferente do do servidor.
  useEffect(() => {
    if (!nova) return;
    const pedido = new URLSearchParams(window.location.search).get("produto");
    if (!pedido || !/^\d+$/.test(pedido)) return;
    setIdProduto(pedido);
    // ⚠️ O campo mostra o RÓTULO, não o id: sem buscar o nome, o produto estaria
    // escolhido por dentro e o campo continuaria em branco na tela.
    api
      .get<{ id: number; codigo: string | null; nome: string }>(`/produtos/${pedido}`)
      .then((p) => setRotuloProduto(rotuloDe({ id: p.id, codigo: p.codigo, nome: p.nome })))
      .catch(() => setIdProduto(""));
  }, [nova]);
  const [rotuloProduto, setRotuloProduto] = useState("");
  const [cabecalho, setCabecalho] = useState({
    rendimento_qtd: "1", rendimento_um: "", porcoes: "1", porcao_qtd: "",
    tempo_preparo_min: "",
    modo_preparo: "", alergenos: "", observacao: "",
  });
  const [itens, setItens] = useState<Item[]>([{ ...ITEM_VAZIO }]);
  const [fichas, setFichas] = useState<FichaListada[]>([]);
  const [enviandoFoto, setEnviandoFoto] = useState(false);
  /**
   * 🔑 **A soma dos ingredientes, como SUGESTÃO** (12/09/2026, pedido do dono:
   * *"de onde vem o rendimento? tem como ser gerado automaticamente? o sistema
   * que a cliente usa soma todos os ingredientes"*).
   *
   * ⚠️ **Sugestão, nunca escrita sozinha.** `rendimento_qtd` DIVIDE o consumo na
   * produção (`lotes = quantidade ÷ rendimento`): recalcular ao salvar mudaria o
   * custo unitário de tudo que a ficha produz, calado. E há receita em que a soma
   * não é o rendimento — massa que descansa, calda que reduz de propósito. Quem
   * decide é quem lê; o botão "usar" é de um clique.
   *
   * ⚠️ **A conta vem do SERVIDOR** (`POST /fichas/rendimento-sugerido`): converter
   * G/ML/UN aqui seria uma segunda régua de conversão, e ela divergiria da do
   * motor de custos no primeiro ajuste.
   */
  const [sugestao, setSugestao] = useState<{
    qtd: number;
    um: string;
    itens_fora: { nome: string; um: string | null }[];
    assumiu_densidade: boolean;
  } | null>(null);
  const seletorFoto = useRef<HTMLInputElement>(null);
  // 🔑 **Na tela de CRIAR a ficha ainda não tem id, e a foto não teria para
  // onde ir.** A primeira versão simplesmente escondia o cartão ali — e quem
  // estava cadastrando o prato, com a foto na mão, não achava onde pôr. Agora
  // a imagem fica guardada aqui e sobe assim que a ficha nasce.
  const [fotoPendente, setFotoPendente] = useState<File | null>(null);
  const [previaFoto, setPrevia] = useState<string | null>(null);
  const [ums, setUms] = useState<UnidadeMedida[]>([]);
  const [carregando, setCarregando] = useState(!nova);
  /**
   * 🔑 **Rascunho se EXCLUI** (13/09/2026, pedido do dono). Arquivar existe para
   * não quebrar o passado — ficha publicada apurou custo e o histórico aponta para
   * ela. Rascunho não tem passado nenhum, e uma lista cheia de tentativas
   * arquivadas é ruído que ninguém pode limpar.
   *
   * ⚠️ **O servidor é quem decide**, e faz as duas coisas no mesmo `DELETE`: em
   * rascunho exclui, em homologada arquiva, e recusa quando o dado trava (usada
   * como sub-ficha, produção registrada). A tela só oferece o botão onde ele faz
   * sentido — mas não é ela a guarda.
   */
  const [excluindo, setExcluindo] = useState(false);
  /**
   * 🔑 **As prateleiras com rendimento próprio** (13/09/2026, pedido do dono:
   * *"o destino é o local padrão do produto, e assim gerados os seus
   * rendimentos; caso eu adicione um novo local, adicionar uma nova linha"*).
   * ⚠️ Vivem no estado da PÁGINA porque salvam junto com ela: o cartão anterior
   * tinha botão próprio, e uma mudança só exigia salvar duas vezes.
   */
  const [destinos, setDestinos] = useState<LinhaModo[]>([]);
  const [salvando, setSalvando] = useState(false);
  const [erro, setErro] = useState("");

  useEffect(() => {
    Promise.all([
      api.get<UnidadeMedida[]>("/unidades-medida"),
      api.get<FichaListada[]>("/fichas"),
    ])
      .then(([u, fs]) => {
        setUms(u);
        setFichas(fs);
      })
      .catch((e) => setErro(e.message));
  }, []);

  const carregar = async () => {
    const f = await api.get<Ficha>(`/fichas/${id}`);
    setFicha(f);
    setIdProduto(String(f.id_produto));
    setCabecalho({
      rendimento_qtd: String(f.rendimento_qtd ?? 1),
      rendimento_um: f.rendimento_um ?? "",
      porcoes: String(f.porcoes ?? 1),
      porcao_qtd: f.porcao_qtd === null || f.porcao_qtd === undefined
        ? "" : String(f.porcao_qtd),
      tempo_preparo_min: f.tempo_preparo_min?.toString() ?? "",
      modo_preparo: f.modo_preparo ?? "",
      alergenos: f.alergenos ?? "",
      observacao: f.observacao ?? "",
    });
    setDestinos(
      (f.modos ?? []).map((d) => ({
        nome: d.nome,
        id_local: d.id_local,
        id_setor: d.id_setor,
        rendimento_qtd: String(d.rendimento_qtd ?? ""),
        porcoes: d.porcoes === null || d.porcoes === undefined ? "" : String(d.porcoes),
        porcao_qtd:
          d.porcao_qtd === null || d.porcao_qtd === undefined ? "" : String(d.porcao_qtd),
        quantidade_sugerida:
          d.quantidade_sugerida === null || d.quantidade_sugerida === undefined
            ? ""
            : String(d.quantidade_sugerida),
        observacao: d.observacao ?? "",
      })),
    );
    setItens(
      f.itens.map((i) => ({
        id_insumo: (i.id_insumo as number) ?? null,
        id_subficha: (i.id_subficha as number) ?? null,
        nome: i.nome as string,
        qtd_bruta: String(i.qtd_bruta ?? ""),
        qtd_liquida: i.qtd_liquida === null || i.qtd_liquida === undefined ? "" : String(i.qtd_liquida),
        um: (i.um as string) ?? "",
        fator_coccao: String(i.fator_coccao ?? 1),
        observacao: (i.observacao as string) ?? "",
        custo_total: i.custo_total as number | null,
        custo_unitario: i.custo_unitario as number | null,
        origem_custo: i.origem_custo as string,
        aviso: i.aviso as string | null,
        qtd_estoque: i.qtd_estoque as number | null,
        conversao: i.conversao as string | null,
        um_estoque: i.um_estoque as string | null,
      })),
    );
  };

  useEffect(() => {
    if (nova) return;
    carregar()
      .catch((e) => setErro(e.message))
      .finally(() => setCarregando(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id, nova]);

  const travada = ficha?.status === "HOMOLOGADA" || ficha?.status === "ARQUIVADA";
  const editavel = podeEditar && !travada;

  // A prévia local do arquivo escolhido, antes de existir URL no servidor.
  // ⚠️ `revokeObjectURL` na limpeza: sem ele cada troca de arquivo deixa um
  // blob preso na memória da aba.
  useEffect(() => {
    if (!fotoPendente) {
      setPrevia(null);
      return;
    }
    const url = URL.createObjectURL(fotoPendente);
    setPrevia(url);
    return () => URL.revokeObjectURL(url);
  }, [fotoPendente]);

  /** 🔑 A foto do prato pronto — o que a cozinha compara com o que está na mão.

      ⚠️ Vale mesmo com a ficha HOMOLOGADA, ao contrário do resto do formulário.
      O prato só pode ser fotografado depois de feito, e ele é feito depois de a
      ficha ser publicada: exigir uma versão nova para pendurar a imagem criaria
      uma versão que não difere em nada, e cada versão carrega custo histórico. */
  async function enviarFoto(arquivo: File) {
    setEnviandoFoto(true);
    try {
      const corpo = new FormData();
      corpo.append("arquivo", arquivo);
      const r = await api.upload<{ foto_url: string }>(`/fichas/${id}/foto`, corpo);
      setFicha((f) => (f ? { ...f, foto_url: r.foto_url } : f));
      aviso.sucesso("Foto atualizada.");
    } catch (err) {
      aviso.erro(err instanceof ErroApi ? err.message : "Não foi possível enviar a imagem");
    } finally {
      setEnviandoFoto(false);
      // Sem isto, escolher o MESMO arquivo de novo não dispara o `change`.
      if (seletorFoto.current) seletorFoto.current.value = "";
    }
  }

  async function removerFoto() {
    try {
      await api.delete(`/fichas/${id}/foto`);
      setFicha((f) => (f ? { ...f, foto_url: null } : f));
      aviso.sucesso("Foto removida.");
    } catch (err) {
      aviso.erro(err instanceof Error ? err.message : "Não foi possível remover");
    }
  }

  const corpoItens = () =>
    itens
      .filter((i) => (i.id_insumo || i.id_subficha) && num(i.qtd_bruta))
      .map((i, ordem) => ({
        id_insumo: i.id_insumo,
        id_subficha: i.id_subficha,
        qtd_bruta: num(i.qtd_bruta),
        qtd_liquida: num(i.qtd_liquida),
        um: texto(i.um),
        fator_coccao: num(i.fator_coccao) ?? 1,
        observacao: texto(i.observacao),
        ordem,
      }));

  // ⚠️ **Debounce, e só com o que já dá para somar.** A pessoa digita "2", "25",
  // "250" no mesmo campo: pedir a cada tecla seria três pedidos e duas respostas
  // fora de ordem. E sem item nenhum não há soma — o cartão não mostra nada em
  // vez de mostrar zero, que pareceria uma afirmação.
  useEffect(() => {
    if (!editavel) return;
    const corpo = corpoItens();
    if (!corpo.length) {
      setSugestao(null);
      return;
    }
    let valeu = true;
    const t = setTimeout(() => {
      api
        .post<typeof sugestao>("/fichas/rendimento-sugerido", {
          itens: corpo,
          um: texto(cabecalho.rendimento_um),
        })
        .then((r) => valeu && setSugestao(r))
        .catch(() => valeu && setSugestao(null));
    }, 600);
    return () => {
      valeu = false;
      clearTimeout(t);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [editavel, JSON.stringify(itens), cabecalho.rendimento_um]);

  /**
   * 🔑 **O custo AO VIVO, enquanto a receita é montada** (15/09/2026, pedido do
   * dono: *"na ficha técnica, ao ir preenchendo os dados dos insumos, os
   * valores demonstrados poderiam já ir ajustando na tela"*).
   *
   * Até aqui o custo de cada linha e os três totais só mudavam DEPOIS de
   * salvar: quem montava a receita escrevia no escuro, e um número estranho no
   * fim não dizia qual linha o causara.
   *
   * ⚠️ **A conta vem do SERVIDOR** (`POST /fichas/previa-de-custo`), como a do
   * rendimento. Ela é a cascata inteira — custo médio, último preço do
   * fornecedor, custo de referência, conversão de unidade e sub-ficha pelo
   * rendimento dela — e reescrevê-la aqui criaria a segunda versão da mesma
   * regra, que divergiria no primeiro ajuste.
   *
   * ⚠️ **Casa por ÍNDICE da linha**, e por isso vai uma entrada para cada item
   * com insumo escolhido, mesmo sem quantidade: mandar só as linhas "prontas"
   * faria o custo aparecer na linha errada assim que uma delas ficasse de fora.
   */
  const [custoAoVivo, setCustoAoVivo] = useState<{
    itens: Record<number, { custo_total: number | null; origem_custo: string;
                            aviso: string | null; qtd_estoque: number | null;
                            um_estoque: string | null }>;
    custo_total: number | null;
    custo_por_porcao: number | null;
    itens_sem_custo: number;
    itens_provisorios?: number;
    completo: boolean;
  } | null>(null);

  useEffect(() => {
    if (!editavel || !veCusto) return;
    const posicoes: number[] = [];
    const corpo = itens.flatMap((i, idx) => {
      if (!i.id_insumo && !i.id_subficha) return [];
      posicoes.push(idx);
      return [{
        id_insumo: i.id_insumo,
        id_subficha: i.id_subficha,
        qtd_bruta: num(i.qtd_bruta) ?? 0,
        qtd_liquida: num(i.qtd_liquida),
        um: texto(i.um),
        fator_coccao: num(i.fator_coccao) ?? 1,
        ordem: idx,
      }];
    });
    if (!corpo.length) {
      setCustoAoVivo(null);
      return;
    }
    let valeu = true;
    // ⚠️ Mesmo debounce do rendimento: quem digita "2", "25", "250" faria três
    // pedidos e receberia duas respostas fora de ordem.
    const t = setTimeout(() => {
      api
        .post<{ itens: { custo_total: number | null; origem_custo: string;
                         aviso: string | null; qtd_estoque: number | null;
                         um_estoque: string | null }[];
                custo_total: number | null; custo_por_porcao: number | null;
                itens_sem_custo: number; itens_provisorios?: number;
                completo: boolean }>(
          "/fichas/previa-de-custo",
          {
            itens: corpo,
            rendimento_qtd: num(cabecalho.rendimento_qtd),
            rendimento_um: texto(cabecalho.rendimento_um),
            porcoes: num(cabecalho.porcoes),
          },
        )
        .then((r) => {
          if (!valeu) return;
          const porLinha: Record<number, (typeof r.itens)[number]> = {};
          r.itens.forEach((linha, k) => {
            const onde = posicoes[k];
            if (onde !== undefined) porLinha[onde] = linha;
          });
          setCustoAoVivo({ ...r, itens: porLinha });
        })
        .catch(() => valeu && setCustoAoVivo(null));
    }, 500);
    return () => {
      valeu = false;
      clearTimeout(t);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [editavel, veCusto, JSON.stringify(itens), cabecalho.rendimento_qtd,
      cabecalho.rendimento_um, cabecalho.porcoes]);

  /** Porções e tamanho da porção são o MESMO dado visto de dois lados.
   *
   * 🔑 **Pedido do dono:** *"hoje temos somente a quantidade de porções, mas
   * podemos ter ao contrário: informar os gramas/kg/un e ele calcular quantas
   * porções rende"*.
   *
   * ⚠️ **Mexer num recalcula o OUTRO, e só na digitação.** Fazer isso num efeito
   * sobre os três campos criaria ida e volta: porções mexe no tamanho, que mexe
   * nas porções. Aqui cada mão escreve uma vez.
   * ⚠️ **Trocar o rendimento mantém o TAMANHO e refaz as porções** — quando o
   * tamanho foi informado. É o que a cozinha fixa: mais massa não muda a fatia,
   * muda quantas fatias saem.
   */
  function mudarRendimento(valor: string) {
    setCabecalho((c) => {
      const tamanho = num(c.porcao_qtd);
      const rend = num(valor);
      if (!tamanho || !rend) return { ...c, rendimento_qtd: valor };
      const porcoes = Math.round((rend / tamanho) * 100) / 100;
      return { ...c, rendimento_qtd: valor, porcoes: porcoes > 0 ? String(porcoes) : c.porcoes };
    });
  }

  function mudarPorcoes(valor: string) {
    setCabecalho((c) => {
      const rend = num(c.rendimento_qtd);
      const porcoes = num(valor);
      if (!rend || !porcoes) return { ...c, porcoes: valor };
      const tamanho = Math.round((rend / porcoes) * 10000) / 10000;
      return { ...c, porcoes: valor, porcao_qtd: tamanho > 0 ? String(tamanho) : "" };
    });
  }

  function mudarPorcao(valor: string) {
    setCabecalho((c) => {
      const rend = num(c.rendimento_qtd);
      const tamanho = num(valor);
      if (!rend || !tamanho) return { ...c, porcao_qtd: valor };
      const porcoes = Math.round((rend / tamanho) * 100) / 100;
      return { ...c, porcao_qtd: valor, porcoes: porcoes > 0 ? String(porcoes) : c.porcoes };
    });
  }

  async function salvar(e: FormEvent) {
    e.preventDefault();
    setSalvando(true);
    setErro("");
    const corpo = {
      rendimento_qtd: num(cabecalho.rendimento_qtd) ?? 1,
      rendimento_um: texto(cabecalho.rendimento_um),
      porcoes: num(cabecalho.porcoes) ?? 1,
      // ⚠️ Vazio vai como NULO, não como 1: "ninguém informou o tamanho" é
      // diferente de "a porção vale uma unidade".
      porcao_qtd: num(cabecalho.porcao_qtd),
      tempo_preparo_min: num(cabecalho.tempo_preparo_min),
      modo_preparo: texto(cabecalho.modo_preparo),
      alergenos: texto(cabecalho.alergenos),
      observacao: texto(cabecalho.observacao),
      itens: corpoItens(),
    };
    try {
      if (nova) {
        const r = await api.post<{ id: number }>("/fichas", {
          ...corpo,
          id_produto: Number(idProduto),
        });
        // ⚠️ **A ficha JÁ EXISTE daqui em diante.** Se o envio da foto falhar,
        // a mensagem tem de dizer isso — "não foi possível salvar" mandaria a
        // pessoa cadastrar tudo de novo e criaria uma segunda ficha do mesmo
        // prato. Por isso o try é só do upload, e a frase é outra.
        if (fotoPendente) {
          try {
            const fd = new FormData();
            fd.append("arquivo", fotoPendente);
            await api.upload(`/fichas/${r.id}/foto`, fd);
            setFotoPendente(null);
          } catch (errFoto) {
            aviso.erro(
              `Ficha criada, mas a foto não subiu: ${
                errFoto instanceof Error ? errFoto.message : "falha no envio"
              }. Envie de novo na tela da ficha.`,
            );
          }
        }
        router.replace(`/fichas/${r.id}`);
        // Criar uma ficha e não dizer nada era o pior caso: a tela trocava de
        // endereço e nada confirmava que gravou.
        aviso.sucesso("Ficha criada.", {
          texto: "criar outra",
          ao: () => router.push("/fichas/nova"),
        });
      } else {
        await api.put(`/fichas/${id}`, corpo);
        // 🔑 **Os modos vão na MESMA ação de salvar** (13/09/2026, pedido do
        // dono). Eles eram um cartão com botão próprio; juntos no cabeçalho,
        // salvar duas vezes para uma mudança só seria atrito puro.
        // ⚠️ **Depois do PUT da ficha, nunca antes**: se a ficha recusar (uma
        // homologada, por exemplo), os modos não podem ter mudado sozinhos.
        // ⚠️ Linha sem NOME ou sem rendimento não vai: é linha que a pessoa abriu
        // e não preencheu, e mandá-la faria o servidor recusar o lote todo. O
        // nome é o que decide, não a prateleira — modo sem destino é legítimo,
        // ele só não vem pré-escolhido.
        await api.put(`/fichas/${id}/modos`, {
          itens: destinos
            .filter((d) => d.nome.trim() && num(d.rendimento_qtd))
            .map((d) => ({
              nome: d.nome.trim(),
              id_local: d.id_local ? Number(d.id_local) : null,
              id_setor: d.id_setor ? Number(d.id_setor) : null,
              rendimento_qtd: num(d.rendimento_qtd),
              porcoes: num(d.porcoes),
              porcao_qtd: num(d.porcao_qtd),
              quantidade_sugerida: num(d.quantidade_sugerida),
              observacao: texto(d.observacao),
            })),
        });
        await carregar();
        aviso.sucesso("Ficha salva.");
      }
    } catch (err) {
      aviso.erro(err instanceof Error ? err.message : "Não foi possível salvar");
    } finally {
      setSalvando(false);
    }
  }

  async function acao(caminho: string, mensagem: string, irPara?: (r: { id: number }) => string) {
    setErro("");
    try {
      const r = await api.post<{ id: number }>(`/fichas/${id}/${caminho}`);
      if (irPara) router.push(irPara(r));
      else {
        await carregar();
        aviso.sucesso(mensagem);
      }
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível concluir");
    }
  }

  async function excluirRascunho() {
    setExcluindo(false);
    try {
      const r = await api.delete<{ message: string }>(`/fichas/${id}`);
      aviso.sucesso(r.message);
      router.push("/fichas");
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível excluir");
    }
  }

  /** As versões DESTE produto, para o seletor do cabeçalho.
   *
   * 🔑 **Vem do SERVIDOR, filtrada por produto — e a primeira versão não vinha.**
   * Ela saía de `fichas`, a lista geral já carregada na tela, "porque vem
   * completa de propósito". Só que `GET /fichas` tem **limite de 200**: passando
   * disso, a outra versão do mesmo produto simplesmente não está na lista, e o
   * seletor **some sozinho** — sem erro, sem aviso, e sem porta para as versões
   * antigas. Foi medido: a base local cruzou 239 fichas e a checagem da bateria
   * caiu do nada, parecendo instabilidade.
   * ⚠️ É a mesma família do "lista sem total é lista mentirosa" que Compras já
   * pagou: toda lista que pode crescer precisa ser perguntada com o filtro, não
   * filtrada depois.
   * ⚠️ Ordem decrescente: a versão nova é a que se procura. */
  const [versoesDoProduto, setVersoesDoProduto] = useState<FichaListada[]>([]);
  useEffect(() => {
    if (!ficha?.id_produto) {
      setVersoesDoProduto([]);
      return;
    }
    let vivo = true;
    api
      .get<FichaListada[]>(`/fichas?id_produto=${ficha.id_produto}&limite=200`)
      .then((vs) => vivo && setVersoesDoProduto([...vs].sort((a, b) => b.versao - a.versao)))
      .catch(() => vivo && setVersoesDoProduto([]));
    return () => {
      vivo = false;
    };
  }, [ficha?.id_produto]);

  const opcoesSubficha = useMemo(
    () => fichas.filter((f) => String(f.id) !== id && f.status !== "ARQUIVADA"),
    [fichas, id],
  );

  /**
   * A linha da ficha aceita duas coisas: um insumo do cadastro ou um preparo
   * com ficha própria. Os insumos são muitos e vêm do servidor; os preparos são
   * poucos e já estão carregados — a busca junta os dois numa lista só.
   *
   * ⚠️ O id do preparo entra NEGATIVO. É o que deixa produto 5 e ficha 5
   * conviverem na mesma lista sem se confundirem, e decodificar é só olhar o
   * sinal.
   */
  /**
   * O que esta ficha PRODUZ — só produto produzido, buscado no servidor.
   *
   * ⚠️ O filtro do tipo vai como parâmetro da consulta (`extra`), não como
   * peneira no navegador: filtrar depois cortaria a página trazida e a busca
   * diria "nenhum resultado" para um prato que existe na página seguinte.
   */
  const fonteProduzidos = useMemo<FonteBusca>(
    () => ({
      ...fonteProdutos("tipo=PRODUZIDO"),
      titulo: "Buscar produto produzido",
      singular: "produto",
    }),
    [],
  );

  const fonteInsumoOuPreparo = useMemo<FonteBusca>(() => {
    const produtos = fonteProdutos("controla_estoque=true");
    return {
      titulo: "Buscar insumo ou preparo",
      placeholder: "código ou nome",
      singular: "insumo",
      // ⚠️ **Fonte COMPOSTA: preparos em memoria + produtos do servidor.** Ela
      // ignorava o `offset` e repetia os preparos em TODA pagina — na pagina 2
      // apareceriam de novo, empurrando os produtos e mentindo o total. Agora os
      // preparos entram so na primeira pagina, e o deslocamento dos produtos
      // desconta o espaco que eles ocuparam.
      async buscar(termo, limite, offset = 0) {
        const alvo = termo.trim().toLowerCase();
        const preparos: ItemBusca[] = opcoesSubficha
          .filter((f) => !alvo || (f.produto ?? "").toLowerCase().includes(alvo))
          .map((f) => ({
            id: -f.id,
            codigo: null,
            nome: f.produto,
            detalhe: `preparo com ficha · v${f.versao}`,
          }));
        const naPrimeira = offset === 0 ? preparos : [];
        const r = await produtos.buscar(
          termo,
          limite - naPrimeira.length,
          Math.max(0, offset - preparos.length),
        );
        return {
          itens: [...naPrimeira, ...r.itens],
          // ⚠️ Nulo continua nulo: e "o servidor nao disse", e quem chama guarda
          // o que ja tinha. Somar os preparos a um nulo daria o numero deles.
          total: r.total === null ? null : r.total + preparos.length,
        };
      },
    };
  }, [opcoesSubficha]);

  if (carregando) return <Carregando />;

  return (
    <form onSubmit={salvar} className="flex flex-col gap-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div className="min-w-0">
          <Voltar href="/fichas">
            fichas técnicas
          </Voltar>
          <h1 className="mt-1 break-words text-[26px] font-bold tracking-tight sm:text-[30px]">
            {nova ? "Nova ficha" : ficha?.produto}
          </h1>
          {ficha && (
            <div className="mt-1.5 flex flex-wrap items-center gap-2">
              {/* 🔑 **Todas as versões, num seletor** (13/09/2026, pedido do dono:
                  *"dentro da ficha, poderia ter uma seleção de versão para
                  visualizar todas"*). A lista passou a mostrar uma linha por
                  produto — sem isto, as versões antigas deixariam de ter porta.
                  ⚠️ Só aparece quando existe mais de uma: um seletor de um item é
                  um controle que não controla nada. */}
              {versoesDoProduto.length > 1 ? (
                <select
                  className="campo w-auto py-1 text-[13px]"
                  aria-label="Versão da ficha"
                  value={ficha.id}
                  onChange={(e) => router.push(`/fichas/${e.target.value}`)}
                >
                  {versoesDoProduto.map((v) => (
                    <option key={v.id} value={v.id}>
                      v{v.versao} · {v.status.toLowerCase()}
                    </option>
                  ))}
                </select>
              ) : (
                <Etiqueta>v{ficha.versao}</Etiqueta>
              )}
              <Etiqueta cor={ficha.status === "HOMOLOGADA" ? "erva" : "alerta"}>
                {ficha.status.toLowerCase()}
              </Etiqueta>
              {ficha.homologada_por && (
                <span className="text-[13px] text-suave">por {ficha.homologada_por}</span>
              )}
            </div>
          )}
        </div>
        <div className="flex flex-wrap gap-2">
          {/* ⚠️ A ficha existe para ser SEGUIDA, e quem segue está de pé na
              cozinha — não na frente do monitor. Sem o papel, a receita fica
              presa numa tela que ninguém leva para perto do fogão.
              O custo NÃO sai para quem não tem `fichas.custos`: quem esconde é
              o servidor, senão o PDF viraria a porta lateral que a regra do
              router de fichas existe para fechar. */}
          {!nova && ficha && (
            <BotaoExportar
              relatorio={`ficha/${ficha.id}`}
              rotulo="Imprimir ficha"
              formatoPadrao="pdf"
              avulso={{
                rotulo: `Ficha técnica — ${ficha.produto}`,
                descricao:
                  "O cartão da receita, para pendurar na cozinha. Em PDF sai pronto para imprimir.",
              }}
            />
          )}
          {/* 🔑 **A folha que fica NA COZINHA** (08/10/2026, pedido do dono): sem
              custo nenhum — mesmo para quem pode ver, que é quem imprime — e com o
              quadro ao lado da foto reduzido ao que se usa na bancada. É o
              servidor que tira, não a tela. */}
          {!nova && ficha && (
            <BotaoExportar
              relatorio={`ficha/${ficha.id}`}
              rotulo="Imprimir operacional"
              formatoPadrao="pdf"
              iniciais={{ operacional: true }}
              avulso={{
                rotulo: `Ficha operacional — ${ficha.produto}`,
                descricao:
                  "A folha da cozinha: ingredientes, quantidades e preparo. Sem custos e sem os dados de cadastro.",
              }}
            />
          )}
          {!nova && podeEditar && travada && (
            <button
              type="button"
              className="btn btn-secundario"
              onClick={() => acao("nova-versao", "", (r) => `/fichas/${r.id}`)}
            >
              Criar nova versão
            </button>
          )}
          {/* ⚠️ **Aparece em rascunho TAMBÉM**, ao contrário de "nova versão":
              copiar não muda esta ficha, e a base de uma receita nova costuma
              estar justamente na que ainda se está escrevendo. */}
          {/* ⚠️ Só em RASCUNHO: em ficha publicada o mesmo endpoint arquiva, e
              oferecer "excluir" ali faria a tela prometer o que o servidor não
              faz. */}
          {!nova && podeEditar && ficha?.status === "RASCUNHO" && (
            <button
              type="button"
              className="btn btn-secundario"
              onClick={() => setExcluindo(true)}
            >
              Excluir rascunho
            </button>
          )}
          {!nova && podeEditar && ficha && (
            <DuplicarFicha
              idFicha={ficha.id}
              produtoAtual={ficha.produto}
              fichasDoSistema={fichas}
            />
          )}
          {!nova && podeHomologar && ficha?.status === "RASCUNHO" && (
            <button
              type="button"
              className="btn btn-secundario"
              onClick={() => acao("homologar", "Ficha homologada — agora é a versão em uso.")}
            >
              Homologar
            </button>
          )}
          {editavel && (
            <button className="btn btn-primario" type="submit" aria-busy={salvando} disabled={salvando}>
              {salvando ? "Salvando…" : nova ? "Criar ficha" : "Salvar"}
            </button>
          )}
        </div>
      </header>

      {excluindo && (
        <Confirmacao
          titulo="Excluir este rascunho?"
          perigo
          rotuloConfirmar="Sim, excluir"
          aoConfirmar={excluirRascunho}
          aoCancelar={() => setExcluindo(false)}
        >
          <p>
            A receita e os destinos dela somem, e <b>não há como desfazer</b>. Rascunho nunca
            foi homologado nem produziu nada, então nenhum custo apurado depende dele.
          </p>
          <p className="mt-2">
            Se este rascunho for usado como <b>sub-ficha</b> em outra receita, o servidor recusa
            e diz onde está o vínculo.
          </p>
        </Confirmacao>
      )}

      {erro && <Aviso tipo="erro">{erro}</Aviso>}
      {travada && (
        <Aviso tipo="info">
          {ficha?.status === "HOMOLOGADA"
            ? "Ficha homologada não é editável — mudar a receita publicada mudaria o custo já apurado. Crie uma nova versão."
            : "Ficha arquivada: só leitura."}
        </Aviso>
      )}
      {!podeEditar && <Aviso tipo="info">Você tem acesso de leitura às fichas.</Aviso>}

      <Cartao titulo="O que esta ficha produz">
        {/* 🔑 **O produto ocupa a PRIMEIRA linha sozinho** (13/09/2026, pedido do
            dono: *"no cabeçalho poderia ter uma linha com o produto, e na segunda
            com as demais informações"*). Ele dividia a grade com rendimento e
            porções, e o campo do tamanho da porção (de ontem) apertou os quatro
            numa linha só — o nome do prato, que é o que identifica a ficha,
            ficava do tamanho de um campo numérico.
            ⚠️ São dois blocos, não uma grade de quatro com `col-span`: o produto é
            busca (largura variável) e os outros três são números curtos. Uma
            grade só faria a busca encolher junto com eles no meio do caminho. */}
        <div className="grid gap-4">
          {/* ⚠️ **BUSCA, não `<select>`.** A lista vinha de
              `/produtos?tipo=PRODUZIDO` e o endpoint pagina: eram os 200
              primeiros em ordem alfabética. Enquanto a casa tinha dezenas de
              pratos ninguém notou; ao importar o cardápio do PDV (627 itens), o
              prato que se queria virou invisível — e o pior é que o `<select>`
              não tem como dizer isso. A tela ficava certa, o produto simplesmente
              não estava lá, e o formulário recusava salvar sem explicar.
              Produto NÃO é "poucos por natureza": é exatamente o caso para que
              `BuscaCadastro` existe. */}
          <Campo rotulo="Unidade do rendimento" dica="em que a receita rende">
            <select
              className="campo"
              disabled={!editavel}
              aria-label="Unidade do rendimento"
              value={cabecalho.rendimento_um}
              onChange={(e) => setCabecalho({ ...cabecalho, rendimento_um: e.target.value })}
            >
              <option value="">un.</option>
              {ums.map((u) => (
                <option key={u.sigla} value={u.sigla}>
                  {u.sigla}
                </option>
              ))}
            </select>
          </Campo>
          <Campo rotulo="Produto">
            {nova ? (
              <BuscaCadastro
                fonte={fonteProduzidos}
                required
                selecionado={
                  idProduto ? { id: Number(idProduto), rotulo: rotuloProduto } : null
                }
                aoEscolher={(item: ItemBusca | null) => {
                  setIdProduto(item ? String(item.id) : "");
                  setRotuloProduto(item ? rotuloDe(item) : "");
                }}
              />
            ) : (
              <input className="campo" value={ficha?.produto ?? ""} disabled />
            )}
          </Campo>
        </div>

        {/* 🔑 **O rendimento virou uma TABELA de destinos** (13/09/2026, pedido do
            dono). Rendimento, porções e tamanho da porção eram três campos soltos
            aqui, e os destinos com rendimento próprio moravam num cartão separado
            lá embaixo — duas telas para a mesma pergunta ("quanto rende, e onde").
            Agora a primeira linha é a prateleira padrão do produto (que são os
            campos da própria ficha, valendo para toda prateleira sem linha) e cada
            destino novo entra como mais uma linha, já preenchida igual ao padrão.
            ⚠️ Os três campos continuam existindo no cabeçalho da ficha e no banco:
            o que mudou é o que a tela diz que eles são. Nenhuma ficha existente
            muda de comportamento. */}
        <ModosDeRendimento
          idFicha={nova ? null : Number(id)}
          localPadrao={ficha?.local_padrao ?? null}
          um={cabecalho.rendimento_um || null}
          editavel={editavel}
          padrao={{
            rendimento_qtd: cabecalho.rendimento_qtd,
            porcoes: cabecalho.porcoes,
            porcao_qtd: cabecalho.porcao_qtd,
          }}
          aoMudarPadrao={(campo, valor) => {
            // As três contas continuam valendo: mexer num recalcula o outro.
            if (campo === "rendimento_qtd") mudarRendimento(valor);
            else if (campo === "porcoes") mudarPorcoes(valor);
            else mudarPorcao(valor);
          }}
          extras={destinos}
          aoMudarExtras={setDestinos}
        />

        {/* 🔑 **De onde vem o rendimento**: da soma dos ingredientes, quando eles
            sabem dizer. Fica ao pé da TABELA e aplica no padrão, que é a linha da
            própria ficha — nunca escrito sozinho.
            ⚠️ **Ele morava dentro do campo Rendimento e foi embora junto com ele**
            quando os três campos viraram tabela: a bateria pegou, com as três
            checagens do recurso caindo de uma vez. Refatorar tela é isto — o que
            estava pendurado no que saiu some sem avisar. */}
        {sugestao && sugestao.qtd > 0 && (
          <p className="mt-3 text-[12.5px] leading-snug text-suave">
            A soma dos ingredientes dá{" "}
            <b className="mono text-tinta">
              {qtd(sugestao.qtd)} {sugestao.um}
            </b>
            {editavel && (
              <>
                {" · "}
                <button
                  type="button"
                  className="link-acao"
                  onClick={() => mudarRendimento(String(sugestao.qtd).replace(",", "."))}
                >
                  usar
                </button>
              </>
            )}
            {sugestao.assumiu_densidade && (
              <span className="block">
                considerando <b>1 ML = 1 G</b> nos líquidos.
              </span>
            )}
            {sugestao.itens_fora.length > 0 && (
              <span className="block text-alerta">
                fora da conta:{" "}
                {sugestao.itens_fora.map((x) => `${x.nome} (${x.um ?? "—"})`).join(", ")} —
                cadastre o peso de uma unidade no produto para ele entrar.
              </span>
            )}
          </p>
        )}
      </Cartao>

      {/* 🔑 **O "Adicionar linha" fica NO FIM da lista** (13/09/2026, pedido do
          dono: "o botão sempre fica no topo, mas pode colocar no fim dos itens,
          fica a usabilidade melhor"). Ele era a `acao` do cartão, e `acao` mora no
          cabeçalho: quem acabou de preencher a última linha estava no rodapé da
          lista e tinha de subir a tela para pedir a próxima — numa receita de doze
          ingredientes, doze vezes. Agora a mão continua onde o olho está.
          ⚠️ O cartão fica SEM `acao`, e é por isso que este comentário existe: a
          tentação é devolver o botão para lá por simetria com os outros cartões. */}
      <Cartao
        titulo="Ingredientes"
        descricao="A quantidade bruta é a que sai do estoque — é ela que custa. A líquida é o que sobra depois de limpar."
      >
        {/* ⚠️ O `id` existe para a bateria achar as LINHAS sem depender de classe:
            o resumo de custo logo abaixo também é `rounded`, e a checagem da ordem
            do botão media contra ele. Mesmo padrão de `#locais-do-produto`. */}
        <div id="itens-da-ficha" className="flex flex-col gap-3">
          {itens.map((item, i) => {
            const alvo = item.id_subficha ? `sub:${item.id_subficha}` : item.id_insumo ? `ins:${item.id_insumo}` : "";
            const fc =
              num(item.qtd_bruta) && num(item.qtd_liquida)
                ? (num(item.qtd_bruta)! / num(item.qtd_liquida)!).toFixed(3)
                : null;
            return (
              <div key={i} className="rounded border border-linha p-3">
                <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-[minmax(0,2fr)_90px_90px_90px_auto]">
                  <div className="min-w-0">
                    <span className="rotulo">Insumo ou preparo</span>
                    <div className="mt-1.5">
                      {/* Ficha homologada é para LER: a cozinha quer o nome do
                          insumo, não um campo de busca desabilitado — e texto
                          dentro de input não é texto para quem lê a tela. */}
                      {!editavel ? (
                        <p className="py-1.5 text-[15px] font-medium">
                          {item.nome || "—"}
                        </p>
                      ) : (
                      <BuscaCadastro
                        fonte={fonteInsumoOuPreparo}
                        selecionado={
                          alvo
                            ? {
                                id: item.id_subficha ? -item.id_subficha : item.id_insumo!,
                                rotulo: item.nome ?? "",
                              }
                            : null
                        }
                        aoEscolher={(escolhido: ItemBusca | null) =>
                          setItens((l) =>
                            l.map((x, j) =>
                              j === i
                                ? {
                                    ...x,
                                    // Negativo é preparo; positivo é insumo.
                                    id_insumo:
                                      escolhido && escolhido.id > 0 ? escolhido.id : null,
                                    id_subficha:
                                      escolhido && escolhido.id < 0 ? -escolhido.id : null,
                                    nome: escolhido?.nome ?? "",
                                  }
                                : x,
                            ),
                          )
                        }
                      />
                      )}
                    </div>
                  </div>
                  <label>
                    <span className="rotulo-campo">Bruta</span>
                    <input
                      className="campo mono mt-1.5"
                      type="number"
                      step="0.0001"
                      min="0"
                      disabled={!editavel}
                      aria-label={`Quantidade bruta do item ${i + 1}`}
                      value={item.qtd_bruta}
                      onChange={(e) =>
                        setItens((l) =>
                          l.map((x, j) => (j === i ? { ...x, qtd_bruta: e.target.value } : x)),
                        )
                      }
                    />
                  </label>
                  <label>
                    <span className="rotulo-campo">Líquida</span>
                    <input
                      className="campo mono mt-1.5"
                      type="number"
                      step="0.0001"
                      min="0"
                      disabled={!editavel}
                      aria-label={`Quantidade líquida do item ${i + 1}`}
                      value={item.qtd_liquida}
                      onChange={(e) =>
                        setItens((l) =>
                          l.map((x, j) => (j === i ? { ...x, qtd_liquida: e.target.value } : x)),
                        )
                      }
                    />
                  </label>
                  <label>
                    <span className="rotulo-campo">Unidade</span>
                    <select
                      className="campo mt-1.5"
                      disabled={!editavel}
                      value={item.um}
                      onChange={(e) =>
                        setItens((l) =>
                          l.map((x, j) => (j === i ? { ...x, um: e.target.value } : x)),
                        )
                      }
                    >
                      <option value="">—</option>
                      {ums.map((u) => (
                        <option key={u.sigla} value={u.sigla}>
                          {u.sigla}
                        </option>
                      ))}
                    </select>
                  </label>
                  <div className="flex items-end justify-between gap-3 lg:flex-col lg:items-end lg:justify-end">
                    {veCusto && (() => {
                      // ⚠️ O ao vivo GANHA do gravado quando existe — é ele que
                      // acompanha o que está sendo digitado. Sem ele (ficha
                      // homologada, ou a resposta ainda a caminho), vale o que
                      // veio do servidor na carga.
                      const aoVivo = custoAoVivo?.itens[i];
                      const valor = aoVivo ? aoVivo.custo_total : item.custo_total;
                      return (
                        <span className="mono pb-2 text-[14px]">
                          {valor !== null && valor !== undefined ? custo(Number(valor)) : "—"}
                        </span>
                      );
                    })()}
                    {editavel && (
                      <button
                        type="button"
                        className="link-acao link-acao-erro mb-2"
                        onClick={() => setItens((l) => l.filter((_, j) => j !== i))}
                      >
                        remover
                      </button>
                    )}
                  </div>
                </div>

                <div className="mt-2 flex flex-wrap items-center gap-3 text-[12.5px] text-suave">
                  {fc && (
                    <span>
                      fator de correção <b className="mono text-tinta">{fc}</b>
                    </span>
                  )}
                  {/* Quanto a receita tira do estoque. A receita fala em caixa,
                      o razão baixa pacote — sem isto à vista, a diferença só
                      aparece no inventário do fim do mês. */}
                  {item.conversao && item.conversao !== "mesma" && item.qtd_estoque != null && (
                    <span>
                      no estoque{" "}
                      <b className="mono text-tinta">
                        {qtd(item.qtd_estoque)}{" "}
                        {item.um_estoque}
                      </b>
                    </span>
                  )}
                  {/* ⚠️ O aviso segue o mesmo dado do custo: com o ao vivo
                      dizendo "sem preço" e a linha ainda mostrando o valor
                      antigo, a tela contaria duas histórias. */}
                  {veCusto && (custoAoVivo?.itens[i]?.origem_custo ?? item.origem_custo)
                    === "sem_custo" && (
                    <span className="text-alerta">sem preço conhecido</span>
                  )}
                  {veCusto && (custoAoVivo?.itens[i]?.origem_custo ?? item.origem_custo)
                    === "subficha_incompleta" && (
                    <span className="text-alerta">a sub-ficha tem item sem preço</span>
                  )}
                  {/* 🔑 **O produzido que ainda não foi produzido** (08/10/2026): o
                      custo da linha é o que a ficha DELE prevê. O número aparece,
                      e a etiqueta impede que ele seja lido como apurado. */}
                  {veCusto && (custoAoVivo?.itens[i]?.origem_custo ?? item.origem_custo)
                    === "ficha_provisoria" && (
                    <span className="text-alerta">
                      custo provisório — pela ficha dele, ainda não produzida
                    </span>
                  )}
                  {(custoAoVivo?.itens[i]?.aviso ?? item.aviso) && (
                    <span className="text-erro">
                      {custoAoVivo?.itens[i]?.aviso ?? item.aviso}
                    </span>
                  )}
                  {/* 🔑 **O fator de cocção finalmente tem onde ser digitado.** A
                      coluna existe desde a migração 006 com "muda rendimento, não
                      custo" escrito nela, e a tela nunca a ofereceu: ficava 1 em
                      toda ficha. Bolo perde água no forno (0,88), arroz ganha
                      (2,5) — sem isso a soma dos ingredientes dá o rendimento
                      CRU. ⚠️ Não entra no custo, como a coluna sempre disse: o
                      custo é do que saiu do estoque. */}
                  <label className="flex items-center gap-1.5">
                    <span>cocção</span>
                    <input
                      className="campo mono w-[76px] py-1 text-right text-[13px]"
                      type="number"
                      step="0.01"
                      min="0.01"
                      disabled={!editavel}
                      aria-label={`fator de cocção de ${item.nome || "item"}`}
                      value={item.fator_coccao}
                      onChange={(e) =>
                        setItens((l) =>
                          l.map((x, j) => (j === i ? { ...x, fator_coccao: e.target.value } : x)),
                        )
                      }
                    />
                  </label>
                  <input
                    className="campo ml-auto max-w-[280px] py-1 text-[13px]"
                    placeholder="observação da linha"
                    disabled={!editavel}
                    value={item.observacao}
                    onChange={(e) =>
                      setItens((l) =>
                        l.map((x, j) => (j === i ? { ...x, observacao: e.target.value } : x)),
                      )
                    }
                  />
                </div>
              </div>
            );
          })}
        </div>

        {editavel && (
          <div className="mt-3">
            <button
              type="button"
              className="btn btn-secundario"
              onClick={() => setItens((l) => [...l, { ...ITEM_VAZIO }])}
            >
              Adicionar linha
            </button>
          </div>
        )}

        {veCusto && ficha && (() => {
          // 🔑 **Os três totais também acompanham a digitação.** O rendimento e
          // as porções são campos da mesma tela: mudar "porções" de 4 para 8 tem
          // de dividir o custo por porção na hora, sem passar por salvar.
          // ⚠️ `?? ` e não `||`: custo ZERO é um valor, não a ausência dele.
          const totalAtual = custoAoVivo?.custo_total ?? ficha.custo_total;
          const porPorcaoAtual = custoAoVivo?.custo_por_porcao ?? ficha.custo_por_porcao;
          const rendimentoAtual = num(cabecalho.rendimento_qtd) ?? ficha.rendimento_qtd;
          const semCusto = custoAoVivo?.itens_sem_custo ?? ficha.itens_sem_custo;
          const completo = custoAoVivo ? custoAoVivo.completo : ficha.custo_completo;
          const provisorios =
            (custoAoVivo ? custoAoVivo.itens_provisorios : ficha.itens_provisorios) ?? 0;
          return (
          <div className="mt-5 grid gap-px overflow-hidden rounded border border-linha bg-linha sm:grid-cols-3">
            {[
              { rotulo: "Custo da receita", valor: totalAtual },
              { rotulo: "Custo por porção", valor: porPorcaoAtual, destaque: true },
              {
                rotulo: `Por ${texto(cabecalho.rendimento_um) ?? ficha.rendimento_um ?? "unidade"} rendida`,
                valor:
                  totalAtual !== null && totalAtual !== undefined && rendimentoAtual
                    ? Number(totalAtual) / Number(rendimentoAtual)
                    : null,
              },
            ].map((c) => (
              <div key={c.rotulo} className="bg-superficie p-4">
                <p className="rotulo">{c.rotulo}</p>
                <p
                  className={`mono mt-1 text-[19px] ${c.destaque ? "font-bold text-erva" : ""}`}
                >
                  {c.valor !== null && c.valor !== undefined ? custo(Number(c.valor)) : "—"}
                </p>
              </div>
            ))}
            {completo === false && (
              <p className="bg-superficie px-4 pb-4 text-[13px] text-alerta sm:col-span-3">
                {plural(semCusto, "item", "itens")} sem preço conhecido — o total acima é parcial.
                O preço vem da última compra registrada no fornecedor.
              </p>
            )}
            {provisorios > 0 && (
              <p className="bg-superficie px-4 pb-4 text-[13px] text-alerta sm:col-span-3">
                {plural(provisorios, "item", "itens")} com custo provisório, previsto pela ficha de um
                produto que ainda não foi produzido — o total muda quando ele for feito.
              </p>
            )}
          </div>
          );
        })()}
      </Cartao>

      <Cartao titulo="Preparo">
        <div className="flex flex-col gap-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <Campo rotulo="Tempo de preparo (min)">
              <input
                className="campo mono"
                type="number"
                min="0"
                disabled={!editavel}
                value={cabecalho.tempo_preparo_min}
                onChange={(e) =>
                  setCabecalho({ ...cabecalho, tempo_preparo_min: e.target.value })
                }
              />
            </Campo>
            <Campo rotulo="Alérgenos" dica="glúten, lactose, castanhas…">
              <input
                className="campo"
                disabled={!editavel}
                value={cabecalho.alergenos}
                onChange={(e) => setCabecalho({ ...cabecalho, alergenos: e.target.value })}
              />
            </Campo>
          </div>
          <Campo rotulo="Modo de preparo">
            <textarea
              className="campo min-h-[140px]"
              disabled={!editavel}
              value={cabecalho.modo_preparo}
              onChange={(e) => setCabecalho({ ...cabecalho, modo_preparo: e.target.value })}
            />
          </Campo>
          {/* ⚠️ A observação GERAL da ficha sempre saiu no PDF, logo depois do
              modo de preparo, mas não tinha campo aqui: a tela carregava e
              devolvia o texto sem mostrar, e quem via a nota impressa não
              achava onde ela estava cadastrada. */}
          <Campo rotulo="Observações" dica="sai na ficha impressa, depois do modo de preparo">
            <textarea
              className="campo min-h-[80px]"
              disabled={!editavel}
              value={cabecalho.observacao}
              onChange={(e) => setCabecalho({ ...cabecalho, observacao: e.target.value })}
            />
          </Campo>
        </div>
      </Cartao>

      {/* 🔑 **A foto do prato pronto.** A ficha existe para ser SEGUIDA, e
          quem segue está de pé na cozinha: "está pronto?" é uma pergunta
          visual, e nenhuma descrição de montagem responde o que a imagem
          responde. Ela sai junto no PDF, que é o papel que fica pendurado.
          ⚠️ **O cartão aparece TAMBÉM ao criar a ficha.** Ele já esteve escondido
          ali, porque a ficha ainda não tem id e a foto não teria para onde ir —
          e quem estava cadastrando o prato, com a foto na mão, não achava onde
          pô-la. Agora a imagem fica guardada e sobe assim que a ficha nasce. */}
      <Cartao
        titulo="Foto do prato"
        descricao={
          nova
            ? "Como ele deve chegar à mesa. Ela sobe junto quando você criar a ficha."
            : "Como ele deve chegar à mesa. Sai junto na ficha impressa."
        }
      >
        <div className="flex flex-wrap items-start gap-5">
          <div className="flex h-32 w-32 shrink-0 items-center justify-center overflow-hidden rounded-[10px] border border-linha bg-papel">
            {previaFoto || ficha?.foto_url ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img
                // A prévia local manda quando existe: é o arquivo que a pessoa
                // acabou de escolher, e ainda não há nada no servidor.
                src={previaFoto ?? urlArquivo(ficha?.foto_url) ?? ""}
                alt={`Foto de ${ficha?.produto ?? "prato"}`}
                className="h-full w-full object-cover"
              />
            ) : (
              <span className="rotulo text-center leading-tight">sem<br />foto</span>
            )}
          </div>
          {podeEditar ? (
            <div className="flex min-w-0 flex-col items-start gap-2">
              {/* ⚠️ **O seletor de arquivo do navegador fica ESCONDIDO, e quem
                  aparece é um botão da casa** — é o corte da tela de Empresa,
                  e ele existe por dois motivos. O controle nativo tem a cara do
                  sistema operacional (muda em cada máquina) e não se parece com
                  nada mais do sistema: o dono olhou a tela e não achou o botão.
                  ⚠️ O `id` fica no input, não no botão: é ele que o teste
                  preenche, e `uploadFile` funciona em campo escondido. */}
              <input
                ref={seletorFoto}
                id="foto-da-ficha"
                type="file"
                accept="image/png,image/jpeg,image/webp"
                className="hidden"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (!f) return;
                  // Ficha que ainda não existe: guarda e sobe no "Criar ficha".
                  if (nova) setFotoPendente(f);
                  else void enviarFoto(f);
                }}
              />
              <button
                type="button"
                className="btn btn-secundario"
                aria-busy={enviandoFoto} disabled={enviandoFoto}
                onClick={() => seletorFoto.current?.click()}
              >
                {enviandoFoto
                  ? "Enviando…"
                  : fotoPendente || ficha?.foto_url
                    ? "Trocar imagem"
                    // ⚠️ Na ficha que ainda não existe é ESCOLHER, não enviar:
                    // nada sobe até o "Criar ficha", e prometer envio aqui
                    // faria a pessoa achar que já foi.
                    : nova
                      ? "Escolher imagem"
                      : "Enviar imagem"}
              </button>
              {(fotoPendente || ficha?.foto_url) && (
                <button
                  type="button"
                  className="link-acao link-acao-erro"
                  onClick={() => {
                    if (fotoPendente) {
                      setFotoPendente(null);
                      if (seletorFoto.current) seletorFoto.current.value = "";
                    } else {
                      void removerFoto();
                    }
                  }}
                >
                  {fotoPendente ? "tirar a imagem escolhida" : "remover"}
                </button>
              )}
              <span className="text-[12.5px] text-suave">
                PNG, JPG ou WEBP. Foto grande do celular é reduzida sozinha.
                {nova && " Ela é enviada quando a ficha for criada."}
                {/* ⚠️ A foto vale mesmo com a ficha publicada: o prato só
                    existe para ser fotografado DEPOIS de pronto. */}
                {travada && " A ficha está publicada, mas a foto ainda pode ser trocada."}
              </span>
            </div>
          ) : (
            <p className="text-[13px] text-suave">
              Você tem acesso de leitura: a foto só pode ser trocada por quem edita fichas.
            </p>
          )}
        </div>
      </Cartao>

      {editavel && (
        <div className="flex justify-end gap-2">
          <Link href="/fichas" className="btn btn-secundario">
            Voltar
          </Link>
          <button className="btn btn-primario" type="submit" aria-busy={salvando} disabled={salvando}>
            {salvando ? "Salvando…" : nova ? "Criar ficha" : "Salvar"}
          </button>
        </div>
      )}
    </form>
  );
}
