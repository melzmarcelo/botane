"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";

import AtalhosDeData from "@/components/atalhos-de-data";
import { useAviso } from "@/components/aviso-flutuante";
import FiltrosRecolhidos from "@/components/filtros-recolhidos";
import CabecalhoTela from "@/components/cabecalho-tela";
import EscolhaDeLojas from "@/components/escolha-de-lojas";
import BotaoExportar from "@/components/exportar";
import { Aviso, Carregando, Cartao, Confirmacao, Etiqueta, Vazio } from "@/components/ui";
import {
  cancelarTitulos, estornarTitulos, listarTitulos, resumoReceber,
  type ResumoReceber, type SituacaoReceber, type TituloReceber,
} from "@/lib/contas-receber";
import { useEstadoNaUrl } from "@/lib/estado-na-url";
import { reais } from "@/lib/numeros";
import { useSessao } from "@/lib/sessao";

import { JanelaReceber, JanelaTitulo } from "./janelas";

/**
 * Contas a receber GERAL (217, etapa 2 do estudo de pedidos — decisão 1 do dono, 14/12/2026): os títulos que os
 * pedidos geram por parcela (sinal, restante, total, faturado) e os lançados à mão.
 * ⚠️ O consumo da equipe (lotes por pessoa) continua na tela dele, `/receber`.
 * ⚠️ Ver pode ser de outra loja ou da rede; receber, estornar, corrigir e cancelar só na loja do seletor.
 */
const ABAS: { v: SituacaoReceber; r: string }[] = [
  { v: "abertos", r: "A receber" }, { v: "vencidos", r: "Vencidos" }, { v: "hoje", r: "Vence hoje" },
  { v: "recebidos", r: "Recebidos" }, { v: "cancelados", r: "Cancelados" }, { v: "todos", r: "Todos" },
];
const dataBr = (d: string | null) => (d ? d.split("-").reverse().join("/") : "—");

function Numero({ rotulo, valor, sub, tom }: { rotulo: string; valor: string; sub?: string; tom?: "alerta" | "erro" }) {
  return (
    <div className="min-w-0" data-numero-receber={rotulo}>
      <p className="rotulo">{rotulo}</p>
      <p className={`mono mt-1 text-[20px] font-bold leading-none ${tom === "erro" ? "text-erro" : tom === "alerta" ? "text-alerta" : ""}`}>{valor}</p>
      {sub && <p className="mt-1 text-[12.5px] text-suave">{sub}</p>}
    </div>
  );
}

