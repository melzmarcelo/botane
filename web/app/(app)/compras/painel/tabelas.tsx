"use client";

import Link from "next/link";
import { Fragment, useEffect, useState } from "react";

import LinkProduto from "@/components/link-produto";
import {
  pedirComprasDoProduto,
  type Agrupar, type CompraDoProduto, type LinhaGrupo, type LinhaProduto,
} from "@/lib/compras-painel";
import { inteiro, pct, plural, qtd, reais } from "@/lib/numeros";

import { dataBr } from "../tipos";

/** A variação com sinal e cor: subir é o ruim (vermelho), cair é o bom (verde). */
export function Var({ v }: { v: number | null }) {
  if (v === null) return <span className="text-suave">—</span>;
  const cor = v > 0 ? "text-erro" : v < 0 ? "text-erva" : "text-suave";
  return <span className={`mono font-semibold ${cor}`}>{v > 0 ? "+" : ""}{pct(v)}</span>;
}

function Impacto({ v }: { v: number }) {
  if (!v) return <span className="mono text-suave">—</span>;
  return <span className={`mono ${v > 0 ? "text-erro" : "text-erva"}`}>{v > 0 ? "+" : "−"}{reais(Math.abs(v))}</span>;
}

/** A série de compras de um produto, aberta sob a linha. */
function Compras({ id, inicio, fim, fornecedor }: { id: number; inicio: string; fim: string; fornecedor?: string }) {
  const [lista, setLista] = useState<CompraDoProduto[] | null>(null);
  const [erro, setErro] = useState("");
  useEffect(() => {
    let vivo = true;
    pedirComprasDoProduto(id, { inicio, fim, fornecedor })
      .then((l) => vivo && setLista(l))
      .catch((e) => vivo && setErro(e instanceof Error ? e.message : "Falha ao carregar as compras"));
    return () => { vivo = false; };
  }, [id, inicio, fim, fornecedor]);
  if (erro) return <p className="py-2 text-[13px] text-erro">{erro}</p>;
  if (!lista) return <p className="py-2 text-[13px] text-suave">Carregando as compras…</p>;
  return (
    <table className="my-2 w-full text-[13px]" data-compras-do-produto={id}>
      <thead className="text-left text-suave">
        <tr><th className="py-1 font-semibold">Data</th><th className="font-semibold">Nota</th>
          <th className="font-semibold">Fornecedor</th><th className="text-right font-semibold">Quantidade</th>
          <th className="text-right font-semibold">Preço</th><th className="text-right font-semibold">Sobre a anterior</th></tr>
      </thead>
      <tbody>
        {lista.map((c) => (
          <tr key={`${c.id_nota}-${c.data}-${c.preco}`} className={c.antes_do_periodo ? "text-suave" : ""}>
            <td className="py-1">{dataBr(c.data)}{c.antes_do_periodo && " · antes do período"}</td>
            <td><Link className="link-registro" href={`/compras/${c.id_nota}`}>NF {c.numero ?? c.id_nota}</Link></td>
            <td>{c.fornecedor}</td>
            <td className="mono text-right">{qtd(c.quantidade)}</td>
            <td className="mono text-right">{reais(c.preco)}</td>
            <td className="text-right"><Var v={c.variacao_pct} /></td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

const CAB = "py-2 text-[12.5px] font-semibold text-suave";

export function TabelaProdutos({ linhas, inicio, fim, fornecedor }: {
  linhas: LinhaProduto[]; inicio: string; fim: string; fornecedor?: string;
}) {
  const [aberto, setAberto] = useState<number | null>(null);
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[56rem] text-[14px]" id="painel-compras-tabela">
        <thead className="border-b border-linha text-left">
          <tr>
            <th className={CAB}>Produto</th>
            <th className={`${CAB} pl-4 text-right`}>Antes</th>
            <th className={`${CAB} pl-4 text-right`}>Último</th>
            <th className={`${CAB} pl-4 text-right`}>Variação</th>
            <th className={`${CAB} pl-4 text-right`}>Menor · maior</th>
            <th className={`${CAB} pl-4 text-right`}>Comprado</th>
            <th className={`${CAB} pl-4 text-right`} title="(último − antes) × quantidade comprada no período">Impacto</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-[var(--borda)]">
          {linhas.map((l) => (
            <Fragment key={l.id_produto}>
              <tr data-linha-painel={l.id_produto} className="cursor-pointer align-top hover:bg-superficie2"
                  onClick={() => setAberto(aberto === l.id_produto ? null : l.id_produto)}>
                <td className="py-2.5 pr-3">
                  <LinkProduto id={l.id_produto} className="font-semibold">{l.produto}</LinkProduto>
                  <span className="block text-[12.5px] text-suave">
                    {l.categoria} · {plural(l.compras, "compra", "compras")} · último de {l.fornecedor_ultimo}
                  </span>
                </td>
                <td className="mono py-2.5 pl-4 text-right">
                  {l.antes === null ? <span className="text-suave">—</span> : reais(l.antes)}
                  {l.data_antes && (
                    <span className="block text-[12px] text-suave">
                      {dataBr(l.data_antes)}{l.antes_no_periodo ? " (no período)" : ""}
                    </span>
                  )}
                </td>
                <td className="mono py-2.5 pl-4 text-right">
                  {reais(l.ultimo)}
                  <span className="block text-[12px] text-suave">{dataBr(l.data_ultimo)} · por {l.um}</span>
                </td>
                <td className="py-2.5 pl-4 text-right"><Var v={l.variacao_pct} /></td>
                <td className="mono py-2.5 pl-4 text-right text-[13px]">
                  {l.menor === l.maior ? reais(l.menor) : <>{reais(l.menor)}<span className="block">{reais(l.maior)}</span></>}
                </td>
                <td className="mono py-2.5 pl-4 text-right">
                  {reais(l.valor)}
                  <span className="block text-[12px] text-suave">{qtd(l.quantidade)} {l.um}</span>
                </td>
                <td className="py-2.5 pl-4 text-right"><Impacto v={l.impacto} /></td>
              </tr>
              {aberto === l.id_produto && (
                <tr className="bg-superficie2/60">
                  <td colSpan={7} className="px-3">
                    <Compras id={l.id_produto} inicio={inicio} fim={fim} fornecedor={fornecedor} />
                  </td>
                </tr>
              )}
            </Fragment>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function TabelaGrupos({ linhas, agrupar, aoAbrir }: {
  linhas: LinhaGrupo[]; agrupar: Exclude<Agrupar, "produto">; aoAbrir: (l: LinhaGrupo) => void;
}) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[46rem] text-[14px]" id="painel-compras-tabela">
        <thead className="border-b border-linha text-left">
          <tr>
            <th className={CAB}>{agrupar === "fornecedor" ? "Fornecedor" : "Categoria"}</th>
            <th className={`${CAB} pl-4 text-right`}>Comprado</th>
            <th className={`${CAB} pl-4 text-right`}>Produtos</th>
            <th className={`${CAB} pl-4 text-right`}>Subiram · caíram</th>
            <th className={`${CAB} pl-4 text-right`} title="média ponderada pelo volume comprado">Variação</th>
            <th className={`${CAB} pl-4 text-right`}>Impacto</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-[var(--borda)]">
          {linhas.map((l) => (
            <tr key={l.chave} data-linha-painel={l.chave} className="cursor-pointer hover:bg-superficie2"
                title="ver os produtos" onClick={() => aoAbrir(l)}>
              <td className="py-2.5 pr-3 font-semibold">{l.nome}
                <span className="block text-[12.5px] font-normal text-suave">{plural(l.compras, "compra", "compras")}</span>
              </td>
              <td className="mono py-2.5 pl-4 text-right">{reais(l.valor)}</td>
              <td className="mono py-2.5 pl-4 text-right">{inteiro(l.produtos)}</td>
              <td className="mono py-2.5 pl-4 text-right">
                <span className={l.subiram ? "text-erro" : "text-suave"}>{l.subiram}</span>
                {" · "}
                <span className={l.cairam ? "text-erva" : "text-suave"}>{l.cairam}</span>
              </td>
              <td className="py-2.5 pl-4 text-right"><Var v={l.variacao_pct} /></td>
              <td className="py-2.5 pl-4 text-right"><Impacto v={l.impacto} /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
