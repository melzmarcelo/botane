"use client";

/**
 * Os atalhos de data: Hoje · Na semana · No mês · Todos · Escolher datas (10/12/2026, pedido do dono: "em todos os
 * relatórios que tem filtro por data colocar as opções hoje, na semana, no mês, todos ou escolher datas" — e também
 * nas telas que têm filtro por data/período).
 *
 * 🔑 Fica AO LADO das duas datas, e não no lugar delas: os atalhos só preenchem o "de" e o "até" que a tela já tem
 * (URL, recarga, roteiros que digitam na data). "Escolher datas" acende quando o par não casa com nenhum atalho, e
 * clicado abre o calendário do "de".
 * 🔑 Semana de SEGUNDA a domingo (a do `date_trunc('week')` do servidor) e mês do dia 1 ao último — inteiros, também
 * para frente: em Contas a pagar, "no mês" inclui o que vence até o dia 31.
 * ⚠️ "Todos" é o par VAZIO por padrão, que é o que as listas entendem como sem limite. Onde vazio quer dizer outra coisa
 * (o mês corrente, nos relatórios), a tela passa `todos` com o par que significa tudo — ou `semTodos`.
 */
import { useRef } from "react";

export type ParDeDatas = [string, string];

const iso = (d: Date) => d.toLocaleDateString("sv-SE");
const meioDia = (s: string) => {
  const [a, m, d] = s.split("-").map(Number);
  return new Date(a, m - 1, d, 12);
};

export function hojeIso(): string {
  return iso(new Date());
}

/** As janelas de cada atalho, a partir de hoje (data local). */
export function janelas(hoje = hojeIso()): Record<"hoje" | "semana" | "mes", ParDeDatas> {
  const d = meioDia(hoje);
  const seg = new Date(d);
  seg.setDate(d.getDate() - ((d.getDay() + 6) % 7));
  const dom = new Date(seg);
  dom.setDate(seg.getDate() + 6);
  return {
    hoje: [hoje, hoje],
    semana: [iso(seg), iso(dom)],
    mes: [iso(new Date(d.getFullYear(), d.getMonth(), 1, 12)), iso(new Date(d.getFullYear(), d.getMonth() + 1, 0, 12))],
  };
}

type Atalho = "hoje" | "semana" | "mes" | "todos" | "escolher";

export function atalhoAtual(de: string, ate: string, todos: ParDeDatas = ["", ""]): Atalho {
  const j = janelas();
  if (de === todos[0] && (ate === todos[1] || (!todos[1] && !ate))) return "todos";
  for (const k of ["hoje", "semana", "mes"] as const) if (de === j[k][0] && ate === j[k][1]) return k;
  return "escolher";
}

export default function AtalhosDeData({
  de,
  ate,
  aoMudar,
  todos = ["", ""],
  semTodos = false,
  idDe,
  prefixo = "atalho",
  className = "",
}: {
  de: string;
  ate: string;
  aoMudar: (de: string, ate: string) => void;
  /** O par que significa "todas as datas" nesta tela (padrão: os dois vazios). */
  todos?: ParDeDatas;
  semTodos?: boolean;
  /** O id do campo "de", para "Escolher datas" abrir o calendário dele. */
  idDe?: string;
  /** Prefixo dos ids dos botões (`<prefixo>-hoje`…), para os roteiros. */
  prefixo?: string;
  className?: string;
}) {
  const atual = atalhoAtual(de ?? "", ate ?? "", todos);
  const raiz = useRef<HTMLDivElement>(null);
  const j = janelas();
  const opcoes: { k: Atalho; nome: string }[] = [
    { k: "hoje", nome: "Hoje" },
    { k: "semana", nome: "Na semana" },
    { k: "mes", nome: "No mês" },
    ...(semTodos ? [] : [{ k: "todos" as Atalho, nome: "Todos" }]),
    { k: "escolher", nome: "Escolher datas" },
  ];

  function escolher(k: Atalho) {
    if (k === "todos") return aoMudar(todos[0], todos[1]);
    if (k === "escolher") {
      // Abre o calendário do "de" (o mais perto, se a tela não disse qual).
      const campo = (idDe ? document.getElementById(idDe) : null)
        ?? raiz.current?.parentElement?.querySelector<HTMLInputElement>('input[type="date"]');
      if (campo instanceof HTMLInputElement) {
        campo.focus();
        try { campo.showPicker?.(); } catch { /* navegador sem showPicker: o foco basta */ }
      }
      return;
    }
    aoMudar(j[k][0], j[k][1]);
  }

  return (
    <div ref={raiz} role="group" aria-label="atalhos de data"
         className={`flex flex-wrap items-center gap-1 ${className}`}>
      {opcoes.map((o) => (
        <button key={o.k} type="button" id={`${prefixo}-${o.k}`} data-atalho-data={o.k}
                aria-pressed={atual === o.k}
                className={`atalho-data rounded-full border px-2.5 py-1 text-[12.5px] leading-none transition-colors ${
                  atual === o.k
                    ? "border-erva bg-erva text-white"
                    : "border-linha bg-transparent text-suave hover:border-erva hover:text-tinta"}`}
                onClick={() => escolher(o.k)}>
          {o.nome}
        </button>
      ))}
    </div>
  );
}
