"use client";

import { Cartao } from "@/components/ui";
import { corDaLoja } from "@/lib/escopo";
import { useSessao } from "@/lib/sessao";

/**
 * 🔑 (09/12/2026, pedido do dono) "Por loja": quando a tela mostra a REDE (ou mais de uma loja), as mesmas contas
 * lado a lado, uma linha por loja, com a cor de cada uma. Recebe as linhas prontas da API (`por_loja`) e quais
 * colunas mostrar. Some sozinho com menos de duas linhas.
 */
export type ColunaPorLoja<T> = { chave: keyof T & string; rotulo: string; formato?: (v: T[keyof T]) => string };

export default function ComparacaoPorLoja<T extends { id_unidade: number; loja: string }>({
  linhas, colunas, descricao,
}: { linhas: T[]; colunas: ColunaPorLoja<T>[]; descricao?: string }) {
  const { eu } = useSessao();
  if (linhas.length < 2) return null;
  const lojas = eu?.unidades ?? [];
  return (
    <Cartao titulo="Por loja" descricao={descricao ?? "As mesmas contas, separadas por loja."}>
      <div className="grid-rolante" id="comparacao-por-loja">
        <table className="tabela">
          <thead>
            <tr>
              <th>Loja</th>
              {colunas.map((c) => <th key={c.chave} className="text-right">{c.rotulo}</th>)}
            </tr>
          </thead>
          <tbody>
            {linhas.map((l) => (
              <tr key={l.id_unidade} data-por-loja={l.id_unidade}>
                <td><span aria-hidden style={{ color: corDaLoja(l.id_unidade, lojas).forte }}>●</span> {l.loja}</td>
                {colunas.map((c) => (
                  <td key={c.chave} className="mono text-right">
                    {c.formato ? c.formato(l[c.chave]) : Number(l[c.chave] ?? 0).toLocaleString("pt-BR")}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Cartao>
  );
}
