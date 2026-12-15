"use client";

import { useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import { Campo, Modal } from "@/components/ui";

import { diaEHora } from "../_casa/cliente";
import {
  FORMAS_RECEBIDAS, cancelar, entregar, trocarData, lancadoNoPdv, liberar, pago, reais, receber, recusar, saiu, type PedidoCompleto, type Titulo,
} from "@/lib/pedidos";

/**
 * As janelas pequenas do pedido: motivo (recusar/cancelar), cupom do PDV e pagamento.
 * O painel usa as mesmas — duas versões da mesma pergunta divergiriam na primeira correção.
 */
type Props = { pedido: { id: number; numero: number; cupom_pdv?: string | null; recebido?: number; telefone?: string | null }; aoFechar: () => void; aoFeito: (p: PedidoCompleto) => void };

function useAcao(aoFeito: (p: PedidoCompleto) => void) {
  const aviso = useAviso();
  const [ocupado, setOcupado] = useState(false);
  async function rodar(fazer: () => Promise<PedidoCompleto & { message: string }>) {
    setOcupado(true);
    try {
      const r = await fazer();
      aviso.sucesso(r.message);
      aoFeito(r);
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível");
    } finally {
      setOcupado(false);
    }
  }
  return { ocupado, rodar };
}

function Rodape({ aoFechar, ocupado, rotulo, desabilitado, aoConfirmar, perigo }: {
  aoFechar: () => void; ocupado: boolean; rotulo: string; desabilitado?: boolean;
  aoConfirmar: () => void; perigo?: boolean;
}) {
  return (
    <div className="flex justify-end gap-2">
      <button className="btn btn-secundario" onClick={aoFechar}>Voltar</button>
      <button className={`btn ${perigo ? "btn-perigo" : "btn-primario"}`} disabled={ocupado || desabilitado}
              aria-busy={ocupado} onClick={aoConfirmar}>{ocupado ? "…" : rotulo}</button>
    </div>
  );
}

export function JanelaDeMotivo({ pedido, tipo, aoFechar, aoFeito }: Props & { tipo: "recusar" | "cancelar" }) {
  const [motivo, setMotivo] = useState("");
  const { ocupado, rodar } = useAcao(aoFeito);
  const fazer = tipo === "recusar" ? recusar : cancelar;
  return (
    <Modal titulo={`${tipo === "recusar" ? "Recusar" : "Cancelar"} o pedido ${pedido.numero}`}
           descricao={<>O cliente vê o motivo em “Meus pedidos”.
             {tipo === "cancelar" && (pedido.recebido ?? 0) > 0 && (
               <span className="mt-2 block" id="cancelar-vira-credito">
                 {pedido.telefone
                   ? <>Os <b>{reais(pedido.recebido ?? 0)}</b> já recebidos viram <b>crédito do cliente</b>, abatido
                       sozinho no próximo pedido dele.</>
                   : <>Este pedido não tem telefone: os <b>{reais(pedido.recebido ?? 0)}</b> já recebidos não viram
                       crédito — resolva com o cliente.</>}
               </span>)}</>}
           aoFechar={aoFechar} largura="480px"
           rodape={<Rodape aoFechar={aoFechar} ocupado={ocupado} perigo rotulo={tipo === "recusar" ? "Recusar" : "Cancelar pedido"}
                           desabilitado={motivo.trim().length < 3}
                           aoConfirmar={() => void rodar(() => fazer(pedido.id, motivo.trim()))} />}>
      <Campo rotulo="Motivo">
        <input className="campo" autoFocus maxLength={300} value={motivo} onChange={(e) => setMotivo(e.target.value)}
               placeholder="ex.: acabou a torta de hoje" />
      </Campo>
    </Modal>
  );
}

export function JanelaDeCupom({ pedido, aoFechar, aoFeito }: Props) {
  const [cupom, setCupom] = useState(pedido.cupom_pdv ?? "");
  const { ocupado, rodar } = useAcao(aoFeito);
  return (
    <Modal titulo={`Pedido ${pedido.numero} lançado no PDV`}
           descricao="O pedido não vira venda aqui: a venda é a do PDV, que chega pela busca de sempre. Com o número do cupom, o pedido a acha quando ela chegar."
           aoFechar={aoFechar} largura="480px"
           rodape={<Rodape aoFechar={aoFechar} ocupado={ocupado} rotulo="Marcar como lançado"
                           aoConfirmar={() => void rodar(() => lancadoNoPdv(pedido.id, cupom.trim()))} />}>
      <Campo rotulo="Número do cupom no PDV" opcional>
        <input className="campo mono" autoFocus maxLength={40} value={cupom} onChange={(e) => setCupom(e.target.value)} />
      </Campo>
    </Modal>
  );
}

export function JanelaDePagamento({ pedido, aoFechar, aoFeito }: Props) {
  const [como, setComo] = useState("PIX");
  const { ocupado, rodar } = useAcao(aoFeito);
  return (
    <Modal titulo={`Pagamento do pedido ${pedido.numero}`} descricao="O sistema não cobra — só registra que a casa recebeu."
           aoFechar={aoFechar} largura="420px"
           rodape={<Rodape aoFechar={aoFechar} ocupado={ocupado} rotulo="Registrar"
                           aoConfirmar={() => void rodar(() => pago(pedido.id, como))} />}>
      <Campo rotulo="Como pagou">
        <select className="campo" value={como} onChange={(e) => setComo(e.target.value)}>
          <option value="PIX">Pix</option>
          <option value="CARTAO">Cartão</option>
          <option value="DINHEIRO">Dinheiro</option>
          <option value="OUTRO">Outro</option>
        </select>
      </Campo>
    </Modal>
  );
}

/** 217: a forma escolhida — a prevista no título, se houver. */
function CampoForma({ valor, aoMudar }: { valor: string; aoMudar: (v: string) => void }) {
  return (
    <Campo rotulo="Forma do pagamento">
      <select className="campo" id="pedido-forma" value={valor} onChange={(e) => aoMudar(e.target.value)}>
        {FORMAS_RECEBIDAS.map(([v, r]) => <option key={v} value={v}>{r}</option>)}
      </select>
    </Campo>
  );
}

const hojeIso = () => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};

