"use client";

import { useState } from "react";

import { Modal } from "@/components/ui";

/**
 * A faixa de filtros: as situações de uma lista, uma ao lado da outra.
 *
 * 🔑 **Etapa 1 do celular (14/12/2026, pedido do dono).** Em Pedidos, a primeira tela do celular era
 * só busca, data e ONZE botões de situação quebrando em cinco linhas: nenhum pedido à vista sem
 * rolar. Aqui, abaixo de `lg`, a faixa é UMA fileira que rola de lado, só com as `principais`
 * (as do dia); as demais vão para a folha de "Mais situações". A escolhida aparece sempre, mesmo
 * sendo das outras. No computador, todas lado a lado, como antes.
 *
 * ⚠️ Os botões continuam `role="tab"` com `aria-selected`, dentro de um `role="tablist"` com o
 * `rotulo` — é o que os roteiros de navegador procuram.
 */
export type OpcaoDeFiltro = { v: string; r: string; n?: number | null };

export default function FaixaDeFiltros({
  rotulo,
  opcoes,
  valor,
  aoEscolher,
  principais = 5,
}: {
  rotulo: string;
  opcoes: OpcaoDeFiltro[];
  valor: string;
  aoEscolher: (v: string) => void;
  /** Quantas ficam à vista no celular (as primeiras da lista). */
  principais?: number;
}) {
  const [folha, setFolha] = useState(false);
  const extras = opcoes.slice(principais);
  return (
    <>
      <div className="faixa-filtros" role="tablist" aria-label={rotulo}>
        {opcoes.map((x, i) => (
          <button key={x.v} type="button" role="tab" aria-selected={valor === x.v}
                  className={`faixa-filtro${i >= principais ? " faixa-extra" : ""}`}
                  onClick={() => aoEscolher(x.v)}>
            {x.r}
            {x.n != null && <span className="faixa-n">{x.n}</span>}
          </button>
        ))}
        {extras.length > 0 && (
          <button type="button" className="faixa-filtro faixa-mais" aria-haspopup="dialog" onClick={() => setFolha(true)}>
            Mais situações <span aria-hidden>▾</span>
          </button>
        )}
      </div>
      {folha && (
        <Modal titulo={rotulo[0].toUpperCase() + rotulo.slice(1)} aoFechar={() => setFolha(false)} largura="480px">
          <div className="flex flex-col gap-2">
            {opcoes.map((x) => (
              <button key={x.v} type="button"
                      className={`btn justify-between ${valor === x.v ? "btn-primario" : "btn-secundario"}`}
                      onClick={() => { aoEscolher(x.v); setFolha(false); }}>
                <span>{x.r}</span>
                {x.n != null && <span className="font-extrabold">{x.n}</span>}
              </button>
            ))}
          </div>
        </Modal>
      )}
    </>
  );
}
