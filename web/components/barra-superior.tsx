"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import { BotaoOcultarValores, ItemOcultarValores } from "@/components/ocultar-valores";
import { api } from "@/lib/api";
import { gravarAtalhos, MAX_ATALHOS, nomeCompletoDaTela, useAtalhos } from "@/lib/atalhos-inicio";
import { useSessao } from "@/lib/sessao";

/**
 * A barra do topo — a marca à esquerda, quem entrou à direita.
 *
 * 🔑 **O nome de quem entrou vira o controle.** Antes ele era texto no pé do
 * menu lateral, junto de dois botões: no celular, onde a gaveta é fechada por
 * padrão, isso queria dizer que sair do sistema exigia abrir o menu, rolar até
 * o fim e só então achar o botão. Sair, trocar de senha e conferir o próprio
 * cadastro são as ações que se procuram no CANTO SUPERIOR DIREITO — é a
 * convenção de todo sistema que a pessoa já usa, e convenção contrariada custa
 * uma busca inteira pela tela.
 */
export default function BarraSuperior({
  marca,
  loja,
  aoAbrirMenu,
  variante = "topo",
}: {
  /** 🔑 1.5.02: "lateral" é o pé do menu no computador (moldura do protótipo, sem barra no topo). */
  variante?: "topo" | "lateral";
  marca: React.ReactNode;
  /** A loja atual, como etiqueta (ou o seletor, com mais de uma). */
  loja?: React.ReactNode;
  /** Sem ele não há menu nem busca de telas: é a tela simples da equipe (172). */
  aoAbrirMenu?: () => void;
}) {
  const { eu, sair } = useSessao();
  // 🔑 **"atualizado às"** (29/09/2026, pedido do dono): a hora em que a tela aberta buscou os
  // dados — muda a cada navegação. É a resposta para "este número é de agora?".
  const caminho = usePathname();
  const [atualizado, setAtualizado] = useState<string>("");
  useEffect(() => {
    setAtualizado(new Date().toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" }));
  }, [caminho]);
  const [aberto, setAberto] = useState(false);
  const caixa = useRef<HTMLDivElement>(null);

  // 🔑 **A contagem no sino** (03/12/2026, pedido do dono: "notificação quando tem ordem de compra
  // pendente de compra e aprovação"). O sino era só um link, e o alerta ficava à espera de alguém
  // abrir a tela. Agora diz quantos alertas há PARA ESTA PESSOA (o servidor já filtra pela
  // permissão) e fica vermelho com algum crítico. Busca ao abrir, a cada 3 min e ao trocar de tela
  // (no máximo uma vez por minuto). ⚠️ Falhar não mostra nada: é dica, não bloqueio.
  const [alertas, setAlertas] = useState<{ n: number; critico: boolean; titulos: string[] } | null>(null);
  const ultimaBusca = useRef(0);
  const temSessao = !!eu;
  useEffect(() => {
    if (!temSessao) return;
    const buscar = (forcar = false) => {
      if (!forcar && Date.now() - ultimaBusca.current < 60_000) return;
      ultimaBusca.current = Date.now();
      api.get<{ severidade: string; titulo: string; quantidade: number }[]>("/alertas")
        .then((l) => setAlertas({ n: l.length, critico: l.some((a) => a.severidade === "critico"),
                                  titulos: l.slice(0, 6).map((a) => `${a.titulo} (${a.quantidade})`) }))
        .catch(() => {});
    };
    buscar(true);
    const t = setInterval(() => buscar(true), 180_000);
    return () => clearInterval(t);
  }, [temSessao]);
  useEffect(() => {
    if (!temSessao || !ultimaBusca.current) return;
    if (Date.now() - ultimaBusca.current < 60_000) return;
    ultimaBusca.current = Date.now();
    api.get<{ severidade: string; titulo: string; quantidade: number }[]>("/alertas")
      .then((l) => setAlertas({ n: l.length, critico: l.some((a) => a.severidade === "critico"),
                                titulos: l.slice(0, 6).map((a) => `${a.titulo} (${a.quantidade})`) }))
      .catch(() => {});
  }, [caminho, temSessao]);
  const nAlertas = alertas?.n ?? 0;
  const corSelo = alertas?.critico ? "bg-erro text-white" : "bg-alerta text-white";
  const dicaSino = nAlertas
    ? `${nAlertas} ${nAlertas === 1 ? "alerta" : "alertas"}: ${alertas!.titulos.join(" · ")}`
    : "Alertas";

  // Fecha ao clicar fora e no Esc: menu que só fecha pelo próprio botão é menu
  // que fica preso na tela quando a pessoa desiste dele.
  useEffect(() => {
    if (!aberto) return;
    const fora = (e: MouseEvent) => {
      if (caixa.current && !caixa.current.contains(e.target as Node)) setAberto(false);
    };
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setAberto(false);
    document.addEventListener("mousedown", fora);
    window.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("mousedown", fora);
      window.removeEventListener("keydown", esc);
    };
  }, [aberto]);

  if (!eu) return null;

  const iniciais = (eu.nome || "?")
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0]?.toUpperCase())
    .join("");

  const item =
    "block w-full rounded px-3 py-2 text-left text-[14px] text-tinta no-underline hover:bg-superficie2";

  const menuUsuario = (
    <>
        {aberto && (
          <div
            role="menu"
            id="menu-usuario"
            className={`cartao absolute z-50 w-[236px] p-1.5 shadow-[0_10px_30px_rgba(0,0,0,.14)] ${
              variante === "lateral" ? "bottom-full left-0 mb-1.5" : "right-0 mt-1.5"}`}
          >
            {/* Quem sou eu, dito uma vez: no celular o nome não cabe no botão. */}
            <div className="border-b border-linha px-3 pb-2 pt-1.5">
              <p className="truncate text-[14px] font-semibold">{eu.nome}</p>
              <p className="truncate text-[12.5px] text-suave">
                {eu.papeis.join(", ") || "sem papel"}
              </p>
            </div>
            <div className="pt-1.5">
              <Link href="/alertas" className={`${item} flex items-center justify-between`} onClick={() => setAberto(false)}>
                Alertas
                {nAlertas > 0 && (
                  <span className={`rounded-full px-1.5 text-[11px] font-bold leading-[18px] ${corSelo}`}>{nAlertas}</span>
                )}
              </Link>
              {/* ⚠️ **A Ajuda vive AQUI, e não no menu lateral.** O manual é de
                  QUEM está usando — como o alerta e o perfil —, e não é assunto
                  do sistema como estoque ou compras. E é o único item sem
                  permissão nenhuma: quem tem menos acesso é justamente quem
                  mais precisa dele. */}
              <Link href="/ajuda" className={item} onClick={() => setAberto(false)}>
                Ajuda
              </Link>
              {/* 🔑 **Meu consumo vive aqui pelo mesmo motivo que a Ajuda**
                  (04/09/2026, pedido do dono: "isto pode estar dentro do menu
                  do usuario"). É do QUEM está usando, não assunto do sistema —
                  e, como a Ajuda, não exige permissão nenhuma: ninguém precisa
                  de autorização para ver a própria dívida. */}
              <Link href="/meu-consumo" className={item} onClick={() => setAberto(false)}>
                Meu consumo
              </Link>
              <ItemOcultarValores className={`${item} w-full text-left sm:hidden`} aoClicar={() => setAberto(false)} />
              <Link href="/perfil" className={item} onClick={() => setAberto(false)}>
                Perfil
              </Link>
              <Link href="/trocar-senha" className={item} onClick={() => setAberto(false)}>
                Alterar senha
              </Link>
              {/* ⚠️ Sair se anuncia ANTES do clique: vermelho no hover, como
                  `.link-acao-erro`. É a única ação daqui que interrompe o
                  trabalho de quem clicou. */}
              <button
                type="button"
                className={`${item} hover:bg-superficie2 hover:text-erro`}
                onClick={() => {
                  setAberto(false);
                  void sair();
                }}
              >
                Sair
              </button>
            </div>
          </div>
        )}
    </>
  );

  const ajuda = (
    <Link href="/ajuda" aria-label="Ajuda" title="Ajuda"
          className="hidden h-10 w-10 shrink-0 items-center justify-center rounded-[10px] text-suave hover:bg-superficie2 hover:text-tinta sm:flex">
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"
           strokeLinejoin="round" aria-hidden><path d="M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z M9.5 9a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.6V14 M12 17.5h.01" /></svg>
    </Link>
  );
  const sino = (
    <Link href="/alertas" id="sino-alertas" aria-label={nAlertas ? `Alertas: ${nAlertas}` : "Alertas"} title={dicaSino}
          className="relative hidden h-10 w-10 shrink-0 items-center justify-center rounded-[10px] text-suave hover:bg-superficie2 hover:text-tinta sm:flex">
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"
           strokeLinejoin="round" aria-hidden><path d="M6 9a6 6 0 1 1 12 0c0 6 2.5 7.5 2.5 7.5h-17S6 15 6 9z M10 20a2 2 0 0 0 4 0" /></svg>
      {nAlertas > 0 && (
        <span id="sino-contagem" data-critico={alertas?.critico ? "1" : "0"}
              className={`absolute right-0.5 top-0.5 min-w-[18px] rounded-full px-1 text-center text-[10.5px] font-bold leading-[18px] ${corSelo}`}>
          {nAlertas > 9 ? "9+" : nAlertas}
        </span>
      )}
    </Link>
  );

  // 🔑 **O pé do menu no computador** (1.5.02, protótipo): quem entrou embaixo, à esquerda, com o
  // menu dele abrindo para CIMA; e numa linha acima, os mesmos botões que o topo tinha — favoritar a
  // tela, esconder valores, ajuda e alertas — e o "atualizado às" (pedido do dono, 29/09/2026).
  if (variante === "lateral") {
    return (
      <div id="pe-lateral" className="flex flex-col gap-1 border-t border-linha px-3 pb-3 pt-2">
        <div className="pe-lateral-botoes flex items-center gap-0.5">
          {aoAbrirMenu && <EstrelaDaTela caminho={caminho} />}
          <BotaoOcultarValores className="hidden sm:flex" />
          {ajuda}
          {sino}
          {atualizado && (
            <span className="pe-lateral-texto ml-auto pr-1 text-[11.5px] text-suave" title="quando esta tela buscou os dados">
              {atualizado}
            </span>
          )}
        </div>
        <div className="relative" ref={caixa}>
          <button
            type="button"
            aria-haspopup="menu"
            aria-expanded={aberto}
            onClick={() => setAberto((a) => !a)}
            className="flex w-full items-center gap-2.5 rounded-xl p-1.5 text-left hover:bg-[#e8e1d3]"
          >
            <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-erva-claro text-[13px] font-semibold text-erva">
              {iniciais || "?"}
            </span>
            <span className="pe-lateral-texto flex min-w-0 flex-1 flex-col leading-tight">
              <span className="truncate text-[13.5px] font-semibold">{eu.nome}</span>
              <span className="truncate text-[12px] text-suave">{eu.papeis[0] ?? ""}</span>
            </span>
          </button>
          {menuUsuario}
        </div>
      </div>
    );
  }

  return (
    <header
      id="barra-superior"
      className="sticky top-0 z-40 flex h-16 items-center gap-3 border-b border-linha bg-papel/95 px-4 backdrop-blur-sm sm:px-6"
    >
      {aoAbrirMenu && <button
        // 🔑 1.3.0: o ☰ do protótipo, em todo tamanho — no computador recolhe a lateral em ícones.
        className="flex h-10 w-10 shrink-0 items-center justify-center rounded-[10px] hover:bg-superficie2"
        onClick={aoAbrirMenu}
        aria-label="Abrir menu"
        title="Recolher ou abrir o menu"
      >
        <span className="flex flex-col gap-[3px]">
          <span className="block h-[2px] w-4 bg-tinta" />
          <span className="block h-[2px] w-4 bg-tinta" />
          <span className="block h-[2px] w-4 bg-tinta" />
        </span>
      </button>}

      <div className="min-w-0 flex-1 lg:w-[252px] lg:flex-none">{marca}</div>

      {/* 1.5.02: a busca de telas saiu do topo — no computador não há topo (a moldura é a lateral), e
          no celular ela sempre esteve na gaveta. */}
      <div className="min-w-0 flex-1" />

      {/* 🔑 05/12/2026: a estrela favorita a tela aberta nos atalhos do Início. */}
      {aoAbrirMenu && <EstrelaDaTela caminho={caminho} />}

      {/* ⚠️ Visível também no celular: com várias lojas, a etiqueta é o seletor — é o único
          lugar de trocar de loja. */}
      {loja && <div className="min-w-0 shrink">{loja}</div>}
      {atualizado && (
        <span className="hidden shrink-0 text-[12.5px] text-suave md:inline" title="quando esta tela buscou os dados">
          atualizado às {atualizado}
        </span>
      )}

      {/* 🔑 Melhoria #7 (17/12/2026): esconder os valores, como no app do banco. ⚠️ No celular o topo não tem lugar
          (o olho encavalava no seletor de loja e no avatar): lá ele mora no menu do usuário. */}
      <BotaoOcultarValores className="hidden sm:flex" />
      {/* Ajuda e alertas à mão, como no protótipo (continuam também no menu do usuário). */}
      {ajuda}
      {sino}

      <div className="relative shrink-0" ref={caixa}>
        <button
          type="button"
          aria-haspopup="menu"
          aria-expanded={aberto}
          onClick={() => setAberto((a) => !a)}
          className="flex items-center gap-2.5 rounded-xl py-1 pl-1 pr-2 hover:bg-superficie2 sm:pr-2.5"
        >
          <span className="relative flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-erva-claro text-[12.5px] font-extrabold text-erva">
            {iniciais || "?"}
            {/* No celular o sino some: o ponto no avatar avisa que há alerta no menu. */}
            {nAlertas > 0 && (
              <span id="avatar-ponto" aria-hidden
                    className={`absolute -right-0.5 -top-0.5 h-2.5 w-2.5 rounded-full ring-2 ring-superficie sm:hidden ${
                      alertas?.critico ? "bg-erro" : "bg-alerta"}`} />
            )}
          </span>
          {/* O nome some no celular: 32 caracteres ao lado do avatar empurram a
              marca para fora. O avatar continua sendo o alvo. */}
          <span className="hidden max-w-[180px] flex-col items-start leading-tight sm:flex">
            <span className="max-w-full truncate text-[13.5px] font-bold">{eu.nome}</span>
            <span className="max-w-full truncate text-[12px] text-suave">{eu.papeis[0] ?? ""}</span>
          </span>
          <svg viewBox="0 0 10 6" aria-hidden className="h-[6px] w-[10px] shrink-0 text-suave">
            <path
              d="M1 1l4 4 4-4"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.6"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
        </button>

        {menuUsuario}
      </div>
    </header>
  );
}

