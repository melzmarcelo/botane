"use client";

import { useState } from "react";
import { useAviso } from "@/components/aviso-flutuante";
import { Aviso, Campo } from "@/components/ui";
import { dataCurta, hoje, somarDias } from "@/lib/datas";
import { plural, reais } from "@/lib/numeros";
import { revisarCancelados, RevisaoCancelados, TETO_REVISAO_DIAS } from "@/lib/pdv-revisao";

/**
 * 🔴 Cupom com item cancelado que entrou INTEIRO como cancelado (até 03/12/2026).
 * Primeiro a prévia (só lê o PDV); "Corrigir" devolve as vendas à receita, sem o item
 * cancelado, com custo e baixa de estoque na data da venda.
 */
export default function RevisarCanceladosPdv() {
  const aviso = useAviso();
  const [inicio, setInicio] = useState(somarDias(-30));
  const [fim, setFim] = useState(hoje());
  const [ocupado, setOcupado] = useState(false);
  const [r, setR] = useState<RevisaoCancelados | null>(null);

  async function rodar(aplicar: boolean) {
    setOcupado(true);
    try {
      const res = await revisarCancelados(inicio, fim, aplicar);
      setR(res);
      if (aplicar) aviso.sucesso(res.message);
    } catch (err) {
      aviso.erro(err instanceof Error ? err.message : "Não foi possível revisar os cupons");
    } finally {
      setOcupado(false);
    }
  }

  const corrigiveis = r ? r.vendas.filter((v) => !v.reativada && !v.bloqueio) : [];

  return (
    <section id="pdv-revisar-cancelados" className="flex flex-col gap-2">
      <h3 className="text-[14px] font-semibold">Cupons com item cancelado</h3>
      <p className="text-[13px] text-suave">
        Até 03/12/2026, um cupom com um item cancelado entrava inteiro como cancelado e saía da
        receita. Aqui o PDV é relido no período: a prévia mostra essas vendas e “Corrigir” as
        devolve à receita, sem o item cancelado. No máximo {TETO_REVISAO_DIAS} dias por vez.
      </p>
      <div className="flex flex-wrap items-end gap-2">
        <Campo rotulo="De">
          <input className="campo" type="date" value={inicio}
                 onChange={(e) => { setInicio(e.target.value); setR(null); }} />
        </Campo>
        <Campo rotulo="Até">
          <input className="campo" type="date" value={fim}
                 onChange={(e) => { setFim(e.target.value); setR(null); }} />
        </Campo>
        <button className="btn btn-secundario" type="button" onClick={() => rodar(false)}
                aria-busy={ocupado} disabled={ocupado || !inicio || !fim}
                title="Relê o PDV no período e mostra o que está errado, sem gravar">
          Ver prévia
        </button>
        {corrigiveis.length > 0 && (
          <button className="btn btn-primario" type="button" onClick={() => rodar(true)}
                  aria-busy={ocupado} disabled={ocupado}
                  title="Devolve as vendas da prévia à receita, sem o item cancelado">
            Corrigir {plural(corrigiveis.length, "venda", "vendas")}
          </button>
        )}
      </div>

      {r && (
        <>
          {r.modo !== "real" && (
            <Aviso tipo="info">Modo simulado: o resultado é de demonstração.</Aviso>
          )}
          <Aviso tipo={r.vendas.length ? "info" : "ok"}>
            {r.message} · {plural(r.cupons_lidos, "cupom lido", "cupons lidos")} no PDV.
          </Aviso>
          {r.vendas.length > 0 && (
            <div className="overflow-x-auto">
              <table className="tabela w-full text-[13px]">
                <thead>
                  <tr>
                    <th className="text-left">Data</th>
                    <th className="text-left">Documento</th>
                    <th className="text-left">Item cancelado (fica de fora)</th>
                    <th className="text-right">Entra na receita</th>
                    <th className="text-left">Situação</th>
                  </tr>
                </thead>
                <tbody>
                  {r.vendas.map((v) => (
                    <tr key={v.id_venda}>
                      <td>{dataCurta(v.data)}</td>
                      <td className="mono">{v.documento}</td>
                      <td>
                        {v.itens_cancelados.length
                          ? v.itens_cancelados
                              .map((i) => `${i.descricao ?? "item"} (${reais(i.valor)})`)
                              .join(", ")
                          : "—"}
                      </td>
                      <td className="text-right mono">{reais(v.valor_que_entra)}</td>
                      <td>
                        {v.reativada ? "Corrigida"
                          : v.bloqueio ? <span className="text-suave">{v.bloqueio}</span>
                          : v.status_nota && v.status_nota !== "100"
                            ? `A corrigir (nota com status ${v.status_nota})`
                            : "A corrigir"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </section>
  );
}
