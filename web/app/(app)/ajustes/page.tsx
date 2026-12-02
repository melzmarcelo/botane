"use client";

import { useRouter } from "next/navigation";

import { FormEvent, useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useAviso } from "@/components/aviso-flutuante";
import { useSessao } from "@/lib/sessao";
import { Local, reais } from "@/lib/cadastros";
import { Aviso, Campo, CampoCusto, Carregando, Cartao, Confirmacao, Etiqueta, Vazio } from "@/components/ui";
import BuscaCadastro, { rotuloDe } from "@/components/busca-cadastro";
import { fonteProdutos, ItemBusca } from "@/lib/busca-cadastro";

import { custo, qtd, textoParaNumero } from "@/lib/numeros";
import CustoGeral from "./custo-geral";
import CustoReferencia from "./custo-referencia";
import ExplicaTela from "@/components/explica-tela";
import BotaoExportar from "@/components/exportar";
import LinkProduto from "@/components/link-produto";

/**
 * Ajuste de estoque — o lançamento feito À MÃO.
 *
 * Entrada, saída, perda e transferência moravam como botões na tela de saldos,
 * que é onde se CONSULTA. Consultar e lançar são gestos diferentes: um é do dia
 * a dia de quem confere, o outro é do momento em que alguém precisa acertar o
 * estoque. Aqui a pessoa escolhe o tipo primeiro e o formulário se molda a ele.
 *
 * O que NÃO entra aqui: o que tem porta própria — nota de entrada (Compras),
 * produção (Produção), contagem (Inventário) e venda (importação do PDV). Este
 * é o caminho do que não nasce de um documento.
 */

type Motivo = { id: number; nome: string };
type SaldoDoProduto = {
  id_local: number;
  local: string;
  quantidade: number;
};

type PreviaSaldo = {
  produto: string;
  um: string | null;
  saldo_atual: number;
  saldo_novo: number;
  diferenca: number;
  movimento: string;
  custo_medio: number;
  valor: number;
  efeito_no_cmv: number;
};

type PreviaCusto = {
  produto: string;
  saldo: number;
  um: string | null;
  custo_atual: number;
  custo_novo: number;
  valor_atual: number;
  valor_novo: number;
  diferenca: number;
  efeito_no_cmv: number;
};

type Tipo = "entrada" | "saida" | "perda" | "transferencia" | "saldo" | "custo";

type Movimento = {
  id: number;
  data_movimento: string;
  tipo: string;
  rotulo: string;
  id_produto?: number;
  produto: string;
  local: string;
  quantidade: number;
  /** Nulo para quem não vê custo. */
  custo_total: number | null;
  motivo: string | null;
  observacao: string | null;
  usuario: string | null;
  estornado: boolean;
};

const TIPOS: {
  id: Tipo;
  nome: string;
  chave: string;
  descricao: string;
}[] = [
  {
    id: "entrada",
    nome: "Entrada",
    chave: "estoque.entradas",
    descricao:
      "Compra sem nota, sobra de contagem, devolução do cliente. O custo informado é o de aquisição: já com frete e desconto dentro.",
  },
  {
    id: "saida",
    nome: "Saída",
    chave: "estoque.saidas",
    descricao:
      "Consumo interno, cortesia, degustação. Sai pelo custo médio do estoque, sem passar por ficha.",
  },
  {
    id: "perda",
    nome: "Perda",
    chave: "estoque.perdas",
    descricao: "Quebra, vencimento, sobra descartada. Perda com nome vira decisão; perda anônima vira desconfiança.",
  },
  {
    id: "transferencia",
    nome: "Transferência",
    chave: "estoque.transferencias",
    descricao:
      "Mudar de local sem mudar de dono. Não cria nem destrói valor: sai de um lado pelo médio e entra do outro pelo mesmo.",
  },
  {
    id: "saldo",
    nome: "Ajuste de estoque",
    // 🔑 A permissão existia desde o começo — "ajustar saldo fora do
    // inventário" — sem nenhuma funcionalidade atrás dela. É esta.
    chave: "estoque.ajuste",
    descricao:
      "A prateleira tem 12 e o sistema diz 15. Aqui se informa quanto REALMENTE tem, e o sistema lança a sobra ou a falta — que aparece no CMV como ajuste de inventário.",
  },
  {
    id: "custo",
    nome: "Ajuste de custo",
    // ⚠️ Chave PRÓPRIA: mexer na quantidade é dizer que a prateleira tem outra
    // coisa; mexer no custo é dizer que o dinheiro é outro. Quem confere a
    // despensa não precisa desse poder — e por isso o cartão nem aparece para
    // quem não tem a chave.
    chave: "estoque.custo",
    descricao:
      "Corrige o custo médio de quem já está em estoque. A quantidade não muda — só quanto ela vale. Muda o CMV do período.",
  },
];

