"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import { Aviso, Carregando, Confirmacao, Etiqueta, Vazio } from "@/components/ui";
import { plural } from "@/lib/numeros";
import { listarRemessas, RemessaNaLista } from "@/lib/solicitados";
import { useSessao } from "@/lib/sessao";
import { imprimirRemessa, juntarRemessas } from "@/lib/transferencias-estoque";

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
  const { pode } = useSessao();
  // 🔑 (16/12/2026, melhoria #6) Juntar: marca as remessas não recebidas e elas viram a de número mais baixo.
  const [marcadas, setMarcadas] = useState<number[]>([]);
  const [confirmarJuntar, setConfirmarJuntar] = useState(false);
  const [juntando, setJuntando] = useState(false);
  const [recarga, setRecarga] = useState(0);

  useEffect(() => {
    setLista(null);
    setMarcadas([]);
    listarRemessas(FILTROS.find((f) => f.id === filtro)!.status)
      .then((l) => {
        // Programada primeiro (pela data de envio), depois a caminho; dentro, a mais nova em cima.
        l.sort((a, b) => (a.status === b.status ? b.id - a.id : a.status === "PROGRAMADA" ? -1 : 1));
        setLista(l);
        setErro("");
      })
      .catch((e) => setErro(e instanceof Error ? e.message : "Falha ao carregar as remessas"));
  }, [filtro, minhaLoja, recarga]);

  const podeJuntar = pode("estoque.transferencias");
  const juntavel = (r: RemessaNaLista) =>
    podeJuntar && r.id_unidade_origem === minhaLoja && (r.status === "PROGRAMADA" || r.status === "EM_TRANSITO");
  const escolhidas = (lista ?? []).filter((r) => marcadas.includes(r.id));
  const alvo = escolhidas.length ? Math.min(...escolhidas.map((r) => r.id)) : 0;
  const problema = escolhidas.length < 2 ? ""
    : new Set(escolhidas.map((r) => r.id_unidade_destino)).size > 1 ? "Só se juntam remessas para a mesma loja."
    : new Set(escolhidas.map((r) => r.status)).size > 1 ? "Junte remessas na mesma situação: todas programadas ou todas a caminho."
    : "";

  async function juntar() {
    setJuntando(true);
    try {
      const r = await juntarRemessas(marcadas);
      aviso.sucesso(r.message);
      setConfirmarJuntar(false);
      setRecarga((n) => n + 1);
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível juntar");
    } finally {
      setJuntando(false);
    }
  }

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
      {filtro === "abertas" && !!lista?.some(juntavel) && (
        <div className="flex flex-wrap items-center gap-3 text-[14px]" id="remessas-juntar-barra">
          <span className="text-suave">
            {marcadas.length
              ? `${plural(marcadas.length, "remessa marcada", "remessas marcadas")}.`
              : "Marque duas ou mais remessas para a mesma loja para juntar numa só."}
          </span>
          {problema && <span className="text-erro">{problema}</span>}
          <button type="button" className="btn btn-primario py-1" id="remessas-juntar"
                  disabled={marcadas.length < 2 || !!problema} onClick={() => setConfirmarJuntar(true)}>
            Juntar remessas
          </button>
        </div>
      )}
      {!lista ? <Carregando /> : !lista.length ? <Vazio>Nenhuma remessa aqui.</Vazio> : (
        <ul className="flex flex-col divide-y divide-linha" id="solic-remessas">
          {lista.map((r) => {
            const mando = r.id_unidade_origem === minhaLoja;
            return (
              <li key={r.id} data-remessa={r.id} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 py-3">
                <span className="flex min-w-0 items-start gap-3">
                {filtro === "abertas" && juntavel(r) && (
                  <input type="checkbox" className="mt-1 h-4 w-4 shrink-0" data-marcar-remessa={r.id}
                         aria-label={`Marcar a remessa ${r.id} para juntar`} checked={marcadas.includes(r.id)}
                         onChange={(e) => setMarcadas((a) => e.target.checked ? [...a, r.id] : a.filter((x) => x !== r.id))} />
                )}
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
                </span>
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
      {confirmarJuntar && (
        <Confirmacao titulo={`Juntar na remessa nº ${alvo}?`} rotuloConfirmar="Juntar" ocupado={juntando}
                     aoConfirmar={() => void juntar()} aoCancelar={() => setConfirmarJuntar(false)}>
          <p>
            Os itens das remessas {escolhidas.filter((r) => r.id !== alvo).map((r) => `nº ${r.id}`).join(", ")} passam
            para a nº {alvo}; o mesmo produto saindo do mesmo local soma. As outras ficam canceladas, com a anotação
            &quot;juntada na nº {alvo}&quot;. Nada é lançado no estoque.
          </p>
          {escolhidas.some((r) => r.status === "EM_TRANSITO") && (
            <p className="mt-2">
              ⚠️ Se alguma folha já foi impressa ou a mercadoria já saiu, quem recebe passa a procurar a{" "}
              <strong>nº {alvo}</strong>: imprima a folha dela de novo.
            </p>
          )}
        </Confirmacao>
      )}
    </div>
  );
}
