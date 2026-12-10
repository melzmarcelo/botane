"use client";

import AtalhosDeData from "@/components/atalhos-de-data";
import { useEffect, useState } from "react";

import ExplicaTela from "@/components/explica-tela";
import { Aviso, Campo, Carregando, Cartao, Etiqueta, Vazio } from "@/components/ui";
import { useEstadoNaUrl } from "@/lib/estado-na-url";
import { plural, qtd, reais } from "@/lib/numeros";
import { vendasDaRede, type VendasRede } from "@/lib/rede";

/**
 * Rede ▸ Vendas (04/12/2026, pedido do dono): "algo que o gestor possa ter uma visão geral de como está a sua rede como
 * um todo". Cada loja com a receita, a comparação com o período anterior, os cupons, o ticket e o quanto pesa na rede;
 * os produtos que mais vendem na rede, com a divisão por loja; e o dia a dia.
 * ⚠️ A mesma conta do painel de vendas de cada loja (sem cancelado nem consumo interno, desconto descontado).
 */
const hojeIso = () => new Date().toLocaleDateString("sv-SE");
const inicioDoMes = () => hojeIso().slice(0, 8) + "01";
const diaBr = (d: string) => new Date(d + "T12:00").toLocaleDateString("pt-BR");

function Variacao({ pct }: { pct: number | null }) {
  if (pct === null) return <span className="text-suave">sem comparação</span>;
  return <span className={pct >= 0 ? "text-erva" : "text-erro"}>{pct >= 0 ? "▲" : "▼"} {Math.abs(pct).toLocaleString("pt-BR")}%</span>;
}

export default function VendasDaRede() {
  const [de, setDe] = useEstadoNaUrl<string>("de", inicioDoMes());
  const [ate, setAte] = useEstadoNaUrl<string>("ate", hojeIso());
  const [dados, setDados] = useState<VendasRede | null>(null);
  const [erro, setErro] = useState("");

  useEffect(() => {
    if (!de || !ate) return;
    setDados(null);
    vendasDaRede(de, ate).then((d) => { setDados(d); setErro(""); })
      .catch((e) => setErro(e instanceof Error ? e.message : "Falha ao carregar"));
  }, [de, ate]);

  return (
    <div className="flex flex-col gap-6">
      <header>
        <p className="rotulo">Rede</p>
        <h1 className="mt-1 text-[26px] font-bold tracking-tight sm:text-[30px]">Vendas da rede</h1>
        <ExplicaTela>
          Como está cada loja e a rede inteira no período, comparando com o mesmo número de dias logo antes.
        </ExplicaTela>
      </header>
      {/* ⚠️ Sem "Todos": a tela compara com o mesmo número de dias logo antes. */}
      <AtalhosDeData prefixo="rede-data" idDe="rede-de" semTodos de={de} ate={ate}
                     aoMudar={(d, a) => { setDe(d); setAte(a); }} />
      <div className="grid max-w-md grid-cols-2 gap-3">
        <Campo rotulo="De"><input type="date" className="campo" id="rede-de" value={de} onChange={(e) => setDe(e.target.value)} /></Campo>
        <Campo rotulo="Até"><input type="date" className="campo" id="rede-ate" value={ate} onChange={(e) => setAte(e.target.value)} /></Campo>
      </div>
      {erro && <Aviso tipo="erro">{erro}</Aviso>}

      {!dados ? (!erro && <Carregando />) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3" id="rede-vendas-lojas">
            <div className="cartao flex flex-col gap-1 p-4" id="rede-vendas-total">
              <b>A rede</b>
              <span className="text-[24px] font-bold tracking-tight">{reais(dados.rede.receita)}</span>
              <span className="text-[13.5px]"><Variacao pct={dados.rede.variacao_pct} /> <span className="text-suave">contra {diaBr(dados.anterior.inicio)} a {diaBr(dados.anterior.fim)}</span></span>
              <span className="text-[13.5px] text-suave">
                {plural(dados.rede.cupons, "cupom", "cupons")}{dados.rede.ticket_medio !== null && <> · ticket {reais(dados.rede.ticket_medio)}</>}
              </span>
            </div>
            {dados.lojas.map((l) => (
              <div key={l.id} className="cartao flex flex-col gap-1 p-4" data-loja-vendas={l.id}>
                <span className="flex items-center justify-between gap-2">
                  <b>{l.loja}</b>{l.matriz && <Etiqueta cor="neutro">matriz</Etiqueta>}
                </span>
                <span className="text-[22px] font-bold tracking-tight">{reais(l.receita)}
                  {l.participacao_pct !== null && <span className="ml-2 text-[13px] font-normal text-suave">{l.participacao_pct}% da rede</span>}
                </span>
                <span className="text-[13.5px]"><Variacao pct={l.variacao_pct} /></span>
                <span className="text-[13.5px] text-suave">
                  {plural(l.cupons, "cupom", "cupons")}{l.ticket_medio !== null && <> · ticket {reais(l.ticket_medio)}</>}
                </span>
              </div>
            ))}
          </div>

          <Cartao titulo="O que mais vende na rede" descricao="Os 15 produtos de maior receita no período, com o que cada loja vendeu.">
            {!dados.mais_vendidos.length ? <Vazio>Nenhuma venda no período.</Vazio> : (
              <div className="grid-rolante">
                <table className="tabela" id="rede-mais-vendidos">
                  <thead>
                    <tr>
                      <th>Produto</th>
                      {dados.lojas.map((l) => <th key={l.id} className="text-right">{l.loja}</th>)}
                      <th className="text-right">Rede</th>
                      <th className="text-right">Receita</th>
                    </tr>
                  </thead>
                  <tbody>
                    {dados.mais_vendidos.map((p, k) => (
                      <tr key={k} data-mais-vendido={p.id_produto ?? p.produto}>
                        <td>{p.produto}</td>
                        {dados.lojas.map((l) => (
                          <td key={l.id} className="mono text-right">{p.por_loja[String(l.id)] ? qtd(p.por_loja[String(l.id)].quantidade) : "—"}</td>
                        ))}
                        <td className="mono text-right font-semibold">{qtd(p.quantidade)}</td>
                        <td className="mono text-right">{reais(p.receita)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Cartao>

          <Cartao titulo="Dia a dia">
            <details>
              <summary className="cursor-pointer text-[14px]">Ver a receita de cada loja por dia ({dados.serie.length} dias)</summary>
              <div className="grid-rolante mt-3">
                <table className="tabela" id="rede-dia-a-dia">
                  <thead>
                    <tr>
                      <th>Dia</th>
                      {dados.lojas.map((l) => <th key={l.id} className="text-right">{l.loja}</th>)}
                      <th className="text-right">Rede</th>
                    </tr>
                  </thead>
                  <tbody>
                    {dados.serie.map((d) => {
                      const soma = Object.values(d.por_loja).reduce((a, b) => a + b, 0);
                      return (
                        <tr key={d.data}>
                          <td>{diaBr(d.data)}</td>
                          {dados.lojas.map((l) => <td key={l.id} className="mono text-right">{reais(d.por_loja[String(l.id)] ?? 0)}</td>)}
                          <td className="mono text-right font-semibold">{reais(soma)}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </details>
          </Cartao>
        </>
      )}
    </div>
  );
}
