"use client";

import { FormEvent, KeyboardEvent, useEffect, useMemo, useRef, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import BuscaCadastro from "@/components/busca-cadastro";
import { Aviso, Campo, Modal } from "@/components/ui";
import { fonteProdutos } from "@/lib/busca-cadastro";
import { useSessao } from "@/lib/sessao";

import { EXEMPLO_OBSERVACAO_COMPRA } from "./por-lista";
import { comMarca } from "./marca";
import { qtd, textoParaNumero } from "@/lib/numeros";
import {
  AbaOrdem,
  FILTRO_COMPRADOS,
  Frequente,
  frequentesOrdem,
  NovoItem,
  OpcoesDoProduto,
  opcoesDoProduto,
  pedirItem,
  rotuloUrgencia,
  unidadesDeMedida,
  Urgencia,
  URGENCIAS,
} from "@/lib/ordens-compra";

/**
 * O pedido em quatro perguntas numeradas (modelo "versão didática" do dono, 24/11/2026): qual
 * produto, quanto, para quando e uma observação. O resumo embaixo lê o pedido de volta antes
 * de enviar.
 *
 * 🔑 **Continua tudo pelo teclado**: produto, Tab, quantidade, observação, Enter. Na observação
 * o Enter envia e Shift+Enter quebra a linha. Ao gravar, o foco volta para o produto.
 * 🔑 **Aprovação** (migração 165): sem `compras.ordem_aprovar`, o pedido vai para "Aguardando
 * aprovação". Somar só se oferece na linha da MESMA situação de quem pede (a API repete a regra).
 */
export default function FormPedido({ aoPedir, podeAprovar }: {
  aoPedir: (status?: AbaOrdem) => void;
  podeAprovar: boolean;
}) {
  const aviso = useAviso();
  const { eu } = useSessao();
  const fonte = useMemo(() => fonteProdutos(FILTRO_COMPRADOS, { comInativos: true }), []);
  const [produto, setProduto] = useState<{ id: number; rotulo: string; nome: string } | null>(null);
  const [opcoes, setOpcoes] = useState<OpcoesDoProduto | null>(null);
  const [foraDoCadastro, setForaDoCadastro] = useState(false);
  const [descricao, setDescricao] = useState("");
  const [quantidade, setQuantidade] = useState("");
  const [um, setUm] = useState("");
  const [urgencia, setUrgencia] = useState<Urgencia>("SEMANA");
  const [observacao, setObservacao] = useState("");
  const [siglas, setSiglas] = useState<string[]>([]);
  const [erro, setErro] = useState("");
  const [ocupado, setOcupado] = useState(false);
  const [repetido, setRepetido] = useState<{ corpo: NovoItem; id: number; frase: string } | null>(null);
  // Remonta a busca ao limpar: é ela quem guarda o texto digitado.
  const [rodada, setRodada] = useState(0);
  const campoQtd = useRef<HTMLInputElement>(null);
  const formulario = useRef<HTMLFormElement>(null);
  const [frequentes, setFrequentes] = useState<Frequente[]>([]);

  // 🔑 Lote 1 (17/12/2026): os produtos que a pessoa mais pede viram botões — um toque escolhe e
  // já traz a última quantidade. Recarrega a cada pedido feito (`rodada`). Falhar aqui não
  // atrapalha o pedido: sem a lista, a busca continua igual.
  useEffect(() => {
    frequentesOrdem().then(setFrequentes).catch(() => setFrequentes([]));
  }, [rodada]);

  useEffect(() => {
    if (!foraDoCadastro || siglas.length) return;
    unidadesDeMedida()
      .then((l) => setSiglas(l.map((u) => u.sigla)))
      .catch((e) => setErro(e instanceof Error ? e.message : "Falha ao carregar as unidades"));
  }, [foraDoCadastro, siglas.length]);

  async function escolher(id: number, rotulo: string, nome: string, ultimo?: Frequente) {
    setProduto({ id, rotulo, nome });
    setErro("");
    try {
      const o = await opcoesDoProduto(id);
      setOpcoes(o);
      const umUltimo = ultimo && o.unidades.some((u) => u.um === ultimo.um) ? ultimo.um : null;
      setUm(umUltimo ?? o.um_padrao ?? "");
      if (umUltimo) setQuantidade(qtd(ultimo!.quantidade));
      if (!o.um_padrao) setSiglas((await unidadesDeMedida()).map((u) => u.sigla));
      campoQtd.current?.focus();
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Falha ao carregar o produto");
    }
  }

  function limpar() {
    setProduto(null);
    setOpcoes(null);
    setDescricao("");
    setQuantidade("");
    setUm("");
    setUrgencia("SEMANA");
    setObservacao("");
    setErro("");
    setRepetido(null);
    setRodada((n) => n + 1);
  }

  async function gravar(corpo: NovoItem) {
    setOcupado(true);
    try {
      const r = await pedirItem(corpo);
      aviso.sucesso(r.message);
      limpar();
      aoPedir(r.status);
    } catch (e) {
      setRepetido(null);
      setErro(e instanceof Error ? e.message : "Não foi possível pedir o item");
    } finally {
      setOcupado(false);
    }
  }

  function enviar(e: FormEvent) {
    e.preventDefault();
    const n = textoParaNumero(quantidade);
    if (foraDoCadastro ? !descricao.trim() : !produto) {
      setErro(foraDoCadastro ? "Escreva o que precisa ser comprado." : "Escolha o produto.");
      return;
    }
    if (!n || n <= 0) return setErro("Informe a quantidade.");
    if (!um) return setErro("Escolha a unidade.");
    const corpo: NovoItem = {
      ...(foraDoCadastro ? { descricao_livre: descricao.trim() } : { id_produto: produto!.id }),
      quantidade: n,
      um,
      urgencia,
      observacao: observacao.trim() || null,
    };
    // ⚠️ Avisa e não bloqueia: pode ser para outro uso, e a observação diz qual.
    const minhaSituacao = podeAprovar ? "A_COMPRAR" : "AGUARDANDO";
    // 🔑 (15/12/2026, dono) "Não agrupar se for usuário diferente": só se oferece somar no pedido da PRÓPRIA pessoa
    // (a API repete a regra). O de outra pessoa vira linha separada, e cada um aparece no relatório.
    const igual = !foraDoCadastro &&
      opcoes?.abertos.find((a) => a.um === um && a.status === minhaSituacao && a.criado_por === eu?.id);
    if (igual) {
      setRepetido({
        corpo,
        id: igual.id,
        frase: `Você já pediu ${qtd(igual.quantidade)} ${igual.um} deste item.`,
      });
      return;
    }
    void gravar(corpo);
  }

  // Enter envia, como nos outros campos; Shift+Enter quebra a linha.
  function teclaNaObservacao(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      formulario.current?.requestSubmit();
    }
  }

  const unidades = opcoes?.unidades.length ? opcoes.unidades.map((u) => u.um) : siglas;
  const nomeDoItem = foraDoCadastro ? descricao.trim() : produto?.nome ?? "";
  const n = textoParaNumero(quantidade);
  const dicaUrgencia = URGENCIAS.find((u) => u.valor === urgencia)?.dica;

  return (
    <form ref={formulario} onSubmit={enviar} id="ordem-form" className="flex flex-col gap-5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-[17px] font-bold tracking-tight">Novo pedido</h2>
      </div>
      {erro && <Aviso tipo="erro">{erro}</Aviso>}

      <div>
        <Campo rotulo={foraDoCadastro ? "1. O que precisa ser comprado?" : "1. Qual produto?"}>
          {foraDoCadastro ? (
            <input className="campo" id="ordem-descricao" maxLength={160} autoFocus
                   placeholder="Ex.: guardanapo de papel, pano de prato…"
                   value={descricao} onChange={(e) => setDescricao(e.target.value)} />
          ) : (
            // 🔑 Lista suspensa ao digitar (26/11/2026, pedido do dono): escolhe sem abrir a janela.
            <BuscaCadastro key={rodada} id="ordem-produto" fonte={fonte} selecionado={produto}
                           autoFocus={rodada > 0} sugerirAoDigitar
                           aoEscolher={(i) => {
                             if (i) void escolher(i.id, i.codigo ? `${i.codigo} · ${i.nome}` : i.nome, i.nome);
                             else { setProduto(null); setOpcoes(null); setUm(""); }
                           }} />
          )}
        </Campo>
        {/* 🔑 Lote 1 (17/12/2026): no celular o campo de uma linha cortava o fim do nome — e era
            aí que se pedia o produto errado. O escolhido aparece inteiro, com o que a loja tem. */}
        {!foraDoCadastro && produto && (
          <div id="ordem-escolhido" className="mt-2 rounded-lg border border-erva/30 bg-erva-claro/50 px-3 py-2">
            <p className="break-words text-[15px] font-semibold leading-snug text-tinta">{produto.nome}</p>
            {opcoes?.saldo !== undefined && (
              <p className="mt-0.5 text-[13px] text-suave">
                Na loja agora: <strong className={Number(opcoes.saldo) <= 0 ? "text-erro" : "text-tinta"}>
                  {qtd(opcoes.saldo)} {opcoes.um_estoque ?? ""}</strong>
              </p>
            )}
          </div>
        )}
        {!foraDoCadastro && !produto && frequentes.length > 0 && (
          <div className="mt-2" id="ordem-frequentes">
            <p className="text-[13px] text-suave">Você costuma pedir:</p>
            <div className="mt-1 flex flex-wrap gap-1.5">
              {frequentes.map((f) => (
                <button key={f.id} type="button" data-produto={f.id}
                        className="min-h-[36px] max-w-full rounded-full border border-linha2 bg-superficie px-3 py-1 text-left text-[13.5px] leading-tight hover:border-erva hover:text-erva"
                        onClick={() => void escolher(f.id, f.codigo ? `${f.codigo} · ${f.nome}` : f.nome, f.nome, f)}>
                  {f.nome} <span className="text-suave">· {qtd(f.quantidade)} {f.um}</span>
                </button>
              ))}
            </div>
          </div>
        )}
        <p className="mt-1.5 text-[13px] text-suave">
          {foraDoCadastro ? <>Está no cadastro? </> : <>Não achou? </>}
          <button type="button" className="font-semibold text-erva underline underline-offset-2 hover:text-tinta"
                  id="ordem-alternar"
                  onClick={() => { limpar(); setForaDoCadastro((v) => !v); }}>
            {foraDoCadastro ? "Buscar no cadastro" : "Pedir um produto que não está no cadastro"}
          </button>
          {!foraDoCadastro && <> — escreva o nome e quem compra cadastra.</>}
        </p>
        {!!opcoes?.abertos.length && (
          <p className="mt-1 text-[13px] text-alerta" id="ordem-ja-na-lista">
            Já na lista: {opcoes.abertos.map((a) =>
              `${qtd(a.quantidade)} ${a.um} (${a.pedido_por ?? "alguém"}` +
              `${a.status === "AGUARDANDO" ? ", aguardando aprovação" : ""})`).join(", ")}
          </p>
        )}
      </div>

      <div className="grid gap-5 md:grid-cols-2">
        <div>
          <span className="rotulo-campo">2. Quanto precisa?</span>
          <div className="mt-1 grid grid-cols-[minmax(0,7rem)_minmax(0,1fr)] gap-2">
            <input ref={campoQtd} className="campo" id="ordem-quantidade" inputMode="decimal"
                   aria-label="Quantidade" placeholder="Ex.: 6"
                   value={quantidade} onChange={(e) => setQuantidade(e.target.value)} />
            <select className="campo" id="ordem-um" aria-label="Unidade" value={um}
                    onChange={(e) => setUm(e.target.value)}>
              <option value="">Escolha a unidade</option>
              {unidades.map((s) => <option key={s} value={s}>{s}</option>)}
            </select>
          </div>
          <p className="mt-1.5 text-[13px] text-suave">
            Peça o que falta até a próxima compra, não o estoque todo.
          </p>
        </div>

        <div>
          <span className="rotulo-campo" id="ordem-urgencia-rotulo">3. Para quando?</span>
          <div className="mt-1 flex flex-wrap gap-2" role="radiogroup" aria-labelledby="ordem-urgencia-rotulo">
            {URGENCIAS.map((u) => (
              <button key={u.valor} type="button" role="radio" aria-checked={urgencia === u.valor}
                      data-urgencia={u.valor}
                      className={`btn rounded-full ${urgencia === u.valor ? "btn-primario" : "btn-secundario"}`}
                      onClick={() => setUrgencia(u.valor)}>
                {u.rotulo}
              </button>
            ))}
          </div>
          <p className="mt-1.5 text-[13px] text-suave">{dicaUrgencia}</p>
        </div>
      </div>

      <Campo rotulo="4. Alguma observação?" opcional>
        <textarea className="campo min-h-[4.5rem] resize-y" id="ordem-observacao" maxLength={300}
                  rows={2} placeholder={EXEMPLO_OBSERVACAO_COMPRA}
                  value={observacao} onChange={(e) => setObservacao(e.target.value)}
                  onKeyDown={teclaNaObservacao} />
        {/* Melhoria #2 (16/12/2026): a marca preferida vai aqui mesmo, como "Marca: X". */}
        <button type="button" className="link-acao mt-1 block text-[13px]" id="ordem-observacao-marca"
                onClick={() => {
                  setObservacao((o) => comMarca(o));
                  setTimeout(() => {
                    const el = document.getElementById("ordem-observacao") as HTMLTextAreaElement | null;
                    if (el) { el.focus(); el.setSelectionRange(7, 7); }
                  }, 0);
                }}>+ Marca preferida</button>
      </Campo>

      {/* 🔑 Lote 1 (17/12/2026): no celular o Enviar fica preso acima da barra de baixo (48px + o
          rodapé de 32px) enquanto o formulário está na tela — não se rola até o fim para pedir. */}
      <div className="sticky bottom-[calc(5.5rem+env(safe-area-inset-bottom))] z-20 flex flex-col gap-3 rounded-lg bg-erva-claro px-4 py-3 shadow-md sm:static sm:flex-row sm:items-center sm:justify-between sm:bg-erva-claro/60 sm:shadow-none"
           id="ordem-resumo">
        <p className="text-[14px]">
          <span className="text-suave">Resumo: </span>
          {nomeDoItem && n && um ? (
            <><strong>{qtd(n)} {um} de {nomeDoItem}</strong> · <span className={
              urgencia === "HOJE" ? "font-semibold text-erro" : "text-alerta"}>{rotuloUrgencia(urgencia)}</span></>
          ) : (
            <span className="text-suave">escolha o produto e a quantidade</span>
          )}
        </p>
        <button type="submit" className="btn btn-primario" id="ordem-adicionar" disabled={ocupado}>
          {ocupado ? "Enviando…" : podeAprovar ? "Enviar pedido" : "Enviar para aprovação"}
        </button>
      </div>

      {repetido && (
        <Modal titulo="Este item já está na lista" aoFechar={() => setRepetido(null)} largura="480px"
               rodape={
                 <div className="flex flex-wrap justify-end gap-2">
                   <button type="button" className="btn" id="ordem-separado" disabled={ocupado}
                           onClick={() => void gravar(repetido.corpo)}>
                     Manter separado
                   </button>
                   <button type="button" className="btn btn-primario" id="ordem-somar" disabled={ocupado}
                           onClick={() => void gravar({ ...repetido.corpo, somar_em: repetido.id })}>
                     Somar ao pedido
                   </button>
                 </div>
               }>
          <p>{repetido.frase}</p>
        </Modal>
      )}
    </form>
  );
}
