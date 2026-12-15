"use client";

/**
 * Cliente único de API. Nenhuma tela chama fetch direto — é a regra da casa.
 * Cuida do token, renova sozinho quando o access expira e derruba a sessão
 * quando nem o refresh vale mais.
 */

const BASE = process.env.NEXT_PUBLIC_API ?? "http://127.0.0.1:9200";

/** O endereço da API, para quem precisa falar com ela FORA do cliente — o
    rodapé lê `/saude`, que é rota pública e não passa por token nem por
    renovação. */
export const BASE_API = BASE;

const CHAVE_ACCESS = "botane.access";
const CHAVE_REFRESH = "botane.refresh";
const CHAVE_UNIDADE = "botane.unidade";

/**
 * A loja escolhida no seletor.
 *
 * Vai em cabeçalho, não em parâmetro de cada chamada: assim vale para toda a
 * API de uma vez e nenhuma tela precisa lembrar de repassá-la. O servidor
 * confere se a pessoa enxerga aquela loja — mandar o cabeçalho não dá acesso a
 * nada.
 */
export const unidadeAtual = () =>
  typeof window === "undefined" ? null : localStorage.getItem(CHAVE_UNIDADE);

export const definirUnidade = (id: number | null) => {
  if (id === null) localStorage.removeItem(CHAVE_UNIDADE);
  else localStorage.setItem(CHAVE_UNIDADE, String(id));
};

export type Sessao = { access_token: string; refresh_token: string; usuario: Usuario };

export type Usuario = {
  id: number;
  nome: string;
  email: string;
  login?: string;
  trocar_senha?: boolean;
};

export type Eu = {
  id: number;
  nome: string;
  email: string;
  telefone: string | null;
  foto_url: string | null;
  trocar_senha: boolean;
  permissoes: string[];
  papeis: string[];
  unidades: { id: number; nome: string; apelido: string | null; matriz: boolean }[];
  todas_unidades: boolean;
  /**
   * De que parte da casa a pessoa cuida — Bar, Confeitaria, Cafeteria.
   *
   * ⚠️ **`todos_setores` é a resposta, não o tamanho da lista.** Com ele ligado
   * a lista vem CHEIA (todos os setores ativos), porque é ela que o cadastro de
   * usuário oferece para marcar — deduzir "todos" de uma lista vazia faria a
   * tela discordar do servidor exatamente no caso comum.
   */
  setores: { id: number; nome: string }[];
  todos_setores: boolean;
  /**
   * O envio ao PDV está ligado NESTA loja.
   *
   * ⚠️ É dica de INTERFACE, não permissão: a marca "integrado com PDV" no
   * cadastro só faz sentido com o envio ligado, e quem cadastra produto não tem
   * `integracao.pdv` para perguntar ao `/pdv/config`. Vem no `/auth/me` porque
   * é o que toda tela já carrega uma vez.
   */
  enviar_ao_pdv: boolean;
  /** Quantas casas a loja ATUAL quer ver na quantidade (0 a 6, padrão 3).
   *  Quem o aplica é `definirCasasQtd`, chamado pela sessão. */
  casas_decimais_qtd: number;
  /** A loja ATUAL tem o módulo de Reservas ligado. Decide o grupo no menu.
   *  ⚠️ É da loja atual, como o `enviar_ao_pdv`: uma casa pode aceitar reserva
   *  e a outra não, e quem troca no seletor tem de ver o menu de onde está. */
  reservas_ligado: boolean;
  /** Todos os papéis da pessoa pedem a tela de tarefas (172). Dica de interface, não permissão. */
  tela_simples: boolean;
  /** 180: quem libera as telas da instalação (o usuário que o start criou). */
  programador?: boolean;
  /** 180: as telas desligadas para esta instalação — o menu e a busca escondem. */
  telas_desligadas?: string[];
};

export class ErroApi extends Error {
  status: number;
  constructor(status: number, mensagem: string) {
    super(mensagem);
    this.status = status;
  }
}

