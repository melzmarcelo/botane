"use client";

import { tempoLegivel, type Agenda, type Reserva } from "@/lib/reservas";

import { ADIANTE, ROTULO, podeAlterar } from "./status";

/**
 * 🔑 **O dia como no protótipo** (1.5.02, 17/12/2026, pedido do dono: "coloca tudo igual ao protótipo"):
 * as reservas agrupadas por turno à esquerda, e a escolhida aberta ao lado — sem janela por cima.
 * ⚠️ As ações são as MESMAS do detalhe e da lista (`ADIANTE`, `podeAlterar`), pelas mesmas funções da
 * página: só muda onde elas aparecem.
 */
const TURNOS = [
  { nome: "Almoço", ate: "15:00" },
  { nome: "Tarde", ate: "18:00" },
  { nome: "Noite", ate: "99:99" },
];

const CHIP: Record<string, string> = {
  PENDENTE: "bg-[#f3e5d3] text-[#7a4318]",
  CONFIRMADA: "bg-erva-claro text-erva",
  CHEGOU: "bg-[#e2ecf3] text-[#1f4c6b]",
  ENCERRADA: "bg-superficie2 text-suave",
  CANCELADA: "bg-superficie2 text-suave",
  NAO_COMPARECEU: "bg-erro-claro text-erro",
};

const maiuscula = (t: string) => (t ? t[0].toUpperCase() + t.slice(1) : t);

function Chip({ status }: { status: string }) {
  return (
    <span className={`whitespace-nowrap rounded-full px-2.5 py-[3px] text-[12px] font-semibold ${CHIP[status] ?? CHIP.ENCERRADA}`}>
      {maiuscula(ROTULO[status] ?? status)}
    </span>
  );
}

export default function DiaComDetalhe({
  agenda, selecionada, aoSelecionar, podeEditar, ocupado, aoMudar, aoAlterar,
}: {
  agenda: Agenda;
  selecionada: number | null;
  aoSelecionar: (id: number) => void;
  podeEditar: boolean;
  ocupado: boolean;
  aoMudar: (r: Reserva, para: string, rotulo: string) => void;
  aoAlterar: (r: Reserva) => void;
}) {
  if (!agenda.reservas.length) {
    return <p className="cartao px-6 py-10 text-center text-[15px] text-suave">Nenhuma reserva neste dia.</p>;
  }
  const ativa = (r: Reserva) => r.status !== "CANCELADA" && r.status !== "NAO_COMPARECEU" && r.status !== "ENCERRADA";
  const sel = agenda.reservas.find((r) => r.id === selecionada)
    ?? agenda.reservas.find(ativa) ?? agenda.reservas[0];

  let de = "00:00";
  const grupos = TURNOS.map((t) => {
    const itens = agenda.reservas.filter((r) => r.hora >= de && r.hora < t.ate);
    de = t.ate;
    return { nome: t.nome, itens };
  }).filter((g) => g.itens.length);

  return (
    <div className="flex flex-wrap items-start gap-6" id="agenda-dia-detalhe">
      <section className="flex min-w-0 flex-[3_1_420px] flex-col gap-[18px]" aria-label="reservas do dia">
        {grupos.map((g) => (
          <div key={g.nome} className="flex flex-col gap-2">
            <h2 className="!font-sans !text-[12.5px] font-semibold uppercase tracking-[0.08em] text-suave">{g.nome}</h2>
            <div className="cartao overflow-hidden">
              {g.itens.map((r, i) => {
                const escolhida = r.id === sel.id;
                return (
                  <button key={r.id} type="button" data-reserva={r.id} aria-pressed={escolhida}
                          onClick={() => aoSelecionar(r.id)}
                          className={`grid w-full grid-cols-[58px_minmax(0,1fr)_auto] items-center gap-3.5 px-[18px] py-[13px] text-left ${
                            i ? "border-t border-[#efeae0]" : ""} ${escolhida ? "bg-[#e8ebdd]" : "hover:bg-[#faf7f1]"} ${
                            ativa(r) ? "" : "text-suave"}`}>
                    <span className="text-[14.5px] font-semibold tabular-nums">{r.hora.slice(0, 5)}</span>
                    <span className="flex min-w-0 flex-col gap-px">
                      <b className="truncate text-[14.5px] font-semibold">{r.nome}</b>
                      <span className="truncate text-[13px] text-suave">
                        {[`${r.pessoas} ${r.pessoas === 1 ? "pessoa" : "pessoas"}`, r.salao_preferido,
                          r.duracao ?? tempoLegivel(r.permanencia_min), r.objetivo?.toLowerCase()]
                          .filter(Boolean).join(" · ")}
                      </span>
                    </span>
                    <Chip status={r.status} />
                  </button>
                );
              })}
            </div>
          </div>
        ))}
      </section>

      <Painel r={sel} podeEditar={podeEditar} ocupado={ocupado} aoMudar={aoMudar} aoAlterar={aoAlterar} />
    </div>
  );
}

