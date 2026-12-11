"use client";

import { Cartao } from "@/components/ui";

/** Uma opção de "quanto tempo vão ficar" (migração 210). `minutos` nulo = pelo horário (as faixas acima). */
export type OpcaoDeTempo = {
  id?: number | null;
  nome: string;
  descricao: string | null;
  minutos: number | null;
  padrao: boolean;
};

export const MAX_OPCOES = 6;

export function rotuloDoTempo(minutos: number | null): string {
  if (!minutos) return "pelo horário";
  const h = Math.floor(minutos / 60);
  const m = minutos % 60;
  return h ? `${h}h${m ? String(m).padStart(2, "0") : ""}` : `${m} min`;
}

/**
 * 🔑 (11/12/2026, pedido do dono) "Uma opção para que o cliente selecione. Na configuração podemos cadastrar as
 * opções… tendo uma de padrão." O site mostra os quadrados em "Quanto tempo vocês vão ficar", com a padrão já
 * marcada — o cliente não é obrigado a mexer. O tempo escolhido é o que segura a mesa.
 * ⚠️ Tempo vazio = "pelo horário": vale a faixa de permanência da hora da reserva, como sempre foi.
 */
export default function OpcoesDeTempo({ opcoes, mudar, somenteLeitura }: {
  opcoes: OpcaoDeTempo[];
  mudar: (opcoes: OpcaoDeTempo[]) => void;
  somenteLeitura: boolean;
}) {
  const mexer = (i: number, m: Partial<OpcaoDeTempo>) => mudar(opcoes.map((o, j) => (j === i ? { ...o, ...m } : o)));
  const marcarPadrao = (i: number) => mudar(opcoes.map((o, j) => ({ ...o, padrao: j === i })));

  return (
    <Cartao
      titulo="Quanto tempo o cliente vai ficar"
      descricao="As opções que o cliente escolhe ao reservar (pelo site e no balcão). Uma é a padrão e já vem marcada: escolher não é obrigatório. O tempo escolhido é o que segura a mesa."
      acao={!somenteLeitura && opcoes.length < MAX_OPCOES && (
        <button className="btn btn-secundario" id="duracao-incluir"
                onClick={() => mudar([...opcoes, opcoes.length
                  ? { nome: "Evento especial", descricao: "Aniversário, reunião, chá...", minutos: 240, padrao: false }
                  : { nome: "Visita", descricao: "Duração padrão da mesa", minutos: null, padrao: true }])}>
          + opção
        </button>
      )}
    >
      <div className="grid-rolante">
        <table className="tabela" id="duracoes">
          <thead>
            <tr>
              <th className="w-[80px] text-center">Padrão</th>
              <th className="min-w-[150px]">Nome</th>
              <th className="num w-[150px]">Tempo (min)</th>
              <th className="min-w-[220px]">Descrição (aparece para o cliente)</th>
              {!somenteLeitura && <th className="w-[80px]"></th>}
            </tr>
          </thead>
          <tbody>
            {opcoes.map((o, i) => (
              <tr key={o.id ?? `nova-${i}`} data-duracao>
                <td className="text-center">
                  <input type="radio" name="duracao-padrao" aria-label={`${o.nome} é a padrão`}
                         disabled={somenteLeitura} checked={o.padrao} onChange={() => marcarPadrao(i)} />
                </td>
                <td>
                  <input className="campo" maxLength={40} disabled={somenteLeitura} aria-label={`nome da opção ${i + 1}`}
                         value={o.nome} onChange={(e) => mexer(i, { nome: e.target.value })} />
                </td>
                <td>
                  <input className="campo mono text-right" type="number" min={5} max={720} step={5}
                         disabled={somenteLeitura} aria-label={`tempo da opção ${i + 1}`} placeholder="pelo horário"
                         value={o.minutos ?? ""}
                         onChange={(e) => mexer(i, { minutos: e.target.value ? Number(e.target.value) : null })} />
                  <span className="mt-1 block text-right text-[12px] text-suave">{rotuloDoTempo(o.minutos)}</span>
                </td>
                <td>
                  <input className="campo" maxLength={80} disabled={somenteLeitura} aria-label={`descrição da opção ${i + 1}`}
                         value={o.descricao ?? ""} onChange={(e) => mexer(i, { descricao: e.target.value || null })} />
                </td>
                {!somenteLeitura && (
                  <td className="text-right">
                    <button className="link-acao link-acao-erro" aria-label={`remover opção ${i + 1}`}
                            onClick={() => {
                              const resto = opcoes.filter((_o, j) => j !== i);
                              if (o.padrao && resto.length) resto[0] = { ...resto[0], padrao: true };
                              mudar(resto);
                            }}>
                      remover
                    </button>
                  </td>
                )}
              </tr>
            ))}
            {!opcoes.length && (
              <tr>
                <td colSpan={5} className="py-6 text-center text-suave">
                  Sem opções, o cliente não escolhe: vale o tempo de permanência da faixa do horário.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      <p className="mt-3 text-[13px] text-suave">
        Tempo vazio = <strong>pelo horário</strong>: usa a faixa de permanência acima. A reserva guarda o tempo
        escolhido; mudar as opções depois não muda as reservas já marcadas.
      </p>
    </Cartao>
  );
}
