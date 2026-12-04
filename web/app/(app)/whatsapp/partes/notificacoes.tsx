"use client";

import { useEffect, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import { Aviso, Carregando, Cartao, Etiqueta } from "@/components/ui";
import { gravarNotificacoesDaLoja, obterNotificacoesDaLoja, type NotificacoesDaLoja } from "@/lib/whatsapp";

/**
 * Notificações da loja (184, 04/12/2026, pedido do dono): "notificações para o número da loja, para informar diversos
 * alertas que podemos configurar, tudo no mesmo modelo: reserva de mesa, gôndola, ordem de compra, transferências…"
 * Aqui: para quais telefones vai e quais avisos. O liga/desliga e o modelo (`botane_alerta_loja`) são o aviso
 * "Notificações da loja" na lista de avisos acima, como os outros.
 * ⚠️ Os da central de alertas só avisam quando a quantidade AUMENTA (a gôndola que segue vazia não repete).
 */
const fone = (d: string) => (d.length === 11 ? `(${d.slice(0, 2)}) ${d.slice(2, 7)}-${d.slice(7)}`
  : d.length === 10 ? `(${d.slice(0, 2)}) ${d.slice(2, 6)}-${d.slice(6)}` : d);

export default function NotificacoesDaLojaCartao({ idLoja, podeEditar }: { idLoja: number; podeEditar: boolean }) {
  const aviso = useAviso();
  const [dados, setDados] = useState<NotificacoesDaLoja | null>(null);
  const [telefones, setTelefones] = useState<string[]>([]);
  const [tipos, setTipos] = useState<Set<string>>(new Set());
  const [erro, setErro] = useState("");
  const [ocupado, setOcupado] = useState(false);

  function montar(d: NotificacoesDaLoja) {
    setDados(d);
    setTelefones(d.telefones.length ? d.telefones.map(fone) : [""]);
    setTipos(new Set(d.tipos));
  }

  useEffect(() => {
    obterNotificacoesDaLoja(idLoja).then(montar)
      .catch((e) => setErro(e instanceof Error ? e.message : "Falha ao carregar as notificações"));
  }, [idLoja]);

  async function salvar() {
    setOcupado(true);
    try {
      const r = await gravarNotificacoesDaLoja(idLoja, telefones.filter((t) => t.trim()), [...tipos]);
      montar(r);
      aviso.sucesso(r.message);
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível gravar");
    } finally {
      setOcupado(false);
    }
  }

  function marcar(tipo: string, sim: boolean) {
    const n = new Set(tipos);
    if (sim) n.add(tipo); else n.delete(tipo);
    setTipos(n);
  }

  if (erro) return <Aviso tipo="erro">{erro}</Aviso>;
  if (!dados) return <Carregando />;

  const grupos = (["na hora", "central de alertas"] as const).map((q) => ({ q, itens: dados.opcoes.filter((o) => o.quando === q) }));

  return (
    <Cartao titulo="Notificações da loja"
            descricao="Avisos para os telefones da equipe. Cada aviso sai pelo seu modelo aprovado na Meta (lista no fim do cartão).">
      <div className="flex flex-col gap-5" id="notificacoes-loja">
        {!dados.ligado && (
          <Aviso tipo="info">
            O aviso &quot;Notificações da loja&quot; está desligado na lista acima: ligue-o e salve o WhatsApp para as
            mensagens saírem.
          </Aviso>
        )}
        <div>
          <p className="mb-2 text-[13.5px] font-semibold">Telefones que recebem (até 5)</p>
          <div className="flex flex-col gap-2">
            {telefones.map((t, i) => (
              <div key={i} className="flex max-w-sm gap-2">
                <input className="campo flex-1" placeholder="(47) 99999-9999" value={t} disabled={!podeEditar}
                       data-notif-telefone={i}
                       onChange={(e) => setTelefones(telefones.map((x, k) => (k === i ? e.target.value : x)))} />
                {podeEditar && telefones.length > 1 && (
                  <button type="button" className="btn btn-fantasma" aria-label="Tirar este telefone"
                          onClick={() => setTelefones(telefones.filter((_, k) => k !== i))}>✕</button>
                )}
              </div>
            ))}
            {podeEditar && telefones.length < 5 && (
              <button type="button" className="link-acao self-start text-[13.5px]" id="notif-mais-telefone"
                      onClick={() => setTelefones([...telefones, ""])}>+ outro telefone</button>
            )}
          </div>
        </div>
        {grupos.map(({ q, itens }) => (
          <div key={q}>
            <p className="mb-1 text-[13.5px] font-semibold">
              {q === "na hora" ? "Na hora em que acontece" : "Da central de alertas (quando o número aumenta)"}
            </p>
            <div className="grid gap-1 sm:grid-cols-2">
              {itens.map((o) => (
                <label key={o.tipo} className="flex items-center gap-2 py-1 text-[14px]">
                  <input type="checkbox" checked={tipos.has(o.tipo)} disabled={!podeEditar} data-notif-tipo={o.tipo}
                         onChange={(e) => marcar(o.tipo, e.target.checked)} />
                  {o.nome}
                </label>
              ))}
            </div>
          </div>
        ))}
        <p className="text-[12.5px] text-suave">
          <Etiqueta cor="neutro">dica</Etiqueta> Use &quot;Testar&quot; no aviso &quot;Notificações da loja&quot; para ver
          a mensagem chegar antes de ligar tudo.
        </p>
        <details id="notif-modelos">
          <summary className="cursor-pointer text-[13.5px]">Modelos na Meta (Utilidade, Português BR) — um por aviso</summary>
          <div className="grid-rolante mt-2">
            <table className="tabela">
              <thead><tr><th>Aviso</th><th>Modelo</th><th>Texto</th></tr></thead>
              <tbody>
                {dados.opcoes.map((o) => (
                  <tr key={o.tipo}>
                    <td>{o.nome}</td>
                    <td className="mono text-[12.5px]">{o.modelo}</td>
                    <td className="text-[12.5px]">{o.texto_do_modelo}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
        {podeEditar && (
          <div className="flex justify-end">
            <button className="btn btn-primario" id="notif-salvar" onClick={() => void salvar()} aria-busy={ocupado}
                    disabled={ocupado}>
              {ocupado ? "…" : "Salvar notificações"}
            </button>
          </div>
        )}
      </div>
    </Cartao>
  );
}
