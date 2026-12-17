"use client";

import { useEffect, useState } from "react";

import BuscaCadastro, { rotuloDe } from "@/components/busca-cadastro";
import { useAviso } from "@/components/aviso-flutuante";
import { Aviso, Campo, Cartao } from "@/components/ui";
import { api } from "@/lib/api";
import { fonteProdutos, type ItemBusca } from "@/lib/busca-cadastro";
import { type Local } from "@/lib/cadastros";
import { textoParaNumero } from "@/lib/numeros";
import { incluirNaRemessa, ondeTemSaldo } from "@/lib/transferencias-estoque";

const PRODUTOS = fonteProdutos("controla_estoque=true", { comInativos: true });

// 232 (melhoria #8): `livre` = item fora do cadastro, pelo nome (sem `id_produto`), sem baixa na origem.
type Linha = { id_produto: number | null; nome: string; um: string; quantidade: number; id_local_origem: number; local: string;
               livre?: boolean };

/**
 * 🔑 (16/12/2026, melhoria #6, pedido do dono) Incluir itens numa remessa que ainda NÃO foi recebida.
 *
 * Pode porque o envio não lança nada no estoque: até o Receber, a remessa é só uma lista. O mesmo produto saindo do
 * mesmo local SOMA na linha que já existe. Tirar ou diminuir continua sendo cancelar a remessa.
 */
