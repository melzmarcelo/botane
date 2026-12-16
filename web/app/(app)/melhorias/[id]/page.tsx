"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { EscolhaDeAnexos } from "@/components/anexos-financeiro";
import { useAviso } from "@/components/aviso-flutuante";
import CabecalhoTela from "@/components/cabecalho-tela";
import { Aviso, Carregando, Cartao, Etiqueta, Modal } from "@/components/ui";
import {
  PRIORIDADES, ROTULO_PRIORIDADE, ROTULO_TIPO, SITUACAO, SITUACOES,
  abrirAnexoMelhoria, anexarNaMelhoria, comentarMelhoria, excluirAnexoMelhoria, mudarMelhoria, quando, verMelhoria,
  type AnexoMelhoria, type Melhoria, type Prioridade, type Situacao,
} from "@/lib/melhorias";
import { useSessao } from "@/lib/sessao";

/**
 * Um pedido de melhoria: o que foi pedido, os anexos e a conversa até ir ao ar (15/12/2026, migração 223).
 * 🔑 Quem gere (`melhorias.gerir`) muda situação, prioridade e versão. Quem abriu cancela enquanto está aberto e,
 * quando está no ar (ou esperando por ele), confirma ou devolve. Responder um pedido "aguardando você" o devolve à
 * análise sozinho. O que o Claude escreve pelo conector aparece marcado.
 */
const tamanho = (b: number) => (b >= 1024 * 1024 ? `${(b / 1024 / 1024).toFixed(1).replace(".", ",")} MB`
  : `${Math.max(1, Math.round(b / 1024))} KB`);

function Miniatura({ a, aoAbrir }: { a: AnexoMelhoria; aoAbrir: (a: AnexoMelhoria, url: string) => void }) {
  const [url, setUrl] = useState<string | null>(null);
  const foto = a.tipo.startsWith("image/");
  useEffect(() => {
    if (!foto) return;
    let viva = true;
    let feita: string | null = null;
    abrirAnexoMelhoria(a.id).then((u) => { feita = u; if (viva) setUrl(u); else URL.revokeObjectURL(u); })
      .catch(() => undefined);
    return () => { viva = false; if (feita) URL.revokeObjectURL(feita); };
  }, [a.id, foto]);
  return (
    <button type="button" data-anexo={a.id} title={a.nome_original || ""}
            onClick={async () => aoAbrir(a, url ?? await abrirAnexoMelhoria(a.id))}
            className="flex h-24 w-28 flex-col items-center justify-center overflow-hidden rounded-lg border border-linha bg-superficie2 text-[12px]">
      {foto && url ? <img src={url} alt={a.nome_original || "foto"} className="h-full w-full object-cover" />
        : <span className="px-2 text-center">{foto ? "…" : "PDF"}<br />{a.nome_original}</span>}
    </button>
  );
}

