"use client";

import { useEffect, useMemo, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import { Carregando, CampoMoeda, Cartao, Vazio } from "@/components/ui";
import {
  bairrosDaCidade, buscarCidades, salvarTabela, verTabela,
  type Bairro, type Cidade, type CidadeDaTabela,
} from "@/lib/entrega";
import { moedaParaNumero, numeroParaMoeda } from "@/lib/numeros";

/**
 * 🔑 A aba Entrega do produto "Taxa de entrega" (198, pedido do dono, 07/12/2026): *"uma aba para colocarmos os bairros
 * e o valor … valor padrão 50,00, bairro X 40,00 … limitar as cidades"*. Uma tabela POR LOJA (a do seletor do topo);
 * valor padrão por cidade; bairro fora da lista paga o padrão da cidade.
 * ⚠️ Salva à parte (botão próprio): é outra rota, e a tabela inteira é trocada de uma vez.
 */
export default function EntregaDoProduto({ idProduto, nomeDaLoja, podeEditar }: {
  idProduto: number; nomeDaLoja: string; podeEditar: boolean;
}) {
  const aviso = useAviso();
  const [cidades, setCidades] = useState<CidadeDaTabela[] | null>(null);
  const [busca, setBusca] = useState("");
  const [achadas, setAchadas] = useState<Cidade[]>([]);
  const [salvando, setSalvando] = useState(false);
  const [mudou, setMudou] = useState(false);

  useEffect(() => {
    verTabela(idProduto).then((r) => setCidades(r.cidades)).catch((e) => aviso.erro(e.message));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [idProduto]);

  useEffect(() => {
    if (busca.trim().length < 2) { setAchadas([]); return; }
    const t = setTimeout(() => { buscarCidades(busca).then(setAchadas).catch(() => setAchadas([])); }, 250);
    return () => clearTimeout(t);
  }, [busca]);

  const mexer = (f: (l: CidadeDaTabela[]) => CidadeDaTabela[]) => { setCidades((l) => f(l ?? [])); setMudou(true); };

  function acrescentar(c: Cidade) {
    if (cidades?.some((x) => x.id_cidade === c.id)) return aviso.erro(`${c.nome} já está na tabela.`);
    mexer((l) => [...l, { id_cidade: c.id, nome: c.nome, uf: c.uf, valor: 0, bairros: [] }]);
    setBusca("");
    setAchadas([]);
  }

  async function salvar() {
    if (!cidades) return;
    setSalvando(true);
    try {
      const r = await salvarTabela(idProduto, cidades);
      setCidades(r.cidades);
      setMudou(false);
      aviso.sucesso(r.message);
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível salvar a tabela");
    } finally {
      setSalvando(false);
    }
  }

  return (
    <Cartao
      titulo={`Entrega — ${nomeDaLoja}`}
      descricao="As cidades atendidas por esta loja, o valor padrão de cada uma e os bairros com valor próprio. Bairro fora da lista paga o padrão da cidade; cidade fora da tabela não recebe entrega."
    >
      {!cidades ? <Carregando /> : (
        <div className="flex flex-col gap-5" id="tabela-entrega">
          {podeEditar && (
            <div className="relative">
              <label className="block">
                <span className="rotulo-campo">Acrescentar cidade</span>
                <input id="entrega-busca-cidade" className="campo mt-1.5" placeholder="comece a digitar: Blumenau, Gaspar…"
                       value={busca} onChange={(e) => setBusca(e.target.value)} autoComplete="off" />
              </label>
              {achadas.length > 0 && (
                <ul className="absolute z-10 mt-1 max-h-64 w-full overflow-auto rounded-xl border border-linha bg-superficie shadow-lg">
                  {achadas.map((c) => (
                    <li key={c.id}>
                      <button type="button" className="w-full px-3 py-2 text-left hover:bg-erva-claro"
                              onClick={() => acrescentar(c)}>
                        {c.nome} <span className="text-suave">/{c.uf}</span>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}

          {!cidades.length ? (
            <Vazio>Nenhuma cidade ainda. Sem cidade na tabela, o catálogo usa a taxa fixa da configuração de pedidos.</Vazio>
          ) : cidades.map((c, i) => (
            <CidadeNaTabela key={c.id_cidade} c={c} podeEditar={podeEditar}
                            mudar={(nova) => mexer((l) => l.map((x, j) => (j === i ? nova : x)))}
                            tirar={() => mexer((l) => l.filter((_, j) => j !== i))} />
          ))}

          {podeEditar && (
            <div className="flex items-center gap-3">
              <button type="button" className="btn btn-primario" id="salvar-entrega" disabled={salvando || !mudou}
                      aria-busy={salvando} onClick={() => void salvar()}>
                {salvando ? "Salvando…" : "Salvar tabela de entrega"}
              </button>
              {mudou && <span className="text-[13px] text-suave">Há mudanças não salvas.</span>}
            </div>
          )}
        </div>
      )}
    </Cartao>
  );
}

function CidadeNaTabela({ c, podeEditar, mudar, tirar }: {
  c: CidadeDaTabela; podeEditar: boolean; mudar: (c: CidadeDaTabela) => void; tirar: () => void;
}) {
  const [bairros, setBairros] = useState<Bairro[] | null>(null);
  const [filtro, setFiltro] = useState("");
  useEffect(() => { bairrosDaCidade(c.id_cidade).then(setBairros).catch(() => setBairros([])); }, [c.id_cidade]);
  const semAcento = (s: string) => s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
  const sugestoes = useMemo(() => {
    const f = semAcento(filtro.trim());
    if (!f || !bairros) return [];
    const ja = new Set(c.bairros.map((b) => b.id_bairro));
    return bairros.filter((b) => !ja.has(b.id) && semAcento(b.nome).includes(f)).slice(0, 8);
  }, [filtro, bairros, c.bairros]);
  const exato = bairros?.some((b) => semAcento(b.nome) === semAcento(filtro.trim()));

  const porBairro = (id: number | null, nome: string) => {
    mudar({ ...c, bairros: [...c.bairros, { id_bairro: id, nome, valor: c.valor }] });
    setFiltro("");
  };

  return (
    <div className="rounded-2xl border border-linha p-4" data-cidade={c.id_cidade}>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <span className="text-[16px] font-semibold">{c.nome}</span> <span className="text-suave">/{c.uf}</span>
        </div>
        <div className="flex items-end gap-3">
          <label className="block w-[150px]">
            <span className="rotulo-campo">Valor padrão</span>
            <CampoMoeda valor={numeroParaMoeda(c.valor)} desabilitado={!podeEditar}
                        aoMudar={(v) => mudar({ ...c, valor: moedaParaNumero(v) ?? 0 })} />
          </label>
          {podeEditar && <button type="button" className="link-acao-erro mb-2" onClick={tirar}>tirar cidade</button>}
        </div>
      </div>

      <div className="mt-4">
        <span className="rotulo-campo">Bairros com valor próprio</span>
        {c.bairros.length === 0 && <p className="mt-1 text-[13px] text-suave">Nenhum — todos os bairros pagam o padrão.</p>}
        <ul className="mt-2 flex flex-col gap-2">
          {c.bairros.map((b, i) => (
            <li key={`${b.id_bairro ?? b.nome}-${i}`} className="flex items-center justify-between gap-3">
              <span>{b.nome}{!b.id_bairro && <span className="ml-1 text-[12px] text-suave">(novo)</span>}</span>
              <span className="flex items-center gap-3">
                <span className="w-[130px]">
                  <CampoMoeda valor={numeroParaMoeda(b.valor)} desabilitado={!podeEditar}
                              aoMudar={(v) => mudar({ ...c, bairros: c.bairros.map((x, j) =>
                                j === i ? { ...x, valor: moedaParaNumero(v) ?? 0 } : x) })} />
                </span>
                {podeEditar && (
                  <button type="button" className="link-acao-erro"
                          onClick={() => mudar({ ...c, bairros: c.bairros.filter((_, j) => j !== i) })}>tirar</button>
                )}
              </span>
            </li>
          ))}
        </ul>
        {podeEditar && (
          <div className="relative mt-3 max-w-[360px]">
            <input className="campo" placeholder={bairros ? `bairro de ${c.nome} (${bairros.length} na lista)` : "carregando bairros…"}
                   value={filtro} onChange={(e) => setFiltro(e.target.value)} autoComplete="off" />
            {(sugestoes.length > 0 || (filtro.trim().length >= 3 && !exato)) && (
              <ul className="absolute z-10 mt-1 max-h-56 w-full overflow-auto rounded-xl border border-linha bg-superficie shadow-lg">
                {sugestoes.map((b) => (
                  <li key={b.id}>
                    <button type="button" className="w-full px-3 py-2 text-left hover:bg-erva-claro"
                            onClick={() => porBairro(b.id, b.nome)}>{b.nome}</button>
                  </li>
                ))}
                {filtro.trim().length >= 3 && !exato && (
                  <li>
                    <button type="button" className="w-full px-3 py-2 text-left text-erva hover:bg-erva-claro"
                            onClick={() => porBairro(null, filtro.trim())}>
                      Acrescentar “{filtro.trim()}” (não está na lista oficial)
                    </button>
                  </li>
                )}
              </ul>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
