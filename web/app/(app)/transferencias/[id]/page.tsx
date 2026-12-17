"use client";

import Link from "next/link";
import Voltar from "@/components/voltar";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import VincularCadastro from "@/components/vincular-cadastro";
import ExcluirDoProgramador from "@/components/excluir-do-programador";
import { Aviso, Campo, Carregando, Cartao, Confirmacao, Etiqueta, Vazio } from "@/components/ui";
import { api, definirUnidade } from "@/lib/api";
import { useSessao } from "@/lib/sessao";
import { apontarProdutoNaRemessa, excluirRemessa } from "@/lib/transferencias-estoque";
import { qtd } from "@/lib/numeros";
import { imprimirRemessa } from "@/lib/transferencias-estoque";
import type { ItemSolicitado } from "@/lib/solicitados";

import IncluirItens from "./incluir-itens";
import RemessaProgramada from "./programada";

/**
 * Uma remessa: o que foi despachado, e a conferência de quem recebe.
 *
 * 🔑 **É aqui que o razão se mexe — nas duas lojas, no mesmo instante.** Até o
 * recebimento nada foi lançado: a quantidade continua no estoque da origem. Por
 * isso cancelar não estorna nada, e por isso receber duas vezes é recusado.
 *
 * 🔑 **O que não chegou vira PERDA na origem, não sobra de saldo.** Deixar a
 * diferença na prateleira de quem mandou faria a próxima contagem cobrir o
 * buraco como *ajuste de inventário* — que é onde a diferença some sem nome.
 */

type Item = {
  id: number;
  /** 232: nulo no item fora do cadastro ainda sem produto apontado. */
  id_produto: number | null;
  /** 232 (melhoria #8): foi pelo nome, sem baixa na origem. */
  fora_do_cadastro?: boolean;
  descricao_livre?: string | null;
  recebido_sem_estoque?: boolean;
  nome: string;
  codigo: string;
  um_estoque: string | null;
  qtd_enviada: number;
  qtd_recebida: number | null;
  saldo_origem: number;
  /** (178) A remessa é um lote: cada item diz de que local sai. */
  id_local_origem: number;
  local_origem_item: string;
  observacao: string | null;
  id_movimento_saida: number | null;
  id_movimento_entrada: number | null;
  id_movimento_perda: number | null;
  /** 182: onde o item ENTROU na loja que recebeu (escolhido no recebimento). */
  id_local_destino: number | null;
  local_destino_item: string | null;
  /** 182: em trânsito, onde o servidor sugere que ele entre (padrão do produto na loja). */
  id_local_sugerido?: number | null;
};

type LocalLoja = { id: number; nome: string; id_unidade: number; ativo?: boolean };

type Remessa = {
  id: number;
  status: string;
  /** 209: a data PARA envio da remessa programada. */
  data_envio: string | null;
  /** 209: os itens solicitados que ela leva. */
  solicitados: ItemSolicitado[];
  enviada_em: string;
  recebida_em: string | null;
  observacao: string | null;
  observacao_recebimento: string | null;
  id_unidade_origem: number;
  id_unidade_destino: number;
  loja_origem: string;
  loja_destino: string;
  local_origem: string;
  local_destino: string;
  enviada_por: string | null;
  recebida_por: string | null;
  /** A solicitação que esta remessa atendeu (178); nula na remessa avulsa. */
  id_solicitacao: number | null;
  itens: Item[];
};

type Motivo = { id: number; nome: string };

const quando = (iso: string) =>
  new Date(iso).toLocaleString("pt-BR", {
    day: "2-digit", month: "2-digit", year: "2-digit", hour: "2-digit", minute: "2-digit",
  });

