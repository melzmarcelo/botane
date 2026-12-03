"use client";

import { useEffect, useMemo, useState } from "react";

import ExplicaTela from "@/components/explica-tela";
import Icone from "@/components/icone";
import { Aviso, Carregando } from "@/components/ui";
import { gravarLiberacao, obterLiberacao, type SituacaoLiberacao } from "@/lib/licenca";
import { MENU, chavesSemTela } from "@/lib/menu";
import { plural } from "@/lib/numeros";
import { useSessao } from "@/lib/sessao";

/**
 * Liberação de telas (migração 180) — o menu INTEIRO, para o programador ligar e desligar.
 *
 * 🔑 Pedido do dono (03/12/2026): "caso outro cliente compre o sistema, podemos vendê-lo por
 * partes e o usuário principal escolhe o que estará disponível". A tela desligada some do menu e
 * da busca; a chave que fica sem NENHUMA tela ligada sai das permissões de todo mundo (o servidor
 * recusa a rota). As permissões dos papéis continuam valendo sobre o que sobrou.
 * ⚠️ Mostra TODAS as telas, inclusive as que dependem de módulo da loja (Portal de Clientes,
 * envio ao PDV, várias lojas): liberar é decidir o que a casa comprou, não o que ela ligou hoje.
 */

const GRUPOS = MENU.map((g) => ({ ...g, itens: g.itens.filter((i) => !i.soProgramador) }))
  .filter((g) => g.itens.length);

