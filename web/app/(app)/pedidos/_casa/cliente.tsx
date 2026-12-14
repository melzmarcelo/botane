"use client";

import { CANAIS, type Cliente } from "@/lib/orcamentos";

/**
 * Cliente, canal, retirada/entrega e o dia (215). No orçamento o dia é a data PRETENDIDA e pode ficar em branco;
 * no pedido digitado é obrigatório.
 */
export type ClienteEditado = Cliente & { ocasiao: string; dia: string; hora: string };

export default function EditorDeCliente({ c, aoMudar, comOcasiao, diaObrigatorio }: {
  c: ClienteEditado; aoMudar: (p: Partial<ClienteEditado>) => void; comOcasiao?: boolean; diaObrigatorio?: boolean;
}) {
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      <label><span className="rotulo-campo">Cliente</span>
        <input id="casa-nome" className="campo mt-1.5" value={c.nome} maxLength={120}
               onChange={(e) => aoMudar({ nome: e.target.value })} /></label>
      <label><span className="rotulo-campo">Telefone<span className="rotulo-opcional">opcional</span></span>
        <input id="casa-telefone" className="campo mono mt-1.5" inputMode="tel" placeholder="(47) 99910-5033"
               value={c.telefone} maxLength={20} onChange={(e) => aoMudar({ telefone: e.target.value })} /></label>
      {comOcasiao && (
        <label className="sm:col-span-2"><span className="rotulo-campo">Ocasião<span className="rotulo-opcional">opcional</span></span>
          <input id="casa-ocasiao" className="campo mt-1.5" placeholder="ex.: aniversário de 60 anos, café de reunião"
                 value={c.ocasiao} maxLength={160} onChange={(e) => aoMudar({ ocasiao: e.target.value })} /></label>
      )}
      <label><span className="rotulo-campo">Canal</span>
        <select id="casa-canal" className="campo mt-1.5" value={c.canal}
                onChange={(e) => aoMudar({ canal: e.target.value as Cliente["canal"] })}>
          {CANAIS.map((x) => <option key={x.v} value={x.v}>{x.r}</option>)}
        </select></label>
      <div>
        <span className="rotulo-campo">Como</span>
        <div className="mt-1.5 flex gap-2" role="radiogroup" aria-label="retirada ou entrega">
          {(["RETIRADA", "ENTREGA"] as const).map((m) => (
            <button key={m} type="button" role="radio" aria-checked={c.modo === m} data-modo={m}
                    className={`btn flex-1 ${c.modo === m ? "btn-primario" : "btn-secundario"}`}
                    onClick={() => aoMudar({ modo: m })}>{m === "RETIRADA" ? "Retirada" : "Entrega"}</button>
          ))}
        </div>
      </div>
      <div className="flex gap-2">
        <label className="flex-1"><span className="rotulo-campo">{c.modo === "ENTREGA" ? "Dia da entrega" : "Dia da retirada"}
          {!diaObrigatorio && <span className="rotulo-opcional">opcional</span>}</span>
          <input id="casa-dia" className="campo mono mt-1.5" type="date" value={c.dia}
                 onChange={(e) => aoMudar({ dia: e.target.value })} /></label>
        <label className="w-[120px]"><span className="rotulo-campo">Hora</span>
          <input id="casa-hora" className="campo mono mt-1.5" type="time" value={c.hora}
                 onChange={(e) => aoMudar({ hora: e.target.value })} /></label>
      </div>
      {c.modo === "ENTREGA" && (
        <label className="sm:col-span-2"><span className="rotulo-campo">Endereço de entrega</span>
          <input id="casa-endereco" className="campo mt-1.5" value={c.endereco} maxLength={300}
                 onChange={(e) => aoMudar({ endereco: e.target.value })} /></label>
      )}
    </div>
  );
}

/** "2026-12-18" + "17:00" → ISO local (o servidor guarda no fuso da casa). */
export const paraQuando = (c: ClienteEditado) => (c.dia ? `${c.dia}T${c.hora || "12:00"}:00` : null);

/** O ISO do servidor → dia e hora locais, para a edição. */
export function diaEHora(iso: string | null): { dia: string; hora: string } {
  if (!iso) return { dia: "", hora: "" };
  const d = new Date(iso);
  const p = (n: number) => String(n).padStart(2, "0");
  return { dia: `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`, hora: `${p(d.getHours())}:${p(d.getMinutes())}` };
}

export const CLIENTE_VAZIO: ClienteEditado = {
  nome: "", telefone: "", canal: "WHATSAPP", modo: "RETIRADA", endereco: "", ocasiao: "", dia: "", hora: "",
};
