"use client";

import AtalhosDeData from "@/components/atalhos-de-data";
import { useEffect, useMemo, useState } from "react";

import BuscaCadastro from "@/components/busca-cadastro";
import { type DadosDoRelatorio, FolhaDosDados } from "@/components/folha-relatorio";
import FiltroMultiplo from "@/components/filtro-multiplo";
import { useAviso } from "@/components/aviso-flutuante";
import { Aviso, Campo, Carregando, Modal } from "@/components/ui";
import { api } from "@/lib/api";
import { fonteProdutos } from "@/lib/busca-cadastro";

import { plural } from "@/lib/numeros";
/**
 * Imprimir (ex-"Baixar") deixou de ser um clique cego.
 *
 * 🔑 **"Imprimir"** (pedido do dono, 28/10/2026: *"hoje utilizamos a palavra Baixar em botão
 * de relatório … seja considerado o termo Imprimir"*).
 * 🔑 **O PDF sai como ARQUIVO, com o nome do relatório** (pedido do dono, 11/12/2026: *"tivemos
 * um problema com o nome do relatório também, onde ele parece um link que foi enviado ao cliente.
 * não abrir o relatório e sim sempre já fazer o download dele"*). Até aqui abria numa aba
 * (`api.abrir`), cujo endereço "blob:…" parecia link quando compartilhado. Agora `api.baixar`,
 * com o nome do Content-Disposition ("ordem-de-compra-simples-2026-12-11.pdf"), em todos os
 * relatórios. ⚠️ Documentos (pedido, vale, comprovante, remessa) seguem abrindo na aba.
 *
 * Antes, cada tela tinha um botão que despejava a planilha inteira: o cadastro
 * de produtos saía com os 3.226, sempre, e a posição de estoque com todos os
 * locais. Agora o botão abre esta janela — os filtros PERTINENTES àquele
 * processo, todos de escolha múltipla, e a escolha entre planilha e PDF.
 *
 * 🔑 **Quem diz quais são os filtros é o SERVIDOR** (`GET /exportar/catalogo`).
 * Escrever a lista aqui criaria a segunda cópia do que já existe lá — e ela
 * divergiria **calada**: a tela ofereceria um filtro que o servidor ignora, o
 * arquivo sairia com mais linhas do que se pediu, e nada denunciaria.
 *
 * ⚠️ **A prévia diz quantas linhas viriam ANTES do botão.** É a mesma ideia da
 * prévia do inventário: numa base real o filtro em branco traz o cadastro
 * inteiro, e descobrir isso depois custa abrir um arquivo de 3.226 linhas para
 * ver que não era aquilo.
 */

type Opcao = { valor: string | number; nome: string };

export type FiltroDoServidor = {
  nome: string;
  tipo:
    | "periodo"
    | "data"
    | "multipla"
    | "produtos"
    | "texto"
    | "numero"
    | "sim_nao"
    /** Escolha ÚNICA num seletor — o que a aba do painel de CMV usa. */
    | "escolha";
  rotulo: string;
  ajuda: string;
  opcoes?: Opcao[];
  /** Período: o servidor diz se "Todos" vale neste relatório (não no fluxo de caixa). */
  todos?: boolean;
};

export type RelatorioDoServidor = {
  chave: string;
  rotulo: string;
  descricao: string;
  /** A área na tela de Relatórios (layout novo, fase 3). */
  grupo?: string;
  filtros: FiltroDoServidor[];
};

type Previa = { linhas: number; titulo: string; cabe_no_pdf: boolean; maximo_pdf: number };

export type ValoresIniciais = Record<string, unknown>;

/**
 * O catálogo é pedido UMA vez por carregamento da página, não por botão.
 *
 * ⚠️ Duas telas têm dois botões (o CMV tem o do cabeçalho e o da aba), e sem o
 * cache cada um pediria o próprio catálogo — que resolve 99 locais, 70
 * categorias e 37 setores no servidor. A promessa é compartilhada: quem chegar
 * enquanto a primeira está no ar espera a MESMA, em vez de abrir outra.
 */
let catalogoEmCurso: Promise<RelatorioDoServidor[]> | null = null;

