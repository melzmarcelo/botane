"use client";

import { useEffect, useState } from "react";

import CabecalhoTela from "@/components/cabecalho-tela";
import EscolhaDeLojas from "@/components/escolha-de-lojas";
import BotaoExportar from "@/components/exportar";
import { Aviso, Carregando, Cartao, Vazio } from "@/components/ui";
import { pedirComparacao, type Comparacao, type CompararCom, type QualProduto } from "@/lib/analise-produtos";
import { useEstadoNaUrl } from "@/lib/estado-na-url";
import { pedirCategorias, pedirSetores, type Opcao } from "@/lib/vendas-painel";

import { andar, janela, local, nomeDoRecorte, type Modo } from "../painel/periodo";
import { ClassesAbc, ResumoComparado, TabelaComparada } from "./comparar";
import EvolucaoDoProduto from "./evolucao";
import GradeDeProdutos from "./grade";

type ModoA = "mes" | "semana" | "ano" | "periodo";
const MODOS: { valor: ModoA; nome: string }[] = [
  { valor: "semana", nome: "Semana" }, { valor: "mes", nome: "Mês" }, { valor: "ano", nome: "Ano" },
  { valor: "periodo", nome: "Período" },
];
const ABAS = [
  { valor: "comparar", nome: "Comparar períodos" }, { valor: "grade", nome: "Mês a mês / semana a semana" },
  { valor: "abc", nome: "Curva ABC" },
] as const;
const COMPARAR: { valor: CompararCom; nome: string }[] = [
  { valor: "anterior", nome: "o período anterior" }, { valor: "ano", nome: "o mesmo período do ano passado" },
  { valor: "livre", nome: "outro período…" },
];

function janelaA(modo: ModoA, ancora: string, de?: string, ate?: string): [string, string] {
  if (modo === "ano") {
    const a = local(ancora).getFullYear();
    return [`${a}-01-01`, `${a}-12-31`];
  }
  return janela(modo as Modo, ancora, de, ate);
}
function andarA(modo: ModoA, de: string, ate: string, sentido: 1 | -1): [string, string] {
  if (modo === "ano") {
    const a = local(de).getFullYear() + sentido;
    return [`${a}-01-01`, `${a}-12-31`];
  }
  return andar(modo as Modo, de, ate, sentido);
}

/**
 * Vendas ▸ Análise por produto (1.4.02, 16/12/2026, pedido do dono): *"uma análise gerencial da venda completa,
 * produto a produto"* — quanto cada um representa, e como andou entre períodos do ano, meses e semanas.
 *
 * 🔑 Quatro partes: comparar dois períodos produto a produto; a grade produto × meses/semanas; a curva ABC (com os
 * novos e os que pararam); e a evolução de um produto, clicando no nome. Tudo na URL, como o Painel.
 * ⚠️ Por produto, o faturado é o BRUTO dos itens (o desconto é do cupom inteiro) — a regra do Painel.
 */
