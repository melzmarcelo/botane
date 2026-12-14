"use client";

import { useParams } from "next/navigation";
import { useEffect, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import { useSessao } from "@/lib/sessao";

import { Aviso, Carregando, Cartao, Etiqueta, Vazio } from "@/components/ui";
import { plural } from "@/lib/numeros";
import { corrigirNascimento, verCliente, type ClienteDetalhe, type VisitaDoApp } from "@/lib/reservas";
import Voltar from "@/components/voltar";

/**
 * A ficha de UM cliente do Portal: o cadastro, as reservas, os pedidos e o HISTÓRICO DE ACESSOS ao app.
 *
 * 🔑 Pedido do dono (07/12/2026): *"podemos até ligar as métricas ao usuário. Exemplo, histórico de acessos…"*.
 * ⚠️ O histórico começa quando o cliente se identifica no app (195); antes disso a ficha DIZ isso, em vez de uma lista
 * vazia que pareceria "nunca entrou". Os da base não precisam reaceitar o termo (decisão do dono, 07/12/2026).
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

/**
 * 🔑 (14/12/2026, pedido do dono: "permitir ajustar a data de nascimento do cliente") A data, com "corrigir" para quem
 * pode editar reservas. Vazia apaga. A API recusa futuro e antes de 1900, como no site.
 */
function Nascimento({ idCliente, valor, aoGravar }: {
  idCliente: number; valor: string | null; aoGravar: (n: string | null) => void;
}) {
  const { pode } = useSessao();
  const aviso = useAviso();
  const [editando, setEditando] = useState(false);
  const [texto, setTexto] = useState(valor?.slice(0, 10) ?? "");
  const [gravando, setGravando] = useState(false);
  if (!editando) {
    return (
      <span className="flex flex-wrap items-center gap-2">
        <span className="mono" id="cliente-nascimento">{data(valor)}</span>
        {pode("reservas.editar") && (
          <button type="button" className="text-[13px] font-semibold text-erva underline underline-offset-2"
                  id="cliente-nascimento-corrigir" onClick={() => { setTexto(valor?.slice(0, 10) ?? ""); setEditando(true); }}>
            corrigir
          </button>
        )}
      </span>
    );
  }
  return (
    <form className="flex flex-wrap items-center gap-2" onSubmit={async (e) => {
      e.preventDefault();
      setGravando(true);
      try {
        const r = await corrigirNascimento(idCliente, texto || null);
        aoGravar(r.nascimento);
        aviso.sucesso(r.message);
        setEditando(false);
      } catch (x) {
        aviso.erro(x instanceof Error ? x.message : "Não foi possível corrigir a data");
      } finally {
        setGravando(false);
      }
    }}>
      <input type="date" className="campo w-auto" id="cliente-nascimento-campo" aria-label="Data de nascimento"
             value={texto} max={new Date().toISOString().slice(0, 10)} min="1900-01-01"
             onChange={(e) => setTexto(e.target.value)} />
      <button className="btn btn-primario btn-pequeno" id="cliente-nascimento-gravar" disabled={gravando}>
        {gravando ? "Gravando…" : "Gravar"}
      </button>
      <button type="button" className="btn btn-secundario btn-pequeno" onClick={() => setEditando(false)}>Cancelar</button>
    </form>
  );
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
        <Voltar href="/reservas/clientes" className="self-start">Clientes</Voltar>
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
                Ainda sem acesso registrado: o histórico começa na próxima vez que ele entrar no app identificado
                (pelo telefone).
              </Vazio>
            )}
          </div>
        </Cartao>

        <div className="flex flex-col gap-6">
          <Cartao titulo="Cadastro">
            <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-[14px]">
              <dt className="text-suave">Nascimento</dt>
              <dd><Nascimento idCliente={c.id} valor={c.nascimento}
                              aoGravar={(n) => setC((x) => (x ? { ...x, nascimento: n } : x))} /></dd>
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
