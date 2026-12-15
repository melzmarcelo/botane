"use client";

import { useCallback, useEffect, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import { Carregando, Cartao } from "@/components/ui";
import { gravarCaixaDoProduto, prontoParaOPdv, type ProntoPdv } from "@/lib/pdv-espelho";

/**
 * "Pronto para o PDV?" (migração 227, 15/12/2026, pedido do dono). O que falta para este produto ser CRIADO no PDV
 * sem ajuste lá — a mesma regra trava o envio. E o comportamento no caixa: segue o padrão da casa (menu PDV ▸ Preparo
 * do envio) ou faz diferente.
 * ⚠️ Reflete o que está GRAVADO: mudou categoria/perfil/NCM no formulário, salve e a checagem acompanha (`recarga`).
 */
export default function ProntoParaOPdv({ idProduto, podeEditar, recarga }: {
  idProduto: number; podeEditar: boolean; recarga: number;
}) {
  const aviso = useAviso();
  const [p, setP] = useState<ProntoPdv | null>(null);
  const [erro, setErro] = useState("");

  const carregar = useCallback(async () => {
    try { setP(await prontoParaOPdv(idProduto)); setErro(""); }
    catch (e) { setErro(e instanceof Error ? e.message : "Falha ao carregar"); }
  }, [idProduto]);
  useEffect(() => { void carregar(); }, [carregar, recarga]);

  async function mudarCaixa(chave: string, valor: string) {
    if (!p) return;
    const novo: Record<string, boolean | null> = { ...p.caixa, [chave]: valor === "" ? null : valor === "sim" };
    try {
      await gravarCaixaDoProduto(idProduto, novo);
      await carregar();
    } catch (e) { aviso.erro(e instanceof Error ? e.message : "Não foi possível gravar"); }
  }

  const sn = (v: unknown) => (v === true ? "Sim" : v === false ? "Não" : "padrão do PDV");
  return (
    <Cartao titulo="Pronto para o PDV?"
            descricao="O que o produto precisa para ser criado no PDV sem ajuste lá, e como ele se comporta no caixa.">
      {erro ? <p className="text-[14px] text-suave">{erro}</p> : !p ? <Carregando /> : (
        <div className="flex flex-col gap-4" id="pronto-pdv" data-pronto={p.pronto ? "sim" : "nao"}>
          <p className={`text-[14.5px] font-semibold ${p.pronto ? "text-erva" : "text-alerta"}`}>
            {p.pronto ? "✓ Pronto — pode ser criado no PDV sem ajuste."
              : `Falta${p.faltam > 1 ? "m" : ""} ${p.faltam} ${p.faltam > 1 ? "itens" : "item"}.`}
            {p.ja_no_pdv && <span className="font-normal text-suave"> (Já existe no PDV.)</span>}
          </p>
          <ul className="flex flex-col gap-1.5 text-[14px]">
            {p.itens.map((i) => (
              <li key={i.chave} data-item={i.chave} data-ok={i.ok ? "sim" : "nao"} className="flex gap-2">
                <span className={i.ok ? "text-erva" : "text-alerta"} aria-hidden>{i.ok ? "✓" : "✗"}</span>
                <span><span className="font-semibold">{i.rotulo}:</span>{" "}
                  <span className={i.ok ? "" : "text-suave"}>{i.detalhe}</span></span>
              </li>
            ))}
          </ul>
          <div>
            <p className="mb-2 text-[13.5px] font-semibold">No caixa</p>
            <div className="grid gap-2 sm:grid-cols-2">
              {p.campos_caixa.map((c) => {
                const v = p.caixa[c.chave];
                return (
                  <label key={c.chave} className="flex flex-col gap-1 text-[13.5px]" title={c.explica}>
                    {c.rotulo}
                    <select className="campo" disabled={!podeEditar} data-caixa={c.chave}
                            value={v === true ? "sim" : v === false ? "nao" : ""}
                            onChange={(e) => void mudarCaixa(c.chave, e.target.value)}>
                      <option value="">Padrão da casa ({sn(p.padroes[c.chave])})</option>
                      <option value="sim">Sim</option>
                      <option value="nao">Não</option>
                    </select>
                  </label>
                );
              })}
            </div>
          </div>
        </div>
      )}
    </Cartao>
  );
}