export default function DetalheMelhoria() {
  const { id: idTexto } = useParams<{ id: string }>();
  const id = Number(idTexto);
  const { eu, pode } = useSessao();
  const aviso = useAviso();
  const gere = pode("melhorias.gerir");
  const [m, setM] = useState<Melhoria | null>(null);
  const [erro, setErro] = useState("");
  const [texto, setTexto] = useState("");
  const [arquivos, setArquivos] = useState<File[]>([]);
  const [ocupado, setOcupado] = useState(false);
  const [vendo, setVendo] = useState<{ a: AnexoMelhoria; url: string } | null>(null);
  const [nova, setNova] = useState<{ situacao: Situacao; prioridade: Prioridade; versao: string } | null>(null);

  const carregar = useCallback(async () => {
    try {
      const d = await verMelhoria(id);
      setM(d);
      setNova({ situacao: d.situacao, prioridade: d.prioridade, versao: d.versao ?? "" });
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Falha ao carregar");
    }
  }, [id]);
  useEffect(() => { void carregar(); }, [carregar]);

  async function comentar() {
    if (!texto.trim() && !arquivos.length) return;
    setOcupado(true);
    try {
      let idEvento: number | undefined;
      if (texto.trim()) idEvento = (await comentarMelhoria(id, texto.trim())).id;
      if (arquivos.length) {
        const falhas = await anexarNaMelhoria(id, arquivos, idEvento);
        if (falhas.length) aviso.erro(`Não foram: ${falhas.join("; ")}`);
      }
      setTexto(""); setArquivos([]);
      aviso.sucesso("Gravado.");
      await carregar();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível gravar");
    } finally {
      setOcupado(false);
    }
  }

  async function mudar(dados: Parameters<typeof mudarMelhoria>[1], frase: string) {
    setOcupado(true);
    try {
      await mudarMelhoria(id, { ...dados, texto: texto.trim() || undefined });
      setTexto("");
      aviso.sucesso(frase);
      await carregar();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível mudar");
    } finally {
      setOcupado(false);
    }
  }

  async function excluir(a: AnexoMelhoria) {
    try {
      await excluirAnexoMelhoria(a.id);
      setVendo(null);
      aviso.sucesso("Anexo excluído.");
      await carregar();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível excluir");
    }
  }

  if (erro) return <Aviso tipo="erro">{erro}</Aviso>;
  if (!m || !nova) return <Carregando />;
  const autor = eu?.id === m.criado_por;
  const anexosDoPedido = m.anexos.filter((a) => !a.id_evento);
  const anexosDe = (idEvento: number) => m.anexos.filter((a) => a.id_evento === idEvento);
  const mudouAlgo = nova.situacao !== m.situacao || nova.prioridade !== m.prioridade || nova.versao !== (m.versao ?? "");

  return (
    <div className="flex flex-col gap-5">
      <CabecalhoTela
        caminho="Administração ▸ Melhorias"
        titulo={<>Nº {m.id} · {m.titulo}</>}
        acoes={<Link href="/melhorias" className="btn">Voltar</Link>}
      >
        <div className="mt-2 flex flex-wrap items-center gap-2 text-[13.5px]" id="melhoria-selos">
          <Etiqueta cor={SITUACAO[m.situacao].cor}>{SITUACAO[m.situacao].r}</Etiqueta>
          <span>{ROTULO_TIPO[m.tipo]}</span>
          <span className="text-suave">·</span>
          <span>{m.tela_nome || (m.tipo === "PROCESSO" ? "Processo novo" : "sem tela")}</span>
          <span className="text-suave">·</span>
          <span className={m.prioridade === "URGENTE" || m.prioridade === "ALTA" ? "font-semibold text-erro" : ""}>
            Prioridade {ROTULO_PRIORIDADE[m.prioridade].toLowerCase()}
          </span>
          {m.versao && <><span className="text-suave">·</span><span>versão {m.versao}</span></>}
        </div>
      </CabecalhoTela>

      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <div className="flex min-w-0 flex-col gap-5">
          <Cartao>
            <p className="text-[13px] text-suave">
              Aberto por {m.criado_por_nome || "—"}{m.loja ? ` (${m.loja})` : ""} em {quando(m.criado_em)}
              {m.tela && <> · <Link className="link-acao" href={m.tela}>abrir a tela</Link></>}
            </p>
            <p className="mt-3 whitespace-pre-wrap text-[15px] leading-relaxed" id="melhoria-descricao">{m.descricao}</p>
            {anexosDoPedido.length > 0 && (
              <div className="mt-4 flex flex-wrap gap-2" id="melhoria-anexos">
                {anexosDoPedido.map((a) => <Miniatura key={a.id} a={a} aoAbrir={(x, url) => setVendo({ a: x, url })} />)}
              </div>
            )}
          </Cartao>

          <Cartao titulo="Conversa">
            {!m.eventos.length ? <p className="text-[14px] text-suave">Ninguém escreveu ainda.</p> : (
              <ol className="flex flex-col divide-y divide-[var(--borda)]" id="melhoria-eventos">
                {m.eventos.map((e) => (
                  <li key={e.id} className="py-3" data-evento={e.id}>
                    <div className="flex flex-wrap items-center gap-2 text-[13px] text-suave">
                      <span className="font-semibold text-tinta">
                        {e.pelo_conector ? `Claude${e.criado_por_nome ? ` (pelo conector de ${e.criado_por_nome})` : ""}`
                          : e.criado_por_nome || "—"}
                      </span>
                      <span>{quando(e.criado_em)}</span>
                      {e.para_situacao && (
                        <span>mudou para <b className="text-tinta">{SITUACAO[e.para_situacao].r}</b></span>
                      )}
                    </div>
                    {e.texto && <p className="mt-1 whitespace-pre-wrap text-[14.5px] leading-relaxed">{e.texto}</p>}
                    {anexosDe(e.id).length > 0 && (
                      <div className="mt-2 flex flex-wrap gap-2">
                        {anexosDe(e.id).map((a) => <Miniatura key={a.id} a={a} aoAbrir={(x, url) => setVendo({ a: x, url })} />)}
                      </div>
                    )}
                  </li>
                ))}
              </ol>
            )}
            <div className="mt-3 flex flex-col gap-2 border-t border-linha pt-3">
              <textarea className="campo" rows={4} id="melhoria-comentario" value={texto}
                        placeholder={m.situacao === "AGUARDANDO" && autor ? "Responda aqui o que foi perguntado"
                          : "Escreva um comentário"}
                        onChange={(e) => setTexto(e.target.value)} />
              <EscolhaDeAnexos id="melhoria-comentario-anexos" arquivos={arquivos} aoMudar={setArquivos} />
              <button type="button" className="btn btn-primario self-start" id="melhoria-comentar"
                      disabled={ocupado || (!texto.trim() && !arquivos.length)} onClick={() => void comentar()}>
                {ocupado ? "Gravando…" : "Enviar"}
              </button>
            </div>
          </Cartao>
        </div>

        <div className="flex flex-col gap-4">
          {autor && !gere && m.situacao === "ABERTA" && (
            <Cartao titulo="Sua tarefa">
              <button type="button" className="btn" id="melhoria-cancelar" disabled={ocupado}
                      onClick={() => void mudar({ situacao: "CANCELADA" }, "Tarefa cancelada.")}>
                Cancelar a tarefa
              </button>
            </Cartao>
          )}
          {autor && (m.situacao === "NO_AR" || m.situacao === "AGUARDANDO") && (
            <Cartao titulo={m.situacao === "NO_AR" ? "Já está no ar: confira" : "Esperando você"}>
              <p className="text-[13.5px] text-suave">
                {m.situacao === "NO_AR" ? "Teste na tela. Se ficou certo, confirme; se não, devolva contando o que faltou."
                  : "Responda na conversa ao lado: a tarefa volta para a análise."}
              </p>
              {m.situacao === "NO_AR" && (
                <div className="mt-3 flex flex-wrap gap-2">
                  <button type="button" className="btn btn-primario" id="melhoria-confirmar" disabled={ocupado}
                          onClick={() => void mudar({ situacao: "CONCLUIDA" }, "Tarefa concluída.")}>
                    Ficou certo
                  </button>
                  <button type="button" className="btn" id="melhoria-devolver" disabled={ocupado || !texto.trim()}
                          title={!texto.trim() ? "Escreva na conversa o que faltou" : ""}
                          onClick={() => void mudar({ situacao: "ABERTA" }, "Tarefa devolvida.")}>
                    Ainda não
                  </button>
                </div>
              )}
            </Cartao>
          )}
          {gere && (
            <Cartao titulo="Andamento">
              <div className="flex flex-col gap-3" id="melhoria-andamento">
                <label className="flex flex-col gap-1">
                  <span className="rotulo-campo">Situação</span>
                  <select className="campo" value={nova.situacao} id="melhoria-situacao"
                          onChange={(e) => setNova({ ...nova, situacao: e.target.value as Situacao })}>
                    {SITUACOES.map((s) => <option key={s.v} value={s.v}>{s.r}</option>)}
                  </select>
                </label>
                <label className="flex flex-col gap-1">
                  <span className="rotulo-campo">Prioridade</span>
                  <select className="campo" value={nova.prioridade}
                          onChange={(e) => setNova({ ...nova, prioridade: e.target.value as Prioridade })}>
                    {PRIORIDADES.map((p) => <option key={p.v} value={p.v}>{p.r}</option>)}
                  </select>
                </label>
                <label className="flex flex-col gap-1">
                  <span className="rotulo-campo">Versão em que foi ao ar</span>
                  <input className="campo" value={nova.versao} placeholder="ex.: 1.3.136" maxLength={20}
                         onChange={(e) => setNova({ ...nova, versao: e.target.value })} />
                </label>
                <p className="text-[12.5px] text-suave">O que estiver escrito na conversa vai junto com a mudança.</p>
                <button type="button" className="btn btn-primario" id="melhoria-salvar-andamento"
                        disabled={ocupado || !mudouAlgo}
                        onClick={() => void mudar({
                          situacao: nova.situacao !== m.situacao ? nova.situacao : undefined,
                          prioridade: nova.prioridade !== m.prioridade ? nova.prioridade : undefined,
                          versao: nova.versao !== (m.versao ?? "") ? nova.versao : undefined,
                        }, "Andamento atualizado.")}>
                  Atualizar
                </button>
              </div>
            </Cartao>
          )}
        </div>
      </div>

      {vendo && (
        <Modal titulo={vendo.a.nome_original || "Anexo"} aoFechar={() => setVendo(null)} largura="900px">
          <div className="flex flex-col gap-2">
            <div className="flex flex-wrap items-center justify-between gap-2 text-[13px] text-suave">
              <span>{tamanho(vendo.a.bytes)} · {vendo.a.criado_por_nome || "—"} · {quando(vendo.a.criado_em)}</span>
              <span className="flex gap-3">
                <a className="link-acao" href={vendo.url} target="_blank" rel="noreferrer">abrir em outra aba</a>
                {(gere || vendo.a.criado_por === eu?.id) && (
                  <button type="button" className="link-acao text-erro" onClick={() => void excluir(vendo.a)}>excluir</button>
                )}
              </span>
            </div>
            {vendo.a.tipo.startsWith("image/")
              ? <img src={vendo.url} alt={vendo.a.nome_original || "foto"} className="max-h-[70vh] w-full object-contain" />
              : <iframe src={vendo.url} title="anexo" className="h-[70vh] w-full rounded border border-linha" />}
          </div>
        </Modal>
      )}
    </div>
  );
}
