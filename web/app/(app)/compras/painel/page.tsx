"use client";

import { useEffect, useState } from "react";

import AtalhosDeData, { hojeIso, janelas } from "@/components/atalhos-de-data";
import CabecalhoTela from "@/components/cabecalho-tela";
import { Aviso, Carregando, Cartao, Vazio } from "@/components/ui";
import {
  pedirPainelCompras,
  type Agrupar, type LinhaGrupo, type LinhaProduto, type Ordem, type PainelCompras, type Sentido,
} from "@/lib/compras-painel";
import { useEstadoNaUrl } from "@/lib/estado-na-url";
import { inteiro, pct, plural, reais } from "@/lib/numeros";

import { dataBr } from "../tipos";
import { TabelaGrupos, TabelaProdutos, Var } from "./tabelas";

/**
 * Painel de compras (10/12/2026, pedido do dono) — começa pelas variações de preço de compra.
 *
 * 🔑 Período pelo padrão da casa (atalhos + duas datas), começando no mês corrente; "Todos" = desde sempre.
 * 🔑 Por produto, fornecedor ou categoria; clicar num fornecedor/categoria abre os produtos dele.
 * 🔑 Tudo na URL (`useEstadoNaUrl`): o painel filtrado vira link.
 */

const AGRUPAR: { valor: Agrupar; nome: string }[] = [
  { valor: "produto", nome: "Por produto" },
  { valor: "fornecedor", nome: "Por fornecedor" },
  { valor: "categoria", nome: "Por categoria" },
];
const ORDENS: { valor: Ordem; nome: string }[] = [
  { valor: "impacto", nome: "Maior impacto em reais" },
  { valor: "alta", nome: "O que mais subiu (R$)" },
  { valor: "queda", nome: "O que mais caiu (R$)" },
  { valor: "variacao", nome: "Maior variação (%)" },
  { valor: "valor", nome: "Mais comprado (R$)" },
  { valor: "nome", nome: "Nome" },
];
const TODOS_INICIO = "2000-01-01";

function Numero({ rotulo, valor, sub, id }: { rotulo: string; valor: React.ReactNode; sub?: React.ReactNode; id: string }) {
  return (
    <div className="min-w-0" data-numero-painel={id}>
      <p className="rotulo">{rotulo}</p>
      <p className="mono mt-1 text-[22px] font-bold leading-none">{valor}</p>
      {sub && <p className="mt-1 text-[12.5px] leading-snug text-suave">{sub}</p>}
    </div>
  );
}