/**
 * 🔑 217: receber uma parte do pedido — o sinal, o restante, o total. Dá baixa no título do contas a receber.
 */
export function JanelaDeRecebimento({ pedido, titulo, aoFechar, aoFeito }: Props & { titulo: Titulo }) {
  const [forma, setForma] = useState(titulo.forma_prevista ?? "PIX");
  const [data, setData] = useState(hojeIso());
  const [observacao, setObservacao] = useState("");
  const { ocupado, rodar } = useAcao(aoFeito);
  return (
    <Modal titulo={`Receber: ${titulo.parcela_rotulo.toLowerCase()} do pedido ${pedido.numero}`}
           descricao={`${reais(titulo.valor)} — dá baixa no contas a receber. O sistema não cobra: só registra que a casa recebeu.`}
           aoFechar={aoFechar} largura="440px"
           rodape={<Rodape aoFechar={aoFechar} ocupado={ocupado} rotulo={`Receber ${reais(titulo.valor)}`}
                           aoConfirmar={() => void rodar(() => receber(pedido.id, {
                             forma, id_titulo: titulo.id, data, observacao: observacao.trim() || undefined }))} />}>
      <div className="flex flex-col gap-3">
        <CampoForma valor={forma} aoMudar={setForma} />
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
 * 🔑 217 (pedido do dono: "o entregue condicionado ao restante"): com saldo em aberto, entregar é RECEBER e entregar
 * no mesmo gesto.
 */
export function JanelaDeEntrega({ pedido, falta, aoFechar, aoFeito }: Props & { falta: number }) {
  const [forma, setForma] = useState("PIX");
  const { ocupado, rodar } = useAcao(aoFeito);
  return (
    <Modal titulo={`Entregar o pedido ${pedido.numero}`}
           descricao={`Falta receber ${reais(falta)}. Ao entregar, o restante é dado como recebido hoje, na forma escolhida.`}
           aoFechar={aoFechar} largura="440px"
           rodape={<Rodape aoFechar={aoFechar} ocupado={ocupado} rotulo={`Receber ${reais(falta)} e entregar`}
                           aoConfirmar={() => void rodar(() => entregar(pedido.id, forma))} />}>
      <CampoForma valor={forma} aoMudar={setForma} />
    </Modal>
  );
}

/** 🔑 217, decisão 7 do dono: só o gerente libera sem pagamento — com a justificativa, que fica no histórico. */
export function JanelaDeLiberar({ pedido, aoFechar, aoFeito }: Props) {
  const [motivo, setMotivo] = useState("");
  const { ocupado, rodar } = useAcao(aoFeito);
  return (
    <Modal titulo={`Liberar o pedido ${pedido.numero} sem pagamento`}
           descricao="O pedido segue (produção e entrega) sem o pagamento; o que falta continua no contas a receber."
           aoFechar={aoFechar} largura="480px"
           rodape={<Rodape aoFechar={aoFechar} ocupado={ocupado} rotulo="Liberar"
                           desabilitado={motivo.trim().length < 3}
                           aoConfirmar={() => void rodar(() => liberar(pedido.id, motivo.trim()))} />}>
      <Campo rotulo="Justificativa">
        <input className="campo" id="pedido-liberar-motivo" autoFocus maxLength={300} value={motivo}
               onChange={(e) => setMotivo(e.target.value)} placeholder="ex.: cliente de confiança, paga na entrega" />
      </Campo>
    </Modal>
  );
}


/** 219 (etapa 4: "quem leva, hora de saída e 'saiu para entrega'"). A hora é a do clique; quem leva é opcional. */
export function JanelaDeSaida({ pedido, aoFechar, aoFeito }: Props) {
  const [entregador, setEntregador] = useState("");
  const { ocupado, rodar } = useAcao(aoFeito);
  return (
    <Modal titulo={`O pedido ${pedido.numero} saiu para entrega`}
           descricao="Marca a hora de saída agora. Se o aviso “Pedido saiu para entrega” estiver ligado, o cliente recebe pelo WhatsApp. O Entregue continua cobrando o que faltar."
           aoFechar={aoFechar} largura="480px"
           rodape={<Rodape aoFechar={aoFechar} ocupado={ocupado} rotulo="Saiu"
                           aoConfirmar={() => void rodar(() => saiu(pedido.id, entregador.trim() || null))} />}>
      <Campo rotulo="Quem leva" opcional>
        <input className="campo" id="pedido-entregador" autoFocus maxLength={80} value={entregador}
               onChange={(e) => setEntregador(e.target.value)} placeholder="ex.: João (moto), Uber Flash" />
      </Campo>
    </Modal>
  );
}


/** 🔑 (15/12/2026, pedido do dono) A data de entrega/retirada do pedido — trocável, nunca vazia. A OS e o vencimento
 * do que se paga na entrega acompanham (no servidor). */
export function JanelaDeData({ pedido, aoFechar, aoFeito }: Props & { pedido: { para_quando: string; modo: string } }) {
  const [d, setD] = useState(() => diaEHora(pedido.para_quando));
  const { ocupado, rodar } = useAcao(aoFeito);
  return (
    <Modal titulo={`Data do pedido ${pedido.numero}`} aoFechar={aoFechar} largura="440px"
           descricao="A ordem de serviço e o vencimento do que se paga na entrega acompanham a data nova."
           rodape={<Rodape aoFechar={aoFechar} ocupado={ocupado} rotulo="Trocar a data" desabilitado={!d.dia || !d.hora}
                           aoConfirmar={() => void rodar(() => trocarData(pedido.id, `${d.dia}T${d.hora}:00`))} />}>
      <div className="grid grid-cols-2 gap-3" id="pedido-data">
        <Campo rotulo={pedido.modo === "ENTREGA" ? "Dia da entrega" : "Dia"}>
          <input id="pedido-data-dia" className="campo mono" type="date" required value={d.dia}
                 onChange={(e) => setD((x) => ({ ...x, dia: e.target.value }))} />
        </Campo>
        <Campo rotulo="Hora">
          <input id="pedido-data-hora" className="campo mono" type="time" required value={d.hora}
                 onChange={(e) => setD((x) => ({ ...x, hora: e.target.value }))} />
        </Campo>
      </div>
    </Modal>
  );
}
