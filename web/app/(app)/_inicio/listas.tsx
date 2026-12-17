"use client";

import Link from "next/link";

import { COR, ROTULO, type PedidoResumo } from "@/lib/pedidos";

import { diaCurto, type Producao, type Reservas } from "./tipos";
import { plural } from "@/lib/numeros";

/**
 * As três listas do dia, lado a lado: pedidos do site, mesas e produção.
 *
 * 🔑 Protótipo aprovado (29/09/2026): antes cada uma era um cartão de largura inteira,
 * empilhado. Agora as contagens viram etiquetas no topo, e as próximas linhas vêm embaixo.
 * ⚠️ Cada lista só aparece quando o módulo e a permissão existem — o servidor manda nulo.
 */
export type PedidosDoInicio = {
  novos: number;
  sem_pdv: number;
  hoje: number;
  abertos: number;
  todos: number;
  linhas: PedidoResumo[];
};

const hojeIso = () => new Date().toLocaleDateString("sv-SE");

function Etq({ tom, children }: { tom?: "alerta" | "erro" | "erva"; children: React.ReactNode }) {
  const cls = tom === "alerta" ? "bg-alerta-claro text-alerta" : tom === "erro" ? "bg-erro-claro text-erro"
    : tom === "erva" ? "bg-erva-claro text-erva" : "bg-superficie2 text-suave";
  return <span className={`rounded-full px-2.5 py-[3px] text-[12px] font-semibold ${cls}`}>{children}</span>;
}

/**
 * 🔑 1.5.02 (protótipo de 17/12/2026): o título FORA do cartão, em serifada, com as contagens e o
 * link à direita; as linhas dentro do cartão, divididas por fio.
 */
function Lista({ titulo, href, rotuloLink, etiquetas, vazio, children }: {
  titulo: string; href: string; rotuloLink: string; etiquetas: React.ReactNode; vazio: string | null;
  children: React.ReactNode;
}) {
  return (
    <section className="secao-inicio">
      <div className="secao-inicio-topo">
        <h2>{titulo}</h2>
        <Link href={href} className="secao-inicio-link">{rotuloLink}</Link>
      </div>
      <div className="flex flex-wrap gap-1.5 empty:hidden">{etiquetas}</div>
      <div className="cartao overflow-hidden">
        {vazio ? <p className="px-[18px] py-4 text-[14px] text-suave">{vazio}</p> : (
          <ul className="lista-rolante flex flex-col">{children}</ul>
        )}
      </div>
    </section>
  );
}

function Linha({ quando, href, texto, detalhe, direita, tomQuando }: {
  quando: string; href: string; texto: string; detalhe?: string; direita: React.ReactNode; tomQuando?: "erro";
}) {
  return (
    <li className="linha-inicio linha-inicio-grade">
      <span className={`text-[14px] font-semibold tabular-nums ${tomQuando === "erro" ? "text-erro" : ""}`}>{quando}</span>
      <Link href={href} className="flex min-w-0 flex-col gap-px text-tinta no-underline hover:text-erva">
        <b className="truncate text-[14.5px] font-semibold">{texto}</b>
        {detalhe && <span className="truncate text-[13px] text-suave">{detalhe}</span>}
      </Link>
      <span className="flex-none">{direita}</span>
    </li>
  );
}

export function ListaDePedidos({ p }: { p: PedidosDoInicio }) {
  return (
    <Lista titulo="Pedidos do site" href="/pedidos/painel" rotuloLink="Abrir o painel"
           vazio={p.linhas.length ? null : "Nenhum pedido em aberto."}
           etiquetas={<>
             {p.novos > 0 && <Etq tom="alerta">{p.novos} a confirmar</Etq>}
             {p.sem_pdv > 0 && <Etq tom="erro">{p.sem_pdv} sem lançar no PDV</Etq>}
             <Etq>{p.hoje} para hoje</Etq>
           </>}>
      {p.linhas.map((l) => {
        const d = l.para_quando.slice(0, 10);
        const hora = new Date(l.para_quando).toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
        return (
          <Linha key={l.id} href={`/pedidos/${l.id}`} quando={d === hojeIso() ? hora : `${diaCurto(d)}`}
                 texto={l.nome} detalhe={`Pedido nº ${l.numero}`}
                 direita={l.situacao === "CONFIRMADO" && !l.lancado_pdv_em
                   ? <Etq tom="erro">sem PDV</Etq>
                   : <Etq tom={COR[l.situacao] === "alerta" ? "alerta" : COR[l.situacao] === "erva" ? "erva" : undefined}>
                       {ROTULO[l.situacao]}</Etq>} />
        );
      })}
    </Lista>
  );
}

