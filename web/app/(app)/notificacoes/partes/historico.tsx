"use client";

import { useCallback, useEffect, useState } from "react";

import { Paginacao, usePaginacao } from "@/components/paginacao";
import { Aviso, Carregando, Cartao, Confirmacao, Etiqueta, Vazio } from "@/components/ui";
import {
  mensagensWhatsapp, obterWhatsapp, reenviarMensagemWhatsapp, type MensagemWhatsapp, type NumeroDoWhatsapp,
} from "@/lib/whatsapp";

/**
 * O histórico das mensagens: para quem, qual aviso, quando e o que aconteceu.
 *
 * 🔑 É a resposta para "ele disse que não recebeu": falhou (e por quê), entregue, lida,
 * respondida. ⚠️ `prefixoUrl`: a aba divide o endereço com o resto da tela da loja.
 * 🔑 (07/12/2026) "Reenviar" na simulada ou que falhou: devolve à fila com o mesmo texto. Pergunta antes — a
 * mensagem vai para uma pessoa de verdade e não se desfaz. A API recusa se o número ainda estiver simulado.
 * 🔑 A janela pergunta POR QUAL NÚMERO, já com o que o aviso usa hoje: o gravado na mensagem é o de quando ela
 * nasceu, e no primeiro reenvio no ar ele era o errado (o principal, não o de Avisos). A resposta ao cliente começa
 * pelo da mensagem — é onde o cliente escreveu. Também a que está na fila com erro (esperando a próxima tentativa).
 */
const reenviavel = (m: MensagemWhatsapp) =>
  m.status === "SIMULADA" || m.status === "FALHOU" || (m.status === "FILA" && !!m.erro);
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
  const [numeros, setNumeros] = useState<NumeroDoWhatsapp[] | null>(null);
  const [porOnde, setPorOnde] = useState<number | null>(null);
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

  async function abrirReenvio(m: MensagemWhatsapp) {
    setOk("");
    setErro("");
    setNumeros(null);
    setPorOnde(null);
    setReenviando(m);
    try {
      const cfg = await obterWhatsapp(idLoja);
      const conectados = cfg.numeros.filter((n) => n.conectado);
      const reais = conectados.filter((n) => n.modo === "real");
      const doAviso = cfg.avisos.find((a) => a.evento === m.evento)?.id_whatsapp ?? null;
      // A mesma ordem do servidor: (a resposta, o da mensagem) → o do aviso → o principal → qualquer real.
      const preferidos = [m.evento === "RESPOSTA" ? m.id_whatsapp : null, doAviso,
                          conectados.find((n) => n.principal)?.id ?? null];
      const padrao = preferidos.find((id) => id != null && reais.some((n) => n.id === id)) ?? reais[0]?.id ?? null;
      setNumeros(conectados);
      setPorOnde(padrao);
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Falha ao carregar os números da loja");
      setReenviando(null);
    }
  }

  async function reenviar() {
    if (!reenviando || porOnde == null) return;
    setOcupado(true);
    setErro("");
    setOk("");
    try {
      const r = await reenviarMensagemWhatsapp(idLoja, reenviando.id, porOnde);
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
      titulo="WhatsApp da loja (clientes e notificações)"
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
          <label className="mt-3 block">
            <span className="rotulo">Enviar pelo número</span>
            {!numeros ? (
              <Carregando />
            ) : !numeros.some((n) => n.modo === "real") ? (
              <Aviso tipo="erro">
                Nenhum número da loja está enviando de verdade. Mude um para &quot;enviando de verdade&quot; em
                Números e avisos.
              </Aviso>
            ) : (
              <select id="whatsapp-reenviar-numero" className="campo w-full" value={porOnde ?? ""}
                      onChange={(e) => setPorOnde(Number(e.target.value))}>
                {numeros.map((n) => (
                  <option key={n.id} value={n.id} disabled={n.modo !== "real"}>
                    {n.rotulo || "Número"} · {n.numero}{n.modo !== "real" ? " (modo simulado)" : ""}
                  </option>
                ))}
              </select>
            )}
          </label>
          {reenviando.whatsapp_rotulo && (
            <p className="mt-1 text-[12.5px] text-suave">
              Da outra vez ela foi pelo {reenviando.whatsapp_rotulo} · {reenviando.whatsapp_numero}.
            </p>
          )}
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
                    {reenviavel(m) && (
                      <button type="button" className="btn btn-secundario btn-pequeno mt-1.5"
                              id={`whatsapp-reenviar-${m.id}`} onClick={() => void abrirReenvio(m)}>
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