export default function AnaliseDeProdutos() {
  const [aba, setAba] = useEstadoNaUrl<string>("aba", "comparar");
  const [modo, setModo] = useEstadoNaUrl<string>("modo", "mes");
  const [de, setDe] = useEstadoNaUrl<string>("de", "", { atraso: 0 });
  const [ate, setAte] = useEstadoNaUrl<string>("ate", "", { atraso: 0 });
  const [comparar, setComparar] = useEstadoNaUrl<string>("comparar", "anterior");
  const [bDe, setBDe] = useEstadoNaUrl<string>("bde", "", { atraso: 0 });
  const [bAte, setBAte] = useEstadoNaUrl<string>("bate", "", { atraso: 0 });
  const [cat, setCat] = useEstadoNaUrl<string>("categoria", "");
  const [setor, setSetor] = useEstadoNaUrl<string>("setor", "");
  const [lojas, setLojas] = useEstadoNaUrl<string>("lojas", "", { atraso: 0 });
  const [classe, setClasse] = useState("");
  const [categorias, setCategorias] = useState<Opcao[]>([]);
  const [setores, setSetores] = useState<Opcao[]>([]);
  const [c, setC] = useState<Comparacao | null>(null);
  const [erro, setErro] = useState("");
  const [carregando, setCarregando] = useState(true);
  const [aberto, setAberto] = useState<QualProduto | null>(null);

  const m = (MODOS.some((x) => x.valor === modo) ? modo : "mes") as ModoA;
  const comp = (COMPARAR.some((x) => x.valor === comparar) ? comparar : "anterior") as CompararCom;
  const livreIncompleto = comp === "livre" && !(bDe && bAte);

  useEffect(() => {
    pedirCategorias().then(setCategorias).catch(() => setCategorias([]));
    pedirSetores().then(setSetores).catch(() => setSetores([]));
  }, []);

  useEffect(() => {
    if (livreIncompleto) return;
    let vivo = true;
    setCarregando(true);
    pedirComparacao({ inicio: de || undefined, fim: ate || undefined, comparar: comp, bInicio: bDe, bFim: bAte,
                      categoria: cat, setor, lojas })
      .then((r) => { if (vivo) { setC(r); setErro(""); } })
      .catch((e) => vivo && setErro(e instanceof Error ? e.message : "Falha ao carregar a análise"))
      .finally(() => vivo && setCarregando(false));
    return () => { vivo = false; };
  }, [de, ate, comp, bDe, bAte, cat, setor, lojas, livreIncompleto]);

  // O recorte em vigor: o da URL, ou o que o servidor escolheu (o mês da última venda).
  const inicio = de || c?.a.inicio || "";
  const fim = ate || c?.a.fim || "";
  const ir = ([a, b]: [string, string]) => { setDe(a); setAte(b); };
  function trocarModo(novo: ModoA) {
    setModo(novo);
    if (inicio) ir(janelaA(novo, novo === "periodo" ? inicio : fim, inicio, fim));
  }
  const titulo = !inicio ? "" : m === "ano" ? String(local(inicio).getFullYear())
    : nomeDoRecorte(m === "periodo" ? "periodo" : (m as Modo), inicio, fim);

  return (
    <div className="space-y-4">
      <CabecalhoTela
        caminho="Vendas"
        titulo={<>Análise por produto {titulo && <span className="font-normal text-suave">· {titulo}</span>}</>}
        explica={<>
          A venda de cada produto: quanto vendeu, quanto representa do faturado e como andou contra outro período — o
          anterior, o mesmo do ano passado ou um que você escolher. A grade mostra os produtos mês a mês (ou semana a
          semana), a curva ABC separa os que fazem 80% do faturado, e clicar num produto abre a evolução dele no ano.
          Faturado dos itens, sem o desconto do cupom; cupom cancelado e consumo interno ficam fora.
        </>}
        acoes={inicio && (
          <BotaoExportar relatorio="vendas-produtos"
                         iniciais={{ inicio, fim, comparar_com: comp === "livre" ? "anterior" : comp, lojas,
                                     ...(cat ? { categorias: [Number(cat)] } : {}),
                                     ...(setor ? { setores: [Number(setor)] } : {}) }} />
        )}
      />

      <EscolhaDeLojas valor={lojas} aoMudar={setLojas} />
      <Cartao>
        <div className="flex flex-wrap items-center gap-3 text-[13.5px]" id="analise-filtros">
          <div className="flex overflow-hidden rounded-lg border border-linha" role="group" aria-label="recorte">
            {MODOS.map((x) => (
              <button key={x.valor} type="button" data-modo={x.valor}
                      className={`px-3 py-1.5 ${m === x.valor ? "bg-erva font-bold text-white" : "hover:bg-linha/40"}`}
                      onClick={() => trocarModo(x.valor)}>{x.nome}</button>
            ))}
          </div>
          {m === "periodo" && (
            <div className="flex items-center gap-2">
              <input type="date" className="campo py-1" style={{ width: "auto" }} aria-label="início" id="analise-de"
                     value={inicio} onChange={(e) => e.target.value && setDe(e.target.value)} />
              <span className="text-suave">a</span>
              <input type="date" className="campo py-1" style={{ width: "auto" }} aria-label="fim" id="analise-ate"
                     value={fim} onChange={(e) => e.target.value && setAte(e.target.value)} />
            </div>
          )}
          <div className="flex items-center gap-1">
            <button type="button" className="link-acao seta-data" aria-label="recorte anterior" disabled={!inicio || carregando}
                    onClick={() => ir(andarA(m, inicio, fim, -1))}>‹</button>
            <button type="button" className="link-acao seta-data" aria-label="próximo recorte" disabled={!inicio || carregando}
                    onClick={() => ir(andarA(m, inicio, fim, 1))}>›</button>
          </div>
          {aba !== "grade" && (
            <label className="flex items-center gap-2">
              <span className="text-suave">contra</span>
              <select className="campo py-1" style={{ width: "auto" }} id="analise-comparar" value={comp}
                      onChange={(e) => setComparar(e.target.value)}>
                {COMPARAR.map((x) => <option key={x.valor} value={x.valor}>{x.nome}</option>)}
              </select>
            </label>
          )}
          {aba !== "grade" && comp === "livre" && (
            <div className="flex items-center gap-2">
              <input type="date" className="campo py-1" style={{ width: "auto" }} aria-label="início da comparação" id="analise-bde"
                     value={bDe} onChange={(e) => setBDe(e.target.value)} />
              <span className="text-suave">a</span>
              <input type="date" className="campo py-1" style={{ width: "auto" }} aria-label="fim da comparação" id="analise-bate"
                     value={bAte} onChange={(e) => setBAte(e.target.value)} />
            </div>
          )}
          <select className="campo py-1" style={{ width: "auto", maxWidth: "16rem" }} aria-label="categoria" id="analise-categoria"
                  value={cat} onChange={(e) => setCat(e.target.value)}>
            <option value="">todas as categorias</option>
            {categorias.map((x) => <option key={x.id} value={x.id}>{x.caminho ?? x.nome}</option>)}
          </select>
          <select className="campo py-1" style={{ width: "auto", maxWidth: "16rem" }} aria-label="setor" id="analise-setor"
                  value={setor} onChange={(e) => setSetor(e.target.value)}>
            <option value="">todos os setores</option>
            {setores.map((x) => <option key={x.id} value={x.id}>{x.nome}</option>)}
          </select>
        </div>
      </Cartao>

      <div className="flex flex-wrap gap-2" role="tablist" aria-label="partes da análise">
        {ABAS.map((x) => (
          <button key={x.valor} type="button" role="tab" data-aba={x.valor} aria-selected={aba === x.valor}
                  className={`btn ${aba === x.valor ? "btn-primario" : "btn-secundario"}`}
                  onClick={() => setAba(x.valor)}>{x.nome}</button>
        ))}
      </div>

      {aba === "grade" ? (
        <GradeDeProdutos fim={fim || undefined} categoria={cat} setor={setor} lojas={lojas} aoAbrir={setAberto} />
      ) : livreIncompleto ? (
        <Cartao><Vazio>Escolha as duas datas do período de comparação.</Vazio></Cartao>
      ) : (
        <>
          {erro && <Aviso tipo="erro">{erro}</Aviso>}
          {!c && carregando && <Carregando />}
          {c && (
            <div className={`space-y-4 ${carregando ? "opacity-60" : ""}`} aria-busy={carregando}>
              {!c.produtos.length ? <Cartao><Vazio>Nenhuma venda importada nos dois períodos.</Vazio></Cartao> : (
                <>
                  <ResumoComparado c={c} />
                  {aba === "abc" && <ClassesAbc c={c} classe={classe} aoEscolher={setClasse} />}
                  <TabelaComparada c={c} classe={aba === "abc" ? classe : ""} aoAbrir={setAberto} />
                </>
              )}
            </div>
          )}
        </>
      )}

      {aberto && <EvolucaoDoProduto produto={aberto} fim={fim || undefined} lojas={lojas} aoFechar={() => setAberto(null)} />}
    </div>
  );
}
