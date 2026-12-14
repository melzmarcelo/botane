"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { Fragment, useCallback, useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import { useAviso } from "@/components/aviso-flutuante";
import { useSessao } from "@/lib/sessao";
import { nomeTipo, reais, UnidadeMedida } from "@/lib/cadastros";
import { Aviso, Carregando, Confirmacao, Etiqueta, Modal, Vazio } from "@/components/ui";
import IncluirProduto from "./incluir-produto";
import { type FormatoDaFolha, imprimirFolhaDePapel, type ItemSemCadastro, pedirNaContagem, type TipoDaFolha,
         unidadesDePedir } from "@/lib/inventario";
import { JanelaSemCadastro, ListaSemCadastro } from "./sem-cadastro";
import Voltar from "@/components/voltar";

import { concorda, plural, qtd } from "@/lib/numeros";
import { type Parcela, type UnidadeDeContar as Unidade, unidadesDeContar } from "@/lib/contagem";
import { casaBusca } from "@/lib/texto";
/**
 * A contagem — tela própria, feita para o celular na mão de quem conta.
 *
 * Contar estoque é andar pela despensa com o telefone: uma tabela larga com
 * dez colunas não serve. Aqui cada produto é um cartão, com o alvo do dedo
 * grande, e o que importa em cima: o nome, quanto o sistema acha que tem, e o
 * campo para digitar o que se viu.
 *
 * Três decisões que vêm de como a coisa acontece de verdade:
 *
 * * **Grava item a item, sozinho.** Quem conta anda, é interrompido, o telefone
 *   trava. Contagem que só existe na tela até um "salvar tudo" no fim é
 *   contagem que se perde.
 * * **A unidade é escolhível**, e vem a do estoque por padrão. Quem conta conta
 *   caixa, não unidade; converter de cabeça é onde o erro entra — e o erro do
 *   inventário vira ajuste no razão.
 * * **O que falta contar fica à mão**, porque a pergunta do fim da contagem é
 *   sempre "o que ainda não contei?".
 */

type Item = {
  id_produto: number;
  /** ⚠️ A linha é o par produto × local: o mesmo café pode estar em dois. */
  id_local: number | null;
  local: string | null;
  codigo: string;
  produto: string;
  um_estoque: string | null;
  categoria: string | null;
  /** Vem `null` na contagem cega enquanto ela está aberta. */
  qtd_sistema: number | null;
  qtd_contada: number | null;
  qtd_informada: number | null;
  um_informada: string | null;
  /** Contagem em mais de uma unidade (135): "3 UN + 948 ML". Nulo com uma só. */
  parcelas: { qtd: number; um: string }[] | null;
  /** Nulo na contagem cega e para quem só conta. */
  custo_medio: number | null;
  diferenca: number | null;
  contado_por: string | null;
  observacao: string | null;
  setor: string | null;
  tipo: string | null;
  unidades: Unidade[];
  /** Achado na prateleira e incluído depois da abertura (096). */
  incluido?: boolean;
  /** 174: o mínimo do produto (na unidade de estoque) e o pedido para compra feito na contagem. */
  estoque_minimo: number | null;
  um_compra: string | null;
  /** Produzido (prato, preparo, kit) não se compra: sem o campo de pedir. */
  comprado: boolean;
  qtd_pedir: number | null;
  um_pedir: string | null;
  pedir_por: string | null;
  /** O item da ordem de compra que nasceu no fechamento. */
  id_ordem_item: number | null;
  /** Por que o pedido não entrou na ordem (produto inativo...). */
  pedir_falha: string | null;
};

type Pedido = { qtd: string; um: string };

type Inventario = {
  id: number;
  nome: string | null;
  /** Nulo quando a contagem cobre mais de um local. */
  id_local: number | null;
  local: string;
  data: string;
  status: string;
  cega: boolean;
  itens: Item[];
  contados: number;
  total_itens: number;
  diferenca_valor: number | null;
  filtros?: {
    locais: string[];
    setores: string[];
    categorias: string[];
    tipos: string[];
  } | null;
  /** Quem foi escalado. Vazio = qualquer um com permissão de contar. */
  contadores?: { id_usuario: number; nome: string }[];
  /** Onde se pode incluir um produto achado fora da lista (096). */
  locais_da_contagem?: { id: number; nome: string }[];
  /** 175: o que se achou e não está no cadastro. */
  avulsos?: ItemSemCadastro[];
};

/**
 * A identidade de uma linha da contagem.
 *
 * ⚠️ **Não é o produto.** Desde que a contagem virou um recorte, o mesmo café
 * pode aparecer na câmara e no estoque seco — duas linhas, duas quantidades,
 * dois ajustes. Com a chave sendo só `id_produto`, o rascunho de uma
 * sobrescreveria o da outra e o React reclamaria de chave repetida.
 */
/** O título do grupo da lista: local (quando a contagem tem vários) · setor · categoria. */
const grupoDe = (i: { local: string | null; setor: string | null; categoria: string | null }, comLocal: boolean) =>
  [comLocal ? i.local ?? "Sem local" : null, i.setor ?? "Sem setor", i.categoria ?? "Sem categoria"]
    .filter(Boolean).join(" · ");

