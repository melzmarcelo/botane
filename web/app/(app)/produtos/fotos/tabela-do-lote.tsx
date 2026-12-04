"use client";

import Link from "next/link";
import { useEffect, useMemo } from "react";
import { Etiqueta } from "@/components/ui";
import { ROTULO, type LinhaDoLote } from "@/lib/fotos-em-lote";

export type EstadoDoEnvio = { estado: "enviando" | "ok" | "erro"; mensagem?: string };

/**
 * Uma linha por arquivo: a miniatura, o que o sistema achou e, depois de gravar, o resultado.
 * 🔑 "Mais de um produto" vira um seletor ali mesmo — quem olha sabe qual é o certo.
 */
export default function TabelaDoLote({
  linhas,
  arquivos,
  envios,
  pularComFoto,
  bloqueado,
  onEscolher,
}: {
  linhas: LinhaDoLote[];
  arquivos: File[];
  envios: Record<string, EstadoDoEnvio>;
  pularComFoto: boolean;
  bloqueado: boolean;
  onEscolher: (arquivo: string, idProduto: number | null) => void;
}) {
  // As miniaturas: um endereço local por arquivo, devolvido quando a lista muda.
  const miniaturas = useMemo(() => {
    const m: Record<string, string> = {};
    for (const a of arquivos) if (!m[a.name]) m[a.name] = URL.createObjectURL(a);
    return m;
  }, [arquivos]);
  useEffect(() => () => Object.values(miniaturas).forEach((u) => URL.revokeObjectURL(u)), [miniaturas]);

  return (
    <div className="grid-rolante">
      <table className="tabela">
        <thead>
          <tr>
            <th className="w-16">Foto</th>
            <th>Arquivo</th>
            <th>Produto</th>
            <th>Situação</th>
          </tr>
        </thead>
        <tbody>
          {linhas.map((l, i) => {
            const envio = envios[l.arquivo];
            const vaiGravar = l.situacao === "nova" || (l.situacao === "substitui" && !pularComFoto);
            return (
              <tr key={`${l.arquivo}-${i}`}>
                <td>
                  {miniaturas[l.arquivo] && (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img src={miniaturas[l.arquivo]} alt="" className="h-12 w-12 rounded object-cover" />
                  )}
                </td>
                <td className="text-[13.5px]">{l.arquivo}</td>
                <td>
                  {l.produto ? (
                    <>
                      <Link href={`/produtos/${l.produto.id}`} className="link-registro">
                        {l.produto.nome}
                      </Link>
                      {l.produto.nome_catalogo && (
                        <span className="block text-[12.5px] text-suave">no cardápio: {l.produto.nome_catalogo}</span>
                      )}
                    </>
                  ) : l.situacao === "varios" ? (
                    <select
                      className="campo"
                      aria-label={`Produto de ${l.arquivo}`}
                      disabled={bloqueado}
                      defaultValue=""
                      onChange={(e) => onEscolher(l.arquivo, e.target.value ? Number(e.target.value) : null)}
                    >
                      <option value="">Escolha qual é…</option>
                      {l.candidatos.map((c) => (
                        <option key={c.id} value={c.id}>
                          {c.nome}
                          {c.codigo ? ` (${c.codigo})` : ""}
                          {c.tem_foto ? " — já tem foto" : ""}
                        </option>
                      ))}
                    </select>
                  ) : (
                    <span className="text-suave">—</span>
                  )}
                  {l.motivo && <span className="block text-[12.5px] text-suave">{l.motivo}</span>}
                </td>
                <td>
                  {envio ? (
                    envio.estado === "ok" ? (
                      <Etiqueta cor="erva">gravada</Etiqueta>
                    ) : envio.estado === "erro" ? (
                      <>
                        <Etiqueta cor="alerta">erro</Etiqueta>
                        <span className="block text-[12.5px] text-alerta">{envio.mensagem}</span>
                      </>
                    ) : (
                      <span className="text-[13px] text-suave">enviando…</span>
                    )
                  ) : (
                    <>
                      <Etiqueta cor={l.situacao === "nova" ? "erva" : l.situacao === "substitui" ? "neutro" : "alerta"}>
                        {ROTULO[l.situacao]}
                      </Etiqueta>
                      {l.situacao === "substitui" && (
                        <span className="block text-[12.5px] text-suave">
                          {vaiGravar ? "a foto atual será trocada" : "será pulado"}
                        </span>
                      )}
                    </>
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
