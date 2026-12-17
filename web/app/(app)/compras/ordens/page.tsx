"use client";

import Link from "next/link";

import AtalhosDeData from "@/components/atalhos-de-data";
import { Fragment, useCallback, useEffect, useRef, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import CabecalhoTela from "@/components/cabecalho-tela";
import BotaoExportar from "@/components/exportar";
import { Paginacao, usePaginacao } from "@/components/paginacao";
import { Aviso, Campo, Carregando, Confirmacao, Etiqueta, Vazio } from "@/components/ui";
import VincularCadastro from "@/components/vincular-cadastro";
import { useSearchParams } from "next/navigation";
import { useEstadoNaUrl } from "@/lib/estado-na-url";
import { qtd } from "@/lib/numeros";
import {
  AbaOrdem,
  ABAS_ORDEM,
  aprovarPedidos,
  cancelarItem,
  FILTRO_COMPRADOS,
  listarOrdens, motivosRecusa, solicitantesOrdens, type MotivoRecusa,
  OrdemItem,
  recusarPedidos,
  resumoOrdens,
  vincularItem,
  voltarParaLista,
} from "@/lib/ordens-compra";
import { useSessao } from "@/lib/sessao";

import { ObservacaoDoItem } from "./marca";
import FormPedido from "./form-pedido";
import { JanelaComprar, JanelaCorrigir } from "./janelas";
import PedidoPorLista from "./por-lista";
import { SeloSituacao, SeloUrgencia } from "./selos";
import JanelaSugestoes from "./sugestoes";

/**
 * A ordem de compra: o que falta comprar e o que já foi.
 *
 * 🔑 **O layout é o do modelo "versão didática" do dono** (24/11/2026): título que diz o que se
 * faz aqui, os quatro passos, o pedido em perguntas numeradas e a lista em colunas, com os mais
 * urgentes primeiro.
 * 🔑 **Cada linha anda sozinha.** Comprou, sai de "A comprar" e entra em "Comprados".
 * 🔑 **Comprado não é recebido**: nada aqui mexe no estoque. Por isso desfazer é um clique.
 * 🔑 **Aprovação** (migração 165, pedido do dono de 25/11/2026): o pedido de quem não tem
 * `compras.ordem_aprovar` espera em "Aguardando aprovação"; aprovado, vai para "A comprar";
 * recusado, para "Recusados", com o motivo. O pedido de quem aprova já nasce aprovado.
 * ⚠️ As colunas só existem do `md` para cima: no celular (quem marca costuma estar no mercado)
 * cada linha volta a ser um cartão, com os mesmos elementos.
 * 🔑 **Fornecedor** (26/11/2026, pedido do dono): nas abas abertas, o fornecedor PRINCIPAL do
 * produto; em Comprados, o fornecedor DA COMPRA. "Agrupar por fornecedor" ordena no banco por
 * ele e põe um cabeçalho por grupo, com "selecionar" para marcar o grupo inteiro de uma vez —
 * e a janela de comprar já sugere o fornecedor quando todos têm o mesmo principal.
 */

const PASSOS = [
  { titulo: "Escolha o produto", texto: "Digite o nome ou o código e escolha da lista." },
  { titulo: "Diga quanto precisa", texto: "Quantidade e unidade (kg, L, un, cx…)." },
  { titulo: "Marque a urgência", texto: "Ajuda a priorizar o que comprar primeiro." },
  { titulo: "Acompanhe", texto: "Seu pedido é aprovado, vai para “A comprar” e depois para “Comprados”." },
];

const ROTULO_ABA: Record<AbaOrdem, string> = {
  AGUARDANDO: "Aguardando aprovação",
  A_COMPRAR: "A comprar",
  COMPRADO: "Comprados",
  RECUSADO: "Recusados",
};

const ID_ABA: Record<AbaOrdem, string> = {
  AGUARDANDO: "ordem-aba-aguardando",
  A_COMPRAR: "ordem-aba-comprar",
  COMPRADO: "ordem-aba-comprados",
  RECUSADO: "ordem-aba-recusados",
};

const FRASE_ABA: Record<AbaOrdem, string> = {
  AGUARDANDO: "Pedidos esperando aprovação, os mais urgentes primeiro. Aprovado, vai para quem compra.",
  A_COMPRAR: "Pedidos aprovados esperando compra, os mais urgentes primeiro.",
  COMPRADO: "O que já foi comprado, o mais recente primeiro.",
  RECUSADO: "Pedidos recusados, com o motivo, o mais recente primeiro.",
};

const VAZIO_ABA: Record<AbaOrdem, string> = {
  AGUARDANDO: "Nenhum pedido aguardando aprovação.",
  A_COMPRAR: "Nada para comprar agora.",
  COMPRADO: "Nenhum item comprado ainda.",
  RECUSADO: "Nenhum pedido recusado.",
};

function quando(iso: string) {
  const d = new Date(iso);
  const hoje = new Date();
  const ontem = new Date(hoje);
  ontem.setDate(hoje.getDate() - 1);
  const hora = d.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
  if (d.toDateString() === hoje.toDateString()) return `hoje ${hora}`;
  if (d.toDateString() === ontem.toDateString()) return `ontem ${hora}`;
  return `${d.toLocaleDateString("pt-BR", { day: "2-digit", month: "2-digit" })} ${hora}`;
}

// Produto · Quantidade · Urgência · Pedido por · Fornecedor · Situação · ações (e a caixinha).
// ⚠️ **Uma grade só, e cabeçalho e linhas em SUBGRADE.** Eram grades separadas com a mesma
// receita, e a coluna de ações é `auto`: vazia no cabeçalho (zero) e com os botões nas linhas
// (~250px). As frações saíam diferentes e "Quantidade" ficava 100px fora do número (24/11/2026).
const TRILHOS = "@min-[60rem]:grid @min-[60rem]:grid-cols-[1.75rem_minmax(0,1.7fr)_minmax(4.75rem,0.7fr)_minmax(7.75rem,0.9fr)_minmax(0,1fr)_minmax(0,1.35fr)_minmax(8.75rem,1fr)_auto] @min-[60rem]:gap-x-3";
// 🔑 (15/12/2026, pedido do dono) Na aba Comprado, uma coluna a mais: "Recebida na nota".
const TRILHOS_COMPRADO = "@min-[60rem]:grid @min-[60rem]:grid-cols-[1.75rem_minmax(0,1.7fr)_minmax(4.75rem,0.7fr)_minmax(7.75rem,0.9fr)_minmax(0,1fr)_minmax(0,1.35fr)_minmax(8.75rem,1fr)_minmax(7rem,0.9fr)_auto] @min-[60rem]:gap-x-3";
const LINHA = "@min-[60rem]:col-span-full @min-[60rem]:grid @min-[60rem]:grid-cols-subgrid @min-[60rem]:items-center";

const dataCurta = (iso: string) => iso.slice(0, 10).split("-").reverse().join("/");

export default function PaginaOrdemDeCompra() {
  const { pode, eu, unidade } = useSessao();
  const aviso = useAviso();
  const podeComprar = pode("compras.ordem_comprar");
  const podePedir = pode("compras.ordem_solicitar");
  const podeAprovar = pode("compras.ordem_aprovar");
  // 🔑 Sem ver todos (166), a lista, as contagens e o relatório trazem só os próprios pedidos.
  const veTodos = podeComprar || podeAprovar || pode("compras.ordem_ver_todos");
  const [aba, setAba] = useEstadoNaUrl<string>("aba", "A_COMPRAR", { atraso: 0 });
  const [busca, setBusca] = useEstadoNaUrl<string>("busca", "");
  // 🔑 Filtro por quem pediu (10/12/2026, pedido do dono). O item pedido é a busca acima.
  const [pedidoPor, setPedidoPor] = useEstadoNaUrl<string>("pedido_por", "", { atraso: 0 });
  const [solicitantes, setSolicitantes] = useState<{ id: number; nome: string; setor: string | null }[]>([]);
  const [de, setDe] = useEstadoNaUrl<string>("de", "", { atraso: 0 });
  const [ate, setAte] = useEstadoNaUrl<string>("ate", "", { atraso: 0 });
  // 🔑 Na URL para o painel de estoque e os alertas abrirem direto nas sugestões (etapa 2).
  const [sugestoes, setSugestoes] = useEstadoNaUrl<boolean>("sugestoes", false);
  const [agrupar, setAgrupar] = useEstadoNaUrl<boolean>("agrupar", false, { atraso: 0 });
  // 🔑 (15/12/2026, dono) Ordenar clicando no cabeçalho: "produto", "-produto"… Vazio = a ordem de sempre (urgência).
  const [ordem, setOrdem] = useEstadoNaUrl<string>("ordem", "", { atraso: 0 });
  const ordenarPor = (k: string) => setOrdem(ordem === k ? `-${k}` : ordem === `-${k}` ? "" : k);
  // 🔑 Pedir POR LISTA é o padrão (pedido do dono, 10/12/2026: "pode implementar assim. e deixa
  // padrão por lista"); um item por vez continua a um clique, e fica na URL (`?modo=item`).
  const [modo, setModo] = useEstadoNaUrl<string>("modo", "lista", { atraso: 0 });
  const porLista = modo !== "item";
  // 🔑 (17/12/2026, dono) Duas abas: CADASTRO (pedir) e ORDENS (o quadro dos pedidos). Na URL (`?tela=ordens`); quem
  // chega com filtro da lista (alerta, sino, link de aba) cai direto em Ordens; quem não pede só vê Ordens.
  const [tela, setTela] = useEstadoNaUrl<string>("tela", "", { atraso: 0 });
  // ⚠️ Lido UMA vez, ao abrir: pedir troca a `aba` na URL, e isso não pode tirar a pessoa do Cadastro.
  const params = useSearchParams();
  const [veioPelaLista] = useState(() => params.has("aba"));
  const naCadastro = podePedir && (tela === "cadastro" || (tela !== "ordens" && !veioPelaLista));
  const abaAtual: AbaOrdem = (ABAS_ORDEM as string[]).includes(aba) ? (aba as AbaOrdem) : "A_COMPRAR";
  const comData = abaAtual === "COMPRADO" || abaAtual === "RECUSADO";
  const [lista, setLista] = useState<OrdemItem[] | null>(null);
  const [contagem, setContagem] = useState<{ a_comprar: number; aguardando: number } | null>(null);
  const [recusando, setRecusando] = useState<OrdemItem[] | null>(null);
  const [motivo, setMotivo] = useState("");
  // 🔑 10/12/2026, pedido do dono: o motivo da recusa é escolhido entre os pré-listados.
  const [motivoCodigo, setMotivoCodigo] = useState("");
  const [motivos, setMotivos] = useState<MotivoRecusa[]>([]);
  const [erro, setErro] = useState("");
  const [marcados, setMarcados] = useState<Set<number>>(new Set());
  const [comprando, setComprando] = useState<OrdemItem[] | null>(null);
  const [corrigindo, setCorrigindo] = useState<OrdemItem | null>(null);
  const [maisAcoes, setMaisAcoes] = useState<number | null>(null);
  const [cancelando, setCancelando] = useState<OrdemItem | null>(null);
  // 175: o item fora do cadastro que está sendo ligado a um produto.
  const [vinculando, setVinculando] = useState<OrdemItem | null>(null);
  const [ocupado, setOcupado] = useState(false);
  const pag = usePaginacao("ordens-compra", { filtros: [abaAtual, busca, pedidoPor, de, ate, unidade, agrupar, ordem] });
  useEffect(() => {
    if (!veTodos) return;
    solicitantesOrdens().then(setSolicitantes).catch(() => setSolicitantes([]));
  }, [veTodos, unidade]);

  // ⚠️ A lista de uma aba não pode aparecer sob os botões da outra: "Voltar à lista" num item
  // que ainda está em A comprar. Limpa ao trocar, e resposta atrasada não sobrescreve a nova.
  const ultimoPedido = useRef(0);
  // ⚠️ Agrupar também: os cabeçalhos apareciam sobre a lista VELHA, e o "Selecionar o grupo"
  // clicado nesse meio-tempo sumia quando a lista agrupada chegava (ela zera as marcações).
  useEffect(() => { setLista(null); }, [abaAtual, unidade, agrupar]);

  const carregar = useCallback(async () => {
    if (!pag.pronto) return;
    const pedido = ++ultimoPedido.current;
    setErro("");
    try {
      const q: Record<string, string> = { ...pag.parametros };
      if (busca.trim()) q.busca = busca.trim();
      if (veTodos && pedidoPor) q.pedido_por = pedidoPor;
      if (comData && de) q.de = de;
      if (comData && ate) q.ate = ate;
      if (agrupar) q.agrupar_fornecedor = "true";
      if (ordem) q.ordem = ordem;
      const [l, r] = await Promise.all([listarOrdens(abaAtual, q), resumoOrdens()]);
      if (pedido !== ultimoPedido.current) return;
      setLista(l.itens);
      if (l.total !== null) pag.setTotal(l.total);
      setContagem(r);
      // ⚠️ Fica marcado o que continua na lista, e não "zera tudo": o agrupar recarrega mais de
      // uma vez (estado, URL, paginação), e o "Selecionar o grupo" clicado entre uma e outra
      // sumia. O que saiu (comprado, aprovado, cancelado) sai da seleção sozinho.
      setMarcados((m) => new Set(l.itens.filter((i) => m.has(i.id)).map((i) => i.id)));
    } catch (e) {
      if (pedido !== ultimoPedido.current) return;
      setLista([]);
      setErro(e instanceof Error ? e.message : "Falha ao carregar a lista");
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pag.pronto, abaAtual, comData, busca, pedidoPor, de, ate, agrupar, ordem, unidade, pag.offset, pag.porPagina]);

  useEffect(() => { void carregar(); }, [carregar]);

  async function voltar(ids: number[]) {
    setOcupado(true);
    try {
      const r = await voltarParaLista(ids);
      aviso.sucesso(r.message);
      await carregar();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível voltar à lista");
    } finally {
      setOcupado(false);
    }
  }

  async function aprovar(ids: number[]) {
    setOcupado(true);
    try {
      const r = await aprovarPedidos(ids);
      aviso.sucesso(r.message);
      await carregar();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível aprovar");
    } finally {
      setOcupado(false);
    }
  }

  useEffect(() => {
    if (recusando && !motivos.length) motivosRecusa().then(setMotivos).catch(() => setMotivos([]));
  }, [recusando, motivos.length]);

  async function recusar() {
    if (!recusando) return;
    if (!motivoCodigo) { aviso.erro("Escolha o motivo da recusa."); return; }
    if (motivoCodigo === "OUTRO" && !motivo.trim()) { aviso.erro("Em “Outro motivo”, escreva qual é."); return; }
    setOcupado(true);
    try {
      const r = await recusarPedidos(recusando.map((i) => i.id), motivoCodigo, motivo.trim() || null);
      aviso.sucesso(r.message);
      setRecusando(null);
      setMotivo("");
      setMotivoCodigo("");
      await carregar();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível recusar");
    } finally {
      setOcupado(false);
    }
  }

  async function cancelar() {
    if (!cancelando) return;
    setOcupado(true);
    try {
      const r = await cancelarItem(cancelando.id);
      aviso.sucesso(r.message);
      setCancelando(null);
      await carregar();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível cancelar");
    } finally {
      setOcupado(false);
    }
  }

  const alternar = (id: number) => setMarcados((m) => {
    const novo = new Set(m);
    if (novo.has(id)) novo.delete(id); else novo.add(id);
    return novo;
  });
  // ⚠️ Aprovado pelo gestor, quem só pediu não corrige nem cancela (166; a API recusa). Linha de
  // antes da aprovação existir (`aprovado_por` nulo) segue como era.
  const podeMexer = (i: OrdemItem) => podeComprar || podeAprovar ||
    (i.criado_por === eu?.id && (i.status === "AGUARDANDO" || !i.aprovado_por));
  // 🔑 Lote 4 (17/12/2026): aprovado, quem pediu ainda CORRIGE a quantidade (aumentar volta para aprovação)
  // e aponta o produto; cancelar continua com quem compra ou aprova.
  const soQuantidade = (i: OrdemItem) => !podeMexer(i) && i.criado_por === eu?.id && i.status === "A_COMPRAR";
  const podeCorrigir = (i: OrdemItem) => podeMexer(i) || soQuantidade(i);
  const selecionados = (lista ?? []).filter((i) => marcados.has(i.id));
  const comCaixinha = (abaAtual === "A_COMPRAR" && podeComprar) ||
    (abaAtual === "AGUARDANDO" && podeAprovar);
  const aberta = abaAtual === "A_COMPRAR" || abaAtual === "AGUARDANDO";
  // Em Comprados, de quem se comprou; nas outras abas, o principal do produto.
  const fornecedorDe = (i: OrdemItem) =>
    abaAtual === "COMPRADO" ? i.fornecedor : i.fornecedor_principal;
  const grupos = new Map<string, number[]>();
  for (const i of lista ?? []) {
    const chave = fornecedorDe(i) ?? "";
    grupos.set(chave, [...(grupos.get(chave) ?? []), i.id]);
  }
  const marcarGrupo = (ids: number[]) => setMarcados((m) => {
    const todos = ids.every((id) => m.has(id));
    const novo = new Set(m);
    for (const id of ids) if (todos) novo.delete(id); else novo.add(id);
    return novo;
  });

  return (
    <div className="flex flex-col gap-6">
      <CabecalhoTela
        caminho="Compras › Ordem de compra"
        titulo="Pedir insumo para compra"
        // 🔑 10/12/2026, pedido do dono: o texto vai para trás do "saber mais", como nas outras telas (era aberto
        // desde 23/11).
        explica={<span id="ordem-explica">
          Acabou ou está acabando alguma coisa? Peça aqui. O pedido passa pela{" "}
          <strong className="text-tinta">aprovação</strong>; aprovado, quem compra recebe, compra e
          marca como <strong className="text-tinta">comprado</strong>: você acompanha tudo nesta
          tela. Marcar não mexe no estoque; a mercadoria entra quando a nota é lançada.
        </span>}
        acoes={
          <div className="flex flex-wrap gap-2">
            {podePedir && (
              <button type="button" className="btn btn-secundario" id="ordem-abrir-sugestoes"
                      onClick={() => setSugestoes(true)}>
                Abaixo do mínimo
              </button>
            )}
            <BotaoExportar relatorio="ordens-compra" rotulo="Imprimir lista"
                           iniciais={{ situacao_ordem: [abaAtual],
                                       ...(busca.trim() ? { busca_ordem: busca.trim() } : {}),
                                       ...(veTodos && pedidoPor ? { pedido_ordem: pedidoPor } : {}) }} />
            {/* 10/12/2026, pedido do dono: só produto, quantidade e observação, com filtro por categoria. */}
            {/* 11/12/2026, pedido do dono: e o filtro de solicitante — o da tela já vai junto. */}
            <BotaoExportar relatorio="ordens-compra-simples" rotulo="Lista simples"
                           iniciais={{ situacao_ordem: [abaAtual],
                                       ...(veTodos && pedidoPor ? { pedido_ordem: pedidoPor } : {}) }} />
          </div>
        }
      >
      </CabecalhoTela>

      {erro && <Aviso tipo="erro">{erro}</Aviso>}

      {podePedir && (
        // Abas sublinhadas: o "Por lista / Um item por vez" logo abaixo é botão de alternar, e os dois não podem
        // parecer a mesma coisa.
        <div role="tablist" aria-label="Ordem de compra" id="ordem-telas"
             className="-mb-2 flex gap-6 border-b border-linha">
          <button type="button" role="tab" id="ordem-tela-cadastro" aria-selected={naCadastro}
                  className={`-mb-px border-b-2 px-1 pb-2.5 text-[15px] ${naCadastro ? "border-erva font-semibold text-erva" : "border-transparent text-suave hover:text-tinta"}`}
                  onClick={() => setTela("cadastro")}>
            Cadastro
          </button>
          <button type="button" role="tab" id="ordem-tela-ordens" aria-selected={!naCadastro}
                  className={`-mb-px border-b-2 px-1 pb-2.5 text-[15px] ${!naCadastro ? "border-erva font-semibold text-erva" : "border-transparent text-suave hover:text-tinta"}`}
                  onClick={() => setTela("ordens")}>
            Ordens{contagem ? ` (${(contagem.aguardando ?? 0) + (contagem.a_comprar ?? 0)})` : ""}
          </button>
        </div>
      )}

      {naCadastro && !porLista && (
        // ⚠️ No celular, duas colunas e só o título: com o texto, os passos tomavam meia tela
        // antes do formulário.
        <ol className="grid grid-cols-2 gap-2 sm:gap-3 lg:grid-cols-4" id="ordem-passos">
          {PASSOS.map((p, n) => (
            <li key={p.titulo} className="cartao flex items-start gap-2 p-3 sm:gap-3 sm:p-4">
              <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-erva text-[13px] font-bold text-white">
                {n + 1}
              </span>
              <div>
                <p className="text-[13px] font-semibold leading-snug sm:text-[14px]">{p.titulo}</p>
                <p className="hidden text-[12.5px] leading-snug text-suave sm:block">{p.texto}</p>
              </div>
            </li>
          ))}
        </ol>
      )}

      {/* 🔑 Em TODAS as abas (10/12/2026, pedido do dono): só nas abertas, ao escolher Comprados ou Recusados o quadro
          sumia e a lista subia para o lugar dele — a tela pulava debaixo do dedo. */}
      {naCadastro && (
        <section className="cartao flex flex-col gap-4 p-5">
          <div role="group" aria-label="Jeito de pedir" id="ordem-modo"
               className="flex w-fit gap-1 rounded-lg border border-linha bg-superficie p-1">
            <button type="button" id="ordem-modo-lista" aria-pressed={porLista}
                    className={`btn ${porLista ? "btn-primario" : "border-transparent bg-transparent"}`}
                    onClick={() => setModo("lista")}>
              Por lista
            </button>
            <button type="button" id="ordem-modo-item" aria-pressed={!porLista}
                    className={`btn ${!porLista ? "btn-primario" : "border-transparent bg-transparent"}`}
                    onClick={() => setModo("item")}>
              Um item por vez
            </button>
          </div>
          {porLista ? (
            <PedidoPorLista podeAprovar={podeAprovar}
                            aoPedir={(status) => {
                              if (status && status !== abaAtual) setAba(status);
                              else void carregar();
                            }} />
          ) : (
            <FormPedido podeAprovar={podeAprovar}
                        aoPedir={(status) => {
                          // O pedido que foi para aprovação aparece onde ele está.
                          if (status && status !== abaAtual) setAba(status);
                          else void carregar();
                        }} />
          )}
        </section>
      )}

      {!naCadastro && (
      <section className="cartao p-5">
        <div className="flex flex-wrap items-center gap-2">
          {ABAS_ORDEM.map((a) => {
            const n = a === "AGUARDANDO" ? contagem?.aguardando : a === "A_COMPRAR" ? contagem?.a_comprar : null;
            return (
              <button key={a} type="button" id={ID_ABA[a]} onClick={() => setAba(a)}
                      className={abaAtual === a ? "btn btn-primario" : "btn btn-secundario"}>
                {ROTULO_ABA[a]}{n != null ? ` (${n})` : ""}
              </button>
            );
          })}
          {/* ⚠️ A largura vai no invólucro: `.campo` tem `width: 100%` fora das camadas e
              ganha de qualquer utilitário posto no próprio campo. */}
          <div className="flex w-full flex-col gap-2 sm:ml-auto sm:w-auto sm:flex-row">
            {veTodos && (
              <div className="w-full sm:w-52">
                <select className="campo py-1.5" id="ordem-pedido-por" aria-label="pedido por"
                        value={pedidoPor} onChange={(e) => setPedidoPor(e.target.value)}>
                  <option value="">Pedido por: todos</option>
                  {solicitantes.map((s) => (
                    <option key={s.id} value={String(s.id)}>{s.nome}{s.setor ? ` (${s.setor})` : ""}</option>
                  ))}
                </select>
              </div>
            )}
            <div className="w-full sm:w-64">
              <input className="campo py-1.5" id="ordem-busca"
                     placeholder="Item pedido ou código…" aria-label="item pedido" value={busca}
                     onChange={(e) => setBusca(e.target.value)} />
            </div>
          </div>
        </div>

        <div className="mt-3 flex flex-wrap items-center gap-2 text-[13.5px]">
          <p className="text-suave">
            {FRASE_ABA[abaAtual]}
            {!veTodos && <span id="ordem-so-meus"> Você vê só os seus pedidos.</span>}
          </p>
          {comData && (
            <span className="flex flex-wrap items-center gap-1.5 sm:ml-auto">
              <AtalhosDeData prefixo="ordem-data" de={de} ate={ate} aoMudar={(d, a) => { setDe(d); setAte(a); }} />
              <span className="text-suave">de</span>
              <input type="date" className="campo py-1" style={{ width: "auto" }}
                     aria-label={abaAtual === "RECUSADO" ? "recusado de" : "comprado de"}
                     value={de} max={ate || undefined} onChange={(e) => setDe(e.target.value)} />
              <span className="text-suave">até</span>
              <input type="date" className="campo py-1" style={{ width: "auto" }}
                     aria-label={abaAtual === "RECUSADO" ? "recusado até" : "comprado até"}
                     value={ate} min={de || undefined} onChange={(e) => setAte(e.target.value)} />
            </span>
          )}
          {/* 🔑 10/12/2026, pedido do dono: "incluir um checkbox pra aprovar em lote". Marca/desmarca a página
              inteira (a lista é paginada: o lote é o que está na tela); com parte marcada, fica no meio-termo. */}
          {comCaixinha && !!lista?.length && (
            <label className="flex items-center gap-1.5" htmlFor="ordem-selecionar-todos">
              <input type="checkbox" id="ordem-selecionar-todos" className="h-4 w-4"
                     checked={selecionados.length === lista.length}
                     ref={(el) => { if (el) el.indeterminate = selecionados.length > 0 && selecionados.length < lista.length; }}
                     onChange={(e) => setMarcados(e.target.checked ? new Set(lista.map((i) => i.id)) : new Set())} />
              Selecionar todos{lista.length > 1 ? ` (${lista.length})` : ""}
            </label>
          )}
          <label className="flex items-center gap-1.5 sm:ml-auto" htmlFor="ordem-agrupar">
            <input type="checkbox" id="ordem-agrupar" className="h-4 w-4" checked={agrupar}
                   onChange={(e) => setAgrupar(e.target.checked)} />
            Agrupar por fornecedor
          </label>
          {comCaixinha && selecionados.length > 0 && abaAtual === "A_COMPRAR" && (
            <button type="button" className="btn btn-primario sm:ml-auto" id="ordem-comprar-selecionados"
                    onClick={() => setComprando(selecionados)}>
              Marcar {selecionados.length} como comprado
            </button>
          )}
          {comCaixinha && selecionados.length > 0 && abaAtual === "AGUARDANDO" && (
            <span className="flex flex-wrap gap-2 sm:ml-auto">
              <button type="button" className="btn btn-secundario" id="ordem-recusar-selecionados"
                      disabled={ocupado} onClick={() => setRecusando(selecionados)}>
                Recusar {selecionados.length}
              </button>
              <button type="button" className="btn btn-primario" id="ordem-aprovar-selecionados"
                      disabled={ocupado} onClick={() => void aprovar(selecionados.map((i) => i.id))}>
                Aprovar {selecionados.length}
              </button>
            </span>
          )}
        </div>

        {!lista ? (
          <div className="mt-4"><Carregando /></div>
        ) : !lista.length ? (
          <div className="mt-4">
            <Vazio>
              {busca || pedidoPor || de || ate
                ? "Nada encontrado com esse filtro."
                : VAZIO_ABA[abaAtual]}
            </Vazio>
          </div>
        ) : (
          // 🔑 (16/12/2026, dono: "no tablet está muito ruim") A grade depende da largura da LISTA, não da janela:
          // com o menu lateral aberto, um tablet de 800px deixa ~550px aqui, e as 9 colunas se atropelavam.
          // Abaixo de 60rem (~960px: o notebook de 1366 com menu aberto ainda tem grade) cada item vira cartão.
          <div className="@container">
          <div className={`mt-3 ${abaAtual === "COMPRADO" ? TRILHOS_COMPRADO : TRILHOS}`}>
            <div className={`hidden border-b border-linha pb-2 text-[12.5px] font-semibold text-suave ${LINHA}`}
                 id="ordem-cabecalho">
              <span />
              <Ordenavel k="produto" ordem={ordem} aoOrdenar={ordenarPor}>Produto</Ordenavel>
              <Ordenavel k="quantidade" ordem={ordem} aoOrdenar={ordenarPor}>Quantidade</Ordenavel>
              <Ordenavel k="urgencia" ordem={ordem} aoOrdenar={ordenarPor}>Urgência</Ordenavel>
              <Ordenavel k="pedido_por" ordem={ordem} aoOrdenar={ordenarPor}>Pedido por</Ordenavel>
              <Ordenavel k="fornecedor" ordem={ordem} aoOrdenar={ordenarPor}
                         dica={abaAtual === "COMPRADO" ? undefined : "o fornecedor principal do produto"}>
                {abaAtual === "COMPRADO" ? "Comprado de" : "Fornecedor"}
              </Ordenavel>
              <Ordenavel k={comData ? "data" : "situacao"} ordem={ordem} aoOrdenar={ordenarPor}>Situação</Ordenavel>
              {abaAtual === "COMPRADO" && <span>Recebida na nota</span>}
              <span />
            </div>
            <ul className={`flex flex-col divide-y divide-[var(--borda)] ${LINHA}`} id="ordem-lista">
              {lista.map((i, n) => {
                const chave = fornecedorDe(i) ?? "";
                const novoGrupo = agrupar && (n === 0 || (fornecedorDe(lista[n - 1]) ?? "") !== chave);
                const doGrupo = grupos.get(chave) ?? [];
                return (
                <Fragment key={i.id}>
                {novoGrupo && (
                  <li data-ordem-grupo={chave || "sem"}
                      className={`flex flex-wrap items-center gap-2 bg-superficie2 px-2 py-2 text-[13.5px] ${LINHA}`}>
                    <span className="font-semibold @min-[60rem]:col-span-6">
                      {chave || (abaAtual === "COMPRADO" ? "Sem fornecedor informado" : "Sem fornecedor principal")}
                      <span className="ml-1.5 font-normal text-suave">
                        · {doGrupo.length} {doGrupo.length === 1 ? "item" : "itens"}
                      </span>
                    </span>
                    {comCaixinha && (
                      <span className="@min-[60rem]:col-span-2 @min-[60rem]:justify-self-end">
                        <button type="button" className="btn btn-terciario btn-pequeno" data-acao="selecionar-grupo"
                                onClick={() => marcarGrupo(doGrupo)}>
                          {doGrupo.every((id) => marcados.has(id)) ? "Desmarcar o grupo" : "Selecionar o grupo"}
                        </button>
                      </span>
                    )}
                  </li>
                )}
                <li data-ordem-item={i.id}
                    className={`flex flex-wrap items-center gap-x-3 gap-y-2 py-3 ${LINHA}`}>
                  <span className="flex @min-[60rem]:justify-center">
                    {comCaixinha && (
                      <input type="checkbox" className="h-5 w-5" aria-label={`selecionar ${i.item}`}
                             checked={marcados.has(i.id)} onChange={() => alternar(i.id)} />
                    )}
                  </span>
                  <div className="min-w-[10rem] flex-1">
                    <p className="font-semibold">
                      {i.item}
                      {i.fora_do_cadastro && <span className="ml-2"><Etiqueta>fora do cadastro</Etiqueta></span>}
                      {/* 175: o ajuste posterior — ligar ao produto quando ele existir (até depois de comprado). */}
                      {i.fora_do_cadastro && i.status !== "RECUSADO" && (podeMexer(i) || i.criado_por === eu?.id) && (
                        <button type="button" className="link-acao ml-2 text-[13px]" data-acao="vincular"
                                onClick={() => setVinculando(i)}>apontar produto</button>
                      )}
                    </p>
                    <p className="text-[13px] text-suave"><ObservacaoDoItem texto={i.observacao} /></p>
                  </div>
                  <span className="mono">
                    {qtd(i.quantidade)} {i.um}
                    {i.quantidade_pedida && (
                      <span className="block text-[12px] text-suave">pedido: {qtd(i.quantidade_pedida)} {i.um}</span>
                    )}
                  </span>
                  <span><SeloUrgencia urgencia={i.urgencia} /></span>
                  <span className="min-w-0 text-[13.5px]" title={i.pedido_por ?? undefined}>
                    {/* Nome comprido corta com reticências (o inteiro fica no title), e não no meio. */}
                    {/* 15/12/2026 (dono): o NOME de quem pediu sempre (antes, com setor, só o setor aparecia). */}
                    <span className="@min-[60rem]:block @min-[60rem]:truncate" data-pedido-por>{i.pedido_por ?? "—"}</span>
                    {i.setor_pedido && (
                      <span className="text-suave @min-[60rem]:block @min-[60rem]:truncate"><span className="@min-[60rem]:hidden"> · </span>{i.setor_pedido}</span>
                    )}
                    <span className="text-suave @min-[60rem]:block"><span className="@min-[60rem]:hidden"> · </span>{quando(i.criado_em)}</span>
                  </span>
                  {/* ⚠️ Duas linhas no máximo: nome de distribuidora é comprido e empurrava a linha. */}
                  <span className="text-[13.5px] @min-[60rem]:line-clamp-2" data-fornecedor title={fornecedorDe(i) ?? undefined}>
                    <span className="text-suave @min-[60rem]:hidden">{abaAtual === "COMPRADO" ? "Comprado de " : "Fornecedor: "}</span>
                    {fornecedorDe(i) ?? "—"}
                    {/* 216: escolhido na correção, não o principal do produto. */}
                    {abaAtual !== "COMPRADO" && i.fornecedor_escolhido && (
                      <span className="block text-[12px] text-suave" data-fornecedor-escolhido>escolhido</span>
                    )}
                  </span>
                  <span className="text-[13px]">
                    <SeloSituacao status={i.status} />
                    {i.comprado_em ? (
                      <span className="mt-1 block text-[12.5px] text-suave">
                        comprado por {i.comprado_por_nome ?? "—"} · {quando(i.comprado_em)}
                      </span>
                    ) : i.status === "RECUSADO" ? (
                      <span className="mt-1 block text-[12.5px] text-suave" data-recusa>
                        por {i.recusado_por_nome ?? "—"}
                        {i.recusado_em && <> · {quando(i.recusado_em)}</>}
                        {i.motivo_recusa && <span className="block text-tinta">“{i.motivo_recusa}”</span>}
                      </span>
                    ) : i.status === "A_COMPRAR" && i.aprovado_por_nome && i.aprovado_por !== i.criado_por ? (
                      <span className="mt-1 block text-[12.5px] text-suave" data-aprovado>
                        aprovado por {i.aprovado_por_nome}
                      </span>
                    ) : null}
                    {/* 🔑 216 (14/12/2026, dono): "gravar a informação que este item foi alterado por tal pessoa". */}
                    {i.alterado_em && (
                      <span className="mt-1 block text-[12.5px] text-alerta" data-alterado>
                        alterado por {i.alterado_por_nome ?? "—"} · {quando(i.alterado_em)}
                        {i.alterado_motivo && <span className="block text-tinta">“{i.alterado_motivo}”</span>}
                      </span>
                    )}
                  </span>
                  {abaAtual === "COMPRADO" && (
                    <span className="text-[13.5px]" data-recebida-nota={i.recebida_id_nota ?? ""}>
                      <span className="text-suave @min-[60rem]:hidden">Recebida na nota </span>
                      {i.recebida_id_nota ? (
                        <Link className="link-registro" href={`/compras/${i.recebida_id_nota}`}>
                          NF {i.recebida_nota_numero ?? i.recebida_id_nota}
                        </Link>
                      ) : <span className="text-suave">ainda não</span>}
                      {i.recebida_nota_data && (
                        <span className="block text-[12.5px] text-suave">{dataCurta(i.recebida_nota_data)}</span>
                      )}
                    </span>
                  )}
                  {/* Comprei em destaque; corrigir e cancelar, que são raros, sem peso. */}
                  <div className="flex w-full flex-wrap items-center gap-1 @min-[60rem]:w-auto @min-[60rem]:justify-end">
                    {aberta ? (
                      <>
                        {abaAtual === "A_COMPRAR" && podeComprar && (
                          <button type="button" className="btn btn-secundario btn-pequeno min-h-[40px] flex-1 @min-[60rem]:min-h-0 @min-[60rem]:flex-none" data-acao="comprei"
                                  onClick={() => setComprando([i])}>Comprei</button>
                        )}
                        {abaAtual === "AGUARDANDO" && podeAprovar && (
                          <>
                            <button type="button" className="btn btn-secundario btn-pequeno min-h-[40px] flex-1 @min-[60rem]:min-h-0 @min-[60rem]:flex-none" data-acao="aprovar"
                                    disabled={ocupado} onClick={() => void aprovar([i.id])}>Aprovar</button>
                            <button type="button" className="btn btn-terciario btn-pequeno" data-acao="recusar"
                                    disabled={ocupado} onClick={() => setRecusando([i])}>Recusar</button>
                          </>
                        )}
                        {/* 🔑 Lote 1 (17/12/2026): no celular, Corrigir e Cancelar (raros) ficam atrás do
                            "⋯" — o cartão encurta e o Comprei não divide o dedo com eles. Na largura de
                            tabela continuam à vista. */}
                        {podeCorrigir(i) && (
                          <button type="button" className="btn btn-terciario btn-pequeno @min-[60rem]:hidden"
                                  aria-expanded={maisAcoes === i.id} aria-label={`mais ações de ${i.item}`}
                                  data-acao="mais" onClick={() => setMaisAcoes((m) => m === i.id ? null : i.id)}>⋯</button>
                        )}
                        {podeCorrigir(i) && (
                          <span className={`${maisAcoes === i.id ? "flex" : "hidden"} gap-1 @min-[60rem]:flex`}>
                            <button type="button" className="btn btn-terciario btn-pequeno" data-acao="corrigir"
                                    onClick={() => { setMaisAcoes(null); setCorrigindo(i); }}>Corrigir</button>
                            {podeMexer(i) && (
                              <button type="button" className="btn btn-terciario btn-pequeno" data-acao="cancelar"
                                      onClick={() => { setMaisAcoes(null); setCancelando(i); }}>Cancelar</button>
                            )}
                          </span>
                        )}
                      </>
                    ) : abaAtual === "COMPRADO" && podeComprar && (
                      <button type="button" className="btn btn-secundario btn-pequeno" data-acao="voltar"
                              disabled={ocupado} onClick={() => void voltar([i.id])}>Voltar à lista</button>
                    )}
                  </div>
                </li>
                </Fragment>
                );
              })}
            </ul>
          </div>
          </div>
        )}
        <Paginacao p={pag} rotulo="itens" />
      </section>
      )}

      {sugestoes && podePedir && (
        <JanelaSugestoes aoFechar={() => setSugestoes(false)}
                         aoPor={(m) => {
                           setSugestoes(false);
                           aviso.sucesso(m);
                           const destino: AbaOrdem = podeAprovar ? "A_COMPRAR" : "AGUARDANDO";
                           if (abaAtual !== destino) setAba(destino);
                           else void carregar();
                         }} />
      )}
      {comprando && (
        <JanelaComprar itens={comprando} aoFechar={() => setComprando(null)}
                       aoComprar={(ids, mensagem) => {
                         setComprando(null);
                         aviso.sucesso(mensagem, { texto: "desfazer", ao: () => void voltar(ids) });
                         void carregar();
                       }} />
      )}
      {corrigindo && (
        <JanelaCorrigir item={corrigindo} aoFechar={() => setCorrigindo(null)} soQuantidade={soQuantidade(corrigindo)}
                        aoSalvar={(m) => { setCorrigindo(null); aviso.sucesso(m); void carregar(); }} />
      )}
      {recusando && (
        <Confirmacao titulo={recusando.length === 1 ? "Recusar este pedido?" : `Recusar ${recusando.length} pedidos?`}
                     rotuloConfirmar="Recusar" rotuloCancelar="Voltar" perigo ocupado={ocupado}
                     aoConfirmar={() => void recusar()}
                     aoCancelar={() => { setRecusando(null); setMotivo(""); setMotivoCodigo(""); }}>
          <p>
            {recusando.length === 1
              ? `${recusando[0].item}, ${qtd(recusando[0].quantidade)} ${recusando[0].um}, não vai para a compra.`
              : "Eles não vão para a compra."}{" "}
            Quem pediu vê a recusa na aba Recusados.
          </p>
          <fieldset className="mt-3" id="ordem-motivos-recusa">
            <legend className="rotulo-campo">Motivo</legend>
            <div className="mt-1.5 flex flex-col gap-1.5">
              {!motivos.length && <span className="text-[13px] text-suave">Carregando os motivos…</span>}
              {motivos.map((m) => (
                <label key={m.codigo} className="flex cursor-pointer items-center gap-2 text-[14.5px]">
                  <input type="radio" name="ordem-motivo" value={m.codigo} data-motivo-recusa={m.codigo}
                         checked={motivoCodigo === m.codigo} onChange={() => setMotivoCodigo(m.codigo)} />
                  {m.nome}
                </label>
              ))}
            </div>
          </fieldset>
          <div className="mt-3">
            <Campo rotulo={motivoCodigo === "OUTRO" ? "Qual motivo" : "Complemento"} opcional={motivoCodigo !== "OUTRO"}>
              <textarea className="campo min-h-[4rem]" id="ordem-motivo-recusa" maxLength={300} rows={2}
                        placeholder={motivoCodigo === "TEM_ESTOQUE" ? "Ex.: no freezer 2" : "Ex.: comprar só na semana que vem"}
                        value={motivo} onChange={(e) => setMotivo(e.target.value)} />
            </Campo>
          </div>
        </Confirmacao>
      )}
      {vinculando && (
        <VincularCadastro descricao={vinculando.item} filtro={FILTRO_COMPRADOS} unidadeAtual={vinculando.um}
                          aoFechar={() => setVinculando(null)}
                          aoVincular={async (idProduto, um) => {
                            const r = await vincularItem(vinculando.id, idProduto, um);
                            aviso.sucesso(r.message);
                            setVinculando(null);
                            await carregar();
                          }} />
      )}
      {cancelando && (
        <Confirmacao titulo="Cancelar este pedido?" rotuloConfirmar="Cancelar pedido"
                     rotuloCancelar="Manter" perigo ocupado={ocupado}
                     aoConfirmar={() => void cancelar()} aoCancelar={() => setCancelando(null)}>
          {cancelando.item}, {qtd(cancelando.quantidade)} {cancelando.um}, sai da lista.
        </Confirmacao>
      )}
    </div>
  );
}


/** 🔑 (15/12/2026, dono) O cabeçalho que ordena: 1º clique crescente, 2º decrescente, 3º volta à ordem de sempre. */
function Ordenavel({ k, ordem, aoOrdenar, dica, children }: {
  k: string; ordem: string; aoOrdenar: (k: string) => void; dica?: string; children: React.ReactNode;
}) {
  const sobe = ordem === k;
  const desce = ordem === `-${k}`;
  return (
    <button type="button" data-ordenar={k} title={dica ?? "ordenar por esta coluna"}
            aria-sort={sobe ? "ascending" : desce ? "descending" : "none"}
            className={`flex items-center gap-1 text-left hover:text-tinta ${sobe || desce ? "text-tinta" : ""}`}
            onClick={() => aoOrdenar(k)}>
      {children}
      <span aria-hidden className="text-[11px]">{sobe ? "▲" : desce ? "▼" : "↕"}</span>
    </button>
  );
}
