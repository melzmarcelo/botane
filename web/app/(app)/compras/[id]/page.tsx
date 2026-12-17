"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useAviso } from "@/components/aviso-flutuante";
import { useSessao } from "@/lib/sessao";
import { Local, reais } from "@/lib/cadastros";
import BuscaCadastro, { rotuloDe } from "@/components/busca-cadastro";
import { fonteProdutos, ItemBusca } from "@/lib/busca-cadastro";
import {
  Aviso,
  Campo,
  Carregando,
  Cartao,
  Confirmacao,
  Etiqueta,
  Modal,
  Vazio,
} from "@/components/ui";
import { desfazerRecebimento, marcarRecebida } from "@/lib/compras";
import { CORES, rotuloStatus, dataBr, ItemNota, NotaDetalhe, ORIGENS, nomeDoFornecedor } from "../tipos";
import ConversaoDoItem from "./conversao-do-item";
import Voltar from "@/components/voltar";

import { custo, pct, plural } from "@/lib/numeros";
/**
 * Uma nota de entrada, inteira, numa página só.
 *
 * Antes ela abria como um cartão dentro da lista: a tabela de itens ficava
 * espremida embaixo de tudo e o rodapé de valores não existia — quem conferia
 * via as linhas mas não via o total que elas somam, que é justamente o número
 * que se bate contra o papel do fornecedor.
 *
 * A página segue o **mesmo modelo da digitação**: cabeçalho, itens, total. Quem
 * digitou uma nota reconhece a de leitura, e a conferência vira comparar duas
 * telas com a mesma forma em vez de traduzir uma na outra.
 */

// Item de nota vira movimento de estoque: só produto que controla estoque.
const PRODUTOS = fonteProdutos("controla_estoque=true", { comInativos: true });

