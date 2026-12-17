"use client";

import { useEstadoNaUrl } from "@/lib/estado-na-url";

export type AbaDaTela = { id: string; rotulo: string; oculta?: boolean };

/**
 * 🔑 1.5.09 (17/12/2026, dono: "só um salvar por página; tendo mais de um, separar por aba"). As abas sublinhadas
 * de uma tela que tem partes com gravações separadas — cada aba com o SEU rodapé de salvar.
 * A aba fica na URL (`?parte=`), para o F5 e o link voltarem ao mesmo lugar. ⚠️ `parte`, não `aba`: várias listas já
 * usam `aba` para a situação (Aguardando, A comprar…).
 */
export function useAbaDaTela(abas: AbaDaTela[], chave = "parte"): [string, (id: string) => void] {
  const visiveis = abas.filter((a) => !a.oculta);
  const [valor, setValor] = useEstadoNaUrl<string>(chave, "", { atraso: 0 });
  const atual = visiveis.some((a) => a.id === valor) ? valor : (visiveis[0]?.id ?? "");
  return [atual, (id: string) => setValor(id === visiveis[0]?.id ? "" : id)];
}

export function AbasDaTela({ abas, atual, aoTrocar, rotulo = "Partes da tela", id = "abas-da-tela" }: {
  abas: AbaDaTela[];
  atual: string;
  aoTrocar: (id: string) => void;
  rotulo?: string;
  id?: string;
}) {
  const visiveis = abas.filter((a) => !a.oculta);
  if (visiveis.length < 2) return null;
  return (
    <div role="tablist" aria-label={rotulo} id={id} className="-mb-2 flex flex-wrap gap-x-6 gap-y-1 border-b border-linha">
      {visiveis.map((a) => (
        <button key={a.id} type="button" role="tab" id={`${id}-${a.id}`} aria-selected={a.id === atual}
                data-parte={a.id}
                className={`-mb-px border-b-2 px-1 pb-2.5 text-[15px] ${a.id === atual
                  ? "border-erva font-semibold text-erva" : "border-transparent text-suave hover:text-tinta"}`}
                onClick={() => aoTrocar(a.id)}>
          {a.rotulo}
        </button>
      ))}
    </div>
  );
}
