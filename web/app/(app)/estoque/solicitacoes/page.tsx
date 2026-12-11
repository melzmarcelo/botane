"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import CabecalhoTela from "@/components/cabecalho-tela";
import BotaoExportar from "@/components/exportar";
import { Paginacao, usePaginacao } from "@/components/paginacao";
import { Aviso, Campo, Carregando, Confirmacao, Etiqueta, Vazio } from "@/components/ui";
import { useEstadoNaUrl } from "@/lib/estado-na-url";
import { qtd } from "@/lib/numeros";
import { useSessao } from "@/lib/sessao";
import {
  cancelarSolicitados,
  interpretarListaSolicitada,
  opcoesDoProdutoSolicitado,
  pedirLoteSolicitado,
  gerarOrdemDeCompra,
  ItemSolicitado,
  listarSolicitados,
  Loja,
  opcoesSolicitados,
  Resumo,
  resumoSolicitados,
  SituacaoSolicitado,
  SITUACOES,
  URGENCIAS_SOLIC,
} from "@/lib/solicitados";

import PedidoPorLista, { type DestinoDaLista } from "../../compras/ordens/por-lista";
import FormSolicitar from "./partes/form-solicitar";
import JanelaRemessa from "./partes/janela-remessa";
import ListaRemessas from "./partes/lista-remessas";

/**
 * Estoque ▸ Transferência ▸ Solicitação — TUDO numa tela (209, 11/12/2026, pedido do dono).
 *
 * 🔑 "Tudo na tela de solicitação, remessa vira um status … não criar uma solicitação, e sim uma lista de produtos
 * solicitados, onde todos estes itens podem entrar em uma remessa." Abas: Solicitados · Aguardando compra · Remessas
 * · Recebidos · Cancelados. Quem PEDE inclui pelo quadro (o mesmo da ordem de compra); quem ATENDE marca os itens e
 * dá o destino: gerar remessa (inteira, a mais ou a menos — o restante vai para a ordem de compra ou fica
 * solicitado) ou gerar ordem de compra. A remessa nasce programada, com a data para envio; abre-se, imprime-se,
 * envia-se e a loja que pede a recebe pela página dela (`/transferencias/[id]`).
 * ⚠️ A loja do seletor do topo vê os dois lados: o que ela pediu e o que pediram a ela.
 */

type Aba = SituacaoSolicitado | "REMESSAS";
const ABAS: { id: Aba; nome: string; frase: string }[] = [
  { id: "SOLICITADO", nome: "Solicitados", frase: "Pedidos que ainda esperam destino: remessa ou ordem de compra." },
  { id: "AGUARDANDO_COMPRA", nome: "Aguardando compra", frase: "Foram para a ordem de compra de quem atende. Comprados, voltam para Solicitados." },
  { id: "REMESSAS", nome: "Remessas", frase: "Remessas programadas e a caminho. Abra para imprimir, enviar ou receber." },
  { id: "RECEBIDO", nome: "Recebidos", frase: "Chegaram na loja que pediu." },
  { id: "CANCELADO", nome: "Cancelados", frase: "Desistências e recusas, com o motivo." },
];

const quando = (iso: string) =>
  new Date(iso).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });

