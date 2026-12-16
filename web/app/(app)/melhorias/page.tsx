"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import CabecalhoTela from "@/components/cabecalho-tela";
import { Aviso, Carregando, Cartao, Etiqueta, Vazio } from "@/components/ui";
import { useEstadoNaUrl } from "@/lib/estado-na-url";
import {
  ROTULO_PRIORIDADE, ROTULO_TIPO, SITUACAO, TIPOS, listarMelhorias, quando,
  type Contagem, type Filtro, type MelhoriaResumo,
} from "@/lib/melhorias";

/**
 * Melhorias (15/12/2026, migração 223). 🔑 Pedido do dono: *"para que alguem do cliente possa abrir tarefas de
 * melhorias/ajustes/erros para que eu possa realizar daqui, sem que as conversas fiquem perdidas no whatsapp"*.
 * A lista é da empresa inteira; o detalhe tem o histórico e os anexos. O Claude lê e escreve pelo conector.
 */
const FILTROS: { v: Filtro; r: string }[] = [
  { v: "abertas", r: "Em aberto" },
  { v: "comigo", r: "Esperando vocês" },
  { v: "fechadas", r: "Concluídas e canceladas" },
  { v: "todas", r: "Todas" },
];

export default function PaginaMelhorias() {
  const [filtro, setFiltro] = useEstadoNaUrl<string>("filtro", "abertas");
  const [busca, setBusca] = useEstadoNaUrl<string>("busca", "");
  const [tipo, setTipo] = useEstadoNaUrl<string>("tipo", "");
  const [lista, setLista] = useState<MelhoriaResumo[] | null>(null);
  const [contagem, setContagem] = useState<Contagem | null>(null);
  const [erro, setErro] = useState("");

  const carregar = useCallback(async () => {
    try {
      const r = await listarMelhorias(filtro as Filtro, busca, tipo);
      setLista(r.itens);
      setContagem(r.contagem);
      setErro("");
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Falha ao carregar");
    }
  }, [filtro, busca, tipo]);
  useEffect(() => { void carregar(); }, [carregar]);

  return (
    <div className="flex flex-col gap-5">
      <CabecalhoTela
        caminho="Administração"
        titulo="Melhorias"
        explica={<>Tarefas de ajuste, erro, melhoria e processo novo, num lugar só: com a tela, o texto e as fotos,
          e a conversa de cada um até ir ao ar. Nada se perde no WhatsApp.</>}
        acoes={<Link href="/melhorias/nova" className="btn btn-primario" id="melhorias-nova">Nova tarefa</Link>}
      />

      <nav className="flex flex-wrap gap-1 border-b border-linha" id="melhorias-filtros">
        {FILTROS.map((f) => (
          <button key={f.v} type="button" data-filtro={f.v}
                  onClick={() => setFiltro(f.v)}
                  className={`-mb-px border-b-2 px-3 py-2 text-[14.5px] ${filtro === f.v
                    ? "border-erva font-semibold text-erva" : "border-transparent text-suave hover:text-tinta"}`}>
            {f.r}{contagem ? ` · ${contagem[f.v]}` : ""}
          </button>
        ))}
      </nav>

      <div className="flex flex-wrap items-end gap-3">
        <label className="flex min-w-[14rem] flex-1 flex-col gap-1">
          <span className="rotulo-campo">Buscar</span>
          <input className="campo" id="melhorias-busca" placeholder="Título, texto, tela ou número"
                 value={busca} onChange={(e) => setBusca(e.target.value)} />
        </label>
        <label className="flex flex-col gap-1">
          <span className="rotulo-campo">Tipo</span>
          <select className="campo" value={tipo} onChange={(e) => setTipo(e.target.value)} id="melhorias-tipo">
            <option value="">Todos</option>
            {TIPOS.map((t) => <option key={t.v} value={t.v}>{t.r}</option>)}
          </select>
        </label>
      </div>

      {erro && <Aviso tipo="erro">{erro}</Aviso>}
      {!lista ? <Carregando /> : !lista.length ? (
        <Vazio>{filtro === "abertas" && !busca && !tipo
          ? "Nenhuma tarefa em aberto. Use Nova tarefa para contar o que precisa mudar."
          : "Nenhuma tarefa com estes filtros."}</Vazio>
      ) : (
        <Cartao className="overflow-x-auto p-0">
          <table className="tabela" id="melhorias-lista">
            <thead>
              <tr>
                <th className="num">Nº</th><th>Tarefa</th><th>Tela</th><th>Prioridade</th><th>Situação</th>
                <th>Aberto por</th><th>Atualizado</th>
              </tr>
            </thead>
            <tbody>
              {lista.map((m) => (
                <tr key={m.id} data-melhoria={m.id}>
                  <td className="num">{m.id}</td>
                  <td>
                    <Link href={`/melhorias/${m.id}`} className="link-registro font-semibold">{m.titulo}</Link>
                    <div className="text-[12.5px] text-suave">
                      {ROTULO_TIPO[m.tipo]}
                      {m.comentarios ? ` · ${m.comentarios} ${m.comentarios === 1 ? "comentário" : "comentários"}` : ""}
                      {m.anexos ? ` · ${m.anexos} ${m.anexos === 1 ? "anexo" : "anexos"}` : ""}
                    </div>
                  </td>
                  <td>{m.tela_nome || (m.tipo === "PROCESSO" ? "Processo novo" : "—")}</td>
                  <td className={m.prioridade === "URGENTE" || m.prioridade === "ALTA" ? "font-semibold text-erro" : ""}>
                    {ROTULO_PRIORIDADE[m.prioridade]}
                  </td>
                  <td>
                    <Etiqueta cor={SITUACAO[m.situacao].cor}>{SITUACAO[m.situacao].r}</Etiqueta>
                    {m.versao && <div className="text-[12px] text-suave">versão {m.versao}</div>}
                  </td>
                  <td>{m.criado_por_nome || "—"}{m.loja ? <div className="text-[12px] text-suave">{m.loja}</div> : null}</td>
                  <td className="whitespace-nowrap">{quando(m.atualizada_em)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Cartao>
      )}
    </div>
  );
}
