"use client";

import { useState } from "react";

import { Aviso, Campo, CampoMoeda, Modal } from "@/components/ui";
import {
  corrigirTitulo, lancarTitulo, receberTitulos, type NovoTitulo, type TituloReceber,
} from "@/lib/contas-receber";
import { moedaParaNumero, numeroParaMoeda, reais } from "@/lib/numeros";
import { FORMAS_RECEBIDAS } from "@/lib/pedidos";

const hojeIso = () => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};

function Rodape({ aoFechar, ocupado, rotulo, aoConfirmar }: {
  aoFechar: () => void; ocupado: boolean; rotulo: string; aoConfirmar: () => void;
}) {
  return (
    <div className="flex justify-end gap-2">
      <button type="button" className="btn btn-secundario" onClick={aoFechar}>Voltar</button>
      <button type="button" className="btn btn-primario" id="receber-confirmar" disabled={ocupado}
              onClick={aoConfirmar}>{ocupado ? "…" : rotulo}</button>
    </div>
  );
}

/** Dar baixa em um ou vários títulos — cada um pelo seu valor. */
export function JanelaReceber({ titulos, aoFechar, aoFeito }: {
  titulos: TituloReceber[]; aoFechar: () => void; aoFeito: (m: string) => void;
}) {
  const [forma, setForma] = useState(titulos[0]?.forma_prevista ?? "PIX");
  const [data, setData] = useState(hojeIso());
  const [observacao, setObservacao] = useState("");
  const [erro, setErro] = useState("");
  const [ocupado, setOcupado] = useState(false);
  const total = titulos.reduce((s, t) => s + t.valor, 0);
  async function salvar() {
    setOcupado(true);
    try {
      aoFeito((await receberTitulos(titulos.map((t) => t.id), forma, data, observacao.trim())).message);
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Não foi possível receber");
      setOcupado(false);
    }
  }
  return (
    <Modal titulo={titulos.length === 1 ? `Receber: ${titulos[0].descricao}` : `Receber ${titulos.length} títulos`}
           descricao={`${reais(total)} — o sistema não cobra: só registra que a casa recebeu.`}
           aoFechar={aoFechar} largura="460px"
           rodape={<Rodape aoFechar={aoFechar} ocupado={ocupado} rotulo={`Receber ${reais(total)}`} aoConfirmar={() => void salvar()} />}>
      <div className="flex flex-col gap-3">
        {erro && <Aviso tipo="erro">{erro}</Aviso>}
        <Campo rotulo="Forma do pagamento">
          <select className="campo" id="receber-forma" value={forma} onChange={(e) => setForma(e.target.value)}>
            {FORMAS_RECEBIDAS.map(([v, r]) => <option key={v} value={v}>{r}</option>)}
          </select>
        </Campo>
        <Campo rotulo="Recebido em">
          <input className="campo" type="date" max={hojeIso()} value={data} onChange={(e) => setData(e.target.value)} />
        </Campo>
        <Campo rotulo="Observação" opcional>
          <input className="campo" maxLength={300} value={observacao} onChange={(e) => setObservacao(e.target.value)} />
        </Campo>
      </div>
    </Modal>
  );
}

/**
 * Lançar (ou corrigir) um título à mão. 🔑 O título de PEDIDO só corrige o vencimento, a forma prevista e a
 * observação: o valor e o cliente são os do pedido.
 */
export function JanelaTitulo({ titulo, aoFechar, aoFeito }: {
  titulo?: TituloReceber; aoFechar: () => void; aoFeito: (m: string) => void;
}) {
  const doPedido = titulo?.origem === "PEDIDO";
  const [t, setT] = useState<NovoTitulo>({
    cliente: titulo?.cliente ?? "", descricao: titulo?.descricao ?? "", valor: titulo?.valor ?? 0,
    vencimento: titulo?.vencimento ?? hojeIso(), forma_prevista: titulo?.forma_prevista ?? null,
    observacao: titulo?.observacao ?? null,
  });
  const [erro, setErro] = useState("");
  const [ocupado, setOcupado] = useState(false);
  const mudar = (p: Partial<NovoTitulo>) => setT((x) => ({ ...x, ...p }));
  async function salvar() {
    if (!doPedido && !t.cliente.trim()) return setErro("Informe de quem receber.");
    if (!doPedido && !t.descricao.trim()) return setErro("Informe a descrição.");
    if (!doPedido && !(t.valor > 0)) return setErro("Informe o valor.");
    if (!t.vencimento) return setErro("Informe o vencimento.");
    setOcupado(true);
    try {
      aoFeito((titulo ? await corrigirTitulo(titulo.id, t) : await lancarTitulo(t)).message);
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Não foi possível salvar");
      setOcupado(false);
    }
  }
  return (
    <Modal titulo={titulo ? "Corrigir título" : "Novo título a receber"} aoFechar={aoFechar} largura="520px"
           descricao={doPedido ? "Título de pedido: o valor e o cliente vêm do pedido." :
             "O que a casa tem a receber fora dos pedidos — um evento, um aluguel de espaço, uma empresa."}
           rodape={<Rodape aoFechar={aoFechar} ocupado={ocupado} rotulo="Salvar" aoConfirmar={() => void salvar()} />}>
      <div className="flex flex-col gap-3">
        {erro && <Aviso tipo="erro">{erro}</Aviso>}
        {!doPedido && (
          <>
            <Campo rotulo="De quem">
              <input className="campo" id="titulo-cliente" maxLength={120} value={t.cliente} onChange={(e) => mudar({ cliente: e.target.value })} />
            </Campo>
            <Campo rotulo="Descrição">
              <input className="campo" id="titulo-descricao" maxLength={200} value={t.descricao} onChange={(e) => mudar({ descricao: e.target.value })} />
            </Campo>
            <Campo rotulo="Valor">
              <div id="titulo-valor"><CampoMoeda valor={numeroParaMoeda(t.valor || null)} placeholder="0,00"
                                                 aoMudar={(x) => mudar({ valor: moedaParaNumero(x) ?? 0 })} /></div>
            </Campo>
          </>
        )}
        <div className="grid gap-3 sm:grid-cols-2">
          <Campo rotulo="Vencimento">
            <input className="campo" type="date" id="titulo-vencimento" value={t.vencimento} onChange={(e) => mudar({ vencimento: e.target.value })} />
          </Campo>
          <Campo rotulo="Forma prevista" opcional>
            <select className="campo" value={t.forma_prevista ?? ""} onChange={(e) => mudar({ forma_prevista: e.target.value || null })}>
              <option value="">a combinar</option>
              {FORMAS_RECEBIDAS.map(([v, r]) => <option key={v} value={v}>{r}</option>)}
            </select>
          </Campo>
        </div>
        <Campo rotulo="Observação" opcional>
          <input className="campo" maxLength={300} value={t.observacao ?? ""} onChange={(e) => mudar({ observacao: e.target.value || null })} />
        </Campo>
      </div>
    </Modal>
  );
}