// Ajuste mexe no razão: produto que não controla estoque não tem o que ajustar.
const PRODUTOS = fonteProdutos("controla_estoque=true");

const VAZIO = {
  id_produto: "",
  quantidade: "",
  custo_unitario: "",
  // O custo CERTO, não a diferença: pedir a diferença obrigaria a fazer a
  // conta de cabeça, que é onde o erro entra.
  custo_novo: "",
  quantidade_certa: "",
  id_local: "",
  id_local_destino: "",
  id_motivo_perda: "",
  documento: "",
  observacao: "",
  lote: "",
  validade: "",
};


export default function PaginaAjustes() {
  const router = useRouter();
  const aviso = useAviso();
  const { pode } = useSessao();

  const permitidos = TIPOS.filter((t) => pode(t.chave));
  const [tipo, setTipo] = useState<Tipo | null>(null);
  const [produto, setProduto] = useState<{ id: number; rotulo: string; um: string } | null>(null);
  const [locais, setLocais] = useState<Local[]>([]);
  const [locaisTodos, setLocaisTodos] = useState<Local[]>([]);
  /** Este local é de outra loja que não a atual? Só então o nome dela importa. */
  const outraLoja = (l: Local) =>
    !!l.loja && locais.length > 0 && l.id_unidade !== locais[0]?.id_unidade;
  const [motivos, setMotivos] = useState<Motivo[]>([]);
  const [recentes, setRecentes] = useState<Movimento[] | null>(null);
  const [f, setF] = useState({ ...VAZIO });
  const [erroRecentes, setErroRecentes] = useState("");
  const [confirmando, setConfirmando] = useState<Movimento | null>(null);
  const [salvando, setSalvando] = useState(false);
  const [previaCusto, setPreviaCusto] = useState<PreviaCusto | null>(null);
  const [previaSaldo, setPreviaSaldo] = useState<PreviaSaldo | null>(null);
  // Onde este produto TEM saldo. `null` = ainda não perguntamos.
  const [ondeTem, setOndeTem] = useState<SaldoDoProduto[] | null>(null);

  const carregarRecentes = useCallback(async () => {
    try {
      // 🔑 Uma rota só (169), que abre com a chave da tarefa: pedir o razão exigia
      // `estoque.saldos`. Sem essa chave, vêm só os lançamentos da própria pessoa.
      setRecentes(await api.get<Movimento[]>("/estoque/lancamentos-manuais"));
      setErroRecentes("");
    } catch (e) {
      // ⚠️ O histórico é conforto: o erro fica no cartão dele e o formulário continua de pé.
      setErroRecentes(e instanceof Error ? e.message : "Falha ao carregar");
    }
  }, []);

  useEffect(() => {
    api.get<Local[]>("/locais").then(setLocais).catch(() => {});
    // 🔑 **O destino da transferência pode ser a prateleira da OUTRA loja** — é
    // o que a casa faz quando a matriz produz e manda para a filial. Só as
    // lojas que a pessoa enxerga vêm; o servidor barra o resto.
    api.get<Local[]>("/locais?todas_lojas=true").then(setLocaisTodos).catch(() => {});
    api.get<Motivo[]>("/estoque/motivos-perda").then(setMotivos).catch(() => {});
    void carregarRecentes();
  }, [carregarRecentes]);

  // O primeiro tipo permitido já vem escolhido: quem abriu esta tela veio
  // lançar alguma coisa, e um formulário fechado seria um clique a mais.
  useEffect(() => {
    if (!tipo && permitidos.length) escolher(permitidos[0].id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [permitidos.length]);

  /**
   * 🔴 **O local só vem preenchido quando não há dúvida** (169). Ele nascia no principal da
   * loja para todos os tipos; com o produto em dois outros locais, a lista passava a oferecer
   * só esses, o navegador MOSTRAVA o primeiro e o formulário ENVIAVA o principal, que nem
   * estava na lista: a baixa saía de onde o produto não estava, sem erro nenhum.
   * 🔑 Só a ENTRADA começa no principal: ela aceita qualquer local e a lista fica inteira.
   */
  const localInicial = (t: Tipo | null) =>
    t === "entrada"
      ? String(locais.find((l) => l.principal)?.id ?? locais[0]?.id ?? "")
      : locais.length === 1
        ? String(locais[0].id)
        : "";

  function escolher(novo: Tipo) {
    setTipo(novo);
    setProduto(null);
    setPreviaCusto(null);
    setPreviaSaldo(null);
    setF({ ...VAZIO, id_local: localInicial(novo) });
  }

  // O local padrão só existe depois que a lista chega.
  useEffect(() => {
    setF((a) => (a.id_local ? a : { ...a, id_local: localInicial(tipo) }));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [locais]);

  /**
   * Os locais que o seletor oferece.
   *
   * Onde o produto TEM saldo, para não escolher a prateleira errada. Mas o
   * filtro é conforto, não trava:
   *
   * ⚠️ **Sem saldo em lugar nenhum, a lista volta INTEIRA.** Lançar perda ou
   * saída de algo que o sistema acha que é zero é legítimo — o razão aceita e
   * marca o custo como provisório. Bloquear ali obrigaria a inventar uma
   * entrada antes, que é pior: cria uma compra que não houve.
   *
   * ⚠️ Entrada e o DESTINO da transferência também aceitam qualquer local —
   * as duas põem mercadoria onde ela ainda não está.
   */
  // ⚠️ Sai de `ondeTem`, e não de um filtro em `locais`: com o saldo só num local DESATIVADO o
  // filtro dava lista vazia, e agora que o campo é obrigatório a pessoa ficaria sem saída.
  const locaisDoTipo: { id: number; nome: string }[] =
    tipo === "entrada" || ondeTem === null || ondeTem.length === 0
      ? locais
      : ondeTem.map((o) => ({ id: o.id_local, nome: o.local }));

  const quantoTem = (idLocal: number) =>
    ondeTem?.find((o) => o.id_local === idLocal);

  // ⚠️ **O que a tela mostra é o que ela envia.** Um valor que não está entre as opções faz o
  // navegador mostrar a primeira e o formulário guardar outra: fora da lista, é "escolha".
  const localEscolhido = locaisDoTipo.some((l) => String(l.id) === f.id_local) ? f.id_local : "";
  const destinoEscolhido = f.id_local_destino === localEscolhido ? "" : f.id_local_destino;

  // Avisa e não bloqueia: lançar sem saldo é permitido (a entrada pode estar atrasada), mas
  // quase sempre é o local ou a quantidade errada.
  const tiraDoEstoque = tipo === "saida" || tipo === "perda" || tipo === "transferencia";
  const pedido = textoParaNumero(f.quantidade) ?? 0;
  const temAqui = Number(quantoTem(Number(localEscolhido))?.quantidade ?? 0);
  const vaiFaltar = tiraDoEstoque && !!produto && !!localEscolhido && ondeTem !== null
    && pedido > temAqui;

  /**
   * O que o ajuste de custo faria, perguntado ao SERVIDOR.
   *
   * ⚠️ Ele entra no razão e só sai por estorno — quem confirma precisa ver a
   * diferença em REAIS, não em custo unitário, que é onde o erro de casa
   * decimal se esconde. E o efeito no CMV vem com o sinal certo, que é
   * contraintuitivo: estoque mais caro, CMV MENOR.
   */
  const conferirCusto = useCallback(async () => {
    // ⚠️ Sem local escolhido não há prévia: o servidor usaria o padrão e mostraria outro número.
    if (!f.id_produto || !f.custo_novo.trim() || !localEscolhido) {
      setPreviaCusto(null);
      setPreviaSaldo(null);
      return;
    }
    try {
      const r = await api.post<{ linhas: PreviaCusto[] }>("/ajustes/custo/previa", {
        linhas: [
          {
            id_produto: Number(f.id_produto),
            custo_novo: textoParaNumero(f.custo_novo) ?? 0,
            id_local: Number(localEscolhido),
          },
        ],
      });
      setPreviaCusto(r.linhas?.[0] ?? null);
    } catch {
      // Prévia é conforto, não trava: se ela falhar, o lançamento ainda
      // responde com a mensagem certa do servidor.
      setPreviaCusto(null);
      setPreviaSaldo(null);
    }
  }, [f.id_produto, f.custo_novo, localEscolhido]);

  /**
   * Onde este produto tem saldo.
   *
   * 🔑 **A lista de locais tinha TODOS os locais da casa** — 93 numa base real —
   * enquanto o produto costuma estar em um. Escolher o errado não dava erro na
   * hora: numa saída, o razão registrava a baixa por um local onde o insumo
   * nunca passou, criando saldo NEGATIVO com custo provisório. É o mesmo
   * defeito que a produção já tinha tido.
   *
   * ⚠️ Na ENTRADA a lista continua inteira: a primeira entrada de um produto
   * novo não tem saldo em lugar nenhum, e restringir ali impediria de cadastrar
   * o estoque inicial.
   */
  useEffect(() => {
    // ⚠️ Zera ANTES de perguntar: até a resposta chegar, o que está aqui é do produto anterior.
    setOndeTem(null);
    if (!f.id_produto) return;
    let cancelado = false;
    api
      // 🔑 (169) A rota do cadastro diz onde está e QUANTO tem, sem custo, para quem lança.
      // `/estoque/saldos` exige a chave que mostra custo: quem só transfere ficava no escuro.
      .get<SaldoDoProduto[]>(`/produtos/${f.id_produto}/locais`)
      .then((linhas) => {
        if (cancelado) return;
        const comSaldo = linhas.filter((l) => Number(l.quantidade) !== 0);
        setOndeTem(comSaldo);
        // Um só: escolhe sozinho. Obrigar a abrir um seletor de uma opção é
        // atrito puro — e é onde alguém deixa o padrão errado passar.
        // ⚠️ Na entrada, não: ali quem decide onde a mercadoria entra é a pessoa.
        if (comSaldo.length === 1 && tipo !== "entrada") {
          setF((a) => ({ ...a, id_local: String(comSaldo[0].id_local) }));
        }
      })
      .catch(() => {
        // Falhar aqui não pode travar o lançamento: cai para a lista inteira.
        if (!cancelado) setOndeTem(null);
      });
    return () => {
      cancelado = true;
    };
  }, [f.id_produto, tipo]);

  /** O que o acerto de saldo faria, perguntado ao SERVIDOR. */
  const conferirSaldo = useCallback(async () => {
    if (!f.id_produto || !f.quantidade_certa.trim() || !localEscolhido) {
      setPreviaSaldo(null);
      return;
    }
    try {
      setPreviaSaldo(
        await api.post<PreviaSaldo>("/ajustes/estoque/previa", {
          id_produto: Number(f.id_produto),
          quantidade_certa: Number(f.quantidade_certa.replace(",", ".")),
          id_local: localEscolhido ? Number(localEscolhido) : null,
        }),
      );
    } catch {
      setPreviaSaldo(null);
    }
  }, [f.id_produto, f.quantidade_certa, localEscolhido]);

  // O número pode vir ANTES do local: escolhido o local, a prévia sai sem voltar ao campo.
  useEffect(() => {
    if (tipo === "saldo") void conferirSaldo();
    if (tipo === "custo") void conferirCusto();
    // ⚠️ Só na troca do LOCAL: com os callbacks aqui, seria uma chamada por tecla.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [localEscolhido]);

  async function lancar(e: FormEvent) {
    e.preventDefault();
    setSalvando(true);
    const base = {
      id_produto: Number(f.id_produto),
      quantidade: Number(f.quantidade.replace(",", ".")),
      id_local: localEscolhido ? Number(localEscolhido) : null,
      observacao: f.observacao || null,
    };
    try {
      if (tipo === "saldo") {
        const r = await api.post<{
          saldo_anterior: number;
          saldo_novo: number;
          movimento: string;
          valor: number;
        }>("/ajustes/estoque", {
          id_produto: base.id_produto,
          quantidade_certa: Number(f.quantidade_certa.replace(",", ".")),
          id_local: base.id_local,
          observacao: base.observacao,
        });
        aviso.sucesso(
          `Saldo acertado de ${qtd(r.saldo_anterior)} para ${qtd(r.saldo_novo)} — ` +
            `${r.movimento} de ${reais(Math.abs(r.valor))}.`,
        );
      } else if (tipo === "custo") {
        const r = await api.post<{
          lancados: number;
          diferenca_total: number;
          linhas: { custo_anterior: number; custo_novo: number }[];
        }>("/ajustes/custo", {
          observacao: base.observacao,
          linhas: [
            {
              id_produto: base.id_produto,
              custo_novo: textoParaNumero(f.custo_novo) ?? 0,
              id_local: base.id_local,
            },
          ],
        });
        const l = r.linhas?.[0];
        aviso.sucesso(
          `Custo corrigido de ${custo(Number(l?.custo_anterior))} para ` +
            `${custo(Number(l?.custo_novo))} — ${reais(r.diferenca_total)} de diferença no estoque.`,
        );
      } else if (tipo === "entrada") {
        const r = await api.post<{ custo_medio: number }>("/estoque/entradas", {
          ...base,
          custo_unitario: textoParaNumero(f.custo_unitario) ?? 0,
          documento: f.documento || null,
          lote: f.lote || null,
          validade: f.validade || null,
        });
        aviso.sucesso(`Entrada lançada. Novo custo médio: ${custo(Number(r.custo_medio))}`);
      } else if (tipo === "transferencia") {
        const r = await api.post<{ message: string; em_transito?: boolean; remessa?: number }>(
          "/estoque/transferencias", {
            id_produto: base.id_produto,
            quantidade: base.quantidade,
            id_local_origem: Number(localEscolhido),
            id_local_destino: Number(destinoEscolhido),
            observacao: base.observacao,
          });
        // 🔑 **A frase vem do SERVIDOR** porque as duas transferências são
        // coisas diferentes: dentro da loja o estoque já se mexeu; entre lojas
        // nasceu uma remessa que ainda espera conferência do outro lado.
        // Escrever a frase aqui exigiria repetir essa regra no navegador.
        aviso.sucesso(
          r.message,
          r.remessa
            ? { texto: "ver a remessa", ao: () => router.push(`/transferencias/${r.remessa}`) }
            : undefined,
        );
      } else {
        const r = await api.post<{
          custo_unitario: number | null;
          custo_provisorio: boolean;
          message: string;
        }>("/estoque/saidas", {
          ...base,
          tipo: tipo === "perda" ? "SAIDA_PERDA" : "SAIDA_CONSUMO_INTERNO",
          id_motivo_perda: f.id_motivo_perda ? Number(f.id_motivo_perda) : null,
        });
        // A frase de qual lote saiu vem pronta do servidor: escrevê-la de novo
        // aqui seria a segunda versão da mesma regra.
        aviso.sucesso(
          `${r.message ?? "Saída lançada"}` +
            (r.custo_unitario === null ? "." : ` — ${custo(Number(r.custo_unitario))} por unidade.`) +
            (r.custo_provisorio
              ? r.custo_unitario === null
                ? " Atenção: não havia saldo suficiente neste local."
                : " Custo provisório: não havia saldo suficiente."
              : ""),
        );
      }
      // O formulário fica ABERTO e limpo: quem ajusta um item costuma ajustar o
      // próximo, e fechar obrigaria a escolher o tipo de novo.
      // ⚠️ O local só continua na entrada: nos outros, ele é o do produto que acabou de sair.
      setF((a) => ({ ...VAZIO, id_local: tipo === "entrada" ? a.id_local : localInicial(tipo) }));
      setProduto(null);
      setPreviaCusto(null);
      setPreviaSaldo(null);
      await carregarRecentes();
    } catch (err) {
      aviso.erro(err instanceof Error ? err.message : "Não foi possível lançar");
    } finally {
      setSalvando(false);
    }
  }

  async function estornar(m: Movimento) {
    try {
      await api.post(`/estoque/movimentos/${m.id}/estornar`, { motivo: "estorno pela tela" });
      aviso.sucesso("Movimento estornado — o original continua no razão, com a contrapartida.");
      await carregarRecentes();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível estornar");
    }
  }

  if (!permitidos.length) {
    return (
      <Cartao titulo="Ajustes de estoque">
        <Vazio>Você não tem permissão para lançar ajustes.</Vazio>
      </Cartao>
    );
  }

  const atual = TIPOS.find((t) => t.id === tipo);
  // ⚠️ Conta os locais das OUTRAS lojas também: a loja com um local só manda para a outra.
  const semLocalDestino = Math.max(locais.length, locaisTodos.length) < 2;
  // Quem decide se o custo vem é o servidor; sem ele, a coluna não existe.
  const comCusto = !!recentes?.some((m) => m.custo_total !== null);

  return (
    <div className="flex flex-col gap-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="rotulo">Estoque</p>
          <h1 className="mt-1 text-[26px] font-bold tracking-tight sm:text-[30px]">
            Ajustes de estoque
          </h1>
          <ExplicaTela>
            O lançamento feito à mão, para o que não nasce de um documento. Nota de entrada,
            produção, contagem e venda têm caminho próprio — e nada aqui é apagado: correção
            entra como estorno.
          </ExplicaTela>
        </div>
        {/* 🔑 Quanto se perdeu, e por quê (23/10/2026). */}
        <BotaoExportar relatorio="perdas" rotulo="Perdas e ajustes" />
      </header>

      <Cartao titulo="Que ajuste é este?">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {permitidos.map((t) => {
            const escolhido = t.id === tipo;
            const bloqueado = t.id === "transferencia" && semLocalDestino;
            return (
              <button
                key={t.id}
                type="button"
                disabled={bloqueado}
                onClick={() => escolher(t.id)}
                aria-pressed={escolhido}
                className={`rounded border p-3 text-left transition-colors ${
                  escolhido
                    ? "border-erva bg-erva-claro"
                    : "border-linha2 bg-superficie hover:border-erva"
                } ${bloqueado ? "cursor-not-allowed opacity-55" : ""}`}
              >
                <span
                  className={`block text-[15px] font-semibold ${escolhido ? "text-erva" : ""}`}
                >
                  {t.nome}
                </span>
                <span className="mt-1 block text-[12.5px] leading-snug text-suave">
                  {bloqueado ? "Precisa de mais de um local de estoque." : t.descricao}
                </span>
              </button>
            );
          })}
        </div>
      </Cartao>

      {atual && (
        <Cartao titulo={`Lançar ${atual.nome.toLowerCase()}`}>
          <form onSubmit={lancar} className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Campo rotulo="Produto" className="sm:col-span-2" dica="código ou nome, e Tab">
              <BuscaCadastro
                fonte={PRODUTOS}
                required
                selecionado={produto}
                aoEscolher={(i: ItemBusca | null) => {
                  setProduto(i ? { id: i.id, rotulo: rotuloDe(i),
                                   um: String(i.bruto?.um_estoque ?? "") } : null);
                  setF((a) => ({
                    ...a,
                    id_produto: i ? String(i.id) : "",
                    // O local era o do produto anterior. Só a entrada o mantém.
                    id_local: tipo === "entrada" ? a.id_local : localInicial(tipo),
                  }));
                  // Trocar o produto invalida a prévia: sem isso ela
                  // mostraria o número de outro item.
                  setPreviaCusto(null);
                  setPreviaSaldo(null);
                }}
              />
            </Campo>
            {/* ⚠️ O ajuste de custo NÃO tem quantidade: é o que o separa dos
                outros quatro. Mostrar o campo desabilitado sugeriria que
                alguma quantidade se move. */}
            {tipo !== "custo" && tipo !== "saldo" && (
              <Campo rotulo="Quantidade">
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
            )}
            {tipo === "saldo" && (
              <Campo rotulo="Quantidade que REALMENTE tem">
                <input
                  className="campo mono"
                  type="number"
                  step="0.001"
                  min="0"
                  required
                  value={f.quantidade_certa}
                  onChange={(e) => setF({ ...f, quantidade_certa: e.target.value })}
                  // A prévia é do SERVIDOR, no blur — a mesma regra do ajuste
                  // de custo, e pelo mesmo motivo.
                  onBlur={() => void conferirSaldo()}
                />
              </Campo>
            )}
            {tipo === "custo" && (
              <Campo rotulo="Custo médio certo (R$)">
                {/* ⚠️ **`CampoCusto`, não `CampoMoeda`**: isto grava em
                    `numeric(18,6)`, e a máscara de centavos fixaria duas casas
                    — truncando o custo na digitação. */}
                <CampoCusto
                  valor={f.custo_novo}
                  aoMudar={(v) => setF({ ...f, custo_novo: v })}
                  obrigatorio
                  // A prévia é pedida ao SERVIDOR quando o campo perde o foco.
                  // Refazer a conta aqui criaria a segunda versão da mesma
                  // regra, e as duas divergiriam no primeiro caso de borda.
                  aoSair={() => void conferirCusto()}
                />
              </Campo>
            )}
            {tipo === "entrada" && (
              <Campo rotulo="Custo unitário (R$)">
                <CampoCusto
                  valor={f.custo_unitario}
                  aoMudar={(v) => setF({ ...f, custo_unitario: v })}
                  obrigatorio
                />
              </Campo>
            )}
            <Campo
              rotulo={tipo === "transferencia" ? "De qual local" : "Local"}
              dica={
                tipo !== "entrada" && ondeTem && ondeTem.length > 1
                  ? `Este produto está em ${ondeTem.length} locais. Escolha um.`
                  : undefined
              }
            >
              <select
                className="campo"
                id="ajuste-local"
                required
                value={localEscolhido}
                onChange={(e) => {
                  setF({ ...f, id_local: e.target.value });
                  // Trocar de prateleira muda os números da prévia.
                  setPreviaSaldo(null);
                  setPreviaCusto(null);
                }}
              >
                <option value="">— escolha —</option>
                {locaisDoTipo.map((l) => {
                  const tem = quantoTem(l.id);
                  return (
                    <option key={l.id} value={l.id}>
                      {/* A quantidade no rótulo é o que faz a escolha ser
                          consciente em vez de um chute entre nomes. */}
                      {l.nome}
                      {tem ? ` — ${qtd(tem.quantidade)} ${produto?.um ?? ""}` : ""}
                    </option>
                  );
                })}
              </select>
            </Campo>
            {tipo === "transferencia" && (
              <Campo rotulo="Para qual local">
                <select
                  className="campo"
                  id="ajuste-destino"
                  required
                  value={destinoEscolhido}
                  onChange={(e) => setF({ ...f, id_local_destino: e.target.value })}
                >
                  <option value="">— escolha —</option>
                  {(locaisTodos.length ? locaisTodos : locais)
                    .filter((l) => l.id.toString() !== localEscolhido)
                    .map((l) => (
                      <option key={l.id} value={l.id}>
                        {/* ⚠️ O nome da loja entra quando há mais de uma: sem
                            ele a lista mostraria dois "Estoque" e quem escolhe
                            não teria como saber qual é qual. */}
                        {l.nome}
                        {outraLoja(l) ? ` · ${l.loja}` : ""}
                      </option>
                    ))}
                </select>
              </Campo>
            )}
            {tipo === "perda" && (
              <Campo rotulo="Motivo">
                <select
                  className="campo"
                  required
                  value={f.id_motivo_perda}
                  onChange={(e) => setF({ ...f, id_motivo_perda: e.target.value })}
                >
                  <option value="">— escolha —</option>
                  {motivos.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.nome}
                    </option>
                  ))}
                </select>
              </Campo>
            )}
            {tipo === "entrada" && (
              <>
                <Campo rotulo="Documento" dica="nº da nota, se houver">
                  <input
                    className="campo"
                    value={f.documento}
                    onChange={(e) => setF({ ...f, documento: e.target.value })}
                  />
                </Campo>
                <Campo rotulo="Lote" dica="opcional">
                  <input
                    className="campo mono"
                    value={f.lote}
                    onChange={(e) => setF({ ...f, lote: e.target.value })}
                  />
                </Campo>
                <Campo rotulo="Validade" dica="opcional">
                  <input
                    className="campo"
                    type="date"
                    value={f.validade}
                    onChange={(e) => setF({ ...f, validade: e.target.value })}
                  />
                </Campo>
              </>
            )}
            {/* 🔑 Na perda é obrigatória (pedido do dono, 20/10/2026): o motivo é a
                lista; a observação é o caso, e o servidor recusa sem ela. */}
            <Campo rotulo="Observação" dica={tipo === "perda" ? "obrigatória na perda" : undefined}
                   className="sm:col-span-2">
              <input
                id="ajuste-observacao"
                className="campo"
                placeholder="o que aconteceu"
                required={tipo === "perda"}
                value={f.observacao}
                onChange={(e) => setF({ ...f, observacao: e.target.value })}
              />
            </Campo>
            <div className="flex items-end">
              <button className="btn btn-primario" type="submit" aria-busy={salvando} disabled={salvando}>
                {salvando ? "Lançando…" : `Lançar ${atual.nome.toLowerCase()}`}
              </button>
            </div>
          </form>

          {vaiFaltar && (
            <div className="mt-4" id="ajuste-vai-faltar">
              <Aviso tipo="info">
                Neste local há <b>{qtd(temAqui)} {produto?.um}</b>. Com {qtd(pedido)}, o saldo
                fica <b>negativo</b>. Confira o local e a quantidade antes de lançar.
              </Aviso>
            </div>
          )}

          {/*
            ⚠️ A prévia fica DEPOIS do formulário e antes de qualquer outra
            coisa: o ajuste de custo entra no razão e só sai por estorno. E o
            sinal do efeito no CMV é contraintuitivo — subir o custo aumenta o
            estoque final, e o CMV é `inicial + compras − final`, então o CMV
            CAI. Sem essa frase escrita, o número muda e ninguém sabe por quê.
          */}
          {tipo === "saldo" && previaSaldo && (
            <div className="mt-4">
              <Aviso tipo="info">
                <b>{previaSaldo.produto}</b>: o sistema tem{" "}
                {qtd(previaSaldo.saldo_atual)} {previaSaldo.um} e passa a ter{" "}
                {qtd(previaSaldo.saldo_novo)} — <b>{previaSaldo.movimento}</b> de{" "}
                {qtd(Math.abs(previaSaldo.diferenca))} {previaSaldo.um}, que valem{" "}
                <b>{reais(Math.abs(previaSaldo.valor))}</b> pelo custo médio de{" "}
                {custo(previaSaldo.custo_medio)}.{" "}
                {/* ⚠️ Aqui o sinal NÃO se inverte, ao contrário do ajuste de
                    custo: falta baixa o estoque final, e o CMV é
                    `inicial + compras − final` — menos estoque, CMV maior. */}
                {previaSaldo.efeito_no_cmv !== 0 && (
                  <>
                    Isto {previaSaldo.efeito_no_cmv > 0 ? "AUMENTA" : "REDUZ"} o CMV do
                    período em <b>{reais(Math.abs(previaSaldo.efeito_no_cmv))}</b>.
                  </>
                )}
              </Aviso>
            </div>
          )}

          {tipo === "custo" && previaCusto && (
            <div className="mt-4">
              <Aviso tipo="info">
                <b>{previaCusto.produto}</b>: {qtd(previaCusto.saldo)} {previaCusto.um} a{" "}
                {custo(previaCusto.custo_atual)} valem {reais(previaCusto.valor_atual)}. A{" "}
                {custo(previaCusto.custo_novo)} passam a valer{" "}
                {reais(previaCusto.valor_novo)} —{" "}
                <b>
                  {previaCusto.diferenca >= 0 ? "+" : ""}
                  {reais(previaCusto.diferenca)}
                </b>{" "}
                no estoque, o que{" "}
                {previaCusto.efeito_no_cmv < 0 ? "REDUZ" : "AUMENTA"} o CMV do período em{" "}
                <b>{reais(Math.abs(previaCusto.efeito_no_cmv))}</b>.
              </Aviso>
            </div>
          )}
        </Cartao>
      )}

      {/* 🔑 Mora na aba de custo porque é a mesma operação: reavaliar o que já
          está em estoque. Só que em lote, e com o custo alvo decidido pelo
          sistema — ver `custo-geral.tsx`. */}
      {tipo === "custo" && pode("estoque.custo") && <CustoGeral aoLancar={() => void carregarRecentes()} />}
      {tipo === "custo" && pode("estoque.custo") && <CustoReferencia />}

      <Cartao
        titulo="Últimos ajustes"
        descricao="O que foi lançado à mão — conferir aqui evita o ajuste em dobro."
      >
        {erroRecentes ? (
          <p className="text-[14px] text-suave">{erroRecentes}</p>
        ) : !recentes ? (
          <Carregando />
        ) : !recentes.length ? (
          <Vazio>Nenhum ajuste lançado ainda.</Vazio>
        ) : (
          <div className="grid-rolante">
            <table className="tabela">
              <thead>
                <tr>
                  <th>Quando</th>
                  <th>O quê</th>
                  <th>Produto</th>
                  <th className="num">Qtd</th>
                  {comCusto && <th className="num">Custo total</th>}
                  <th>Quem</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {recentes.map((m) => (
                  <tr key={m.id} className={m.estornado ? "opacity-55" : ""}>
                    <td className="mono whitespace-nowrap text-[13px]">
                      {new Date(m.data_movimento).toLocaleString("pt-BR", {
                        day: "2-digit",
                        month: "2-digit",
                        hour: "2-digit",
                        minute: "2-digit",
                      })}
                    </td>
                    <td>
                      <span className="whitespace-nowrap">{m.rotulo}</span>
                      {m.motivo && (
                        <span className="block text-[12.5px] text-suave">{m.motivo}</span>
                      )}
                      {m.estornado && (
                        <span className="block">
                          <Etiqueta cor="alerta">estornado</Etiqueta>
                        </span>
                      )}
                    </td>
                    <td>
                      <LinkProduto id={m.id_produto}>{m.produto}</LinkProduto>
                      <span className="block text-[12.5px] text-suave">{m.local}</span>
                    </td>
                    <td className={`num ${Number(m.quantidade) < 0 ? "text-erro" : "text-erva"}`}>
                      {Number(m.quantidade) > 0 ? "+" : ""}
                      {qtd(m.quantidade)}
                    </td>
                    {comCusto && <td className="num">{reais(Number(m.custo_total))}</td>}
                    <td className="text-[13px] text-suave">{m.usuario ?? "—"}</td>
                    <td className="num">
                      {!m.estornado && pode("estoque.ajuste") && (
                        <button
                          className="link-acao link-acao-erro"
                          onClick={() => setConfirmando(m)}
                        >
                          estornar
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Cartao>

      {confirmando && (
        <Confirmacao
          titulo="Confirmar o estorno"
          rotuloConfirmar="Estornar"
          perigo
          aoCancelar={() => setConfirmando(null)}
          aoConfirmar={() => {
            const m = confirmando;
            setConfirmando(null);
            void estornar(m);
          }}
        >
          <p>
            Estornar <b>{confirmando.rotulo}</b> de <b>{confirmando.produto}</b>?
          </p>
          <p className="mt-3 text-[13.5px] text-suave">
            O movimento original CONTINUA no razão — o estorno entra como a contrapartida,
            apontando para ele. É assim que o histórico segue fiel ao que aconteceu.
          </p>
        </Confirmacao>
      )}
    </div>
  );
}
