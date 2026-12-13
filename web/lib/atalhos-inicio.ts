"use client";

import { useEffect, useMemo, useSyncExternalStore } from "react";

import { telasDisponiveis, type ItemMenu } from "@/lib/menu";
import { gravarPreferencia, lerPreferencia } from "@/lib/preferencias";
import { useSessao } from "@/lib/sessao";

/**
 * 🔑 **Os atalhos do Início são as telas favoritas de CADA UM** (pedido do dono, 05/12/2026:
 * *"favoritar telas e elas ficam no dashboard … onde podemos personalizar os atalhos"* e *"um
 * botão personalizar … mostra todos os menus disponíveis e o usuário pode selecionar até 10"*).
 *
 * Gravados em `preferencias_usuario`, chave `inicio:atalhos`, como a lista de `href` do menu, na
 * ordem escolhida. Nulo = nunca escolheu: valem os atalhos de antes (`PADRAO`).
 * ⚠️ **No Início, não no menu.** Os atalhos fixados no MENU saíram em 05/10/2026 a pedido do dono
 * (`padroes-de-ui.md`); os favoritos moram no quadro "Atalhos" e na estrela da barra do topo.
 * ⚠️ A lista diz o que a pessoa QUER; o que aparece é o que ela PODE (`telasDisponiveis`): tela
 * desligada ou sem permissão some do quadro sem sair da escolha salva.
 * ⚠️ Um estado só no módulo: a estrela do topo e o quadro do Início mudam juntos.
 */
export const CHAVE_ATALHOS = "inicio:atalhos";
export const MAX_ATALHOS = 10;
export const PADRAO_ATALHOS = ["/compras", "/producao", "/produtos", "/inventario", "/relatorios", "/bi"];

// ⚠️ `de`: o usuário dono do que está em memória. Sair e entrar com outro não recarrega a página,
// e sem isto o segundo veria os atalhos do primeiro.
type Estado = { de: number | null; carregado: boolean; hrefs: string[] | null };
let estado: Estado = { de: null, carregado: false, hrefs: null };
let pedindo: Promise<void> | null = null;
const ouvintes = new Set<() => void>();
const mudar = (e: Estado) => {
  estado = e;
  ouvintes.forEach((f) => f());
};

function carregar(de: number) {
  if ((estado.de === de && estado.carregado) || pedindo) return;
  mudar({ de, carregado: false, hrefs: null });
  pedindo = lerPreferencia<{ telas?: unknown }>(CHAVE_ATALHOS)
    .then((v) => {
      const telas = Array.isArray(v?.telas) ? v!.telas.filter((t): t is string => typeof t === "string") : null;
      mudar({ de, carregado: true, hrefs: telas });
    })
    // ⚠️ Falhar ao ler não pode sumir com o quadro: ficam os de sempre.
    .catch(() => mudar({ de, carregado: true, hrefs: null }))
    .finally(() => { pedindo = null; });
}

/** Grava a escolha (já limitada a 10, sem repetidos). */
export async function gravarAtalhos(hrefs: string[]) {
  const telas = [...new Set(hrefs)].slice(0, MAX_ATALHOS);
  await gravarPreferencia(CHAVE_ATALHOS, { versao: 1, telas });
  mudar({ ...estado, carregado: true, hrefs: telas });
}

export type Tela = ItemMenu & { grupo: string };

/**
 * 🔑 **O nome COMPLETO da tela, como se chega a ela pelo menu** (pedido do dono, 13/12/2026: *"temos
 * no menu, Vales > Emissão. No atalho fica Emissão, emissão de que?"*). Fora do menu o nome sozinho
 * não diz nada — "Painel", "Cadastro", "Configuração" existem em vários grupos. Vai o subgrupo (ou o
 * grupo) na frente: "Vales › Emissão", "Financeiro › Contas a pagar".
 * ⚠️ Quando o nome É o do grupo ("CMV" no grupo CMV), não repete.
 */
export function contextoDaTela(t: Pick<Tela, "nome" | "grupo" | "subgrupo">): string | null {
  const contexto = t.subgrupo || t.grupo;
  return !contexto || contexto === t.nome || contexto === "Início" ? null : contexto;
}

export function nomeCompletoDaTela(t: Pick<Tela, "nome" | "grupo" | "subgrupo">): string {
  const contexto = contextoDaTela(t);
  return contexto ? `${contexto} › ${t.nome}` : t.nome;
}

/** As telas que esta pessoa pode abrir (sem o Início, que já é onde o quadro mora). */
export function useTelasDisponiveis(): Tela[] {
  const { eu, pode } = useSessao();
  return useMemo(() => telasDisponiveis({
    pode,
    enviaAoPdv: !!eu?.enviar_ao_pdv,
    variasLojas: (eu?.unidades.length ?? 0) > 1,
    temReservas: !!eu?.reservas_ligado,
    programador: !!eu?.programador,
    desligadas: new Set(eu?.telas_desligadas ?? []),
  }).filter((t) => t.href !== "/"), [pode, eu]);
}

/**
 * Os favoritos desta pessoa: `escolhidos` é o que está salvo (ou o padrão), `telas` o que se
 * desenha — só o que ela pode abrir, na ordem dela.
 */
export function useAtalhos() {
  const e = useSyncExternalStore(
    (f) => { ouvintes.add(f); return () => { ouvintes.delete(f); }; },
    () => estado,
    () => estado,
  );
  const { eu } = useSessao();
  const idUsuario = eu?.id ?? null;
  useEffect(() => { if (idUsuario !== null) carregar(idUsuario); }, [idUsuario]);
  const disponiveis = useTelasDisponiveis();
  const porHref = useMemo(() => new Map(disponiveis.map((t) => [t.href, t])), [disponiveis]);
  const salvos = e.de === idUsuario ? e.hrefs : null;
  const escolhidos = useMemo(
    () => salvos ?? PADRAO_ATALHOS.filter((h) => porHref.has(h)).slice(0, 4),
    [salvos, porHref],
  );
  const telas = useMemo(
    () => escolhidos.map((h) => porHref.get(h)).filter((t): t is Tela => !!t),
    [escolhidos, porHref],
  );
  return { carregado: e.de === idUsuario && e.carregado, personalizado: salvos !== null, escolhidos, telas, disponiveis };
}
