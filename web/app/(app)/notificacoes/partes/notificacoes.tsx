"use client";

import { useEffect, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import { Aviso, Carregando, Cartao, Etiqueta } from "@/components/ui";
import { gravarNotificacoesDaLoja, obterNotificacoesDaLoja, type NotificacoesDaLoja } from "@/lib/whatsapp";

/**
 * Notificações da loja (184, 04/12/2026, pedido do dono): "notificações para o número da loja, para informar diversos
 * alertas que podemos configurar, tudo no mesmo modelo: reserva de mesa, gôndola, ordem de compra, transferências…"
 * Aqui: para quais telefones e e-mails vai e quais avisos. O liga/desliga do WhatsApp é o aviso "Notificações da
 * loja" em Números e avisos.
 * 🔑 201 (09/12/2026, pedido do dono): "a opção de enviar por e-mail também, com a configuração de cada notificação
 * para um e-mail configurável". Até 5 e-mails; cada aviso marcado escolhe quem recebe entre telefones E e-mails
 * (aceso = recebe). Um canal pode ficar todo apagado no aviso (só e-mail, ou só WhatsApp); os dois, não.
 * ⚠️ O e-mail não depende do aviso de WhatsApp estar ligado: estar na lista basta.
 * ⚠️ Os da central de alertas só avisam quando a quantidade AUMENTA (a gôndola que segue vazia não repete).
 * 🔑 206 (11/12/2026, pedido do dono): "enviar notificação em horario configuravel e distinatario configuravel sobre
 * reservas do dia, entregas do dia" — o grupo "No horário": cada um com a sua hora; quem recebe, pelos mesmos botões.
 */
const fone = (d: string) => (d.length === 11 ? `(${d.slice(0, 2)}) ${d.slice(2, 7)}-${d.slice(7)}`
  : d.length === 10 ? `(${d.slice(0, 2)}) ${d.slice(2, 6)}-${d.slice(6)}` : d);
const digitos = (t: string) => t.replace(/\D/g, "");
const caixa = (t: string) => t.trim().toLowerCase();
const pareceEmail = (t: string) => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(t);
type Rotas = Record<string, string[]>;

/** Ausente = todos; lista (até vazia) = só esses. Voltar a "todos" apaga a entrada. */
function alternar(rotas: Rotas, tipo: string, valor: string, todos: string[]): Rotas {
  const atual = rotas[tipo] ?? todos;
  const novo = atual.includes(valor) ? atual.filter((x) => x !== valor) : [...atual, valor];
  const n = { ...rotas };
  if (novo.length === todos.length && todos.every((t) => novo.includes(t))) delete n[tipo]; else n[tipo] = novo;
  return n;
}

/** Só os tipos marcados, e só o que continua na lista; "todos" não precisa ir. */
function limparRotas(rotas: Rotas, tipos: Set<string>, todos: string[]): Rotas {
  return Object.fromEntries(Object.entries(rotas)
    .filter(([tipo]) => tipos.has(tipo))
    .map(([tipo, vs]) => [tipo, vs.filter((v) => todos.includes(v))] as [string, string[]])
    .filter(([, vs]) => vs.length < todos.length));
}

function ListaDeContatos({ titulo, valores, max, placeholder, podeEditar, prefixo, aoMudar }: {
  titulo: string; valores: string[]; max: number; placeholder: string; podeEditar: boolean; prefixo: string;
  aoMudar: (v: string[]) => void;
}) {
  return (
    <div>
      <p className="mb-2 text-[13.5px] font-semibold">{titulo}</p>
      <div className="flex flex-col gap-2">
        {valores.map((t, i) => (
          <div key={i} className="flex max-w-sm gap-2">
            <input className="campo flex-1" placeholder={placeholder} value={t} disabled={!podeEditar}
                   data-notif-campo={`${prefixo}-${i}`} {...(prefixo === "telefone" ? { "data-notif-telefone": i } : {})}
                   inputMode={prefixo === "email" ? "email" : "tel"}
                   onChange={(e) => aoMudar(valores.map((x, k) => (k === i ? e.target.value : x)))} />
            {podeEditar && valores.length > 1 && (
              <button type="button" className="btn btn-fantasma" aria-label={`Tirar este ${prefixo}`}
                      onClick={() => aoMudar(valores.filter((_, k) => k !== i))}>✕</button>
            )}
          </div>
        ))}
        {podeEditar && valores.length < max && (
          <button type="button" className="link-acao self-start text-[13.5px]" id={`notif-mais-${prefixo}`}
                  onClick={() => aoMudar([...valores, ""])}>+ outro {prefixo === "email" ? "e-mail" : "telefone"}</button>
        )}
      </div>
    </div>
  );
}

function Chip({ aceso, rotulo, podeEditar, onClick, ...dados }: {
  aceso: boolean; rotulo: string; podeEditar: boolean; onClick: () => void; [k: `data-${string}`]: string;
}) {
  return (
    <button type="button" disabled={!podeEditar} aria-pressed={aceso} onClick={onClick} {...dados}
            className={`rounded-full border px-2 py-0.5 text-[12px] ${aceso
              ? "border-[var(--color-erva)] bg-[var(--color-erva)]/10 text-tinta"
              : "border-[var(--color-linha)] text-suave line-through"}`}>
      {rotulo}
    </button>
  );
}

export default function NotificacoesDaLojaCartao({ idLoja, podeEditar }: { idLoja: number; podeEditar: boolean }) {
  const aviso = useAviso();
  const [dados, setDados] = useState<NotificacoesDaLoja | null>(null);
  const [telefones, setTelefones] = useState<string[]>([]);
  const [emails, setEmails] = useState<string[]>([]);
  const [tipos, setTipos] = useState<Set<string>>(new Set());
  // 187/201: para cada tipo, os telefones (só dígitos) e os e-mails que recebem. Ausente = todos.
  const [destinos, setDestinos] = useState<Rotas>({});
  const [destinosEmail, setDestinosEmail] = useState<Rotas>({});
  const [horarios, setHorarios] = useState<Record<string, string>>({});
  const [erro, setErro] = useState("");
  const [ocupado, setOcupado] = useState(false);

  function montar(d: NotificacoesDaLoja) {
    setDados(d);
    setTelefones(d.telefones.length ? d.telefones.map(fone) : [""]);
    setEmails(d.emails?.length ? d.emails : [""]);
    setTipos(new Set(d.tipos));
    setDestinos(d.destinos ?? {});
    setDestinosEmail(d.destinos_email ?? {});
    setHorarios(d.horarios ?? {});
  }

  const fonesValidos = [...new Set(telefones.map(digitos).filter((d) => d.length >= 10))];
  const emailsValidos = [...new Set(emails.map(caixa).filter(pareceEmail))];
  const contatos = fonesValidos.length + emailsValidos.length;

  useEffect(() => {
    obterNotificacoesDaLoja(idLoja).then(montar)
      .catch((e) => setErro(e instanceof Error ? e.message : "Falha ao carregar as notificações"));
  }, [idLoja]);

  async function salvar() {
    setOcupado(true);
    try {
      const r = await gravarNotificacoesDaLoja(idLoja, {
        telefones: telefones.filter((t) => t.trim()), tipos: [...tipos], emails: emails.filter((t) => t.trim()),
        destinos: limparRotas(destinos, tipos, fonesValidos),
        destinos_email: limparRotas(destinosEmail, tipos, emailsValidos),
        horarios,
      });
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

  const grupos = (["no horário", "na hora", "central de alertas"] as const)
    .map((q) => ({ q, itens: dados.opcoes.filter((o) => o.quando === q) }))
    .filter((g) => g.itens.length);

  return (
    <Cartao titulo="Notificações da loja"
            descricao="Avisos para a equipe, por WhatsApp e por e-mail. No WhatsApp, cada aviso sai pelo seu modelo aprovado na Meta (lista no fim do cartão).">
      <div className="flex flex-col gap-5" id="notificacoes-loja">
        {!dados.ligado && fonesValidos.length > 0 && (
          <Aviso tipo="info">
            O aviso &quot;Notificações da loja&quot; está desligado em Números e avisos: ligue-o e salve o WhatsApp para as
            mensagens de WhatsApp saírem. Os e-mails saem do mesmo jeito.
          </Aviso>
        )}
        {!dados.email_real && emailsValidos.length > 0 && (
          <Aviso tipo="info">
            O e-mail do sistema está em modo simulado (Integrações ▸ E-mail): os e-mails ficam só registrados em Envios,
            sem sair de verdade.
          </Aviso>
        )}
        <div className="grid gap-5 sm:grid-cols-2">
          <ListaDeContatos titulo="Telefones que recebem no WhatsApp (até 5)" valores={telefones} max={5}
                           placeholder="(47) 99999-9999" podeEditar={podeEditar} prefixo="telefone" aoMudar={setTelefones} />
          <ListaDeContatos titulo="E-mails que recebem (até 5)" valores={emails} max={5}
                           placeholder="gerencia@exemplo.com.br" podeEditar={podeEditar} prefixo="email" aoMudar={setEmails} />
        </div>
        {grupos.map(({ q, itens }) => (
          <div key={q}>
            <p className="mb-1 text-[13.5px] font-semibold">
              {q === "na hora" ? "Na hora em que acontece"
                : q === "no horário" ? "Resumo do dia, no horário escolhido (dia sem nada não manda mensagem)"
                  : "Da central de alertas (quando o número aumenta)"}
            </p>
            {q === "no horário" && contatos > 1 && (
              <p className="mb-1 text-[12.5px] text-suave">
                Toque nos telefones e e-mails embaixo de cada aviso para escolher quem recebe (riscado = não recebe).
              </p>
            )}
            <div className="grid gap-1 sm:grid-cols-2">
              {itens.map((o) => (
                <div key={o.tipo} className="py-1">
                  <label className="flex items-center gap-2 text-[14px]">
                    <input type="checkbox" checked={tipos.has(o.tipo)} disabled={!podeEditar} data-notif-tipo={o.tipo}
                           onChange={(e) => marcar(o.tipo, e.target.checked)} />
                    {o.nome}
                  </label>
                  {q === "no horário" && tipos.has(o.tipo) && (
                    <label className="ml-6 mt-1 flex items-center gap-2 text-[13px] text-suave">
                      enviar às
                      <input type="time" className="campo py-0.5" style={{ width: "auto" }} disabled={!podeEditar}
                             data-notif-horario={o.tipo} value={horarios[o.tipo] ?? "08:00"}
                             onChange={(e) => setHorarios({ ...horarios, [o.tipo]: e.target.value || "08:00" })} />
                    </label>
                  )}
                  {/* Com mais de um contato, cada aviso escolhe para quais vai (todos, se nada mudar). */}
                  {tipos.has(o.tipo) && contatos > 1 && (
                    <div className="ml-6 mt-1 flex flex-wrap gap-1" data-notif-destinos={o.tipo}>
                      {fonesValidos.map((d) => (
                        <Chip key={d} aceso={!destinos[o.tipo] || destinos[o.tipo].includes(d)} rotulo={fone(d)}
                              podeEditar={podeEditar} data-notif-destino={d}
                              onClick={() => setDestinos(alternar(destinos, o.tipo, d, fonesValidos))} />
                      ))}
                      {emailsValidos.map((e) => (
                        <Chip key={e} aceso={!destinosEmail[o.tipo] || destinosEmail[o.tipo].includes(e)} rotulo={e}
                              podeEditar={podeEditar} data-notif-destino-email={e}
                              onClick={() => setDestinosEmail(alternar(destinosEmail, o.tipo, e, emailsValidos))} />
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>
        ))}
        <p className="text-[12.5px] text-suave">
          <Etiqueta cor="neutro">dica</Etiqueta> Use &quot;Testar&quot; no aviso &quot;Notificações da loja&quot; para ver
          a mensagem de WhatsApp chegar antes de ligar tudo. O e-mail usa o mesmo texto do modelo.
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