export default function PaginaContasReceber() {
  const { pode, unidade } = useSessao();
  const aviso = useAviso();
  const podeBaixar = pode("financeiro.receber_baixar");
  const [aba, setAba] = useEstadoNaUrl<string>("aba", "abertos", { atraso: 0 });
  const [busca, setBusca] = useEstadoNaUrl<string>("busca", "");
  const [origem, setOrigem] = useEstadoNaUrl<string>("origem", "", { atraso: 0 });
  const [de, setDe] = useEstadoNaUrl<string>("de", "", { atraso: 0 });
  const [ate, setAte] = useEstadoNaUrl<string>("ate", "", { atraso: 0 });
  const [lojas, setLojas] = useEstadoNaUrl<string>("lojas", "", { atraso: 0 });
  const abaAtual = (ABAS.some((a) => a.v === aba) ? aba : "abertos") as SituacaoReceber;
  const [lista, setLista] = useState<TituloReceber[] | null>(null);
  const [totais, setTotais] = useState<{ n: number; valor: number } | null>(null);
  const [resumo, setResumo] = useState<ResumoReceber | null>(null);
  const [erro, setErro] = useState("");
  const [marcados, setMarcados] = useState<Set<number>>(new Set());
  const [janela, setJanela] = useState<{ tipo: "novo" } | { tipo: "corrigir"; t: TituloReceber }
    | { tipo: "receber"; ts: TituloReceber[] } | null>(null);
  const [confirmar, setConfirmar] = useState<{ acao: "estornar" | "cancelar"; t: TituloReceber } | null>(null);
  const ultimo = useRef(0);

  const carregar = useCallback(async () => {
    const pedido = ++ultimo.current;
    setErro("");
    try {
      const q = new URLSearchParams({ situacao: abaAtual, limite: "500" });
      if (de) q.set("de", de);
      if (ate) q.set("ate", ate);
      if (origem) q.set("origem", origem);
      if (busca.trim()) q.set("busca", busca.trim());
      if (lojas) q.set("lojas", lojas);
      const [l, r] = await Promise.all([listarTitulos(q), resumoReceber(lojas)]);
      if (pedido !== ultimo.current) return;
      setLista(l.itens);
      setTotais(l.totais);
      setResumo(r);
      setMarcados(new Set());
    } catch (e) {
      if (pedido !== ultimo.current) return;
      setLista([]);
      setErro(e instanceof Error ? e.message : "Falha ao carregar o contas a receber");
    }
  }, [abaAtual, de, ate, origem, busca, lojas, unidade]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { void carregar(); }, [carregar]);

  const fechar = (m?: string) => { setJanela(null); if (m) { aviso.sucesso(m); void carregar(); } };
  const selecionados = (lista ?? []).filter((t) => marcados.has(t.id));
  const alternar = (id: number) => setMarcados((s) => { const n = new Set(s); if (n.has(id)) n.delete(id); else n.add(id); return n; });

  async function executar() {
    if (!confirmar) return;
    try {
      const r = confirmar.acao === "estornar"
        ? await estornarTitulos([confirmar.t.id])
        : await cancelarTitulos([confirmar.t.id], "cancelado no contas a receber");
      aviso.sucesso(r.message);
      void carregar();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível");
    }
    setConfirmar(null);
  }

  return (
    <div className="flex flex-col gap-6">
      <CabecalhoTela caminho="Financeiro" titulo="Contas a receber"
                     explica={<>O que a casa tem a receber: as partes de cada pedido (o sinal, o restante na entrega,
                       o faturado) e o que for lançado à mão. Receber aqui ou no próprio pedido dá no mesmo. O consumo
                       da equipe continua em <Link className="link-acao" href="/receber">Consumo da equipe</Link>.</>}
                     acoes={<div className="flex flex-wrap gap-2">
                       {podeBaixar && <button type="button" className="btn btn-primario" id="receber-novo"
                                              onClick={() => setJanela({ tipo: "novo" })}>Novo título</button>}
                       <BotaoExportar relatorio="contas-receber" iniciais={{ lojas }} />
                     </div>} />
      <EscolhaDeLojas valor={lojas} aoMudar={setLojas} />

      {resumo && (
        <Cartao>
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-5" id="receber-resumo">
            <Numero rotulo="Vencido" valor={reais(resumo.vencido)} sub={`${resumo.n_vencido} título(s)`} tom={resumo.n_vencido ? "erro" : undefined} />
            <Numero rotulo="Vence hoje" valor={reais(resumo.hoje)} sub={`${resumo.n_hoje} título(s)`} tom={resumo.n_hoje ? "alerta" : undefined} />
            <Numero rotulo="Próximos 7 dias" valor={reais(resumo.semana)} />
            <Numero rotulo="Tudo a receber" valor={reais(resumo.aberto)} sub={`${resumo.n_aberto} título(s)`} />
            <Numero rotulo="Recebido no mês" valor={reais(resumo.recebido_mes)} />
          </div>
        </Cartao>
      )}
      {erro && <Aviso tipo="erro">{erro}</Aviso>}

      <Cartao>
        {/* 🔑 Etapa 3 do celular: abas numa fileira que rola; origem e datas em "Filtros". */}
        <div className="faixa-filtros">
          {ABAS.map((a) => (
            <button key={a.v} type="button" data-aba-receber={a.v}
                    className={`btn ${abaAtual === a.v ? "btn-primario" : "btn-secundario"}`} onClick={() => setAba(a.v)}>{a.r}</button>
          ))}
        </div>
        <div className="mt-3 flex flex-wrap items-center gap-2 text-[13.5px]">
          <div className="w-full sm:w-56">
            <input className="campo py-1.5" id="receber-busca" placeholder="cliente, descrição ou nº do pedido"
                   aria-label="buscar" value={busca} onChange={(e) => setBusca(e.target.value)} />
          </div>
          <FiltrosRecolhidos ativos={origem ? 1 : 0}>
          <select className="campo py-1.5" style={{ width: "auto" }} aria-label="origem" value={origem}
                  onChange={(e) => setOrigem(e.target.value)}>
            <option value="">pedidos e lançados</option>
            <option value="PEDIDO">só pedidos</option>
            <option value="MANUAL">só lançados à mão</option>
          </select>
          <AtalhosDeData prefixo="receber-data" de={de} ate={ate} aoMudar={(d, a) => { setDe(d); setAte(a); }} />
          <span className="text-suave">{abaAtual === "recebidos" ? "recebidos de" : "vencendo de"}</span>
          <input type="date" className="campo py-1" style={{ width: "auto" }} aria-label="de" value={de} onChange={(e) => setDe(e.target.value)} />
          <span className="text-suave">até</span>
          <input type="date" className="campo py-1" style={{ width: "auto" }} aria-label="até" value={ate} onChange={(e) => setAte(e.target.value)} />
          </FiltrosRecolhidos>
        </div>
        {totais && <p className="mt-3 text-[13.5px]" id="receber-totais">{totais.n} título(s) · <b>{reais(totais.valor)}</b></p>}
        {selecionados.length > 0 && (
          <div className="mt-3 flex flex-wrap items-center gap-2 rounded-lg bg-erva-claro/60 px-3 py-2">
            <span className="text-[13.5px]">{selecionados.length} selecionado(s) · <b>{reais(selecionados.reduce((s, t) => s + t.valor, 0))}</b></span>
            <button type="button" className="btn btn-primario btn-pequeno" id="receber-selecionados"
                    onClick={() => setJanela({ tipo: "receber", ts: selecionados })}>Receber</button>
          </div>
        )}

        {!lista ? <Carregando /> : lista.length === 0 ? <Vazio>Nada aqui.</Vazio> : (
          <ul className="mt-2 divide-y divide-linha" id="receber-lista">
            {lista.map((t) => {
              const daqui = t.id_unidade === unidade;
              return (
                <li key={t.id} data-titulo={t.id} className="flex flex-wrap items-center gap-x-3 gap-y-2 py-3">
                  {daqui && podeBaixar && t.situacao === "ABERTO" && (
                    <input type="checkbox" className="h-5 w-5" aria-label={`selecionar título ${t.id}`}
                           checked={marcados.has(t.id)} onChange={() => alternar(t.id)} />
                  )}
                  <div className="min-w-[12rem] flex-1">
                    <p className="font-semibold">{lojas && <span className="mr-2 text-suave">{t.loja} ·</span>}
                      {t.cliente ?? "—"} <span className="font-normal text-suave">· </span>
                      {t.id_pedido
                        ? <Link className="link-acao font-normal" href={`/pedidos/${t.id_pedido}`}>{t.descricao}</Link>
                        : <span className="font-normal">{t.descricao}</span>}
                    </p>
                    <p className="text-[12.5px] text-suave">
                      {t.situacao === "RECEBIDO"
                        ? <>recebido em {dataBr(t.recebido_em)}{t.forma_rotulo ? ` (${t.forma_rotulo})` : ""}{t.recebido_por_nome ? ` por ${t.recebido_por_nome}` : ""}</>
                        : t.situacao === "CANCELADO" ? <>cancelado{t.motivo_cancelamento ? ` — ${t.motivo_cancelamento}` : ""}</>
                        : <>vence {dataBr(t.vencimento)}{t.forma_prevista_rotulo ? ` · ${t.forma_prevista_rotulo}` : ""}</>}
                      {t.observacao ? ` · ${t.observacao}` : ""}
                    </p>
                  </div>
                  {t.vencido && <Etiqueta cor="alerta">vencido</Etiqueta>}
                  <span className="mono font-semibold">{reais(t.valor)}</span>
                  {!daqui ? <span className="text-[12px] text-suave">para agir, troque o seletor para {t.loja}</span> : podeBaixar && (
                    <span className="flex flex-wrap gap-1">
                      {t.situacao === "ABERTO" && <>
                        <button type="button" className="btn btn-secundario btn-pequeno" data-acao="receber"
                                onClick={() => setJanela({ tipo: "receber", ts: [t] })}>Receber</button>
                        <button type="button" className="btn btn-terciario btn-pequeno" data-acao="corrigir"
                                onClick={() => setJanela({ tipo: "corrigir", t })}>Corrigir</button>
                        {t.origem === "MANUAL" && <button type="button" className="btn btn-terciario btn-pequeno" data-acao="cancelar"
                                                          onClick={() => setConfirmar({ acao: "cancelar", t })}>Cancelar</button>}
                      </>}
                      {t.situacao === "RECEBIDO" && <button type="button" className="btn btn-terciario btn-pequeno" data-acao="estornar"
                                                            onClick={() => setConfirmar({ acao: "estornar", t })}>Estornar</button>}
                    </span>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </Cartao>

      {janela?.tipo === "novo" && <JanelaTitulo aoFechar={() => fechar()} aoFeito={fechar} />}
      {janela?.tipo === "corrigir" && <JanelaTitulo titulo={janela.t} aoFechar={() => fechar()} aoFeito={fechar} />}
      {janela?.tipo === "receber" && <JanelaReceber titulos={janela.ts} aoFechar={() => fechar()} aoFeito={fechar} />}
      {confirmar && (
        <Confirmacao titulo={confirmar.acao === "estornar" ? "Estornar o recebimento?" : "Cancelar o título?"}
                     perigo={confirmar.acao === "cancelar"} rotuloConfirmar={confirmar.acao === "estornar" ? "Estornar" : "Cancelar título"}
                     rotuloCancelar="Voltar" aoConfirmar={() => void executar()} aoCancelar={() => setConfirmar(null)}>
          {confirmar.acao === "estornar"
            ? <>“{confirmar.t.descricao}” volta a ficar a receber ({reais(confirmar.t.valor)}). O pedido, se houver, deixa de constar como pago.</>
            : <>“{confirmar.t.descricao}” ({reais(confirmar.t.valor)}) sai do contas a receber.</>}
        </Confirmacao>
      )}
    </div>
  );
}
