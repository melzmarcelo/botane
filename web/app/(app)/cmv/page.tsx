"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { hoje } from "@/lib/datas";
import { useAviso } from "@/components/aviso-flutuante";
import { useSessao } from "@/lib/sessao";
import { nomeTipo, reais } from "@/lib/cadastros";
import BotaoExportar from "@/components/exportar";
import ComparacaoPorLoja from "@/components/comparacao-por-loja";
import EscolhaDeLojas from "@/components/escolha-de-lojas";
import { useEstadoNaUrl } from "@/lib/estado-na-url";
import { Aviso, Carregando, Cartao, Confirmacao, Etiqueta, Vazio } from "@/components/ui";
import CabecalhoTela from "@/components/cabecalho-tela";
import RelatoriosDono from "./relatorios-dono";
import Movimentacao from "./movimentacao";
import Cascata from "./cascata";
import Quebra, { EIXOS, type Eixo } from "./quebra";
import MemoriaDeCalculo from "./memoria";
import ConferenciaDoFechamentoLista, { ListaDePendencias } from "./conferencia";
import { conferirPeriodo, type PendenciaDoFechamento } from "@/lib/cmv";

import { pct, plural, qtd } from "@/lib/numeros";
import LinkProduto from "@/components/link-produto";
type Apuracao = {
  /** 🔑 (09/12/2026) Na rede, cada loja lado a lado. */
  lojas?: number[];
  por_loja?: { id_unidade: number; loja: string; receita: number; cmv_real: number; cmv_teorico: number; food_cost_pct: number | null; fechado: boolean }[];
  /** Na rede, as lojas que já fecharam o período — `fechado` só com todas. */
  lojas_fechadas?: number[];
  inicio: string;
  fim: string;
  estoque_inicial: number;
  compras: number;
  estoque_final: number;
  cmv_real: number;
  cmv_teorico: number;
  variancia: number;
  variancia_pct: number | null;
  perdas: number;
  consumo_interno: number;
  /** As partes do consumo interno pelo motivo do documento (134). */
  consumo_por_motivo?: { motivo: string; rotulo: string; valor: number }[];
  ajustes: number;
  receita: number;
  vendas: number;
  itens_sem_custo: number;
  itens_com_custo?: number;
  /** A receita que TEM ficha, em reais — o numerador da cobertura. */
  receita_com_custo?: number;
  cobertura_ficha_pct: number;
  food_cost_pct: number | null;
  fechado: boolean;
  ciclo: string;
  rotulo: string | null;
  /** 🔑 As palavras com que a tela se refere ao período desta loja — mês,
   *  semana ou dia, já com a preposição contraída. Vêm do servidor pelo mesmo
   *  motivo do `rotulo`: ele é o único que sabe qual é o ciclo, e remontar a
   *  frase aqui daria duas versões da mesma verdade. */
  termos?: { o: string; do: string; deste: string; neste: string };
  grupos?: {
    nome: string;
    cmv: number;
    compras: number;
    produtos: number;
    tipos: string[];
    considerar_no_cmv: boolean;
  }[];
  tipos_fora_do_cmv?: string[];
};

type LinhaAbc = {
  id_produto: number;
  codigo: string;
  produto: string;
  quantidade: number;
  valor: number;
  participacao_pct: number;
  acumulada_pct: number;
  classe: string;
};

type LinhaMargem = {
  id_produto: number | null;
  produto: string;
  quantidade: number;
  receita: number;
  custo: number;
  margem: number;
  margem_pct: number | null;
  food_cost_pct: number | null;
  sem_custo: boolean;
};

type Periodo = {
  inicio: string;
  fim: string;
  rotulo: string;
  corrente: boolean;
  status: string | null;
  fechavel: boolean;
};

type Ciclo = { ciclo: string; descricao: string; periodos: Periodo[] };

type Fechamento = {
  id: number;
  competencia: string;
  inicio: string;
  fim: string;
  rotulo: string | null;
  ciclo: string;
  cmv_real: number;
  cmv_teorico: number;
  variancia: number;
  receita: number;
  food_cost_pct: number | null;
  status: string;
  fechado_por: string | null;
};


