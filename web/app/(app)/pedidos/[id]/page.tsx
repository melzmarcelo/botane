"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import { Aviso, Carregando, Cartao, Etiqueta } from "@/components/ui";
import Voltar from "@/components/voltar";
import {
  COR, FASE, ORIGEM, ROTULO, abrirComprovante, type Titulo, confirmar, entregar, fone, imprimir, obter, quando, reais, type PedidoCompleto,
  usarCredito, voltou,
} from "@/lib/pedidos";
import { gerarOs, imprimirOs } from "@/lib/ordens-servico";
import { useSessao } from "@/lib/sessao";

import { JanelaDeCupom, JanelaDeData, JanelaDeEntrega, JanelaDeLiberar, JanelaDeMotivo, JanelaDePagamento, JanelaDeRecebimento, JanelaDeSaida } from "./janelas";
import TrocarProdutos from "./troca";

/**
 * O pedido inteiro, com as ações que cabem na situação dele.
 *
 * 🔑 **Decisões do dono (28/09/2026):** a casa SEMPRE confirma e pode trocar produtos antes;
 * o pedido não vira venda — a casa lança no PDV e marca aqui "lançado", com o cupom.
 */
export default function DetalheDoPedido() {
  const { id } = useParams<{ id: string }>();
  const aviso = useAviso();
  const { pode } = useSessao();
  const podeOperar = pode("pedidos.operar");
  const podeLiberar = pode("pedidos.liberar");
  const podeOs = pode("pedidos.producao") || podeOperar;
  const [recebendo, setRecebendo] = useState<Titulo | null>(null);
  const [p, setP] = useState<PedidoCompleto | null>(null);
  const [erro, setErro] = useState("");
  const [janela, setJanela] = useState<"" | "troca" | "recusar" | "cancelar" | "cupom" | "pago" | "entregar" | "liberar" | "saiu" | "data">("");
  const [ocupado, setOcupado] = useState(false);

  const carregar = useCallback(() => {
    obter(Number(id)).then((x) => { setP(x); setErro(""); })
      .catch((e) => setErro(e instanceof Error ? e.message : "Pedido não encontrado"));
  }, [id]);
  useEffect(() => carregar(), [carregar]);

  async function agir(fazer: () => Promise<PedidoCompleto & { message: string }>) {
    setOcupado(true);
    try {
      const r = await fazer();
      setP(r);
      setJanela("");
      aviso.sucesso(r.message);
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível");
    } finally {
      setOcupado(false);
    }
  }

  if (erro) return <div className="flex flex-col gap-4"><Voltar href="/pedidos">Pedidos</Voltar><Aviso tipo="erro">{erro}</Aviso></div>;
  if (!p) return <Carregando />;
  const aberto = p.situacao === "CONFIRMADO" || p.situacao === "ENTREGUE";
  // 🔑 217: o pedido com títulos paga por eles; o antigo (sem títulos) segue com o botão "Pago".
  const titulos = p.titulos ?? [];
  const comTitulos = titulos.length > 0;
  const falta = p.trava_entrega ?? 0;

  return (
    <div className="flex flex-col gap-5">
      <Voltar href="/pedidos">Pedidos</Voltar>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="rotulo">{ORIGEM[p.origem ?? "SITE"]}{p.catalogo ? ` · ${p.catalogo}` : ""}
            {/* 215: o orçamento de onde veio. */}
            {p.id_orcamento && <> · <Link className="link-acao" href={`/pedidos/orcamentos/${p.id_orcamento}`}>
              ver o orçamento{p.orcamento_versao ? ` (v${p.orcamento_versao})` : ""}</Link></>}</p>
          <h1 className="titulo mt-1">Pedido {p.numero}</h1>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            {p.fase && FASE[p.fase]
              ? <Etiqueta cor={FASE[p.fase]!.cor}>{FASE[p.fase]!.r}</Etiqueta>
              : <Etiqueta cor={COR[p.situacao]}>{ROTULO[p.situacao]}</Etiqueta>}
            {p.liberado_em && <Etiqueta cor="alerta">liberado sem pagamento</Etiqueta>}
            {p.alterado && <Etiqueta cor="alerta">produtos trocados</Etiqueta>}
            {aberto && <Etiqueta cor={p.lancado_pdv_em ? "erva" : "alerta"}>
              {p.lancado_pdv_em ? "lançado no PDV" : "falta lançar no PDV"}</Etiqueta>}
            {p.pago_em && <Etiqueta cor="erva">pago · {p.pago_como?.toLowerCase()}</Etiqueta>}
          </div>
        </div>
        {/* 🔑 Etapa 2 do celular: `acoes-tela` — fileira que rola e o primeiro primário (Confirmar, Lançado no PDV,
            Entregue) desce para o pé da tela. */}
        <div className="acoes-tela flex flex-wrap gap-2">
          <button className="btn btn-secundario" onClick={() => void imprimir(p.id).catch(
            (e) => aviso.erro(e instanceof Error ? e.message : "Falha ao imprimir"))}>PDF</button>
          {/* 🔑 219: repetir o pedido (o recorrente da empresa) — abre o Novo pedido preenchido. */}
          {pode("pedidos.orcamentos") && p.modo !== "MESA" && (
            <Link className="btn btn-secundario" id="pedido-repetir" href={`/pedidos/novo?repetir=${p.id}`}>Repetir pedido</Link>
          )}
          {podeOperar && p.situacao === "CONFIRMADO" && p.modo === "ENTREGA" && p.fase !== "AGUARDANDO_PAGAMENTO" && (
            p.saiu_em
              ? <button className="btn btn-secundario" id="pedido-voltou" disabled={ocupado}
                        onClick={() => void agir(() => voltou(p.id))}>Desfazer saída</button>
              : <button className="btn btn-secundario" id="pedido-saiu" onClick={() => setJanela("saiu")}>Saiu para entrega</button>
          )}
          {podeOperar && p.situacao === "NOVO" && (
            <>
              <button className="btn btn-secundario" onClick={() => setJanela("recusar")}>Recusar</button>
              <button className="btn btn-secundario" onClick={() => setJanela("troca")}>Trocar produtos</button>
              <button className="btn btn-primario" disabled={ocupado}
                      onClick={() => void agir(() => confirmar(p.id))}>Confirmar</button>
            </>
          )}
          {podeOperar && aberto && (
            <>
              {p.situacao === "CONFIRMADO" && (
                <button className="btn btn-secundario" onClick={() => setJanela("cancelar")}>Cancelar</button>
              )}
              <button className={`btn ${p.lancado_pdv_em ? "btn-secundario" : "btn-primario"}`}
                      onClick={() => setJanela("cupom")}>
                {p.lancado_pdv_em ? "Cupom do PDV" : "Lançado no PDV"}
              </button>
              {!p.pago_em && !comTitulos && <button className="btn btn-secundario" onClick={() => setJanela("pago")}>Pago</button>}
              {p.situacao === "CONFIRMADO" && (
                <button className="btn btn-primario" disabled={ocupado} id="pedido-entregar"
                        onClick={() => (falta > 0 ? setJanela("entregar") : void agir(() => entregar(p.id)))}>Entregue</button>
              )}
            </>
          )}
        </div>
      </div>

      {p.motivo && <Aviso tipo="info">Motivo: {p.motivo}</Aviso>}
      {p.saiu_em && p.situacao === "CONFIRMADO" && (
        <Aviso tipo="ok"><span id="pedido-saida">Saiu para entrega em {quando(p.saiu_em)}{p.entregador ? ` com ${p.entregador}` : ""}
          {p.saiu_por_nome ? ` (marcado por ${p.saiu_por_nome})` : ""}.</span></Aviso>
      )}
      {(p.capacidade ?? []).length > 0 && (
        <Aviso tipo="erro"><span id="pedido-capacidade">Passa da capacidade do dia:{" "}
          {(p.capacidade ?? []).map((x) => `${x.nome} — ${x.total.toLocaleString("pt-BR")} para ${x.capacidade.toLocaleString("pt-BR")} por dia em ${x.dia.split("-").reverse().join("/")} (${x.pedidos} pedido(s))`).join("; ")}.
          {" "}Combine com a produção ou mude o dia.</span></Aviso>
      )}
      {p.forma_pagamento === "PIX" && p.situacao === "NOVO" && (
        <Aviso tipo={p.comprovante_url ? "ok" : "info"}>
          {p.comprovante_url
            ? <>Pix pelo app: o cliente anexou o comprovante. Confira no extrato (referência <b className="mono">PEDIDO{p.id}</b>) e confirme — o pedido fica pago.</>
            : <>Pix pelo app: o cliente ainda não anexou o comprovante. Confirmar agora não marca o pedido como pago.</>}
        </Aviso>
      )}

      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_320px]">
        <Cartao titulo="Itens">
          <div className="grid-rolante grid-cartoes">
            <table className="tabela tabela-cartoes">
              <thead><tr><th>Produto</th><th className="text-right">Qtd</th><th className="text-right">Preço</th><th className="text-right">Total</th></tr></thead>
              <tbody>
                {p.itens.map((i) => (
                  <tr key={i.id}>
                    <td data-titulo>{i.nome}
                      {/* Os adicionais (mesa desde a 115, site desde a 142), já somados no preço; "2×" quando repete. */}
                      {i.adicionais?.some((a) => !a.interno) ? <span className="block text-[12.5px] text-suave">{i.adicionais.filter((a) => !a.interno).map((a) => ((a.quantidade ?? 1) > 1 ? `${a.quantidade}× ${a.nome}` : a.nome)).join(" · ")}</span> : null}
                      {/* 🔑 188: o que vai junto e o cliente não vê (a palha, o papel, o laço) — para montar e lançar no PDV. */}
                      {i.adicionais?.some((a) => a.interno) ? <span className="block text-[12.5px] italic text-suave" data-vai-junto>vai junto: {i.adicionais.filter((a) => a.interno).map((a) => a.nome).join(" · ")}</span> : null}
                      {i.observacao && <span className="block text-[12.5px] text-suave">obs.: {i.observacao}</span>}</td>
                    <td className="num" data-rotulo="Quantidade">{i.quantidade.toLocaleString("pt-BR")}</td>
                    <td className="num" data-rotulo="Preço">{reais(i.preco_unitario)}</td>
                    <td className="num" data-destaque>{reais(i.total)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <dl className="mt-3 grid grid-cols-[1fr_auto] gap-x-4 gap-y-1 text-[14px]">
            <dt className="text-suave">Subtotal</dt><dd className="num">{reais(p.subtotal)}</dd>
            {p.taxa_entrega > 0 && <><dt className="text-suave">Entrega</dt><dd className="num">{reais(p.taxa_entrega)}</dd></>}
            {(p.taxa_montagem ?? 0) > 0 && <><dt className="text-suave">Montagem do espaço</dt><dd className="num">{reais(p.taxa_montagem ?? 0)}</dd></>}
            {(p.desconto_quantidade ?? 0) > 0 && <><dt className="text-suave">Desconto por quantidade</dt><dd className="num">− {reais(p.desconto_quantidade ?? 0)}</dd></>}
            {(p.desconto ?? 0) > 0 && <><dt className="text-suave">Desconto</dt><dd className="num">− {reais(p.desconto ?? 0)}</dd></>}
            <dt className="font-semibold">Total</dt><dd className="num font-semibold">{reais(p.total)}</dd>
          </dl>
        </Cartao>

        <Cartao titulo="Cliente e entrega">
          <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1.5 text-[14px]">
            <dt className="text-suave">Cliente</dt><dd>{p.nome}</dd>
            {p.telefone && <><dt className="text-suave">Telefone</dt>
            <dd className="mono flex flex-wrap gap-2"><a className="link-acao" href={`https://wa.me/55${p.telefone}`} target="_blank" rel="noreferrer">{fone(p.telefone)}</a>
              {/* Etapa 2 do celular: ligar direto, no balcão. */}
              <a className="link-acao" href={`tel:${p.telefone}`}>ligar</a></dd></>}
            <dt className="text-suave">Como</dt><dd>{p.modo_rotulo}</dd>
            <dt className="text-suave">Para</dt><dd className="mono">{quando(p.para_quando)}
              {/* 15/12/2026 (dono): a data pode ser trocada enquanto o pedido está aberto. */}
              {podeOperar && (p.situacao === "NOVO" || p.situacao === "CONFIRMADO") && (
                <button type="button" className="link-acao ml-2 font-sans text-[13px]" id="pedido-trocar-data"
                        onClick={() => setJanela("data")}>trocar</button>
              )}</dd>
            {p.endereco && <><dt className="text-suave">Endereço</dt><dd>{p.endereco}</dd></>}
            <dt className="text-suave">Pagamento</dt><dd>{p.pagamento_rotulo}
              {/* 215: a condição combinada pela casa. */}
              {p.condicao_pagamento === "SINAL" && p.sinal_valor ? (
                <span className="block text-[12.5px] text-suave">sinal {reais(p.sinal_valor)} · restante {reais(p.total - p.sinal_valor)}</span>) : null}
              {p.condicao_pagamento === "FATURADO" && p.faturado_vencimento ? (
                <span className="block text-[12.5px] text-suave">vence {p.faturado_vencimento.split("-").reverse().join("/")}</span>) : null}
              {p.meio_pagamento ? <span className="block text-[12.5px] text-suave">
                {p.meio_pagamento === "OUTRO" && p.meio_pagamento_descricao ? p.meio_pagamento_descricao : p.meio_pagamento.toLowerCase()}</span> : null}
              {/* 🔑 188: o Pix pelo app — a casa confere o comprovante e confirma (o pedido fica pago). */}
              {p.forma_pagamento === "PIX" && (
                <span className="block text-[12.5px]" id="pedido-comprovante">
                  {p.comprovante_url ? (
                    <button type="button" className="link-acao" onClick={() => void abrirComprovante(p.id).catch(
                      (e) => aviso.erro(e instanceof Error ? e.message : "Falha ao abrir"))}>ver o comprovante</button>
                  ) : <span className="text-alerta">aguardando o comprovante do cliente</span>}
                </span>
              )}</dd>
            {p.observacao && <><dt className="text-suave">Observação</dt><dd>{p.observacao}</dd></>}
            {p.cupom_pdv && <><dt className="text-suave">Cupom</dt>
              <dd className="mono">{p.cupom_pdv}{p.id_venda
                ? <> · <Link className="link-acao" href={`/vendas/${p.id_venda}`}>venda importada ✓</Link></>
                : <span className="text-suave"> · a venda ainda não chegou do PDV</span>}</dd></>}
          </dl>
        </Cartao>
      </div>

      {p.situacao === "NOVO" && (p.credito_cliente ?? 0) > 0 && (
        <Aviso tipo="info"><span id="pedido-credito-novo">Este cliente tem <b className="num">{reais(p.credito_cliente ?? 0)}</b> de
          crédito (de pedido cancelado): ele é abatido sozinho ao confirmar.</span></Aviso>
      )}
      {comTitulos && (
        <Cartao titulo="Pagamento"
                acao={podeLiberar && p.situacao === "CONFIRMADO" && !p.liberado_em && (p.a_receber ?? 0) > 0 ? (
                  <button className="btn btn-secundario btn-pequeno" id="pedido-liberar"
                          onClick={() => setJanela("liberar")}>Liberar sem pagamento</button>) : undefined}>
          {p.liberado_em && (
            <Aviso tipo="info">Liberado sem pagamento por {p.liberado_por_nome ?? "—"} em {quando(p.liberado_em)}
              {p.liberado_motivo ? <> — “{p.liberado_motivo}”</> : null}. O que falta segue no contas a receber.</Aviso>
          )}
          <div className="grid-rolante grid-cartoes">
            <table className="tabela tabela-cartoes">
              <thead><tr><th>Parte</th><th>Vence</th><th className="text-right">Valor</th><th>Situação</th><th /></tr></thead>
              <tbody>
                {titulos.map((t) => (
                  <tr key={t.id} data-titulo={t.parcela} className={t.situacao === "CANCELADO" ? "opacity-60" : ""}>
                    <td data-titulo>{t.parcela_rotulo}
                      {t.pagar_antes && <span className="block text-[12px] text-suave">antes da produção</span>}
                      {!t.trava_entrega && t.situacao === "ABERTO" && <span className="block text-[12px] text-suave">não trava a entrega</span>}</td>
                    <td className="mono" data-rotulo="Vence">{t.vencimento.split("-").reverse().join("/")}</td>
                    <td className="num" data-destaque>{reais(t.valor)}</td>
                    <td data-rotulo="Situação">
                      {t.situacao === "RECEBIDO" ? (
                        <span className="text-[13px]"><Etiqueta cor="erva">recebido</Etiqueta>
                          <span className="block text-[12px] text-suave">{t.forma_rotulo} · {t.recebido_em?.split("-").reverse().join("/")}
                            {t.recebido_por_nome ? ` · ${t.recebido_por_nome}` : ""}</span></span>
                      ) : t.situacao === "CANCELADO" ? <Etiqueta cor="neutro">cancelado</Etiqueta>
                        : <Etiqueta cor={t.vencido ? "alerta" : "neutro"}>{t.vencido ? "vencido" : "a receber"}</Etiqueta>}
                    </td>
                    <td className="text-right" data-largo>
                      {podeOperar && t.situacao === "ABERTO" && p.situacao !== "CANCELADO" && p.situacao !== "RECUSADO" && (
                        <button className="btn btn-secundario btn-pequeno" data-acao="receber"
                                onClick={() => setRecebendo(t)}>Receber</button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="mt-2 text-[13.5px]">Recebido <b className="num">{reais(p.recebido ?? 0)}</b> · a receber <b className="num">{reais(p.a_receber ?? 0)}</b>
            {(p.credito_usado ?? 0) > 0 && <span id="pedido-credito-usado"> · <b className="num">{reais(p.credito_usado ?? 0)}</b> abatidos do crédito do cliente</span>}
            {(p.credito_gerado ?? 0) > 0 && <span className="text-alerta" id="pedido-credito-gerado"> · cancelado: <b className="num">{reais(p.credito_gerado ?? 0)}</b> recebidos viraram crédito do cliente para o próximo pedido (<Link className="link-acao" href="/pedidos/creditos">Créditos de clientes</Link>)</span>}
            {(p.recebido_fica ?? 0) > 0 && !(p.credito_gerado ?? 0) && <span className="text-alerta"> · o pedido foi cancelado com {reais(p.recebido_fica ?? 0)} recebido, e sem telefone não virou crédito: resolva com o cliente</span>}</p>
          {(p.credito_cliente ?? 0) > 0 && !(p.credito_usado ?? 0) && p.situacao === "CONFIRMADO" && (
            <div className="mt-3 flex flex-wrap items-center gap-3 text-[13.5px]" id="pedido-credito-disponivel">
              <span>Este cliente tem <b className="num">{reais(p.credito_cliente ?? 0)}</b> de crédito (de pedido cancelado).</span>
              {podeOperar && p.situacao === "CONFIRMADO" && (p.a_receber ?? 0) > 0 && (
                <button className="btn btn-secundario btn-pequeno" id="pedido-usar-credito" disabled={ocupado}
                        onClick={() => void agir(() => usarCredito(p.id))}>Abater o crédito neste pedido</button>
              )}
            </div>
          )}
        </Cartao>
      )}

      {/* 🔑 218: a OS do pedido — nasce com o pagamento (ou na confirmação, quando nada se paga antes). */}
      {p.situacao === "CONFIRMADO" || p.os ? (
        <Cartao titulo="Ordem de serviço"
                acao={p.os && p.os.situacao !== "CANCELADA" ? (
                  <button className="btn btn-secundario btn-pequeno" id="pedido-imprimir-os"
                          onClick={() => void imprimirOs(p.os!.id).catch(
                            (e) => aviso.erro(e instanceof Error ? e.message : "Falha ao imprimir"))}>Imprimir a OS</button>
                ) : undefined}>
          {p.os ? (
            <p className="text-[14px]" id="pedido-os">
              <Link className="link-acao font-semibold" href={`/pedidos/producao/${p.os.id}`}>OS {p.numero}</Link>
              {" · "}<Etiqueta cor={p.os.situacao === "PRONTA" ? "erva" : p.os.situacao === "ABERTA" ? "alerta" : "neutro"}>
                {p.os.situacao_rotulo.toLowerCase()}</Etiqueta>
              {" · "}produzir em {p.os.produzir_em.split("-").reverse().join("/")}
              {" · "}{p.os.feitas} de {p.os.linhas} marcada(s)
            </p>
          ) : p.fase === "AGUARDANDO_PAGAMENTO" ? (
            <p className="text-[14px] text-suave">A OS nasce quando o que se paga antes for recebido
              {podeLiberar ? " (ou quando o gerente liberar)" : ""}.</p>
          ) : (
            <div className="flex flex-wrap items-center gap-3 text-[14px]">
              <span className="text-suave">Este pedido ainda não tem OS (é de antes das ordens de serviço).</span>
              {podeOs && <button className="btn btn-primario btn-pequeno" id="pedido-gerar-os" disabled={ocupado}
                                 onClick={() => void gerarOs(p.id).then((o) => { aviso.sucesso(o.message); carregar(); })
                                   .catch((e) => aviso.erro(e instanceof Error ? e.message : "Não foi possível"))}>Gerar OS</button>}
            </div>
          )}
        </Cartao>
      ) : null}

      <Cartao titulo="Histórico">
        <ul className="flex flex-col gap-1.5 text-[13.5px]">
          {p.historico.map((h, k) => (
            <li key={k}>
              <span className="mono text-suave">{quando(h.criado_em)}</span> · {h.acao.toLowerCase().replace("_", " ")}
              {" "}· {h.quem ?? "cliente (site)"}
              {h.detalhe && "pedido_pelo_cliente" in h.detalhe && (
                <span className="block pl-4 text-[12.5px] text-suave">
                  o cliente pediu: {(h.detalhe.pedido_pelo_cliente as { nome: string; quantidade: number }[])
                    .map((i) => `${i.quantidade}× ${i.nome}`).join(", ")}
                </span>
              )}
              {h.detalhe && typeof h.detalhe.motivo === "string" && <span className="text-suave"> — {h.detalhe.motivo}</span>}
              {h.detalhe && typeof h.detalhe.cupom === "string" && <span className="text-suave"> — cupom {h.detalhe.cupom}</span>}
              {h.acao === "DATA" && h.detalhe && (
                <span className="text-suave"> — de {String(h.detalhe.de ?? "—")} para {String(h.detalhe.para ?? "—")}</span>
              )}
            </li>
          ))}
        </ul>
      </Cartao>

      {janela === "troca" && (
        <TrocarProdutos pedido={p} aoFechar={() => setJanela("")}
                        aoConfirmar={(itens) => agir(() => confirmar(p.id, itens))} />
      )}
      {(janela === "recusar" || janela === "cancelar") && (
        <JanelaDeMotivo pedido={p} tipo={janela} aoFechar={() => setJanela("")}
                        aoFeito={(r) => { setP(r); setJanela(""); }} />
      )}
      {janela === "cupom" && <JanelaDeCupom pedido={p} aoFechar={() => setJanela("")} aoFeito={(r) => { setP(r); setJanela(""); }} />}
      {recebendo && <JanelaDeRecebimento pedido={p} titulo={recebendo} aoFechar={() => setRecebendo(null)}
                                         aoFeito={(r) => { setP(r); setRecebendo(null); }} />}
      {janela === "entregar" && <JanelaDeEntrega pedido={p} falta={falta} aoFechar={() => setJanela("")}
                                                 aoFeito={(r) => { setP(r); setJanela(""); }} />}
      {janela === "liberar" && <JanelaDeLiberar pedido={p} aoFechar={() => setJanela("")}
                                                aoFeito={(r) => { setP(r); setJanela(""); }} />}
      {janela === "saiu" && <JanelaDeSaida pedido={p} aoFechar={() => setJanela("")}
                                           aoFeito={(r) => { setP(r); setJanela(""); }} />}
      {janela === "data" && <JanelaDeData pedido={p} aoFechar={() => setJanela("")} aoFeito={(r) => { setP(r); setJanela(""); }} />}
      {janela === "pago" && <JanelaDePagamento pedido={p} aoFechar={() => setJanela("")} aoFeito={(r) => { setP(r); setJanela(""); }} />}
    </div>
  );
}
