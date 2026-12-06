"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

/** As abas do App (192, 06/12/2026, pedido do dono: "dentro do menu App, uma nova aba Métricas"). */
const ABAS = [
  { href: "/reservas/app", nome: "Configuração" },
  { href: "/reservas/app/metricas", nome: "Métricas" },
];

export default function AbasDoApp() {
  const caminho = usePathname();
  return (
    <nav className="mt-4 flex gap-1 border-b border-linha" aria-label="abas do App" id="app-abas">
      {ABAS.map((a) => {
        const ativa = caminho === a.href;
        return (
          <Link key={a.href} href={a.href} data-app-aba={a.nome} aria-current={ativa ? "page" : undefined}
                className={`-mb-px border-b-2 px-3 py-2 text-[14px] font-semibold ${
                  ativa ? "border-erva text-erva" : "border-transparent text-suave hover:text-tinta"}`}>
            {a.nome}
          </Link>
        );
      })}
    </nav>
  );
}
