"use client";

import { useCallback, useEffect, useState } from "react";

import { Paginacao, usePaginacao } from "@/components/paginacao";
import { Aviso, Carregando, Cartao, Confirmacao, Etiqueta, Vazio } from "@/components/ui";
import { mensagensWhatsapp, reenviarMensagemWhatsapp, type MensagemWhatsapp } from "@/lib/whatsapp";

/**
 * O histórico das mensagens: para quem, qual aviso, quando e o que aconteceu.
 *
 * 🔑 É a resposta para "ele disse que não recebeu": falhou (e por quê), entregue, lida,
 * respondida. ⚠️ `prefixoUrl`: a aba divide o endereço com o resto da tela da loja.
 * 🔑 (07/12/2026) "Reenviar" na simulada ou que falhou: devolve à fila com o mesmo texto. Pergunta antes — a
 * mensagem vai para uma pessoa de verdade e não se desfaz. A API recusa se o número ainda estiver simulado.
 */
const REENVIAVEL: MensagemWhatsapp["status"][] = ["SIMULADA", "FALHOU"];
const COR: Record<MensagemWhatsapp["status"], "erva" | "alerta" | "neutro"> = {
  FILA: "neutro", ENVIADA: "neutro", ENTREGUE: "erva", LIDA: "erva", RESPONDIDA: "erva",
  FALHOU: "alerta", SIMULADA: "neutro", CANCELADA: "neutro",
};
const ROTULO: Record<MensagemWhatsapp["status"], string> = {
  FILA: "na fila", ENVIADA: "enviada", ENTREGUE: "entregue", LIDA: "lida",
  RESPONDIDA: "respondida", FALHOU: "falhou", SIMULADA: "simulada", CANCELADA: "cancelada",
};
const quando = (iso: string | null) =>
  iso ? new Date(iso).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }) : "—";

export default function HistoricoDoWhatsapp({ idLoja, versao }: { idLoja: number; versao: number }) {
  const [lista, setLista] = useState<MensagemWhatsapp[] | null>(null);
  const [status, setStatus] = useState("");
  const [erro, setErro] = useState("");
  const [ok, setOk] = useState("");
  const [reenviando, setReenviando] = useState<MensagemWhatsapp | null>(null);
  const [ocupado, setOcupado] = useState(false);
  const pag = usePaginacao("whatsapp-historico", { filtros: [status], prefixoUrl: "wa" });

  const carregar = useCallback(async () => {
    if (!pag.pronto) return;
    try {
      const r = await mensagensWhatsapp(idLoja, pag.parametros, status);
      setLista(r.itens);
      pag.setTotal(r.total);
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Falha ao carregar o histórico");
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pag.pronto, idLoja, status, pag.offset, pag.porPagina, versao]);

  useEffect(() => {
    void carregar();
  }, [carregar]);

  async function reenviar() {
    if (!reenviando) return;
    setOcupado(true);
    setErro("");
    setOk("");
    try {
      const r = await reenviarMensagemWhatsapp(idLoja, reenviando.id);
      setOk(r.message);
      setReenviando(null);
      await carregar();
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Falha ao reenviar a mensagem");
      setReenviando(null);
    } finally {
      setOcupado(false);
    }
  }

  return (
    <Cartao
      titulo="Envios da loja (clientes e notificações)"
      acao={
        <select className="campo text-[13px]" value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">todas</option>
          {Object.entries(ROTULO).map(([v, r]) => <option key={v} value={v}>{r}</option>)}
        </select>
      }
    >
      {erro && <Aviso tipo="erro">{erro}</Aviso>}
      {ok && <Aviso tipo="ok">{ok}</Aviso>}
      {reenviando && (
        <Confirmacao
          titulo="Reenviar a mensagem"
          rotuloConfirmar="Reenviar"
          ocupado={ocupado}
          aoConfirmar={() => void reenviar()}
          aoCancelar={() => setReenviando(null)}
        >
          <p>
            A mensagem volta à fila e sai agora, de verdade, para <b>{reenviando.nome ?? "o destinatário"}</b>{" "}
            (+{reenviando.telefone}), com o mesmo texto de quando foi criada:
          </p>
          {reenviando.texto && <p className="mt-2 text-[13.5px] text-suave">{reenviando.texto}</p>}
          <p className="mt-2 text-[13.5px]">Confira se ela ainda faz sentido hoje — o envio não se desfaz.</p>
        </Confirmacao>
      )}
      {!lista ? (
        <Carregando />
      ) : !lista.length ? (
        <Vazio>Nenhuma mensagem ainda.</Vazio>
      ) : (
        <div className="grid-rolante">
          <table className="tabela">
            <thead>
              <tr>
                <th className="w-[110px]">Quando</th>
                <th>Para</th>
                <th>Aviso</th>
                <th className="w-[120px]">Situação</th>
              </tr>
            </thead>
            <tbody>
              {lista.map((m) => (
                <tr key={m.id}>
                  <td className="mono text-[12.5px]">
                    {quando(m.enviada_em ?? m.agendada_para)}
                    {m.status === "FILA" && <span className="block text-suave">agendada</span>}
                  </td>
                  <td>
                    {m.nome ?? "—"}
                    <span className="mono block text-[12px] text-suave">+{m.telefone}</span>
                  </td>
                  <td>
                    {m.aviso}
                    {m.whatsapp_rotulo && (
                      <span className="block text-[12px] text-suave">pelo {m.whatsapp_rotulo} · {m.whatsapp_numero}</span>
                    )}
                    {m.texto && <span className="block max-w-[420px] text-[12px] text-suave">{m.texto}</span>}
                  </td>
                  <td>
                    <Etiqueta cor={COR[m.status]}>{ROTULO[m.status]}</Etiqueta>
                    {m.resposta && (
                      <span className="block text-[12px] text-suave">
                        {m.resposta === "CONFIRMAR" ? "✓ confirmou" : "cancelou"}
                      </span>
                    )}
                    {m.erro && <span className="block text-[12px] text-[var(--color-erro)]">{m.erro}</span>}
                    {REENVIAVEL.includes(m.status) && (
                      <button type="button" className="btn btn-secundario btn-pequeno mt-1.5"
                              id={`whatsapp-reenviar-${m.id}`} onClick={() => { setOk(""); setReenviando(m); }}>
                        Reenviar
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <Paginacao p={pag} rotulo="mensagens" />
    </Cartao>
  );
}
