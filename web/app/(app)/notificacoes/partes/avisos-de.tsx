"use client";

import { Campo, Cartao } from "@/components/ui";
import type { WhatsappDaLoja } from "@/lib/whatsapp";

/**
 * 230 (16/12/2026, pedido do dono): a loja sem número conectado manda os avisos pelos números de OUTRA loja — a Raiz
 * pelos da Matriz. ⚠️ O mesmo número da Meta não pode estar em duas lojas (é por ele que a resposta do cliente acha a
 * loja), por isso a loja aponta para a outra em vez de repetir o número. As respostas chegam na loja dona do número.
 * Os avisos abaixo (ligado, modelo, hora) continuam desta loja.
 */
export default function AvisosDeOutraLoja({
  dados,
  valor,
  podeEditar,
  aoMudar,
}: {
  dados: WhatsappDaLoja;
  valor: number | null;
  podeEditar: boolean;
  aoMudar: (v: number | null) => void;
}) {
  const conectadoProprio = dados.numeros.some((n) => n.conectado);
  if (!dados.lojas_com_numero.length && valor == null) return null;
  return (
    <Cartao
      titulo="Avisos pelos números de outra loja"
      descricao={"Quando esta loja não tem número conectado, os avisos dela saem pelos números da loja escolhida " +
        "(mesma conta e mesmos modelos aprovados na Meta). As respostas dos clientes chegam na loja dona do número."}
    >
      <Campo rotulo="Usar os números de" dica={conectadoProprio && valor != null
        ? "Esta loja tem número próprio conectado: ele vem primeiro, e o da outra loja só entra se ele cair."
        : undefined}>
        <select className="campo" disabled={!podeEditar} value={valor ?? ""}
                onChange={(e) => aoMudar(e.target.value ? Number(e.target.value) : null)}>
          <option value="">Só os números desta loja</option>
          {valor != null && !dados.lojas_com_numero.some((l) => l.id === valor) && (
            <option value={valor}>Loja {valor} (sem número conectado agora)</option>
          )}
          {dados.lojas_com_numero.map((l) => (
            <option key={l.id} value={l.id}>{l.nome} ({l.numeros})</option>
          ))}
        </select>
      </Campo>
    </Cartao>
  );
}
