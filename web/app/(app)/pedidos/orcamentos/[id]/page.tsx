"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import { Aviso, Carregando, Cartao, Etiqueta, Modal } from "@/components/ui";
import Voltar from "@/components/voltar";
import {
  COR_ORC, MEIOS, aprovar, marcarEnviado, obter, pdf, reabrir, recusar, type Orcamento, type Versao,
} from "@/lib/orcamentos";
import { fone, quando, reais } from "@/lib/pedidos";

import { diaEHora } from "../../_casa/cliente";
import FormularioDeOrcamento from "../../_casa/form-orcamento";

/**
 * O orçamento: a versão atual, as anteriores, e o próximo passo (215).
 *
 * 🔑 Decisão 9 do dono: o cliente aprova pela conversa e o USUÁRIO aponta aqui. A versão atual vira o pedido, que
 * entra no fluxo como qualquer outro.
 */
const MOTIVOS = ["Preço", "Data indisponível", "Cliente desistiu", "Fechou com outro", "Sem resposta"];
const data = (iso: string | null) => (iso ? iso.slice(0, 10).split("-").reverse().join("/") : "");

export default function DetalheDoOrcamento() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const aviso = useAviso();
  const [o, setO] = useState<Orcamento | null>(null);
  const [erro, setErro] = useState("");
  const [editando, setEditando] = useState(false);
  const [janela, setJanela] = useState<"" | "aprovar" | "recusar">("");
  const [texto, setTexto] = useState("");
  // 🔑 217: na aprovação, o sinal (ou o tudo-no-pedido) já pode ter sido pago.
  const [recebido, setRecebido] = useState(false);
  const [formaRecebida, setFormaRecebida] = useState("");
  // 🔑 (15/12/2026, dono) A data de entrega na aprovação: vem a do orçamento, pode trocar, nunca vazia.
  const [dataEntrega, setDataEntrega] = useState({ dia: "", hora: "" });
  const [ocupado, setOcupado] = useState(false);

  const carregar = useCallback(() => {
    obter(Number(id)).then((x) => { setO(x); setErro(""); })
      .catch((e) => setErro(e instanceof Error ? e.message : "Orçamento não encontrado"));
  }, [id]);
  useEffect(() => carregar(), [carregar]);

  async function agir(fazer: () => Promise<Orcamento>, ok: string | ((r: Orcamento) => string)) {
    setOcupado(true);
    try {
      const r = await fazer();
      setO(r); setJanela(""); setTexto("");
      aviso.sucesso(typeof ok === "string" ? ok : ok(r));
      return r;
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível");
    } finally {
      setOcupado(false);
    }
  }

  if (erro) return <div className="flex flex-col gap-4"><Voltar href="/pedidos/orcamentos">Orçamentos</Voltar><Aviso tipo="erro">{erro}</Aviso></div>;
  if (!o) return <Carregando />;
  if (editando) {
    return (
      <div className="flex flex-col gap-5">
        <Voltar href="/pedidos/orcamentos">Orçamentos</Voltar>
        <h1 className="titulo">Orçamento {o.numero} · {o.edicao_cria_versao ? `nova versão (v${o.versao_atual + 1})` : `editar v${o.versao_atual}`}</h1>
        <FormularioDeOrcamento orcamento={o} aoCancelar={() => setEditando(false)}
                               aoSalvar={(r) => { setO(r); setEditando(false); }} />
      </div>
    );
  }
  const a = o.atual;
  const pagaAntes = a.condicao_pagamento === "TUDO_NO_PEDIDO" || a.condicao_pagamento === "SINAL";
  const enviada = !!a.enviada_em;
  const aberto = o.pode_editar;
  const gerarPdf = (v?: number) => void pdf(o.id, v).catch((e) => aviso.erro(e instanceof Error ? e.message : "Falha no PDF"));
  const proximo = o.situacao === "APROVADO" ? `Aprovado e convertido no pedido ${o.pedido?.numero}.`
    : o.situacao === "RECUSADO" ? "Recusado. Se o cliente voltar, reabra e ajuste."
    : o.situacao === "VENCIDO" ? "A validade passou. Para seguir, edite (vira uma versão nova com validade nova)."
    : !enviada ? `Gere o PDF da v${a.versao}, mande ao cliente e marque como enviado.`
    : "Enviado. Quando o cliente responder: aprovar, ajustar (versão nova) ou recusar.";

  return (
    <div className="flex flex-col gap-5">
      <Voltar href="/pedidos/orcamentos">Orçamentos</Voltar>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="rotulo">Orçamento · {o.canal_rotulo}{o.ocasiao ? ` · ${o.ocasiao}` : ""}</p>
          <h1 className="titulo mt-1">Orçamento {o.numero} · {o.nome}</h1>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <Etiqueta cor={COR_ORC[o.situacao]}>{o.situacao_rotulo.toLowerCase()}</Etiqueta>
            <Etiqueta>versão {o.versao_atual}{enviada ? " · enviada" : " · não enviada"}</Etiqueta>
          </div>
        </div>
        <div className="flex flex-wrap gap-2" id="orc-acoes">
          <button className="btn btn-secundario" id="orc-pdf" onClick={() => gerarPdf()}>PDF</button>
          {aberto && <button className="btn btn-secundario" id="orc-editar" onClick={() => setEditando(true)}>
            {o.edicao_cria_versao ? "Ajustar (nova versão)" : "Editar"}</button>}
          {aberto && !enviada && <button className="btn btn-secundario" id="orc-enviado" disabled={ocupado}
            onClick={() => void agir(() => marcarEnviado(o.id), `Versão ${a.versao} marcada como enviada.`)}>Marcar enviado</button>}
          {aberto && <button className="btn btn-secundario" id="orc-recusar" onClick={() => setJanela("recusar")}>Recusado</button>}
          {aberto && <button className="btn btn-primario" id="orc-aprovar"
                             onClick={() => { setDataEntrega(diaEHora(o.para_quando)); setJanela("aprovar"); }}>Aprovado → pedido</button>}
          {o.situacao === "RECUSADO" && <button className="btn btn-secundario" disabled={ocupado}
            onClick={() => void agir(() => reabrir(o.id), "Orçamento reaberto.")}>Reabrir</button>}
          {o.pedido && <Link className="btn btn-primario" href={`/pedidos/${o.pedido.id}`}>Abrir o pedido {o.pedido.numero}</Link>}
        </div>
      </div>

      <Aviso tipo={o.situacao === "VENCIDO" ? "erro" : "info"}><span id="orc-proximo">{proximo}</span></Aviso>
      {o.motivo && <Aviso tipo="info">Motivo da recusa: {o.motivo}</Aviso>}

      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_320px]">
        <Cartao titulo={`Versão atual · v${a.versao}`}>
          <TabelaDaVersao v={a} />
        </Cartao>
        <Cartao titulo="Cliente e entrega">
          <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1.5 text-[14px]">
            <dt className="text-suave">Cliente</dt><dd>{o.nome}</dd>
            {o.telefone && <><dt className="text-suave">Telefone</dt>
              <dd className="mono"><a className="link-acao" href={`https://wa.me/55${o.telefone}`} target="_blank" rel="noreferrer">{fone(o.telefone)}</a></dd></>}
            <dt className="text-suave">Como</dt><dd>{o.modo === "ENTREGA" ? "Entrega" : "Retirada"}</dd>
            <dt className="text-suave">Para</dt><dd className="mono">{o.para_quando ? quando(o.para_quando) : "a combinar"}</dd>
            {o.endereco && <><dt className="text-suave">Endereço</dt><dd>{o.endereco}</dd></>}
            <dt className="text-suave">Pagamento</dt><dd>{a.condicao_rotulo}
              {a.sinal_valor ? <span className="block text-[12.5px] text-suave">sinal {reais(a.sinal_valor)}</span> : null}
              {a.faturado_vencimento ? <span className="block text-[12.5px] text-suave">vence {data(a.faturado_vencimento)}</span> : null}</dd>
            {a.validade && <><dt className="text-suave">Validade</dt><dd>até {data(a.validade)}</dd></>}
          </dl>
        </Cartao>
      </div>

      {o.versoes.length > 1 && (
        <Cartao titulo="Versões">
          <ul className="flex flex-col gap-2" id="orc-versoes">
            {o.versoes.map((v) => (
              <li key={v.versao} className="flex flex-wrap items-center gap-3 rounded-lg border border-linha px-3 py-2" data-versao={v.versao}>
                <b className="mono">v{v.versao}</b>
                <span className="min-w-[200px] flex-1 text-[14px]">{v.nota || (v.versao === 1 ? "primeira proposta" : "—")}
                  <span className="block text-[12px] text-suave">{data(v.criado_em)} · {v.enviada_em ? `enviada ${data(v.enviada_em)}` : "não enviada"}</span></span>
                <span className="num font-semibold">{reais(v.total)}</span>
                <button className="btn btn-secundario px-3 py-1.5 text-[13px]" onClick={() => gerarPdf(v.versao)}>PDF</button>
              </li>
            ))}
          </ul>
        </Cartao>
      )}

      <Cartao titulo="Histórico">
        <ul className="flex flex-col gap-1.5 text-[13.5px]">
          {o.historico.map((h, k) => (
            <li key={k}><span className="mono text-suave">{quando(h.criado_em)}</span> · {h.acao.toLowerCase().replace("_", " ")}
              {h.versao ? ` v${h.versao}` : ""} · {h.quem ?? "—"}{h.detalhe && <span className="text-suave"> — {h.detalhe}</span>}</li>
          ))}
        </ul>
      </Cartao>

      {janela === "aprovar" && (
        <Modal titulo={`Aprovar a versão ${a.versao}`} aoFechar={() => setJanela("")}
               descricao={`Vira o pedido com estes itens, ${reais(a.total)}, ${a.condicao_rotulo.toLowerCase()}.`}
               rodape={<div className="flex justify-end gap-2">
                 <button className="btn btn-secundario" onClick={() => setJanela("")}>Voltar</button>
                 <button className="btn btn-primario" id="orc-aprovar-confirmar" disabled={ocupado || !dataEntrega.dia || !dataEntrega.hora}
                         onClick={() => void agir(() => aprovar(o.id, texto,
                                 recebido && pagaAntes ? { forma: formaRecebida || a.meio_pagamento || "PIX" } : null,
                                 `${dataEntrega.dia}T${dataEntrega.hora}:00`), (r) => `Aprovado: pedido ${r.pedido?.numero} criado.`)
                           .then((r) => { if (r?.pedido) router.push(`/pedidos/${r.pedido.id}`); })}>
                   {ocupado ? "…" : "Aprovar e criar o pedido"}</button></div>}>
          <div className="grid grid-cols-2 gap-3" id="orc-aprovar-data">
            <label><span className="rotulo-campo">{o.modo === "ENTREGA" ? "Dia da entrega" : "Dia da retirada"}</span>
              <input id="orc-aprovar-dia" className="campo mono mt-1.5" type="date" required value={dataEntrega.dia}
                     onChange={(e) => setDataEntrega((d) => ({ ...d, dia: e.target.value }))} /></label>
            <label><span className="rotulo-campo">Hora</span>
              <input id="orc-aprovar-hora" className="campo mono mt-1.5" type="time" required value={dataEntrega.hora}
                     onChange={(e) => setDataEntrega((d) => ({ ...d, hora: e.target.value }))} /></label>
          </div>
          {(!dataEntrega.dia || !dataEntrega.hora) && (
            <p className="mt-1.5 text-[13px] text-erro">Informe o dia e a hora: o pedido não nasce sem data.</p>
          )}
          <label className="mt-3 block"><span className="rotulo-campo">Observação<span className="rotulo-opcional">opcional</span></span>
            <input className="campo mt-1.5" placeholder="ex.: aprovado pelo WhatsApp às 15h" maxLength={300}
                   value={texto} onChange={(e) => setTexto(e.target.value)} /></label>
          {pagaAntes && (
            <div className="mt-3 flex flex-col gap-2">
              <label className="flex items-center gap-2 text-[14px]">
                <input type="checkbox" id="orc-recebido-agora" checked={recebido} onChange={(e) => setRecebido(e.target.checked)} />
                {a.condicao_pagamento === "SINAL" ? "O sinal já foi recebido" : "O pagamento já foi recebido"}
              </label>
              {recebido && (
                <select className="campo" value={formaRecebida || a.meio_pagamento || "PIX"}
                        onChange={(e) => setFormaRecebida(e.target.value)}>
                  {MEIOS.map((m) => <option key={m.v} value={m.v}>{m.r}</option>)}
                </select>
              )}
            </div>
          )}
        </Modal>
      )}
      {janela === "recusar" && (
        <Modal titulo="Orçamento recusado" aoFechar={() => setJanela("")} largura="520px"
               rodape={<div className="flex justify-end gap-2">
                 <button className="btn btn-secundario" onClick={() => setJanela("")}>Voltar</button>
                 <button className="btn btn-perigo" id="orc-recusar-confirmar" disabled={ocupado || texto.trim().length < 3}
                         onClick={() => void agir(() => recusar(o.id, texto), "Orçamento marcado como recusado.")}>Recusado</button></div>}>
          <span className="rotulo-campo">Motivo</span>
          <div className="mt-1.5 flex flex-wrap gap-1">
            {MOTIVOS.map((m) => (
              <button key={m} type="button" className={`btn px-3 py-1.5 text-[13px] ${texto === m ? "btn-primario" : "btn-secundario"}`}
                      onClick={() => setTexto(m)}>{m}</button>
            ))}
          </div>
          <input className="campo mt-2" placeholder="ou escreva o motivo" maxLength={300} value={texto}
                 onChange={(e) => setTexto(e.target.value)} />
        </Modal>
      )}
    </div>
  );
}

