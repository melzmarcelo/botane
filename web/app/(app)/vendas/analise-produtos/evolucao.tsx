"use client";

import { useEffect, useState } from "react";

import { Aviso, Carregando, Modal } from "@/components/ui";
import { pedirEvolucao, type EvolucaoProduto, type QualProduto } from "@/lib/analise-produtos";
import { pct, qtd, reais } from "@/lib/numeros";

import { eixoReais, GraficoBarras, GraficoBarrasPareadas } from "../painel/graficos";
import { dataBr, rotuloDoPonto, tituloDoPonto } from "../painel/periodo";

const variacao = (v: number | null) =>
  v === null ? "—" : `${v > 0 ? "+" : ""}${pct(v)}`;

/**
 * 🔑 Parte 4: a evolução de UM produto — os 12 meses até o fim do recorte contra os mesmos meses do ano anterior, e as
 * últimas 13 semanas. Abre por cima de qualquer aba, clicando no nome do produto.
 */
export default function EvolucaoDoProduto({ produto, fim, lojas, aoFechar }: {
  produto: QualProduto; fim?: string; lojas: string; aoFechar: () => void;
}) {
  const [d, setD] = useState<EvolucaoProduto | null>(null);
  const [erro, setErro] = useState("");

  useEffect(() => {
    pedirEvolucao(produto, fim, lojas).then(setD)
      .catch((e) => setErro(e instanceof Error ? e.message : "Falha ao carregar a evolução"));
  }, [produto, fim, lojas]);

  return (
    <Modal titulo={d?.produto ?? produto.produto} largura="980px" aoFechar={aoFechar}
           descricao={d ? [d.codigo, d.categoria, d.setor].filter(Boolean).join(" · ") : undefined}>
      {erro && <Aviso tipo="erro">{erro}</Aviso>}
      {!d && !erro && <Carregando />}
      {d && (
        <div className="flex flex-col gap-5" id="analise-evolucao">
          <dl className="grid gap-3 sm:grid-cols-4">
            <div><dt className="rotulo">Faturado em 12 meses</dt><dd className="mono text-[18px] font-semibold">{reais(d.doze_meses.receita)}</dd></div>
            <div><dt className="rotulo">12 meses antes</dt><dd className="mono">{reais(d.doze_meses.receita_ano_anterior)}</dd></div>
            <div><dt className="rotulo">Variação</dt><dd className="mono">{variacao(d.doze_meses.var_receita_pct)}</dd></div>
            <div><dt className="rotulo">Do faturado da loja</dt><dd className="mono">{pct(d.doze_meses.participacao_pct, 2)}</dd></div>
          </dl>

          <div>
            <h3 className="mb-1 text-[15px] font-semibold">Mês a mês: este ano × o anterior</h3>
            <GraficoBarrasPareadas
              altura={220} rotulo="faturado por mês, ano anterior e atual" noEixo={eixoReais}
              series={["12 meses antes", "Últimos 12 meses"]}
              pares={d.meses.map((m, k) => ({
                chave: m.mes, rotulo: rotuloDoPonto("mes", m.mes), titulo: tituloDoPonto("mes", m.mes),
                valores: [m.ano_anterior.receita, m.atual.receita] as [number, number],
                parcial: d.parcial && k === d.meses.length - 1,
              }))} />
          </div>

          <div className="grid-rolante">
            <table className="tabela text-[13.5px]">
              <thead>
                <tr>
                  <th className="text-left">Mês</th>
                  <th className="text-right">Qtd</th>
                  <th className="text-right">Faturado</th>
                  <th className="text-right">Preço médio</th>
                  <th className="text-right">Qtd ano ant.</th>
                  <th className="text-right">Faturado ano ant.</th>
                  <th className="text-right">Variação</th>
                </tr>
              </thead>
              <tbody>
                {[...d.meses].reverse().map((m, k) => (
                  <tr key={m.mes}>
                    <td>{tituloDoPonto("mes", m.mes)}{d.parcial && k === 0 ? " (até " + dataBr(d.fim) + ")" : ""}</td>
                    <td className="mono text-right">{qtd(m.atual.quantidade)}</td>
                    <td className="mono text-right">{reais(m.atual.receita)}</td>
                    <td className="mono text-right">{m.atual.preco_medio === null ? "—" : reais(m.atual.preco_medio)}</td>
                    <td className="mono text-right text-suave">{qtd(m.ano_anterior.quantidade)}</td>
                    <td className="mono text-right text-suave">{reais(m.ano_anterior.receita)}</td>
                    <td className="mono text-right">{variacao(m.var_receita_pct)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div>
            <h3 className="mb-1 text-[15px] font-semibold">Últimas 13 semanas (quantidade)</h3>
            <GraficoBarras
              altura={180} rotulo="quantidade por semana" noEixo={(v) => qtd(v)}
              barras={d.semanas.map((s) => ({
                chave: s.inicio, rotulo: rotuloDoPonto("semana", s.inicio), valor: s.quantidade,
                titulo: tituloDoPonto("semana", s.inicio),
                dica: [{ rotulo: "Quantidade", valor: qtd(s.quantidade) }, { rotulo: "Faturado", valor: reais(s.receita) },
                       { rotulo: "Cupons", valor: String(s.cupons) }],
              }))} />
          </div>
        </div>
      )}
    </Modal>
  );
}
