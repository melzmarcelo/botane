"use client";

import { FormEvent, useEffect, useMemo, useState } from "react";

import BuscaCadastro from "@/components/busca-cadastro";
import { Aviso, Campo, Modal } from "@/components/ui";
import { fonteFornecedores, fonteProdutos } from "@/lib/busca-cadastro";
import { qtd, textoParaNumero } from "@/lib/numeros";
import {
  corrigirItem,
  FILTRO_COMPRADOS,
  marcarComprado,
  opcoesDoProduto,
  OrdemItem,
  qtdParaCampo,
  unidadesDeMedida,
  Urgencia,
  URGENCIAS,
} from "@/lib/ordens-compra";

/**
 * Marcar como comprado. A quantidade já vem com o pedido: quem comprou tudo só confirma, e
 * quem achou menos troca o número — o que faltou continua na lista.
 *
 * 🔑 **O fornecedor já vem sugerido** (26/11/2026, pedido do dono): quando todos os itens têm o
 * MESMO fornecedor principal, ele entra preenchido; com principais diferentes, fica vazio e a
 * frase diz por quê — sugerir um deles gravaria fornecedor errado nos outros. Trocar ou apagar
 * continua livre.
 */
function sugestaoDeFornecedor(itens: OrdemItem[]) {
  const ids = new Set(itens.map((i) => i.id_fornecedor_principal));
  const primeiro = itens[0];
  if (ids.size === 1 && primeiro?.id_fornecedor_principal) {
    return { id: primeiro.id_fornecedor_principal, rotulo: primeiro.fornecedor_principal ?? "" };
  }
  return null;
}
export function JanelaComprar({
  itens,
  aoFechar,
  aoComprar,
}: {
  itens: OrdemItem[];
  aoFechar: () => void;
  aoComprar: (ids: number[], mensagem: string) => void;
}) {
  const fonte = useMemo(() => fonteFornecedores(), []);
  const [quantidades, setQuantidades] = useState<Record<number, string>>(() =>
    Object.fromEntries(itens.map((i) => [i.id, qtdParaCampo(i.quantidade)])));
  const sugerido = useMemo(() => sugestaoDeFornecedor(itens), [itens]);
  const [fornecedor, setFornecedor] = useState<{ id: number; rotulo: string } | null>(sugerido);
  const principais = new Set(itens.map((i) => i.id_fornecedor_principal).filter(Boolean)).size;
  const [erro, setErro] = useState("");
  const [ocupado, setOcupado] = useState(false);

  async function confirmar(e?: FormEvent) {
    e?.preventDefault();
    const linhas = itens.map((i) => ({ id: i.id, quantidade: textoParaNumero(quantidades[i.id]) ?? 0 }));
    const ruim = linhas.findIndex((l) => l.quantidade <= 0);
    if (ruim >= 0) return setErro(`Informe quanto foi comprado de ${itens[ruim].item}.`);
    setOcupado(true);
    try {
      const r = await marcarComprado(linhas, fornecedor?.id ?? null);
      aoComprar(r.ids, r.message);
    } catch (x) {
      setErro(x instanceof Error ? x.message : "Não foi possível marcar como comprado");
      setOcupado(false);
    }
  }

  return (
    <Modal titulo="Marcar como comprado" aoFechar={aoFechar} largura="560px"
           rodape={
             <div className="flex justify-end gap-2">
               <button type="button" className="btn" onClick={aoFechar}>Cancelar</button>
               <button type="button" className="btn btn-primario" id="ordem-confirmar-compra"
                       disabled={ocupado} onClick={() => void confirmar()}>
                 {ocupado ? "Marcando…" : "Confirmar"}
               </button>
             </div>
           }>
      <form onSubmit={confirmar} className="flex flex-col gap-3">
        {erro && <Aviso tipo="erro">{erro}</Aviso>}
        {itens.map((i) => {
          const n = textoParaNumero(quantidades[i.id]) ?? 0;
          const falta = Number(i.quantidade) - n;
          return (
            <div key={i.id} className="flex flex-wrap items-center gap-2">
              <span className="min-w-0 flex-1 font-medium">{i.item}</span>
              {/* ⚠️ A largura vai no invólucro: `.campo` tem `width: 100%` e ganha do `w-24`. */}
              <div className="w-24">
                <input className="campo text-right" inputMode="decimal"
                       aria-label={`quantidade comprada de ${i.item}`} data-ordem-qtd={i.id}
                       value={quantidades[i.id]}
                       // ⚠️ Quem entra aqui veio trocar o número: sem isto, digitar 7 sobre 12 dava 712.
                       onFocus={(e) => e.target.select()}
                       onChange={(e) => setQuantidades((q) => ({ ...q, [i.id]: e.target.value }))} />
              </div>
              <span className="w-10 text-suave">{i.um}</span>
              {n > 0 && falta > 0 && (
                <p className="w-full text-right text-[13px] text-suave">
                  {qtd(falta)} {i.um} continuam na lista
                </p>
              )}
            </div>
          );
        })}
        <Campo rotulo="Fornecedor" opcional>
          <BuscaCadastro id="ordem-fornecedor" fonte={fonte} selecionado={fornecedor}
                         sugerirAoDigitar
                         aoEscolher={(f) => setFornecedor(f ? { id: f.id, rotulo: f.nome } : null)} />
        </Campo>
        {sugerido && fornecedor?.id === sugerido.id && (
          <p className="-mt-1 text-[13px] text-suave" id="ordem-fornecedor-sugerido">
            {itens.length === 1 ? "Fornecedor principal do produto." : "Fornecedor principal de todos os itens."}
          </p>
        )}
        {!sugerido && principais > 1 && (
          <p className="-mt-1 text-[13px] text-alerta" id="ordem-fornecedor-diferentes">
            Os itens têm fornecedores principais diferentes: escolha de quem comprou, ou marque cada
            fornecedor separado.
          </p>
        )}
        <p className="text-[13px] text-suave">
          Isto não mexe no estoque. A mercadoria entra quando a nota for lançada.
        </p>
      </form>
    </Modal>
  );
}

