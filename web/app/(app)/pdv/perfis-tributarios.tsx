"use client";

import { useCallback, useEffect, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import { Aviso, Carregando, Etiqueta, Vazio } from "@/components/ui";
import {
  listarPerfisTributarios, montarPerfisTributarios, quandoPdv, renomearPerfilTributario,
  type PerfilTributario, type ResumoPerfis,
} from "@/lib/pdv-espelho";

/**
 * Perfis tributários (migração 226, 15/12/2026, pedido do dono: "cria o perfil tributário puxado do PDV").
 * Cada combinação de impostos da tabela de preço do PDV (CFOP, CSOSN, CST, ICMS, PIS/COFINS, serviço, reforma) é um
 * perfil, e o produto aponta para o seu. "Montar" lê o espelho já puxado (Preço e impostos) — nada é chamado no PDV.
 */
const CODIGOS: { k: keyof PerfilTributario; r: string }[] = [
  { k: "cfop", r: "CFOP" }, { k: "csosn", r: "CSOSN" }, { k: "cst", r: "CST" }, { k: "icms", r: "ICMS" },
  { k: "pis_cofins", r: "PIS/COFINS" }, { k: "servico", r: "Serviço" },
];

export default function PerfisTributarios({ podeMontar }: { podeMontar: boolean }) {
  const aviso = useAviso();
  const [lista, setLista] = useState<PerfilTributario[] | null>(null);
  const [resumo, setResumo] = useState<ResumoPerfis | null>(null);
  const [erro, setErro] = useState("");
  const [montando, setMontando] = useState(false);
  const [editando, setEditando] = useState<{ id: number; nome: string } | null>(null);

  const carregar = useCallback(async () => {
    try {
      const r = await listarPerfisTributarios();
      setLista(r.itens);
      setResumo(r.resumo);
      setErro("");
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Falha ao carregar");
    }
  }, []);
  useEffect(() => { void carregar(); }, [carregar]);

  async function montar() {
    setMontando(true);
    try {
      const r = await montarPerfisTributarios();
      aviso.sucesso(r.message);
      await carregar();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível montar os perfis");
    } finally {
      setMontando(false);
    }
  }

  async function gravarNome() {
    if (!editando) return;
    try {
      await renomearPerfilTributario(editando.id, editando.nome);
      setEditando(null);
      await carregar();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível gravar o nome");
    }
  }

  return (
    <div className="flex flex-col gap-4" id="perfis-tributarios">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <p className="max-w-2xl text-[14px] text-suave">
          Cada combinação de impostos que o PDV usa vira um grupo tributário (com o nome do grupo de lá), e o
          produto aponta para o seu — é o que a nota precisa. ⚠️ A API do PDV não grava o grupo: produto criado pelo
          Botané nasce lá com os impostos certos e o grupo &quot;Nenhum&quot; — ligue o grupo no PDV.{" "}
          {resumo && resumo.perfis > 0 ? (
            <>{resumo.perfis} {resumo.perfis === 1 ? "grupo" : "grupos"}, {resumo.com_perfil} produtos com grupo
              {resumo.sem_perfil > 0 && <>, {resumo.sem_perfil} com código do PDV ainda sem grupo</>}.
              {" "}Montado em {quandoPdv(resumo.puxado_em)}.</>
          ) : "Ainda não foi montado."}
          {" "}Vem da tabela de Preço e impostos puxada em {quandoPdv(resumo?.tabela_puxada_em ?? null)}.
        </p>
        {podeMontar && (
          <button type="button" className="btn btn-primario" id="perfis-montar" disabled={montando}
                  onClick={() => void montar()}>
            {montando ? "Montando…" : "Montar do PDV"}
          </button>
        )}
      </div>
      {erro && <Aviso tipo="erro">{erro}</Aviso>}
      {!lista ? <Carregando /> : !lista.length ? (
        <Vazio>Puxe Preço e impostos e use Montar do PDV.</Vazio>
      ) : (
        <div className="overflow-x-auto">
          <table className="tabela" id="perfis-lista">
            <thead>
              <tr>
                <th>Grupo</th>
                {CODIGOS.map((c) => <th key={c.k}>{c.r}</th>)}
                <th>Reforma (IBS/CBS)</th>
                <th className="num">Produtos</th>
              </tr>
            </thead>
            <tbody>
              {lista.map((p) => (
                <tr key={p.id} data-perfil={p.id}>
                  <td className="min-w-[14rem]">
                    {editando?.id === p.id ? (
                      <span className="flex gap-1">
                        <input className="campo" value={editando.nome} autoFocus maxLength={120}
                               onChange={(e) => setEditando({ id: p.id, nome: e.target.value })}
                               onKeyDown={(e) => { if (e.key === "Enter") void gravarNome(); if (e.key === "Escape") setEditando(null); }} />
                        <button type="button" className="btn btn-primario btn-pequeno" onClick={() => void gravarNome()}>Gravar</button>
                      </span>
                    ) : (
                      <span className="flex items-center gap-2">
                        <span className="font-semibold">{p.nome}</span>
                        {podeMontar && (
                          <button type="button" className="btn btn-terciario btn-pequeno"
                                  onClick={() => setEditando({ id: p.id, nome: p.nome })}>Renomear</button>
                        )}
                        {!p.ativo && <Etiqueta>Inativo</Etiqueta>}
                      </span>
                    )}
                  </td>
                  {CODIGOS.map((c) => (
                    <td key={c.k} className="mono" title={p.descricoes?.[c.k as string] ?? undefined}>
                      {(p[c.k] as string | null) ?? "—"}
                      {p.descricoes?.[c.k as string] && (
                        <span className="block max-w-[16ch] truncate font-sans text-[12px] text-suave">
                          {p.descricoes[c.k as string]}
                        </span>
                      )}
                    </td>
                  ))}
                  <td className="max-w-[20ch] truncate text-[12.5px]" title={p.reforma ? JSON.stringify(p.reforma) : undefined}>
                    {p.reforma ? Object.entries(p.reforma).filter(([, v]) => v !== "" && v != null)
                      .map(([k, v]) => `${k} ${String(v)}`).join(" · ") : "—"}
                  </td>
                  <td className="num">
                    {p.produtos}
                    {p.produtos !== p.produtos_ativos && <span className="text-suave"> ({p.produtos_ativos} ativos)</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
