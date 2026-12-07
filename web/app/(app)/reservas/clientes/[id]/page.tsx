"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";

import { Aviso, Carregando, Cartao, Etiqueta, Vazio } from "@/components/ui";
import { plural } from "@/lib/numeros";
import { verCliente, type ClienteDetalhe, type VisitaDoApp } from "@/lib/reservas";

/**
 * A ficha de UM cliente do Portal: o cadastro, as reservas, os pedidos e o HISTÓRICO DE ACESSOS ao app.
 *
 * 🔑 Pedido do dono (07/12/2026): *"podemos até ligar as métricas ao usuário. Exemplo, histórico de acessos…"*.
 * ⚠️ O histórico só existe para quem aceitou o termo na versão que o inclui (195): os acessos ficam anônimos até lá, e
 * a ficha DIZ isso em vez de mostrar uma lista vazia que pareceria "nunca entrou".
 */

const SITUACAO_RESERVA: Record<string, string> = {
  PENDENTE: "Aguardando", CONFIRMADA: "Confirmada", CHEGOU: "Chegou", ENCERRADA: "Encerrada",
  CANCELADA: "Cancelada", NAO_COMPARECEU: "Não veio",
};
const SITUACAO_PEDIDO: Record<string, string> = {
  NOVO: "Novo", CONFIRMADO: "Confirmado", PRONTO: "Pronto", ENTREGUE: "Entregue", CANCELADO: "Cancelado",
  RECUSADO: "Recusado",
};

const data = (iso: string | null | undefined) => (iso ? iso.slice(0, 10).split("-").reverse().join("/") : "—");
const dataHora = (iso: string) =>
  new Date(iso).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", year: "2-digit", hour: "2-digit", minute: "2-digit" });
const reais = (v: number) => v.toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
function telefone(t: string) {
  const m = t.match(/^(\d{2})(\d{4,5})(\d{4})$/);
  return m ? `(${m[1]}) ${m[2]}-${m[3]}` : t;
}

function Visita({ v }: { v: VisitaDoApp }) {
  const NOME_APARELHO: Record<string, string> = { CELULAR: "Celular", TABLET: "Tablet", COMPUTADOR: "Computador" };
  const aparelho = [v.dispositivo ? NOME_APARELHO[v.dispositivo] ?? null : null, v.sistema,
    v.instalado ? "app instalado" : null].filter(Boolean).join(" · ");
  const linhas: [string, string[]][] = [
    ["Cardápios", v.catalogos], ["Pratos", v.pratos], ["Telas", v.telas], ["Saiu para", v.cliques],
  ];
  return (
    <li className="border-b border-linha py-3 last:border-0">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <span className="font-semibold">{dataHora(v.inicio)}</span>
        <span className="text-[12.5px] text-suave">
          {v.minutos ? `${plural(v.minutos, "minuto", "minutos")}` : "menos de 1 minuto"}
          {v.loja ? ` · ${v.loja}` : ""}
        </span>
      </div>
      <p className="mt-0.5 text-[13px] text-suave">
        Veio por <b className="font-semibold text-tinta">{v.origem_rotulo}</b>
        {v.referencia ? ` (${v.referencia})` : ""}{aparelho ? ` · ${aparelho}` : ""}
      </p>
      {v.feitos.length > 0 && (
        <p className="mt-1.5 flex flex-wrap gap-1">{v.feitos.map((f) => <Etiqueta key={f} cor="erva">{f}</Etiqueta>)}</p>
      )}
      {linhas.filter(([, l]) => l.length).map(([rotulo, l]) => (
        <p key={rotulo} className="mt-1 text-[13px]">
          <span className="text-suave">{rotulo}: </span>{l.join(", ")}
        </p>
      ))}
    </li>
  );
}

