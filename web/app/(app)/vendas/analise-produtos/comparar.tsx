"use client";

import { useMemo, useState } from "react";

import { Cartao, Etiqueta, Vazio } from "@/components/ui";
import type { Comparacao, LinhaComparada, QualProduto, Situacao } from "@/lib/analise-produtos";
import { inteiro, pct, qtd, reais } from "@/lib/numeros";
import { semAcento } from "@/lib/texto";

import { dataBr } from "../painel/periodo";

const variacao = (v: number | null) => (v === null ? "—" : `${v > 0 ? "+" : ""}${pct(v)}`);
const corVar = (v: number | null) => (v === null ? "" : v > 0 ? "text-erva" : v < 0 ? "text-erro" : "");

const SITUACOES: { valor: "" | Situacao; nome: string }[] = [
  { valor: "", nome: "Todos" }, { valor: "subiu", nome: "Subiram" }, { valor: "caiu", nome: "Caíram" },
  { valor: "novo", nome: "Novos" }, { valor: "parou", nome: "Pararam" },
];
const ORDENS = [
  { valor: "receita", nome: "faturado no período" }, { valor: "quantidade", nome: "quantidade" },
  { valor: "dif", nome: "diferença em R$" }, { valor: "var", nome: "variação %" },
  { valor: "subida", nome: "quem mais subiu no ranking" },
] as const;
type Ordem = (typeof ORDENS)[number]["valor"];

function ordenar(l: LinhaComparada[], o: Ordem) {
  const v = (x: LinhaComparada) =>
    o === "quantidade" ? x.a.quantidade : o === "dif" ? x.dif_receita : o === "var" ? (x.var_receita_pct ?? -Infinity)
      : o === "subida" ? (x.dif_posicao ?? -Infinity) : x.a.receita;
  return [...l].sort((x, y) => v(y) - v(x) || y.a.receita - x.a.receita);
}

/** O cabeçalho: os dois períodos lado a lado. */
export function ResumoComparado({ c }: { c: Comparacao }) {
  const cartao = (rotulo: string, a: string, b: string, v?: number | null) => (
    <div className="rounded-lg border border-linha p-3">
      <div className="rotulo">{rotulo}</div>
      <div className="mono text-[20px] font-semibold">{a}</div>
      <div className="text-[13px] text-suave">antes: <span className="mono">{b}</span>
        {v !== undefined && <> · <span className={`mono ${corVar(v)}`}>{variacao(v)}</span></>}</div>
    </div>
  );
  const varCupons = c.b.cupons ? ((c.a.cupons / c.b.cupons - 1) * 100) : null;
  return (
    <Cartao>
      <p className="mb-3 text-[14px] text-suave">
        <b className="text-tinta">{dataBr(c.a.inicio)} a {dataBr(c.a.fim)}</b> contra {c.b.rotulo}{" "}
        ({dataBr(c.b.inicio)} a {dataBr(c.b.fim)}). Faturado dos itens, sem o desconto do cupom
        {c.recorte ? ", só da categoria/setor escolhido" : ""}.
      </p>
      <div className="grid gap-3 sm:grid-cols-[repeat(auto-fit,minmax(11rem,1fr))]">
        {cartao("Faturado dos itens", reais(c.a.bruta), reais(c.b.bruta), c.var_bruta_pct)}
        {cartao("Cupons", inteiro(c.a.cupons), inteiro(c.b.cupons), varCupons === null ? null : Math.round(varCupons * 10) / 10)}
        {cartao("Produtos vendidos", inteiro(c.a.produtos), inteiro(c.b.produtos))}
        <div className="rounded-lg border border-linha p-3">
          <div className="rotulo">Entraram / saíram</div>
          <div className="mono text-[20px] font-semibold">{inteiro(c.novos)} <span className="text-suave">/</span> {inteiro(c.parados)}</div>
          <div className="text-[13px] text-suave">novos no período / pararam de vender</div>
        </div>
      </div>
    </Cartao>
  );
}

/** As três classes da curva ABC — clicar filtra a tabela. */
export function ClassesAbc({ c, classe, aoEscolher }: {
  c: Comparacao; classe: string; aoEscolher: (v: string) => void;
}) {
  const textos = { A: "fazem os primeiros 80% do faturado", B: "os 15% seguintes", C: "os 5% finais" };
  return (
    <div className="grid gap-3 sm:grid-cols-3" id="analise-classes">
      {c.classes.map((k) => (
        <button key={k.classe} type="button" data-classe={k.classe} aria-pressed={classe === k.classe}
                onClick={() => aoEscolher(classe === k.classe ? "" : k.classe)}
                className={`rounded-lg border p-3 text-left ${classe === k.classe ? "border-erva bg-erva/10" : "border-linha hover:bg-linha/30"}`}>
          <div className="flex items-center justify-between">
            <span className="text-[22px] font-bold">Classe {k.classe}</span>
            <span className="mono text-suave">{pct(k.participacao_pct)}</span>
          </div>
          <div className="mono">{plural2(k.produtos)} · {reais(k.receita)}</div>
          <div className="text-[13px] text-suave">{textos[k.classe]}</div>
        </button>
      ))}
    </div>
  );
}
const plural2 = (n: number) => `${inteiro(n)} ${n === 1 ? "produto" : "produtos"}`;

