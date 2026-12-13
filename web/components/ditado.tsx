"use client";

import { useEffect, useRef, useState } from "react";

/**
 * 🔑 **Falar a lista** (pedido do dono, 13/12/2026: *"Podemos adicionar nesta lista a opção de microfone? onde o
 * usuario pode falar e o sistema vai preenchendo. So teria que encontrar uma forma de separar os itens, pode ser a
 * palavra, proximo, ou algo assim."*).
 *
 * Usa o reconhecimento de voz DO NAVEGADOR (Web Speech API: Chrome, Edge, Android e o Safari do iPhone): nada de
 * áudio passa pela API da casa e não custa nada. O texto vai entrando no campo enquanto a pessoa fala.
 * 🔑 **"próximo" (ou "próxima") separa os itens**: vira uma linha nova. Pausa NÃO separa — o navegador fecha uma
 * frase a cada respiro, e "batata… dez quilos" partido em duas linhas seriam dois itens.
 * ⚠️ Navegador sem a API (Firefox): o botão não aparece. Sem permissão do microfone: a frase diz o que fazer.
 * ⚠️ O Chrome encerra o ditado sozinho depois de um silêncio; enquanto a pessoa não clicar em Parar, ele religa.
 */

type Resultado = { isFinal: boolean; 0: { transcript: string } };
type EventoFala = { resultIndex: number; results: ArrayLike<Resultado> };
type Reconhecedor = {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  start: () => void;
  stop: () => void;
  onresult: ((e: EventoFala) => void) | null;
  onerror: ((e: { error: string }) => void) | null;
  onend: (() => void) | null;
};
type Construtor = new () => Reconhecedor;

function construtor(): Construtor | null {
  if (typeof window === "undefined") return null;
  const w = window as unknown as { SpeechRecognition?: Construtor; webkitSpeechRecognition?: Construtor };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
}

const SEPARADOR = /\s*\b(?:pr[oó]xim[oa]s?|pr[oó]ximo item)\b[\s,.;:]*/giu;

/** O que o navegador ouviu → o pedaço que entra no campo: "próximo" vira quebra de linha. */
export function falaParaTexto(fala: string): string {
  return fala.replace(SEPARADOR, "\n").replace(/[ \t]+\n/g, "\n");
}

/** Junta o pedaço ao texto do campo: na mesma linha (com espaço) ou começando a nova. */
export function juntarFala(texto: string, pedaco: string): string {
  if (!pedaco) return texto;
  if (!texto || texto.endsWith("\n")) return texto + pedaco.replace(/^\s+/, "");
  if (pedaco.startsWith("\n")) return texto.replace(/[ \t]+$/, "") + pedaco;
  return texto.replace(/[ \t]+$/, "") + " " + pedaco.replace(/^\s+/, "");
}

export default function BotaoDitado({ aoFalar, id }: {
  /** Recebe cada pedaço já fechado pelo navegador ("próximo" já virou "\n"). */
  aoFalar: (pedaco: string) => void;
  id?: string;
}) {
  const [suportado, setSuportado] = useState(false);
  const [ouvindo, setOuvindo] = useState(false);
  const [parcial, setParcial] = useState("");
  const [erro, setErro] = useState("");
  const rec = useRef<Reconhecedor | null>(null);
  const querOuvir = useRef(false);
  const aoFalarRef = useRef(aoFalar);
  aoFalarRef.current = aoFalar;

  // ⚠️ Decidido num efeito: no servidor não há `window`, e ler no render quebraria a hidratação.
  useEffect(() => { setSuportado(!!construtor()); }, []);
  useEffect(() => () => { querOuvir.current = false; rec.current?.stop(); }, []);

  function comecar() {
    const C = construtor();
    if (!C) return;
    setErro("");
    const r = new C();
    r.lang = "pt-BR";
    r.continuous = true;
    r.interimResults = true;
    r.onresult = (e) => {
      let meio = "";
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const res = e.results[i];
        const t = res[0].transcript;
        if (res.isFinal) aoFalarRef.current(falaParaTexto(t));
        else meio += t;
      }
      setParcial(meio);
    };
    r.onerror = (e) => {
      if (e.error === "no-speech" || e.error === "aborted") return;
      querOuvir.current = false;
      setErro(e.error === "not-allowed" || e.error === "service-not-allowed"
        ? "O navegador não deixou usar o microfone. Libere o microfone para este site (no cadeado ao lado do endereço) e tente de novo."
        : e.error === "network"
          ? "O reconhecimento de voz precisa de internet. Confira a conexão e tente de novo."
          : "Não deu para ouvir agora. Tente de novo.");
    };
    r.onend = () => {
      setParcial("");
      if (querOuvir.current) {
        try { r.start(); return; } catch { /* já parado de vez */ }
      }
      setOuvindo(false);
    };
    rec.current = r;
    querOuvir.current = true;
    try {
      r.start();
      setOuvindo(true);
    } catch {
      setErro("Não deu para ligar o microfone. Tente de novo.");
    }
  }

  function parar() {
    querOuvir.current = false;
    rec.current?.stop();
    setOuvindo(false);
  }

  if (!suportado) return null;
  return (
    <div className="flex flex-col gap-1.5">
      <button type="button" id={id} aria-pressed={ouvindo}
              className={`btn ${ouvindo ? "btn-primario animate-pulse" : "btn-secundario"} justify-center`}
              onClick={() => (ouvindo ? parar() : comecar())}>
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
             strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <rect x="9" y="3" width="6" height="11" rx="3" />
          <path d="M5 11a7 7 0 0 0 14 0M12 18v3" />
        </svg>
        {ouvindo ? "Parar de ouvir" : "Falar a lista"}
      </button>
      {ouvindo && (
        <p className="text-[13px] leading-snug text-suave" aria-live="polite">
          Fale um item e diga <b className="text-tinta">“próximo”</b> para passar ao seguinte.
          {parcial && <span className="mt-1 block italic text-tinta">{parcial}…</span>}
        </p>
      )}
      {erro && <p className="text-[13px] text-erro" role="alert">{erro}</p>}
    </div>
  );
}
