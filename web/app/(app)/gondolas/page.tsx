"use client";

/**
 * Estoque → Gôndolas (176): quais locais são de exposição e o PLANOGRAMA de cada um.
 *
 * 🔑 Pedido do dono (02/12/2026): a geladeira tem sempre 12 cervejas, 12 águas e 12 sucos; a vitrine muda por dia
 * da semana; e há os sazonais. Três camadas, e num dia vale a mais específica (sazonal > dia da semana > todo dia).
 * A venda do PDV baixa da gôndola em que o produto está naquele dia.
 */

import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import BuscaCadastro, { rotuloProduto } from "@/components/busca-cadastro";
import CabecalhoTela from "@/components/cabecalho-tela";
import { Aviso, Campo, Carregando, Etiqueta, Modal, Vazio } from "@/components/ui";
import { fonteProdutos } from "@/lib/busca-cadastro";
import * as g from "@/lib/gondolas";
import { qtd } from "@/lib/numeros";

const frase = (e: unknown) => (e instanceof Error ? e.message : "Não foi possível concluir.");
const dia = (d: string) => new Date(d + "T12:00").toLocaleDateString("pt-BR");
const numero = (t: string) => Number(t.trim().replace(",", "."));

function JanelaItem({ idLocal, item, aoFechar, aoGravar }: {
  idLocal: number; item: g.ItemPlanograma | null; aoFechar: () => void; aoGravar: () => void;
}) {
  const fonte = useMemo(() => fonteProdutos(), []);
  const [produto, setProduto] = useState<{ id: number; rotulo: string } | null>(
    item ? { id: item.id_produto, rotulo: item.produto } : null);
  const [tipo, setTipo] = useState<g.Camada>(item?.tipo ?? "FIXO");
  const [dias, setDias] = useState<number[]>(item?.dias ?? []);
  const [de, setDe] = useState(item?.data_de ?? "");
  const [ate, setAte] = useState(item?.data_ate ?? "");
  const [alvo, setAlvo] = useState(item ? String(Number(item.quantidade_alvo)) : "");
  const [ponto, setPonto] = useState(item?.ponto_reposicao !== null && item?.ponto_reposicao !== undefined
    ? String(Number(item.ponto_reposicao)) : "");
  const [erro, setErro] = useState("");
  const [ocupado, setOcupado] = useState(false);

  async function gravar(e: FormEvent) {
    e.preventDefault();
    if (!produto) return setErro("Escolha o produto.");
    const d: g.DadosItem = {
      id_produto: produto.id, tipo, dias: tipo === "SEMANA" ? dias : null,
      data_de: tipo === "PERIODO" ? de || null : null, data_ate: tipo === "PERIODO" ? ate || null : null,
      quantidade_alvo: numero(alvo), ponto_reposicao: ponto.trim() ? numero(ponto) : null,
    };
    setErro("");
    setOcupado(true);
    try {
      if (item) await g.corrigirItem(idLocal, item.id, d);
      else await g.incluirItem(idLocal, d);
      aoGravar();
    } catch (x) {
      setErro(frase(x));
      setOcupado(false);
    }
  }

  return (
    <Modal titulo={item ? "Corrigir item da gôndola" : "Incluir produto na gôndola"} aoFechar={aoFechar} largura="560px">
      <form onSubmit={gravar} className="flex flex-col gap-4" id="item-gondola-form">
        {erro && <Aviso tipo="erro">{erro}</Aviso>}
        <Campo rotulo="Produto">
          <BuscaCadastro id="gondola-produto" fonte={fonte} selecionado={produto} autoFocus={!item} sugerirAoDigitar
                         aoEscolher={(i) => setProduto(i ? { id: i.id, rotulo: rotuloProduto(i.codigo, i.nome) } : null)} />
        </Campo>
        <div role="radiogroup" aria-label="quando" className="flex flex-wrap gap-2">
          {(Object.keys(g.ROTULO_CAMADA) as g.Camada[]).map((t) => (
            <button key={t} type="button" data-camada={t} aria-pressed={tipo === t} onClick={() => setTipo(t)}
                    className={`btn ${tipo === t ? "btn-primario" : "btn-secundario"}`}>{g.ROTULO_CAMADA[t]}</button>
          ))}
        </div>
        {tipo === "SEMANA" && (
          <div className="flex flex-wrap gap-1.5" aria-label="dias da semana">
            {g.DIAS.map((d) => {
              const marcado = dias.includes(d.n);
              return (
                <button key={d.n} type="button" data-dia={d.n} aria-pressed={marcado}
                        onClick={() => setDias((a) => (marcado ? a.filter((x) => x !== d.n) : [...a, d.n].sort()))}
                        className={`h-10 w-12 rounded border text-[14px] font-semibold capitalize ${marcado
                          ? "border-erva bg-erva text-white" : "border-linha bg-superficie text-suave"}`}>
                  {d.r}
                </button>
              );
            })}
          </div>
        )}
        {tipo === "PERIODO" && (
          <div className="grid grid-cols-2 gap-3">
            <Campo rotulo="De"><input className="campo" type="date" id="gondola-de" value={de} onChange={(e) => setDe(e.target.value)} /></Campo>
            <Campo rotulo="Até"><input className="campo" type="date" id="gondola-ate" value={ate} min={de} onChange={(e) => setAte(e.target.value)} /></Campo>
          </div>
        )}
        <div className="grid grid-cols-2 gap-3">
          <Campo rotulo="Quantidade na gôndola" dica="Repor até chegar nesta quantidade.">
            <input className="campo mono" id="gondola-alvo" inputMode="decimal" required value={alvo} onChange={(e) => setAlvo(e.target.value)} />
          </Campo>
          <Campo rotulo="Ponto de reposição" opcional dica="Avisa quando baixar disto durante o dia.">
            <input className="campo mono" id="gondola-ponto" inputMode="decimal" value={ponto} onChange={(e) => setPonto(e.target.value)} />
          </Campo>
        </div>
        <div className="flex justify-end gap-2">
          <button type="button" className="btn btn-secundario" onClick={aoFechar}>Voltar</button>
          <button className="btn btn-primario" id="gondola-gravar" disabled={ocupado}>{ocupado ? "Gravando…" : "Gravar"}</button>
        </div>
      </form>
    </Modal>
  );
}

