"use client";

import { useCallback, useEffect, useState } from "react";

import CabecalhoTela from "@/components/cabecalho-tela";
import { useAviso } from "@/components/aviso-flutuante";
import { Aviso, Carregando, Cartao, Etiqueta, Vazio } from "@/components/ui";
import { reais } from "@/lib/cadastros";
import { useEstadoNaUrl } from "@/lib/estado-na-url";
import {
  lerModelosPdv, modelosPdv, puxarRecursoPdv, quandoPdv, registrosPdv, visaoPdv,
  type ModeloPdv, type RecursoPdv, type RegistrosPdv,
} from "@/lib/pdv-espelho";
import { useSessao } from "@/lib/sessao";
import CategoriasPdv from "./categorias-pdv";
import PerfisTributarios from "./perfis-tributarios";
import PreparoEnvio from "./preparo-envio";
import ModificadoresPdv from "./modificadores";

/**
 * O menu PDV (migração 225, 15/12/2026). 🔑 Pedido do dono: *"a ponte entre o botane e o pdv … todo o cadastro de
 * operação, financeiro, preço e impostos e cadastros que serão utilizados no produto … somente para leitura e ter
 * tudo centralizado … tentar manter tudo igual em ambos os sistemas"*.
 * ⚠️ SÓ LEITURA no PDV: "Puxar" lê lá e guarda aqui. A exportação continua desligada.
 */
const ABAS = [
  { id: "visao", nome: "Visão geral" },
  { id: "categorias", nome: "Categorias" },
  { id: "produto", nome: "Cadastros do produto" },
  { id: "preco", nome: "Preço e impostos" },
  { id: "perfis", nome: "Grupos tributários" },
  { id: "preparo", nome: "Preparo do envio" },
  { id: "modificadores", nome: "Modificadores" },
  { id: "financeiro", nome: "Financeiro" },
  { id: "operacao", nome: "Operação" },
  { id: "modelos", nome: "Campos da API" },
] as const;

