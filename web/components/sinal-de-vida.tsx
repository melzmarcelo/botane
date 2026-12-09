"use client";

import { useEffect } from "react";

/** O sistema rodou: avisa a guarda do navegador antigo (`guarda-navegador.tsx`), que então não mostra nada. */
export default function SinalDeVida() {
  useEffect(() => {
    (window as unknown as { __botaneVivo?: () => void }).__botaneVivo?.();
  }, []);
  return null;
}
