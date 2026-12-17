"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { Paginacao, usePaginacao } from "@/components/paginacao";
import AlteracaoMultipla from "./alteracao-multipla";
import ImportarProdutos from "./importar-produtos";
import { useAviso } from "@/components/aviso-flutuante";
import { useSessao } from "@/lib/sessao";
import {
  Categoria,
  ProdutoResumo,
  TIPOS_PRODUTO,
  nomeTipo,
  reais,
  Setor,
} from "@/lib/cadastros";
import BotaoExportar from "@/components/exportar";
import { Aviso, Carregando, Cartao, Etiqueta, Vazio } from "@/components/ui";
import FiltrosRecolhidos from "@/components/filtros-recolhidos";
import CabecalhoTela from "@/components/cabecalho-tela";
import { useEstadoNaUrl } from "@/lib/estado-na-url";
import { plural, concorda } from "@/lib/numeros";
import {
  BotaoColunas, CabecalhoOrdenavel, type ColunaGrade, DensidadeGrade, useGrade, VisoesDaGrade,
} from "@/components/grade-configuravel";

/** 🔑 As colunas do grid (layout novo, fase 2 — 05/11/2026). A chave é a mesma de `ORDENS`
 * em `api/routers/produtos.py`, que é quem ordena. */
const COLUNAS: ColunaGrade[] = [
  { chave: "codigo", rotulo: "Código" },
  { chave: "nome", rotulo: "Produto", fixa: true },
  { chave: "tipo", rotulo: "Tipo" },
  { chave: "categoria", rotulo: "Categoria" },
  { chave: "setor", rotulo: "Setor" },
  { chave: "unidade", rotulo: "Un." },
  { chave: "preco", rotulo: "Preço" },
  { chave: "situacao", rotulo: "Situação", padrao: false },
];
const SITUACAO: Record<string, string> = { ATIVO: "Aprovado", RASCUNHO: "Rascunho", ARQUIVADO: "Arquivado" };

type Contagem = { total: number; por_tipo: Record<string, number>; rascunhos: number; inativos: number };

