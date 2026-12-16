"use client";

import { useEffect, useState } from "react";

import { CampoMoeda } from "@/components/ui";
import { moedaParaNumero, numeroParaMoeda } from "@/lib/numeros";
import { CONDICOES, MEIOS, previaTotais, subtotalDe, type PreviaTotais, type Valores } from "@/lib/orcamentos";
import { reais } from "@/lib/pedidos";

/**
 * Taxa, desconto, condição de pagamento e o resumo (215).
 *
 * 🔑 Decisões do dono (14/12/2026): o sinal é escolhido em cada pedido (valor ou % do total); o faturado (empresa paga
 * no vencimento) não trava a entrega. A prévia é só da tela: quem calcula de verdade é o servidor.
 * 🔑 221 (15/12/2026): a MONTAGEM do espaço (ao lado da entrega, aparece sempre — o evento pode ser retirado e
 * montado) e o DESCONTO POR QUANTIDADE da loja, com a caixinha para tirar neste caso. O resumo vem do servidor
 * (`/orcamentos/previa-totais`, o mesmo cálculo de quem grava): a regra olha a categoria de cada produto.
 */
export default function EditorDePagamento({ v, aoMudar, entrega }: {
  v: Valores; aoMudar: (p: Partial<Valores>) => void; entrega: boolean;
}) {
  const [previa, setPrevia] = useState<PreviaTotais | null>(null);
  const chave = JSON.stringify([v.itens.map((i) => [i.id_produto, i.nome, i.quantidade, i.preco_unitario]),
                                entrega ? v.taxa_entrega : 0, v.taxa_montagem, v.desconto, v.aplicar_desconto_quantidade]);
  useEffect(() => {
    if (!v.itens.length || v.itens.some((i) => !i.quantidade)) { setPrevia(null); return; }
    const t = setTimeout(() => { previaTotais(v, entrega).then(setPrevia).catch(() => setPrevia(null)); }, 350);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [chave]);
  const sub = subtotalDe(v.itens);
  const dq = previa?.desconto_quantidade ?? 0;
  const total = Math.round((sub + (entrega ? v.taxa_entrega : 0) + (v.taxa_montagem || 0) - dq - v.desconto) * 100) / 100;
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
        <label><span className="rotulo-campo">Montagem do espaço<span className="rotulo-opcional">opcional</span></span>
          <div className="mt-1.5" id="casa-montagem"><CampoMoeda valor={numeroParaMoeda(v.taxa_montagem || null)} placeholder="0,00"
               aoMudar={(x) => aoMudar({ taxa_montagem: moedaParaNumero(x) ?? 0 })} /></div></label>
        <label><span className="rotulo-campo">Desconto</span>
          <div className="mt-1.5" id="casa-desconto"><CampoMoeda valor={numeroParaMoeda(v.desconto || null)} placeholder="0,00"
               aoMudar={(x) => aoMudar({ desconto: moedaParaNumero(x) ?? 0 })} /></div></label>
      </div>

      {previa?.regra.ativo && (
        <label className="flex items-start gap-2.5 rounded-lg border border-linha p-3" id="casa-desconto-quantidade">
          <input type="checkbox" className="mt-0.5 h-5 w-5" checked={v.aplicar_desconto_quantidade}
                 onChange={(e) => aoMudar({ aplicar_desconto_quantidade: e.target.checked })} />
          <span className="text-[14px]">
            <b>Desconto por quantidade</b>: {previa.regra.percentual.toLocaleString("pt-BR")}% em todo produto pedido acima de{" "}
            {previa.regra.a_partir_de.toLocaleString("pt-BR")} unidades, sobre a quantidade inteira (entrega, montagem e
            bebidas não entram)
            {v.aplicar_desconto_quantidade && previa.desconto_quantidade_itens.length > 0 && (
              <span className="mt-1 block text-[13px] text-suave" data-dq-itens>
                {previa.desconto_quantidade_itens.map((i) =>
                  `${i.nome}: ${i.com_desconto.toLocaleString("pt-BR")} un. − ${reais(i.valor)}`).join(" · ")}
              </span>
            )}
            {v.aplicar_desconto_quantidade && previa.desconto_quantidade_itens.length === 0 && (
              <span className="mt-1 block text-[13px] text-suave">nenhum produto passou do limite</span>
            )}
          </span>
        </label>
      )}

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
      {v.meio_pagamento === "OUTRO" && (
        <label><span className="rotulo-campo">Descrição do meio<span className="rotulo-opcional">opcional</span></span>
          <input id="casa-meio-descricao" className="campo mt-1.5" maxLength={80} placeholder="ex.: vale-refeição, permuta"
                 value={v.meio_pagamento_descricao ?? ""} onChange={(e) => aoMudar({ meio_pagamento_descricao: e.target.value })} /></label>
      )}

      <label><span className="rotulo-campo">Observações<span className="rotulo-opcional">opcional</span></span>
        <textarea className="campo mt-1.5 min-h-[70px]" value={v.observacao} maxLength={1000}
                  onChange={(e) => aoMudar({ observacao: e.target.value })} /></label>

      <dl className="grid grid-cols-[1fr_auto] gap-x-4 gap-y-1 rounded-lg bg-papel p-3 text-[14px]" data-resumo-casa>
        <dt className="text-suave">Itens</dt><dd className="num">{reais(sub)}</dd>
        {entrega && v.taxa_entrega > 0 && <><dt className="text-suave">Entrega</dt><dd className="num">{reais(v.taxa_entrega)}</dd></>}
        {v.taxa_montagem > 0 && <><dt className="text-suave">Montagem do espaço</dt><dd className="num">{reais(v.taxa_montagem)}</dd></>}
        {dq > 0 && <><dt className="text-suave">Desconto por quantidade</dt><dd className="num" data-dq-total>− {reais(dq)}</dd></>}
        {v.desconto > 0 && <><dt className="text-suave">Desconto</dt><dd className="num">− {reais(v.desconto)}</dd></>}
        <dt className="font-semibold">Total</dt><dd className="num font-semibold" data-total-casa>{reais(total)}</dd>
      </dl>
    </div>
  );
}
