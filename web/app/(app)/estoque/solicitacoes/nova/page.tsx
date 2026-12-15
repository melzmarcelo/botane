"use client";

import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import CabecalhoTela from "@/components/cabecalho-tela";
import { Carregando } from "@/components/ui";
import Voltar from "@/components/voltar";
import { useEstadoNaUrl } from "@/lib/estado-na-url";
import { useSessao } from "@/lib/sessao";
import {
  interpretarListaSolicitada,
  Loja,
  opcoesDoProdutoSolicitado,
  opcoesSolicitados,
  pedirLoteSolicitado,
} from "@/lib/solicitados";

import PedidoPorLista, { type DestinoDaLista } from "../../../compras/ordens/por-lista";
import { EXEMPLO_OBSERVACAO_SOLICITACAO } from "../partes/form-solicitar";
import FormSolicitar from "../partes/form-solicitar";

/**
 * Estoque ▸ Transferência ▸ Solicitação ▸ Nova solicitação (11/12/2026, pedido do dono: "na página principal somente
 * os pedidos … adiciona um botão, nova solicitação, que vai para uma nova tela com este primeiro quadro").
 *
 * O quadro de pedir, no padrão da ordem de compra: "Por lista" (cola a lista, confere e envia) ou "Um item por vez".
 * Enviada a lista, volta para os pedidos; um item por vez fica aqui para pedir o próximo.
 */
export default function NovaSolicitacao() {
  const router = useRouter();
  const { pode } = useSessao();
  const [lojas, setLojas] = useState<Loja[] | null>(null);
  const [modo, setModo] = useEstadoNaUrl<string>("modo", "lista", { atraso: 0 });
  const porLista = modo !== "item";
  const [lojaLista, setLojaLista] = useState<number | null>(null);
  const lojaDaLista = (lojas ?? []).find((l) => l.id === lojaLista) ?? lojas?.[0];

  useEffect(() => {
    opcoesSolicitados().then((o) => setLojas(o.fornecedoras)).catch(() => setLojas([]));
  }, []);

  const destino = useMemo<DestinoDaLista>(() => ({
    exemploObservacao: EXEMPLO_OBSERVACAO_SOLICITACAO,
    filtro: "controla_estoque=true",
    rascunho: "botane.solicitacao-por-lista",
    interpretar: interpretarListaSolicitada,
    opcoes: async (id) => {
      const o = await opcoesDoProdutoSolicitado(id);
      return { unidades: [o.um], um: o.um };
    },
    gerar: (itens, apelidos) =>
      pedirLoteSolicitado({ itens, apelidos, id_unidade_fornecedora: lojaDaLista?.id ?? null }),
    pronto: (n) => `Tudo certo: ${n === 1 ? "1 produto vai" : `${n} produtos vão`} para Solicitados${lojaDaLista ? `, pedidos a ${lojaDaLista.nome}` : ""}.`,
    rotuloGerar: "Enviar pedidos",
  }), [lojaDaLista]);

  const voltarParaOsPedidos = () => router.push("/estoque/solicitacoes?aba=SOLICITADO");

  return (
    <div className="flex flex-col gap-6">
      <Voltar href="/estoque/solicitacoes" className="self-start">← Solicitação entre lojas</Voltar>
      <CabecalhoTela
        caminho="Estoque › Transferência › Solicitação"
        titulo="Nova solicitação"
        explica={<span>
          Peça os produtos à outra loja: <strong className="text-tinta">por lista</strong> (escreva ou cole do
          WhatsApp, um produto por linha, confira e envie tudo de uma vez) ou <strong className="text-tinta">um item
          por vez</strong>. A quantidade é na unidade do estoque. Os pedidos aparecem em Solicitados.
        </span>}
      />
      {!pode("estoque.solicitar") ? (
        <p className="text-suave">Você não tem permissão para pedir produtos a outra loja.</p>
      ) : lojas === null ? <Carregando /> : !lojas.length ? (
        <p className="text-suave">Não há outra loja ativa para pedir.</p>
      ) : (
        <section className="cartao flex flex-col gap-4 p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div role="group" aria-label="Jeito de pedir" id="solic-modo"
                 className="flex w-fit gap-1 rounded-lg border border-linha bg-superficie p-1">
              <button type="button" id="solic-modo-lista" aria-pressed={porLista}
                      className={`btn ${porLista ? "btn-primario" : "border-transparent bg-transparent"}`}
                      onClick={() => setModo("lista")}>Por lista</button>
              <button type="button" id="solic-modo-item" aria-pressed={!porLista}
                      className={`btn ${!porLista ? "btn-primario" : "border-transparent bg-transparent"}`}
                      onClick={() => setModo("item")}>Um item por vez</button>
            </div>
            {porLista && lojas.length > 1 && (
              <label className="flex items-center gap-2 text-[14px]">
                <span className="text-suave">Pedir a</span>
                <select className="campo py-1.5" id="solic-lista-fornecedora" style={{ width: "auto" }}
                        value={lojaDaLista?.id ?? ""} onChange={(e) => setLojaLista(Number(e.target.value))}>
                  {lojas.map((l) => <option key={l.id} value={l.id}>{l.nome}{l.matriz ? " (matriz)" : ""}</option>)}
                </select>
              </label>
            )}
            {porLista && lojas.length === 1 && (
              <p className="text-[14px] text-suave">Pedido a <strong className="text-tinta">{lojas[0].nome}</strong></p>
            )}
          </div>
          {porLista
            ? <PedidoPorLista podeAprovar destino={destino} aoPedir={voltarParaOsPedidos} />
            : <FormSolicitar lojas={lojas} aoPedir={() => undefined} />}
        </section>
      )}
    </div>
  );
}