/**
 * Onde a sessão mora — e é a escolha de quem entrou que decide.
 *
 * `sessionStorage` morre quando o navegador fecha; `localStorage` sobrevive.
 * Antes era sempre `localStorage`: fechar o navegador não encerrava nada, e
 * num computador compartilhado a sessão ficava aberta para o próximo.
 *
 * ⚠️ **`sessionStorage` é POR ABA.** Abrir o sistema numa aba nova pede login
 * de novo — é o preço de "fecha quando eu fecho o navegador", e é justamente
 * o que "manter conectado" resolve para quem prefere o contrário.
 *
 * ⚠️ **O front esquecer não é segurança.** Quem garante a promessa é a
 * validade curta do refresh no servidor (`REFRESH_SESSAO_HORAS`): um token
 * copiado não está preso ao navegador de ninguém.
 */
const guarda = (persistente: boolean) => (persistente ? localStorage : sessionStorage);

/** Lê dos dois: a sessão pode estar em qualquer um, e só um deles a tem. */
const lerSessao = (chave: string) =>
  typeof window === "undefined"
    ? null
    : sessionStorage.getItem(chave) ?? localStorage.getItem(chave);

export const guardarSessao = (
  s: { access_token: string; refresh_token: string },
  persistente?: boolean,
) => {
  // Sem dizer o modo (é o caso da RENOVAÇÃO), mantém onde já estava — senão
  // renovar mudaria a escolha da pessoa pelas costas.
  // ⚠️ Aqui a pergunta é "está no localStorage?", e não "existe em algum
  // lugar?" — por isso NÃO passa por `lerSessao`, que olha os dois.
  const onde =
    persistente === undefined
      ? localStorage.getItem(CHAVE_REFRESH) !== null
        ? localStorage
        : sessionStorage
      : guarda(persistente);
  // Nunca deixar cópia no outro: duas fontes divergentes fariam `lerSessao`
  // devolver um token velho depois de um logout parcial.
  [localStorage, sessionStorage].forEach((s2) => {
    if (s2 !== onde) {
      s2.removeItem(CHAVE_ACCESS);
      s2.removeItem(CHAVE_REFRESH);
    }
  });
  onde.setItem(CHAVE_ACCESS, s.access_token);
  onde.setItem(CHAVE_REFRESH, s.refresh_token);
};

export const limparSessao = () => {
  [localStorage, sessionStorage].forEach((s2) => {
    s2.removeItem(CHAVE_ACCESS);
    s2.removeItem(CHAVE_REFRESH);
    // A loja escolhida é da sessão: quem entra depois não herda a escolha de
    // quem saiu — e pode nem enxergar aquela loja.
    s2.removeItem(CHAVE_UNIDADE);
  });
};

/** Caminho de imagem devolvido pela API (`/arquivos/...`) vira URL completa. */
export const urlArquivo = (u?: string | null) =>
  !u ? null : u.startsWith("http") ? u : BASE + u;

export const temSessao = () => !!lerSessao(CHAVE_ACCESS);

async function bruto(metodo: string, caminho: string, corpo?: unknown, token?: string | null, unidade?: string) {
  const loja = unidade ?? unidadeAtual();
  const r = await fetch(BASE + caminho, {
    method: metodo,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(loja ? { "X-Unidade": loja } : {}),
    },
    body: corpo === undefined ? undefined : JSON.stringify(corpo),
    cache: "no-store",
  });
  return r;
}

function mensagemDoErro(dados: unknown, status: number): string {
  const d = dados as { detail?: unknown };
  if (typeof d?.detail === "string") return d.detail;
  if (Array.isArray(d?.detail)) {
    // erro de validação do Pydantic: mostra o primeiro campo, não o JSON inteiro
    const primeiro = d.detail[0] as { loc?: string[]; msg?: string };
    const campo = primeiro?.loc?.slice(1).join(".") ?? "";
    return campo ? `${campo}: ${primeiro?.msg}` : String(primeiro?.msg ?? "Dados inválidos");
  }
  return `Erro ${status}`;
}

