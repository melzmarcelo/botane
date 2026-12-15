"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import CabecalhoTela from "@/components/cabecalho-tela";
import { Aviso, Cartao } from "@/components/ui";
import Voltar from "@/components/voltar";
import { digitarPedido, novaChave, type Canal, type Condicao, type Meio, type Valores } from "@/lib/orcamentos";
import { creditoDoTelefone, obter, reais } from "@/lib/pedidos";

import EditorDeCliente, { CLIENTE_VAZIO, paraQuando, type ClienteEditado } from "../_casa/cliente";
import EditorDeItens from "../_casa/itens";
import EditorDePagamento from "../_casa/pagamento";

/**
 * Pedidos ▸ Novo pedido (215, pedido do dono de 14/12/2026: *"permitir digitar novos pedidos
 * nesta tela"*). O que chega por WhatsApp, telefone ou balcão. Nasce CONFIRMADO — foi a casa que aceitou.
 */
export default function NovoPedido() {
  const router = useRouter();
  const aviso = useAviso();
  const [c, setC] = useState<ClienteEditado>(CLIENTE_VAZIO);
  const [v, setV] = useState<Valores>({
    itens: [], taxa_entrega: 0, desconto: 0, taxa_montagem: 0, aplicar_desconto_quantidade: true,
    condicao_pagamento: "TUDO_NO_PEDIDO", sinal_valor: null,
    meio_pagamento: "PIX", faturado_vencimento: null, observacao: "",
  });
  const [chave] = useState(novaChave);
  const [ocupado, setOcupado] = useState(false);
  // 🔑 217: o sinal (ou o tudo-no-pedido) já foi pago — só nessas duas condições faz sentido.
  const [recebido, setRecebido] = useState(false);
  const pagaAntes = v.condicao_pagamento === "TUDO_NO_PEDIDO" || v.condicao_pagamento === "SINAL";
  // 🔑 219 (etapa 4: "pedido de empresa recorrente: repetir o pedido da semana passada com um toque"). O pedido de
  // `?repetir=` preenche cliente, itens e pagamento; o DIA fica em branco (é outro dia) e o item do catálogo vai pelo
  // preço de HOJE (o item livre mantém o preço digitado).
  const repetir = Number(useSearchParams().get("repetir")) || null;
  const [origem, setOrigem] = useState<number | null>(null);
  useEffect(() => {
    if (!repetir) return;
    obter(repetir).then((p) => {
      if (p.modo === "MESA") return;
      setC({ ...CLIENTE_VAZIO, nome: p.nome, telefone: p.telefone ?? "", canal: ((p.canal as Canal) || "WHATSAPP"),
             modo: p.modo, endereco: p.endereco ?? "", id_cliente: (p as { id_cliente?: number | null }).id_cliente ?? null });
      setV({
        itens: p.itens.map((i) => ({ id_produto: i.id_produto, nome: i.nome, quantidade: i.quantidade,
                                     preco_unitario: i.id_produto ? null : i.preco_unitario,
                                     preco_cadastro: i.id_produto ? i.preco_unitario : null, observacao: i.observacao ?? "" })),
        taxa_entrega: p.taxa_entrega ?? 0, desconto: p.desconto ?? 0, taxa_montagem: p.taxa_montagem ?? 0,
        aplicar_desconto_quantidade: true,
        condicao_pagamento: ((p.condicao_pagamento as Condicao) || "TUDO_NO_PEDIDO"),
        sinal_valor: p.sinal_valor ?? null, meio_pagamento: ((p.meio_pagamento as Meio) || "PIX"),
        meio_pagamento_descricao: p.meio_pagamento_descricao ?? null,
        faturado_vencimento: null, observacao: p.observacao ?? "",
      });
      setOrigem(p.numero);
    }).catch((e) => aviso.erro(e instanceof Error ? e.message : "Não foi possível abrir o pedido a repetir"));
  }, [repetir]); // eslint-disable-line react-hooks/exhaustive-deps

  // 🔑 220: o cliente com crédito de pedido cancelado — o pedido abate sozinho; aqui só avisa.
  const [credito, setCredito] = useState(0);
  useEffect(() => {
    const d = c.telefone.replace(/\D/g, "");
    if (d.length < 10) { setCredito(0); return; }
    const t = setTimeout(() => { creditoDoTelefone(c.telefone).then((r) => setCredito(r.saldo)).catch(() => setCredito(0)); }, 400);
    return () => clearTimeout(t);
  }, [c.telefone]);

  async function salvar() {
    if (!c.nome.trim()) return aviso.erro("Informe o nome do cliente.");
    if (!c.dia) return aviso.erro("Informe o dia da entrega ou retirada.");
    if (!v.itens.length) return aviso.erro("Inclua pelo menos um item.");
    if (recebido && pagaAntes && !v.meio_pagamento) return aviso.erro("Escolha o meio de pagamento do que já foi recebido.");
    setOcupado(true);
    try {
      const p = await digitarPedido(chave, { ...c, para_quando: paraQuando(c)! },
                                    { ...v, taxa_entrega: c.modo === "ENTREGA" ? v.taxa_entrega : 0 },
                                    recebido && pagaAntes);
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
      <CabecalhoTela caminho="Pedidos" titulo="Novo pedido"
                     explica="O pedido combinado por WhatsApp, telefone ou no balcão. Ele já entra confirmado; se ainda é uma proposta para o cliente aprovar, faça um orçamento." />
      {origem && <Aviso tipo="info"><span id="pedido-repetindo">Repetindo o pedido {origem}: confira o dia, os itens e o pagamento.
        Os produtos do cadastro vão pelo preço de hoje.</span></Aviso>}
      <Cartao titulo="Cliente">
        <EditorDeCliente c={c} aoMudar={(p) => setC((x) => ({ ...x, ...p }))} diaObrigatorio />
      </Cartao>
      {credito > 0 && <Aviso tipo="info"><span id="pedido-credito-aviso">Este cliente tem <b>{reais(credito)}</b> de crédito
        (de pedido cancelado). Ele é abatido sozinho deste pedido: primeiro do sinal, depois do restante.</span></Aviso>}
      <Cartao titulo="Itens">
        <EditorDeItens itens={v.itens} aoMudar={(itens) => setV((x) => ({ ...x, itens }))} />
      </Cartao>
      <Cartao titulo="Valores e pagamento">
        <EditorDePagamento v={v} entrega={c.modo === "ENTREGA"} aoMudar={(p) => setV((x) => ({ ...x, ...p }))} />
        {pagaAntes && (
          <label className="mt-4 flex items-start gap-2 text-[14px]">
            <input type="checkbox" id="pedido-recebido-agora" className="mt-1" checked={recebido}
                   onChange={(e) => setRecebido(e.target.checked)} />
            <span>{v.condicao_pagamento === "SINAL" ? "O sinal já foi recebido" : "O pagamento já foi recebido"}
              <span className="block text-[12.5px] text-suave">Dá baixa no contas a receber agora, no meio de pagamento escolhido. Sem marcar, o pedido fica “aguardando pagamento”.</span></span>
          </label>
        )}
      </Cartao>
      {/* 🔑 Etapa 2 do celular: o Salvar gruda no pé da tela (`barra-acao`). */}
      <div className="barra-acao flex justify-end">
        <button type="button" id="pedido-salvar" className="btn btn-primario" disabled={ocupado} onClick={() => void salvar()}>
          {ocupado ? "Salvando…" : "Salvar pedido"}
        </button>
      </div>
    </div>
  );
}
