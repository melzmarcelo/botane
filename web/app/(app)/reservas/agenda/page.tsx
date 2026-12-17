"use client";

import { useCallback, useEffect, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import { Aviso, Campo, Carregando, Cartao, Confirmacao, Etiqueta } from "@/components/ui";
import { useEstadoNaUrl } from "@/lib/estado-na-url";
import { agendaDoDia, mudarStatus, type Agenda, type Reserva } from "@/lib/reservas";
import EscolhaDeLojas from "@/components/escolha-de-lojas";
import { useSessao } from "@/lib/sessao";
import ExplicaTela from "@/components/explica-tela";
import BotaoExportar from "@/components/exportar";

import CalendarioDoMes, { maiuscula, mesDe } from "./calendario";
import DetalheDaReserva from "./detalhe";
import ExcecaoDoDia from "./excecao";
import { NovaReserva, Remarcar } from "./formularios";
import LinhaDoTempo from "./linha-do-tempo";
import DiaComDetalhe from "./dia-com-detalhe";
import { ADIANTE, COR, ROTULO, podeAlterar } from "./status";

/**
 * A agenda — o mês no calendário, o dia por horário, e cada reserva.
 *
 * 🔑 **Pedido do dono (24/09/2026):** *"na agenda de reservas, ter uma visão de
 * calendário, onde o usuário pode ter uma visão geral do que está reservado, e aí
 * clicar no dia, dá uma visão mais macro daquele dia, e aí pode visualizar a
 * reserva."* Três níveis: `visao=mes` (o calendário), `visao=dia` com a linha
 * do tempo (ou a lista, que era a tela de antes), e o detalhe da reserva.
 * ⚠️ **Tudo no ENDEREÇO** (`useEstadoNaUrl`): o F5 e o voltar do navegador
 * devolvem a pessoa ao mês e ao dia em que ela estava.
 *
 * 🔑 **Quem decide se cabe é o SERVIDOR**, sempre. A lista de horários vem de
 * `/reservas/disponibilidade`, que roda a mesma regra que a gravação vai rodar.
 *
 * ⚠️ **A reserva não se apaga: muda de status.** Cancelada é um fato, e sumir
 * com a linha levaria junto a resposta para "por que a mesa ficou vazia naquele
 * sábado".
 */

/** A data de HOJE no relógio de quem usa. ⚠️ Era `toISOString()`, que é UTC: das
 *  21h à meia-noite a agenda abria no dia seguinte. */
/** "2026-12-20" mais N dias, no calendário (meio-dia evita o pulo do horário de verão). */
const somarDias = (iso: string, n: number) => {
  const d = new Date(`${iso}T12:00`);
  d.setDate(d.getDate() + n);
  return `${mesDe(d)}-${String(d.getDate()).padStart(2, "0")}`;
};

const hoje = () => {
  const d = new Date();
  return `${mesDe(d)}-${String(d.getDate()).padStart(2, "0")}`;
};

export default function AgendaDoDia() {
  const { pode, eu, unidade } = useSessao();
  const aviso = useAviso();
  const [visao, setVisao] = useEstadoNaUrl<string>("visao", "mes", { atraso: 0 });
  const [mes, setMes] = useEstadoNaUrl<string>("mes", mesDe(new Date()), { atraso: 0 });
  const [dia, setDia] = useEstadoNaUrl<string>("dia", hoje(), { atraso: 0 });
  // 🔑 1.5.02: o padrão é o dia do protótipo (lista por turno + detalhe ao lado); linha do tempo e lista seguem a um clique.
  const [modo, setModo] = useEstadoNaUrl<string>("modo", "dia", { atraso: 0 });
  // 🔑 (09/12/2026, pedido do dono) A agenda de OUTRA loja, SÓ PARA VER: marcar, alterar, mudar a situação e a
  // exceção do dia ficam na loja do seletor (a API grava sempre nela). Sem "rede": a agenda é de uma loja só.
  const [lojas, setLojas] = useEstadoNaUrl<string>("lojas", "", { atraso: 0 });
  const outra = !!lojas && lojas !== String(unidade);
  const nomeDaOutra = outra ? (eu?.unidades ?? []).find((u) => String(u.id) === lojas) : undefined;
  const [agenda, setAgenda] = useState<Agenda | null>(null);
  const [erro, setErro] = useState("");
  const [ocupado, setOcupado] = useState(false);
  const [marcando, setMarcando] = useState(false);
  /** A janela de exceção do dia (horário especial ou fechado). */
  const [excecao, setExcecao] = useState(false);
  /** A reserva aberta no detalhe — pelo ID, para sobreviver ao recarregar. */
  const [aberta, setAberta] = useState<number | null>(null);

  const carregar = useCallback(async () => {
    if (visao !== "dia") return;
    try {
      setAgenda(await agendaDoDia(dia, outra ? lojas : ""));
      setErro("");
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Falha ao carregar a agenda");
    }
  }, [dia, visao, lojas, outra]);

  useEffect(() => {
    void carregar();
  }, [carregar]);

  /** O que ainda precisa de confirmação antes de acontecer.
   *
   * ⚠️ **Nunca `window.confirm`.** É a caixa do NAVEGADOR: fonte de sistema,
   * botão em inglês e nenhuma chance de explicar o que a ação faz. */
  const [confirmar, setConfirmar] = useState<
    { r: Reserva; para: string; rotulo: string } | null
  >(null);
  /** A reserva que está sendo passada para outro dia, hora ou tamanho. */
  const [remarcando, setRemarcando] = useState<Reserva | null>(null);

  async function mudar(r: Reserva, para: string, rotulo: string) {
    // 🔑 Só o que não se desfaz pergunta. "Chegou" e "encerrar" são passos
    // normais do atendimento: pedir confirmação neles ensinaria a clicar em
    // "sim" sem ler, e aí a pergunta que importa também passaria batida.
    if ((para === "CANCELADA" || para === "NAO_COMPARECEU") && !confirmar) {
      setConfirmar({ r, para, rotulo });
      return;
    }
    setConfirmar(null);
    setOcupado(true);
    try {
      const resposta = await mudarStatus(r.id, para);
      aviso.sucesso(resposta.message);
      await carregar();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível mudar o status");
      await carregar();
    } finally {
      setOcupado(false);
    }
  }

  const abrirDia = (d: string) => {
    setDia(d);
    setMes(d.slice(0, 7));
    setVisao("dia");
  };

  // ------------------------------------------------------------------ o mês
  if (visao !== "dia") {
    return (
      <div className="flex flex-col gap-5">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h1 className="titulo">Agenda</h1>
            <ExplicaTela>
              O mês de relance: quantas reservas e pessoas em cada dia, e o que ainda aguarda
              confirmação. Clique num dia para ver os horários.
            </ExplicaTela>
          </div>
          <div className="flex flex-wrap gap-2">
            <button className="btn btn-secundario" onClick={() => setMes(mesDe(new Date()))}>
              este mês
            </button>
            <button className="btn btn-primario" onClick={() => abrirDia(hoje())}>
              Abrir hoje
            </button>
          </div>
        </div>
        <EscolhaDeLojas valor={outra ? lojas : ""} aoMudar={setLojas} comRede={false} />
        {outra && <AvisoSoVer nome={nomeDaOutra?.apelido ?? nomeDaOutra?.nome} />}
        <CalendarioDoMes mes={mes} hoje={hoje()} aoMudarMes={setMes} aoEscolherDia={abrirDia}
                         lojas={outra ? lojas : ""} />
      </div>
    );
  }

  // ------------------------------------------------------------------- o dia
  if (erro) return <Aviso tipo="erro">{erro}</Aviso>;
  if (!agenda) return <Carregando />;

  const podeEditar = pode("reservas.editar") && !outra;
  const reservaAberta = agenda.reservas.find((r) => r.id === aberta) ?? null;
  const nomeDoDia = maiuscula(new Date(`${dia}T12:00`).toLocaleDateString("pt-BR", {
    weekday: "long", day: "2-digit", month: "long",
  }));

  const abas = (
    <div className="flex gap-1" role="tablist" aria-label="como ver o dia">
      {[
        { v: "dia", r: "Do dia" },
        { v: "tempo", r: "Linha do tempo" },
        { v: "lista", r: "Lista" },
      ].map((o) => (
        <button
          key={o.v}
          type="button"
          role="tab"
          aria-selected={modo === o.v}
          className={`btn ${modo === o.v ? "btn-primario" : "btn-secundario"} px-3 py-1 text-[13px]`}
          onClick={() => setModo(o.v)}
        >
          {o.r}
        </button>
      ))}
    </div>
  );

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          {/* 🔑 A volta ao calendário cai no MÊS deste dia, não no de hoje. */}
          <button
            type="button"
            className="link-voltar mb-2"
            id="agenda-volta-calendario"
            onClick={() => {
              setMes(dia.slice(0, 7));
              setVisao("mes");
            }}
          >
            Volta para o calendário
          </button>
          <p className="text-[13px] text-suave">Reservas · {nomeDaOutra?.apelido ?? nomeDaOutra?.nome ?? (eu?.unidades ?? []).find((u) => u.id === unidade)?.apelido ?? "agenda do dia"}</p>
          <h1 className="font-titulo text-[30px] font-medium leading-[1.1] tracking-[-0.015em] sm:text-[36px]">{nomeDoDia}</h1>
        </div>
        <div className="flex flex-wrap items-end gap-2">
          {/* 🔑 1.5.02 (protótipo): ‹ Hoje › num grupo só. */}
          <div className="flex overflow-hidden rounded-xl border border-[#e0d9cb] bg-superficie" role="group" aria-label="trocar de dia">
            <button type="button" aria-label="Dia anterior" className="h-[42px] w-11 hover:bg-superficie2"
                    onClick={() => setDia(somarDias(dia, -1))}>‹</button>
            <button type="button" className="h-[42px] border-x border-[#e0d9cb] px-3.5 text-[14px] font-semibold hover:bg-superficie2"
                    onClick={() => setDia(hoje())}>Hoje</button>
            <button type="button" aria-label="Próximo dia" className="h-[42px] w-11 hover:bg-superficie2"
                    onClick={() => setDia(somarDias(dia, 1))}>›</button>
          </div>
          <Campo rotulo="Dia">
            <input
              className="campo mono"
              type="date"
              aria-label="dia da agenda"
              value={dia}
              onChange={(e) => setDia(e.target.value || hoje())}
            />
          </Campo>
          {/* 🔑 A folha da recepção (23/10/2026): o dia que está na tela. */}
          <BotaoExportar relatorio="reservas-dia" rotulo="Reservas do dia (PDF)"
                         iniciais={{ data: dia, ...(outra ? { lojas } : {}) }} formatoPadrao="pdf" />
          {pode("reservas.configurar") && !outra && (
            <button className="btn btn-secundario" onClick={() => setExcecao(true)}>
              Exceção do dia
            </button>
          )}
          {podeEditar && agenda.aberta && !agenda.bloqueio && (
            <button className="btn btn-primario" onClick={() => setMarcando((v) => !v)}>
              Nova reserva
            </button>
          )}
        </div>
      </div>

      <EscolhaDeLojas valor={outra ? lojas : ""} aoMudar={setLojas} comRede={false} />
      {outra && <AvisoSoVer nome={nomeDaOutra?.apelido ?? nomeDaOutra?.nome} />}

      {agenda.bloqueio && (
        <Aviso tipo="erro">
          A casa não recebe neste dia: <b>{agenda.bloqueio}</b>. As reservas já marcadas
          continuam abaixo — é por elas que a casa sabe para quem ligar.
        </Aviso>
      )}
      {!agenda.aberta && !agenda.bloqueio && (
        <Aviso tipo="info">
          A casa não atende neste dia da semana. Para abrir só hoje, use{" "}
          <b>Exceção do dia</b>; para toda semana, Portal de Clientes → Configuração.
        </Aviso>
      )}
      {agenda.especial && !agenda.bloqueio && (
        <Aviso tipo="info">
          Horário especial: <b>{agenda.especial.abre} às {agenda.especial.fecha}</b>, última
          reserva {agenda.especial.ultima_reserva}
          {agenda.especial.motivo ? <> — {agenda.especial.motivo}</> : null}.
        </Aviso>
      )}

      {excecao && (
        <ExcecaoDoDia
          agenda={agenda}
          nomeDoDia={nomeDoDia}
          aoFechar={() => setExcecao(false)}
          aoSalvar={async () => {
            setExcecao(false);
            await carregar();
          }}
        />
      )}

      {/* 🔑 1.5.02 (protótipo): os números do dia numa linha, não em três cartões. */}
      <div className="flex flex-wrap gap-x-7 gap-y-2 border-b border-linha pb-4 text-[13.5px] text-suave" id="agenda-resumo">
        {[
          { n: agenda.ativas, r: "reservas ativas" },
          { n: agenda.esperados, r: "pessoas esperadas" },
          { n: agenda.reservas.filter((r) => r.status === "PENDENTE").length, r: "aguardando confirmação", tom: "text-[#7a4318]" },
          { n: agenda.lugares, r: "lugares no salão" },
        ].map((t) => (
          <span key={t.r}><b className={`text-[18px] font-medium tabular-nums ${t.tom ?? "text-tinta"}`}>{t.n}</b> {t.r}</span>
        ))}
      </div>

      {marcando && podeEditar && (
        <NovaReserva
          dia={dia}
          aoFechar={() => setMarcando(false)}
          aoMarcar={async () => {
            setMarcando(false);
            await carregar();
          }}
        />
      )}

      {remarcando && (
        <Remarcar
          reserva={remarcando}
          diaAtual={dia}
          aoFechar={() => setRemarcando(null)}
          aoRemarcar={async () => {
            setRemarcando(null);
            await carregar();
          }}
        />
      )}

      {reservaAberta && modo !== "dia" && !confirmar && !remarcando && (
        <DetalheDaReserva
          reserva={reservaAberta}
          dia={dia}
          podeEditar={podeEditar}
          ocupado={ocupado}
          aoMudar={(r, para, rotulo) => void mudar(r, para, rotulo)}
          aoRemarcar={(r) => {
            setAberta(null);
            setRemarcando(r);
          }}
          aoFechar={() => setAberta(null)}
        />
      )}

      {confirmar && (
        <Confirmacao
          titulo={
            confirmar.para === "CANCELADA" ? "Cancelar esta reserva?" : "Marcar como não veio?"
          }
          perigo
          rotuloConfirmar={confirmar.para === "CANCELADA" ? "Sim, cancelar" : "Sim, não veio"}
          ocupado={ocupado}
          aoConfirmar={() => void mudar(confirmar.r, confirmar.para, confirmar.rotulo)}
          aoCancelar={() => setConfirmar(null)}
        >
          <p>
            <b>{confirmar.r.nome}</b>, {confirmar.r.pessoas} pessoa
            {confirmar.r.pessoas === 1 ? "" : "s"} às {confirmar.r.hora}
            {confirmar.r.mesas ? ` na mesa ${confirmar.r.mesas}` : ""}.
          </p>
          {/* ⚠️ A reserva NÃO some: ela muda de status. Dizer isso aqui evita a
              hesitação de quem teme apagar o histórico do dia. */}
          <p className="mt-2 text-suave">
            A mesa volta a ficar livre na hora, e a reserva continua na agenda com a nova
            situação — ela não é apagada.
          </p>
        </Confirmacao>
      )}

      {modo === "dia" ? (
        // 🔑 1.5.02: o dia do protótipo vem SEM o cartão de fora — as listas e o painel já são cartões.
        <div className="flex flex-col gap-4">
          <div className="flex justify-end">{abas}</div>
          <DiaComDetalhe agenda={agenda} selecionada={aberta} aoSelecionar={setAberta}
                         podeEditar={podeEditar} ocupado={ocupado}
                         aoMudar={(r, para, rotulo) => void mudar(r, para, rotulo)}
                         aoAlterar={(r) => setRemarcando(r)} />
        </div>
      ) : (
      <Cartao
        titulo={`Reservas de ${dia.split("-").reverse().join("/")}`}
        acao={
          // 🔑 **A linha do tempo é o padrão; a lista continua a um clique.** A
          // lista é a tela de antes, com as ações na linha — quem já trabalhava
          // nela não perde nada.
          abas
        }
      >
        {modo === "tempo" ? (
          <LinhaDoTempo agenda={agenda} aoAbrir={(r) => setAberta(r.id)} />
        ) : !agenda.reservas.length ? (
          <p className="px-1 py-8 text-center text-[15px] text-suave">
            Nenhuma reserva neste dia.
          </p>
        ) : (
          <div className="grid-rolante">
            <table className="tabela">
              <thead>
                <tr>
                  <th className="num w-[80px]">Hora</th>
                  {/* 🔑 A hora de saída sai da PERMANÊNCIA, e é o que diz quando a
                      mesa volta. Sem ela, a recepção não tem como responder "dá
                      para encaixar às 13h?" sem abrir outra tela. */}
                  <th className="num w-[80px]">Sai</th>
                  <th className="min-w-[200px]">Quem</th>
                  <th className="num w-[80px]">Pess.</th>
                  <th className="w-[110px]">Mesa</th>
                  <th className="w-[130px]">Situação</th>
                  {podeEditar && <th className="min-w-[180px]"></th>}
                </tr>
              </thead>
              <tbody>
                {agenda.reservas.map((r) => {
                  const solta = r.status === "CANCELADA" || r.status === "NAO_COMPARECEU";
                  return (
                    // 🔑 16/12/2026 (pedido do dono): clicar na linha abre o detalhe, como na Linha do tempo. Os botões
                    // de ação da linha continuam fazendo só o deles.
                    <tr key={r.id} className={`cursor-pointer hover:bg-erva-claro/40 ${solta ? "text-suave" : ""}`}
                        data-reserva={r.id}
                        onClick={(e) => {
                          if ((e.target as HTMLElement).closest("button, a, input, select")) return;
                          setAberta(r.id);
                        }}>
                      <td className="num mono">{r.hora}</td>
                      <td className="num mono text-suave">
                        {r.sai_por_volta ?? "—"}
                        {/* Melhoria #5 (16/12/2026): o tempo escolhido pelo cliente, à vista. */}
                        {r.duracao && <span className="block font-sans text-[12px]">{r.duracao}</span>}
                      </td>
                      <td>
                        <button type="button" className="link-acao text-left font-medium" data-abrir-reserva
                                onClick={() => setAberta(r.id)}>{r.nome}</button>
                        {r.telefone && (
                          <span className="mono block text-[12px] text-suave">
                            {r.telefone}
                          </span>
                        )}
                        {(r.objetivo || r.observacao_cliente || r.observacao_interna) && (
                          <span className="block text-[12.5px] text-suave">
                            {[r.objetivo, r.observacao_cliente, r.observacao_interna]
                              .filter(Boolean)
                              .join(" · ")}
                          </span>
                        )}
                        {r.origem === "SITE" && (
                          <span className="mt-0.5 block">
                            <Etiqueta>pelo site</Etiqueta>
                          </span>
                        )}
                      </td>
                      <td className="num mono">{r.pessoas}</td>
                      <td>
                        <span className="mono">{r.mesas || "—"}</span>
                        {r.salao_preferido && (
                          <span className="block text-[12px] text-suave">pref.: {r.salao_preferido}</span>
                        )}
                      </td>
                      <td>
                        <Etiqueta cor={COR[r.status]}>{ROTULO[r.status] ?? r.status}</Etiqueta>
                        {/* 🔑 A resposta ao lembrete do WhatsApp (099). */}
                        {r.presenca === "CONFIRMADA" && (
                          <span className="mt-0.5 block text-[12px] font-medium text-[var(--color-erva)]">
                            ✓ confirmou pelo WhatsApp
                          </span>
                        )}
                        {r.presenca === "CANCELOU" && (
                          <span className="mt-0.5 block text-[12px] text-suave">cancelou pelo WhatsApp</span>
                        )}
                      </td>
                      {podeEditar && (
                        <td>
                          <span className="flex flex-wrap gap-3">
                            {/* 🔑 **Remarcar não é mudança de status**, por isso
                                fica fora do `ADIANTE`: a reserva continua a
                                mesma, só muda de lugar na agenda. ⚠️ Só para
                                quem ainda não sentou — quem já CHEGOU está na
                                mesa, e mudar o horário dele não descreve nada
                                que aconteça no salão. */}
                            {/* 🔑 (09/12/2026) "remarcar" virou "alterar": dia, hora, pessoas,
                                contato e observações; quem já CHEGOU, só contato e observações. */}
                            {podeAlterar(r.status) && (
                              <button
                                className="link-acao"
                                aria-busy={ocupado} disabled={ocupado}
                                onClick={() => setRemarcando(r)}
                              >
                                alterar
                              </button>
                            )}
                            {(ADIANTE[r.status] ?? []).map((a) => (
                              <button
                                key={a.para}
                                className={`link-acao ${a.perigo ? "link-acao-erro" : ""}`}
                                aria-busy={ocupado} disabled={ocupado}
                                onClick={() => void mudar(r, a.para, a.rotulo)}
                              >
                                {a.rotulo}
                              </button>
                            ))}
                          </span>
                        </td>
                      )}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Cartao>
      )}
    </div>
  );
}

/** A agenda de outra loja é só consulta: diz isso e como agir. */
function AvisoSoVer({ nome }: { nome?: string | null }) {
  return (
    <Aviso tipo="info">
      Agenda de <strong>{nome ?? "outra loja"}</strong>, só para ver. Para marcar, alterar ou mudar a situação de uma
      reserva, troque a loja no seletor do topo.
    </Aviso>
  );
}
