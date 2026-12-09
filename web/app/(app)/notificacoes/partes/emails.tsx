"use client";

import { useCallback, useEffect, useState } from "react";

import { Paginacao, usePaginacao } from "@/components/paginacao";
import { Aviso, Carregando, Cartao, Etiqueta, Vazio } from "@/components/ui";
import { emailsDasNotificacoes, type EmailDaNotificacao } from "@/lib/whatsapp";

/**
 * 🔑 201 (09/12/2026, pedido do dono): os e-mails das notificações da loja, na aba Envios, ao lado do WhatsApp.
 * Para quem, qual aviso, quando e o que aconteceu. SIMULADO = sem SMTP real (Integrações ▸ E-mail): o e-mail foi só
 * gravado. Falha tenta de novo de 5 em 5 minutos, até a terceira; depois fica "falhou", com o motivo.
 */
const COR: Record<EmailDaNotificacao["status"], "erva" | "alerta" | "neutro"> = {
  FILA: "neutro", ENVIANDO: "neutro", ENVIADO: "erva", SIMULADO: "neutro", FALHOU: "alerta",
};
const ROTULO: Record<EmailDaNotificacao["status"], string> = {
  FILA: "na fila", ENVIANDO: "enviando", ENVIADO: "enviado", SIMULADO: "simulado", FALHOU: "falhou",
};
const quando = (iso: string | null) =>
  iso ? new Date(iso).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }) : "—";

export default function EmailsDasNotificacoes({ idLoja, versao }: { idLoja: number; versao: number }) {
  const [lista, setLista] = useState<EmailDaNotificacao[] | null>(null);
  const [status, setStatus] = useState("");
  const [erro, setErro] = useState("");
  const pag = usePaginacao("notificacoes-emails", { filtros: [status], prefixoUrl: "em" });

  const carregar = useCallback(async () => {
    if (!pag.pronto) return;
    try {
      const r = await emailsDasNotificacoes(idLoja, pag.parametros, status);
      setLista(r.itens);
      pag.setTotal(r.total);
      setErro("");
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Falha ao carregar os e-mails");
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pag.pronto, idLoja, status, pag.offset, pag.porPagina, versao]);

  useEffect(() => {
    void carregar();
  }, [carregar]);

  return (
    <Cartao
      titulo="E-mails das notificações"
      acao={
        <select className="campo text-[13px]" id="emails-status" value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">todos</option>
          {Object.entries(ROTULO).map(([v, r]) => <option key={v} value={v}>{r}</option>)}
        </select>
      }
    >
      {erro && <Aviso tipo="erro">{erro}</Aviso>}
      {!lista ? (
        !erro && <Carregando />
      ) : !lista.length ? (
        <Vazio>Nenhum e-mail ainda.</Vazio>
      ) : (
        <div className="grid-rolante" id="notificacoes-emails">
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
                <tr key={m.id} data-email={m.id}>
                  <td className="mono text-[12.5px]">{quando(m.enviada_em ?? m.criada_em)}</td>
                  <td className="break-all">{m.para}</td>
                  <td>
                    {m.aviso}
                    <span className="block max-w-[420px] text-[12px] text-suave">{m.texto}</span>
                  </td>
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
      <Paginacao p={pag} rotulo="e-mails" />
    </Cartao>
  );
}