export function ListaDeMesas({ r }: { r: Reservas }) {
  return (
    <Lista titulo="Reservas de hoje" href="/reservas/agenda?visao=dia" rotuloLink="Abrir agenda"
           vazio={r.total ? null : "Nada marcado daqui para a frente."}
           etiquetas={null}>
      {r.linhas.map((l) => (
        <Linha key={l.id} href="/reservas/agenda?visao=dia"
               quando={l.data === hojeIso() ? l.hora.slice(0, 5) : `${diaCurto(l.data)}`}
               texto={l.nome}
               detalhe={`${plural(l.pessoas, "pessoa", "pessoas")}${l.data === hojeIso() ? "" : ` · ${l.hora.slice(0, 5)}`}`}
               direita={l.status === "PENDENTE" ? <Etq tom="alerta">Aguardando</Etq> : <Etq tom="erva">Confirmada</Etq>} />
      ))}
    </Lista>
  );
}

/**
 * 🔑 1.5.02 (protótipo): a produção em LADRILHOS, não em lista — o nome, a quantidade e o setor.
 * ⚠️ O protótipo marcava as feitas com ✓; aqui só chegam as que FALTAM (o servidor não manda as
 * feitas), então o quadradinho fica vazio, e vermelho quando a produção está atrasada.
 */
export function ListaDeProducao({ p }: { p: Producao }) {
  const contagem = [p.hoje ? `${p.hoje} para hoje` : "", p.atrasadas ? plural(p.atrasadas, "atrasada", "atrasadas") : "",
    `${p.total} na semana`].filter(Boolean).join(" · ");
  return (
    <section className="secao-inicio">
      <div className="secao-inicio-topo">
        <h2>Produção do dia</h2>
        <Link href="/producao" className="secao-inicio-link" title="abrir a produção">{contagem}</Link>
      </div>
      {!p.total ? (
        <div className="cartao px-[18px] py-4 text-[14px] text-suave">
          Nada planejado para os próximos sete dias{p.todos_setores ? "" : " nos seus setores"}.
        </div>
      ) : (
        <ul className="grid grid-cols-[repeat(auto-fill,minmax(220px,1fr))] gap-2.5">
          {p.linhas.map((l) => (
            <li key={l.id}>
              <Link href={`/produtos/${l.id_produto}`}
                    className="ladrilho-producao flex items-center gap-3 rounded-[14px] border border-linha bg-superficie px-4 py-3.5 text-tinta no-underline hover:border-linha2">
                <span aria-hidden className={`h-[22px] w-[22px] flex-none rounded-[7px] border-[1.5px] ${
                  l.atrasada ? "border-erro" : "border-[#c9c1b1]"}`} />
                <span className="flex min-w-0 flex-1 flex-col gap-px">
                  <b className="truncate text-[14px] font-semibold">{l.produto}</b>
                  <span className={`truncate text-[12.5px] ${l.atrasada ? "text-erro" : "text-suave"}`}>
                    {l.quantidade.toLocaleString("pt-BR")} {l.um_estoque ?? ""}
                    {l.setor ? ` · ${l.setor.toLowerCase()}` : ""}
                    {l.data_prevista === hojeIso() ? "" : ` · ${l.atrasada ? "atrasada, " : ""}${diaCurto(l.data_prevista)}`}
                  </span>
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