export default function PaginaProdutos() {
  const aviso = useAviso();
  const { pode } = useSessao();
  const podeEditar = pode("cadastros.produtos");
  // 🔑 O botão Importar (22/10/2026): cada origem com a permissão da integração dela.
  const origensImportar = [
    ...(pode("integracao.pdv") ? (["pdv"] as const) : []),
    ...(pode("integracao.omie") ? (["omie"] as const) : []),
  ];
  const [importando, setImportando] = useState(false);

  const [lista, setLista] = useState<ProdutoResumo[] | null>(null);
  const [categorias, setCategorias] = useState<Categoria[]>([]);
  // Os setores existem so para a alteracao em lote: a lista nao os mostra.
  const [setores, setSetores] = useState<Setor[]>([]);
  const [contagem, setContagem] = useState<Contagem | null>(null);
  const [busca, setBusca] = useEstadoNaUrl<string>("busca", "");
  const [tipo, setTipo] = useEstadoNaUrl<string>("tipo", "");
  const [idCategoria, setIdCategoria] = useEstadoNaUrl<string>("categoria", "");
  // 🔑 **Ativacao em TRES estados** (09/09/2026, pedido do dono). A caixinha
  // "mostrar inativos" so escolhia entre "os ativos" e "todos" -- nao havia como
  // perguntar "o que foi desativado?", que e a pergunta de quem esta limpando o
  // cadastro. Vazio = ativos, que e o padrao de sempre.
  const [ativacao, setAtivacao] = useEstadoNaUrl<string>("ativacao", "");
  // 🔑 **A situacao**: rascunho e o que ainda nao foi revisado, e "aprovado" e
  // o vocabulario da casa para o produto ja revisado (`status = ATIVO`).
  const [situacao, setSituacao] = useEstadoNaUrl<string>("situacao", "");
  // 🔑 Vende no PDV (10/11/2026): marcado para o PDV ou com código de lá — a regra é do servidor.
  const [pdv, setPdv] = useEstadoNaUrl<string>("pdv", "");
  // A ordem do cabeçalho (vazia = a de sempre: ativos primeiro, por nome). Vai na URL e nas visões.
  const [ordem, setOrdem] = useEstadoNaUrl<string>("ordem", "", { atraso: 0 });
  const [direcao, setDirecao] = useEstadoNaUrl<string>("direcao", "asc", { atraso: 0 });
  const g = useGrade("produtos", COLUNAS);
  const [erro, setErro] = useState("");
  // 🔑 **Selecao para alteracao multipla** (09/09/2026, pedido do dono).
  // ⚠️ Vive FORA da lista: virar a pagina nao pode perder o que ja foi
  // marcado -- quem esta arrumando a categoria de 2.229 produtos passa por
  // varias paginas, e recomecar a cada uma tornaria o recurso inutil.
  const [marcados, setMarcados] = useState<Set<number>>(new Set());
  const [alterando, setAlterando] = useState(false);
  const pag = usePaginacao("produtos", {
    filtros: [busca, tipo, idCategoria, ativacao, situacao, pdv, ordem, direcao],
  });

  const carregar = useCallback(async () => {
    // ⚠️ Espera a preferencia de "por pagina" ser resolvida: buscar antes
    // dispara a busca com o tamanho errado, e a resposta atrasada dela
    // sobrescreve a certa -- era o "seletor em 100, lista com 20".
    if (!pag.pronto) return;
    try {
      const q = new URLSearchParams(pag.parametros);
      if (busca.trim()) q.set("busca", busca.trim());
      if (tipo) q.set("tipo", tipo);
      if (idCategoria) q.set("id_categoria", idCategoria);
      // ⚠️ "todos" NAO manda `ativo`: manda `incluir_inativos`, que e o que
      // significa "nao recorte por ativacao". Mandar `ativo` vazio seria pedir
      // um filtro sem valor, e o servidor trataria como ausente por acidente.
      if (ativacao === "sim") q.set("ativo", "true");
      else if (ativacao === "nao") q.set("ativo", "false");
      else if (ativacao === "todos") q.set("incluir_inativos", "true");
      // 🔑 "Rascunho em uso" é o recorte do alerta da tela inicial: rascunho que
      // já aparece em nota aberta, venda recente ou estoque. Quem decide o que é
      // "em uso" é o servidor (`em_uso`), o mesmo que conta o alerta.
      if (situacao === "RASCUNHO_EM_USO") {
        q.set("status", "RASCUNHO");
        q.set("em_uso", "true");
      } else if (situacao === "RASCUNHO_SEM_USO") {
        // O avesso (auditoria de 29/10/2026): sem nota aberta, sem venda em 30 dias e sem
        // saldo — o rascunho parado, que só polui a busca.
        q.set("status", "RASCUNHO");
        q.set("em_uso", "false");
      } else if (situacao) q.set("status", situacao);
      if (pdv) q.set("no_pdv", pdv === "sim" ? "true" : "false");
      if (ordem) {
        q.set("ordem", ordem);
        q.set("direcao", direcao);
      }
      const r = await api.listar<ProdutoResumo>(`/produtos?${q}`);
      setLista(r.itens);
      pag.setTotal(r.total);
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Falha ao carregar");
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pag.pronto, busca, tipo, idCategoria, ativacao, situacao, pdv, ordem, direcao,
      pag.offset, pag.porPagina]);

  useEffect(() => {
    api.get<Categoria[]>("/categorias").then(setCategorias).catch(() => {});
    api.get<Setor[]>("/setores").then(setSetores).catch(() => {});
    api.get<Contagem>("/produtos/contagem").then(setContagem).catch(() => {});
  }, []);

  // Espera a digitação parar: sem isso a lista pisca a cada tecla.
  useEffect(() => {
    const t = setTimeout(() => void carregar(), busca ? 300 : 0);
    return () => clearTimeout(t);
  }, [carregar, busca]);

  /** Colunas que só existem quando há o que mostrar.
   *
   * 🔑 **Coluna vazia não custa largura.** Nesta base, categoria, setor,
   * unidade e preço vinham em branco em quase toda linha — cinco colunas de
   * travessão comendo 40% da tela para não dizer nada.
   * ⚠️ **A regra é do DADO, não uma decisão fixa**: some só quando está vazia
   * em TODA a página e volta sozinha assim que existir um valor. Arrancá-las de
   * vez seria otimizar para o resíduo da importação do Omie, que é passageiro.
   * ⚠️ **Por PÁGINA, e não pela base inteira**, porque é a página que ocupa a
   * tela — e perguntar à base custaria uma consulta a mais para decidir
   * largura de coluna. */
  const nas = (campo: (p: ProdutoResumo) => unknown) =>
    (lista ?? []).some((p) => {
      const v = campo(p);
      return v !== null && v !== undefined && v !== "";
    });
  // ⚠️ 1.3.0: a coluna vazia só some enquanto a pessoa NÃO escolheu as colunas. Escolheu
  // "Setor" no painel, o Setor aparece — mesmo vazio —, senão o botão pareceria quebrado.
  const vazia = (campo: (p: ProdutoResumo) => unknown) => !g.personalizado && !nas(campo);
  const VAZIAS: Record<string, boolean> = {
    categoria: vazia((p) => p.categoria),
    setor: vazia((p) => p.setor),
    unidade: vazia((p) => p.um_estoque),
    preco: vazia((p) => p.preco_venda),
  };
  const colunas = g.visiveis.filter((c) => !VAZIAS[c.chave]);
  const ordenar = (k: string) => {
    if (ordem === k) setDirecao(direcao === "asc" ? "desc" : "asc");
    else {
      setOrdem(k);
      setDirecao("asc");
    }
  };
  const celula = (p: ProdutoResumo, k: string) => {
    switch (k) {
      case "codigo": return <td key={k} className="mono whitespace-nowrap text-[13px]">{p.codigo}</td>;
      case "nome": return (
        <td key={k}>
          <Link href={`/produtos/${p.id}`} className="link-registro">{p.nome}</Link>
          <span className="ml-2 inline-flex gap-1">
            {p.status === "RASCUNHO" && <Etiqueta cor="alerta">rascunho</Etiqueta>}
            {p.producao_propria && <Etiqueta cor="erva">ficha</Etiqueta>}
            {!p.controla_estoque && <Etiqueta>sem estoque</Etiqueta>}
          </span>
        </td>
      );
      case "tipo": return <td key={k}>{nomeTipo(p.tipo)}</td>;
      case "categoria": return <td key={k} className="text-suave">{p.categoria ?? "—"}</td>;
      case "setor": return <td key={k} className="text-suave">{p.setor ?? "—"}</td>;
      case "unidade": return <td key={k} className="mono">{p.um_estoque ?? "—"}</td>;
      case "preco": return (
        <td key={k} className="num">
          {p.preco_no_caixa ? <span className="text-suave" title="O caixa digita o valor na hora">no caixa</span>
            : p.preco_venda ? reais(Number(p.preco_venda)) : "—"}
        </td>
      );
      case "situacao": return (
        <td key={k}>
          <Etiqueta cor={p.status === "RASCUNHO" ? "alerta" : undefined}>{SITUACAO[p.status] ?? p.status}</Etiqueta>
          {!p.ativo && <span className="ml-1"><Etiqueta cor="alerta">inativo</Etiqueta></span>}
        </td>
      );
      default: return <td key={k} />;
    }
  };

  return (
    <div className="flex flex-col gap-6">
      <CabecalhoTela
        caminho="Cadastros"
        titulo={<>Produtos</>}
        explica={
          <>
            Tudo o que entra e sai da casa: insumo, revenda, o que a cozinha produz e a
            embalagem. É daqui que a ficha técnica e o estoque vão puxar.
          </>
        }
        acoes={
          // ⚠️ `flex-wrap` (auditoria de 29/10/2026): no celular os quatro botões numa linha
          // empurravam "Novo produto" para fora da tela (420 px numa de 390).
          <div className="flex flex-wrap gap-2">
          {/* ⚠️ Este botão despejava os 3.226 produtos, sempre — não havia
              recorte nenhum. Agora a janela pergunta tipo, categoria, setor e
              situação antes de gerar. */}
          <BotaoExportar relatorio="produtos" />
          {origensImportar.length > 0 && (
            <button
              id="importar-produtos"
              type="button"
              className="btn btn-secundario"
              onClick={() => setImportando(true)}
            >
              Importar
            </button>
          )}
          {/* 🔑 **O caminho para a colheita de EAN vive AQUI** (08/09/2026), e
              não em Integrações: o código de barras é campo do cadastro, e quem
              vai preenchê-lo em lote está olhando a lista de produtos. Mesmo
              raciocínio do relatório de consumo, que mora em Vendas. */}
          {podeEditar && (
            <Link href="/produtos/ean-das-notas" className="btn btn-secundario">
              Código de barras das notas
            </Link>
          )}
          {/* 🔑 (04/12/2026) Várias fotos de uma vez, ligadas ao produto pelo nome do arquivo. */}
          {podeEditar && (
            <Link href="/produtos/fotos" className="btn btn-secundario">
              Fotos em lote
            </Link>
          )}
          {/* ⚠️ **"Reclassificar por planilha" saiu daqui** (26/10/2026, pedido do
              dono): serviu à reestruturação de 23/10 e já cumpriu o papel. A tela
              continua em /produtos/reclassificar, para uma próxima vez. */}
          {podeEditar && (
            <Link href="/produtos/novo" className="btn btn-primario">
              Novo produto
            </Link>
          )}
        </div>
        }
      />

      {erro && <Aviso tipo="erro">{erro}</Aviso>}

      {/* 🔑 **A barra so existe quando ha marcado**, e diz o numero antes do
          verbo. ⚠️ Ela conta a selecao INTEIRA, nao a pagina: quem marcou 40
          numa pagina e 30 noutra precisa ver 70, senao aplica achando que sao 30. */}
      {podeEditar && marcados.size > 0 && (
        <div className="flex flex-wrap items-center gap-3 rounded border border-linha bg-superficie2 px-4 py-3">
          <span className="text-[14px]">
            <b>{marcados.size}</b> {concorda(marcados.size, "produto marcado", "produtos marcados")}
          </span>
          <button
            type="button"
            className="btn btn-primario"
            onClick={() => setAlterando(true)}
          >
            Alterar em lote
          </button>
          <button
            type="button"
            className="btn btn-secundario"
            onClick={() => setMarcados(new Set())}
          >
            Limpar seleção
          </button>
        </div>
      )}

      {importando && (
        <ImportarProdutos
          origens={origensImportar}
          aoFechar={() => setImportando(false)}
          aoImportar={() => {
            void carregar();
            api.get<Contagem>("/produtos/contagem").then(setContagem).catch(() => {});
          }}
        />
      )}

      {alterando && (
        <AlteracaoMultipla
          ids={[...marcados]}
          categorias={categorias}
          setores={setores}
          aoFechar={() => setAlterando(false)}
          aoAplicar={() => {
            // ⚠️ Limpa a selecao depois de aplicar: manter marcado o que ja
            // mudou convida a aplicar duas vezes, e a segunda passada com outro
            // campo escolhido mexeria em quem ninguem quis mexer de novo.
            setMarcados(new Set());
            void carregar();
          }}
        />
      )}

      {contagem && contagem.rascunhos > 0 && (
        <Aviso tipo="info">
          {plural(contagem.rascunhos, "produto", "produtos")} em rascunho — eles não entram no estoque enquanto não
          tiverem unidade de estoque e fator de conversão.
        </Aviso>
      )}

      {/* 🔑 As visões salvas de cada pessoa (filtros + colunas), como no protótipo. */}
      <VisoesDaGrade g={g} />

      <Cartao>
        <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-end">
          <label className="min-w-0 flex-1 sm:min-w-[220px]">
            <span className="rotulo-campo">Buscar</span>
            <input
              className="campo mt-1.5"
              placeholder="nome, código ou código de barras"
              value={busca}
              onChange={(e) => setBusca(e.target.value)}
            />
          </label>
          {/* 🔑 Etapa 1 do celular: no celular, os outros filtros atrás de "Filtros · N". */}
          <FiltrosRecolhidos ativos={[tipo, idCategoria, ativacao, pdv, situacao].filter(Boolean).length}>
          <label className="sm:w-[170px]">
            <span className="rotulo-campo">Tipo</span>
            <select className="campo mt-1.5" value={tipo} onChange={(e) => setTipo(e.target.value)}>
              <option value="">Todos</option>
              {TIPOS_PRODUTO.map((t) => (
                <option key={t.valor} value={t.valor}>
                  {t.nome}
                </option>
              ))}
            </select>
          </label>
          <label className="sm:w-[220px]">
            <span className="rotulo-campo">Categoria</span>
            <select
              className="campo mt-1.5"
              value={idCategoria}
              onChange={(e) => setIdCategoria(e.target.value)}
            >
              <option value="">Todas</option>
              {categorias.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.caminho}
                </option>
              ))}
            </select>
          </label>
          <label className="sm:w-[150px]">
            <span className="rotulo-campo">Ativação</span>
            <select
              className="campo mt-1.5"
              value={ativacao}
              onChange={(e) => setAtivacao(e.target.value)}
            >
              {/* ⚠️ O vazio e "Ativo", e nao "Todos": a lista de produtos abre
                  mostrando o que esta em uso, e inverter esse padrao poria 1.655
                  cadastros desativados na frente de quem so quer trabalhar. */}
              <option value="">Ativo</option>
              <option value="nao">Inativo</option>
              <option value="todos">Todos</option>
            </select>
          </label>
          <label className="sm:w-[150px]">
            <span className="rotulo-campo">PDV</span>
            <select className="campo mt-1.5" id="produtos-pdv" value={pdv} onChange={(e) => setPdv(e.target.value)}>
              <option value="">Todos</option>
              <option value="sim">Vende no PDV</option>
              <option value="nao">Não vende no PDV</option>
            </select>
          </label>
          <label className="sm:w-[160px]">
            <span className="rotulo-campo">Situação</span>
            <select
              className="campo mt-1.5"
              value={situacao}
              onChange={(e) => setSituacao(e.target.value)}
            >
              <option value="">Todas</option>
              <option value="ATIVO">Aprovado</option>
              <option value="RASCUNHO">Rascunho</option>
              <option value="RASCUNHO_EM_USO">Rascunho em uso</option>
              <option value="RASCUNHO_SEM_USO">Rascunho parado</option>
              {/* ⚠️ ARQUIVADO nao foi pedido, mas existe e e para onde vai o
                  cadastro absorvido numa fusao: sem ele, "Todas" mostraria uma
                  situacao que o filtro nao sabe nomear. */}
              <option value="ARQUIVADO">Arquivado</option>
            </select>
          </label>
          </FiltrosRecolhidos>
        </div>
      </Cartao>

      <Cartao
        titulo={lista ? plural(lista.length, "produto", "produtos") : "Produtos"}
        descricao={contagem ? `${plural(contagem.total, "ativo", "ativos")} no total` : undefined}
      >
        {!lista ? (
          <Carregando />
        ) : !lista.length ? (
          <Vazio>
            Nenhum produto encontrado.{" "}
            {podeEditar && (
              <Link href="/produtos/novo" className="link-acao">
                cadastrar o primeiro
              </Link>
            )}
          </Vazio>
        ) : (
          <>
            {/* celular: cartões */}
            <ul className="flex flex-col gap-px bg-linha md:hidden">
              {lista.map((p) => (
                <li key={p.id} className="bg-superficie py-3">
                  <Link href={`/produtos/${p.id}`} className="block">
                    <div className="flex items-start justify-between gap-3">
                      <span className="link-registro">{p.nome}</span>
                      <span className="mono hidden shrink-0 text-[12px] text-suave lg:inline">{p.codigo}</span>
                    </div>
                    <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                      <Etiqueta>{nomeTipo(p.tipo)}</Etiqueta>
                      {p.um_estoque && <Etiqueta>{p.um_estoque}</Etiqueta>}
                      {p.status === "RASCUNHO" && <Etiqueta cor="alerta">rascunho</Etiqueta>}
                      {!p.ativo && <Etiqueta cor="alerta">inativo</Etiqueta>}
                      {p.categoria && (
                        <span className="text-[13px] text-suave">{p.categoria}</span>
                      )}
                    </div>
                  </Link>
                </li>
              ))}
            </ul>

            {/* A densidade e as colunas: só no computador, onde há grid (no celular são cartões). */}
            <div className="mb-3 hidden items-center justify-end gap-2 md:flex">
              <DensidadeGrade g={g} />
              <BotaoColunas g={g} />
            </div>
            <div className="hidden grid-rolante md:block">
              <table className={`tabela ${g.compacta ? "tabela-compacta" : ""}`}>
                <thead>
                  <tr>
                    {podeEditar && (
                      <th className="w-8">
                        {/* Marca ou desmarca a PAGINA, nao a lista inteira: o
                            servidor so mandou estes, e prometer os 3.183 com um
                            clique seria mentira. */}
                        <input
                          type="checkbox"
                          aria-label="Marcar todos desta página"
                          checked={!!lista.length && lista.every((x) => marcados.has(x.id))}
                          onChange={(e) => {
                            const proximo = new Set(marcados);
                            for (const x of lista) {
                              if (e.target.checked) proximo.add(x.id);
                              else proximo.delete(x.id);
                            }
                            setMarcados(proximo);
                          }}
                        />
                      </th>
                    )}
                    {colunas.map((c) => (
                      <CabecalhoOrdenavel key={c.chave} rotulo={c.rotulo} num={c.chave === "preco"}
                                          ativo={ordem === c.chave} direcao={direcao === "desc" ? "desc" : "asc"}
                                          aoOrdenar={() => ordenar(c.chave)} />
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {lista.map((p) => (
                    <tr key={p.id} className={p.ativo ? "" : "opacity-55"}>
                      {podeEditar && (
                        <td>
                          <input
                            type="checkbox"
                            aria-label={`Marcar ${p.nome}`}
                            checked={marcados.has(p.id)}
                            onChange={() => {
                              const proximo = new Set(marcados);
                              if (proximo.has(p.id)) proximo.delete(p.id);
                              else proximo.add(p.id);
                              setMarcados(proximo);
                            }}
                          />
                        </td>
                      )}
                      {colunas.map((c) => celula(p, c.chave))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {/* Sem isto, lista cheia e lista cortada são indistinguíveis — e
                quem procura um produto conclui que ele não existe. */}
            <Paginacao p={pag} rotulo="produtos" />
          </>
        )}
      </Cartao>
    </div>
  );
}
