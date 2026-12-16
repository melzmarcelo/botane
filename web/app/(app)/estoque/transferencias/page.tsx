"use client";

import AtalhosDeData from "@/components/atalhos-de-data";
import Link from "next/link";
import { Fragment, useCallback, useEffect, useState } from "react";

import ExplicaTela from "@/components/explica-tela";
import { Paginacao, usePaginacao } from "@/components/paginacao";
import { useAviso } from "@/components/aviso-flutuante";
import { Aviso, Campo, Carregando, Cartao, Confirmacao, Etiqueta, Vazio } from "@/components/ui";
import { useEstadoNaUrl } from "@/lib/estado-na-url";
import { plural, qtd } from "@/lib/numeros";
import { useSessao } from "@/lib/sessao";
import { cancelarRemessa, cancelarTransferencia, excluirRemessa, excluirTransferencia, imprimirRemessa, listarTransferencias, type Transferencia } from "@/lib/transferencias-estoque";

/**
 * Estoque ▸ Transferências.
 *
 * 🔑 (03/12/2026, dono: "podemos colocar as transferências direto no menu, estoque > transferências. Aí o usuário
 * pode dar uma nova transferência, selecionar o local que vai receber, selecionar os produtos e informar de onde e a
 * quantidade") A lista é a das transferências da LOJA, de toda a equipe, cada uma com os produtos dela; "Nova
 * transferência" abre o lote (`nova/`). Saiu de Ajustes.
 * ⚠️ A transferência de um produto só, de antes do lote, não está aqui: continua no razão (Saldos e movimentos).
 */

const quando = (iso: string) =>
  new Date(iso).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", year: "2-digit", hour: "2-digit", minute: "2-digit" });

const SITUACAO: Record<string, string> = {
  EM_TRANSITO: "em trânsito", RECEBIDA: "recebida", CANCELADA: "cancelada", PROGRAMADA: "programada",
};
/** A chave da linha: envio e remessa têm numerações diferentes (16/12/2026). */
const chave = (t: Transferencia) => `${t.fonte}-${t.id}`;

function Situacao({ t }: { t: Transferencia }) {
  if (t.desfeito_em || t.situacao === "CANCELADA") return <Etiqueta>cancelada</Etiqueta>;
  if (!t.outra_loja) return <Etiqueta cor="erva">feita</Etiqueta>;
  if (t.itens.some((i) => i.situacao === "PROGRAMADA")) return <Etiqueta cor="neutro">remessa programada</Etiqueta>;
  const emTransito = t.itens.some((i) => i.situacao === "EM_TRANSITO");
  if (emTransito) {
    return <Etiqueta cor="alerta">{t.vinda_de ? "a receber" : "remessa em trânsito"}</Etiqueta>;
  }
  return <Etiqueta cor="neutro">remessa recebida</Etiqueta>;
}

/** Dá para cancelar? A interna (estorna) e a remessa ainda em trânsito ou programada, por quem despachou; a recebida,
 * não (o caminho é estornar). A que vem de outra loja quem cancela é ela. */
const cancelavel = (t: Transferencia) =>
  !t.desfeito_em && !t.vinda_de
  && (!t.outra_loja || t.itens.some((i) => i.situacao === "EM_TRANSITO" || i.situacao === "PROGRAMADA"));

function Itens({ t, aoCancelar, aoExcluir }: {
  t: Transferencia; aoCancelar?: (t: Transferencia) => void; aoExcluir?: (t: Transferencia) => void;
}) {
  return (
    <ul className="flex flex-col divide-y divide-linha text-[14px]" data-itens-transferencia={t.id}>
      {t.itens.map((i, k) => (
        <li key={k} className="flex flex-wrap justify-between gap-x-3 gap-y-0.5 py-1.5">
          <span className="min-w-0">
            <Link href={`/produtos/${i.id_produto}`} className="link-registro">{i.produto}</Link>
            <span className="text-suave"> · saiu de {i.origem}</span>
            {i.situacao && <span className="text-suave"> · {SITUACAO[i.situacao] ?? i.situacao}</span>}
          </span>
          <b className="mono shrink-0">{qtd(i.quantidade)} {i.um}</b>
        </li>
      ))}
      {t.observacao && <li className="py-1.5 text-[13.5px] text-suave">Observação: {t.observacao}</li>}
      {(!!t.remessas.length || (aoCancelar && cancelavel(t)) || aoExcluir) && (
        <li className="flex flex-wrap gap-x-4 gap-y-1 py-1.5 text-[13.5px]">
          {t.remessas.map((r) => (
            <Fragment key={r}>
              <Link href={`/transferencias/${r}`} className="link-acao">
                {t.vinda_de && t.itens.some((i) => i.situacao === "EM_TRANSITO") ? `receber a remessa nº ${r}` : `ver a remessa nº ${r}`}
              </Link>
              {/* 🔑 (03/12/2026) A folha vai junto para a filial conferir pelo número. */}
              {/* (04/12/2026) O PDF no padrão do sistema, numa aba. */}
              <button type="button" className="link-acao" data-imprimir-remessa={r}
                      onClick={(e) => { e.stopPropagation(); void imprimirRemessa(r); }}>imprimir</button>
            </Fragment>
          ))}
          {aoCancelar && cancelavel(t) && (
            <button type="button" className="link-acao link-acao-erro" data-cancelar-transferencia={t.id}
                    onClick={(e) => { e.stopPropagation(); aoCancelar(t); }}>
              cancelar
            </button>
          )}
          {/* 10/12/2026: só o programador (testes na produção). */}
          {aoExcluir && (
            <button type="button" className="link-acao link-acao-erro" data-excluir-transferencia={t.id}
                    onClick={(e) => { e.stopPropagation(); aoExcluir(t); }}>
              excluir
            </button>
          )}
        </li>
      )}
    </ul>
  );
}

