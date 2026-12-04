"use client";

import { useEffect, useState } from "react";
import { useSessao } from "@/lib/sessao";
import { useAviso } from "@/components/aviso-flutuante";
import { Aviso, Cartao, SeletorDeArquivos, Vazio } from "@/components/ui";
import Voltar from "@/components/voltar";
import ExplicaTela from "@/components/explica-tela";
import * as catalogos from "@/lib/catalogos";
import { casar, enviarFoto, type Casamento } from "@/lib/fotos-em-lote";
import TabelaDoLote, { type EstadoDoEnvio } from "./tabela-do-lote";

/**
 * Fotos de produto em lote, ligadas pelo nome do arquivo (04/12/2026).
 *
 * 🔑 Pedido do dono: 158 produtos sem foto no Cardápio Botané. A pessoa escolhe as fotos
 * (`CROISSANT CREAM.jpg`), o sistema mostra a qual produto cada uma vai — ignorando acento,
 * maiúsculas e extensão — e só grava depois do clique. A foto é do PRODUTO: vale em todos
 * os catálogos. Pelo Claude, o mesmo existe por link de pasta do Drive ou ZIP.
 */
const EM_PARALELO = 3;

export default function PaginaFotosEmLote() {
  const { pode } = useSessao();
  const aviso = useAviso();
  const podeEditar = pode("cadastros.produtos");

  const [arquivos, setArquivos] = useState<File[]>([]);
  const [lista, setLista] = useState<catalogos.Catalogo[]>([]);
  const [idCatalogo, setIdCatalogo] = useState<number | null>(null);
  const [escolhas, setEscolhas] = useState<Record<string, number>>({});
  const [casamento, setCasamento] = useState<Casamento | null>(null);
  const [erro, setErro] = useState("");
  const [lendo, setLendo] = useState(false);
  const [pular, setPular] = useState(true);
  const [envios, setEnvios] = useState<Record<string, EstadoDoEnvio>>({});
  const [gravando, setGravando] = useState(false);

  // O catálogo só desempata nomes repetidos; quem não vê catálogos usa a tela sem ele.
  useEffect(() => {
    catalogos.listar().then(setLista, () => setLista([]));
  }, []);

  useEffect(() => {
    if (!arquivos.length) {
      setCasamento(null);
      return;
    }
    let vivo = true;
    setLendo(true);
    setErro("");
    casar(
      arquivos.map((a) => a.name),
      idCatalogo,
      Object.entries(escolhas).map(([arquivo, id_produto]) => ({ arquivo, id_produto })),
    )
      .then((r) => vivo && setCasamento(r))
      .catch((e) => vivo && setErro(e instanceof Error ? e.message : "Não foi possível conferir os nomes"))
      .finally(() => vivo && setLendo(false));
    return () => {
      vivo = false;
    };
  }, [arquivos, idCatalogo, escolhas]);

  function escolherArquivos(fs: File[]) {
    setArquivos(fs);
    setEscolhas({});
    setEnvios({});
  }

  function escolher(arquivo: string, id: number | null) {
    setEscolhas((atual) => {
      const prox = { ...atual };
      if (id === null) delete prox[arquivo];
      else prox[arquivo] = id;
      return prox;
    });
  }

  const linhas = casamento?.itens ?? [];
  const fila = linhas.filter(
    (l) => l.produto && (l.situacao === "nova" || (l.situacao === "substitui" && !pular)) && envios[l.arquivo]?.estado !== "ok",
  );
  const r = casamento?.resumo ?? {};

  async function gravar() {
    setGravando(true);
    let ok = 0;
    let falhas = 0;
    const pendentes = [...fila];
    async function trabalhador() {
      for (let l = pendentes.shift(); l; l = pendentes.shift()) {
        const arquivo = arquivos.find((a) => a.name === l!.arquivo);
        if (!arquivo || !l.produto) continue;
        setEnvios((e) => ({ ...e, [l!.arquivo]: { estado: "enviando" } }));
        try {
          await enviarFoto(l.produto.id, arquivo);
          ok += 1;
          setEnvios((e) => ({ ...e, [l!.arquivo]: { estado: "ok" } }));
        } catch (er) {
          falhas += 1;
          const mensagem = er instanceof Error ? er.message : "falhou";
          setEnvios((e) => ({ ...e, [l!.arquivo]: { estado: "erro", mensagem } }));
        }
      }
    }
    await Promise.all(Array.from({ length: EM_PARALELO }, trabalhador));
    setGravando(false);
    if (falhas) aviso.erro(`${ok} foto(s) gravada(s), ${falhas} com erro — veja na lista.`);
    else aviso.sucesso(`${ok} foto(s) gravada(s).`);
  }

  return (
    <div className="flex flex-col gap-6">
      <header>
        <Voltar href="/produtos">produtos</Voltar>
        <h1 className="mt-1 text-[24px] font-bold tracking-tight sm:text-[30px]">Fotos em lote</h1>
        <ExplicaTela>
          Escolha várias fotos de uma vez, cada uma com o nome do produto (ex.: CROISSANT CREAM.jpg). O
          sistema liga cada arquivo ao produto de mesmo nome — ignorando acentos, maiúsculas e a extensão; vale
          também o nome no cardápio e o código. Nada é gravado antes de você conferir e clicar em gravar. A foto
          é do produto e aparece em todos os catálogos.
        </ExplicaTela>
      </header>

      {!podeEditar && <Aviso tipo="info">Você pode ver, mas gravar fotos pede a permissão de cadastro de produtos.</Aviso>}

      <Cartao titulo="1. As fotos" descricao="JPG, PNG ou WEBP. Fotos grandes são reduzidas para 1200 px antes de subir.">
        <div className="flex flex-wrap items-end gap-4">
          <SeletorDeArquivos
            id="fotos-em-lote"
            accept="image/jpeg,image/png,image/webp"
            quantos={arquivos.length}
            onEscolher={escolherArquivos}
            disabled={gravando || !podeEditar}
          />
          {lista.length > 0 && (
            <label className="text-[13.5px]">
              Desempatar nomes repetidos pelo catálogo
              <select
                className="campo mt-1.5"
                value={idCatalogo ?? ""}
                disabled={gravando}
                onChange={(e) => setIdCatalogo(e.target.value ? Number(e.target.value) : null)}
              >
                <option value="">nenhum</option>
                {lista.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.nome}
                  </option>
                ))}
              </select>
            </label>
          )}
        </div>
      </Cartao>

      {erro && <Aviso tipo="erro">{erro}</Aviso>}

      {arquivos.length > 0 && (
        <Cartao
          titulo="2. Confira"
          descricao={
            lendo
              ? "Conferindo os nomes…"
              : `${r.nova ?? 0} nova(s) · ${r.substitui ?? 0} já com foto · ${r.sem_produto ?? 0} sem produto · ` +
                `${r.varios ?? 0} com mais de um produto · ${r.repetido ?? 0} repetida(s)`
          }
        >
          {!linhas.length ? (
            <Vazio>{lendo ? "Conferindo…" : "Nenhuma foto para conferir."}</Vazio>
          ) : (
            <div className="flex flex-col gap-4">
              <label className="flex items-center gap-2 text-[14px]">
                <input type="checkbox" checked={pular} disabled={gravando} onChange={(e) => setPular(e.target.checked)} />
                Pular os produtos que já têm foto
              </label>
              <TabelaDoLote
                linhas={linhas}
                arquivos={arquivos}
                envios={envios}
                pularComFoto={pular}
                bloqueado={gravando}
                onEscolher={escolher}
              />
              {podeEditar && (
                <div>
                  <button
                    type="button"
                    className="btn btn-primario"
                    aria-busy={gravando}
                    disabled={gravando || lendo || fila.length === 0}
                    onClick={() => void gravar()}
                  >
                    {gravando ? "Gravando…" : `Gravar ${fila.length} foto(s)`}
                  </button>
                </div>
              )}
            </div>
          )}
        </Cartao>
      )}
    </div>
  );
}
