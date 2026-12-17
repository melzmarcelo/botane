"use client";

import { KeyboardEvent, useCallback, useEffect, useRef, useState } from "react";
import { FonteBusca, ItemBusca, reativarProduto } from "@/lib/busca-cadastro";
import { Aviso, Carregando, Modal, Vazio } from "@/components/ui";
import { useSessao } from "@/lib/sessao";
import { semAcento } from "@/lib/texto";

/**
 * O campo de busca de cadastro — o padrão do sistema onde havia combobox.
 *
 * Combobox serve até umas dezenas de linhas. Com dois mil insumos vira um rolo
 * impossível, e quem sabe o código do produto tem de procurá-lo com o olho
 * numa lista alfabética.
 *
 * Aqui se digita código ou nome e se dá **Tab**:
 *
 * * um só resultado  → preenche e segue, sem tirar a mão do teclado;
 * * mais de um       → abre a janela de pesquisa JÁ FILTRADA pelo que foi
 *                      digitado, que é o gesto que a pessoa faria em seguida;
 * * nenhum           → abre a janela também, para corrigir o termo ali mesmo,
 *                      em vez de devolver um "não encontrado" e deixar o campo
 *                      com o texto errado.
 *
 * A lupa ao lado abre a janela direto, para quem não sabe o que procura.
 */

const POR_PAGINA = 25;

/**
 * Os resultados que têm o texto digitado em sequência, e não só as palavras soltas.
 *
 * 🔑 A busca por palavras (169) acha mais gente: em "FREELA TELA A", o "A" também casa com
 * "FREELA TELA B". Sem isto, o nome INTEIRO digitado deixava de resolver no Tab e abria a janela.
 * ⚠️ Olha também os nomes que a linha não mostra (razão social, nome curto): outro cadastro com
 * a mesma frase ali é dúvida, e dúvida abre a janela.
 */
function comAFrase(itens: ItemBusca[], termo: string): ItemBusca[] {
  const frase = semAcento(termo);
  return itens.filter((i) =>
    [i.nome, i.codigo, i.bruto?.nome, i.bruto?.nome_fantasia, i.bruto?.nome_curto, i.bruto?.codigo_barras]
      .some((t) => typeof t === "string" && semAcento(t).includes(frase)));
}

