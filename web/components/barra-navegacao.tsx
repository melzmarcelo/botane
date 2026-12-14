"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { useSessao } from "@/lib/sessao";
import { tarefasDe } from "@/lib/tarefas";
import Icone from "@/components/icone";
import type { NomeIcone } from "@/lib/icones";

/**
 * As telas do dia a dia, a um toque — só no celular.
 *
 * 🔑 **Pedido do dono (14/09/2026):** *"deixando a funcionalidade mais simples
 * no dia a dia… tanto para computador quanto para celular."* No telefone, toda
 * navegação passava pela gaveta: tocar no ☰, esperar a animação, achar o grupo,
 * abrir o grupo, tocar no item. Cinco gestos para trocar de tela, vinte vezes
 * por dia. **Menu que exige abrir gaveta é menu que não se usa** — e o efeito
 * disso não é reclamação, é a pessoa parar de conferir o estoque no salão.
 *
 * ⚠️ **Só no celular** (`lg:hidden`). No computador a lateral está sempre à
 * vista e já resolve; duas navegações na mesma tela seriam duas respostas para
 * "onde eu clico".
 *
 * ⚠️ **Quatro itens, e não seis.** O polegar alcança quatro alvos confortáveis
 * numa largura de telefone; com seis, cada um fica abaixo dos 44px que a norma
 * recomenda e o erro de toque vira regra. O que não cabe aqui continua na
 * gaveta — ela não sai de cena, só deixa de ser o único caminho.
 *
 * ⚠️ **Respeita permissão, como o menu lateral.** Quem não pode ver Compras não
 * ganha um atalho para tomar 403 — e o item some em vez de aparecer inerte.
 */

type Destino = { href: string; nome: string; icone: NomeIcone; chave?: string[]; portal?: boolean };

// 🔑 **Etapa 3 do celular (14/12/2026): a barra de acordo com o PAPEL.** Era Início, Estoque, Compras e
// Reservas para todo mundo — e Pedidos, o que o balcão mais abre, nem estava lá. Agora cada perfil tem a
// sua ordem de preferência; ficam as QUATRO primeiras que a pessoa pode ver (e cujo módulo está ligado),
// mais "Mais", que abre o menu inteiro. O perfil sai das permissões (abaixo), não do nome do papel:
// papel é texto livre da casa, permissão é o que de fato a pessoa faz.
// ⚠️ Os desenhos são os do menu lateral, para a barra lembrar o menu.
const TELAS: Record<string, Destino> = {
  inicio: { href: "/", nome: "Início", icone: "casa" },
  pedidos: { href: "/pedidos/painel", nome: "Pedidos", icone: "grafico", chave: ["pedidos.ver", "pedidos.operar"], portal: true },
  producao: { href: "/pedidos/producao", nome: "Produção", icone: "ficha", chave: ["pedidos.producao", "pedidos.operar"], portal: true },
  reservas: { href: "/reservas/agenda", nome: "Reservas", icone: "agenda", chave: ["reservas.ver", "reservas.editar"], portal: true },
  vales: { href: "/vales/uso", nome: "Vales", icone: "caixa", chave: ["vales.baixar", "vales.estornar", "vales.prorrogar"], portal: true },
  estoque: { href: "/estoque", nome: "Estoque", icone: "caixas", chave: ["estoque.saldos"] },
  compras: { href: "/compras", nome: "Compras", icone: "nota", chave: ["compras.notas"] },
  etiquetas: { href: "/etiquetas", nome: "Etiquetas", icone: "etiqueta", chave: ["etiquetas.imprimir"] },
  contagem: { href: "/inventario", nome: "Contagem", icone: "inventario", chave: ["estoque.inventario"] },
};
const PERFIS = {
  // Quem compra ou paga: a visão da casa.
  gerencia: ["inicio", "pedidos", "estoque", "compras", "reservas", "producao"],
  // Quem produz e não atende: a OS, a etiqueta, a contagem.
  cozinha: ["producao", "etiquetas", "contagem", "estoque", "inicio"],
  // Quem atende: pedido, mesa, vale.
  balcao: ["inicio", "pedidos", "reservas", "vales", "estoque", "producao", "etiquetas"],
} as const;

