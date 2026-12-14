"use client";

import { CampoMoeda } from "@/components/ui";
import { moedaParaNumero, numeroParaMoeda } from "@/lib/numeros";
import { CONDICOES, MEIOS, subtotalDe, type Valores } from "@/lib/orcamentos";
import { reais } from "@/lib/pedidos";

/**
 * Taxa, desconto, condição de pagamento e o resumo (215).
 *
 * 🔑 Decisões do dono (14/12/2026): o sinal é escolhido em cada pedido (valor ou % do total); o faturado (empresa paga
 * no vencimento) não trava a entrega. A prévia é só da tela: quem calcula de verdade é o servidor.
 */
export default function EditorDePagamento({ v, aoMudar, entrega }: {
  v: Valores; aoMudar: (p: Partial<Valores>) => void; entrega: boolean;
}) {
  const sub = subtotalDe(v.itens);
  const total = Math.round((sub + (entrega ? v.taxa_entrega : 0) - v.desconto) * 100) / 100;
  const resto = v.condicao_pagamento === "SINAL" && v.sinal_valor ? Math.round((total - v.sinal_valor) * 100) / 100 : null;
  const pct = (p: number) => aoMudar({ sinal_valor: Math.round(total * p) / 100 });

  return (
    <div className="flex flex-col gap-4">
      <div className="grid gap-3 sm:grid-cols-2">
        {entrega && (
          <label><span className="rotulo-campo">Taxa de entrega</span>
            <div className="mt-1.5" id="casa-taxa"><CampoMoeda valor={numeroParaMoeda(v.taxa_entrega || null)} placeholder="0,00"
                 aoMudar={(x) => aoMudar({ taxa_entrega: moedaParaNumero(x) ?? 0 })} /></div></label>
        )}
        <label><span className="rotulo-campo">Desconto</span>
          <div className="mt-1.5" id="casa-desconto"><CampoMoeda valor={numeroParaMoeda(v.desconto || null)} placeholder="0,00"
               aoMudar={(x) => aoMudar({ desconto: moedaParaNumero(x) ?? 0 })} /></div></label>
      </div>

      <div>
        <span className="rotulo-campo">Condição de pagamento</span>
        <div className="mt-1.5 grid gap-2 sm:grid-cols-2" role="radiogroup" aria-label="condição de pagamento">
          {CONDICOES.map((c) => (
            <button key={c.v} type="button" role="radio" aria-checked={v.condicao_pagamento === c.v} data-condicao={c.v}
                    className={`rounded-lg border px-3 py-2 text-left ${v.condicao_pagamento === c.v ? "border-erva bg-erva-claro" : "border-linha bg-superficie"}`}
                    onClick={() => aoMudar({ condicao_pagamento: c.v })}>
              <span className="block font-semibold">{c.r}</span>
              <span className="block text-[12.5px] text-suave">{c.dica}</span>
            </button>
          ))}
        </div>
      </div>

      {v.condicao_pagamento === "SINAL" && (
        <div className="flex flex-wrap items-end gap-2">
          <label className="w-[160px]"><span className="rotulo-campo">Valor do sinal</span>
            <div className="mt-1.5" id="casa-sinal"><CampoMoeda valor={numeroParaMoeda(v.sinal_valor)} placeholder="0,00"
                 aoMudar={(x) => aoMudar({ sinal_valor: moedaParaNumero(x) })} /></div></label>
          {[30, 50].map((p) => (
            <button key={p} type="button" className="btn btn-secundario px-3" onClick={() => pct(p)}>{p}%</button>
          ))}
          {resto !== null && <span className="py-2 text-[13.5px] text-suave">restante na entrega: <b className="num">{reais(resto)}</b></span>}
        </div>
      )}
      {v.condicao_pagamento === "FATURADO" && (
        <label className="w-[200px]"><span className="rotulo-campo">Vencimento</span>
          <input id="casa-vencimento" className="campo mono mt-1.5" type="date" value={v.faturado_vencimento ?? ""}
                 onChange={(e) => aoMudar({ faturado_vencimento: e.target.value || null })} /></label>
      )}

      <label><span className="rotulo-campo">Meio de pagamento<span className="rotulo-opcional">opcional</span></span>
        <select className="campo mt-1.5" value={v.meio_pagamento ?? ""} id="casa-meio"
                onChange={(e) => aoMudar({ meio_pagamento: (e.target.value || null) as Valores["meio_pagamento"] })}>
          <option value="">a combinar</option>
          {MEIOS.map((m) => <option key={m.v} value={m.v}>{m.r}</option>)}
        </select></label>

      <label><span className="rotulo-campo">Observações<span className="rotulo-opcional">opcional</span></span>
        <textarea className="campo mt-1.5 min-h-[70px]" value={v.observacao} maxLength={1000}
                  onChange={(e) => aoMudar({ observacao: e.target.value })} /></label>

      <dl className="grid grid-cols-[1fr_auto] gap-x-4 gap-y-1 rounded-lg bg-papel p-3 text-[14px]" data-resumo-casa>
        <dt className="text-suave">Itens</dt><dd className="num">{reais(sub)}</dd>
        {entrega && v.taxa_entrega > 0 && <><dt className="text-suave">Entrega</dt><dd className="num">{reais(v.taxa_entrega)}</dd></>}
        {v.desconto > 0 && <><dt className="text-suave">Desconto</dt><dd className="num">− {reais(v.desconto)}</dd></>}
        <dt className="font-semibold">Total</dt><dd className="num font-semibold" data-total-casa>{reais(total)}</dd>
      </dl>
    </div>
  );
}
