"use client";

import { useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import { Cartao } from "@/components/ui";
import {
  alterar, criar, novaChave, type ItemEditado, type Orcamento, type Valores,
} from "@/lib/orcamentos";

import EditorDeCliente, { CLIENTE_VAZIO, diaEHora, paraQuando, type ClienteEditado } from "./cliente";
import EditorDeItens from "./itens";
import EditorDePagamento from "./pagamento";

const VALORES_VAZIOS: Valores = {
  itens: [], taxa_entrega: 0, desconto: 0, taxa_montagem: 0, aplicar_desconto_quantidade: true, condicao_pagamento: "SINAL", sinal_valor: null, meio_pagamento: "PIX",
  faturado_vencimento: null, observacao: "",
};

/** Do orçamento gravado para a edição: o preço gravado vira o "combinado" (a versão é uma foto). */
function daVersao(o: Orcamento): { c: ClienteEditado; v: Valores; validade: string } {
  const a = o.atual;
  const itens: ItemEditado[] = a.itens.map((i) => ({
    id_produto: i.id_produto, nome: i.nome, quantidade: i.quantidade, preco_unitario: i.preco_unitario,
    preco_cadastro: null, observacao: i.observacao ?? "",
  }));
  return {
    c: { nome: o.nome, telefone: o.telefone ?? "", canal: o.canal, modo: o.modo, endereco: o.endereco ?? "",
         ocasiao: o.ocasiao ?? "", id_cliente: o.id_cliente, ...diaEHora(o.para_quando) },
    v: { itens, taxa_entrega: a.taxa_entrega, desconto: a.desconto, taxa_montagem: a.taxa_montagem ?? 0,
         aplicar_desconto_quantidade: a.aplicar_desconto_quantidade ?? true, condicao_pagamento: a.condicao_pagamento,
         sinal_valor: a.sinal_valor, meio_pagamento: a.meio_pagamento,
         meio_pagamento_descricao: a.meio_pagamento_descricao ?? null, faturado_vencimento: a.faturado_vencimento,
         observacao: a.observacao ?? "" },
    validade: a.validade ?? "",
  };
}

/**
 * Montar ou ajustar o orçamento (215).
 *
 * 🔑 Versão já enviada não se edita: salvar cria a versão seguinte, e a tela pede o que mudou (vai no histórico).
 */
export default function FormularioDeOrcamento({ orcamento, aoSalvar, aoCancelar }: {
  orcamento?: Orcamento; aoSalvar: (o: Orcamento) => void; aoCancelar?: () => void;
}) {
  const aviso = useAviso();
  const inicio = orcamento ? daVersao(orcamento) : { c: CLIENTE_VAZIO, v: VALORES_VAZIOS, validade: "" };
  const [c, setC] = useState<ClienteEditado>(inicio.c);
  const [v, setV] = useState<Valores>(inicio.v);
  const [validade, setValidade] = useState(inicio.validade);
  const [nota, setNota] = useState("");
  const [chave] = useState(novaChave);
  const [ocupado, setOcupado] = useState(false);
  const criaVersao = !!orcamento?.edicao_cria_versao;

  async function salvar() {
    if (!c.nome.trim()) return aviso.erro("Informe o nome do cliente.");
    if (!v.itens.length) return aviso.erro("Inclua pelo menos um item.");
    setOcupado(true);
    try {
      const cab = { ...c, para_quando: paraQuando(c) };
      const versao = { ...v, taxa_entrega: c.modo === "ENTREGA" ? v.taxa_entrega : 0, validade: validade || null, nota };
      const o = orcamento ? await alterar(orcamento.id, cab, versao) : await criar(chave, cab, versao);
      aviso.sucesso(orcamento ? (criaVersao ? `Versão ${o.versao_atual} criada.` : "Orçamento salvo.")
                              : `Orçamento ${o.numero} criado.`);
      aoSalvar(o);
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível salvar");
    } finally {
      setOcupado(false);
    }
  }

  return (
    <div className="flex flex-col gap-5" id="form-orcamento">
      {criaVersao && (
        <Cartao>
          <label className="block"><span className="rotulo-campo">O que mudou nesta versão (v{(orcamento?.versao_atual ?? 0) + 1})</span>
            <input id="orc-nota" className="campo mt-1.5" placeholder="ex.: trocou as tortas por um bolo" maxLength={300}
                   value={nota} onChange={(e) => setNota(e.target.value)} /></label>
          <p className="mt-2 text-[13px] text-suave">A versão {orcamento?.versao_atual} já foi enviada ao cliente e fica como estava.</p>
        </Cartao>
      )}
      <Cartao titulo="Cliente">
        <EditorDeCliente c={c} aoMudar={(p) => setC((x) => ({ ...x, ...p }))} comOcasiao />
      </Cartao>
      <Cartao titulo="Itens">
        <EditorDeItens itens={v.itens} aoMudar={(itens) => setV((x) => ({ ...x, itens }))} />
      </Cartao>
      <Cartao titulo="Valores e pagamento">
        <EditorDePagamento v={v} entrega={c.modo === "ENTREGA"} aoMudar={(p) => setV((x) => ({ ...x, ...p }))} />
        <label className="mt-4 block w-[220px]"><span className="rotulo-campo">Válido até<span className="rotulo-opcional">opcional</span></span>
          <input id="orc-validade" className="campo mono mt-1.5" type="date" value={validade}
                 onChange={(e) => setValidade(e.target.value)} /></label>
      </Cartao>
      <div className="flex flex-wrap justify-end gap-2">
        {aoCancelar && <button type="button" className="btn btn-secundario" onClick={aoCancelar}>Cancelar</button>}
        <button type="button" id="orc-salvar" className="btn btn-primario" disabled={ocupado} onClick={() => void salvar()}>
          {ocupado ? "Salvando…" : criaVersao ? "Salvar como nova versão" : "Salvar orçamento"}
        </button>
      </div>
    </div>
  );
}