export function pedirCatalogo(): Promise<RelatorioDoServidor[]> {
  if (!catalogoEmCurso) {
    catalogoEmCurso = api.get<RelatorioDoServidor[]>("/exportar/catalogo").catch((e) => {
      // Falha não pode virar cache: a próxima tentativa tem de ir ao servidor.
      catalogoEmCurso = null;
      throw e;
    });
  }
  return catalogoEmCurso;
}

/** Os valores viram query string: lista repete a chave, vazio não vai. */
export function comoQuery(valores: ValoresIniciais): string {
  const q = new URLSearchParams();
  for (const [chave, valor] of Object.entries(valores)) {
    if (valor === null || valor === undefined || valor === "") continue;
    // ⚠️ Caixinha desmarcada é "não filtrei": mandar `provisorio=false` funciona
    // (o servidor lê o mesmo), mas suja a URL e a auditoria com um filtro que
    // ninguém escolheu.
    if (valor === false) continue;
    if (Array.isArray(valor)) {
      for (const v of valor) q.append(chave, String(v));
    } else {
      q.set(chave, String(valor));
    }
  }
  const s = q.toString();
  return s ? `?${s}` : "";
}

/**
 * 🔑 Os campos de filtro de um relatório do catálogo — os MESMOS na janela de imprimir e na tela
 * única de Relatórios (layout novo, fase 3 — 05/11/2026). Uma cópia só: duas divergiriam caladas.
 */
