"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import BuscaCadastro from "@/components/busca-cadastro";
import ExplicaTela from "@/components/explica-tela";
import { Aviso, Campo, Carregando, Cartao, Confirmacao, Vazio } from "@/components/ui";
import { fonteProdutos, type ItemBusca } from "@/lib/busca-cadastro";
import { plural, qtd, textoParaNumero } from "@/lib/numeros";
import { useSessao } from "@/lib/sessao";
import { criarSolicitacao, opcoesDeSolicitacao, type Opcoes } from "@/lib/solicitacoes";
import { novaChave } from "@/lib/vales-emissao";

/**
 * Estoque ▸ Solicitações ▸ Nova: a filial monta o lote do que precisa (de quem pede, para que local, os produtos e
 * quanto) e envia. A matriz vê e monta a remessa.
 */
type Linha = { id_produto: number; nome: string; um: string; quantidade: string };
const PRODUTOS = fonteProdutos("controla_estoque=true");

export default function PaginaNovaSolicitacao() {
  const router = useRouter();
  const aviso = useAviso();
  const { pode } = useSessao();
  const [op, setOp] = useState<Opcoes | null>(null);
  const [erro, setErro] = useState("");
  const [fornecedora, setFornecedora] = useState("");
  const [destino, setDestino] = useState("");
  const [linhas, setLinhas] = useState<Linha[]>([]);
  const [observacao, setObservacao] = useState("");
  const [incluidos, setIncluidos] = useState(0);
  const [confirmando, setConfirmando] = useState(false);
  const [enviando, setEnviando] = useState(false);
  // 🔑 A mesma chave até dar certo: tentar de novo não cria duas solicitações.
  const [chave] = useState(novaChave);

  useEffect(() => {
    opcoesDeSolicitacao().then((o) => {
      setOp(o);
      // A matriz vem primeiro, e quase sempre é dela que se pede; o local que recebe só vem escolhido se for um só.
      if (o.fornecedoras.length) setFornecedora(String(o.fornecedoras[0].id));
      if (o.destinos.length === 1) setDestino(String(o.destinos[0].id));
    }).catch((e) => setErro(e instanceof Error ? e.message : "Falha ao carregar"));
  }, []);

  const n = (l: Linha) => textoParaNumero(l.quantidade) ?? 0;
  const acrescentar = (lista: ItemBusca[]) => {
    setIncluidos((x) => x + 1);
    setLinhas((atual) => [...atual, ...lista.filter((p) => !atual.some((l) => l.id_produto === p.id))
      .map((p) => ({ id_produto: p.id, nome: p.nome, um: String(p.bruto?.um_estoque ?? ""), quantidade: "" }))]);
  };
  const faltaQtd = linhas.some((l) => n(l) <= 0);
  const pronto = !!fornecedora && !!destino && linhas.length > 0 && !faltaQtd;
  const nomeFornecedora = op?.fornecedoras.find((f) => String(f.id) === fornecedora)?.nome ?? "";

  async function enviar() {
    setConfirmando(false);
    setEnviando(true);
    try {
      const r = await criarSolicitacao({
        chave, id_local_destino: Number(destino), id_unidade_fornecedora: Number(fornecedora) || null,
        observacao: observacao.trim() || null,
        itens: linhas.map((l) => ({ id_produto: l.id_produto, quantidade: n(l) })),
      });
      aviso.sucesso(r.message);
      router.push(`/estoque/solicitacoes/${r.id}`);
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível enviar");
      setEnviando(false);
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <header>
        <p className="rotulo"><Link href="/estoque/solicitacoes" className="link-acao">Solicitações entre lojas</Link></p>
        <h1 className="mt-1 text-[26px] font-bold tracking-tight sm:text-[30px]">Nova solicitação</h1>
        <ExplicaTela>
          O que esta loja precisa que a outra mande. Não mexe no estoque: a outra loja monta a remessa, e o estoque
          anda quando ela chega e é conferida aqui.
        </ExplicaTela>
      </header>
      {erro && <Aviso tipo="erro">{erro}</Aviso>}
      {!pode("estoque.solicitar") ? (
        <Cartao><Vazio>Você não tem permissão para solicitar.</Vazio></Cartao>
      ) : !op ? (
        <Cartao><Carregando /></Cartao>
      ) : !op.fornecedoras.length ? (
        <Aviso tipo="info">Não há outra loja ativa para pedir.</Aviso>
      ) : (
        <Cartao titulo="O que pedir">
          <div className="flex flex-col gap-4">
            <div className="grid gap-4 sm:grid-cols-3">
              <Campo rotulo="Pedir para">
                <select className="campo" id="sol-fornecedora" value={fornecedora} onChange={(e) => setFornecedora(e.target.value)}>
                  {op.fornecedoras.map((f) => (
                    <option key={f.id} value={f.id}>{f.nome}{f.matriz ? " (matriz)" : ""}</option>
                  ))}
                </select>
              </Campo>
              <Campo rotulo="Vai para o local" dica="desta loja">
                <select className="campo" id="sol-destino" value={destino} onChange={(e) => setDestino(e.target.value)}>
                  <option value="">— escolha —</option>
                  {op.destinos.map((d) => <option key={d.id} value={d.id}>{d.nome}</option>)}
                </select>
              </Campo>
              <Campo rotulo={linhas.length ? "Mais produtos" : "Produtos"} dica="código ou nome, e Tab; na lupa, marque vários">
                <BuscaCadastro key={incluidos} fonte={PRODUTOS} selecionado={null} autoFocus={incluidos > 0}
                               aoEscolher={(i) => i && acrescentar([i])}
                               aoEscolherVarios={acrescentar}
                               jaEscolhidos={linhas.map((l) => l.id_produto)} />
              </Campo>
            </div>

            {!!linhas.length && (
              <ul className="flex flex-col divide-y divide-linha rounded border border-linha" id="sol-itens">
                {linhas.map((l) => (
                  <li key={l.id_produto} data-sol-item={l.id_produto}
                      className="grid items-center gap-3 p-3 sm:grid-cols-[minmax(0,1fr)_200px_auto]">
                    <span className="min-w-0 font-semibold">{l.nome}</span>
                    <label className="flex items-center gap-2">
                      <span className="text-[12.5px] text-suave">Quantidade{l.um ? ` (${l.um})` : ""}</span>
                      <input className="campo mono min-w-0" inputMode="decimal" data-sol-qtd={l.id_produto} value={l.quantidade}
                             onChange={(e) => setLinhas((a) => a.map((x) => (x === l ? { ...x, quantidade: e.target.value } : x)))} />
                    </label>
                    <button type="button" className="link-acao link-acao-erro justify-self-start" aria-label={`Tirar ${l.nome}`}
                            onClick={() => setLinhas((a) => a.filter((x) => x !== l))}>tirar</button>
                  </li>
                ))}
              </ul>
            )}

            <div className="grid gap-4 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-end">
              <Campo rotulo="Observação" dica="opcional">
                <input className="campo" id="sol-observacao" value={observacao} maxLength={500}
                       onChange={(e) => setObservacao(e.target.value)} />
              </Campo>
              <button type="button" className="btn btn-primario" id="sol-enviar" disabled={!pronto || enviando}
                      onClick={() => setConfirmando(true)}>
                {enviando ? "Enviando…" : !linhas.length ? "Inclua os produtos" : !destino ? "Escolha o local"
                  : faltaQtd ? "Falta a quantidade" : `Solicitar ${plural(linhas.length, "item", "itens")}`}
              </button>
            </div>
          </div>
        </Cartao>
      )}

      {confirmando && (
        <Confirmacao titulo="Enviar a solicitação" rotuloConfirmar="Enviar" ocupado={enviando}
                     aoCancelar={() => setConfirmando(false)} aoConfirmar={() => void enviar()}>
          <p>Para <b>{nomeFornecedora}</b>:</p>
          <ul className="mt-2 flex flex-col divide-y divide-linha text-[14px]" id="sol-resumo">
            {linhas.map((l) => (
              <li key={l.id_produto} className="flex justify-between gap-3 py-1.5">
                <span className="min-w-0">{l.nome}</span>
                <b className="mono shrink-0">{qtd(n(l))} {l.um}</b>
              </li>
            ))}
          </ul>
        </Confirmacao>
      )}
    </div>
  );
}