export default function PaginaRemessa() {
  const { id } = useParams<{ id: string }>();
  const aviso = useAviso();
  // ⚠️ A loja vem da SESSÃO, não do localStorage cru: ele fica vazio até alguém
  // mexer no seletor, e a comparação contra zero escondia os DOIS botões —
  // quem abrisse a remessa não tinha o que fazer com ela.
  const { pode, eu, unidade: minhaLoja } = useSessao();

  const [r, setR] = useState<Remessa | null>(null);
  const [erro, setErro] = useState("");
  const [motivos, setMotivos] = useState<Motivo[]>([]);
  // O que quem confere digitou. Vazio quer dizer "chegou o que foi mandado" —
  // o caso comum não se digita, marca-se a exceção.
  const [conferido, setConferido] = useState<Record<number, string>>({});
  const [motivoPerda, setMotivoPerda] = useState("");
  const [observacao, setObservacao] = useState("");
  const [salvando, setSalvando] = useState(false);
  const [confirmar, setConfirmar] = useState<"receber" | "cancelar" | null>(null);
  // 🔑 182: onde cada item entra na loja que recebe — vem com a sugestão do servidor (o padrão do produto lá).
  const [localItem, setLocalItem] = useState<Record<number, string>>({});
  const [locaisDestino, setLocaisDestino] = useState<LocalLoja[]>([]);
  // 232: o item fora do cadastro cujo produto está sendo apontado.
  const [apontando, setApontando] = useState<Item | null>(null);

  const carregar = useCallback(async () => {
    try {
      const rem = await api.get<Remessa>(`/transferencias/${id}`);
      setR(rem);
      setLocalItem(Object.fromEntries(rem.itens.filter((i) => i.id_local_sugerido)
        .map((i) => [i.id, String(i.id_local_sugerido)])));
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Falha ao carregar");
    }
  }, [id]);

  useEffect(() => {
    void carregar();
    api.get<Motivo[]>("/estoque/motivos-perda").then(setMotivos).catch(() => {});
  }, [carregar]);

  // Os locais da loja que RECEBE — só quando é ela a loja atual (é quem escolhe onde entra).
  const destinoAtual = r && r.status === "EM_TRANSITO" && minhaLoja === r.id_unidade_destino;
  useEffect(() => {
    if (!destinoAtual || !r) return;
    api.get<LocalLoja[]>("/locais").then((l) => setLocaisDestino(
      l.filter((x) => x.id_unidade === r.id_unidade_destino && x.ativo !== false))).catch(() => {});
  }, [destinoAtual, r]);


  if (erro) return <Aviso tipo="erro">{erro}</Aviso>;
  if (!r) return <Carregando />;

  const aberta = r.status === "EM_TRANSITO";
  // ⚠️ Quem recebe é o DESTINO — o servidor barra o resto, e a tela não pode
  // oferecer um botão que vai levar 403.
  const podeReceber = aberta && pode("estoque.transferencia_receber")
    && minhaLoja === r.id_unidade_destino;
  // 🔑 Com a outra loja selecionada o botão sumia sem explicação (169). Só para quem pode
  // receber E enxerga o destino; a troca é a mesma do seletor do topo.
  const recebeNaOutraLoja = aberta && pode("estoque.transferencia_receber")
    && minhaLoja !== r.id_unidade_destino
    && !!eu?.unidades.some((u) => u.id === r.id_unidade_destino);
  const programada = r.status === "PROGRAMADA";
  // 232: qualquer um dos dois lados aponta o produto do item fora do cadastro, enquanto ninguém recebeu.
  const podeApontar = (aberta || programada)
    && (pode("estoque.transferencias") || pode("estoque.transferencia_receber"));
  const livreSemProduto = r.itens.filter((i) => i.fora_do_cadastro && !i.id_produto);
  const podeCancelar = (aberta || programada) && pode("estoque.transferencias")
    && minhaLoja === r.id_unidade_origem;

  const recebidaDe = (item: Item) => {
    const digitado = conferido[item.id];
    if (digitado === undefined || digitado === "") return item.qtd_enviada;
    return Number(digitado.replace(",", ".")) || 0;
  };
  const faltaDe = (item: Item) => item.qtd_enviada - recebidaDe(item);
  // 232: o item fora do cadastro não lança perda (nada saiu da origem por ele).
  const temFalta = r.itens.some((i) => !i.fora_do_cadastro && faltaDe(i) > 0);
  // ⚠️ **A baixa acontece AGORA, no recebimento** — e a origem pode ter vendido
  // ou consumido o item enquanto a mercadoria viajava. O razão aceita saldo
  // negativo (com custo provisório), mas quem confirma tem de ver antes: o
  // aviso é a prévia que toda ação irreversível da casa mostra.
  const negativarao = r.itens.filter((i) => !i.fora_do_cadastro && i.qtd_enviada > i.saldo_origem);

  async function receber() {
    if (!r) return;
    setSalvando(true);
    try {
      const resposta = await api.post<{ message: string }>(`/transferencias/${r.id}/receber`, {
        itens: r.itens.map((i) => ({
          id_item: i.id,
          qtd_recebida: recebidaDe(i),
          id_motivo_perda: motivoPerda ? Number(motivoPerda) : null,
          // 182: onde entra (a escolha, ou a sugestão que já veio marcada).
          id_local_destino: localItem[i.id] ? Number(localItem[i.id]) : null,
          // 232: fora do cadastro sem produto apontado entra só como registro.
          ...(i.fora_do_cadastro && !i.id_produto ? { sem_estoque: true } : {}),
        })),
        observacao: observacao || null,
      });
      aviso.sucesso(resposta.message);
      await carregar();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Falha ao receber");
    } finally {
      setSalvando(false);
      setConfirmar(null);
    }
  }

  async function cancelar() {
    if (!r) return;
    setSalvando(true);
    try {
      const resposta = await api.post<{ message: string }>(`/transferencias/${r.id}/cancelar`, {});
      aviso.sucesso(resposta.message);
      await carregar();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Falha ao cancelar");
    } finally {
      setSalvando(false);
      setConfirmar(null);
    }
  }

  return (
    <div className="flex flex-col gap-6">
      {/* 209: a remessa mora na tela de solicitações (aba Remessas). */}
      <Voltar href="/estoque/solicitacoes?aba=REMESSAS" className="nao-imprimir self-start">
        ← Solicitação entre lojas
      </Voltar>

      <header className="flex flex-wrap items-start justify-between gap-3 print:hidden">
        <div>
          <p className="rotulo">Estoque</p>
          <h1 className="mt-1 text-[26px] font-bold tracking-tight sm:text-[30px]">
            Remessa nº {r.id}
          </h1>
          <p className="mt-1 text-suave">
            {/* Com itens de vários locais, o cabeçalho diz a loja; cada linha diz o local. */}
            {r.loja_origem}{new Set(r.itens.map((i) => i.id_local_origem)).size > 1 ? "" : ` · ${r.local_origem}`}
            {" → "}{r.loja_destino} · {r.local_destino}
            {r.id_solicitacao && (
              <> · <Link href={`/estoque/solicitacoes/${r.id_solicitacao}`} className="link-acao">solicitação #{r.id_solicitacao}</Link></>
            )}
          </p>
        </div>
        <div className="flex items-center gap-3">
          <Etiqueta cor={aberta || programada ? "alerta" : r.status === "RECEBIDA" ? "erva" : "neutro"}>
            {programada ? `programada${r.data_envio ? ` para ${r.data_envio.slice(0, 10).split("-").reverse().join("/")}` : ""}`
              : aberta ? "em trânsito" : r.status === "RECEBIDA" ? "recebida" : "cancelada"}
          </Etiqueta>
          {/* 🔑 (03/12/2026, pedido do dono) A folha vai junto para a filial conferir e achar pelo número. */}
          {/* 🔑 (04/12/2026, pedido do dono) No padrão do sistema: o PDF com o timbre da casa, numa aba. */}
          <button type="button" className="btn btn-secundario" id="remessa-imprimir"
                  onClick={() => void imprimirRemessa(r.id).catch((e) =>
                    aviso.erro(e instanceof Error ? e.message : "Não foi possível abrir o PDF"))}>
            Imprimir
          </button>
        </div>
      </header>

      {programada && (
        <RemessaProgramada id={r.id} dataEnvio={r.data_envio} solicitados={r.solicitados ?? []} loja={r.loja_destino}
                           podeMexer={pode("estoque.transferencias") && minhaLoja === r.id_unidade_origem}
                           aoMudar={() => void carregar()} />
      )}

      {/* 🔑 (16/12/2026, melhoria #6) Enquanto ninguém recebeu, a loja que manda ainda acrescenta itens. */}
      {podeCancelar && (
        <IncluirItens id={r.id} idUnidadeOrigem={r.id_unidade_origem} lojaDestino={r.loja_destino}
                      emTransito={aberta} aoIncluir={() => void carregar()} />
      )}

      {aberta && (
        <div className="nao-imprimir"><Aviso tipo="info">
          Nada foi lançado no estoque ainda: a quantidade{" "}
          <strong>continua contando em {r.loja_origem}</strong>. Ela sai de lá e entra em{" "}
          {r.loja_destino} no instante em que esta remessa for recebida.
        </Aviso></div>
      )}

      <Cartao className="print:hidden">
        <dl className="grid gap-4 sm:grid-cols-3">
          <div>
            <dt className="rotulo">{programada ? "Envio programado" : "Enviada"}</dt>
            <dd>
              {programada ? (r.data_envio ? r.data_envio.slice(0, 10).split("-").reverse().join("/") : "sem data") : <>
                {quando(r.enviada_em)}
                {r.enviada_por && <span className="text-suave"> · {r.enviada_por}</span>}
              </>}
            </dd>
          </div>
          <div>
            <dt className="rotulo">Recebida</dt>
            <dd>
              {r.recebida_em ? (
                <>
                  {quando(r.recebida_em)}
                  {r.recebida_por && <span className="text-suave"> · {r.recebida_por}</span>}
                </>
              ) : (
                "—"
              )}
            </dd>
          </div>
          <div>
            <dt className="rotulo">Observação</dt>
            <dd>{r.observacao || "—"}</dd>
          </div>
        </dl>
      </Cartao>

      <Cartao>
        {!r.itens.length ? (
          <Vazio>Remessa sem itens.</Vazio>
        ) : (
          <div className="grid-rolante">
            <table className="tabela">
              <thead>
                <tr>
                  <th>Produto</th>
                  <th className="text-right" style={{ width: 120, minWidth: 120 }}>
                    Enviado
                  </th>
                  <th className="text-right" style={{ width: 130, minWidth: 130 }}>
                    {podeReceber ? "Chegou" : "Recebido"}
                  </th>
                  <th className="text-right print:hidden" style={{ width: 120, minWidth: 120 }}>
                    Diferença
                  </th>
                  {/* 182: onde entra (quem recebe escolhe) ou onde entrou. */}
                  <th className="print:hidden" style={{ minWidth: 170 }}>{aberta ? "Entra em" : "Entrou em"}</th>
                  {!aberta && <th className="print:hidden">Movimentos</th>}
                </tr>
              </thead>
              <tbody>
                {r.itens.map((item) => {
                  const falta = faltaDe(item);
                  return (
                    <tr key={item.id}>
                      <td>
                        {item.id_produto ? (
                          <Link href={`/produtos/${item.id_produto}`} className="link-registro">
                            {item.nome}
                          </Link>
                        ) : <span className="font-semibold">{item.nome}</span>}
                        {item.fora_do_cadastro ? (
                          // 232 (melhoria #8): foi pelo nome, sem baixa na origem.
                          <div className="text-[12px] text-suave" data-fora-do-cadastro={item.id}>
                            <Etiqueta cor="alerta">fora do cadastro</Etiqueta>
                            {item.id_produto && item.descricao_livre && <> · foi como “{item.descricao_livre}”</>}
                            {" · "}sem baixa em {r.loja_origem}
                            {podeApontar && (
                              <button type="button" className="link-acao ml-2 text-[12.5px]" data-acao="apontar"
                                      onClick={() => setApontando(item)}>
                                {item.id_produto ? "trocar o produto" : "apontar produto"}
                              </button>
                            )}
                            {!item.id_produto && aberta && (
                              <span className="block text-alerta">sem produto: entra só o registro, fora do estoque</span>
                            )}
                            {item.recebido_sem_estoque && <span className="block">recebido só como registro</span>}
                          </div>
                        ) : (
                          <div className="text-suave text-[12px]">
                            <span className="mono">{item.codigo}</span> · sai de {item.local_origem_item}
                          </div>
                        )}
                      </td>
                      <td className="mono text-right">
                        {qtd(item.qtd_enviada)} {item.um_estoque}
                      </td>
                      <td className="text-right">
                        {podeReceber ? (
                          <input
                            type="number"
                            step="any"
                            min="0"
                            className="campo campo-toque text-right"
                            aria-label={`Quantidade recebida de ${item.nome}`}
                            placeholder={qtd(item.qtd_enviada)}
                            value={conferido[item.id] ?? ""}
                            onChange={(e) =>
                              setConferido({ ...conferido, [item.id]: e.target.value })
                            }
                          />
                        ) : (
                          <span className="mono">
                            {item.qtd_recebida === null
                              ? "—"
                              : `${qtd(item.qtd_recebida)} ${item.um_estoque ?? ""}`}
                          </span>
                        )}
                      </td>
                      <td className="mono text-right print:hidden">
                        {aberta
                          ? falta > 0
                            ? `−${qtd(falta)}`
                            : falta < 0
                              ? `+${qtd(-falta)}`
                              : "—"
                          : item.id_movimento_perda
                            ? `−${qtd(item.qtd_enviada - (item.qtd_recebida ?? 0))}`
                            : "—"}
                      </td>
                      <td className="print:hidden">
                        {podeReceber && locaisDestino.length && !(item.fora_do_cadastro && !item.id_produto) ? (
                          <select className="campo" data-local-entrada={item.id_produto}
                                  aria-label={`Onde ${item.nome} entra`}
                                  value={localItem[item.id] ?? ""}
                                  onChange={(e) => setLocalItem({ ...localItem, [item.id]: e.target.value })}>
                            <option value="">— o padrão do produto —</option>
                            {locaisDestino.map((l) => <option key={l.id} value={l.id}>{l.nome}</option>)}
                          </select>
                        ) : (
                          <span className="text-[13px] text-suave">
                            {item.local_destino_item ?? (aberta ? "a filial escolhe ao receber" : "—")}
                          </span>
                        )}
                      </td>
                      {!aberta && (
                        <td className="text-[12.5px] text-suave print:hidden">
                          {item.id_movimento_saida ? `saída #${item.id_movimento_saida}` : ""}
                          {item.id_movimento_entrada
                            ? ` · entrada #${item.id_movimento_entrada}`
                            : ""}
                          {/* A perda ganha nome no razão: quem conferir depois
                              precisa achar o movimento, não deduzir que houve um. */}
                          {item.id_movimento_perda ? ` · perda #${item.id_movimento_perda}` : ""}
                        </td>
                      )}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Cartao>

      {recebeNaOutraLoja && (
        <Cartao className="print:hidden">
          <h2 className="text-[17px] font-semibold">Quem recebe é {r.loja_destino}</h2>
          <p className="mt-1 text-suave">
            Você está em outra loja. Troque para {r.loja_destino} se a mercadoria chegou lá.
          </p>
          <button type="button" className="btn btn-primario mt-4" id="remessa-trocar-loja"
                  onClick={() => { definirUnidade(r.id_unidade_destino); window.location.reload(); }}>
            Trocar para {r.loja_destino}
          </button>
        </Cartao>
      )}

      {podeReceber && (
        <Cartao className="print:hidden">
          <h2 className="text-[17px] font-semibold">Conferir e receber</h2>
          <p className="mt-1 max-w-[72ch] prosa text-suave">
            Deixe o campo em branco no que chegou completo. O que vier a menos é lançado como{" "}
            <strong>perda em {r.loja_origem}</strong> — a mercadoria saiu da prateleira de lá do
            mesmo jeito, e deixá-la no saldo faria a falta reaparecer na contagem seguinte sem nome.
          </p>
          {negativarao.length > 0 && (
            <div className="mt-4">
              <Aviso tipo="info">
                O saldo de {r.loja_origem} já não cobre o que foi despachado —{" "}
                {negativarao.map((i) => i.nome).join(", ")}. A baixa acontece agora, então a
                prateleira de lá fica <strong>negativa</strong>, com custo provisório até a
                próxima entrada. Costuma querer dizer que faltou lançar uma compra.
              </Aviso>
            </div>
          )}
          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            {temFalta && (
              <Campo rotulo="Motivo da perda">
                <select
                  className="campo"
                  value={motivoPerda}
                  onChange={(e) => setMotivoPerda(e.target.value)}
                >
                  <option value="">— sem motivo —</option>
                  {motivos.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.nome}
                    </option>
                  ))}
                </select>
              </Campo>
            )}
            <Campo rotulo="Observação do recebimento">
              <input
                className="campo"
                value={observacao}
                onChange={(e) => setObservacao(e.target.value)}
                placeholder="Caixa amassada, faltou um pote…"
              />
            </Campo>
          </div>
          <div className="mt-4 flex flex-wrap gap-2">
            <button
              type="button"
              className="btn btn-primario"
              aria-busy={salvando} disabled={salvando}
              onClick={() => setConfirmar("receber")}
            >
              Receber no estoque
            </button>
          </div>
        </Cartao>
      )}

      {podeCancelar && (
        <Cartao className="print:hidden">
          <h2 className="text-[17px] font-semibold">Cancelar a remessa</h2>
          <p className="mt-1 max-w-[72ch] prosa text-suave">
            A mercadoria volta a ser só de {r.loja_origem} — que é onde ela nunca deixou de contar.{" "}
            <strong>Nada é estornado</strong>, porque nada foi lançado.
          </p>
          <button
            type="button"
            className="btn mt-4"
            aria-busy={salvando} disabled={salvando}
            onClick={() => setConfirmar("cancelar")}
          >
            Cancelar remessa
          </button>
        </Cartao>
      )}

      <ExcluirDoProgramador id="remessa-excluir" titulo="Excluir a remessa" depois="/estoque/solicitacoes?aba=REMESSAS"
                            aoExcluir={() => excluirRemessa(r.id)}>
        <p>
          {r.status === "RECEBIDA"
            ? <>O que ela lançou é estornado: os produtos saem de {r.loja_destino} e voltam a {r.loja_origem}. </>
            : <>Ela ainda não lançou nada no estoque. </>}
          Depois, a remessa nº {r.id} é apagada; os pedidos que ela levava voltam para Solicitados.
        </p>
      </ExcluirDoProgramador>

      {confirmar === "receber" && (
        <Confirmacao
          titulo="Receber esta remessa?"
          rotuloConfirmar="Receber"
          ocupado={salvando}
          aoConfirmar={receber}
          aoCancelar={() => setConfirmar(null)}
        >
          {/* ⚠️ O diálogo diz o que a AÇÃO faz, não "tem certeza": é o momento
              em que dois razões se mexem, e depois só se conserta por estorno. */}
          Sai do estoque de {r.loja_origem} e entra em {r.loja_destino}, pelo mesmo custo.
          {temFalta && ` O que não chegou é lançado como perda em ${r.loja_origem}.`}
          {r.itens.some((i) => i.fora_do_cadastro && i.id_produto)
            && " O que foi fora do cadastro e tem produto apontado só entra (não sai de lá)."}
          {!!livreSemProduto.length && (
            <span className="mt-2 block text-alerta">
              Sem produto apontado, fica só o registro, fora do estoque: {livreSemProduto.map((i) => i.nome).join(", ")}.
            </span>
          )}
        </Confirmacao>
      )}
      {apontando && (
        <VincularCadastro descricao={apontando.descricao_livre ?? apontando.nome} filtro="controla_estoque=true"
                          aoFechar={() => setApontando(null)}
                          aoVincular={async (idProduto) => {
                            const x = await apontarProdutoNaRemessa(r.id, apontando.id, idProduto);
                            aviso.sucesso(x.message);
                            setApontando(null);
                            await carregar();
                          }} />
      )}
      {confirmar === "cancelar" && (
        <Confirmacao
          titulo="Cancelar esta remessa?"
          rotuloConfirmar="Cancelar remessa"
          perigo
          ocupado={salvando}
          aoConfirmar={cancelar}
          aoCancelar={() => setConfirmar(null)}
        >
          A mercadoria continua em {r.loja_origem}. Nada é lançado nem estornado.
        </Confirmacao>
      )}

      {!aberta && r.status === "RECEBIDA" && (
        <p className="text-[13.5px] text-suave">
          Recebida. Para desfazer, o caminho agora é estornar os movimentos no{" "}
          <Link href="/estoque">razão</Link> — o estoque já se mexeu nas duas lojas.
        </p>
      )}
    </div>
  );
}