export function CamposDoRelatorio({
  rel,
  valores,
  setValores,
  produtos,
  setProdutos,
}: {
  rel: RelatorioDoServidor;
  valores: ValoresIniciais;
  setValores: React.Dispatch<React.SetStateAction<ValoresIniciais>>;
  produtos: { id: number; rotulo: string }[];
  setProdutos: React.Dispatch<React.SetStateAction<{ id: number; rotulo: string }[]>>;
}) {
  const trocar = (nome: string, valor: unknown) => setValores((v) => ({ ...v, [nome]: valor }));
  return (
    <div className="grid gap-5 sm:grid-cols-2">
      {rel.filtros.map((f) => {
        if (f.tipo === "periodo") {
          /* 🔑 **Período COM opções é o ciclo da loja, não duas datas**
             (pedido do dono, 16/09/2026: *"esta vai abrir o filtro do
             período, e não datas como está"*). Quem decide é o
             SERVIDOR, mandando as opções — a janela não sabe o que é um
             ciclo de CMV, e não deve saber.
             ⚠️ **O valor é `inicio|fim` e é desmembrado aqui.** O
             contrato do servidor continua sendo as duas pontas: todo o
             resto do catálogo segue lendo `inicio` e `fim`, e a
             auditoria registra o recorte de verdade, não um apelido. */
          if (f.opcoes?.length) {
            const atual = `${String(valores.inicio ?? "")}|${String(valores.fim ?? "")}`;
            return (
              <div key={f.nome} className="flex flex-col gap-2 sm:col-span-2">
                <div>
                  <span className="rotulo">{f.rotulo}</span>
                  <p className="mt-0.5 text-[12.5px] text-suave">{f.ajuda}</p>
                </div>
                <select
                  className="campo"
                  value={f.opcoes.some((o) => String(o.valor) === atual) ? atual : ""}
                  onChange={(e) => {
                    const [i, fi] = e.target.value.split("|");
                    setValores((v) => ({ ...v, inicio: i ?? "", fim: fi ?? "" }));
                  }}
                >
                  {/* ⚠️ A linha vazia só existe enquanto o recorte da
                      tela não casa com nenhum período pronto — sem ela
                      o seletor mostraria um período que não é o do
                      arquivo. */}
                  {!f.opcoes.some((o) => String(o.valor) === atual) && (
                    <option value="">escolha o período</option>
                  )}
                  {f.opcoes.map((o) => (
                    <option key={String(o.valor)} value={String(o.valor)}>
                      {o.nome}
                    </option>
                  ))}
                </select>
              </div>
            );
          }
          return (
            <div key={f.nome} className="flex flex-col gap-2 sm:col-span-2">
              <div>
                <span className="rotulo">{f.rotulo}</span>
                <p className="mt-0.5 text-[12.5px] text-suave">{f.ajuda}</p>
              </div>
              {/* 🔑 10/12/2026, pedido do dono. ⚠️ "Todos" aqui NÃO é vazio: vazio, na maioria do catálogo, é o mês
                  corrente. É o início de tudo (`INICIO_DE_TUDO` no servidor) e o fim fica com o servidor (hoje). */}
              <AtalhosDeData
                prefixo={`relatorio-${f.nome}`}
                de={String(valores.inicio ?? "")}
                ate={String(valores.fim ?? "")}
                todos={["2000-01-01", ""]}
                semTodos={f.todos === false}
                aoMudar={(de, ate) => setValores((v) => ({ ...v, inicio: de, fim: ate }))}
              />
              <div className="flex flex-wrap items-center gap-2">
                <input
                  type="date"
                  className="campo w-auto"
                  value={String(valores.inicio ?? "")}
                  onChange={(e) => trocar("inicio", e.target.value)}
                />
                <span className="text-[13px] text-suave">até</span>
                <input
                  type="date"
                  className="campo w-auto"
                  value={String(valores.fim ?? "")}
                  onChange={(e) => trocar("fim", e.target.value)}
                />
              </div>
            </div>
          );
        }

        /* 🔑 **Escolha ÚNICA.** `detalhe` e `ciclo` são múltiplas e o
           relatório usa só a primeira — um remendo do vocabulário da
           janela que se aguentava com duas ou três opções. Com doze,
           viraria doze caixinhas para uma escolha só. */
        if (f.tipo === "escolha") {
          return (
            <div key={f.nome} className="flex flex-col gap-2 sm:col-span-2">
              <div>
                <span className="rotulo">{f.rotulo}</span>
                <p className="mt-0.5 text-[12.5px] text-suave">{f.ajuda}</p>
              </div>
              <select
                className="campo"
                value={String(valores[f.nome] ?? "")}
                onChange={(e) => trocar(f.nome, e.target.value)}
              >
                {(f.opcoes ?? []).map((o) => (
                  <option key={String(o.valor)} value={String(o.valor)}>
                    {o.nome}
                  </option>
                ))}
              </select>
            </div>
          );
        }

        // ⚠️ Uma DATA sozinha, não um período: o inventário valorizado
        // responde "quanto valia o estoque naquele dia", e oferecer duas
        // pontas faria escolher um intervalo para uma pergunta que tem
        // uma data só.
        if (f.tipo === "data") {
          return (
            <div key={f.nome} className="flex flex-col gap-2">
              <div>
                <span className="rotulo">{f.rotulo}</span>
                <p className="mt-0.5 text-[12.5px] text-suave">{f.ajuda}</p>
              </div>
              <input
                type="date"
                className="campo w-auto"
                value={String(valores.data ?? "")}
                onChange={(e) => trocar("data", e.target.value)}
              />
            </div>
          );
        }

        if (f.tipo === "multipla") {
          return (
            <FiltroMultiplo
              key={f.nome}
              titulo={f.rotulo}
              ajuda={f.ajuda}
              opcoes={f.opcoes ?? []}
              escolhidos={(valores[f.nome] as (string | number)[]) ?? []}
              aoTrocar={(v) => trocar(f.nome, v)}
            />
          );
        }

        if (f.tipo === "produtos") {
          // ⚠️ Produto NÃO vira lista de caixinhas: são milhares. Vai
          // pela busca da casa, que pergunta ao servidor, e o que se
          // escolhe fica como etiqueta — para a lista curta não parecer
          // curta por acaso.
          return (
            <div key={f.nome} className="flex min-w-0 flex-col sm:col-span-2">
              <div className="flex items-baseline justify-between gap-2">
                <span className="rotulo">{f.rotulo}</span>
                {produtos.length > 0 && (
                  <button
                    type="button"
                    className="link-acao"
                    onClick={() => setProdutos([])}
                  >
                    limpar
                  </button>
                )}
              </div>
              <p className="mt-0.5 text-[12.5px] text-suave">
                {produtos.length ? `${plural(produtos.length, "escolhido", "escolhidos")}` : f.ajuda}
              </p>
              <BuscaCadastro
                className="mt-2"
                fonte={fonteProdutos()}
                selecionado={null}
                aoEscolher={(item) => {
                  if (!item) return;
                  setProdutos((l) =>
                    l.some((p) => p.id === item.id)
                      ? l
                      : [...l, { id: item.id, rotulo: item.nome }],
                  );
                }}
              />
              {produtos.length > 0 && (
                <ul className="mt-2 flex flex-wrap gap-1.5">
                  {produtos.map((p) => (
                    <li
                      key={p.id}
                      className="flex items-center gap-1.5 rounded-full border border-erva bg-erva-claro px-2.5 py-1 text-[12.5px] text-erva"
                    >
                      {p.rotulo}
                      <button
                        type="button"
                        aria-label={`tirar ${p.rotulo}`}
                        className="text-[15px] leading-none"
                        onClick={() =>
                          setProdutos((l) => l.filter((x) => x.id !== p.id))
                        }
                      >
                        ×
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          );
        }

        if (f.tipo === "sim_nao") {
          return (
            <label key={f.nome} className="flex items-start gap-2 self-end pb-2">
              <input
                type="checkbox"
                id={`filtro-${f.nome}`}
                className="mt-0.5 h-4 w-4 accent-erva"
                checked={valores[f.nome] === true}
                onChange={(e) => trocar(f.nome, e.target.checked)}
              />
              <span>
                <span className="block text-[14px]">{f.rotulo}</span>
                <span className="block text-[12.5px] text-suave">{f.ajuda}</span>
              </span>
            </label>
          );
        }

        return (
          <Campo key={f.nome} rotulo={f.rotulo} dica={f.ajuda}>
            <input
              className="campo"
              type={f.tipo === "numero" ? "number" : "text"}
              value={String(valores[f.nome] ?? "")}
              onChange={(e) => trocar(f.nome, e.target.value)}
            />
          </Campo>
        );
      })}
    </div>
  );
}

function Dialogo({
  relatorio,
  iniciais,
  avulso,
  formatoPadrao,
  aoFechar,
}: {
  relatorio: string;
  iniciais: ValoresIniciais;
  /**
   * ⚠️ O padrão é planilha porque a maioria dos relatórios é para CONFERIR.
   * Mas há documentos cujo destino é o papel — a ficha técnica que fica
   * pendurada na cozinha e a folha de contagem —, e ali abrir em "planilha"
   * faz a pessoa escolher errado por inércia.
   */
  formatoPadrao?: "csv" | "pdf";
  /**
   * Um relatório de UM registro — a folha de contagem de um inventário. Não
   * está no catálogo (não tem recorte a oferecer: é aquele inventário), então a
   * janela pula os filtros e pergunta só o formato.
   */
  avulso?: { rotulo: string; descricao: string };
  aoFechar: () => void;
}) {
  const aviso = useAviso();
  const [rel, setRel] = useState<RelatorioDoServidor | null>(
    avulso ? { chave: relatorio, ...avulso, filtros: [] } : null,
  );
  const [erro, setErro] = useState("");
  const [valores, setValores] = useState<ValoresIniciais>(iniciais);
  const [formato, setFormato] = useState<"csv" | "pdf" | "previa">(formatoPadrao ?? "pdf");  // 🔑 14/12/2026 (dono): PDF é o padrão
  const [dados, setDados] = useState<DadosDoRelatorio | null>(null);
  const [erroDados, setErroDados] = useState("");
  const [montando, setMontando] = useState(false);
  const [menu, setMenu] = useState(false);
  const [previa, setPrevia] = useState<Previa | null>(null);
  const [contando, setContando] = useState(false);
  const [baixando, setBaixando] = useState(false);
  // Os produtos escolhidos guardam o rótulo junto: a etiqueta precisa do nome,
  // e o servidor só recebe o id. Vêm semeados quando a TELA já tinha um produto
  // fixado — é o que faz o arquivo bater com o que está à vista.
  const [produtos, setProdutos] = useState<{ id: number; rotulo: string }[]>(
    Array.isArray(iniciais.produtos)
      ? (iniciais.produtos as { id: number; rotulo: string }[])
      : [],
  );

  useEffect(() => {
    if (avulso) return;
    let vivo = true;
    pedirCatalogo()
      .then((lista) => {
        if (!vivo) return;
        const achado = lista.find((r) => r.chave === relatorio);
        if (!achado) setErro("Este relatório não está disponível para o seu acesso.");
        setRel(achado ?? null);
      })
      .catch((e) => vivo && setErro(e.message ?? "Falha ao carregar os filtros."));
    return () => {
      vivo = false;
    };
  }, [relatorio, avulso]);

  const query = useMemo(
    () => comoQuery({ ...valores, produtos: produtos.map((p) => p.id) }),
    [valores, produtos],
  );

  // ⚠️ A prévia é PEDIDA ao servidor, com um respiro: sem o atraso, cada
  // caixinha marcada dispara uma contagem, e o razão de um mês custa segundos.
  useEffect(() => {
    if (!rel || avulso) return;
    setContando(true);
    const t = setTimeout(() => {
      api
        .get<Previa>(`/exportar/${rel.chave}/previa${query}`)
        .then(setPrevia)
        .catch(() => setPrevia(null))
        .finally(() => setContando(false));
    }, 450);
    return () => clearTimeout(t);
  }, [rel, query, avulso]);

  // 🔑 **A prévia na própria janela** (pedido do dono, 06/11/2026: *"adicionar a opção Prévia.
  // Selecionando, na janela de filtros irá mostrar os dados do relatório, e no topo o botão de
  // imprimir com as opções PDF ou Planilha"*). É o mesmo `GET /dados` da tela de Relatórios — o
  // mesmo `montar` do arquivo, então a folha e o PDF não discordam. Refaz a cada filtro, com o
  // mesmo respiro da contagem.
  useEffect(() => {
    if (!rel || avulso || formato !== "previa") return;
    setMontando(true);
    const t = setTimeout(() => {
      api
        .get<DadosDoRelatorio>(`/exportar/${rel.chave}/dados${query}`)
        .then((d) => {
          setDados(d);
          setErroDados("");
        })
        .catch((e) => setErroDados(e instanceof Error ? e.message : "Falha ao montar a prévia."))
        .finally(() => setMontando(false));
    }, 450);
    return () => clearTimeout(t);
  }, [rel, query, avulso, formato]);

  const emPrevia = formato === "previa";

  async function baixar(qual: "csv" | "pdf") {
    if (!rel) return;
    setMenu(false);
    setBaixando(true);
    try {
      // A extensão vai no CAMINHO: é ela que decide o formato, e assim a URL
      // que gerou o arquivo nunca discorda do arquivo.
      const caminho = `/exportar/${rel.chave}.${qual}${query}`;
      // No celular o PDF abre a folha de compartilhar (só o arquivo, sem o link "blob:" que o WhatsApp levava).
      await api.baixar(caminho, { compartilhar: qual === "pdf" });
      aviso.sucesso(
        qual === "pdf" ? "PDF gerado." : "Planilha gerada.",
      );
      // Na prévia a janela fica aberta: a pessoa pode querer o outro formato do mesmo recorte.
      if (!emPrevia) aoFechar();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Falha ao gerar o arquivo.");
    } finally {
      setBaixando(false);
    }
  }

  const naoCabeNoPdf = formato === "pdf" && previa && !previa.cabe_no_pdf;
  const pdfBarrado = !!previa && !previa.cabe_no_pdf;

  return (
    <Modal
      titulo={rel ? `Imprimir — ${rel.rotulo}` : "Imprimir"}
      descricao={rel?.descricao}
      aoFechar={aoFechar}
      largura={emPrevia ? "1180px" : "680px"}
      /* ⚠️ Fora da rolagem: com cinco filtros a janela passa da altura da tela,
         e um botão de imprimir que rolou para fora da vista é um botão que não
         existe. A contagem fica ao lado dele porque é o número que se olha
         imediatamente antes de clicar. */
      rodape={
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="text-[13.5px] text-suave">
            {avulso
              ? ""
              : contando
                ? "contando…"
                : previa
                  ? `${previa.linhas.toLocaleString("pt-BR")} linha(s) neste recorte`
                  : "—"}
          </p>
          <div className="flex gap-2">
            <button type="button" className="btn btn-secundario" onClick={aoFechar}>
              {emPrevia ? "Fechar" : "Cancelar"}
            </button>
            {!emPrevia && (
              <button
                type="button"
                className="btn btn-primario"
                onClick={() => void baixar(formato === "pdf" ? "pdf" : "csv")}
                disabled={baixando || !!naoCabeNoPdf || !!erro}
              >
                {baixando ? "Gerando…" : formato === "pdf" ? "Imprimir PDF" : "Gerar planilha"}
              </button>
            )}
          </div>
        </div>
      }
    >
      {erro ? (
        <Aviso tipo="erro">{erro}</Aviso>
      ) : !rel ? (
        <Carregando />
      ) : (
        <div className="flex flex-col gap-5">
          {emPrevia && (
            /* ⚠️ No TOPO e grudado nele: a folha é longa, e o botão de imprimir não pode rolar
               para fora da vista. */
            <div
              data-barra-previa
              className="sticky -top-5 z-10 -mx-5 -mt-5 flex flex-wrap items-center justify-between gap-3 border-b border-linha bg-superficie px-5 py-3"
            >
              <p className="text-[13.5px] text-suave">
                {montando ? "montando a prévia…" : "A prévia acompanha os filtros abaixo."}
              </p>
              <div className="relative">
                <button
                  type="button"
                  id="previa-imprimir"
                  className="btn btn-primario"
                  aria-haspopup="menu"
                  aria-expanded={menu}
                  disabled={baixando || !!erro}
                  onClick={() => setMenu((m) => !m)}
                >
                  {baixando ? "Gerando…" : "Imprimir"}
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor"
                       strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
                    <path d="m6 9 6 6 6-6" />
                  </svg>
                </button>
                {menu && (
                  <div role="menu"
                       className="absolute right-0 top-full z-20 mt-1 w-60 overflow-hidden rounded-lg border border-linha2 bg-superficie shadow-lg">
                    <button type="button" role="menuitem" data-imprimir="pdf" disabled={pdfBarrado}
                            className="block w-full px-4 py-2.5 text-left hover:bg-superficie2 disabled:opacity-50"
                            onClick={() => void baixar("pdf")}>
                      <span className="block font-semibold">PDF</span>
                      <span className="block text-[12.5px] text-suave">
                        {pdfBarrado
                          ? `acima de ${previa!.maximo_pdf.toLocaleString("pt-BR")} linhas: use a planilha`
                          : "abre numa aba para imprimir"}
                      </span>
                    </button>
                    <button type="button" role="menuitem" data-imprimir="csv"
                            className="block w-full border-t border-linha px-4 py-2.5 text-left hover:bg-superficie2"
                            onClick={() => void baixar("csv")}>
                      <span className="block font-semibold">Planilha</span>
                      <span className="block text-[12.5px] text-suave">gera o arquivo para o Excel</span>
                    </button>
                  </div>
                )}
              </div>
            </div>
          )}
          {!rel.filtros.length ? (
            <p className="text-[14px] text-suave">Este relatório sai inteiro, sem recorte.</p>
          ) : (
            <CamposDoRelatorio rel={rel} valores={valores} setValores={setValores}
                               produtos={produtos} setProdutos={setProdutos} />
          )}

          <div>
            <span className="rotulo">Formato</span>
            <div className={`mt-2 grid gap-3 ${avulso ? "sm:grid-cols-2" : "sm:grid-cols-3"}`}>
              {(
                [
                  {
                    id: "csv" as const,
                    nome: "Planilha",
                    diz: "Abre no Excel e soma. É a que se confere linha a linha.",
                  },
                  {
                    id: "pdf" as const,
                    nome: "PDF",
                    diz: "Para ler, imprimir ou mandar ao contador. Não se edita.",
                  },
                  {
                    id: "previa" as const,
                    nome: "Prévia",
                    diz: "Mostra os dados aqui; de cima se imprime em PDF ou planilha.",
                  },
                ]
              )
                // ⚠️ O avulso (a folha de UM registro) não está no catálogo e não tem `/dados`.
                .filter((op) => !(avulso && op.id === "previa"))
                .map((op) => (
                <button
                  key={op.id}
                  type="button"
                  data-formato={op.id}
                  aria-pressed={formato === op.id}
                  onClick={() => setFormato(op.id)}
                  className={`rounded border p-3 text-left transition-colors ${
                    formato === op.id
                      ? "border-erva bg-erva-claro"
                      : "border-linha2 bg-superficie hover:border-erva"
                  }`}
                >
                  <span className="block font-display text-[15px] font-semibold">
                    {op.nome}
                  </span>
                  <span className="mt-0.5 block text-[12.5px] leading-snug text-suave">
                    {op.diz}
                  </span>
                </button>
              ))}
            </div>
          </div>

          {naoCabeNoPdf && (
            <Aviso tipo="erro">
              São {previa!.linhas.toLocaleString("pt-BR")} linhas — o PDF para acima de{" "}
              {previa!.maximo_pdf.toLocaleString("pt-BR")}, porque vira um arquivo de
              milhares de páginas que ninguém abre. Estreite o filtro ou gere a planilha,
              que não tem teto.
            </Aviso>
          )}

          {emPrevia && (
            <div className="-mx-5 -mb-5 border-t border-linha" data-previa-dados aria-busy={montando}>
              {erroDados ? (
                <div className="p-5"><Aviso tipo="erro">{erroDados}</Aviso></div>
              ) : dados ? (
                <div className={montando ? "opacity-60 transition-opacity" : undefined}>
                  <FolhaDosDados dados={dados} />
                </div>
              ) : (
                <div className="p-5"><Carregando /></div>
              )}
            </div>
          )}

        </div>
      )}
    </Modal>
  );
}

/**
 * O botão de imprimir de uma tela. Uma linha por tela — a janela vem junto.
 *
 * ⚠️ `iniciais` semeia a janela com o que a TELA já está filtrando. Sem isso,
 * filtrar na tela e clicar em imprimir daria outro arquivo — e quem conferisse os
 * dois acharia que um dos dois mente.
 */
export default function BotaoExportar({
  relatorio,
  iniciais = {},
  rotulo = "Imprimir",
  className = "btn btn-secundario",
  avulso,
  formatoPadrao,
}: {
  relatorio: string;
  iniciais?: ValoresIniciais;
  rotulo?: string;
  className?: string;
  avulso?: { rotulo: string; descricao: string };
  formatoPadrao?: "csv" | "pdf";
}) {
  const [aberto, setAberto] = useState(false);
  // ⚠️ Quem decide se o botão existe é o CATÁLOGO, não uma cópia da regra de
  // permissão escrita aqui: `/cmv` abre com `cmv.painel` e a exportação exige
  // `cmv.relatorios`, então havia quem visse o botão e só descobrisse ao abrir
  // a janela. Enquanto a resposta não chega o botão fica de fora — piscar um
  // controle que some é pior que ele aparecer meio segundo depois.
  const [permitido, setPermitido] = useState<boolean | null>(avulso ? true : null);
  useEffect(() => {
    if (avulso) return;
    let vivo = true;
    pedirCatalogo()
      .then((lista) => vivo && setPermitido(lista.some((r) => r.chave === relatorio)))
      // Falha ao listar não pode ESCONDER a exportação de quem tem direito a
      // ela: o botão fica, e a janela explica o que houve.
      .catch(() => vivo && setPermitido(true));
    return () => {
      vivo = false;
    };
  }, [relatorio, avulso]);

  if (!permitido) return null;

  return (
    <>
      <button type="button" className={className} onClick={() => setAberto(true)}>
        {rotulo}
      </button>
      {aberto && (
        <Dialogo
          relatorio={relatorio}
          iniciais={iniciais}
          avulso={avulso}
          formatoPadrao={formatoPadrao}
          aoFechar={() => setAberto(false)}
        />
      )}
    </>
  );
}
