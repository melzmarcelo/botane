"use client";

import { useCallback, useEffect, useState } from "react";

import { Paginacao, usePaginacao } from "@/components/paginacao";
import { Aviso, Carregando, Cartao, Vazio } from "@/components/ui";
import { mensagensRecebidas, type MensagemRecebida } from "@/lib/whatsapp";

/**
 * 🔑 (08/12/2026, pedido do dono) As mensagens que os CLIENTES mandaram para o número de avisos — que não fica em
 * celular nenhum. O cliente já recebe a resposta automática ("chame no outro número"); aqui a loja vê O QUE ele
 * escreveu e chama de volta pelo WhatsApp do atendimento (o botão abre a conversa no aparelho de quem clica).
 * Áudio, foto e documento aparecem só como o tipo: o arquivo fica na Meta.
 */
const TIPO: Record<string, string> = {
  audio: "🎤 enviou um áudio", image: "📷 enviou uma foto", video: "🎬 enviou um vídeo",
  document: "📄 enviou um documento", sticker: "enviou uma figurinha", location: "📍 enviou uma localização",
};
const quando = (iso: string) =>
  new Date(iso).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
const naTela = (t: string) => {
  const d = t.startsWith("55") && t.length >= 12 ? t.slice(2) : t;
  return d.length === 11 ? `(${d.slice(0, 2)}) ${d.slice(2, 7)}-${d.slice(7)}`
    : d.length === 10 ? `(${d.slice(0, 2)}) ${d.slice(2, 6)}-${d.slice(6)}` : t;
};

export default function MensagensRecebidas({ idLoja, versao }: { idLoja: number; versao: number }) {
  const [lista, setLista] = useState<MensagemRecebida[] | null>(null);
  const [erro, setErro] = useState("");
  const pag = usePaginacao("whatsapp-recebidas", { filtros: [], prefixoUrl: "rc" });

  const carregar = useCallback(async () => {
    if (!pag.pronto) return;
    try {
      const r = await mensagensRecebidas(idLoja, pag.parametros);
      setLista(r.itens);
      pag.setTotal(r.total);
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Falha ao carregar as mensagens recebidas");
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pag.pronto, idLoja, pag.offset, pag.porPagina, versao]);

  useEffect(() => {
    void carregar();
  }, [carregar]);

  return (
    <Cartao titulo="Mensagens recebidas (clientes que escreveram no número de avisos)">
      {erro && <Aviso tipo="erro">{erro}</Aviso>}
      <p className="mb-3 text-[13px] text-suave">
        Ninguém lê o número de avisos: o cliente recebe uma resposta automática indicando o WhatsApp do atendimento.
        Aqui fica o que ele escreveu — responda pelo atendimento.
      </p>
      {!lista ? (
        <Carregando />
      ) : !lista.length ? (
        <Vazio>Nenhum cliente escreveu no número de avisos.</Vazio>
      ) : (
        <div className="grid-rolante">
          <table className="tabela" id="whatsapp-recebidas">
            <thead>
              <tr>
                <th className="w-[110px]">Quando</th>
                <th className="w-[200px]">De</th>
                <th>Mensagem</th>
                <th className="w-[130px]" />
              </tr>
            </thead>
            <tbody>
              {lista.map((m) => (
                <tr key={m.id} data-recebida={m.id}>
                  <td className="mono text-[12.5px]">{quando(m.recebida_em)}</td>
                  <td>
                    {m.nome ?? "—"}
                    <span className="mono block text-[12px] text-suave">{naTela(m.telefone)}</span>
                  </td>
                  <td>
                    <span className="block max-w-[520px] whitespace-pre-wrap break-words">
                      {m.texto ?? TIPO[m.tipo] ?? `enviou: ${m.tipo}`}
                    </span>
                    {m.whatsapp_rotulo && (
                      <span className="block text-[12px] text-suave">no {m.whatsapp_rotulo} · {m.whatsapp_numero}</span>
                    )}
                  </td>
                  <td>
                    <a className="btn btn-secundario btn-pequeno" href={`https://wa.me/${m.telefone}`}
                       target="_blank" rel="noopener noreferrer">
                      Responder no WhatsApp
                    </a>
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