export default function PainelDeCompras() {
  const mes = janelas().mes;
  const [deUrl, setDe] = useEstadoNaUrl<string>("de", "", { atraso: 0 });
  const [ateUrl, setAte] = useEstadoNaUrl<string>("ate", "", { atraso: 0 });
  const [agrupar, setAgrupar] = useEstadoNaUrl<string>("por", "produto");
  const [categoria, setCategoria] = useEstadoNaUrl<string>("categoria", "");
  const [fornecedor, setFornecedor] = useEstadoNaUrl<string>("fornecedor", "");
  const [busca, setBusca] = useEstadoNaUrl<string>("busca", "");
  const [sentido, setSentido] = useEstadoNaUrl<string>("sentido", "todos");
  const [ordem, setOrdem] = useEstadoNaUrl<string>("ordem", "impacto");

  // Sem data na URL, o mês corrente (o padrão da tela).
  const de = deUrl || mes[0];
  const ate = ateUrl || mes[1];
  const todos = de === TODOS_INICIO;
  const por = (AGRUPAR.some((a) => a.valor === agrupar) ? agrupar : "produto") as Agrupar;

  const [p, setP] = useState<PainelCompras | null>(null);
  const [erro, setErro] = useState("");
  const [carregando, setCarregando] = useState(true);

  useEffect(() => {
    let vivo = true;
    setCarregando(true);
    setErro("");
    const t = setTimeout(() => {
      pedirPainelCompras({
        inicio: todos ? undefined : de, fim: ate || undefined, agrupar: por,
        categoria: categoria || undefined, fornecedor: fornecedor || undefined, busca: busca || undefined,
        sentido: sentido as Sentido, ordem: ordem as Ordem,
      })
        .then((r) => vivo && setP(r))
        .catch((e) => vivo && setErro(e instanceof Error ? e.message : "Falha ao carregar o painel"))
        .finally(() => vivo && setCarregando(false));
    }, busca ? 300 : 0);
    return () => { vivo = false; clearTimeout(t); };
  }, [de, ate, todos, por, categoria, fornecedor, busca, sentido, ordem]);

  function abrirGrupo(l: LinhaGrupo) {
    if (por === "fornecedor") setFornecedor(l.chave);
    else setCategoria(l.chave);
    setAgrupar("produto");
  }

  const t = p?.totais;
  const nomeForn = p?.fornecedores.find((f) => f.chave === fornecedor)?.nome;
  const nomeCat = p?.categorias.find((c) => String(c.id) === categoria)?.nome;
  const filtrado = !!(categoria || fornecedor || busca.trim());

  return (
    <div className="space-y-4">
      <CabecalhoTela
        caminho="Compras"
        titulo="Painel de compras"
        explica={
          <>
            Como os preços de compra mudaram no período, pelo <b>custo de aquisição</b> das notas lançadas (frete
            rateado e desconto abatido, na unidade de estoque). <b>Antes</b> é a última compra anterior ao período —
            ou a primeira dentro dele, quando não há anterior — e <b>Último</b> é a compra mais recente do período.{" "}
            <b>Impacto</b> é quanto a variação pesou no que se comprou: (último − antes) × quantidade. Por fornecedor,
            cada produto é comparado com o preço daquele mesmo fornecedor.
          </>
        }
      />

      <Cartao>
        <div className="flex flex-col gap-3" id="painel-compras-filtros">
          <div className="flex flex-wrap items-center gap-2 text-[13.5px]">
            <AtalhosDeData prefixo="painel-compras-data" idDe="painel-compras-de" de={de} ate={todos ? "" : ate}
                           todos={[TODOS_INICIO, ""]}
                           aoMudar={(d, a) => { setDe(d); setAte(a); }} />
            <span className="text-suave">de</span>
            <input type="date" className="campo py-1" style={{ width: "auto" }} id="painel-compras-de" aria-label="de"
                   value={todos ? "" : de} max={ate || undefined}
                   onChange={(e) => setDe(e.target.value || TODOS_INICIO)} />
            <span className="text-suave">até</span>
            <input type="date" className="campo py-1" style={{ width: "auto" }} id="painel-compras-ate" aria-label="até"
                   value={todos && !ateUrl ? "" : ate} min={todos ? undefined : de}
                   onChange={(e) => setAte(e.target.value || hojeIso())} />
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <div className="flex overflow-hidden rounded-lg border border-linha" role="group" aria-label="ver por">
              {AGRUPAR.map((a) => (
                <button key={a.valor} type="button" data-agrupar={a.valor} aria-pressed={por === a.valor}
                        className={`px-3 py-1.5 text-[13.5px] ${por === a.valor ? "bg-erva font-bold text-white" : "hover:bg-linha/40"}`}
                        onClick={() => setAgrupar(a.valor)}>
                  {a.nome}
                </button>
              ))}
            </div>
            <select className="campo py-1.5" style={{ width: "auto" }} id="painel-compras-categoria" aria-label="categoria"
                    value={categoria} onChange={(e) => setCategoria(e.target.value)}>
              <option value="">Categoria: todas</option>
              {p?.categorias.map((c) => <option key={c.id} value={String(c.id)}>{c.nome}</option>)}
            </select>
            <select className="campo py-1.5" style={{ width: "auto", maxWidth: "16rem" }} id="painel-compras-fornecedor"
                    aria-label="fornecedor" value={fornecedor} onChange={(e) => setFornecedor(e.target.value)}>
              <option value="">Fornecedor: todos</option>
              {p?.fornecedores.map((f) => <option key={f.chave} value={f.chave}>{f.nome}</option>)}
            </select>
            <input className="campo py-1.5" style={{ width: "14rem" }} id="painel-compras-busca" placeholder="Produto ou código…"
                   value={busca} onChange={(e) => setBusca(e.target.value)} />
            <select className="campo py-1.5" style={{ width: "auto" }} id="painel-compras-sentido" aria-label="sentido"
                    value={sentido} onChange={(e) => setSentido(e.target.value)}>
              <option value="todos">Subiram e caíram</option>
              <option value="subiram">Só os que subiram</option>
              <option value="cairam">Só os que caíram</option>
            </select>
            <select className="campo py-1.5" style={{ width: "auto" }} id="painel-compras-ordem" aria-label="ordem"
                    value={ordem} onChange={(e) => setOrdem(e.target.value)}>
              {ORDENS.map((o) => <option key={o.valor} value={o.valor}>{o.nome}</option>)}
            </select>
            {filtrado && (
              <button type="button" className="link-acao text-[13.5px]" id="painel-compras-limpar"
                      onClick={() => { setCategoria(""); setFornecedor(""); setBusca(""); }}>
                limpar filtros
              </button>
            )}
          </div>
        </div>
      </Cartao>

      {erro && <Aviso tipo="erro">{erro}</Aviso>}

      {t && (
        <Cartao>
          <div className={`grid grid-cols-2 gap-4 sm:grid-cols-[repeat(auto-fit,minmax(11rem,1fr))] ${carregando ? "opacity-60" : ""}`}
               id="painel-compras-resumo">
            <Numero id="comprado" rotulo="Comprado" valor={reais(t.valor)}
                    sub={`${plural(t.notas, "nota", "notas")} · ${plural(t.produtos, "produto", "produtos")}`} />
            <Numero id="subiram" rotulo="Subiram" valor={<span className={t.subiram ? "text-erro" : ""}>{inteiro(t.subiram)}</span>}
                    sub={t.impacto_alta ? `+${reais(t.impacto_alta)} no que se comprou` : "nenhum"} />
            <Numero id="cairam" rotulo="Caíram" valor={<span className={t.cairam ? "text-erva" : ""}>{inteiro(t.cairam)}</span>}
                    sub={t.impacto_queda ? `${reais(t.impacto_queda)} no que se comprou` : "nenhum"} />
            <Numero id="impacto" rotulo="Impacto líquido"
                    valor={<span className={t.impacto > 0 ? "text-erro" : t.impacto < 0 ? "text-erva" : ""}>
                      {t.impacto > 0 ? "+" : ""}{reais(t.impacto)}</span>}
                    sub={<>variação média <Var v={t.variacao_pct} /></>} />
            <Numero id="comparaveis" rotulo="Com base para comparar" valor={inteiro(t.comparaveis)}
                    sub={t.produtos - t.comparaveis > 0
                      ? `${plural(t.produtos - t.comparaveis, "produto comprado uma vez só", "produtos comprados uma vez só")}, sem anterior`
                      : "todos os produtos"} />
          </div>
          <p className="mt-3 border-t border-dashed border-linha pt-2.5 text-[12.5px] text-suave">
            {p.todas_as_datas ? "Todas as datas" : `De ${dataBr(p.inicio)} a ${dataBr(p.fim)}`}
            {nomeCat && <> · categoria {nomeCat}</>}
            {nomeForn && <> · fornecedor {nomeForn}</>}
            {busca.trim() && <> · “{busca.trim()}”</>}
            {t.variacao_pct !== null && <> · média ponderada pelo volume: {pct(t.variacao_pct)}</>}
          </p>
        </Cartao>
      )}

      <Cartao titulo="Variações de preço de compra"
              descricao={p && p.total_linhas > p.linhas.length
                ? `Mostrando ${p.linhas.length} de ${p.total_linhas}. Use os filtros para chegar ao resto.`
                : por === "produto" ? "Clique num produto para ver cada compra." : "Clique numa linha para ver os produtos dela."}>
        {!p && carregando ? (
          <Carregando />
        ) : !p || !p.linhas.length ? (
          <Vazio>{filtrado || sentido !== "todos" ? "Nada encontrado com esse filtro." : "Nenhuma nota lançada no período."}</Vazio>
        ) : p.agrupar === "produto" ? (
          <TabelaProdutos linhas={p.linhas as LinhaProduto[]} inicio={p.todas_as_datas ? "" : p.inicio} fim={p.fim}
                          fornecedor={fornecedor || undefined} />
        ) : (
          <TabelaGrupos linhas={p.linhas as LinhaGrupo[]} agrupar={p.agrupar} aoAbrir={abrirGrupo} />
        )}
      </Cartao>
    </div>
  );
}
