"use client";

import Link from "next/link";
import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import { Paginacao, usePaginacao } from "@/components/paginacao";
import { useAviso } from "@/components/aviso-flutuante";
import { useSessao } from "@/lib/sessao";
import { Local, reais } from "@/lib/cadastros";
import { Aviso, Campo, Carregando, Cartao, Confirmacao, Etiqueta, Vazio } from "@/components/ui";
import BuscaCadastro from "@/components/busca-cadastro";
import { fonteDaLista, ItemBusca } from "@/lib/busca-cadastro";
import AgendaProducao from "./agenda";

import { custo, qtd } from "@/lib/numeros";
import ExplicaTela from "@/components/explica-tela";
import BotaoExportar from "@/components/exportar";
import LinkProduto from "@/components/link-produto";

type Ficha = {
  id: number;
  id_produto: number;
  produto: string;
  versao: number;
  status: string;
  rendimento_qtd: number;
  rendimento_um: string | null;
};

type Producao = {
  id: number;
  id_produto?: number;
  data: string;
  produto: string;
  codigo: string;
  local: string;
  quantidade: number;
  /** Nulos para quem não vê custo. */
  custo_total: number | null;
  custo_unitario: number | null;
  versao_ficha: number;
  usuario: string | null;
  /** Todos os movimentos desta produção já têm o seu estorno. Quem diz é o razão. */
  estornada?: boolean;
  /** A venda que disparou a produção (produto feito na hora). */
  id_venda?: number | null;
};

type Resultado = {
  id: number;
  quantidade: number;
  custo_total: number;
  custo_unitario: number;
  versao_ficha: number;
  lote?: string | null;
  consumos: { nome: string; quantidade: number; custo: number }[];
};