const chaveDe = (i: { id_produto: number; id_local: number | null }) =>
  `${i.id_produto}:${i.id_local ?? 0}`;


export default function PaginaContagem() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const aviso = useAviso();
  const { pode } = useSessao();

  const [inv, setInv] = useState<Inventario | null>(null);
  const [erro, setErro] = useState("");
  const [busca, setBusca] = useState("");
  const [soPendentes, setSoPendentes] = useState(false);
  // ⚠️ A chave é `produto:local`, não o id do produto — ver `chaveDe`.
  const [rascunho, setRascunho] = useState<Record<string, Parcela[]>>({});
  const [gravando, setGravando] = useState<string | null>(null);
  const [renomeando, setRenomeando] = useState(false);
  const [nomeNovo, setNomeNovo] = useState("");
  const [fechando, setFechando] = useState(false);
  const [incluindo, setIncluindo] = useState(false);
  const [confirmando, setConfirmando] = useState(false);
  const [ums, setUms] = useState<UnidadeMedida[]>([]);
  // 174: o pedido para compra que a pessoa está digitando, por linha (produto:local).
  const [pedidos, setPedidos] = useState<Record<string, Pedido>>({});
  const [imprimindoPapel, setImprimindoPapel] = useState(false);
  const [escolherFolha, setEscolherFolha] = useState(false);
  const [tipoFolha, setTipoFolha] = useState<TipoDaFolha>("contagem");
  const [formatoFolha, setFormatoFolha] = useState<FormatoDaFolha>("pdf");
  // 175: a janela do item sem cadastro (novo = null dentro do objeto; corrigir = o item).
  const [semCadastro, setSemCadastro] = useState<{ item: ItemSemCadastro | null } | null>(null);

  const carregar = useCallback(async () => {
    try {
      setInv(await api.get<Inventario>(`/inventarios/${id}`));
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Falha ao carregar");
    }
  }, [id]);

  useEffect(() => {
    void carregar();
    api.get<UnidadeMedida[]>("/unidades-medida").then(setUms).catch(() => {});
  }, [carregar]);

  const aberto = inv?.status === "ABERTO";

  // O que a pessoa digitou, item a item — o servidor devolve o convertido, e
  // sobrescrever o campo enquanto ela digita seria arrancar o texto da mão.
  // 🔑 **Em PARCELAS** (135, 27/10/2026, o CAMPARI do dono): "3 UN + 948 ML" — as
  // garrafas fechadas e a aberta. Uma parcela é a contagem de sempre.
  const parcelasDe = (i: Item): Parcela[] => {
    const r = rascunho[chaveDe(i)];
    if (r) return r;
    if (i.parcelas?.length) {
      return i.parcelas.map((x) => ({ qtd: String(Number(x.qtd)), um: x.um }));
    }
    return [
      {
        qtd:
          i.qtd_informada !== null && i.qtd_informada !== undefined
            ? String(Number(i.qtd_informada))
            : i.qtd_contada !== null
              ? String(Number(i.qtd_contada))
              : "",
        um: i.um_informada ?? i.um_estoque ?? "",
      },
    ];
  };

  async function salvarNome() {
    try {
      await api.put(`/inventarios/${id}/nome`, { nome: nomeNovo.trim() });
      setRenomeando(false);
      await carregar();
      aviso.sucesso("Nome atualizado.");
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível renomear");
    }
  }

  async function gravarItem(item: Item, parcelas: Parcela[]) {
    // Só as parcelas preenchidas vão: a linha nova em branco é a que a pessoa
    // ainda vai digitar.
    const cheias = parcelas
      .map((x) => ({ qtd: x.qtd.trim().replace(",", "."), um: x.um }))
      .filter((x) => x.qtd !== "");
    setGravando(chaveDe(item));
    try {
      const r = await api.put<Inventario>(`/inventarios/${id}/contagem`, {
        itens: [
          {
            id_produto: item.id_produto,
            // ⚠️ Vai sempre, mesmo na contagem de um local só: sem ele o
            // servidor recusa quando o produto está em duas prateleiras.
            id_local: item.id_local,
            // Uma parcela vai como sempre foi; várias, como lista — o servidor
            // converte cada uma e soma.
            ...(cheias.length > 1
              ? { parcelas: cheias.map((x) => ({ qtd: Number(x.qtd), um: x.um || null })) }
              : {
                  qtd_contada: cheias.length ? Number(cheias[0].qtd) : null,
                  um: cheias[0]?.um || parcelas[0]?.um || null,
                }),
            observacao: item.observacao,
          },
        ],
      });
      setInv(r);
      // O rascunho sai do caminho: daqui em diante vale o que o servidor diz.
      // ⚠️ MENOS quando o rascunho JÁ NÃO é o que foi gravado, ou tem parcela em
      // branco. Clicar em "+ somar" tira o foco do campo de cima (que grava) e abre
      // a linha nova; a resposta chega DEPOIS, e apagar o rascunho levaria junto a
      // linha que a pessoa acabou de abrir — o campo some debaixo do dedo.
      setRascunho((a) => {
        const atual = a[chaveDe(item)];
        if (
          atual &&
          (JSON.stringify(atual) !== JSON.stringify(parcelas) ||
            (atual.length > 1 && atual.some((x) => x.qtd.trim() === "")))
        ) {
          return a;
        }
        const { [chaveDe(item)]: _fora, ...resto } = a;
        return resto;
      });
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível gravar a contagem");
    } finally {
      setGravando(null);
    }
  }

  const pedidoDe = (i: Item): Pedido => pedidos[chaveDe(i)] ?? {
    qtd: i.qtd_pedir !== null && i.qtd_pedir !== undefined ? String(Number(i.qtd_pedir)) : "",
    um: i.um_pedir ?? unidadesDePedir(i)[0] ?? "",
  };

  async function gravarPedido(item: Item, p: Pedido) {
    const n = Number((p.qtd || "").trim().replace(",", "."));
    if (p.qtd.trim() && (!Number.isFinite(n) || n < 0)) {
      aviso.erro("Quantidade para compra inválida.");
      return;
    }
    // Nada mudou: não grava.
    if ((n || null) === (item.qtd_pedir !== null ? Number(item.qtd_pedir) : null)
        && (!n || p.um === item.um_pedir)) return;
    setGravando(`pedir:${chaveDe(item)}`);
    try {
      const r = await pedirNaContagem<Item>(id, {
        id_produto: item.id_produto, id_local: item.id_local ?? 0, quantidade: n || null, um: p.um || null,
      });
      setInv((a) => a && {
        ...a, itens: a.itens.map((x) => (chaveDe(x) === chaveDe(item) ? { ...x, ...r.item } : x)),
      });
      setPedidos(({ [chaveDe(item)]: _fora, ...resto }) => resto);
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível gravar o pedido");
    } finally {
      setGravando(null);
    }
  }

  async function fechar() {
    setFechando(true);
    try {
      // ⚠️ O servidor responde `diferenca_valor`: a tela lia `valor`, que não existe.
      const r = await api.post<{ ajustes: number; diferenca_valor: number; message: string;
                                 pedidos_de_compra?: number; pedidos_que_falharam?: string[] }>(
        `/inventarios/${id}/fechar`,
      );
      // 174: o que se pediu na contagem foi para a ordem de compra.
      const pedidosTxt = r.pedidos_de_compra
        ? ` ${plural(r.pedidos_de_compra, "pedido foi", "pedidos foram")} para a ordem de compra.` : "";
      aviso.sucesso(
        `${r.message} — ${plural(r.ajustes, "ajuste", "ajustes")}, ${reais(Number(r.diferenca_valor))} de diferença.${pedidosTxt}`,
        { texto: "voltar para os inventários", ao: () => router.push("/inventario") },
      );
      if (r.pedidos_que_falharam?.length) {
        aviso.erro(`Não foram para a ordem de compra: ${r.pedidos_que_falharam.join("; ")}`);
      }
      await carregar();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível fechar");
    } finally {
      setFechando(false);
    }
  }

  const itens = useMemo(() => {
    if (!inv) return [];
    return inv.itens.filter((i) => {
      if (soPendentes && i.qtd_contada !== null) return false;
      return casaBusca(`${i.produto} ${i.codigo ?? ""}`, busca);
    });
  }, [inv, busca, soPendentes]);

  if (erro) return <Aviso tipo="erro">{erro}</Aviso>;
  if (!inv) return <Carregando />;

  const faltam = inv.total_itens - inv.contados;

  return (
    <div className="flex flex-col gap-5">
      <header>
        <Voltar href="/inventario">
          inventários
        </Voltar>
        {/* ⚠️ "Contagem" saiu do <h1> e virou o rótulo acima dele. O título
            agora é o NOME que a pessoa deu — e "Contagem · Contagem do Natal"
            seria a palavra duas vezes. Sem o rótulo, uma contagem chamada
            "Estoque seco" pareceria a tela do local. */}
        <p className="rotulo mt-3">Contagem</p>
        {/* ⚠️ O nome é editável DEPOIS de aberta, e também depois de fechada.
            Quem procura "a contagem do Natal" seis meses depois não deveria
            depender de ter acertado o nome na abertura — é rótulo, não mexe em
            item nem em razão. */}
        {renomeando ? (
          <form
            className="mt-1 flex flex-wrap items-end gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              void salvarNome();
            }}
          >
            <label className="min-w-0 flex-1">
              <span className="rotulo-campo">Nome da contagem</span>
              <input
                className="campo mt-1.5"
                autoFocus
                required
                minLength={2}
                maxLength={80}
                value={nomeNovo}
                onChange={(e) => setNomeNovo(e.target.value)}
              />
            </label>
            <button className="btn btn-primario" type="submit">
              Salvar
            </button>
            <button
              className="btn btn-secundario"
              type="button"
              onClick={() => setRenomeando(false)}
            >
              Cancelar
            </button>
          </form>
        ) : (
          <h1 className="mt-1 flex flex-wrap items-baseline gap-x-3 text-[24px] font-bold tracking-tight sm:text-[30px]">
            {inv.nome || inv.local}
            {/* Renomear é rótulo, mas é configuração da contagem: fica com
                quem a monta. */}
            {pode("estoque.inventario_criar") && (
              <button
                className="link-acao"
                onClick={() => {
                  setNomeNovo(inv.nome || inv.local);
                  setRenomeando(true);
                }}
              >
                renomear
              </button>
            )}
          </h1>
        )}
        <div className="mt-1.5 flex flex-wrap items-center gap-2">
          <Etiqueta>
            {new Date(inv.data + "T12:00").toLocaleDateString("pt-BR")}
          </Etiqueta>
          {/* Quando a contagem cobre mais de um local, o cabeçalho diz de onde
              ela é — a lista de itens sozinha não responde isso de relance. */}
          {inv.id_local === null && <Etiqueta>vários locais</Etiqueta>}
          {/* A escala fica à vista: quem abre a contagem e não consegue digitar
              precisa saber por quê, sem ter de perguntar a alguém. */}
          {!!inv.contadores?.length && (
            <Etiqueta>
              contam: {inv.contadores.map((c) => c.nome.split(" ")[0]).join(", ")}
            </Etiqueta>
          )}
          {aberto ? (
            <Etiqueta cor="alerta">aberto</Etiqueta>
          ) : (
            <Etiqueta cor="erva">fechado</Etiqueta>
          )}
          {inv.cega && <Etiqueta>contagem cega</Etiqueta>}
          {(inv.filtros?.setores ?? []).map((x) => (
            <Etiqueta key={`s-${x}`}>setor {x}</Etiqueta>
          ))}
          {(inv.filtros?.categorias ?? []).map((x) => (
            <Etiqueta key={`c-${x}`}>{x}</Etiqueta>
          ))}
          {(inv.filtros?.tipos ?? []).map((x) => (
            <Etiqueta key={`t-${x}`}>{nomeTipo(x)}</Etiqueta>
          ))}
        </div>
        {/* 🔑 (02/12/2026, pedido do dono) As impressões no padrão de botão da casa e o FECHAR no topo:
            quem termina de contar não precisa rolar a lista inteira para achar o botão. */}
        <div className="mt-4 flex flex-wrap items-center gap-2" id="acoes-inventario">
          {/* 🔑 (14/12/2026, pedido do dono) UMA impressão: a folha de contar no papel, em PDF ou planilha, de
              CONTAGEM ou de AJUSTE. A "folha de contagem" com os números do sistema saiu daqui (segue em
              Relatórios). Nunca traz o saldo do sistema: serve à contagem cega. */}
          <button type="button" className="btn btn-secundario" id="imprimir-folha-papel" disabled={imprimindoPapel}
                  onClick={() => setEscolherFolha(true)}>
            {imprimindoPapel ? "Abrindo…" : "Imprimir folha"}
          </button>
          {escolherFolha && (
            <Modal titulo="Imprimir folha" largura="480px" aoFechar={() => setEscolherFolha(false)}
                   descricao="A folha para contar no papel: local, setor, categoria e produto, um por linha."
                   rodape={(
                     <div className="flex justify-end gap-2">
                       <button type="button" className="btn btn-secundario" onClick={() => setEscolherFolha(false)}>
                         Cancelar
                       </button>
                       <button type="button" className="btn btn-primario" id="folha-imprimir" disabled={imprimindoPapel}
                               onClick={async () => {
                                 setImprimindoPapel(true);
                                 try {
                                   await imprimirFolhaDePapel(inv.id, formatoFolha, tipoFolha);
                                   setEscolherFolha(false);
                                 } catch (e) {
                                   aviso.erro(e instanceof Error ? e.message : "Não foi possível imprimir a folha");
                                 } finally {
                                   setImprimindoPapel(false);
                                 }
                               }}>
                         {imprimindoPapel ? "Abrindo…" : formatoFolha === "pdf" ? "Imprimir" : "Baixar a planilha"}
                       </button>
                     </div>
                   )}>
              <div className="flex flex-col gap-4">
                <fieldset className="flex flex-col gap-2">
                  <legend className="mb-1 text-[13px] font-semibold">Para quê</legend>
                  {([["contagem", "Para contagem", "Contagem, aberto e pedir para compra."],
                     ["ajuste", "Para ajuste", "Também a unidade de estoque (armazenamento) e a de compra (embalagem), e uma linha para os setores e locais que faltam no cadastro do produto."]] as const)
                    .map(([v, rotulo, dica]) => (
                      <label key={v} className="flex cursor-pointer items-start gap-2 text-[14px]">
                        <input type="radio" name="folha-tipo" value={v} id={`folha-tipo-${v}`} className="mt-1"
                               checked={tipoFolha === v} onChange={() => setTipoFolha(v)} />
                        <span><strong>{rotulo}</strong><span className="block text-[12.5px] text-suave">{dica}</span></span>
                      </label>
                    ))}
                </fieldset>
                <fieldset className="flex flex-col gap-2">
                  <legend className="mb-1 text-[13px] font-semibold">Formato</legend>
                  <div className="flex gap-4">
                    {([["pdf", "PDF"], ["csv", "Planilha"]] as const).map(([v, rotulo]) => (
                      <label key={v} className="flex cursor-pointer items-center gap-2 text-[14px]">
                        <input type="radio" name="folha-formato" value={v} id={`folha-formato-${v}`}
                               checked={formatoFolha === v} onChange={() => setFormatoFolha(v)} />
                        {rotulo}
                      </label>
                    ))}
                  </div>
                </fieldset>
              </div>
            </Modal>
          )}
          {aberto && pode("estoque.ajuste") && (
            <div className="flex flex-wrap items-center gap-2 sm:ml-auto">
              {faltam > 0 && (
                <span className="text-[13.5px] text-suave">faltam {plural(faltam, "produto", "produtos")}</span>
              )}
              <button
                className="btn btn-primario"
                id="fechar-contagem"
                onClick={() => setConfirmando(true)}
                aria-busy={fechando} disabled={fechando || !inv.contados}
                title={!inv.contados ? "Conte ao menos um produto para fechar." : undefined}
              >
                {fechando ? "Fechando…" : "Fechar e acertar o estoque"}
              </button>
            </div>
          )}
        </div>
      </header>

      {/* O progresso é a pergunta do fim da contagem: quanto falta. Grudado no
          topo porque no celular ele sai da tela na primeira rolagem. */}
      <div className="sticky top-0 z-20 -mx-4 border-b border-linha bg-papel/95 px-4 py-3 backdrop-blur sm:-mx-6 sm:px-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="text-[15px]">
            <b className="mono">{inv.contados}</b> de{" "}
            <b className="mono">{inv.total_itens}</b> contado(s)
            {faltam > 0 && (
              <span className="text-suave"> · faltam {faltam}</span>
            )}
          </p>
          {inv.diferenca_valor !== null && inv.diferenca_valor !== undefined && (
            <p className="text-[13.5px] text-suave">
              diferença até agora{" "}
              <b
                className={`mono ${
                  Number(inv.diferenca_valor) < 0 ? "text-erro" : "text-erva"
                }`}
              >
                {reais(Number(inv.diferenca_valor))}
              </b>
            </p>
          )}
        </div>
        <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-superficie2">
          <div
            className="h-full bg-erva transition-all"
            style={{
              width: `${inv.total_itens ? (inv.contados / inv.total_itens) * 100 : 0}%`,
            }}
          />
        </div>
      </div>

      {inv.cega && aberto && (
        <Aviso tipo="info">
          Contagem cega: o saldo do sistema não aparece — nem aqui, nem na folha impressa. Conte
          o que está na prateleira; a diferença surge quando a contagem fechar.
        </Aviso>
      )}

      <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
        <label className="min-w-0 flex-1">
          <span className="rotulo-campo">Achar produto</span>
          <input
            className="campo campo-toque mt-1.5"
            placeholder="produto ou código"
            value={busca}
            onChange={(e) => setBusca(e.target.value)}
          />
        </label>
        <label className="flex items-center gap-2 pb-2.5">
          <input
            type="checkbox"
            className="h-5 w-5 accent-erva"
            checked={soPendentes}
            onChange={(e) => setSoPendentes(e.target.checked)}
          />
          <span className="text-[15px]">só o que falta</span>
        </label>
        {/* 🔑 **Produto achado fora da lista** (pedido do dono, 26/09/2026). Só com a
            contagem aberta — fechada, a diferença já virou ajuste. */}
        {aberto && (
          <>
            <button type="button" className="btn btn-secundario" onClick={() => setIncluindo(true)}>
              Incluir produto achado
            </button>
            {/* 🔑 (175) O que não está no cadastro: só a descrição, para vincular depois. */}
            <button type="button" className="btn btn-secundario" id="incluir-sem-cadastro"
                    onClick={() => setSemCadastro({ item: null })}>
              Item sem cadastro
            </button>
          </>
        )}
      </div>

      {incluindo && (
        <IncluirProduto<Inventario>
          idInventario={id}
          locais={inv.locais_da_contagem ?? []}
          aoFechar={() => setIncluindo(false)}
          aoIncluir={(nova, nome) => {
            setInv(nova);
            setIncluindo(false);
            // Mostra o produto recém-incluído: é o próximo a ser contado.
            setBusca(nome.split(" · ").pop() ?? "");
            setSoPendentes(false);
            aviso.sucesso(`${nome} incluído na contagem. Digite a quantidade.`);
          }}
        />
      )}

      {!itens.length ? (
        <Vazio>
          {soPendentes
            ? "Tudo contado neste local."
            : busca
              ? `Nenhum produto com “${busca}”.`
              : "Nenhum item nesta contagem."}
        </Vazio>
      ) : (
        <ul className="flex flex-col gap-2.5">
          {itens.map((i, n) => (
            <Fragment key={chaveDe(i)}>
            {/* 🔑 (14/12/2026, dono) A lista vem em local → setor → categoria → produto; o título de cada grupo
                é o que torna a ordem legível (sem ele, a troca de categoria parecia produto fora de ordem). */}
            {grupoDe(i, inv.id_local === null) !== (n ? grupoDe(itens[n - 1], inv.id_local === null) : null) && (
              <li className="mt-3 border-b border-linha pb-1 text-[13px] font-bold uppercase tracking-wide text-erva"
                  data-grupo-contagem>
                {grupoDe(i, inv.id_local === null)}
              </li>
            )}
            <LinhaContagem
              item={i}
              aberto={!!aberto}
              // O local aparece na linha só quando a contagem tem mais de um:
              // repetir a mesma palavra em todas seria ruído.
              mostrarLocal={inv.id_local === null}
              podeCadastrar={pode("cadastros.produtos")}
              gravando={gravando === chaveDe(i)}
              parcelas={parcelasDe(i)}
              opcoes={unidadesDeContar(i, ums)}
              aoDigitar={(ps) => setRascunho((a) => ({ ...a, [chaveDe(i)]: ps }))}
              aoGravar={(ps) => void gravarItem(i, ps)}
              pedido={pedidoDe(i)}
              gravandoPedido={gravando === `pedir:${chaveDe(i)}`}
              aoDigitarPedido={(p) => setPedidos((a) => ({ ...a, [chaveDe(i)]: p }))}
              aoGravarPedido={(p) => void gravarPedido(i, p)}
            />
            </Fragment>
          ))}
        </ul>
      )}

      <ListaSemCadastro<Inventario>
        idInventario={id}
        itens={inv.avulsos ?? []}
        aberto={!!aberto}
        podeMexer
        mostrarLocal={inv.id_local === null}
        aoCorrigir={(item) => setSemCadastro({ item })}
        aoMudar={setInv}
      />
      {semCadastro && (
        <JanelaSemCadastro<Inventario>
          idInventario={id}
          locais={inv.locais_da_contagem ?? []}
          siglas={ums.map((u) => u.sigla)}
          item={semCadastro.item}
          aoFechar={() => setSemCadastro(null)}
          aoGravar={(nova) => {
            setInv(nova);
            setSemCadastro(null);
            aviso.sucesso("Item sem cadastro gravado. Vincule ao produto quando ele for cadastrado.");
          }}
        />
      )}

      {confirmando && (
        <Confirmacao
          titulo="Fechar a contagem"
          rotuloConfirmar="Fechar e acertar"
          ocupado={fechando}
          aoCancelar={() => setConfirmando(false)}
          aoConfirmar={() => {
            setConfirmando(false);
            void fechar();
          }}
        >
          <p>
            Fechar a contagem de <b>{inv.local}</b>, com{" "}
            <b className="mono">{inv.contados}</b> de{" "}
            <b className="mono">{inv.total_itens}</b> {concorda(inv.total_itens, "item contado", "itens contados")}?
          </p>
          {faltam > 0 && (
            <p className="mt-2 text-[13.5px] text-alerta">
              {plural(faltam, "produto", "produtos")} sem contar ficam como estão — não viram zero.
            </p>
          )}
          <p className="mt-3 text-[13.5px] text-suave">
            Cada diferença vira um movimento de ajuste no razão, com o custo médio do momento.
            Depois disso a contagem não se reabre.
          </p>
          {!!inv.avulsos?.some((a) => !a.id_produto) && (
            <p className="mt-2 text-[13.5px] text-alerta">
              {plural(inv.avulsos.filter((a) => !a.id_produto).length, "item sem cadastro não mexe",
                      "itens sem cadastro não mexem")} no estoque: vincule ao produto antes de fechar para acertar o saldo.
            </p>
          )}
          {inv.itens.some((i) => i.qtd_pedir) && (
            <p className="mt-2 text-[13.5px]">
              {plural(inv.itens.filter((i) => i.qtd_pedir).length, "pedido para compra vai",
                      "pedidos para compra vão")} para a ordem de compra.
            </p>
          )}
        </Confirmacao>
      )}
    </div>
  );
}

