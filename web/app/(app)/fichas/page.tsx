"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import { Paginacao, usePaginacao } from "@/components/paginacao";
import { useSessao } from "@/lib/sessao";
import { ProdutoResumo, reais } from "@/lib/cadastros";
import { Aviso, Carregando, Cartao, Etiqueta, Vazio } from "@/components/ui";
import { useEstadoNaUrl } from "@/lib/estado-na-url";

import { concorda, custo, plural } from "@/lib/numeros";
import ExplicaTela from "@/components/explica-tela";
import { useAviso } from "@/components/aviso-flutuante";
import { baixarLivroDeFichas } from "@/lib/fichas";
import BotaoExportar from "@/components/exportar";
import { BotaoColunas, type ColunaGrade, DensidadeGrade, useGrade, VisoesDaGrade } from "@/components/grade-configuravel";

type Ficha = {
  id: number;
  id_produto: number;
  produto: string;
  codigo: string;
  versao: number;
  /** Quantas versões este produto tem. A lista mostra UMA linha por produto. */
  versoes: number;
  status: string;
  rendimento_qtd: number;
  rendimento_um: string | null;
  porcoes: number;
  itens: number;
  custo_total: number | null;
  custo_por_porcao: number | null;
  custo_completo: boolean | null;
};

const CORES: Record<string, "erva" | "alerta" | "neutro"> = {
  HOMOLOGADA: "erva",
  RASCUNHO: "alerta",
  ARQUIVADA: "neutro",
};