function TabelaDaVersao({ v }: { v: Versao }) {
  return (
    <>
      <div className="grid-rolante">
        <table className="tabela">
          <thead><tr><th>Item</th><th className="text-right">Qtd</th><th className="text-right">Preço</th><th className="text-right">Total</th></tr></thead>
          <tbody>
            {v.itens.map((i, k) => (
              <tr key={k}>
                <td>{i.nome}{i.livre && <span className="ml-2 text-[12px] text-suave">item livre</span>}
                  {i.observacao && <span className="block text-[12.5px] text-suave">obs.: {i.observacao}</span>}</td>
                <td className="num">{i.quantidade.toLocaleString("pt-BR")}</td>
                <td className="num">{reais(i.preco_unitario)}</td>
                <td className="num">{reais(i.total)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <dl className="mt-3 grid grid-cols-[1fr_auto] gap-x-4 gap-y-1 text-[14px]">
        <dt className="text-suave">Itens</dt><dd className="num">{reais(v.subtotal)}</dd>
        {v.taxa_entrega > 0 && <><dt className="text-suave">Entrega</dt><dd className="num">{reais(v.taxa_entrega)}</dd></>}
        {(v.taxa_montagem ?? 0) > 0 && <><dt className="text-suave">Montagem do espaço</dt><dd className="num">{reais(v.taxa_montagem)}</dd></>}
        {(v.desconto_quantidade ?? 0) > 0 && <><dt className="text-suave">Desconto por quantidade</dt><dd className="num">− {reais(v.desconto_quantidade)}</dd></>}
        {v.desconto > 0 && <><dt className="text-suave">Desconto</dt><dd className="num">− {reais(v.desconto)}</dd></>}
        <dt className="font-semibold">Total</dt><dd className="num font-semibold" id="orc-total">{reais(v.total)}</dd>
      </dl>
      {v.observacao && <p className="mt-3 text-[13.5px] text-suave">Observações: {v.observacao}</p>}
    </>
  );
}
