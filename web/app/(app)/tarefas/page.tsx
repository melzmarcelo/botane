"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import Icone from "@/components/icone";
import { Aviso, Carregando, Etiqueta } from "@/components/ui";
import { plural } from "@/lib/numeros";
import { useSessao } from "@/lib/sessao";
import { desfazerEnvio, type Resumo, resumoDasTarefas, type Tarefa, tarefasDe } from "@/lib/tarefas";

/**
 * As tarefas da equipe: um botão grande por tarefa DESTA pessoa, com o que há para fazer, e o
 * que ela já fez hoje. É onde a tela simples abre (172).
 */
function situacao(t: Tarefa, r: Resumo): string {
  switch (t.id) {
    case "produzir": return r.produzir ? `${r.produzir} na agenda de hoje` : "Registrar o que foi feito";
    case "transferir": return "Mudar produtos de lugar";
    case "receber": return r.receber ? `${plural(r.receber, "remessa chegando", "remessas chegando")}` : "Nada chegando agora";
    case "pedir": return r.pedir ? `${plural(r.pedir, "pedido em aberto", "pedidos em aberto")}` : "Avisar o que está faltando";
    case "contar":
      return !r.contar?.abertas ? "Nenhuma contagem aberta"
        : r.contar.faltam ? `Faltam ${plural(r.contar.faltam, "produto", "produtos")}` : "Tudo contado";
    case "perda": return "Quebrou, venceu ou estragou";
    case "nota": return "Avisar que uma nota chegou";
  }
}

