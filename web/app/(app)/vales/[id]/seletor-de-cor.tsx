"use client";

import { useEffect, useState } from "react";

/**
 * A cor de uma informação da arte (03/12/2026, pedido do dono: "as variáveis do cadastro dos vales com as
 * cores configuráveis"). A cor já existia por informação, mas só como o quadradinho do navegador dentro do
 * "ajustar" — ninguém achava. Aqui: o seletor, o código (#RRGGBB) para copiar a cor exata da arte, as cores
 * rápidas e, por fora, "Usar esta cor em todas".
 * ⚠️ O servidor aceita só `#` + 6 dígitos hexadecimais (`CampoNaArte.cor`): o código digitado só vale inteiro.
 */

export const CORES_RAPIDAS: { cor: string; nome: string }[] = [
  { cor: "#2F2A22", nome: "Grafite (padrão)" },
  { cor: "#000000", nome: "Preto" },
  { cor: "#FFFFFF", nome: "Branco" },
  { cor: "#2F6B4F", nome: "Verde" },
  { cor: "#B08A3E", nome: "Dourado" },
  { cor: "#8C2F39", nome: "Vinho" },
];

const valida = (c: string) => /^#[0-9A-Fa-f]{6}$/.test(c);

export default function SeletorDeCor({ valor, aoMudar, desligado, id }: {
  valor: string; aoMudar: (cor: string) => void; desligado?: boolean; id?: string;
}) {
  const [texto, setTexto] = useState(valor.toUpperCase());
  useEffect(() => setTexto(valor.toUpperCase()), [valor]);

  const digitar = (t: string) => {
    let v = t.trim().toUpperCase();
    if (v && !v.startsWith("#")) v = `#${v}`;
    setTexto(v.slice(0, 7));
    if (valida(v)) aoMudar(v);
  };

  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center gap-2">
        <input type="color" id={id} aria-label="Escolher a cor" value={valor} disabled={desligado}
               className="h-10 w-14 cursor-pointer rounded border border-linha bg-transparent p-0.5"
               onChange={(e) => aoMudar(e.target.value.toUpperCase())} />
        <input className="campo mono w-[110px] uppercase" aria-label="Código da cor" value={texto}
               id={id ? `${id}-codigo` : undefined} disabled={desligado} maxLength={7} placeholder="#2F2A22"
               onChange={(e) => digitar(e.target.value)}
               onBlur={() => !valida(texto) && setTexto(valor.toUpperCase())} />
      </div>
      <div className="flex flex-wrap gap-1.5" role="group" aria-label="Cores rápidas">
        {CORES_RAPIDAS.map((c) => (
          <button key={c.cor} type="button" title={c.nome} aria-label={c.nome} disabled={desligado}
                  data-cor-rapida={c.cor} aria-pressed={valor.toUpperCase() === c.cor}
                  onClick={() => aoMudar(c.cor)}
                  className={`h-7 w-7 rounded-full border ${valor.toUpperCase() === c.cor ? "ring-2 ring-erva ring-offset-1" : ""} border-linha`}
                  style={{ background: c.cor }} />
        ))}
      </div>
    </div>
  );
}