export default function PaginaNota() {
  const { id } = useParams<{ id: string }>();
  const aviso = useAviso();
  const { pode } = useSessao();

  const [nota, setNota] = useState<NotaDetalhe | null>(null);
  const [locais, setLocais] = useState<Local[]>([]);
  const [erro, setErro] = useState("");
  // O item cuja conversão está aberta na janela.
  const [conversao, setConversao] = useState<ItemNota | null>(null);
  const [ocupado, setOcupado] = useState(false);
  const [confirmando, setConfirmando] = useState<"estornar" | "desfazer-recebimento" | null>(null);
  // A janela do "Marcar como recebida" (168): o nome de quem recebeu é obrigatório.
  const [recebendo, setRecebendo] = useState(false);
  const [recebidoPor, setRecebidoPor] = useState("");
  const [obsRecebido, setObsRecebido] = useState("");
  const [erroRecebido, setErroRecebido] = useState<string | null>(null);
  /** O item cujo produto vai ser SUBSTITUIDO por um cadastro novo.
   *
   * ⚠️ **Nunca `window.confirm`** — e menos ainda neste arquivo, que ja
   * usava `Confirmacao` para o estorno tres telas abaixo. A caixa do
   * navegador tem fonte de sistema, botao em ingles e nenhum lugar para
   * explicar o que a acao faz. */
  const [substituindo, setSubstituindo] = useState<ItemNota | null>(null);
  const [confirmandoInativos, setConfirmandoInativos] = useState(false);
  /** 233: confirmação do lançamento em parte (o que já tem produto; o resto entra ao vincular). */
  const [confirmandoParcial, setConfirmandoParcial] = useState(false);
  const [parcialPedido, setParcialPedido] = useState(false);
  const [escolha, setEscolha] = useState<Record<number, string>>({});
  const [rotuloEscolhido, setRotuloEscolhido] = useState<Record<number, string>>({});
  /** Linhas já vinculadas que estão sendo TROCADAS — a mesma busca do pendente,
   *  aberta sob o nome do produto atual. Existe porque a nota pode chegar casada
   *  no produto errado (códigos que colidem entre fornecedores), e trocar antes
   *  de lançar é o que impede o erro de virar razão. */
  const [trocando, setTrocando] = useState<Record<number, boolean>>({});

  const carregar = useCallback(async () => {
    try {
      const [n, l] = await Promise.all([
        api.get<NotaDetalhe>(`/notas/${id}`),
        api.get<Local[]>("/locais"),
      ]);
      setNota(n);
      setLocais(l);
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Falha ao carregar a nota");
    }
  }, [id]);

  useEffect(() => {
    void carregar();
  }, [carregar]);

  /**
   * 🔑 **`aprender` é escolha de quem confere** (23/10/2026, pedido do dono: *"gostaria
   * de ter a opção de alterar o produto somente para esta nota, e não vincular os
   * produtos"*). Antes a tela mandava sempre `true`: escolher o produto gravava o
   * de-para do fornecedor, e a próxima nota com aquele código entrava sozinha nele —
   * certo quando o código é daquele produto, errado quando o fornecedor mandou outra
   * coisa uma vez. Com `false`, só esta linha muda (e o item guarda a marca).
   */
  async function vincular(item: ItemNota, aprender = true, idProduto?: number) {
    const id_produto = idProduto ?? Number(escolha[item.id]);
    if (!id_produto) return;
    setOcupado(true);
    try {
      const r = await api.post<{ message: string }>(`/notas/itens/${item.id}/vincular`, {
        id_produto,
        aprender,
      });
      aviso.sucesso(r.message);
      setEscolha({ ...escolha, [item.id]: "" });
      setTrocando((t) => ({ ...t, [item.id]: false }));
      await carregar();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível vincular");
    } finally {
      setOcupado(false);
    }
  }

  async function criarProduto(item: ItemNota) {
    // ⚠️ **Sobre item JÁ vinculado, confirma antes.** Sem a pergunta, um clique
    // distraído criaria um segundo cadastro para um insumo que já tem o seu — e
    // custo médio partido em dois é dos estragos mais caros de desfazer.
    if (item.id_produto && !substituindo) {
      setSubstituindo(item);
      return;
    }
    setSubstituindo(null);
    setOcupado(true);
    try {
      const r = await api.post<{ message: string }>(
        `/notas/itens/${item.id}/criar-produto`,
        { substituir: !!item.id_produto },
      );
      aviso.sucesso(r.message);
      setTrocando((t) => ({ ...t, [item.id]: false }));
      await carregar();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível criar o produto");
    } finally {
      setOcupado(false);
    }
  }

  async function ignorar(item: ItemNota) {
    setOcupado(true);
    try {
      const r = await api.post<{ message: string }>(`/notas/itens/${item.id}/ignorar`, {});
      aviso.sucesso(r.message);
      await carregar();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível ignorar");
    } finally {
      setOcupado(false);
    }
  }

  async function reconciliar() {
    setOcupado(true);
    try {
      const r = await api.post<{ vinculados: number; message: string }>(
        `/notas/reconciliar?id_nota=${id}`,
      );
      if (r.vinculados) aviso.sucesso(r.message);
      else aviso.erro(r.message + " — cadastre os produtos ou importe o catálogo do Omie.");
      await carregar();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível reconciliar");
    } finally {
      setOcupado(false);
    }
  }

  /** Produtos INATIVOS ligados à nota (os fundidos ficam de fora: esses o servidor
   *  recusa sempre e diz para onde ir). */
  const inativos = (nota?.itens ?? []).filter(
    (i) => i.id_produto && !i.ignorado && !i.lancado_em && i.produto_ativo === false && !i.produto_fundido_em,
  );

  /**
   * 🔑 **Entrada em produto inativo, só confirmada** (pedido do dono, 06/11/2026:
   * *"caso quiser, pode dar entrada mesmo inativado"*). A caixa lista quais são, e
   * só então a nota vai com `aceitar_inativos`.
   */
  async function lancar(aceitarInativos = false, parcial = parcialPedido) {
    setParcialPedido(parcial);
    if (inativos.length && !aceitarInativos) {
      setConfirmandoParcial(false);
      setConfirmandoInativos(true);
      return;
    }
    setConfirmandoInativos(false);
    setConfirmandoParcial(false);
    setOcupado(true);
    try {
      const r = await api.post<{ itens_lancados: number; valor: number; pendentes?: number }>(
        `/notas/${id}/lancar`,
        { aceitar_inativos: aceitarInativos, parcial },
      );
      aviso.sucesso(
        `${plural(r.itens_lancados, "item", "itens")} no estoque, ${reais(Number(r.valor))} — o custo médio de ` +
          "cada insumo foi recalculado." +
          (r.pendentes ? ` ${plural(r.pendentes, "item", "itens")} sem produto entra(m) ao ser(em) vinculado(s).` : ""),
      );
      await carregar();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível lançar");
    } finally {
      setOcupado(false);
    }
  }

  /**
   * 🔑 **Reler a nota no Omie** (09/09/2026, pedido do dono: *"quando tem
   * ajuste em alguma nota no Omie precisamos trazer isto para o Botané … e
   * também dentro da nota ter um botão para atualizar a nota"*).
   *
   * A sincronização compara o cabeçalho da lista, que é a chamada barata, e por
   * isso enxerga o que mexe em valor ou data. Item trocado por outro do mesmo
   * preço não muda cabeçalho nenhum — e é para esse caso que este botão existe.
   *
   * ⚠️ **A resposta DIZ se algo mudou.** "Nota atualizada" depois de uma
   * releitura que não mudou nada faria a pessoa procurar a diferença que não
   * existe: o servidor devolve `mudou`, e o aviso segue ele.
   */
  async function atualizarDoOmie() {
    setOcupado(true);
    try {
      const r = await api.post<{ message: string; mudou: boolean }>(
        `/notas/${id}/atualizar-do-omie`, {});
      // ⚠️ **`sucesso` nos dois casos, e nao um `info` inventado.** O aviso
      // tem DOIS estados de proposito (ok e erro), e "nada mudou" e um
      // resultado bem-sucedido -- quem clicou queria saber, e agora sabe. Quem
      // distingue e a FRASE, que o servidor escreve.
      aviso.sucesso(r.message);
      await carregar();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível atualizar");
    } finally {
      setOcupado(false);
    }
  }

  async function estornar() {
    setOcupado(true);
    try {
      const r = await api.post<{ estornados: number }>(`/notas/${id}/estornar`, {});
      aviso.sucesso(`${plural(r.estornados, "movimento desfeito", "movimentos desfeitos")} — o razão guarda os dois lados.`);
      setConfirmando(null);
      await carregar();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível estornar");
    } finally {
      setOcupado(false);
    }
  }

  /**
   * 🔑 **Marcar como recebida** (migração 168, pedido do dono, 26/11/2026): com
   * "Somente recebidas" desligado no Omie, a nota chega conciliada antes da mercadoria.
   * Quem recebe marca aqui, com o nome de quem recebeu; outra pessoa confere as
   * recebidas e dá o recebimento no Omie, e a sincronização a traz como lançada.
   */
  async function receber() {
    const nome = recebidoPor.trim();
    if (nome.length < 2) {
      setErroRecebido("Informe o nome de quem recebeu a mercadoria.");
      return;
    }
    setOcupado(true);
    try {
      const r = await marcarRecebida(Number(id), nome, obsRecebido);
      aviso.sucesso(r.message);
      setRecebendo(false);
      await carregar();
    } catch (e) {
      setErroRecebido(e instanceof Error ? e.message : "Não foi possível marcar como recebida");
    } finally {
      setOcupado(false);
    }
  }

  async function desfazerReceb() {
    setOcupado(true);
    try {
      const r = await desfazerRecebimento(Number(id));
      aviso.sucesso(r.message);
      setConfirmando(null);
      await carregar();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível desfazer o recebimento");
    } finally {
      setOcupado(false);
    }
  }

  if (erro) return <Aviso tipo="erro">{erro}</Aviso>;
  if (!nota) return <Carregando />;

  const pendentes = nota.itens.filter((i) => !i.id_produto && !i.ignorado);
  const localDaNota = locais.find((l) => l.id === nota.id_local)?.nome ?? "";
  const lancada = nota.status === "LANCADA";
  // 233: itens com produto que ainda não estão no razão (antes de lançar, todos os vinculados).
  const vinculadosALancar = nota.itens.filter((i) => i.id_produto && !i.ignorado && !i.lancado_em);
  const prontosDepois = lancada ? (nota.falta_lancar?.prontos ?? 0) : 0;
  /**
   * 🔑 **Cancelada no Omie** (09/10/2026, relato do dono: a nota 87313 foi
   * cancelada lá e seguia pendente aqui). Quem marca é o servidor, ao importar ou
   * ao "atualizar do Omie"; a tela só deixa de oferecer o que não cabe mais.
   */
  const cancelada = nota.status === "CANCELADA";
  // 🔑 Excluída no Omie depois de importada (20/10/2026): igual à cancelada.
  const naoEncontrada = nota.status === "NAO_ENCONTRADA";
  // A soma dos itens, como ela aparece na nota — antes de frete, desconto e
  // IPI/ST. É esta linha que se bate contra o papel do fornecedor.
  const somaItens = nota.itens.reduce(
    (s, i) => s + Number(i.valor_total || Number(i.quantidade) * Number(i.valor_unitario)),
    0,
  );

  return (
    <div className="flex flex-col gap-6">
      <header>
        <Voltar href="/compras">
          notas de entrada
        </Voltar>
        <h1 className="mt-1 text-[24px] font-bold tracking-tight sm:text-[30px]">
          NF {nota.numero ?? "—"}
        </h1>
        <div className="mt-1.5 flex flex-wrap items-center gap-2">
          <Etiqueta cor={CORES[nota.status]}>{rotuloStatus(nota.status)}</Etiqueta>
          {lancada && !!(nota.falta_lancar?.pendentes || nota.falta_lancar?.prontos) && (
            <span data-lancada-em-parte><Etiqueta cor="alerta">em parte</Etiqueta></span>
          )}
          <Etiqueta>{ORIGENS[nota.origem] ?? nota.origem.toLowerCase()}</Etiqueta>
          {nota.chave_nfe && (
            <Etiqueta>
              chave {nota.chave_nfe.slice(0, 8)}…{nota.chave_nfe.slice(-6)}
            </Etiqueta>
          )}
          {lancada && nota.lancada_em && (
            <Etiqueta cor="erva">lançada em {dataBr(nota.lancada_em)}</Etiqueta>
          )}
        </div>
        {nota.recebido_por && (
          <p id="nota-recebida-por" className="mt-2 text-[14px]">
            Recebida por <b>{nota.recebido_por}</b>
            {nota.recebido_em && ` em ${dataBr(nota.recebido_em)}`}
            {nota.recebido_marcado_por && (
              <span className="text-suave"> · marcada por {nota.recebido_marcado_por}</span>
            )}
            {nota.status === "RECEBIDA" && (
              <span className="text-suave"> · falta dar o recebimento no Omie</span>
            )}
            {nota.status === "IMPORTADA" && (
              <span className="text-suave"> · fica recebida quando os itens sem produto forem resolvidos</span>
            )}
            {nota.recebido_observacao && (
              <span className="block text-[13.5px] text-suave" id="nota-recebido-obs">
                Observação: {nota.recebido_observacao}
              </span>
            )}
          </p>
        )}
        <p className="mt-2 max-w-[70ch] prosa text-suave">
          {nomeDoFornecedor(nota)}
          {nota.cnpj_emitente && ` · ${nota.cnpj_emitente}`}
        </p>
        {cancelada && (
          <p className="mt-3 max-w-[70ch] rounded border border-linha bg-superficie px-3 py-2 text-[14px]">
            Esta nota foi <b>cancelada no Omie</b>. Ela não entra no estoque e saiu da fila
            de conciliação. Se o cancelamento for desfeito lá, use “atualizar do Omie”.
          </p>
        )}
        {naoEncontrada && (
          <p id="nota-nao-encontrada"
             className="mt-3 max-w-[70ch] rounded border border-linha bg-superficie px-3 py-2 text-[14px]">
            Esta nota <b>não foi encontrada no Omie</b> — foi excluída lá depois de importada.
            Ela não entra no estoque e saiu da fila de conciliação. Se ela voltar a existir lá,
            use “atualizar do Omie”.
          </p>
        )}

        <div className="mt-4 flex flex-wrap items-center gap-2">
          {!lancada && !cancelada && !naoEncontrada && pode("compras.lancar") && (
            <button
              className="btn btn-primario"
              onClick={() => void lancar()}
              aria-busy={ocupado} disabled={ocupado || !!pendentes.length}
              title={pendentes.length ? "Há item sem produto vinculado" : undefined}
            >
              Lançar no estoque
            </button>
          )}
          {/* 🔑 Lote 2 (233, 17/12/2026): um item sem produto não segura mais a nota inteira. */}
          {!lancada && !cancelada && !naoEncontrada && pode("compras.lancar")
            && !!pendentes.length && !!vinculadosALancar.length && (
            <button
              id="nota-lancar-parcial"
              className="btn btn-secundario"
              onClick={() => setConfirmandoParcial(true)}
              aria-busy={ocupado} disabled={ocupado}
              title="Lança os itens que já têm produto; os outros entram sozinhos quando forem vinculados"
            >
              Lançar o que já está vinculado ({vinculadosALancar.length} de {vinculadosALancar.length + pendentes.length})
            </button>
          )}
          {lancada && prontosDepois > 0 && pode("compras.lancar") && (
            <button
              id="nota-lancar-faltantes"
              className="btn btn-primario"
              onClick={() => void lancar(false, true)}
              aria-busy={ocupado} disabled={ocupado}
            >
              Lançar {plural(prontosDepois, "item que falta", "itens que faltam")}
            </button>
          )}
          {/* Nota digitada e ainda não lançada se corrige: quem digitou vinte
              itens acha o erro no item três, e descartar tudo era a única
              saída. A que veio do XML ou do Omie não entra aqui — ela é o
              documento do fornecedor. */}
          {nota.origem === "MANUAL" && !lancada && pode("compras.notas") && (
            <Link href={`/compras/${nota.id}/editar`} className="btn btn-secundario">
              Corrigir
            </Link>
          )}
          {/* 🔑 **Só a nota que VEIO do Omie**, e só antes de lançar. A digitada
              se corrige ali ao lado; a do XML é o documento do fornecedor, e
              não há de onde reler. Lançada, o razão já tem os movimentos: o
              caminho é estornar primeiro, e o servidor recusa com essa frase.
              ⚠️ Esconder o botão na nota lançada é melhor que mostrá-lo e
              recusar — quem clica espera que aconteça. */}
          {nota.origem === "OMIE" && !lancada && pode("compras.notas") && (
            <button
              className="btn btn-secundario"
              onClick={atualizarDoOmie}
              aria-busy={ocupado} disabled={ocupado}
              title="Relê esta nota no Omie e traz o que mudou lá"
            >
              Atualizar do Omie
            </button>
          )}
          {nota.pode_receber && pode("compras.notas") && (
            <button
              id="nota-marcar-recebida"
              className="btn btn-secundario"
              onClick={() => { setRecebidoPor(""); setObsRecebido(""); setErroRecebido(null); setRecebendo(true); }}
              disabled={ocupado}
              title="A mercadoria chegou: registra quem recebeu, para depois dar o recebimento no Omie"
            >
              Marcar como recebida
            </button>
          )}
          {(nota.status === "RECEBIDA" || (nota.status === "IMPORTADA" && !!nota.recebido_por))
            && pode("compras.notas") && (
            <button
              id="nota-desfazer-recebida"
              className="btn btn-secundario"
              onClick={() => setConfirmando("desfazer-recebimento")}
              disabled={ocupado}
            >
              Desfazer recebimento
            </button>
          )}
          {lancada && pode("estoque.ajuste") && (
            <button
              className="btn btn-secundario"
              onClick={() => setConfirmando("estornar")}
              aria-busy={ocupado} disabled={ocupado}
            >
              Estornar
            </button>
          )}
        </div>
      </header>

      {!!pendentes.length && (
        <Aviso tipo="info">
          {lancada ? (
            <>
              <b>Nota lançada em parte.</b> {plural(pendentes.length, "item", "itens")} sem produto
              {pendentes.length === 1 ? " ficou" : " ficaram"} de fora — ao vincular, entra no estoque sozinho, com a
              data da nota.
            </>
          ) : (
            <>
              {plural(pendentes.length, "item", "itens")} sem produto vinculado. Dá para lançar já o que está
              vinculado; o resto entra quando for resolvido — importar errado é pior que não importar.
            </>
          )}{" "}Se os produtos já foram cadastrados
          depois desta nota,{" "}
          <button className="link-acao" onClick={reconciliar}>
            procure de novo
          </button>
          .
        </Aviso>
      )}

      {/* ------------------------------------------------------- cabeçalho */}
      <Cartao titulo="Cabeçalho" descricao="O que identifica a nota e de quem ela veio.">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Campo rotulo="Fornecedor">
            <p className="mt-1.5 text-[15px]">
              {nomeDoFornecedor(nota, "—")}
            </p>
          </Campo>
          <Campo rotulo="Número">
            <p className="mono mt-1.5 text-[15px]">{nota.numero ?? "—"}</p>
          </Campo>
          <Campo rotulo="Série">
            <p className="mono mt-1.5 text-[15px]">{nota.serie ?? "—"}</p>
          </Campo>
          <Campo rotulo="Emissão">
            <p className="mono mt-1.5 text-[15px]">{dataBr(nota.data_emissao)}</p>
          </Campo>
          <Campo rotulo="Entrada">
            <p className="mono mt-1.5 text-[15px]">{dataBr(nota.data_entrada)}</p>
          </Campo>
          <Campo rotulo="CNPJ do emitente">
            <p className="mono mt-1.5 text-[15px]">{nota.cnpj_emitente ?? "—"}</p>
          </Campo>
          <Campo rotulo="Origem">
            <p className="mt-1.5 text-[15px]">{ORIGENS[nota.origem] ?? nota.origem}</p>
          </Campo>
          {/* Reserva, não regra: cada produto entra no local do CADASTRO dele.
              Este vale para o produto que ainda não tem um definido. */}
          <Campo rotulo="Local de reserva" dica="para produto sem local no cadastro">
            <p className="mt-1.5 text-[15px]">{localDaNota || "—"}</p>
          </Campo>
        </div>
        {nota.chave_nfe && (
          <p className="mono mt-4 break-all text-[12.5px] text-suave">
            chave da NF-e: {nota.chave_nfe}
          </p>
        )}
      </Cartao>

      {/* ------------------------------------------------------------ itens */}
      <Cartao
        titulo="Itens"
        descricao="O que veio na nota, para onde vai e por quanto entra no estoque."
        acao={<Etiqueta>{plural(nota.itens.length, "item", "itens")}</Etiqueta>}
      >
        {!nota.itens.length ? (
          <Vazio>Esta nota não tem item nenhum.</Vazio>
        ) : (
          <div className="grid-rolante">
            <table className="tabela">
              <thead>
                <tr>
                  {/* ⚠️ A largura mora na COLUNA, e com `min-w` além do `w`:
                      em `table-layout: auto` o navegador ignora a largura
                      sugerida quando falta espaço. Somadas, elas passavam da
                      área útil e empurravam o "custo un." — a coluna que mais
                      interessa a quem confere — para fora da tela. */}
                  <th className="num w-[36px] min-w-[36px]">#</th>
                  <th className="min-w-[150px]">Item da nota</th>
                  <th className="num w-[96px] min-w-[96px]">Qtd</th>
                  <th className="num w-[92px] min-w-[92px]">Valor un.</th>
                  <th className="num w-[96px] min-w-[96px]">Total do item</th>
                  <th className="num w-[92px] min-w-[92px]">Frete rateado</th>
                  <th className="min-w-[176px]">Produto no sistema</th>
                  <th className="min-w-[96px]">Entra em</th>
                  <th className="num w-[100px] min-w-[100px]">Custo un.</th>
                </tr>
              </thead>
              <tbody>
                {nota.itens.map((i) => (
                  <tr key={i.id} className={i.ignorado ? "opacity-55" : ""}>
                    <td className="num mono text-suave">{i.seq}</td>
                    <td>
                      <span className="font-semibold">{i.descricao_fornecedor}</span>
                      <span className="mono block text-[12px] text-suave">
                        {i.codigo_fornecedor ?? "—"}
                        {i.codigo_barras && ` · EAN ${i.codigo_barras}`}
                        {i.lote_nf && ` · lote ${i.lote_nf}`}
                      </span>
                    </td>
                    <td className="num whitespace-nowrap">
                      {Number(i.quantidade)} {i.um_nota ?? ""}
                      {i.quantidade_convertida && (
                        <span className="block text-[12px] text-suave">
                          = {Number(i.quantidade_convertida)} {i.um_estoque ?? ""}
                        </span>
                      )}
                    </td>
                    {/* 🔑 **O valor unitário é o da NOTA — por caixa, por fardo,
                        pelo que o fornecedor vendeu** (15/09/2026, relatado pelo
                        dono: *"no item 1 não está realizando a conversão correta
                        do valor unitário"*). E a conta estava certa: a coluna
                        "Custo un." ao lado já mostrava os R$ 64,00 por garrafa.
                        O que faltava era a coluna DIZER de que unidade ela fala:
                        "R$ 384,00" na mesma linha de "= 6 UN" lê como 384 por
                        garrafa, e ninguém percorre cinco colunas para conferir.
                        ⚠️ A unidade vai na CÉLULA, não no cabeçalho: ela muda de
                        linha para linha — uma nota traz caixa, fardo e quilo. */}
                    <td className="num mono">
                      {custo(Number(i.valor_unitario))}
                      {i.um_nota && (
                        <span className="text-[12px] text-suave"> /{i.um_nota}</span>
                      )}
                    </td>
                    <td className="num mono">
                      {reais(
                        Number(i.valor_total) ||
                          Number(i.quantidade) * Number(i.valor_unitario),
                      )}
                      {(Number(i.valor_desconto) > 0 || Number(i.valor_acrescimo) > 0) && (
                        <span className="block text-[11.5px] text-suave">
                          {Number(i.valor_desconto) > 0 &&
                            `− ${reais(Number(i.valor_desconto))}`}
                          {Number(i.valor_acrescimo) > 0 &&
                            ` + ${reais(Number(i.valor_acrescimo))}`}
                        </span>
                      )}
                    </td>
                    <td className="num mono text-suave">
                      {reais(Number(i.valor_frete_rateado))}
                    </td>
                    <td>
                      {i.id_produto && !trocando[i.id] ? (
                        // 🔑 **Clicar no produto abre a conversão DESTE item**
                        // (pedido do dono). Antes era preciso sair da
                        // conferência, abrir o produto, acrescentar a unidade e
                        // voltar — e quem confere trinta linhas não ia.
                        // ⚠️ O aviso de divergência fica na MESMA célula: é
                        // onde o olho está quando confere, e um alerta no topo
                        // da tela não diz de qual linha ele fala.
                        <div className="flex flex-col items-start gap-1">
                          <button
                            type="button"
                            className="link-acao text-left font-medium text-erva"
                            onClick={() => setConversao(i)}
                            title="ver e ajustar a conversão deste item"
                          >
                            {i.produto}
                            {i.fator_diverge && (
                              <span className="mt-0.5 block">
                                <Etiqueta cor="alerta">a nota diz outra conversão</Etiqueta>
                              </span>
                            )}
                          </button>
                          {/* 🔑 **O pré-cadastro se anuncia na LINHA.** Produto
                              criado a partir da nota entra rascunho: falta
                              unidade e fator, e quem sabe os dois é quem está
                              conferindo — não adianta só o alerta do início. */}
                          {i.produto_status === "RASCUNHO" && (
                            <Etiqueta cor="alerta">rascunho — completar cadastro</Etiqueta>
                          )}
                          {/* 🔑 Produto INATIVO na linha (06/11/2026): entra no
                              estoque só se quem lança confirmar. */}
                          {i.produto_ativo === false && (
                            <span data-produto-inativo={i.id}>
                              <Etiqueta cor="alerta">
                                {i.produto_fundido_em
                                  ? "inativo (fundido) — troque pelo principal"
                                  : "produto inativo"}
                              </Etiqueta>
                            </span>
                          )}
                          {/* A escolha que não ensinou nada se anuncia: senão quem
                              conferir a próxima nota não entende por que ela veio
                              pendente de novo. */}
                          {i.so_nesta_nota && (
                            <Etiqueta cor="neutro">só nesta nota</Etiqueta>
                          )}
                          {/* 🔑 **Trocar o produto da linha** (pedido do dono,
                              14/09/2026). A nota pode chegar CASADA no produto
                              errado — o mesmo código significando coisas
                              diferentes em fornecedores diferentes — e só dava
                              para escolher produto em item pendente. Trocar
                              antes de lançar é o que impede o erro de virar
                              razão, que é append-only. */}
                          {pode("compras.conciliar") && (nota.status !== "LANCADA" || !i.lancado_em) && (
                            <button
                              type="button"
                              className="link-acao text-[12.5px]"
                              onClick={() =>
                                setTrocando((t) => ({ ...t, [i.id]: true }))
                              }
                            >
                              não é este produto
                            </button>
                          )}
                        </div>
                      ) : i.ignorado && !trocando[i.id] ? (
                        <Etiqueta>fora do estoque</Etiqueta>
                      ) : pode("compras.conciliar") ? (
                        <div className="flex flex-col gap-1.5">
                          {trocando[i.id] && i.produto && (
                            <span className="text-[12px] text-suave">
                              hoje está em <b className="font-medium">{i.produto}</b> — escolha
                              o certo
                            </span>
                          )}
                          {/* 🔑 **O produto existe, mas está INATIVO** (pedido do
                              dono, 06/11/2026: *"o usuário não entende por que o
                              produto não foi criado e a nota está faltando o
                              item"*). A cascata não casa nota nova com cadastro
                              inativo; a linha agora diz quem ela acharia, e
                              usar mesmo assim é um clique. */}
                          {i.inativo_encontrado && !trocando[i.id] && (
                            <div
                              className="rounded-md border border-alerta/40 px-2.5 py-1.5 text-[12.5px]"
                              data-inativo-encontrado={i.id}
                            >
                              <span className="block">
                                Encontrado no cadastro, mas <b>inativo</b>:{" "}
                                <b className="font-medium">
                                  {i.inativo_encontrado.nome} ({i.inativo_encontrado.codigo})
                                </b>
                              </span>
                              <button
                                type="button"
                                className="link-acao"
                                data-acao="usar-inativo"
                                disabled={ocupado}
                                // ⚠️ Só nesta nota (`aprender=false`): o código do
                                // fornecedor não passa a apontar para um cadastro
                                // inativo — a próxima nota avisa de novo.
                                onClick={() =>
                                  void vincular(i, false, i.inativo_encontrado!.id)
                                }
                                title="vincula só esta linha a este produto; ao lançar, a nota pede confirmação para dar entrada nele"
                              >
                                usar mesmo inativo
                              </button>
                            </div>
                          )}
                          <BuscaCadastro
                            fonte={PRODUTOS}
                            selecionado={
                              escolha[i.id]
                                ? {
                                    id: Number(escolha[i.id]),
                                    rotulo: rotuloEscolhido[i.id] ?? "",
                                  }
                                : null
                            }
                            aoEscolher={(item: ItemBusca | null) => {
                              setEscolha({ ...escolha, [i.id]: item ? String(item.id) : "" });
                              setRotuloEscolhido((r) => ({
                                ...r,
                                [i.id]: item ? rotuloDe(item) : "",
                              }));
                            }}
                          />
                          {i.sugestao_nome && (
                            <span className="text-[12px] text-suave">
                              palpite: {i.sugestao_nome} ({Number(i.sugestao_score).toFixed(0)}%)
                            </span>
                          )}
                          <span className="flex gap-3">
                            <button
                              className="link-acao"
                              onClick={() => void vincular(i)}
                              disabled={!escolha[i.id]}
                              title="usa este produto e ensina: a próxima nota deste fornecedor com este código entra nele sozinha"
                            >
                              {trocando[i.id] ? "trocar e vincular" : "vincular"}
                            </button>
                            {/* 🔑 **Só nesta nota** (23/10/2026, pedido do dono): o
                                produto vale para esta linha e nada é aprendido. */}
                            <button
                              className="link-acao"
                              data-acao="so-nesta-nota"
                              onClick={() => void vincular(i, false)}
                              disabled={!escolha[i.id]}
                              title="usa este produto só nesta nota, sem vincular o código do fornecedor"
                            >
                              só nesta nota
                            </button>
                            {/* O insumo ainda não existe no cadastro: criar daqui
                                poupa sair da tela, cadastrar e voltar. */}
                            {pode("cadastros.produtos") && (
                              <button
                                className="link-acao"
                                onClick={() => void criarProduto(i)}
                              >
                                criar produto
                              </button>
                            )}
                            <button
                              className="link-acao link-acao-erro"
                              onClick={() => void ignorar(i)}
                            >
                              não controla estoque
                            </button>
                            {trocando[i.id] && (
                              <button
                                className="link-acao"
                                onClick={() => {
                                  setTrocando((t) => ({ ...t, [i.id]: false }));
                                  setEscolha({ ...escolha, [i.id]: "" });
                                }}
                              >
                                cancelar
                              </button>
                            )}
                          </span>
                        </div>
                      ) : (
                        <span className="flex flex-col items-start gap-1">
                          <Etiqueta cor="alerta">pendente</Etiqueta>
                          {i.inativo_encontrado && (
                            <span className="text-[12px] text-suave">
                              {i.inativo_encontrado.nome} está inativo no cadastro
                            </span>
                          )}
                        </span>
                      )}
                    </td>
                    {/* Cada item vai para o local do CADASTRO do produto: a
                        mesma nota traz congelado e seco. Sem local no produto,
                        vale o da nota — e a coluna diz qual é. */}
                    <td className="whitespace-nowrap text-[13px]">
                      {i.id_produto ? (
                        i.local_destino ? (
                          <span>{i.local_destino}</span>
                        ) : (
                          <span className="text-suave">
                            {localDaNota || "local da nota"}
                            <span className="block text-[11.5px]">sem local no cadastro</span>
                          </span>
                        )
                      ) : (
                        <span className="text-suave">—</span>
                      )}
                    </td>
                    <td className="num">
                      {i.custo_aquisicao_unitario ? (
                        <>
                          <span className="mono font-semibold">
                            {custo(Number(i.custo_aquisicao_unitario))}
                            {/* O par da anterior: aqui é o custo por unidade de
                                ESTOQUE, que é o que vai para o razão. */}
                            {i.um_estoque && (
                              <span className="text-[12px] font-normal text-suave">
                                {" "}
                                /{i.um_estoque}
                              </span>
                            )}
                          </span>
                          {i.variacao_preco_pct !== null && (
                            // ⚠️ **Quem decide é o SERVIDOR** (`variacao_acima`).
                            // Aqui havia `> 10` cravado, enquanto a loja
                            // configurava o limite na tela de Lojas e nada o
                            // lia — os dois nem concordavam no padrão, que no
                            // banco é 15. Refazer a comparação aqui seria a
                            // segunda versão da mesma regra.
                            <span
                              className={`block text-[12px] ${
                                i.variacao_acima ? "text-erro" : "text-suave"
                              }`}
                              title={
                                nota.alerta_variacao_pct
                                  ? `esta loja avisa acima de ${pct(nota.alerta_variacao_pct)}`
                                  : undefined
                              }
                            >
                              {Number(i.variacao_preco_pct) > 0 ? "+" : ""}
                              {Number(i.variacao_preco_pct).toFixed(1).replace(".", ",")}% vs. última compra
                            </span>
                          )}
                        </>
                      ) : (
                        "—"
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Cartao>

      {/* ------------------------------------------------------------ total */}
      <Cartao titulo="Total" descricao="O que a nota soma — e o que disso vira custo.">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Campo rotulo="Produtos">
            <p className="mono mt-1.5 text-[15px]">{reais(somaItens)}</p>
          </Campo>
          <Campo rotulo="Frete">
            <p className="mono mt-1.5 text-[15px]">{reais(Number(nota.valor_frete))}</p>
          </Campo>
          <Campo rotulo="Desconto">
            <p className="mono mt-1.5 text-[15px]">
              {Number(nota.valor_desconto) > 0 ? "− " : ""}
              {reais(Number(nota.valor_desconto))}
            </p>
          </Campo>
          <Campo rotulo="IPI / ST / outros">
            <p className="mono mt-1.5 text-[15px]">
              {reais(Number(nota.valor_outros))}
            </p>
          </Campo>
        </div>

        <div className="mt-5 flex flex-wrap items-baseline justify-between gap-3 border-t-2 border-linha2 pt-4">
          <span className="text-[15px] font-semibold">Total da nota</span>
          <span className="mono text-[22px] font-bold">{reais(Number(nota.valor_total))}</span>
        </div>

        <p className="mt-4 max-w-[80ch] text-[13.5px] leading-snug prosa text-suave">
          O <b>custo un.</b> da coluna dos itens já traz o frete rateado e a conversão da
          embalagem: é ele que vira custo médio no estoque, não o valor unitário da nota.
        </p>
      </Cartao>

      {confirmando === "estornar" && (
        <Confirmacao
          titulo="Desfazer o lançamento da nota"
          rotuloConfirmar="Estornar"
          perigo
          ocupado={ocupado}
          aoCancelar={() => setConfirmando(null)}
          aoConfirmar={() => void estornar()}
        >
          <p>
            Estornar a <b>NF {nota.numero ?? "—"}</b> de{" "}
            <b>{nomeDoFornecedor(nota, "—")}</b>?
          </p>
          <p className="mt-3 text-[13.5px] text-suave">
            Cada entrada ganha uma contrapartida no razão e o custo médio volta a ser
            recalculado. Nada se apaga: os dois movimentos ficam à vista.
          </p>
        </Confirmacao>
      )}

      {recebendo && (
        <Modal titulo="Marcar a nota como recebida" largura="480px"
               aoFechar={() => setRecebendo(false)}>
          <form id="form-recebida" onSubmit={(e) => { e.preventDefault(); void receber(); }}>
            <p className="text-[15px] leading-snug">
              A mercadoria da <b>NF {nota.numero ?? "—"}</b> de{" "}
              <b>{nomeDoFornecedor(nota, "—")}</b> chegou. Depois, alguém
              confere as recebidas e dá o recebimento no Omie — e ela volta lançada.
            </p>
            <Campo rotulo="Quem recebeu" erro={erroRecebido} className="mt-4">
              <input
                id="nota-recebido-por"
                className="campo"
                value={recebidoPor}
                maxLength={120}
                autoFocus
                required
                onChange={(e) => { setRecebidoPor(e.target.value); setErroRecebido(null); }}
              />
            </Campo>
            {/* 11/12/2026, pedido do dono: observação na mesma janela, não obrigatória. */}
            <Campo rotulo="Observação" opcional className="mt-3">
              <textarea id="nota-recebido-obs-campo" className="campo min-h-[4rem]" rows={2} maxLength={500}
                        placeholder="Ex.: chegou uma caixa amassada; faltou 1 fardo"
                        value={obsRecebido} onChange={(e) => setObsRecebido(e.target.value)} />
            </Campo>
            {nota.status === "IMPORTADA" && (
              <p className="mt-3 text-[13.5px] text-suave">
                Esta nota tem item com produto não reconhecido: o recebimento fica registrado, e ela passa a
                recebida quando os itens forem resolvidos.
              </p>
            )}
            <div className="mt-5 flex flex-wrap justify-end gap-2">
              <button type="button" className="btn btn-secundario" onClick={() => setRecebendo(false)}>
                Cancelar
              </button>
              <button type="submit" className="btn btn-primario" aria-busy={ocupado} disabled={ocupado}>
                {ocupado ? "…" : "Marcar como recebida"}
              </button>
            </div>
          </form>
        </Modal>
      )}

      {confirmando === "desfazer-recebimento" && (
        <Confirmacao
          titulo="Desfazer o recebimento"
          rotuloConfirmar="Desfazer"
          ocupado={ocupado}
          aoCancelar={() => setConfirmando(null)}
          aoConfirmar={() => void desfazerReceb()}
        >
          <p>
            {nota.status === "IMPORTADA"
              ? <>O recebimento da <b>NF {nota.numero ?? "—"}</b> é apagado</>
              : <>A <b>NF {nota.numero ?? "—"}</b> volta a conciliada e o nome de quem recebeu</>}
            {" "}({nota.recebido_por}){nota.status === "IMPORTADA" ? "" : " é apagado"}, com a observação.
          </p>
        </Confirmacao>
      )}

      {confirmandoParcial && (
        <Confirmacao
          titulo="Lançar só o que já está vinculado?"
          rotuloConfirmar={`Lançar ${plural(vinculadosALancar.length, "item", "itens")}`}
          ocupado={ocupado}
          aoCancelar={() => setConfirmandoParcial(false)}
          aoConfirmar={() => void lancar(false, true)}
        >
          <p>
            Entram no estoque agora <b>{plural(vinculadosALancar.length, "item", "itens")}</b>. Fica
            {pendentes.length === 1 ? "" : "m"} de fora <b>{plural(pendentes.length, "item", "itens")}</b> sem
            produto:
          </p>
          <ul className="mt-2 list-disc pl-5" data-lista-pendentes>
            {pendentes.map((i) => <li key={i.id}>{i.descricao_fornecedor}</li>)}
          </ul>
          <p className="mt-3 text-[13.5px] text-suave">
            {pendentes.length === 1 ? "Ele continua" : "Eles continuam"} na fila de conciliação. Ao vincular,
            {pendentes.length === 1 ? " entra" : " entram"} no estoque sozinho{pendentes.length === 1 ? "" : "s"}, com a data
            desta nota.
          </p>
        </Confirmacao>
      )}

      {confirmandoInativos && (
        <Confirmacao
          titulo="Dar entrada em produto inativo?"
          rotuloConfirmar="Lançar mesmo assim"
          ocupado={ocupado}
          aoCancelar={() => setConfirmandoInativos(false)}
          aoConfirmar={() => void lancar(true)}
        >
          <p>
            {inativos.length === 1 ? "Este produto está inativo" : "Estes produtos estão inativos"}{" "}
            no cadastro:
          </p>
          <ul className="mt-2 list-disc pl-5" data-lista-inativos>
            {inativos.map((i) => (
              <li key={i.id}>
                <b>{i.produto}</b> ({i.codigo_produto})
              </li>
            ))}
          </ul>
          <p className="mt-3 text-[13.5px] text-suave">
            A mercadoria entra no estoque deles e o cadastro continua inativo. Se voltou a
            ser comprado, o melhor é reativá-lo em Produtos.
          </p>
        </Confirmacao>
      )}

      {substituindo && (
        <Confirmacao
          titulo="Criar um produto novo para esta linha?"
          rotuloConfirmar="Criar e substituir"
          perigo
          ocupado={ocupado}
          aoCancelar={() => setSubstituindo(null)}
          aoConfirmar={() => void criarProduto(substituindo)}
        >
          <p>
            A linha está vinculada a <b>{substituindo.produto}</b>. O produto novo nasce da
            descrição da nota — <b>{substituindo.descricao_fornecedor}</b> — e entra no lugar
            dele nesta nota.
          </p>
          {/* ⚠️ O estrago que esta pergunta evita: um cadastro a mais para um
              insumo que já tem o seu parte o custo médio em dois, e desfazer
              isso depois é dos trabalhos mais caros do sistema. */}
          <p className="mt-3 text-[13.5px] text-suave">
            Se o insumo já existir com outro nome, prefira <b>não é este produto</b> e
            escolha o cadastro certo — dois cadastros para o mesmo insumo partem o custo
            médio em dois.
          </p>
        </Confirmacao>
      )}

      {conversao && conversao.id_produto && (
        <ConversaoDoItem
          idProduto={conversao.id_produto}
          produto={conversao.produto ?? ""}
          umEstoque={conversao.um_estoque}
          umNota={conversao.um_nota}
          fatorCadastro={conversao.fator_cadastro}
          fatorDeclarado={conversao.fator_declarado}
          podeEditar={pode("cadastros.produtos")}
          aoFechar={() => setConversao(null)}
          aoSalvar={() => void carregar()}
        />
      )}
    </div>
  );
}
