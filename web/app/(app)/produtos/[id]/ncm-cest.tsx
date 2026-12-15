"use client";

import { useEffect, useState } from "react";

import { Campo } from "@/components/ui";
import { buscarNcm, conferirFiscal, type ConferenciaFiscal, type NcmItem } from "@/lib/pdv-espelho";

/**
 * NCM e CEST com a descrição (migração 229, 15/12/2026). 🔑 Pedido do dono: *"o CEST e NCM no PDV aparece a
 * descrição do que é cada, podemos ter isto também"*. As tabelas são as oficiais (Receita/Siscomex e Convênio ICMS
 * 142/18), no Botané — a API do PDV não as tem.
 * - Embaixo de cada campo, a descrição; avisos quando o código não existe ou o CEST não é daquele NCM.
 * - "Buscar" acha o NCM pela descrição ("pão de forma"); os CESTs do NCM aparecem para escolher com um toque.
 * ⚠️ Rende os DOIS campos (fragmento): cabe na mesma grade do formulário, um em cada coluna.
 */
export default function NcmCest({ ncm, cest, podeEditar, mudar }: {
  ncm: string; cest: string; podeEditar: boolean; mudar: (campo: "ncm" | "cest", valor: string) => void;
}) {
  const [conf, setConf] = useState<ConferenciaFiscal | null>(null);
  const [busca, setBusca] = useState<string | null>(null);
  const [achados, setAchados] = useState<NcmItem[]>([]);

  useEffect(() => {
    if (!ncm.trim() && !cest.trim()) { setConf(null); return; }
    const t = setTimeout(() => { conferirFiscal(ncm, cest).then(setConf).catch(() => setConf(null)); }, 350);
    return () => clearTimeout(t);
  }, [ncm, cest]);

  useEffect(() => {
    if (busca === null || busca.trim().length < 2) { setAchados([]); return; }
    const t = setTimeout(() => { buscarNcm(busca).then((r) => setAchados(r.itens)).catch(() => setAchados([])); }, 300);
    return () => clearTimeout(t);
  }, [busca]);

  const aviso = (trecho: string) => conf?.avisos.find((a) => a.includes(trecho));
  const avisoNcm = conf?.avisos.find((a) => a.startsWith("O NCM") || a.startsWith("Este NCM"));
  const avisoCest = aviso("CEST");
  const sugeridos = (conf?.cests_sugeridos ?? []).filter((c) => c.codigo !== cest.replace(/\D/g, ""));

  return (
    <>
      <div className="flex flex-col gap-1" data-campo-ncm>
        <Campo rotulo="NCM" erro={avisoNcm}>
          <span className="flex gap-1.5">
            <input className="campo mono min-w-0 flex-1" disabled={!podeEditar} value={ncm} aria-label="NCM"
                   onChange={(e) => mudar("ncm", e.target.value)} />
            {podeEditar && (
              <button type="button" className="btn btn-terciario btn-pequeno" id="ncm-buscar"
                      onClick={() => setBusca(busca === null ? "" : null)}>
                {busca === null ? "Buscar" : "Fechar"}
              </button>
            )}
          </span>
        </Campo>
        {conf?.ncm && <span className="text-[12.5px] leading-snug text-suave" data-ncm-descricao>{conf.ncm.completa}</span>}
        {busca !== null && (
          <div className="rounded-lg border border-linha bg-superficie p-2" id="ncm-busca">
            <input className="campo" autoFocus placeholder="Descrição ou código (ex.: pão de forma, 1905)"
                   value={busca} onChange={(e) => setBusca(e.target.value)} />
            <ul className="mt-1 max-h-64 overflow-y-auto text-[13px]">
              {achados.map((n) => (
                <li key={n.codigo}>
                  <button type="button" className="w-full rounded px-2 py-1.5 text-left hover:bg-superficie2"
                          onClick={() => { mudar("ncm", n.codigo); setBusca(null); }}>
                    <span className="mono font-semibold">{n.codigo}</span>{" "}
                    <span className="text-suave">{n.completa}</span>
                  </button>
                </li>
              ))}
              {busca.trim().length >= 2 && !achados.length && <li className="px-2 py-1.5 text-suave">Nada encontrado.</li>}
            </ul>
          </div>
        )}
      </div>
      <div className="flex flex-col gap-1" data-campo-cest>
        <Campo rotulo="CEST" dica={conf?.cest || avisoCest ? undefined : "acompanha o NCM"} erro={avisoCest}>
          <input className="campo mono" disabled={!podeEditar} value={cest} aria-label="CEST"
                 onChange={(e) => mudar("cest", e.target.value)} />
        </Campo>
        {conf?.cest && <span className="text-[12.5px] leading-snug text-suave" data-cest-descricao>{conf.cest.descricao}</span>}
        {podeEditar && !cest.trim() && sugeridos.length > 0 && (
          <span className="text-[12.5px] text-suave">
            CEST deste NCM:{" "}
            {sugeridos.slice(0, 4).map((c) => (
              <button key={c.codigo} type="button" className="mr-1.5 underline decoration-dotted" title={c.descricao}
                      onClick={() => mudar("cest", c.codigo)}>{c.codigo}</button>
            ))}
            {sugeridos.length > 4 && `+${sugeridos.length - 4}`}
          </span>
        )}
      </div>
    </>
  );
}
