"use client";

/**
 * "Apontar produto" (migração 175; era "Vincular ao cadastro"): um item que entrou SÓ com a descrição (ordem de
 * compra, inventário e, desde a 232, remessa) passa a ser um produto do cadastro.
 * 🔑 (17/12/2026, melhoria #8, dono) O nome mudou: "vincular" se confundia com o vínculo de códigos das notas e do PDV,
 * e isto não cria vínculo nenhum — só diz qual produto do cadastro é aquele item.
 *
 * 🔑 Pedido do dono (02/12/2026): *"colocaria somente uma descrição para posterior ajuste/cadastro"*.
 * A janela busca o produto; se ele ainda não existe, "Cadastrar o produto" abre o cadastro numa aba nova já
 * com a descrição no nome, e depois é só buscar aqui. Na ordem de compra, a unidade pode precisar mudar
 * (o produto se pede em outras): a janela mostra as dele.
 */

import { FormEvent, useMemo, useState } from "react";

import BuscaCadastro, { rotuloProduto } from "@/components/busca-cadastro";
import { Aviso, Campo, Modal } from "@/components/ui";
import { fonteProdutos } from "@/lib/busca-cadastro";
import { opcoesDoProduto } from "@/lib/ordens-compra";

export default function VincularCadastro({ descricao, filtro = "", unidadeAtual, aoVincular, aoFechar }: {
  /** O que foi escrito no lugar do produto. */
  descricao: string;
  /** Filtro extra da busca de produtos (ex.: só os comprados). */
  filtro?: string;
  /** Na ordem de compra: a unidade do pedido. Sem ela (inventário), não pergunta unidade. */
  unidadeAtual?: string;
  aoVincular: (idProduto: number, um: string | null) => Promise<void>;
  aoFechar: () => void;
}) {
  const fonte = useMemo(() => fonteProdutos(filtro, { comInativos: true }), [filtro]);
  const [produto, setProduto] = useState<{ id: number; rotulo: string } | null>(null);
  const [unidades, setUnidades] = useState<string[]>([]);
  const [um, setUm] = useState("");
  const [erro, setErro] = useState("");
  const [ocupado, setOcupado] = useState(false);

  async function escolher(id: number, rotulo: string) {
    setProduto({ id, rotulo });
    setErro("");
    if (unidadeAtual === undefined) return;
    try {
      const o = await opcoesDoProduto(id);
      const lista = o.unidades.map((u) => u.um);
      setUnidades(lista);
      setUm(lista.some((x) => x.toUpperCase() === unidadeAtual.toUpperCase()) ? unidadeAtual : (o.um_padrao ?? lista[0] ?? ""));
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Não foi possível carregar o produto");
    }
  }

  async function gravar(e: FormEvent) {
    e.preventDefault();
    if (!produto) return;
    setErro("");
    setOcupado(true);
    try {
      await aoVincular(produto.id, unidadeAtual !== undefined && um ? um : null);
    } catch (x) {
      setErro(x instanceof Error ? x.message : "Não foi possível apontar o produto");
      setOcupado(false);
    }
  }

  const mudouUnidade = unidadeAtual !== undefined && !!um && um.toUpperCase() !== unidadeAtual.toUpperCase();

  return (
    <Modal titulo="Apontar o produto" descricao={`“${descricao}”`} aoFechar={aoFechar} largura="560px">
      <form onSubmit={gravar} className="flex flex-col gap-4" id="vincular-form">
        {erro && <Aviso tipo="erro">{erro}</Aviso>}
        <Campo rotulo="Qual produto do cadastro é este?">
          <BuscaCadastro id="vincular-produto" fonte={fonte} selecionado={produto} autoFocus sugerirAoDigitar
                         aoEscolher={(i) => {
                           if (i) void escolher(i.id, rotuloProduto(i.codigo, i.nome));
                           else { setProduto(null); setUnidades([]); }
                         }} />
        </Campo>
        <p className="text-[13px] text-suave">
          Ainda não está no cadastro?{" "}
          <a className="font-semibold text-erva underline underline-offset-2" id="vincular-cadastrar"
             href={`/produtos/novo?nome=${encodeURIComponent(descricao)}`} target="_blank" rel="noopener">
            Cadastrar o produto
          </a>{" "}
          (abre numa aba nova, já com a descrição) e depois busque aqui.
        </p>
        {produto && unidadeAtual !== undefined && !!unidades.length && (
          <Campo rotulo="Unidade do pedido"
                 dica={mudouUnidade ? `O pedido estava em ${unidadeAtual}, que este produto não usa: confira a quantidade.` : undefined}>
            <select className="campo" id="vincular-um" value={um} onChange={(e) => setUm(e.target.value)}>
              {unidades.map((u) => <option key={u} value={u}>{u}</option>)}
            </select>
          </Campo>
        )}
        <div className="flex flex-wrap justify-end gap-2">
          <button type="button" className="btn btn-secundario" onClick={aoFechar}>Voltar</button>
          <button className="btn btn-primario" id="vincular-gravar" disabled={!produto || ocupado}>
            {ocupado ? "Apontando…" : "Apontar"}
          </button>
        </div>
      </form>
    </Modal>
  );
}
