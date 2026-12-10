"use client";

import AtalhosDeData from "@/components/atalhos-de-data";
import Link from "next/link";
import { Fragment, useCallback, useEffect, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import CabecalhoTela from "@/components/cabecalho-tela";
import BotaoExportar from "@/components/exportar";
import { Aviso, Carregando, Cartao, Vazio } from "@/components/ui";
import { useEstadoNaUrl } from "@/lib/estado-na-url";
import { plural, reais } from "@/lib/numeros";
import { useSessao } from "@/lib/sessao";
import {
  type Conferencia, conferenciaPdv, type CupomDoPdv, type DiaConferencia, type DocConferencia,
  relerPdv, type Releitura, type Somas, trazerDoPdv,
} from "@/lib/vendas-conferencia";

/**
 * 🔑 **A conferência com o PDV Legal** (pedido do dono, 05/12/2026: *"ficar claro o por que da
 * diferença se ela vai existir, e caso não, ajustar para igualar os valores"*). Novembro deu
 * R$ 181.788,45 no PDV e R$ 182.581,95 aqui, e a explicação levou uma análise à mão. Aqui ela
 * sai dia a dia: PDV − taxa de entrega − acréscimos − reclassificadas + lançadas só no Botané =
 * receita do Botané (ver `api/services/conferencia_pdv.py`).
 * 🔑 "Reler o PDV" busca os cupons AGORA e compara um a um: é o que acha cupom que não entrou.
 * Só lê — não grava nada.
 */

const hoje = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);
const inicioDoMes = () => `${hoje().slice(0, 8)}01`;
const dataBr = (s: string) => new Date(`${s}T12:00:00`)
  .toLocaleDateString("pt-BR", { weekday: "short", day: "2-digit", month: "2-digit" });
const dataCurta = (s: string) => new Date(`${s}T12:00:00`).toLocaleDateString("pt-BR");
const zero = (v: number) => Math.abs(v) < 0.005;

/** A conta do período, na ordem em que se lê: do número do PDV até o do Botané. */
function Conta({ t }: { t: Somas }) {
  const linha = (rotulo: string, valor: number, sinal: "−" | "+" | "=" | "", detalhe: string, id: string, forte = false) => (
    <li className={`flex items-baseline justify-between gap-3 py-1.5 ${forte ? "font-bold" : ""} ${
      !forte && zero(valor) ? "text-suave" : ""}`} data-conta={id}>
      <span className="min-w-0">
        {sinal && <span className="mr-1.5 inline-block w-3 text-center">{sinal}</span>}
        {rotulo}
        {detalhe && <span className="ml-2 text-[12.5px] font-normal text-suave">{detalhe}</span>}
      </span>
      <span className="mono shrink-0 tabular-nums">{reais(valor)}</span>
    </li>
  );
  return (
    <ul className="divide-y divide-dashed divide-[var(--borda)] text-[14.5px]" id="conferencia-conta">
      {linha("PDV, como o PDV soma", t.pdv.valor, "", plural(t.pdv.cupons, "cupom", "cupons"), "pdv", true)}
      {linha("Taxa de entrega", t.taxa_entrega.valor, "−",
        t.taxa_entrega.cupons ? `${plural(t.taxa_entrega.cupons, "cupom", "cupons")} · o PDV conta, a receita não` : "", "taxa_entrega")}
      {linha("Acréscimos", t.acrescimo.valor, "−",
        t.acrescimo.cupons ? plural(t.acrescimo.cupons, "cupom", "cupons") : "", "acrescimo")}
      {linha("Reclassificadas no Botané", t.reclassificadas.valor, "−",
        t.reclassificadas.cupons ? `${plural(t.reclassificadas.cupons, "cupom", "cupons")} do PDV que aqui viraram consumo, perda, prêmio…` : "",
        "reclassificadas")}
      {linha("Lançadas só no Botané", t.so_botane.valor, "+",
        t.so_botane.cupons ? `${plural(t.so_botane.cupons, "documento", "documentos")} que não passaram pelo PDV` : "", "so_botane")}
      {linha("Receita do Botané", t.botane.valor, "=", plural(t.botane.cupons, "cupom", "cupons"), "botane", true)}
    </ul>
  );
}

