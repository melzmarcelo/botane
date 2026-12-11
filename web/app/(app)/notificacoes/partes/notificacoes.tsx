"use client";

import { useEffect, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import { Aviso, Carregando, Cartao, Etiqueta, Modal } from "@/components/ui";
import { gravarNotificacoesDaLoja, obterNotificacoesDaLoja, type NotificacoesDaLoja } from "@/lib/whatsapp";

/**
 * Notificações da loja (184, 04/12/2026, pedido do dono): "notificações para o número da loja, para informar diversos
 * alertas que podemos configurar, tudo no mesmo modelo: reserva de mesa, gôndola, ordem de compra, transferências…"
 * Aqui: para quais telefones e e-mails vai e quais avisos. O liga/desliga do WhatsApp é o aviso "Notificações da
 * loja" em Números e avisos.
 * 🔑 201 (09/12/2026, pedido do dono): "a opção de enviar por e-mail também, com a configuração de cada notificação
 * para um e-mail configurável". Até 5 e-mails; cada aviso marcado escolhe quem recebe entre telefones E e-mails.
 * Um canal pode ficar todo apagado no aviso (só e-mail, ou só WhatsApp); os dois, não.
 * ⚠️ O e-mail não depende do aviso de WhatsApp estar ligado: estar na lista basta.
 * ⚠️ Os da central de alertas só avisam quando a quantidade AUMENTA (a gôndola que segue vazia não repete).
 * 🔑 206 (11/12/2026, pedido do dono): "enviar notificação em horario configuravel e distinatario configuravel sobre
 * reservas do dia, entregas do dia" — o grupo "No horário": cada um com a sua hora.
 * 🔑 207 (11/12/2026, pedido do dono): "colocar o nome vinculado ao contato para ficar mais facil. e o vinculo com quem
 * vai receber a mensagem esta ficando ruim. quando habilitado poderia ter um botãozinho de vinculo, abre uma tela popup
 * para selecionar quem vai receber. ai na tela principal so aparece na notificação quem vai receber".
 * Cada contato tem NOME; embaixo do aviso marcado só os nomes de quem recebe, e o botão "Quem recebe" abre a janela
 * com as caixinhas. ⚠️ A janela muda o rascunho: só grava no "Salvar notificações" (ela diz isso).
 */
const fone = (d: string) => (d.length === 11 ? `(${d.slice(0, 2)}) ${d.slice(2, 7)}-${d.slice(7)}`
  : d.length === 10 ? `(${d.slice(0, 2)}) ${d.slice(2, 6)}-${d.slice(6)}` : d);
const digitos = (t: string) => t.replace(/\D/g, "");
const caixa = (t: string) => t.trim().toLowerCase();
const pareceEmail = (t: string) => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(t);
type Rotas = Record<string, string[]>;
type Contato = { nome: string; valor: string };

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
  titulo: string; valores: Contato[]; max: number; placeholder: string; podeEditar: boolean; prefixo: string;
  aoMudar: (v: Contato[]) => void;
}) {
  const mudar = (i: number, campo: keyof Contato, v: string) =>
    aoMudar(valores.map((x, k) => (k === i ? { ...x, [campo]: v } : x)));
  return (
    <div>
      <p className="mb-2 text-[13.5px] font-semibold">{titulo}</p>
      <div className="flex flex-col gap-2">
        {valores.map((t, i) => (
          <div key={i} className={`grid gap-2 ${podeEditar && valores.length > 1 ? "grid-cols-[minmax(0,2fr)_minmax(0,3fr)_auto]" : "grid-cols-[minmax(0,2fr)_minmax(0,3fr)]"}`}>
            <input className="campo" placeholder="Nome" value={t.nome} disabled={!podeEditar}
                   maxLength={60} aria-label={`Nome do ${prefixo === "email" ? "e-mail" : "telefone"} ${i + 1}`}
                   data-notif-nome={`${prefixo}-${i}`} onChange={(e) => mudar(i, "nome", e.target.value)} />
            <input className="campo" placeholder={placeholder} value={t.valor} disabled={!podeEditar}
                   data-notif-campo={`${prefixo}-${i}`} {...(prefixo === "telefone" ? { "data-notif-telefone": i } : {})}
                   inputMode={prefixo === "email" ? "email" : "tel"}
                   onChange={(e) => mudar(i, "valor", e.target.value)} />
            {podeEditar && valores.length > 1 && (
              <button type="button" className="btn btn-fantasma" aria-label={`Tirar este ${prefixo}`}
                      onClick={() => aoMudar(valores.filter((_, k) => k !== i))}>✕</button>
            )}
          </div>
        ))}
        {podeEditar && valores.length < max && (
          <button type="button" className="link-acao self-start text-[13.5px]" id={`notif-mais-${prefixo}`}
                  onClick={() => aoMudar([...valores, { nome: "", valor: "" }])}>
            + outro {prefixo === "email" ? "e-mail" : "telefone"}
          </button>
        )}
      </div>
    </div>
  );
}

