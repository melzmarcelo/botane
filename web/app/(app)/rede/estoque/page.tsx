"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import ExplicaTela from "@/components/explica-tela";
import { Paginacao, usePaginacao } from "@/components/paginacao";
import { Aviso, Campo, Carregando, Cartao, Etiqueta, Vazio } from "@/components/ui";
import { useEstadoNaUrl } from "@/lib/estado-na-url";
import { plural, qtd, reais } from "@/lib/numeros";
import { produtosNaRede, resumoDoEstoque, type ProdutoNaRede, type ResumoEstoque } from "@/lib/rede";

/**
 * Rede ▸ Estoque (04/12/2026, pedido do dono): "uma visão geral do estoque da rede — onde está cada produto, por
 * loja (100 águas na matriz e 40 na filial), independente do local. Algo bem gerencial."
 * Em cima, cada loja: quanto vale, quantos produtos, o que está abaixo do mínimo. Embaixo, o produto com uma coluna
 * por loja e o total. ⚠️ A remessa em trânsito continua contando na origem (é movimento interno da rede).
 */
export default function EstoqueDaRede() {
  const [resumo, setResumo] = useState<ResumoEstoque | null>(null);
  const [erro, setErro] = useState("");
  const [busca, setBusca] = useEstadoNaUrl<string>("busca", "");
  const [abaixo, setAbaixo] = useEstadoNaUrl<boolean>("abaixo", false);
  const [lista, setLista] = useState<ProdutoNaRede[] | null>(null);
  const pag = usePaginacao("rede-estoque", { filtros: [busca, abaixo] });

  useEffect(() => {
    resumoDoEstoque().then(setResumo).catch((e) => setErro(e instanceof Error ? e.message : "Falha ao carregar"));
  }, []);

  const carregar = useCallback(async () => {
    if (!pag.pronto) return;
    setLista(null);
    try {
      const r = await produtosNaRede({ ...pag.parametros, apenas_com_saldo: "true",
        ...(busca.trim() ? { busca: busca.trim() } : {}), ...(abaixo ? { abaixo_do_minimo: "true" } : {}) });
      setLista(r.itens);
      pag.setTotal(r.total);
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Falha ao carregar");
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pag.pronto, pag.offset, pag.porPagina, busca, abaixo]);
  useEffect(() => { void carregar(); }, [carregar]);

  const lojas = resumo?.lojas ?? [];

  return (
    <div className="flex flex-col gap-6">
      <header>
        <p className="rotulo">Rede</p>
        <h1 className="mt-1 text-[26px] font-bold tracking-tight sm:text-[30px]">Estoque da rede</h1>
        <ExplicaTela>
          Onde está cada produto, loja por loja, somando todos os locais de cada uma. O mínimo vale por loja: a que tem
          menos que ele aparece em destaque.
        </ExplicaTela>
      </header>
      {erro && <Aviso tipo="erro">{erro}</Aviso>}

      {!resumo ? <Carregando /> : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3" id="rede-estoque-lojas">
          {lojas.map((l) => (
            <div key={l.id} className="cartao flex flex-col gap-1 p-4" data-loja-estoque={l.id}>
              <span className="flex items-center justify-between gap-2">
                <b>{l.loja}</b>{l.matriz && <Etiqueta cor="neutro">matriz</Etiqueta>}
              </span>
              {l.valor !== null && (
                <span className="text-[22px] font-bold tracking-tight">{reais(l.valor)}
                  {l.participacao_pct !== null && <span className="ml-2 text-[13px] font-normal text-suave">{l.participacao_pct}% da rede</span>}
                </span>
              )}
              <span className="text-[13.5px]">{plural(l.com_saldo, "produto com saldo", "produtos com saldo")}</span>
              <span className={`text-[13.5px] ${l.abaixo_do_minimo ? "font-semibold text-alerta" : "text-suave"}`}>
                {plural(l.abaixo_do_minimo, "abaixo do mínimo", "abaixo do mínimo")}
              </span>
              {l.negativos > 0 && <span className="text-[13.5px] font-semibold text-erro">{plural(l.negativos, "com saldo negativo", "com saldo negativo")}</span>}
            </div>
          ))}
          <div className="cartao flex flex-col gap-1 p-4" id="rede-estoque-total">
            <b>A rede</b>
            {resumo.valor_total !== null && <span className="text-[22px] font-bold tracking-tight">{reais(resumo.valor_total)}</span>}
            <span className="text-[13.5px] text-suave">
              {resumo.falta_numa_sobra_noutra
                ? <>{plural(resumo.falta_numa_sobra_noutra, "produto falta", "produtos faltam")} numa loja e sobra noutra
                  — dá para <Link href="/estoque/transferencias/nova" className="link-acao">transferir</Link> antes de comprar.</>
                : "Nenhum produto falta numa loja enquanto sobra noutra."}
            </span>
          </div>
        </div>
      )}

      <Cartao titulo="Produto por loja">
        <div className="mb-4 flex flex-wrap items-end gap-4">
          <Campo rotulo="Produto">
            <input className="campo" id="rede-busca" placeholder="nome ou código" value={busca}
                   onChange={(e) => setBusca(e.target.value)} />
          </Campo>
          <label className="flex items-center gap-2 pb-2">
            <input type="checkbox" id="rede-abaixo" checked={abaixo} onChange={(e) => setAbaixo(e.target.checked)} />
            Só abaixo do mínimo na rede
          </label>
        </div>
        {!lista ? <Carregando /> : !lista.length ? <Vazio>Nenhum produto com saldo nesse filtro.</Vazio> : (
          <div className="grid-rolante">
            <table className="tabela" id="rede-estoque-tabela">
              <thead>
                <tr>
                  <th>Produto</th>
                  {lojas.map((l) => <th key={l.id} className="text-right">{l.loja}</th>)}
                  <th className="text-right">Rede</th>
                </tr>
              </thead>
              <tbody>
                {lista.map((p) => {
                  const da = new Map(p.por_loja.map((x) => [x.id_unidade, x.quantidade]));
                  return (
                    <tr key={p.id_produto} data-produto-rede={p.id_produto}>
                      <td>
                        <Link href={`/produtos/${p.id_produto}`} className="link-registro">{p.produto}</Link>
                        <div className="text-[12px] text-suave">{p.codigo}{p.estoque_minimo != null ? ` · mínimo ${qtd(p.estoque_minimo)} por loja` : ""}</div>
                      </td>
                      {lojas.map((l) => {
                        const q = da.get(l.id);
                        const falta = p.estoque_minimo != null && (q ?? 0) < Number(p.estoque_minimo);
                        return (
                          <td key={l.id} className={`mono text-right ${falta ? "font-semibold text-alerta" : ""}`}
                              data-qtd-loja={l.id}>
                            {q === undefined ? "—" : `${qtd(q)} ${p.um_estoque ?? ""}`}
                          </td>
                        );
                      })}
                      <td className="mono text-right font-semibold">{qtd(p.quantidade)} {p.um_estoque}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
        <Paginacao p={pag} rotulo="produtos" />
      </Cartao>
    </div>
  );
}
