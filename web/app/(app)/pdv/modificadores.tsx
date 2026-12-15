"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import { Aviso, Carregando, Confirmacao, Etiqueta, Vazio } from "@/components/ui";
import {
  compararModificadores, importarModificadores, quandoPdv, type ComparacaoModificadores,
} from "@/lib/pdv-espelho";

/**
 * Modificadores do PDV × adicionais do produto (migração 229, 15/12/2026, pedido do dono). Compara, por produto, os
 * grupos de modificadores do PDV (espelho já puxado, da loja do seletor) com os adicionais daqui, e importa o que
 * falta. ⚠️ O importado nasce "só no caixa do PDV": o cardápio do cliente não muda sem alguém decidir.
 */
const ROTULO = { faltando: "Falta no Botane", diferente: "Diferente", igual: "Igual" } as const;
const SITUACAO = { criar: "criar", ligar: "ligar (já existe aqui)", diferente: "diferente", igual: "igual" } as const;

export default function ModificadoresPdv({ podeImportar }: { podeImportar: boolean }) {
  const aviso = useAviso();
  const [dados, setDados] = useState<ComparacaoModificadores | null>(null);
  const [erro, setErro] = useState("");
  const [filtro, setFiltro] = useState<"todos" | "faltando" | "diferente" | "igual">("faltando");
  const [busca, setBusca] = useState("");
  const [previa, setPrevia] = useState<string | null>(null);
  const [importando, setImportando] = useState(false);

  const carregar = useCallback(async () => {
    try { setDados(await compararModificadores()); setErro(""); }
    catch (e) { setErro(e instanceof Error ? e.message : "Falha ao carregar"); }
  }, []);
  useEffect(() => { void carregar(); }, [carregar]);

  const lista = useMemo(() => {
    if (!dados) return [];
    const b = busca.trim().toUpperCase();
    return dados.produtos.filter((p) => (filtro === "todos" || p.estado === filtro)
      && (!b || (p.nome ?? "").toUpperCase().includes(b) || p.grupos.some((g) => g.grupo.toUpperCase().includes(b))));
  }, [dados, filtro, busca]);

  async function verPrevia() {
    try { setPrevia((await importarModificadores(false)).message); }
    catch (e) { aviso.erro(e instanceof Error ? e.message : "Não foi possível calcular"); }
  }

  async function importar() {
    setImportando(true);
    try {
      const r = await importarModificadores(true);
      aviso.sucesso(r.message);
      setPrevia(null);
      await carregar();
    } catch (e) { aviso.erro(e instanceof Error ? e.message : "Não foi possível importar"); }
    finally { setImportando(false); }
  }

  if (erro) return <Aviso tipo="erro">{erro}</Aviso>;
  if (!dados) return <Carregando />;
  const r = dados.resumo;
  return (
    <div className="flex flex-col gap-4" id="pdv-modificadores">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <p className="max-w-3xl text-[14px] text-suave">
          Os modificadores do PDV (observações e adicionais que o caixa escolhe junto do produto) comparados com os
          adicionais do produto aqui. {r.produtos_pdv} produtos têm modificadores no PDV: <strong>{r.faltando}</strong>{" "}
          com grupo faltando aqui, <strong>{r.diferentes}</strong> diferentes, <strong>{r.iguais}</strong> iguais
          {r.sem_vinculo > 0 && <>, {r.sem_vinculo} sem produto ligado</>}. Modificadores puxados em{" "}
          {quandoPdv(dados.puxado_em)}.
        </p>
        {podeImportar && (r.grupos_a_criar + r.grupos_a_ligar > 0) && (
          <button type="button" className="btn btn-primario" id="modificadores-importar" onClick={() => void verPrevia()}>
            Importar do PDV
          </button>
        )}
      </div>
      {!dados.puxado_em && <Aviso tipo="info">Puxe os Modificadores (aba Cadastros do produto) primeiro.</Aviso>}
      <div className="flex flex-wrap items-center gap-2">
        {(["faltando", "diferente", "igual", "todos"] as const).map((f) => (
          <button key={f} type="button" onClick={() => setFiltro(f)}
                  className={`btn btn-pequeno ${filtro === f ? "btn-primario" : "btn-secundario"}`}>
            {f === "todos" ? "Todos" : ROTULO[f]}
          </button>
        ))}
        <input className="campo !w-64" placeholder="Produto ou grupo" value={busca}
               onChange={(e) => setBusca(e.target.value)} />
      </div>
      {!lista.length ? <Vazio>Nada aqui.</Vazio> : (
        <div className="overflow-x-auto">
          <table className="tabela">
            <thead><tr><th>Produto</th><th>Situação</th><th>Grupos do PDV</th><th>Só no Botane</th></tr></thead>
            <tbody>
              {lista.map((p) => (
                <tr key={p.codigo_pdv} data-produto={p.id_produto} data-estado={p.estado}>
                  <td className="min-w-[14rem]">
                    <Link href={`/produtos/${p.id_produto}?aba=catalogo`} className="font-semibold hover:underline">
                      {p.nome}</Link>
                    <span className="mono block text-[12px] text-suave">PDV {p.codigo_pdv}</span>
                    {p.ativo === false && <Etiqueta>Inativo</Etiqueta>}
                  </td>
                  <td><Etiqueta cor={p.estado === "igual" ? "erva" : "alerta"}>{ROTULO[p.estado]}</Etiqueta></td>
                  <td className="text-[13px]">
                    {p.grupos.map((g) => (
                      <span key={g.grupo} className="block">
                        <span className="font-semibold">{g.grupo}</span>{" "}
                        <span className="text-suave">({g.observacao ? "observação" : "adicional"}, {g.opcoes} opções)
                          — {SITUACAO[g.situacao]}</span>
                        {g.diferencas.length > 0 && (
                          <span className="block pl-3 text-[12.5px] text-alerta">{g.diferencas.join(" · ")}</span>
                        )}
                      </span>
                    ))}
                  </td>
                  <td className="text-[13px]">{p.so_no_botane.join(", ") || <span className="text-suave">—</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {dados.sem_vinculo.length > 0 && (
        <details className="text-[13.5px]">
          <summary className="cursor-pointer">{dados.sem_vinculo.length} produto(s) do PDV sem produto ligado aqui</summary>
          <ul className="mt-2 flex flex-col gap-0.5 pl-4">
            {dados.sem_vinculo.map((s) => (
              <li key={s.codigo_pdv}><span className="mono">{s.codigo_pdv}</span> {s.nome}
                <span className="text-suave"> — {s.grupos.join(", ")}</span></li>
            ))}
          </ul>
        </details>
      )}
      {previa !== null && (
        <Confirmacao titulo="Importar os modificadores do PDV?" rotuloConfirmar="Importar" ocupado={importando}
                     aoConfirmar={() => void importar()} aoCancelar={() => setPrevia(null)}>
          <p>{previa}</p>
          <p className="mt-2 text-[14px] text-suave">Os grupos novos entram marcados como <strong>só no caixa do
            PDV</strong>: o cliente não os vê no site nem na mesa. Grupo com o mesmo nome que já existe aqui só é
            ligado ao PDV, sem mudar. Nada é gravado no PDV.</p>
        </Confirmacao>
      )}
    </div>
  );
}
