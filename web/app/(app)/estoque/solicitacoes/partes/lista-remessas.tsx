"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import { Aviso, Carregando, Etiqueta, Vazio } from "@/components/ui";
import { plural } from "@/lib/numeros";
import { listarRemessas, RemessaNaLista } from "@/lib/solicitados";
import { imprimirRemessa } from "@/lib/transferencias-estoque";

const FILTROS: { id: string; nome: string; status: string[] }[] = [
  { id: "abertas", nome: "Programadas e a caminho", status: ["PROGRAMADA", "EM_TRANSITO"] },
  { id: "recebidas", nome: "Recebidas", status: ["RECEBIDA"] },
  { id: "canceladas", nome: "Canceladas", status: ["CANCELADA"] },
];
const dataBr = (iso: string | null) => (iso ? iso.slice(0, 10).split("-").reverse().join("/") : "");
const quando = (iso: string | null) =>
  iso ? new Date(iso).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }) : "";

/** A aba Remessas da tela de solicitações (209): a remessa é um status do pedido, e mora aqui. */
export default function ListaRemessas({ minhaLoja }: { minhaLoja: number }) {
  const aviso = useAviso();
  const [filtro, setFiltro] = useState("abertas");
  const [lista, setLista] = useState<RemessaNaLista[] | null>(null);
  const [erro, setErro] = useState("");

  useEffect(() => {
    setLista(null);
    listarRemessas(FILTROS.find((f) => f.id === filtro)!.status)
      .then((l) => {
        // Programada primeiro (pela data de envio), depois a caminho; dentro, a mais nova em cima.
        l.sort((a, b) => (a.status === b.status ? b.id - a.id : a.status === "PROGRAMADA" ? -1 : 1));
        setLista(l);
        setErro("");
      })
      .catch((e) => setErro(e instanceof Error ? e.message : "Falha ao carregar as remessas"));
  }, [filtro, minhaLoja]);

  return (
    <div className="mt-3 flex flex-col gap-3">
      <div className="flex flex-wrap gap-2" role="group" aria-label="quais remessas">
        {FILTROS.map((f) => (
          <button key={f.id} type="button" data-filtro-remessa={f.id} aria-pressed={filtro === f.id}
                  className={`btn ${filtro === f.id ? "btn-primario" : "btn-secundario"} py-1`} onClick={() => setFiltro(f.id)}>
            {f.nome}
          </button>
        ))}
      </div>
      {erro && <Aviso tipo="erro">{erro}</Aviso>}
      {!lista ? <Carregando /> : !lista.length ? <Vazio>Nenhuma remessa aqui.</Vazio> : (
        <ul className="flex flex-col divide-y divide-linha" id="solic-remessas">
          {lista.map((r) => {
            const mando = r.id_unidade_origem === minhaLoja;
            return (
              <li key={r.id} data-remessa={r.id} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 py-3">
                <Link href={`/transferencias/${r.id}`} className="min-w-0 hover:underline">
                  <span className="font-semibold">Remessa {r.id}</span>{" "}
                  {mando ? <>para <b>{r.loja_destino}</b></> : <>de <b>{r.loja_origem}</b></>}
                  <span className="block text-[13px] text-suave">
                    {plural(r.itens, "item", "itens")}
                    {r.status === "PROGRAMADA"
                      ? <> · envio {r.data_envio ? `em ${dataBr(r.data_envio)}` : "sem data"}</>
                      : <> · enviada {quando(r.enviada_em)}{r.enviada_por ? ` por ${r.enviada_por}` : ""}</>}
                    {r.recebida_em ? <> · recebida {quando(r.recebida_em)}</> : null}
                  </span>
                </Link>
                <span className="flex shrink-0 items-center gap-2">
                  <Etiqueta cor={r.status === "RECEBIDA" ? "erva" : r.status === "CANCELADA" ? "neutro" : "alerta"}>
                    {r.status === "PROGRAMADA" ? "programada" : r.status === "EM_TRANSITO" ? (mando ? "a caminho" : "a receber")
                      : r.status === "RECEBIDA" ? "recebida" : "cancelada"}
                  </Etiqueta>
                  <button type="button" className="btn btn-secundario py-1" data-imprimir-remessa={r.id}
                          onClick={() => imprimirRemessa(r.id).catch((e) => aviso.erro(e instanceof Error ? e.message : "Falha ao imprimir"))}>
                    Imprimir
                  </button>
                  <Link href={`/transferencias/${r.id}`} className="btn btn-primario py-1">Abrir</Link>
                </span>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
