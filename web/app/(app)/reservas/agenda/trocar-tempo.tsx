"use client";

import { useEffect, useState } from "react";

import { api } from "@/lib/api";

import { OpcaoDuracao, rotuloDuracao } from "../escolher-horario";

/** O que a pessoa escolheu: uma opção da casa ou um tempo digitado. `undefined` = não mexeu. */
export type TempoEscolhido = { id_duracao: number } | { permanencia_min: number } | undefined;

/**
 * 🔑 (11/12/2026, pedido do dono) "Permitir alterar o tempo de permanência nas reservas já realizadas": as opções
 * da casa e um tempo qualquer ("Outro tempo"). Vale também para quem JÁ SENTOU — o grupo que resolve ficar mais;
 * esse fica na mesma mesa, e se a próxima reserva dela esbarrar, o servidor diz qual é.
 */
export default function TrocarTempo({ atual, saiPorVolta, valor, aoMudar }: {
  atual: string | null | undefined;
  saiPorVolta: string | null | undefined;
  valor: TempoEscolhido;
  aoMudar: (t: TempoEscolhido) => void;
}) {
  const [opcoes, setOpcoes] = useState<OpcaoDuracao[]>([]);
  const [outro, setOutro] = useState("");

  useEffect(() => {
    api.get<OpcaoDuracao[]>("/reservas/duracoes").then(setOpcoes).catch(() => setOpcoes([]));
  }, []);

  const marcada = valor && "id_duracao" in valor ? valor.id_duracao : undefined;
  const digitado = valor && "permanencia_min" in valor;

  return (
    <div id="trocar-tempo">
      <span className="rot text-[13px] font-medium">Tempo de permanência</span>
      <p className="mt-0.5 text-[12.5px] text-suave">
        Hoje: {atual || "pelo horário"}{saiPorVolta ? `, sai por volta de ${saiPorVolta}` : ""}.
        {valor === undefined ? " Toque para trocar." : ""}
      </p>
      <div className="mt-1.5 flex flex-wrap items-stretch gap-2">
        {opcoes.map((o) => (
          <button key={o.id} type="button" data-tempo={o.id} aria-pressed={marcada === o.id}
                  className={`rounded-lg border px-3 py-2 text-left ${
                    marcada === o.id ? "border-erva bg-erva-claro text-erva" : "border-linha2 hover:border-erva"}`}
                  onClick={() => { setOutro(""); aoMudar({ id_duracao: o.id }); }}>
            <span className="block text-[13px] font-semibold">{o.nome}</span>
            <span className="block text-[14px] font-bold">{rotuloDuracao(o.minutos)}</span>
          </button>
        ))}
        <label className={`flex flex-col justify-center rounded-lg border px-3 py-1.5 ${
          digitado ? "border-erva bg-erva-claro" : "border-linha2"}`}>
          <span className="text-[12px] text-suave">Outro tempo (min)</span>
          <input className="campo mono mt-0.5 w-[6.5rem] py-1 text-right" type="number" min={5} max={720} step={5}
                 id="tempo-outro" aria-label="outro tempo de permanência em minutos" value={outro}
                 onChange={(e) => {
                   setOutro(e.target.value);
                   const n = Number(e.target.value);
                   aoMudar(n >= 5 && n <= 720 ? { permanencia_min: n } : undefined);
                 }} />
        </label>
        {valor !== undefined && (
          <button type="button" className="link-acao self-center" onClick={() => { setOutro(""); aoMudar(undefined); }}>
            manter como estava
          </button>
        )}
      </div>
    </div>
  );
}