export default function BuscaCadastro({
  fonte,
  selecionado,
  aoEscolher: aoEscolherOriginal,
  disabled = false,
  required = false,
  autoFocus = false,
  className = "",
  id,
  aoEscolherVarios: aoEscolherVariosOriginal,
  jaEscolhidos,
  // 🔑 03/12/2026, pedido do dono: "a lista suspensa em todas as buscas de produto e demais no
  // sistema, igual à ordem de compra" — ligada por padrão; quem precisar do Tab antigo passa `false`.
  sugerirAoDigitar = true,
}: {
  fonte: FonteBusca;
  selecionado: { id: number; rotulo: string } | null;
  aoEscolher: (item: ItemBusca | null) => void;
  disabled?: boolean;
  required?: boolean;
  autoFocus?: boolean;
  className?: string;
  id?: string;
  /**
   * 🔑 **Quando existe, a janela ganha caixinhas e devolve VARIOS de uma vez.**
   * E opcional de proposito: este componente serve a dezenas de telas em que
   * escolher um e o certo, e ligar a caixinha em todas mudaria o significado do
   * clique em lugares que nunca pediram isso.
   */
  aoEscolherVarios?: (itens: ItemBusca[]) => void;
  /** Ids ja na lista de quem chamou — aparecem marcados e nao se somam de novo. */
  jaEscolhidos?: number[];
  /**
   * 🔑 **Lista suspensa enquanto se digita** (26/11/2026, pedido do dono para a ordem de
   * compra: "ao ir digitando o produto, já ir apresentando os produtos em uma lista suspensa
   * abaixo do campo, para ir adicionando sem abrir a tela de pesquisa"). ↑ ↓ andam, Enter ou
   * Tab escolhem o marcado, Esc fecha. Sem a lista aberta, Tab e Enter fazem o de sempre.
   * ⚠️ Opcional de propósito, como `aoEscolherVarios`: o componente serve dezenas de telas, e
   * em várias o Tab que resolve sozinho é o gesto que a equipe já tem na mão.
   */
  sugerirAoDigitar?: boolean;
}) {
  const { pode } = useSessao();
  /**
   * 🔑 (17/12/2026, pedido do dono) **Inativo escolhido pergunta "deseja ativar?"** antes de chegar à tela —
   * só nas fontes `reativavel` (produtos com `comInativos`). Na escolha de vários, os ativos seguem e a
   * pergunta vale para os inativos juntos; recusar devolve só os ativos.
   */
  const [inativos, setInativos] = useState<{ itens: ItemBusca[]; resto: ItemBusca[]; multi: boolean } | null>(null);
  const [ativando, setAtivando] = useState(false);
  const [erroAtivar, setErroAtivar] = useState<string | null>(null);
  const aoEscolher = useCallback((item: ItemBusca | null) => {
    if (item && fonte.reativavel && item.bruto?.ativo === false) {
      setErroAtivar(null);
      setInativos({ itens: [item], resto: [], multi: false });
      return;
    }
    aoEscolherOriginal(item);
  }, [fonte.reativavel, aoEscolherOriginal]);
  const aoEscolherVarios = aoEscolherVariosOriginal
    ? (itens: ItemBusca[]) => {
        const ina = fonte.reativavel ? itens.filter((i) => i.bruto?.ativo === false) : [];
        if (!ina.length) {
          aoEscolherVariosOriginal(itens);
          return;
        }
        setErroAtivar(null);
        setInativos({ itens: ina, resto: itens.filter((i) => !ina.includes(i)), multi: true });
      }
    : undefined;
  const [texto, setTexto] = useState(selecionado?.rotulo ?? "");
  const [aberto, setAberto] = useState(false);
  const [resolvendo, setResolvendo] = useState(false);
  const campo = useRef<HTMLInputElement>(null);
  // Tab dispara blur e o blur também resolve: sem esta trava a busca sairia
  // duas vezes e a janela abriria por cima de si mesma.
  const resolvendoRef = useRef(false);
  /**
   * 🔑 **Entrar no campo com um registro já escolhido SELECIONA o texto**
   * (05/10/2026, pedido do dono, a partir do protótipo de precificação). Quem
   * volta ao campo quer trocar: sem isto, digitar emendava no rótulo anterior
   * ("PDV-123 · Cappuccinofatia"), a busca não achava nada e a janela abria
   * vazia.
   * ⚠️ **Só quando o campo mostra o escolhido** — com texto solto em digitação,
   * selecionar tudo apagaria o que a pessoa acabou de escrever.
   * ⚠️ **Só no clique que DEU o foco.** O segundo clique posiciona o cursor
   * normalmente: quem quer corrigir uma letra do meio não pode ficar preso a
   * "seleciona tudo" para sempre.
   */
  const acabouDeFocar = useRef(false);
  const [sugestoes, setSugestoes] = useState<ItemBusca[] | null>(null);
  const [marcada, setMarcada] = useState(0);
  const [focado, setFocado] = useState(false);
  // ⚠️ Escolher pela lista com Tab tira o foco, e o blur chamaria `resolver` com o texto
  // ainda digitado (o estado novo não chegou): buscaria de novo e poderia abrir a janela.
  const escolheuPelaLista = useRef(false);

  // Quem manda no texto é a escolha: trocar o item por fora (carregar uma nota
  // para corrigir, por exemplo) tem de aparecer no campo.
  useEffect(() => {
    setTexto(selecionado?.rotulo ?? "");
  }, [selecionado?.id, selecionado?.rotulo]);

  /**
   * `peloBlur`: com a lista suspensa ligada, sair do campo só escolhe quando há UM resultado. Com
   * vários, a janela não abre sozinha — foi ela, pulando ao clicar em outro lugar da tela, o que
   * o dono pediu para não ver. O texto fica, a lista volta ao focar, e o Enter (explícito) abre.
   */
  const resolver = useCallback(async (peloBlur = false) => {
    if (disabled || resolvendoRef.current) return;
    const termo = texto.trim();
    if (termo === (selecionado?.rotulo ?? "").trim()) return;   // nada mudou
    if (!termo) {
      aoEscolher(null);
      return;
    }
    resolvendoRef.current = true;
    setResolvendo(true);
    try {
      const { itens } = await fonte.buscar(termo, POR_PAGINA);
      // 🔑 O código EXATO resolve mesmo com outros resultados (169): quem digitou "123" quer o
      // 123, e não a janela com tudo o que contém 123. Dois com o mesmo código: pergunta.
      const exatos = itens.filter((i) => i.codigo?.toLowerCase() === termo.toLowerCase());
      // ⚠️ A frase só decide com a lista INTEIRA na mão: numa página cheia, pode haver outro
      // cadastro com a mesma frase na página seguinte. Dois códigos iguais também perguntam.
      const frase = !exatos.length && itens.length < POR_PAGINA ? comAFrase(itens, termo) : [];
      const unico = [exatos, itens, frase].find((lista) => lista.length === 1)?.[0];
      if (unico) {
        aoEscolher(unico);
      } else if (!(peloBlur && sugerirAoDigitar)) {
        setAberto(true);
      }
    } catch {
      if (!(peloBlur && sugerirAoDigitar)) setAberto(true);
    } finally {
      setResolvendo(false);
      resolvendoRef.current = false;
    }
  }, [texto, selecionado?.rotulo, disabled, fonte, aoEscolher, sugerirAoDigitar]);

  /** O campo está mostrando exatamente o registro escolhido (e não um texto em digitação). */
  const mostraOEscolhido = !!selecionado && texto === selecionado.rotulo;

  // A lista suspensa: a partir de duas letras, 250 ms depois da última tecla.
  useEffect(() => {
    if (!sugerirAoDigitar || !focado || mostraOEscolhido || texto.trim().length < 2) {
      setSugestoes(null);
      return;
    }
    let vivo = true;
    const t = setTimeout(async () => {
      try {
        const termo = texto.trim().toLowerCase();
        const { itens } = await fonte.buscar(texto.trim(), 8);
        if (!vivo) return;
        // 🔑 O código EXATO primeiro: a busca ordena por nome, e quem digitou "123" quer o 123,
        // não o primeiro nome em ordem alfabética que contém 123.
        const exato = itens.filter((i) => i.codigo?.toLowerCase() === termo);
        setSugestoes([...exato, ...itens.filter((i) => !exato.includes(i))]);
        setMarcada(0);
      } catch {
        if (vivo) setSugestoes(null);
      }
    }, 250);
    return () => {
      vivo = false;
      clearTimeout(t);
    };
  }, [sugerirAoDigitar, focado, mostraOEscolhido, texto, fonte]);

  const listaAberta = !!sugestoes && focado && !mostraOEscolhido;

  function escolherDaLista(item: ItemBusca, devolverFoco: boolean) {
    escolheuPelaLista.current = !devolverFoco;
    setSugestoes(null);
    aoEscolher(item);
    setTexto(rotuloDe(item));
    if (devolverFoco) requestAnimationFrame(() => campo.current?.focus());
  }

  function aoTeclar(e: KeyboardEvent<HTMLInputElement>) {
    if (listaAberta && sugestoes.length) {
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        setMarcada((n) => e.key === "ArrowDown"
          ? Math.min(n + 1, sugestoes.length - 1) : Math.max(n - 1, 0));
        return;
      }
      if (e.key === "Enter" || e.key === "Tab") {
        // Enter não envia o formulário; Tab escolhe e segue para o próximo campo.
        if (e.key === "Enter") e.preventDefault();
        escolherDaLista(sugestoes[marcada], e.key === "Enter");
        return;
      }
    }
    if (e.key === "Escape" && listaAberta) {
      e.preventDefault();
      setSugestoes(null);
      return;
    }
    if (e.key === "Enter") {
      // Enter num campo de busca não pode enviar o formulário: a pessoa está
      // resolvendo o item, não terminando o lançamento.
      e.preventDefault();
      void resolver();
    }
  }

  function escolher(item: ItemBusca | null) {
    aoEscolher(item);
    setAberto(false);
    setTexto(item ? rotuloDe(item) : "");
    // Devolve o foco: quem escolheu na janela continua a preencher no teclado.
    requestAnimationFrame(() => campo.current?.focus());
  }

  return (
    <>
      <div className={`relative flex gap-1.5 ${className}`}>
        <input
          id={id}
          ref={campo}
          className="campo"
          autoFocus={autoFocus}
          disabled={disabled}
          required={required && !selecionado}
          placeholder={fonte.placeholder}
          value={texto}
          onChange={(e) => setTexto(e.target.value)}
          role={sugerirAoDigitar ? "combobox" : undefined}
          aria-expanded={sugerirAoDigitar ? listaAberta : undefined}
          aria-controls={sugerirAoDigitar && id ? `${id}-lista` : undefined}
          autoComplete={sugerirAoDigitar ? "off" : undefined}
          onFocus={(e) => {
            setFocado(true);
            if (!mostraOEscolhido) return;
            acabouDeFocar.current = true;
            e.currentTarget.select();
          }}
          onClick={(e) => {
            // O `mouseup` do clique que deu o foco desfaz a seleção do `onFocus`
            // em parte dos navegadores — refaz aqui, uma vez só.
            if (acabouDeFocar.current && mostraOEscolhido) e.currentTarget.select();
            acabouDeFocar.current = false;
          }}
          onBlur={() => {
            acabouDeFocar.current = false;
            setFocado(false);
            if (escolheuPelaLista.current) {
              escolheuPelaLista.current = false;
              return;
            }
            void resolver(true);
          }}
          onKeyDown={aoTeclar}
          aria-label={fonte.titulo}
        />
        <button
          type="button"
          className="btn btn-secundario btn-pequeno shrink-0"
          disabled={disabled}
          onClick={() => setAberto(true)}
          aria-label={fonte.titulo}
          title={fonte.titulo}
        >
          {resolvendo ? "…" : <Lupa />}
        </button>
        {listaAberta && (
          <ul id={id ? `${id}-lista` : undefined} role="listbox" data-sugestoes
              className="absolute left-0 right-0 top-full z-30 mt-1 max-h-72 overflow-y-auto rounded-lg border border-linha bg-superficie py-1 shadow-lg">
            {!sugestoes.length ? (
              <li className="px-3 py-2 text-[13.5px] text-suave">
                Nenhum {fonte.singular} com “{texto.trim()}”.
              </li>
            ) : sugestoes.map((item, n) => (
              <li key={item.id} role="option" aria-selected={n === marcada} data-sugestao={item.id}
                  className={`cursor-pointer px-3 py-2 sm:py-1.5 ${n === marcada ? "bg-erva-claro" : "hover:bg-erva-claro/60"}`}
                  // ⚠️ `mousedown` sem padrão: senão o campo perde o foco antes do clique, e o
                  // blur resolveria o texto digitado por conta própria.
                  onMouseDown={(e) => e.preventDefault()}
                  onMouseEnter={() => setMarcada(n)}
                  onClick={() => escolherDaLista(item, true)}>
                {/* 17/12/2026: o NOME primeiro — no celular o código na frente empurrava o fim do nome,
                    que é o que diferencia um produto do outro. */}
                <p className="break-words text-[14px] leading-snug">
                  {item.nome}
                  {item.codigo && <span className="mono ml-1.5 hidden text-[12px] text-suave lg:inline">{item.codigo}</span>}
                </p>
                {item.detalhe && <p className="text-[12.5px] text-suave">{item.detalhe}</p>}
              </li>
            ))}
          </ul>
        )}
      </div>

      {aberto && (
        <Janela
          fonte={fonte}
          termoInicial={texto}
          aoFechar={() => {
            setAberto(false);
            // Fechar sem escolher devolve o campo ao que ele mostrava: deixar
            // um texto solto que não corresponde a registro nenhum faria a
            // pessoa achar que escolheu.
            setTexto(selecionado?.rotulo ?? "");
            requestAnimationFrame(() => campo.current?.focus());
          }}
          aoEscolher={escolher}
          aoEscolherVarios={
            aoEscolherVarios
              ? (itens) => {
                  aoEscolherVarios(itens);
                  setAberto(false);
                  setTexto("");
                  requestAnimationFrame(() => campo.current?.focus());
                }
              : undefined
          }
          jaEscolhidos={jaEscolhidos}
        />
      )}
      {inativos && (
        <PerguntaInativo
          itens={inativos.itens}
          podeAtivar={pode("cadastros.produtos")}
          ativando={ativando}
          erro={erroAtivar}
          aoCancelar={() => {
            const { resto, multi } = inativos;
            setInativos(null);
            if (multi && resto.length) aoEscolherVariosOriginal?.(resto);
            setTexto(selecionado?.rotulo ?? "");
            requestAnimationFrame(() => campo.current?.focus());
          }}
          aoAtivar={async () => {
            setAtivando(true);
            setErroAtivar(null);
            try {
              const prontos: ItemBusca[] = [];
              for (const i of inativos.itens) {
                await reativarProduto(i.id);
                prontos.push({
                  ...i,
                  detalhe: i.detalhe?.replace(/^INATIVO( · )?/, "") || null,
                  bruto: { ...(i.bruto ?? {}), ativo: true },
                });
              }
              const { resto, multi } = inativos;
              setInativos(null);
              if (multi) aoEscolherVariosOriginal?.([...resto, ...prontos]);
              else {
                aoEscolherOriginal(prontos[0]);
                setTexto(rotuloDe(prontos[0]));
              }
            } catch (e) {
              setErroAtivar(e instanceof Error ? e.message : "Não foi possível ativar.");
            } finally {
              setAtivando(false);
            }
          }}
        />
      )}
    </>
  );
}