export function perfilDaBarra(pode: (c: string) => boolean): keyof typeof PERFIS {
  if (pode("compras.notas") || pode("financeiro.pagar_ver")) return "gerencia";
  const atende = pode("pedidos.operar") || pode("pedidos.ver") || pode("reservas.ver") || pode("vales.baixar");
  if (!atende && (pode("pedidos.producao") || pode("etiquetas.imprimir") || pode("estoque.inventario"))) return "cozinha";
  return "balcao";
}

export default function BarraNavegacao() {
  const caminho = usePathname();
  const { pode, eu } = useSessao();

  // 🔑 Reservas só entra com o módulo ligado NESTA loja — a mesma condição do
  // menu lateral, lida do mesmo lugar (`/auth/me`).
  // 🔑 Na tela simples (172), a barra são as TAREFAS da pessoa, em todo tamanho de tela: ali
  // não há menu lateral. ⚠️ Início e mais quatro: cinco alvos de 78px no celular de 390.
  const simples = !!eu?.tela_simples;
  const destinos: Destino[] = simples
    ? [{ href: "/tarefas", nome: "Tarefas", icone: "casa" },
       ...tarefasDe(pode).slice(0, 4).map((t) => ({ href: t.href, nome: t.curto, icone: t.icone }))]
    : PERFIS[perfilDaBarra(pode)].map((k) => TELAS[k])
        .filter((d) => (!d.portal || eu?.reservas_ligado) && (!d.chave || d.chave.some(pode)))
        .slice(0, 4);
  if (destinos.length < 2) return null;

  return (
    <nav
      id="barra-navegacao"
      aria-label="Telas do dia a dia"
      // ⚠️ `bottom-8`: fica ACIMA do rodapé da versão, que tem 32px e continua
      // existindo. O rodapé diz o que está NO AR, e é o que separa "a correção
      // não funcionou" de "a correção não foi publicada" — não se troca isso
      // por um atalho.
      // ⚠️ `pb-[env(safe-area-inset-bottom)]`: no iPhone com barra de gestos, o
      // último pixel da tela não é tocável, e sem isto o item do meio fica
      // parcialmente embaixo dela.
      className={`fixed inset-x-0 bottom-8 z-30 grid border-t border-linha2 bg-superficie/95 pb-[env(safe-area-inset-bottom)] backdrop-blur-sm${simples ? "" : " lg:hidden"}`}
      style={{ gridTemplateColumns: `repeat(${destinos.length + (simples ? 0 : 1)}, minmax(0, 1fr))` }}
    >
      {destinos.map((d) => {
        // ⚠️ O Início só está ativo na raiz EXATA: com `startsWith`, ele ficaria
        // aceso em toda tela do sistema, e um indicador que nunca apaga não
        // indica nada.
        // O mesmo vale para "Tarefas", que é o começo do endereço de todas elas.
        const ativo = d.href === "/" || d.href === "/tarefas"
          ? caminho === d.href : caminho.startsWith(d.href);
        return (
          <Link
            key={d.href}
            href={d.href}
            aria-current={ativo ? "page" : undefined}
            // 48px de alvo, acima dos 44 que a WCAG 2.5.5 recomenda para o dedo.
            className={`flex min-h-[48px] flex-col items-center justify-center gap-0.5 py-1.5 no-underline transition-colors ${
              ativo ? "text-erva" : "text-suave"
            }`}
          >
            <Icone nome={d.icone} tamanho={19} />
            <span className="text-[10.5px] font-medium leading-none">{d.nome}</span>
          </Link>
        );
      })}
      {/* "Mais": o menu inteiro, pelo mesmo ☰ do alto (a gaveta). ⚠️ Botão, não link — os roteiros contam os `a`. */}
      {!simples && (
        <button type="button" id="barra-navegacao-mais"
                className="flex min-h-[48px] flex-col items-center justify-center gap-0.5 py-1.5 text-suave"
                onClick={() => document.querySelector<HTMLButtonElement>('button[aria-label="Abrir menu"]')?.click()}>
          <span aria-hidden className="text-[19px] leading-[19px] tracking-[1px]">•••</span>
          <span className="text-[10.5px] font-medium leading-none">Mais</span>
        </button>
      )}
    </nav>
  );
}
