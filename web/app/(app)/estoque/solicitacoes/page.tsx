"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import ExplicaTela from "@/components/explica-tela";
import { Paginacao, usePaginacao } from "@/components/paginacao";
import { Aviso, Carregando, Cartao, Etiqueta, Vazio } from "@/components/ui";
import { useEstadoNaUrl } from "@/lib/estado-na-url";
import { plural } from "@/lib/numeros";
import { useSessao } from "@/lib/sessao";
import { listarSolicitacoes, SITUACAO, type SolicitacaoNaLista } from "@/lib/solicitacoes";

/**
 * Estoque ▸ Solicitações entre lojas (178).
 *
 * 🔑 (03/12/2026, dono: "a filial solicita os produtos para a matriz; a matriz gera um lote de transferência com os
 * produtos que serão mandados, podendo adicionar novos e apontar quais não vão, e os pendentes ficam para um novo
 * lote gerado automaticamente") A loja atual vê os dois lados: o que ela pediu e o que pedem a ela.
 */

const quando = (iso: string) =>
  new Date(iso).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", year: "2-digit", hour: "2-digit", minute: "2-digit" });

const ABAS = [
  { id: "ABERTA", nome: "Abertas" },
  { id: "ATENDIDA", nome: "Atendidas" },
  { id: "CANCELADA", nome: "Canceladas" },
];

export default function PaginaSolicitacoes() {
  const { unidade: minhaLoja, pode } = useSessao();
  const [aba, setAba] = useEstadoNaUrl<string>("aba", "ABERTA");
  const [lista, setLista] = useState<SolicitacaoNaLista[] | null>(null);
  const [erro, setErro] = useState("");
  const pag = usePaginacao("solicitacoes", { filtros: [aba] });

  const carregar = useCallback(async () => {
    if (!pag.pronto) return;
    setLista(null);
    try {
      const r = await listarSolicitacoes({ ...pag.parametros, status: aba });
      setLista(r.itens);
      pag.setTotal(r.total);
      setErro("");
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Falha ao carregar");
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pag.pronto, pag.offset, pag.porPagina, aba]);

  useEffect(() => {
    void carregar();
  }, [carregar]);

  return (
    <div className="flex flex-col gap-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="rotulo">Estoque</p>
          <h1 className="mt-1 text-[26px] font-bold tracking-tight sm:text-[30px]">Solicitações entre lojas</h1>
          <ExplicaTela>
            A filial pede, a matriz monta a remessa com o que vai (pode acrescentar produtos e dizer o que não vai). O
            que não foi vira uma solicitação nova, sozinha. O estoque só anda quando a filial recebe a remessa.
          </ExplicaTela>
        </div>
        {pode("estoque.solicitar") && (
          <Link href="/estoque/solicitacoes/nova" className="btn btn-primario" id="nova-solicitacao">Nova solicitação</Link>
        )}
      </header>

      {erro && <Aviso tipo="erro">{erro}</Aviso>}

      <div className="flex flex-wrap gap-2">
        {ABAS.map((a) => (
          <button key={a.id} type="button" data-aba-solicitacao={a.id} onClick={() => setAba(a.id)}
                  className={aba === a.id ? "btn btn-primario" : "btn"}>{a.nome}</button>
        ))}
      </div>

      <Cartao>
        {!lista ? (
          <Carregando />
        ) : !lista.length ? (
          <Vazio>{aba === "ABERTA" ? "Nenhuma solicitação aberta." : "Nenhuma solicitação aqui."}</Vazio>
        ) : (
          <ul className="flex flex-col divide-y divide-linha" id="lista-solicitacoes">
            {lista.map((s) => {
              const pedeAMim = s.id_unidade_fornecedora === minhaLoja;
              return (
                <li key={s.id} data-solicitacao={s.id}>
                  <Link href={`/estoque/solicitacoes/${s.id}`}
                        className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 py-3 hover:bg-superficie2">
                    <span className="min-w-0">
                      <span className="font-semibold">#{s.id}</span>{" "}
                      {pedeAMim ? <>de <b>{s.loja_solicitante}</b></> : <>para <b>{s.loja_fornecedora}</b></>}
                      <span className="block text-[13px] text-suave">
                        {quando(s.criada_em)} · {s.criada_por} · {plural(s.itens, "item", "itens")} · vai para {s.local_destino}
                        {s.id_solicitacao_origem ? ` · pendências da #${s.id_solicitacao_origem}` : ""}
                      </span>
                    </span>
                    <span className="flex shrink-0 items-center gap-2">
                      {s.status === "ABERTA" && pedeAMim && <Etiqueta cor="alerta">a atender</Etiqueta>}
                      {s.status === "ABERTA" && !pedeAMim && <Etiqueta>aguardando</Etiqueta>}
                      {s.status !== "ABERTA" && <Etiqueta cor={s.status === "ATENDIDA" ? "erva" : "neutro"}>{SITUACAO[s.status]}</Etiqueta>}
                    </span>
                  </Link>
                </li>
              );
            })}
          </ul>
        )}
        <Paginacao p={pag} rotulo="solicitações" />
      </Cartao>
    </div>
  );
}
