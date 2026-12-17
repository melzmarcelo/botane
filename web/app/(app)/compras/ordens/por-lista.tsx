"use client";

import { KeyboardEvent, useCallback, useEffect, useMemo, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import BotaoDitado, { juntarFala } from "@/components/ditado";
import BuscaCadastro from "@/components/busca-cadastro";
import { Aviso, Confirmacao } from "@/components/ui";
import { fonteProdutos } from "@/lib/busca-cadastro";
import { textoParaNumero } from "@/lib/numeros";
import {
  AbaOrdem,
  ApelidoDaLista,
  esquecerApelido,
  FILTRO_COMPRADOS,
  interpretarLista,
  LeituraDaLista,
  LinhaLida,
  meusApelidos,
  NovoItem,
  opcoesDoProduto,
  pedirLote,
  qtdParaCampo,
  Urgencia,
  URGENCIAS,
} from "@/lib/ordens-compra";

/**
 * O pedido POR LISTA (pedido do dono de 10/12/2026, a partir do protótipo aprovado): a pessoa
 * escreve ou cola do WhatsApp, um item por linha ("batatinha 10kg lavada"), clica em Conferir e vê
 * ao lado como cada linha vai entrar. Ajusta o que precisar e gera tudo de uma vez.
 *
 * 🔑 **Quem lê é a API** (`/ordens-compra/interpretar`): regras, o jeito da pessoa (apelidos, 202)
 * e a IA só no que sobrou. A tela não adivinha nada.
 * 🔑 **Gerar é o `POST /lote` de sempre**, com a aprovação de sempre. O apelido só nasce da linha
 * que a pessoa CONFIRMOU ("Está certo"), trocou por uma alternativa ou corrigiu na busca.
 * 🔑 **O rascunho fica no navegador** (`localStorage`): recarregar a página não perde a lista.
 * ⚠️ "Confira" não impede gerar (o sistema já escolheu o mais provável); falta de quantidade, sim.
 */

type Linha = {
  chave: number;
  original: string;
  termo: string;
  situacao: LinhaLida["situacao"];
  produto: { id: number; rotulo: string; nome: string } | null;
  livre: string;
  quantidade: string;
  um: string;
  unidades: string[];
  avisoUnidade: string | null;
  observacao: string;
  urgencia: Urgencia;
  alternativas: { id: number; nome: string }[];
  aprendido: boolean;
  origem: LinhaLida["origem"];
  /** A pessoa confirmou ou corrigiu: o termo vira apelido dela ao gerar. */
  ensinou: boolean;
};

const RASCUNHO_ORDEM = "botane.ordem-por-lista";
const EXEMPLO = "batatinha 10kg lavada\ntomate 5 kg bem maduro\n2 cx de leite integral";

let proximaChave = 1;

function daLeitura(l: LinhaLida): Linha {
  return {
    chave: proximaChave++,
    original: l.original,
    termo: l.termo,
    situacao: l.situacao,
    produto: l.id_produto
      ? { id: l.id_produto, nome: l.produto ?? "", rotulo: l.codigo ? `${l.codigo} · ${l.produto}` : l.produto ?? "" }
      : null,
    livre: l.descricao_livre ?? "",
    quantidade: l.quantidade ? qtdParaCampo(l.quantidade) : "",
    um: l.um,
    unidades: l.unidades,
    avisoUnidade: l.aviso_unidade,
    observacao: l.observacao,
    urgencia: l.urgencia,
    alternativas: l.alternativas,
    aprendido: l.aprendido,
    origem: l.origem,
    ensinou: false,
  };
}

/** 🔑 (14/12/2026, pedido do dono: "add algum item direto nesta lista") A linha incluída à mão, sem passar pelo texto. */
function linhaEmBranco(gerais: string[]): Linha {
  return {
    chave: proximaChave++, original: "", termo: "", situacao: "CONFIRA", produto: null, livre: "",
    quantidade: "", um: gerais.includes("UN") ? "UN" : gerais[0] ?? "", unidades: [], avisoUnidade: null,
    observacao: "", urgencia: "SEMANA", alternativas: [], aprendido: false, origem: "regra", ensinou: false,
  };
}

/**
 * 🔑 (11/12/2026, pedido do dono: "no padrão da ordem de compra, permitir o lançamento Por lista nas solicitações")
 * O MESMO componente serve à solicitação entre lojas: muda de onde vêm os produtos, como se lê, a unidade e onde se
 * grava. Sem `destino`, é a ordem de compra de sempre.
 */
export type DestinoDaLista = {
  filtro: string;
  rascunho: string;
  interpretar: (texto: string) => Promise<LeituraDaLista>;
  opcoes: (idProduto: number) => Promise<{ unidades: string[]; um: string }>;
  gerar: (itens: { id_produto: number; quantidade: number; urgencia: Urgencia; observacao: string | null }[],
          apelidos: { termo: string; id_produto: number }[]) => Promise<{ message: string; aprendidos?: number }>;
  /** Frase quando está tudo certo, e o rótulo do botão. */
  pronto: (n: number) => string;
  rotuloGerar: string;
  /** Sem "para quando" (a transferência sai agora). */
  semUrgencia?: boolean;
  /** 🔑 (15/12/2026, dono) O exemplo da observação: o MESMO do "Um item por vez" de cada tela. */
  exemploObservacao?: string;
  /** Sem observação por item (a transferência não guarda). */
  semObservacao?: boolean;
};

/** O exemplo da observação do "Um item por vez" da ordem de compra (`form-pedido.tsx`). */
export const EXEMPLO_OBSERVACAO_COMPRA = "Ex.: Marca: Tirol · para a encomenda de sábado, acabou no freezer 2…";

/** O nome pelo qual a linha se ordena e se compara (produto do cadastro, senão o que foi escrito). */
const nomeDaLinha = (l: Linha) => (l.produto?.nome ?? l.livre ?? l.termo ?? l.original ?? "").trim();
const chaveDaLinha = (l: Linha) => (l.produto ? `p${l.produto.id}` : `l${nomeDaLinha(l).toLocaleLowerCase("pt-BR")}`);

/**
 * 🔑 (15/12/2026, pedido do dono) "Ao clicar em gerar, apresentar uma mensagem caso exista algum item duplicado":
 * o mesmo produto (ou o mesmo item escrito) em mais de uma linha. Não impede: a pessoa decide.
 */
export function repetidosDa(linhas: Linha[]): { nome: string; quantidades: string[] }[] {
  const grupos = new Map<string, Linha[]>();
  for (const l of linhas) {
    if (!l.produto && !l.livre.trim()) continue;
    const k = chaveDaLinha(l);
    grupos.set(k, [...(grupos.get(k) ?? []), l]);
  }
  return [...grupos.values()].filter((g) => g.length > 1)
    .map((g) => ({ nome: nomeDaLinha(g[0]), quantidades: g.map((l) => `${l.quantidade || "?"} ${l.um}`.trim()) }));
}

const faltaQuantidade = (l: Linha) => !((textoParaNumero(l.quantidade) ?? 0) > 0);
const faltaItem = (l: Linha) => !l.produto && !l.livre.trim();

export default function PedidoPorLista({ aoPedir, podeAprovar, destino }: {
  aoPedir: (status?: AbaOrdem) => void;
  podeAprovar: boolean;
  destino?: DestinoDaLista;
}) {
  const aviso = useAviso();
  const fonte = useMemo(() => fonteProdutos(destino?.filtro ?? FILTRO_COMPRADOS, { comInativos: true }), [destino?.filtro]);
  const RASCUNHO = destino?.rascunho ?? RASCUNHO_ORDEM;
  const [texto, setTexto] = useState("");
  const [conferido, setConferido] = useState<string | null>(null);
  const [linhas, setLinhas] = useState<Linha[] | null>(null);
  const [ia, setIa] = useState<LeituraDaLista["ia"] | null>(null);
  const [gerais, setGerais] = useState<string[]>([]);
  const [apelidos, setApelidos] = useState<ApelidoDaLista[]>([]);
  const [verApelidos, setVerApelidos] = useState(false);
  const [erro, setErro] = useState("");
  const [lendo, setLendo] = useState(false);
  const [gerando, setGerando] = useState(false);
  const [repetidos, setRepetidos] = useState<{ nome: string; quantidades: string[] }[] | null>(null);

  useEffect(() => {
    try { setTexto(localStorage.getItem(RASCUNHO) ?? ""); } catch { /* navegador sem armazenamento */ }
  }, [RASCUNHO]);
  const mudarTexto = (t: string) => {
    setTexto(t);
    try { if (t) localStorage.setItem(RASCUNHO, t); else localStorage.removeItem(RASCUNHO); } catch { /* idem */ }
  };

  // 🔑 13/12/2026: o ditado acrescenta ao que já está escrito (atualização em função: os pedaços chegam seguidos).
  const acrescentarFala = (pedaco: string) => setTexto((atual) => {
    const t = juntarFala(atual, pedaco);
    try { localStorage.setItem(RASCUNHO, t); } catch { /* idem */ }
    return t;
  });

  const carregarApelidos = useCallback(() => {
    meusApelidos().then(setApelidos).catch(() => setApelidos([]));
  }, []);
  useEffect(() => { carregarApelidos(); }, [carregarApelidos]);

  async function conferir() {
    if (!texto.trim()) return;
    setLendo(true);
    setErro("");
    try {
      const r = destino ? await destino.interpretar(texto) : await interpretarLista(texto);
      // Na solicitação não há item fora do cadastro: a linha sem produto fica "Falta o item" até escolher.
      // 🔑 (15/12/2026, dono) A conferência em ORDEM ALFABÉTICA: fica fácil achar o item e ver o repetido.
      setLinhas(r.linhas.map(daLeitura).map((l) =>
        (destino && !l.produto ? { ...l, livre: "", situacao: "CONFIRA" as const, unidades: [] } : l))
        .sort((a, b) => nomeDaLinha(a).localeCompare(nomeDaLinha(b), "pt-BR", { sensitivity: "base" })));
      setIa(r.ia);
      setGerais(r.unidades_gerais);
      setConferido(texto);
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Não foi possível conferir a lista");
    } finally {
      setLendo(false);
    }
  }

  // 🔑 (14/12/2026, dono) Incluir um item direto na conferência, sem reescrever a lista. Sem lista conferida, começa uma
  // conferência só com ele (e o texto, se houver, não é dado como "mudou depois da conferência").
  function incluirItem() {
    setLinhas((ls) => [...(ls ?? []), linhaEmBranco(gerais)]);
    if (linhas === null) setConferido(texto);
  }

  const mexer = (chave: number, mudanca: Partial<Linha>) =>
    setLinhas((ls) => ls && ls.map((l) => (l.chave === chave ? { ...l, ...mudanca } : l)));

  async function escolherProduto(l: Linha, id: number, nome: string, rotulo: string) {
    try {
      let unidades: string[];
      let padrao: string | null;
      if (destino) {
        const o = await destino.opcoes(id);
        unidades = o.unidades;
        padrao = o.um;
      } else {
        const o = await opcoesDoProduto(id);
        unidades = o.unidades.map((u) => u.um);
        padrao = o.um_padrao;
      }
      const um = unidades.find((u) => u.toUpperCase() === l.um.toUpperCase()) ?? padrao ?? unidades[0] ?? l.um;
      mexer(l.chave, {
        produto: { id, nome, rotulo }, situacao: "CADASTRO", alternativas: [], unidades, um,
        avisoUnidade: null, ensinou: !!l.termo,
      });
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível usar este produto");
    }
  }

  function paraItemEscrito(l: Linha) {
    mexer(l.chave, {
      produto: null, situacao: "LIVRE", livre: l.livre || l.termo || l.original,
      unidades: gerais, um: gerais.find((u) => u.toUpperCase() === l.um.toUpperCase()) ?? (gerais.includes("UN") ? "UN" : gerais[0] ?? ""),
      alternativas: [], avisoUnidade: null, ensinou: false, aprendido: false,
    });
  }

  /** O botão Gerar: com item repetido, pergunta antes. */
  function pedirGerar() {
    if (!linhas?.length) return;
    const r = repetidosDa(linhas);
    if (r.length) { setRepetidos(r); return; }
    void gerar();
  }

  async function gerar() {
    if (!linhas?.length) return;
    setRepetidos(null);
    setGerando(true);
    try {
      const itens: NovoItem[] = linhas.map((l) => ({
        ...(l.produto ? { id_produto: l.produto.id } : { descricao_livre: l.livre.trim() }),
        quantidade: textoParaNumero(l.quantidade) ?? 0,
        um: l.um,
        urgencia: l.urgencia,
        observacao: l.observacao.trim() || null,
      }));
      const ensinadas = linhas
        .filter((l) => l.ensinou && l.produto && l.termo)
        .map((l) => ({ termo: l.termo, id_produto: l.produto!.id }));
      const r = destino
        ? await destino.gerar(linhas.map((l) => ({ id_produto: l.produto!.id, quantidade: textoParaNumero(l.quantidade) ?? 0,
                                                   urgencia: l.urgencia, observacao: l.observacao.trim() || null })), ensinadas)
        : await pedirLote(itens, { origem: "lista", apelidos: ensinadas });
      const n = r.aprendidos ?? 0;
      aviso.sucesso(r.message + (n ? ` O sistema guardou ${n === 1 ? "1 jeito" : `${n} jeitos`} de você escrever.` : ""));
      setLinhas(null);
      setConferido(null);
      setIa(null);
      mudarTexto("");
      carregarApelidos();
      aoPedir(podeAprovar ? "A_COMPRAR" : "AGUARDANDO");
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : destino ? "Não foi possível concluir" : "Não foi possível gerar a ordem de compra");
    } finally {
      setGerando(false);
    }
  }

  async function esquecer(a: ApelidoDaLista) {
    try {
      const r = await esquecerApelido(a.id);
      aviso.sucesso(r.message);
      carregarApelidos();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível esquecer");
    }
  }

  // Ctrl+Enter confere sem tirar a mão do teclado; Enter sozinho é linha nova.
  function tecla(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
      e.preventDefault();
      void conferir();
    }
  }

  const n = linhas?.length ?? 0;
  const conta = (f: (l: Linha) => boolean) => (linhas ?? []).filter(f).length;
  const nFalta = conta((l) => faltaQuantidade(l) || faltaItem(l));
  const nConfira = conta((l) => !faltaQuantidade(l) && l.situacao === "CONFIRA");
  const nLivre = conta((l) => !faltaQuantidade(l) && l.situacao === "LIVRE");
  const nOk = n - nFalta - nConfira - nLivre;
  const resumo = [
    `${nOk} no cadastro`,
    nConfira ? `${nConfira} para conferir` : "",
    nLivre ? `${nLivre} fora do cadastro` : "",
    nFalta ? `${nFalta} incompleta${nFalta > 1 ? "s" : ""}` : "",
  ].filter(Boolean).join(" · ");
  const textoMudou = linhas !== null && conferido !== texto;

  return (
    <div className="flex flex-col gap-4" id="ordem-por-lista">
      {erro && <Aviso tipo="erro">{erro}</Aviso>}
      {repetidos && (
        <Confirmacao titulo="Há item repetido na lista" rotuloConfirmar="Gerar assim mesmo" rotuloCancelar="Voltar e ajustar"
                     aoConfirmar={() => void gerar()} aoCancelar={() => setRepetidos(null)} ocupado={gerando}>
          <p>Estes itens aparecem em mais de uma linha:</p>
          <ul className="mt-2 flex flex-col gap-1" id="ordem-lista-repetidos">
            {repetidos.map((r) => (
              <li key={r.nome}><strong>{r.nome}</strong>: {r.quantidades.join(" + ")}</li>
            ))}
          </ul>
          <p className="mt-3 text-[14px] text-suave">Se foi sem querer, volte e tire ou junte as linhas.</p>
        </Confirmacao>
      )}
      <div className="flex flex-col gap-5 lg:flex-row lg:items-start">
        {/* ── a lista, como a pessoa escreve ── */}
        <div className="flex flex-col gap-3 lg:w-[22rem] lg:shrink-0 xl:w-[26rem]">
          <div className="flex items-baseline justify-between gap-2">
            <label htmlFor="ordem-lista-texto" className="text-[17px] font-bold tracking-tight">Sua lista</label>
            {!texto && (
              <button type="button" className="text-[13px] font-semibold text-erva underline underline-offset-2 hover:text-tinta"
                      onClick={() => mudarTexto(EXEMPLO)}>
                Ver um exemplo
              </button>
            )}
          </div>
          <textarea id="ordem-lista-texto" className="campo min-h-[16rem] resize-y font-mono text-[14px] leading-relaxed lg:min-h-[22rem]"
                    spellCheck={false} maxLength={20000} value={texto}
                    placeholder={"Um item por linha, do seu jeito:\nbatatinha 10kg lavada\n2 cx de leite integral\novos 3 dz urgente"}
                    onChange={(e) => mudarTexto(e.target.value)} onKeyDown={tecla} />
          <BotaoDitado id="ordem-lista-falar" aoFalar={acrescentarFala} />
          <p className="text-[13px] leading-snug text-suave">
            Produto, quantidade e, se quiser, uma observação, em qualquer ordem. Pode colar do
            WhatsApp: o nome e a hora da mensagem são ignorados. &quot;Urgente&quot; ou &quot;hoje&quot; marca para hoje.
            Falando, diga &quot;próximo&quot; entre um item e outro.
          </p>
          {textoMudou && (
            <p className="rounded-md bg-alerta-claro px-3 py-2 text-[13px] text-alerta" id="ordem-lista-mudou">
              O texto mudou depois da conferência. Conferir de novo refaz as linhas ao lado.
            </p>
          )}
          <button type="button" className="btn btn-primario" id="ordem-lista-conferir"
                  disabled={!texto.trim() || lendo} onClick={() => void conferir()}>
            {lendo ? "Conferindo…" : linhas ? "Conferir de novo" : "Conferir"}
          </button>

          {apelidos.length > 0 && (
            <div className="border-t border-linha pt-3">
              <button type="button" className="text-[13px] font-semibold text-erva underline underline-offset-2 hover:text-tinta"
                      id="ordem-lista-ver-apelidos" aria-expanded={verApelidos}
                      onClick={() => setVerApelidos((v) => !v)}>
                {verApelidos ? "Esconder" : "Ver"} o que o sistema aprendeu do seu jeito de escrever ({apelidos.length})
              </button>
              {verApelidos && (
                <ul className="mt-2 flex flex-col gap-1" id="ordem-lista-apelidos">
                  {apelidos.map((a) => (
                    <li key={a.id} className="flex items-center justify-between gap-2 text-[13px]">
                      <span className="min-w-0 truncate">
                        <span className="font-mono text-suave">&quot;{a.termo}&quot;</span> = {a.produto}
                      </span>
                      <button type="button" className="shrink-0 text-[12px] text-suave underline hover:text-erro"
                              onClick={() => void esquecer(a)}>
                        esquecer
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}
        </div>

        {/* ── a conferência ── */}
        <div className="flex min-w-0 flex-1 flex-col gap-3">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <h2 className="text-[17px] font-bold tracking-tight">Conferência: como vai entrar</h2>
            {n > 0 && <p className="text-[13px] text-suave" id="ordem-lista-resumo">{n} {n === 1 ? "linha" : "linhas"} · {resumo}</p>}
          </div>

          {ia === "desligada" && (
            <p className="text-[13px] text-suave" id="ordem-lista-ia">
              A IA está desligada (falta a chave da Anthropic em Integrações ▸ Tradução): só as regras leram a lista.
            </p>
          )}
          {ia === "falhou" && (
            <p className="text-[13px] text-alerta" id="ordem-lista-ia">
              A IA não respondeu desta vez. Confira as linhas marcadas.
            </p>
          )}

          {linhas === null ? (
            <div className="rounded-xl border border-dashed border-linha2/60 px-6 py-12 text-center text-[15px] leading-relaxed text-suave"
                 id="ordem-lista-vazia">
              Escreva a lista e clique em <strong className="text-tinta">Conferir</strong>. Cada linha aparece
              aqui com o produto do cadastro, a quantidade e a observação, para você revisar antes de gerar.
              <div className="mt-4">
                <button type="button" className="btn btn-secundario" id="ordem-lista-incluir-vazia" onClick={incluirItem}>
                  + Incluir um item
                </button>
              </div>
            </div>
          ) : linhas.length === 0 ? (
            <div className="rounded-xl border border-dashed border-linha2/60 px-6 py-8 text-center text-suave">
              Nenhuma linha com item na lista.
            </div>
          ) : (
            <ol className="flex flex-col divide-y divide-linha rounded-xl border border-linha">
              {linhas.map((l) => (
                <LinhaDaConferencia key={l.chave} l={l} fonte={fonte} gerais={gerais}
                                    mexer={(m) => mexer(l.chave, m)}
                                    escolher={(id, nome, rotulo) => void escolherProduto(l, id, nome, rotulo)}
                                    paraItemEscrito={destino ? undefined : () => paraItemEscrito(l)}
                                    semUrgencia={!!destino?.semUrgencia}
                                    semObservacao={!!destino?.semObservacao}
                                    exemplo={destino?.exemploObservacao ?? EXEMPLO_OBSERVACAO_COMPRA}
                                    remover={() => setLinhas((ls) => ls && ls.filter((x) => x.chave !== l.chave))} />
              ))}
            </ol>
          )}
          {linhas !== null && (
            <button type="button" className="btn btn-secundario self-start" id="ordem-lista-incluir" onClick={incluirItem}>
              + Incluir um item
            </button>
          )}

          {n > 0 && (
            <div className="flex flex-col gap-3 rounded-lg bg-erva-claro/60 px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
              <p className="text-[14px]" id="ordem-lista-aviso">
                {nFalta
                  ? <span className="text-erro">Falta {nFalta === 1 ? "completar 1 linha" : `completar ${nFalta} linhas`} (produto ou quantidade). Preencha ou tire a linha.</span>
                  : nConfira
                    ? <>Há {nConfira === 1 ? "1 linha" : `${nConfira} linhas`} em <strong>Confira</strong>: o sistema escolheu o mais provável. Dá para gerar assim, mas vale olhar.</>
                    : destino ? <>{destino.pronto(n)}</>
                    : <>Tudo certo: {n === 1 ? "1 item vai" : `${n} itens vão`} {podeAprovar ? "para A comprar" : "para aprovação"}.</>}
              </p>
              <button type="button" className="btn btn-primario shrink-0" id="ordem-lista-gerar"
                      disabled={gerando || nFalta > 0} onClick={pedirGerar}>
                {gerando ? "Gerando…" : destino?.rotuloGerar ?? "Gerar ordem de compra"}
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function Selo({ l }: { l: Linha }) {
  if (faltaQuantidade(l) || faltaItem(l)) {
    return <span className="whitespace-nowrap rounded-full bg-erro-claro px-2.5 py-1 text-[12px] font-semibold text-erro">
      {faltaItem(l) ? "Falta o item" : "Falta quantidade"}
    </span>;
  }
  if (l.situacao === "CONFIRA") {
    return <span className="whitespace-nowrap rounded-full bg-alerta-claro px-2.5 py-1 text-[12px] font-semibold text-alerta">Confira</span>;
  }
  if (l.situacao === "LIVRE") {
    return <span className="whitespace-nowrap rounded-full border border-linha2/50 bg-superficie2 px-2.5 py-1 text-[12px] font-semibold text-suave">Fora do cadastro</span>;
  }
  return <span className="whitespace-nowrap rounded-full bg-erva-claro px-2.5 py-1 text-[12px] font-semibold text-erva">No cadastro</span>;
}

function LinhaDaConferencia({ l, fonte, gerais, mexer, escolher, paraItemEscrito, remover, semUrgencia, semObservacao,
  exemplo }: {
  l: Linha;
  fonte: ReturnType<typeof fonteProdutos>;
  gerais: string[];
  mexer: (m: Partial<Linha>) => void;
  escolher: (id: number, nome: string, rotulo: string) => void;
  paraItemEscrito?: () => void;
  remover: () => void;
  semUrgencia?: boolean;
  semObservacao?: boolean;
  exemplo: string;
}) {
  const unidades = l.unidades.length ? l.unidades : gerais;
  // 🔑 Uma coluna só: etiqueta e "você escreveu" em cima, o produto, e os campos embaixo. Ao lado
  // da lista a conferência tem ~570px num notebook; com a etiqueta numa coluna à parte, a
  // observação ficava espremida até sumir.
  const noCadastro = !!l.produto || l.situacao !== "LIVRE";
  return (
    <li className="flex flex-col gap-2 p-3 sm:p-4" data-ordem-lista-linha={l.situacao}>
      <div className="flex items-start gap-2">
        <div className="flex min-w-0 flex-1 flex-wrap items-center gap-x-2.5 gap-y-1">
          <Selo l={l} />
          {l.original ? (
            <span className="min-w-0 truncate font-mono text-[12px] text-suave" title={l.original}>
              você escreveu: {l.original}
            </span>
          ) : <span className="text-[12px] text-suave" data-incluido-a-mao="1">incluído à mão</span>}
          {l.aprendido && <span className="text-[12px] text-erva">pelo seu jeito de escrever</span>}
          {l.origem === "ia" && <span className="text-[12px] text-alerta">sugerido pela IA</span>}
        </div>
        <button type="button" aria-label="Tirar a linha" title="Tirar a linha" onClick={remover}
                className="-mr-1 -mt-1 flex h-9 w-9 shrink-0 items-center justify-center rounded-md text-suave hover:bg-superficie2 hover:text-erro">
          <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor"
               strokeWidth="2" strokeLinecap="round"><path d="M6 6l12 12M18 6L6 18" /></svg>
        </button>
      </div>

      {noCadastro ? (
        <BuscaCadastro key={`${l.chave}-${l.produto?.id ?? 0}`} fonte={fonte} selecionado={l.produto}
                       aoEscolher={(i) => {
                         if (i) escolher(i.id, i.nome, i.codigo ? `${i.codigo} · ${i.nome}` : i.nome);
                         else mexer({ produto: null });
                       }} />
      ) : (
        <input className="campo" aria-label="O que precisa ser comprado" maxLength={160}
               value={l.livre} onChange={(e) => mexer({ livre: e.target.value })} />
      )}

      {l.situacao === "CONFIRA" && l.produto && (
        <div className="flex flex-wrap items-center gap-1.5">
          <button type="button" className="btn btn-primario px-2.5 py-1 text-[12.5px]"
                  onClick={() => mexer({ situacao: "CADASTRO", alternativas: [], ensinou: !!l.termo })}>
            Está certo
          </button>
          {l.alternativas.map((a) => (
            <button key={a.id} type="button" className="btn btn-secundario px-2.5 py-1 text-[12.5px]"
                    onClick={() => escolher(a.id, a.nome, a.nome)}>
              ou {a.nome}
            </button>
          ))}
        </div>
      )}

      <div className="grid grid-cols-2 gap-2 sm:grid-cols-[5.5rem_6.5rem_10.5rem] xl:grid-cols-[5.5rem_6.5rem_10.5rem_minmax(0,1fr)]">
        <input className="campo text-right font-mono" aria-label="Quantidade" inputMode="decimal" placeholder="Qtd."
               value={l.quantidade} onChange={(e) => mexer({ quantidade: e.target.value })} />
        <select className="campo" aria-label="Unidade" value={l.um}
                onChange={(e) => mexer({ um: e.target.value, avisoUnidade: null })}>
          {!unidades.includes(l.um) && <option value={l.um}>{l.um || "Unidade"}</option>}
          {unidades.map((u) => <option key={u} value={u}>{u}</option>)}
        </select>
        {!semUrgencia && (
          <select className="campo col-span-2 sm:col-span-1" aria-label="Para quando" value={l.urgencia}
                  onChange={(e) => mexer({ urgencia: e.target.value as Urgencia })}>
            {URGENCIAS.map((u) => <option key={u.valor} value={u.valor}>{u.rotulo}</option>)}
          </select>
        )}
        {!semObservacao && (
          <input className="campo col-span-2 sm:col-span-3 xl:col-span-1" aria-label="Observação (opcional)" maxLength={300}
                 placeholder={exemplo}
                 value={l.observacao} onChange={(e) => mexer({ observacao: e.target.value })} />
        )}
      </div>

      {l.avisoUnidade && <p className="text-[12.5px] text-alerta">{l.avisoUnidade}</p>}
      {paraItemEscrito && <p className="text-[12.5px] text-suave">
        {!noCadastro && <>Entra como item escrito; quem compra liga ao cadastro depois. </>}
        {noCadastro ? (
          <button type="button" className="underline underline-offset-2 hover:text-tinta" onClick={paraItemEscrito}>
            Não está no cadastro
          </button>
        ) : (
          <button type="button" className="underline underline-offset-2 hover:text-tinta"
                  onClick={() => mexer({ situacao: "CONFIRA", produto: null })}>
            Buscar no cadastro
          </button>
        )}
      </p>}
    </li>
  );
}
