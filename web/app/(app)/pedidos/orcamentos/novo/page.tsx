"use client";

import { useRouter } from "next/navigation";

import CabecalhoTela from "@/components/cabecalho-tela";
import Voltar from "@/components/voltar";

import FormularioDeOrcamento from "../../_casa/form-orcamento";

/** Portal de Clientes ▸ Pedidos ▸ Novo orçamento (215, pedido do dono de 14/12/2026). */
export default function NovoOrcamento() {
  const router = useRouter();
  return (
    <div className="flex flex-col gap-5">
      <Voltar href="/pedidos/orcamentos">Orçamentos</Voltar>
      <CabecalhoTela caminho="Portal de Clientes · Pedidos · Orçamentos" titulo="Novo orçamento"
                     explica="Monte a proposta. Depois de salvar: gere o PDF, envie ao cliente e marque como enviado. Cada ajuste depois do envio vira uma versão nova; aprovado, vira pedido." />
      <FormularioDeOrcamento aoSalvar={(o) => router.replace(`/pedidos/orcamentos/${o.id}`)} />
    </div>
  );
}