/**
 * 🔑 1.5.11 (17/12/2026, dono: "no mobile ou tablet, os campos Produto e demais que mostram o código junto com a
 * descrição: mostrar só a descrição — ajuda na visualização"). No computador (lg, 1024px) segue "código · nome";
 * abaixo disso, só o nome. A busca continua achando pelo código.
 * ⚠️ Decide na hora em que o rótulo é montado (ao escolher), não a cada desenho: o rótulo é comparado com o texto do
 * campo para saber se mudou.
 */
export function rotuloProduto(codigo: string | null | undefined, nome: string | null | undefined): string {
  const n = nome ?? "";
  if (!codigo || !mostraCodigo()) return n;
  return `${codigo} · ${n}`;
}

export function rotuloDe(item: ItemBusca): string {
  return rotuloProduto(item.codigo, item.nome);
}

/** Só no computador: no celular e no tablet o código ocupa a linha que o nome precisa. */
export function mostraCodigo(): boolean {
  return typeof window === "undefined" || window.matchMedia("(min-width: 1024px)").matches;
}

function Lupa() {
  return (
    <svg width="15" height="15" viewBox="0 0 16 16" aria-hidden fill="none">
      <circle cx="7" cy="7" r="4.6" stroke="currentColor" strokeWidth="1.6" />
      <path d="M10.6 10.6 L14 14" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
    </svg>
  );
}

