"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import CabecalhoTela from "@/components/cabecalho-tela";
import { Cartao } from "@/components/ui";
import Voltar from "@/components/voltar";
import { digitarPedido, novaChave, type Valores } from "@/lib/orcamentos";

import EditorDeCliente, { CLIENTE_VAZIO, paraQuando, type ClienteEditado } from "../_casa/cliente";
import EditorDeItens from "../_casa/itens";
import EditorDePagamento from "../_casa/pagamento";

/**
 * Portal de Clientes ▸ Pedidos ▸ Novo pedido (215, pedido do dono de 14/12/2026: *"permitir digitar novos pedidos
 * nesta tela"*). O que chega por WhatsApp, telefone ou balcão. Nasce CONFIRMADO — foi a casa que aceitou.
 */
export default function NovoPedido() {
  const router = useRouter();
  const aviso = useAviso();
  const [c, setC] = useState<ClienteEditado>(CLIENTE_VAZIO);
  const [v, setV] = useState<Valores>({
    itens: [], taxa_entrega: 0, desconto: 0, condicao_pagamento: "TUDO_NO_PEDIDO", sinal_valor: null,
    meio_pagamento: "PIX", faturado_vencimento: null, observacao: "",
  });
  const [chave] = useState(novaChave);
  const [ocupado, setOcupado] = useState(false);

  async function salvar() {
    if (!c.nome.trim()) return aviso.erro("Informe o nome do cliente.");
    if (!c.dia) return aviso.erro("Informe o dia da entrega ou retirada.");
    if (!v.itens.length) return aviso.erro("Inclua pelo menos um item.");
    setOcupado(true);
    try {
      const p = await digitarPedido(chave, { ...c, para_quando: paraQuando(c)! },
                                    { ...v, taxa_entrega: c.modo === "ENTREGA" ? v.taxa_entrega : 0 });
      aviso.sucesso(p.message);
      router.replace(`/pedidos/${p.id}`);
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível salvar");
      setOcupado(false);
    }
  }

  return (
    <div className="flex flex-col gap-5" id="form-pedido-novo">
      <Voltar href="/pedidos">Pedidos</Voltar>
      <CabecalhoTela caminho="Portal de Clientes · Pedidos" titulo="Novo pedido"
                     explica="O pedido combinado por WhatsApp, telefone ou no balcão. Ele já entra confirmado; se ainda é uma proposta para o cliente aprovar, faça um orçamento." />
      <Cartao titulo="Cliente">
        <EditorDeCliente c={c} aoMudar={(p) => setC((x) => ({ ...x, ...p }))} diaObrigatorio />
      </Cartao>
      <Cartao titulo="Itens">
        <EditorDeItens itens={v.itens} aoMudar={(itens) => setV((x) => ({ ...x, itens }))} />
      </Cartao>
      <Cartao titulo="Valores e pagamento">
        <EditorDePagamento v={v} entrega={c.modo === "ENTREGA"} aoMudar={(p) => setV((x) => ({ ...x, ...p }))} />
      </Cartao>
      <div className="flex justify-end">
        <button type="button" id="pedido-salvar" className="btn btn-primario" disabled={ocupado} onClick={() => void salvar()}>
          {ocupado ? "Salvando…" : "Salvar pedido"}
        </button>
      </div>
    </div>
  );
}