export default function IncluirItens({ id, idUnidadeOrigem, lojaDestino, emTransito, aoIncluir }: {
  id: number; idUnidadeOrigem: number; lojaDestino: string; emTransito: boolean; aoIncluir: () => void;
}) {
  const aviso = useAviso();
  const [aberto, setAberto] = useState(false);
  const [locais, setLocais] = useState<Local[]>([]);
  const [produto, setProduto] = useState<{ id: number; rotulo: string; nome: string; um: string } | null>(null);
  const [quantidade, setQuantidade] = useState("");
  const [livre, setLivre] = useState(false);
  const [nomeLivre, setNomeLivre] = useState("");
  const [umLivre, setUmLivre] = useState("UN");
  const [local, setLocal] = useState("");
  const [linhas, setLinhas] = useState<Linha[]>([]);
  const [erro, setErro] = useState("");
  const [ocupado, setOcupado] = useState(false);

  useEffect(() => {
    if (!aberto || locais.length) return;
    api.get<Local[]>("/locais")
      .then((l) => setLocais(l.filter((x) => x.id_unidade === idUnidadeOrigem && x.ativo !== false)))
      .catch(() => {});
  }, [aberto, locais.length, idUnidadeOrigem]);

  async function escolher(i: ItemBusca | null) {
    setProduto(i ? { id: i.id, rotulo: rotuloDe(i), nome: i.nome, um: String(i.bruto?.um_estoque ?? "") } : null);
    if (!i) return;
    // O local de onde sai: o de mais saldo nesta loja, como na solicitação.
    try {
      const onde = (await ondeTemSaldo(i.id))
        .filter((o) => Number(o.quantidade) > 0 && locais.some((l) => l.id === o.id_local))
        .sort((a, b) => Number(b.quantidade) - Number(a.quantidade));
      if (onde.length) setLocal(String(onde[0].id_local));
    } catch { /* fica o que estava escolhido */ }
  }

  function acrescentar() {
    const n = textoParaNumero(quantidade);
    if (livre) {
      if (!nomeLivre.trim()) return setErro("Escreva o nome do item.");
      if (!n || n <= 0) return setErro("Informe a quantidade.");
      const origem = Number(local) || locais[0]?.id;
      if (!origem) return setErro("Esta loja não tem local de estoque.");
      setLinhas((a) => [...a, { id_produto: null, nome: nomeLivre.trim(), um: umLivre.trim(), quantidade: n,
                                id_local_origem: origem, local: "", livre: true }]);
      setNomeLivre("");
      setQuantidade("");
      setErro("");
      return;
    }
    if (!produto) return setErro("Escolha o produto.");
    if (!n || n <= 0) return setErro("Informe a quantidade.");
    if (!local) return setErro("Escolha de onde sai.");
    const l = locais.find((x) => x.id === Number(local));
    setLinhas((a) => [...a, { id_produto: produto.id, nome: produto.nome, um: produto.um, quantidade: n,
                              id_local_origem: Number(local), local: l?.nome ?? "" }]);
    setProduto(null);
    setQuantidade("");
    setErro("");
  }

  async function gravar() {
    if (!linhas.length) return setErro("Acrescente pelo menos um produto à lista.");
    setOcupado(true);
    try {
      const r = await incluirNaRemessa(id, linhas.map((l) => (l.livre
        ? { descricao_livre: l.nome, um_livre: l.um || null, quantidade: l.quantidade, id_local_origem: l.id_local_origem }
        : { id_produto: l.id_produto!, quantidade: l.quantidade, id_local_origem: l.id_local_origem })));
      aviso.sucesso(r.message);
      setLinhas([]);
      setAberto(false);
      aoIncluir();
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Não foi possível incluir");
    } finally {
      setOcupado(false);
    }
  }

  if (!aberto) {
    return (
      <div className="print:hidden">
        <button type="button" className="btn btn-secundario" id="remessa-incluir-abrir" onClick={() => setAberto(true)}>
          + Incluir itens nesta remessa
        </button>
      </div>
    );
  }

  return (
    <Cartao className="print:hidden" titulo="Incluir itens">
      <p className="max-w-[72ch] text-[14px] text-suave">
        Ainda não foi recebida, então dá para acrescentar. O mesmo produto saindo do mesmo local soma no que já ia.
        {emTransito && <> Se a folha já foi impressa, <strong>imprima de novo</strong> para {lojaDestino} conferir tudo.</>}
      </p>
      <div className="mt-3 grid gap-3 sm:grid-cols-[minmax(0,2fr)_8rem_minmax(0,1fr)_auto] sm:items-end">
        {livre ? (
          <Campo rotulo="Item fora do cadastro" dica="vai sem baixa aqui; quem recebe diz qual produto é">
            <input className="campo" id="remessa-incluir-livre" maxLength={160} value={nomeLivre} autoFocus
                   placeholder="o nome do item" onChange={(e) => setNomeLivre(e.target.value)} />
          </Campo>
        ) : (
          <Campo rotulo="Produto">
            <BuscaCadastro fonte={PRODUTOS} id="remessa-incluir-produto" selecionado={produto}
                           aoEscolher={(i) => void escolher(i)} />
          </Campo>
        )}
        <Campo rotulo={`Quantidade${livre ? "" : produto?.um ? ` (${produto.um})` : ""}`}>
          <input className="campo text-right" inputMode="decimal" id="remessa-incluir-qtd" value={quantidade}
                 onChange={(e) => setQuantidade(e.target.value)}
                 onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); acrescentar(); } }} />
        </Campo>
        {livre ? (
          <Campo rotulo="Unidade">
            <input className="campo" maxLength={20} value={umLivre} onChange={(e) => setUmLivre(e.target.value)} />
          </Campo>
        ) : (
          <Campo rotulo="Sai de">
            <select className="campo" id="remessa-incluir-local" value={local} onChange={(e) => setLocal(e.target.value)}>
              <option value="">— escolha —</option>
              {locais.map((l) => <option key={l.id} value={l.id}>{l.nome}</option>)}
            </select>
          </Campo>
        )}
        <button type="button" className="btn btn-secundario" id="remessa-incluir-acrescentar" onClick={acrescentar}>
          Acrescentar
        </button>
      </div>
      <button type="button" className="link-acao mt-2 text-[13px]" id="remessa-incluir-alternar-livre"
              onClick={() => { setLivre(!livre); setErro(""); }}>
        {livre ? "← escolher um produto do cadastro" : "+ item fora do cadastro"}
      </button>
      {!!linhas.length && (
        <ul className="mt-3 flex flex-col divide-y divide-linha text-[14px]" id="remessa-incluir-lista">
          {linhas.map((l, k) => (
            <li key={k} className="flex items-center justify-between gap-3 py-2">
              <span>{l.nome} <span className="text-suave">· {l.quantidade.toLocaleString("pt-BR")} {l.um} · {l.livre
                ? "fora do cadastro, sem baixa" : `sai de ${l.local}`}</span></span>
              <button type="button" className="link-acao" onClick={() => setLinhas((a) => a.filter((_, j) => j !== k))}>
                tirar
              </button>
            </li>
          ))}
        </ul>
      )}
      {erro && <div className="mt-3"><Aviso tipo="erro">{erro}</Aviso></div>}
      <div className="mt-4 flex flex-wrap gap-2">
        <button type="button" className="btn btn-primario" id="remessa-incluir-gravar" aria-busy={ocupado}
                disabled={ocupado || !linhas.length} onClick={() => void gravar()}>
          {ocupado ? "Incluindo…" : `Incluir na remessa nº ${id}`}
        </button>
        <button type="button" className="btn btn-secundario" onClick={() => { setAberto(false); setLinhas([]); setErro(""); }}>
          Fechar
        </button>
      </div>
    </Cartao>
  );
}