/** A tabela produto a produto, A × B. */
export function TabelaComparada({ c, classe = "", aoAbrir }: {
  c: Comparacao; classe?: string; aoAbrir: (p: QualProduto) => void;
}) {
  const [situacao, setSituacao] = useState<"" | Situacao>("");
  const [busca, setBusca] = useState("");
  const [ordem, setOrdem] = useState<Ordem>("receita");
  const [mostrar, setMostrar] = useState(50);

  const linhas = useMemo(() => {
    const termo = semAcento(busca.trim());
    return ordenar(c.produtos.filter((p) =>
      (!classe || p.classe === classe) && (!situacao || p.situacao === situacao)
      && (!termo || semAcento(`${p.produto} ${p.codigo ?? ""} ${p.categoria ?? ""}`).includes(termo))), ordem);
  }, [c, classe, situacao, busca, ordem]);

  return (
    <Cartao>
      <div className="mb-3 flex flex-wrap items-center gap-2" id="analise-filtros-tabela">
        <div className="flex flex-wrap gap-1" role="group" aria-label="situação">
          {SITUACOES.map((s) => (
            <button key={s.valor} type="button" data-situacao={s.valor || "todos"} aria-pressed={situacao === s.valor}
                    className={`btn py-1 ${situacao === s.valor ? "btn-primario" : "btn-secundario"}`}
                    onClick={() => { setSituacao(s.valor); setMostrar(50); }}>{s.nome}</button>
          ))}
        </div>
        <input className="campo py-1" style={{ width: "14rem" }} placeholder="buscar produto" aria-label="buscar produto"
               id="analise-busca" value={busca} onChange={(e) => { setBusca(e.target.value); setMostrar(50); }} />
        <label className="flex items-center gap-2 text-[13.5px]">
          <span className="text-suave">ordenar por</span>
          <select className="campo py-1" style={{ width: "auto" }} id="analise-ordem" value={ordem}
                  onChange={(e) => setOrdem(e.target.value as Ordem)}>
            {ORDENS.map((o) => <option key={o.valor} value={o.valor}>{o.nome}</option>)}
          </select>
        </label>
        <span className="ml-auto text-[13px] text-suave">{plural2(linhas.length)}</span>
      </div>
      {!linhas.length ? <Vazio>Nenhum produto neste filtro.</Vazio> : (
        <div className="grid-rolante">
          <table className="tabela text-[13.5px]" id="analise-tabela">
            <thead>
              <tr>
                <th className="w-8 text-right">#</th>
                <th className="text-left">Produto</th>
                <th className="text-center">ABC</th>
                <th className="text-right">Qtd</th>
                <th className="text-right">Qtd antes</th>
                <th className="text-right">Faturado</th>
                <th className="text-right">Faturado antes</th>
                <th className="text-right">Variação</th>
                <th className="text-right">Part.</th>
                <th className="text-right">Part. antes</th>
                <th className="text-right" title="posição no ranking de faturado: agora (e quanto andou)">Ranking</th>
              </tr>
            </thead>
            <tbody>
              {linhas.slice(0, mostrar).map((p) => (
                <tr key={`${p.id_produto ?? ""}-${p.codigo_pdv ?? ""}`}>
                  <td className="mono text-right text-suave">{p.a.posicao ?? "—"}</td>
                  <td>
                    <button type="button" className="link-registro text-left" data-abrir-produto={p.id_produto ?? p.codigo_pdv ?? ""}
                            onClick={() => aoAbrir({ id_produto: p.id_produto, codigo_pdv: p.codigo_pdv, produto: p.produto })}>
                      {p.produto}
                    </button>
                    <div className="text-[12px] text-suave">
                      {[p.codigo, p.categoria].filter(Boolean).join(" · ")}
                      {p.situacao === "novo" && <> · <Etiqueta cor="erva">novo</Etiqueta></>}
                      {p.situacao === "parou" && <> · <Etiqueta cor="alerta">parou</Etiqueta></>}
                    </div>
                  </td>
                  <td className="text-center font-semibold">{p.classe ?? "—"}</td>
                  <td className="mono text-right">{qtd(p.a.quantidade)}</td>
                  <td className="mono text-right text-suave">{qtd(p.b.quantidade)}</td>
                  <td className="mono text-right">{reais(p.a.receita)}</td>
                  <td className="mono text-right text-suave">{reais(p.b.receita)}</td>
                  <td className={`mono text-right ${corVar(p.var_receita_pct)}`}>{variacao(p.var_receita_pct)}</td>
                  <td className="mono text-right">{pct(p.a.participacao_pct, 2)}</td>
                  <td className="mono text-right text-suave">{pct(p.b.participacao_pct, 2)}</td>
                  <td className="mono text-right">
                    {p.a.posicao ? `${p.a.posicao}º` : "—"}
                    {p.dif_posicao ? <span className={p.dif_posicao > 0 ? "text-erva" : "text-erro"}>
                      {" "}{p.dif_posicao > 0 ? "▲" : "▼"}{Math.abs(p.dif_posicao)}</span> : null}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {linhas.length > mostrar && (
        <button type="button" className="btn btn-secundario mt-3" id="analise-mais" onClick={() => setMostrar((n) => n + 100)}>
          Mostrar mais ({inteiro(linhas.length - mostrar)} restantes)
        </button>
      )}
    </Cartao>
  );
}