export default function PaginaTarefas() {
  const { eu, pode } = useSessao();
  const aviso = useAviso();
  const [r, setR] = useState<Resumo | null>(null);
  const [erro, setErro] = useState("");
  const [desfazendo, setDesfazendo] = useState<number | null>(null);
  const [motivoDe, setMotivoDe] = useState<number | null>(null);
  const [motivo, setMotivo] = useState("");

  const carregar = useCallback(async () => {
    try {
      setR(await resumoDasTarefas());
      setErro("");
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Falha ao carregar");
    }
  }, []);
  useEffect(() => {
    void carregar();
    // ⚠️ De minuto em minuto: o prazo do "Desfazer" vence com a tela aberta.
    const t = setInterval(() => void carregar(), 60_000);
    return () => clearInterval(t);
  }, [carregar]);

  async function desfazer(id: number, motivo?: string) {
    setDesfazendo(id);
    try {
      aviso.sucesso((await desfazerEnvio(id, motivo)).message);
      setMotivoDe(null);
      setMotivo("");
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível desfazer");
    } finally {
      setDesfazendo(null);
      await carregar();
    }
  }

  // ⚠️ Receber só aparece quando faz sentido: com uma loja só e nada chegando, é um botão vazio.
  const minhas = tarefasDe(pode)
    .filter((t) => t.id !== "receber" || !!r?.receber || (eu?.unidades.length ?? 0) > 1);

  return (
    <div className="mx-auto flex w-full max-w-[640px] flex-col gap-6">
      <h1 className="text-[26px] font-extrabold leading-tight tracking-[-0.02em]">
        O que você vai fazer{eu?.nome ? `, ${eu.nome.split(" ")[0]}` : ""}?
      </h1>
      {erro && <Aviso tipo="erro">{erro}</Aviso>}
      {!r ? (erro ? null : <Carregando />) : !minhas.length ? (
        <Aviso tipo="info">Seu acesso ainda não tem nenhuma tarefa. Fale com o gestor.</Aviso>
      ) : (
        <nav className="grid grid-cols-2 gap-3" id="tarefas-lista" aria-label="Suas tarefas">
          {minhas.map((t) => (
            <Link key={t.id} data-tarefa={t.id}
                  href={t.id === "contar" && r.contar?.unica ? `${t.href}/${r.contar.unica}` : t.href}
                  className="cartao flex min-h-[132px] flex-col gap-3 p-4 text-tinta no-underline hover:border-erva">
              <span className="flex h-12 w-12 items-center justify-center rounded-xl bg-erva-claro text-erva">
                <Icone nome={t.icone} tamanho={26} />
              </span>
              <span>
                <span className="block text-[17px] font-bold leading-tight">{t.nome}</span>
                <span className="mt-0.5 block text-[13px] leading-snug text-suave">{situacao(t, r)}</span>
              </span>
            </Link>
          ))}
        </nav>
      )}

      {!!r?.feitos.length && (
        <section className="cartao p-4" id="tarefas-feitos">
          <h2 className="text-[16px] font-bold">O que eu fiz hoje</h2>
          <ul className="mt-2 divide-y divide-linha">
            {r.feitos.map((f) => (
              <li key={f.id} data-feito={f.id} className="flex items-center gap-3 py-3">
                <span className="mono shrink-0 text-[13px] text-suave">
                  {new Date(f.criado_em).toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" })}
                </span>
                <span className={`min-w-0 flex-1 text-[15px] ${f.desfeito_em ? "text-suave line-through" : ""}`}>
                  {f.resumo}
                </span>
                {f.desfeito_em ? <Etiqueta>desfeito</Etiqueta> : f.pode_desfazer ? (
                  <button type="button" className="btn btn-secundario" data-desfazer={f.id}
                          aria-busy={desfazendo === f.id} disabled={desfazendo !== null}
                          onClick={() => void desfazer(f.id)}>
                    Desfazer
                  </button>
                ) : null}
              </li>
            ))}
          </ul>
          <p className="mt-2 text-[13px] text-suave">
            Dá para desfazer produções, transferências e perdas por até {r.minutos_para_desfazer} minutos, se
            nada foi usado. Depois disso, fale com o gestor.
          </p>
        </section>
      )}

      {/* 🔑 Lote 4 (17/12/2026): o gestor desfaz o engano de quem lançou, com motivo — sem esperar a
          pessoa nem estornar movimento a movimento. */}
      {!!r?.feitos_da_equipe?.length && (
        <section className="cartao p-4" id="tarefas-feitos-equipe">
          <h2 className="text-[16px] font-bold">O que a equipe lançou hoje</h2>
          <ul className="mt-2 divide-y divide-linha">
            {r.feitos_da_equipe.map((f) => (
              <li key={f.id} data-feito-equipe={f.id} className="flex flex-col gap-2 py-3">
                <span className="flex items-center gap-3">
                  <span className="mono shrink-0 text-[13px] text-suave">
                    {new Date(f.criado_em).toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" })}
                  </span>
                  <span className={`min-w-0 flex-1 text-[15px] ${f.desfeito_em ? "text-suave line-through" : ""}`}>
                    {f.resumo} <span className="text-[13px] text-suave">· {f.quem ?? "—"}</span>
                  </span>
                  {f.desfeito_em ? <Etiqueta>desfeito</Etiqueta> : f.pode_desfazer && motivoDe !== f.id ? (
                    <button type="button" className="btn btn-secundario" data-desfazer-equipe={f.id}
                            disabled={desfazendo !== null} onClick={() => { setMotivoDe(f.id); setMotivo(""); }}>
                      Desfazer
                    </button>
                  ) : null}
                </span>
                {motivoDe === f.id && (
                  <span className="flex flex-wrap gap-2">
                    <input className="campo min-w-0 flex-1" autoFocus maxLength={200} value={motivo}
                           placeholder="Motivo (fica no estorno)" aria-label="Motivo"
                           onChange={(e) => setMotivo(e.target.value)} />
                    <button type="button" className="btn btn-primario" aria-busy={desfazendo === f.id}
                            disabled={desfazendo !== null || motivo.trim().length < 3}
                            onClick={() => void desfazer(f.id, motivo.trim())}>Desfazer</button>
                    <button type="button" className="btn btn-terciario" onClick={() => setMotivoDe(null)}>Voltar</button>
                  </span>
                )}
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