export default function FichaDoCliente() {
  const { id } = useParams<{ id: string }>();
  const [c, setC] = useState<ClienteDetalhe | null>(null);
  const [erro, setErro] = useState("");

  useEffect(() => {
    verCliente(Number(id)).then(setC).catch((e) => setErro(e instanceof Error ? e.message : "Falha ao carregar"));
  }, [id]);

  if (erro) return <Aviso tipo="erro">{erro}</Aviso>;
  if (!c) return <Carregando />;
  const h = c.historico;

  return (
    <div className="flex flex-col gap-6">
      <header>
        <Link href="/reservas/clientes" className="link-acao text-[13px]">‹ Clientes</Link>
        <h1 className="mt-1 text-[26px] font-bold tracking-tight sm:text-[30px]" id="ficha-nome">{c.nome}</h1>
        <p className="mt-1 text-suave">
          <span className="mono">{telefone(c.telefone)}</span>
          {c.cidade ? ` · ${c.cidade}` : ""}
          {` · cadastro em ${data(c.criado_em)}`}{c.loja ? ` (${c.loja})` : ""}
          {c.importado_de ? " · veio do LeadsFood" : ""}
        </p>
      </header>

      <div className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
        <Cartao
          titulo="Acessos ao app"
          descricao={h.vinculado && h.resumo
            ? `${plural(h.resumo.visitas, "visita", "visitas")} · ${h.resumo.visitas_30d} nos últimos 30 dias · `
              + `${plural(h.aparelhos, "aparelho", "aparelhos")}`
            : undefined}
        >
          <div id="historico-acessos">
            {h.vinculado ? (
              h.visitas.length ? (
                <ul>{h.visitas.map((v) => <Visita key={v.inicio} v={v} />)}</ul>
              ) : <Vazio>Nenhum acesso guardado (o histórico guarda 25 meses).</Vazio>
            ) : (
              <Vazio>
                {c.termo_do_historico
                  ? "Ainda sem acesso registrado: o histórico começa na próxima vez que ele entrar no app identificado."
                  : "Sem histórico: este cliente ainda não aceitou o termo que inclui os acessos ao app. Os acessos "
                    + "dele ficam anônimos até ele aceitar (no próximo check-in da fidelidade ou num cadastro novo)."}
              </Vazio>
            )}
          </div>
        </Cartao>

        <div className="flex flex-col gap-6">
          <Cartao titulo="Cadastro">
            <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-[14px]">
              <dt className="text-suave">Nascimento</dt><dd className="mono">{data(c.nascimento)}</dd>
              <dt className="text-suave">Origem</dt><dd>{c.origem || (c.importado_de ? "LeadsFood" : "Site")}</dd>
              <dt className="text-suave">Termo</dt>
              <dd>{c.termo_aceito_em ? `aceito em ${data(c.termo_aceito_em)} (versão ${c.termo_versao ?? "?"})` : "sem registro"}</dd>
              {c.etiquetas?.length ? (<>
                <dt className="text-suave">Etiquetas</dt>
                <dd className="flex flex-wrap gap-1">{c.etiquetas.map((e) => <Etiqueta key={e}>{e}</Etiqueta>)}</dd>
              </>) : null}
            </dl>
          </Cartao>

          <Cartao titulo="Reservas">
            {c.reservas.length ? (
              <ul className="text-[14px]">
                {c.reservas.map((r) => (
                  <li key={`${r.data}${r.hora}`} className="flex justify-between gap-2 border-b border-linha py-1.5 last:border-0">
                    <span><span className="mono">{data(r.data)} {r.hora}</span> · {plural(r.pessoas, "pessoa", "pessoas")}</span>
                    <span className="text-suave">{SITUACAO_RESERVA[r.status] ?? r.status}</span>
                  </li>
                ))}
              </ul>
            ) : <Vazio>Nenhuma reserva.</Vazio>}
          </Cartao>

          <Cartao titulo="Pedidos">
            {c.pedidos.length ? (
              <ul className="text-[14px]">
                {c.pedidos.map((p) => (
                  <li key={p.numero} className="flex justify-between gap-2 border-b border-linha py-1.5 last:border-0">
                    <span>nº {p.numero} · <span className="mono">{data(p.criado_em)}</span></span>
                    <span><span className="mono">{reais(p.total)}</span>
                      <span className="text-suave"> · {SITUACAO_PEDIDO[p.situacao] ?? p.situacao}</span></span>
                  </li>
                ))}
              </ul>
            ) : <Vazio>Nenhum pedido.</Vazio>}
          </Cartao>
        </div>
      </div>
    </div>
  );
}
