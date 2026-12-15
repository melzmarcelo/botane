"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import ExplicaTela from "@/components/explica-tela";
import { Cartao, Carregando, Vazio } from "@/components/ui";
import { type Local } from "@/lib/cadastros";
import { useEstadoNaUrl } from "@/lib/estado-na-url";
import { useSessao } from "@/lib/sessao";
import {
  aprenderNaTransferencia, interpretarListaTransferencia, locaisParaTransferir, ondeTemSaldo, transferirEmLote,
  unidadeNaTransferencia,
} from "@/lib/transferencias-estoque";
import { novaChave } from "@/lib/vales-emissao";

import PedidoPorLista, { type DestinoDaLista } from "../../../compras/ordens/por-lista";
import TransferenciaEmLote from "../transferencia-lote";

/**
 * Estoque ▸ Transferências ▸ Nova. 🔑 (15/12/2026, pedido do dono) "o mesmo layout de lista que temos na ordem de compra
 * e solicitações": **Por lista** (escreve ou cola, confere e transfere tudo de uma vez) ou **Um item por vez** (o quadro
 * de antes, que escolhe de onde sai cada produto).
 *
 * Por lista, o destino é escolhido UMA vez, e a origem também — ou "onde tiver mais saldo", produto a produto (sem
 * contar o próprio destino). Gravar é o `POST /tarefas/transferir` de sempre: tudo ou nada.
 */