export default function PaginaTransferencias() {
  const { pode, eu } = useSessao();
  const [de, setDe] = useEstadoNaUrl<string>("de", "");
  const [ate, setAte] = useEstadoNaUrl<string>("ate", "");
  const [lista, setLista] = useState<Transferencia[] | null>(null);
  const [erro, setErro] = useState("");
  const [aberta, setAberta] = useState<string | null>(null);
  const pag = usePaginacao("estoque-transferencias", { filtros: [de, ate] });

  const carregar = useCallback(async () => {
    // ⚠️ Espera a preferência de "por página": buscar antes traz a página com o tamanho errado.
    if (!pag.pronto) return;
    setLista(null);
    try {
      const r = await listarTransferencias({ ...pag.parametros, ...(de ? { de } : {}), ...(ate ? { ate } : {}) });
      setLista(r.itens);
      pag.setTotal(r.total);
      setErro("");
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Falha ao carregar");
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pag.pronto, pag.offset, pag.porPagina, de, ate]);

  useEffect(() => {
    void carregar();
  }, [carregar]);

  const alternar = (id: string) => setAberta((a) => (a === id ? null : id));
  // 🔑 (03/12/2026, pedido do dono: "permitir cancelar a transferência/remessa") Nada se apaga: a remessa em
  // trânsito cancela, a interna estorna, e as duas ficam na lista marcadas como canceladas.
  const aviso = useAviso();
  const [cancelando, setCancelando] = useState<Transferencia | null>(null);
  const [ocupado, setOcupado] = useState(false);
  const podeCancelar = pode("estoque.transferencias");
  const [excluindo, setExcluindo] = useState<Transferencia | null>(null);
  const aoExcluir = eu?.programador ? setExcluindo : undefined;
  async function excluir() {
    if (!excluindo) return;
    setOcupado(true);
    try {
      aviso.sucesso((excluindo.fonte === "remessa"
        ? await excluirRemessa(excluindo.id) : await excluirTransferencia(excluindo.id)).message);
      setExcluindo(null);
      await carregar();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível excluir");
    } finally {
      setOcupado(false);
    }
  }
  async function cancelar() {
    if (!cancelando) return;
    setOcupado(true);
    try {
      const r = cancelando.fonte === "remessa"
        ? await cancelarRemessa(cancelando.id) : await cancelarTransferencia(cancelando.id);
      aviso.sucesso(r.message);
      setCancelando(null);
      await carregar();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível cancelar");
    } finally {
      setOcupado(false);
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="rotulo">Estoque</p>
          <h1 className="mt-1 text-[26px] font-bold tracking-tight sm:text-[30px]">Transferências</h1>
          <ExplicaTela>
            Mudar de local sem mudar de dono: sai de um lado pelo custo médio e entra do outro pelo mesmo. Na mesma
            loja anda na hora; para outra loja vira remessa, e o estoque das DUAS lojas só muda quando a loja de
            destino confere e recebe. Aqui aparecem todas — feitas nesta tela, pela Solicitação ou pelo Claude — e as
            que vêm de outra loja para esta.
          </ExplicaTela>
        </div>
        {pode("estoque.transferencias") && (
          <Link href="/estoque/transferencias/nova" className="btn btn-primario" id="nova-transferencia">
            Nova transferência
          </Link>
        )}
      </header>

      {erro && <Aviso tipo="erro">{erro}</Aviso>}

      <Cartao>
        <AtalhosDeData prefixo="transf-data" idDe="transf-de" className="mb-2" de={de} ate={ate}
                       aoMudar={(d, a) => { setDe(d); setAte(a); }} />
        <div className="mb-4 grid max-w-md grid-cols-2 gap-3">
          <Campo rotulo="De">
            <input type="date" className="campo" id="transf-de" value={de} onChange={(e) => setDe(e.target.value)} />
          </Campo>
          <Campo rotulo="Até">
            <input type="date" className="campo" id="transf-ate" value={ate} onChange={(e) => setAte(e.target.value)} />
          </Campo>
        </div>
        {!lista ? (
          <Carregando />
        ) : !lista.length ? (
          <Vazio>
            {de || ate ? "Nenhuma transferência nesse período." : "Nenhuma transferência ainda. Use “Nova transferência”."}
          </Vazio>
        ) : (
          <>
            {/* Tela larga: a tabela, e a linha abre os produtos logo abaixo. */}
            <div className="grid-rolante hidden sm:block">
              <table className="tabela" id="lista-transferencias">
                <thead>
                  <tr>
                    <th>Quando</th>
                    <th>Para</th>
                    <th style={{ textAlign: "right" }}>Itens</th>
                    <th>Quem</th>
                    <th>Situação</th>
                  </tr>
                </thead>
                <tbody>
                  {lista.map((t) => (
                    <Fragment key={chave(t)}>
                      <tr data-transferencia={chave(t)} className="cursor-pointer" onClick={() => alternar(chave(t))}>
                        <td>
                          <button type="button" className="link-registro font-semibold" aria-expanded={aberta === chave(t)}>
                            {quando(t.criado_em)}
                          </button>
                        </td>
                        <td>{t.vinda_de ? <span>vinda de <b>{t.vinda_de}</b> → {t.destino ?? "—"}</span> : (t.destino ?? "—")}</td>
                        <td className="mono" style={{ textAlign: "right" }}>{t.itens.length}</td>
                        <td>{t.usuario}</td>
                        <td><Situacao t={t} /></td>
                      </tr>
                      {aberta === chave(t) && (
                        <tr>
                          <td colSpan={5} className="bg-fundo">
                            <Itens t={t} aoCancelar={podeCancelar ? setCancelando : undefined} aoExcluir={aoExcluir} />
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  ))}
                </tbody>
              </table>
            </div>
            {/* Celular: um cartão por transferência. */}
            <ul className="flex flex-col gap-3 sm:hidden">
              {lista.map((t) => (
                <li key={chave(t)} className="rounded border border-linha p-3" data-cartao-transferencia={chave(t)}>
                  <button type="button" className="flex w-full flex-col items-start gap-1 text-left"
                          aria-expanded={aberta === chave(t)} onClick={() => alternar(chave(t))}>
                    <span className="flex w-full items-center justify-between gap-2">
                      <b>{t.vinda_de ? `vinda de ${t.vinda_de}` : (t.destino ?? "—")}</b>
                      <Situacao t={t} />
                    </span>
                    <span className="text-[13px] text-suave">
                      {quando(t.criado_em)} · {t.usuario} · {plural(t.itens.length, "item", "itens")}
                    </span>
                  </button>
                  {aberta === chave(t) && (
                    <div className="mt-2 border-t border-linha pt-1">
                      <Itens t={t} aoCancelar={podeCancelar ? setCancelando : undefined} aoExcluir={aoExcluir} />
                    </div>
                  )}
                </li>
              ))}
            </ul>
          </>
        )}
        <Paginacao p={pag} rotulo="transferências" />
      </Cartao>

      {excluindo && (
        <Confirmacao titulo="Excluir a transferência?" rotuloConfirmar="Excluir a transferência" perigo
                     ocupado={ocupado} aoCancelar={() => setExcluindo(null)} aoConfirmar={() => void excluir()}>
          <p>
            Só o programador vê esta opção, para tirar testes. O que ela lançou e ainda não foi desfeito é estornado
            {excluindo.outra_loja ? " (e a remessa é apagada)" : " (os produtos voltam ao local de onde saíram)"}, e a
            transferência some da lista.
          </p>
          <p className="mt-2 text-[13.5px] text-suave">Não tem volta: a auditoria guarda quem excluiu.</p>
        </Confirmacao>
      )}

      {cancelando && (
        <Confirmacao titulo="Cancelar a transferência?" rotuloConfirmar="Cancelar a transferência" perigo
                     ocupado={ocupado} aoCancelar={() => setCancelando(null)} aoConfirmar={() => void cancelar()}>
          <p>
            {cancelando.outra_loja
              ? "A remessa ainda não foi recebida: ela é cancelada e nada entra no estoque da filial."
              : "Os produtos voltam ao local de onde saíram (estorno das duas pontas)."}
          </p>
          <p className="mt-2 text-[13.5px] text-suave">
            Ela continua na lista, marcada como cancelada — o estoque não apaga lançamento.
          </p>
        </Confirmacao>
      )}
    </div>
  );
}