/** A janela do "Quem recebe": as caixinhas de cada telefone e e-mail para UM aviso. */
function JanelaQuemRecebe({ aviso, fones, emails, nomes, destinos, destinosEmail, podeEditar, aoMudar, aoFechar }: {
  aviso: { tipo: string; nome: string }; fones: string[]; emails: string[]; nomes: Record<string, string>;
  destinos: Rotas; destinosEmail: Rotas; podeEditar: boolean;
  aoMudar: (d: Rotas, de: Rotas) => void; aoFechar: () => void;
}) {
  const recebeFone = (d: string) => !destinos[aviso.tipo] || destinos[aviso.tipo].includes(d);
  const recebeEmail = (e: string) => !destinosEmail[aviso.tipo] || destinosEmail[aviso.tipo].includes(e);
  const ninguem = !fones.some(recebeFone) && !emails.some(recebeEmail);
  const todos = () => {
    const d = { ...destinos }; delete d[aviso.tipo];
    const de = { ...destinosEmail }; delete de[aviso.tipo];
    aoMudar(d, de);
  };
  const nenhum = () => aoMudar({ ...destinos, [aviso.tipo]: [] }, { ...destinosEmail, [aviso.tipo]: [] });
  const linha = (valor: string, rotulo: string, marcado: boolean, aoTrocar: () => void) => (
    <label key={valor} className="flex items-center gap-3 rounded-[var(--raio)] px-2 py-2 hover:bg-superficie2">
      <input type="checkbox" checked={marcado} disabled={!podeEditar} onChange={aoTrocar} data-notif-escolha={valor} />
      <span className="flex flex-col">
        <span className="text-[14px] font-medium">{nomes[valor] || rotulo}</span>
        {nomes[valor] && <span className="text-[12.5px] text-suave">{rotulo}</span>}
      </span>
    </label>
  );
  return (
    <Modal titulo={`Quem recebe: ${aviso.nome}`} largura="480px" aoFechar={aoFechar}
           descricao="Marque quem recebe este aviso. Depois, salve as notificações para gravar."
           rodape={
             <div className="flex items-center justify-between gap-2">
               {podeEditar ? (
                 <div className="flex gap-3 text-[13.5px]">
                   <button type="button" className="link-acao" id="notif-quem-todos" onClick={todos}>Marcar todos</button>
                   <button type="button" className="link-acao" id="notif-quem-nenhum" onClick={nenhum}>Desmarcar todos</button>
                 </div>
               ) : <span />}
               <button type="button" className="btn btn-primario" id="notif-quem-pronto" onClick={aoFechar}>Pronto</button>
             </div>
           }>
      <div className="flex flex-col gap-4" id="notif-quem-recebe" data-notif-janela={aviso.tipo}>
        {ninguem && <Aviso tipo="erro">Ninguém recebe este aviso: marque ao menos um contato, ou desmarque o aviso.</Aviso>}
        {fones.length > 0 && (
          <div>
            <p className="mb-1 text-[13px] font-semibold text-suave">WhatsApp</p>
            {fones.map((d) => (
              linha(d, fone(d), recebeFone(d), () => aoMudar(alternar(destinos, aviso.tipo, d, fones), destinosEmail))
            ))}
          </div>
        )}
        {emails.length > 0 && (
          <div>
            <p className="mb-1 text-[13px] font-semibold text-suave">E-mail</p>
            {emails.map((e) => (
              linha(e, e, recebeEmail(e), () => aoMudar(destinos, alternar(destinosEmail, aviso.tipo, e, emails)))
            ))}
          </div>
        )}
      </div>
    </Modal>
  );
}

