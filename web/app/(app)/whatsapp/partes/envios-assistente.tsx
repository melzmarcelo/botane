"use client";

import { useCallback, useEffect, useState } from "react";

import { Paginacao, usePaginacao } from "@/components/paginacao";
import { Aviso, Carregando, Cartao, Etiqueta, Vazio } from "@/components/ui";
import { enviosDoAssistente, type EnvioDoAssistente } from "@/lib/assistente";

/**
 * O que o ASSISTENTE enviou — respostas às perguntas da equipe, avisos de reserva/pedido com Confirmar/Recusar e o
 * bom dia (04/12/2026, tela única de WhatsApp: "verificar os logs de envio, tudo em um único lugar").
 * É da casa toda (um número só), não de uma loja.
 */
const COR: Record<EnvioDoAssistente["status"], "erva" | "alerta" | "neutro"> = {
  FILA: "neutro", ENVIADA: "neutro", ENTREGUE: "erva", LIDA: "erva", FALHOU: "alerta", SIMULADA: "neutro",
  CANCELADA: "neutro",
};
const ROTULO: Record<EnvioDoAssistente["status"], string> = {
  FILA: "na fila", ENVIADA: "enviada", ENTREGUE: "entregue", LIDA: "lida", FALHOU: "falhou", SIMULADA: "simulada",
  CANCELADA: "cancelada",
};
const quando = (iso: string | null) =>
  iso ? new Date(iso).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }) : "—";

export default function EnviosDoAssistente({ versao }: { versao: number }) {
  const [lista, setLista] = useState<EnvioDoAssistente[] | null>(null);
  const [status, setStatus] = useState("");
  const [erro, setErro] = useState("");
  const pag = usePaginacao("whatsapp-assistente", { filtros: [status], prefixoUrl: "as" });

  const carregar = useCallback(async () => {
    if (!pag.pronto) return;
    try {
      const r = await enviosDoAssistente(pag.parametros, status);
      setLista(r.itens);
      pag.setTotal(r.total);
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Falha ao carregar os envios do assistente");
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pag.pronto, status, pag.offset, pag.porPagina, versao]);

  useEffect(() => { void carregar(); }, [carregar]);

  return (
    <Cartao
      titulo="Envios do assistente (equipe)"
      descricao="Respostas às perguntas da equipe, avisos com Confirmar/Recusar e o bom dia — o número da casa toda."
      acao={
        <select className="campo text-[13px]" value={status} onChange={(e) => setStatus(e.target.value)} id="assistente-status">
          <option value="">todas</option>
          {Object.entries(ROTULO).map(([v, r]) => <option key={v} value={v}>{r}</option>)}
        </select>
      }
    >
      {erro && <Aviso tipo="erro">{erro}</Aviso>}
      {!lista ? <Carregando /> : !lista.length ? <Vazio>Nenhuma mensagem do assistente ainda.</Vazio> : (
        <div className="grid-rolante">
          <table className="tabela" id="envios-assistente">
            <thead>
              <tr><th className="w-[110px]">Quando</th><th>Para</th><th>Mensagem</th><th className="w-[120px]">Situação</th></tr>
            </thead>
            <tbody>
              {lista.map((m) => (
                <tr key={m.id}>
                  <td className="mono text-[12.5px]">{quando(m.enviada_em ?? m.agendada_para)}</td>
                  <td>{m.usuario ?? "—"}<span className="mono block text-[12px] text-suave">+{m.telefone}</span></td>
                  <td><span className="block max-w-[460px] text-[12.5px] text-suave">{m.texto}</span></td>
                  <td>
                    <Etiqueta cor={COR[m.status]}>{ROTULO[m.status]}</Etiqueta>
                    {m.erro && <span className="block text-[12px] text-[var(--color-erro)]">{m.erro}</span>}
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