export default function PaginaLiberacao() {
  const { eu, recarregar } = useSessao();
  const [situacao, setSituacao] = useState<SituacaoLiberacao | null>(null);
  const [desligadas, setDesligadas] = useState<Set<string>>(new Set());
  const [erro, setErro] = useState("");
  const [ok, setOk] = useState("");
  const [salvando, setSalvando] = useState(false);

  useEffect(() => {
    if (!eu?.programador) return;
    obterLiberacao()
      .then((s) => { setSituacao(s); setDesligadas(new Set(s.telas_desligadas)); })
      .catch((x) => setErro(x instanceof Error ? x.message : "Não foi possível carregar"));
  }, [eu?.programador]);

  const semTela = useMemo(
    () => chavesSemTela(desligadas, (situacao?.permissoes ?? []).map((p) => p.chave)),
    [desligadas, situacao]);
  const descricao = useMemo(() => new Map((situacao?.permissoes ?? []).map((p) => [p.chave, p.descricao])),
                            [situacao]);
  const mudou = situacao && (
    [...desligadas].sort().join("|") !== [...situacao.telas_desligadas].sort().join("|"));

  if (!eu) return <Carregando />;
  if (!eu.programador) {
    return <Aviso tipo="erro">Só o programador do sistema libera as telas.</Aviso>;
  }

  const alternar = (hrefs: string[], ligar: boolean) => {
    setOk("");
    setDesligadas((atual) => {
      const novo = new Set(atual);
      for (const h of hrefs) {
        if (ligar) novo.delete(h);
        else novo.add(h);
      }
      return novo;
    });
  };

  async function salvar() {
    setSalvando(true);
    setErro("");
    try {
      const r = await gravarLiberacao([...desligadas], semTela);
      setSituacao((s) => (s ? { ...s, telas_desligadas: r.telas_desligadas, chaves_desligadas: r.chaves_desligadas } : s));
      setOk(r.message);
      // O menu desta própria sessão passa a obedecer na hora.
      await recarregar();
    } catch (x) {
      setErro(x instanceof Error ? x.message : "Não foi possível salvar");
    } finally {
      setSalvando(false);
    }
  }

  const total = GRUPOS.reduce((n, g) => n + g.itens.length, 0);
  const nDesligadas = GRUPOS.reduce((n, g) => n + g.itens.filter((i) => desligadas.has(i.href)).length, 0);

  return (
    <div className="flex flex-col gap-6 pb-16">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="rotulo">Administração</p>
          <h1 className="mt-1 text-[26px] font-bold tracking-tight sm:text-[30px]">Liberação de telas</h1>
          <ExplicaTela>
            O que esta instalação tem. Tela desligada some do menu de todos, e a permissão que fica sem
            nenhuma tela ligada deixa de valer — o sistema recusa, mesmo para quem tem o papel. As permissões
            de cada papel continuam valendo sobre o que está ligado.
          </ExplicaTela>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" className="btn" id="liberacao-tudo" onClick={() => setDesligadas(new Set())}>
            Ligar tudo
          </button>
          <button type="button" className="btn btn-primario" id="liberacao-salvar"
                  disabled={!situacao || salvando || !mudou} onClick={() => void salvar()}>
            {salvando ? "Salvando…" : "Salvar"}
          </button>
        </div>
      </header>

      {erro && <Aviso tipo="erro">{erro}</Aviso>}
      {ok && <Aviso tipo="ok">{ok}</Aviso>}
      {!situacao && !erro && <Carregando />}

      {situacao && (
        <>
          <p className="text-[14px]" id="liberacao-resumo">
            <b>{total - nDesligadas}</b> de {total} telas ligadas
            {semTela.length > 0 && <> · {plural(semTela.length, "permissão deixa", "permissões deixam")} de valer</>}
          </p>

          <div className="grid gap-4 lg:grid-cols-2">
            {GRUPOS.map((g) => {
              const ligadas = g.itens.filter((i) => !desligadas.has(i.href)).length;
              const todas = ligadas === g.itens.length;
              const nenhuma = ligadas === 0;
              return (
                <section key={g.grupo} className="cartao p-4" data-grupo-liberacao={g.grupo}>
                  <label className="flex cursor-pointer items-center gap-3 border-b border-linha pb-3">
                    <input type="checkbox" className="h-4 w-4" checked={todas}
                           ref={(el) => { if (el) el.indeterminate = !todas && !nenhuma; }}
                           onChange={(e) => alternar(g.itens.map((i) => i.href), e.target.checked)} />
                    <Icone nome={g.icone} />
                    <span className="font-semibold">{g.grupo}</span>
                    <span className="ml-auto text-[12.5px] text-suave">{ligadas}/{g.itens.length}</span>
                  </label>
                  <ul className="mt-2 grid gap-1">
                    {g.itens.map((i) => {
                      const ligada = !desligadas.has(i.href);
                      return (
                        <li key={i.href}>
                          <label className="flex cursor-pointer items-start gap-3 rounded px-1 py-1.5 hover:bg-erva-claro/40"
                                 data-tela-liberacao={i.href}>
                            <input type="checkbox" className="mt-0.5 h-4 w-4" checked={ligada}
                                   onChange={(e) => alternar([i.href], e.target.checked)} />
                            <span className="min-w-0">
                              <span className={ligada ? "" : "text-suave line-through"}>
                                {i.subgrupo ? `${i.subgrupo} › ` : ""}{i.nome}
                              </span>
                              <span className="block truncate text-[11.5px] text-suave mono">{i.href}</span>
                            </span>
                          </label>
                        </li>
                      );
                    })}
                  </ul>
                </section>
              );
            })}
          </div>

          {semTela.length > 0 && (
            <section className="cartao p-4" id="liberacao-chaves">
              <h2 className="font-semibold">Permissões que deixam de valer</h2>
              <p className="mt-1 text-[13px] text-suave">
                Nenhuma tela ligada usa estas permissões: saem de todos os papéis enquanto as telas estiverem
                desligadas (o papel não perde nada — religando, volta como estava).
              </p>
              <ul className="mt-3 grid gap-1 sm:grid-cols-2">
                {semTela.map((c) => (
                  <li key={c} className="text-[13px]">
                    <span className="mono">{c}</span>
                    {descricao.get(c) && <span className="text-suave"> — {descricao.get(c)}</span>}
                  </li>
                ))}
              </ul>
            </section>
          )}
        </>
      )}
    </div>
  );
}
