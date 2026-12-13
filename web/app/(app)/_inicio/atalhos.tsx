"use client";

import Link from "next/link";
import { useMemo, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import Icone from "@/components/icone";
import { Modal } from "@/components/ui";
import { contextoDaTela, gravarAtalhos, MAX_ATALHOS, nomeCompletoDaTela, type Tela, useAtalhos } from "@/lib/atalhos-inicio";

/**
 * 🔑 **O quadro "Atalhos" do Início = as telas favoritas de quem está usando** (pedido do dono,
 * 05/12/2026). "Personalizar" abre todas as telas que a pessoa pode abrir, agrupadas como no menu,
 * e ela marca até 10, na ordem que quiser. A estrela da barra do topo faz o mesmo tela a tela.
 * ⚠️ O quadro aparece mesmo vazio: sem ele não haveria onde clicar em "Personalizar".
 */
export function Atalhos() {
  const { telas, escolhidos, disponiveis } = useAtalhos();
  const [aberta, setAberta] = useState(false);
  return (
    <section className="cartao p-5" id="inicio-atalhos">
      <div className="mb-3.5 flex items-center justify-between gap-3">
        <h2 className="text-[16px] font-bold">Atalhos</h2>
        <button type="button" id="inicio-atalhos-personalizar" className="link-acao text-[13.5px]"
                onClick={() => setAberta(true)}>
          Personalizar
        </button>
      </div>
      {telas.length ? (
        <div className="grid grid-cols-2 gap-2.5">
          {telas.map((t) => (
            <Link key={t.href} href={t.href} data-atalho={t.href}
                  className="btn btn-secundario min-h-[52px] justify-start text-left leading-tight">
              <span className="shrink-0 text-erva"><Icone nome={t.icone} tamanho={18} /></span>
              {/* 🔑 13/12/2026: o nome completo ("Vales › Emissão"); "Emissão" sozinho não dizia de quê. */}
              {/* ⚠️ O grupo numa linha pequena em cima: "Compras › Notas de entrada" numa linha só
                  quebrava no meio do "›" no quadro de duas colunas. */}
              <span className="flex min-w-0 flex-col">
                {contextoDaTela(t) && (
                  <span className="text-[12px] font-normal text-suave">{contextoDaTela(t)} ›</span>
                )}
                <span>{t.nome}</span>
              </span>
            </Link>
          ))}
        </div>
      ) : (
        <p className="text-[14px] text-suave">
          Nenhum atalho ainda. Use “Personalizar” ou a estrela ☆ no topo de qualquer tela.
        </p>
      )}
      {aberta && (
        <JanelaDeAtalhos
          // ⚠️ Começa do que se VÊ: tela salva que a pessoa não pode mais abrir sai ao gravar.
          inicial={escolhidos.filter((h) => disponiveis.some((t) => t.href === h))}
          disponiveis={disponiveis}
          aoFechar={() => setAberta(false)}
        />
      )}
    </section>
  );
}

function JanelaDeAtalhos({ inicial, disponiveis, aoFechar }: {
  inicial: string[];
  disponiveis: Tela[];
  aoFechar: () => void;
}) {
  const aviso = useAviso();
  const [marcadas, setMarcadas] = useState<string[]>(inicial);
  const [termo, setTermo] = useState("");
  const [salvando, setSalvando] = useState(false);
  const porHref = useMemo(() => new Map(disponiveis.map((t) => [t.href, t])), [disponiveis]);
  const cheio = marcadas.length >= MAX_ATALHOS;

  const grupos = useMemo(() => {
    const t = termo.trim().toLocaleLowerCase("pt-BR").normalize("NFD").replace(/\p{M}/gu, "");
    const casa = (s: string) => s.toLocaleLowerCase("pt-BR").normalize("NFD").replace(/\p{M}/gu, "").includes(t);
    const m = new Map<string, Tela[]>();
    for (const tela of disponiveis) {
      if (t && !casa(tela.nome) && !casa(tela.grupo) && !casa(tela.subgrupo ?? "")) continue;
      m.set(tela.grupo, [...(m.get(tela.grupo) ?? []), tela]);
    }
    return [...m.entries()];
  }, [disponiveis, termo]);

  const alternar = (href: string) => setMarcadas((l) => (l.includes(href)
    ? l.filter((h) => h !== href) : l.length >= MAX_ATALHOS ? l : [...l, href]));
  const mover = (i: number, passo: number) => setMarcadas((l) => {
    const n = [...l];
    [n[i], n[i + passo]] = [n[i + passo], n[i]];
    return n;
  });

  async function salvar() {
    setSalvando(true);
    try {
      await gravarAtalhos(marcadas);
      aviso.sucesso("Atalhos salvos.");
      aoFechar();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Falha ao salvar os atalhos");
    } finally {
      setSalvando(false);
    }
  }

  return (
    <Modal
      titulo="Personalizar atalhos"
      descricao={`Escolha até ${MAX_ATALHOS} telas para o quadro de atalhos do Início. Vale só para você.`}
      aoFechar={aoFechar}
      largura="860px"
      rodape={(
        <div className="flex flex-wrap items-center justify-between gap-3">
          <span id="atalhos-contagem" className={`text-[13.5px] ${cheio ? "font-semibold text-alerta" : "text-suave"}`}>
            {marcadas.length} de {MAX_ATALHOS} escolhidas{cheio ? " — tire uma para escolher outra" : ""}
          </span>
          <div className="flex gap-2">
            <button type="button" className="btn btn-terciario" onClick={aoFechar}>Cancelar</button>
            <button type="button" id="atalhos-salvar" className="btn btn-primario" disabled={salvando}
                    onClick={() => void salvar()}>
              {salvando ? "Salvando…" : "Salvar atalhos"}
            </button>
          </div>
        </div>
      )}
    >
      <div className="grid gap-5 md:grid-cols-[minmax(0,1fr)_280px]">
        <div className="min-w-0">
          <input type="search" id="atalhos-busca" className="campo mb-3 w-full" placeholder="Buscar tela…"
                 value={termo} onChange={(e) => setTermo(e.target.value)} />
          {!grupos.length && <p className="text-[14px] text-suave">Nenhuma tela com “{termo}”.</p>}
          <div className="flex flex-col gap-4">
            {grupos.map(([grupo, telas]) => (
              <fieldset key={grupo} className="min-w-0">
                <legend className="rotulo mb-1.5">{grupo}</legend>
                <div className="grid gap-1 sm:grid-cols-2">
                  {telas.map((t) => {
                    const marcada = marcadas.includes(t.href);
                    return (
                      <label key={t.href}
                             className={`flex cursor-pointer items-center gap-2.5 rounded-lg px-2.5 py-2 text-[14px] hover:bg-superficie2 ${
                               !marcada && cheio ? "cursor-not-allowed opacity-50" : ""}`}>
                        <input type="checkbox" data-atalho-opcao={t.href} checked={marcada}
                               disabled={!marcada && cheio} onChange={() => alternar(t.href)} />
                        <span className="shrink-0 text-erva"><Icone nome={t.icone} tamanho={16} /></span>
                        <span className="min-w-0 truncate">
                          {t.subgrupo ? <span className="text-suave">{t.subgrupo} › </span> : null}{t.nome}
                        </span>
                      </label>
                    );
                  })}
                </div>
              </fieldset>
            ))}
          </div>
        </div>

        <div className="min-w-0 md:border-l md:border-linha md:pl-5">
          <p className="rotulo mb-2">Ordem no Início</p>
          {!marcadas.length && <p className="text-[13.5px] text-suave">Nenhuma escolhida.</p>}
          <ol id="atalhos-ordem" className="flex flex-col gap-1.5">
            {marcadas.map((h, i) => {
              const t = porHref.get(h);
              if (!t) return null;
              return (
                <li key={h} data-atalho-escolhido={h}
                    className="flex items-center gap-2 rounded-lg border border-linha px-2.5 py-1.5 text-[13.5px]">
                  <span className="shrink-0 text-erva"><Icone nome={t.icone} tamanho={15} /></span>
                  <span className="min-w-0 flex-1 truncate">{nomeCompletoDaTela(t)}</span>
                  <button type="button" className="px-1 text-suave hover:text-tinta disabled:opacity-30"
                          aria-label={`Subir ${t.nome}`} disabled={i === 0} onClick={() => mover(i, -1)}>↑</button>
                  <button type="button" className="px-1 text-suave hover:text-tinta disabled:opacity-30"
                          aria-label={`Descer ${t.nome}`} disabled={i === marcadas.length - 1} onClick={() => mover(i, 1)}>↓</button>
                  <button type="button" className="px-1 text-suave hover:text-erro" aria-label={`Tirar ${t.nome}`}
                          onClick={() => alternar(h)}>×</button>
                </li>
              );
            })}
          </ol>
        </div>
      </div>
    </Modal>
  );
}
