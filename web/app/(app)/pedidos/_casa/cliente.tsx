"use client";

import { useEffect, useRef, useState } from "react";

import { CANAIS, buscarClientes, type Cliente, type ClienteDaBase } from "@/lib/orcamentos";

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
      <CampoCliente c={c} aoMudar={aoMudar} />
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

/** O telefone guardado só com dígitos → "(47) 99910-5033". */
function foneBonito(d: string) {
  if (d.length === 11) return `(${d.slice(0, 2)}) ${d.slice(2, 7)}-${d.slice(7)}`;
  if (d.length === 10) return `(${d.slice(0, 2)}) ${d.slice(2, 6)}-${d.slice(6)}`;
  return d;
}

/**
 * 🔑 (15/12/2026, pedido do dono) "O cliente no orçamento e pedido pode ser uma descrição livre ou um cliente já
 * cadastrado na base — as duas ações em um mesmo campo". Digita-se à vontade (vale como nome livre); a partir de 2
 * letras (ou 4 dígitos do telefone) aparece a lista da base, e escolher alguém liga o cadastro e traz o telefone.
 * Mexer no nome depois desliga o cadastro (volta a ser livre). Setas + Enter escolhem; Esc fecha.
 */
function CampoCliente({ c, aoMudar }: { c: ClienteEditado; aoMudar: (p: Partial<ClienteEditado>) => void }) {
  const [lista, setLista] = useState<ClienteDaBase[]>([]);
  const [aberta, setAberta] = useState(false);
  const [foco, setFoco] = useState(-1);
  const ultimo = useRef(0);
  const ligado = !!c.id_cliente;

  useEffect(() => {
    if (ligado || c.nome.trim().length < 2) { setLista([]); return; }
    const n = ++ultimo.current;
    const t = setTimeout(() => {
      buscarClientes(c.nome.trim()).then((r) => { if (n === ultimo.current) { setLista(r); setFoco(-1); } })
        .catch(() => setLista([]));
    }, 300);
    return () => clearTimeout(t);
  }, [c.nome, ligado]);

  function escolher(x: ClienteDaBase) {
    aoMudar({ id_cliente: x.id, nome: x.nome, telefone: foneBonito(x.telefone) });
    setAberta(false);
    setLista([]);
  }

  return (
    <div className="relative">
      <label htmlFor="casa-nome" className="rotulo-campo">Cliente
        <span className="rotulo-opcional">digite o nome, ou escolha da base</span></label>
      <div className="relative mt-1.5">
        <input id="casa-nome" className={`campo ${ligado ? "pr-28" : ""}`} value={c.nome} maxLength={120} autoComplete="off"
               role="combobox" aria-expanded={aberta && lista.length > 0} aria-controls="casa-nome-lista"
               onChange={(e) => { aoMudar({ nome: e.target.value, ...(ligado ? { id_cliente: null } : {}) }); setAberta(true); }}
               onFocus={() => setAberta(true)}
               onBlur={() => setTimeout(() => setAberta(false), 150)}
               onKeyDown={(e) => {
                 if (!aberta || !lista.length) return;
                 if (e.key === "ArrowDown") { e.preventDefault(); setFoco((f) => Math.min(f + 1, lista.length - 1)); }
                 else if (e.key === "ArrowUp") { e.preventDefault(); setFoco((f) => Math.max(f - 1, 0)); }
                 else if (e.key === "Enter" && foco >= 0) { e.preventDefault(); escolher(lista[foco]); }
                 else if (e.key === "Escape") setAberta(false);
               }} />
        {ligado && (
          <span className="absolute inset-y-0 right-2 flex items-center gap-1 text-[12px]" id="casa-cliente-ligado">
            <span className="rounded bg-erva/15 px-1.5 py-0.5 text-erva">da base</span>
            <button type="button" className="link-acao" title="usar como nome livre"
                    onClick={() => aoMudar({ id_cliente: null })}>desligar</button>
          </span>
        )}
      </div>
      {aberta && !ligado && lista.length > 0 && (
        <ul id="casa-nome-lista" role="listbox"
            className="absolute z-20 mt-1 max-h-72 w-full overflow-auto rounded-lg border border-linha bg-superficie shadow-lg">
          {lista.map((x, k) => (
            <li key={x.id} role="option" aria-selected={k === foco} data-cliente={x.id}
                className={`cursor-pointer px-3 py-2 text-[14px] ${k === foco ? "bg-superficie2" : "hover:bg-superficie2"}`}
                onMouseDown={(e) => { e.preventDefault(); escolher(x); }}>
              <span className="font-semibold">{x.nome}</span>
              <span className="mono ml-2 text-[12.5px] text-suave">{foneBonito(x.telefone)}</span>
              {x.cidade && <span className="ml-2 text-[12.5px] text-suave">{x.cidade}</span>}
            </li>
          ))}
          <li className="border-t border-linha px-3 py-1.5 text-[12.5px] text-suave">
            Não é nenhum destes? Continue digitando — vale como nome livre.
          </li>
        </ul>
      )}
    </div>
  );
}