function LinhaContagem({
  item,
  aberto,
  mostrarLocal,
  podeCadastrar,
  gravando,
  parcelas,
  opcoes,
  aoDigitar,
  aoGravar,
  pedido,
  gravandoPedido,
  aoDigitarPedido,
  aoGravarPedido,
}: {
  item: Item;
  aberto: boolean;
  mostrarLocal: boolean;
  podeCadastrar: boolean;
  gravando: boolean;
  parcelas: Parcela[];
  opcoes: Unidade[];
  aoDigitar: (parcelas: Parcela[]) => void;
  aoGravar: (parcelas: Parcela[]) => void;
  pedido: Pedido;
  gravandoPedido: boolean;
  aoDigitarPedido: (p: Pedido) => void;
  aoGravarPedido: (p: Pedido) => void;
}) {
  const contado = item.qtd_contada !== null && item.qtd_contada !== undefined;
  const dif =
    contado && item.qtd_sistema !== null && item.qtd_sistema !== undefined
      ? Number(item.qtd_contada) - Number(item.qtd_sistema)
      : null;
  const fatorDe = (um: string) => opcoes.find((o) => o.um === um)?.fator ?? 1;
  const numero = (t: string) => Number((t || "0").replace(",", "."));
  const total = parcelas.reduce((soma, x) => soma + numero(x.qtd) * fatorDe(x.um), 0);
  // Quanto isso vira no estoque. Só aparece quando há conta a fazer — outra
  // unidade, ou mais de uma parcela: senão repetiria o número do campo.
  const precisaConta =
    parcelas.length > 1 || (parcelas[0] && fatorDe(parcelas[0].um) !== 1);
  const emEstoque = precisaConta && total ? total : null;
  const trocar = (n: number, mudanca: Partial<Parcela>) =>
    parcelas.map((x, k) => (k === n ? { ...x, ...mudanca } : x));
  // 🔑 **Somar outra unidade** (135, 27/10/2026): a garrafa aberta em ML ao lado das
  // fechadas em UN. A parcela nova vem na primeira unidade que ainda não foi usada.
  const livre = opcoes.find((o) => !parcelas.some((x) => x.um === o.um))?.um;

  return (
    <li className="rounded border border-linha bg-superficie p-3.5">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="text-[15.5px] font-semibold leading-tight">{item.produto}</p>
          <p className="mt-0.5 text-[12.5px] text-suave">
            <span className="mono">{item.codigo}</span>
            {item.categoria ? ` · ${item.categoria}` : ""}
            {/* 174: o mínimo do produto, para quem conta decidir se pede. */}
            {item.estoque_minimo !== null && item.estoque_minimo !== undefined && (
              <span data-minimo> · mínimo <b className="mono">{qtd(item.estoque_minimo)}</b> {item.um_estoque ?? ""}</span>
            )}
          </p>
          {/* ⚠️ O local vira o destaque da linha quando a contagem cobre mais
              de um: sem ele, duas linhas do mesmo produto ficam idênticas na
              tela, e quem conta não sabe qual prateleira está na frente. */}
          {item.incluido && (
            <p className="mt-1 text-[12.5px] font-medium text-[var(--color-alerta)]">
              incluído na contagem — não estava na lista
            </p>
          )}
          {mostrarLocal && item.local && (
            <p className="mt-1 text-[13px] font-semibold text-erva">{item.local}</p>
          )}
        </div>
        {contado && dif !== null && (
          <Etiqueta cor={dif === 0 ? "erva" : "alerta"}>
            {dif === 0 ? "confere" : `${dif > 0 ? "+" : ""}${qtd(dif)}`}
          </Etiqueta>
        )}
        {contado && dif === null && <Etiqueta cor="erva">contado</Etiqueta>}
      </div>

      <div className="mt-3 flex flex-wrap items-end gap-2">
        {/* Na contagem cega o servidor NÃO manda o esperado — não é a tela que
            esconde. Sem a coluna, quem conta olha a prateleira e não o número. */}
        {item.qtd_sistema !== null && item.qtd_sistema !== undefined && (
          <div className="w-[104px] shrink-0">
            <span className="rotulo">Sistema</span>
            <p className="mono mt-1.5 py-2 text-[15px] text-suave">
              {qtd(item.qtd_sistema)} {item.um_estoque ?? ""}
            </p>
          </div>
        )}
        <div className="flex flex-col gap-2" data-parcelas={parcelas.length}>
          {parcelas.map((x, n) => (
            <div key={n} className="flex items-end gap-2">
              <label className="w-[118px] shrink-0">
                <span className={`rotulo-campo ${n ? "sr-only" : ""}`}>
                  {n ? `Mais (parcela ${n + 1})` : "Contei"}
                </span>
                <input
                  // `campo-toque`: 16px e alvo grande. Abaixo de 16px o Safari do
                  // iPhone dá zoom ao focar e a tela salta a cada produto contado —
                  // e a utilitária do Tailwind perde para `.campo`, por isso a classe.
                  className={`campo campo-toque mono text-right ${n ? "" : "mt-1.5"}`}
                  inputMode="decimal"
                  data-parcela={n}
                  disabled={!aberto}
                  value={x.qtd}
                  onChange={(e) => aoDigitar(trocar(n, { qtd: e.target.value }))}
                  onBlur={(e) => aoGravar(trocar(n, { qtd: e.target.value }))}
                  enterKeyHint="next"
                  onKeyDown={(e) => {
                    if (e.key === "Enter") {
                      e.preventDefault();
                      // 🔑 Etapa 2 do celular: Enter grava (o blur) e já leva ao PRÓXIMO produto da folha — contar
                      // vira digitar e tocar "próximo" no teclado, sem caçar o campo seguinte com o dedo.
                      const atual = e.target as HTMLInputElement;
                      const todos = [...document.querySelectorAll<HTMLInputElement>('input[data-parcela="0"]:not(:disabled)')];
                      const k = todos.indexOf(atual);
                      const prox = k >= 0 ? todos[k + 1] : undefined;
                      atual.blur();
                      if (prox) { prox.focus(); prox.scrollIntoView({ block: "center", behavior: "smooth" }); }
                    }
                  }}
                />
              </label>
              <label className="w-[92px] shrink-0">
                <span className={`rotulo-campo ${n ? "sr-only" : ""}`}>Unidade</span>
                <select
                  className={`campo campo-toque ${n ? "" : "mt-1.5"}`}
                  data-parcela-um={n}
                  disabled={!aberto}
                  value={x.um}
                  onChange={(e) => {
                    const novas = trocar(n, { um: e.target.value });
                    aoDigitar(novas);
                    if (x.qtd.trim()) aoGravar(novas);
                  }}
                >
                  {opcoes.map((o) => (
                    <option key={o.um} value={o.um}>
                      {o.um}
                    </option>
                  ))}
                </select>
              </label>
              {n > 0 && aberto && (
                <button
                  type="button"
                  className="link-acao pb-2.5 text-[13px]"
                  aria-label={`tirar a parcela ${n + 1}`}
                  onClick={() => {
                    const novas = parcelas.filter((_, k) => k !== n);
                    aoDigitar(novas);
                    aoGravar(novas);
                  }}
                >
                  tirar
                </button>
              )}
            </div>
          ))}
          {aberto && livre && parcelas.length < 8 && (
            <button
              type="button"
              className="link-acao self-start text-[13px]"
              data-somar-parcela
              onClick={() => aoDigitar([...parcelas, { qtd: "", um: livre }])}
            >
              + somar outra unidade
            </button>
          )}
        </div>
        <div className="min-w-0 flex-1 pb-2.5 text-[13px] text-suave">
          <p>
            {gravando
              ? "gravando…"
              : emEstoque
                ? `= ${qtd(emEstoque)} ${item.um_estoque ?? ""}`
                : item.contado_por
                  ? `contado por ${item.contado_por}`
                  : ""}
          </p>
          {/* A lista só traz o que converte de verdade. Quando a embalagem da
              mão não está lá, o caminho é o cadastro do produto — dizer isso
              aqui evita a pessoa achar que o seletor está travado. */}
          {aberto && podeCadastrar && (
            <Link
              href={`/produtos/${item.id_produto}`}
              className="underline underline-offset-2 hover:text-erva"
            >
              contar em outra embalagem?
            </Link>
          )}
        </div>
      </div>

      {/* 🔑 (174) Pedir para compra: vira item da ordem de compra quando a contagem FECHA. */}
      {item.comprado && (aberto || item.qtd_pedir) ? (
        <div className="mt-3 flex flex-wrap items-end gap-2 border-t border-dashed border-linha pt-3" data-pedir>
          {aberto ? (
            <>
              <label className="w-[118px] shrink-0">
                <span className="rotulo-campo">Pedir p/ compra</span>
                <input
                  className="campo campo-toque mono mt-1.5 text-right"
                  inputMode="decimal"
                  data-pedir-qtd
                  placeholder="—"
                  value={pedido.qtd}
                  onChange={(e) => aoDigitarPedido({ ...pedido, qtd: e.target.value })}
                  onBlur={(e) => aoGravarPedido({ ...pedido, qtd: e.target.value })}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") {
                      e.preventDefault();
                      (e.target as HTMLInputElement).blur();
                    }
                  }}
                />
              </label>
              <label className="w-[92px] shrink-0">
                <span className="rotulo-campo">Unidade</span>
                <select
                  className="campo campo-toque mt-1.5"
                  data-pedir-um
                  value={pedido.um}
                  onChange={(e) => {
                    const novo = { ...pedido, um: e.target.value };
                    aoDigitarPedido(novo);
                    if (novo.qtd.trim()) aoGravarPedido(novo);
                  }}
                >
                  {unidadesDePedir(item).map((um) => <option key={um} value={um}>{um}</option>)}
                </select>
              </label>
              <p className="min-w-0 flex-1 pb-2.5 text-[13px] text-suave">
                {gravandoPedido ? "gravando…"
                  : item.qtd_pedir ? `vai para a ordem de compra ao fechar${item.pedir_por ? ` · pedido por ${item.pedir_por}` : ""}` : ""}
              </p>
            </>
          ) : (
            <p className="text-[13px]" data-pedido-fechado>
              Pedido p/ compra: <b className="mono">{qtd(item.qtd_pedir)}</b> {item.um_pedir}
              {item.id_ordem_item
                ? <span className="text-erva"> · foi para a ordem de compra</span>
                : item.pedir_falha
                  ? <span className="text-erro"> · não entrou: {item.pedir_falha}</span>
                  : null}
            </p>
          )}
        </div>
      ) : null}
    </li>
  );
}