/** Quais locais são gôndolas: fica numa janela, porque a loja tem muitos locais e se marca isso uma vez só. */
function JanelaEscolher({ lista, aoMarcar, aoFechar }: {
  lista: g.LocalGondola[]; aoMarcar: (l: g.LocalGondola, sim: boolean) => void; aoFechar: () => void;
}) {
  const [busca, setBusca] = useState("");
  const termo = busca.trim().toUpperCase();
  const vistos = lista.filter((l) => !termo || l.nome.toUpperCase().includes(termo));
  return (
    <Modal titulo="Quais locais são gôndolas" aoFechar={aoFechar} largura="620px">
      <div className="flex flex-col gap-3">
        <p className="text-[14px] text-suave">
          Ligue os locais de exposição, de onde o cliente pega ou o PDV vende: geladeira, vitrine, balcão.
        </p>
        <input className="campo" placeholder="Procurar local…" value={busca} onChange={(e) => setBusca(e.target.value)}
               id="procurar-local-gondola" autoFocus />
        <ul className="grid max-h-[55vh] gap-x-4 overflow-y-auto sm:grid-cols-2" id="lista-locais-gondola">
          {vistos.map((l) => (
            <li key={l.id} data-local={l.id}>
              <label className="linha-interruptor justify-between border-b border-linha pr-1 text-[14.5px]">
                <span className={l.exposicao ? "font-semibold" : ""}>{l.nome}</span>
                <input type="checkbox" className="interruptor" data-exposicao={l.id} checked={l.exposicao}
                       onChange={(e) => aoMarcar(l, e.target.checked)} />
              </label>
            </li>
          ))}
          {!vistos.length && <li className="py-3 text-suave">Nenhum local com esse nome.</li>}
        </ul>
        <div className="flex justify-end">
          <button type="button" className="btn btn-primario" id="fechar-escolher-gondolas" onClick={aoFechar}>Pronto</button>
        </div>
      </div>
    </Modal>
  );
}

const isoDoDia = (iso: string) => new Date(iso + "T12:00").getDay() || 7;