export default function PaginaCmv() {
  const aviso = useAviso();
  const { pode } = useSessao();
  // ⚠️ **Quem diz qual é o período é o servidor.** A casa pode fechar por dia,
  // por semana ou por mês, e a semana que fecha na quarta não se calcula com
  // `primeiroDiaDoMes()`. Enquanto o ciclo não chega, as datas ficam vazias e a
  // apuração não é pedida — um flash com o mês do calendário numa casa que
  // fecha por semana já seria um número errado na tela.
  const [inicio, setInicio] = useState("");
  const [fim, setFim] = useState("");
  const [ciclo, setCiclo] = useState<Ciclo | null>(null);
  const [a, setA] = useState<Apuracao | null>(null);
  const [abc, setAbc] = useState<LinhaAbc[] | null>(null);
  const [margem, setMargem] = useState<LinhaMargem[] | null>(null);
  const [fechamentos, setFechamentos] = useState<Fechamento[]>([]);
  // Fechar e reabrir mês são as duas ações que mudam o que já foi contado ao
  // dono — as duas perguntam antes.
  const [confirmando, setConfirmando] = useState<
    { tipo: "fechar" } | { tipo: "reabrir"; id: number; competencia: string } | null
  >(null);
  /**
   * 🔑 **As abas do painel** (16/09/2026, protótipo aprovado pelo dono). Eram
   * quatro listas empilhadas sob os ladrilhos; passam a ser sete perguntas, e a
   * primeira é **a conta** — que antes só existia como tabela no meio da tela e
   * pedia que a subtração se montasse na cabeça de quem lê.
   */
  const [aba, setAba] = useState<
    "conta" | "quebra" | "abc" | "margem" | "movimentacao" | "precos" | "memoria"
  >("conta");
  /**
   * 🔑 **O RECORTE** — *"podendo ter a opção de ser pela empresa, por loja, por
   * local de estoque, setor, categoria, produto"*. `escopo` diz QUAIS lojas
   * entram na conta; `eixo` diz como a aba Quebra a fatia. São perguntas
   * diferentes: dá para ver a empresa inteira quebrada por setor.
   */
  // 🔑 (09/12/2026, pedido do dono) O "Escopo" (esta loja / empresa) virou a escolha das outras telas: esta loja,
  // OUTRA loja ou a rede, no endereço. A conta e a Quebra somam a rede; as abas de uma loja só (ABC, margem,
  // movimentação, preços, memória) mostram a outra loja e, na rede, dizem que não somam.
  const [lojas, setLojas] = useEstadoNaUrl<string>("lojas", "", { atraso: 0 });
  const rede = lojas === "todas";
  const qLojas = lojas ? `&lojas=${encodeURIComponent(lojas)}` : "";
  const [eixo, setEixo] = useState<Eixo>("setor");
  const [erro, setErro] = useState("");
  const [ocupado, setOcupado] = useState(false);

  // O ciclo é pedido uma vez: ele muda na tela de Lojas, não aqui.
  useEffect(() => {
    api
      .get<Ciclo>("/cmv/periodos?quantos=12")
      .then((c) => {
        setCiclo(c);
        // `?periodo=AAAA-MM-DD` (o início) abre aquele período — é como o alerta "período
        // ainda não fechado" leva direto à semana que falta fechar (29/10/2026).
        const pedido = new URLSearchParams(window.location.search).get("periodo");
        const atual = c.periodos.find((p) => p.inicio === pedido)
          ?? c.periodos.find((p) => p.corrente) ?? c.periodos[0];
        if (atual) {
          setInicio(atual.inicio);
          // O período corrente ainda não acabou: mostrar até hoje, não até o
          // fim que ainda vai acontecer.
          setFim(atual.fim > hoje() ? hoje() : atual.fim);
        }
      })
      .catch((e) => setErro(e instanceof Error ? e.message : "Falha ao carregar"));
  }, []);

  const carregar = useCallback(async () => {
    if (!inicio || !fim) return;
    const q = `inicio=${inicio}&fim=${fim}`;
    try {
      const [ap, cur, mar, fec] = await Promise.all([
        api.get<Apuracao>(`/cmv/apuracao?${q}${qLojas}`),
        rede ? Promise.resolve([] as LinhaAbc[]) : api.get<LinhaAbc[]>(`/cmv/abc?${q}&limite=30${qLojas}`),
        rede ? Promise.resolve([] as LinhaMargem[]) : api.get<LinhaMargem[]>(`/cmv/margem?${q}&limite=30${qLojas}`),
        api.get<Fechamento[]>("/cmv/fechamentos"),
      ]);
      setA(ap);
      // 🔑 O que ainda distorce o lado REAL deste recorte. À parte e sem travar a
      // tela: é aviso, e um aviso fora do ar não pode esconder o número.
      // ⚠️ Só no escopo da loja — a conferência é por loja, como o fechamento.
      setPendencias([]);
      if (!lojas && !ap.fechado) {
        conferirPeriodo(inicio, fim)
          .then((c) => setPendencias(c.itens.filter((i) => i.peso === "distorce")))
          .catch(() => {});
      }
      setAbc(cur);
      setMargem(mar);
      setFechamentos(fec);
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Falha ao carregar");
    }
  }, [inicio, fim, lojas, rede, qLojas]);

  useEffect(() => {
    void carregar();
  }, [carregar]);

  /** O que distorce o CMV REAL do recorte na tela (nota não lançada, saldo negativo…). */
  const [pendencias, setPendencias] = useState<PendenciaDoFechamento[]>([]);

  /** Quantas pendências da conferência mudam o número — muda o rótulo do botão. */
  const [distorcem, setDistorcem] = useState(0);

  async function fechar() {
    setOcupado(true);
    setErro("");
    try {
      const r = await api.post<{ rotulo: string; variancia: number }>("/cmv/fechamentos", {
        competencia: inicio,
      });
      aviso.sucesso(
        `Período de ${r.rotulo} fechado. A partir de agora, lançamento com data dentro dele exige permissão de retroativo.`,
      );
      await carregar();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível fechar");
    } finally {
      setOcupado(false);
    }
  }

  async function reabrir(id: number) {
    setErro("");
    try {
      await api.post(`/cmv/fechamentos/${id}/reabrir`);
      aviso.sucesso("Período reaberto — e isso ficou registrado na auditoria.");
      await carregar();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível reabrir");
    }
  }

  const variânciaAlta = a && a.cmv_teorico > 0 && Math.abs(a.variancia_pct ?? 0) > 5;
  /** Abaixo disto o CMV teórico — e a variância com ele — medem o cadastro. */
  const pobreDeFicha = !!a && a.receita > 0 && a.cobertura_ficha_pct < 95;
  // 🔑 **CMV negativo não é economia, é conta que não fecha** (auditoria de 29/10/2026: a
  // semana de 26/10 no ar deu −R$ 5.599 e food cost de −45%, mostrados como número comum).
  // O estoque final ficou maior que o inicial mais as compras — entrou mercadoria que não
  // passou por compra. O food cost dele não é um número: a tela diz "—" e explica.
  const cmvNegativo = !!a && a.cmv_real < 0;
  /** O título de cada aviso que muda o número — a linha do bloco recolhido. */
  const avisosDoNumero = [
    pendencias.length > 0 && "o real está incompleto",
    pobreDeFicha && "o teórico não é confiável",
    (a?.tipos_fora_do_cmv?.length ?? 0) > 0 && "há grupo fora do CMV",
  ].filter((x): x is string => !!x);

  return (
    <div className="flex flex-col gap-6">
      <CabecalhoTela
        caminho="CMV"
        titulo={<>Painel de CMV</>}
        explica={
          <>
            O real vem do estoque; o teórico, das fichas técnicas com as vendas do período. A
            diferença entre os dois é o número que vale olhar todo dia.
          </>
        }
        acoes={
          /* 🔑 **No cabeçalho só o RECORTE** (pedido do dono, 16/09/2026:
             primeiro *"os filtros e botão do cabeçalho estão misturados,
             podendo haver confusão"*, depois *"retirar o baixar e o imprimir
             tela do cabeçalho"*). A primeira volta separou os dois grupos com
             um traço; a segunda tirou os botões daqui de vez. Baixar virou
             **um** botão, na barra das abas, porque o que ele baixa depende da
             aba — e um botão longe do que ele baixa se clica sem saber o que
             vem.
             ⚠️ **"Imprimir a tela" saiu, o recurso não**: `Ctrl+P` continua
             imprimindo o painel com os cartões e os gráficos, e as regras de
             `@media print` continuam em `globals.css`. O que sumiu foi o botão
             que duplicava o atalho do navegador ao lado de um "Baixar" que faz
             outra coisa. */
          <div className="nao-imprimir flex flex-wrap items-end gap-2">
            {/* 🔑 **Só os períodos do CMV, sem data solta** (pedido do dono,
                16/09/2026: *"colocar como filtro de período somente os
                períodos do CMV, não os de data inicial e final"*).
                ⚠️ **Data digitada à mão é onde o engano entra**: "17/08 a
                23/08" com um dia a mais e a apuração deixa de bater com o
                fechamento — e ninguém percebe, porque o número continua
                saindo. O ciclo da loja (mensal, semanal ou diário) é o único
                recorte em que a conta fecha com o que foi fechado.
                ⚠️ **O período em curso é truncado em HOJE**, então o `fim` do
                estado não é o `fim` do período: o seletor casa pelo INÍCIO,
                que é a chave de verdade. Casando pelos dois, o período
                corrente nunca aparecia escolhido. */}
            {ciclo && ciclo.periodos.length > 0 && (
              <label>
                <span className="rotulo-campo">Período</span>
                <span className="mt-1.5 block w-[290px] max-w-full">
                  <select
                    className="campo"
                    value={ciclo.periodos.find((p) => p.inicio === inicio)?.inicio ?? ""}
                    onChange={(e) => {
                      const p = ciclo.periodos.find((x) => x.inicio === e.target.value);
                      if (!p) return;
                      setInicio(p.inicio);
                      setFim(p.fim > hoje() ? hoje() : p.fim);
                    }}
                  >
                    {ciclo.periodos.map((p) => (
                      <option key={p.inicio} value={p.inicio}>
                        {p.rotulo}
                        {p.corrente
                          ? " (em curso)"
                          : p.status === "FECHADO"
                            ? " · fechado"
                            : ""}
                      </option>
                    ))}
                  </select>
                </span>
              </label>
            )}
            {/* 🔑 O ESCOPO virou a escolha de lojas logo acima (09/12/2026): esta loja, outra ou a rede. */}
            {/* 🔑 **Ver por**: o eixo da aba Quebra. Fica aqui em cima, e não
                dentro dela, porque é decisão de RECORTE — a mesma família do
                período e do escopo. */}
            <label>
              <span className="rotulo-campo">Ver por</span>
              <span className="mt-1.5 block w-[160px]">
                <select
                  className="campo"
                  value={eixo}
                  onChange={(e) => {
                    setEixo(e.target.value as Eixo);
                    setAba("quebra");
                  }}
                >
                  {(Object.keys(EIXOS) as Eixo[]).map((x) => (
                    <option key={x} value={x}>
                      {EIXOS[x]}
                    </option>
                  ))}
                </select>
              </span>
            </label>
          </div>
        }
      />

      <EscolhaDeLojas valor={lojas} aoMudar={setLojas} />
      {erro && <Aviso tipo="erro">{erro}</Aviso>}

      {!a ? (
        <Carregando />
      ) : (
        <>
          {/* 🔑 **A CONFIANÇA do número vem ANTES do número** (16/09/2026,
              protótipo aprovado). Com 28% de cobertura de ficha, a variância de
              235% desta base não é notícia sobre a cozinha — é sobre o cadastro:
              o teórico compara a fatia que tem ficha contra o CMV inteiro. O
              painel mostrava o número grande e calava sobre isso.
              ⚠️ Fica ACIMA dos ladrilhos, não abaixo: quem lê o número já leu. */}
          {/* ⚠️ `info` É o amarelo da casa: `.aviso-info` usa `--color-alerta`.
              Ver `globals.css` — o nome ficou do começo e a cor é a certa. */}
          {/* 🔑 **O lado REAL também diz quando não tem base** (05/10/2026). A faixa
              de baixo fala do teórico; do real o painel calava — e um mês de
              R$ 235 mil de receita mostrava food cost de 1,38% porque 94 notas do
              período não tinham sido lançadas. É a mesma lista da janela de
              fechar, antes do número e não depois. */}
          {/* 🔑 **Os avisos que mudam o número, num bloco só** (auditoria de 29/10/2026): eram
              três faixas amarelas antes dos ladrilhos e o CMV ficava na segunda dobra.
              ⚠️ Continua ACIMA do número (decisão de 16/09: a confiança vem antes) — só que
              numa linha que diz QUAIS são, e abre para o detalhe. O vermelho do CMV negativo
              fica fora daqui, sempre aberto. */}
          {avisosDoNumero.length > 0 && (
            <details className="aviso aviso-info" id="cmv-avisos">
              <summary className="cursor-pointer">
                <b>
                  {avisosDoNumero.length === 1
                    ? "1 coisa muda este número"
                    : `${avisosDoNumero.length} coisas mudam este número`}
                  :
                </b>{" "}
                {avisosDoNumero.join(" · ")}
              </summary>
              <div className="mt-2 space-y-3">
                {pendencias.length > 0 && (
                  <div>
                    <p>
                      <b>O CMV real deste período ainda está incompleto.</b> Os pontos abaixo mudam o
                      número — e o food cost junto.
                    </p>
                    <ListaDePendencias itens={pendencias} />
                  </div>
                )}
                {pobreDeFicha && (
                  <p>
                    <b>O CMV teórico deste período não é confiável.</b> Só{" "}
                    {pct(a.cobertura_ficha_pct)} da receita tem ficha técnica —{" "}
                    <b className="mono">{a.itens_sem_custo}</b> itens vendidos não sabem o próprio
                    custo e entram na conta valendo zero
                    {a.receita_com_custo != null && (
                      <>
                        {" "}
                        ({reais(a.receita_com_custo)} dos {reais(a.receita)} vendidos)
                      </>
                    )}
                    . Por isso a variância aparece em {pct(a.variancia_pct)}: ela está medindo o
                    cadastro, não a cozinha.{" "}
                    <Link href="/vendas" className="underline">
                      ver os itens sem custo
                    </Link>
                  </p>
                )}
                {/* ⚠️ O aviso vem ANTES da conta, não depois: quem compara o CMV
                    deste mês com o do mês passado precisa saber que a régua mudou. */}
                {(a.tipos_fora_do_cmv?.length ?? 0) > 0 && (
                  <p>
                    {(a.grupos ?? [])
                      .filter((g) => !g.considerar_no_cmv)
                      .map((g) => g.nome)
                      .join(", ") || "Um grupo"}{" "}
                    está <b>fora do CMV real</b>: o custo de{" "}
                    {(a.tipos_fora_do_cmv ?? []).map(nomeTipo).join(", ").toLowerCase()} não entra na
                    conta abaixo nem no food cost. Ele continua à vista, em linha própria — quem
                    quiser somá-lo, soma.{" "}
                    <Link href="/cadastros?aba=grupos-cmv" className="underline">
                      mudar isso
                    </Link>
                  </p>
                )}
              </div>
            </details>
          )}

          {cmvNegativo && (
            <Aviso tipo="erro">
              <b>O CMV real saiu negativo ({reais(a.cmv_real)}): esta conta não fecha.</b> O
              estoque final ficou maior que o inicial mais as compras — entrou mercadoria que não
              passou por compra: nota não lançada, contagem a mais no inventário, ajuste de
              entrada ou o estoque inicial faltando. O food cost fica sem número até isso ser
              acertado.{" "}
              {/* 🔑 v1.2.0 (análise de 30/10/2026): o aviso diz QUAL causa pesa, com o número.
                  No ar, a semana de 26/10 deu −R$ 5,3 mil porque um inventário achou +R$ 6,7 mil:
                  a conta está certa (devolve o consumo contado a mais antes), só não se explicava. */}
              {a.ajustes > 0 && a.ajustes >= -a.cmv_real && (
                <>
                  Aqui a causa é a contagem: <b>{reais(a.ajustes)} entraram por ajuste de
                  inventário</b> neste período — a contagem achou mais do que o sistema tinha (saídas
                  antigas lançadas sem a entrada correspondente). O número devolve o consumo que os
                  períodos anteriores contaram a mais.{" "}
                </>
              )}
              <button type="button" className="underline" onClick={() => setAba("memoria")}>
                abrir a memória de cálculo
              </button>
            </Aviso>
          )}

          <div className="grid gap-px overflow-hidden rounded border border-linha bg-linha sm:grid-cols-2 xl:grid-cols-4">
            {[
              {
                r: "CMV real", selo: "do razão", v: reais(a.cmv_real),
                d: cmvNegativo
                  ? "negativo: entrou mercadoria sem compra — veja o aviso acima"
                  : "o que saiu do estoque: comprado, contado e baixado",
                cor: cmvNegativo ? "text-erro" : "text-erva",
              },
              {
                r: "Receita", v: reais(a.receita),
                d: `${plural(a.vendas, "venda", "vendas")} no período`,
              },
              {
                r: "Food cost", v: cmvNegativo ? "—" : pct(a.food_cost_pct),
                d: cmvNegativo
                  ? "não se calcula com o CMV negativo"
                  : `CMV real ÷ receita${rede ? " · rede inteira" : ""}`,
              },
              // ⚠️ O teórico leva o SELO da cobertura: sem ele, ele compete de
              // igual para igual com o real, e não é a mesma coisa.
              // ⚠️ **A variância perdeu o ladrilho e virou a LEGENDA do teórico**
              // (16/09/2026, protótipo aprovado). Sozinha ela competia de igual
              // com o CMV real, e ela não é um número: é a RELAÇÃO entre dois —
              // fora do lugar onde essa relação nasce, ninguém sabe do que ela
              // é diferença. O ladrilho vago virou Receita, que faltava.
              {
                r: "CMV teórico",
                selo: pobreDeFicha ? `${pct(a.cobertura_ficha_pct)} de ficha` : undefined,
                v: reais(a.cmv_teorico),
                d: "o que as fichas dizem que deveria ter saído",
                extra: `Variância: ${reais(a.variancia)} (${pct(a.variancia_pct)})`,
                cor: pobreDeFicha ? "text-alerta" : undefined,
              },
            ].map((c) => (
              <div key={c.r} className="bg-superficie p-4">
                <p className="rotulo flex items-center justify-between gap-2">
                  {c.r}
                  {c.selo && <Etiqueta cor="alerta">{c.selo}</Etiqueta>}
                </p>
                <p className={`mono mt-1 text-[24px] ${c.cor ?? ""}`}>{c.v}</p>
                <p className="mt-0.5 text-[12.5px] leading-snug text-suave">{c.d}</p>
                {c.extra && (
                  <p className="mono mt-1 text-[12.5px] leading-snug text-suave">{c.extra}</p>
                )}
              </div>
            ))}
          </div>

          {/* ⚠️ A variância só vira aviso quando o teórico MERECE confiança:
              com meia cozinha sem ficha, dizer "saiu 15 mil a mais" é acusar o
              estoque de um buraco que está no cadastro. */}
          {variânciaAlta && !pobreDeFicha && (
            <Aviso tipo={a.variancia > 0 ? "erro" : "info"}>
              {a.variancia > 0
                ? `Saiu ${reais(a.variancia)} a mais do estoque do que as receitas justificam. Olhe perdas (${reais(a.perdas)}), porção fora do padrão e desvio.`
                : `O estoque consumiu ${reais(Math.abs(a.variancia))} a menos que o teórico — costuma ser prato vendido sem ficha ou ficha exagerada.`}
            </Aviso>
          )}

          {/* 🔑 **Sete perguntas, não quatro listas** (16/09/2026, protótipo
              aprovado). A primeira é A CONTA — ela existia como tabela no meio
              da tela e pedia que a subtração se montasse na cabeça de quem lê.
              ⚠️ A ordem é a da leitura: primeiro o total, depois onde ele pesa,
              depois o detalhe, e por último a prova. */}
          <nav className="flex flex-wrap gap-1 border-b border-linha" role="tablist">
            {([
              ["conta", "A conta"],
              ["quebra", `Quebra por ${EIXOS[eixo]}`],
              ["abc", "Curva ABC"],
              ["margem", "Margem por prato"],
              ["movimentacao", "Movimentação"],
              ["precos", "O que subiu de preço"],
              ["memoria", "Memória de cálculo"],
            ] as const).map(([x, texto]) => (
              <button
                key={x}
                role="tab"
                aria-selected={aba === x}
                onClick={() => setAba(x)}
                className={`-mb-px min-h-[44px] border-b-2 px-3 py-2 text-[14.5px] ${
                  aba === x
                    ? "border-erva font-semibold text-erva"
                    : "border-transparent text-suave hover:text-tinta"
                }`}
              >
                {texto}
              </button>
            ))}
            {/* 🔑 **UM botão de baixar, e ele leva a conta MAIS a aba**
                (pedido do dono, 16/09/2026: *"alterar o baixar esta tabela para
                um botão de baixar... este deve baixar os números do CMV, abaixo
                do cabeçalho, e os dados da aba posicionada"*).
                Eram cinco: um no cabeçalho, um por aba como link discreto, e
                mais um dentro da memória — cada um dando um arquivo diferente,
                nenhum com a conta do CMV junto. Quem baixava a curva ABC
                recebia a curva ABC solta, sem o número que ela explica.
                ⚠️ **O relatório é sempre `cmv`; o que muda é o filtro `aba`.**
                Um relatório por aba seria a mesma conta escrita sete vezes, e
                bastaria corrigir uma para as outras mentirem.
                ⚠️ **A aba vai com o EIXO junto** quando é a quebra: "quebra" sem
                dizer por quê não identifica quadro nenhum, e o arquivo sairia
                num eixo que a pessoa não escolheu.
                ⚠️ Botão de verdade, não `link-acao`: ele TIRA a tela de dentro
                do sistema, e isso não é um link de navegação. */}
            <span className="nao-imprimir ml-auto self-center">
              <BotaoExportar
                relatorio="cmv"
                rotulo="Imprimir"
                iniciais={{ inicio, fim, aba: aba === "quebra" ? `quebra-${eixo}` : aba, lojas }}
              />
            </span>
          </nav>

          {aba === "conta" && !!a.por_loja?.length && (
            <ComparacaoPorLoja linhas={a.por_loja}
                               colunas={[{ chave: "receita", rotulo: "Receita", formato: (x) => reais(Number(x)) },
                                         { chave: "cmv_real", rotulo: "CMV real", formato: (x) => reais(Number(x)) },
                                         { chave: "food_cost_pct", rotulo: "Food cost", formato: (x) => (x == null ? "—" : pct(Number(x))) },
                                         { chave: "fechado", rotulo: "Período", formato: (x) => (x ? "fechado" : "aberto") }]} />
          )}
          {aba === "conta" && (
            <Cartao
              titulo="Como se chega ao CMV"
              descricao="Estoque inicial + compras − estoque final. Cada barra parte de onde a anterior terminou."
            >
              <Cascata
                inicial={a.estoque_inicial}
                compras={a.compras}
                final={a.estoque_final}
                cmv={a.cmv_real}
                receita={a.receita}
              />
            </Cartao>
          )}

          {aba === "conta" && (
          <Cartao
            titulo="O que explica o CMV"
            descricao="A conta aberta, para conferir de onde cada real veio."
            acao={
              a.fechado ? (
                <Etiqueta cor="erva">{rede ? "fechado em todas as lojas" : "período fechado"}</Etiqueta>
              ) : rede ? (
                // 🔑 (09/12/2026) Na rede, fechado só com TODAS; parcial diz quantas. Fechar é por loja, no seletor.
                <Etiqueta cor="alerta">
                  {(a.lojas_fechadas?.length ?? 0) > 0
                    ? `fechado em ${a.lojas_fechadas?.length} de ${a.lojas?.length ?? 0} lojas`
                    : "período aberto"}
                </Etiqueta>
              ) : lojas ? (
                // ⚠️ Outra loja: o "Fechar" fecharia a loja do SELETOR (a API fecha sempre nela), não a que está na tela.
                <Etiqueta cor="neutro">período aberto</Etiqueta>
              ) : pode("cmv.fechamento") ? (
                <button
                  className="btn btn-secundario"
                  onClick={() => {
                    setDistorcem(0);
                    setConfirmando({ tipo: "fechar" });
                  }}
                  aria-busy={ocupado} disabled={ocupado}
                >
                  Fechar {a.rotulo ? `— ${a.rotulo}` : "o período"}
                </button>
              ) : undefined
            }
          >
            <div className="grid-rolante">
              <table className="tabela">
                <tbody>
                  {[
                    ["Estoque inicial", a.estoque_inicial, "o que havia no começo"],
                    ["+ Compras", a.compras, "entradas por nota e manuais"],
                    ["− Estoque final", -a.estoque_final, "o que sobrou no fim"],
                    ["= CMV real", a.cmv_real, "o que de fato saiu", true],
                    ["Perdas", a.perdas, "quebra, validade, cortesia — dentro do CMV real"],
                    ["Consumo interno", a.consumo_interno, "equipe e degustação"],
                    // 🔑 As partes do consumo interno pelo motivo do documento (134,
                    // pedido do dono): prêmio, brinde, outros. Só com mais de uma —
                    // uma parte só repetiria a linha de cima.
                    ...((a.consumo_por_motivo ?? []).length > 1
                      ? (a.consumo_por_motivo ?? []).map(
                          (m) => [`  · ${m.rotulo}`, m.valor, "dentro do consumo interno"] as [
                            string,
                            number,
                            string,
                          ],
                        )
                      : []),
                    ["Ajustes de inventário", a.ajustes, "diferença apurada na contagem"],
                    // ⚠️ **Duas naturezas de linha de grupo.** A que está
                    // DENTRO explica o CMV real, como Perdas: o custo já está
                    // no total, e a linha diz quanto do total é aquilo. A que
                    // está FORA mostra um valor que NÃO está no total — foi
                    // tirado do estoque inicial, das compras e do final. Sem a
                    // frase dizendo qual é qual, a conta parece não fechar.
                    ...(a.grupos ?? []).map((g) => [
                      g.nome,
                      g.cmv,
                      `${g.tipos.map(nomeTipo).join(" e ")} — ${
                        g.considerar_no_cmv ? "dentro do CMV real" : "FORA do CMV real"
                      }`,
                    ] as [string, number, string]),
                  ].map(([rotulo, valor, ajuda, forte]) => (
                    <tr key={String(rotulo)}>
                      <td className={forte ? "font-bold" : ""}>{rotulo}</td>
                      <td className="text-[13px] text-suave">{ajuda}</td>
                      <td className={`num ${forte ? "font-bold" : ""}`}>
                        {reais(Number(valor))}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="mt-3 text-[13px] text-suave">
              {plural(a.vendas, "venda", "vendas")} no período
              {a.itens_sem_custo > 0 && ` · ${plural(a.itens_sem_custo, "item vendido", "itens vendidos")} sem custo conhecido`}
            </p>
          </Cartao>
          )}

          {aba === "quebra" && (
            <Quebra
              inicio={inicio}
              fim={fim}
              eixo={eixo}
              lojas={lojas}
              cmvDoPeriodo={a.cmv_real}
            />
          )}

          {rede && ["movimentacao", "precos", "memoria", "abc", "margem"].includes(aba) && (
            <Cartao titulo="Esta aba é de uma loja só">
              <Vazio>
                Na rede, só a conta e a quebra somam as lojas. Para ver esta aba, escolha uma loja acima.
              </Vazio>
            </Cartao>
          )}

          {!rede && aba === "movimentacao" && <Movimentacao inicio={inicio} fim={fim} lojas={lojas} />}

          {!rede && aba === "precos" && <RelatoriosDono inicio={inicio} fim={fim} lojas={lojas} />}

          {!rede && aba === "memoria" && <MemoriaDeCalculo inicio={inicio} fim={fim} lojas={lojas} />}

          {!rede && aba === "abc" && (
            <Cartao
              titulo="Onde o dinheiro foi parar"
              descricao={`Classe A = os 80% do valor consumido. É neles que negociar preço muda ${a?.termos?.o ?? "o período"}.`}
            >
              {!abc ? (
                <Carregando />
              ) : !abc.length ? (
                <Vazio>Nenhum consumo no período.</Vazio>
              ) : (
                <div className="grid-rolante">
                  <table className="tabela">
                    <thead>
                      <tr>
                        <th>Insumo</th>
                        <th className="num">Consumo</th>
                        <th className="num">Valor</th>
                        <th className="num">Participação</th>
                        <th className="num">Acumulado</th>
                        <th>Classe</th>
                      </tr>
                    </thead>
                    <tbody>
                      {abc.map((l) => (
                        <tr key={l.id_produto}>
                          <td>
                            <LinkProduto id={l.id_produto} className="font-semibold">{l.produto}</LinkProduto>
                            <span className="mono hidden ml-2 text-[12px] text-suave lg:inline">{l.codigo}</span>
                          </td>
                          <td className="num text-suave">
                            {qtd(l.quantidade)}
                          </td>
                          <td className="num font-semibold">{reais(l.valor)}</td>
                          <td className="num">{pct(l.participacao_pct)}</td>
                          <td className="num text-suave">{pct(l.acumulada_pct)}</td>
                          <td>
                            <Etiqueta cor={l.classe === "A" ? "erva" : l.classe === "B" ? "alerta" : "neutro"}>
                              {l.classe}
                            </Etiqueta>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Cartao>
          )}

          {!rede && aba === "margem" && (
            <Cartao
              titulo="O que cada prato deixa"
              descricao="Receita menos o custo da ficha. É a base da engenharia de cardápio."
            >
              {!margem ? (
                <Carregando />
              ) : !margem.length ? (
                <Vazio>Nenhuma venda no período.</Vazio>
              ) : (
                <div className="grid-rolante">
                  <table className="tabela">
                    <thead>
                      <tr>
                        <th>Prato</th>
                        <th className="num">Vendidos</th>
                        <th className="num">Receita</th>
                        <th className="num">Custo</th>
                        <th className="num">Margem</th>
                        <th className="num">Food cost</th>
                      </tr>
                    </thead>
                    <tbody>
                      {margem.map((l, i) => (
                        <tr key={l.id_produto ?? `sem-${i}`}>
                          <td>
                            <LinkProduto id={l.id_produto} className="font-semibold">{l.produto}</LinkProduto>
                            {l.sem_custo && (
                              <span className="ml-2">
                                <Etiqueta cor="alerta">sem custo</Etiqueta>
                              </span>
                            )}
                          </td>
                          <td className="num text-suave">
                            {qtd(l.quantidade)}
                          </td>
                          <td className="num">{reais(l.receita)}</td>
                          <td className="num">{reais(l.custo)}</td>
                          <td className="num font-semibold">{reais(l.margem)}</td>
                          <td
                            className={`num ${
                              (l.food_cost_pct ?? 0) > 40 ? "text-erro" : "text-suave"
                            }`}
                          >
                            {pct(l.food_cost_pct)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Cartao>
          )}

          <Cartao
            titulo={lojas ? "Fechamentos da loja do seletor" : "Fechamentos"}
            descricao={(lojas
              // ⚠️ (09/12/2026) Fechar e reabrir são da loja do SELETOR; com outra loja ou a rede na tela, dizer isso.
              ? "Estes são os fechamentos da loja escolhida no seletor do topo, não da que está acima. "
              : "")
              + "Fechar congela o período: depois disso, lançar com data de trás exige permissão. Os reabertos aparecem apagados — o número deles ainda pode mudar."}
          >
            {!fechamentos.length ? (
              <Vazio>Nenhum período fechado ainda.</Vazio>
            ) : (
              <div className="grid-rolante">
                <table className="tabela">
                  <thead>
                    <tr>
                      <th>Período</th>
                      <th className="num">CMV real</th>
                      <th className="num">Teórico</th>
                      <th className="num">Variância</th>
                      <th className="num">Food cost</th>
                      <th>Situação</th>
                      <th></th>
                    </tr>
                  </thead>
                  <tbody>
                    {fechamentos.map((f) => (
                      // ⚠️ Reaberto vem apagado: o quadro se chamava "Períodos fechados" e, na
                      // base de teste, toda linha dizia "reaberto" (auditoria de 29/10/2026).
                      <tr key={f.id} className={f.status === "FECHADO" ? undefined : "opacity-60"}>
                        {/* ⚠️ O nome do período vem do servidor. Ele é o único
                            que sabe se "01/08" é o mês de agosto ou a semana que
                            começou nele — a coluna `ciclo` é quem responde, e
                            remontar a frase aqui daria duas versões da mesma
                            verdade. */}
                        <td>{f.rotulo ?? `${f.inicio} a ${f.fim}`}</td>
                        <td className="num">{reais(f.cmv_real)}</td>
                        <td className="num">{reais(f.cmv_teorico)}</td>
                        <td className={`num ${f.variancia > 0 ? "text-erro" : "text-erva"}`}>
                          {reais(f.variancia)}
                        </td>
                        <td className="num">{f.cmv_real < 0 ? "—" : pct(f.food_cost_pct)}</td>
                        <td>
                          <Etiqueta cor={f.status === "FECHADO" ? "erva" : "alerta"}>
                            {f.status.toLowerCase()}
                          </Etiqueta>
                        </td>
                        <td className="text-right">
                          {f.status === "FECHADO" && pode("cmv.reabrir") && (
                            <button
                              className="link-acao link-acao-erro"
                              onClick={() =>
                                setConfirmando({ tipo: "reabrir", id: f.id,
                                                 competencia: f.rotulo ?? f.competencia })
                              }
                            >
                              reabrir
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Cartao>
        </>
      )}

      {confirmando?.tipo === "fechar" && (
        <Confirmacao
          titulo="Fechar o período"
          rotuloConfirmar={distorcem > 0 ? "Fechar assim mesmo" : "Fechar"}
          ocupado={ocupado}
          aoCancelar={() => setConfirmando(null)}
          aoConfirmar={() => {
            setConfirmando(null);
            void fechar();
          }}
        >
          <p>
            Fechar a apuração de <b>{a?.rotulo ?? `${inicio} a ${fim}`}</b> e congelar os
            números?
          </p>
          <p className="mt-3 text-[13.5px] text-suave">
            A movimentação por produto é congelada junto, e movimento com data dentro do
            período passa a ser recusado — só quem tem a permissão de lançamento retroativo
            passa.
          </p>
          {/* 🔑 O que ainda distorce o período, ANTES do botão. Avisa e não
              impede: quem fecha decide, mas decide vendo. */}
          <ConferenciaDoFechamentoLista competencia={inicio} aoSaber={setDistorcem} />
        </Confirmacao>
      )}

      {confirmando?.tipo === "reabrir" && (
        <Confirmacao
          titulo="Reabrir o período"
          rotuloConfirmar="Reabrir"
          perigo
          ocupado={ocupado}
          aoCancelar={() => setConfirmando(null)}
          aoConfirmar={() => {
            const alvo = confirmando;
            setConfirmando(null);
            void reabrir(alvo.id);
          }}
        >
          <p>
            Reabrir o período de <b>{confirmando.competencia}</b>?
          </p>
          <p className="mt-3 text-[13.5px] text-suave">
            O período volta a aceitar lançamento retroativo — e o número que já foi levado ao
            dono pode mudar. Fechar de novo recalcula tudo.
          </p>
        </Confirmacao>
      )}
    </div>
  );
}