function Painel({ r, podeEditar, ocupado, aoMudar, aoAlterar }: {
  r: Reserva; podeEditar: boolean; ocupado: boolean;
  aoMudar: (r: Reserva, para: string, rotulo: string) => void;
  aoAlterar: (r: Reserva) => void;
}) {
  const adiante = ADIANTE[r.status] ?? [];
  const principal = adiante.find((a) => !a.perigo);
  const perigos = adiante.filter((a) => a.perigo);
  const fone = (r.telefone ?? "").replace(/\D/g, "");
  const dado = (rotulo: string, valor: React.ReactNode) => (
    <div className="flex flex-col gap-0.5">
      <span className="text-[12px] text-suave">{rotulo}</span>
      <span className="text-[18px] font-semibold tabular-nums">{valor}</span>
    </div>
  );
  return (
    <aside aria-label="detalhe da reserva" id="agenda-painel"
           className="entra-suave flex min-w-0 flex-[2_1_320px] flex-col gap-[18px] rounded-[20px] border border-linha bg-superficie p-6 lg:sticky lg:top-6"
           key={r.id}>
      <div className="flex items-start justify-between gap-3">
        <div className="flex min-w-0 flex-col gap-1">
          <span className="text-[12px] font-semibold tabular-nums text-suave">
            R-{r.id}{r.origem === "SITE" ? " · pelo app" : " · balcão"}
          </span>
          <h2 className="!text-[26px] leading-[1.15]">{r.nome}</h2>
        </div>
        <Chip status={r.status} />
      </div>
      <div className="grid grid-cols-3 gap-3 border-y border-[#efeae0] py-3.5">
        {dado("Chegada", r.hora.slice(0, 5))}
        {dado("Pessoas", r.pessoas)}
        {dado("Tempo", r.duracao ?? tempoLegivel(r.permanencia_min) ?? "—")}
      </div>
      <dl className="grid grid-cols-[110px_1fr] gap-y-2.5 text-[14px]">
        <dt className="text-suave">Salão</dt><dd className="font-medium">{r.salao_preferido ?? "sem preferência"}</dd>
        <dt className="text-suave">Mesa</dt><dd className="font-medium tabular-nums">{r.mesas || "—"}</dd>
        {r.objetivo && <><dt className="text-suave">Ocasião</dt><dd className="font-medium">{r.objetivo}</dd></>}
        {r.telefone && <><dt className="text-suave">WhatsApp</dt><dd className="font-semibold tabular-nums">{r.telefone}</dd></>}
        {r.sai_por_volta && <><dt className="text-suave">Sai por volta</dt><dd className="font-medium tabular-nums">{r.sai_por_volta}</dd></>}
        {r.presenca && <><dt className="text-suave">Lembrete</dt><dd className="font-medium">
          {r.presenca === "CONFIRMADA" ? "✓ confirmou pelo WhatsApp" : "cancelou pelo WhatsApp"}</dd></>}
      </dl>
      {r.observacao_cliente && (
        <div className="rounded-xl bg-papel px-3.5 py-3 text-[14px] leading-normal">
          <span className="mb-0.5 block text-[12px] text-suave">Observação do cliente</span>{r.observacao_cliente}
        </div>
      )}
      {r.observacao_interna && (
        <div className="rounded-xl bg-papel px-3.5 py-3 text-[14px] leading-normal">
          <span className="mb-0.5 block text-[12px] text-suave">Observação interna</span>{r.observacao_interna}
        </div>
      )}
      {(podeEditar || fone) && (
        <div className="grid grid-cols-2 gap-2">
          {podeEditar && principal && (
            <button type="button" className="btn btn-primario" disabled={ocupado} aria-busy={ocupado}
                    onClick={() => aoMudar(r, principal.para, principal.rotulo)}>
              {principal.para === "CHEGOU" ? "Marcar chegada" : maiuscula(principal.rotulo)}
            </button>
          )}
          {podeEditar && podeAlterar(r.status) && (
            <button type="button" className="btn btn-secundario" disabled={ocupado} onClick={() => aoAlterar(r)}>Alterar</button>
          )}
          {fone && (
            <a className="btn btn-secundario" target="_blank" rel="noreferrer"
               href={`https://wa.me/${fone.length <= 11 ? `55${fone}` : fone}`}>Mandar mensagem</a>
          )}
          {podeEditar && perigos.map((a) => (
            <button key={a.para} type="button" disabled={ocupado}
                    className="btn btn-terciario !text-erro" onClick={() => aoMudar(r, a.para, a.rotulo)}>
              {maiuscula(a.rotulo)}
            </button>
          ))}
        </div>
      )}
    </aside>
  );
}
