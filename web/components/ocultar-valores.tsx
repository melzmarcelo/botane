"use client";

/**
 * 🔑 Esconder valores (melhoria #7, 17/12/2026, pedido do dono: "a opção de esconder os valores, como no app do
 * banco"). O olho do topo borra TODO valor em reais do sistema; tocar num valor mostra só ele, por alguns segundos.
 *
 * 🔑 **Por texto, não por tela.** Em vez de mexer em centenas de `reais(...)`, um vigia (MutationObserver) marca o
 * elemento que mostra "R$" com `.valor-oculto`, e o CSS borra quando `<html data-ocultar-valores>`. Assim nenhuma tela
 * fica de fora, nem as que vierem depois. Quantidade e data continuam à vista: não são dinheiro.
 * ⚠️ **Só acrescenta CLASSE, nunca mexe nos nós de texto.** Partir o texto para embrulhar só o valor deixaria o React
 * atualizando um nó que saiu da página — o valor ficaria velho na tela sem ninguém ver.
 * ⚠️ A escolha é DO APARELHO (localStorage): o tablet do balcão fica escondido, o computador do escritório não.
 * Impressão e PDF saem com os valores (globals.css, `@media print`): documento é documento.
 */

import { useEffect, useState } from "react";

const CHAVE = "botane.ocultar_valores";
const EVENTO = "botane:ocultar-valores";
const ATRIBUTO = "data-ocultar-valores";

const ligado = () => typeof window !== "undefined" && localStorage.getItem(CHAVE) === "1";

function aplicar(sim: boolean) {
  if (sim) document.documentElement.setAttribute(ATRIBUTO, "");
  else document.documentElement.removeAttribute(ATRIBUTO);
}

/** Marca com `.valor-oculto` o elemento de cada texto que tem "R$". */
function marcar(raiz: Node) {
  const andar = document.createTreeWalker(raiz, NodeFilter.SHOW_TEXT, {
    acceptNode: (n) => (n.nodeValue && n.nodeValue.includes("R$") ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_SKIP),
  });
  for (let n = andar.nextNode(); n; n = andar.nextNode()) {
    const el = n.parentElement;
    if (el && !el.classList.contains("valor-oculto") && !el.closest("script,style,textarea,title")) {
      el.classList.add("valor-oculto");
    }
  }
}

/** O vigia: sem UI, montado uma vez na casca do sistema. */
export function VigiaDeValores() {
  useEffect(() => {
    aplicar(ligado());
    let pendente = 0;
    const varrer = () => {
      pendente = 0;
      if (document.documentElement.hasAttribute(ATRIBUTO)) marcar(document.body);
    };
    const agendar = () => { if (!pendente) pendente = requestAnimationFrame(varrer); };
    const vigia = new MutationObserver(agendar);
    // ⚠️ `class` também: o React reescreve o className ao re-renderizar, e a marca sumiria.
    vigia.observe(document.body, { subtree: true, childList: true, characterData: true,
                                   attributes: true, attributeFilter: ["class"] });
    const aoMudar = () => { aplicar(ligado()); agendar(); };
    window.addEventListener(EVENTO, aoMudar);
    window.addEventListener("storage", aoMudar);
    // Tocar num valor borrado mostra só ele, por 5 segundos (o toque não segue para o link/botão de baixo).
    const aoTocar = (e: MouseEvent) => {
      if (!document.documentElement.hasAttribute(ATRIBUTO)) return;
      const el = (e.target as Element | null)?.closest?.(".valor-oculto");
      if (!el || el.classList.contains("valor-revelado")) return;
      e.preventDefault();
      e.stopPropagation();
      el.classList.add("valor-revelado");
      window.setTimeout(() => el.classList.remove("valor-revelado"), 5000);
    };
    document.addEventListener("click", aoTocar, true);
    agendar();
    return () => {
      vigia.disconnect();
      if (pendente) cancelAnimationFrame(pendente);
      window.removeEventListener(EVENTO, aoMudar);
      window.removeEventListener("storage", aoMudar);
      document.removeEventListener("click", aoTocar, true);
    };
  }, []);
  return null;
}

function useOculto(): [boolean, () => void] {
  const [oculto, setOculto] = useState(false);
  useEffect(() => {
    setOculto(ligado());
    const aoMudar = () => setOculto(ligado());
    window.addEventListener(EVENTO, aoMudar);
    return () => window.removeEventListener(EVENTO, aoMudar);
  }, []);
  const alternar = () => {
    localStorage.setItem(CHAVE, ligado() ? "0" : "1");
    window.dispatchEvent(new Event(EVENTO));
  };
  return [oculto, alternar];
}

/** No menu do usuário, para o celular — no topo dele o olho encavalava no seletor de loja (1.4.07). */
export function ItemOcultarValores({ className = "", aoClicar }: { className?: string; aoClicar?: () => void }) {
  const [oculto, alternar] = useOculto();
  return (
    <button type="button" id="ocultar-valores-menu" className={className}
            onClick={() => { alternar(); aoClicar?.(); }}>
      {oculto ? "Mostrar os valores" : "Esconder os valores"}
    </button>
  );
}

/** O olho do topo. */
export function BotaoOcultarValores({ className = "" }: { className?: string }) {
  const [oculto, alternar] = useOculto();
  const rotulo = oculto ? "Mostrar os valores" : "Esconder os valores";
  return (
    <button type="button" id="ocultar-valores" aria-pressed={oculto} aria-label={rotulo} title={rotulo}
            onClick={alternar}
            className={`h-10 w-10 shrink-0 items-center justify-center rounded-[10px] text-suave hover:bg-superficie2 hover:text-tinta ${className}`}>
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
           strokeLinecap="round" strokeLinejoin="round" aria-hidden>
        {oculto ? (
          <path d="M3 3l18 18 M10.6 5.1A9.8 9.8 0 0 1 12 5c6 0 9.5 7 9.5 7a17 17 0 0 1-3.2 4 M6.6 6.6A17 17 0 0 0 2.5 12S6 19 12 19a9.6 9.6 0 0 0 5.4-1.6 M9.9 9.9a3 3 0 0 0 4.2 4.2" />
        ) : (
          <path d="M2.5 12S6 5 12 5s9.5 7 9.5 7-3.5 7-9.5 7-9.5-7-9.5-7z M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z" />
        )}
      </svg>
    </button>
  );
}