/**
 * Lê o corpo da resposta sem nunca estourar por não ser JSON.
 *
 * ⚠️ **Quem responde não é só a API.** Entre o navegador e o FastAPI há o
 * roteamento do App Platform, e quando ELE responde — app reiniciando, tempo
 * esgotado, 502 — o corpo é uma página HTML. `JSON.parse` nela levantava
 * `Unexpected token '<', "<!DOCTYPE "...`, e como isso acontecia **antes** de
 * olhar `r.ok`, o status real (503, 504) era engolido: a tela dizia um erro de
 * sintaxe onde a resposta certa era "o servidor não respondeu, tente de novo".
 *
 * ⚠️ Corpo vazio com status de erro também é caso real (504 sem corpo), e a
 * mensagem tem de continuar dizendo o status em vez de "null".
 */
async function corpoDaResposta(r: Response): Promise<{ dados: unknown; erro?: string }> {
  const texto = await r.text();
  if (!texto) return { dados: null };
  try {
    return { dados: JSON.parse(texto) };
  } catch {
    // Não é JSON. O texto pode ser uma página inteira — não vai para a tela.
    const fora = r.status >= 500 || r.status === 0;
    return {
      dados: null,
      erro: fora
        ? `O servidor não respondeu (erro ${r.status}). Se acabou de ser publicada uma versão, `
          + "espere alguns segundos e tente de novo."
        : `Resposta inesperada do servidor (${r.status}).`,
    };
  }
}

/**
 * 🔑 **Uma renovação por vez — e é isto que conserta a queda no meio do uso.**
 *
 * O refresh do servidor é ROTATIVO: o token antigo morre no instante em que o
 * novo nasce. As telas disparam várias chamadas ao mesmo tempo (Integrações
 * pede quatro), então, quando o access vence, TODAS levam 401 juntas e todas
 * chamavam `renovar()` com o **mesmo** refresh. A primeira rotacionava e
 * revogava; as outras chegavam com token morto, recebiam 401 e caíam no
 * `limparSessao()` — sessão encerrada sem ninguém ter feito nada errado.
 *
 * Agora a primeira chamada cria a promessa e as demais **esperam a mesma**:
 * uma requisição de refresh, um token novo, todo mundo segue com ele.
 *
 * ⚠️ A trava é por ABA. Duas abas ainda podem correr entre si — quem cobre
 * esse caso é a janela de graça do servidor (`REFRESH_GRACA_SEGUNDOS`).
 */
let renovacaoEmCurso: Promise<boolean> | null = null;

async function renovar(): Promise<boolean> {
  if (!renovacaoEmCurso) {
    renovacaoEmCurso = (async () => {
      const refresh = lerSessao(CHAVE_REFRESH);
      if (!refresh) return false;
      const r = await bruto("POST", "/auth/refresh", { refresh_token: refresh });
      // 🔴 v1.2.0: só 401/403 dizem que a sessão acabou. Um 500/503 na renovação (o banco
      // com a conexão caída, a API no meio do deploy) respondia `false`, o `pedir` lia como
      // sessão recusada e apagava tudo — a pessoa saía da conta por um soluço do servidor.
      if (r.status === 401 || r.status === 403) return false;
      if (!r.ok) throw new ErroApi(r.status, "O sistema não respondeu agora. Tente de novo em instantes.");
      // ⚠️ Sem dizer o modo: a renovação MANTÉM onde a sessão já estava. Dizer
      // aqui mudaria a escolha da pessoa pelas costas.
      guardarSessao(await r.json());
      return true;
    })().finally(() => {
      // Liberar só depois de gravar o token novo — soltar antes deixaria a
      // próxima chamada ler o refresh velho e recomeçar a corrida.
      renovacaoEmCurso = null;
    });
  }
  return renovacaoEmCurso;
}

