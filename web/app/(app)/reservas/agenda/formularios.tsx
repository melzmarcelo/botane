"use client";

import { useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import { Campo, Cartao } from "@/components/ui";
import { api } from "@/lib/api";
import type { Reserva } from "@/lib/reservas";
import EscolherHorario from "../escolher-horario";
import TrocarTempo, { TempoEscolhido } from "./trocar-tempo";
import { podeRemarcar } from "./status";

/**
 * Os dois formulários da agenda — marcar e remarcar —, fora da página para ela
 * caber na regra dos ~300 linhas. Nada mudou neles na mudança para o calendário.
 */

/**
 * Marcar uma reserva: quantas pessoas → que horários aceitam → quem.
 *
 * 🔑 **A ordem é a regra.** "Esgotado" depende do tamanho do grupo, então o
 * número de pessoas vem primeiro; só depois dele o servidor sabe que horários
 * oferecer. Perguntar o horário antes obrigaria a tela a mostrar uma lista que
 * ela ainda não pode calcular.
 */
export function NovaReserva({
  dia,
  aoFechar,
  aoMarcar,
}: {
  dia: string;
  aoFechar: () => void;
  aoMarcar: () => Promise<void>;
}) {
  const aviso = useAviso();
  const [pessoas, setPessoas] = useState(2);
  const [hora, setHora] = useState("");
  const [nome, setNome] = useState("");
  const [telefone, setTelefone] = useState("");
  const [objetivo, setObjetivo] = useState("");
  const [observacao, setObservacao] = useState("");
  const [duracao, setDuracao] = useState<number | undefined>(undefined);
  const [ocupado, setOcupado] = useState(false);

  async function marcar() {
    setOcupado(true);
    try {
      const r = await api.post<{ message: string }>("/reservas", {
        data: dia,
        hora,
        pessoas,
        nome: nome.trim(),
        telefone: telefone.trim() || null,
        objetivo: objetivo.trim() || null,
        observacao_cliente: observacao.trim() || null,
        origem: "BALCAO",
        ...(duracao ? { id_duracao: duracao } : {}),
      });
      aviso.sucesso(r.message);
      await aoMarcar();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível marcar");
    } finally {
      setOcupado(false);
    }
  }

  return (
    <Cartao
      titulo="Nova reserva"
      descricao="Quantas pessoas primeiro — é isso que decide quais horários existem."
    >
      <div className="flex flex-col gap-4">
        <EscolherHorario
          dia={dia}
          pessoas={pessoas}
          aoMudarPessoas={(n) => {
            setPessoas(n);
            // ⚠️ Trocar o grupo INVALIDA o horario escolhido: a mesa que
            // servia para dois pode nao servir para seis, e manter o
            // horario aceso deixaria a tela prometendo o que ja nao vale.
            setHora("");
          }}
          hora={hora}
          aoMudarHora={setHora}
          duracao={duracao}
          aoMudarDuracao={(id) => { setDuracao(id); setHora(""); }}
        />

        <div className="grid gap-4 sm:grid-cols-2">
          <Campo rotulo="Nome de quem reserva">
            <input
              className="campo"
              aria-label="nome de quem reserva"
              value={nome}
              onChange={(e) => setNome(e.target.value)}
            />
          </Campo>
          <Campo rotulo="Telefone" dica="é por ele que a casa avisa">
            <input
              className="campo mono"
              aria-label="telefone de quem reserva"
              value={telefone}
              onChange={(e) => setTelefone(e.target.value)}
            />
          </Campo>
          <Campo rotulo="Objetivo" dica="almoço, comemoração…">
            <input
              className="campo"
              aria-label="objetivo da reserva"
              value={objetivo}
              onChange={(e) => setObjetivo(e.target.value)}
            />
          </Campo>
          <Campo rotulo="Precisa de algo especial?" dica="aniversário, cadeirinha…">
            <input
              className="campo"
              aria-label="observação da reserva"
              value={observacao}
              onChange={(e) => setObservacao(e.target.value)}
            />
          </Campo>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <button
            className="btn btn-primario"
            aria-busy={ocupado} disabled={ocupado || !hora || nome.trim().length < 2}
            onClick={() => void marcar()}
          >
            {hora ? `Marcar às ${hora}` : "Escolha um horário"}
          </button>
          <button className="link-acao" onClick={aoFechar}>
            cancelar
          </button>
          {/* ⚠️ A tela NÃO escolhe a mesa: quem aloca é o servidor, e dizer isso
              evita a pergunta "por que não posso escolher?" na primeira semana. */}
          <span className="text-[12.5px] text-suave">
            A mesa é escolhida pelo sistema — a menor que serve, e só junta mesas quando
            não houver uma inteira.
          </span>
        </div>
      </div>
    </Cartao>
  );
}

/**
 * Passar a reserva para outro dia, outra hora ou outro tamanho de grupo.
 *
 * 🔑 **É a ligação mais comum depois de marcar** (*"dá para passar para as
 * 13h?"*). Sem isto, a recepção teria de cancelar e recriar — perdendo o
 * histórico da reserva e o lugar de quem marcou primeiro.
 *
 * ⚠️ **A reserva não disputa mesa consigo mesma**: o `ignorar` tira ela da conta
 * de quem ocupa. Sem ele, passar das 12h para as 12h30 esbarraria na própria
 * permanência e a tela diria "sem mesa" apontando para a mesa que ela ocupa.
 *
 * ⚠️ **Só o que MUDA é enviado.** Quem adia meia hora não repete data nem número
 * de pessoas, e mandar tudo faria a auditoria registrar como alteração o que
 * ficou igual.
 */
export function Remarcar({
  reserva,
  diaAtual,
  aoFechar,
  aoRemarcar,
}: {
  reserva: Reserva;
  diaAtual: string;
  aoFechar: () => void;
  aoRemarcar: () => Promise<void>;
}) {
  // 🔑 (09/12/2026, pedido do dono: "o cliente pode entrar em contato pedindo ajuste de data, horário,
  // pessoas...") Virou ALTERAR: além de dia, hora e pessoas, o contato, a ocasião e as observações.
  // ⚠️ Quem já CHEGOU só muda o contato e as observações — a mesa dele é a que está ocupada.
  const aviso = useAviso();
  const podeMesa = podeRemarcar(reserva.status);
  const [dia, setDia] = useState(diaAtual);
  const [pessoas, setPessoas] = useState(reserva.pessoas);
  const [hora, setHora] = useState(reserva.hora);
  const [nome, setNome] = useState(reserva.nome);
  const [telefone, setTelefone] = useState(reserva.telefone ?? "");
  const [objetivo, setObjetivo] = useState(reserva.objetivo ?? "");
  const [obsCliente, setObsCliente] = useState(reserva.observacao_cliente ?? "");
  const [obsInterna, setObsInterna] = useState(reserva.observacao_interna ?? "");
  const [tempo, setTempo] = useState<TempoEscolhido>(undefined);
  const [ocupado, setOcupado] = useState(false);

  const mexeNaMesa = dia !== diaAtual || pessoas !== reserva.pessoas || hora !== reserva.hora;
  // ⚠️ Só o que MUDA vai ao servidor: a auditoria registra exatamente o que a recepção trocou.
  const textos: Record<string, string | null> = {};
  const comparar = (chave: string, novo: string, antigo: string | null) => {
    if ((novo.trim() || null) !== (antigo || null)) textos[chave] = novo.trim() || null;
  };
  comparar("nome", nome, reserva.nome);
  comparar("telefone", telefone, reserva.telefone);
  comparar("objetivo", objetivo, reserva.objetivo);
  comparar("observacao_cliente", obsCliente, reserva.observacao_cliente);
  comparar("observacao_interna", obsInterna, reserva.observacao_interna);
  const mudou = mexeNaMesa || tempo !== undefined || Object.keys(textos).length > 0;
  const nomeOk = nome.trim().length >= 2;

  async function salvar() {
    setOcupado(true);
    try {
      const corpo: Record<string, unknown> = { ...textos };
      if (dia !== diaAtual) corpo.data = dia;
      if (hora !== reserva.hora) corpo.hora = hora;
      if (pessoas !== reserva.pessoas) corpo.pessoas = pessoas;
      if (tempo) Object.assign(corpo, tempo);
      const r = await api.put<{ message: string }>(`/reservas/${reserva.id}`, corpo);
      aviso.sucesso(r.message);
      await aoRemarcar();
    } catch (e) {
      // ⚠️ Recusado, a reserva fica como estava — e o servidor diz isso na
      // mensagem. A tela não fecha: quem tentou ainda quer escolher outra hora.
      aviso.erro(e instanceof Error ? e.message : "Não foi possível alterar a reserva");
    } finally {
      setOcupado(false);
    }
  }

  return (
    <Cartao
      titulo={`Alterar a reserva de ${reserva.nome}`}
      descricao={`Hoje: ${reserva.hora}, ${reserva.pessoas} pessoa${
        reserva.pessoas === 1 ? "" : "s"
      }${reserva.mesas ? `, mesa ${reserva.mesas}` : ""}.`}
    >
      <div className="flex flex-col gap-4" id="alterar-reserva">
        {podeMesa && (
          <>
            <Campo
              rotulo="Dia"
              dica="mudando o dia, ela sai desta agenda e aparece na do dia novo"
              className="max-w-[220px]"
            >
              <input
                className="campo mono"
                type="date"
                aria-label="novo dia da reserva"
                value={dia}
                onChange={(e) => {
                  setDia(e.target.value || diaAtual);
                  // ⚠️ Dia novo, horários novos: manter o horário aceso prometeria
                  // uma vaga que ninguém consultou.
                  setHora("");
                }}
              />
            </Campo>

            <EscolherHorario
              dia={dia}
              pessoas={pessoas}
              aoMudarPessoas={(n) => {
                setPessoas(n);
                setHora("");
              }}
              hora={hora}
              aoMudarHora={setHora}
              ignorar={reserva.id}
              duracao={tempo && "id_duracao" in tempo ? tempo.id_duracao : undefined}
              minutos={tempo && "permanencia_min" in tempo ? tempo.permanencia_min : undefined}
            />
          </>
        )}

        {(podeMesa || reserva.status === "CHEGOU") && (
          <TrocarTempo atual={reserva.duracao} saiPorVolta={reserva.sai_por_volta} valor={tempo} aoMudar={setTempo} />
        )}

        <div className="grid gap-4 sm:grid-cols-2">
          <Campo rotulo="Nome de quem reserva">
            <input className="campo" aria-label="nome de quem reserva" value={nome}
                   onChange={(e) => setNome(e.target.value)} />
          </Campo>
          <Campo rotulo="Telefone" dica="é por ele que a casa avisa">
            <input className="campo mono" aria-label="telefone de quem reserva" value={telefone}
                   onChange={(e) => setTelefone(e.target.value)} />
          </Campo>
          <Campo rotulo="Objetivo" dica="almoço, comemoração…">
            <input className="campo" aria-label="objetivo da reserva" value={objetivo}
                   onChange={(e) => setObjetivo(e.target.value)} />
          </Campo>
          <Campo rotulo="Pedido do cliente" dica="aniversário, cadeirinha…">
            <input className="campo" aria-label="observação da reserva" value={obsCliente}
                   onChange={(e) => setObsCliente(e.target.value)} />
          </Campo>
          <Campo rotulo="Observação interna" dica="só a casa vê" className="sm:col-span-2">
            <input className="campo" aria-label="observação interna da reserva" value={obsInterna}
                   onChange={(e) => setObsInterna(e.target.value)} />
          </Campo>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <button
            className="btn btn-primario"
            aria-busy={ocupado} disabled={ocupado || !mudou || (mexeNaMesa && !hora) || !nomeOk}
            onClick={() => void salvar()}
          >
            {mexeNaMesa && !hora
              ? "Escolha um horário"
              : !nomeOk
                ? "Falta o nome"
                : mudou
                  ? "Salvar alterações"
                  : "Nada mudou ainda"}
          </button>
          <button className="link-acao" onClick={aoFechar}>
            cancelar
          </button>
          {mexeNaMesa && (
            <span className="text-[12.5px] text-suave">
              A mesa é escolhida de novo pelo sistema — o horário novo pode não caber na mesa
              de agora.
            </span>
          )}
        </div>
      </div>
    </Cartao>
  );
}
