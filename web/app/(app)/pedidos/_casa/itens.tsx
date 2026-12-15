"use client";

import { useEffect, useMemo, useRef, useState } from "react";

import { CampoMoeda } from "@/components/ui";
import { moedaParaNumero, numeroParaMoeda } from "@/lib/numeros";
import {
  EXEMPLO_OBSERVACAO_ITEM, aprenderNaVenda, interpretarListaVenda, precoDoItem, produtoDaLista, produtos,
  type ItemEditado, type ProdutoParaEscolher,
} from "@/lib/orcamentos";
import { reais } from "@/lib/pedidos";

import PedidoPorLista, { type DestinoDaLista } from "../../compras/ordens/por-lista";

/**
 * Os itens do orçamento e do pedido digitado (215).
 *
 * 🔑 Produto do cadastro entra com o preço da loja (o servidor confere); o preço pode ser trocado pelo combinado com o
 * cliente. **Item livre** (decisão 10 do dono): sem cadastro, nome e preço digitados — o bolo temático, o sob medida.
 */
export default function EditorDeItens({ itens, aoMudar }: { itens: ItemEditado[]; aoMudar: (i: ItemEditado[]) => void }) {
  const [busca, setBusca] = useState("");
  const [achados, setAchados] = useState<ProdutoParaEscolher[]>([]);
  const [aberto, setAberto] = useState(false);
  const campo = useRef<HTMLInputElement>(null);
  // 🔑 (15/12/2026, pedido do dono) "Adicionar este padrão por lista no orçamento e pedido": escreve ou cola os itens,
  // confere e eles ENTRAM na lista abaixo (com o preço da loja), onde se ajusta preço e quantidade como sempre.
  // 15/12/2026 (dono): "Por lista" é a primeira opção, e a que abre — como na ordem de compra.
  const [modo, setModo] = useState<"item" | "lista">("lista");
  const atuais = useRef(itens);
  atuais.current = itens;
  const destino = useMemo<DestinoDaLista>(() => ({
    filtro: "",
    rascunho: "botane.orcamento-por-lista",
    interpretar: interpretarListaVenda,
    semUrgencia: true,
    exemploObservacao: EXEMPLO_OBSERVACAO_ITEM,
    opcoes: async (id) => {
      const p = await produtoDaLista(id);
      return { unidades: [p.um], um: p.um };
    },
    gerar: async (novos, apelidos) => {
      const lista = [...atuais.current];
      for (const n of novos) {
        const p = await produtoDaLista(n.id_produto);
        const ja = lista.findIndex((i) => i.id_produto === p.id && !i.observacao && !n.observacao);
        if (ja >= 0) lista[ja] = { ...lista[ja], quantidade: lista[ja].quantidade + n.quantidade };
        else lista.push({ id_produto: p.id, nome: p.nome, quantidade: n.quantidade, preco_unitario: p.preco === null ? 0 : null,
                          preco_cadastro: p.preco, observacao: n.observacao ?? "" });
      }
      aoMudar(lista);
      let aprendidos = 0;
      if (apelidos.length) aprendidos = (await aprenderNaVenda(apelidos).catch(() => ({ aprendidos: 0 }))).aprendidos;
      const sem = novos.length;
      return { message: `${sem === 1 ? "1 item entrou" : `${sem} itens entraram`} na lista de itens. Confira preços e quantidades abaixo.`,
               aprendidos };
    },
    pronto: (n) => `Tudo certo: ${n === 1 ? "1 item vai" : `${n} itens vão`} entrar.`,
    rotuloGerar: "Incluir os itens",
  }), [aoMudar]);

  useEffect(() => {
    if (busca.trim().length < 2) { setAchados([]); return; }
    const t = setTimeout(() => {
      produtos(busca).then((r) => { setAchados(r); setAberto(true); }).catch(() => setAchados([]));
    }, 250);
    return () => clearTimeout(t);
  }, [busca]);

  const mudar = (k: number, parte: Partial<ItemEditado>) =>
    aoMudar(itens.map((i, n) => (n === k ? { ...i, ...parte } : i)));
  const incluir = (p: ProdutoParaEscolher) => {
    const ja = itens.findIndex((i) => i.id_produto === p.id);
    if (ja >= 0) mudar(ja, { quantidade: itens[ja].quantidade + 1 });
    else aoMudar([...itens, { id_produto: p.id, nome: p.nome, quantidade: 1, preco_unitario: p.preco === null ? 0 : null,
                               preco_cadastro: p.preco, observacao: "" }]);
    setBusca(""); setAchados([]); setAberto(false);
    campo.current?.focus();
  };
  const livre = () => aoMudar([...itens, { id_produto: null, nome: busca.trim(), quantidade: 1, preco_unitario: null,
                                          preco_cadastro: null, observacao: "" }]);

  return (
    <div className="flex flex-col gap-3">
      <div role="group" aria-label="Jeito de incluir" id="casa-itens-modo"
           className="flex w-fit gap-1 rounded-lg border border-linha bg-superficie p-1">
        <button type="button" id="casa-itens-modo-lista" aria-pressed={modo === "lista"}
                className={`btn ${modo === "lista" ? "btn-primario" : "border-transparent bg-transparent"}`}
                onClick={() => setModo("lista")}>Por lista</button>
        <button type="button" id="casa-itens-modo-item" aria-pressed={modo === "item"}
                className={`btn ${modo === "item" ? "btn-primario" : "border-transparent bg-transparent"}`}
                onClick={() => setModo("item")}>Um item por vez</button>
      </div>
      {modo === "lista" ? (
        <PedidoPorLista podeAprovar destino={destino} aoPedir={() => setModo("item")} />
      ) : (
      <div className="relative flex flex-col gap-2 sm:flex-row sm:items-end">
        <label className="min-w-0 flex-1">
          <span className="rotulo-campo">Incluir produto</span>
          <input ref={campo} id="casa-busca-produto" className="campo mt-1.5" placeholder="nome ou código"
                 value={busca} onChange={(e) => setBusca(e.target.value)} onFocus={() => setAberto(true)}
                 onKeyDown={(e) => { if (e.key === "Enter" && achados[0]) { e.preventDefault(); incluir(achados[0]); } }} />
        </label>
        <button type="button" id="casa-item-livre" className="btn btn-secundario" onClick={livre}>
          + Item livre
        </button>
        {aberto && achados.length > 0 && (
          <ul className="absolute left-0 right-0 top-full z-20 mt-1 max-h-72 overflow-auto rounded-lg border border-linha bg-superficie shadow-lg"
              data-achados>
            {achados.map((p) => (
              <li key={p.id}>
                <button type="button" className="flex w-full items-center justify-between gap-3 px-3 py-2 text-left hover:bg-papel"
                        onClick={() => incluir(p)}>
                  <span>{p.nome}{p.setor && <span className="ml-2 text-[12px] text-suave">{p.setor}</span>}</span>
                  <span className="num text-[13px]">{p.preco === null ? <span className="text-alerta">sem preço</span> : reais(p.preco)}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
      )}

      {!itens.length ? (
        <p className="text-[13.5px] text-suave">Nenhum item ainda. Busque um produto ou inclua um item livre.</p>
      ) : (
        <ul className="flex flex-col divide-y divide-linha rounded-lg border border-linha" data-itens-casa>
          {itens.map((i, k) => (
            <li key={k} className="flex flex-col gap-2 p-3" data-item-casa={k}>
              <div className="flex flex-wrap items-end gap-2">
                <label className="min-w-[180px] flex-1">
                  <span className="rotulo-campo">{i.id_produto ? "Produto" : "Item livre"}</span>
                  {i.id_produto ? <span className="mt-1.5 block py-2 font-semibold">{i.nome}</span> : (
                    <input className="campo mt-1.5" placeholder="ex.: bolo temático 60 anos" value={i.nome}
                           data-campo="nome" onChange={(e) => mudar(k, { nome: e.target.value })} />
                  )}
                </label>
                <label className="w-[96px]">
                  <span className="rotulo-campo">Qtd.</span>
                  <input className="campo mono mt-1.5 text-right" inputMode="decimal" data-campo="quantidade"
                         value={String(i.quantidade).replace(".", ",")}
                         onChange={(e) => {
                           const n = Number(e.target.value.replace(",", "."));
                           if (!Number.isNaN(n)) mudar(k, { quantidade: n });
                         }} />
                </label>
                <label className="w-[140px]">
                  <span className="rotulo-campo">Unitário</span>
                  <div className="mt-1.5" data-campo="preco">
                    <CampoMoeda valor={numeroParaMoeda(i.preco_unitario)}
                                placeholder={i.preco_cadastro != null ? numeroParaMoeda(i.preco_cadastro) : "0,00"}
                                aoMudar={(v) => mudar(k, { preco_unitario: moedaParaNumero(v) })} />
                  </div>
                </label>
                <span className="num w-[110px] py-2 text-right font-semibold">{reais(i.quantidade * precoDoItem(i))}</span>
                <button type="button" className="btn btn-secundario px-3" aria-label={`Tirar ${i.nome || "o item"}`}
                        onClick={() => aoMudar(itens.filter((_, n) => n !== k))}>✕</button>
              </div>
              <input className="campo text-[13.5px]" aria-label="Observação do item (opcional)" placeholder={EXEMPLO_OBSERVACAO_ITEM} value={i.observacao}
                     onChange={(e) => mudar(k, { observacao: e.target.value })} />
              {i.id_produto && i.preco_unitario !== null && i.preco_cadastro != null && i.preco_unitario !== i.preco_cadastro && (
                <span className="text-[12.5px] text-suave">
                  preço combinado (o do cadastro é {reais(i.preco_cadastro)}) ·{" "}
                  <button type="button" className="link-acao" onClick={() => mudar(k, { preco_unitario: null })}>voltar ao do cadastro</button>
                </span>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
