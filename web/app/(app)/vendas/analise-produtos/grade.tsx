"use client";

import { useEffect, useState } from "react";

import { Aviso, Carregando, Cartao, Vazio } from "@/components/ui";
import { pedirGrade, type Grade, type QualProduto } from "@/lib/analise-produtos";
import { inteiro, pct, qtd, reais } from "@/lib/numeros";

import { dataBr, rotuloDoPonto, tituloDoPonto } from "../painel/periodo";

const PERIODOS = { mes: [6, 12, 24], semana: [8, 13, 26, 52] } as const;

/**
 * 🔑 Parte 2: produto × os últimos meses (ou semanas) até o fim do recorte. Total, média e tendência por produto.
 * ⚠️ O período em andamento aparece com asterisco e fica FORA da média e da tendência (meio mês contra um mês inteiro
 * diria que tudo caiu).
 */
export default function GradeDeProdutos({ fim, categoria, setor, lojas, aoAbrir }: {
  fim?: string; categoria: string; setor: string; lojas: string; aoAbrir: (p: QualProduto) => void;
}) {
  const [agrupar, setAgrupar] = useState<"mes" | "semana">("mes");
  const [periodos, setPeriodos] = useState(12);
  const [medida, setMedida] = useState<"receita" | "quantidade">("receita");
  const [limite, setLimite] = useState(100);
  const [g, setG] = useState<Grade | null>(null);
  const [erro, setErro] = useState("");
  const [carregando, setCarregando] = useState(true);

  useEffect(() => {
    let vivo = true;
    setCarregando(true);
    pedirGrade({ fim, agrupar, periodos, medida, limite, categoria, setor, lojas })
      .then((r) => { if (vivo) { setG(r); setErro(""); } })
      .catch((e) => vivo && setErro(e instanceof Error ? e.message : "Falha ao carregar a grade"))
      .finally(() => vivo && setCarregando(false));
    return () => { vivo = false; };
  }, [fim, agrupar, periodos, medida, limite, categoria, setor, lojas]);

  const valor = (v: number) => (medida === "receita" ? reais(v) : qtd(v));
  const tendencia = (v: number | null) =>
    v === null ? <span className="text-suave">—</span>
      : <span className={v > 5 ? "text-erva" : v < -5 ? "text-erro" : ""}>{v > 5 ? "▲" : v < -5 ? "▼" : "▬"} {v > 0 ? "+" : ""}{pct(v)}</span>;

  return (
    <Cartao>
      <div className="mb-3 flex flex-wrap items-center gap-3 text-[13.5px]" id="analise-grade-filtros">
        <div className="flex overflow-hidden rounded-lg border border-linha" role="group" aria-label="por">
          {(["mes", "semana"] as const).map((a) => (
            <button key={a} type="button" data-grade-agrupar={a}
                    className={`px-3 py-1.5 ${agrupar === a ? "bg-erva font-bold text-white" : "hover:bg-linha/40"}`}
                    onClick={() => { setAgrupar(a); setPeriodos(a === "mes" ? 12 : 13); }}>
              {a === "mes" ? "Mês a mês" : "Semana a semana"}
            </button>
          ))}
        </div>
        <label className="flex items-center gap-2">
          <span className="text-suave">últimos</span>
          <select className="campo py-1" style={{ width: "auto" }} id="analise-grade-periodos" value={periodos}
                  onChange={(e) => setPeriodos(Number(e.target.value))}>
            {PERIODOS[agrupar].map((n) => <option key={n} value={n}>{n} {agrupar === "mes" ? "meses" : "semanas"}</option>)}
          </select>
        </label>
        <select className="campo py-1" style={{ width: "auto" }} aria-label="medida" id="analise-grade-medida" value={medida}
                onChange={(e) => setMedida(e.target.value as "receita" | "quantidade")}>
          <option value="receita">faturado</option>
          <option value="quantidade">quantidade</option>
        </select>
        <select className="campo py-1" style={{ width: "auto" }} aria-label="quantos produtos" id="analise-grade-limite" value={limite}
                onChange={(e) => setLimite(Number(e.target.value))}>
          <option value={50}>50 produtos</option>
          <option value={100}>100 produtos</option>
          <option value={5000}>todos</option>
        </select>
        {g && <span className="ml-auto text-suave">{inteiro(Math.min(g.produtos.length, g.produtos_total))} de {inteiro(g.produtos_total)} produtos, pelo total</span>}
      </div>
      {erro && <Aviso tipo="erro">{erro}</Aviso>}
      {!g && carregando && <Carregando />}
      {g && (!g.produtos.length ? <Vazio>Nenhuma venda nestes períodos.</Vazio> : (
        <div className={`grid-rolante ${carregando ? "opacity-60" : ""}`}>
          <table className="tabela text-[13px]" id="analise-grade">
            <thead>
              <tr>
                <th className="sticky left-0 z-10 bg-superficie text-left" style={{ minWidth: 220 }}>Produto</th>
                {g.periodos.map((p, k) => (
                  <th key={p.inicio} className="text-right whitespace-nowrap" title={tituloDoPonto(g.agrupar, p.inicio)}>
                    {rotuloDoPonto(g.agrupar, p.inicio)}{g.parcial && k === g.periodos.length - 1 ? "*" : ""}
                  </th>
                ))}
                <th className="text-right">Total</th>
                <th className="text-right" title="média dos períodos completos">Média</th>
                <th className="text-right" title="média dos 3 últimos períodos completos contra a dos 3 anteriores">Tendência</th>
              </tr>
            </thead>
            <tbody>
              {g.produtos.map((p) => (
                <tr key={`${p.id_produto ?? ""}-${p.codigo_pdv ?? ""}`}>
                  <td className="sticky left-0 z-10 bg-superficie">
                    <button type="button" className="link-registro text-left"
                            onClick={() => aoAbrir({ id_produto: p.id_produto, codigo_pdv: p.codigo_pdv, produto: p.produto })}>
                      {p.produto}
                    </button>
                    <div className="text-[11.5px] text-suave">{[p.codigo, p.categoria].filter(Boolean).join(" · ")}</div>
                  </td>
                  {p.valores.map((v, k) => (
                    <td key={k} className={`mono text-right whitespace-nowrap ${v ? "" : "text-suave"}`}>{v ? valor(v) : "—"}</td>
                  ))}
                  <td className="mono text-right font-semibold whitespace-nowrap">{valor(p.total)}</td>
                  <td className="mono text-right whitespace-nowrap">{valor(p.media)}</td>
                  <td className="mono text-right whitespace-nowrap">{tendencia(p.tendencia_pct)}</td>
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr className="font-semibold">
                <td className="sticky left-0 z-10 bg-superficie">Todos os produtos</td>
                {g.totais.map((v, k) => <td key={k} className="mono text-right whitespace-nowrap">{valor(v)}</td>)}
                <td className="mono text-right whitespace-nowrap">{valor(g.total_geral)}</td>
                <td colSpan={2} />
              </tr>
            </tfoot>
          </table>
          {g.parcial && <p className="mt-2 text-[12.5px] text-suave">* período em andamento: fica fora da média e da tendência.</p>}
          {g.primeira_venda && g.periodos_na_conta < g.periodos.length - (g.parcial ? 1 : 0) && (
            <p className="mt-1 text-[12.5px] text-suave">
              As vendas começam em {dataBr(g.primeira_venda)}: média e tendência usam só os {g.periodos_na_conta}{" "}
              {g.agrupar === "mes" ? "meses inteiros" : "semanas inteiras"} desde então
              {g.periodos_na_conta < 6 ? " (a tendência pede seis, por isso ainda aparece —)" : ""}.
            </p>
          )}
        </div>
      ))}
    </Cartao>
  );
}
