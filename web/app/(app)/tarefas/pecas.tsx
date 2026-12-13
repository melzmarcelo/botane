"use client";

import Link from "next/link";
import { type ReactNode, useEffect, useState } from "react";

import type { FonteBusca, ItemBusca } from "@/lib/busca-cadastro";
import { textoParaNumero } from "@/lib/numeros";

/**
 * As peças das telas de tarefa (172): alvo grande, uma coisa por vez, e o botão principal
 * sempre à vista, sem rolar.
 */
export function TelaTarefa({ titulo, voltar = "/tarefas", aoVoltar, rodape, children }: {
  titulo: string;
  voltar?: string;
  /** Dentro da tarefa, volta um passo em vez de sair dela. */
  aoVoltar?: () => void;
  rodape?: ReactNode;
  children: ReactNode;
}) {
  // 🔑 13/12/2026 (pedido do dono): o voltar verde, "← Volta para (tela)", como no resto do sistema.
  // ⚠️ Mais alto que o das outras telas: aqui é dedo no celular, alvo de 44px.
  const classe = "link-voltar mb-2 min-h-[44px] self-start";
  return (
    // ⚠️ A folga de baixo é a do rodapé fixo: sem ela, o último item fica atrás do botão.
    <div className={`mx-auto flex w-full max-w-[640px] flex-col gap-4 ${rodape ? "pb-32" : ""}`}>
      <header className="flex flex-col">
        {aoVoltar ? (
          <button type="button" className={classe} id="tarefa-voltar" onClick={aoVoltar}>Volta para a tela anterior</button>
        ) : (
          <Link href={voltar} className={classe} id="tarefa-voltar">
            {/* ⚠️ Diz para onde vai de verdade: na contagem, volta para a lista de contagens. */}
            Volta para {voltar === "/tarefas" ? "Tarefas" : voltar === "/tarefas/contar" ? "Contagens" : "a tela anterior"}
          </Link>
        )}
        <h1 className="text-[26px] font-extrabold first-letter:uppercase leading-tight tracking-[-0.02em]">{titulo}</h1>
      </header>
      {children}
      {rodape && (
        // ⚠️ Acima da barra de tarefas (48px) e do rodapé da versão (32px), e da barra de
        // gestos do iPhone.
        <div className="fixed inset-x-0 bottom-20 z-20 mb-[env(safe-area-inset-bottom)] border-t border-linha bg-superficie px-4 py-3"
             id="tarefa-rodape">
          <div className="mx-auto flex max-w-[640px] flex-col gap-2">{rodape}</div>
        </div>
      )}
    </div>
  );
}

/** O botão principal da tela: um só, grande e no pé. */
export function BotaoPrincipal({ children, ocupado = false, disabled = false, onClick, id }: {
  children: ReactNode; ocupado?: boolean; disabled?: boolean; onClick: () => void; id?: string;
}) {
  return (
    <button type="button" id={id} className="btn btn-primario min-h-[56px] w-full text-[17px]"
            aria-busy={ocupado} disabled={disabled || ocupado} onClick={onClick}>
      {ocupado ? "Enviando…" : children}
    </button>
  );
}

/** Uma escolha grande: linha inteira clicável, com uma legenda embaixo. */
export function Opcao({ titulo, detalhe, direita, marcada = false, onClick, ...resto }: {
  titulo: ReactNode; detalhe?: ReactNode; direita?: ReactNode; marcada?: boolean; onClick: () => void;
} & Record<`data-${string}`, string | number | undefined>) {
  return (
    <button type="button" onClick={onClick} aria-pressed={marcada} {...resto}
            className={`flex min-h-[60px] w-full items-center gap-3 rounded-xl border px-4 py-3 text-left ${
              marcada ? "border-erva bg-erva-claro" : "border-linha2 bg-superficie hover:border-erva"}`}>
      <span className="min-w-0 flex-1">
        <span className="block text-[16px] font-semibold leading-snug">{titulo}</span>
        {detalhe && <span className="mt-0.5 block text-[13.5px] text-suave">{detalhe}</span>}
      </span>
      {direita}
    </button>
  );
}

export function Grupo({ titulo, children }: { titulo: string; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-2">
      <h2 className="text-[15px] font-bold">{titulo}</h2>
      {children}
    </section>
  );
}