async function pedir<T>(metodo: string, caminho: string, corpo?: unknown, unidade?: string): Promise<T> {
  let token = lerSessao(CHAVE_ACCESS);
  let r = await bruto(metodo, caminho, corpo, token, unidade);

  if (r.status === 401 && (await renovar())) {
    token = lerSessao(CHAVE_ACCESS);
    r = await bruto(metodo, caminho, corpo, token, unidade);
  }

  if (r.status === 401) {
    limparSessao();
    if (typeof window !== "undefined" && !window.location.pathname.startsWith("/login")) {
      window.location.href = "/login";
    }
    throw new ErroApi(401, "Sessão expirada, entre de novo");
  }

  const { dados, erro } = await corpoDaResposta(r);
  if (erro) throw new ErroApi(r.status, erro);
  if (!r.ok) throw new ErroApi(r.status, mensagemDoErro(dados, r.status));
  return dados as T;
}

export const api = {
  get: <T,>(caminho: string) => pedir<T>("GET", caminho),

  /**
   * Como `get`, mas devolve também quantos existem no total (cabeçalho X-Total).
   *
   * ⚠️ `total` vem **nulo** quando o servidor não mandou o cabeçalho — o que
   * acontece de propósito ao virar a página: o total não muda dentro do mesmo
   * filtro, e contar de novo custaria a tabela inteira. Quem chama guarda o
   * total que já tinha (é o que `usePaginacao.setTotal` faz).
   */
  async listar<T>(caminho: string): Promise<{ itens: T[]; total: number | null }> {
    let token = lerSessao(CHAVE_ACCESS);
    let r = await bruto("GET", caminho, undefined, token);
    if (r.status === 401 && (await renovar())) {
      token = lerSessao(CHAVE_ACCESS);
      r = await bruto("GET", caminho, undefined, token);
    }
    const texto = await r.text();
    const dados = texto ? JSON.parse(texto) : [];
    if (!r.ok) throw new ErroApi(r.status, mensagemDoErro(dados, r.status));
    const cabecalho = r.headers.get("X-Total");
    return { itens: dados as T[], total: cabecalho === null ? null : Number(cabecalho) };
  },
  post: <T,>(caminho: string, corpo?: unknown) => pedir<T>("POST", caminho, corpo ?? {}),
  /** 🔑 (15/12/2026) POST numa loja que NÃO é a do seletor — o "Buscar no PDV" do painel de vendas, que segue o "Ver".
      O servidor confere a loja como confere o seletor (`ve_unidade` + a permissão naquela loja). */
  postNaLoja: <T,>(unidade: number, caminho: string, corpo?: unknown) =>
    pedir<T>("POST", caminho, corpo ?? {}, String(unidade)),
  put: <T,>(caminho: string, corpo?: unknown) => pedir<T>("PUT", caminho, corpo ?? {}),
  delete: <T,>(caminho: string) => pedir<T>("DELETE", caminho),

  /**
   * Envio de arquivo: sem Content-Type na mão — o browser monta o boundary.
   *
   * 🔑 (15/12/2026, pedido do dono) "A cliente tira foto no celular e ela fica maior que 2 MB — precisa diminuir e
   * depois importar". A foto JPEG acima de 2 MB é REDUZIDA aqui (1600 px, JPEG 85%) antes de subir: chega em segundos
   * pelo 4G e cabe no que o servidor guarda. O servidor também reduz (até 15 MB) se escapar algo — PNG grande, por
   * exemplo, que fica para ele porque o JPEG do navegador pintaria a transparência de preto.
   * ⚠️ `reduzir: false` onde a resolução importa (a arte do vale vai para o papel).
   */
  async upload<T>(caminho: string, corpo: FormData, { reduzir = true }: { reduzir?: boolean } = {}): Promise<T> {
    if (reduzir) corpo = await reduzirFotosGrandes(corpo);
    const enviar = async () =>
      fetch(BASE + caminho, {
        method: "POST",
        // ⚠️ A loja do seletor vai junto (30/10/2026): sem ela, o servidor caía na primeira
        // loja do usuário — a importação do Patrimônio e a do LeadsFood gravariam na errada.
        headers: {
          Authorization: `Bearer ${lerSessao(CHAVE_ACCESS)}`,
          ...(unidadeAtual() ? { "X-Unidade": unidadeAtual()! } : {}),
        },
        body: corpo,
      });

    let r = await enviar();
    if (r.status === 401 && (await renovar())) r = await enviar();

    const texto = await r.text();
    const dados = texto ? JSON.parse(texto) : null;
    if (!r.ok) throw new ErroApi(r.status, mensagemDoErro(dados, r.status));
    return dados as T;
  },

  /**
   * Uma imagem protegida, como URL de objeto para `<img src>` (24/11/2026, foto da nota no
   * recebimento). ⚠️ Quem chama revoga com `URL.revokeObjectURL` quando a imagem sai da tela.
   * A loja vai junto: a foto é da loja escolhida, como no `upload`.
   */
  async imagem(caminho: string): Promise<string> {
    const pegar = async () =>
      fetch(BASE + caminho, {
        headers: {
          Authorization: `Bearer ${lerSessao(CHAVE_ACCESS)}`,
          ...(unidadeAtual() ? { "X-Unidade": unidadeAtual()! } : {}),
        },
      });
    let r = await pegar();
    if (r.status === 401 && (await renovar())) r = await pegar();
    if (!r.ok) {
      const texto = await r.text();
      let dados: unknown = null;
      try {
        dados = texto ? JSON.parse(texto) : null;
      } catch {
        dados = null;
      }
      throw new ErroApi(r.status, mensagemDoErro(dados, r.status));
    }
    return URL.createObjectURL(await r.blob());
  },

  /**
   * Um arquivo protegido como Blob, para entregar a outro app (o compartilhar do celular, no vale
   * enviado pelo WhatsApp, 02/12/2026). A loja vai junto, como em `imagem`.
   */
  async arquivo(caminho: string): Promise<Blob> {
    const pegar = async () =>
      fetch(BASE + caminho, {
        headers: {
          Authorization: `Bearer ${lerSessao(CHAVE_ACCESS)}`,
          ...(unidadeAtual() ? { "X-Unidade": unidadeAtual()! } : {}),
        },
      });
    let r = await pegar();
    if (r.status === 401 && (await renovar())) r = await pegar();
    if (!r.ok) {
      const texto = await r.text();
      let dados: unknown = null;
      try {
        dados = texto ? JSON.parse(texto) : null;
      } catch {
        dados = null;
      }
      throw new ErroApi(r.status, mensagemDoErro(dados, r.status));
    }
    return r.blob();
  },

  /**
   * Baixa um arquivo da API. Não dá para usar um link simples: o endpoint exige
   * o token no cabeçalho, e o navegador não manda cabeçalho em navegação.
   */
  async baixar(caminho: string, opcoes: { compartilhar?: boolean } = {}): Promise<void> {
    const pegar = async () =>
      fetch(BASE + caminho, {
        headers: { Authorization: `Bearer ${lerSessao(CHAVE_ACCESS)}` },
      });

    let r = await pegar();
    if (r.status === 401 && (await renovar())) r = await pegar();
    if (!r.ok) {
      const texto = await r.text();
      let dados: unknown = null;
      try {
        dados = texto ? JSON.parse(texto) : null;
      } catch {
        dados = null;
      }
      throw new ErroApi(r.status, mensagemDoErro(dados, r.status));
    }

    // O nome vem do servidor, no Content-Disposition.
    const cabecalho = r.headers.get("Content-Disposition") ?? "";
    const nome = /filename="?([^"]+)"?/.exec(cabecalho)?.[1] ?? "botane.csv";
    const blob = await r.blob();
    const salvar = () => {
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = nome;
      document.body.appendChild(a);
      a.click();
      a.remove();
      // Revogar na hora cancela o download em alguns navegadores.
      setTimeout(() => URL.revokeObjectURL(url), 4000);
    };
    // 🔑 (11/12/2026) No celular, o PDF vai pela folha de compartilhar: baixado e mandado pelos downloads do
    // Chrome, o WhatsApp recebia junto um "blob:https://…" que não abre nada. Ver lib/compartilhar.ts.
    if (opcoes.compartilhar) {
      const { entregarArquivo } = await import("./compartilhar");
      await entregarArquivo(new File([blob], nome, { type: blob.type || "application/pdf" }), salvar);
      return;
    }
    salvar();
  },

  /**
   * Abre um PDF da API numa aba nova, para imprimir (as etiquetas e os relatórios).
   *
   * ⚠️ **A aba abre ANTES do pedido**: aberta depois do `await`, o navegador a trata
   * como popup não pedido e a bloqueia. Sem aba (bloqueio mesmo assim), baixa.
   */
  async abrir(caminho: string): Promise<void> {
    const aba = typeof window !== "undefined" ? window.open("", "_blank") : null;
    const pegar = async () =>
      fetch(BASE + caminho, {
        headers: { Authorization: `Bearer ${lerSessao(CHAVE_ACCESS)}` },
      });
    let r = await pegar();
    if (r.status === 401 && (await renovar())) r = await pegar();
    if (!r.ok) {
      aba?.close();
      const texto = await r.text();
      let dados: unknown = null;
      try {
        dados = texto ? JSON.parse(texto) : null;
      } catch {
        dados = null;
      }
      throw new ErroApi(r.status, mensagemDoErro(dados, r.status));
    }
    // Sem aba, baixa — com o nome que o servidor deu, como `baixar`.
    const nome = /filename="?([^"]+)"?/.exec(r.headers.get("Content-Disposition") ?? "")?.[1]
      ?? "botane.pdf";
    const url = URL.createObjectURL(await r.blob());
    if (aba) {
      aba.location.href = url;
    } else {
      const a = document.createElement("a");
      a.href = url;
      a.download = nome;
      document.body.appendChild(a);
      a.click();
      a.remove();
    }
    setTimeout(() => URL.revokeObjectURL(url), 60000);
  },

  /**
   * Imprime um PDF da API: direto na impressora ou abrindo o arquivo numa aba.
   *
   * 🔑 **Quem decide é o servidor**, no cabeçalho `X-Impressao` (`direta` | `pdf`). O
   * palpite `direta` só serve para não abrir a aba à toa: ⚠️ a aba tem de abrir ANTES do
   * `await` (senão vira popup bloqueado), então ela abre quando o palpite é `pdf` e fecha
   * se o servidor disser `direta`.
   * 🔑 **"Direta" é um quadro invisível com o PDF e `print()` nele.** Sozinho, isso ainda
   * mostra a janela de impressão; ela some com o Chrome aberto em `--kiosk-printing` e a
   * impressora de etiquetas como padrão do Windows (o manual tem o passo a passo) — um
   * site não consegue imprimir sem pergunta por conta própria.
   */
  async imprimir(caminho: string, palpiteDireta: boolean): Promise<"direta" | "pdf"> {
    const aba = !palpiteDireta && typeof window !== "undefined" ? window.open("", "_blank") : null;
    const pegar = async () =>
      fetch(BASE + caminho, {
        headers: { Authorization: `Bearer ${lerSessao(CHAVE_ACCESS)}` },
      });
    let r = await pegar();
    if (r.status === 401 && (await renovar())) r = await pegar();
    if (!r.ok) {
      aba?.close();
      const texto = await r.text();
      let dados: unknown = null;
      try {
        dados = texto ? JSON.parse(texto) : null;
      } catch {
        dados = null;
      }
      throw new ErroApi(r.status, mensagemDoErro(dados, r.status));
    }
    const modo = r.headers.get("X-Impressao") === "direta" ? "direta" : "pdf";
    const url = URL.createObjectURL(await r.blob());
    if (modo === "pdf" && aba) {
      aba.location.href = url;
    } else {
      // Direta — ou PDF sem aba (o palpite era direta): imprime pelo quadro do mesmo jeito.
      aba?.close();
      const quadro = document.createElement("iframe");
      quadro.setAttribute("aria-hidden", "true");
      quadro.dataset.impressao = modo;
      // ⚠️ Fora da tela, mas com tamanho: com `display: none` o Chrome não carrega o PDF.
      quadro.style.cssText = "position:fixed;left:-10000px;top:0;width:10px;height:10px;border:0;";
      quadro.onload = () => {
        setTimeout(() => {
          try {
            quadro.contentWindow?.focus();
            quadro.contentWindow?.print();
          } catch {
            // Sem acesso ao quadro: abre o PDF para a pessoa imprimir à mão.
            window.open(url, "_blank");
          }
        }, 300);
      };
      quadro.src = url;
      document.body.appendChild(quadro);
      setTimeout(() => quadro.remove(), 120000);
    }
    setTimeout(() => URL.revokeObjectURL(url), 120000);
    return modo;
  },

  /**
   * @param manterConectado guarda a sessão no navegador (localStorage) em vez
   * de encerrá-la ao fechar. O servidor também precisa saber: é ele que decide
   * a validade do refresh, e o front esquecer não é segurança nenhuma.
   */
  async login(usuario: string, senha: string, manterConectado = false): Promise<Sessao> {
    const r = await bruto("POST", "/auth/login", {
      usuario,   // 203: o nome de usuário (a API ainda aceita `email` de página antiga)
      senha,
      manter_conectado: manterConectado,
    });
    // ⚠️ Mesmo cuidado do `pedir`: o login é a PRIMEIRA tela, e é justamente
    // durante uma publicação que ele pega o HTML do roteamento. Dizer "erro de
    // sintaxe" ali faz parecer senha errada.
    const { dados, erro } = await corpoDaResposta(r);
    if (erro) throw new ErroApi(r.status, erro);
    if (!r.ok) throw new ErroApi(r.status, mensagemDoErro(dados, r.status));
    guardarSessao(dados as Sessao, manterConectado);
    // 🔑 **Entrar recolhe o menu.** Os grupos abertos ficam no navegador porque
    // são preferência de quem usa — mas essa preferência é da SESSÃO de
    // trabalho, não da máquina: quem entrou de novo está começando outra coisa,
    // e um menu com seis grupos abertos empurra o que interessa para fora da
    // vista antes de a pessoa olhar para a tela.
    try {
      localStorage.removeItem("botane.menu");
    } catch {
      // navegador sem armazenamento: o menu abre recolhido do mesmo jeito
    }
    return dados as Sessao;
  },

  async logout() {
    const refresh = lerSessao(CHAVE_REFRESH);
    try {
      if (refresh) await pedir("POST", "/auth/logout", { refresh_token: refresh });
    } catch {
      // sessão já morta do outro lado: seguir e limpar aqui do mesmo jeito
    }
    limparSessao();
  },
};


/** As fotos JPEG/HEIC acima de 2 MB do formulário, reduzidas no navegador (ver `api.upload`). */
async function reduzirFotosGrandes(corpo: FormData): Promise<FormData> {
  const grande = (v: FormDataEntryValue): v is File =>
    typeof v !== "string" && /^image\/(jpeg|jpg|heic|heif)$/i.test(v.type) && v.size > 2 * 1024 * 1024;
  if (![...corpo.values()].some(grande)) return corpo;
  const { reduzirFoto } = await import("@/lib/imagem");
  const novo = new FormData();
  for (const [chave, valor] of corpo.entries()) {
    novo.append(chave, grande(valor) ? await reduzirFoto(valor, 1600, 0.85) : valor);
  }
  return novo;
}
