"use client";

import Link from "next/link";

import type { Alerta } from "./tipos";

/**
 * "Precisa de você": uma linha por assunto, com o botão do que fazer.
 *
 * 🔑 Protótipo aprovado (29/09/2026): fica AO LADO do período, e não depois de rolar — é o
 * que pede ação. No celular sobe para logo abaixo do dia.
 * 🔑 **1.5.02 (protótipo de 17/12/2026)**: o título fica FORA do cartão, com a contagem à direita;
 * cada linha leva um ponto da cor da gravidade, o assunto com o número, o detalhe e um botão com a
 * ação (o `acao` que o servidor já manda, como "conferir no estoque"). ⚠️ A cor nunca vai sozinha:
 * o número e o título dizem o mesmo que o ponto.
 */
const PONTO: Record<Alerta["severidade"], string> = {
  critico: "bg-erro",
  atencao: "bg-[#c08a3e]",
  aviso: "bg-[#4f8466]",
};

const maiuscula = (t: string) => (t ? t[0].toUpperCase() + t.slice(1) : t);

export default function Atencao({ alertas, deste }: { alertas: Alerta[]; deste: string }) {
  return (
    <section className="secao-inicio" aria-label="precisa de você">
      <div className="secao-inicio-topo">
        <h2>Precisa de você</h2>
        <Link href="/alertas" className="secao-inicio-link" title={`O que muda o número ${deste} se ficar sem resposta.`}>
          {alertas.length ? `${alertas.length} ${alertas.length === 1 ? "pendência" : "pendências"}` : "Todos"}
        </Link>
      </div>
      <div className="cartao overflow-hidden">
        {!alertas.length ? (
          <p className="px-[18px] py-4 text-[14px] text-suave">Nada pendente agora.</p>
        ) : (
          <ul className="flex flex-col">
            {alertas.slice(0, 6).map((a) => (
              <li key={a.chave} className="linha-inicio">
                <span aria-hidden className={`h-2.5 w-2.5 flex-none rounded-full ${PONTO[a.severidade] ?? PONTO.atencao}`} />
                <span className="flex min-w-0 flex-1 flex-col gap-0.5">
                  <span className="text-[14.5px] font-semibold">
                    <span className="tabular-nums">{a.quantidade}</span> · {a.titulo}
                  </span>
                  <span className="truncate text-[13px] text-suave" title={a.detalhe}>{a.detalhe}</span>
                </span>
                <Link href={a.href} className="botao-linha">{maiuscula(a.acao)}</Link>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}
