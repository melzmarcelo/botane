"use client";

import Link from "next/link";

import { Cartao } from "@/components/ui";
import { plural, reais } from "@/lib/numeros";
import type { Somas } from "@/lib/vendas-conferencia";

/**
 * 🔑 **Total como o PDV** (pedido do dono, 05/12/2026): o faturado do Botané é a venda de
 * produtos; o PDV soma o que o cliente pagou. Este quadro diz a diferença com nome — taxa de
 * entrega, acréscimos, reclassificadas e lançadas só no Botané — e leva à conferência dia a dia.
 * ⚠️ Só sem recorte e só em loja que usa o PDV (`tem_pdv`).
 */
export function ConferenciaPdv({ c, inicio, fim }: { c: Somas; inicio: string; fim: string }) {
  const zero = (v: number) => Math.abs(v) < 0.005;
  const linha = (rotulo: string, valor: number, sinal: string, sub: string, id: string) => (
    zero(valor) ? null : (
      <li className="flex items-baseline justify-between gap-3 py-1" data-painel-conferencia={id}>
        <span className="min-w-0">
          <span className="mr-1.5 inline-block w-3 text-center text-suave">{sinal}</span>{rotulo}
          {sub && <span className="ml-2 text-[12px] text-suave">{sub}</span>}
        </span>
        <span className="mono shrink-0">{reais(valor)}</span>
      </li>
    )
  );
  return (
    <Cartao>
      <div id="painel-vendas-conferencia">
        <div className="mb-2 flex items-baseline justify-between gap-3">
          <h2 className="text-[15px] font-bold">Conferência com o PDV</h2>
          <Link href={`/vendas/conferencia-pdv?de=${inicio}&ate=${fim}`} className="link-acao text-[13px]"
                id="painel-vendas-ir-conferencia">dia a dia ›</Link>
        </div>
        <ul className="divide-y divide-dashed divide-[var(--borda)] text-[14px]">
          <li className="flex items-baseline justify-between gap-3 py-1 font-semibold">
            <span>Faturado no Botané</span><span className="mono">{reais(c.botane.valor)}</span>
          </li>
          {linha("Taxa de entrega", c.taxa_entrega.valor, "+", plural(c.taxa_entrega.cupons, "cupom", "cupons"), "taxa_entrega")}
          {linha("Acréscimos", c.acrescimo.valor, "+", plural(c.acrescimo.cupons, "cupom", "cupons"), "acrescimo")}
          {linha("Reclassificadas no Botané", c.reclassificadas.valor, "+", "consumo, perda, prêmio…", "reclassificadas")}
          {linha("Lançadas só no Botané", c.so_botane.valor, "−", plural(c.so_botane.cupons, "documento", "documentos"), "so_botane")}
          <li className="flex items-baseline justify-between gap-3 py-1 font-bold" data-painel-conferencia="pdv">
            <span>Total como o PDV</span><span className="mono">{reais(c.pdv.valor)}</span>
          </li>
        </ul>
        <p className="mt-2 text-[12.5px] text-suave">
          {zero(c.diferenca)
            ? "O faturado é igual ao total do PDV."
            : <>O PDV soma o que o cliente pagou, taxa de entrega incluída. O faturado é a venda de produtos (a
              base do CMV) e inclui o que foi lançado só aqui.</>}
        </p>
      </div>
    </Cartao>
  );
}
