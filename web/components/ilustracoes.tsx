/**
 * 🔑 1.5.08 (17/12/2026, dono: trazer os "desenhos de legumes" do site botanedeliecafe.com.br). Desenhados aqui, em
 * traço, no espírito das ilustrações do site — e não copiados de lá: SVG fica nítido em qualquer tamanho, pesa nada
 * e troca de cor pelo CSS. Só enfeite: sempre `aria-hidden`.
 * ⚠️ O MESMO desenho está no app do cliente (`site/index.html`, procure "ILUSTRACOES"): mudou aqui, muda lá.
 */

export type NomeIlustracao = "cenoura" | "morango" | "folha" | "espiral" | "beterraba";

const DESENHOS: Record<NomeIlustracao, { corpo: string | null; tracos: string[] }> = {
  cenoura: {
    corpo: "M38 46 C50 40 72 40 84 46 L64 150 C62 155 58 155 57 150 Z",
    tracos: ["M45 62 L79 58", "M48 82 L75 78", "M52 102 L71 99", "M56 122 L67 120",
      "M60 44 C55 28 46 18 36 14", "M62 43 C62 28 66 15 74 8", "M65 44 C72 33 84 29 93 31"],
  },
  morango: {
    corpo: "M60 52 C30 50 24 86 44 114 C51 125 57 131 60 131 C63 131 69 125 76 114 C96 86 90 50 60 52 Z",
    tracos: ["M41 54 L50 41 L56 51 L62 36 L68 51 L75 41 L81 55",
      "M50 72 l2 4", "M66 70 l2 4", "M58 86 l2 4", "M46 94 l2 4", "M72 90 l2 4", "M60 106 l2 4"],
  },
  folha: {
    corpo: "M22 140 C22 82 60 32 108 20 C104 76 70 124 22 140 Z",
    tracos: ["M22 140 C50 102 78 62 108 20", "M45 108 L40 88", "M58 92 L54 70", "M72 74 L70 52",
      "M52 116 L70 116", "M66 98 L84 96"],
  },
  espiral: {
    corpo: null,
    tracos: ["M62 84 C62 74 76 74 76 86 C76 101 52 103 50 86 C48 64 82 60 90 84 C97 107 64 124 42 104"],
  },
  beterraba: {
    corpo: "M60 76 C42 58 16 74 30 100 C40 116 56 126 60 142 C64 126 80 116 90 100 C104 74 78 58 60 76 Z",
    tracos: ["M60 76 C58 58 52 44 40 34", "M60 74 C62 54 70 40 84 30",
      "M40 34 C30 40 26 52 34 60 C44 56 46 44 40 34", "M84 30 C96 34 100 46 92 56 C82 54 78 42 84 30"],
  },
};

type Props = {
  nome: NomeIlustracao;
  /** A cor do traço. Padrão: a terracota do site. */
  traco?: string;
  /** A cor do miolo. Padrão: o pêssego do site. */
  miolo?: string;
  className?: string;
  style?: React.CSSProperties;
};

export function Ilustracao({ nome, traco = "#E48058", miolo = "#F7BD96", className, style }: Props) {
  const d = DESENHOS[nome];
  return (
    <svg viewBox="0 0 120 160" aria-hidden focusable="false" className={className} style={style}
         fill="none" stroke={traco} strokeWidth={2.6} strokeLinecap="round" strokeLinejoin="round">
      {d.corpo && <path d={d.corpo} fill={miolo} />}
      {d.tracos.map((t) => <path key={t} d={t} />)}
    </svg>
  );
}
