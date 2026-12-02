"use client";

/**
 * Estoque → Reposição de gôndolas (176): o que levar a cada gôndola no dia, de onde, e o que falta produzir ou
 * comprar; e o fim do dia (o que fica, volta ou sai).
 *
 * 🔑 Escolhas do dono (02/12/2026): a lista é o roteiro de quem repõe; DEPOIS de repor, um clique lança as
 * transferências (com o que realmente se levou). No fim do dia, a pessoa confirma o que fica, o que volta para a
 * câmara e o que sai (perda, "sobra de vitrine").
 */

import { useCallback, useEffect, useMemo, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import CabecalhoTela from "@/components/cabecalho-tela";
import { Aviso, Campo, Carregando, Etiqueta, Vazio } from "@/components/ui";
import * as g from "@/lib/gondolas";
import { qtd } from "@/lib/numeros";
import { pedirLote } from "@/lib/ordens-compra";
import { useSessao } from "@/lib/sessao";
import { novaChave } from "@/lib/vales-emissao";

const frase = (e: unknown) => (e instanceof Error ? e.message : "Não foi possível concluir.");
const campo = (v: number) => String(Number(v)).replace(".", ",");
const numero = (t: string) => Number((t || "0").trim().replace(",", "."));
const chaveDe = (l: { id_local: number; id_produto: number }) => `${l.id_local}:${l.id_produto}`;

type Rascunho = { marcado: boolean; origem: number | null; levar: string };

function Repor({ data }: { data: string }) {
  const aviso = useAviso();
  const { pode } = useSessao();
  const [painel, setPainel] = useState<g.PainelReposicao | null>(null);
  const [rascunho, setRascunho] = useState<Record<string, Rascunho>>({});
  const [soRepor, setSoRepor] = useState(true);
  const [ocupado, setOcupado] = useState("");
  const [chave, setChave] = useState(novaChave);
  const [erro, setErro] = useState("");

  const carregar = useCallback(async () => {
    setErro("");
    try {
      const p = await g.reposicao(data);
      setPainel(p);
      setRascunho(Object.fromEntries(p.linhas.map((l) => [chaveDe(l), {
        marcado: l.transferir > 0, origem: l.id_local_origem, levar: l.transferir > 0 ? campo(l.transferir) : "",
      }])));
      setChave(novaChave());
    } catch (e) {
      setErro(frase(e));
    }
  }, [data]);
  useEffect(() => { void carregar(); }, [carregar]);

  const grupos = useMemo(() => {
    const m = new Map<string, g.LinhaReposicao[]>();
    for (const l of painel?.linhas ?? []) {
      if (soRepor && l.repor <= 0) continue;
      m.set(l.gondola, [...(m.get(l.gondola) ?? []), l]);
    }
    return [...m.entries()];
  }, [painel, soRepor]);

  if (!painel) return erro ? <Aviso tipo="erro">{erro}</Aviso> : <Carregando />;
  const marcadas = painel.linhas.filter((l) => rascunho[chaveDe(l)]?.marcado && numero(rascunho[chaveDe(l)].levar) > 0
    && rascunho[chaveDe(l)].origem);
  const produzir = painel.linhas.filter((l) => l.acao_falta === "PRODUZIR");
  const comprar = painel.linhas.filter((l) => l.acao_falta === "COMPRAR");
  const mudar = (l: g.LinhaReposicao, p: Partial<Rascunho>) =>
    setRascunho((a) => ({ ...a, [chaveDe(l)]: { ...a[chaveDe(l)], ...p } }));

  async function fazer(oQue: string, acao: () => Promise<void>) {
    setOcupado(oQue);
    try { await acao(); } catch (e) { aviso.erro(frase(e)); } finally { setOcupado(""); }
  }

  return (
    <div className="flex flex-col gap-4">
      {erro && <Aviso tipo="erro">{erro}</Aviso>}
      <div className="flex flex-wrap gap-2" id="resumo-reposicao">
        <Etiqueta>{painel.resumo.repor} a repor</Etiqueta>
        <Etiqueta cor="erva">{painel.resumo.transferir} a transferir</Etiqueta>
        {!!painel.resumo.produzir && <Etiqueta cor="alerta">{painel.resumo.produzir} a produzir</Etiqueta>}
        {!!painel.resumo.comprar && <Etiqueta cor="alerta">{painel.resumo.comprar} a comprar</Etiqueta>}
        {!!painel.resumo.ruptura && <Etiqueta cor="alerta">{painel.resumo.ruptura} em ruptura agora</Etiqueta>}
      </div>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <label className="flex items-center gap-2 text-[14px]">
          <input type="checkbox" checked={soRepor} onChange={(e) => setSoRepor(e.target.checked)} /> só o que repor
        </label>
        <div className="flex flex-wrap gap-2">
          <button type="button" className="btn btn-secundario" id="imprimir-reposicao" disabled={!!ocupado}
                  onClick={() => void fazer("imprimir", () => g.imprimirReposicao(data))}>Imprimir a lista</button>
          {!!produzir.length && pode("gondolas.repor") && (
            <button type="button" className="btn btn-secundario" id="agendar-producao" disabled={!!ocupado}
                    onClick={() => void fazer("produzir", async () => {
                      const r = await g.agendarProducao(data, produzir.map((l) => ({ id_produto: l.id_produto, quantidade: l.falta })));
                      aviso.sucesso(r.message);
                      if (r.falhas.length) aviso.erro(`Não agendado: ${r.falhas.join("; ")}`);
                      await carregar();
                    })}>Agendar a produção ({produzir.length})</button>
          )}
          {!!comprar.length && (pode("compras.ordem_solicitar") || pode("compras.ordem_comprar") || pode("compras.ordem_aprovar")) && (
            <button type="button" className="btn btn-secundario" id="pedir-compra" disabled={!!ocupado}
                    onClick={() => void fazer("comprar", async () => {
                      const r = await pedirLote(comprar.map((l) => ({
                        id_produto: l.id_produto, quantidade: l.falta, um: l.um ?? "UN", urgencia: "HOJE" as const,
                        observacao: `Reposição de gôndola ${l.gondola}`,
                      })));
                      aviso.sucesso(r.message);
                    })}>Pedir compra ({comprar.length})</button>
          )}
          <button type="button" className="btn btn-primario" id="lancar-reposicao" disabled={!!ocupado || !marcadas.length}
                  onClick={() => void fazer("lancar", async () => {
                    const r = await g.lancarReposicao(data, chave, marcadas.map((l) => ({
                      id_local: l.id_local, id_produto: l.id_produto, id_local_origem: rascunho[chaveDe(l)].origem!,
                      quantidade: numero(rascunho[chaveDe(l)].levar),
                    })));
                    aviso.sucesso(r.message);
                    await carregar();
                  })}>
            {ocupado === "lancar" ? "Lançando…" : `Já repus: lançar as transferências (${marcadas.length})`}
          </button>
        </div>
      </div>

      {!painel.linhas.length ? (
        <Vazio>Nenhuma gôndola com planograma neste dia. Monte em Estoque ▸ Gôndolas.</Vazio>
      ) : !grupos.length ? (
        <Vazio>Tudo cheio: nada a repor neste dia.</Vazio>
      ) : grupos.map(([gondola, linhas]) => (
        <section key={gondola} className="cartao overflow-x-auto p-0" data-gondola={gondola}>
          <h2 className="border-b border-linha px-4 py-2.5 text-[16px] font-bold">{gondola}</h2>
          <table className="tabela w-full text-[14px]">
            <thead>
              <tr>
                <th /><th className="text-left">Produto</th><th className="text-right">Alvo</th>
                <th className="text-right">Na gôndola</th><th className="text-right">Repor</th>
                <th className="text-left">Pegar em</th><th className="text-right">Levar</th><th className="text-left">Falta</th>
              </tr>
            </thead>
            <tbody>
              {linhas.map((l) => {
                const r = rascunho[chaveDe(l)] ?? { marcado: false, origem: null, levar: "" };
                return (
                  <tr key={chaveDe(l)} data-linha-reposicao={chaveDe(l)}>
                    <td className="w-8 text-center">
                      <input type="checkbox" aria-label={`repor ${l.produto}`} checked={r.marcado}
                             disabled={!l.origens.length} onChange={(e) => mudar(l, { marcado: e.target.checked })} />
                    </td>
                    <td>
                      <b>{l.produto}</b>
                      {l.ruptura && <span className="ml-2"><Etiqueta cor="alerta">ruptura</Etiqueta></span>}
                    </td>
                    <td className="mono text-right">{qtd(l.alvo)}</td>
                    <td className={`mono text-right ${l.na_gondola <= 0 ? "text-erro" : ""}`}>{qtd(l.na_gondola)}</td>
                    <td className="mono text-right font-semibold">{qtd(l.repor)} <span className="text-suave">{l.um}</span></td>
                    <td>
                      {l.origens.length ? (
                        <select className="campo py-1" data-origem value={r.origem ?? ""}
                                onChange={(e) => mudar(l, { origem: Number(e.target.value) })}>
                          {l.origens.map((o) => <option key={o.id_local} value={o.id_local}>{o.nome} (tem {qtd(o.disponivel)})</option>)}
                        </select>
                      ) : <span className="text-suave">sem estoque fora da gôndola</span>}
                    </td>
                    <td className="w-24">
                      <input className="campo mono py-1 text-right" data-levar inputMode="decimal" value={r.levar}
                             disabled={!l.origens.length} onChange={(e) => mudar(l, { levar: e.target.value, marcado: true })} />
                    </td>
                    <td className="text-[13px]">
                      {l.acao_falta === "PRODUZIR" && <span className="text-alerta">produzir {qtd(l.falta)}{l.agendado ? ` (agendado ${qtd(l.agendado)})` : ""}</span>}
                      {l.acao_falta === "COMPRAR" && <span className="text-alerta">comprar {qtd(l.falta)}</span>}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </section>
      ))}
      <p className="text-[13px] text-suave">
        Leve os produtos e depois lance: as transferências entram com o que estiver em “Levar” nas linhas marcadas.
      </p>
    </div>
  );
}

function FimDoDia({ data }: { data: string }) {
  const aviso = useAviso();
  const [linhas, setLinhas] = useState<g.LinhaFimDoDia[] | null>(null);
  const [locais, setLocais] = useState<g.LocalGondola[]>([]);
  const [escolha, setEscolha] = useState<Record<string, { acao: g.AcaoFim; qtd: string; destino: number | null }>>({});
  const [chave, setChave] = useState(novaChave);
  const [ocupado, setOcupado] = useState(false);
  const [erro, setErro] = useState("");

  const carregar = useCallback(async () => {
    setErro("");
    try {
      const [r, l] = await Promise.all([g.fimDoDia(data), g.locais()]);
      setLinhas(r.linhas);
      setLocais(l);
      setEscolha(Object.fromEntries(r.linhas.map((x) => [chaveDe(x), {
        acao: x.sugestao, qtd: campo(x.quantidade), destino: x.id_local_abastece,
      }])));
      setChave(novaChave());
    } catch (e) {
      setErro(frase(e));
    }
  }, [data]);
  useEffect(() => { void carregar(); }, [carregar]);

  if (!linhas) return erro ? <Aviso tipo="erro">{erro}</Aviso> : <Carregando />;
  if (!linhas.length) return <Vazio>As gôndolas estão vazias: nada a encerrar.</Vazio>;
  const destinos = locais.filter((l) => !l.exposicao);
  const conta = (a: g.AcaoFim) => linhas.filter((x) => escolha[chaveDe(x)]?.acao === a).length;

  async function confirmar() {
    setOcupado(true);
    try {
      const r = await g.lancarFimDoDia(data, chave, linhas!.map((x) => {
        const e = escolha[chaveDe(x)];
        return { id_local: x.id_local, id_produto: x.id_produto, acao: e.acao, quantidade: numero(e.qtd),
                 id_local_destino: e.acao === "VOLTA" ? e.destino : null };
      }));
      aviso.sucesso(r.message);
      await carregar();
    } catch (e) {
      aviso.erro(frase(e));
    } finally {
      setOcupado(false);
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <Aviso tipo="info">
        O que sobrou em cada gôndola. <b>Fica</b> continua lá; <b>volta</b> é transferido de volta (para o abastecimento ou o
        local escolhido); <b>sai</b> é perda, com o motivo “sobra de vitrine”. A sugestão é ficar o que continua no
        planograma de amanhã.
      </Aviso>
      <div className="cartao overflow-x-auto p-0">
        <table className="tabela w-full text-[14px]" id="tabela-fim-do-dia">
          <thead>
            <tr>
              <th className="text-left">Gôndola</th><th className="text-left">Produto</th><th className="text-right">Sobrou</th>
              <th className="text-left">O que fazer</th><th className="text-right">Quanto</th><th className="text-left">Volta para</th>
            </tr>
          </thead>
          <tbody>
            {linhas.map((x) => {
              const e = escolha[chaveDe(x)];
              const mudar = (p: Partial<typeof e>) => setEscolha((a) => ({ ...a, [chaveDe(x)]: { ...a[chaveDe(x)], ...p } }));
              return (
                <tr key={chaveDe(x)} data-linha-fim={chaveDe(x)}>
                  <td>{x.gondola}</td>
                  <td><b>{x.produto}</b>{x.perecivel && <span className="ml-2"><Etiqueta>perecível</Etiqueta></span>}</td>
                  <td className="mono text-right">{qtd(x.quantidade)} <span className="text-suave">{x.um}</span></td>
                  <td>
                    <div className="flex gap-1" role="radiogroup" aria-label={`o que fazer com ${x.produto}`}>
                      {(["FICA", "VOLTA", "SAI"] as g.AcaoFim[]).map((a) => (
                        <button key={a} type="button" data-acao-fim={a} aria-pressed={e?.acao === a} onClick={() => mudar({ acao: a })}
                                className={`btn btn-pequeno ${e?.acao === a ? (a === "SAI" ? "btn-perigo" : "btn-primario") : "btn-secundario"}`}>
                          {a === "FICA" ? "Fica" : a === "VOLTA" ? "Volta" : "Sai"}
                        </button>
                      ))}
                    </div>
                  </td>
                  <td className="w-24">
                    <input className="campo mono py-1 text-right" data-qtd-fim inputMode="decimal" value={e?.qtd ?? ""}
                           disabled={e?.acao === "FICA"} onChange={(ev) => mudar({ qtd: ev.target.value })} />
                  </td>
                  <td>
                    {e?.acao === "VOLTA" && (
                      <select className="campo py-1" data-destino-fim value={e.destino ?? ""}
                              onChange={(ev) => mudar({ destino: ev.target.value ? Number(ev.target.value) : null })}>
                        <option value="">escolha…</option>
                        {destinos.map((l) => <option key={l.id} value={l.id}>{l.nome}</option>)}
                      </select>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <div className="flex justify-end">
        <button type="button" className="btn btn-primario" id="confirmar-fim-do-dia" disabled={ocupado} onClick={() => void confirmar()}>
          {ocupado ? "Lançando…" : `Confirmar o fim do dia (${conta("FICA")} fica, ${conta("VOLTA")} volta, ${conta("SAI")} sai)`}
        </button>
      </div>
    </div>
  );
}

export default function ReposicaoDeGondolas() {
  const [data, setData] = useState(g.hojeIso);
  const [aba, setAba] = useState<"repor" | "fim">("repor");
  return (
    <div className="flex flex-col gap-5">
      <CabecalhoTela caminho="Estoque" titulo={<>Reposição de gôndolas</>}
                     explica={<>O que levar a cada gôndola no dia, de onde, e o que falta produzir ou comprar. No fim do dia,
                       confirme o que fica, volta ou sai.</>} />
      <div className="flex flex-wrap items-end gap-4">
        <Campo rotulo="Dia">
          <input className="campo" type="date" id="reposicao-dia" value={data} onChange={(e) => e.target.value && setData(e.target.value)} />
        </Campo>
        <div className="flex gap-2" role="tablist">
          <button type="button" role="tab" id="aba-repor" aria-selected={aba === "repor"} onClick={() => setAba("repor")}
                  className={`btn ${aba === "repor" ? "btn-primario" : "btn-secundario"}`}>Repor</button>
          <button type="button" role="tab" id="aba-fim" aria-selected={aba === "fim"} onClick={() => setAba("fim")}
                  className={`btn ${aba === "fim" ? "btn-primario" : "btn-secundario"}`}>Fim do dia</button>
        </div>
      </div>
      {aba === "repor" ? <Repor key={data} data={data} /> : <FimDoDia key={data} data={data} />}
    </div>
  );
}
