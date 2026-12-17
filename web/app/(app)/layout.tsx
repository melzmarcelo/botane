"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { Suspense, useEffect, useMemo, useState } from "react";
import { ProvedorSessao, useSessao } from "@/lib/sessao";
import { api, definirUnidade, urlArquivo } from "@/lib/api";
import FaixaEscopo from "@/components/faixa-escopo";
import { corDaLoja } from "@/lib/escopo";
import { abrirBuscaDeTelas, EVENTO_EMPRESA } from "@/lib/eventos";
import { NOME_SISTEMA } from "@/lib/marca";
import { INICIO, blocosDoGrupo, montarMenu, telasDisponiveis, type ItemMenu, GRUPOS_SOLTOS, SECAO_DO_GRUPO } from "@/lib/menu";
import { inicioDaEquipe } from "@/lib/tarefas";
import { Carregando } from "@/components/ui";
import { ConviteInstalar } from "@/components/pwa";
import { ProvedorAvisos } from "@/components/aviso-flutuante";
import BarraSuperior from "@/components/barra-superior";
import BarraInferior from "@/components/barra-inferior";
import BarraNavegacao from "@/components/barra-navegacao";
import PaletaTelas from "@/components/paleta-telas";
import Rolagem from "@/components/rolagem";
import { VigiaDeValores } from "@/components/ocultar-valores";
import Icone from "@/components/icone";
import { useEhComputador } from "@/lib/midia";

/**
 * 🔑 **O MENU saiu daqui em 15/09/2026** e mora em `lib/menu.ts`: a mesma
 * lista passou a servir ao menu lateral e à busca do `Ctrl+K`
 * fixados. Lista de navegação duplicada é lista que diverge — a tela nova
 * entra numa e não na outra, e a busca vira uma coisa em que não se confia.
 */

const CHAVE_MENU = "botane.menu";
const CHAVE_RECOLHIDO = "botane.menu.recolhido";

/**
 * A marca — e, embaixo dela, em que LOJA se está.
 *
 * 🔑 **A loja é legenda da empresa, não item de menu.** Ela vivia no topo do
 * menu lateral, do tamanho de um rótulo de seção, e no celular só aparecia com
 * a gaveta aberta — ou seja, justamente quem tem duas lojas não via em qual
 * estava sem abrir o menu. Aqui ela fica sempre à vista, e a hierarquia diz o
 * que é: o nome da casa em cima, a loja embaixo, menor.
 */
function Marca({
  logo,
  nome,
  loja,
  quebra = false,
}: {
  logo: string | null;
  nome: string;
  loja?: React.ReactNode;
  /** 1.5.02: na lateral o nome quebra em duas linhas em vez de ser cortado. */
  quebra?: boolean;
}) {
  return (
    <span className="flex min-w-0 items-center gap-2">
      {logo ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={logo} alt="" className="h-8 w-8 shrink-0 rounded object-contain" />
      ) : null}
      <span className="flex min-w-0 flex-col leading-none">
        <span className={`marca-nome text-[21px] ${quebra ? "leading-[1.1]" : "truncate"}`}>{nome}</span>
        {loja}
      </span>
    </span>
  );
}