export default function PaginaSolicitacoes() {
  const aviso = useAviso();
  const { unidade: minhaLoja, pode } = useSessao();
  const [aba, setAba] = useEstadoNaUrl<string>("aba", "SOLICITADO", { atraso: 0 });
  const [busca, setBusca] = useEstadoNaUrl<string>("busca", "");
  const [outra, setOutra] = useEstadoNaUrl<string>("loja", "", { atraso: 0 });
  const abaAtual = (ABAS.find((a) => a.id === aba)?.id ?? "SOLICITADO") as Aba;
  const [lojas, setLojas] = useState<Loja[]>([]);
  const [lista, setLista] = useState<ItemSolicitado[] | null>(null);
  const [resumo, setResumo] = useState<Resumo | null>(null);
  const [erro, setErro] = useState("");
  const [marcados, setMarcados] = useState<Set<number>>(new Set());
  const [remessaDe, setRemessaDe] = useState<number[] | null>(null);
  const [cancelando, setCancelando] = useState<number[] | null>(null);
  const [motivo, setMotivo] = useState("");
  const [ordemDe, setOrdemDe] = useState<number[] | null>(null);
  const [ocupado, setOcupado] = useState(false);
  const pag = usePaginacao("solicitados", { filtros: [aba, busca, outra] });
  // 🔑 (11/12/2026, pedido do dono) "No padrão da ordem de compra, permitir o lançamento Por lista": o mesmo
  // seletor "Por lista / Um item por vez" e o mesmo componente, apontado para cá.
  const [modo, setModo] = useEstadoNaUrl<string>("modo", "lista", { atraso: 0 });
  const porLista = modo !== "item";
  const [lojaLista, setLojaLista] = useState<number | null>(null);
  const lojaDaLista = lojas.find((l) => l.id === lojaLista) ?? lojas[0];
  const podePedir = pode("estoque.solicitar");
  const podeAtender = pode("estoque.transferencias");

  useEffect(() => {
    opcoesSolicitados().then((o) => setLojas(o.fornecedoras)).catch(() => setLojas([]));
  }, []);

  const carregar = useCallback(async () => {
    resumoSolicitados().then(setResumo).catch(() => undefined);
    if (abaAtual === "REMESSAS" || !pag.pronto) return;
    setLista(null);
    try {
      const r = await listarSolicitados([abaAtual], { ...pag.parametros, busca: busca.trim(), outra_loja: outra });
      setLista(r.itens);
      pag.setTotal(r.total);
      setErro("");
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Falha ao carregar");
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [abaAtual, busca, outra, pag.pronto, pag.offset, pag.porPagina, minhaLoja]);

  useEffect(() => {
    setMarcados(new Set());
    void carregar();
  }, [carregar]);

  const selecionados = (lista ?? []).filter((i) => marcados.has(i.id));
  const todosMeus = selecionados.length > 0 && selecionados.every((i) => i.id_unidade_fornecedora === minhaLoja);
  const comCaixinha = abaAtual === "SOLICITADO" || abaAtual === "AGUARDANDO_COMPRA";

  async function cancelar() {
    if (!cancelando) return;
    setOcupado(true);
    try {
      aviso.sucesso((await cancelarSolicitados(cancelando, motivo.trim() || null)).message);
      setCancelando(null);
      setMotivo("");
      void carregar();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível cancelar");
    } finally {
      setOcupado(false);
    }
  }

  async function paraOrdem() {
    if (!ordemDe) return;
    setOcupado(true);
    try {
      aviso.sucesso((await gerarOrdemDeCompra(ordemDe)).message);
      setOrdemDe(null);
      void carregar();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível gerar a ordem de compra");
    } finally {
      setOcupado(false);
    }
  }

  const destinoLista = useMemo<DestinoDaLista>(() => ({
    filtro: "controla_estoque=true",
    rascunho: "botane.solicitacao-por-lista",
    interpretar: interpretarListaSolicitada,
    opcoes: async (id) => {
      const o = await opcoesDoProdutoSolicitado(id);
      return { unidades: [o.um], um: o.um };
    },
    gerar: (itens, apelidos) =>
      pedirLoteSolicitado({ itens, apelidos, id_unidade_fornecedora: lojaDaLista?.id ?? null }),
    pronto: (n) => `Tudo certo: ${n === 1 ? "1 produto vai" : `${n} produtos vão`} para Solicitados${lojaDaLista ? `, pedidos a ${lojaDaLista.nome}` : ""}.`,
    rotuloGerar: "Enviar pedidos",
  }), [lojaDaLista]);

  const contagem = (a: Aba) =>
    !resumo ? null : a === "REMESSAS" ? resumo.remessas : a === "SOLICITADO" || a === "AGUARDANDO_COMPRA" ? resumo[a] : null;

  return (
    <div className="flex flex-col gap-6">
      <CabecalhoTela
        caminho="Estoque › Transferência"
        titulo="Solicitação entre lojas"
        explica={<span id="solic-explica">
          Uma loja pede os produtos; a loja que atende dá o destino de cada um: <strong className="text-tinta">remessa</strong>{" "}
          (a quantidade pedida, mais ou menos — o restante vai para a ordem de compra ou fica pedido) ou{" "}
          <strong className="text-tinta">ordem de compra</strong> (comprado, volta para Solicitados). A remessa nasce
          programada, com a data para envio; o estoque só anda quando a loja que pediu receber.
        </span>}
        acoes={
          <BotaoExportar relatorio="solicitados" rotulo="Imprimir solicitados"
                         iniciais={{ situacao_solicitado: [abaAtual === "REMESSAS" ? "EM_REMESSA" : abaAtual],
                                     ...(outra ? { outra_loja: outra } : {}) }} />
        }
      />

      {erro && <Aviso tipo="erro">{erro}</Aviso>}

      {podePedir && (
        <section className="cartao p-5">
          {!lojas.length ? <p className="text-suave">Não há outra loja ativa para pedir.</p> : (
            <div className="flex flex-col gap-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div role="group" aria-label="Jeito de pedir" id="solic-modo"
                     className="flex w-fit gap-1 rounded-lg border border-linha bg-superficie p-1">
                  <button type="button" id="solic-modo-lista" aria-pressed={porLista}
                          className={`btn ${porLista ? "btn-primario" : "border-transparent bg-transparent"}`}
                          onClick={() => setModo("lista")}>Por lista</button>
                  <button type="button" id="solic-modo-item" aria-pressed={!porLista}
                          className={`btn ${!porLista ? "btn-primario" : "border-transparent bg-transparent"}`}
                          onClick={() => setModo("item")}>Um item por vez</button>
                </div>
                {porLista && lojas.length > 1 && (
                  <label className="flex items-center gap-2 text-[14px]">
                    <span className="text-suave">Pedir a</span>
                    <select className="campo py-1.5" id="solic-lista-fornecedora" style={{ width: "auto" }}
                            value={lojaDaLista?.id ?? ""} onChange={(e) => setLojaLista(Number(e.target.value))}>
                      {lojas.map((l) => <option key={l.id} value={l.id}>{l.nome}{l.matriz ? " (matriz)" : ""}</option>)}
                    </select>
                  </label>
                )}
                {porLista && lojas.length === 1 && (
                  <p className="text-[14px] text-suave">Pedido a <strong className="text-tinta">{lojas[0].nome}</strong></p>
                )}
              </div>
              {porLista ? (
                <PedidoPorLista podeAprovar destino={destinoLista}
                                aoPedir={() => { if (abaAtual !== "SOLICITADO") setAba("SOLICITADO"); else void carregar(); }} />
              ) : (
                <FormSolicitar lojas={lojas} aoPedir={() => { if (abaAtual !== "SOLICITADO") setAba("SOLICITADO"); else void carregar(); }} />
              )}
            </div>
          )}
        </section>
      )}

      <section className="cartao p-5">
        <div className="flex flex-wrap items-center gap-2">
          {ABAS.map((a) => {
            const n = contagem(a.id);
            return (
              <button key={a.id} type="button" data-aba-solicitados={a.id} onClick={() => setAba(a.id)}
                      className={abaAtual === a.id ? "btn btn-primario" : "btn btn-secundario"}>
                {a.nome}{n != null ? ` (${n})` : ""}
              </button>
            );
          })}
          {abaAtual !== "REMESSAS" && (
            <div className="flex w-full flex-col gap-2 sm:ml-auto sm:w-auto sm:flex-row">
              {lojas.length > 1 && (
                <div className="w-full sm:w-48">
                  <select className="campo py-1.5" id="solic-filtro-loja" aria-label="loja" value={outra}
                          onChange={(e) => setOutra(e.target.value)}>
                    <option value="">Todas as lojas</option>
                    {lojas.map((l) => <option key={l.id} value={l.id}>{l.nome}</option>)}
                  </select>
                </div>
              )}
              <div className="w-full sm:w-60">
                <input className="campo py-1.5" id="solic-busca" placeholder="Produto ou código…" aria-label="produto"
                       value={busca} onChange={(e) => setBusca(e.target.value)} />
              </div>
            </div>
          )}
        </div>
        <p className="mt-3 text-[13.5px] text-suave">{ABAS.find((a) => a.id === abaAtual)?.frase}</p>

        {abaAtual === "REMESSAS" ? (
          <ListaRemessas minhaLoja={minhaLoja} />
        ) : !lista ? <Carregando /> : !lista.length ? (
          <Vazio>Nada aqui.</Vazio>
        ) : (
          <>
            {comCaixinha && (
              <div className="mt-3 flex flex-wrap items-center gap-2" id="solic-acoes">
                <label className="flex items-center gap-2 text-[14px]">
                  <input type="checkbox" id="solic-todos" checked={selecionados.length === lista.length}
                         ref={(el) => { if (el) el.indeterminate = selecionados.length > 0 && selecionados.length < lista.length; }}
                         onChange={(e) => setMarcados(e.target.checked ? new Set(lista.map((i) => i.id)) : new Set())} />
                  Selecionar todos
                </label>
                {selecionados.length > 0 && (
                  <span className="flex flex-wrap gap-2 sm:ml-auto">
                    <button type="button" className="btn btn-secundario" id="solic-cancelar"
                            onClick={() => setCancelando(selecionados.map((i) => i.id))}>
                      Cancelar {selecionados.length}
                    </button>
                    {abaAtual === "SOLICITADO" && podeAtender && todosMeus && (
                      <>
                        <button type="button" className="btn btn-secundario" id="solic-ordem"
                                onClick={() => setOrdemDe(selecionados.map((i) => i.id))}>
                          Gerar ordem de compra ({selecionados.length})
                        </button>
                        <button type="button" className="btn btn-primario" id="solic-remessa"
                                onClick={() => setRemessaDe(selecionados.map((i) => i.id))}>
                          Gerar remessa ({selecionados.length})
                        </button>
                      </>
                    )}
                  </span>
                )}
              </div>
            )}
            {abaAtual === "SOLICITADO" && selecionados.length > 0 && !todosMeus && podeAtender && (
              <p className="mt-2 text-[13px] text-suave" id="solic-so-quem-atende">
                Remessa e ordem de compra são de quem atende: marque só os itens pedidos a esta loja.
              </p>
            )}
            <ul className="mt-3 flex flex-col divide-y divide-linha" id="solic-lista">
              {lista.map((i) => {
                const pedeAMim = i.id_unidade_fornecedora === minhaLoja;
                return (
                  <li key={i.id} data-solicitado={i.id} className="flex items-start gap-3 py-3">
                    {comCaixinha && (
                      <input type="checkbox" className="mt-1" aria-label={`marcar ${i.item}`} checked={marcados.has(i.id)}
                             onChange={(e) => setMarcados((m) => {
                               const n = new Set(m);
                               if (e.target.checked) n.add(i.id); else n.delete(i.id);
                               return n;
                             })} />
                    )}
                    <div className="min-w-0 flex-1">
                      <p className="font-semibold">
                        {qtd(i.quantidade)} {i.um} · {i.item}
                        {i.codigo ? <span className="ml-1 text-[12.5px] font-normal text-suave">{i.codigo}</span> : null}
                      </p>
                      <p className="text-[13px] text-suave">
                        {pedeAMim ? <>de <b className="text-tinta">{i.loja_solicitante}</b></> : <>para <b className="text-tinta">{i.loja_fornecedora}</b></>}
                        {" · "}{i.pedido_por ?? "—"} · {quando(i.criado_em)}
                        {pedeAMim && abaAtual === "SOLICITADO" ? <> · tem {qtd(i.saldo_fornecedora)} {i.um} aqui</> : null}
                      </p>
                      {i.observacao && <p className="text-[13px]">{i.observacao}</p>}
                      {i.anotacao && <p className="text-[13px] text-alerta" data-anotacao>{i.anotacao}</p>}
                      {i.id_transferencia && (
                        <p className="text-[13px]">
                          <Link href={`/transferencias/${i.id_transferencia}`} className="font-semibold text-erva underline underline-offset-2">
                            Remessa {i.id_transferencia}
                          </Link>
                          {i.qtd_remessa != null ? ` · ${qtd(i.qtd_remessa)} ${i.um}` : ""}
                        </p>
                      )}
                      {i.status === "CANCELADO" && (
                        <p className="text-[13px] text-suave">Cancelado por {i.cancelado_por_nome ?? "—"}{i.motivo_cancelamento ? `: ${i.motivo_cancelamento}` : ""}</p>
                      )}
                    </div>
                    <span className="flex shrink-0 flex-col items-end gap-1">
                      {i.urgencia === "HOJE" && comCaixinha && <Etiqueta cor="alerta">{URGENCIAS_SOLIC[0].rotulo}</Etiqueta>}
                      {abaAtual === "SOLICITADO" && <Etiqueta cor={pedeAMim ? "alerta" : "neutro"}>{pedeAMim ? "a atender" : "aguardando"}</Etiqueta>}
                      {abaAtual !== "SOLICITADO" && <Etiqueta cor={i.status === "RECEBIDO" ? "erva" : "neutro"}>{SITUACOES[i.status]}</Etiqueta>}
                    </span>
                  </li>
                );
              })}
            </ul>
            <Paginacao p={pag} rotulo="itens" />
          </>
        )}
      </section>

      {remessaDe && (
        <JanelaRemessa ids={remessaDe} aoFechar={() => setRemessaDe(null)}
                       aoGerar={() => { setRemessaDe(null); setAba("REMESSAS"); void carregar(); }} />
      )}
      {ordemDe && (
        <Confirmacao titulo={`Gerar ordem de compra com ${ordemDe.length} ${ordemDe.length === 1 ? "item" : "itens"}?`}
                     rotuloConfirmar="Gerar ordem de compra" ocupado={ocupado} aoConfirmar={() => void paraOrdem()}
                     aoCancelar={() => setOrdemDe(null)}>
          Os itens entram na ordem de compra desta loja e ficam aqui como <strong>aguardando compra</strong>. Comprados,
          voltam para Solicitados, prontos para a remessa.
        </Confirmacao>
      )}
      {cancelando && (
        <Confirmacao titulo={`Cancelar ${cancelando.length} ${cancelando.length === 1 ? "item" : "itens"}?`}
                     rotuloConfirmar="Cancelar pedido" perigo ocupado={ocupado} aoConfirmar={() => void cancelar()}
                     aoCancelar={() => { setCancelando(null); setMotivo(""); }}>
          <Campo rotulo="Motivo" opcional>
            <input className="campo" id="solic-motivo" maxLength={300} value={motivo}
                   placeholder="Ex.: não precisa mais, sem estoque para mandar…" onChange={(e) => setMotivo(e.target.value)} />
          </Campo>
          <p className="mt-2 text-[13px] text-suave">Se o item estava aguardando compra, a linha dele na ordem de compra é cancelada junto.</p>
        </Confirmacao>
      )}
    </div>
  );
}