function ListaDocs({ titulo, docs, valorDe }: {
  titulo: string; docs: DocConferencia[]; valorDe?: (d: DocConferencia) => string;
}) {
  if (!docs.length) return null;
  return (
    <div className="min-w-0">
      <p className="rotulo mb-1">{titulo}</p>
      <ul className="flex flex-col gap-0.5 text-[13px]">
        {docs.map((d) => (
          <li key={d.id_venda} className="flex flex-wrap gap-x-2">
            <Link href={`/vendas/${d.id_venda}`} className="text-erva underline-offset-2 hover:underline">
              {d.documento ?? `venda ${d.id_venda}`}
            </Link>
            {d.hora && <span className="text-suave">{d.hora}</span>}
            {d.canal && <span className="text-suave">{d.canal.toLowerCase()}</span>}
            {d.motivo && <span className="text-suave">{d.motivo.toLowerCase().replace("_", " ")}</span>}
            <span className="mono ml-auto">{valorDe ? valorDe(d) : reais(d.valor)}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function ListaDoPdv({ titulo, itens, explica, id }: { titulo: string; itens: CupomDoPdv[]; explica: string; id: string }) {
  if (!itens.length) return null;
  return (
    <div className="min-w-0" id={id}>
      <p className="font-semibold">{titulo} ({itens.length})</p>
      <p className="mb-1.5 text-[12.5px] text-suave">{explica}</p>
      <ul className="flex flex-col gap-0.5 text-[13px]">
        {itens.map((c) => (
          <li key={`${c.documento}-${c.data}`} className="flex flex-wrap gap-x-2">
            <span>{dataCurta(c.data)}</span>
            {c.hora && <span className="text-suave">{c.hora}</span>}
            {c.id_venda ? (
              <Link href={`/vendas/${c.id_venda}`} className="text-erva hover:underline">{c.documento}</Link>
            ) : <span>{c.documento}</span>}
            {c.cupom && <span className="text-suave">cupom {c.cupom}</span>}
            {c.motivo && <span className="text-suave">{c.motivo}</span>}
            <span className="mono ml-auto">
              {c.valor_pdv !== undefined && <>PDV {reais(c.valor_pdv)}</>}
              {c.valor_pdv !== undefined && c.valor_botane !== undefined && " · "}
              {c.valor_botane !== undefined && <>Botané {reais(c.valor_botane)}</>}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Linha({ d, relido }: { d: DiaConferencia; relido: Releitura | null }) {
  const [aberta, setAberta] = useState(false);
  const agora = relido ? relido.dias[d.data] ?? { cupons: 0, valor: 0 } : null;
  const bateAgora = agora ? zero(agora.valor - d.pdv.valor) && agora.cupons === d.pdv.cupons : null;
  const temDocs = d.documentos.taxas.length + d.documentos.reclassificadas.length + d.documentos.so_botane.length > 0;
  const motivo = (v: number, rotulo: string) => (zero(v) ? null : <span className="whitespace-nowrap">{rotulo} {reais(v)}</span>);
  return (
    <Fragment>
      <tr data-conferencia-dia={d.data}>
        <td className="font-semibold capitalize">{dataBr(d.data)}</td>
        <td className="num mono">{d.pdv.cupons}</td>
        <td className="num mono">{reais(d.pdv.valor)}</td>
        <td className="text-[13px]">
          <span className="flex flex-wrap gap-x-3 gap-y-0.5 text-suave">
            {motivo(-d.taxa_entrega.valor, "entrega")}
            {motivo(-d.acrescimo.valor, "acréscimo")}
            {motivo(-d.reclassificadas.valor, "reclassificadas")}
            {motivo(d.so_botane.valor, "só no Botané")}
            {zero(d.diferenca) && <span>—</span>}
          </span>
        </td>
        <td className="num mono">{d.botane.cupons}</td>
        <td className="num mono">{reais(d.botane.valor)}</td>
        <td className={`num mono font-semibold ${zero(d.diferenca) ? "text-erva" : ""}`} data-diferenca>
          {zero(d.diferenca) ? "bate" : reais(d.diferenca)}
        </td>
        {relido && (
          <td className={`num mono ${bateAgora ? "text-erva" : "font-semibold text-erro"}`} data-pdv-agora>
            {bateAgora ? "confere" : `${reais(agora!.valor)} (${agora!.cupons})`}
          </td>
        )}
        <td className="text-right">
          {temDocs && (
            <button type="button" className="link-acao text-[13px]" aria-expanded={aberta}
                    onClick={() => setAberta((a) => !a)} data-ver-documentos>
              {aberta ? "fechar" : "documentos"}
            </button>
          )}
        </td>
      </tr>
      {aberta && (
        <tr className="bg-superficie2/50">
          <td colSpan={relido ? 9 : 8}>
            <div className="grid gap-4 py-1 md:grid-cols-3">
              <ListaDocs titulo="Com taxa de entrega ou acréscimo" docs={d.documentos.taxas}
                         valorDe={(x) => `itens ${reais(x.itens ?? 0)} + taxa ${reais(x.valor)}`} />
              <ListaDocs titulo="Reclassificadas no Botané" docs={d.documentos.reclassificadas} />
              <ListaDocs titulo="Lançadas só no Botané" docs={d.documentos.so_botane} />
            </div>
          </td>
        </tr>
      )}
    </Fragment>
  );
}

export default function PaginaConferenciaPdv() {
  const aviso = useAviso();
  const { pode } = useSessao();
  const [inicio, setInicio] = useEstadoNaUrl<string>("de", "", { atraso: 0 });
  const [fim, setFim] = useEstadoNaUrl<string>("ate", "", { atraso: 0 });
  const de = inicio || inicioDoMes();
  const ate = fim || hoje();
  const [dados, setDados] = useState<Conferencia | null>(null);
  const [erro, setErro] = useState("");
  const [relido, setRelido] = useState<Releitura | null>(null);
  const [relendo, setRelendo] = useState(false);

  const carregar = useCallback(async () => {
    setErro("");
    setRelido(null);
    try {
      setDados(await conferenciaPdv(de, ate));
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Falha ao carregar a conferência");
    }
  }, [de, ate]);
  useEffect(() => { void carregar(); }, [carregar]);

  async function reler() {
    setRelendo(true);
    try {
      const r = await relerPdv(de, ate);
      setRelido(r);
      if (r.confere) aviso.sucesso("O PDV confere com o Botané, cupom a cupom.");
      else aviso.erro("Há cupons que não batem: veja a lista abaixo da conta.");
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível ler o PDV");
    } finally {
      setRelendo(false);
    }
  }

  const [trazendo, setTrazendo] = useState(false);
  // 🔑 06/12/2026: o acerto mora AQUI, com o período que acabou de ser conferido. A busca de Vendas vai
  // só até 60 dias para trás a partir de hoje, e agosto nunca era alcançado.
  async function trazer() {
    setTrazendo(true);
    try {
      const r = await trazerDoPdv(de, ate);
      (r.falhas?.length ? aviso.erro : aviso.sucesso)(r.message);
      await carregar();
      await reler();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível trazer do PDV");
    } finally {
      setTrazendo(false);
    }
  }
  const diasDoPeriodo = Math.round((Date.parse(`${ate}T12:00:00`) - Date.parse(`${de}T12:00:00`)) / 86400000) + 1;

  const t = dados?.total;
  const problemas =relido ? relido.faltam_no_botane.length + relido.a_mais_no_botane.length + relido.valor_diferente.length : 0;

  return (
    <div className="flex flex-col gap-6">
      <CabecalhoTela caminho="Vendas" titulo="Conferência com o PDV"
                     explica={<>Por que o total do Botané é diferente do total do PDV Legal, dia a dia. O PDV
                       soma o que o cliente pagou, taxa de entrega incluída. O Botané soma a venda de
                       produtos, que é a base do CMV, e inclui o que foi lançado só aqui.</>}
                     acoes={<>
                       <BotaoExportar relatorio="conferencia-pdv" iniciais={{ inicio: de, fim: ate }} />
                       {(pode("integracao.pdv") || pode("cmv.painel")) && (
                         <button type="button" id="conferencia-reler" className="btn btn-primario" disabled={relendo || !dados}
                                 onClick={() => void reler()}>
                           {relendo ? "Lendo o PDV…" : "Reler o PDV"}
                         </button>
                       )}
                     </>} />

      <Cartao>
        <div className="flex flex-wrap items-center gap-2 text-[13.5px]">
          {/* Vazio aqui é o mês corrente: "Todos" é desde o início. */}
          <AtalhosDeData prefixo="conferencia-data" de={inicio} ate={fim} todos={["2000-01-01", ""]}
                         aoMudar={(d, a) => { setInicio(d); setFim(a); }} />
          <span className="text-suave">de</span>
          <input type="date" className="campo py-1" style={{ width: "auto" }} aria-label="de"
                 value={de} max={ate} onChange={(e) => setInicio(e.target.value)} />
          <span className="text-suave">até</span>
          <input type="date" className="campo py-1" style={{ width: "auto" }} aria-label="até"
                 value={ate} min={de} max={hoje()} onChange={(e) => setFim(e.target.value)} />
        </div>
      </Cartao>

      {erro && <Aviso tipo="erro">{erro}</Aviso>}

      {!dados ? <Carregando /> : !dados.dias.length ? (
        <Cartao><Vazio>Nenhuma venda no período.</Vazio></Cartao>
      ) : (
        <>
          <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
            <Cartao>
              <h2 className="mb-2 text-[15px] font-bold">A conta do período</h2>
              {t && <Conta t={t} />}
              <p className="mt-3 text-[12.5px] text-suave">
                A conta usa o que está gravado no Botané. Para conferir cupom a cupom com o PDV de agora, use
                “Reler o PDV”.
              </p>
            </Cartao>
            <Cartao>
              <h2 className="mb-2 text-[15px] font-bold">Conferido com o PDV agora</h2>
              {!relido ? (
                <p className="text-[13.5px] text-suave" id="conferencia-sem-releitura">
                  Ainda não relido. “Reler o PDV” busca os cupons do período no PDV Legal e compara um a um
                  com o Botané: cupom que não entrou, cupom a mais e cupom com valor diferente. Só lê, não muda nada.
                </p>
              ) : (
                <div className="flex flex-col gap-3 text-[13.5px]" id="conferencia-releitura">
                  <p>
                    O PDV tem agora <b>{plural(relido.total.cupons, "cupom", "cupons")}</b>, somando{" "}
                    <b>{reais(relido.total.valor)}</b>
                    {t && (zero(relido.total.valor - t.pdv.valor) && relido.total.cupons === t.pdv.cupons
                      ? <span className="text-erva"> — o mesmo que o Botané tem gravado.</span>
                      : <span className="text-erro"> — o Botané tem gravado {reais(t.pdv.valor)} em {plural(t.pdv.cupons, "cupom", "cupons")}.</span>)}
                  </p>
                  {problemas === 0 ? (
                    <Aviso tipo="ok">Todos os cupons conferem.</Aviso>
                  ) : (
                    <>
                      {pode("integracao.pdv") && (relido.faltam_no_botane.length > 0 || relido.valor_diferente.length > 0) && (
                        <div className="flex flex-wrap items-center gap-3 rounded-lg border border-[var(--borda)] p-3">
                          <button type="button" id="conferencia-trazer" className="btn btn-primario"
                                  disabled={trazendo || relendo || diasDoPeriodo > 60}
                                  onClick={() => void trazer()}>
                            {trazendo ? "Trazendo do PDV…" : "Trazer do PDV este período"}
                          </button>
                          <span className="min-w-0 flex-1 text-[12.5px] text-suave">
                            {diasDoPeriodo > 60
                              ? "No máximo 60 dias por vez: diminua o período."
                              : "Grava os cupons que faltam (com a baixa de estoque, na data de cada um) e corrige o desconto dos que já existem. Depois relê."}
                          </span>
                        </div>
                      )}
                      <ListaDoPdv id="conferencia-faltam" titulo="No PDV e não no Botané" itens={relido.faltam_no_botane}
                                  explica="“Trazer do PDV este período” grava os que não entraram. O cancelado aqui e válido lá se corrige em Integrações ▸ PDV Legal ▸ Cupons com item cancelado." />
                      <ListaDoPdv id="conferencia-a-mais" titulo="No Botané e não no PDV" itens={relido.a_mais_no_botane}
                                  explica="Cupom que o PDV cancelou ou estornou depois de importado." />
                      <ListaDoPdv id="conferencia-diferentes" titulo="Com valor diferente" itens={relido.valor_diferente}
                                  explica="O que o cliente pagou no PDV × itens − desconto + taxas no Botané." />
                    </>
                  )}
                </div>
              )}
            </Cartao>
          </div>

          <Cartao>
            <div className="overflow-x-auto">
              <table className="tabela w-full" id="conferencia-dias">
                <thead>
                  <tr>
                    <th>Dia</th>
                    <th className="text-right">Cupons PDV</th>
                    <th className="text-right">PDV</th>
                    <th>Por que muda</th>
                    <th className="text-right">Cupons Botané</th>
                    <th className="text-right">Botané</th>
                    <th className="text-right">Diferença</th>
                    {relido && <th className="text-right">PDV agora</th>}
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {dados.dias.map((d) => <Linha key={d.data} d={d} relido={relido} />)}
                </tbody>
              </table>
            </div>
          </Cartao>
        </>
      )}
    </div>
  );
}
