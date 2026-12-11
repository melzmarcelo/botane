"use client";

import { useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import { Confirmacao } from "@/components/ui";
import { qtd } from "@/lib/numeros";
import { alterarDataDaRemessa, enviarRemessa, ItemSolicitado, tirarDaRemessa } from "@/lib/solicitados";

/**
 * A remessa PROGRAMADA (209, 11/12/2026, pedido do dono: "nesta remessa colocar a data para envio"): montada pela
 * tela de solicitações, ainda mexível — muda a data, tira item (volta para Solicitados) — e só no "Enviar" vira
 * "a caminho", conta como em trânsito e a loja que pediu pode receber.
 */
export default function RemessaProgramada({ id, dataEnvio, solicitados, podeMexer, loja, aoMudar }: {
  id: number;
  dataEnvio: string | null;
  solicitados: ItemSolicitado[];
  podeMexer: boolean;
  loja: string;
  aoMudar: () => void;
}) {
  const aviso = useAviso();
  const [data, setData] = useState(dataEnvio?.slice(0, 10) ?? "");
  const [ocupado, setOcupado] = useState(false);
  const [confirmar, setConfirmar] = useState(false);

  async function rodar(fn: () => Promise<{ message: string }>) {
    setOcupado(true);
    try {
      aviso.sucesso((await fn()).message);
      aoMudar();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível");
    } finally {
      setOcupado(false);
      setConfirmar(false);
    }
  }

  return (
    <section className="cartao p-5 print:hidden" id="remessa-programada">
      <h2 className="text-[17px] font-semibold">Remessa programada</h2>
      <p className="mt-1 max-w-[72ch] text-suave">
        Ainda não saiu: dá para mudar a data e tirar itens. Ao <strong className="text-tinta">enviar</strong>, ela vai a
        caminho e {loja} pode receber. O estoque só muda no recebimento.
      </p>
      {podeMexer && (
        <div className="mt-4 flex flex-wrap items-end gap-3">
          <label className="flex flex-col gap-1">
            <span className="rotulo-campo">Data para envio</span>
            <input type="date" className="campo" id="programada-data" style={{ width: "auto" }} value={data}
                   onChange={(e) => setData(e.target.value)} />
          </label>
          <button type="button" className="btn btn-secundario" id="programada-salvar-data"
                  disabled={ocupado || data === (dataEnvio?.slice(0, 10) ?? "")}
                  onClick={() => void rodar(() => alterarDataDaRemessa(id, data || null))}>
            Salvar data
          </button>
          <button type="button" className="btn btn-primario sm:ml-auto" id="programada-enviar" disabled={ocupado}
                  onClick={() => setConfirmar(true)}>
            Enviar remessa
          </button>
        </div>
      )}
      {!!solicitados.length && (
        <div className="mt-5">
          <h3 className="text-[15px] font-semibold">Pedidos que ela leva</h3>
          <ul className="mt-2 flex flex-col divide-y divide-linha" id="programada-pedidos">
            {solicitados.map((s) => (
              <li key={s.id} data-pedido-remessa={s.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                <span>
                  <strong>{qtd(s.qtd_remessa ?? s.quantidade)} {s.um}</strong> · {s.item}
                  <span className="block text-[13px] text-suave">
                    pedido {qtd(s.quantidade)} {s.um} por {s.pedido_por ?? "—"}{s.observacao ? ` · ${s.observacao}` : ""}
                  </span>
                </span>
                {podeMexer && (
                  <button type="button" className="btn btn-secundario py-1" data-tirar={s.id} disabled={ocupado}
                          onClick={() => void rodar(() => tirarDaRemessa(id, [s.id]))}>
                    Tirar da remessa
                  </button>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
      {confirmar && (
        <Confirmacao titulo={`Enviar a remessa nº ${id}?`} rotuloConfirmar="Enviar" ocupado={ocupado}
                     aoConfirmar={() => void rodar(() => enviarRemessa(id))} aoCancelar={() => setConfirmar(false)}>
          Ela vai a caminho de {loja}, que é avisada e pode conferir e receber. Depois de enviada, não dá mais para mexer
          nos itens (só cancelar).
        </Confirmacao>
      )}
    </section>
  );
}
