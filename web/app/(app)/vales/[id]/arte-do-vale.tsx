"use client";

/**
 * A arte do vale com as informações por cima: arraste com o mouse ou o dedo, ou use as setas.
 *
 * 🔑 **Tudo em % da imagem**, a mesma conta do PDF (`services/vales.py`): altura de linha 1,3,
 * Times ou Arial (as larguras de letra das fontes do PDF) e o texto que encolhe para caber.
 */

import { useEffect, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";

import { urlArquivo } from "@/lib/api";
import type { CampoNaArte, NomeDoCampo, OpcaoDeCampo, ValeModelo } from "@/lib/vales";

const FAMILIA = {
  SERIFA: '"Times New Roman", Times, "Liberation Serif", serif',
  SEM_SERIFA: 'Arial, Helvetica, "Liberation Sans", sans-serif',
};
const LADO = { ESQUERDA: "left", CENTRO: "center", DIREITA: "right" } as const;
const limitar = (v: number, max: number) => Math.round(Math.min(Math.max(v, 0), Math.max(max, 0)) * 100) / 100;

/** A caixa dentro da imagem. ⚠️ A altura dela é a da linha (1,3 × a letra). */
export const dentro = (c: CampoNaArte): CampoNaArte => ({
  ...c, x: limitar(c.x, 100 - c.largura), y: limitar(c.y, 100 - c.tamanho * 1.3),
});

export default function ArteDoVale({ vale, campos, opcoes, escolhido, editavel, aoEscolher, aoMover }: {
  vale: ValeModelo;
  campos: CampoNaArte[];
  opcoes: OpcaoDeCampo[];
  escolhido: NomeDoCampo | null;
  editavel: boolean;
  aoEscolher: (c: NomeDoCampo) => void;
  aoMover: (campo: NomeDoCampo, x: number, y: number) => void;
}) {
  const quadro = useRef<HTMLDivElement>(null);
  const pincel = useRef<CanvasRenderingContext2D | null>(null);
  const arrasto = useRef<{ id: number; px: number; py: number; x: number; y: number } | null>(null);
  const [medida, setMedida] = useState({ w: 0, h: 0 });

  useEffect(() => {
    const el = quadro.current;
    if (!el) return;
    const ver = () => setMedida({ w: el.clientWidth, h: el.clientHeight });
    const olho = new ResizeObserver(ver);
    olho.observe(el);
    ver();
    return () => olho.disconnect();
  }, [vale.imagem_url]);

  /** O tamanho da letra em pixel, encolhido se o texto não couber na caixa. */
  function letra(c: CampoNaArte, texto: string): number {
    const px = (c.tamanho / 100) * medida.h;
    if (!px) return 0;
    pincel.current ??= document.createElement("canvas").getContext("2d");
    if (!pincel.current) return px;
    // ⚠️ Medido em 100 px: em letra pequena o navegador arredonda e a conta sai torta.
    pincel.current.font = `${c.negrito ? 700 : 400} 100px ${FAMILIA[c.fonte]}`;
    const ocupa = (pincel.current.measureText(texto).width * px) / 100;
    const caixa = (c.largura / 100) * medida.w;
    return ocupa > caixa ? (px * caixa) / ocupa : px;
  }

  function mover(c: CampoNaArte, x: number, y: number) {
    const d = dentro({ ...c, x, y });
    aoMover(c.campo, d.x, d.y);
  }

  function pegar(e: PointerEvent<HTMLButtonElement>, c: CampoNaArte) {
    aoEscolher(c.campo);
    if (!editavel || e.button !== 0) return;
    e.currentTarget.setPointerCapture(e.pointerId);
    arrasto.current = { id: e.pointerId, px: e.clientX, py: e.clientY, x: c.x, y: c.y };
  }

  function arrastar(e: PointerEvent<HTMLButtonElement>, c: CampoNaArte) {
    const a = arrasto.current;
    if (!a || a.id !== e.pointerId || !medida.w || !medida.h) return;
    mover(c, a.x + ((e.clientX - a.px) / medida.w) * 100, a.y + ((e.clientY - a.py) / medida.h) * 100);
  }

  function teclar(e: KeyboardEvent<HTMLButtonElement>, c: CampoNaArte) {
    const passo = e.shiftKey ? 5 : 0.5;
    const [dx, dy] = ({ ArrowLeft: [-passo, 0], ArrowRight: [passo, 0], ArrowUp: [0, -passo], ArrowDown: [0, passo] } as
      Record<string, [number, number]>)[e.key] ?? [0, 0];
    if (!editavel || (!dx && !dy)) return;
    e.preventDefault();
    mover(c, c.x + dx, c.y + dy);
  }

  if (!vale.imagem_url || !vale.imagem_largura || !vale.imagem_altura) return null;

  return (
    <div ref={quadro} id="arte-do-vale" className="relative w-full select-none overflow-hidden rounded-md bg-white"
         style={{ aspectRatio: `${vale.imagem_largura} / ${vale.imagem_altura}` }}>
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={urlArquivo(vale.imagem_url) ?? ""} alt="imagem de fundo do vale" draggable={false}
           className="absolute inset-0 h-full w-full" />
      {campos.map((c) => {
        const op = opcoes.find((o) => o.campo === c.campo);
        // 03/12/2026: o texto livre aparece como foi escrito (é igual em todo vale).
        const texto = c.campo.startsWith("TEXTO") ? (c.texto || "Texto livre") : (op?.exemplo ?? c.campo);
        const px = letra(c, texto);
        return (
          <button key={c.campo} type="button" data-campo={c.campo} aria-pressed={escolhido === c.campo}
                  aria-label={`${op?.rotulo ?? c.campo}${editavel ? ": arraste ou use as setas para mover" : ""}`}
                  onPointerDown={(e) => pegar(e, c)} onPointerMove={(e) => arrastar(e, c)}
                  onPointerUp={() => { arrasto.current = null; }}
                  onPointerCancel={() => { arrasto.current = null; }}
                  onFocus={() => aoEscolher(c.campo)} onKeyDown={(e) => teclar(e, c)}
                  className={`absolute block overflow-visible whitespace-nowrap p-0 ${editavel ? "cursor-move touch-none" : ""}`}
                  style={{
                    left: `${c.x}%`, top: `${c.y}%`, width: `${c.largura}%`, height: (c.tamanho / 100) * medida.h * 1.3,
                    // ⚠️ Contorno, e não borda: a borda empurraria o texto e a tela mentiria sobre o papel.
                    outline: escolhido === c.campo ? "2px solid #2563eb" : "1px dashed rgba(37, 99, 235, .55)",
                    background: "transparent", border: 0, minHeight: 0,
                  }}>
            {/* Posição fixa pela linha de base, igual ao PDF, mesmo quando o texto encolhe. */}
            <span className="pointer-events-none absolute inset-x-0 block" data-texto
                  style={{
                    top: (c.tamanho / 100) * medida.h * 0.99 - px * 0.99, lineHeight: 1.3, fontSize: px,
                    fontFamily: FAMILIA[c.fonte], fontWeight: c.negrito ? 700 : 400, color: c.cor,
                    textAlign: LADO[c.alinhamento], letterSpacing: 0,
                  }}>
              {texto}
            </span>
          </button>
        );
      })}
    </div>
  );
}
