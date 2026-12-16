"use client";

import { useEffect, useMemo, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import { Aviso, Carregando, Modal } from "@/components/ui";
import { qtd, textoParaNumero } from "@/lib/numeros";
import { gerarRemessa, locaisParaRemessa, ParaRemessa } from "@/lib/solicitados";

const hojeIso = () => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};
const dataBr = (iso: string | null) => (iso ? iso.split("-").reverse().join("/") : "sem data");

/**
 * Gerar a remessa com os itens marcados — destinos 1 e 3 do dono (11/12/2026), em lote.
 *
 * Cada item já vem com a quantidade pedida e o local de mais saldo. Quantidade igual ou maior vai inteira;
 * MENOR, a tela pergunta o que fazer com o restante: "comprar" (abre a ordem de compra e deixa o restante numa
 * solicitação nova, aguardando compra — o destino 3) ou "fica solicitado". A remessa nasce PROGRAMADA, com a data
 * para envio; dá para juntar numa programada que já existe para a mesma loja — ou numa a caminho, que
 * ninguém recebeu ainda (melhoria #6, 16/12/2026).
 */
export default function JanelaRemessa({ ids, aoFechar, aoGerar }: {
  ids: number[]; aoFechar: () => void; aoGerar: (remessas: number[]) => void;
}) {
  const aviso = useAviso();
  const [dados, setDados] = useState<ParaRemessa | null>(null);
  const [erro, setErro] = useState("");
  const [linhas, setLinhas] = useState<Record<number, { qtd: string; local: string; restante: "COMPRAR" | "PENDENTE" }>>({});
  const [data, setData] = useState(hojeIso());
  const [observacao, setObservacao] = useState("");
  const [juntar, setJuntar] = useState("");
  const [ocupado, setOcupado] = useState(false);

  useEffect(() => {
    locaisParaRemessa(ids)
      .then((d) => {
        setDados(d);
        setLinhas(Object.fromEntries(d.itens.map((i) => [i.id, {
          qtd: String(i.quantidade).replace(".", ","), local: String(i.id_local_sugerido ?? ""), restante: "COMPRAR" as const,
        }])));
      })
      .catch((e) => setErro(e instanceof Error ? e.message : "Falha ao carregar os itens"));
  }, [ids]);

  const destinos = useMemo(() => new Set(dados?.itens.map((i) => i.id_unidade_solicitante)), [dados]);
  const programadas = destinos.size === 1 ? dados?.remessas_programadas ?? [] : [];

  async function gerar() {
    if (!dados) return;
    const itens = [];
    for (const i of dados.itens) {
      const l = linhas[i.id];
      const n = textoParaNumero(l.qtd);
      if (!n || n <= 0) return setErro(`Informe a quantidade de ${i.item}.`);
      if (!l.local) return setErro(`Escolha de onde sai ${i.item}.`);
      itens.push({ id: i.id, quantidade: n, id_local_origem: Number(l.local), restante: l.restante });
    }
    setOcupado(true);
    try {
      const r = await gerarRemessa({ itens, data_envio: data || null, observacao: observacao.trim() || null,
                                     id_remessa: juntar ? Number(juntar) : null });
      aviso.sucesso(r.message);
      aoGerar(r.remessas);
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Não foi possível gerar a remessa");
    } finally {
      setOcupado(false);
    }
  }

  return (
    <Modal titulo="Gerar remessa" largura="980px" aoFechar={aoFechar}
           descricao="A remessa nasce programada, com a data para envio. Pode imprimir e ainda mexer; o estoque só muda quando a loja receber."
           rodape={
             <div className="flex flex-wrap justify-end gap-2">
               <button type="button" className="btn btn-secundario" onClick={aoFechar}>Cancelar</button>
               <button type="button" className="btn btn-primario" id="remessa-gerar" disabled={!dados || ocupado}
                       onClick={() => void gerar()}>
                 {ocupado ? "Gerando…" : juntar ? `Juntar na remessa ${juntar}` : "Gerar remessa"}
               </button>
             </div>
           }>
      {erro && <Aviso tipo="erro">{erro}</Aviso>}
      {!dados ? <Carregando /> : (
        <div className="flex flex-col gap-4">
          <div className="flex flex-wrap items-end gap-3">
            <label className="flex flex-col gap-1 text-[14px]">
              <span className="rotulo-campo">Data para envio</span>
              <input type="date" className="campo" id="remessa-data" style={{ width: "auto" }}
                     value={data} onChange={(e) => setData(e.target.value)} />
            </label>
            {!!programadas.length && (
              <label className="flex flex-col gap-1 text-[14px]">
                <span className="rotulo-campo">Remessa</span>
                <select className="campo" id="remessa-juntar" style={{ width: "auto" }} value={juntar}
                        onChange={(e) => setJuntar(e.target.value)}>
                  <option value="">Nova remessa</option>
                  {programadas.map((p) => (
                    <option key={p.id} value={p.id}>
                      Juntar na nº {p.id} ({p.status === "EM_TRANSITO" ? "a caminho" : dataBr(p.data_envio)}, {p.itens} itens)
                    </option>
                  ))}
                </select>
              </label>
            )}
            <label className="flex min-w-[14rem] flex-1 flex-col gap-1 text-[14px]">
              <span className="rotulo-campo">Observação <span className="font-normal text-suave">(opcional)</span></span>
              <input className="campo" id="remessa-observacao" maxLength={300} value={observacao}
                     onChange={(e) => setObservacao(e.target.value)} />
            </label>
          </div>
          {destinos.size > 1 && (
            <p className="text-[13.5px] text-suave" id="remessa-varias">
              Itens de {destinos.size} lojas: sai uma remessa para cada loja.
            </p>
          )}
          <div className="overflow-x-auto">
            <table className="tabela w-full text-[14px]" id="remessa-itens">
              <thead>
                <tr><th className="text-left">Produto</th><th className="text-left">Para</th><th className="text-right">Pedido</th>
                  <th className="text-left">Vai</th><th className="text-left">Sai de</th><th className="text-left">O restante</th></tr>
              </thead>
              <tbody>
                {dados.itens.map((i) => {
                  const l = linhas[i.id];
                  const n = textoParaNumero(l?.qtd ?? "") ?? 0;
                  const menos = n > 0 && n < Number(i.quantidade);
                  return (
                    <tr key={i.id} data-remessa-item={i.id}>
                      <td>{i.item}{i.observacao ? <p className="text-[12.5px] text-suave">{i.observacao}</p> : null}</td>
                      <td>{i.loja_solicitante}</td>
                      <td className="text-right whitespace-nowrap">{qtd(i.quantidade)} {i.um}</td>
                      <td>
                        <input className="campo py-1" style={{ width: "6.5rem" }} inputMode="decimal" data-remessa-qtd
                               aria-label={`quantidade de ${i.item}`} value={l?.qtd ?? ""}
                               onChange={(e) => setLinhas((x) => ({ ...x, [i.id]: { ...x[i.id], qtd: e.target.value } }))} />
                      </td>
                      <td>
                        <select className="campo py-1" style={{ width: "auto" }} data-remessa-local aria-label={`de onde sai ${i.item}`}
                                value={l?.local ?? ""}
                                onChange={(e) => setLinhas((x) => ({ ...x, [i.id]: { ...x[i.id], local: e.target.value } }))}>
                          {i.locais.map((o) => (
                            <option key={o.id} value={o.id}>{o.nome} — {qtd(o.saldo)} {i.um}</option>
                          ))}
                        </select>
                      </td>
                      <td>
                        {menos ? (
                          <select className="campo py-1" style={{ width: "auto" }} data-remessa-restante
                                  aria-label={`o restante de ${i.item}`} value={l.restante}
                                  onChange={(e) => setLinhas((x) => ({ ...x, [i.id]: { ...x[i.id],
                                    restante: e.target.value as "COMPRAR" | "PENDENTE" } }))}>
                            <option value="COMPRAR">{qtd(Number(i.quantidade) - n)} {i.um}: comprar (ordem de compra)</option>
                            <option value="PENDENTE">{qtd(Number(i.quantidade) - n)} {i.um}: fica solicitado</option>
                          </select>
                        ) : <span className="text-suave">—</span>}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </Modal>
  );
}
