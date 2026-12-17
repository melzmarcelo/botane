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
import { useParteQueGrava } from "@/components/partes-que-gravam";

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

  async function salvar(): Promise<boolean> {
    if (!cidades) return true;
    setSalvando(true);
    try {
      const r = await salvarTabela(idProduto, cidades);
      setCidades(r.cidades);
      setMudou(false);
      aviso.sucesso(r.message);
      return true;
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível salvar a tabela");
      return false;
    } finally {
      setSalvando(false);
    }
  }

  // 🔑 1.5.09: na tela do produto, quem grava é o Salvar do rodapé.
  const pelaTela = useParteQueGrava("entrega", mudou, salvar);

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

          {podeEditar && !pelaTela && (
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

/** A chave de um bairro na tabela: o id da lista, ou o nome (bairro novo, ainda sem id). */
const chaveDoBairro = (b: { id_bairro?: number | null; nome: string }) => (b.id_bairro ? `id:${b.id_bairro}` : `nome:${b.nome}`);

/**
 * 🔑 Uma cidade da tabela, com TODOS os bairros dela em lista (07/12/2026, pedido do dono: "se tiver muitos bairros
 * isto fica demorado. Pode ter algo se selecionar vários bairros e adicionar o valor para todo este grupo"). Marca
 * quantos quiser (ou "todos os mostrados" depois de filtrar), digita o valor e aplica ao grupo; ou devolve os marcados
 * ao padrão da cidade.
 */
function CidadeNaTabela({ c, podeEditar, mudar, tirar }: {
  c: CidadeDaTabela; podeEditar: boolean; mudar: (c: CidadeDaTabela) => void; tirar: () => void;
}) {
  const [bairros, setBairros] = useState<Bairro[] | null>(null);
  const [filtro, setFiltro] = useState("");
  const [marcados, setMarcados] = useState<Set<string>>(new Set());
  const [valorGrupo, setValorGrupo] = useState("");
  const [aberta, setAberta] = useState(c.bairros.length > 0);
  const [novoNome, setNovoNome] = useState("");
  useEffect(() => { bairrosDaCidade(c.id_cidade).then(setBairros).catch(() => setBairros([])); }, [c.id_cidade]);
  const semAcento = (s: string) => s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();

  // A lista inteira: os bairros da cidade + os novos que só existem na tabela (digitados agora).
  const linhas = useMemo(() => {
    const naTabela = new Map(c.bairros.map((b) => [chaveDoBairro(b), b]));
    const todas = (bairros ?? []).map((b) => {
      const t = naTabela.get(`id:${b.id}`);
      return { chave: `id:${b.id}`, id_bairro: b.id as number | null, nome: b.nome, valor: t ? t.valor : null };
    });
    for (const b of c.bairros) {
      if (!b.id_bairro || !(bairros ?? []).some((x) => x.id === b.id_bairro)) {
        todas.push({ chave: chaveDoBairro(b), id_bairro: b.id_bairro ?? null, nome: b.nome, valor: b.valor });
      }
    }
    return todas.sort((a, b) => semAcento(a.nome).localeCompare(semAcento(b.nome)));
  }, [bairros, c.bairros]);
  const f = semAcento(filtro.trim());
  const mostradas = f ? linhas.filter((l) => semAcento(l.nome).includes(f)) : linhas;
  const comValor = linhas.filter((l) => l.valor !== null).length;

  const alternar = (k: string) => setMarcados((m) => { const n = new Set(m); if (n.has(k)) n.delete(k); else n.add(k); return n; });
  const marcarMostradas = () => setMarcados((m) => new Set([...m, ...mostradas.map((l) => l.chave)]));

  function aplicarAoGrupo() {
    const valor = moedaParaNumero(valorGrupo);
    if (valor === null || !marcados.size) return;
    const fica = c.bairros.filter((b) => !marcados.has(chaveDoBairro(b)));
    const novos = linhas.filter((l) => marcados.has(l.chave))
      .map((l) => ({ id_bairro: l.id_bairro, nome: l.nome, valor }));
    mudar({ ...c, bairros: [...fica, ...novos] });
    setMarcados(new Set());
  }
  function voltarAoPadrao() {
    mudar({ ...c, bairros: c.bairros.filter((b) => !marcados.has(chaveDoBairro(b))) });
    setMarcados(new Set());
  }
  function acrescentarNovo() {
    const nome = novoNome.trim();
    if (nome.length < 2) return;
    const existe = linhas.find((l) => semAcento(l.nome) === semAcento(nome));
    if (existe) { setFiltro(nome); setMarcados(new Set([existe.chave])); setNovoNome(""); return; }
    mudar({ ...c, bairros: [...c.bairros, { id_bairro: null, nome, valor: c.valor }] });
    setNovoNome("");
  }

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
        <button type="button" className="link-acao" onClick={() => setAberta(!aberta)} aria-expanded={aberta}>
          {aberta ? "▾" : "▸"} Bairros — {comValor ? `${comValor} com valor próprio` : "todos pagam o padrão"}
          {bairros ? ` · ${linhas.length} na lista` : ""}
        </button>
        {aberta && (
          <div className="mt-3 flex flex-col gap-3">
            <div className="flex flex-wrap items-end gap-3">
              <label className="block min-w-[200px] flex-1">
                <span className="rotulo-campo">Filtrar bairros</span>
                <input className="campo mt-1.5" placeholder="parte do nome" value={filtro}
                       onChange={(e) => setFiltro(e.target.value)} autoComplete="off" />
              </label>
              {podeEditar && (
                <button type="button" className="btn btn-secundario" onClick={marcarMostradas}>
                  Marcar {f ? "os mostrados" : "todos"} ({mostradas.length})
                </button>
              )}
            </div>

            {podeEditar && marcados.size > 0 && (
              <div className="flex flex-wrap items-end gap-3 rounded-xl bg-erva-claro p-3" data-grupo-entrega>
                <span className="self-center text-[14px] font-semibold">{marcados.size} marcado(s)</span>
                <label className="block w-[150px]">
                  <span className="rotulo-campo">Valor para o grupo</span>
                  <CampoMoeda valor={valorGrupo} aoMudar={setValorGrupo} />
                </label>
                <button type="button" className="btn btn-primario" disabled={moedaParaNumero(valorGrupo) === null}
                        onClick={aplicarAoGrupo}>Aplicar aos {marcados.size}</button>
                <button type="button" className="btn btn-secundario" onClick={voltarAoPadrao}>Voltar ao padrão</button>
                <button type="button" className="link-acao" onClick={() => setMarcados(new Set())}>desmarcar</button>
              </div>
            )}

            {!bairros ? <Carregando /> : (
              <ul className="max-h-[360px] overflow-auto rounded-xl border border-linha">
                {mostradas.map((l) => (
                  <li key={l.chave} className="flex items-center justify-between gap-3 border-b border-linha px-3 py-2 last:border-0">
                    <label className="flex flex-1 cursor-pointer items-center gap-2.5">
                      {podeEditar && (
                        <input type="checkbox" checked={marcados.has(l.chave)} onChange={() => alternar(l.chave)} />
                      )}
                      <span>{l.nome}{!l.id_bairro && <span className="ml-1 text-[12px] text-suave">(novo)</span>}</span>
                    </label>
                    <span className={`mono text-[13.5px] ${l.valor === null ? "text-suave" : "font-semibold"}`}>
                      {l.valor === null ? `padrão (${numeroParaMoeda(c.valor)})` : `R$ ${numeroParaMoeda(l.valor)}`}
                    </span>
                  </li>
                ))}
                {!mostradas.length && <li className="px-3 py-3 text-[13px] text-suave">Nenhum bairro com esse nome.</li>}
              </ul>
            )}

            {podeEditar && (
              <div className="flex flex-wrap items-end gap-3">
                <label className="block min-w-[220px] flex-1">
                  <span className="rotulo-campo">Bairro que não está na lista</span>
                  <input className="campo mt-1.5" value={novoNome} maxLength={100} placeholder="nome do bairro"
                         onChange={(e) => setNovoNome(e.target.value)} />
                </label>
                <button type="button" className="btn btn-secundario" disabled={novoNome.trim().length < 2}
                        onClick={acrescentarNovo}>Acrescentar</button>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
