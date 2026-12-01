"use client";

import { useCallback, useEffect, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import { Aviso, Carregando, Confirmacao, Vazio } from "@/components/ui";
import { qtd } from "@/lib/numeros";
import { cancelarItem, type OrdemItem, rotuloUrgencia } from "@/lib/ordens-compra";
import { meusPedidos } from "@/lib/tarefas";

import { TelaTarefa } from "../pecas";

/** Meus pedidos: tudo numa lista só, com a situação em palavras (172). */
const SITUACAO: Record<OrdemItem["status"], { texto: string; classe: string }> = {
  AGUARDANDO: { texto: "Esperando aprovação", classe: "bg-alerta-claro text-alerta" },
  A_COMPRAR: { texto: "Aprovado, vão comprar", classe: "bg-erva-claro text-erva" },
  COMPRADO: { texto: "Comprado", classe: "bg-erva-claro text-erva" },
  RECUSADO: { texto: "Recusado", classe: "bg-erro-claro text-erro" },
};

export default function PaginaMeusPedidos() {
  const aviso = useAviso();
  const [lista, setLista] = useState<OrdemItem[] | null>(null);
  const [erro, setErro] = useState("");
  const [cancelando, setCancelando] = useState<OrdemItem | null>(null);
  const [ocupado, setOcupado] = useState(false);

  const carregar = useCallback(async () => {
    try {
      setLista(await meusPedidos());
      setErro("");
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Falha ao carregar");
    }
  }, []);
  useEffect(() => { void carregar(); }, [carregar]);

  async function cancelar() {
    if (!cancelando) return;
    setOcupado(true);
    try {
      aviso.sucesso((await cancelarItem(cancelando.id)).message);
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível cancelar");
    } finally {
      setOcupado(false);
      setCancelando(null);
      await carregar();
    }
  }

  return (
    <TelaTarefa titulo="Meus pedidos">
      {erro && <Aviso tipo="erro">{erro}</Aviso>}
      {!lista ? (erro ? null : <Carregando />) : !lista.length ? (
        <Vazio>Você ainda não pediu nada.</Vazio>
      ) : lista.map((p) => (
        <section key={p.id} className="cartao flex flex-col gap-2 p-4" data-meu-pedido={p.id}>
          <div className="flex items-start justify-between gap-3">
            <p className="text-[16px] font-semibold leading-snug">{p.item}</p>
            <b className="mono shrink-0">{qtd(p.quantidade)} {p.um}</b>
          </div>
          <p>
            <span className={`rounded-full px-2.5 py-1 text-[13px] font-semibold ${SITUACAO[p.status].classe}`}>
              {SITUACAO[p.status].texto}
            </span>
          </p>
          {p.status === "RECUSADO" && p.motivo_recusa && <p className="text-[14.5px]">“{p.motivo_recusa}”</p>}
          <p className="text-[13.5px] text-suave">
            Pedido em {new Date(p.criado_em).toLocaleDateString("pt-BR", { day: "2-digit", month: "2-digit" })}
            {(p.status === "AGUARDANDO" || p.status === "A_COMPRAR") && ` · ${rotuloUrgencia(p.urgencia)}`}
            {p.observacao && ` · ${p.observacao}`}
          </p>
          {p.status === "AGUARDANDO" && (
            <button type="button" className="btn btn-secundario self-start" data-cancelar={p.id}
                    onClick={() => setCancelando(p)}>
              Cancelar pedido
            </button>
          )}
        </section>
      ))}
      {cancelando && (
        <Confirmacao titulo="Cancelar este pedido?" rotuloConfirmar="Cancelar pedido" rotuloCancelar="Manter"
                     perigo ocupado={ocupado} aoConfirmar={() => void cancelar()}
                     aoCancelar={() => setCancelando(null)}>
          {cancelando.item}, {qtd(cancelando.quantidade)} {cancelando.um}.
        </Confirmacao>
      )}
    </TelaTarefa>
  );
}
