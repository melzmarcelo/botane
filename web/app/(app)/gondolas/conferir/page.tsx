"use client";

/**
 * Estoque → Conferir gôndola (176, etapa 2): olhar a gôndola e digitar o que tem, pelo celular.
 *
 * 🔑 É o que mantém o painel de reposição confiável: o saldo da gôndola só presta se vendas e reposições forem
 * lançadas, e a conferência acerta o que escapou (com ajuste no razão, com o nome da conferência).
 * ⚠️ **Cega**: a tela não mostra o saldo do sistema (ver o número vira "confere"). Item em branco não é mexido.
 */

import { useCallback, useEffect, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import CabecalhoTela from "@/components/cabecalho-tela";
import { Aviso, Carregando, Etiqueta, Vazio } from "@/components/ui";
import * as g from "@/lib/gondolas";
import { qtd } from "@/lib/numeros";
import { novaChave } from "@/lib/vales-emissao";

const frase = (e: unknown) => (e instanceof Error ? e.message : "Não foi possível concluir.");

export default function ConferirGondola() {
  const aviso = useAviso();
  const [gondolas, setGondolas] = useState<g.LocalGondola[] | null>(null);
  const [idLocal, setIdLocal] = useState<number | null>(null);
  const [itens, setItens] = useState<g.ItemConferencia[] | null>(null);
  const [contado, setContado] = useState<Record<number, string>>({});
  const [chave, setChave] = useState(novaChave);
  const [resultado, setResultado] = useState<Awaited<ReturnType<typeof g.lancarConferencia>> | null>(null);
  const [ocupado, setOcupado] = useState(false);
  const [erro, setErro] = useState("");
  const data = g.hojeIso();

  useEffect(() => {
    g.locais().then((l) => {
      const so = l.filter((x) => x.exposicao);
      setGondolas(so);
      setIdLocal(so[0]?.id ?? null);
    }).catch((e) => setErro(frase(e)));
  }, []);

  const carregar = useCallback(async (id: number) => {
    setItens(null);
    setContado({});
    setResultado(null);
    setChave(novaChave());
    try { setItens((await g.conferencia(id, data)).itens); } catch (e) { setErro(frase(e)); }
  }, [data]);
  useEffect(() => { if (idLocal) void carregar(idLocal); }, [idLocal, carregar]);

  const preenchidos = Object.entries(contado).filter(([, v]) => v.trim() !== "");

  async function lancar() {
    if (!idLocal || !preenchidos.length) return;
    setOcupado(true);
    try {
      const r = await g.lancarConferencia(idLocal, data, chave, preenchidos.map(([id, v]) => ({
        id_produto: Number(id), contado: Number(v.replace(",", ".")),
      })));
      setResultado(r);
      aviso.sucesso(r.message);
    } catch (e) {
      aviso.erro(frase(e));
    } finally {
      setOcupado(false);
    }
  }

  if (!gondolas) return erro ? <Aviso tipo="erro">{erro}</Aviso> : <Carregando />;
  return (
    <div className="flex flex-col gap-4">
      <CabecalhoTela caminho="Estoque" titulo={<>Conferir gôndola</>}
                     explica={<>Olhe a gôndola e digite quanto tem de cada produto. Deixe em branco o que não conferiu. As
                       diferenças viram ajuste no estoque.</>} />
      {erro && <Aviso tipo="erro">{erro}</Aviso>}
      {!gondolas.length ? <Vazio>Nenhuma gôndola marcada ainda (Estoque ▸ Gôndolas).</Vazio> : (
        <div className="flex flex-wrap gap-2" role="tablist" id="gondolas-conferir">
          {gondolas.map((x) => (
            <button key={x.id} type="button" role="tab" data-gondola={x.id} aria-selected={x.id === idLocal}
                    onClick={() => setIdLocal(x.id)} className={`btn ${x.id === idLocal ? "btn-primario" : "btn-secundario"}`}>
              {x.nome}
            </button>
          ))}
        </div>
      )}
      {resultado ? (
        <section className="cartao flex flex-col gap-3 p-4" id="resultado-conferencia">
          <h2 className="text-[16px] font-bold">Conferência lançada</h2>
          <ul className="flex flex-col divide-y divide-linha">
            {resultado.itens.map((i) => {
              const d = Number(i.diferenca);
              return (
                <li key={i.produto} className="flex items-center justify-between gap-2 py-2 text-[14.5px]">
                  <span>{i.produto}</span>
                  <span className="mono">
                    {qtd(Number(i.contado))}{" "}
                    {d === 0 ? <Etiqueta cor="erva">confere</Etiqueta>
                      : <Etiqueta cor="alerta">{d > 0 ? "+" : ""}{qtd(d)} (sistema {qtd(Number(i.sistema))})</Etiqueta>}
                  </span>
                </li>
              );
            })}
          </ul>
          <button type="button" className="btn btn-secundario self-start" onClick={() => idLocal && void carregar(idLocal)}>
            Conferir de novo
          </button>
        </section>
      ) : !itens ? (idLocal ? <Carregando /> : null) : !itens.length ? (
        <Vazio>Nada no planograma de hoje nem com saldo nesta gôndola.</Vazio>
      ) : (
        <>
          <ul className="flex flex-col gap-2.5" id="itens-conferir">
            {itens.map((i) => (
              <li key={i.id_produto} data-conferir={i.id_produto}
                  className="flex items-center justify-between gap-3 rounded border border-linha bg-superficie p-3.5">
                <div className="min-w-0">
                  <p className="text-[15.5px] font-semibold leading-tight">{i.produto}</p>
                  <p className="mt-0.5 text-[12.5px] text-suave">
                    {i.no_planograma ? <>deve ter {qtd(i.alvo)} {i.um}</> : "fora do planograma de hoje"}
                  </p>
                </div>
                <label className="w-[110px] shrink-0">
                  <span className="sr-only">Tem</span>
                  <input className="campo campo-toque mono text-right" inputMode="decimal" placeholder="tem…"
                         data-contado value={contado[i.id_produto] ?? ""}
                         onChange={(e) => setContado((a) => ({ ...a, [i.id_produto]: e.target.value }))} />
                </label>
              </li>
            ))}
          </ul>
          <button type="button" className="btn btn-primario" id="lancar-conferencia" disabled={ocupado || !preenchidos.length}
                  onClick={() => void lancar()}>
            {ocupado ? "Lançando…" : `Lançar a conferência (${preenchidos.length})`}
          </button>
        </>
      )}
    </div>
  );
}