export default function PaginaProducao() {
  const aviso = useAviso();
  const { pode } = useSessao();
  const podeProduzir = pode("producao.registrar");
  const podeAgendar = pode("producao.agenda");
  const veTodas = pode("estoque.saldos");
  const veCusto = pode("fichas.custos");

  // 🔑 Só as abas que a pessoa pode usar (169): quem só produz abria na Agenda e via um erro.
  const abas = [
    ...(podeAgendar ? (["agenda"] as const) : []),
    ...(podeProduzir || veTodas ? (["registrar"] as const) : []),
  ];
  const [abaEscolhida, setAba] = useState<"agenda" | "registrar">("agenda");
  const aba = abas.includes(abaEscolhida) ? abaEscolhida : (abas[0] ?? "registrar");
  /** 🔑 As produções automáticas das vendas enchiam a lista inteira; começa pela equipe. */
  const [origem, setOrigem] = useState<"EQUIPE" | "VENDAS">("EQUIPE");
  const [fichas, setFichas] = useState<Ficha[]>([]);
  const [locais, setLocais] = useState<Local[]>([]);
  const [historico, setHistorico] = useState<Producao[] | null>(null);
  /**
   * 🔑 **Estornar a produção inteira** (09/10/2026, pedido do dono). O caminho
   * era Estoque ▸ Movimentos, um estorno por linha: a entrada do produzido e
   * depois cada insumo. ⚠️ `estoque.ajuste`, a mesma chave do estorno de um
   * movimento — quem produz não desfaz.
   */
  const podeEstornar = pode("estoque.ajuste");
  const [estornando, setEstornando] = useState<Producao | null>(null);
  const [desfazendo, setDesfazendo] = useState(false);
  const [f, setF] = useState({
    id_produto: "",
    quantidade: "",
    /**
     * 🔑 **Em que a quantidade está sendo digitada** (15/09/2026, pedido do
     * dono: *"na produção podemos ter como informar se vamos produzir X porções
     * ou X rendimentos"*). `PORCOES` é a unidade de estoque do produto — 130
     * cookies — e `RECEITAS` são voltas inteiras da ficha — 2 receitas de 65.
     * Sem essa escolha, "2" era ambíguo: quem lia "rende 8,535 KG" e digitava 2
     * pedia dois cookies, não duas receitas.
     *
     * ⚠️ **A tela nasce em RECEITAS** (pedido do dono, 16/09/2026) porque é
     * assim que a cozinha pensa: ninguém decide fazer 130 cookies, decide fazer
     * duas receitas. ⚠️ **Mas o SERVIDOR continua com `PORCOES` no padrão** —
     * quem não manda o campo (a venda que produz na hora, a linha da agenda
     * sendo cumprida, qualquer script) fala a unidade de estoque, e trocar o
     * padrão de lá reinterpretaria todos eles de uma vez, calado. A tela manda
     * o campo sempre.
     */
    medida: "RECEITAS" as "PORCOES" | "RECEITAS" | "RENDIMENTO",
    /**
     * 🔑 **Qual MODO de rendimento** (16/09/2026, pedido do dono). Vazio é o
     * Modo padrão — ou o que a prateleira/o setor de destino herdam, que é o
     * comportamento de sempre. Quem não cadastrou modo nenhum nem vê o campo.
     */
    id_modo: "",
    id_local: "",
    observacao: "",
  });
  /**
   * 🔑 **As prateleiras DESTE preparo, e não as da casa** (15/09/2026, pedido do
   * dono: *"em todo o sistema, só podemos adicionar produtos para as quais eles
   * têm cadastro"*). Produzir para um canto onde o produto não mora não é erro
   * que a tela pegue: ele aparece semanas depois, na contagem, como sobra num
   * lugar e falta noutro.
   *
   * ⚠️ **É a mesma regra que Ajustes já aplicava** (`locaisDoTipo`), pela mesma
   * fonte (`/produtos/{id}/locais`, a lista do cartão "Onde este produto fica").
   * ⚠️ **Sem prateleira declarada, a lista da casa volta** — é o caso do preparo
   * novo, que ainda não esteve em lugar nenhum: recusar ali seria impedir a
   * primeira produção dele.
   */
  const [locaisDoProduto, setLocaisDoProduto] = useState<
    { id_local: number; local: string }[] | null
  >(null);

  useEffect(() => {
    const id = Number(f.id_produto);
    if (!id) {
      setLocaisDoProduto(null);
      return;
    }
    let valeu = true;
    api
      .get<{ id_local: number; local: string }[]>(`/produtos/${id}/locais`)
      .then((r) => valeu && setLocaisDoProduto(r))
      .catch(() => valeu && setLocaisDoProduto([]));
    return () => {
      valeu = false;
    };
  }, [f.id_produto]);

  const locaisOferecidos =
    locaisDoProduto && locaisDoProduto.length
      ? locais.filter((l) => locaisDoProduto.some((o) => o.id_local === l.id))
      : locais;
  const [resultado, setResultado] = useState<Resultado | null>(null);
  const [erro, setErro] = useState("");
  const [erroHistorico, setErroHistorico] = useState("");
  const [salvando, setSalvando] = useState(false);
  const pag = usePaginacao("producoes", { filtros: [origem] });

  /**
   * 🔑 **Qual rendimento vale para ESTA prateleira** (migração 066, pedido do
   * dono). A ficha pode ter destinos com rendimento próprio, e o rendimento
   * DIVIDE o consumo: sem dizer qual está valendo, a pessoa produz 10 achando que
   * gastou uma receita e gastou uma e um quarto.
   *
   * ⚠️ **Vem do servidor, da mesma conta que a produção roda** (`/producao-agenda/
   * necessario`). Calcular aqui seria uma segunda régua para o mesmo número.
   * ⚠️ Silencioso quando falha: produto sem ficha homologada responde 400, e a
   * linha simplesmente volta a mostrar o rendimento da ficha.
   */
  const [vigente, setVigente] = useState<
    { rendimento_qtd: number; rendimento_do_local: boolean;
      /** Quantas VEZES a receita inteira sai nesta quantidade. É o número que
       *  faltava na tela — ver a nota do rótulo abaixo. */
      lotes?: number; um_estoque?: string | null;
      /** O que vai entrar no estoque, já traduzido — sempre na unidade do produto. */
      quantidade?: number;
      /** Quantas unidades de estoque UMA receita rende. Traduz um jeito no outro. */
      porcoes_por_receita?: number;
      /** Qual modo está valendo — o escolhido, ou o que a prateleira/o setor herdam. */
      id_modo?: number | null; modo?: string;
      /** Os modos desta ficha, para a tela oferecer a escolha sem outra chamada. */
      modos?: { id: number; nome: string; rendimento_qtd: number; porcoes: number | null;
                quantidade_sugerida: number | null; local: string | null;
                setor: string | null }[];
      /** 🔑 As duas pontas (137): quem produz e onde o produzido entra. */
      setor_que_produz?: string | null; local_destino?: string | null } | null
  >(null);

  useEffect(() => {
    // ⚠️ Sem local escolhido também prevê (137): o destino é o do PRODUTO, e é o
    // servidor quem o diz.
    if (!f.id_produto) {
      setVigente(null);
      return;
    }
    let valeu = true;
    const t = setTimeout(() => {
      const quanto = Number((f.quantidade || "1").replace(",", ".")) || 1;
      api
        .get<typeof vigente>(
          `/producao-agenda/necessario?id_produto=${f.id_produto}` +
            `&quantidade=${quanto}` + (f.id_local ? `&id_local=${f.id_local}` : "") +
            `&medida=${f.medida}` +
            (f.id_modo ? `&id_modo=${f.id_modo}` : ""),
        )
        .then((r) => valeu && setVigente(r))
        .catch(() => valeu && setVigente(null));
    }, 400);
    return () => {
      valeu = false;
      clearTimeout(t);
    };
  }, [f.id_produto, f.id_local, f.quantidade, f.medida, f.id_modo]);

  // ⚠️ Cada parte carrega sozinha (169): num `Promise.all`, o histórico recusado levava junto
  // as receitas e os locais, e quem podia produzir ficava sem o formulário.
  useEffect(() => {
    // Quem só consulta saldos vê o histórico, não as receitas: sem isto, veria um erro.
    if (!podeProduzir && !podeAgendar) return;
    api.get<Ficha[]>("/producao-agenda/receitas").then(setFichas)
      .catch((e) => setErro(e instanceof Error ? e.message : "Falha ao carregar as receitas"));
    api.get<Local[]>("/locais").then(setLocais).catch(() => {});
  }, [podeProduzir, podeAgendar]);

  const carregar = useCallback(async () => {
    if (!podeProduzir && !veTodas) return;
    // ⚠️ Espera a preferencia de "por pagina" ser resolvida: buscar antes
    // dispara a busca com o tamanho errado, e a resposta atrasada dela
    // sobrescreve a certa -- era o "seletor em 100, lista com 20".
    if (!pag.pronto) return;
    try {
      const h = await api.listar<Producao>(
        `/estoque/producoes?${new URLSearchParams({ ...pag.parametros, origem })}`);
      setErroHistorico("");
      setHistorico(h.itens);
      pag.setTotal(h.total);
      // 🔑 **Sem local pré-escolhido** (137): vazio é "o local do produto" — o
      // servidor resolve. Pré-escolher o principal da casa fazia o produzido parecer
      // ir para lá, e o defeito do destino ficava escondido atrás do rótulo.
    } catch (e) {
      setErroHistorico(e instanceof Error ? e.message : "Falha ao carregar");
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pag.pronto, pag.offset, pag.porPagina, origem, podeProduzir, veTodas]);

  useEffect(() => {
    void carregar();
  }, [carregar]);

  // As receitas já estão carregadas e são poucas por natureza: a janela é a
  // mesma da busca de produto, só que servida da lista da própria tela.
  const fonteReceitas = useMemo(
    () =>
      fonteDaLista(
        "Buscar receita",
        "receita",
        fichas.map((x) => ({
          id: x.id_produto,
          codigo: null,
          nome: x.produto,
          detalhe: x.status === "RASCUNHO" ? `ficha v${x.versao} · PROVISÓRIA` : `ficha v${x.versao}`,
        })),
        "nome do prato",
      ),
    [fichas],
  );

  const escolhida = fichas.find((x) => String(x.id_produto) === f.id_produto);

  async function estornarProducao(h: Producao) {
    setDesfazendo(true);
    try {
      const r = await api.post<{ message: string }>(
        `/estoque/producoes/${h.id}/estornar`, { motivo: "estorno pela tela de produção" });
      aviso.sucesso(r.message);
      setEstornando(null);
      await carregar();
    } catch (err) {
      // ⚠️ A recusa é a parte útil: "parte já foi usada" e "cancele a venda" dizem
      // o que fazer no lugar. A janela fecha para a frase ficar à vista.
      aviso.erro(err instanceof Error ? err.message : "Não foi possível estornar");
      setEstornando(null);
    } finally {
      setDesfazendo(false);
    }
  }

  async function produzir(e: FormEvent) {
    e.preventDefault();
    setSalvando(true);
    setErro("");
    setResultado(null);
    try {
      const r = await api.post<Resultado>("/estoque/producoes", {
        id_produto: Number(f.id_produto),
        quantidade: Number(f.quantidade.replace(",", ".")),
        medida: f.medida,
        id_modo: f.id_modo ? Number(f.id_modo) : null,
        id_local: f.id_local ? Number(f.id_local) : null,
        observacao: f.observacao || null,
      });
      setResultado(r);
      setF({ ...f, quantidade: "", observacao: "" });
      await carregar();
    } catch (err) {
      aviso.erro(err instanceof Error ? err.message : "Não foi possível produzir");
    } finally {
      setSalvando(false);
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="rotulo">Estoque</p>
          <h1 className="mt-1 text-[26px] font-bold tracking-tight sm:text-[30px]">Produção</h1>
          <ExplicaTela>
            Produzir baixa os ingredientes da ficha homologada e devolve o produto pronto ao
            estoque. O custo é o que <b>realmente saiu</b> hoje — se o insumo subiu, o prato
            produzido hoje custa mais.
          </ExplicaTela>
        </div>
        {/* 🔑 A agenda do dia para a bancada e o que foi produzido (23/10/2026). */}
        <div className="flex flex-wrap gap-2">
          {podeAgendar && (
            <BotaoExportar relatorio="agenda-producao" rotulo="Agenda do dia"
                           formatoPadrao="pdf" />
          )}
          <BotaoExportar relatorio="producao" rotulo="Relatório de produção"
                         // O relatório abre no que a tela mostra: da equipe ou das vendas.
                         iniciais={{ origem_producao: [origem === "EQUIPE" ? "cozinha" : "na_hora"] }} />
        </div>
      </header>

      {/* Planejar e registrar são momentos diferentes: um é a véspera, o outro
          é depois do fogão. A aba separa os dois sem virar duas telas. */}
      <nav className="flex gap-1 border-b border-linha">
        {abas.map((a) => (
          <button
            key={a}
            onClick={() => setAba(a)}
            className={`-mb-px border-b-2 px-3 py-2 text-[14.5px] ${
              aba === a
                ? "border-erva font-semibold text-erva"
                : "border-transparent text-suave hover:text-tinta"
            }`}
          >
            {a === "agenda" ? "Agenda" : "Registrar o que foi feito"}
          </button>
        ))}
      </nav>

      {erro && <Aviso tipo="erro">{erro}</Aviso>}

      {aba === "agenda" && (
        <AgendaProducao fichas={fichas} aoProduzir={() => void carregar()} />
      )}

      {resultado && (
        <Cartao
          titulo="Produção registrada"
          descricao={`Ficha v${resultado.versao_ficha} · ${resultado.quantidade} produzido(s)${
            resultado.lote ? ` · lote ${resultado.lote}` : ""}`}
          // 🔑 Etiquetas (28/09/2026): a produção é o momento natural de etiquetar —
          // a tela seguinte já vem com o produto, o lote e a quantidade.
          acao={pode("etiquetas.imprimir") ? (
            <Link href={`/etiquetas?producao=${resultado.id}`} className="btn btn-primario">
              Imprimir etiquetas
            </Link>
          ) : undefined}
        >
          <div className="grid gap-4 sm:grid-cols-3">
            {veCusto && (
              <>
                <div>
                  <p className="rotulo">Custo consumido</p>
                  <p className="mono mt-1 text-[19px]">{reais(Number(resultado.custo_total))}</p>
                </div>
                <div>
                  <p className="rotulo">Custo por unidade</p>
                  <p className="mono mt-1 text-[19px] font-bold text-erva">
                    {custo(Number(resultado.custo_unitario))}
                  </p>
                </div>
              </>
            )}
            <div className="sm:col-span-3">
              <p className="rotulo mb-1.5">Saiu do estoque</p>
              <ul className="flex flex-col gap-1 text-[14px]">
                {resultado.consumos.map((c, i) => (
                  <li key={i} className="flex justify-between gap-4 border-b border-linha py-1">
                    <span>{c.nome}</span>
                    <span className="mono">
                      {qtd(c.quantidade)}
                      {veCusto && ` · ${reais(Number(c.custo))}`}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </Cartao>
      )}

      {podeProduzir && aba === "registrar" && (
        <Cartao titulo="Registrar produção">
          {!fichas.length ? (
            <p className="text-[14.5px] text-suave">
              Nenhuma ficha homologada ainda.{" "}
              <Link href="/fichas" className="text-erva underline">
                ir para fichas técnicas
              </Link>{" "}
              — só ficha homologada pode ser produzida.
            </p>
          ) : (
            <form onSubmit={produzir} className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <Campo rotulo="O que foi produzido" className="sm:col-span-2">
                <BuscaCadastro
                  fonte={fonteReceitas}
                  required
                  selecionado={
                    f.id_produto
                      ? { id: Number(f.id_produto), rotulo: escolhida?.produto ?? "" }
                      : null
                  }
                  // 🔴 **Trocar a receita zera o destino e o modo** (169): eles ficavam da
                  // receita anterior. Fora da lista da nova, a tela MOSTRAVA "o local do
                  // produto" e ENVIAVA o local antigo; e o modo de outra ficha é recusado.
                  aoEscolher={(item: ItemBusca | null) =>
                    setF({ ...f, id_produto: item ? String(item.id) : "", id_local: "", id_modo: "" })
                  }
                />
                {escolhida && (
                  <span className="mt-1 block text-[12.5px] text-suave">
                    {/* 🔑 **O rendimento VIGENTE, não o da ficha** (migração 066).
                        Com destinos cadastrados, a mesma receita rende diferente
                        por prateleira — e era esta linha que iria mentir: ela
                        mostrava o da ficha enquanto a produção usava o do local.
                        O número vem do servidor, da MESMA conta que a produção
                        roda. */}
                    A receita rende{" "}
                    {qtd(vigente?.rendimento_qtd ?? escolhida.rendimento_qtd)}{" "}
                    {escolhida.rendimento_um ?? "un"}
                    {vigente?.rendimento_do_local && (
                      <b className="text-tinta"> nesta prateleira</b>
                    )}{" "}
                    — quantidade diferente é proporcional.
                    {/* 🔑 **Quantas RECEITAS isso dá** (15/09/2026, relatado pelo
                        dono: *"a ficha produz 65 porções, coloquei 2 e só
                        entraram 2 UN"*). A frase acima fala o rendimento na
                        unidade da RECEITA (8,535 KG) e o campo ao lado pede a
                        unidade do PRODUTO (UN): quem lê "rende 8,535" e digita
                        2 está pedindo dois cookies, não duas receitas. Este
                        número diz, em uma linha, qual das duas coisas vai
                        acontecer — e vem do servidor, da mesma conta que a
                        produção roda. */}
                    {/* 🔑 **A tradução, nos dois sentidos.** Quem pede em
                        receitas precisa ver quanto entra na prateleira; quem
                        pede em porções precisa ver quantas voltas da receita
                        isso dá — é o número que divide o consumo. Vem do
                        servidor, da mesma conta que a produção roda. */}
                    {vigente?.lotes !== undefined && vigente.lotes > 0 && (
                      <b className="block text-tinta">
                        {f.medida !== "PORCOES"
                          ? `${qtd(vigente.lotes)} receita(s) = ${qtd(vigente.quantidade ?? 0)} ${
                              vigente.um_estoque ?? "un"
                            }`
                          : `${qtd(vigente.quantidade ?? 0)} ${vigente.um_estoque ?? "un"} = ${qtd(
                              vigente.lotes,
                            )} receita(s)`}
                      </b>
                    )}
                  </span>
                )}
              </Campo>
              <Campo rotulo="Entra em" className="sm:col-span-2">
                <select
                  className="campo"
                  id="producao-destino"
                  value={f.id_local}
                  onChange={(e) => setF({ ...f, id_local: e.target.value })}
                >
                  <option value="">— o local do produto —</option>
                  {locaisOferecidos.map((l) => (
                    <option key={l.id} value={l.id}>
                      {l.nome}
                    </option>
                  ))}
                </select>
                {/* 🔑 **As duas pontas, escritas** (137): "Produz: Confeitaria → Entra em:
                    Estoque Cafeteria". Quem produz e onde o pronto fica podem ser
                    setores diferentes, e a tela tem de dizer isso antes do clique. */}
                {vigente && (vigente.setor_que_produz || vigente.local_destino) && (
                  <span className="mt-1.5 block text-[13px] text-suave" id="producao-pontas">
                    {vigente.setor_que_produz ? `Produz: ${vigente.setor_que_produz} → ` : ""}
                    Entra em: <b className="text-tinta">{vigente.local_destino ?? "—"}</b>
                  </span>
                )}
              </Campo>
              {/* 🔑 **O MODO de rendimento** (16/09/2026, pedido do dono: *"este
                  será o modo que será selecionado ao agendar ou produzir"*). Ele
                  vem escolhido pela prateleira ou pelo setor de destino, e trocá-lo
                  já traz a quantidade que se costuma produzir nele.
                  ⚠️ **Só aparece quando a ficha TEM modos.** Quase nenhuma tem, e
                  um seletor de um item é um controle que não controla nada. */}
              {!!vigente?.modos?.length && (
                <Campo
                  rotulo="Modo de rendimento"
                  className="sm:col-span-2"
                  dica={
                    vigente.modo
                      ? `${vigente.modo} — a receita rende ${qtd(
                          vigente.rendimento_qtd,
                        )} ${escolhida?.rendimento_um ?? "un"}`
                      : undefined
                  }
                >
                  <select
                    className="campo"
                    value={f.id_modo}
                    onChange={(e) => {
                      const escolhido = vigente.modos?.find(
                        (m) => String(m.id) === e.target.value,
                      );
                      // ⚠️ A quantidade sugerida entra AQUI, na escolha, e não na
                      // resposta do servidor: vinda de lá ela sobrescreveria o que
                      // a pessoa está digitando a cada tecla.
                      setF({
                        ...f,
                        id_modo: e.target.value,
                        medida: escolhido?.quantidade_sugerida ? "PORCOES" : f.medida,
                        quantidade: escolhido?.quantidade_sugerida
                          ? String(escolhido.quantidade_sugerida)
                          : f.quantidade,
                      });
                    }}
                  >
                    <option value="">Padrão — a receita toda</option>
                    {vigente.modos.map((m) => (
                      <option key={m.id} value={m.id}>
                        {m.nome}
                        {m.local ? ` · ${m.local}` : m.setor ? ` · ${m.setor}` : ""}
                      </option>
                    ))}
                  </select>
                </Campo>
              )}
              <Campo rotulo="Quantidade produzida">
                <input
                  className="campo mono"
                  type="number"
                  step="0.001"
                  min="0.001"
                  required
                  value={f.quantidade}
                  onChange={(e) => setF({ ...f, quantidade: e.target.value })}
                />
              </Campo>
              {/* 🔑 **A medida tem CAMPO PRÓPRIO** (15/09/2026, pedido do dono).
                  "2" sozinho não distingue dois cookies de duas receitas de 65 —
                  e foi essa ambiguidade que fez uma produção inteira entrar como
                  duas unidades. ⚠️ A primeira versão enfiava o seletor dentro do
                  campo do número: o `.campo` tem 16px de fonte (para o iPhone
                  não dar zoom), e "porções (UN)" nessa fonte não cabe em uma
                  fração de coluna — o seletor estourava a linha e sobrava meia
                  dúzia de caracteres para digitar a quantidade. Dois campos
                  lado a lado é o padrão de toda outra tela da casa. */}
              <Campo
                rotulo="Medida"
                dica={
                  f.medida === "RECEITAS"
                    ? "voltas inteiras da ficha"
                    : f.medida === "RENDIMENTO"
                      ? `na unidade em que a receita rende${
                          escolhida?.rendimento_um ? ` (${escolhida.rendimento_um})` : ""
                        }`
                      : `na unidade do produto${
                          vigente?.um_estoque ? ` (${vigente.um_estoque})` : ""
                        }`
                }
              >
                <select
                  className="campo"
                  value={f.medida}
                  onChange={(e) =>
                    setF({ ...f, medida: e.target.value as "PORCOES" | "RECEITAS" | "RENDIMENTO" })
                  }
                >
                  <option value="PORCOES">porções</option>
                  <option value="RECEITAS">receitas</option>
                  {/* 🔑 **A terceira forma de dizer quanto** (08/10/2026, pedido do
                      dono: *"a receita rende 10 kg, em 20 porções. Gostaria de ter
                      a opção de produzir 5 kg"*). O rótulo leva a unidade da
                      receita, que é o que a pessoa vai digitar. */}
                  <option value="RENDIMENTO">
                    no rendimento{escolhida?.rendimento_um ? ` (${escolhida.rendimento_um})` : ""}
                  </option>
                </select>
              </Campo>
              <Campo rotulo="Observação" className="sm:col-span-2">
                <input
                  className="campo"
                  value={f.observacao}
                  onChange={(e) => setF({ ...f, observacao: e.target.value })}
                />
              </Campo>
              <div className="flex items-end">
                <button className="btn btn-primario" type="submit" aria-busy={salvando} disabled={salvando}>
                  {salvando ? "Produzindo…" : "Produzir"}
                </button>
              </div>
            </form>
          )}
        </Cartao>
      )}

      {aba === "registrar" && <Cartao
        titulo={veTodas ? "Produções recentes" : "O que eu produzi"}
        acao={veTodas ? (
          <div className="seg-grade" role="group" aria-label="Quais produções">
            {(["EQUIPE", "VENDAS"] as const).map((o) => (
              <button key={o} type="button" data-origem={o} aria-pressed={origem === o}
                      onClick={() => { setHistorico(null); setOrigem(o); }}>
                {o === "EQUIPE" ? "Da equipe" : "Automáticas das vendas"}
              </button>
            ))}
          </div>
        ) : undefined}
      >
        {erroHistorico ? (
          <p className="text-[14px] text-suave">{erroHistorico}</p>
        ) : !historico ? (
          <Carregando />
        ) : !historico.length ? (
          <Vazio>Nenhuma produção registrada ainda.</Vazio>
        ) : (
          <div className="grid-rolante">
            <table className="tabela">
              <thead>
                <tr>
                  <th>Quando</th>
                  <th>Produto</th>
                  <th>Local</th>
                  <th className="num">Qtd</th>
                  {veCusto && <th className="num">Custo total</th>}
                  {veCusto && <th className="num">Por unidade</th>}
                  <th>Ficha</th>
                  {podeEstornar && <th />}
                </tr>
              </thead>
              <tbody>
                {historico.map((h) => (
                  <tr key={h.id} className={h.estornada ? "text-suave" : ""}>
                    <td className="mono whitespace-nowrap text-[13px]">
                      {new Date(h.data).toLocaleString("pt-BR", {
                        day: "2-digit",
                        month: "2-digit",
                        hour: "2-digit",
                        minute: "2-digit",
                      })}
                    </td>
                    <td><LinkProduto id={h.id_produto} className="font-semibold">{h.produto}</LinkProduto></td>
                    <td className="text-suave">{h.local}</td>
                    <td className="num">{qtd(h.quantidade)}</td>
                    {veCusto && <td className="num">{reais(Number(h.custo_total))}</td>}
                    {veCusto && (
                      <td className="num font-semibold">{custo(Number(h.custo_unitario))}</td>
                    )}
                    <td>
                      <Etiqueta>v{h.versao_ficha}</Etiqueta>
                      {/* ⚠️ A linha FICA na lista: produção desfeita continua sendo
                          história, e sumir com ela esconderia o que aconteceu. */}
                      {h.estornada && (
                        <span className="ml-2"><Etiqueta cor="alerta">estornada</Etiqueta></span>
                      )}
                    </td>
                    {podeEstornar && (
                      <td className="text-right">
                        {!h.estornada && (
                          <button
                            type="button"
                            className="link-acao link-acao-erro"
                            onClick={() => setEstornando(h)}
                          >
                            estornar
                          </button>
                        )}
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <Paginacao p={pag} rotulo="produções" />
      </Cartao>}

      {estornando && (
        <Confirmacao
          titulo="Estornar esta produção?"
          perigo
          rotuloConfirmar="Estornar"
          ocupado={desfazendo}
          aoConfirmar={() => void estornarProducao(estornando)}
          aoCancelar={() => setEstornando(null)}
        >
          <p>
            <b>{qtd(estornando.quantidade)}</b> de <b>{estornando.produto}</b> saem de{" "}
            {estornando.local} e os insumos que a receita consumiu voltam para o estoque.
          </p>
          <p className="mt-2 text-[13.5px] text-suave">
            Nada é apagado: cada movimento ganha o seu estorno, e a produção continua na
            lista, marcada como estornada.
          </p>
        </Confirmacao>
      )}
    </div>
  );
}