export default function PdvPage() {
  const { pode } = useSessao();
  const aviso = useAviso();
  const podePuxar = pode("integracao.pdv") || pode("admin.integracoes");
  const [aba, setAba] = useEstadoNaUrl<string>("aba", "visao");
  const [recursos, setRecursos] = useState<RecursoPdv[] | null>(null);
  const [pdvNaLoja, setPdvNaLoja] = useState(true);
  const [erro, setErro] = useState("");
  const [puxando, setPuxando] = useState<string | null>(null);

  const carregar = useCallback(async () => {
    try {
      const r = await visaoPdv();
      setRecursos(r.recursos);
      setPdvNaLoja(r.pdv_na_loja);
      setErro("");
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Falha ao carregar");
    }
  }, []);
  useEffect(() => { void carregar(); }, [carregar]);

  async function puxar(lista: RecursoPdv[]) {
    let ok = 0, falhas = 0;
    for (const r of lista) {
      setPuxando(r.recurso);
      try {
        const x = await puxarRecursoPdv(r.recurso);
        if (x.erro) falhas++; else ok++;
      } catch (e) {
        falhas++;
        if (lista.length === 1) aviso.erro(e instanceof Error ? e.message : "Não foi possível falar com o PDV");
      }
    }
    setPuxando(null);
    await carregar();
    if (lista.length > 1 || ok) {
      const msg = `${ok} ${ok === 1 ? "cadastro puxado" : "cadastros puxados"}${falhas ? `, ${falhas} com erro` : ""}.`;
      if (falhas) aviso.erro(msg); else aviso.sucesso(msg);
    }
  }

  return (
    <div className="flex flex-col gap-5">
      <CabecalhoTela
        caminho="PDV"
        titulo="Ponte com o PDV"
        explica={<>Os cadastros do PDV, lidos de lá e guardados aqui: o que o produto usa, preço e impostos, financeiro
          e operação. <b className="font-semibold text-tinta">Só leitura</b> — nada é enviado ao PDV. Serve para ter tudo
          num lugar e conferir que os dois sistemas estão iguais antes de um dia ligar a exportação.</>}
        acoes={podePuxar && aba === "visao" && recursos ? (
          <button type="button" className="btn btn-primario" id="pdv-puxar-tudo" disabled={!!puxando || !pdvNaLoja}
                  onClick={() => void puxar(recursos)}>
            {puxando ? "Puxando…" : "Puxar tudo do PDV"}
          </button>
        ) : undefined}
      />
      {erro && <Aviso tipo="erro">{erro}</Aviso>}
      {!pdvNaLoja && (
        <Aviso tipo="info">O PDV não está configurado na loja escolhida. Para puxar, escolha a loja que tem o PDV
          ligado (Integrações ▸ PDV). O que já foi puxado continua visível.</Aviso>
      )}
      <nav className="flex flex-wrap gap-1 border-b border-linha">
        {ABAS.map((a) => (
          <button key={a.id} type="button" onClick={() => setAba(a.id)} id={`pdv-aba-${a.id}`}
                  className={`-mb-px border-b-2 px-3 py-2 text-[14.5px] ${aba === a.id
                    ? "border-erva font-semibold text-erva" : "border-transparent text-suave hover:text-tinta"}`}>
            {a.nome}
          </button>
        ))}
      </nav>

      {aba === "visao" && (
        !recursos ? <Carregando /> : (
          <Cartao titulo="Cadastros do PDV">
            <div className="overflow-x-auto">
              <table className="tabela" id="pdv-visao">
                <thead><tr><th>Cadastro</th><th>Área</th><th className="num">Registros</th>
                  <th className="num">Campos</th><th>Puxado em</th><th /></tr></thead>
                <tbody>
                  {recursos.map((r) => (
                    <tr key={r.recurso} data-recurso={r.recurso}>
                      <td>
                        <button type="button" className="link-registro text-left" onClick={() => setAba(r.grupo)}>
                          {r.titulo}
                        </button>
                        <span className="block text-[12.5px] text-suave">{r.explica}</span>
                        {r.erro && <span className="block text-[12.5px] text-alerta">O PDV recusou: {r.erro}</span>}
                      </td>
                      <td>{r.grupo_nome}{r.escopo === "filial" && <span className="text-suave"> · por loja</span>}</td>
                      <td className="num">{r.registros ?? "—"}</td>
                      <td className="num">{r.campos ?? "—"}</td>
                      <td>{quandoPdv(r.puxado_em)}</td>
                      <td>
                        {podePuxar && (
                          <button type="button" className="btn btn-secundario" disabled={!!puxando || !pdvNaLoja}
                                  onClick={() => void puxar([r])}>
                            {puxando === r.recurso ? "Puxando…" : "Puxar"}
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Cartao>
        )
      )}

      {aba === "categorias" && (
        <Cartao titulo="Categorias do PDV">
          <p className="mb-3 max-w-2xl text-[14px] text-suave">Os grupos do cardápio do PDV, diferentes das categorias
            daqui. Cada produto aponta para o seu no campo Categoria do PDV, ligado pelo código do PDV.</p>
          <CategoriasPdv />
        </Cartao>
      )}

      {aba === "perfis" && (
        <Cartao titulo="Grupos tributários">
          <PerfisTributarios podeMontar={podePuxar} />
        </Cartao>
      )}

      {aba === "preparo" && <PreparoEnvio podeGravar={podePuxar} />}
      {aba === "modificadores" && (
        <Cartao titulo="Modificadores × adicionais"><ModificadoresPdv podeImportar={podePuxar} /></Cartao>
      )}

      {recursos && ["produto", "preco", "financeiro", "operacao"].includes(aba) && (
        <Grupo recursos={recursos.filter((r) => r.grupo === aba)} podePuxar={podePuxar && pdvNaLoja}
               puxando={puxando} aoPuxar={(r) => puxar([r])} />
      )}

      {aba === "modelos" && <Modelos podeLer={podePuxar && pdvNaLoja} />}
    </div>
  );
}

function Grupo({ recursos, podePuxar, puxando, aoPuxar }: {
  recursos: RecursoPdv[]; podePuxar: boolean; puxando: string | null; aoPuxar: (r: RecursoPdv) => Promise<void>;
}) {
  const [escolhido, setEscolhido] = useEstadoNaUrl<string>("cadastro", "");
  const atual = recursos.find((r) => r.recurso === escolhido) ?? recursos[0];
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap gap-2">
        {recursos.map((r) => (
          <button key={r.recurso} type="button" onClick={() => setEscolhido(r.recurso)}
                  className={`btn ${r.recurso === atual.recurso ? "btn-primario" : "btn-secundario"}`}>
            {r.titulo}{r.registros != null && <span className="ml-1 opacity-70">({r.registros})</span>}
          </button>
        ))}
      </div>
      <Registros key={atual.recurso + (atual.puxado_em ?? "")} recurso={atual} podePuxar={podePuxar}
                 puxando={puxando === atual.recurso} aoPuxar={() => aoPuxar(atual)} />
    </div>
  );
}

const FIXAS = new Set(["codigo", "nome", "descr", "descricao", "descricaoDetalhada"]);

function Registros({ recurso, podePuxar, puxando, aoPuxar }: {
  recurso: RecursoPdv; podePuxar: boolean; puxando: boolean; aoPuxar: () => Promise<void>;
}) {
  const [dados, setDados] = useState<RegistrosPdv | null>(null);
  const [busca, setBusca] = useState("");
  const [soDif, setSoDif] = useState(false);
  const [pagina, setPagina] = useState(0);
  const [aberto, setAberto] = useState<string | null>(null);
  const [verCampos, setVerCampos] = useState(false);
  const [erro, setErro] = useState("");
  const preco = recurso.recurso === "tabelapreco";

  useEffect(() => {
    let vivo = true;
    registrosPdv(recurso.recurso, { busca, soDiferentes: soDif, deslocamento: pagina * 100 })
      .then((r) => { if (vivo) { setDados(r); setErro(""); } })
      .catch((e) => vivo && setErro(e instanceof Error ? e.message : "Falha ao carregar"));
    return () => { vivo = false; };
  }, [recurso.recurso, busca, soDif, pagina]);

  // As colunas: os campos mais preenchidos (o raio-X), sem os que já vão em Código/Nome.
  const colunas = dados ? Object.entries(dados.campos)
    .filter(([k, c]) => !FIXAS.has(k) && c.preenchidos > 0 && (c.tipo !== "dict" && c.tipo !== "list"))
    .sort((a, b) => b[1].preenchidos - a[1].preenchidos).slice(0, preco ? 4 : 6).map(([k]) => k) : [];
  const total = dados?.total ?? 0;

  return (
    <Cartao titulo={recurso.titulo}>
      <div className="flex flex-col gap-3">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <p className="max-w-2xl text-[14px] text-suave">
            {recurso.explica} {recurso.escopo === "filial" ? "Por loja (a do seletor)." : "Vale para a conta inteira do PDV."}
            {" "}Puxado em {quandoPdv(dados?.puxado_em ?? recurso.puxado_em)}.
          </p>
          <div className="flex gap-2">
            {dados && Object.keys(dados.campos).length > 0 && (
              <button type="button" className="btn btn-secundario" onClick={() => setVerCampos((v) => !v)}>
                {verCampos ? "Ver registros" : `Campos (${Object.keys(dados.campos).length})`}
              </button>
            )}
            {podePuxar && (
              <button type="button" className="btn btn-primario" disabled={puxando} onClick={() => void aoPuxar()}>
                {puxando ? "Puxando…" : "Puxar do PDV"}
              </button>
            )}
          </div>
        </div>
        {(dados?.erro || erro) && <Aviso tipo="erro">{dados?.erro ? `O PDV recusou: ${dados.erro}` : erro}</Aviso>}

        {verCampos && dados ? (
          <div className="overflow-x-auto">
            <table className="tabela" id="pdv-campos">
              <thead><tr><th>Campo no PDV</th><th className="num">Preenchido</th><th className="num">Zerado/não</th>
                <th className="num">Valores diferentes</th><th>Exemplo</th></tr></thead>
              <tbody>
                {Object.entries(dados.campos).sort((a, b) => b[1].preenchidos - a[1].preenchidos).map(([k, c]) => (
                  <tr key={k} className={c.preenchidos ? "" : "opacity-60"}>
                    <td className="mono">{k}</td>
                    <td className="num">{c.preenchidos}</td>
                    <td className="num">{c.zerados}</td>
                    <td className="num">{c.distintos > 50 ? "50+" : c.distintos}</td>
                    <td className="max-w-[28ch] truncate" title={c.exemplo ?? undefined}>{c.exemplo ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <>
            <div className="flex flex-wrap items-end gap-4">
              <label className="flex max-w-sm flex-col gap-1">
                <span className="rotulo-campo">Buscar</span>
                <input className="campo" value={busca} placeholder="Nome ou código"
                       onChange={(e) => { setBusca(e.target.value); setPagina(0); }} />
              </label>
              {preco && (
                <label className="flex items-center gap-2 pb-2 text-[14px] text-suave">
                  <input type="checkbox" checked={soDif} onChange={(e) => { setSoDif(e.target.checked); setPagina(0); }} />
                  só onde o preço difere do Botané
                </label>
              )}
            </div>
            {!dados ? <Carregando /> : !dados.itens.length ? (
              <Vazio>{dados.puxado_em ? "Nada encontrado." : "Ainda não foi puxado do PDV."}</Vazio>
            ) : (
              <div className="overflow-x-auto">
                <table className="tabela" id="pdv-registros">
                  <thead>
                    <tr>
                      <th>Código</th><th>Nome</th>
                      {preco && <><th className="num">Preço no PDV</th><th className="num">Preço no Botané</th></>}
                      {colunas.map((c) => <th key={c} className="mono text-[12.5px]">{c}</th>)}
                      <th>Situação</th>
                    </tr>
                  </thead>
                  <tbody>
                    {dados.itens.map((r) => (
                      <FragmentoLinha key={r.codigo} r={r} preco={preco} colunas={colunas}
                                      aberto={aberto === r.codigo}
                                      alternar={() => setAberto((a) => (a === r.codigo ? null : r.codigo))} />
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {total > 100 && (
              <div className="flex items-center gap-3 text-[14px] text-suave">
                <button type="button" className="btn btn-secundario" disabled={pagina === 0}
                        onClick={() => setPagina((p) => p - 1)}>Anterior</button>
                {pagina * 100 + 1}–{Math.min(total, (pagina + 1) * 100)} de {total}
                <button type="button" className="btn btn-secundario" disabled={(pagina + 1) * 100 >= total}
                        onClick={() => setPagina((p) => p + 1)}>Próxima</button>
              </div>
            )}
          </>
        )}
      </div>
    </Cartao>
  );
}

function mostrar(v: unknown): string {
  if (v === null || v === undefined || v === "") return "—";
  if (typeof v === "boolean") return v ? "sim" : "não";
  if (typeof v === "object") return JSON.stringify(v);
  return String(v);
}

function FragmentoLinha({ r, preco, colunas, aberto, alternar }: {
  r: RegistrosPdv["itens"][number]; preco: boolean; colunas: string[]; aberto: boolean; alternar: () => void;
}) {
  const span = 3 + colunas.length + (preco ? 2 : 0);
  return (
    <>
      <tr className="cursor-pointer" onClick={alternar} data-codigo={r.codigo}>
        <td className="num">{r.codigo}</td>
        <td className="font-semibold">{r.nome ?? "—"}</td>
        {preco && (
          <>
            <td className="num">{r.dados.valor != null ? reais(Number(r.dados.valor)) : "—"}</td>
            <td className="num">
              {r.id_produto == null ? <span className="text-suave">sem vínculo</span>
                : r.preco_botane == null ? <span className="text-suave">sem preço</span>
                : <span className={r.diferente ? "font-semibold text-alerta" : ""}>{reais(Number(r.preco_botane))}</span>}
            </td>
          </>
        )}
        {colunas.map((c) => <td key={c} className="max-w-[18ch] truncate">{mostrar(r.dados[c])}</td>)}
        <td>{r.ativo == null ? "—" : r.ativo ? <Etiqueta cor="erva">Ativo</Etiqueta> : <Etiqueta>Inativo</Etiqueta>}</td>
      </tr>
      {aberto && (
        <tr>
          <td colSpan={span} className="bg-fundo">
            <dl className="grid grid-cols-1 gap-x-6 gap-y-1 text-[13px] sm:grid-cols-2 lg:grid-cols-3">
              {Object.entries(r.dados).map(([k, v]) => (
                <div key={k} className="flex gap-2 break-all">
                  <dt className="mono shrink-0 text-suave">{k}</dt><dd>{mostrar(v)}</dd>
                </div>
              ))}
            </dl>
          </td>
        </tr>
      )}
    </>
  );
}

function Modelos({ podeLer }: { podeLer: boolean }) {
  const aviso = useAviso();
  const [itens, setItens] = useState<ModeloPdv[] | null>(null);
  const [rotas, setRotas] = useState<string[]>([]);
  const [lendo, setLendo] = useState<string | null>(null);
  const [aberta, setAberta] = useState<string | null>(null);

  const carregar = useCallback(async () => {
    const r = await modelosPdv();
    setItens(r.itens);
    setRotas(r.rotas);
  }, []);
  useEffect(() => { void carregar().catch(() => setItens([])); }, [carregar]);

  async function ler() {
    let inicio: number | null = 0, lidas = 0, erros = 0;
    try {
      while (inicio !== null) {
        setLendo(`${inicio} de ${rotas.length || "…"}`);
        const r: Awaited<ReturnType<typeof lerModelosPdv>> = await lerModelosPdv(inicio);
        lidas += r.lidas; erros += r.erros; inicio = r.proximo;
      }
      aviso.sucesso(`${lidas} rotas lidas${erros ? `, ${erros} com erro` : ""}.`);
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível ler a ajuda do PDV");
    } finally {
      setLendo(null);
      await carregar();
    }
  }

  return (
    <Cartao titulo="Campos da API do PDV">
      <div className="flex flex-col gap-3">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <p className="max-w-2xl text-[14px] text-suave">O que a API do PDV diz de cada cadastro: os campos, o tipo,
            a descrição e quais são obrigatórios — inclusive nas gravações (é o que um envio futuro precisa mandar).
            Lido das páginas de ajuda da própria API, só leitura.</p>
          {podeLer && (
            <button type="button" className="btn btn-primario" disabled={!!lendo} onClick={() => void ler()}>
              {lendo ? `Lendo… ${lendo}` : "Ler da API"}
            </button>
          )}
        </div>
        {!itens ? <Carregando /> : !itens.length ? <Vazio>Ainda não foi lido.</Vazio> : (
          <ul className="flex flex-col divide-y divide-linha">
            {itens.map((m) => {
              const secoes = Object.entries(m.campos.secoes ?? {});
              const n = secoes.reduce((s, [, cs]) => s + cs.length, 0);
              return (
                <li key={m.rota} className="py-2">
                  <button type="button" className="flex w-full items-center justify-between text-left"
                          onClick={() => setAberta((a) => (a === m.rota ? null : m.rota))}>
                    <span className="mono text-[14px]">{m.rota.replace(/-/g, " ").replace(/^(\w+) /, "$1  ")}</span>
                    <span className="text-[13px] text-suave">{m.erro ? `erro: ${m.erro}` : `${n} campos`}</span>
                  </button>
                  {aberta === m.rota && (
                    <div className="mt-2 flex flex-col gap-3">
                      {[...secoes, ...Object.entries(m.campos.submodelos ?? {}).map(([k, v]) => [`Modelo ${k}`, v] as const)]
                        .filter(([, cs]) => cs.length).map(([s, cs]) => (
                          <div key={s} className="overflow-x-auto">
                            <p className="mb-1 text-[13px] font-semibold">{s}</p>
                            <table className="tabela">
                              <thead><tr><th>Campo</th><th>Tipo</th><th>Descrição</th><th>Obs.</th></tr></thead>
                              <tbody>
                                {cs.map((c, i) => (
                                  <tr key={c.nome + i}>
                                    <td className="mono">{c.nome}</td><td>{c.tipo}</td><td>{c.descricao}</td>
                                    <td className={/required/i.test(c.info) ? "font-semibold text-alerta" : ""}>
                                      {/required/i.test(c.info) ? "obrigatório" : c.info}
                                    </td>
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          </div>
                        ))}
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </Cartao>
  );
}
