"use client";

import { useCallback, useEffect, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import { Aviso, Carregando, Etiqueta, Vazio } from "@/components/ui";
import {
  listarCategoriasPdv, puxarCategoriasPdv, type CategoriaPdv, type ResumoCategoriasPdv,
} from "@/lib/cadastros";
import { useSessao } from "@/lib/sessao";

/**
 * Categorias do PDV (migração 224, 15/12/2026, pedido do dono): o GRUPO do cardápio do PDV Legal, espelhado.
 *
 * 🔑 Não se cria nem se edita aqui: quem manda é o PDV. "Puxar do PDV" traz os grupos (nome, ativo), deixa inativo o
 * que sumiu de lá e vincula cada produto pelo código do PDV. No produto, o campo "Categoria do PDV" pode ser trocado
 * à mão — vale até a próxima puxada, que segue o PDV.
 */
export default function CategoriasPdv() {
  const aviso = useAviso();
  const { pode } = useSessao();
  const podePuxar = pode("cadastros.categorias") || pode("integracao.pdv");
  const [lista, setLista] = useState<CategoriaPdv[] | null>(null);
  const [resumo, setResumo] = useState<ResumoCategoriasPdv | null>(null);
  const [busca, setBusca] = useState("");
  const [erro, setErro] = useState("");
  const [puxando, setPuxando] = useState(false);

  const carregar = useCallback(async () => {
    try {
      const r = await listarCategoriasPdv(busca);
      setLista(r.itens);
      setResumo(r.resumo);
      setErro("");
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Falha ao carregar");
    }
  }, [busca]);
  useEffect(() => { void carregar(); }, [carregar]);

  async function puxar() {
    setPuxando(true);
    try {
      const r = await puxarCategoriasPdv();
      aviso.sucesso(r.message);
      await carregar();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível falar com o PDV");
    } finally {
      setPuxando(false);
    }
  }

  return (
    <div className="flex flex-col gap-4" id="categorias-pdv">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <p className="max-w-2xl text-[14px] text-suave">
          {resumo && resumo.categorias > 0 ? (
            <>
              {resumo.categorias} {resumo.categorias === 1 ? "categoria" : "categorias"} do PDV
              {resumo.puxada_em && <>, puxadas em {new Date(resumo.puxada_em).toLocaleString("pt-BR",
                { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" })}</>}.
              {" "}{resumo.com_categoria} {resumo.com_categoria === 1 ? "produto vinculado" : "produtos vinculados"}
              {resumo.sem_categoria > 0 && <>; {resumo.sem_categoria} com código do PDV ainda sem categoria</>}.
            </>
          ) : "Ainda não foram puxadas do PDV."}
        </p>
        {podePuxar && (
          <button type="button" className="btn btn-primario" id="categorias-pdv-puxar" disabled={puxando}
                  onClick={() => void puxar()}>
            {puxando ? "Puxando…" : "Puxar do PDV"}
          </button>
        )}
      </div>
      <label className="flex max-w-sm flex-col gap-1">
        <span className="rotulo-campo">Buscar</span>
        <input className="campo" value={busca} onChange={(e) => setBusca(e.target.value)} placeholder="Nome ou código" />
      </label>
      {erro && <Aviso tipo="erro">{erro}</Aviso>}
      {!lista ? <Carregando /> : !lista.length ? (
        <Vazio>{busca ? "Nenhuma categoria do PDV com esse nome." : "Use Puxar do PDV para trazer os grupos do cardápio do caixa."}</Vazio>
      ) : (
        <div className="overflow-x-auto">
          <table className="tabela" id="categorias-pdv-lista">
            <thead>
              <tr><th>Categoria do PDV</th><th className="num">Código no PDV</th><th className="num">Produtos</th><th>Situação</th></tr>
            </thead>
            <tbody>
              {lista.map((c) => (
                <tr key={c.id} data-categoria-pdv={c.id}>
                  <td className="font-semibold">{c.nome}</td>
                  <td className="num">{c.codigo}</td>
                  <td className="num">
                    {c.produtos}
                    {c.produtos !== c.produtos_ativos && <span className="text-suave"> ({c.produtos_ativos} ativos)</span>}
                  </td>
                  <td>{c.ativo ? <Etiqueta cor="erva">Ativa no PDV</Etiqueta>
                    : <Etiqueta>Inativa ou removida no PDV</Etiqueta>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