/** − número + : o teclado numérico abre no campo, e o dedo alcança os dois botões. */
export function Quantidade({ valor, aoMudar, um, rotulo, passo = 1, autoFocus = false }: {
  valor: string; aoMudar: (v: string) => void; um?: ReactNode; rotulo: string; passo?: number;
  autoFocus?: boolean;
}) {
  const n = textoParaNumero(valor) ?? 0;
  // ⚠️ Arredonda: 0,1 + 0,2 em ponto flutuante apareceria como 0,30000000000000004.
  const somar = (d: number) =>
    aoMudar(String(Math.max(0, Math.round((n + d) * 10000) / 10000)).replace(".", ","));
  const botao = "btn btn-secundario h-[52px] w-[52px] shrink-0 p-0 text-[24px] leading-none";
  return (
    <div className="flex items-center gap-2">
      <button type="button" className={botao} aria-label={`Menos ${rotulo}`} disabled={n <= 0}
              onClick={() => somar(-passo)}>−</button>
      <div className="w-[104px]">
        <input className="campo mono h-[52px] text-center text-[19px]" inputMode="decimal" autoComplete="off"
               aria-label={rotulo} placeholder="0" value={valor} autoFocus={autoFocus}
               onFocus={(e) => e.target.select()} onChange={(e) => aoMudar(e.target.value)} />
      </div>
      <button type="button" className={botao} aria-label={`Mais ${rotulo}`} onClick={() => somar(passo)}>+</button>
      {um && <span className="text-[15px] font-semibold text-suave">{um}</span>}
    </div>
  );
}

/** A busca para o dedo: a lista aparece embaixo, e um toque escolhe. Sem Tab e sem janela. */
export function BuscaDeToque({ fonte, rotulo, aoEscolher, id }: {
  fonte: FonteBusca; rotulo: string; aoEscolher: (i: ItemBusca) => void; id: string;
}) {
  const [texto, setTexto] = useState("");
  const [achados, setAchados] = useState<ItemBusca[] | null>(null);
  const [erro, setErro] = useState("");
  const termo = texto.trim();
  useEffect(() => {
    setErro("");
    if (termo.length < 2) {
      setAchados(null);
      return;
    }
    let vivo = true;
    const t = setTimeout(() => {
      fonte.buscar(termo, 12)
        .then((r) => vivo && setAchados(r.itens))
        .catch((e) => vivo && setErro(e instanceof Error ? e.message : "A busca falhou"));
    }, 250);
    return () => { vivo = false; clearTimeout(t); };
  }, [termo, fonte]);
  return (
    <div className="flex flex-col gap-2">
      <label>
        <span className="rotulo-campo">{rotulo}</span>
        <input id={id} type="search" className="campo mt-1 h-[52px]" autoComplete="off"
               placeholder="nome ou código" value={texto} onChange={(e) => setTexto(e.target.value)} />
      </label>
      {erro && <p className="text-[14px] text-erro">{erro}</p>}
      {achados && !achados.length && (
        <p className="text-[14px] text-suave">Nada encontrado com “{termo}”.</p>
      )}
      {achados?.map((i) => (
        <Opcao key={i.id} titulo={i.nome} detalhe={[i.codigo, i.detalhe].filter(Boolean).join(" · ")}
               data-achado={i.id} onClick={() => { aoEscolher(i); setTexto(""); setAchados(null); }} />
      ))}
    </div>
  );
}

/** "Isto é muito mais do que o normal": só aqui a tela pede um segundo toque. */
export function ConfereQuantidade({ texto, conferido, aoConferir }: {
  texto: ReactNode; conferido: boolean; aoConferir: (v: boolean) => void;
}) {
  return (
    <label className="flex items-start gap-3 rounded-xl bg-alerta-claro px-4 py-3 text-[14.5px]" id="tarefa-confere">
      <input type="checkbox" className="mt-0.5 h-6 w-6 shrink-0 accent-erva" checked={conferido}
             onChange={(e) => aoConferir(e.target.checked)} />
      <span><b>{texto}</b> Marque aqui se está certo.</span>
    </label>
  );
}

/** O fim da tarefa: o que aconteceu, e o que dá para fazer agora. */
export function Pronto({ mensagem, children }: { mensagem: string; children: ReactNode }) {
  return (
    <section className="cartao flex flex-col items-center gap-4 p-6 text-center" id="tarefa-pronto" role="status">
      <span className="flex h-16 w-16 items-center justify-center rounded-full bg-erva-claro text-[32px] text-erva"
            aria-hidden>✓</span>
      <p className="text-[18px] font-semibold leading-snug">{mensagem}</p>
      <div className="flex w-full flex-col gap-2">{children}</div>
    </section>
  );
}