/**
 * ☆/★ da tela aberta (pedido do dono, 05/12/2026: "favoritar telas e elas ficam no dashboard").
 * Só aparece em tela que é ITEM do menu e que a pessoa pode abrir — a ficha de um produto não é
 * destino de atalho. Grava na hora, no mesmo lugar que o "Personalizar" do Início
 * (`lib/atalhos-inicio.ts`), com o mesmo teto de 10.
 */
function EstrelaDaTela({ caminho }: { caminho: string }) {
  const aviso = useAviso();
  const { carregado, escolhidos, disponiveis } = useAtalhos();
  const [gravando, setGravando] = useState(false);
  const tela = disponiveis.find((t) => t.href === caminho);
  if (!tela || !carregado) return null;
  const visiveis = escolhidos.filter((h) => disponiveis.some((t) => t.href === h));
  const favorita = visiveis.includes(tela.href);

  async function alternar() {
    if (!tela) return;
    if (!favorita && visiveis.length >= MAX_ATALHOS) {
      aviso.erro(`Já são ${MAX_ATALHOS} atalhos. Tire um em "Personalizar", no quadro Atalhos do Início.`);
      return;
    }
    setGravando(true);
    try {
      await gravarAtalhos(favorita ? visiveis.filter((h) => h !== tela.href) : [...visiveis, tela.href]);
      aviso.sucesso(favorita ? `"${nomeCompletoDaTela(tela)}" saiu dos atalhos do Início.` : `"${nomeCompletoDaTela(tela)}" está nos atalhos do Início.`);
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Falha ao gravar o atalho");
    } finally {
      setGravando(false);
    }
  }

  return (
    <button type="button" id="favoritar-tela" aria-pressed={favorita} disabled={gravando}
            onClick={() => void alternar()}
            title={favorita ? "Tirar dos atalhos do Início" : "Favoritar: pôr nos atalhos do Início"}
            aria-label={favorita ? `Tirar ${tela.nome} dos atalhos do Início` : `Favoritar ${tela.nome}`}
            className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-[10px] hover:bg-superficie2 ${
              favorita ? "text-alerta" : "text-suave hover:text-tinta"}`}>
      <svg width="20" height="20" viewBox="0 0 24 24" fill={favorita ? "currentColor" : "none"} stroke="currentColor"
           strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
        <path d="M12 3.5l2.6 5.3 5.9.9-4.3 4.1 1 5.8L12 16.9l-5.2 2.7 1-5.8-4.3-4.1 5.9-.9z" />
      </svg>
    </button>
  );
}