function Janela({
  fonte,
  termoInicial,
  aoFechar,
  aoEscolher,
  aoEscolherVarios,
  jaEscolhidos = [],
}: {
  fonte: FonteBusca;
  termoInicial: string;
  aoFechar: () => void;
  aoEscolher: (item: ItemBusca) => void;
  aoEscolherVarios?: (itens: ItemBusca[]) => void;
  jaEscolhidos?: number[];
}) {
  const [termo, setTermo] = useState(termoInicial);
  const [itens, setItens] = useState<ItemBusca[] | null>(null);
  const [total, setTotal] = useState(0);
  const [pagina, setPagina] = useState(1);
  const [erro, setErro] = useState("");
  const [marcado, setMarcado] = useState(0);
  // ⚠️ **Sobrevive a troca do termo e a paginacao.** Quem marca tres, procura
  // outra coisa e marca mais dois espera levar os cinco -- zerar a cada busca
  // faria o trabalho sumir sem aviso, e a pessoa so notaria depois de confirmar.
  const [checados, setChecados] = useState<Map<number, ItemBusca>>(new Map());
  const multiplo = !!aoEscolherVarios;

  function alternar(item: ItemBusca) {
    setChecados((atual) => {
      const proximo = new Map(atual);
      if (proximo.has(item.id)) proximo.delete(item.id);
      else proximo.set(item.id, item);
      return proximo;
    });
  }

  useEffect(() => {
    let vivo = true;
    const t = setTimeout(async () => {
      try {
        // 🔑 **Uma pagina, com deslocamento** — nao "tudo desde o comeco
        // com limite maior", que era o `POR_PAGINA * pagina` de antes: para
        // chegar ao fim de 3.183 produtos ele buscaria os 3.183.
        const r = await fonte.buscar(termo, POR_PAGINA, (pagina - 1) * POR_PAGINA);
        if (!vivo) return;
        setItens(r.itens);
        // ⚠️ **Nulo e "o servidor nao disse", nao "zero".** Ele so manda o total
        // na PRIMEIRA pagina — recontar a cada clique custaria a tabela inteira.
        // Trocar o nulo pelo tamanho do que veio devolvia 25 na pagina 2, e o
        // rodape sumia justamente para quem estava navegando. Guarda o que ja
        // tinha; o `|| r.itens.length` so vale no primeiro carregamento.
        setTotal((antes) => r.total ?? (antes || r.itens.length));
        setMarcado(0);
        setErro("");
      } catch (e) {
        if (vivo) setErro(e instanceof Error ? e.message : "Falha na busca");
      }
    }, itens === null ? 0 : 250);
    return () => {
      vivo = false;
      clearTimeout(t);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [termo, pagina, fonte]);

  function aoTeclar(e: KeyboardEvent<HTMLInputElement>) {
    if (!itens?.length) return;
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setMarcado((n) => Math.min(n + 1, itens.length - 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setMarcado((n) => Math.max(n - 1, 0));
    } else if (e.key === "Enter") {
      e.preventDefault();
      // ⚠️ No modo múltiplo o Enter MARCA, não escolhe: fechar a janela no
      // primeiro Enter desfaria o que a caixinha existe para permitir.
      if (multiplo) alternar(itens[marcado]);
      else aoEscolher(itens[marcado]);
    }
  }

  return (
    <Modal
      titulo={fonte.titulo}
      descricao={
        multiplo
          ? "Digite parte do código ou do nome e marque quantos quiser."
          : "Digite parte do código ou do nome. ↑ ↓ para andar, Enter para escolher."
      }
      aoFechar={aoFechar}
    >
      <input
        className="campo"
        autoFocus
        placeholder={fonte.placeholder}
        value={termo}
        onChange={(e) => {
          setTermo(e.target.value);
          setPagina(1);
        }}
        onKeyDown={aoTeclar}
      />

      {erro && <p className="mt-3 border-l-2 border-erro py-1 pl-3 text-[14px] text-erro">{erro}</p>}

      <div className="mt-4 max-h-[46vh] overflow-y-auto">
        {!itens ? (
          <Carregando />
        ) : !itens.length ? (
          <Vazio>
            Nenhum {fonte.singular} com “{termo}”.
          </Vazio>
        ) : (
          <ul className="divide-y divide-linha">
            {itens.map((i, n) => {
              const jaEsta = jaEscolhidos.includes(i.id);
              const corpo = (
                <>
                  {i.codigo && (
                    <span className="mono hidden shrink-0 text-[12.5px] text-suave lg:inline">{i.codigo}</span>
                  )}
                  <span className="min-w-0 flex-1">
                    <span className="block text-[14.5px]">{i.nome}</span>
                    {i.detalhe && (
                      <span className="block text-[12.5px] text-suave">{i.detalhe}</span>
                    )}
                  </span>
                  {jaEsta && <span className="shrink-0 text-[12.5px] text-suave">já na lista</span>}
                </>
              );
              // ⚠️ **No modo multiplo a linha inteira e um `label`, nao um botao.**
              // Botao dentro de linha com caixinha faz o clique no texto disparar
              // a escolha imediata e fechar a janela -- que e o contrario do que
              // a caixinha promete.
              return (
                <li key={i.id}>
                  {multiplo ? (
                    <label
                      className={`flex w-full cursor-pointer items-baseline gap-3 px-2 py-2.5 ${
                        jaEsta ? "opacity-55" : "hover:bg-superficie2"
                      }`}
                    >
                      <input
                        type="checkbox"
                        className="shrink-0"
                        checked={jaEsta || checados.has(i.id)}
                        disabled={jaEsta}
                        onChange={() => alternar(i)}
                      />
                      {corpo}
                    </label>
                  ) : (
                    <button
                      type="button"
                      className={`flex w-full items-baseline gap-3 px-2 py-2.5 text-left ${
                        n === marcado ? "bg-erva-claro" : "hover:bg-superficie2"
                      }`}
                      onMouseEnter={() => setMarcado(n)}
                      onClick={() => aoEscolher(i)}
                    >
                      {corpo}
                    </button>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </div>

      {/* 🔑 **Paginacao de verdade** (09/09/2026, pedido do dono). Era um
          "Mostrar mais" que sempre buscava desde o comeco: dava para ver todos
          os produtos so filtrando, porque percorrer a lista custava trazer a
          lista inteira. Agora cada pagina e uma pagina, e da para ANDAR.
          ⚠️ O rodape aparece assim que existe mais de uma pagina — inclusive na
          ultima, onde o "Mostrar mais" sumia e deixava quem estava no fim sem
          caminho de volta. */}
      {!!itens && total > POR_PAGINA && (
        <div className="mt-3 flex flex-wrap items-center justify-between gap-3 border-t border-linha pt-3">
          <span className="text-[13px] text-suave">
            {(pagina - 1) * POR_PAGINA + 1}–{Math.min(pagina * POR_PAGINA, total)} de{" "}
            <b className="mono text-texto">{total.toLocaleString("pt-BR")}</b>
          </span>
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              className="btn btn-secundario btn-pequeno"
              onClick={() => setPagina((n) => Math.max(1, n - 1))}
              disabled={pagina <= 1}
              aria-label="Página anterior"
            >
              ‹
            </button>
            <span className="mono min-w-[76px] text-center text-[13px] text-suave">
              {pagina} de {Math.max(1, Math.ceil(total / POR_PAGINA))}
            </span>
            <button
              type="button"
              className="btn btn-secundario btn-pequeno"
              onClick={() => setPagina((n) => n + 1)}
              disabled={pagina >= Math.ceil(total / POR_PAGINA)}
              aria-label="Próxima página"
            >
              ›
            </button>
          </div>
        </div>
      )}

      {multiplo && (
        <div className="mt-4 flex flex-wrap items-center gap-3 border-t border-linha pt-3">
          <button
            type="button"
            className="btn btn-primario"
            disabled={!checados.size}
            onClick={() => aoEscolherVarios!([...checados.values()])}
          >
            {checados.size
              ? `Acrescentar ${checados.size}`
              : "Marque os que quiser"}
          </button>
          {!!checados.size && (
            <button
              type="button"
              className="btn btn-secundario"
              onClick={() => setChecados(new Map())}
            >
              Limpar
            </button>
          )}
          {/* ⚠️ O contador diz o TOTAL marcado, e nao "os desta pagina": quem
              marcou em duas buscas diferentes precisa saber que leva os dois
              grupos, senao confirma achando que perdeu os primeiros. */}
          <span className="text-[13px] text-suave">
            a marcação vale entre buscas
          </span>
        </div>
      )}
    </Modal>
  );
}

/**
 * A mesma busca, agora como FILTRO de lista.
 *
 * Filtrar é diferente de escolher: "café" tem de trazer os cinco cafés, senão
 * quem está conferindo o estoque perde a visão do grupo. Mas quem quer o razão
 * de UM produto não quer conferir os outros quatro.
 *
 * Por isso os dois convivem: o texto filtra solto, e a lupa **fixa** um
 * registro — que aparece como etiqueta, para ninguém achar que a lista está
 * curta por acaso.
 */
export function FiltroCadastro({
  fonte,
  texto,
  aoMudarTexto,
  fixado,
  aoFixar,
  placeholder,
  className = "",
}: {
  fonte: FonteBusca;
  texto: string;
  aoMudarTexto: (t: string) => void;
  fixado: { id: number; rotulo: string } | null;
  aoFixar: (item: { id: number; rotulo: string } | null) => void;
  placeholder?: string;
  className?: string;
}) {
  const [aberto, setAberto] = useState(false);

  if (fixado) {
    return (
      <div className={`flex items-center gap-2 ${className}`}>
        <span className="flex min-w-0 items-center gap-2 rounded border border-erva bg-erva-claro px-2.5 py-[7px]">
          <span className="truncate text-[14px] text-erva">{fixado.rotulo}</span>
          <button
            type="button"
            aria-label="tirar o filtro de produto"
            className="text-[16px] leading-none text-erva hover:text-tinta"
            onClick={() => aoFixar(null)}
          >
            ×
          </button>
        </span>
      </div>
    );
  }

  return (
    <>
      <div className={`flex gap-1.5 ${className}`}>
        <input
          className="campo"
          placeholder={placeholder ?? fonte.placeholder}
          value={texto}
          onChange={(e) => aoMudarTexto(e.target.value)}
          aria-label={fonte.titulo}
        />
        <button
          type="button"
          className="btn btn-secundario btn-pequeno shrink-0"
          onClick={() => setAberto(true)}
          aria-label={fonte.titulo}
          title={fonte.titulo}
        >
          <Lupa />
        </button>
      </div>

      {aberto && (
        <Janela
          fonte={fonte}
          termoInicial={texto}
          aoFechar={() => setAberto(false)}
          aoEscolher={(item) => {
            aoFixar({ id: item.id, rotulo: rotuloDe(item) });
            aoMudarTexto("");
            setAberto(false);
          }}
        />
      )}
    </>
  );
}

/** A pergunta do inativo escolhido (17/12/2026). Sem `cadastros.produtos`, só avisa a quem pedir. */
function PerguntaInativo({
  itens,
  podeAtivar,
  ativando,
  erro,
  aoCancelar,
  aoAtivar,
}: {
  itens: ItemBusca[];
  podeAtivar: boolean;
  ativando: boolean;
  erro: string | null;
  aoCancelar: () => void;
  aoAtivar: () => void;
}) {
  const um = itens.length === 1;
  const nomes = itens.map((i) => rotuloDe(i));
  return (
    <Modal
      titulo={um ? "Produto inativo" : `${itens.length} produtos inativos`}
      aoFechar={aoCancelar}
      largura="480px"
      rodape={
        <div className="flex flex-wrap items-center justify-end gap-3">
          <button type="button" className="btn btn-secundario" onClick={aoCancelar} disabled={ativando}>
            {podeAtivar ? "Não ativar" : "Fechar"}
          </button>
          {podeAtivar && (
            <button id="busca-ativar-inativo" type="button" className="btn btn-primario" onClick={aoAtivar}
                    disabled={ativando}>
              {ativando ? "Ativando…" : um ? "Ativar e usar" : "Ativar todos e usar"}
            </button>
          )}
        </div>
      }
    >
      <div id="busca-pergunta-inativo" className="space-y-3 text-[14px]">
        <p>
          {um ? <><strong>{nomes[0]}</strong> está inativo.</> : "Estes produtos estão inativos:"}
          {" "}
          {podeAtivar ? (um ? "Deseja ativar?" : "Deseja ativar todos?")
            : "Peça a quem cuida do cadastro de produtos para reativar."}
        </p>
        {!um && (
          <ul className="list-disc pl-5">
            {nomes.map((n) => <li key={n}>{n}</li>)}
          </ul>
        )}
        {erro && <Aviso tipo="erro">{erro}</Aviso>}
      </div>
    </Modal>
  );
}