/** O que vale num dia, como a API decide (`_VIGENTE`): sazonal > dia da semana > todo dia, um por produto. */
function vigentesNoDia(itens: g.ItemPlanograma[], data: string): g.ItemPlanograma[] {
  const peso: Record<g.Camada, number> = { PERIODO: 0, SEMANA: 1, FIXO: 2 };
  const valem = itens.filter((i) => i.tipo === "FIXO"
    || (i.tipo === "SEMANA" && (i.dias ?? []).includes(isoDoDia(data)))
    || (i.tipo === "PERIODO" && !!i.data_de && !!i.data_ate && i.data_de <= data && data <= i.data_ate));
  const por = new Map<number, g.ItemPlanograma>();
  for (const i of valem) {
    const ja = por.get(i.id_produto);
    if (!ja || peso[i.tipo] < peso[ja.tipo]) por.set(i.id_produto, i);
  }
  return [...por.values()].sort((a, b) => a.produto.localeCompare(b.produto));
}

export default function Gondolas() {
  const aviso = useAviso();
  const [lista, setLista] = useState<g.LocalGondola[] | null>(null);
  const [escolhida, setEscolhida] = useState<number | null>(null);
  const [planograma, setPlanograma] = useState<g.ItemPlanograma[] | null>(null);
  const [janela, setJanela] = useState<{ item: g.ItemPlanograma | null } | null>(null);
  const [escolhendo, setEscolhendo] = useState(false);
  const [visao, setVisao] = useState<"TUDO" | "DIA">("TUDO");
  const [diaVer, setDiaVer] = useState(g.hojeIso);
  const [erro, setErro] = useState("");

  const carregar = useCallback(async () => {
    try {
      const l = await g.locais();
      setLista(l);
      setEscolhida((a) => (a && l.some((x) => x.id === a && x.exposicao) ? a : l.find((x) => x.exposicao)?.id ?? null));
    } catch (e) {
      setErro(frase(e));
    }
  }, []);
  useEffect(() => { void carregar(); }, [carregar]);

  const carregarItens = useCallback(async (id: number) => {
    setPlanograma(null);
    try { setPlanograma(await g.itens(id)); } catch (e) { setErro(frase(e)); }
  }, []);
  useEffect(() => { if (escolhida) void carregarItens(escolhida); }, [escolhida, carregarItens]);

  async function configurar(l: g.LocalGondola, mudanca: Partial<{ exposicao: boolean; id_local_abastece: number | null; prioridade: number }>) {
    try {
      await g.configurarLocal(l.id, {
        exposicao: mudanca.exposicao ?? l.exposicao,
        id_local_abastece: mudanca.id_local_abastece !== undefined ? mudanca.id_local_abastece : l.id_local_abastece,
        prioridade: mudanca.prioridade ?? l.prioridade_gondola,
      });
      if (mudanca.exposicao) setEscolhida(l.id);
      await carregar();
    } catch (e) {
      aviso.erro(frase(e));
    }
  }

  async function tirar(i: g.ItemPlanograma) {
    try {
      await g.removerItem(i.id_local, i.id);
      if (escolhida) await carregarItens(escolhida);
      await carregar();
    } catch (e) {
      aviso.erro(frase(e));
    }
  }

  if (!lista) return erro ? <Aviso tipo="erro">{erro}</Aviso> : <Carregando />;
  const gondolas = lista.filter((l) => l.exposicao);
  const atual = gondolas.find((l) => l.id === escolhida) ?? null;
  const descreve = (i: g.ItemPlanograma) => i.tipo === "FIXO" ? "Todo dia"
    : i.tipo === "SEMANA" ? (i.dias ?? []).map((n) => g.DIAS.find((d) => d.n === n)?.r).join(" · ")
      : `${dia(i.data_de!)} a ${dia(i.data_ate!)}`;

  const linha = (i: g.ItemPlanograma, comCamada: boolean) => (
    <tr key={i.id} data-item-gondola={i.id}>
      <td>
        <span className="font-semibold">{i.produto}</span>
        {i.codigo && <span className="ml-2 text-[12.5px] text-suave">{i.codigo}</span>}
      </td>
      <td className="text-[13.5px]">
        {comCamada && <Etiqueta>{g.ROTULO_CAMADA[i.tipo]}</Etiqueta>}{" "}
        <span className={`${i.tipo === "SEMANA" ? "capitalize" : ""} text-suave`}>{descreve(i)}</span>
      </td>
      <td className="mono text-right">{qtd(i.quantidade_alvo)} {i.um_estoque}</td>
      <td className="mono text-right text-suave">{i.ponto_reposicao !== null ? qtd(i.ponto_reposicao) : "—"}</td>
      <td className="text-right whitespace-nowrap">
        <button type="button" className="link-acao" onClick={() => setJanela({ item: i })}>corrigir</button>{" "}
        <button type="button" className="link-acao link-acao-erro" data-acao="tirar" onClick={() => void tirar(i)}>tirar</button>
      </td>
    </tr>
  );
  const cabecalho = (
    <thead>
      <tr>
        <th>Produto</th><th>Quando</th><th style={{ textAlign: "right" }}>Na gôndola</th>
        <th style={{ textAlign: "right" }}>Repor no</th><th aria-label="ações" />
      </tr>
    </thead>
  );
  const doDia = planograma ? vigentesNoDia(planograma, diaVer) : [];
  // No celular a tabela de 5 colunas esconde os botões: lá cada item vira um cartão.
  const cartoes = (itens: g.ItemPlanograma[], comCamada: boolean) => (
    <ul className="flex flex-col gap-2 sm:hidden">
      {itens.map((i) => (
        <li key={i.id} className="rounded border border-linha p-3">
          <div className="flex items-start justify-between gap-2">
            <span className="font-semibold leading-tight">{i.produto}</span>
            <span className="mono shrink-0">{qtd(i.quantidade_alvo)} {i.um_estoque}</span>
          </div>
          <p className="mt-1 text-[13px] text-suave">
            {comCamada && <>{g.ROTULO_CAMADA[i.tipo]} · </>}
            <span className={i.tipo === "SEMANA" ? "capitalize" : ""}>{descreve(i)}</span>
            {i.ponto_reposicao !== null && <> · repor no {qtd(i.ponto_reposicao)}</>}
          </p>
          <div className="mt-2 flex gap-2">
            <button type="button" className="link-acao" onClick={() => setJanela({ item: i })}>corrigir</button>
            <button type="button" className="link-acao link-acao-erro" onClick={() => void tirar(i)}>tirar</button>
          </div>
        </li>
      ))}
    </ul>
  );

  return (
    <div className="flex flex-col gap-5">
      <CabecalhoTela caminho="Estoque" titulo={<>Gôndolas</>}
                     explica={<>Marque os locais de exposição (geladeira, vitrine, balcão) e monte o que fica em cada um. A venda
                       baixa da gôndola em que o produto está no dia; a Reposição mostra o que levar até ela.</>} />
      {erro && <Aviso tipo="erro">{erro}</Aviso>}

      {!gondolas.length ? (
        <section className="cartao flex flex-col items-center gap-3 p-8 text-center">
          <h2 className="text-[17px] font-bold">Nenhuma gôndola ainda</h2>
          <p className="max-w-[460px] text-[14.5px] text-suave">
            Comece dizendo quais locais de estoque são de exposição. Depois, monte o que fica em cada um.
          </p>
          <button type="button" className="btn btn-primario" id="escolher-gondolas" onClick={() => setEscolhendo(true)}>
            Escolher as gôndolas
          </button>
        </section>
      ) : (
        <>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap gap-1.5" role="tablist" aria-label="gôndolas" id="abas-gondolas">
              {gondolas.map((l) => (
                <button key={l.id} type="button" role="tab" aria-selected={l.id === escolhida} aria-pressed={l.id === escolhida}
                        data-aba-gondola={l.id} className="visao-grade" onClick={() => setEscolhida(l.id)}>
                  {l.nome} <span className="contador-grade">{l.itens}</span>
                </button>
              ))}
            </div>
            <button type="button" className="btn btn-secundario btn-pequeno" id="escolher-gondolas" onClick={() => setEscolhendo(true)}>
              Escolher as gôndolas
            </button>
          </div>

          {atual && (
            <section className="cartao flex flex-col gap-4 p-5" aria-label="planograma">
              <div className="flex flex-wrap items-end justify-between gap-4 border-b border-linha pb-4">
                <div className="grid w-full grid-cols-[minmax(0,1fr)_96px] items-end gap-3 sm:flex sm:w-auto sm:flex-wrap sm:gap-4">
                  <h2 className="col-span-2 mr-2 self-center text-[19px] font-bold">{atual.nome}</h2>
                  <label className="text-[13px] sm:w-[240px]">
                    <span className="text-suave">Abastecida por</span>
                    <select className="campo mt-0.5" data-abastece={atual.id} value={atual.id_local_abastece ?? ""}
                            onChange={(e) => void configurar(atual, { id_local_abastece: e.target.value ? Number(e.target.value) : null })}>
                      <option value="">— escolher —</option>
                      {lista.filter((o) => !o.exposicao).map((o) => <option key={o.id} value={o.id}>{o.nome}</option>)}
                    </select>
                  </label>
                  <label className="text-[13px] sm:w-[110px]" title="Produto em duas gôndolas no mesmo dia: a venda baixa da de menor número.">
                    <span className="text-suave">Prioridade</span>
                    <input key={`${atual.id}-${atual.prioridade_gondola}`} className="campo mono mt-0.5" type="number" min={1} max={999}
                           defaultValue={atual.prioridade_gondola} data-prioridade={atual.id}
                           onBlur={(e) => Number(e.target.value) !== atual.prioridade_gondola
                             && void configurar(atual, { prioridade: Number(e.target.value) || 100 })} />
                  </label>
                </div>
                <button type="button" className="btn btn-primario" id="incluir-item-gondola"
                        onClick={() => setJanela({ item: null })}>Incluir produto</button>
              </div>

              <div className="flex flex-wrap items-center gap-3">
                <div className="seg-grade" role="group" aria-label="ver">
                  <button type="button" aria-pressed={visao === "TUDO"} onClick={() => setVisao("TUDO")} id="ver-tudo">
                    Tudo o que está montado
                  </button>
                  <button type="button" aria-pressed={visao === "DIA"} onClick={() => setVisao("DIA")} id="ver-dia">
                    Como fica num dia
                  </button>
                </div>
                {visao === "DIA" && (
                  <input type="date" className="campo w-auto" id="dia-ver" value={diaVer}
                         onChange={(e) => e.target.value && setDiaVer(e.target.value)} />
                )}
              </div>

              {!planograma ? <Carregando /> : !planograma.length ? (
                <Vazio>Nenhum produto nesta gôndola ainda. Use “Incluir produto”.</Vazio>
              ) : visao === "DIA" ? (
                !doDia.length ? <Vazio>Nada nesta gôndola em {dia(diaVer)}.</Vazio> : (<>
                  {cartoes(doDia, true)}
                  <div className="hidden overflow-x-auto sm:block">
                    <table className="tabela" id="planograma-do-dia">
                      {cabecalho}
                      <tbody>{doDia.map((i) => linha(i, true))}</tbody>
                    </table>
                  </div>
                </>)
              ) : (<>
                <div className="flex flex-col gap-3 sm:hidden">
                  {(Object.keys(g.ROTULO_CAMADA) as g.Camada[]).map((camada) => {
                    const da = planograma.filter((i) => i.tipo === camada);
                    return !da.length ? null : (
                      <div key={camada}>
                        <h3 className="mb-1.5 text-[13px] font-semibold text-suave">{g.ROTULO_CAMADA[camada]} ({da.length})</h3>
                        {cartoes(da, false)}
                      </div>
                    );
                  })}
                </div>
                <div className="hidden overflow-x-auto sm:block">
                  <table className="tabela">
                    {cabecalho}
                    {(Object.keys(g.ROTULO_CAMADA) as g.Camada[]).map((camada) => {
                      const da = planograma.filter((i) => i.tipo === camada);
                      if (!da.length) return null;
                      return (
                        <tbody key={camada} data-secao-camada={camada}>
                          <tr>
                            <th colSpan={5} className="bg-superficie2 text-left text-[13px]">
                              {g.ROTULO_CAMADA[camada]} <span className="contador-grade">{da.length}</span>
                            </th>
                          </tr>
                          {da.map((i) => linha(i, false))}
                        </tbody>
                      );
                    })}
                  </table>
                </div>
              </>)}
              <p className="text-[13px] text-suave">
                Produto em mais de uma camada: num dia vale a mais específica (sazonal, depois o dia da semana, depois todo
                dia). Use “Como fica num dia” para conferir.
              </p>
            </section>
          )}
        </>
      )}

      {escolhendo && (
        <JanelaEscolher lista={lista} aoFechar={() => setEscolhendo(false)}
                        aoMarcar={(l, sim) => void configurar(l, { exposicao: sim })} />
      )}
      {janela && atual && (
        <JanelaItem idLocal={atual.id} item={janela.item} aoFechar={() => setJanela(null)}
                    aoGravar={() => { setJanela(null); void carregarItens(atual.id); void carregar(); aviso.sucesso("Planograma gravado."); }} />
      )}
    </div>
  );
}