export default function NotificacoesDaLojaCartao({ idLoja, podeEditar }: { idLoja: number; podeEditar: boolean }) {
  const aviso = useAviso();
  const [dados, setDados] = useState<NotificacoesDaLoja | null>(null);
  const [telefones, setTelefones] = useState<Contato[]>([]);
  const [emails, setEmails] = useState<Contato[]>([]);
  const [tipos, setTipos] = useState<Set<string>>(new Set());
  // 187/201: para cada tipo, os telefones (só dígitos) e os e-mails que recebem. Ausente = todos.
  const [destinos, setDestinos] = useState<Rotas>({});
  const [destinosEmail, setDestinosEmail] = useState<Rotas>({});
  const [horarios, setHorarios] = useState<Record<string, string>>({});
  const [vinculando, setVinculando] = useState<{ tipo: string; nome: string } | null>(null);
  const [erro, setErro] = useState("");
  const [ocupado, setOcupado] = useState(false);

  function montar(d: NotificacoesDaLoja) {
    setDados(d);
    const nomes = d.nomes ?? {};
    setTelefones(d.telefones.length ? d.telefones.map((t) => ({ nome: nomes[t] ?? "", valor: fone(t) }))
      : [{ nome: "", valor: "" }]);
    setEmails(d.emails?.length ? d.emails.map((e) => ({ nome: nomes[e] ?? "", valor: e })) : [{ nome: "", valor: "" }]);
    setTipos(new Set(d.tipos));
    setDestinos(d.destinos ?? {});
    setDestinosEmail(d.destinos_email ?? {});
    setHorarios(d.horarios ?? {});
  }

  const fonesValidos = [...new Set(telefones.map((t) => digitos(t.valor)).filter((d) => d.length >= 10))];
  const emailsValidos = [...new Set(emails.map((t) => caixa(t.valor)).filter(pareceEmail))];
  const contatos = fonesValidos.length + emailsValidos.length;
  // O nome de cada contato, pela chave limpa (a mesma que o servidor guarda).
  const nomes: Record<string, string> = Object.fromEntries([
    ...telefones.map((t) => [digitos(t.valor), t.nome.trim()]),
    ...emails.map((t) => [caixa(t.valor), t.nome.trim()]),
  ].filter(([k, n]) => k && n));

  useEffect(() => {
    obterNotificacoesDaLoja(idLoja).then(montar)
      .catch((e) => setErro(e instanceof Error ? e.message : "Falha ao carregar as notificações"));
  }, [idLoja]);

  async function salvar() {
    setOcupado(true);
    try {
      const r = await gravarNotificacoesDaLoja(idLoja, {
        telefones: telefones.map((t) => t.valor).filter((t) => t.trim()), tipos: [...tipos],
        emails: emails.map((t) => t.valor).filter((t) => t.trim()),
        destinos: limparRotas(destinos, tipos, fonesValidos),
        destinos_email: limparRotas(destinosEmail, tipos, emailsValidos),
        horarios, nomes,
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

  /** Os nomes de quem recebe o aviso (o número, para quem ficou sem nome). */
  function quemRecebe(tipo: string): { chave: string; rotulo: string }[] {
    const f = fonesValidos.filter((d) => !destinos[tipo] || destinos[tipo].includes(d));
    const e = emailsValidos.filter((x) => !destinosEmail[tipo] || destinosEmail[tipo].includes(x));
    return [...f.map((d) => ({ chave: d, rotulo: nomes[d] || fone(d) })),
            ...e.map((x) => ({ chave: x, rotulo: nomes[x] || x }))];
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
        <div className="grid gap-5 lg:grid-cols-2">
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
            <div className="grid gap-1 sm:grid-cols-2">
              {itens.map((o) => {
                const recebem = tipos.has(o.tipo) ? quemRecebe(o.tipo) : [];
                return (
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
                    {/* 207: embaixo do aviso, só QUEM recebe; trocar é pelo botão, na janela. */}
                    {tipos.has(o.tipo) && contatos > 0 && (
                      <div className="ml-6 mt-1 flex flex-wrap items-center gap-1 text-[12.5px]" data-notif-destinos={o.tipo}>
                        <span className="text-suave">recebe:</span>
                        {recebem.length
                          ? recebem.map((r) => (
                              <span key={r.chave} data-notif-recebe={r.chave}
                                    className="rounded-full bg-[var(--color-erva)]/10 px-2 py-0.5 text-tinta">{r.rotulo}</span>
                            ))
                          : <span className="text-erro">ninguém</span>}
                        {contatos > 1 && (
                          <button type="button" className="link-acao ml-1" data-notif-vincular={o.tipo}
                                  aria-label={`Escolher quem recebe: ${o.nome}`}
                                  onClick={() => setVinculando({ tipo: o.tipo, nome: o.nome })}>
                            🔗 {podeEditar ? "quem recebe" : "ver"}
                          </button>
                        )}
                      </div>
                    )}
                  </div>
                );
              })}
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
      {vinculando && (
        <JanelaQuemRecebe aviso={vinculando} fones={fonesValidos} emails={emailsValidos} nomes={nomes}
                          destinos={destinos} destinosEmail={destinosEmail} podeEditar={podeEditar}
                          aoMudar={(d, de) => { setDestinos(d); setDestinosEmail(de); }}
                          aoFechar={() => setVinculando(null)} />
      )}
    </Cartao>
  );
}
