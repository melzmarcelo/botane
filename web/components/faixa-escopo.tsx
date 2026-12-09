"use client";

import { usePathname, useSearchParams } from "next/navigation";

import { corDaLoja, escopoDaTela } from "@/lib/escopo";
import { useSessao } from "@/lib/sessao";

/**
 * 🔑 A faixa que diz DE QUEM é o que a tela mostra (09/12/2026, pedido do dono): a loja do seletor (na cor dela), a
 * empresa (cadastro único) ou a rede. Só para quem enxerga mais de uma loja — com uma só, a pergunta não existe.
 * Nas telas de "escolha", segue a escolha da própria tela (`?lojas=`), para a faixa nunca dizer uma loja enquanto
 * os números são de outra. A regra de cada tela: `lib/escopo.ts`.
 */
export default function FaixaEscopo() {
  const caminho = usePathname();
  const busca = useSearchParams();
  const { eu, unidade } = useSessao();
  const lojas = eu?.unidades ?? [];
  if (lojas.length < 2) return null;
  const { escopo, nota, padraoRede } = escopoDaTela(caminho);
  if (escopo === "pessoal") return null;

  const nome = (id: number) => {
    const u = lojas.find((l) => l.id === id);
    return u ? (u.apelido ?? u.nome) : "—";
  };
  const trocar = () => {
    const s = document.getElementById("seletor-loja") as HTMLSelectElement | null;
    s?.focus();
    s?.showPicker?.();
  };

  const escolhida = escopo === "escolha" ? busca.get("lojas") || (padraoRede ? "todas" : "") : "";
  const daRede = escopo === "rede" || escolhida === "todas";
  const idVisto = escolhida && escolhida !== "todas" ? Number(escolhida) : unidade;

  if (escopo === "empresa") {
    return (
      <p className="faixa-escopo" data-escopo="empresa" style={{ borderColor: "var(--color-linha2)" }}>
        <span aria-hidden>▣</span> <b>Empresa</b> — cadastro único, vale para todas as lojas
        {nota && <span className="text-suave"> · {nota}</span>}
      </p>
    );
  }
  if (daRede) {
    return (
      <p className="faixa-escopo" data-escopo="rede" style={{ borderColor: "var(--color-tinta)" }}>
        <span aria-hidden>◎</span> <b>Rede — todas as lojas</b>
        {nota && (escopo === "rede" || padraoRede) && <span className="text-suave"> · {nota}</span>}
        {escopo === "escolha" && !padraoRede && <span className="text-suave"> · escolhido nesta tela; o seletor continua em {nome(unidade)}</span>}
      </p>
    );
  }
  const cor = corDaLoja(idVisto, lojas);
  const outra = idVisto !== unidade;
  return (
    <p className="faixa-escopo" data-escopo={escopo} data-escopo-loja={idVisto}
       style={{ borderColor: cor.forte, background: cor.claro }}>
      <span aria-hidden style={{ color: cor.forte }}>●</span> Loja <b>{nome(idVisto)}</b>
      {outra ? (
        <span className="text-suave"> · outra loja, escolhida nesta tela; o seletor continua em {nome(unidade)}</span>
      ) : escopo === "escolha" ? (
        <span className="text-suave"> · {nota ?? "esta tela também mostra outra loja ou a rede: escolha logo abaixo"}</span>
      ) : (
        <>
          <span className="text-suave"> · {nota ?? "os dados desta tela são só desta loja"}</span>{" "}
          <button type="button" className="link-acao" onClick={trocar} id="faixa-trocar-loja">trocar</button>
        </>
      )}
    </p>
  );
}