/**
 * Corrigir o pedido da ordem de compra.
 *
 * 🔑 216 (14/12/2026, pedido do dono): *"ao corrigir um item, permitir alterar o item e o fornecedor; neste ajuste
 * solicitar o motivo e gravar a informação que este item foi alterado por tal pessoa"*. O motivo é pedido em toda
 * correção; a API o exige quando o produto ou o fornecedor mudam. Quem alterou, quando e por quê aparece na lista.
 */
export function JanelaCorrigir({
  item,
  aoFechar,
  aoSalvar,
  soQuantidade = false,
}: {
  /** Lote 4 (17/12/2026): quem pediu, com o pedido já aprovado — muda quantidade, urgência e observação. */
  soQuantidade?: boolean;
  item: OrdemItem;
  aoFechar: () => void;
  aoSalvar: (mensagem: string) => void;
}) {
  const fonteProd = useMemo(() => fonteProdutos(FILTRO_COMPRADOS, { comInativos: true }), []);
  const fonteForn = useMemo(() => fonteFornecedores(), []);
  const [produto, setProduto] = useState<{ id: number; rotulo: string } | null>(
    item.id_produto ? { id: item.id_produto, rotulo: item.codigo ? `${item.codigo} · ${item.item}` : item.item } : null);
  // O fornecedor ESCOLHIDO para este item (não o principal do produto, que só aparece como dica).
  const [fornecedor, setFornecedor] = useState<{ id: number; rotulo: string } | null>(
    item.fornecedor_escolhido && item.id_fornecedor_principal
      ? { id: item.id_fornecedor_principal, rotulo: item.fornecedor_principal ?? "" } : null);
  const [quantidade, setQuantidade] = useState(qtdParaCampo(item.quantidade));
  const [um, setUm] = useState(item.um);
  const [observacao, setObservacao] = useState(item.observacao ?? "");
  const [urgencia, setUrgencia] = useState<Urgencia>(item.urgencia);
  const [motivo, setMotivo] = useState("");
  const [unidades, setUnidades] = useState<string[]>([item.um]);
  const [erro, setErro] = useState("");
  const [ocupado, setOcupado] = useState(false);
  const idProduto = produto?.id ?? item.id_produto;

  useEffect(() => {
    const pedir = idProduto
      ? opcoesDoProduto(idProduto).then((o) => o.unidades.map((u) => u.um))
      : unidadesDeMedida().then((l) => l.map((u) => u.sigla));
    pedir
      .then((l) => {
        if (!l.length) return;
        // Produto trocado: a unidade de antes pode não servir — fica a primeira do novo.
        if (idProduto !== item.id_produto) setUm((atual) => (l.includes(atual) ? atual : l[0]));
        setUnidades(l.includes(item.um) || idProduto !== item.id_produto ? l : [item.um, ...l]);
      })
      .catch((e) => setErro(e instanceof Error ? e.message : "Falha ao carregar as unidades"));
  }, [idProduto, item.id_produto, item.um]);

  async function salvar(e?: FormEvent) {
    e?.preventDefault();
    const n = textoParaNumero(quantidade);
    if (!n || n <= 0) return setErro("Informe a quantidade.");
    if (motivo.trim().length < 3) return setErro("Informe o motivo da correção.");
    setOcupado(true);
    try {
      const r = await corrigirItem(item.id, {
        quantidade: n, um, observacao: observacao.trim() || null, urgencia, motivo: motivo.trim(),
        ...(produto && produto.id !== item.id_produto ? { id_produto: produto.id } : {}),
        id_fornecedor: fornecedor?.id ?? null,
      });
      aoSalvar(r.message);
    } catch (x) {
      setErro(x instanceof Error ? x.message : "Não foi possível corrigir");
      setOcupado(false);
    }
  }

  return (
    <Modal titulo={`Corrigir: ${item.item}`} aoFechar={aoFechar} largura="560px"
           rodape={
             <div className="flex justify-end gap-2">
               <button type="button" className="btn" onClick={aoFechar}>Cancelar</button>
               <button type="button" className="btn btn-primario" id="ordem-salvar-correcao"
                       disabled={ocupado} onClick={() => void salvar()}>Salvar</button>
             </div>
           }>
      <form onSubmit={salvar} className="flex flex-col gap-3">
        {erro && <Aviso tipo="erro">{erro}</Aviso>}
        {soQuantidade && (
          <Aviso tipo="info">
            Pedido já aprovado: diminuir segue aprovado; <b>aumentar volta para aprovação</b>. Trocar produto,
            unidade ou fornecedor é com quem aprova.
          </Aviso>
        )}
        <Campo rotulo="Produto">
          <BuscaCadastro id="ordem-corrigir-produto" fonte={fonteProd} selecionado={produto} sugerirAoDigitar
                         disabled={soQuantidade}
                         aoEscolher={(i) => setProduto(i ? { id: i.id, rotulo: i.codigo ? `${i.codigo} · ${i.nome}` : i.nome } : null)} />
        </Campo>
        {item.fora_do_cadastro && !produto && (
          <p className="-mt-1 text-[13px] text-suave">Pedido fora do cadastro: “{item.item}”.</p>
        )}
        <div className="grid grid-cols-2 gap-3">
          <Campo rotulo="Quantidade">
            <input className="campo" id="ordem-corrigir-qtd" inputMode="decimal" value={quantidade}
                   onChange={(e) => setQuantidade(e.target.value)} />
          </Campo>
          <Campo rotulo="Unidade">
            <select className="campo" id="ordem-corrigir-um" value={um} disabled={soQuantidade}
                    onChange={(e) => setUm(e.target.value)}>
              {unidades.map((s) => <option key={s} value={s}>{s}</option>)}
            </select>
          </Campo>
        </div>
        <Campo rotulo="Fornecedor" opcional>
          <BuscaCadastro id="ordem-corrigir-fornecedor" fonte={fonteForn} selecionado={fornecedor} sugerirAoDigitar
                         disabled={soQuantidade}
                         aoEscolher={(f) => setFornecedor(f ? { id: f.id, rotulo: f.nome } : null)} />
        </Campo>
        {!fornecedor && item.fornecedor_principal && !item.fornecedor_escolhido && (
          <p className="-mt-1 text-[13px] text-suave">Sem escolher, vale o principal do produto: {item.fornecedor_principal}.</p>
        )}
        <Campo rotulo="Para quando?">
          <select className="campo" id="ordem-corrigir-urgencia" value={urgencia}
                  onChange={(e) => setUrgencia(e.target.value as Urgencia)}>
            {URGENCIAS.map((u) => <option key={u.valor} value={u.valor}>{u.rotulo}</option>)}
          </select>
        </Campo>
        <Campo rotulo="Observação" opcional>
          <input className="campo" maxLength={300} value={observacao}
                 onChange={(e) => setObservacao(e.target.value)} />
        </Campo>
        <Campo rotulo="Motivo da correção" dica="Fica no item, com o seu nome: “alterado por …”.">
          <input className="campo" id="ordem-corrigir-motivo" maxLength={300} value={motivo}
                 placeholder="ex.: o fornecedor de sempre está sem; troquei pela marca X"
                 onChange={(e) => setMotivo(e.target.value)} />
        </Campo>
      </form>
    </Modal>
  );
}