function Casca({ children }: { children: React.ReactNode }) {
  const { eu, carregando, semConexao, recarregar, pode, unidade } = useSessao();
  // ⚠️ Antes de qualquer retorno antecipado (regra dos hooks).
  const computador = useEhComputador();
  const caminho = usePathname();
  const router = useRouter();
  // 🔑 **A tela simples da equipe** (172): sem menu lateral nem busca, abre direto nas tarefas.
  // ⚠️ Muda só o que se vê. O endereço de outra tela continua abrindo, e quem barra é a rota.
  const simples = !!eu?.tela_simples;
  const paraTarefas = simples && caminho === "/";
  useEffect(() => {
    if (paraTarefas) router.replace(inicioDaEquipe(pode));
  }, [paraTarefas, pode, router]);
  const [aberto, setAberto] = useState(false);
  // Quais grupos do menu estão abertos. Fica no navegador porque é preferência
  // de quem usa: quem só mexe em estoque abre estoque uma vez e pronto.
  const [abertos, setAbertos] = useState<Record<string, boolean>>({});
  // 🔑 **O menu recolhido em ícones** (layout novo, 05/11/2026 — o ☰ do protótipo). Só no
  // computador; no celular o mesmo botão abre a gaveta. Preferência de quem usa: fica no navegador.
  const [recolhido, setRecolhido] = useState(false);

  useEffect(() => {
    try {
      setAbertos(JSON.parse(localStorage.getItem(CHAVE_MENU) ?? "{}"));
      setRecolhido(localStorage.getItem(CHAVE_RECOLHIDO) === "1");
    } catch {
      setAbertos({});
    }
  }, []);
  const mudarRecolhido = (v: boolean) => {
    setRecolhido(v);
    try { localStorage.setItem(CHAVE_RECOLHIDO, v ? "1" : "0"); } catch { /* sem armazenamento, vale só agora */ }
  };

  /**
   * Abre ou fecha um grupo.
   *
   * Recebe o estado que está na tela, e não só o que está guardado: o grupo da
   * página aberta começa expandido sem ninguém ter clicado nele, e sem isso o
   * primeiro clique gravaria "abrir" no que já está aberto — o grupo não
   * fecharia.
   */
  const alternarGrupo = (grupo: string, expandidoAgora: boolean) =>
    setAbertos((atuais) => {
      const novos = { ...atuais, [grupo]: !expandidoAgora };
      localStorage.setItem(CHAVE_MENU, JSON.stringify(novos));
      return novos;
    });
  const [marca, setMarca] = useState<{ nome: string; logo: string | null }>({
    nome: "",
    logo: null,
  });

  // Fecha a gaveta ao navegar — no celular ela cobre a tela inteira.
  useEffect(() => setAberto(false), [caminho]);

  useEffect(() => {
    const fechar = (e: KeyboardEvent) => e.key === "Escape" && setAberto(false);
    window.addEventListener("keydown", fechar);
    return () => window.removeEventListener("keydown", fechar);
  }, []);

  useEffect(() => {
    if (!eu) return;
    const buscarMarca = () =>
      api
        .get<{ nome_fantasia: string | null; razao_social: string | null; logo_url: string | null }>(
          "/empresa",
        )
        .then((e) =>
          setMarca({
            nome: e.nome_fantasia || e.razao_social || NOME_SISTEMA,
            logo: urlArquivo(e.logo_url),
          }),
        )
        .catch(() => {});

    void buscarMarca();
    // A tela de empresa avisa quando o nome ou a logo mudam — sem isso o topo
    // só atualizaria no próximo carregamento da página.
    const ouvir = () => void buscarMarca();
    window.addEventListener(EVENTO_EMPRESA, ouvir);
    return () => window.removeEventListener(EVENTO_EMPRESA, ouvir);
  }, [eu]);

  if (carregando) {
    return (
      <main className="flex min-h-screen items-center justify-center">
        <p className="rotulo">carregando…</p>
      </main>
    );
  }
  if (!eu && semConexao) return <SemConexao motivo={semConexao} tentar={recarregar} />;
  if (!eu) return null;

  const loja = eu.unidades[0];

  // Com uma loja só, é legenda; com mais de uma, é escolha — e a escolha fica no
  // mesmo lugar onde a legenda estaria, que é onde se olha para saber onde se está.
  // ⚠️ O valor marcado vem da SESSÃO, que aplica a mesma regra do servidor.
  // `unidadeAtual()` sozinho é nulo até alguém mexer no seletor, e o "primeiro
  // da lista" como reserva não é o padrão do servidor quando a matriz não é a
  // de menor id — o seletor mostraria uma loja e o pedido iria para outra.
  const daLoja =
    eu.unidades.length > 1 ? (
      // 🔑 **A loja é uma ETIQUETA à direita da barra** (29/09/2026, pedido do dono, a partir do
      // protótipo da tela inicial). Com várias lojas a etiqueta É o seletor — o mesmo lugar para
      // ver e para trocar.
      // 🔑 (09/12/2026, pedido do dono: "a seleção de qual loja está posicionado não é muito visível") A
      // etiqueta ganhou o rótulo "Loja" e a COR da loja (`corDaLoja`), a mesma da faixa de cada tela.
      <label className="flex items-center gap-1.5">
      <span className="hidden text-[12px] font-semibold text-suave sm:inline">Loja</span>
      <select
        id="seletor-loja"
        className="etiqueta-loja etiqueta-loja-cor max-w-[200px] cursor-pointer truncate"
        style={{ borderColor: corDaLoja(unidade, eu.unidades).forte, background: corDaLoja(unidade, eu.unidades).claro,
                 color: corDaLoja(unidade, eu.unidades).forte }}
        value={String(unidade)}
        aria-label="Loja"
        onChange={(e) => {
          definirUnidade(Number(e.target.value));
          // Recarrega a página inteira de propósito: cada tela já buscou saldo,
          // alerta e apuração da loja anterior, e atualizar uma por uma deixaria
          // número de loja trocada na tela até a próxima navegação.
          window.location.reload();
        }}
      >
        {eu.unidades.map((u) => (
          <option key={u.id} value={u.id}>
            {u.apelido ?? u.nome}
          </option>
        ))}
      </select>
      </label>
    ) : loja ? (
      <span className="etiqueta-loja max-w-[180px] truncate">{loja.apelido ?? loja.nome}</span>
    ) : null;

  // 🔑 1.5.02: no computador, a moldura do protótipo — sem barra no topo; marca, loja, busca e quem
  // entrou moram na lateral. A tela simples da equipe (sem menu) continua com a barra.
  const moldura = computador && !simples;

  const navegacao = (
    <MenuLateral
      enviaAoPdv={!!eu?.enviar_ao_pdv}
      variasLojas={(eu?.unidades.length ?? 0) > 1}
      temReservas={!!eu?.reservas_ligado}
      programador={!!eu?.programador}
      desligadas={eu?.telas_desligadas}
      caminho={caminho}
      pode={pode}
      abertos={abertos}
      alternarGrupo={alternarGrupo}
      aoNavegar={() => setAberto(false)}
      recolhido={recolhido}
      expandir={() => mudarRecolhido(false)}
    />
  );

  // 🔑 **O bloco de usuário saiu do pé do menu e foi para o topo.** Aqui ele
  // era texto com dois botões pequenos, e no celular — onde a gaveta nasce
  // fechada — sair do sistema exigia abrir o menu e rolar até o fim. Agora vive
  // em `BarraSuperior`, no canto superior direito, que é onde todo mundo já
  // procura. O menu lateral voltou a ser só navegação.

  return (
    <div className="min-h-screen">
      {/* A barra do topo atravessa a tela inteira — inclusive no desktop, onde
          antes só existia no celular. É ela que carrega a marca e quem entrou. */}
      {!moldura && <BarraSuperior
        marca={<Marca logo={marca.logo} nome={marca.nome} />}
        loja={daLoja}
        aoAbrirMenu={simples ? undefined : () => {
          // No computador o ☰ recolhe/expande a lateral; no celular abre a gaveta.
          if (window.matchMedia("(min-width: 1024px)").matches) mudarRecolhido(!recolhido);
          else setAberto(true);
        }}
      />}

      {/* ⚠️ **276px, e nao 240** (15/09/2026, relatado pelo dono: *"alguns itens
          cortaram a descricao"*). Com o icone (e, na epoca, o alfinete), a coluna de 240
          deixava ~169px para o texto — e "Saldos e movimentos", "Exportacao
          para o PDV" e "Papeis e permissoes" nao cabiam. Nome de tela cortado
          obriga a pessoa a adivinhar o destino, que e o contrario do que um
          menu faz. */}
      <div className={simples ? "" : `esqueleto lg:grid ${recolhido ? "lg:grid-cols-[76px_minmax(0,1fr)]" : "lg:grid-cols-[276px_minmax(0,1fr)]"}`}>
      {aberto && !simples && (
        <div
          className="fixed inset-0 z-40 bg-tinta/35 lg:hidden"
          onClick={() => setAberto(false)}
          aria-hidden
        />
      )}

      {/* ⚠️ `top-16` e `h-[calc(100vh-4rem)]`: a barra do topo tem 64px desde a 1.3.0, e sem
          descontá-los o menu ficava com o próprio topo escondido atrás dela. */}
      {!simples && <aside
        className={`fixed inset-y-0 left-0 z-50 flex w-[292px] flex-col overflow-y-auto border-r border-linha bg-lateral transition-transform duration-200 lg:sticky lg:top-0 lg:z-auto lg:h-[calc(100vh-2rem)] lg:w-auto lg:translate-x-0 ${recolhido ? "menu-recolhido" : ""} ${
          aberto ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        {/* No desktop a marca já está na barra do topo — repeti-la aqui seria o
            mesmo nome duas vezes na mesma linha do olho. Na gaveta do celular
            ela fica, porque a gaveta COBRE a barra. */}
        <div className="flex shrink-0 items-center justify-between gap-2 px-5 pb-4 pt-5 lg:hidden">
          <Marca logo={marca.logo} nome={marca.nome} />
          <button
            className="link-acao lg:hidden"
            onClick={() => setAberto(false)}
            aria-label="Fechar menu"
          >
            fechar
          </button>
        </div>

        {/* 🔑 1.5.02 (protótipo): no computador, a marca com "Gestão" embaixo, a loja e o botão de
            recolher no alto da lateral. */}
        {moldura && (
          <div className="lateral-topo flex shrink-0 flex-col gap-3 px-5 pb-1 pt-6">
            <div className="flex items-center justify-between gap-2">
              <span className="pe-lateral-texto min-w-0">
                <Marca logo={marca.logo} nome={marca.nome} quebra
                       loja={<span className="marca-sub mt-1.5">Gestão</span>} />
              </span>
              <button type="button" onClick={() => mudarRecolhido(!recolhido)}
                      aria-label={recolhido ? "Abrir o menu" : "Recolher o menu"} title={recolhido ? "Abrir o menu" : "Recolher o menu"}
                      className="flex h-9 w-9 shrink-0 items-center justify-center rounded-[10px] text-suave hover:bg-[#e8e1d3] hover:text-tinta">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"
                     strokeLinecap="round" aria-hidden><path d={recolhido ? "M9 6l6 6-6 6" : "M15 6l-6 6 6 6"} /></svg>
              </button>
            </div>
            {daLoja && <div className="pe-lateral-texto lateral-loja">{daLoja}</div>}
          </div>
        )}

        {/* min-h-0 + overflow no meio: sem isso o flex comprime os grupos do menu
            quando ele cresce, e os rótulos se sobrepõem. */}
        <div className="min-h-0 flex-1 overflow-y-auto">{navegacao}</div>

        {/* Quem entrou, no pé — o menu dele abre para cima. */}
        {moldura && <BarraSuperior variante="lateral" marca={null} aoAbrirMenu={() => {}} />}
      </aside>}

      {/* ⚠️ `pb-14`: o rodapé é FIXO, então ele não empurra nada — sem a folga,
          o último botão de um formulário fica atrás dele.
          ⚠️ **No celular a folga é MAIOR** (`pb-28`): lá são duas barras fixas,
          a de navegação sobre a da versão. Sem isto o último botão do
          formulário nasce embaixo da navegação — e o defeito só apareceria no
          telefone, que é onde ninguém testa primeiro. */}
      <main className={`min-w-0 px-4 py-6 pb-28 sm:px-6 lg:px-10 lg:py-9 ${simples ? "" : "lg:pb-14"}`}>
        <div className="mx-auto max-w-[1360px]">
          {/* 🔑 **A fronteira de Suspense que o `useSearchParams` exige.**
              As listas guardam filtro, página e "por página" na URL — é o que
              faz o voltar do navegador restaurar tudo.
              ⚠️ **Sem esta fronteira, o BUILD DE PRODUÇÃO quebra**, não o
              desenvolvimento: em `next dev` as rotas são montadas sob demanda e
              o hook não suspende, então tudo parece funcionar. É o próprio
              manual do Next que avisa ("a static page that calls
              useSearchParams from a Client Component must be wrapped in a
              Suspense boundary, otherwise the build fails"). Aqui em cima ela
              cobre as catorze listas de uma vez — e o custo, a página deixar de
              ser pré-renderizada, é zero neste app: tudo já é cliente atrás do
              login. */}
          {/* ⚠️ A caminho das tarefas, o Início nem monta: ele buscaria o painel inteiro à toa. */}
          {/* 🔑 (09/12/2026) De quem é o que a tela mostra: a loja, a empresa ou a rede (`lib/escopo.ts`). */}
          <Suspense fallback={null}>{!paraTarefas && !simples && <FaixaEscopo />}</Suspense>
          <Suspense fallback={<Carregando />}>{paraTarefas ? <Carregando /> : children}</Suspense>

          {/* 🔑 **Depois do conteúdo, e não antes** (14/09/2026). Ele vinha no
              topo e aparecia TARDE — o `beforeinstallprompt` é disparado pelo
              navegador quando ele quer —, empurrando a página inteira 78px para
              baixo depois que ela já estava sendo lida. Quem estava prestes a
              clicar numa linha clicava noutra.
              ⚠️ Foi a bateria que expôs: a rolagem que posiciona a lista ao virar
              de página era calculada ANTES do convite chegar, e o topo do cartão
              parava fora da vista. O defeito era do convite, não da rolagem.
              ⚠️ Aqui embaixo ele continua aparecendo sozinho e sem deslocar nada:
              não há conteúdo depois dele para empurrar. */}
          <ConviteInstalar />
        </div>
      </main>
      </div>

      {/* 🔑 **No celular, as telas do dia a dia a um toque** (14/09/2026). A
          gaveta continua existindo — ela só deixa de ser o único caminho. */}
      <BarraNavegacao />
      <BarraInferior />

      {/* 🔑 **A busca de telas** (`Ctrl+K`, 15/09/2026). Fica aqui em cima, e
          não dentro do menu: o atalho de teclado tem de valer com a gaveta
          fechada, que é o estado normal no computador. */}
      {!simples && <PaletaTelas />}
      {/* Voltar devolve a tela onde a pessoa estava. ⚠️ Dentro de `Suspense`: o
          componente lê a query da URL, e sem a fronteira o Next recusa compilar
          as páginas estáticas da casca. */}
      <Suspense fallback={null}>
        <Rolagem />
        {/* Melhoria #7: borra os valores em reais quando o olho do topo está fechado. */}
        <VigiaDeValores />
      </Suspense>
    </div>
  );
}

export default function LayoutApp({ children }: { children: React.ReactNode }) {
  return (
    <ProvedorSessao>
      <ProvedorAvisos>
        <Casca>{children}</Casca>
      </ProvedorAvisos>
    </ProvedorSessao>
  );
}

/** O menu, num componente à parte — a casca já é grande o bastante. */
function MenuLateral({
  caminho,
  pode,
  enviaAoPdv,
  variasLojas,
  temReservas,
  programador,
  desligadas,
  abertos,
  alternarGrupo,
  aoNavegar,
  recolhido,
  expandir,
}: {
  /** 180: a Liberação de telas e as telas que a instalação desligou. */
  programador: boolean;
  desligadas?: string[];
  caminho: string;
  pode: (chave: string) => boolean;
  /** Dica de interface: item de menu para recurso desligado é porta que não leva a nada. */
  enviaAoPdv: boolean;
  /** A casa tem mais de uma loja que esta pessoa enxerga. */
  variasLojas: boolean;
  temReservas: boolean;
  abertos: Record<string, boolean>;
  alternarGrupo: (grupo: string, expandidoAgora: boolean) => void;
  aoNavegar: () => void;
  /** A lateral está em ícones (computador). Clicar num grupo a expande. */
  recolhido: boolean;
  expandir: () => void;
}) {
  const chaveDesligadas = (desligadas ?? []).join("|");
  const ambiente = { pode, enviaAoPdv, variasLojas, temReservas, programador,
                     desligadas: new Set(desligadas ?? []) };
  const entradas = useMemo(
    () => montarMenu(ambiente),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [pode, enviaAoPdv, variasLojas, temReservas, programador, chaveDesligadas],
  );
  const telas = useMemo(
    () => telasDisponiveis(ambiente),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [pode, enviaAoPdv, variasLojas, temReservas, programador, chaveDesligadas],
  );

  /**
   * Uma linha do menu.
   *
   * 🔑 **Os atalhos fixados saíram em 05/10/2026** (pedido do dono): a seção
   * "Seus atalhos" e o alfinete de cada linha. O menu voltou a ser a busca, o
   * Início e os grupos — quem quer chegar rápido usa o `Ctrl+K`.
   */
  const linha = (item: ItemMenu) => {
    const ativo = caminho === item.href;
    return (
      <div key={item.href} className="menu-linha">
        <Link
          href={item.href}
          // A gaveta do celular fecha por mudança de CAMINHO, e as quatro
          // tabelas de apoio compartilham o mesmo: sem fechar aqui, trocar de
          // aba deixava o menu por cima.
          onClick={aoNavegar}
          aria-current={ativo ? "page" : undefined}
          title={recolhido ? item.nome : undefined}
          className={`menu-item ${ativo ? "menu-item-ativo" : ""}`}
        >
          <span className="menu-ico">
            <Icone nome={item.icone} />
          </span>
          <span className="truncate">{item.nome}</span>
        </Link>
      </div>
    );
  };

  return (
    // ⚠️ A folga do topo vive no `nav`, e não no `aside`: com a marca e a loja
    // na barra superior, a busca é o primeiro elemento da lateral e encostaria
    // na borda de baixo da barra — dois blocos colados, sem respiro entre eles.
    <nav className="px-3 pb-5 pt-4">
      {/* 🔑 **A busca abre o menu inteiro em três teclas.** Ela não desfaz a
          regra dos grupos recolhidos: torna-a irrelevante, porque quem sabe
          para onde vai deixa de navegar pela árvore. */}
      {/* 🔑 1.3.0: no computador a busca foi para a barra do topo (`BarraSuperior`, que
          leva o `id="menu-busca"`); esta fica para a gaveta do celular. */}
      {/* 🔑 1.5.02: sem a barra do topo, a busca é a da lateral em todo tamanho, e leva o id da bateria. */}
      <button type="button" id="menu-busca" className="menu-busca" onClick={abrirBuscaDeTelas}>
        <Icone nome="lupa" tamanho={16} />
        <span>Buscar tela…</span>
        {/* ⚠️ Só no ponteiro: no telefone não há `Ctrl`, e anunciar um atalho
            que não existe ali é ruído. */}
        <span className="menu-tecla hidden lg:inline">CTRL K</span>
      </button>

      {/* Fora de grupo: a primeira tela não se abre com um clique a mais. */}
      {linha(INICIO)}

      {entradas.map((e, i) => {
        // 🔑 O título da seção nasce onde ela começa (layout novo, 05/11/2026).
        const secao = SECAO_DO_GRUPO[e.grupo];
        const titulo = secao && secao !== SECAO_DO_GRUPO[entradas[i - 1]?.grupo ?? ""]
          ? <p key={`s-${secao}`} className="secao-menu">{secao}</p> : null;
        const corpo = e.tipo === "item" ? (
          // Grupo que sobrou com um item só — ver `montarMenu`.
          linha(e.item)
        ) : GRUPOS_SOLTOS.has(e.grupo) ? (
          <div key={e.grupo}>{e.itens.map((it) => linha(it))}</div>
        ) : (
          <div key={e.grupo} className="mb-0.5 shrink-0">
            {/* 🔑 **O padrão é RECOLHIDO — todos.** O grupo da tela aberta já veio
                expandido sozinho, e o efeito era um menu que ia abrindo grupos
                conforme se navegava: ao fim de dez minutos estavam todos abertos, e
                a lista de vinte itens não cabia mais na altura da tela. A pista de
                "você está aqui" não se perde — o título do grupo fica verde, e ele
                continua abrindo com um clique. */}
            {(() => {
              const expandido = abertos[e.grupo] ?? false;
              const temAtivo = e.itens.some((i) => i.href === caminho);
              // 🔑 **Sem a contagem ao lado do grupo** (29/09/2026, pedido do dono, a partir do
              // protótipo da tela inicial): o nome e a seta bastam.
              return (
                <>
                  <button
                    type="button"
                    aria-expanded={expandido}
                    title={recolhido ? e.grupo : undefined}
                    onClick={() => {
                      // Recolhida, a lateral se abre já com o grupo aberto.
                      if (recolhido) {
                        expandir();
                        if (!expandido) alternarGrupo(e.grupo, false);
                        return;
                      }
                      alternarGrupo(e.grupo, expandido);
                    }}
                    className={`menu-grupo ${temAtivo ? "menu-grupo-ativo" : ""}`}
                  >
                    <span className="menu-ico">
                      <Icone nome={e.icone} />
                    </span>
                    <span>{e.grupo}</span>
                    <svg
                      viewBox="0 0 10 6"
                      aria-hidden="true"
                      className={`ml-auto h-[6px] w-[10px] shrink-0 opacity-70 transition-transform duration-200 ${
                        expandido ? "" : "-rotate-90"
                      }`}
                    >
                      <path d="M1 1l4 4 4-4" fill="none" stroke="currentColor" strokeWidth="1.6"
                            strokeLinecap="round" strokeLinejoin="round" />
                    </svg>
                  </button>
                  <div className={`menu-filhos pb-1.5 ${expandido ? "" : "hidden"}`}>
                    {blocosDoGrupo(e.itens).map((b) => {
                      if (b.tipo === "item") return linha(b.item);
                      // 🔑 **O subgrupo segue a regra do grupo**: recolhido por
                      // padrão, e verde quando a tela aberta está lá dentro.
                      const chave = `${e.grupo} › ${b.nome}`;
                      const aberto = abertos[chave] ?? false;
                      const ativo = b.itens.some((i) => i.href === caminho);
                      return (
                        <div key={chave}>
                          <button
                            type="button"
                            aria-expanded={aberto}
                            onClick={() => alternarGrupo(chave, aberto)}
                            className={`menu-grupo menu-subgrupo ${ativo ? "menu-grupo-ativo" : ""}`}
                          >
                            <span className="menu-ico">
                              <Icone nome={b.icone} />
                            </span>
                            <span>{b.nome}</span>
                            <svg
                              viewBox="0 0 10 6"
                              aria-hidden="true"
                              className={`ml-auto h-[6px] w-[10px] shrink-0 opacity-70 transition-transform duration-200 ${
                                aberto ? "" : "-rotate-90"
                              }`}
                            >
                              <path d="M1 1l4 4 4-4" fill="none" stroke="currentColor" strokeWidth="1.6"
                                    strokeLinecap="round" strokeLinejoin="round" />
                            </svg>
                          </button>
                          <div className={`menu-filhos ${aberto ? "" : "hidden"}`}>
                            {b.itens.map((i) => linha(i))}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </>
              );
            })()}
          </div>
        );
        return titulo ? [titulo, corpo] : corpo;
      })}
    </nav>
  );
}


/**
 * O sistema não respondeu ao abrir — e a sessão continua (v1.2.0).
 *
 * ⚠️ Tenta de novo sozinho a cada 5 s: no deploy a API volta em um ou dois minutos, e no
 * celular o sinal volta sem ninguém tocar em nada. O botão é para quem não quer esperar.
 */
function SemConexao({ motivo, tentar }: { motivo: string; tentar: () => Promise<void> }) {
  const [tentando, setTentando] = useState(false);
  useEffect(() => {
    const t = setInterval(() => void tentar(), 5000);
    return () => clearInterval(t);
  }, [tentar]);
  return (
    <main className="flex min-h-screen items-center justify-center p-6" id="sem-conexao">
      <div className="max-w-[420px] text-center">
        <h1 className="text-[20px] font-semibold">Sem conexão com o sistema agora</h1>
        <p className="mt-2 text-[14px] text-suave">
          Sua sessão continua aberta — assim que a conexão voltar, a tela abre sozinha.
        </p>
        <p className="mt-1 text-[12.5px] text-suave">{motivo}</p>
        <button className="btn btn-primario mt-5" disabled={tentando} aria-busy={tentando}
                onClick={async () => { setTentando(true); try { await tentar(); } finally { setTentando(false); } }}>
          {tentando ? "…" : "Tentar de novo"}
        </button>
      </div>
    </main>
  );
}
