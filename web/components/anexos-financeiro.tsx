"use client";

import { useCallback, useEffect, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import { Aviso, Carregando, Modal, SeletorDeArquivos } from "@/components/ui";
import {
  abrirAnexo, enviarAnexos, excluirAnexo, listarAnexos,
  type Anexo, type OrigemAnexo,
} from "@/lib/financeiro-anexos";

/**
 * Anexos das contas a pagar e a receber (11/12/2026, pedido do dono): *"permitir upload de arquivos desde sua criação…
 * anexar algum comprovante, depois algum recibo e assim por diante"*.
 *
 * - `EscolhaDeAnexos`: no formulário de criação — escolhe os arquivos; quem cria envia depois de ter o id.
 * - `JanelaAnexos`: a lista de um lançamento — abrir, anexar mais, excluir.
 */

export const ACEITA = "image/*,application/pdf";

const tamanho = (b: number) => (b >= 1024 * 1024 ? `${(b / 1024 / 1024).toFixed(1).replace(".", ",")} MB`
  : `${Math.max(1, Math.round(b / 1024))} KB`);

export function EscolhaDeAnexos({ id, arquivos, aoMudar }: {
  id: string; arquivos: File[]; aoMudar: (fs: File[]) => void;
}) {
  return (
    <div className="flex flex-col gap-1.5">
      <SeletorDeArquivos id={id} accept={ACEITA} quantos={arquivos.length} rotulo="Anexar fotos ou PDFs"
                         onEscolher={(fs) => aoMudar([...arquivos, ...fs])} />
      {arquivos.length > 0 && (
        <ul className="flex flex-col gap-1 text-[13px]" data-anexos-escolhidos>
          {arquivos.map((a, i) => (
            <li key={`${a.name}-${i}`} className="flex items-center gap-2">
              <span className="min-w-0 truncate">{a.name}</span>
              <span className="text-suave">{tamanho(a.size)}</span>
              <button type="button" className="link-acao text-[12.5px]"
                      onClick={() => aoMudar(arquivos.filter((_, j) => j !== i))}>tirar</button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export function JanelaAnexos({ origem, id, titulo, podeMexer, extra, aoFechar, aoMudar }: {
  origem: OrigemAnexo;
  id: number;
  titulo: string;
  podeMexer: boolean;
  /** O que mais vai no topo da lista (o comprovante do pagamento, nas contas a pagar). */
  extra?: React.ReactNode;
  aoFechar: () => void;
  /** Avisado quando a quantidade muda (a lista de fora atualiza o número). */
  aoMudar?: () => void;
}) {
  const aviso = useAviso();
  const [lista, setLista] = useState<Anexo[] | null>(null);
  const [erro, setErro] = useState("");
  const [novos, setNovos] = useState<File[]>([]);
  const [ocupado, setOcupado] = useState(false);
  const [vendo, setVendo] = useState<{ anexo: Anexo; url: string } | null>(null);
  const [excluindo, setExcluindo] = useState<Anexo | null>(null);

  const carregar = useCallback(() => {
    listarAnexos(origem, id).then(setLista).catch((e) => setErro(e instanceof Error ? e.message : "Falha ao carregar"));
  }, [origem, id]);
  useEffect(() => { carregar(); }, [carregar]);
  useEffect(() => () => { if (vendo) URL.revokeObjectURL(vendo.url); }, [vendo]);

  async function enviar() {
    if (!novos.length) return;
    setOcupado(true);
    const falhas = await enviarAnexos(origem, [id], novos);
    setOcupado(false);
    if (falhas.length) aviso.erro(`Não foram: ${falhas.join("; ")}`);
    else aviso.sucesso(novos.length === 1 ? "Arquivo anexado." : `${novos.length} arquivos anexados.`);
    setNovos([]);
    carregar();
    aoMudar?.();
  }

  async function ver(a: Anexo) {
    try {
      const url = await abrirAnexo(a.id);
      setVendo((v) => { if (v) URL.revokeObjectURL(v.url); return { anexo: a, url }; });
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível abrir");
    }
  }

  async function excluir(a: Anexo) {
    setOcupado(true);
    try {
      const r = await excluirAnexo(a.id);
      aviso.sucesso(r.message);
      if (vendo?.anexo.id === a.id) setVendo(null);
      setExcluindo(null);
      carregar();
      aoMudar?.();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível excluir");
    } finally {
      setOcupado(false);
    }
  }

  return (
    <Modal titulo={titulo} aoFechar={aoFechar} largura={vendo ? "880px" : "560px"}>
      <div className="flex flex-col gap-3" id="janela-anexos">
        {erro && <Aviso tipo="erro">{erro}</Aviso>}
        {extra}
        {!lista ? <Carregando /> : !lista.length ? (
          <p className="text-[14px] text-suave">Nenhum arquivo anexado ainda.</p>
        ) : (
          <ul className="flex flex-col divide-y divide-[var(--borda)] text-[14px]" id="anexos-lista">
            {lista.map((a) => (
              <li key={a.id} data-anexo={a.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2">
                <button type="button" className="link-registro min-w-0 truncate text-left" onClick={() => void ver(a)}>
                  {a.nome_original || (a.tipo === "application/pdf" ? "documento.pdf" : "foto")}
                </button>
                <span className="text-[12.5px] text-suave">
                  {a.tipo === "application/pdf" ? "PDF" : "foto"} · {tamanho(a.bytes)} ·{" "}
                  {new Date(a.criado_em).toLocaleDateString("pt-BR")}{a.criado_por_nome ? ` · ${a.criado_por_nome}` : ""}
                </span>
                {podeMexer && (
                  excluindo?.id === a.id ? (
                    <span className="ml-auto flex items-center gap-2 text-[13px]">
                      Excluir?
                      <button type="button" className="link-acao text-erro" data-acao="confirmar-excluir-anexo"
                              disabled={ocupado} onClick={() => void excluir(a)}>sim</button>
                      <button type="button" className="link-acao" onClick={() => setExcluindo(null)}>não</button>
                    </span>
                  ) : (
                    <button type="button" className="link-acao ml-auto text-[13px]" data-acao="excluir-anexo"
                            onClick={() => setExcluindo(a)}>excluir</button>
                  )
                )}
              </li>
            ))}
          </ul>
        )}
        {vendo && (
          <div className="flex flex-col gap-1">
            <div className="flex items-center justify-between text-[13px]">
              <span className="font-semibold">{vendo.anexo.nome_original}</span>
              <span className="flex gap-3">
                <a className="link-acao" href={vendo.url} target="_blank" rel="noreferrer">abrir em outra aba</a>
                <button type="button" className="link-acao" onClick={() => setVendo(null)}>fechar</button>
              </span>
            </div>
            <iframe src={vendo.url} title="anexo" id="anexo-quadro" className="h-[60vh] w-full rounded border border-linha" />
          </div>
        )}
        {podeMexer && (
          <div className="flex flex-col gap-2 border-t border-linha pt-3">
            <EscolhaDeAnexos id="anexos-novos" arquivos={novos} aoMudar={setNovos} />
            {novos.length > 0 && (
              <button type="button" className="btn btn-primario self-start" id="anexos-enviar" disabled={ocupado}
                      onClick={() => void enviar()}>
                {ocupado ? "Enviando…" : novos.length === 1 ? "Anexar 1 arquivo" : `Anexar ${novos.length} arquivos`}
              </button>
            )}
          </div>
        )}
      </div>
    </Modal>
  );
}
