"use client";

import { FormEvent, KeyboardEvent, useMemo, useRef, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import BuscaCadastro from "@/components/busca-cadastro";
import { Aviso, Campo, Modal } from "@/components/ui";
import { fonteProdutos } from "@/lib/busca-cadastro";
import { qtd, textoParaNumero } from "@/lib/numeros";
import {
  Loja,
  NovoSolicitado,
  opcoesDoProdutoSolicitado,
  pedirSolicitado,
  SITUACOES,
  Urgencia,
  URGENCIAS_SOLIC,
} from "@/lib/solicitados";

/**
 * Pedir um produto a outra loja — o MESMO jeito de pedir da ordem de compra (11/12/2026, pedido do dono: "deixar a
 * tela de solicitação com o mesmo layout de inclusão da ordem de compra"): qual produto, quanto, para quando e uma
 * observação, e o resumo antes de enviar. Teclado: produto, Tab, quantidade, observação, Enter.
 * A quantidade é na unidade de ESTOQUE do produto (é nela que a remessa anda).
 */
export default function FormSolicitar({ lojas, aoPedir }: { lojas: Loja[]; aoPedir: () => void }) {
  const aviso = useAviso();
  const fonte = useMemo(() => fonteProdutos("controla_estoque=true", { comInativos: true }), []);
  const [produto, setProduto] = useState<{ id: number; nome: string } | null>(null);
  const [um, setUm] = useState("");
  const [abertos, setAbertos] = useState<Awaited<ReturnType<typeof opcoesDoProdutoSolicitado>>["abertos"]>([]);
  const [quantidade, setQuantidade] = useState("");
  const [urgencia, setUrgencia] = useState<Urgencia>("SEMANA");
  const [observacao, setObservacao] = useState("");
  const [fornecedora, setFornecedora] = useState<number | null>(lojas[0]?.id ?? null);
  const [erro, setErro] = useState("");
  const [ocupado, setOcupado] = useState(false);
  const [repetido, setRepetido] = useState<{ corpo: NovoSolicitado; id: number; frase: string } | null>(null);
  const [rodada, setRodada] = useState(0);
  const campoQtd = useRef<HTMLInputElement>(null);
  const formulario = useRef<HTMLFormElement>(null);
  const loja = lojas.find((l) => l.id === fornecedora) ?? lojas[0];

  async function escolher(id: number, nome: string) {
    setProduto({ id, nome });
    setErro("");
    try {
      const o = await opcoesDoProdutoSolicitado(id);
      setUm(o.um);
      setAbertos(o.abertos);
      campoQtd.current?.focus();
    } catch (e) {
      setProduto(null);
      setErro(e instanceof Error ? e.message : "Falha ao carregar o produto");
    }
  }

  function limpar() {
    setProduto(null);
    setUm("");
    setAbertos([]);
    setQuantidade("");
    setUrgencia("SEMANA");
    setObservacao("");
    setErro("");
    setRepetido(null);
    setRodada((n) => n + 1);
  }

  async function gravar(corpo: NovoSolicitado) {
    setOcupado(true);
    try {
      const r = await pedirSolicitado(corpo);
      aviso.sucesso(r.message);
      limpar();
      aoPedir();
    } catch (e) {
      setRepetido(null);
      setErro(e instanceof Error ? e.message : "Não foi possível pedir o produto");
    } finally {
      setOcupado(false);
    }
  }

  function enviar(e: FormEvent) {
    e.preventDefault();
    const n = textoParaNumero(quantidade);
    if (!produto) return setErro("Escolha o produto.");
    if (!n || n <= 0) return setErro("Informe a quantidade.");
    if (!loja) return setErro("Não há outra loja para pedir.");
    const corpo: NovoSolicitado = {
      id_produto: produto.id, quantidade: n, urgencia, observacao: observacao.trim() || null,
      id_unidade_fornecedora: loja.id, chave: crypto.randomUUID(),
    };
    // ⚠️ Avisa e não bloqueia: pode ser para outra coisa, e a observação diz qual.
    const igual = abertos.find((a) => a.status === "SOLICITADO" && a.id_unidade_fornecedora === loja.id);
    if (igual) {
      setRepetido({ corpo, id: igual.id,
                    frase: `Já tem ${qtd(igual.quantidade)} ${um} pedidos por ${igual.pedido_por ?? "alguém"}.` });
      return;
    }
    void gravar(corpo);
  }

  function teclaNaObservacao(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      formulario.current?.requestSubmit();
    }
  }

  const n = textoParaNumero(quantidade);
  const dica = URGENCIAS_SOLIC.find((u) => u.valor === urgencia)?.dica;

  return (
    <form ref={formulario} onSubmit={enviar} id="solic-form" className="flex flex-col gap-5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-[17px] font-bold tracking-tight">Novo pedido</h2>
        {lojas.length > 1 ? (
          <label className="flex items-center gap-2 text-[14px]">
            <span className="text-suave">Pedir a</span>
            <select className="campo py-1.5" id="solic-fornecedora" style={{ width: "auto" }}
                    value={loja?.id ?? ""} onChange={(e) => setFornecedora(Number(e.target.value))}>
              {lojas.map((l) => <option key={l.id} value={l.id}>{l.nome}{l.matriz ? " (matriz)" : ""}</option>)}
            </select>
          </label>
        ) : loja ? (
          <p className="text-[14px] text-suave" id="solic-fornecedora-unica">Pedido a <strong className="text-tinta">{loja.nome}</strong></p>
        ) : null}
      </div>
      {erro && <Aviso tipo="erro">{erro}</Aviso>}

      <div>
        <Campo rotulo="1. Qual produto?">
          <BuscaCadastro key={rodada} id="solic-produto" fonte={fonte} selecionado={produto ? { id: produto.id, rotulo: produto.nome } : null}
                         autoFocus={rodada > 0} sugerirAoDigitar
                         aoEscolher={(i) => {
                           if (i) void escolher(i.id, i.nome);
                           else { setProduto(null); setUm(""); setAbertos([]); }
                         }} />
        </Campo>
        {!!abertos.length && (
          <p className="mt-1 text-[13px] text-alerta" id="solic-ja-pedido">
            Já pedido: {abertos.map((a) => `${qtd(a.quantidade)} ${um} (${a.pedido_por ?? "alguém"}, `
              + `${SITUACOES[a.status].toLowerCase()})`).join(", ")}
          </p>
        )}
      </div>

      <div className="grid gap-5 md:grid-cols-2">
        <div>
          <span className="rotulo-campo">2. Quanto precisa?</span>
          <div className="mt-1 grid grid-cols-[minmax(0,7rem)_minmax(0,1fr)] items-center gap-2">
            <input ref={campoQtd} className="campo" id="solic-quantidade" inputMode="decimal"
                   aria-label="Quantidade" placeholder="Ex.: 6"
                   value={quantidade} onChange={(e) => setQuantidade(e.target.value)} />
            <span className="text-[14px] font-semibold" id="solic-um">{um || <span className="font-normal text-suave">a unidade do estoque</span>}</span>
          </div>
          <p className="mt-1.5 text-[13px] text-suave">Na unidade do estoque do produto — é nela que a remessa anda.</p>
        </div>

        <div>
          <span className="rotulo-campo" id="solic-urgencia-rotulo">3. Para quando?</span>
          <div className="mt-1 flex flex-wrap gap-2" role="radiogroup" aria-labelledby="solic-urgencia-rotulo">
            {URGENCIAS_SOLIC.map((u) => (
              <button key={u.valor} type="button" role="radio" aria-checked={urgencia === u.valor}
                      data-urgencia={u.valor}
                      className={`btn rounded-full ${urgencia === u.valor ? "btn-primario" : "btn-secundario"}`}
                      onClick={() => setUrgencia(u.valor)}>
                {u.rotulo}
              </button>
            ))}
          </div>
          <p className="mt-1.5 text-[13px] text-suave">{dica}</p>
        </div>
      </div>

      <Campo rotulo="4. Alguma observação?" opcional>
        <textarea className="campo min-h-[4.5rem] resize-y" id="solic-observacao" maxLength={300} rows={2}
                  placeholder={EXEMPLO_OBSERVACAO_SOLICITACAO}
                  value={observacao} onChange={(e) => setObservacao(e.target.value)} onKeyDown={teclaNaObservacao} />
      </Campo>

      <div className="flex flex-col gap-3 rounded-lg bg-erva-claro/60 px-4 py-3 sm:flex-row sm:items-center sm:justify-between"
           id="solic-resumo">
        <p className="text-[14px]">
          <span className="text-suave">Resumo: </span>
          {produto && n ? (
            <><strong>{qtd(n)} {um} de {produto.nome}</strong>{loja ? <> · de {loja.nome}</> : null} · <span className={
              urgencia === "HOJE" ? "font-semibold text-erro" : "text-alerta"}>
              {URGENCIAS_SOLIC.find((u) => u.valor === urgencia)?.rotulo}</span></>
          ) : <span className="text-suave">escolha o produto e a quantidade</span>}
        </p>
        <button type="submit" className="btn btn-primario" id="solic-adicionar" disabled={ocupado || !loja}>
          {ocupado ? "Enviando…" : "Enviar pedido"}
        </button>
      </div>

      {repetido && (
        <Modal titulo="Este produto já foi pedido" aoFechar={() => setRepetido(null)} largura="480px"
               rodape={
                 <div className="flex flex-wrap justify-end gap-2">
                   <button type="button" className="btn" id="solic-separado" disabled={ocupado}
                           onClick={() => void gravar(repetido.corpo)}>Manter separado</button>
                   <button type="button" className="btn btn-primario" id="solic-somar" disabled={ocupado}
                           onClick={() => void gravar({ ...repetido.corpo, somar_em: repetido.id })}>Somar ao pedido</button>
                 </div>
               }>
          <p>{repetido.frase}</p>
        </Modal>
      )}
    </form>
  );
}

/** O exemplo da observação — o mesmo na lista (15/12/2026, dono). */
export const EXEMPLO_OBSERVACAO_SOLICITACAO = "Ex.: para a encomenda de sábado, mandar o pacote fechado…";
