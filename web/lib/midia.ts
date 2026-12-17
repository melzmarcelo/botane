"use client";

import { useSyncExternalStore } from "react";

/**
 * 🔑 **É computador?** (1.5.02, 17/12/2026) — a largura do `lg` do Tailwind (1024px).
 * No computador a moldura é a do protótipo: SEM barra no topo, com a marca, a loja, a busca e quem
 * entrou na lateral. No celular e no tablet em pé continua a barra do topo com a gaveta.
 * ⚠️ É um hook, e não só CSS, de propósito: as duas molduras levam os MESMOS ids (`#menu-busca`,
 * `#sino-alertas`, `#menu-usuario`…) e buscam os alertas — montar as duas e esconder uma duplicaria
 * os ids e as buscas.
 */
const CONSULTA = "(min-width: 1024px)";

function assinar(aoMudar: () => void) {
  const m = window.matchMedia(CONSULTA);
  m.addEventListener("change", aoMudar);
  return () => m.removeEventListener("change", aoMudar);
}

export function useEhComputador(): boolean {
  return useSyncExternalStore(assinar, () => window.matchMedia(CONSULTA).matches, () => false);
}
