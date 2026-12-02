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
import BuscaCadastro from "@/components/busca-cadastro";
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
                         aoEscolher={(i) => setProduto(i ? { id: i.id, rotulo: i.codigo ? `${i.codigo} · ${i.nome}` : i.nome } : null)} />
        </Campo>
        <div role="radiogroup" aria-label="quando" className="flex flex-wrap gap-2">
          {(Object.keys(g.ROTULO_CAMADA) as g.Camada[]).map((t) => (
            <button key={t} type="button" data-camada={t} aria-pressed={tipo === t} onClick={() => setTipo(t)}
                    className={`btn ${tipo === t ? "btn-primario" : "btn-secundario"}`}>{g.ROTULO_CAMADA[t]}</button>
          ))}
        </div>
        {tipo === "SEMANA" && (
          <div className="flex flex-wrap gap-2" aria-label="dias da semana">
            {g.DIAS.map((d) => (
              <label key={d.n} className="flex items-center gap-1.5 rounded border border-linha px-2 py-1">
                <input type="checkbox" data-dia={d.n} checked={dias.includes(d.n)}
                       onChange={(e) => setDias((a) => (e.target.checked ? [...a, d.n] : a.filter((x) => x !== d.n)))} />
                {d.r}
              </label>
            ))}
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

export default function Gondolas() {
  const aviso = useAviso();
  const [lista, setLista] = useState<g.LocalGondola[] | null>(null);
  const [escolhida, setEscolhida] = useState<number | null>(null);
  const [planograma, setPlanograma] = useState<g.ItemPlanograma[] | null>(null);
  const [janela, setJanela] = useState<{ item: g.ItemPlanograma | null } | null>(null);
  const [erro, setErro] = useState("");

  const carregar = useCallback(async () => {
    try {
      const l = await g.locais();
      setLista(l);
      setEscolhida((a) => a ?? l.find((x) => x.exposicao)?.id ?? null);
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
      await carregar();
      if (mudanca.exposicao) setEscolhida(l.id);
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
  const atual = lista.find((l) => l.id === escolhida && l.exposicao) ?? null;
  const descreve = (i: g.ItemPlanograma) => i.tipo === "FIXO" ? "todo dia"
    : i.tipo === "SEMANA" ? (i.dias ?? []).map((n) => g.DIAS.find((d) => d.n === n)?.r).join(", ")
      : `${dia(i.data_de!)} a ${dia(i.data_ate!)}`;

  return (
    <div className="flex flex-col gap-6">
      <CabecalhoTela caminho="Estoque" titulo={<>Gôndolas</>}
                     explica={<>Marque os locais de exposição (geladeira, vitrine, balcão) e monte o que fica em cada um. A venda
                       baixa da gôndola em que o produto está no dia; a Reposição mostra o que levar até ela.</>} />
      {erro && <Aviso tipo="erro">{erro}</Aviso>}
      <div className="grid items-start gap-6 lg:grid-cols-[360px_minmax(0,1fr)]">
        <section className="cartao flex flex-col gap-3 p-4" aria-label="locais">
          <h2 className="text-[16px] font-bold">Locais de estoque</h2>
          <ul className="flex flex-col gap-2" id="lista-locais-gondola">
            {lista.map((l) => (
              <li key={l.id} data-local={l.id}
                  className={`rounded border p-2.5 ${l.exposicao && l.id === escolhida ? "border-erva bg-superficie2" : "border-linha"}`}>
                <div className="flex items-center justify-between gap-2">
                  <label className="flex items-center gap-2 font-semibold">
                    <input type="checkbox" data-exposicao={l.id} checked={l.exposicao}
                           onChange={(e) => void configurar(l, { exposicao: e.target.checked })} />
                    {l.nome}
                  </label>
                  {l.exposicao && (
                    <button type="button" className="link-acao text-[13px]" onClick={() => setEscolhida(l.id)}>
                      {l.itens} {l.itens === 1 ? "item" : "itens"}
                    </button>
                  )}
                </div>
                {l.exposicao && (
                  <div className="mt-2 grid grid-cols-[minmax(0,1fr)_80px] gap-2 text-[13px]">
                    <label>
                      <span className="text-suave">Abastecida por</span>
                      <select className="campo mt-0.5" data-abastece={l.id} value={l.id_local_abastece ?? ""}
                              onChange={(e) => void configurar(l, { id_local_abastece: e.target.value ? Number(e.target.value) : null })}>
                        <option value="">—</option>
                        {lista.filter((o) => o.id !== l.id && !o.exposicao).map((o) => <option key={o.id} value={o.id}>{o.nome}</option>)}
                      </select>
                    </label>
                    <label title="Produto em duas gôndolas no mesmo dia: a venda baixa da de menor número.">
                      <span className="text-suave">Prioridade</span>
                      <input className="campo mono mt-0.5" type="number" min={1} max={999} defaultValue={l.prioridade_gondola}
                             onBlur={(e) => Number(e.target.value) !== l.prioridade_gondola
                               && void configurar(l, { prioridade: Number(e.target.value) || 100 })} />
                    </label>
                  </div>
                )}
              </li>
            ))}
          </ul>
        </section>

        <section className="cartao flex flex-col gap-4 p-4" aria-label="planograma">
          {!gondolas.length ? (
            <Vazio>Marque ao lado os locais que são gôndolas (de exposição).</Vazio>
          ) : !atual ? (
            <Vazio>Escolha uma gôndola ao lado.</Vazio>
          ) : (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-[17px] font-bold">{atual.nome}</h2>
                <button type="button" className="btn btn-primario" id="incluir-item-gondola"
                        onClick={() => setJanela({ item: null })}>Incluir produto</button>
              </div>
              {!planograma ? <Carregando /> : !planograma.length ? (
                <Vazio>Nenhum produto nesta gôndola ainda.</Vazio>
              ) : (
                (Object.keys(g.ROTULO_CAMADA) as g.Camada[]).map((camada) => {
                  const da = planograma.filter((i) => i.tipo === camada);
                  if (!da.length) return null;
                  return (
                    <div key={camada} data-secao-camada={camada}>
                      <h3 className="mb-1.5 text-[14px] font-semibold text-suave">{g.ROTULO_CAMADA[camada]}</h3>
                      <ul className="flex flex-col divide-y divide-linha rounded border border-linha">
                        {da.map((i) => (
                          <li key={i.id} data-item-gondola={i.id} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2">
                            <span className="min-w-0">
                              <b>{i.produto}</b>
                              <span className="ml-2 text-[13px] text-suave">{descreve(i)}</span>
                            </span>
                            <span className="flex items-center gap-3 text-[13.5px]">
                              <span className="mono">{qtd(i.quantidade_alvo)} {i.um_estoque}</span>
                              {i.ponto_reposicao !== null && <Etiqueta>repor no {qtd(i.ponto_reposicao)}</Etiqueta>}
                              <button type="button" className="link-acao" onClick={() => setJanela({ item: i })}>corrigir</button>
                              <button type="button" className="link-acao" data-acao="tirar" onClick={() => void tirar(i)}>tirar</button>
                            </span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  );
                })
              )}
              <p className="text-[13px] text-suave">
                Num dia, vale a camada mais específica do produto: sazonal, depois o dia da semana, depois todo dia.
              </p>
            </>
          )}
        </section>
      </div>
      {janela && atual && (
        <JanelaItem idLocal={atual.id} item={janela.item} aoFechar={() => setJanela(null)}
                    aoGravar={() => { setJanela(null); void carregarItens(atual.id); void carregar(); aviso.sucesso("Planograma gravado."); }} />
      )}
    </div>
  );
}
