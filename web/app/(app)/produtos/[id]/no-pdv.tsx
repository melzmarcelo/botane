"use client";

import { useEffect, useState } from "react";

import { Aviso, Carregando, Cartao } from "@/components/ui";
import { reais } from "@/lib/numeros";
import { produtoNoPdv, type ProdutoNoPdv } from "@/lib/pdv-espelho";

/**
 * "No PDV" — a aba PDV do produto (16/12/2026, pedido do dono): o que o PDV tem deste produto, como na tela dele
 * (Preços, Impostos e Modificadores): o cadastro e, por loja, preço, impostos e o grupo tributário.
 * Vem do ESPELHO (menu PDV ▸ puxar): nada é chamado no PDV ao abrir.
 * ⚠️ A API do PDV não informa o grupo tributário: o que se mostra é o grupo cujos impostos batem com a linha.
 */
export default function NoPdv({ idProduto, recarga }: { idProduto: number; recarga: number }) {
  const [d, setD] = useState<ProdutoNoPdv | null>(null);
  const [erro, setErro] = useState("");

  useEffect(() => {
    produtoNoPdv(idProduto)
      .then((r) => { setD(r); setErro(""); })
      .catch((e) => setErro(e instanceof Error ? e.message : "Falha ao carregar"));
  }, [idProduto, recarga]);

  const imposto = (l: ProdutoNoPdv["itens"][number]["lojas"][number]) =>
    [l.cfop && `CFOP ${l.cfop}`, l.csosn && `CSOSN ${l.csosn}`, l.cst && `CST ${l.cst}`,
     l.icms != null && l.icms !== "" && `ICMS ${l.icms}`, l.pis_cofins && `PIS/COFINS ${l.pis_cofins}`]
      .filter(Boolean).join(" · ") || "—";

  return (
    <Cartao titulo="No PDV"
            descricao={"O que o PDV tem deste produto, como na tela Preços, Impostos e Modificadores de lá. Vem da " +
              "última puxada (menu PDV)" + (d?.puxado_em ? `, de ${new Date(d.puxado_em).toLocaleString("pt-BR")}` : "") + "."}>
      {erro && <Aviso tipo="erro">{erro}</Aviso>}
      {!d && !erro && <Carregando />}
      {d && !d.itens.length && (
        <p className="text-[14px] text-suave">
          Este produto ainda não tem código do PDV: ele não existe lá (ou não está vinculado).
        </p>
      )}
      {d && d.itens.map((it) => (
        <div key={it.codigo} className="mb-5 flex flex-col gap-3 last:mb-0">
          <div className="flex flex-wrap items-baseline gap-x-6 gap-y-1 text-[14px]">
            <span className="font-semibold">{it.descricao ?? `Código ${it.codigo}`}</span>
            <span className="text-suave">Código de venda <span className="mono text-tinta">{it.codigo_venda ?? "—"}</span></span>
            <span className="text-suave">Código <span className="mono text-tinta">{it.codigo}</span>{it.principal ? "" : " (apelido)"}</span>
            {it.no_espelho
              ? <span className={it.ativo ? "text-erva" : "text-alerta"}>{it.ativo ? "Ativo no PDV" : "Inativo no PDV"}</span>
              : <span className="text-alerta">Não achado na última puxada</span>}
          </div>
          {it.no_espelho && (
            <div className="grid gap-x-6 gap-y-1 text-[13.5px] sm:grid-cols-3 lg:grid-cols-6">
              <span><span className="text-suave">Grupo </span>{it.grupo_produto ?? "—"}</span>
              <span><span className="text-suave">Impressora </span>{it.impressora ?? "—"}</span>
              <span><span className="text-suave">Unidade </span>{it.unidade ?? "—"}</span>
              <span><span className="text-suave">NCM </span><span className="mono">{it.ncm ?? "—"}</span></span>
              <span><span className="text-suave">CEST </span><span className="mono">{it.cest ?? "—"}</span></span>
            </div>
          )}
          <div className="overflow-x-auto">
            <table className="tabela min-w-[640px]">
              <thead>
                <tr><th>Loja</th><th className="text-right">Valor venda</th><th>Pausado</th>
                  <th>Grupo tributário (pelos impostos)</th><th>Impostos</th></tr>
              </thead>
              <tbody>
                {it.lojas.map((l) => (
                  <tr key={l.id_unidade}>
                    <td>{l.loja}</td>
                    {l.tem_linha ? (
                      <>
                        <td className="mono text-right">{reais(l.valor)}</td>
                        <td>{l.pausado ? "Sim" : "Não"}</td>
                        <td>
                          {l.grupo?.nome ?? <span className="text-alerta">nenhum grupo bate</span>}
                          {l.grupo_difere && (
                            <span className="ml-1 text-[12.5px] text-alerta">(diferente do grupo deste produto aqui)</span>
                          )}
                        </td>
                        <td className="text-[12.5px] text-suave">{imposto(l)}</td>
                      </>
                    ) : (
                      <td colSpan={4} className="text-suave">Sem linha de preço nesta loja</td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ))}
      {d && d.itens.length > 0 && <p className="mt-3 text-[12.5px] text-suave">⚠️ {d.aviso_grupo}</p>}
    </Cartao>
  );
}
