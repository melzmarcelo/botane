"use client";

import { useState, type ReactNode } from "react";

/**
 * Os filtros que não são do dia, recolhidos atrás de um botão — só abaixo de `lg`.
 *
 * 🔑 **Etapa 1 do celular (14/12/2026, pedido do dono).** Em Produtos, a busca vinha com cinco
 * seletores embaixo, cada um na largura toda: a lista começava na terceira tela. Aqui a busca
 * fica à vista e o resto mora em "Filtros · N", onde N diz quantos estão valendo — filtro
 * escondido que filtra sem avisar é pior que filtro à vista.
 *
 * ⚠️ No computador o invólucro é `display: contents`: os campos continuam filhos da mesma linha
 * flex de antes, e nada muda. Os campos ficam MONTADOS mesmo recolhidos (só escondidos): o
 * estado deles está na URL e os roteiros de navegador os acham pelo id.
 */
export default function FiltrosRecolhidos({ ativos, children }: { ativos: number; children: ReactNode }) {
  const [aberto, setAberto] = useState(false);
  return (
    <>
      <button type="button" className="filtros-botao btn btn-secundario self-start" aria-expanded={aberto}
              onClick={() => setAberto((a) => !a)}>
        Filtros{ativos ? ` · ${ativos}` : ""} <span aria-hidden>{aberto ? "▴" : "▾"}</span>
      </button>
      <div className={`filtros-mais${aberto ? " aberto" : ""}`}>{children}</div>
    </>
  );
}
