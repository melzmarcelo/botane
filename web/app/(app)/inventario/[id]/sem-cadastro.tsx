"use client";

/**
 * Itens SEM CADASTRO na contagem (migração 175): o que está na prateleira e não existe no sistema.
 *
 * 🔑 Pedido do dono (02/12/2026): *"colocaria somente uma descrição para posterior ajuste/cadastro"*.
 * Só a descrição, o local, o que se contou e (se quiser) quanto pedir. Não mexe no estoque. Com a contagem
 * ABERTA, "vincular ao cadastro" o transforma numa linha normal; fechada, só registra o produto (e o pedido
 * que foi para a ordem em texto livre é vinculado junto).
 */

import { FormEvent, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import { Aviso, Campo, Etiqueta, Modal } from "@/components/ui";
import VincularCadastro from "@/components/vincular-cadastro";
import {
  corrigirSemCadastro,
  type DadosSemCadastro,
  incluirSemCadastro,
  type ItemSemCadastro,
  tirarSemCadastro,
  vincularSemCadastro,
} from "@/lib/inventario";
import { qtd } from "@/lib/numeros";

const numero = (t: string) => {
  const v = t.trim().replace(",", ".");
  return v === "" ? null : Number(v);
};
const campoDe = (v: number | null) => (v === null || v === undefined ? "" : String(Number(v)).replace(".", ","));

export function JanelaSemCadastro<T>({ idInventario, locais, siglas, item, aoFechar, aoGravar }: {
  idInventario: string;
  locais: { id: number; nome: string }[];
  siglas: string[];
  /** Nulo = novo; senão, corrige este. */
  item: ItemSemCadastro | null;
  aoFechar: () => void;
  aoGravar: (contagem: T) => void;
}) {
  const [descricao, setDescricao] = useState(item?.descricao ?? "");
  const [idLocal, setIdLocal] = useState<number | "">(item?.id_local ?? (locais.length === 1 ? locais[0].id : ""));
  const [contada, setContada] = useState(campoDe(item?.qtd_contada ?? null));
  const [um, setUm] = useState(item?.um ?? "UN");
  const [pedir, setPedir] = useState(campoDe(item?.qtd_pedir ?? null));
  const [umPedir, setUmPedir] = useState(item?.um_pedir ?? item?.um ?? "UN");
  const [observacao, setObservacao] = useState(item?.observacao ?? "");
  const [erro, setErro] = useState("");
  const [ocupado, setOcupado] = useState(false);

  async function gravar(e: FormEvent) {
    e.preventDefault();
    const c = numero(contada);
    const p = numero(pedir);
    if ((c !== null && (!Number.isFinite(c) || c < 0)) || (p !== null && (!Number.isFinite(p) || p < 0))) {
      setErro("Quantidade inválida.");
      return;
    }
    const d: DadosSemCadastro = {
      descricao: descricao.trim(), id_local: idLocal === "" ? null : idLocal,
      qtd_contada: c, um: c !== null ? um : null, qtd_pedir: p || null, um_pedir: p ? umPedir : null,
      observacao: observacao.trim() || null,
    };
    setErro("");
    setOcupado(true);
    try {
      aoGravar(item ? await corrigirSemCadastro<T>(idInventario, item.id, d)
                    : await incluirSemCadastro<T>(idInventario, d));
    } catch (x) {
      setErro(x instanceof Error ? x.message : "Não foi possível gravar");
      setOcupado(false);
    }
  }

  return (
    <Modal titulo={item ? "Corrigir item sem cadastro" : "Item sem cadastro"}
           descricao="O que está na prateleira e não existe no sistema. Não mexe no estoque: depois ele é vinculado ao produto cadastrado."
           aoFechar={aoFechar} largura="560px">
      <form onSubmit={gravar} className="flex flex-col gap-4" id="sem-cadastro-form">
        {erro && <Aviso tipo="erro">{erro}</Aviso>}
        <Campo rotulo="Descrição">
          <input className="campo" id="sem-cadastro-descricao" required minLength={2} maxLength={160} autoFocus
                 placeholder="Ex.: papel manteiga 40 cm" value={descricao} onChange={(e) => setDescricao(e.target.value)} />
        </Campo>
        {locais.length > 1 && (
          <Campo rotulo="Onde foi achado">
            <select className="campo" id="sem-cadastro-local" required value={idLocal}
                    onChange={(e) => setIdLocal(e.target.value ? Number(e.target.value) : "")}>
              <option value="">Escolha…</option>
              {locais.map((l) => <option key={l.id} value={l.id}>{l.nome}</option>)}
            </select>
          </Campo>
        )}
        <div className="grid grid-cols-2 gap-3">
          <Campo rotulo="Contei" opcional>
            <div className="flex gap-2">
              <input className="campo mono min-w-0 flex-1 text-right" id="sem-cadastro-qtd" inputMode="decimal"
                     value={contada} onChange={(e) => setContada(e.target.value)} />
              <select className="campo w-[88px]" id="sem-cadastro-um" value={um} onChange={(e) => setUm(e.target.value)}>
                {siglas.map((s) => <option key={s} value={s}>{s}</option>)}
              </select>
            </div>
          </Campo>
          <Campo rotulo="Pedir p/ compra" opcional>
            <div className="flex gap-2">
              <input className="campo mono min-w-0 flex-1 text-right" id="sem-cadastro-pedir" inputMode="decimal"
                     value={pedir} onChange={(e) => setPedir(e.target.value)} />
              <select className="campo w-[88px]" id="sem-cadastro-um-pedir" value={umPedir}
                      onChange={(e) => setUmPedir(e.target.value)}>
                {siglas.map((s) => <option key={s} value={s}>{s}</option>)}
              </select>
            </div>
          </Campo>
        </div>
        <Campo rotulo="Observação" opcional>
          <input className="campo" id="sem-cadastro-obs" maxLength={300} value={observacao}
                 onChange={(e) => setObservacao(e.target.value)} />
        </Campo>
        <p className="text-[13px] text-suave">Ao fechar a contagem, o pedido vai para a ordem de compra como item fora do cadastro.</p>
        <div className="flex flex-wrap justify-end gap-2">
          <button type="button" className="btn btn-secundario" onClick={aoFechar}>Voltar</button>
          <button className="btn btn-primario" id="sem-cadastro-gravar" disabled={ocupado || descricao.trim().length < 2}>
            {ocupado ? "Gravando…" : item ? "Gravar" : "Incluir"}
          </button>
        </div>
      </form>
    </Modal>
  );
}

export function ListaSemCadastro<T>({ idInventario, itens, aberto, podeMexer, mostrarLocal, aoCorrigir, aoMudar }: {
  idInventario: string;
  itens: ItemSemCadastro[];
  aberto: boolean;
  podeMexer: boolean;
  mostrarLocal: boolean;
  aoCorrigir: (item: ItemSemCadastro) => void;
  aoMudar: (contagem: T) => void;
}) {
  const aviso = useAviso();
  const [vinculando, setVinculando] = useState<ItemSemCadastro | null>(null);
  if (!itens.length) return null;

  async function tirar(i: ItemSemCadastro) {
    try {
      aoMudar(await tirarSemCadastro<T>(idInventario, i.id));
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível tirar");
    }
  }

  return (
    <section aria-label="itens sem cadastro" id="lista-sem-cadastro">
      <h2 className="mb-2 text-[16px] font-bold">Itens sem cadastro <span className="font-normal text-suave">({itens.length})</span></h2>
      <ul className="flex flex-col gap-2.5">
        {itens.map((i) => (
          <li key={i.id} data-sem-cadastro={i.id} className="rounded border border-dashed border-linha bg-superficie p-3.5">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div className="min-w-0">
                <p className="text-[15.5px] font-semibold leading-tight">{i.descricao}</p>
                <p className="mt-0.5 text-[13px] text-suave">
                  {mostrarLocal && i.local ? `${i.local} · ` : ""}
                  {i.qtd_contada !== null ? <>contado <b className="mono">{qtd(i.qtd_contada)}</b> {i.um}</> : "não contado"}
                  {i.qtd_pedir ? <> · pedir <b className="mono">{qtd(i.qtd_pedir)}</b> {i.um_pedir}</> : null}
                  {i.criado_por ? ` · por ${i.criado_por}` : ""}
                </p>
                {i.observacao && <p className="mt-0.5 text-[13px] text-suave">{i.observacao}</p>}
                {!aberto && i.qtd_pedir && (
                  <p className="mt-0.5 text-[13px]">
                    {i.id_ordem_item ? <span className="text-erva">o pedido foi para a ordem de compra</span>
                      : i.pedir_falha ? <span className="text-erro">o pedido não entrou: {i.pedir_falha}</span> : null}
                  </p>
                )}
              </div>
              {i.id_produto
                ? <Etiqueta cor="erva">{i.id_item ? "virou linha da contagem" : "vinculado"}: {i.produto}</Etiqueta>
                : <Etiqueta cor="alerta">sem cadastro</Etiqueta>}
            </div>
            {podeMexer && !i.id_produto && (
              <div className="mt-2 flex flex-wrap gap-3 text-[13.5px]">
                <button type="button" className="link-acao" data-acao="vincular" onClick={() => setVinculando(i)}>
                  vincular ao cadastro
                </button>
                {aberto && (
                  <>
                    <button type="button" className="link-acao" data-acao="corrigir" onClick={() => aoCorrigir(i)}>corrigir</button>
                    <button type="button" className="link-acao" data-acao="tirar" onClick={() => void tirar(i)}>tirar</button>
                  </>
                )}
              </div>
            )}
          </li>
        ))}
      </ul>
      {vinculando && (
        <VincularCadastro descricao={vinculando.descricao} aoFechar={() => setVinculando(null)}
                          aoVincular={async (idProduto) => {
                            const nova = await vincularSemCadastro<T>(idInventario, vinculando.id, idProduto);
                            setVinculando(null);
                            aoMudar(nova);
                            aviso.sucesso(aberto
                              ? "Vinculado: agora é uma linha da contagem, com o que foi contado."
                              : "Vinculado ao produto. A contagem já fechou: para acertar o estoque, lance um ajuste ou uma entrada.");
                          }} />
      )}
    </section>
  );
}