export default function PaginaFichas() {
  const { pode } = useSessao();
  const podeEditar = pode("fichas.editar");
  const veCusto = pode("fichas.custos");

  const [lista, setLista] = useState<Ficha[] | null>(null);
  const [semFicha, setSemFicha] = useState<ProdutoResumo[]>([]);
  const [totalSemFicha, setTotalSemFicha] = useState(0);
  const [busca, setBusca] = useEstadoNaUrl<string>("busca", "");
  const [status, setStatus] = useEstadoNaUrl<string>("status", "");
  const [erro, setErro] = useState("");
  const [baixandoLivro, setBaixandoLivro] = useState(false);
  const aviso = useAviso();
  const pag = usePaginacao("fichas", { filtros: [busca, status] });
  // 🔑 Grid configurável (layout novo, 05/11/2026). As colunas de custo só existem para quem vê custo.
  const colunas = useMemo<ColunaGrade[]>(() => [
    { chave: "produto", rotulo: "Produto", fixa: true },
    { chave: "versao", rotulo: "Versão" },
    { chave: "situacao", rotulo: "Situação" },
    { chave: "itens", rotulo: "Itens" },
    { chave: "rendimento", rotulo: "Rendimento" },
    ...(veCusto ? [{ chave: "custo_total", rotulo: "Custo total" }, { chave: "por_porcao", rotulo: "Por porção" }] : []),
  ], [veCusto]);
  const g = useGrade("fichas", colunas);

  const carregar = useCallback(async () => {
    // ⚠️ Espera a preferencia de "por pagina" ser resolvida: buscar antes
    // dispara a busca com o tamanho errado, e a resposta atrasada dela
    // sobrescreve a certa -- era o "seletor em 100, lista com 20".
    if (!pag.pronto) return;
    const q = new URLSearchParams(pag.parametros);
    if (busca.trim()) q.set("busca", busca.trim());
    if (status) q.set("status", status);
    // 🔑 **Uma linha por PRODUTO** (13/09/2026, relato do dono: *"quando sai uma
    // nova versão, parece que há dois produtos na lista"*). A ficha é versionada e
    // esta lista mostrava uma linha por versão — o mesmo bolo duas vezes.
    // ⚠️ A linha que aparece é a que VALE: homologada vigente; sem ela, a maior
    // versão. É a mesma escolha que a produção faz, e outra aqui faria a lista
    // mostrar uma versão e a produção consumir outra.
    // ⚠️ As demais não somem: a ficha tem um seletor de versão dentro dela.
    q.set("agrupar", "true");
    try {
      const fichas = await api.listar<Ficha>(`/fichas?${q}`);
      setLista(fichas.itens);
      pag.setTotal(fichas.total);
      // Produzido sem ficha nenhuma: é a fila de trabalho da cozinha. ⚠️ Quem
      // responde é o SERVIDOR (`sem_ficha=true`): comparar com as fichas desta
      // PÁGINA acusaria como sem ficha todo produto cuja ficha está na próxima.
      // ⚠️ **O total vem do cabeçalho X-Total, não do tamanho da lista** (auditoria de
      // 29/10/2026): pedia-se `limite=100` e a faixa contava a lista — "100 produtos sem
      // ficha" quando eram 714. Agora vêm só os quatro nomes que a faixa mostra.
      const sem = await api.listar<ProdutoResumo>("/produtos?tipo=PRODUZIDO&sem_ficha=true&limite=4");
      setSemFicha(sem.itens);
      setTotalSemFicha(sem.total ?? sem.itens.length);
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Falha ao carregar");
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pag.pronto, busca, status, pag.offset, pag.porPagina]);

  useEffect(() => {
    const t = setTimeout(() => void carregar(), busca ? 300 : 0);
    return () => clearTimeout(t);
  }, [carregar, busca]);

  return (
    <div className="flex flex-col gap-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="rotulo">Cadastros</p>
          <h1 className="mt-1 text-[26px] font-bold tracking-tight sm:text-[30px]">
            Fichas técnicas
          </h1>
          <ExplicaTela>
            A receita de cada prato e o que ela custa por porção. Um preparo pode entrar em
            outro — o molho tem ficha própria e o custo dele desce sozinho para os pratos que
            o usam.
          </ExplicaTela>
        </div>
        <div className="flex flex-wrap gap-2">
          {/* 🔑 A LISTA das fichas, uma por linha, com a situação (26/10/2026, pedido
              do dono) — o índice do livro abaixo. Leva a busca e a situação da tela. */}
          <BotaoExportar
            relatorio="fichas"
            rotulo="Lista de fichas"
            iniciais={{
              ...(busca.trim() ? { busca: busca.trim() } : {}),
              ...(status ? { situacao_ficha: [status] } : {}),
            }}
          />
          {/* 🔑 Todas as fichas num PDF, uma por página, para o fichário da cozinha
              (23/10/2026). */}
          <button
            id="fichas-livro"
            className="btn btn-secundario"
            disabled={baixandoLivro}
            onClick={async () => {
              setBaixandoLivro(true);
              try {
                await baixarLivroDeFichas();
              } catch (e) {
                aviso.erro(e instanceof Error ? e.message : "Não foi possível gerar o livro");
              } finally {
                setBaixandoLivro(false);
              }
            }}
          >
            {baixandoLivro ? "Gerando…" : "Livro de fichas (PDF)"}
          </button>
          {podeEditar && (
            <Link href="/fichas/nova" className="btn btn-primario">
              Nova ficha
            </Link>
          )}
        </div>
      </header>

      {erro && <Aviso tipo="erro">{erro}</Aviso>}

      {!!semFicha.length && podeEditar && (
        <Aviso tipo="info">
          {totalSemFicha.toLocaleString("pt-BR")}{" "}
          {totalSemFicha === 1 ? "produto produzido ainda sem ficha nenhuma" : "produtos produzidos ainda sem ficha nenhuma"}:{" "}
          {semFicha.slice(0, 4).map((p) => p.nome).join(", ")}
          {totalSemFicha > 4 ? "…" : ""}
        </Aviso>
      )}

      <VisoesDaGrade g={g} />

      <Cartao>
        <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
          <label className="min-w-0 flex-1">
            <span className="rotulo-campo">Buscar</span>
            <input
              className="campo mt-1.5"
              placeholder="nome do produto"
              value={busca}
              onChange={(e) => setBusca(e.target.value)}
            />
          </label>
          <label className="sm:w-[200px]">
            <span className="rotulo-campo">Situação</span>
            <select
              className="campo mt-1.5"
              value={status}
              onChange={(e) => setStatus(e.target.value)}
            >
              <option value="">Todas</option>
              <option value="HOMOLOGADA">Homologadas</option>
              <option value="RASCUNHO">Rascunhos</option>
              <option value="ARQUIVADA">Arquivadas</option>
            </select>
          </label>
        </div>
      </Cartao>

      <Cartao titulo={lista ? plural(pag.total, "ficha", "fichas") : "Fichas"}>
        {!lista ? (
          <Carregando />
        ) : !lista.length ? (
          <Vazio>
            Nenhuma ficha ainda.{" "}
            {podeEditar && (
              <Link href="/fichas/nova" className="link-acao">
                criar a primeira
              </Link>
            )}
          </Vazio>
        ) : (
          <>
            <ul className="flex flex-col gap-px bg-linha md:hidden">
              {lista.map((f) => (
                <li key={f.id} className="bg-superficie py-3">
                  <Link href={`/fichas/${f.id}`} className="block">
                    <div className="flex items-start justify-between gap-3">
                      <span className="link-registro">{f.produto}</span>
                      <Etiqueta cor={CORES[f.status]}>{f.status.toLowerCase()}</Etiqueta>
                    </div>
                    <p className="mt-1 text-[13px] text-suave">
                      v{f.versao}
                      {f.versoes > 1 && ` de ${f.versoes}`} · {plural(f.itens, "item", "itens")} · rende{" "}
                      {Number(f.rendimento_qtd)} {f.rendimento_um ?? ""} em{" "}
                      {Number(f.porcoes)} {concorda(Number(f.porcoes), "porção", "porções")}
                    </p>
                    {veCusto && (
                      <p className="mono mt-1 text-[13.5px]">
                        {f.custo_por_porcao !== null ? custo(Number(f.custo_por_porcao)) : "—"}
                        <span className="text-suave"> / porção</span>
                        {f.custo_completo === false && (
                          <span className="ml-2 text-alerta">custo incompleto</span>
                        )}
                      </p>
                    )}
                  </Link>
                </li>
              ))}
            </ul>

            <div className="mb-3 hidden items-center justify-end gap-2 md:flex">
              <DensidadeGrade g={g} />
              <BotaoColunas g={g} />
            </div>
            <div className="hidden grid-rolante md:block">
              <table className={`tabela ${g.compacta ? "tabela-compacta" : ""}`}>
                <thead>
                  <tr>
                    {g.visiveis.map((c) => (
                      <th key={c.chave} className={["itens", "custo_total", "por_porcao"].includes(c.chave) ? "num" : undefined}>{c.rotulo}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {lista.map((f) => (
                    <tr key={f.id} className={f.status === "ARQUIVADA" ? "opacity-55" : ""}>
                      {g.visiveis.map((c) => {
                        switch (c.chave) {
                          case "produto": return (
                            <td key={c.chave}>
                              <Link href={`/fichas/${f.id}`} className="link-registro">{f.produto}</Link>
                              <span className="mono hidden ml-2 text-[12px] text-suave lg:inline">{f.codigo}</span>
                            </td>
                          );
                          case "versao": return (
                            <td key={c.chave} className="mono">
                              v{f.versao}
                              {/* ⚠️ "de 3" em vez de uma linha por versão: quem quiser ver as
                                  outras abre a ficha, que tem o seletor. */}
                              {f.versoes > 1 && <span className="text-suave"> de {f.versoes}</span>}
                            </td>
                          );
                          case "situacao": return <td key={c.chave}><Etiqueta cor={CORES[f.status]}>{f.status.toLowerCase()}</Etiqueta></td>;
                          case "itens": return <td key={c.chave} className="num">{f.itens}</td>;
                          case "rendimento": return (
                            <td key={c.chave} className="text-suave">
                              {Number(f.rendimento_qtd)} {f.rendimento_um ?? ""} ·{" "}
                              {Number(f.porcoes)} {concorda(Number(f.porcoes), "porção", "porções")}
                            </td>
                          );
                          case "custo_total": return (
                            <td key={c.chave} className="num">
                              {f.custo_total !== null ? custo(Number(f.custo_total)) : "—"}
                              {f.custo_completo === false && <span className="ml-1 text-alerta" title="há item sem preço">*</span>}
                            </td>
                          );
                          case "por_porcao": return (
                            <td key={c.chave} className="num font-semibold">
                              {f.custo_por_porcao !== null ? custo(Number(f.custo_por_porcao)) : "—"}
                            </td>
                          );
                          default: return <td key={c.chave} />;
                        }
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {veCusto && lista.some((f) => f.custo_completo === false) && (
              <p className="mt-3 text-[13px] text-suave">
                * há item sem preço conhecido — o custo mostrado é parcial. O preço vem da
                última compra do fornecedor; na etapa de estoque passa a vir do custo médio.
              </p>
            )}
          </>
        )}
        <Paginacao p={pag} rotulo="fichas" />
      </Cartao>
    </div>
  );
}