export default function PaginaNovaTransferencia() {
  const router = useRouter();
  const { pode } = useSessao();
  const [modo, setModo] = useEstadoNaUrl<string>("modo", "lista", { atraso: 0 });
  const porLista = modo !== "item";
  const [locais, setLocais] = useState<Local[] | null>(null);
  const [todos, setTodos] = useState<Local[]>([]);
  const [para, setPara] = useState("");
  const [saiDe, setSaiDe] = useState("");

  useEffect(() => {
    locaisParaTransferir().then(({ daLoja, todos: t }) => { setLocais(daLoja.filter((l) => l.ativo !== false)); setTodos(t); })
      .catch(() => setLocais([]));
  }, []);
  const idLoja = locais?.[0]?.id_unidade;
  const filiais = useMemo(() => {
    const vistas = new Map<number, string>();
    for (const l of todos) if (l.id_unidade !== idLoja && !vistas.has(l.id_unidade)) vistas.set(l.id_unidade, l.loja ?? `Loja ${l.id_unidade}`);
    return [...vistas].map(([id, nome]) => ({ id, nome }));
  }, [todos, idLoja]);

  const destino = useMemo<DestinoDaLista>(() => ({
    filtro: "controla_estoque=true",
    rascunho: "botane.transferencia-por-lista",
    interpretar: interpretarListaTransferencia,
    semUrgencia: true,
    // A transferência não guarda observação por item (o "Um item por vez" também não tem).
    semObservacao: true,
    opcoes: async (id) => {
      const o = await unidadeNaTransferencia(id);
      return { unidades: [o.um], um: o.um };
    },
    gerar: async (itens, apelidos) => {
      const idLocalDestino = para.startsWith("local:") ? Number(para.slice(6)) : null;
      const idLojaDestino = para.startsWith("loja:") ? Number(para.slice(5)) : null;
      if (!idLocalDestino && !idLojaDestino) throw new Error("Escolha para onde vai a transferência.");
      const linhas = [];
      for (const i of itens) {
        let origem = Number(saiDe) || null;
        if (!origem) {
          // Onde tiver mais saldo deste produto, sem ser o próprio destino.
          const onde = (await ondeTemSaldo(i.id_produto))
            .filter((l) => Number(l.quantidade) > 0 && l.id_local !== idLocalDestino)
            .sort((a, b) => Number(b.quantidade) - Number(a.quantidade));
          if (!onde.length) {
            const nome = (await unidadeNaTransferencia(i.id_produto)).nome;
            throw new Error(`${nome} não tem saldo em nenhum local desta loja. Tire a linha ou escolha de onde sai.`);
          }
          origem = onde[0].id_local;
        }
        if (origem === idLocalDestino) throw new Error("O local de saída e o de destino são o mesmo.");
        linhas.push({ id_produto: i.id_produto, id_local_origem: origem, quantidade: i.quantidade });
      }
      const r = await transferirEmLote({
        chave: novaChave(), observacao: null, itens: linhas,
        ...(idLocalDestino ? { id_local_destino: idLocalDestino } : { id_unidade_destino: idLojaDestino! }),
      });
      let aprendidos = 0;
      if (apelidos.length) aprendidos = (await aprenderNaTransferencia(apelidos).catch(() => ({ aprendidos: 0 }))).aprendidos;
      const neg = r.negativos?.length ? ` Ficou saldo negativo em: ${r.negativos.join(", ")}.` : "";
      return { message: r.message + neg, aprendidos };
    },
    pronto: (n) => `Tudo certo: ${n === 1 ? "1 produto vai" : `${n} produtos vão`} ser transferidos.`,
    rotuloGerar: "Transferir",
  }), [para, saiDe]);

  return (
    <div className="flex flex-col gap-6">
      <header>
        <p className="rotulo">
          <Link href="/estoque/transferencias" className="link-acao">Transferências</Link>
        </p>
        <h1 className="mt-1 text-[26px] font-bold tracking-tight sm:text-[30px]">Nova transferência</h1>
        <ExplicaTela>
          <strong>Por lista</strong>: escolha para onde vai e de onde sai, escreva ou cole os produtos (um por linha),
          confira e transfira tudo de uma vez. <strong>Um item por vez</strong>: inclua os produtos e diga, em cada um,
          de onde sai e quanto. A quantidade é na unidade do estoque. Entra tudo ou nada.
        </ExplicaTela>
      </header>
      {!pode("estoque.transferencias") ? (
        <Cartao><Vazio>Você não tem permissão para transferir.</Vazio></Cartao>
      ) : (
        <section className="cartao flex flex-col gap-4 p-5">
          <div role="group" aria-label="Jeito de transferir" id="transf-modo"
               className="flex w-fit gap-1 rounded-lg border border-linha bg-superficie p-1">
            <button type="button" id="transf-modo-lista" aria-pressed={porLista}
                    className={`btn ${porLista ? "btn-primario" : "border-transparent bg-transparent"}`}
                    onClick={() => setModo("lista")}>Por lista</button>
            <button type="button" id="transf-modo-item" aria-pressed={!porLista}
                    className={`btn ${!porLista ? "btn-primario" : "border-transparent bg-transparent"}`}
                    onClick={() => setModo("item")}>Um item por vez</button>
          </div>
          {!porLista ? (
            <TransferenciaEmLote aoLancar={() => router.push("/estoque/transferencias")} />
          ) : locais === null ? <Carregando /> : (
            <>
              <div className="grid gap-3 sm:grid-cols-2 sm:max-w-2xl">
                <label><span className="rotulo-campo">Vai para</span>
                  <select className="campo mt-1.5" id="transf-lista-para" value={para} onChange={(e) => setPara(e.target.value)}>
                    <option value="">escolha…</option>
                    <optgroup label="Nesta loja">
                      {locais.map((l) => <option key={l.id} value={`local:${l.id}`}>{l.nome}</option>)}
                    </optgroup>
                    {filiais.length > 0 && (
                      <optgroup label="Outra loja (ela escolhe o local ao receber)">
                        {filiais.map((f) => <option key={f.id} value={`loja:${f.id}`}>{f.nome}</option>)}
                      </optgroup>
                    )}
                  </select></label>
                <label><span className="rotulo-campo">Sai de</span>
                  <select className="campo mt-1.5" id="transf-lista-sai" value={saiDe} onChange={(e) => setSaiDe(e.target.value)}>
                    <option value="">onde tiver mais saldo (produto a produto)</option>
                    {locais.filter((l) => `local:${l.id}` !== para).map((l) => <option key={l.id} value={l.id}>{l.nome}</option>)}
                  </select></label>
              </div>
              <PedidoPorLista podeAprovar destino={destino} aoPedir={() => router.push("/estoque/transferencias")} />
            </>
          )}
        </section>
      )}
    </div>
  );
}
